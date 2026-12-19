# Testing operation

Start with the [package manifest](../../specs/src/packages/operation/operation.lumen.md)
and [five named inputs](../../specs/src/packages/operation/examples.lumen.md).
Run these commands from the repository root.

## Portable checks

After `pnpm install --frozen-lockfile`, run the same check as CI.

```sh
out=$(mktemp -d)
node scripts/operation/check.cjs "$out/first.json"
node scripts/operation/check.cjs "$out/second.json"
cmp "$out/first.json" "$out/second.json"
```

The check extracts the normative fences and builds one isolated schema
with Model definitions, the Core reference alias, and named input and
result schemas for the five members. It tests the documented inputs,
expected result shapes and rejection cases. The legacy extractor folds
camel-case tags and erases typed open dictionary values. This check restores
the declared spellings and child schemas in its temporary bundle.
No release artifacts or Set 1 inventories are changed.

To resolve the manifest with the Lumen binder, follow the
[Set 1 Python environment instructions](../set1/README.md) for Lumen
`93fb35fb78d0c81f3f586ecd5761d12ded5ec7c0`, then run

```sh
PYTHONPATH="$LUMEN/python" python3.11 -B scripts/operation/check-binding.py
```

## Provider replay

Use a disposable HTTP service on IPv4 loopback with the five members
installed at `sys/packages/operation`. The check sends Calls, including
creating transient operations. It requires no existing application records.

```sh
python3 -B scripts/operation/check-provider.py 47128
```

Supply the actual port. The runner reads the named inputs directly from
the examples. It compares the operation index to point GETs, invokes the
five members, checks both forms of lambda, repeats a keyed creation and
checks that the returned identities stay outside the index. It tests strict
booleans, a missing path in each branch, a three-step result, duplicate
items and explicit null. It also accepts the older reflect catalog when
the operations index is unavailable. Restart, cancellation, authorization
and transaction behavior require separate provider tests.
