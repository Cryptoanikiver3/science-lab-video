"""MMT-01 v10 structural sensitivity: deliberately illustrative, not calibrated."""
import datetime,hashlib,itertools,json,math
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def case(x,g,m,h,k,t):
    L=max(-x,0);d=m*g;e=max(d-L,0);r=min(d,L)+h*e;p=.1*r+k*e;f=g-t*r
    assert min(e,r,p)>=0 and r<=d+1e-12
    assert math.isclose(f+t*r,g,abs_tol=1e-12)
    return dict(gap=x,shock=g,m=m,h=h,k=k,t=t,output=r,inflation_pp=p,financing_proxy=f,realized_multiplier=r/g if g else 0)
def grid():
    return [case(*v) for v in itertools.product((-3,-1,0,1),(.5,1,2),(.3,.6,1,1.5,2),(.1,.5,1),(.25,.5,1),(0,.2,.4))]
def test():
    n=0
    for x,m,h,k,t in itertools.product((-3,-1,0,1),(.3,.6,1,1.5,2),(.1,.5,1),(.25,.5,1),(0,.2,.4)):
        z=case(x,0,m,h,k,t);assert z["output"]==z["inflation_pp"]==z["financing_proxy"]==0;n+=1
    for g,m,h,k,t in itertools.product((.5,1,2),(.3,.6,1,1.5,2),(.1,.5,1),(.25,.5,1),(0,.2,.4)):
        a=[case(x,g,m,h,k,t) for x in (-3,-1,0,1)]
        for i in range(3):
            assert a[i]["output"]>=a[i+1]["output"]-1e-12
            assert a[i]["inflation_pp"]<=a[i+1]["inflation_pp"]+1e-12
        assert math.isclose(case(0,g,m,1,k,t)["output"],g*m)
        n+=1
    assert grid()==grid()
    return n+1
def summary(rows):
    qualified=sum(r["realized_multiplier"]>=1-1e-12 and r["inflation_pp"]<=.5+1e-12 for r in rows)
    return {"cases":len(rows),"joint_threshold_cases":qualified,"grid_fraction_pct":round(100*qualified/len(rows),6),"ranges":{k:[round(min(r[k] for r in rows),6),round(max(r[k] for r in rows),6)] for k in ("realized_multiplier","inflation_pp","financing_proxy")}}
if __name__=="__main__":
    protocol=(ROOT/"structural-protocol-v10.md").read_bytes()
    assert hashlib.sha1(("blob "+str(len(protocol))+"\0").encode()+protocol).hexdigest()=="776149e456c94bd624f2beacd1058ccfcf20e0ff"
    previous=json.loads((ROOT/"rolling-v09-result.json").read_text())["report"]
    assert previous["predictions"]==570 and previous["causal_identification"] is False
    tests=test();rows=grid();assert len(rows)==1620
    report={"stage":"v10","utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"protocol_blob":"776149e456c94bd624f2beacd1058ccfcf20e0ff","synthetic":True,"empirical_calibration":False,"causal_identification":False,"publish":False,"test_groups_passed":tests,"grid_sha256":hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest(),"all":summary(rows),"by_gap":{str(x):summary([r for r in rows if r["gap"]==x]) for x in (-3,-1,0,1)},"by_m":{str(m):summary([r for r in rows if r["m"]==m]) for m in (.3,.6,1,1.5,2)},"examples":[case(x,1,1.5,.5,.5,.2) for x in (-3,-1,0,1)],"limitations":["not an estimated fiscal multiplier; synthetic pressure function","positive gap and zero gap treated identically for incremental shock","no explicit exchange rate, monetary reaction or dynamic debt","grid fraction is not probability"]}
    print("MMT10_RESULT "+json.dumps(report,separators=(",",":")),flush=True)
