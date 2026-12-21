"""UV and topology features measured from a Blender mesh. Same definitions as the project's
qa_model/features.py: overlap raster, Jacobian stretch, texel density CV, islands, seams."""
import numpy as np
from topo import flow


def measure(me, texture_res, res=512, rows=False):
    me.calc_loop_triangles(); m = len(me.loop_triangles)
    def get(src, n, k, t):
        a = np.empty(len(src)*k, t); src.foreach_get(n, a); return a.reshape(-1, k)
    tv, tl = get(me.loop_triangles, 'vertices', 3, int), get(me.loop_triangles, 'loops', 3, int)
    V, U = get(me.vertices, 'co', 3, float), get(me.uv_layers[0].data, 'uv', 2, float); P, T = V[tv], U[tl]
    ids = lambda a: np.unique(np.round(a, 5), axis=0, return_inverse=True)[1].ravel(); pid, uid = ids(V)[tv], ids(U)[tl]
    # edges: one 3D edge = a pair of positions; two faces share an island when the UVs match too
    cat = lambda x, s: np.concatenate([x[:, (i+s) % 3] for i in range(3)]); a, b, ua, ub = cat(pid, 0), cat(pid, 1), cat(uid, 0), cat(uid, 1); f = np.tile(np.arange(m), 3)
    s = a > b; a, b, ua, ub = np.where(s, b, a), np.where(s, a, b), np.where(s, ub, ua), np.where(s, ua, ub); o = np.lexsort((b, a)); a, b, ua, ub, f = a[o], b[o], ua[o], ub[o], f[o]
    start = np.flatnonzero(np.r_[True, (a[1:] != a[:-1]) | (b[1:] != b[:-1])]); cnt = np.diff(np.r_[start, len(a)]); two = start[cnt == 2]; joined = (ua[two] == ua[two+1]) & (ub[two] == ub[two+1]); par = np.arange(m)
    def find(i):
        while par[i] != i: par[i] = par[par[i]]; i = par[i]
        return i
    for i in two[joined]:
        x, y = find(f[i]), find(f[i+1])
        if x != y: par[y] = x
    islands = len({find(i) for i in range(m)})
    # overlap and coverage: count triangles at every texel centre
    C = np.zeros((res, res), np.int32); cen = (np.arange(res)+.5)/res
    for t in T:
        lo = np.clip(np.floor(t.min(0)*res).astype(int), 0, res-1); hi = np.clip(np.ceil(t.max(0)*res).astype(int), 0, res)
        if (hi <= lo).any(): continue
        (x0, y0), (x1, y1), (x2, y2) = t; den = (y1-y2)*(x0-x2)+(x2-x1)*(y0-y2)
        if abs(den) < 1e-12: continue
        xs, ys = cen[lo[0]:hi[0], None], cen[None, lo[1]:hi[1]]; w0 = ((y1-y2)*(xs-x2)+(x2-x1)*(ys-y2))/den; w1 = ((y2-y0)*(xs-x2)+(x0-x2)*(ys-y2))/den
        C[lo[0]:hi[0], lo[1]:hi[1]] += (w0 > 1e-9) & (w1 > 1e-9) & (w0+w1 < 1-1e-9)
    cov = int((C > 0).sum()); over = C > 1
    # stretch and texel density from the Jacobian of each triangle
    e1, e2 = P[:, 1]-P[:, 0], P[:, 2]-P[:, 0]; n = np.cross(e1, e2); A3 = .5*np.linalg.norm(n, axis=1); ok = A3 > 1e-12; e1, e2, n, A3, T = e1[ok], e2[ok], n[ok], A3[ok], T[ok]
    ln = np.linalg.norm(e1, axis=1); x = e1/ln[:, None]; y = np.cross(n, e1); y /= np.linalg.norm(y, axis=1)[:, None]; M = np.zeros((len(ln), 2, 2)); M[:, 0, 0] = ln; M[:, 1, 0] = (e2*x).sum(1); M[:, 1, 1] = (e2*y).sum(1)
    t1, t2 = T[:, 1]-T[:, 0], T[:, 2]-T[:, 0]; sv = np.linalg.svd(np.linalg.solve(M, np.stack([t1, t2], 1)), compute_uv=False); shear = np.where(sv[:, 0] > 1e-12, 1-sv[:, 1]/np.maximum(sv[:, 0], 1e-12), 1.)
    w = A3/A3.sum(); d = np.sqrt(.5*np.abs(t1[:, 0]*t2[:, 1]-t1[:, 1]*t2[:, 0])/A3); mean = float((w*d).sum()); cv = float(np.sqrt((w*(d-mean)**2).sum())/mean) if mean else 1.
    k = res//64; cells = over.reshape(64, k, 64, k).sum((1, 3)); quads = sum(len(p.vertices) == 4 for p in me.polygons)
    return dict(uv_overlap_pct=round(100*int(over.sum())/max(cov, 1), 3), uv_stretch=round(float((w*shear).sum()), 4), texel_density_cv=round(cv, 4), islands_per_1k_tris=round(1000*islands/m, 2),
                seam_ratio=round(float((~joined).sum()/max(1, len(two))), 4), uv_coverage=round(cov/res**2, 4), tri_count=m, texture_res=texture_res, non_manifold_edges=int((cnt > 2).sum()),
                material_slots=len(me.materials), quad_ratio=round(min(1, 2*quads/m), 3), **(dict(quad_rows=flow([p.vertices[:] for p in me.polygons])['rows']) if rows and quads else {})), [[int(i), int(j)] for i, j in zip(*np.where(cells > k))]
