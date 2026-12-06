"""Gateway configuration, loaded from a JSON file (no extra dependency)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

# Routes a profile may be granted. Anything else (pull, push, create, copy, delete, show...) is never
# reachable through the gateway: models are managed with sudo on the Mac itself.
KNOWN_ROUTES = {
    "POST /api/chat",
    "POST /api/generate",
    "POST /api/embed",
    "GET /api/ps",
    "GET /api/tags",
}
# Routes whose body names a model that must be on the profile's list.
MODEL_ROUTES = {"POST /api/chat", "POST /api/generate", "POST /api/embed"}
# Routes that generate text, where the profile's output cap applies.
GENERATION_ROUTES = {"POST /api/chat", "POST /api/generate"}


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Profile:
    name: str
    token_sha256: str
    priority: int
    models: Tuple[str, ...]
    routes: Tuple[str, ...]
    max_queue: int = 2
    max_wait_s: float = 60.0
    timeout_s: float = 120.0
    max_body_bytes: int = 1_048_576
    num_predict_max: Optional[int] = None
    options: Dict[str, Any] = field(default_factory=dict)
    keep_alive: Optional[str] = None


@dataclass(frozen=True)
class Config:
    listen_host: str
    listen_port: int
    upstream: str
    max_concurrent: int
    log_file: Optional[str]
    log_days: int
    profiles: Tuple[Profile, ...]


def _require(data: Dict[str, Any], key: str, where: str) -> Any:
    if key not in data:
        raise ConfigError(f"{where}: missing '{key}'")
    return data[key]


def _profile(name: str, data: Dict[str, Any]) -> Profile:
    where = f"profile '{name}'"
    token = str(_require(data, "token_sha256", where)).lower()
    if len(token) != 64 or any(c not in "0123456789abcdef" for c in token):
        raise ConfigError(f"{where}: token_sha256 must be 64 hex characters")
    routes: List[str] = list(_require(data, "routes", where))
    unknown = [r for r in routes if r not in KNOWN_ROUTES]
    if unknown:
        raise ConfigError(f"{where}: unknown routes {unknown}; allowed: {sorted(KNOWN_ROUTES)}")
    models = list(_require(data, "models", where))
    if not models or not all(isinstance(m, str) and m for m in models):
        raise ConfigError(f"{where}: models must be a non-empty list of names")
    options = data.get("options", {})
    if not isinstance(options, dict):
        raise ConfigError(f"{where}: options must be an object")
    return Profile(
        name=name,
        token_sha256=token,
        priority=int(_require(data, "priority", where)),
        models=tuple(models),
        routes=tuple(routes),
        max_queue=int(data.get("max_queue", 2)),
        max_wait_s=float(data.get("max_wait_s", 60)),
        timeout_s=float(data.get("timeout_s", 120)),
        max_body_bytes=int(data.get("max_body_bytes", 1_048_576)),
        num_predict_max=data.get("num_predict_max"),
        options=options,
        keep_alive=data.get("keep_alive"),
    )


def parse(data: Dict[str, Any]) -> Config:
    listen = data.get("listen", {})
    host = listen.get("host", "127.0.0.1")
    if host in ("0.0.0.0", "::", ""):
        raise ConfigError("listen.host must be a specific address, never all interfaces")
    profiles_data = _require(data, "profiles", "config")
    if not isinstance(profiles_data, dict) or not profiles_data:
        raise ConfigError("config: profiles must be a non-empty object")
    profiles = tuple(_profile(name, p) for name, p in profiles_data.items())
    tokens = [p.token_sha256 for p in profiles]
    if len(set(tokens)) != len(tokens):
        raise ConfigError("two profiles share the same token")
    queue = data.get("queue", {})
    log = data.get("log", {})
    return Config(
        listen_host=host,
        listen_port=int(listen.get("port", 11435)),
        upstream=str(data.get("upstream", "http://127.0.0.1:11434")).rstrip("/"),
        max_concurrent=int(queue.get("max_concurrent", 1)),
        log_file=log.get("file"),
        log_days=int(log.get("days", 30)),
        profiles=profiles,
    )


def load(path: str) -> Config:
    with open(path, encoding="utf-8") as f:
        return parse(json.load(f))
