import assert from "node:assert/strict";

// Fixed discovery slices. The List Call offers a permission the intrinsic
// cannot preserve for that binding. Direct Show is equivalent when compatible.
export const core = "urn:example:trusted:core";
export function* rootReads() {
  const show = { authority: core, memberName: "show", id: "moved/s" };
  const list = { authority: core, memberName: "list", id: "moved/l" };
  for (const mount of ["", "/v-bdp"]) {
    const inventory = `${mount}/-/operations?bdp-page-size=1`;
    const origin = "https://scope.example";
    const resume = `${mount}/-/pages/opaque`;
    const direct = `${mount}/n?revision=r7`;
    const intrinsic = `${mount}/-/list?limit=1`;
    const call = `${mount}/moved/l/-/call?limit=1`;
    for (const command of ["show", "list"]) {
      const member = command === "show" ? show : list;
      const other = command === "show" ? list : show;
      const fallback = command === "show" ? direct : intrinsic;
      const bound = command === "show" ? direct : call;
      const duplicate = { ...member, id: "another", compatible: false };
      for (const [name, pages, route, status = 200] of [
        ["empty", [[]], fallback],
        ["sibling alone", [[other]], fallback],
        ["member alone", [[member]], bound],
        ["other authority", [[{ ...member, authority: "urn:example:other" }]], fallback],
        ["last match", [[other], [member]], bound],
        ["late ambiguity", [[member], [duplicate]], null],
        ["incompatible", [[duplicate]], null],
        ["denied", ["denied"], null],
        ["broken continuation", [[other], "malformed"], null],
        ["intrinsic denied", [[]], null],
        ["unsupported intrinsic", [[other]], null],
        ["first request fails", [[member]], bound, 403],
      ]) {
        const discovery = pages.map((items, i) => ({
          path: i ? resume : inventory,
          items,
          next: i + 1 < pages.length ? origin + resume : null,
        }));
        const events = discovery.map(({ path }) => ({ method: "GET", path }));
        if (route) events.push({ method: "GET", path: route, status });
        yield {
          name,
          mount,
          command,
          origin,
          discovery,
          intrinsicAllowed: name !== "intrinsic denied",
          equivalent: name !== "unsupported intrinsic",
          expected: { events, outcome: !route ? "refused" : status === 200 ? "success" : "failed" },
        };
      }
    }
  }
}

export function checkRoute(fixture, trace) {
  assert.deepEqual(trace, fixture.expected);
}

// Compare JSON numbers before any binary64 conversion can be serialized.
// BigInt is internal only. JSON strings can never equal these numbers.
export const point =
  '{"id":{"id":"n","rev":"r7"},"type":"note","body":{"values":[9007199254740992,9007199254740993,{"large":900719925474099312345,"negative":-900719925474099312345}]}}';
function exact(text) {
  assert.equal(typeof text, "string");
  return JSON.parse(text, (_, value, context) => {
    if (typeof value !== "number") return value;
    const [mantissa, exponent = "0"] = context.source.split(/[eE]/);
    const [whole, fraction = ""] = mantissa.split(".");
    const digits = whole + fraction;
    if (BigInt(digits) === 0n) return [0n, 0n];
    const significant = digits.replace(/0+$/, "");
    const power =
      BigInt(exponent) - BigInt(fraction.length) + BigInt(digits.length - significant.length);
    return [BigInt(significant || "0"), power];
  });
}

export function checkNumbers(command, direct, result) {
  assert.ok(command === "show" || command === "list");
  const expected = exact(command === "show" ? point : `[${point}]`);
  assert.deepEqual(exact(direct), expected);
  if (result.outcome === "unsupported") {
    assert.equal(result.reason, "numeric precision");
    assert.equal(result.stdout, "");
    return "unsupported";
  }
  assert.equal(result.outcome, "success");
  assert.deepEqual(exact(result.stdout), expected);
  return "preserved";
}
