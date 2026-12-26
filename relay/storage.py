"""PostgreSQL owns durable state. The stream carries only job IDs and generations."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
import redis
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from .settings import ROOT, Settings, digest


def connection_args(cfg: Settings):
    return dict(
        host=cfg.db_host,
        port=cfg.db_port,
        password=cfg.db_password,
        dbname="relay",
        user="relay",
        connect_timeout=4,
        row_factory=dict_row,
        options="-c timezone=UTC -c statement_timeout=12000 -c lock_timeout=5000",
    )


def migrate(cfg: Settings):
    """Serialize cold starts across API, dispatcher and workers. Never edit an applied file."""
    with psycopg.connect(**connection_args(cfg)) as db:
        db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ("relay-migrate-" + cfg.schema,))
        name = sql.Identifier(cfg.schema)
        db.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(name))
        db.execute(sql.SQL("SET LOCAL search_path TO {}").format(name))
        db.execute("""CREATE TABLE IF NOT EXISTS migrations(
            name text PRIMARY KEY, checksum text NOT NULL, applied timestamptz NOT NULL DEFAULT now()
        )""")
        for f in sorted((ROOT / "relay" / "sql").glob("*.sql")):
            body = f.read_text(encoding="utf-8")
            version = digest(body)
            current = db.execute(
                "SELECT checksum FROM migrations WHERE name=%s", (f.name,)
            ).fetchone()
            if not current:
                db.execute(body)
                db.execute("INSERT INTO migrations(name,checksum) VALUES(%s,%s)", (f.name, version))
            elif current["checksum"] != version:
                raise RuntimeError("迁移文件已变动，请使用新的迁移文件。")


class Store:
    def __init__(self, cfg: Settings):
        self.cfg = cfg
        migrate(cfg)
        args = connection_args(cfg)
        # schema was validated against a strict lower-case identifier before reaching libpq.
        args["options"] += f" -c search_path={cfg.schema}"
        self.pool = ConnectionPool(
            "",
            kwargs=args,
            min_size=1,
            max_size=8,
            timeout=6,
            check=ConnectionPool.check_connection,
            open=False,
        )
        self.pool.open(wait=True, timeout=10)
        self.redis = redis.Redis(
            host=cfg.redis_host,
            port=cfg.redis_port,
            password=cfg.redis_password,
            socket_connect_timeout=1,
            socket_timeout=2,
            decode_responses=True,
            retry=redis.retry.Retry(redis.backoff.NoBackoff(), 0),
        )

    @contextmanager
    def tx(self) -> Iterator[psycopg.Connection]:
        with self.pool.connection() as db:
            yield db

    def close(self):
        self.pool.close()
        self.redis.close()

    def pulse(self, name, role, **info):
        with self.tx() as db:
            db.execute(
                """INSERT INTO nodes(name,role,info) VALUES(%s,%s,%s)
                 ON CONFLICT(name) DO UPDATE SET seen=now(),info=excluded.info,role=excluded.role""",
                (name, role, Jsonb(info)),
            )
            db.execute("DELETE FROM nodes WHERE seen< now()-interval '1 day'")


def event(db, job, kind, actor, **details):
    db.execute(
        "INSERT INTO events(job,kind,actor,details) VALUES(%s,%s,%s,%s)",
        (job, kind, actor, Jsonb(details)),
    )


def stage(db, job):
    db.execute(
        """INSERT INTO outbox(job,generation,ready_at)
        SELECT id,generation,due FROM jobs WHERE id=%s AND state='queued'
        ON CONFLICT(job) DO UPDATE SET generation=excluded.generation,ready_at=excluded.ready_at,
            sent_at=NULL,sends=0,message_id=NULL,checked_at=NULL""",
        (job,),
    )
