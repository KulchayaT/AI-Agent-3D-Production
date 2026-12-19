"""Props the studio can build from scratch."""
import math
import numpy as np
from kit import FRONT, rot, mix, dark, light

R0 = ('root',)


def prop(K, d):
    t, a, b, c = d['prop'], d['primary'], d['secondary'], d['accent']; K.joints.update(root=(0, 0, 0)); T, B, X = K.tube, K.ball, K.box
    if t == 'house':
        X('Base', (0, 0, .06), (2.5, 2.1, .12), 'stone', '#9a958f', k=.8); X('Walls', (0, 0, .86), (2.1, 1.7, 1.5), 'wall', a, k=1.2)
        K.prism('Roof', (0, 0, 2.08), 2.62, 2.2, 1.05, 'roof', b, k=1.2); X('Fascia', (0, 0, 1.60), (2.5, 2.06, .10), 'wood', dark(b, .35), k=.8)
        X('Door', (0, -.88, .55), (.50, .08, .92), 'wood', c, k=.5); B('Knob', (.16, -.95, .53), (.035,)*3, 'wood', '#e6bd4e', R0, k=.4); X('Step', (0, -1.06, .10), (.74, .34, .14), 'stone', '#b4aea6', k=.5)
        for s in (1, -1):
            X('Frame_%d' % s, (s*.68, -.87, .98), (.48, .07, .48), 'wood', '#f4ead8', k=.5); X('Glass_%d' % s, (s*.68, -.90, .98), (.38, .05, .38), 'glass', '#9fd8ee', k=.5)
            X('MullV_%d' % s, (s*.68, -.935, .98), (.035, .03, .40), 'wood', '#f4ead8', k=.4); X('MullH_%d' % s, (s*.68, -.935, .98), (.40, .032, .035), 'wood', '#f4ead8', k=.4)
            B('Bush_%d' % s, (s*.98, -1.10, .24), (.30, .24, .24), 'leaf', '#5f9e57', R0, k=.8)
        X('Chimney', (.62, .30, 2.35), (.30, .30, .95), 'stone', '#a8584a', k=.6); X('ChimneyTop', (.62, .30, 2.84), (.40, .40, .09), 'stone', '#7c7770', k=.5)
    elif t == 'tree':
        T('Trunk', [(0, 0, 0), (.03, 0, .6), (-.03, 0, 1.3)], [.22, .14, .10], 'wood', b, R0, k=.9, cap=.1)
        for i, q in enumerate((20, 140, 260)):
            x, y = math.cos(math.radians(q)), math.sin(math.radians(q)); T('Root_%d' % i, [(0, 0, .16), (.22*x, .22*y, .08), (.40*x, .40*y, .0)], [.10, .08, .03], 'wood', dark(b, .1), R0, k=.5, up=(0, 0, 1), seam='z')
        for i, (x, y, z, r) in enumerate([(0, 0, 1.95, .62), (.48, -.10, 1.62, .44), (-.48, -.06, 1.66, .46), (.10, -.44, 1.60, .42), (.05, .42, 1.68, .44), (-.18, .05, 2.36, .40)]):
            B('Leaves_%d' % i, (x, y, z), (r, r, r*.86), 'leaf', mix(a, '#ffffff' if i % 2 else '#103018', .08*(i % 3)), R0, k=1.0)
        if d.get('fruit'):
            for i, p in enumerate([(.30, -.62, 1.72), (-.42, -.48, 1.78), (.02, -.60, 2.10), (.72, -.36, 1.60), (-.10, -.84, 1.52)]): B('Fruit_%d' % i, p, (.085,)*3, 'fruit', c, R0, k=.5)
    elif t == 'christmas_tree':
        T('Trunk', [(0, 0, 0), (0, 0, .45)], [.13, .12], 'wood', b, R0, k=.7, cap=.1)
        for i, (z, r, h) in enumerate([(.30, .82, .85), (.82, .64, .75), (1.30, .46, .70)]): T('Tier_%d' % i, [(0, 0, z), (0, 0, z+h*.5), (0, 0, z+h)], [r, r*.52, .04], 'leaf', mix(a, '#ffffff', .06*i), R0, k=1.2, cap=.08)
        for i in range(11):
            q, l = i*2.4, i % 3; r = (.70, .54, .38)[l]; B('Ball_%d' % i, (r*math.cos(q), r*math.sin(q), (.46, .96, 1.44)[l]), (.065,)*3, 'fruit', (c, '#f2c84b', '#5aa7e8')[i % 3], R0, k=.5)
        B('Star', (0, 0, 2.06), (.13, .07, .13), 'fruit', '#f7cf4d', R0, k=.6)
    elif t == 'crate':
        X('Core', (0, 0, .5), (.92, .92, .92), 'wood', a, k=1)
        for i, (x, y) in enumerate(((1, 1), (1, -1), (-1, 1), (-1, -1))): X('Post_%d' % i, (x*.44, y*.44, .5), (.14, .14, 1.0), 'wood', b, k=.6)
        for z in (.07, .93):
            for s in (1, -1):
                X('RailX_%.2f_%d' % (z, s), (0, s*.45, z), (.80, .12, .14), 'wood', b, k=.6); X('RailY_%.2f_%d' % (z, s), (s*.45, 0, z), (.12, .80, .14), 'wood', b, k=.6)
        for s in (1, -1): X('Brace_%d' % s, (0, s*.47, .5), (1.02, .05, .12), 'wood', dark(b, .1), R=rot(ay=45), k=.6)
    elif t == 'barrel':
        T('Body', [(0, 0, .02), (0, 0, .28), (0, 0, .72), (0, 0, .98)], [.30, .39, .39, .30], 'wood', a, R0, k=1.5, cap=.05)
        for i, (z, r) in enumerate(((.14, .365), (.36, .405), (.64, .405), (.86, .365))): T('Hoop_%d' % i, [(0, 0, z-.03), (0, 0, z+.03)], [r*1.01]*2, 'metal', b, R0, k=1.1, cap=.02)
    elif t == 'chest':
        X('Box', (0, 0, .28), (1.1, .70, .54), 'wood', a, k=1); T('Lid', [(-.55, 0, .55), (.55, 0, .55)], [(.355, .30)]*2, 'wood', light(a, .08), R0, k=1.2, cap=.02, up=(0, 0, 1), seam='z')
        for x in (-.44, 0, .44):
            X('Strap_%.2f' % x, (x, 0, .28), (.10, .74, .58), 'metal', b, k=.7); T('StrapLid_%.2f' % x, [(x-.05, 0, .55), (x+.05, 0, .55)], [(.375, .32)]*2, 'metal', b, R0, k=.9, cap=.01, up=(0, 0, 1), seam='z')
        X('Lock', (0, -.39, .50), (.16, .06, .20), 'metal', c, k=.5)
    elif t == 'sword':
        T('Grip', [(0, 0, .10), (0, 0, .34)], [.026]*2, 'wood', b, R0, k=.7); B('Pommel', (0, 0, .06), (.05,)*3, 'metal', c, R0, k=.7); T('Guard', [(-.17, 0, .33), (0, 0, .36), (.17, 0, .33)], [.022, .035, .022], 'metal', c, R0, k=.7, up=(0, 0, 1), seam='z')
        T('Blade', [(0, 0, .35), (0, 0, 1.0), (0, 0, 1.22)], [(.058, .014), (.048, .012), (.003, .003)], 'metal', a, R0, k=.9); T('Fuller', [(0, -.011, .40), (0, -.010, .95)], [(.014, .006), (.008, .004)], 'metal', dark(a, .25), R0, k=.5)
        B('Gem', (0, -.03, .36), (.022, .016, .022), 'glass', '#e5484d', R0, k=.6)
    elif t == 'shield':
        B('Face', (0, 0, .5), (.42, .10, .50), 'metal', a, R0, k=1.4); B('Rim', (0, .02, .5), (.46, .07, .54), 'metal', b, R0, k=1.2); B('Boss', (0, -.09, .5), (.13, .07, .13), 'metal', c, R0, k=.8); X('BandV', (0, -.075, .5), (.07, .05, .80), 'metal', c, k=.7)
    elif t == 'potion':
        B('Liquid', (0, 0, .16), (.15, .15, .15), 'glass', a, R0, k=1.3); T('Neck', [(0, 0, .28), (0, 0, .40)], [.055, .05], 'glass', light(a, .5), R0, k=.8, cap=.1); T('Lip', [(0, 0, .39), (0, 0, .42)], [.068]*2, 'glass', light(a, .6), R0, k=.8, cap=.2)
        T('Cork', [(0, 0, .40), (0, 0, .48)], [.042, .048], 'wood', b, R0, k=.7, cap=.1); T('Band', [(0, 0, .275), (0, 0, .30)], [.066]*2, 'metal', c, R0, k=.7, cap=.1); B('Label', (0, -.085, .15), (.09, .07, .065), 'paper', '#f1e4c4', R0, k=.7, square=.3, keep=FRONT)
    elif t == 'lamp':
        T('Base', [(0, 0, 0), (0, 0, .05)], [.18, .17], 'metal', b, R0, k=1, cap=.1); T('Pole', [(0, 0, .04), (0, 0, .95)], [.022, .018], 'metal', b, R0, k=.6); T('Shade', [(0, 0, .86), (0, 0, 1.24)], [.26, .15], 'cloth', a, R0, k=1.2, cap=.04); B('Bulb', (0, 0, .84), (.07,)*3, 'glass', c, R0, k=.7)
    elif t in ('chair', 'table'):
        ch = t == 'chair'; h, w, e = (.46, .46, .46) if ch else (.74, 1.2, .72); X('Top', (0, 0, h), (w, e, .06), 'wood', a, k=1)
        for x in (1, -1):
            for y in (1, -1): T('Leg_%d_%d' % (x, y), [(x*(w/2-.05), y*(e/2-.05), 0), (x*(w/2-.06), y*(e/2-.06), h)], [.024, .03], 'wood', b, R0, k=.6)
        if ch:
            B('Cushion', (0, -.01, h+.05), (.21, .21, .05), 'cloth', c, R0, k=.9, square=.5)
            for s in (1, -1): T('Back_%d' % s, [(s*.19, .20, h), (s*.18, .25, h+.50)], [.026, .022], 'wood', b, R0, k=.6)
            for i in range(3): X('Slat_%d' % i, (0, .225+.01*i, h+.16+.14*i), (.36, .03, .08), 'wood', a, k=.6)
        else: X('Apron', (0, 0, h-.07), (w-.14, e-.14, .09), 'wood', dark(a, .15), k=.8)
    elif t == 'mushroom':
        T('Stem', [(0, 0, 0), (0, 0, .28), (0, 0, .52)], [.17, .12, .13], 'cloth', b, R0, k=1, cap=.2); B('Cap', (0, 0, .52), (.44, .44, .34), 'leaf', a, R0, k=1.5, keep=lambda p: p[2] > -.12, seam='x'); T('Gills', [(0, 0, .47), (0, 0, .50)], [.43]*2, 'cloth', dark(b, .12), R0, k=1, cap=.05)
        for i, (q, p) in enumerate(((-90, 38), (-30, 55), (-150, 55), (40, 42), (130, 45), (0, 85))):
            q, p = math.radians(q), math.radians(p); n = np.array([math.cos(q)*math.cos(p), math.sin(q)*math.cos(p), math.sin(p)]); B('Spot_%d' % i, np.array([0, 0, .52])+n*np.array([.43, .43, .335]), (.07, .07, .05), 'leaf', c, R0, k=.6)
    elif t == 'book':
        X('Pages', (0, 0, .05), (.34, .46, .08), 'paper', '#f4ecd8', k=.9)
        for z in (.005, .097): X('Cover_%.3f' % z, (0, 0, z), (.37, .50, .014), 'cloth', a, k=.9)
        X('Spine', (-.185, 0, .05), (.02, .505, .107), 'cloth', dark(a, .2), k=.7); B('Emblem', (0, 0, .104), (.07, .07, .012), 'metal', c, R0, k=.7)
    elif t == 'car':
        B('Body', (0, 0, .42), (.62, 1.15, .26), 'paint', a, R0, k=1.4, square=.45); B('Cabin', (0, .10, .74), (.50, .58, .28), 'glass', '#23303c', R0, k=1.1, square=.4); B('RoofTop', (0, .10, .93), (.43, .48, .11), 'paint', a, R0, k=.9, square=.4)
        for x in (1, -1):
            for y in (-.68, .68):
                T('Tire_%d_%.2f' % (x, y), [(x*.48, y, .24), (x*.66, y, .24)], [.24]*2, 'rubber', '#1e1f24', R0, k=.9, cap=.1, up=(0, 0, 1), seam='x'); B('Hub_%d_%.2f' % (x, y), (x*.67, y, .24), (.04, .12, .12), 'metal', b, R0, k=.6, seam='x')
            B('Light_%d' % x, (x*.36, -1.02, .48), (.12, .10, .10), 'glass', '#fff3c4', R0, k=.6); B('Tail_%d' % x, (x*.38, 1.04, .48), (.11, .08, .08), 'glass', '#e0343a', R0, k=.5)
        X('Bumper', (0, -1.10, .30), (.96, .12, .10), 'metal', b, k=.8); X('BumperR', (0, 1.10, .30), (.96, .12, .10), 'metal', b, k=.8)
    else: raise ValueError('unknown prop '+t)
