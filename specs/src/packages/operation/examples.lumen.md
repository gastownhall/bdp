# Portable operation examples

Each JSON object below is the named argument record of one operation.
The examples use `sys/packages/operation` as the local installation.
[The contract](operation.lumen.md) also applies to other installations.

## eval

The result is true. The path reads the second item, counting from zero.

```json
{
  "expr": {
    "kind": "lessThan",
    "left": {"kind": "bindingRef", "name": "values", "path": ["1"]},
    "right": {"kind": "literal", "value": 3}
  },
  "args": {"values": [4, 2]}
}
```

## exec

The first step calls eval. Its literal argument quotes the expression
that eval should receive. The result is `{"seen":[false,null]}`.

```json
{
  "body": {
    "steps": [{
      "label": "first",
      "call": {
        "op": {"id": "sys/packages/operation/eval"},
        "arguments": {
          "expr": {"kind": "literal", "value": {"kind": "literal", "value": false}}
        }
      }
    }],
    "result": {
      "kind": "record",
      "fields": {
        "seen": {"kind": "list", "items": [
          {"kind": "bindingRef", "name": "first"},
          {"kind": "literal", "value": null}
        ]}
      }
    }
  }
}
```

## lambda

The result is an operation reference. A later call to the returned
reference with `{"x":2}` returns true. A call with `{"x":false}` fails
argument validation. Discovery still lists only the five installed
members of this package.

```json
{
  "signature": {
    "parameters": [{"name": "x", "type": {"kind": "scalar", "of": "integer"}, "required": true}],
    "success": {"kind": "scalar", "of": "bool"}
  },
  "body": {
    "kind": "expression",
    "expr": {
      "kind": "lessThan",
      "left": {"kind": "bindingRef", "name": "x"},
      "right": {"kind": "literal", "value": 3}
    }
  }
}
```

## cond

The result is null. The selected block has no result. Switching the
test to true faults because the path then reads a missing key.

```json
{
  "args": {"row": {}},
  "test": {"kind": "literal", "value": false},
  "then": {
    "kind": "block",
    "body": {"steps": [], "result": {"kind": "bindingRef", "name": "row", "path": ["absent"]}}
  },
  "else": {"kind": "block", "body": {"steps": []}}
}
```

## map

The array is returned unchanged, including both occurrences of false.
The last item is ordinary data that happens to look like an expression.

```json
{
  "items": {"kind": "literal", "value": [false, null, false, 0, {"kind": "bindingRef", "name": "x"}]},
  "apply": {
    "kind": "block",
    "body": {"steps": [], "result": {"kind": "bindingRef", "name": "item"}}
  }
}
```

## Verification

From the repository root, run `node scripts/operation/check.cjs`
with the workspace dependencies installed. An optional argument names a
fresh file for the combined JSON Schema bundle. The check validates the
examples and negative cases against the declarations. For a live replay use the [provider check](../../../../scripts/operation/README.md).
It executes the five inputs above on a disposable local scope.
