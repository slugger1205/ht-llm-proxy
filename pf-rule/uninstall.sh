#!/bin/bash
# Removes the pf rule: 11434 answers every local user again, as before. Run with sudo.
# pf itself is left enabled with the stock macOS rules (which pass everything); turn it off with
# `sudo pfctl -d` only if nothing else on the Mac needs it.
set -euo pipefail
. "$(cd "$(dirname "$0")" && pwd)/common.sh"
require_root

launchctl bootout "system/$LABEL" 2>/dev/null || true
rm -f "$PLIST"
flush_anchor
rm -f "$RULES_FILE"
echo "pf rule removed: 11434 is open to local users again."
