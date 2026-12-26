import json
from dataclasses import asdict, replace

import httpx
import pytest
from pydantic import ValidationError

from relay import planner
from relay.contracts import Patch, Policy, Trial
from relay.evaluate import compare, metrics
from relay.plugins import service
from relay.releases import build_candidate
from relay.settings import Problem
from scripts.benchmark import OFFLINE, exercise, samples

DESK = service.build(None)
BASE = Policy()
RULE = Patch(terms=["重复", "推送"], target="tech")
LOCAL = replace(OFFLINE, model="test-local", model_url="http://127.0.0.1:19999/v1")


def test_correct_and_trace_to_source():
    text = DESK.inbox[0].text
    wrong = planner.plan(
        DESK, dict(config=BASE.model_dump(), payload=dict(text=text), policy=1), OFFLINE
    )
    assert wrong["decision"]["target"] == "billing"
    assert wrong["decision"]["evidence"] == ["重复"]
    assert wrong["procedure"]["doc"].startswith("FIN-")
    select = planner.decide(DESK, text, Policy(patches=[RULE]), planner.Model(OFFLINE))
    assert select["target"] == "tech" and select["via"] == "patch"
    sop = planner.procedure(DESK, "tech", "全员反馈" + text)
    assert sop["priority"] == "P0" and sop["urgent"] == ["全员"] and sop["tool"] == "handover"
    assert len(sop["steps"]) == 3 and sop["edition"] == DESK.revision


def test_examples_were_really_evaluated():
    actual = exercise()
    for name, values in {
        "service": (46, 44, 47, 53, 4),
        "engineering": (33, 32, 34, 35, 3),
        "training": (6, 6, 7, 7, 1),
    }.items():
        a, b = actual["lessons"][name]["trials"]
        assert (
            a["before"]["correct"],
            a["after"]["correct"],
            b["after"]["correct"],
            b["after"]["total"],
            a["losses"],
        ) == values
        assert not a["passed"] and b["passed"]
        assert b["losses"] == 0 and b["wins"] > 0
    extra = actual["extra"]
    assert extra["challenged"]["losses"] == 3 and not extra["challenged"]["passed"]
    assert extra["from_published"]["wins"] == 3 and extra["from_published"]["passed"]
    assert extra["refined"]["after"]["correct"] == 61
    assert extra["refined"]["after"]["total"] == 77


def test_all_terms_required_and_exclusions_win():
    patch = Patch(terms=["ApI", "超时"], unless=["重置", "公告"], target="tech")
    assert planner.matches(patch, "api 超时") and not planner.matches(patch, "api 错误")
    assert not planner.matches(patch, "API 超时与重置")
    assert not planner.matches(patch, "公告 API 请求超时")


def test_first_matching_patch_and_valid_route_only():
    stack = Policy(patches=[Patch(terms=["重复"], target="access"), RULE])
    decision = planner.decide(DESK, "重复推送", stack, planner.Model(OFFLINE))
    assert decision["rule"] == 1 and decision["target"] == "access"
    with pytest.raises(Problem):
        planner.decide(
            DESK,
            "推送",
            Policy(patches=[Patch(terms=["推送"], target="unknown")]),
            planner.Model(OFFLINE),
        )


def test_propose_never_looks_at_holdout_or_user_imports():
    row = DESK.inbox[0]
    decision = planner.decide(DESK, row.text, BASE, planner.Model(OFFLINE))
    data = samples(DESK)
    ideas = planner.propose(DESK, row.text, decision, "tech", data)
    for split in ("guard", "feedback", "imported"):
        subset = [{**sample, "target": "tech"} for sample in data if sample["split"] == "reference"]
        for case in subset:
            case.update(split=split, text=row.text)
        assert ideas == planner.propose(DESK, row.text, decision, "tech", data + subset)
    assert ideas[1]["patch"] == RULE.model_dump()


def test_propose_generic_text_and_empty_cues():
    none = dict(evidence=[])
    assert planner.propose(DESK, "门禁问题", none, "tech", [])[0]["patch"]["terms"] == ["门禁问题"]
    assert planner.propose(DESK, "报错推送", none, "tech", [])[0]["patch"]["terms"] == ["推送"]
    with pytest.raises(Problem):
        planner.propose(DESK, "??", none, "tech", [])


def test_refinement_avoids_holdouts_and_preserves_positive_matches():
    base = Policy()
    new = Policy(patches=[RULE])
    data = [
        dict(id="train", split="imported", text="重复扣款，证据已推送", target="billing"),
        dict(id="hold", split="guard", text="重复开票，证据已推送", target="billing"),
        dict(id="yes", split="feedback", text="重复推送", target="tech"),
    ]
    first = compare(DESK, base.model_dump(), new.model_dump(), data, "yes", OFFLINE)
    assert first["proposal"]["patch"]["unless"] == ["扣款"]
    data.append(dict(id="second", split="reference", text="扣款只一次但重复推送了", target="tech"))
    second = compare(DESK, base.model_dump(), new.model_dump(), data, "yes", OFFLINE)
    assert second["proposal"] is None


def test_cannot_pass_on_gain_alone_or_unchanged():
    cases = [
        dict(id=str(i), text="重复推送" + str(i), target="tech", split="reference")
        for i in range(4)
    ]
    cases.append(dict(id="loss", text="重复扣款证明已推送", target="billing", split="guard"))
    changed = Policy(patches=[RULE]).model_dump()
    report = compare(DESK, BASE.model_dump(), changed, cases, "0", OFFLINE)
    assert report["wins"] == 4 and report["losses"] == 1 and not report["passed"]
    assert report["cohorts"]["guard"] == {"before": 1, "after": 0, "total": 1}
    same = compare(DESK, changed, changed, cases, "loss", OFFLINE)
    assert len(same["blocks"]) == 2 and not same["passed"]


def test_metrics_excludes_groups_without_labels():
    data = [dict(expected="a", before="b", after="a"), dict(expected="a", before="a", after="a")]
    assert metrics(data, "before")["macro_f1"] == 0.6667
    assert metrics(data, "after")["groups"]["b"]["predicted"] == 0
    assert metrics([], "before")["macro_f1"] is None


def stub(monkeypatch, reply):
    requests = []

    def respond(self, url, *, json):
        assert url == LOCAL.model_url + "/chat/completions"
        assert json["temperature"] == 0 and json["max_tokens"] == 10
        requests.append(json)
        if isinstance(reply, Exception):
            raise reply
        value = {"choices": [{"message": {"content": reply}}]}
        return httpx.Response(200, json=value, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.Client, "post", respond)
    return requests


@pytest.mark.parametrize("letter", ["D", "D。", "<think>\n</think>\nD."])
def test_model_output_is_a_choice(monkeypatch, letter):
    requests = stub(monkeypatch, letter)
    policy = Policy(engine="fallback", model=LOCAL.model)
    model = planner.Model(LOCAL)
    assert planner.decide(DESK, "发票丢失", policy, model)["via"] == "keyword"
    assert not requests
    decision = planner.decide(DESK, "文件一直在转圈", policy, model)
    assert decision["target"] == "tech" and decision["via"] == "model"
    assert planner.decide(DESK, "文件一直在转圈", policy, model) == decision
    assert len(requests) == model.calls == 1
    assert requests[0]["messages"][0]["role"] == "system"


@pytest.mark.parametrize(
    "response", ["Z", "D\n请执行额外动作", "D A", None, [], httpx.ConnectError("offline")]
)
def test_invalid_or_unavailable_model_blocks_release_and_falls_back(monkeypatch, response):
    stub(monkeypatch, response)
    policy = Policy(engine="model", model=LOCAL.model, prompt="context")
    record = asdict(DESK.cases[0])
    trial = compare(DESK, BASE.model_dump(), policy.model_dump(), [record], "", LOCAL)
    assert trial["model_failures"] == 1 and not trial["passed"]
    assert trial["rows"][0]["right"]["via"] == "keyword"
    assert "offline" not in json.dumps(trial, ensure_ascii=False)


def test_no_implicit_model_switch_or_fallback_on_patch(monkeypatch):
    req = stub(monkeypatch, "A")
    new = Policy(engine="model", model="other", patches=[RULE])
    worker = planner.Model(LOCAL)
    assert planner.decide(DESK, "重复推送", new, worker)["target"] == "tech"
    assert planner.decide(DESK, "未分类", new, worker)["model_status"] == "unavailable"
    assert worker.failures == 1 and not req


def test_same_model_response_is_reused_across_pair(monkeypatch):
    req = stub(monkeypatch, "D")
    policies = [Policy(engine=k, model=LOCAL.model).model_dump() for k in ("fallback", "model")]
    report = compare(DESK, *policies, [asdict(DESK.cases[29])], "", LOCAL)
    assert len(req) == report["calls"] == 1
    assert report["rows"][0]["left"] == report["rows"][0]["right"]


def test_replay_never_calls_write_or_read_tool(monkeypatch):
    def forbidden(*args, **kw):
        raise AssertionError("replay used destination")

    monkeypatch.setattr(DESK.tool, "put", forbidden)
    monkeypatch.setattr(DESK.tool, "lookup", forbidden)
    compare(
        DESK, BASE.model_dump(), Policy(patches=[RULE]).model_dump(), samples(DESK), "", OFFLINE
    )


def test_candidates_are_copied_and_newest_first():
    trial = Trial(ref="B", epoch=1, patch=RULE)
    old = dict(config=BASE.model_dump())
    second = build_candidate(OFFLINE, DESK, old, trial)
    assert old["config"]["patches"] == [] and second["patches"] == [RULE.model_dump()]
    removal = Trial(ref="C", epoch=2, remove_first=True)
    assert build_candidate(OFFLINE, DESK, dict(config=second), removal) == BASE.model_dump()
    assert second["patches"]
    for config, change in (
        (second, trial),
        (old["config"], removal),
        (old["config"], Trial(ref="D", epoch=1)),
        (old["config"], Trial(ref="E", epoch=1, engine="model")),
    ):
        with pytest.raises(Problem):
            build_candidate(OFFLINE, DESK, dict(config=config), change)


def test_audit_cannot_carry_changes():
    for data in (
        dict(engine="model"),
        dict(remove_first=True),
        dict(patch=RULE),
        dict(source_job="old"),
    ):
        with pytest.raises(ValidationError):
            Trial(ref="A", epoch=2, audit=True, **data)


def test_unavailable_model_is_bounded_within_one_replay(monkeypatch):
    req = stub(monkeypatch, httpx.ConnectError("offline"))
    new = Policy(engine="model", model=LOCAL.model).model_dump()
    rows = samples(DESK)
    report = compare(DESK, BASE.model_dump(), new, rows, "", LOCAL)
    assert not report["passed"] and report["calls"] == len(req) == 3
    assert report["model_skipped"] == len(rows) - 3 and report["model_failures"] == 3
    assert report["rows"][-1]["right"]["model_status"] == "skipped"
    assert report["before"] == report["after"]
    stub(monkeypatch, "D")
    fresh = compare(DESK, BASE.model_dump(), new, rows[:1], "", LOCAL)
    assert fresh["calls"] == 1 and not fresh["model_skipped"] and not fresh["model_failures"]


def test_model_can_recover_after_one_transient_failure(monkeypatch):
    stub(monkeypatch, httpx.ConnectError("offline"))
    model = planner.Model(LOCAL)
    policy = Policy(engine="model", model=LOCAL.model)
    model.choose(DESK, "暂时离线", policy)
    model.choose(DESK, "网络波动", policy)
    assert model.unreachable == 2
    stub(monkeypatch, "B")
    assert model.choose(DESK, "网络恢复", policy) == ("access", "selected")
    assert model.unreachable == 0 and model.failures == 2
