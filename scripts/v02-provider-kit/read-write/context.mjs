// Shared helpers for the obligations: the fault (Problem) check every refusal passes through,
// fresh ids under the run's own prefix, and the write primitives as the spec's HTTP binding
// defines them (core.lumen Appendix D). A reason never repeats a value the provider sent: it says
// what was expected, and names only the checker's own ids, the HTTP status and Core's closed
// ProblemCode register.
import { randomUUID } from "node:crypto";
import { isDeepStrictEqual } from "node:util";
import { HarnessError, NotApplicable, Violation, requireThat } from "./errors.mjs";
import { idPath, mediaType, parseJson, stringifyJson } from "./http.mjs";
import * as shape from "./contract.mjs";

// The changefeed's events are read with `pull` at the action fence; the bare channel is its
// descriptor (core.lumen:802-805 pull, #649).
export const CHANNEL = "sys/changes";
export const PULL = `${CHANNEL}/-/pull`;

export const defaultSubject = {
  // The resource type and body the checker writes. A real scope supplies its own (see
  // docs/v02-read-write-provider-kit.md); this one matches the test fixture's `note`.
  type: "note",
  idPrefix: "provider-kit/",
  body: { title: "", note: "Written by the read/write provider kit." },
  // A string body field the checker owns: unique values go here.
  textField: "title",
  // A body field that may be omitted, to observe that put replaces wholesale.
  optionalField: "note",
  // Body properties the type declares `readonly` / `computed` (core.lumen:218, rep: the access
  // modes), as JSON Pointers over the representation.
  readonlyPointers: ["/body/wordCount"],
  computedPointers: ["/body/rendered"],
  // An operation the scope installs, and arguments it accepts, for the call obligations: Core no
  // longer discovers operations (core.lumen:1131-1134).
  // `operation` is its path from the root, with no short form (core.lumen.md#call): an installed
  // member is at sys/packages/<binding>/<memberName> (core.lumen.md#PathString), the binding the scope's own. The
  // default is the standard library's search under its default binding, where the read-only
  // profile and the test scope have it; `stdlib/search` is not an address (gastownhall/bdp#727).
  call: {
    operation: "sys/packages/stdlib/search",
    arguments: [{ name: "text", value: "provider-kit" }],
  },
  // A write that commits two resources together: a body whose `field` is `prefix` + a name also
  // binds sys/aliases/<name> in the same commit. Absent: core.transaction.shared is not applicable.
  claim: { field: "url", prefix: "/" },
  // A body field that may hold an integer of any magnitude, for the eq filter on an integer beyond
  // 2^53. Absent: core.filter.eq-large-integer is not applicable.
  integerField: "count",
};

const subjectKeys = [
  "type",
  "authority",
  "idPrefix",
  "body",
  "textField",
  "optionalField",
  "readonlyPointers",
  "computedPointers",
  "call",
  "claim",
  "integerField",
];

// A subject states what the scope's type needs; nothing is inherited from the fixture's subject
// above except the id prefix.
export function normalizeSubject(given) {
  if (given === undefined) return structuredClone(defaultSubject);
  if (given === null || typeof given !== "object" || Array.isArray(given))
    throw new HarnessError("The subject must be a JSON object");
  for (const key of Object.keys(given))
    if (!subjectKeys.includes(key))
      throw new HarnessError("The subject carries an undefined member");
  const subject = {
    idPrefix: "provider-kit/",
    readonlyPointers: [],
    computedPointers: [],
    ...given,
  };
  for (const key of ["type", "body", "textField"])
    if (subject[key] === undefined) throw new HarnessError("The subject lacks a required member");
  if (subject.body === null || typeof subject.body !== "object" || Array.isArray(subject.body))
    throw new HarnessError("The subject body must be a JSON object");
  if (!subject.idPrefix.endsWith("/"))
    throw new HarnessError("The subject idPrefix must end with /");
  return subject;
}

const pointerParts = (pointer) =>
  pointer === ""
    ? []
    : pointer
        .slice(1)
        .split("/")
        .map((p) => p.replaceAll("~1", "/").replaceAll("~0", "~"));

export function createContext({ http, subject, concurrency, maxPages }) {
  const runId = `${new Date()
    .toISOString()
    .replace(/[-:.TZ]/g, "")
    .slice(0, 14)}-${randomUUID().slice(0, 8)}`;
  const ctx = {
    http,
    subject,
    concurrency,
    maxPages,
    runId,
    caps: undefined,
    created: new Set(),
    exactIds: undefined,
    counter: 0,
  };

  // An id in a reason: the checker's own, or not repeated.
  ctx.own = (id) =>
    typeof id === "string" && id.startsWith(`${subject.idPrefix}${runId}/`)
      ? id
      : "a provider-allocated id";
  ctx.fresh = (name) => `${subject.idPrefix}${runId}/${name}-${++ctx.counter}`;
  ctx.text = (name) => `bdp-conformance ${runId} ${name} ${++ctx.counter}`;
  ctx.body = (text, overlay = {}) => ({
    ...structuredClone(subject.body),
    [subject.textField]: text,
    ...overlay,
  });

  // The authored part of a body: what a writer controls, without the
  // service-set `readonly`/`computed` properties.
  ctx.authored = (body) => {
    if (body === null || typeof body !== "object") return body;
    const holder = { body: structuredClone(body) };
    for (const pointer of [...subject.readonlyPointers, ...subject.computedPointers]) {
      const parts = pointerParts(pointer);
      let at = holder;
      for (const p of parts.slice(0, -1)) at = at?.[p];
      if (at && typeof at === "object") delete at[parts.at(-1)];
    }
    return holder.body;
  };
  ctx.sameAuthored = (a, b) => isDeepStrictEqual(ctx.authored(a), ctx.authored(b));

  ctx.request = (method, path, init) => http.request(method, path, init);

  ctx.json = (response, statuses = [200], what = "response") => {
    const expected = Array.isArray(statuses) ? statuses : [statuses];
    if (!expected.includes(response.status)) {
      let code = "";
      if (mediaType(response) === "application/problem+json") {
        try {
          const p = JSON.parse(response.text);
          if (shape.problemCodes.includes(p.code)) code = ` ${p.code}`;
        } catch {}
      }
      throw new Violation(
        `Expected ${expected.join(" or ")} for the ${what}, got ${response.status}${code}`,
      );
    }
    requireThat(mediaType(response) === "application/json", `The ${what} must be application/json`);
    return parseJson(response.text, what);
  };

  // Every refusal: the status, application/problem+json, a valid Problem,
  // and (where the spec names one) the code.
  ctx.fault = (response, statuses, codes, what = "request", { registered = true } = {}) => {
    const expected = Array.isArray(statuses) ? statuses : [statuses];
    requireThat(
      expected.includes(response.status),
      `Expected ${expected.join(" or ")} refusing the ${what}, got ${response.status}`,
    );
    requireThat(
      mediaType(response) === "application/problem+json",
      `The refusal of the ${what} must be application/problem+json`,
    );
    const p = parseJson(response.text, `Problem for the ${what}`);
    shape.problem(p, response.status, { registered });
    if (codes !== undefined) {
      const want = Array.isArray(codes) ? codes : [codes];
      requireThat(
        want.includes(p.code),
        `The refusal of the ${what} carries ${shape.problemCodes.includes(p.code) ? `code \`${p.code}\`` : "another code"}, expected ${want.map((c) => `\`${c}\``).join(" or ")}`,
      );
    }
    return p;
  };

  ctx.get = (id, { revision, headers } = {}) =>
    ctx.request("GET", idPath(id), { query: { revision }, headers });
  ctx.read = async (id, options = {}) => {
    const r = await ctx.get(id, options);
    const rep = ctx.json(r, 200, `get of ${ctx.own(id)}`);
    shape.resource(rep, { what: `Representation of ${ctx.own(id)}` });
    return { rep, response: r };
  };

  ctx.writeBody = (body, extra = {}) => ({
    type: subject.type,
    ...(subject.authority ? { authority: subject.authority } : {}),
    body,
    ...extra,
  });

  ctx.createRaw = (writeBody, headers = {}) =>
    ctx.request("POST", "-/create", { body: writeBody, headers });

  // Admit a new resource as the writer, by proposed id where the scope honors
  // one (so the id carries the run's prefix), else server-allocated.
  ctx.create = async (name, body, { headers = {} } = {}) => {
    const caps = ctx.caps.core.create;
    if (caps.clientProposedId && ctx.exactIds !== false) {
      const id = ctx.fresh(name);
      const r = await ctx.createRaw(
        ctx.writeBody(body, { requestedId: { kind: "exact", value: id } }),
        headers,
      );
      if (r.status === 400 && caps.serverAllocatesId && ctx.exactIds === undefined) {
        // An advertising scope MAY decline the `exact` arm (core.lumen.md#create).
        ctx.exactIds = false;
      } else {
        const created = ctx.json(r, 201, `create of ${id}`);
        shape.ref(created, { pinned: true, what: "create result" });
        requireThat(
          created.id === id,
          `create with requestedId exact \`${id}\` returned another id`,
        );
        ctx.exactIds = true;
        ctx.created.add(created.id);
        return created;
      }
    }
    if (!caps.serverAllocatesId)
      throw new NotApplicable("create neither honors an exact requestedId nor allocates ids");
    const r = await ctx.createRaw(ctx.writeBody(body), headers);
    const created = ctx.json(r, 201, "create");
    shape.ref(created, { pinned: true, what: "create result" });
    ctx.created.add(created.id);
    return created;
  };

  ctx.put = (id, writeBody, { headers = {}, query } = {}) =>
    ctx.request("PUT", idPath(id), { body: writeBody, headers, query });
  ctx.patch = (
    id,
    ops,
    { headers = {}, query, contentType = "application/json-patch+json" } = {},
  ) =>
    ctx.request("PATCH", idPath(id), {
      body:
        contentType === null ? new TextEncoder().encode(stringifyJson(ops)) : stringifyJson(ops),
      headers: contentType === null ? headers : { "Content-Type": contentType, ...headers },
      query,
    });
  ctx.delete = (id, { headers = {}, query } = {}) =>
    ctx.request("DELETE", idPath(id), { headers, query });
  ctx.ifMatch = (rev) => ({ "If-Match": `"${rev}"` });

  ctx.okRef = (response, what) => {
    const result = ctx.json(response, 200, what);
    shape.ref(result, { pinned: true, what: `${what} result` });
    return result;
  };

  // `enumerate` and `revisions` OPEN A CHANNEL over a finite sequence (core.lumen.md#enumerate,
  // core.lumen.md#Enumerable): the first answer is a Page of the first values and, when more remain
  // (or `limit` is 0), the `channel` holding every value from the first and the `cursor` where
  // `items` stops. The rest is pulled from the channel (core.lumen.md#pull); its last window
  // carries no cursor. `pullLimit` sizes each window of the channel.
  ctx.pullChannel = (channel, { after, limit } = {}) =>
    ctx.request("GET", `${idPath(channel.id)}/-/pull`, { query: { after, limit } });
  ctx.drain = async (channel, after, { limit, what = "channel", check = () => {} } = {}) => {
    const items = [];
    for (let n = 0; n < maxPages; n++) {
      const p = ctx.json(await ctx.pullChannel(channel, { after, limit }), 200, `pull of ${what}`);
      shape.page(p, `${what} window`);
      for (const item of p.items) check(item);
      requireThat(
        p.items.length > 0 || p.cursor === undefined,
        `A window of ${what} that delivers nothing must be its end, with no cursor`,
      );
      items.push(...p.items);
      if (p.cursor === undefined) return items;
      after = p.cursor;
    }
    throw new HarnessError(`${what} exceeded the page bound`);
  };
  ctx.opened = async (path, query = {}, { what = path, check = () => {}, pullLimit } = {}) => {
    const first = ctx.json(await ctx.request("GET", path, { query }), 200, what);
    shape.page(first, `${what} Page`, { opening: true });
    for (const item of first.items) check(item);
    if (first.enumerator === undefined) {
      requireThat(
        first.cursor === undefined,
        `${what} carries a cursor but names no channel to resume it on`,
      );
      return { first, items: first.items };
    }
    requireThat(
      first.items.length === 0 || first.cursor !== undefined,
      `${what} names a channel past its items but no cursor where they stop`,
    );
    const rest = await ctx.drain(first.enumerator, first.cursor, {
      limit: pullLimit ?? query.limit,
      what: `${what} channel`,
      check,
    });
    return { first, items: [...first.items, ...rest] };
  };

  ctx.revisions = async (id, query = {}) =>
    (
      await ctx.opened(`${idPath(id)}/-/revisions`, query, {
        what: `revisions of ${ctx.own(id)}`,
        check: (item) => shape.resource(item, { what: `revision of ${ctx.own(id)}` }),
      })
    ).items;

  // Walk a feed from `after` (or the start) to its head. A live source always
  // carries a cursor, at head too (Page core.lumen.md#Page).
  ctx.pullToHead = async (after, query = {}) => {
    const events = [];
    let cursor = after;
    for (let n = 0; n < maxPages; n++) {
      const r = await ctx.request("GET", PULL, { query: { ...query, after: cursor } });
      const p = ctx.json(r, 200, "pull of /sys/changes/-/pull");
      shape.page(p, "changefeed Page");
      for (const e of p.items) shape.changeEvent(e);
      events.push(...p.items);
      requireThat(
        typeof p.cursor === "string",
        "A changefeed page must always carry a cursor (a live source)",
      );
      if (p.head === true) return { events, cursor: p.cursor };
      requireThat(p.items.length > 0 || p.cursor !== cursor, "A changefeed page made no progress");
      cursor = p.cursor;
    }
    throw new HarnessError("pull exceeded the page bound");
  };

  ctx.enumerate = async (where, extra = {}) =>
    (
      await ctx.opened(
        "-/enumerate",
        { where: where === undefined ? undefined : stringifyJson(where), ...extra },
        { what: "enumerate" },
      )
    ).items;

  // The changefeed's head, walked once from the start and then from where the last walk ended.
  let head;
  ctx.headCursor = async () => {
    ({ cursor: head } = await ctx.pullToHead(head));
    return head;
  };

  ctx.eq = (field, value) => ({ kind: "compare", field, op: "eq", value });

  return ctx;
}
