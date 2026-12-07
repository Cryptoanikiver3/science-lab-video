"""MMT-01 v07: verify six debt stock-flow identities and FY output gap.
No raw observations published. Fixed-vintage acquisition checks only.
"""
import datetime,hashlib,io,json,math,re,statistics,urllib.request
import openpyxl
from fiscal_proxy_v06 import load,cols,series,meta,Y
def main():
    w=load("gfs")
    s=w["金融資産・負債"]; sc=cols(s,4,5)
    codes=(1,2,3,4,6,8)
    offsets=(1,2,3,4,8,10)
    groups={}
    for k,off in zip(codes,offsets):
        groups[k]={}
        for name,base,prefix in [("stock",94,63),("transaction",19,33),("valuation",44,43),("volume",69,53)]:
            r=base+off
            groups[k][name]=series(s,r,sc,str(prefix*100+k))
    years=range(1995,2025)
    check={}
    for k,g in groups.items():
        errors=[abs(g["stock"][y]-g["stock"][y-1]-g["transaction"][y]-g["valuation"][y]-g["volume"][y]) for y in years]
        check[str(k)]={"years":len(errors),"max_abs_billion_JPY":round(max(errors),8),"within_rounding":max(errors)<=0.21}
    assert all(x["within_rounding"] for x in check.values()),"component stock-flow mismatch"
    totalerr=max(abs(sum(g["stock"][y]-g["stock"][y-1]-g["transaction"][y]-g["valuation"][y]-g["volume"][y] for g in groups.values())) for y in years)
    assert totalerr<=1.0
    debt={y:sum(g["stock"][y] for g in groups.values()) for y in Y}
    assert meta(debt)["sha256"]=="a56c86ab3c6adf9e0afe20cd99eee938d6b440352bef7296d0dba53d443fa329"
    url="https://www.boj.or.jp/research/research_data/gap/gap.xlsx"
    with urllib.request.urlopen(url,timeout=15) as r:
        assert r.geturl()==url
        raw=r.read(1000001)
    assert len(raw)<=1000000 and hashlib.sha256(raw).hexdigest()=="924afcdfbd6f4ac58601963306455a0b239375c969ddb524e401b03bbf23ea8c"
    wb=openpyxl.load_workbook(io.BytesIO(raw),data_only=True,read_only=True)
    a,b=wb["data1"],wb["data2"]
    assert (a["A3"].value,a["B3"].value,a["B5"].value)==("Quarterly","Output gap","%")
    assert b["A3"].value=="FY, semi-annual" and b["B3"].value=="Potential growth rate" and b["B5"].value=="y/y % chg."
    q={};h={}
    for t,v,*_ in a.iter_rows(min_row=6,max_col=2,values_only=True):
        m=re.fullmatch(r"(\d{4})\.([1-4])Q",str(t))
        if m and v is not None:
            k=tuple(map(int,m.groups()));assert k not in q and isinstance(v,(int,float)) and math.isfinite(v)
            q[k]=float(v)
    for t,v,*_ in b.iter_rows(min_row=6,max_col=2,values_only=True):
        m=re.fullmatch(r"(\d{4})\.([12])\s*:\s*(\d{4})\.([1-4])Q-(\d{4})\.([1-4])Q",str(t))
        if m and v is not None:
            y,i,y1,q1,y2,q2=map(int,m.groups());assert (y1,q1,y2,q2)==((y,2,y,3) if i==1 else (y,4,y+1,1))
            assert (y,i) not in h and isinstance(v,(int,float)) and math.isfinite(v)
            h[y,i]=float(v)
    fy={y:statistics.mean(q[k] for k in [(y,2),(y,3),(y,4),(y+1,1)]) for y in Y if all(k in q for k in [(y,2),(y,3),(y,4),(y+1,1)])}
    pot={y:statistics.mean([h[y,1],h[y,2]]) for y in Y if (y,1) in h and (y,2) in h}
    assert len(fy)==31 and len(pot)==31
    result={"stage":"v07a","utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"source_sha_verified":2,"debt_component_checks":check,"debt_aggregate_max_abs_billion_JPY":round(totalerr,8),"debt_stock_sha_matches_v06":True,"fy_gap":dict(meta(fy),method="mean Apr-Jun through Jan-Mar quarterly estimates"),"fy_potential":dict(meta(pot),method="mean two fiscal-half y/y estimates; proxy"),"period":"FY April-March","raw_values_published":False,"calibrated":False,"publish":False}
    print("MMT07A_RESULT "+json.dumps(result),flush=True)
if __name__=="__main__":main()
