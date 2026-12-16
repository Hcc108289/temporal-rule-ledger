"""Exercise the installed local runtime with fictional sources only."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]


class LocalInstallTest(unittest.TestCase):
    def cli(self, *args, rc=0):
        p=subprocess.run([sys.executable,"-B",*map(str,args)],cwd=ROOT,
                         capture_output=True,timeout=30,check=False)
        self.assertEqual(p.returncode,rc,p.stderr.decode(errors="replace"))
        return p.stdout

    def test_recovery_from_installed_archive(self):
        setup=ROOT/"tools/portable.py"
        with TemporaryDirectory(prefix="fictional ledger install 中文 ") as td:
            p=Path(td);a=p/"a.pyz";b=p/"b.pyz";dest=p/"new install"
            fingerprint=self.cli(setup,"build",ROOT,a).decode().strip()
            self.assertEqual(self.cli(setup,"build",ROOT,b).decode().strip(),fingerprint)
            self.assertEqual(a.read_bytes(),b.read_bytes())
            self.cli(setup,"install",a,"0"*64,dest,rc=2)
            self.assertFalse(dest.exists())
            self.cli(setup,"install",a,fingerprint,dest)
            self.cli(setup,"install",a,fingerprint,dest,rc=2)
            app=dest/"Alexandria.pyz"
            self.assertEqual(sha256(app.read_bytes()).hexdigest(),fingerprint)
            w=p/"fictional A";restore=p/"restored A";backup=p/"private snapshot"
            src=p/"source.json"
            sample={"schema":"alexandria.source.v1","project":"fiction-A","id":"s",
                    "title":"Fiction","body":"Limit: 12 fictional units.",
                    "facts":[{"concept":"limit","version":"v1","start":"2026-02-01",
                              "end":"2026-03-01","value":"12","quote":"Limit: 12 fictional units."}]}
            data=json.dumps(sample).encode();src.write_bytes(data)
            def call(*args,rc=0):
                raw=self.cli(app,*args,rc=rc)
                return json.loads(raw) if rc==0 else None
            call("init","fiction-A",w)
            call("ingest",w,"fiction-A",src)
            args=("limit","v1","2026-02-20")
            self.assertEqual(call("query",w,"fiction-A",*args)["status"],"FOUND")
            call("query",w,"fiction-B",*args,rc=2)
            call("withdraw",w,"fiction-A","s")
            self.assertEqual(call("query",w,"fiction-A",*args)["status"],"NOT_FOUND")
            self.assertEqual(call("query",w,"fiction-A",*args,"--as-known","1")["status"],"FOUND")
            call("source",w,"fiction-A","s",rc=2)
            call("freeze",w,"fiction-A",backup)
            call("restore",backup,"fiction-B",restore,rc=2)
            self.assertFalse(restore.exists())
            call("restore",backup,"fiction-A",restore)
            self.assertEqual(call("query",restore,"fiction-A",*args),call("query",w,"fiction-A",*args))
            call("verify",restore,"fiction-A")
            self.assertEqual(src.read_bytes(),data)


if __name__=="__main__":
    unittest.main()
