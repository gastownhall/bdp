"""In-memory store for the v1 subject. Hand-written; reads no spec artifact.

`versioned` => the scope mints revisions, so every write produces a Rev and a pinned
(time-travel) get resolves. `versioned` REQUIRES `permanent` (versioned+reusable is
FORBIDDEN), so a retired id is never reused and retired-id accounting is kept.
"""
import itertools
import threading

from . import envelope


class Conflict(Exception):
    """An identity is already in use, live or permanently retired."""


class Retired(Exception):
    """A write TARGETS a retired resource: 410 Gone."""


class Store:
    """The scope profile is a RUNTIME PARAMETER. What it changes, read off the prose:

    `versioned`   mints revisions, so a pinned (time-travel) get resolves and the
                  tombstone revision is KEPT. Requires `permanent`.
    `unversioned` keeps no revision history, and "keeping that tombstone revision is
                  revision-dependent, so it RELAXES under `unversioned`" -- but the
                  ID ACCOUNTING DOES NOT RELAX WITH IT. So under
                  `unversioned`+`permanent` the scope still knows the id was retired,
                  and a read still faults 410.
    `reusable`    retains NO retirement record (and implies `unversioned`), so
                  "already retired" and "never existed" are THE SAME STATE. delete
                  answers the idempotent success for an unknown id -- its 404 is
                  unreachable -- a read of a gone id is 404 rather than 410, and the
                  id may be minted again.
    """

    def __init__(self, profile=("versioned", "permanent")):
        self.revision_model, self.id_model = profile
        self.versioned = self.revision_model == "versioned"
        self.permanent = self.id_model == "permanent"
        self._lock = threading.Lock()
        self._revisions = {}          # id -> [rep, ...] oldest first
        self._retired = set()         # permanent: retired ids stay accounted for
        self._ids = itertools.count(1)
        self._revs = itertools.count(1)

    def _next_rev(self):
        # Rev's lexical form is NOT stated in the prose this subject was built from.
        # An opaque monotonic token is the honest guess; if the generated Rev schema
        # constrains the form, the witness will say so and that is INFORMATION.
        #
        # Zero-padded so LEXICAL order matches MINT order. The prose mandates no
        # ordering, and plain "r2" vs "r10" would still page CONSISTENTLY (one
        # lexical order throughout) -- but a page whose order is neither documented
        # nor insertion is a footgun for every later case, so the padding is chosen
        # to keep the two readings identical.
        return "r%04d" % next(self._revs)

    def mint_id(self, requested=None, avoid=()):
        """`avoid` carries LIVE ALIAS NAMES. "The id a server mints for an unrequested
        `create` avoids live alias names EXACTLY AS IT AVOIDS LIVE IDS" -- the third
        clause of the uniqueness guarantee, and the one a per-operation suite misses:
        each claim path is individually plausible, and the invariant is that they agree.
        """
        with self._lock:
            if requested is not None:
                if requested in self._revisions or requested in self._retired:
                    raise Conflict(requested)
                return requested
            while True:
                candidate = "b%04d" % next(self._ids)
                if (candidate not in self._revisions
                        and candidate not in self._retired
                        and candidate not in avoid):
                    return candidate

    def create(self, ident, type_path, body, metadata=None, created_at=None):
        with self._lock:
            if ident in self._revisions or ident in self._retired:
                raise Conflict(ident)
            rep = envelope.representation(
                ident, type_path, body,
                # An `unversioned` scope mints no revisions, so the id carries no
                # `rev` -- OMITTED, never null.
                rev=self._next_rev() if self.versioned else None,
                metadata=metadata, created_at=created_at,
                storage_class=envelope.storage_class_for(type_path))
            self._revisions[ident] = [rep]
            return rep

    def put(self, ident, type_path, body, metadata=None, created_at=None):
        """`put` replaces resource state WHOLESALE (a full-state write), NOT a merge.

        A full-state write THAT CHANGES NOTHING succeeds, KEEPS THE REVISION, records
        no provenance and produces no event -- so the caller cannot tell a no-op write
        from a read, which is the point. Returns (rep, changed).
        """
        with self._lock:
            chain = self._revisions.get(ident)
            if chain is None:
                raise KeyError(ident)
            last = chain[-1]
            if last.get("retired"):
                raise Retired(ident)
            from .core023 import equal
            if (last.get("type") == type_path and equal(last.get("body"), body)
                    and equal(last.get("metadata"), metadata)):
                # Changed nothing: the SAME revision, untouched.
                return last, False
            rep = envelope.representation(
                ident, type_path, body,
                rev=self._next_rev() if self.versioned else None,
                metadata=metadata, created_at=created_at,
                storage_class=envelope.storage_class_for(type_path),
                provenance=envelope.provenance(
                    created_at, previous_revision=last["id"].get("rev")))
            if self.versioned:
                chain.append(rep)
            else:
                self._revisions[ident] = [rep]
            return rep, True

    def head(self, ident):
        with self._lock:
            chain = self._revisions.get(ident)
            return chain[-1] if chain else None

    def at_revision(self, ident, rev):
        with self._lock:
            for rep in self._revisions.get(ident, ()):
                if rep["id"].get("rev") == rev:
                    return rep
            return None

    def revisions(self, ident):
        with self._lock:
            return list(self._revisions.get(ident, ()))

    def live_ids(self):
        with self._lock:
            return [i for i, chain in self._revisions.items()
                    if not chain[-1].get("retired")]

    def delete(self, ident, created_at=None, dry_run=False):
        """Mint a tombstone, or return the existing one.

        `delete` is idempotent on an EXISTING resource, NOT total: deleting a resource
        that is already retired is the idempotent case -- it returns THE SAME tombstone
        `Rev` and does NOT mint a new revision. Under `permanent` (this profile) the
        scope retains a record of every retirement, so it CAN tell "already retired"
        from "never existed" and MUST fault 404 for an id that never existed. Under
        `reusable` those two are one state and the 404 is simply unreachable -- which
        is why this method raises KeyError and lets the caller's PROFILE decide.

        `dryRun: true` computes the full outcome WITHOUT committing: no tombstone is
        minted, no dependent reaped, and `rev` is ABSENT from the reply.
        """
        with self._lock:
            chain = self._revisions.get(ident)
            if chain is None:
                raise KeyError(ident)
            last = chain[-1]
            if last.get("retired"):
                # The idempotent case: the SAME rev, no new revision.
                return last["id"].get("rev"), False, None
            if dry_run:
                return None, False, None
            tomb = envelope.tombstone(
                ident, rev=self._next_rev() if self.versioned else None,
                created_at=created_at,
                # The tombstone revision is kept WITH THE DELETE'S PROVENANCE, naming
                # the last live revision as `previousRevision`.
                provenance=envelope.provenance(
                    created_at, inception="create",
                    previous_revision=last["id"].get("rev")))
            if self.versioned:
                # The tombstone revision is KEPT, so it is pinnable and appears in
                # `revisions`.
                chain.append(tomb)
            else:
                # Keeping the tombstone REVISION relaxes under `unversioned`: there is
                # one current state, and it is retired.
                self._revisions[ident] = [tomb]
            if self.permanent:
                # Delete is NOT erasure: the id stays accounted for. This does NOT
                # relax with the revision model.
                self._retired.add(ident)
            else:
                # `reusable`: no retirement record at all, so the id is free again and
                # "already retired" becomes indistinguishable from "never existed".
                del self._revisions[ident]
            # The provenance rides out too: `Deleted` has no post-image, so the event
            # carries the retirement's provenance EXPLICITLY (`core.lumen#Deleted`).
            return tomb["id"].get("rev"), True, tomb.get("provenance")

    def known(self, ident):
        with self._lock:
            return ident in self._revisions or ident in self._retired
