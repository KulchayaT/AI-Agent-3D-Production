"""A3PS image-to-3D worker: one picture in, one coloured high-detail mesh out. Runs on the graphics card.
   <lab>/env/python.exe shape.py <args.json>
TripoSG builds the shape from the front view. Every view the customer approved (cut by views.py) is then lined up
with the shape and painted onto it in its own pixels; points that no view shows take the colour of the nearest
seen surface. Writes shape.npz and paint_<view>.png in the task folder and prints one line: A3PS_RESULT {json}
"""
import json, os, sys, time, traceback
HERE = os.path.dirname(os.path.abspath(__file__)); A = json.load(open(sys.argv[1], encoding='utf8')); LAB, DIR = A['lab'], A['dir']
sys.path[:0] = [HERE, HERE+'/stub', LAB+'/TripoSG', LAB+'/TripoSG/scripts']
import numpy as np, torch, trimesh, cv2
from PIL import Image
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from align import blur, register, spread
torch.set_grad_enabled(False)


def load_view(name):
    """One view cut by views.py: colours 0..1 and how much each pixel belongs to the subject."""
    f = os.path.join(DIR, 'view_%s.png' % name)
    if not os.path.exists(f): return None
    a = np.asarray(Image.open(f).convert('RGBA')).astype(np.float32)/255; a = np.pad(a, ((8, 8), (round(a.shape[0]*.14),)*2, (0, 0))); return a[:, :, :3], a[:, :, 3]  # room for parts of the shape that stick out further than in the picture


def square(rgb, alpha):
    """The front view on white with a border, as TripoSG expects it."""
    h, w = alpha.shape; n = round(max(h, w)*1.2); out = np.ones((n, n, 3), np.float32); t, l = (n-h)//2, (n-w)//2; a = (alpha > .5)[:, :, None]; out[t:t+h, l:l+w] = rgb*a+1-a; return Image.fromarray((out*255).astype(np.uint8))


def generate(img, seed):
    from triposg.pipelines.pipeline_triposg import TripoSGPipeline
    import triposg.pipelines.pipeline_triposg as pp
    pipe = TripoSGPipeline.from_pretrained(LAB+'/weights/TripoSG', torch_dtype=torch.float16); pipe.model_cpu_offload_seq = 'image_encoder_dinov2->transformer->vae'; pipe.enable_model_cpu_offload(); pipe.set_progress_bar_config(disable=True)
    dec, flash, kept = pipe.vae.decoder, pp.flash_extract_geometry, {}; run = dec.forward
    def cached(sample, queries, kv_cache=None):  # the 16 decoder blocks give the same answer for every batch of points
        if kept.get('of') is None or kept['of'].shape != sample.shape or not torch.equal(kept['of'], sample): kept.update(of=sample, kv=None)
        out, kept['kv'] = run(sample, queries.to(sample.dtype), kept['kv']); return out, kept['kv']
    dec.forward = cached
    def extract(*a, **k): torch.cuda.empty_cache(); return flash(*a, num_chunks=60000, **k)
    pp.flash_extract_geometry = extract
    v, f = pipe(image=img, generator=torch.Generator('cuda').manual_seed(seed), num_inference_steps=A.get('steps', 50), guidance_scale=7.0).samples[0]
    if v is None: raise ValueError('สร้างรูปทรงจากภาพนี้ไม่สำเร็จ')
    dec.forward = run; del pipe; torch.cuda.empty_cache(); m = trimesh.Trimesh(v.astype(np.float32), np.ascontiguousarray(f)); m.merge_vertices(); raw = len(m.faces)
    n, lab = connected(m); size = np.bincount(lab[m.faces[:, 0]], minlength=n); keep = size >= .004*raw  # crumbs that float around the subject
    m.update_faces(keep[lab[m.faces[:, 0]]]); m.remove_unreferenced_vertices()
    if m.volume < 0: m.invert()
    return m, raw, int(keep.sum())


def connected(m):
    from scipy.sparse.csgraph import connected_components
    e = m.edges_unique; return connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(len(m.vertices),)*2), directed=False)


def camera(V, yaw, pitch, persp):
    """Turn the shape in front of the camera. Returns x right, y up, z toward the camera."""
    a, b = np.radians(yaw), np.radians(pitch); R = torch.tensor(np.array([[1, 0, 0], [0, np.cos(b), -np.sin(b)], [0, np.sin(b), np.cos(b)]]) @ np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]]), dtype=V.dtype, device=V.device)
    P = V @ R.T; k = 1/(1-P[:, 2]*persp); return torch.stack([P[:, 0]*k, P[:, 1]*k, P[:, 2]], 1), R


def fit(P, box):
    """Scale and move so that the outline fills the same box as in the picture (pixels, y down)."""
    lo, hi = P[:, :2].min(0).values, P[:, :2].max(0).values; x0, y0, x1, y1 = box; s = ((x1-x0)/(hi[0]-lo[0])*(y1-y0)/(hi[1]-lo[1]))**.5
    return s, (x0+x1)/2-s*(lo[0]+hi[0])/2, (y0+y1)/2+s*(lo[1]+hi[1])/2


def outline(P, box, scale, n):
    s, tx, ty = fit(P, box); x = ((P[:, 0]*s+tx)*scale).long().clamp(0, n-1); y = ((-P[:, 1]*s+ty)*scale).long().clamp(0, n-1)
    g = torch.zeros(n*n, device=P.device); g[y*n+x] = 1; g = g.view(1, 1, n, n); g = torch.nn.functional.max_pool2d(g, 3, 1, 1); return -torch.nn.functional.max_pool2d(-g, 3, 1, 1)[0, 0] > .5


def unshade(c):
    """Colours for the unseen side: one even tone per material, so shadow in the picture is not painted on the back.
    Shadow changes brightness a lot and hue little, so tones are grouped mainly by hue."""
    from scipy.cluster.hierarchy import fcluster, linkage
    from scipy.cluster.vq import kmeans2
    lum = c@np.array([.3, .59, .11]); sat = c/np.maximum(c.sum(1, keepdims=True), .06); feat = np.hstack([sat*6, np.log(np.maximum(lum, .05))[:, None]*.25]); rng = np.random.default_rng(1)
    mid, _ = kmeans2(feat[rng.choice(len(feat), min(20000, len(feat)), replace=False)], 12, minit='++', seed=1); near = np.argmin(((feat[:, None]-mid[None])**2).sum(2), 1); group = fcluster(linkage(mid, 'average'), A.get('tone', .30), 'distance')[near]; out = c.copy(); late = np.zeros(len(c)); most = np.bincount(group).max()
    for g in np.unique(group): i = group == g; lo, hi = np.quantile(lum[i], [.5, .85]); j = i & (lum >= lo) & (lum <= hi); out[i] = np.median(c[j], 0)*.65+c[i]*.35; late[i] = A.get('small', .03)*(1-i.sum()/most)+.25*np.clip(1-lum[i]/lo, 0, 1)
    return out, late


def look(m, n=14000000):
    """Many points spread over the surface, so that depth pictures have no holes."""
    V = torch.tensor(np.asarray(m.vertices), dtype=torch.float32, device='cuda'); F = torch.tensor(np.asarray(m.faces), device='cuda'); T = V[F]; c = torch.linalg.cross(T[:, 1]-T[:, 0], T[:, 2]-T[:, 0]); area = c.norm(dim=1); g = torch.Generator('cuda').manual_seed(1)
    i = torch.searchsorted(torch.cumsum(area, 0)/area.sum(), torch.rand(n, device='cuda', generator=g)).clamp(max=len(F)-1); r = torch.rand(n, 2, device='cuda', generator=g); r = torch.where(r.sum(1, keepdim=True) > 1, 1-r, r); t = T[i]
    return torch.cat([V, t[:, 0]+(t[:, 1]-t[:, 0])*r[:, :1]+(t[:, 2]-t[:, 0])*r[:, 1:]]), torch.cat([torch.tensor(np.asarray(m.vertex_normals).copy(), dtype=torch.float32, device='cuda'), c[i]/area[i, None].clamp(min=1e-12)])


def fit_view(V, mask, base):
    """Find the direction of one picture near its named side by matching outlines."""
    n = 220; ys, xs = np.where(mask); box = (xs.min(), ys.min(), xs.max()+1, ys.max()+1); size = max(mask.shape); scale = n/size; full = np.zeros((size, size), np.float32); full[:mask.shape[0], :mask.shape[1]] = mask; M = torch.tensor(cv2.resize(full, (n, n), interpolation=cv2.INTER_AREA) > .5, device=V.device)
    def score(p): g = outline(camera(V, *p)[0], box, scale, n); return float((g & M).sum()/(g | M).sum())-.0004*abs(p[0]-base)-.0004*abs(p[1])
    wide = range(-75, 76, 15) if A.get('free') and base == 0 else (-8, 0, 8); best = max(((score((base+y, p, .1)), (base+y, p, .1)) for y in wide for p in (-8, 0, 8)), key=lambda x: x[0]); step = [6, 5, .1]
    while step[0] > .4:
        near = [(score(q), q) for i in range(3) for d in (-1, 1) for q in [tuple(v+(d*step[i] if i == j else 0) for j, v in enumerate(best[1]))] if 0 <= q[2] <= (.5 if base == 0 else .15) and (A.get('free') and base == 0 or abs(q[0]-base) <= 10) and abs(q[1]) <= 15]; top = max(near, key=lambda x: x[0])
        if top[0] > best[0]: best = top
        else: step = [s/2 for s in step]
    P, R = camera(V, *best[1]); g = outline(P, box, scale, n); return best[1], R, fit(P, box), float((g & M).sum()/(g | M).sum())


def fit_turn(V, mask, base, persp):
    """A side or back picture from the same sheet has the same height, so only a small turn and a sideways shift are left to find."""
    n = 240; ys, xs = np.where(mask); top, low = ys.min(), ys.max()+1; size = max(mask.shape); scale = n/size; full = np.zeros((size, size), np.float32); full[:mask.shape[0], :mask.shape[1]] = mask; M = torch.tensor(cv2.resize(full, (n, n), interpolation=cv2.INTER_AREA) > .5, device=V.device); best = None
    for yaw in (-6, -3, 0, 3, 6):
        for pitch in (-4, 0, 4):
            P, R = camera(V, base+yaw, pitch, persp); s = float((low-top)/(P[:, 1].max()-P[:, 1].min())); ty = float(top+s*P[:, 1].max()); x, y = P[:, 0]*s*scale, ((-P[:, 1]*s+ty)*scale).long().clamp(0, n-1); mid = float((P[:, 0].max()+P[:, 0].min())/2*s); c = (xs.min()+xs.max()+1)/2-mid
            for d in range(-12, 13):
                tx = c+d*.0125*size; g = torch.zeros(n*n, device=V.device); g[y*n+(x+tx*scale).long().clamp(0, n-1)] = 1; g = torch.nn.functional.max_pool2d(g.view(1, 1, n, n), 3, 1, 1); g = -torch.nn.functional.max_pool2d(-g, 3, 1, 1)[0, 0] > .5; iou = float((g & M).sum()/(g | M).sum()); v = iou-.0015*abs(yaw)-.0015*abs(pitch)
                if best is None or v > best[0]: best = (v, (base+yaw, pitch, persp), R, (s, tx, ty), iou)
    return best[1:]


def depth_map(S, NS, cam, tr, h, w, k):
    """Nearest surface per cell of the picture, seen from one camera. k cells per picture pixel."""
    P, R = camera(S, *cam); s, tx, ty = tr; H, W = round(h*k), round(w*k); x, y = ((P[:, 0]*s+tx)*k).long(), ((-P[:, 1]*s+ty)*k).long(); ok = (x >= 0) & (y >= 0) & (x < W) & (y < H); c = y[ok]*W+x[ok]; z = P[ok, 2]
    Z = torch.full((H*W,), -9., device='cuda').scatter_reduce_(0, c, z, 'amax'); top = z > Z[c]-.004; NV = (NS[ok] @ R.T)[top]; N = torch.zeros(H*W, 3, device='cuda').index_add_(0, c[top], NV); N = N/N.norm(dim=1, keepdim=True).clamp(min=1e-6); return Z.view(H, W), N.view(H, W, 3)


def project(m, S, NS, rgb, alpha, base, persp=None, known=None, twin=None):
    """Where each surface point lies in one picture, and how far that picture can be trusted there."""
    V, N = S[:len(m.vertices)], NS[:len(m.vertices)]; mask = alpha > .5; h, w = mask.shape; cam, R, tr, iou = fit_view(V, mask, base) if persp is None else fit_turn(V, mask, base, persp) if twin is None else ((-twin['cam'][0], twin['cam'][1], persp), camera(V[:1], -twin['cam'][0], twin['cam'][1], persp)[1], (twin['tr'][0], w-twin['tr'][1], twin['tr'][2]), twin['iou']); k = min(1.5, 900/max(h, w)); Z, NM = depth_map(S, NS, cam, tr, h, w, k); H, W = Z.shape
    hint = None
    if known is not None:  # colours that other views already gave to this side show where each part belongs
        P = camera(V, *cam)[0]; xi, yi = ((P[:, 0]*tr[0]+tr[1])*k).long().clamp(0, W-1), ((-P[:, 1]*tr[0]+tr[2])*k).long().clamp(0, H-1); c = yi*W+xi; on = P[:, 2] > Z[yi, xi]-.012; q = known[1][on]; T = torch.zeros(H*W, 3, device='cuda').index_add_(0, c[on], known[0][on]*q[:, None]); t = torch.zeros(H*W, device='cuda').index_add_(0, c[on], q)
        T, t = blur(T.T.view(1, 3, H, W), 1.5), blur(t.view(1, 1, H, W), 1.5); hint = (T/t.clamp(min=1e-4), (t > .02).float()*t.clamp(max=1))
    start = None
    if twin is not None: start = twin['flow'].flip(3)*torch.tensor([-1., 1.], device='cuda').view(1, 2, 1, 1)
    pos, bent, after, moved = register(Z, NM, rgb, alpha, hint, start); P, _ = camera(V, *cam); s, tx, ty = tr; gx, gy = (P[:, 0]*s+tx)/w*2-1, (-P[:, 1]*s+ty)/h*2-1; at = torch.stack([gx, gy], 1)[None, None]
    uv = torch.nn.functional.grid_sample(pos.permute(2, 0, 1)[None], at, align_corners=False, padding_mode='border')[0, :, 0].T
    # A point counts as seen when nothing lies in front of it, and also not just beside it: colours next to an edge belong to the part in front
    d = (torch.tensor([0, 0, 1/max(cam[2], 1e-3)], device='cuda')-V @ R.T); d = d/d.norm(dim=1, keepdim=True); face = ((N @ R.T)*d).sum(1); cell = 1/(s*k); xi, yi = ((gx+1)/2*W).long().clamp(0, W-1), ((gy+1)/2*H).long().clamp(0, H-1); tol = 2.5*cell/face.clamp(.2)+.008
    near = lambda r: torch.nn.functional.max_pool2d(Z[None, None], 2*r+1, 1, r)[0, 0][yi, xi]; r = max(2, round(A.get('halo', .0055)*max(H, W))); seen = (P[:, 2] > near(1)-tol) & (P[:, 2] > near(r)-tol-r*cell*1.6/face.clamp(.3)-.012)
    J = pos*torch.tensor([W/2, H/2], device='cuda'); dx, dy = torch.zeros_like(J), torch.zeros_like(J); dx[:, 1:-1] = (J[:, 2:]-J[:, :-2])/2; dy[1:-1] = (J[2:]-J[:-2])/2; E = (dx**2).sum(2)+(dy**2).sum(2); det = (dx[..., 0]*dy[..., 1]-dx[..., 1]*dy[..., 0]); least = ((E-(E*E-4*det*det).clamp(min=0).sqrt()).clamp(min=0)/2).sqrt()*(det > 0)  # 1 = not stretched; a picture pulled to twice its width is not trusted
    even = ((torch.nn.functional.avg_pool2d(least[None, None], 9, 1, 4)[0, 0][yi, xi]-.45)/.25).clamp(0, 1)
    inside = torch.nn.functional.grid_sample(torch.tensor(ndi.binary_erosion(np.pad(mask, 1), iterations=1)[1:-1, 1:-1].astype(np.float32), device='cuda')[None, None], uv[None, None], align_corners=False)[0, 0, 0] > .5
    return dict(turn=dict(cam=cam, tr=tr, iou=iou, flow=bent), uv=((uv+1)/2).cpu().numpy(), w=(((face-.15)/.35).clamp(0, 1)*seen*inside*even).cpu().numpy(), cam=dict(yaw=cam[0], pitch=cam[1], persp=cam[2], iou=iou, fitted=after, moved=moved))


def paint(m, views):
    S, NS = look(m); got = []; n = len(m.vertices); E = m.edges_unique; e = torch.tensor(E, device='cuda'); deg = torch.zeros(n, 1, device='cuda').index_add_(0, e.reshape(-1), torch.ones(e.numel(), 1, device='cuda')).clamp(min=1)
    def read(g): pic = spread(*g[1:3]); h, w = g[2].shape; q = np.stack([np.clip(g[3]['uv'][:, 1]*h-.5, 0, h-1), np.clip(g[3]['uv'][:, 0]*w-.5, 0, w-1)]); return np.stack([ndi.map_coordinates(pic[:, :, i], q, order=1) for i in range(3)], 1)
    for name in ('front', 'back', 'side'):
        if name not in views: continue
        rgb, alpha = views[name]
        if name != 'side': got.append((name, rgb, alpha, project(m, S, NS, rgb, alpha, 0) if name == 'front' else project(m, S, NS, rgb, alpha, 180, got[0][3]['cam']['persp']))); continue
        q = sum(g[3]['w'][:, None] for g in got); c = torch.tensor(sum(read(g)*g[3]['w'][:, None] for g in got)/np.maximum(q, 1e-6), dtype=torch.float32, device='cuda'); q = torch.tensor(q[:, 0], dtype=torch.float32, device='cuda').clamp(max=1); t = (q > .3).float()[:, None]*.999+1e-4; c = c*(t > .5)
        for _ in range(60): u = torch.zeros_like(c).index_add_(0, e[:, 0], (c*t)[e[:, 1]]).index_add_(0, e[:, 1], (c*t)[e[:, 0]]); v = torch.zeros_like(t).index_add_(0, e[:, 0], t[e[:, 1]]).index_add_(0, e[:, 1], t[e[:, 0]]); c = torch.where(q[:, None] > .3, c, u/v.clamp(min=1e-6)); t = torch.where(q[:, None] > .3, t, v/deg*.97)
        known = (c, t[:, 0]); p0 = got[0][3]['cam']['persp']; y = max((fit_turn(S[:n], alpha > .5, y, p0)[3], y) for y in (-90, 90))[1]  # the nose tells which way the side picture looks
        got.append(('side', rgb, alpha, project(m, S, NS, rgb, alpha, y, p0, known))); rgb, alpha = rgb[:, ::-1].copy(), alpha[:, ::-1].copy(); got.append(('mirror', rgb, alpha, project(m, S, NS, rgb, alpha, -y, p0, known, got[-1][3]['turn'])))  # the other side is the same picture turned over
    del S, NS; torch.cuda.empty_cache()
    def soft(x, k):
        for _ in range(k): x = torch.zeros_like(x).index_add_(0, e[:, 0], x[e[:, 1]]).index_add_(0, e[:, 1], x[e[:, 0]])/deg
        return x
    W = torch.tensor(np.stack([g[3]['w'] for g in got], 1), dtype=torch.float32, device='cuda'); W = torch.minimum(soft((W > .02).float()*W, 6), W*1.5); trust = W.max(1).values; gain = torch.tensor([{'front': 1.5, 'back': 1.2}.get(g[0], 1.) for g in got], device='cuda'); B = (W*gain)**6; B = soft(B/B.sum(1, keepdim=True).clamp(min=1e-9), 8)*(W > .01); on = (B.sum(1, keepdim=True) > 1e-6).float(); B = B/B.sum(1, keepdim=True).clamp(min=1e-9)
    for _ in range(12): q = torch.zeros_like(B).index_add_(0, e[:, 0], B[e[:, 1]]).index_add_(0, e[:, 1], B[e[:, 0]]); B = torch.where(on > 0, B, q/q.sum(1, keepdim=True).clamp(min=1e-9))
    B = torch.where(B.sum(1, keepdim=True) > .5, B, torch.eye(len(got), device='cuda')[0]); weight = ((trust-.04)/.2).clamp(0, 1).cpu().numpy(); B = B.cpu().numpy()
    C = np.zeros((n, 3), np.float32)
    for k, g in enumerate(got): C += read(g)*B[:, k:k+1]
    # Points no picture shows: walk over the surface from the nearest seen point. Crossing a crease costs extra, so cloth colour tends to stop at its hem.
    NN, VV = np.asarray(m.vertex_normals), np.asarray(m.vertices); size = np.ptp(VV, 0).max(); bend = np.clip(1-(NN[E[:, 0]]*NN[E[:, 1]]).sum(1), 0, 1); L = np.linalg.norm(VV[E[:, 0]]-VV[E[:, 1]], axis=1)/size+1e-5; cost = L+A.get('crease', .008)*bend/np.maximum(L, 4e-4); seeds = np.where(weight > .75)[0]; tone = C.copy()
    if len(got) > 1: late = np.zeros(len(seeds))
    else: tone[seeds], late = unshade(C[seeds])
    G = coo_matrix((np.r_[cost, late+1e-6], (np.r_[E[:, 0], np.full(len(seeds), n)], np.r_[E[:, 1], seeds])), shape=(n+1,)*2).tocsr(); G = G+G.T; _, before = dijkstra(G, indices=n, return_predecessors=True); src = np.arange(n+1); hop = np.where((before == n) | (before < 0), src, before); hop[n] = n
    while True:  # follow the paths back to the seen point they came from
        up = hop[hop]
        if (up == hop).all(): break
        hop = up
    F = tone[np.where(np.isin(hop[:n], seeds), hop[:n], seeds[0])]
    mid = (VV[:, 0].min()+VV[:, 0].max())/2; gap, twin = cKDTree(VV).query(VV*[-1, 1, 1]+[2*mid, 0, 0], distance_upper_bound=.012*size, workers=-1); twin = np.where(np.isfinite(gap), twin, 0); known = (gap < .012*size) & (weight < .75) & (weight[twin] > .75)  # an unseen point copies its seen twin on the other side
    if len(got) == 1: F0 = F.copy(); both = (gap < .012*size) & (weight < .75) & ~known; F[known] = tone[twin[known]]; F[both] = (F0[both]+F0[twin[both]])/2
    F = torch.tensor(F, dtype=torch.float32, device='cuda'); free = torch.tensor(weight < .75, device='cuda')[:, None]; keep = torch.tensor(C, dtype=torch.float32, device='cuda')
    for _ in range(A.get('smooth', 160 if len(got) == 1 else 30)): acc = torch.zeros_like(F).index_add_(0, e[:, 0], F[e[:, 1]]).index_add_(0, e[:, 1], F[e[:, 0]]); F = torch.where(free, acc/deg, keep)
    # All pictures go side by side on one sheet in their own pixels, so one coordinate per picture is enough later
    for name, rgb, alpha, g in got: Image.fromarray((spread(rgb, alpha)*255).round().astype(np.uint8)).save(os.path.join(DIR, 'paint_%s.png' % name))
    return {g[0]: {k: round(v, 3) for k, v in g[3]['cam'].items()} for g in got}, F.cpu().numpy(), weight, np.stack([np.stack([g[3]['uv'][:, 0], 1-g[3]['uv'][:, 1]], 1) for g in got], 1), B, [g[0] for g in got], float((weight > .75).mean())


try:
    t0 = time.time(); views = {k: v for k in ('front', 'side', 'back') for v in [load_view(k)] if v}; img = square(*views['front']); cache = os.path.join(DIR, 'shape_raw.npz')
    if A.get('reuse') and os.path.exists(cache): z = np.load(cache); m, raw, parts = trimesh.Trimesh(z['v'], z['f'], process=False), len(z['f']), 1
    else:
        m, raw, parts = generate(img, A.get('seed', 42))
        if A.get('reuse'): np.savez(cache, v=m.vertices, f=m.faces)
    t2 = time.time(); cams, F, W, UV, B, names, share = paint(m, views); V = np.asarray(m.vertices); V = np.stack([V[:, 0], -V[:, 2], V[:, 1]], 1); lo, hi = V.min(0), V.max(0); V = (V-[(lo[0]+hi[0])/2, (lo[1]+hi[1])/2, lo[2]])/(hi-lo).max()
    np.savez_compressed(os.path.join(DIR, 'shape.npz'), v=V.astype(np.float32), f=np.asarray(m.faces, np.int32), col=F.astype(np.float32), w=W.astype(np.float32), uvs=UV.astype(np.float32), mix=B.astype(np.float32), names=np.array(names))
    print('A3PS_RESULT '+json.dumps(dict(ok=True, data=dict(tris=len(m.faces), raw_tris=raw, pieces=parts, seed=A.get('seed', 42), view=cams['front'], views=cams, seen_pct=round(100*share, 1), gpu_gb=round(torch.cuda.max_memory_allocated()/1e9, 2),
        times=dict(shape=round(t2-t0, 1), paint=round(time.time()-t2, 1)), seconds=round(time.time()-t0, 1)))), flush=True)
except Exception as e:
    traceback.print_exc(); print('A3PS_RESULT '+json.dumps(dict(ok=False, error=str(e) if isinstance(e, ValueError) and str(e)[:1] > '\u0e00' else 'หน่วยความจำการ์ดจอไม่พอ ปิดโปรแกรมที่ใช้การ์ดจอแล้วลองใหม่' if isinstance(e, torch.cuda.OutOfMemoryError) else '%s: %s' % (type(e).__name__, e))), flush=True)
