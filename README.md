# ht-llm-proxy

Single gateway to Ollama on the Harada Technologies Mac mini. Every project that uses the local LLM
goes through it with its own token, and nothing talks to Ollama directly.

**Status (2026-12-06):** the VM rule runs in log mode and the gateway is installed on the Mac mini.
The pf rule ([pf-rule/](pf-rule/README.md)) is next.

## Why
On 2026-12-06, a test from inside a Podman container showed that `192.168.127.254` (the gvproxy
gateway) leads to the Mac's `127.0.0.1`. So any container can reach:
- Ollama on `11434`, with no authentication, including the routes that pull and delete models;
- the vfkit API on `61204`, which controls the Podman VM;
- other local services (Guacamole, cloudflared metrics, Tailscale, the VM's SSH).

## What this repository will contain
| Part | What it does |
| --- | --- |
| `llm-gateway` | Proxy on `127.0.0.1:11435`: per-project token, allowed routes and models, priority queue, streaming, logs without content |
| Podman VM rule | nftables rule that blocks containers from `192.168.127.254`, except port `11435`. Starts in log-only mode |
| macOS pf rule | Only the proxy (`_llmgate`) and `root` can reach port `11434` |
| Scripts | Install and undo scripts for each part. Michael runs the ones that need `sudo` |

## Projects served
| Project | Priority | How it connects |
| --- | --- | --- |
| wecook (chat) | 1 | Container, `http://192.168.127.254:11435` |
| Ledger Axioma (includes the receipt reader) | 2 | Container, `http://192.168.127.254:11435` |
| Administration | no queue | `sudo` on the Mac itself |

## Documents
- [Rollout plan](docs/plan.md)
- [Gateway](gateway/README.md)
- [VM rule](vm-rule/README.md)
- [pf rule](pf-rule/README.md)
