"""Pinned official FY GDP and deflator extraction; no raw data published."""
import datetime,hashlib,io,json,math,urllib.request
import openpyxl
from fiscal_proxy_v06 import load,value,meta,Y
BASE="https://www.esri.cao.go.jp/jp/sna/data/data_list/kakuhou/files/2024/tables/"
def label(y):
    return ("平成"+str(y-1988) if y<=2018 else "令和"+("元" if y==2019 else str(y-2018)))+"年度"
def extract(ws,row,years):
    assert "国内総生産（支出側）" in str(ws.cell(row,1).value)
    a={}
    for col,y in enumerate(years,2):
        h=str(ws.cell(5,col).value)
        assert h==label(y) or (y==2019 and h=="令和1年度")
        a[y]=value(ws,row,col)
    return a
def main():
    files=[("real","2024ffm1rn_jp.xlsx","feb8277f0eb59513c8b0e6fbdd00da77401da0739c91d6c2cc729295029390f0",48),("deflator","2024ffm1dn_jp.xlsx","dc0c6009fe38413e4da47fc4d54f930035b830fd1ec307a080fdce7b44285d5c",44)]
    results={};series={}
    for k,name,h,row in files:
        url=BASE+name
        with urllib.request.urlopen(url,timeout=15) as r:
            assert r.geturl()==url
            raw=r.read(2000001)
        assert len(raw)<=2000000 and hashlib.sha256(raw).hexdigest()==h
        w=openpyxl.load_workbook(io.BytesIO(raw),data_only=True)
        level=w["実数"];rate=w["増加率"]
        assert ("2020暦年連鎖価格" if k=="real" else "2020暦年=100") in str(level["A4"].value)
        assert "対前年度増加率" in str(rate["B4"].value)
        v=extract(level,row,Y);r=extract(rate,row,range(1995,2025))
        assert all(x>0 for x in v.values())
        calc={y:100*(v[y]/v[y-1]-1) for y in r}
        error=max(abs(calc[y]-r[y]) for y in r)
        # Published index and growth rounded to one decimal: allow 0.2pp for two rounded indices plus rounded rate.
        assert error<=0.2,"published growth discrepancy exceeds rounding allowance"
        results[k]={"source":url,"source_sha256":h,"level":meta(v),"published_growth":meta(r),"computed_growth":meta(calc),"growth_crosscheck_years":30,"max_abs_pp":round(error,8),"tolerance_pp":0.2}
        series[k]=v
        w.close()
    g=load("gdp")["年度"]
    nominal={}
    for c,y in enumerate(Y,2):
        assert str(g.cell(5,c).value)==label(y) or (y==2019 and str(g.cell(5,c).value)=="令和1年度")
        nominal[y]=value(g,15,c)
    assert meta(nominal)["sha256"]=="32081f9928bad60b1226e10ca4061dc4f42b8804e39184e40a691f5b54ec5dfd"
    d={y:100*nominal[y]/series["real"][y] for y in Y}
    err=max(abs(d[y]-series["deflator"][y]) for y in Y)
    assert err<=0.11,"GDP implied deflator mismatch"
    print("MMT07B_RESULT "+json.dumps({"stage":"v07b","utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"source_sha_verified":3,"period":"FY April-March","series":results,"nominal_gdp_sha_matches_v06":True,"implied_deflator_crosscheck_years":31,"implied_deflator_max_index_point_difference":round(err,8),"raw_values_published":False,"calibrated":False,"publish":False}),flush=True)
if __name__=="__main__":main()
