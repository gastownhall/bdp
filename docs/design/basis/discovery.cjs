// Executable examples for Protocol §§3, 4 and 7. This checks the published
// examples against fixture inputs, without claiming provider conformance.
const assert = require("node:assert/strict");

const json = "application/json";
const lines = "application/jsonl";
const md = "text/markdown";
const routes = {
  "/": [md, json],
  "/-/capabilities": [md, json],
  "/-/types": [md, json, lines],
  "/-/operations": [md, json, lines],
  "/-/list": [md, json, lines],
};

// Media ranges used by the examples, including a specific q=0 exclusion.
function choose(offers, accept) {
  if (accept === undefined) return offers.includes(md) ? md : offers[0];
  const ranges = new Map();
  for (const item of accept.split(",")) {
    const [range, q = "1"] = item.trim().split(";q=");
    ranges.set(range, Math.max(Number(q), ranges.get(range) ?? 0));
  }
  let best = 0;
  let selected = 406;
  for (const media of offers) {
    const q =
      ranges.get(media) ??
      (media === "application/json;bdp=page" ? ranges.get(json) : undefined) ??
      ranges.get(`${media.split("/")[0]}/*`) ??
      ranges.get("*/*") ??
      0;
    if (q > best) {
      selected = media;
      best = q;
    }
  }
  return selected;
}

function inline(value, fallback) {
  const text = value?.trim().replace(/\s+/gu, " ") || fallback;
  return text.replace(/[\\`*_[\]()<>!#~|&]/gu, "\\$&");
}

function featureLines(intrinsics) {
  return Object.entries(intrinsics).map(([name, options]) => {
    const label = name[0].toUpperCase() + name.slice(1);
    const details = [];
    if (Object.hasOwn(options, "maxLimit")) details.push(`limit up to ${options.maxLimit}`);
    if (Object.hasOwn(options, "maxResultSize"))
      details.push(`up to ${options.maxResultSize} matches per result`);
    if (Object.hasOwn(options, "sse"))
      details.push(options.sse ? "SSE supported" : "SSE unsupported");
    return `- ${label}${details.length ? ` (${details.join(", ")})` : ""}`;
  });
}

function index(title, base, members) {
  const entries = new Map();
  for (const { id, name, about, visible, installed } of members) {
    if (!visible || !installed) continue;
    const parts = id.split("/");
    assert.ok(!parts.includes("-"), "invalid ID segment");
    const path = parts.map(encodeURIComponent).join("/");
    const url = new URL(base);
    url.pathname += path;
    const href = url.href.replaceAll("(", "%28").replaceAll(")", "%29");
    const summary = inline(about, title === "Types" ? "Installed type" : "Installed operation");
    entries.set(id, `- [${inline(name, id)}](${href}) — ${summary}`);
  }
  return (
    `# ${title}\n\n` +
    (entries.size ? [...entries.values()].join("\n") : `No ${title.toLowerCase()} are visible.`)
  );
}

module.exports = (protocol) => {
  const section = (id) => protocol.split(`<a id="${id}"></a>`)[1].split("\n### ")[0];
  const example = (id, lang = "markdown") =>
    section(id).split(`\`\`\`${lang}\n`)[1].split("\n```")[0];
  const root = JSON.parse(example("s4-1", "json"));
  assert.ok(!Object.hasOwn(root, "base"));
  const publicRoot = "https://example.org/stores/a/";
  // Split the raw route before decoding the target. An encoded hyphen
  // cannot introduce an action, even at the mount root.
  for (const mount of ["/", "/stores/a/"]) {
    const calls = [];
    const route = (raw) => {
      assert.ok(raw.startsWith(mount));
      const parts = raw.slice(mount.length).split("/");
      const fence = parts.indexOf("-");
      const target = (fence < 0 ? parts : parts.slice(0, fence)).map(decodeURIComponent);
      if (target.some((part) => ["", ".", "..", "-"].includes(part) || /[@/]/u.test(part)))
        return [400, "invalid-parameter"];
      calls.push([target.join("/"), fence < 0 ? "show" : parts[fence + 1]]);
      return [200];
    };
    for (const encoded of [
      "%2D",
      "%2d",
      ".",
      "%2e",
      "..",
      ".%2E",
      "x%2fy",
      "x%2Fy",
      "a@b",
      "x%40y",
      "issues/42@r7",
      "issues/42%40r7",
    ]) {
      for (const path of [encoded, `${encoded}/list`, `op/${encoded}/-/call`]) {
        assert.deepEqual(route(mount + path), [400, "invalid-parameter"]);
      }
    }
    for (const path of ["a//b", "a/", "/op/-/call"])
      assert.deepEqual(route(mount + path), [400, "invalid-parameter"]);
    assert.deepEqual(calls, []);
    route(`${mount}-/list`);
    route(`${mount}op/%252D/-/call`);
    route(`${mount}a-b/--/-x`);
    route(`${mount}a%2540b/%252F`);
    assert.deepEqual(calls, [
      ["", "list"],
      ["op/%2D", "call"],
      ["a-b/--/-x", "show"],
      ["a%40b/%2F", "show"],
    ]);
  }
  const rule = section("s4-1").split("###### [discovery-version]")[1].split("######")[0];
  assert.equal(rule.match(/MUST be\s+`([^`]+)`/)[1], "0.2.3-rc.8.1.3");
  assert.equal(root.version, "0.2.3-rc.8.1.3");
  assert.ok(
    example("s4-1", "http")
      .split("\n")
      .includes("BDP-Version: " + root.version),
  );
  assert.ok(!Object.hasOwn(root, "links"));
  const caps = JSON.parse(example("s7-3", "json"));
  const overview = example("s4-1");
  // The overview example uses the JSON subset of YAML for exact comparison.
  function decodeRoot(text) {
    assert.ok(text.startsWith("---\n"));
    const end = text.indexOf("\n---\n", 4);
    assert.ok(end > 4);
    const { $bdp, ...fields } = JSON.parse(text.slice(4, end));
    const body = text.slice(end + 5);
    assert.ok(!Object.hasOwn(fields, "about"));
    if ($bdp === undefined) assert.equal(body, "");
    else {
      assert.deepEqual($bdp, { bodyProperty: "about" });
      fields.about = body;
    }
    return fields;
  }
  assert.deepEqual(decodeRoot(overview), root);
  const minimal = { version: root.version };
  const front = (value) => "---\n" + JSON.stringify(value, null, 2) + "\n---\n";
  assert.deepEqual(decodeRoot(front(minimal)), minimal);
  const marked = front({ ...minimal, $bdp: { bodyProperty: "about" } });
  for (const about of ["", "\n", "  text \r\n---\nnext  ", "scope: urn:other\n", "no final LF"])
    assert.deepEqual(decodeRoot(marked + about), { ...minimal, about });
  assert.throws(() => decodeRoot(front(minimal) + "unmarked"));
  assert.throws(() => decodeRoot(front({ ...root, $bdp: { bodyProperty: "about" } })));
  assert.throws(() => decodeRoot(front({ ...minimal, $bdp: { bodyProperty: "scope" } })));
  const page = JSON.parse(example("pages", "json"));
  const rendered = example("pages");
  const next = new URL(page.next);
  assert.equal(next.origin, "https://example.org");
  assert.match(next.pathname, /^\/blog\/-\/pages\/[^/]+$/);
  assert.deepEqual(page.items, []);
  next.searchParams.set("bdp-format", "markdown");
  assert.ok(rendered.startsWith(`---\nitems: []\nnext: "${next.href}"\n---\n`));
  assert.ok(rendered.endsWith(`[Next page](${next.href})`));
  assert.equal(
    example("pages")
      .split("\n---\n")[1]
      .match(/Next page/g).length,
    1,
  );
  const last = JSON.parse(section("pages").split("```json\n")[2].split("\n```")[0]);
  assert.deepEqual(last, { items: [] });
  const lastMd = section("pages").split("```markdown\n")[2].split("\n```")[0];
  assert.ok(lastMd.startsWith("---\nitems: []\n---\n"));
  assert.doesNotMatch(lastMd, /Next page|next:/);
  const machine = "application/json;bdp=page";
  function pageMedia(path, accept, previous = md) {
    const params = new URL(path, publicRoot).searchParams;
    const formats = params.getAll("bdp-format");
    if (formats.length > 1 || formats[0] === "") return 400;
    if (formats.length)
      return (
        new Map([
          ["page", machine],
          ["markdown", md],
        ]).get(formats[0]) ?? 406
      );
    if (!accept) return previous;
    return choose(previous === machine ? [machine, md] : [md, machine], accept);
  }
  assert.equal(pageMedia(next.href, json), md);
  assert.equal(pageMedia(page.next, undefined, machine), machine);
  assert.equal(pageMedia(page.next, json), machine);
  assert.equal(pageMedia(page.next, json + "," + machine + ";q=0"), 406);
  for (const a of [json + "," + json + ";q=0", json + ";q=0," + json])
    assert.equal(pageMedia(page.next, a), machine);
  assert.equal(pageMedia(page.next, "text/markdown;q=0,*/*"), machine);
  assert.equal(pageMedia(page.next, "*/*"), md);
  assert.equal(pageMedia(`${page.next}?bdp-format=page`, md), machine);
  for (const q of ["bdp-format=", "bdp-format=json&bdp-format=json"]) {
    assert.equal(pageMedia(`${page.next}?${q}`, md), 400);
  }
  for (const format of ["json", "jsonl", "sse", "unknown"]) {
    assert.equal(pageMedia(`${page.next}?bdp-format=${format}`, json), 406);
  }

  assert.ok(overview.includes(root.version) && overview.includes(root.about));
  assert.ok(overview.includes(`[Capabilities](${publicRoot + "-/capabilities"})`));
  for (const name of ["types", "operations"]) {
    assert.ok(Object.hasOwn(caps.intrinsics, name));
    assert.ok(overview.includes(`](${publicRoot}-/${name})`));
  }
  const size = Math.min(400, caps.pages.maxPageSize);
  const deliveries = [];
  assert.ok(size > 0 && caps.intrinsics.list.maxResultSize >= 250);
  for (let left = 250; left > 0; left -= size) deliveries.push(Math.min(left, size));
  assert.deepEqual(deliveries, [100, 100, 50]);
  const features = example("s7-1");
  assert.deepEqual(
    features.split("\n").filter((s) => s.startsWith("- ")),
    [
      ...featureLines(caps.intrinsics),
      `- Pages (up to ${caps.pages.maxPageSize} items, links valid for at least ${caps.pages.minLifetimeSeconds} seconds)`,
    ],
  );
  assert.deepEqual(featureLines({ changes: { sse: false }, list: {} }), [
    "- Changes (SSE unsupported)",
    "- List",
  ]);
  assert.deepEqual(featureLines({ list: {} }), ["- List"]);
  assert.doesNotMatch(features, /export|import/i);
  const headers = example("s4-1", "http").split("\n");
  assert.ok(headers.includes("Content-Type: text/markdown; charset=utf-8"));
  const vary = headers.find((line) => line.startsWith("Vary: ")).slice(6);
  assert.deepEqual(new Set(vary.split(/,\s*/)), new Set(["Accept", "Origin", "BDP-Version"]));
  assert.ok(headers.includes("BDP-Version: " + root.version));
  assert.match(section("s4-1"), /--output-format jsonl/);
  for (const [path, offers] of Object.entries(routes)) {
    const cells = section("s4-1")
      .split("\n")
      .find((line) => line.startsWith(`| \`${path}\` |`))
      .split("|")
      .map((s) => s.trim());
    const names = {
      [md]: "Markdown",
      [lines]: "Lines",
      [json]: offers.includes(lines) ? "Array" : path === "/" ? "Descriptor" : "Capabilities",
      406: "406",
    };
    assert.deepEqual(
      cells.slice(2, 6),
      [undefined, json, lines, "*/*"].map((a) => names[choose(offers, a)]),
      path,
    );
    assert.equal(choose(offers, md), md);
    assert.equal(choose(offers, "text/html"), 406);
    assert.equal(choose(offers, "text/markdown;q=0,*/*"), json);
    assert.equal(choose(offers, "application/json;q=0.2,text/markdown"), md);
  }
  const member = {
    id: "actions/42",
    name: "rename",
    about: "Rename a ticket.",
    visible: true,
    installed: true,
  };
  const hidden = { ...member, id: "secret", name: "private", visible: false };
  const transient = { ...member, id: "scratch", installed: false };
  assert.equal(
    index("Operations", publicRoot, [member, member, hidden, transient]),
    example("s4-7"),
  );
  assert.equal(index("Types", publicRoot, [hidden]), example("s4-6"));
  assert.equal(index("Operations", publicRoot, []), "# Operations\n\nNo operations are visible.");
  const unnamed = { id: "items/(42)", visible: true, installed: true };
  assert.equal(
    index("Types", publicRoot, [unnamed]),
    "# Types\n\n- [items/\\(42\\)](https://example.org/stores/a/items/%2842%29) — Installed type",
  );
  assert.equal(
    index("Operations", publicRoot, [{ ...member, name: " ", about: "\n" }]),
    "# Operations\n\n- [actions/42](https://example.org/stores/a/actions/42) — Installed operation",
  );
  const rich = { ...member, name: "go](other)\n# More", about: "*Now*\r\n[extra](here) <b>" };
  assert.equal(
    index("Operations", publicRoot, [rich]),
    "# Operations\n\n- [go\\]\\(other\\) \\# More](https://example.org/stores/a/actions/42) — \\*Now\\* \\[extra\\]\\(here\\) \\<b\\>",
  );
  for (const id of ["-", "-/list", "op/-/call", "op/-"]) {
    assert.throws(() => index("Operations", publicRoot, [{ ...member, id }]), /invalid ID segment/);
  }
  const twin = { ...member, id: "sys/packages/a-b/--/%2D/rename" };
  assert.equal(
    index("Operations", publicRoot, [member, twin]),
    example("s4-7") +
      "\n- [rename](https://example.org/stores/a/sys/packages/a-b/--/%252D/rename) — Rename a ticket.",
  );
};

module.exports.choose = choose;
