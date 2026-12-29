import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync, readdirSync } from "node:fs";
import { resolve } from "node:path";
import test from "node:test";
import {
  discoveredTests,
  inferredRunner,
  isTestPath,
  runners,
  readManifest,
  root,
  routeEntries,
  validateManifest,
} from "./test-routing.mjs";

const manifest = readManifest(),
  paths = discoveredTests();
test("every discovered test has one explicit assignment, including the historical inventory", () => {
  validateManifest(manifest, paths);
  assert.equal(manifest.tests.filter((entry) => entry.lane === "archive").length, 48);
  assert.throws(() => routeEntries("archive"), /Unknown executable lane/);
  assert(
    manifest.tests.some(
      (entry) =>
        entry.path === "scripts/call-stream.node-test.mjs" &&
        entry.runner === "node" &&
        entry.lane === "current",
    ),
  );
  assert(
    manifest.tests.some(
      (entry) => entry.path === "scripts/set1/test_memory_graph.py" && entry.lane === "artifact",
    ),
  );
});
test("unassigned, stale, duplicate, unknown-lane and wrong-runner accounting fails closed", () => {
  assert.throws(() => validateManifest(manifest, [...paths, "packages/new/src/new.test.ts"]));
  assert.throws(() => validateManifest(manifest, paths.slice(1)));
  for (const entry of [
    { ...manifest.tests[0], lane: "future" },
    { ...manifest.tests[0], runner: "python" },
    { ...manifest.tests[0], reason: "" },
  ]) {
    const changed = structuredClone(manifest);
    changed.tests[0] = entry;
    assert.throws(() => validateManifest(changed, paths));
  }
  const duplicate = structuredClone(manifest);
  duplicate.tests.push(duplicate.tests[0]);
  assert.throws(() => validateManifest(duplicate, paths));
  assert.throws(() => routeEntries("all"));
});
test("full command covers every active Node file independently of shadow routing", () => {
  const pkg = JSON.parse(readFileSync(resolve(root, "package.json"), "utf8"));
  assert.equal(pkg.scripts.test, "pnpm test:node");
  assert.equal(pkg.scripts["test:node"], 'node --test "scripts/**/*.node-test.mjs"');
  for (const entry of manifest.tests) {
    if (entry.runner === "node") assert.match(entry.path, /^scripts\/.+\.node-test\.mjs$/);
  }
  for (const name of readdirSync(resolve(root, ".github/workflows")).filter((name) =>
    /\.ya?ml$/.test(name),
  )) {
    const workflow = readFileSync(resolve(root, ".github/workflows", name), "utf8");
    assert(!/test:(?:current|legacy|artifacts):shadow/.test(workflow));
  }
  const workflow = readFileSync(resolve(root, ".github/workflows/ci.yml"), "utf8");
  assert(workflow.includes("run: pnpm test:routing:shadow"));
  assert(workflow.includes("run: pnpm test\n"));
  assert(
    workflow.includes(
      "needs: [evidence, changes, specification, implementation, conformance-v3, python-client]",
    ),
  );
  for (const [key, job] of [
    ["EVIDENCE_RESULT", "evidence"],
    ["CLIENT_RESULT", "python-client"],
    ["V3_RESULT", "conformance-v3"],
  ]) {
    assert(workflow.includes(key + ": ${{ needs." + job + ".result }}"));
    assert(workflow.split('if [ "$EDITORIAL"')[0].includes('test "$' + key + '" = success'));
  }
});

test("shadow runner refuses an out-of-route file before launching its target suite", () => {
  const result = spawnSync(
    process.execPath,
    [resolve(root, "scripts/run-test-route.mjs"), "current", "scripts/set1/test_build.py"],
    { cwd: root, encoding: "utf8", timeout: 15000 },
  );
  assert(!result.error);
  assert.notEqual(result.status, 0);
  assert.match(result.stderr, /Unknown or out-of-route test/);
  assert(!result.stdout.includes("RUN  v"));
});

test("archive entries cannot be promoted into active suites", () => {
  for (const lane of ["current", "artifact"]) {
    const changed = structuredClone(manifest);
    changed.tests.find((entry) => entry.lane === "archive").lane = lane;
    assert.throws(() => validateManifest(changed, paths));
  }
});

test("discovery and runner validation share Node variants and Python conventions", () => {
  const examples = [
    ...["js", "mjs", "cjs", "ts", "mts", "cts", "jsx", "tsx"].map((extension) => [
      `scripts/new.node-test.${extension}`,
      "node",
    ]),
    ["scripts/other-test.py", "python"],
    ["scripts/other_test.py", "python"],
    ["scripts/test_other.py", "python"],
    ["apps/bdptest/src/example.test.ts", "archive"],
  ];
  for (const [path, runner] of examples) {
    assert(isTestPath(path));
    assert.equal(inferredRunner(path), runner);
    const changed = structuredClone(manifest);
    changed.tests.push({
      path,
      runner,
      lane: runner === "archive" ? "archive" : "artifact",
      reason: "Synthetic discovery control",
    });
    validateManifest(changed, [...paths, path]);
    assert.throws(() => validateManifest(manifest, [...paths, path]), /Unassigned new test/);
    changed.tests.at(-1).runner = runner === "node" ? "python" : "node";
    assert.throws(() => validateManifest(changed, [...paths, path]), /Wrong runner/);
  }
  for (const path of ["scripts/check.py", "scripts/contest.py", "scripts/x.node-test.txt"])
    assert.equal(isTestPath(path), false);
});

test("unsupported tests refuse before dispatch and both active runners are represented", () => {
  const path = "scripts/new.test.mjs";
  const changed = structuredClone(manifest);
  changed.tests.push({ path, lane: "artifact", runner: "archive", reason: "No active runner" });
  assert.throws(() => validateManifest(changed, [...paths, path]), /Unsupported test runner/);
  for (const runner of runners) assert(manifest.tests.some((entry) => entry.runner === runner));
});

test("an exact Python artifact selection executes and reports its dispatched file count", () => {
  const result = spawnSync(
    process.execPath,
    [
      resolve(root, "scripts/run-test-route.mjs"),
      "artifact",
      "scripts/check-spec-editorial-test.py",
    ],
    { cwd: root, encoding: "utf8", timeout: 15000 },
  );
  assert(!result.error);
  assert.equal(result.status, 0, result.stderr);
  assert.match(result.stdout, /dispatched 1 source files/);
  assert.match(result.stderr, /Ran \d+ tests/);
});
