"""A3PS 2D worker: cut the customer's own picture into front, side and back views. Nothing is drawn or generated.
   <lab>/env/python.exe views.py <args.json>
Reads one sheet with one to three views, or one file per view. Writes view_front.png, view_side.png and
view_back.png (original pixels with a transparent background) and prints one line: A3PS_RESULT {json}
"""
import json, os, sys, time, traceback
A = json.load(open(sys.argv[1], encoding='utf8')); LAB, DIR = A['lab'], A['dir']; sys.path[:0] = [LAB+'/TripoSG', LAB+'/TripoSG/scripts']
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
NAMES = ('front', 'side', 'back')


def matte(net, rgb):
    """How much each pixel belongs to the subject, 0 to 1."""
    import torch
    with torch.no_grad():
        x = torch.from_numpy(np.ascontiguousarray(rgb)).cuda().float().permute(2, 0, 1)[None]/255; h, w = rgb.shape[:2]; s = torch.nn.functional.interpolate(x, (1024, 1024), mode='bilinear', antialias=True, align_corners=False)
        a = net(s-.5)[0][0]; a = (a-a.min())/(a.max()-a.min()+1e-6); return torch.nn.functional.interpolate(a.view(1, 1, 1024, 1024), (h, w), mode='bilinear', antialias=True, align_corners=False)[0, 0].clamp(0, 1).cpu().numpy()


def figures(mask):
    """Separate subjects on one sheet, from left to right. Titles and labels are much shorter than a figure."""
    lab, n = ndi.label(ndi.binary_closing(np.pad(mask, 8), iterations=2)[8:-8, 8:-8]); box = ndi.find_objects(lab); tall = [b[0].stop-b[0].start for b in box]; area = np.bincount(lab.ravel(), minlength=n+1)[1:]
    if not n or area.max() < .004*mask.size: return []
    k = int(np.argmax(area)); return sorted(((box[i], lab == i+1) for i in range(n) if tall[i] > .6*tall[k] and area[i] > .2*area[k]), key=lambda x: x[0][1].start)


def cut(net, rgb, alpha, box, own):
    """One figure in its original pixels. The mask is made again on the crop, where the outline is sharper."""
    h, w = rgb.shape[:2]; pad = round(.06*max(box[0].stop-box[0].start, box[1].stop-box[1].start)); y0, y1, x0, x1 = max(0, box[0].start-pad), min(h, box[0].stop+pad), max(0, box[1].start-pad), min(w, box[1].stop+pad); c, near = rgb[y0:y1, x0:x1], ndi.binary_dilation(own[y0:y1, x0:x1], iterations=max(3, pad//4))
    if alpha is None:
        H, W = c.shape[:2]; n = max(H, W); sq = np.empty((n, n, 3), np.uint8); sq[:] = np.median(np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]]), 0); t, l = (n-H)//2, (n-W)//2; sq[t:t+H, l:l+W] = np.where(near[:, :, None], c, sq[0, 0]); a = matte(net, sq)[t:t+H, l:l+W]
        if (a > .5).sum() < .7*own.sum(): a = own[y0:y1, x0:x1].astype(float)
    else: a = alpha[y0:y1, x0:x1]
    a = a*near; ys, xs = np.where(a > .5); m = 4; y0, y1, x0, x1 = max(0, ys.min()-m), ys.max()+m+1, max(0, xs.min()-m), xs.max()+m+1
    return np.dstack([c, (a*255).round().astype(np.uint8)])[y0:y1, x0:x1]


def mirror(v):
    """1 when left and right halves match, which is true for front and back views but not for a side view."""
    m = v[:, :, 3] > 127; c = int(round(np.where(m)[1].mean())); r = min(c, m.shape[1]-c); a, b = m[:, c-r:c], m[:, c:c+r][:, ::-1]; return float((a & b).sum()/max(1, (a | b).sum()))


def name(got):
    """Sheets are nearly always front, side, back. The outline decides which one is the side; the customer can correct it."""
    if len(got) == 1: return ['front']
    s = [mirror(v) for v in got]; i = int(np.argmin(s)); rest = [k for k in range(len(got)) if k != i]
    if len(got) == 2: return ['front', 'side' if s[1] < .86 else 'back']
    out = ['']*len(got); out[i] = 'side'; out[rest[0]] = 'front'; out[rest[1]] = 'back'; return out


try:
    t0 = time.time(); files = A['images']; net = None; got, labels = [], []
    def load(f):
        im = Image.open(os.path.join(DIR, f)); im = im.convert('RGBA'); im.thumbnail((4096, 4096), Image.LANCZOS); a = np.asarray(im); clear = a[:, :, 3] < 128; return a[:, :, :3], (a[:, :, 3]/255. if .02 < clear.mean() < .98 else None)
    for f in files:
        rgb, alpha = load(f['file'])
        if alpha is None and net is None:
            from briarmbg import BriaRMBG
            net = BriaRMBG.from_pretrained(LAB+'/weights/RMBG-1.4').to('cuda').eval()
        a = matte(net, rgb) if alpha is None else alpha; fig = figures(a > .5)
        if not fig: raise ValueError('หาตัวแบบในภาพไม่พบ')
        if len(files) > 1: fig = [max(fig, key=lambda x: x[1].sum())]
        fig = fig[:3]; part = [cut(net, rgb, alpha, *x) for x in fig]; got += part; labels += [f['view']] if len(files) > 1 else name(part)
    if 'front' not in labels: raise ValueError('ต้องมีภาพด้านหน้า')
    out = []
    for v, n in zip(got, labels):
        on = v[:, :, 3] > 127; ys, xs = np.where(on); Image.fromarray(v).save(os.path.join(DIR, 'view_%s.png' % n)); out.append(dict(view=n, width=int(np.ptp(xs))+1, height=int(np.ptp(ys))+1, pixels=int(on.sum()), image=[v.shape[1], v.shape[0]]))
    out.sort(key=lambda x: NAMES.index(x['view'])); print('A3PS_RESULT '+json.dumps(dict(ok=True, data=dict(views=out, seconds=round(time.time()-t0, 1)))), flush=True)
except Exception as e:
    traceback.print_exc(); print('A3PS_RESULT '+json.dumps(dict(ok=False, error=str(e) if isinstance(e, ValueError) and str(e)[:1] > '\u0e00' else '%s: %s' % (type(e).__name__, e))), flush=True)
