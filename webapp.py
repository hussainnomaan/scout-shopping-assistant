"""Local FastAPI frontend for the real Python LangGraph assistant.

Every /api route except sign-up and log-in takes the user from the session cookie, server-side. No route
accepts a user ID from the browser; another user's thread, job, or memory is reported as not found (404).
Shared deals and price history are the only data visible to every account, and they hold nothing about users.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import getpass
import hmac
import os
from pathlib import Path
import threading
from urllib.parse import urlparse
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, SecretStr, StrictBool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from accounts import SESSION_TTL, AuthError, RateLimited
import scout_tools as tools
from shopping_assistant import (AGENTS, MEMORY_KEYS, AssistantError, MODEL, ROOT, SOURCE_LABELS, NotFoundError,
                                ShoppingService, read_catalog, records)

DEFAULT_DB = ROOT / "data" / "scout.db"
COOKIE = "scout_session"


class Body(BaseModel):
    # Unknown fields are rejected, so a client cannot try to pass user_id.
    model_config = ConfigDict(extra="forbid")


class RunRequest(Body):
    request: str = Field(min_length=1, max_length=2000)
    mode: str = Field(default="shop", pattern=r"^(shop|remember)$")
    engine: str = Field(default="gemini", pattern=r"^(gemini|sample)$")
    use_memory: bool = True
    data_source: str = Field(default="catalog", pattern=r"^(catalog|web|web_demo)$")
    faults: list[str] = Field(default_factory=list, max_length=5)


class ResumeRequest(Body):
    value: StrictBool | dict


class ReviewRequest(Body):
    key: str = Field(pattern="^(" + "|".join(MEMORY_KEYS) + ")$")


class MemoryEdit(Body):
    value: str = Field(min_length=1, max_length=60)


class ForgetRequest(Body):
    confirm: StrictBool


class SignupRequest(Body):
    username: str = Field(min_length=3, max_length=64)
    password: SecretStr = Field(min_length=8, max_length=256)
    display_name: str | None = Field(default=None, max_length=60)
    invite_code: SecretStr | None = Field(default=None, max_length=200)


class Deployment:
    """Settings for a public deployment, read from the environment (all off for the local app).

    SCOUT_INVITE_CODE    sign-up requires this code
    SCOUT_LOCK_SETTINGS  "1": the browser cannot change the server-wide API keys
    SCOUT_SYNC_RUNS      "1": run each step inside its request (serverless has no reliable background threads)
    SCOUT_DAILY_RUNS     live (Gemini or web) searches each account may start per 24 hours
    SCOUT_ALLOWED_HOSTS  extra comma-separated host names; on Vercel *.vercel.app is allowed automatically
    """

    def __init__(self, env=None):
        env = os.environ if env is None else env
        vercel = bool(env.get("VERCEL"))
        flag = lambda name: env.get(name, "1" if vercel else "0") == "1"
        self.invite_code = env.get("SCOUT_INVITE_CODE") or None
        self.lock_settings = flag("SCOUT_LOCK_SETTINGS")
        self.sync_runs = flag("SCOUT_SYNC_RUNS")
        self.daily_runs = int(env.get("SCOUT_DAILY_RUNS") or (25 if vercel else 0))
        self.https = vercel
        self.hosts = ["127.0.0.1", "localhost", "testserver"] + (["*.vercel.app"] if vercel else []) + \
            [h.strip() for h in env.get("SCOUT_ALLOWED_HOSTS", "").split(",") if h.strip()]


class LoginRequest(Body):
    username: str = Field(min_length=1, max_length=64)
    password: SecretStr = Field(min_length=1, max_length=256)


class SearchKeys(Body):
    tavily_key: SecretStr | None = Field(default=None, max_length=500)
    parallel_key: SecretStr | None = Field(default=None, max_length=500)


class ConnectionRequest(Body):
    api_key: SecretStr = Field(min_length=5, max_length=500)
    model: str = Field(default=MODEL, pattern=r"^[a-zA-Z0-9._-]{1,100}$")


def create_app(service=None, deployment=None):
    service = service or ShoppingService()
    deployment = deployment or Deployment()
    accounts = service.accounts
    app = FastAPI(title="Scout · Project 2", docs_url=None, redoc_url=None)
    app.state.service = service
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=deployment.hosts)
    executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="scout")
    jobs, jobs_lock = {}, threading.Lock()

    @app.middleware("http")
    async def local_origin(request: Request, call_next):
        origin = request.headers.get("origin")
        if request.method not in {"GET", "HEAD", "OPTIONS"} and origin:
            parsed = urlparse(origin)
            if parsed.netloc != request.headers.get("host") or parsed.scheme not in {"http", "https"}:
                return JSONResponse({"detail": "Only this local app may submit requests."}, status_code=403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: https:; connect-src 'self'; font-src 'self'; frame-ancestors 'none'; form-action 'self'"
        return response

    @app.exception_handler(AssistantError)
    async def model_error(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=400)

    @app.exception_handler(NotFoundError)
    async def not_found(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @app.exception_handler(ValueError)
    async def invalid_request(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=400)

    # --- sessions
    def session_user(request: Request):
        return accounts.user_for_session(request.cookies.get(COOKIE))

    def current_user(request: Request):
        user = session_user(request)
        if user is None:
            raise HTTPException(401, "Log in to continue.")
        return user

    def start_session(request: Request, response: Response, user):
        https = deployment.https or request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
        response.set_cookie(COOKIE, accounts.create_session(user["id"]), max_age=int(SESSION_TTL.total_seconds()),
                            httponly=True, samesite="strict", secure=https, path="/")
        return user

    def client_key(request: Request):
        return request.client.host if request.client else "local"

    @app.get("/api/auth/config")
    def auth_config():
        return {"invite_required": bool(deployment.invite_code)}

    @app.post("/api/auth/signup")
    def signup(data: SignupRequest, request: Request, response: Response):
        if deployment.invite_code:
            given = data.invite_code.get_secret_value() if data.invite_code else ""
            if not hmac.compare_digest(given.encode(), deployment.invite_code.encode()):
                raise HTTPException(403, "That invite code is not valid.")
        try:
            user = accounts.signup(data.username, data.password.get_secret_value(), data.display_name)
        except AuthError as exc:
            raise HTTPException(400, str(exc)) from None
        return {"user": start_session(request, response, user)}

    @app.post("/api/auth/login")
    def login(data: LoginRequest, request: Request, response: Response):
        try:
            user = accounts.authenticate(data.username, data.password.get_secret_value(), client_key(request))
        except RateLimited as exc:
            raise HTTPException(429, str(exc), headers={"Retry-After": str(exc.retry_after)}) from None
        except AuthError as exc:
            raise HTTPException(401, str(exc)) from None
        return {"user": start_session(request, response, user)}

    @app.post("/api/auth/logout")
    def logout(request: Request, response: Response):
        accounts.end_session(request.cookies.get(COOKIE))
        response.delete_cookie(COOKIE, path="/", httponly=True, samesite="strict")
        return {"ok": True}

    @app.get("/api/auth/me")
    def me(user=Depends(current_user)):
        return {"user": user}

    # --- background runs, owned by the account that started them
    def submit(user_id, thread_id, task):
        if deployment.sync_runs:  # serverless: finish inside this request and return the result directly
            try:
                return {"job_id": None, "thread_id": thread_id, "state": "complete", "result": task()}
            except (AssistantError, ValueError) as exc:
                return {"job_id": None, "thread_id": thread_id, "state": "error", "error": str(exc)}
            except Exception:
                return {"job_id": None, "thread_id": thread_id, "state": "error",
                        "error": "The workflow could not finish. No unapproved action was taken."}
        with jobs_lock:
            if len(jobs) >= 250:
                raise HTTPException(429, "This demo has reached its run limit. Restart the server to reset job tracking.")
            job_id = uuid4().hex
            jobs[job_id] = {"state": "running", "user_id": user_id, "thread_id": thread_id}
        def work():
            try:
                result = task()
                with jobs_lock:
                    jobs[job_id].update(state="complete", result=result)
            except (AssistantError, ValueError) as exc:
                with jobs_lock:
                    jobs[job_id].update(state="error", error=str(exc))
            except Exception:
                with jobs_lock:
                    jobs[job_id].update(state="error", error="The workflow could not finish. No unapproved action was taken.")
        executor.submit(work)
        return {"job_id": job_id, "thread_id": thread_id}

    @app.get("/api/meta")
    def meta(user=Depends(current_user)):
        rows = read_catalog(service.catalog_path)
        persistent = bool(service.db_path)
        return {"connected": bool(service.key), "model": service.model, "catalog_offers": len(rows),
                "products": len({r["product_id"] for r in rows}), "retailers": len({r["retailer"] for r in rows}),
                "data_sources": SOURCE_LABELS, "search": service.search_status(), "faults": sorted(tools.FAULTS),
                "persistent": persistent, "agents": AGENTS, "settings_locked": deployment.lock_settings,
                "memory_backend": "PostgresStore" if service.db_path == "postgres" else "SqliteStore" if persistent else "InMemoryStore",
                "checkpoint_backend": "PostgresSaver" if service.db_path == "postgres" else "SqliteSaver" if persistent else "InMemorySaver"}

    # Gemini and search keys are server-wide (environment or Settings), never per user, never sent back.
    def unlocked():
        if deployment.lock_settings:
            raise HTTPException(403, "API keys are set by the server administrator on this deployment.")

    @app.post("/api/settings")
    def settings(data: ConnectionRequest, user=Depends(current_user)):
        unlocked()
        service.connect(data.api_key.get_secret_value(), data.model)
        return {"connected": True, "model": service.model}

    @app.post("/api/search-settings")
    def search_settings(data: SearchKeys, user=Depends(current_user)):
        unlocked()
        service.set_search_keys(data.tavily_key.get_secret_value() if data.tavily_key else None,
                                data.parallel_key.get_secret_value() if data.parallel_key else None)
        return {"search": service.search_status()}

    @app.get("/api/threads")
    def threads(user=Depends(current_user)):
        with service.lock:
            return {"threads": service.threads_for(user["id"])}

    @app.get("/api/deals")
    def deals(user=Depends(current_user)):
        with service.lock:
            history = [item.value for item in service.store.search(("shared", "price_history"), limit=1000)]
            return {"deals": service.deals(), "price_observations": len(history),
                    "tracked_products": len({(h["product_id"], h["condition"]) for h in history}),
                    "namespace": ["shared", "deals"]}

    @app.get("/api/catalog")
    def catalog(user=Depends(current_user)):
        return {"offers": read_catalog(service.catalog_path), "source": "headphones.csv", "simulated": True}

    @app.get("/api/architecture")
    def architecture(user=Depends(current_user)):
        return service.architecture()

    # --- private memory
    def memory_payload(user_id):
        return {"records": records(service.store, user_id, history=True), "namespace": ["users", user_id, "shopping"]}

    @app.get("/api/memories")
    def memories(user=Depends(current_user)):
        with service.lock:
            return memory_payload(user["id"])

    @app.post("/api/memories/forget")
    def forget(data: ForgetRequest, user=Depends(current_user)):
        if not data.confirm:
            raise HTTPException(400, "Confirm to forget every preference.")
        removed = service.forget_all(user["id"])
        return {**memory_payload(user["id"]), "removed": removed}

    @app.post("/api/memories/{memory_id}/undo")
    def undo(memory_id: str, user=Depends(current_user)):
        service.undo_memory(user["id"], memory_id)
        return memory_payload(user["id"])

    @app.post("/api/memories/{memory_id}/edit")
    def edit(memory_id: str, data: MemoryEdit, user=Depends(current_user)):
        service.edit_memory(user["id"], memory_id, data.value)
        return memory_payload(user["id"])

    @app.delete("/api/memories/{memory_id}")
    def delete(memory_id: str, user=Depends(current_user)):
        service.delete_memory(user["id"], memory_id)
        return memory_payload(user["id"])

    # --- runs
    @app.post("/api/runs")
    def run(data: RunRequest, user=Depends(current_user)):
        # Fail before scheduling if no live credentials are configured.
        service.brain(data.engine)
        if data.mode == "shop":
            service.check_source(data.data_source, data.faults)
            live = data.engine == "gemini" or data.data_source == "web"
            if live and deployment.daily_runs:
                since = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(timespec="seconds")
                if service.threads.count_since(user["id"], since) >= deployment.daily_runs:
                    raise HTTPException(429, f"This account has used its {deployment.daily_runs} live searches for today. "
                                             "The sample engine with the web demo still works.")
        thread_id = uuid4().hex
        return submit(user["id"], thread_id, lambda: service.start(user["id"], **data.model_dump(), thread_id=thread_id))

    @app.get("/api/jobs/{job_id}")
    def job(job_id: str, user=Depends(current_user)):
        with jobs_lock:
            value = dict(jobs.get(job_id, {}))
        if not value or value["user_id"] != user["id"]:
            raise HTTPException(404, "Run not found.")
        if value["state"] == "running" and service.owners.get(value["thread_id"]) == user["id"]:
            value["result"] = service.snapshot(user["id"], value["thread_id"])
        value.pop("user_id")
        return value

    @app.post("/api/runs/{thread_id}/resume")
    def resume(thread_id: str, data: ResumeRequest, user=Depends(current_user)):
        service.snapshot(user["id"], thread_id)
        return submit(user["id"], thread_id, lambda: service.resume(user["id"], thread_id, data.value))

    @app.post("/api/runs/{thread_id}/share")
    def share(thread_id: str, user=Depends(current_user)):
        service.snapshot(user["id"], thread_id)
        new_thread = uuid4().hex
        return submit(user["id"], new_thread, lambda: service.share(user["id"], thread_id, new_thread))

    @app.post("/api/runs/{thread_id}/review-preference")
    def review_preference(thread_id: str, data: ReviewRequest, user=Depends(current_user)):
        source = service.snapshot(user["id"], thread_id)
        if not any(u["key"] == data.key and u["action"] == "needs_approval" for u in source.get("memory_updates") or []):
            raise HTTPException(404, "No preference from that search is waiting for review.")
        new_thread = uuid4().hex
        return submit(user["id"], new_thread, lambda: service.review_preference(user["id"], thread_id, data.key, new_thread))

    @app.get("/api/runs/{thread_id}")
    def inspect(thread_id: str, user=Depends(current_user)):
        return service.snapshot(user["id"], thread_id)

    @app.get("/api/runs/{thread_id}/trace")
    def run_trace(thread_id: str, user=Depends(current_user)):
        return service.trace_for(user["id"], thread_id)

    # --- pages
    @app.get("/")
    def index(request: Request):
        if session_user(request) is None:
            return RedirectResponse("/login", status_code=303)
        return FileResponse(ROOT / "static" / "index.html")

    @app.get("/login")
    @app.get("/signup")
    def auth_page(request: Request):
        if session_user(request) is not None:
            return RedirectResponse("/", status_code=303)
        return FileResponse(ROOT / "static" / "login.html")

    app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
    return app


if __name__ == "__main__":
    import uvicorn
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--prompt-key", action="store_true", help="Read a key without terminal echo; held only in server memory")
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--db", default=str(DEFAULT_DB), help="SQLite file for accounts, memory, shared deals, and checkpoints")
    parser.add_argument("--memory-only", action="store_true", help="Keep everything in memory; clears on restart")
    args = parser.parse_args()
    key = os.getenv("GOOGLE_API_KEY") or (getpass.getpass("Google API key (hidden): ") if args.prompt_key else None)
    service = ShoppingService(key, args.model, db_path=None if args.memory_only else args.db)
    print(f"Scout local webapp: http://127.0.0.1:{args.port}")
    print("Storage: " + ("in memory (clears on restart)" if args.memory_only else f"SQLite at {args.db}"))
    uvicorn.run(create_app(service), host="127.0.0.1", port=args.port, log_level="warning")
