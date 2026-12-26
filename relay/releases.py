"""Immutable experiments and explicit promotion. A candidate never changes a live ticket."""

from __future__ import annotations

from dataclasses import asdict

from psycopg.types.json import Jsonb

from . import casebooks
from .contracts import CaseUpload, Policy, Promote, Rollback, Trial, mask
from .jobs import fetch, head, insert, unchanged
from .planner import propose
from .settings import Problem, digest
from .storage import event


def corpus(db, actor, pack):
    gold = db.execute(
        """SELECT job AS id, body AS text, target, 'feedback' AS split
        FROM gold WHERE space=%s AND pack=%s ORDER BY case_key""",
        (actor.space, pack.key),
    ).fetchall()
    return [asdict(c) for c in pack.cases] + casebooks.read(db, actor, pack)["rows"] + gold


def import_cases(store, actor, pack, command: CaseUpload):
    actor.require("developer")
    with store.tx() as db:
        current = head(db, actor, pack, lock=True)
        unchanged(current, pack)
        return casebooks.save(db, actor, pack, current, command)


def ideas(store, registry, actor, job_id):
    actor.require("developer", "reviewer")
    with store.tx() as db:
        j = fetch(db, actor, job_id)
        pack = registry.get(j["pack"])
        active = head(db, actor, pack, lock=True)
        rows = corpus(db, actor, pack)
        focus = next((c for c in rows if c["id"] == job_id), None)
        if not focus:
            raise Problem("此任务尚未收录或已有更新的反馈。", 409)
        choices = propose(pack, focus["text"], j["plan"]["decision"], focus["target"], rows)
    return dict(items=choices, epoch=active["epoch"], focus=focus, active=active["active"])


def build_candidate(cfg, pack, current, trial):
    base = Policy.model_validate(current["config"])
    if trial.remove_first:
        if not base.patches:
            raise Problem("没有可以移除的纠正条件。")
        base.patches.pop(0)
    if trial.patch:
        pack.procedure(trial.patch.target)
        if len(base.patches) >= 48:
            raise Problem("最多保留 48 条纠正条件，请先整理策略。")
        if trial.patch in base.patches:
            raise Problem("已有相同的纠正条件。")
        base.patches.insert(0, trial.patch)
    base.engine = trial.engine or base.engine
    base.prompt = trial.prompt or base.prompt
    base.model = cfg.model if base.engine != "rules" else ""
    if base.engine != "rules" and not cfg.model_url:
        raise Problem("请先接入本机模型服务，或选择规则模式。")
    result = base.model_dump()
    if result == current["config"]:
        raise Problem("候选方案没有任何变化。")
    return result


def experiment(store, actor, pack, trial: Trial):
    actor.require("developer")
    if mask(trial.ref) != trial.ref or (
        trial.patch and any(mask(term) != term for term in trial.patch.terms + trial.patch.unless)
    ):
        raise Problem("回放编号和纠正条件不可包含私人联系方式或凭据。")
    fp = digest(trial.model_dump())
    with store.tx() as db:
        current = head(db, actor, pack, lock=True)
        prior = db.execute(
            """SELECT id,source_id,policy,state,fingerprint FROM jobs WHERE
             space=%s AND pack=%s AND kind='replay' AND source_id=%s""",
            (actor.space, pack.key, trial.ref),
        ).fetchone()
        if prior:
            if prior.pop("fingerprint") != fp:
                raise Problem("此回放编号已用于其他方案。", 409)
            return {**prior, "duplicate": True}
        unchanged(current, pack, trial.epoch)
        cases = corpus(db, actor, pack)
        focus = trial.source_job
        if focus and not any(r["id"] == focus and r["split"] == "feedback" for r in cases):
            raise Problem("请先把对应请求的人工判断收为案例。", 409)
        audit = {}
        if trial.audit:
            parent = db.execute(
                """SELECT p.version,p.config,p.pack_hash FROM releases r JOIN policies p
                   ON p.space=r.space AND p.pack=r.pack AND p.version=r.previous
                   WHERE r.space=%s AND r.pack=%s AND r.target=%s AND r.kind='publish'""",
                (actor.space, pack.key, current["active"]),
            ).fetchone()
            if not parent or parent["pack_hash"] != pack.signature:
                raise Problem("此版本没有可复查的发布前策略。", 409)
            proposal = current["config"]
            audit = {"audit_of": parent["version"], "prior_config": parent["config"]}
        else:
            proposal = build_candidate(store.cfg, pack, current, trial)
        payload = dict(
            **audit,
            candidate=proposal,
            focus=focus,
            cases=cases,
            signature=pack.signature,
            epoch=trial.epoch,
            labels_rev=current["labels_rev"],
        )
        return insert(db, actor, pack, current, "replay", trial.ref, payload, fp, 3)


def guard(db, actor, pack, job, current):
    data = job["payload"]
    result = job["result"]
    if data.get("audit_of"):
        raise Problem("在用策略复查只提供证据，不能再次发布。", 409)
    if not result["passed"] or result["losses"] or not result["wins"] or result["model_failures"]:
        raise Problem("回放未通过，不能发布。", 409)
    if (
        current["active"] != job["policy"]
        or current["labels_rev"] != data["labels_rev"]
        or current["epoch"] != data["epoch"]
        or result["signature"] != pack.signature
        or result["case_digest"] != digest(corpus(db, actor, pack))
    ):
        raise Problem("策略、人工案例或业务包已变化，请重新回放。", 409)
    if (
        data["candidate"] != result["candidate"]
        or current["config"] != result["baseline"]
        or any(
            r["was"] and not r["correct"] or r["focus"] and not r["correct"] for r in result["rows"]
        )
    ):
        raise Problem("结果与候选不一致。", 409)


def advance(db, actor, pack, current, version, operation, note):
    db.execute(
        """UPDATE heads SET active=%s,highest=greatest(highest,%s),epoch=epoch+1
          WHERE space=%s AND pack=%s""",
        (version, version, actor.space, pack.key),
    )
    db.execute(
        """INSERT INTO releases(space,pack,kind,previous,target,actor,reason)
        VALUES(%s,%s,%s,%s,%s,%s,%s)""",
        (actor.space, pack.key, operation, current["active"], version, actor.name, mask(note)),
    )
    return dict(active=version, epoch=current["epoch"] + 1)


def promote(store, registry, actor, experiment_id, request: Promote):
    actor.require("developer")
    with store.tx() as db:
        job = fetch(db, actor, experiment_id, lock=True)
        if job["kind"] != "replay" or job["state"] != "done":
            raise Problem("请先完成候选策略回放。", 409)
        pack = registry.get(job["pack"])
        current = head(db, actor, pack, lock=True)
        unchanged(current, pack, request.epoch)
        guard(db, actor, pack, job, current)
        candidate = job["payload"]["candidate"]
        if candidate["engine"] != "rules" and (
            store.cfg.model != candidate["model"] or not store.cfg.model_url
        ):
            raise Problem("模型配置有变化，请重新回放。", 409)
        version = current["highest"] + 1
        db.execute(
            """INSERT INTO policies(space,pack,version,config,pack_hash,experiment,actor)
            VALUES(%s,%s,%s,%s,%s,%s,%s)""",
            (
                actor.space,
                pack.key,
                version,
                Jsonb(candidate),
                pack.signature,
                job["id"],
                actor.name,
            ),
        )
        event(db, job["id"], "published", actor.name, version=version, note=mask(request.note))
        return advance(db, actor, pack, current, version, "publish", request.note)


def rollback(store, actor, pack, request: Rollback):
    actor.require("developer")
    with store.tx() as db:
        current = head(db, actor, pack, lock=True)
        unchanged(current, pack, request.epoch)
        prior = db.execute(
            """SELECT pack_hash FROM policies WHERE space=%s AND pack=%s AND version=%s""",
            (actor.space, pack.key, request.target),
        ).fetchone()
        if not prior or prior["pack_hash"] != pack.signature or request.target >= current["active"]:
            raise Problem("只能切回当前业务包下已发布的更早版本。", 409)
        return advance(db, actor, pack, current, request.target, "rollback", request.note)


def status(store, actor, pack):
    with store.tx() as db:
        active = head(db, actor, pack, lock=True)
        key = (actor.space, pack.key)
        policies = db.execute(
            """SELECT version,actor,issued,config,experiment FROM policies
            WHERE space=%s AND pack=%s ORDER BY version DESC""",
            key,
        ).fetchall()
        history = db.execute(
            """SELECT * FROM releases WHERE space=%s AND pack=%s
            ORDER BY seq DESC LIMIT 50""",
            key,
        ).fetchall()
        saved = db.execute(
            """SELECT g.job, g.body AS text, g.target, g.at, j.source_id,
              j.plan->'decision'->>'target' AS original FROM gold g JOIN jobs j ON j.id=g.job
              WHERE g.space=%s AND g.pack=%s ORDER BY g.at DESC""",
            key,
        ).fetchall()
        imported = len(casebooks.read(db, actor, pack)["rows"])
        return dict(
            imported=imported,
            head=active,
            versions=policies,
            history=history,
            feedback=saved,
            size=len(pack.cases) + imported + len(saved),
        )
