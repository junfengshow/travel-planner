"""Uvicorn 加载这里的 app。FastAPI 负责注册功能路由和生成 OpenAPI 文档。"""

import os
from collections.abc import Mapping
from pathlib import Path

import httpx
from fastapi import FastAPI

from .agent_config.prompts import PromptSettings
from .agent_config.routes import inspection_router
from .chat.routes import chat_router
from .execution.routes import execution_router
from .execution.store import ExecutionStore
from .llm.client import environment_model
from .llm.routes import model_settings_router
from .llm.settings import ModelSettings
from .planning.routes import planning_router

PREFIX = "/api/travel-agent"
DEFAULT_SETTINGS = Path(__file__).resolve().parents[3] / ".travel-data" / "travel-agent.llm.sqlite"


def create_app(
    environment: Mapping[str, str] | None = None,
    model_transport: httpx.AsyncBaseTransport | None = None,
    settings_path: Path | None = None,
) -> FastAPI:
    # 第一步，确定配置来源。传入 environment 和 model_transport 可让测试使用独立配置和模拟模型服务。
    env = os.environ if environment is None else environment
    settings = ModelSettings(
        settings_path or Path(env.get("TRAVEL_AGENT_SETTINGS_DB") or DEFAULT_SETTINGS),
        environment_model(env),
    )
    # 第二步，提示词、模型配置和执行记录共用一个 SQLite 文件，各自维护对应的表。
    prompts = PromptSettings(settings.path)
    executions = ExecutionStore(settings.path)
    api = FastAPI(
        title="旅行助手 API",
        docs_url=f"{PREFIX}/docs",
        redoc_url=None,
        openapi_url=f"{PREFIX}/openapi.json",
    )
    # 第三步，在统一的 API 前缀下注册各功能的 FastAPI 路由。
    api.include_router(inspection_router(settings, prompts), prefix=PREFIX)
    api.include_router(planning_router(settings, prompts, model_transport), prefix=PREFIX)
    api.include_router(model_settings_router(settings), prefix=PREFIX)
    api.include_router(chat_router(settings, prompts, executions, model_transport), prefix=PREFIX)
    api.include_router(execution_router(executions), prefix=PREFIX)
    return api


app = create_app()
