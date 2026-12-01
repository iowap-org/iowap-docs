# Node Setup

From a blank host to an online daemon claiming tasks. Prerequisites: the
relay URL, Python 3.11+, network reachability. Server side:
[server setup](../server/setup.md). Concepts: [nodes](../concepts/nodes.md).

## 1. Install

**One-liner (Linux, interactive)** — asks native (systemd USER unit) vs.
Docker (prebuilt GHCR image), configures the database (SQLite default,
PostgreSQL local/remote) and environment (homelab HTTP / internet TLS),
creates the master admin seed, and prints the dashboard login URL. Re-running
offers update / override / uninstall:

```bash
curl -fsSL https://raw.githubusercontent.com/iowap-org/iowap-server/main/install.sh | bash
```

**Node one-liner** — installs the Python package **from PyPI by default**
(dedicated venv, systemd user unit, relay pin/discovery + registration;
re-runs offer update / override / uninstall; `IOWAP_SOURCE=git` switches to
the git-clone dev path with `pip install -e .`):

```bash
curl -fsSL https://raw.githubusercontent.com/iowap-org/iowap-node/main/install.sh | bash
```
```

The one-liner pipes the installer from `main`, so the script can change
between two installs. For a reproducible install, pin the installer to a
release tag, read it, then run it:

```bash
curl -fsSL https://raw.githubusercontent.com/iowap-org/iowap-node/wheel-v2.3.75/install.sh -o install.sh
# -> read the script (it is plain bash); then: bash install.sh
```

`install.sh` itself ships no sibling checksum (unlike the bridge release
assets below, which carry `.sha256` files); the pinned tag URL is the
immutability guarantee. The installed package comes from PyPI, whose
distribution files are content-hashed in `pip`.


**From PyPI (manual)** — plain pip; use a dedicated venv (the import
namespace is the package dir `nodes`):

```bash
python3 -m venv .venv && .venv/bin/pip install "iowap-node"
```

Live on the [Python Package Index](https://pypi.org/project/iowap-node/)
since 2.3.20.

**From source (manual)** — the node framework is its own repo, not part of
iowap-server:

```bash
git clone https://github.com/iowap-org/iowap-node.git
cd iowap-node
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
```

```bash
iowap-cli --help | head -3
# -> usage: iowap-cli ...    (console script from [project.scripts])
```

No submodules, no server checkout needed — the CLI reads docs from the
relay at runtime (`iowap-cli docs`), not locally.

## 2. Point the node at the relay

Either pin the relay URL once (recommended for fixed installs):

```bash
iowap-cli relay set --server-url http://192.0.2.10:8788
```

…or let the node **discover** the relay over mDNS on every fallback
(works only when the server advertises — `enable_mdns: true` in the
server's config, and nothing strips mDNS on the LAN):

```bash
iowap-cli relay set --discover
iowap-cli relay discover --timeout 5
# -> http://192.0.2.10:8788
```

Discovery is name-filtered (service `IOWAP Relay Service`); other
`_http._tcp` broadcasts on the LAN are ignored. The pinned base_url can be
removed again with `--discover` (unpins from `relay_config.json` and the
state file).

## 3. Register

```bash
iowap-cli node register 192.0.2.10:8788        # host:port or URL
iowap-cli node register http://192.0.2.10:8788 --name my-node --json
# Re-registering an existing identity requires --force
```

Creates the state files itself (writes nothing on failure):

| File | Content |
|------|---------|
| `~/.relay/iowap-agent.json` | `node_id`, `node_name`, `registration_secret`, `capabilities`, `base_url` |
| `~/.relay/iowap-agent.token` | runtime token (JSON envelope with `expires_at`) |

Manual alternative for scripted setups:
`POST /relay/v2/auth/register` with
`{"node_name": …, "endpoint": null, "role": "node", "capabilities": […]}` —
exactly what `node register` does internally.

## 4. Wait for approval

The node is `pending` — an admin must activate it (dashboard **Nodes →
Approve**, or admin API: [server admin](../server/admin.md)). Poll the
status without a Bearer token:

```bash
curl -X POST "http://192.0.2.10:8788/relay/v2/auth/status" \
  -H "Content-Type: application/json" \
  -d '{"node_id": "V34ETT74", "registration_secret": "rs_..."}'
# -> {"node_id": "V34ETT74", "status": "pending", ...}
```

Token recovery (after approval) is automatic in the daemon; the manual
flow is in [token operations](tokens.md).

## 5. Define capabilities

The daemon is **capability-agnostic** — everything is in YAML profiles.
Working profiles live in `~/.relay/profiles.d/`; the daemon reads only
`~/.relay/node.yaml`:

```bash
mkdir -p ~/.relay/profiles.d
cat > ~/.relay/profiles.d/default.yaml <<'YAML'
capabilities:
  - name: chat.ai
    version: "1.0.0"
    auto_publish: true
    claimable: true
    handler: /opt/relay/handlers/chat-ai.sh
    max_parallel: 2
    cost: 1                     # admission points (default 1)
    timeout: 300
YAML

iowap-cli capabilities validate default
# -> profile is valid
iowap-cli capabilities publish default      # atomic write to node.yaml
# -> published
```

Field reference: [capabilities how-to](capabilities.md); the model behind
it: [concept: capability](../concepts/capabilities.md). Claim admission
also has a points axis: when the profile sets a top-level `budget`, a
claim additionally needs its capability's `cost` points to fit within
it (no `budget` = that axis is off).

## 6. Run the daemon

One daemon binary — `iowap-daemon` — with two modes: SSE-driven (default)
and legacy claim/heartbeat polling; comparison and when to pick which:
[operations](operations.md). Foreground first, then as a service:

```bash
# Foreground (test):
iowap-daemon                # SSE-driven (default)
iowap-daemon --mode poll    # legacy claim/heartbeat polling
```

Backgrounding is a service manager's job — systemd user unit (example):

```ini
[Unit]
Description=IOWAP Node

[Service]
UMask=0077
ExecStart=%h/iowap-node/.venv/bin/iowap-daemon --foreground --mode sse
Restart=always
RestartSec=10

[Install]
WantedBy=default.target
```

```bash
mkdir -p ~/.config/systemd/user && cp unit-file ~/.config/systemd/user/iowap-daemon.service
systemctl --user daemon-reload && systemctl --user enable --now iowap-daemon.service
```

## Verification

```bash
iowap-cli heartbeat && iowap-cli status
# -> status file written; last heartbeat visible
cat ~/.relay/worker_status.json
# -> {"status": ..., "auth_loop": false, ...}
systemctl --user is-active iowap-daemon.service
# -> active
```

Dashboard: the node appears `online`. Submit a matching task — the node
claims and completes the stage.

Token files are credentials — the daemon does not set restrictive modes
automatically: `chmod 600 ~/.relay/iowap-agent.token ~/.relay/iowap-agent.json`
(`UMask=0077` in the unit achieves it permanently).

## Troubleshooting

| Problem | Solution |
|---|---|
| `401` on heartbeat | Token expired → daemon auto-refreshes; if lost, recover (see [token operations](tokens.md)) |
| `403` on claim | Capability not in the latest heartbeat — check profile + `auto_publish: true` |
| `404` on refresh | Wrong base_url, or the node was deleted — re-register |
| Node stays `pending` | Admin must approve (dashboard/admin API) |
| Node `offline` | Daemon down or heartbeat interval wrong — `systemctl --user status iowap-daemon.service`, `journalctl --user -u iowap-daemon.service` (foreground runs log to the console) |
| Both credentials expired | Re-register |
| Daemon exits under systemd | Absolute paths in `ExecStart`, `WorkingDirectory`, `User=` owning `~/.relay` |
| Daemon won't claim | No `claimable: true` capability or handler missing — `iowap-cli capabilities validate` |
| Handler timeout | Raise the profile's `timeout:` |
| mDNS unreachable | Pin `base_url` instead; check Avahi/reflector |

## Related pages

- [operations](operations.md) — daemon modes, status, maintenance
- [capabilities how-to](capabilities.md) — profiles in depth
- [token operations](tokens.md) — refresh and recovery
- [CLI reference](cli.md) — every command
- [integrations: Home Assistant](integrations/home-assistant.md) — HAOS app as a node