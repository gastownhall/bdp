// Small, offline contrasts. Installed examples are signature slices, not a service catalog.
import assert from "node:assert/strict";
import set1 from "../../specs/generated/combined/set1.schema.json" with { type: "json" };
const defs = set1.$defs;
const ref = (name) => ({ $ref: `#/$defs/${name}` });
const inline = (schema) => ({
  kind: "json-type",
  jsonSchema: { kind: "inline", text: JSON.stringify(schema) },
});
const item = inline({
  $defs: {
    row: {
      type: "object",
      required: ["id", "type"],
      properties: {
        id: { type: "object", required: ["id"], properties: { id: { type: "string" } } },
        type: { type: "string" },
      },
    },
  },
  $ref: "#/$defs/row",
});
const system = {
  name: "includeSystem",
  required: false,
  type: { kind: "scalar", of: "bool" },
  default: false,
  metadata: { "extern.cli": { flag: "include-system" } },
};
const list = {
  parameters: ["where", "sort", "limit", "select"]
    .map((name, i) => ({
      name,
      required: false,
      type: inline({
        $defs: defs,
        ...[
          ref("core.Filter"),
          { type: "array", items: ref("core.SortKey") },
          ref("model.integer"),
          ref("core.selector"),
        ][i],
      }),
    }))
    .concat(system),
  success: { kind: "sequence", element: inline({ $defs: defs, ...ref("core.ProjectedResource") }) },
};
const rows = [{ id: { id: "n" }, type: "note" }];
const mixed = [{ id: { id: "sys/x" }, type: "note" }, ...rows];
const authority = "urn:example:trusted:core";
export function* cases() {
  for (const mount of ["", "/v-bdp"]) {
    const path = mount + "/relocated/list/-/call";
    const installed = {
      mount,
      mode: "installed",
      authority,
      memberName: "list",
      id: "relocated/list",
      signature: list,
    };
    const intrinsic = { method: "GET", path: mount + "/-/list?limit=1" };
    yield {
      mount,
      name: "intrinsic",
      mode: "intrinsic",
      request: intrinsic,
      response: { status: 200, complete: true, body: rows },
      expected: "success",
    };
    for (const includeSystem of [false, true]) {
      yield {
        mount,
        includeSystem,
        name: "intrinsic " + includeSystem,
        mode: "intrinsic",
        request: { method: "GET", path: mount + "/-/list?limit=2&includeSystem=" + includeSystem },
        response: { status: 200, complete: true, body: includeSystem ? mixed : rows },
        expected: "success",
      };
    }
    for (const method of ["GET", "POST"]) {
      const request =
        method === "GET"
          ? { method, path: path + "?limit=1" }
          : { method, path, body: { arguments: { limit: 1 } } };
      const response = (value) => {
        const outcome = { kind: "success", value };
        return {
          status: 200,
          complete: true,
          ...(method === "POST"
            ? { body: { callId: "c7", cause: "c7", outcome } }
            : { headers: { "BDP-Call-Id": '"c7"', "BDP-Cause": '"c7"' }, body: outcome }),
        };
      };
      const good = { ...installed, request, response: response(rows), expected: "success" };
      yield { ...good, name: "moved" };
      for (const includeSystem of [false, true]) {
        yield {
          ...good,
          includeSystem,
          name: "moved " + includeSystem,
          request:
            method === "GET"
              ? { method, path: path + "?limit=2&includeSystem=" + includeSystem }
              : { method, path, body: { arguments: { limit: 2, includeSystem } } },
          response: response(includeSystem ? mixed : rows),
        };
      }
      yield {
        ...good,
        name: "wrong authority",
        authority: "urn:example:other",
        expected: "refused",
      };
      yield {
        ...good,
        name: "installed invalid item",
        response: response([{ id: { id: 7 }, type: "note" }]),
        expected: "uncertain",
      };
      // Model signature-binding: omitted required means true, even on a
      // defaulted parameter. Compare the declaration before sending arguments.
      for (const [index, parameter] of list.parameters.entries()) {
        const implicit = { ...parameter };
        delete implicit.required;
        for (const changed of [implicit, { ...parameter, required: true }]) {
          const mode = changed.required ? "explicit" : "implicit";
          yield {
            ...good,
            name: `${mode} required ${parameter.name}`,
            signature: { ...list, parameters: list.parameters.with(index, changed) },
            expected: "refused",
          };
        }
      }
      for (const [name, signature] of [
        ["parameters", { ...list, parameters: [] }],
        [
          "added limit default",
          {
            ...list,
            parameters: list.parameters.map((p) => (p.name === "limit" ? { ...p, default: 1 } : p)),
          },
        ],
        ["old signature", { ...list, parameters: list.parameters.slice(0, -1) }],
        [
          "wrong default",
          { ...list, parameters: list.parameters.with(-1, { ...system, default: true }) },
        ],
        [
          "wrong type",
          {
            ...list,
            parameters: list.parameters.with(-1, {
              ...system,
              type: { kind: "scalar", of: "string" },
            }),
          },
        ],
        ["opaque element", { ...list, success: { kind: "sequence", element: inline({}) } }],
        ["element", { ...list, success: { kind: "sequence", element: { kind: "any" } } }],
      ])
        yield { ...good, name, signature, expected: "refused" };
      // Generic Call does not require Core identity or a Core List signature.
      const generic = {
        ...good,
        mode: "generic",
        signature: {
          parameters: [list.parameters[2]],
          success: { kind: "sequence", element: item },
        },
      };
      yield { ...generic, name: "inline" };
      yield {
        ...generic,
        name: "invalid-item",
        response: response([{ id: { id: 7 }, type: "note" }]),
        expected: "uncertain",
      };
      for (const target of ["#/$defs/missing", "https://example.invalid/schema"]) {
        yield {
          ...generic,
          name: "unresolved " + target,
          signature: {
            ...generic.signature,
            success: { kind: "sequence", element: inline({ $ref: target }) },
          },
          expected: "refused",
        };
      }
      for (const [name, bad] of [
        ["scalar", response(1)],
        ["status", { ...response(rows), status: 201 }],
        ["cut", { ...response(rows), complete: false }],
      ])
        yield { ...good, name, response: bad, expected: "uncertain" };
    }
  }
}

// Every attempted application exchange, including fallback, must be reported.
// Discovery is outside this observation. Do not infer uncertainty from exit alone.
export function checkTrace(c, trace) {
  assert.deepEqual(trace.retrievals, []);
  assert.deepEqual(trace.requests, c.expected === "refused" ? [] : [c.request]);
  assert.equal(trace.outcome, c.expected);
  if (c.expected === "success") assert.deepEqual(trace.value, c.includeSystem ? mixed : rows);
  else assert.equal(trace.value, undefined);
  if (c.expected === "uncertain") assert.equal(trace.explicitUncertainty, true);
}

export const writeTarget = defs["core.unpinned__any"];
export const showTarget = defs["core.ref__any"];
export const localDefs = defs;
