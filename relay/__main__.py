"""One role per process. There is deliberately no queue reader in the API."""

from __future__ import annotations

import argparse
import logging
import os
import signal
import socket
import threading
from time import monotonic

import psycopg
import redis
from psycopg_pool import PoolTimeout

from .plugins import Registry
from .queueing import Consumer, dispatch, reap
from .settings import Settings
from .storage import Store, migrate

LOG = logging.getLogger("relay")


def run(cfg: Settings, role: str):
    store = Store(cfg)
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    name = f"{role}-{socket.gethostname()[:32]}-{os.getpid()}"
    consumer = None
    if role in ("worker", "evaluator"):
        consumer = Consumer(
            store, Registry(store), name, kind="task" if role == "worker" else "replay"
        )
    pulse = 0
    failures = 0
    try:
        while not stop.is_set():
            try:
                if monotonic() >= pulse:
                    store.pulse(name, role, failures=failures)
                    pulse = monotonic() + 4
                if consumer:
                    consumer.once()
                else:
                    reap(store)
                    # Independent batches so a replay backlog cannot take all dispatch slots.
                    work = dispatch(store, kind="task")
                    reviews = dispatch(store, kind="replay")
                    if max(work, reviews) < 32:
                        stop.wait(0.2)
                failures = 0
            except (psycopg.Error, redis.RedisError, PoolTimeout) as exc:
                failures += 1
                if failures == 1 or failures % 10 == 0:
                    LOG.warning("%s waiting for dependency (%s)", role, type(exc).__name__)
                stop.wait(min(3, 0.3 * failures))
    finally:
        store.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("role", choices=["web", "worker", "evaluator", "dispatcher", "migrate"])
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    cfg = Settings.env()
    if args.role == "web":
        import uvicorn

        from .api import create_app

        # The Compose host mapping is loopback-only. A local source checkout binds to loopback too.
        listen = "0.0.0.0" if os.getenv("RELAY_CONTAINER") == "1" else "127.0.0.1"
        uvicorn.run(
            create_app(cfg), host=listen, port=args.port, access_log=False, proxy_headers=False
        )
    elif args.role == "migrate":
        migrate(cfg)
    else:
        run(cfg, args.role)


if __name__ == "__main__":
    main()
