"""Densest non-overlapping squares on a lattice (shared by every country script).

Input: points in an equal-area metric projection, each carrying values (homes, people and
optionally land area in m²). Each point's values count in the lattice cell that contains it.
Squares of side s cells slide one cell at a time. For each metric and size, the list is built
greedily: take the best square, drop every square that overlaps it, repeat.

The result is exact (identical to running the greedy over every possible square). Squares are
computed tile by tile with 2-D prefix sums; only squares at or above a threshold T are kept, and if
the greedy on those yields fewer than `keep` squares, T is lowered and the pass repeated. That is
exact because the greedy visits squares in descending order, so squares below T can't change any
choice made among squares above it.
"""
import numpy as np


def _cells(key, x, y, vals, cell):
    """Sum the values of points falling in the same (key, cx, cy) cell."""
    cx = np.floor(np.asarray(x) / cell).astype(np.int64)
    cy = np.floor(np.asarray(y) / cell).astype(np.int64)
    key = np.asarray(key, dtype=np.int64)
    ids, inv = np.unique(np.stack([key, cx, cy], 1), axis=0, return_inverse=True)
    inv = inv.ravel()
    out = {k: np.bincount(inv, weights=np.asarray(v, float), minlength=len(ids)) for k, v in vals.items()}
    return ids[:, 0], ids[:, 1], ids[:, 2], out


def _tiles(key, cx, cy, M, TS):
    """Yield (key, tx, ty, index array) for every tile a cell contributes to (a cell feeds squares
    whose lower-left corner is within M-1 cells below/left of it, so it can reach up to 4 tiles)."""
    t0x, t1x = np.floor_divide(cx - M + 1, TS), np.floor_divide(cx, TS)
    t0y, t1y = np.floor_divide(cy - M + 1, TS), np.floor_divide(cy, TS)
    rows = []
    for dx in (0, 1):
        for dy in (0, 1):
            tx, ty = t0x + dx, t0y + dy
            ok = (tx <= t1x) & (ty <= t1y)
            idx = np.nonzero(ok)[0]
            rows.append(np.stack([key[idx], tx[idx], ty[idx], idx], 1))
    a = np.concatenate(rows)
    a = a[np.lexsort((a[:, 2], a[:, 1], a[:, 0]))]
    brk = np.nonzero(np.any(np.diff(a[:, :3], axis=0) != 0, axis=1))[0] + 1
    for g in np.split(a, brk):
        yield int(g[0, 0]), int(g[0, 1]), int(g[0, 2]), g[:, 3]


def _pluck_squares_greedily(c, s, keep):
    """c: dict of equal-length arrays incl. 'v' (ranking value), 'key', 'ax', 'ay'."""
    order = np.argsort(-c["v"], kind="stable")
    c = {k: v[order] for k, v in c.items()}
    alive = np.ones(len(c["v"]), bool)
    sel = []
    i = 0
    while len(sel) < keep:
        nz = np.flatnonzero(alive[i:])
        if not len(nz):
            break
        i += nz[0]
        sel.append(i)
        alive &= ~((c["key"] == c["key"][i]) & (np.abs(c["ax"] - c["ax"][i]) < s) & (np.abs(c["ay"] - c["ay"][i]) < s))
    return {k: v[sel] for k, v in c.items()}


def window_tops(key, x, y, vals, sizes, cell=100.0, keep=60, metrics=("homes", "people")):
    """key: int region id per point (squares never span two regions/projections).
    vals: {"homes": arr, "people": arr, optional "land": arr (m²)}.
    Returns {metric: {size: dict of arrays}} with arrays 'v' (the metric), each of vals, 'key',
    'ax', 'ay' (lower-left corner in cell units). Square centre in metres = (ax + s/2) * cell.
    """
    key, cx, cy, V = _cells(key, x, y, vals, cell)
    names = list(V)
    M = max(sizes)
    TS = max(256, 3 * M)
    W = TS + M
    tiles = list(_tiles(key, cx, cy, M, TS))

    def scan(thr):
        cand = {m: {s: [] for s in sizes} for m in metrics}
        tile_max = {m: {s: [] for s in sizes} for m in metrics}
        for k, tx, ty, idx in tiles:
            lx, ly = cx[idx] - tx * TS, cy[idx] - ty * TS
            ok = (lx >= 0) & (ly >= 0) & (lx < W) & (ly < W)
            lx, ly, idx = lx[ok], ly[ok], idx[ok]
            P = {}
            for n in names:
                g = np.zeros((W + 1, W + 1))
                np.add.at(g, (lx + 1, ly + 1), V[n][idx])
                P[n] = g.cumsum(0).cumsum(1)
            for s in sizes:
                S = {n: P[n][s:TS + s, s:TS + s] - P[n][:TS, s:TS + s] - P[n][s:TS + s, :TS] + P[n][:TS, :TS] for n in names}
                for m in metrics:
                    tile_max[m][s].append(S[m].max())
                    if thr is None:
                        continue
                    ii, jj = np.nonzero(S[m] >= thr[m][s])
                    if len(ii):
                        d = {n: S[n][ii, jj] for n in names}
                        d.update(v=S[m][ii, jj], key=np.full(len(ii), k), ax=ii + tx * TS, ay=jj + ty * TS)
                        cand[m][s].append(d)
        return cand, tile_max

    _, tile_max = scan(None)
    # First threshold guess: the keep-th best tile maximum (each tile's best square is a real square).
    thr = {m: {s: np.sort(tile_max[m][s])[::-1][min(keep, len(tile_max[m][s])) - 1] for s in sizes} for m in metrics}
    out = {m: {} for m in metrics}
    todo = [(m, s) for m in metrics for s in sizes]
    while todo:
        cand, _ = scan(thr)
        retry = []
        for m, s in todo:
            L = cand[m][s]
            c = {k: np.concatenate([d[k] for d in L]) for k in L[0]}
            sel = _pluck_squares_greedily(c, s, keep)
            if len(sel["v"]) >= keep or thr[m][s] <= 1:
                out[m][s] = sel
            else:
                thr[m][s] = max(1, thr[m][s] / 2)
                retry.append((m, s))
        todo = retry
    return out



def place_best(key, x, y, vals, place, sizes, cell=100.0, metrics=("homes", "people"), min_people=1000):
    """Each place's single densest square of each size, counting only that place's own points.

    A city's square is scored on its own residents/homes (neighbouring cities inside the square count as
    zero), divided by the square's full area, so a small town next to Manhattan doesn't inherit Manhattan.
    Every square position is checked (no cut-off). place: int id per point, -1 = none. Places with fewer
    than min_people people in total are skipped (no square of theirs can reach min_people per km²).
    Returns {metric: {size: {place: dict(v, each of vals, key, ax, ay)}}}; ax, ay = lower-left corner in cells.
    """
    place = np.asarray(place, dtype=np.int64); key = np.asarray(key, dtype=np.int64)
    cx = np.floor(np.asarray(x, float) / cell).astype(np.int64)
    cy = np.floor(np.asarray(y, float) / cell).astype(np.int64)
    V = {k: np.asarray(v, float) for k, v in vals.items()}
    names = list(V)
    M = max(sizes)
    out = {m: {s: {} for s in sizes} for m in metrics}
    ok = place >= 0
    o = np.flatnonzero(ok)[np.argsort(place[ok], kind="stable")]
    brk = np.flatnonzero(np.diff(place[o])) + 1
    for g in np.split(o, brk):
        if not len(g) or V["people"][g].sum() < min_people:
            continue
        p = int(place[g[0]])
        for k in np.unique(key[g]):   # a place never spans projections in practice; handle it anyway
            gg = g[key[g] == k]
            X0, Y0 = cx[gg].min() - M, cy[gg].min() - M
            shp = (cx[gg].max() - X0 + M + 1, cy[gg].max() - Y0 + M + 1)
            P = {}
            for n in names:
                G = np.zeros((shp[0] + 1, shp[1] + 1))
                np.add.at(G, (cx[gg] - X0 + 1, cy[gg] - Y0 + 1), V[n][gg])
                P[n] = G.cumsum(0).cumsum(1)
            for s in sizes:
                S = {n: P[n][s:, s:] - P[n][:-s, s:] - P[n][s:, :-s] + P[n][:-s, :-s] for n in names}
                for m in metrics:
                    i, j = np.unravel_index(np.argmax(S[m]), S[m].shape)
                    v = S[m][i, j]
                    if p not in out[m][s] or v > out[m][s][p]["v"]:
                        out[m][s][p] = dict({n: S[n][i, j] for n in names}, v=v, key=int(k), ax=int(i + X0), ay=int(j + Y0))
    return out
