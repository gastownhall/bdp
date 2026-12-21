// Run against rc7.py output. Resolve each limits validator through the operation index.
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const Ajv = require("ajv/dist/2020");
const read = (name) => JSON.parse(readFileSync(join(process.argv[2], name)));
const ajv = new Ajv({ strict: false, validateFormats: false });
ajv.addSchema(read("set1.schema.json"), "urn:bdp:fields");
const operations = read("operations.json");
const path = ["body", "ready"];
for (const route of [
  "core/list",
  "stdlib/query",
  "stdlib/count",
  "stdlib/groupCount",
  "stdlib/search",
]) {
  const valid = ajv.getSchema(`urn:bdp:fields${operations[route].limits}`);
  assert.ok(valid({}));
  assert.ok(valid({ filterFields: [] }));
  assert.ok(valid({ filterFields: [path] }));
  for (const filterFields of [null, ["body.ready"], [path, path], [["body", 1]]]) {
    assert.ok(!valid({ filterFields }));
  }
  assert.equal(valid({ sortFields: [path] }), ["core/list", "stdlib/query"].includes(route));
  assert.ok(!valid({ sortFields: [path, path] }));
}
