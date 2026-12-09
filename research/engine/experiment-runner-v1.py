"""Bounded, offline experiment runner. Only reviewed registered handlers.
Synthetic method test, not empirical policy evidence; no network or publishing.
"""
import json, sys, hashlib
from fractions import Fraction as F

SPEC = {"id":"UBI-01-PILOT-01","mode":"synthetic","profiles":{"equal":[40]*10,"moderate":[10,15,20,25,30,40,50,60,80,100],"unequal":[0,5,10,15,20,30,50,70,100,200]},"transfers":[0,5,10,15],"poverty_threshold":20,"assumption":"equal weights; flat income tax finances universal transfer; fixed pre-tax incomes; no behavioral, price or admin effects","hypothesis":"within each profile, Gini cannot increase and fixed-threshold poverty cannot increase as transfer rises; no optimal policy claim","publish":False}
def gini(x):
    n=len(x)
    return sum(abs(a-b) for a in x for b in x)/(2*n*sum(x))
def ubi(spec):
    rows=[]
    for name, values in spec["profiles"].items():
        x=list(map(F,values)); n=len(x); base=sum(x)
        prev=None
        for b in map(F,spec["transfers"]):
            t=n*b/base
            if not 0<=t<=1: raise ValueError("infeasible tax")
            y=[(1-t)*a+b for a in x]
            assert sum(y)==base and min(y)>=0
            g=gini(y); p=F(sum(a<spec["poverty_threshold"] for a in y),n)
            assert g==(1-t)*gini(x)
            # Poverty monotonicity is a test of this frozen grid, not a universal theorem.
            if prev is not None: assert g<=prev[0] and p<=prev[1]
            prev=g,p
            rows.append({"profile":name,"transfer":int(b),"tax_rate":float(t),"gini":float(g),"poverty":float(p),"mean_net":float(sum(y)/n),"budget_residual":float(sum(y)-base)})
    return rows
HANDLERS={"UBI-01-PILOT-01":ubi}
def run(spec):
    if spec["mode"]!="synthetic" or spec["publish"] is not False: raise ValueError("unsupported scope")
    canonical=json.dumps(spec,sort_keys=True,separators=(",",":"))
    rows=HANDLERS[spec["id"]](spec)
    assert len(rows)==len(spec["profiles"])*len(spec["transfers"])
    assert HANDLERS[spec["id"]](spec)==rows
    return {"id":spec["id"],"spec_sha256":hashlib.sha256(canonical.encode()).hexdigest(),"mode":"synthetic","publish":False,"rows":rows,"checks":{"budget_conservation":True,"nonnegative":True,"gini_identity":True,"frozen_grid_monotonicity":True,"deterministic_replay":True,"row_count":True},"limitations":spec["assumption"]}
if __name__=="__main__":
    if sys.argv[1:]!=["UBI-01-PILOT-01"]: raise SystemExit("specify registered experiment ID")
    print(json.dumps(run(SPEC),indent=2))
