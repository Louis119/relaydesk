"""Concurrency, transport loss, retries and downstream verification on real dependencies."""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier

import pytest
import redis

from relay import jobs, queries, queueing, tools
from relay.contracts import Batch, Delivery, Review
from relay.queueing import GROUP, Consumer, LostClaim, claim, dispatch, finish, process, reap, renew
from relay.settings import Problem
from relay.storage import migrate


def count(s, query, params=()):
    with s.tx() as db:
        return db.execute(query, params).fetchone()["n"]


def ready(s, jid):
    # Move a scheduled retry to the present without changing attempts or generation.
    with s.tx() as db:
        db.execute("UPDATE jobs SET due=now() WHERE id=%s", (jid,))
        db.execute("UPDATE outbox SET ready_at=now() WHERE job=%s", (jid,))


def barrier_map(n, fn):
    barrier = Barrier(n)

    def work(i):
        barrier.wait(timeout=8)
        return fn(i)

    with ThreadPoolExecutor(max_workers=n) as pool:
        return list(pool.map(work, range(n)))


def test_migrations_repeatable_and_drift_detected(desk):
    d = desk
    migrate(d.s.cfg)
    with d.s.tx() as db:
        db.execute("UPDATE migrations SET checksum='invalid' WHERE name='001_init.sql'")
    with pytest.raises(RuntimeError, match="迁移"):
        migrate(d.s.cfg)


def test_idempotent_same_reference_and_batch_rollback(desk):
    d = desk
    first = d.send()
    assert d.send() == first
    with pytest.raises(Problem, match="整批") as conflict:
        jobs.intake(
            d.s,
            d.a,
            d.p,
            Batch(records=[dict(ref="NEW", text="新增"), dict(ref="SRC-001", text="已更改")]),
        )
    assert conflict.value.status == 409
    with pytest.raises(Problem):
        d.send(priority=8)
    assert (
        count(d.s, "SELECT count(*) n FROM jobs")
        == count(d.s, "SELECT count(*) n FROM outbox")
        == 1
    )
    assert [e["kind"] for e in d.detail(first)["events"]] == ["submitted"]


def test_concurrent_intake_and_approval(desk):
    d = desk
    ids = barrier_map(7, lambda i: d.send())
    assert len(set(ids)) == 1
    job = ids[0]
    d.walk()
    rev = d.detail(job)["rev"]

    def compete(i):
        try:
            jobs.review(
                d.s,
                d.r,
                replace(d.a, name=f"处理人-{i}"),
                job,
                Review(rev=rev, action="approve", learn=True),
            )
        except Problem as err:
            return err.status
        return 200

    result = barrier_map(6, compete)
    assert sorted(result) == [200] + [409] * 5
    d.walk()
    assert count(d.s, "SELECT count(*) n FROM deliveries") == 1
    assert count(d.s, "SELECT count(*) n FROM gold") == 1
    assert sum(x["kind"] == "approved" for x in d.detail(job)["events"]) == 1


def test_approval_is_required_and_terminal_rejection(desk):
    d = desk
    job = d.send()
    with pytest.raises(Problem):
        d.review(job)
    d.walk()
    state = d.detail(job)
    assert state["state"] == "review" and not state["approval"]
    assert dispatch(d.s) == 0
    with pytest.raises(Problem):
        tools.commit(d.p, state)
    with pytest.raises(Problem):
        d.review(job, target="tech")
    with pytest.raises(Problem):
        d.review(job, target="invented", note="不应接受")
    for arg in (dict(), dict(note="无效", learn=True), dict(note="无效", target="tech")):
        with pytest.raises(Problem):
            jobs.review(d.s, d.r, d.a, job, Review(rev=state["rev"], action="reject", **arg))
    jobs.review(d.s, d.r, d.a, job, Review(rev=state["rev"], action="reject", note="内容不明确"))
    assert d.detail(job)["state"] == "rejected"
    assert count(d.s, "SELECT count(*) n FROM deliveries") == 0
    assert dispatch(d.s) == 0
    with pytest.raises(Problem):
        d.review(job)


def test_future_priority_and_cancelled_in_flight(desk):
    d = desk
    delayed = d.send("LATER", delay=3600)
    low = d.send("LOW", priority=1)
    high = d.send("HIGH", priority=8)
    assert dispatch(d.s, limit=1) == 1
    assert d.worker.once(block=0)
    assert d.detail(high)["state"] == "review"
    assert d.detail(delayed)["state"] == d.detail(low)["state"] == "queued"
    assert dispatch(d.s) == 1
    assert jobs.manual(d.s, d.a, low, d.detail(low)["rev"], "cancel")["state"] == "cancelled"
    assert d.worker.once(block=0) and d.detail(low)["state"] == "cancelled"
    assert dispatch(d.s) == 0 and queries.summary(d.s, d.a, d.p)["scheduled"] == 1
    ready(d.s, delayed)
    d.walk()
    assert d.detail(delayed)["state"] == "review"
    d.review(high)
    with pytest.raises(Problem, match="取消"):
        jobs.manual(d.s, d.a, high, d.detail(high)["rev"], "cancel")


def test_priority_aging(desk):
    d = desk
    forgotten = d.send("OLD", priority=0)
    d.send("HIGH", priority=9)
    with d.s.tx() as db:
        db.execute("UPDATE outbox SET ready_at=now()-interval '6 min' WHERE job=%s", (forgotten,))
    assert dispatch(d.s, limit=1) == 1
    assert d.worker.once(block=0) and d.detail(forgotten)["state"] == "review"


def test_redis_unavailable_does_not_drop_outbox(desk, monkeypatch):
    d = desk

    def broken(*args, **kwargs):
        raise redis.ConnectionError("simulated")

    with monkeypatch.context() as patch:
        patch.setattr(d.s.redis, "pipeline", broken)
        patch.setattr(d.s.redis, "ping", broken)
        job = d.send()
        assert not queries.operations(d.s, d.a, d.p)["queue"]
        with pytest.raises(redis.ConnectionError):
            dispatch(d.s)
    assert count(d.s, "SELECT count(*) n FROM outbox WHERE sent_at IS NULL AND sends=0") == 1
    d.walk()
    assert d.detail(job)["state"] == "review"


def test_stream_lost_and_redelivered_after_grace(desk):
    d = desk
    job = d.send()
    d.worker.prepare()
    assert dispatch(d.s) == 1 and dispatch(d.s) == 0
    before = d.s.redis.xrange(d.s.cfg.stream)
    assert len(before) == 1
    assert set(before[0][1]) == {"job", "generation"}
    d.s.redis.delete(d.s.cfg.stream)
    assert not d.worker.once(block=0)
    with d.s.tx() as db:
        db.execute("UPDATE outbox SET sent_at=now()-interval '31 seconds'")
    d.walk()
    assert d.detail(job)["state"] == "review"


def test_abandoned_pending_packet_is_claimed(desk):
    d = desk
    job = d.send()
    dispatch(d.s)
    msg_id, _ = d.worker.read(block=0)
    # Simulate a process that stopped after XREADGROUP, before PostgreSQL claim.
    d.s.redis.xclaim(d.s.cfg.stream, GROUP, "dead", 0, [msg_id], idle=10000)
    worker = Consumer(d.s, d.r, "replacement")
    assert worker.once(block=0)
    assert d.detail(job)["state"] == "review"
    assert d.s.redis.xpending(d.s.cfg.stream, GROUP)["pending"] == 0


def test_duplicate_dispatch_and_poison_packets_do_not_repeat_work(desk):
    d = desk
    job = d.send()

    def interrupt(_):
        raise ConnectionError

    with pytest.raises(ConnectionError):
        dispatch(d.s, after_send=interrupt)
    assert dispatch(d.s) == 1
    for ticket in (
        {"job": job, "generation": "one"},
        {"generation": "1"},
        {"job": job, "generation": "9" * 26},
    ):
        d.s.redis.xadd(d.s.cfg.stream, ticket)
    assert d.s.redis.xlen(d.s.cfg.stream) == 5
    for _ in range(5):
        assert d.worker.once(block=0)
    assert not d.worker.once(block=0) and d.s.redis.xlen(d.s.cfg.stream) == 0
    assert sum(e["kind"] == "claimed" for e in d.detail(job)["events"]) == 1


def test_concurrent_claim_stale_generation_and_fenced_worker(desk):
    d = desk
    job = d.send()
    packet = dict(job=job, generation=1)
    answers = barrier_map(6, lambda i: claim(d.s, packet, f"w-{i}"))
    assert sum(v is not None for v in answers) == 1
    taken = next(v for v in answers if v is not None)
    assert renew(d.s, taken)
    with d.s.tx() as db:
        db.execute("UPDATE jobs SET lease_until=now()-interval '1 second' WHERE id=%s", (job,))
    assert not renew(d.s, taken)
    assert not process(d.s, d.r, taken)
    assert reap(d.s) == 1
    with pytest.raises(LostClaim):
        finish(d.s, taken, failure="late")
    ready(d.s, job)
    assert claim(d.s, packet, "stale") is None
    d.walk()
    assert d.detail(job)["state"] == "review"
    assert d.detail(job)["attempts"] == 2


def test_transient_commit_errors_backoff_dead_letter_and_redrive(desk, monkeypatch):
    d = desk
    job = d.send()
    d.walk()
    d.review(job)

    def unavailable(*args):
        raise TimeoutError("internal credential must not be logged")

    with monkeypatch.context() as patch:
        patch.setattr(d.p.tool, "put", unavailable)
        for attempt in range(1, 5):
            d.walk()
            view = d.detail(job)
            assert view["attempts"] == attempt
            if attempt != 4:
                assert view["state"] == "queued" and view["events"][-1]["details"][
                    "delay"
                ] == 2 ** (attempt - 1)
                ready(d.s, job)
    assert view["state"] == "failed" and dispatch(d.s) == 0
    assert queries.operations(d.s, d.a, d.p)["stats"]["dead"] == 1
    assert "credential" not in json.dumps(view, default=str)
    with pytest.raises(Problem):
        jobs.manual(d.s, replace(d.a, role="operator"), job, view["rev"], "retry")
    jobs.manual(d.s, d.a, job, view["rev"], "retry")
    d.walk()
    assert d.detail(job)["state"] == "done"
    assert count(d.s, "SELECT count(*) n FROM deliveries") == 1


def test_generic_adapter_failure_does_not_echo_exception(desk, monkeypatch):
    d = desk
    job = d.send()

    def fatal(*args):
        raise RuntimeError("internal-token-value")

    monkeypatch.setattr(queueing, "plan", fatal)
    d.walk()
    state = d.detail(job)
    assert state["state"] == "failed" and state["last_error"] == queueing.GENERIC_ERROR
    assert "internal-token-value" not in json.dumps(state, default=str)


def test_receipt_missing_or_wrong_stops_completion(desk, monkeypatch):
    d = desk
    job = d.send()
    d.walk()
    d.review(job)
    info = d.detail(job)
    token = "deliver:" + job
    item = Delivery(token, d.a.space, d.p.key, job, info["approval"]["content"])
    with pytest.raises(Problem):
        tools.commit(d.p, {**info, "approval": {**info["approval"], "fingerprint": "bad"}})
    with monkeypatch.context() as patch:
        patch.setattr(d.p.tool, "put", lambda item: None)
        with pytest.raises(TimeoutError):
            tools.commit(d.p, info)
    with monkeypatch.context() as patch:
        patch.setattr(
            d.p.tool,
            "lookup",
            lambda item: dict(fingerprint="invalid", tool="handover", receipt="bad"),
        )
        d.walk()
        assert d.detail(job)["state"] == "failed"
    assert count(d.s, "SELECT count(*) n FROM deliveries") == 0
    saved = d.p.tool.put(item)
    assert saved == d.p.tool.put(item)
    with pytest.raises(Problem):
        d.p.tool.lookup(replace(item, content={"label": "changed"}))
    with pytest.raises(Problem):
        with d.s.tx() as db:
            tools.record_receipt(db, info, {**saved, "receipt": "wrong"})
    assert jobs.manual(d.s, d.a, job, d.detail(job)["rev"], "retry")["state"] == "queued"
    d.walk()
    assert d.detail(job)["result"]["recovered"]


def test_pack_signature_mismatch_stops_planning(desk):
    d = desk
    job = d.send()
    d.r.packs["service"] = replace(d.p, revision="other")
    d.walk()
    assert d.detail(job)["state"] == "failed"
    with pytest.raises(Problem, match="版本"):
        jobs.intake(d.s, d.a, d.r.get("service"), Batch(records=[dict(ref="new", text="请求")]))


def test_busy_stream_does_not_grow_while_workers_are_offline(desk):
    d = desk
    jobs_by_id = [d.send("WAIT-" + str(i)) for i in range(6)]
    assert dispatch(d.s) == 6
    initial = d.s.redis.xrange(d.s.cfg.stream)
    assert len(initial) == 6
    # Advance just the outbox clock, without waiting 4 x 30 seconds.
    for _ in range(4):
        with d.s.tx() as db:
            db.execute("UPDATE outbox SET checked_at=now()-interval '35 seconds'")
        assert dispatch(d.s) == 0
        assert d.s.redis.xrange(d.s.cfg.stream) == initial
    d.s.redis.xdel(d.s.cfg.stream, *[pair[0] for pair in initial[:2]])
    with d.s.tx() as db:
        db.execute("UPDATE outbox SET checked_at=now()-interval '35 seconds'")
    assert dispatch(d.s) == 2 and d.s.redis.xlen(d.s.cfg.stream) == 6
    assert count(d.s, "SELECT sum(sends) n FROM outbox") == 8
    for _ in jobs_by_id:
        assert d.worker.once(block=0)
    assert all(d.detail(job)["state"] == "review" for job in jobs_by_id)


def test_live_heartbeat_prevents_expiration_and_lost_lease_cannot_complete(desk, monkeypatch):
    import threading

    d = desk
    job = d.send()
    first = claim(d.s, dict(job=job, generation=1), "renew-worker")
    observed = threading.Event()
    original = queueing.plan

    def slow_plan(*args):
        assert observed.wait(timeout=5)
        return original(*args)

    def renewal(store, claimed):
        valid = renew(store, claimed)
        observed.set()
        return valid

    monkeypatch.setattr(queueing, "plan", slow_plan)
    monkeypatch.setattr(queueing, "renew", renewal)
    assert process(d.s, d.r, first) and observed.is_set()
    assert d.detail(job)["state"] == "review"
    next_id = d.send("ANOTHER")
    claim2 = claim(d.s, dict(job=next_id, generation=1), "lost-worker")
    observed.clear()

    def lost(*args):
        observed.set()
        return False

    monkeypatch.setattr(queueing, "renew", lost)
    assert not process(d.s, d.r, claim2)
    assert d.detail(next_id)["state"] == "running"


def test_two_streams_isolate_a_stopped_evaluator_from_approvals(desk):
    from relay import releases
    from relay.contracts import Patch, Trial

    d = desk
    cfg = d.s.cfg
    replay = cfg.channel("replay")
    with pytest.raises(ValueError):
        cfg.channel("missing")
    for i in range(5):
        releases.experiment(
            d.s, d.a, d.p, Trial(ref=f"E-{i}", epoch=1, patch=Patch(terms=["重复"], target="tech"))
        )
    assert dispatch(d.s, limit=3, kind="replay") == 3
    jid = d.send()
    assert dispatch(d.s, limit=1, kind="task") == 1
    assert d.s.redis.xlen(replay) == 3 and d.s.redis.xlen(cfg.stream) == 1
    assert d.worker.once(block=0) and not d.worker.once(block=0)
    d.review(jid)
    assert dispatch(d.s, kind="task") == 1 and d.worker.once(block=0)
    assert d.detail(jid)["state"] == "done"
    assert queries.operations(d.s, d.a, d.p)["stats"]["replay_ready"] == 5
    assert dispatch(d.s, kind="replay") == 2
    with d.s.tx() as db:
        db.execute("UPDATE outbox SET sent_at=now()-interval '35 seconds'")
    assert dispatch(d.s) == 0
    assert d.s.redis.xlen(replay) == 5
    packet = d.s.redis.xrange(replay, count=1)[0][1]
    assert not claim(d.s, packet, "wrong-channel", "task")
    for _ in range(5):
        assert d.evaluator.once(block=0)
    assert d.s.redis.xlen(replay) == 0
    assert queries.operations(d.s, d.a, d.p)["stats"]["replay_ready"] == 0
    assert queries.receipts(d.s, d.a, d.p, 10, 0)["total"] == 1


def test_wrong_lane_is_acknowledged_but_cannot_steal_a_task(desk):
    d = desk
    jid = d.send()
    d.s.redis.xadd(d.s.cfg.channel("replay"), dict(job=jid, generation=1))
    assert d.evaluator.once(block=0)
    assert d.detail(jid)["state"] == "queued" and not d.detail(jid)["attempts"]
    assert dispatch(d.s, kind="task") == 1
    assert d.worker.once(block=0) and d.detail(jid)["state"] == "review"
