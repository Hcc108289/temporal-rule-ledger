"""Query exact dated rules and repair only affected derived checks."""
from argparse import ArgumentParser
from pathlib import Path
import sqlite3
import sys
from . import __version__
from . import core as c


def only(path,b):
    with path.open("xb") as f:
        f.write(b)


def main(argv=None):
    p=ArgumentParser(description=__doc__)
    p.add_argument("--version",action="version",version=__version__)
    sub=p.add_subparsers(dest="action",required=True)
    for name,args in (
        ("init",("project","destination")),("ingest",("ws","project","file")),
        ("query",("ws","project","concept","version","day")),("source",("ws","project","id")),
        ("withdraw",("ws","project","id")),("derive",("ws","project","file")),
        ("conclusion",("ws","project","id")),("status",("ws","project")),
        ("verify",("ws","project")),("freeze",("ws","project","destination")),
        ("restore",("snapshot","project","destination")),
    ):
        a=sub.add_parser(name)
        for field in args:
            a.add_argument(field,type=Path if field in {"ws","file","destination","snapshot"} else str)
        if name in {"query","source"}:
            a.add_argument("--as-known",type=int)
    a=p.parse_args(argv)
    try:
        if a.action=="init":
            with c.open_db(a.destination,a.project,True) as db:
                out=c.status(db,a.project)
        elif a.action=="restore":
            index=c.raw(a.snapshot/"snapshot.json",48*c.CAP)
            marker=c.raw(a.snapshot/"SHA256",65)
            c.need(marker==(c.sha(index)+"\n").encode(),"snapshot checksum mismatch")
            item=c.decode(index)
            probe=sqlite3.connect(":memory:")
            try:
                c.setup(probe,a.project)
                c.replay(probe,a.project,item)
            finally:
                probe.close()
            with c.open_db(a.destination,a.project,True) as db:
                c.replay(db,a.project,item)
                out=c.verify(db,a.project)
        else:
            with c.open_db(a.ws,a.project) as db:
                if a.action=="query":
                    out=c.claim(db,a.project,a.concept,a.version,a.day,a.as_known)
                elif a.action=="source":
                    out=c.source(db,a.id,a.as_known)
                elif a.action=="ingest":
                    out=c.ingest(db,a.project,c.raw(a.file))
                elif a.action=="withdraw":
                    out=c.withdraw(db,a.project,a.id)
                elif a.action=="derive":
                    out=c.add_derived(db,a.project,c.raw(a.file,64*1024))
                elif a.action=="conclusion":
                    out=c.derived(db,a.id)
                elif a.action=="status":
                    out=c.status(db,a.project)
                elif a.action=="verify":
                    out=c.verify(db,a.project)
                else:
                    c.verify(db,a.project)
                    b=c.enc(c.snapshot(db,a.project))
                    a.destination.mkdir(mode=0o700)
                    only(a.destination/"snapshot.json",b)
                    only(a.destination/"SHA256",(c.sha(b)+"\n").encode())
                    out={"status":"FROZEN_PRIVATE_HISTORY","sha256":c.sha(b),"events":c.seq(db)[0]}
    except c.Blocked as e:
        print(str(e),file=sys.stderr)
        return 2
    except (ValueError,TypeError,KeyError,RecursionError,OSError,sqlite3.Error):
        print("Local ledger operation did not complete.",file=sys.stderr)
        return 2
    sys.stdout.buffer.write(c.enc(out))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
