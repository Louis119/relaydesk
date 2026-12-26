import json
import os
import stat
from dataclasses import replace
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

import manage
from relay import casebooks
from relay.contracts import Batch, CaseUpload, Patch, Request, csv_safe, decode, mask
from relay.plugins import Registry
from relay.settings import Actor, Problem, digest, identify, identities
from scripts.benchmark import OFFLINE

REG = Registry(SimpleNamespace(cfg=OFFLINE))
PACK = REG.get("service")


@pytest.mark.parametrize("ref", ["", "中", "?", "=3", "ab/x", "a b", "a" * 65, "a\x00", "a\tb"])
def test_reject_unsafe_references(ref):
    with pytest.raises(ValidationError):
        Request(ref=ref, text="申请排查")


@pytest.mark.parametrize(
    "change",
    [
        dict(priority=10),
        dict(priority=True),
        dict(delay=-1),
        dict(delay=7 * 86400 + 1),
        dict(records=[]),
        dict(preview="false"),
        dict(unknown="bad"),
    ],
)
def test_batch_is_strict(change):
    with pytest.raises(ValidationError):
        Batch(**change)


@pytest.mark.parametrize(
    "change",
    [
        dict(terms=[]),
        dict(terms=[" "]),
        dict(terms=["a", "A"]),
        dict(terms=["a"], unless=["A"]),
        dict(terms=["a\x00"]),
        dict(terms=["a" * 49]),
        dict(terms=["a", "b", "c", "d", "e"]),
    ],
)
def test_terms_are_bounded(change):
    with pytest.raises(ValidationError):
        Patch(target="general", **change)


def test_csv_bom_crlf_quoted_lines_and_mask():
    raw = '\ufeff编号,内容\r\nC1,"需要帮助,格式调整"\r\n\r\nC2,"我的邮箱 demo@example.org\r\n电话 13900000000"\r\n'
    result = decode(PACK, Batch(source="csv", csv_text=raw))
    assert result == [
        Request(ref="C1", text="需要帮助,格式调整"),
        Request(ref="C2", text="我的邮箱 [邮箱]\n电话 [电话]"),
    ]
    assert mask(" + 123456789012345678 ") == " + [长编号] "
    assert mask("SK-" + "X" * 24) == "[凭证]"


@pytest.mark.parametrize("start", ["=", "＋", "-", "@", "　＝", "  +", "\t－", " ＠"])
def test_spreadsheet_fields_are_escaped(start):
    assert csv_safe(start + "33").startswith("'")
    assert csv_safe(12) == 12


@pytest.mark.parametrize(
    "csv_text",
    [
        "wrong,body\nA,ok",
        "编号,内容",
        "ref,text\na,ok,new",
        'ref,text\na,"unclosed',
        "ref,text\na,date\na,next",
        "ref,text\n13900000000,help",
        "ref,text\n" + "\n".join(f"c{i},ok" for i in range(251)),
    ],
)
def test_reject_entire_csv_on_one_invalid_record(csv_text):
    with pytest.raises(Problem):
        decode(PACK, Batch(source="csv", csv_text=csv_text))


def test_adapter_converts_only_required_fields():
    for pack in REG.packs.values():
        batch = Batch.model_validate(pack.example_source)
        assert len(decode(pack, batch)) == 1
    records = [dict(message_id="M-1", subject="报错", body="点击后闪退", meta="unrelated")]
    assert decode(PACK, Batch(source="mail_export", records=records))[0].model_dump() == {
        "ref": "M-1",
        "text": "报错\n点击后闪退",
    }


@pytest.mark.parametrize(
    "bad",
    [
        Batch(),
        Batch(source="missing", records=[{}]),
        Batch(source="mail_export", records=[{}]),
        Batch(source="csv", records=[{}], csv_text="x,y"),
        Batch(csv_text="x,y", records=[{}]),
    ],
)
def test_no_connector_can_bypass_contract(bad):
    with pytest.raises(Problem):
        decode(PACK, bad)


@pytest.mark.parametrize(
    "raw",
    [
        "编号,内容,正确组",
        "编号,内容\nA,好啊",
        "ref,text,target\nC,必需,missing",
        'ref,text,target\nC,"missing,tech',
        "ref,text,target\nX,short",
        "ref,text,target\n13000000000,login,tech",
    ],
)
def test_reject_invalid_examples(raw):
    with pytest.raises(Problem):
        casebooks.parse(PACK, raw)


def test_casebook_accepts_locked_targets_and_masks():
    raw = "ref,text,target\r\nB1,欢迎加入,账号组\r\nB2,问 a@example.org,tech"
    rows = casebooks.parse(PACK, CaseUpload(csv_text=raw).csv_text)
    assert rows[0]["target"] == "access" and rows[1]["text"] == "问 [邮箱]"
    assert casebooks.reconcile(rows, rows, set(), set()) == (rows, 2)
    for incoming in (
        [rows[0], rows[0]],
        [{**rows[0], "id": "U-alt"}],
        [{**rows[0], "target": "billing"}],
    ):
        with pytest.raises(Problem):
            casebooks.reconcile(rows, incoming, set(), set())


@pytest.mark.parametrize(
    "args",
    [{}, dict(restore=0), dict(restore=1, csv_text="x"), dict(csv_text="abc", preview_id="123")],
)
def test_preview_request_needs_exactly_one_source(args):
    with pytest.raises(ValidationError):
        CaseUpload(**args)


@pytest.mark.parametrize(
    "change",
    [
        dict(schema="public"),
        dict(schema="pg_meta"),
        dict(schema="bad.test"),
        dict(bundle="x.y"),
        dict(model_url="https://example.org/v1", model="foo"),
        dict(model_url="http://127.0.0.1:1234/v1"),
        dict(lease=1),
        dict(lease=601),
        dict(db_password=""),
        dict(redis_password=""),
    ],
)
def test_config_boundaries(change):
    with pytest.raises(ValueError):
        replace(OFFLINE, **change)


def test_default_local_only_and_bearer_identities():
    assert identify({}, "", "demo").role == "owner"
    with pytest.raises(Problem):
        identify({}, "", "other")
    token = "a" * 32
    user = dict(space="alpha", name="值班人", role="viewer", token=token)
    accounts = identities(json.dumps([user]))
    assert identify(accounts, "Bearer " + token, "mine") == Actor("alpha", "值班人", "viewer")
    with pytest.raises(Problem) as err:
        identify(accounts, "Bearer wrong", "demo")
    assert err.value.status == 401
    for raw in (
        "[]",
        "invalid",
        "{}",
        json.dumps([user, user]),
        json.dumps([{**user, "role": "admin"}]),
        json.dumps([{**user, "space": "../../"}]),
    ):
        with pytest.raises(ValueError):
            identities(raw)
    assert token not in repr(replace(OFFLINE, auth=json.dumps([user])))


def test_registry_detects_incorrect_pack_definition():
    with pytest.raises(Problem):
        REG.get("unknown")
    with pytest.raises(ValueError):
        REG.add(PACK)
    for changes in (
        dict(procedures=PACK.procedures[:1]),
        dict(default="no"),
        dict(key="a.b"),
        dict(cases=(PACK.cases[-1],) * 2),
        dict(inbox=PACK.inbox * 2),
        dict(cases=PACK.cases[:1]),
        dict(adapters={"csv": lambda x: x}),
    ):
        with pytest.raises(ValueError):
            replace(PACK, **changes)
    assert replace(PACK, title="different").signature == PACK.signature
    assert replace(PACK, revision="2").signature != PACK.signature
    assert digest({"a": 1, "b": "值"}) == digest({"b": "值", "a": 1})


def test_setup_private_and_idempotent(tmp_path):
    env = tmp_path / "settings"
    assert manage.prepare(env, 19111, True, "training")
    values = manage.settings(env)
    keys = [v for k, v in values.items() if k.endswith("PASSWORD")]
    assert len(set(keys)) == 3 and all(len(k) == 64 for k in keys)
    assert not manage.prepare(env, 19112, False, "")
    assert values == manage.settings(env) and values["RELAY_PORT"] == "19111"
    if os.name == "posix":
        assert stat.S_IMODE(env.stat().st_mode) == 0o600
    for port, plugin in ((80, ""), (1234, "path.bad")):
        with pytest.raises(ValueError):
            manage.prepare(tmp_path / "new", port, False, plugin)


def test_scaffold_does_not_overwrite_files(tmp_path):
    generated = manage.synthesize("partner", folder=tmp_path)
    body = generated.read_text(encoding="utf-8")
    compile(body, generated.name, "exec")
    assert 'key="partner"' in body and 'key = "partner_tool"' in body and "partner_tasks" in body
    assert "teaching_tasks" not in body
    with pytest.raises(FileExistsError):
        manage.synthesize("partner", folder=tmp_path)
    for bad in ("training", "service", "../evil", "1bad", "_secret", "x" * 36):
        with pytest.raises(ValueError):
            manage.synthesize(bad, folder=tmp_path)
