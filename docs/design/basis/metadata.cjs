// Executable Core examples. Exercise the mapping without a provider or product CLI.
const assert = require("node:assert/strict");
const { parseArgs } = require("node:util");

function flagsFor(fields, reserved) {
  const flags = new Map();
  for (const field of fields) {
    const flag = field.metadata?.["extern.cli"]?.flag;
    if (!/^[a-z][a-z0-9-]*$/.test(flag ?? "") || reserved.has(flag)) continue;
    flags.set(flag, flags.has(flag) ? null : field);
  }
  return new Map([...flags].filter(([, field]) => field));
}

// The illustrated provider advertises string, integer and boolean fields.
function bind(fields, supplied) {
  const effective = { ...supplied };
  for (const field of fields) {
    const { name, type, required } = field;
    if (!Object.hasOwn(effective, name) && Object.hasOwn(field, "default"))
      effective[name] = field.default;
    if (!Object.hasOwn(effective, name)) {
      assert.ok(!required, "missing required field");
      continue;
    }
    const value = effective[name];
    const accepts = {
      string: typeof value === "string",
      integer: Number.isInteger(value),
      bool: typeof value === "boolean",
    };
    assert.ok(accepts[type.of], "invalid value");
  }
  return effective;
}

function ascii(value) {
  return JSON.stringify(value).replace(
    /[^\x20-\x7e]/g,
    (c) => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0"),
  );
}

// Parse syntax first, then check original object tokens before using the decoded object.
// JSON.parse alone loses repeated keys, including escaped spellings.
function objectInput(text, reviver) {
  const value = JSON.parse(text, reviver);
  assert.ok(value && typeof value === "object" && !Array.isArray(value), "expected object");
  const stack = [];
  for (const [token, key] of text.matchAll(/("(?:[^"\\]|\\.)*")\s*:?|[{}]/g)) {
    if (token === "{") stack.push(new Set());
    else if (token === "}") stack.pop();
    else if (token.endsWith(":")) {
      const name = JSON.parse(key);
      assert.ok(!stack.at(-1).has(name), "duplicate key");
      stack.at(-1).add(name);
    }
  }
  return value;
}

function checkExtra(fields, key) {
  const lower = key.replace(/[A-Z]/g, (c) => c.toLowerCase());
  assert.notEqual(lower, "outputmode", "reserved metadata");
  assert.ok(!fields.some((f) => f.name === key), "declared key");
}

function getExtras(fields, entries, reviver) {
  let extras;
  for (const [header, text] of entries) {
    if (header.toLowerCase() !== "bdp-request-metadata") continue;
    assert.equal(extras, undefined, "repeated field");
    assert.match(text, /^[\x20-\x7e]+$/, "ASCII JSON");
    extras = objectInput(text, reviver);
    for (const key of Object.keys(extras)) checkExtra(fields, key);
  }
  return extras ?? {};
}

function projectWithSchema(schema, caps, argv, get = false, offers, terminal = true) {
  const fields = caps.requestMetadata ?? [];
  const options = {
    "output-format": { type: "string" },
    "request-metadata": { type: "string" },
    actor: { type: "string" },
    "actor-id": { type: "string" },
    provenance: { type: "string" },
    limit: { type: "string" },
    "include-system": { type: "boolean" },
  };
  const flags = flagsFor(
    fields,
    new Set([...Object.keys(options), "output-mode", "principal", "principals", "actor-roles"]),
  );
  for (const flag of flags.keys()) options[flag] = { type: "string" };
  const args = argv.map((arg) =>
    flags.get(arg.slice(2))?.type.of === "bool" && arg.startsWith("--") ? arg + "=true" : arg,
  );
  const { tokens } = parseArgs({ args, options, tokens: true });
  const metadata = Object.create(null);
  const inputs = {};
  const seen = new Set();
  const participant = {};
  let provenance;
  let mode;
  function supply(key, value) {
    assert.notEqual(key.toLowerCase(), "outputmode", "reserved metadata");
    assert.ok(!Object.hasOwn(metadata, key), "duplicate key");
    metadata[key] = value;
  }
  for (const { name, value } of tokens) {
    assert.ok(!seen.has(name), "duplicate flag");
    seen.add(name);
    if (name === "limit") inputs.limit = Number(value);
    else if (name === "include-system") inputs.includeSystem = true;
    else if (name === "output-format") mode = value;
    else if (name === "actor") participant.displayName = value;
    else if (name === "actor-id") participant.id = value;
    else if (name === "provenance") provenance = objectInput(value);
    else if (name === "request-metadata") {
      const raw = objectInput(value);
      for (const [key, item] of Object.entries(raw)) supply(key, item);
    } else {
      const field = flags.get(name);
      supply(field.name, field.type.of === "string" ? value : JSON.parse(value));
    }
  }
  if (Object.keys(participant).length) {
    assert.equal(provenance, undefined);
    provenance = { principals: [participant] };
  }
  if (provenance) {
    assert.ok(!get && schema("CallerProvenance")(provenance));
    for (const person of provenance.principals ?? []) {
      assert.ok(person.id || (typeof person.displayName === "string" && person.displayName.length));
      if (Object.hasOwn(person, "id"))
        assert.ok(
          typeof person.id === "string" && !/\s/.test(person.id) && URL.canParse(person.id),
        );
      assert.ok(!Object.hasOwn(person, "basis"));
    }
  }
  const effective = bind(fields, metadata);
  const headers = {};
  const media = new Map([
    ["json", "application/json"],
    ["page", "application/json;bdp=page"],
    ["jsonl", "application/jsonl"],
    ["markdown", "text/markdown"],
    ["sse", "text/event-stream"],
  ]);
  const explicit = mode;
  if (offers) {
    if (mode !== undefined) assert.ok(offers.includes(mode), "unsupported format");
    else
      mode = (terminal ? ["markdown", "json"] : ["json"]).find((format) => offers.includes(format));
  }
  if (mode !== undefined) {
    assert.ok(media.has(mode), "invalid mode");
    headers.Accept = media.get(mode);
  }
  const extras = Object.create(null);
  for (const [key, value] of Object.entries(metadata)) {
    if (fields.some((f) => f.name === key)) headers["BDP-Meta-" + key] = ascii(value);
    else if (get) {
      checkExtra(fields, key);
      extras[key] = value;
    }
  }
  if (Object.keys(extras).length) headers["BDP-Request-Metadata"] = ascii(extras);
  return {
    headers,
    effective,
    request: get
      ? undefined
      : {
          arguments: inputs,
          ...(provenance ? { provenance } : {}),
          metadata: { ...metadata },
          ...(explicit === undefined ? {} : { outputFormat: explicit }),
        },
  };
}

function checkMirrors(fields, body, entries) {
  const names = new Map(fields.map(({ name }) => ["bdp-meta-" + name.toLowerCase(), name]));
  for (const [header, text] of entries) {
    const lower = header.toLowerCase();
    assert.notEqual(lower, "bdp-request-metadata", "invalid on POST Call");
    if (!lower.startsWith("bdp-meta-")) continue;
    const key = names.get(lower);
    assert.ok(key && Object.hasOwn(body, key), "unknown, repeated or absent mirror");
    names.delete(lower);
    assert.deepEqual(JSON.parse(text), body[key], "mirror mismatch");
  }
}

module.exports = (wire, schema) => {
  const project = projectWithSchema.bind(null, schema);
  const section = wire.split("##### [service-metadata]")[1].split("## Scope capabilities")[0];
  const blocks = (lang) =>
    section
      .split("```" + lang + "\n")
      .slice(1)
      .map((s) => s.split("\n```")[0]);
  const [caps, reply] = blocks("json").map(JSON.parse);
  const [post, get] = blocks("http");
  const [client, globalFlag, format, verb, ...listArgs] = blocks("sh")[0].trim().split(/\s+/);
  assert.deepEqual([client, globalFlag, format, verb], ["bdp", "--output-format", "json", "list"]);
  const command = [globalFlag, format, ...listArgs];
  assert.deepEqual(project(caps, command), project(caps, [...listArgs, globalFlag, format]));
  const valid = (name, value) =>
    assert.ok(schema(name)(value), JSON.stringify(schema(name).errors));
  valid("Capabilities", caps);
  // Both directions share a declaration shape with operation inputs but retain optional keys.
  for (const direction of ["requestMetadata", "replyMetadata"]) {
    for (const presence of [{}, { required: false }, { required: true }]) {
      const fields = [{ name: "trace", type: { kind: "scalar", of: "bool" }, ...presence }];
      valid("Capabilities", { ...caps, [direction]: fields });
      const absent = {};
      if (presence.required === true) assert.throws(() => bind(fields, absent), /missing required/);
      else assert.deepEqual(bind(fields, absent), {});
      assert.deepEqual(bind(fields, { trace: false }), { trace: false });
      assert.throws(() => bind(fields, { trace: null }), /invalid value/);
      if (direction === "requestMetadata")
        assert.deepEqual(bind([{ ...fields[0], default: false }], absent), { trace: false });
      assert.deepEqual(absent, {});
    }
  }
  // A hint cannot bring back a removed control or take over its replacement.
  for (const flag of ["workspace", "output-mode", "output-format", "include-system"]) {
    const advertised = structuredClone(caps);
    const field = advertised.requestMetadata.find((f) => f.name === "workspaceId");
    field.metadata["extern.cli"].flag = flag;
    valid("Capabilities", advertised);
    const structured = ["--request-metadata", '{"workspaceId":"json"}'];
    for (const isGet of [true, false]) {
      for (const argv of [["--output-mode", "json"], ["--output-mode=json"]])
        assert.throws(() => project(advertised, argv, isGet), /Unknown option/);
      for (const explicit of [[], ["--output-format=json"]]) {
        const { headers, request } = project(advertised, [...explicit, ...structured], isGet);
        assert.equal(headers["BDP-Meta-workspaceId"], '"json"');
        assert.equal(headers.Accept, explicit.length ? "application/json" : undefined);
        if (isGet) assert.equal(request, undefined);
        else {
          assert.deepEqual(request.metadata, { workspaceId: "json" });
          assert.equal(request.outputFormat, explicit.length ? "json" : undefined);
        }
      }
    }
  }
  const pages = { maxPageSize: 100, minLifetimeSeconds: 300 };
  valid("Capabilities", { ...caps, pages });
  const { intrinsics, ...rest } = caps;
  assert.ok(!schema("Capabilities")({ ...rest, basis: intrinsics }));
  for (const key of Object.keys(pages)) {
    for (const value of [null, 0, -1, 1.5, "1", undefined]) {
      const policy = { ...pages, [key]: value };
      if (value === undefined) delete policy[key];
      assert.ok(!schema("Capabilities")({ ...caps, pages: policy }));
    }
  }
  valid("Reply", reply);

  // [service-actor-hint] Service hints cannot capture caller attribution.
  const actor = {
    name: "attribution",
    type: { kind: "scalar", of: "string" },
    metadata: { "extern.cli": { flag: "actor" } },
  };
  const advertised = { ...caps, requestMetadata: [actor] };
  valid("Capabilities", advertised);
  const person = { displayName: "Alex", id: "urn:example:alex" };
  const full = {
    principals: [person, { displayName: "Sam", roles: ["editor"] }],
    message: "",
    metadata: { nested: [0, false, null] },
  };
  for (const service of [advertised, {}]) {
    const metadata = { attribution: "independent" };
    const raw = ["--request-metadata", JSON.stringify(metadata)];
    assert.deepEqual(project(service, raw).request, { arguments: {}, metadata });
    for (const [args, provenance] of [
      [["--actor", "Alex"], { principals: [{ displayName: "Alex" }] }],
      [["--actor-id", person.id], { principals: [{ id: person.id }] }],
      [["--actor", "Alex", "--actor-id", person.id], { principals: [person] }],
      [["--provenance", JSON.stringify(full)], full],
      [["--provenance", "{}"], {}],
    ]) {
      const request = project(service, args).request;
      valid("Request", request);
      assert.deepEqual(request, { arguments: {}, metadata: {}, provenance });
      assert.deepEqual(project(service, [...args, ...raw]).request, { ...request, metadata });
      assert.throws(() => project(service, args, true));
    }
    for (const args of [
      ["--actor", "Alex", "--provenance", "{}"],
      ["--provenance", "{}", "--actor-id", person.id],
      ["--provenance", '{"principals":[{}]}'],
      ["--actor", ""],
      ["--actor-id", "relative"],
      ["--actor", "a", "--actor", "b"],
      ["--provenance", '{"principals":[{"id":"urn:a","basis":"writer-supplied"}]}'],
      ["--provenance", '{"message":"","message":"other"}'],
      ["--provenance", "[]"],
      ["--provenance", "{"],
      ["--actor-roles", "editor"],
      ["--principal", person.id],
      ["--principals", "[]"],
    ])
      assert.throws(() => project(service, args));
  }

  for (const invalid of [
    { committedAt: "2026-09-01T12:00:00Z" },
    { principals: null },
    { message: false },
    { principals: [{ displayName: "Alex", authority: "urn:example" }] },
    { principals: [{ id: person.id, roles: [1] }] },
  ])
    assert.throws(() => project({}, ["--provenance", JSON.stringify(invalid)]));

  // [cli-human-output] A single dispatch, including on refusal or lost settlement.
  const sent = [];
  function run(offers, argv = [], dispatch = () => "ok", terminal = true) {
    const { headers, request } = project({}, argv, false, offers, terminal);
    sent.push(headers.Accept);
    const value = dispatch(request);
    if (
      terminal &&
      headers.Accept === "application/json" &&
      !argv.some((arg) => arg === "--output-format" || arg.startsWith("--output-format="))
    )
      return `Local: ${value.target}`;
    return value;
  }
  const finite = ["json", "markdown", "jsonl", "sse"];
  const result = Object.freeze({ target: "issues/42" });
  assert.equal(
    run(finite, [], () => "# Service"),
    "# Service",
  );
  assert.equal(
    run(["json"], [], () => result),
    "Local: issues/42",
  );
  assert.equal(
    run(finite, ["--output-format", "json"], () => result),
    result,
  );
  run(finite, ["--output-format", "jsonl"]);
  assert.equal(
    run(finite, [], () => result, false),
    result,
  );
  run(["markdown", "json"], [], undefined, false);
  run(finite, ["--output-format=markdown"], undefined, false);
  assert.equal(
    run(["json"], ["--output-format=json"], () => result),
    result,
  );
  run(["jsonl", "sse"]);
  run(["jsonl", "sse"], [], undefined, false);
  run(["jsonl", "sse"], ["--output-format=sse"], undefined, false);
  assert.throws(() => run(["jsonl", "sse"], ["--output-format=json"]), /unsupported format/);
  assert.throws(() => run(["json"], ["--output-format", "markdown"]), /unsupported format/);
  for (const reason of ["406", "unknown"]) {
    assert.throws(
      () =>
        run(finite, [], () => {
          throw new Error(reason);
        }),
      { message: reason },
    );
  }
  assert.deepEqual(sent, [
    "text/markdown",
    "application/json",
    "application/json",
    "application/jsonl",
    "application/json",
    "application/json",
    "text/markdown",
    "application/json",
    undefined,
    undefined,
    "text/event-stream",
    "text/markdown",
    "text/markdown",
  ]);

  // [cli-product-compatibility] Compare facts after mapping the command's wire shape.
  const outgoing = ["blocks", "parent-child"];
  const incoming = ["blocks", "parent-child", "related"];
  const isBlocksEdge = (kind) => kind === "blocks";
  const detail = { outgoing, incoming, labels: ["blue", "red"], comments: 2 };
  const page = {
    ...detail,
    outgoing: outgoing.filter(isBlocksEdge),
    incoming: incoming.filter(isBlocksEdge),
  };
  const counts = (value) => [value.outgoing.length, value.incoming.length, value.comments];
  for (const [value, expected] of [
    [detail, [2, 3, 2]],
    [page, [1, 1, 2]],
  ]) {
    const start = sent.length;
    const rich = { ...value, extra: true };
    const reply = run(finite, ["--output-format=json"], () => rich);
    assert.deepEqual(counts(reply), expected);
    assert.deepEqual(reply.labels, ["blue", "red"]);
    assert.equal(reply.extra, true);
    assert.deepEqual(sent.slice(start), ["application/json"]);
  }

  // [service-ref-title] Only an authorized title may supplement the ID.
  function label(value, visibleTitles) {
    const title = visibleTitles.get(value.target);
    const suffix = title ? ` · ${title}` : "";
    return `[${value.target}${suffix}](/${value.target})`;
  }
  const titles = new Map([["issues/42", "Build"]]);
  assert.equal(label(result, titles), "[issues/42 · Build](/issues/42)");
  assert.equal(label(result, new Map()), "[issues/42](/issues/42)");
  assert.deepEqual(result, { target: "issues/42" });
  const { request, headers, effective } = project(caps, command);
  valid("Request", request);
  const check = (...pairs) => checkMirrors(caps.requestMetadata, request.metadata, pairs);
  check();
  check(...Object.entries(headers));
  const workspace = ["bdp-meta-workspaceid", '"engineering"'];
  check(workspace);
  assert.throws(() => check(workspace, ["BDP-Meta-workspaceId", workspace[1]]), /repeated/);
  assert.throws(() => check([workspace[0], "false"]), /mismatch/);
  assert.throws(() => check(["BDP-Meta-budget", "10"]), /absent/);
  for (const mode of ["json", "jsonl", "sse", "markdown", "page"]) {
    const projected = project({}, ["--output-format", mode]);
    valid("Request", projected.request);
    assert.equal(projected.request.outputFormat, mode);
    if (mode === "page") assert.equal(projected.headers.Accept, "application/json;bdp=page");
    assert.deepEqual(Object.keys(projected.headers), ["Accept"]);
    assert.deepEqual(projected.request.metadata, {});
  }
  const [head, body] = post.split("\n\n");
  assert.deepEqual(request, JSON.parse(body));
  assert.ok(head.includes("Content-Length: " + Buffer.byteLength(body)));
  const read = project(caps, ["--workspace", "engineering", "--output-format", "markdown"], true);
  assert.equal(read.request, undefined);
  for (const [text, values] of [
    [head, headers],
    [get, read.headers],
  ]) {
    const lines = text.split("\n").filter((line) => /^(Accept|BDP-Meta-)/.test(line));
    assert.deepEqual(
      lines.sort(),
      Object.entries(values)
        .map(([k, v]) => k + ": " + v)
        .sort(),
    );
  }
  assert.equal(effective.budget, 10);
  assert.equal(effective.trace, false);
  assert.equal(read.effective.trace, true);
  assert.equal(bind(caps.replyMetadata, reply.metadata).traceId, "t1");
  assert.throws(() => bind(caps.replyMetadata, {}), /missing/);
  const [, , initial, resume, final] = blocks("http");
  assert.ok(initial.includes("Content-Type: application/json;bdp=page\n"));
  const first = JSON.parse(initial.split("\n\n")[1]);
  assert.deepEqual(first, {
    items: [{ id: { id: "z", rev: "r1" }, type: "Post", body: { title: "First" } }],
    next: "https://example.org/-/pages/p2",
  });
  assert.ok(resume.startsWith(`GET ${new URL(first.next).pathname} HTTP/1.1\n`));
  assert.deepEqual(JSON.parse(final.split("---")[1].trim().slice("items: ".length)), [
    { id: { id: "a", rev: "r2" }, type: "Post", body: { title: "Second" } },
  ]);
  function pageMetadata(response) {
    const supplied = {};
    for (const line of response.split("\n\n")[0].split("\n")) {
      const match = /^BDP-Meta-traceId: (.+)$/i.exec(line);
      if (!match) continue;
      assert.ok(!Object.hasOwn(supplied, "traceId"), "duplicate");
      supplied.traceId = JSON.parse(match[1]);
    }
    return bind(caps.replyMetadata, supplied);
  }
  for (const [response, id] of [
    [initial, "t1"],
    [final, "t2"],
    // One-page success, including an empty initial response. Decode
    // headers before accepting any items. Never retry a failed check.
    [`${initial.split("\n\n")[0]}\n\n{"items":[]}`, "t1"],
    [`${final.split("\n\n")[0]}\n\n---\nitems: [1]\n---\n`, "t2"],
  ]) {
    const field = `BDP-Meta-traceId: "${id}"`;
    assert.deepEqual(pageMetadata(response), { traceId: id });
    assert.throws(() => pageMetadata(response.replace(field, "")), /missing/);
    for (const bad of ["7", "null"]) {
      assert.throws(
        () => pageMetadata(response.replace(field, `BDP-Meta-traceId: ${bad}`)),
        /invalid/,
      );
    }
    assert.throws(() => pageMetadata(response.replace(field, `${field}\n${field}`)), /duplicate/);
  }
  const canceled = { ...reply, outcome: { kind: "canceled" } };
  valid("Reply", canceled);
  assert.equal(bind(caps.replyMetadata, canceled.metadata).traceId, "t1");
  for (const metadata of [{}, { traceId: null }, { traceId: 2 }])
    assert.throws(() => bind(caps.replyMetadata, metadata), /missing|invalid/);
  for (const outcome of [
    { kind: "canceled" },
    { kind: "failure", error: "conflict" },
    {
      kind: "fault",
      problem: {
        type: "tag:bdp.dev,2026:problem/invalid-parameter",
        title: "Bad input",
        status: 400,
        code: "invalid-parameter",
        retry: "never",
      },
    },
  ])
    valid("Reply", { ...reply, outcome });
  const base = ["--workspace", ""];
  assert.deepEqual(project(caps, [...base, "--trace", "--budget", "0"]).effective, {
    workspaceId: "",
    trace: true,
    budget: 0,
  });
  assert.equal(project(caps, ["--workspace", "π"]).headers["BDP-Meta-workspaceId"], '"\\u03c0"');
  assert.throws(() => project(caps, []), /missing/);
  assert.throws(() => project(caps, [...base, "--trace=0"]), /invalid/);
  assert.throws(() => project(caps, [...base, "--budget", "1.5"]), /invalid/);
  assert.throws(() => project(caps, [...base, "--trace", "--trace=false"]), /duplicate/);
  assert.throws(
    () => project(caps, [...base, "--request-metadata", '{"workspaceId":""}']),
    /duplicate/,
  );
  const extra = ["--request-metadata", '{"other":[1,null]}'];
  valid("Request", project({}, extra).request);
  assert.deepEqual(getExtras([], Object.entries(project({}, extra, true).headers)), {
    other: [1, null],
  });
  const field = "BDP-Request-Metadata";
  const pairs = (headers) => Object.entries(headers);
  const mixed = { track: { tags: ["π", null] }, dry: false };
  const argsMixed = ["--workspace", "engineering", "--request-metadata", JSON.stringify(mixed)];
  const getHeaders = project(caps, argsMixed, true).headers;
  assert.equal(getHeaders["BDP-Meta-workspaceId"], '"engineering"');
  assert.equal(getHeaders[field], '{"track":{"tags":["\\u03c0",null]},"dry":false}');
  assert.deepEqual(getExtras(caps.requestMetadata, pairs(getHeaders)), mixed);
  const call = project(caps, argsMixed);
  assert.ok(!Object.hasOwn(call.headers, field));
  assert.deepEqual(call.request.metadata, { workspaceId: "engineering", ...mixed });
  assert.throws(() => check(...pairs(getHeaders)), /invalid on POST Call/);
  assert.deepEqual(project({}, ["--request-metadata", "{}"], true).headers, {});
  assert.deepEqual(project(caps, base, true).headers, { "BDP-Meta-workspaceId": '""' });
  const distinct = project(
    caps,
    [...base, "--request-metadata", '{"WorkspaceId":"alternative"}'],
    true,
  );
  assert.deepEqual(getExtras(caps.requestMetadata, pairs(distinct.headers)), {
    WorkspaceId: "alternative",
  });
  const raw = '{"π":{"key":"a{}","n":0},"A":"","a":false}';
  const unicode = project({}, ["--request-metadata", raw], true);
  assert.deepEqual(getExtras([], pairs(unicode.headers)), JSON.parse(raw));
  assert.deepEqual(getExtras([], [[field.toLowerCase(), '{"x":1}']]), { x: 1 });
  assert.throws(
    () =>
      getExtras(
        [],
        [
          [field, "{}"],
          [field.toLowerCase(), "{}"],
        ],
      ),
    /repeated/,
  );
  assert.throws(() => getExtras([], [[field, raw]]), /ASCII/);
  for (const text of [
    "null",
    "[]",
    "{",
    "{},{}",
    '{"outputMode":"json"}',
    '{"workspaceId":""}',
    '{"x":0,"x":0}',
    '{"a":[{"k":1,"\\u006b":1}]}',
  ]) {
    assert.throws(() => getExtras(caps.requestMetadata, [[field, text]]));
    assert.throws(() => project(caps, [...base, "--request-metadata", text], true));
  }

  assert.throws(() => project({}, base), /Unknown option/);
  const hint = (flag) => ({ metadata: { "extern.cli": { flag } } });
  assert.equal(
    flagsFor(
      ["output-format", "limit", "team", "team"].map(hint),
      new Set(["output-format", "limit"]),
    ).size,
    0,
  );
  assert.throws(() => project({}, ["--request-metadata", '{"outputMode":"json"}']), /reserved/);
  assert.throws(() => project({}, ["--output-format", "text"]), /invalid mode/);
  valid("ParameterDeclaration", { name: "tags", type: { kind: "any" }, default: ["one"] });
  valid("Capabilities", { scope: caps.scope, intrinsics: caps.intrinsics });

  // #1175. This fixed public JSON response is fresh for the duration of
  // the example. The cache matches Vary, without knowing BDP field rules.
  const fields = [
    { name: "locale", type: { kind: "scalar", of: "string" }, required: false, default: "en" },
  ];
  const cache = [];
  const called = [];
  function fetchPublic(url, headers, reusable = true) {
    const hit = cache.find(
      ({ target, vary, sent }) =>
        target === url && vary.every((key) => sent.get(key) === headers.get(key)),
    );
    if (hit) return structuredClone(hit.value);
    called.push(url);
    const fieldsIn = {};
    for (const [name, raw] of headers) {
      if (!name.startsWith("bdp-meta-")) continue;
      if (name !== "bdp-meta-locale") return [400, "invalid-parameter"];
      fieldsIn.locale = JSON.parse(raw);
    }
    const { locale } = bind(fields, fieldsIn);
    const extra = getExtras(fields, headers);
    const vary = ["accept", "bdp-version", "bdp-meta-locale", "bdp-request-metadata"];
    const value = [200, { id: "posts/8", locale, compact: extra.compact ?? false }];
    if (reusable) {
      assert.deepEqual(vary, ["accept", "bdp-version", "bdp-meta-locale", "bdp-request-metadata"]);
      cache.push({ target: url, sent: new Map(headers), vary, value: structuredClone(value) });
    }
    return value;
  }
  for (const base of ["https://example.org/", "https://example.org/blog/"]) {
    const url = base + "posts/8";
    const read = (h, n, result, reusable = true) => {
      const before = called.length;
      const entries = [
        ["accept", "application/json"],
        ["bdp-version", "0.2.3-rc.8.1.3"],
        ...Object.entries(h).map(([k, v]) => [k.toLowerCase(), JSON.stringify(v)]),
      ];
      assert.deepEqual(fetchPublic(url, new Map(entries), reusable), result);
      assert.deepEqual(called.slice(before), n ? [url] : []);
    };
    const en = [200, { id: "posts/8", locale: "en", compact: false }];
    const fr = [200, { id: "posts/8", locale: "fr", compact: false }];
    const unknown = { "BDP-Meta-Other": true };
    const french = { "BDP-Meta-Locale": "fr" };
    const compact = { "BDP-Request-Metadata": { compact: true, id: "posts/9" } };
    const small = [200, { id: "posts/8", locale: "en", compact: true }];
    read(unknown, 1, [400, "invalid-parameter"]);
    read({}, 1, en, false);
    read({}, 1, en);
    // Same selected contract, different header presence. The generic
    // cache must miss, just as for a different Accept range. Only the
    // origin recognizes the otherwise unknown metadata field.
    for (const selection of [
      [["accept", "application/json"]],
      [
        ["accept", "application/json;q=0.9"],
        ["bdp-version", "0.2.3-rc.8.1.3"],
      ],
    ]) {
      const before = called.length;
      const changed = new Map([...selection, ["bdp-meta-other", "true"]]);
      assert.deepEqual(fetchPublic(url, changed), [400, "invalid-parameter"]);
      assert.deepEqual(called.slice(before), [url]);
    }
    read(unknown, 0, en);
    read({ ...unknown, ...french }, 1, [400, "invalid-parameter"]);
    read(french, 1, fr);
    read({ "bdp-meta-locale": "fr" }, 0, fr);
    read(compact, 1, small);
    read(compact, 0, small);
    const both = [200, { id: "posts/8", locale: "fr", compact: true }];
    read({ ...french, ...compact }, 1, both);
    read({ ...compact, ...french }, 0, both);
    read({ ...french, ...unknown }, 0, fr);
    read({ "BDP-Request-Metadata": { Other: true } }, 1, en);
    read({ "BDP-Request-Metadata": { Other: true } }, 0, en);
    read({}, 0, en);
  }
};

// Import fixture. Preserve decimal identity without narrowing through Number.
// A Map is distinct from every JSON value and survives receipt snapshotting.
function exactNumber(_key, value, context) {
  if (typeof value !== "number") return value;
  const [, sign, integer, fraction = "", exponent = "0"] =
    /^(-?)([0-9]+)(?:\.([0-9]+))?(?:[eE]([+-]?[0-9]+))?$/.exec(context.source);
  const digits = (integer + fraction).replace(/^0+/, "");
  const significant = digits.replace(/0+$/, "");
  const power = BigInt(exponent) + BigInt(digits.length - significant.length - fraction.length);
  return new Map([[digits ? sign + significant : "0", digits ? power : 0n]]);
}

// One declared boolean. Return the explicit input before defaulting for replay.
module.exports.importFields = (entries) => {
  const fields = [{ name: "trace", type: { of: "bool" }, default: true }];
  const supplied = getExtras(fields, entries, exactNumber);
  for (const [name, raw] of entries) {
    if (!/^bdp-meta-/i.test(name)) continue;
    assert.equal(name.toLowerCase(), "bdp-meta-trace");
    assert.ok(!Object.hasOwn(supplied, "trace"));
    assert.match(raw, /^[\x20-\x7e]+$/);
    supplied.trace = JSON.parse(raw);
  }
  return { supplied, effective: bind(fields, supplied) };
};
