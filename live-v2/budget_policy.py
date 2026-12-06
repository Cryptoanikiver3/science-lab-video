"""Offline budget-policy module. Does not query billing, deploy, or authorize publishing.
All monetary values are USD. Snapshot is operator-attested, not an API measurement.
"""
from dataclasses import dataclass
from decimal import Decimal as D, ROUND_CEILING
import json, time

# Railway official resource rates reviewed 2026-12-07 JST.
# https://docs.railway.com/pricing/plans
CPU_PER_MIN=D("0.000463")
RAM_GB_PER_MIN=D("0.000231")
EGRESS_PER_GB=D("0.05")
CPU_LIMIT=D("1")
MEMORY_GB=D("0.5")
MAX_SESSION_SECONDS=2820 # 45 min media plus 120s startup/cleanup allowance
PLANNED_NETWORK_BPS=3000000 # 3 Mbps planning allowance; not an enforced network limit
RESERVE=D("0.25")
MAX_SNAPSHOT_AGE_SECONDS=900
SAFETY_FACTOR=D("2")
@dataclass(frozen=True)
class Snapshot:
    plan: str
    remaining_credit_usd: D
    observed_epoch: int
    paid_subscription: bool
    source: str

def estimate(media_seconds):
    if type(media_seconds) is not int or media_seconds not in (60,2700):
        raise ValueError("Unsupported duration")
    seconds=media_seconds+120
    assert seconds<=MAX_SESSION_SECONDS
    minutes=D(seconds)/60
    cpu=minutes*CPU_LIMIT*CPU_PER_MIN
    ram=minutes*MEMORY_GB*RAM_GB_PER_MIN
    egress=D(seconds)*PLANNED_NETWORK_BPS/8/D(1000000000)*EGRESS_PER_GB
    base=cpu+ram+egress
    guard=(base*SAFETY_FACTOR).quantize(D(".01"),rounding=ROUND_CEILING)
    return {"media_seconds":media_seconds,"session_seconds":seconds,"cpu_usd":str(cpu),"ram_usd":str(ram),"egress_usd":str(egress),"estimate_usd":str(base),"guard_budget_usd":str(guard),"required_credit_usd":str(guard+RESERVE),"network_allowance_bps":PLANNED_NETWORK_BPS,"estimate_only":True}

def check_snapshot(snapshot,media_seconds,now=None):
    plan=estimate(media_seconds)
    now=int(time.time()) if now is None else now
    if snapshot.plan not in ("trial","free") or snapshot.paid_subscription is not False:
        raise ValueError("Free or trial only")
    if snapshot.source not in ("owner_dashboard","verified_billing_api"):
        raise ValueError("No recognized balance evidence")
    if type(snapshot.observed_epoch) is not int or not 0<=now-snapshot.observed_epoch<=MAX_SNAPSHOT_AGE_SECONDS:
        raise ValueError("Stale or future evidence")
    credit=snapshot.remaining_credit_usd
    if not isinstance(credit,D) or not credit.is_finite() or credit<D(plan["required_credit_usd"]):
        raise ValueError("Insufficient or invalid credit")
    return {**plan,"credit_check_pass":True,"source":snapshot.source,"billing_api_verified":snapshot.source=="verified_billing_api","public_approval":False,"hard_billing_limit_verified":False}

def self_test():
    now=100000
    def snap(**kw):
        fields=dict(plan="trial",remaining_credit_usd=D("4.07"),observed_epoch=now,paid_subscription=False,source="owner_dashboard")
        fields.update(kw);return Snapshot(**fields)
    assert estimate(2700)["guard_budget_usd"]=="0.17"
    assert estimate(2700)["required_credit_usd"]=="0.42"
    assert check_snapshot(snap(),2700,now)["credit_check_pass"]
    assert check_snapshot(snap(remaining_credit_usd=D(".42")),2700,now)["credit_check_pass"]
    assert check_snapshot(snap(plan="free",observed_epoch=now-900),60,now)["credit_check_pass"]
    bad=[snap(remaining_credit_usd=D(".419")),snap(remaining_credit_usd=D("NaN")),snap(remaining_credit_usd=D("Infinity")),snap(plan="hobby"),snap(paid_subscription=True),snap(observed_epoch=now-901),snap(observed_epoch=now+1),snap(source="guess")]
    for s in bad:
        try:check_snapshot(s,2700,now)
        except ValueError:continue
        raise AssertionError("Unsafe snapshot accepted")
    for duration in (0,2701,True,45):
        try:estimate(duration)
        except ValueError:continue
        raise AssertionError("Invalid duration accepted")
    print(json.dumps({"event":"BUDGET_POLICY_PASS","cases":17,"plans":[estimate(60),estimate(2700)],"real_account_balance_verified":False,"public_stream":False}),flush=True)
if __name__=="__main__":self_test()
