"""Full local regression run. No live jobs, approvals or sample sets are modified."""

from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path
from xml.etree import ElementTree

from relay.settings import ROOT, Settings
from scripts import benchmark, extension, preflight, transcript


def run(*args):
    subprocess.run([sys.executable, "-m", *map(str, args)], cwd=ROOT, check=True)


def tests(out):
    with tempfile.TemporaryDirectory() as td:
        temp = Path(td)
        os.environ["COVERAGE_FILE"] = str(temp / ".coverage")
        os.environ["RUFF_CACHE_DIR"] = str(temp / "ruff")
        paths = [
            "relay",
            "scripts",
            "tests",
            "extensions",
            "practice/start.py",
            "practice/one_ticket.py",
            "manage.py",
        ]
        run("ruff", "check", *paths)
        run("ruff", "format", "--check", *paths)
        run(
            "pytest",
            "--tb=short",
            "--cov=relay",
            "--cov-report=term",
            "--cov-report=json:" + str(temp / "coverage.json"),
            "--junitxml=" + str(temp / "suite.xml"),
        )
        cases = list(ElementTree.parse(temp / "suite.xml").iter("testcase"))
        if not cases or any(c.find("skipped") is not None for c in cases):
            raise RuntimeError("必须执行完整集成测试，请确认已连通 PostgreSQL 和 Redis。")
        cov = json.loads((temp / "coverage.json").read_text(encoding="utf-8"))
        data = dict(
            passed=len(cases),
            skipped=0,
            failed=0,
            coverage_scope="relay",
            statements=cov["totals"]["num_statements"],
            covered=cov["totals"]["covered_lines"],
            coverage_pct=round(cov["totals"]["percent_covered"], 2),
            python=platform.python_version(),
            system=platform.system(),
            packages={k: version(k) for k in ("pytest", "psycopg", "redis", "fastapi", "ruff")},
            suites={
                name: sum(c.attrib["classname"] == name for c in cases)
                for name in sorted({item.attrib["classname"] for item in cases})
            },
        )
    benchmark.write(out / "tests.json", data)
    print("测试通过", data["passed"], "核心包行覆盖率", data["coverage_pct"], flush=True)


def flatten(data):
    if "experiments" in data:
        for pack, modes in data["experiments"].items():
            for name, r in modes.items():
                yield f"{pack}/{name}", r
    else:
        for pack, entry in data["lessons"].items():
            for idx, r in enumerate(entry["trials"]):
                yield f"{pack}/{'AB'[idx]}", r
        for name in ("challenged", "refined", "from_published"):
            yield f"boundary/{name}", data["extra"][name]


def compare_reports(current, reference):
    """Compare exact case ids, not just aggregate accuracy."""
    old = dict(flatten(reference))
    latest = dict(flatten(current))
    for key in dict.fromkeys([*old, *latest]):
        run_data = latest.get(key)
        frozen = old.get(key)
        if (
            not run_data
            or not frozen
            or current.get("model") != reference.get("model")
            or run_data["case_digest"] != frozen["case_digest"]
        ):
            yield dict(
                name=key,
                comparable=False,
                passed=False,
                reason="实验、模型或样本有变动，需要独立核对。",
            )
            continue
        previous = set(frozen["remaining_errors"])
        errors = set(run_data["remaining_errors"])
        yield dict(
            name=key,
            comparable=True,
            previous=frozen["after"]["correct"],
            current=run_data["after"]["correct"],
            total=run_data["after"]["total"],
            lost=sorted(errors - previous),
            fixed=sorted(previous - errors),
            passed=not (errors - previous) and run_data["passed"] == frozen["passed"],
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "reports/local")
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--plugin", default="")
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("请使用未关闭断言的 Python 解释器。")
    cfg = Settings.env()
    if args.full and not cfg.model_url:
        parser.error("请先设置可达的本机模型服务，再启用 --full。")
    out = args.out.resolve()
    if out == ROOT / "reports":
        parser.error("请选择新的输出目录，防止覆盖基线。")
    out.mkdir(parents=True, exist_ok=True)
    tests(out)
    benchmark.write(out / "transcript.json", transcript.record())
    if args.plugin:
        inspection = preflight.inspect_module(args.plugin)
        benchmark.write(out / "plugin.json", inspection)
        print("插件规划检查", inspection, flush=True)
    validation = extension.verify()
    benchmark.write(out / "extension.json", validation)
    print("扩展模块验证", validation, flush=True)
    run("scripts.recovery", "--out", out / "recovery.json")
    outputs = {"strategy": benchmark.exercise()}
    if args.full:
        outputs["model"] = benchmark.model_suite(cfg)
    rows = []
    for name, report in outputs.items():
        filename = name + ".json"
        benchmark.write(out / filename, report)
        stored = json.loads((ROOT / "reports" / filename).read_text(encoding="utf-8"))
        rows += list(compare_reports(report, stored))
    failures = [r for r in rows if not r["passed"]]
    compared = sum(r["comparable"] for r in rows)
    benchmark.write(
        out / "delta.json", dict(compared=compared, flagged=len(failures), results=rows)
    )
    print("逐案例对照", compared, "项，需复核", len(failures), "项。", flush=True)
    for item in rows:
        if not item["comparable"] or not item["passed"]:
            print(item)
    if failures:
        raise SystemExit("实验不完整、存在新增错误或发布判定发生变化。请查看 delta.json。")


if __name__ == "__main__":
    main()
