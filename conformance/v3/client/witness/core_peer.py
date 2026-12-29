"""Compile a small installed Core from the public schema. No product fixture import."""
from copy import deepcopy
from functools import lru_cache
import json
import re

from .generated import Case, JSON, compact, validator, token
from .loopback import Scope
from .playtest_812 import cases, population
from .rc8_exits import problem
from .reflected import CORE, MODEL, GENERATED, PATHS


from .catalog import catalog,pin

def resource(key,body,rev="r7",kind="Note"):
    return dict(id=dict(id=key,rev=rev),type=kind,body=body)


def vectors(seed):
    opaque="proof+/="+token(seed,"guard")
    for name,row in cases(opaque).items():
        req=(row["requests"] or [{}])[0]
        method=req.get("method","POST")
        verb=req.get("operation")
        target=(("actions/" if name.startswith("call.") else "sys/packages/core/")+verb) if verb else ""
        args=req.get("arguments",{})
        query={k:[v] for k,v in req.get("query",{}).items()}
        if method=="GET":
            target="item" if verb=="show" else "-/list"
            if "select" in args:query["select"]=[compact(args["select"])]
        c=Case("core-vector."+name,JSON+row["argv"],target,args,row["result"],row["exit"],
               req.get("status",200),method=method,query=query,profile=row["profile"])
        yield c


def lifecycle():
    yield Case("read.whole",JSON+["show","item"],"item",value=dict(id="item",type="Note",body=dict(title="A",count=43,extra=True)),method="GET",profile="writes")
    yield Case("read.list",JSON+["list"],"sys/packages/core/list",value=[dict(id="item",type="Note",body=dict(title="A",count=43,extra=True))],profile="writes")
    base=dict(target=dict(id="item"))
    for suffix,guard,status in [("edit","r7",200),("stale","r7",412)]:
        yield Case("write."+suffix,JSON+["update","item","--if-revision",guard,"--replace-properties",'{"count":0}'],
                   "sys/packages/core/update",dict(base,body=dict(kind="replace",value={"count":0}),ifRevision=guard),
                   exit=0 if status==200 else 4,status=status,profile="writes")
    for suffix,dry,guard,status in [("preview",True,"r8",200),("stale-delete",False,"r7",412),("commit",False,"r8",200)]:
        yield Case("write."+suffix,JSON+["delete","item","--if-revision",guard,"--dry-run="+compact(dry)],
                   "sys/packages/core/delete",dict(base,dryRun=dry,ifRevision=guard),exit=0 if status==200 else 4,status=status,profile="writes")


def types(profile):
    names=["Note"]
    if profile in ("declared","intrinsic-declared","type-only"):names=["Base","review/Note","Reply","Detail","Text","Bug"]
    rows=[]
    for i,name in enumerate(names):
        props={"Base":{"active":"bool"},"review/Note":{"count":"number","priority":"number","limit":"integer","team-id":"number","teamId":"number"},"Text":{"count":"string"}}.get(name,{})
        body=dict(memberName=name,definition=dict(id="definitions/n",rev="v1"),packageAuthority="urn:example:a",
                  bodySchema=dict(kind="record",open=True,properties=[dict(name=k,type=dict(kind="scalar",of=v),required=False) for k,v in props.items()]),
                  supertypes=[dict(authority="urn:example:a",memberName=n) for n in reversed(names[:i])] if 1<=i<=3 else [])
        rows.append(dict(type="BeadType",id=dict(id="opaque/17" if i==1 else "types/"+name,rev="v1"),authority=MODEL,storageClass="intrinsic",body=body))
    return rows


class Core(Scope):
    def __init__(self,mount,version,seed):
        super().__init__("core",[catalog()["sys/packages/core/list"]],mount,version)
        self.opaque="proof+/="+token(seed,"guard")
        self.state={"item":resource("item",dict(title="A",count=43,extra=True))}
        self.packages=[]
        self.documents=[]
        self.capabilities=deepcopy(self.capabilities)
        self.capabilities["intrinsics"]["show"]={"expand":True}

    def prepare(self,c):
        profile=c.profile
        self.types=[]
        self.operations=[]
        self.packages=[]
        self.documents=[]
        self.version=self.default
        if profile!="writes":
            self.state={"item":resource("item",dict(title="A",count=43,extra=True))}
        if profile in ("unguarded","membership-changed","guard"):
            self.state["child"]=resource("child",{})
        if profile.startswith("intrinsic"):
            from .contract import paired
            self.types=paired(types(profile),self.default)
            return
        for op in deepcopy(list(catalog(self.default).values())):
            if op["type"] in ("Package","PackageDefinition"):
                op.update(createdAt="2026-01-01T00:00:00Z",provenance=dict(committedAt="2026-01-01T00:00:00Z",principals=[],inception="create",creation=dict(committedAt="2026-01-01T00:00:00Z",principals=[])))
                (self.packages if op["type"]=="Package" else self.documents).append(op)
                continue
            if op["type"]=="BeadType":
                self.types.append(op)
                continue
            verb=op["body"]["memberName"]
            if c.name.startswith("core-vector.call.") and verb in ("show","list"):
                op["id"]["id"]="actions/"+verb
            b=op["body"]
            if verb=="list" and profile not in ("writes","allocate","guard","unguarded","membership-changed"):
                conditions={"disabled":[],"no-compare":["has"],"not-only":["not"],"type-only":["is-type"],
                   "compare-only":["compare"]}.get(profile,["compare","not","is-type"])
                limits=dict(conditions=conditions,sort=False,selector=profile in ("select","select-refusal","ordered"))
                if profile.startswith("outside"):limits["filterFields"]=[["body","title"]]
                b.update(limitsFor="0.2.3",limits=limits)
            if verb=="delete":b["limits"]["ifAffected"]=profile in ("guard","membership-changed")
            self.operations.append(pin(op))
        from .contract import paired
        self.types.extend(paired(types(profile),self.default))
        for pkg in self.packages:
            if pkg["body"]["name"]=="core":
                for op in self.operations:
                    pkg["body"]["members"][op["body"]["memberName"]]=dict(id=op["id"]["id"])

    def route(self,route,event):
        if event["method"]=="GET" and route in ("item","-/list") and "includeSystem" not in event["query"]:
            event["application"]=True
            return self.answer("show" if route=="item" else "list",{},True)
        if event["method"]=="POST" and route.endswith("/-/call"):
            event["application"]=True
            for op in self.operations:
                if route==op["id"]["id"]+"/-/call":
                    return self.answer(op["body"]["memberName"],event["body"].get("arguments",{}),False)
            return 404,problem(404,"resource-not-found","never")
        return super().route(route,event)

    def answer(self,verb,args,direct):
        c=self.case
        err=None
        value=deepcopy(c.value)
        effects=[]
        if verb in ("delete","update"):
            current=self.state["item"]["id"]["rev"]
            if args.get("ifRevision",current)!=current:err=(412,"revision-mismatch")
            elif verb=="update":
                if args.get("body",{}).get("kind")!="replace":err=(400,"invalid-parameter")
                else:
                    value=resource("item",args["body"]["value"],"r8")
                    self.state["item"]=value
                    effects=["item"]
            else:
                dry=args.get("dryRun",False)
                cascade=c.profile!="writes"
                ids=["item","child"] if cascade else ["item"]
                if not dry and cascade and args.get("cascade")!=True:err=(409,"referential-integrity")
                elif not dry and cascade and (c.profile=="membership-changed" or args.get("ifAffected")!=self.opaque):
                    err=(412,"precondition-failed")
                else:
                    value=dict(dryRun=dry,cascadeRequired=cascade,affected=[dict(id=i) for i in ids])
                    if dry and c.profile=="guard":value["affectedToken"]=self.opaque
                    if not dry:
                        for ref in value["affected"]:
                            ref["rev"]="r9-"+ref["id"]
                            self.state[ref["id"]]=dict(resource(ref["id"],None,ref["rev"]),retired=True)
                        effects=ids
        elif verb=="create":
            requested=args.get("requestedId",{})
            key=requested.get("value","assigned")+("X" if requested.get("kind")=="prefix" else "")
            value=resource(key,args.get("body",{}),"r1")
            self.state[key]=value
            effects=[key]
        elif c.profile in ("select-refusal","compare-refusal"):err=(403,"permission-denied")
        elif c.profile=="outside-refused":err=(422,"limit-exceeded")
        elif value is None:err=(400,"invalid-parameter")
        else:
            source={x["id"]:x for x in population()}
            def project(item):
                if isinstance(item,str):item=source.get(item,dict(id=item,body={"count":43}))
                return dict(item,id=dict(id=item["id"],rev="r7"),type=item.get("type","Note"))
            value=list(map(project,value)) if isinstance(value,list) else project(value)
        if err:
            p=problem(*err,"never")
            if direct:return err[0],p
            outcome=dict(kind="fault",problem=p)
        else:
            if direct:return 200,value
            outcome=dict(kind="success",value=value)
        reply=dict(callId="core-1",cause="core-1",outcome=outcome)
        if effects:
            self.effects.extend(effects)
            reply["transaction"]="tx"+str(len(self.effects))
        return err[0] if err else 200,reply


