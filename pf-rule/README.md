# pf-rule: only the gateway reaches Ollama

Steps 6 and 7 of the [rollout plan](../docs/plan.md). A macOS pf rule so that only the gateway
(`_llmgate`) and `root` can connect to Ollama on `127.0.0.1:11434`. Everyone else is refused at once,
including gvproxy, which is how containers reach the Mac through `192.168.127.254`.

The rule goes into the anchor `com.apple/llmgate`. The stock `/etc/pf.conf` already evaluates
`com.apple/*` anchors, so `/etc/pf.conf` is never edited. Port `11435` (the gateway) and all other
traffic are not affected.

## What stops working
- `ollama` commands as your user (`ollama list`, `ollama ps`): use `sudo ollama ...`.
- Anything on the Mac that calls `127.0.0.1:11434` directly, such as the test script
  `~/receipts/read-receipt`: point it at `http://127.0.0.1:11435` with the Ledger Axioma token.
- Never open the Ollama app (already a rule): it would run as your user and be refused.

## Step 6: test for a few seconds
```sh
cd /Volumes/SSD/ht-llm-proxy
sudo pf-rule/test.sh
```
It loads the rule, checks four cases and undoes everything on exit, whatever happens. A watchdog
also empties the rule after 60 seconds if the script is killed. Expected:
```
  miharada   11434  want refused  got refused  ok
  root       11434  want open     got open     ok
  _llmgate   11434  want open     got open     ok
  miharada   11435  want open     got open     ok
Result: pass
```
If the first line says `open`, pf is not filtering loopback on this Mac and step 7 must not go on.

## Step 7: install
Only after the test passes:
```sh
sudo pf-rule/install.sh
```
It writes `/etc/pf.anchors/com.harada.llmgate` and the LaunchDaemon `com.harada.llmgate-pf`, which
enables pf if needed and reloads the rule at boot and every 5 minutes (macOS can reload pf on its
own, which would drop the rule). It ends by printing `status.sh`.

Then, from a local terminal, the containers' view:
```sh
podman exec wecook_web_1 python -c "import urllib.request as u; u.urlopen('http://192.168.127.254:11434/api/version', timeout=3)"
```
must fail, while the gateway test with the token (`/api/ps` on `11435`) still answers. From a container the
failure shows up as a timeout (`timed out`), not "Connection refused": gvproxy accepts the connection inside
the VM and forwards it in user space, so the refusal on the Mac side is not passed back. Before the rule, the
same command returned the Ollama version.

## Check and undo
```sh
sudo pf-rule/status.sh       # pf state, rule counters, what each user gets
sudo pf-rule/uninstall.sh    # removes the rule and the daemon; 11434 is open to local users again
```
`uninstall.sh` leaves pf enabled with the stock macOS rules, which pass everything. Turn pf off with
`sudo pfctl -d` only if nothing else needs it.

## Not tested yet
pf does not run on Linux, so these scripts have only been checked for shell syntax. `test.sh` is the
first real run, and it undoes itself.
