// Successor contract examples. Local addresses are deliberately unrelated.
const assert = require("node:assert/strict");

module.exports = (schema) => {
  const packageAuthority = "urn:example:tools:1";
  const definition = { id: "docs/7", rev: "r2" };
  const memberName = "tools/rename";
  const operation = {
    definition,
    packageAuthority,
    memberName,
    signature: { success: { kind: "scalar", of: "string" } },
  };
  const binding = {
    definition,
    packageAuthority,
    name: "tools",
    version: "1.0.0",
    imports: {},
    members: { [memberName]: { id: "actions/42" } },
  };
  const header = {
    package: binding.name,
    version: binding.version,
    authority: packageAuthority,
    beadSchemas: { Title: { type: "string" } },
    modules: { tools: { operations: { rename: { success: { type: "Title" } } } } },
  };
  const document = ["---", JSON.stringify(header), "---", "# Tools", "Keep this prose."].join("\n");
  const body = { packageAuthority, document };
  assert.ok(schema("PackageDefinition")(body));
  assert.ok(!schema("PackageDefinition")({ packageAuthority }));
  assert.ok(!schema("PackageDefinition")({ ...body, members: binding.members }));
  assert.ok(schema("Operation")(operation));
  assert.ok(schema("Package")(binding));
  const { definition: _, ...missing } = binding;
  assert.ok(!schema("Package")(missing));

  const envelope = (id) => ({
    id,
    type: "PackageDefinition",
    authority: "urn:example:model",
    body,
  });
  // A member-only reader needs no binding map to recover the declaration.
  function resolve(member, read) {
    const ref = member.definition;
    assert.ok(ref && !Object.hasOwn(ref, "scope"));
    const copy = read(ref);
    assert.deepEqual(copy.id, ref);
    assert.equal(copy.type, "PackageDefinition");
    assert.equal(copy.authority, "urn:example:model");
    assert.equal(copy.body.document, document);
    assert.equal(copy.body.packageAuthority, member.packageAuthority);
    const doc = JSON.parse(copy.body.document.split("\n")[1]);
    assert.equal(doc.authority, member.packageAuthority);
    const parts = member.memberName.split("/");
    const name = parts.pop();
    const ns = parts.reduce((parent, key) => parent.modules[key], doc);
    const declaration = ns.operations[name];
    assert.ok(declaration);
    return doc.beadSchemas[declaration.success.type];
  }
  const read = (ref) => {
    assert.deepEqual(ref, definition);
    return envelope(definition);
  };
  for (const swap of [
    { authority: "urn:other" },
    { type: "Package" },
    { id: { id: definition.id } },
    { body: { ...body, document: document + "!" } },
  ])
    assert.throws(() => resolve(operation, () => ({ ...read(definition), ...swap })));
  for (const scope of [null, "https://example.org/"]) {
    let followed = false;
    assert.throws(() =>
      resolve({ ...operation, definition: { ...definition, scope } }, () => {
        followed = true;
        return envelope(definition);
      }),
    );
    assert.equal(followed, false);
  }
  assert.deepEqual(resolve(operation, read), { type: "string" });
  assert.throws(() => resolve({ ...operation, definition: undefined }, read));
  assert.throws(() => resolve({ ...operation, memberName: "tools/other" }, read));
  assert.throws(() => resolve({ ...operation, packageAuthority: "urn:other" }, read));
  assert.throws(() => resolve({ ...operation, definition: { ...definition, rev: "r3" } }, read));
  assert.throws(
    () =>
      resolve(operation, () => {
        throw new Error("hidden");
      }),
    /hidden/,
  );
  const local = { id: "other-copy" };
  assert.deepEqual(
    resolve({ ...operation, definition: local }, () => envelope(local)),
    { type: "string" },
  );

  const principal = (id, basis = "channel-authenticated") => ({ id: `urn:test:${id}`, basis });
  const installed = (installer) => ({
    inception: "create",
    committedAt: "2026-12-23T12:00:00Z",
    principals: [principal("editor")],
    creation: { principals: [principal(installer), principal("publisher", "writer-supplied")] },
  });
  const evidence = (p) =>
    p?.creation?.principals?.filter((v) => v.basis === "channel-authenticated");
  for (const who of ["B", "C"]) {
    const p = installed(who);
    assert.ok(schema("Provenance")(p));
    assert.deepEqual(evidence(p), [principal(who)]);
    assert.equal(evidence({ ...p, creation: undefined }), undefined);
    assert.deepEqual(evidence({ ...p, creation: { principals: [] } }), []);
  }
  assert.equal(evidence(undefined), undefined);
};
