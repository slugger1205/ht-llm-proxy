#!/bin/bash
# Installs or updates the LLM gateway on the Mac mini as a LaunchDaemon. Run with sudo:
#
#   sudo gateway/deploy/install.sh [--python /path/to/python3.11+] [--prefix /usr/local/llm-gateway]
#
# What it does (each part is undone by uninstall.sh):
#   - creates the hidden user and group _llmgate, if missing;
#   - copies the code to PREFIX/app and builds PREFIX/venv with the pinned requirements;
#   - creates PREFIX/config.json from config.example.json on the first install only, with a new
#     token for each profile (printed once), and keeps an existing config untouched on updates;
#   - installs /Library/LaunchDaemons/com.harada.llm-gateway.plist and (re)starts it.
# It does not touch Ollama, Podman or any other service. Port 11434 stays open as it is today.
set -euo pipefail

LABEL=com.harada.llm-gateway
PLIST=/Library/LaunchDaemons/$LABEL.plist
SVC_USER=_llmgate
HERE="$(cd "$(dirname "$0")" && pwd)"
SRC="$(dirname "$HERE")"

prefix=/usr/local/llm-gateway
python=""
while [ $# -gt 0 ]; do
    case "$1" in
        --prefix) prefix="${2:-}"; shift 2 ;;
        --python) python="${2:-}"; shift 2 ;;
        -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
        *) echo "unknown option: $1" >&2; exit 1 ;;
    esac
done

die() { echo "ERROR: $*" >&2; exit 1; }
[ "$(id -u)" -eq 0 ] || die "run with sudo"

# A versioned interpreter path survives patch upgrades of Homebrew's Python.
if [ -z "$python" ]; then
    for candidate in /opt/homebrew/opt/python@3.13/bin/python3.13 /opt/homebrew/opt/python@3.12/bin/python3.12 \
                     /opt/homebrew/opt/python@3.11/bin/python3.11; do
        if [ -x "$candidate" ]; then python="$candidate"; break; fi
    done
fi
[ -n "$python" ] && [ -x "$python" ] || die "no Python 3.11+ found; install one (brew install python@3.13) or pass --python"
"$python" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' || die "$python is older than 3.11"

# 1. Service user: hidden, no shell, no home, first free id from 481 (Ollama's _ollama is 480).
if ! id "$SVC_USER" >/dev/null 2>&1; then
    uid=481
    while dscl . -list /Users UniqueID | awk '{print $2}' | grep -qx "$uid" \
       || dscl . -list /Groups PrimaryGroupID | awk '{print $2}' | grep -qx "$uid"; do
        uid=$((uid + 1))
        [ "$uid" -lt 500 ] || die "no free id below 500 for $SVC_USER"
    done
    echo "Creating user and group $SVC_USER ($uid)"
    dscl . -create /Groups/$SVC_USER
    dscl . -create /Groups/$SVC_USER PrimaryGroupID "$uid"
    dscl . -create /Groups/$SVC_USER RealName "LLM gateway"
    dscl . -create /Groups/$SVC_USER Password '*'
    dscl . -create /Users/$SVC_USER
    dscl . -create /Users/$SVC_USER UniqueID "$uid"
    dscl . -create /Users/$SVC_USER PrimaryGroupID "$uid"
    dscl . -create /Users/$SVC_USER RealName "LLM gateway"
    dscl . -create /Users/$SVC_USER UserShell /usr/bin/false
    dscl . -create /Users/$SVC_USER NFSHomeDirectory /var/empty
    dscl . -create /Users/$SVC_USER Password '*'
    dscl . -create /Users/$SVC_USER IsHidden 1
fi

# 2. Code and virtual environment, owned by root and read-only for the service.
echo "Installing to $prefix with $("$python" --version)"
mkdir -p "$prefix" "$prefix/logs" "$prefix/bin"
rm -rf "$prefix/app.new"
mkdir -p "$prefix/app.new"
cp -R "$SRC/llm_gateway" "$prefix/app.new/"
cp "$SRC/requirements.txt" "$SRC/config.example.json" "$prefix/app.new/"
rm -rf "$prefix/venv.new"
"$python" -m venv "$prefix/venv.new"
"$prefix/venv.new/bin/pip" install --quiet --no-cache-dir --disable-pip-version-check --no-deps --require-virtualenv \
    -r "$prefix/app.new/requirements.txt"
rm -rf "$prefix/app" "$prefix/venv"
mv "$prefix/app.new" "$prefix/app"
mv "$prefix/venv.new" "$prefix/venv"   # only venv/bin/python is used, which works after a move
chown -R root:wheel "$prefix/app" "$prefix/venv" "$prefix/bin"
chmod -R go-w "$prefix/app" "$prefix/venv"
chown "$SVC_USER:$SVC_USER" "$prefix/logs"
chmod 750 "$prefix/logs"

# 3. Config: created once; later installs never overwrite it.
gateway_python() { PYTHONPATH="$prefix/app" PYTHONDONTWRITEBYTECODE=1 "$prefix/venv/bin/python" "$@"; }
if [ ! -f "$prefix/config.json" ]; then
    echo "Creating $prefix/config.json with a new token for each profile."
    sed "s#/Volumes/SSD/llm-gateway/logs/requests.log#$prefix/logs/requests.log#" \
        "$prefix/app/config.example.json" > "$prefix/config.json"
    chown "root:$SVC_USER" "$prefix/config.json"
    chmod 640 "$prefix/config.json"
    for profile in $(gateway_python -c 'import json,sys; print(" ".join(json.load(open(sys.argv[1]))["profiles"]))' "$prefix/config.json"); do
        echo
        gateway_python -m llm_gateway.tokens "$profile" --write "$prefix/config.json" 2>&1
    done
    echo
    echo "Copy each token now into its project's .env (e.g. LLM_API_TOKEN). They are not stored anywhere."
fi
gateway_python -m llm_gateway --config "$prefix/config.json" --check

# 4. Helper to issue a new token for a profile later: sudo PREFIX/bin/llm-gateway-token PROFILE
cat > "$prefix/bin/llm-gateway-token" <<SCRIPT
#!/bin/bash
# Issues a new token for a profile (the old one stops working) and restarts the gateway.
set -euo pipefail
[ "\$(id -u)" -eq 0 ] || { echo "run with sudo" >&2; exit 1; }
PYTHONPATH="$prefix/app" PYTHONDONTWRITEBYTECODE=1 "$prefix/venv/bin/python" -m llm_gateway.tokens "\${1:?profile}" --write "$prefix/config.json"
launchctl kickstart -k system/$LABEL
SCRIPT
chmod 755 "$prefix/bin/llm-gateway-token"

# 5. LaunchDaemon.
sed "s#@PREFIX@#$prefix#g" "$HERE/$LABEL.plist.in" > "$PLIST.new"
plutil -lint "$PLIST.new" >/dev/null || die "generated plist is invalid"
chown root:wheel "$PLIST.new"
chmod 644 "$PLIST.new"
launchctl bootout "system/$LABEL" 2>/dev/null || true
mv "$PLIST.new" "$PLIST"
launchctl bootstrap system "$PLIST"

# 6. Check.
for _ in 1 2 3 4 5 6 7 8 9 10; do
    if curl -fsS --max-time 3 http://127.0.0.1:11435/health >/dev/null 2>&1; then break; fi
    sleep 1
done
echo
echo "Health: $(curl -sS --max-time 5 http://127.0.0.1:11435/health || echo 'no answer; see '"$prefix"'/logs/gateway.log')"
echo "Requests are logged to $prefix/logs/requests.log (no prompt or answer content)."
