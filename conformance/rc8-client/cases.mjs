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
const list = {
  parameters: ["where", "sort", "limit", "select"].map((name, i) => ({
    name,
    type: inline({
      $defs: defs,
      ...[
        ref("core.Filter"),
        { type: "array", items: ref("core.SortKey") },
        ref("model.integer"),
        ref("core.selector"),
      ][i],
    }),
  })),
  success: { kind: "sequence", element: inline({ $defs: defs, ...ref("core.ProjectedResource") }) },
};
const rows = [{ id: { id: "n" }, type: "note" }];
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
      for (const [name, signature] of [
        ["parameters", { ...list, parameters: [] }],
        [
          "required",
          {
            ...list,
            parameters: list.parameters.map((p) =>
              p.name === "where" ? { ...p, required: true } : p,
            ),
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
  if (c.expected === "success") assert.deepEqual(trace.value, rows);
  else assert.equal(trace.value, undefined);
  if (c.expected === "uncertain") assert.equal(trace.explicitUncertainty, true);
}

export const writeTarget = defs["core.unpinned__any"];
export const showTarget = defs["core.ref__any"];
export const localDefs = defs;
