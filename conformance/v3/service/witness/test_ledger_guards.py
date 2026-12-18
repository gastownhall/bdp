"""Red-green for the ledger's own guards.

A guard that has never fired is untested. Both of these are the ledger's reason for
being trustworthy at all, so neither gets the benefit of the doubt.
"""
import subprocess
import sys
from unittest.mock import patch

# The artifact route runs this file directly from the repository root.
if __name__ == "__main__" and not __package__:
    import os
    import sys
    from pathlib import Path

    os.chdir(Path(__file__).resolve().parents[1])
    sys.path.insert(0, os.getcwd())
    __package__ = "witness"

from .oracle import pin as default_pin

from . import ledger as L


def _green(name):
    print("GUARD FIRES  %s" % name)


def _red(name, what):
    print("GUARD SILENT %s -- %s" % (name, what))
    return 1


def test_faults_on_zero():
    """An empty source must FAULT, never report clean coverage."""
    real_run = subprocess.run

    def empty_source(cmd, **kwargs):
        if cmd[0] == "git":
            return subprocess.CompletedProcess(cmd, 0, stdout=b"")
        return real_run(cmd, **kwargs)

    try:
        with patch.object(L.subprocess, "run", side_effect=empty_source):
            L.population(default_pin())
    except L.LedgerError as error:
        if "ZERO obligations" not in str(error):
            raise
        _green("faults-on-zero")
        return 0
    return _red("faults-on-zero", "no LedgerError raised")


def test_binding_must_resolve_uniquely():
    pin = default_pin()
    led = L.Ledger(pin)
    rc = 0
    led.covers("x", "Problem", "THIS FRAGMENT DOES NOT EXIST ANYWHERE")
    if led.errors and "matched 0" in led.errors[0]:
        _green("binding-matches-zero")
    else:
        rc |= _red("binding-matches-zero", "errors=%r" % led.errors)

    led2 = L.Ledger(pin)
    led2.covers("x", "Transport", "a")  # 'a' occurs in every Transport obligation
    if led2.errors and "not distinctive" in led2.errors[0]:
        _green("binding-matches-many")
    else:
        rc |= _red("binding-matches-many", "errors=%r" % led2.errors)

    led3 = L.Ledger(pin)
    led3.covers("x", "Problem", "THIS FRAGMENT DOES NOT EXIST ANYWHERE")
    try:
        led3.report()
        rc |= _red("report-refuses-unresolved", "report() returned despite an error")
    except L.LedgerError as error:
        if "unresolved bindings" not in str(error):
            raise
        _green("report-refuses-unresolved")
    return rc


if __name__ == "__main__":
    sys.exit(test_faults_on_zero() | test_binding_must_resolve_uniquely())
