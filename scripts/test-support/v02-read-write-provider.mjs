// A deliberately minimal, in-memory BDP Core 0.2.3 read/write scope, written from
// specs/generated/core.lumen to test the read/write provider kit (../v02-provider-kit/read-write)
// itself. It is not a reference implementation and shares no code with one: versioned, permanent
// ids, one type (`note`), anonymous reads and bearer-token writes.
//
// `variant` switches on one deliberate defect, so the kit can be shown to fail the right
// obligation (see scripts/v02-read-write-provider-kit.node-test.mjs):
//   closedRevisionsCaps  advertises `revisions: {}` (RevisionsCaps lacks `selector`)
//   missing412           ignores a stale If-Match on delete
//   raceTwoWinners       checks guards without serializing the commit
//   reuseTombstone       lets create re-admit a retired id
//   patchMergeFallback   applies a patch sent without Content-Type as merge
//   feedNoChangeEvent    emits an event for a put that changes nothing
//   pinnedReturnsCurrent ignores ?revision=, answering with the current revision
//   acceptProjectedImport  imports a stream marked projected
//   patchTestIgnored     applies a patch whose test operation fails
//   reviveIgnored        answers put with revive on a deleted id 410, as without it
//   importDeletesOthers  completing an import deletes every resource its stream did not carry
//   resumeDropsFilter    resumes a cut export from the cursor's offset, forgetting the where unless it is sent again
//   resumeDropsProjection  resumes a cut export forgetting the select unless it is sent again
//   resumeDropsRevisions resumes a cut revisions export as a current-state one
//   resumeAcceptsDifferentSelection  resumes a cut export under the selection sent, not refusing one that differs
//   reviveFeedUpdated    reports a revive on the changefeed as Updated
//   reviveGuardsSkipped  skips If-Match and precondition on a revive, as it once did
//   numbersRounded       stores a JSON number as the nearest double, silently, instead of refusing it
//   filterRounded        reads a filter's numbers as doubles, so an eq on 2^53 + 1 finds 2^53 instead
//   textNormalized       stores strings NFC-normalized
//   reservedPutOpen, reservedPatchOpen, reservedDeleteOpen, reservedCreateOpen (exact requestedId),
//   reservedCreatePrefixOpen (prefix requestedId)  each take that one write under sys/packages/, which nothing sanctions
//   noAliases            advertises no aliases, so sys/aliases/ is an unsanctioned reserved root
//   aliasesUnadvertisedWritable  advertises no aliases yet still takes writes under sys/aliases/
//   supportedVersionsWithoutVersion  serves a supportedVersions list that leaves out its own version
//   supportedVersionsDuplicate  serves a supportedVersions list that names its own version twice
//   noChangeByBytes      decides a no-change write by serialized bytes, so member order counts
//   camelConditions      advertises EnumerateCaps.conditions camelCased (`isType`)
//   projectionDropsIdentity  drops `id` and `type` when a selector omits them
//   callerProvenanceOpen accepts a call's provenance carrying service-only fields and a principal's basis
//   bareChannelPull      answers a bare GET of /sys/changes with the feed's events, not the channel (#649)
//   jsonlIgnored         answers pull with transport jsonl as a JSON page
//   sseNotLive           answers pull with transport sse as a JSON page
//   sseIgnoresLastEventId  resumes a reconnect from the URL's after, not its Last-Event-ID
//   enumerateJsonl       answers enumerate with transport jsonl as JSON lines (#614)
//   patchLiteralPaths    checks only the paths a patch names, not the representation it produces (#593)
//   importRetiredFault   refuses a whole import 410 for one record onto a retired id (#452)
//   oneShotPartial       advertises a window of 100, applies part of a one-shot import past it, then refuses it
//   absentGuard404       answers a guarded put on an absent id 404, as if put were a patch
//   redeleteGuardRefused refuses a re-delete guarded at the tombstone's revision 412
//   aliasChains          binds an alias whose target is an alias
//   latin1Cursors        makes a history cursor that cannot hold an id outside Latin-1 (500)
//   transactionOnNoChange  says a transaction for a put that changes nothing
//   claimTxnSplit        commits a claimed alias under a transaction of its own
//   eventNoCause         puts events on the changefeed without the request's cause
//   revisionsLimitIgnored  ignores limit on revisions
//   createdAtMoves       stamps each revision with its own time as createdAt
//   putCreates201        answers a creating put 201
//   capabilitiesUnpinned serves /sys/capabilities with no id.rev, as an intrinsic resource
//   enumeratedUnpinned   enumerates resources with no id.rev when the enumeration is the whole scope
//   pinnedChannelStale   answers a get of the channel's descriptor pinned at its rev with another state
//   intrinsicPinnable    answers a get of an Intrinsic resource pinned at its current rev
//   intrinsicNo304       ignores If-None-Match on an Intrinsic resource
// and one conformant variation:
//   perResourceRevs      numbers each resource's revisions 1, 2, 3 (Rev is opaque and per resource)
//
// Each request has a cause (its BDP-Cause, or one minted), stamped on every event it commits, and
// says its transaction (BDP-Transaction) when it made exactly one commit. A put whose note body has
// a `url` of "/<name>" claims sys/aliases/<name> in the same commit.
import http from "node:http";
import { randomUUID } from "node:crypto";
import { isDeepStrictEqual } from "node:util";

const WRITER = "writer-token";
const READONLY_BODY = ["wordCount"];
const COMPUTED_BODY = ["rendered"];
const ENVELOPE = [
  "id",
  "authority",
  "type",
  "body",
  "metadata",
  "provenance",
  "createdAt",
  "storageClass",
  "retired",
];
const SERVICE_SET = ["id", "provenance", "createdAt", "storageClass", "retired"];

export async function startReference({ variant } = {}) {
  const v = (name) => variant === name;
  const writer = "mailto:writer@reference.test";
  let base;
  let revSeq = 0;
  let commitSeq = 0;
  const resources = new Map(); // id -> {revs: [{rep, seq}]}
  const feed = [];
  // Live readers waiting at the feed's edge; a commit wakes them.
  const waiting = new Set();
  const idem = new Map();
  const locks = new Map();

  const capabilities = () => ({
    core: {
      show: { selector: true },
      // RC3.1 ConditionKind: the wire kind, kebab-cased.
      enumerate: {
        conditions: [
          "compare",
          "matches",
          "has",
          "missing",
          v("camelConditions") ? "isType" : "is-type",
        ],
        selector: true,
        sort: false,
        compactFilter: false,
        maxLimit: 100,
      },
      pull: { sse: true, jsonl: true, filter: false, selector: false },
      create: { serverAllocatesId: true, clientProposedId: true, idempotencyKey: true },
      put: { ifRevision: true, ifAbsent: true, precondition: true, revive: true },
      patch: { ifRevision: true, precondition: true },
      delete: { ifRevision: true, precondition: true, dryRun: true },
      revisions: v("closedRevisionsCaps") ? {} : { selector: true },
      export: { revisions: true, selector: true },
      import: v("oneShotPartial")
        ? { historyRestore: true, faithfulRestore: false, window: 100 }
        : { historyRestore: true, faithfulRestore: false },
      call: {},
    },
    scope: {
      storageClasses: ["durable"],
      revisionModel: "versioned",
      idModel: "permanent",
      ...(v("noAliases") || v("aliasesUnadvertisedWritable") ? {} : { aliases: {} }),
    },
  });

  // --- helpers -------------------------------------------------------------
  const now = () => new Date().toISOString().replace(/\.\d+Z$/, "Z");
  const problem = (status, code, detail) => ({ status, code, detail });
  class Fault extends Error {
    constructor(status, code, detail) {
      super(detail);
      this.p = problem(status, code, detail);
    }
  }
  const fail = (status, code, detail) => {
    throw new Fault(status, code, detail);
  };
  const who = (req) => {
    const h = req.headers.authorization;
    if (!h) return { kind: "anonymous" };
    if (h === `Bearer ${WRITER}`) return { kind: "writer", id: writer };
    return { kind: "invalid" };
  };
  const requireWriter = (p) => {
    if (p.kind !== "writer") fail(401, "unauthenticated", "Writes need credentials");
  };
  const withLock = async (id, fn) => {
    if (v("raceTwoWinners")) return fn();
    const prior = locks.get(id) ?? Promise.resolve();
    let release;
    const mine = new Promise((r) => (release = r));
    locks.set(
      id,
      prior.then(() => mine),
    );
    await prior;
    try {
      return await fn();
    } finally {
      release();
    }
  };
  const tick = () => new Promise((r) => setImmediate(r));
  const gap = () => new Promise((r) => setTimeout(r, 25));
  // A representation as it reads: the stored revision with its computed `rendered` member.
  const view = (revRecord) => {
    const rep = structuredClone(revRecord.rep);
    if (rep.body && typeof rep.body === "object" && !rep.retired)
      rep.body.rendered = `<p>${rep.body.title ?? ""}</p>`;
    return rep;
  };
  const aliasTarget = (id) => {
    if (id.startsWith("sys/")) return undefined;
    const a = resources.get(`sys/aliases/${id}`);
    const cur = a?.revs.at(-1)?.rep;
    return cur && !cur.retired ? cur.body.target.id : undefined;
  };
  const validId = (id) =>
    typeof id === "string" &&
    id.length > 0 &&
    !id.split("/").includes("-") &&
    !id.startsWith("bdp/") &&
    !id.startsWith("/");
  // WRITES UNDER A RESERVED ROOT ARE REFUSED BY DEFAULT (core.lumen.md#PathString): this scope
  // sanctions only the alias family, and only while it advertises aliases.
  // A variant opens sys/packages/ to one verb only, so each probe is shown to catch it alone.
  const openVerb = {
    put: "reservedPutOpen",
    patch: "reservedPatchOpen",
    delete: "reservedDeleteOpen",
    exact: "reservedCreateOpen",
    prefix: "reservedCreatePrefixOpen",
  };
  const reserved = (id, verb) =>
    (id.startsWith("bdp/") ||
      (id.startsWith("sys/") && !(id.startsWith("sys/aliases/") && !v("noAliases")))) &&
    !(v(openVerb[verb]) && id.startsWith("sys/packages/"));
  const strip = (body) => {
    if (!body || typeof body !== "object" || Array.isArray(body)) return body;
    const b = structuredClone(body);
    for (const k of [...READONLY_BODY, ...COMPUTED_BODY]) delete b[k];
    return b;
  };
  const withReadonly = (body) =>
    body && typeof body === "object" && !Array.isArray(body) && typeof body.note === "string"
      ? { ...body, wordCount: body.note.split(/\s+/).filter(Boolean).length }
      : body;
  const stateOf = (rep) => ({
    type: rep.type,
    authority: rep.authority,
    body: rep.body,
    metadata: rep.metadata,
    retired: rep.retired === true,
  });
  const callerProvenance = (req) => {
    const raw = req.headers["bdp-provenance"];
    if (!raw) return {};
    let given;
    try {
      given = JSON.parse(raw);
    } catch {
      fail(400, "malformed-request", "BDP-Provenance is not JSON");
    }
    return typeof given.message === "string" ? { message: given.message } : {};
  };
  const commit = (id, rep, kind, req, p, inception = "create", txn = randomUUID()) => {
    let entry = resources.get(id);
    if (!entry) {
      entry = { revs: [] };
      resources.set(id, entry);
    }
    const prev = entry.revs.at(-1)?.rep;
    // perResourceRevs: Rev is an opaque per-resource token (core.lumen.md#Rev), so two resources may share one.
    const rev = v("perResourceRevs") ? String(entry.revs.length + 1) : `r${++revSeq}`;
    const at = now();
    const author = p.id;
    rep.id = { id, rev };
    rep.provenance = {
      principals: author ? [{ id: author, basis: "channel-authenticated", authority: base }] : [],
      inception: kind === "created" ? inception : (prev?.provenance.inception ?? inception),
      committedAt: at,
      ...(prev ? { previousRevision: prev.id.rev } : {}),
      ...callerProvenance(req),
    };
    rep.createdAt = kind === "created" || v("createdAtMoves") ? at : prev.createdAt;
    rep.storageClass = "durable";
    const record = { rep, seq: ++commitSeq };
    entry.revs.push(record);
    const event = {
      kind,
      ordinal: feed.length + 1,
      at,
      transaction: txn,
      ...(v("eventNoCause") ? {} : { cause: req.cause }),
      subject: { id, rev },
      subjectType: rep.type,
    };
    req.txns?.add(txn);
    if (kind === "created") event.representation = rep;
    if (kind === "updated") event.content = { kind: "full", representation: rep };
    if (kind === "deleted") event.provenance = rep.provenance;
    feed.push({ event, id, record });
    for (const wake of waiting) wake();
    waiting.clear();
    return rep;
  };
  const current = (id) => resources.get(id)?.revs.at(-1)?.rep;

  // --- filters (core.lumen.md#listCondition) -------------------------
  const field = (rep, path) => {
    let at = rep;
    for (const k of path) {
      if (at === null || typeof at !== "object" || !Object.hasOwn(at, k)) return { present: false };
      at = at[k];
    }
    return { present: true, value: at };
  };
  const parseFilter = (raw) => {
    let f;
    try {
      // A filter value is read as the store holds it, so an integer beyond 2^53 compares exactly.
      f = JSON.parse(raw, (_key, value, context) =>
        typeof value === "number" && !v("filterRounded")
          ? (exactNumber(value, context.source) ?? value)
          : value,
      );
    } catch {
      fail(400, "invalid-parameter", "Filter is not JSON");
    }
    if (!Array.isArray(f)) fail(400, "invalid-parameter", "Filter must be an array");
    for (const c of f) {
      if (c?.kind !== "is-type" && (!Array.isArray(c?.field) || !ENVELOPE.includes(c.field[0])))
        fail(400, "invalid-parameter", "Filter field root is not an envelope member");
    }
    return f;
  };
  const matches = (c, rep) => {
    // isType names a TypeRef and matches `exact` or `is-a` (core.lumen.md#listCondition). `is-a` reads the
    // type's declared supertypes, and this scope declares no BeadType, so a type is-a only itself.
    if (c.kind === "is-type") {
      if (typeof c.type?.type !== "string" || !["exact", "is-a", undefined].includes(c.match))
        fail(400, "invalid-parameter", "isType takes a TypeRef and matches exact or is-a");
      return rep.type === c.type.type;
    }
    const f = field(rep, c.field);
    if (c.kind === "has") return f.present;
    if (c.kind === "missing") return !f.present;
    if (!f.present) return false;
    if (c.kind === "compare" && c.op === "eq") return isDeepStrictEqual(f.value, c.value);
    if (c.kind === "compare" && c.op === "ne") return !isDeepStrictEqual(f.value, c.value);
    if (c.kind === "matches" && c.using === "substring")
      return typeof f.value === "string" && f.value.includes(c.pattern);
    fail(400, "invalid-parameter", `Unsupported condition ${c.kind}/${c.op ?? c.using}`);
  };
  const queryExpr = (e, rep) => {
    if (e.kind === "all") return e.of.every((x) => queryExpr(x, rep));
    if (e.kind === "any") return e.of.some((x) => queryExpr(x, rep));
    if (e.kind === "not") return !queryExpr(e.expr, rep);
    if (e.kind === "cond") return matches(e.condition, rep);
    fail(400, "malformed-query", "Unknown QueryExpr");
  };

  // Current representations, in id order.
  const currentAll = () =>
    [...resources].sort(([a], [b]) => (a < b ? -1 : 1)).map(([, entry]) => view(entry.revs.at(-1)));
  // `enumerate` and `revisions` open a channel (core.lumen.md#enumerate): the first answer carries
  // up to `limit` values and, when more remain or `limit` is 0, the channel `sys/channels/<n>`
  // holding every value from the first, with the cursor (`<n>.<position>`) where `items` stops. A
  // channel is never changed once opened, and this scope never retires one.
  const channels = new Map();
  const limitOf = (url) => {
    const raw = url.searchParams.get("limit");
    if (raw === null) return undefined;
    if (!/^\d+$/.test(raw)) fail(400, "invalid-parameter", "`limit` is an integer of 0 or more");
    return Math.min(Number(raw), 100);
  };
  const opening = (items, url) => {
    const limit = limitOf(url);
    const n = limit ?? Math.min(items.length, 100);
    if (limit !== 0 && items.length <= n) return { items };
    const id = `sys/channels/${channels.size + 1}`;
    channels.set(id, items);
    return n === 0
      ? { items: [], channel: { id } }
      : { items: items.slice(0, n), channel: { id }, cursor: `${channels.size}.${n}` };
  };
  const firstAnswerGuards = (req, url) => {
    if (url.searchParams.has("from"))
      fail(400, "invalid-parameter", "`from` applies only to a changefeed");
  };
  // pull of a channel enumerate or revisions opened: page, jsonl or a finite sse stream; `after`
  // resumes, no `after` starts at the first value, `from` is refused (core.lumen.md#ReadRequest).
  const pullChannel = (req, url, id) => {
    const items = channels.get(id);
    if (url.searchParams.has("from"))
      fail(400, "invalid-parameter", "`from` applies only to a monotonic stream");
    const n = id.slice("sys/channels/".length);
    let start = 0;
    const after = url.searchParams.get("after");
    if (after !== null) {
      const [of, at] = after.split(".");
      if (of !== n || !/^\d+$/.test(at ?? "")) fail(400, "invalid-parameter", "Unknown cursor");
      start = Number(at);
    }
    const format = req.headers.transport ?? "page";
    if (format === "jsonl")
      return {
        status: 200,
        type: "application/jsonl",
        text: items
          .slice(start)
          .map((r) => `${toJson(r)}\n`)
          .join(""),
      };
    if (format === "sse")
      return {
        status: 200,
        type: "text/event-stream",
        text: items
          .slice(start)
          .map((r, i) => `id: ${n}.${start + i + 1}\ndata: ${toJson(r)}\n\n`)
          .join(""),
      };
    if (format !== "page") fail(400, "invalid-parameter", "Unknown transport");
    const end = Math.min(items.length, start + (limitOf(url) ?? 100));
    return {
      status: 200,
      body:
        end < items.length
          ? { items: items.slice(start, end), cursor: `${n}.${end}` }
          : { items: items.slice(start, end) },
    };
  };

  // --- write primitives ------------------------------------------------------
  // Serializes a stored BigInt as its exact integer text.
  const toJson = (x) =>
    JSON.stringify(x, (_k, val) => (typeof val === "bigint" ? JSON.rawJSON(String(val)) : val));
  // A number's exact decimal value, from its JSON text: "1.0", "1e0" and "1" are one value.
  const exactDecimal = (text) => {
    const m = /^(-?)(\d+)(?:\.(\d+))?(?:[eE]([+-]?\d+))?$/.exec(text);
    if (!m) return text;
    let digits = (m[2] + (m[3] ?? "")).replace(/^0+/, "");
    let exp = Number(m[4] ?? 0) - (m[3] ?? "").length;
    if (digits === "") return "0";
    while (digits.endsWith("0")) {
      digits = digits.slice(0, -1);
      exp += 1;
    }
    return `${m[1]}${digits}e${exp}`;
  };
  // ROUND-TRIP FIDELITY (core.lumen.md#rep): this store holds an integer beyond 2^53 exactly, as a
  // BigInt (core.lumen.md#integer: no magnitude bound), and any other number as a double; it
  // refuses a number it cannot give back exactly (400 validation-failed) rather than round it.
  // A JSON number as this store holds it: a double where that is exact, else a BigInt for an
  // integer, else undefined (a non-integer no double holds exactly).
  const exactNumber = (value, source) => {
    const exact = exactDecimal(source);
    if (exact === exactDecimal(String(value))) return value;
    const [digits, exp] = exact.split("e");
    if (exp !== undefined && Number(exp) >= 0) return BigInt(digits + "0".repeat(Number(exp)));
    return undefined;
  };
  const readJson = (raw) => {
    let inexact = false;
    let parsed;
    try {
      parsed = JSON.parse(raw, (_key, value, context) => {
        if (typeof value === "number" && !v("numbersRounded")) {
          const held = exactNumber(value, context.source);
          if (held !== undefined) return held;
          inexact = true;
        }
        if (typeof value === "string" && v("textNormalized")) return value.normalize("NFC");
        return value;
      });
    } catch {
      fail(400, "malformed-request", "The body is not JSON");
    }
    if (inexact) fail(400, "validation-failed", "A number cannot be stored exactly");
    return parsed;
  };
  // A revive is guarded against the tombstone (core.lumen#put, REVIVE): If-Match against its
  // revision, a precondition against its null body, so `missing` matches and other arms 412.
  const checkGuards = (req, url, cur, onTombstone = false) => {
    const ifMatch = req.headers["if-match"];
    if (ifMatch !== undefined && !(v("missing412") && req.method === "DELETE")) {
      if (!cur || ifMatch !== `"${cur.id.rev}"`)
        fail(412, "revision-mismatch", "The revision is stale");
    }
    const pre = url.searchParams.get("precondition");
    if (pre !== null) {
      const f = parseFilter(pre);
      const state = onTombstone ? { ...cur, body: null } : cur;
      if (!cur || (cur.retired && !onTombstone) || !f.every((c) => matches(c, state)))
        fail(412, "precondition-failed", "The precondition does not hold");
    }
  };
  const create = async (req, _url, p, raw) => {
    requireWriter(p);
    const key = req.headers["idempotency-key"];
    if (key !== undefined && idem.has(key)) {
      const prior = idem.get(key);
      if (prior.raw !== raw)
        fail(400, "invalid-parameter", "Idempotency-Key reused with a different request");
      return prior.response;
    }
    const w = readJson(raw);
    if (!w || typeof w !== "object" || Array.isArray(w))
      fail(400, "malformed-request", "The body is not a WriteBody");
    for (const k of Object.keys(w)) {
      if (SERVICE_SET.includes(k))
        fail(400, "invalid-parameter", `\`${k}\` is service-set and refused on create`);
      if (!["type", "authority", "body", "metadata", "requestedId"].includes(k))
        fail(400, "invalid-parameter", `Undeclared member \`${k}\``);
    }
    if (typeof w.type !== "string" || !Object.hasOwn(w, "body") || w.body === null)
      fail(400, "invalid-parameter", "type and body are required");
    if (w.body && typeof w.body === "object") {
      for (const k of [...READONLY_BODY, ...COMPUTED_BODY])
        if (Object.hasOwn(w.body, k)) fail(400, "invalid-parameter", `\`${k}\` is not writable`);
    }
    let id;
    if (w.requestedId !== undefined) {
      const { kind, value } = w.requestedId ?? {};
      if (kind === "exact") id = value;
      else if (kind === "prefix")
        id = `${String(value).replace(/\/$/, "")}/${randomUUID().slice(0, 8)}`;
      else fail(400, "invalid-parameter", "Unknown requestedId arm");
      if (!validId(id) && !reserved(id, kind)) fail(400, "invalid-parameter", "Invalid id");
      if (reserved(id, kind)) fail(400, "invalid-parameter", "A reserved root");
    } else id = `n/${randomUUID().slice(0, 12)}`;
    const response = await withLock(id, async () => {
      const cur = current(id);
      if (!v("raceTwoWinners")) await tick();
      if ((cur && !(v("reuseTombstone") && cur.retired)) || aliasTarget(id) !== undefined)
        fail(409, "identity-taken", "The id is taken");
      if (v("raceTwoWinners")) await gap();
      const rep = commit(
        id,
        {
          type: w.type,
          ...(w.authority ? { authority: w.authority } : {}),
          body: withReadonly(w.body),
          ...(w.metadata ? { metadata: w.metadata } : {}),
        },
        "created",
        req,
        p,
      );
      return {
        status: 201,
        body: rep.id,
        headers: { Location: new URL(encodeId(id), base).href, ETag: `"${rep.id.rev}"` },
      };
    });
    if (key !== undefined) idem.set(key, { raw, response });
    return response;
  };
  const put = async (req, url, p, id, raw) => {
    requireWriter(p);
    const w = readJson(raw);
    if (!w || typeof w !== "object" || Array.isArray(w))
      fail(400, "malformed-request", "The body is not a WriteBody");
    for (const k of Object.keys(w)) {
      if (k === "requestedId") fail(400, "invalid-parameter", "`requestedId` is create-only");
      if (!ENVELOPE.includes(k)) fail(400, "invalid-parameter", `Undeclared member \`${k}\``);
    }
    if (typeof w.type !== "string" || !Object.hasOwn(w, "body") || w.body === null)
      fail(400, "invalid-parameter", "type and body are required");
    const isAlias = id.startsWith("sys/aliases/");
    if (isAlias) {
      const name = id.slice("sys/aliases/".length);
      const target = w.body?.target?.id;
      if (w.type !== "alias" || typeof target !== "string")
        fail(400, "validation-failed", "An alias body is { target }");
      if (
        !v("aliasChains") &&
        target.startsWith("sys/aliases/") &&
        current(target) &&
        !current(target).retired
      )
        fail(400, "invalid-parameter", "An alias may not name an alias");
      const occupant = current(name);
      if (occupant && !occupant.retired)
        fail(409, "identity-taken", "The name is a live resource id");
    }
    return withLock(id, async () => {
      const cur = current(id);
      if (!v("raceTwoWinners")) await tick();
      if (req.headers["if-none-match"] !== undefined) {
        if (req.headers["if-none-match"] !== "*")
          fail(400, "malformed-request", "Only If-None-Match: * is defined");
        if (cur || (!isAlias && aliasTarget(id) !== undefined))
          fail(409, "identity-taken", "The id is taken");
      }
      const revive = url.searchParams.get("revive") === "true" && !v("reviveIgnored");
      if (cur?.retired && req.headers["if-none-match"] === undefined && !revive)
        fail(410, "resource-erased", "The resource is retired");
      if (
        !cur &&
        v("absentGuard404") &&
        (req.headers["if-match"] !== undefined || url.searchParams.has("precondition"))
      )
        fail(404, "resource-not-found", "No such resource");
      if (!(v("reviveGuardsSkipped") && revive && cur?.retired))
        checkGuards(req, url, cur, revive && cur?.retired === true);
      if (v("raceTwoWinners")) await gap();
      const next = {
        type: w.type,
        ...(w.authority ? { authority: w.authority } : {}),
        body: withReadonly(strip(w.body)),
        ...(w.metadata ? { metadata: w.metadata } : {}),
      };
      const same = v("noChangeByBytes")
        ? toJson(stateOf(next)) === toJson(stateOf(cur ?? {}))
        : isDeepStrictEqual(stateOf(next), stateOf(cur ?? {}));
      if (cur && !cur.retired && same) {
        if (v("feedNoChangeEvent")) {
          const record = resources.get(id).revs.at(-1);
          feed.push({
            event: {
              kind: "updated",
              ordinal: feed.length + 1,
              at: now(),
              transaction: randomUUID(),
              subject: cur.id,
              content: { kind: "full", representation: cur },
            },
            id,
            record,
          });
        }
        if (v("transactionOnNoChange")) req.txns.add(randomUUID());
        return { status: 200, body: cur.id, headers: { ETag: `"${cur.id.rev}"` } };
      }
      // The name its body claims, bound in the same commit: refused when another holds it.
      const name =
        !isAlias &&
        !v("noAliases") &&
        !v("aliasesUnadvertisedWritable") &&
        typeof next.body?.url === "string" &&
        next.body.url.startsWith("/")
          ? next.body.url.slice(1)
          : null;
      const bound = name && current(`sys/aliases/${name}`);
      if (bound && (bound.retired || bound.body.target.id !== id))
        fail(409, "identity-taken", `The name ${name} is taken`);
      if (name && current(name) && name !== id)
        fail(409, "identity-taken", `The name ${name} is a resource's id`);
      const txn = randomUUID();
      const reviving = revive && cur?.retired === true;
      const rep = reviving
        ? commit(id, next, "created", req, p, "revive", txn)
        : commit(id, next, cur ? "updated" : "created", req, p, "create", txn);
      if (reviving && v("reviveFeedUpdated")) {
        const { event } = feed.at(-1);
        event.kind = "updated";
        event.content = { kind: "full", representation: event.representation };
        delete event.representation;
      }
      if (name && !bound)
        commit(
          `sys/aliases/${name}`,
          { type: "alias", body: { target: { id } } },
          "created",
          req,
          p,
          "create",
          v("claimTxnSplit") ? randomUUID() : txn,
        );
      return {
        status: !cur && v("putCreates201") ? 201 : 200,
        body: rep.id,
        headers: { ETag: `"${rep.id.rev}"` },
      };
    });
  };
  const patch = async (req, url, p, id, raw) => {
    requireWriter(p);
    const type = (req.headers["content-type"] ?? "").split(";")[0].trim();
    if (type !== "application/json-patch+json" && !(v("patchMergeFallback") && type === ""))
      fail(415, "malformed-request", "patch takes application/json-patch+json");
    if (req.headers["if-none-match"] !== undefined)
      fail(400, "malformed-request", "patch has no If-None-Match guard");
    const ops = readJson(raw);
    const merge = v("patchMergeFallback") && type === "";
    if (!merge && !Array.isArray(ops)) fail(400, "malformed-request", "A JSON Patch is an array");
    const locked = (ptr) =>
      typeof ptr === "string" &&
      (ptr === "" ||
        ["id", "provenance", "createdAt", "storageClass", "retired"].includes(ptr.split("/")[1]) ||
        [...READONLY_BODY, ...COMPUTED_BODY].some(
          (k) => ptr === `/body/${k}` || ptr.startsWith(`/body/${k}/`),
        ));
    if (!merge)
      for (const op of ops)
        if (locked(op.path) || locked(op.from))
          fail(400, "validation-failed", `\`${op.path}\` is read-only`);
    return withLock(id, async () => {
      const cur = current(id);
      if (!v("raceTwoWinners")) await tick();
      if (!cur) fail(404, "resource-not-found", "No such resource");
      if (cur.retired) fail(410, "resource-erased", "The resource is retired");
      checkGuards(req, url, cur);
      if (v("raceTwoWinners")) await gap();
      if (merge || v("patchLiteralPaths")) {
        const doc = {
          type: cur.type,
          ...(cur.authority ? { authority: cur.authority } : {}),
          body: strip(cur.body),
          ...(cur.metadata ? { metadata: cur.metadata } : {}),
        };
        const patched = merge
          ? { ...doc, body: { ...doc.body, ...ops.body } }
          : applyPatch(doc, ops, fail, v("patchTestIgnored"));
        const next = { ...patched, body: withReadonly(patched.body) };
        if (isDeepStrictEqual(stateOf(next), stateOf(cur)))
          return { status: 200, body: cur.id, headers: { ETag: `"${cur.id.rev}"` } };
        const rep = commit(id, next, "updated", req, p);
        return { status: 200, body: rep.id, headers: { ETag: `"${rep.id.rev}"` } };
      }
      // #593: the patch applies to the representation as it reads (its readonly and computed members included), and the
      // result is checked: a patch that would add, change or remove a non-settable member faults, whatever it names.
      const shown = view(resources.get(id).revs.at(-1));
      const doc = {
        type: cur.type,
        ...(cur.authority ? { authority: cur.authority } : {}),
        body: shown.body,
        ...(cur.metadata ? { metadata: cur.metadata } : {}),
      };
      const patched = applyPatch(doc, ops, fail, v("patchTestIgnored"));
      if (!patched.body || typeof patched.body !== "object" || Array.isArray(patched.body))
        fail(400, "invalid-parameter", "The patched representation has no body");
      for (const k of [...READONLY_BODY, ...COMPUTED_BODY]) {
        if (
          Object.hasOwn(patched.body, k) !== Object.hasOwn(doc.body, k) ||
          !isDeepStrictEqual(patched.body[k], doc.body[k])
        )
          fail(400, "invalid-parameter", `The patch would change \`${k}\`, which is not writable`);
      }
      const next = { ...patched, body: withReadonly(strip(patched.body)) };
      if (isDeepStrictEqual(stateOf(next), stateOf(cur)))
        return { status: 200, body: cur.id, headers: { ETag: `"${cur.id.rev}"` } };
      const rep = commit(id, next, "updated", req, p);
      return { status: 200, body: rep.id, headers: { ETag: `"${rep.id.rev}"` } };
    });
  };
  const del = async (req, url, p, id) => {
    requireWriter(p);
    if (req.headers["if-none-match"] !== undefined)
      fail(400, "malformed-request", "delete has no If-None-Match guard");
    if (url.searchParams.get("cascade") === "true")
      fail(400, "invalid-parameter", "cascade is not offered");
    const dryRun = url.searchParams.get("dryRun") === "true";
    return withLock(id, async () => {
      const cur = current(id);
      if (!v("raceTwoWinners")) await tick();
      if (!cur) fail(404, "resource-not-found", "No such resource");
      if (cur.retired) {
        // The idempotent case: a guard at the tombstone revision holds; another is stale.
        const ifMatch = req.headers["if-match"];
        if (ifMatch !== undefined && (v("redeleteGuardRefused") || ifMatch !== `"${cur.id.rev}"`))
          fail(412, "revision-mismatch", "The revision is stale");
        return {
          status: 200,
          body: { rev: cur.id.rev, cascaded: [], dryRun },
          headers: { ETag: `"${cur.id.rev}"` },
        };
      }
      checkGuards(req, url, cur);
      if (dryRun) return { status: 200, body: { cascaded: [], dryRun: true } };
      if (v("raceTwoWinners")) await gap();
      const rep = commit(
        id,
        {
          type: cur.type,
          ...(cur.authority ? { authority: cur.authority } : {}),
          body: null,
          retired: true,
        },
        "deleted",
        req,
        p,
      );
      return {
        status: 200,
        body: { rev: rep.id.rev, cascaded: [], dryRun: false },
        headers: { ETag: `"${rep.id.rev}"` },
      };
    });
  };

  // --- projection (core.lumen.md#selector, core.lumen.md#ProjectedResource) --------------------------
  // The baseline ?include= / ?omit= (comma-separated JSON Pointers, the leading / optional) or ?select= JSON.
  // `id` and `type` are never dropped.
  const selectorOf = (url) => {
    const pointers = (raw) =>
      raw
        .split(",")
        .filter((x) => x !== "")
        .map((x) => (x.startsWith("/") ? x : `/${x}`));
    if (url.searchParams.has("select")) {
      if (url.searchParams.has("include") || url.searchParams.has("omit"))
        fail(400, "invalid-parameter", "select and the baseline selector are exclusive");
      let sel;
      try {
        sel = JSON.parse(url.searchParams.get("select"));
      } catch {
        fail(400, "invalid-parameter", "select is not JSON");
      }
      return sel;
    }
    const sel = {};
    if (url.searchParams.has("include")) sel.include = pointers(url.searchParams.get("include"));
    if (url.searchParams.has("omit")) sel.omit = pointers(url.searchParams.get("omit"));
    return Object.keys(sel).length ? sel : undefined;
  };
  const project = (rep, sel) => {
    if (!sel) return rep;
    const parts = (ptr) =>
      ptr
        .slice(1)
        .split("/")
        .map((k) => k.replaceAll("~1", "/").replaceAll("~0", "~"));
    let out = structuredClone(rep);
    if (sel.include) {
      out = { id: rep.id, type: rep.type };
      for (const ptr of sel.include) {
        const ks = parts(ptr);
        let from = rep;
        let to = out;
        for (const [i, k] of ks.entries()) {
          if (from === null || typeof from !== "object" || !Object.hasOwn(from, k)) break;
          if (i === ks.length - 1) to[k] = structuredClone(from[k]);
          else to = to[k] ??= {};
          from = from[k];
        }
      }
    }
    for (const ptr of sel.omit ?? []) {
      const ks = parts(ptr);
      if (!v("projectionDropsIdentity") && ks.length === 1 && ["id", "type"].includes(ks[0]))
        continue;
      let at = out;
      for (const k of ks.slice(0, -1)) at = at?.[k];
      if (at && typeof at === "object") delete at[ks.at(-1)];
    }
    return out;
  };

  // --- reads -----------------------------------------------------------------
  const get = (_req, url, _p, rawId) => {
    let id = rawId;
    const headers = {};
    const target = aliasTarget(id);
    if (target !== undefined) {
      id = target;
      headers["Content-Location"] = `/${encodeId(target)}`;
    }
    const seen = resources.get(id)?.revs ?? [];
    if (!seen.length) fail(404, "resource-not-found", "No such resource");
    const revision = v("pinnedReturnsCurrent") ? null : url.searchParams.get("revision");
    let record;
    if (revision !== null) {
      record = seen.find((r) => r.rep.id.rev === revision);
      if (!record) fail(404, "resource-not-found", "No such revision");
    } else {
      record = seen.at(-1);
      if (record.rep.retired && !(v("pinnedReturnsCurrent") && url.searchParams.has("revision")))
        fail(410, "resource-erased", "The resource is retired");
    }
    const sel = selectorOf(url);
    return {
      status: 200,
      body: project(view(record), sel),
      headers: {
        ...headers,
        ETag: sel ? `W/"${record.rep.id.rev}.projected"` : `"${record.rep.id.rev}"`,
      },
    };
  };
  const revisions = (req, url, _p, id) => {
    firstAnswerGuards(req, url);
    if (id === "sys/capabilities" || id === "sys/changes")
      fail(400, "invalid-parameter", "An intrinsic resource keeps no revisions");
    const seen = resources.get(id)?.revs ?? [];
    if (!seen.length) fail(404, "resource-not-found", "No such resource");
    const sel = selectorOf(url);
    if (v("latin1Cursors")) btoa(toJson({ r: id }));
    const window = new URL(url);
    if (v("revisionsLimitIgnored")) window.searchParams.delete("limit");
    return {
      status: 200,
      headers: { "Cache-Control": "no-store" },
      body: opening(
        seen.map((r) => project(view(r), sel)),
        window,
      ),
    };
  };
  const enumerate = (req, url, _p) => {
    if (v("enumerateJsonl") && req.headers.transport === "jsonl") {
      return {
        status: 200,
        type: "application/jsonl",
        text: `${currentAll()
          .map((r) => toJson(r))
          .join("\n")}\n`,
      };
    }
    firstAnswerGuards(req, url);
    const where = url.searchParams.get("where");
    const f = where === null ? [] : parseFilter(where);
    const sel = selectorOf(url);
    const items = currentAll()
      .filter((rep) => f.every((c) => matches(c, rep)))
      .map((rep) => project(rep, sel));
    if (v("enumeratedUnpinned") && where === null) for (const item of items) delete item.id.rev;
    return { status: 200, headers: { "Cache-Control": "no-store" }, body: opening(items, url) };
  };
  // The channel's descriptor (rep<Channel>): a source of ChangeEvents, every one resumable.
  const channel = () => ({
    id: { id: "sys/changes", rev: "channel-1" },
    type: "channel",
    body: {
      memberName: "sys/changes",
      pushSchema: null,
      pullSchema: {
        kind: "json-type",
        jsonSchema: { kind: "inline", text: '{"$ref":"#/components/schemas/ChangeEvent"}' },
      },
      direction: "source",
      retention: { kind: "forever" },
      cardinality: "broadcast",
    },
    storageClass: "intrinsic",
  });
  // The feed's event at index `i`, its representation as it reads.
  const eventAt = (i) => {
    const { event, record } = feed[i];
    const e = structuredClone(event);
    if (e.representation) e.representation = view(record);
    if (e.content?.representation) e.content.representation = view(record);
    return e;
  };
  const position = (cursor) => {
    if (!/^c\d+$/.test(cursor) || Number(cursor.slice(1)) > feed.length)
      fail(400, "invalid-parameter", "Unknown cursor");
    return Number(cursor.slice(1));
  };
  // pull (core.lumen pull, at /sys/changes/-/pull): page, jsonl, or sse; one cursor (`c<events read>`) across the three.
  const pull = (req, url, _p) => {
    if (url.searchParams.has("after") && url.searchParams.has("from"))
      fail(400, "malformed-request", "`after` and `from` are exclusive");
    const format =
      req.headers.transport ?? (req.headers.accept === "text/event-stream" ? "sse" : "page");
    if (!["page", "jsonl", "sse"].includes(format))
      fail(400, "invalid-parameter", "Unknown transport");
    let start = 0;
    const after = url.searchParams.get("after");
    if (after !== null) start = position(after);
    const from = url.searchParams.get("from");
    if (from !== null) {
      if (!/^\d+$/.test(from)) fail(400, "invalid-parameter", "`from` is an ordinal");
      start = Math.max(0, Number(from) - 1);
    }
    const lastEventId = req.headers["last-event-id"];
    if (format === "sse" && lastEventId !== undefined && !v("sseIgnoresLastEventId"))
      start = position(lastEventId);
    if (format === "sse" && !v("sseNotLive")) {
      return {
        status: 200,
        live: (res, closed) => {
          let at = start;
          const send = () => {
            if (closed()) return;
            while (at < feed.length) {
              const e = eventAt(at++);
              res.write(`id: c${at}\ndata: ${toJson(e)}\n\n`);
            }
            if (!closed()) waiting.add(send);
          };
          res.write("retry: 500\n\n");
          send();
        },
      };
    }
    const limit =
      format === "jsonl" && !v("jsonlIgnored")
        ? Infinity
        : Math.min(Number(url.searchParams.get("limit") ?? 100), 100);
    const items = [];
    let at = start;
    while (at < feed.length && items.length < limit) {
      items.push(eventAt(at++));
    }
    if (format === "jsonl" && !v("jsonlIgnored"))
      return {
        status: 200,
        type: "application/jsonl",
        text: items.map((e) => `${toJson(e)}\n`).join(""),
      };
    return {
      status: 200,
      body: { items, cursor: `c${at}`, ...(at >= feed.length ? { head: true } : {}) },
    };
  };
  const exportScope = (req, url, _p) => {
    if (url.searchParams.has("from"))
      fail(400, "invalid-parameter", "`from` applies only to a changefeed");
    // A cut export hands its resume point in BDP-Cursor; the cursor carries the selection (where,
    // the projection and revisions). A resume need not repeat it; one that does must repeat it
    // exactly, compared as decoded JSON, or it faults 400 (core.lumen.md#export).
    const after = url.searchParams.get("after");
    const cut = after === null ? {} : JSON.parse(Buffer.from(after, "base64url").toString());
    const sentWhere = url.searchParams.get("where");
    const sentSel = selectorOf(url);
    const sentHistory = url.searchParams.has("revisions")
      ? url.searchParams.get("revisions") === "true"
      : undefined;
    if (after !== null && !v("resumeAcceptsDifferentSelection")) {
      const differs =
        (sentWhere !== null &&
          (cut.w === null || !isDeepStrictEqual(parseFilter(sentWhere), parseFilter(cut.w)))) ||
        (sentSel !== undefined && !isDeepStrictEqual(sentSel, cut.s ?? undefined)) ||
        (sentHistory !== undefined && sentHistory !== cut.h);
      if (differs)
        fail(400, "invalid-parameter", "A resume must carry the selection its cursor came from");
    }
    // resumeAcceptsDifferentSelection keeps the cursor's selection, but lets any part sent replace it.
    const loose = v("resumeAcceptsDifferentSelection");
    const history =
      after === null
        ? sentHistory === true
        : v("resumeDropsRevisions")
          ? false
          : loose && sentHistory !== undefined
            ? sentHistory
            : cut.h;
    const where =
      after === null || v("resumeDropsFilter") || (loose && sentWhere !== null) ? sentWhere : cut.w;
    const sel =
      after === null || v("resumeDropsProjection") || (loose && sentSel !== undefined)
        ? sentSel
        : (cut.s ?? undefined);
    if (history && where !== null && where !== undefined)
      fail(400, "invalid-parameter", "A revisions export is never filtered");
    if (history && sel !== undefined)
      fail(400, "invalid-parameter", "A revisions export is never projected");
    const f = where === null || where === undefined ? undefined : parseFilter(where);
    let records;
    if (history) {
      records = [];
      for (const [, entry] of resources)
        for (const r of entry.revs) records.push({ seq: r.seq, rep: view(r) });
      records = records.sort((a, b) => a.seq - b.seq).map((r) => r.rep);
    } else {
      records = currentAll();
      if (f) records = records.filter((rep) => f.every((c) => matches(c, rep)));
    }
    const offset = cut.o ?? 0;
    const limit = url.searchParams.has("limit") ? Number(url.searchParams.get("limit")) : Infinity;
    const chunk = records.slice(offset, offset + limit).map((rep) => project(rep, sel));
    const more = offset + chunk.length < records.length;
    const lines = [
      ...(after === null
        ? [
            {
              kind: "export-begin",
              scope: base,
              cursor: `c${feed.length}`,
              ...(f ? { filtered: true } : {}),
              ...(sel ? { projected: true } : {}),
            },
          ]
        : []),
      ...chunk,
      ...(more ? [] : [{ kind: "export-end", count: records.length }]),
    ];
    return {
      status: 200,
      type: "application/jsonl",
      text: `${lines.map((l) => toJson(l)).join("\n")}\n`,
      ...(more
        ? {
            headers: {
              "BDP-Cursor": Buffer.from(
                toJson({
                  o: offset + chunk.length,
                  h: history,
                  w: where ?? null,
                  s: sel ?? null,
                }),
              ).toString("base64url"),
            },
          }
        : {}),
    };
  };
  const importSessions = new Map();
  // A resumable import: absolute ordinals, begin only in the first chunk, end only in the last.
  const importChunk = (req, url, p, raw, importId) => {
    const sess = importSessions.get(importId) ?? { through: 0, applied: 0, conflicted: 0 };
    importSessions.set(importId, sess);
    const from = Number(url.searchParams.get("fromOrdinal") ?? "1");
    const records = raw
      .split("\n")
      .filter((l) => l.trim())
      .map((l) => readJson(l));
    const results = [];
    const conflicts = [];
    let complete = false;
    let imported = 0;
    records.forEach((rec, i) => {
      const ordinal = from + i;
      if (ordinal <= sess.through) {
        results.push({ kind: "deduped", ordinal });
        return;
      }
      if (rec.kind === "export-end") {
        if (rec.count !== sess.applied + sess.conflicted)
          fail(400, "malformed-request", "export-end count disagrees");
        complete = true;
      } else if (rec.kind !== "export-begin") {
        const id = rec.id.id;
        if (resources.has(id)) {
          conflicts.push({ ordinal, id: { id }, reason: "The id is taken" });
          sess.conflicted += 1;
          results.push({ kind: "conflicted", ordinal, id: { id }, reason: "The id is taken" });
          sess.through = ordinal;
          return;
        }
        commit(
          id,
          { type: rec.type, body: withReadonly(strip(rec.body)) },
          "created",
          req,
          p,
          "import",
        );
        sess.applied += 1;
        imported += 1;
      }
      if (rec.kind !== "export-end" || complete) results.push({ kind: "accepted", ordinal });
      sess.through = ordinal;
    });
    return {
      status: 200,
      body: {
        acceptedThrough: sess.through,
        credit: 1000,
        results,
        complete,
        tallies: { imported, skipped: 0, conflicts },
      },
    };
  };
  const importScope = async (req, _url, p, raw) => {
    requireWriter(p);
    const sessionId = _url.searchParams.get("importId");
    if (sessionId) return importChunk(req, _url, p, raw, sessionId);
    const lines = raw.split("\n").filter((l) => l.trim());
    const records = lines.map((l) => readJson(l));
    if (records[0]?.kind !== "export-begin")
      fail(400, "malformed-request", "An import starts with export-begin");
    if (records[0].projected === true && !v("acceptProjectedImport"))
      fail(400, "invalid-parameter", "A projected export cannot seed a scope");
    const end = records.at(-1);
    if (end?.kind !== "export-end") fail(400, "malformed-request", "The stream is truncated");
    const body = records.slice(1, -1);
    if (end.count !== body.length) fail(400, "malformed-request", "export-end count disagrees");
    const results = [{ kind: "accepted", ordinal: 1 }];
    const conflicts = [];
    let imported = 0;
    const fresh = new Set();
    if (v("oneShotPartial") && records.length > 100) {
      for (const rec of body.slice(0, 98))
        commit(
          rec.id.id,
          { type: rec.type, body: withReadonly(strip(rec.body)) },
          "created",
          req,
          p,
          "import",
        );
      fail(400, "limit-exceeded", "A one-shot import holds at most 100 records");
    }
    body.forEach((rec, i) => {
      const ordinal = i + 2;
      const id = rec?.id?.id;
      if (typeof id !== "string" || (resources.has(id) && !fresh.has(id))) {
        const retired = typeof id === "string" && current(id)?.retired === true && !rec.retired;
        if (retired && v("importRetiredFault"))
          fail(410, "resource-erased", "The import names a retired id");
        const reason = retired
          ? `The target ${id} is retired in this scope; a record cannot apply to a spent id`
          : "The id is taken";
        conflicts.push({ ordinal, ...(typeof id === "string" ? { id: { id } } : {}), reason });
        results.push({
          kind: "conflicted",
          ordinal,
          ...(typeof id === "string" ? { id: { id } } : {}),
          reason,
        });
        return;
      }
      fresh.add(id);
      const exists = resources.has(id);
      const next = rec.retired
        ? { type: rec.type, body: null, retired: true }
        : {
            type: rec.type,
            ...(rec.authority ? { authority: rec.authority } : {}),
            body: withReadonly(strip(rec.body)),
            ...(rec.metadata ? { metadata: rec.metadata } : {}),
          };
      commit(id, next, rec.retired ? "deleted" : exists ? "updated" : "created", req, p, "import");
      imported++;
      results.push({ kind: "accepted", ordinal });
    });
    results.push({ kind: "accepted", ordinal: records.length });
    if (v("importDeletesOthers"))
      for (const [id] of [...resources])
        if (id.includes("import-keeps") && !fresh.has(id) && !current(id)?.retired)
          commit(
            id,
            { type: current(id).type, body: null, retired: true },
            "deleted",
            req,
            p,
            "import",
          );
    return {
      status: 200,
      body: {
        acceptedThrough: records.length,
        credit: 1000,
        results,
        complete: true,
        tallies: { imported, skipped: 0, conflicts },
      },
    };
  };
  // The caller's part of provenance (core.lumen.md#CallerProvenance, core.lumen.md#CallerPrincipal): closed.
  const checkCallerProvenance = (given) => {
    const closed = (value, keys, what) => {
      if (!value || typeof value !== "object" || Array.isArray(value))
        fail(400, "invalid-parameter", `${what} must be an object`);
      for (const k of Object.keys(value))
        if (!keys.includes(k))
          fail(400, "invalid-parameter", `${what} carries \`${k}\`, which a caller may not supply`);
    };
    closed(given, ["principals", "message", "metadata"], "provenance");
    if (given.message !== undefined && typeof given.message !== "string")
      fail(400, "invalid-parameter", "provenance.message must be a string");
    if (given.principals !== undefined) {
      if (!Array.isArray(given.principals))
        fail(400, "invalid-parameter", "provenance.principals must be an array");
      for (const principal of given.principals) {
        closed(principal, ["id", "displayName", "roles"], "a principal");
        if (typeof principal.id !== "string" || !/^[A-Za-z][A-Za-z0-9+.-]*:/.test(principal.id))
          fail(400, "invalid-parameter", "A principal id is an absolute URI");
      }
    }
  };
  const call = (_req, _url, _p, op, raw) => {
    const r = readJson(raw);
    if (
      !r ||
      typeof r !== "object" ||
      !Array.isArray(r.arguments) ||
      typeof r.idempotencyKey !== "string"
    )
      fail(400, "invalid-parameter", "A Request has arguments and an idempotencyKey");
    if (!["query", "search"].includes(op)) fail(404, "resource-not-found", "No such operation");
    if (r.provenance !== undefined && !v("callerProvenanceOpen"))
      checkCallerProvenance(r.provenance);
    const args = Object.fromEntries((r.arguments ?? []).map((a) => [a.name, a.value]));
    let value;
    if (op === "query") {
      if (args.where === undefined) fail(400, "invalid-parameter", "query takes where");
      const items = currentAll().filter((rep) => queryExpr(args.where, rep));
      value = { items };
    } else if (op === "search") {
      if (typeof args.text !== "string") fail(400, "invalid-parameter", "search takes text");
      const text = String(args.text ?? "");
      value = currentAll()
        .filter((rep) => !rep.retired && toJson(rep.body).includes(text))
        .slice(0, args.limit ?? 20)
        .map((rep) => ({ resource: rep.id, score: 1 }));
    } else fail(404, "resource-not-found", "No such operation");
    return {
      status: 200,
      body: {
        outcome: { kind: "success", value },
        cause: r.causedBy ?? randomUUID(),
        callId: randomUUID(),
      },
    };
  };

  // --- routing ---------------------------------------------------------------
  const route = async (req, url, raw) => {
    const p = who(req);
    if (p.kind === "invalid") fail(401, "unauthenticated", "Unknown credentials");
    const path = url.pathname.slice(1);
    const fence =
      path.lastIndexOf("/-/") >= 0 ? path.lastIndexOf("/-/") : path.startsWith("-/") ? -1 : -2;
    const left = fence >= 0 ? path.slice(0, fence) : "";
    const action = fence === -2 ? undefined : fence === -1 ? path.slice(2) : path.slice(fence + 3);
    const decode = (s) => s.split("/").map(decodeURIComponent).join("/");
    const m = req.method;
    if (action !== undefined) {
      if (fence === -1 && action === "create" && m === "POST") return create(req, url, p, raw);
      if (fence === -1 && action === "enumerate" && m === "GET") return enumerate(req, url, p);
      if (fence === -1 && action === "export" && m === "GET") return exportScope(req, url, p);
      if (fence === -1 && action === "import" && m === "POST") return importScope(req, url, p, raw);
      if (fence >= 0 && action === "revisions" && m === "GET")
        return revisions(req, url, p, decode(left));
      if (fence >= 0 && left === "sys/changes" && action === "pull" && m === "GET")
        return pull(req, url, p);
      if (fence >= 0 && channels.has(decode(left)) && action === "pull" && m === "GET")
        return pullChannel(req, url, decode(left));
      if (fence >= 0 && left === "sys/changes" && action === "push")
        fail(405, "channel-not-pushable", "The changefeed is a source");
      // An installed member is called at its own address (core.lumen.md#PathString, core.lumen.md#call).
      if (
        fence >= 0 &&
        action === "call" &&
        m === "POST" &&
        left.startsWith("sys/packages/stdlib/")
      )
        return call(req, url, p, left.slice("sys/packages/stdlib/".length), raw);
      fail(404, "resource-not-found", "Unknown action");
    }
    if (path === "" && m === "GET") {
      return {
        status: 200,
        body: {
          version: "0.2.3",
          revision: "aa9bf97819675653868ba40c2fbb0208e0fc7b9e",
          // One entry per version spoken, `version` among them (core.lumen.md#SupportedVersion).
          supportedVersions: [
            {
              version: v("supportedVersionsWithoutVersion") ? "0.2.2" : "0.2.3",
              spec: "https://github.com/gastownhall/bdp/blob/aa9bf97819675653868ba40c2fbb0208e0fc7b9e/specs/src/core/core.lumen.md",
            },
            ...(v("supportedVersionsDuplicate")
              ? [
                  {
                    version: "0.2.3",
                    spec: "https://github.com/gastownhall/bdp/blob/main/specs/src/core/core.lumen.md",
                  },
                ]
              : []),
          ],
          scope: base,
          base,
          links: { serviceMeta: `${base}sys/capabilities`, changes: `${base}sys/changes` },
        },
      };
    }
    // The capabilities and the channel are intrinsic, and each carries a rev (core.lumen.md#rep).
    // A pinned get of one is refused, and If-None-Match at that rev is 304 (core.lumen.md#StorageClass).
    const intrinsicRead = (rep) => {
      const at = url.searchParams.get("revision");
      if (at !== null && !(v("intrinsicPinnable") && at === rep.id.rev))
        fail(400, "invalid-parameter", "An intrinsic resource is not pinnable");
      if (!v("intrinsicNo304") && req.headers["if-none-match"] === `"${rep.id.rev}"`)
        return { status: 304 };
      return { status: 200, body: rep };
    };
    if (path === "sys/capabilities" && m === "GET") {
      const unpinned = v("capabilitiesUnpinned");
      return intrinsicRead({
        id: { id: "sys/capabilities", ...(unpinned ? {} : { rev: "caps-1" }) },
        type: "capabilities",
        body: capabilities(),
        storageClass: "intrinsic",
      });
    }
    if (path === "sys/changes" && m === "GET") {
      if (v("bareChannelPull")) return pull(req, url, p);
      if (v("pinnedChannelStale") && url.searchParams.has("revision")) {
        const stale = channel();
        return { status: 200, body: { ...stale, body: { ...stale.body, direction: "sink" } } };
      }
      return intrinsicRead(channel());
    }
    const id = decode(path);
    if (m === "GET") return get(req, url, p, id);
    const target = id.startsWith("sys/aliases/") ? id : (aliasTarget(id) ?? id);
    const verb = m.toLowerCase();
    if (!validId(target) && !reserved(target, verb)) fail(400, "invalid-parameter", "Invalid id");
    if (reserved(target, verb)) fail(400, "invalid-parameter", "A reserved root");
    if (m === "PUT") return put(req, url, p, target, raw);
    if (m === "PATCH") return patch(req, url, p, target, raw);
    if (m === "DELETE") return del(req, url, p, target);
    fail(405, "capability-not-supported", "Method not offered");
  };

  const server = http.createServer(async (req, res) => {
    const chunks = [];
    for await (const c of req) chunks.push(c);
    const raw = Buffer.concat(chunks).toString("utf8");
    const url = new URL(req.url, base);
    req.cause = req.headers["bdp-cause"] ?? randomUUID();
    req.txns = new Set();
    let out;
    try {
      out = await route(req, url, raw);
    } catch (error) {
      if (!(error instanceof Fault)) {
        out = {
          status: 500,
          body: { type: "about:blank", title: "Internal error", status: 500, detail: error.stack },
        };
        out.type = "application/problem+json";
      } else {
        const { status, code, detail } = error.p;
        out = {
          status,
          type: "application/problem+json",
          body: {
            type: `tag:bdp.dev,2026:problem/${code}`,
            title: code,
            status,
            code,
            retry: status === 412 || status === 409 ? "after-state-change" : "never",
            detail,
          },
        };
        if (status === 401) out.headers = { "WWW-Authenticate": "Bearer" };
      }
    }
    if (out.live) {
      res.writeHead(200, {
        "Content-Type": "text/event-stream",
        "Cache-Control": "no-store",
        "BDP-Cause": req.cause,
      });
      let closed = false;
      res.on("close", () => (closed = true));
      out.live(res, () => closed);
      return;
    }
    const text = out.text ?? toJson(out.body);
    // The request's cause, always; its transaction where it made exactly one commit (core.lumen D.6).
    const txn = req.txns.size === 1 ? { "BDP-Transaction": [...req.txns][0] } : {};
    res.writeHead(out.status, {
      "Content-Type": out.type ?? "application/json",
      "BDP-Cause": req.cause,
      ...txn,
      ...(out.headers ?? {}),
    });
    res.end(text);
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  base = `http://127.0.0.1:${server.address().port}/`;
  return {
    url: base,
    token: WRITER,
    principal: writer,
    close: () =>
      new Promise((r) => {
        server.closeAllConnections();
        server.close(r);
      }),
  };
}

// The kit's adapter shape (scripts/v02-provider-kit.mjs --provider): {scope, authorization, cleanup}.
export async function serveReadWriteFixture(variant) {
  const server = await startReference({ variant });
  return { scope: server.url, authorization: `Bearer ${server.token}`, cleanup: server.close };
}

// An adapter for the CLI's --provider flag.
export const provision = () => serveReadWriteFixture();

function encodeId(id) {
  return id.split("/").map(encodeURIComponent).join("/");
}

// RFC 6902 over the root-addressed representation.
function applyPatch(doc, ops, fail, ignoreTest = false) {
  const out = structuredClone(doc);
  const parts = (ptr) =>
    ptr === ""
      ? []
      : ptr
          .slice(1)
          .split("/")
          .map((s) => s.replaceAll("~1", "/").replaceAll("~0", "~"));
  const parentOf = (ptr) => {
    const ks = parts(ptr);
    let at = out;
    for (const k of ks.slice(0, -1)) {
      if (at === null || typeof at !== "object" || !Object.hasOwn(at, k))
        fail(400, "validation-failed", `No path ${ptr}`);
      at = at[k];
    }
    return [at, ks.at(-1)];
  };
  const read = (ptr) => {
    let at = out;
    for (const k of parts(ptr)) {
      if (at === null || typeof at !== "object" || !Object.hasOwn(at, k))
        fail(400, "validation-failed", `No path ${ptr}`);
      at = at[k];
    }
    return at;
  };
  for (const op of ops) {
    if (!op || typeof op.path !== "string")
      fail(400, "malformed-request", "A patch op needs a path");
    if (op.op === "add" || op.op === "replace") {
      const [parent, key] = parentOf(op.path);
      if (op.op === "replace" && !Object.hasOwn(parent, key))
        fail(400, "validation-failed", `No path ${op.path}`);
      if (Array.isArray(parent))
        parent.splice(
          key === "-" ? parent.length : Number(key),
          op.op === "replace" ? 1 : 0,
          op.value,
        );
      else parent[key] = op.value;
    } else if (op.op === "remove") {
      const [parent, key] = parentOf(op.path);
      if (!Object.hasOwn(parent, key)) fail(400, "validation-failed", `No path ${op.path}`);
      if (Array.isArray(parent)) parent.splice(Number(key), 1);
      else delete parent[key];
    } else if (op.op === "copy" || op.op === "move") {
      const value = structuredClone(read(op.from));
      if (op.op === "move") {
        const [parent, key] = parentOf(op.from);
        delete parent[key];
      }
      const [parent, key] = parentOf(op.path);
      parent[key] = value;
    } else if (op.op === "test") {
      if (!ignoreTest && !isDeepStrictEqual(read(op.path), op.value))
        fail(412, "precondition-failed", "test failed");
    } else fail(400, "malformed-request", `Unknown op ${op.op}`);
  }
  return out;
}
