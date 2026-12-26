"""Outbox, stream transport, expiring claims and fenced completion."""

from __future__ import annotations

from contextlib import suppress
from threading import Event, Thread
from time import monotonic

import psycopg
import redis
from psycopg.types.json import Jsonb

from .evaluate import compare
from .planner import plan
from .settings import Problem, uid
from .storage import event, stage
from .tools import commit, record_receipt

GROUP = "executors"
GENERIC_ERROR = "本次处理未完成，详情请核对下游服务与任务记录。"


class LostClaim(Exception):
    """A worker is no longer allowed to commit an outcome for this job."""


def postpone(db, j, why, recoverable):
    retry = recoverable and j["attempts"] < j["max_attempts"]
    delay = 2 ** (j["attempts"] - 1) if retry else 0
    state = "queued" if retry else "failed"
    db.execute(
        """UPDATE jobs SET state=%s,rev=rev+1,updated=now(),generation=generation+1,
       last_error=%s,lease_token=NULL,lease_until=NULL,worker=NULL,
       due=now()+make_interval(secs=>%s) WHERE id=%s""",
        (state, why, delay, j["id"]),
    )
    if retry:
        stage(db, j["id"])
    event(
        db,
        j["id"],
        "backoff" if retry else "failed",
        j["worker"] or "dispatcher",
        error=why,
        delay=delay,
        attempt=j["attempts"],
        phase=j["phase"],
    )


def reap(store, limit=32):
    with store.tx() as db:
        jobs = db.execute(
            """SELECT id,attempts,max_attempts,worker,phase FROM jobs
            WHERE state='running' AND lease_until<=now() ORDER BY lease_until
            LIMIT %s FOR UPDATE SKIP LOCKED""",
            (limit,),
        ).fetchall()
        for j in jobs:
            event(db, j["id"], "expired", "dispatcher", worker=j["worker"], phase=j["phase"])
            postpone(db, j, "执行租约超时，将先核查是否已有回执。", True)
    return len(jobs)


def retained(store, rows):
    """Probe only old sends. Presence is different from completion: a slow worker still needs its packet."""
    verify = [r for r in rows if r["message_id"]]
    if not verify:
        return []
    check = store.redis.pipeline(transaction=False)
    for row in verify:
        key = row["message_id"]
        check.xrange(store.cfg.channel(row["kind"]), min=key, max=key, count=1)
    found = []
    for row, entries in zip(verify, check.execute(), strict=True):
        if entries and entries[0][1] == {"job": row["job"], "generation": str(row["generation"])}:
            found.append(row["job"])
    return found


def dispatch(store, limit=32, after_send=None, *, kind=None):
    """Resend unclaimed work even if Redis lost its stream after a restart."""
    with store.tx() as db:
        rows = db.execute(
            """SELECT o.job,o.generation,o.message_id,j.kind FROM outbox o JOIN jobs j ON o.job=j.id
          WHERE j.state='queued' AND j.kind=ANY(%s) AND o.generation=j.generation AND o.ready_at<=now()
            AND (o.sent_at IS NULL OR coalesce(o.checked_at,o.sent_at)<=now()-interval '30 seconds')
          ORDER BY (j.priority+floor(extract(epoch FROM (now()-o.ready_at))/30)) DESC,
          o.ready_at ASC, o.job ASC LIMIT %s FOR UPDATE OF o SKIP LOCKED""",
            ([kind] if kind else ["task", "replay"], limit),
        ).fetchall()
        present = retained(store, rows)
        if present:
            db.execute(
                "UPDATE outbox SET checked_at=clock_timestamp() WHERE job=ANY(%s)", (present,)
            )
            rows = [r for r in rows if r["job"] not in present]
        if rows:
            pipe = store.redis.pipeline(transaction=False)
            for row in rows:
                packet = {"job": row["job"], "generation": row["generation"]}
                pipe.xadd(store.cfg.channel(row["kind"]), packet)
            message_ids = pipe.execute()
            if after_send:
                after_send(rows)
            db.execute(
                """UPDATE outbox o SET sent_at=clock_timestamp(),sends=sends+1,
                  message_id=m.id,checked_at=NULL FROM unnest(%s::text[],%s::text[]) AS m(job,id)
                  WHERE o.job=m.job""",
                ([r["job"] for r in rows], message_ids),
            )
    return len(rows)


def claim(store, item, worker, kind="task"):
    with store.tx() as db:
        row = db.execute(
            """UPDATE jobs SET state='running',worker=%s,rev=rev+1,updated=now(),
             lease_token=%s,lease_until=clock_timestamp()+make_interval(secs=>%s),attempts=attempts+1
             WHERE id=%s AND generation=%s AND kind=%s AND state='queued' AND due<=now()
             RETURNING *""",
            (worker, uid("lease"), store.cfg.lease, item["job"], int(item["generation"]), kind),
        ).fetchone()
        if not row:
            return None
        db.execute("DELETE FROM outbox WHERE job=%s", (row["id"],))
        policy = db.execute(
            """SELECT config,pack_hash FROM policies WHERE space=%s
               AND pack=%s AND version=%s""",
            (row["space"], row["pack"], row["policy"]),
        ).fetchone()
        event(
            db,
            row["id"],
            "claimed",
            worker,
            phase=row["phase"],
            attempt=row["attempts"],
            generation=row["generation"],
        )
        return {**row, **policy}


def renew(store, job):
    with store.tx() as db:
        return (
            db.execute(
                """UPDATE jobs SET lease_until=clock_timestamp()+make_interval(secs=>%s)
           WHERE state='running' AND id=%s AND lease_token=%s AND lease_until>clock_timestamp()""",
                (store.cfg.lease, job["id"], job["lease_token"]),
            ).rowcount
            == 1
        )


def fenced(db, job):
    row = db.execute(
        """SELECT id FROM jobs WHERE id=%s AND state='running'
        AND lease_token=%s AND lease_until>clock_timestamp() FOR UPDATE""",
        (job["id"], job["lease_token"]),
    ).fetchone()
    if not row:
        raise LostClaim


def finish(store, job, result=None, *, failure="", recoverable=False, elapsed_ms=0):
    with store.tx() as db:
        fenced(db, job)
        if failure:
            postpone(db, job, failure, recoverable)
            return
        j, w, phase = job["id"], job["worker"], job["phase"]
        if phase == "plan":
            event(
                db,
                j,
                "classified",
                w,
                **result["decision"],
                calls=result["calls"],
                model_ms=result["model_ms"],
                model=result["model"],
            )
            event(
                db,
                j,
                "procedure",
                w,
                doc=result["procedure"]["doc"],
                edition=result["procedure"]["edition"],
                priority=result["procedure"]["priority"],
            )
        if phase == "commit":
            record_receipt(db, job, result)
        state = "review" if phase == "plan" else "done"
        db.execute(
            """UPDATE jobs SET state=%s,rev=rev+1,last_error=NULL,
             plan=COALESCE(%s,plan), result=%s,lease_token=NULL,lease_until=NULL,
             updated=clock_timestamp(),worker=NULL WHERE id=%s""",
            (
                state,
                Jsonb(result) if phase == "plan" else None,
                Jsonb(result) if phase != "plan" else None,
                j,
            ),
        )
        detail = dict(elapsed_ms=elapsed_ms)
        if phase == "commit":
            detail.update(receipt=result["receipt"], recovered=result["recovered"])
        elif phase == "evaluate":
            detail.update(wins=result["wins"], losses=result["losses"], passed=result["passed"])
        event(
            db,
            j,
            {"plan": "review", "commit": "verified", "evaluate": "evaluated"}[phase],
            w,
            **detail,
        )


def process(store, registry, job, after_write=None):
    """Run user logic outside any queue transaction; heartbeat on a separate connection."""
    stop = Event()
    lost = Event()
    started = monotonic()

    def heartbeat():
        while not stop.wait(min(4, store.cfg.lease / 3)):
            try:
                if not renew(store, job):
                    lost.set()
                    return
                store.pulse(
                    job["worker"], "worker" if job["kind"] == "task" else "evaluator", busy=True
                )
            except Exception:
                lost.set()
                return

    def progress(completed, total):
        if lost.is_set():
            raise LostClaim
        if completed and completed % 20 == 0:
            with store.tx() as db:
                fenced(db, job)
                event(db, job["id"], "progress", job["worker"], completed=completed, total=total)

    monitor = Thread(target=heartbeat, daemon=True, name="renew-lease")
    monitor.start()
    failure = ""
    result = None
    retry = False
    try:
        pack = registry.get(job["pack"])
        if pack.signature != job["pack_hash"]:
            raise Problem("工作进程的业务包版本不一致，已暂停。", 409)
        if job["phase"] == "plan":
            result = plan(pack, job, store.cfg)
        elif job["phase"] == "commit":
            # Still require a downstream idempotency key. A lease can expire during IO.
            if not renew(store, job):
                raise LostClaim
            result = commit(pack, job, after_write)
        else:
            payload = job["payload"]
            result = compare(
                pack,
                payload.get("prior_config", job["config"]),
                payload["candidate"],
                payload["cases"],
                payload["focus"],
                store.cfg,
                progress,
            )
    except LostClaim:
        return False
    except Problem as exc:
        failure = exc.message
        retry = exc.status in (408, 429, 503, 504)
    except (TimeoutError, ConnectionError, psycopg.OperationalError):
        failure = "下游连接中断，重试时将核查回执。"
        retry = True
    except Exception:
        # Do not copy arbitrary exception text, database details or input into the event log.
        failure = GENERIC_ERROR
    finally:
        stop.set()
        monitor.join(timeout=2)
    if lost.is_set():
        return False
    try:
        finish(
            store,
            job,
            result,
            failure=failure,
            recoverable=retry,
            elapsed_ms=round((monotonic() - started) * 1000, 2),
        )
        return True
    except LostClaim:
        return False


class Consumer:
    def __init__(self, store, registry, name, *, kind="task"):
        self.store, self.registry, self.name = store, registry, name
        self.client = store.redis
        self.kind = kind
        self.stream = store.cfg.channel(kind)
        self.cursor = "0-0"
        self.next_claim = 0.0
        self.ready = False

    def prepare(self):
        try:
            self.client.xgroup_create(self.stream, GROUP, id="0-0", mkstream=True)
        except redis.ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise
        self.ready = True

    def read(self, block=300):
        if not self.ready:
            self.prepare()
        if monotonic() >= self.next_claim:
            self.next_claim = monotonic() + 1.5
            out = self.client.xautoclaim(
                self.stream, GROUP, self.name, min_idle_time=3000, start_id=self.cursor, count=1
            )
            self.cursor = out[0]
            if out[1]:
                return out[1][0]
        batches = self.client.xreadgroup(
            GROUP, self.name, {self.stream: ">"}, count=1, block=block or None
        )
        return batches[0][1][0] if batches else None

    def once(self, block=300, after_write=None):
        try:
            packet = self.read(block)
        except redis.ResponseError as exc:
            self.ready = False
            if "NOGROUP" in str(exc):
                return False
            raise
        if not packet:
            return False
        entry, info = packet
        job = None
        if (
            isinstance(info.get("job"), str)
            and len(info["job"]) <= 64
            and info.get("generation", "").isascii()
            and info.get("generation", "").isdigit()
            and len(info["generation"]) <= 9
        ):
            job = claim(self.store, info, self.name, self.kind)
        # After the database claim commits, the lease reaper is responsible for recovery.
        with suppress(redis.RedisError):
            pipe = self.client.pipeline()
            pipe.xack(self.stream, GROUP, entry)
            pipe.xdel(self.stream, entry)
            pipe.execute()
        if job:
            process(self.store, self.registry, job, after_write)
        return True
