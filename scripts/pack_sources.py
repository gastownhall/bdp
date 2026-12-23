#!/usr/bin/env python3
"""Resolve the package source `.lumen` the generators consume.

The `.lumen.md` cutover: a package's authoring source is now the literate
`specs/src/packages/<name>/<name>.lumen.md`. Each is extracted to a plain `.lumen`
(via `lumen-md-extract.py`, the cfront front-end) that the existing single-file
generators eat unchanged. Because the `.lumen.md` content is faithful, the extracted
`.lumen` is byte-identical to the old `specs/src/packs/<name>/<name>.lumen` modulo the
generated-provenance banner (a `//` comment the generators ignore), so the generated
artifacts are byte-identical across the switch.

The old `specs/src/packs/` tree was retired 2026-12-10; the plain `.lumen` form is now
committed, generated, at `specs/generated/packages/<name>.lumen`.

`asbuilt` is intentionally EXCLUDED: it is the READONLY v0-induction package, verified
by its own bridge harnesses (`scripts/asbuilt-roundtrip.py`, `scripts/v0-bridge-check.py`),
and folding it into the core `specs/generated/` pipeline is net-new AND collides with 6
existing def names (BondRef, Comment, Dependency, Issue, Memory, Problem owned by
core/issue/memory) — under the first-declarer-wins bundle merge, asbuilt's own internal
`$ref`s to those types would mis-resolve into the other bundles. That is a separate
decision (and would need a namespacing mechanism), not part of this format cutover.
"""
import glob
import importlib.util
import os
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
# Keep the superseded proposed catalog in this compatibility generator so
# historical consumers can still reproduce their inputs.
# The historical batch proposal is illustrative. operation has its own manifest check.
EXCLUDE = {"asbuilt", "batch"}
# Draft manifests and all their listed sources stay outside the single-file
# release pipeline until it can resolve package imports and file ownership.
# stdlib-proposed stays source-only, including every file listed by its manifest.
# Registration imports the successor Model and Core. Bind it in test_rc7.py.
DRAFT_DIRECTORIES = {"core", "model", "operation", "registration", "stdlib-proposed", "beads-common"}
# Packages migrated to `///` doc comments + `---` metadata (Lumen metadata.md §1); their
# extract is lowered to the legacy `/// key:` form the generators read. asbuilt and core
# stay on the legacy form until their owners migrate them.
DOC_COMMENTS = {"proposed", "issue", "memory", "ops", "stdlib"}


def _extract():
    spec = importlib.util.spec_from_file_location(
        "lumen_md_extract", os.path.join(HERE, "lumen-md-extract.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.extract


def pack_sources():
    """Return [(pack_name, extracted_lumen_path), …] for the cutover packages, sorted.

    The extracted `.lumen` files are written to a fresh temp dir that outlives this call
    (for the life of the process), so the paths stay readable by subprocess generators.
    """
    extract = _extract()
    tmpdir = tempfile.mkdtemp(prefix="bdp-pack-src-")
    out = []
    for md in sorted(glob.glob(os.path.join(ROOT, "specs/src/packages/*/*.lumen.md"))):
        if os.path.basename(os.path.dirname(md)) in DRAFT_DIRECTORIES:
            continue
        name = os.path.basename(md)[:-len(".lumen.md")]
        if name in EXCLUDE:
            continue
        dst = os.path.join(tmpdir, f"{name}.lumen")
        with open(dst, "w", encoding="utf-8") as fh:
            source = open(md, encoding='utf-8').read()
            if name == "stdlib":
                # Legacy packs import these types. Keep their original order
                # and omit RC7-only limits from the frozen catalog.
                with open(os.path.join(HERE, "compat", "stdlib-types.md"), encoding="utf-8") as compat:
                    before, after = compat.read().split("<!-- legacy tail -->")
                # Exclude exactly the engineering proposal from legacy publication.
                begin, end = "<!-- begin groupCount -->", "<!-- end groupCount -->"
                if source.count(begin) != 1 or source.count(end) != 1:
                    raise ValueError("review groupCount compatibility boundary")
                prefix, proposal = source.split(begin)
                proposal, suffix = proposal.split(end)
                if (proposal.count("operation ") != 1 or
                        "readonly operation groupCount(" not in proposal or
                        proposal.count("type ") != 1 or "type CountGroup {" not in proposal):
                    raise ValueError("review groupCount declarations")
                source = prefix + suffix

                # The compatibility catalog still has the two-field GraphNode.
                projection = ("  depth: integer,\n\n"
                              "  ---: The selected representation of this node.\n"
                              "  representation?: ProjectedResource\n}")
                if source.count(projection) != 1:
                    raise ValueError("review GraphNode compatibility projection")
                source = source.replace(projection, "  depth: integer\n}")
                selectors = ("    select?:    selector,\n\n"
                             "    ---: Override select for roots.\n"
                             "    rootSelect?: selector,\n\n"
                             "    ---: Override select for all non-root nodes.\n"
                             "    neighborSelect?: selector\n")
                if source.count(selectors) != 1:
                    raise ValueError("review graph selector compatibility projection")
                source = source.replace(selectors, "    select?:    selector\n")
                start = source.index("## Read limits\n")
                end = source.index("## query\n", start)
                source = source[:start] + before + source[end:] + after
                source = "".join(line for line in source.splitlines(keepends=True)
                                 if not line.startswith("---extern.bdp.limits: "))
            text = extract(source, os.path.basename(md),
                           lower=name in DOC_COMMENTS)
            # Only the finite Stdlib query has a pre-sequence compatibility
            # signature. Keep the old release catalog byte-identical.
            if name == "stdlib" and "-> seq<ProjectedResource>" in text:
                before, marker, after = text.partition("readonly operation query(")
                if not marker or text.count("seq<") != 1 or "-> seq<ProjectedResource>" not in after:
                    raise ValueError("unrecognized legacy sequence projection")
                text = (before.replace('/// extern.cli.name: "query"',
                                       '/// extern.bdp.produces: [json, jsonl]\n/// extern.cli.name: "query"') + marker
                        + after.replace("-> seq<ProjectedResource>", "-> [ProjectedResource]"))
            fh.write(text)
        out.append((name, dst))
    return out
