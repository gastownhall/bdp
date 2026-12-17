## Nested member addresses

This Set 1 Model rule resolves the open nested path question in
`package-composition`. It extends `member-address` and `package-install`.
It applies equally to authored and generated packages.

### Requirements

#### [member-path] Derive the relative member name

After assembling includes and reopening modules, take the ordered module
names from the unnamed root to the declaration, followed by its local
name. Each segment MUST match `LocalName` exactly. Join segments with one
literal slash. Compare case sensitively. Do not decode, normalize, split
an authored segment or prepend the package name, import alias, local
binding, CLI mount or command spelling. Reject invalid segments, ambiguous
qualifiers and duplicate paths across declaration kinds before installation.
A module and a declaration cannot occupy the same local name. A reopened
module contributes to the same namespace.

Use the resulting string unchanged as the installed descriptor's
`memberName` and the corresponding key of `Package.members`. A module
introduces a namespace only. Type references retain their language's
qualified spelling. A producer carrying a legacy package-qualified
`bdp.path` MUST check it equals the package name, a slash and this relative
name. It cannot rename the member.

#### [member-target] Resolve the installed address

Read the exact key from the selected installation's complete binding map.
Use the mapped local ID. Never derive an ID by joining a mount and a name.
Reject duplicate target IDs for distinct members of the same installation.
A missing or hidden binding gives no authority to guess an address.
Check the descriptor's effective package authority and relative name.
Keep import revisions separate from the current local invocation target.

For example, Stdlib may declare both `graph` and `relationship/graph`.
Its module's `create` operation has the relative name `relationship/create`.
The CLI may expose `link create`. A binding named `tools` may map the member
to `actions/42`. Core's `alias/set` follows the same rule.

In a JSON Pointer, escape each token independently, replacing `~` with
`~0` and then `/` with `~1`. In an installed Package representation
`/body/members/relationship~1create/id` selects the ID. In the distribution
`/modules/relationship/operations/create` walks separate objects. The
slash in the stored key remains literal.
