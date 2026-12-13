// Core 0.2.3 versions, deletion, the changefeed, aliases, export/import,
// provenance and the Problem surface.
import { isDeepStrictEqual } from "node:util";
import { Violation, applicableIf, requireThat } from "./errors.mjs";
import { idPath, mediaType, parseJsonl, stringifyJson } from "./http.mjs";
import * as shape from "./contract.mjs";
import { W, unchanged } from "./writes.mjs";
import { PULL } from "./context.mjs";

const BAD = ["malformed-request", "invalid-parameter", "validation-failed"];
const esc = (k) => k.replaceAll("~", "~0").replaceAll("/", "~1");

const JSONL = { Accept: "application/jsonl" };

// Reads an export cut at limit 1, then follows BDP-Cursor resuming with `after` alone, a whole
// next-chunk request (core.lumen.md#export), to export-end. Returns the first chunk's begin line,
// its cursor, and every record of every chunk.
async function resumedExport(ctx, query, what) {
  const cut = await ctx.request("GET", "-/export", {
    query: { ...query, limit: "1" },
    headers: JSONL,
  });
  requireThat(cut.status === 200, `${what} with limit answered ${cut.status}`);
  const first = parseJsonl(cut.text, "export chunk");
  const begin = first[0];
  requireThat(
    begin?.kind === "export-begin",
    `${what}: the first chunk must open with export-begin`,
  );
  const firstCursor = cut.headers["bdp-cursor"];
  requireThat(
    typeof firstCursor === "string" && firstCursor.length > 0,
    `${what}: a chunk cut by limit must hand its BDP-Cursor`,
  );
  const records = first.slice(1).filter((l) => l.kind !== "export-end");
  let ended = false;
  let next = firstCursor;
  for (let hops = 0; next && hops < 10000; hops += 1) {
    const r = await ctx.request("GET", "-/export", { query: { after: next }, headers: JSONL });
    requireThat(r.status === 200, `${what} resumed with after answered ${r.status}`);
    for (const row of parseJsonl(r.text, "export chunk")) {
      if (row.kind === "export-end") ended = true;
      else records.push(row);
    }
    next = r.headers["bdp-cursor"];
  }
  requireThat(ended, `${what} resumed with after never reached export-end`);
  return { begin, firstCursor, records };
}

async function expectCurrent(ctx, id, rev, what) {
  const r = await ctx.get(id);
  const rep = ctx.json(r, 200, `get after ${what}`);
  requireThat(rep.id.rev === rev, `After ${what}, get shows another rev than the one returned`);
  requireThat(
    r.headers.etag === `"${rev}"`,
    `After ${what}, the ETag is not the strong entity-tag of the rev`,
  );
}

// create → put → patch (→ delete): the revs each write returned, and the
// authored body at each live revision.
async function lifecycle(ctx, name, { remove = true } = {}) {
  const bodies = [ctx.body(ctx.text(`${name}-1`))];
  const created = await ctx.create(name, bodies[0]);
  const id = created.id;
  const revs = [created.rev];
  await expectCurrent(ctx, id, created.rev, "create");
  bodies.push(ctx.body(ctx.text(`${name}-2`)));
  revs.push(ctx.okRef(await ctx.put(id, ctx.writeBody(bodies[1])), "put").rev);
  await expectCurrent(ctx, id, revs[1], "put");
  const text = ctx.text(`${name}-3`);
  bodies.push({ ...bodies[1], [ctx.subject.textField]: text });
  revs.push(
    ctx.okRef(
      await ctx.patch(id, [
        { op: "replace", path: `/body/${esc(ctx.subject.textField)}`, value: text },
      ]),
      "patch",
    ).rev,
  );
  await expectCurrent(ctx, id, revs[2], "patch");
  if (remove) {
    const d = await ctx.delete(id);
    const result = ctx.json(d, 200, "delete");
    shape.deleteResult(result, { dryRun: false });
    requireThat(
      d.headers.etag === `"${result.rev}"`,
      "The delete ETag does not mirror DeleteResult.rev",
    );
    revs.push(result.rev);
  }
  requireThat(new Set(revs).size === revs.length, "The writes returned a repeated rev");
  return { id, revs, bodies };
}

// Revisions in commit order: `revisions` is the history of one resource, oldest first
// (core.lumen.md#revisions).
function commitOrder(items, revs) {
  const listed = items.map((i) => i.id.rev);
  if (isDeepStrictEqual(listed, revs)) return items;
  throw new Violation("revisions does not give every revision once, oldest first");
}

function chain(ordered, what) {
  ordered.forEach((item, i) => {
    const prev = item.provenance?.previousRevision;
    if (i === 0)
      requireThat(prev === undefined, `${what}: the first revision names a previousRevision`);
    else
      requireThat(
        prev === ordered[i - 1].id.rev,
        `${what}: a revision's previousRevision does not name the revision before it`,
      );
  });
}

function importRecord(ctx, id, text) {
  return {
    id: { id },
    type: ctx.subject.type,
    ...(ctx.subject.authority ? { authority: ctx.subject.authority } : {}),
    body: ctx.body(ctx.text(text)),
  };
}

function sendImport(ctx, lines, query = {}) {
  return ctx.request("POST", "-/import", {
    body: `${lines.map((l) => stringifyJson(l)).join("\n")}\n`,
    headers: { "Content-Type": "application/jsonl" },
    query,
  });
}

export async function exportLines(ctx, query, headers = {}) {
  const r = await ctx.request("GET", "-/export", {
    query,
    headers: { Accept: "application/jsonl", ...headers },
  });
  requireThat(r.status === 200, `export answered ${r.status}`);
  requireThat(mediaType(r) === "application/jsonl", "export must be application/jsonl");
  const lines = parseJsonl(r.text, "export");
  requireThat(lines.length >= 2, "An export has at least its begin and end records");
  const begin = lines[0];
  const end = lines.at(-1);
  shape.closedRecord(
    begin,
    ["kind", "scope", "cursor", "filtered", "projected"],
    ["kind", "scope", "cursor"],
    "ExportBegin",
  );
  requireThat(begin.kind === "export-begin", "An export starts with export-begin");
  shape.absoluteHttpUrl(begin.scope, "ExportBegin.scope"); // core.lumen.md#ExportBegin, RC3.1: AbsoluteHttpUrl
  shape.closedRecord(end, ["kind", "count"], ["kind", "count"], "ExportEnd");
  requireThat(end.kind === "export-end", "An export ends with export-end");
  const records = lines.slice(1, -1);
  requireThat(
    end.count === records.length,
    `ExportEnd.count ${end.count} disagrees with ${records.length} resource records`,
  );
  for (const rec of records) shape.resource(rec, { what: "export record" });
  return { begin, end, records };
}

export async function bindAlias(ctx, name, targetId, headers = { "If-None-Match": "*" }) {
  return ctx.put(
    `sys/aliases/${name}`,
    { type: "alias", body: { target: { id: targetId } } },
    { headers },
  );
}

export const historyObligations = [
  {
    id: "core.versions.mint",
    needs: W,
    title: "Every write mints a new rev, returned pinned and shown by get and its ETag",
    cites: [
      "core.lumen.md#Rev Rev (changes exactly when state changes)",
      "core.lumen.md#RevisionModel RevisionModel (write refs pinned)",
      "core.lumen.md#create, core.lumen.md#put, core.lumen.md#patch (-> pinned<any>)",
      "core.lumen.md#DeleteResult DeleteResult (ETag mirrors rev)",
      "core.lumen.md#D.6 D.6 ETag",
    ],
    run: async (ctx) => {
      await lifecycle(ctx, "mint");
    },
  },
  {
    id: "core.versions.history",
    needs: W,
    title:
      "/{id}/-/revisions opens a channel of every revision once, in commit order, chained by previousRevision; JSON only; its channel refuses from",
    cites: [
      "core.lumen.md#revisions revisions",
      "core.lumen.md#rep rep (a tombstone appears in revisions)",
      "core.lumen.md#Provenance Provenance.previousRevision",
      "core.lumen.md#Transport Transport (the first answer of revisions is JSON only: jsonl faults 400)",
      "core.lumen.md#ReadRequest ReadRequest (from on a pull of a channel revisions opened: 400 invalid-parameter)",
      "core.lumen.md#Page Page (the end of a finite sequence carries no cursor)",
    ],
    run: async (ctx) => {
      const seq = await lifecycle(ctx, "history");
      const items = await ctx.revisions(seq.id);
      const ordered = commitOrder(items, seq.revs);
      chain(ordered, "revisions");
      for (const [i, item] of ordered.slice(0, 3).entries())
        requireThat(
          ctx.sameAuthored(item.body, seq.bodies[i]),
          `revision ${i + 1} does not carry the body written`,
        );
      requireThat(
        ordered[3].retired === true && ordered[3].body === null,
        "The last revision of a deleted resource must be its tombstone",
      );
      const paged = await ctx.revisions(seq.id, { limit: 1 });
      requireThat(
        isDeepStrictEqual(
          paged.map((i) => i.id.rev),
          items.map((i) => i.id.rev),
        ),
        "Paging revisions with limit=1 does not yield the same sequence",
      );
      // `revisions` takes no `transport` (only `pull` does): one sent is not read, and the answer
      // is still a JSON Page (core.lumen.md#Transport).
      ctx.json(
        await ctx.request("GET", `${idPath(seq.id)}/-/revisions`, {
          headers: { transport: "jsonl" },
          query: { limit: "1" },
        }),
        200,
        "revisions with transport jsonl",
      );
      // `revisions` takes no position; the channel it opens is resumed only by `after`. A
      // `limit` of 0 opens it (that answer's shape is core.versions.window's to check).
      const opened = ctx.json(
        await ctx.request("GET", `${idPath(seq.id)}/-/revisions`, { query: { limit: "0" } }),
        200,
        "revisions with limit 0",
      );
      shape.page(opened, "revisions Page", { opening: true });
      if (opened.channel !== undefined)
        ctx.fault(
          await ctx.request("GET", `${idPath(opened.channel.id)}/-/pull`, {
            query: { from: "1" },
          }),
          400,
          "invalid-parameter",
          "pull of a revisions channel with from",
        );
      ctx.fault(
        await ctx.request("GET", `${idPath(ctx.fresh("never"))}/-/revisions`),
        404,
        "resource-not-found",
        "revisions of an id that never existed",
      );
    },
  },
  {
    id: "core.versions.pinned",
    needs: W,
    title:
      "get ?revision= returns exactly that past revision, the tombstone included; an unknown rev is 404",
    cites: [
      "core.lumen.md#show show (a pinned revision under ?revision=)",
      "core.lumen.md#pinned pinned",
      "core.lumen.md#rep rep (a tombstone resolves through a pinned reference)",
    ],
    run: async (ctx) => {
      const seq = await lifecycle(ctx, "pinned");
      for (let i = 0; i < 3; i++) {
        const r = await ctx.get(seq.id, { revision: seq.revs[i] });
        const rep = ctx.json(r, 200, `pinned get of revision ${i + 1}`);
        shape.resource(rep);
        requireThat(
          rep.id.rev === seq.revs[i],
          `A get pinned to revision ${i + 1} returned another revision`,
        );
        requireThat(
          ctx.sameAuthored(rep.body, seq.bodies[i]),
          `A get pinned to revision ${i + 1} does not return that revision's body`,
        );
      }
      const tomb = ctx.json(
        await ctx.get(seq.id, { revision: seq.revs[3] }),
        200,
        "pinned get of the tombstone",
      );
      shape.resource(tomb);
      requireThat(
        tomb.retired === true && tomb.body === null,
        "A get pinned to the tombstone must return retired: true and body: null",
      );
      ctx.fault(
        await ctx.get(seq.id, { revision: `${seq.revs[0]}-conformance-none` }),
        404,
        "resource-not-found",
        "get pinned to a rev that does not exist",
      );
    },
  },
  {
    id: "core.delete.tombstone",
    needs: W,
    title:
      "delete mints a tombstone: DeleteResult, 410 unpinned, idempotent re-delete, 404 for a never-existing id, 410 to later writes",
    cites: [
      "core.lumen.md#DeleteResult DeleteResult",
      "core.lumen.md#rep rep (tombstone; unpinned read faults 410)",
      "core.lumen.md#delete delete (not erasure; previousRevision names the last live)",
      "core.lumen.md#delete delete (idempotent; never-existed is 404 under permanent)",
      "core.lumen.md#delete delete (a write targeting a retired resource is 410)",
    ],
    run: async (ctx) => {
      const created = await ctx.create("tombstone", ctx.body(ctx.text("tombstone")));
      const d = await ctx.delete(created.id);
      const result = ctx.json(d, 200, "delete");
      shape.deleteResult(result, { dryRun: false });
      requireThat(result.cascaded.length === 0, "A delete with no dependents reaped something");
      requireThat(
        d.headers.etag === `"${result.rev}"`,
        "The delete ETag does not mirror DeleteResult.rev",
      );
      ctx.fault(
        await ctx.get(created.id),
        410,
        "resource-erased",
        "an unpinned get of a retired resource",
      );
      const tomb = ctx.json(
        await ctx.get(created.id, { revision: result.rev }),
        200,
        "pinned get of the tombstone",
      );
      shape.resource(tomb);
      requireThat(
        tomb.retired === true && tomb.body === null,
        "The tombstone must carry retired: true and body: null",
      );
      requireThat(
        tomb.provenance?.previousRevision === created.rev,
        "The tombstone must name the last live revision as previousRevision",
      );
      const again = ctx.json(await ctx.delete(created.id), 200, "re-delete of a retired resource");
      shape.deleteResult(again, { dryRun: false });
      requireThat(again.rev === result.rev, "A re-delete must return the same tombstone rev");
      ctx.fault(
        await ctx.delete(ctx.fresh("never")),
        404,
        "resource-not-found",
        "delete of an id that never existed",
      );
      ctx.fault(
        await ctx.put(created.id, ctx.writeBody(ctx.body(ctx.text("after-delete")))),
        410,
        "resource-erased",
        "put to a retired resource",
      );
      ctx.fault(
        await ctx.patch(created.id, [
          { op: "replace", path: `/body/${esc(ctx.subject.textField)}`, value: "x" },
        ]),
        410,
        "resource-erased",
        "patch to a retired resource",
      );
      const history = await ctx.revisions(created.id);
      requireThat(
        history.length === 2,
        `A created-then-deleted resource has ${history.length} revisions, not 2`,
      );
    },
  },
  {
    id: "core.delete.permanent",
    needs: W,
    title: "A retired id is never reused: create and put If-None-Match: * at it are identity-taken",
    cites: [
      "core.lumen.md#IdModel IdModel (permanent: create and put ifAbsent at a retired id fault identity-taken)",
      "core.lumen.md#create create (a permanently retired id is identity-taken)",
      "core.lumen.md#delete delete",
      "core.lumen.md#§4 guarantee 1",
    ],
    run: async (ctx) => {
      const viaCreate = ctx.caps.core.create.clientProposedId;
      const viaPut = ctx.caps.core.put.ifAbsent;
      applicableIf(
        viaCreate || viaPut,
        "Neither an exact requestedId nor If-None-Match: * can claim a known id",
      );
      const created = await ctx.create("permanent", ctx.body(ctx.text("permanent")));
      const result = ctx.json(await ctx.delete(created.id), 200, "delete");
      if (viaCreate && ctx.exactIds) {
        const r = await ctx.createRaw(
          ctx.writeBody(ctx.body(ctx.text("reuse-create")), {
            requestedId: { kind: "exact", value: created.id },
          }),
        );
        ctx.fault(r, 409, "identity-taken", "create at a retired id");
      }
      if (viaPut) {
        const r = await ctx.put(created.id, ctx.writeBody(ctx.body(ctx.text("reuse-put"))), {
          headers: { "If-None-Match": "*" },
        });
        ctx.fault(r, 409, "identity-taken", "put If-None-Match: * at a retired id");
      }
      ctx.fault(
        await ctx.get(created.id),
        410,
        "resource-erased",
        "get of the retired id after the claims",
      );
      const history = await ctx.revisions(created.id);
      requireThat(
        history.length === 2 && history.some((h) => h.id.rev === result.rev),
        "The claims changed the retired resource's history",
      );
    },
  },
  {
    id: "core.delete.dry-run",
    needs: W,
    title:
      "delete ?dryRun=true previews without committing, or is declined 400 where not advertised",
    cites: [
      "core.lumen.md#delete delete (dryRun: nothing committed, rev absent)",
      "core.lumen.md#DeleteCaps DeleteCaps.dryRun",
      "core.lumen.md#CoreCapabilities CoreCapabilities (advertised false declines 400)",
    ],
    run: async (ctx) => {
      const created = await ctx.create("dry-run", ctx.body(ctx.text("dry-run")));
      const r = await ctx.delete(created.id, { query: { dryRun: "true" } });
      if (ctx.caps.core.delete.dryRun) {
        const result = ctx.json(r, 200, "delete ?dryRun=true");
        shape.deleteResult(result, { dryRun: true });
        requireThat(
          result.cascaded.length === 0,
          "A dry run with no dependents would reap something",
        );
      } else
        ctx.fault(
          r,
          400,
          "invalid-parameter",
          "delete ?dryRun=true where dryRun is not advertised",
        );
      await unchanged(ctx, created.id, created.rev, "dry-run delete");
      requireThat(
        (await ctx.revisions(created.id)).length === 1,
        "A dry-run delete added a revision",
      );
    },
  },
  {
    id: "core.delete.cascade",
    needs: W,
    title: "delete ?cascade=true is declined 400 invalid-parameter unless cascade is advertised",
    cites: [
      "core.lumen.md#delete delete (cascade=true without the capability faults invalid-parameter 400)",
      "core.lumen.md#DeleteCaps DeleteCaps.referentialIntegrity, cascade",
    ],
    run: async (ctx) => {
      const created = await ctx.create("cascade", ctx.body(ctx.text("cascade")));
      const r = await ctx.delete(created.id, { query: { cascade: "true" } });
      if (!ctx.caps.core.delete.cascade) {
        ctx.fault(
          r,
          400,
          "invalid-parameter",
          "delete ?cascade=true where cascade is not advertised",
        );
        await unchanged(ctx, created.id, created.rev, "cascade delete");
        return;
      }
      const result = ctx.json(r, 200, "delete ?cascade=true");
      shape.deleteResult(result, { dryRun: false });
      requireThat(
        result.cascaded.length === 0,
        "A cascade delete with no dependents reaped something",
      );
      ctx.fault(await ctx.get(created.id), 410, "resource-erased", "get after a cascade delete");
    },
  },
  {
    id: "core.feed.every-write",
    needs: W,
    title:
      "The changefeed carries exactly one event per committed write, in order, and none for a refused or no-change write",
    cites: [
      "core.lumen.md#§3.2 (the changefeed at /sys/changes)",
      "core.lumen.md#ChangeEvent ChangeEvent (one event per resource per commit; none for failed or no-change)",
      "core.lumen.md#§3.2 (kind = the arm lowercased)",
      "core.lumen.md#Created Created, Updated, Deleted",
      "core.lumen.md#put put (no-change: no event)",
      "core.lumen.md#§4 guarantee 9 (a durable change record per resource per commit)",
      "core.lumen.md#§4 guarantee 11 (where pull is offered, the changefeed carries every commit)",
    ],
    run: async (ctx) => {
      const start = await ctx.headCursor();
      const b1 = ctx.body(ctx.text("feed-1"));
      const created = await ctx.create("feed", b1);
      const r2 = ctx.okRef(
        await ctx.put(created.id, ctx.writeBody(ctx.body(ctx.text("feed-2")))),
        "put",
      );
      const r3 = ctx.okRef(
        await ctx.patch(created.id, [
          { op: "replace", path: `/body/${esc(ctx.subject.textField)}`, value: ctx.text("feed-3") },
        ]),
        "patch",
      );
      if (ctx.caps.core.put.ifRevision) {
        ctx.fault(
          await ctx.put(created.id, ctx.writeBody(ctx.body(ctx.text("feed-stale"))), {
            headers: ctx.ifMatch(created.rev),
          }),
          412,
          "revision-mismatch",
          "a stale put",
        );
      }
      const { rep } = await ctx.read(created.id);
      const same = ctx.okRef(await ctx.put(created.id, ctx.writeBody(rep.body)), "a no-change put");
      requireThat(same.rev === r3.rev, "A no-change put minted a revision");
      if (ctx.caps.core.delete.dryRun)
        ctx.json(
          await ctx.delete(created.id, { query: { dryRun: "true" } }),
          200,
          "dry-run delete",
        );
      const d = ctx.json(await ctx.delete(created.id), 200, "delete");
      const { events } = await ctx.pullToHead(start);
      for (let i = 1; i < events.length; i++)
        requireThat(
          events[i].ordinal > events[i - 1].ordinal,
          "Changefeed ordinals are not increasing",
        );
      const mine = events.filter((e) => e.subject?.id === created.id);
      const got = mine.map((e) => `${e.kind}@${e.subject.rev}`);
      const want = [
        `created@${created.rev}`,
        `updated@${r2.rev}`,
        `updated@${r3.rev}`,
        `deleted@${d.rev}`,
      ];
      requireThat(
        isDeepStrictEqual(got, want),
        "The changefeed does not show the four writes as Created, Updated, Updated, Deleted at their revisions",
      );
      requireThat(
        mine[0].representation.id.rev === created.rev &&
          ctx.sameAuthored(mine[0].representation.body, b1),
        "Created must carry the full post-image",
      );
      for (const u of mine.slice(1, 3)) {
        if (u.content.kind === "full")
          requireThat(
            u.content.representation.id.rev === u.subject.rev,
            "An Updated post-image is not the subject revision",
          );
      }
      requireThat(
        mine[3].provenance.previousRevision === r3.rev,
        "Deleted provenance must name the last live revision",
      );
    },
  },
  {
    id: "core.feed.resume",
    needs: W,
    title:
      "Changefeed cursors resume exactly after their last item; limit windows the page; a malformed cursor is 400",
    cites: [
      "core.lumen.md#Cursor Cursor",
      "core.lumen.md#§2.2 (cursor resumes AFTER its last item)",
      "core.lumen.md#ReadRequest ReadRequest (honor after, limit; 400 on a malformed value)",
      "core.lumen.md#Page Page (a live source always carries a cursor)",
    ],
    run: async (ctx) => {
      const start = await ctx.headCursor();
      const created = await ctx.create("resume", ctx.body(ctx.text("resume-1")));
      ctx.okRef(await ctx.put(created.id, ctx.writeBody(ctx.body(ctx.text("resume-2")))), "put");
      ctx.okRef(
        await ctx.patch(created.id, [
          {
            op: "replace",
            path: `/body/${esc(ctx.subject.textField)}`,
            value: ctx.text("resume-3"),
          },
        ]),
        "patch",
      );
      const { events: whole } = await ctx.pullToHead(start);
      requireThat(whole.length >= 3, "The changefeed did not carry the three writes");
      const one = [];
      const cursors = [];
      let cursor = start;
      for (let n = 0; n < whole.length + 2; n++) {
        const p = ctx.json(
          await ctx.request("GET", PULL, { query: { after: cursor, limit: "1" } }),
          200,
          "pull with limit=1",
        );
        shape.page(p, "changefeed Page");
        requireThat(p.items.length <= 1, `pull with limit=1 returned ${p.items.length} items`);
        requireThat(typeof p.cursor === "string", "A changefeed page must carry a cursor");
        one.push(...p.items);
        cursors.push(p.cursor);
        if (p.head === true || one.length >= whole.length) break;
        cursor = p.cursor;
      }
      requireThat(
        isDeepStrictEqual(
          one.slice(0, whole.length).map((e) => e.ordinal),
          whole.map((e) => e.ordinal),
        ),
        "Walking the feed one event at a time does not yield the same events",
      );
      const tail = await ctx.pullToHead(cursors[0]);
      requireThat(
        tail.events[0]?.ordinal === whole[1].ordinal,
        "Resuming from a cursor does not continue exactly after its last event",
      );
      ctx.fault(
        await ctx.request("GET", PULL, { query: { after: "conformance-not-a-cursor" } }),
        400,
        BAD,
        "pull with a malformed cursor",
      );
    },
  },
  {
    id: "core.feed.from",
    needs: W,
    title:
      "from starts the changefeed at an ordinal; with after it is malformed; an enumerate channel refuses it",
    cites: [
      "core.lumen.md#ReadRequest ReadRequest (after xor from; a pull of a channel enumerate opened refuses from 400 invalid-parameter)",
      "core.lumen.md#ReadRequest ReadRequest.from (start at a known ordinal)",
    ],
    run: async (ctx) => {
      const start = await ctx.headCursor();
      const created = await ctx.create("from", ctx.body(ctx.text("from")));
      const { events } = await ctx.pullToHead(start);
      const mine = events.find((e) => e.subject?.id === created.id);
      requireThat(mine, "The create is not on the changefeed");
      const p = ctx.json(
        await ctx.request("GET", PULL, { query: { from: String(mine.ordinal) } }),
        200,
        "pull with from",
      );
      shape.page(p, "changefeed Page");
      requireThat(
        p.items[0]?.ordinal === mine.ordinal,
        `pull from=${mine.ordinal} starts at ${p.items[0]?.ordinal}, not at that ordinal`,
      );
      ctx.fault(
        await ctx.request("GET", PULL, { query: { from: String(mine.ordinal), after: start } }),
        400,
        BAD,
        "pull with both after and from",
      );
      const opened = ctx.json(
        await ctx.request("GET", "-/enumerate", { query: { limit: "0" } }),
        200,
        "enumerate with limit 0",
      );
      shape.page(opened, "enumerate Page", { opening: true });
      requireThat(opened.channel !== undefined, "enumerate with limit 0 must name its channel");
      ctx.fault(
        await ctx.request("GET", `${idPath(opened.channel.id)}/-/pull`, { query: { from: "1" } }),
        400,
        "invalid-parameter",
        "pull of an enumerate channel with from",
      );
    },
  },
  {
    id: "core.alias.bind",
    needs: W,
    title:
      "put sys/aliases/{name} under If-None-Match: * binds a free name once; the second bind is identity-taken",
    cites: [
      "core.lumen.md#Alias Alias (create-if-absent: put + ifAbsent; identity-taken on a live name)",
      "core.lumen.md#ScopeCapabilities ScopeCapabilities.aliases",
      "core.lumen.md#AliasCaps AliasCaps",
    ],
    run: async (ctx) => {
      applicableIf(ctx.caps.scope.aliases !== undefined, "aliases is not advertised");
      const target = await ctx.create("alias-target", ctx.body(ctx.text("alias-target")));
      const name = ctx.fresh("alias");
      const bound = ctx.json(
        await bindAlias(ctx, name, target.id),
        [200, 201],
        "binding a free alias name",
      );
      shape.ref(bound, { pinned: true });
      ctx.created.add(`sys/aliases/${name}`);
      const other = await ctx.create("alias-other", ctx.body(ctx.text("alias-other")));
      ctx.fault(
        await bindAlias(ctx, name, other.id),
        409,
        "identity-taken",
        "binding a live alias name again",
      );
      const alias = ctx.json(await ctx.get(`sys/aliases/${name}`), 200, "get of the alias binding");
      requireThat(
        alias.body?.target?.id === target.id,
        "The alias binding does not name its target",
      );
    },
  },
  {
    id: "core.alias.resolve",
    needs: W,
    title:
      "A bare alias name resolves to its target for get and the targeted writes, with Content-Location",
    cites: [
      "core.lumen.md#Alias Alias (THE OVERLAY: get/put/patch/delete act on the target)",
      "core.lumen.md#Alias Alias (transparent rewrite; Content-Location names the target)",
      "core.lumen.md#D.6 D.6 Content-Location",
    ],
    run: async (ctx) => {
      applicableIf(ctx.caps.scope.aliases !== undefined, "aliases is not advertised");
      const target = await ctx.create("resolve-target", ctx.body(ctx.text("resolve-target")));
      const name = ctx.fresh("resolve");
      ctx.json(await bindAlias(ctx, name, target.id), [200, 201], "binding an alias");
      ctx.created.add(`sys/aliases/${name}`);
      const r = await ctx.get(name);
      const rep = ctx.json(r, 200, "get through an alias");
      requireThat(
        rep.id.id === target.id && rep.id.rev === target.rev,
        "get through an alias does not return the target",
      );
      const cl = r.headers["content-location"];
      requireThat(
        typeof cl === "string" &&
          new URL(cl, ctx.http.base).pathname.endsWith(`/${idPath(target.id)}`),
        "get through an alias must carry Content-Location naming the target",
      );
      const text = ctx.text("through-alias");
      const patched = ctx.okRef(
        await ctx.patch(name, [
          { op: "replace", path: `/body/${esc(ctx.subject.textField)}`, value: text },
        ]),
        "patch through an alias",
      );
      requireThat(patched.id === target.id, "patch through an alias did not act on the target");
      const { rep: after } = await ctx.read(target.id);
      requireThat(
        after.body[ctx.subject.textField] === text,
        "patch through an alias did not change the target",
      );
    },
  },
  {
    id: "core.alias.unique",
    needs: W,
    title: "A scope-root name is held by one claimant: resource or alias, never both",
    cites: [
      "core.lumen.md#Alias Alias (UNIQUENESS: identity-taken on either claim path)",
      "core.lumen.md#create create (a live alias name is identity-taken)",
    ],
    run: async (ctx) => {
      applicableIf(ctx.caps.scope.aliases !== undefined, "aliases is not advertised");
      const target = await ctx.create("unique-target", ctx.body(ctx.text("unique-target")));
      const name = ctx.fresh("unique");
      ctx.json(await bindAlias(ctx, name, target.id), [200, 201], "binding an alias");
      ctx.created.add(`sys/aliases/${name}`);
      if (ctx.caps.core.create.clientProposedId && ctx.exactIds) {
        const r = await ctx.createRaw(
          ctx.writeBody(ctx.body(ctx.text("unique-claim")), {
            requestedId: { kind: "exact", value: name },
          }),
        );
        ctx.fault(r, 409, "identity-taken", "create at a live alias name");
      }
      const live = await ctx.create("unique-live", ctx.body(ctx.text("unique-live")));
      ctx.fault(
        await bindAlias(ctx, live.id, target.id),
        409,
        "identity-taken",
        "binding an alias at a live resource id",
      );
      await unchanged(ctx, live.id, live.rev, "alias bind at a live resource id");
      const alias = ctx.json(await ctx.get(`sys/aliases/${name}`), 200, "get of the alias binding");
      requireThat(alias.body?.target?.id === target.id, "The refused claims changed the alias");
    },
  },
  {
    id: "core.export.revisions",
    needs: W,
    title:
      "export ?revisions=true is a whole jsonl backup with every revision in commit order; it refuses where, select and from, and ignores a sent transport",
    cites: [
      "core.lumen.md#export export (revisions emits every revision in order; refuses where/select; jsonl only)",
      "core.lumen.md#ExportRecord ExportRecord, ExportBegin, ExportEnd",
      "core.lumen.md#ExportCaps ExportCaps.revisions",
      "core.lumen.md#ReadRequest ReadRequest (from refused 400 invalid-parameter)",
    ],
    run: async (ctx) => {
      if (!ctx.caps.core.export.revisions) {
        ctx.fault(
          await ctx.request("GET", "-/export", { query: { revisions: "true" } }),
          400,
          "invalid-parameter",
          "a revisions export where it is not advertised",
        );
        return;
      }
      const seq = await lifecycle(ctx, "export");
      const { begin, records } = await exportLines(ctx, { revisions: "true" });
      requireThat(
        begin.filtered === undefined && begin.projected === undefined,
        "A revisions export must omit filtered and projected",
      );
      const mine = records.filter((r) => r.id.id === seq.id).map((r) => r.id.rev);
      requireThat(
        isDeepStrictEqual(mine, seq.revs),
        "The revisions export does not carry every revision of the resource in order",
      );
      ctx.fault(
        await ctx.request("GET", "-/export", {
          query: { revisions: "true", where: [ctx.eq(["type"], ctx.subject.type)] },
        }),
        400,
        BAD,
        "a revisions export with where",
      );
      ctx.fault(
        await ctx.request("GET", "-/export", {
          query: { revisions: "true", select: { include: ["/type"] } },
        }),
        400,
        BAD,
        "a revisions export with select",
      );
      // `export` takes no `transport` (only `pull` does): one sent is not read, and the answer is
      // still `jsonl` (core.lumen.md#Transport).
      const unread = await ctx.request("GET", "-/export", { headers: { transport: "page" } });
      requireThat(unread.status === 200, `export with transport page answered ${unread.status}`);
      requireThat(
        mediaType(unread) === "application/jsonl",
        "export with transport page must still answer application/jsonl",
      );
      ctx.fault(
        await ctx.request("GET", "-/export", { query: { from: "1" } }),
        400,
        "invalid-parameter",
        "export with from",
      );
    },
  },
  {
    id: "core.export.current",
    needs: W,
    title:
      "A current-state export carries each resource at its current revision; a where marks it filtered; its cursor resumes the feed",
    cites: [
      "core.lumen.md#ExportBegin ExportBegin (filtered marks a where, projected a select)",
      "core.lumen.md#export export",
      "core.lumen.md#ExportBegin ExportBegin.cursor (where a consumer resumes the changefeed)",
      "core.lumen.md#§4 guarantee 12",
    ],
    run: async (ctx) => {
      const text = ctx.text("export-current");
      const created = await ctx.create("export-current", ctx.body(text));
      const now = ctx.okRef(
        await ctx.put(created.id, ctx.writeBody(ctx.body(`${text} v2`))),
        "put",
      );
      const whole = await exportLines(ctx, {});
      requireThat(
        whole.begin.filtered === undefined && whole.begin.projected === undefined,
        "An unfiltered, unprojected current-state export must omit filtered and projected",
      );
      const mine = whole.records.filter((r) => r.id.id === created.id);
      requireThat(
        mine.length === 1 && mine[0].id.rev === now.rev,
        "A current-state export must carry the resource once, at its current revision",
      );
      const filtered = await exportLines(ctx, {
        where: [ctx.eq(["body", ctx.subject.textField], `${text} v2`)],
      });
      requireThat(
        filtered.begin.filtered === true && filtered.begin.projected === undefined,
        "A current-state export with where (and no select) must set filtered: true and omit projected",
      );
      requireThat(
        filtered.records.length === 1 && filtered.records[0].id.id === created.id,
        "export where did not select exactly the matching resource",
      );
      const p = ctx.json(
        await ctx.request("GET", PULL, { query: { after: whole.begin.cursor } }),
        200,
        "pull from the export cursor",
      );
      shape.page(p, "changefeed Page");
    },
  },
  {
    id: "core.import.round-trip",
    needs: W,
    title:
      "An exported history imports under a new id and reads back the same; a filtered stream is accepted; projected, truncated and miscounted streams are refused",
    cites: [
      "core.lumen.md#import import (history replayed in commit order)",
      "core.lumen.md#import import (refuses projected 400, accepts filtered)",
      "core.lumen.md#ExportEnd ExportEnd (truncated or miscounted refused 400)",
      "core.lumen.md#ImportAck ImportAck",
      "core.lumen.md#Provenance Provenance.inception (import)",
      "core.lumen.md#ImportCaps ImportCaps",
    ],
    run: async (ctx) => {
      applicableIf(ctx.caps.core.import !== undefined, "import is not advertised");
      const history = ctx.caps.core.import.historyRestore && ctx.caps.core.export.revisions;
      const seq = await lifecycle(ctx, "import-source", { remove: false });
      const source = await exportLines(ctx, history ? { revisions: "true" } : {});
      const mine = source.records.filter((r) => r.id.id === seq.id);
      requireThat(
        mine.length === (history ? 3 : 1),
        "The export does not carry the source resource as expected",
      );
      const remap = (records, id) =>
        records.map((r) => ({ ...structuredClone(r), id: { ...r.id, id } }));
      const send = (lines) =>
        ctx.request("POST", "-/import", {
          body: `${lines.map((l) => stringifyJson(l)).join("\n")}\n`,
          headers: { "Content-Type": "application/jsonl" },
        });
      const id = ctx.fresh("imported");
      const lines = [source.begin, ...remap(mine, id), { kind: "export-end", count: mine.length }];
      const ack = ctx.json(await send(lines), 200, "import");
      ctx.created.add(id);
      shape.closedRecord(
        ack,
        ["acceptedThrough", "credit", "retryAfter", "results", "complete", "tallies"],
        ["acceptedThrough", "credit", "results", "tallies"],
        "ImportAck",
      );
      requireThat(
        ack.complete === true,
        "A one-shot import that carries export-end must be complete",
      );
      requireThat(
        ack.acceptedThrough === lines.length,
        `ImportAck.acceptedThrough is ${ack.acceptedThrough}, not ${lines.length}`,
      );
      requireThat(
        Array.isArray(ack.results) && ack.results.length === lines.length,
        "ImportAck.results must carry one fate per offered record",
      );
      requireThat(
        ack.results.every((r) => r === "deferred" || r.kind !== "conflicted"),
        "The import conflicted",
      );
      requireThat(
        ack.tallies.imported === mine.length && ack.tallies.conflicts.length === 0,
        `ImportAck.tallies does not count ${mine.length} records imported`,
      );
      const { rep } = await ctx.read(id);
      requireThat(
        ctx.sameAuthored(rep.body, seq.bodies[2]),
        "The imported resource does not read back as the source",
      );
      requireThat(
        rep.provenance?.inception === "import",
        "An imported resource must record inception import",
      );
      if (history) {
        const items = await ctx.revisions(id);
        const ordered =
          items.length === 3 && ctx.sameAuthored(items[0].body, seq.bodies[0])
            ? items
            : [...items].reverse();
        requireThat(
          ordered.length === 3 &&
            ordered.every((item, i) => ctx.sameAuthored(item.body, seq.bodies[i])),
          "The restored history does not replay the source revisions in order",
        );
      }
      // A filtered stream carries whole resources, so import accepts it (core.lumen.md#import).
      if (!history) {
        const fid = ctx.fresh("imported-filtered");
        ctx.json(
          await send([
            { ...source.begin, filtered: true },
            ...remap(mine, fid),
            { kind: "export-end", count: mine.length },
          ]),
          200,
          "import of a filtered stream",
        );
        ctx.created.add(fid);
      }
      const refusals = [
        [
          "a projected stream",
          (rid) => [
            { ...source.begin, projected: true },
            ...remap(mine, rid),
            { kind: "export-end", count: mine.length },
          ],
        ],
        ["a stream without export-end", (rid) => [source.begin, ...remap(mine, rid)]],
        [
          "a stream whose export-end count disagrees",
          (rid) => [
            source.begin,
            ...remap(mine, rid),
            { kind: "export-end", count: mine.length + 1 },
          ],
        ],
      ];
      for (const [what, build] of refusals) {
        const rid = ctx.fresh("import-refused");
        ctx.fault(await send(build(rid)), 400, BAD, `import of ${what}`);
        const g = await ctx.get(rid);
        requireThat(g.status === 404, `The refused import of ${what} wrote ${rid}`);
      }
    },
  },
  {
    id: "core.import.retired-target",
    needs: W,
    title:
      "An import record the scope cannot apply, one onto a retired id included, is that record's Conflicted result naming why; the load goes on, and the request is not refused",
    cites: [
      "core.lumen.md#import import (a record the scope cannot apply is Conflicted, never a request fault, a retired target included; acceptedThrough counts it; import's only request fault stays 400; #452)",
      "core.lumen.md#ImportAck ImportAck",
      "core.lumen.md#delete delete (the id stays accounted for)",
    ],
    run: async (ctx) => {
      applicableIf(ctx.caps.core.import !== undefined, "import is not advertised");
      const spent = await ctx.create("import-spent", ctx.body(ctx.text("import-spent")));
      ctx.json(await ctx.delete(spent.id), 200, "delete");
      ctx.fault(await ctx.get(spent.id), 410, "resource-erased", "get of the retired id");
      const fresh = ctx.fresh("import-fresh");
      const record = (id, text) => ({
        id: { id },
        type: ctx.subject.type,
        ...(ctx.subject.authority ? { authority: ctx.subject.authority } : {}),
        body: ctx.body(ctx.text(text)),
      });
      const lines = [
        { kind: "export-begin", scope: ctx.http.base.href, cursor: await ctx.headCursor() },
        record(spent.id, "import-onto-spent"),
        record(fresh, "import-fresh"),
        { kind: "export-end", count: 2 },
      ];
      const r = await ctx.request("POST", "-/import", {
        body: `${lines.map((l) => stringifyJson(l)).join("\n")}\n`,
        headers: { "Content-Type": "application/jsonl" },
      });
      ctx.created.add(fresh);
      const ack = ctx.json(
        r,
        200,
        "an import with a record onto a retired id (a per-record fate, not a request fault)",
      );
      requireThat(
        ack.acceptedThrough === lines.length,
        `ImportAck.acceptedThrough is ${ack.acceptedThrough}, not ${lines.length}: the conflicted record counts as processed`,
      );
      requireThat(
        Array.isArray(ack.results) && ack.results.length === lines.length,
        "ImportAck.results must carry one fate per offered record",
      );
      const fate = ack.results[1];
      requireThat(fate?.kind === "conflicted", "The record onto the retired id was not conflicted");
      requireThat(
        typeof fate.reason === "string" && fate.reason.length > 0,
        "A Conflicted result names its cause (reason)",
      );
      requireThat(
        ack.results[2]?.kind === "accepted",
        "The load did not go on past the conflicted record",
      );
      requireThat(
        ack.tallies.conflicts.some((c) => c.ordinal === 2),
        "ImportAck.tallies.conflicts does not record the conflicted record",
      );
      ctx.fault(
        await ctx.get(spent.id),
        410,
        "resource-erased",
        "get of the retired id after the import",
      );
      const { rep } = await ctx.read(fresh);
      requireThat(
        rep.body[ctx.subject.textField] === lines[2].body[ctx.subject.textField],
        "The record after the conflict was not imported",
      );
    },
  },
  {
    id: "core.provenance",
    needs: W,
    title:
      "Each revision records server-supplied provenance: committedAt, inception, the previousRevision chain; a caller cannot set them or a basis",
    cites: [
      "core.lumen.md#Provenance Provenance (committedAt and inception server-supplied; a caller cannot supply basis)",
      "core.lumen.md#CallerProvenance CallerProvenance, CallerPrincipal (RC3.1: the caller's part, closed)",
      "core.lumen.md#§0 §0.10",
      "core.lumen.md#IdentityBasis IdentityBasis",
      "core.lumen.md#D.5 D.5 BDP-Provenance",
      "core.lumen.md#§4 guarantee 10",
    ],
    run: async (ctx) => {
      const created = await ctx.create("provenance", ctx.body(ctx.text("provenance-1")));
      const forged = {
        principals: [{ id: "urn:conformance:forged", basis: "channel-authenticated" }],
        inception: "import",
        committedAt: "2000-01-01T00:00:00Z",
        message: "bdp-conformance provenance message",
      };
      const ops = [
        {
          op: "replace",
          path: `/body/${esc(ctx.subject.textField)}`,
          value: ctx.text("provenance-2"),
        },
      ];
      let r = await ctx.patch(created.id, ops, {
        headers: { "BDP-Provenance": JSON.stringify(forged) },
      });
      if (r.status === 400) {
        ctx.fault(r, 400, BAD, "a patch carrying a forged BDP-Provenance");
        r = await ctx.patch(created.id, ops);
      }
      ctx.okRef(r, "patch");
      ctx.json(await ctx.delete(created.id), 200, "delete");
      const items = await ctx.revisions(created.id);
      requireThat(items.length === 3, `Expected 3 revisions, found ${items.length}`);
      const ordered =
        items[0].provenance?.previousRevision === undefined ? items : [...items].reverse();
      for (const item of ordered) {
        requireThat(item.provenance !== undefined, "A revision carries no provenance");
        requireThat(
          item.provenance.inception === "create",
          "A revision records an inception other than create",
        );
        requireThat(
          item.provenance.committedAt !== forged.committedAt,
          "A caller-supplied committedAt was recorded",
        );
        requireThat(
          !item.provenance.principals.some(
            (p) => p.id === forged.principals[0].id && p.basis === "channel-authenticated",
          ),
          "A caller-supplied principal was recorded as channel-authenticated",
        );
      }
      chain(ordered, "provenance");
      for (let i = 1; i < ordered.length; i++) {
        requireThat(
          Date.parse(ordered[i].provenance.committedAt) >=
            Date.parse(ordered[i - 1].provenance.committedAt),
          "committedAt goes backwards along the history",
        );
      }
    },
  },
  {
    id: "core.problems",
    needs: W,
    title:
      "Each refusal is an RFC 9457 Problem with its registered code at its status: 400, 404, 409, 410, 412, 415",
    cites: [
      "core.lumen.md#ProblemCode ProblemCode, Problem",
      "core.lumen.md#D.8 D.8 status codes",
      "core.lumen.md#D.9 D.9 Problem codes",
      "core.lumen.md#D.7 D.7 (application/problem+json)",
    ],
    run: async (ctx) => {
      ctx.fault(
        await ctx.request("POST", "-/create", {
          body: '{"type": "note", "body": ',
          headers: { "Content-Type": "application/json" },
        }),
        400,
        "malformed-request",
        "create with an unparseable body",
      );
      ctx.fault(
        await ctx.get(ctx.fresh("never")),
        404,
        "resource-not-found",
        "get of an id that never existed",
      );
      const created = await ctx.create("problems", ctx.body(ctx.text("problems")));
      ctx.fault(
        await ctx.request("GET", `${idPath(created.id)}/-/conformance-unknown-action`),
        404,
        "resource-not-found",
        "an unknown action right of the fence",
      );
      if (ctx.caps.core.put.ifAbsent)
        ctx.fault(
          await ctx.put(created.id, ctx.writeBody(ctx.body("x")), {
            headers: { "If-None-Match": "*" },
          }),
          409,
          "identity-taken",
          "put If-None-Match: * at a live id",
        );
      const second = ctx.okRef(
        await ctx.put(created.id, ctx.writeBody(ctx.body(ctx.text("problems-2")))),
        "put",
      );
      if (ctx.caps.core.put.ifRevision)
        ctx.fault(
          await ctx.put(created.id, ctx.writeBody(ctx.body("x")), {
            headers: ctx.ifMatch(created.rev),
          }),
          412,
          "revision-mismatch",
          "a stale If-Match",
        );
      ctx.fault(
        await ctx.patch(created.id, [], { contentType: "application/json" }),
        415,
        undefined,
        "patch as application/json",
      );
      ctx.json(
        await ctx.delete(created.id, {
          headers: ctx.caps.core.delete.ifRevision ? ctx.ifMatch(second.rev) : {},
        }),
        200,
        "delete",
      );
      ctx.fault(await ctx.get(created.id), 410, "resource-erased", "get of a retired resource");
    },
  },
  {
    id: "core.import.leaves-others",
    needs: W,
    title:
      "Import sets the state of the resources its stream carries and leaves every other resource exactly as it was",
    cites: ["core.lumen.md#import import (import never deletes a resource absent from the stream)"],
    run: async (ctx) => {
      applicableIf(ctx.caps.core.import !== undefined, "import is not advertised");
      const keep = await ctx.create("import-keeps", ctx.body(ctx.text("import-keeps")));
      const before = await ctx.read(keep.id);
      const incoming = ctx.fresh("import-other");
      const lines = [
        { kind: "export-begin", scope: ctx.http.base.href, cursor: await ctx.headCursor() },
        importRecord(ctx, incoming, "import-other"),
        { kind: "export-end", count: 1 },
      ];
      ctx.json(await sendImport(ctx, lines), 200, "an import of one other resource");
      ctx.created.add(incoming);
      const after = await ctx.read(keep.id);
      requireThat(
        after.rep.id.rev === before.rep.id.rev && ctx.sameAuthored(after.rep.body, before.rep.body),
        "An import deleted or rewrote a resource its stream did not carry",
      );
    },
  },
  {
    id: "core.import.chunked",
    needs: W,
    title:
      "An import sent in chunks keeps absolute ordinals: begin only in the first chunk, end only in the last, a re-offered ordinal is a no-op, and the whole load applies once",
    cites: [
      "core.lumen.md#import import (RESUMABLE over ABSOLUTE record ordinals; a re-offered ordinal is Deduped)",
      "core.lumen.md#import import (ExportBegin only in the first batch, ExportEnd only in the final batch)",
      "core.lumen.md#ImportAck ImportAck",
    ],
    run: async (ctx) => {
      applicableIf(ctx.caps.core.import !== undefined, "import is not advertised");
      applicableIf(
        ctx.caps.core.import.window === undefined,
        "the scope bounds its import window, so a chunk may be deferred",
      );
      const [a, b] = [ctx.fresh("import-chunk-a"), ctx.fresh("import-chunk-b")];
      const importId = ctx.fresh("import-session");
      const first = [
        { kind: "export-begin", scope: ctx.http.base.href, cursor: await ctx.headCursor() },
        importRecord(ctx, a, "import-chunk-a"),
      ];
      const ack1 = ctx.json(
        await sendImport(ctx, first, { importId }),
        200,
        "the first chunk of an import",
      );
      ctx.created.add(a);
      requireThat(ack1.complete !== true, "An import is not complete before its export-end");
      requireThat(
        ack1.acceptedThrough === 2,
        `acceptedThrough is ${ack1.acceptedThrough} after the first two records, not 2`,
      );
      const seen = await ctx.read(a);
      const again = ctx.json(
        await sendImport(ctx, first, { importId }),
        200,
        "the first chunk offered again",
      );
      requireThat(
        Array.isArray(again.results) &&
          again.results.length === 2 &&
          again.results.every((r) => r.kind === "deduped"),
        "A re-offered ordinal at or below acceptedThrough must be Deduped, a no-op",
      );
      const unchanged = await ctx.read(a);
      requireThat(
        unchanged.rep.id.rev === seen.rep.id.rev,
        "Re-offering an applied chunk minted a revision",
      );
      const last = [importRecord(ctx, b, "import-chunk-b"), { kind: "export-end", count: 2 }];
      const ack2 = ctx.json(
        await sendImport(ctx, last, { importId, fromOrdinal: "3" }),
        200,
        "the final chunk of an import",
      );
      ctx.created.add(b);
      requireThat(ack2.complete === true, "The chunk carrying export-end must complete the import");
      requireThat(
        ack2.acceptedThrough === 4,
        `acceptedThrough is ${ack2.acceptedThrough} after four records, not 4`,
      );
      await ctx.read(b);
    },
  },
  {
    id: "core.import.tombstone",
    needs: W,
    title:
      "A history import applies a tombstone record by minting the tombstone: the imported id reads as retired and its history ends in the tombstone",
    cites: [
      "core.lumen.md#import import (a TOMBSTONE record is applied by MINTING the tombstone revision in commit order)",
      "core.lumen.md#ImportCaps ImportCaps.historyRestore",
    ],
    run: async (ctx) => {
      applicableIf(ctx.caps.core.import !== undefined, "import is not advertised");
      applicableIf(
        ctx.caps.core.import.historyRestore && ctx.caps.core.export.revisions,
        "history restore is not advertised",
      );
      const gone = await ctx.create("import-tombstone", ctx.body(ctx.text("import-tombstone")));
      ctx.json(await ctx.delete(gone.id), 200, "delete");
      const source = await exportLines(ctx, { revisions: "true" });
      const mine = source.records.filter((r) => r.id.id === gone.id);
      requireThat(
        mine.length === 2 && mine.at(-1).retired === true,
        "The export does not end the resource's history in its tombstone",
      );
      const id = ctx.fresh("imported-tombstone");
      const lines = [
        source.begin,
        ...mine.map((r) => ({ ...structuredClone(r), id: { ...r.id, id } })),
        { kind: "export-end", count: mine.length },
      ];
      ctx.json(await sendImport(ctx, lines), 200, "import of a history ending in a tombstone");
      ctx.fault(await ctx.get(id), 410, "resource-erased", "get of the imported, retired id");
      const items = await ctx.revisions(id);
      requireThat(
        items.length === 2 && items.some((i) => i.retired === true),
        "The imported history does not end in the tombstone",
      );
    },
  },
  {
    id: "core.export.resume-keeps-selection",
    needs: W,
    title:
      "A current-state export cut by limit resumes with after alone and continues the same where: nothing outside the filter appears, nothing inside it is missed",
    cites: [
      "core.lumen.md#export export (a cursor carries the selection of the read it came from; resuming with after alone is a whole next-chunk request)",
      "core.lumen.md#export export (an intermediate chunk hands its resume point in BDP-Cursor and omits ExportEnd)",
    ],
    run: async (ctx) => {
      const marker = ctx.text("export-resume");
      const mineIds = [
        (await ctx.create("export-resume-a", ctx.body(marker))).id,
        (await ctx.create("export-resume-b", ctx.body(marker))).id,
      ];
      const other = (await ctx.create("export-resume-c", ctx.body(ctx.text("export-resume-other"))))
        .id;
      const where = [ctx.eq(["body", ctx.subject.textField], marker)];
      const cut = await ctx.request("GET", "-/export", {
        query: { where, limit: "1" },
        headers: { Accept: "application/jsonl" },
      });
      requireThat(cut.status === 200, `export with limit answered ${cut.status}`);
      const lines = parseJsonl(cut.text, "export chunk");
      requireThat(
        lines[0]?.kind === "export-begin" && lines[0].filtered === true,
        "The first chunk of a filtered export opens with export-begin, filtered",
      );
      requireThat(lines.at(-1)?.kind !== "export-end", "A non-final chunk must omit export-end");
      const cursor = cut.headers["bdp-cursor"];
      requireThat(
        typeof cursor === "string" && cursor.length > 0,
        "A non-final chunk must hand its BDP-Cursor",
      );
      const got = lines.filter((l) => l.kind !== "export-begin").map((l) => l.id.id);
      let next = cursor;
      for (let hops = 0; next && hops < 10; hops += 1) {
        const r = await ctx.request("GET", "-/export", {
          query: { after: next },
          headers: { Accept: "application/jsonl" },
        });
        requireThat(r.status === 200, `export resumed with after answered ${r.status}`);
        const rows = parseJsonl(r.text, "export chunk");
        for (const row of rows) if (row.kind !== "export-end") got.push(row.id.id);
        next = r.headers["bdp-cursor"];
      }
      requireThat(
        !got.includes(other),
        "A resumed export dropped its filter: a resource outside the where appeared",
      );
      requireThat(
        mineIds.every((id) => got.filter((g) => g === id).length === 1),
        "A resumed export missed or repeated a resource inside the where",
      );
    },
  },
  {
    id: "core.export.resume-keeps-projection",
    needs: W,
    title:
      "A projected export cut by limit resumes with after alone and keeps its select: every resumed record is projected",
    cites: [
      "core.lumen.md#export export (a cursor carries the selection of the read it came from: the projection as well as the where)",
      "core.lumen.md#ExportCaps ExportCaps.selector",
    ],
    run: async (ctx) => {
      applicableIf(ctx.caps.core.export.selector, "export does not advertise selector");
      const marker = ctx.text("export-resume-projection");
      await ctx.create("export-resume-projection-a", ctx.body(marker));
      await ctx.create("export-resume-projection-b", ctx.body(marker));
      const text = ctx.subject.textField;
      const { begin, records } = await resumedExport(
        ctx,
        {
          where: [ctx.eq(["body", text], marker)],
          select: { omit: [`/body/${esc(text)}`] },
        },
        "a projected export",
      );
      requireThat(begin.projected === true, "A projected export must open with projected: true");
      requireThat(records.length >= 2, "A projected export cut at limit 1 resumed nothing");
      requireThat(
        records.every((r) => !Object.hasOwn(r.body ?? {}, text)),
        "A resumed export dropped its projection: a record carries the member its select omitted",
      );
    },
  },
  {
    id: "core.export.resume-keeps-revisions",
    needs: W,
    title:
      "A revisions export cut by limit resumes with after alone and stays a revisions export: every revision, in order",
    cites: [
      "core.lumen.md#export export (a cursor carries the selection of the read it came from: revisions as well as the where)",
      "core.lumen.md#ExportCaps ExportCaps.revisions",
    ],
    run: async (ctx) => {
      applicableIf(ctx.caps.core.export.revisions, "export does not advertise revisions");
      const created = await ctx.create("export-resume-history", ctx.body(ctx.text("history-1")));
      const second = ctx.okRef(
        await ctx.put(created.id, ctx.writeBody(ctx.body(ctx.text("history-2")))),
        "put",
      );
      const { records } = await resumedExport(ctx, { revisions: "true" }, "a revisions export");
      const mine = records.filter((r) => r.id?.id === created.id).map((r) => r.id.rev);
      requireThat(
        isDeepStrictEqual(mine, [created.rev, second.rev]),
        "A resumed export dropped revisions: the resource's two revisions are not both there, in order",
      );
    },
  },
  {
    id: "core.export.resume-differing-selection",
    needs: W,
    title:
      "A resume that repeats its cursor's selection is served; one that carries a different where, select or revisions faults 400 invalid-parameter",
    cites: [
      "core.lumen.md#export export (a resuming request that carries selection parameters MUST carry the selection the cursor came from; one that differs faults 400 invalid-parameter)",
    ],
    run: async (ctx) => {
      const marker = ctx.text("export-resume-differ");
      await ctx.create("export-resume-differ-a", ctx.body(marker));
      await ctx.create("export-resume-differ-b", ctx.body(marker));
      const where = [ctx.eq(["body", ctx.subject.textField], marker)];
      const cut = await ctx.request("GET", "-/export", {
        query: { where, limit: "1" },
        headers: JSONL,
      });
      requireThat(cut.status === 200, `export with limit answered ${cut.status}`);
      const after = cut.headers["bdp-cursor"];
      requireThat(
        typeof after === "string" && after.length > 0,
        "A non-final chunk must hand its BDP-Cursor",
      );
      const same = await ctx.request("GET", "-/export", {
        query: { after, where },
        headers: JSONL,
      });
      requireThat(
        same.status === 200,
        `a resume repeating its cursor's where answered ${same.status}`,
      );
      const differing = [
        [
          "a different where",
          { where: [ctx.eq(["body", ctx.subject.textField], `${marker}-other`)] },
        ],
        ["revisions", { revisions: "true" }],
      ];
      if (ctx.caps.core.export.selector)
        differing.push(["a select", { select: { include: ["/type"] } }]);
      for (const [what, query] of differing)
        ctx.fault(
          await ctx.request("GET", "-/export", { query: { after, ...query }, headers: JSONL }),
          400,
          "invalid-parameter",
          `an export resumed with ${what}, unlike its cursor`,
        );
    },
  },
  {
    id: "core.put.revive",
    needs: W,
    title:
      "put with revive brings a deleted resource back as a new live revision continuing its history; without revive it is still 410, and revive on a scope that does not advertise it is 400",
    cites: [
      "core.lumen.md#put put (REVIVE: a new live revision, previousRevision the tombstone, inception revive)",
      "core.lumen.md#PutCaps PutCaps.revive (advertised false declines 400)",
      "core.lumen.md#IdModel IdModel (a deleted resource may return only as itself, by a put with revive)",
      "core.lumen.md#put put (REVIVE: the changefeed reports a revive as Created, not Updated)",
      "core.lumen.md#put put (REVIVE: a precondition with revive is evaluated against the tombstone, whose body is null)",
    ],
    run: async (ctx) => {
      const created = await ctx.create("revive", ctx.body(ctx.text("revive")));
      const tomb = ctx.json(await ctx.delete(created.id), 200, "delete");
      const again = ctx.writeBody(ctx.body(ctx.text("revived")));
      if (!ctx.caps.core.put.revive) {
        ctx.fault(
          await ctx.put(created.id, again, { query: { revive: "true" } }),
          400,
          "invalid-parameter",
          "put with revive where it is not advertised",
        );
        return;
      }
      ctx.fault(
        await ctx.put(created.id, again),
        410,
        "resource-erased",
        "put on a deleted id without revive",
      );
      const start = await ctx.headCursor();
      const ref = ctx.okRef(
        await ctx.put(created.id, again, { query: { revive: "true" } }),
        "put with revive",
      );
      const { events } = await ctx.pullToHead(start);
      const revived = events.filter((e) => e.subject?.id === created.id);
      requireThat(
        revived.length === 1 && revived[0].kind === "created" && revived[0].subject.rev === ref.rev,
        "The changefeed must report a revive once, as Created, at the revived revision",
      );
      requireThat(
        revived[0].representation?.provenance?.inception === "revive",
        "A revive's Created event must carry the post-image, its inception revive",
      );
      const { rep } = await ctx.read(created.id);
      requireThat(
        rep.retired !== true && rep.id.rev === ref.rev,
        "A revived resource must read live at its new revision",
      );
      requireThat(
        rep.provenance?.previousRevision === tomb.rev && rep.provenance?.inception === "revive",
        "A revive continues the history from the tombstone and records inception revive",
      );
      const fresh = ctx.fresh("revive-unused");
      ctx.json(
        await ctx.put(fresh, again, { query: { revive: "true" } }),
        [200, 201],
        "put with revive at an unused id is an ordinary put",
      );
      ctx.created.add(fresh);
      // A precondition sent with revive is evaluated against the tombstone, whose body is null:
      // missing on a body field matches, has and compare do not.
      const conditions = ctx.caps.core.enumerate?.conditions ?? [];
      if (
        !ctx.caps.core.put.precondition ||
        !conditions.includes("has") ||
        !conditions.includes("missing")
      )
        return;
      const text = ctx.text("revive-guard");
      const guarded = await ctx.create("revive-guard", ctx.body(text));
      ctx.json(await ctx.delete(guarded.id), 200, "delete");
      const field = ["body", ctx.subject.textField];
      for (const [what, cond] of [
        ["has", { kind: "has", field }],
        ["compare", ctx.eq(field, text)],
      ])
        ctx.fault(
          await ctx.put(guarded.id, again, { query: { revive: "true", precondition: [cond] } }),
          412,
          "precondition-failed",
          `put with revive and a ${what} precondition on a body field`,
        );
      ctx.fault(await ctx.get(guarded.id), 410, "resource-erased", "get after a refused revive");
      const held = ctx.okRef(
        await ctx.put(guarded.id, again, {
          query: { revive: "true", precondition: [{ kind: "missing", field }] },
        }),
        "put with revive and a missing precondition on a body field",
      );
      const back = await ctx.read(guarded.id);
      requireThat(
        back.rep.retired !== true && back.rep.id.rev === held.rev,
        "A revive whose missing precondition held must read live at its new revision",
      );
    },
  },
  {
    id: "core.patch.test-op",
    needs: W,
    title:
      "A JSON Patch whose test operation fails is refused 412 precondition-failed and changes nothing; one whose test holds applies",
    cites: [
      "core.lumen.md#patch patch (a failed JSON Patch test operation faults precondition-failed, 412)",
    ],
    run: async (ctx) => {
      const field = ctx.subject.textField;
      const path = `/body/${esc(field)}`;
      const body = ctx.body(ctx.text("patch-test"));
      const created = await ctx.create("patch-test", body);
      ctx.fault(
        await ctx.patch(created.id, [
          { op: "test", path, value: "not the stored text" },
          { op: "replace", path, value: "never applied" },
        ]),
        412,
        "precondition-failed",
        "a patch whose test fails",
      );
      const { rep } = await ctx.read(created.id);
      requireThat(
        rep.id.rev === created.rev && ctx.sameAuthored(rep.body, body),
        "A patch whose test failed changed the resource",
      );
      const next = ctx.text("patch-tested");
      ctx.okRef(
        await ctx.patch(created.id, [
          { op: "test", path, value: body[field] },
          { op: "replace", path, value: next },
        ]),
        "a patch whose test holds",
      );
      requireThat(
        (await ctx.read(created.id)).rep.body[field] === next,
        "A patch whose test holds did not apply",
      );
    },
  },
];
