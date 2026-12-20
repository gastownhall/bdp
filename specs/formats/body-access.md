# Bead body schemas by access mode

A body schema checks a value for one intended use. A service can return
properties a caller cannot write. For example, Model reports the ancestor
chain of a BeadType in `supertypes`. A caller creating that type supplies
`memberName` and `bodySchema` and leaves the chain to the service.

## Generate a schema

From the repository root use Python 3.11 with the
[service dependencies](../../conformance/v3/service/requirements.txt).
The command verifies the pinned Set 1 sources and package files before
printing a standalone JSON Schema. It needs no Lumen checkout.

```sh
python3.11 -B conformance/v3/set1_gate.py --access-schema model.BeadType --mode create
```

The input to that schema is the body alone. For example, this complete
create body passes the shape check.

```json
{"memberName":"Task","bodySchema":{"kind":"any"}}
```

Adding `"supertypes":[]` makes the same write invalid. An empty array
still assigns a managed field. The caller cannot choose the ancestor chain.

## Requirements

### [body-access-shape] Project the selected mode

Resolve the declared type and inherited properties before constructing
the schema. Keep the types and constraints on permitted properties.
In these access schemas, a non-settable property MUST never be required.
On input, forbid supplying it even when the value matches the stored one.

| Mode | Writable properties | Computed, read-only and service-set properties |
| --- | --- | --- |
| `read` | Keep declared requiredness | Validate when present |
| `create` | Require the complete writable body | Forbid |
| `replace` | Require the complete writable body | Forbid |
| `merge` | Allow omitted top-level properties | Forbid |

For a merge, a supplied nested value replaces that property as a whole.
Do not recursively make its required children optional. Use the complete
write shapes when creating fresh state on upsert or revival.

### [body-access-boundary] Validate the resulting state separately

The access check cannot establish completeness of a service response.
For instance, [Model](../src/packages/model/model.lumen.md#type-ancestry-report-the-declared-ancestry)
still requires the service to report the actual ancestor chain. Keep
full representation schemas and the pinned distribution unchanged.

Apply [Core edit rules](../src/packages/core/core.lumen.md#write-edit-apply-independent-edits)
to the actual state. Preserve protected stored values, compute derived
fields and validate the complete result. JSON Patch requires checking
paths and effects against that state. None of these body schemas validates
a patch document, resource envelope or Call request.
