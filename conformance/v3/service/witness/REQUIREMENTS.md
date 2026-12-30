# Authored requirement inventory

Run `python -B -m witness.requirement_inventory` in conformance/v3/service
with the service dependencies. The service suite checks the baseline.
Each row carries a source digest, line and heading context. The key is
source path plus authored ID. A move needs review. Title changes keep
the key. Source files include proposals and parallel package versions,
so this union cannot serve as one installation's mandatory denominator.

The scanner collects bracketed headings and list items in literate sources,
including CLI bullets and clauses outside Requirements. It excludes fenced
examples. Audit rows flag uppercase normative terms outside identified
heading sections for manual review. This heuristic can flag list prose
and miss implicit obligations. Check changed prose with the existing
[positive and negative evidence gate](../../../quality/README.md).

Review each added or removed key in requirement_baseline.tsv. The columns
are source, ID, suite status and rationale. Missing means no reviewed pair
recorded here. Partial identifies bounded evidence and a remaining gap.
The first review covers the five discrepancies in
[#1462](https://github.com/gastownhall/bdp/issues/1462). Check the
[CLI map](../../client/COVERAGE.md) and [Issue cases](../../issue/README.md)
before adding tests. Keep the earlier ledger and frozen evidence separate.

This baseline awards no full coverage and runs no subject. A later case
review needs positive and adverse evidence or documented equivalents.
A run must account separately for passes, failures, blocked and omitted
checks and reasoned inapplicability. Missing mandatory support fails.
