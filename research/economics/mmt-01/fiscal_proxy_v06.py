"""MMT-01 v06: same-vintage fiscal-year GFS debt and interest-burden proxy.
No raw observations in logs or public artifacts. Not a contractual interest rate.
"""
import datetime,hashlib,io,json,math,re,statistics,urllib.request
from pathlib import Path
import openpyxl
BASE="https://www.esri.cao.go.jp/jp/sna/data/data_list/kakuhou/files/2024/tables/"
FILES={"gfs":("2024s6_2_jp.xlsx","362f28742ebef20bb4e97036bb080f246e69c42d7856012b1a2d84356bcb6aad"),"gdp":("2024a1_jp.xlsx","08580f5fbe1b2472c759d0979fbb4c1e1ae6652cb3d6413087096707a412fac1")}
Y=range(1994,2025)
def sha(b):return hashlib.sha256(b).hexdigest()
def load(name):
    file,expected=FILES[name];url=BASE+file
    with urllib.request.urlopen(url,timeout=15) as f:
        assert f.geturl()==url
        b=f.read(2_000_001)
    assert len(b)<=2_000_000 and sha(b)==expected,"source vintage changed"
    return openpyxl.load_workbook(io.BytesIO(b),read_only=False,data_only=True)
def cols(ws,year_row,sector_row):
    # Merged year headings lie inside each five-column group.
    out={}
    for i,y in enumerate(Y):
        start=2+5*i;end=start+4
        labels=[str(ws.cell(year_row,c).value or "") for c in range(start,end+1)]
        assert any("("+str(y)+")" in x or "（"+str(y)+"）" in x for x in labels),"year mismatch"
        assert ws.cell(sector_row,end).value=="一般政府","sector mismatch"
        out[y]=end
    return out
def value(ws,r,c):
    v=ws.cell(r,c).value
    if isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v):return float(v)
    raise ValueError("Non-numeric observation; no implicit zero")
def label(ws,r,prefix):
    assert str(ws.cell(r,1).value).strip().startswith(prefix),"row identity mismatch"
def series(ws,r,columns,prefix):
    label(ws,r,prefix)
    return {y:value(ws,r,c) for y,c in columns.items()}
def meta(v):
    return {"observations":len(v),"first":min(v),"last":max(v),"sha256":sha(json.dumps(v,sort_keys=True).encode())}
def main():
    a=load("gfs");b=load("gdp")
    f=a["経常・資本取引"];s=a["金融資産・負債"];g=b["年度"]
    fc=cols(f,3,4);sc=cols(s,4,5)
    assert "１０億円" in str(f["A2"].value) and "１０億円" in str(s["A3"].value) and "１０億円" in str(g["A4"].value)
    assert "国内総生産" in str(g["A15"].value)
    gc={}
    for i,y in enumerate(Y,2):
        h=str(g.cell(5,i).value)
        expect=("平成"+str(y-1988) if y<=2018 else "令和"+("元" if y==2019 else str(y-2018)))+"年度"
        assert h==expect or (y==2019 and h=="令和1年度"),"GDP year mismatch"
        gc[y]=i
    gd={y:value(g,15,c) for y,c in gc.items()}
    assert all(v>0 for v in gd.values())
    interest=series(f,95,fc,"24")
    receipt=series(f,66,fc,"1411")
    lending=series(f,160,fc,"純貸出")
    total=series(s,94,sc,"63")
    # Debt under GFSM 7.237 excludes equity and derivatives. Check against component sum.
    eq=series(s,99,sc,"6305");deriv=series(s,103,sc,"6307")
    debt={y:total[y]-eq[y]-deriv[y] for y in Y}
    components=[series(s,r,sc,str(k)) for r,k in [(95,6301),(96,6302),(97,6303),(98,6304),(102,6306),(104,6308)]]
    max_component=max(abs(debt[y]-sum(x[y] for x in components)) for y in Y)
    # Source values rounded to 0.1 billion JPY; allow <=0.5 billion component error.
    assert max_component<=0.51,"debt component mismatch"
    assert all(v>0 for v in debt.values()) and all(v>=0 for v in interest.values())
    # Check all debt stock changes against transactions + valuation + other volume changes.
    def debtflow(base,p):
        t=series(s,base,sc,str(p))
        e=series(s,base+5,sc,str(p*100+5))
        d=series(s,base+9,sc,str(p*100+7))
        return {y:t[y]-e[y]-d[y] for y in Y}
    tr=debtflow(19,33);vg=debtflow(44,43);ov=debtflow(69,53)
    years=range(1995,2025)
    err=max(abs(debt[y]-debt[y-1]-tr[y]-vg[y]-ov[y]) for y in years)
    assert err<=1.0,"stock-flow reconciliation failed"
    proxy={y:100*interest[y]/debt[y-1] for y in years}
    avgproxy={y:100*interest[y]/((debt[y-1]+debt[y])/2) for y in years}
    pb={y:100*(lending[y]+interest[y]-receipt[y])/gd[y] for y in Y}
    # A net-interest primary balance includes interest receipts; keep this in residual.
    b_ratio={y:100*debt[y]/gd[y] for y in Y}
    growth={y:gd[y]/gd[y-1]-1 for y in years}
    residual={y:b_ratio[y]-(1+proxy[y]/100)/(1+growth[y])*b_ratio[y-1]+pb[y] for y in years}
    # Independent expression for the residual, using observed debt change.
    # It includes asset transactions and interest receipts, not merely market revaluations.
    resid2={y:100*(debt[y]-debt[y-1]+lending[y]-receipt[y])/gd[y] for y in years}
    assert max(abs(residual[y]-resid2[y]) for y in years)<1e-9
    report={"stage":"v06","utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"source_sha_verified":2,"period":"FY April-March","debt_coverage":"consolidated GFS debt instrument stock, SNA valuation; not nominal WEO debt","component_check_max_abs_billion_JPY":round(max_component,8),"stock_flow_check_max_abs_billion_JPY":round(err,8),"series":{"debt":meta(debt),"gross_interest":meta(interest),"interest_receipts":meta(receipt),"primary_net_interest_adjusted":meta(pb),"nominal_gdp":meta(gd),"lagged_stock_interest_proxy":meta(proxy),"average_stock_interest_proxy":meta(avgproxy),"debt_to_gdp":meta(b_ratio),"nominal_growth":meta(growth),"residual":meta(residual)},"proxy_sensitivity_mean_abs_pp":round(statistics.mean(abs(proxy[y]-avgproxy[y]) for y in years),6),"proxy_is_contractual_effective_interest_rate":False,"calibrated":False,"publish":False,"limitations":["market/nominal mixed valuation; stock denominator is broad debt not only interest bearing securities","FY not CY; no year-label merge","primary balance definition differs from prior SNA reference; GFS consolidated","no causal inference; residual is accounting remainder"]}
    print("MMT06_RESULT "+json.dumps(report),flush=True)
if __name__=="__main__":main()
