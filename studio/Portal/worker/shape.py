"""A3PS image-to-3D worker: one picture in, one coloured high-detail mesh out. Runs on the graphics card.
   <lab>/env/python.exe shape.py <args.json>
TripoSG builds the shape. The picture is then lined up with the shape and painted onto it; sides that the
picture does not show take the colour of the nearest seen surface. Writes shape.npz and shape_ref.png in the
task folder and prints one line: A3PS_RESULT {json}
"""
import json, os, sys, time, traceback
HERE = os.path.dirname(os.path.abspath(__file__)); A = json.load(open(sys.argv[1], encoding='utf8')); LAB, DIR = A['lab'], A['dir']
sys.path[:0] = [HERE+'/stub', LAB+'/TripoSG', LAB+'/TripoSG/scripts']
import numpy as np, torch, trimesh, cv2
from PIL import Image
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
torch.set_grad_enabled(False)


def picture():
    """Cut the subject out. The same cut on white and on black gives the mask."""
    from image_process import load_image
    from briarmbg import BriaRMBG
    net = BriaRMBG.from_pretrained(LAB+'/weights/RMBG-1.4').to('cuda').eval(); src = os.path.join(DIR, A['image']); got = []
    flat = os.path.join(DIR, 'shape_in.png'); Image.open(src).convert('RGBA').save(flat)  # OpenCV cannot open every path and format
    data = np.fromfile(flat, np.uint8); cv2.imread = lambda *_: cv2.imdecode(data, cv2.IMREAD_UNCHANGED)
    for bg in (1., 0.):
        try: t = load_image(flat, bg_color=np.array([bg]*3), rmbg_net=net)
        except (ValueError, cv2.error): raise ValueError('หาตัวแบบในภาพไม่พบ')
        if isinstance(t, str): raise ValueError('อ่านภาพไม่ได้ '+t)
        got.append(t.permute(1, 2, 0).cpu().numpy())
    os.remove(flat); del net; torch.cuda.empty_cache(); white, black = got; mask = (white-black).mean(2) < .5
    if mask.sum() < 5000: raise ValueError('หาตัวแบบในภาพไม่พบ')
    return white, mask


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


def align(V, mask):
    """Find the view the picture was taken from by matching outlines."""
    n = 200; ys, xs = np.where(mask); box = (xs.min(), ys.min(), xs.max()+1, ys.max()+1); size = max(mask.shape); scale = n/size
    full = np.zeros((size, size), bool); full[:mask.shape[0], :mask.shape[1]] = mask; M = torch.tensor(cv2.resize(full.astype(np.float32), (n, n), interpolation=cv2.INTER_AREA) > .5, device=V.device)
    def score(p): g = outline(camera(V, *p)[0], box, scale, n); return float((g & M).sum()/(g | M).sum())-.00015*abs(p[0])-.0002*abs(p[1])  # ties go to the straight view
    best = max(((score((y, p, .25)), (y, p, .25)) for y in range(-75, 76, 15) for p in range(-20, 41, 10)), key=lambda x: x[0]); step = [8, 6, .12]
    while step[0] > .4:
        near = [(score(q), q) for i in range(3) for d in (-1, 1) for q in [tuple(v+(d*step[i] if i == j else 0) for j, v in enumerate(best[1]))] if 0 <= q[2] <= .5]; top = max(near, key=lambda x: x[0])
        if top[0] > best[0]: best = top
        else: step = [s/2 for s in step]
    yaw, pitch, persp = best[1]; P, R = camera(V, yaw, pitch, persp); g = outline(P, box, scale, n); return dict(yaw=yaw, pitch=pitch, persp=persp, iou=float((g & M).sum()/(g | M).sum())), P, R, fit(P, box)


def unshade(c):
    """Colours for the unseen side: one even tone per material, so shadow in the picture is not painted on the back.
    Shadow changes brightness a lot and hue little, so tones are grouped mainly by hue."""
    from scipy.cluster.hierarchy import fcluster, linkage
    from scipy.cluster.vq import kmeans2
    lum = c@np.array([.3, .59, .11]); sat = c/np.maximum(c.sum(1, keepdims=True), .06); feat = np.hstack([sat*6, np.log(np.maximum(lum, .05))[:, None]*.25]); rng = np.random.default_rng(1)
    mid, _ = kmeans2(feat[rng.choice(len(feat), min(20000, len(feat)), replace=False)], 12, minit='++', seed=1); near = np.argmin(((feat[:, None]-mid[None])**2).sum(2), 1); group = fcluster(linkage(mid, 'average'), A.get('tone', .30), 'distance')[near]; out = c.copy(); late = np.zeros(len(c)); most = np.bincount(group).max()
    for g in np.unique(group): i = group == g; lo, hi = np.quantile(lum[i], [.5, .85]); j = i & (lum >= lo) & (lum <= hi); out[i] = np.median(c[j], 0)*.65+c[i]*.35; late[i] = A.get('small', .03)*(1-i.sum()/most)+.25*np.clip(1-lum[i]/lo, 0, 1)
    return out, late


def paint(m, white, mask):
    V = torch.tensor(np.asarray(m.vertices), dtype=torch.float32, device='cuda'); N = torch.tensor(np.asarray(m.vertex_normals).copy(), dtype=torch.float32, device='cuda'); cam, P, R, (s, tx, ty) = align(V, mask); h, w = mask.shape
    # colours just inside the outline are spread outward, so a small mismatch never picks up background or ink
    inner = ndi.binary_erosion(mask, iterations=max(2, round(max(h, w)/230))); idx = ndi.distance_transform_edt(~inner, return_indices=True)[1]; pic = white[idx[0], idx[1]]
    x, y = P[:, 0]*s+tx, -P[:, 1]*s+ty; n = 420; q = n/max(h, w); cell = (y*q).long().clamp(0, n-1)*n+(x*q).long().clamp(0, n-1); Z = torch.full((n*n,), -9., device='cuda').scatter_reduce_(0, cell, P[:, 2], 'amax')
    Z = torch.nn.functional.max_pool2d(Z.view(1, 1, n, n), 3, 1, 1).view(-1); eye = torch.tensor([0, 0, 1/max(cam['persp'], 1e-3)], device='cuda', dtype=torch.float32); Q = V @ R.T; d = eye-Q; d = d/d.norm(dim=1, keepdim=True); face = ((N @ R.T)*d).sum(1)
    tol = 2.2*float(1/(s*q))/face.clamp(.2)+.012; seen = P[:, 2] > Z[cell]-tol; weight = (((face-.18)/.27).clamp(0, 1)*seen).cpu().numpy(); u, v = (x/w).cpu().numpy(), (1-y/h).cpu().numpy()
    grid = np.stack([np.clip(y.cpu().numpy()-.5, 0, h-1), np.clip(x.cpu().numpy()-.5, 0, w-1)]); C = np.stack([ndi.map_coordinates(pic[:, :, i], grid, order=1) for i in range(3)], 1)
    # Unseen side: walk over the surface from the nearest seen point. Crossing a crease costs extra, so cloth colour tends to stop at its hem.
    E = m.edges_unique; NN, VV = np.asarray(m.vertex_normals), np.asarray(m.vertices); size = np.ptp(VV, 0).max(); bend = np.clip(1-(NN[E[:, 0]]*NN[E[:, 1]]).sum(1), 0, 1); L = np.linalg.norm(VV[E[:, 0]]-VV[E[:, 1]], axis=1)/size+1e-5; n = len(VV)
    cost = L+A.get('crease', .008)*bend/np.maximum(L, 4e-4); seeds = np.where(weight > .75)[0]; tone = C.copy(); tone[seeds], late = unshade(C[seeds])  # 'late': small or shadowed patches spread less far
    G = coo_matrix((np.r_[cost, late+1e-6], (np.r_[E[:, 0], np.full(len(seeds), n)], np.r_[E[:, 1], seeds])), shape=(n+1,)*2).tocsr(); G = G+G.T; _, before = dijkstra(G, indices=n, return_predecessors=True); src = np.arange(n+1)
    root = before == n; hop = np.where(root | (before < 0), src, before); hop[n] = n
    while True:  # follow the paths back to the seen point they came from
        up = hop[hop]
        if (up == hop).all(): break
        hop = up
    F = tone[np.where(np.isin(hop[:n], seeds), hop[:n], seeds[0])]
    # Most subjects match left and right: an unseen point copies its seen twin, and two unseen twins share one colour
    mid = (VV[:, 0].min()+VV[:, 0].max())/2; gap, twin = cKDTree(VV).query(VV*[-1, 1, 1]+[2*mid, 0, 0], distance_upper_bound=.012*size, workers=-1); twin = np.where(np.isfinite(gap), twin, 0); ok = (gap < .012*size) & (weight < .75); known = ok & (weight[twin] > .75); both = ok & ~known; F0 = F.copy(); F[known] = tone[twin[known]]; F[both] = (F0[both]+F0[twin[both]])/2
    e = torch.tensor(E, device='cuda'); F = torch.tensor(F, dtype=torch.float32, device='cuda'); free = torch.tensor(weight < .75, device='cuda')[:, None]; deg = torch.zeros(len(VV), 1, device='cuda').index_add_(0, e.reshape(-1), torch.ones(e.numel(), 1, device='cuda')); keep = torch.tensor(C, dtype=torch.float32, device='cuda')
    for _ in range(A.get('smooth', 160)): acc = torch.zeros_like(F).index_add_(0, e[:, 0], F[e[:, 1]]).index_add_(0, e[:, 1], F[e[:, 0]]); F = torch.where(free, acc/deg, keep)
    return cam, C, F.cpu().numpy(), weight, np.stack([u, v], 1), pic, float((weight > .75).mean())


try:
    t0 = time.time(); white, mask = picture(); t1 = time.time(); img = Image.fromarray((white*255).astype(np.uint8))
    cache = os.path.join(DIR, 'shape_raw.npz')
    if A.get('reuse') and os.path.exists(cache): z = np.load(cache); m, raw, parts = trimesh.Trimesh(z['v'], z['f'], process=False), len(z['f']), 1
    else:
        m, raw, parts = generate(img, A.get('seed', 42))
        if A.get('reuse'): np.savez(cache, v=m.vertices, f=m.faces)
    t2 = time.time(); cam, C, F, W, UV, pic, share = paint(m, white, mask); V = np.asarray(m.vertices); V = np.stack([V[:, 0], -V[:, 2], V[:, 1]], 1); lo, hi = V.min(0), V.max(0); V = (V-[(lo[0]+hi[0])/2, (lo[1]+hi[1])/2, lo[2]])/(hi-lo).max()
    Image.fromarray((pic*255).astype(np.uint8)).save(os.path.join(DIR, 'shape_ref.png'))
    np.savez_compressed(os.path.join(DIR, 'shape.npz'), v=V.astype(np.float32), f=np.asarray(m.faces, np.int32), col=F.astype(np.float32), w=W.astype(np.float32), uv=UV.astype(np.float32))
    print('A3PS_RESULT '+json.dumps(dict(ok=True, data=dict(tris=len(m.faces), raw_tris=raw, pieces=parts, seed=A.get('seed', 42), view={k: round(v, 3) for k, v in cam.items()}, seen_pct=round(100*share, 1), gpu_gb=round(torch.cuda.max_memory_allocated()/1e9, 2),
        times=dict(cut=round(t1-t0, 1), shape=round(t2-t1, 1), paint=round(time.time()-t2, 1)), seconds=round(time.time()-t0, 1)))), flush=True)
except Exception as e:
    traceback.print_exc(); print('A3PS_RESULT '+json.dumps(dict(ok=False, error=str(e) if isinstance(e, ValueError) and str(e)[:1] > '\u0e00' else 'หน่วยความจำการ์ดจอไม่พอ ปิดโปรแกรมที่ใช้การ์ดจอแล้วลองใหม่' if isinstance(e, torch.cuda.OutOfMemoryError) else '%s: %s' % (type(e).__name__, e))), flush=True)
