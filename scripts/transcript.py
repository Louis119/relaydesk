"""Capture only a fixed synthetic request from an isolated schema for the code walkthrough."""

from __future__ import annotations

from dataclasses import replace

from relay import jobs, queries, releases
from relay.contracts import Batch, CaseUpload, Promote, Review, Trial
from relay.queueing import Consumer, dispatch
from relay.settings import ROOT, Actor, Settings
from scripts.benchmark import write
from scripts.fixture import fixture


def record():
    cfg = replace(Settings.env(), bundle="", model="", model_url="")
    with fixture(cfg) as (store, registry):
        pack = registry.get("service")
        actor = Actor("tutorial", "演练复核人", "owner")
        request = pack.inbox[0]
        worker = Consumer(store, registry, "lesson-worker")
        key = jobs.intake(store, actor, pack, Batch(records=[request.model_dump()]))["rows"][0][
            "id"
        ]
        snapshots = []

        def collect(stage):
            view = queries.detail(store, actor, key)
            with store.tx() as db:
                outbox = db.execute(
                    "SELECT generation,sends FROM outbox WHERE job=%s", (key,)
                ).fetchone()
                count = db.execute("SELECT count(*) n FROM deliveries").fetchone()["n"]
            snapshots.append(
                dict(
                    stage=stage,
                    phase=view["phase"],
                    state=view["state"],
                    rev=view["rev"],
                    generation=view["generation"],
                    outbox=outbox,
                    queued=store.redis.xlen(store.cfg.stream),
                    receipts=count,
                )
            )
            return view

        collect("submitted")
        assert dispatch(store) == 1
        packet = store.redis.xrange(store.cfg.stream)[0][1]
        collect("sent")
        assert worker.once()
        before = collect("review")
        assert before["plan"]["decision"]["target"] == "billing"
        jobs.review(
            store,
            registry,
            actor,
            key,
            Review(
                rev=before["rev"],
                action="approve",
                target=pack.example_target,
                learn=True,
                note=pack.example_note,
            ),
        )
        collect("approved")
        assert dispatch(store) == 1 and worker.once()
        after = collect("verified")
        flow = releases.ideas(store, registry, actor, key)
        experiments = []

        evaluator = Consumer(store, registry, "lesson-evaluator", kind="replay")

        def trial(name, epoch=1, **data):
            row = releases.experiment(store, actor, pack, Trial(ref=name, epoch=epoch, **data))
            assert dispatch(store) == 1 and evaluator.once()
            exp = queries.detail(store, actor, row["id"])
            assert exp["state"] == "done"
            report = exp["result"]
            experiments.append(
                dict(
                    ref=name,
                    policy=exp["policy"],
                    wins=report["wins"],
                    losses=report["losses"],
                    passed=report["passed"],
                    total=report["after"]["total"],
                    correct=report["after"]["correct"],
                    before=report["before"]["correct"],
                )
            )
            return exp

        a, b = [
            trial(name, source_job=key, patch=item["patch"])
            for name, item in zip(("A", "B"), flow["items"], strict=True)
        ]
        assert not a["result"]["passed"] and b["result"]["passed"]
        releases.promote(
            store, registry, actor, b["id"], Promote(epoch=1, note="演练仅在临时空间生效")
        )
        raw = (ROOT / "examples/service/boundary.csv").read_text(encoding="utf-8")
        preview = releases.import_cases(store, actor, pack, CaseUpload(csv_text=raw))
        releases.import_cases(
            store,
            actor,
            pack,
            CaseUpload(csv_text=raw, preview_id=preview["preview_id"], note="边界样例"),
        )
        audit = trial("AUDIT", 2, audit=True)
        fix = trial("FIX", 2, patch=audit["result"]["proposal"]["patch"], remove_first=True)
        assert fix["result"]["passed"] and fix["result"]["losses"] == 0
        releases.promote(
            store, registry, actor, fix["id"], Promote(epoch=2, note="恢复三条原本正确的历史案例")
        )
        collect("released")
        assert snapshots[-1]["receipts"] == 1
        assert [s["receipts"] for s in snapshots] == [0, 0, 0, 0, 1, 1]
        return dict(
            synthetic=True,
            source=request.model_dump(),
            job=key,
            packet=packet,
            states=snapshots,
            plan=before["plan"],
            approved=after["approval"]["content"],
            receipt=after["result"]["receipt"],
            events=[e["kind"] for e in after["events"]],
            trials=experiments,
            active=queries.summary(store, actor, pack)["active"],
        )


if __name__ == "__main__":
    write(ROOT / "reports/local/transcript.json", record())
