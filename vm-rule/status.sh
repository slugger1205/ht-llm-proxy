#!/bin/bash
# Shows the gateway guard inside the Podman VM: mode, counters and the logged connections.
# Run on the Mac as the user that owns the Podman machine. Read-only.
#
#   vm-rule/status.sh                    connections logged in the last 7 days
#   vm-rule/status.sh --since "2 days ago"
set -euo pipefail
. "$(cd "$(dirname "$0")" && pwd)/common.sh"

since="7 days ago"
while [ $# -gt 0 ]; do
    case "$1" in
        --since) since="${2:-}"; shift 2 ;;
        -h|--help) sed -n '2,7p' "$0"; exit 0 ;;
        *) die "unknown option: $1" ;;
    esac
done

require_machine

echo "== Service"
vm "systemctl is-enabled $UNIT_NAME 2>/dev/null; systemctl is-active $UNIT_NAME 2>/dev/null" || true

echo "== Mode"
vm "sudo grep -m1 '^# Mode:' $REMOTE_RULES 2>/dev/null" || echo "not installed"

echo "== Counters (packets since the rules were last loaded)"
vm "sudo nft list chain inet llmgate guard 2>/dev/null | grep counter" || echo "table not loaded"

echo "== Logged new connections since $since, by protocol, port and user (UID 0 = VM root)"
# A log line looks like: llmgate log: IN= OUT=lo ... DST=192.168.127.254 ... PROTO=TCP ... DPT=11434 ... UID=1000
vm "sudo journalctl -k -o cat --since '$since' --grep 'llmgate (log|enforce):' 2>/dev/null" \
    | awk '{
        proto = dpt = uid = "-"
        for (i = 1; i <= NF; i++) {
            if ($i ~ /^PROTO=/) proto = substr($i, 7)
            else if ($i ~ /^DPT=/) dpt = substr($i, 5)
            else if ($i ~ /^UID=/) uid = substr($i, 5)
        }
        n[proto " " dpt " uid=" uid]++
        total++
    }
    END {
        if (total == 0) { print "none"; exit }
        for (k in n) printf "%6d  %s\n", n[k], k
    }' | sort -rn
echo "(logging is limited to 30 new connections per minute; counters above are exact)"
