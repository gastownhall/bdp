// Cross-check the normative table independently of the generated enum.
const assert = require("node:assert/strict");

module.exports = (protocol, codes, validate) => {
  const groups = [
    [400, "never", "invalid-parameter malformed-request validation-failed"],
    [401, "after-state-change", "unauthenticated"],
    [403, "after-state-change", "forbidden"],
    [404, "after-state-change", "resource-not-found"],
    [405, "never", "method-not-allowed"],
    [406, "never", "not-acceptable unsupported-version"],
    [409, "after-state-change", "identity-taken referential-integrity"],
    [410, "after-state-change", "resource-retired"],
    [410, "never", "cursor-expired"],
    [412, "after-state-change", "precondition-failed revision-mismatch"],
    [413, "never", "request-too-large"],
    [415, "never", "unsupported-media-type"],
    [422, "never", "limit-exceeded"],
    [429, "after-delay", "rate-limited"],
    [501, "never", "capability-not-supported"],
    [502, "never", "upstream-failure"],
    [503, "after-delay", "temporarily-unavailable"],
    [503, "never", "outcome-unknown committed-result-unavailable"],
  ];
  const table = protocol.split("| Problem.code | HTTP | retry | Condition |")[1].split("\n\n")[0];
  const rows = table
    .split("\n")
    .slice(2)
    .map((line) =>
      line
        .split("|")
        .slice(1, 4)
        .map((s) => s.trim()),
    );
  const expected = groups.flatMap(([status, retry, names]) =>
    names.split(" ").map((code) => [code, String(status), retry]),
  );
  assert.deepEqual(rows.sort(), expected.sort());
  assert.deepEqual(
    [...codes].sort(),
    expected.map(([code]) => code),
  );
  const problem = validate("Problem");
  function accepts(doc, { allow, protectedPending } = {}) {
    if (!problem(doc) || doc.type !== "tag:bdp.dev,2026:problem/" + doc.code) return false;
    const [, status, retry] = rows.find(([name]) => name === doc.code);
    if (doc.status !== Number(status) || (doc.status === 405 && !allow)) return false;
    return (
      doc.retry === retry ||
      (doc.code === "outcome-unknown" && doc.retry === "after-delay" && protectedPending === true)
    );
  }
  for (const [code, status, retry] of rows) {
    const doc = {
      type: "tag:bdp.dev,2026:problem/" + code,
      title: code,
      code,
      status: +status,
      retry,
    };
    const headers = { allow: "GET, HEAD" };
    assert.ok(accepts(doc, headers));
    assert.ok(!accepts({ ...doc, status: +status + 1 }, headers));
    assert.ok(!accepts({ ...doc, type: "urn:other" }, headers));
    assert.ok(!accepts({ ...doc, retry: retry === "never" ? "after-delay" : "never" }, headers));
    if (code === "method-not-allowed") assert.ok(!accepts(doc));
    if (code === "outcome-unknown")
      assert.ok(accepts({ ...doc, retry: "after-delay" }, { protectedPending: true }));
  }
  const bad = {
    type: "tag:bdp.dev,2026:problem/malformed-request",
    code: "malformed-request",
    title: "Incomplete backup",
    status: 400,
    retry: "never",
  };
  const report = {
    imported: 2,
    skipped: 1,
    created: 1,
    updated: 0,
    unchanged: 1,
    conflicts: [],
    acceptedThrough: 3,
  };
  const middle = { ...bad, partialReport: report, offendingRecord: 4 };
  assert.ok(problem(middle));
  assert.ok(problem({ ...bad, partialReport: report })); // no trailer

  // Both history directions use the same refusal before records are exchanged.
  for (const [start, end] of [
    ["[export-snapshot]", "### 6.3"],
    ["[import-faithful]", "[import-progress]"],
  ]) {
    const clause = protocol.split(start)[1].split(end)[0];
    assert.match(clause, /501\s+`capability-not-supported`/);
  }
  // A 409 does not determine the outcome arm. The operation supplies
  // its typed error unchanged, including a scalar.
  const conflict = {
    type: "tag:bdp.dev,2026:problem/identity-taken",
    title: "Conflict",
    status: 409,
    code: "identity-taken",
    retry: "after-state-change",
  };
  assert.ok(accepts(conflict));
  function settle(outcome, opened) {
    const reply = { cause: "example", callId: "c1", outcome };
    assert.ok(validate("Reply")(reply));
    return {
      status: opened ? 200 : outcome.kind === "failure" ? 409 : outcome.problem.status,
      reply,
    };
  }
  for (const opened of [false, true]) {
    for (const error of ["self-link", { kind: "already-claimed" }]) {
      assert.deepEqual(settle({ kind: "failure", error: structuredClone(error) }, opened), {
        status: opened ? 200 : 409,
        reply: { cause: "example", callId: "c1", outcome: { kind: "failure", error } },
      });
    }
    for (const fault of [conflict, bad])
      assert.deepEqual(settle({ kind: "fault", problem: structuredClone(fault) }, opened), {
        status: opened ? 200 : fault.status,
        reply: { cause: "example", callId: "c1", outcome: { kind: "fault", problem: fault } },
      });
  }
  for (const offendingRecord of [0, -1, 2.5, "4"])
    assert.ok(!problem({ ...middle, offendingRecord }));
  for (const partialReport of [null, {}, { ...report, acceptedThrough: -1 }])
    assert.ok(!problem({ ...middle, partialReport }));
};
