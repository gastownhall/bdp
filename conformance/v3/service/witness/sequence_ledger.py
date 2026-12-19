"""Run the selected Core probes and derive a per-run ledger only from observed results."""
import json
import sys
import unittest

from .ledger import Ledger
from .oracle import pin
from .test_sequences import PIN, NAMED, PROFILE, Wire

BINDINGS = {
    "test_guarded_put": ("put-full-state-replace", "put-no-change-no-revision", "put-closed-input",
                         "put-guards-on-request-line", "rep-non-settable-members",
                         "rep-round-trip-fidelity", "integer-no-magnitude-bound"),
    "test_input_and_problem": ("caller-provenance-closed-input", "problem-rfc9457-members",
                               "problem-http-status-governs", "problem-fault-out-of-band"),
    "test_selector": ("selector-query-encoding", "selector-combine-rules", "projected-resource-partial-members"),
    "test_export_storage": ("storage-class-export-durable-only",),
    "test_reflection_and_negotiation": ("call-sequence-signature", "call-format-selection",
                                        "call-dispatch-rule"),
    "test_settlement": ("call-stream-settlement", "call-success-always-200"),
    "test_interrupted": ("call-stream-settlement",),
    "test_changes": ("changes-position", "changes-delivery", "change-event-one-per-resource-commit"),
    "test_bind": ("operation-is-resource",) + (("call-named-arguments",) if NAMED else ()),
    "test_discovery": ("service-descriptor-floor-routes", "capabilities-served-as-rep",
                       "scope-capabilities-versioned-requires-permanent",
                       "storage-class-intrinsic-validator-rev", "storage-class-intrinsic-wire-answers",
                       "show-selector-unsupported-faults", "show-selector-refusal-before-lookup",
                       "authority-core-authority-value", "authority-reserved-core-types"),
    "test_export_controls": ("export-honors-after-and-limit", "export-history-unfiltered",
                             "export-select-advertised", "export-begin-filtered-projected-flags",
                             "cursor-carries-selection"),
    "test_order": ("sort-key-missing-sorts-first", "list-condition-json-type-comparison",
                   "list-condition-field-path-array", "list-condition-internally-tagged",
                   "list-condition-sort-query-json"),
    "test_pins": ("rev-changes-with-state", "show-safe-no-declared-failure"),
    "test_state_equality": ("rev-unchanged-by-json-equality", "rev-changes-with-state"),
    "test_export": ("export-change-position", "export-chunk-framing"),
    "test_pages": ("enumerate-continuation", "revisions-continuation"),
}


def main():
    ledger = Ledger(dict(pin(), commit=PIN, tag=None))
    methods = set(unittest.defaultTestLoader.getTestCaseNames(Wire))
    if methods != set(BINDINGS):
        raise RuntimeError(f"missing or stale test bindings: {methods ^ set(BINDINGS)}")
    failed = False
    for method, ids in BINDINGS.items():
        result = unittest.TextTestRunner().run(Wire(method))
        if result.testsRun != 1 or result.skipped:
            raise RuntimeError("missing verdict: " + method)
        failed |= not result.wasSuccessful()
        for key in ids:
            (ledger.covers if result.wasSuccessful() else ledger.fails)(method, key, "")
    report = ledger.report()
    report["profile"] = PROFILE
    report["scope"] = "local V3 loopback only, partial exercise per group, no release verdict"
    json.dump(report, sys.stdout, indent=2)
    print()
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
