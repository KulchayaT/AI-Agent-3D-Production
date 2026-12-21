"""A3PS Blender worker. One process = one agent step.
   blender -b --factory-startup --python worker.py -- <args.json>
Reads and writes only inside the task folder named in args.json, prints one line: A3PS_RESULT {json}
"""
import zipfile, bpy, bmesh, json, math, os, sys, time, traceback
import numpy as np
from mathutils import Quaternion, Vector
from mathutils.bvhtree import BVHTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit import Kit, STYLES, ROLE_INFO, MOBILE, SPECULAR, RELIEF, lin, mix
from character import character
from props import prop
from measure import measure
import topo

A = json.load(open(sys.argv[sys.argv.index('--')+1], encoding='utf8'))
DIR, SPEC, STYLE = A['dir'], A.get('spec'), A.get('style', 'Chibi'); S = STYLES.get(STYLE, STYLES['Stylized'])
path = lambda n: os.path.join(DIR, n)


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; sc.unit_settings.system = 'METRIC'; sc.render.fps = 30
    return sc


def make_kit(detail):
    K = Kit(STYLE, detail)
    if SPEC['kind'] == 'prop': prop(K, SPEC)
    else: character(K, SPEC, 'T' if A.get('rig') in ('unity', 'mixamo') else 'A')
    return K


def drop_hidden_caps(parts):
    """End caps of limbs, sleeves and locks that sit inside another part are never seen. Removing them
    saves triangles and lets the tube unroll flat."""
    solid = [(p, BVHTree.FromPolygons(p['V'].tolist(), p['F']), p['V'].min(0), p['V'].max(0)) for p in parts if p.get('closed')]; ray = Vector((.31, .17, .935)).normalized()
    def inside(tree, v):
        n, o = 0, Vector(v)
        while n < 12:
            h = tree.ray_cast(o, ray)[0]
            if h is None: break
            n += 1; o = h+ray*1e-5
        return n % 2 == 1
    dropped = 0
    for p in parts:
        if not p.get('tube') or p['seam'] == 'box': continue
        for bit in (4, 8):
            cap = [i for i, s in enumerate(p['side']) if s & bit]; pts = p['V'][sorted({v for i in cap for v in p['F'][i]})]
            if len(cap) and any(q is not p and (pts > lo).all() and (pts < hi).all() and all(inside(tree, v) for v in pts) for q, tree, lo, hi in solid): p.setdefault('drop', set()).update(cap); dropped += 1
    for p in parts:
        if not p.get('drop'): continue
        keep = [i for i in range(len(p['F'])) if i not in p['drop']]; used = sorted({v for i in keep for v in p['F'][i]}); m = {o: n for n, o in enumerate(used)}
        p['F'] = [tuple(m[v] for v in p['F'][i]) for i in keep]; p['V'] = p['V'][used]; p['side'] = [p['side'][i] for i in keep]
        if p.get('t'): p['t'] = [p['t'][i] for i in keep]
    return dropped


def to_mesh(K):
    if A['platform'] == 'Mobile': K.parts = [p for p in K.parts if not p['name'].startswith(('Cheek', 'Button', 'Glint', 'Clasp'))]  # too small to see on a phone
    drop_hidden_caps(K.parts)
    role = lambda r: MOBILE.get(r, r) if A['platform'] == 'Mobile' else r
    V, F, part, side, col, mats, slots, colors, off = [], [], [], [], [], [], [], {}, 0
    for i, p in enumerate(K.parts):
        r = role(p['role'])
        if r not in slots: slots.append(r)
        V.append(p['V']); colors.setdefault(r, {}); colors[r][p['color']] = colors[r].get(p['color'], 0)+len(p['F'])
        for j, f in enumerate(p['F']):
            F.append(tuple(v+off for v in f)); part.append(i); side.append(p['side'][j] if p['side'] else 0); mats.append(slots.index(r)); c = p['color']
            if p.get('color2'): c = mix(c, p['color2'], min(1, max(0, (p['t'][j]-.45)/.4)))
            col.append(lin(c))
        if p.get('color2'): colors[r][p['color2']] = colors[r].get(p['color2'], 0)+len(p['F'])//3
        off += len(p['V'])
    V = np.vstack(V); V[:, 2] -= V[:, 2].min()
    me = bpy.data.meshes.new('A3PS_Asset'); me.from_pydata(V.tolist(), [], F); me.update()
    for n, v in (('part', part), ('side', side)): me.attributes.new(n, 'INT', 'FACE').data.foreach_set('value', v)
    ca = me.color_attributes.new('Col', 'FLOAT_COLOR', 'CORNER'); loops = np.repeat(np.array(col), [len(f) for f in F], 0)
    ca.data.foreach_set('color', np.hstack([loops, np.ones((len(loops), 1))]).ravel()); me.color_attributes.active_color = ca
    me.polygons.foreach_set('material_index', mats); me.polygons.foreach_set('use_smooth', [not S.get('flat')]*len(F))
    ob = bpy.data.objects.new('SM_A3PS', me); bpy.context.scene.collection.objects.link(ob)
    for r in slots:
        label, dr, metal = ROLE_INFO[r]; m = bpy.data.materials.new('M_'+r); top = sorted(colors[r].items(), key=lambda x: -x[1])[:5]
        m['role'] = r; m['label'] = label; m['colors'] = json.dumps([c for c, _ in top])
        m['roughness'] = round(min(1, max(.04, S['rough']+dr)), 2); m['metallic'] = 0.0 if S.get('toon') or S.get('lump') else float(metal)
        m['specular'] = round(min(1, SPECULAR.get(r, .5)*(.4 if S.get('toon') or S.get('lump') else 1.3 if S.get('dots') else 1)), 2); me.materials.append(m)
    ob['parts'] = json.dumps([dict(name=p['name'], bones=p['bones'], seam=p['seam'], ring=p.get('ring', 0), tube=p.get('tube', False), nv=len(p['V'])) for p in K.parts])
    ob['joints'] = json.dumps({k: [float(x) for x in v] for k, v in K.joints.items()})
    bpy.context.view_layer.objects.active = ob; ob.select_set(True)
    return ob


def get_attr(me, n):
    a = np.empty(len(me.polygons), int); me.attributes[n].data.foreach_get('value', a); return a


def tri_count(me): return int(sum(len(p.vertices)-2 for p in me.polygons))


# ---------------------------------------------------------------- shading
def surface(m, nt, shade=True):
    """Node graph that paints one material role in the chosen style. Returns the colour socket.
    shade=False leaves the soft contact shadow out, because it belongs in the Occlusion map."""
    N, L, r = nt.nodes, nt.links, m['role']; col = N.new('ShaderNodeVertexColor'); col.layer_name = 'Col'; out = col.outputs['Color']; co = N.new('ShaderNodeTexCoord')
    def noise(scale, detail=2, stretch=None):
        src = co.outputs['Object']
        if stretch:
            mp = N.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = stretch; L.new(src, mp.inputs['Vector']); src = mp.outputs[0]
        n = N.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = scale; n.inputs['Detail'].default_value = detail; L.new(src, n.inputs['Vector']); return n.outputs[0]
    def ramp(fac, a, b, lo=.3, hi=.7):
        mr = N.new('ShaderNodeMapRange')
        for i, v in ((1, lo), (2, hi), (3, a), (4, b)): mr.inputs[i].default_value = v
        L.new(fac, mr.inputs[0]); return mr.outputs[0]
    def mul(c, f):
        v = N.new('ShaderNodeVectorMath'); v.operation = 'SCALE'; L.new(c, v.inputs[0]); L.new(f, v.inputs['Scale']); return v.outputs[0]
    plain = S.get('toon') or S.get('dots') or r == 'face'
    if not plain:
        if r == 'wood':
            w = N.new('ShaderNodeTexWave'); w.inputs['Scale'].default_value = 2.2; w.inputs['Distortion'].default_value = 5; w.inputs['Detail'].default_value = 2; L.new(co.outputs['Object'], w.inputs['Vector']); out = mul(out, ramp(w.outputs[1], .78, 1.10, 0, 1))
        elif r in ('stone', 'leaf', 'roof'): out = mul(out, ramp(noise(14 if r == 'leaf' else 9, 3), .74, 1.16))
        elif r in ('top', 'bottom', 'cloth', 'hat', 'cloth_all'): out = mul(out, ramp(noise(140, 1), .90, 1.07))
        elif r == 'hair': out = mul(out, ramp(noise(26, 2, (1, 1, .10)), .78, 1.18))
        else: out = mul(out, ramp(noise(30, 2), .95, 1.04))
    if S.get('jitter'): out = mul(out, ramp(noise(5, 0), .84, 1.14))
    if S.get('block') and r != 'face':
        sn = N.new('ShaderNodeVectorMath'); sn.operation = 'SNAP'; sn.inputs[1].default_value = (.045,)*3; L.new(co.outputs['Object'], sn.inputs[0])
        wn = N.new('ShaderNodeTexWhiteNoise'); L.new(sn.outputs[0], wn.inputs['Vector']); out = mul(out, ramp(wn.outputs[0], .84, 1.10, 0, 1))
    if S.get('paint'):
        out = mul(out, ramp(noise(16, 4, (1, 1, .3)), .62, 1.28, .34, .66)); nz = N.new('ShaderNodeSeparateXYZ'); L.new(co.outputs['Normal'], nz.inputs[0]); out = mul(out, ramp(nz.outputs[2], .66, 1.32, -1, 1))
    if S.get('lump'): out = mul(out, ramp(noise(55, 5), .86, 1.10))
    if shade and not S.get('toon') and not S.get('dots'):
        ao = N.new('ShaderNodeAmbientOcclusion'); ao.samples = 8; ao.inputs['Distance'].default_value = .14; out = mul(out, ramp(ao.outputs['AO'], .58 if S.get('paint') else .72, 1, .15, .95))
    return out


def fresh(m):
    m.use_nodes = True; nt = m.node_tree; nt.nodes.clear(); return nt, nt.nodes.new('ShaderNodeOutputMaterial')


MAPS = ('BaseColor', 'Metallic', 'Roughness', 'Occlusion', 'Normal', 'Specular')


def height(m, nt):
    """Fine surface pattern of one role: (height socket 0-1, height in metres, roughness change), or None when it is smooth."""
    N, L, r = nt.nodes, nt.links, m['role']
    if S.get('toon') or S.get('dots') or r == 'face': return None
    co = N.new('ShaderNodeTexCoord')
    if r == 'wood':
        w = N.new('ShaderNodeTexWave'); w.inputs['Scale'].default_value = 2.2; w.inputs['Distortion'].default_value = 5; w.inputs['Detail'].default_value = 2; L.new(co.outputs['Object'], w.inputs['Vector']); return w.outputs[1], .006, .08
    scale, detail, stretch, depth, rough = (55, 5, None, .012, .04) if S.get('lump') else RELIEF.get(r, (0, 0, None, 0, 0))
    if not scale: return None
    src = co.outputs['Object']
    if stretch: mp = N.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = stretch; L.new(src, mp.inputs['Vector']); src = mp.outputs[0]
    n = N.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = scale; n.inputs['Detail'].default_value = detail; L.new(src, n.inputs['Vector']); return n.outputs[0], depth*(.5 if S.get('block') else 1), rough


def bake(me, name, res, kind, samples, build, data=True):
    """Bake one sheet. build(m, nt, out) makes the graph of one material."""
    old = bpy.data.images.get(name)
    if old: bpy.data.images.remove(old)
    img = bpy.data.images.new(name, res, res, is_data=data)
    for m in me.materials:
        nt, o = fresh(m); build(m, nt, o); t = nt.nodes.new('ShaderNodeTexImage'); t.image = img; nt.nodes.active = t; t.select = True
    sc = bpy.context.scene; sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = samples; sc.render.bake.margin = 6
    bpy.ops.object.bake(type=kind); return img


def store(img):
    img.filepath_raw = path(img.name+'.png'); img.file_format = 'PNG'; img.save(); img.pack(); return img


def pixels(img):
    a = np.empty(img.size[0]*img.size[1]*4, np.float32); img.pixels.foreach_get(a); return a.reshape(-1, 4)


def grey(name, res, v):
    old = bpy.data.images.get(name)
    if old: bpy.data.images.remove(old)
    img = bpy.data.images.new(name, res, res, is_data=True); a = np.ones((len(v), 4), np.float32); a[:, :3] = v[:, None]; img.pixels.foreach_set(a.ravel()); img.update(); return store(img)


def bake_pbr(me, res):
    """All PBR sheets. T_ORM packs Occlusion, Roughness and Metallic in red, green and blue, the layout that game engines read."""
    def emit(c, nt, o): e = nt.nodes.new('ShaderNodeEmission'); nt.links.new(c, e.inputs[0]); nt.links.new(e.outputs[0], o.inputs[0])
    def base(m, nt, o): emit(surface(m, nt, bool(S.get('paint'))), nt, o)  # painted light is part of the Hand-painted style
    def orm(m, nt, o):
        N, L = nt.nodes, nt.links; ao = N.new('ShaderNodeAmbientOcclusion'); ao.samples = 8; ao.inputs['Distance'].default_value = .14; c = N.new('ShaderNodeCombineColor')
        c.inputs[1].default_value = m['roughness']; c.inputs[2].default_value = m['metallic']; L.new(ao.outputs['AO'], c.inputs[0]); h = height(m, nt)
        if h:
            mr = N.new('ShaderNodeMapRange')
            for i, v in ((1, .3), (2, .7), (3, max(.03, m['roughness']-h[2])), (4, min(1, m['roughness']+h[2]))): mr.inputs[i].default_value = v
            L.new(h[0], mr.inputs[0]); L.new(mr.outputs[0], c.inputs[1])
        emit(c.outputs[0], nt, o)
    def level(m, nt, o): c = nt.nodes.new('ShaderNodeRGB'); c.outputs[0].default_value = (m.get('specular', .5),)*3+(1,); emit(c.outputs[0], nt, o)
    def normal(m, nt, o):
        b = nt.nodes.new('ShaderNodeBsdfPrincipled'); nt.links.new(b.outputs[0], o.inputs[0]); h = height(m, nt)
        if h: n = nt.nodes.new('ShaderNodeBump'); n.inputs['Strength'].default_value = 1; n.inputs['Distance'].default_value = h[1]; nt.links.new(h[0], n.inputs['Height']); nt.links.new(n.outputs[0], b.inputs['Normal'])
    store(bake(me, 'T_BaseColor', res, 'EMIT', 4, base, False)); o = store(bake(me, 'T_ORM', res, 'EMIT', 6, orm)); store(bake(me, 'T_Normal', res, 'NORMAL', 4, normal))
    P = pixels(o); spec = pixels(bake(me, 'T_Specular', res, 'EMIT', 1, level))[:, 0].copy()
    grey('T_Occlusion', res, P[:, 0]); grey('T_Roughness', res, P[:, 1]); grey('T_Metallic', res, P[:, 2]); grey('T_Specular', res, spec*(.35+.65*P[:, 0]))  # crevices reflect less


def gltf_slot():
    """The glTF exporter reads Occlusion from a node group with this name."""
    g = bpy.data.node_groups.get('glTF Material Output')
    if not g: g = bpy.data.node_groups.new('glTF Material Output', 'ShaderNodeTree'); g.interface.new_socket('Occlusion', in_out='INPUT', socket_type='NodeSocketFloat'); g.nodes.new('NodeGroupInput')
    return g


def final_materials(me, baked=False, packed=True):
    """Export materials: the baked sheets, or vertex colours before the UV step. FBX has no slot for a packed sheet, so it keeps Base Color, Normal and plain values."""
    img = bpy.data.images.get
    for m in me.materials:
        nt, o = fresh(m); N, L = nt.nodes, nt.links; b = N.new('ShaderNodeBsdfPrincipled'); L.new(b.outputs[0], o.inputs[0]); b.inputs['Specular IOR Level'].default_value = m.get('specular', .5); b.inputs['Roughness'].default_value = m['roughness']; b.inputs['Metallic'].default_value = m['metallic']
        def tex(n): t = N.new('ShaderNodeTexImage'); t.image = img(n); return t.outputs[0]
        if baked: L.new(tex('T_BaseColor'), b.inputs['Base Color'])
        else: t = N.new('ShaderNodeVertexColor'); t.layer_name = 'Col'; L.new(t.outputs[0], b.inputs['Base Color'])
        if baked and img('T_ORM'):
            n = N.new('ShaderNodeNormalMap'); L.new(tex('T_Normal'), n.inputs['Color']); L.new(n.outputs[0], b.inputs['Normal'])
            if packed:
                c = N.new('ShaderNodeSeparateColor'); L.new(tex('T_ORM'), c.inputs[0]); L.new(c.outputs[1], b.inputs['Roughness']); L.new(c.outputs[2], b.inputs['Metallic'])
                g = N.new('ShaderNodeGroup'); g.node_tree = gltf_slot(); L.new(c.outputs[0], g.inputs['Occlusion'])


def preview_materials(me):
    for m in me.materials:
        nt, o = fresh(m); c = surface(m, nt)
        if S.get('toon'):
            d = nt.nodes.new('ShaderNodeBsdfDiffuse'); s = nt.nodes.new('ShaderNodeShaderToRGB'); r = nt.nodes.new('ShaderNodeValToRGB'); r.color_ramp.interpolation = 'CONSTANT'
            r.color_ramp.elements[0].color = (.52, .50, .66, 1); r.color_ramp.elements[1].position = .25; r.color_ramp.elements[1].color = (1, 1, 1, 1)
            x = nt.nodes.new('ShaderNodeVectorMath'); x.operation = 'MULTIPLY'; e = nt.nodes.new('ShaderNodeEmission')
            for a, b in ((d.outputs[0], s.inputs[0]), (s.outputs[0], r.inputs[0]), (r.outputs[0], x.inputs[0]), (c, x.inputs[1]), (x.outputs[0], e.inputs[0]), (e.outputs[0], o.inputs[0])): nt.links.new(a, b)
        else:
            b = nt.nodes.new('ShaderNodeBsdfPrincipled'); nt.links.new(c, b.inputs['Base Color']); b.inputs['Roughness'].default_value = m['roughness']; b.inputs['Metallic'].default_value = m['metallic']; b.inputs['Specular IOR Level'].default_value = m.get('specular', .5); nt.links.new(b.outputs[0], o.inputs[0])
            if S.get('dots'): b.inputs['Coat Weight'].default_value = .6


def render_views(ob, names, w=560, h=720):
    sc = bpy.context.scene; ids = [e.identifier for e in sc.render.bl_rna.properties['engine'].enum_items]
    sc.render.engine = 'BLENDER_EEVEE_NEXT' if 'BLENDER_EEVEE_NEXT' in ids else 'BLENDER_EEVEE'
    sc.eevee.taa_render_samples = 24; sc.render.resolution_x, sc.render.resolution_y = w, h; sc.render.film_transparent = True; sc.view_settings.view_transform = 'Standard'
    sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'
    wd = bpy.data.worlds.new('W'); sc.world = wd; wd.use_nodes = True; bg = next((n for n in wd.node_tree.nodes if n.type == 'BACKGROUND'), None)
    if bg: bg.inputs[0].default_value = (.80, .86, 1, 1); bg.inputs[1].default_value = .42
    V = np.empty(len(ob.data.vertices)*3); ob.data.vertices.foreach_get('co', V); V = V.reshape(-1, 3); lo, hi = V.min(0), V.max(0); c = (lo+hi)/2; size = hi-lo
    if S.get('toon'):
        blk = bpy.data.materials.new('Outline'); nt, o = fresh(blk); e = nt.nodes.new('ShaderNodeEmission'); e.inputs[0].default_value = (.03, .02, .05, 1); nt.links.new(e.outputs[0], o.inputs[0]); blk.use_backface_culling = True
        ob.data.materials.append(blk); md = ob.modifiers.new('Outline', 'SOLIDIFY'); md.thickness = .004*size[2]; md.offset = 1; md.use_flip_normals = True; md.use_rim = False; md.material_offset = 99
    for ang, en, colr in ((-38, 3.4, (1, .95, .88)), (50, 1.3, (.82, .90, 1)), (165, 2.6, (1, .80, .62))):
        l = bpy.data.lights.new('L', 'SUN'); l.energy = en; l.color = colr; l.angle = .25; lob = bpy.data.objects.new('L', l); sc.collection.objects.link(lob); lob.rotation_euler = (math.radians(52), 0, math.radians(ang))
    cam = bpy.data.cameras.new('C'); cam.type = 'ORTHO'; co = bpy.data.objects.new('C', cam); sc.collection.objects.link(co); sc.camera = co
    cam.ortho_scale = max(size[2], max(size[0], size[1])*h/w)*1.10; dist = size.max()*4; cam.clip_end = dist*3
    for n, az in names:
        a = math.radians(az); co.location = Vector(c)+Vector((math.sin(a)*dist, -math.cos(a)*dist, 0)); co.rotation_euler = (math.radians(90), 0, a); sc.render.filepath = path(n); bpy.ops.render.render(write_still=True)


def export_glb(name='model.glb', anims=False, textured=True):
    bpy.ops.object.select_all(action='DESELECT')
    for o in bpy.context.scene.objects:
        if o.type in ('MESH', 'ARMATURE'): o.select_set(True)
    kw = dict(export_animation_mode='NLA_TRACKS') if anims else {}
    tmp = path('tmp_'+name)  # the website may be reading the previous file
    bpy.ops.export_scene.gltf(filepath=tmp, export_format='GLB', use_selection=True, export_extras=True, export_yup=True, export_animations=anims, export_vertex_color='NONE' if textured else 'ACTIVE', **kw)
    for i in range(20):
        try: os.replace(tmp, path(name)); break
        except PermissionError:
            if i == 19: raise
            time.sleep(.15)


def save(): bpy.ops.wm.save_as_mainfile(filepath=path('asset.blend'), compress=True)
def load():
    bpy.ops.wm.open_mainfile(filepath=path('asset.blend')); ob = bpy.data.objects['SM_A3PS']; bpy.context.view_layer.objects.active = ob; return ob


# ---------------------------------------------------------------- agent steps
def concept():
    clear(); ob = to_mesh(make_kit(A.get('detail', 1))); preview_materials(ob.data); v = A.get('version', 1); names = ['concept_%d_%s.png' % (v, x) for x in ('front', 'side', 'back')]
    render_views(ob, list(zip(names, (0, 90, 180)))); return dict(tris=tri_count(ob.data), images=names)


def reference():
    """Compare the silhouettes of the three approved views before any 3D work."""
    box = []
    for x in ('front', 'side', 'back'):
        im = bpy.data.images.load(path('concept_%d_%s.png' % (A['version'], x))); w, h = im.size; a = np.empty(w*h*4, np.float32); im.pixels.foreach_get(a); m = a.reshape(h, w, 4)[:, :, 3] > .5
        ys, xs = np.where(m); box.append(dict(view=x, height=int(np.ptp(ys))+1, width=int(np.ptp(xs))+1, mask=m))
    f, s, b = box; dh = max(abs(f['height']-s['height']), abs(f['height']-b['height']))/f['height']*100; bm = b['mask'][:, ::-1]
    iou = float((f['mask'] & bm).sum()/max(1, (f['mask'] | bm).sum()))*100
    for x in box: x.pop('mask')
    return dict(views=box, height_diff_pct=round(dh, 2), front_back_match_pct=round(iou, 1), ok=bool(dh < 4 and iou > 88))


def mesh():
    """A['max_tris'] is a hard limit: look for the finest mesh that stays under it."""
    most, detail, tries, lo, hi, best = A['max_tris'], A.get('detail', 1.0), [], .2, 1.0, None
    for _ in range(18):
        clear(); n = tri_count(to_mesh(make_kit(detail)).data); tries.append([round(detail, 3), n])
        if n <= most:
            if best is None or n > best[1]: best = (detail, n)
            lo = detail; hi = max(hi, detail*2 if hi <= detail else hi)
        else: hi = detail
        if best and best[1] > most*.95 or hi-lo < .004: break
        detail = min(hi, max(lo, math.sqrt(lo*hi)))
    if not best: raise RuntimeError('ลดจำนวน Topology ตามที่เลือกไม่สำเร็จ ลองเพิ่มจำนวน')
    detail = best[0]; clear(); ob = to_mesh(make_kit(detail))
    if A.get('topology') == 'tri': bm = bmesh.new(); bm.from_mesh(ob.data); bmesh.ops.triangulate(bm, faces=bm.faces); bm.to_mesh(ob.data); bm.free()
    n = tri_count(ob.data)
    final_materials(ob.data); export_glb(textured=False); save(); me = ob.data
    return dict(tris=n, budget=most, max_tris=most, topology=A.get('topology', 'quad'), detail=round(detail, 2), tries=tries, parts=len(json.loads(ob['parts'])), quads=sum(len(p.vertices) == 4 for p in me.polygons), faces=len(me.polygons), height_cm=round(ob.dimensions.z*100, 1),
                materials=[dict(name=m.name, label=m['label'], colors=json.loads(m['colors']), roughness=m['roughness'], metallic=m['metallic'], specular=m['specular']) for m in me.materials])


CROSS = {(2, 0), (2, 1), (2, 4), (2, 5), (1, 3)}  # box faces kept joined: front with left, right, bottom, top; right with back
STRIP = {(2, 0), (2, 1), (1, 3)}  # four walls in one strip, both caps apart: wastes less of the sheet


def unwrap(me, parts, half, cut, last, method):
    bm = bmesh.new(); bm.from_mesh(me); pl, sl = bm.faces.layers.int['part'], bm.faces.layers.int['side']; first = np.cumsum([0]+[p['nv'] for p in parts])
    for e in bm.edges:
        e.seam = False
        if len(e.link_faces) != 2: continue
        f, g = e.link_faces; k = f[pl]; p = parts[k]; a, b = f[sl], g[sl]
        if p['seam'] == 'ring':
            i, j = (v.index-first[k] for v in e.verts); q = p['ring']; e.seam = bool((i % q == 0 and j % q == 0) or (i < q and j < q))
        elif p['seam'] == 'box': keep = (() if last else STRIP) if k in cut else CROSS; e.seam = a != b and (a, b) not in keep and (b, a) not in keep
        elif k in cut: e.seam = a//4 != b//4 or (a < 4 and a % 2 != b % 2)
        else: e.seam = a % 2 != b % 2 and (k in half or not (a & 2 and b & 2))  # one cut line keeps both halves in one island
    bm.to_mesh(me); bm.free()
    while me.uv_layers: me.uv_layers.remove(me.uv_layers[0])
    me.uv_layers.new(name='UVMap'); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.unwrap(method=method, fill_holes=True, margin=.001); bpy.ops.uv.select_all(action='SELECT'); bpy.ops.uv.average_islands_scale(); bpy.ops.object.mode_set(mode='OBJECT')


def distortion(me, part, n):
    """Share of texel density variance per part."""
    U = np.empty(len(me.loops)*2); me.uv_layers[0].data.foreach_get('uv', U); U = U.reshape(-1, 2); a = np.array([p.area for p in me.polygons]); ua = []
    for p in me.polygons: q = U[p.loop_start:p.loop_start+p.loop_total]; r = np.roll(q, -1, 0); ua.append(abs((q[:, 0]*r[:, 1]-r[:, 0]*q[:, 1]).sum())/2)
    d = np.sqrt(np.array(ua)/np.maximum(a, 1e-12)); m = (a*d).sum()/a.sum(); return np.bincount(part, a*(d/m-1)**2, n)/a.sum()


def uv():
    ob = load(); me = ob.data; fix = A.get('fix', []); parts = json.loads(ob['parts'])
    method = 'MINIMUM_STRETCH' if A.get('attempt', 1) >= 3 and 'texel_density_cv' in fix and 'uv_stretch' not in fix else 'ANGLE_BASED'; last = A.get('attempt', 1) >= 3 and 'uv_coverage' in fix; margin = .001 if last else .002 if 'uv_coverage' in fix else .004
    # Island budget: every part starts as one island. The largest parts are split in two first, and a
    # repair splits them further. Cuts stop before the limit of 8 islands per 1,000 triangles.
    part = get_attr(me, 'part'); area = np.bincount(part, [p.area for p in me.polygons], len(parts)); order = np.argsort(-area); half, cut = set(), set()
    room = {1: 6.2, 2: 6.8}.get(A.get('attempt', 1), 7.1)*tri_count(me)/1000-len(parts); relief = bool({'texel_density_cv', 'uv_stretch'} & set(fix))
    if relief:  # measure which parts are distorted, then spend the cuts there
        unwrap(me, parts, half, cut, False, 'ANGLE_BASED'); err = distortion(me, part, len(parts)); capped = np.bincount(part, get_attr(me, 'side') >= 4, len(parts)) > 0
        for i in np.argsort(-err):
            i = int(i); p = parts[i]
            if p['seam'] not in ('x', 'y') or err[i] < 1e-4: continue
            cost = 3 if p['tube'] and capped[i] else 1
            if room >= cost: (cut if cost == 3 else half).add(i); room -= cost
    for i in map(int, order):
        if 'uv_coverage' in fix and parts[i]['seam'] == 'box' and room >= (5 if last else 2): cut.add(i); room -= 5 if last else 2
    for i in map(int, order):
        if parts[i]['seam'] in ('x', 'y') and i not in half and i not in cut and room >= 1: half.add(i); room -= 1
    if relief:
        for i in map(int, np.argsort(-err)):
            if i in half and room >= 2: cut.add(i); room -= 2
    unwrap(me, parts, half, cut, last, method); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.uv.select_all(action='SELECT')
    bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method='FRACTION', margin=margin, shape_method='CONCAVE'); bpy.ops.object.mode_set(mode='OBJECT')
    if A.get('fault') == 'overlap':  # operator QA test: stack real islands on top of each other
        n = len(me.loops); U = np.empty(n*2); me.uv_layers[0].data.foreach_get('uv', U); U = U.reshape(-1, 2); fp = np.empty(len(me.polygons), int); me.attributes['part'].data.foreach_get('value', fp)
        lp = np.repeat(fp, [p.loop_total for p in me.polygons]); ids = np.argsort(-np.bincount(lp))[:6]; target = U[lp == ids[0]].mean(0)
        for i in ids[1:]: U[lp == i] = target+(U[lp == i]-U[lp == i].mean(0))*.9
        me.uv_layers[0].data.foreach_set('uv', np.clip(U, .002, .998).ravel())
    res = A['texture_res']; t = time.time(); bpy.ops.object.select_all(action='DESELECT'); ob.select_set(True); bake_pbr(me, res); bt = time.time()-t
    final_materials(me, True); export_glb(); save()
    return dict(method=method, margin=margin, halves=len(half), extra_cuts=sorted(parts[i]['name'] for i in cut), bake_seconds=round(bt, 1), texture_res=res, maps=list(MAPS))


def qa():
    ob = load(); f, cells = measure(ob.data, A['texture_res'], rows=True); return dict(features=f, overlap_cells=cells)


BONES = dict(
 unreal=dict(root='root', pelvis='pelvis', spine1='spine_01', spine2='spine_02', spine3='spine_03', neck='neck_01', head='head', clav='clavicle_%s', arm='upperarm_%s', fore='lowerarm_%s', hand='hand_%s', thigh='thigh_%s', calf='calf_%s', foot='foot_%s', ball='ball_%s'),
 unity=dict(pelvis='Hips', spine1='Spine', spine2='Chest', spine3='UpperChest', neck='Neck', head='Head', clav='%sShoulder', arm='%sUpperArm', fore='%sLowerArm', hand='%sHand', thigh='%sUpperLeg', calf='%sLowerLeg', foot='%sFoot', ball='%sToes'),
 mixamo={k: 'mixamorig:'+v for k, v in dict(pelvis='Hips', spine1='Spine', spine2='Spine1', spine3='Spine2', neck='Neck', head='Head', clav='%sShoulder', arm='%sArm', fore='%sForeArm', hand='%sHand', thigh='%sUpLeg', calf='%sLeg', foot='%sFoot', ball='%sToeBase').items()})


def bone_name(t, k):
    if k[-2:] in ('_l', '_r'): return BONES[t][k[:-2]] % (k[-1] if t == 'unreal' else {'l': 'Left', 'r': 'Right'}[k[-1]])
    return BONES[t][k]


CHAIN = [('pelvis', 'spine1', None), ('spine1', 'spine2', 'pelvis'), ('spine2', 'spine3', 'spine1'), ('spine3', 'neck', 'spine2'), ('neck', 'head', 'spine3'), ('head', 'headtop', 'neck')]
for q in 'lr':
    CHAIN += [('clav_'+q, 'arm_'+q, 'spine3'), ('arm_'+q, 'fore_'+q, 'clav_'+q), ('fore_'+q, 'hand_'+q, 'arm_'+q), ('hand_'+q, 'tip_'+q, 'fore_'+q),
              ('thigh_'+q, 'calf_'+q, 'pelvis'), ('calf_'+q, 'foot_'+q, 'thigh_'+q), ('foot_'+q, 'ball_'+q, 'calf_'+q), ('ball_'+q, 'toe_'+q, 'foot_'+q)]


def rig():
    ob = load(); t = A['rig']; J = {k: np.array(v) for k, v in json.loads(ob['joints']).items()}; parts = json.loads(ob['parts'])
    for o in [o for o in bpy.data.objects if o.type == 'ARMATURE']: bpy.data.objects.remove(o)
    ob.modifiers.clear(); ob.vertex_groups.clear(); ar = bpy.data.armatures.new('SK_A3PS'); rg = bpy.data.objects.new('Armature', ar); bpy.context.scene.collection.objects.link(rg)
    bpy.context.view_layer.objects.active = rg; bpy.ops.object.mode_set(mode='EDIT'); eb = {}
    if t == 'unreal': b = ar.edit_bones.new('root'); b.head, b.tail = (0, 0, 0), (0, 0, .1); eb['root'] = b
    for k, e, par in CHAIN:
        b = ar.edit_bones.new(bone_name(t, k)); b.head, b.tail = J[k], J[e]; b.parent = eb.get(par or 'root'); b.align_roll(Vector((0, 0, 1)) if k[:4] in ('foot', 'ball') else Vector((0, -1, 0))); eb[k] = b
    bpy.ops.object.mode_set(mode='OBJECT'); seg = {k: (J[k], J[e]) for k, e, _ in CHAIN}; V = np.empty(len(ob.data.vertices)*3); ob.data.vertices.foreach_get('co', V); V = V.reshape(-1, 3); off = 0
    G = {k: ob.vertex_groups.new(name=bone_name(t, k)) for k, _, _ in CHAIN}
    for p in parts:
        v = V[off:off+p['nv']]; D = []
        for k in p['bones']:
            a, b = seg[k]; d = b-a; u = np.clip(((v-a)@d)/(d@d), 0, 1); D.append(1/(np.linalg.norm(v-(a+u[:, None]*d), axis=1)+.004)**5)
        W = np.array(D); W /= W.sum(0)
        for k, w in zip(p['bones'], W):
            for i in np.where(w > .01)[0]: G[k].add([int(off+i)], float(w[i]), 'REPLACE')
        off += p['nv']
    ob.parent = rg; md = ob.modifiers.new('Armature', 'ARMATURE'); md.object = rg; weighted = sum(bool(v.groups) for v in ob.data.vertices); export_glb(); save()
    return dict(target=t, bones=len(ar.bones), bone_names=[b.name for b in ar.bones], weighted_vertices=weighted, vertices=len(ob.data.vertices), pose='A' if t == 'unreal' else 'T')


CLIPS = {'idle': 60, 'walk': 30, 'run': 20, 'wave': 60, 'jump': 40}


def ready():
    """No skeleton was ordered. Check what a rigger would need, so the file can be rigged later without repair."""
    ob = load(); me = ob.data; bm = bmesh.new(); bm.from_mesh(me); V = np.array([v.co[:] for v in bm.verts]); size = float(np.ptp(V, 0).max()); mid = (V.min(0)+V.max(0))/2
    loose = sum(not v.link_faces for v in bm.verts); flat = sum(f.calc_area() < 1e-12*size*size for f in bm.faces); open_ = sum(len(e.link_faces) != 2 for e in bm.edges); bm.free(); ok = lambda n, v, good: dict(name=n, value=v, ok=bool(good))
    cracks = topo.cracked(np.array([v.co[:] for v in me.vertices]), [p.vertices[:] for p in me.polygons], size)  # QuadGPT's test weld: two edges in one place split the skin when it bends
    out = [ok('ฐานวางที่พื้น (ซม.)', round(float(V[:, 2].min())*100, 2), abs(V[:, 2].min()) < .01*size), ok('จุดหมุนห่างกลางตัว (%)', round(float(np.hypot(mid[0], mid[1])/size*100), 1), np.hypot(mid[0], mid[1]) < .2*size), ok('สเกลวัตถุ', [round(x, 3) for x in ob.scale], all(abs(x-1) < 1e-4 for x in ob.scale)), ok('จุดลอย', loose, loose == 0), ok('หน้าที่ไม่มีพื้นที่', flat, flat <= .002*len(me.polygons)), ok('ขอบเปิด', open_, True), ok('รอยแยกที่ดูเหมือนติดกัน', cracks, cracks == 0)]
    return dict(checks=out, ok=all(x['ok'] for x in out))


def anim():
    ob = load(); t = A['rig']; rg = next(o for o in bpy.data.objects if o.type == 'ARMATURE'); rest = 48 if t == 'unreal' else 0; rg.animation_data_clear()
    for a in list(bpy.data.actions): bpy.data.actions.remove(a)
    X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)); Q = lambda ax, d: Quaternion(ax, math.radians(d)); H = ob.dimensions.z; s, c = math.sin, math.cos
    pb = lambda k: rg.pose.bones[bone_name(t, k)]
    for b in rg.pose.bones: b.rotation_mode = 'QUATERNION'
    leg = rg.data.bones[bone_name(t, 'thigh_l')].head_local.z; made = []
    for name in A['anims']:
        n = CLIPS[name]; act = bpy.data.actions.new('A3PS_'+name.capitalize()); rg.animation_data_create(); rg.animation_data.action = act
        for f in range(0, n+1, 2 if n <= 40 else 3):
            w = 2*math.pi*f/n; R, lift = {}, 0.0; low = {'l': 66, 'r': 66}; swing = {'l': 0, 'r': 0}; bend = {'l': 14, 'r': 14}
            if name == 'idle':
                R['spine2'] = Q(X, 1.6*s(w)); R['head'] = Q(X, -1.8*s(w)) @ Q(Z, 4*s(w)); low = {k: 66+2*s(w) for k in 'lr'}; lift = -.004*H*(1+s(w))/2
            if name in ('walk', 'run'):
                wk = name == 'walk'; g, kn, sw = (26, 34, 24) if wk else (42, 72, 44)
                for q, sg in (('l', 1), ('r', -1)):
                    ph = s(w)*sg; R['thigh_'+q] = Q(X, -g*ph); R['calf_'+q] = Q(X, kn*max(0, c(w)*sg)+(6 if wk else 16)); R['foot_'+q] = Q(X, -8*ph); swing[q] = sw*ph; bend[q] = 20 if wk else 82
                R['spine1'] = Q(X, 3 if wk else 11); R['spine3'] = Q(Z, 7*s(w)); R['head'] = Q(Z, -5*s(w)); lift = leg*(.035 if wk else .09)*abs(c(w))-leg*.03
            if name == 'wave': low['r'] = -42; R['head'] = Q(Y, -7*s(w)); R['spine2'] = Q(Y, 3*s(w))
            if name == 'jump':
                u = f/n; k = s(math.pi*u/.25) if u < .25 else s(math.pi*(u-.75)/.25) if u > .75 else 0; air = s(math.pi*(u-.25)/.5) if .25 <= u <= .75 else 0; lift = leg*(.62*air-.20*k)
                for q in 'lr': R['thigh_'+q] = Q(X, -44*k-16*air); R['calf_'+q] = Q(X, 82*k+28*air); R['foot_'+q] = Q(X, -38*k+22*air); low[q] = 66-76*air; swing[q] = 26*k
                R['spine1'] = Q(X, 14*k)
            for q, sg in (('l', 1), ('r', -1)):
                a = math.radians(rest); d = Vector((sg*c(a), 0, -s(a))); R['arm_'+q] = Q(X, swing[q]) @ Q(Y, sg*(low[q]-rest)); R['fore_'+q] = Q(d.cross(Vector((0, -1, 0))), bend[q])
            if name == 'wave': R['fore_r'] = Q(Y, 34+26*s(2*w))
            for b in rg.pose.bones: b.rotation_quaternion = (1, 0, 0, 0); b.location = (0, 0, 0)
            for k, r in R.items(): b = pb(k); m = b.bone.matrix_local.to_quaternion(); b.rotation_quaternion = m.inverted() @ r @ m
            p = pb('pelvis'); p.location = p.bone.matrix_local.to_3x3().inverted() @ Vector((0, 0, lift)); p.keyframe_insert('location', frame=f+1)
            for b in rg.pose.bones: b.keyframe_insert('rotation_quaternion', frame=f+1)
        slot = rg.animation_data.action_slot; rg.animation_data.action = None; tr = rg.animation_data.nla_tracks.new(); tr.name = act.name; st = tr.strips.new(act.name, 1, act)
        if slot and getattr(st, 'action_slot', None) is None: st.action_slot = slot
        act.use_fake_user = True; made.append(dict(name=act.name, frames=n, seconds=round(n/30, 2)))
    for b in rg.pose.bones: b.rotation_quaternion = (1, 0, 0, 0); b.location = (0, 0, 0)
    export_glb(anims=True); save(); return dict(clips=made, fps=30)


def pack_textures(target):
    """One ZIP with every sheet. Unreal reads green the other way round in a Normal map, so it gets its own copy."""
    names = ['T_%s.png' % n for n in (*MAPS, 'ORM')]
    if target == 'unreal':
        src = bpy.data.images.load(path('T_Normal.png')); src.colorspace_settings.name = 'Non-Color'; P = pixels(src); P[:, 1] = 1-P[:, 1]; dx = bpy.data.images.new('T_Normal_DirectX', *src.size, is_data=True)
        dx.pixels.foreach_set(P.ravel()); dx.update(); dx.filepath_raw = path('T_Normal_DirectX.png'); dx.file_format = 'PNG'; dx.save(); names.append('T_Normal_DirectX.png')
    with zipfile.ZipFile(path('textures.zip'), 'w', zipfile.ZIP_STORED) as z:
        for n in names: z.write(path(n), n)


def deliver():
    """Export FBX for the chosen engine, then open both files again and compare them with the source."""
    ob = load(); rg = next((o for o in bpy.data.objects if o.type == 'ARMATURE'), None); t = A.get('rig') or 'none'; src = dict(h=float(np.ptp([(ob.matrix_world @ v.co).z for v in ob.data.vertices])), tris=tri_count(ob.data), mats=len(ob.data.materials))
    clips = len(rg.animation_data.nla_tracks) if rg and rg.animation_data else 0; names = {b.name for b in rg.data.bones} if rg else set(); bpy.ops.object.select_all(action='DESELECT'); ob.select_set(True)
    if rg: rg.select_set(True)
    pbr = bool(bpy.data.images.get('T_ORM'))
    if pbr: final_materials(ob.data, True, False)
    bpy.ops.export_scene.fbx(filepath=path('model.fbx'), use_selection=True, object_types={'MESH', 'ARMATURE'}, add_leaf_bones=False, mesh_smooth_type='FACE', path_mode='COPY', embed_textures=True, bake_anim=clips > 0,
                             bake_anim_use_nla_strips=True, bake_anim_use_all_actions=False, apply_scale_options='FBX_SCALE_ALL' if t == 'unity' else 'FBX_SCALE_NONE')
    checks = []
    def check(n, ok, v): checks.append(dict(name=n, ok=bool(ok), value=v))
    for kind in ('glb', 'fbx'):
        clear(); (bpy.ops.import_scene.gltf if kind == 'glb' else bpy.ops.import_scene.fbx)(filepath=path('model.'+kind)); ars = [o for o in bpy.data.objects if o.type == 'ARMATURE']; U = kind.upper()
        for o in ars: o.data.pose_position = 'REST'
        bpy.context.view_layer.update(); ms = [o for o in bpy.data.objects if o.type == 'MESH' and o.data.materials]; P = np.vstack([np.array([o.matrix_world @ v.co for v in o.data.vertices]) for o in ms])
        h = float(np.ptp(P[:, 2])); check(U+' ความสูง (ซม.)', abs(h-src['h']) < .01*src['h']+.002, round(h*100, 1)); check(U+' จุด Pivot ห่างพื้น (ซม.)', abs(P[:, 2].min()) < .01, round(abs(float(P[:, 2].min()))*100, 2))
        n = sum(tri_count(o.data) for o in ms); check(U+' สามเหลี่ยม', n == src['tris'], n); m = len({x.name for o in ms for x in o.data.materials}); check(U+' Material slot', m == src['mats'], m)
        if rg: got = {b.name for a in ars for b in a.data.bones}; check(U+' ชื่อกระดูกตรง '+t, names <= got, '%d/%d' % (len(names & got), len(names)))
        if pbr:  # how many different sheets each material really reads after the round trip
            got = [len({n.image.name for n in x.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image}) for o in ms for x in o.data.materials]; need = 3 if kind == 'glb' else 2; check(U+' แผ่น Texture ต่อ Material', min(got) >= need, min(got))
        if clips: check(U+' คลิปแอนิเมชัน', len(bpy.data.actions) >= clips, len(bpy.data.actions))
    if pbr: pack_textures('unreal' if SPEC['kind'] == 'photo' else t)  # no rig choice tells us the engine, so both Normal maps go in
    return dict(checks=checks, ok=all(c['ok'] for c in checks), target=t, textures=pbr)


def palette():
    """Dominant colours of the customer's reference picture."""
    im = bpy.data.images.load(path(A['image'])); w, h = im.size; a = np.empty(w*h*4, np.float32); im.pixels.foreach_get(a); a = a.reshape(h, w, 4); st = max(1, min(w, h)//90)
    p = a[h//8:h-h//8:st, w//5:w-w//5:st].reshape(-1, 4); p = p[p[:, 3] > .5][:, :3]; _, i, n = np.unique(np.round(p*5).astype(int), axis=0, return_inverse=True, return_counts=True); out = []
    for k in np.argsort(-n):
        c = p[i.ravel() == k].mean(0)
        if all(np.linalg.norm(c-o) > .22 for o, _ in out): out.append((c, n[k]/len(p)))
        if len(out) == 5: break
    return dict(colors=[dict(hex='#%02x%02x%02x' % tuple(int(round(float(x)*255)) for x in c), share=round(float(s), 2)) for c, s in out])


def sample():
    """The same character in one style, for the live style preview on the home page."""
    clear(); to_mesh(make_kit(A.get('detail', 1))); save(); return uv()


STEPS = dict(concept=concept, reference=reference, mesh=mesh, uv=uv, qa=qa, rig=rig, ready=ready, anim=anim, deliver=deliver, palette=palette, sample=sample)
if (SPEC or {}).get('kind') == 'photo': import photo; photo.W = globals(); STEPS.update(photo.STEPS)
try:
    t0 = time.time(); r = STEPS[A['step']](); r['seconds'] = round(time.time()-t0, 1)
    print('\nA3PS_RESULT '+json.dumps(dict(ok=True, data=r)), flush=True)
except Exception as e:
    traceback.print_exc(); print('\nA3PS_RESULT '+json.dumps(dict(ok=False, error='%s: %s' % (type(e).__name__, e))), flush=True)
