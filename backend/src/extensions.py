import json
import re
import sqlite3
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

import yaml
from pydantic import AfterValidator, BaseModel, Field, StringConstraints, TypeAdapter, ValidationError

from .database import connect, utc_now
from .errors import ApiError

NAME_PATTERN = r"^[a-z0-9][a-z0-9_-]{0,31}$"
NAME = Annotated[str, StringConstraints(strip_whitespace=True, pattern=NAME_PATTERN)]


def _http_url(value: str) -> str:
    url = urlsplit(value)
    if (url.scheme not in {"http", "https"} or not url.hostname or url.username is not None
            or url.password is not None or url.fragment or any(char.isspace() for char in value)):
        raise ValueError("请输入有效的 HTTP(S) MCP 地址。")
    _ = url.port  # Raises for an invalid explicit port.
    return value


def _absolute_directory(value: str) -> str:
    if not Path(value).is_absolute():
        raise ValueError("工作目录须为绝对路径。")
    return value


Value = Annotated[str, StringConstraints(max_length=1024, pattern=r"^[^\x00\r\n]*$")]
EnvKey = Annotated[str, StringConstraints(max_length=96, pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")]
HeaderKey = Annotated[str, StringConstraints(max_length=96, pattern=r"^[!#$%&'*+.^_`|~0-9A-Za-z-]+$")]


class HttpConfig(BaseModel):
    transport: Literal["streamable-http"]
    url: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2048), AfterValidator(_http_url)]
    headers: Annotated[dict[HeaderKey, Value], Field(max_length=12)] = Field(default_factory=dict)


class StdioConfig(BaseModel):
    transport: Literal["stdio"]
    command: Annotated[Value, StringConstraints(strip_whitespace=True, min_length=1)]
    args: Annotated[list[Value], Field(max_length=24)] = Field(default_factory=list)
    cwd: Annotated[Value, StringConstraints(strip_whitespace=True), AfterValidator(_absolute_directory)] | None = None
    env: Annotated[dict[EnvKey, Value], Field(max_length=12)] = Field(default_factory=dict)


class McpInstall(BaseModel):
    kind: Literal["mcp"]
    name: NAME
    config: Annotated[HttpConfig | StdioConfig, Field(discriminator="transport")]


class SkillInstall(BaseModel):
    kind: Literal["skill"]
    markdown: Annotated[str, StringConstraints(max_length=48000)]


class SkillMetadata(BaseModel):
    name: Annotated[str, StringConstraints(max_length=32, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")]
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1024)]
    disable_model: bool = Field(False, alias="disable-model-invocation", strict=True)
    user_invocable: bool = Field(True, alias="user-invocable", strict=True)


INSTALLATION = TypeAdapter(Annotated[McpInstall | SkillInstall, Field(discriminator="kind")])


def parse_installation(data: object) -> tuple[str, str, dict]:
    try:
        request = INSTALLATION.validate_python(data)
    except ValidationError as error:
        raise ApiError("扩展配置有误。请检查标识、连接参数或 SKILL.md 的长度。") from error
    if isinstance(request, McpInstall):
        return request.kind, request.name, request.config.model_dump(exclude_none=True)
    source = request.markdown.removeprefix("\ufeff").replace("\r\n", "\n")
    match = re.fullmatch(r"---[^\S\n]*\n([\s\S]*?)\n---[^\S\n]*\n([\s\S]*)", source)
    if not match or not match[2].strip():
        raise ApiError("SKILL.md 需要 YAML 元数据和指令正文。")
    try:
        if any(isinstance(token, yaml.tokens.AliasToken) for token in yaml.scan(match[1])):
            raise ValueError("YAML aliases are unsupported")
        metadata = SkillMetadata.model_validate(yaml.safe_load(match[1]))
    except (yaml.YAMLError, ValueError, RecursionError) as error:
        raise ApiError("请检查 SKILL.md 的 name、description 和可选的调用开关。") from error
    if metadata.disable_model and not metadata.user_invocable:
        raise ApiError("Skill 至少需要允许自动调用或手动调用中的一种。")
    return "skill", metadata.name, {
        "description": metadata.description,
        "content": match[2].strip(),
        "invocation": {
            "modelInvocable": not metadata.disable_model,
            "userInvocable": metadata.user_invocable,
        },
    }


def _entry(row: sqlite3.Row) -> dict:
    return {
        "kind": row["kind"], "name": row["name"], "enabled": bool(row["enabled"]), "audience": row["audience"],
        "config": json.loads(row["config"]),
    }


def summary(extension: dict) -> dict:
    fields = {key: extension[key] for key in ("kind", "name", "enabled", "audience")}
    config = extension["config"]
    if extension["kind"] == "skill":
        return {**fields, "description": config["description"], "invocation": config["invocation"]}
    if config["transport"] == "stdio":
        target = config["command"]
    else:
        url = urlsplit(config["url"])
        target = f"{url.scheme}://{url.netloc}{url.path or '/'}"
    return {**fields, "transport": config["transport"], "target": target}


class Extensions:
    def __init__(self, filename: Path):
        self.filename = filename

    def list(self, *, enabled_only: bool = False) -> list[dict]:
        query = "SELECT * FROM extensions"
        if enabled_only:
            query += " WHERE enabled = 1"
        with connect(self.filename) as db:
            return [_entry(row) for row in db.execute(query + " ORDER BY kind, name")]

    def available(self, user):
        audience = {"all"}
        if user:
            audience.add("member")
            if user["role"] != "customer":
                audience.add("staff")
        return [entry for entry in self.list(enabled_only=True) if entry["audience"] in audience]

    def get(self, kind: str, name: str) -> dict:
        with connect(self.filename) as db:
            row = db.execute("SELECT * FROM extensions WHERE kind = ? AND name = ?", (kind, name)).fetchone()
            if row is None:
                raise ApiError("扩展不存在。", 404)
            return _entry(row)

    def install(self, kind: str, name: str, config: dict) -> dict:
        with connect(self.filename) as db:
            row = db.execute(
                """
                INSERT INTO extensions(kind, name, config) VALUES (?, ?, ?)
                ON CONFLICT DO NOTHING RETURNING *
                """,
                (kind, name, json.dumps(config, ensure_ascii=False)),
            ).fetchone()
            if row is None:
                raise ApiError("此扩展标识已存在。", 409)
            return _entry(row)

    def set_enabled(self, kind: str, name: str, enabled: bool, audience=None) -> dict:
        with connect(self.filename) as db:
            row = db.execute(
                "UPDATE extensions SET enabled = ?, audience=coalesce(?,audience) WHERE kind = ? AND name = ? RETURNING *",
                (enabled, audience, kind, name),
            ).fetchone()
            if row is None:
                raise ApiError("扩展不存在。", 404)
            return _entry(row)

    def history(self):
        with connect(self.filename) as db:
            return [dict(row) for row in db.execute("SELECT id,kind,name,created FROM releases ORDER BY id DESC LIMIT 50")]

    def restore(self, version):
        with connect(self.filename) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM releases WHERE id=?", (version,)).fetchone()
            if not row:
                raise ApiError("找不到扩展版本。", 404)
            db.execute("""INSERT INTO releases(kind,name,config,created)
                SELECT kind,name,config,? FROM extensions WHERE kind=? AND name=?""", (utc_now(), row["kind"], row["name"]))
            db.execute("""INSERT INTO extensions(kind,name,config,audience) VALUES(?,?,?,'staff')
                ON CONFLICT(kind,name) DO UPDATE SET config=excluded.config, enabled=0""",
                       (row["kind"], row["name"], row["config"]))

    def remove(self, kind: str, name: str) -> None:
        with connect(self.filename) as db:
            db.execute("INSERT INTO releases(kind,name,config,created) SELECT kind,name,config,? FROM extensions WHERE kind=? AND name=?",
                       (utc_now(), kind, name))
            if db.execute("DELETE FROM extensions WHERE kind = ? AND name = ?", (kind, name)).rowcount == 0:
                raise ApiError("扩展不存在。", 404)
