/**
 * Guard for the generated OpenAPI parameter schemas (`scripts/lumen-to-openapi.py`, #613).
 *
 * An array-typed parameter (`schema = "[SortKey]"`) and a quoted literal (`schema = "\"*\""`)
 * used to lower to an EMPTY schema `{}`, so `?sort=`, `?include=`, `?omit=`, `?expand=` and
 * `If-None-Match` were published untyped. This reads the committed generated document (which
 * check-generated keeps current) and asserts no parameter is untyped, and that each array
 * parameter carries its encoding: scalar items ride core's comma-separated form
 * (`style: form`, `explode: false`); object items (SortKey) ride URL-encoded JSON
 * (`content: application/json`).
 *
 * Red/green: on main before #613 the "no parameter is untyped" test fails, naming 11.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const doc = JSON.parse(
  readFileSync(new URL("../specs/generated/openapi/core.openapi.json", import.meta.url), "utf8"),
);
const params = Object.entries(doc.paths).flatMap(([path, item]) =>
  Object.entries(item)
    .filter(([, op]) => op && typeof op === "object" && Array.isArray(op.parameters))
    .flatMap(([method, op]) => op.parameters.map((p) => ({ path, method, ...p }))),
);
const ref = (name) => ({ $ref: `#/components/schemas/${name}` });

test("no generated parameter is untyped", () => {
  const untyped = params.filter((p) => {
    const schema = p.schema ?? p.content?.["application/json"]?.schema;
    return !schema || Object.keys(schema).length === 0;
  });
  assert.deepEqual(
    untyped.map((p) => `${p.method} ${p.path} ${p.name}`),
    [],
    "parameters published with an empty schema",
  );
  for (const p of params) {
    assert.equal(
      "schema" in p && "content" in p,
      false,
      `${p.name}: schema and content are exclusive`,
    );
  }
});

test("?sort= is a JSON-encoded array of SortKey", () => {
  const sort = params.find((p) => p.path === "/-/enumerate" && p.name === "sort");
  assert.ok(sort, "enumerate declares ?sort=");
  assert.deepEqual(sort.content, {
    "application/json": { schema: { type: "array", items: ref("SortKey") } },
  });
});

test("selector lists are comma-separated typed arrays", () => {
  const items = { include: "JsonPointer", omit: "JsonPointer", expand: "LocalName" };
  const found = params.filter((p) => p.name in items);
  const reads = Object.keys(doc.paths).filter(
    (path) => path.endsWith("/-/enumerate") || path === "/{id}",
  );
  assert.ok(reads.includes("/{id}") && reads.includes("/-/enumerate"));
  for (const path of reads)
    assert.deepEqual(
      found
        .filter((p) => p.path === path && p.method === "get")
        .map((p) => p.name)
        .sort(),
      Object.keys(items).sort(),
      `GET ${path} offers each selector list exactly once`,
    );
  for (const p of found) {
    assert.deepEqual(p.schema, { type: "array", items: ref(items[p.name]) }, `${p.path} ${p.name}`);
    assert.equal(p.style, "form", `${p.path} ${p.name}`);
    assert.equal(p.explode, false, `${p.path} ${p.name}`);
  }
});

test("If-None-Match carries its literal", () => {
  const inm = params.find((p) => p.name === "If-None-Match");
  assert.deepEqual(inm.schema, { const: "*" });
});

test("Stream enumeration returns a generic page in stream order", () => {
  const op = doc.paths["/{stream}/-/enumerate"].get;
  assert.equal(op["x-bdp-primitive"], "enumerate");
  assert.equal(
    op.parameters.some((p) => p.name === "sort"),
    false,
  );
  assert.ok(op.parameters.some((p) => p.name === "stream" && p.in === "path" && p.required));
  assert.deepEqual(op.responses[200].content["application/json"].schema, ref("Page"));
});
