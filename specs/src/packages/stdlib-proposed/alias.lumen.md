---
distribution: BDP
status: proposed
implementation: none
---

# Alias operations

An alias binds a local name to a resource reference. These operations act
on the stored binding directly. An ordinary resource lookup through the
alias still follows [Core's single-hop rule](../core/core.lumen.md#graph-and-names).
The draft follows the [existing CLI vocabulary](../../bdp-cli.lumen.md).

```lumen!
using core

module alias {
  ---: Bind an unused name to a resource.
  ---extern.cli.name: "alias create"
  ---bdp.path: stdlib-proposed/alias/create
  operation create(name: string, target: ref<any>) -> rep<Alias>

  ---: Bind a name or change its target.
  ---extern.cli.name: "alias set"
  ---bdp.path: stdlib-proposed/alias/set
  operation set(name: string, target: ref<any>) -> rep<Alias>

  ---: Read the binding at its own identity.
  ---extern.cli.name: "alias show"
  ---bdp.path: stdlib-proposed/alias/show
  fn show(name: string) -> rep<Alias>

  ---: List bindings, optionally restricted to one target.
  ---extern.cli.name: "alias list"
  ---bdp.path: stdlib-proposed/alias/list
  fn list(target?: ref<any>) -> [rep<Alias>]

  ---: Remove the binding while preserving its target.
  ---extern.cli.name: "alias unset"
  ---bdp.path: stdlib-proposed/alias/unset
  operation unset(name: string) -> DeleteResult
}
```

## Requirements

### [alias-binding-write] Preserve single-hop identity

Require alias support in the addressed scope. Reject a foreign target,
a target that is itself an alias and a name that conflicts with a resource.
Check availability and write atomically. `alias/create` fails on an occupied
name. `alias/set` may repoint a live alias. Preserve any target revision.

### [alias-binding-read] Read the stored binding

Return the binding's own identity and body. A dangling target does not
hide an existing binding. `alias/list` returns only visible bindings and
applies the optional target filter to the stored reference.

### [alias-binding-remove] Remove only the binding

`alias/unset` addresses the alias itself. Never follow it to delete the
target. A failed removal leaves the binding unchanged.
