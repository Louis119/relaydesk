"""Exercise the real PostgreSQL + Redis path, including a crash after the side effect."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from relay import jobs
from relay.contracts import Batch, Review
from relay.plugins import Registry
from relay.queueing import Consumer, LostClaim, dispatch, finish, reap
from relay.settings import ROOT, Actor, Settings
from relay.storage import Store
from scripts.fixture import fixture, until

OWNER = Actor("lab", "演练员", "owner")


def crash_on_write():
    store = Store(Settings.env())
    q = Consumer(store, Registry(store), "crash-after-write")
    q.once(block=3000, after_write=lambda item: os._exit(87))
    raise RuntimeError("未触发写后中断。")


def child_env(store):
    return {
        **os.environ,
        "RELAY_SCHEMA": store.cfg.schema,
        "RELAY_LEASE": str(store.cfg.lease),
        "RELAY_AUTH": "",
        "RELAY_DEMO": "0",
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def recovery(store, registry):
    p = registry.get("service")
    row = jobs.intake(store, OWNER, p, Batch(records=[p.inbox[0].model_dump()]))["rows"][0]
    jid = row["id"]
    trace = []

    def stage(name, description):
        with store.tx() as db:
            item = jobs.fetch(db, OWNER, jid)
            received = db.execute(
                "SELECT count(*) AS n FROM deliveries WHERE job=%s", (jid,)
            ).fetchone()["n"]
            trace.append(
                dict(
                    step=name,
                    description=description,
                    phase=item["phase"],
                    state=item["state"],
                    generation=item["generation"],
                    attempts=item["attempts"],
                    delivered=received,
                )
            )
        return item

    def crash_after_send(_):
        raise ConnectionError("模拟消息发出后，数据库事务中断")

    try:
        dispatch(store, after_send=crash_after_send)
    except ConnectionError:
        pass
    assert dispatch(store) == 1
    duplicate = store.redis.xlen(store.cfg.stream)
    assert duplicate == 2
    stage("重复投递", "消息已进队列，发送状态却没能提交。发件箱再次投递，队列里出现两条相同消息。")
    c = Consumer(store, registry, "recovery")
    assert c.once() and c.once()
    first = stage(
        "只领取一次",
        "两个消息使用同一投递代次。第一次领取成功，第二次没能再次更新任务。审批前清单为空。",
    )
    assert first["state"] == "review" and first["attempts"] == 1 and trace[-1]["delivered"] == 0
    jobs.review(
        store,
        registry,
        OWNER,
        jid,
        Review(
            rev=first["rev"], action="approve", target="tech", note="推送故障，按技术流程转交。"
        ),
    )
    stage("批准写入", "审批记录与待发送记录一同提交，新的执行阶段使用同一任务编号。")
    dispatch(store)
    child = subprocess.run(
        [sys.executable, "-m", "scripts.recovery", "--crash-worker"],
        env=child_env(store),
        cwd=ROOT,
        timeout=20,
    )
    assert child.returncode == 87
    stale = stage("写后退出", "子进程已提交交接单，尚未提交任务的完成状态就直接退出。")
    assert stale["state"] == "running" and trace[-1]["delivered"] == 1
    until(lambda: reap(store), timeout=10)
    stage("回收租约", "数据库时钟越过租约截止时间，回收执行权并安排延迟重试。")
    try:
        finish(store, stale, {"receipt": "untrusted", "recovered": False})
    except LostClaim:
        fenced = True
    else:
        raise AssertionError("旧进程不应能写回结果")
    until(lambda: dispatch(store), timeout=10)
    assert c.once()
    final = stage("复用回执", "从下游查到同一幂等键的交接单，核对内容摘要后完成。没有再写一份。")
    assert final["state"] == "done" and final["result"]["recovered"] and trace[-1]["delivered"] == 1
    return dict(
        exit_code=child.returncode,
        lease_s=store.cfg.lease,
        duplicate_messages=duplicate,
        accepted_plans=first["attempts"],
        stale_write_blocked=fenced,
        trace=trace,
        actual_deliveries=trace[-1]["delivered"],
        reused_receipt=final["result"]["recovered"],
    )


def batch(store, registry, n):
    plugin = registry.get("service")
    workers = []
    data = Batch(
        records=[
            dict(ref=f"LOAD-{i:03d}", text=plugin.inbox[i % len(plugin.inbox)].text)
            for i in range(n)
        ]
    )
    try:
        for _ in range(2):
            workers.append(
                subprocess.Popen(
                    [sys.executable, "-m", "relay", "worker"], env=child_env(store), cwd=ROOT
                )
            )

        def ready():
            with store.tx() as db:
                return (
                    db.execute("SELECT count(*) n FROM nodes WHERE role='worker'").fetchone()["n"]
                    == 2
                )

        until(ready)
        start = time.perf_counter()
        jobs.intake(store, OWNER, plugin, data)
        assert all(x["duplicate"] for x in jobs.intake(store, OWNER, plugin, data)["rows"])

        def counts(state):
            with store.tx() as db:
                return db.execute(
                    "SELECT count(*) AS n FROM jobs WHERE state=%s", (state,)
                ).fetchone()["n"]

        def consume(expected):
            for worker in workers:
                assert worker.poll() is None
            reap(store)
            dispatch(store)
            return counts(expected) == n

        until(lambda: consume("review"), timeout=60)
        planned = time.perf_counter()
        with store.tx() as db:
            rows = db.execute("SELECT id,rev FROM jobs ORDER BY id").fetchall()
            assert db.execute("SELECT COUNT(*) n FROM deliveries").fetchone()["n"] == 0
        for row in rows:
            jobs.review(
                store,
                registry,
                OWNER,
                row["id"],
                Review(rev=row["rev"], action="approve", note="合成负载实验中的程序化批准。"),
            )
        until(lambda: consume("done"), timeout=60)
        end = time.perf_counter()
        with store.tx() as db:
            verified = db.execute("""SELECT count(*) AS n,count(distinct d.receipt) AS uniq
                  FROM deliveries d JOIN jobs j ON d.job=j.id
                  WHERE d.receipt=j.result->>'receipt' AND d.fingerprint=j.approval->>'fingerprint'""").fetchone()
            claimed = db.execute(
                "SELECT count(*) n FROM events WHERE kind='claimed' GROUP BY actor ORDER BY n"
            ).fetchall()
        assert (
            len(claimed) == 2
            and verified["n"] == verified["uniq"] == n
            and sum(x["n"] for x in claimed) == n * 2
        )
        return dict(
            submitted=n,
            resubmitted=n,
            workers=len(claimed),
            claims_per_worker=[i["n"] for i in claimed],
            verified=verified["n"],
            distinct_receipts=verified["uniq"],
            duplicates=n - verified["uniq"],
            intake_to_review_ms=round((planned - start) * 1000, 1),
            approve_to_verified_ms=round((end - planned) * 1000, 1),
            total_ms=round((end - start) * 1000, 1),
        )
    finally:
        for child in workers:
            child.terminate()
        for child in workers:
            try:
                child.wait(timeout=6)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=ROOT / "reports/local/recovery.json")
    p.add_argument("--crash-worker", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--count", type=int, default=200)
    args = p.parse_args()
    if args.crash_worker:
        if not os.getenv("RELAY_SCHEMA", "").startswith("lab_"):
            p.error("仅允许隔离实验。")
        crash_on_write()
    if not 20 <= args.count <= 250:
        p.error("样本量应为 20 到 250。")
    with fixture(lease=2) as (db, registry):
        with db.tx() as sql:
            version = sql.execute("SHOW server_version").fetchone()["server_version"]
        data = dict(
            postgres=version,
            redis=db.redis.info("server")["redis_version"],
            failure=recovery(db, registry),
        )
    with fixture(lease=20) as (db, registry):
        data["load"] = batch(db, registry, args.count)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("写后退出，实际交接单数", data["failure"]["actual_deliveries"])
    print(data["load"])


if __name__ == "__main__":
    main()
