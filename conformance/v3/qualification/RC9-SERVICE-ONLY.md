# RC9 Beads storage qualification for service-only access

[Decision A for #997](https://github.com/gastownhall/bdp/issues/997#issuecomment-8077787317)
allows a separately named **Beads service-only** profile. The service owns
the backing store. Older and current native tools must be unable to read
or change it directly. Authorized clients continue to use the service.
This document defines the evidence needed. No provider has qualified here.

## Why a second directory is insufficient

In the [mixed-version experiment](https://github.com/gastownhall/bdp/issues/997#issuecomment-7883762395),
the newer client refused access, but an older executable exposed generic
Memory data through native commands and changed the row's type. A workspace
marker, a different default path or a refusal in one client cannot establish
the storage permission boundary.

### Offline example

Run this self-contained Python 3 example from any directory. It models
ordinary Unix owner and other permission bits for an existing file under
a directory. The service can traverse every example directory. The native
users have distinct IDs from the service and share no privileged group.
There are no ACLs, elevated privileges or inherited handles in this example.
It opens no files or sockets.

```sh
python3 - <<'PY'
def access(uid, directory, row):
    def bits(mode):
        return (mode >> (6 if uid == 100 else 0)) & 7
    traverse = bits(directory) & 1
    return tuple(bool(traverse and bits(row) & bit) for bit in (4, 2))

for name, directory, row, expected in [
    ("second directory", 0o755, 0o606, (True, True)),
    ("read leak",        0o755, 0o604, (True, False)),
    ("write leak",       0o755, 0o602, (False, True)),
    ("service only",     0o700, 0o600, (False, False)),
]:
    for tool, uid in [("older", 101), ("current", 102), ("service", 100)]:
        result = access(uid, directory, row)
        print(name, tool, "read/write", result)
        if result != ((True, True) if tool == "service" else expected):
            raise SystemExit("unexpected permission result")
if access(100, 0o700, 0o600) != (True, True):
    raise SystemExit("shared owner control failed")
PY
```

Only the last layout excludes both native users in this model. A native
process running as the service owner still gets both permissions there.
A real deployment must also exclude access through database listeners,
alternate paths, inherited credentials and replacement of files through a
writable parent. The example cannot establish those facts.

## Required independent evidence

1. **Pin the experiment.** Use disposable stores and synthetic data. Record
   service, older and current native executable hashes, package and protocol
   pins, database version, effective principals, enforcement mechanism and
   all access paths. Keep secrets out of the report. Include a known native
   Issue and a generic Memory with distinguishable public and private values.
2. **Prove the probes work.** On an accessible disposable control, demonstrate
   that each native tool can read and change a native canary directly. Record
   exact commands, exits, output and independent storage reads. Repeat with
   the same tools and explicit paths or endpoints against the protected
   store. Verify which store was actually addressed. A newly initialized
   local store, missing executable or unsupported flag is inconclusive.
3. **Check both directions of exclusion.** For each tool, try native List,
   Ready, Show and export, then metadata replacement and retyping. Record
   permission denials at the storage boundary, including a direct open under
   each native principal if a command stops earlier. Require no disclosure
   on either output channel and unchanged rows, revisions and events after
   each attempt. An empty result cannot prove exclusion. Stop on
   any leak or mutation and retain the failing observation.
4. **Prove continued service access.** Before and after the denials and again
   after service and database restart, read the same Memory through the
   authorized service. Verify a permitted edit, its durable readback and
   unchanged native Issue. Repeat the exclusion checks after restart. A
   stopped database or universal denial cannot pass.
5. **Keep the comparison.** Repeat the [storage comparison](STORAGE.md) and
   [#997 checklist](https://github.com/gastownhall/bdp/issues/997) on matched
   Beads and PostgreSQL inputs. Cover ancestry, resolution, guards, title
   and body projection, missing versus null, overflow, restart, and old pins
   where supported. Inspect the Beads mapping independently and require no
   private metadata in public results. Report unsupported features separately
   and record remaining layout limitations against the proposed 2.0 design.

Report each tool, path, phase and operation with the expected and observed
outcome and evidence link. Missing controls leave qualification open. A pass
would cover only the tested service-only profile. Mixed native access remains
experimental. The [RC8 indexed reader condition](https://github.com/gastownhall/bdp/issues/1314#issuecomment-8075952731)
still applies independently. Its exclusive workspace gate and temporary
tables do not establish operating-system or database permissions.
