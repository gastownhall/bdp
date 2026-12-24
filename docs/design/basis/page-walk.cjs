// One fixed result on an optional paged route. Each URL lasts ten
// seconds from first issuance. Retrying it does not renew it.
// Exercise normalized page values after transfer decoding. Use JSON
// serialization as a staging boundary, independent of Markdown syntax.
const assert = require("node:assert/strict");
module.exports = (validate, records) => {
  for (const mount of ["/", "/blog/"]) {
    for (const format of ["page", "markdown"]) {
      const input = structuredClone(records);
      const base = "https://example.org" + mount;
      const positions = new Map();
      const href = (index) => base + "-/pages/opaque" + index + "?bdp-format=" + format;
      const at = (start, now) => {
        const value = { items: structuredClone(input.slice(start, start + 1)) };
        if (start + 1 < input.length) {
          value.next = href(start + 1);
          if (!positions.has(value.next))
            positions.set(value.next, { start: start + 1, expires: now + 10 });
        }
        assert.ok(validate("Page")(value));
        return value;
      };
      const get = (url, now, permitted = true) => {
        if (!permitted) return 403;
        const position = positions.get(url);
        if (!position) return 404;
        if (now >= position.expires) return 410;
        return at(position.start, now);
      };
      const initial = at(0, 0);
      const saved = structuredClone(initial);
      const collected = [];
      const receive = (document) => {
        const page = JSON.parse(document);
        assert.ok(validate("Page")(page));
        collected.push(...page.items);
        return page.next;
      };
      assert.deepEqual(initial.items, [records[0]]);
      const tokenOf = (url) => {
        const stem = base + "-/pages/";
        if (!url.startsWith(stem) || url.includes("#")) throw new Error("unsafe next");
        const token = decodeURIComponent(url.slice(stem.length).split("?")[0]);
        if (!token || /[/\\]/.test(token) || token === "." || token === "..")
          throw new Error("unsafe next");
        return token;
      };
      for (const token of ["a%2Fb", "a%5cb", "..", "%2e", "a/b", ""])
        assert.throws(() => tokenOf(base + "-/pages/" + token), /unsafe next/);
      assert.equal(get(href(99999), 0), 404);
      assert.equal(get(href(99999), 0, false), 403);
      let url = receive(JSON.stringify(initial));
      for (let i = 1; i < records.length; i++) {
        assert.equal(tokenOf(url), "opaque" + i);
        const issued = (i - 1) * 8;
        assert.equal(url, base + "-/pages/opaque" + i + "?bdp-format=" + format);
        assert.deepEqual(positions.get(url), { start: i, expires: issued + 10 });
        const positionsBefore = structuredClone(positions);
        assert.equal(get(url, issued + 7, false), 403);
        assert.deepEqual(positions, positionsBefore);
        const result = get(url, issued + 8);
        // No page prefix becomes visible after an interrupted transfer.
        const partial = JSON.stringify(result).slice(0, -1);
        const afterIssue = structuredClone(positions);
        assert.throws(() => receive(partial), SyntaxError);
        assert.deepEqual(collected, records.slice(0, i));
        const retry = get(url, issued + 9);
        assert.deepEqual(retry, result);
        assert.deepEqual(retry.items, [records[i]]);
        assert.deepEqual(get(url, issued + 9.999), retry);
        assert.equal(get(url, issued + 10), 410);
        assert.deepEqual(positions, afterIssue);
        url = receive(JSON.stringify(retry));
        if (i === records.length - 1) assert.deepEqual(Object.keys(retry), ["items"]);
      }
      assert.deepEqual(collected, records);
      assert.deepEqual(initial, saved);
      assert.equal(positions.size, records.length - 1);
    }
  }
};
