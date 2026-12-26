"""Exercise the ASGI routes with session lifespan and a genuine database."""

import csv
import io
import json
from dataclasses import replace

import psycopg
import pytest
from fastapi.testclient import TestClient

from relay import queries
from relay.api import create_app
from relay.queueing import dispatch

HOST = "http://127.0.0.1"
P = "/api/packs/service/"
J = "/api/jobs/"
DEFAULT = dict(records=[dict(ref="IN-001", text="昨晚公告重复推送了五次")])


@pytest.fixture()
def api(desk):
    with TestClient(
        create_app(desk.s.cfg), base_url=HOST, headers={"X-Workspace": "mine"}
    ) as client:
        yield client


def test_basic_web_boundary_and_no_secrets(api):
    page = api.get("/")
    assert page.status_code == 200 and "RelayDesk" in page.text
    assert page.headers["cache-control"] == "no-store"
    assert page.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
    assert api.get("/health").json() == {"ok": True, "product": "relaydesk"}
    assert api.get("/health", headers={"host": "outside.invalid"}).status_code == 400
    assert api.get("/.env").status_code == 404
    assert api.get("/api/info", headers={"X-Workspace": "missing"}).status_code == 404
    info = api.get("/api/info").json()
    assert info["space"] == "mine" and not info["demo"] and len(info["packs"]) == 2
    assert not {"db_password", "model_url", "redis_password"}.intersection(info)
    assert api.get("/api/packs/nothing/summary").status_code == 404
    assert api.get(P + "jobs?state=invalid").status_code == 422
    assert api.get(P + "jobs?q=%00").status_code == 422


def test_confirm_preview_and_flow_with_all_read_models(desk, api):
    payload = dict(
        records=[dict(ref="I-001", text="=重复推送到 demo@example.org 两次，电话 13900000000")]
    )
    assert (
        api.post(P + "jobs", json={**payload, "preview": True}).json()["rows"][0]["text"]
        == "=重复推送到 [邮箱] 两次，电话 [电话]"
    )
    assert dispatch(desk.s) == 0 and api.get(P + "jobs").json()["total"] == 0
    result = api.post(P + "jobs", json=payload).json()["rows"][0]
    jid = result["id"]
    assert result["state"] == "queued" and not result["duplicate"]
    assert api.post(P + "jobs", json=payload).json()["rows"][0]["duplicate"]
    assert api.get(P + "operations").json()["stats"]["outbox"] == 1
    assert api.get(P + "jobs?limit=1&offset=0&q=重复").json()["total"] == 1
    assert api.get(P + "jobs?q=%25").json()["total"] == 0
    desk.walk()
    job = api.get(J + jid).json()
    assert job["state"] == "review" and "lease_token" not in job
    assert "demo@example.org" not in json.dumps(job)
    assert api.get(J + jid, headers={"X-Workspace": "demo"}).status_code == 404
    assert api.get(P + "deliveries").json()["total"] == 0
    assert api.get(P + "summary").json()["counts"]["task"] == {"review": 1}
    cmd = dict(
        action="approve", rev=job["rev"], target="tech", learn=True, note="@核对 a@example.org"
    )
    assert api.post(J + jid + "/review", json=cmd).json()["state"] == "queued"
    assert api.post(J + jid + "/review", json=cmd).status_code == 409
    desk.walk()
    detail = api.get(J + jid).json()
    assert detail["state"] == "done"
    assert [e["kind"] for e in detail["events"]] == [
        "submitted",
        "claimed",
        "classified",
        "procedure",
        "review",
        "approved",
        "claimed",
        "verified",
    ]
    receipts = api.get(P + "deliveries").json()
    assert receipts["total"] == 1 and receipts["rows"][0]["receipt"] == detail["result"]["receipt"]
    export = api.get(P + "export")
    rows = list(csv.reader(io.StringIO(export.content.decode("utf-8-sig"))))
    assert rows[1][1].startswith("'=") and rows[1][8] == "'@核对 [邮箱]"
    assert rows[1][-2] == "是" and rows[1][4].startswith("SRE-")
    assert len(rows) == 2 and len(rows[0]) == len(rows[1])
    assert "demo@example.org" not in export.text
    assert api.get(P + "summary").json()["corrected"] == 1
    desk.s.pulse("demo-node", "worker", busy=False)
    assert api.get(P + "operations").json()["nodes"][0]["online"]
    assert "relay_stream_up 1" in api.get(P + "metrics").text


def test_replay_http_gate_publish_import_audit_rollback(desk, api):
    jid = desk.correct()
    suggestions = api.get(J + jid + "/ideas").json()
    assert suggestions["active"] == 1
    submitted = []
    for i, item in enumerate(suggestions["items"]):
        data = dict(ref=f"CHANGE-{i}", source_job=jid, patch=item["patch"], epoch=1)
        trial = api.post(P + "replays", json=data)
        assert trial.status_code == 200
        submitted.append(trial.json()["id"])
    desk.walk(2)
    cmd = dict(epoch=1, note="回放通过方可发布")
    assert api.post(J + submitted[0] + "/publish", json=cmd).status_code == 409
    assert api.post(J + submitted[1] + "/publish", json=cmd).json()["active"] == 2
    assert api.get(J + submitted[1]).json()["published"] == 2
    assert api.get(P + "versions").json()["size"] == 53
    csv_content = api.get(P + "case-template").text
    assert len(csv_content.splitlines()) == 25
    assert api.get("/api/packs/engineering/case-template").text.strip() == "编号,内容,正确组"
    report = api.post(P + "cases", json={"csv_text": csv_content}).json()
    assert report["preview"] and not api.get(P + "cases").json()["rows"]
    posted = api.post(
        P + "cases",
        json=dict(csv_text=csv_content, note="合成边界集", preview_id=report["preview_id"]),
    )
    assert posted.json()["added"] == 24
    assert len(api.get(P + "cases").json()["rows"]) == 24
    audit = api.post(P + "replays", json=dict(ref="CURRENT", epoch=2, audit=True)).json()
    desk.walk()
    assert api.get(J + audit["id"]).json()["result"]["losses"] == 3
    assert api.get(P + "jobs?kind=replay&state=done").json()["rows"][0]["audit_of"] == 1
    assert api.post(P + "rollback", json=dict(target=1, epoch=2, note="临时恢复")).json() == {
        "active": 1,
        "epoch": 3,
    }
    assert api.get(P + "summary").json()["delivered"] == 1


def test_bearer_roles_and_actor_workspace_override(desk):
    roles = ["operator", "reviewer", "developer", "viewer", "owner"]
    accounts = [
        dict(
            role=role,
            space="beta" if role == "owner" else "alpha",
            name=role,
            token=role + "_" + "x" * 28,
        )
        for role in roles
    ]
    headers = {
        u["role"]: {"Authorization": "Bearer " + u["token"], "X-Workspace": "demo"}
        for u in accounts
    }
    cfg = replace(desk.s.cfg, demo=True, auth=json.dumps(accounts))
    with TestClient(create_app(cfg), base_url=HOST) as api:
        assert api.get("/api/info").status_code == 401
        assert api.get("/api/info", headers={"Authorization": "Bearer invalid"}).status_code == 401
        assert api.get("/api/info", headers=headers["viewer"]).json()["space"] == "alpha"
        assert api.get(P + "jobs", headers=headers["operator"]).json()["total"] == 0
        for role in ("developer", "viewer"):
            assert api.post(P + "jobs", json=DEFAULT, headers=headers[role]).status_code == 403
        submitted = api.post(P + "jobs", json=DEFAULT, headers=headers["operator"]).json()["rows"][
            0
        ]
        desk.walk()
        job = J + submitted["id"]
        assert api.get(job, headers=headers["owner"]).status_code == 404
        view = api.get(job, headers=headers["viewer"]).json()
        body = dict(action="approve", rev=view["rev"])
        for role in ("viewer", "operator", "developer"):
            assert api.post(job + "/review", json=body, headers=headers[role]).status_code == 403
        for role in ("reviewer", "viewer", "operator"):
            assert api.get(P + "metrics", headers=headers[role]).status_code == 403
            assert api.get(P + "cases", headers=headers[role]).status_code == 403
            assert (
                api.post(
                    P + "replays", json=dict(ref="TMP", epoch=1), headers=headers[role]
                ).status_code
                == 403
            )
        assert api.get(P + "export", headers=headers["viewer"]).status_code == 403
        assert api.get(P + "metrics", headers=headers["developer"]).status_code == 200
        assert api.post(job + "/review", json=body, headers=headers["reviewer"]).status_code == 200
        desk.walk()
        assert api.get(P + "deliveries", headers=headers["reviewer"]).json()["total"] == 1
        assert api.get(P + "deliveries", headers=headers["owner"]).json()["total"] == 0


def test_cancel_queued_and_replay_permissions(api, desk):
    j = api.post(P + "jobs", json={**DEFAULT, "delay": 120}).json()["rows"][0]
    assert api.post(J + j["id"] + "/cancel", json={"rev": 1}).json()["state"] == "cancelled"
    assert api.post(J + j["id"] + "/retry", json={"rev": 2}).status_code == 409
    assert api.get(P + "jobs?state=cancelled").json()["total"] == 1
    assert dispatch(desk.s) == 0


def test_invalid_http_does_not_echo_payload(api):
    for headers, code in (
        ({"origin": "https://unrelated.invalid"}, 403),
        ({"sec-fetch-site": "cross-site"}, 403),
        ({"content-type": "text/plain"}, 415),
        ({"content-length": "9000000"}, 413),
        ({"content-length": "not-a-length"}, 411),
    ):
        assert api.post(P + "jobs", json=DEFAULT, headers=headers).status_code == code
    sample = "confidential-example"
    res = api.post(P + "jobs", json=dict(records=[{"bad": sample}], priority=-10))
    assert res.status_code == 422 and sample not in res.text
    assert api.post(P + "jobs", json=DEFAULT, headers={"origin": HOST}).status_code == 200
    assert api.get(P + "jobs?limit=101").status_code == 422


def test_database_unavailable_is_generic(api, monkeypatch):
    def fail(*args, **kwargs):
        raise psycopg.OperationalError("internal database info")

    monkeypatch.setattr(queries, "summary", fail)
    result = api.get(P + "summary")
    assert result.status_code == 503 and "internal" not in result.text


def test_seed_only_once_per_pack_and_never_in_private_space(desk):
    counts = 0
    for _ in range(2):
        with TestClient(
            create_app(replace(desk.s.cfg, demo=True, bundle="training")), base_url=HOST
        ) as api:
            assert api.get(P + "jobs").json()["total"] == 8
            assert api.get("/api/packs/training/jobs").json()["total"] == 2
            assert api.get(P + "jobs", headers={"X-Workspace": "mine"}).json()["total"] == 0
            counts += dispatch(desk.s)
    assert counts == 8 + len(desk.r.get("engineering").inbox) + 2
