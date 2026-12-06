# vm-rule: guard for the Podman gateway

Step 1 and 2 of the [rollout plan](../docs/plan.md). An nftables table inside the Podman VM that
watches, and later blocks, what containers reach through `192.168.127.254`, the gvproxy address that
leads to the Mac's `127.0.0.1`.

| Mode | What it does |
| --- | --- |
| `log` (step 1) | Blocks nothing. Logs every new connection to the gateway with protocol, port and user |
| `enforce` (step 2) | Allows only TCP `11435` (the LLM proxy). Rejects and logs everything else, so a client fails at once |

Nothing changes on macOS and nothing needs `sudo` there. The scripts run as the user that owns the
Podman machine and use `podman machine ssh`. Inside the VM they write two files and enable one unit:
`/etc/llmgate/llmgate.nft` and `/etc/systemd/system/llmgate-nft.service`. The unit reloads the rules
on every VM start.

## Step 1: log only
```sh
vm-rule/install.sh --dry-run   # shows the rules, changes nothing
vm-rule/install.sh             # installs in log mode
vm-rule/status.sh              # mode, counters and logged connections
```
Then check that nothing broke and that logging works. The same test as on 2026-12-06 must still
answer, and a line for TCP `11434` must show up in `status.sh`:
```sh
podman exec wecook_web_1 python -c "import urllib.request as u; print(u.urlopen('http://192.168.127.254:11434/api/version', timeout=3).read())"
vm-rule/status.sh --since "10 minutes ago"
```
Leave it for 3 days, with at least one Ledger Axioma run, then read `vm-rule/status.sh`. Anything
other than that test is a container or VM process that depends on the gateway and must be discussed
before step 2.

## Step 2: enforce
Only after step 1 shows nothing unexpected:
```sh
vm-rule/install.sh --mode enforce
```
The test above must now fail with "Connection refused".

## Undo
```sh
vm-rule/uninstall.sh            # removes the table, the unit and the files
vm-rule/install.sh              # or go back from enforce to log mode
```

## Settings
Environment variables, for a machine that differs from the defaults:

| Variable | Default |
| --- | --- |
| `LLMGATE_MACHINE` | `podman-machine-default` |
| `LLMGATE_GATEWAY` | `192.168.127.254` |
| `LLMGATE_PROXY_PORT` | `11435` |

## Limits
- With rootless containers, the log shows the VM user (the machine user, `UID=501` on the Mac mini,
  or `0` for root), not which container. To find the container, repeat the action you suspect and watch
  `status.sh --since "1 minute ago"`.
- Logging is rate limited to 30 new connections per minute. The counters in `status.sh` are exact.
- If the Podman machine is recreated (`podman machine rm` and `init`), the rule is gone: run
  `install.sh` again. This belongs in the Mac mini setup handoff.
- `host.containers.internal` points to the Mac's LAN address, not to `192.168.127.254`. Services the
  Mac exposes on its LAN address are out of scope here.

## Tested
In a Linux network namespace (2026-12-06), with the gateway replaced by `127.0.0.1`:
- log mode: `11434`, `11435` and `61204` open, connections counted;
- enforce mode: `11435` open, `11434` and `61204` refused at once;
- reloading the rules twice gives the same table, and `nft delete table` restores open access.

Not yet tested on the Mac mini's VM.
