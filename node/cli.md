# CLI Reference — `iowap-cli`

Every command, verified against the argparse tree in
`nodes/common/node_cli.py` (iowap-node). Per-flag details:
`iowap-cli <command> <action> --help` is the complete source of truth —
this page documents structure, defaults, and behaviour.

> **Compatibility (sunset 2.3.43):** the legacy console-script names
> `node-cli` and `node-daemon` were **removed** in iowap-node 2.3.43 —
> only `iowap-cli` and `iowap-daemon` are installed. Update any scripts
> that still call the old names; there are no aliases and no deprecation
> shim.

## Global flags

| Flag | Meaning |
|------|---------|
| `--json` | Versioned machine-readable JSON output — accepted **before or after any subcommand** (`iowap-cli --json task list` == `iowap-cli task list --json`). See [Machine-readable output](#machine-readable-output---json). |
| `--log-level` | `DEBUG`/`INFO`/`WARNING`/`ERROR` (default: env `RELAY_LOG_LEVEL` or `INFO`) — also accepted before or after any subcommand |

## Machine-readable output (`--json`)

`--json` is a stable, versioned contract (schema **v1**) — the surface the
MCP toolkit and scripts build on. Every `--json` invocation prints
**exactly one JSON document on stdout**; logs, warnings and progress go to
stderr.

```json
{"v": 1, "ok": true, "data": <payload>}
{"v": 1, "ok": false, "error": {"code": "not_found", "message": "Task …: not found"}}
```

- `v` is the schema version. Additive changes keep the version; breaking
  shape changes bump it.
- Errors use the same envelope on stdout (exit code still non-zero, same
  codes as in text mode) with a stable `code`, a readable `message` and,
  when the relay rejected the call, `http_status` (plus `hint` where a
  known next step exists). Error codes: `invalid_argument` (local/usage
  validation, exit 2 for argument errors), `not_found`, `auth_error`,
  `relay_error`, `network_error`, `internal_error`.
- `task result` / `task wait` flatten one handler response-envelope layer
  out of each `stages[].result` (the inner value lands in `result`, the
  `_handler` diagnostics move to `handler`) — no `result.result` nesting.
- `capabilities list/validate/publish/diff/current`, `status`, `reload`,
  `relay set/discover` and named `docs` pages carry JSON payloads too.
- `hp put/get` is the exception: handler primitives always print exactly
  one compact JSON line (the `__iowap_ref__` envelope) regardless of flags.

## Command tree

| Command | Action | Purpose |
|---------|--------|---------|
| `iowap-daemon` | `--foreground · --mode {sse,poll} · {status}` *(own console script)* | The node daemon (SSE by default) — see [operations](operations.md) |
| `heartbeat` | — | Send a single heartbeat and exit |
| `claim` | `--capability <cap>` | Claim one stage for a capability |
| `complete` | `[stage_id] --result-file <f>` | Complete a claimed stage (IDs default to `RELAY_*` env) |
| `task` | `list · submit · result · wait · note` | List (`--submitted-by`, `--owner`, `--status a,b`, `--since/--until` ISO-8601, `--json`), submit (`--stage <cap>:<json>`, `--priority 0-10`, `--owner <node_id>`, `--name`), show result, wait (`--interval`, default 5 s), append note (1–2000 chars) |
| `capabilities` | `list · validate · publish · diff · current · server · info` | Profile management — validate/publish atomically; `server`/`info` read the relay's registry |
| `node` | `list · info · busy · idle · clear-status · status · register` | Fleet queries + own status + self-registration |
| `server` | `health · metrics` | Unauthenticated probes of a relay (health + ready / Prometheus gauges) |
| `relay` | `set · discover` | Pin the relay URL (`--server-url` / `--discover`) or mDNS lookup (`discover --timeout`) |
| `route` | `register · unregister · list` | Temporary bridge routes (TTL'd, `--channel`, `--ttl`) |
| `bridge` | `upload · download` | Large files via the storage-node channel flow |
| `file` | `send · get` | Generic transfer ladder (inline/artifact/bridge, auto-chosen; `--force` override) |
| `hp` | `put · get` | Handler primitives — wrap/resolve `__iowap_ref__` envelopes ([reference](handlers/primitives.md)) |
| `artifact` | `upload · download` | Relay artifact store (`artifact upload <file> --name`, `download <id> --output`) |
| `docs` | `[<name>]` | Read relay documentation — no arg lists the index, a name prints the page as text |
| `status` | — | Print `worker_status.json` content |
| `reload` | — | Send SIGHUP to the running daemon (profile reload) |
| `update` | `check · apply` | Wheel-based self-update against GitHub releases — `check` compares versions, `apply` installs + restarts the service |

## Key behaviours

**Exit codes:** `0` success · `1` server/API/decision error · `2` usage
error (missing file, invalid arguments).

**Registration:** `iowap-cli node register <host[:port]|url>` creates state
files itself and writes nothing on failure; re-registering a live identity
needs `--force` (409 otherwise).

**Auth:** every authenticated command reads
`~/.relay/iowap-agent.token`. On 401/403 the client reloads the file and
retries refresh/recovery, then backs off exponentially (10→160 s, cap
300 s) — see [operations](operations.md).

**Task submission:** `iowap-cli task submit --capability <cap> --payload '
<json>'` is the old spelling; current form is
`task submit --stage "<capability>:<json>"` with optional
`--priority`/`--owner`. Stage payload fields must match the capability's
`input_schema` (see [capabilities how-to](capabilities.md)).

**`task wait`** polls until the task is terminal and prints the result —
the scriptable building block for submit→wait workflows.

**`task list`** queries the relay task list with server-side
filters: `--submitted-by <node_id>`, `--owner <node_id>`,
`--status a,b[,c]`, `--since`/`--until` (ISO-8601, mapped to
`created_since`/`created_until`). Options are passed through to
`GET /relay/v2/scheduler/tasks` — the relay validates everything
(unknown status or bad timestamp → `422`; a non-admin passing a foreign
`--submitted-by`/`--owner` id → `400`). `--json` prints the full relay
payload; plain output renders `task_id  name  status  created_at
sender -> owner` newest first.

**`docs`:** flat slugs (e.g. `iowap-cli docs node-setup`, `docs
reference-api`) — the index shape and slug stability are a compatibility
contract; list without argument shows every served page.

**`update`:** self-update for the node **and** the installed MCP toolkit.
Source: **PyPI by default** (`--source auto` = PyPI JSON API, falling back
to the GitHub `wheel-vX.Y.Z` release when PyPI is unreachable; `--source
pypi`/`--source github` pin strictly). `update check` reports both wheels
(node + `iowap-client-mcp` when present); `update apply` upgrades them
(the toolkit in **its own venv**, discovered via the `iowap-mcp` binary —
PATH, `~/.local/bin`, well-known venv layouts, or the Hermes MCP
registration — a running MCP server reloads on the next client spawn, no
restart needed) and restarts the node daemon after the wheel changed.
Two honesty guarantees: the updater refuses editable installs
(`dir_info.editable` in `direct_url.json` — local-wheel installs stay
updatable), and when pip resolves nothing despite a newer PyPI JSON (its
simple index can lag PyPI's edge, TTL minutes) the result is a retriable
failure, never a lying success. `apply` with nothing to update is a clean
no-op success (rc 0).

**`mcp`** (`iowap-cli mcp install` / `iowap-cli mcp status`): installs and
verifies the MCP toolkit (`iowap-client-mcp`) into its own venv from PyPI
(default `~/iowap-client-mcp/.venv`, `--venv`/`IOWAP_MCP_VENV` to place it)
and reports the stdio command path as data — `status` shows discovery +
installed/PyPI versions read-only. Client-neutral by design: no wiring
into any MCP client happens here (Hermes, Codex, … register the command
path themselves). The toolkit stays visible to `update check/apply` via
the same discovery chain.

## Forward submission

`iowap-cli task submit` accepts `--forward-slot <slot>` (T-Forward): the
`--stage` capability is replaced by the relay's `forward`
pseudo-capability and the slot rides in the payload; the relay resolves
`(this node, slot) → target capability` from its forward-mapping table and
redirects submit-time — the `task_id` is returned as before. Relay
refusals are printed verbatim with an actionable hint and exit `1`; they
are never retried (bad configuration must be fixed). Slots: 1..64 chars
of `A-Za-z0-9_-`, per-node only. Never declare a `forward` capability in
a profile — the validator rejects it. Slot bookkeeping, rules and the
full refusal table: [capabilities how-to → Forward slots](capabilities.md#forward-slots-forward-routing).

```bash
iowap-cli task submit --stage 'agent.ai:{"prompt": "gate decision please"}' --forward-slot 2
# -> {"task_id": "T-…", "stage_id": "…", "status": "pending"}
```

## Verification

```bash
iowap-cli status
# -> worker_status.json content (status, auth state, last heartbeat)

iowap-cli server health --json
# -> {"health": {...}, "ready": {...}} — no credentials needed
```

## Related pages

- [reference](../reference/cli.md) — every command/flag, parser-generated
- [setup](setup.md) — install, register, first daemon
- [operations](operations.md) — daemon modes, maintenance, backoff
- [capabilities how-to](capabilities.md) — profiles behind `capabilities` commands
- [handler primitives](handlers/primitives.md) — the `hp` commands in depth
- [storage bridge](../storage/storage.md) — `bridge upload/download` flow