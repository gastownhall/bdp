import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import Ajv from "ajv/dist/2020.js";
import addFormats from "ajv-formats";

const load = (name) =>
  JSON.parse(readFileSync(new URL(`../../specs/generated/combined/${name}.json`, import.meta.url)));
const op = load("operations")["memory/forget"];
const ajv = new Ajv({ strict: false });
addFormats(ajv);
ajv.addSchema(load("set1.schema"), "urn:bdp:forget");
const check = (role) => ajv.getSchema(`urn:bdp:forget${op[role]}`);
const key = { id: "m" };
test("installed forget accepts deletion guards and returns DeleteResult", () => {
  assert.equal(op.limits, "#/$defs/memory.forget.limits");
  assert.ok(check("limits")({ ifAffected: true, ifRevision: true, precondition: true }));
  assert.ok(
    check("arguments")({
      key,
      ifRevision: "head",
      cascade: true,
      ifAffected: "set",
      dryRun: false,
    }),
  );
  for (const rev of [null, "head"]) assert.ok(!check("arguments")({ key: { ...key, rev } }));
  assert.ok(!check("success")("tombstone"));
});

// One atomic step. A registered policy includes the dependent Comment.
function forget(store, args) {
  const { key, ifRevision, dryRun = false, cascade = false, ifAffected } = args;
  const target = Object.hasOwn(store.live, key.id) ? store.live[key.id] : undefined;
  if (target?.type !== "Memory" || "rev" in key) throw Error("invalid key");
  if (ifRevision !== undefined && target.rev !== ifRevision) throw Error("stale");
  const ids = [
    key.id,
    ...Object.keys(store.live).filter((id) => store.live[id].commentOn === key.id),
  ];
  if (ids.some((id) => !store.live[id].allowed)) throw Error("denied");
  const token = JSON.stringify(ids.map((id) => store.live[id].incarnation).sort());
  if (ifAffected !== undefined && token !== ifAffected) throw Error("changed");
  const cascadeRequired = ids.length > 1;
  if (dryRun)
    return { dryRun, cascadeRequired, affected: ids.map((id) => ({ id })), affectedToken: token };
  if (cascadeRequired && !cascade) throw Error("consent");
  const affected = ids.map((id) => {
    Reflect.deleteProperty(store.live, id);
    if (!store.versioned) return { id };
    const rev = `deleted-${id}`;
    store.tombstones[id] = rev;
    return { id, rev };
  });
  return { dryRun, cascadeRequired, affected };
}

for (const versioned of [true, false])
  test(`forget with dependent, versioned=${versioned}`, () => {
    const store = {
      versioned,
      tombstones: {},
      live: {
        m: { type: "Memory", allowed: true, incarnation: 1, ...(versioned ? { rev: "head" } : {}) },
        c: { type: "Comment", commentOn: "m", allowed: true, incarnation: 2 },
      },
    };
    const refuse = (args, reason) => {
      const before = structuredClone(store);
      assert.throws(() => forget(store, args), reason);
      assert.deepEqual(store, before);
    };
    const before = structuredClone(store);
    const preview = forget(store, { key, dryRun: true });
    assert.ok(check("success")(preview));
    assert.deepEqual(preview.affected, [key, { id: "c" }]);
    assert.equal(preview.cascadeRequired, true);
    assert.equal(preview.dryRun, true);
    assert.ok(preview.affectedToken);
    assert.deepEqual(store, before);
    refuse({ key }, /consent/);
    refuse({ key: { id: "c" }, cascade: true }, /invalid key/);
    if (versioned) refuse({ key, cascade: true, ifRevision: "old" }, /stale/);
    const commit = {
      key,
      cascade: true,
      ifAffected: preview.affectedToken,
      ...(versioned ? { ifRevision: "head" } : {}),
    };
    store.live.c.allowed = false;
    refuse(commit, /denied/);
    refuse({ key, dryRun: true }, /denied/);
    store.live.c.allowed = true;
    store.live.c.incarnation++;
    refuse(commit, /changed/);
    commit.ifAffected = forget(store, { key, dryRun: true }).affectedToken;
    const result = forget(store, commit);
    assert.ok(check("success")(result));
    assert.deepEqual(result, {
      dryRun: false,
      cascadeRequired: true,
      affected: versioned
        ? [
            { id: "m", rev: "deleted-m" },
            { id: "c", rev: "deleted-c" },
          ]
        : [key, { id: "c" }],
    });
    assert.deepEqual(store.live, {});
    assert.deepEqual(store.tombstones, versioned ? { m: "deleted-m", c: "deleted-c" } : {});
    refuse(commit, /invalid key/);
  });
