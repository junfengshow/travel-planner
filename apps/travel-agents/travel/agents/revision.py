import re
from collections.abc import Callable

import httpx

from travel.agents.revision_prompt import DEFAULT_SYSTEM_PROMPT
from travel.chat_model import complete_chat, json_chat_payload
from travel.logs.execution import safe_payload, trace_step
from travel.model_settings import ModelConfig
from travel.models import Adjustment, Version

AREAS = ("湖滨", "武林", "清河坊", "西湖西线", "城东")


class RevisionInterpreter:
    def __init__(self, read_prompt: Callable[[], str] | None = None):
        self.read_prompt = read_prompt

    async def run(self, text: str, version: Version, config: ModelConfig) -> Adjustment:
        with trace_step("agent", "interpret_revision", {"text": text}) as step:
            if config.enabled:
                try:
                    adjustment = await self.model(text, version, config)
                except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError):
                    if step is not None:
                        step.status = "fallback"
                else:
                    if step is not None:
                        step.output = safe_payload({"engine": "llm", "adjustment": adjustment})
                    return adjustment
            adjustment = self.rules(text, version)
            if step is not None:
                step.output = safe_payload({"engine": "local-rules", "adjustment": adjustment})
            return adjustment

    async def model(self, text: str, version: Version, config: ModelConfig) -> Adjustment:
        choices = {item.id: item.name for item in
                   [*version.pools.transport, *version.pools.stay, *version.pools.activity]}
        system_prompt = self.read_prompt() if self.read_prompt else DEFAULT_SYSTEM_PROMPT
        payload = json_chat_payload(config, [
            {"role": "system", "content": f"{system_prompt} 候选：{choices}"},
            {"role": "user", "content": text},
        ])
        with trace_step("tool", "llm", {"url": config.base_url, **payload}) as step:
            async with httpx.AsyncClient(timeout=8) as client:
                answer = await complete_chat(client, config, payload)
            if step is not None:
                step.output = safe_payload({"content": answer.content, "usage": answer.usage})
            return Adjustment.model_validate_json(answer.content)

    @staticmethod
    def rules(text: str, version: Version) -> Adjustment:
        cheaper = any(word in text for word in ("便宜", "省钱", "低价", "降价", "省一点"))
        if "预算" in text and (match := re.search(r"预算[^0-9]*([0-9][0-9,，]*)\s*(万)?", text)):
            amount = int(re.sub("[,，]", "", match[1])) * (10000 if match[2] else 1)
            return Adjustment(scope="budget", budget_yuan=amount)
        if any(word in text for word in ("酒店", "住宿", "住到", "换房")):
            area = next((area for area in AREAS if area in text), None)
            target = next((item.id for item in version.pools.stay if item.name in text), None)
            return Adjustment(scope="stay", area=area, cheaper=cheaper, target_id=target,
                              clear_hotel_filters=any(word in text for word in ("放宽", "不限", "取消限制")))
        if any(word in text for word in ("高铁", "火车", "航班", "机票", "飞机", "交通", "班次")):
            mode = "train" if "高铁" in text or "火车" in text else (
                "flight" if "飞机" in text or "航班" in text or "机票" in text else None)
            return Adjustment(scope="transport", cheaper=cheaper, mode=mode)
        match = re.search(r"(?:第\s*([一二三四五1-5])\s*天|day\s*([1-5]))", text, re.IGNORECASE)
        day = None
        if match:
            marker = match[1] or match[2]
            day = int(marker) if marker.isdigit() else "一二三四五".index(marker) + 1
        names = sorted([*version.plan.activities, *version.pools.activity], key=lambda item: -len(item.name))
        if changed := re.search(r"(?:把|将)?(.+?)(?:换成|改成)(.+)", text):
            original = next((item.id for item in names if item.name in changed[1]), None)
            replacement = next((item.id for item in names if item.name in changed[2]), None)
            if original or replacement:
                if original and day is None:
                    day = next((index for index, date in enumerate(version.plan.days, 1)
                                if any(event.item_id == original for event in date.events)), None)
                return Adjustment(scope="activity", day=day, replace_id=original, target_id=replacement,
                                  cheaper=cheaper)
        if day or any(word in text for word in ("活动", "景点", "轻松", "少走", "少安排", "休息")):
            return Adjustment(scope="activity", day=day, cheaper=cheaper,
                              lighter=any(word in text for word in ("轻松", "少", "休息", "放慢")))
        raise ValueError("请说明想修改的项目，例如「换一家便宜的酒店」「第二天轻松一点」或「把总预算改成 9000」。")
