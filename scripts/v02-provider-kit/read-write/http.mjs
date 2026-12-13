// The read/write profile's HTTP client for one scope. It keeps the read-only kit's rules
// (transport.mjs): one origin, no redirects, no credential in a URL, the bearer credential
// only in Authorization, and receipts that hold the method, a hash of the path, the status,
// the byte count and a hash of the body, never a header or the body itself. Two things the
// read-only transport does not do: send a body as raw bytes or with no Content-Type (patch's
// media-type faults), and hold a live `sse` response open, reading its events as they arrive.
import { HarnessError, hash, parseJson as parseStrictJson, stringifyJson } from "../transport.mjs";

export function idPath(id) {
  // An id is a slash-bearing string; each segment is percent-encoded, and a bare `-` segment is
  // encoded `%2D` so it never forges the action fence (core.lumen:197-204 PathString).
  return id
    .split("/")
    .map((segment) => (segment === "-" ? "%2D" : encodeURIComponent(segment)))
    .join("/");
}

export function createClient({ scope, authorization, timeoutMs = 30000 }) {
  const base = new URL(scope);
  const receipts = [];
  // Every non-2xx answer, with its method, its path relative to the scope and the Problem's code,
  // so core.declared-statuses can hold each against what its operation declares.
  const faults = [];
  const noteFault = (method, url, status, text, operation) => {
    if (status < 400) return;
    let code;
    try {
      code = JSON.parse(text)?.code;
    } catch {
      code = undefined;
    }
    faults.push({
      operation,
      method,
      path: url.pathname.startsWith(base.pathname)
        ? url.pathname.slice(base.pathname.length)
        : url.pathname,
      status,
      code: typeof code === "string" ? code : undefined,
    });
  };
  const target = (path, query) => {
    const url = new URL(path, base);
    if (url.origin !== base.origin || url.username || url.password)
      throw new HarnessError("Undeclared or credential-bearing navigation origin");
    for (const [name, value] of Object.entries(query ?? {}))
      if (value !== undefined)
        url.searchParams.set(name, typeof value === "string" ? value : stringifyJson(value));
    return url;
  };
  const headersOf = (headers) => ({
    Accept: "application/json",
    ...(authorization ? { Authorization: authorization } : {}),
    ...headers,
  });
  const lower = (response) =>
    Object.fromEntries([...response.headers].map(([k, v]) => [k.toLowerCase(), v]));

  async function request(method, path, { headers = {}, body, query } = {}) {
    const url = target(path, query);
    const init = { method, headers: headersOf(headers), redirect: "manual" };
    init.signal = AbortSignal.timeout(timeoutMs);
    if (body !== undefined) {
      if (body instanceof Uint8Array || typeof body === "string") init.body = body;
      else {
        init.body = stringifyJson(body);
        if (!Object.keys(init.headers).some((h) => h.toLowerCase() === "content-type"))
          init.headers["Content-Type"] = "application/json";
      }
    }
    let response, bytes;
    try {
      response = await fetch(url, init);
      bytes = new Uint8Array(await response.arrayBuffer());
    } catch {
      throw new HarnessError("HTTP exchange could not complete");
    }
    let text;
    try {
      text = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
    } catch {
      throw new HarnessError("HTTP response was not valid UTF8");
    }
    receipts.push({
      method,
      pathSha256: hash(url.pathname),
      status: response.status,
      bytes: bytes.length,
      sha256: hash(bytes),
    });
    // Cursors and sinks are opaque. The caller passes those as absolute URLs.
    const operation = URL.canParse(path) ? (method === "GET" ? "pull" : "push") : undefined;
    noteFault(method, url, response.status, text, operation);
    return { status: response.status, headers: lower(response), text, url: url.href };
  }

  // A live read (Core `pull` on the `sse` transport): the response opened and read as it
  // arrives, as WHATWG's event-stream defines it. A refusal is read whole and returned as
  // `request` returns it.
  async function stream(path, { headers = {}, query } = {}) {
    const url = target(path, query);
    const controller = new AbortController();
    let response;
    try {
      response = await fetch(url, {
        headers: headersOf(headers),
        redirect: "manual",
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(timeoutMs)]),
      });
    } catch {
      throw new HarnessError("HTTP exchange could not complete");
    }
    receipts.push({
      method: "GET",
      pathSha256: hash(url.pathname),
      status: response.status,
      observation: "live-window",
    });
    const result = { status: response.status, headers: lower(response), url: url.href };
    if (response.status !== 200 || mediaType(result) !== "text/event-stream") {
      result.text = await response.text();
      noteFault("GET", url, response.status, result.text, "pull");
      return result;
    }
    const reader = response.body.getReader(),
      decoder = new TextDecoder();
    let buffer = "",
      pending = null,
      ended = false;
    // The next block, or null when none came within `ms`, or undefined when the stream ended.
    result.next = async (ms) => {
      const deadline = Date.now() + ms;
      for (;;) {
        const end = buffer.search(/\r\n\r\n|\n\n|\r\r/);
        if (end >= 0) {
          const text = buffer.slice(0, end);
          buffer = buffer.slice(end).replace(/^(\r\n\r\n|\n\n|\r\r)/, "");
          const block = {};
          for (const line of text.split(/\r\n|\n|\r/)) {
            if (line.startsWith(":")) continue;
            const at = line.indexOf(":"),
              field = at < 0 ? line : line.slice(0, at),
              value = at < 0 ? "" : line.slice(at + 1).replace(/^ /, "");
            if (field === "data")
              block.data = block.data === undefined ? value : `${block.data}\n${value}`;
            else if (["id", "event", "retry"].includes(field)) block[field] = value;
          }
          return block;
        }
        if (ended) return undefined;
        const left = deadline - Date.now();
        if (left <= 0) return null;
        pending ??= reader.read();
        let timer;
        const read = await Promise.race([
          pending,
          new Promise((r) => {
            timer = setTimeout(() => r("wait"), left);
          }),
        ]);
        clearTimeout(timer);
        if (read === "wait") return null;
        pending = null;
        if (read.done) ended = true;
        else buffer += decoder.decode(read.value, { stream: true });
      }
    };
    // The next block that carries data (an event), skipping comments and a bare retry or id.
    result.event = async (ms) => {
      const deadline = Date.now() + ms;
      for (;;) {
        const block = await result.next(Math.max(0, deadline - Date.now()));
        if (!block || block.data !== undefined) return block;
      }
    };
    // Closing aborts the request; a read still waiting then ends in that abort, which is the
    // close, not a failure.
    result.close = async () => {
      controller.abort();
      if (pending)
        await pending.then(
          () => {},
          (error) => {
            if (error.name !== "AbortError") throw error;
          },
        );
    };
    return result;
  }

  return { request, stream, receipts, faults, base };
}

export function mediaType(response) {
  return (response.headers["content-type"] ?? "").split(";")[0].trim().toLowerCase();
}

// The read-only kit's strict parser: duplicate members and integers beyond the lossless range
// are refused, not silently collapsed or rounded.
export const parseJson = (text) => parseStrictJson(text);
export { stringifyJson };

export function parseJsonl(text) {
  return text
    .split("\n")
    .filter((line) => line.trim() !== "")
    .map((line) => parseStrictJson(line));
}
