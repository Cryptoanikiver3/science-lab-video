"""MMT-01 v05b: pinned fiscal-year SNA primary balance and GFS candidate audit."""
import re,json,math,hashlib,io,urllib.request,unicodedata,datetime
import openpyxl
BASE="https://www.esri.cao.go.jp/jp/sna/data/data_list/kakuhou/files/2024/tables/"
FILES={"gdp":("2024a1_jp.xlsx","08580f5fbe1b2472c759d0979fbb4c1e1ae6652cb3d6413087096707a412fac1"),"flow":("2024s6_jp.xlsx","124032a480312e5645c355e4534898a4a316f5c8257c426443fddd69501b1871"),"gfs":("2024s6_2_jp.xlsx","362f28742ebef20bb4e97036bb080f246e69c42d7856012b1a2d84356bcb6aad")}
def sha(b):return hashlib.sha256(b).hexdigest()
def norm(s):return re.sub(r"\s+","",unicodedata.normalize("NFKC",str(s)))
def load(k):
    f,h=FILES[k];u=BASE+f
    with urllib.request.urlopen(u,timeout=15) as r:
        assert r.geturl()==u
        raw=r.read(1000001)
    assert len(raw)<=1000000 and sha(raw)==h
    return openpyxl.load_workbook(io.BytesIO(raw),read_only=False,data_only=True)
def val(w,r,c):
    v=w.cell(r,c).value
    assert isinstance(v,(int,float)) and math.isfinite(v)
    return float(v)
def year(s):
    n=norm(s)
    m=re.search(r"\((19\d\d|20\d\d)\)",n)
    if m:return int(m[1])
    m=re.fullmatch(r"(平成|令和)(元|\d+)年度",n)
    if m:return (1988 if m[1]=="平成" else 2018)+(1 if m[2]=="元" else int(m[2]))
def extractcols(w,yr,section,label,width):
    cols={}
    for c in range(2,w.max_column+1):
        if norm(w.cell(section,c).value)!=label:continue
        ys={year(w.cell(yr,j).value) for j in range(max(1,c-width+1),c+1)}-{None}
        assert len(ys)==1,(w.title,c,ys)
        y=ys.pop();assert y not in cols;cols[y]=c
    assert set(cols)==set(range(1994,2025)),(w.title,sorted(cols))
    return cols
def info(d):return {"observations":len(d),"first":min(d),"last":max(d),"series_sha256":sha(json.dumps(d,sort_keys=True).encode())}
def main():
    g=load("gdp")["年度"];w=load("flow")["経常・資本取引"];f=load("gfs")
    assert "10億円" in norm(g["A4"].value) and "10億円" in norm(w["A4"].value)
    assert norm(g["A15"].value)=="国内総生産" and norm(g["A27"].value)=="国内総生産"
    gc={year(g.cell(5,c).value):c for c in range(2,g.max_column+1) if year(g.cell(5,c).value)}
    assert set(gc)==set(range(1994,2025))
    cols=extractcols(w,5,6,"合計",4)
    assert "純貸出" in norm(w["A82"].value) and "受取利子(FISIM調整前)" in norm(w["A85"].value) and "支払利子(FISIM調整前)" in norm(w["A86"].value)
    pr=[r for r in range(83,90) if "プライマリーバランス" in norm(w.cell(r,1).value)]
    assert len(pr)==1,pr
    pb={};pay={};rec={};gdp={};net={}
    for y,c in cols.items():
        z=val(g,15,gc[y]);assert abs(z-val(g,27,gc[y]))<=.2 and z>0
        n,i,j=(val(w,r,c) for r in (82,86,85))
        p=n+i-j
        assert abs(p-val(w,pr[0],c))<=.21,(y,"primary identity rounding")
        pb[y]=100*p/z;pay[y]=i;rec[y]=j;gdp[y]=z;net[y]=100*n/z
    # Official FY2024 release independently reports -1.3% rounded.
    assert round(pb[2024],1)==-1.3
    # GFS financial account rows: labels only to identify the debt stock and period.
    schema={}
    for s in f.worksheets:
        schema[s.title]=[{"row":r,"label":str(s.cell(r,1).value)} for r in range(1,s.max_row+1) if isinstance(s.cell(r,1).value,str) and r<123]
    report={"stage":"v05b","utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"raw_sha_verified":3,"period":"fiscal year April-March, NOT calendar year","primary_balance_pct_GDP":info(pb),"gross_interest_payable_unadjusted_billion_JPY":info(pay),"interest_receivable_billion_JPY":info(rec),"nominal_GDP_billion_JPY":info(gdp),"net_lending_pct_GDP":info(net),"primary_identity_all_years":True,"fy2024_official_rounded_crosscheck":True,"gfs_label_inventory":schema,"effective_rate_status":"pending aligned consolidated debt stock definition","publish":False,"calibrated":False}
    print("MMT05B_RESULT "+json.dumps(report,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
