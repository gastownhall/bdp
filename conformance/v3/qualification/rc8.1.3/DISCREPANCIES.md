# RC8.1.3 discrepancies and limits

| Finding | Disposition and next check |
|---|---|
| Role-specific binaries | Historical Go M and Dolt B share a base but differ by patch. Rust Explicit and PostgreSQL differ by commit. Require the landed unified build in both roles and repeat all affected tests. |
| Earlier placement failures | Preserve earlier failures separately. Corrected clients passed the scheduled reads. The [placement question](https://github.com/gastownhall/bdp/issues/1451) still needs explicit versioned and unversioned cases, including absent versus null revision, wrong authority, durable opaque pins, duplicate matches on late pages and unaffected siblings. Keep supplemental results separate. |
| Reference identities | Quartz has a binary digest, Cedar a manifest digest and Indigo v2 an archive digest. Reconfirm exact inputs before running the unified cohort. A digest of an archive or manifest does not identify a source commit. |
| Restart scope | Services reopened at the same address. Cedar reset. No database restart or universal durability claim follows. |
| Transfer scope | Same-store unchanged records only. Changed rows, cross-store restore and actual upload bytes remain unverified. Reference services did not offer transfer. |
| Transport and browser | Direct HTTP observations cannot establish which transport a CLI chose. Browser security and the playground were outside this matrix. |

## Expanded targets awaiting evidence

- **Native memory.** Verify the actual RC8.1.3 listener. The existing
  `bdp serve --store rust:inmem:` path uses the legacy server. A working
  PostgreSQL listener cannot establish in-memory behavior.
- **Wasm client.** The playground's local CLI uses its bundled service.
  Its remote read path is GET-only and limited to 32 reads. Require a
  separately addressable client with saved state and observable output,
  errors and application requests before claiming independent results.
- **Wasm memory.** The current playground assumes a fixed origin and root
  and represents headers as a map. Verify real mount selection and duplicate
  header handling before testing repeated version selectors.
- **Runner.** The pinned native service gate accepts only the original
  four labels. Record any reviewed driver and its digest separately.
  Preserve the original request plan, raw inputs and both schema checks.

Keep the first adverse result, its input identity, the corrective change
and the independent retest together when resolving a discrepancy. Record
missing evidence as pending or blocked. Never count it as a pass.
