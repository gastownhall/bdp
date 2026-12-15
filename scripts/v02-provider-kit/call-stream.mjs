// Array operations (core.lumen.md#call). The caller supplies a fixture operation, a Request
// and the expected negotiated format. Each probe makes one POST, with no reconnect or retry.
import { once } from "node:events";
import http from "node:http";
import https from "node:https";
import { problem, reply, requireThat } from "./contract.mjs";
import { HarnessError, parseJson, stringifyJson } from "./transport.mjs";

const media = { json: "application/json", jsonl: "application/jsonl", sse: "text/event-stream" };

async function post(url, { request, headers, timeoutMs = 10000 }, type, accept) {
  const target = new URL(url);
  const body = Buffer.from(stringifyJson(request));
  const req = (target.protocol === "https:" ? https : http).request(target, {
    method: "POST",
    signal: AbortSignal.timeout(timeoutMs),
    headers: { ...headers, "Content-Length": body.length },
  });
  if (type) req.setHeader("Content-Type", type);
  if (accept) req.setHeader("Accept", accept);
  const response = once(req, "response");
  req.end(body);
  const [res] = await response;
  // The response stream itself reports transport errors once headers have arrived.
  req.on("error", (error) => res.destroy(error));
  return res;
}

function checkResponse(res, status, type) {
  requireThat(res.statusCode === status, `Expected HTTP ${status}, got ${res.statusCode}`);
  requireThat(
    res.headers["content-type"]?.split(";")[0].trim().toLowerCase() === type,
    `Expected ${type}`,
  );
  requireThat(!res.headers.location, "Call must not return Location");
}

async function* decoded(res, maxBytes = 8 * 1024 * 1024) {
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let size = 0;
  for await (const part of res) {
    size += part.length;
    if (size > maxBytes) throw new HarnessError("Call exceeds checker byte bound");
    yield decoder.decode(part, { stream: true });
  }
  yield decoder.decode();
  requireThat(res.complete, "Incomplete call response");
}

async function document(res, maxBytes) {
  let text = "";
  for await (const part of decoded(res, maxBytes)) text += part;
  return parseJson(text);
}

// Probe a pre-dispatch refusal independently, using a fresh request key per case.
export async function probeCallRefusal(url, options) {
  const { status } = options;
  requireThat(status === 406 || status === 415, "Expected a call negotiation refusal");
  const res = await post(
    url,
    options,
    status === 415 ? media.jsonl : media.json,
    status === 406 ? "text/plain" : "*/*",
  );
  try {
    checkResponse(res, status, "application/problem+json");
    const body = await document(res, options.maxBytes);
    problem(body, status);
    requireThat(
      body.code === (status === 406 ? "not-acceptable" : "unsupported-media-type"),
      "Wrong call refusal code",
    );
    return body;
  } finally {
    res.destroy();
  }
}

// In JSON Lines the LF belongs to the item. Only the unterminated tail at *clean* HTTP
// completion can settle, even when the preceding item itself looks exactly like a Reply.
async function jsonLines(res, maxBytes, item) {
  requireThat(
    res.headers["content-length"] !== undefined ||
      res.headers["transfer-encoding"]?.toLowerCase() === "chunked",
    "JSON Lines needs explicit HTTP completion framing",
  );
  let tail = "";
  for await (const part of decoded(res, maxBytes)) {
    const lines = (tail + part).split("\n");
    tail = lines.pop();
    for (const line of lines) await item(parseJson(line));
  }
  requireThat(tail.trim(), "Missing terminal Reply");
  return parseJson(tail);
}

// SSE dispatches on a blank line. A CR followed by an LF in the next network chunk is
// still only one line ending. Never wait for connection close after the reply event.
async function events(res, maxBytes, item) {
  let pending = "",
    cr = false,
    name = "";
  const data = [];
  for await (let part of decoded(res, maxBytes)) {
    if (!part) continue;
    if (cr && part.startsWith("\n")) part = part.slice(1);
    cr = part.endsWith("\r");
    const lines = (pending + part).split(/\r\n|\r|\n/);
    pending = lines.pop();
    for (const [index, line] of lines.entries()) {
      if (line !== "") {
        const colon = line.indexOf(":");
        const field = colon < 0 ? line : line.slice(0, colon);
        const value = colon < 0 ? "" : line.slice(colon + 1).replace(/^ /, "");
        if (field === "event") name = value;
        if (field === "data") data.push(value);
        continue;
      }
      if (data.length) {
        const value = parseJson(data.join("\n"));
        if (name === "reply") {
          requireThat(!pending && index === lines.length - 1, "Data after terminal Reply");
          return value;
        }
        requireThat(!name || name === "message", "Unexpected call event");
        await item(value);
        data.length = 0;
      }
      name = "";
    }
  }
  requireThat(false, "Missing terminal Reply");
}

// onItem may assert the declared element schema. Items already observed are provisional
// until this promise resolves and the caller checks the terminal outcome.
export async function probeArrayCall(url, options) {
  const { format, accept = media[format], maxBytes, onItem } = options;
  requireThat(Object.hasOwn(media, format), "Unknown call format");
  const res = await post(url, options, media.json, accept);
  const items = [];
  async function item(value) {
    await onItem?.(value, items.length);
    items.push(value);
  }
  try {
    checkResponse(res, 200, media[format]);
    requireThat(
      res.headers.vary
        ?.toLowerCase()
        .split(/\s*,\s*/)
        .includes("accept"),
      "Negotiated call must vary on Accept",
    );
    const terminal =
      format === "sse"
        ? await events(res, maxBytes, item)
        : format === "jsonl"
          ? await jsonLines(res, maxBytes, item)
          : await document(res, maxBytes);
    reply(terminal, 200, { streamed: format !== "json" });
    if (format === "json") {
      requireThat(
        terminal.outcome.kind === "success" && Array.isArray(terminal.outcome.value),
        "Expected an array success",
      );
      for (const value of terminal.outcome.value) await item(value);
    }
    return { items, reply: terminal };
  } finally {
    res.destroy();
  }
}
