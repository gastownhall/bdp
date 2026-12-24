// Independent checks on compiler output. Run against the --memory directory.
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const Ajv = require("ajv/dist/2020.js");
const addFormats = require("ajv-formats");

const bytes = (file) => readFileSync(join(process.argv[2], file));
const read = (file) => JSON.parse(bytes(file));
const manifest = read("manifest.json");
for (const [file, hash] of Object.entries(manifest.sha256)) {
  assert.equal(createHash("sha256").update(bytes(file)).digest("hex"), hash);
}
const schema = read("set1.schema.json");
const ajv = new Ajv({ strict: false, logger: false });
addFormats(ajv, { mode: "full", formats: ["uri"] });
ajv.addSchema(schema, "urn:bdp:memory");
const validator = (key) => ajv.getSchema(`urn:bdp:memory#/$defs/${key}`);
const authority = validator("model.Authority");
for (const uri of Object.values(manifest.authorities)) assert.ok(authority(uri), uri);
for (const bad of [
  "relative/path",
  "https://example.test/%zz",
  "https://example.com/\\path",
  "https://example.com/€",
  "https://example.com/\ud800",
  "https://example.com/a b",
  "https://example.com/%",
  "urn:bad space",
  { id: "urn:old", rev: "1" },
])
  assert.ok(!authority(bad), JSON.stringify(bad));
assert.ok(authority("https://example.test/contracts/1"));
assert.ok(authority("urn:example:offline"));
assert.ok(authority("https://example.com/%E2%82%AC"));
assert.ok(authority("urn:example:opaque"));
assert.ok(authority("https://example.com:443/schema"));
const graph = read("schema-refs.json");
const source = read("closure.json");
for (const [key, def] of Object.entries(schema.$defs)) {
  assert.ok(validator(key), key);
  for (const slot of [def, ...Object.values(def.properties ?? {})]) {
    assert.ok(!Object.hasOwn(slot, "x-bdp-sequence"), key);
  }
  const refs = new Set();
  JSON.stringify(def, (name, value) => {
    if (name === "$ref") refs.add(value.split("/").pop());
    return value;
  });
  assert.deepEqual([...refs].sort(), graph[key]);
  for (const edge of [...source[key], ...refs]) assert.ok(schema.$defs[edge], edge);
}
const graphTypes = Object.hasOwn(schema.$defs, "model.GraphType");
const [pkg, ...rows] = read("memory.members.json");
const members = rows.filter((r) => r.type !== "PackageDefinition");
if (graphTypes) {
  const definitions = rows.filter((r) => r.type === "PackageDefinition");
  assert.equal(definitions.length, 1);
  assert.deepEqual(pkg.body.definition, definitions[0].id);
  for (const row of members) assert.deepEqual(row.body.definition, definitions[0].id);
  assert.deepEqual(
    members
      .filter((r) => r.type === "RelationshipType")
      .map((r) => r.body.memberName)
      .sort(),
    ["Containment", "Governance", "Requires", "Supersession"],
  );
}
const expectedCount = graphTypes ? 29 : 25;
const operations = read("operations.json");
assert.equal(pkg.type, "Package");
assert.equal(Object.keys(pkg.body.members).length, expectedCount);
assert.equal(new Set(members.map((r) => r.id.id)).size, expectedCount);
assert.equal(members.filter((r) => r.type === "Operation").length, 19);
assert.equal(members.filter((r) => r.type === "BeadType").length, 6);
for (const rep of [pkg, ...members]) {
  assert.equal(rep.authority, manifest.authorities.model);
  assert.equal(rep.body.packageAuthority, manifest.authorities.memory);
  assert.ok(validator("core.rep__any")(rep));
  const validate = validator(`model.${rep.type}`);
  assert.ok(validate(rep.body), JSON.stringify(validate.errors));
  if (rep === pkg) continue;
  const name = rep.body.memberName;
  assert.deepEqual(rep.id, pkg.body.members[name]);
  if (rep.type !== "Operation") continue;
  const op = operations[`memory/${name}`];
  assert.equal(op.installedId, rep.id.id);
  assert.equal(op.transport, "Call");
  assert.equal(op.memberName, name);
  for (const key of ["arguments", "success", "failure"]) {
    if (key === "failure" && !rep.body.signature.failure) continue;
    assert.ok(validator(op[key].split("/").pop()));
  }
}
const byName = (name) => members.find((r) => r.body.memberName === name);
const supersede = byName("supersedeMemory");
assert.equal(supersede.id.id, "sys/packages/memory/supersede");
assert.equal(supersede.metadata["extern.cli"].name, "supersede");
assert.deepEqual(
  supersede.body.signature.parameters.map((p) => [
    p.name,
    p.type.kind,
    p.required,
    p.metadata["extern.cli"].positional,
  ]),
  [
    ["old", "ref", true, 0],
    ["new", "ref", true, 1],
  ],
);
assert.equal(byName("Constraint").body.abstract, true);
assert.deepEqual(byName("Requirement").body.supertypes[1], {
  authority: manifest.authorities.memory,
  [graphTypes ? "memberName" : "type"]: "Memory",
});
assert.equal(byName("Memory").body.bodySchema.title, "title");
assert.equal(byName("Memory").body.bodySchema.body, "body");
const memory = validator("memory.Memory");
const a = { id: "a" };
const b = { id: "b" };
assert.ok(memory({ body: "", supersededBy: b, references: [a, { ...a, rev: "1" }] }));
assert.ok(validator("memory.Requirement")({ body: "a", requirements: [b] }));
for (const bad of [
  {},
  { body: "", title: "" },
  { body: "", current: a },
  { body: "", supersededBy: "b" },
  { body: "", references: [a, a] },
])
  assert.ok(!memory(bad), JSON.stringify(bad));
// An inherited computation must stay forbidden at every storage boundary.
for (const type of ["Memory", "Constraint", "Policy", "Requirement", "Scenario", "Specification"]) {
  const validate = validator(`memory.${type}`);
  assert.ok(validate({ body: "" }), type);
  for (const computed of [
    { current: a },
    { isSuperseded: false },
    { supersedes: [] },
    { requiredBy: [] },
    { subrequirements: [] },
  ]) {
    assert.ok(!validate({ body: "", ...computed }), JSON.stringify({ type, computed }));
  }
}
const args = validator("memory.supersedeMemory.arguments");
assert.ok(args({ old: a, new: b }));
assert.ok(!args({ old: a }));
const success = validator("memory.supersedeMemory.success");
const result = { id: a, type: "Memory", body: { body: "ok", current: b } };
assert.ok(success(result));
assert.ok(!success({ ...result, body: { body: "ok", current: "b" } }));
assert.ok(validator("memory.SupersedeError")("would-cycle"));
assert.ok(!validator("memory.SupersedeError")("unknown"));
console.log(
  Object.keys(schema.$defs).length,
  "definitions,",
  rows.length + 1,
  "representations, Memory checks passed",
);
