import os
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, Field, HttpUrl, SecretStr


class LangfuseSettingsInput(BaseModel):
    base_url: SecretStr | None = Field(default=None, max_length=2083)
    public_key: SecretStr | None = None
    secret_key: SecretStr | None = None
    clear_keys: bool = False


class LangfuseSettingsView(BaseModel):
    address_configured: bool
    configured: bool


@dataclass(frozen=True)
class LangfuseConfig:
    base_url: str = field(default="", repr=False)
    public_key: str = field(default="", repr=False)
    secret_key: str = field(default="", repr=False)

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.public_key and self.secret_key)

    def view(self) -> LangfuseSettingsView:
        return LangfuseSettingsView(address_configured=bool(self.base_url), configured=self.configured)


def normalize_base_url(value: str) -> str:
    try:
        url = HttpUrl(value.strip())
    except ValueError as error:
        raise ValueError("请输入有效的 Langfuse 服务地址。") from error
    if url.username is not None or url.password is not None or url.query is not None or url.fragment is not None:
        raise ValueError("Langfuse 地址不能包含凭据、查询参数或片段。")
    return str(url).rstrip("/")


def valid_key(key: str) -> bool:
    return bool(key and len(key) <= 4096 and key.isascii() and key.isprintable() and not any(c.isspace() for c in key))


def environment_config() -> LangfuseConfig:
    address = os.getenv("LANGFUSE_BASE_URL") or os.getenv("LANGFUSE_HOST")
    if not address:
        return LangfuseConfig()
    try:
        base_url = normalize_base_url(address)
    except ValueError:
        return LangfuseConfig()
    public_key = os.getenv("LANGFUSE_PUBLIC_KEY", "").strip()
    secret_key = os.getenv("LANGFUSE_SECRET_KEY", "").strip()
    if valid_key(public_key) and ":" not in public_key and valid_key(secret_key):
        return LangfuseConfig(base_url, public_key, secret_key)
    return LangfuseConfig(base_url)


class LangfuseSettings:
    def __init__(self, filename: Path):
        self.filename = filename
        self.filename.touch(mode=0o600, exist_ok=True)
        self.filename.chmod(0o600)
        with closing(sqlite3.connect(self.filename)) as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS langfuse_settings (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    base_url TEXT NOT NULL, public_key TEXT NOT NULL, secret_key TEXT NOT NULL
                )
            """)

    @staticmethod
    def read(connection: sqlite3.Connection) -> LangfuseConfig | None:
        row = connection.execute("SELECT base_url, public_key, secret_key FROM langfuse_settings WHERE id = 1").fetchone()
        return LangfuseConfig(*row) if row else None

    def current(self) -> LangfuseConfig:
        with closing(sqlite3.connect(self.filename)) as connection:
            return self.read(connection) or environment_config()

    def save(self, settings: LangfuseSettingsInput) -> LangfuseConfig:
        address = settings.base_url.get_secret_value().strip() if settings.base_url else ""
        requested_url = normalize_base_url(address) if address else ""
        public_key = settings.public_key.get_secret_value().strip() if settings.public_key else ""
        secret_key = settings.secret_key.get_secret_value().strip() if settings.secret_key else ""
        if public_key or secret_key:
            if settings.clear_keys:
                raise ValueError("请选择更新或清除密钥。")
            if not public_key or not secret_key:
                raise ValueError("请同时填写 Public Key 和 Secret Key。")
            if not valid_key(public_key) or ":" in public_key or not valid_key(secret_key):
                raise ValueError("Langfuse 密钥格式无效。")
        with closing(sqlite3.connect(self.filename)) as connection, connection:
            connection.execute("PRAGMA secure_delete = ON")
            connection.execute("BEGIN IMMEDIATE")
            current = self.read(connection) or environment_config()
            # 地址留空时沿用后端保存的值，浏览器只需要读取配置状态。
            base_url = requested_url or current.base_url
            if not base_url:
                raise ValueError("请填写 Langfuse 服务地址。")
            if not public_key and not settings.clear_keys:
                if base_url == current.base_url:
                    return current
                if current.configured:
                    # 更换实例时，旧凭据只能继续用于原地址。
                    raise ValueError("更换地址时，请同时填写新实例的两把密钥，或选择清除密钥。")
            connection.execute("""
                INSERT INTO langfuse_settings (id, base_url, public_key, secret_key) VALUES (1, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    base_url = excluded.base_url, public_key = excluded.public_key, secret_key = excluded.secret_key
            """, (base_url, public_key, secret_key))
        return LangfuseConfig(base_url, public_key, secret_key)
