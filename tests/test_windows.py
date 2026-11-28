import sys; import os; sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
import numpy as np
from windows import window_tops
rng = np.random.default_rng(1)
n = 20000
x = np.concatenate([rng.normal(5000, 3000, n), rng.uniform(0, 120000, n)]); y = np.concatenate([rng.normal(8000, 2000, n), rng.uniform(-30000, 60000, n)])
key = (x > 90000).astype(int)
h = rng.integers(0, 50, 2*n); p = rng.integers(0, 90, 2*n)
sizes = [3, 7, 40]; keep = 25
res = window_tops(key, x, y, {"homes": h, "people": p}, sizes, cell=100, keep=keep)
# brute force
cx = np.floor(x/100).astype(int); cy = np.floor(y/100).astype(int)
for m, vv in (("homes", h), ("people", p)):
  for s in sizes:
    C = []
    for k in (0, 1):
        sel = key == k; X0, Y0 = cx[sel].min() - s, cy[sel].min() - s
        G = np.zeros((cx[sel].max() - X0 + 2, cy[sel].max() - Y0 + 2)); np.add.at(G, (cx[sel]-X0, cy[sel]-Y0), vv[sel])
        P = np.zeros((G.shape[0]+1, G.shape[1]+1)); P[1:,1:] = G.cumsum(0).cumsum(1)
        S = P[s:, s:] - P[:-s, s:] - P[s:, :-s] + P[:-s, :-s]
        ii, jj = np.nonzero(S > 0)
        C += [(S[i,j], k, i+X0, j+Y0) for i, j in zip(ii, jj)]
    C.sort(key=lambda t: -t[0]); sel = []
    for c in C:
        if len(sel) >= keep: break
        if any(v[1]==c[1] and abs(v[2]-c[2])<s and abs(v[3]-c[3])<s for v in sel): continue
        sel.append(c)
    a = [round(v[0]) for v in sel]; b = [round(v) for v in res[m][s]["v"]]
    print(m, s, a == b, a[:5], b[:5])
