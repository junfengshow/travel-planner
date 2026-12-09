"""聊天接口。FastAPI Depends 每次请求读取模型配置和提示词，StreamingResponse 发送 SSE。"""

from typing import Annotated
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from ..agent_config.prompts import AgentPrompts, PromptSettings
from ..execution.recorder import ExecutionRecorder, SessionDeleted
from ..execution.store import ExecutionStore
from ..llm.client import ModelConfig
from ..llm.settings import ModelSettings
from .schemas import ChatRequest
from .streaming import stream_chat


def chat_router(
    settings: ModelSettings,
    prompts: PromptSettings,
    executions: ExecutionStore,
    model_transport: httpx.AsyncBaseTransport | None,
) -> APIRouter:
    router = APIRouter()

    @router.post("/chat", response_class=StreamingResponse)
    def chat(
        request: ChatRequest,
        config: Annotated[ModelConfig | None, Depends(settings.active)],
        instructions: Annotated[AgentPrompts, Depends(prompts.current)],
    ) -> StreamingResponse:
        # 先创建执行记录。如果会话已删除，在响应流开始前返回 HTTP 410。
        session_id = request.session_id or uuid4()
        try:
            trace = ExecutionRecorder(session_id, request.messages[-1].content, executions)
        except SessionDeleted as error:
            raise HTTPException(410, "该会话已删除，请新建对话。") from error
        return StreamingResponse(
            stream_chat(request, config, model_transport, prompts=instructions, trace=trace),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "X-Accel-Buffering": "no",
                "X-Travel-Session-Id": str(session_id),
            },
        )

    return router
