from collections.abc import Callable

from fastapi import FastAPI, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from travel.destinations import ORIGINS
from travel.evaluations.case_execution import prepare_case
from travel.evaluations.case_models import (
    ASSERTION_LABELS, DEFAULT_BUDGET_YUAN, DEFAULT_BUDGETS, DEFAULT_EDIT_TEXT, CaseDefinition, CaseDraft, CaseUpdate,
)
from travel.evaluations.case_store import EvaluationCaseStore, StaleCase
from travel.evaluations.cases import CASES
from travel.evaluations.langfuse import check_connection
from travel.evaluations.langfuse_settings import LangfuseSettings, LangfuseSettingsInput, LangfuseSettingsView
from travel.evaluations.models import CaseInfo, EvaluationRun, EvaluationSummary
from travel.evaluations.runner import run_evaluation
from travel.evaluations.storage import EvaluationStore
from travel.model_settings import ModelConfig


class EvaluationInput(BaseModel):
    case_ids: list[str] | None = Field(default=None, min_length=1)
    judge: bool = False
    langfuse: bool = False


class JudgeSettingsView(BaseModel):
    model: str | None


def register_evaluation_routes(app: FastAPI, filename: str, create_sandbox: Callable[[str], FastAPI],
                               model_config: Callable[[], ModelConfig], langfuse_settings: LangfuseSettings) -> None:
    store = EvaluationStore(filename)
    case_store = EvaluationCaseStore(filename)

    @app.get("/api/evaluations/cases", response_model=list[CaseInfo])
    def evaluation_cases(response: Response):
        response.headers["Cache-Control"] = "no-store"
        return [case.info() for case in case_store.list()]

    @app.get("/api/evaluations/cases/options")
    def evaluation_case_options():
        return {
            "scenarios": [
                {"value": key, "label": template.info.title,
                 "budget_yuan": DEFAULT_BUDGETS.get(key, DEFAULT_BUDGET_YUAN)}
                for key, template in CASES.items()
            ] + [{"value": "custom-plan", "label": "自定义行程断言", "budget_yuan": DEFAULT_BUDGET_YUAN}],
            "origins": list(ORIGINS),
            "assertions": [{"field": field, "label": label} for field, label in ASSERTION_LABELS.items()],
            "default_edit_text": DEFAULT_EDIT_TEXT,
        }

    @app.post("/api/evaluations/cases", response_model=CaseDefinition, status_code=201)
    def create_case(draft: CaseDraft):
        return case_store.create(draft)

    @app.get("/api/evaluations/cases/{case_id}", response_model=CaseDefinition)
    def get_case(case_id: str, response: Response):
        case = case_store.get(case_id)
        if case is None:
            raise HTTPException(404, "未找到该评测用例。")
        response.headers["Cache-Control"] = "no-store"
        return case

    @app.put("/api/evaluations/cases/{case_id}", response_model=CaseDefinition)
    def update_case(case_id: str, draft: CaseUpdate):
        try:
            case = case_store.update(case_id, draft)
        except StaleCase as error:
            raise HTTPException(409, "该用例已在其他页面更新，请重新打开后编辑。") from error
        if case is None:
            raise HTTPException(404, "未找到该评测用例。")
        return case

    @app.delete("/api/evaluations/cases/{case_id}", status_code=204)
    def delete_case(case_id: str, revision: int = Query(ge=1)):
        try:
            removed = case_store.delete(case_id, revision)
        except StaleCase as error:
            raise HTTPException(409, "该用例已更新，请刷新列表后再删除。") from error
        if not removed:
            raise HTTPException(404, "未找到该评测用例。")
        return Response(status_code=204)

    @app.get("/api/evaluations/judge", response_model=JudgeSettingsView)
    def evaluation_judge(response: Response):
        config = model_config()
        response.headers["Cache-Control"] = "no-store"
        return JudgeSettingsView(model=config.model if config.enabled else None)

    @app.get("/api/evaluations/langfuse")
    def evaluation_langfuse(response: Response) -> dict[str, bool]:
        response.headers["Cache-Control"] = "no-store"
        return {"configured": langfuse_settings.current().configured}

    @app.get("/api/settings/langfuse", response_model=LangfuseSettingsView)
    def get_langfuse_settings(response: Response):
        response.headers["Cache-Control"] = "no-store"
        return langfuse_settings.current().view()

    @app.post("/api/settings/langfuse", response_model=LangfuseSettingsView)
    def save_langfuse_settings(body: LangfuseSettingsInput, response: Response):
        response.headers["Cache-Control"] = "no-store"
        try:
            return langfuse_settings.save(body).view()
        except ValueError as error:
            raise HTTPException(422, str(error), headers={"Cache-Control": "no-store"}) from error

    @app.post("/api/settings/langfuse/test")
    async def test_langfuse_settings(response: Response) -> dict[str, bool]:
        response.headers["Cache-Control"] = "no-store"
        config = await run_in_threadpool(langfuse_settings.current)
        if not config.configured:
            raise HTTPException(422, "请先保存 Langfuse 项目密钥。")
        error = await check_connection(config)
        if error:
            raise HTTPException(422, error, headers={"Cache-Control": "no-store"})
        return {"connected": True}

    @app.get("/api/evaluations/runs", response_model=list[EvaluationSummary])
    def evaluation_runs(response: Response, limit: int = Query(20, ge=1, le=100)):
        response.headers["Cache-Control"] = "no-store"
        return store.list(limit)

    @app.get("/api/evaluations/runs/{run_id}", response_model=EvaluationRun)
    def evaluation_run(run_id: str, response: Response):
        run = store.get(run_id)
        if run is None:
            raise HTTPException(404, "未找到该评测记录。")
        response.headers["Cache-Control"] = "no-store"
        return run

    @app.post("/api/evaluations/runs", response_model=EvaluationRun, status_code=201)
    async def create_evaluation(body: EvaluationInput, request: Request, response: Response):
        cases = {case.id: case for case in await run_in_threadpool(case_store.list)}
        ids = body.case_ids if body.case_ids is not None else list(cases)
        if not ids:
            raise HTTPException(422, "请先新增评测用例。")
        if len(set(ids)) != len(ids) or any(case_id not in cases for case_id in ids):
            raise HTTPException(422, "请选择存在且互不重复的评测用例。")
        judge_config = await run_in_threadpool(model_config) if body.judge else None
        if judge_config is not None and not judge_config.enabled:
            raise HTTPException(422, "请在「配置」中启用 LLM 后再运行裁判评分。")
        langfuse_config = await run_in_threadpool(langfuse_settings.current) if body.langfuse else None
        if langfuse_config is not None and not langfuse_config.configured:
            raise HTTPException(422, "请在「配置」中填写 Langfuse 服务地址和项目密钥。")
        run = await run_evaluation(create_sandbox, [prepare_case(cases[case_id]) for case_id in ids], request.state.request_id,
                                   judge_config, langfuse_config)
        await run_in_threadpool(store.append, run)
        response.headers["Cache-Control"] = "no-store"
        return run
