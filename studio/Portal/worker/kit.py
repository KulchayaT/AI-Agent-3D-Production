"""A3PS geometry kit: bends one subdivided box into balls, limbs, locks and panels.

Units are metres, Z up, the model faces -Y and its left hand is +X. All styles share the
same recipe but get a different topology, so a style change is visible in the mesh itself.
"""
import math, random
import numpy as np

STYLES = {
 # H height, heads = height / head height, n = box subdivisions, limb and sh relative to height
 'Chibi':       dict(H=1.10, heads=2.15, hw=1.12, eye=1.00, limb=.050, sh=.125, n=8, rough=.62),
 'Stylized':    dict(H=1.50, heads=3.60, hw=.98, eye=.80, limb=.036, sh=.112, n=8, rough=.58),
 'Low poly':    dict(H=1.40, heads=3.10, hw=1.00, eye=.82, limb=.042, sh=.115, n=6, rough=.90, flat=True, jitter=.035),
 'Anime':       dict(H=1.58, heads=4.30, hw=.96, eye=1.15, limb=.027, sh=.090, n=8, rough=.95, toon=True),
 'Voxel':       dict(H=1.40, heads=3.00, hw=1.00, eye=.90, limb=.052, sh=.125, n=5, rough=.95, flat=True, block=True),
 'Clay':        dict(H=1.15, heads=2.50, hw=1.08, eye=.75, limb=.058, sh=.130, n=8, rough=1.0, lump=.016),
 'Vinyl Toy':   dict(H=0.95, heads=1.80, hw=1.22, eye=.80, limb=.058, sh=.130, n=8, rough=.14, dots=True),
 'Hand-painted': dict(H=1.55, heads=3.30, hw=1.00, eye=.78, limb=.046, sh=.138, n=8, rough=.85, paint=True),
}


def lin(hexa):
    h = hexa.lstrip('#'); c = [int(h[i:i+2], 16)/255 for i in (0, 2, 4)]
    return tuple(x/12.92 if x <= .04045 else ((x+.055)/1.055)**2.4 for x in c)
def mix(a, b, t):
    p = lambda h: [int(h.lstrip('#')[i:i+2], 16) for i in (0, 2, 4)]
    return '#%02x%02x%02x' % tuple(round(x+(y-x)*t) for x, y in zip(p(a), p(b)))
def dark(c, t=.25): return mix(c, '#101018', t)
def light(c, t=.25): return mix(c, '#ffffff', t)


def box_grid(nu, nv, nw):
    """Surface of a subdivided box on [-1,1]^3 as welded vertices and outward quads."""
    idx, verts, faces = {}, [], []
    def v(i, j, k):
        if (i, j, k) not in idx:
            idx[i, j, k] = len(verts); verts.append((2*i/nu-1, 2*j/nv-1, 2*k/nw-1))
        return idx[i, j, k]
    for i in range(nu):
        for j in range(nv):
            faces.append((v(i, j, 0), v(i, j+1, 0), v(i+1, j+1, 0), v(i+1, j, 0)))
            faces.append((v(i, j, nw), v(i+1, j, nw), v(i+1, j+1, nw), v(i, j+1, nw)))
    for k in range(nw):
        for i in range(nu):
            faces.append((v(i, 0, k), v(i+1, 0, k), v(i+1, 0, k+1), v(i, 0, k+1)))
            faces.append((v(i, nv, k), v(i, nv, k+1), v(i+1, nv, k+1), v(i+1, nv, k)))
        for j in range(nv):
            faces.append((v(0, j, k), v(0, j, k+1), v(0, j+1, k+1), v(0, j+1, k)))
            faces.append((v(nu, j, k), v(nu, j+1, k), v(nu, j+1, k+1), v(nu, j, k+1)))
    return np.array(verts, float), faces


def rot(ax=0, ay=0, az=0):
    ax, ay, az = map(math.radians, (ax, ay, az))
    cx, sx, cy, sy, cz, sz = math.cos(ax), math.sin(ax), math.cos(ay), math.sin(ay), math.cos(az), math.sin(az)
    return (np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
            @ np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]]))


def FRONT(p): return p[1] < .02


def catmull(P, t):
    P = np.asarray(P, float); n = len(P)-1
    if n == 1: return P[0]+(P[1]-P[0])*np.asarray(t)[:, None]
    s = np.clip(np.asarray(t)*n, 0, n-1e-9); i = s.astype(int); f = (s-i)[:, None]
    E = np.vstack([2*P[0]-P[1], P, 2*P[-1]-P[-2]]); a, b, c, d = E[i], E[i+1], E[i+2], E[i+3]
    return .5*(2*b+(c-a)*f+(2*a-5*b+4*c-d)*f*f+(3*b-a-3*c+d)*f**3)


class Kit:
    def __init__(self, style, detail=1.0):
        self.S = STYLES[style]; self.style = style; self.detail = detail
        self.parts, self.rnd, self.joints = [], random.Random(532), {}

    def n(self, k=1.0, lo=2):
        """Even box subdivision, so a part can be cut into two equal halves for UVs."""
        return max(lo, 2*int(round(self.S['n']*self.detail*k/2)))

    def add(self, name, V, F, role, color, bones, seam, P=None):
        """P = box-space positions. They decide where the UV cuts go, whatever the final shape is."""
        V = np.asarray(V, float); side = None
        if P is not None and seam != 'none':
            c = np.array([P[list(f)].mean(0) for f in F])
            if seam == 'box': k = np.abs(c).argmax(1); side = (k*2+(c[np.arange(len(c)), k] > 0)).tolist()
            else: side = ((c[:, 'xy'.index(seam)] >= 0)+2*(c[:, 1-'xy'.index(seam)] >= 0)+4*(c[:, 2] > .999)+8*(c[:, 2] < -.999)).astype(int).tolist()  # bit 0 = half, bit 1 = hinge side, 4/8 = end caps
        if self.S.get('lump') and len(V) > 60:
            f = 9/np.ptp(V, axis=0).max()
            d = np.sin(V[:, 0]*f+1.3)*np.sin(V[:, 1]*f*1.1+.4)*np.sin(V[:, 2]*f*.9+2)
            V = V+(V-V.mean(0))*(d*.06)[:, None]
        self.parts.append(dict(name=name, V=V, F=F, role=role, color=color, bones=tuple(bones), seam=seam, side=side))
        return self.parts[-1]

    def ball(self, name, c, r, role, color, bones, k=1.0, R=None, square=0., keep=None, seam='y'):
        n = self.n(k); P, F = box_grid(n, n, n); c, r = np.array(c, float), np.array(r, float)
        if self.S.get('block'): Q = P*.88; seam = 'box'
        else:
            x, y, z = P.T
            s = np.stack([x*np.sqrt(1-y*y/2-z*z/2+y*y*z*z/3), y*np.sqrt(1-z*z/2-x*x/2+z*z*x*x/3), z*np.sqrt(1-x*x/2-y*y/2+x*x*y*y/3)], 1)
            Q = s*(1-square)+P*square*.86
            if self.S.get('jitter') and k >= .9:
                rs = np.random.RandomState(len(self.parts)+7)
                Q = Q*(1+(rs.rand(len(Q))-.5)[:, None]*self.S['jitter']*1.6)
        if keep is not None:
            F = [f for f in F if keep(Q[list(f)].mean(0))]
            used = sorted({i for f in F for i in f}); m = {o: i for i, o in enumerate(used)}
            F = [tuple(m[i] for i in f) for f in F]; Q = Q[used]
            P = P[used]
            if keep is FRONT and seam != 'box': seam = 'none'
        Q = Q*r
        if R is not None: Q = Q@R.T
        p = self.add(name, Q+c, F, role, color, bones, seam, P); p['closed'] = keep is None; return p

    def decal(self, name, c, r, color, bones, R=None, role='face', k=.55):
        """Open dome that sits on a surface: eyes, cheeks, buttons."""
        return self.ball(name, c, r, role, color, bones, k=k, R=R, keep=FRONT)

    def tube(self, name, path, radii, role, color, bones, k=.7, cap=.6, nl=None, seam='y', up=(0, -1, 0), color2=None):
        """Limb, lock or torso: elliptical sections along a smooth path. radii = [(rx, ry), ...]"""
        path = np.array(path, float); radii = np.array([(r, r) if np.isscalar(r) else r for r in radii], float)
        L = np.linalg.norm(np.diff(path, axis=0), axis=1).sum()
        nu = self.n(k); nw = nl or int(round(nu*L/max(1e-6, 1.7*radii.mean())*.5))
        nw = int(min(max(nw, nu//2+1), nu*4))
        P, F = box_grid(nu, nu, nw); block = self.S.get('block')
        if block:
            path = np.array([path[0], path[-1]]); big = radii.max(0)*.6+radii.mean(0)*.4; radii = np.array([big, big]); cap = 0
        t = (P[:, 2]+1)/2
        C = catmull(path, t); T = catmull(path, np.clip(t+.01, 0, 1))-catmull(path, np.clip(t-.01, 0, 1))
        T /= np.maximum(np.linalg.norm(T, axis=1), 1e-9)[:, None]
        A = np.cross(np.broadcast_to(np.array(up, float), T.shape), T)
        bad = np.linalg.norm(A, axis=1) < 1e-3; A[bad] = (1, 0, 0); A /= np.linalg.norm(A, axis=1)[:, None]
        B = np.cross(T, A); ts = np.linspace(0, 1, len(radii))
        rx, ry = np.interp(t, ts, radii[:, 0]), np.interp(t, ts, radii[:, 1])
        x, y = P[:, 0], P[:, 1]
        dx, dy = (x*.9, y*.9) if block else (x*np.sqrt(1-y*y/2), y*np.sqrt(1-x*x/2))
        rho = np.clip(dx*dx+dy*dy, 0, 1); end = np.abs(P[:, 2]) > 1-1e-9
        dome = np.where(end, np.sign(P[:, 2])*np.sqrt(1-rho)*np.minimum(rx, ry)*cap, 0)
        V = C+A*(dx*rx)[:, None]+B*(dy*ry)[:, None]+T*dome[:, None]
        if self.S.get('jitter') and k >= .7:
            rs = np.random.RandomState(len(self.parts)+3); V = V+(rs.rand(*V.shape)-.5)*self.S['jitter']*radii.mean()*1.2
        p = self.add(name, V, F, role, color, bones, 'box' if block else 'y', P)
        p['tube'] = p['closed'] = True
        if color2: p['color2'] = color2; p['t'] = [float(np.mean(t[list(f)])) for f in F]
        return p

    def box(self, name, c, size, role, color, bones=('root',), R=None, k=.5):
        s = np.array(size, float)/2; m = s.max(); base = max(2, self.n(k*1.45, 3))
        P, F = box_grid(*[max(2, int(round(base*(.35+.65*x/m)))) for x in s]); Q = P*s
        if R is not None: Q = Q@R.T
        return self.add(name, Q+np.array(c, float), F, role, color, bones, 'box', P)

    def prism(self, name, c, w, d, h, role, color, bones=('root',), k=.5, top=.04):
        """Gable roof: a box whose top edge is pinched along X."""
        n = max(3, self.n(k, 3)); P, F = box_grid(n, n, n); f = 1-(P[:, 2]+1)/2*(1-top)
        return self.add(name, np.stack([P[:, 0]*w/2*f, P[:, 1]*d/2, P[:, 2]*h/2], 1)+np.array(c, float), F, role, color, bones, 'box', P)

    def ring(self, name, c, rx, rz, t, role, color, bones, squarish=0., n=22):
        """Torus in the XZ plane: glasses rims."""
        m = max(8, int(n*min(1.3, self.detail))); q = 4 if self.S.get('block') else 5; V, F = [], []
        for i in range(m):
            a = 2*math.pi*(i+.5)/m; ca, sa = math.cos(a), math.sin(a)
            if squarish: s = 1+((abs(ca)**6+abs(sa)**6)**(-1/6)-1)*squarish; ca, sa = ca*s, sa*s
            for j in range(q):
                b = 2*math.pi*j/q; rr = t*math.cos(b)
                V.append((c[0]+ca*(rx+rr), c[1]+t*math.sin(b), c[2]+sa*(rz+rr)))
        for i in range(m):
            for j in range(q): F.append((i*q+(j+1) % q, ((i+1) % m)*q+(j+1) % q, ((i+1) % m)*q+j, i*q+j))
        p = self.add(name, V, F, role, color, bones, 'ring'); p['ring'] = q; return p


# label, roughness offset, metallic
ROLE_INFO = {
 'skin': ('ผิว / ขน', 0, 0), 'face': ('รายละเอียดใบหน้า', -.25, 0), 'hair': ('เส้นผม', -.12, 0), 'top': ('เสื้อ', .1, 0),
 'bottom': ('กางเกง / กระโปรง', .1, 0), 'shoes': ('รองเท้า', -.1, 0), 'accent': ('เครื่องประดับ', 0, 0), 'hat': ('หมวก', .1, 0),
 'metal': ('โลหะ', -.28, .85), 'stone': ('หิน / อิฐ', .2, 0), 'wall': ('ผนัง', .15, 0), 'roof': ('หลังคา', .1, 0), 'wood': ('ไม้', .1, 0),
 'glass': ('กระจก / แก้ว', -.45, 0), 'leaf': ('ใบไม้ / ผิวพืช', .1, 0), 'fruit': ('ผลไม้ / ลูกบอล', -.25, 0), 'cloth': ('ผ้า', .2, 0),
 'paper': ('กระดาษ', .2, 0), 'paint': ('สีรถ', -.35, .1), 'rubber': ('ยาง', .25, 0), 'cloth_all': ('ชุดและรองเท้า', .1, 0),
 'detail': ('เครื่องประดับและรายละเอียด', 0, .1)}
# Specular level (0.5 is the usual 4% reflection) and the fine surface pattern that feeds the Normal and Roughness maps
SPECULAR = {'skin': .40, 'face': .60, 'hair': .55, 'top': .30, 'bottom': .30, 'cloth': .30, 'cloth_all': .30, 'hat': .30, 'shoes': .45, 'stone': .35, 'wall': .35, 'roof': .35,
            'wood': .40, 'leaf': .35, 'paper': .25, 'rubber': .30, 'glass': .80, 'paint': .65}
# role: (pattern scale, detail, stretch, height in metres, roughness change)
RELIEF = {'skin': (70, 3, None, .0020, .05), 'hair': (26, 2, (1, 1, .10), .0080, .08), 'top': (140, 1, None, .0044, .05), 'bottom': (140, 1, None, .0044, .05), 'cloth': (140, 1, None, .0044, .05),
          'cloth_all': (140, 1, None, .0044, .05), 'hat': (140, 1, None, .0044, .05), 'shoes': (90, 3, None, .0024, .06), 'stone': (9, 4, None, .0200, .08), 'wall': (30, 4, None, .0070, .05),
          'roof': (9, 3, None, .0160, .07), 'leaf': (14, 3, None, .0140, .07), 'metal': (45, 4, None, .0016, .07), 'paper': (60, 2, None, .0020, .03), 'rubber': (80, 2, None, .0024, .04)}
# Mobile allows 4 material slots, so related roles share one material
MOBILE = {'face': 'skin', 'top': 'cloth_all', 'bottom': 'cloth_all', 'shoes': 'cloth_all', 'hat': 'detail', 'accent': 'detail',
          'metal': 'detail', 'stone': 'wall', 'roof': 'wall', 'paper': 'cloth', 'rubber': 'detail', 'fruit': 'leaf', 'glass': 'detail'}
