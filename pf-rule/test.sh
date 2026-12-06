#!/bin/bash
# Tries the pf rule for a few seconds and undoes it, whatever happens. Run with sudo:
#
#   sudo pf-rule/test.sh
#
# Expected: as your user, 11434 is refused; as root and as _llmgate, 11434 is open; the gateway
# on 11435 is open. Afterwards the anchor is empty and pf is back to its previous state.
set -euo pipefail
. "$(cd "$(dirname "$0")" && pwd)/common.sh"
require_root
require_gateway_user

user="$(normal_user)"
token=""
was_enabled=no
pf_enabled && was_enabled=yes

undo() {
    flush_anchor
    if [ -n "$token" ]; then /sbin/pfctl -q -X "$token" 2>/dev/null || true; fi
    [ -n "${watchdog:-}" ] && kill "$watchdog" 2>/dev/null || true
    echo "Undone: anchor $ANCHOR is empty; pf is $(pf_enabled && echo enabled || echo disabled) (was $was_enabled)."
}
trap undo EXIT INT TERM
# Safety net: even if this script is killed, the anchor is emptied after 60 seconds.
( sleep 60; /sbin/pfctl -q -a "$ANCHOR" -F all 2>/dev/null ) &
watchdog=$!

echo "Before: 11434 as $user is $(probe "$user" 11434)"
load_anchor "$HERE/llmgate.pf.conf"
token="$(/sbin/pfctl -E 2>&1 | sed -n 's/^Token : //p')"
/sbin/pfctl -a "$ANCHOR" -sr

result=pass
check() {
    local who="$1" port="$2" want="$3" got
    got="$(probe "$who" "$port")"
    printf '  %-10s %-6s want %-8s got %-8s %s\n' "$who" "$port" "$want" "$got" "$([ "$got" = "$want" ] && echo ok || echo FAIL)"
    [ "$got" = "$want" ] || result=fail
}
echo "With the rule:"
check "$user" 11434 refused
check root 11434 open
check _llmgate 11434 open
check "$user" 11435 open
echo "Result: $result"
[ "$result" = pass ] || exit 1
