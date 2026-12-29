"""Observation mutations and a real isolated child talking to the loopback peer."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if __name__=="__main__" and not __package__:
    import sys
    from pathlib import Path
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    __package__="witness"

from .contract import VERSION
from .generated import Case,generate
from .loopback import Scope,parse,serve
from .qualify import grade,exercise,main,same
from .rc8_exits import diagnostic


class Witness(unittest.TestCase):
    def test_same(self):
        for a,b in [(True,1),(False,0),({"x":None},{}),([1,2],[2,1]),("42",42)]:
            self.assertFalse(same(a,b))

    def test_duplicate(self):
        for doc in ['{"k":1,"k":1}','NaN','true false']:
            with self.assertRaises(ValueError):parse(doc)

    def test_diagnostic(self):
        self.assertTrue(diagnostic(b'Error: bad input "[[],[]]"'))
        self.assertFalse(diagnostic(b'Error: {"problem":{"status":400}}'))

    def setUp(self):
        self.case=Case("read",[],"x",{"v":False})
        self.req=dict(path="/x/-/call",method="POST",accept="application/json",query={},version=[VERSION],application=True,status=200,body=dict(arguments={"v":False},outputFormat="json"),response={"value":0})
        self.obs=dict(exit=0,stdout='{"value":0}',stderr="",requests=[self.req])

    def check(self):
        return grade(self.case,self.obs,"/",VERSION)

    def test_positive(self):
        self.assertEqual(self.check(),[])

    def test_attempts(self):
        for n in [0,2]:
            self.obs["requests"]=[self.req]*n
            self.assertIn("application count",self.check())

    def test_type(self):
        self.req["body"]["arguments"]["v"]=0
        self.assertIn("request",self.check())

    def test_binding(self):
        self.req["path"]="/y/-/call"
        self.assertIn("binding",self.check())

    def test_version(self):
        self.req["version"]=[]
        self.assertIn("contract",self.check())

    def test_render(self):
        self.obs["stdout"]='{"value":false}'
        self.assertIn("JSON value",self.check())

    def test_no_dispatch(self):
        self.case=Case("local",[],exit=1)
        self.obs.update(exit=1,stdout="",stderr="invalid flag")
        self.assertIn("application count",self.check())
        self.obs["requests"]=[]
        self.assertEqual(self.check(),[])

    def test_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(sys,"argv",["test","--seed","2","--profile","quick","--executable",sys.executable,"--output",tmp+"/results"]):
                self.assertEqual(main(),1)
            data=json.loads(Path(tmp,"results/report.json").read_text())
            self.assertEqual(data["counts"]["FAIL"],2)
            self.assertNotIn("PASS",data["counts"])

    def test_http(self):
        binding,ops,cs=generate(7)
        for mount in ("/","/v-bdp/"):
            peer=Scope(binding,ops,mount)
            with tempfile.TemporaryDirectory() as tmp,serve(peer) as base:
                c=next(x for x in cs if x.name=="text.typed")
                # This child discovers the input name and destination from the peer.
                code="""
import json,sys,urllib.request as http
url,version,value=sys.argv[1:]
def visit(path,data=None):
    req=http.Request(url+path,data,headers={"Accept":"application/json","Content-Type":"application/json","BDP-Version":version})
    return json.load(http.urlopen(req,timeout=3))
op=visit("-/operations")[0]
param=op["body"]["signature"]["parameters"][0]["name"]
print(json.dumps(visit(op["id"]["id"]+"/-/call",json.dumps(dict(arguments={param:value},outputFormat="json")).encode())))
"""
                for value,errors in [("false",[]),("true",["request"])]:
                    c.argv=["-I","-c",code,base,VERSION,value]
                    row=exercise(peer,sys.executable,c,Path(tmp),Path(tmp))
                    self.assertEqual(row["errors"],errors,row["stderr"])

if __name__=="__main__":unittest.main()
