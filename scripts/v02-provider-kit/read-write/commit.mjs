// Core 0.2.3 rules of a commit and its reply: a one-shot import's window, guards on nothing and on
// a tombstone, single-hop aliases, cursors over any id, the reply context (BDP-Transaction,
// BDP-Cause) and its echo on the changefeed, the revisions window, and createdAt. Each cites the
// normative text it checks; nothing here is read from any implementation.
import { randomUUID } from "node:crypto";
import { isDeepStrictEqual } from "node:util";
import { applicableIf, requireThat } from "./errors.mjs";
import { idPath, stringifyJson } from "./http.mjs";
import * as shape from "./contract.mjs";
import { W } from "./writes.mjs";
import { bindAlias } from "./history.mjs";

const esc = (k) => k.replaceAll("~", "~0").replaceAll("/", "~1");
// The events one or more writes put on the changefeed, read as the writer from the head before them.
async function eventsOf(ctx, start, ids) {
  const { events } = await ctx.pullToHead(start);
  return events.filter((e) => ids.includes(e.subject?.id));
}
const record = (ctx, id, text) => ({
  id: { id },
  type: ctx.subject.type,
  ...(ctx.subject.authority ? { authority: ctx.subject.authority } : {}),
  body: ctx.body(text),
});
const sendImport = (ctx, lines) =>
  ctx.request("POST", "-/import", {
    body: `${lines.map((l) => stringifyJson(l)).join("\n")}\n`,
    headers: { "Content-Type": "application/jsonl" },
  });
// The claim a subject's write makes (its `claim`): a body that also binds sys/aliases/<name> in the same commit.
const claiming = (ctx, text, name, overlay = {}) =>
  ctx.body(text, {
    ...overlay,
    [ctx.subject.claim.field]: `${ctx.subject.claim.prefix ?? ""}${name}`,
  });

export const commitObligations = [
  {
    id: "core.import.one-shot-window",
    needs: W,
    title:
      "A one-shot import is applied whole or refused whole: past the admission window it is refused 400 before any record is applied",
    cites: [
      "core.lumen.md#import import (a minimal scope keeps one-shot import: one ack, already complete)",
      "core.lumen.md#import import (importId names a resumable session; a one-shot import omits it)",
      "core.lumen.md#import import (limit-exceeded 400 is the hard refusal of a request over a static bound, fixed by shrinking; backpressure is not an error)",
      "core.lumen.md#ImportCaps ImportCaps.window",
      "core.lumen.md#§4 guarantee 9 (no change record for a failed request)",
    ],
    run: async (ctx) => {
      applicableIf(ctx.caps.core.import !== undefined, "import is not advertised");
      const window = ctx.caps.core.import.window ?? 100;
      const n = window + 50,
        ids = Array.from({ length: n }, (_, i) => ctx.fresh(`one-shot-${i}`)),
        text = ctx.text("one-shot");
      const lines = [
        { kind: "export-begin", scope: ctx.http.base.href, cursor: await ctx.headCursor() },
        ...ids.map((id, i) => record(ctx, id, `${text} ${i}`)),
        { kind: "export-end", count: n },
      ];
      const start = await ctx.headCursor();
      const r = await sendImport(ctx, lines);
      if (r.status === 200) {
        for (const id of ids) ctx.created.add(id);
        const ack = ctx.json(r, 200, `a one-shot import of ${n} records`);
        requireThat(
          ack.complete === true && ack.acceptedThrough === lines.length,
          `A one-shot import of ${n} records was acknowledged without being complete: with no importId nothing can re-offer the rest`,
        );
        for (const id of [ids[0], ids.at(-1)])
          ctx.json(await ctx.get(id), 200, `get of ${id} after a complete one-shot import`);
        return;
      }
      ctx.fault(
        r,
        400,
        "limit-exceeded",
        `a one-shot import of ${n} records, past the window of ${window}`,
      );
      const { events } = await ctx.pullToHead(start);
      requireThat(
        events.length === 0,
        `The refused one-shot import put ${events.length} events on the changefeed: it applied records before refusing`,
      );
      for (const id of [ids[0], ids[window - 2], ids.at(-1)])
        requireThat(
          (await ctx.get(id)).status === 404,
          `The refused one-shot import created ${id}`,
        );
    },
  },
  {
    id: "core.put.guard-absent",
    needs: W,
    title:
      "A guarded put on an id that holds nothing is refused 412 with the guard's code, and creates nothing",
    cites: [
      "core.lumen.md#put put (a guard is a precondition: a stale ifRevision makes no change, revision-mismatch 412; an unmet precondition, precondition-failed 412)",
      "core.lumen.md#delete delete (put declares no 404: an absent id is not an error for it, put creates)",
      "core.lumen.md#D.8 D.8 412",
    ],
    run: async (ctx) => {
      const cases = [];
      if (ctx.caps.core.put.ifRevision)
        cases.push(
          ["If-Match of a revision", { headers: { "If-Match": '"1"' } }, ["revision-mismatch"]],
          [
            "If-Match: *",
            { headers: { "If-Match": "*" } },
            ["revision-mismatch", "precondition-failed"],
          ],
        );
      if (ctx.caps.core.put.precondition)
        cases.push([
          "a precondition",
          { query: { precondition: [ctx.eq(["body", ctx.subject.textField], "anything")] } },
          ["precondition-failed"],
        ]);
      applicableIf(cases.length, "put advertises no guard");
      for (const [what, options, codes] of cases) {
        const id = ctx.fresh("guard-absent");
        const r = await ctx.put(id, ctx.writeBody(ctx.body(ctx.text("guard-absent"))), options);
        if (r.status === 200 || r.status === 201) ctx.created.add(id);
        ctx.fault(r, 412, codes, `put with ${what} at an id that holds nothing`);
        requireThat(
          (await ctx.get(id)).status === 404,
          `put with ${what} at an id that held nothing created it`,
        );
      }
    },
  },
  {
    id: "core.delete.guarded-idempotent",
    needs: W,
    title:
      "Deleting a retired resource with If-Match at its tombstone revision is the idempotent case: 200 and the same rev, no second tombstone",
    cites: [
      "core.lumen.md#delete delete (idempotent on an existing resource: an already retired one returns the same tombstone Rev and does not fault)",
      "core.lumen.md#delete delete (the idempotency is unconditional)",
      "core.lumen.md#put put (If-Match: a matching revision applies)",
      "core.lumen.md#DeleteCaps DeleteCaps.ifRevision",
    ],
    run: async (ctx) => {
      applicableIf(ctx.caps.core.delete.ifRevision, "DeleteCaps.ifRevision is false");
      const created = await ctx.create("redelete", ctx.body(ctx.text("redelete")));
      const first = ctx.json(
        await ctx.delete(created.id, { headers: ctx.ifMatch(created.rev) }),
        200,
        "delete",
      );
      shape.deleteResult(first, { dryRun: false });
      const again = await ctx.delete(created.id, { headers: ctx.ifMatch(first.rev) });
      const result = ctx.json(again, 200, "a re-delete with If-Match at the tombstone revision");
      shape.deleteResult(result, { dryRun: false });
      requireThat(
        result.rev === first.rev,
        "The re-delete returned another rev than the tombstone's",
      );
      requireThat(
        again.headers.etag === `"${first.rev}"`,
        "The re-delete's ETag does not name the tombstone revision",
      );
      const history = await ctx.revisions(created.id);
      requireThat(history.length === 2, `The re-delete left ${history.length} revisions, not 2`);
    },
  },
  {
    id: "core.alias.single-hop",
    needs: W,
    title:
      "Binding an alias whose target is a live alias is refused 400 invalid-parameter: no chains",
    cites: [
      "core.lumen.md#Alias Alias (SINGLE HOP: binding an alias whose target is a live alias is refused invalid-parameter, 400)",
      "core.lumen.md#Alias Alias.target (never another alias)",
      "core.lumen.md#AliasCaps AliasCaps (always single-hop)",
    ],
    run: async (ctx) => {
      applicableIf(ctx.caps.scope.aliases !== undefined, "aliases is not advertised");
      const target = await ctx.create("hop-target", ctx.body(ctx.text("hop-target")));
      const name = ctx.fresh("hop");
      ctx.json(await bindAlias(ctx, name, target.id), [200, 201], "binding an alias");
      ctx.created.add(`sys/aliases/${name}`);
      const chain = ctx.fresh("chain");
      const r = await bindAlias(ctx, chain, `sys/aliases/${name}`);
      if (r.status < 300) ctx.created.add(`sys/aliases/${chain}`);
      // Main names the registered code and its status (#694): before, the text said
      // `invalid-target`, which is not in the ProblemCode register.
      ctx.fault(r, 400, "invalid-parameter", "binding an alias to an alias");
      requireThat(
        (await ctx.get(`sys/aliases/${chain}`)).status === 404,
        "The refused chain left a binding",
      );
    },
  },
  {
    id: "core.cursor.any-id",
    needs: W,
    title:
      "Cursors resume over ids outside ASCII and Latin-1: revisions and an export window page through one",
    cites: [
      "core.lumen.md#PathString PathString (an id is a string; only bdp, sys and a bare - are reserved)",
      "core.lumen.md#Cursor Cursor (opaque, bound to its stream)",
      "core.lumen.md#ReadRequest ReadRequest (a read MUST honor after and limit)",
      "core.lumen.md#export export (resumes by a cut Cursor)",
    ],
    run: async (ctx) => {
      const text = ctx.text("any-id");
      const id = `${ctx.fresh("any-id")}-café-中-😀`;
      const created = ctx.json(
        await ctx.put(id, ctx.writeBody(ctx.body(`${text} 1`))),
        [200, 201],
        `put at ${id}`,
      );
      ctx.created.add(id);
      requireThat(created.id === id, `put at ${id} answered another id`);
      for (const n of [2, 3])
        ctx.okRef(await ctx.put(id, ctx.writeBody(ctx.body(`${text} ${n}`))), `put ${n} at ${id}`);
      const revs = await ctx.revisions(id, { limit: "1" });
      requireThat(
        revs.length === 3,
        `Paging the revisions of ${id} one at a time gave ${revs.length}, not 3`,
      );
      // An export window of one: the second resource is reached through a cursor that stands at the first.
      const after = `${id}-zz`;
      ctx.json(
        await ctx.put(after, ctx.writeBody(ctx.body(`${text} 3`))),
        [200, 201],
        `put at ${after}`,
      );
      ctx.created.add(after);
      const where = [ctx.eq(["body", ctx.subject.textField], `${text} 3`)];
      const seen = [];
      let cursor;
      for (let i = 0; i < 4; i++) {
        const r = await ctx.request("GET", "-/export", {
          query: { where, limit: "1", ...(cursor ? { after: cursor } : {}) },
          headers: { Accept: "application/jsonl" },
        });
        requireThat(r.status === 200, `An export window over ${id} answered ${r.status}`);
        for (const line of r.text
          .trim()
          .split("\n")
          .map((l) => JSON.parse(l)))
          if (!line.kind) seen.push(line.id.id);
        cursor = r.headers["bdp-cursor"];
        if (!cursor) break;
      }
      requireThat(
        seen.includes(id) && seen.includes(after),
        "The export windows did not carry both resources",
      );
    },
  },
  {
    id: "core.reply.transaction",
    needs: W,
    title:
      "A write that commits says its transaction (BDP-Transaction), the one its changefeed event carries; a write that changes nothing says none",
    cites: [
      "core.lumen.md#D.6 (BDP-Transaction present only where the request made exactly one commit)",
      "core.lumen.md#put put (a no-change write produces no event and the reply carries no transaction)",
      "core.lumen.md#ChangeEnvelope ChangeEnvelope.transaction (the commit the event belongs to)",
    ],
    run: async (ctx) => {
      const created = await ctx.create("transaction", ctx.body(ctx.text("transaction")));
      const start = await ctx.headCursor();
      const next = ctx.writeBody(ctx.body(ctx.text("transaction-2")));
      const put = await ctx.put(created.id, next);
      const ref = ctx.okRef(put, "a changing put");
      const txn = put.headers["bdp-transaction"];
      requireThat(
        typeof txn === "string" && txn.length > 0,
        "A put that committed carries no BDP-Transaction",
      );
      const [event] = await eventsOf(ctx, start, [created.id]);
      requireThat(event?.subject?.rev === ref.rev, "The put is not on the changefeed");
      requireThat(
        event.transaction === txn,
        "The put's BDP-Transaction is not its event's transaction",
      );
      const same = await ctx.put(created.id, next);
      const kept = ctx.okRef(same, "a put that changes nothing");
      requireThat(kept.rev === ref.rev, "A put of the current state minted a revision");
      requireThat(
        same.headers["bdp-transaction"] === undefined,
        "A put that changed nothing carries a BDP-Transaction",
      );
    },
  },
  {
    id: "core.transaction.shared",
    needs: [...W, "core.reply.transaction"],
    title:
      "Everything one write commits shares its transaction: a write that also binds an alias puts both on the changefeed under one transaction",
    cites: [
      "core.lumen.md#§4 guarantee 7 (a transaction marker shared by everything committed together)",
      "core.lumen.md#Transaction Transaction (shared by every change that commits together)",
      "core.lumen.md#D.6 BDP-Transaction",
    ],
    run: async (ctx) => {
      applicableIf(
        ctx.subject.claim !== undefined,
        "The subject names no write that commits two resources together (claim)",
      );
      const name = ctx.fresh("claim");
      const start = await ctx.headCursor();
      const id = ctx.fresh("claimer");
      const r = await ctx.put(id, ctx.writeBody(claiming(ctx, ctx.text("claim"), name)));
      ctx.json(r, [200, 201], "a put that claims an alias");
      ctx.created.add(id);
      ctx.created.add(`sys/aliases/${name}`);
      const events = await eventsOf(ctx, start, [id, `sys/aliases/${name}`]);
      requireThat(
        events.length === 2,
        `The claiming put put ${events.length} of its 2 changes on the changefeed`,
      );
      requireThat(
        events[0].transaction === events[1].transaction,
        "The resource and the alias it claimed committed under two transactions",
      );
      requireThat(
        r.headers["bdp-transaction"] === events[0].transaction,
        "The reply's BDP-Transaction is not the transaction of what it committed",
      );
    },
  },
  {
    id: "core.cause",
    needs: W,
    title: "Every reply says its cause (BDP-Cause); a write's changefeed events carry that cause",
    cites: [
      "core.lumen.md#D.6 (BDP-Cause always present)",
      "core.lumen.md#§4 guarantee 8 (a cause minted once per incoming request, stamped on every effect it sets off)",
      "core.lumen.md#ChangeEnvelope ChangeEnvelope.cause",
    ],
    run: async (ctx) => {
      const created = await ctx.create("cause", ctx.body(ctx.text("cause")));
      for (const [what, r] of [
        ["GET /", await ctx.request("GET", "")],
        ["a get", await ctx.get(created.id)],
        ["a refusal", await ctx.get(ctx.fresh("no-such"))],
      ])
        requireThat(
          typeof r.headers["bdp-cause"] === "string" && r.headers["bdp-cause"].length > 0,
          `The reply to ${what} carries no BDP-Cause`,
        );
      const start = await ctx.headCursor();
      const sent = `conf-cause-${randomUUID()}`;
      const put = await ctx.put(created.id, ctx.writeBody(ctx.body(ctx.text("cause-2"))), {
        headers: { "BDP-Cause": sent },
      });
      ctx.okRef(put, "a put");
      const cause = put.headers["bdp-cause"];
      requireThat(
        typeof cause === "string" && cause.length > 0,
        "The reply to a put carries no BDP-Cause",
      );
      const [event] = await eventsOf(ctx, start, [created.id]);
      requireThat(event, "The put is not on the changefeed");
      requireThat(
        event.cause === cause,
        "The put's event carries another cause than its reply names",
      );
    },
  },
  {
    id: "core.versions.window",
    needs: W,
    title:
      "revisions honors limit: a first answer of one is one revision, the channel and a cursor, and the channel walks every revision in order",
    cites: [
      "core.lumen.md#ReadRequest ReadRequest (a read MUST honor after and limit; ignoring one is non-conformant)",
      "core.lumen.md#revisions revisions (a channel factory, as enumerate is)",
      "core.lumen.md#ResourcePage ResourcePage",
      "core.lumen.md#RevisionsCaps RevisionsCaps",
    ],
    run: async (ctx) => {
      const created = await ctx.create("window", ctx.body(ctx.text("window-1")));
      for (const n of [2, 3])
        ctx.okRef(
          await ctx.put(created.id, ctx.writeBody(ctx.body(ctx.text(`window-${n}`)))),
          `put ${n}`,
        );
      const first = ctx.json(
        await ctx.request("GET", `${idPath(created.id)}/-/revisions`, { query: { limit: "1" } }),
        200,
        "revisions?limit=1",
      );
      shape.page(first, "revisions Page", { opening: true });
      requireThat(
        first.items.length === 1,
        `revisions?limit=1 returned ${first.items.length} revisions`,
      );
      requireThat(
        first.channel !== undefined && typeof first.cursor === "string",
        "revisions?limit=1 of three revisions names no channel or carries no cursor",
      );
      const all = await ctx.revisions(created.id, { limit: "1" });
      requireThat(
        all.length === 3 && new Set(all.map((r) => r.id.rev)).size === 3,
        `Walking revisions one at a time gave ${all.length}, not the 3 revisions`,
      );
      // `limit: 0` sends no revisions, always names the channel, and carries no cursor; the
      // channel still holds the whole history (core.lumen.md#revisions, as enumerate).
      const none = ctx.json(
        await ctx.request("GET", `${idPath(created.id)}/-/revisions`, { query: { limit: "0" } }),
        200,
        "revisions?limit=0",
      );
      shape.page(none, "revisions Page", { opening: true });
      requireThat(
        none.items.length === 0 && none.channel !== undefined && none.cursor === undefined,
        "revisions?limit=0 must answer no revisions, the channel and no cursor",
      );
      const held = await ctx.drain(none.channel, undefined, { what: "revisions" });
      requireThat(
        isDeepStrictEqual(
          held.map((r) => r.id.rev),
          all.map((r) => r.id.rev),
        ),
        "The channel revisions?limit=0 opens does not hold the same history, oldest first",
      );
    },
  },
  {
    id: "core.put.created-at",
    needs: W,
    title:
      "createdAt is the resource's birth: a later revision carries the first revision's createdAt",
    cites: [
      "core.lumen.md#rep rep.createdAt (the resource's birth time, denormalized onto every revision)",
      "core.lumen.md#rep rep (createdAt is service-set)",
      "core.lumen.md#export export (a backup keeps createdAt)",
    ],
    run: async (ctx) => {
      const created = await ctx.create("created-at", ctx.body(ctx.text("created-at")));
      const { rep: born } = await ctx.read(created.id);
      requireThat(typeof born.createdAt === "string", "A created resource carries no createdAt");
      // Timestamps may be to the second: the later write is made in a later second.
      await new Promise((r) => setTimeout(r, 1100));
      ctx.okRef(
        await ctx.put(created.id, ctx.writeBody(ctx.body(ctx.text("created-at-2")))),
        "put",
      );
      ctx.okRef(
        await ctx.patch(created.id, [
          {
            op: "replace",
            path: `/body/${esc(ctx.subject.textField)}`,
            value: ctx.text("created-at-3"),
          },
        ]),
        "patch",
      );
      for (const item of await ctx.revisions(created.id))
        requireThat(
          item.createdAt === born.createdAt,
          "A later revision carries another createdAt than the birth",
        );
    },
  },
];
