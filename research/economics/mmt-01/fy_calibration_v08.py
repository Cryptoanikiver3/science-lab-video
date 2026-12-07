"""MMT-01 V08 fixed FY prediction diagnostic, aggregate scores only."""
import datetime,json,math,re,statistics,hashlib
from pathlib import Path
import numpy as np
import fiscal_proxy_v06 as f
import fiscal_alignment_v07a as a
import boj_annual_v04b as b
ROOT=Path(__file__).resolve().parent
Y=list(f.Y)
def prior(name):return json.loads((ROOT/name).read_text())["report"]
def check(v,expected,name):
    assert f.meta(v)["sha256"]==expected["sha256"],"series hash mismatch: "+name
    assert len(v)==expected["observations"],"coverage mismatch: "+name
def load():
    old=prior("source-v06-result.json")["series"];p=prior("source-v07-result.json")
    assert p["debt"]["component_pass"] and p["debt"]["aggregate_pass"] and p["macro"]["deflator_identity_rounding_pass"]
    wb=f.load("gfs");s=wb["金融資産・負債"];flow=wb["経常・資本取引"]
    sc=f.cols(s,4,5);fc=f.cols(flow,3,4)
    assert "10億円" in a.norm(s["A3"].value) and "10億円" in a.norm(flow["A2"].value)
    vectors=[]
    for row,code in [(95,6301),(96,6302),(97,6303),(98,6304),(102,6306),(104,6308)]:
        v={k:f.series(s,row-off,sc,str(code-delta)) for k,off,delta in (("stock",0,0),("transaction",75,3000),("valuation",50,2000),("other",25,1000))}
        check(v["stock"],{"sha256":p["debt"]["components"][str(code)]["stock_sha256"],"observations":31},"stock "+str(code))
        assert max(abs(v["stock"][y]-v["stock"][y-1]-v["transaction"][y]-v["valuation"][y]-v["other"][y]) for y in Y[1:])<=0.21
        vectors.append(v)
    totals={k:{y:sum(v[k][y] for v in vectors) for y in Y} for k in ("stock","transaction","valuation","other")}
    debt=totals["stock"]
    assert max(abs(debt[y]-debt[y-1]-totals["transaction"][y]-totals["valuation"][y]-totals["other"][y]) for y in Y[1:])<=1.0
    interest=f.series(flow,95,fc,"24");receipt=f.series(flow,66,fc,"1411");lending=f.series(flow,160,fc,"純貸出")
    wb.close()
    for key,v in (("gfs_debt",debt),("gross_interest",interest),("interest_receipts",receipt)):check(v,old[key],key)
    ng=f.load("gdp");g=ng["年度"]
    rw,_=a.fetch(f.BASE+"2024ffm1rn_jp.xlsx","feb8277f0eb59513c8b0e6fbdd00da77401da0739c91d6c2cc729295029390f0")
    pw,_=a.fetch(f.BASE+"2024ffm1dn_jp.xlsx","dc0c6009fe38413e4da47fc4d54f930035b830fd1ec307a080fdce7b44285d5c")
    r=rw["実数"];d=pw["実数"]
    assert "2020暦年連鎖価格" in a.norm(r["A4"].value) and "実質:連鎖方式" in a.norm(r["A1"].value) and "デフレーター:連鎖方式" in a.norm(d["A1"].value)
    assert all("国内総生産" in a.norm(w.cell(i,1).value) for w,i in [(g,15),(r,48),(d,44)])
    nominal={};real={};prices={}
    for c,y in enumerate(Y,2):
        expect=("平成"+str(y-1988) if y<=2018 else "令和"+("元" if y==2019 else str(y-2018)))+"年度"
        assert all(a.norm(w.cell(5,c).value)==expect or y==2019 and a.norm(w.cell(5,c).value)=="令和1年度" for w in (g,r,d))
        nominal[y]=f.value(g,15,c);real[y]=f.value(r,48,c);prices[y]=f.value(d,44,c)
    for w in (ng,rw,pw):w.close()
    assert all(v>0 for series in (nominal,real,prices,debt) for v in series.values())
    assert max(abs(100*nominal[y]/real[y]-prices[y]) for y in Y)<=0.11
    growth={y:100*(real[y]/real[y-1]-1) for y in Y[1:]}
    inflation={y:100*(prices[y]/prices[y-1]-1) for y in Y[1:]}
    pb={y:100*(lending[y]+interest[y]-receipt[y])/nominal[y] for y in Y}
    dr={y:100*debt[y]/nominal[y] for y in Y}
    ip={y:100*interest[y]/debt[y-1] for y in Y[1:]}
    for key,v in (("nominal_gdp",nominal),("primary_net_interest_adjusted",pb),("gfs_debt_to_gdp",dr),("gfs_debt_lagged_interest_proxy",ip)):check(v,old[key],key)
    for key,v in (("real_GDP",real),("GDP_deflator",prices),("real_growth_pct",growth),("GDP_deflator_inflation_pct",inflation)):check(v,p["macro"][key],key)
    bw,_=a.fetch(b.URL,b.EXPECTED);ws=bw["data1"];ps=bw["data2"]
    assert (ws["A3"].value,ws["B3"].value,ws["B5"].value)==("Quarterly","Output gap","%")
    assert (ps["A3"].value,ps["B3"].value,ps["B5"].value)==("FY, semi-annual","Potential growth rate","y/y % chg.")
    q={};half={}
    for t,v in ws.iter_rows(min_row=6,max_col=2,values_only=True):
        m=re.fullmatch(r"(\d{4})\.([1-4])Q",str(t))
        if m and v is not None:
            k=tuple(map(int,m.groups()));assert k not in q and isinstance(v,(int,float)) and math.isfinite(v);q[k]=float(v)
    for t,v in ps.iter_rows(min_row=6,max_col=2,values_only=True):
        m=re.fullmatch(r"(\d{4})\.([12])\s*:\s*(\d{4})\.([1-4])Q-(\d{4})\.([1-4])Q",str(t))
        if m and v is not None:
            y,k,y1,q1,y2,q2=map(int,m.groups());assert (y1,q1,y2,q2)==((y,2,y,3) if k==1 else (y,4,y+1,1))
            assert (y,k) not in half and isinstance(v,(int,float)) and math.isfinite(v);half[y,k]=float(v)
    gap={y:statistics.mean(q[k] for k in [(y,2),(y,3),(y,4),(y+1,1)]) for y in Y}
    potential={y:statistics.mean(half[y,k] for k in (1,2)) for y in Y}
    bw.close()
    check(gap,p["capacity"]["FY_gap"],"gap");check(potential,p["capacity"]["FY_potential_growth_proxy"],"potential")
    return {"real_growth":growth,"deflator_inflation":inflation,"output_gap":gap,"primary_balance":pb,"debt_ratio":dr,"interest_burden":ip}
def fit(X,y,train,lam):
    mu=X[train].mean(axis=0);sd=X[train].std(axis=0)
    assert (sd>0).all()
    z=(X-mu)/sd;ym=y[train].mean();zt=z[train]
    return ym+z@np.linalg.solve(zt.T@zt+lam*np.eye(z.shape[1]),zt.T@(y[train]-ym))
def evaluate(data):
    years=np.arange(1996,2025);train=years<=2014;val=(years>=2015)&(years<=2019);test=years>=2020
    assert tuple(int(x.sum()) for x in (train,val,test))==(19,5,5)
    names=list(data)
    X=np.array([[data[k][int(y)-1] for k in names] for y in years],float)
    assert np.isfinite(X).all()
    out={}
    for target in ("real_growth","deflator_inflation","output_gap"):
        y=np.array([data[target][int(t)] for t in years],float);assert np.isfinite(y).all()
        x=X[:,names.index(target):names.index(target)+1]
        methods={"persistence":x[:,0],"training_mean":np.full(len(y),y[train].mean()),"univariate_ridge_lambda1":fit(x,y,train,1),"multivariate_ridge_lambda1":fit(X,y,train,1),"multivariate_ridge_lambda10":fit(X,y,train,10)}
        out[target]={k:{s:{"n":int(mask.sum()),"mae":round(float(np.abs(v[mask]-y[mask]).mean()),6),"rmse":round(float(np.sqrt(np.mean((v[mask]-y[mask])**2))),6)} for s,mask in (("validation",val),("test",test))} for k,v in methods.items()}
    return out
def selftest():
    # Test predictions are invariant to modifications of non-training outcomes.
    t=np.arange(29.);X=np.column_stack([t,t*t]);train=t<19;y=2*t+1
    p=fit(X,y,train,1);y[~train]+=100000
    assert np.array_equal(p,fit(X,y,train,1))
    assert np.isfinite(p).all()
    try:fit(np.ones((29,1)),y,train,1)
    except AssertionError:pass
    else:raise AssertionError("zero variance accepted")
if __name__=="__main__":
    selftest()
    protocol=(ROOT/"fy-calibration-protocol-v07.md").read_bytes()
    assert hashlib.sha1(("blob "+str(len(protocol))+"\0").encode()+protocol).hexdigest()=="83723dbea6c42312de835fe7bcfbb249edbaf29e","protocol changed"
    data=load();scores=evaluate(data)
    report={"stage":"v08","utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"protocol_blob":"83723dbea6c42312de835fe7bcfbb249edbaf29e","source_hashes_verified":5,"prior_series_hashes_verified":19,"debt_stock_flow_checks":180,"period":"FY April-March","train":[1996,2014],"validation":[2015,2019],"retrospective_test":[2020,2024],"features":list(data),"univariate_lambda":1,"selftests":3,"scores":scores,"predictive_fit":True,"structural_calibration":False,"causal_identification":False,"publish":False,"limitations":["latest revised vintage; not prospective","five test observations per target; prior CY results known","GDP deflator not CPI","GFS interest burden proxy not contractual rate","no raw observations or fitted coefficients disclosed"]}
    print("MMT08_RESULT "+json.dumps(report),flush=True)
