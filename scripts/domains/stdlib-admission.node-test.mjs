import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const spec = readFileSync(
  new URL("../../specs/src/packages/stdlib/stdlib.lumen.md", import.meta.url),
  "utf8",
).replace(/\s+/g, " ");

// Observe the boundary between checking a request and invoking a read.
function graph(depth, maxGraphDepth, read) {
  if (maxGraphDepth !== undefined && depth > maxGraphDepth) {
    return { status: 400, code: "invalid-parameter", stdlibReason: "graph-depth-exceeded" };
  }
  return read(depth);
}
test("graph checks depth after access and before dispatch, independent of results", () => {
  assert.match(
    spec,
    /\[graph-depth-bound\][^#]*before dispatch[^#]*bare 400[^#]*invalid-parameter[^#]*graph-depth-exceeded/,
  );
  for (const edges of [[], ["ab", "bc", "cd"]]) {
    const calls = [];
    const read = (depth) => {
      calls.push(depth);
      return edges.slice(0, depth);
    };
    assert.deepEqual(graph(2, 2, read), edges.slice(0, 2));
    assert.deepEqual(graph(3, 2, read), {
      status: 400,
      code: "invalid-parameter",
      stdlibReason: "graph-depth-exceeded",
    });
    assert.deepEqual(calls, [2]);
    assert.deepEqual(graph(3, undefined, read), edges);
    assert.deepEqual(calls, [2, 3]);
  }
});

test("search caps returned hits, not the candidate set", () => {
  assert.match(spec, /\[search-not-paged\][^#]*MUST NOT refuse[^#]*candidates/);
  const corpus = [
    { text: "common", body: { active: false } },
    { text: "common", body: { active: true } },
    { text: "common rare", body: { active: true } },
  ];
  const limit = 1;
  function search(text, path, filterFields) {
    if (
      filterFields &&
      !filterFields.some((p) => p.length === path.length && p.every((x, i) => x === path[i]))
    ) {
      // This example provider elects to decline unlisted predicate paths.
      return { status: 422, outcome: { kind: "fault", problem: { code: "limit-exceeded" } } };
    }
    return corpus
      .filter((row) => row.text.includes(text) && path.reduce((v, k) => v[k], row))
      .slice(0, limit);
  }
  const path = ["body", "active"];
  for (const [term, index] of [
    ["common", 1],
    ["rare", 2],
  ]) {
    assert.deepEqual(search(term, path, [path]), [corpus[index]]);
    assert.deepEqual(search(term, path, undefined), [corpus[index]]);
    assert.deepEqual(search(term, path, [["body"]]), {
      status: 422,
      outcome: { kind: "fault", problem: { code: "limit-exceeded" } },
    });
  }
});
