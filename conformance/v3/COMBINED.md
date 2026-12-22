# RC7 export metadata draft for implementers

Use a single trusted checkout for the [combined directory](../../specs/generated/combined/),
[identity index](combined-identities.json) and [verification gate](combined_gate.py).
This is an engineering snapshot. It neither installs packages nor qualifies providers.

The Protocol is outside the package system. Its root descriptor advertises
`0.2.3-rc.7.0` and links to the mounted `/-/capabilities` record. Model,
Core and Stdlib are shared with [Set 1](../../scripts/set1/PUBLIC.md).
Annotation, Issue and Memory add the domain declarations. Beads OSS
is a separate product distribution outside this build.

The draft adds optional metadata on both export boundaries. Omit these
fields for older readers with closed schemas. The wire version alone
does not establish support. Candidate 0 replay uses its original
[inputs](frozen/c0/) from the tagged commit `674abd79`, including the two
source documents changed here. The other source files still match that pin.

Compared with the initial draft at `90bc586a`, Annotation owns
`addComment` with a generic target. Issue exposes
`listBlockingDependencies` under the existing CLI spelling.
The three [Beads Common workflows](../../specs/src/packages/beads-common/issue-workflows.lumen.md)
are separate source declarations. This bundle does not supply their installation.
Use this index for the 70 domain members and this catalog for the 59 operations.
Keep historical Issue replays on their original names and authorities.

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
`d8202e7c11348934208bdd6c818cc3f10decbbb4d8b1b057f6fc7012b07074a9`.
Keep the historical qualification index and its original evidence separate.

Use the six YAML declarations and the operation catalog for signatures
and transfer behavior. The combined schema describes materialized values.
Four standalone sequence hints are absent there. All shared operation
entries agree. The three member files describe reference installations.
Use the actual service's discovery results for installed addresses.

## Reproduction by maintainers

The inputs at BDP `2caa3945fdac9d9e748ee4f25b8656d1b4d7f8e3` and
Lumen `e965e2923fd6be5932eb0a23a537fd50a142378e` produced two identical
outputs with Python 3.11 and PyYAML 6.0.5. Regeneration requires access
to that compiler. With its Python directory on PYTHONPATH run

```sh
python3.11 -B -m lumen.backends.packages . OUT --profile combined --expect d8202e7c11348934208bdd6c818cc3f10decbbb4d8b1b057f6fc7012b07074a9
diff -qr specs/generated/combined OUT
```

When inputs change, review the new authority closure, member names,
schema and relationship targets before updating the index and digest.
Never carry historical provider scores onto a replacement snapshot.
