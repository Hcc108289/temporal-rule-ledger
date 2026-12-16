"""Author CLI tests; all material is fictional."""
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT=Path(__file__).resolve().parents[1]


class TestLedger(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory(prefix="Alexandria author ")
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.a=self.root/"A store"
        self.b=self.root/"B store"
        self.call("init","course-A",self.a)
        self.call("init","course-B",self.b)

    def call(self,*argv,rc=0):
        p=subprocess.run([sys.executable,"-B","-S","-m","alexandria_ledger",*map(str,argv)],
                         cwd=ROOT,capture_output=True)
        self.assertEqual(p.returncode,rc,(argv,p.stdout,p.stderr))
        if rc==0:
            return json.loads(p.stdout)
        self.assertEqual(p.stdout,b"")

    def doc(self,name,d):
        f=self.root/(name+".json")
        f.write_text(json.dumps(d,ensure_ascii=False),encoding="utf-8")
        return f

    def add(self,ws,project,id_,concept,version,start,end,value):
        note="Fictional rule: "+value
        source=self.doc(project+"-"+id_,{"schema":"alexandria.source.v1","project":project,"id":id_,
            "title":"Fictional "+id_,"body":note,
            "facts":[{"concept":concept,"version":version,"start":start,"end":end,"value":value,"quote":note}]})
        r=self.call("ingest",ws,project,source)
        idem=self.call("ingest",ws,project,source)
        self.assertEqual(idem["status"],"UNCHANGED")
        return r,source

    def test_scoped_history_and_local_rebuild(self):
        r,first=self.add(self.a,"course-A","main","提交期限","v1","2026-01-01","2026-04-01","七天")
        self.assertEqual(r["at"],1)
        _,second=self.add(self.a,"course-A","echo","提交期限","v1","2026-02-01",None,"七天")
        self.add(self.a,"course-A","amend","提交期限","v2","2026-01-01",None,"四天")
        self.add(self.a,"course-A","extra","归档间隔","v1","2026-01-01",None,"一月")
        self.add(self.b,"course-B","main","提交期限","v1","2026-01-01",None,"三天")
        self.call("ingest",self.b,"course-B",first,rc=2)
        self.call("query",self.a,"course-B","提交期限","v1","2026-03-01",rc=2)
        self.call("source",self.a,"course-B","main",rc=2)
        q=self.call("query",self.a,"course-A","提交期限","v1","2026-03-01")
        self.assertEqual(q["status"],"FOUND")
        self.assertEqual(q["values"][0]["value"],"七天")
        self.assertEqual(len(q["values"][0]["evidence"]),2)
        self.assertEqual(self.call("query",self.a,"course-A","提交期限","v1","2026-04-01")
                         ["values"][0]["evidence"][0]["source_id"],"echo")
        stale=self.call("query",self.a,"course-A","提交期限","v2","2026-03-01")
        other=self.call("query",self.b,"course-B","提交期限","v1","2026-03-01")
        self.assertEqual(other["values"][0]["value"],"三天")
        self.call("derive",self.a,"course-A",self.doc("direct",{"id":"direct","dependencies":[
            {"kind":"claim","concept":"提交期限","version":"v1","day":"2026-03-01"}]}))
        self.call("derive",self.a,"course-A",self.doc("transitive",{"id":"transitive","dependencies":[
            {"kind":"conclusion","id":"direct"}]}))
        self.call("derive",self.a,"course-A",self.doc("stable",{"id":"stable","dependencies":[
            {"kind":"claim","concept":"归档间隔","version":"v1","day":"2026-03-01"}]}))
        stable=self.call("conclusion",self.a,"course-A","stable")
        self.call("derive",self.a,"course-A",self.doc("outside-date",{"id":"outside-date","dependencies":[
            {"kind":"claim","concept":"提交期限","version":"v1","day":"2026-01-15"}]}))
        self.call("derive",self.a,"course-A",self.doc("outside-child",{"id":"outside-child","dependencies":[
            {"kind":"conclusion","id":"outside-date"}]}))
        insulated=self.call("conclusion",self.a,"course-A","outside-child")
        self.add(self.a,"course-A","conflict","提交期限","v1","2026-02-01",None,"九天")
        conflict=self.call("query",self.a,"course-A","提交期限","v1","2026-03-01")
        self.assertEqual(conflict["status"],"CONFLICT")
        self.assertEqual(self.call("conclusion",self.a,"course-A","transitive")["status"],"NEEDS_REVIEW")
        result=self.call("withdraw",self.a,"course-A","conflict")
        self.assertEqual([(r["id"],r["reach"]) for r in result["conclusions"]],
                         [("direct","DIRECT"),("transitive","TRANSITIVE")])
        self.assertEqual(len(result["claims"]),1)
        self.assertIn({"id":"outside-date","recomputed":False},result["checked_conclusions"])
        self.assertNotIn("outside-child",{x["id"] for x in result["checked_conclusions"]})
        self.assertEqual(self.call("conclusion",self.a,"course-A","outside-child"),insulated)
        answer=self.call("query",self.a,"course-A","提交期限","v1","2026-03-01")
        self.assertEqual(answer["fingerprint"],q["fingerprint"])
        self.assertEqual(self.call("conclusion",self.a,"course-A","stable"),stable)
        self.assertEqual(self.call("query",self.a,"course-A","提交期限","v2","2026-03-01")["fingerprint"],
                         stale["fingerprint"])
        self.assertEqual(self.call("query",self.b,"course-B","提交期限","v1","2026-03-01"),other)
        self.call("source",self.a,"course-A","conflict",rc=2)
        past=self.call("query",self.a,"course-A","提交期限","v1","2026-03-01","--as-known",conflict["as_known"])
        self.assertEqual((past["view"],past["fingerprint"]),("HISTORICAL",conflict["fingerprint"]))
        self.assertEqual(self.call("source",self.a,"course-A","conflict","--as-known",conflict["as_known"])
                         ["view"],"HISTORICAL")
        self.assertEqual(self.call("withdraw",self.a,"course-A","main")["status"],"WITHDRAWN")
        remains=self.call("query",self.a,"course-A","提交期限","v1","2026-03-01")
        self.assertEqual((remains["status"],len(remains["values"][0]["evidence"])),("FOUND",1))
        self.assertEqual(self.call("query",self.a,"course-A","提交期限","v1","2026-01-03")["status"],"NOT_FOUND")
        self.assertEqual(self.call("verify",self.a,"course-A")["status"],"VERIFIED")
        frozen=self.root/"private freeze"
        self.call("freeze",self.a,"course-A",frozen)
        self.call("restore",frozen,"course-B",self.root/"wrong restored",rc=2)
        self.assertFalse((self.root/"wrong restored").exists())
        restored=self.root/"exact copy"
        self.call("restore",frozen,"course-A",restored)
        self.assertEqual(self.call("status",self.a,"course-A"),self.call("status",restored,"course-A"))
        self.assertEqual(self.call("query",restored,"course-A","提交期限","v1","2026-03-01"),remains)
        self.call("restore",frozen,"course-A",restored,rc=2)
        digest_path=frozen/"SHA256"
        self.assertEqual(digest_path.read_text().strip(),sha256((frozen/"snapshot.json").read_bytes()).hexdigest())
        digest_path.write_text("0"*64+"\n")
        self.call("restore",frozen,"course-A",self.root/"tampered",rc=2)

    def test_fail_closed(self):
        self.call("query",self.a,"course-A","提交期限","v1","2026-02-30",rc=2)
        self.call("query",self.a,"course-A","提交期限","v1","2026-02-01","--as-known",1,rc=2)
        dangling=self.doc("dangling",{"id":"cycle","dependencies":[{"kind":"conclusion","id":"cycle"}]})
        self.call("derive",self.a,"course-A",dangling,rc=2)
        self.call("withdraw",self.a,"course-A","none",rc=2)
        _,source=self.add(self.a,"course-A","main","同名","v1","2026-01-01",None,"四天")
        old=source.read_bytes()
        source.write_bytes(old+b" ")
        self.call("ingest",self.a,"course-A",source,rc=2)
        with sqlite3.connect(self.a/"ledger.sqlite") as db:
            db.execute("UPDATE catalog SET payload=?",(b"[]\n",))
        self.call("verify",self.a,"course-A",rc=2)


if __name__=="__main__":
    unittest.main()
