from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = re.compile(r"[a-z][a-z0-9_]{0,34}")
ROLES = {"owner", "operator", "reviewer", "developer", "viewer"}


class Problem(Exception):
    def __init__(self, message: str, status: int = 422):
        self.status, self.message = status, message
        super().__init__(message)


def digest(value: object) -> str:
    content = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(content.encode()).hexdigest()


def uid(prefix="T") -> str:
    return prefix + "-" + secrets.token_hex(10)


@dataclass(frozen=True)
class Actor:
    space: str
    name: str
    role: str

    def require(self, *roles: str):
        if self.role != "owner" and self.role not in roles:
            raise Problem("当前身份没有此操作权限。", 403)


@dataclass(frozen=True)
class Settings:
    db_password: str = field(repr=False)
    redis_password: str = field(repr=False)
    schema: str = "desk"
    db_host: str = "127.0.0.1"
    db_port: int = 5432
    redis_host: str = "127.0.0.1"
    redis_port: int = 6379
    lease: int = 20
    model: str = ""
    model_url: str = ""
    demo: bool = True
    auth: str = field(repr=False, default="")
    bundle: str = ""

    def __post_init__(self):
        if (
            not NAME.fullmatch(self.schema)
            or self.schema in ("public", "information_schema")
            or self.schema.startswith("pg_")
        ):
            raise ValueError("请设置独立的 RELAY_SCHEMA。")
        if not self.db_password or not self.redis_password:
            raise ValueError("请在项目目录执行 python3 manage.py setup 并加载环境变量。")
        if not 2 <= self.lease <= 600:
            raise ValueError("任务租约需在 2 至 600 秒内。")
        if self.model_url and (
            not self.model
            or not re.fullmatch(
                r"http://(?:127\.0\.0\.1|localhost|host\.docker\.internal|inference):[0-9]{2,5}/v1",
                self.model_url,
            )
        ):
            raise ValueError("模型服务需为已配置的本机地址，带端口及 /v1 路径。")
        if self.bundle and not NAME.fullmatch(self.bundle):
            raise ValueError("扩展名应为 extensions 下的模块名。")

    @property
    def stream(self) -> str:
        return f"relay:{self.schema}:tasks"

    def channel(self, kind: str) -> str:
        if kind == "task":
            return self.stream
        if kind == "replay":
            return f"relay:{self.schema}:replays"
        raise ValueError("任务队列类型无效。")

    @classmethod
    def env(cls):
        def read(key, default=""):
            return os.environ.get("RELAY_" + key, default)

        return cls(
            db_password=read("DB_PASSWORD"),
            redis_password=read("REDIS_PASSWORD"),
            schema=read("SCHEMA", "desk"),
            db_host=read("DB_HOST", "127.0.0.1"),
            db_port=int(read("DB_PORT", "5432")),
            redis_host=read("REDIS_HOST", "127.0.0.1"),
            redis_port=int(read("REDIS_PORT", "6379")),
            lease=int(read("LEASE", "20")),
            model=read("MODEL"),
            model_url=read("MODEL_URL").rstrip("/"),
            demo=read("DEMO", "1") == "1",
            auth=read("AUTH"),
            bundle=read("BUNDLE"),
        )


def identities(raw: str) -> dict[str, Actor]:
    if not raw:
        return {}
    try:
        records = json.loads(raw)
        if not isinstance(records, list) or not records:
            raise ValueError
        result = {}
        for item in records:
            who = Actor(item["space"], item["name"], item["role"])
            token = item["token"]
            if (
                not NAME.fullmatch(who.space)
                or who.role not in ROLES
                or not isinstance(who.name, str)
                or not 1 <= len(who.name) <= 40
                or not re.fullmatch(r"[A-Za-z0-9_-]{24,160}", token)
                or token in result
            ):
                raise ValueError
            result[token] = who
        return result
    except (TypeError, ValueError, KeyError) as exc:
        raise ValueError("RELAY_AUTH 需要非空账号列表和互不重复的令牌。") from exc


def identify(users, header, space):
    if users:
        if header.startswith("Bearer ") and header.isascii():
            for token, actor in users.items():
                if hmac.compare_digest(token, header[7:]):
                    return actor
        raise Problem("需要有效的访问凭证。", 401)
    if space not in ("demo", "mine"):
        raise Problem("空间不存在。", 404)
    return Actor(space, "本机用户", "owner")
