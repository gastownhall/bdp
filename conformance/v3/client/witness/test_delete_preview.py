"""Synthetic controls only. Commands are data, including all hostile operands."""
import json
import shlex
import unittest
from copy import deepcopy

if __package__:
    from .delete_preview import cases, check, check_machine, check_stale, words
else:
    from delete_preview import cases, check, check_machine, check_stale, words

SCOPE = "fixture/saved"
SECRET = "credential-canary"
TOKEN = "pv_7c9"
HOSTILE = "q' double\" ; $(shadow) `text` & | ! * \\ $HOME +%/= ü"


def sample(case, token=TOKEN):
    ids = case["affected"]
    result = dict(dryRun=True, affected=[dict(id=x) for x in ids], cascadeRequired=len(ids) > 1)
    argv = [*case["binding"], ids[0], "--dry-run=false"]
    topics = {"same scope": "Stay on this scope.", "unchanged": "Nothing changed."}
    if len(ids) > 1:
        argv.append("--cascade")
    if "ifRevision" in case["arguments"]:
        argv.extend(["--if-revision", case["arguments"]["ifRevision"]])
    if case["protected"]:
        result["affectedToken"] = token
        argv.append("--if-affected=" + token)
    else:
        topics.update({"membership may change": "Membership may change.",
                       "no token": "No token available.", "unguarded": "Membership is unguarded."})
    visible = "\n".join(["Would delete " + ", ".join(ids), *topics.values(), shlex.join(argv)])
    return dict(argv=case["argv"], outcome=dict(kind="success", value=result),
                requests=[[SCOPE, case["arguments"]]], effects=[], automatic=[], exit=0,
                visible=visible, reviewed_commands=1, reviewed_ids=ids, stderr="", excerpts=topics)


class Preview(unittest.TestCase):
    def setUp(self):
        self.case = dict(cases())["core.guard.cascade.revision"]
        self.row = sample(self.case)

    def refuse(self, **fields):
        with self.assertRaises(ValueError):
            check(self.case, dict(self.row, **fields), SCOPE, SECRET)

    def test_matrix(self):
        self.assertEqual(len(dict(cases())), 16)
        for label, case in cases():
            for token in (TOKEN, HOSTILE, "0", "-leading", "0123", "a=b"):
                with self.subTest(label=label, token=token):
                    check(case, sample(case, token), SCOPE, SECRET)

    def test_ruling(self):
        case = dict(cases())["ordinary.guard.cascade.plain"]
        row = sample(case)
        row["visible"] = row["visible"].replace("--if-affected=pv_7c9", "--if-affected='pv_7c9'")
        check(case, row, SCOPE, SECRET)
        row["visible"] = row["visible"].replace("--if-affected=", "--if-affected ")
        check(case, row, SCOPE, SECRET)

    def test_not_shell(self):
        for bad in ["$token", '"$HOME"', '"$(shadow)"', "`text`", "x;true", "x|y", "x&",
                    "x>y", "x*", "x\\n", "x\n", "x\x1b", "'broken", "x #comment", "~user"]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                words("bdp delete a --if-affected=" + bad)
        # Even when shlex alone would yield the exact token, expansion is unsafe.
        row = sample(self.case, "$HOME")
        row["visible"] = row["visible"].replace("'--if-affected=$HOME'", '--if-affected="$HOME"')
        self.refuse(visible=row["visible"], outcome=row["outcome"])

    def test_binding_and_guards(self):
        text = self.row["visible"]
        for old, new in [("core ", ""), ("draft", "other"), ("--cascade", ""),
                         ("--dry-run=false", "--dry-run=true"), ("rev+1", "rev+2"),
                         (TOKEN, "TOKEN"), (TOKEN, TOKEN + " --if-affected=x"),
                         ("child/2", ""), ("Nothing changed.", ""), ("Stay on this scope.", "")]:
            with self.subTest(old=old):
                self.assertIn(old, text)
                self.refuse(visible=text.replace(old, new))
        self.refuse(visible=text.rsplit("\n", 1)[0])
        self.refuse(visible=text + "\nbdp delete other")
        self.refuse(visible=text + " --scope other")
        self.refuse(visible=text + "\n" + SECRET)
        self.refuse(stderr=SECRET)
        self.refuse(requests=self.row["requests"] * 2)
        self.refuse(effects=["retired"])
        self.refuse(automatic=["commit"])
        self.refuse(reviewed_commands=2)
        self.refuse(outcome=dict(self.row["outcome"], kind="fault"))
        self.refuse(visible=text.replace("--if-revision rev+1/old=", ""))
        self.refuse(visible=text.replace("--dry-run=false", ""))
        self.refuse(visible=text.replace("--if-affected=" + TOKEN, ""))
        changed = deepcopy(self.row["outcome"])
        changed["value"]["affectedToken"] = "new"
        self.refuse(outcome=changed)

    def test_unprotected(self):
        self.case = dict(cases())["ordinary.unsupported.single.plain"]
        self.row = sample(self.case)
        text = self.row["visible"]
        for add in [" --cascade", " --if-affected=made-up", " --if-revision extra"]:
            self.refuse(visible=text + add)
        for topic in ["membership may change", "no token", "unguarded"]:
            self.refuse(visible=text.replace(self.row["excerpts"][topic], ""))
        self.row["outcome"]["value"]["affectedToken"] = None
        self.refuse()

    def test_machine(self):
        for mode in ("explicit-json", "redirected-json"):
            raw = json.dumps({"outcome": self.row["outcome"]}).encode()
            row = dict(self.row, mode=mode, stdout=raw)
            check_machine(self.case, row, SCOPE, raw)
            with self.assertRaises(ValueError):
                check_machine(self.case, dict(row, stderr="bdp delete ..."), SCOPE, raw)
            for changed in [raw + b"\nbdp delete", raw.replace(b"true", b"1"),
                            raw.replace(b"pv_7c9", b"placeholder")]:
                with self.assertRaises(ValueError):
                    check_machine(self.case, dict(row, stdout=changed), SCOPE, raw)

    def test_stale(self):
        args = dict(self.case["arguments"], dryRun=False, cascade=True, ifAffected=TOKEN)
        row = dict(requests=[[SCOPE, args]], effects=[], automatic=[], exit=4, status=412,
                   problem="precondition-failed", visible="Preview again.", stderr="",
                   excerpts={"fresh preview": "Preview again."})
        check_stale(self.case, self.row, row, SCOPE, SECRET)
        for mutation in [dict(visible=""), dict(automatic=["preview"]), dict(effects=["delete"]),
                         dict(requests=row["requests"] * 2), dict(requests=[["other", args]])]:
            with self.assertRaises(ValueError):
                check_stale(self.case, self.row, dict(row, **mutation), SCOPE, SECRET)


if __name__ == "__main__":
    unittest.main()
