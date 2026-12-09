import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from travel.agents.requirements import RequirementsAgent
from travel.agents.revision import RevisionInterpreter
from travel.agents.revision_prompt import (
    MAX_PROMPT_LENGTH, RevisionPromptInput, RevisionPromptSettings, RevisionPromptView,
)
from travel.destinations import ORIGINS, PLACES
from travel.diff import changes_between
from travel.evaluations.api import register_evaluation_routes
from travel.evaluations.langfuse_settings import LangfuseSettings
from travel.logs.api import record_execution, register_log_routes, register_trip_log_routes, store_unversioned
from travel.logs.execution import active_execution
from travel.logs.system import SystemLogs
from travel.model_settings import ModelConfig, ModelSettings, ModelSettingsInput, ModelSettingsView
from travel.models import INTERESTS, Adjustment, Change, Intake, Pin, TripInput, Version, Window
from travel.providers.adapters import configured_providers
from travel.providers.contracts import Providers
from travel.providers.demo import DemoProvider
from travel.storage import StaleVersion, Trips
from travel.workflow import SEARCH_SCOPES, execute, expired_scopes
from travel.workflow_info import WorkflowNodeInfo, describe_workflow

REVISION_PROMPT_PATH = "/api/settings/prompts/revision"


class VersionInput(BaseModel):
    base_version: int = Field(ge=1)


class EditInput(VersionInput):
    text: str | None = Field(default=None, min_length=1, max_length=300)
    adjustment: Adjustment | None = None


class LockInput(VersionInput):
    item_id: str
    locked: bool


class RefreshInput(VersionInput):
    retry_failed: bool = True


def create_app(database: str | None = None, providers: Providers | None = None, *,
               model_environment: ModelConfig | None = None, max_replans: int | None = None) -> FastAPI:
    root = Path(__file__).resolve().parents[3]
    store = Trips(database or os.getenv("TRAVEL_DB", str(root / ".travel-data" / "trips.sqlite")))
    system_logs = SystemLogs(store.filename)
    app = FastAPI(title="行间 · Travel Agents", docs_url="/api/docs", openapi_url="/api/openapi.json",
                  lifespan=system_logs.lifespan)
    register_log_routes(app, system_logs, store.execution_logs)
    database_path = Path(store.filename)
    model_settings = ModelSettings(database_path.with_name(database_path.name + ".llm.sqlite"), model_environment)
    revision_prompt = RevisionPromptSettings(model_settings.filename)
    langfuse_settings = LangfuseSettings(database_path.with_name(database_path.name + ".langfuse.sqlite"))
    register_evaluation_routes(app, store.filename, create_evaluation_sandbox, model_settings.current, langfuse_settings)
    suppliers = providers or configured_providers()
    interpreter = RevisionInterpreter(revision_prompt.current)
    replans = max_replans if max_replans is not None else int(os.getenv("TRAVEL_MAX_REPLANS", "2"))
    max_replans = max(0, min(2, replans))

    def current(trip_id: str, number: int | None = None) -> Version:
        version = store.get(trip_id, number)
        if not version:
            raise HTTPException(404, "未找到行程版本。")
        return version

    def require_head(trip_id: str, expected: int) -> Version:
        version = current(trip_id)
        if version.number != expected:
            raise HTTPException(409, "行程已有新版本，请读取最新版本后重试。")
        return version

    def persist(version: Version) -> Version:
        trace = active_execution()
        run = trace.finish(version.plan.status, version.number) if trace else None
        try:
            store.append(version, run)
        except StaleVersion as error:
            raise HTTPException(409, "行程已有新版本，请读取最新版本后重试。") from error
        return version

    async def revise(old, reason, now, *, locks=None, req=None, scopes=None, refresh=None, adjustment=None, extra=None):
        state = await execute(
            suppliers, max_replans, now, req=req or old.requirements, locks=old.locks if locks is None else locks,
            pools=old.pools, plan=old.plan, notices=old.plan.notices, scopes=scopes or set(),
            refresh=refresh or set(), economy={adjustment.scope} if adjustment and adjustment.cheaper else set(),
            adjustment=adjustment,
        )
        plan = state["plan"]
        return persist(Version(
            trip_id=old.trip_id, number=old.number + 1, created_at=now, reason=reason, requirements=state["req"],
            locks=state["locks"], pools=state["pools"], plan=plan, attempts=state["attempts"],
            changes=[*(extra or []), *changes_between(old.plan, plan)],
            price_delta_minor=plan.total_minor - old.plan.total_minor,
        ))

    @app.get("/api/health")
    async def health():
        return {"status": "ok", "providers": suppliers.modes,
                "model": "openai-compatible" if model_settings.current().enabled else "local-rules"}

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError):
        path = request.url.path.rstrip("/")
        if path == REVISION_PROMPT_PATH:
            return JSONResponse(status_code=422, content={"detail": f"请输入 1 至 {MAX_PROMPT_LENGTH} 个字符的系统提示词。"},
                                headers={"Cache-Control": "no-store"})
        settings_name = {"/api/settings/llm": "LLM", "/api/settings/langfuse": "Langfuse"}.get(path)
        if settings_name:
            # 密钥字段验证失败时，返回提示并省略原始输入。
            return JSONResponse(status_code=422, content={"detail": f"{settings_name} 配置格式无效。"},
                                headers={"Cache-Control": "no-store"})
        return await request_validation_exception_handler(request, error)

    @app.get("/api/settings/llm", response_model=ModelSettingsView)
    async def get_model_settings(response: Response):
        response.headers["Cache-Control"] = "no-store"
        return model_settings.current().view()

    @app.post("/api/settings/llm", response_model=ModelSettingsView)
    async def save_model_settings(body: ModelSettingsInput, response: Response):
        response.headers["Cache-Control"] = "no-store"
        try:
            return model_settings.save(body).view()
        except ValueError as error:
            raise HTTPException(422, str(error), headers={"Cache-Control": "no-store"}) from error

    @app.get(REVISION_PROMPT_PATH, response_model=RevisionPromptView)
    def get_revision_prompt(response: Response):
        response.headers["Cache-Control"] = "no-store"
        return RevisionPromptView(content=revision_prompt.current(), model_enabled=model_settings.current().enabled)

    @app.put(REVISION_PROMPT_PATH, response_model=RevisionPromptView)
    def save_revision_prompt(body: RevisionPromptInput, response: Response):
        response.headers["Cache-Control"] = "no-store"
        model_enabled = model_settings.current().enabled
        return RevisionPromptView(content=revision_prompt.save(body.content), model_enabled=model_enabled)

    @app.get("/api/options")
    async def options():
        return {"origins": list(ORIGINS), "destinations": ["杭州"], "places": list(PLACES.values()), "interests": INTERESTS}

    @app.get("/api/workflow/nodes", response_model=dict[str, WorkflowNodeInfo])
    def workflow_nodes():
        return describe_workflow(suppliers, max_replans)

    @app.post("/api/requirements", response_model=Intake)
    async def requirements(draft: TripInput, request: Request):
        with record_execution(store, "requirements", request, draft) as trace:
            intake = RequirementsAgent().run(draft)
            store_unversioned(store, trace, "ready" if intake.requirements else "needs_input")
            return intake

    @app.post("/api/trips", response_model=Version | Intake)
    async def generate(draft: TripInput, request: Request):
        with record_execution(store, "generate", request, draft) as trace:
            now = datetime.now(timezone.utc)
            state = await execute(suppliers, max_replans, now, draft=draft)
            if not state["req"]:
                store_unversioned(store, trace, "needs_input")
                return state["intake"]
            return persist(Version(trip_id=uuid4().hex, number=1, created_at=now, reason="初始行程",
                                   requirements=state["req"], locks=state["locks"], pools=state["pools"],
                                   plan=state["plan"], attempts=state["attempts"]))

    @app.get("/api/trips/{trip_id}", response_model=Version)
    async def get_trip(trip_id: str):
        return current(trip_id)

    @app.get("/api/trips/{trip_id}/versions")
    async def versions(trip_id: str):
        current(trip_id)
        return store.list(trip_id)

    @app.get("/api/trips/{trip_id}/versions/{number}", response_model=Version)
    async def version(trip_id: str, number: int):
        return current(trip_id, number)

    register_trip_log_routes(app, store, current)

    @app.post("/api/trips/{trip_id}/edit", response_model=Version)
    async def edit(trip_id: str, body: EditInput, request: Request):
        with record_execution(store, "edit", request, body, trip_id):
            old = require_head(trip_id, body.base_version)
            try:
                change = body.adjustment or await interpreter.run(body.text or "", old, model_settings.current())
            except ValueError as error:
                raise HTTPException(422, str(error)) from error
            if change.day and change.day > old.requirements.days:
                raise HTTPException(422, f"当前旅行为 {old.requirements.days} 天，请选择行程内的日期。")
            if change.scope == "stay" and any(pin.stay for pin in old.locks):
                raise HTTPException(409, "住宿已锁定，请先解锁。")
            if change.scope == "transport" and len([pin for pin in old.locks if pin.leg]) == 2:
                raise HTTPException(409, "往返班次均已锁定，请先解锁需要修改的班次。")
            if change.replace_id and any(pin.id == change.replace_id for pin in old.locks):
                raise HTTPException(409, "该活动已锁定，请先解锁。")
            if change.target_id:
                items = getattr(old.pools, change.scope, [])
                target = next((item for item in items if item.id == change.target_id), None)
                if not target:
                    raise HTTPException(422, "指定候选项已不可用。")
                if change.scope == "transport" and any(pin.leg and pin.slot == target.slot and pin.id != target.id
                                                        for pin in old.locks):
                    raise HTTPException(409, "该方向的班次已锁定，请先解锁。")
            req = old.requirements
            extra = []
            if change.scope == "budget":
                if not change.budget_yuan:
                    raise HTTPException(422, "请提供新的总预算。")
                extra.append(Change(kind="details", label="总预算", before=f"¥{req.budget_yuan:,}", after=f"¥{change.budget_yuan:,}"))
                req = req.model_copy(update={"budget_yuan": change.budget_yuan})
            if change.scope == "stay":
                if change.clear_hotel_filters:
                    req = req.model_copy(update={"hotel_area": None, "room_type": None, "hotel_max_night": None,
                                                 "hotel_max_km": None, "refundable_only": False})
                if change.area:
                    req = req.model_copy(update={"hotel_area": change.area})
            now = datetime.now(timezone.utc)
            refresh = expired_scopes(old.plan, now)
            scopes = ({change.scope} if change.scope in SEARCH_SCOPES else set()) | refresh
            return await revise(old, body.text or "选用备选项", now, req=req, scopes=scopes, refresh=refresh,
                                adjustment=change, extra=extra)

    @app.post("/api/trips/{trip_id}/lock", response_model=Version)
    async def lock(trip_id: str, body: LockInput, request: Request):
        with record_execution(store, "lock", request, body, trip_id):
            old = require_head(trip_id, body.base_version)
            existing = next((pin for pin in old.locks if pin.id == body.item_id), None)
            if bool(existing) == body.locked:
                return old
            locks = [pin for pin in old.locks if pin.id != body.item_id]
            if body.locked:
                leg = next((item for item in old.plan.legs if item.id == body.item_id), None)
                stay = old.plan.stay
                activity = next((item for item in old.plan.activities if item.id == body.item_id), None)
                if leg:
                    locks.append(Pin(slot=leg.slot, leg=leg))
                    item = leg
                elif stay and stay.id == body.item_id:
                    locks.append(Pin(slot="stay", stay=stay))
                    item = stay
                elif activity:
                    event = next(event for day in old.plan.days for event in day.events if event.item_id == activity.id)
                    locks.append(Pin(slot="activity", activity=activity, window=Window(start=event.start, end=event.end)))
                    item = activity
                else:
                    raise HTTPException(404, "未找到可锁定项目。")
            else:
                item = existing.leg or existing.stay or existing.activity
            now = datetime.now(timezone.utc)
            refresh = expired_scopes(old.plan, now)
            reason = ("锁定 " if body.locked else "解锁 ") + item.name
            return await revise(old, reason, now, locks=locks, scopes=refresh, refresh=refresh,
                                extra=[Change(kind="lock", label=item.name, before="可修改" if body.locked else "已锁定",
                                              after="已锁定" if body.locked else "可修改")])

    @app.post("/api/trips/{trip_id}/refresh", response_model=Version)
    async def refresh_trip(trip_id: str, body: RefreshInput, request: Request):
        with record_execution(store, "refresh", request, body, trip_id):
            old = require_head(trip_id, body.base_version)
            now = datetime.now(timezone.utc)
            scopes = expired_scopes(old.plan, now)
            if body.retry_failed:
                scopes |= {notice.scope for notice in old.plan.notices}
                scopes |= {scope for issue in old.plan.issues if issue.severity == "hard" and issue.code.startswith("missing_")
                           for scope in issue.rerun}
            if not scopes:
                return old
            req = old.requirements
            if body.retry_failed and req.simulate_timeout:
                req = req.model_copy(update={"simulate_timeout": None})
            return await revise(old, "重新查询报价与缺失数据", now, req=req, scopes=scopes, refresh=scopes)

    return app


def create_evaluation_sandbox(database: str) -> FastAPI:
    # 固定供应商、本地规则与重排轮数，评测结果可以跨环境比较。
    demo = DemoProvider()
    providers = Providers(demo, demo, demo, demo, dict.fromkeys(("transport", "stay", "activity", "route"), "demo"))
    return create_app(database, providers, model_environment=ModelConfig(), max_replans=2)


app = create_app()
