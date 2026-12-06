#!/bin/bash
# Shows whether the pf rule is active and what each user gets on 11434. Read-only. Run with sudo.
set -euo pipefail
. "$(cd "$(dirname "$0")" && pwd)/common.sh"
require_root

user="$(normal_user)"
echo "pf: $(pf_enabled && echo enabled || echo DISABLED)"
echo "LaunchDaemon $LABEL: $(launchctl print "system/$LABEL" >/dev/null 2>&1 && echo loaded || echo not loaded)"
echo "Anchor $ANCHOR:"
/sbin/pfctl -a "$ANCHOR" -sr -v 2>/dev/null | sed 's/^/  /' || echo "  empty"
echo "11434 as $user: $(probe "$user" 11434) (want refused)"
echo "11434 as _llmgate: $(probe _llmgate 11434) (want open)"
echo "11435 gateway: $(probe "$user" 11435) (want open)"
