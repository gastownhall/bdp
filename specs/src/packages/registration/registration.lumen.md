---
distribution: BDP
status: draft
implementation: proposed
package: registration
version: 0.1.0
imports:
  model: "^0.2"
  core: "^0.2"
---

# Registration

This optional package administers [Model bindings](../model/model.lumen.md#installation).
The three operations use ordinary authorized Calls. Discover their
installed IDs. A service may offer [the index](../../protocol.lumen.md#s4-9)
without offering these operations.

```lumen!
using model
using core
```

## registerPackage

Request a release from the service's trusted publication inputs.
The caller may disambiguate individual imports using local registration
references keyed by the definition's import aliases.

```lumen!
operation registerPackage(packageAuthority: Authority, bindingName: LocalName,
    state: BindingState, imports?: ImportChoices) -> rep<PackageBinding>
```

### BindingState

```lumen!
type BindingState is "active" | "inactive"
```

### ImportChoices

```lumen!
type ImportChoices { ...: ResourceRef }
```

### Requirements

#### [registration-create] Resolve before allocating a public name

Require an available name and a verified publication. Never dereference
a caller-supplied URI as an installation instruction. Check every choice,
including any pin. Resolve omitted choices by the unique eligible
registration rule. Publish the newly allocated registration with its
actual selections. Under the draft one-registration rule, refuse a second live
registration of that authority, including under another name. Only one competing registration can win.

## configureBindings

Move a name between releases in one commit. Supply one guarded record
per affected binding. The response array follows request order.

```lumen!
operation configureBindings(changes: [BindingChange]) -> [rep<PackageBinding>]
```

### BindingChange

```lumen!
type BindingChange {
  binding: ResourceRef
  expected?: PackageBinding
  bindingName?: LocalName
  state?: BindingState
  imports?: ImportChoices
}
```

### Requirements

#### [registration-switch] Validate the final state together

Require a nonempty array with distinct existing binding IDs. Check every
guard described below against the same
starting catalog. Preserve omitted fields. Within imports, reselect only
the specified keys. Explicitly selecting the same ID at a different
revision still requires full validation. Do not implicitly rebind
dependencies when moving a name.

Validate the complete proposed catalog under Model, including all affected
dependents. Names exchanged by two changes need only be unique in the final
catalog. Neither request order nor partial validation makes an intermediate
namespace observable. Return the resulting whole binding for each input,
including unchanged entries. Honor ordinary no-op semantics.

## deregisterPackage

Retire one inactive registration after verifying independence. Return the
local ID of the retired registration.

```lumen!
operation deregisterPackage(binding: ResourceRef, expected?: PackageBinding)
    -> ResourceRef
```

### Requirements

#### [registration-retire] Keep required definitions available

Check the guard and enforce Model's retirement rules before removing the
binding from current discovery. Return the tombstone pin when versioned.
Refusal leaves all dependents intact. Never force removal or delete
instances to satisfy this operation.

#### [registration-guard] Compare the starting state

For both configuration and retirement, require a local reference to
the registration itself. On a versioned scope require its expected
current revision and omit `expected`. On an unversioned scope forbid a
pin and require `expected` to equal the full current binding body, including
the complete definition and import choices. Never use the mutable name
as a guard. Refuse conflicting or missing guard forms. A stale comparison
fails with 412 under the ordinary Call dispatch rules. A failure in any
entry leaves the entire catalog and durable state unchanged.
