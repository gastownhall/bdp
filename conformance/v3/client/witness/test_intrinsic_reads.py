"""Destructive controls for the standalone saved-client read comparison."""

import unittest
from subprocess import CompletedProcess

from .generated import compact
from .intrinsic_reads import LAST, META_NUMBER, NUMBER, VERSION, Reads, verify


class IntrinsicReads(unittest.TestCase):
    def setUp(self):
        self.peer = Reads("/v-bdp/", VERSION, 812)
        self.peer.setup("empty", "show")
        self.inventory = dict(application=False, path="/v-bdp/-/operations",
                              version=[VERSION], method="GET", status=200)
        self.read = dict(application=True, path="/v-bdp/a/one", method="GET", version=[VERSION],
                         query={}, status=200)
        self.peer.events = [self.inventory, self.read]
        self.ok = CompletedProcess([], 0, compact(self.peer.row))

    def check(self, result):
        verify(self.peer, result, "a/one", self.peer.row)

    def test_numbers(self):
        self.check(self.ok)
        for old, new in (
            (str(NUMBER), "9.007199254740993e+20"),
            (str(NUMBER), f'"{NUMBER}"'),
            (str(-NUMBER), str(1 - NUMBER)),
            (str(NUMBER + 1), str(NUMBER)),
            (str(2**53 + 1), str(2**53)),
        ):
            with self.subTest(new=new), self.assertRaisesRegex(ValueError, "JSON value drift"):
                self.check(CompletedProcess([], 0, self.ok.stdout.replace(old, new, 1)))

    def test_metadata_and_inventory(self):
        altered = self.ok.stdout.replace(str(META_NUMBER), str(META_NUMBER - 1))
        with self.assertRaisesRegex(ValueError, "JSON value drift"):
            self.check(CompletedProcess([], 0, altered))
        for bad in (dict(status=403), dict(version=[]), dict(version=["wrong"])):
            self.peer.events = [dict(self.inventory, **bad), self.read]
            with self.assertRaisesRegex(ValueError, "invalid inventory"):
                self.check(self.ok)

    def test_order_and_retry(self):
        for events in ([self.read], [self.read, self.inventory],
                       [self.inventory, self.read, self.read]):
            self.peer.events = events
            with self.assertRaises(ValueError):
                self.check(self.ok)
        self.peer.setup("duplicate", "show")
        refusal = CompletedProcess([], 5, "")
        self.peer.events = [self.inventory]
        with self.assertRaisesRegex(ValueError, "skipped continuation"):
            self.check(refusal)
        self.peer.events.append(dict(application=False, path=self.peer.mount + LAST))
        self.check(refusal)
        self.peer.events.append(self.read)
        with self.assertRaisesRegex(ValueError, "unsafe fallback"):
            self.check(refusal)

    def test_limit(self):
        self.read.update(path="/v-bdp/-/list?limit=0", query={"limit": ["0"]})
        result = CompletedProcess([], 0, compact([self.peer.row]))
        verify(self.peer, result, "-/list?limit=0", [self.peer.row])
        for query in ({}, {"limit": ["1"]}, {"limit": ["0", "0"]}):
            self.read.update(query=query)
            with self.assertRaisesRegex(ValueError, "wrong query"):
                verify(self.peer, result, "-/list?limit=0", [self.peer.row])
