"""Chat Completions 客户端。HTTPX 负责异步 HTTP 请求和读流，Pydantic 校验模型服务的响应。"""

import os
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, Field, HttpUrl, ValidationError, field_validator

DEEPSEEK_URL = "https://api.deepseek.com"


@dataclass(frozen=True)
class ModelConfig:
    base_url: str
    model: str
    key: str = field(repr=False)

    @property
    def endpoint(self) -> str:
        return f"{self.base_url}/chat/completions"

    @property
    def deepseek(self) -> bool:
        return url_origin(self.base_url) == url_origin(DEEPSEEK_URL)

    @property
    def enabled(self) -> bool:
        return bool(self.base_url and self.model and (self.key or not self.deepseek))


class ToolFunction(BaseModel):
    name: str = Field(min_length=1)
    arguments: str


class ToolCall(BaseModel):
    id: str = Field(min_length=1)
    type: str
    function: ToolFunction


class Message(BaseModel):
    content: str | None = None
    tool_calls: list[ToolCall] | None = None


class Choice(BaseModel):
    message: Message


class Completion(BaseModel):
    choices: list[Choice] = Field(min_length=1)


def function_tool(name: str, description: str, parameters: dict) -> dict:
    return {
        "type": "function",
        "function": {"name": name, "description": description, "parameters": parameters},
    }


def normalize_url(value: str) -> str:
    value = value.strip()
    if not value:
        return ""
    try:
        url = HttpUrl(value)
    except ValueError as error:
        raise ValueError("请输入有效的 HTTP 或 HTTPS 地址。") from error
    if (
        url.username is not None
        or url.password is not None
        or url.query is not None
        or url.fragment is not None
    ):
        raise ValueError("模型地址不能包含凭据、查询参数或片段。")
    # 兼容填入完整接口地址的配置。ModelConfig.endpoint 会统一补上接口路径。
    return str(url).rstrip("/").removesuffix("/chat/completions").rstrip("/")


def url_origin(value: str) -> tuple | None:
    if not value:
        return None
    url = urlsplit(value)
    port = url.port if url.port is not None else (443 if url.scheme == "https" else 80)
    return url.scheme, url.hostname, port


def environment_model(environment: Mapping[str, str] | None = None) -> ModelConfig:
    settings = os.environ if environment is None else environment
    provided_url = settings.get("TRAVEL_AGENT_MODEL_URL", "").strip()
    base_url = normalize_url(provided_url or DEEPSEEK_URL)
    deepseek = url_origin(base_url) == url_origin(DEEPSEEK_URL)
    model = settings.get("TRAVEL_AGENT_MODEL_NAME", "").strip() or (
        "deepseek-flash" if deepseek else ""
    )
    # 通用密钥只发送给显式填写的地址，DeepSeek 密钥只发送到官方 HTTPS 服务。
    key = settings.get("TRAVEL_AGENT_MODEL_TOKEN", "").strip() if provided_url else ""
    if deepseek:
        key = key or settings.get("DEEPSEEK_API_KEY", "").strip()
    return ModelConfig(base_url, model, key)


def model_config(environment: Mapping[str, str] | None = None) -> ModelConfig | None:
    config = environment_model(environment)
    return config if config.enabled else None


def _request(config: ModelConfig, messages: list[dict], tools: list[dict]) -> dict:
    payload = {
        "model": config.model,
        "messages": messages,
        "tools": tools,
        "tool_choice": "auto",
        "max_tokens": 5500,
    }
    if config.deepseek:
        payload["thinking"] = {"type": "disabled"}
    headers = {"Authorization": f"Bearer {config.key}"} if config.key else {}
    return {"json": payload, "headers": headers}


async def ask_model(
    client: httpx.AsyncClient, config: ModelConfig, messages: list[dict], tools: list[dict]
) -> Message:
    # 行程生成接口按轮次读取模型返回的完整消息，聊天接口则使用下面的 stream_model。
    response = await client.post(config.endpoint, **_request(config, messages, tools))
    response.raise_for_status()
    return Completion.model_validate(response.json()).choices[0].message


class FunctionDelta(BaseModel):
    name: str = ""
    arguments: str = ""


class ToolDelta(BaseModel):
    index: int
    id: str | None = None
    function: FunctionDelta | None = None


class MessageDelta(BaseModel):
    content: str | None = None
    tool_calls: list[ToolDelta] | None = None


class StreamChoice(BaseModel):
    delta: MessageDelta
    finish_reason: str | None = None


class TokenUsage(BaseModel):
    prompt_tokens: int | None = Field(default=None, ge=0)
    completion_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)


class CompletionFrame(BaseModel):
    choices: list[StreamChoice]
    error: dict | None = None
    usage: TokenUsage | None = None

    @field_validator("usage", mode="wrap")
    @classmethod
    def optional_usage(cls, value, validate):
        # 用量可缺省。兼容服务的用量字段格式异常时，正文和工具调用仍可继续解析。
        try:
            return validate(value)
        except ValidationError:
            return None


async def stream_model(
    client: httpx.AsyncClient, config: ModelConfig, messages: list[dict], tools: list[dict]
) -> AsyncIterator[str | Message | TokenUsage]:
    # 第一步，打开 HTTPX 流并检查媒体类型，响应体随后逐行读取。
    request = _request(config, messages, tools)
    request["json"]["stream"] = True
    text: list[str] = []
    calls: dict[int, ToolCall] = {}
    finish_reason = None
    async with _usage_stream(client, config.endpoint, request) as response:
        response.raise_for_status()
        if "text/event-stream" not in response.headers.get("content-type", ""):
            raise ValueError("模型服务未返回 SSE。")
        # 第二步，立即返回文本和用量，工具参数的各个片段暂存在 calls 中。
        async for data in _frame_data(response):
            if data == "[DONE]":
                break
            frame = CompletionFrame.model_validate_json(data)
            if frame.usage and frame.usage.model_dump(exclude_none=True):
                yield frame.usage
            if frame.error is not None:
                raise ValueError("模型服务中断了回复。")
            for choice in frame.choices:
                if choice.finish_reason:
                    finish_reason = choice.finish_reason
                delta = choice.delta
                if delta.content:
                    text.append(delta.content)
                    yield delta.content
                # 同一轮可能并行调用多个工具，参数片段按 index 拼接后再解析 JSON。
                for part in delta.tool_calls or []:
                    if part.index not in calls:
                        calls[part.index] = ToolCall.model_construct(
                            id="",
                            type="function",
                            function=ToolFunction.model_construct(name="", arguments=""),
                        )
                    call = calls[part.index]
                    if part.id:
                        call.id = part.id
                    if part.function:
                        call.function.name += part.function.name
                        call.function.arguments += part.function.arguments

    # 第三步，确认模型正常结束，再用 Pydantic 校验拼好的工具调用并返回完整消息。
    if finish_reason not in {"stop", "tool_calls"}:
        raise ValueError("模型服务未完整结束回复。")
    completed = [ToolCall.model_validate(calls[i].model_dump()) for i in sorted(calls)]
    yield Message(content="".join(text) or None, tool_calls=completed or None)


@asynccontextmanager
async def _usage_stream(client: httpx.AsyncClient, url: str, request: dict):
    request["json"]["stream_options"] = {"include_usage": True}
    async with client.stream("POST", url, **request) as response:
        if response.status_code not in (400, 422):
            yield response
            return
        body = (await response.aread()).lower()
        if b"stream_options" not in body and b"include_usage" not in body:
            yield response
            return

    # 部分兼容服务拒绝用量选项，去掉该选项重新打开流。
    request["json"].pop("stream_options")
    async with client.stream("POST", url, **request) as response:
        yield response


async def _frame_data(response: httpx.Response) -> AsyncIterator[str]:
    lines = []
    # HTTPX 负责解码和分行。SSE 以空行分隔事件，同一事件的多行 data 合并后再解析。
    async for line in response.aiter_lines():
        if line.startswith("data:"):
            lines.append(line[5:].lstrip(" "))
        elif not line and lines:
            yield "\n".join(lines)
            lines.clear()
    if lines:
        yield "\n".join(lines)
