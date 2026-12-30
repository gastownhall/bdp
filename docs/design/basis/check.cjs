// Run from the repository root. No writes to the publication tree.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const { readFileSync, mkdtempSync, writeFileSync, rmSync } = require("node:fs");
const { tmpdir } = require("node:os");
const { join } = require("node:path");
const { isDeepStrictEqual } = require("node:util");
const Ajv = require("ajv/dist/2020.js");
const read = (file) => readFileSync(file, "utf8");
const local = (file) => read(join(__dirname, file));
const dir = mkdtempSync(join(tmpdir(), "basis-review-"));

function lower(sources) {
  const py = (script, ...args) => execFileSync("python3", ["-B", `scripts/${script}`, ...args]);
  const parts = sources.map((source, i) => {
    const out = join(dir, `${i}.lumen`);
    py("lumen-md-extract.py", "--attrs", "--markers", source, out);
    return read(out).replace(/^using \w+$/gm, "");
  });
  const input = join(dir, "combined.lumen");
  const output = join(dir, "combined.json");
  writeFileSync(input, parts.join("\n"));
  py("lumen-to-jsonschema.py", input, output);
  return JSON.parse(read(output)).$defs;
}

function checkWrites(validator) {
  const source = "specs/src/packages/core/core.lumen.md";
  const input = join(dir, "core.lumen");
  const output = join(dir, "catalog.json");
  execFileSync("python3", [
    "-B",
    "scripts/lumen-md-extract.py",
    "--attrs",
    "--markers",
    source,
    input,
  ]);
  writeFileSync(input, require("../../../scripts/set1/finite-core.cjs")(read(input)));
  execFileSync("python3", ["-B", "scripts/lumen-to-callables.py", input, output], {
    stdio: "pipe",
  });
  const { callables } = JSON.parse(read(output));
  for (const verb of ["show", "list", "create", "update", "delete"]) {
    const op = callables.find((entry) => entry.path === `core/${verb}`);
    assert.ok(op, verb);
    assert.ok(!op.parameters.some(({ name }) => name === "scope"), verb);
  }
  const expected = {
    export: ["history?:bool", "dataOnly?:bool"],
    import: ["records:[ExportRecord]", "dryRun?:bool", "conflict?:ImportPolicy"],
    show: ["target:ref<any>", "select?:selector"],
    list: [
      "where?:Filter",
      "sort?:[SortKey]",
      "limit?:integer",
      "select?:selector",
      "includeSystem?:bool",
    ],
    create: [
      "type:PathString",
      "authority?:Authority | null",
      "body?:any",
      "metadata?:Metadata",
      "requestedId?:RequestedId",
    ],
    update: [
      "target:unpinned<any>",
      "type?:PathString | null",
      "authority?:Authority | null",
      "body?:Edit<any>",
      "metadata?:Edit<Metadata>",
      "ifRevision?:Rev",
      "precondition?:Filter",
      "upsert?:bool",
      "ifAbsent?:bool",
    ],
    delete: [
      "target:unpinned<any>",
      "ifRevision?:Rev",
      "precondition?:Filter",
      "cascade?:bool",
      "ifAffected?:string",
      "dryRun?:bool",
    ],
  };
  for (const [verb, parameters] of Object.entries(expected)) {
    const op = callables.find((entry) => entry.path === `core/${verb}`);
    assert.ok(op, verb);
    const results = {
      export: "[ExportRecord]",
      import: "ImportReport",
      show: "ProjectedResource",
      list: "[ProjectedResource]",
      delete: "DeleteResult",
    };
    if (verb === "show" || verb === "list") {
      const selector = op.parameters.find((p) => p.name === "select");
      assert.equal(selector.metadata?.extern?.cli?.flag, undefined, "retired --select hint");
    }
    assert.equal(op.returns, results[verb] ?? "rep<any>");
    assert.deepEqual(
      op.parameters
        .map(({ name, required, type }) => `${name}${required ? "" : "?"}:${type}`)
        .sort(),
      parameters.sort(),
      verb,
    );
  }

  const schema = (name) => validator.getSchema(`urn:bdp:split#/$defs/${name}`);
  require("./write-transitions.cjs")(schema, callables);
  const limits = schema("ListLimits");
  assert.ok(limits({}));
  assert.ok(limits({ conditions: [], sort: false, selector: false, maxResultSize: 1 }));
  assert.ok(limits({ conditions: ["is-type", "contains-any"] }));
  assert.ok(!limits({ conditions: ["isType"] }));
  assert.ok(!limits({ conditions: ["has", "has"] }));
  assert.ok(!limits({ maxResultSize: -1 }));
  const intrinsic = schema("IntrinsicListLimits");
  for (const accepts of [limits, intrinsic]) {
    assert.ok(accepts({}));
    assert.ok(accepts({ maxResultSize: 1 }));
    assert.ok(!accepts({ maxLimit: 1 }));
    for (const maxResultSize of [0, -1, 1.5, "1", null]) assert.ok(!accepts({ maxResultSize }));
  }
  assert.ok(schema("ReadLimits")({ maxLimit: 1 }));
  assert.ok(!schema("ReadLimits")({ maxResultSize: 1 }));
  assert.ok(!limits({ select: true }));
  const edit = schema("Edit");
  const example = JSON.parse(
    read(source).split("## update\n")[1].split("```json\n")[1].split("```")[0],
  );
  assert.ok(edit(example.body));
  assert.ok(edit(example.metadata));
  assert.ok(edit({ kind: "replace", value: null }));
  assert.ok(edit({ kind: "merge", value: { property: null } }));
  assert.ok(!edit({ kind: "merge", value: [] }));
  assert.ok(!edit({ kind: "jsonpatch", value: [] }));
  // Open for decoding. Unsupported edits still fail at execution.
  assert.ok(edit({ kind: "future" }));
  const result = schema("DeleteResult");
  const preview = { affected: [{ id: "work/42" }], cascadeRequired: false, dryRun: true };
  assert.ok(result(preview));
  assert.ok(!result({ ...preview, dryRun: undefined }));
}

const frozen = (name) =>
  execFileSync("python3", ["scripts/rc6-source.py", name], { encoding: "utf8" });
let defs;
try {
  const basis = join(dir, "basis.lumen.md");
  const draft = join(dir, "core-package.lumen.md");
  writeFileSync(basis, frozen("basis"));
  writeFileSync(draft, frozen("sketch"));
  defs = lower([basis, draft]);
  const protocol = read("specs/src/protocol.lumen.md");
  require("./discovery.cjs")(protocol);
  require("./owner.cjs")(read("specs/src/packages/model/model.lumen.md"));
  const files = ["model", "core"].flatMap((name) => {
    const root = `specs/src/packages/${name}`;
    const manifest = join(root, `${name}.lumen.md`);
    const header = read(manifest).split("---")[1];
    const sources = header.match(/^files:\n((?: {2}- .+\n)+)/m);
    assert.ok(sources, manifest);
    const parts = sources[1]
      .trimEnd()
      .split("\n")
      .map((line) => {
        assert.match(line, /^ {2}- [\w-]+\.lumen\.md$/);
        return join(root, line.slice(4));
      });
    return [...parts, manifest];
  });
  const ids = (s) => [...s.matchAll(/^#{4,6} \[([\w-]+)\]/gm)].map((m) => m[1]).sort();
  const requirements = ids([protocol, ...files.map(read)].join("\n"));
  const retained = new Set(requirements);
  assert.equal(retained.size, requirements.length, "duplicate requirement");
  const retired = new Set([
    "relationship-identity",
    "relationship-lifetime",
    "capabilities-served-as-rep",
    "relationship-constraints",
  ]);
  for (const id of ids(read(basis))) assert.equal(retained.has(id), !retired.has(id), id);
  for (const id of [
    "type-lookup",
    "markdown-projection",
    "show-media",
    "login-discovery",
    "discovery-version",
    "capabilities-document",
    "login-client-methods",
    "login-device-binding",
  ])
    assert.ok(retained.has(id), id);
  assert.doesNotMatch(protocol.replace(/\]\([^)]+\)/g, "]"), /```lumen!|\bbeads?\b|\bpackages?\b/i);
  const anchors = new Set([
    "contents",
    ...Array.from(protocol.matchAll(/<a id="([^"]+)">/g), (m) => m[1]),
  ]);
  for (const [, anchor] of protocol.matchAll(/\]\(#([^)]+)\)/g))
    assert.ok(anchors.has(anchor), anchor);
  const split = lower(files);
  const original = lower([basis]);
  original.Principal.required = ["basis"];
  delete original.CallerPrincipal.required;
  // Compare against the frozen vocabulary after the two exact spelling changes.
  assert.ok(!Object.hasOwn(split, "OutputFormat"));
  assert.ok(!Object.hasOwn(split.Operation.properties, "produces"));
  original.TransferFormat = { enum: [...original.OutputFormat.enum, "markdown", "page"] };
  original.ParameterDeclaration.properties.default = {};
  original.ScopeCapabilities.properties.adHoc = { type: "boolean" };
  original.ScopeCapabilities.properties.provenance = { type: "boolean" };
  original.ScopeCapabilities.required.push("provenance");
  original.Provenance.properties.creation = { $ref: "#/$defs/CreationEvidence" };
  original.Request.properties.metadata = { $ref: "#/$defs/RequestMetadata" };
  for (const name of ["requestMetadata", "replyMetadata"]) {
    original.Capabilities.properties[name] = {
      type: "array",
      items: { $ref: "#/$defs/ParameterDeclaration" },
    };
  }
  original.ServiceDescriptor.properties.authentication = { $ref: "#/$defs/Authentication" };
  delete original.ServiceDescriptor.properties.base;
  delete original.ServiceDescriptor.properties.links;
  original.ServiceDescriptor.required = ["version"];
  delete original.ServiceLinks;
  assert.ok(!Object.hasOwn(split, "ServiceLinks"));
  original.ServiceDescriptor.properties.metadata = { $ref: "#/$defs/Metadata" };
  original.BasisCapabilities.required.push("types", "operations");
  assert.ok(original.ProblemCode.enum.includes("resource-erased"));
  original.ProblemCode.enum = original.ProblemCode.enum.map((code) =>
    code === "resource-erased" ? "resource-retired" : code,
  );
  original.ProblemCode.enum.push(
    "committed-result-unavailable",
    "upstream-failure",
    "outcome-unknown",
    "method-not-allowed",
  );
  original.ProblemCode.enum.splice(
    original.ProblemCode.enum.indexOf("not-acceptable") + 1,
    0,
    "unsupported-version",
  );
  delete original.OutputFormat;
  const fields = original.Operation.properties;
  delete fields.produces;
  assert.deepEqual(fields.pure, { type: "boolean" });
  delete fields.pure;
  // Pin the generic carrier exactly. A package-specific restriction schema
  // is checked at installation and must not leak into the portable Signature.
  // Keyed retry support and intrinsically idempotent behavior are independent.
  fields.idempotency = { type: "boolean" };
  assert.deepEqual(original.Request.required, ["arguments", "idempotencyKey"]);
  original.Request.required = ["arguments"];
  fields.limitsFor = { $ref: "#/$defs/SemVer" };
  fields.limits = {
    oneOf: [{ type: "object", properties: {}, additionalProperties: true }, { type: "null" }],
  };
  // RC7 moves references to stored fields and uses immutable URI authorities.
  assert.ok(!Object.hasOwn(split, "rel"));
  delete original.rel;
  // The new descriptor represents a declaration, never a standalone edge.
  delete original.RelationshipType;
  assert.deepEqual(original.TypeRef.required, ["type"]);
  original.MemberId = {
    ...original.TypeRef,
    properties: {
      authority: original.TypeRef.properties.authority,
      memberName: original.TypeRef.properties.type,
    },
    required: ["authority", "memberName"],
  };
  delete original.TypeRef;
  assert.deepEqual(split.Type.properties.refines, { $ref: "#/$defs/BeadSchema" });
  assert.deepEqual(split.GraphType.properties.supertypes.items, { $ref: "#/$defs/MemberId" });
  assert.deepEqual(split.BeadType, split.GraphType);
  assert.deepEqual(split.RelationshipType, split.GraphType);
  original.Authority = { $ref: "#/$defs/AbsoluteUri" };
  original.rep.properties.current = { type: "boolean" };
  original.rep.properties.transaction = { $ref: "#/$defs/Transaction" };
  for (const name of ["ChangeEnvelope", "CallEnter", "CallLeave"]) {
    const shape = original[name];
    delete shape.properties.transaction;
    shape.required = shape.required.filter((key) => key !== "transaction");
  }
  for (const name of ["ResourceChange", "Created", "Updated", "Deleted"]) {
    const shape = original[name];
    shape.properties.lastInTransaction = { type: "boolean" };
    shape.required.splice(shape.required.indexOf("subject"), 0, "lastInTransaction");
  }
  // RC8 binds every position to one continuous source log.
  for (const name of [
    "ChangeEnvelope",
    "CallEnter",
    "CallLeave",
    "ResourceChange",
    "Created",
    "Updated",
    "Deleted",
  ]) {
    const shape = original[name];
    shape.properties.epoch = { $ref: "#/$defs/Epoch" };
    shape.required.splice(shape.required.indexOf("ordinal"), 0, "epoch");
  }
  const delta = original.ChangeContent.oneOf.find((arm) => arm.properties.kind.const === "patch");
  delta.properties.base = { $ref: "#/$defs/Rev" };
  delta.required.splice(delta.required.indexOf("patch"), 0, "base");
  original.ExportBegin.properties.changeEpoch = { $ref: "#/$defs/Epoch" };
  // RC8 separates optional preference from resolved and actual formats.
  original.Request.properties.outputFormat = { $ref: "#/$defs/TransferFormat" };
  for (const [name, next] of [
    ["CallEnter", "operation"],
    ["CallLeave", "outcome"],
  ]) {
    const shape = original[name];
    shape.properties.outputFormat = { $ref: "#/$defs/TransferFormat" };
    assert.ok(shape.required.includes(next));
    shape.required.splice(shape.required.indexOf(next), 0, "outputFormat");
  }
  original.CallLeave.properties.streamed = { type: "boolean" };
  for (const name of ["ExportBegin", "ExportEnd"])
    original[name].properties.metadata = { $ref: "#/$defs/Metadata" };
  original.ExportRecord.oneOf.splice(1, 0, { $ref: "#/$defs/DataExportBegin" });
  for (const route of ["export", "import"]) {
    const fields = original.BasisCapabilities.properties[route].properties;
    fields.dataOnly = { type: "boolean" };
    fields.dataOnlyLimits = { $ref: "#/$defs/DataOnlyLimits" };
  }
  original.ExportBegin.properties.history = { type: "boolean" };
  for (const name of ["created", "updated", "unchanged", "identities", "revisions"])
    original.ImportReport.properties[name] = { type: "integer", minimum: 0 };
  original.ImportReport.properties.acceptedThrough = { $ref: "#/$defs/Ordinal", minimum: 0 };
  for (const [route, field] of [
    ["changes", "tracing"],
    ["export", "continuation"],
    ["import", "atomic"],
  ]) {
    original.BasisCapabilities.properties[route].properties[field] = { type: "boolean" };
  }
  original.Problem.properties.partialReport = { $ref: "#/$defs/ImportReport" };
  original.Problem.properties.offendingRecord = { type: "integer", minimum: 1 };
  original.BasisCapabilities.properties.show.properties.expand = { type: "boolean" };
  original.IntrinsicCapabilities = original.BasisCapabilities;
  delete original.BasisCapabilities;
  const positive = { type: "integer", minimum: 1 };
  assert.deepEqual(original.IntrinsicCapabilities.properties.list, { $ref: "#/$defs/ReadLimits" });
  original.IntrinsicCapabilities.properties.list = { $ref: "#/$defs/IntrinsicListLimits" };
  assert.deepEqual(split.IntrinsicListLimits, {
    type: "object",
    properties: { maxResultSize: positive },
    additionalProperties: false,
  });
  Object.assign(original.IntrinsicCapabilities.properties.import.properties, {
    maxRecords: positive,
    maxBytes: positive,
    segmented: {
      type: "object",
      properties: { minLifetimeSeconds: positive },
      required: ["minLifetimeSeconds"],
      additionalProperties: false,
    },
  });
  assert.deepEqual(split.ImportProgress, {
    type: "object",
    properties: {
      receivedThrough: positive,
      acceptedThrough: { type: "integer", minimum: 0 },
      next: { $ref: "#/$defs/AbsoluteUri" },
    },
    required: ["receivedThrough", "next"],
    additionalProperties: false,
  });
  const caps = original.Capabilities;
  delete caps.properties.basis;
  caps.properties.intrinsics = { $ref: "#/$defs/IntrinsicCapabilities" };
  caps.required = caps.required.map((key) => (key === "basis" ? "intrinsics" : key));
  caps.properties.pages = { $ref: "#/$defs/PageCapabilities" };
  for (const name of ["PackageMember", "BeadType", "Operation"]) {
    original[name].properties.definition = { $ref: "#/$defs/ResourceRef" };
  }
  // The original contract retains the escape hatch for historical replay.
  assert.ok(Object.hasOwn(original, "JsonSchemaSource"));
  assert.ok(!Object.hasOwn(split, "JsonSchemaSource"));
  delete original.JsonSchemaSource;
  const descriptors = new Set(["BeadType", "BeadSchema"]);
  const changed = [];
  for (const [name, type] of Object.entries(original)) {
    assert.ok(Object.hasOwn(split, name), name);
    if (isDeepStrictEqual(split[name], type)) continue;
    assert.ok(descriptors.has(name), name);
    changed.push(name);
  }
  if (changed.length) console.log("Changed descriptors:", changed.join(", "));
  const validator = new Ajv({ strict: false, validateFormats: false });
  validator.addSchema({ $defs: split }, "urn:bdp:split");
  const validate = (name) => validator.getSchema(`urn:bdp:split#/$defs/${name}`);
  const member = { authority: "urn:example:tasks", memberName: "tree/Node" };
  const named = { kind: "type-ref", id: member };
  const scalar = { kind: "scalar", of: "number" };
  assert.ok(validate("Type")({ memberName: "Inches", refines: scalar, bodySchema: scalar }));
  for (const type of ["GraphType", "BeadType", "RelationshipType"]) {
    const accepts = (bodySchema) => validate(type)({ memberName: "Node", bodySchema });
    assert.ok(accepts({ kind: "record", properties: [] }), type);
    for (const invalid of [
      scalar,
      { kind: "any" },
      named,
      { kind: "record" },
      { kind: "record", properties: [], surprise: true },
    ]) {
      assert.ok(!accepts(invalid), type);
    }
  }
  const schema = validate("BeadSchema");
  const pair = { kind: "tuple", elements: [scalar, named] };
  assert.ok(schema(pair));
  assert.ok(schema({ kind: "tuple", elements: [pair, pair] }));
  for (const elements of [[], [scalar], [scalar, member]]) {
    assert.ok(!schema({ kind: "tuple", elements }));
  }
  assert.ok(
    schema({
      kind: "rep",
      body: { kind: "type-ref", id: { ...member, memberName: "Page" }, arguments: [named] },
    }),
  );
  assert.ok(!schema({ kind: "type-ref", id: { memberName: "Node" } }));
  assert.ok(!schema({ kind: "type-ref", id: { ...member, authority: null } }));
  assert.ok(!schema({ kind: "rep", body: member }));
  require("./representation.cjs")(validate, named);
  const relationship = { ...member, memberName: "Arc" };
  assert.ok(schema({ kind: "link", relationship, compact: false }));
  const graphChild = (refines) =>
    validate("BeadType")({
      memberName: "Leaf",
      bodySchema: { kind: "record", properties: [] },
      refines,
    }) && refines.kind === "type-ref";
  assert.ok(graphChild(named));
  assert.ok(!graphChild(member));
  assert.ok(!graphChild(scalar));
  assert.ok(!schema({ kind: "link", relationship, compact: false, source: { id: "owner" } }));
  // Discovery follows descriptor kind, independently of optional projection.
  const model = read("specs/src/packages/model/model.lumen.md");
  const descendants = [...model.matchAll(/^type (\w+) is GraphType\b/gm)].map((m) => m[1]);
  assert.deepEqual(descendants.sort(), ["BeadType", "RelationshipType"]);
  assert.match(model, /^abstract type GraphType is Type/m);
  assert.match(model, /^type Type is PackageMember/m);
  assert.match(
    read("specs/src/protocol.lumen.md"),
    /Include BeadType and RelationshipType descriptors,\s+even for abstract declarations. Exclude ordinary Type projections/,
  );
  // Lower the illustrative descendants separately from the installed Model.
  const sample = model.split("#### [type-refinement]")[1].split("```lumen\n")[1].split("```")[0];
  const fixture = join(dir, "refinement.lumen.md");
  writeFileSync(fixture, `\`\`\`lumen!\ntype Bead {}\n${sample}\`\`\`\n`);
  const example = lower([fixture]);
  assert.deepEqual(example.Bead, split.Bead);
  assert.ok(validate("Bead")({}));
  assert.ok(!validate("Bead")({ label: "A" }));
  const station = validator.compile(example.Station);
  const depot = validator.compile(example.Depot);
  const body = { label: "A", aisle: "B", extra: 1 };
  assert.ok(station({ label: "A" }));
  assert.ok(!station({ label: "A", aisle: "B" }));
  assert.ok(depot(body));
  assert.ok(!depot({ aisle: "B" }));
  assert.ok(!depot({ label: "A" }));
  assert.ok(!depot({ ...body, label: 3 }));
  const inventory = { show: {}, list: {}, types: {}, operations: {} };
  require("./query-references.cjs")(protocol, validate);
  require("./rc8.cjs")(validate);
  require("./bootstrap.cjs")(validate, require("./discovery.cjs").choose);
  require("./terminal.cjs")(validate);
  require("./root-reads.cjs")();
  require("./reads.cjs")(validate, require("./discovery.cjs").choose);
  require("./conditional-call.cjs")(validate);
  require("./interoperability.cjs")(validate, protocol);
  execFileSync("python3", ["-B", "docs/design/basis/intrinsic_queries.py"]);
  require("./problems.cjs")(protocol, split.ProblemCode.enum, validate);
  assert.ok(validate("IntrinsicCapabilities")(inventory));
  for (const expand of [true, false, null, "true", 1])
    assert.equal(
      validate("IntrinsicCapabilities")({ ...inventory, show: { expand } }),
      typeof expand === "boolean",
    );
  for (const key of Object.keys(inventory)) {
    const partial = { ...inventory };
    delete partial[key];
    assert.ok(!validate("IntrinsicCapabilities")(partial));
  }
  const root = {
    version: "0.2.3-rc.8.1.3",
  };
  assert.ok(
    validate("ServiceDescriptor")({ ...root, metadata: { "example.org": { region: "west" } } }),
  );
  assert.ok(!validate("ServiceDescriptor")({ ...root, base: "https://example.org/" }));
  const login = (methods) =>
    validate("ServiceDescriptor")({ ...root, authentication: { methods } });
  require("./filter-values.cjs")(validate);
  require("./stored-defaults.cjs")(
    validate("BeadSchema"),
    read("specs/src/packages/model/distribution.lumen.md"),
  );
  // Exercise the published login examples with the same schema as the reader.
  const examples = [
    ...read("specs/guidance/authentication.md").matchAll(/^```json\n([\s\S]*?)\n```$/gm),
  ].map((match) => JSON.parse(match[1]));
  assert.equal(examples.length, 3);
  const [publicRoot, challenge, denied] = examples;
  require("./access.cjs")(validate, challenge, denied);
  require("./login.cjs")(validate, publicRoot);
  assert.equal(publicRoot.version, root.version);
  assert.ok(validate("ServiceDescriptor")(root));
  assert.ok(
    validate("ServiceDescriptor")({
      ...root,
      about: "",
      revision: "r8",
      scope: "urn:example:scope",
    }),
  );
  for (const invalid of [{ about: null }, { scope: null }, { revision: 3 }, { links: {} }])
    assert.ok(!validate("ServiceDescriptor")({ ...root, ...invalid }));
  assert.ok(validate("ServiceDescriptor")(publicRoot));
  assert.ok(
    validate("ServiceDescriptor")({ ...publicRoot, metadata: { "vendor.example/new": 0 } }),
  );
  assert.ok(!validate("ServiceDescriptor")({ ...publicRoot, unknown: true }));
  for (const [body, status, code] of [
    [challenge, 401, "unauthenticated"],
    [denied, 403, "forbidden"],
  ]) {
    assert.ok(validate("Problem")(body));
    assert.equal(body.status, status);
    assert.equal(body.code, code);
    assert.equal(body.type, `tag:bdp.dev,2026:problem/${code}`);
  }
  const manual = { scheme: "Bearer", flow: "manual" };
  const device = {
    scheme: "Bearer",
    flow: "oauth-device",
    issuer: "https://id.example.org/tenant",
    clientId: "bdp-public",
  };
  // The schema cannot tell whether the service authenticates callers.
  const qualifies = (descriptor, authenticates) =>
    validate("ServiceDescriptor")(descriptor) && (!authenticates || !!descriptor.authentication);
  assert.ok(qualifies(root, false));
  assert.ok(!qualifies(root, true));
  for (const methods of [[manual], [device], [manual, device]]) {
    assert.ok(qualifies({ ...root, authentication: { methods } }, true));
  }
  assert.ok(!qualifies({ ...root, authentication: { methods: [] } }, true));
  assert.ok(login([manual]));
  assert.ok(login([device]));

  // [login-device-binding] The advertisement cannot supply the trusted registration.
  const mount = "https://example.org/stores/a/";
  const registered = { issuer: device.issuer, clientId: device.clientId, service: mount };
  const usable = (trusted, service) =>
    trusted?.issuer === device.issuer &&
    trusted.clientId === device.clientId &&
    trusted.service === service;
  assert.ok(usable(registered, mount));
  assert.ok(!usable(undefined, mount));
  assert.ok(!usable({ ...registered, clientId: "another" }, mount));
  assert.ok(!usable({ ...registered, issuer: "https://other.example.org" }, mount));
  assert.ok(!usable({ ...registered, service: new URL(mount).origin }, mount));
  assert.ok(!usable(registered, "https://example.org/stores/b/"));
  assert.ok(!usable(registered, mount + "nested/"));
  assert.ok(
    login([
      { ...manual, instructions: "https://docs.example.org/start" },
      { ...device, scope: "issues.read issues.write" },
    ]),
  );
  for (const methods of [
    null,
    [],
    [manual, manual],
    [{ scheme: "Bearer", flow: "password" }],
    [{ ...manual, instructions: null }],
    [{ ...manual, instructions: "https://user@docs.example.org" }],
    [{ ...manual, instructions: "https://docs.example.org/help?token=redacted" }],
    [{ ...manual, token: "redacted" }],
    [{ ...device, clientId: "" }],
    [{ ...device, clientSecret: "redacted" }],
    [{ ...device, issuer: "http://id.example.org" }],
    [{ ...device, issuer: "https://id.example.org/#other" }],
    [{ ...device, scope: "issues.read  issues.write" }],
    [{ ...device, flow: "manual" }],
  ])
    assert.ok(!login(methods), JSON.stringify(methods));
  for (const code of [
    "temporarily-unavailable",
    "outcome-unknown",
    "committed-result-unavailable",
  ]) {
    assert.ok(validate("ProblemCode")(code));
    assert.ok(protocol.split("###### [call-create-retry]")[1].includes(`\`${code}\``));
  }
  assert.ok(validate("UpdateLimits")({ ifAbsent: false }));
  assert.ok(!validate("DeleteLimits")({ ifAbsent: true }));
  require("./package-definition.cjs")(validate);
  require("./alias.cjs")(validate);
  const operation = validator.getSchema("urn:bdp:split#/$defs/Operation");
  const base = { memberName: "search", signature: {} };
  assert.ok(!operation({ ...base, pure: true }));
  const aware = { ...base, limitsFor: "1.2.0" };
  for (const sample of [
    base,
    { ...base, idempotent: false, idempotency: true },
    { ...base, idempotent: true, idempotency: false },
    aware,
    { ...aware, limits: null },
    { ...aware, limits: {} },
    { ...aware, limits: { enabled: false, count: 0, choices: [] } },
    {
      ...base,
      signature: {
        parameters: [
          { name: "rows", required: true, type: { kind: "sequence", element: { kind: "any" } } },
        ],
      },
    },
  ])
    assert.ok(operation(sample), JSON.stringify(operation.errors));
  for (const sample of [
    { ...base, idempotency: "true" },
    { ...base, limitsFor: 1 },
    { ...aware, limits: false },
    { ...aware, limits: [] },
    { ...base, signature: { limits: {} } },
    { ...base, produces: ["json"] },
    { ...base, requestFormat: ["jsonl"] },
    { ...base, responseFormat: ["json"] },
    { ...base, requestFormat: [] },
    { ...base, requestFormat: ["json", "json"] },
    { ...base, responseFormat: [] },
    { ...base, responseFormat: ["json", "json"] },
  ])
    assert.ok(!operation(sample), JSON.stringify(sample));
  const request = validator.getSchema("urn:bdp:split#/$defs/Request");
  assert.ok(request({ arguments: {} }));
  assert.ok(request({ arguments: {}, idempotencyKey: "legacy-opaque" }));
  assert.ok(!request({ arguments: {}, idempotencyKey: null }));
  assert.ok(!request({ idempotencyKey: "missing-args" }));
  // [call-input] Use the lowered envelope and a single required text parameter.
  const input = protocol.split("###### [call-input]")[1].split("###### ")[0].replace(/\s+/g, " ");
  assert.ok(
    input.includes("Each supplied `calledBy`, `causedBy` or `idempotencyKey` MUST be a string"),
  );
  assert.ok(input.includes("a bare `400 malformed-request` before dispatch"));
  assert.ok(input.includes("a bare `400 invalid-parameter`"));
  const effects = [];
  const submit = (envelope) => {
    if (!request(envelope)) return "malformed-request";
    if (typeof envelope.arguments.title !== "string") return "invalid-parameter";
    effects.push(envelope.arguments.title);
    return "success";
  };
  const validInput = { arguments: { title: "example" } };
  for (const field of ["calledBy", "causedBy", "idempotencyKey"]) {
    for (const value of [42, {}, [], false, null]) {
      const before = effects.length;
      assert.equal(submit({ ...validInput, [field]: value }), "malformed-request");
      assert.equal(effects.length, before);
    }
    assert.equal(submit({ ...validInput, [field]: "parent" }), "success");
  }
  assert.equal(submit(validInput), "success");
  for (const invalid of [{}, { arguments: null }, { arguments: [] }])
    assert.equal(submit(invalid), "malformed-request");
  for (const args of [{}, { title: 42 }])
    assert.equal(submit({ arguments: args }), "invalid-parameter");
  assert.deepEqual(effects, Array(4).fill("example"));
  for (const name of ["UpdateLimits", "DeleteLimits"]) {
    const guard = validator.getSchema(`urn:bdp:split#/$defs/${name}`);
    assert.ok(guard({}));
    assert.ok(guard({ ifRevision: false, precondition: true }));
    assert.ok(guard({ ifRevision: true, precondition: false }));
    assert.ok(!guard({ ifRevision: 0 }));
    assert.ok(!guard({ precondition: null }));
    assert.ok(!guard({ unknown: true }));
  }
  require("./metadata.cjs")(read("specs/src/packages/core/wire.lumen.md"), (name) =>
    validator.getSchema(`urn:bdp:split#/$defs/${name}`),
  );
  require("./provenance.cjs")(validate);
  require("./admission.cjs")(validate);
  require("./sequences.cjs")(protocol, (name) =>
    validator.getSchema(`urn:bdp:split#/$defs/${name}`),
  );
  // Every documented Stdlib refusal must fit the same portable Problem.
  const stdlib = read("specs/src/packages/stdlib/stdlib.lumen.md");
  const table = stdlib.split("| stdlibReason | When |")[1].split("\n\n")[0];
  const reasons = [...table.matchAll(/^\| `([a-z-]+)` \|/gm)].map((m) => m[1]);
  assert.equal(new Set(reasons).size, 5);
  const problem = validator.getSchema("urn:bdp:split#/$defs/Problem");
  for (const stdlibReason of reasons) {
    const refusal = {
      type: "tag:bdp.dev,2026:problem/invalid-parameter",
      title: "Invalid parameter",
      status: 400,
      code: "invalid-parameter",
      retry: "never",
      stdlibReason,
    };
    assert.ok(problem(refusal));
    assert.ok(!problem({ ...refusal, code: stdlibReason }));
  }
  // [upstream-outcome] Check the actual examples against the split wire schemas.
  const mapping = protocol.split("###### [upstream-outcome]")[1].split("###### ")[0];
  const [held, unmapped, refused] = [...mapping.matchAll(/^```json\n([\s\S]*?)\n```/gm)].map(
    ([, body]) => JSON.parse(body),
  );
  assert.ok(validate("Reply")(held));
  assert.ok(validate("Reply")(unmapped));
  assert.ok(validate("Problem")(refused));
  assert.ok(!validate("Reply")(refused));
  assert.ok(!validate("Problem")(unmapped));
  assert.equal(refused.code, "invalid-parameter");
  assert.equal(refused.status, 400);
  // The example operation declares only the claim conflict.
  const claim = (upstream, declared) => {
    if (declared && upstream.meaning === "claim held")
      return { kind: "failure", error: { code: "already-held" } };
    const specific = upstream.meaning === "service unavailable";
    const code = specific ? "temporarily-unavailable" : "upstream-failure";
    return {
      kind: "fault",
      problem: {
        type: `tag:bdp.dev,2026:problem/${code}`,
        title: specific ? "Service unavailable" : "Upstream failure",
        status: specific ? 503 : 502,
        code,
        retry: "never",
        upstream: { status: upstream.status },
      },
    };
  };
  const conflict = { meaning: "claim held", status: 412 };
  assert.deepEqual(claim(conflict, true), held.outcome);
  assert.equal(claim(conflict, false).problem.code, "upstream-failure");
  assert.deepEqual(
    claim({ status: 409, code: "already-held", meaning: "other", token: "private" }, true),
    unmapped.outcome,
  );
  assert.equal(claim({ status: 500, meaning: "other" }, true).problem.status, 502);
  assert.equal(claim({ status: 500, meaning: "service unavailable" }, true).problem.status, 503);
  const { upstream, ...portable } = unmapped.outcome.problem;
  assert.deepEqual(upstream, { status: 409 });
  assert.ok(validate("Problem")(portable));
  assert.ok(!validate("Problem")({ ...portable, code: "already-held" }));
  require("./recovery.cjs")(validate, protocol);
  require("./selection.cjs")(validate);
  checkWrites(validator);
  for (const name of Object.keys(split))
    assert.ok(validator.getSchema(`urn:bdp:split#/$defs/${name}`));
  console.log(
    ids(protocol).length,
    "Protocol requirements,",
    requirements.length,
    "total,",
    Object.keys(original).length - changed.length,
    "schemas matching after explicit migrations,",
    Object.keys(split).length,
    "compiled",
  );
} finally {
  rmSync(dir, { recursive: true, force: true });
}
const ajv = new Ajv({ strict: false, validateFormats: false });
ajv.addSchema({ $defs: defs }, "urn:bdp:review");
const check = (name) => ajv.getSchema(`urn:bdp:review#/$defs/${name}`);
for (const name of Object.keys(defs)) assert.ok(check(name), name);
const valid = (name, value) => {
  const validate = check(name);
  assert.ok(validate(value), `${name} ${JSON.stringify(validate.errors)}`);
};
const doc = local("review.md");
const blocks = (lang) =>
  [...doc.matchAll(new RegExp(`^\`\`\`${lang}\\n([\\s\\S]*?)\\n\`\`\``, "gm"))].map((m) => m[1]);
const [request, success, failure, problem, fault, wire] = blocks("json").map(JSON.parse);
valid("Request", request);
valid("unpinned", request.arguments.target);
valid("Edit", request.arguments.edit);
valid("CallerProvenance", request.provenance);
valid("rep", success.outcome.value);
valid("WriteFailure", failure.outcome.error);
valid("Problem", problem);
valid("Problem", fault.outcome.problem);
assert.ok(!check("Request")({ ...request, arguments: [] }));
for (const rev of ["r7", null]) assert.ok(!check("unpinned")({ id: "issues/42", rev }));
valid("Edit", { kind: "replace", state: { type: "issue/task", body: {} } });
assert.ok(!check("EditableState")({ type: "issue/task", body: {}, rev: "r1" }));
valid("DeleteReceipt", { dryRun: true, cascaded: [{ id: "links/1" }] });
assert.ok(!wire.endsWith("\n"));
const records = wire.split("\n").map(JSON.parse);
const [sse] = blocks("text");
assert.ok(sse.endsWith("\n"));
assert.ok(sse.includes("\n\nevent: reply\ndata: "));
assert.deepEqual(
  sse.match(/^data: .+$/gm).map((line) => JSON.parse(line.slice(6))),
  records,
);
const [item, terminal] = records;
assert.equal(item, 42);
for (const reply of [success, failure, fault, terminal]) valid("Reply", reply);
valid("WriteFailure", terminal.outcome.error);
assert.equal(terminal.outcome.kind, "failure");

const inventory = local("migration.md");
const quote = String.fromCharCode(96);
const core = read("specs/generated/core.lumen");
const rules = [...frozen("core").matchAll(/^###### \[(.*?)\]/gm)].map((m) => m[1]);
const table = inventory.split("## Requirement ledger")[1].split("## CLI inventory")[0];
assert.deepEqual(
  table
    .split("\n")
    .filter((l) => l.startsWith(`| ${quote}`))
    .map((l) => l.split(quote)[1]),
  rules,
);
const types = inventory.split("## Type disposition")[1].split("## Requirement ledger")[0];
for (const [, name] of core.matchAll(/^type (\w+)/gm))
  assert.ok(types.includes(quote + name + quote), name);
for (const [, op] of core.matchAll(/^(?:fn|command|idempotent command) (\w+)/gm)) {
  assert.ok(inventory.split("## Type disposition")[0].includes(`| ${op} |`), op);
}
const { callables } = JSON.parse(read("specs/generated/callables/proposed.callables.json"));
const cli = inventory
  .split("## CLI inventory")[1]
  .split("\n")
  .filter((l) => l.includes(`| ${quote}`));
assert.deepEqual(
  cli.map((l) => l.split(quote)[1]),
  callables.map((c) => c.path),
);
console.log(
  Object.keys(defs).length,
  "schemas compiled, Call cases checked,",
  rules.length,
  "requirements and",
  callables.length,
  "paths indexed",
);

// Each source obligation must have an existing registration or ledger entry.
const keys = new Set(
  read("conformance/requirements.tsv")
    .split("\n")
    .filter((line) => /^[0-9a-f]{16}\t/.test(line))
    .map((line) => line.slice(0, 16)),
);
function hash(text) {
  let h = 0xcbf29ce484222325n;
  for (const b of Buffer.from(text)) h = BigInt.asUintN(64, (h ^ BigInt(b)) * 0x100000001b3n);
  return h.toString(16).padStart(16, "0");
}
const gate = read("conformance/gate/src/lib.rs");
for (const [, text] of gate.matchAll(/text: (".*"),\s+disposition: Disposition::/g)) {
  keys.add(hash(JSON.parse(text)));
}
const normative = [...core.matchAll(/^\/\/\/ normative: (.*)$/gm)];
assert.equal(normative.length, rules.length);
for (const [, text] of normative) assert.ok(keys.has(hash(text)), text);
console.log("Matched all published requirements to the conformance ledger or gate");
