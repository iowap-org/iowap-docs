# Node Configuration

The two configuration files of a node: the profile (`node.yaml`, what the
node does) and the daemon config (`relay_config.json`, how it talks).
Setup: [setup](setup.md).

## `~/.relay/node.yaml`

Central worker configuration: node-level fields plus the capability list.
The daemon reads **only** this file at runtime.

```yaml
# ~/.relay/node.yaml
node_name: felix-cyberfox
description: "Local AI worker"
status: busy                     # operator request (better: iowap-cli node busy)

budget: 10                       # claim-admission points (unset = points axis off)

capabilities:
  - name: chat.ai
    version: "1.0.0"
    handler: /opt/relay/handlers/chat-ai.sh
    claimable: true
    max_parallel: 2
    timeout: 300
    cost: 2                       # admission points (default 1)
```

### Node-level fields

| Key | Meaning |
|-----|---------|
| `node_name` | Friendly name, forwarded in every heartbeat, shown in dashboard + `iowap-cli node list` |
| `description` | Free-form prose (max 1024 chars), forwarded in every heartbeat |
| `status` | Operator request: `busy` / `idle` / `online` — prefer `iowap-cli node busy`/`idle`/`clear-status` or the dashboard **Busy** toggle, which write it safely |
| `budget` | Points budget for claim admission (concurrent in-flight spend) and the accounting meter: a claim needs the `max_parallel` headroom **and** the running points plus its capability's `cost` to stay within the budget; completed capability tasks add their `cost` to the cumulative meter shown as `used/budget (P%)` on the dashboard (with a reset button). Integer form = admission-only legacy, `{total: N}` mapping form feeds both axes; unset = points axis off |
| `capabilities` | Optional list — a node can run with no capabilities and gain them at runtime |

The schema allows additional top-level keys (forward-compatible). Legacy
files (`capabilities.active.yaml`, `capabilities.d/`) are auto-migrated to
`node.yaml`/`profiles.d/` on first start of a current daemon.

The capabilities section of `node.yaml` is maintained for you when you
manage capabilities in the dashboard: every publish change (and every
create/edit/delete) recomposes the capabilities section from the
working profile filtered to the published (allowlist) entries and
writes it atomically — non-capability blocks survive
byte-for-byte. Full model: [capabilities
how-to](capabilities.md#publishing-dashboard-defined-capabilities-manual-by-default).

### Capabilities

Full field reference (type, claimable, handler, max_parallel, cost,
timeout, input_schema, upload_modes, config): [capabilities how-to](capabilities.md),
model: [concept: capability](../concepts/capabilities.md).

### Forward slots

Node-owned forward-slot metadata, delivered with every heartbeat. The
classic form declares plain routing handles; typed declarations (server
since migration 16) add `type`, `value`, `ref` and `input_schema` —
semantics and submit gate:
[forward routing](../reference/forward-routing.md#typed-slots):

```yaml
forward_slots:
  - slot: "1"                    # routing handle (classic form)
  - slot: "2"
    label: "Notify text"         # optional display metadata
    description: "Status line"   # optional
    type: text                   # forward | text | bool — absent = forward
    value: "hello there"         # text: str; bool: true/false — no coercion
    ref_slot: "1"                # optional WHOLE pair on value slots only,
    ref_field: "command"         # target must be a forward slot of the list
  - slot: "3"
    label: "Verbose switch"
    type: bool
    value: true
    input_schema: {}             # forward slots only; structure-only dict
```

| Key | Valid on | Meaning |
| --- | --- | --- |
| `slot` | all | 1–64 chars; letters, digits, `_`, `-` |
| `label` / `description` | all | Prose shown in the dashboard |
| `type` | all | Registry value; exact match, no case-folding |
| `value` | `text`/`bool` | The slot's constant; forbidden on `forward` |
| `ref_slot`/`ref_field` | `text`/`bool` | Whole pair → a `forward` slot |
| `input_schema` | `forward` | Structure-only dict — the declared fields are the payload contract |

A declaration is atomic: an invalid entry (unknown type, wrong value
kind, half ref, misdirected ref) rejects the whole heartbeat update
loudly and leaves the previously declared slots intact. Value slots
never route — submitting against one returns
`forward_slot_not_routable` (422).

## Working profiles (`~/.relay/profiles.d/`)

Edit day-to-day profiles outside the active file, then validate and
publish atomically:

```bash
mkdir -p ~/.relay/profiles.d
cat > ~/.relay/profiles.d/default.yaml <<'YAML'
capabilities: []
YAML

iowap-cli capabilities validate default      # checks without touching active
iowap-cli capabilities publish default       # atomic write to node.yaml (+ SIGHUP)
iowap-cli capabilities diff                  # working profile vs active (incl. cost)
iowap-cli capabilities current               # active profile name
```

The daemon never touches `profiles.d/` at runtime. Validation rejects
duplicate names, claimable-without-handler, and bad field types — on error
the active profile is untouched.

## `~/.relay/relay_config.json`

Daemon transport config (created by `iowap-cli relay set`, overridable by
env — env wins):

| Key (JSON) | Env | Default | Meaning |
|-----------|-----|---------|---------|
| `base_url` | `RELAY_BASE_URL` | `null` | Relay URL; `null` enables mDNS discovery fallback |
| `heartbeat_interval` | `RELAY_HEARTBEAT_INTERVAL` | `8` | Seconds between heartbeats |
| `claim_interval` | `RELAY_CLAIM_INTERVAL` | `5` | Polling-claim cadence (`iowap-daemon --mode poll`) |
| `backfill_interval` | `RELAY_BACKFILL_INTERVAL` | `60` | Periodic sweep of the SSE daemon (0 = off) |
| `status_interval` | — | `7200` | Status-flush cadence |
| `rs_refresh_interval_seconds` | `RELAY_RS_REFRESH_INTERVAL` | `86400` | Registration-secret rotation |
| `rt_refresh_interval_seconds` | `RELAY_RT_REFRESH_INTERVAL` | `518400` | Runtime-token refresh (6 days) |
| `mdns_service_name` | `RELAY_MDNS_SERVICE_NAME` | `IOWAP Relay Service` | Discovery filter |

## File reference

| Path | Purpose |
|------|---------|
| `~/.relay/node.yaml` | Active profile — the daemon reads this |
| `~/.relay/node.profile` | Name of the active profile (auto-generated) |
| `~/.relay/profiles.d/` | Working profiles the operator edits |
| `~/.relay/relay_config.json` | Transport config (base_url, intervals) |
| `~/.relay/iowap-agent.json` | State file: node_id, registration secret, base_url pin |
| `~/.relay/iowap-agent.token` | Runtime token envelope (JSON, `expires_at`) |
| `~/.relay/worker_status.json` | Last heartbeat/self-observation (written per heartbeat) |
| `~/.relay/node-cli.pid` / `node-cli.log` | Polling-daemon PID + log |
| `~/.relay/node-daemon.pid` | SSE-daemon PID (mutual guard against co-running) |

## What it is NOT

- **Not a relay-config mirror** — server settings live on the relay host;
  `relay_config.json` only decides how *this* node talks to it.
- **Not secret storage by design** — token and secrets land in dedicated
  files (`iowap-agent.json/.token`), chmod 600 them.

## Related pages

- [operations](operations.md) — daemon control and maintenance intervals
- [capabilities how-to](capabilities.md) — the `capabilities:` entries in depth
- [token operations](tokens.md) — the credential files' lifecycle
- [glossary](../concepts/glossary.md) — terminology
