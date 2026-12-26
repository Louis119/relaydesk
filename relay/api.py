"""HTTP commands and queries. The API process never takes work off the queue."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Literal

import psycopg
from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from psycopg_pool import PoolTimeout
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import casebooks, connections, interface, jobs, queries, releases
from .contracts import Batch, CaseUpload, Preview, Promote, Review, Revision, Rollback, Trial
from .plugins import Registry
from .settings import ROOT, Problem, Settings, identify, identities
from .storage import Store


class Boundary:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope["headers"])
        if scope["method"] not in ("GET", "HEAD"):

            def bad(msg, code):
                return JSONResponse({"detail": msg}, status_code=code)(scope, receive, send)

            origin = headers.get(b"origin")
            if (origin and origin != b"http://" + headers.get(b"host", b"")) or headers.get(
                b"sec-fetch-site"
            ) == b"cross-site":
                return await bad("只接受站内操作。", 403)
            size = headers.get(b"content-length", b"")
            if not size.isdigit():
                return await bad("请提供内容长度。", 411)
            if len(size) > 9 or int(size) > 1024 * 1024:
                return await bad("请求体过大，请分批提交。", 413)
            if (
                not headers.get(b"content-type", b"").split(b";", 1)[0].strip().lower()
                == b"application/json"
            ):
                return await bad("请使用 JSON。", 415)

        async def response(message):
            if message["type"] == "http.response.start":
                message["headers"].extend(
                    [
                        (b"cache-control", b"no-store"),
                        (b"referrer-policy", b"no-referrer"),
                        (b"x-content-type-options", b"nosniff"),
                        (b"x-frame-options", b"DENY"),
                        (
                            b"content-security-policy",
                            b"default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:",
                        ),
                    ]
                )
            await send(message)

        return await self.app(scope, receive, response)


def create_app(cfg: Settings | None = None):
    cfg = cfg or Settings.env()
    users = identities(cfg.auth)
    store = Store(cfg)
    registry = Registry(store)

    @asynccontextmanager
    async def life(app):
        try:
            jobs.seed(store, registry)
            yield
        finally:
            store.close()

    app = FastAPI(
        title="RelayDesk · 接力", version="1.0.0", lifespan=life, docs_url=None, redoc_url=None
    )
    app.state.store = store
    app.state.registry = registry
    app.add_middleware(Boundary)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]"])

    def who(request: Request):
        return identify(
            users,
            request.headers.get("authorization", ""),
            request.headers.get("x-workspace", "demo"),
        )

    @app.exception_handler(Problem)
    async def bad(request, exc):
        return JSONResponse({"detail": exc.message}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def fields(request, exc):
        loc = exc.errors()[0]["loc"]
        labels = {
            "ref": "编号",
            "text": "内容",
            "target": "目标",
            "patch": "纠正条件",
            "note": "说明",
            "priority": "调度优先级",
            "delay": "延迟秒数",
            "rev": "任务版本",
            "epoch": "策略轮次",
        }
        label = labels.get(loc[-1], "请求") if loc else "输入"
        return JSONResponse({"detail": label + "的格式、取值或长度有误。"}, status_code=422)

    @app.exception_handler(PoolTimeout)
    @app.exception_handler(psycopg.Error)
    async def unavailable(request, exc):
        return JSONResponse({"detail": "数据服务未就绪，请稍后用原编号重试。"}, status_code=503)

    @app.get("/docs", include_in_schema=False)
    @app.get("/api", include_in_schema=False)
    def docs():
        return RedirectResponse("/#docs")

    @app.get("/models", include_in_schema=False)
    def models():
        return RedirectResponse("/#api")

    @app.get("/api/models")
    def providers(actor=Depends(who)):
        return connections.catalog(cfg)

    @app.post("/api/models/test")
    def probe(cmd: connections.Connection, request: Request, actor=Depends(who)):
        return connections.invoke(cfg, actor, cmd, request.headers.get("x-model-key", ""))

    @app.post("/api/packs/{pack}/model-advice")
    def advise(pack: str, cmd: connections.Advice, request: Request, actor=Depends(who)):
        return connections.invoke(
            cfg, actor, cmd, request.headers.get("x-model-key", ""), registry.get(pack)
        )

    @app.get("/health")
    def health():
        with store.tx() as db:
            db.execute("SELECT 1")
        return {"product": "relaydesk", "ok": True}

    @app.get("/api/info")
    def info(actor=Depends(who)):
        return dict(
            name=actor.name,
            role=actor.role,
            space=actor.space,
            auth=bool(users),
            demo=actor.space == "demo" and cfg.demo and not users,
            model=cfg.model if cfg.model_url else "",
            packs=[p.public() for p in registry.packs.values()],
        )

    @app.post(
        "/api/packs/{pack}/preview",
        response_model=interface.PreviewResult,
        response_model_exclude_none=True,
    )
    def preview(pack: str, cmd: Preview, actor=Depends(who)):
        return queries.preview(store, actor, registry.get(pack), cmd)

    @app.get("/api/packs/{pack}/summary")
    def summary(pack: str, actor=Depends(who)):
        return queries.summary(store, actor, registry.get(pack))

    @app.get("/api/packs/{pack}/jobs")
    def listing(
        pack: str,
        kind: Literal["task", "replay"] = "task",
        state: Literal[
            "", "queued", "running", "review", "done", "cancelled", "failed", "rejected"
        ] = "",
        q: str = Query(default="", max_length=100),
        limit: int = Query(default=20, ge=1, le=100),
        offset: int = Query(default=0, ge=0, le=1000000),
        actor=Depends(who),
    ):
        if "\x00" in q:
            raise Problem("查询词有控制字符。")
        return queries.listing(store, actor, registry.get(pack), kind, state, q, limit, offset)

    @app.post("/api/packs/{pack}/jobs")
    def submit(pack: str, cmd: Batch, actor=Depends(who)):
        return jobs.intake(store, actor, registry.get(pack), cmd)

    @app.get("/api/jobs/{job}")
    def get(job: str, actor=Depends(who)):
        return queries.detail(store, actor, job)

    @app.post("/api/jobs/{job}/review")
    def review(job: str, cmd: Review, actor=Depends(who)):
        return jobs.review(store, registry, actor, job, cmd)

    @app.get("/api/jobs/{job}/ideas")
    def ideas(job: str, actor=Depends(who)):
        return releases.ideas(store, registry, actor, job)

    @app.get("/api/packs/{pack}/versions")
    def versions(pack: str, actor=Depends(who)):
        return releases.status(store, actor, registry.get(pack))

    @app.get("/api/packs/{pack}/case-template", response_class=PlainTextResponse)
    def case_template(pack: str, actor=Depends(who)):
        actor.require("developer")
        plugin = registry.get(pack)
        example = ROOT / "examples" / plugin.key / "boundary.csv"
        if example.is_file():
            return example.read_text(encoding="utf-8")
        return "编号,内容,正确组\n"

    @app.get("/api/packs/{pack}/cases")
    def datasets(pack: str, actor=Depends(who)):
        return casebooks.history(store, actor, registry.get(pack))

    @app.post("/api/packs/{pack}/cases")
    def import_cases(pack: str, cmd: CaseUpload, actor=Depends(who)):
        return releases.import_cases(store, actor, registry.get(pack), cmd)

    @app.post("/api/packs/{pack}/replays")
    def rerun(pack: str, cmd: Trial, actor=Depends(who)):
        return releases.experiment(store, actor, registry.get(pack), cmd)

    @app.post("/api/jobs/{job}/publish")
    def publish(job: str, cmd: Promote, actor=Depends(who)):
        return releases.promote(store, registry, actor, job, cmd)

    @app.post("/api/packs/{pack}/rollback")
    def rollback(pack: str, cmd: Rollback, actor=Depends(who)):
        return releases.rollback(store, actor, registry.get(pack), cmd)

    @app.post("/api/jobs/{job}/{op}")
    def manual(job: str, op: Literal["retry", "cancel"], cmd: Revision, actor=Depends(who)):
        return jobs.manual(store, actor, job, cmd.rev, op)

    @app.get("/api/packs/{pack}/deliveries")
    def deliveries(
        pack: str,
        limit: int = Query(default=20, ge=1, le=100),
        offset: int = Query(default=0, ge=0, le=1000000),
        actor=Depends(who),
    ):
        return queries.receipts(store, actor, registry.get(pack), limit, offset)

    @app.get("/api/packs/{pack}/export")
    def export(pack: str, actor=Depends(who)):
        actor.require("operator", "reviewer")
        plugin = registry.get(pack)
        return StreamingResponse(
            queries.receipt_csv(store, actor, plugin),
            media_type="text/csv",
            headers={
                "Content-Disposition": 'attachment; filename="' + plugin.key + '-handover.csv"'
            },
        )

    @app.get("/api/packs/{pack}/operations")
    def ops(pack: str, actor=Depends(who)):
        return queries.operations(store, actor, registry.get(pack))

    @app.get("/api/packs/{pack}/metrics", response_class=PlainTextResponse)
    def metrics(pack: str, actor=Depends(who)):
        actor.require("developer")
        values = queries.operations(store, actor, registry.get(pack))
        rows = ["# TYPE relay_jobs gauge"]
        for key, value in values["stats"].items():
            rows.append('relay_jobs{bucket="' + key + '",pack="' + pack + '"} ' + str(value))
        rows.extend(
            ["# TYPE relay_stream_up gauge", "relay_stream_up " + str(int(values["queue"]))]
        )
        return "\n".join(rows) + "\n"

    interface.install(app)
    app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="desk")
    return app
