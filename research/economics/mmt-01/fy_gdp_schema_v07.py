"""Audit official FY real GDP and deflator workbook structure without logging numeric data."""
import urllib.request,io,hashlib,json,datetime
import openpyxl
BASE="https://www.esri.cao.go.jp/jp/sna/data/data_list/kakuhou/files/2024/tables/"
def main():
    report={"stage":"v07_schema","utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"files":{},"publish":False}
    for k,f in [("real","2024ffm1rn_jp.xlsx"),("deflator","2024ffm1dn_jp.xlsx")]:
        url=BASE+f
        with urllib.request.urlopen(url,timeout=15) as r:
            assert r.geturl()==url
            raw=r.read(2_000_001)
        assert len(raw)<=2_000_000
        wb=openpyxl.load_workbook(io.BytesIO(raw),read_only=True,data_only=True)
        sheets=[]
        for ws in wb.worksheets:
            heads=[];matches=[]
            for i,row in enumerate(ws.iter_rows(values_only=True),1):
                labels=[[j+1,x[:150]] for j,x in enumerate(row) if isinstance(x,str)]
                if i<=10:heads.append({"row":i,"labels":labels[:12]})
                if any("国内総生産" in x[1] for x in labels):matches.append({"row":i,"labels":labels[:5]})
            sheets.append({"name":ws.title,"rows":ws.max_row,"cols":ws.max_column,"headers":heads,"gdp_rows":matches})
        report["files"][k]={"url":url,"sha256":hashlib.sha256(raw).hexdigest(),"sheets":sheets}
        wb.close()
    print("MMT07_SCHEMA "+json.dumps(report,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
