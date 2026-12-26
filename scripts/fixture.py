"""Create an isolated schema + stream and remove only that pair after verification."""

from __future__ import annotations

import secrets
import time
from contextlib import contextmanager
from dataclasses import replace

import psycopg
from psycopg import sql

from relay.plugins import Registry
from relay.settings import Settings
from relay.storage import Store, connection_args


@contextmanager
def fixture(settings=None, lease=3):
    cfg = replace(
        settings or Settings.env(),
        schema="lab_" + secrets.token_hex(10),
        lease=lease,
        auth="",
        demo=False,
    )
    store = Store(cfg)
    try:
        yield store, Registry(store)
    finally:
        store.redis.delete(cfg.stream, cfg.channel("replay"))
        store.close()
        with psycopg.connect(**connection_args(cfg)) as db:
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(cfg.schema)))


def until(fn, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = fn()
        if value:
            return value
        time.sleep(0.04)
    raise TimeoutError("验收超时，请检查进程及数据库。")
