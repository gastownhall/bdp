# Induced Lumen set — the v0 surface as built

These four files (`issue`, `memory`, `stdlib`, `ops`) describe the beads **v0 HTTP surface
exactly as it exists today**, induced from the published v0 protocol. They are the *as-built*
baseline for the induced → enhanced → idealized method in [`../README.md`](../README.md).

- They model **only the protocol surface** — routes, envelopes, parameters, status codes. They
  do not describe how any backend stores data.
- They are deliberately *behind* the idealized packs in [`specs/src/packs`](../../../specs/src/packs):
  the gap between an induced file and its idealized sibling is what the cross-impact table's
  rows close. `memory` is the sharpest gap and is worked first.

| file | as-built reality | sharpest gap vs idealized |
|---|---|---|
| `memory.lumen` | flat key/value plane; four verbs | not a Bead: no id/revision/provenance/type, no relationships (table rows 6–10) |
| `issue.lumen` | the frozen Issue protocol (rich) | typed-resource framing, `call`-routing of lifecycle (rows 2–4) |
| `stdlib.lumen` | query/get/list primitives over Issues | generic `call`, selector/filter projection (rows 1–2) |
| `ops.lumen` | AIP `:verb` custom methods (claim, deps, …) | model-as-op callables over `call` (rows 2–4) |

**Status:** `memory` worked; `issue`/`stdlib`/`ops` scaffolded with their v0 surface outlined,
to be induced in full in the next iteration.
