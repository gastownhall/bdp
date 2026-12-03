// The provider-kit's qualification VERDICT. The spec-clause census (`coverage.json` + `loadCoverage`
// + `harvest`) was RETIRED — gastownhall/bdp#556. It was a hand-pinned, positional sha manifest that
// had drifted from the spec and was enforced by nothing in CI: `loadCoverage` threw "Spec changed" on
// the stale pin, so every run that reached it was already a harness-error, and `claimEligible` was
// already always false. The live, independent evidence that the checker can fail at all is the
// discrimination suite (`scripts/wire-discrimination.node-test.mjs`), which this retirement leaves
// untouched. The verdict is now computed from the EXECUTED obligation rows alone — the checks that
// actually run against a provider.
export function qualify(report, expected = {}) {
  const census = (rows, ids) =>
    Array.isArray(ids) &&
    ids.length > 0 &&
    rows.length === ids.length &&
    new Set(rows.map((r) => r.id)).size === ids.length &&
    rows.every((r) => ids.includes(r.id));
  report.qualificationComplete =
    census(report.obligations, expected.executionIds) &&
    report.obligations.every((r) =>
      r.state === "not-applicable" ? r.required === false : r.required === true,
    ) &&
    report.obligations.every((r) => ["pass", "not-applicable"].includes(r.state)) &&
    report.lifecycle.provision === "pass" &&
    report.lifecycle.cleanup === "pass";
  report.claimEligible = report.qualificationComplete;
  report.state =
    report.lifecycle.cleanup === "harness-error" ||
    report.obligations.some((r) => r.state === "harness-error")
      ? "harness-error"
      : report.obligations.some((r) => r.state === "fail")
        ? "fail"
        : report.qualificationComplete
          ? "pass"
          : "incomplete";
  report.exitCode =
    report.state === "pass"
      ? 0
      : report.state === "fail"
        ? 1
        : report.state === "harness-error"
          ? 3
          : 2;
  return report;
}
