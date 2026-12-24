// Offline consumer of Lumen's combined fixture. Supply the manifest digest
// independently. These checks exercise descriptors, not provider transactions.
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const Ajv = require("ajv/dist/2020.js");
const addFormats = require("ajv-formats");

const [, , dir, pin] = process.argv;
assert.equal(
  process.argv.length,
  4,
  "usage: node scripts/set1/check-issue.cjs DIRECTORY MANIFEST_SHA256",
);
const digest = (data) => createHash("sha256").update(data).digest("hex");
const raw = readFileSync(join(dir, "manifest.json"));
assert.equal(digest(raw), pin, "wrong combined manifest");
const manifest = JSON.parse(raw);
assert.equal(manifest.profile, "rc7-model-experiment");

// Check the exact normative inputs in producer order. Memory and Annotation
// are independent. Issue imports Annotation and must include its source.
const inputs = (names) =>
  Object.fromEntries(
    names.map((name) => {
      const path = `specs/src/${name}.lumen.md`;
      return [path, digest(readFileSync(join(__dirname, "../..", path)))];
    }),
  );
const base = inputs([
  "protocol",
  "packages/model/model",
  "packages/model/values",
  "packages/model/expressions",
  "packages/model/distribution",
  "packages/core/core",
  "packages/core/wire",
  "packages/stdlib/stdlib",
]);
const memory = inputs(["packages/memory/rc7/memory", "packages/memory/rc7/operations"]);
const annotation = inputs(["packages/annotation/rc7/annotation"]);
const tracking = inputs(["packages/issue/rc7/issue", "packages/issue/rc7/operations"]);
assert.deepEqual(manifest.sources, {
  ...base,
  ...memory,
  ...annotation,
  ...tracking,
});
const closure = {
  model: base,
  core: base,
  stdlib: base,
  memory: { ...base, ...memory },
  annotation: { ...base, ...annotation },
  issue: { ...base, ...annotation, ...tracking },
};
for (const [pkg, sources] of Object.entries(closure)) {
  const sha = digest(`${JSON.stringify(sources, null, 2)}\n`);
  assert.equal(manifest.authorities[pkg], `urn:bdp:rc7:${sha}:${pkg}`, pkg);
}
const payloads = new Map();
for (const name of [
  ...Object.keys(closure).map((pkg) => `${pkg}.yaml`),
  "issue.members.json",
  "memory.members.json",
  "annotation.members.json",
  "relationships.json",
  "closure.json",
  "schema-refs.json",
  "set1.schema.json",
  "operations.json",
]) {
  const data = readFileSync(join(dir, name));
  assert.equal(digest(data), manifest.sha256[name], name);
  payloads.set(name, data);
}
assert.equal(Object.keys(manifest.sha256).length, payloads.size);
const read = (name) => JSON.parse(payloads.get(name));
const ops = read("operations.json");
const schema = read("set1.schema.json");
const ajv = new Ajv({ strict: false, logger: false });
addFormats(ajv, { mode: "full", formats: ["uri"] });
ajv.addSchema(schema, "urn:bdp:issue");
const validator = (name) => ajv.getSchema(`urn:bdp:issue#/$defs/${name}`);
const issue = read("issue.members.json");
const annotations = read("annotation.members.json");

const ids = new Set();
const graphTypes = Object.hasOwn(schema.$defs, "model.GraphType");
const families = read("relationships.json");
const index = graphTypes
  ? require("../../conformance/v3/combined-identities.json")
  : require("../../conformance/v3/qualification/identities.json");
assert.equal(index.manifest, pin);
assert.deepEqual(index.sources, manifest.sources);
assert.deepEqual(index.authorities, manifest.authorities);
for (const [pkg, rows, count, calls] of graphTypes
  ? [
      ["issue", issue, 57, 21],
      ["annotation", annotations, 12, 7],
      ["memory", read("memory.members.json"), 30, 19],
    ]
  : [
      ["issue", issue, 40, 25],
      ["annotation", annotations, 10, 6],
      ["memory", read("memory.members.json"), 26, 19],
    ]) {
  const entries = graphTypes ? rows.filter((r) => r.type !== "PackageDefinition") : rows;
  if (graphTypes) {
    const definitions = rows.filter((r) => r.type === "PackageDefinition");
    assert.equal(definitions.length, 1);
    for (const row of entries) assert.deepEqual(row.body.definition, definitions[0].id);
    const names = entries
      .filter((r) => r.type === "RelationshipType")
      .map((r) => r.body.memberName)
      .sort();
    assert.deepEqual(names, Object.keys(families[pkg]).sort());
    assert.deepEqual(names, index.members[pkg].RelationshipType);
  }
  assert.equal(entries.length, count);
  for (const kind of ["BeadType", "Operation"]) {
    const names = entries.filter((r) => r.type === kind).map((r) => r.body.memberName);
    assert.deepEqual(index.members[pkg][kind], names.sort());
  }
  assert.equal(entries[0].type, "Package");
  assert.equal(entries[0].body.name, pkg);
  assert.equal(entries.filter((r) => r.type === "Operation").length, calls);
  const bindings = entries[0].body.members;
  assert.equal(Object.keys(bindings).length, count - 1);

  for (const rep of entries) {
    assert.ok(!ids.has(rep.id.id), rep.id.id);
    ids.add(rep.id.id);
    assert.equal(rep.authority, manifest.authorities.model);
    assert.equal(rep.body.packageAuthority, manifest.authorities[pkg]);
    const validate = validator(`model.${rep.type}`);
    assert.ok(validate(rep.body), JSON.stringify(validate.errors));
    if (rep === entries[0]) continue;
    assert.ok(
      ["Operation", "BeadType"].includes(rep.type) ||
        (graphTypes && rep.type === "RelationshipType"),
    );
    if (graphTypes && rep.type !== "Operation") {
      assert.deepEqual(rep.body.refines, {
        kind: "type-ref",
        id: rep.body.supertypes[0],
      });
      assert.deepEqual(rep.body.supertypes.at(-1), {
        authority: manifest.authorities.model,
        memberName: rep.type === "BeadType" ? "Bead" : "Relationship",
      });
    }
    const name = rep.body.memberName;
    assert.deepEqual(rep.id, bindings[name]);
    if (rep.type !== "Operation") continue;
    const op = ops[`${pkg}/${name}`];
    assert.equal(op.installedId, rep.id.id);
    assert.equal(op.packageAuthority, rep.body.packageAuthority);
    assert.equal(op.memberName, name);
    assert.equal(op.transport, "Call");
    for (const role of ["arguments", "success"]) {
      assert.equal(op[role], `#/$defs/${pkg}.${name}.${role}`);
    }
    const args = schema.$defs[`${pkg}.${name}.arguments`];
    assert.deepEqual(
      rep.body.signature.parameters.map(({ name, required }) => [name, required]),
      Object.keys(args.properties).map((key) => [key, (args.required ?? []).includes(key)]),
    );
    for (const role of ["arguments", "success", "failure"]) {
      if (role === "failure" && !rep.body.signature.failure) continue;
      assert.ok(validator(op[role].split("/").pop()));
    }
  }
}
assert.deepEqual(
  annotations
    .slice(1)
    .filter((r) => r.type === "Operation")
    .map((r) => r.body.memberName)
    .sort(),
  [
    ...(graphTypes ? ["addComment"] : []),
    "addLabels",
    "listComments",
    "propagateLabel",
    "removeLabels",
    "removeLabelsByPrefix",
    "renameLabel",
  ],
);
for (const [name, path] of Object.entries({
  addDependency: "add",
  removeDependency: "remove",
  listDependencies: "edges",
  countDependencyEdges: "count",
  listRelatedIssues: "list",
  getDependencyTree: "tree",
  listDependencyCycles: "cycles",
}))
  assert.equal(ops[`issue/${name}`].installedId, `sys/packages/issue/dep/${path}`);
const member = (name) => issue.find((r) => r.body.memberName === name).body;
const property = (record, name) => record.properties.find((p) => p.name === name);
const deps = property(member("Issue").bodySchema, "dependencies");
assert.equal(deps.access, "readonly");
assert.equal(deps.type.kind, "set");
assert.deepEqual(deps.type.on, ["target"]);
assert.deepEqual(deps.type.element, {
  kind: "link",
  compact: false,
  relationship: {
    [graphTypes ? "memberName" : "type"]: "Dependency",
    authority: manifest.authorities.issue,
  },
});
const typeRef = (pkg, type) => ({
  authority: manifest.authorities[pkg],
  [graphTypes ? "memberName" : "type"]: type,
});
const compact = (pkg, type) => ({
  kind: "link",
  compact: true,
  relationship: typeRef(pkg, type),
});
assert.deepEqual(
  property(member("Issue").bodySchema, "parent").type,
  compact("issue", "ParentChild"),
);
const ann = annotations.find((r) => r.body.memberName === "Annotation");
assert.deepEqual(
  property(ann.body.bodySchema, "target").type,
  compact("annotation", "AnnotationTarget"),
);
for (const [link, owner, endpoint] of [
  [families.issue.Dependency, typeRef("issue", "Issue"), typeRef("issue", "Issue")],
  [
    families.annotation.AnnotationTarget,
    typeRef("annotation", "Annotation"),
    typeRef("model", "Bead"),
  ],
  [families.memory.Supersession, typeRef("memory", "Memory"), typeRef("memory", "Memory")],
]) {
  assert.deepEqual(link.refines, typeRef("model", "Relationship"));
  assert.equal(property(link, "source").access, "computed");
  assert.deepEqual(property(link, "source").type, { kind: "ref", to: owner });
  assert.deepEqual(property(link, "target").type, {
    kind: "ref",
    to: endpoint,
  });
}
assert.equal(families.issue.Dependency.metadata["extern.bdp.unique"], true);
assert.equal(families.issue.SchedulingDependency.metadata["extern.bdp.acyclic"], true);
assert.deepEqual(families.issue.ParentChild.refines, typeRef("issue", "SchedulingDependency"));
const success = member("addDependency").signature.success;
if (graphTypes) {
  assert.deepEqual(success, {
    kind: "rep",
    body: { kind: "type-ref", id: typeRef("issue", "Issue") },
  });
  assert.deepEqual(member("Bug").refines, success.body);
  assert.deepEqual(member("Blocks").refines, {
    kind: "type-ref",
    id: typeRef("issue", "SchedulingDependency"),
  });
  assert.equal(member("SchedulingDependency").abstract, true);
  assert.deepEqual(
    member("Blocks").bodySchema.properties,
    member("Dependency").bodySchema.properties,
  );
} else
  for (const record of property(success, "body").type.options) {
    assert.deepEqual(property(record, "dependencies").type.on, ["target"]);
  }
const target = { id: "b" };
const source = { id: "a" };
const edge = { kind: "blocks", target };
const body = {
  title: "work",
  status: "open",
  priority: 2,
  dependencies: [edge],
};
const structural = validator("issue.Issue");
assert.ok(structural(body));
for (const change of [
  { title: "" },
  { title: "x".repeat(256) },
  { priority: 5 },
  { priority: -1 },
  { ready: true },
  { dependencies: [edge, edge] },
  { dependencies: [{ kind: "bad", target }] },
])
  assert.ok(!structural({ ...body, ...change }));
const sameTarget = {
  ...body,
  dependencies: [edge, { kind: "related", target }],
};
// Control: standard uniqueItems cannot identify unequal records with a shared key.
assert.ok(structural(sameTarget));
function validIssue(owner, value) {
  if (!owner || typeof owner.id !== "string" || !owner.id || !structural(value)) return false;
  const seen = new Set();
  // This package accepts only current local targets. Omitted and null scope
  // denote the same identity. Parent consumes the same target slot.
  for (const row of [...value.dependencies, ...(value.parent ? [{ target: value.parent }] : [])]) {
    const ref = row[deps.type.on[0]];
    if (!ref.id || ref.scope != null || ref.rev != null || ref.id === owner.id || seen.has(ref.id))
      return false;
    seen.add(ref.id);
  }
  return true;
}
assert.ok(validIssue(source, body));
assert.ok(
  validIssue(source, {
    ...body,
    dependencies: [edge, { kind: "related", target: { id: "c" } }],
  }),
);
for (const invalid of [
  sameTarget,
  { ...body, parent: target },
  { ...body, parent: source },
  { ...body, dependencies: [edge, { ...edge, metadata: { note: "other" } }] },
  {
    ...body,
    dependencies: [edge, { kind: "related", target: { scope: null, id: "b" } }],
  },
  ...[source, { id: "b", rev: "v" }, { scope: "https://other.example", id: "b" }].map((ref) => ({
    ...body,
    dependencies: [{ ...edge, target: ref }],
  })),
])
  assert.ok(!validIssue(source, invalid));
const args = validator("issue.addDependency.arguments");
assert.ok(args({ source, target, type: "blocks", metadata: {} }));
assert.ok(!args({ source }));
assert.ok(!args({ source, target, type: "fake" }));
assert.ok(validator("issue.addDependency.success")({ id: source, type: "Issue", body }));
assert.ok(!validator("issue.addDependency.success")(edge));
assert.ok(validator("issue.DepAddError")({ kind: "self-link" }));
assert.ok(!validator("issue.DepAddError")({ kind: "would-cycle" }));
assert.ok(validator("issue.listDependencies.success")([{ source, dependency: edge }]));
assert.ok(!validator("issue.listDependencies.success")([edge]));
assert.ok(validator("annotation.Comment")({ target, body: "hi", author: "assigned" }));
assert.ok(!validator("annotation.Comment")({ body: "hi", author: "assigned" }));
assert.ok(!validator("annotation.Label")({ name: "orphan" }));
const tags = new Set();
for (const [type, family] of Object.entries(families.issue)) {
  if (family.abstract) continue;
  const kind = family.wireTag;
  assert.ok(kind && !tags.has(kind));
  tags.add(kind);
  assert.equal(
    kind
      .split("-")
      .map((word) => word[0].toUpperCase() + word.slice(1))
      .join(""),
    type,
  );
  const concrete = validator(`issue.${type}`);
  assert.ok(concrete({ kind, target }), type);
  assert.ok(!concrete({ kind: kind === "blocks" ? "related" : "blocks", target }), type);
  assert.ok(!concrete({ kind, target, source }), type);
}
assert.equal(tags.size, 19);
console.log(
  graphTypes ? 96 : 73,
  "domain descriptors, 3 bindings, 19 dependency tags and target-key controls passed",
);
