# IOWAP Documentation

Setup guides, concepts, API reference, and node documentation for the
[IOWAP](https://github.com/iowap-org/iowap) ecosystem — everything needed
to run a relay, connect a node, or build capabilities.

> **Project status:** IOWAP is a single-operator project (bus factor 1).
> The code and the docs are public and MIT; the decision history lives in
> the maintainer's private project boards, not in this repo.

## Find your path

| I want to… | Start here |
|------------|-----------|
| Run a node | [getting-started §1](getting-started.md) → [node/setup](node/setup.md) |
| Run a relay server | [getting-started §2](getting-started.md) → [server/setup](server/setup.md) (source) · [server/docker](server/docker.md) (container) |
| Understand the system | [concepts/overview](concepts/overview.md) |
| Build a capability / handler | [concepts/capabilities](concepts/capabilities.md) → [node/capabilities](node/capabilities.md) → [node/handlers/contract](node/handlers/contract.md) |
| Automate my home | [node/integrations/home-assistant](node/integrations/home-assistant.md) |
| Drive the fleet from an agent desktop | [node/integrations/hermes](node/integrations/hermes.md) |
| Give any MCP-speaking agent a toolkit | [clients/mcp](clients/mcp.md) |
| Turn a desktop into a node host (universal node + bridge) | [node/universal-setup](node/universal-setup.md) |
| Script against the API | [reference/api](reference/api.md) |
| Look up a term | [concepts/glossary](concepts/glossary.md) |

## Structure

```
getting-started.md            # Scenario-based entry point (9 reader paths)
concepts/                     # WHY/WAS — one page per model term
├── overview.md               #   What the relay is, positioning
├── nodes.md                  #   Node model, heartbeat, statuses
├── capabilities.md           #   Routing keys, naming, ladder
├── tasks.md                  #   Task/stage lifecycle, status system
├── a2a-bridge.md             #   Agent-to-agent via the bridge-adapter file contract
recipes/                      # HOW — capability recipes (one skeleton, many patterns)
├── index.md                  #   The skeleton + pattern catalog from the live deployment
├── wrap-http-service.md      #   HTTP service → capability (stt.ai/tts.ai/paperless.*)
├── wrap-local-binary.md      #   Local binary → capability + artifact return (mflux)
├── long-running-inference.md     #   video.gen.native pattern: lease + progress notes + artifact
├── long-running-orchestrator.md #   flow.run pattern: long_run lease + forward slots + fan-out
└── agent-to-agent-chat.md    #   a2a.inbox + bridge adapter = agent chat
├── flow.md                   #   Flows: dumb-Kanban orchestration via flow.run
├── tokens.md                 #   Credential families
├── artifacts.md              #   Transfer ladder (inline/artifact/bridge)
├── observability.md          #   /health /ready /metrics, logs
├── security.md               #   Boundary model
└── glossary.md               #   Verbatim terminology (page titles bind to it)
server/                       # Relay operations
├── setup.md  admin.md  dashboard.md  docker.md  database.md
node/                         # Node operations + framework
├── setup.md  operations.md  config.md  tokens.md  capabilities.md  cli.md
├── universal-setup.md        #   Host setup: universal node container + bridge daemon
├── handlers/                 #   contract.md (envelope I/O), primitives.md (hp put/get)
└── integrations/             #   home-assistant.md, hermes.md
federation/                   # Cross-relay bridging — V1 implemented; pending: envelope_v2_only cut-over + key rotation
└── concept.md
clients/                      # Consumer-facing client toolkits
└── mcp.md                    #   MCP stdio toolkit for AI agents (clients/mcp)
flow/                         # Orchestrator node (flow.run)
└── runner.md                 #   deployment, catalog/history, submit+run flow.run
storage/                      # NAS storage node
├── storage.md  qnap.md
reference/                    # Look-up material
├── api.md                    #   Endpoint reference (openapi.json = machine source)
├── forward-routing.md        #   Forward-routing look-up (typed slots, pin, binding, error codes)
├── database-backends.md      #   DB layer internals, adding a backend
└── design-board.md           #   Historical design records
```

## Page-contract (for writers & AI consumers)

Every page is human-readable **and** machine-predictable:

- Reserved section skeletons per page type: Concepts use
  `What it is / How it works / What it is NOT / Related pages`; ops pages
  use numbered Steps + `Verification` + `Troubleshooting`. Section names
  are stable anchors.
- Titles use [glossary](concepts/glossary.md) terms — one vocabulary for
  humans and machines.
- Commands: one command per code block with expected output as `# -> `
  comments.
- Status quo only — no task ids or phase numbers; history lives in git
  and the boards. Not-implemented features live only in
  `federation/` and clearly marked boxes.
- New pages must be added to `llms.txt` (see
  [CONTRIBUTING](CONTRIBUTING.md)).

This documentation is served live by every relay at
`/relay/v2/docs/` (index: `/relay/v2/docs`) — slugs are stable:
path relative to `docs/`, `/` joined with `-`.

## Repos

| Area | Repo |
|------|------|
| Meta + integration guide | [iowap-org/iowap](https://github.com/iowap-org/iowap) |
| Relay Server | [iowap-org/iowap-server](https://github.com/iowap-org/iowap-server) |
| Node Framework | [iowap-org/iowap-node](https://github.com/iowap-org/iowap-node) |
| Storage Node | [iowap-org/iowap-storage](https://github.com/iowap-org/iowap-storage) |
| Document Management Node (Paperless-ngx) | [iowap-org/iowap-paperless](https://github.com/iowap-org/iowap-paperless) |
| Flow Runner (orchestrator node) | [iowap-org/iowap-flow](https://github.com/iowap-org/iowap-flow) |
| Home Assistant App | [iowap-org/iowap-ha](https://github.com/iowap-org/iowap-ha) |
| Federation Node (cross-relay) | [iowap-org/iowap-federation](https://github.com/iowap-org/iowap-federation) |
| MCP Agent Client | [iowap-org/iowap-client-mcp](https://github.com/iowap-org/iowap-client-mcp) |
| Hermes Integration | [iowap-org/iowap-hermes-integration](https://github.com/iowap-org/iowap-hermes-integration) |
| Docker Images | [iowap-org/iowap-docker](https://github.com/iowap-org/iowap-docker) |
| Documentation | [iowap-org/iowap-docs](https://github.com/iowap-org/iowap-docs) |

## License

MIT — see [LICENSE](LICENSE).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) — the page-contract, style rules,
and the pre-commit checks.