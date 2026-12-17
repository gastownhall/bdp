// Consumer smoke test. Reads the build directory only.
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const Ajv = require("ajv/dist/2020.js");

const bytes = (name) => readFileSync(join(process.argv[2], name));
const read = (name) => JSON.parse(bytes(name));
const manifest = read("manifest.json");
for (const [name, expected] of Object.entries(manifest.sha256)) {
  assert.equal(createHash("sha256").update(bytes(name)).digest("hex"), expected, name);
}
const doc = read("set1.schema.json");
const ops = read("operations.json");
const graph = read("schema-refs.json");
const source = read("closure.json");
const ajv = new Ajv({ strict: false, validateFormats: false });
doc.$id = "urn:bdp:set1";
ajv.addSchema(doc);
const validator = (name) => ajv.getSchema(`${doc.$id}#/$defs/${name}`);
const keys = Object.keys(doc.$defs).sort();
assert.deepEqual(Object.keys(graph).sort(), keys);
assert.deepEqual(Object.keys(source).sort(), keys);
for (const key of keys) {
  assert.match(key, /^(model|core|stdlib)\./);
  assert.ok(validator(key), key);
  const refs = new Set();
  JSON.stringify(doc.$defs[key], (name, value) => {
    if (name === "$ref") {
      assert.match(value, /^#\/\$defs\//);
      refs.add(value.slice(8));
    }
    return value;
  });
  assert.deepEqual([...refs].sort(), graph[key], key);
}
function reachable(key, adjacency) {
  const found = new Set([key]);
  for (const item of found) {
    for (const next of adjacency[item]) found.add(next);
  }
  return [...found].sort();
}
let roots = 0;
for (const [path, op] of Object.entries(ops)) {
  const [pack, ...parts] = path.split("/");
  const name = parts.join("/");
  assert.equal(op.memberPointer, `/body/members/${name.replaceAll("/", "~1")}`);
  assert.equal(op.memberName, name);
  assert.deepEqual(op.packageAuthority, manifest.authorities[pack]);
  assert.equal(op.transport, path === "core/show" ? "GET" : "Call");
  for (const role of ["arguments", "success", ...(op.limits ? ["limits"] : [])]) {
    const key = [pack, ...parts, role].join(".");
    assert.equal(op[role], `#/$defs/${key}`);
    assert.deepEqual(reachable(key, graph), op[`${role}SchemaClosure`]);
    assert.deepEqual(reachable(key, source), op[`${role}Closure`]);
    roots++;
  }
}
assert.equal(
  roots,
  2 * Object.keys(ops).length + Object.values(ops).filter((op) => op.limits).length,
);
function check(name, value, valid = true) {
  const validate = validator(name);
  assert.equal(validate(value), valid, `${name} ${JSON.stringify(validate.errors)}`);
}
const target = { id: "a" };
check("core.show.arguments", { target });
check("core.show.arguments", { refs: [target] }, false);
for (const verb of ["show", "list", "create", "update", "delete"]) {
  const base = verb === "list" ? {} : verb === "create" ? { type: "task" } : { target };
  check(`core.${verb}.arguments`, base);
  check(`core.${verb}.arguments`, { ...base, scope: null }, false);
}
check("core.update.arguments", { target: { ...target, rev: "1" } }, false);
const edit = { kind: "replace", value: 42 };
check("core.update.arguments", { target, body: edit });
check("core.update.arguments", { target, metadata: edit }, false);
check("core.update.arguments", { target, metadata: { ...edit, value: {} } });
check("core.ListLimits", { conditions: ["is-type"], sort: false, selector: false, maxLimit: 0 });
for (const value of [
  { maxLimit: -1 },
  { maxLimit: 1.5 },
  { conditions: ["has", "has"] },
  { conditions: ["isType"] },
])
  check("core.ListLimits", value, false);
const via = { kind: "via", edge: { type: "rel" }, direction: "in" };
const deep = { kind: "not", expr: via };
check("model.GraphExpression", deep);
check("model.BeadExpression", deep, false);
check("model.BeadExpression", { kind: "not", expr: { kind: "literal", value: false } });
check("model.BeadExpression", { kind: "isType", type: { type: "task" }, match: "exact" });
check("core.listCondition", { kind: "is-type", type: { type: "task" } });
check("model.BeadSchema", { kind: "array", element: { kind: "any" } });
check("model.BeadSchema", { kind: "array", element: { kind: "bogus" } }, false);
const pinned = { ...target, rev: "r0" };
const relationships = {
  create: { source: { id: "a" }, target, type: "links" },
  update: { target, body: { kind: "replace", value: {} } },
  delete: { target },
  show: { target: pinned },
  list: {},
  graph: { roots: [target] },
};
for (const [verb, args] of Object.entries(relationships)) {
  const op = ops[`stdlib/relationship/${verb}`];
  assert.equal(op.transport, "Call");
  const schema = `stdlib.relationship.${verb}.arguments`;
  check(schema, args);
  for (const scope of [null, "https://scope.example/"]) check(schema, { ...args, scope }, false);
  if (verb === "update" || verb === "delete") check(schema, { ...args, target: pinned }, false);
}
for (const dryRun of [true, false])
  check("stdlib.relationship.delete.arguments", { target, dryRun });
const deletion = doc.$defs["stdlib.relationship.delete.arguments"].properties;
assert.equal(deletion.dryRun.default, true);
assert.equal(deletion.cascade.default, false);
assert.equal(doc.$defs["stdlib.relationship.list.limits"].$ref, "#/$defs/core.ListLimits");
const reads = {
  query: { where: { kind: "all", of: [] } },
  count: {},
  search: { text: "migration" },
};
for (const [name, args] of Object.entries(reads)) {
  const schema = `stdlib.${name}.arguments`;
  check(schema, args);
  for (const scope of [null, "https://scope.example/"]) check(schema, { ...args, scope }, false);
}
check("stdlib.query.arguments", { where: { kind: "not", expr: 42 } }, false);
check("stdlib.query.success", [{ id: target, type: "task" }]);
check("stdlib.query.success", [{}], false);
console.log(
  keys.length,
  "schemas compiled,",
  roots,
  "closures checked, example validations passed",
);
