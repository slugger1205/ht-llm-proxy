# Shared settings and helpers for the vm-rule scripts. Runs on macOS (bash 3.2) as the Podman user.
# shellcheck shell=bash

MACHINE="${LLMGATE_MACHINE:-podman-machine-default}"
GATEWAY="${LLMGATE_GATEWAY:-192.168.127.254}"
PROXY_PORT="${LLMGATE_PROXY_PORT:-11435}"

REMOTE_DIR=/etc/llmgate
REMOTE_RULES=/etc/llmgate/llmgate.nft
REMOTE_UNIT=/etc/systemd/system/llmgate-nft.service
UNIT_NAME=llmgate-nft.service

HERE="$(cd "$(dirname "$0")" && pwd)"

die() { echo "ERROR: $*" >&2; exit 1; }

# Runs a shell command inside the Podman VM as the machine user (passwordless sudo there).
vm() { podman machine ssh "$MACHINE" "$1"; }

require_machine() {
    command -v podman >/dev/null 2>&1 || die "podman not found in PATH"
    state="$(podman machine inspect --format '{{.State}}' "$MACHINE" 2>/dev/null)" \
        || die "Podman machine '$MACHINE' not found (set LLMGATE_MACHINE)"
    [ "$state" = "running" ] || die "Podman machine '$MACHINE' is $state, not running"
}

# Copies a local file into the VM as root, without relying on stdin forwarding.
push_file() {
    local src="$1" dest="$2" mode="$3" b64
    b64="$(base64 < "$src" | tr -d '\n')"
    vm "echo '$b64' | base64 -d | sudo tee '$dest' >/dev/null && sudo chmod $mode '$dest'"
}
