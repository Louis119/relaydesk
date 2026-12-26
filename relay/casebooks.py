"""Bring labeled historical cases into replay without creating or approving live work."""

from __future__ import annotations

import csv
import io

from psycopg.types.json import Jsonb
from pydantic import ValidationError

from .contracts import CaseUpload, Pack, Request, mask
from .settings import Problem, digest


def key(text):
    return text.strip().casefold()


def parse(pack: Pack, raw: str) -> list[dict]:
    labels = {p.label: p.key for p in pack.procedures}
    routes = {p.key for p in pack.procedures}
    cases = []
    try:
        stream = csv.reader(io.StringIO(raw.lstrip("\ufeff"), newline=""), strict=True)
        names = [v.strip().lower() for v in next(stream, [])]
        if names not in (["编号", "内容", "正确组"], ["ref", "text", "target"]):
            raise Problem("请使用三列表头「编号,内容,正确组」。")
        for row in stream:
            if not any(v.strip() for v in row):
                continue
            if len(cases) == 250:
                raise Problem("单次最多导入 250 条回放案例。")
            ref, text, target = [v.strip() for v in row]
            item = Request(ref=ref, text=text)
            if mask(item.ref) != item.ref:
                raise Problem("请勿用电话、凭证或长编号作为编号。")
            target = labels.get(target, target)
            if target not in routes:
                raise Problem(f"第 {stream.line_num} 行的正确组请填写本业务包的组名或代号。")
            cases.append(
                dict(id="U-" + item.ref, text=mask(item.text), target=target, split="imported")
            )
    except (ValueError, ValidationError, csv.Error) as exc:
        raise Problem(
            f"案例格式有误，请检查第 {stream.line_num} 行附近的列数、引号和内容。"
        ) from exc
    if not cases:
        raise Problem("请至少填写一条带正确组的历史案例。")
    return cases


def read(db, actor, pack, version=None):
    row = db.execute(
        """SELECT version,rows FROM casebooks WHERE space=%s AND pack=%s"""
        + (" AND version=%s" if version is not None else "")
        + " ORDER BY version DESC LIMIT 1",
        (actor.space, pack.key, version) if version is not None else (actor.space, pack.key),
    ).fetchone()
    if version is not None and not row:
        raise Problem("找不到指定的案例集版本。", 404)
    return row or {"version": 0, "rows": []}


def history(store, actor, pack):
    actor.require("developer")
    with store.tx() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        book = read(db, actor, pack)
        rows = db.execute(
            """SELECT version,actor,note,restored_from,at,jsonb_array_length(rows) AS size
            FROM casebooks WHERE space=%s AND pack=%s ORDER BY version DESC LIMIT 40""",
            (actor.space, pack.key),
        ).fetchall()
        return dict(**book, history=rows)


def reconcile(existing, incoming, reserved_ids, reserved_texts):
    known = {c["id"]: c for c in existing}
    taken = {key(c["text"]) for c in existing} | reserved_texts
    seen = set()
    appended = []
    reused = 0
    for row in incoming:
        ref = row["id"]
        if ref in seen or ref in reserved_ids:
            raise Problem("文件内编号重复或与内置案例冲突。", 409)
        seen.add(ref)
        if ref in known:
            if row != known[ref]:
                raise Problem("已有相同编号的不同案例，未变更原记录。", 409)
            reused += 1
            continue
        if key(row["text"]) in taken:
            raise Problem("脱敏后有重复内容，已停止导入，防止同一请求被重复计分。", 409)
        taken.add(key(row["text"]))
        appended.append(row)
    result = existing + appended
    if len(result) > 250:
        raise Problem("导入的历史案例总数上限为 250 条。")
    return result, reused


def save(db, actor, pack, current, cmd: CaseUpload):
    """Caller holds the same workspace/pack head lock used by review and publish."""
    prior = read(db, actor, pack)
    base = prior["rows"]
    if cmd.restore:
        incoming = read(db, actor, pack, cmd.restore)["rows"]
        existing = []
    else:
        incoming = parse(pack, cmd.csv_text)
        existing = base
    saved = db.execute(
        "SELECT body FROM gold WHERE space=%s AND pack=%s", (actor.space, pack.key)
    ).fetchall()
    rows, reused = reconcile(
        existing,
        incoming,
        {c.id for c in pack.cases},
        {key(c.text) for c in pack.cases} | {key(r["body"]) for r in saved},
    )
    signature = digest(
        [
            actor.space,
            pack.signature,
            current["labels_rev"],
            prior["version"],
            cmd.restore,
            incoming,
            rows,
        ]
    )
    removed = len({c["id"] for c in base} - {c["id"] for c in rows})
    result = dict(
        version=prior["version"],
        total=len(rows),
        reused=reused,
        removed=removed,
        added=len(rows) - len(base) + removed,
        changed=base != rows,
    )
    if not cmd.preview_id:
        return dict(preview=True, preview_id=signature, rows=incoming, **result)
    if cmd.preview_id != signature:
        raise Problem("案例或文件已变动，请重新预览后确认。", 409)
    if result["changed"]:
        if len(cmd.note) < 2:
            raise Problem("请填写这批案例的来源或恢复理由。")
        # Keep a first empty snapshot available for undoing the very first import.
        if not prior["version"]:
            db.execute(
                """INSERT INTO casebooks(space,pack,version,rows,actor,note)
                   VALUES(%s,%s,1,'[]','system','初始空集')""",
                (actor.space, pack.key),
            )
        version = max(1, prior["version"]) + 1
        db.execute(
            """INSERT INTO casebooks(space,pack,version,rows,restored_from,actor,note)
            VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (actor.space, pack.key, version, Jsonb(rows), cmd.restore, actor.name, mask(cmd.note)),
        )
        db.execute(
            "UPDATE heads SET labels_rev=labels_rev+1 WHERE space=%s AND pack=%s",
            (actor.space, pack.key),
        )
        result["version"] = version
    return dict(preview=False, **result)
