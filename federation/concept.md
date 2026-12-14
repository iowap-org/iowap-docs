# Federation

> **Status:** V1 implemented — forward path, pairing-gated handshake, envelope v2 (secretstream hybrid), sync and async result returns, grants and bilateral fair-use.
> *(Canonical status string — use it verbatim in every repo's README and
> status block; the detailed table lives in the iowap-federation repo.)*
> The federation node ships in
> [iowap-org/iowap-federation](https://github.com/iowap-org/iowap-federation)
> (implementation notes + status table: its `docs/federation.md`).
> Implemented across the 2026-12-12/13 roadmap run: the address model and
> manifest gate, the pairing-gated handshake (approve per hello, keys
> pinned only after approval), the capability-exchange heartbeat (deduped
> per interval), envelope v2 (PyNaCl secretstream hybrid sealed at the
> outbox write point, v1 dual-read, plaintext fallback closed),
> namespacing and schema-hash pinning, grants and bilateral fair-use
> (budget per cluster and capability, queue with deadline, enforcement on
> by default), and both return legs (sync reply, async results with
> persist-and-poll).
> Pending: rollout decision (envelope_v2_only cut-over) and key management (rotation/compromise handling). Framework-internal APIs for developing against the
> node framework: its `docs/framework-ref.md`.

## What it is

A **Federation Node** bridges capabilities between two or more relays.
It is not a special node type — it is a normal node heartbeating the
`federation` capability. When connected to a remote relay it imports
remote capabilities and offers them locally, or exports local
capabilities to the remote relay.

The node has two strictly separated sides:

- **Relay-side (inward)** — behaves exactly like a normal node: heartbeats,
  claims, completes. Exposes only the imported remote capabilities; the
  local relay sees just another node and learns none of the federation
  internals.
- **Fed-side (outward)** — an encrypted channel to other federation nodes;
  forwards tasks to them or receives tasks from them. Transport-agnostic
  by design (candidate transports: HTTP, store-and-forward over email,
  peer-to-peer); task payloads cross as message envelopes with
  end-to-end encryption — intermediate relays stay clueless, in
  keeping with the system's pass-through principle.

Capability names imported from remote relays are namespaced —
`federation:<cluster-id>:<capability>` — so local routing never collides
with local capabilities. The reading rule: without the prefix the name is
local, with the prefix it belongs to exactly one remote cluster. Routes
(`<transport>~<recipient>`) remain display metadata and never enter the
capability name. Both result return legs are implemented: a reply
envelope completes the claimed stage even when the sending node has
restarted (durable correlation), and results flow back as their own
message — a result that arrives with no open stage is persisted and
stays pollable instead of being dropped.

Security-wise the two sides never share credentials: the federation node
holds one token per relay it belongs to, and fed-side links authenticate
with long-lived node keys pinned during the pairing handshake, not
runtime tokens.

## The node tail and the worker part

Every node is the same two-part construct. The split matters because the
**tail is identical across all node types** and the **worker part is what
makes a node specific**:

- **Node tail** — the part every node has: the heartbeat to its relay, the
  credential handling, task in and task out. Same shape for a storage node,
  a flow node, a home-assistant node or a federation node.
- **Worker part** — what actually performs work: the scripts it runs, the
  interfaces it talks to. This is what differs per node type. The
  home-assistant node is a particularly elaborate example of a worker part:
  it speaks to a supervisor API, manages services, and carries a domain
  model of its own.

A federation node is not a new node type in this sense: its tail is the
standard node tail, and its worker part additionally carries the fed-side
channel. That is why federation is described as "a normal node that also
bridges" — the tail grows no federation special case.

**Why it matters:** the tail is what the relay sees, so the tail is what
the heartbeat reports. The worker part is what the operator configures
locally. A configuration change only needs to be reported to the server
when it changes something the **relay** must know about — the worker part
never does. A federation node extends only the tail's reporting, with the
federation-specific view: which recipients it can address, which of its
own capabilities are exposed to federation, and which remote capabilities
it wants to import.

## Transports are channels, not partners

A federation node knows no remote relay endpoints. It knows the
**registered transports** — e-mail, a messaging service, a shared folder —
and addresses a recipient on one of them:

```
email~peter@icloud.com
nextcloud~peter
```

A transport is registered by dropping a manifest into the federation root;
the presence of the file means registered, removing it means unregistered.
The per-transport directories (inbox, outbox, status, media) appear
automatically on registration.

The outbox file **is** the message to the recipient. The task travels as an
attachment inside an encrypted file, so the transport never needs to
understand the payload and never holds a key. Each transport declares its
own limits — e-mail attachments are far smaller than a shared folder — and
the node must know that limit *before* routing, otherwise it routes a task
the transport structurally cannot accept. A task that exceeds the limit is
a terminal condition, not a retryable one.

**The consequence:** encryption belongs to the message, not to the
transport. A transport moves opaque bytes. This is what lets any
asynchronous transport work without re-implementing crypto per transport.

## Grants: three decisions, three owners

The topology is strictly `Server A ↔ FedNode A ↔ FedNode B ↔ Server B`.
There is **no server-to-server communication** — each server talks only to
its own federation node. That keeps the relay clueless by construction and
makes federation a **two-sided consent** without a central arbiter.

```
 NovaForge A          Server A            FedNode A           FedNode B           Server B
      │                   │                   │                   │                   │
      │ image.mflux       │                   │                   │                   │
      │ released for fed  │                   │                   │                   │
      │───────────────────►                   │                   │                   │
      │                   │ "I offer this,    │                   │                   │
      │                   │  I know           │                   │                   │
      │                   │  cluster B"       │                   │                   │
      │                   ◄───────────────────│                   │                   │
      │                   │ admin grants      │                   │                   │
      │                   │ image.mflux       │                   │                   │
      │                   │ → cluster B,      │                   │                   │
      │                   │ 1 task/hour       │                   │                   │
      │                   │          "what is │                   │                   │
      │                   │     released, for │                   │                   │
      │                   │            whom?" │                   │                   │
      │                   ◄───────────────────│                   │                   │
      │                   │ image.mflux →     │                   │                   │
      │                   │ cluster B,        │                   │                   │
      │                   │ 1 task/hour       │                   │                   │
      │                   │───────────────────►                   │                   │
      │                   │                   │───────────────────►                   │
      │                   │                   │                   │ "image.mflux?"    │
      │                   │                   │                   │───────────────────►
      │                   │                   │                   │                   │ admin B
      │                   │                   │                   │                   │ subscribes
      │                   │                   │                   ◄───────────────────│
      │                   │                   │                   │ available         │
      │                   │                   │                   │ in cluster B      │
```

Three decisions, three owners — the effective rule is their intersection:

| Decision | Owner | Means |
|---|---|---|
| **Expose** | node operator (A) | which local capabilities may leave via federation |
| **Grant** | server operator (A) | which remote side may use them, and with what limits |
| **Subscribe** | node operator (B) | which remote capabilities to import |

This is the same split the [forward routing](../concepts/forward-routing.md)
feature already uses: the node declares, the server assigns, the node
enforces. The declaration is node-owned, the assignment is admin-owned, the
enforcement is node-owned.

**Enforcement follows visibility.** The server does not see the tasks, so
it can only *declare* a limit — the federation node enforces it. Limits
therefore belong to the granting relationship, not to the capability in
isolation: "one task per hour" is a statement about a capability *towards a
particular remote side* — the consuming cluster is part of the grant;
the transport and the route are not.

**A limit is a budget, not a slot.** With asynchronous transports a task
can run for minutes; a "max one at a time" rule would let a single long
task block the channel. "One task per hour" therefore means *one start per
hour*, regardless of how long the task then runs.

## Roadmap

The path has one rule: **every step ends in a test, and a step is not done
until that test passes.** Each step below names what has to be true
before moving on — the test, not the intent, is the milestone.

**Status: steps 1–5 are implemented** (2026-12-12/13 roadmap run — see
the status block above). What remains is the `envelope_v2_only` cut-over
and key management — owner decisions from the status block, not roadmap
steps. The sections below keep the tense in which each step was planned.

The ordering is driven by one constraint: *a federation node that cannot
express **who may use what** is not usable in production.* But before
trust can be expressed, two nodes have to be able to talk to each other at
all — and today they cannot do that without the operator copying keys by
hand. So the path starts with the connection, not with the transport.

### 1. The address model, and the handshake

**First the address model changes.** A node currently knows *peers* — a
configured remote endpoint with a token. It should know *recipients*: a
person addressable over several transports, each with its own route, with
one key belonging to the person rather than to the transport. The peer
concept goes away entirely, and the transport that used to be tied to a
peer becomes a plain wrapper over a directory.

That change is a precondition, not a detail: everything below addresses
recipients, and the handshake needs a key that belongs to a recipient.

**Then the handshake.** Two federation nodes did not introduce
themselves when the roadmap was written: the operator generated a
keypair on one side, copied the public key into the other's
configuration by hand, and the listener authenticated with a bearer
token from a configured list. There was no handshake, and the only
message types were *task* and *result*.

**The pairing gate.** A hello names a transport and a partner — every
hello is its own approval decision, per transport times partner, not per
registered transport. The hello carries the cluster id and the sender's
key fingerprint; the federation node reports the pairing request to its
relay, and the relay operator approves it in the dashboard the same way
node self-registration is approved. The relay flips an administrative
state and returns the decision in the heartbeat response; it never
holds or exchanges keys. Only after approval does the federation node
pin the keys and complete the handshake. A second channel arriving with
the same cluster id and the same fingerprint is an attach request —
another approval, but it binds to the existing cluster identity and
opens no second budget. The same cluster id with a different fingerprint
is a spoof alarm, never an attach.

**What step 1 adds:**

- **A handshake between FedNode A and FedNode B** — a key exchange. The
  public keys are exchanged and pinned, so the pairing no longer depends
  on the operator moving bytes between two configurations by hand. The
  handshake is authenticated: it is the first thing that must not be
  forgeable, because everything after it inherits its result.
- **A regular capability exchange** — afterwards, and on a fixed
  interval, the two nodes exchange what they can do. This heartbeat
  carries the capabilities, the routes they are reachable under, and the
  grant state, and it travels **encrypted**, like every other message on
  the channel. It is the same channel as the tasks, not a second one.
- **The exchange is what the grant model needs.** A grant names a
  capability towards a particular side; both sides have to know the same
  capability set for that to mean anything.

**Where it lands:**

- *Fed-side (federation node)* — a handshake message type, a key-pinning
  store, the capability-exchange heartbeat, and the transport-independent
  channel it rides on.
- *Node-side (the node framework)* — the node's own configuration gains
  the federation pairing and the keys, and the node reports the pairing
  state the way it reports everything else.
- *Server-side (the relay)* — the relay does not participate in the
  handshake. It stays the place where a pairing is *permitted* and where
  a grant is *recorded*; it never sees the handshake or the capability
  exchange itself. The relay's part is to carry the administrative state:
  who is paired with whom, and what is released.

**Test before moving on:** two federation nodes, configured against each
other, complete a handshake through the pairing gate — every hello
approved in the relay dashboard, no manual key copy anywhere in the
setup — exchange capabilities encrypted, and a capability granted on
one side shows up on the other.

### 2. One real transport, and encryption in the envelope

The transport is the reason the whole thing exists — an asynchronous
channel that moves an encrypted attachment. Today only the HTTP path
exists, and it is the one path that does not demonstrate the point.

The wrapper contract comes first, then one genuinely asynchronous
transport (e-mail or a shared folder) proves the model: the node
addresses `<transport>~<recipient>`, the transport moves opaque bytes, and
the node never needs to know what is inside.

That forces the encryption to move. The message is encrypted when it
*leaves the transport* today, so on a store-and-forward channel the file
is readable in transit — the encryption has to belong to the envelope, and
the node has to write the outbox already encrypted.

The scheme has to change with it. The legacy one was a symmetric
key-agreement scheme: both sides had to already know each other's keys,
which is exactly what an asynchronous channel cannot assume. A
recipient-keyed format is the natural fit for a channel where the sender
knows the recipient's public key and nothing else — and the handshake from
step 1 is what makes such a key available in the first place.

This is also what makes the size limits work: an encrypted format that
streams has no payload ceiling of its own, so the limit can live in the
transport manifest where it belongs instead of being dictated by the
crypto layer.

**Test before moving on:** a task reaches a remote node over a channel
with no API, and the file sitting in the transport is unreadable without
the recipient's key.

### 3. Namespacing, and pinning with it

Capability names imported from a remote side must not collide with local
ones. Implemented as one piece with pinning: a remote `image.mflux` and
a local `image.mflux` are different names, so a node can offer both
without one shadowing the other.

The form is fixed: `federation:<cluster-id>:<capability>`. The name never
carries a transport or an address — routes stay `<transport>~<recipient>`
and remain display metadata, because the grant key is the pair of cluster
and capability: switching transports must not open a second budget, a
capability reachable over several routes is one capability, and pinning
binds to a stable name that survives a host move. Imported names are
taken over verbatim and case-sensitively — a remote `image.flux3-HQ` is a
different implementation from a local `image.generate.flux3-hq`, not a
variant to normalize.

The interface fingerprint that makes drift detectable travels alongside
the capability in the envelope, and the imported value is pinned against
it at import — drift invalidates only that instance until the pinned
shape returns, and a task envelope whose fingerprint disagrees with the
pin is rejected at the listener. Namespacing and pinning shipped as one
piece: the unique name is the same name the pin binds to.

**Test before moving on:** importing a capability never shadows a local
one, and a remote capability whose shape changed is rejected rather than
silently misused.

### 4. Grants — who may use what

The trust model, described in
[Grants](#grants-three-decisions-three-owners) above. Three decisions,
three owners: the node operator **exposes** a capability, the server
operator **grants** it to a particular side with limits, the receiving
node operator **subscribes** to it. All three must agree.

Two properties make this tractable:

- **Enforcement follows visibility.** The server does not see the tasks,
  so it can only declare limits — the node enforces them. No new
  enforcement surface in the relay.
- **The grant mirrors the forward-routing split** that already exists:
  the node declares, the server assigns, the node enforces. The pattern
  is proven in the product.

The grant model is decided and broken into board rows: the federation side
carries the handshake, the capability exchange, the grants themselves and the
namespacing; the relay side carries the pairing and the grant bookkeeping.

**Test before moving on:** a capability can be offered to one side with a
limit, and neither side can widen that limit on its own.

### 5. The asynchronous return leg

The result path exists and the correlation is durable — a reply that
arrives after the sending node restarted still completes its stage.
The asynchronous form is implemented as well: results travel back as
their own message over the same sealed channel — a resolvable
correlation completes the stage, and a result arriving with no open
stage is persisted into `state.db` and stays pollable instead of being
dropped, never only as a direct answer to the request the sender is
still waiting for.

**Test before moving on:** a forwarded task returns its result over the
same asynchronous channel, whenever it arrives.

### 6. Growth

Only after the trust model is explicit does the topology become
interesting:

- **Mesh-wide pin sharing** — each node pins the schema hash per
  capability at import and rejects a drifted task locally; a shared view
  of which peer still serves the old shape does not exist.
- **Back-pressure** — queue depth and load-based routing, so a
  congested side does not absorb work it cannot serve.
- **P2P discovery** — the mesh as a search space for
  capabilities.
- **Channel model / gateway** — a federation node as an open
  gateway rather than a relay bridge.

**Test before moving on:** a node can find and reach capabilities across a
mesh, under an explicit grant.

### What is deliberately not on the path

- **Automatic trust** is never on the path, at any step.
- **A relay-to-relay protocol** is never on the path — the relays stay
  clueless by construction, and the handshake happens between nodes, not
  between relays.
- **A universal channel model** is last, not first: the channel
  abstraction exists so the *grant* model can be transport-independent,
  not so every channel can be supported.
- **The relay does not join the handshake** — it records permissions and
  grants, it does not introduce nodes to each other.

## What it is NOT (even once implemented)

- **Not a shared task queue** — a forwarded task is executed on the
  remote relay's normal scheduler; the origin relay only observes
  result state through the federation node.
- **Not automatic trust** — every remote capability import is an explicit
  subscription decision by the operator.
- **Not a relay-to-relay protocol** — federation runs through nodes on
  both sides; the relays themselves never talk to each other (keeps the
  relay clueless by construction).
- **Not a transport-aware node** — a transport is a file channel with no
  knowledge of the payload. The node addresses `<transport>~<recipient>`;
  the transport sees opaque bytes.

## Related pages

- [overview](../concepts/overview.md) — where federation sits in the landscape
- [capability model](../concepts/capabilities.md) — subscription/namespacing basis
- [forward routing](../concepts/forward-routing.md) — the declare/assign/enforce
  split that grants mirror
- [nodes](../concepts/nodes.md) — node model, heartbeat, node tail
- framework-internal APIs for implementing the node live in the
  iowap-federation repo (`docs/framework-ref.md`) — kept with the code
