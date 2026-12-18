"""Paired trials. Each case declares expected reply fragments and policy use per turn."""
import argparse
import csv
import json
import tempfile
import time
from pathlib import Path
from planner import run, choose
from verified import verified
from agent import ROOT

T = "ticket #"
N = "What is your four-digit order number?"
Q = "Have you opened"
M = "Please specify one"
CASES = []


def add(group, *turns):
    CASES.append((group, turns))


for num, item, status in [(1001,"Studio headphones","Delivered"),(1002,"Travel keyboard","In transit"),
                          (1003,"Desk lamp","Delivered"),(1004,"USB microphone","Delivered")]:
    for phrase in ["Track order ", "Where is #"]:
        add("Tracking", (phrase+str(num), f"Order {num} ({item}): {status}.", False))
add("Tracking", ("Track my order",N,False), ("1002","Order 1002 (Travel keyboard): In transit.",False))
add("Tracking", ("Order status",N,False))
for num in [9999, 8888, 1234, 5678, 0000]:
    for verb in ["Track", "Return"]:
        add("Unknown IDs", (f"{verb} order {num:04d}", T, False))
for num in [1001,1004]:
    for condition in ["unopened","sealed","never opened"]:
        add("Eligible", (f"Return {num} {condition}", "Eligible.", True))
    for answer in ["no","unopened"]:
        add("Eligible", (f"Can I return {num}?",Q,True),(answer,"Eligible.",True))
    for condition in ["opened","unsealed"]:
        add("Restrictions", (f"Refund {num} {condition}", "Ineligible.", True))
    add("Restrictions",(f"Return {num}",Q,True),("yes","Ineligible.",True))
for suffix in ["", " unopened"]:
    add("Restrictions", ("Return 1003"+suffix,"Outside the return window",True))
    add("Restrictions", ("Return 1002"+suffix,"Check eligibility after delivery",True))
for num in [9999,1002,1003]:
    add("Context", ("Return 1001",Q,True),(f"Track order {num}",T if num==9999 else f"Order {num} (",False))
for verb in ["Track","Return"]:
    add("Context",(verb+" 1001 and 1002",M,False))
add("Context",("I need a human",T,False))
add("Context",("Return my order",N,False),("1004 unopened","Eligible.",True))
add("Context",("Track 1002","Order 1002 (",False),("Return 1001 sealed","Eligible.",True))
add("Context",("Return 1001 opened","Ineligible.",True),("Return 1004",Q,True))
add("Context",("Track 1001","Order 1001 (",False),("Track 1004","Order 1004 (",False))
assert len(CASES) == 50


def demo(model, c):
    obs = c["observations"]
    if len(c["allowed"]) == 1:
        action = c["allowed"][0]
    elif any(w in c["conversation"][-1].lower() for w in ("human","representative","person")):
        action = "escalate"
    elif not c["order_number"]:
        action = "ask_number"
    elif "order" not in obs:
        action = "lookup_order"
    elif not obs["order"]:
        action = "escalate"
    elif not c["pending_return"]:
        action = "report_tracking"
    else:
        action = "assess_return" if "policy" in obs else "read_policy"
    return {"action":action,"reason":"offline simulation"}


def replay(model,c):
    # Recreate the unnecessary policy call after switching from returns to tracking.
    if ("order" in c["observations"] and "policy" not in c["observations"]
        and not c["pending_return"] and any("return" in m.lower() for m in c["conversation"][:-1])):
        return {"action":"read_policy","reason":"injected stale context"}
    return demo(model,c)


def evaluate(model="", repeats=1, progress=None):
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for rep in range(repeats):
            for i,(group,turns) in enumerate(CASES,1):
                pair = [("Original",run),("Verified",verified)]
                for label,handler in (pair if rep%2==0 else pair[::-1]):
                    state, log, errors = {}, [], []
                    start = time.monotonic()
                    for msg,expected,policy in turns:
                        reply,trace = handler(msg,state,f"{rep}-{i}-{label}",Path(tmp)/"test.db",
                                              model,choose if model else replay)
                        actual = any(t.startswith("policy.json") for t in trace)
                        if not (expected in reply if expected==T else reply.startswith(expected)):
                            errors.append(f"{msg} → expected {expected}")
                        if actual != policy:
                            errors.append(f"{msg} → policy read expected {policy}")
                        log.append(dict(message=msg,reply=reply,trace=trace))
                    rows.append(dict(planner=label,group=group,scenario=i,trial=rep+1,
                                     engine=model or "Scripted fault injection",passed=not errors,
                                     seconds=round(time.monotonic()-start,5),errors=" | ".join(errors),
                                     log=json.dumps(log,ensure_ascii=False)))
                    if progress:
                        progress(len(rows)/(100*repeats))
    return rows


def save(rows):
    folder=ROOT/"results"
    folder.mkdir(exist_ok=True)
    path=folder/f"{'scripted' if rows[0]['engine']=='Scripted fault injection' else 'live'}_{time.time_ns()}.csv"
    with path.open("w",newline="",encoding="utf-8-sig") as f:
        writer=csv.DictWriter(f,fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    return path


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--live",action="store_true")
    parser.add_argument("--repeats",type=int,choices=[1,2,3],default=1)
    args=parser.parse_args()
    rows=evaluate("qwen3:4b" if args.live else "",args.repeats)
    print(save(rows))
    for label in ("Original","Verified"):
        print(label,sum(r["passed"] for r in rows if r["planner"]==label),"/",50*args.repeats)
