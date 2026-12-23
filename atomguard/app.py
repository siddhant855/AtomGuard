"""Local API and same-origin web application. Run via python run.py."""

import json
import os
from contextlib import asynccontextmanager
from collections import OrderedDict
from threading import Lock
from uuid import uuid4
from typing import Literal
from urllib.parse import urlsplit

from dotenv import load_dotenv
from fastapi import FastAPI, Request, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import providers
from .detect import POLICIES, analyze, retrieve
from .replay import build_patch, run_suite, intercept, Scenario
from .store import ROOT, Store
from .trace import normalize

BASE = ROOT.parent
load_dotenv(BASE / ".env")


class Selection(BaseModel):
    issue: int = Field(default=0, ge=0)
    engine: Literal["local", "model"] = "local"


class CallId(BaseModel):
    call_id: str = Field(max_length=100)


class Candidate(BaseModel):
    issue: int = Field(default=0, ge=0)
    prompt: str = Field(min_length=1, max_length=800)
    reply: str = Field(min_length=1, max_length=400)
    draft_id: str | None = None


class BookingTrial(BaseModel):
    status: int = Field(ge=100, le=599)
    booking_id: str = Field(default="", max_length=80)
    proposed: str = Field(min_length=1, max_length=400)
    replacement: str = Field(min_length=1, max_length=400)


class Voice(BaseModel):
    text: str = Field(min_length=1, max_length=400)


def describe(t):
    return dict(
        id=t.id,
        external_id=t.external_id,
        title=t.title,
        source=t.source,
        agent=t.agent,
        duration=t.duration,
        findings=analyze(t),
    )


def create_app(database=None):
    @asynccontextmanager
    async def lifespan(app):
        app.state.store = Store(
            database
            or os.getenv("ATOMGUARD_DB")
            or BASE / "state" / "atomguard.sqlite3"
        )
        yield

    app = FastAPI(
        title="AtomGuard",
        version="1.0.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
    )
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["localhost", "127.0.0.1", "testserver", "[::1]"],
    )

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            origin = request.headers.get("origin")
            if origin and urlsplit(origin).netloc != request.headers.get("host"):
                return JSONResponse(
                    {"detail": "Cross-origin writes are disabled."}, 403
                )
            if (
                request.method == "POST"
                and request.headers.get("content-type", "").split(";")[0]
                != "application/json"
            ):
                return JSONResponse({"detail": "Send JSON."}, 415)
            if (
                int(request.headers.get("content-length", 0)) > 1024 * 1024
                or len(await request.body()) > 1024 * 1024
            ):
                return JSONResponse(
                    {"detail": "Use a single conversation under 1 MB."}, 413
                )
        r = await call_next(request)
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["X-Frame-Options"] = "DENY"
        r.headers["Referrer-Policy"] = "no-referrer"
        r.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; media-src 'self' blob:; img-src 'self' data:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
        )
        if request.url.path.startswith("/api/"):
            r.headers["Cache-Control"] = "no-store"
        return r

    @app.exception_handler(RequestValidationError)
    async def body_error(request, exc):
        return JSONResponse(
            {"detail": "Check the request format and required fields."}, 422
        )

    @app.exception_handler(ValueError)
    async def invalid(request, exc):
        return JSONResponse({"detail": str(exc)[:240]}, 422)

    @app.exception_handler(KeyError)
    async def missing(request, exc):
        return JSONResponse({"detail": "Call or run not found."}, 404)

    @app.exception_handler(providers.UpstreamError)
    async def upstream(request, exc):
        return JSONResponse({"detail": str(exc)}, 502)

    def select(key, issue):
        trace = app.state.store.call(key)
        flags = analyze(trace)
        if issue >= len(flags):
            raise ValueError("Select an existing finding for this call.")
        return trace, flags[issue]

    # Keep only small validated model drafts in-process. Never trust client attribution.

    drafts = OrderedDict()
    lock = Lock()

    def candidate(key, body):
        trace, flag = select(key, body.issue)
        patch = build_patch(trace, flag)
        with lock:
            known = drafts.get(body.draft_id)
        if body.draft_id and (not known or known[:2] != (key, body.issue)):
            raise ValueError("Model draft expired. Generate a new repair.")
        if known:
            patch = known[2].copy()
        if not body.prompt.strip() or not body.reply.strip():
            raise ValueError("The instruction and spoken reply cannot be blank.")
        if body.reply != patch["reply"] or body.prompt != patch["prompt"]:
            patch.update(
                prompt=body.prompt.strip(), reply=body.reply.strip(), engine="edited"
            )
        return trace, flag, patch

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.get("/api/config")
    def config():
        return dict(**providers.settings(), policies=list(POLICIES.values()))

    @app.get("/api/calls")
    def calls():
        return [describe(t) for t in app.state.store.calls()]

    @app.get("/api/calls/{key}")
    def call(key: str):
        t = app.state.store.call(key)
        return dict(
            **t.model_dump(),
            findings=analyze(t),
            retrieved=[p["id"] for p in retrieve(t)],
        )

    @app.post("/api/import", status_code=201)
    def upload(payload: dict):
        t = normalize(payload)
        app.state.store.add(t)
        return describe(t)

    @app.post("/api/atoms", status_code=201)
    def atoms(body: CallId):
        t = providers.fetch_call(body.call_id.strip())
        app.state.store.add(t)
        return describe(t)

    @app.delete("/api/calls/{key}", status_code=204)
    def remove(key: str):
        app.state.store.delete(key)
        with lock:
            for uid in list(drafts):
                if drafts[uid][0] == key:
                    del drafts[uid]
        return Response(status_code=204)

    @app.post("/api/calls/{key}/repair")
    def repair(key: str, body: Selection):
        t, f = select(key, body.issue)
        if body.engine == "local":
            return build_patch(t, f)
        patch = providers.suggest(t, f)
        token = uuid4().hex
        with lock:
            if len(drafts) >= 128:
                drafts.popitem(last=False)
            drafts[token] = (key, body.issue, patch)
        return dict(**patch, draft_id=token)

    @app.post("/api/calls/{key}/runs")
    def run(key: str, body: Candidate):
        t, f, p = candidate(key, body)
        return app.state.store.save(t, f, p, run_suite(t, f, p))

    @app.post("/api/calls/{key}/compare")
    def compare(key: str, body: Candidate):
        t, f, p = candidate(key, body)
        return providers.paired_replay(t, f, p)

    @app.post("/api/trial")
    def trial(body: BookingTrial):
        if not body.proposed.strip() or not body.replacement.strip():
            raise ValueError("Both replies must be non-empty.")
        case = Scenario(
            "Custom booking",
            "",
            body.proposed,
            body.status,
            200 <= body.status < 300,
            body.booking_id.strip(),
        )
        reply = intercept("booking", case, body.replacement)
        return {"text": reply, "changed": reply != body.proposed}

    @app.get("/api/runs")
    def history():
        return app.state.store.runs()

    @app.post("/api/voice")
    def voice(body: Voice):
        return Response(providers.synthesize(body.text), media_type="audio/mpeg")

    @app.get("/api/calls/{key}/export")
    def export(key: str):
        t = app.state.store.call(key)
        bundle = dict(
            format="atomguard/1",
            trace=t.model_dump(),
            findings=analyze(t),
            policies=list(POLICIES.values()),
            runs=app.state.store.runs(key),
        )
        return Response(
            json.dumps(bundle, indent=2, ensure_ascii=False),
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="atomguard-{t.id[:12]}.json"'
            },
        )

    @app.get("/api/example")
    def example():
        return FileResponse(BASE / "examples" / "atoms-call.json")

    app.mount("/audio", StaticFiles(directory=ROOT / "audio"), name="audio")
    if (ROOT / "static" / "index.html").exists():
        app.mount("/", StaticFiles(directory=ROOT / "static", html=True), name="static")
    else:

        @app.get("/")
        def instructions():
            raise HTTPException(503, "Build the UI first using python run.py")

    return app


app = create_app()
