import os
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, Field, HttpUrl, SecretStr

DEEPSEEK_HOST = "api.deepseek.com"
DEEPSEEK_URL = f"https://{DEEPSEEK_HOST}"
DEEPSEEK_FLASH = "deepseek-flash"


class ModelSettingsInput(BaseModel):
    base_url: str = Field(max_length=2083)
    model: str = Field(max_length=200)
    api_key: SecretStr | None = None


class ModelSettingsView(BaseModel):
    base_url: str
    model: str
    key_configured: bool


@dataclass(frozen=True)
class ModelConfig:
    base_url: str = ""
    model: str = ""
    api_key: str | None = field(default=None, repr=False)

    @property
    def is_deepseek(self) -> bool:
        return bool(self.base_url and HttpUrl(self.base_url).host == DEEPSEEK_HOST)

    @property
    def enabled(self) -> bool:
        return bool(self.base_url and self.model and (self.api_key or not self.is_deepseek))

    def view(self) -> ModelSettingsView:
        return ModelSettingsView(base_url=self.base_url, model=self.model, key_configured=bool(self.api_key))


def normalize_url(value: str) -> str:
    value = value.strip()
    if not value:
        return ""
    try:
        url = HttpUrl(value)
    except ValueError as error:
        raise ValueError("请输入有效的 HTTP 或 HTTPS 地址。") from error
    if url.username or url.password or url.query is not None or url.fragment is not None:
        raise ValueError("LLM 地址不能包含凭据、查询参数或片段。")
    return str(url).rstrip("/").removesuffix("/chat/completions").rstrip("/")


def origin(value: str) -> tuple | None:
    if not value:
        return None
    url = HttpUrl(value)
    return url.scheme, url.host, url.port


def environment_model_config() -> ModelConfig:
    configured_url = os.getenv("TRAVEL_MODEL_URL")
    try:
        base_url = normalize_url(DEEPSEEK_URL if configured_url is None else configured_url)
    except ValueError:
        base_url = ""
    official_deepseek = origin(base_url) == origin(DEEPSEEK_URL)
    model = os.getenv("TRAVEL_MODEL_NAME", DEEPSEEK_FLASH if official_deepseek else "").strip()
    # 通用 Key 只随显式配置的地址使用；DeepSeek Key 仅用于官方 HTTPS 地址。
    token = os.getenv("TRAVEL_MODEL_TOKEN") if configured_url and base_url else None
    if official_deepseek:
        token = token or os.getenv("DEEPSEEK_API_KEY")
    return ModelConfig(base_url, model, token)


class ModelSettings:
    def __init__(self, filename: Path, environment: ModelConfig | None = None):
        self.filename = filename
        self.filename.touch(mode=0o600, exist_ok=True)
        self.filename.chmod(0o600)
        with closing(sqlite3.connect(self.filename)) as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS model_settings (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    base_url TEXT NOT NULL, model TEXT NOT NULL, api_key TEXT
                )
            """)
        self.environment = environment if environment is not None else environment_model_config()

    @staticmethod
    def read(connection) -> ModelConfig | None:
        row = connection.execute("SELECT base_url, model, api_key FROM model_settings WHERE id = 1").fetchone()
        return ModelConfig(*row) if row else None

    def effective(self, saved: ModelConfig | None) -> ModelConfig:
        if saved is None:
            return self.environment
        # 数据库中的 NULL 表示可继承同源环境变量，空串表示明确清除。
        if saved.api_key is None and origin(saved.base_url) == origin(self.environment.base_url):
            return ModelConfig(saved.base_url, saved.model, self.environment.api_key)
        return saved

    def current(self) -> ModelConfig:
        with closing(sqlite3.connect(self.filename)) as connection:
            return self.effective(self.read(connection))

    def save(self, settings: ModelSettingsInput) -> ModelConfig:
        base_url, model = normalize_url(settings.base_url), settings.model.strip()
        if bool(base_url) != bool(model):
            raise ValueError("请同时填写 LLM 地址和模型，或同时留空。")
        has_key_update = "api_key" in settings.model_fields_set
        key = settings.api_key.get_secret_value().strip() if settings.api_key else ""
        if key and (len(key) > 4096 or not key.isascii() or any(char.isspace() or not char.isprintable() for char in key)):
            raise ValueError("LLM Key 格式无效。")
        if key and not base_url:
            raise ValueError("保存 LLM Key 前请填写地址和模型。")

        with closing(sqlite3.connect(self.filename)) as connection, connection:
            connection.execute("PRAGMA secure_delete = ON")
            connection.execute("BEGIN IMMEDIATE")
            previous = self.read(connection)
            # 地址换到不同源时，只使用本次提交的新 Key，避免把旧凭据发给其他服务。
            if not has_key_update and base_url:
                current = previous or self.environment
                if origin(base_url) == origin(current.base_url):
                    key = previous.api_key if previous else None
            saved = ModelConfig(base_url, model, key)
            connection.execute("""
                INSERT INTO model_settings (id, base_url, model, api_key) VALUES (1, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    base_url = excluded.base_url, model = excluded.model, api_key = excluded.api_key
            """, (saved.base_url, saved.model, saved.api_key))
        return self.effective(saved)
