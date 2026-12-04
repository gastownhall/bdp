# `.github/` — CI configuration

GitHub Actions workflows that run the checks protecting `main`. **Nothing here is normative.**

- **`workflows/ci.yml`** — the main build-and-test pipeline (artifact, schema, markdown, and boundary checks; see [`../scripts/`](../scripts/README.md)).
- **`workflows/conformance.yml`** — the wire-level conformance gate (see [`../conformance/`](../conformance/README.md)).
- **`workflows/reference-perf-trends.yml`** — performance-trend tracking for the reference service.
