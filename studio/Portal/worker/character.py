"""Characters: human, elf, robot and standing animals, assembled from the kit."""
import math
import numpy as np
from kit import FRONT, rot, mix, dark, light

HUMANOID = ('human', 'elf', 'robot')
SNOUT = ('dog', 'fox', 'bear')


def character(K, d, pose='A'):
    S = K.S; tune = d.get('tune', {}); H = S['H']*tune.get('height', 1); heads = S['heads']/tune.get('head', 1)
    hh = H/heads; robot = d['species'] == 'robot'; animal = d['species'] not in HUMANOID
    fat = {'slim': .88, 'normal': 1, 'chubby': 1.22}[d.get('build', 'normal')]
    zc = H-hh*.5; hr = np.array([.5*hh*S['hw'], .47*hh, .5*hh])
    zN = H-hh*.96; leg = zN*.46; sw = S['sh']*H*fat; lr = S['limb']*H*(.5+.5*fat); zS = zN-lr*1.15
    skin = d['fur'] if animal else d['skin']; belly = d.get('belly') or light(skin, .55)
    top, bot, top_c, bot_c = d['top'], d['bottom'], d['top_color'], d['bottom_color']
    hx = sw*.50; J = K.joints
    a = math.radians(0 if pose == 'T' else 48); arm = zN*(.47 if S['heads'] < 4 else .43); dirv = np.array([math.cos(a), 0, -math.sin(a)])
    sh = np.array([sw*.98, 0, zS]); el = sh+dirv*arm*.5; wr = sh+dirv*arm*.96; tip = wr+dirv*lr*2
    J.update(root=(0, 0, 0), pelvis=(0, 0, leg*1.02), spine1=(0, 0, leg+(zS-leg)*.28), spine2=(0, 0, leg+(zS-leg)*.55),
             spine3=(0, 0, leg+(zS-leg)*.80), neck=(0, 0, zN-lr*.2), head=(0, 0, zN+hh*.06), headtop=(0, 0, H))
    for s, q in ((1, 'l'), (-1, 'r')):
        m = np.array([s, 1, 1])
        J.update({'clav_'+q: np.array([sw*.25, 0, zS])*m, 'arm_'+q: sh*m, 'fore_'+q: el*m+np.array([0, .004, 0]), 'hand_'+q: wr*m, 'tip_'+q: tip*m,
                  'thigh_'+q: (s*hx, 0, leg*.98), 'calf_'+q: (s*hx, -.004, leg*.53), 'foot_'+q: (s*hx, .004, leg*.13),
                  'ball_'+q: (s*hx, -lr*1.1, lr*.35), 'toe_'+q: (s*hx, -lr*2.1, lr*.35)})
    # legs and shoes
    bare = bot in ('shorts', 'skirt', 'none') or top == 'dress'; lc, lrole = (skin, 'skin') if bare else (bot_c, 'bottom')
    if robot: lc, lrole = (bot_c, 'metal')
    wide = 1.0 if bare else 1.22
    for s, q in ((1, 'l'), (-1, 'r')):
        B = ('thigh_'+q, 'calf_'+q); shoe = d['shoes_color']; FB = ('foot_'+q, 'ball_'+q)
        K.tube('Leg_'+q, [(s*hx, 0, leg*1.06), (s*hx, 0, leg*.55), (s*hx, 0, leg*.12)], [lr*1.15*wide, lr*wide, lr*(.86 if bare else 1.12)], lrole, lc, B, k=.85, cap=.25)
        if bot == 'shorts' and top != 'dress': K.tube('Shorts_'+q, [(s*hx, 0, leg*1.08), (s*hx, 0, leg*.56)], [lr*1.35, lr*1.45], 'bottom', bot_c, B, k=.8, cap=.12)
        if robot: K.ball('Knee_'+q, (s*hx, -lr*.2, leg*.55), (lr*1.25,)*3, 'metal', d['accent'], B, k=.6)
        K.ball('Shoe_'+q, (s*hx, -lr*.62, lr*.62), (lr*1.28, lr*2.0, lr*.80), 'shoes', shoe, FB, k=.9, square=.12)
        K.ball('Sole_'+q, (s*hx, -lr*.64, lr*.20), (lr*1.36, lr*2.1, lr*.24), 'shoes', light(shoe, .75) if d.get('shoe_style') == 'sneaker' else dark(shoe, .45), FB, k=.6, square=.3)
        if d.get('shoe_style') == 'boots': K.tube('Boot_'+q, [(s*hx, 0, lr*.8), (s*hx, 0, leg*.46)], [lr*1.25, lr*1.4], 'shoes', shoe, ('calf_'+q,), k=.7, cap=.1)
    # torso
    Sp = ('pelvis', 'spine1', 'spine2', 'spine3'); dep = .80 if S['heads'] < 4 else .68
    tc, trole = (top_c, 'top') if top != 'none' else (skin, 'skin')
    if robot or top == 'armor': trole = 'metal'
    covered = bot != 'none' and top not in ('dress', 'robe')
    K.tube('Hips', [(0, 0, leg*.82), (0, 0, leg*1.25)], [(sw*.98, sw*dep*.98), (sw*.94, sw*dep*.95)], ('metal' if robot else 'bottom') if covered else trole, bot_c if covered else tc, Sp[:2], k=.9, cap=.5)
    w0 = .86 if bot == 'skirt' or top in ('dress', 'robe') else 1.10
    zb = leg*(.98 if top in ('suit', 'jacket', 'hoodie') else 1.10)
    K.tube('Torso', [(0, 0, zb), (0, 0, leg+(zS-leg)*.3), (0, 0, leg+(zS-leg)*.68), (0, 0, zS+lr*.55)],
           [(sw*w0, sw*dep*w0), (sw*1.0, sw*dep*1.02), (sw*1.0, sw*dep), (sw*.56, sw*dep*.58)] if top != 'none'
           else [(sw*.98, sw*dep), (sw*1.0, sw*dep*1.06), (sw*.96, sw*dep), (sw*.55, sw*dep*.56)], trole, tc, Sp, k=1.15, cap=.35)
    fy = lambda z, o=1.0: -sw*dep*o*float(np.interp((z-zb)/(zS+lr*.55-zb), [0, .33, .68, 1], [1.10, 1.02, 1.0, .58]))
    chest, mid = leg+(zS-leg)*.78, leg+(zS-leg)*.45
    K.tube('Neck', [(0, 0, zS), (0, 0, zN+hh*.10)], [lr*.95, lr*.9], 'metal' if robot else 'skin', skin, ('spine3', 'neck'), k=.6, cap=.1)
    g = dict(sw=sw, dep=dep, leg=leg, lr=lr, zS=zS, zN=zN, zb=zb, wr=wr, dirv=dirv, H=H, fy=fy, chest=chest, mid=mid, sh=sh, el=el, arm=arm, tc=tc, trole=trole, Sp=Sp)
    clothes(K, d, g, animal, robot, belly)
    # arms
    sleeve = {'tshirt': .42, 'dress': .30, 'none': 0}.get(top, 1)
    for s, q in ((1, 'l'), (-1, 'r')):
        m = np.array([s, 1, 1]); B = ('arm_'+q, 'fore_'+q); st = (sh-dirv*lr*.55)*m
        if sleeve < 1: K.tube('Arm_'+q, [st, el*m, wr*m], [lr*.92, lr*.82, lr*.74], 'skin', skin, B, k=.75, cap=.3)
        if sleeve:
            K.tube('Sleeve_'+q, [st, (sh+dirv*arm*.5*min(1, sleeve*1.1))*m, (sh+dirv*arm*(.98 if sleeve == 1 else sleeve))*m], [lr*1.12, lr*1.10, lr*(1.7 if top == 'robe' else 1.12)],
                   trole, tc, ('clav_'+q,)+B if sleeve == 1 else ('clav_'+q, 'arm_'+q), k=.8, cap=.25)
        if sleeve == 1:
            cc = '#f7f5f2' if d.get('santa') else (d.get('inner_color') or '#f4f4f4') if top in ('suit', 'shirt') else dark(tc, .18)
            K.tube('Cuff_'+q, [(wr-dirv*lr*.28)*m, (wr+dirv*lr*.22)*m], [lr*(1.78 if top == 'robe' else 1.30)]*2, trole, cc, ('fore_'+q,), k=.6, cap=.15)
        hc, hrole = (d['accent'], 'metal') if robot else (skin, 'skin')
        K.ball('Hand_'+q, (wr+dirv*lr*1.05)*m, (lr*1.02, lr*.80, lr*1.22), hrole, hc, ('hand_'+q,), k=.8, R=None if S.get('block') else rot(ay=s*(math.degrees(a)-90)))
        K.ball('Thumb_'+q, (wr+dirv*lr*.8)*m+np.array([0, -lr*.82, lr*.18]), (lr*.36, lr*.52, lr*.40), hrole, hc, ('hand_'+q,), k=.45)
    # head
    HB = ('head',); C = np.array([0, 0, zc])
    depth = lambda x, z: .88 if S.get('block') else math.sqrt(max(0, 1-x*x-z*z))
    on = lambda x, z, push=1.0: np.array([x*hr[0], -hr[1]*push*depth(x, z), z*hr[2]])+C
    K.ball('Head', C, hr, 'metal' if robot else 'skin', skin, HB, k=1.2 if S.get('block') else 1.5, square=.35 if robot else .06)
    if robot: robot_face(K, d, C, hr, HB)
    else: face(K, d, C, hr, on, HB, animal, skin, belly)
    if animal: ears_tail(K, d, C, hr, HB, skin, belly, g)
    elif not robot:
        for s in (1, -1):
            K.ball('Ear_%d' % s, C+np.array([s*hr[0]*.97, hr[1]*.02, -hr[2]*.12]), (hr[0]*.12, hr[1]*.15, hr[2]*.19), 'skin', skin, HB, k=.5)
            if d['species'] == 'elf':
                K.tube('ElfEar_%d' % s, [C+np.array([s*hr[0]*x, hr[1]*y, hr[2]*z]) for x, y, z in ((.92, 0, -.10), (1.25, .12, .06), (1.62, .25, .30))],
                       [(hr[0]*.14, hr[1]*.08), (hr[0]*.12, hr[1]*.07), (hr[0]*.02, hr[1]*.02)], 'skin', skin, HB, k=.5)
        hair(K, d, C, hr, HB)
    extras(K, d, C, hr, HB, g)


def clothes(K, d, g, animal, robot, belly):
    sw, dep, leg, lr, zS, zN, zb, fy, chest, mid, tc, Sp = (g[x] for x in ('sw', 'dep', 'leg', 'lr', 'zS', 'zN', 'zb', 'fy', 'chest', 'mid', 'tc', 'Sp'))
    top, bot, acc = d['top'], d['bottom'], d['accent']; inner = d.get('inner_color') or '#f4f4f4'; SP = Sp[1:]
    if top in ('suit', 'jacket', 'shirt') and not d.get('santa'):
        if top != 'shirt':
            K.ball('ShirtV', (0, fy(chest, .90), chest+lr*.15), (sw*.40, sw*dep*.18, (zS-leg)*.30), 'top', inner, SP[1:], k=.6, keep=FRONT)
            for s in (1, -1):
                K.tube('Lapel_%d' % s, [(s*sw*.42, fy(zS)*.80, zS+lr*.35), (s*sw*.40, fy(chest, 1.07), chest-lr*.1), (s*sw*.04, fy(mid, 1.06), mid+lr*.1)],
                       [(lr*.42, lr*.13), (lr*.62, lr*.14), (lr*.12, lr*.08)], 'top', dark(tc, .22), SP[1:], k=.5)
                K.ball('Pocket_%d' % s, (s*sw*.62, fy(leg*1.18, .86), leg*1.22), (sw*.24, lr*.22, lr*.16), 'top', dark(tc, .22), ('spine1',), k=.4, keep=FRONT)
        for s in (1, -1):
            K.tube('Collar_%d' % s, [(s*lr*.95, lr*.5, zN-lr*.1), (s*lr*.95, -lr*.6, zN-lr*.2), (s*lr*.18, fy(zS, .98)-lr*.1, zS+lr*.15)],
                   [(lr*.34, lr*.16), (lr*.46, lr*.17), (lr*.14, lr*.1)], 'top', inner if top != 'shirt' else light(tc, .2), ('spine3', 'neck'), k=.45)
        if d.get('tie'):
            K.tube('Tie', [(0, fy(zS, 1.05)-lr*.25, zS+lr*.1), (0, fy(chest, 1.1)-lr*.12, chest), (0, fy(mid, 1.06)-lr*.1, mid+lr*.2)], [(lr*.22, lr*.16), (lr*.28, lr*.12), (lr*.42, lr*.10)], 'accent', acc, SP[1:], k=.45)
        for i, z in enumerate((mid-lr*.1, mid-lr*1.1)): K.decal('Button_%d' % i, (0, fy(z, 1.03), z), (lr*.20, lr*.16, lr*.20), dark(tc, .6), SP[:2], role='top', k=.35)
    if top == 'hoodie':
        K.tube('Hood', [(sw*.60, -lr*.1, zS+lr*.5), (sw*.42, sw*dep*.75, zS+lr*.7), (-sw*.42, sw*dep*.75, zS+lr*.7), (-sw*.60, -lr*.1, zS+lr*.5)], [lr*.62, lr*.95, lr*.95, lr*.62], 'top', dark(tc, .10), ('spine3',), k=.65, up=(0, 0, 1), seam='z')
        K.ball('Pouch', (0, fy(mid, .90), mid-lr*.7), (sw*.62, sw*dep*.20, lr*1.0), 'top', dark(tc, .14), SP[:2], k=.6, keep=FRONT, square=.3)
        for s in (1, -1): K.tube('String_%d' % s, [(s*lr*.5, fy(zS, 1.05)-lr*.1, zS+lr*.1), (s*lr*.55, fy(chest, 1.06), chest-lr*.4)], [lr*.09, lr*.11], 'top', '#f5f5f5', ('spine3',), k=.35)
    if top == 'tshirt': K.decal('Badge', (0, fy(chest, .98), chest-lr*.3), (sw*.34, lr*.28, sw*.34), acc, SP[1:], role='top')
    if top == 'armor' or robot:
        K.ball('ChestPlate', (0, fy(chest, .40), chest-lr*.1), (sw*1.02, sw*dep*.72, (zS-leg)*.36), 'metal', light(tc, .12), SP[1:], k=.9, square=.15)
        K.decal('Core', (0, fy(chest, 1.16), chest), (lr*.5, lr*.3, lr*.5), acc, SP[1:], role='accent')
        for s, q in ((1, 'l'), (-1, 'r')):
            K.ball('Pauldron_'+q, g['sh']*np.array([s, 1, 1])+np.array([s*lr*.2, 0, lr*.35]), (lr*1.75, lr*1.65, lr*1.35), 'metal', light(tc, .06), ('clav_'+q, 'arm_'+q), k=.8)
        K.tube('Belt', [(0, 0, leg*1.06), (0, 0, leg*1.24)], [(sw*1.08, sw*dep*1.1)]*2, 'accent', dark(acc, .2), Sp[:2], k=.9, cap=.1)
    if top in ('dress', 'robe') or bot == 'skirt':
        own = top in ('dress', 'robe'); c = tc if own else d['bottom_color']; z1 = leg*(.16 if top == 'robe' else .50); r = 1.42 if top == 'robe' else 1.5; LB = ('pelvis', 'thigh_l', 'thigh_r')
        K.tube('Skirt', [(0, 0, leg*1.34), (0, 0, leg*.95), (0, 0, z1)], [(sw*.92, sw*dep*.95), (sw*1.18, sw*dep*1.25), (sw*r, sw*dep*r*1.12)], 'top' if own else 'bottom', c, LB, k=1.1, cap=.06)
        K.tube('Hem', [(0, 0, z1+lr*.25), (0, 0, z1-lr*.12)], [(sw*r*1.02, sw*dep*r*1.14)]*2, 'top' if own else 'bottom', '#ffffff' if d.get('santa') else light(c, .45), LB, k=1.1, cap=.05)
        if not d.get('santa'): K.tube('Sash', [(0, 0, leg*1.22), (0, 0, leg*1.42)], [(sw*1.05, sw*dep*1.07)]*2, 'accent', acc, Sp[:2], k=.9, cap=.1)
    if d.get('santa'):
        K.tube('SantaBelt', [(0, 0, leg*1.20), (0, 0, leg*1.42)], [(sw*1.12, sw*dep*1.15)]*2, 'accent', '#221d20', Sp[:2], k=.9, cap=.1)
        K.ball('Buckle', (0, -sw*dep*1.15, leg*1.31), (lr*.5, lr*.22, lr*.42), 'accent', '#e9b93a', Sp[:2], k=.4, square=.5)
        K.tube('FurTrim', [(0, 0, zb-lr*.15), (0, 0, zb+lr*.45)], [(sw*1.17, sw*dep*1.19)]*2, 'top', '#f7f5f2', Sp[:2], k=.9, cap=.4)
        K.tube('FurFront', [(0, fy(zS, 1.0)-lr*.1, zS+lr*.2), (0, fy(mid, 1.06), mid)], [(lr*.42, lr*.22)]*2, 'top', '#f7f5f2', Sp, k=.5)
    if animal and top == 'none': K.ball('Belly', (0, -sw*dep*.36, leg+(zS-leg)*.36), (sw*.74, sw*dep*.76, (zS-leg)*.46), 'skin', belly, Sp, k=.8, keep=FRONT)


def face(K, d, C, hr, on, HB, animal, skin, belly):
    S = K.S; e = S['eye']*d.get('tune', {}).get('eye', 1); ez, ex = -.10, .40; blk = S.get('block'); snout = d['species'] in SNOUT
    if animal:
        mz = np.array([0, -hr[1]*.80, -hr[2]*.36]); big = {'bear': .40, 'dog': .46, 'fox': .38}.get(d['species'], .34)
        K.ball('Muzzle', C+mz, (hr[0]*big, hr[1]*(.52 if snout else .30), hr[2]*big*.74), 'skin', belly, HB, k=.8)
        K.ball('Nose', C+mz+np.array([0, -hr[1]*(.50 if snout else .28), hr[2]*.12]), (hr[0]*.125, hr[1]*.09, hr[2]*.085), 'face', '#2a2226' if snout else '#e98a96', HB, k=.45)
    for s in (1, -1):
        R = None if blk else rot(az=s*20)
        if S.get('dots'):
            p = on(s*ex, ez, .985); K.decal('Eye_%d' % s, p, (hr[0]*.115*e/.8, hr[1]*.09, hr[2]*.15*e/.8), '#17141c', HB, R)
            K.decal('Glint_%d' % s, p+np.array([-hr[0]*.03, -hr[1]*.075, hr[2]*.055]), (hr[0]*.034, hr[1]*.02, hr[2]*.034), '#ffffff', HB, R, k=.3)
            continue
        tall = 1.32 if S.get('toon') else 1.08; w, h = hr[0]*.215*e, hr[2]*.225*e*tall; p = on(s*ex, ez, .955)
        K.decal('EyeWhite_%d' % s, p, (w, hr[1]*.10, h), '#fbfbfd', HB, R, k=.7)
        q = p+np.array([-s*w*.05, -hr[1]*.052, -h*.03]); K.decal('Iris_%d' % s, q, (w*.74, hr[1]*.066, h*.80), d['eyes'], HB, R, k=.6)
        q = q+np.array([0, -hr[1]*.026, 0]); K.decal('Pupil_%d' % s, q, (w*.42, hr[1]*.055, h*.50), '#120f18', HB, R, k=.5)
        q = q+np.array([-w*.22, -hr[1]*.034, h*.34]); K.decal('Glint_%d' % s, q, (w*.20, hr[1]*.03, h*.18), '#ffffff', HB, R, k=.35)
        if not blk:
            K.tube('Lash_%d' % s, [on(s*(ex-.21*e), ez+.17*e*tall, 1.03), on(s*ex, ez+.255*e*tall, 1.03), on(s*(ex+.22*e), ez+.15*e*tall, 1.03)],
                   [hr[2]*.016, hr[2]*(.042 if S.get('toon') else .030), hr[2]*.016], 'face', '#1d1620', HB, k=.35, nl=6)
        bc = dark(skin, .45) if animal else dark(d['hair_color'], .35); b = max(e, .8)
        K.tube('Brow_%d' % s, [on(s*(ex-.17), ez+.45*b, 1.02), on(s*(ex+.02), ez+.48*b, 1.02), on(s*(ex+.20), ez+.37*b, 1.02)], [hr[2]*.016, hr[2]*.032, hr[2]*.014], 'face', bc, HB, k=.35, nl=6)
    if not animal: K.ball('NoseTip', on(0, -.30), (hr[0]*.06, hr[1]*.06, hr[2]*.05), 'skin', mix(skin, '#d06a50', .18), HB, k=.4)
    if not S.get('toon'):
        for s in (1, -1): K.decal('Cheek_%d' % s, on(s*.60, -.40, .965), (hr[0]*.135, hr[1]*.05, hr[2]*.085), mix(skin, '#f0656a', .32), HB, None if blk else rot(az=s*36), k=.45)
    if animal: m = [C+np.array([x*hr[0], -hr[1]*(1.30 if snout else 1.10)+abs(x)*hr[1]*.3, hr[2]*(-.46+abs(x)*.25)]) for x in (-.15, 0, .15)]
    else: m = [on(-.15, -.52, 1.01), on(0, -.58, 1.01), on(.15, -.52, 1.01)]
    K.tube('Mouth', m, [hr[2]*.012, hr[2]*.024, hr[2]*.012], 'face', '#9c3440', HB, k=.35, nl=8)


def robot_face(K, d, C, hr, HB):
    K.ball('Visor', C+np.array([0, -hr[1]*.34, -hr[2]*.08]), (hr[0]*.84, hr[1]*.76, hr[2]*.50), 'face', '#14161f', HB, k=1, square=.35)
    for s in (1, -1):
        K.decal('LedEye_%d' % s, C+np.array([s*hr[0]*.34, -hr[1]*1.07, -hr[2]*.04]), (hr[0]*.13, hr[1]*.06, hr[2]*.19), d['eyes'], HB)
        K.ball('EarCap_%d' % s, C+np.array([s*hr[0]*1.02, 0, 0]), (hr[0]*.16, hr[1]*.30, hr[2]*.30), 'accent', d['accent'], HB, k=.6)
    K.tube('LedMouth', [C+np.array([x*hr[0], -hr[1]*1.09, -hr[2]*z]) for x, z in ((-.16, .28), (0, .35), (.16, .28))], [hr[2]*.02]*3, 'face', d['eyes'], HB, k=.35, nl=8)
    K.tube('Antenna', [C+np.array([0, 0, hr[2]*.9]), C+np.array([0, 0, hr[2]*1.35])], [hr[0]*.05, hr[0]*.035], 'metal', '#8a8fa0', HB, k=.4)
    K.ball('AntennaTip', C+np.array([0, 0, hr[2]*1.42]), (hr[0]*.12,)*3, 'accent', d['accent'], HB, k=.5)


def ears_tail(K, d, C, hr, HB, skin, belly, g):
    sp = d['species']; inner = mix(belly, '#f08a98', .45); sw, dep, leg, lr = g['sw'], g['dep'], g['leg'], g['lr']
    rr = lambda *v: [(hr[0]*x, hr[1]*y) for x, y in v]
    for s in (1, -1):
        P = lambda x, y, z: C+np.array([s*x*hr[0], y*hr[1], z*hr[2]])
        if sp in ('cat', 'fox'):
            h = 1.50 if sp == 'cat' else 1.66
            K.tube('Ear_%d' % s, [P(.50, .02, .66), P(.64, .02, 1.05), P(.74, .02, h)], rr((.34, .17), (.22, .12), (.035, .03)), 'skin', skin, HB, k=.7)
            K.tube('EarIn_%d' % s, [P(.53, -.13, .76), P(.64, -.10, 1.04), P(.71, -.05, h*.92)], rr((.20, .08), (.13, .07), (.02, .02)), 'skin', inner, HB, k=.5)
        elif sp == 'rabbit':
            K.tube('Ear_%d' % s, [P(.34, .05, .80), P(.42, .05, 1.45), P(.52, .12, 2.05)], rr((.17, .12), (.24, .13), (.10, .07)), 'skin', skin, HB, k=.7)
            K.tube('EarIn_%d' % s, [P(.35, -.07, .95), P(.42, -.08, 1.45), P(.51, .02, 1.92)], rr((.08, .05), (.14, .06), (.05, .03)), 'skin', inner, HB, k=.5)
        elif sp == 'bear':
            K.ball('Ear_%d' % s, P(.70, .02, .80), (hr[0]*.30, hr[1]*.16, hr[2]*.29), 'skin', skin, HB, k=.7)
            K.decal('EarIn_%d' % s, P(.70, -.10, .80), (hr[0]*.18, hr[1]*.08, hr[2]*.17), inner, HB, role='skin')
        else:
            K.tube('Ear_%d' % s, [P(.62, .02, .72), P(1.10, 0, .42), P(1.20, -.05, -.30)], rr((.14, .24), (.17, .34), (.10, .20)), 'skin', d.get('ear_color') or dark(skin, .30), HB, k=.75)
    y0 = sw*dep
    if sp in ('rabbit', 'bear'): K.ball('Tail', (0, y0*1.05, leg*1.12), (lr*1.1,)*3, 'skin', belly if sp == 'rabbit' else skin, ('pelvis',), k=.6)
    else:
        f = {'fox': 1.75, 'cat': .62}.get(sp, .72)
        K.tube('Tail', [(0, y0*.8, leg*1.05), (0, y0*1.9, leg*1.12), (0, y0*2.5, leg*1.65), (0, y0*2.3, leg*2.1)], [lr*.6*f, lr*f, lr*f*1.05, lr*.35*f], 'skin', skin, ('pelvis',), k=.7, up=(1, 0, 0), seam='x', color2=belly if sp == 'fox' else None)


def hair(K, d, C, hr, HB):
    st, col, tip = d['hair_style'], d['hair_color'], d.get('hair_tip') or None; blk = K.S.get('block')
    if st == 'none': return
    def keep(p):  # leave the face open
        x, y, z = p
        return not (y < -.10 and z < .28-abs(x)*.25) and not z < -.52
    K.ball('HairCap', C+np.array([0, hr[1]*.05, hr[2]*.06]), hr*(np.array([1.09, 1.13, 1.10]) if d['hat'] not in ('cap', 'beanie', 'hardhat', 'helmet') else 1.05), 'hair', col, HB, k=1.35, keep=keep, seam='x')
    P = lambda x, y, z: C+np.array([x*hr[0], y*hr[1], z*hr[2]])
    def L(name, pts, r, **k):
        o = dict(k=.62, color2=tip); o.update(k)
        K.tube(name, [P(*p) for p in pts], [(hr[0]*a, hr[1]*b) for a, b in r], 'hair', col, HB, **o)
    if st == 'spiky':
        for i, (x, y, z, dx, dz) in enumerate([(-.62, -.45, .62, -.55, .42), (-.25, -.55, .82, -.25, .72), (.20, -.55, .84, .30, .75), (.60, -.40, .64, .62, .42), (-.55, .25, .70, -.62, .60),
                                               (0, .15, 1.0, .05, .85), (.55, .25, .70, .62, .60), (-.5, .75, .2, -.6, .1), (.5, .75, .2, .6, .1), (0, .85, .45, 0, .45)]):
            L('Spike_%d' % i, [(x*.8, y*.8, z*.8), (x+dx*.45, y*1.05, z+dz*.35), (x+dx*.95, y*1.1, z+dz*.75)], [(.30, .26), (.20, .17), (.02, .02)])
        for i, x in enumerate((-.45, -.12, .22, .52)): L('Bang_%d' % i, [(x*.7, -.80, .78), (x, -1.10, .50), (x*1.15, -1.08, .22)], [(.20, .12), (.17, .10), (.02, .02)], k=.5)
        return
    for i, (x0, x1, z1) in enumerate([(.10, -.22, .26), (.05, -.55, .16), (-.02, -.84, -.02), (.16, .40, .28), (.22, .72, .10)]):  # bangs sweep from the parting
        if d['hat'] in ('cap', 'beanie', 'hardhat', 'helmet'): L('Bang_%d' % i, [(x1*.6, -.98, .36), (x1, -1.06, min(z1, .12))], [(.22, .10), (.05, .04)], k=.5, color2=None); continue  # the hat covers the roots
        yy = -math.sqrt(max(.05, 1.16-x1*x1-z1*z1)); ym = -math.sqrt(max(.05, 1.28-(x0+x1)**2/4-.36))
        L('Bang_%d' % i, [(x0, -.70, .96), ((x0+x1)*.5, ym*1.03, .66), (x1, yy, z1)], [(.13, .12), (.24, .13), (.05, .05)], k=.55, color2=None)
    end = {'short': -.42, 'bob': -1.02, 'long': -2.3, 'ponytail': -.30, 'twintail': -.35, 'bun': -.30, 'braid': -.40}[st]
    side = {'short': -.30, 'bob': -1.0, 'long': -1.9}.get(st, -.55)
    for s in (1, -1): L('Side_%d' % s, [(s*.86, -.42, .52), (s*1.06, -.42, -.12), (s*(1.04 if st == 'bob' else .98), -.40, side)], [(.15, .20), (.17, .24), (.12, .18) if st == 'bob' else (.05, .07)])
    nb = 7 if st in ('bob', 'long') else 5
    for i in range(nb):
        a = math.radians(-78+156*i/(nb-1)); x, y = math.sin(a), math.cos(a); o = 1.14 if st == 'bob' else 1.02
        L('Back_%d' % i, [(x*.92, y*.98, .45), (x*1.08, y*1.12, -.25), (x*o, y*(.86 if st == 'long' else 1.02), end)], [(.24, .17), (.31, .21), (.05, .05) if st == 'short' else (.12, .10)], up=(0, -1, 0) if blk else (x, y, 0))
    if st == 'ponytail':
        K.ball('HairTie', P(0, 1.12, .55), hr*.17, 'accent', d['accent'], HB, k=.5)
        L('Pony', [(0, 1.05, .55), (0, 1.75, .45), (0, 1.80, -.50), (0, 1.45, -1.35)], [(.16, .16), (.34, .30), (.32, .28), (.05, .05)], k=.8, up=(1, 0, 0), seam='x')
    if st in ('twintail', 'braid'):
        for s in (1, -1):
            K.ball('HairTie_%d' % s, P(s*1.02, .30, .30), hr*.15, 'accent', d['accent'], HB, k=.45)
            if st == 'twintail': L('Twin_%d' % s, [(s*1.0, .30, .32), (s*1.55, .30, .15), (s*1.62, .25, -.75), (s*1.40, .15, -1.50)], [(.14, .14), (.28, .26), (.26, .24), (.04, .04)], k=.75)
            else:
                for q in range(5): K.ball('Braid_%d_%d' % (s, q), P(s*(1.12+.02*q), -.05-.05*q, .05-.36*q), hr*np.array([.21, .20, .22])*(1-.08*q), 'hair', tip if tip and q > 2 else col, HB, k=.55)
    if st == 'bun':
        K.ball('Bun', P(0, .45, 1.16), hr*np.array([.42, .42, .36]), 'hair', tip or col, HB, k=.8)
        K.tube('BunBand', [P(0, .36, .92), P(0, .40, 1.02)], [hr[0]*.33]*2, 'accent', d['accent'], HB, k=.5, cap=.1)


def extras(K, d, C, hr, HB, g):
    lr, sw, dep, zS, zN, leg, fy, chest = (g[x] for x in ('lr', 'sw', 'dep', 'zS', 'zN', 'leg', 'fy', 'chest')); acc = d['accent']
    P = lambda x, y, z: C+np.array([x*hr[0], y*hr[1], z*hr[2]])
    rr = lambda *v: [(hr[0]*x, hr[1]*y) for x, y in v]
    if d['glasses'] != 'none':
        c = d['glasses_color']; y = -1.12; rnd = d['glasses'] == 'round'; r = .33 if rnd else .31
        for s in (1, -1):
            K.ring('Rim_%d' % s, P(s*.41, y, -.10), hr[0]*r, hr[2]*(r if rnd else r*.74), hr[0]*.036, 'accent', c, HB, squarish=0 if rnd else 1)
            K.tube('Temple_%d' % s, [P(s*.74, y, -.06), P(s*1.07, -.66, -.06), P(s*1.07, .02, -.04)], [hr[0]*.032]*3, 'accent', c, HB, k=.35, nl=10, up=(0, 0, 1), seam='z')
        K.tube('Bridge', [P(-.10, y, -.05), P(0, y-.03, -.02), P(.10, y, -.05)], [hr[0]*.032]*3, 'accent', c, HB, k=.35, nl=5, up=(0, 0, 1), seam='z')
    h, hc = d['hat'], d['hat_color']
    if h == 'santa':
        K.tube('SantaHat', [P(0, .05, .72), P(0, .10, 1.30), P(.42, .18, 1.75), P(.98, .22, 1.48)], rr((.98, 1.02), (.66, .68), (.34, .34), (.12, .12)), 'hat', hc, HB, k=1.0)
        K.tube('SantaBrim', [P(0, .04, .56), P(0, .04, .84)], rr((1.13, 1.18), (1.13, 1.18)), 'hat', '#f8f6f3', HB, k=1.0, cap=.5)
        K.ball('SantaPom', P(1.05, .22, 1.38), hr*.22, 'hat', '#f8f6f3', HB, k=.6)
    elif h == 'witch':
        K.tube('Brim', [P(0, .05, .60), P(0, .05, .68)], rr((1.75, 1.8), (1.75, 1.8)), 'hat', hc, HB, k=1.2, cap=.06)
        K.tube('Cone', [P(0, .05, .64), P(0, .10, 1.35), P(.14, .22, 1.95), P(.42, .35, 2.28)], rr((.98, 1.0), (.58, .6), (.27, .27), (.04, .04)), 'hat', hc, HB, k=.9)
        K.tube('Band', [P(0, .05, .72), P(0, .06, .90)], rr((1.0, 1.02), (.91, .93)), 'accent', acc, HB, k=.9, cap=.05)
    elif h in ('cap', 'beanie', 'hardhat', 'helmet'):
        role = 'metal' if h == 'helmet' else 'hat'; lo = {'cap': .34, 'beanie': .22, 'hardhat': .36, 'helmet': -.15}[h]
        K.ball('HatDome', P(0, .04, .12), hr*np.array([1.24, 1.32, 1.22])*(1.06 if K.S.get('flat') else 1), role, hc, HB, k=1.3, keep=lambda p: p[2] > lo-.1 and not (h == 'helmet' and p[1] < -.35 and p[2] < .42), seam='x')
        if h == 'cap': K.ball('Visor', P(0, -1.36, .42), (hr[0]*.82, hr[1]*.62, hr[2]*.07), 'hat', dark(hc, .2), HB, k=.8, R=rot(ax=8))
        if h == 'beanie':
            K.tube('Fold', [P(0, .04, .20), P(0, .04, .50)], rr((1.27, 1.35), (1.22, 1.30)), 'hat', dark(hc, .18), HB, k=1, cap=.1)
            K.ball('Pom', P(0, .04, 1.44), hr*.22, 'hat', light(hc, .5), HB, k=.6)
        if h == 'hardhat':
            K.tube('HardBrim', [P(0, -.06, .36), P(0, -.06, .44)], rr((1.40, 1.54), (1.40, 1.54)), 'hat', hc, HB, k=1, cap=.1)
            K.tube('Ridge', [P(0, -1.12, .62), P(0, 0, 1.38), P(0, 1.16, .70)], [hr[0]*.12]*3, 'hat', light(hc, .3), HB, k=.5, up=(1, 0, 0), seam='x')
        if h == 'helmet': K.tube('Plume', [P(0, -.5, 1.15), P(0, .3, 1.65), P(0, 1.3, 1.05), P(0, 1.5, .2)], rr((.10, .14), (.16, .3), (.16, .3), (.04, .06)), 'accent', acc, HB, k=.6, up=(1, 0, 0), seam='x')
    elif h == 'crown':
        K.tube('CrownBand', [P(0, .02, .80), P(0, .02, 1.02)], rr((.78, .82), (.80, .84)), 'metal', hc, HB, k=.9, cap=.05)
        for i in range(7):
            a = 2*math.pi*i/7-math.pi/2; ca, sa = math.cos(a), math.sin(a)
            K.tube('CrownTip_%d' % i, [P(.74*ca, .02+.78*sa, .98), P(.80*ca, .02+.84*sa, 1.34)], [hr[0]*.13, hr[0]*.02], 'metal', hc, HB, k=.4)
        K.decal('Gem', P(0, -.81, .92), (hr[0]*.11, hr[1]*.08, hr[2]*.10), acc, HB, role='accent')
    if d['cape']:
        K.tube('Cape', [(0, sw*dep*.62, zS+lr*.5), (0, sw*dep*1.35, zS-(zS-leg)*.6), (0, sw*dep*1.95, leg*.25)], [(sw*.80, lr*.32), (sw*1.22, lr*.34), (sw*1.62, lr*.30)], 'accent', d['cape_color'], ('spine3', 'spine2', 'spine1', 'pelvis'), k=1.1, cap=.1)
        for s in (1, -1): K.ball('Clasp_%d' % s, (s*sw*.55, fy(zS, .85), zS+lr*.2), (lr*.34,)*3, 'accent', '#e2b64a', ('spine3',), k=.4)
    if d['scarf']:
        c = d['scarf_color']; K.tube('Scarf', [(0, -lr*.05, zN-lr*.75), (0, -lr*.05, zN+lr*.35)], [(lr*2.0, lr*1.95), (lr*1.75, lr*1.75)], 'accent', c, ('spine3', 'neck'), k=.9, cap=.5)
        K.tube('ScarfEnd', [(lr*.9, -lr*1.5, zN-lr*.5), (lr*1.1, fy(chest, 1.10)-lr*.2, chest), (lr*1.15, fy(leg*1.3, 1.1), leg*1.45)], [(lr*.5, lr*.24), (lr*.6, lr*.22), (lr*.62, lr*.2)], 'accent', dark(c, .12), ('spine3', 'spine2'), k=.55)
    if d.get('backpack'): K.ball('Backpack', (0, sw*dep*1.35, (zS+leg)*.52), (sw*.80, sw*dep*.62, (zS-leg)*.52), 'accent', d['backpack_color'], ('spine2', 'spine3'), k=.9, square=.3)
    if d.get('wings'):
        for s in (1, -1):
            for i in range(4):
                K.tube('Feather_%d_%d' % (s, i), [(s*sw*.3, sw*dep*.95, zS-lr*.8), (s*sw*(1.3+.12*i), sw*dep*1.5, zS+lr*(2.2-1.7*i)), (s*sw*(2.45-.28*i), sw*dep*1.6, zS+lr*(2.6-2.7*i))],
                       [(lr*.5, lr*.2), (lr*.85, lr*.2), (lr*.15, lr*.08)], 'accent', light(d['wings_color'], .1*i), ('spine3',), k=.55)
    if d['held'] != 'none': held(K, d, g, acc)


def held(K, d, g, acc):
    it, u = d['held'], g['lr']; p = (g['wr']+g['dirv']*u*1.25)*np.array([-1, 1, 1]); B = ('hand_r',)
    Q = lambda f, z=0: p+np.array([0, -f*u, z*u])  # f forward, z up from the palm
    O = lambda x, y, z: p+np.array([x*u, y*u, z*u])
    if it == 'sword':
        K.tube('Grip', [Q(-1.6), Q(1.2)], [u*.30]*2, 'accent', '#5a3a2a', B, k=.45, up=(0, 0, 1), seam='z'); K.ball('Pommel', Q(-1.9), (u*.42,)*3, 'metal', '#e2b64a', B, k=.4)
        K.ball('Guard', Q(1.5), (u*.30, u*.28, u*1.5), 'metal', '#e2b64a', B, k=.5)
        K.tube('Blade', [Q(1.5), Q(7.5), Q(10.4)], [(u*.16, u*.66), (u*.15, u*.60), (u*.02, u*.04)], 'metal', '#cfd6e2', B, k=.6, up=(1, 0, 0), seam='x')
    elif it == 'staff':
        K.tube('Staff', [O(0, -.4, 0)-np.array([0, 0, min(p[2]*.92, u*9)]), O(0, -.4, 7)], [u*.26, u*.30], 'accent', '#7a5233', B, k=.5); K.ball('Orb', O(0, -.4, 8), (u*1.1,)*3, 'accent', acc, B, k=.8)
    elif it == 'shield':
        K.ball('Shield', O(-.2, -1.2, 0), (u*3.0, u*.55, u*3.4), 'metal', acc, B, k=.9); K.decal('Boss', O(-.2, -1.65, 0), (u*.9, u*.5, u*.9), '#e2b64a', B, role='metal')
    elif it == 'book':
        K.box('Book', O(0, -1.2, .3), (u*2.6, u*.9, u*3.4), 'accent', acc, B); K.box('Pages', O(.15, -1.2, .3), (u*2.5, u*.66, u*3.5), 'accent', '#f3ead6', B)
    elif it == 'tablet':
        K.box('Tablet', O(0, -1.2, .6), (u*3.4, u*.35, u*4.4), 'accent', '#20222c', B); K.box('Screen', O(0, -1.4, .6), (u*3.0, u*.06, u*3.9), 'accent', '#7fd0ef', B)
    elif it == 'flower':
        K.tube('Stem', [O(0, -.5, -2), O(0, -.5, 3)], [u*.14]*2, 'accent', '#4f9a52', B, k=.35)
        for i in range(6):
            q = 2*math.pi*i/6; K.ball('Petal_%d' % i, O(.85*math.cos(q), -.6, 3.4+.85*math.sin(q)), (u*.6, u*.22, u*.6), 'accent', acc, B, k=.4)
        K.ball('Heart', O(0, -.75, 3.4), (u*.48, u*.3, u*.48), 'accent', '#f6c945', B, k=.4)
    elif it == 'gift':
        K.box('Gift', O(.6, -2.2, .6), (u*4, u*4, u*3.6), 'accent', acc, B); K.box('RibbonA', O(.6, -2.2, .6), (u*4.12, u*.9, u*3.7), 'accent', '#f6e3a1', B); K.box('RibbonB', O(.6, -2.2, .6), (u*.9, u*4.16, u*3.74), 'accent', '#f6e3a1', B)
        for s in (1, -1): K.ball('Bow_%d' % s, O(.6+s*.75, -2.2, 2.9), (u*.85, u*.45, u*.55), 'accent', '#f6e3a1', B, k=.45)
