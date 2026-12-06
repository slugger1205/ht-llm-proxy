#!/bin/bash
# Installs the pf rule so that only the gateway (_llmgate) and root reach Ollama on 11434.
# Run with sudo, after pf-rule/test.sh passed:
#
#   sudo pf-rule/install.sh
#
# Writes /etc/pf.anchors/com.harada.llmgate and the LaunchDaemon com.harada.llmgate-pf, which
# enables pf and (re)loads the anchor at boot and every 5 minutes (macOS can reload pf on its own).
# /etc/pf.conf is not edited. Undo: sudo pf-rule/uninstall.sh
set -euo pipefail
. "$(cd "$(dirname "$0")" && pwd)/common.sh"
require_root
require_gateway_user

/sbin/pfctl -n -a "$ANCHOR" -f "$HERE/llmgate.pf.conf" || die "pf rejected the rules; nothing changed"
install -m 644 -o root -g wheel "$HERE/llmgate.pf.conf" "$RULES_FILE"

cat > "$PLIST.new" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<!-- ht-llm-proxy pf rule. Installed by pf-rule/install.sh; removed by uninstall.sh. -->
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>$LABEL</string>
    <key>ProgramArguments</key>
    <array>
        <string>/bin/sh</string>
        <string>-c</string>
        <string>/sbin/pfctl -s info | grep -q '^Status: Enabled' || /sbin/pfctl -q -E; /sbin/pfctl -q -a $ANCHOR -f $RULES_FILE</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>StartInterval</key>
    <integer>300</integer>
</dict>
</plist>
PLIST
plutil -lint "$PLIST.new" >/dev/null || die "generated plist is invalid"
chown root:wheel "$PLIST.new"
chmod 644 "$PLIST.new"
launchctl bootout "system/$LABEL" 2>/dev/null || true
mv "$PLIST.new" "$PLIST"
launchctl bootstrap system "$PLIST"
sleep 2

"$HERE/status.sh"
