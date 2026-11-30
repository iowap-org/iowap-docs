# Host setup (universal node + bridge)

Turn a desktop into a self-contained IOWAP host: the **universal node**
runs as a Docker container — the dedicated **universal-node flavour
image** (built on top of the plain node framework image, see below) —
and a small native **bridge daemon** on the host
bootstraps that container, registers it against your relay, and exposes
host-side applications (first target: a local ComfyUI) to the fleet as
`host.*` capabilities. Windows-first, but it runs on any Docker host
(Docker Desktop on Windows/macOS, Docker Engine on Linux).

Current stack (2026-11 release set): container image
`ghcr.io/iowap-org/iowap-universal-node:latest` — node framework
**2.3.74** with the MCP multi-bearer surface (**14 tools**, agent
tokens with per-task binding; since 2.3.74 the dashboard carries
**agent-token config snippets with a per-client target dropdown** —
claude/codex/hermes/pi/opencode/custom — while the MCP endpoint card
shows status/rotation only, no primary bearer in any render) — and
and bridge daemon **bridge-v0.3.12**
(exec contract v1.1: the daemon is a *dumb executor*, it runs the spec
the node sends instead of resolving capability names; since T-048 the
manifest is a declaration and `health` is advisory — entries are never
gated away, failures report at run time; since T-054 the daemon runs a
**pre-exec interpreter check**: an unresolvable command head (python,
node, …) never starts and never retries — the task answers with a
qualified install hint instead of a silent 9009-exit, and script
capabilities automatically run in the `bridge` workspace subdir — see
[the capability section](#6-publish-host-capabilities-manual-checkbox-model);
since T-055 a command stored as a **stringified list** is refused
loudly at save and answers a terminal envelope on the daemon, since
T-056 the capability form pre-fills the interpreter per script
extension (dropdown) — see
[the capability section](#6-publish-host-capabilities-manual-checkbox-model);
since T-059 the bootstrap **browser hand-off waits for the container**:
the daemon probes the onboarding URL (~1.5 s apart, up to 5 checks)
before opening the browser and gives up with the copyable URL instead of
opening a dead tab — see
[the registration step](#4-register-the-node-in-the-web-ui); since T-049
the tray ships the
manual **Node upgrade** action, see
[updating the node](#7-updating-the-node-manual-from-the-tray)). The
image builds on the plain `iowap-node-base` framework image — the
flavour parts (the streaming-HTTP MCP surface, the bootstrap and — since
T-058 — the **dashboard/onboarding UI**) live in the
[`iowap-universal-node`](https://github.com/iowap-org/iowap-universal-node)
repo and get baked by CI.

**T-058 dashboard ownership split:** the node dashboard/onboarding UI
(port 7783) lives in the `iowap-universal-node` flavour (`mcp/` ≥ 0.1.4,
reaching the node daemons through the `iowap.node_ui` entry point) — the
plain `iowap-node` wheel (≥ 2.3.75) is **headless** and stops carrying
it, so a plain node install serves no UI and manages capabilities through
`iowap-cli`. Framework-only dashboard version notes below therefore
resolve as *universal-node image* notes.

The setup below needs no Docker CLI or GUI interaction: the daemon talks
to the Docker Engine itself and executes the
[`universal-node` compose profile](https://github.com/iowap-org/iowap-docker)
as its blueprint. Model background:
[nodes](../concepts/nodes.md) ·
[capabilities](../concepts/capabilities.md) ·
[MCP agent toolkit](../clients/mcp.md).

## 1. Install Docker

Docker Desktop on Windows (WSL2 backend) or Docker Engine on Linux.
Start it before the daemon: the daemon's bootstrap pings the engine
(named pipe on Windows, unix socket elsewhere) first and exits with an
"install or start Docker Desktop" message when it cannot reach it.

## 2. Download the bridge daemon

Grab the single executable from the releases of the
[`iowap-universal-node`](https://github.com/iowap-org/iowap-universal-node/releases)
repo — **GitHub Releases are the canonical channel** (public, hashable,
one release per `bridge-v*` tag). For Windows download:
`iowap-bridge-windows-amd64.exe`. Every asset has a sibling `.sha256`
file — verify before running:

```powershell
Get-FileHash .\iowap-bridge-windows-amd64.exe -Algorithm SHA256
# -> compare against the value in iowap-bridge-windows-amd64.exe.sha256
```

The running tray checks the same channel via the releases API and
notifies when a newer `bridge-v*` version exists. (Nextcloud
`Shared/iowap-bridge/` mirrors every release for convenience — it is the
private test channel, not the canonical one.)

The binary is unsigned: Windows SmartScreen shows a one-time warning on
first launch — "More info" → "Run anyway".

## 3. Start the daemon (bootstrap)

Run the `.exe`. On the first start the daemon bootstraps everything:

1. Engine check (see step 1).
2. If the `iowap-universal-node` container is not already running: image
   pull and container creation via the vendored `universal-node` compose
   profile — with the bridge token and a freshly generated MCP bearer
   injected as environment variables.
3. The onboarding web UI opens its port (see step 4). The daemon waits
   for it before the browser hand-off (probe rhythm ~1.5 s, up to 5
   checks, T-059): a still-starting container shows the give-up message
   with the copyable URL instead of a dead tab.

A later daemon start that finds the container already running skips the
bootstrap entirely — same container, no new tokens.

## 4. Register the node in the web UI

Open `http://127.0.0.1:7782` in the browser on the same host. The page
shows the container status and a small form: **node name** and **server
host:port**. The server field is pre-filled when mDNS discovery inside
the container finds an advertising relay; otherwise enter the relay
address (`host:port` or URL, e.g. `192.0.2.10:8788`).

Submit → the daemon runs `iowap-cli node register <server> --name <name>`
inside the container. From there the node takes over by itself: it
writes its config, starts heartbeating. While `pending`, an admin must
approve it (dashboard **Nodes → Approve** — see
[server admin](../server/admin.md)); after approval the node shows
`online` in the [dashboard](../server/dashboard.md).

## 5. MCP endpoint (operator bearer)

After a bootstrap the node serves the MCP endpoint on
`127.0.0.1:7781` (loopback-only) behind the **primary** bearer
(`iw_mcp_…`, operator access). The value is shown once during the
bootstrap; afterwards it lives in the container env
(`IOWAP_MCP_BEARER`) and the dashboard keeps the service running
against it without ever displaying it.

The node dashboard (universal-node image, flavour ≥ 0.1.4) renders **no client-config snippets
and no bearer** — the MCP endpoint card carries the service status,
Enable/Disable and the **Generate new Bearer** rotation plus one note:
clients configure themselves over **agent tokens** (next section) —
the primary bearer is operator access and belongs in no client config.
Rotating it restarts the MCP process with the new operator token while
every agent token keeps working, which is exactly why agents should
never ride the primary bearer.

What agents get: the curated IOWAP toolset over MCP — tool
reference and security boundary in
[MCP toolkit](../clients/mcp.md) (the HTTP transport variant,
**14 tools** including the capability-management tools).

## 5b. Agent tokens (per-agent MCP access)

Multi-bearer access: create one token per MCP client and configure that
client with its own token. The dashboard create form (universal-node
image, flavour ≥ 0.1.4)
takes a **target** from the dropdown — `claude`, `codex`, `hermes`,
`pi`, `opencode` or `custom` (default `claude`) — and an **optional
name**: leave it empty and the agent is named after the chosen target.

**Create** → the raw token is displayed **exactly once**, together with
the ready-made **config instructions for that target** (the toolset is
the HTTP-MCP surface, [MCP toolkit](../clients/mcp.md)) — copy both
into the client right away. The node stores only the token's SHA-256
hash (in the `iowap-agent-tokens` volume), a later render shows hashes
only, and re-submitting the same form by accident (browser refresh) is
answered with a note — no second token is minted.

The per-target instructions, shown once with the fresh token inside:

- **hermes** — one-liner, then run `/reload-mcp` (or start a new
  session):

  ```bash
  hermes mcp add iowap --url http://127.0.0.1:7781/mcp --header "Authorization: Bearer ***"
  ```

- **claude** (desktop / code, `mcpServers` JSON):

  ```json
  { "mcpServers": { "iowap": { "type": "http", "url": "http://127.0.0.1:7781/mcp",
      "headers": { "Authorization": "Bearer <agent-token>" } } } }
  ```

- **codex** (`config.toml` block):

  ```toml
  [mcp_servers.iowap]
  url = "http://127.0.0.1:7781/mcp"
  http_headers = { "Authorization" = "Bearer <agent-token>" }
  ```

- **opencode** (`opencode.json` — V2 schema `mcp.servers`, remote =
  Streamable HTTP, `oauth: false` because the endpoint uses header
  credentials only):

  ```json
  { "$schema": "https://opencode.ai/config.json",
    "mcp": { "servers": { "iowap": { "type": "remote",
      "url": "http://127.0.0.1:7781/mcp", "oauth": false,
      "headers": { "Authorization": "Bearer <agent-token>" } } } } }
  ```

- **pi** — generic MCP client settings: endpoint
  `http://127.0.0.1:7781/mcp` (HTTP/Streamable) with the header
  `Authorization: Bearer ***`; the live probe below verifies it.

- **custom** — any MCP client with Streamable-HTTP support: endpoint
  and header as above. The **live probe** checks the setup in two steps
  (the transport needs the initialize handshake first — its answer
  carries the `Mcp-Session-Id` every further call sends):

  ```bash
  curl -i -X POST http://127.0.0.1:7781/mcp -H "Authorization: Bearer ***" \
       -H "Content-Type: application/json" \
       -H "Accept: application/json, text/event-stream" \
       -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"probe","version":"1.0"}}}'
  ```

  ```bash
  curl -X POST http://127.0.0.1:7781/mcp -H "Authorization: Bearer ***" \
       -H "Mcp-Session-Id: <ID aus Schritt 1>" \
       -H "Content-Type: application/json" \
       -H "Accept: application/json, text/event-stream" \
       -d '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'
  # -> authenticated request succeeds; missing/wrong bearer gets 401
  ```

Semantics per token:

- Every agent task is **bound to its token**: `task_result`,
  `artifact_download` and `artifact_link` only answer for tasks that
  this agent submitted. A different agent asking for the same task
  gets the same “not found” answer as asking for a task that does not
  exist — ownership leaks nothing.
- **Capability management is opt-in per token** (`caps:manage` toggle):
  without the flag the capability create/update/publish tools answer
  “restricted for this token”.
- **Revoke** flips the token off immediately (401) and keeps the
  binding history in the store.

**Chained artifact flows (node ≥ 2.3.69):** an agent-owned artifact can
feed the agent's next task. When an agent task completes, the artifacts
its result pushed are recorded for that agent in the token store; the
agent's next task may pass a T-179 artifact envelope
(`{"__iowap_ref__": {"src": "artifact", "artifact_id": ...}}`) in the
stage payload, and the node hydrates it automatically: the referenced
artifact downloads (node credentials) into
`<workspace>/inputs/<artifact_id>/<name>` and the payload field rewrites
to `{"src": "path", "path": "inputs/..."}` — the capability receives
only the workspace path, never an artifact id. Ownership: the same agent
needs no prior `task_result` fetch (the completion record is enough); a
different agent referencing the artifact fails with "artifact '<id>'
not available for this submitter"; the primary bearer keeps full access.

The primary bearer stays untouched and keeps full access.

The agent-token store resolves `/data/agents` and **falls back to the
relay-dir store automatically** when that named volume is not writable
(typical for volumes created before the ownership fix) — token creation
keeps working without a manual fix; container images also bake
appuser ownership into the first-mount volume, so fresh installs create
the volume writable from the start.

## 6. Publish host capabilities (manual, checkbox model)

The node polls the daemon's manifest and detects provider capabilities
(e.g. `comfy.generate`). Publishing is **manual and per-capability**:
a newly detected or dashboard-created capability starts unpublished and
stays invisible to the relay until you publish it.

Health is **advisory** (T-048): the daemon keeps probing and a
`health: "down"` entry STAYS in the manifest — the node does not drop
it and a down status never unpublishes anything. What publishes is the
allowlist below; a command that cannot run reports its honest exec
error at run time (SPEC §5), never a silent success.

**Pre-exec interpreter check (bridge ≥ 0.3.10, T-054).** Before a
process capability runs, its command head must resolve on the host —
through the optional `interpreter:` entry field (a name or an absolute
path; it replaces `command[0]`) when set, otherwise through PATH (on
Windows the Store python manager's registered interpreters resolve
there like today, nothing is downloaded). A head that does not resolve
is **never started and never retried**: the task answers with a
terminal `missing_interpreter` envelope carrying the qualified hint
(and `attempted interpreter/command: …`), the Store alias stub
(exit 9009 / "Python was not found …") answers the same envelope with
its dedicated alias hint. The head → hint table:

| Head (pattern)                            | Hint in the exec envelope |
|-------------------------------------------|---------------------------|
| `python` / `python3` / `py` (incl. `.exe`) | interpreter not resolvable — install via Windows Store python manager (Settings → Apps → python) oder eine python-Location in PATH; alternativ `interpreter:` im providers-Entry setzen |
| `node` / `node.exe` (js scripts)           | Node.js not resolvable — `winget install NodeJS` oder `interpreter:` setzen |
| anything else                              | command '<head>' not resolvable — PATH/interpreter-Feld prüfen |
| relative script head missing in the workspace | script not found at <abs path> — re-upload via dashboard (capability edit → script upload) oder exe-workspace prüfen |
| Store alias stub (starts, exits 9009 / "Python was not found …") | Windows Store alias detected — real install via store-manager (Stubs deaktivieren in Settings → apps → app execution aliases) |

**Script capabilities run in the `bridge` workspace subdir (T-054/5).**
The dashboard's script upload stores scripts under
`<workspace>/bridge/scripts/`, while the daemon used to exec every
process command with cwd = workspace ROOT — a capability addressing
`scripts\…` therefore looked in the wrong directory (the
`systeminfo` CWD-mismatch). The node closes this automatically: every
create/edit whose command references `scripts\…`/`scripts/…` carries
`workspace: bridge` unless an explicit workspace is set, and the form
carries a **Workspace subdir** input (prefilled on edit) — an existing
un-scoped entry heals itself on the next edit. The daemon scopes the
exec cwd to `workspace root + spec.workspace` (self-creating), so the
uploaded scripts resolve. Hand-written `providers.yaml` entries can
set the same field directly; `node-cli capabilities create/update
--workspace` is the CLI spell.

**One script file per capability (universal-node image, T-054b).** Script
uploads no longer create versioned copies: the dashboard's script upload
and every capability edit overwrite the SAME file
(`<workspace>/bridge/scripts/<name>.<ext>` — fresh bytes, fresh mtime,
no `name.1.ext` sibling), and the capability version bump stays purely
in `providers.yaml`/on the relay side. An exec fired between two edits
therefore always finds the script file it references (the old
version-suffix flow could search a file the edit had not written yet).
Installs that carried the old pile (`systeminfo.1.py`,
`systeminfo.1.1.py`, `systeminfo.1.1.1.py`) collapse automatically on
the **first dashboard load**: the newest variant per base name is
written to the unversioned name, the older variants are deleted, and
`providers.yaml` commands referencing a collapsed file are re-pointed to
the unversioned name (`script files collapsed to unversioned names (N)`
in the log, once per process). Files whose base capability no longer
exists in `providers.yaml` are never touched.

**Commands are argv lists — stringified lists are refused (node ≥
2.3.73 / bridge ≥ 0.3.11, T-055).** The `command` value of a process
capability is a list of argv strings; a text field may hold anything it
can parse, but a paste of a whole list literal (`['python',
'scripts\\systeminfo.py']` — the repr that once reached the daemon as
`starting "['python'": exec: executable not found in %PATH%` and burned
all three retries) is rejected **loudly at save**: the form flashes
`command looks like a stringified list (…) — configure it as the
individual argv fields (interpreter / script path) or use script
upload; no JSON/repr lists in the command field` and nothing is written
(create and update both; a rejected edit leaves `providers.yaml`
byte-identical). The valid bracket-JSON form
(`["python", "scripts\\tool.py"]`) stays accepted — the dashboard
prefill and the script-upload response ride it, an ordinary
command line with quoted payload (`--arg "a, b"`, a JSON object
argument) keeps working. Should a mangled entry still reach the daemon
(hand-edited `providers.yaml`, an old store), it answers the terminal
`missing_interpreter` envelope
`command stored as a stringified list — edit the capability (fields or
script upload)` — no start, no retries — instead of the cryptic
exec-not-found chase.

**Interpreter dropdown (universal-node image, T-056).** The capability form
sets the interpreter **halbautomatisch per dropdown**: uploading a
script detects its extension and pre-fills the launcher segment of the
command (everything before the script path); the dropdown stays
editable and a change rewrites ONLY that launcher segment (script path
and trailing arguments survive); whatever you type into the command
field afterwards is what gets saved. Badges show availability —
„inklusive im Windows-Image" (bundled) vs. „installierbar (hint)".
The extension → launcher table:

| Script extension | Launcher (command prefix / argv) | Badge |
|------------------|----------------------------------|-------|
| `.ps1` | `powershell -ExecutionPolicy Bypass -File` | inklusive im Windows-Image |
| `.bat` / `.cmd` | `cmd /c` | inklusive im Windows-Image |
| `.py` | `python` | installierbar (hint) — resolves via the Windows Store **python manager** (Settings → Apps → python, T-054) oder PATH |
| `.js` / `.mjs` | `node` | installierbar (hint) — `winget install NodeJS`; fehlt node, trägt das `missing_interpreter`-Envelope den Hinweis |
| `.sh` | `bash` — *dezent (disabled)*: Windows-Flavor bash = WSL-only; Linux hosts get an OS-aware list later | installierbar (hint) |
| `.vbs` / cscript (JScript) | **not offered** (deprecated — the upload allowlist rejects them) | — |
| unknown (`.exe`, others) | manual — the command stays as typed; for interpreters outside the list the **`interpreter:` field** (T-054) is the escape hatch (a name or an absolute path) | — |

The dropdown is **pure UX**: nothing in the exec path gates on it (the
T-054 rule stands — class hints, no script-type whitelist), and hand
entries keep winning. Note: the ps1 launcher writes the proven
T-030 upload form `powershell -NoProfile -ExecutionPolicy Bypass
-File <script>` — `-NoProfile` rides along so the same launcher shapes
upload prefill and dropdown rewrite.

On the dashboard's capability table every row carries a **checkbox**
showing the current published state. Tick the capabilities that should
go live, untick the ones that should be pulled back, then press
**“Update Capabilities”** — one call applies the whole set and flashes
`published: N, unpublished: M, unchanged: K`. Programmatically the same
works via `capability_publish(published=true/false)` on the MCP
service surface.

Under the hood every publish change (and every capability
create/edit/delete) automatically recomposes the active `node.yaml`
from the allowlist-filtered entries — the daemon gets a reload, and
the relay receives the new full capability list on the next heartbeat.
Because the worker heartbeat is a **full replace**, pulling a
capability back deletes it from the relay's discovery automatically.

**Legacy baked entries normalize themselves (universal-node image,
T-054-era normalization, T-058 re-gated to the flavour).** If your
`node.yaml` was recomposed by an older node release and still carries a
provider entry under its published `host.*` name without the
`bridge`/`bridge_name` router fields, the node recognizes that legacy
form on load (`legacy baked bridge entries normalized (N)` in the log)
and the next publish change rewrites it into the current
routing-complete form — no manual edit of the config needed. A stale
entry of that shape used to make every manifest poll skip its own
capability (`bridge cap <name> skipped — collision with existing
capability 'host.…'`): the node advertised it but no claim ever
dispatched, so owner-pinned tasks stayed pending forever. The poll now
refreshes a same-cap entry in place (`bridge cap <name> refreshed from
manifest`) and claims flow again; a genuine local capability
(`claimable: true` with a `handler`) still wins the namespace rule and
is never regenerated.

Underlying config (inside the container at `~/.relay/node.yaml`; the
state volume keeps it across restarts):

```yaml
bridge:
  url: http://host.docker.internal:7780
  token: ""
  workspace: /workspace
  allowlist: ["comfy.generate", "host.sysinfo"]   # the publish state
  poll_interval: 60
```

A legacy `bridge:` block with `auto_publish: true` and an empty
allowlist is migrated once on the first bridge-block write after the
update: the allowlist is seeded with the then-current capability names
and `auto_publish` turns off — the live state is conserved, from then
on everything is manual. `auto_publish` itself stays a valid opt-in
flag for local-handler profiles.

## 6b. Budget and busy (node dashboard)

The dashboard's **Budget & Busy** section:

- **Budget** — an accounting budget (set 10, 100 or whatever your
  scale is). Every completed capability task adds its `cost` to a
  persistent meter shown as `used N / budget B (P%)` next to a
  reset button. The budget also feeds the claim-admission axis, so
  the value is never silently disarmed. No automatic busy at 100% —
  the switch below is yours to flip.
- **Busy switch** — a manual override that persists in the config and
  rides every heartbeat: while busy the node claims nothing and shows
  `busy` in the fleet; switching it off reverts to `idle`.

## 6c. Forward slots (define + routing)

Forward slots let a service address one of this node's capabilities by
a stable name instead of a concrete task. In the dashboard's forward
section you **define** slots directly (label, typed
`forward`/`text`/`bool`, value and ref fields for typed slots) — the
definition lands in the `forward_slots` section of `node.yaml` and
rides every heartbeat. The `(node, slot) → target_capability`
mappings are maintained by an admin on the relay side; full semantics
(including which slots are routable and how a mapped submit reaches a
pinned target): [forward routing](../concepts/forward-routing.md)
— slots as the service side of the nodes.

## 7. Updating the node (manual, from the tray)

Since bridge-v0.3.9 the tray menu carries **“Node upgrade…”** (v1 is
manual on purpose — there is no auto-upgrade scheduler). The item is
**enabled only when the digest check found a difference** between the
pulled `ghcr.io/iowap-org/iowap-universal-node:latest` and the
registry's current digest: the check runs once at tray start, with
every **“Check for updates”** click, and again after a finished
upgrade — an unknown state never enables the action.

**Flow:** click **Node upgrade…** → confirm dialog → two compose steps
on the same vendored compose profile the daemon already executed at
bootstrap (no second, drifting copy):

1. `docker compose pull` — brings the image to the registry digest.
2. `docker compose up -d` — compose recreates the service on the image
   change.

The sequence is atomic at the pull boundary: a failed pull never
reaches the recreate — the running container stays untouched (a clean
message box reports the failure, the details live in `daemon.log`). The
per-step progress („pull OK → recreate OK → new digest“) shows as tray
status lines and in the daemon log.

**What survives the recreate:** the node's registration and `node.yaml`
(including the bridge block, publish allowlist and slots) on the
`universal-node-state` volume, the agent tokens on the
`iowap-agent-tokens` volume, everything under the shared workspace bind,
and the injected MCP bearer — the daemon re-resolves the tokens the
container already runs with, so the recreate never rotates them.

**What interrupts:** running MCP sessions go down with the old
container (the confirm dialog says so) — agents reconnect with their
bearer; in-flight exec tasks fail honestly at the relay side.

**Rollback:** the old image stays in the local Docker cache — the
rollback is a recreate with the old digest tag (retag it and
`docker compose up -d` again by hand); there is no automatic undo.

**The exe is a separate channel:** the daemon itself updates via the
GitHub release channel (section 2) — the tray's exe check stays purely
informational, there is no exe auto-download.

## Ports

All three ports are loopback-only — reachable from this host, never from
the network:

| Port | Purpose | Binding |
|------|---------|---------|
| 7780 | Bridge manifest/exec API (node container → daemon) | `127.0.0.1` |
| 7781 | HTTP MCP endpoint (agents → node container) | `127.0.0.1` |
| 7782 | Onboarding web UI (browser, this host) | `127.0.0.1` |

## Environment variables

Daemon-side settings (set as ordinary environment variables before
starting the daemon). The two tokens are injected into the container
under the same names at bootstrap — you never set them by hand:

| Variable | Required | Default | Purpose |
|----------|----------|---------|---------|
| `IOWAP_BRIDGE_TOKEN` | yes | — | Bearer token for the bridge API; fail-closed — the daemon exits without it. Injected into the container at bootstrap. |
| `IOWAP_MCP_BEARER` | no | generated | MCP bearer for agents. Generated by the daemon at container creation, injected into the container, displayed once (step 5). |
| `IOWAP_MCP_PORT` | no | `7781` | MCP port shown in the UI snippets (the real mapping lives in the compose profile). |
| `IOWAP_WORKSPACE_DIR` | no | `./workspace` | Workspace root shared with the container (mounted at `/workspace`) — artifact hand-off. |
| `IOWAP_COMFYUI_URL` | no | `http://127.0.0.1:8188` | ComfyUI base URL for the host-side provider. |
| `IOWAP_COMFYUI_CMD` | no | — | Optional command to (re)start ComfyUI when its health probe fails. |
| `IOWAP_BRIDGE_PORT` | no | `7780` | Bridge API port (loopback only). |
| `IOWAP_UI_PORT` | no | `7782` | Onboarding UI port (loopback only). |

## Verification

```bash
docker ps --filter name=iowap-universal-node --format "{{.Names}} {{.Status}}"
# -> iowap-universal-node   Up ...
```

- Web UI on `http://127.0.0.1:7782` shows the container running and the
  registered node name.
- The node appears `online` in the dashboard; the daemon log line
  `bridge: published host caps: …` confirms opt-in publishing worked.
- The MCP probe from step 5 answers without `401`.

## Troubleshooting

| Problem | Solution |
|---------|----------|
| Daemon exits with "install or start Docker Desktop" | The engine check failed — start Docker Desktop (or Docker Engine) and run the daemon again. |
| Container image is stale after a stack update | Tray **“Node upgrade…”** (enabled on the digest diff, asks to confirm — see [updating the node](#7-updating-the-node-manual-from-the-tray)) runs `docker compose pull` + recreate for you — or by hand: `docker compose -f universal-node/docker-compose.yml pull && up -d`; the daemon pulls `ghcr.io/iowap-org/iowap-universal-node`, which carries the current node framework and MCP surface. |
| `host.*` capability does not appear | Publishing is manual: tick the capability row and press **“Update Capabilities”** on the dashboard (or create a `bridge.allowlist` entry). A legacy block with `auto_publish: true` and an empty allowlist migrates itself on the first bridge-block write — otherwise the node logs detected-but-unpublished caps. |
| Checkbox publish “didn't take” | The batch needs node ≥ 2.3.65 (the recompose pipeline lives in the wheel) — check `pip show iowap-node` inside the container after pulling the image. |
| Agent A does not see agent B's task results | Per-task binding is by design — `task_result`/`artifact_download` of another agent answer `not_found`. Use the primary bearer for operator-wide read access. |
| Node stays `pending` | Admin must approve it — dashboard **Nodes → Approve** ([server admin](../server/admin.md)). |
| MCP bearer lost / never copied | One-time display for the primary bearer — recreate the container to rotate. Agent tokens (5b) can be created/revoked freely in the dashboard instead. |
| `401` from the MCP endpoint | Wrong or missing bearer in the agent config — compare against the agent token from section 5b or the bootstrap snippet (primary bearer). |
| Relay not found in the UI form | mDNS discovery found nothing — type the relay address manually, or check that the relay advertises mDNS. |
| A script capability fails with `missing_interpreter` | The command head does not resolve on this host — read the hint in the task envelope (`python` → Store python manager, `node` → `winget install NodeJS`, else PATH/`interpreter:` field). A `Windows Store alias detected` line means the Store stub answered instead of a real interpreter: install python for real (the stubs disable in Settings → Apps → App execution aliases) or set the `interpreter:` field. A task failing `script not found at <abs path>` means the script file is not in the workspace — re-upload it via the dashboard (capability edit → script upload); the capability runs in the `bridge` workspace subdir (auto-set on every command touch). A task failing `command stored as a stringified list — edit the capability` means the command value is a whole list literal (a repr/JSON paste) instead of argv fields — edit the capability: separate fields or script upload (T-055; the form refuses that shape at save, the envelope is the honest echo for entries predating it). |

## Related pages

- [MCP toolkit](../clients/mcp.md) — the agent-facing toolset (stdio and HTTP transport)
- [node setup](setup.md) — the classic host-native node installation
- [capabilities how-to](capabilities.md) — profiles and publishing
- [server docker](../server/docker.md) — relay in a container
- [iowap-bridge-daemon](https://github.com/iowap-org/iowap-bridge-daemon) — daemon repo (release binaries, manifest/exec contract)
