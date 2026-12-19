---
package: chain
version: 1.0.0
authority: {scope: uri, id: "urn:example:chain"}
beadSchemas:
  Node:
    properties:
      next: {type: Link, optional: true}
  Link: {type: Node}
---
# Chains

## Node

A node may omit its next link.

## Link

A name for the schema used at the next position.
