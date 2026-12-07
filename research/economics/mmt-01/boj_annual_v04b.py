"""Extract calendar-year BOJ estimates, no raw values in public outputs."""
import datetime,hashlib,io,json,math,re,statistics,urllib.request
from pathlib import Path
import openpyxl
URL="https://www.boj.or.jp/research/research_data/gap/gap.xlsx"
EXPECTED="924afcdfbd6f4ac58601963306455a0b239375c969ddb524e401b03bbf23ea8c"
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
    with urllib.request.urlopen(URL,timeout=15) as r:
        assert r.geturl()==URL
        raw=r.read(1000001)
    assert len(raw)<=1000000 and sha(raw)==EXPECTED,"changed source; inspect new vintage"
    wb=openpyxl.load_workbook(io.BytesIO(raw),data_only=True,read_only=True)
    a,b=wb["data1"],wb["data2"]
    assert (a["A3"].value,a["B3"].value,a["B5"].value)==("Quarterly","Output gap","%")
    assert b["A3"].value=="FY, semi-annual" and b["B3"].value=="Potential growth rate" and b["B5"].value=="y/y % chg."
    quarters={};half={}
    for t,v,*_ in a.iter_rows(min_row=6,max_col=2,values_only=True):
        m=re.fullmatch(r"(\d{4})\.([1-4])Q",str(t))
        if m and v is not None:
            k=tuple(map(int,m.groups()));assert k not in quarters and isinstance(v,(int,float)) and math.isfinite(v)
            quarters[k]=float(v)
    for t,v,*_ in b.iter_rows(min_row=6,max_col=2,values_only=True):
        m=re.fullmatch(r"(\d{4})\.([12])\s*:\s*(\d{4})\.([1-4])Q-(\d{4})\.([1-4])Q",str(t))
        if m and v is not None:
            fy,h,y1,q1,y2,q2=map(int,m.groups())
            assert (y1,q1,y2,q2)==((fy,2,fy,3) if h==1 else (fy,4,fy+1,1))
            assert isinstance(v,(int,float)) and math.isfinite(v)
            for k in [(y1,q1),(y2,q2)]:
                assert k not in half;half[k]=float(v)
    years=range(1990,2025)
    # Unweighted average of quarterly estimates. For potential growth,
    # assign half-year y/y estimates to their two covered quarters; proxy, not exact annual growth.
    gap={y:statistics.mean(quarters[y,q] for q in range(1,5)) for y in years if all((y,q) in quarters for q in range(1,5))}
    potential={y:statistics.mean(half[y,q] for q in range(1,5)) for y in years if all((y,q) in half for q in range(1,5))}
    def meta(v):return {"observations":len(v),"missing_years":[y for y in years if y not in v],"series_sha256":sha(json.dumps(v,sort_keys=True).encode())}
    report={"stage":"v04b","retrieved_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"source":URL,"source_sha256":sha(raw),"previous_source_sha_match":True,"output_gap":dict(meta(gap),unit="percent",method="calendar-year mean of four quarterly estimates"),"potential_growth":dict(meta(potential),unit="percent y/y",method="quarter-weighted mean of covered half-year estimates; annual proxy"),"raw_values_published":False,"commercial_reproduction_permission_pending":True,"calibrated":False,"publish":False}
    wb.close()
    print("MMT04B_RESULT "+json.dumps(report),flush=True)
    assert len(gap)==35 and len(potential)==35
if __name__=="__main__":main()
