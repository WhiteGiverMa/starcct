"""Deterministic procedural vector texture generator for the CS/LR49 9mm
Integrally Suppressed Sniper Rifle (RimWorld 512x512 RGBA Weapon Sprites, Neon v4 DMS-Aligned).

Strict 90-degree orthographic right-facing (+x) geometry anchored to the CAD
orthogonal side blueprint (04_cslr49_cad_side_ortho_short_scope.png), calibrated
directly against real DMS original weapon textures in G:\\dev\\starcct\\ref\\DMS-Core
(neutral charcoal gunsteel B-R ~ 0.0, p10 ~ 48, p50 ~ 67, p90 ~ 100; crisp hard-step
flat matte facets with zero soft plastic gradients and zero blue color cast):
  - Rigid-body equal-length forward-folded bipod (pivot x=364.5 -> foot tip x=450.5,
    matching deployed leg length 85.3px vs 86.0px with crisp open clearance below suppressor);
  - Genuine see-through transparent bridge windows under both LongScope & ShortScope;
  - Restrained laser-etched CS/LR49 receiver marking & faithful star-ring emblem;
  - Muzzle-facing >>> handguard chevrons and dual suppressor muzzle grooves.

Outputs (all under C:\\Users\\A1337\\AppData\\Local\\Temp\\opencode\\cslr49_neon):
  - final/CSLR49_LongScope_TacticalBlack.png
  - final/CSLR49_LongScope_OliveTactical.png
  - final/CSLR49_LongScope_DesertTan.png
  - final/CSLR49_ShortScope_TacticalBlack.png
  - final/CSLR49_ShortScope_OliveTactical.png
  - final/CSLR49_ShortScope_DesertTan.png
  - cslr49_dms_lineup.png       (v4 CS/LR49 alongside 6 real DMS original weapons + CSLR4.png)
  - cslr49_v3_vs_v4.png         (v3_prev vs v4 DMS-aligned side-by-side comparison)
  - cslr49_showcase.png         (Multi-BG showcase, Long vs Short, 144/96/64px, CSLR4 lineup)
  - cslr49_closeups.png         (4x nearest-neighbor key landmark inspection)
  - cslr49_ortho_overlay.png    (Strict CAD ortho alignment + 90-deg bipod rigid-leg arc)
  - texture_metrics.json        (Hard QA invariants & stats for all final sprites)
  - determinism_report.json     (Byte-exact SHA-256 double-run determinism check)

Requires Python 3.12+ with NumPy, SciPy, OpenCV, and Pillow. Strictly deterministic.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt

BASE_DIR = Path(r"C:\Users\A1337\AppData\Local\Temp\opencode\cslr49_neon")
FINAL_DIR = BASE_DIR / "final"
V3_PREV_DIR = BASE_DIR / "v3_prev"

REF_DIR = Path(r"C:\Users\A1337\AppData\Local\Temp\opencode\cslr49_refs")
REF_CAD_ORTHO = REF_DIR / "04_cslr49_cad_side_ortho_short_scope.png"
REF_CSLR4 = Path(
    r"G:\dev\starcct\Textures\Things\Item\Equipment\WeaponRanged\CSLR4.png"
)
DMS_WEAPONS_DIR = Path(
    r"G:\dev\starcct\ref\DMS-Core\1.7\Textures\Things\Weapons"
)

OUT_SIZE = 512
SS = 4096
K = SS / OUT_SIZE  # 8.0x supersampling

# Band-local supersampling window (rifle y spans ~160..340 -> 144..368)
DT_Y0_DES = 144.0
DT_Y1_DES = 368.0
DT_Y0 = int(DT_Y0_DES * K)
DT_Y1 = int(DT_Y1_DES * K)
H_BAND = DT_Y1 - DT_Y0

# Rigid-body bipod kinematic constants (measured from CAD 04 mapped to x=20..492)
BIPOD_PIVOT_X = 364.5
BIPOD_PIVOT_Y = 269.5
BIPOD_FOLDED_TIP_X = 450.5  # rigid leg length = 86.0 px (deployed = 85.3 px, delta = 0.7 px)

SCOPES = [
    ("long", "LongScope", "Long Sniper Scope"),
    ("short", "ShortScope", "Compact Short Scope"),
]

COLORWAYS = [
    ("tactical_black", "TacticalBlack", "DMS Neutral Charcoal"),
    ("olive_tactical", "OliveTactical", "DMS Olive Two-Tone"),
    ("desert_tan", "DesertTan", "DMS Desert Tan Two-Tone"),
]

ALL_VARIANTS = [
    (s_key, c_key, f"CSLR49_{s_tag}_{c_tag}.png", f"{s_lbl} | {c_lbl}")
    for s_key, s_tag, s_lbl in SCOPES
    for c_key, c_tag, c_lbl in COLORWAYS
]


# ---------------------------------------------------------------------------
# Band-Local Vector Geometry & True DMS Hard-Step Flat Shading Primitives
# ---------------------------------------------------------------------------


def _S_band(pts, k: float = K) -> np.ndarray:
    arr = np.asarray(pts, dtype=np.float64).copy()
    arr[:, 1] -= DT_Y0_DES
    return np.round(arr * k * 16.0).astype(np.int32)


def bezier_quad(p0, p1, p2, steps: int = 12):
    t = np.linspace(0.0, 1.0, steps + 1)[:, None]
    p0 = np.array(p0, dtype=np.float64)
    p1 = np.array(p1, dtype=np.float64)
    p2 = np.array(p2, dtype=np.float64)
    pts = (1.0 - t) ** 2 * p0 + 2.0 * (1.0 - t) * t * p1 + t**2 * p2
    return [tuple(p) for p in pts]


def rounded_poly(vertices, radii, steps: int = 8):
    n = len(vertices)
    if isinstance(radii, (int, float)):
        radii = [float(radii)] * n
    pts = []
    for i in range(n):
        p_prev = np.array(vertices[(i - 1) % n], dtype=np.float64)
        p_curr = np.array(vertices[i], dtype=np.float64)
        p_next = np.array(vertices[(i + 1) % n], dtype=np.float64)
        r = radii[i]
        v1 = p_prev - p_curr
        v2 = p_next - p_curr
        l1 = np.linalg.norm(v1)
        l2 = np.linalg.norm(v2)
        if r <= 0.05 or l1 < 1e-4 or l2 < 1e-4:
            pts.append(tuple(p_curr))
            continue
        u1 = v1 / l1
        u2 = v2 / l2
        cos_a = np.clip(np.dot(u1, u2), -0.9999, 0.9999)
        half_ang = 0.5 * np.arccos(cos_a)
        tan_half = np.tan(half_ang)
        if tan_half < 1e-4:
            pts.append(tuple(p_curr))
            continue
        d = min(r / tan_half, 0.46 * min(l1, l2))
        t1 = p_curr + u1 * d
        t2 = p_curr + u2 * d
        pts.extend(bezier_quad(t1, p_curr, t2, steps=steps))
    return pts


def rrect_pts(x0: float, y0: float, x1: float, y1: float, r: float, steps: int = 6):
    return rounded_poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], r, steps=steps)


def ellipse_pts(cx: float, cy: float, rx: float, ry: float, angle_deg: float = 0.0, steps: int = 32):
    angs = np.linspace(0.0, 2.0 * math.pi, steps, endpoint=False)
    ca, sa = math.cos(math.radians(angle_deg)), math.sin(math.radians(angle_deg))
    pts = []
    for a in angs:
        lx = rx * math.cos(a)
        ly = ry * math.sin(a)
        pts.append((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca))
    return pts


def poly_mask(pts) -> np.ndarray:
    m = np.zeros((H_BAND, SS), dtype=np.uint8)
    cv2.fillPoly(m, [_S_band(pts, K)], 255, lineType=cv2.LINE_AA, shift=4)
    return m


def _mask_roi(mask_u8: np.ndarray):
    ys, xs = np.nonzero(mask_u8)
    if ys.size == 0:
        return None
    return int(ys.min()), int(ys.max()) + 1, int(xs.min()), int(xs.max()) + 1


def paint_layer(canvas: np.ndarray, fill, mask_u8: np.ndarray, opacity: float = 1.0):
    roi = _mask_roi(mask_u8)
    if roi is None:
        return
    y0, y1, x0, x1 = roi
    a = ((mask_u8[y0:y1, x0:x1].astype(np.float32) / 255.0) * opacity)[:, :, None]
    dst = canvas[y0:y1, x0:x1, :]
    if isinstance(fill, (tuple, list)):
        col = np.array(fill, dtype=np.float32)[None, None, :]
        dst[:] = dst * (1.0 - a) + col * a
    else:
        src = fill
        if src.shape[0] == H_BAND and src.shape[1] == SS:
            src = src[y0:y1, x0:x1, :]
        elif src.shape[0] == H_BAND and src.shape[1] == 1:
            src = src[y0:y1, :, :]
        elif src.shape[0] == 1 and src.shape[1] == SS:
            src = src[:, x0:x1, :]
        dst[:] = dst * (1.0 - a) + src * a


def modulate_layer(canvas: np.ndarray, factor: float, mask_u8: np.ndarray):
    roi = _mask_roi(mask_u8)
    if roi is None:
        return
    y0, y1, x0, x1 = roi
    a = (mask_u8[y0:y1, x0:x1].astype(np.float32) / 255.0)[:, :, None]
    dst = canvas[y0:y1, x0:x1, :]
    dst[:] = np.clip(dst * (1.0 - a + a * factor), 0.0, 255.0)


def _stroke_mask(pts, width_design: float, closed: bool, clip_mask: np.ndarray | None):
    arr = np.asarray(pts, dtype=np.float64)
    pad = width_design + 2.0
    x0 = max(0, int(math.floor((arr[:, 0].min() - pad) * K)))
    x1 = min(SS, int(math.ceil((arr[:, 0].max() + pad) * K)))
    y0 = max(0, int(math.floor((arr[:, 1].min() - DT_Y0_DES - pad) * K)))
    y1 = min(H_BAND, int(math.ceil((arr[:, 1].max() - DT_Y0_DES + pad) * K)))
    if x1 <= x0 or y1 <= y0:
        return None
    local = np.zeros((y1 - y0, x1 - x0), dtype=np.uint8)
    s_pts = _S_band(pts, K)
    s_pts[:, 0] -= x0 * 16
    s_pts[:, 1] -= y0 * 16
    px_w = max(1, int(round(width_design * K)))
    cv2.polylines(local, [s_pts], isClosed=closed, color=255, thickness=px_w, lineType=cv2.LINE_AA, shift=4)
    if clip_mask is not None:
        local = np.minimum(local, clip_mask[y0:y1, x0:x1])
    return y0, y1, x0, x1, local


def stroke_poly(
    canvas: np.ndarray,
    pts,
    color,
    width_design: float,
    closed: bool = True,
    clip_mask: np.ndarray | None = None,
    opacity: float = 1.0,
):
    if width_design <= 0:
        return
    res = _stroke_mask(pts, width_design, closed, clip_mask)
    if res is None:
        return
    y0, y1, x0, x1, local = res
    a = ((local.astype(np.float32) / 255.0) * opacity)[:, :, None]
    dst = canvas[y0:y1, x0:x1, :]
    col = np.array(color, dtype=np.float32)[None, None, :]
    dst[:] = dst * (1.0 - a) + col * a


def modulate_stroke(
    canvas: np.ndarray,
    pts,
    factor: float,
    width_design: float,
    closed: bool = False,
    clip_mask: np.ndarray | None = None,
):
    if width_design <= 0:
        return
    res = _stroke_mask(pts, width_design, closed, clip_mask)
    if res is None:
        return
    y0, y1, x0, x1, local = res
    a = (local.astype(np.float32) / 255.0)[:, :, None]
    dst = canvas[y0:y1, x0:x1, :]
    dst[:] = np.clip(dst * (1.0 - a + a * factor), 0.0, 255.0)


def emboss_groove(
    canvas: np.ndarray,
    pts,
    dark_factor: float,
    hi_factor: float,
    width_design: float,
    dy_hi: float = 1.1,
    dx_hi: float = 0.0,
    closed: bool = False,
    clip_mask: np.ndarray | None = None,
):
    """Crisp machined seam: sharp dark groove + restrained edge catchlight."""
    hi_pts = [(x + dx_hi, y + dy_hi) for (x, y) in pts]
    modulate_stroke(
        canvas,
        hi_pts,
        hi_factor,
        max(0.80, width_design * 0.65),
        closed=closed,
        clip_mask=clip_mask,
    )
    modulate_stroke(canvas, pts, dark_factor, width_design, closed=closed, clip_mask=clip_mask)


def _hard_step(t: np.ndarray, edge: float, softness: float = 0.008) -> np.ndarray:
    """True DMS razor-crisp flat block step (sub-pixel AA only, ZERO soft airbrush ramp)."""
    return np.clip((t - (edge - softness)) / max(1e-4, 2.0 * softness), 0.0, 1.0)


def dms_flat_planar(
    y_top: float,
    y_bot: float,
    top_tier: float = 1.04,
    mid_tier: float = 1.00,
    bot_tier: float = 0.86,
) -> np.ndarray:
    """True DMS flat military armor block: crisp hard-edged flat tiers, zero vertical wash."""
    ys = np.arange(DT_Y0, DT_Y1, dtype=np.float32) / K
    t = np.clip((ys - y_top) / max(1.0, y_bot - y_top), 0.0, 1.0)
    s1 = _hard_step(t, 0.22, 0.010)
    s2 = _hard_step(t, 0.78, 0.010)
    mult = top_tier * (1.0 - s1) + mid_tier * s1 * (1.0 - s2) + bot_tier * s2
    return mult[:, None, None]


def dms_hard_cylinder(
    y_top: float,
    y_bot: float,
    hi_band: float = 1.22,
    mid_band: float = 0.99,
    bot_band: float = 0.71,
) -> np.ndarray:
    """True DMS 3-stripe hard-edged matte steel cylinder (matching DMS_MarksmanRifle / AntiMaterialRifle!)."""
    ys = np.arange(DT_Y0, DT_Y1, dtype=np.float32) / K
    t = np.clip((ys - y_top) / max(1.0, y_bot - y_top), 0.0, 1.0)
    # Razor-sharp 3-band flat cel-military cylinder: upper flat catch -> broad mid flat -> grounded lower flat
    s1 = _hard_step(t, 0.28, 0.009)
    s2 = _hard_step(t, 0.70, 0.009)
    mult = hi_band * (1.0 - s1) + mid_band * s1 * (1.0 - s2) + bot_band * s2
    return mult[:, None, None]


def dms_hard_slant(x_left: float, x_right: float, left_val: float = 0.88, right_val: float = 1.06) -> np.ndarray:
    xs = np.arange(SS, dtype=np.float32) / K
    t = np.clip((xs - x_left) / max(1.0, x_right - x_left), 0.0, 1.0)
    s = _hard_step(t, 0.46, 0.018)
    mult = left_val * (1.0 - s) + right_val * s
    return mult[None, :, None]


def solid_band(color: tuple[int, int, int]) -> np.ndarray:
    return np.array(color, dtype=np.float32)[None, None, :]


# Minimal deterministic vector stroke font for crisp CS/LR49 receiver laser engraving
_GLYPHS: dict[str, list[list[tuple[float, float]]]] = {
    "C": [[(0.9, 0.15), (0.2, 0.15), (0.05, 0.35), (0.05, 0.65), (0.2, 0.85), (0.9, 0.85)]],
    "S": [[(0.9, 0.18), (0.2, 0.15), (0.08, 0.32), (0.2, 0.48), (0.8, 0.52), (0.92, 0.70), (0.8, 0.85), (0.1, 0.85)]],
    "/": [[(0.85, 0.10), (0.15, 0.90)]],
    "L": [[(0.15, 0.12), (0.15, 0.86), (0.9, 0.86)]],
    "R": [
        [(0.15, 0.86), (0.15, 0.14), (0.78, 0.14), (0.90, 0.32), (0.78, 0.50), (0.15, 0.50)],
        [(0.52, 0.50), (0.90, 0.86)],
    ],
    "4": [
        [(0.72, 0.86), (0.72, 0.14), (0.12, 0.62), (0.92, 0.62)],
    ],
    "9": [
        [(0.86, 0.48), (0.22, 0.48), (0.10, 0.32), (0.22, 0.14), (0.82, 0.14), (0.88, 0.32), (0.88, 0.72), (0.74, 0.86), (0.18, 0.86)],
    ],
}


def draw_vector_engraving(
    canvas: np.ndarray,
    text: str,
    x0: float,
    y0: float,
    char_w: float,
    char_h: float,
    spacing: float,
    color: tuple[int, int, int],
    stroke_w: float,
    clip_mask: np.ndarray | None = None,
    opacity: float = 0.55,
):
    cx = x0
    for ch in text:
        strokes = _GLYPHS.get(ch, [])
        for st in strokes:
            pts = [(cx + px * char_w, y0 + py * char_h) for (px, py) in st]
            stroke_poly(canvas, pts, color, stroke_w, closed=False, clip_mask=clip_mask, opacity=opacity)
        cx += char_w + spacing


# ---------------------------------------------------------------------------
# True DMS-Calibrated Palettes (Dead-Neutral Charcoal B-R ~ 0.0, p50 ~ 67, p90 ~ 100)
# ---------------------------------------------------------------------------


def get_palette(colorway: str) -> dict:
    if colorway == "tactical_black":
        # Strictly calibrated to real DMS-Core weapons:
        # DMS_MarksmanRifle / BattleRifle / AssaultRifle -> p10=[50,50,50], p50=[67,67,67], p90=[99,100,100], B-R=0.0!
        return {
            "upper_base": (87, 87, 88),        # Neutral CNC gunsteel upper (top bevel hits ~104)
            "handguard_base": (80, 80, 81),    # Neutral machined handguard
            "lower_base": (66, 66, 67),        # Neutral matte polymer lower receiver
            "stock_base": (72, 72, 73),        # Neutral polymer folding stock
            "stock_recess": (44, 44, 45),      # Crisp neutral recessed stock trough
            "suppressor_base": (83, 83, 84),   # Neutral parkerized steel suppressor (top band ~101, mid ~82, bot ~59)
            "rail_base": (56, 56, 57),         # Neutral dark Picatinny rail
            "rail_tooth_hi": (98, 98, 99),     # Crisp flat rail lug tops
            "scope_body": (84, 83, 81),        # Barely warm-neutral titanium gunmetal optic (natural material pop!)
            "scope_ring": (53, 53, 54),        # Dark neutral steel rings & bridge mount
            "scope_turret": (66, 66, 67),      # Neutral turret housing
            "grip_base": (56, 56, 57),         # Neutral dark polymer grip
            "rubber_dark": (45, 45, 46),       # Buttpad, mag floorplate & bipod foot (no crushed black!)
            "mag_body": (60, 60, 61),          # Neutral 9mm waffle polymer magazine
            "mag_cell": (45, 45, 46),          # Recessed waffle squares
            "mag_rib_hi": (88, 88, 89),        # Crisp raised rib bevel
            "bipod_base": (68, 68, 69),        # Neutral blued steel bipod tube
            "bolt_metal": (114, 114, 115),     # Brushed neutral steel bolt carrier
            "bolt_hi": (146, 146, 147),        # Bolt bevel highlight
            "recess_dark": (32, 32, 33),       # Dark neutral charcoal cavity (never pure black!)
            "trigger_col": (56, 56, 57),
            "logo_col": (128, 128, 129),       # Restrained neutral laser-etched marking & emblem
            "seam_dark": 0.74,
            "seam_hi": 1.14,
            "chamfer_up": 1.20,
            "chamfer_ridge": 1.22,
            "chamfer_dn": 0.76,
            "ao_dark": 0.78,
        }
    elif colorway == "olive_tactical":
        # DMS military olive-drab flat armor coat paired with dead-neutral charcoal hardware
        return {
            "upper_base": (104, 115, 84),      # Matte military olive-drab upper
            "handguard_base": (95, 106, 77),   # Matched olive handguard
            "lower_base": (80, 90, 65),        # Deeper olive polymer lower
            "stock_base": (87, 97, 70),        # Olive polymer folding stock
            "stock_recess": (52, 59, 43),      # Shaded olive stock trough
            "suppressor_base": (81, 81, 82),   # Neutral charcoal suppressor
            "rail_base": (55, 55, 56),         # Neutral charcoal rails
            "rail_tooth_hi": (96, 96, 97),
            "scope_body": (82, 81, 79),        # Neutral gunmetal optic
            "scope_ring": (52, 52, 53),
            "scope_turret": (65, 65, 66),
            "grip_base": (55, 55, 56),         # Neutral polymer pistol grip
            "rubber_dark": (44, 44, 45),
            "mag_body": (59, 59, 60),          # Neutral waffle mag
            "mag_cell": (44, 44, 45),
            "mag_rib_hi": (86, 86, 87),
            "bipod_base": (67, 67, 68),
            "bolt_metal": (112, 112, 113),
            "bolt_hi": (144, 144, 145),
            "recess_dark": (31, 31, 32),
            "trigger_col": (55, 55, 56),
            "logo_col": (148, 158, 130),       # Harmonized olive-silver laser marking
            "seam_dark": 0.74,
            "seam_hi": 1.13,
            "chamfer_up": 1.17,
            "chamfer_ridge": 1.20,
            "chamfer_dn": 0.77,
            "ao_dark": 0.78,
        }
    elif colorway == "desert_tan":
        # DMS matte desert coyote-tan armor coat paired with dead-neutral charcoal hardware
        return {
            "upper_base": (182, 163, 131),     # Matte desert sand-tan upper
            "handguard_base": (171, 152, 121), # Matched desert tan handguard
            "lower_base": (151, 133, 104),     # Deeper coyote polymer lower
            "stock_base": (158, 140, 110),     # Coyote polymer stock
            "stock_recess": (98, 85, 66),      # Shaded coyote recess
            "suppressor_base": (81, 81, 82),   # Neutral charcoal suppressor
            "rail_base": (55, 55, 56),         # Neutral charcoal rails
            "rail_tooth_hi": (96, 96, 97),
            "scope_body": (82, 81, 79),        # Neutral gunmetal scope
            "scope_ring": (52, 52, 53),
            "scope_turret": (65, 65, 66),
            "grip_base": (55, 55, 56),
            "rubber_dark": (44, 44, 45),
            "mag_body": (59, 59, 60),
            "mag_cell": (44, 44, 45),
            "mag_rib_hi": (86, 86, 87),
            "bipod_base": (67, 67, 68),
            "bolt_metal": (112, 112, 113),
            "bolt_hi": (144, 144, 145),
            "recess_dark": (31, 31, 32),
            "trigger_col": (55, 55, 56),
            "logo_col": (216, 200, 172),       # Harmonized sand-cream laser marking
            "seam_dark": 0.75,
            "seam_hi": 1.11,
            "chamfer_up": 1.14,
            "chamfer_ridge": 1.17,
            "chamfer_dn": 0.78,
            "ao_dark": 0.79,
        }
    else:
        raise ValueError(f"Unknown colorway: {colorway}")


# ---------------------------------------------------------------------------
# Optical Scope Sub-Builders (True DMS Neutral Hard-Step + See-Through Bridge)
# ---------------------------------------------------------------------------


def build_long_scope_masks_and_paint(
    canvas: np.ndarray,
    p: dict,
    sil_collect: list[np.ndarray],
    hole_collect: list[np.ndarray],
):
    """Long tactical sniper scope (CS/OS18) in true DMS neutral hard-step style."""
    cy = 188.6

    mount_base_pts = rounded_poly(
        [
            (180.0, 217.8),
            (180.0, 211.6),
            (182.8, 210.4),
            (248.2, 210.4),
            (251.0, 211.6),
            (251.0, 217.8),
        ],
        [0.4, 0.5, 0.5, 0.5, 0.5, 0.4],
    )
    rear_ring_pts = rrect_pts(182.2, cy - 12.8, 195.8, 211.0, 0.8)
    front_ring_pts = rrect_pts(235.2, cy - 12.8, 248.8, 211.0, 0.8)
    bridge_hole_pts = rrect_pts(196.2, 199.4, 234.8, 210.2, 0.8)

    ocular_rear_pts = rrect_pts(129.5, cy - 10.0, 152.8, cy + 10.0, 0.9)
    ocular_neck_pts = rrect_pts(151.0, cy - 8.3, 162.0, cy + 8.3, 0.5)
    zoom_ring_pts = rrect_pts(160.5, cy - 10.9, 171.2, cy + 10.9, 0.8)
    throw_nub_pts = rrect_pts(163.8, cy - 13.4, 168.0, cy - 10.2, 0.5)

    main_tube_pts = rrect_pts(169.5, cy - 8.1, 256.5, cy + 8.1, 0.5)
    saddle_pts = rrect_pts(205.2, cy - 10.2, 226.4, cy + 10.2, 0.8)
    elev_base_pts = rrect_pts(207.2, cy - 17.5, 224.2, cy - 9.4, 0.7)
    elev_cap_pts = rrect_pts(208.8, cy - 22.3, 222.6, cy - 16.6, 0.8)

    obj_bell_pts = rounded_poly(
        [
            (253.5, cy - 8.1),
            (277.0, cy - 14.0),
            (305.5, cy - 14.0),
            (306.2, cy - 12.8),
            (306.2, cy + 12.8),
            (305.5, cy + 14.0),
            (277.0, cy + 14.0),
            (253.5, cy + 8.1),
        ],
        [0.4, 0.9, 0.6, 0.4, 0.4, 0.6, 0.9, 0.4],
    )

    m_mount_base = poly_mask(mount_base_pts)
    m_rear_ring = poly_mask(rear_ring_pts)
    m_front_ring = poly_mask(front_ring_pts)
    m_bridge_hole = poly_mask(bridge_hole_pts)
    m_ocular_rear = poly_mask(ocular_rear_pts)
    m_ocular_neck = poly_mask(ocular_neck_pts)
    m_zoom_ring = poly_mask(zoom_ring_pts)
    m_throw_nub = poly_mask(throw_nub_pts)
    m_main_tube = poly_mask(main_tube_pts)
    m_saddle = poly_mask(saddle_pts)
    m_elev_base = poly_mask(elev_base_pts)
    m_elev_cap = poly_mask(elev_cap_pts)
    m_obj_bell = poly_mask(obj_bell_pts)

    m_scope_all = np.zeros((H_BAND, SS), dtype=np.uint8)
    for m in [
        m_mount_base, m_rear_ring, m_front_ring, m_ocular_rear, m_ocular_neck,
        m_zoom_ring, m_throw_nub, m_main_tube, m_saddle, m_elev_base, m_elev_cap, m_obj_bell,
    ]:
        m_scope_all = np.maximum(m_scope_all, m)
    sil_collect.append(m_scope_all)
    hole_collect.append(m_bridge_hole)

    # Mount Base
    paint_layer(canvas, np.clip(solid_band(p["scope_ring"]) * dms_flat_planar(210.4, 217.8, 1.16, 1.00, 0.80), 0, 255), m_mount_base)
    modulate_stroke(canvas, [(181.5, 211.4), (249.5, 211.4)], 1.20, 0.9, clip_mask=m_mount_base)
    for bx in (189.2, 241.8):
        paint_layer(canvas, (38, 38, 39), poly_mask(ellipse_pts(bx, 214.2, 2.0, 2.0, steps=18)))
        paint_layer(canvas, (94, 94, 95), poly_mask(ellipse_pts(bx, 213.8, 0.9, 0.9, steps=14)))

    # Optical Tube (true DMS 3-band hard-edged matte steel cylinder!)
    paint_layer(canvas, np.clip(solid_band(p["scope_body"]) * dms_hard_cylinder(cy - 8.1, cy + 8.1, 1.21, 0.99, 0.72), 0, 255), m_main_tube)
    paint_layer(canvas, np.clip(solid_band(p["scope_body"]) * dms_hard_cylinder(cy - 8.3, cy + 8.3, 1.19, 0.99, 0.73), 0, 255), m_ocular_neck)
    paint_layer(canvas, np.clip(solid_band(p["scope_body"]) * dms_hard_cylinder(cy - 10.0, cy + 10.0, 1.21, 0.99, 0.72), 0, 255), m_ocular_rear)

    m_oc_lip = np.minimum(poly_mask(rrect_pts(129.5, cy - 10.2, 136.0, cy + 10.2, 0.7)), m_ocular_rear)
    paint_layer(canvas, np.clip(solid_band(p["rubber_dark"]) * dms_hard_cylinder(cy - 10.0, cy + 10.0, 1.20, 1.00, 0.76), 0, 255), m_oc_lip)
    emboss_groove(canvas, [(136.3, cy - 9.3), (136.3, cy + 9.3)], 0.72, 1.14, 1.1, dy_hi=0.0, dx_hi=1.0, clip_mask=m_ocular_rear)

    paint_layer(canvas, np.clip(solid_band(p["scope_ring"]) * dms_hard_slant(163.8, 168.0, 0.88, 1.14), 0, 255), m_throw_nub)
    paint_layer(canvas, np.clip(solid_band(p["scope_turret"]) * dms_hard_cylinder(cy - 10.9, cy + 10.9, 1.22, 1.00, 0.74), 0, 255), m_zoom_ring)
    for zy in np.linspace(cy - 8.4, cy + 8.4, 6):
        modulate_stroke(canvas, [(161.8, zy), (169.8, zy)], 0.75, 1.0, clip_mask=m_zoom_ring)

    paint_layer(canvas, np.clip(solid_band(p["scope_body"]) * dms_hard_cylinder(cy - 14.0, cy + 14.0, 1.22, 0.99, 0.71), 0, 255), m_obj_bell)
    emboss_groove(canvas, [(278.0, cy - 13.4), (278.0, cy + 13.4)], 0.72, 1.14, 1.2, dy_hi=0.0, dx_hi=1.1, clip_mask=m_obj_bell)
    # Pure neutral dark charcoal objective end-bezel (aligned to DMS_MarksmanRifle / AntiMaterialRifle — zero cyan glow!)
    m_end_cap = np.minimum(poly_mask(rrect_pts(300.6, cy - 14.0, 306.2, cy + 14.0, 0.4)), m_obj_bell)
    paint_layer(canvas, np.clip(solid_band(p["scope_ring"]) * dms_hard_cylinder(cy - 14.0, cy + 14.0, 1.20, 0.99, 0.74), 0, 255), m_end_cap)
    modulate_stroke(canvas, [(300.4, cy - 13.2), (300.4, cy + 13.2)], 0.70, 1.1, clip_mask=m_obj_bell)

    # Saddle, Bold Elevation Turret & Large Side Parallax Drum
    paint_layer(canvas, np.clip(solid_band(p["scope_turret"]) * dms_flat_planar(cy - 10.2, cy + 10.2, 1.15, 1.00, 0.80), 0, 255), m_saddle)
    paint_layer(canvas, np.clip(solid_band(p["scope_turret"]) * dms_hard_slant(207.2, 224.2, 0.86, 1.12), 0, 255), m_elev_base)
    paint_layer(canvas, np.clip(solid_band(p["scope_ring"]) * dms_hard_slant(208.8, 222.6, 0.88, 1.16), 0, 255), m_elev_cap)
    for tx in (211.0, 213.8, 216.6, 219.4):
        modulate_stroke(canvas, [(tx, cy - 21.3), (tx, cy - 17.8)], 0.74, 0.95, clip_mask=m_elev_cap)
    stroke_poly(canvas, [(208.5, cy - 14.8), (223.0, cy - 14.8)], p["logo_col"], 0.85, closed=False, clip_mask=m_elev_base, opacity=0.45)

    m_side_outer = poly_mask(ellipse_pts(215.8, cy, 8.4, 8.4, steps=32))
    m_side_inner = poly_mask(ellipse_pts(215.8, cy, 6.0, 6.0, steps=28))
    paint_layer(canvas, np.clip(solid_band(p["scope_ring"]) * dms_flat_planar(cy - 8.4, cy + 8.4, 1.20, 1.00, 0.78), 0, 255), m_side_outer)
    paint_layer(canvas, np.clip(solid_band(p["scope_turret"]) * dms_flat_planar(cy - 6.0, cy + 6.0, 1.18, 1.00, 0.80), 0, 255), m_side_inner)
    modulate_stroke(canvas, ellipse_pts(215.8, cy, 6.1, 6.1, steps=28), 0.72, 1.05, closed=True)
    paint_layer(canvas, (112, 112, 113), poly_mask(ellipse_pts(215.8, cy - 0.2, 1.6, 1.6, steps=16)), opacity=0.70)

    # Dual Scope Rings
    for m_ring, rx0, rx1 in [(m_rear_ring, 182.2, 195.8), (m_front_ring, 235.2, 248.8)]:
        paint_layer(canvas, np.clip(solid_band(p["scope_ring"]) * dms_flat_planar(cy - 12.8, 211.0, 1.18, 1.00, 0.78), 0, 255), m_ring)
        modulate_stroke(canvas, [(rx0 + 0.8, cy), (rx1 - 0.8, cy)], 0.70, 1.2, clip_mask=m_ring)
        modulate_stroke(canvas, [(rx0 + 0.8, cy + 1.2), (rx1 - 0.8, cy + 1.2)], 1.20, 0.85, clip_mask=m_ring)
        modulate_stroke(canvas, [(rx0 + 1.2, cy - 11.4), (rx1 - 1.2, cy - 11.4)], 1.22, 1.1, clip_mask=m_ring)
        modulate_stroke(canvas, [(rx0 - 0.8, cy - 7.8), (rx0 - 0.8, cy + 7.8)], 0.76, 1.6, clip_mask=m_main_tube)
        modulate_stroke(canvas, [(rx1 + 0.8, cy - 7.8), (rx1 + 0.8, cy + 7.8)], 0.76, 1.6, clip_mask=m_main_tube)


def build_short_scope_masks_and_paint(
    canvas: np.ndarray,
    p: dict,
    sil_collect: list[np.ndarray],
    hole_collect: list[np.ndarray],
):
    """Compact short prism/optical scope locked 1:1 to CAD 04 in true DMS neutral hard-step style."""
    mount_pts = rounded_poly(
        [
            (188.0, 217.8),
            (188.0, 213.0),
            (190.2, 211.8),
            (190.8, 206.4),
            (218.2, 206.4),
            (218.8, 211.8),
            (221.0, 213.0),
            (221.0, 217.8),
        ],
        [0.4, 0.5, 0.5, 0.6, 0.6, 0.5, 0.5, 0.4],
    )
    mount_hole_pts = rrect_pts(196.4, 207.2, 212.6, 213.4, 0.7)

    rear_ring_pts = rrect_pts(165.5, 186.6, 175.8, 205.4, 0.8)
    rear_neck_pts = rrect_pts(174.5, 187.8, 183.0, 204.2, 0.5)
    body_pts = rounded_poly(
        [
            (181.5, 186.4),
            (184.0, 184.4),
            (227.0, 184.4),
            (227.8, 185.6),
            (227.8, 205.8),
            (226.4, 207.2),
            (184.0, 207.2),
            (181.5, 205.2),
        ],
        [0.5, 0.7, 0.7, 0.5, 0.5, 0.7, 0.7, 0.5],
    )
    front_ring_pts = rrect_pts(226.2, 183.8, 235.5, 207.8, 0.8)
    turret_base_pts = rrect_pts(195.2, 181.4, 211.8, 185.0, 0.6)
    turret_cap_pts = rrect_pts(198.0, 178.0, 209.0, 182.2, 0.7)

    m_mount = poly_mask(mount_pts)
    m_mount_hole = poly_mask(mount_hole_pts)
    m_rear_ring = poly_mask(rear_ring_pts)
    m_rear_neck = poly_mask(rear_neck_pts)
    m_body = poly_mask(body_pts)
    m_front_ring = poly_mask(front_ring_pts)
    m_t_base = poly_mask(turret_base_pts)
    m_t_cap = poly_mask(turret_cap_pts)

    m_scope_all = np.zeros((H_BAND, SS), dtype=np.uint8)
    for m in [m_mount, m_rear_ring, m_rear_neck, m_body, m_front_ring, m_t_base, m_t_cap]:
        m_scope_all = np.maximum(m_scope_all, m)
    sil_collect.append(m_scope_all)
    hole_collect.append(m_mount_hole)

    paint_layer(canvas, np.clip(solid_band(p["scope_ring"]) * dms_flat_planar(206.4, 217.8, 1.16, 1.00, 0.78), 0, 255), m_mount)
    for bx in (192.8, 216.2):
        paint_layer(canvas, (94, 94, 95), poly_mask(ellipse_pts(bx, 215.2, 1.3, 1.3, steps=14)), opacity=0.78)

    paint_layer(canvas, np.clip(solid_band(p["scope_ring"]) * dms_hard_cylinder(186.6, 205.4, 1.22, 1.00, 0.74), 0, 255), m_rear_ring)
    for zy in np.linspace(188.8, 203.2, 5):
        modulate_stroke(canvas, [(166.8, zy), (174.4, zy)], 0.75, 1.05, clip_mask=m_rear_ring)
    paint_layer(canvas, np.clip(solid_band(p["scope_turret"]) * dms_hard_cylinder(187.8, 204.2, 1.19, 1.00, 0.75), 0, 255), m_rear_neck)

    paint_layer(canvas, np.clip(solid_band(p["scope_body"]) * dms_flat_planar(184.4, 207.2, 1.04, 1.00, 0.88), 0, 255), m_body)
    m_up_bevel = np.minimum(poly_mask([(182, 184.4), (227.5, 184.4), (227.5, 188.4), (182, 188.4)]), m_body)
    modulate_layer(canvas, p["chamfer_up"], m_up_bevel)
    m_dn_bevel = np.minimum(poly_mask([(182, 203.4), (227.5, 203.4), (227.5, 207.4), (182, 207.4)]), m_body)
    modulate_layer(canvas, p["chamfer_dn"], m_dn_bevel)
    modulate_stroke(canvas, [(183.2, 188.5), (226.2, 188.5)], p["chamfer_ridge"], 1.0, clip_mask=m_body)
    emboss_groove(canvas, [(195.6, 185.2), (195.6, 206.4)], 0.72, 1.15, 1.3, dy_hi=0.0, dx_hi=1.1, clip_mask=m_body)

    m_dial_o = poly_mask(ellipse_pts(204.2, 195.8, 5.8, 5.8, steps=28))
    m_dial_i = poly_mask(ellipse_pts(204.2, 195.8, 4.0, 4.0, steps=24))
    paint_layer(canvas, np.clip(solid_band(p["scope_ring"]) * dms_flat_planar(190.0, 201.6, 1.20, 1.00, 0.78), 0, 255), m_dial_o)
    paint_layer(canvas, np.clip(solid_band(p["scope_turret"]) * dms_flat_planar(191.8, 199.8, 1.18, 1.00, 0.80), 0, 255), m_dial_i)
    modulate_stroke(canvas, ellipse_pts(204.2, 195.8, 4.1, 4.1, steps=24), 0.72, 1.0, closed=True)

    paint_layer(canvas, np.clip(solid_band(p["scope_turret"]) * dms_hard_slant(195.2, 211.8, 0.86, 1.12), 0, 255), m_t_base)
    paint_layer(canvas, np.clip(solid_band(p["scope_ring"]) * dms_hard_slant(198.0, 209.0, 0.88, 1.16), 0, 255), m_t_cap)
    for tx in (200.4, 203.5, 206.6):
        modulate_stroke(canvas, [(tx, 178.8), (tx, 181.4)], 0.75, 0.95, clip_mask=m_t_cap)

    paint_layer(canvas, np.clip(solid_band(p["scope_ring"]) * dms_hard_cylinder(183.8, 207.8, 1.22, 1.00, 0.74), 0, 255), m_front_ring)
    for zy in np.linspace(186.2, 205.4, 6):
        modulate_stroke(canvas, [(227.4, zy), (233.6, zy)], 0.75, 1.05, clip_mask=m_front_ring)


# ---------------------------------------------------------------------------
# Core CS/LR49 Procedural Weapon Builder (v4 DMS-Aligned Neutral Hard-Step)
# ---------------------------------------------------------------------------


def build_cslr49(scope: str, colorway: str) -> Image.Image:
    p = get_palette(colorway)
    canvas = np.zeros((H_BAND, SS, 3), dtype=np.float32)

    # -----------------------------------------------------------------------
    # 1. Exact Orthogonal Silhouette Geometry (CAD 04 locked to x = 20..492)
    # -----------------------------------------------------------------------
    buttpad_pts = rounded_poly(
        [(20.0, 231.0), (29.0, 230.6), (31.8, 288.4), (26.2, 288.6), (24.0, 285.8)],
        [1.0, 0.5, 0.8, 1.4, 1.2],
    )
    stock_pts = rounded_poly(
        [
            (28.0, 231.0),
            (100.5, 231.0),
            (119.0, 226.0),
            (135.5, 218.6),
            (137.0, 257.2),
            (56.5, 257.2),
            (49.5, 259.6),
            (45.5, 267.2),
            (42.5, 286.6),
            (37.8, 288.6),
            (30.0, 288.4),
        ],
        [0.5, 4.0, 2.8, 0.7, 0.5, 3.2, 2.8, 2.8, 1.6, 1.4, 0.7],
    )
    hinge_pts = rrect_pts(133.5, 220.2, 140.2, 257.4, 0.6)
    upper_pts = rounded_poly(
        [(136.5, 220.2), (273.5, 220.2), (273.5, 247.2), (136.5, 247.2)],
        [0.6, 0.4, 0.4, 0.5],
    )
    lower_pts = rounded_poly(
        [
            (136.5, 246.2),
            (273.5, 246.2),
            (272.5, 257.8),
            (266.0, 261.2),
            (260.2, 261.5),
            (257.6, 267.5),
            (214.5, 272.5),
            (209.8, 269.0),
            (208.5, 260.2),
            (183.5, 260.2),
            (158.0, 260.2),
            (153.5, 257.4),
            (136.5, 257.4),
        ],
        [0.4, 0.4, 0.7, 0.9, 0.6, 0.7, 0.7, 0.8, 0.5, 0.5, 1.4, 1.1, 0.5],
    )
    grip_pts = rounded_poly(
        [
            (155.5, 257.5),
            (183.6, 258.5),
            (183.2, 270.8),
            (180.2, 276.8),
            (160.8, 317.4),
            (158.2, 320.2),
            (135.2, 312.2),
            (133.5, 309.2),
            (155.2, 269.5),
            (157.8, 263.0),
        ],
        [1.1, 0.8, 1.8, 2.0, 0.9, 1.1, 1.1, 1.2, 3.2, 2.2],
    )
    grip_heel_pts = rounded_poly(
        [(134.8, 308.6), (159.8, 317.1), (158.2, 320.8), (133.2, 312.2)],
        [0.5, 0.5, 0.8, 0.8],
    )
    tguard_outer_pts = rounded_poly(
        [(177.8, 259.0), (213.2, 259.0), (212.2, 277.6), (206.5, 281.4), (182.2, 281.4), (176.2, 277.2)],
        [0.5, 0.5, 2.0, 2.4, 2.4, 1.0],
    )
    tguard_hole_pts = rounded_poly(
        [(183.4, 260.4), (207.6, 260.4), (206.6, 277.6), (184.4, 277.8), (182.8, 273.5)],
        [1.6, 1.4, 2.2, 2.4, 1.6],
    )
    trigger_pts = rounded_poly(
        [(190.8, 259.8), (194.2, 259.8), (193.8, 265.0), (196.2, 268.6), (193.8, 269.6), (190.6, 265.5)],
        [0.4, 0.4, 0.9, 0.7, 0.7, 1.1],
    )
    mag_rel_pts = rounded_poly(
        [(209.2, 270.0), (214.2, 270.5), (211.0, 282.2), (208.0, 281.5)],
        [0.4, 0.4, 0.5, 0.5],
    )
    mag_body_pts = rounded_poly(
        [(216.0, 265.0), (256.4, 262.0), (259.8, 294.0), (266.2, 325.2), (225.8, 332.4), (219.8, 298.5)],
        [0.5, 0.5, 16.0, 0.7, 0.7, 16.0],
    )
    mag_floor_pts = rounded_poly(
        [(224.2, 329.2), (267.4, 321.9), (268.6, 326.7), (267.0, 328.9), (229.4, 335.0), (224.8, 334.0)],
        [0.5, 0.5, 0.7, 0.7, 0.9, 0.7],
    )
    handguard_pts = rounded_poly(
        [
            (272.5, 220.2),
            (325.4, 220.2),
            (326.8, 226.8),
            (337.0, 234.0),
            (393.5, 234.0),
            (393.8, 240.0),
            (386.5, 256.4),
            (272.5, 256.4),
        ],
        [0.4, 0.5, 0.9, 1.0, 0.7, 0.9, 1.0, 0.4],
    )
    gas_block_pts = rrect_pts(324.2, 220.8, 335.2, 227.4, 0.7)
    top_rail_base_pts = rrect_pts(137.0, 218.2, 324.6, 220.8, 0.3)
    bot_rail_base_pts = rrect_pts(274.0, 255.6, 384.5, 258.2, 0.3)
    suppressor_pts = rounded_poly(
        [
            (335.0, 226.8),
            (474.0, 226.8),
            (475.2, 225.7),
            (489.5, 225.7),
            (492.0, 227.2),
            (492.0, 252.2),
            (489.5, 253.7),
            (475.2, 253.7),
            (474.0, 252.6),
            (335.0, 252.6),
        ],
        [0.4, 0.3, 0.4, 0.4, 0.5, 0.5, 0.4, 0.4, 0.3, 0.4],
    )

    # Rigid-Body Equal-Length Forward-Folded Tactical Bipod (pivot 364.5,269.5 -> tip 450.5)
    bipod_clamp_pts = rounded_poly(
        [(354.5, 256.8), (374.5, 256.8), (375.5, 264.8), (372.5, 273.4), (357.5, 273.4), (354.5, 266.2)],
        [0.4, 0.4, 0.6, 0.8, 0.8, 0.6],
    )
    bipod_outer_leg_pts = rrect_pts(371.0, 265.4, 416.5, 272.8, 0.5)
    bipod_collar_pts = rrect_pts(415.0, 264.6, 423.5, 273.6, 0.6)
    bipod_inner_leg_pts = rrect_pts(422.5, 266.2, 442.5, 272.0, 0.4)
    bipod_foot_pts = rounded_poly(
        [
            (441.0, 265.2), (445.0, 264.8), (446.4, 262.8), (449.8, 262.8), (450.5, 264.2),
            (450.5, 274.0), (449.8, 275.4), (446.4, 275.4), (445.0, 273.4), (441.0, 273.0),
        ],
        [0.4, 0.4, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.4, 0.4],
    )

    # -----------------------------------------------------------------------
    # 2. Component Masks
    # -----------------------------------------------------------------------
    m_buttpad = poly_mask(buttpad_pts)
    m_stock = poly_mask(stock_pts)
    m_hinge = poly_mask(hinge_pts)
    m_upper = poly_mask(upper_pts)
    m_lower = poly_mask(lower_pts)
    m_grip = poly_mask(grip_pts)
    m_grip_heel = poly_mask(grip_heel_pts)
    m_tguard_outer = poly_mask(tguard_outer_pts)
    m_tguard_hole = poly_mask(tguard_hole_pts)
    m_trigger = poly_mask(trigger_pts)
    m_mag_rel = poly_mask(mag_rel_pts)
    m_mag_body = poly_mask(mag_body_pts)
    m_mag_floor = poly_mask(mag_floor_pts)
    m_handguard = poly_mask(handguard_pts)
    m_gas_block = poly_mask(gas_block_pts)
    m_top_rail = poly_mask(top_rail_base_pts)
    m_bot_rail = poly_mask(bot_rail_base_pts)
    m_suppressor = poly_mask(suppressor_pts)
    m_bipod_clamp = poly_mask(bipod_clamp_pts)
    m_bipod_outer = poly_mask(bipod_outer_leg_pts)
    m_bipod_collar = poly_mask(bipod_collar_pts)
    m_bipod_inner = poly_mask(bipod_inner_leg_pts)
    m_bipod_foot = poly_mask(bipod_foot_pts)

    m_top_teeth = np.zeros((H_BAND, SS), dtype=np.uint8)
    for rx in np.arange(139.0, 322.5, 5.2):
        lug = [(rx, 217.2), (rx + 3.0, 217.2), (rx + 3.3, 219.2), (rx - 0.3, 219.2)]
        cv2.fillPoly(m_top_teeth, [_S_band(lug, K)], 255, lineType=cv2.LINE_AA, shift=4)

    m_bot_teeth = np.zeros((H_BAND, SS), dtype=np.uint8)
    for rx in np.arange(276.0, 382.5, 5.2):
        lug = [(rx - 0.3, 257.4), (rx + 3.3, 257.4), (rx + 3.0, 259.4), (rx, 259.4)]
        cv2.fillPoly(m_bot_teeth, [_S_band(lug, K)], 255, lineType=cv2.LINE_AA, shift=4)

    m_tguard_ring = np.where(m_tguard_hole >= 128, 0, m_tguard_outer).astype(np.uint8)
    scope_masks: list[np.ndarray] = []
    scope_holes: list[np.ndarray] = []

    # -----------------------------------------------------------------------
    # 3. Paint Layer-by-Layer (True DMS Hard-Step Flat Neutral Gunsteel)
    # -----------------------------------------------------------------------

    # 3a. Top & Bottom Picatinny Rails
    paint_layer(canvas, np.clip(solid_band(p["rail_base"]) * dms_flat_planar(217.0, 221.0, 1.20, 1.00, 0.82), 0, 255), np.maximum(m_top_rail, m_top_teeth))
    for rx in np.arange(139.0, 322.5, 5.2):
        stroke_poly(canvas, [(rx + 0.1, 217.6), (rx + 2.9, 217.6)], p["rail_tooth_hi"], 0.9, closed=False, opacity=0.80)
    paint_layer(canvas, np.clip(solid_band(p["rail_base"]) * dms_flat_planar(255.6, 259.6, 1.04, 0.96, 0.78), 0, 255), np.maximum(m_bot_rail, m_bot_teeth))

    # 3b. Scope Assembly
    if scope == "long":
        build_long_scope_masks_and_paint(canvas, p, scope_masks, scope_holes)
    elif scope == "short":
        build_short_scope_masks_and_paint(canvas, p, scope_masks, scope_holes)
    else:
        raise ValueError(f"Unknown scope: {scope}")

    # 3c. Gas Block Plug
    paint_layer(canvas, np.clip(solid_band(p["scope_ring"]) * dms_hard_cylinder(220.8, 227.4, 1.20, 1.00, 0.74), 0, 255), m_gas_block)
    modulate_stroke(canvas, [(331.5, 221.4), (331.5, 226.6)], 0.72, 1.1, clip_mask=m_gas_block)

    # 3d. Rigid-Body Equal-Length Forward-Folded Bipod (DMS flat hard-step steel)
    paint_layer(canvas, np.clip(solid_band(p["bipod_base"]) * dms_hard_cylinder(265.4, 272.8, 1.22, 1.00, 0.72), 0, 255), m_bipod_outer)
    stroke_poly(canvas, [(380.0, 269.1), (410.5, 269.1)], p["recess_dark"], 1.35, closed=False, clip_mask=m_bipod_outer, opacity=0.78)
    modulate_stroke(canvas, [(380.5, 270.2), (410.0, 270.2)], 1.16, 0.8, clip_mask=m_bipod_outer)

    paint_layer(canvas, np.clip(solid_band(p["bolt_metal"]) * 0.72 * dms_hard_cylinder(266.2, 272.0, 1.20, 1.00, 0.74), 0, 255), m_bipod_inner)
    for nx in (428.0, 432.5, 437.0):
        modulate_stroke(canvas, [(nx, 266.6), (nx, 271.6)], 0.70, 1.0, clip_mask=m_bipod_inner)

    paint_layer(canvas, np.clip(solid_band(p["scope_ring"]) * dms_hard_cylinder(264.6, 273.6, 1.22, 1.00, 0.74), 0, 255), m_bipod_collar)
    for kx in (417.2, 419.4, 421.6):
        modulate_stroke(canvas, [(kx, 265.4), (kx, 272.8)], 0.74, 0.85, clip_mask=m_bipod_collar)

    paint_layer(canvas, np.clip(solid_band(p["rubber_dark"]) * dms_flat_planar(262.8, 275.4, 1.18, 1.00, 0.80), 0, 255), m_bipod_foot)
    modulate_stroke(canvas, [(446.4, 263.6), (446.4, 274.6)], 0.74, 1.0, clip_mask=m_bipod_foot)
    modulate_stroke(canvas, [(447.8, 264.0), (447.8, 274.2)], 1.16, 0.85, clip_mask=m_bipod_foot)

    paint_layer(canvas, np.clip(solid_band(p["scope_ring"]) * dms_flat_planar(256.8, 273.4, 1.16, 1.00, 0.78), 0, 255), m_bipod_clamp)
    modulate_stroke(canvas, [(356.0, 261.8), (373.5, 261.8)], 0.72, 1.1, clip_mask=m_bipod_clamp)
    paint_layer(canvas, (36, 36, 37), poly_mask(ellipse_pts(BIPOD_PIVOT_X, BIPOD_PIVOT_Y, 2.4, 2.4, steps=20)))
    paint_layer(canvas, (104, 104, 105), poly_mask(ellipse_pts(BIPOD_PIVOT_X, BIPOD_PIVOT_Y - 0.2, 1.1, 1.1, steps=16)), opacity=0.84)

    # 3e. Integral Thick Suppressor (TRUE DMS 3-band hard-edged matte charcoal steel!)
    paint_layer(
        canvas,
        np.clip(solid_band(p["suppressor_base"]) * dms_hard_cylinder(226.8, 252.6, hi_band=1.22, mid_band=0.99, bot_band=0.70), 0, 255),
        m_suppressor,
    )
    # Front dual ring grooves (iconic CS/LR49 muzzle signature at x=474..492)
    emboss_groove(canvas, [(474.2, 226.2), (474.2, 253.2)], 0.70, 1.18, 1.3, dy_hi=0.0, dx_hi=1.2, clip_mask=m_suppressor)
    for gx0, gx1 in [(478.0, 481.2), (484.8, 487.8)]:
        m_g = np.minimum(poly_mask([(gx0, 225.2), (gx1, 225.2), (gx1, 254.2), (gx0, 254.2)]), m_suppressor)
        modulate_layer(canvas, 0.65, m_g)
        modulate_stroke(canvas, [(gx1 + 0.7, 226.2), (gx1 + 0.7, 253.2)], 1.18, 1.0, clip_mask=m_suppressor)
    modulate_stroke(canvas, [(490.2, 226.6), (490.2, 252.8)], 0.80, 1.2, clip_mask=m_suppressor)

    # 3f. Curved 9mm Waffle Magazine (crisp flat DMS charcoal ribs)
    mag_band = np.clip(
        solid_band(p["mag_body"]) * dms_hard_slant(216.0, 266.0, 0.90, 1.08) * dms_flat_planar(262.0, 332.0, 1.03, 1.00, 0.88),
        0,
        255,
    )
    paint_layer(canvas, mag_band, m_mag_body)

    def mag_pt(u: float, v: float) -> tuple[float, float]:
        bow = 1.5 * math.sin(math.pi * v)
        xl = 217.8 + (227.2 - 217.8) * v + bow
        xr = 254.2 + (264.0 - 254.2) * v + bow
        yl = 267.5 + (326.8 - 267.5) * v
        yr = 264.5 + (321.2 - 264.5) * v
        return (xl + (xr - xl) * u, yl + (yr - yl) * u)

    v_bands = [(0.14, 0.31), (0.35, 0.52), (0.56, 0.73), (0.77, 0.93)]
    u_cols = [(0.11, 0.45), (0.55, 0.89)]
    for v0, v1 in v_bands:
        for u0, u1 in u_cols:
            cell = rounded_poly([mag_pt(u0, v0), mag_pt(u1, v0), mag_pt(u1, v1), mag_pt(u0, v1)], 0.5, steps=4)
            paint_layer(canvas, p["mag_cell"], np.minimum(poly_mask(cell), m_mag_body), opacity=0.92)
            stroke_poly(canvas, [mag_pt(u0 + 0.02, v1), mag_pt(u1, v1), mag_pt(u1, v0 + 0.02)], p["mag_rib_hi"], 0.95, closed=False, clip_mask=m_mag_body, opacity=0.58)

    for u0, u1 in [(0.12, 0.34), (0.42, 0.62), (0.70, 0.88)]:
        cell = rounded_poly([mag_pt(u0, 0.02), mag_pt(u1, 0.02), mag_pt(u1, 0.10), mag_pt(u0, 0.10)], 0.4, steps=4)
        paint_layer(canvas, p["mag_cell"], np.minimum(poly_mask(cell), m_mag_body), opacity=0.82)

    m_mag_ao = np.minimum(poly_mask([mag_pt(-0.05, -0.05), mag_pt(1.05, -0.05), mag_pt(1.05, 0.14), mag_pt(-0.05, 0.14)]), m_mag_body)
    modulate_layer(canvas, p["ao_dark"], m_mag_ao)

    paint_layer(canvas, np.clip(solid_band(p["rubber_dark"]) * dms_flat_planar(322.0, 336.0, 1.18, 1.00, 0.80), 0, 255), m_mag_floor)
    stroke_poly(canvas, [(226.0, 330.3), (266.5, 323.2)], p["mag_rib_hi"], 0.95, closed=False, clip_mask=m_mag_floor, opacity=0.52)

    # 3g. Trigger & Trigger Guard & Mag Release Paddle
    paint_layer(canvas, p["trigger_col"], m_trigger)
    stroke_poly(canvas, [(192.6, 260.8), (192.4, 265.0), (194.4, 268.2)], (108, 108, 109), 0.85, closed=False, clip_mask=m_trigger, opacity=0.68)

    paint_layer(canvas, np.clip(solid_band(p["lower_base"]) * dms_flat_planar(260.0, 282.0, 1.04, 1.00, 0.82), 0, 255), m_tguard_ring)
    modulate_stroke(canvas, [(184.0, 280.0), (206.0, 280.0)], 1.16, 0.95, clip_mask=m_tguard_ring)
    paint_layer(canvas, p["rubber_dark"], m_mag_rel)

    # 3h. Pistol Grip
    gr_band = np.clip(
        solid_band(p["grip_base"]) * dms_hard_slant(134.0, 183.0, 0.88, 1.10) * dms_flat_planar(258.0, 321.0, 1.03, 1.00, 0.88),
        0,
        255,
    )
    paint_layer(canvas, gr_band, m_grip)
    grip_panel_pts = rounded_poly([(157.8, 270.0), (174.6, 273.5), (158.2, 310.0), (141.4, 304.6)], 1.2)
    modulate_layer(canvas, 0.84, np.minimum(poly_mask(grip_panel_pts), m_grip))
    modulate_stroke(canvas, grip_panel_pts, 1.16, 0.95, closed=True, clip_mask=m_grip)
    for i in range(9):
        t = (i + 0.5) / 9.0
        fx, fy = 178.0 - 17.5 * t, 276.0 + 35.5 * t
        modulate_stroke(canvas, [(fx - 3.6, fy - 1.2), (fx + 1.0, fy + 0.4)], 0.76, 1.1, clip_mask=m_grip)
        rx, ry = 154.2 - 17.5 * t, 271.5 + 33.8 * t
        modulate_stroke(canvas, [(rx - 1.2, ry - 0.5), (rx + 3.4, ry + 1.1)], 0.76, 1.1, clip_mask=m_grip)

    paint_layer(canvas, np.clip(solid_band(p["rubber_dark"]) * dms_hard_slant(133.0, 160.0, 0.88, 1.14), 0, 255), m_grip_heel)
    modulate_stroke(canvas, [(135.5, 309.6), (158.8, 317.8)], 1.20, 0.95, clip_mask=m_grip_heel)

    # 3i. Folding Skeletonized Stock + Rubber Buttpad
    paint_layer(canvas, np.clip(solid_band(p["stock_base"]) * dms_flat_planar(219.0, 288.5, 1.04, 1.00, 0.86), 0, 255), m_stock)
    m_st_up = np.minimum(
        poly_mask([(28, 231.0), (100.5, 231.0), (119, 226.0), (135.5, 218.6), (135.5, 224.2), (119, 231.0), (100.5, 235.6), (28, 235.6)]),
        m_stock,
    )
    modulate_layer(canvas, p["chamfer_up"], m_st_up)
    modulate_stroke(canvas, [(30, 235.8), (100.5, 235.8), (119, 231.0), (134.5, 224.6)], p["chamfer_ridge"], 1.05, clip_mask=m_stock)
    m_st_dn = np.minimum(poly_mask([(46, 253.2), (136, 253.2), (136, 257.5), (46, 257.5)]), m_stock)
    modulate_layer(canvas, p["chamfer_dn"], m_st_dn)

    st_cut_1 = rounded_poly([(37.5, 239.8), (81.5, 239.8), (78.0, 248.6), (37.5, 248.6)], 0.8)
    st_cut_2 = rounded_poly([(88.5, 239.8), (116.5, 239.8), (116.5, 248.6), (85.0, 248.6)], 0.8)
    for cut in (st_cut_1, st_cut_2):
        mc = np.minimum(poly_mask(cut), m_stock)
        paint_layer(canvas, p["stock_recess"], mc)
        modulate_stroke(canvas, [cut[0], cut[1]], 0.72, 1.15, clip_mask=mc)
        modulate_stroke(canvas, [(cut[3][0] + 1.0, cut[3][1] + 0.9), (cut[2][0] - 1.0, cut[2][1] + 0.9)], p["chamfer_ridge"], 1.05, clip_mask=m_stock)

    sling_pad = rrect_pts(121.0, 239.8, 130.0, 248.6, 0.7)
    paint_layer(canvas, p["stock_recess"], np.minimum(poly_mask(sling_pad), m_stock), opacity=0.76)
    for sx in (123.5, 125.8, 128.0):
        modulate_stroke(canvas, [(sx, 241.2), (sx, 247.2)], 1.16, 0.8, clip_mask=m_stock)

    toe_rec = rounded_poly([(34.5, 255.0), (41.2, 255.0), (39.2, 280.5), (35.0, 280.5)], 0.8)
    paint_layer(canvas, p["stock_recess"], np.minimum(poly_mask(toe_rec), m_stock), opacity=0.72)

    paint_layer(canvas, np.clip(solid_band(p["rubber_dark"]) * dms_flat_planar(230.0, 288.5, 1.12, 1.00, 0.82), 0, 255), m_buttpad)
    for by in np.linspace(235.5, 282.5, 9):
        modulate_stroke(canvas, [(20.5, by), (26.2, by)], 0.76, 1.05, clip_mask=m_buttpad)
    modulate_stroke(canvas, [(29.0, 231.0), (31.5, 287.8)], 0.72, 1.3, clip_mask=m_stock)

    paint_layer(canvas, np.clip(solid_band(p["lower_base"]) * dms_hard_slant(133.5, 140.2, 0.86, 1.14), 0, 255), m_hinge)
    modulate_stroke(canvas, [(133.8, 221.0), (133.8, 256.5)], 0.72, 1.2, clip_mask=m_stock)
    modulate_stroke(canvas, [(140.0, 221.0), (140.0, 256.5)], 0.72, 1.2, clip_mask=m_upper)

    # 3j. Lower Receiver
    paint_layer(canvas, np.clip(solid_band(p["lower_base"]) * dms_flat_planar(246.2, 272.5, 1.03, 1.00, 0.85), 0, 255), m_lower)
    m_lo_ao = np.minimum(poly_mask([(137, 246.2), (273, 246.2), (273, 249.6), (137, 249.6)]), m_lower)
    modulate_layer(canvas, p["ao_dark"], m_lo_ao)
    m_mw_front = np.minimum(poly_mask([(254.0, 247.5), (272.0, 247.5), (266.0, 261.2), (254.0, 261.2)]), m_lower)
    modulate_layer(canvas, 1.10, m_mw_front)
    emboss_groove(canvas, [(212.0, 248.5), (212.0, 269.5)], p["seam_dark"], p["seam_hi"], 1.25, dy_hi=0.0, dx_hi=1.05, clip_mask=m_lower)
    emboss_groove(canvas, [(256.2, 248.5), (256.2, 266.5)], p["seam_dark"], p["seam_hi"], 1.25, dy_hi=0.0, dx_hi=1.05, clip_mask=m_lower)

    paint_layer(canvas, p["scope_ring"], poly_mask(ellipse_pts(173.5, 254.5, 3.0, 3.0, steps=20)))
    paint_layer(canvas, p["scope_ring"], poly_mask(rrect_pts(173.5, 253.2, 182.2, 255.8, 0.5)))
    stroke_poly(canvas, [(174.5, 253.7), (181.2, 253.7)], p["bolt_hi"], 0.8, closed=False, opacity=0.48)

    # Circular Star-Ring Arsenal Emblem (integrated neutral laser etch)
    em_cx, em_cy = 236.2, 256.6
    stroke_poly(canvas, ellipse_pts(em_cx, em_cy, 4.7, 4.7, steps=28), p["logo_col"], 1.0, closed=True, clip_mask=m_lower, opacity=0.62)
    stroke_poly(canvas, [(em_cx - 3.9, em_cy + 0.3), (em_cx + 3.9, em_cy + 0.3)], p["logo_col"], 0.85, closed=False, clip_mask=m_lower, opacity=0.58)
    stroke_poly(canvas, [(em_cx - 1.8, em_cy + 2.6), (em_cx + 0.4, em_cy - 3.2), (em_cx + 2.4, em_cy + 0.3)], p["logo_col"], 0.95, closed=False, clip_mask=m_lower, opacity=0.62)

    # 3k. Upper Receiver (flat DMS military steel + sharp 45-deg CNC chamfers + CS/LR49 mark)
    paint_layer(canvas, np.clip(solid_band(p["upper_base"]) * dms_flat_planar(220.2, 247.2, 1.03, 1.00, 0.90), 0, 255), m_upper)
    m_up_top = np.minimum(poly_mask([(137, 220.2), (273.5, 220.2), (273.5, 226.2), (137, 226.2)]), m_upper)
    modulate_layer(canvas, p["chamfer_up"], m_up_top)
    modulate_stroke(canvas, [(138.5, 226.3), (272.5, 226.3)], p["chamfer_ridge"], 1.1, clip_mask=m_upper)
    m_up_bot = np.minimum(poly_mask([(137, 242.4), (273.5, 242.4), (273.5, 247.2), (137, 247.2)]), m_upper)
    modulate_layer(canvas, p["chamfer_dn"], m_up_bot)

    rear_panel = rounded_poly([(150.0, 227.6), (208.0, 227.6), (206.0, 239.8), (150.0, 239.8)], 0.7)
    m_rpan = np.minimum(poly_mask(rear_panel), m_upper)
    modulate_layer(canvas, 0.89, m_rpan)
    modulate_stroke(canvas, [(150.8, 227.8), (207.2, 227.8)], 0.72, 1.15, clip_mask=m_upper)
    modulate_stroke(canvas, [(150.8, 240.3), (205.5, 240.3)], p["chamfer_ridge"], 1.05, clip_mask=m_upper)

    draw_vector_engraving(
        canvas, "CS/LR49", x0=159.5, y0=231.5, char_w=4.2, char_h=5.2, spacing=1.5,
        color=p["logo_col"], stroke_w=0.82, clip_mask=m_rpan, opacity=0.56,
    )

    eject_pts = rrect_pts(218.0, 227.8, 256.5, 239.4, 0.9)
    m_eject = np.minimum(poly_mask(eject_pts), m_upper)
    modulate_stroke(canvas, [(218.8, 227.2), (255.8, 227.2)], 0.68, 1.25, clip_mask=m_upper)
    modulate_stroke(canvas, [(218.8, 240.2), (255.8, 240.2)], p["chamfer_ridge"], 1.20, clip_mask=m_upper)
    paint_layer(canvas, p["recess_dark"], m_eject)

    bolt_pts = rrect_pts(221.0, 230.0, 253.8, 238.0, 0.6)
    m_bolt = np.minimum(poly_mask(bolt_pts), m_eject)
    paint_layer(canvas, np.clip(solid_band(p["bolt_metal"]) * dms_flat_planar(230.0, 238.0, 1.16, 1.00, 0.80), 0, 255), m_bolt)
    stroke_poly(canvas, [(222.2, 231.2), (252.2, 231.2)], p["bolt_hi"], 0.95, closed=False, clip_mask=m_bolt, opacity=0.76)
    modulate_stroke(canvas, [(240.5, 230.0), (240.5, 238.0)], 0.68, 1.4, clip_mask=m_bolt)
    ch_pts = rrect_pts(251.5, 231.2, 260.0, 236.2, 0.7)
    paint_layer(canvas, np.clip(solid_band(p["scope_ring"]) * dms_flat_planar(231.2, 236.2, 1.18, 1.00, 0.78), 0, 255), poly_mask(ch_pts))

    emboss_groove(canvas, [(272.6, 220.8), (272.6, 255.8)], p["seam_dark"], p["seam_hi"], 1.45, dy_hi=0.0, dx_hi=1.1)
    emboss_groove(canvas, [(140.5, 246.6), (272.0, 246.6)], p["seam_dark"], p["seam_hi"], 1.35, dy_hi=1.05)

    # 3l. Stepped M-LOK Handguard (DMS crisp flat armor planes + muzzle-facing >>> chevrons)
    paint_layer(canvas, np.clip(solid_band(p["handguard_base"]) * dms_flat_planar(220.2, 256.4, 1.04, 1.00, 0.86), 0, 255), m_handguard)
    m_hg_up1 = np.minimum(poly_mask([(273, 220.2), (325.4, 220.2), (326.4, 225.4), (273, 225.4)]), m_handguard)
    modulate_layer(canvas, p["chamfer_up"], m_hg_up1)
    m_hg_up2 = np.minimum(poly_mask([(336, 234.0), (393.5, 234.0), (393.5, 238.0), (336, 238.0)]), m_handguard)
    modulate_layer(canvas, p["chamfer_up"], m_hg_up2)
    modulate_stroke(canvas, [(337, 238.1), (391.8, 238.1)], p["chamfer_ridge"], 1.05, clip_mask=m_handguard)
    m_hg_dn = np.minimum(poly_mask([(273, 251.4), (388, 251.4), (388, 256.4), (273, 256.4)]), m_handguard)
    modulate_layer(canvas, p["chamfer_dn"], m_hg_dn)

    modulate_stroke(canvas, [(335.5, 233.4), (393.8, 233.4)], 0.70, 1.9, clip_mask=m_suppressor)
    modulate_stroke(canvas, [(393.6, 239.5), (387.5, 252.5)], 0.72, 2.0, clip_mask=m_suppressor)

    for sx0, sx1 in [(284.0, 299.5), (305.5, 321.0)]:
        slot = rrect_pts(sx0, 225.8, sx1, 229.6, 0.8)
        paint_layer(canvas, p["recess_dark"], np.minimum(poly_mask(slot), m_handguard))
        modulate_stroke(canvas, [(sx0 + 0.8, 230.3), (sx1 - 0.8, 230.3)], p["chamfer_ridge"], 0.9, clip_mask=m_handguard)

    for cx in (280.5, 286.5, 292.5):
        chev = [(cx - 2.2, 237.2), (cx + 2.0, 241.0), (cx - 2.2, 244.8)]
        stroke_poly(canvas, chev, p["recess_dark"], 2.0, closed=False, clip_mask=m_handguard, opacity=0.95)
        chev_hi = [(cx - 1.0, 237.6), (cx + 3.1, 241.0), (cx - 1.0, 244.4)]
        modulate_stroke(canvas, chev_hi, p["chamfer_ridge"], 0.85, clip_mask=m_handguard)

    for sx0, sx1 in [(304.5, 322.5), (331.5, 350.5), (358.5, 377.5)]:
        slot = rrect_pts(sx0, 239.0, sx1, 242.8, 0.8)
        paint_layer(canvas, p["recess_dark"], np.minimum(poly_mask(slot), m_handguard))
        modulate_stroke(canvas, [(sx0 + 0.8, 243.6), (sx1 - 0.8, 243.6)], p["chamfer_ridge"], 0.9, clip_mask=m_handguard)

    for sx0, sx1 in [(296.5, 314.5), (324.5, 343.5), (352.5, 370.5)]:
        slot = rrect_pts(sx0, 247.8, sx1, 251.4, 0.7)
        paint_layer(canvas, p["recess_dark"], np.minimum(poly_mask(slot), m_handguard))
        modulate_stroke(canvas, [(sx0 + 0.8, 252.1), (sx1 - 0.8, 252.1)], p["seam_hi"], 0.85, clip_mask=m_handguard)

    # -----------------------------------------------------------------------
    # 4. Master Silhouette Union, Disciplined 3.45px Outline & Open Windows
    # -----------------------------------------------------------------------
    main_sil = np.zeros((H_BAND, SS), dtype=np.uint8)
    for m in [
        m_buttpad, m_stock, m_hinge, m_upper, m_lower, m_grip, m_grip_heel,
        m_tguard_ring, m_mag_rel, m_mag_body, m_mag_floor, m_handguard, m_gas_block,
        m_top_rail, m_top_teeth, m_bot_rail, m_bot_teeth, m_suppressor,
        m_bipod_clamp, m_bipod_outer, m_bipod_collar, m_bipod_inner, m_bipod_foot,
        *scope_masks,
    ]:
        main_sil = np.maximum(main_sil, m)

    all_holes = m_tguard_hole.copy()
    for hm in scope_holes:
        all_holes = np.maximum(all_holes, hm)

    main_sil = np.where(all_holes >= 128, 0, main_sil).astype(np.uint8)
    sil_mask = np.maximum(main_sil, m_trigger)

    OUTLINE_OUTER = 3.45
    OUTLINE_INNER = 1.35
    OUTLINE_FINE = 1.00
    aa_half = 0.50

    solid_band_b = main_sil >= 128
    hole_band_b = all_holes >= 128
    trig_band_b = m_trigger >= 128

    filled_band_b = solid_band_b | hole_band_b
    dist_ext = distance_transform_edt(~filled_band_b) / K
    dist_in_hole = distance_transform_edt(hole_band_b) / K
    dist_trig = distance_transform_edt(~trig_band_b) / K

    alpha_ext = np.clip((OUTLINE_OUTER + aa_half - dist_ext) / (2.0 * aa_half), 0.0, 1.0)
    alpha_hole = np.clip((OUTLINE_INNER + aa_half - dist_in_hole) / (2.0 * aa_half), 0.0, 1.0)
    alpha_trig = np.clip((OUTLINE_FINE + aa_half - dist_trig) / (2.0 * aa_half), 0.0, 1.0)

    alpha_band = np.where(hole_band_b, np.maximum(alpha_hole, alpha_trig), alpha_ext)

    sil_a = sil_mask.astype(np.float32) / 255.0
    rgb_ss = np.zeros((SS, SS, 3), dtype=np.uint8)
    rgb_ss[DT_Y0:DT_Y1, :, :] = np.clip(
        np.round(canvas * sil_a[:, :, None]), 0, 255
    ).astype(np.uint8)
    a_ss = np.zeros((SS, SS), dtype=np.uint8)
    a_ss[DT_Y0:DT_Y1, :] = np.clip(np.round(alpha_band * 255.0), 0, 255).astype(np.uint8)

    out_rgb = np.array(
        Image.fromarray(rgb_ss, mode="RGB").resize(
            (OUT_SIZE, OUT_SIZE), Image.Resampling.LANCZOS
        ),
        dtype=np.uint8,
    )
    out_a = cv2.resize(a_ss, (OUT_SIZE, OUT_SIZE), interpolation=cv2.INTER_AREA)

    # Strict RimWorld black-matted AA hard invariants
    out_rgb[out_a < 255] = 0
    return Image.fromarray(np.dstack([out_rgb, out_a]), mode="RGBA")


# ---------------------------------------------------------------------------
# Hard QA Metrics Inspection
# ---------------------------------------------------------------------------


def inspect_sprite(im: Image.Image) -> dict:
    arr = np.array(im)
    rgb = arr[:, :, :3]
    a = arr[:, :, 3]
    trans_nz = int(np.any(rgb[a == 0] != 0, axis=-1).sum())
    semi_nz = int(np.any(rgb[(a > 0) & (a < 255)] != 0, axis=-1).sum())
    semi_px = int(((a > 0) & (a < 255)).sum())
    ys, xs = np.where(a > 0)
    bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
    bw = bbox[2] - bbox[0] + 1
    bh = bbox[3] - bbox[1] + 1
    cx = round((bbox[0] + bbox[2]) / 2.0, 2)
    cy = round((bbox[1] + bbox[3]) / 2.0, 2)
    cc_any, _ = cv2.connectedComponents((a > 0).astype(np.uint8))
    cc_solid, _ = cv2.connectedComponents((a >= 128).astype(np.uint8))
    bg_cc, _ = cv2.connectedComponents((a == 0).astype(np.uint8))
    mask_int = (a == 255) & (rgb.max(axis=2) >= 22)
    b_minus_r = round(float(np.median(rgb[mask_int, 2].astype(float) - rgb[mask_int, 0].astype(float))), 2)
    return {
        "size": list(im.size),
        "bbox": bbox,
        "bbox_wh": [bw, bh],
        "aspect_ratio": round(bw / bh, 3),
        "center_xy": [cx, cy],
        "canvas_width_ratio": round(bw / OUT_SIZE, 4),
        "trans_rgb_nonzero": trans_nz,
        "semi_nonblack": semi_nz,
        "semi_px": semi_px,
        "cc_alpha_gt_0": int(cc_any - 1),
        "cc_alpha_ge_128": int(cc_solid - 1),
        "transparent_regions": int(bg_cc - 1),
        "rgb_p10": np.percentile(rgb[mask_int], 10, axis=0).astype(int).tolist(),
        "rgb_p50": np.percentile(rgb[mask_int], 50, axis=0).astype(int).tolist(),
        "rgb_p90": np.percentile(rgb[mask_int], 90, axis=0).astype(int).tolist(),
        "median_B_minus_R": b_minus_r,
    }


# ---------------------------------------------------------------------------
# Visual QA Sheets: DMS Lineup, v3 vs v4, Showcase, Closeups, & Ortho Arc
# ---------------------------------------------------------------------------


def build_dms_lineup(sprites: dict[tuple[str, str], Image.Image], out_path: Path):
    """Side-by-side native-scale comparison of v4 CS/LR49 inside the real DMS original weapon family."""
    dms_list = [
        ("CS/LR49 v4 Long (Neutral Charcoal)", sprites[("long", "tactical_black")], True),
        ("CS/LR49 v4 Short (Neutral Charcoal)", sprites[("short", "tactical_black")], True),
    ]
    dms_files = [
        ("DMS_MarksmanRifle (Orig)", DMS_WEAPONS_DIR / "DMS_MarksmanRifle.png"),
        ("DMS_AntiMaterialRifle (Orig)", DMS_WEAPONS_DIR / "DMS_AntiMaterialRifle.png"),
        ("DMS_BattleRifle (Orig)", DMS_WEAPONS_DIR / "DMS_BattleRifle.png"),
        ("DMS_AssaultRifle (Orig)", DMS_WEAPONS_DIR / "DMS_AssaultRifle.png"),
        ("DMS_HeavyMachineGun (Orig)", DMS_WEAPONS_DIR / "DMS_HeavyMachineGun.png"),
        ("DMS_LightMachineGun (Orig)", DMS_WEAPONS_DIR / "DMS_LightMachineGun.png"),
        ("CSLR4.png (Benchmark)", REF_CSLR4),
    ]
    for lbl, p in dms_files:
        if p.exists():
            dms_list.append((lbl, Image.open(p).convert("RGBA"), False))

    # 3 columns x 3 rows at 1:1 native 512px scale on split Light/Soil/Grass backgrounds
    cols = 3
    rows = math.ceil(len(dms_list) / cols)
    cw, ch = 540, 260
    W = cols * cw + (cols + 1) * 18
    H = 54 + rows * (ch + 16) + 170
    sheet = Image.new("RGBA", (W, H), (22, 25, 30, 255))
    d = ImageDraw.Draw(sheet)
    d.text(
        (20, 14),
        "DMS Original Weapon Family Lineup (Native 512px Scale): CS/LR49 v4 Neutral Charcoal vs. 6 Real DMS-Core Weapons + CSLR4.png",
        fill=(242, 245, 250, 255),
    )

    for idx, (lbl, im, is_ours) in enumerate(dms_list):
        r_i, c_i = idx // cols, idx % cols
        x0 = 18 + c_i * (cw + 18)
        y0 = 46 + r_i * (ch + 16)
        border = (255, 198, 64, 255) if is_ours else (82, 88, 98, 255)
        d.rounded_rectangle([x0, y0, x0 + cw, y0 + ch], radius=6, fill=(32, 36, 42, 255), outline=border, width=2 if is_ours else 1)

        arr = np.array(im)
        rgb, a = arr[:, :, :3], arr[:, :, 3]
        mask = (a == 255) & (rgb.max(axis=2) >= 22)
        p50 = np.percentile(rgb[mask], 50, axis=0).astype(int).tolist() if mask.any() else [0, 0, 0]
        p90 = np.percentile(rgb[mask], 90, axis=0).astype(int).tolist() if mask.any() else [0, 0, 0]
        br = float(np.median(rgb[mask, 2].astype(float) - rgb[mask, 0].astype(float))) if mask.any() else 0.0
        d.text(
            (x0 + 10, y0 + 7),
            f"{lbl}  |  p50={p50} p90={p90} B-R={br:+.1f}",
            fill=(255, 226, 130, 255) if is_ours else (228, 232, 240, 255),
        )

        # Split Light UI (#DCE0E5) | RimWorld Soil (#605947)
        d.rectangle([x0 + 8, y0 + 28, x0 + cw // 2, y0 + ch - 8], fill=(220, 224, 229, 255))
        d.rectangle([x0 + cw // 2, y0 + 28, x0 + cw - 8, y0 + ch - 8], fill=(96, 89, 71, 255))
        b = im.getbbox()
        if b:
            crop = im.crop(b)
            # Native 1:1 scale (all 512px sprites fit cleanly inside 524x220 box!)
            sheet.alpha_composite(crop, (x0 + (cw - crop.width) // 2, y0 + 28 + (ch - 36 - crop.height) // 2))

    # Bottom strip: 96px in-game RimWorld grass lineup (all weapons side-by-side at real gameplay size)
    sy = 46 + rows * (ch + 16) + 6
    d.rounded_rectangle([18, sy, W - 18, H - 16], radius=6, fill=(84, 90, 68, 255), outline=(116, 122, 100, 255))
    d.text((32, sy + 10), "In-Game 96px Gameplay Scale Lineup on RimWorld Grass Terrain (Check Zero Color/Style Seam Inside DMS Arsenal)", fill=(244, 242, 232, 255))
    slot_w = (W - 60) // len(dms_list)
    for i, (lbl, im, is_ours) in enumerate(dms_list):
        s96 = im.resize((96, 96), Image.Resampling.LANCZOS)
        c96 = s96.crop(s96.getbbox())
        cx = 30 + i * slot_w + (slot_w - c96.width) // 2
        cy = sy + 48 + (74 - c96.height) // 2
        sheet.alpha_composite(c96, (cx, cy))
        short_lbl = lbl.split(" (")[0].replace("DMS_", "").replace("CS/LR49 v4 ", "v4 ")
        d.text((30 + i * slot_w + 18, sy + 124), short_lbl, fill=(255, 230, 140, 255) if is_ours else (228, 232, 218, 255))

    sheet.convert("RGB").save(out_path, format="PNG")


def build_v3_vs_v4(sprites: dict[tuple[str, str], Image.Image], out_path: Path):
    """Side-by-side comparison of v3_prev (cool-blue) vs v4 (true DMS neutral hard-step)."""
    if not V3_PREV_DIR.exists():
        return
    W, H = 1640, 920
    sheet = Image.new("RGBA", (W, H), (24, 27, 32, 255))
    d = ImageDraw.Draw(sheet)
    d.text(
        (24, 14),
        "CS/LR49 Neon Prototype: v3_prev (Cool-Blue Cast) vs. v4 (True DMS Neutral Charcoal + Crisp 3-Band Hard-Step Steel)",
        fill=(242, 245, 250, 255),
    )

    pairs = [
        ("LongScope TacticalBlack", ("long", "tactical_black"), "CSLR49_LongScope_TacticalBlack.png"),
        ("ShortScope TacticalBlack", ("short", "tactical_black"), "CSLR49_ShortScope_TacticalBlack.png"),
        ("LongScope OliveTactical", ("long", "olive_tactical"), "CSLR49_LongScope_OliveTactical.png"),
    ]

    row_h = 276
    for r_i, (label, key, fname) in enumerate(pairs):
        y0 = 48 + r_i * (row_h + 12)
        prev_path = V3_PREV_DIR / fname
        if not prev_path.exists():
            continue
        prev_im = Image.open(prev_path).convert("RGBA")
        curr_im = sprites[key]
        for c_i, (ver, im) in enumerate([("v3_prev (Before)", prev_im), ("v4 DMS-Aligned (Final)", curr_im)]):
            x0 = 24 + c_i * 804
            d.rounded_rectangle([x0, y0, x0 + 788, y0 + row_h], radius=6, fill=(34, 38, 44, 255), outline=(88, 94, 104, 255))
            d.text((x0 + 12, y0 + 7), f"{ver}  |  {label}", fill=(236, 240, 246, 255))
            d.rectangle([x0 + 8, y0 + 28, x0 + 780, y0 + 150], fill=(220, 224, 229, 255))
            d.rectangle([x0 + 8, y0 + 154, x0 + 780, y0 + 268], fill=(96, 89, 71, 255))
            crop = im.crop(im.getbbox())
            sc = min(610 / crop.width, 112 / crop.height)
            r_im = crop.resize((int(round(crop.width * sc)), int(round(crop.height * sc))), Image.Resampling.LANCZOS)
            sheet.alpha_composite(r_im, (x0 + 16 + (610 - r_im.width) // 2, y0 + 28 + (122 - r_im.height) // 2))
            sheet.alpha_composite(r_im, (x0 + 16 + (610 - r_im.width) // 2, y0 + 154 + (114 - r_im.height) // 2))
            im64 = im.resize((64, 64), Image.Resampling.LANCZOS)
            c64 = im64.crop(im64.getbbox())
            d.text((x0 + 690, y0 + 36), "64px", fill=(54, 58, 64, 255))
            sheet.alpha_composite(c64, (x0 + 706 - c64.width // 2, y0 + 62 + (68 - c64.height) // 2))
            d.text((x0 + 690, y0 + 162), "64px", fill=(236, 232, 220, 255))
            sheet.alpha_composite(c64, (x0 + 706 - c64.width // 2, y0 + 188 + (68 - c64.height) // 2))

    sheet.convert("RGB").save(out_path, format="PNG")


def build_showcase(sprites: dict[tuple[str, str], Image.Image], out_path: Path):
    cslr4 = Image.open(REF_CSLR4).convert("RGBA") if REF_CSLR4.exists() else None
    dms_dmr = Image.open(DMS_WEAPONS_DIR / "DMS_MarksmanRifle.png").convert("RGBA") if (DMS_WEAPONS_DIR / "DMS_MarksmanRifle.png").exists() else None

    W, H = 1720, 1460
    sheet = Image.new("RGBA", (W, H), (24, 27, 32, 255))
    d = ImageDraw.Draw(sheet)

    d.text(
        (24, 14),
        "CS/LR49 9mm Integrally Suppressed Sniper Rifle (RimWorld 512x512, Neon v4 True DMS-Aligned) - Dual-Scope & Multi-BG Showcase",
        fill=(242, 245, 250, 255),
    )

    row_h = 266
    col_w = 824
    for r_i, (c_key, c_tag, c_lbl) in enumerate(COLORWAYS):
        y0 = 46 + r_i * (row_h + 14)
        for s_i, (s_key, s_tag, s_lbl) in enumerate(SCOPES):
            x0 = 24 + s_i * (col_w + 24)
            im = sprites[(s_key, c_key)]
            b = im.getbbox()
            bw, bh = b[2] - b[0], b[3] - b[1]
            d.rounded_rectangle([x0, y0, x0 + col_w, y0 + row_h], radius=6, fill=(34, 38, 44, 255), outline=(88, 94, 104, 255))
            d.text((x0 + 12, y0 + 7), f"{s_lbl}  |  {c_lbl}   ({bw}x{bh}px, {bw/bh:.2f}:1)", fill=(236, 240, 246, 255))

            ty, th = y0 + 28, 114
            by, bh_b = ty + th + 4, 114
            d.rectangle([x0 + 8, ty, x0 + col_w - 8, ty + th], fill=(220, 224, 229, 255))
            d.rectangle([x0 + 8, by, x0 + col_w - 8, by + bh_b], fill=(96, 89, 71, 255))

            crop = im.crop(b)
            sc = min(560 / crop.width, 104 / crop.height)
            r_im = crop.resize((int(round(crop.width * sc)), int(round(crop.height * sc))), Image.Resampling.LANCZOS)
            sheet.alpha_composite(r_im, (x0 + 20 + (560 - r_im.width) // 2, ty + (th - r_im.height) // 2))
            sheet.alpha_composite(r_im, (x0 + 20 + (560 - r_im.width) // 2, by + (bh_b - r_im.height) // 2))

            im96 = im.resize((96, 96), Image.Resampling.LANCZOS)
            c96 = im96.crop(im96.getbbox())
            im64 = im.resize((64, 64), Image.Resampling.LANCZOS)
            c64 = im64.crop(im64.getbbox())

            rx1, rx2 = x0 + 644, x0 + 754
            d.text((rx1 - 14, ty + 8), "96px", fill=(54, 58, 64, 255))
            sheet.alpha_composite(c96, (rx1 - c96.width // 2, ty + 34 + (68 - c96.height) // 2))
            d.text((rx2 - 14, ty + 8), "64px", fill=(54, 58, 64, 255))
            sheet.alpha_composite(c64, (rx2 - c64.width // 2, ty + 34 + (68 - c64.height) // 2))

            d.text((rx1 - 14, by + 8), "96px", fill=(236, 232, 220, 255))
            sheet.alpha_composite(c96, (rx1 - c96.width // 2, by + 34 + (68 - c96.height) // 2))
            d.text((rx2 - 14, by + 8), "64px", fill=(236, 232, 220, 255))
            sheet.alpha_composite(c64, (rx2 - c64.width // 2, by + 34 + (68 - c64.height) // 2))

    y4, h4 = 890, 546
    d.rounded_rectangle([24, y4, 868, y4 + h4], radius=6, fill=(84, 90, 68, 255), outline=(112, 118, 96, 255))
    d.text((38, y4 + 10), "RimWorld In-Game Scale Readability on Terrain (144px / 96px / 64px) + DMS_MarksmanRifle & CSLR4", fill=(244, 242, 232, 255))

    scale_items = [
        ("Long Black", sprites[("long", "tactical_black")]),
        ("Long Olive", sprites[("long", "olive_tactical")]),
        ("Short Black", sprites[("short", "tactical_black")]),
    ]
    if dms_dmr is not None:
        scale_items.append(("DMS DMR", dms_dmr))
    if cslr4 is not None:
        scale_items.append(("CSLR4 Ref", cslr4))

    slot_w = 700 // len(scale_items)
    for idx, (lbl, _) in enumerate(scale_items):
        d.text((152 + idx * slot_w, y4 + 36), lbl, fill=(226, 230, 214, 255))

    for lbl, px_s, dy in [("144px (Close)", 144, 70), ("96px (Normal)", 96, 240), ("64px (UI/Far)", 64, 386)]:
        ry = y4 + dy
        d.text((38, ry + 26), lbl, fill=(240, 238, 228, 255))
        for i, (_, im) in enumerate(scale_items):
            s_im = im.resize((px_s, px_s), Image.Resampling.LANCZOS)
            c_im = s_im.crop(s_im.getbbox())
            cx = 144 + i * slot_w + (slot_w - c_im.width) // 2
            cy = ry + max(0, (110 if px_s == 144 else 76) - c_im.height) // 2
            sheet.alpha_composite(c_im, (cx, cy))

    d.rounded_rectangle([888, y4, W - 24, y4 + h4], radius=6, fill=(28, 32, 38, 255), outline=(92, 98, 108, 255))
    d.text((902, y4 + 10), "512x512 Canvas Centering & Proportion Lineup vs. DMS_MarksmanRifle & CSLR4", fill=(238, 242, 248, 255))

    lineup = [
        ("CS/LR49 v4 Long", sprites[("long", "tactical_black")]),
        ("CS/LR49 v4 Short", sprites[("short", "tactical_black")]),
    ]
    if dms_dmr is not None:
        lineup.append(("DMS_MarksmanRifle", dms_dmr))
    elif cslr4 is not None:
        lineup.append(("CSLR4.png", cslr4))

    box_s = 240
    l_slot = (W - 24 - 902) // len(lineup)
    for i, (lbl, im) in enumerate(lineup):
        bx = 902 + i * l_slot + (l_slot - box_s) // 2
        by = y4 + 54
        d.rectangle([bx, by, bx + box_s, by + box_s], fill=(220, 224, 229, 255))
        d.rectangle([bx + box_s // 2, by, bx + box_s, by + box_s], fill=(96, 89, 71, 255))
        d.rectangle([bx, by, bx + box_s, by + box_s], outline=(190, 68, 68, 220), width=1)
        d.line([(bx, by + box_s // 2), (bx + box_s, by + box_s // 2)], fill=(185, 68, 68, 115), width=1)
        d.line([(bx + box_s // 2, by), (bx + box_s // 2, by + box_s)], fill=(185, 68, 68, 115), width=1)
        th = im.resize((box_s, box_s), Image.Resampling.LANCZOS)
        sheet.alpha_composite(th, (bx, by))
        d.text((bx + 4, by + box_s + 8), lbl, fill=(230, 234, 240, 255))

    dy_strip = y4 + 344
    d.rounded_rectangle([904, dy_strip, W - 40, y4 + h4 - 16], radius=6, fill=(22, 25, 30, 255), outline=(72, 78, 88, 255))
    d.text((918, dy_strip + 8), "Dark UI (#16191E) Edge & Silhouette Contrast Audit (v4 Neutral Charcoal Long vs Short)", fill=(210, 216, 226, 255))
    for i, (s_key, lbl) in enumerate([("long", "LongScope Black"), ("short", "ShortScope Black")]):
        im = sprites[(s_key, "tactical_black")]
        crop = im.crop(im.getbbox())
        sc = min(364 / crop.width, 128 / crop.height)
        r_im = crop.resize((int(round(crop.width * sc)), int(round(crop.height * sc))), Image.Resampling.LANCZOS)
        px = 918 + i * 388 + (364 - r_im.width) // 2
        py = dy_strip + 34 + (136 - r_im.height) // 2
        sheet.alpha_composite(r_im, (px, py))

    sheet.convert("RGB").save(out_path, format="PNG")


def build_closeups(sprites: dict[tuple[str, str], Image.Image], out_path: Path):
    W, H = 1720, 1120
    sheet = Image.new("RGBA", (W, H), (24, 27, 32, 255))
    d = ImageDraw.Draw(sheet)
    d.text(
        (24, 14),
        "CS/LR49 v4 True DMS-Aligned 4x Nearest-Neighbor Audit (Neutral Charcoal, Hard-Step Steel, Open Bridges, CS/LR49 Mark, Rigid Bipod)",
        fill=(242, 245, 250, 255),
    )

    rows = [
        ("Long TacticalBlack", sprites[("long", "tactical_black")], [
            ("Long Scope & Open Bridge Window", (124, 160, 314, 224)),
            ("Receiver CS/LR49, Emblem & Trigger", (132, 214, 276, 302)),
            ("Handguard >>> & Flat M-LOK", (268, 214, 398, 274)),
            ("Rigid Bipod (x=364..450.5) & Steel", (346, 220, 500, 284)),
        ]),
        ("Short TacticalBlack", sprites[("short", "tactical_black")], [
            ("Short Scope & Open QD Bridge", (158, 170, 246, 224)),
            ("Stock Cutouts, Sling Pad & Hinge", (12, 212, 148, 298)),
            ("Trigger Window, Grip & Waffle Mag", (128, 244, 276, 342)),
            ("Rigid Bipod Gap & Dual Grooves", (346, 220, 500, 284)),
        ]),
        ("Long OliveTactical", sprites[("long", "olive_tactical")], [
            ("Long Scope & Olive Upper Bevels", (124, 160, 314, 248)),
            ("Olive Receiver CS/LR49 & Emblem", (132, 214, 276, 302)),
            ("Olive Handguard & Neutral Steel", (268, 214, 420, 280)),
            ("Rigid Bipod & Muzzle Grooves", (346, 220, 500, 284)),
        ]),
    ]

    cw, ch = 408, 336
    for r_i, (row_lbl, im, boxes) in enumerate(rows):
        y0 = 46 + r_i * (ch + 16)
        for c_i, (title, box) in enumerate(boxes):
            x0 = 24 + c_i * (cw + 14)
            d.rounded_rectangle([x0, y0, x0 + cw, y0 + ch], radius=6, fill=(76, 80, 86, 255), outline=(112, 118, 128, 255))
            d.rectangle([x0 + cw // 2, y0 + 28, x0 + cw - 2, y0 + ch - 2], fill=(216, 220, 225, 255))
            d.rectangle([x0 + 2, y0 + 2, x0 + cw - 2, y0 + 28], fill=(34, 38, 44, 255))
            d.text((x0 + 10, y0 + 7), f"{row_lbl}: {title}", fill=(240, 244, 250, 255))
            sub = im.crop(box)
            sc = min(4.0, (cw - 14) / sub.width, (ch - 38) / sub.height)
            z_im = sub.resize((int(round(sub.width * sc)), int(round(sub.height * sc))), Image.Resampling.NEAREST)
            sheet.alpha_composite(z_im, (x0 + (cw - z_im.width) // 2, y0 + 30 + (ch - 34 - z_im.height) // 2))

    sheet.convert("RGB").save(out_path, format="PNG")


def build_ortho_overlay(short_sprite: Image.Image, long_sprite: Image.Image, out_path: Path):
    """Exact orthogonal CAD alignment + 90-deg rigid-body bipod rotation proof arc."""
    if not REF_CAD_ORTHO.exists():
        return
    cad_bgr = cv2.imread(str(REF_CAD_ORTHO))
    gray = cv2.cvtColor(cad_bgr, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape
    row_med = np.median(gray, axis=1)
    white_rows = np.where((row_med > 245) & (np.arange(h) > 100) & (np.arange(h) < h - 80))[0]
    ry0, ry1 = int(white_rows[0]) + 2, int(white_rows[-1]) - 2
    sub = gray[ry0 : ry1 + 1, :]
    gun = (sub < 220).astype(np.uint8)
    gun[:, :15] = 0
    ys, xs = np.where(gun > 0)
    gx0, gx1 = int(xs.min()), int(xs.max())
    L = gx1 - gx0
    sc = 472.0 / L

    sy, _ = np.where(gun[:, gx0 + int(0.85 * L) : gx0 + int(0.95 * L)] > 0)
    sup_y1 = int(sy.max()) + ry0
    gun_nb = gun.copy()
    gun_nb[int((sup_y1 - ry0) + 55) :, int(gx0 + 0.65 * L) :] = 0
    yn, _ = np.where(gun_nb > 0)
    y_mid = 0.5 * (int(yn.min()) + int(yn.max())) + ry0

    bx0 = int(gx0 + (345.0 - 20.0) / sc)
    bx1 = int(gx0 + (385.0 - 20.0) / sc)
    bys, _ = np.where(gun[:, bx0:bx1] > 0)
    deployed_foot_y = 256.0 + (int(bys.max()) + ry0 - y_mid) * sc
    deployed_leg_px = deployed_foot_y - BIPOD_PIVOT_Y
    folded_leg_px = BIPOD_FOLDED_TIP_X - BIPOD_PIVOT_X

    M = np.array([[sc, 0.0, 20.0 - gx0 * sc], [0.0, sc, 256.0 - y_mid * sc]], dtype=np.float32)
    cad_aligned = cv2.warpAffine(cad_bgr, M, (OUT_SIZE, OUT_SIZE), flags=cv2.INTER_AREA, borderValue=(255, 255, 255))
    cad_rgb = cv2.cvtColor(cad_aligned, cv2.COLOR_BGR2RGB)

    sp_arr = np.array(short_sprite)
    sp_a = sp_arr[:, :, 3]
    sp_edges = cv2.Canny((sp_a >= 128).astype(np.uint8) * 255, 50, 150)
    sp_edges = cv2.dilate(sp_edges, np.ones((2, 2), np.uint8), iterations=1)

    overlay = cad_rgb.astype(np.float32) * 0.56 + sp_arr[:, :, :3].astype(np.float32) * (sp_a[:, :, None] / 255.0) * 0.44
    overlay = np.clip(overlay, 0, 255).astype(np.uint8)
    overlay[sp_edges > 0] = [0, 220, 255]

    ov_pil = Image.fromarray(overlay)
    od = ImageDraw.Draw(ov_pil)
    R = deployed_leg_px
    arc_box = [BIPOD_PIVOT_X - R, BIPOD_PIVOT_Y - R, BIPOD_PIVOT_X + R, BIPOD_PIVOT_Y + R]
    od.arc(arc_box, start=0, end=90, fill=(255, 196, 36), width=2)
    od.line([(BIPOD_PIVOT_X, BIPOD_PIVOT_Y), (BIPOD_PIVOT_X, deployed_foot_y)], fill=(255, 196, 36), width=1)
    od.line([(BIPOD_PIVOT_X, BIPOD_PIVOT_Y), (BIPOD_FOLDED_TIP_X, BIPOD_PIVOT_Y)], fill=(255, 196, 36), width=1)
    for px, py, col in [
        (BIPOD_PIVOT_X, BIPOD_PIVOT_Y, (255, 76, 76)),
        (BIPOD_PIVOT_X, deployed_foot_y, (255, 196, 36)),
        (BIPOD_FOLDED_TIP_X, BIPOD_PIVOT_Y, (255, 196, 36)),
    ]:
        od.ellipse([px - 2.5, py - 2.5, px + 2.5, py + 2.5], fill=col)

    crop_box = (0, 145, 512, 375)
    cw_p = int(512 * 2.5)
    ch_p = int((crop_box[3] - crop_box[1]) * 2.5)

    W = cw_p + 48
    H = ch_p * 3 + 144
    sheet = Image.new("RGB", (W, H), (24, 27, 32))
    d = ImageDraw.Draw(sheet)
    d.text(
        (24, 12),
        f"CS/LR49 v4 DMS-Aligned CAD Ortho + 90-Deg Rigid Bipod Arc Proof (Deployed={deployed_leg_px:.1f}px vs Folded={folded_leg_px:.1f}px, Tip x={BIPOD_FOLDED_TIP_X:.1f}px)",
        fill=(242, 245, 250),
    )

    panels = [
        (
            f"1. CAD Ortho (04) + v4 ShortScope Cyan Outline + Amber 90-Deg Rigid-Body Arc (Pivot x={BIPOD_PIVOT_X:.1f}, R={deployed_leg_px:.1f}px -> Folded Tip x={BIPOD_FOLDED_TIP_X:.1f}px)",
            ov_pil.crop(crop_box),
        ),
        (
            "2. Procedural v4 ShortScope Neutral Charcoal (1:1 Same Coordinate Frame, Open QD Bridge + Rigid Folded Bipod)",
            Image.alpha_composite(Image.new("RGBA", (512, 512), (225, 229, 234, 255)), short_sprite).convert("RGB").crop(crop_box),
        ),
        (
            "3. Procedural v4 LongScope Neutral Charcoal (1:1 Shared Chassis + CS/OS18 Long Scope w/ Open Bridge Window)",
            Image.alpha_composite(Image.new("RGBA", (512, 512), (225, 229, 234, 255)), long_sprite).convert("RGB").crop(crop_box),
        ),
    ]

    for i, (lbl, pim) in enumerate(panels):
        y0 = 42 + i * (ch_p + 32)
        d.text((24, y0), lbl, fill=(224, 230, 238))
        resized = pim.resize((cw_p, ch_p), Image.Resampling.NEAREST)
        sheet.paste(resized, (24, y0 + 20))
        if i == 0:
            lx = 24 + int(395 * 2.5)
            ly = y0 + 20 + int((315 - 145) * 2.5)
            d.rounded_rectangle([lx, ly, lx + 280, ly + 52], radius=4, fill=(24, 27, 32), outline=(255, 196, 36))
            d.text((lx + 10, ly + 8), f"90-Deg Rigid Bipod Proof (Pivot x={BIPOD_PIVOT_X:.1f})", fill=(255, 214, 92))
            d.text((lx + 10, ly + 28), f"Deployed: {deployed_leg_px:.1f}px  |  Folded: {folded_leg_px:.1f}px", fill=(238, 244, 250))

    sheet.save(out_path, format="PNG")


# ---------------------------------------------------------------------------
# CLI Entry & Determinism Verification
# ---------------------------------------------------------------------------


def run_generation(out_dir: Path, build_qa_sheets: bool = True) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    sprites: dict[tuple[str, str], Image.Image] = {}
    metrics_report: dict[str, dict] = {}

    for s_key, c_key, fname, _ in ALL_VARIANTS:
        im = build_cslr49(s_key, c_key)
        p = out_dir / fname
        im.save(p, format="PNG")
        sha = hashlib.sha256(p.read_bytes()).hexdigest()
        m = inspect_sprite(im)
        m["sha256"] = sha
        m["path"] = str(p)
        if m["trans_rgb_nonzero"] != 0 or m["semi_nonblack"] != 0:
            raise ValueError(f"{fname} failed black-matted AA invariant: {m}")
        if m["cc_alpha_ge_128"] != 1 or m["cc_alpha_gt_0"] != 1:
            raise ValueError(f"{fname} has detached solid islands: {m}")
        if m["transparent_regions"] != 3:
            raise ValueError(f"{fname} unexpected transparent_regions={m['transparent_regions']} (expected 3): {m}")
        metrics_report[fname] = m
        sprites[(s_key, c_key)] = im
        print(
            f"[{fname}] bbox={m['bbox']} wh={m['bbox_wh']} aspect={m['aspect_ratio']} "
            f"ratio={m['canvas_width_ratio']} trans_nz={m['trans_rgb_nonzero']} semi_nb={m['semi_nonblack']} "
            f"cc={m['cc_alpha_gt_0']}/{m['cc_alpha_ge_128']} bg={m['transparent_regions']} "
            f"p10={m['rgb_p10']} p50={m['rgb_p50']} p90={m['rgb_p90']} B-R={m['median_B_minus_R']:+.1f} "
            f"sha256={sha[:16]}..."
        )

    if build_qa_sheets:
        build_dms_lineup(sprites, BASE_DIR / "cslr49_dms_lineup.png")
        build_v3_vs_v4(sprites, BASE_DIR / "cslr49_v3_vs_v4.png")
        build_showcase(sprites, BASE_DIR / "cslr49_showcase.png")
        build_closeups(sprites, BASE_DIR / "cslr49_closeups.png")
        build_ortho_overlay(
            sprites[("short", "tactical_black")],
            sprites[("long", "tactical_black")],
            BASE_DIR / "cslr49_ortho_overlay.png",
        )
        print("Saved visual QA sheets to:", BASE_DIR)

    return metrics_report


def main():
    parser = argparse.ArgumentParser(description="Generate CS/LR49 9mm Suppressed Sniper Rifle RimWorld textures (v4 DMS-Aligned).")
    parser.add_argument("--out", type=Path, default=FINAL_DIR, help="Output directory for final PNGs")
    parser.add_argument("--textures-only", action="store_true", help="Generate final PNGs only without reading any reference images")
    parser.add_argument("--verify-determinism", action="store_true", help="Run twice independently and write determinism_report.json")
    args = parser.parse_args()

    report1 = run_generation(args.out, build_qa_sheets=not args.textures_only)
    if not args.textures_only or args.out == FINAL_DIR:
        (BASE_DIR / "texture_metrics.json").write_text(
            json.dumps(report1, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    if args.verify_determinism:
        det_dir = BASE_DIR / "_determinism_check"
        report2 = run_generation(det_dir, build_qa_sheets=False)
        det = {"all_byte_identical": True, "files": {}}
        for _, _, fname, _ in ALL_VARIANTS:
            h1 = report1[fname]["sha256"]
            h2 = report2[fname]["sha256"]
            match = h1 == h2
            if not match:
                det["all_byte_identical"] = False
            det["files"][fname] = {
                "run1_sha256": h1,
                "run2_sha256": h2,
                "byte_identical": match,
            }
        for f in det_dir.glob("*.png"):
            f.unlink()
        det_dir.rmdir()
        (BASE_DIR / "determinism_report.json").write_text(
            json.dumps(det, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print("Determinism check:", "PASS" if det["all_byte_identical"] else "FAIL")
        if not det["all_byte_identical"]:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
