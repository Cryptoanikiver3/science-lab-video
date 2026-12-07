"""Bounded official source acquisition probe. No calibration or publication."""
import csv,io,json,hashlib,datetime,math,urllib.request,urllib.error
from pathlib import Path
from urllib.parse import urlsplit
YEARS=set(range(1990,2025))
HOSTS={"www.imf.org","stats.bis.org","sdmx.oecd.org"}
report={"study":"MMT-01","stage":"v0.3 source expansion","utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"publish":False,"calibrated":False,"series":{},"requests":[]}
class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        u=urlsplit(newurl)
        if u.scheme!="https" or u.hostname not in HOSTS:raise ValueError("unapproved redirect")
        return super().redirect_request(req,fp,code,msg,headers,newurl)
def get(url,accept):
    rec={"url":url};report["requests"].append(rec)
    try:
        u=urlsplit(url);assert u.scheme=="https" and u.hostname in HOSTS
        with urllib.request.build_opener(SafeRedirect()).open(urllib.request.Request(url,headers={"Accept":accept,"User-Agent":"SCIENCE-LAB-research/1.0"}),timeout=15) as r:
            raw=r.read(8_000_001);assert len(raw)<=8_000_000
            rec.update(http=r.status,sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw),content_type=r.headers.get("Content-Type"))
        return raw,rec
    except Exception as e:
        rec.update(error=type(e).__name__,http=getattr(e,"code",None));raise
def inventory(name,values,meta,rec):
    assert all(y in YEARS and math.isfinite(v) for y,v in values.items())
    assert values
    report["series"][name]={"status":"acquired","metadata":meta,"observations":len(values),"missing_years":sorted(YEARS-set(values)),"source_sha256":rec["sha256"],"source_url":rec["url"],"series_values_sha256":hashlib.sha256(json.dumps(values,sort_keys=True).encode()).hexdigest()}
def failure(name,e):report["series"][name]={"status":"unavailable_or_unverified","error":str(e)[:180] if isinstance(e,ValueError) else type(e).__name__}
def imf():
    base="https://www.imf.org/external/datamapper/api/v2/"
    codes={"GGXWDG_NGDP":("gross","debt"),"GGXCNL_NGDP":("net","lending"),"GGXONLB_NGDP":("primary",),"NGAP_NPGDP":("output","gap")}
    try:
        raw,rec=get(base+"indicators","application/json");cat=json.loads(raw)["indicators"]
    except Exception as e:
        for c in codes:failure(c,e)
        return
    for c,words in codes.items():
        try:
            if c not in cat:raise ValueError("Not present in official DataMapper catalogue")
            meta=cat[c];assert all(w in meta["label"].lower() for w in words) and "percent" in meta["unit"].lower()
            raw,rec=get(base+c+"/JPN","application/json")
            j=json.loads(raw);v=j["values"][c]["JPN"]
            vals={int(y):float(x) for y,x in v.items() if int(y) in YEARS and x is not None}
            inventory(c,vals,{k:meta.get(k) for k in ("label","unit","source","dataset","projection-year","last-modified")},rec)
        except Exception as e:failure(c,e)
def bis():
    name="BIS_policy_rate_annual_mean"
    try:
        raw,rec=get("https://stats.bis.org/api/v1/data/WS_CBPOL/M.JP?startPeriod=1990-01&endPeriod=2024-12&format=csvfile","text/csv")
        rows=list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
        vals={};units=set();titles=set()
        for r in rows:
            assert r["REF_AREA"]=="JP" and r["FREQ"]=="M"
            t=r["TIME_PERIOD"];y=int(t[:4]);m=int(t[5:7]);assert y in YEARS and 1<=m<=12
            units.add(r.get("UNIT_MEASURE",""));titles.add(r.get("TITLE",""))
            if r["OBS_VALUE"]:
                assert (y,m) not in vals;vals[y,m]=float(r["OBS_VALUE"])
        assert len(units)==1 and len(titles)==1 and "policy rate" in next(iter(titles)).lower()
        annual={y:sum(vals[y,m] for m in range(1,13))/12 for y in YEARS if all((y,m) in vals for m in range(1,13))}
        inventory(name,annual,{"dataset":"BIS WS_CBPOL M.JP","unit_codes":sorted(units),"title":sorted(titles),"aggregation":"mean of 12 monthly observations; not effective government debt rate","monthly_count":len(vals)},rec)
    except Exception as e:failure(name,e)
def oecd():
    name="OECD_real_wage_PPP"
    try:
        url="https://sdmx.oecd.org/public/rest/data/OECD.ELS.SAE,DSD_EARNINGS@AV_AN_WAGE,1.0/JPN..USD_PPP....?startPeriod=1990&endPeriod=2024&dimensionAtObservation=AllDimensions"
        raw,rec=get(url,"application/vnd.sdmx.data+csv;version=1.0.0")
        rows=list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
        assert rows and all(r["REF_AREA"]=="JPN" and r["UNIT_MEASURE"]=="USD_PPP" for r in rows)
        # Select only constant prices Q, never mix current and constant price rows.
        r=[r for r in rows if r.get("PRICE_BASE")=="Q"]
        assert r
        dims=[k for k in r[0] if k not in ("TIME_PERIOD","OBS_VALUE","OBS_STATUS","CONF_STATUS","DECIMALS","OBS_CONF","OBS_PRE_BREAK")]
        stable={k:sorted({x.get(k,"") for x in r}) for k in dims}
        # Explicitly require one distinct series, no accidental aggregation.
        assert all(len(v)==1 for k,v in stable.items() if k not in ("OBS_STATUS","OBS_CONF"))
        vals={}
        for x in r:
            y=int(x["TIME_PERIOD"]);assert y in YEARS and y not in vals
            if x["OBS_VALUE"]:vals[y]=float(x["OBS_VALUE"])
        inventory(name,vals,{"dataset":"OECD average annual wages","unit":"constant-price USD PPP; full-time equivalent wage, not disposable income","dimensions":stable},rec)
    except Exception as e:failure(name,e)
if __name__=="__main__":
    imf();bis();oecd()
    report["remaining"]=["effective government debt interest rate","primary balance if not acquired","output gap if not acquired","domestic currency real wage alternative and vintage/coverage verification","data rights and source archive verification"]
    report["raw_data_publication"]=False
    report["acquired_series_count"]=sum(v["status"]=="acquired" for v in report["series"].values())
    Path("mmt-source-v03-report.json").write_text(json.dumps(report,indent=2))
    print("MMT03_SOURCE_RESULT "+json.dumps(report),flush=True)
