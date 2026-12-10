# Moved

The plain-`.lumen` package sources that lived here were retired on 2026-12-10. They had not
been updated since 2026-12-07, and nothing generated from them.

- **The source** of each package is its literate file:
  `specs/src/packages/<name>/<name>.lumen.md`.
- **The plain `.lumen` form**, the one these files used, is still produced. It is generated
  from that source and committed at `specs/generated/packages/<name>.lumen`, and CI keeps it
  current. Generate from there.
- The stdlib `CHANGELOG.md` is now `specs/src/packages/stdlib/CHANGELOG.md`.
