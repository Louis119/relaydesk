"""Measure routing alternatives. The destination is never invoked by this script."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from extensions import training
from relay.casebooks import parse
from relay.contracts import Policy
from relay.evaluate import compare
from relay.planner import Model, decide, propose
from relay.plugins import engineering, service
from relay.settings import ROOT, Settings, digest

OFFLINE = Settings("unused", "unused", demo=False)


def samples(pack):
    return [asdict(c) for c in pack.cases]


def boundary(pack):
    return parse(pack, (ROOT / "examples/service/boundary.csv").read_text(encoding="utf-8"))


def run(pack, cases, new, focus="", cfg=OFFLINE, old=None, *, detail=False):
    trial = compare(pack, (old or Policy()).model_dump(), new.model_dump(), cases, focus, cfg)
    report = {k: v for k, v in trial.items() if k not in ("rows", "elapsed_ms", "model_ms")}
    if detail:
        report["timing_ms"] = {"total": trial["elapsed_ms"], "model": trial["model_ms"]}
    report["remaining_errors"] = [x["id"] for x in trial["rows"] if not x["correct"]]
    report["changes"] = [
        {k: row[k] for k in ("id", "split", "text", "expected", "before", "after", "change")}
        for row in trial["rows"]
        if row["change"] != "unchanged"
    ]
    return report


def lesson(pack):
    request = pack.inbox[0]
    baseline = Policy()
    initial = decide(pack, request.text, baseline, Model(OFFLINE))
    answer = {
        "id": request.ref,
        "text": request.text,
        "target": pack.example_target,
        "split": "feedback",
    }
    data = [*samples(pack), answer]
    suggestions = propose(pack, request.text, initial, pack.example_target, data)
    trials = [run(pack, data, Policy(patches=[idea["patch"]]), request.ref) for idea in suggestions]
    return dict(
        title=pack.title,
        routes={r.key: r.label for r in pack.procedures},
        request=answer,
        initial=initial,
        suggestions=suggestions,
        trials=trials,
    )


def exercise():
    desk = service.build(None)
    packs = [desk, engineering.build(None), training.definition(training.TeachingQueue)]
    results = {p.key: lesson(p) for p in packs}
    demo = results["service"]
    focus = demo["request"]["id"]
    more = boundary(desk)
    data = [*samples(desk), *more, demo["request"]]
    assert len({c["text"].strip().casefold() for c in data}) == len(data)
    base = Policy.model_validate(demo["trials"][1]["candidate"])
    challenged = run(desk, data, base, focus)
    refined = Policy(patches=[challenged["proposal"]["patch"]])
    reviewed = run(desk, data, refined, focus)
    repaired = run(desk, data, refined, focus, old=base)
    return dict(
        synthetic=True,
        lessons=results,
        extra=dict(
            added=len(more),
            digest=digest(more),
            challenged=challenged,
            refined=reviewed,
            from_published=repaired,
        ),
    )


def model_suite(cfg):
    if not cfg.model or not cfg.model_url:
        raise SystemExit("请单独配置本机模型后再运行 --full。")
    result = {}
    for plugin in [service.build(None), engineering.build(None)]:
        data = samples(plugin)
        trials = {}
        settings = [("fallback", "standard"), ("fallback", "context"), ("model", "context")]
        for engine, prompt in settings:
            new = Policy(engine=engine, prompt=prompt, model=cfg.model)
            trials[engine + "_" + prompt] = run(plugin, data, new, cfg=cfg, detail=True)
        if plugin.key == "service":
            new = Policy(engine="fallback", prompt="context", model=cfg.model)
            trials["with_boundary"] = run(
                plugin, data + boundary(plugin), new, cfg=cfg, detail=True
            )
        for key, res in trials.items():
            print(
                plugin.key,
                key,
                res["before"]["correct"],
                "→",
                res["after"]["correct"],
                "退化",
                res["losses"],
                "调用",
                res["calls"],
                "异常",
                res["model_failures"],
                flush=True,
            )
            if res["model_failures"] or not res["calls"]:
                raise RuntimeError("本机模型未完成本轮预测。")
        result[plugin.key] = trials
    return dict(synthetic=True, model=cfg.model, experiments=result)


def write(file: Path, data):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--out", default=ROOT / "reports/local", type=Path)
    args = parser.parse_args()
    result = exercise()
    write(args.out / "strategy.json", result)
    for slug, p in result["lessons"].items():
        for i, res in enumerate(p["trials"]):
            print(
                slug,
                "AB"[i],
                res["before"]["correct"],
                "→",
                res["after"]["correct"],
                "/",
                res["after"]["total"],
                "退化",
                res["losses"],
                "通过",
                res["passed"],
            )
    for tag in ("challenged", "refined", "from_published"):
        res = result["extra"][tag]
        print(
            tag,
            res["before"]["correct"],
            "→",
            res["after"]["correct"],
            "/",
            res["after"]["total"],
            "退化",
            res["losses"],
            "通过",
            res["passed"],
        )
    if args.full:
        write(args.out / "model.json", model_suite(Settings.env()))


if __name__ == "__main__":
    main()
