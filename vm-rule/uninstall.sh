#!/bin/bash
# Removes the gateway guard from the Podman VM and leaves the VM as it was before install.sh.
# Run on the Mac as the user that owns the Podman machine. No sudo on macOS.
set -euo pipefail
. "$(cd "$(dirname "$0")" && pwd)/common.sh"

require_machine
echo "Removing the gateway guard from '$MACHINE'"
vm "sudo systemctl disable --now $UNIT_NAME >/dev/null 2>&1 || true"
vm "sudo nft delete table inet llmgate 2>/dev/null || true"
vm "sudo rm -f $REMOTE_UNIT $REMOTE_RULES $REMOTE_RULES.new && sudo rmdir $REMOTE_DIR 2>/dev/null || true"
vm "sudo systemctl daemon-reload"
echo "Removed. Containers reach $GATEWAY as before."
