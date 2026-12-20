"""Check the two draft generators without accessing any installed game files."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

import cv2
import numpy as np
import PIL
from PIL import Image
import scipy
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[2]
LIVE = REPO / 'Textures/Things/Item/Equipment/WeaponRanged'
RED = ROOT / 'redgun/final'
CSR = ROOT / 'cslr4/final'
GUN_SCRIPT = RED.parent / 'generate_ztz100_cannon_refine.py'
CSR_SCRIPT = CSR.parent / 'generate_cslr4_textures_refine.py'
PAINTS = ['BlackIron', 'GreenCamo', 'ParadeCamo']
RIFLE = 'CSLR4.png'
RED_NAMES = [f'ZTZ100_105mm_{s}{tag}.png' for tag in ('', '_NoEmblem') for s in PAINTS]
TARGETS = {name: RED / name for name in RED_NAMES} | {RIFLE: CSR / RIFLE}
REF = REPO / 'ref'
CORE = REF / 'DMS-Core/1.7/Textures/Things'
ANCIENT = REF / 'DMS-AncientCorps/Textures/Things/Weapons'
LEGION = REF / 'DMS-Legion/Content/Textures/Weapons'
REFS = {
    '2A46': ANCIENT / 'DMS_Weapon_2A46.png',
    'RH120L55': LEGION / 'DMSL_Weapon_RH120L55/DMSL_Weapon_RH120L55.png',
    'NorthRedFlag': LEGION / 'DMSL_Weapon_Type59_100mmgun_NorthRedFlag/DMSL_Weapon_NorthRedFlag.png',
    'HeavyMachineGun': CORE / 'Weapons/DMS_HeavyMachineGun.png',
    'Mech_HMG': CORE / 'Weapons/DMS_Mech_HMG.png',
    'Autocannon': CORE / 'Weapons/DMS_Autocannon.png',
    'SniperRifle': CORE / 'Style/DMS_Weapons/SniperRifle.png',
    'AntiMaterialRifle': CORE / 'Weapons/DMS_AntiMaterialRifle.png',
    'MarksmanRifle': CORE / 'Weapons/DMS_MarksmanRifle.png',
    'KSVK': ANCIENT / 'DMS_Weapon_KSVK.png',
    'CSLR49': ROOT.parent / 'cslr49_astra/final/CSLR49_Astra_LongScope_TacticalBlack.png',
    'Lingyue': ROOT.parent / 'lingyue_astra/final/Lingyue_Astra_TacticalBlack.png',
}
HARDWARE = {
    'upper_rail': (80, 444, 176, 458), 'upper_box': (129, 426, 205, 443),
    'rear_inset': (68, 497, 139, 526), 'pivot': (182, 467, 217, 560),
    'lower_sill': (115, 568, 470, 575), 'nose_inset': (970, 509, 986, 515),
    'lip': (993, 498, 998, 528)
}
RED_ROIS = {'rear': (38, 464, 220, 561), 'panel': (220, 448, 414, 564),
            'long': (470, 487, 954, 537), 'base': (92, 558, 532, 589)}
CSR_ROIS = {'stock': (20, 253, 147, 310), 'optic': (125, 207, 278, 234),
            'foreend': (220, 256, 344, 270), 'folded': (350, 261, 453, 274)}
COEFF = np.array([.2126, .7152, .0722])


def check(condition, why):
    if not condition:
        raise ValueError(why)


def output(name):
    path = ROOT / name
    check(ROOT.name == 'redgun_cslr4_refine_astra' and path.resolve().parent == ROOT
          and (not path.exists() or path.stat().st_nlink == 1), path)
    return path


def write_json(name, obj):
    output(name).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n',
                            encoding='utf-8', newline='\n')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_all():
    return {name: p.read_bytes() for name, p in TARGETS.items()}


def hashes(files):
    return {name: sha(raw) for name, raw in files.items()}


def png(data):
    with Image.open(io.BytesIO(data)) as im:
        check(im.mode == 'RGBA' and im.format == 'PNG', 'Expected RGBA PNG')
        return np.array(im)


def build(seed):
    env = dict(os.environ, PYTHONHASHSEED=str(seed))
    for script in (GUN_SCRIPT, CSR_SCRIPT):
        subprocess.run([sys.executable, '-B', '-X', 'utf8', str(script)], check=True,
                       cwd=ROOT, env=env)
    return read_all()


# No batch orchestration or PNG reads here. Each child sees a single source
# string and one requested variant, and emits a newly encoded PNG to stdout.
SOLO = """
import io, sys
scope = {'__name__': 'study', '__file__': sys.argv[1]}
exec(compile(sys.stdin.buffer.read(), sys.argv[1], 'exec'), scope)
if sys.argv[2] == 'CSLR4.png':
    im = scope['build_cslr4_weapon']()
else:
    variants = scope['VARIANTS'] + scope['NO_EMBLEM_VARIANTS']
    variant = next(v for v in variants if v[1] == sys.argv[2])
    im = scope['build_ztz100_cannon'](variant[0], include_emblem=variant in scope['VARIANTS'])
buf = io.BytesIO()
im.save(buf, format='PNG')
sys.stdout.buffer.write(buf.getvalue())
"""


def separate():
    results = {}
    for name in TARGETS:
        script = CSR_SCRIPT if name == RIFLE else GUN_SCRIPT
        results[name] = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', '-c',
                                        SOLO, str(script), name], cwd=script.parent,
                                       input=script.read_bytes(), stdout=subprocess.PIPE,
                                       check=True).stdout
        print('Isolated', name, sha(results[name]), flush=True)
    return results


def determinism():
    before = hashes({n: (LIVE/n).read_bytes() for n in TARGETS})
    one = build(105)
    two = build(4904)
    solo = separate()
    disk = read_all()
    check(before == hashes({n: (LIVE/n).read_bytes() for n in TARGETS}), 'Source PNG drift')
    result = {
        'environment': {'python': platform.python_version(), 'system': platform.system(),
                        'pillow': PIL.__version__, 'numpy': np.__version__,
                        'scipy': scipy.__version__, 'opencv': cv2.__version__},
        'scripts_sha256': {p.name: sha(p.read_bytes()) for p in (GUN_SCRIPT, CSR_SCRIPT, Path(__file__))},
        'full_runs': 'Generators via CLI in new processes, PYTHONHASHSEED=105 then 4904',
        'isolated_run': 'One python -I -B child per sprite, source on stdin, direct build, PNG on stdout',
        'scope': 'Local environment. Compares entire encoded PNG streams and decoded RGBA.',
        'source_sha256_before_and_after': before,
        'files': {}
    }
    for n in TARGETS:
        digests = hashes({k: d[n] for k, d in [('full_1', one), ('full_2', two),
                                                ('isolated', solo), ('delivered', disk)]})
        same = one[n] == two[n] == solo[n] == disk[n]
        decoded = all(np.array_equal(png(one[n]), png(d[n])) for d in (two, solo, disk))
        result['files'][n] = dict(sha256=digests, byte_identical=same,
                                  rgba_identical=decoded, sha256_match=len(set(digests.values())) == 1)
        check(same and decoded and len(set(digests.values())) == 1, n)
    result['passed'] = len(result['files'])
    result['total'] = len(TARGETS)
    result['match_percent'] = 100
    write_json('determinism_report.json', result)


def crop(a, box):
    x, y, u, v = box
    return a[y:v, x:u]


def tones(a):
    rgb = a[:, :, :3]
    pixels = rgb[(a[:, :, 3] == 255) & (rgb.max(axis=2) > 15)]
    y = pixels @ COEFF
    chroma = np.ptp(pixels, axis=1)
    return dict(n=len(pixels), y_p10_p50_p90=np.round(np.percentile(y, [10, 50, 90]), 2).tolist(),
                y_mean=round(float(y.mean()), 2), chroma_p50_p90_max=np.round(
                    np.percentile(chroma, [50, 90, 100]), 2).tolist())


def geometry(alpha, rifle, enforce):
    seeds = [(199, 230), (114, 277), (171, 276)] if rifle else [(435, 552)]
    result = {}
    for threshold in (1, 128, 255):
        fg = (alpha >= threshold).astype(np.uint8)
        for conn in (4, 8):
            n = cv2.connectedComponents(fg, connectivity=conn)[0] - 1
            m, labels, stats, _ = cv2.connectedComponentsWithStats(1-fg, connectivity=conn)
            outside = labels[0, 0]
            holes = {i for i in range(1, m) if i != outside}
            st = ndi.generate_binary_structure(2, 1 if conn == 4 else 2)
            check(ndi.label(fg, st)[1] == n and ndi.label(1-fg, st)[1] == m-1, 'Library disagreement')
            if enforce:
                check(n == 1 and len(holes) == len(seeds), (threshold, conn, n, holes))
                check(holes == {labels[y, x] for x, y in seeds}, 'Incorrect opening')
                if rifle:
                    check(all(labels[y, x] == outside for x, y in [(248, 238), (163, 234), (394, 257)]),
                          'A gap was sealed')
                    check(labels[280, 158] == labels[276, 171], 'Split guard')
            result[f'alpha_ge_{threshold}_conn_{conn}'] = dict(
                foreground=n, holes=len(holes),
                windows_xywh_area=[stats[i].tolist() for i in sorted(holes)])
    return result


def measure(name, raw, enforce):
    a = png(raw)
    rifle = name == RIFLE
    size = 512 if rifle else 1024
    check(a.shape == (size, size, 4), name)
    alpha = a[..., 3]
    opaque = alpha == 255
    partial = (alpha > 0) & ~opaque
    peak = a[..., :3].max(axis=2)
    black = opaque & (peak == 0)
    # Test black joins against the actual final Alpha, without the generator masks.
    depth = cv2.distanceTransform(np.uint8(opaque), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    clear = cv2.distanceTransform(np.uint8(alpha > 0), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    lab = ndi.label(peak == 0, ndi.generate_binary_structure(2, 1))[0]
    detached = black & ~np.isin(lab, np.unique(lab[alpha == 0]))
    deep = depth > size/512*3.875
    too_far = clear > size/128
    errors = dict(trans_rgb_nonzero=int(((alpha == 0) & (peak != 0)).sum()),
                  semi_nonblack=int((partial & (peak != 0)).sum()),
                  deep_black_interior_px=int((black & deep).sum()),
                  black_beyond_clear_limit_px=int((black & too_far).sum()),
                  isolated_pure_black_px=int(detached.sum()),
                  interior_pure_black=int((detached | (black & (deep | too_far))).sum()))
    if enforce:
        check(not any(errors.values()) and partial.any() and black.any(), (name, errors))
    result = dict(mode='RGBA', size=[size, size], sha256=sha(raw), alpha_sha256=sha(alpha.tobytes()),
                  bbox_ltrb_exclusive=list(Image.fromarray(alpha).getbbox()),
                  semi_px=int(partial.sum()), opaque_black_px=int(black.sum()), **errors,
                  max_black_depth=round(float(depth[black].max()), 5),
                  max_black_to_clear=round(float(clear[black].max()), 5),
                  topology=geometry(alpha, rifle, enforce), tone=tones(a),
                  regions={k: tones(crop(a, v)) for k, v in (CSR_ROIS if rifle else RED_ROIS).items()})
    if rifle:
        gaps = (alpha[254:261, 363:452] == 0).sum(axis=0)
        result['folded_gap'] = dict(columns=int(len(gaps)), columns_clear=int((gaps > 0).sum()),
                                    min_px=int(gaps.min()), max_px=int(gaps.max()),
                                    foot_rightmost_alpha_column=int(np.nonzero(alpha[261:274, :])[1].max()))
        if enforce:
            check(gaps.min() >= 2 and result['folded_gap']['foot_rightmost_alpha_column'] == 457, 'Leg changed')
    else:
        result['bare_metal_chroma_max'] = {
            k: int(np.ptp(crop(a, v)[..., :3], axis=2).max()) for k, v in HARDWARE.items()}
        if enforce:
            check(not any(result['bare_metal_chroma_max'].values()), 'Metal tint')
    return result


def stencil(marked, plain):
    a, b = png(marked), png(plain)
    yy, xx = np.where(np.any(a != b, axis=2))
    box = [int(xx.min()), int(yy.min()), int(xx.max()+1), int(yy.max()+1)]
    r, g, blue = a[..., :3].astype(np.int16).transpose(2, 0, 1)
    y, x = np.where((r-g > 60) & (r-blue > 63))
    centre = [round(float(axis.mean()+.5), 3) for axis in (x, y)]
    check(np.max(np.abs(np.array(centre)-[304, 506])) <= 1, centre)
    check(box[0] >= 242 and box[1] >= 480 and box[2] <= 367 and box[3] <= 530, box)
    return dict(changed_pixels=len(xx), delta_bbox_ltrb_exclusive=box, red_px=len(x),
                red_centroid_xy=centre, outside_stencil_differences=0)


def metrics():
    with (REF/'manifest.csv').open('r', encoding='utf-8-sig', newline='') as stream:
        manifest = {row['refPath'].casefold(): row['sha256'].lower() for row in csv.DictReader(stream)}
    refs = {}
    for key, p in REFS.items():
        raw = p.read_bytes()
        if p.is_relative_to(REF):
            check(sha(raw) == manifest[p.relative_to(REF).as_posix().casefold()], p)
        im = Image.open(io.BytesIO(raw)).convert('RGBA')
        refs[key] = dict(path=p.relative_to(REPO).as_posix(), sha256=sha(raw),
                         ref_manifest_verified=True if p.is_relative_to(REF) else None,
                         size=list(im.size), tone=tones(np.asarray(im)))
    live = {n: (LIVE/n).read_bytes() for n in TARGETS}
    rendered = read_all()
    results = {
        'rules': {
            'tone': 'alpha = 255 and max(RGB) > 15. Rec.709 weights on sRGB bytes. Chroma is max minus min.',
            'bounds': 'Zero-based, right and bottom exclusive. Windows use [x,y,width,height,pixels].',
            'interior_pure_black': 'Union of opaque black beyond either depth limit or disjoint from all clear areas via 4-neighbor black pixels.',
            'depth_thresholds_to_alpha_lt_255_and_eq_0': {'1024': [7.75, 8], '512': [3.875, 4]},
            'topology': 'OpenCV and SciPy, foreground and background, matched connectivity. Window seeds checked on after images.',
            'red_centroid': 'R-G>60 and R-B>63, pixel centres. Difference window [242,480,367,530).',
            'folded_gap': 'Alpha=0 over x=[363,452), y=[254,261). Foot end alpha>0 at y=[261,274).',
            'bare_metal_boxes': HARDWARE, 'red_zones': RED_ROIS, 'cslr4_zones': CSR_ROIS,
        },
        'textures': {}, 'emblem_pairs': {}, 'references': refs
    }
    for name in TARGETS:
        before = measure(name, live[name], False)
        after = measure(name, rendered[name], True)
        check(before['bbox_ltrb_exclusive'] == after['bbox_ltrb_exclusive'], 'Bounds drift')
        a, b = png(live[name]), png(rendered[name])
        delta = (a != b)
        entry = dict(before=before, after=after, alpha_changed_px=int(delta[..., 3].sum()),
                     rgba_changed_px=int(delta.any(axis=2).sum()))
        if name != RIFLE:
            check(entry['alpha_changed_px'] == 0, 'Truss alpha drift')
        else:
            check(np.array_equal(a[264:296, 98:132, 3], b[264:296, 98:132, 3]), 'Stock window drift')
            entry['thumbhole_identical'] = True
        results['textures'][name] = entry
        print(name, after['tone']['y_p10_p50_p90'], after['folded_gap'] if name == RIFLE else '')
    check(len({results['textures'][n]['after']['alpha_sha256'] for n in RED_NAMES}) == 1, 'Shared alpha')
    results['six_alpha_maps_equal_to_source'] = True
    for paint, logo, base in zip(PAINTS, RED_NAMES[:3], RED_NAMES[3:]):
        results['emblem_pairs'][paint] = stencil(rendered[logo], rendered[base])
    plain = png(rendered[RED_NAMES[3]])
    check(not np.ptp(plain[..., :3], axis=2).any(), 'Non-neutral black iron')
    results['blackiron_no_emblem_non_neutral_px'] = 0
    write_json('texture_metrics.json', results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rebuild', action='store_true', help='Two complete builds plus isolated checks')
    args = parser.parse_args()
    if args.rebuild:
        determinism()
    metrics()
