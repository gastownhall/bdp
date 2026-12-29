# Client evidence map

Use the [runner](README.md) and retain the inventory for the actual seed.
The following maps the named requirements of the [CLI specification](../../../specs/src/bdp-cli.lumen.md)
to evidence. A family name identifies a test surface. Check each result
before claiming coverage. The stress inventory covers the 54 long option
spellings cited by the CLI source. Nine have no permitted positive in the
tested context. The remaining 45 occur on successful and adverse schedules.
This lexical check detects omissions. It cannot identify which argument
caused a failure. For generated operations the independent declaration
walk pairs 44 option sites per mount with a successful and malformed input
and verifies each actual dispatch separately. A partial row requires additional cases before
claiming the whole clause.

| Clause | Evidence and limits |
| --- | --- |
| cli-reference-input | reference.typed, reference.literal and array.related cover shorthand, literal JSON, ordering and duplicate pins. Multi-operand Show misses remain separate. |
| cli-read-projection | core-vector.show, list, core.show, core.list and call check direct and installed selection, typed filters and negative cases. Authorized expansion contents and reference resolution need a service. |
| cli-human-output, cli-terminal-presentation | Machine JSON only here. Keep human preview and rendering evidence separate until the presentation contract is ready. |
| cli-hint-closed, cli-filter-arm, cli-mode-unique, cli-stdin-once, cli-selector-checked, cli-printing-not-here | Authoring and validation constraints on packages. Invalid package compilation is outside executable grading. |
| cli-flag-clash, cli-universal-bind | Partial. Conflicting options, aliases and caller controls are exercised. Arbitrary custom service flag collisions and binding to built-in options remain open. |
| cli-path-from-modules, cli-identifier-round-trip, cli-command-derived | reflection cases cover module paths, placement, name derivation and conflicting identities. |
| cli-mode-no-command | Additional mode fixtures required. |
| cli-positional-rest, cli-array-spelling | array.rest, array.related, tags, grid and reflected structured help. Stress adds file and alias controls and import stdin. Full alias combinations remain open. |
| cli-own-flags | Generated typed help and argument controls, Core filters, selectors and requested IDs. Partial for source flags and conditional commands. |
| cli-scope-discovery, cli-member-discovery | scope, types, operations and reflection. Partial for challenged discovery, alternate defaults and nonempty paginated indexes. |
| cli-member-address, cli-command-round-trips | address, reflection and per-operation typed and literal dispatch. Repeated dispatch fails. |
| §§1–3 | Saved connection forms, machine format, metadata, principals and routes. Further work covers rejected replacement by another host, credential isolation, nonempty backups and service-defined controls. |
| §§5–6 | Projection, type and property flags, Create, body and metadata edits, revision guards, preview and commit. Additional coverage needed for all sort combinations, dynamic hints and multi-page delivery. |
| §8 | settlement, projected, transport and invalid operand families. Stress also checks data-only JSONL and zero-count reports. Interrupted streaming requires separate cases. |

## Reproduce the 8.1.1 fixture

The public inputs come from `28a69bd3c3710b82da8e9e540e4cfa849286849f`.
The canonical uncompressed catalog SHA-256 is
`04fa363456e19d6d4e59c0f2ea904a26be99c3383db374830f0ba66b7841f600`.
To compare from the repository root with dependencies installed, use an
independent process so its compiler cache is empty.

```sh
snapshot=$(mktemp -d)
git archive 28a69bd3c3710b82da8e9e540e4cfa849286849f specs/generated/combined specs/src/packages | tar -x -C "$snapshot"
PYTHONPATH=conformance/v3/client python3 -B - "$snapshot" <<'PY'
import json, sys
from pathlib import Path
from witness import catalog as c
from witness.contract import FLOOR
c.GENERATED = Path(sys.argv[1]) / "specs/generated/combined"
pins = json.loads((c.GENERATED / "manifest.json").read_text())["authorities"]
c.MODEL, c.CORE = pins["model"], pins["core"]
if c.canonical(c.catalog()) != c.canonical(c.catalog(FLOOR)):
    raise SystemExit("catalog differs")
PY
```

This comparison needs Git history only when auditing the fixture. The
runner validates the embedded digest without Git or product input.
