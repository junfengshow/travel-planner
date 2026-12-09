"""FastAPI 提供 Agent 详情和提示词编辑接口，Pydantic 定义返回字段。"""

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel

from ..chat.streaming import TOOLS
from ..llm.settings import ModelSettings
from ..planning.agent import MAXIMUM_TURNS
from ..planning.catalog import CITIES
from .prompts import (
    PROMPT_LABELS,
    PromptId,
    PromptInput,
    PromptSettings,
    PromptView,
    prompt_view,
)

TOOL_NAMES = {
    "lookup_destination": "目的地查询",
    "lookup_transport": "交通建议",
    "submit_itinerary": "提交行程",
}


class ToolView(BaseModel):
    id: str
    name: str
    description: str
    parameters: dict


class AgentView(BaseModel):
    name: str
    model: str | None
    max_turns: int
    tools: list[ToolView]
    prompts: list[PromptView]
    local_destinations: list[str]


def inspection_router(settings: ModelSettings, prompts: PromptSettings) -> APIRouter:
    router = APIRouter(prefix="/agent")

    @router.get("")
    def inspect_agent(response: Response) -> AgentView:
        response.headers["Cache-Control"] = "no-store"
        config = settings.active()
        current = prompts.current()
        # 直接读取聊天请求实际使用的工具声明，页面与模型看到的定义保持一致。
        functions = [tool["function"] for tool in TOOLS]
        return AgentView(
            name="旅行规划 Agent",
            model=config.model if config else None,
            max_turns=MAXIMUM_TURNS,
            tools=[
                ToolView(
                    id=function["name"],
                    name=TOOL_NAMES.get(function["name"], function["name"]),
                    description=function["description"],
                    parameters=function["parameters"],
                )
                for function in functions
            ],
            prompts=[
                prompt_view(prompt_id, getattr(current, prompt_id)) for prompt_id in PROMPT_LABELS
            ],
            local_destinations=list(CITIES),
        )

    @router.put("/prompts/{prompt_id}")
    def update_prompt(prompt_id: PromptId, body: PromptInput) -> PromptView:
        try:
            return prompts.save(prompt_id, body.content)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    return router
