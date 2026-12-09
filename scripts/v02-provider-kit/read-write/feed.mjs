// Core 0.2.3 — the changefeed as a channel, read on its three
// transports. `pull` rides the action fence, `GET /{channel}/-/pull`, and a
// bare `GET /{channel}` is a `get` of the channel's descriptor (#649). A live
// source admits `page`, `jsonl` and `sse`, and one Cursor spans the three; the
// SSE event id is the cursor, so a reconnect's `Last-Event-ID` resumes exactly
// as `after` (D.7). What a scope advertises in PullCaps it must honor, and
// what it does not it must refuse 400 (ReadRequest, MUST HONOR). The windowed
// resource reads, `list` and `revisions`, are `page` only (#614).
import { isDeepStrictEqual } from "node:util";
import { Violation, requireThat } from "./errors.mjs";
import { mediaType, parseJson, parseJsonl } from "./http.mjs";
import * as shape from "./contract.mjs";
import { W } from "./writes.mjs";
import { CHANNEL, PULL } from "./context.mjs";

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

const live = (ctx, query, headers = {}) =>
  ctx.http.stream(PULL, {
    query,
    headers: { format: "sse", Accept: "text/event-stream", ...headers },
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
    title:
      "The changefeed is a channel: a bare GET reads its descriptor (rep<Channel>), its events are pulled at the action fence, and a source takes no push",
    cites: [
      "core.lumen.md#pull pull (rides the action fence at GET /{channel}/-/pull; a bare GET /{channel} is a get of the descriptor)",
      "core.lumen.md#push push (POST /{channel}/-/push)",
      "core.lumen.md#Channel Channel (direction and the two schemas constrain each other)",
      "core.lumen.md#PackageMember PackageMember (a Channel is one, and states its memberName)",
      "core.lumen.md#BeadSchema BeadSchema (its wire form is the internally tagged union)",
      "core.lumen.md#Retention Retention",
      "core.lumen.md#§3.2 (the changefeed at /sys/changes)",
      "core.lumen.md#D.8 D.8 405 channel-not-pushable",
    ],
    run: async (ctx) => {
      const channel = ctx.json(
        await ctx.request("GET", CHANNEL),
        200,
        "get of the changefeed channel",
      );
      shape.resource(channel, { what: "The changefeed channel" });
      requireThat(channel.id.id === CHANNEL, `The channel's id is not ${CHANNEL}`);
      requireThat(
        !Object.hasOwn(channel, "items"),
        "A bare GET of the channel returned a page of events, not its descriptor",
      );
      const body = channel.body;
      requireThat(shape.isObject(body), "A Channel body is an object");
      requireThat(
        ["source", "duplex"].includes(body.direction),
        "The changefeed's direction is neither source nor duplex, as a feed one pulls is",
      );
      requireThat(
        typeof body.memberName === "string" && body.memberName.length > 0,
        "A Channel is a PackageMember and states its memberName",
      );
      requireThat(
        shape.isObject(body.pullSchema) && typeof body.pullSchema.kind === "string",
        "A source channel names what pull delivers (pullSchema), a BeadSchema",
      );
      if (body.direction === "source")
        requireThat(
          body.pushSchema === null || body.pushSchema === undefined,
          "A source channel has no pushSchema",
        );
      requireThat(
        shape.isObject(body.retention) &&
          ["forever", "window", "compacted"].includes(body.retention.kind),
        "A Channel states its Retention",
      );
      requireThat(
        ["single", "broadcast"].includes(body.cardinality),
        "A Channel states its cardinality",
      );
      const p = ctx.json(
        await ctx.request("GET", PULL, { query: { limit: "1" } }),
        200,
        "pull at the action fence",
      );
      shape.page(p, "changefeed Page");
      if (body.direction === "source") {
        const pushed = await ctx.request("POST", `${CHANNEL}/-/push`, {
          body: "{}\n",
          headers: { "Content-Type": "application/jsonl" },
        });
        ctx.fault(
          pushed,
          405,
          ctx.caps.core.push
            ? "channel-not-pushable"
            : ["channel-not-pushable", "capability-not-supported"],
          "push to a source channel",
        );
      }
    },
  },
  {
    id: "core.feed.jsonl",
    needs: W,
    title:
      "pull encodes in jsonl when PullCaps.jsonl says so (the same events, resumable from the same cursor), and refuses it 400 otherwise",
    cites: [
      "core.lumen.md#Transport Transport (jsonl serves the bulk reads, pull among them)",
      "core.lumen.md#ReadRequest ReadRequest (MUST HONOR format; 400 on a value not offered)",
      "core.lumen.md#PullCaps PullCaps.jsonl",
      "core.lumen.md#D.7 D.7 application/jsonl",
    ],
    run: async (ctx) => {
      const r = await ctx.request("GET", PULL, {
        headers: { format: "jsonl" },
        query: { after: undefined },
      });
      if (!ctx.caps.core.pull.jsonl) {
        ctx.fault(r, 400, BAD, "pull with format jsonl where PullCaps.jsonl is false");
        return;
      }
      const start = await ctx.headCursor();
      const created = await ctx.create("jsonl", ctx.body(ctx.text("jsonl")));
      const { events } = await ctx.pullToHead(start);
      const bulk = await ctx.request("GET", PULL, {
        headers: { format: "jsonl" },
        query: { after: start },
      });
      requireThat(bulk.status === 200, `pull with format jsonl answered ${bulk.status}`);
      requireThat(
        mediaType(bulk) === "application/jsonl",
        "pull with format jsonl must be application/jsonl",
      );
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
      "pull follows the feed live in sse when PullCaps.sse says so (each event's id a cursor; Last-Event-ID resumes as after; one Cursor across transports), and refuses it 400 otherwise",
    cites: [
      "core.lumen.md#§2.2 the streaming model (sse is live-only; one Cursor spans page, jsonl and sse)",
      "core.lumen.md#Transport Transport (sse only on a source)",
      "core.lumen.md#ReadRequest ReadRequest (MUST HONOR format)",
      "core.lumen.md#pull pull (sse is valid here)",
      "core.lumen.md#PullCaps PullCaps.sse",
      "core.lumen.md#D.7 D.7 text/event-stream (the SSE event id is the cursor; Last-Event-ID resumes exactly as after)",
    ],
    run: async (ctx) => {
      if (!ctx.caps.core.pull.sse) {
        ctx.fault(
          await ctx.request("GET", PULL, { headers: { format: "sse" } }),
          400,
          BAD,
          "pull with format sse where PullCaps.sse is false",
        );
        return;
      }
      ctx.fault(
        await ctx.request("GET", PULL, {
          headers: { format: "sse" },
          query: { after: "conformance-not-a-cursor" },
        }),
        400,
        BAD,
        "an sse pull with a malformed cursor",
      );
      // A page cursor opens the stream (one Cursor), and a write made while it is open arrives on it.
      const start = await ctx.headCursor();
      const stream = openStream(await live(ctx, { after: start }), "pull with format sse");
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
      // The id is the cursor after its event: the page transport resumes there.
      const p = ctx.json(
        await ctx.request("GET", PULL, { query: { after: hit.id } }),
        200,
        "pull after an SSE event id",
      );
      shape.page(p, "changefeed Page");
      requireThat(
        p.items.every((e) => e.ordinal > hit.event.ordinal),
        "The page transport, resumed from an SSE event id, repeats that event or one before it",
      );
      // A reconnect's Last-Event-ID resumes exactly as after.
      const previous = seen.length > 1 ? seen.at(-2).id : start;
      const again = openStream(
        await live(ctx, {}, { "Last-Event-ID": previous }),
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
    id: "core.list.page-only",
    needs: W,
    title: "list and revisions are windowed snapshot reads: page only, refusing jsonl and sse 400",
    cites: [
      "core.lumen.md#Transport Transport (sse only on a live source; list and revisions are page only and refuse jsonl)",
      "core.lumen.md#list list (snapshot: page only)",
      "core.lumen.md#revisions revisions (page only)",
      "core.lumen.md#D.7 D.7 (jsonl: pull and export; not list, #614)",
    ],
    run: async (ctx) => {
      for (const format of ["jsonl", "sse"]) {
        ctx.fault(
          await ctx.request("GET", "-/list", { headers: { format } }),
          400,
          BAD,
          `list with format ${format}`,
        );
      }
      ctx.json(
        await ctx.request("GET", "-/list", { headers: { format: "page" }, query: { limit: "1" } }),
        200,
        "list with format page",
      );
    },
  },
];
