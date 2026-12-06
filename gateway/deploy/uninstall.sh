#!/bin/bash
# Removes the LLM gateway installed by install.sh. Run with sudo:
#
#   sudo gateway/deploy/uninstall.sh [--prefix /usr/local/llm-gateway] [--purge]
#
# Stops and removes the LaunchDaemon, the code and the virtual environment, and the _llmgate user
# and group. The config (token hashes) and the logs stay in PREFIX unless --purge is given.
# Ollama is not touched.
set -euo pipefail

LABEL=com.harada.llm-gateway
PLIST=/Library/LaunchDaemons/$LABEL.plist
SVC_USER=_llmgate
prefix=/usr/local/llm-gateway
purge=no
while [ $# -gt 0 ]; do
    case "$1" in
        --prefix) prefix="${2:-}"; shift 2 ;;
        --purge) purge=yes; shift ;;
        -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
        *) echo "unknown option: $1" >&2; exit 1 ;;
    esac
done
[ "$(id -u)" -eq 0 ] || { echo "ERROR: run with sudo" >&2; exit 1; }

launchctl bootout "system/$LABEL" 2>/dev/null || true
rm -f "$PLIST"
rm -rf "$prefix/app" "$prefix/venv" "$prefix/bin" "$prefix/app.new" "$prefix/venv.new"
if [ "$purge" = yes ]; then
    rm -rf "$prefix"
else
    echo "Kept $prefix/config.json and $prefix/logs (use --purge to remove them)."
fi
if id "$SVC_USER" >/dev/null 2>&1; then
    dscl . -delete /Users/$SVC_USER
fi
if dscl . -read /Groups/$SVC_USER >/dev/null 2>&1; then
    dscl . -delete /Groups/$SVC_USER
fi
echo "Gateway removed. Port 11435 is free; Ollama on 11434 is unchanged."
