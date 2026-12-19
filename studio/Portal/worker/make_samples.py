"""Rebuild the home page samples: the same character in all 8 styles.  python make_samples.py"""
import json, os, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, '..', 'public', 'styles'); BLENDER = os.environ.get('A3PS_BLENDER', r'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe')
SPEC = dict(kind='character', species='human', build='normal', skin='#f2c4a0', fur='#f2c4a0', hair_style='bob', hair_color='#553625', hair_tip='#d9a036', eyes='#5a3a2a', glasses='round', glasses_color='#c8232c', top='suit', top_color='#2a3358', inner_color='#8fb8ee', tie=False,
            bottom='pants', bottom_color='#2a3358', shoes_color='#4a2c26', shoe_style='shoes', accent='#c8232c', hat='none', hat_color='#c8232c', cape=False, cape_color='#c8232c', scarf=False, scarf_color='#c8232c', backpack=False, backpack_color='#4a7a5a', wings=False, wings_color='#ffffff', held='none', tune={}, santa=False)


def one(style):
    d = tempfile.mkdtemp(); name = style.lower().replace(' ', '-')
    for step in ('concept', 'sample'):
        a = os.path.join(d, step+'.json'); json.dump(dict(step=step, dir=d, spec=SPEC, style=style, platform='PC', rig=None, version=1, texture_res=1024), open(a, 'w'))
        r = subprocess.run([BLENDER, '-b', '--factory-startup', '--python', os.path.join(HERE, 'worker.py'), '--', a], capture_output=True, text=True, encoding='utf8', errors='replace')
        if '"ok": true' not in r.stdout: sys.exit(r.stdout[-2000:])
    shutil.copy(os.path.join(d, 'model.glb'), os.path.join(OUT, name+'.glb')); shutil.copy(os.path.join(d, 'concept_1_front.png'), os.path.join(OUT, name+'.png')); shutil.rmtree(d); print(style, flush=True)


os.makedirs(OUT, exist_ok=True)
with ThreadPoolExecutor(3) as ex: list(ex.map(one, ['Chibi', 'Stylized', 'Low poly', 'Anime', 'Voxel', 'Clay', 'Vinyl Toy', 'Hand-painted']))
