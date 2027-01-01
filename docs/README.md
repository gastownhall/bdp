# `docs/` — the beadsprotocol.org site and design notes

The GitHub Pages publishing source for **[beadsprotocol.org](https://beadsprotocol.org)** (see `_config.yml` and `CNAME`), plus inherited design context, plans, and informative correspondence. **Nothing here is normative.**

The sole specification authority is [`../specs/`](../specs/README.md) at the repository root, which is *outside* this publishing source. The landing page links to that authority rather than republishing it, and the Jekyll build never sees the pnpm workspace or `ci.yml`.

- **`_layouts/default.html` and `assets/protocol.css`** — shared navigation, typography and article formatting for all pages. The opening diagram appears only at the site root.
- **`index.md`, `_config.yml`, `CNAME`** — homepage content, site settings and domain.
- **`cli-design/`** — wire-neutral CLI design notes (including `bdp-cli.md`); excluded from the published site.
- **`design/`, `plans/`, `research/`, `spec-review/`, `releases/`, `history/`** — design context, planning, and inherited v0 material; excluded from the published site.
- Loose `*.md` notes (`conformance-testing.md`, `reference-service.md`, demos, test notes) are informative working documents.

To change what the public site serves, edit the files here; to change what BDP *is*, edit [`../specs/`](../specs/README.md).
