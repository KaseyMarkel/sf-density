"""Compare a new data/raw/<country>_top.json with the original chat-session file (old format)."""
import json, sys
new, old = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
for k, lines in old.items():
    metric = "homes" if k.startswith("hu") else "people"
    km = int(k[2:] if metric == "homes" else k[3:])
    if km in (10, 20, 30) and "blocks" in sys.argv[2]: km //= 10
    o = [int(l.split("~")[0]) for l in lines][:8]
    n = [r[metric] for r in new["rows"] if r["metric"] == metric and r["km"] == km][:8]
    nw = [r["where"] for r in new["rows"] if r["metric"] == metric and r["km"] == km][:3]
    print(f"{metric:6} {km:2}km old {o[:6]}\n            new {n[:6]}  {nw}")
