"""MMT-01 v07a: independently reconcile debt stocks/flows and fiscal-year alignment.
Only schema, counts, hashes and diagnostics in public logs. No raw values or policy inference.
"""
import datetime,io,json,math,re,statistics,urllib.request,unicodedata
import openpyxl
import fiscal_proxy_v06 as f
import boj_annual_v04b as b
Y=list(f.Y)
def norm(x):return unicodedata.normalize("NFKC",str(x or "")).strip()
def debt():
    wb=f.load("gfs");s=wb["金融資産・負債"];cols=f.cols(s,4,5)
    assert "10億円" in norm(s["A3"].value),"GFS unit mismatch"
    rows=[(95,6301),(96,6302),(97,6303),(98,6304),(102,6306),(104,6308)]
    components={};vectors=[]
    for row,code in rows:
        v={k:f.series(s,row-offset,cols,str(code-delta)) for k,offset,delta in (("stock",0,0),("transaction",75,3000),("valuation",50,2000),("other",25,1000))}
        err={y:v["stock"][y]-v["stock"][y-1]-v["transaction"][y]-v["valuation"][y]-v["other"][y] for y in Y[1:]}
        components[str(code)]={"years":len(err),"max_abs_error_billion_JPY":round(max(map(abs,err.values())),8),"stock_sha256":f.meta(v["stock"])["sha256"]}
        vectors.append(v)
    totals={k:{y:sum(v[k][y] for v in vectors) for y in Y} for k in ("stock","transaction","valuation","other")}
    err={y:totals["stock"][y]-totals["stock"][y-1]-totals["transaction"][y]-totals["valuation"][y]-totals["other"][y] for y in Y[1:]}
    prev=json_load("research/economics/mmt-01/source-v06-result.json")["report"]["series"]["gfs_debt"]["sha256"]
    assert f.meta(totals["stock"])["sha256"]==prev,"prior debt SHA mismatch"
    wb.close()
    return {"source_sha_verified":True,"prior_debt_series_sha_match":True,"components":components,"component_checks":sum(x["years"] for x in components.values()),"aggregate_years":len(err),"max_abs_error_billion_JPY":round(max(map(abs,err.values())),8),"component_pass":all(x["max_abs_error_billion_JPY"]<=0.21 for x in components.values()),"aggregate_pass":max(map(abs,err.values()))<=1.0,"no_missing_imputed":True}
def json_load(p):
    with open(p) as r:return json.load(r)
def fetch(url,expected=None):
    with urllib.request.urlopen(url,timeout=15) as r:
        assert r.geturl()==url
        raw=r.read(2_000_001)
    assert len(raw)<=2_000_000
    h=f.sha(raw)
    if expected:assert h==expected
    return openpyxl.load_workbook(io.BytesIO(raw),read_only=False,data_only=True),h
def gap():
    wb,h=fetch(b.URL,b.EXPECTED);a=wb["data1"];p=wb["data2"]
    assert (a["A3"].value,a["B3"].value,a["B5"].value)==("Quarterly","Output gap","%")
    assert p["A3"].value=="FY, semi-annual" and p["B3"].value=="Potential growth rate" and p["B5"].value=="y/y % chg."
    q={};half={}
    for t,v in a.iter_rows(min_row=6,max_col=2,values_only=True):
        m=re.fullmatch(r"(\d{4})\.([1-4])Q",str(t))
        if m and v is not None:
            k=tuple(map(int,m.groups()));assert k not in q and isinstance(v,(int,float)) and math.isfinite(v);q[k]=float(v)
    for t,v in p.iter_rows(min_row=6,max_col=2,values_only=True):
        m=re.fullmatch(r"(\d{4})\.([12])\s*:\s*(\d{4})\.([1-4])Q-(\d{4})\.([1-4])Q",str(t))
        if m and v is not None:
            y,k,y1,q1,y2,q2=map(int,m.groups());assert (y1,q1,y2,q2)==((y,2,y,3) if k==1 else (y,4,y+1,1))
            assert (y,k) not in half and isinstance(v,(int,float)) and math.isfinite(v);half[y,k]=float(v)
    keys=lambda y:[(y,2),(y,3),(y,4),(y+1,1)]
    annual={y:statistics.mean(q[k] for k in keys(y)) for y in Y if all(k in q for k in keys(y))}
    pot={y:statistics.mean(half[y,k] for k in (1,2)) for y in Y if all((y,k) in half for k in (1,2))}
    wb.close()
    return {"source_sha256":h,"FY_gap":f.meta(annual),"FY_potential_growth_proxy":f.meta(pot),"gap_missing":sorted(set(Y)-annual.keys()),"potential_missing":sorted(set(Y)-pot.keys()),"method":"FY Apr-Mar four quarterly mean; two FY half-year y/y estimates mean, proxy only"}
def macro():
    g=f.load("gdp")["年度"]
    real,hr=fetch(f.BASE+"2024ffm1rn_jp.xlsx","feb8277f0eb59513c8b0e6fbdd00da77401da0739c91d6c2cc729295029390f0")
    price,hp=fetch(f.BASE+"2024ffm1dn_jp.xlsx","dc0c6009fe38413e4da47fc4d54f930035b830fd1ec307a080fdce7b44285d5c")
    r=real["実数"];p=price["実数"]
    assert "2020暦年連鎖価格" in norm(r["A4"].value)
    assert "実質:連鎖方式" in norm(r["A1"].value)
    assert "デフレーター:連鎖方式" in norm(p["A1"].value)
    assert "国内総生産" in norm(r["A48"].value) and "国内総生産" in norm(p["A44"].value)
    n={};v={};d={}
    for c,y in enumerate(Y,2):
        expect=("平成"+str(y-1988) if y<=2018 else "令和"+("元" if y==2019 else str(y-2018)))+"年度"
        assert all(norm(w.cell(5,c).value)==expect or y==2019 and norm(w.cell(5,c).value)=="令和1年度" for w in (g,r,p)),"FY label mismatch"
        n[y]=f.value(g,15,c);v[y]=f.value(r,48,c);d[y]=f.value(p,44,c)
    assert all(x>0 for arr in (n,v,d) for x in arr.values())
    err=max(abs(100*n[y]/v[y]-d[y]) for y in Y)
    prior=json_load("research/economics/mmt-01/source-v06-result.json")["report"]["series"]["nominal_gdp"]["sha256"]
    assert f.meta(n)["sha256"]==prior,"prior nominal GDP SHA mismatch"
    grow={y:100*(v[y]/v[y-1]-1) for y in Y[1:]}
    infl={y:100*(d[y]/d[y-1]-1) for y in Y[1:]}
    return {"source_sha_verified":3,"nominal_gdp_prior_sha_match":True,"deflator_level_max_abs_error_index_points":round(err,8),"deflator_identity_rounding_pass":err<=0.11,"real_GDP":f.meta(v),"GDP_deflator":f.meta(d),"real_growth_pct":f.meta(grow),"GDP_deflator_inflation_pct":f.meta(infl),"CPI_equivalence":False}
def gdp_schema():
    results={}
    for k,file in (("real","2024ffm1rn_jp.xlsx"),("deflator","2024ffm1dn_jp.xlsx")):
        try:
            wb,h=fetch(f.BASE+file)
            # Only header strings, coordinates and labels; no numeric values.
            schema=[]
            for s in wb.worksheets:
                labels=[]
                for row in s.iter_rows():
                    for c in row[:5]:
                        if isinstance(c.value,str):
                            t=norm(c.value)
                            if "国内総生産" in t or "単位" in t or "年度" in t and len(t)<18 or "連鎖" in t or "デフレーター" in t:
                                labels.append([c.coordinate,t[:100]])
                schema.append({"name":s.title,"rows":s.max_row,"columns":s.max_column,"labels":labels[:50]})
            results[k]={"source_sha256":h,"file":file,"schema":schema}
            wb.close()
        except Exception as e:results[k]={"error_type":type(e).__name__}
    return results
if __name__=="__main__":
    report={"stage":"v07b","utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"period":"FY April-March","publish":False,"calibrated":False}
    for k,fn in (("debt",debt),("capacity",gap),("macro",macro)):
        try:report[k]=fn()
        except Exception as e:report[k]={"error_type":type(e).__name__,"message":str(e)[:120] if isinstance(e,AssertionError) else "source or numeric check failed"}
    print("MMT07B_RESULT "+json.dumps(report,ensure_ascii=False),flush=True)
    assert report["debt"].get("component_pass") and report["debt"].get("aggregate_pass") and report["capacity"].get("FY_gap",{}).get("observations")==31 and report["macro"].get("deflator_identity_rounding_pass")
