// The changefeed descriptor, opening page and three cursor transports.
import { isDeepStrictEqual } from "node:util";
import { Violation, requireThat } from "./errors.mjs";
import { idPath, mediaType, parseJson, parseJsonl } from "./http.mjs";
import * as shape from "./contract.mjs";
import { W } from "./writes.mjs";
import { STREAM, CHANGES, nextLink } from "./context.mjs";

const BAD = ["malformed-request", "invalid-parameter"];
// How long a live event may take to arrive once its write is answered. A scope that follows its own feed by looking
// again every second answers well inside it.
const LIVE_MS = 15000;

// Events on an open stream until `found` returns true for one, each checked as an SSE event carrying a ChangeEvent.
async function until(stream, found, what) {
  const seen = [];
  const deadline = Date.now() + LIVE_MS;
  for (;;) {
    const block = await stream.event(Math.max(0, deadline - Date.now()));
    if (block === null)
      throw new Violation(
        `No event for ${what} arrived on the open stream within ${LIVE_MS / 1000} s`,
      );
    if (block === undefined)
      throw new Violation(`The stream ended before the event for ${what} arrived`);
    requireThat(
      typeof block.id === "string" && block.id.length > 0,
      "An SSE event must carry its cursor as its id (D.7)",
    );
    const event = parseJson(block.data, "SSE event data");
    shape.changeEvent(event);
    seen.push({ id: block.id, event });
    if (found(event)) return { seen, hit: seen.at(-1) };
  }
}

const live = (ctx, next, headers = {}) =>
  ctx.http.stream(next, {
    headers: { transport: "sse", Accept: "text/event-stream", ...headers },
  });
const openStream = (s, what) => {
  requireThat(s.status === 200, `${what} answered ${s.status}`);
  requireThat(mediaType(s) === "text/event-stream", `${what} must be text/event-stream`);
  return s;
};

export const feedObligations = [
  {
    id: "core.feed.channel",
    needs: W,
    title: "A bare GET reads the changefeed Stream descriptor, enumerate reads its events",
    cites: [
      "core.lumen.md#Stream Stream (a descriptor bead)",
      "core.lumen.md#enumerate enumerate (opens a Stream)",
      "core.lumen.md#Retention Retention",
    ],
    run: async (ctx) => {
      const stream = ctx.json(await ctx.request("GET", STREAM), 200, "show of the changefeed");
      shape.resource(stream, { what: "The changefeed Stream" });
      requireThat(
        stream.id.id === STREAM && stream.type === "stream",
        "Expected the sys/changes Stream",
      );
      const body = stream.body;
      requireThat(
        shape.isObject(body) && typeof body.memberName === "string" && body.memberName.length > 0,
        "A Stream states its memberName",
      );
      requireThat(
        shape.isObject(body.itemSchema) && typeof body.itemSchema.kind === "string",
        "A Stream names its itemSchema",
      );
      requireThat(
        shape.isObject(body.retention) &&
          ["forever", "window", "compacted"].includes(body.retention.kind),
        "A Stream states its Retention",
      );
      requireThat(
        (body.finite ?? false) === false && (body.delivery ?? "broadcast") === "broadcast",
        "The changefeed is an infinite broadcast Stream",
      );
      const p = ctx.json(
        await ctx.request("GET", CHANGES, { query: { limit: "1" } }),
        200,
        "enumerate of the changefeed",
      );
      shape.page(p, "changefeed Page", { infinite: true });
      requireThat(p.next !== undefined, "The changefeed must provide a continuation");
    },
  },
  {
    id: "core.feed.jsonl",
    needs: W,
    title:
      "pull encodes in jsonl when PullCaps.jsonl says so (the same events, resumable from the same cursor), and refuses it 400 otherwise",
    cites: [
      "core.lumen.md#Transport Transport (jsonl serves the bulk reads, pull among them)",
      "core.lumen.md#pull pull (MUST HONOR transport; 400 on a value not offered)",
      "core.lumen.md#PullCaps PullCaps.jsonl",
      "core.lumen.md#D.7 D.7 application/jsonl",
    ],
    run: async (ctx) => {
      const start = await ctx.headCursor();
      if (!ctx.caps.core.pull.jsonl) {
        const r = await ctx.request("GET", start, { headers: { transport: "jsonl" } });
        ctx.fault(r, 400, BAD, "pull with transport jsonl where PullCaps.jsonl is false");
        return;
      }
      const created = await ctx.create("jsonl", ctx.body(ctx.text("jsonl")));
      const { events } = await ctx.pullToHead(start);
      const bulk = await ctx.request("GET", start, {
        headers: { transport: "jsonl" },
      });
      requireThat(bulk.status === 200, `pull with transport jsonl answered ${bulk.status}`);
      requireThat(
        mediaType(bulk) === "application/jsonl",
        "pull with transport jsonl must be application/jsonl",
      );
      requireThat(nextLink(bulk), "An infinite JSONL response must carry a next link");
      const lines = parseJsonl(bulk.text, "jsonl pull");
      for (const e of lines) shape.changeEvent(e);
      // Other writes may land between the two reads; the bulk read holds every event the page walk saw, in order.
      const ordinals = lines.map((e) => e.ordinal);
      requireThat(
        isDeepStrictEqual(
          ordinals.slice(0, events.length),
          events.map((e) => e.ordinal),
        ),
        "pull as jsonl does not carry the events the page transport does, from the same cursor",
      );
      requireThat(
        lines.some((e) => e.subject?.id === created.id),
        "pull as jsonl lacks the write",
      );
    },
  },
  {
    id: "core.feed.sse",
    needs: W,
    title:
      "pull follows the feed live in sse when PullCaps.sse says so (each event's id a cursor; Last-Event-ID resumes on the same cursor), and refuses it 400 otherwise",
    cites: [
      "core.lumen.md#§2.2 the streaming model (sse is live-only; one Cursor spans page, jsonl and sse)",
      "core.lumen.md#Transport Transport (sse only on a source)",
      "core.lumen.md#pull pull (MUST HONOR transport)",
      "core.lumen.md#pull pull (sse is valid here)",
      "core.lumen.md#PullCaps PullCaps.sse",
      "core.lumen.md#D.7 D.7 text/event-stream (the SSE event id is the cursor; Last-Event-ID resumes after its event)",
    ],
    run: async (ctx) => {
      const start = await ctx.headCursor();
      if (!ctx.caps.core.pull.sse) {
        ctx.fault(
          await ctx.request("GET", start, { headers: { transport: "sse" } }),
          400,
          BAD,
          "pull with transport sse where PullCaps.sse is false",
        );
        return;
      }
      // Include a prior event so ignoring Last-Event-ID cannot pass by chance.
      await ctx.create("prior", ctx.body(ctx.text("prior")));
      const stream = openStream(await live(ctx, start), "pull with transport sse");
      let first;
      try {
        const created = await ctx.create("live", ctx.body(ctx.text("live")));
        first = await until(
          stream,
          (e) => e.subject?.id === created.id,
          "a create made while the stream was open",
        );
        const { hit } = first;
        requireThat(
          hit.event.kind === "created" && hit.event.subject.rev === created.rev,
          "The live event for the create is not Created at the revision the create returned",
        );
        const after = await stream.next(300);
        requireThat(
          after !== undefined,
          "The stream ended at the live edge; sse follows the feed as it grows",
        );
      } finally {
        await stream.close();
      }
      const { seen, hit } = first;
      requireThat(seen.length > 1, "The opening cursor missed the prior event");
      const previous = seen.at(-2).id;
      const again = openStream(
        await live(ctx, start, { "Last-Event-ID": previous }),
        "a reconnect with Last-Event-ID",
      );
      try {
        const block = await again.event(LIVE_MS);
        requireThat(
          block !== null && block !== undefined,
          "A reconnect with Last-Event-ID delivered nothing",
        );
        const event = parseJson(block.data, "SSE event data");
        requireThat(
          event.ordinal === hit.event.ordinal,
          "A reconnect with Last-Event-ID did not resume at the event after it",
        );
      } finally {
        await again.close();
      }
    },
  },
  {
    id: "core.enumerate.json-only",
    needs: W,
    title:
      "the first answer of enumerate and revisions is a JSON Page: they take no transport, and one sent is not read",
    cites: [
      "core.lumen.md#Transport Transport (`transport` is a parameter of `pull` only; enumerate and revisions take none)",
      "core.lumen.md#enumerate enumerate (answers with a Page)",
      "core.lumen.md#enumerate history mirror (answers with a Page)",
    ],
    run: async (ctx) => {
      const created = await ctx.create("json-only", ctx.body(ctx.text("json-only")));
      for (const [what, path] of [
        ["enumerate", "-/enumerate"],
        ["revisions", `sys/revisions/${idPath(created.id)}/-/enumerate`],
      ]) {
        for (const transport of [undefined, "page", "jsonl", "sse"])
          ctx.json(
            await ctx.request("GET", path, {
              headers: transport === undefined ? {} : { transport },
              query: { limit: "1" },
            }),
            200,
            `${what} with transport ${transport ?? "omitted"}`,
          );
      }
    },
  },
  {
    id: "core.enumerate.channel",
    needs: W,
    title: "enumerate answers a retry-safe cursor when more remain or limit is zero",
    cites: [
      "core.lumen.md#enumerate enumerate (no-store and limit)",
      "core.lumen.md#Page Page (no next at the end of a finite sequence)",
      "core.lumen.md#Cursor Cursor (retrying never skips a value)",
    ],
    run: async (ctx) => {
      // Three resources only this run's filter matches, so the enumeration is exactly them.
      const text = ctx.text("channel");
      const ids = [];
      for (const n of [1, 2, 3]) ids.push((await ctx.create(`channel-${n}`, ctx.body(text))).id);
      const where = { where: JSON.stringify([ctx.eq(["body", ctx.subject.textField], text)]) };
      const opening = await ctx.request("GET", "-/enumerate", { query: { ...where, limit: "1" } });
      const first = ctx.json(opening, 200, "enumerate with limit 1");
      shape.page(first, "enumerate Page", { opening: true });
      requireThat(
        /(^|,)\s*no-store\s*(,|$)/i.test(opening.headers["cache-control"] ?? ""),
        "An enumerate answer must carry Cache-Control: no-store",
      );
      requireThat(
        first.items.length === 1 && first.next !== undefined,
        "enumerate with limit 1 over three matches must answer one and a next cursor",
      );
      // Walking the sequence from the cursor reconstructs the set exactly.
      const rest = await ctx.drain(first.next, { limit: 1, what: "enumerate" });
      const walk = [...first.items, ...rest].map((r) => r.id.id);
      requireThat(
        walk.length === 3 && isDeepStrictEqual([...walk].sort(), [...ids].sort()),
        "Walking the enumeration does not give every match exactly once",
      );
      // A mid-walk cursor resumes at the same place: the same suffix, in the same order.
      const mid = ctx.json(
        await ctx.request("GET", first.next, { query: { limit: 1 } }),
        200,
        "pull of the enumeration",
      );
      shape.page(mid, "enumerate window");
      requireThat(
        mid.items.length === 1 && mid.items[0].id.id === walk[1] && mid.next !== undefined,
        "A window of one from the first cursor must be the second member, with a cursor",
      );
      const tail = await ctx.drain(mid.next, { what: "enumerate" });
      requireThat(
        isDeepStrictEqual(
          tail.map((r) => r.id.id),
          walk.slice(2),
        ),
        "Resuming the enumeration from a mid-walk cursor does not give the rest of the walk",
      );
      // A zero limit opens a cursor before the first match.
      const none = ctx.json(
        await ctx.request("GET", "-/enumerate", { query: { ...where, limit: "0" } }),
        200,
        "enumerate with limit 0",
      );
      shape.page(none, "enumerate Page", { opening: true });
      requireThat(
        none.items.length === 0 && none.next !== undefined,
        "enumerate with limit 0 must answer no members and a next cursor",
      );
      const all = await ctx.drain(none.next, { what: "enumerate" });
      requireThat(
        isDeepStrictEqual(all.map((r) => r.id.id).sort(), [...walk].sort()),
        "The cursor enumerate opens with limit 0 does not hold every match",
      );
      // Everything fits: no cursor.
      const whole = ctx.json(
        await ctx.request("GET", "-/enumerate", { query: { ...where, limit: "3" } }),
        200,
        "enumerate with limit 3",
      );
      shape.page(whole, "enumerate Page", { opening: true });
      requireThat(
        whole.items.length === 3 && whole.next === undefined,
        "An answer holding every match must name no cursor",
      );
      ctx.fault(
        await ctx.request("GET", "-/enumerate", { query: { limit: "-1" } }),
        400,
        "invalid-parameter",
        "enumerate with limit -1",
      );
    },
  },
];
