"""The gateway's HTTP application."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import time
from typing import Any, Dict, Optional

from aiohttp import ClientError, ClientSession, ClientTimeout, web

from .config import GENERATION_ROUTES, MODEL_ROUTES, Config, Profile
from .queue import PriorityGate, QueueFull

request_log = logging.getLogger("llm_gateway.requests")
log = logging.getLogger("llm_gateway")

CONFIG = web.AppKey("config", Config)
GATE = web.AppKey("gate", PriorityGate)
UPSTREAM = web.AppKey("upstream", ClientSession)

# Tail of a streamed answer kept to read Ollama's token counts from the last line.
TAIL_BYTES = 4096


def _error(status: int, message: str, headers: Optional[Dict[str, str]] = None) -> web.Response:
    return web.json_response({"error": message}, status=status, headers=headers)


def _profile_for(config: Config, request: web.Request) -> Optional[Profile]:
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return None
    digest = hashlib.sha256(header[7:].strip().encode()).hexdigest()
    found = None
    for profile in config.profiles:
        # Compare against every profile so timing does not reveal which one matched.
        if hmac.compare_digest(digest, profile.token_sha256):
            found = profile
    return found


def _apply_limits(profile: Profile, route: str, body: Dict[str, Any]) -> None:
    """Pins the profile's options and caps the output length, whatever the client asked for."""
    options = dict(body.get("options") or {})
    options.update(profile.options)
    if route in GENERATION_ROUTES and profile.num_predict_max is not None:
        asked = options.get("num_predict")
        if not isinstance(asked, int) or asked < 0 or asked > profile.num_predict_max:
            options["num_predict"] = profile.num_predict_max
    if options:
        body["options"] = options
    if profile.keep_alive is not None:
        body["keep_alive"] = profile.keep_alive


def _token_counts(tail: bytes) -> Dict[str, Any]:
    for line in reversed(tail.splitlines()):
        try:
            data = json.loads(line)
        except ValueError:
            continue
        if isinstance(data, dict):
            return {k: data[k] for k in ("prompt_eval_count", "eval_count") if k in data}
    return {}


async def health(request: web.Request) -> web.Response:
    config = request.app[CONFIG]
    try:
        async with request.app[UPSTREAM].get(
            f"{config.upstream}/api/version", timeout=ClientTimeout(total=3)
        ) as resp:
            upstream = "ok" if resp.status == 200 else f"status {resp.status}"
    except Exception as exc:  # noqa: BLE001 (any failure means "down")
        upstream = f"down: {type(exc).__name__}"
    status = 200 if upstream == "ok" else 503
    return web.json_response({"gateway": "ok", "upstream": upstream}, status=status)


async def proxy(request: web.Request) -> web.StreamResponse:
    config = request.app[CONFIG]
    route = f"{request.method} {request.path}"
    entry: Dict[str, Any] = {"route": route, "profile": None, "model": None}
    started = time.monotonic()
    try:
        response = await _handle(request, config, route, entry)
    except Exception:
        entry["status"] = 500
        log.exception("unexpected error on %s", route)
        response = _error(500, "gateway error")
    entry["total_ms"] = round((time.monotonic() - started) * 1000)
    entry.setdefault("status", response.status)
    request_log.info(json.dumps(entry, sort_keys=True))
    return response


async def _handle(
    request: web.Request, config: Config, route: str, entry: Dict[str, Any]
) -> web.StreamResponse:
    profile = _profile_for(config, request)
    if profile is None:
        return _error(401, "missing or unknown token")
    entry["profile"] = profile.name
    if route not in profile.routes:
        return _error(403, f"route not allowed for this token: {route}")

    body: Optional[Dict[str, Any]] = None
    if request.method == "POST":
        if request.content_length is not None and request.content_length > profile.max_body_bytes:
            return _error(413, "request body too large")
        try:
            raw = await request.read()
        except web.HTTPRequestEntityTooLarge:
            return _error(413, "request body too large")
        if len(raw) > profile.max_body_bytes:
            return _error(413, "request body too large")
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            return _error(400, "body must be JSON")
        if not isinstance(body, dict):
            return _error(400, "body must be a JSON object")
    if route in MODEL_ROUTES:
        assert body is not None
        entry["model"] = body.get("model")
        if body.get("model") not in profile.models:
            return _error(403, f"model not allowed for this token: {body.get('model')}")
        _apply_limits(profile, route, body)

    gate = request.app[GATE]
    queued = time.monotonic()
    try:
        await gate.acquire(profile.name, profile.priority, profile.max_queue, profile.max_wait_s)
    except QueueFull:
        return _error(429, "queue full, try again shortly", {"Retry-After": "5"})
    except asyncio.TimeoutError:
        return _error(503, "busy, try again shortly", {"Retry-After": "10"})
    entry["queue_ms"] = round((time.monotonic() - queued) * 1000)
    try:
        return await _forward(request, config, profile, route, body, entry)
    finally:
        gate.release()


async def _forward(
    request: web.Request,
    config: Config,
    profile: Profile,
    route: str,
    body: Optional[Dict[str, Any]],
    entry: Dict[str, Any],
) -> web.StreamResponse:
    session = request.app[UPSTREAM]
    url = f"{config.upstream}{request.path}"
    kwargs: Dict[str, Any] = {"timeout": ClientTimeout(total=profile.timeout_s, sock_connect=3)}
    if body is not None:
        kwargs["json"] = body
    response: Optional[web.StreamResponse] = None
    try:
        async with session.request(request.method, url, **kwargs) as upstream:
            if route in ("GET /api/tags", "GET /api/ps"):
                return await _filtered_models(upstream, profile)
            response = web.StreamResponse(status=upstream.status)
            response.content_type = upstream.content_type
            await response.prepare(request)
            tail = b""
            sent = 0
            async for chunk in upstream.content.iter_any():
                await response.write(chunk)
                sent += len(chunk)
                tail = (tail + chunk)[-TAIL_BYTES:]
            await response.write_eof()
            entry["bytes_out"] = sent
            entry.update(_token_counts(tail))
            return response
    except asyncio.TimeoutError:
        entry["error"] = "timeout"
        entry["status"] = 504
        if response is not None and response.prepared:
            return response  # headers already sent: the client sees the stream end early
        return _error(504, "the model did not answer in time")
    except (OSError, ClientError) as exc:
        entry["error"] = type(exc).__name__
        if response is not None and response.prepared:
            return response
        return _error(502, "the model server is not reachable")


async def _filtered_models(upstream, profile: Profile) -> web.Response:
    """Lists only the models this token may use."""
    data = await upstream.json()
    if isinstance(data, dict) and isinstance(data.get("models"), list):
        data["models"] = [
            m for m in data["models"]
            if isinstance(m, dict) and (m.get("name") in profile.models or m.get("model") in profile.models)
        ]
    return web.json_response(data, status=upstream.status)


async def _session_ctx(app: web.Application):
    app[UPSTREAM] = ClientSession()
    yield
    await app[UPSTREAM].close()


def build_app(config: Config) -> web.Application:
    app = web.Application(client_max_size=max(p.max_body_bytes for p in config.profiles) + 1)
    app[CONFIG] = config
    app[GATE] = PriorityGate(config.max_concurrent)
    app.cleanup_ctx.append(_session_ctx)
    app.router.add_get("/health", health)
    app.router.add_route("*", "/{tail:.*}", proxy)
    return app
