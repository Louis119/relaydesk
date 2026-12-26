"""Public extension interfaces. No dependence on FastAPI, Redis or the scheduler."""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from .settings import NAME, Problem, digest


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)

    @field_validator("*", mode="before")
    @classmethod
    def no_control(cls, value, info):
        if info.field_name == "csv_text" and isinstance(value, str):
            value = value.replace("\r\n", "\n").replace("\r", "\n")
        if isinstance(value, str) and re.search(r"[\x00-\x08\x0b-\x1f\x7f\ud800-\udfff]", value):
            raise ValueError("输入含有控制字符")
        return value


class Request(Input):
    ref: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
    text: str = Field(min_length=2, max_length=1600)


class Preview(Input):
    text: str = Field(min_length=2, max_length=1600, description="一条已脱敏的请求正文")


class Batch(Input):
    source: str = "form"
    records: list[dict] | None = Field(default=None, min_length=1, max_length=250)
    csv_text: str | None = Field(default=None, max_length=300000)
    priority: int = Field(default=4, ge=0, le=9)
    delay: int = Field(default=0, ge=0, le=7 * 86400)
    preview: bool = False


class CaseUpload(Input):
    csv_text: str | None = Field(default=None, max_length=300000)
    restore: int | None = Field(default=None, ge=1, le=2**63 - 1)
    preview_id: str = Field(default="", pattern=r"^(|[0-9a-f]{64})$")
    note: str = Field(default="", max_length=240)

    @model_validator(mode="after")
    def one_source(self):
        if bool(self.csv_text) == bool(self.restore):
            raise ValueError("请提供三列的 CSV，或指定要恢复的历史版本。")
        return self


class Patch(Input):
    terms: list[str] = Field(min_length=1, max_length=4)
    unless: list[str] = Field(default_factory=list, max_length=4)
    target: str = Field(pattern=r"^[a-z][a-z0-9_]{0,34}$")

    @model_validator(mode="after")
    def terms_valid(self):
        all_terms = [x.casefold() for x in self.terms + self.unless]
        if len(set(all_terms)) != len(all_terms) or any(
            not 1 <= len(x) <= 48 or re.search(r"[\x00-\x1f\ud800-\udfff]", x) for x in all_terms
        ):
            raise ValueError("条件不可为空、重复或含控制字符")
        return self


class Policy(Input):
    engine: Literal["rules", "fallback", "model"] = "rules"
    prompt: Literal["standard", "context"] = "standard"
    patches: list[Patch] = Field(default_factory=list, max_length=48)
    model: str = ""


class Review(Input):
    rev: int = Field(ge=1)
    action: Literal["approve", "reject"]
    target: str = ""
    learn: bool = False
    note: str = Field(default="", max_length=300)


class Trial(Input):
    ref: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
    source_job: str = Field(default="", max_length=32)
    epoch: int = Field(ge=1)
    patch: Patch | None = None
    engine: Literal["rules", "fallback", "model"] | None = None
    prompt: Literal["standard", "context"] | None = None
    remove_first: bool = False
    audit: bool = False

    @model_validator(mode="after")
    def read_only(self):
        if self.audit and any(
            (self.patch, self.source_job, self.engine, self.prompt, self.remove_first)
        ):
            raise ValueError("在用版本复查仅比较发布前后，不能附带新的变更。")
        return self


class Promote(Input):
    epoch: int = Field(ge=1)
    note: str = Field(min_length=2, max_length=240)


class Rollback(Promote):
    target: int = Field(ge=1)


class Revision(Input):
    rev: int = Field(ge=1)


@dataclass(frozen=True)
class Procedure:
    """If the planner picks key, retrieve this versioned procedure."""

    key: str
    label: str
    cues: tuple[str, ...]
    doc: str
    steps: tuple[str, ...]
    scope: str


@dataclass(frozen=True)
class Case:
    id: str
    text: str
    target: str
    split: str = "reference"


@dataclass(frozen=True)
class Delivery:
    token: str
    space: str
    pack: str
    job: str
    content: dict

    @property
    def fingerprint(self):
        return digest([self.job, self.pack, self.space, self.content])


class Destination(Protocol):
    """Look up an existing receipt first. Repeated put() must be safe for the same token."""

    key: str
    title: str

    def lookup(self, item: Delivery) -> dict | None: ...
    def put(self, item: Delivery) -> dict: ...


Adapter = Callable[[dict], Request]


@dataclass(frozen=True)
class Pack:
    key: str
    title: str
    revision: str
    procedures: tuple[Procedure, ...]
    default: str
    urgent: tuple[str, ...]
    tool: Destination
    cases: tuple[Case, ...]
    inbox: tuple[Request, ...]
    adapters: Mapping[str, Adapter] = field(default_factory=dict)
    glossary: tuple[str, ...] = ()
    example_target: str = ""
    example_note: str = ""
    example_source: dict = field(default_factory=dict)
    icon: str = "layers"

    def __post_init__(self):
        ids = [p.key for p in self.procedures]
        if (
            not NAME.fullmatch(self.key)
            or self.default not in ids
            or not 2 <= len(set(ids)) == len(ids) <= 8
            or not NAME.fullmatch(self.tool.key)
            or len({p.label for p in self.procedures}) != len(ids)
            or any(not NAME.fullmatch(i) for i in ids)
            or any(
                not p.label or not p.steps or not p.doc or any(not cue.strip() for cue in p.cues)
                for p in self.procedures
            )
        ):
            raise ValueError("业务包需有 2–8 条有效的不同处理流程和默认路由。")
        if (
            not self.cases
            or len({c.id for c in self.cases}) != len(self.cases)
            or len({c.text.strip().casefold() for c in self.cases}) != len(self.cases)
            or any(
                c.target not in ids
                or c.split not in ("reference", "guard")
                or not c.text.strip()
                or not c.id.strip()
                for c in self.cases
            )
            or not any(c.split == "guard" for c in self.cases)
        ):
            raise ValueError("核对案例编号、目标、样本内容和保留集。")
        if self.example_target and (
            not self.inbox or not self.example_note or self.example_target not in ids
        ):
            raise ValueError("示例需要请求、可用的处理组和说明。")
        if len({r.ref for r in self.inbox}) != len(self.inbox) or any(
            not NAME.fullmatch(k) or k in ("csv", "form") for k in self.adapters
        ):
            raise ValueError("演示编号或数据源名称无效。")

    def procedure(self, key: str):
        for p in self.procedures:
            if p.key == key:
                return p
        raise Problem("目标流程不存在。")

    @property
    def signature(self) -> str:
        return digest(
            [
                self.key,
                self.revision,
                [asdict(p) for p in self.procedures],
                self.default,
                self.urgent,
                self.tool.key,
                self.glossary,
            ]
        )

    def public(self):
        return dict(
            key=self.key,
            title=self.title,
            revision=self.revision,
            procedures=[asdict(p) for p in self.procedures],
            tool=self.tool.title,
            sources=["form", "csv", *self.adapters.keys()],
            inbox=[r.model_dump() for r in self.inbox],
            reference=len(self.cases),
            example_target=self.example_target,
            example_note=self.example_note,
            example_source=self.example_source,
            icon=self.icon,
            signature=self.signature,
        )


def mask(text: str) -> str:
    text = re.sub(r"(?i)(?<![a-z0-9])sk-[a-z0-9_-]{12,}", "[凭证]", text)
    text = re.sub(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}", "[邮箱]", text)
    text = re.sub(r"(?<!\d)1[3-9]\d{9}(?!\d)", "[电话]", text)
    return re.sub(r"(?<!\d)\d{15,19}[xX]?(?!\d)", "[长编号]", text)


def decode(pack: Pack, batch: Batch) -> list[Request]:
    """Every connector terminates here. Never store the raw upload."""

    def source():
        if batch.source == "csv":
            if not batch.csv_text or batch.records is not None:
                raise Problem("CSV 方式只接收一个文本。")
            rows = csv.reader(io.StringIO(batch.csv_text.lstrip("\ufeff"), newline=""), strict=True)
            if [v.strip().lower() for v in next(rows, [])] not in (
                ["ref", "text"],
                ["工单号", "内容"],
                ["编号", "内容"],
            ):
                raise Problem("CSV 表头请用「编号,内容」。")
            for n, row in enumerate(rows, 2):
                if not any(c.strip() for c in row):
                    continue
                if len(row) != 2:
                    raise Problem(f"第 {n} 行需要两列，含英文逗号的文字应使用英文双引号。")
                yield Request(ref=row[0], text=row[1])
        else:
            if not batch.records or batch.csv_text is not None:
                raise Problem("请提供请求列表。")
            adapter = (
                Request.model_validate
                if batch.source == "form"
                else pack.adapters.get(batch.source)
            )
            if not adapter:
                raise Problem("未注册的数据源。")
            for item in batch.records:
                yield adapter(item)

    output = []
    seen = set()
    try:
        for row in source():
            if row.ref in seen or len(output) >= 250:
                raise Problem("每批限 250 条，请检查重复编号。")
            seen.add(row.ref)
            if mask(row.ref) != row.ref:
                raise Problem("请勿用电话、凭证或长编号作为来源标识。")
            output.append(Request(ref=row.ref, text=mask(row.text)))
    except (ValidationError, TypeError, KeyError, ValueError, csv.Error) as exc:
        raise Problem(f"第 {len(output) + 1} 条数据无效，请检查编号、内容或连接器字段。") from exc
    if not output:
        raise Problem("没有可提交的记录。")
    return output


def csv_safe(value):
    if isinstance(value, str) and value.lstrip().startswith(
        ("=", "+", "-", "@", "＝", "＋", "－", "＠")
    ):
        return "'" + value
    return value
