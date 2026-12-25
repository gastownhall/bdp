import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { isDeepStrictEqual } from "node:util";

const source = readFileSync(
  new URL("../../specs/src/packages/issue/rc7/issue.lumen.md", import.meta.url),
  "utf8",
);
const clock = 100;
const open = { status: "open", title: "work" };
const assigned = { ...open, assignee: "Alice" };
const lease = { ...assigned, leaseExpiresAt: 110, heartbeatAt: 90, leaseGrantedNode: "n" };
const fixture = (body) => ({
  head: 1,
  pins: [structuredClone(body)],
  neighbors: { child: "closed", blocker: "closed", inherited: "open" },
});
function publish(s, body) {
  if (!isDeepStrictEqual(s.pins.at(-1), body)) {
    s.pins.push(structuredClone(body));
    s.head++;
  }
}
function unchanged(s, action, expected) {
  const before = structuredClone(s);
  assert.deepEqual(action(), expected);
  assert.deepEqual(s, before);
}
function close(s, { revision, expectedStatus, domain = false, closedAt = clock } = {}) {
  if (revision !== undefined && revision !== s.head) return [412, "revision-mismatch"];
  if (expectedStatus !== undefined && s.pins.at(-1).status !== expectedStatus)
    return [412, "precondition-failed"];
  if (closedAt === null) return [400, "validation-failed"];
  if (s.neighbors.child === "open" || s.neighbors.blocker === "open")
    return domain
      ? [409, "failure", "not-closable"]
      : [409, "fault", "referential-integrity", "after-state-change"];
  publish(s, { ...s.pins.at(-1), status: "closed", closedAt });
  return 200;
}
test("an open child or direct blocker is distinct from an invalid result and a failed guard", () => {
  assert.match(source, /409 `referential-integrity`\s+Reply fault with retry `after-state-change`/);
  for (const neighbor of ["child", "blocker"]) {
    const s = fixture(open);
    unchanged(s, () => close(s, { revision: 0 }), [412, "revision-mismatch"]);
    unchanged(s, () => close(s, { expectedStatus: "closed" }), [412, "precondition-failed"]);
    unchanged(s, () => close(s, { closedAt: null }), [400, "validation-failed"]);
    s.neighbors[neighbor] = "open";
    for (const revision of [undefined, 1])
      unchanged(s, () => close(s, { revision }), [
        409,
        "fault",
        "referential-integrity",
        "after-state-change",
      ]);
    unchanged(s, () => close(s, { domain: true }), [409, "failure", "not-closable"]);
    s.neighbors[neighbor] = "closed";
    assert.equal(close(s, { revision: 1 }), 200);
    assert.deepEqual(s.pins, [open, { ...open, status: "closed", closedAt: clock }]);
  }
});
function restore(s, source, preview) {
  const { leaseExpiresAt, heartbeatAt, leaseGrantedNode, ...next } = source;
  if (s.pins.at(-1).leaseExpiresAt > clock) return "conflict";
  if (isDeepStrictEqual(s.pins.at(-1), next)) return "unchanged";
  if (!preview) publish(s, next);
  return "replace";
}
test("strip lease state before comparing, never clear a destination lease", () => {
  assert.match(source, /live destination lease\s+MUST conflict even when the assignees match/);
  for (const input of [
    lease,
    { ...lease, heartbeatAt: 99, leaseExpiresAt: 130 },
    { ...lease, leaseExpiresAt: 99 },
    open,
  ]) {
    const s = fixture({ ...open, title: "old" });
    unchanged(s, () => restore(s, input, true), "replace");
    assert.equal(restore(s, input, false), "replace");
    assert.deepEqual(s.pins[1], input.assignee ? assigned : open);
    for (const preview of [true, false]) {
      unchanged(s, () => restore(s, input, preview), "unchanged");
      for (const assignee of ["Alice", "Bob"]) {
        const active = fixture({ ...lease, assignee });
        unchanged(active, () => restore(active, input, preview), "conflict");
      }
    }
  }
});
function clear(s, guard, authorized) {
  const { assignee, leaseExpiresAt, heartbeatAt, leaseGrantedNode, ...body } = s.pins.at(-1);
  if (guard) {
    if (!authorized) return "denied";
    if (assignee !== guard.assignee || leaseExpiresAt !== undefined || guard.rev !== s.head)
      return "stale";
  } else if (leaseExpiresAt === undefined || leaseExpiresAt > clock) return "keep";
  publish(s, body);
  return "cleared";
}
test("reclaim needs expiry, administrative recovery needs authorization and a current guard", () => {
  assert.match(source, /reclaims only actual expired leases/);
  for (const restored of [true, false]) {
    const s = fixture(restored ? open : assigned);
    if (restored) restore(s, lease, false);
    const guard = { assignee: "Alice", rev: s.head };
    unchanged(s, () => clear(s), "keep");
    unchanged(s, () => clear(s, guard, false), "denied");
    for (const next of [{ ...assigned, assignee: "Bob" }, lease]) {
      const concurrent = structuredClone(s);
      publish(concurrent, next);
      unchanged(concurrent, () => clear(concurrent, guard, true), "stale");
    }
    const eligible = (matches, ready) => matches && ready && s.pins.at(-1).assignee === undefined;
    assert.equal(eligible(true, true), false);
    assert.equal(clear(s, guard, true), "cleared");
    assert.deepEqual(s.pins.at(-1), open);
    assert.deepEqual(s.pins.at(-2), assigned);
    assert.equal(eligible(true, true), true);
    assert.equal(eligible(true, false), false);
    assert.equal(eligible(false, true), false);
  }
  const live = fixture(lease);
  unchanged(live, () => clear(live), "keep");
  const expired = fixture({ ...lease, leaseExpiresAt: 99 });
  assert.equal(clear(expired), "cleared");
  assert.deepEqual(expired.pins.at(-1), open);
});
