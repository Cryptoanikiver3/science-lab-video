"""MMT-01 v04: source/coverage audit. No raw commercial redistribution, calibration or publication."""
import json,hashlib,datetime,urllib.request,urllib.parse,io,re,math
from html.parser import HTMLParser
from pathlib import Path
import openpyxl
Y=set(range(1990,2025))
HOSTS={"www.imf.org","www.boj.or.jp","api.worldbank.org"}
report={"stage":"v04","utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"publish":False,"calibrated":False,"requests":[],"series":{}}
def hashb(b):return hashlib.sha256(b).hexdigest()
class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        u=urllib.parse.urlsplit(newurl)
        if u.scheme!="https" or u.hostname not in HOSTS:raise ValueError("unexpected redirect")
        return super().redirect_request(req,fp,code,msg,headers,newurl)
def fetch(url):
    u=urllib.parse.urlsplit(url);assert u.scheme=="https" and u.hostname in HOSTS
    r={"url":url};report["requests"].append(r)
    try:
        with urllib.request.build_opener(Redirect()).open(urllib.request.Request(url,headers={"User-Agent":"SCIENCE-LAB research/1.0"}),timeout=15) as f:
            b=f.read(8_000_001);assert len(b)<=8_000_000
            r.update(http=f.status,sha256=hashb(b),bytes=len(b))
        return b
    except Exception as e:
        r.update(error=type(e).__name__,http=getattr(e,"code",None));raise
def record(name,v,meta):
    assert v and all(y in Y and math.isfinite(x) for y,x in v.items())
    report["series"][name]={"status":"acquired","observations":len(v),"missing_years":sorted(Y-set(v)),"value_sha256":hashb(json.dumps(v,sort_keys=True).encode()),"metadata":meta}
def fail(name,e):report["series"][name]={"status":"unverified","error":type(e).__name__}
def imf():
    base="https://www.imf.org/external/datamapper/api/v2/"
    cat=json.loads(fetch(base+"indicators"))["indicators"]
    # Inspect catalogue rather than assume WEO legacy identifiers.
    report["catalogue_candidates"]={k:{x:m.get(x) for x in ("label","unit","dataset","source","last-modified")} for k,m in cat.items() if any(s in str(m.get("label","")).lower() for s in ("primary net lending","interest paid","interest payments","gross debt position","output gap","overall fiscal balance"))}
    names={"primary":"GGXONLB_G01_GDP_PT","balance":"GGXCNL_G01_GDP_PT","debt":"GGXWDG_G01_GDP_PT"}
    vals={};meta={}
    for name,c in names.items():
        try:
            m=cat[c];label=m["label"].lower();unit=m["unit"].lower()
            assert ("gdp" in unit) and ("%" in unit or "percent" in unit)
            assert ("primary" in label if name=="primary" else ("lending" in label or "balance" in label) if name=="balance" else "debt" in label and "gross" in label)
            raw=fetch(base+c+"/JPN")
            v=json.loads(raw)["values"][c]["JPN"];v={int(y):float(x) for y,x in v.items() if int(y) in Y and x is not None}
            meta[name]={k:m.get(k) for k in ("label","unit","dataset","source","last-modified")}
            record("FM_"+name,v,dict(meta[name],code=c,source_sha256=hashb(raw)))
            vals[name]=v
        except Exception as e:fail("FM_"+name,e)
    # Net interest burden is a definition-dependent difference, not gross interest expense.
    if len(vals)==3 and len({(m["dataset"],m["source"],m["last-modified"]) for m in meta.values()})==1:
        common=set(vals["primary"])&set(vals["balance"])&set(vals["debt"])
        n={y:vals["primary"][y]-vals["balance"][y] for y in common}
        record("implied_net_interest_GDP",n,{"formula":"primary balance minus overall balance; same fiscal monitor vintage","not_gross_interest":True,"not_effective_interest_rate":True})
    report["effective_interest_rate_status"]="not identified; requires definition-matched gross interest expense, prior debt stock and nominal GDP"
class Links(HTMLParser):
    def __init__(self):super().__init__();self.xlsx=[]
    def handle_starttag(self,t,attrs):
        if t=="a":
            href=dict(attrs).get("href","")
            if href.lower().split("?")[0].endswith(".xlsx"):self.xlsx.append(href)
def boj():
    page="https://www.boj.or.jp/research/research_data/gap/index.htm"
    p=Links();p.feed(fetch(page).decode("utf-8"));links=list(dict.fromkeys(urllib.parse.urljoin(page,h) for h in p.xlsx))
    assert len(links)==1
    raw=fetch(links[0]);wb=openpyxl.load_workbook(io.BytesIO(raw),read_only=True,data_only=True)
    # Report schema and coverage; raw workbook is not redistributed.
    schema=[]
    for ws in wb.worksheets:
        heads=[]
        for row in ws.iter_rows(min_row=1,max_row=12,max_col=min(ws.max_column or 1,18),values_only=True):
            heads.append([str(x)[:150] if x is not None else None for x in row])
        schema.append({"name":ws.title,"max_row":ws.max_row,"max_column":ws.max_column,"header_preview":heads})
    report["boj_workbook"]={"status":"downloaded_schema_audit","url":links[0],"sha256":hashb(raw),"sheets":schema,"commercial_reproduction_permission_pending":True}
    wb.close()
if __name__=="__main__":
    for name,fn in (("IMF",imf),("BOJ",boj)):
        try:fn()
        except Exception as e:report[name+"_error"]=type(e).__name__
    Path("mmt-v04-report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print("MMT04_RESULT "+json.dumps(report,ensure_ascii=False),flush=True)
