# RC7 candidate 0 draft for implementers

Use a single trusted checkout for the [combined directory](../../specs/generated/combined/),
[identity index](combined-identities.json) and [verification gate](combined_gate.py).
This is an engineering snapshot. It neither installs packages nor qualifies providers.

The Protocol is outside the package system. Its root descriptor advertises
`0.2.3-rc.7.0` and links to the mounted `/-/capabilities` record. Model,
Core and Stdlib are shared with [Set 1](../../scripts/set1/PUBLIC.md).
Annotation, Issue and Memory add the domain declarations. Beads OSS
is a separate product distribution outside this build.

## Verify from the repository root

Use Python 3.11 in a clean environment. No compiler, database or provider is needed.

```sh
python -m pip install -r conformance/v3/service/requirements.txt
python -B conformance/v3/set1_gate.py
python -B conformance/v3/combined_gate.py
```

Copy all 15 files together. Before consumption verify the manifest against
the digest in the trusted identity index, then each payload against the
manifest. The candidate manifest SHA-256 is
`bc4ef4495fb6699fd5e2658207050493db6ed166c12d033fee5be6c3ec4260ff`.
Keep the historical qualification index and its original evidence separate.

Use the six YAML declarations and the operation catalog for signatures
and transfer behavior. The combined schema describes materialized values.
Four standalone sequence hints are absent there. All shared operation
entries agree. The three member files describe reference installations.
Use the actual service's discovery results for installed addresses.

## Reproduction by maintainers

The inputs at BDP `9ccb549771620264097b01c1a7182a1bb5237dbd` and
Lumen `e965e2923fd6be5932eb0a23a537fd50a142378e` produced two identical
outputs with Python 3.11 and PyYAML 6.0.5. Regeneration requires access
to that compiler. With its Python directory on PYTHONPATH run

```sh
python3.11 -B -m lumen.backends.packages . OUT --profile combined --expect bc4ef4495fb6699fd5e2658207050493db6ed166c12d033fee5be6c3ec4260ff
diff -qr specs/generated/combined OUT
```

When inputs change, review the new authority closure, member names,
schema and relationship targets before updating the index and digest.
Never carry historical provider scores onto a replacement snapshot.
