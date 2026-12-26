"""Local destinations each use their own commit, just like a downstream service."""

from __future__ import annotations

from psycopg.types.json import Jsonb

from .contracts import Delivery
from .settings import Problem, uid


class Handover:
    key = "handover"
    title = "服务交接单"

    def __init__(self, store):
        self.store = store

    def _lookup(self, db, item: Delivery):
        row = db.execute(
            "SELECT receipt,tool,fingerprint FROM deliveries WHERE token=%s", (item.token,)
        ).fetchone()
        if not row:
            return None
        if item.fingerprint != row["fingerprint"] or self.key != row["tool"]:
            raise Problem("同一交接编号已有不同内容，请人工核查。", 409)
        return row

    def lookup(self, item: Delivery):
        with self.store.tx() as db:
            return self._lookup(db, item)

    def put(self, item: Delivery):
        with self.store.tx() as db:
            db.execute(
                """INSERT INTO deliveries(token,space,pack,job,tool,fingerprint,content,receipt)
                    VALUES(%s,%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT(token) DO NOTHING""",
                (
                    item.token,
                    item.space,
                    item.pack,
                    item.job,
                    self.key,
                    item.fingerprint,
                    Jsonb(item.content),
                    uid("R"),
                ),
            )
            return self._lookup(db, item)


class Backlog(Handover):
    key = "backlog"
    title = "研发任务板"


def commit(pack, job, after_write=None):
    """Only a worker with a recorded approval can call this function."""
    approval = job["approval"]
    if (
        job["phase"] != "commit"
        or not approval
        or approval.get("action") != "approve"
        or approval.get("tool") != pack.tool.key
    ):
        raise Problem("缺少与写入目标一致的审批。", 409)
    item = Delivery("deliver:" + job["id"], job["space"], pack.key, job["id"], approval["content"])
    if item.fingerprint != approval["fingerprint"]:
        raise Problem("审批内容有变化，已停止交接。", 409)
    prior = pack.tool.lookup(item)
    if not prior:
        pack.tool.put(item)
        if after_write:
            after_write(item)
    receipt = pack.tool.lookup(item)
    if not receipt:
        raise TimeoutError("尚未读到下游回执")
    if (
        receipt.get("fingerprint") != item.fingerprint
        or receipt.get("tool") != pack.tool.key
        or not receipt.get("receipt")
    ):
        raise Problem("回执与审批内容不一致，已停止自动处理。", 409)
    return {k: receipt[k] for k in ("receipt", "fingerprint", "tool")} | {"recovered": bool(prior)}


def record_receipt(db, job, result):
    """Mirror a verified external receipt into the workbench's own handover list."""
    db.execute(
        """INSERT INTO deliveries(token,space,pack,job,tool,fingerprint,content,receipt)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT(token) DO NOTHING""",
        (
            "deliver:" + job["id"],
            job["space"],
            job["pack"],
            job["id"],
            result["tool"],
            result["fingerprint"],
            Jsonb(job["approval"]["content"]),
            result["receipt"],
        ),
    )
    saved = db.execute(
        "SELECT fingerprint,receipt FROM deliveries WHERE job=%s", (job["id"],)
    ).fetchone()
    if (
        not saved
        or saved["fingerprint"] != result["fingerprint"]
        or saved["receipt"] != result["receipt"]
    ):
        raise Problem("本地交接记录与下游回执冲突。", 409)
