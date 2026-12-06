import asyncio
import hashlib
import json

import pytest
from aiohttp import web

from llm_gateway.app import build_app
from llm_gateway.config import parse

WECOOK = "wecook-token"
LEDGER = "ledger-token"


def sha(token):
    return hashlib.sha256(token.encode()).hexdigest()


class FakeOllama:
    """Records what reaches it; answers like Ollama, streaming NDJSON."""

    def __init__(self):
        self.calls = []
        self.delay = 0.0
        self.active = 0
        self.max_active = 0

    def app(self):
        app = web.Application()
        app.router.add_get("/api/version", self.version)
        app.router.add_post("/api/chat", self.chat)
        app.router.add_post("/api/generate", self.chat)
        app.router.add_post("/api/embed", self.embed)
        app.router.add_get("/api/tags", self.tags)
        app.router.add_get("/api/ps", self.tags)
        app.router.add_route("*", "/{tail:.*}", self.anything)
        return app

    async def version(self, request):
        return web.json_response({"version": "0.40.4"})

    async def chat(self, request):
        body = await request.json()
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        self.calls.append(("chat", body))
        try:
            response = web.StreamResponse()
            response.content_type = "application/x-ndjson"
            await response.prepare(request)
            for word in ("Hello", " there"):
                await asyncio.sleep(self.delay / 2)
                await response.write(json.dumps({"message": {"content": word}, "done": False}).encode() + b"\n")
            await response.write(json.dumps({"done": True, "prompt_eval_count": 12, "eval_count": 2}).encode() + b"\n")
            await response.write_eof()
            return response
        finally:
            self.active -= 1

    async def embed(self, request):
        self.calls.append(("embed", await request.json()))
        return web.json_response({"embeddings": [[0.1, 0.2]]})

    async def tags(self, request):
        return web.json_response({"models": [{"name": "qwen3:8b"}, {"name": "qwen2.5vl:7b"}, {"name": "bge-m3"}]})

    async def anything(self, request):
        self.calls.append(("other", request.path))
        return web.json_response({"status": "should never be reached"})


@pytest.fixture
def fake():
    return FakeOllama()


@pytest.fixture
async def gateway(aiohttp_client, aiohttp_server, fake):
    upstream = await aiohttp_server(fake.app())

    async def make(**overrides):
        data = {
            "upstream": str(upstream.make_url("")).rstrip("/"),
            "queue": {"max_concurrent": 1},
            "profiles": {
                "wecook": {
                    "token_sha256": sha(WECOOK), "priority": 1, "models": ["qwen3:8b"],
                    "routes": ["POST /api/chat", "GET /api/ps", "GET /api/tags"],
                    "max_queue": 2, "max_wait_s": 5, "timeout_s": 5,
                    "num_predict_max": 600, "options": {"num_ctx": 8192}, "keep_alive": "10m",
                },
                "ledger-axioma": {
                    "token_sha256": sha(LEDGER), "priority": 2, "models": ["qwen2.5vl:7b"],
                    "routes": ["POST /api/chat", "POST /api/generate", "POST /api/embed"],
                    "max_queue": 5, "max_wait_s": 5, "timeout_s": 5, "max_body_bytes": 2048,
                },
            },
        }
        for key, value in overrides.items():
            data[key] = value
        return await aiohttp_client(build_app(parse(data)))

    return make


def auth(token):
    return {"Authorization": f"Bearer {token}"}
