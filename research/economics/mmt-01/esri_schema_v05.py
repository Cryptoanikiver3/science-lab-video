"""MMT-01 v05: official ESRI workbook schema audit, no numeric data logged."""
import urllib.request,urllib.parse,hashlib,io,json,re,datetime
from html.parser import HTMLParser
from pathlib import Path
import openpyxl
URL="https://www.esri.cao.go.jp/jp/sna/data/data_list/kakuhou/files/2024/2024_kaku_top.html"
HOST="www.esri.cao.go.jp"
class Links(HTMLParser):
    def __init__(self):super().__init__();self.current=None;self.links=[]
    def handle_starttag(self,t,attrs):
        if t=="a":self.current=[dict(attrs).get("href",""),""]
    def handle_data(self,s):
        if self.current is not None:self.current[1]+=s
    def handle_endtag(self,t):
        if t=="a" and self.current is not None:self.links.append(self.current);self.current=None
def get(u):
    assert urllib.parse.urlsplit(u).hostname==HOST and u.startswith("https://")
    with urllib.request.urlopen(u,timeout=15) as r:
        assert urllib.parse.urlsplit(r.geturl()).hostname==HOST
        b=r.read(4000001);assert len(b)<=4000000
    return b
def main():
    raw=get(URL);p=Links();p.feed(raw.decode("utf-8"))
    files={}
    for h,t in p.links:
        if not h.lower().endswith(".xlsx"):continue
        t=" ".join(t.split())
        if "一般政府の部門別勘定" in t: key="gfs" if "GFS" in t else "sna_flow"
        elif "一般政府の部門別資産・負債残高" in t:key="stock"
        elif "国内総生産勘定" in t:key="gdp"
        else:continue
        assert key not in files;files[key]=urllib.parse.urljoin(URL,h)
    assert set(files)=={"gfs","sna_flow","stock","gdp"}
    report={"stage":"v05","utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"index_sha256":hashlib.sha256(raw).hexdigest(),"files":{},"publish":False,"calibrated":False}
    for key,u in files.items():
        raw=get(u);wb=openpyxl.load_workbook(io.BytesIO(raw),read_only=True,data_only=True)
        sheets=[]
        for ws in wb.worksheets:
            labels=[];headers=[]
            for idx,row in enumerate(ws.iter_rows(max_col=min(12,ws.max_column),values_only=True),1):
                # Text labels only; no source observations are written to log.
                if idx<=12:headers.append({"row":idx,"strings":[[i+1,v[:150]] for i,v in enumerate(row) if isinstance(v,str) and not re.fullmatch(r"[-+0-9,. ]+",v.strip())]})
                matched=[[i+1,v[:150]] for i,v in enumerate(row) if isinstance(v,str) and re.search(r"利子|基礎的|純貸出|純借入|負債|債務|国内総生産|Interest|Primary|Net lending|Net borrowing|Liabilit|Debt|Gross domestic product",v,re.I)]
                if matched:labels.append({"row":idx,"labels":matched})
            sheets.append({"name":ws.title,"rows":ws.max_row,"columns":ws.max_column,"headers":headers,"matched":labels[:50]})
        report["files"][key]={"url":u,"sha256":hashlib.sha256(raw).hexdigest(),"sheets":sheets}
        wb.close()
    Path("mmt-v05-schema.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print("MMT05_SCHEMA "+json.dumps(report,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
