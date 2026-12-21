"""Quad layout tools taken from QuadGPT (Liu et al., ICLR 2026), without its neural network.

- flow(): rows of quads (Appendix B.2). A row that comes back to where it started is a ring, such as a loop
  round an arm. Artists build quad meshes from such rings, so a higher share means cleaner rows.
- pairs() and pick(): join the triangles of a mesh two by two into quads (Appendix A.1). Each triangle
  joins at most one neighbour, the joins with the best shaped quads win, and a quad with a corner over
  150 degrees stays two triangles. No point moves, so the shape and the triangle count stay exactly as they were.
- cracked(): the test weld of Algorithm 1, which finds seams that look closed but are not joined.
"""
import numpy as np


def flow(polys):
    """polys: list of vertex index lists. rings: share of quads whose row closes into a ring.
    rows: how long the row through an average quad is, in quads. Rows of 2 or 3 mean the quads do not line up at all."""
    quad = [p for p in polys if len(p) == 4]
    if not quad: return dict(rings=0.0, rows=0.0)
    owner = {}
    for qi, p in enumerate(quad):
        for i in range(4):
            e = (min(p[i], p[(i+1) % 4]), max(p[i], p[(i+1) % 4])); owner.setdefault(e, []).append((qi, i))
    def edge(qi, i): p = quad[qi]; a, b = p[i % 4], p[(i+1) % 4]; return (min(a, b), max(a, b))
    seen = np.zeros((len(quad), 2), bool); ring_faces, lines = 0, []  # lines: the length of every row, rings included
    for q0 in range(len(quad)):
        for d in (0, 1):
            if seen[q0, d]: continue
            # walk both ways across opposite edges: d picks the pair of edges (0,2) or (1,3)
            path, closed = [(q0, d)], False; seen[q0, d] = True
            for start in (d, d+2):
                qi, i = q0, start
                while True:
                    nxt = [x for x in owner[edge(qi, i)] if x[0] != qi]
                    if len(nxt) != 1: break
                    qj, j = nxt[0]; dj = j % 2
                    if qj == q0 and dj == d: closed = True; break
                    if seen[qj, dj]: break
                    seen[qj, dj] = True; path.append((qj, dj)); qi, i = qj, j+2
                if closed: break
            if closed: ring_faces += len(path)
            lines.append(len(path))
    L = np.array(lines, float)
    return dict(rings=round(ring_faces/(2*len(quad)), 4), rows=round(float((L*L).sum()/L.sum()), 1))


def pairs(V, T):
    """Every two triangles that share an edge, with how good a quad they would make (0 to 1). V: points, T: triangles."""
    T = np.asarray(T); e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); opp = np.concatenate([T[:, 2], T[:, 0], T[:, 1]]); f = np.tile(np.arange(len(T)), 3)
    k = np.sort(e, 1); o = np.lexsort((k[:, 1], k[:, 0])); k, f, opp, e = k[o], f[o], opp[o], e[o]
    same = np.flatnonzero((k[1:] == k[:-1]).all(1)); same = same[~np.isin(same, same+1) & ~np.isin(same+1, same+2)]  # edges with exactly two triangles
    a, b = f[same], f[same+1]; c, d = opp[same], opp[same+1]; p, q = e[same, 0], e[same, 1]
    Q = np.stack([p, d, q, c], 1)  # the quad goes round p, d, q, c
    P = V[Q]; corner = []
    for i in range(4):
        u, w = P[:, (i-1) % 4]-P[:, i], P[:, (i+1) % 4]-P[:, i]
        cos = (u*w).sum(1)/np.maximum(np.linalg.norm(u, axis=1)*np.linalg.norm(w, axis=1), 1e-12); corner.append(np.degrees(np.arccos(np.clip(cos, -1, 1))))
    corner = np.stack(corner, 1); n1 = np.cross(V[T[a, 1]]-V[T[a, 0]], V[T[a, 2]]-V[T[a, 0]]); n2 = np.cross(V[T[b, 1]]-V[T[b, 0]], V[T[b, 2]]-V[T[b, 0]])
    bend = np.degrees(np.arccos(np.clip((n1*n2).sum(1)/np.maximum(np.linalg.norm(n1, axis=1)*np.linalg.norm(n2, axis=1), 1e-12), -1, 1)))
    good = 1-np.abs(corner-90).max(1)/90; w = good*np.clip(1-bend/40, 0, 1)
    ok = (corner.max(1) <= 150) & (bend < 40) & (w > 0)
    return a[ok], b[ok], Q[ok], w[ok]


def pick(a, b, w, n, rounds=3):
    """Which joins to make, so that each triangle joins at most once and the total quality is as high as it can be found.
    Best first, then swaps that free two neighbours to make two joins where there was one (the gain the ILP finds)."""
    used = np.full(n, -1); take = np.zeros(len(a), bool)
    for i in np.argsort(-w):
        if used[a[i]] < 0 and used[b[i]] < 0: used[a[i]] = used[b[i]] = i; take[i] = True
    by = [[] for _ in range(n)]
    for i in range(len(a)): by[a[i]].append(i); by[b[i]].append(i)
    for _ in range(rounds):  # a free triangle next to a joined pair: break the pair if both halves can join others and it pays
        changed = 0
        for t in np.flatnonzero(used < 0):
            if used[t] >= 0: continue
            for i in by[t]:
                u = b[i] if a[i] == t else a[i]; j = used[u]
                if j < 0: used[t] = used[u] = i; take[i] = True; changed += 1; break
                v = b[j] if a[j] == u else a[j]  # u is joined to v; can v join some other free triangle?
                alt = [x for x in by[v] if x != j and used[b[x] if a[x] == v else a[x]] < 0 and (b[x] if a[x] == v else a[x]) != t]
                if alt:
                    x = max(alt, key=lambda x: w[x])
                    if w[i]+w[x] > w[j]:
                        take[j] = False; take[i] = take[x] = True; o = b[x] if a[x] == v else a[x]; used[t] = used[u] = i; used[v] = used[o] = x; changed += 1; break
        if not changed: break
    return take


def cracked(V, F, size):
    """Seams that look closed but are two separate edges: welding points closer than 1/10,000 of the size joins edges but loses no face."""
    V = np.asarray(V); key = np.round(V/(size*1e-4)).astype(np.int64); _, weld = np.unique(key, axis=0, return_inverse=True); weld = weld.ravel()
    def edges(idx):
        s = set()
        for p in F:
            for i in range(len(p)):
                a, b = idx[p[i]], idx[p[(i+1) % len(p)]]
                if a != b: s.add((min(a, b), max(a, b)))
        return len(s)
    return edges(np.arange(len(V))) - edges(weld)
