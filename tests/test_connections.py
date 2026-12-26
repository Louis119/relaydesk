"""Network-isolated tests for personal model credentials and the API catalog."""

import json
from dataclasses import replace

import httpx
import pytest
from fastapi.testclient import TestClient

from relay import connections
from relay.api import create_app
from relay.queueing import dispatch
from relay.settings import Actor, Problem

HOST = "http://127.0.0.1"
CLOUD = {"provider": "deepseek", "model": "deepseek-flash"}
# Never exercise a cloud service in this suite.
DUMMY = "example_" + "0" * 28
HEAD = {"X-Model-Key": DUMMY}
PROBE = "/api/models/test"
ADVICE = "/api/packs/service/model-advice"
PLAN = "/api/packs/service/preview"
TASK = "/api/packs/service/jobs"


@pytest.fixture()
def api(desk):
    with TestClient(
        create_app(desk.s.cfg), base_url=HOST, headers={"X-Workspace": "mine"}
    ) as client:
        yield client


@pytest.fixture(autouse=True)
def fake(monkeypatch):
    log = []

    def handler(request):
        log.append(request)
        value = response.pop(0)
        if isinstance(value, Exception):
            raise value
        if isinstance(value, httpx.Response):
            return value
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": value}}],
                "usage": {"total_tokens": 22},
                "extra": DUMMY,
            },
        )

    response = []
    original = httpx.Client

    def factory(**options):
        assert options["trust_env"] is False and options["follow_redirects"] is False
        return original(transport=httpx.MockTransport(handler), **options)

    monkeypatch.setattr(connections.httpx, "Client", factory)
    return log, response


@pytest.mark.parametrize(
    "provider,model,expected,flag",
    [
        ("deepseek", "deepseek-flash", "https://api.deepseek.com/chat/completions", "thinking"),
        ("deepseek", "deepseek-v4-pro", "https://api.deepseek.com/chat/completions", "thinking"),
        (
            "qwen",
            "qwen-plus",
            "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
            "enable_thinking",
        ),
        (
            "qwen",
            "qwen-flash",
            "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
            "enable_thinking",
        ),
    ],
)
def test_fixed_probe(api, fake, provider, model, expected, flag, caplog):
    log, replies = fake
    replies.append("A。")
    selection = {"provider": provider, "model": model}
    r = api.post(PROBE, json=selection, headers=HEAD)
    assert r.status_code == 200 and r.json()["ok"] and r.json()["tokens"] == 22
    assert r.json()["latency_ms"] >= 0 and r.json()["model"] == model
    assert len(log) == 1
    sent = log[0]
    assert str(sent.url) == expected and sent.headers["authorization"] == "Bearer " + DUMMY
    payload = json.loads(sent.content)
    assert flag in payload and payload["messages"] == [
        {"role": "user", "content": connections.PROBE}
    ]
    assert not payload["stream"] and payload["max_tokens"] <= 12
    assert DUMMY not in sent.content.decode() + r.text + caplog.text + api.get("/api/models").text
    assert api.get(TASK).json()["total"] == 0


@pytest.mark.parametrize(
    "extra,headers",
    [
        ({"provider": "unknown"}, HEAD),
        ({"url": "https://example.org"}, HEAD),
        ({"text": "a real message"}, HEAD),
        ({"model": "qwen-plus"}, HEAD),
        ({"model": "unregistered"}, HEAD),
        ({"api_key": DUMMY}, {}),
        ({}, {}),
        ({}, {"X-Model-Key": "short"}),
        ({}, {"X-Model-Key": "Bearer " + DUMMY}),
        ({}, {"X-Model-Key": "a" * 257}),
        ({"provider": "local"}, HEAD),
        ({"provider": "local"}, {}),
    ],
)
def test_invalid_probe_cannot_select_a_destination(api, fake, extra, headers):
    result = api.post(PROBE, json={**CLOUD, **extra}, headers=headers)
    assert result.status_code == 422 and DUMMY not in result.text
    assert not fake[0]


@pytest.mark.parametrize("code", [301, 307, 400, 401, 402, 403, 404, 422, 429, 500, 503])
def test_do_not_follow_or_echo_error(api, fake, code, caplog):
    log, replies = fake
    replies.append(httpx.Response(code, text=DUMMY, headers={"Location": "https://example.org/a"}))
    result = api.post(PROBE, json=CLOUD, headers=HEAD)
    assert result.status_code == 502 and len(log) == 1
    assert str(code) in result.text and DUMMY not in result.text + caplog.text


@pytest.mark.parametrize(
    "bad,expected",
    [
        (httpx.ReadTimeout(DUMMY), 504),
        (httpx.ConnectError(DUMMY), 502),
        (httpx.Response(200, content=b"{}"), 502),
        (httpx.Response(200, content=b"x" * 66000), 502),
        (None, 502),
        ("B", 502),
        ("A" + DUMMY, 502),
    ],
)
def test_timeout_malformed_or_oversized_reply(api, fake, bad, expected):
    fake[1].append(bad)
    result = api.post(PROBE, json=CLOUD, headers=HEAD)
    assert result.status_code == expected and DUMMY not in result.text


def test_advice_contains_only_masked_text_and_public_scope(desk, api, fake):
    log, replies = fake
    replies.extend(["D", "text outside choices"])
    data = {**CLOUD, "text": "推送重复，请联系 test@example.org 或 13900000000"}
    response = api.post(ADVICE, json=data, headers=HEAD)
    assert response.status_code == 200 and response.json()["procedure"]["target"] == "tech"
    assert DUMMY not in response.text
    sent = json.loads(log[0].content)
    assert sent["messages"][1] == {"role": "user", "content": "推送重复，请联系 [邮箱] 或 [电话]"}
    assert "技术组" in sent["messages"][0]["content"] and "SRE-04" not in log[0].content.decode()
    assert api.post(ADVICE, json=data, headers=HEAD).status_code == 502
    assert dispatch(desk.s) == 0 and api.get(TASK).json()["total"] == 0
    assert api.get("/api/packs/service/deliveries").json()["total"] == 0


def test_anonymous_and_viewer_cannot_use_model(desk, fake):
    users = json.dumps([dict(name="reader", role="viewer", space="demo", token="z" * 32)])
    with TestClient(create_app(replace(desk.s.cfg, auth=users)), base_url=HOST) as client:
        for path, content in [
            (PROBE, CLOUD),
            (ADVICE, {**CLOUD, "text": "测试"}),
            (PLAN, {"text": "测试"}),
        ]:
            assert client.post(path, headers=HEAD, json=content).status_code == 401
            r = client.post(
                path, headers={**HEAD, "Authorization": "Bearer " + "z" * 32}, json=content
            )
            assert r.status_code == 403
        assert client.get("/openapi.json").status_code == 200
    assert not fake[0]


def test_local_accepts_no_credential_and_exposes_no_internal_address(desk, fake):
    log, replies = fake
    local = replace(desk.s.cfg, model="tiny", model_url="http://localhost:19999/v1")
    actor = Actor("mine", "operator", "operator")
    cmd = connections.Connection(provider="local", model="tiny")
    assert "localhost" not in str(connections.catalog(local))
    with pytest.raises(Problem):
        connections.invoke(local, actor, cmd, DUMMY)
    assert not log
    replies.append("A")
    assert connections.invoke(local, actor, cmd, "")["ok"]
    assert (
        str(log[0].url) == local.model_url + "/chat/completions"
        and "authorization" not in log[0].headers
    )


def test_preview_follows_published_policy_without_insertions(desk, api, fake):
    request = {"text": desk.p.inbox[0].text}
    r = api.post(PLAN, json=request)
    assert r.status_code == 200 and r.json()["preview"] and r.json()["policy"] == 1
    assert r.json()["procedure"]["target"] == "billing" and r.json()["decision"]["evidence"] == [
        "重复"
    ]
    assert "payload" not in r.json()
    with desk.s.tx() as db:
        for table in ("heads", "policies", "jobs", "deliveries", "outbox", "events"):
            assert db.execute("SELECT count(*) as n FROM " + table).fetchone()["n"] == 0
    job = desk.correct()
    trial = desk.replay(source_job=job, patch={"terms": ["重复", "推送"], "target": "tech"})
    response = api.post(
        f"/api/jobs/{trial['id']}/publish", json={"epoch": 1, "note": "test publication"}
    )
    assert response.status_code == 200
    next_result = api.post(PLAN, json=request).json()
    assert next_result["policy"] == 2 and next_result["procedure"]["target"] == "tech"
    assert next_result["decision"]["via"] == "patch" and not fake[0]
    assert api.get(TASK).json()["total"] == 1 and dispatch(desk.s) == 0


def test_catalog_matches_all_routes_and_has_valid_refs(api):
    schema = api.get("/openapi.json").json()
    assert api.get("/docs", follow_redirects=False).headers["location"] == "/#docs"
    assert api.get("/models", follow_redirects=False).headers["location"] == "/#api"
    assert all(
        op.get("x-role") and op.get("tags") and op["description"]
        for methods in schema["paths"].values()
        for op in methods.values()
    )
    assert "X-Model-Key" in str(schema["paths"][PROBE]) and DUMMY not in str(schema)
    assert all(p["cloud"] for p in api.get("/api/models").json()["providers"])

    def verify_refs(obj):
        if isinstance(obj, dict):
            if "$ref" in obj:
                ref = obj["$ref"]
                assert ref.startswith("#/")
                node = schema
                for part in ref[2:].split("/"):
                    node = node[part]
            for child in obj.values():
                verify_refs(child)
        if isinstance(obj, list):
            for child in obj:
                verify_refs(child)

    verify_refs(schema)
