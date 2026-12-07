"""Fixed rolling-origin robustness diagnostic; aggregate results only."""
import datetime,hashlib,json
from pathlib import Path
import numpy as np
import fy_calibration_v08 as v
ROOT=Path(__file__).resolve().parent
METHODS=("persistence","training_mean","univariate_ridge_lambda1","multivariate_ridge_lambda1","multivariate_ridge_lambda10")
TARGETS=("real_growth","deflator_inflation","output_gap")
def predict(X,y,i,window,target_col):
    start=0 if window=="expanding" else i-10
    assert i>=10 and start>=0
    train=np.arange(start,i)
    assert len(train)>=10 and train.max()<i and (window!="rolling10" or len(train)==10)
    # Slice at origin: later features and all current/future outcomes excluded from fitting.
    xx=X[start:i+1];yy=np.r_[y[start:i],0.];mask=np.arange(len(yy))<len(yy)-1
    x=xx[:,target_col:target_col+1]
    return np.array([x[-1,0],yy[mask].mean(),v.fit(x,yy,mask,1)[-1],v.fit(xx,yy,mask,1)[-1],v.fit(xx,yy,mask,10)[-1]])
def score(p,y,mask):
    err=p[mask]-y[mask,None];ae=np.abs(err);result={}
    for j,name in enumerate(METHODS):
        a=ae[:,j];r={"n":len(a),"mae":round(float(a.mean()),6),"rmse":round(float(np.sqrt(np.mean(err[:,j]**2))),6)}
        for k,base in ((0,"persistence"),(1,"training_mean")):
            d=a-ae[:,k];r["vs_"+base]={"wins":int(np.sum(d< -1e-10)),"ties":int(np.sum(np.abs(d)<=1e-10)),"losses":int(np.sum(d>1e-10))}
        r["mae_improvement_vs_persistence_pct"]=round(float(100*(1-a.mean()/ae[:,0].mean())),6) if ae[:,0].mean()>0 else None
        result[name]=r
    return result
def run(data):
    years=np.arange(1996,2025);names=list(data)
    X=np.array([[data[k][int(y)-1] for k in names] for y in years],float)
    assert np.isfinite(X).all()
    origins=years[10:];assert list(origins)==list(range(2006,2025))
    masks={"all":np.ones(len(origins),bool),"2006_2014":origins<=2014,"2015_2019":(origins>=2015)&(origins<=2019),"2020_2024":origins>=2020,"omit_2020":origins!=2020}
    assert [int(m.sum()) for m in masks.values()]==[19,9,5,5,18]
    out={};invariance=0;coincidence=0
    for target in TARGETS:
        y=np.array([data[target][int(t)] for t in years],float);assert np.isfinite(y).all()
        j=names.index(target);pred={}
        for w in ("expanding","rolling10"):
            rows=[]
            for i in range(10,len(years)):
                p=predict(X,y,i,w,j)
                yy=y.copy();yy[i:]+=1e6;xx=X.copy();xx[i+1:]+=1e6
                assert np.array_equal(p,predict(xx,yy,i,w,j)),"future leakage"
                invariance+=1;rows.append(p)
            pred[w]=np.array(rows);assert pred[w].shape==(19,5) and np.isfinite(pred[w]).all()
        assert np.array_equal(pred["expanding"][0],pred["rolling10"][0]);coincidence+=1
        out[target]={w:{k:score(p,y[10:],m) for k,m in masks.items()} for w,p in pred.items()}
    return out,invariance,coincidence
if __name__=="__main__":
    protocol=(ROOT/"rolling-protocol-v09.md").read_bytes()
    assert hashlib.sha1(("blob "+str(len(protocol))+"\0").encode()+protocol).hexdigest()=="42258f39275858d7d5214d8cfc18c631382fa59b"
    v.selftest();data=v.load()
    prior=json.loads((ROOT/"fy-calibration-v08-result.json").read_text())["report"]["scores"]
    assert v.evaluate(data)==prior,"v08 reproduction mismatch"
    scores,n,c=run(data)
    assert n==114 and c==3
    report={"stage":"v09","utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"protocol_blob":"42258f39275858d7d5214d8cfc18c631382fa59b","v08_scores_reproduced":True,"source_hashes_verified":5,"series_hashes_verified":19,"origins":[2006,2024],"origins_per_window":19,"predictions":570,"future_invariance_checks":n,"first_origin_equal_checks":c,"scores":scores,"structural_calibration":False,"causal_identification":False,"publish":False}
    print("MMT09_RESULT "+json.dumps(report,separators=(",",":")),flush=True)
