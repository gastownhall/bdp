// Deterministic adapter fixtures. No network or provider state.
const assert = require("node:assert/strict");
const Ajv = require("ajv/dist/2020.js");

const localBase = "https://local.example/";
function scopeCases(schema) {
  const target = { id: "work/42" };
  const scope = "https://other.example/";
  const foreign = { ...target, scope };
  assert.ok(schema("ResourceRef")(foreign));
  const samples = {
    show: { target },
    list: { limit: 1 },
    create: { type: "task", body: { related: foreign } },
    update: { target, body: { kind: "merge", value: { related: foreign } } },
    delete: { target, dryRun: false, cascade: false },
  };
  const cases = [];
  function add(verb, args, validShape, localTarget = true) {
    assert.equal(schema(`Args_${verb}`)(args), validShape);
    const path = `core/${verb}`;
    if (verb === "show") {
      const { target, select } = args;
      const query = new URLSearchParams();
      if (target.rev !== undefined) query.set("revision", target.rev);
      if (select !== undefined) query.set("select", JSON.stringify(select));
      const base = target.scope ?? localBase;
      const url = base + target.id + (query.size ? `?${query}` : "");
      cases.push({
        path,
        arguments: args,
        validShape,
        binding: validShape ? "accept" : "reject locally",
        ...(validShape ? { method: "GET", url } : {}),
      });
      return;
    }
    const request = { arguments: args, idempotencyKey: `scope-${cases.length}` };
    assert.ok(schema("Request")(request));
    assert.equal((args.target?.scope ?? localBase) === localBase, localTarget);
    cases.push({
      path,
      request,
      validShape,
      binding: validShape && localTarget ? "accept" : "400 invalid-parameter",
    });
  }
  for (const [verb, args] of Object.entries(samples)) {
    add(verb, args, true);
    add(verb, { ...args, scope: null }, false);
    add(verb, { ...args, scope }, false);
  }
  // Locality requires comparing against the request URL after structural binding.
  add("show", { target: foreign }, true);
  for (const verb of ["update", "delete"])
    add(verb, { ...samples[verb], target: foreign }, true, false);
  for (const scope of [localBase, null]) {
    const local = { ...target, scope };
    add("show", { target: local }, true);
    for (const verb of ["update", "delete"]) add(verb, { ...samples[verb], target: local }, true);
  }
  const pinned = { target: { ...target, rev: "r7" }, select: { include: ["/body/title"] } };
  add("show", pinned, true);
  assert.equal(
    cases.at(-1).url,
    "https://local.example/work/42?revision=r7&select=%7B%22include%22%3A%5B%22%2Fbody%2Ftitle%22%5D%7D",
  );
  return cases;
}

function installation(schema, binding) {
  const source = {
    packageName: "work",
    version: "1.0.0",
    packageAuthority: "urn:example:work:source-7",
  };
  const memberName = "archive";
  const id = { id: `sys/packages/${binding}/${memberName}` };
  const definition = {
    package: source.packageName,
    version: source.version,
    authority: source.packageAuthority,
    operations: { archive: { parameters: { dryRun: { type: "bool", optional: true } } } },
  };
  const pkg = {
    ...source,
    imports: {},
    state: "active",
    bindingName: binding,
    definition: `---\n${JSON.stringify(definition)}\n---\n# Work\n`,
  };
  const valid = schema("PackageBinding");
  assert.ok(valid(pkg));
  assert.ok(valid({ ...pkg, state: "inactive" }));
  assert.ok(!valid({ ...pkg, state: "retired" }));
  assert.ok(!valid({ ...pkg, definition: undefined }));
  assert.ok(!valid({ ...pkg, members: { archive: id } }));
  const resolved = {
    packageAuthority: source.packageAuthority,
    version: source.version,
    binding: { id: "sys/packageBindings/pb-23", rev: "r7" },
  };
  assert.ok(valid({ ...pkg, imports: { work: resolved } }));
  assert.ok(!valid({ ...pkg, imports: { work: resolved.binding } }));
  assert.ok(schema("ResolvedImport")(resolved));
  for (const key of Object.keys(resolved))
    assert.ok(!schema("ResolvedImport")({ ...resolved, [key]: undefined }));
  const get = {
    id: { ...id, rev: "local-12" },
    type: "Operation",
    authority: "urn:example:package:v3",
    body: {
      packageAuthority: source.packageAuthority,
      memberName,
      safe: false,
      signature: {
        parameters: [{ name: "dryRun", type: { kind: "scalar", of: "bool" }, required: false }],
      },
    },
    metadata: { extern: { cli: { name: "archive", aliases: ["/shelve"] } } },
  };
  function matches(rep) {
    return (
      schema("rep")(rep) &&
      schema("Operation")(rep.body) &&
      rep.type === get.type &&
      rep.body.memberName === memberName &&
      rep.id.id === id.id &&
      rep.id.rev === "local-12" &&
      rep.body.packageAuthority === source.packageAuthority
    );
  }
  const discovery = [structuredClone(get)];
  assert.ok(matches(get));
  assert.deepEqual(discovery, [get]);
  const reject = {
    bare: get.body,
    implementedFalse: { ...get, implemented: false },
    legacyNo: { ...get, body: { ...get.body, signature: { ...get.body.signature, async: "no" } } },
    implemented: { ...get, implemented: true },
    legacyAsync: {
      ...get,
      body: { ...get.body, signature: { ...get.body.signature, async: false } },
    },
    unrelated: { ...get, id: { ...get.id, id: "actions/42" } },
    doubled: { ...get, id: { ...get.id, id: "team/team/archive" } },
    qualified: { ...get, body: { ...get.body, memberName: "team/archive" } },
  };
  for (const [name, value] of Object.entries(reject)) assert.ok(!matches(value), name);
  return {
    binding,
    package: pkg,
    callTarget: id,
    discovery,
    get,
    reject,
    requests: [{}, { dryRun: false }].map((args, i) => ({
      arguments: args,
      idempotencyKey: `archive-${i}`,
    })),
  };
}

function frozenReceipts() {
  const ajv = new Ajv({ strict: false, validateFormats: false });
  for (const name of ["core", "stdlib", "issue", "memory", "ops", "proposed"])
    ajv.addSchema(require(`../../specs/generated/schema/${name}.schema.json`));
  const doc = require("../../specs/generated/schema/proposed.schema.json");
  const validate = ajv.getSchema(`${doc.$id}#/$defs/UpdateOutcome`);
  const ref = { id: "work/42" };
  const blocked = [{ ref, status: "blocked", reason: "precondition-failed" }];
  const failed = [
    {
      ref,
      status: "failed",
      problem: {
        type: "tag:bdp.dev,2026:problem/temporarily-unavailable",
        title: "Service unavailable",
        status: 503,
        code: "temporarily-unavailable",
        retry: "after-delay",
      },
    },
  ];
  for (const [item] of [blocked, failed])
    assert.ok(validate(item), JSON.stringify(validate.errors));
  const problem = failed[0].problem;
  assert.equal(problem.type, `tag:bdp.dev,2026:problem/${problem.code}`);
  return { blocked, failed };
}

function listExample(schema, operations, packageAuthority) {
  assert.equal(operations["core/show"].transport, "GET");
  const list = operations["core/list"];
  assert.equal(list.transport, "Call");
  assert.equal(list.limits, "#/$defs/ListLimits");
  assert.ok(schema("Authority")(packageAuthority));
  const valid = schema("ListLimits");
  const computed = ["body", "ready"];
  assert.ok(valid({ filterFields: [], sortFields: [computed] }));
  assert.ok(valid({ filterFields: [computed], sortFields: [computed] }));
  assert.ok(!valid({ filterFields: [computed, computed] }));
  assert.ok(!valid({ sortFields: ["body.ready"] }));
  assert.ok(!valid({ filterFields: [["body", 1]] }));
  const limits = { conditions: ["compare", "is-type"], sort: false, selector: false, maxLimit: 50 };
  for (const value of [limits, {}, { conditions: [], maxLimit: 0 }]) assert.ok(valid(value));
  for (const value of [
    { conditions: ["isType"] },
    { conditions: ["has", "has"] },
    { sort: null },
    { selector: 0 },
    { maxLimit: -1 },
    { maxLimit: 1.5 },
    { unknown: true },
  ])
    assert.equal(valid(value), false);
  return {
    packageAuthority,
    memberName: "list",
    limitsFor: "0.2.3",
    limits,
  };
}

module.exports = (schema, operations, packageAuthority) => ({
  candidate: {
    localBase,
    installedListBodyFragment: listExample(schema, operations, packageAuthority),
    scope: scopeCases(schema),
    installation: installation(schema, "team"),
    renamed: installation(schema, "team-old"),
    dispatch: dispatch(schema, operations),
  },
  frozen334454a4: { "issue/update": frozenReceipts() },
});

// Reference selection over a synthetic installed package. Signature pointers
// refer to operations.json, not a second hand-written Core vocabulary.
function dispatch(schema, operations) {
  const authority = "urn:example:work:source-7";
  const descriptorAuthority = "urn:example:package:v3";
  const address = (name) => ({ id: `sys/packages/team/${name}` });
  const registry = {};
  const declared = {
    task: { create: "new", update: "edit", delete: "remove" },
    bug: { update: "fix" },
  };
  for (const [name, verb] of [
    ["new", "create"],
    ["edit", "update"],
    ["remove", "delete"],
    ["fix", "update"],
  ]) {
    const id = address(name);
    registry[id.id] = {
      memberName: name,
      packageAuthority: authority,
      revision: "install-1",
      atomic: true,
      signature: operations[`core/${verb}`],
    };
  }
  const types = {};
  for (const name of ["task", "bug"]) {
    const body = { packageAuthority: authority, memberName: name, bodySchema: { kind: "any" } };
    if (name === "bug") body.refines = { type: "task", authority };
    types[name] = {
      id: { ...address(name), rev: "type-1" },
      type: "BeadType",
      authority: descriptorAuthority,
      body,
      metadata: {},
    };
    assert.ok(schema("BeadType")(body));
  }
  function resolve(type, verb, installed = registry) {
    let current = types[type];
    while (current) {
      const { memberName, refines } = current.body;
      assert.deepEqual(current.body.packageAuthority, authority);
      const name = declared[memberName][verb];
      if (name) {
        const ref = address(name);
        const handler = installed[ref.id];
        assert.ok(handler, "missing handler");
        assert.equal(handler.memberName, name);
        assert.deepEqual(handler.packageAuthority, authority);
        assert.deepEqual(handler.signature, operations[`core/${verb}`]);
        assert.deepEqual(handler.signature.responseFormat, ["json", "markdown"]);
        assert.equal(handler.atomic, true);
        return ref;
      }
      if (!refines) return null;
      assert.deepEqual(refines.authority, authority);
      current = types[refines.type];
    }
    throw Error("missing parent");
  }
  for (const [name, rep] of Object.entries(types)) {
    for (const verb of ["create", "update", "delete"])
      rep.metadata[`bdp.${verb}`] = resolve(name, verb);
    assert.ok(schema("rep")(rep));
  }
  const expected = {
    create: "sys/packages/team/new",
    update: "sys/packages/team/fix",
    delete: "sys/packages/team/remove",
  };
  for (const [verb, id] of Object.entries(expected)) assert.deepEqual(resolve("bug", verb), { id });
  const target = { id: "work/42" };
  const update = { target, ifRevision: "7", body: { kind: "merge", value: { done: true } } };
  assert.ok(schema("Args_update")(update));
  const direct = [
    ["sys/packages/team/fix", "selected"],
    ["sys/packages/team/edit", "reject"],
  ].map(([id, expect]) => {
    assert.equal(id === resolve("bug", "update").id, expect === "selected");
    return { id, arguments: update, expect };
  });
  const replacement = structuredClone(registry["sys/packages/team/fix"]);
  replacement.revision = "install-2";
  const incompatible = structuredClone(replacement);
  incompatible.signature.parameters.push({ name: "claim", type: "bool", required: false });
  const candidates = {
    compatible: replacement,
    extraParameter: incompatible,
    missing: null,
    wrongAuthority: { ...replacement, packageAuthority: "urn:example:work:source-8" },
  };
  const replacements = [];
  for (const [name, handler] of Object.entries(candidates)) {
    const proposed = { ...registry, "sys/packages/team/fix": handler };
    const check = () => resolve("bug", "update", proposed);
    if (name === "compatible") assert.deepEqual(check(), address("fix"));
    else assert.throws(check, assert.AssertionError);
    replacements.push({
      name,
      handler,
      expect: name === "compatible" ? "accept" : "reject and retain install-1",
    });
  }
  return {
    binding: "team",
    packageAuthority: authority,
    types,
    declared,
    registry,
    expected,
    live: { id: { ...target, rev: "7" }, type: "bug", authority, body: { done: false } },
    direct,
    replacements,
    unavailable: {
      id: "sys/packages/team/fix",
      expect: "refuse without parent or generic fallback",
    },
  };
}
