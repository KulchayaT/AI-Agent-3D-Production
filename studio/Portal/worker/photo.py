"""Blender steps for a model shaped from the customer's picture (shape.py made shape.npz).
Same step names, files and results as the kit-built models, so QA, export and the website work unchanged."""
import bpy, bmesh, json, math, os, time
import numpy as np
from mathutils import Matrix, Vector
from mathutils.kdtree import KDTree
from mathutils.bvhtree import BVHTree
import topo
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
    me.attributes.new('seen', 'FLOAT', 'POINT').data.foreach_set('value', z['w'])
    for k in range(len(z['names'])):  # one set of picture coordinates per view, and how much of the colour comes from it
        me.attributes.new('view%d' % k, 'FLOAT_VECTOR', 'POINT').data.foreach_set('vector', np.hstack([z['uvs'][:, k], np.zeros((n, 1), np.float32)]).ravel()); me.attributes.new('mix%d' % k, 'FLOAT', 'POINT').data.foreach_set('value', z['mix'][:, k])
    ob['views'] = ','.join(z['names'])
    m = bpy.data.materials.new('High'); me.materials.append(m); return ob, z


def srgb(c): c = np.clip(c, 0, 1); return np.where(c <= .04045, c/12.92, ((c+.055)/1.055)**2.4).astype(np.float32)


def painted(m, to_emission):
    nt, o = W['fresh'](m); N, L = nt.nodes, nt.links; at = lambda n: (lambda a: (setattr(a, 'attribute_name', n), a)[1])(N.new('ShaderNodeAttribute')); total = None
    for k, name in enumerate(bpy.data.objects['High']['views'].split(',')):
        f = 'paint_%s.png' % name; t = N.new('ShaderNodeTexImage'); t.image = bpy.data.images.get(f) or bpy.data.images.load(W['path'](f)); t.extension = 'EXTEND'; t.interpolation = 'Cubic'; L.new(at('view%d' % k).outputs['Vector'], t.inputs[0])
        x = N.new('ShaderNodeVectorMath'); x.operation = 'SCALE'; L.new(t.outputs[0], x.inputs[0]); L.new(at('mix%d' % k).outputs['Fac'], x.inputs['Scale'])
        if total: y = N.new('ShaderNodeVectorMath'); y.operation = 'ADD'; L.new(total.outputs[0], y.inputs[0]); L.new(x.outputs[0], y.inputs[1]); x = y
        total = x
    x = N.new('ShaderNodeMix'); x.data_type = 'RGBA'; L.new(at('seen').outputs['Fac'], x.inputs[0]); L.new(at('Col').outputs['Color'], x.inputs[6]); L.new(total.outputs[0], x.inputs[7]); s = N.new('ShaderNodeEmission' if to_emission else 'ShaderNodeBsdfPrincipled'); L.new(x.outputs[2], s.inputs[0])
    if not to_emission: s.inputs['Roughness'].default_value = ROUGH; s.inputs['Specular IOR Level'].default_value = SPEC
    L.new(s.outputs[0], o.inputs[0])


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


def clean(me):
    """The quad tool refuses a skin that touches itself in a point or along an edge. Cut those spots out and close them again."""
    bm = bmesh.new(); bm.from_mesh(me); log = []
    for k in range(12):
        bad = [v for v in bm.verts if not v.is_manifold]; log.append(len(bad))
        if not bad: break
        if k > 3: bad = list({w for v in bad for e in v.link_edges for w in e.verts})  # still touching: cut a little wider
        bmesh.ops.delete(bm, geom=bad, context='VERTS'); bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary], sides=0); bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    for _ in range(8):  # it also refuses edges of almost no length: pull their ends toward the other neighbours
        short = [e for e in bm.edges if e.calc_length() < .002]; log.append(-len(short))
        if not short: break
        for e in short:
            for v in e.verts: o = [x.other_vert(v).co for x in v.link_edges if x is not e]; v.co = v.co.lerp(sum(o, Vector())/len(o), .3)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(me); bm.free(); print('touching points, then short edges', log); return log[-1] == 0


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


def reduce(low, most):
    """Collapse edges until no more than the chosen number of triangles is left. Thin parts such as glasses survive best this way."""
    active(low); src, aim = low.data, most
    for _ in range(6):
        low.data = src.copy(); md = low.modifiers.new('D', 'DECIMATE'); md.ratio = min(1, aim/W['tri_count'](src)); md.use_collapse_triangulate = True; bpy.ops.object.modifier_apply(modifier='D'); tidy(low.data); n = W['tri_count'](low.data)
        if n <= most: return
        aim *= most/n*.995
    raise RuntimeError('ลดจำนวนสามเหลี่ยมตามที่เลือกไม่สำเร็จ')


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
    base, times = (n/4, 1) if n > 60000 else (n, 0); aim, best = base*.97, None; rings = holes(src.data)
    for seed in range(1, rounds+1):
        o = src.copy(); o.data = src.data.copy(); bpy.context.scene.collection.objects.link(o); active(o)
        try: bpy.ops.object.quadriflow_remesh(use_mesh_symmetry=False, use_preserve_sharp=False, use_preserve_boundary=False, smooth_normals=False, mode='FACES', target_faces=max(4, int(aim)), seed=seed); k = len(o.data.polygons)
        except RuntimeError: k = 0
        if k: tidy(o.data); k = len(o.data.polygons); k = W['tri_count'](o.data)/2; off = abs(k-base)/base+(9 if k > base else 0)+(.3 if bad_edges(o.data) else 0); g = gap(o.data, pts, 100); off += min(1, g/12)+(.3 if rings is not None and holes(o.data) != rings else 0)+.2*max(0, 1-topo.flow([p.vertices[:] for p in o.data.polygons])['rows']/20)  # rows that break up every few quads lose to ones that run on, as QuadGPT's reward prefers
        if k and (best is None or off < best[0]):
            if best: bpy.data.objects.remove(best[1])
            best = (off, o)
        else: bpy.data.objects.remove(o)
        if best and best[0] < (.06+min(.12, GOOD/12) if n < 12000 else .35): break
        aim *= min(2, max(.5, base*.98/k)) if k else 1.6
    if not best or best[0] > 9: return None
    o = best[1]
    if times: active(o); m = o.modifiers.new('S', 'SUBSURF'); m.levels = 1; m.subdivision_type = 'CATMULL_CLARK'; bpy.ops.object.modifier_apply(modifier='S')
    me = o.data; bpy.data.objects.remove(o); return me


def gap(me, hi_co, size):
    """How far the detailed surface is from the light one: 99 of 100 points are closer than this share of the size."""
    t = BVHTree.FromPolygons([v.co[:] for v in me.vertices], [p.vertices[:] for p in me.polygons]); return round(100*float(np.percentile([t.find_nearest(Vector(p))[3] for p in hi_co], 99))/size, 2)


def join(me):
    """Pairs of triangles become quads where the quad is well shaped (QuadGPT, Appendix A.1). Points do not move, so the shape and the count stay."""
    V = np.empty(len(me.vertices)*3); me.vertices.foreach_get('co', V); V = V.reshape(-1, 3); F = np.array([p.vertices[:] for p in me.polygons]); a, b, Q, w = topo.pairs(V, F); take = topo.pick(a, b, w, len(F))
    bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table(); cut = [bm.edges.get((bm.verts[int(q[0])], bm.verts[int(q[2])])) for q in Q[take]]
    bmesh.ops.dissolve_edges(bm, edges=[e for e in cut if e], use_verts=False); bm.to_mesh(me); bm.free(); print('joined', int(take.sum()), 'quads of', len(F), 'triangles')


def grid(n): return 110 if n <= 1500 else 220 if n <= 4000 else 380


def mesh():
    """A['max_tris'] is a hard limit in both modes. Two triangles make one quad, so quad mode has half as many faces."""
    A = W['A']; budget = A['max_tris']; quads = budget//2 if A['topology'] == 'quad' else 0; W['clear'](); hi, z = high(); size = max(hi.dimensions); big = 100/size  # the mesh tools reject very short edges, so it works on an enlarged copy
    low = build('SM_A3PS', z['v']*float(W['SPEC'].get('size', 1))*big, z['f']); flat = joined = False; cell = size*big/(grid(quads) if quads else 460); src = low.data.copy()
    for k in (1, .96, .92, 1.05, .88, .84, 1.1):  # the quad tool refuses a skin that touches itself in a point, so try a slightly different cell size
        low.data = src.copy(); solid(low, cell*k)
        if not quads or clean(low.data): break
    sz = float(W['SPEC'].get('size', 1))
    flat = budget <= 80
    if flat:
        low.data = box(z['v']*sz*big, budget//2)
        if not quads: bm = bmesh.new(); bm.from_mesh(low.data); bmesh.ops.triangulate(bm, faces=bm.faces); bm.to_mesh(low.data); bm.free()
    elif quads:
        me = None if A.get('force_join') else remesh(low, quads, z['v'][::max(1, len(z['v'])//5000)]*sz*big)
        if me is None: joined = True; low.data = src.copy(); solid(low, size*big/460); reduce(low, budget); join(low.data)  # QuadriFlow fails on some tangled shapes: keep the triangle shape and pair its triangles instead
        else: low.data = me
    else: reduce(low, budget)
    low.data.transform(Matrix.Scale(1/big, 4)); low.data.update()
    bm = bmesh.new(); bm.from_mesh(low.data); bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary and not flat], sides=0)
    for f in [f for f in bm.faces if len(f.verts) == 4 and not flat]:  # a quad whose diagonal is already an edge elsewhere is cut the other way
        v = f.verts[:]; x = [bm.edges.get((v[i], v[i+2])) for i in (0, 1)]
        if any(x): i = 1 if x[0] else 0; bmesh.utils.face_split(f, v[i], v[i+2])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(low.data); bm.free()
    if not flat: settle(low.data, hi, size, .05 if budget < 6000 else .02)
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
    if n > budget: raise RuntimeError('Mesh เกิน Max ที่ลูกค้าเลือก')
    return dict(tris=n, budget=budget, detail=1, method='box' if flat else 'joined' if joined else 'quadriflow' if quads else 'decimate', topology=A['topology'], max_tris=budget, gap_pct=low['gap'], open_edges=open_edges, parts=1, quads=sum(len(p.vertices) == 4 for p in me.polygons), faces=len(me.polygons), height_cm=round(low.dimensions.z*100, 1),
                materials=[dict(name=m.name, label=m['label'], colors=json.loads(m['colors']), roughness=ROUGH, metallic=0.0, specular=SPEC)])


def sample(z):
    """The picture colour of every point of the detailed shape."""
    out = np.zeros((len(z['v']), 3), np.float32)
    for k, name in enumerate(z['names']):
        im = bpy.data.images.load(W['path']('paint_%s.png' % name)); w, h = im.size; a = np.empty(w*h*4, np.float32); im.pixels.foreach_get(a); a = a.reshape(h, w, 4); bpy.data.images.remove(im)
        out += a[np.clip((z['uvs'][:, k, 1]*h).astype(int), 0, h-1), np.clip((z['uvs'][:, k, 0]*w).astype(int), 0, w-1), :3]*z['mix'][:, k:k+1]
    return out


def main_colours(c, n=5):
    _, i, k = np.unique(np.round(c*5).astype(int), axis=0, return_inverse=True, return_counts=True); out = []
    for j in np.argsort(-k):
        x = c[i.ravel() == j].mean(0)
        if all(np.linalg.norm(x-o) > .2 for o in out): out.append(x)
        if len(out) == n: break
    return ['#%02x%02x%02x' % tuple(int(round(float(a)*255)) for a in x) for x in out]


def few(tris): return max(1, math.sqrt(25000/max(1, tris)))  # a small mesh has more border per face, whatever the layout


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


def density(me):
    """Texture detail of every face compared with the average, and which UV piece it belongs to (pieces end at seams)."""
    bm = bmesh.new(); bm.from_mesh(me); lay = bm.loops.layers.uv[0]; bm.faces.ensure_lookup_table(); n = len(bm.faces); piece = np.full(n, -1); ua, wa = np.zeros(n), np.zeros(n); k = 0
    for f in bm.faces:
        q = [l[lay].uv for l in f.loops]; ua[f.index] = abs(sum(q[i].x*q[i-1].y-q[i-1].x*q[i].y for i in range(len(q))))/2; wa[f.index] = f.calc_area()
        if piece[f.index] >= 0: continue
        stack = [f]; piece[f.index] = k
        while stack:
            for e in stack.pop().edges:
                if e.seam: continue
                for g in e.link_faces:
                    if piece[g.index] < 0: piece[g.index] = k; stack.append(g)
        k += 1
    bm.free(); return np.sqrt(ua/np.maximum(wa, 1e-14)/max(1e-14, ua.sum()/wa.sum())), piece, wa


def doubled(me):
    """Faces that lie on top of others on the texture sheet. They would carry each other's colours."""
    bpy.context.scene.tool_settings.use_uv_select_sync = False; bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.select_all(action='DESELECT'); bpy.ops.uv.select_overlap(); bm = bmesh.from_edit_mesh(me); out = np.array([f.uv_select for f in bm.faces]); bpy.ops.object.mode_set(mode='OBJECT'); return out


def relax(me):
    """Unfold pieces that fold over themselves once more with the slower method, which hardly ever folds."""
    two = doubled(me)
    if not two.any(): return
    piece = density(me)[1]; me.polygons.foreach_set('select', np.isin(piece, np.unique(piece[two]))); me.update(); bpy.context.scene.tool_settings.mesh_select_mode = (False, False, True)
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.uv.select_all(action='SELECT'); bpy.ops.uv.unwrap(method='MINIMUM_STRETCH', fill_holes=True, margin=.001); bpy.ops.object.mode_set(mode='OBJECT')


def split_squeezed(me, low=.55):
    """Cut every piece that unfolds badly, or over itself, in two across its longest side, so eyes and other small hollows keep their detail."""
    r, piece, wa = density(me); two = doubled(me); bad = [k for k in np.unique(piece) if (wa*(r < low))[piece == k].sum() > .06*wa[piece == k].sum()]
    if not bad and not two.any(): return 0
    C = np.array([p.center[:] for p in me.polygons]); side = np.zeros(len(piece), bool)
    for k in bad: i = np.where(piece == k)[0]; c = C[i]-C[i].mean(0); d = c @ np.linalg.eigh(c.T @ c)[1][:, -1]; side[i] = d > np.median(d)
    for k in np.unique(piece[two]):  # a fold: only the faces that lie double come off, unless that is most of the piece
        if k in bad: continue
        i = piece == k; n = (i & two).sum()
        if n < .4*i.sum(): side[i & two] = True
        elif i.sum() > 1: i = np.where(i)[0]; c = C[i]-C[i].mean(0); d = c @ np.linalg.eigh(c.T @ c)[1][:, -1]; side[i] = d > np.median(d)
    bm = bmesh.new(); bm.from_mesh(me)
    for e in bm.edges:
        f = [x.index for x in e.link_faces]
        if len(f) == 2 and piece[f[0]] == piece[f[1]] and side[f[0]] != side[f[1]]: e.seam = True
    bm.to_mesh(me); bm.free(); return len(bad)+int(two.any())


def uv():
    from measure import measure
    A = W['A']; ob = W['load'](); me = ob.data; attempt = A.get('attempt', 1); res = A['texture_res']; tries, kept = [], []
    def lay(angle, per_k, method):
        while me.uv_layers: me.uv_layers.remove(me.uv_layers[0])
        me.uv_layers.new(name='UVMap'); active(ob); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.smart_project(angle_limit=np.radians(angle), island_margin=0, area_weight=0); bpy.ops.object.mode_set(mode='OBJECT')
        join_small(me, per_k)
        for turn in range(9):
            bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.unwrap(method=method, fill_holes=True, margin=.001); bpy.ops.object.mode_set(mode='OBJECT'); relax(me); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.select_all(action='SELECT'); bpy.ops.uv.average_islands_scale(); bpy.ops.uv.pack_islands(rotate=False, scale=True, margin_method='FRACTION', margin=.001, shape_method='AABB'); bpy.ops.object.mode_set(mode='OBJECT')
            if turn == 8 or not split_squeezed(me): break
        r, piece, wa = density(me); return int(piece.max())+1, round(float((wa*(r < .5)).sum()/wa.sum()*100), 2)
    LIM = dict(uv_overlap_pct=.1, uv_stretch=.15, texel_density_cv=.25, islands_per_1k_tris=8, seam_ratio=.15); k = max(1, math.sqrt(40000/W['tri_count'](me))); LIM['islands_per_1k_tris'] = max(8*k**1.5, 8000/W['tri_count'](me)); LIM['seam_ratio'] = min(1, .15*k); margin = .0006 if 'uv_coverage' in A.get('fix', []) else .0012
    # Few large pieces waste less of the sheet; deep shapes such as hair need more pieces
    AB, MS = 'ANGLE_BASED', 'MINIMUM_STRETCH'; plans = (((40, 3, AB), (40, 2, AB), (40, 5, AB)), ((40, 1.5, AB), (40, 4, AB), (40, 7, MS)), ((60, 3, AB), (30, 6.5, AB), (30, 6.5, MS)))[min(attempt, 3)-1]
    for a, k, way in plans:
        n, squeezed = lay(a, k, way); f = measure(me, res, 64)[0]; tries.append(dict(angle=a, way=way, islands=n, squeezed_pct=squeezed, worst=round(max([squeezed/1.5]+[f[x]/l for x, l in LIM.items()]), 2), **{x: f[x] for x in LIM}))
        U = np.empty(len(me.loops)*2); me.uv_layers[0].data.foreach_get('uv', U); kept.append(U)
        if tries[-1]['worst'] < .95: break
    best = min(range(len(tries)), key=lambda i: tries[i]['worst']); me.uv_layers[0].data.foreach_set('uv', kept[best])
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
        for d in ([far] if far > .007 else [])+([] if low.get('box') else [.007, .0025]):  # long rays reach a surface that a light mesh left behind, then short ones correct everything near, and very short ones keep thin parts such as glasses apart from what is behind them
            bpy.ops.object.bake(type=kind, use_selected_to_active=True, cage_extrusion=(.02 if low.get('box') else d)*size, max_ray_distance=d*1.86*size, margin=8, use_clear=False)
        if kind == 'NORMAL':  # a normal that points into the model shades black
            P = W['pixels'](img); n = P[:, :3]*2-1; n[n[:, 2] < .05] = (0, 0, 1); n[:, 2] = np.maximum(n[:, 2], .3); n /= np.linalg.norm(n, axis=1)[:, None]; P[:, :3] = n*.5+.5; img.pixels.foreach_set(P.ravel()); img.update()
        return W['store'](img)
    sheet('T_BaseColor', 'EMIT', False, 4); sheet('T_Normal', 'NORMAL', True, 4); bpy.data.objects.remove(hi); active(low)
    def orm(m, nt, o):
        N, L = nt.nodes, nt.links; ao = N.new('ShaderNodeAmbientOcclusion'); ao.samples = 12; ao.inputs['Distance'].default_value = .14*size; c = N.new('ShaderNodeCombineColor'); c.inputs[1].default_value = ROUGH; c.inputs[2].default_value = 0; L.new(ao.outputs['AO'], c.inputs[0]); e = N.new('ShaderNodeEmission'); L.new(c.outputs[0], e.inputs[0]); L.new(e.outputs[0], o.inputs[0])
    o = W['store'](W['bake'](me, 'T_ORM', res, 'EMIT', 12, orm)); P = W['pixels'](o); g = W['grey']; g('T_Occlusion', res, P[:, 0]); g('T_Roughness', res, np.full(len(P), ROUGH, np.float32)); g('T_Metallic', res, np.zeros(len(P), np.float32)); g('T_Specular', res, SPEC*(.35+.65*P[:, 0]))


def reference():
    """Compare the views cut from the customer's picture. They are the customer's own pixels, so a difference is reported and never repaired."""
    box = {}
    for x in ('front', 'side', 'back'):
        f = W['path']('view_%s.png' % x)
        if not os.path.exists(f): continue
        im = bpy.data.images.load(f); w, h = im.size; a = np.empty(w*h*4, np.float32); im.pixels.foreach_get(a); m = a.reshape(h, w, 4)[:, :, 3] > .5; ys, xs = np.where(m); m = m[ys.min():ys.max()+1, xs.min():xs.max()+1]; box[x] = m
    def fit(m, n=400): y = (np.arange(n)*m.shape[0]/n).astype(int); k = max(1, round(m.shape[1]*n/m.shape[0])); r = m[y][:, (np.arange(k)*m.shape[1]/k).astype(int)]; out = np.zeros((n, 3*n), bool); k = min(k, 3*n); l = (3*n-k)//2; out[:, l:l+k] = r[:, :k]; return out
    match = None
    if 'back' in box: a, b = fit(box['front']), fit(box['back'])[:, ::-1]; match = round(float((a & b).sum()/max(1, (a | b).sum()))*100, 1)
    return dict(views=[dict(view=k, height=m.shape[0], width=m.shape[1]) for k, m in box.items()], front_back_match_pct=match, ok='front' in box)


STEPS = dict(mesh=mesh, uv=uv, reference=reference)
