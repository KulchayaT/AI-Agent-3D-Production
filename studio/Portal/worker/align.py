"""Line up one of the customer's pictures with the built shape. The shape never matches the picture exactly, so the
picture is bent a little, as if printed on a stiff rubber sheet, until outline, inner edges and known colours meet."""
import numpy as np, torch, cv2
import torch.nn.functional as T
from scipy import ndimage as ndi


def blur(x, s):
    r = int(3*s+1); g = torch.exp(-torch.arange(-r, r+1, device=x.device, dtype=x.dtype)**2/(2*s*s)); g = g/g.sum(); c = x.shape[1]
    return T.conv2d(T.conv2d(x, g.view(1, 1, -1, 1).expand(c, 1, -1, 1), padding=(r, 0), groups=c), g.view(1, 1, 1, -1).expand(c, 1, 1, -1), padding=(0, r), groups=c)


def spread(rgb, alpha):
    """Colours just inside the outline are carried outward, so no background is ever read."""
    mask = alpha > .5; inner = ndi.binary_erosion(mask, iterations=max(1, round(max(mask.shape)/500))); idx = ndi.distance_transform_edt(~inner, return_indices=True)[1]; return rgb[idx[0], idx[1]]


def edges(x):
    x = blur(x, 1.2); dx, dy = x[:, :, 1:-1, 2:]-x[:, :, 1:-1, :-2], x[:, :, 2:, 1:-1]-x[:, :, :-2, 1:-1]; return T.pad((dx**2+dy**2).sum(1, keepdim=True).sqrt(), (1, 1, 1, 1))


def match(col, a, ep, eg, g, hint, shade=.08, rim=1.2, jump=.1):
    """A first rough bend (pixels) on a coarse grid. Face, ears and things on the head can sit at another depth than in
    the picture, so every cell picks its own shift; neighbours should agree. Solved along rows and columns."""
    h, w = g.shape[2:]; step = max(1, h/80); size = (round(h/step), round(w/step)); tiny = lambda x: T.interpolate(x, size, mode='area'); C, A_, E, G, H, Q, R = map(tiny, (col, a, ep, g, hint[0], hint[1].clamp(max=1), eg)); nx, ny = round(size[0]*.18), 4
    lab = torch.tensor([(dx, dy) for dy in range(-ny, ny+1) for dx in range(-nx, nx+1)], device=g.device, dtype=torch.float32); P = lambda x: T.pad(x, (nx, nx, ny, ny), mode='replicate'); C, A_, E = P(C), P(A_), P(E); cost = []
    for dx, dy in lab.long().tolist():
        s = lambda x: x[:, :, ny+dy:ny+dy+size[0], nx+dx:nx+dx+size[1]]
        cost.append(((s(C)-H).abs().sum(1, keepdim=True).clamp(max=.8)*Q*2+(s(A_)-G).abs()*shade-rim*s(E)*R)[0, 0])
    cost = torch.stack(cost, -1)*G[0, 0, :, :, None]; cost = T.avg_pool2d(cost.permute(2, 0, 1)[None], 3, 1, 1)[0].permute(1, 2, 0); K = jump*((lab[:, None]-lab[None]).abs()*torch.tensor([1., 1.6], device=g.device)).sum(2).clamp(max=12)*1.; total = torch.zeros_like(cost)
    for dim in (0, 1):
        for rev in (False, True):
            c = cost.movedim(dim, 0); c = c.flip(0) if rev else c; m = [c[0]]
            for x in c[1:]: t = (m[-1][:, None]+K).min(2).values; m.append(x+t-t.min(1, keepdim=True).values)
            m = torch.stack(m); m = m.flip(0) if rev else m; total += m.movedim(0, dim)
    p = torch.softmax(-(total-total.min(2, keepdim=True).values)*12, 2); F = (p @ lab)*step; F = F.permute(2, 0, 1)[None]; q = blur(G, 2.); return blur(F*G, 2.)/q.clamp(min=.02)


def register(Z, N, rgb, alpha, hint=None, start=None, stiff=1., bend=.3, debug=None):
    """Returns where every cell of the shape's view reads the picture (-1..1), the bend, and how well the outlines match."""
    h, w = Z.shape; dev = Z.device; pic = torch.tensor(cv2.resize(rgb, (w, h), interpolation=cv2.INTER_AREA), device=dev).permute(2, 0, 1)[None]; a = torch.tensor(cv2.resize(alpha, (w, h), interpolation=cv2.INTER_AREA), device=dev)[None, None]; g = (Z > -8).float()[None, None]; g = -T.max_pool2d(-T.max_pool2d(g, 3, 1, 1), 3, 1, 1)
    zz = torch.where(Z > -8, Z, Z[Z > -8].min())[None, None]; Eg = edges(torch.cat([N.permute(2, 0, 1)[None]*.5, zz*6], 1)).clamp(max=.6)*g/.6; Ep = edges(pic*a+.5*(1-a)).clamp(max=.35)*a/.35; full = torch.tensor(cv2.resize(spread(rgb, alpha), (w, h), interpolation=cv2.INTER_AREA), device=dev).permute(2, 0, 1)[None]; col = blur(full, 1.2); half = torch.tensor([w/2, h/2], device=dev); yy, xx = torch.meshgrid(torch.arange(h, device=dev)+.5, torch.arange(w, device=dev)+.5, indexing='ij'); home = torch.stack([xx, yy], -1)[None]
    up = lambda D: T.interpolate(D, (h, w), mode='bicubic', align_corners=True); at = lambda x, F: T.grid_sample(x, (home+F.permute(0, 2, 3, 1))/half-1, align_corners=False); flow = start
    if hint is not None and start is None: flow = match(col, a, Ep, Eg, g, hint)
    def ncc(p, q, s): mp, mq = blur(p, s), blur(q, s); return (blur(p*q, s)-mp*mq)/((blur(p*p, s)-mp*mp).clamp(min=1e-3)*(blur(q*q, s)-mq*mq).clamp(min=1e-3)).sqrt()
    area = g.sum(); tie = .35
    if hint is None: stiff, bend, tie = stiff*12, bend*40, 2.5  # the main picture: the shape was made from it, so only large soft bends are right
    else: stiff, bend = stiff*2.2, bend*4  # printed marks on round things such as headphones must not be pulled wide
    with torch.enable_grad():
        for cell, sig, steps in ((h/4, 10, 100), (h/8, 6, 120), (h/16, 4, 140), (h/26, 2.5, 140))[2 if flow is not None else 0:]:
            gh, gw = round(h/cell)+1, max(3, round(w/cell)+1); D = torch.zeros(1, 2, gh, gw, device=dev) if flow is None else T.interpolate(flow, (gh, gw), mode='bilinear', align_corners=True); D0 = D.detach().clone(); D = D.detach().requires_grad_(True); opt = torch.optim.Adam([D], lr=cell*.012); ga, Ga, Gg = blur(a, sig), blur(g, sig), blur(Eg, sig*.5); cx, cy = w/(gw-1), h/(gh-1)
            for _ in range(steps):
                F = up(D); out = ((at(ga, F)-Ga)**2).sum()/area; sim = (ncc(blur(at(Ep, F), sig*.5), Gg, max(6, sig*2.5))*g).sum()/area; sx, sy = (D-D0)[:, :, :, 1:]-(D-D0)[:, :, :, :-1], (D-D0)[:, :, 1:]-(D-D0)[:, :, :-1]
                loss = out*12-tie*sim+stiff*8*((sx/cx)**2).mean()+stiff*8*((sy/cy)**2).mean()
                if hint is not None: loss = loss+1.2*((at(col, F)-hint[0]).abs().sum(1, keepdim=True).clamp(max=.9)*hint[1]).sum()/hint[1].sum()
                bx, by = D[:, :, :, 2:]-2*D[:, :, :, 1:-1]+D[:, :, :, :-2], D[:, :, 2:]-2*D[:, :, 1:-1]+D[:, :, :-2]; loss = loss+bend*stiff*(((bx/cx)**2).mean()+((by/cy)**2).mean())  # no sharp folds
                opt.zero_grad(); loss.backward(); opt.step()
            flow = D.detach()
    F = up(flow); hit = at(a, F) > .5; pos = (home+F.permute(0, 2, 3, 1))/half-1; return pos[0], flow, float((hit & (g > .5)).sum()/(hit | (g > .5)).sum()), float(F.abs().max()/h)
