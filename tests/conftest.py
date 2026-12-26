"""Each integration test gets a new PostgreSQL schema and Redis stream."""

import os
from dataclasses import replace

import pytest

from relay import jobs, queries, releases
from relay.contracts import Batch, Review, Trial
from relay.queueing import Consumer, dispatch
from relay.settings import Actor, Settings
from scripts.fixture import fixture


class Desk:
    def __init__(self, store, registry):
        self.s = store
        self.r = registry
        self.p = registry.get("service")
        self.a = Actor("mine", "复核员", "owner")
        self.worker = Consumer(store, registry, "integration-worker")
        self.evaluator = Consumer(store, registry, "integration-eval", kind="replay")

    def send(self, ref="SRC-001", text="", **kw):
        record = {"ref": ref, "text": text or self.p.inbox[0].text}
        return jobs.intake(self.s, self.a, self.p, Batch(records=[record], **kw))["rows"][0]["id"]

    def walk(self, number=1):
        assert dispatch(self.s) == number
        for _ in range(number):
            assert self.worker.once(block=0) or self.evaluator.once(block=0)

    def detail(self, job):
        return queries.detail(self.s, self.a, job)

    def review(self, job, **kw):
        return jobs.review(
            self.s, self.r, self.a, job, Review(rev=self.detail(job)["rev"], action="approve", **kw)
        )

    def correct(self):
        job = self.send()
        self.walk()
        self.review(job, target="tech", learn=True, note="修正推送故障")
        self.walk()
        return job

    def replay(self, *, epoch=1, ref="TRY", **kw):
        trial = Trial(ref=ref, epoch=epoch, **kw)
        result = releases.experiment(self.s, self.a, self.p, trial)
        self.walk()
        return self.detail(result["id"])


@pytest.fixture
def desk():
    if not os.getenv("RELAY_DB_PASSWORD") or not os.getenv("RELAY_REDIS_PASSWORD"):
        pytest.skip("集成测试需要 PostgreSQL 与 Redis。请执行 python3 manage.py verify。")
    settings = replace(Settings.env(), bundle="", model="", model_url="")
    with fixture(settings) as (store, registry):
        yield Desk(store, registry)
