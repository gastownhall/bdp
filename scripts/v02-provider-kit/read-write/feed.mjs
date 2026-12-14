// Direct changes catch-up and live delivery (core.lumen.md#changes).
import { isDeepStrictEqual } from "node:util";
import { Violation, requireThat } from "./errors.mjs";
import { idPath, mediaType, parseJson, parseJsonl } from "./http.mjs";
import * as shape from "./contract.mjs";
import { W } from "./writes.mjs";
import { CHANGES } from "./context.mjs";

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
      "An SSE event must carry its ordinal as its id (D.7)",
    );
    const event = parseJson(block.data, "SSE event data");
    shape.changeEvent(event);
    if (seen.length)
      requireThat(event.ordinal > seen.at(-1).event.ordinal, "SSE ordinals must increase");
    requireThat(block.id === String(event.ordinal), "An SSE id must be the decimal change ordinal");
    seen.push({ id: block.id, event });
    if (found(event)) return { seen, hit: seen.at(-1) };
  }
}

const live = (ctx, query, headers = {}) =>
  ctx.http.stream(CHANGES, {
    query,
    headers: { Accept: "text/event-stream", ...headers },
  });
const validateStream = (s, what) => {
  requireThat(s.status === 200, `${what} answered ${s.status}`);
  requireThat(mediaType(s) === "text/event-stream", `${what} must be text/event-stream`);
  requireThat(/(^|,)\s*accept\s*(,|$)/i.test(s.headers.vary ?? ""), "SSE must vary by Accept");
  requireThat(
    /(^|,)\s*no-store\s*(,|$)/i.test(s.headers["cache-control"] ?? ""),
    "SSE must send Cache-Control: no-store",
  );
};
const openStream = async (s, what) => {
  try {
    validateStream(s, what);
    return s;
  } catch (error) {
    await s.close?.();
    throw error;
  }
};

export const feedObligations = [
  {
    id: "core.feed.negotiation",
    needs: W,
    title: "Changes default to JSON Lines, vary by Accept and reject unsupported media",
    cites: ["core.lumen.md#changes (delivery and refusal)"],
    run: async (ctx) => {
      const result = await ctx.request("GET", CHANGES, { headers: { Accept: "*/*" } });
      requireThat(
        result.status === 200 && mediaType(result) === "application/jsonl",
        "Missing default changes JSON Lines",
      );
      requireThat(
        /(^|,)\s*accept\s*(,|$)/i.test(result.headers.vary ?? ""),
        "Changes must vary by Accept",
      );
      requireThat(
        /(^|,)\s*no-store\s*(,|$)/i.test(result.headers["cache-control"] ?? ""),
        "Changes must send Cache-Control: no-store",
      );
      ctx.fault(
        await ctx.request("GET", CHANGES, { headers: { Accept: "text/plain" } }),
        406,
        "not-acceptable",
        "changes with unsupported media",
      );
      ctx.fault(
        await ctx.request("GET", CHANGES, {
          headers: { Accept: "application/jsonl" },
          query: { limit: 0 },
        }),
        400,
        "invalid-parameter",
        "changes with limit zero",
      );
    },
  },
  {
    id: "core.feed.jsonl",
    needs: W,
    title: "JSON Lines replay from the same ordinal preserves every event",
    cites: ["core.lumen.md#changes (catch-up from after)"],
    run: async (ctx) => {
      const start = await ctx.headOrdinal();
      const created = await ctx.create("jsonl", ctx.body(ctx.text("jsonl")));
      const { events } = await ctx.changes(start);
      const bulk = await ctx.request("GET", CHANGES, {
        headers: { Accept: "*/*" },
        query: { after: start },
      });
      requireThat(bulk.status === 200, `JSON Lines catch-up answered ${bulk.status}`);
      requireThat(
        mediaType(bulk) === "application/jsonl",
        "JSON Lines catch-up must be application/jsonl",
      );
      // The kit uses HTTP/1.1. A close-delimited body could be a truncated prefix.
      requireThat(
        bulk.headers["content-length"] !== undefined ||
          /\bchunked\b/i.test(bulk.headers["transfer-encoding"] ?? ""),
        "Change catch-up lacks explicit completion framing",
      );
      const lines = parseJsonl(bulk.text);
      for (const e of lines) shape.changeEvent(e);
      // Other writes may land between the two reads; the bulk read holds every event the first read saw, in order.
      const ordinals = lines.map((e) => e.ordinal);
      requireThat(
        isDeepStrictEqual(
          ordinals.slice(0, events.length),
          events.map((e) => e.ordinal),
        ),
        "changes replay does not carry the events the first read does, from the same ordinal",
      );
      requireThat(
        lines.some((e) => e.subject?.id === created.id),
        "changes replay lacks the write",
      );
    },
  },
  {
    id: "core.feed.sse",
    needs: W,
    title: "SSE follows the live feed and resumes from Last-Event-ID",
    cites: ["core.lumen.md#changes (live delivery)", "core.lumen.md#ChangesCaps"],
    run: async (ctx) => {
      if (!ctx.caps.core.changes.sse) {
        ctx.fault(
          await ctx.request("GET", CHANGES, { headers: { Accept: "text/event-stream" } }),
          406,
          "not-acceptable",
          "SSE requested where not offered",
        );
        return;
      }
      ctx.fault(
        await ctx.request("GET", CHANGES, {
          headers: { Accept: "text/event-stream" },
          query: { after: "conformance-not-a-cursor" },
        }),
        400,
        BAD,
        "SSE with a malformed ordinal",
      );
      // Make an ignored Last-Event-ID observable even in an otherwise empty scope.
      await ctx.create("before-live", ctx.body(ctx.text("before-live")));
      const start = await ctx.headOrdinal();
      const stream = await openStream(await live(ctx, { after: start }), "changes over SSE");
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
      await ctx.changes(hit.event.ordinal);
      const previous = seen.length > 1 ? seen.at(-2).id : start;
      const again = await openStream(
        await live(ctx, { after: 0 }, { "Last-Event-ID": previous }),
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
          block.id === hit.id && isDeepStrictEqual(event, hit.event),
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
    title: "Enumerate and revisions return JSON pages",
    cites: [
      "core.lumen.md#enumerate enumerate (answers with a Page)",
      "core.lumen.md#revisions revisions (answers with a Page)",
    ],
    run: async (ctx) => {
      const created = await ctx.create("json-only", ctx.body(ctx.text("json-only")));
      for (const [what, path] of [
        ["enumerate", "-/enumerate"],
        ["revisions", `${idPath(created.id)}/-/revisions`],
      ]) {
        const response = await ctx.request("GET", path, { query: { limit: "1" } });
        shape.page(ctx.json(response, 200, what), what);
      }
    },
  },
  {
    id: "core.enumerate.continuation",
    needs: W,
    title: "Enumerate resumes the same selection and snapshot on the same URL",
    cites: [
      "core.lumen.md#enumerate (selection, snapshot and limit)",
      "core.lumen.md#Cursor (the cursor carries the selection)",
    ],
    run: async (ctx) => {
      // Three resources only this run's filter matches, so the enumeration is exactly them.
      const text = ctx.text("continuation");
      const ids = [];
      for (const n of [1, 2, 3]) ids.push((await ctx.create(`page-${n}`, ctx.body(text))).id);
      const where = { where: JSON.stringify([ctx.eq(["body", ctx.subject.textField], text)]) };
      const opening = await ctx.request("GET", "-/enumerate", { query: { ...where, limit: "1" } });
      const first = ctx.json(opening, 200, "enumerate with limit 1");
      shape.page(first, "enumerate Page");
      requireThat(
        /(^|,)\s*no-store\s*(,|$)/i.test(opening.headers["cache-control"] ?? ""),
        "An enumerate answer must carry Cache-Control: no-store",
      );
      requireThat(
        first.items.length === 1 && first.cursor !== undefined,
        "The first page must have one item and a continuation",
      );
      await ctx.create("late", ctx.body(text));
      const resume = async (limit) =>
        (await ctx.opened("-/enumerate", { ...where, limit, after: first.cursor })).items;
      const rest = await resume(1);
      requireThat(
        isDeepStrictEqual(await resume(2), rest),
        "Changing page size or replaying a cursor changed the selection",
      );
      const carried = await ctx.opened("-/enumerate", { after: first.cursor });
      requireThat(
        isDeepStrictEqual(carried.items, rest),
        "Resuming with after alone did not preserve the filter and original snapshot",
      );
      const walk = [...first.items, ...rest].map((r) => r.id.id);
      requireThat(
        isDeepStrictEqual(walk.sort(), ids.sort()),
        "The snapshot lost, duplicated or added members",
      );
      ctx.fault(
        await ctx.request("GET", "-/enumerate", {
          query: {
            where: JSON.stringify([ctx.eq(["body", ctx.subject.textField], ctx.text("different"))]),
            after: first.cursor,
          },
        }),
        400,
        "invalid-parameter",
        "different enumeration selection",
      );
      ctx.fault(
        await ctx.request("GET", "-/enumerate", { query: { limit: 0 } }),
        400,
        "invalid-parameter",
        "enumerate with zero limit",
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
