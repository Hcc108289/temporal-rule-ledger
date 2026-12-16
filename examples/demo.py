"""Run the complete, fictional Alexandria walkthrough through the local CLI.

From the source checkout: python -B examples/demo.py NEW_DIR
The inputs are original teaching records. No private memory or model is used.
"""
from argparse import ArgumentParser
from hashlib import sha256
from html import escape
from pathlib import Path
import json
import os
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
FIX=Path(__file__).resolve().parent/"fixtures"
DAY="2031-02-12"
EARLIER="2031-02-09"
FILES=("fog-round1","fog-round2","fog-attachment","fog-naming-a","fog-naming-b","fog-correction","elm-round2")


def check(ok,msg):
    if not ok:
        raise ValueError(msg)


def hx(x):
    return sha256(x).hexdigest()


def put(path,body):
    with path.open("xb") as f:
        f.write(body)


def save(path,data):
    put(path,(json.dumps(data,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode("utf-8"))


def cli(*args,code=0):
    env=dict(os.environ,PYTHONUTF8="1",PYTHONNOUSERSITE="1")
    env.pop("PYTHONPATH",None)
    p=subprocess.run([sys.executable,"-B","-m","alexandria_ledger",*map(str,args)],cwd=ROOT,
                     env=env,capture_output=True,stdin=subprocess.DEVNULL,timeout=25)
    check(p.returncode==code,"unexpected local exit: "+args[0])
    if code:
        check(not p.stdout and bool(p.stderr),"a refused operation produced a result: "+args[0])
        return None
    check(not p.stderr,"unexpected diagnostic: "+args[0])
    return json.loads(p.stdout)


def values(result,expected):
    check([v["value"] for v in result["values"]]==expected,"answer values changed")


def run_lab(out):
    fog,elm=out/"fog",out/"elm"
    source=out/"fictional-sources"
    source.mkdir()
    original={}
    for name in FILES:
        data=(FIX/(name+".json")).read_bytes()
        original[name]=hx(data)
        put(source/(name+".json"),data)
    cli("init","fog",fog)
    cli("init","elm",elm)
    def use(action,*args,project="fog",workspace=None,code=0):
        if workspace is None:
            workspace=fog if project=="fog" else elm
        return cli(action,workspace,project,*args,code=code)
    def ingest(which,project="fog"):
        return use("ingest",source/(which+".json"),project=project)
    def query(concept="deadline",version="v2",day=DAY,*,known=None,project="fog",workspace=None):
        tail=["--as-known",known] if known is not None else []
        return use("query",concept,version,day,*tail,project=project,workspace=workspace)
    def claim(concept="deadline",version="v2",day=DAY):
        return {"kind":"claim","concept":concept,"version":version,"day":day}
    def derive(name,deps,project="fog"):
        p=out/(project+"-"+name+".spec.json")
        save(p,{"id":name,"dependencies":deps})
        r=use("derive",p,project=project)
        check(r["status"]=="RESOLVED","initial dependencies failed: "+name)
    def conclusion(name,project="fog",workspace=None):
        return use("conclusion",name,project=project,workspace=workspace)
    for n in FILES[:5]:
        check(ingest(n)["status"]=="INGESTED","course source not admitted")
    check(ingest("elm-round2",project="elm")["status"]=="INGESTED","other project source missing")
    duplicate=ingest("fog-round2")
    check(duplicate["status"]=="UNCHANGED" and duplicate["at"]==5
          and not duplicate["claims"] and not duplicate["conclusions"],"duplicate re-import wrote history")
    use("ingest",source/"elm-round2.json",code=2)
    cli("query",elm,"fog","deadline","v2",DAY,code=2)
    check(query("deadline","v1","2031-02-10")["status"]=="NOT_FOUND","old rule leaked past exclusive end")

    # All maintained results are materialized via the real fixed derivation API.
    derive("posting-check",[claim()])
    derive("reminder-check",[{"kind":"conclusion","id":"posting-check"},claim("format")])
    derive("old-syllabus",[claim("deadline","v1",EARLIER)])
    derive("attachment-check",[claim("format")])
    derive("posting-check",[claim()],project="elm")
    iso_before=use("status",project="elm")
    unaffected={
        "历史旧版":conclusion("old-syllabus"),
        "同项目附件":conclusion("attachment-check"),
        "另一项目":conclusion("posting-check",project="elm"),
    }
    def still():
        return {"历史旧版":conclusion("old-syllabus"),
                "同项目附件":conclusion("attachment-check"),
                "另一项目":conclusion("posting-check",project="elm")}
    prior=use("status")["seq"]
    original_answer=query()
    values(original_answer,["24 小时"])
    values(query("deadline","v1",EARLIER),["48 小时"])
    other=query(project="elm")
    values(other,["72 小时"])
    disputed=query("naming")
    check(disputed["status"]=="CONFLICT" and len(disputed["values"])==2,"overlap was guessed")
    initial_changed={k:conclusion(k) for k in ["posting-check","reminder-check"]}
    cut=use("withdraw","deadline-v2")
    after_cut=query()
    check(after_cut["status"]=="NOT_FOUND" and after_cut["view"]=="CURRENT","retired source returned as current")
    check(ingest("fog-round2")["status"]=="UNCHANGED" and query()==after_cut,
          "duplicate source revived a withdrawal")
    use("source","deadline-v2",code=2)
    earlier=query(known=prior)
    check(earlier["view"]=="HISTORICAL" and earlier["as_known"]==prior
          and earlier["fingerprint"]==original_answer["fingerprint"],"historical view did not preserve its explicit cutoff")
    values(earlier,["24 小时"])
    old_src=use("source","deadline-v2","--as-known",prior)
    check(old_src["view"]=="HISTORICAL" and old_src["hash"]==original["fog-round2"],
          "historical citation points to the wrong bytes")
    expected_paths=[("posting-check","DIRECT"),("reminder-check","TRANSITIVE")]
    def impact(update,state):
        c=update["conclusions"]
        check([(r["id"],r["reach"]) for r in c]==expected_paths
              and all(r["status"]==state and r["before"]!=r["after"]
                      and r["after"]==conclusion(r["id"])["fingerprint"] for r in c),
              "scope or transitive repair did not reproduce")
        check([(r["concept"],r["version"]) for r in update["claims"]]==[("deadline","v2")],
              "unrelated rule index was touched")
    impact(cut,"NEEDS_REVIEW")
    check({x["id"]:x["before"] for x in cut["conclusions"]}
          =={k:v["fingerprint"] for k,v in initial_changed.items()},
          "withdrawal did not reference the accepted prior results")
    check(still()==unaffected and use("status",project="elm")==iso_before,
          "unrelated checks were changed by a withdrawal")
    repair=ingest("fog-correction")
    final=query()
    values(final,["36 小时"])
    check(final["status"]=="FOUND" and final["view"]=="CURRENT" and still()==unaffected,
          "repair must not alter other checks")
    impact(repair,"RESOLVED")
    check(query(known=cut["at"])["status"]=="NOT_FOUND" and query(known=prior)==earlier
          and query(project="elm")==other and use("status",project="elm")==iso_before,
          "repair changed history or another project")
    show=use("source","deadline-correction")
    item=final["values"][0]["evidence"][0]
    check(item["source_id"]=="deadline-correction" and show["hash"]==item["source_sha256"]
          ==original["fog-correction"] and item["quote"] in show["source"]["body"],
          "current citation does not match the exact original")

    statuses={"fog":use("verify"),"elm":use("verify",project="elm")}
    check(all(r["status"]=="VERIFIED" for r in statuses.values()),"replay verification failed")
    before_freeze=use("status")
    freeze=out/"private-full-history"
    sealed=use("freeze",freeze)
    check(sealed["status"]=="FROZEN_PRIVATE_HISTORY" and sealed["sha256"]==hx((freeze/"snapshot.json").read_bytes()),
          "private history checksum mismatch")
    cli("restore",freeze,"elm",out/"should-not-restore",code=2)
    check(not (out/"should-not-restore").exists(),"another project accepted private history")
    restored=out/"fog-restored"
    check(cli("restore",freeze,"fog",restored)==statuses["fog"],"restored ledger not verified")
    check(use("status",workspace=restored)==before_freeze==use("status")
          and query(workspace=restored)==final and query(known=prior,workspace=restored)==earlier
          and conclusion("posting-check",workspace=restored)==conclusion("posting-check"),
          "migration affected current, historical or derived results")
    use("source","deadline-v2",workspace=restored,code=2)
    check(all(hx((FIX/(n+".json")).read_bytes())==original[n] for n in FILES),"demo source changed")
    data={"schema":"alexandria.teaching-demo.v1","fictional":True,
          "day":DAY,"prior":earlier,"withdrawn_current":after_cut,"corrected_current":final,
          "other_project":other,"conflict":disputed,
          "withdrawal_impact":cut["conclusions"],"repair_impact":repair["conclusions"],
          "unaffected":{k:v["fingerprint"] for k,v in unaffected.items()},
          "source_hash":show["hash"],"migration":statuses["fog"],"other_verification":statuses["elm"],
          "wrong_project_restore_refused":True,"withdrawn_hidden_by_default":True}
    save(out/"demo-evidence.json",data)
    put(out/"00-start.html",render(data).encode("utf-8"))
    print("Demo complete. Open 00-start.html in the new directory.")
    print(json.dumps({"html":hx((out/"00-start.html").read_bytes()),
                      "evidence":hx((out/"demo-evidence.json").read_bytes())},sort_keys=True))


CSS="""
:root{--ink:#253742;--soft:#4a626b;--paper:#fffefa;--line:#cbd8d9;--sea:#0a5a5b;--sea-bg:#e9f3ee;--rust:#934724;--rust-bg:#fbefe7;color-scheme:light}
*{box-sizing:border-box}
body{margin:0;background:#eef2ed;color:var(--ink);font:16px/1.65 "Segoe UI","PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif;overflow-wrap:anywhere}
main{max-width:985px;margin:1.6rem auto;background:var(--paper);padding:1.4rem clamp(1rem,4.5vw,3.5rem);border-top:5px solid var(--ink)}
header,footer{display:flex;align-items:baseline;justify-content:space-between;gap:.25rem 1rem;flex-wrap:wrap}
header{border-bottom:1px solid var(--line);padding-bottom:.7rem}
header b{font:700 1.17rem Georgia,serif}
header span,footer,small,.scope{color:var(--soft);font-size:.86rem}
h1,h2,p,ul{margin:0}
h1{font:700 clamp(1.66rem,4.35vw,2.55rem)/1.28 "Songti SC","Noto Serif CJK SC","STSong",serif;margin:1.35rem 0 .45rem}
h2{font-size:1.11rem}
.current{background:var(--sea-bg);border-left:4px solid var(--sea);margin:.95rem 0 1.1rem;padding:.75rem .95rem}
.current h2{color:var(--sea)}
.current p{margin:.3rem 0 0}
a,summary{color:var(--sea)}
a{text-underline-offset:.2em;text-decoration-thickness:1px}
a:focus-visible,summary:focus-visible{outline:2px solid var(--sea);outline-offset:3px}
.timeline{margin:.9rem 0 1rem;border-block:1px solid var(--line)}
.note{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.6fr);gap:.25rem 1rem;padding:.49rem 0;font-size:.95rem}
.note+.note{border-top:1px solid var(--line)}
.gap{color:var(--rust)}
.wide{display:grid;grid-template-columns:1fr 1fr;gap:1rem 1.8rem}
.wide p{margin:.3rem 0 .5rem;font-size:.93rem}
.static{padding:.28rem 0;border-bottom:1px solid var(--line);font-size:.87rem;display:flex;justify-content:space-between;gap:.65rem}
code{font-size:.86em}
details{margin-top:1rem;border-top:1px solid var(--line)}
summary{padding:.63rem .05rem;cursor:pointer;font-weight:650}
details div{padding:0 .15rem .8rem}
footer{border-top:1px solid var(--line);padding-top:.65rem;margin-top:.25rem}
@media(max-width:630px){main{margin:0;padding-top:.9rem}body{font-size:15px}h1{margin-top:1rem}.note,.wide{grid-template-columns:1fr}.wide{gap:.9rem}.current{padding:.63rem .73rem}}
@media print{@page{size:A4;margin:12mm}body{font-size:10pt;background:#fff}main{margin:0;padding:.4rem 0}section{break-inside:avoid}.current{print-color-adjust:exact;-webkit-print-color-adjust:exact}}
"""


def render(d):
    h=escape
    front=d["corrected_current"]["values"][0]
    quote=front["evidence"][0]["quote"]
    unchanged="".join(f'<div class="static"><span>{h(k)}</span><code>{h(v[:12])}</code></div>'
                      for k,v in d["unaffected"].items())
    conflicts=d["conflict"]["values"]
    return f"""<!doctype html><html lang="zh-Hans"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none';form-action 'none'">
<title>Alexandria · 两个时点的一条规则</title><style>{CSS}</style></head><body><main>
<header><b>Project Alexandria</b><span>Temporal Rule Ledger · 虚构课纲</span></header>
<h1>同一适用日，答案怎么变了</h1>
<p>查“雾线实验课”第二版在 <b>{h(d["day"])}</b> 适用的提交时限。适用日保持不变，改变的是账本已收录和已撤回的来源。</p>
<section class="current"><h2>按当前账：{h(front["value"])}</h2>
<p>原文：{h(quote)}</p><p><a href="fictional-sources/fog-correction.json">打开已核更正来源</a> · <code>SHA-256 {h(d["source_hash"][:12])}…</code></p></section>
<section><h2>什么时候知道什么</h2>
<div class="timeline">
<div class="note"><b>历史账 · 第 {d["prior"]["as_known"]} 条截止</b><span>曾记 24 小时。<a href="fictional-sources/fog-round2.json">只作历史查阅的原件</a>，不当作当前规则。</span></div>
<div class="note"><b class="gap">撤回后 · 第 {d["withdrawn_current"]["as_known"]} 条</b><span>无有效来源。没拿旧版 48 小时或别的课纲补答案。</span></div>
<div class="note"><b>更正后 · 第 {d["corrected_current"]["as_known"]} 条</b><span>现在查同一天，得到 36 小时。此前历史账仍可按明确截止序号核对。</span></div>
</div>
<p class="scope">事件序号是各项目自己的收录进度，不是日期，也不是跨项目通用的时间。</p></section>
<section class="wide">
<div><h2>只重做受影响的两环</h2>
<p>撤回使“发布检查”直接缺证、“发送提醒前检查”间接受影响，两者都标待复核。更正后这两环重新验证。</p>
<p>下列结果完整指纹未变；右侧仅显示前 12 位。</p>{unchanged}</div>
<div><h2>同名不混用，冲突不猜</h2>
<p>白榆绘图课使用相同的规则名与来源编号，隔离账本中一直是 <b>{h(d["other_project"]["values"][0]["value"])}</b>。</p>
<p>同一版本另有两份命名说明重叠：{h(conflicts[0]["value"])} 和 {h(conflicts[1]["value"])}。两条来源都给出，不编造唯一答案。</p></div>
</section>
<details><summary>检查两份账、导出迁移与证据</summary><div>
<p>源库完整重放已验证。把雾线账迁到新目录后，当前值、历史截点、派生检查和撤回状态均相同。拿雾线快照当白榆资料恢复会被拒绝。</p>
<p><a href="demo-evidence.json">完整核对记录与指纹</a>。迁移快照包含撤回原件，不是脱敏或擦除。这里全部虚构；实际工作目录不应置入公开仓库。</p>
</div></details>
<footer><span>不查私人记忆，不调用模型或网络</span><span>本地合成证据，未对外发布</span></footer>
</main></body></html>"""


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path,help="new local directory")
    a=p.parse_args()
    try:
        check((ROOT/"alexandria_ledger"/"__main__.py").is_file(),"run from the matching source checkout")
        check(not a.directory.is_symlink(),"choose a new ordinary directory")
        out=a.directory.resolve()
        out.mkdir(mode=0o700)
        run_lab(out)
    except (OSError,ValueError,KeyError,ArithmeticError,subprocess.TimeoutExpired) as e:
        msg=str(e) if type(e) is ValueError else type(e).__name__
        p.exit(2,"Demo stopped without replacing prior output: "+msg+"\n")


if __name__=="__main__":
    main()
