// Executable examples for Protocol §§3, 4 and 7. This checks the published
// examples against fixture inputs, without claiming provider conformance.
const assert = require("node:assert/strict");

const json = "application/json";
const lines = "application/jsonl";
const md = "text/markdown";
const routes = {
  "/": [json, md],
  "/sys/capabilities": [json, md],
  "/-/types": [json, lines, md],
  "/-/operations": [json, lines, md],
  "/-/list": [json, lines],
};

// Media ranges used by the examples, including a specific q=0 exclusion.
function choose(offers, accept) {
  if (accept === undefined) return offers.includes(md) ? md : json;
  const ranges = new Map(
    accept.split(",").map((item) => {
      const [range, q = "1"] = item.trim().split(";q=");
      return [range, Number(q)];
    }),
  );
  let best = 0;
  let selected = 406;
  for (const media of offers) {
    const q = ranges.get(media) ?? ranges.get(`${media.split("/")[0]}/*`) ?? ranges.get("*/*") ?? 0;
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

function featureLines(basis) {
  return Object.entries(basis).map(([name, options]) => {
    const label = name[0].toUpperCase() + name.slice(1);
    const details = [];
    if (Object.hasOwn(options, "maxLimit")) details.push(`up to ${options.maxLimit} per page`);
    if (Object.hasOwn(options, "sse"))
      details.push(options.sse ? "SSE supported" : "SSE unsupported");
    return `- ${label}${details.length ? ` (${details.join(", ")})` : ""}`;
  });
}

function index(title, base, members) {
  const entries = new Map();
  for (const { id, name, about, visible, installed } of members) {
    if (!visible || !installed) continue;
    const path = id
      .split("/")
      .map((part) => (part === "-" ? "%2D" : encodeURIComponent(part)))
      .join("/");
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
  const caps = JSON.parse(example("s7-3", "json"));
  const overview = example("s4-1");
  assert.ok(overview.includes(root.version) && overview.includes(root.about));
  assert.ok(overview.includes(`[Capabilities](${root.links.serviceMeta})`));
  for (const name of ["types", "operations"]) {
    assert.ok(Object.hasOwn(caps.basis, name));
    assert.ok(overview.includes(`](${publicRoot}-/${name})`));
  }
  const features = example("s7-1");
  assert.deepEqual(
    features.split("\n").filter((s) => s.startsWith("- ")),
    featureLines(caps.basis),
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
  assert.deepEqual(new Set(vary.split(/,\s*/)), new Set(["Accept", "Origin"]));
  assert.match(section("s4-1"), /--output-mode jsonl/);
  for (const [path, offers] of Object.entries(routes)) {
    const cells = section("s4-1")
      .split("\n")
      .find((line) => line.startsWith(`| \`${path}\` |`))
      .split("|")
      .map((s) => s.trim());
    const names = {
      [md]: "Markdown",
      [lines]: "Lines",
      [json]: offers.includes(lines) ? "Array" : path === "/" ? "Descriptor" : "Envelope",
      406: "406",
    };
    assert.deepEqual(
      cells.slice(2, 6),
      [undefined, json, lines, "*/*"].map((a) => names[choose(offers, a)]),
      path,
    );
    assert.equal(choose(offers, md), path === "/-/list" ? 406 : md);
    assert.equal(choose(offers, "text/html"), 406);
    assert.equal(choose(offers, "text/markdown;q=0,*/*"), json);
    assert.equal(
      choose(offers, "application/json;q=0.2,text/markdown"),
      path === "/-/list" ? json : md,
    );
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
  const twin = { ...member, id: "sys/packages/team/-/rename" };
  assert.equal(
    index("Operations", publicRoot, [member, twin]),
    example("s4-7") +
      "\n- [rename](https://example.org/stores/a/sys/packages/team/%2D/rename) — Rename a ticket.",
  );
};
