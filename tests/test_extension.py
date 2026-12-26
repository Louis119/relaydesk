import json

import pytest

import extensions
import manage
from scripts import check, extension, preflight


def test_real_plugin_has_its_own_target_and_a_local_receipt(desk):
    assert extension.verify() == {
        "pack": "training",
        "source": "school",
        "tool": "teaching",
        "delivered": 1,
        "statuses": [False, True],
        "sample_count": 7,
    }


def test_scaffold_is_executable_in_a_new_scope_without_approval(desk, tmp_path, monkeypatch):
    target = manage.synthesize("partner", folder=tmp_path)
    monkeypatch.setattr(extensions, "__path__", [str(tmp_path), *extensions.__path__])
    assert target.is_file()
    info = preflight.inspect_module("partner")
    assert info["tool"] == "partner_tool" and info["pack"] == "partner"
    assert info["approved"] == info["writes"] == 0 and info["planned"] == 1
    assert info["correct"] == info["cases"] == 6


def test_duplicate_and_unknown_plugin(desk):
    with pytest.raises(ValueError):
        preflight.inspect_module("file.bad")
    with pytest.raises(ModuleNotFoundError):
        preflight.inspect_module("missing_plugin_xyz")


def test_delta_finds_same_total_different_misses_and_marks_changes():
    def result(misses, signature="stable"):
        return {
            "model": "probe",
            "experiments": {
                "a": {
                    "test": {
                        "case_digest": signature,
                        "remaining_errors": misses,
                        "passed": True,
                        "after": {"correct": 5, "total": 6},
                    }
                }
            },
        }

    prev = result(["OLD"])
    current = result(["NEW"])
    delta = list(check.compare_reports(current, prev))
    assert delta[0]["lost"] == ["NEW"] and delta[0]["fixed"] == ["OLD"] and not delta[0]["passed"]
    new = list(check.compare_reports(result(["NEW"], "new"), prev))
    assert not new[0]["comparable"]
    assert "OLD" in json.dumps(prev)


def test_missing_experiment_never_looks_like_a_clean_build():
    empty = {"experiments": {}}
    partial = {"experiments": {"service": {"core": {"case_digest": "x"}}}}
    for left, right in [(empty, partial), (partial, empty)]:
        rows = list(check.compare_reports(left, right))
        assert len(rows) == 1
        assert rows[0]["name"] == "service/core"
        assert not rows[0]["passed"] and not rows[0]["comparable"]
