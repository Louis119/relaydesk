"""A host-side, standard-library exercise. Run from manage.py in its temporary project only."""

import json
import re
import subprocess
import time
import urllib.request

SCOPE = "/api/packs/service/"


def wait(fn, limit=35):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        if result := fn():
            return result
        time.sleep(0.15)
    raise TimeoutError("没有在预期时间内收到恢复结果。")


def probe(cmd, project, run, root):
    if not re.fullmatch(r"relaycheck-[0-9a-f]{16}", project) or cmd[cmd.index("-p") + 1] != project:
        raise ValueError("仅能在本次验收临时创建的应用栈中断开队列。")
    run(
        *cmd,
        "up",
        "--no-build",
        "-d",
        "--wait",
        "--scale",
        "worker=2",
        "api",
        "worker",
        "evaluator",
        "dispatcher",
    )
    endpoint = subprocess.check_output([*cmd, "port", "api", "8000"], cwd=root, text=True).strip()
    if not re.fullmatch(r"127\.0\.0\.1:[0-9]{2,5}", endpoint):
        raise ValueError("验收环境应使用独立的本机临时端口。")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def request(path, payload=None):
        body = None if payload is None else json.dumps(payload).encode()
        req = urllib.request.Request(
            "http://" + endpoint + path,
            data=body,
            headers={"Content-Type": "application/json", "X-Workspace": "mine"},
        )
        with opener.open(req, timeout=10) as res:
            return json.load(res)

    def worker_count(role="worker"):
        return sum(
            n["role"] == role and n["online"] for n in request(SCOPE + "operations")["nodes"]
        )

    assert request("/health")["product"] == "relaydesk"
    assert set(p["key"] for p in request("/api/info")["packs"]) == {
        "service",
        "engineering",
        "training",
    }
    assert not request(SCOPE + "jobs")["total"]
    wait(lambda: worker_count() == 2 and worker_count("evaluator") == 1)
    records = [
        dict(ref=f"OFF-{i:02d}", text=f"第 {i} 条提醒被重复推送了三次，请协助排查。")
        for i in range(12)
    ]
    # Leave three requests for the offline evaluator while workers handle tickets.
    evaluation = "/api/packs/engineering/"
    run(*cmd, "stop", "-t", "6", "evaluator")
    pending = []
    for n in range(3):
        pending.append(
            request(
                evaluation + "replays",
                dict(ref=f"ISOLATE-{n}", epoch=1, patch=dict(terms=[f"示例{n}"], target="client")),
            )
        )
    wait(lambda: request(evaluation + "operations")["stats"]["waiting"] == len(pending))
    run(*cmd, "stop", "-t", "4", "queue")
    try:
        sent = request(SCOPE + "jobs", {"records": records})["rows"]
        repeated = request(SCOPE + "jobs", {"records": records})["rows"]
        down = request(SCOPE + "operations")
        assert not down["queue"] and down["stats"]["outbox"] == len(sent) == len(records)
        assert [r["id"] for r in sent] == [r["id"] for r in repeated] and all(
            r["duplicate"] for r in repeated
        )
        assert not request(SCOPE + "deliveries")["total"]
    finally:
        stop_end = time.monotonic()
        run(*cmd, "start", "queue")
    wait(lambda: request(SCOPE + "jobs?state=review")["total"] == len(records))
    elapsed = round((time.monotonic() - stop_end) * 1000)
    up = request(SCOPE + "operations")
    assert up["queue"] and up["stats"]["outbox"] == up["stats"]["waiting"] == 0
    assert request(SCOPE + "deliveries")["total"] == 0
    item = "/api/jobs/" + sent[0]["id"]
    rev = request(item)["rev"]
    request(
        item + "/review",
        dict(rev=rev, action="approve", target="tech", learn=True, note="演练脚本确认"),
    )
    wait(lambda: request(item)["state"] == "done")
    assert request(SCOPE + "deliveries")["total"] == 1
    stalled = request(evaluation + "jobs?kind=replay&state=queued")["total"]
    assert stalled == len(pending)
    assert request(evaluation + "operations")["stats"]["replay_ready"] == stalled
    run(*cmd, "start", "evaluator")
    wait(lambda: request(evaluation + "jobs?kind=replay&state=done")["total"] == stalled)
    for row in pending:
        experiment = request("/api/jobs/" + row["id"])
        assert any(
            e["actor"].startswith("evaluator-") and e["kind"] == "evaluated"
            for e in experiment["events"]
        )
    assert not request(evaluation + "deliveries")["total"]
    choices = request(item + "/ideas")["items"]
    tests = [
        request(
            SCOPE + "replays",
            dict(ref=f"PROBE-{n}", epoch=1, source_job=sent[0]["id"], patch=r["patch"]),
        )
        for n, r in enumerate(choices)
    ]
    wait(lambda: request(SCOPE + "jobs?kind=replay&state=done")["total"] == 2)
    result = [request("/api/jobs/" + j["id"])["result"] for j in tests]
    assert [r["passed"] for r in result] == [False, True]
    assert request(SCOPE + "deliveries")["total"] == 1
    assert request(SCOPE + "jobs")["total"] == len(records)
    return dict(
        test="docker-compose-stop-redis",
        synthetic=True,
        workers=2,
        isolation=dict(
            stalled_replays=stalled,
            reviewed_while_stopped=len(records),
            verified_while_stopped=1,
            resumed=stalled,
            replay_deliveries=0,
        ),
        queue_offline=not down["queue"],
        submitted=len(records),
        submitted_again=len(repeated),
        pending_in_postgres=down["stats"]["outbox"],
        reached_review=len(records),
        unclaimed_after_recovery=up["stats"]["waiting"],
        lost=0,
        duplicate_tasks=0,
        recovery_ms=elapsed,
        deliveries_before_approval=0,
        approvals=1,
        replay_losses=[r["losses"] for r in result],
        actual_deliveries=1,
    )
