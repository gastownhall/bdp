const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const Ajv = require("ajv/dist/2020.js");
const addFormats = require("ajv-formats");
const ajv = new Ajv({ strict: false });
addFormats(ajv);
const schema = JSON.parse(readFileSync(process.argv[2], "utf8"));
ajv.addSchema(schema, "urn:bdp:tags");
const valid = (name) => ajv.getSchema(`urn:bdp:tags#/$defs/issue.${name}`);
const tags = JSON.parse(readFileSync(0, "utf8"));
const entry = valid("DependencyEntry");
const target = { id: "b" };
const source = { id: "a" };
for (const [tag, [name]] of Object.entries(tags)) {
  const concrete = valid(name);
  for (const kind of [...Object.keys(tags), "unknown"]) {
    const dependency = { kind, target };
    assert.equal(concrete(dependency), kind === tag, name);
    assert.equal(entry({ source, dependency }), kind !== "unknown", kind);
  }
  assert.equal(concrete({ target }), false, name);
}
assert.equal(entry({ source, dependency: { target } }), false);
console.log(Object.keys(tags).length, "dependency discriminators verified");
