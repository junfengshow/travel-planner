"""模型配置接口。FastAPI 根据 Pydantic 模型解析和返回配置，并把校验错误映射为 HTTP 422。"""

from fastapi import APIRouter, HTTPException, Response

from .settings import ModelSettings, SettingsInput, SettingsView, settings_view


def model_settings_router(settings: ModelSettings) -> APIRouter:
    router = APIRouter(prefix="/settings/model")

    @router.get("")
    def read_model(response: Response) -> SettingsView:
        response.headers["Cache-Control"] = "no-store"
        return settings_view(settings.current())

    @router.put("")
    def save_model(body: SettingsInput, response: Response) -> SettingsView:
        response.headers["Cache-Control"] = "no-store"
        try:
            return settings.save(body)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    return router
