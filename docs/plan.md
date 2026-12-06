# Rollout plan

Version of 2026-12-06.

## Decisions (Michael, 2026-12-06)
- Ollama is Mac mini infrastructure and serves several projects (today: wecook and Ledger Axioma).
- Every client goes through the proxy, including processes running directly on macOS.
- The wecook chat has priority over other projects until there are more resources.
- The Podman VM rule comes before the proxy, because it closes vfkit and Ollama right away.
- The code lives in this repository, separate from wecook-plataforma.

## Constraints
- Ollama does not change: LaunchDaemon `com.ollama.server`, `127.0.0.1:11434`, `NUM_PARALLEL=1`,
  `MAX_LOADED_MODELS=1`. Never open the Ollama app.
- Never listen on `0.0.0.0` and never route the LLM through the Cloudflare tunnel.
- Other machines, when needed, only over Tailscale.
- Nothing is installed, changed or restarted on the Mac mini without Michael's ok. New models too.

## Services on 127.0.0.1 on the Mac (lsof, 2026-12-06)
| Port | Process | Risk with container access |
| --- | --- | --- |
| 61204 | vfkit (Podman VM API) | High |
| 11434 | ollama | High |
| 8080 | gvproxy (Guacamole) | Medium |
| 20241 | cloudflared (root) | Medium |
| 59817 | IPNExtension (Tailscale) | Low |
| 61196 | gvproxy (VM SSH) | Low |
| 7768 | Spotify | Low |

No container has these addresses in its configuration (`podman inspect`, 2026-12-06).

## Proxy rules
1. `Authorization: Bearer <token>`, one token per project, stored only as a hash.
2. Only the routes and models in the project's profile. No project can pull, create or delete models.
3. The proxy caps `num_predict` and can pin `num_ctx` and `keep_alive` per profile.
4. One request at a time to Ollama. The queue is ordered by priority, then by arrival.
   A response in progress is never interrupted.
5. Queue full: 429 with `Retry-After`.
6. Request body up to 1 MB (10 MB for the profile that sends images).
7. Streaming passed through without buffering.
8. One log line per request, without content, kept for 30 days.
9. `GET /health` without a token.

## Order
| Step | What changes | How to undo |
| --- | --- | --- |
| 1. VM rule, log only (3 days, including one Ledger Axioma run), see [vm-rule](../vm-rule/README.md) | Nothing is blocked | `vm-rule/uninstall.sh` |
| 2. VM rule, blocking | Containers only reach `11435` on the gateway | `vm-rule/install.sh` (back to log) or `vm-rule/uninstall.sh` |
| 3. Proxy, see [gateway](../gateway/README.md) | LaunchDaemon on `11435`; `11434` stays as it is | `sudo gateway/deploy/uninstall.sh` |
| 4. Tokens and profiles | One token per project, printed by the first install | `sudo /usr/local/llm-gateway/bin/llm-gateway-token PROFILE` issues a new one |
| 5. Migrate clients | Scripts on macOS use `127.0.0.1:11435` | Restore the old address |
| 6. pf test, see [pf-rule](../pf-rule/README.md) | Rule loaded for a few seconds, then undone | Undoes itself |
| 7. pf at boot | Only `_llmgate` and `root` on `11434` | `sudo pf-rule/uninstall.sh` |
| 8. Verify | From a container, `11434` fails and `11435` answers with a token | Not applicable |

## Open
- Ledger Axioma's models.
- Since nothing uses the LLM yet (Michael, 2026-12-06), step 5 has no clients to migrate.
