"""Fetch a dated WDI snapshot for descriptive MMT-01 data inventory; not calibration."""
import hashlib,json,datetime,urllib.request,csv,math
from pathlib import Path
SERIES={"GDP_growth_pct":"NY.GDP.MKTP.KD.ZG","CPI_inflation_pct":"FP.CPI.TOTL.ZG","unemployment_pct_ILO":"SL.UEM.TOTL.ZS","FX_LCU_per_USD":"PA.NUS.FCRF","population":"SP.POP.TOTL"}
YEARS=list(range(1990,2025))
def get(url):
    req=urllib.request.Request(url,headers={"User-Agent":"SCIENCE-LAB-research/1.0"})
    with urllib.request.urlopen(req,timeout=15) as r:
        if r.geturl().split("/")[2]!="api.worldbank.org":raise ValueError("Unexpected host")
        return r.read()
def main():
    out=Path("mmt-01-data");out.mkdir(exist_ok=True)
    meta={"study":"MMT-01","retrieved_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"country":"JPN","period":[1990,2024],"vintage":"current revised WDI snapshot, not historical real-time data","publish":False,"series":{},"missing_required":["general government primary balance","gross debt","policy/effective debt interest rate","capacity/output gap","real wages"],"status":"descriptive inventory only"}
    rows={y:{} for y in YEARS};failed=0
    for name,code in SERIES.items():
        url=f"https://api.worldbank.org/v2/country/JPN/indicator/{code}?date=1990:2024&format=json&per_page=100"
        record={"url":url,"code":code}
        try:
            raw=get(url);(out/(code+".json")).write_bytes(raw)
            obj=json.loads(raw);assert isinstance(obj,list) and len(obj)==2 and int(obj[0]["pages"])==1
            seen=set()
            for x in obj[1]:
                y=int(x["date"]);assert y in YEARS and y not in seen and x["countryiso3code"]=="JPN" and x["indicator"]["id"]==code
                seen.add(y);v=x["value"]
                if v is not None:assert isinstance(v,(int,float)) and math.isfinite(v)
                rows[y][name]=v
            record.update(sha256=hashlib.sha256(raw).hexdigest(),lastupdated=obj[0].get("lastupdated"),label=obj[1][0]["indicator"]["value"],observations=sum(rows[y].get(name) is not None for y in YEARS),missing_years=[y for y in YEARS if rows[y].get(name) is None])
        except Exception as e:
            failed+=1;record["error_type"]=type(e).__name__
            for y in YEARS:rows[y].pop(name,None)
        meta["series"][name]=record
    with (out/"japan-annual.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=["year",*SERIES]);w.writeheader()
        for y in YEARS:w.writerow(dict(year=y,**rows[y]))
    meta["complete_case_years"]=sum(all(rows[y].get(n) is not None for n in SERIES) for y in YEARS)
    meta["failed_series"]=failed
    (out/"manifest.json").write_text(json.dumps(meta,indent=2))
    print("MMT01_WDI_INVENTORY "+json.dumps(meta),flush=True)
    if failed:raise SystemExit(1)
if __name__=="__main__":main()
