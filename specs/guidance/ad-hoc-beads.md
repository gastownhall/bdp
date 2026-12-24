# Ad hoc beads

Use an ad hoc bead for a record whose author supplies a name and JSON
without installing a schema. Use a declared open record when consumers
need a stable type, inherited behavior or constraints on even one field.

## From a document to a stored bead

Check `scope.adHoc` on the service's Capabilities. True permits new
ad hoc beads subject to authorization. Omission or false leaves existing
values readable but disables admission. The following authoring example
uses front matter shaped like Core create arguments.

```yaml
---
type: game/character/wizard
body:
  name: Ada
  level: 11
  mentor: null
---
```

The corresponding projected create is

```sh
bdp create --type game/character/wizard --properties '{"name":"Ada","level":11,"mentor":null}'
```

With authority omitted, resolve installed names first. If `game` is a
binding, look up exactly `character/wizard`. A typo fails. If the name
is unbound and no registry or shorthand resolves it, a scope admitting
ad hoc beads can keep the full name. To request that outcome even under
a binding, supply `authority: null`. An explicit URI instead requires its
exact relative member name.

This example describes an authoring input. It does not define an HTTP
upload format or change Core backup import. A Markdown GET represents
a read, potentially projected. Never replay it as a create by default.

## Read, edit and delete

| Operation | Ad hoc behavior |
| --- | --- |
| Create | Supply the name and body. Admission is optional. Rejection must leave no resource. |
| Show | Read the stored name with authority omitted. The body remains JSON. |
| List, query, count | Bind type tests once, then test the visible envelope before projection. |
| Update | Edit the body without resubmitting type or authority. Null authority is an explicit type instruction. |
| Delete | Apply ordinary Core authorization, guards, dry run and incident-link rules. JSON that resembles a reference adds no incident link. |

Install a package binding `game` after writing Ada. The old bead still has
no authority. A newly authored Markdown note with omitted authority resolves to the installed member. To
migrate Ada, submit that member's authority and relative name explicitly.
An invalid body must leave the prior revision readable and unchanged.
Use an exact ad hoc guard when an intervening adoption must stop a write.

## One predicate for query and count

Use this Stdlib `where` to find ad hoc characters with level at least 10.
Core list takes the two inner conditions as a flat array.

```json
{
  "kind": "all",
  "of": [
    {"kind":"cond","condition":{"kind":"is-type","type":{"type":"game/character","authority":null},"match":"is-a"}},
    {"kind":"cond","condition":{"kind":"compare","field":["body","level"],"op":"ge","value":10}}
  ]
}
```

| Stored identity | Level | Match |
| --- | --- | --- |
| Ad hoc game/character/wizard | 11 | yes |
| Ad hoc game/character | 10 | yes |
| Ad hoc game/characteristic | 11 | no |
| Declared character/wizard under game | 11 | no |
| Ad hoc game/character | "11", null or missing | no |

Switch to `exact` to exclude the wizard. On Ada, `has` on
`["body","mentor"]` succeeds. Removing the key makes both `has` and
`ne null` false, while `not (eq null)` becomes true.

An arbitrary `{"id":"notes/a"}` in the body is data. Only a declared
reference creates a traversable edge. A declared source may still
reference Ada when its target constraints permit it.

## Portable fixtures

For a generic write test that does not exercise ad hoc admission,
install a declared open record and use its exact authority and member
name. Exercise ad hoc admission separately with enabled and disabled
scopes. Test both same-name resources after installation, including a
guarded edit racing adoption. A client unable to express that guard must
refuse the guarded edit.

See [Core resolution](../src/packages/core/core.lumen.md#type-resolution-and-dispatch),
[Model type tests](../src/packages/model/model.lumen.md#typetest) and
[dynamic fields](../src/packages/model/expressions.lumen.md#evaluation).
