# Shared settings for the pf-rule scripts. macOS, bash 3.2, run with sudo.
# shellcheck shell=bash
ANCHOR=com.apple/llmgate
RULES_FILE=/etc/pf.anchors/com.harada.llmgate
LABEL=com.harada.llmgate-pf
PLIST=/Library/LaunchDaemons/$LABEL.plist
HERE="$(cd "$(dirname "$0")" && pwd)"

die() { echo "ERROR: $*" >&2; exit 1; }
require_root() { [ "$(id -u)" -eq 0 ] || die "run with sudo"; }
require_gateway_user() { id _llmgate >/dev/null 2>&1 || die "user _llmgate not found: install the gateway first"; }

# The user who ran sudo, to test what a normal user (and gvproxy) sees.
normal_user() { echo "${SUDO_USER:-miharada}"; }

# Prints "open" if a TCP connection to 127.0.0.1:PORT succeeds as USER (any HTTP status), else "refused".
probe() {
    local user="$1" port="$2"
    if sudo -u "$user" /usr/bin/curl -s -o /dev/null --max-time 3 "http://127.0.0.1:$port/api/version" \
       || sudo -u "$user" /usr/bin/curl -s -o /dev/null --max-time 3 "http://127.0.0.1:$port/health"; then
        echo open
    else
        echo refused
    fi
}

load_anchor() { /sbin/pfctl -q -a "$ANCHOR" -f "$1"; }
flush_anchor() { /sbin/pfctl -q -a "$ANCHOR" -F all 2>/dev/null || true; }
pf_enabled() { /sbin/pfctl -s info 2>/dev/null | grep -q '^Status: Enabled'; }
