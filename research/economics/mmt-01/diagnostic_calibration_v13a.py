"""V13a finite research diagnostic. No raw observations, residual rows or media are published."""
import hashlib,json,math,subprocess,datetime
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parent
PINS={
"fy_calibration_v08.py":"63e1133712ee7eac27e7f52bcb5da1a5f4a969b7",
"fiscal_proxy_v06.py":"7aed87a34ea79166777e21af33eda5397170d471",
"fiscal_alignment_v07a.py":"396e463eb519eb45a620060f43031db8b70e4cad",
"boj_annual_v04b.py":"8477e1fff86c5ec99e3e6ccf89a00f331025ef70",
"source-v06-result.json":"9a43d1c2752fdd98b2d6b5e22c3d4abb5ede9dc6",
"source-v07-result.json":"d65c56e3a118f0807c36d4814503f9ee64a623d9",
"fy-calibration-v08-result.json":"d08744b54d6c0e272f7dd9d2409c8fe12f36b687",
"structural-empirical-protocol-v13.md":"0f4fb554dc5243720eec8c590b1b6fac7430d50c",
"diagnostic-calibration-kernel-v13.mjs":"6e6b376399b6065c247d36cde934b02069d0944c",
"diagnostic-calibration-kernel-v13a.mjs":"598622b65cb0cee33c848155eb1098695739f59d"}
for name,h in PINS.items():
    b=(ROOT/name).read_bytes()
    assert hashlib.sha1(("blob "+str(len(b))+"\0").encode()+b).hexdigest()==h,"pinned file changed: "+name
import fy_calibration_v08 as v8
JS=r'''
import {calibrate as old} from './diagnostic-calibration-kernel-v13.mjs';
import {calibrate} from './diagnostic-calibration-kernel-v13a.mjs';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const r=Array.from({length:31},(_,i)=>({year:1994+i,gap:Math.sin(i)+i*.1,deflator:Math.cos(i)+i*.2,primary:i*i*.02+Math.sin(i),debt:50+i*.5}));
const a=structuredClone(r),b=structuredClone(r);a[0].deflator=null;b[0].deflator=98765;
assert.deepEqual(calibrate(a),old(r));assert.deepEqual(old(r),old(b));
assert.throws(()=>old(a));assert.throws(()=>calibrate(r));
const bad=structuredClone(a);bad[1].deflator=null;assert.throws(()=>calibrate(bad));
const bad2=structuredClone(a);bad2[1].year=1994;assert.throws(()=>calibrate(bad2));
const input=JSON.parse(fs.readFileSync(0,'utf8'));
const result=calibrate(input);
let checks=0;
for(let year=2006;year<=2024;year++){
 const modified=input.map(x=>x.year<year?{...x}:{...x,gap:x.gap+10,deflator:x.deflator+10,primary:x.primary+10,debt:x.debt+10});
 const alt=calibrate(modified);
 for(let t=0;t<3;t++)for(let m=0;m<5;m++){
   const key=result[t].target;
   const e=result[t].models[m].expanding_origin.find(x=>x.year===year).error;
   const f=alt[t].models[m].expanding_origin.find(x=>x.year===year).error;
   assert.ok(Math.abs((input[year-1994][key]-e)-(modified[year-1994][key]-f))<1e-8);
   checks++;
 }
}
console.log(JSON.stringify({result,guard_checks:6,future_checks:checks}));
'''
def independent(rows,actual):
    count=0;maxdiff=0.
    def eq(a,b):
        nonlocal count,maxdiff
        if a is None or b is None:
            assert a is None and b is None;return
        d=abs(float(a)-float(b));assert math.isfinite(d) and d<=1e-8,"independent comparison mismatch"
        count+=1;maxdiff=max(maxdiff,d)
    specs=[("gap",["gap"]),("deflator",["deflator","gap"]),("primary",["gap","debt"])]
    years=np.arange(1996,2025)
    train=np.arange(19);val=np.arange(19,24);test=np.arange(24,29)
    summary=[]
    for item,(target,features) in zip(actual,specs):
        assert item["target"]==target and item["lagged_regressors"]==features
        y=np.array([r[target] for r in rows[2:]],float)
        prev=np.array([r[target] for r in rows[1:-1]],float)
        X=np.array([[r[k] for k in features] for r in rows[1:-1]],float)
        def fit(name,idx):
            if name=="persistence":return prev.copy(),None,None
            if name=="mean":return np.full(29,y[idx].mean()),None,None
            lam={"OLS":0,"ridge_1":1,"ridge_10":10}[name]
            mu=X[idx].mean(0);sd=X[idx].std(0);assert np.all(sd>0)
            Z=(X-mu)/sd;ym=y[idx].mean()
            A=Z[idx];B=y[idx]-ym
            if lam:A=np.vstack([A,np.sqrt(lam)*np.eye(len(features))]);B=np.r_[B,np.zeros(len(features))]
            beta=np.linalg.lstsq(A,B,rcond=None)[0]/sd
            intercept=ym-mu@beta
            return intercept+X@beta,float(intercept),beta
        reports=[];best=None
        for model in item["models"]:
            name=model["name"];pred,intercept,beta=fit(name,train)
            eq(intercept,model["intercept"])
            if beta is None:assert model["beta"] is None
            else:
                for a,b in zip(beta,model["beta"]):eq(a,b)
            scores={}
            for label,idx in (("train",train),("validation",val),("test",test)):
                e=y[idx]-pred[idx];z=e-e.mean();den=z@z
                score={"n":len(idx),"mae":float(np.abs(e).mean()),"rmse":float(np.sqrt(np.mean(e*e))),"residual_lag1":float(z[1:]@z[:-1]/den) if den else None}
                for k in score:eq(score[k],model[label][k])
                scores[label]=score
            if best is None or scores["validation"]["rmse"]<best[1]-1e-12:best=(name,scores["validation"]["rmse"])
            errors=[];betas=[]
            for i,record in enumerate(model["leave_one_out"]):
                p,_,bb=fit(name,np.delete(train,i));assert record["year"]==years[i]
                e=y[i]-p[i];eq(e,record["error"]);errors.append(float(e))
                if bb is None:assert record["beta"] is None
                else:
                    for a,b in zip(bb,record["beta"]):eq(a,b)
                    betas.append(bb)
            rolling=[]
            for i,record in enumerate(model["expanding_origin"],10):
                p,_,_=fit(name,np.arange(i));assert record["year"]==years[i]
                e=y[i]-p[i];eq(e,record["error"]);rolling.append(float(e))
            reports.append({"name":name,"intercept":intercept,"beta":None if beta is None else beta.tolist(),"scores":scores,"loo_rmse":float(np.sqrt(np.mean(np.square(errors)))),"loo_beta_min":np.min(betas,axis=0).tolist() if betas else None,"loo_beta_max":np.max(betas,axis=0).tolist() if betas else None,"expanding_rmse":float(np.sqrt(np.mean(np.square(rolling))))})
        assert best[0]==item["selected_by_validation"]
        selected=next(x for x in reports if x["name"]==best[0]);improvement=reports[0]["scores"]["test"]["rmse"]-selected["scores"]["test"]["rmse"]
        eq(improvement,item["test_improvement_vs_persistence"])
        summary.append({"target":target,"lagged_regressors":features,"selected_by_validation":best[0],"test_improvement_vs_persistence":improvement,"models":reports})
    return summary,count,maxdiff
def main():
    v8.selftest()
    # load() verifies five source file hashes, nineteen pinned series/component hashes, units and stock-flow checks.
    data=v8.load()
    expected=json.loads((ROOT/"fy-calibration-v08-result.json").read_text())["report"]["scores"]
    assert v8.evaluate(data)==expected,"V08 replay differs; stop before V13a"
    rows=[dict(year=y,gap=data["output_gap"][y],deflator=data["deflator_inflation"].get(y),primary=data["primary_balance"][y],debt=data["debt_ratio"][y]) for y in range(1994,2025)]
    assert rows[0]["deflator"] is None and all(r["deflator"] is not None for r in rows[1:])
    proc=subprocess.run(["node","--input-type=module","-e",JS],cwd=ROOT,input=json.dumps(rows),text=True,capture_output=True,check=True)
    result=json.loads(proc.stdout)
    summary,n,d=independent(rows,result["result"])
    assert result["future_checks"]==285
    out={"stage":"v13a","utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"source_hashes_verified":5,"prior_series_hashes_verified":19,"pinned_blobs_verified":len(PINS),"v08_reproduced":True,"fy1994_deflator_growth":None,"imputed":False,"train_years":[1996,2014],"validation_years":[2015,2019],"retrospective_test_years":[2020,2024],"synthetic_guard_checks":result["guard_checks"],"future_prediction_invariance_checks":result["future_checks"],"independent_numeric_comparisons":n,"max_abs_diff":d,"results":summary,"descriptive_diagnostic_calibration":True,"structural_calibration":False,"causal_identification":False,"raw_observations_disclosed":False,"publish":False}
    print("MMT13A_RESULT "+json.dumps(out,allow_nan=False,separators=(",",":")),flush=True)
if __name__=="__main__":main()
