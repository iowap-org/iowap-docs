# Forward Routing Reference

Look-up for the operational rules of
[forward routing](../concepts/forward-routing.md): typed slots, the submit
gate, the provider pin, payload binding and every error code. Endpoint
tables and worked cURL examples live in the
[API reference](api.md#forward-routing-relayv2forward-mappings).

## Typed slots

Since migration 16 a declared slot carries a **type**. The declaration is
node-owned metadata: a node heartbeats its `forward_slots` entries (see
[node config](../node/config.md#forward-slots)) and the relay validates and
stores them. The registry is exactly `forward`, `text` and `bool`; an
absent `type` resolves to `forward`, so pre-typed-slot declarations keep
working unchanged.

| Type | Value rules | Refs | Routing |
|---|---|---|---|
| `forward` | no `value` (the target lives in `forward_mappings`); `input_schema`, when present, must be a dict | none | routable |
| `text` | value must be a string — `"true"` / `1` are refused, no coercion | whole pair `ref_slot` + `ref_field` toward a `forward` slot of the same declaration | **not routable** |
| `bool` | value must be a real boolean | same ref rules | **not routable** |

Details that do not fit the table:

- The declared `input_schema` field names of a `forward` slot carry weight
  beyond structure: they are the `ref_field` universe of the declaration
  (schema-gated refs) and the validation universe for un-pinned binding
  targets ([payload binding](#payload-binding)).
- A value slot's ref is **content-checked**: the referenced slot must
  declare an `input_schema`, and `ref_field` must be one of its declared
  field names — a schema-less or unknown-field ref is refused. Value slots
  are never referable, so refs cannot cycle.
- Types are matched exactly (trimmed, case-sensitive): unknown, empty or
  mis-typed values are a loud `422 forward_slot_invalid`.
- A declaration is atomic: an invalid entry rejects the whole heartbeat
  update loudly and leaves the previously declared slots intact.
  Validation runs before the store is replaced — the heartbeat stays
  `200` (swallow-and-log).

## Submit gate

A submit against a slot explicitly declared `text` or `bool` is refused
with `422 forward_slot_not_routable` **before** mapping resolution — a
value slot has no routing target by definition, so the error names the
declared type as the real cause. Undeclared slots and legacy rows without
a stored type keep routing unchanged. The refusal carries no
`forward_refused` event: gate refusals are configuration errors (the
declaration needs a fix on the node), not runtime refusals.

## Provider pin

Since migration 17 a mapping can optionally be **pinned** to one concrete
node: `forward_mappings.target_node_id`. `NULL` = no pin = the legacy "any
capable provider" behaviour (no backfill — every pre-existing mapping is
unpinned by definition). The pin answers the schema-drift problem: when the
same capability is advertised by nodes with different `input_schema` shapes,
pinning makes the executing node — and therefore the payload contract —
exact instead of "whatever provider claims first". The dashboard shows the
pin as the node's name in the mapping table ("Provider" column) and marks
unpinned mappings with a visible **"Provider variabel"** badge — the drift
location to fix.

- **The pin is the execution address, orthogonal to visibility.** It lives
  on the **stage** (`task_stages.target_node_id`, copied from the mapping at
  submit time), not on `tasks.owner_node_id`: the task owner follows the
  standard visibility semantics and stays untouched (the claimer of a
  single-stage task still flips the owner; multi-stage fan-out tasks never
  flip, and each forward stage of one task may carry a different pin).
- **Hard validation at PUT** (the admin's config, validated when it is
  written): the pin node must exist (`422 target_node_unknown`) and it must
  advertise the mapping's target capability **itself** — a node-scoped row
  read, never the catalog aggregate (`422
  target_node_lacks_capability`). The pin form is a plain string (trimmed,
  64-char cap; `422 target_node_invalid` otherwise, e.g. over length);
  mis-typed values are rejected by the body model (a pydantic list-422).
  Unpinned PUTs keep the legacy ladder byte-identical, including its
  aggregate catalog check.
- **Submit and claim:** the submit-time rewrite copies the pin onto the
  stage next to the resolved capability; the claim gate then accepts a
  pinned stage only from its pin target. Undeclared pins keep the
  first-claimer-wins semantics. A **pending stage whose pin target no
  longer exists** is failed at claim time instead of pending forever
  (the pre-SELECT dead-pin sweep), eventless like every stage-level fail.
- **Unpin rule:** the PUT is a full-row replace — a body that **omits**
  `target_node_id` (or sends `""`) unpins the mapping on every save, exactly
  like `target_capability` replacement. Deleting the pinned **node** keeps
  the routing definition and voids the pin: mappings pinned at the deleted
  node and their stages read `NULL` ("provider variabel") after the delete,
  and the submitters' mapping rows survive.
- A pinned stage that is also owned by another node (owner ≠ pin, both
  alive) is permanently pending — the two gates are orthogonal by design.
  Pin and slot timeout belong together: a fallen provider blocks the task
  deterministically until the timeout instead of self-healing to another
  provider.

## Payload binding

Since migration 18 a mapping may carry an optional **payload binding**:
`forward_mappings.binding` is a JSON text of the form
`{"rules": [{"sources": ["…"], "target": "…"}], "separator": "…"}`.
`NULL` / omitted = **legacy 1:1 passthrough** (no backfill — the mapping
keeps its behaviour). One rule with **one** `sources` entry copies that
payload field's value into `target`; **several** entries join the present
values with `separator` (default `"\n\n"`, any content allowed including
the empty string — adjacent join). Rule `target`s are **disjoint**
across rules (a duplicate would make the projection order-dependent and
is refused at PUT). Rules fire in order: a rule with none of its source
fields present stays dormant (writes and consumes nothing), a fired rule
**consumes** its matched sources, and a later rule may read an earlier
rule's target (chaining is deterministic).

- **Unbound fields fly.** After the last rule every payload key that is
  neither a written target nor a **reserved prompt field** is dropped —
  deliberate anti-drift (a rewrite should not carry arbitrary junk into
  the provider's payload). The reserved set is
  `task`, `prompt`, `question`, `message`, `input`, `systemprompt`,
  `taskprompt` — the verbatim mirror
  of the flow handler's prompt channel, so a handler's prompt
  channel cannot be eaten by an unbinding rewrite. On the plan-split
  channel the flow planner submits `systemprompt`/`taskprompt` as a pair;
  they survive the sweep unless a rule consumes them, so both the unbound
  handler join and a future binding reproduce the full prompt. A reserved
  field that
  a rule actually binds (as source or target) does **not** double-survive
  — "survives unless consumed".
- **Hard validation at the PUT** (the mapping is admin config; a config
  error must be loud at write time, not at some later submit):
  - the **form** is validated first — wrong shapes, padded/empty/oversized
    names, non-list `sources`, an optional `separator` that is not a
    string → `422 forward_binding_invalid`;
  - **sources** are validated against the submitter's declared slot
    `input_schema` when the slot declares one (`422
    forward_binding_unknown_source_field`); a slot without a schema keeps
    free payload field names (the payload itself is the universe at
    submit, a dead source is simply dormant);
  - **targets** are hard in both branches: a **pinned** mapping validates
    against the pin node's own `input_schema` row for the target
    capability (node-scoped, never the aggregate — `422
    forward_binding_unknown_target_field` when the schema names the
    field nowhere, `422 forward_binding_requires_schema` when the
    provider declares no schema at all); an **un-pinned** mapping
    validates against the same slot schema as the sources (absent schema
    → `forward_binding_requires_schema` — un-pinned bindings require the
    submitter to declare its contract).
- **Submit-time rewrite.** The binding projects the stage payload during
  the existing forward rewrite (one task ID, no re-submit, no third
  mode): payload-only — claim gates, owner semantics and the
  `forward_refused` event gate stay untouched. The stored stage payload
  remains a JSON string (the rewrite result is serialized as-is). A
  **corrupt stored binding** (invalid JSON or a shape that no longer
  passes the form validation) refuses the submit loudly with `422
  forward_binding_invalid` — never a silent passthrough — and carries no
  event (configuration error, not a slot refusal). Mappings **without a
  binding behave byte-identically** to the pre-binding behaviour.
- **Full-row replace / no auto-unbind.** Like the pin, the binding is
  replaced on every PUT: omitting `binding` unbinds (legacy passthrough).
  The binding stores field *names* — no reference to any row — so when a
  provider's schema loses a field later (heartbeat re-declare), the
  binding keeps its deterministic projection and the row **displays**
  its state in the dashboard ("Binding" column); the next PUT
  re-validates against the then-current schema and fails loudly there.
  The admin surface is the correction path (no silent auto-unbind).

The dashboard's mapping editor renders rule rows with **source chips**
(from the submitter's declared slot schema; free-name inputs when the
slot declares no schema), a **target field** with suggestions from the
target capability's schema, a **separator** input, and a **"match by
name"** helper that prefills 1:1 rules from the schema intersection.
Clearing every rule and saving sends `binding: null` (legacy).

## Error codes

Every error code of the forward-routing surface — submit side, declaration
side and mapping-side (PUT):

| Code | Scope | Meaning |
|---|---|---|
| `forward_node_unknown` | 404, submit | unknown submitter node |
| `forward_mapping_missing` | 422, submit | no mapping for `(submitter, slot)` |
| `forward_mapping_invalid` | 422, submit | malformed slot name |
| `forward_slot_not_routable` | 422, submit gate | submit against a declared `text`/`bool` slot; no `forward_refused` event (configuration error) |
| `forward_slot_invalid` | 422, heartbeat | invalid declaration: unknown type, wrong value kind, half ref, schema-gated ref check |
| `target_unknown_capability` | 422, PUT | mapping target is not a real capability |
| `redirect_self` | 400, PUT | `forward` as the mapping target (trivial loop) |
| `target_node_invalid` | 422, PUT | pin form invalid (e.g. over the length cap) |
| `target_node_unknown` | 422, PUT | pinned node does not exist |
| `target_node_lacks_capability` | 422, PUT | pinned node does not advertise the target capability itself |
| `forward_binding_invalid` | 422, PUT (form/shape) and submit (corrupt stored binding) | binding shape invalid |
| `forward_binding_unknown_source_field` | 422, PUT | a source field is not in the submitter slot's declared schema |
| `forward_binding_unknown_target_field` | 422, PUT | target field not in the pinned provider's schema |
| `forward_binding_requires_schema` | 422, PUT | provider or slot declares no schema where one is required |

A refused slot submit is visible on the event bus as `forward_refused`
(payload `node_id`, `slot`, `reason`) — except the deliberate eventless
cases: the submit gate and declaration/validation refusals (configuration
errors, not runtime refusals).

## Test coverage

Covered end-to-end by the relay server suite's forward-routing tests
(`tests/test_forward_routing.py`,
`tests/test_t046_busy_slots_verification.py`, plus the typed/pin/binding
suites introduced with the typed slot, provider pin and payload binding
releases).

## Related pages

- [Forward routing concept](../concepts/forward-routing.md) — model and submit flow
- [API reference](api.md#forward-routing-relayv2forward-mappings) — endpoint table + worked cURL examples
- [node config: forward_slots](../node/config.md#forward-slots) — declaring slots
