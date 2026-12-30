import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import test from "node:test";
import { fileURLToPath } from "node:url";
import Ajv from "ajv/dist/2020.js";
import {
  cases,
  checkTrace,
  localDefs,
  showTarget,
  writeTarget,
} from "../conformance/rc8-client/cases.mjs";
import { checkLoginMatrix } from "../conformance/rc8-client/login.mjs";
import {
  checkNumbers,
  checkRoute,
  core,
  point,
  rootReads,
} from "../conformance/rc8-client/root-reads.mjs";

const ajv = new Ajv({ strict: false, validateFormats: false, addUsedSchema: false });
const compile = (type) => ajv.compile(JSON.parse(type.jsonSchema.text));
function observe(c) {
  const trace = { requests: [], retrievals: [], outcome: "refused" };
  const args =
    c.includeSystem === undefined ? { limit: 1 } : { limit: 2, includeSystem: c.includeSystem };
  const query = new URLSearchParams(args);
  if (c.mode === "intrinsic") {
    trace.requests.push({ method: "GET", path: `${c.mount}/-/list?${query}` });
    return { ...trace, outcome: "success", value: c.response.body };
  }
  const { parameters, success } = c.signature;
  if (c.mode === "installed") {
    const system = parameters.find((p) => p.name === "includeSystem");
    if (
      c.authority !== "urn:example:trusted:core" ||
      c.memberName !== "list" ||
      parameters
        .map((p) => p.name)
        .sort()
        .join() !== "includeSystem,limit,select,sort,where" ||
      system.default !== false ||
      system.type.kind !== "scalar" ||
      system.type.of !== "bool" ||
      parameters.some((p) => p.required !== false) ||
      parameters.some((p) => p !== system && Object.hasOwn(p, "default")) ||
      success.element.kind !== "json-type"
    )
      return trace;
  }
  let validate;
  try {
    validate = compile(success.element);
    if (
      c.mode === "installed" &&
      (!validate({ id: { id: "a" }, type: "note" }) ||
        validate(3) ||
        validate({ id: { id: 1 }, type: "note" }))
    )
      return trace;
  } catch (e) {
    if (e.missingRef === undefined) throw e;
    return trace;
  }
  const post = c.request.method === "POST";
  trace.requests.push(
    post
      ? {
          method: "POST",
          path: `${c.mount}/${c.id}/-/call`,
          body: { arguments: args },
        }
      : { method: "GET", path: `${c.mount}/${c.id}/-/call?${query}` },
  );
  const { complete, status, body } = c.response;
  const outcome = post ? body.outcome : body;
  if (
    !complete ||
    status !== 200 ||
    outcome.kind !== "success" ||
    !Array.isArray(outcome.value) ||
    !outcome.value.every(validate)
  )
    return { ...trace, outcome: "uncertain", explicitUncertainty: true };
  return { ...trace, outcome: "success", value: outcome.value };
}
test("List declaration and argument omission are distinct", () => {
  const { signature } = Array.from(cases()).find((c) => c.name === "moved");
  assert.deepEqual(
    signature.parameters.map(({ name, required }) => [name, required]),
    ["where", "sort", "limit", "select", "includeSystem"].map((name) => [name, false]),
  );
  const system = signature.parameters.find((p) => p.name === "includeSystem");
  assert.equal(system.default, false);
  // Even a required parameter can be omitted if the service supplies its
  // default. That does not make the changed declaration an exact match.
  const schema = localDefs["core.list.arguments"];
  assert.equal(schema.properties.includeSystem.default, system.default);
  const accepts = ajv.compile({ $defs: localDefs, ...schema });
  for (const args of [{}, { includeSystem: false }, { includeSystem: true }]) {
    const original = structuredClone(args);
    assert.equal(accepts(args), true);
    assert.deepEqual(args, original);
  }
  assert.equal(accepts({ includeSystem: null }), false);
});
for (const c of cases()) {
  test([c.mount || "/", c.request.method, c.name].join(" "), () => {
    const actual = observe(c);
    checkTrace(c, actual);
    assert.throws(() => checkTrace(c, { ...actual, requests: [...actual.requests, c.request] }));
    assert.throws(() =>
      checkTrace(c, { ...actual, retrievals: ["https://example.invalid/schema"] }),
    );
    if (c.expected === "uncertain")
      assert.throws(() => checkTrace(c, { ...actual, explicitUncertainty: false }));
    if (c.expected === "success") {
      assert.throws(() => checkTrace(c, { ...actual, requests: [] }));
      if (c.includeSystem) {
        assert.throws(() => checkTrace(c, { ...actual, value: actual.value.slice(1) }));
        const dropped = structuredClone(c.request);
        if (dropped.body) delete dropped.body.arguments.includeSystem;
        else dropped.path = dropped.path.split("&")[0];
        assert.throws(() => checkTrace(c, { ...actual, requests: [dropped] }));
      }
      assert.throws(() =>
        checkTrace(c, { ...actual, requests: [{ ...c.request, path: "/list/-/call" }] }),
      );
    }
  });
}

// Compare the bounded revision domain directly. Omission is a distinct input.
// Construct the widened control independently of how unpinned Rev is emitted.
const nullableRevision = { anyOf: [{ $ref: "#/$defs/model.Rev" }, { type: "null" }] };
const targetDomain = (schema) => {
  const accepts = ajv.compile({ $defs: localDefs, ...schema });
  return [{ id: "n" }, { id: "n", rev: "r" }, { id: "n", rev: null }, { id: "n", rev: 1 }].map(
    (x) => accepts(x),
  );
};
test("Show accepts pins while Update and Delete accept only omission", () => {
  assert.deepEqual(targetDomain(showTarget), [true, true, false, false]);
  const expected = [true, false, false, false];
  assert.deepEqual(targetDomain(writeTarget), expected);
  const { rev, ...withoutRev } = writeTarget.properties;
  assert.equal(rev, false);
  assert.deepEqual(targetDomain({ ...writeTarget, properties: withoutRev }), expected);
  for (const [schema, domain] of [
    [{ ...writeTarget, required: ["id", "rev"] }, [false, false, false, false]],
    [
      { ...writeTarget, properties: { ...withoutRev, rev: nullableRevision } },
      [true, true, true, false],
    ],
    [{ ...writeTarget, properties: { ...withoutRev, rev: {} } }, [true, true, true, true]],
    [
      { ...writeTarget, properties: { ...withoutRev, rev: { type: "null" } } },
      [true, false, true, false],
    ],
  ]) {
    assert.deepEqual(targetDomain(schema), domain);
    assert.notDeepEqual(domain, expected);
  }
});
test("inline defaults, pointers and reference siblings", () => {
  const direction = { anyOf: [{ const: "out" }, { const: "in" }] };
  const mode = { $defs: { mode: { enum: ["lexical", "semantic"] } }, $ref: "#/$defs/mode" };
  for (const [schema, value] of [
    [direction, "out"],
    [mode, "lexical"],
    [{ $defs: localDefs, $ref: "#/$defs/model.PathString", minLength: 1 }, "note"],
  ]) {
    const valid = ajv.compile(schema);
    assert.equal(valid(value), true);
    assert.equal(valid(""), false);
    assert.equal(valid(null), false);
  }
});

// Only the target slot varies. Every other slot and the resolved address are fixed.
// Exercise the decision before giving the request to the recording transport.
for (const mount of ["", "/v-bdp"]) {
  for (const member of ["show", "update", "delete"]) {
    test(`${mount || "/"} ${member} preserves the revision carrier or stops before POST`, () => {
      const read = member === "show";
      const actual = [];
      const invoke = (schema, args) => {
        const domain = targetDomain(schema);
        const compatible = domain.every((ok, i) => ok === (i === 0 || (read && i === 1)));
        if (!compatible || !ajv.compile({ $defs: localDefs, ...schema })(args.target)) return;
        actual.push({
          method: "POST",
          path: `${mount}/relocated/${member}/-/call`,
          body: { arguments: args },
        });
      };
      const argumentsForMember = read
        ? { target: { id: "n", rev: "r" } }
        : {
            target: { id: "n" },
            ifRevision: "r",
            ...(member === "delete" ? { dryRun: true } : { type: "note" }),
          };
      invoke(read ? showTarget : writeTarget, structuredClone(argumentsForMember));
      const expected = [
        {
          method: "POST",
          path: `${mount}/relocated/${member}/-/call`,
          body: { arguments: argumentsForMember },
        },
      ];
      assert.deepEqual(actual, expected);
      actual.length = 0;
      invoke(read ? writeTarget : showTarget, argumentsForMember);
      if (!read) {
        invoke({ ...writeTarget, required: ["id", "rev"] }, argumentsForMember);
        for (const rev of [{}, { type: "null" }, nullableRevision]) {
          invoke(
            { ...writeTarget, properties: { ...writeTarget.properties, rev } },
            argumentsForMember,
          );
        }
        for (const rev of ["r", null])
          invoke(writeTarget, { ...argumentsForMember, target: { id: "n", rev } });
      }
      assert.deepEqual(actual, []);
    });
  }
}

// A selection double independent of the expected trace. Discovery must
// finish before an automatic read can use the intrinsic or installed route.
function automatic({ command, mount, origin, discovery, intrinsicAllowed, equivalent }, status) {
  const events = [];
  const stop = { events, outcome: "refused" };
  const matches = [];
  let address = discovery[0].path;
  for (const page of discovery) {
    events.push({ method: "GET", path: address });
    if (!Array.isArray(page.items)) return stop;
    matches.push(...page.items.filter((m) => m.authority === core && m.memberName === command));
    if (page.next === null) break;
    // Check the issued token before the URL parser can shorten the path.
    const start = `${origin}${mount}/-/pages/`;
    if (typeof page.next !== "string" || !page.next.startsWith(start)) return stop;
    const raw = page.next.slice(start.length).split("?", 1)[0];
    try {
      const token = decodeURIComponent(raw);
      if (!token || token === "." || token === ".." || /[/\\]/.test(token)) return stop;
    } catch {
      return stop;
    }
    if (!URL.canParse(page.next)) return stop;
    const url = new URL(page.next);
    const prefix = `${mount}/-/pages/`;
    if (
      url.origin !== origin ||
      url.username ||
      url.password ||
      page.next.includes("#") ||
      !url.pathname.startsWith(prefix) ||
      !/^[^/]+$/.test(url.pathname.slice(prefix.length))
    )
      return stop;
    address = url.pathname + url.search;
    if (page === discovery.at(-1)) return stop;
  }
  if (matches.length > 1 || matches[0]?.compatible === false) return stop;
  if (!matches.length && !(intrinsicAllowed && equivalent)) return stop;
  const path =
    command === "show"
      ? "/n?revision=r7"
      : matches.length
        ? `/${matches[0].id}/-/call?limit=1`
        : "/-/list?limit=1";
  events.push({ method: "GET", path: mount + path, status });
  return { events, outcome: status === 200 ? "success" : "failed" };
}
for (const fixture of rootReads()) {
  const { command, mount, name } = fixture;
  test(`automatic ${mount}/ ${command} ${name}`, () => {
    const trace = automatic(fixture, name === "first request fails" ? 403 : 200);
    checkRoute(fixture, trace);
    if (fixture.discovery.length === 2) {
      assert.deepEqual(trace.events[1], { method: "GET", path: `${mount}/-/pages/opaque` });
      const cursor = `${mount}/-/operations?cursor=opaque`;
      const wrong = structuredClone(trace);
      wrong.events[1].path = cursor;
      assert.throws(() => checkRoute(fixture, wrong), assert.AssertionError);
      const valid = fixture.discovery[0].next;
      for (const next of [
        fixture.origin + cursor,
        `${mount}/-/pages/opaque`,
        `${fixture.origin}/other/-/pages/opaque`,
        valid.replace("scope.example", "elsewhere.example"),
        valid.replace("scope.example", "user@scope.example"),
        `${valid}#fragment`,
        `${valid}/extra`,
        ...["x/%2e%2e/opaque", "./opaque", "a%2Fb", "a%5cb", "a\\b", "", "%", "%2E"].map((token) =>
          valid.replace("/opaque", `/${token}`),
        ),
      ]) {
        const altered = structuredClone(fixture);
        altered.discovery[0].next = next;
        assert.deepEqual(automatic(altered, 200), {
          events: [fixture.expected.events[0]],
          outcome: "refused",
        });
      }
    }
    const extra = {
      method: "GET",
      path: mount + (command === "show" ? "/n" : "/-/list"),
      status: 200,
    };
    assert.throws(
      () => checkRoute(fixture, { ...trace, events: [...trace.events, extra] }),
      assert.AssertionError,
    );
    assert.throws(
      () => checkRoute(fixture, { ...trace, events: trace.events.slice(1) }),
      assert.AssertionError,
    );
    if (trace.outcome !== "refused") {
      const wrong = structuredClone(trace);
      wrong.events.at(-1).path = `${mount}/guessed`;
      assert.throws(() => checkRoute(fixture, wrong), assert.AssertionError);
    }
  });
}

for (const command of ["show", "list"]) {
  test(`${command} retains adjacent and signed nested integers`, () => {
    const raw = command === "show" ? point : `[${point}]`;
    const result = (stdout) => ({ outcome: "success", stdout });
    const check = (stdout) => checkNumbers(command, raw, result(stdout));
    assert.equal(check(raw), "preserved");
    assert.equal(check(raw.replace("9007199254740993,", "90071992547409930e-1,")), "preserved");
    for (const bad of [
      JSON.stringify(JSON.parse(raw)),
      raw.replace("9007199254740993,", "9007199254740992,"),
      raw.replace("-900719925474099312345", "-900719925474099312344"),
      raw.replace("900719925474099312345", '"900719925474099312345"'),
    ]) {
      assert.throws(() => check(bad), assert.AssertionError);
      assert.throws(() => checkNumbers(command, bad, result(bad)), assert.AssertionError);
    }
    const limitation = { outcome: "unsupported", reason: "numeric precision", stdout: "" };
    assert.equal(checkNumbers(command, raw, limitation), "unsupported");
    assert.throws(
      () => checkNumbers(command, raw, { ...limitation, stdout: raw }),
      assert.AssertionError,
    );
  });
}

test("login evidence requires both clients and both single-method offers", () => {
  const script = fileURLToPath(new URL("../conformance/rc8-client/login.mjs", import.meta.url));
  const matrix = JSON.parse(execFileSync(process.execPath, [script, "--example"]));
  checkLoginMatrix(matrix);
  assert.equal(matrix.length, 8);
  assert.throws(() => checkLoginMatrix(matrix.slice(1)));
  assert.throws(() => checkLoginMatrix(matrix.with(0, matrix[1])));
  for (const { client, flow, base, rows } of matrix) {
    assert.ok(["bd", "bdp"].includes(client));
    const device = flow === "oauth-device";
    const prefix = device
      ? ["trusted", "device-start", "poll", "approved", "poll"]
      : ["guide", "provisioned"];
    for (const account of ["alice", "bob"]) {
      const start = rows.findIndex(([kind, , who]) => kind === "acquired" && who === account);
      assert.deepEqual(
        rows.slice(start - prefix.length, start).map(([kind]) => kind),
        prefix,
      );
      assert.deepEqual(rows.slice(start, start + 4), [
        ["acquired", base, account],
        ["read", `${base}-/capabilities`, account, 200, account],
        ["read", `${base}sample`, account, 200, account],
        ["result", account, "success"],
      ]);
    }
    // Each omitted observation must fail even if all other cells pass.
    for (let i = 0; i < rows.length; i++) {
      const [removed] = rows.splice(i, 1);
      assert.throws(() => checkLoginMatrix(matrix));
      rows.splice(i, 0, removed);
    }
  }
  for (const [event, index, value] of [
    ["root", 4, "private"],
    ["discover", 4, []],
    ["gate", 3, 404],
    ["trusted", 3, "https://example.org/other/"],
    ["poll", 1, "issued"],
    ["guide", 1, "auto-follow"],
    ["acquired", 2, "bob"],
    ["read", 3, 401],
    ["conditional", 4, 200],
    ["revoked", 4, 304],
    ["revoked", 5, "tag-a"],
    ["redirect", 2, "forwarded"],
    ["audit", 1, { fallback: 1 }],
  ]) {
    const changed = structuredClone(matrix);
    changed.flatMap((cell) => cell.rows).find(([kind]) => kind === event)[index] = value;
    assert.throws(() => checkLoginMatrix(changed), /failed at event/);
  }
  matrix.at(-1).rows.push(["unexpected", "private-canary"]);
  assert.throws(
    () => checkLoginMatrix(matrix),
    (error) => !error.message.includes("private-canary"),
  );
});
