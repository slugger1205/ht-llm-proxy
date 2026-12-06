# gateway: the LLM proxy

Step 3 and 4 of the [rollout plan](../docs/plan.md). A small aiohttp service that is the only
client of Ollama. Every project calls it with its own token.

## What it does
| Check | Result when it fails |
| --- | --- |
| `Authorization: Bearer <token>` matches a profile (only SHA-256 hashes are stored) | 401 |
| Route is on the profile's list (`POST /api/chat`, `/api/generate`, `/api/embed`, `GET /api/ps`, `/api/tags`). Pull, create, copy, delete and the rest are never reachable | 403 |
| `model` is on the profile's list | 403 |
| Body within the profile's `max_body_bytes` | 413 |
| Room in the profile's queue (`max_queue` waiters) | 429, `Retry-After: 5` |
| A slot frees up within `max_wait_s` | 503, `Retry-After: 10` |
| Ollama answers within `timeout_s` | 504 (or the stream ends early) |
| Ollama is reachable | 502 |

On every request it also:
- caps `options.num_predict` at `num_predict_max` and pins the profile's `options` (e.g. `num_ctx`) and `keep_alive`;
- sends one request at a time to Ollama (`queue.max_concurrent`), the lowest `priority` number first,
  then by arrival; an answer in progress is never cut;
- streams the answer through as it comes;
- writes one JSON line to `requests.log`: profile, route, model, status, queue and total time,
  bytes, Ollama's token counts. Never the prompt or the answer. Rotated daily, 30 days kept.

`GET /health` needs no token and says whether the gateway and Ollama answer.
`/api/tags` and `/api/ps` only list the models the token may use.

## Install on the Mac mini
Needs Python 3.11 or later (Homebrew `python@3.13`). Run from the clone:
```sh
cd /Volumes/SSD/ht-llm-proxy
sudo gateway/deploy/install.sh
```
It creates the hidden user `_llmgate`, installs to `/usr/local/llm-gateway` (code, venv, config,
logs) and starts the LaunchDaemon `com.harada.llm-gateway` on `127.0.0.1:11435`. On the first install
it prints a new token for each profile, once: copy each into its project's `.env`.
Running it again updates the code and keeps the config and tokens.

Why the internal disk and not `/Volumes/SSD`: macOS protects external volumes from background
services, so the gateway would need Full Disk Access for a general-purpose Python. The install is
about 30 MB; the clone stays on the SSD.

Port `11434` stays open as today. Closing it is the pf step of the plan, after the clients use the gateway.

## Operate
```sh
curl -s http://127.0.0.1:11435/health
tail -f /usr/local/llm-gateway/logs/requests.log
sudo /usr/local/llm-gateway/bin/llm-gateway-token wecook     # new token; the old one stops working
sudo launchctl kickstart -k system/com.harada.llm-gateway    # restart after editing config.json
```
A client call, from a container:
```sh
curl -s http://192.168.127.254:11435/api/chat -H "Authorization: Bearer $LLM_API_TOKEN" \
  -d '{"model":"qwen3:8b","messages":[{"role":"user","content":"hi"}],"think":false}'
```

## Undo
```sh
sudo gateway/deploy/uninstall.sh           # keeps config.json and logs
sudo gateway/deploy/uninstall.sh --purge   # removes everything
```

## Configuration
`/usr/local/llm-gateway/config.json`, created from [config.example.json](config.example.json):

| Key | Meaning |
| --- | --- |
| `listen.host`, `listen.port` | `127.0.0.1`, `11435`. All interfaces (`0.0.0.0`) is refused |
| `upstream` | Ollama, `http://127.0.0.1:11434` |
| `queue.max_concurrent` | Requests sent to Ollama at once; keep 1 while `OLLAMA_NUM_PARALLEL=1` |
| `log.file`, `log.days` | Request log and how many days to keep |
| `profiles.<name>.priority` | Lower goes first (wecook 1, Ledger Axioma 2) |
| `models`, `routes` | What the token may use |
| `max_queue`, `max_wait_s`, `timeout_s`, `max_body_bytes` | Limits above |
| `num_predict_max`, `options`, `keep_alive` | Forced on every generation |

The Ledger Axioma profile allows `qwen2.5vl:7b` as a placeholder until its models are chosen.

## Develop
```sh
cd gateway
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```
Tests run the gateway against a fake Ollama: tokens, routes, models, body size, forced options,
streaming, priority order, one request at a time, queue full, timeout and Ollama down.
