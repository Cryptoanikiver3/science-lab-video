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
    # Full consolidated liabilities are an explicitly different denominator.
    # Do not silently interpret unavailable component cells as zero.
    missing={}
    for row in (95,96,97,98,99,102,103,104):
        categories={}
        for y,c in sc.items():
            v=s.cell(row,c).value
            if not isinstance(v,(int,float)):
                k="blank" if v is None else "dash" if str(v).strip() in ("-","－","—","―") else "other_nonnumeric"
                categories[k]=categories.get(k,0)+1
        if categories:missing[str(row)]=categories
    tr=series(s,19,sc,"33");vg=series(s,44,sc,"43");ov=series(s,69,sc,"53")
    years=range(1995,2025)
    assert all(v>0 for v in total.values()) and all(v>=0 for v in interest.values())
    err=max(abs(total[y]-total[y-1]-tr[y]-vg[y]-ov[y]) for y in years)
    assert err<=1.0,"total liability stock-flow reconciliation failed"
    proxy={y:100*interest[y]/total[y-1] for y in years}
    avgproxy={y:100*interest[y]/((total[y-1]+total[y])/2) for y in years}
    pb={y:100*(lending[y]+interest[y]-receipt[y])/gd[y] for y in Y}
    ratio={y:100*total[y]/gd[y] for y in Y}
    growth={y:gd[y]/gd[y-1]-1 for y in years}
    residual={y:ratio[y]-(1+proxy[y]/100)/(1+growth[y])*ratio[y-1]+pb[y] for y in years}
    resid2={y:100*(total[y]-total[y-1]+lending[y]-receipt[y])/gd[y] for y in years}
    assert max(abs(residual[y]-resid2[y]) for y in years)<1e-9
    report={"stage":"v06b","utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"source_sha_verified":2,"period":"FY April-March","denominator":"consolidated GFS total financial liabilities, including potential non-debt instruments; not GFSM gross debt","component_nonnumeric_counts":missing,"gross_debt_status":"unverified; no implicit zero","stock_flow_check_max_abs_billion_JPY":round(err,8),"series":{"total_liabilities":meta(total),"gross_interest":meta(interest),"interest_receipts":meta(receipt),"primary_net_interest_adjusted":meta(pb),"nominal_gdp":meta(gd),"lagged_liability_interest_proxy":meta(proxy),"average_liability_interest_proxy":meta(avgproxy),"liabilities_to_gdp":meta(ratio),"nominal_growth":meta(growth),"residual":meta(residual)},"proxy_sensitivity_mean_abs_pp":round(statistics.mean(abs(proxy[y]-avgproxy[y]) for y in years),6),"proxy_is_contractual_effective_interest_rate":False,"calibrated":False,"publish":False,"limitations":["total liabilities may include non-debt instruments; not a gross-debt interest rate","market/nominal valuation","FY not CY","GFS primary balance may differ from SNA reference","no causal inference; residual is accounting remainder"]}
    # GFSM debt: sum the six included components directly. Missing excluded derivatives
    # are not filled. Cross-check years with all exclusions reported independently.
    included=[series(s,r,sc,str(k)) for r,k in [(95,6301),(96,6302),(97,6303),(98,6304),(102,6306),(104,6308)]]
    debt={y:sum(v[y] for v in included) for y in Y}
    eq=series(s,99,sc,"6305")
    checked={}
    excluded_missing=[]
    for y,c in sc.items():
        d=s.cell(103,c).value
        if isinstance(d,(int,float)) and math.isfinite(d):
            checked[y]=abs(total[y]-eq[y]-d-debt[y])
        else:excluded_missing.append(y)
    assert len(checked)==28 and max(checked.values())<=0.51
    assert all(x>0 for x in debt.values())
    dr={y:100*debt[y]/gd[y] for y in Y}
    ip={y:100*interest[y]/debt[y-1] for y in years}
    ipavg={y:100*interest[y]/((debt[y-1]+debt[y])/2) for y in years}
    rr={y:dr[y]-(1+ip[y]/100)/(1+growth[y])*dr[y-1]+pb[y] for y in years}
    rr2={y:100*(debt[y]-debt[y-1]+lending[y]-receipt[y])/gd[y] for y in years}
    assert max(abs(rr[y]-rr2[y]) for y in years)<1e-9
    report.update(stage="v06c",gross_debt_status="six GFSM debt components directly summed; SNA valuation",gross_debt_component_crosscheck_years=len(checked),gross_debt_component_crosscheck_max_abs_billion_JPY=round(max(checked.values()),8),excluded_derivative_missing_years=excluded_missing,excluded_values_imputed=False)
    report["series"].update(gfs_debt=meta(debt),gfs_debt_to_gdp=meta(dr),gfs_debt_lagged_interest_proxy=meta(ip),gfs_debt_average_interest_proxy=meta(ipavg),gfs_debt_residual=meta(rr))
    report["debt_proxy_denominator_sensitivity_mean_abs_pp"]=round(statistics.mean(abs(ip[y]-ipavg[y]) for y in years),6)
    report["debt_vs_total_liability_proxy_mean_abs_pp"]=round(statistics.mean(abs(ip[y]-proxy[y]) for y in years),6)
    report["limitations"].append("Debt sum excludes equity and derivatives; crosscheck 28/31, three missing excluded derivative cells not imputed. Full liability stock-flow checked; debt-specific stock-flow not yet checked. Interest burden proxy is not a nominal contractual rate.")
    print("MMT06_RESULT "+json.dumps(report),flush=True)
if __name__=="__main__":main()
