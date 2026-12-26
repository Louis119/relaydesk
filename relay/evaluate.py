"""Run decisions only. No destination or approval API is used in this module."""

from __future__ import annotations

from collections import Counter
from time import perf_counter

from .contracts import Policy
from .planner import Model, decide, narrow
from .settings import digest


def metrics(rows, side):
    keys = sorted({k for r in rows for k in (r["expected"], r["before"], r["after"])})
    f1 = []
    by_group = {}
    for target in keys:
        actual = sum(r["expected"] == target for r in rows)
        predicted = sum(r[side] == target for r in rows)
        true = sum(r["expected"] == target == r[side] for r in rows)
        score = 2 * true / (actual + predicted) if actual + predicted else 0
        if actual:
            f1.append(score)
        by_group[target] = dict(
            expected=actual, predicted=predicted, correct=true, f1=round(score, 4)
        )
    return dict(
        correct=sum(r[side] == r["expected"] for r in rows),
        total=len(rows),
        macro_f1=round(sum(f1) / len(f1), 4) if f1 else None,
        groups=by_group,
    )


def compare(pack, baseline, candidate, cases, focus, cfg, checkpoint=None):
    before = Policy.model_validate(baseline)
    after = Policy.model_validate(candidate)
    model = Model(cfg)
    rows = []
    start = perf_counter()
    for i, c in enumerate(cases, 1):
        if checkpoint and (i - 1) % 5 == 0:
            checkpoint(i - 1, len(cases))
        left = decide(pack, c["text"], before, model)
        right = decide(pack, c["text"], after, model)
        was = left["target"] == c["target"]
        correct = right["target"] == c["target"]
        change = (
            "loss"
            if was and not correct
            else "win"
            if correct and not was
            else "unchanged"
            if left["target"] == right["target"]
            else "other"
        )
        rows.append(
            dict(
                id=c["id"],
                text=c["text"],
                split=c["split"],
                expected=c["target"],
                before=left["target"],
                after=right["target"],
                change=change,
                was=was,
                correct=correct,
                left=left,
                right=right,
                focus=c["id"] == focus,
            )
        )
    counts = Counter(r["change"] for r in rows)
    blocks = []
    if counts["loss"]:
        blocks.append(f"{counts['loss']} 条原本正确的案例在新策略下出错。")
    if focus and not any(r["focus"] and r["correct"] for r in rows):
        blocks.append("这次人工纠正的请求仍未分对。")
    if not counts["win"]:
        blocks.append("没有新增正确案例，请补充有区分度的材料。")
    if model.failures:
        blocks.append("本机模型不可用或返回异常，这轮结果不能用于发布。")
    if model.skipped:
        blocks.append(f"连续三次无法取得模型结果，本轮另有 {model.skipped} 次判断直接回退规则。")
    return dict(
        before=metrics(rows, "before"),
        after=metrics(rows, "after"),
        cohorts={
            name: {
                "before": metrics(sub, "before")["correct"],
                "after": metrics(sub, "after")["correct"],
                "total": len(sub),
            }
            for name in ("reference", "guard", "imported", "feedback")
            if (sub := [r for r in rows if r["split"] == name])
        },
        wins=counts["win"],
        losses=counts["loss"],
        calls=model.calls,
        model_failures=model.failures,
        model_skipped=model.skipped,
        model_ms=model.duration,
        elapsed_ms=round((perf_counter() - start) * 1000, 2),
        passed=not blocks,
        blocks=blocks,
        case_digest=digest(cases),
        rows=rows,
        baseline=baseline,
        candidate=candidate,
        proposal=narrow(pack, before, after, rows),
        focus=focus,
        signature=pack.signature,
    )
