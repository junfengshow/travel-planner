"""模型配置通过 SQLite 持久化。Pydantic 校验设置输入，公开响应只返回密钥配置状态。"""

import sqlite3
from contextlib import closing
from pathlib import Path

from pydantic import BaseModel, Field, SecretStr

from .client import ModelConfig, normalize_url, url_origin


# SecretStr 会遮盖密钥的字符串表示，保存时才显式取出原值。
class SettingsInput(BaseModel):
    base_url: str = Field(max_length=2083)
    model: str = Field(max_length=200)
    api_key: SecretStr | None = None


class SettingsView(BaseModel):
    base_url: str
    model: str
    key_configured: bool
    enabled: bool


def settings_view(config: ModelConfig) -> SettingsView:
    return SettingsView(
        base_url=config.base_url,
        model=config.model,
        key_configured=bool(config.key),
        enabled=config.enabled,
    )


class ModelSettings:
    def __init__(self, path: Path, defaults: ModelConfig):
        self.path = path
        self.defaults = defaults
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch(mode=0o600, exist_ok=True)
        self.path.chmod(0o600)
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS model_settings (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    base_url TEXT NOT NULL, model TEXT NOT NULL, api_key TEXT
                )
            """)

    def _effective(self, row: tuple[str, str, str | None] | None) -> ModelConfig:
        # 首次配置前沿用环境变量。已有配置时，仅允许同源地址继承环境密钥。
        if row is None:
            return self.defaults
        base_url, model, key = row
        if key is None and url_origin(base_url) == url_origin(self.defaults.base_url):
            key = self.defaults.key
        return ModelConfig(base_url, model, key or "")

    @staticmethod
    def _read(connection: sqlite3.Connection) -> tuple[str, str, str | None] | None:
        return connection.execute(
            "SELECT base_url, model, api_key FROM model_settings WHERE id = 1"
        ).fetchone()

    def current(self) -> ModelConfig:
        with closing(sqlite3.connect(self.path)) as connection:
            return self._effective(self._read(connection))

    def active(self) -> ModelConfig | None:
        config = self.current()
        return config if config.enabled else None

    def save(self, body: SettingsInput) -> SettingsView:
        # 第一步，校验地址、模型名和密钥后，再开启写事务。
        base_url, model = normalize_url(body.base_url), body.model.strip()
        if bool(base_url) != bool(model):
            raise ValueError("请同时填写模型地址和模型 ID，或同时留空。")
        key = body.api_key.get_secret_value().strip() if body.api_key else ""
        if key and (
            len(key) > 4096
            or not key.isascii()
            or any(char.isspace() or not char.isprintable() for char in key)
        ):
            raise ValueError("API Key 格式无效。")
        if key and not base_url:
            raise ValueError("保存 API Key 前请填写模型地址和模型 ID。")

        # 第二步，在同一事务里读取旧值并更新，确保密钥继承判断依据本次写入前的配置。
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("PRAGMA secure_delete = ON")
            connection.execute("BEGIN IMMEDIATE")
            previous = self._read(connection)
            current = self._effective(previous)
            # 条件 1，填写了与原配置同源的地址。条件 2，请求省略 api_key。两项都满足时保留旧值。
            # SQL NULL 表示允许继承同源环境密钥，空字符串会覆盖环境密钥。
            if (
                base_url
                and "api_key" not in body.model_fields_set
                and url_origin(base_url) == url_origin(current.base_url)
            ):
                key = previous[2] if previous is not None else None
            row = (base_url, model, key)
            connection.execute(
                """
                INSERT INTO model_settings (id, base_url, model, api_key) VALUES (1, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    base_url = excluded.base_url, model = excluded.model, api_key = excluded.api_key
            """,
                row,
            )
        return settings_view(self._effective(row))
