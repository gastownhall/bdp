// Run with the rc7.py output directory. Exercise the two contracts independently.
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const Ajv = require("ajv/dist/2020");
const read = (name) => JSON.parse(readFileSync(join(process.argv[2], name)));
const ajv = new Ajv({ strict: false, validateFormats: false });
ajv.addSchema(read("set1.schema.json"), "urn:bdp:counts");
const ops = read("operations.json");
const valid = (member, slot) => ajv.getSchema(`urn:bdp:counts${ops[`stdlib/${member}`][slot]}`);
const args = valid("groupCount", "arguments");
const by = ["body", "status"];
assert.ok(args({ by }));
assert.ok(args({ by, where: { kind: "all", of: [] } }));
for (const bad of [{}, { by: [] }, { by: "status" }, { by, scope: null }, { by, where: {} }]) {
  assert.ok(!args(bad));
}
assert.ok(!valid("count", "arguments")({ by }));
assert.ok(valid("count", "arguments")({}));
const groups = valid("groupCount", "success");
const total = valid("count", "success");
assert.ok(total(0));
assert.ok(!total([]));
assert.ok(groups([]));
for (const bad of [
  1,
  [{}],
  [{ count: 1 }],
  [{ key: "x", count: 0 }],
  [{ key: "x", count: 1.5 }],
  [{ key: "open" }],
]) {
  assert.ok(!groups(bad));
}

// group-count-membership and group-count-result. These are visible point-read
// values after computation. A matching resource contributes once even with two hits.
function reference(rows) {
  const buckets = [];
  for (const row of rows) {
    if (!row.visible || !row.hits) continue;
    const key = row.body.status ?? null;
    const found = buckets.find((item) => item.key === key);
    if (found) found.count++;
    else buckets.push({ key, count: 1 });
  }
  return buckets;
}
for (const key of [[], [1, 2], {}, { a: 1 }]) {
  assert.ok(!groups([{ key, count: 1 }]));
}
assert.ok(!args({ by: [by, by] }));
const rows = [false, 0, "0", "open", "open", 1.5, true, 1].map((status) => ({
  visible: true,
  hits: 2,
  body: { status },
}));
rows.push({ visible: true, hits: 1, body: {} });
rows.push({ visible: true, hits: 1, body: { status: null } });
rows.push({ visible: true, hits: 1, body: { status: "" } });
rows.push({ visible: false, hits: 1, body: { status: "hidden" } });
rows.push({ visible: true, hits: 0, body: { status: "excluded" } });
const result = reference(rows);
assert.ok(groups(result));
assert.deepEqual(result, [
  { key: false, count: 1 },
  { key: 0, count: 1 },
  { key: "0", count: 1 },
  { key: "open", count: 2 },
  { key: 1.5, count: 1 },
  { key: true, count: 1 },
  { key: 1, count: 1 },
  { key: null, count: 2 },
  { key: "", count: 1 },
]);
assert.equal(
  result.reduce((sum, item) => sum + item.count, 0),
  rows.length - 2,
);
assert.deepEqual(reference(rows.slice(-2)), []);
