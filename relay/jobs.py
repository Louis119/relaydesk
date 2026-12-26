"""Request commands. Every change and its queue intent share a PostgreSQL transaction."""

from __future__ import annotations

from psycopg.types.json import Jsonb

from . import casebooks
from .contracts import Batch, Delivery, Pack, Policy, Review, decode, mask
from .planner import procedure
from .settings import Actor, Problem, digest, uid
from .storage import event, stage


def head(db, actor: Actor, pack: Pack, *, lock=False):
    key = (actor.space, pack.key)

    def load():
        # Lock just the mutable pointer first. If we waited for a concurrent release,
        # read its policy in a fresh READ COMMITTED statement snapshot afterwards.
        row = db.execute(
            "SELECT * FROM heads WHERE space=%s AND pack=%s" + (" FOR UPDATE" if lock else ""),
            key,
        ).fetchone()
        if row:
            policy = db.execute(
                "SELECT config,pack_hash FROM policies WHERE space=%s AND pack=%s AND version=%s",
                (*key, row["active"]),
            ).fetchone()
            return {**row, **policy}

    current = load()
    if current:
        return current
    db.execute(
        """INSERT INTO policies(space,pack,version,config,pack_hash,actor)
      VALUES(%s,%s,1,%s,%s,'system') ON CONFLICT DO NOTHING""",
        (*key, Jsonb(Policy().model_dump()), pack.signature),
    )
    db.execute(
        """INSERT INTO heads(space,pack,active,highest) VALUES(%s,%s,1,1)
        ON CONFLICT DO NOTHING""",
        key,
    )
    return load()


def unchanged(current, pack, epoch=None):
    if current["pack_hash"] != pack.signature:
        raise Problem("业务流程代码与已登记版本不一致，请使用新的业务包标识或恢复原版本。", 409)
    if epoch is not None and current["epoch"] != epoch:
        raise Problem("策略已经变化，请刷新后重新回放。", 409)


def fetch(db, actor, job_id, *, lock=False):
    item = db.execute(
        "SELECT * FROM jobs WHERE id=%s AND space=%s" + (" FOR UPDATE" if lock else ""),
        (job_id, actor.space),
    ).fetchone()
    if not item:
        raise Problem("任务不存在。", 404)
    return item


def insist(job, rev, states):
    if job["rev"] != rev or job["state"] not in states:
        raise Problem("任务已经变化，请重新读取详情。", 409)


def insert(db, actor, pack, current, kind, ref, payload, fp, priority, delay=0):
    job = uid("T" if kind == "task" else "E")
    row = db.execute(
        """INSERT INTO jobs(id,space,pack,policy,kind,source_id,fingerprint,payload,
              phase,state,priority,due) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,'queued',%s,
              now()+make_interval(secs=>%s)) ON CONFLICT(space,pack,kind,source_id)
              DO NOTHING RETURNING id,source_id,state,policy""",
        (
            job,
            actor.space,
            pack.key,
            current["active"],
            kind,
            ref,
            fp,
            Jsonb(payload),
            "plan" if kind == "task" else "evaluate",
            priority,
            delay,
        ),
    ).fetchone()
    if not row:
        old = db.execute(
            """SELECT id,source_id,state,policy,fingerprint FROM jobs
                WHERE space=%s AND pack=%s AND kind=%s AND source_id=%s""",
            (actor.space, pack.key, kind, ref),
        ).fetchone()
        if old.pop("fingerprint") != fp:
            raise Problem(f"编号 {ref} 已用于不同内容，整批未提交。", 409)
        return {**old, "duplicate": True}
    stage(db, job)
    event(
        db,
        job,
        "submitted",
        actor.name,
        source=payload.get("source", "replay"),
        delay=delay,
        priority=priority,
        version=row["policy"],
    )
    return {**row, "duplicate": False}


def intake(store, actor, pack, batch: Batch):
    actor.require("operator", "reviewer")
    requests = decode(pack, batch)
    if batch.preview:
        return {"preview": True, "rows": [r.model_dump() for r in requests]}
    with store.tx() as db:
        current = head(db, actor, pack, lock=True)
        unchanged(current, pack)
        rows = []
        for r in requests:
            payload = dict(text=r.text, source=batch.source)
            # Dedupe against masked data. Intentionally never fingerprint raw personal data.
            fp = digest([payload, batch.delay, batch.priority])
            rows.append(
                insert(
                    db,
                    actor,
                    pack,
                    current,
                    "task",
                    r.ref,
                    payload,
                    fp,
                    batch.priority,
                    batch.delay,
                )
            )
    return {"preview": False, "rows": rows}


def seed(store, registry):
    if not store.cfg.demo or store.cfg.auth:
        return
    actor = Actor("demo", "样例导入", "owner")
    for pack in registry.packs.values():
        if not pack.inbox:
            continue
        with store.tx() as db:
            row = db.execute(
                "SELECT id FROM jobs WHERE space='demo' AND pack=%s LIMIT 1", (pack.key,)
            ).fetchone()
        if not row:
            intake(store, actor, pack, Batch(records=[r.model_dump() for r in pack.inbox]))


def remember(db, actor, pack, job, target):
    text = job["payload"]["text"]
    key = digest(text.strip().casefold())
    if any(
        casebooks.key(row["text"]) == casebooks.key(text)
        for row in casebooks.read(db, actor, pack)["rows"]
    ):
        raise Problem("此内容已经导入过。请取消收录，以免重复计分。", 409)
    for case in pack.cases:
        if case.text.strip().casefold() == text.strip().casefold():
            raise Problem("此请求已在基准集中。请取消收录，以免重复计分。", 409)
    total = db.execute(
        "SELECT count(*) n FROM gold WHERE space=%s AND pack=%s AND case_key!=%s",
        (actor.space, pack.key, key),
    ).fetchone()["n"]
    if total >= 250:
        raise Problem("人工案例集已达到 250 条，请取消收录并整理案例。")
    db.execute(
        """INSERT INTO gold(space,pack,case_key,job,body,target,actor)
         VALUES(%s,%s,%s,%s,%s,%s,%s)
         ON CONFLICT(space,pack,case_key) DO UPDATE SET target=excluded.target,actor=excluded.actor,
             job=excluded.job,at=clock_timestamp()""",
        (actor.space, pack.key, key, job["id"], text, target, actor.name),
    )
    db.execute(
        "UPDATE heads SET labels_rev=labels_rev+1 WHERE space=%s AND pack=%s",
        (actor.space, pack.key),
    )


def review(store, registry, actor, job_id, command: Review):
    actor.require("reviewer")
    with store.tx() as db:
        j = fetch(db, actor, job_id, lock=True)
        insist(j, command.rev, {"review"})
        pack = registry.get(j["pack"])
        if j["kind"] != "task" or not j["plan"] or j["plan"]["signature"] != pack.signature:
            raise Problem("业务流程已变化，请重新检查。", 409)
        suggested = j["plan"]["decision"]["target"]
        note = mask(command.note)
        if command.action == "reject":
            if not note or command.learn or command.target:
                raise Problem("驳回请写明原因，不要提交改派或学习条件。")
            db.execute(
                """UPDATE jobs SET state='rejected',updated=now(),rev=rev+1,
                approval=%s WHERE id=%s""",
                (Jsonb(dict(action="reject", actor=actor.name, note=note)), job_id),
            )
            event(db, job_id, "rejected", actor.name, note=note)
            return dict(id=job_id, state="rejected")
        target = command.target or suggested
        if target != suggested and not note:
            raise Problem("改派时请写下判断依据。")
        procedure_data = procedure(pack, target, j["payload"]["text"])
        content = dict(
            source_id=j["source_id"],
            text=j["payload"]["text"],
            note=note,
            reviewer=actor.name,
            policy=j["policy"],
            **procedure_data,
        )
        item = Delivery("deliver:" + job_id, actor.space, pack.key, job_id, content)
        if command.learn:
            head(db, actor, pack, lock=True)
            remember(db, actor, pack, j, target)
        approval = dict(
            action="approve",
            actor=actor.name,
            suggested=suggested,
            target=target,
            content=content,
            learn=command.learn,
            tool=pack.tool.key,
            fingerprint=item.fingerprint,
        )
        db.execute(
            """UPDATE jobs SET approval=%s,phase='commit',state='queued',
            updated=now(),rev=rev+1,generation=generation+1,attempts=0,
            priority=9,due=now(),last_error=NULL WHERE id=%s""",
            (Jsonb(approval), job_id),
        )
        event(
            db,
            job_id,
            "approved",
            actor.name,
            initial=suggested,
            target=target,
            note=note,
            learned=command.learn,
            fingerprint=item.fingerprint,
            doc=content["doc"],
        )
        stage(db, job_id)
    return dict(id=job_id, state="queued")


def manual(store, actor, job_id, rev, operation):
    actor.require("reviewer", "operator", "developer")
    with store.tx() as db:
        job = fetch(db, actor, job_id, lock=True)
        if job["kind"] == "replay":
            actor.require("developer")
        elif job["phase"] == "commit":
            actor.require("reviewer")
        else:
            actor.require("reviewer", "operator")
        if operation == "cancel":
            insist(job, rev, {"queued", "review"})
            if job["phase"] == "commit":
                raise Problem("已批准的交接需要核对回执，不能直接取消。", 409)
            db.execute("DELETE FROM outbox WHERE job=%s", (job_id,))
            db.execute(
                "UPDATE jobs SET state='cancelled',rev=rev+1,updated=now() WHERE id=%s", (job_id,)
            )
            event(db, job_id, "cancelled", actor.name)
            return dict(id=job_id, state="cancelled")
        if operation != "retry":
            raise Problem("未知操作。")
        insist(job, rev, {"failed"})
        db.execute(
            """UPDATE jobs SET state='queued',rev=rev+1,generation=generation+1,
                updated=now(),due=now(),attempts=0,last_error=NULL WHERE id=%s""",
            (job_id,),
        )
        event(db, job_id, "retried", actor.name)
        stage(db, job_id)
        return dict(id=job_id, state="queued")
