# `docs/` — the beadsprotocol.org site and design notes

The GitHub Pages publishing source for **[beadsprotocol.org](https://beadsprotocol.org)** (see `_config.yml` and `CNAME`), plus inherited design context, plans, and informative correspondence. **Nothing here is normative.**

The sole specification authority is [`../specs/`](../specs/README.md) at the repository root, which is *outside* this publishing source. The landing page links to that authority rather than republishing it, and the Jekyll build never sees the pnpm workspace or `ci.yml`.

- **`index.md`, `conformance-testing.md`** — the only published pages. Keep them evergreen: explain ideas that outlast a release. Versions, status, routes and commands belong in the [repository README](../README.md), which changes with the protocol.
- **`_config.yml`, `CNAME`** — the site's theme, title, domain and list of published pages.
- **`cli-design/`** — wire-neutral CLI design notes (including `bdp-cli.md`); excluded from the published site.
- **`design/`, `plans/`, `research/`, `reverse-translator/`, `spec-review/`, `specs/`, `releases/`, `history/`** — design context, planning, and inherited v0 material; excluded from the published site.
- Other loose `*.md` notes (`reference-service.md`, provider kits, demos, test notes) are informative working documents; excluded from the published site.

To change what the public site serves, edit the published pages here. To publish another page, add it to `include` in `_config.yml`; to change what BDP *is*, edit [`../specs/`](../specs/README.md).
