# Forward Routing

Forward routing lets one node hand its stage to another capability without
knowing which node will execute it: the submitter targets the relay-side
pseudo-capability `forward` with a slot name, and the relay rewrites the
stage to the target capability configured for that submitter and slot.

The feature solves node-to-node capability dependencies. A node that knows
"my result feeds slot 1 into the next step" submits against `forward` and
never needs the target's name, provider or address wired into its code. The
mapping lives server-side; the operator controls it.

## What it is

- A submit-time redirect: `capability: "forward"` with a
  `payload.forward_slot`, resolved against one admin-owned mapping row
  `(node_id, slot) → target_capability`, rewritten in place (one task id,
  no re-submission), then claimed like any normal task.
- Node-declared `forward_slots` advertise which slots a node answers — the
  declaration rides every heartbeat, the relay validates and stores it.
- A routing vocabulary instead of hardcoded dependencies: nodes declare
  slots, admins map them, the payload contract is enforced at both ends.

## How it works

**Mapping shape.** A mapping is one `(node_id, slot) → target_capability`
row in the `forward_mappings` table:

- **Slots are per-node.** The same slot name on two nodes may map to two
  different targets — slot `"1"` means "node A's step 1", not a global
  channel.
- **Slot names** are strings of letters, digits, `_` and `-` (1–64 chars,
  trimmed): `"1"`, `"a"`, `"s-2"`.
- **Targets are real capabilities** from the capability catalog.
  Availability is not required to store a mapping — a task queues pending
  under the target until a provider is free, like any submitted task.
- `forward` itself is never a valid target (a trivial loop is refused with
  `400 redirect_self`) — one hop, no cascade.

**Submit flow.**

1. **Declaring is free.** Any node defines slots in its own `node.yaml`
   (dashboard or by hand) — see [node config](../node/config.md#forward-slots).
2. **Submit.** The node submits a stage with `capability: "forward"` and
   `payload.forward_slot`; `submitted_by` is the authenticated node.
3. **Resolve.** The relay loads the mapping `(submitted_by, forward_slot)`.
   No mapping → `422 forward_mapping_missing`; malformed slot →
   `422 forward_mapping_invalid`; unknown submitter →
   `404 forward_node_unknown`. A refused submit creates no task.
4. **Rewrite.** The stage's capability becomes the target and the slot is
   stored on the stage as provenance. The payload is shaped for the real
   target, without the slot key. Value slots refuse submits up front —
   see [the submit gate](../reference/forward-routing.md#submit-gate).
5. **Claim.** The stage becomes a normal pending claim under the target
   capability; on claim the single-stage task's owner flips to the claiming
   node while `submitted_by` stays the original sender (visibility model in
   [tasks](tasks.md)).

**The neighbor is the node.** A node offering work to other nodes publishes
**slots**, not a URL. There is no separate service instance: whatever
advertises slots in its heartbeat IS the service, addressable as
`(node_id, slot)` — when the node goes away, its declaration rows go with
it. Declaring is free; turning a slot's caller into the routed target is
the admin's mapping (via the
[API](../reference/api.md#forward-routing-relayv2forward-mappings) or the
dashboard's node profile page), and the execution runs on the target node.
Addressing stays relay-mediated: the target's address and provider are
never the caller's problem.

## What it is NOT

- **Not a tunnel or proxy** — only task stages route; the relay never
  interprets payload content.
- **No cascade** — a mapping target is a real capability; `forward` itself
  is never a valid target, so forwarding is one hop.
- **No public slot directory** — the submitter scope is the only scope.
- **No node-side routing** — nodes declare slots; only admins map them, and
  `forward` is never advertised in a node's capabilities.
- **Submit-time only** — `forward` is a submit-time concern; a task
  submitted directly against the real target capability routes normally.

## Related pages

- [Forward routing reference](../reference/forward-routing.md) — typed slots, submit gate, provider pin, payload binding, full error-code table
- [node config: forward_slots](../node/config.md#forward-slots) — the declaration form
- [API reference](../reference/api.md#forward-routing-relayv2forward-mappings) — endpoint table + worked cURL examples
- [tasks](tasks.md) — owner/sender visibility semantics
