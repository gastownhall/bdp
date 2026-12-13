// Core 0.2.3 writes: create, put, patch, the three write guards, and
// concurrent writes on one revision.
import { randomUUID } from "node:crypto";
import { HarnessError, Violation, applicableIf, requireThat } from "./errors.mjs";
import * as shape from "./contract.mjs";

export const W = ["core.discovery", "core.discovery.writes", "core.discovery.versioned"];
const BAD_BODY = ["malformed-request", "invalid-parameter", "validation-failed"];
const esc = (k) => k.replaceAll("~", "~0").replaceAll("/", "~1");

// A number's exact decimal value, from its JSON text: "1.0", "1e0" and "1" are one value.
function exactDecimal(text) {
  const m = /^(-?)(\d+)(?:\.(\d+))?(?:[eE]([+-]?\d+))?$/.exec(text);
  if (!m) return undefined;
  let digits = (m[2] + (m[3] ?? "")).replace(/^0+/, "");
  let exp = Number(m[4] ?? 0) - (m[3] ?? "").length;
  if (digits === "") return "0";
  while (digits.endsWith("0")) {
    digits = digits.slice(0, -1);
    exp += 1;
  }
  return `${m[1]}${digits}e${exp}`;
}

// The JSON text of one metadata member of a representation, read from the response bytes:
// JSON.parse alone would round an integer beyond 2^53 before it could be compared.
function metadataSource(text, member) {
  let source;
  JSON.parse(text, (key, value, context) => {
    if (key === member && typeof value !== "object") source = context?.source;
    return value;
  });
  return source;
}

// Serializes a JSON value with every object's members in reverse order and spaced out: the same
// JSON value as JSON.stringify(value), different bytes.
function reordered(value) {
  if (Array.isArray(value)) return `[ ${value.map(reordered).join(" , ")} ]`;
  if (value !== null && typeof value === "object")
    return `{ ${Object.keys(value)
      .reverse()
      .map((k) => `${JSON.stringify(k)} : ${reordered(value[k])}`)
      .join(" , ")} }`;
  return JSON.stringify(value);
}

const JSON_BODY = { "Content-Type": "application/json" };
const EXACT = "bdp-conformance-exact";

// The current rev must still be `rev`: a refused write changes nothing.
export async function unchanged(ctx, id, rev, what) {
  const r = await ctx.get(id);
  const rep = ctx.json(r, 200, `get after the refused ${what}`);
  requireThat(rep.id.rev === rev, `The refused ${what} changed the resource`);
  return rep;
}

async function noneWithText(ctx, text, what) {
  const found = await ctx.enumerate([ctx.eq(["body", ctx.subject.textField], text)]);
  requireThat(found.length === 0, `The refused ${what} created a resource`);
}

export const writeObligations = [
  {
    id: "core.create.server-id",
    needs: W,
    title: "create without requestedId allocates an id: 201, Location, a pinned ref",
    cites: [
      "core.lumen.md#create create (201, pinned ref, URL in Location)",
      "core.lumen.md#create create openapi (201 + Location)",
      "core.lumen.md#RevisionModel RevisionModel (write refs pinned)",
      "core.lumen.md#CreateCaps CreateCaps.serverAllocatesId",
      "core.lumen.md#D.6 D.6 ETag",
    ],
    run: async (ctx) => {
      applicableIf(ctx.caps.core.create.serverAllocatesId, "CreateCaps.serverAllocatesId is false");
      const body = ctx.body(ctx.text("server-id"));
      const r = await ctx.createRaw(ctx.writeBody(body));
      const created = ctx.json(r, 201, "create without requestedId");
      shape.ref(created, { pinned: true, what: "create result" });
      ctx.created.add(created.id);
      const location = r.headers.location;
      requireThat(typeof location === "string", "create must name the new resource in Location");
      let url;
      try {
        url = new URL(location);
      } catch {
        throw new Violation("Location is not an absolute URL");
      }
      const g = await ctx.request("GET", url.href);
      const rep = ctx.json(g, 200, "get of the Location");
      shape.resource(rep);
      requireThat(
        rep.id.id === created.id && rep.id.rev === created.rev,
        "Location does not resolve to the created revision",
      );
      requireThat(
        ctx.sameAuthored(rep.body, body),
        "The created body differs from the body written",
      );
      requireThat(
        g.headers.etag === `"${created.rev}"`,
        "A get must carry the rev as a strong ETag",
      );
    },
  },
  {
    id: "core.create.requested-id",
    needs: W,
    title: "create honors requestedId (exact, prefix) and refuses a taken id with identity-taken",
    cites: [
      "core.lumen.md#RequestedId RequestedId",
      "core.lumen.md#create create (identity-taken; an unsupported arm declines 400 invalid-parameter)",
      "core.lumen.md#CreateCaps CreateCaps.clientProposedId",
      "core.lumen.md#D.8 D.8 409",
    ],
    run: async (ctx) => {
      applicableIf(ctx.caps.core.create.clientProposedId, "CreateCaps.clientProposedId is false");
      let honored = 0;
      const id = ctx.fresh("exact");
      const body = ctx.body(ctx.text("exact"));
      const r = await ctx.createRaw(
        ctx.writeBody(body, { requestedId: { kind: "exact", value: id } }),
      );
      if (r.status === 400) ctx.fault(r, 400, "invalid-parameter", "unsupported exact arm");
      else {
        const created = ctx.json(r, 201, "create with requestedId exact");
        shape.ref(created, { pinned: true });
        requireThat(created.id === id, `requestedId exact \`${id}\` was given another id`);
        ctx.created.add(id);
        honored++;
        const again = await ctx.createRaw(
          ctx.writeBody(ctx.body(ctx.text("exact-again")), {
            requestedId: { kind: "exact", value: id },
          }),
        );
        ctx.fault(again, 409, "identity-taken", "create at a taken id");
        const rep = await unchanged(ctx, id, created.rev, "create at a taken id");
        requireThat(ctx.sameAuthored(rep.body, body), "create at a taken id changed the occupant");
      }
      const prefix = ctx.fresh("prefix");
      const p = await ctx.createRaw(
        ctx.writeBody(ctx.body(ctx.text("prefix")), {
          requestedId: { kind: "prefix", value: prefix },
        }),
      );
      if (p.status === 400) ctx.fault(p, 400, "invalid-parameter", "unsupported prefix arm");
      else {
        const created = ctx.json(p, 201, "create with requestedId prefix");
        shape.ref(created, { pinned: true });
        ctx.created.add(created.id);
        requireThat(
          created.id.startsWith(prefix) && created.id !== prefix,
          `requestedId prefix \`${prefix}\` minted an id that is not a leaf under it`,
        );
        honored++;
      }
      requireThat(
        honored > 0,
        "clientProposedId is advertised but neither requestedId arm is honored",
      );
    },
  },
  {
    id: "core.create.closed",
    needs: W,
    title:
      "create input is closed: undeclared and service-set members are refused 400 invalid-parameter",
    cites: [
      "core.lumen.md#create create (input is closed)",
      "core.lumen.md#rep rep, access modes (non-settable members refused on create, 400 invalid-parameter)",
      "core.lumen.md#rep rep (retired refused on create)",
      "core.lumen.md#WriteBody WriteBody",
    ],
    run: async (ctx) => {
      const text = ctx.text("closed");
      const body = ctx.body(text);
      const cases = [
        ["an undeclared envelope member", ctx.writeBody(body, { conformanceUndeclared: 1 })],
        ["a bare id", ctx.writeBody(body, { id: { id: ctx.fresh("forged") } })],
        [
          "provenance",
          ctx.writeBody(body, {
            provenance: {
              principals: [],
              inception: "create",
              committedAt: "2000-01-01T00:00:00Z",
            },
          }),
        ],
        ["createdAt", ctx.writeBody(body, { createdAt: "2000-01-01T00:00:00Z" })],
        ["storageClass", ctx.writeBody(body, { storageClass: "durable" })],
        ["retired", ctx.writeBody(body, { retired: false })],
      ];
      for (const pointer of [...ctx.subject.readonlyPointers, ...ctx.subject.computedPointers]) {
        const key = pointer.split("/").slice(2).join("/");
        cases.push([
          `the non-settable body property ${pointer}`,
          ctx.writeBody({ ...body, [key]: "conformance-forged" }),
        ]);
      }
      for (const [what, wb] of cases) {
        ctx.fault(await ctx.createRaw(wb), 400, "invalid-parameter", `create carrying ${what}`);
      }
      await noneWithText(ctx, text, "create");
    },
  },
  {
    id: "core.create.idempotency",
    needs: W,
    title:
      "Idempotency-Key replays the original create; a reused key never makes a second resource",
    cites: [
      "core.lumen.md#create create (IDEMPOTENT CREATE)",
      "core.lumen.md#CreateCaps CreateCaps.idempotencyKey",
      "core.lumen.md#IdempotencyKey IdempotencyKey",
      "core.lumen.md#D.5 D.5 Idempotency-Key",
    ],
    run: async (ctx) => {
      applicableIf(ctx.caps.core.create.idempotencyKey, "CreateCaps.idempotencyKey is false");
      const key = `conf-${randomUUID()}`;
      const text = ctx.text("idempotent");
      const exact = !ctx.caps.core.create.serverAllocatesId
        ? { requestedId: { kind: "exact", value: ctx.fresh("idempotent") } }
        : {};
      const wb = ctx.writeBody(ctx.body(text), exact);
      const first = ctx.json(
        await ctx.createRaw(wb, { "Idempotency-Key": key }),
        201,
        "first keyed create",
      );
      shape.ref(first, { pinned: true });
      ctx.created.add(first.id);
      const replay = await ctx.createRaw(wb, { "Idempotency-Key": key });
      const again = ctx.json(replay, [200, 201], "replayed keyed create");
      requireThat(
        again.id === first.id && again.rev === first.rev,
        "A replayed Idempotency-Key did not return the original result",
      );
      const found = await ctx.enumerate([ctx.eq(["body", ctx.subject.textField], text)]);
      requireThat(found.length === 1, `A replayed Idempotency-Key left ${found.length} resources`);
      // The same key with a different request: no second resource, and the
      // original stands (returned again, or refused 400).
      const other = ctx.text("idempotent-mismatch");
      const mismatch = await ctx.createRaw(ctx.writeBody(ctx.body(other), exact), {
        "Idempotency-Key": key,
      });
      if (mismatch.status === 400) ctx.fault(mismatch, 400, BAD_BODY, "mismatched Idempotency-Key");
      else {
        const m = ctx.json(mismatch, [200, 201], "mismatched Idempotency-Key");
        requireThat(
          m.id === first.id && m.rev === first.rev,
          "A mismatched Idempotency-Key produced a different result",
        );
      }
      await noneWithText(ctx, other, "mismatched Idempotency-Key");
      const rep = await unchanged(ctx, first.id, first.rev, "mismatched Idempotency-Key");
      requireThat(
        rep.body[ctx.subject.textField] === text,
        "A mismatched Idempotency-Key changed the original",
      );
    },
  },
  {
    id: "core.put.replace",
    needs: W,
    title: "put replaces state wholesale and mints a new revision",
    cites: [
      "core.lumen.md#put put (returns the new pinned ref)",
      "core.lumen.md#put put (full-state write, not a merge)",
      "core.lumen.md#put put openapi (200 ResourceRef)",
    ],
    run: async (ctx) => {
      const field = ctx.subject.optionalField;
      if (!field || !Object.hasOwn(ctx.subject.body, field))
        throw new HarnessError("The subject names no optionalField present in its body");
      const created = await ctx.create("replace", ctx.body(ctx.text("replace")));
      const next = ctx.body(ctx.text("replaced"));
      delete next[field];
      const result = ctx.okRef(await ctx.put(created.id, ctx.writeBody(next)), "put");
      requireThat(result.id === created.id, "put returned another id");
      requireThat(result.rev !== created.rev, "A changing put did not mint a new revision");
      const { rep } = await ctx.read(created.id);
      requireThat(rep.id.rev === result.rev, "get does not show the put revision");
      requireThat(
        !Object.hasOwn(rep.body, field),
        `put merged: \`${field}\`, absent from the put body, survived`,
      );
      requireThat(ctx.sameAuthored(rep.body, next), "The body after put differs from the body put");
    },
  },
  {
    id: "core.put.create",
    needs: W,
    title: "put at an unused id creates the resource, and answers 200: 201 is create's",
    cites: [
      "core.lumen.md#put put (create-or-replace)",
      "core.lumen.md#delete delete (put declares no 404: put creates)",
      "core.lumen.md#Provenance Provenance.inception",
      "core.lumen.md#put put openapi (success 200 ResourceRef)",
      "core.lumen.md#D.8 (200 put success; 201 is create's alone)",
    ],
    run: async (ctx) => {
      const id = ctx.fresh("put-create");
      const body = ctx.body(ctx.text("put-create"));
      const r = await ctx.put(id, ctx.writeBody(body));
      const result = ctx.json(r, 200, "put at an unused id");
      shape.ref(result, { pinned: true });
      ctx.created.add(id);
      requireThat(result.id === id, "put at an unused id returned another id");
      const { rep } = await ctx.read(id);
      requireThat(ctx.sameAuthored(rep.body, body), "The created body differs from the body put");
      requireThat(
        rep.provenance?.inception === "create" && rep.provenance.previousRevision === undefined,
        "A put-created first revision must record inception create and no previousRevision",
      );
    },
  },
  {
    id: "core.put.closed",
    needs: W,
    title: "put refuses undeclared envelope members and requestedId, 400 invalid-parameter",
    cites: [
      "core.lumen.md#put put (input is closed; requestedId refused 400 invalid-parameter)",
      "core.lumen.md#WriteBody WriteBody",
    ],
    run: async (ctx) => {
      const created = await ctx.create("put-closed", ctx.body(ctx.text("put-closed")));
      const changed = ctx.body(ctx.text("put-closed-changed"));
      ctx.fault(
        await ctx.put(created.id, ctx.writeBody(changed, { conformanceUndeclared: 1 })),
        400,
        "invalid-parameter",
        "put with an undeclared member",
      );
      await unchanged(ctx, created.id, created.rev, "put with an undeclared member");
      ctx.fault(
        await ctx.put(
          created.id,
          ctx.writeBody(changed, { requestedId: { kind: "exact", value: created.id } }),
        ),
        400,
        "invalid-parameter",
        "put with requestedId",
      );
      await unchanged(ctx, created.id, created.rev, "put with requestedId");
    },
  },
  {
    id: "core.put.round-trip",
    needs: W,
    title:
      "get → put of a whole representation is safe: service-set members are ignored and nothing changes",
    cites: [
      "core.lumen.md#rep rep, access modes (non-settable members on put are IGNORED)",
      "core.lumen.md#put put (a no-change put keeps the revision)",
      "core.lumen.md#Rev Rev (no state change, no revision)",
      "core.lumen.md#rep rep (retired ignored on put)",
    ],
    run: async (ctx) => {
      const created = await ctx.create("round-trip", ctx.body(ctx.text("round-trip")));
      const { rep } = await ctx.read(created.id);
      const rt = structuredClone(rep);
      rt.retired = false;
      if (rt.provenance) rt.provenance = { ...rt.provenance, committedAt: "2000-01-01T00:00:00Z" };
      rt.createdAt = "2000-01-01T00:00:00Z";
      for (const pointer of [...ctx.subject.readonlyPointers, ...ctx.subject.computedPointers]) {
        rt.body[pointer.split("/").slice(2).join("/")] = "conformance-ignored";
      }
      const result = ctx.okRef(await ctx.put(created.id, rt), "round-trip put");
      requireThat(
        result.rev === created.rev,
        "A put that changes no authored state minted a new revision",
      );
      const { rep: after } = await ctx.read(created.id);
      requireThat(after.id.rev === created.rev, "The round-trip put changed the revision");
      requireThat(after.createdAt === rep.createdAt, "put stored a caller-supplied createdAt");
      requireThat(
        after.provenance?.committedAt === rep.provenance?.committedAt,
        "put stored a caller-supplied committedAt",
      );
      for (const pointer of [...ctx.subject.readonlyPointers, ...ctx.subject.computedPointers]) {
        requireThat(
          after.body[pointer.split("/").slice(2).join("/")] !== "conformance-ignored",
          `put stored a value for the non-settable ${pointer}`,
        );
      }
    },
  },
  {
    id: "core.write.reserved-roots",
    needs: W,
    title:
      "A write under a reserved root nothing sanctions (sys/packages/, bdp/, and sys/aliases/ without aliases) is refused 400 invalid-parameter: put, patch, delete, and create with a requestedId of either arm",
    cites: [
      "core.lumen.md#PathString PathString (WRITES UNDER A RESERVED ROOT ARE REFUSED BY DEFAULT: invalid-parameter unless the owning resource sanctions the verb; a create's requestedId, either arm, is covered; nothing under /sys/packages/ is sanctioned; sys/aliases/ only while the scope advertises aliases)",
      "core.lumen.md#Alias Alias",
    ],
    run: async (ctx) => {
      // Names that plainly belong to this run, so a scope that wrongly accepts one is left with
      // nothing it cannot tell apart; and what it accepted is deleted again.
      const token = ctx.fresh("reserved").replaceAll("/", "-");
      const accepted = [];
      const refused = async (r, id, what) => {
        if (r.status >= 200 && r.status < 300) {
          let created;
          try {
            created = JSON.parse(r.text)?.id;
          } catch {
            created = undefined;
          }
          accepted.push(typeof created === "string" ? created : id);
        }
        ctx.fault(r, 400, "invalid-parameter", what);
      };
      const body = ctx.writeBody(ctx.body(ctx.text("reserved")));
      const probes = [
        [`sys/packages/${token}/member`, "put under sys/packages/, which nothing sanctions"],
        [`bdp/${token}`, "put under bdp/"],
      ];
      if (ctx.caps.scope.aliases === undefined)
        probes.push([`sys/aliases/${token}`, "put under sys/aliases/ on a scope without aliases"]);
      try {
        for (const [id, what] of probes) await refused(await ctx.put(id, body), id, what);
        // patch and delete are writes too: refused for the root, whether or not anything is there.
        const id = `sys/packages/${token}/member`;
        await refused(
          await ctx.patch(id, [{ op: "add", path: "/body/conformance", value: 1 }]),
          id,
          "patch under sys/packages/",
        );
        ctx.fault(await ctx.delete(id), 400, "invalid-parameter", "delete under sys/packages/");
        // A create's requestedId under a reserved root is covered either arm; a scope that does not
        // offer an arm declines it 400 invalid-parameter too (core.lumen.md#create).
        if (ctx.caps.core.create.clientProposedId)
          for (const [kind, value] of [
            ["exact", `sys/packages/${token}/created`],
            ["prefix", `sys/packages/${token}/`],
          ])
            await refused(
              await ctx.createRaw(
                ctx.writeBody(ctx.body(ctx.text("reserved")), { requestedId: { kind, value } }),
              ),
              value,
              `create with a ${kind} requestedId under sys/packages/`,
            );
      } finally {
        for (const id of accepted) await ctx.delete(id).catch(() => undefined);
      }
    },
  },
  {
    id: "core.put.exact-scalars",
    needs: W,
    title:
      "A metadata scalar comes back exactly as written (integers at and beyond 2^53, a long decimal, text that normalization or re-encoding would change), or the write is refused 400 validation-failed and changes nothing",
    cites: [
      "core.lumen.md#rep rep (ROUND-TRIP FIDELITY: a stored body or metadata value is returned unaltered, an integer's exact magnitude, a string's exact text; a value the scope cannot preserve is refused 400 validation-failed)",
      "core.lumen.md#integer integer (no protocol-imposed magnitude bound; i64 is a mapping hint)",
      "core.lumen.md#Metadata Metadata",
    ],
    run: async (ctx) => {
      const created = await ctx.create("exact", ctx.body(ctx.text("exact")));
      let rev = created.rev;
      const values = [
        ["the largest exact double integer", "9007199254740991"],
        ["the smallest integer a double cannot hold, 2^53 + 1", "9007199254740993"],
        ["a 30-digit negative integer", "-123456789012345678901234567890"],
        ["a 36-digit decimal", "3.14159265358979323846264338327950288"],
        ["a decomposed accent", JSON.stringify("é and é")],
        ["an astral character", JSON.stringify("\u{1F600} \u{10FFFF}")],
        ["escapes and separators", JSON.stringify('tab\tquote"back\\slash  ')],
      ];
      const head = JSON.stringify(ctx.writeBody(ctx.body(ctx.text("exact")))).slice(0, -1);
      for (const [what, literal] of values) {
        const raw = `${head},"metadata":{"${EXACT}":${literal}}}`;
        const r = await ctx.put(created.id, raw, { headers: JSON_BODY });
        if (r.status === 400) {
          ctx.fault(r, 400, "validation-failed", `put of ${what} the scope cannot store exactly`);
          await unchanged(ctx, created.id, rev, `put of ${what}`);
          continue;
        }
        rev = ctx.okRef(r, `put of ${what}`).rev;
        // The member's own JSON text is compared: a parse into doubles would hide a rounding.
        const g = await ctx.get(created.id);
        requireThat(g.status === 200, `get after the put of ${what} answered ${g.status}`);
        const got = metadataSource(g.text, EXACT);
        requireThat(got !== undefined, `The put of ${what} lost the metadata member`);
        const number = exactDecimal(literal);
        requireThat(
          number === undefined
            ? JSON.parse(got) === JSON.parse(literal)
            : exactDecimal(got) === number,
          `The put of ${what} came back altered: sent ${literal}, read ${got}`,
        );
      }
    },
  },
  {
    id: "core.filter.eq-large-integer",
    // Filtering on an exact integer presupposes the scope stores it exactly, which exact-scalars
    // checks; a scope that rounds on store fails there, not here.
    needs: [...W, "core.put.exact-scalars"],
    title:
      "An eq filter against a body integer beyond 2^53 matches that exact integer, not its neighbor 2^53",
    cites: [
      "core.lumen.md#integer integer (no protocol-imposed magnitude bound; an arbitrary-magnitude integer occurs only inside body or in a filter/eq against a body member)",
      "core.lumen.md#rep rep (ROUND-TRIP FIDELITY: an integer's exact magnitude; a value the scope cannot preserve is refused 400 validation-failed)",
      "core.lumen.md#listCondition listCondition (compare eq)",
    ],
    run: async (ctx) => {
      const field = ctx.subject.integerField;
      applicableIf(
        field !== undefined,
        "The subject names no body field that holds an integer (integerField)",
      );
      // 2^53 + 1 rounds to 2^53 as a double, so a scope or filter that rounds either value
      // cannot tell these two resources apart.
      const beyond = 9007199254740993n;
      const neighbor = 9007199254740992;
      const ids = {};
      for (const [name, value] of [
        ["eq-beyond", beyond],
        ["eq-neighbor", neighbor],
      ]) {
        const created = await ctx.create(name, ctx.body(ctx.text(name)));
        const r = await ctx.put(
          created.id,
          ctx.writeBody(ctx.body(ctx.text(name), { [field]: value })),
        );
        if (r.status === 400) {
          ctx.fault(r, 400, "validation-failed", `put of ${value} the scope cannot store exactly`);
          await unchanged(ctx, created.id, created.rev, `put of ${value}`);
          applicableIf(false, `The scope refuses ${value} in ${field}, so it never filters on it`);
        }
        ctx.okRef(r, `put of ${value} in ${field}`);
        ids[name] = created.id;
      }
      for (const [value, want, not] of [
        [beyond, ids["eq-beyond"], ids["eq-neighbor"]],
        [neighbor, ids["eq-neighbor"], ids["eq-beyond"]],
      ]) {
        const found = (await ctx.enumerate([ctx.eq(["body", field], value)])).map((x) => x.id.id);
        requireThat(found.includes(want), `An eq filter on ${field} = ${value} missed ${want}`);
        requireThat(!found.includes(not), `An eq filter on ${field} = ${value} matched ${not}`);
      }
    },
  },
  {
    id: "core.put.no-change-json-equality",
    needs: W,
    title:
      "A put whose representation is the current one as a JSON value, with members reordered, whitespace added and numbers re-encoded, keeps the revision",
    cites: [
      "core.lumen.md#put put (a write equal AS A JSON VALUE to the current representation changes no state: member order, whitespace and number encoding do not count; it mints no revision and no event)",
    ],
    run: async (ctx) => {
      const metadata = { [`${EXACT}-n`]: 1, [`${EXACT}-o`]: { x: 100, y: "s" } };
      const text = ctx.text("no-change-json");
      const created = await ctx.create("no-change-json", ctx.body(text));
      const set = ctx.okRef(
        await ctx.put(created.id, ctx.writeBody(ctx.body(text), { metadata })),
        "put with metadata",
      );
      const { rep } = await ctx.read(created.id);
      const write = ctx.writeBody(rep.body);
      const raw = reordered(write).replace(
        /\}\s*$/,
        `, "metadata" : { "${EXACT}-o" : { "y" : "s" , "x" : 1E2 } , "${EXACT}-n" : 1.0 } }`,
      );
      const r = ctx.okRef(
        await ctx.put(created.id, raw, { headers: JSON_BODY }),
        "a put equal as a JSON value",
      );
      requireThat(
        r.rev === set.rev,
        "A put equal to the current representation as a JSON value minted a revision",
      );
      const { rep: after } = await ctx.read(created.id);
      requireThat(after.id.rev === set.rev, "A put equal as a JSON value changed the revision");
    },
  },
  {
    id: "core.patch.apply",
    needs: W,
    title: "patch applies a root-addressed JSON Patch and mints a new revision",
    cites: ["core.lumen.md#patch patch", "core.lumen.md#JsonPatchOp JsonPatchOp, JsonPatch"],
    run: async (ctx) => {
      const body = ctx.body(ctx.text("patch"));
      const created = await ctx.create("patch", body);
      const text = ctx.text("patched");
      const result = ctx.okRef(
        await ctx.patch(created.id, [
          { op: "replace", path: `/body/${esc(ctx.subject.textField)}`, value: text },
        ]),
        "patch",
      );
      requireThat(result.rev !== created.rev, "A changing patch did not mint a new revision");
      const { rep } = await ctx.read(created.id);
      requireThat(rep.id.rev === result.rev, "get does not show the patched revision");
      requireThat(
        ctx.sameAuthored(rep.body, { ...body, [ctx.subject.textField]: text }),
        "The patched body is not the body with the one replaced field",
      );
    },
  },
  {
    id: "core.patch.media-type",
    needs: W,
    title:
      "patch takes only application/json-patch+json; any other or a missing Content-Type is 415",
    cites: [
      "core.lumen.md#D.7 D.7 (REQUIRED means PRESENT-OR-FAULT)",
      "core.lumen.md#D.8 D.8 415",
      "core.lumen.md#patch patch openapi (415)",
    ],
    run: async (ctx) => {
      const created = await ctx.create("patch-type", ctx.body(ctx.text("patch-type")));
      const ops = [
        {
          op: "replace",
          path: `/body/${esc(ctx.subject.textField)}`,
          value: ctx.text("patch-type-applied"),
        },
      ];
      const merge = { body: { [ctx.subject.textField]: ctx.text("merge-applied") } };
      for (const [contentType, doc] of [
        ["application/json", ops],
        ["application/merge-patch+json", merge],
        [null, merge],
      ]) {
        const what = contentType ? `patch sent as ${contentType}` : "patch with no Content-Type";
        ctx.fault(await ctx.patch(created.id, doc, { contentType }), 415, undefined, what);
        await unchanged(ctx, created.id, created.rev, what);
      }
    },
  },
  {
    id: "core.patch.read-only",
    needs: W,
    title:
      "patch faults on the envelope, the root, and readonly/computed properties, for any op and any from, and on any patch whose result would add, change or remove one",
    cites: [
      "core.lumen.md#patch patch (the immutable envelope and computed/readonly are read-only)",
      "core.lumen.md#patch patch (ANY operation, and the from of move/copy, faults)",
      "core.lumen.md#rep rep (retired read-only to patch)",
      "core.lumen.md#D.8 D.8 400",
      "core.lumen.md#patch patch (#593: the protection is on the resulting representation; an ancestor replaced or removed, or a move or copy that lands one, faults 400 invalid-parameter)",
    ],
    run: async (ctx) => {
      const created = await ctx.create("patch-read-only", ctx.body(ctx.text("patch-read-only")));
      const { rep } = await ctx.read(created.id);
      const cases = [];
      for (const member of ["id", "provenance", "createdAt", "storageClass", "retired"]) {
        const value = member === "retired" ? true : (rep[member] ?? "x");
        cases.push([
          `replace /${member}`,
          [{ op: Object.hasOwn(rep, member) ? "replace" : "add", path: `/${member}`, value }],
        ]);
      }
      cases.push([
        "replace of the root",
        [{ op: "replace", path: "", value: { type: rep.type, body: rep.body } }],
      ]);
      cases.push([
        "copy from /provenance",
        [{ op: "copy", from: "/provenance", path: `/body/${esc(ctx.subject.textField)}` }],
      ]);
      cases.push([
        "move from /createdAt",
        [{ op: "move", from: "/createdAt", path: `/body/${esc(ctx.subject.textField)}` }],
      ]);
      for (const pointer of [...ctx.subject.readonlyPointers, ...ctx.subject.computedPointers]) {
        cases.push([
          `replace ${pointer}`,
          [{ op: "add", path: pointer, value: "conformance-forged" }],
        ]);
        // #593: no operation names the member, but the representation the patch would produce adds, changes or drops it.
        const parts = pointer.slice(1).split("/");
        for (let depth = parts.length - 1; depth >= 1; depth--) {
          const ancestor = `/${parts.slice(0, depth).join("/")}`;
          const forged = structuredClone(rep);
          let at = forged;
          for (const part of parts.slice(0, -1))
            at = at[part.replaceAll("~1", "/").replaceAll("~0", "~")] ??= {};
          at[parts.at(-1).replaceAll("~1", "/").replaceAll("~0", "~")] = "conformance-forged";
          let value = forged;
          for (const part of parts.slice(0, depth))
            value = value[part.replaceAll("~1", "/").replaceAll("~0", "~")];
          cases.push([
            `replace of ${ancestor}, the ancestor of ${pointer}, carrying a forged value of it`,
            [{ op: "replace", path: ancestor, value }],
          ]);
          if (ancestor !== "/body")
            cases.push([
              `remove of ${ancestor}, the ancestor of ${pointer}`,
              [{ op: "remove", path: ancestor }],
            ]);
        }
      }
      for (const [what, ops] of cases) {
        ctx.fault(await ctx.patch(created.id, ops), 400, BAD_BODY, `patch: ${what}`);
        await unchanged(ctx, created.id, created.rev, `patch: ${what}`);
      }
    },
  },
  {
    id: "core.guard.if-match",
    needs: W,
    title: "If-Match with a stale rev is refused 412 revision-mismatch on put, patch and delete",
    cites: [
      "core.lumen.md#put put (WRITE GUARDS: ifRevision → If-Match, stale ⇒ revision-mismatch 412)",
      "core.lumen.md#D.3 D.3 If-Match",
      "core.lumen.md#D.8 D.8 412",
      "core.lumen.md#D.6 D.6 ETag (strong, quoted)",
      "core.lumen.md#CoreCapabilities CoreCapabilities (advertised false declines 400)",
      "core.lumen.md#PutCaps, core.lumen.md#PatchCaps, core.lumen.md#DeleteCaps ifRevision",
    ],
    run: async (ctx) => {
      for (const prim of ["put", "patch", "delete"]) {
        const created = await ctx.create(
          `if-match-${prim}`,
          ctx.body(ctx.text(`if-match-${prim}`)),
        );
        const second = ctx.okRef(
          await ctx.put(created.id, ctx.writeBody(ctx.body(ctx.text(`if-match-${prim}-2`)))),
          "put",
        );
        const g = await ctx.get(created.id);
        requireThat(
          g.headers.etag === `"${second.rev}"`,
          "get must carry the current rev as a strong ETag",
        );
        const attempt = (rev) => {
          const headers = ctx.ifMatch(rev);
          if (prim === "put")
            return ctx.put(created.id, ctx.writeBody(ctx.body(ctx.text("if-match-write"))), {
              headers,
            });
          if (prim === "patch")
            return ctx.patch(
              created.id,
              [
                {
                  op: "replace",
                  path: `/body/${esc(ctx.subject.textField)}`,
                  value: ctx.text("if-match-write"),
                },
              ],
              { headers },
            );
          return ctx.delete(created.id, { headers });
        };
        if (!ctx.caps.core[prim].ifRevision) {
          ctx.fault(
            await attempt(second.rev),
            400,
            "invalid-parameter",
            `${prim} with If-Match where ifRevision is advertised false`,
          );
          await unchanged(ctx, created.id, second.rev, `${prim} with an unadvertised If-Match`);
          continue;
        }
        ctx.fault(
          await attempt(created.rev),
          412,
          "revision-mismatch",
          `${prim} with a stale If-Match`,
        );
        await unchanged(ctx, created.id, second.rev, `${prim} with a stale If-Match`);
        const ok = await attempt(second.rev);
        if (prim === "delete")
          shape.deleteResult(ctx.json(ok, 200, "delete with a current If-Match"), {
            dryRun: false,
          });
        else ctx.okRef(ok, `${prim} with a current If-Match`);
      }
    },
  },
  {
    id: "core.guard.if-none-match",
    needs: W,
    title:
      "If-None-Match: * on put is create-if-absent (409 identity-taken when present); patch and delete do not define it",
    cites: [
      "core.lumen.md#put put (ifAbsent → If-None-Match: *, else identity-taken 409)",
      "core.lumen.md#D.3 D.3 If-None-Match",
      "core.lumen.md#D.8 D.8 (a guard the operation does not define is malformed-request)",
      "core.lumen.md#PutCaps PutCaps.ifAbsent",
    ],
    run: async (ctx) => {
      const created = await ctx.create("if-none-match", ctx.body(ctx.text("if-none-match")));
      const inm = { "If-None-Match": "*" };
      if (ctx.caps.core.put.ifAbsent) {
        ctx.fault(
          await ctx.put(created.id, ctx.writeBody(ctx.body(ctx.text("inm-occupied"))), {
            headers: inm,
          }),
          409,
          "identity-taken",
          "put If-None-Match: * at a live id",
        );
        await unchanged(ctx, created.id, created.rev, "put If-None-Match: * at a live id");
        const id = ctx.fresh("if-none-match-fresh");
        const r = ctx.json(
          await ctx.put(id, ctx.writeBody(ctx.body(ctx.text("inm-fresh"))), { headers: inm }),
          [200, 201],
          "put If-None-Match: * at an unused id",
        );
        shape.ref(r, { pinned: true });
        ctx.created.add(id);
      } else {
        ctx.fault(
          await ctx.put(created.id, ctx.writeBody(ctx.body(ctx.text("inm"))), { headers: inm }),
          400,
          "invalid-parameter",
          "put If-None-Match: * where ifAbsent is advertised false",
        );
      }
      ctx.fault(
        await ctx.patch(
          created.id,
          [{ op: "replace", path: `/body/${esc(ctx.subject.textField)}`, value: "x" }],
          { headers: inm },
        ),
        400,
        "malformed-request",
        "patch with If-None-Match: *",
      );
      await unchanged(ctx, created.id, created.rev, "patch with If-None-Match: *");
      ctx.fault(
        await ctx.delete(created.id, { headers: inm }),
        400,
        "malformed-request",
        "delete with If-None-Match: *",
      );
      await unchanged(ctx, created.id, created.rev, "delete with If-None-Match: *");
    },
  },
  {
    id: "core.guard.precondition",
    needs: W,
    title:
      "A ?precondition= Filter the resource does not satisfy is refused 412 precondition-failed",
    cites: [
      "core.lumen.md#put put (precondition → ?precondition=, else precondition-failed 412)",
      "core.lumen.md#listCondition listCondition (closed roots; JSON on the query string)",
      "core.lumen.md#D.3 D.3",
      "core.lumen.md#PutCaps, core.lumen.md#PatchCaps, core.lumen.md#DeleteCaps precondition caps",
      "core.lumen.md#CoreCapabilities (advertised false declines 400)",
    ],
    run: async (ctx) => {
      for (const prim of ["put", "patch", "delete"]) {
        const text = ctx.text(`precondition-${prim}`);
        const created = await ctx.create(`precondition-${prim}`, ctx.body(text));
        const attempt = (filter) => {
          const query = { precondition: filter };
          if (prim === "put")
            return ctx.put(created.id, ctx.writeBody(ctx.body(ctx.text("precondition-write"))), {
              query,
            });
          if (prim === "patch")
            return ctx.patch(
              created.id,
              [
                {
                  op: "replace",
                  path: `/body/${esc(ctx.subject.textField)}`,
                  value: ctx.text("precondition-write"),
                },
              ],
              { query },
            );
          return ctx.delete(created.id, { query });
        };
        const holds = [ctx.eq(["body", ctx.subject.textField], text)];
        if (!ctx.caps.core[prim].precondition) {
          ctx.fault(
            await attempt(holds),
            400,
            "invalid-parameter",
            `${prim} with a precondition where it is advertised false`,
          );
          await unchanged(
            ctx,
            created.id,
            created.rev,
            `${prim} with an unadvertised precondition`,
          );
          continue;
        }
        ctx.fault(
          await attempt([ctx.eq(["body", ctx.subject.textField], `${text} (not)`)]),
          412,
          "precondition-failed",
          `${prim} with an unmet precondition`,
        );
        await unchanged(ctx, created.id, created.rev, `${prim} with an unmet precondition`);
        ctx.fault(
          await attempt([
            { kind: "compare", field: ["conformanceNotAnEnvelopeField"], op: "eq", value: 1 },
          ]),
          400,
          "invalid-parameter",
          `${prim} with a precondition on a non-envelope root`,
        );
        await unchanged(ctx, created.id, created.rev, `${prim} with a malformed precondition`);
        const ok = await attempt(holds);
        if (prim === "delete")
          shape.deleteResult(ctx.json(ok, 200, "delete with a met precondition"), {
            dryRun: false,
          });
        else ctx.okRef(ok, `${prim} with a met precondition`);
      }
    },
  },
  {
    id: "core.concurrency",
    needs: W,
    title:
      "N concurrent writes guarded on one revision: exactly one succeeds, the rest are refused",
    cites: [
      "core.lumen.md#put put (a stale If-Match makes no change: revision-mismatch 412)",
      "core.lumen.md#Rev Rev",
      "core.lumen.md#put put (If-None-Match: * applies only if nothing is there: identity-taken 409)",
      "core.lumen.md#create create (fail-if-exists: identity-taken)",
    ],
    run: async (ctx) => {
      const n = ctx.concurrency;
      const field = `/body/${esc(ctx.subject.textField)}`;
      const prim = ctx.caps.core.patch.ifRevision
        ? "patch"
        : ctx.caps.core.put.ifRevision
          ? "put"
          : undefined;
      applicableIf(prim, "Neither put nor patch honors If-Match");
      const created = await ctx.create("race", ctx.body(ctx.text("race")));
      const texts = Array.from({ length: n }, (_, i) => ctx.text(`race-${i}`));
      const results = await Promise.all(
        texts.map((t) =>
          prim === "patch"
            ? ctx.patch(created.id, [{ op: "replace", path: field, value: t }], {
                headers: ctx.ifMatch(created.rev),
              })
            : ctx.put(created.id, ctx.writeBody(ctx.body(t)), {
                headers: ctx.ifMatch(created.rev),
              }),
        ),
      );
      const winners = results.map((r, i) => [r, i]).filter(([r]) => r.status === 200);
      requireThat(
        winners.length === 1,
        `${winners.length} of ${n} concurrent ${prim}es guarded on one revision succeeded`,
      );
      for (const r of results)
        if (r.status !== 200) ctx.fault(r, 412, "revision-mismatch", `a losing concurrent ${prim}`);
      const [winner, w] = winners[0];
      const won = ctx.okRef(winner, `the winning ${prim}`);
      const { rep } = await ctx.read(created.id);
      requireThat(
        rep.id.rev === won.rev && rep.body[ctx.subject.textField] === texts[w],
        "The stored state is not the one winning write",
      );
      const history = await ctx.revisions(created.id);
      requireThat(history.length === 2, `The race left ${history.length} revisions, not 2`);

      if (ctx.caps.core.put.ifAbsent) {
        const id = ctx.fresh("race-absent");
        const claims = await Promise.all(
          texts.map((t) =>
            ctx.put(id, ctx.writeBody(ctx.body(t)), { headers: { "If-None-Match": "*" } }),
          ),
        );
        ctx.created.add(id);
        const ok = claims
          .map((r, i) => [r, i])
          .filter(([r]) => r.status === 200 || r.status === 201);
        requireThat(
          ok.length === 1,
          `${ok.length} of ${n} concurrent put If-None-Match: * at one id succeeded`,
        );
        for (const r of claims)
          if (r.status !== 200 && r.status !== 201)
            ctx.fault(r, 409, "identity-taken", "a losing concurrent create-if-absent");
        const { rep: claimed } = await ctx.read(id);
        requireThat(
          claimed.body[ctx.subject.textField] === texts[ok[0][1]],
          "The stored state is not the one winning create-if-absent",
        );
      }
      if (ctx.caps.core.create.clientProposedId && ctx.exactIds) {
        const id = ctx.fresh("race-create");
        const claims = await Promise.all(
          texts.map((t) =>
            ctx.createRaw(
              ctx.writeBody(ctx.body(t), { requestedId: { kind: "exact", value: id } }),
            ),
          ),
        );
        ctx.created.add(id);
        const ok = claims.filter((r) => r.status === 201);
        requireThat(
          ok.length === 1,
          `${ok.length} of ${n} concurrent creates at one requested id succeeded`,
        );
        for (const r of claims)
          if (r.status !== 201) ctx.fault(r, 409, "identity-taken", "a losing concurrent create");
      }
    },
  },
];
