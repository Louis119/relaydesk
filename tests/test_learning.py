"""Ensure the educational version and the live decision functions stay aligned."""

import json
import subprocess
import sys

import pytest

from practice import one_ticket as lesson
from practice import start
from relay.contracts import Policy
from relay.planner import Model, decide
from relay.plugins import service
from scripts import showcase
from scripts.benchmark import OFFLINE, boundary, samples


def test_practice_is_portable_and_never_overwrites_work(tmp_path):
    mine = tmp_path / "my_agent.py"
    start.create(mine)
    initial = mine.read_text(encoding="utf-8")
    assert initial.count("    pass\n") == 3 and "return team" not in initial
    mine.write_text("print('保留修改')", encoding="utf-8")
    with pytest.raises(FileExistsError):
        start.create(mine)
    assert mine.read_text(encoding="utf-8") == "print('保留修改')"
    lesson.check()


def test_standalone_launcher_returns_guidance_without_importing_the_project(tmp_path):
    for name, text in showcase.content()["practice"].items():
        sample = tmp_path / (name + ".py")
        sample.write_text(text, encoding="utf-8")
        out = subprocess.run(
            [sys.executable, "-I", "-S", sample.name],
            cwd=tmp_path,
            capture_output=True,
            encoding="utf-8",
        )
        if name == "solution":
            assert out.returncode == 0 and "58 → 61 / 77" in out.stdout
        else:
            assert out.returncode == 1 and "第 1 步" in out.stderr


@pytest.mark.parametrize("policy", [lesson.V1, lesson.A, lesson.B, lesson.C])
def test_lesson_and_real_planner_agree_on_every_example(policy):
    pack = service.build(None)
    assert lesson.PROCEDURES == [[r.key, list(r.cues), r.doc] for r in pack.procedures]
    material = samples(pack) + boundary(pack)
    assert lesson.CASES + lesson.EXTRA == [[r["id"], r["text"], r["target"]] for r in material]
    assert lesson.FEEDBACK == [pack.inbox[0].ref, pack.inbox[0].text, pack.example_target]
    terms, unless = policy
    live = Policy(patches=[{"terms": terms, "unless": unless, "target": "tech"}] if terms else [])
    for _, body, _ in lesson.CASES + lesson.EXTRA + [lesson.FEEDBACK]:
        assert lesson.route(body, policy) == decide(pack, body, live, Model(OFFLINE))["target"]


def test_trace_matches_lines_and_return_values():
    content = showcase.content()
    groups = content["frames"]
    assert [len(g) for g in groups] == [3, 3, 2]
    for name, group in zip(["route", "handover", "replay"], groups, strict=True):
        source = content["snips"]["practice_" + name]
        for run in group:
            assert "return" in run[-1]["values"]
            for frame in run:
                assert source["lines"][frame["focus"]].strip()
    assert groups[0][0][-1]["values"]["word"] == "重复"
    assert groups[1][1][0]["values"]["book"] == {}
    assert groups[1][1][-1]["values"]["book"] == groups[1][2][0]["values"]["book"]
    assert groups[2][0][-1]["values"]["return"] == [1, 1, ["a"], ["b"]]
    assert groups[2][1][-1]["values"]["return"] == [1, 2, ["a"], []]


def test_offline_walkthrough_embeds_valid_sources_results_and_no_network_dependencies():
    payload, page = showcase.build()
    data = json.loads(payload.removeprefix("const relayLesson = "))
    assert len(data["snips"]) >= 34
    assert set(data["choices"]) == {"", "0", "1", "2", "01", "02", "12", "012"}
    assert payload in page and "<script src=" not in page and 'rel="stylesheet"' not in page
    assert all(name in page for name in data["snips"])
    for snippet in data["snips"].values():
        path = showcase.ROOT / snippet["file"]
        start_line = snippet["start"] - 1
        lines = path.read_text(encoding="utf-8").splitlines()
        assert lines[start_line : start_line + len(snippet["lines"])] == snippet["lines"]
