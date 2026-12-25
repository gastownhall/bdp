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
  // Compare both links against a separately observed versioned resource.
  // Agreement between two equally stale links is insufficient.
  const image = JSON.stringify({
    binding,
    members: { "actions/42": operation },
    head: envelope(definition),
  });
  function verifyLinks({ binding: pkg, members, head }) {
    // This exact-import fixture retains the publication authority locally.
    assert.deepEqual(pkg.members, { "tools/rename": { id: "actions/42" } });
    assert.ok(head.id.rev);
    assert.equal(pkg.packageAuthority, head.body.packageAuthority);
    assert.deepEqual(pkg.definition, head.id);
    for (const [key, address] of Object.entries(pkg.members)) {
      const member = members[address.id];
      assert.equal(member.memberName, key);
      assert.deepEqual(
        resolve(member, () => head),
        { type: "string" },
      );
    }
  }
  verifyLinks(JSON.parse(image));
  const incomplete = JSON.parse(image);
  incomplete.binding.members = {};
  assert.throws(() => verifyLinks(incomplete), assert.AssertionError);
  const unpinned = JSON.parse(image);
  for (const ref of [
    unpinned.head.id,
    unpinned.binding.definition,
    unpinned.members["actions/42"].definition,
  ])
    delete ref.rev;
  assert.throws(() => verifyLinks(unpinned), assert.AssertionError);
  for (const link of [{ id: "docs/7" }, { id: "docs/7", rev: "r1" }, { id: "docs/8", rev: "r2" }]) {
    for (const changed of ["package", "member", "both"]) {
      const copy = JSON.parse(image);
      if (changed !== "member") copy.binding.definition = link;
      if (changed !== "package") copy.members["actions/42"].definition = link;
      assert.throws(() => verifyLinks(copy), assert.AssertionError);
    }
  }
  const local = { id: "other-copy" };
  assert.deepEqual(
    resolve({ ...operation, definition: local }, () => envelope(local)),
    { type: "string" },
  );

  const principal = (id, basis = "channel-authenticated") => ({ id: `urn:test:${id}`, basis });
  const evidence = (p) =>
    p?.creation?.principals?.filter((v) => v.basis === "channel-authenticated");
  const authored = { ...envelope(definition), metadata: { author: "A" } };
  const scopes = new Map();
  function install(scope, installer, candidate) {
    if (!schema("Package")(candidate)) throw new Error("invalid binding");
    assert.deepEqual(candidate.definition, authored.id);
    const principals = [principal(installer), principal("A", "writer-supplied")];
    const provenance = {
      inception: "create",
      committedAt: "2026-12-23T12:00:00Z",
      principals,
      creation: { principals },
    };
    assert.ok(schema("Provenance")(provenance));
    scopes.set(scope, { body: candidate, provenance });
  }
  const expected = new Map();
  for (const [scope, who] of [
    ["east", "B"],
    ["west", "C"],
  ]) {
    assert.throws(() => install(scope, "failed", missing), /invalid binding/);
    assert.ok(!scopes.has(scope));
    assert.deepEqual(scopes, expected);
    const candidate = structuredClone(binding);
    candidate.members[memberName].id = `actions/${scope}/42`;
    const principals = [
      { id: `urn:test:${who}`, basis: "channel-authenticated" },
      { id: "urn:test:A", basis: "writer-supplied" },
    ];
    const initial = {
      body: structuredClone(candidate),
      provenance: {
        inception: "create",
        committedAt: "2026-12-23T12:00:00Z",
        principals,
        creation: { principals },
      },
    };
    expected.set(scope, initial);
    install(scope, who, candidate);
    assert.deepEqual(scopes, expected);
    const record = scopes.get(scope);
    assert.deepEqual(evidence(record.provenance), [principal(who)]);
    const before = structuredClone(record);
    assert.throws(() => install(scope, "replacement", missing), /invalid binding/);
    assert.deepEqual(scopes.get(scope), before);
    assert.deepEqual(scopes, expected);
    record.metadata = { label: "edited" };
    record.provenance = {
      ...record.provenance,
      committedAt: "2026-12-23T13:00:00Z",
      principals: [principal("editor")],
    };
    expected.set(scope, {
      body: initial.body,
      metadata: { label: "edited" },
      provenance: {
        ...initial.provenance,
        committedAt: "2026-12-23T13:00:00Z",
        principals: [{ id: "urn:test:editor", basis: "channel-authenticated" }],
      },
    });
    assert.deepEqual(scopes, expected);
    const p = scopes.get(scope).provenance;
    assert.ok(schema("Provenance")(p));
    assert.deepEqual(p.creation, before.provenance.creation);
    assert.deepEqual(evidence(p), [principal(who)]);
    assert.equal(evidence({ ...p, creation: undefined }), undefined);
    assert.deepEqual(evidence({ ...p, creation: { principals: [] } }), []);
  }
  assert.deepEqual(scopes.get("east").body.definition, scopes.get("west").body.definition);
  assert.deepEqual(evidence(scopes.get("east").provenance), [principal("B")]);
  assert.equal(evidence(undefined), undefined);
};
