"""Physically separated project database with indexed temporal provenance."""
from base64 import b64encode, b64decode
from contextlib import contextmanager
from datetime import date
import hashlib
import json
import re
import sqlite3
import stat

ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
CAP=1024*1024
TOTAL=16*CAP
SOURCE="alexandria.source.v1"
FROZEN="alexandria.snapshot.v1"
ZERO="0"*64


class Blocked(ValueError):
    pass


def need(ok,msg):
    if not ok:
        raise Blocked(msg)


def enc(d):
    return (json.dumps(d,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()


def sha(b):
    return hashlib.sha256(b).hexdigest()


def decode(b):
    def pairs(items):
        value=dict(items)
        need(len(value)==len(items),"duplicate JSON field")
        return value
    def bad(_):
        raise Blocked("invalid number")
    return json.loads(b.decode("utf-8-sig"),object_pairs_hook=pairs,parse_constant=bad)


def raw(path,cap=CAP):
    s=path.lstat()
    need(stat.S_ISREG(s.st_mode) and not getattr(s,"st_file_attributes",0)&0x400 and s.st_size <= cap,
         "invalid file or size")
    with path.open("rb") as f:
        b=f.read(cap+1)
    need(len(b)==s.st_size,"file changed while reading")
    return b


def text(s,n=12000):
    return isinstance(s,str) and 0<len(s)<=n and "\0" not in s


def key(s):
    need(isinstance(s,str) and ID.fullmatch(s),"invalid local identifier")
    return s


def day(s):
    need(isinstance(s,str) and len(s)==10 and date.fromisoformat(s).isoformat()==s,"invalid ISO date")
    return s


def validate_source(b,project):
    s=decode(b)
    need(isinstance(s,dict) and set(s)=={"schema","project","id","title","body","facts"}
         and s["schema"]==SOURCE and s["project"]==project,"source schema or project mismatch")
    key(s["id"])
    need(text(s["title"],512) and text(s["body"],CAP),"invalid title/body")
    need(isinstance(s["facts"],list) and 1<=len(s["facts"])<=64,"invalid fact count")
    seen=set()
    for f in s["facts"]:
        need(isinstance(f,dict) and set(f)=={"concept","version","start","end","value","quote"},"invalid fact")
        need(text(f["concept"],256) and text(f["value"]) and text(f["quote"])
             and f["value"] in f["quote"] and f["quote"] in s["body"],"missing exact excerpt")
        key(f["version"])
        day(f["start"])
        need(f["end"] is None or day(f["end"])>f["start"],"invalid interval")
        fingerprint=sha(enc(f))
        need(fingerprint not in seen,"duplicate fact")
        seen.add(fingerprint)
    enc(s)
    return s


def setup(db,project):
    key(project)
    for d in (
        "CREATE TABLE project (id TEXT PRIMARY KEY)",
        "CREATE TABLE log (seq INTEGER PRIMARY KEY, action TEXT, payload BLOB, checksum TEXT)",
        "CREATE TABLE sources (id TEXT PRIMARY KEY, added INTEGER, removed INTEGER, raw BLOB, checksum TEXT)",
        "CREATE TABLE facts (concept TEXT, version TEXT, sid TEXT, ord INTEGER, body BLOB, PRIMARY KEY(concept,version,sid,ord))",
        "CREATE INDEX facts_source ON facts(sid)",
        "CREATE TABLE catalog (concept TEXT, version TEXT, payload BLOB, PRIMARY KEY(concept,version))",
        "CREATE TABLE derived (id TEXT PRIMARY KEY, spec BLOB, result BLOB, created INTEGER)",
        "CREATE TABLE edges (kind TEXT, source TEXT, version TEXT, target TEXT, PRIMARY KEY(kind,source,version,target))",
    ):
        db.execute(d)
    db.execute("INSERT INTO project VALUES (?)",(project,))


@contextmanager
def open_db(ws,project,fresh=False):
    key(project)
    path=ws/"ledger.sqlite"
    if fresh:
        ws.mkdir(mode=0o700)
        db=sqlite3.connect(path,timeout=5)
    else:
        meta=path.lstat()
        need(stat.S_ISREG(meta.st_mode) and not getattr(meta,"st_file_attributes",0)&0x400,"invalid database file")
        db=sqlite3.connect(path.resolve().as_uri()+"?mode=rw",uri=True,timeout=5)
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            if fresh:
                setup(db,project)
            need(db.execute("SELECT id FROM project").fetchall()==[(project,)],"project mismatch")
            yield db
    finally:
        db.close()


def seq(db):
    row=db.execute("SELECT seq,checksum FROM log ORDER BY seq DESC LIMIT 1").fetchone()
    return row if row else (0,ZERO)


def append(db,action,payload):
    n,h=seq(db)
    n+=1
    checksum=sha(enc([n,action,h,sha(payload)]))
    db.execute("INSERT INTO log VALUES (?,?,?,?)",(n,action,payload,checksum))
    return n


def source_slice(db,concept,version,n):
    sql=("SELECT f.body FROM facts f JOIN sources s ON s.id=f.sid "
         "WHERE f.concept=? AND f.version=? AND s.added<=? AND (s.removed IS NULL OR s.removed>?) "
         "ORDER BY f.sid,f.ord")
    return [decode(row[0]) for row in db.execute(sql,(concept,version,n,n))]


def refresh_claim(db,concept,version,n):
    old=db.execute("SELECT payload FROM catalog WHERE concept=? AND version=?",(concept,version)).fetchone()
    current=enc(source_slice(db,concept,version,n))
    db.execute("INSERT OR REPLACE INTO catalog VALUES (?,?,?)",(concept,version,current))
    return {"concept":concept,"version":version,"before":sha(old[0]) if old else None,"after":sha(current)}


def claim(db,project,concept,version,d,n=None):
    need(text(concept,256),"invalid concept")
    key(version)
    day(d)
    if n is None:
        item=db.execute("SELECT payload FROM catalog WHERE concept=? AND version=?",(concept,version)).fetchone()
        rows=decode(item[0]) if item else []
    else:
        need(type(n) is int and 0<=n<=seq(db)[0],"event sequence out of range")
        rows=source_slice(db,concept,version,n)
    buckets={}
    for r in rows:
        if r["start"]<=d and (r["end"] is None or d<r["end"]):
            buckets.setdefault(r["value"],[]).append({k:r[k] for k in (
                "source_id","source_sha256","title","quote","start","end")})
    values=[{"value":v,"evidence":buckets[v]} for v in sorted(buckets)]
    answer={"project":project,"concept":concept,"version":version,"day":d,"values":values,
            "status":"NOT_FOUND" if not values else "FOUND" if len(values)==1 else "CONFLICT"}
    return {**answer,"fingerprint":sha(enc(answer)),"view":"CURRENT" if n is None else "HISTORICAL",
            "as_known":seq(db)[0] if n is None else n}


def evaluate(db,project,i,spec):
    results=[]
    for d in spec["dependencies"]:
        if d["kind"]=="claim":
            value=claim(db,project,d["concept"],d["version"],d["day"])
        else:
            value=derived(db,d["id"])
        results.append({**d,"status":value["status"],"fingerprint":value["fingerprint"]})
    answer={"project":project,"id":i,"dependencies":results,
            "status":"RESOLVED" if all(r["status"] in {"FOUND","RESOLVED"} for r in results)
            else "NEEDS_REVIEW"}
    return {**answer,"fingerprint":sha(enc(answer))}


def derived(db,i):
    key(i)
    row=db.execute("SELECT result FROM derived WHERE id=?",(i,)).fetchone()
    need(row is not None,"unknown conclusion")
    return decode(row[0])


def add_derived(db,project,b):
    spec=decode(b)
    need(isinstance(spec,dict) and set(spec)=={"id","dependencies"},"invalid conclusion")
    i=key(spec["id"])
    deps=spec["dependencies"]
    need(isinstance(deps,list) and 1<=len(deps)<=64,"invalid dependencies")
    need(db.execute("SELECT COUNT(*) FROM derived").fetchone()[0]<256,"conclusion cap")
    need(db.execute("SELECT 1 FROM derived WHERE id=?",(i,)).fetchone() is None,"conclusion exists")
    seen=set()
    edges=set()
    for d in deps:
        need(isinstance(d,dict) and d.get("kind") in {"claim","conclusion"},"invalid dependency")
        if d["kind"]=="claim":
            need(set(d)=={"kind","concept","version","day"} and text(d["concept"],256),"invalid claim dependency")
            key(d["version"])
            day(d["day"])
            edges.add(("claim",d["concept"],d["version"]))
        else:
            need(set(d)=={"kind","id"},"invalid conclusion dependency")
            derived(db,d["id"])
            edges.add(("conclusion",d["id"],""))
        fingerprint=sha(enc(d))
        need(fingerprint not in seen,"duplicate dependency")
        seen.add(fingerprint)
    result=evaluate(db,project,i,spec)
    n=append(db,"derive",b)
    db.execute("INSERT INTO derived VALUES (?,?,?,?)",(i,b,enc(result),n))
    db.executemany("INSERT INTO edges VALUES (?,?,?,?)",[(*edge,i) for edge in sorted(edges)])
    return result


def refresh_derived(db,project,keys):
    keyset=set(keys)
    direct={r[0] for c,v in keys for r in db.execute(
        "SELECT target FROM edges WHERE kind='claim' AND source=? AND version=?",(c,v))}
    queued=set(direct)
    checked=[]
    changes=[]
    while queued:
        # Created sequence is a topological order because forwards declarations
        # are disallowed. A changed node may queue all of its own dependents.
        slots=",".join("?" for _ in queued)
        i,b,blob=db.execute(
            "SELECT id,spec,result FROM derived WHERE id IN ("+slots+") ORDER BY created LIMIT 1",
            tuple(sorted(queued))).fetchone()
        queued.remove(i)
        previous=decode(blob)
        direct_change=False
        if i in direct:
            for d in previous["dependencies"]:
                if d["kind"]=="claim" and (d["concept"],d["version"]) in keyset:
                    item=claim(db,project,d["concept"],d["version"],d["day"])
                    direct_change=direct_change or item["fingerprint"]!=d["fingerprint"]
        parent_change=any(d["kind"]=="conclusion" and derived(db,d["id"])["fingerprint"]!=d["fingerprint"]
                          for d in previous["dependencies"])
        checked.append({"id":i,"recomputed":direct_change or parent_change})
        if not direct_change and not parent_change:
            continue
        result=evaluate(db,project,i,decode(b))
        if previous["fingerprint"]==result["fingerprint"]:
            continue
        db.execute("UPDATE derived SET result=? WHERE id=?",(enc(result),i))
        changes.append({"id":i,"reach":"DIRECT" if direct_change else "TRANSITIVE",
                        "before":previous["fingerprint"],"after":result["fingerprint"],"status":result["status"]})
        queued.update(r[0] for r in db.execute(
            "SELECT target FROM edges WHERE kind='conclusion' AND source=? AND version=''",(i,)))
    return checked,changes


def refresh(db,project,keys,n):
    keys=sorted(set(keys))
    claims=[refresh_claim(db,c,v,n) for c,v in keys]
    checked,changes=refresh_derived(db,project,keys)
    return {"at":n,"claims":claims,"checked_conclusions":checked,"conclusions":changes}


def ingest(db,project,b):
    s=validate_source(b,project)
    id_=s["id"]
    h=sha(b)
    old=db.execute("SELECT raw FROM sources WHERE id=?",(id_,)).fetchone()
    if old:
        need(old[0]==b,"different original already uses this source id")
        return {"status":"UNCHANGED","at":seq(db)[0],"claims":[],"checked_conclusions":[],"conclusions":[]}
    count,total=db.execute("SELECT COUNT(*),coalesce(SUM(length(raw)),0) FROM sources").fetchone()
    need(count<256 and total+len(b)<=TOTAL,"project source size cap")
    n=append(db,"ingest",b)
    db.execute("INSERT INTO sources VALUES (?,?,NULL,?,?)",(id_,n,b,h))
    keys=[]
    for i,f in enumerate(s["facts"]):
        c,v=f["concept"],f["version"]
        item={**f,"source_id":id_,"source_sha256":h,"title":s["title"]}
        db.execute("INSERT INTO facts VALUES (?,?,?,?,?)",(c,v,id_,i,enc(item)))
        keys.append((c,v))
    return {"status":"INGESTED",**refresh(db,project,keys,n)}


def withdraw(db,project,id_):
    key(id_)
    r=db.execute("SELECT removed FROM sources WHERE id=?",(id_,)).fetchone()
    need(r is not None and r[0] is None,"source unavailable or already withdrawn")
    n=append(db,"withdraw",enc(id_))
    db.execute("UPDATE sources SET removed=? WHERE id=?",(n,id_))
    keys=db.execute("SELECT DISTINCT concept,version FROM facts WHERE sid=?",(id_,)).fetchall()
    return {"status":"WITHDRAWN",**refresh(db,project,keys,n)}


def source(db,id_,n=None):
    key(id_)
    latest=seq(db)[0]
    requested=latest if n is None else n
    need(type(requested) is int and 0<=requested<=latest,"event sequence out of range")
    row=db.execute("SELECT added,removed,raw,checksum FROM sources WHERE id=?",(id_,)).fetchone()
    need(row is not None and row[0]<=requested and (row[1] is None or row[1]>requested),
         "source not visible at selected sequence")
    return {"view":"CURRENT" if n is None else "HISTORICAL","as_known":requested,
            "hash":row[3],"source":decode(row[2])}


def snapshot(db,project):
    records=[{"seq":n,"action":a,"payload":b64encode(b).decode("ascii"),"hash":h}
             for n,a,b,h in db.execute("SELECT seq,action,payload,checksum FROM log ORDER BY seq")]
    return {"schema":FROZEN,"project":project,"events":records}


def replay(db,project,obj):
    need(isinstance(obj,dict) and set(obj)=={"schema","project","events"}
         and obj["schema"]==FROZEN and obj["project"]==project and isinstance(obj["events"],list)
         and len(obj["events"])<=768,"snapshot schema/project mismatch")
    for record in obj["events"]:
        need(isinstance(record,dict) and set(record)=={"seq","action","payload","hash"},"invalid event")
        b=b64decode(record["payload"],validate=True)
        a=record["action"]
        need(len(b)<=CAP,"oversized event")
        if a=="ingest":
            ingest(db,project,b)
        elif a=="withdraw":
            withdraw(db,project,decode(b))
        elif a=="derive":
            need(len(b)<=64*1024,"oversized conclusion event")
            add_derived(db,project,b)
        else:
            raise Blocked("unknown event")
        need(seq(db)==(record["seq"],record["hash"]),"event sequence/checksum mismatch")


def verify(db,project):
    obj=snapshot(db,project)
    copy=sqlite3.connect(":memory:")
    try:
        setup(copy,project)
        replay(copy,project,obj)
        # Exhaustive rebuild of current materializations: deliberately do not
        # use affected-key/edge selection for this check.
        n=seq(copy)[0]
        copy.execute("DELETE FROM catalog")
        for c,v in copy.execute("SELECT DISTINCT concept,version FROM facts ORDER BY 1,2").fetchall():
            refresh_claim(copy,c,v,n)
        for i,b in copy.execute("SELECT id,spec FROM derived ORDER BY created").fetchall():
            rebuilt=evaluate(copy,project,i,decode(b))
            copy.execute("UPDATE derived SET result=? WHERE id=?",(enc(rebuilt),i))
        for table in ("log","catalog","sources","facts","derived","edges"):
            query="SELECT * FROM "+table+" ORDER BY 1,2,3"
            need(db.execute(query).fetchall()==copy.execute(query).fetchall(),"rebuild disagrees with local index")
    finally:
        copy.close()
    return {"status":"VERIFIED","events":seq(db)[0]}


def status(db,project):
    return {"project":project,"seq":seq(db)[0],
            "claims":[{"concept":c,"version":v,"fingerprint":sha(p)}
                      for c,v,p in db.execute("SELECT * FROM catalog ORDER BY 1,2")],
            "conclusions":[{"id":i,"fingerprint":decode(b)["fingerprint"]}
                           for i,b in db.execute("SELECT id,result FROM derived ORDER BY id")]}
