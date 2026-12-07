"""Verify prior WDI artifact, fetch optional official fiscal inventory, run fixed retrospective baselines."""
import csv,json,hashlib,math,statistics,datetime,urllib.request
from pathlib import Path
import numpy as np
from fetch_wdi import SERIES,YEARS
root=Path("mmt-01-data")
out=Path("mmt-01-empirical");out.mkdir(exist_ok=True)
def sha(b):return hashlib.sha256(b).hexdigest()
def verify():
    m=json.loads((root/"manifest.json").read_text())
    assert m["country"]=="JPN" and m["period"]==[1990,2024] and m["failed_series"]==0
    rows={y:{} for y in YEARS}
    for name,code in SERIES.items():
        raw=(root/(code+".json")).read_bytes()
        assert sha(raw)==m["series"][name]["sha256"]
        x=json.loads(raw);seen=set()
        for v in x[1]:
            y=int(v["date"]);assert y in YEARS and y not in seen and v["countryiso3code"]=="JPN" and v["indicator"]["id"]==code
            seen.add(y);rows[y][name]=v["value"]
        assert len(seen)==len(YEARS)
    seen=set()
    with (root/"japan-annual.csv").open() as f:
        for r in csv.DictReader(f):
            y=int(r["year"]);assert y in YEARS and y not in seen;seen.add(y)
            for name in SERIES:
                assert (float(r[name]) if r[name] else None)==rows[y][name]
    assert len(seen)==len(YEARS)
    return rows
def get(url,name):
    req=urllib.request.Request(url,headers={"User-Agent":"SCIENCE-LAB research/1.0"})
    with urllib.request.urlopen(req,timeout=12) as f:
        assert f.geturl().startswith("https://www.imf.org/")
        raw=f.read(5_000_001)
    assert len(raw)<=5_000_000
    (out/(name+".json")).write_bytes(raw)
    return json.loads(raw),sha(raw)
def fiscal():
    base="https://www.imf.org/external/datamapper/api/v1/"
    result={"retrieved_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"vintage":"current catalogue/data; historical estimate status not independently verified","series":{}}
    try:
        cat,h=get(base+"indicators","imf-catalogue");result["catalogue_sha"]=h
        cat=cat["indicators"]
    except Exception as e:
        result["catalogue_error"]=type(e).__name__;return result
    for code,words in {"GGXWDG_NGDP":["gross","debt"],"GGXONLB_NGDP":["primary"],"NGAP_NPGDP":["output","gap"]}.items():
        r={"url":base+code+"/JPN"}
        try:
            c=cat[code];r["metadata"]=c
            label=str(c.get("label","")).lower();unit=str(c.get("unit","")).lower()
            assert all(w in label for w in words) and ("percent" in unit or "%" in unit)
            data,h=get(r["url"],code);r["sha256"]=h
            vals=data["values"][code]["JPN"]
            kept={str(y):vals[str(y)] for y in YEARS if vals.get(str(y)) is not None}
            assert all(isinstance(v,(int,float)) and math.isfinite(v) for v in kept.values())
            r.update(observations=len(kept),missing_years=[y for y in YEARS if str(y) not in kept],status="inventory_only")
            (out/(code+"-1990-2024.json")).write_text(json.dumps(kept))
        except Exception as e:r.update(status="unverified",error=type(e).__name__)
        result["series"][code]=r
    return result
def forecast(rows):
    years=np.arange(1992,2025)
    x=np.array([[rows[y-1]["GDP_growth_pct"],rows[y-1]["CPI_inflation_pct"],rows[y-1]["unemployment_pct_ILO"],100*(rows[y-1]["FX_LCU_per_USD"]/rows[y-2]["FX_LCU_per_USD"]-1)] for y in years],float)
    assert np.isfinite(x).all()
    train=years<=2014;val=(years>=2015)&(years<=2019);test=years>=2020
    assert tuple(map(int,[train.sum(),val.sum(),test.sum()]))==(23,5,5)
    def ridge(X,y):
        mu=X[train].mean(axis=0);sd=X[train].std(axis=0);assert (sd>0).all()
        z=(X-mu)/sd
        yt=y[train];ym=yt.mean()
        return ym+z@np.linalg.solve(z[train].T@z[train]+np.eye(z.shape[1]),z[train].T@(yt-ym))
    res={}
    for i,key in enumerate(("GDP_growth_pct","CPI_inflation_pct")):
        y=np.array([rows[t][key] for t in years],float);assert np.isfinite(y).all()
        ps={"persistence":x[:,i],"training_mean":np.repeat(y[train].mean(),len(y)),"univariate_ridge":ridge(x[:,i:i+1],y),"multivariate_ridge":ridge(x,y)}
        metrics={}
        for label,p in ps.items():
            metrics[label]={k:{"mae":round(float(np.abs(p[s]-y[s]).mean()),6),"rmse":round(float(np.sqrt(((p[s]-y[s])**2).mean())),6)} for k,s in (("validation",val),("test",test))}
        res[key]={"metrics":metrics,"test_rows":[{"year":int(years[j]),"actual":round(float(y[j]),6),"predictions":{k:round(float(v[j]),6) for k,v in ps.items()}} for j in np.where(test)[0]]}
    return res
if __name__=="__main__":
    rows=verify()
    report={"event":"MMT01_EMPIRICAL_DIAGNOSTIC","wdi_raw_hashes_verified":5,"csv_verified":True,"fiscal":fiscal(),"forecast":forecast(rows),"train":[1992,2014],"validation":[2015,2019],"test":[2020,2024],"current_revised_vintage":True,"causal_identification":False,"calibrated_to_japan":False,"publish":False}
    (out/"report.json").write_text(json.dumps(report,indent=2))
    print("MMT01_EMPIRICAL_RESULT "+json.dumps(report),flush=True)
