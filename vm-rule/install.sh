#!/bin/bash
# Installs (or switches the mode of) the gateway guard inside the Podman VM.
# Run on the Mac as the user that owns the Podman machine. No sudo on macOS.
#
#   vm-rule/install.sh                 log mode: nothing is blocked, new connections are logged
#   vm-rule/install.sh --mode enforce  only the LLM proxy port is reachable on the gateway
#   vm-rule/install.sh --dry-run       prints the rules that would be installed and stops
#
# Undo: vm-rule/uninstall.sh
set -euo pipefail
. "$(cd "$(dirname "$0")" && pwd)/common.sh"

mode=log
dry_run=no
while [ $# -gt 0 ]; do
    case "$1" in
        --mode) mode="${2:-}"; shift 2 ;;
        --dry-run) dry_run=yes; shift ;;
        -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
        *) die "unknown option: $1" ;;
    esac
done
case "$mode" in
    log) verdict=accept ;;
    enforce) verdict=reject ;;
    *) die "--mode must be log or enforce" ;;
esac

rules="$(mktemp)"
trap 'rm -f "$rules"' EXIT
sed -e "s/@MODE@/$mode/g" -e "s/@VERDICT@/$verdict/g" \
    -e "s/@PROXY_PORT@/$PROXY_PORT/g" -e "s/@GATEWAY@/$GATEWAY/g" \
    "$HERE/llmgate.nft.in" > "$rules"

if [ "$dry_run" = yes ]; then
    cat "$rules"
    exit 0
fi

require_machine
vm "command -v nft >/dev/null" || die "nft is not available inside the VM"

echo "Installing the gateway guard in '$MACHINE' ($mode mode, gateway $GATEWAY, proxy port $PROXY_PORT)"
vm "sudo mkdir -p $REMOTE_DIR"
push_file "$rules" "$REMOTE_RULES.new" 644
# Check the syntax before replacing anything that is already running.
vm "sudo nft -c -f $REMOTE_RULES.new" || { vm "sudo rm -f $REMOTE_RULES.new"; die "rules rejected by nft; nothing changed"; }
vm "sudo mv $REMOTE_RULES.new $REMOTE_RULES"
push_file "$HERE/llmgate-nft.service" "$REMOTE_UNIT" 644
vm "sudo systemctl daemon-reload && sudo systemctl enable $UNIT_NAME >/dev/null 2>&1 && sudo systemctl restart $UNIT_NAME"

echo "Installed. It reloads on every VM start. Check it with: vm-rule/status.sh"
