// Offline reference cases for [issue-claim-actor]. No provider required.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const source = readFileSync(
  new URL("../../specs/src/packages/issue/rc7/operations.lumen.md", import.meta.url),
  "utf8",
);
const operations = {
  claimIssue: ["ClaimError", "alreadyClaimed", "closed"],
  claimNextIssue: ["ClaimNextError", "noneReady"],
  heartbeatIssue: ["HeartbeatError", "notClaimed", "notOwner", "leaseExpired"],
  releaseIssue: ["ReleaseError", "notClaimed", "notOwner"],
};

test("each ownership operation declares the new failure alongside its existing domain", () => {
  for (const [op, [error, ...prior]] of Object.entries(operations)) {
    const section = source.split(`## ${op}\n`)[1].split("\n## ")[0];
    assert.ok(section.includes(`Result<rep<Issue>, ${error}>`));
    const body = source.split(`type ${error} is union {`)[1].split("\n}")[0];
    const names = [...body.matchAll(/^ {2}(\w+) \{\}$/gm)].map(([, name]) => name);
    assert.deepEqual(names.sort(), [...prior, "actorRequired"].sort());
  }
  assert.match(source, /\[issue-claim-actor\][\s\S]*?`actor-required` failure[\s\S]*?HTTP 409/);
  assert.equal(source.match(/^ {2}actorRequired \{\}$/gm).length, 4);
});

// An explicit local policy accepts identity evidence from a trusted session.
// These examples assume a ready Task or a live, unexpired claim as appropriate.
function invoke(op, issue, session, request) {
  if (!session.permitted) return { status: 403, code: "forbidden" };
  assert.ok(!request.provenance || session.provenance, "only admitted requests reach dispatch");
  const failure = (kind) => ({ status: 409, outcome: { kind: "failure", error: { kind } } });
  const identities = new Set(session.approved);
  if (identities.size !== 1) return failure("actor-required");
  const [actor] = identities;
  if (op === "claimIssue" || op === "claimNextIssue") {
    if (issue.assignee) return failure(op === "claimIssue" ? "already-claimed" : "none-ready");
    issue.assignee = actor;
    issue.expires = 1;
  } else {
    if (!issue.assignee) return failure("not-claimed");
    if (actor !== issue.assignee) return failure("not-owner");
    if (op === "heartbeatIssue") issue.expires++;
    else {
      assert.equal(request.ifAssignee, issue.assignee);
      delete issue.assignee;
      delete issue.expires;
    }
  }
  issue.revision++;
  return { status: 200 };
}

function fixture(op) {
  const row = { revision: 1 };
  if (op === "heartbeatIssue" || op === "releaseIssue")
    Object.assign(row, { assignee: "alice", expires: 1 });
  return row;
}

test("unresolved ownership fails after dispatch, independently of provenance", () => {
  for (const op of Object.keys(operations)) {
    const issue = fixture(op);
    const initial = structuredClone(issue);
    for (const approved of [[], ["alice", "bob"], ["bob", "alice"]]) {
      for (const provenance of [false, true]) {
        const session = { approved, permitted: true, provenance };
        const request = { metadata: { actor: "alice" } };
        if (op === "releaseIssue") request.ifAssignee = "alice";
        if (provenance) request.provenance = { principals: [{ id: "urn:demo:alice" }] };
        assert.deepEqual(invoke(op, issue, session, request), {
          status: 409,
          outcome: { kind: "failure", error: { kind: "actor-required" } },
        });
        assert.deepEqual(issue, initial);
      }
    }
    assert.deepEqual(invoke(op, issue, { permitted: false, approved: [] }, {}), {
      status: 403,
      code: "forbidden",
    });
    assert.deepEqual(issue, initial);
  }
});

test("one approved local actor can exercise ownership but assertions cannot transfer it", () => {
  const alice = { approved: ["alice"], permitted: true, provenance: false };
  const bob = { approved: ["bob"], permitted: true, provenance: false };
  for (const claim of ["claimIssue", "claimNextIssue"]) {
    const issue = fixture(claim);
    assert.equal(invoke(claim, issue, alice, {}).status, 200);
    assert.equal(issue.assignee, "alice");
    const claimed = structuredClone(issue);
    for (const op of ["claimIssue", "heartbeatIssue", "releaseIssue"]) {
      const request = { metadata: { actor: "alice" } };
      if (op === "releaseIssue") request.ifAssignee = "alice";
      const expected = op === "claimIssue" ? "already-claimed" : "not-owner";
      assert.deepEqual(invoke(op, issue, bob, request), {
        status: 409,
        outcome: { kind: "failure", error: { kind: expected } },
      });
      assert.deepEqual(issue, claimed);
    }
    assert.equal(invoke("heartbeatIssue", issue, alice, {}).status, 200);
    assert.equal(issue.expires, 2);
    assert.equal(invoke("releaseIssue", issue, alice, { ifAssignee: "alice" }).status, 200);
    assert.deepEqual(issue, { revision: 4 });
  }
});
