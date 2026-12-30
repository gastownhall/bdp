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

function installation(schema, installedId) {
  const source = {
    name: "work",
    version: "1.0.0",
    packageAuthority: "urn:example:work:source-7",
  };
  const binding = "team";
  const memberName = "archive";
  const id = { id: installedId };
  const definition = { id: "docs/work", rev: "p7" };
  const pkg = { ...source, definition, imports: {}, members: { archive: id } };
  assert.ok(schema("Package")(pkg));
  const get = {
    id: { ...id, rev: "local-12" },
    type: "package/Operation",
    authority: "urn:example:package:v3",
    body: {
      packageAuthority: source.packageAuthority,
      definition,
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
      rep.body.definition?.id === definition.id &&
      rep.body.definition.rev === definition.rev &&
      rep.id.id === pkg.members[memberName].id &&
      rep.id.rev === "local-12" &&
      rep.body.packageAuthority === source.packageAuthority
    );
  }
  const discovery = [structuredClone(get)];
  assert.ok(matches(get));
  assert.deepEqual(discovery, [get]);
  const reject = {
    bare: get.body,
    staleDefinition: { ...get, body: { ...get.body, definition: { ...definition, rev: "p6" } } },
    implementedFalse: { ...get, implemented: false },
    legacyNo: { ...get, body: { ...get.body, signature: { ...get.body.signature, async: "no" } } },
    implemented: { ...get, implemented: true },
    legacyAsync: {
      ...get,
      body: { ...get.body, signature: { ...get.body.signature, async: false } },
    },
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
  const limits = {
    conditions: ["compare", "is-type"],
    sort: false,
    selector: false,
    maxResultSize: 50,
  };
  for (const value of [limits, {}, { conditions: [], maxResultSize: 1 }]) assert.ok(valid(value));
  for (const value of [
    { conditions: ["isType"] },
    { conditions: ["has", "has"] },
    { sort: null },
    { selector: 0 },
    { maxLimit: 1 },
    { maxResultSize: 0 },
    { maxResultSize: -1 },
    { maxResultSize: 1.5 },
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
    installation: installation(schema, "team/archive"),
    unrelated: installation(schema, "actions/42"),
    dispatch: dispatch(schema, operations),
  },
  frozen334454a4: { "issue/update": frozenReceipts() },
});

// Reference selection over a synthetic installed package. Signature pointers
// refer to operations.json, not a second hand-written Core vocabulary.
function dispatch(schema, operations) {
  const authority = "urn:example:work:source-7";
  const descriptorAuthority = "urn:example:package:v3";
  const members = { task: { id: "types/5" }, bug: { id: "types/9" } };
  const registry = {};
  const declared = {
    task: { create: "new", update: "edit", delete: "remove" },
    bug: { update: "fix" },
  };
  for (const [index, [name, verb]] of [
    ["new", "create"],
    ["edit", "update"],
    ["remove", "delete"],
    ["fix", "update"],
  ].entries()) {
    const id = { id: `handlers/${index + 1}` };
    members[name] = id;
    registry[id.id] = {
      memberName: name,
      packageAuthority: authority,
      revision: "install-1",
      atomic: true,
      signature: operations[`core/${verb}`],
    };
  }
  const pkg = {
    definition: { id: "docs/work" },
    name: "work",
    version: "1.0.0",
    packageAuthority: authority,
    imports: {},
    members,
  };
  assert.ok(schema("Package")(pkg));
  const types = {};
  for (const name of ["task", "bug"]) {
    const body = {
      definition: pkg.definition,
      packageAuthority: authority,
      memberName: name,
      bodySchema: { kind: "record", properties: [], additionalProperties: { kind: "any" } },
      supertypes: [{ authority: descriptorAuthority, memberName: "Bead" }],
    };
    if (name === "bug") {
      body.supertypes.unshift({ authority, memberName: "task" });
      assert.equal(schema("BeadType")({ ...body, refines: { type: "task", authority } }), false);
    }
    body.refines = { kind: "type-ref", id: body.supertypes[0] };
    types[name] = {
      id: { ...members[name], rev: "type-1" },
      type: "package/BeadType",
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
      assert.deepEqual(current.body.packageAuthority, pkg.packageAuthority);
      const name = declared[memberName][verb];
      if (name) {
        const ref = pkg.members[name];
        const handler = installed[ref.id];
        assert.ok(handler, "missing handler");
        assert.equal(handler.memberName, name);
        assert.deepEqual(handler.packageAuthority, pkg.packageAuthority);
        assert.deepEqual(handler.signature, operations[`core/${verb}`]);
        assert.deepEqual(handler.signature.responseFormat, ["json", "markdown"]);
        assert.equal(handler.atomic, true);
        return ref;
      }
      assert.equal(refines.kind, "type-ref");
      assert.deepEqual(refines.id, current.body.supertypes[0]);
      if (refines.id.authority === descriptorAuthority && refines.id.memberName === "Bead")
        return null;
      assert.equal(refines.id.authority, pkg.packageAuthority);
      current = types[refines.id.memberName];
    }
    throw Error("missing parent");
  }
  for (const [name, rep] of Object.entries(types)) {
    for (const verb of ["create", "update", "delete"])
      rep.metadata[`bdp.${verb}`] = resolve(name, verb);
    assert.ok(schema("rep")(rep));
  }
  const expected = { create: "handlers/1", update: "handlers/4", delete: "handlers/3" };
  for (const [verb, id] of Object.entries(expected)) assert.deepEqual(resolve("bug", verb), { id });
  const target = { id: "work/42" };
  const update = { target, ifRevision: "7", body: { kind: "merge", value: { done: true } } };
  assert.ok(schema("Args_update")(update));
  const direct = [
    ["handlers/4", "selected"],
    ["handlers/2", "reject"],
  ].map(([id, expect]) => {
    assert.equal(id === resolve("bug", "update").id, expect === "selected");
    return { id, arguments: update, expect };
  });
  const replacement = structuredClone(registry["handlers/4"]);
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
    const proposed = { ...registry, "handlers/4": handler };
    const check = () => resolve("bug", "update", proposed);
    if (name === "compatible") assert.deepEqual(check(), members.fix);
    else assert.throws(check, assert.AssertionError);
    replacements.push({
      name,
      handler,
      expect: name === "compatible" ? "accept" : "reject and retain install-1",
    });
  }
  return {
    binding: "team",
    package: pkg,
    types,
    declared,
    registry,
    expected,
    live: { id: { ...target, rev: "7" }, type: "bug", authority, body: { done: false } },
    direct,
    replacements,
    unavailable: { id: "handlers/4", expect: "refuse without parent or generic fallback" },
  };
}
