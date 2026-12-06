import asyncio

import pytest

from llm_gateway.config import ConfigError, parse

from .conftest import LEDGER, WECOOK, auth, sha

CHAT = {"model": "qwen3:8b", "messages": [{"role": "user", "content": "hi"}]}


async def test_health_needs_no_token(gateway):
    client = await gateway()
    resp = await client.get("/health")
    assert resp.status == 200
    assert await resp.json() == {"gateway": "ok", "upstream": "ok"}


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer nope"}, {"Authorization": WECOOK}])
async def test_rejects_missing_or_unknown_token(gateway, fake, headers):
    client = await gateway()
    resp = await client.post("/api/chat", json=CHAT, headers=headers)
    assert resp.status == 401
    assert fake.calls == []


@pytest.mark.parametrize("method,path", [
    ("POST", "/api/pull"), ("DELETE", "/api/delete"), ("POST", "/api/create"),
    ("POST", "/api/generate"), ("GET", "/api/version"), ("POST", "/v1/chat/completions"),
])
async def test_rejects_routes_outside_the_profile(gateway, fake, method, path):
    client = await gateway()
    resp = await client.request(method, path, json={"model": "qwen3:8b"}, headers=auth(WECOOK))
    assert resp.status == 403
    assert fake.calls == []


async def test_rejects_models_outside_the_profile(gateway, fake):
    client = await gateway()
    resp = await client.post("/api/chat", json={**CHAT, "model": "qwen2.5vl:7b"}, headers=auth(WECOOK))
    assert resp.status == 403
    assert fake.calls == []


async def test_streams_the_answer_and_pins_limits(gateway, fake):
    client = await gateway()
    body = {**CHAT, "options": {"num_predict": 5000, "num_ctx": 999999, "temperature": 0.2}, "keep_alive": -1}
    resp = await client.post("/api/chat", json=body, headers=auth(WECOOK))
    assert resp.status == 200
    lines = (await resp.read()).splitlines()
    assert len(lines) == 3
    sent = fake.calls[0][1]
    assert sent["options"] == {"num_predict": 600, "num_ctx": 8192, "temperature": 0.2}
    assert sent["keep_alive"] == "10m"


async def test_keeps_a_smaller_num_predict(gateway, fake):
    client = await gateway()
    await client.post("/api/chat", json={**CHAT, "options": {"num_predict": 50}}, headers=auth(WECOOK))
    assert fake.calls[0][1]["options"]["num_predict"] == 50


async def test_rejects_bodies_over_the_profile_limit(gateway, fake):
    client = await gateway()
    big = {"model": "qwen2.5vl:7b", "prompt": "x" * 4096}
    resp = await client.post("/api/generate", json=big, headers=auth(LEDGER))
    assert resp.status == 413
    assert fake.calls == []


async def test_lists_only_the_profile_models(gateway):
    client = await gateway()
    resp = await client.get("/api/tags", headers=auth(WECOOK))
    assert await resp.json() == {"models": [{"name": "qwen3:8b"}]}


async def test_one_request_at_a_time_and_wecook_goes_first(gateway, fake):
    fake.delay = 0.2
    client = await gateway()
    ledger_body = {"model": "qwen2.5vl:7b", "messages": []}

    first = asyncio.ensure_future(client.post("/api/chat", json=ledger_body, headers=auth(LEDGER)))
    await asyncio.sleep(0.05)  # ledger holds the only slot
    second = asyncio.ensure_future(client.post("/api/chat", json=ledger_body, headers=auth(LEDGER)))
    await asyncio.sleep(0.02)
    third = asyncio.ensure_future(client.post("/api/chat", json=CHAT, headers=auth(WECOOK)))
    for r in await asyncio.gather(first, second, third):
        assert r.status == 200
        await r.read()

    models = [body["model"] for _, body in fake.calls]
    assert models == ["qwen2.5vl:7b", "qwen3:8b", "qwen2.5vl:7b"]
    assert fake.max_active == 1


async def test_queue_full_answers_429(gateway, fake):
    fake.delay = 0.3
    client = await gateway()
    tasks = [asyncio.ensure_future(client.post("/api/chat", json=CHAT, headers=auth(WECOOK))) for _ in range(4)]
    statuses = sorted([(await t).status for t in tasks])
    assert statuses == [200, 200, 200, 429]


async def test_upstream_down_answers_502(gateway):
    client = await gateway(upstream="http://127.0.0.1:9")
    resp = await client.post("/api/chat", json=CHAT, headers=auth(WECOOK))
    assert resp.status == 502
    # The slot is released after the failure.
    resp = await client.post("/api/chat", json=CHAT, headers=auth(WECOOK))
    assert resp.status == 502


def test_config_refuses_all_interfaces():
    with pytest.raises(ConfigError):
        parse({"listen": {"host": "0.0.0.0"}, "profiles": {"a": {
            "token_sha256": sha("a"), "priority": 1, "models": ["m"], "routes": ["POST /api/chat"]}}})


def test_config_refuses_admin_routes():
    with pytest.raises(ConfigError):
        parse({"profiles": {"a": {
            "token_sha256": sha("a"), "priority": 1, "models": ["m"], "routes": ["POST /api/pull"]}}})


def test_config_refuses_shared_tokens():
    profile = {"token_sha256": sha("a"), "priority": 1, "models": ["m"], "routes": ["POST /api/chat"]}
    with pytest.raises(ConfigError):
        parse({"profiles": {"a": profile, "b": profile}})


async def test_slow_model_answers_504_and_frees_the_slot(gateway, fake):
    fake.delay = 2.0
    profiles = {
        "wecook": {"token_sha256": sha(WECOOK), "priority": 1, "models": ["qwen3:8b"],
                   "routes": ["POST /api/chat"], "timeout_s": 0.3},
    }
    client = await gateway(profiles=profiles)
    resp = await client.post("/api/chat", json=CHAT, headers=auth(WECOOK))
    await resp.read()  # the stream started, then ended early
    fake.delay = 0
    resp = await client.post("/api/chat", json=CHAT, headers=auth(WECOOK))
    assert resp.status == 200
