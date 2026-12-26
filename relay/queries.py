"""Read models for the queue, single-job history and destination receipts."""

from __future__ import annotations

import csv
import io

import redis

from .contracts import Policy, csv_safe, mask
from .jobs import fetch, head, unchanged
from .planner import plan


def preview(store, actor, pack, command):
    """Read the active policy once. Do not allocate a task or initialize an empty space."""
    actor.require("operator", "reviewer", "developer")
    with store.tx() as db:
        db.execute("SET TRANSACTION READ ONLY")
        active = db.execute(
            """SELECT h.active, p.config, p.pack_hash FROM heads h JOIN policies p
            ON p.space=h.space AND p.pack=h.pack AND p.version=h.active
            WHERE h.space=%s AND h.pack=%s""",
            (actor.space, pack.key),
        ).fetchone()
    if active:
        unchanged(active, pack)
    item = {
        "payload": {"text": mask(command.text)},
        "policy": active["active"] if active else 1,
        "config": active["config"] if active else Policy().model_dump(),
    }
    return {"preview": True, "pack": pack.key, **plan(pack, item, store.cfg)}


def summary(store, actor, pack):
    key = (actor.space, pack.key)
    with store.tx() as db:
        current = head(db, actor, pack)
        totals = db.execute(
            """SELECT kind, state, count(*) AS n FROM jobs WHERE space=%s
            AND pack=%s GROUP BY kind,state""",
            key,
        ).fetchall()
        counts = {"task": {}, "replay": {}}
        for r in totals:
            counts[r["kind"]][r["state"]] = r["n"]
        kpis = db.execute(
            """SELECT
             count(*) FILTER(WHERE state='review' AND plan->'procedure'->>'priority'='P0') AS urgent,
             count(*) FILTER(WHERE state='queued' AND due>now()) AS scheduled,
             count(*) FILTER(WHERE state='done' AND approval->>'target'!=approval->>'suggested') AS corrected,
             count(*) FILTER(WHERE kind='replay' AND state='done' AND result->>'passed'='false') AS blocked
             FROM jobs WHERE space=%s AND pack=%s""",
            key,
        ).fetchone()
        latest = db.execute(
            """SELECT coalesce(max(e.seq),0) AS event FROM events e JOIN jobs j
               ON e.job=j.id WHERE j.space=%s AND j.pack=%s""",
            key,
        ).fetchone()
        delivery_count = db.execute(
            "SELECT COUNT(*) n FROM deliveries WHERE space=%s AND pack=%s", key
        ).fetchone()["n"]
    return dict(
        counts=counts,
        **kpis,
        **latest,
        delivered=delivery_count,
        active=current["active"],
        epoch=current["epoch"],
        labels_rev=current["labels_rev"],
    )


def listing(store, actor, pack, kind, state, query, limit, offset):
    clauses = ["space=%s", "pack=%s", "kind=%s"]
    values = [actor.space, pack.key, kind]
    if state:
        clauses.append("state=%s")
        values.append(state)
    if query.strip():
        clauses.append(
            "strpos(lower(source_id||' '||coalesce(payload->>'text','')||' '||id),lower(%s))>0"
        )
        values.append(query.strip())
    where = " AND ".join(clauses)
    with store.tx() as db:
        total = db.execute("SELECT count(*) AS n FROM jobs WHERE " + where, values).fetchone()["n"]
        rows = db.execute(
            """SELECT id,source_id,phase,state,rev,attempts,priority,policy,created,due,
                updated,last_error,worker,kind,
                left(payload->>'text',200) AS text, payload->>'source' AS source,
                plan->'decision'->>'target' AS suggested, approval->>'target' AS target,
                plan->'procedure'->>'priority' AS urgency,plan->'decision'->>'via' AS via,
                result->>'receipt' AS receipt, result->'passed' AS passed,
                result->'losses' AS losses,result->'wins' AS wins,payload->'candidate' AS candidate,
                CASE WHEN kind='replay' THEN (SELECT config FROM policies p WHERE p.space=jobs.space AND
                 p.pack=jobs.pack AND p.version=jobs.policy) END AS baseline, payload->'audit_of' AS audit_of,payload->'epoch' AS epoch, payload->'labels_rev' AS labels_rev,
                CASE WHEN kind='replay' THEN (SELECT version FROM policies WHERE experiment=jobs.id) END AS published,
                result->'before'->'correct' AS before,result->'after'->'correct' AS after,
                result->'after'->'total' AS total FROM jobs WHERE """
            + where
            + " ORDER BY created DESC,source_id ASC LIMIT %s OFFSET %s",
            [*values, limit, offset],
        ).fetchall()
    return dict(total=total, rows=rows, offset=offset, limit=limit)


def detail(store, actor, job_id):
    with store.tx() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        item = fetch(db, actor, job_id)
        for key in ("lease_token", "fingerprint"):
            item.pop(key, None)
        item["payload"].pop("cases", None)
        item["events"] = db.execute(
            """SELECT seq,at,kind,actor,details FROM events
                    WHERE job=%s ORDER BY seq""",
            (job_id,),
        ).fetchall()
        if item["kind"] == "replay":
            row = db.execute(
                "SELECT version FROM policies WHERE experiment=%s", (job_id,)
            ).fetchone()
            item["published"] = row["version"] if row else None
    return item


def receipts(store, actor, pack, limit, offset):
    with store.tx() as db:
        values = (actor.space, pack.key)
        n = db.execute(
            "SELECT count(*) n FROM deliveries WHERE space=%s AND pack=%s", values
        ).fetchone()["n"]
        rows = db.execute(
            """SELECT d.job,d.receipt,d.at,d.content,d.tool,j.state FROM deliveries d
                JOIN jobs j ON j.id=d.job WHERE d.space=%s AND d.pack=%s
                ORDER BY d.at DESC,d.job LIMIT %s OFFSET %s""",
            (*values, limit, offset),
        ).fetchall()
    return dict(total=n, rows=rows, offset=offset, limit=limit)


def receipt_csv(store, actor, pack):
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow(
        [
            "来源编号",
            "请求内容",
            "处理组",
            "优先级",
            "流程编号",
            "流程版本",
            "处理步骤",
            "复核人",
            "说明",
            "策略版本",
            "回执号",
            "已核验",
            "交接时间 UTC",
        ]
    )
    yield b"\xef\xbb\xbf" + buf.getvalue().encode()
    # One PostgreSQL snapshot prevents shifted pages if new deliveries arrive during export.
    with store.tx() as db:
        with db.cursor(name="relay_export") as cur:
            cur.execute(
                """SELECT d.content,d.receipt,d.at,j.state FROM deliveries d
                JOIN jobs j ON j.id=d.job WHERE d.space=%s AND d.pack=%s
                ORDER BY d.at DESC,d.job""",
                (actor.space, pack.key),
            )
            while rows := cur.fetchmany(100):
                buf.seek(0)
                buf.truncate()
                for row in rows:
                    c = row["content"]
                    writer.writerow(
                        [
                            csv_safe(v)
                            for v in (
                                c["source_id"],
                                c["text"],
                                c["label"],
                                c["priority"],
                                c["doc"],
                                c["edition"],
                                " / ".join(c["steps"]),
                                c["reviewer"],
                                c["note"],
                                c["policy"],
                                row["receipt"],
                                "是" if row["state"] == "done" else "待核查",
                                row["at"].isoformat(),
                            )
                        ]
                    )
                yield buf.getvalue().encode()


def operations(store, actor, pack):
    with store.tx() as db:
        nodes = db.execute("""SELECT name,role,seen,info,
              seen>now()-interval '15 seconds' AS online FROM nodes
              ORDER BY role,name""").fetchall()
        summary = db.execute(
            """SELECT count(*) FILTER(WHERE j.state='running') busy,
            count(*) FILTER(WHERE j.kind='task' AND j.state='queued' AND j.due<=now()) task_ready,
            count(*) FILTER(WHERE j.kind='replay' AND j.state='queued' AND j.due<=now()) replay_ready,
            count(*) FILTER(WHERE j.kind='task' AND j.state='running') task_busy,
            count(*) FILTER(WHERE j.kind='replay' AND j.state='running') replay_busy,
            count(*) FILTER(WHERE j.state='failed') dead,
            count(*) FILTER(WHERE j.state='queued' AND j.due>now()) scheduled,
            count(*) FILTER(WHERE o.sent_at IS NULL AND o.job IS NOT NULL AND j.due<=now()) outbox,
            count(*) FILTER(WHERE o.sent_at IS NOT NULL) waiting,
            count(*) FILTER(WHERE j.result->>'recovered'='true') recovered,
            count(*) FILTER(WHERE j.state='done') done
            FROM jobs j LEFT JOIN outbox o ON o.job=j.id WHERE j.space=%s AND j.pack=%s""",
            (actor.space, pack.key),
        ).fetchone()
        counts = db.execute(
            """SELECT e.kind,count(*) n FROM events e JOIN jobs j ON j.id=e.job
            WHERE j.space=%s AND j.pack=%s AND e.kind IN ('expired','backoff','failed','published')
            GROUP BY e.kind""",
            (actor.space, pack.key),
        ).fetchall()
        history = db.execute(
            """SELECT e.kind,e.at,e.actor,j.source_id,j.id FROM events e JOIN jobs j
             ON j.id=e.job WHERE j.space=%s AND j.pack=%s ORDER BY e.seq DESC LIMIT 25""",
            (actor.space, pack.key),
        ).fetchall()
    try:
        queue = bool(store.redis.ping())
    except redis.RedisError:
        queue = False
    return dict(
        nodes=nodes,
        queue=queue,
        stats=summary,
        events=history,
        event_counts={r["kind"]: r["n"] for r in counts},
        lease=store.cfg.lease,
    )
