import assert from "node:assert/strict";
import test from "node:test";
import Ajv from "ajv/dist/2020.js";
import {
  cases,
  checkTrace,
  localDefs,
  showTarget,
  writeTarget,
} from "../conformance/rc8-client/cases.mjs";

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
      parameters.some((p) => p.required) ||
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
  assert.deepEqual(targetDomain({ ...writeTarget, properties: withoutRev }), expected);
  for (const [schema, domain] of [
    [{ ...writeTarget, required: ["id", "rev"] }, [false, false, false, false]],
    [
      { ...writeTarget, properties: { ...withoutRev, rev: { anyOf: rev.allOf } } },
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
        for (const rev of [{}, { type: "null" }, { anyOf: writeTarget.properties.rev.allOf }]) {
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
