// Offline reference examples for [issue-scheduling-cycle]. No provider required.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const source = readFileSync(
  new URL("../../specs/src/packages/issue/rc7/issue.lumen.md", import.meta.url),
  "utf8",
);
const clause = source.split("#### [issue-scheduling-cycle]")[1].split("\n#### ")[0];
const rows = new Map(
  [...clause.matchAll(/^\| (.+?) \| (\d+) \| `([\w-]+)` \| `([\w-]+)` \|$/gm)].map(
    ([, name, status, code, retry]) => [name, { status: Number(status), code, retry }],
  ),
);

// Each tuple holds source, kind and target. Retained edges exclude replacements.
function cyclic(edges) {
  const outgoing = new Map();
  for (const [from, kind, to] of edges) {
    if (!["blocks", "conditional-blocks", "parent"].includes(kind)) continue;
    if (!outgoing.has(from)) outgoing.set(from, []);
    outgoing.get(from).push(to);
  }
  const active = new Set();
  const done = new Set();
  function visit(id) {
    if (done.has(id)) return false;
    if (active.has(id)) return true;
    active.add(id);
    if (outgoing.get(id)?.some(visit)) return true;
    active.delete(id);
    done.add(id);
    return false;
  }
  return [...outgoing.keys()].some(visit);
}

function diagnose(proposed, retained) {
  if (cyclic(proposed)) return rows.get("Proposed edges alone");
  if (cyclic([...proposed, ...retained])) return rows.get("Requires retained destination edges");
  return null;
}

const parent = ["B", "parent", "A"];
const block = ["A", "blocks", "B"];
const conditional = ["A", "conditional-blocks", "C"];
const closing = ["C", "blocks", "B"];

test("the same proposed cycle is invalid in either input order", () => {
  for (const input of [
    [parent, block],
    [block, parent],
    [conditional, parent, closing],
  ]) {
    assert.deepEqual(diagnose(input, []), {
      status: 400,
      code: "validation-failed",
      retry: "never",
    });
  }
});

test("only a retained scheduling edge makes the refusal state-dependent", () => {
  const update = [parent];
  for (const retained of [[block], [conditional, closing]]) {
    assert.deepEqual(diagnose(update, retained), {
      status: 409,
      code: "referential-integrity",
      retry: "after-state-change",
    });
    assert.equal(diagnose(update, retained.slice(1)), null);
  }
  for (const kind of ["related", "relates-to", "waits-for"]) {
    assert.equal(diagnose(update, [["A", kind, "B"]]), null);
  }
});

test("a failed predicate is separate from graph validation", () => {
  assert.match(clause, /412 `precondition-failed`/);
  const owners = {
    A: { rev: "a1", dependencies: [block] },
    B: { rev: "b1", title: "B" },
  };
  const original = structuredClone(owners);
  function attempt(expectedTitle) {
    if (expectedTitle !== undefined && expectedTitle !== owners.B.title)
      return { status: 412, code: "precondition-failed" };
    const problem = diagnose([parent], owners.A.dependencies);
    if (problem) return problem;
    owners.B = { ...owners.B, rev: "b2", parent: "A" };
    return { status: 200 };
  }
  assert.deepEqual(attempt("other"), { status: 412, code: "precondition-failed" });
  assert.equal(attempt("B").status, 409);
  assert.deepEqual(attempt(), attempt("B"));
  assert.deepEqual(owners, original);
  owners.A = { rev: "a2", dependencies: [] };
  assert.equal(attempt("B").status, 200);
  assert.deepEqual(owners.B, { rev: "b2", title: "B", parent: "A" });
});
