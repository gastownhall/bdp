---
distribution: BDP
status: proposed
implementation: none
package: stdlib-proposed
version: 0.2.3-draft.1
extern.cli.mount: /
imports:
  model: {package: package, version: "0.2.3"}
  core: "0.2.3"
  stdlib: "0.2.3"
files:
  - relationship.lumen.md
  - alias.lumen.md
---

# Proposed standard library operations

This source-only package targets RC7 and holds [relationship operations](relationship.lumen.md)
and [alias operations](alias.lumen.md). It is excluded from RC6, Set 1
generation, installation and discovery. Keep RC6 clients and providers independent of this package.
The existing Stdlib `graph` remains available on its own terms.

Both modules use the addressed scope. Resolve each relative member name
through the installed package's binding map before Call. A CLI spelling
does not identify a service route. The Model import uses the current
source package name until the source rename lands.

## Before inclusion

The Lumen loader at `93fb35f` rejects hyphenated package names. Require
it to bind this identity and all imports without a compatibility overlay. Verify complete, independently readable
descriptors and enforce the same authorization, revision, validation and
transaction rules as Core. Test the native and projected clients against
the same service with a renamed binding and unrelated operation IDs.

Exercise all six relationship members, including malformed bodies, pinned
reads, guarded edits, preview versus commit and graph constraints. Verify
alias collision, single-hop lookup and target survival after removal. A
partial service implementation does not qualify this package for inclusion.
