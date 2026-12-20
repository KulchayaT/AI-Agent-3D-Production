"""Blender steps for a model shaped from the customer's picture (shape.py made shape.npz).
Same step names, files and results as the kit-built models, so QA, export and the website work unchanged."""
import bpy, bmesh, json, math, os, time
import numpy as np
from mathutils import Matrix, Vector
from mathutils.kdtree import KDTree
from mathutils.bvhtree import BVHTree
GOOD = 2.5  # percent of the size: above this, ears, hands and hems visibly change
W = {}  # the worker's own functions and settings
ROUGH, SPEC = .72, .4  # one picture does not show how shiny a surface is, so these are plain starting values


def build(name, v, f, smooth=True):
    me = bpy.data.meshes.new(name); me.vertices.add(len(v)); me.vertices.foreach_set('co', np.asarray(v, np.float32).ravel()); n = len(f); me.loops.add(n*3); me.loops.foreach_set('vertex_index', np.asarray(f, np.int32).ravel())
    me.polygons.add(n); me.polygons.foreach_set('loop_start', np.arange(0, n*3, 3, dtype=np.int32)); me.update(calc_edges=True); me.polygons.foreach_set('use_smooth', [smooth]*n); ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob); return ob


def active(ob, *more):
    bpy.ops.object.select_all(action='DESELECT')
    for o in (ob, *more): o.select_set(True)
    bpy.context.view_layer.objects.active = ob


def high():
    """The full-detail shape. Seen surfaces read the picture itself, the rest use the filled colours."""
    z = np.load(W['path']('shape.npz')); size = float(W['SPEC'].get('size', 1)); ob = build('High', z['v']*size, z['f']); me = ob.data; n = len(z['v'])
    c = me.color_attributes.new('Col', 'FLOAT_COLOR', 'POINT'); c.data.foreach_set('color', np.hstack([srgb(z['col']), np.ones((n, 1), np.float32)]).ravel())
    me.attributes.new('seen', 'FLOAT', 'POINT').data.foreach_set('value', z['w']); me.attributes.new('view', 'FLOAT_VECTOR', 'POINT').data.foreach_set('vector', np.hstack([z['uv'], np.zeros((n, 1), np.float32)]).ravel())
    m = bpy.data.materials.new('High'); me.materials.append(m); return ob, z


def srgb(c): c = np.clip(c, 0, 1); return np.where(c <= .04045, c/12.92, ((c+.055)/1.055)**2.4).astype(np.float32)


def painted(m, to_emission):
    nt, o = W['fresh'](m); N, L = nt.nodes, nt.links; at = lambda n: (lambda a: (setattr(a, 'attribute_name', n), a)[1])(N.new('ShaderNodeAttribute'))
    img = bpy.data.images.get('shape_ref.png') or bpy.data.images.load(W['path']('shape_ref.png')); t = N.new('ShaderNodeTexImage'); t.image = img; t.extension = 'EXTEND'; L.new(at('view').outputs['Vector'], t.inputs[0])
    x = N.new('ShaderNodeMix'); x.data_type = 'RGBA'; L.new(at('seen').outputs['Fac'], x.inputs[0]); L.new(at('Col').outputs['Color'], x.inputs[6]); L.new(t.outputs[0], x.inputs[7]); s = N.new('ShaderNodeEmission' if to_emission else 'ShaderNodeBsdfPrincipled'); L.new(x.outputs[2], s.inputs[0])
    if not to_emission: s.inputs['Roughness'].default_value = ROUGH; s.inputs['Specular IOR Level'].default_value = SPEC
    L.new(s.outputs[0], o.inputs[0])


def concept():
    W['clear'](); ob, z = high(); painted(ob.data.materials[0], False); v = W['A'].get('version', 1); names = ['concept_%d_%s.png' % (v, x) for x in ('front', 'side', 'back')]
    W['render_views'](ob, list(zip(names, (0, 90, 180)))); return dict(tris=len(z['f']), images=names, **(advise() if W['A'].get('advise') else {}))


def solid(ob, voxel):
    """Close the surface: one clean skin without gaps or crossing faces."""
    ob.data.remesh_voxel_size = voxel; ob.data.remesh_voxel_adaptivity = 0; active(ob); bpy.ops.object.voxel_remesh(); bm = bmesh.new(); bm.from_mesh(ob.data); seen, groups = set(), []
    for v in bm.verts:
        if v in seen: continue
        stack, g = [v], []; seen.add(v)
        while stack:
            a = stack.pop(); g.append(a)
            for e in a.link_edges:
                b = e.other_vert(a)
                if b not in seen: seen.add(b); stack.append(b)
        groups.append(g)
    big = max(map(len, groups)); bmesh.ops.delete(bm, geom=[v for g in groups if len(g) < .01*big for v in g], context='VERTS'); bm.to_mesh(ob.data); bm.free()


def bad_edges(me):
    bm = bmesh.new(); bm.from_mesh(me); n = sum(len(e.link_faces) != 2 for e in bm.edges); bm.free(); return n


def settle(me, hi, size, reach=.02):
    """Put the light mesh back on the detailed surface. At thin hems the nearest surface can be the other side, so those points follow their neighbours instead."""
    tree = BVHTree.FromObject(hi, bpy.context.evaluated_depsgraph_get()); n = len(me.vertices); D = np.zeros((n, 3)); ok = np.zeros(n, bool)
    for v in me.vertices:
        p, nor, _, d = tree.find_nearest(v.co)
        if p is not None and d < reach*size and nor.dot(v.normal) > .35: D[v.index] = p-v.co; ok[v.index] = True
    E = np.array([e.vertices[:] for e in me.edges]); known = ok.copy()
    for _ in range(12):
        s = np.zeros((n, 3)); c = np.zeros(n)
        for a, b in ((0, 1), (1, 0)): np.add.at(s, E[:, a], D[E[:, b]]*known[E[:, b], None]); np.add.at(c, E[:, a], known[E[:, b]])
        new = ~ok & (c > 0); D[new] = s[new]/c[new, None]; known |= new
    V = np.empty(n*3); me.vertices.foreach_get('co', V); me.vertices.foreach_set('co', (V.reshape(-1, 3)+D).ravel()); me.update()


def reduce(low, budget):
    """Collapsing edges keeps thin hems that an all-quad remesh of the same size loses; then flat pairs of triangles become quads."""
    active(low); md = low.modifiers.new('D', 'DECIMATE'); md.ratio = min(1, budget*.96/W['tri_count'](low.data)); bpy.ops.object.modifier_apply(modifier='D')
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
    for shape in (40, 80, 180):  # square pairs first; long flat areas such as a cup wall only have slanted ones
        bpy.ops.mesh.tris_convert_to_quads(face_threshold=np.radians(40 if shape < 180 else 25), shape_threshold=np.radians(shape)); low.update_from_editmode()
        if 2*sum(len(p.vertices) == 4 for p in low.data.polygons)/W['tri_count'](low.data) >= .45: break
    bpy.ops.object.mode_set(mode='OBJECT')


# ---------------------------------------------------------------- a chosen number of quads
def box(co, n):
    """For a handful of quads: a box around the shape, cut evenly. Five quads leave the bottom open."""
    lo, hi = co.min(0), co.max(0); d = hi-lo; best = (1, 1, 1)
    for a in range(1, n):
        for b in range(1, n):
            for c in range(1, n):
                k = 2*(a*b+b*c+a*c)
                if k > n: break
                q = lambda t: (2*(t[0]*t[1]+t[1]*t[2]+t[0]*t[2]), -np.ptp(np.log(d/np.array(t))))
                if q((a, b, c)) > q(best): best = (a, b, c)
    bm = bmesh.new(); g = {}; N = best
    def at(i):
        if i not in g: g[i] = bm.verts.new(lo+d*np.array(i)/N)
        return g[i]
    for ax in range(3):
        u, v = (ax+1) % 3, (ax+2) % 3
        for end in (0, N[ax]):
            if n < 6 and ax == 2 and end == 0: continue
            for i in range(N[u]):
                for j in range(N[v]):
                    f = []
                    for x, y in ((0, 0), (1, 0), (1, 1), (0, 1)): k = [0]*3; k[ax] = end; k[u] = i+x; k[v] = j+y; f.append(at(tuple(k)))
                    bm.faces.new(f if end else f[::-1])
    me = bpy.data.meshes.new('Box'); bm.to_mesh(me); bm.free(); return me


def tidy(me):
    """Two sheets that touch along one edge confuse game engines. Remove the faces there and close the holes again."""
    bm = bmesh.new(); bm.from_mesh(me)
    for k in range(8):
        bad = [e for e in bm.edges if len(e.link_faces) != 2]
        if not bad: break
        if k: bmesh.ops.delete(bm, geom=list({f for e in bad for v in e.verts for f in v.link_faces}), context='FACES')
        else: bmesh.ops.delete(bm, geom=list({f for e in bad for f in e.link_faces}), context='FACES')
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS'); bmesh.ops.delete(bm, geom=[e for e in bm.edges if not e.link_faces], context='EDGES')
        open_ = [e for e in bm.edges if e.is_boundary]; bmesh.ops.holes_fill(bm, edges=open_, sides=0); bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    left, groups = set(bm.faces), []
    while left:
        stack = [left.pop()]; g = stack[:]
        while stack:
            for e in stack.pop().edges:
                for f in e.link_faces:
                    if f in left: left.remove(f); stack.append(f); g.append(f)
        groups.append(g)
    big = max(map(len, groups), default=0); bmesh.ops.delete(bm, geom=[f for g in groups if len(g) < .02*big for f in g], context='FACES')
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(me); bm.free()


def holes(me):
    """How many rings the shape has, such as the handle of a cup. None when the surface is too tangled to tell."""
    k = (2-(len(me.vertices)-len(me.edges)+len(me.polygons)))//2; return k if 0 <= k <= 4 else None


def remesh(src, n, pts, rounds=5):
    """About n quads whose rows follow the shape. The tool misses its target, and a leg or an ear can vanish, so it runs several times and the closest to the real shape wins."""
    base, times = (n/4, 1) if n > 12000 else (n, 0); aim, best = base*(1.08 if times else 1), None; rings = holes(src.data)
    for seed in range(1, rounds+1):
        o = src.copy(); o.data = src.data.copy(); bpy.context.scene.collection.objects.link(o); active(o)
        try: bpy.ops.object.quadriflow_remesh(use_mesh_symmetry=False, use_preserve_sharp=False, use_preserve_boundary=False, smooth_normals=False, mode='FACES', target_faces=max(4, int(aim)), seed=seed); k = len(o.data.polygons)
        except RuntimeError: k = 0
        if k: tidy(o.data); k = len(o.data.polygons); off = abs(k-base)/base+(.5 if k > base*1.08 else 0)+(.3 if bad_edges(o.data) else 0); g = gap(o.data, pts, 100); off += min(1, g/12)+(.3 if rings is not None and holes(o.data) != rings else 0)
        if k and (best is None or off < best[0]):
            if best: bpy.data.objects.remove(best[1])
            best = (off, o)
        else: bpy.data.objects.remove(o)
        if best and best[0] < (.05+GOOD/12 if n < 12000 else .35): break
        aim *= min(2, max(.5, base*.99/k)) if k else 1.6
    if not best: return None
    o = best[1]
    if times: active(o); m = o.modifiers.new('S', 'SUBSURF'); m.levels = 1; m.subdivision_type = 'CATMULL_CLARK'; bpy.ops.object.modifier_apply(modifier='S')
    me = o.data; bpy.data.objects.remove(o); return me


def gap(me, hi_co, size):
    """How far the detailed surface is from the light one: 99 of 100 points are closer than this share of the size."""
    t = BVHTree.FromPolygons([v.co[:] for v in me.vertices], [p.vertices[:] for p in me.polygons]); return round(100*float(np.percentile([t.find_nearest(Vector(p))[3] for p in hi_co], 99))/size, 2)


def grid(n): return 110 if n <= 1500 else 200 if n <= 12000 else 300


def advise():
    """Try three light versions of the real shape and find how many quads it needs to keep its outline."""
    W['clear'](); z = np.load(W['path']('shape.npz')); v = z['v']*100/np.ptp(z['v'], 0).max(); src = build('S', v, z['f']); solid(src, .65); hi = build('H', v, z['f']); pts = v[::max(1, len(v)//6000)]; tries = []
    for n in (700, 1800, 4500):
        me = remesh(src, n, pts, 1)
        if me:
            settle(me, hi, 100, .05); g = gap(me, pts, 100)
            if holes(src.data) is not None and holes(me) != holes(src.data): g = max(g, GOOD+1)  # a broken handle is small but everyone sees it
            tries.append((len(me.polygons), g))
        if len(tries) > 1 and tries[-1][1] > tries[-2][1]: tries.pop()  # one unlucky run does not mean that more quads are worse
        if tries and tries[-1][1] <= GOOD: break
    if not tries: return dict(recommend=None, tries=[])
    for (a, x), (b, y) in zip(tries, tries[1:]):
        if y <= GOOD < x: r = math.exp(math.log(a)+(math.log(b)-math.log(a))*(math.log(x)-math.log(GOOD))/(math.log(x)-math.log(y))); break
    else: r = tries[0][0] if tries[0][1] <= GOOD else min(12000, tries[-1][0]*(tries[-1][1]/GOOD))
    k = 10**max(1, int(math.log10(r))-1); return dict(recommend=int(math.ceil(r/k)*k), tries=tries)


def mesh():
    A = W['A']; budget = A['tri_budget']; W['clear'](); hi, z = high(); size = max(hi.dimensions); big = 100/size  # the mesh tools reject very short edges, so it works on an enlarged copy
    low = build('SM_A3PS', z['v']*float(W['SPEC'].get('size', 1))*big, z['f']); solid(low, size*big/(grid(A['quads']) if A.get('quads') else 380)); flat = False
    sz = float(W['SPEC'].get('size', 1))
    if A.get('quads'):
        me = remesh(low, A['quads'], z['v'][::max(1, len(z['v'])//5000)]*sz*big) if A['quads'] > 40 else None
        if me is None: flat = A['quads'] <= 200; me = box(z['v']*float(W['SPEC'].get('size', 1))*big, A['quads']) if flat else None
        if me is None: raise RuntimeError('ลดจำนวน Quad ตามที่เลือกไม่สำเร็จ')
        low.data = me
    else:
        reduce(low, budget)
    low.data.transform(Matrix.Scale(1/big, 4)); low.data.update()
    bm = bmesh.new(); bm.from_mesh(low.data); bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary and not flat], sides=0)
    for f in [f for f in bm.faces if len(f.verts) == 4 and not flat]:  # a quad whose diagonal is already an edge elsewhere is cut the other way
        v = f.verts[:]; x = [bm.edges.get((v[i], v[i+2])) for i in (0, 1)]
        if any(x): i = 1 if x[0] else 0; bmesh.utils.face_split(f, v[i], v[i+2])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(low.data); bm.free()
    if not flat: settle(low.data, hi, size, .05 if A.get('quads') and A['quads'] < 3000 else .02)
    low['gap'] = gap(low.data, z['v'][::max(1, len(z['v'])//8000)]*sz, size); low['box'] = flat
    me = low.data; V = np.empty(len(me.vertices)*3, np.float32); me.vertices.foreach_get('co', V); V = V.reshape(-1, 3); V[:, 2] -= V[:, 2].min(); me.vertices.foreach_set('co', V.ravel()); me.polygons.foreach_set('use_smooth', [not flat]*len(me.polygons))
    col = z['col']*(1-z['w'][:, None])+sample(z)*z['w'][:, None]; step = max(1, len(z['v'])//150000); src = z['v'][::step]*float(W['SPEC'].get('size', 1)); kd = KDTree(len(src))
    for i, p in enumerate(src): kd.insert(p, i)
    kd.balance(); pick = np.array([kd.find(p)[1] for p in V])*step; C = srgb(col[pick]); vi = np.empty(len(me.loops), int); me.loops.foreach_get('vertex_index', vi)
    ca = me.color_attributes.new('Col', 'FLOAT_COLOR', 'CORNER'); ca.data.foreach_set('color', np.hstack([C[vi], np.ones((len(vi), 1))]).astype(np.float32).ravel()); me.color_attributes.active_color = ca
    mid = np.empty(len(me.polygons)*3, np.float32); me.polygons.foreach_get('center', mid); mid = mid.reshape(-1, 3); c = (V.min(0)+V.max(0))/2; me.attributes.new('part', 'INT', 'FACE').data.foreach_set('value', ((mid > c)@np.array([1, 2, 4])).astype(np.int32)); me.attributes.new('side', 'INT', 'FACE')
    me.materials.clear(); m = bpy.data.materials.new('M_surface'); me.materials.append(m); m['role'] = 'surface'; m['label'] = 'ผิวตามภาพ'; m['colors'] = json.dumps(main_colours(col[pick])); m['roughness'] = ROUGH; m['metallic'] = 0.0; m['specular'] = SPEC
    low['parts'] = json.dumps([dict(name='Body', bones=[], seam='x', ring=0, tube=False, nv=len(me.vertices))]); low['joints'] = '{}'; open_edges = bad_edges(me)
    bpy.data.objects.remove(hi); W['final_materials'](me); active(low); W['export_glb'](textured=False); W['save'](); n = W['tri_count'](me)
    return dict(tris=n, budget=budget, detail=1, method='box' if flat else 'quadriflow' if A.get('quads') else 'decimate', target_quads=A.get('quads'), gap_pct=low['gap'], open_edges=open_edges, parts=1, quads=sum(len(p.vertices) == 4 for p in me.polygons), faces=len(me.polygons), height_cm=round(low.dimensions.z*100, 1),
                materials=[dict(name=m.name, label=m['label'], colors=json.loads(m['colors']), roughness=ROUGH, metallic=0.0, specular=SPEC)])


def sample(z):
    im = bpy.data.images.load(W['path']('shape_ref.png')); w, h = im.size; a = np.empty(w*h*4, np.float32); im.pixels.foreach_get(a); a = a.reshape(h, w, 4); bpy.data.images.remove(im)
    return a[np.clip((z['uv'][:, 1]*h).astype(int), 0, h-1), np.clip((z['uv'][:, 0]*w).astype(int), 0, w-1), :3]


def main_colours(c, n=5):
    _, i, k = np.unique(np.round(c*5).astype(int), axis=0, return_inverse=True, return_counts=True); out = []
    for j in np.argsort(-k):
        x = c[i.ravel() == j].mean(0)
        if all(np.linalg.norm(x-o) > .2 for o in out): out.append(x)
        if len(out) == n: break
    return ['#%02x%02x%02x' % tuple(int(round(float(a)*255)) for a in x) for x in out]


def few(tris): return max(1, math.sqrt(3000/max(1, tris)))  # a small mesh has more border per face, whatever the layout


def join_small(me, per_k):
    """Join neighbouring UV pieces until few enough are left, then mark the remaining borders as seams."""
    bm = bmesh.new(); bm.from_mesh(me); lay = bm.loops.layers.uv[0]; bm.faces.ensure_lookup_table(); n = len(bm.faces); par = list(range(n)); pairs = []
    def find(i):
        while par[i] != i: par[i] = par[par[i]]; i = par[i]
        return i
    for e in bm.edges:
        e.seam = False
        if len(e.link_loops) != 2: continue
        a, b = e.link_loops; same = (a[lay].uv-b.link_loop_next[lay].uv).length < 1e-5 and (a.link_loop_next[lay].uv-b[lay].uv).length < 1e-5; pairs.append((a.face.index, b.face.index, e.calc_length(), e))
        if same: par[find(a.face.index)] = find(b.face.index)
    area, border = {}, {}
    for f in bm.faces: r = find(f.index); area[r] = area.get(r, 0)+f.calc_area()
    for a, b, l, _ in pairs:
        a, b = find(a), find(b)
        if a != b: border.setdefault(a, {}); border.setdefault(b, {}); border[a][b] = border[a].get(b, 0)+l; border[b][a] = border[b].get(a, 0)+l
    import heapq
    # Cheapest join first: the one that adds the least bending, so a piece stays flat enough to unfold without stretching
    turn = {k: Vector((0, 0, 0)) for k in area}
    for f in bm.faces: turn[find(f.index)] += f.normal*f.calc_area()
    bend = lambda k: area[k]-turn[k].length
    def cost(a, b): return (max(0, area[a]+area[b]-(turn[a]+turn[b]).length-bend(a)-bend(b))+1e-7*size)/border[a][b]
    size = sum(area.values()); goal = max(6, int(per_k*few(sum(len(f.verts)-2 for f in bm.faces))*sum(len(f.verts)-2 for f in bm.faces)/1000)); age = dict.fromkeys(area, 0); heap = [(cost(a, b), a, b, 0, 0) for a in border for b in border[a] if a < b]; heapq.heapify(heap)
    while heap and len(area) > goal:
        _, k, to, i, j = heapq.heappop(heap)
        if k not in area or to not in area or (age[k], age[to]) != (i, j): continue
        par[k] = to; area[to] += area.pop(k); turn[to] += turn.pop(k); age[to] += 1
        for o, l in border.pop(k).items():
            border[o].pop(k, None)
            if o != to: border[o][to] = border[o].get(to, 0)+l; border[to][o] = border[to].get(o, 0)+l
        for o in border[to]: heapq.heappush(heap, (cost(to, o), to, o, age[to], age[o]))
    for a, b, _, e in pairs: e.seam = find(a) != find(b)
    bm.to_mesh(me); bm.free(); return len(area)


def uv():
    from measure import measure
    A = W['A']; ob = W['load'](); me = ob.data; attempt = A.get('attempt', 1); res = A['texture_res']; tries = []
    def lay(angle, per_k, method):
        while me.uv_layers: me.uv_layers.remove(me.uv_layers[0])
        me.uv_layers.new(name='UVMap'); active(ob); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.smart_project(angle_limit=np.radians(angle), island_margin=0, area_weight=0); bpy.ops.object.mode_set(mode='OBJECT')
        n = join_small(me, per_k); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.unwrap(method=method, fill_holes=True, margin=.001); bpy.ops.uv.select_all(action='SELECT'); bpy.ops.uv.average_islands_scale(); bpy.ops.object.mode_set(mode='OBJECT'); return n
    LIM = dict(uv_stretch=.15, texel_density_cv=.25, islands_per_1k_tris=8, seam_ratio=.15); k = few(W['tri_count'](me)); LIM['islands_per_1k_tris'] = max(8*k, 8000/W['tri_count'](me)); LIM['seam_ratio'] = min(1, .15*k); margin = .0006 if 'uv_coverage' in A.get('fix', []) else .0012
    # Few large pieces waste less of the sheet; deep shapes such as hair need more pieces
    AB, MS = 'ANGLE_BASED', 'MINIMUM_STRETCH'; plans = (((40, 2.5, AB), (40, 4, AB), (40, 6, AB)), ((40, 5, AB), (40, 7, AB), (40, 7, MS)), ((60, 3, AB), (30, 6.5, AB), (30, 6.5, MS)))[min(attempt, 3)-1]
    for a, k, way in plans:
        n = lay(a, k, way); f = measure(me, res, 64)[0]; tries.append(dict(angle=a, way=way, islands=n, worst=round(max(f[x]/l for x, l in LIM.items()), 2), **{x: f[x] for x in LIM}))
        if tries[-1]['worst'] < .75: break
    best = min(range(len(tries)), key=lambda i: tries[i]['worst'])
    if best != len(tries)-1: lay(*plans[best])
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.select_all(action='SELECT'); bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method='FRACTION', margin=margin, shape_method='CONCAVE'); bpy.ops.object.mode_set(mode='OBJECT')
    if A.get('fault') == 'overlap':  # operator QA test: stack real pieces on top of each other
        n = len(me.loops); U = np.empty(n*2); me.uv_layers[0].data.foreach_get('uv', U); U = U.reshape(-1, 2); lp = np.repeat(W['get_attr'](me, 'part'), [p.loop_total for p in me.polygons]); ids = np.argsort(-np.bincount(lp))[:4]; target = U[lp == ids[0]].mean(0)
        for i in ids[1:]: U[lp == i] = target+(U[lp == i]-U[lp == i].mean(0))*.9
        me.uv_layers[0].data.foreach_set('uv', np.clip(U, .002, .998).ravel())
    t = time.time(); bake(ob, res); bt = time.time()-t; W['final_materials'](me, True); active(ob); W['export_glb'](); W['save']()
    return dict(method='%s %d°' % (tries[best]['way'], tries[best]['angle']), margin=margin, halves=0, extra_cuts=[], bake_seconds=round(bt, 1), texture_res=res, maps=list(W['MAPS']), tries=tries)


def bake(low, res):
    """Copy colour and fine relief from the detailed shape to the light mesh, then the usual shading sheets."""
    me = low.data; hi, _ = high(); size = max(low.dimensions); sc = bpy.context.scene; sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; far = .6 if low.get('box') else 1.5*low.get('gap', 0)/100
    z = min(v.co.z for v in hi.data.vertices); hi.location.z = -z; bpy.context.view_layer.update()
    def base(m, nt, o):  # plain colour of each point, kept wherever the detailed bake finds no surface
        N, L = nt.nodes, nt.links; a = N.new('ShaderNodeAttribute'); a.attribute_name = 'Col'; e = N.new('ShaderNodeEmission'); L.new(a.outputs['Color'], e.inputs[0]); L.new(e.outputs[0], o.inputs[0])
    def sheet(name, kind, data, samples):
        if kind == 'EMIT': active(low); img = W['bake'](me, name, res, 'EMIT', 1, base, False)
        else:
            old = bpy.data.images.get(name)
            if old: bpy.data.images.remove(old)
            img = bpy.data.images.new(name, res, res, is_data=data); img.generated_color = (.5, .5, 1, 1)
        nt, o = W['fresh'](me.materials[0]); b = nt.nodes.new('ShaderNodeBsdfPrincipled'); nt.links.new(b.outputs[0], o.inputs[0]); t = nt.nodes.new('ShaderNodeTexImage'); t.image = img; nt.nodes.active = t; t.select = True; sc.cycles.samples = samples
        painted(hi.data.materials[0], True); active(low, hi); 
        for d in ([far] if far > .007 else [])+([] if low.get('box') else [.007]):  # long rays reach a surface that a light mesh left behind, then short ones correct everything near
            bpy.ops.object.bake(type=kind, use_selected_to_active=True, cage_extrusion=(.02 if low.get('box') else d)*size, max_ray_distance=d*1.86*size, margin=8, use_clear=False)
        if kind == 'NORMAL':  # a normal that points into the model shades black
            P = W['pixels'](img); n = P[:, :3]*2-1; n[n[:, 2] < .05] = (0, 0, 1); n[:, 2] = np.maximum(n[:, 2], .3); n /= np.linalg.norm(n, axis=1)[:, None]; P[:, :3] = n*.5+.5; img.pixels.foreach_set(P.ravel()); img.update()
        return W['store'](img)
    sheet('T_BaseColor', 'EMIT', False, 4); sheet('T_Normal', 'NORMAL', True, 4); bpy.data.objects.remove(hi); active(low)
    def orm(m, nt, o):
        N, L = nt.nodes, nt.links; ao = N.new('ShaderNodeAmbientOcclusion'); ao.samples = 12; ao.inputs['Distance'].default_value = .14*size; c = N.new('ShaderNodeCombineColor'); c.inputs[1].default_value = ROUGH; c.inputs[2].default_value = 0; L.new(ao.outputs['AO'], c.inputs[0]); e = N.new('ShaderNodeEmission'); L.new(c.outputs[0], e.inputs[0]); L.new(e.outputs[0], o.inputs[0])
    o = W['store'](W['bake'](me, 'T_ORM', res, 'EMIT', 12, orm)); P = W['pixels'](o); g = W['grey']; g('T_Occlusion', res, P[:, 0]); g('T_Roughness', res, np.full(len(P), ROUGH, np.float32)); g('T_Metallic', res, np.zeros(len(P), np.float32)); g('T_Specular', res, SPEC*(.35+.65*P[:, 0]))


STEPS = dict(concept=concept, mesh=mesh, uv=uv)
