"""FastAPI 行程接口。Pydantic 校验请求字段，路由补充与当前日期相关的业务校验。"""

from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException

from ..agent_config.prompts import AgentPrompts, PromptSettings
from ..llm.client import ModelConfig
from ..llm.settings import ModelSettings
from .agent import PlanningError, plan_trip
from .catalog import CITIES
from .schemas import Capabilities, Itinerary, TripRequest, validate_dates


def planning_router(
    settings: ModelSettings,
    prompts: PromptSettings,
    model_transport: httpx.AsyncBaseTransport | None,
) -> APIRouter:
    router = APIRouter()

    @router.get("/capabilities")
    def capabilities() -> Capabilities:
        return Capabilities(
            model_enabled=settings.active() is not None, local_destinations=list(CITIES)
        )

    @router.post("/itinerary")
    async def itinerary(
        trip: TripRequest,
        config: Annotated[ModelConfig | None, Depends(settings.active)],
        instructions: Annotated[AgentPrompts, Depends(prompts.current)],
    ) -> Itinerary:
        try:
            validate_dates(trip)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        try:
            return await plan_trip(
                trip, config, model_transport, instructions=instructions.planning
            )
        except PlanningError as error:
            raise HTTPException(error.status, str(error)) from error

    return router
