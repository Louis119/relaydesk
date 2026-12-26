"""Exercise the third workflow without a browser or a change to the core."""

from dataclasses import replace

from relay import jobs, queries, releases
from relay.contracts import Batch, Review, Trial
from relay.queueing import Consumer, dispatch
from relay.settings import Actor, Settings
from scripts.fixture import fixture


def verify():
    with fixture(replace(Settings.env(), bundle="training")) as (s, registry):
        plugin = registry.get("training")
        actor = Actor("school", "测试教务", "owner")
        one = Batch.model_validate(plugin.example_source)
        job = jobs.intake(s, actor, plugin, one)["rows"][0]["id"]
        c = Consumer(s, registry, "extension")
        assert dispatch(s) == 1 and c.once()
        view = queries.detail(s, actor, job)
        assert view["plan"]["decision"]["target"] == "schedule"
        jobs.review(
            s,
            registry,
            actor,
            job,
            Review(
                rev=view["rev"],
                action="approve",
                note=plugin.example_note,
                learn=True,
                target="credits",
            ),
        )
        assert dispatch(s) == 1 and c.once()
        view = queries.detail(s, actor, job)
        assert view["result"]["receipt"].startswith("EDU-")
        current = releases.ideas(s, registry, actor, job)
        runs = []
        evaluator = Consumer(s, registry, "extension-evaluator", kind="replay")
        for num, suggestion in enumerate(current["items"]):
            exp = releases.experiment(
                s,
                actor,
                plugin,
                Trial(ref=f"CHECK-{num}", source_job=job, epoch=1, patch=suggestion["patch"]),
            )
            assert dispatch(s) == 1 and evaluator.once()
            runs.append(queries.detail(s, actor, exp["id"])["result"]["passed"])
        assert runs == [False, True]
        with s.tx() as db:
            assert db.execute("SELECT count(*) n FROM teaching_tasks").fetchone()["n"] == 1
        receipts = queries.receipts(s, actor, plugin, 10, 0)
        assert (
            receipts["total"] == 1 and receipts["rows"][0]["receipt"] == view["result"]["receipt"]
        )
        return dict(
            pack=plugin.key,
            source=one.source,
            tool=plugin.tool.key,
            delivered=1,
            statuses=runs,
            sample_count=len(plugin.cases) + 1,
        )


if __name__ == "__main__":
    print(verify())
