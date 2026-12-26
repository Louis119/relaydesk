"""Regression gates, version conflicts and case-set history tested against PostgreSQL."""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier

import pytest
from psycopg.types.json import Jsonb

from relay import casebooks, jobs, queries, releases
from relay.contracts import Batch, CaseUpload, Patch, Promote, Rollback, Trial
from relay.settings import ROOT, Problem

RULE = Patch(terms=["重复", "推送"], target="tech")
EXTRA = (ROOT / "examples/service/boundary.csv").read_text(encoding="utf-8")


def accept(d, job, epoch=1):
    return releases.promote(d.s, d.r, d.a, job["id"], Promote(epoch=epoch, note="已核对案例"))


def status(d):
    return releases.status(d.s, d.a, d.p)


def sample(d, raw=EXTRA, commit=True, restore=None):
    data = {"restore": restore} if restore else {"csv_text": raw}

    def send(**args):
        return releases.import_cases(d.s, d.a, d.p, CaseUpload(**data, **args))

    preview = send()
    if commit:
        return send(preview_id=preview["preview_id"], note="合成案例")
    return preview


def change(d):
    job = d.correct()
    trial = d.replay(source_job=job, patch=RULE)
    assert trial["result"]["passed"]
    return trial


def test_user_path_second_round_and_rollback(desk):
    d = desk
    job = d.correct()
    original = d.detail(job)
    request_id = original["result"]["receipt"]
    assert (
        original["approval"]["suggested"] == "billing" and original["approval"]["target"] == "tech"
    )
    assert original["plan"]["procedure"]["doc"].startswith("FIN-")
    assert original["approval"]["content"]["doc"].startswith("SRE-")
    ideas = releases.ideas(d.s, d.r, d.a, job)
    assert len(ideas["items"]) == 2 and ideas["items"][1]["patch"] == RULE.model_dump()
    a, b = [
        d.replay(ref=f"LAB-{n}", source_job=job, patch=item["patch"])
        for n, item in enumerate(ideas["items"])
    ]
    assert a["result"]["losses"] == 4 and b["result"]["losses"] == 0
    assert a["state"] == b["state"] == "done"
    assert b["result"]["cohorts"]["feedback"]["total"] == 1
    assert "cases" not in b["payload"]
    with pytest.raises(Problem, match="未通过"):
        accept(d, a)
    delayed = d.send("v1", delay=3600)
    assert accept(d, b) == dict(active=2, epoch=2)
    with d.s.tx() as db:
        db.execute("UPDATE jobs SET due=now() WHERE id=%s", (delayed,))
        db.execute("UPDATE outbox SET ready_at=now() WHERE job=%s", (delayed,))
    current = d.send("v2")
    d.walk(2)
    assert (
        d.detail(delayed)["policy"] == 1
        and d.detail(delayed)["plan"]["decision"]["target"] == "billing"
    )
    assert (
        d.detail(current)["policy"] == 2
        and d.detail(current)["plan"]["decision"]["target"] == "tech"
    )
    assert d.detail(job)["result"]["receipt"] == request_id
    assert sample(d)["added"] == 24
    assert status(d)["size"] == 77
    audit = d.replay(ref="AUDIT", epoch=2, audit=True)
    res = audit["result"]
    assert audit["payload"]["audit_of"] == 1
    assert res["wins"] == res["losses"] == 3
    assert [x["term"] for x in res["proposal"]["edits"]] == ["扣款", "收款", "发票"]
    assert res["cohorts"]["imported"]["total"] == 24
    with pytest.raises(Problem, match="复查"):
        accept(d, audit, 2)
    updated = d.replay(ref="V3", epoch=2, patch=res["proposal"]["patch"], remove_first=True)
    assert updated["result"]["after"]["correct"] == 61
    assert updated["result"]["losses"] == 0 and updated["result"]["passed"]
    assert accept(d, updated, epoch=2) == dict(active=3, epoch=3)
    financial = d.send("v3", "请核实实际重复扣款，银行流水已推送到手机")
    d.walk()
    assert d.detail(financial)["plan"]["decision"]["target"] == "billing"
    restored = releases.rollback(d.s, d.a, d.p, Rollback(epoch=3, target=1, note="撤销实验"))
    assert restored == dict(active=1, epoch=4)
    assert status(d)["head"]["highest"] == 3
    assert len(status(d)["history"]) == 3
    assert queries.summary(d.s, d.a, d.p)["delivered"] == 1
    assert d.detail(job)["approval"] == original["approval"]
    with pytest.raises(Problem):
        releases.rollback(d.s, d.a, d.p, Rollback(epoch=4, target=3, note="不能向前跳"))
    newer = d.replay(ref="V4", epoch=4, patch=res["proposal"]["patch"])
    assert accept(d, newer, epoch=4) == dict(active=4, epoch=5)


def test_import_is_atomic_idempotent_preview_and_undo(desk):
    d = desk
    assert sample(d, commit=False)["total"] == 24
    assert status(d)["imported"] == 0
    with pytest.raises(Problem, match="预览"):
        releases.import_cases(
            d.s, d.a, d.p, CaseUpload(csv_text=EXTRA, preview_id="a" * 64, note="过期版本")
        )
    p = sample(d, commit=False)
    with pytest.raises(Problem, match="预览"):
        releases.import_cases(
            d.s,
            d.a,
            d.p,
            CaseUpload(
                csv_text=EXTRA.replace("H06", "Z06"), preview_id=p["preview_id"], note="内容变动"
            ),
        )
    with pytest.raises(Problem, match="来源"):
        releases.import_cases(d.s, d.a, d.p, CaseUpload(csv_text=EXTRA, preview_id=p["preview_id"]))
    assert sample(d)["version"] == 2
    second = sample(d)
    assert not second["changed"] and second["added"] == 0 and second["reused"] == 24
    assert status(d)["head"]["labels_rev"] == 1
    with pytest.raises(Problem, match="预览"):
        releases.import_cases(
            d.s, d.a, d.p, CaseUpload(csv_text=EXTRA, preview_id=p["preview_id"], note="重复确认")
        )
    assert sample(d, restore=1)["removed"] == 24
    assert status(d)["imported"] == 0 and status(d)["size"] == 52
    assert sample(d, restore=2)["total"] == 24
    book = casebooks.history(d.s, d.a, d.p)
    assert [s["size"] for s in book["history"]] == [24, 0, 24, 0]
    assert book["history"][0]["restored_from"] == 2
    assert queries.summary(d.s, d.a, d.p)["counts"]["task"] == {}
    assert queries.summary(d.s, d.a, d.p)["delivered"] == 0
    with pytest.raises(Problem, match="找不到"):
        sample(d, restore=55)


def test_import_rejects_same_text_from_any_source(desk):
    d = desk
    csv = "ref,text,target\nC01,{},tech"
    with pytest.raises(Problem):
        sample(d, csv.format(d.p.cases[0].text))
    d.correct()
    with pytest.raises(Problem):
        sample(d, csv.format(d.p.inbox[0].text))
    with pytest.raises(Problem):
        sample(d, "ref,text,target\nX11,测试 a@example.org,tech\nX12,测试 b@example.org,billing")
    assert not status(d)["imported"]
    sample(d, csv.format("设备撤回异常"))
    jid = d.send("DUPLICATE", "设备撤回异常")
    d.walk()
    with pytest.raises(Problem, match="导入过"):
        d.review(jid, learn=True)
    assert d.detail(jid)["state"] == "review"


def test_manual_feedback_has_single_vote_and_invalidates_previous_focus(desk):
    d = desk
    first = d.correct()
    second = d.send("SECOND")
    d.walk()
    d.review(second, learn=True)
    d.walk()
    assert len(status(d)["feedback"]) == 1 and status(d)["feedback"][0]["job"] == second
    assert status(d)["head"]["labels_rev"] == 2
    with pytest.raises(Problem):
        releases.ideas(d.s, d.r, d.a, first)
    with pytest.raises(Problem):
        releases.experiment(d.s, d.a, d.p, Trial(ref="bad", epoch=1, patch=RULE, source_job=first))
    existing = d.send("REFERENCE", d.p.cases[0].text)
    d.walk()
    with pytest.raises(Problem, match="基准"):
        d.review(existing, learn=True)


@pytest.mark.parametrize(
    "reason", ["new_feedback", "casebook", "corpus", "procedure", "record", "policy", "model"]
)
def test_stale_or_inconsistent_success_is_rejected(desk, reason):
    d = desk
    valid = change(d)
    if reason == "new_feedback":
        j = d.send("NEXT", "这台机器经常无响应")
        d.walk()
        d.review(j, learn=True)
    elif reason == "casebook":
        sample(d)
    elif reason == "corpus":
        d.r.packs["service"] = replace(d.p, cases=d.p.cases[1:])
    elif reason == "procedure":
        d.r.packs["service"] = replace(d.p, revision="100")
    else:
        result = valid["result"]
        payload = valid["payload"]
        with d.s.tx() as db:
            if reason == "record":
                result["rows"][0].update(was=True, correct=False)
            elif reason == "policy":
                result["candidate"] = {**result["candidate"], "prompt": "context"}
            else:
                candidate = {**result["candidate"], "engine": "model", "model": "unavailable"}
                result["candidate"] = candidate
                payload["candidate"] = candidate
                db.execute(
                    "UPDATE jobs SET payload=jsonb_set(payload,'{candidate}',%s) WHERE id=%s",
                    (Jsonb(candidate), valid["id"]),
                )
            db.execute("UPDATE jobs SET result=%s WHERE id=%s", (Jsonb(result), valid["id"]))
    with pytest.raises(Problem) as exc:
        accept(d, valid)
    assert exc.value.status == 409
    assert status(d)["head"]["active"] == 1


def test_concurrent_release_uses_epoch_and_blocks_reuse_after_rollback(desk):
    d = desk
    candidate = change(d)
    other = d.replay(ref="RACE", patch=RULE)
    gate = Barrier(2)

    def compete(proposal):
        gate.wait(timeout=6)
        try:
            return accept(d, proposal)["active"]
        except Problem as exc:
            return exc.status

    with ThreadPoolExecutor(2) as pool:
        result = list(pool.map(compete, [candidate, other]))
    assert sorted(result) == [2, 409]
    assert len(status(d)["versions"]) == 2
    old = other if result[0] == 2 else candidate
    releases.rollback(d.s, d.a, d.p, Rollback(epoch=2, target=1, note="还原策略"))
    with pytest.raises(Problem):
        accept(d, old, epoch=3)
    assert status(d)["head"]["active"] == 1


def test_queued_trial_is_a_snapshot_and_never_writes(desk):
    d = desk
    focus = d.correct()
    trial = Trial(ref="ONE", epoch=1, source_job=focus, patch=RULE)
    record = releases.experiment(d.s, d.a, d.p, trial)
    assert releases.experiment(d.s, d.a, d.p, trial)["duplicate"]
    with pytest.raises(Problem):
        releases.experiment(d.s, d.a, d.p, trial.model_copy(update=dict(source_job="")))
    with pytest.raises(Problem):
        accept(d, record)
    sample(d)
    d.walk()
    done = d.detail(record["id"])
    assert done["result"]["after"]["total"] == 53 and done["result"]["passed"]
    assert queries.receipts(d.s, d.a, d.p, 30, 0)["total"] == 1
    with pytest.raises(Problem):
        accept(d, done)
    assert [x["details"]["completed"] for x in done["events"] if x["kind"] == "progress"] == [
        20,
        40,
    ]


def test_no_helper_bypasses_authorization_or_terms_masking(desk):
    d = desk
    viewer = replace(d.a, role="viewer")
    for trial in (
        Trial(ref="private", epoch=1, patch=Patch(terms=["13800000001"], target="tech")),
        Trial(ref="13900000000", epoch=1, patch=RULE),
        Trial(ref="audit-first", epoch=1, audit=True),
    ):
        with pytest.raises(Problem):
            releases.experiment(d.s, d.a, d.p, trial)
    with pytest.raises(Problem):
        releases.import_cases(d.s, viewer, d.p, CaseUpload(csv_text=EXTRA))
    with pytest.raises(Problem):
        releases.experiment(d.s, viewer, d.p, Trial(ref="NEW", epoch=1, patch=RULE))
    assert "13900000000" not in json.dumps(status(d), default=str)


def test_workspace_locks_are_separate(desk):
    d = desk
    jid = d.correct()
    accept(d, d.replay(patch=RULE))
    other = replace(d.a, space="separate")
    with pytest.raises(Problem):
        queries.detail(d.s, other, jid)
    same_ref = jobs.intake(
        d.s, other, d.p, Batch(records=[dict(ref="SRC-001", text="不同项目工单")])
    )
    assert same_ref["rows"][0]["id"] != jid and same_ref["rows"][0]["policy"] == 1
    assert not releases.status(d.s, other, d.p)["feedback"]
    assert queries.receipts(d.s, other, d.p, 1, 0)["total"] == 0
