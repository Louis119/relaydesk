"""Check a trusted plugin against real queueing, stopping before any business write."""

from __future__ import annotations

from dataclasses import asdict, replace

from relay import jobs, queries
from relay.contracts import Batch, Policy, Request
from relay.evaluate import compare
from relay.queueing import Consumer, dispatch
from relay.settings import Actor, Settings
from scripts.fixture import fixture


def inspect_module(name):
    settings = replace(Settings.env(), bundle=name, model_url="", model="")
    with fixture(settings, lease=15) as (store, registry):
        actor = Actor("preflight", "插件验收", "owner")
        added = [p for k, p in registry.packs.items() if k not in ("service", "engineering")]
        if len(added) != 1:
            raise ValueError("扩展模块应注册一个独立业务包。")
        pack = added[0]
        if pack.example_source:
            sample = Batch.model_validate({**pack.example_source, "preview": True})
            mapped = jobs.intake(store, actor, pack, sample)["rows"]
        else:
            mapped = [r.model_dump() for r in pack.inbox[:5]]
        if not mapped:
            mapped = [Request(ref="PROBE", text=pack.cases[0].text).model_dump()]
        created = jobs.intake(store, actor, pack, Batch(records=mapped[:5]))["rows"]
        assert dispatch(store) == len(created)
        consumer = Consumer(store, registry, "plugin-check")
        for _ in created:
            assert consumer.once()
        for row in created:
            view = queries.detail(store, actor, row["id"])
            assert view["state"] == "review" and not view["approval"]
            procedure = view["plan"]["procedure"]
            assert procedure["tool"] == pack.tool.key and procedure["steps"]
        assert not queries.receipts(store, actor, pack, 1, 0)["total"]
        policy = Policy().model_dump()
        cases = [asdict(c) for c in pack.cases]
        results = compare(pack, policy, policy, cases, "", store.cfg)
        assert not results["wins"] and not results["losses"]
        return dict(
            module=name,
            pack=pack.key,
            tool=pack.tool.key,
            procedures=len(pack.procedures),
            cases=len(cases),
            correct=results["before"]["correct"],
            planned=len(created),
            approved=0,
            writes=0,
            signature=pack.signature,
        )
