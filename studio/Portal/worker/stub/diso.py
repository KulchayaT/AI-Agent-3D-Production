"""Stand-in for the `diso` package (needs a CUDA compiler). Uses skimage marching cubes instead."""
import numpy as np, torch
from skimage import measure
class DiffDMC:
    def __init__(self, dtype=torch.float32): pass
    def to(self, device): return self
    def __call__(self, sdf, deform=None, return_quads=False, normalize=False):
        g = sdf.detach().float().cpu().numpy()
        ok = np.isfinite(g)
        m = ok.copy()                      # a cube is usable only if its 8 corners are known
        for ax in range(3):
            a = [slice(None)] * 3; b = [slice(None)] * 3
            a[ax] = slice(1, None); b[ax] = slice(None, -1)
            n = m.copy(); n[tuple(a)] &= m[tuple(b)]; m = n
        v, f, _, _ = measure.marching_cubes(np.where(ok, g, 1.0), 0.0, mask=m)
        return torch.from_numpy(v.copy()), torch.from_numpy(f.astype(np.int64).copy())
