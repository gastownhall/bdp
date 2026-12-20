// Run with the rc7.py output directory. Exercise the two contracts independently.
const assert = require("node:assert/strict");
const { isDeepStrictEqual } = require("node:util");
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
for (const bad of [1, [{}], [{ count: 0 }], [{ count: 1.5 }], [{ key: "open" }]]) {
  assert.ok(!groups(bad));
}

// group-count-membership and group-count-result. These are visible point-read
// values after computation. A matching resource contributes once even with two hits.
function reference(rows) {
  const buckets = [];
  for (const row of rows) {
    if (!row.visible || !row.hits) continue;
    const key = row.body.status;
    const found = buckets.find((item) => isDeepStrictEqual(item.key, key));
    if (found) found.count++;
    else buckets.push(key === undefined ? { count: 1 } : { key, count: 1 });
  }
  return buckets;
}
const rows = [undefined, null, false, 0, "0", { a: 1, b: 2 }, { b: 2, a: 1 }, [1, 2], [2, 1]].map(
  (status) => ({ visible: true, hits: 2, body: status === undefined ? {} : { status } }),
);
rows.push({ visible: false, hits: 1, body: { status: "hidden" } });
rows.push({ visible: true, hits: 0, body: { status: "excluded" } });
const result = reference(rows);
assert.ok(groups(result));
assert.deepEqual(result, [
  { count: 1 },
  { key: null, count: 1 },
  { key: false, count: 1 },
  { key: 0, count: 1 },
  { key: "0", count: 1 },
  { key: { a: 1, b: 2 }, count: 2 },
  { key: [1, 2], count: 1 },
  { key: [2, 1], count: 1 },
]);
assert.equal(
  result.reduce((sum, item) => sum + item.count, 0),
  9,
);
assert.deepEqual(reference(rows.slice(-2)), []);
