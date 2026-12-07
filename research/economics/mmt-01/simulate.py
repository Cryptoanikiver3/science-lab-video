"""MMT-01 toy model. Synthetic, exploratory, not Japan calibration or causal evidence."""
import itertools,json,math,random,statistics
from pathlib import Path
REGIMES=("demand","supply_import","combined")
TRAIN=range(100,120)
TEST=range(1000,1060)
YEARS=20
# Units: pp unless debt is % GDP, FX log change proxy. All constants illustrative.
def clamp(v,a,b):return min(b,max(a,v))
def simulate(coeff,regime,seed):
    rng=random.Random(seed);x=-2.;pi=1.;b=220.;fx=0.;rows=[]
    a,g,d=coeff
    for t in range(YEARS):
        demand=rng.gauss(0,.8);supply=rng.gauss(0,.45);imports=rng.gauss(0,.7)
        if t in (2,3,4):
            if regime in ("demand","combined"):demand-=2.
            if regime in ("supply_import","combined"):supply+=1.5;imports+=3.
        # net primary deficit (% previous nominal GDP), positive = fiscal expansion.
        f=clamp(1.5-a*x-g*(pi-2)-d*(b-220),-3.,5.)
        rate=clamp(1.+.65*(pi-2)+.25*x,0.,7.)
        depreciation=.35*imports+.15*f-.30*(rate-1.)
        next_x=.60*x+.55*(f-1.5)-.35*(rate-1.)+demand-.30*supply
        next_pi=.55*pi+.45*2.+.25*next_x+.20*depreciation+supply
        real_growth=1.+next_x-x
        nominal_factor=(1+real_growth/100)*(1+next_pi/100)
        assert nominal_factor>0
        next_b=(b*(1+rate/100)+f)/nominal_factor
        assert abs(next_b*nominal_factor-b*(1+rate/100)-f)<1e-9
        x,pi,b=next_x,next_pi,next_b;fx+=depreciation
        rows.append((x,pi,b,fx))
    loss=statistics.mean(((r[0]/2)**2+((r[1]-2)/2)**2)/2 for r in rows)
    return {"loss":loss,"gap_abs":statistics.mean(abs(r[0]) for r in rows),"inflation_abs_deviation":statistics.mean(abs(r[1]-2) for r in rows),"peak_inflation":max(r[1] for r in rows),"final_debt":b,"cumulative_fx_proxy":fx}
def evaluate(coeff,seeds):
    return {reg:[simulate(coeff,reg,s) for s in seeds] for reg in REGIMES}
def loss(results):return statistics.mean(r["loss"] for rows in results.values() for r in rows)
def main():
    assert not set(TRAIN)&set(TEST)
    assert simulate((.5,.5,0),"combined",100)==simulate((.5,.5,0),"combined",100)
    candidates=list(itertools.product((0.,.5,1.,1.5),(0.,.5,1.,1.5),(0.,.01,.03)))
    best=min(candidates,key=lambda c: (loss(evaluate(c,TRAIN)),c))
    rules={"A_debt_feedback":(.2,.2,.03),"B_capacity_inflation_feedback":(1.,1.,0.),"C_countercyclical":(1.,.2,0.),"D_grid_search":best}
    out={"study":"MMT-01","synthetic":True,"calibrated_to_japan":False,"causal_identification":False,"publish":False,"years":YEARS,"train_seeds":[min(TRAIN),max(TRAIN)],"test_seeds":[min(TEST),max(TEST)],"candidate_count":len(candidates),"test_paths_per_rule":len(TEST)*len(REGIMES),"objective":"mean squared output gap and inflation gap, equal weights, scaled by 2 pp","rules":{}}
    for label,c in rules.items():
        test=evaluate(c,TEST)
        out["rules"][label]={"coefficients":c,"training_loss":round(loss(evaluate(c,TRAIN)),6),"test_loss":round(loss(test),6),"regimes":{reg:{k:round(statistics.mean(r[k] for r in rows),6) for k in rows[0]} for reg,rows in test.items()}}
    # Accounting checks are executed at every step; no publication approval.
    out["checks"]={"disjoint_seeds":True,"reproducibility":True,"debt_identity":True,"all_regimes_reported":True}
    Path("mmt-01-results.json").write_text(json.dumps(out,indent=2))
    print("MMT01_SYNTHETIC_RESULT "+json.dumps(out),flush=True)
if __name__=="__main__":main()
