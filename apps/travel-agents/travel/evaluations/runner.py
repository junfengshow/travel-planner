import asyncio
from collections import Counter
from collections.abc import Callable
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4

import httpx
from fastapi import FastAPI

from travel.evaluations.cases import CaseOutput, EvaluationCase, sample_trip
from travel.evaluations.judge import JUDGE_TIMEOUT_SECONDS, RUBRIC_VERSION, judge_case
from travel.evaluations.langfuse import export_evaluation
from travel.evaluations.langfuse_settings import LangfuseConfig
from travel.evaluations.models import CaseResult, EvaluationRun, JudgeRunSummary, JudgeScore
from travel.logs.execution import ExecutionRun, capture_execution_runs
from travel.model_settings import ModelConfig
from travel.models import TZ, TripInput


async def run_case(client: httpx.AsyncClient, case: EvaluationCase, draft: TripInput) -> tuple[CaseResult, CaseOutput | None]:
    begun = perf_counter()
    output = None
    checks = []
    error = None
    status = "error"
    try:
        async with asyncio.timeout(10):
            output = await case.run(client, draft)
        checks = output.checks
        if checks:
            status = "passed" if all(check.passed for check in checks) else "failed"
        else:
            error = "用例未返回检查结果。"
    except TimeoutError:
        error = "用例执行超过 10 秒。"
    except httpx.HTTPStatusError as failure:
        error = f"{failure.request.method} {failure.request.url.path} 返回 HTTP {failure.response.status_code}。"
    except Exception as failure:
        error = f"用例执行出错（{type(failure).__name__}）。"
    result = CaseResult(case=case.info, status=status, duration_ms=round((perf_counter() - begun) * 1000),
                        checks=checks, error=error)
    return result, output


async def run_evaluation(create_sandbox: Callable[[str], FastAPI], cases: list[EvaluationCase],
                         request_id: str, judge_config: ModelConfig | None = None,
                         langfuse_config: LangfuseConfig | None = None) -> EvaluationRun:
    started = datetime.now(timezone.utc)
    begun = perf_counter()
    draft = sample_trip(started.astimezone(TZ).date())
    executions: dict[str, list[ExecutionRun]] = {}
    # 第一步，为本次评测创建独立数据库，行程与执行轨迹随临时目录一起回收。
    with TemporaryDirectory(prefix="travel-evaluation-") as directory:
        sandbox = create_sandbox(str(Path(directory) / "trips.sqlite"))
        transport = httpx.ASGITransport(app=sandbox, raise_app_exceptions=False)
        # 第二步，按用例顺序复用实际 API。单个用例失败后仍继续执行后续用例。
        async with httpx.AsyncClient(transport=transport, base_url="http://evaluation.local") as client:
            outcomes = []
            for case in cases:
                capture = capture_execution_runs() if langfuse_config else nullcontext()
                with capture as captured:
                    outcomes.append(await run_case(client, case, draft))
                if captured is not None:
                    executions[case.info.id] = list(captured.values())
    results = [result for result, _ in outcomes]
    judge_summary = None
    if judge_config is not None:
        # 第三步，对可用的样例行程并行评分，裁判结果独立于结构化断言。
        async with httpx.AsyncClient(timeout=JUDGE_TIMEOUT_SECONDS) as judge_client:
            judgments = await asyncio.gather(*(judge_case(judge_client, judge_config, result.case, output)
                                               for result, output in outcomes))
        for result, judgment in zip(results, judgments):
            result.judge = judgment
        scores = [judgment.score for judgment in judgments if isinstance(judgment, JudgeScore)]
        judge_summary = JudgeRunSummary(model=judge_config.model, rubric_version=RUBRIC_VERSION,
                                        average_score=round(mean(scores), 2) if scores else None,
                                        scored_count=len(scores),
                                        error_count=sum(judgment.status == "error" for judgment in judgments))
    counts = Counter(result.status for result in results)
    run = EvaluationRun(id=uuid4().hex, request_id=request_id, started_at=started,
                        duration_ms=round((perf_counter() - begun) * 1000), passed_count=counts["passed"],
                        failed_count=counts["failed"], error_count=counts["error"], judge=judge_summary, results=results)
    if langfuse_config is not None:
        # 第四步，导出已完成的评测，导出结果单独记录在报告中。
        run.langfuse = await export_evaluation(langfuse_config, run, draft, executions)
    return run
