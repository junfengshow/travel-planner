from dataclasses import dataclass

import httpx
from pydantic import JsonValue

from travel.model_settings import DEEPSEEK_FLASH, ModelConfig


@dataclass(frozen=True)
class ChatAnswer:
    content: str
    usage: JsonValue = None


def json_chat_payload(config: ModelConfig, messages: list[dict[str, str]], max_tokens: int | None = None) -> dict:
    payload = {
        "model": config.model,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": messages,
    }
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens
    if config.is_deepseek and config.model == DEEPSEEK_FLASH:
        # Flash 默认启用推理。结构化任务使用直接输出，缩短等待时间。
        payload["thinking"] = {"type": "disabled"}
        payload.setdefault("max_tokens", 512)
    return payload


async def complete_chat(client: httpx.AsyncClient, config: ModelConfig, payload: dict) -> ChatAnswer:
    headers = {"Authorization": f"Bearer {config.api_key}"} if config.api_key else {}
    response = await client.post(f"{config.base_url}/chat/completions", headers=headers, json=payload)
    response.raise_for_status()
    result = response.json()
    content = result["choices"][0]["message"]["content"]
    if not isinstance(content, str):
        raise ValueError("LLM 响应缺少文本内容。")
    return ChatAnswer(content, result.get("usage"))
