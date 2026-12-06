# ht-llm-proxy

Gateway to Ollama on the Mac mini (see README.md and docs/plan.md).

## Rules
- Never commit directly to main. Work on a branch and open a pull request.
- Everything in this repository is in English: docs, code, commits and PRs.
- Nothing is installed, changed or restarted on the Mac mini without Michael's ok: Ollama, Podman,
  cloudflared, Tailscale, Guacamole and the containers. New models too.
- Never listen on 0.0.0.0, never route the LLM through the Cloudflare tunnel. Other machines only over Tailscale.
- Every change on the Mac mini ships with an undo script. Michael runs the ones that need sudo.
- Few dependencies, with pinned versions.
