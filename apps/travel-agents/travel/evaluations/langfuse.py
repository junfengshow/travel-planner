"""通过 Langfuse 2.x API 导出离线评测的调用链、断言分数和数据集运行。"""

import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import httpx
from pydantic import JsonValue

from travel.evaluations.langfuse_settings import LangfuseConfig
from travel.evaluations.models import CaseResult, EvaluationRun, LangfuseRun
from travel.logs.execution import ExecutionRun
from travel.models import TripInput

DATASET_NAME = "travel-planner-regression-v1"
TRACE_FIELDS = {"provider", "scope", "status", "code", "notice", "candidate_ids", "engine", "model", "mode",
                "minutes", "distance_km", "total_minor", "budget_gap_minor", "cost_complete"}
LEVELS = {"error": "ERROR", "timeout": "WARNING", "fallback": "WARNING", "cancelled": "WARNING"}


class LangfuseExportError(Exception):
    pass


def langfuse_client(config: LangfuseConfig) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=f"{config.base_url}/api/public/", auth=(config.public_key, config.secret_key), timeout=5,
    )


async def check_connection(config: LangfuseConfig) -> str | None:
    try:
        # 只读查询验证密钥能访问所属项目。
        async with langfuse_client(config) as client:
            response = await client.get("projects")
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict) or not isinstance(data.get("data"), list):
                return "地址未返回 Langfuse 项目信息，请检查服务地址。"
            if not data["data"]:
                return "这组密钥无法访问 Langfuse 项目。"
    except httpx.HTTPError as error:
        return export_message(error)
    except ValueError:
        return "地址未返回 Langfuse 项目信息，请检查服务地址。"
    return None


async def post(client: httpx.AsyncClient, path: str, body: dict) -> dict:
    response = await client.post(path, json=body)
    response.raise_for_status()
    try:
        data = response.json()
    except ValueError as error:
        raise LangfuseExportError("Langfuse 返回了无效的 JSON。") from error
    if not isinstance(data, dict):
        raise LangfuseExportError("Langfuse 返回了无效的 API 响应。")
    return data


def trace_payload(data: JsonValue) -> dict | None:
    # 运行日志还包含完整检索参数和工具响应，远程轨迹只发送排查所需字段。
    return {key: value for key, value in data.items() if key in TRACE_FIELDS} if isinstance(data, dict) else None


def ended_at(started_at: datetime, duration_ms: int | None) -> str:
    return (started_at + timedelta(milliseconds=duration_ms or 0)).isoformat()


def trace_batch(trace_id: str, result: CaseResult, executions: list[ExecutionRun], run: EvaluationRun) -> list[dict]:
    event_time = datetime.now(timezone.utc).isoformat()
    started_at = executions[0].started_at if executions else run.started_at

    def event(kind: str, body: dict) -> dict:
        return {"id": uuid4().hex, "timestamp": event_time, "type": kind, "body": body}

    batch = [event("trace-create", {
        "id": trace_id, "name": result.case.title, "timestamp": started_at.isoformat(),
        "input": {"case_id": result.case.id},
        "output": result.model_dump(mode="json", include={"status", "checks", "duration_ms", "error"}),
        "metadata": {"evaluation_run_id": run.id, "request_id": run.request_id, "case_revision": result.case.revision},
        "tags": ["travel-planner", "evaluation"],
    })]
    for execution in executions:
        batch.append(event("span-create", {
            "id": execution.id, "traceId": trace_id, "name": execution.operation,
            "startTime": execution.started_at.isoformat(), "endTime": ended_at(execution.started_at, execution.duration_ms),
            "metadata": {"request_id": execution.request_id, "version": execution.version},
            "output": {"status": execution.status},
            "level": "ERROR" if execution.status == "failed" else "DEFAULT",
        }))
        for step in execution.steps:
            started_at = step.started_at or execution.started_at
            batch.append(event("span-create", {
                "id": f"{execution.id}-{step.id}", "traceId": trace_id, "name": f"{step.kind}: {step.name}",
                "parentObservationId": f"{execution.id}-{step.parent_id}" if step.parent_id else execution.id,
                "startTime": started_at.isoformat(), "endTime": ended_at(started_at, step.duration_ms),
                "level": LEVELS.get(step.status, "DEFAULT"),
                "metadata": {"round": step.round, "status": step.status},
                "input": trace_payload(step.input), "output": trace_payload(step.output),
            }))
    batch.append(event("score-create", {"traceId": trace_id, "name": "task_success", "dataType": "NUMERIC",
                                         "value": int(result.status == "passed")}))
    batch.append(event("score-create", {"traceId": trace_id, "name": "task_status", "dataType": "CATEGORICAL",
                                         "value": result.status}))
    return batch


def export_message(error: Exception) -> str:
    if isinstance(error, httpx.HTTPStatusError):
        status = error.response.status_code
        if status == 401:
            return "Langfuse 拒绝了项目密钥。请在当前实例的项目设置中创建新的 API Key，并复制同一组完整的 Public Key 和 Secret Key。"
        if status == 403:
            return "这组密钥无权执行 Langfuse 操作，请检查它所属的项目和权限。"
        return f"Langfuse API 返回 HTTP {status}。"
    if isinstance(error, LangfuseExportError):
        return str(error)
    return "连接 Langfuse 失败或导出超时。"


async def export_evaluation(config: LangfuseConfig, run: EvaluationRun, draft: TripInput,
                            executions: dict[str, list[ExecutionRun]]) -> LangfuseRun:
    exported = LangfuseRun(synced_count=0)
    metadata = {"evaluation_run_id": run.id, "fixture": "demo", "agent_engine": "local-rules",
                "start_date": draft.start_date.isoformat()}
    try:
        async with asyncio.timeout(25), langfuse_client(config) as client:
            # 第一步，按稳定名称更新数据集，用例可在多次运行之间比较。
            await post(client, "datasets", {"name": DATASET_NAME, "description": "行间 Agent 离线回归评测"})
            for result in run.results:
                case_id = result.case.id
                try:
                    item_id = f"{DATASET_NAME}-{case_id}"
                    if result.case.revision > 1:
                        item_id = f"{item_id}-r{result.case.revision}"
                    await post(client, "dataset-items", {
                        "id": item_id, "datasetName": DATASET_NAME, "status": "ACTIVE",
                        "input": {"case_id": case_id, "title": result.case.title, "revision": result.case.revision},
                        "expectedOutput": {"status": "passed"},
                    })
                    # 第二步，先写 Trace 和分数，再把 Trace 关联到对应的实验用例。
                    trace_id = uuid4().hex
                    batch = trace_batch(trace_id, result, executions[case_id], run)
                    accepted = await post(client, "ingestion", {"batch": batch})
                    if accepted.get("errors"):
                        raise LangfuseExportError("Langfuse 拒绝了部分调用链或评分记录。")
                    successes = accepted.get("successes")
                    if not isinstance(successes, list) or len(successes) != len(batch):
                        raise LangfuseExportError("Langfuse 未确认接收全部调用链和评分记录。")
                    result.trace_id = trace_id
                    await post(client, "dataset-run-items", {
                        "runName": f"travel-eval-{run.id}", "datasetItemId": item_id, "traceId": trace_id,
                        "metadata": metadata,
                    })
                    exported.synced_count += 1
                except (httpx.HTTPError, LangfuseExportError) as error:
                    exported.error = exported.error or export_message(error)
    except (httpx.HTTPError, LangfuseExportError, TimeoutError) as error:
        exported.error = exported.error or export_message(error)
    return exported
