"""Deterministic procedural vector texture generator for the Zhuhai Airshow
Next-Gen Bullpup Smart Rifle (RimWorld 512x512 RGBA Weapon Sprite, Neon Edition, v4).

v4 Sculpted Hard-Surface Volume & Pistol-Grip Heel Refinement:
  - Preserves v3's strict 90-degree orthographic sleek proportion (~476x184, ~2.58:1)
    with zero 3/4 oval-eye or handguard-tunnel foreshortening artifacts.
  - Rebuilds the pistol grip with a crisp, level industrial baseplate/floorplate heel,
    smooth ergonomic upper web (tiger's mouth), clean trigger-guard root transition,
    and 3D front-lit / rear-shaded polymer grip volume.
  - Elevates overall hard-surface thickness via true 3-plane matte chamfer lighting
    (bright upper 45-deg facet + soft ridge catchlight + neutral side wall + grounded
    lower undercut + soft contact AO under optic/cheek/magwell/barrel collar) and
    real recessed cavity depth on ejection port, cooling slots, and embossed panel seams.
  - Strictly restrained military aesthetics: zero redundant screws/clutter, zero harsh
    internal black lines, crisp single outer black outline (4.4px @512) & black-matted AA.

Outputs:
  - final/SmartRifle_SandShow.png       (Zhuhai Airshow two-tone sand-yellow & ochre-tan)
  - final/SmartRifle_TacticalBlack.png  (DMS/Spec-Ops luminous matte gunmetal & warm-slate)
  - final/SmartRifle_FieldCamo.png      (Practical matte olive/woodland digital camo)
  - smart_rifle_v3_vs_v4_compare.png    (v3 vs v4 full rifle + 4x grip heel & volume zoom)
  - smart_rifle_v4_vs_astra_v2_pk.png   (3-colorway PK vs Astra v2 on Light/Soil + 96/64px)
  - smart_rifle_showcase.png            (Multi-bg showcase, 144/96/64px readability, lineup)
  - smart_rifle_closeups.png            (Pixel-exact nearest-neighbor landmark closeups)
  - texture_metrics.json                (Hard QA metrics for all 3 final sprites)
  - determinism_report.json             (Two independent full runs byte-exact SHA256 check)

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
from scipy.ndimage import distance_transform_edt
from PIL import Image, ImageDraw

BASE_DIR = Path(r"C:\Users\A1337\AppData\Local\Temp\opencode\smart_rifle_neon")
FINAL_DIR = BASE_DIR / "final"
V3_BACKUP = BASE_DIR / "_v3_sand_backup.png"

ASTRA_FINAL_DIR = Path(r"C:\Users\A1337\AppData\Local\Temp\opencode\smart_rifle_astra\final")
ASTRA_MAP = {
    "sand_show": ASTRA_FINAL_DIR / "SmartRifle_Astra_Sand.png",
    "tactical_black": ASTRA_FINAL_DIR / "SmartRifle_Astra_Iron.png",
    "field_camo": ASTRA_FINAL_DIR / "SmartRifle_Astra_Olive.png",
}

REF_NEAR_SIDE = Path(
    r"G:\dev\zhuhai-airshow-refs\candidates\smart_rifle_cctv_0095s.png"
)
REF_CSLR4 = Path(
    r"G:\dev\starcct\Textures\Things\Item\Equipment\WeaponRanged\CSLR4.png"
)
REF_LINGXING = Path(
    r"G:\dev\starcct\Textures\Things\Item\Equipment\WeaponRanged\LingxingBR.png"
)

OUT_SIZE = 512
SS = 4096
K = SS / OUT_SIZE  # 8.0x supersampling

# Band-restricted EDT window (rifle spans y ~ 163..347; 130..380 leaves >30px margin)
DT_Y0 = int(130 * K)
DT_Y1 = int(380 * K)

VARIANTS = [
    ("sand_show", "SmartRifle_SandShow.png", "Sand Show (Zhuhai Two-Tone)"),
    ("tactical_black", "SmartRifle_TacticalBlack.png", "Tactical Black-Iron (DMS Matte)"),
    ("field_camo", "SmartRifle_FieldCamo.png", "Field Camo (Olive Digital)"),
]


# ---------------------------------------------------------------------------
# Vector & Hard-Surface Matte Shading Primitives (design space: 0..512)
# ---------------------------------------------------------------------------


def _S(pts, k: float = K) -> np.ndarray:
    arr = np.asarray(pts, dtype=np.float64) * k * 16.0
    return np.round(arr).astype(np.int32)


def bezier_quad(p0, p1, p2, steps: int = 16):
    t = np.linspace(0.0, 1.0, steps + 1)[:, None]
    p0, p1, p2 = np.array(p0), np.array(p1), np.array(p2)
    pts = (1.0 - t) ** 2 * p0 + 2.0 * (1.0 - t) * t * p1 + t**2 * p2
    return [tuple(p) for p in pts]


def rounded_poly(vertices, radii, steps: int = 10):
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


def rrect_pts(x0: float, y0: float, x1: float, y1: float, r: float, steps: int = 8):
    return rounded_poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], r, steps=steps)


def ellipse_pts(cx: float, cy: float, rx: float, ry: float, angle_deg: float = 0.0, steps: int = 36):
    angs = np.linspace(0.0, 2.0 * math.pi, steps, endpoint=False)
    ca, sa = math.cos(math.radians(angle_deg)), math.sin(math.radians(angle_deg))
    pts = []
    for a in angs:
        lx = rx * math.cos(a)
        ly = ry * math.sin(a)
        pts.append((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca))
    return pts


def poly_mask(pts) -> np.ndarray:
    m = np.zeros((SS, SS), dtype=np.uint8)
    cv2.fillPoly(m, [_S(pts, K)], 255, lineType=cv2.LINE_AA, shift=4)
    return m


def paint_layer(canvas: np.ndarray, fill, mask_u8: np.ndarray, opacity: float = 1.0):
    sub_m = mask_u8[DT_Y0:DT_Y1, :]
    a = ((sub_m.astype(np.float32) / 255.0) * opacity)[:, :, None]
    dst = canvas[DT_Y0:DT_Y1, :, :]
    if isinstance(fill, (tuple, list)):
        col = np.array(fill, dtype=np.float32)[None, None, :]
        dst[:] = dst * (1.0 - a) + col * a
    elif fill.shape[0] == SS:
        dst[:] = dst * (1.0 - a) + fill[DT_Y0:DT_Y1, :, :] * a
    else:
        dst[:] = dst * (1.0 - a) + fill * a


def modulate_layer(canvas: np.ndarray, factor: float, mask_u8: np.ndarray):
    sub_m = mask_u8[DT_Y0:DT_Y1, :]
    a = (sub_m.astype(np.float32) / 255.0)[:, :, None]
    dst = canvas[DT_Y0:DT_Y1, :, :]
    dst[:] = np.clip(dst * (1.0 - a + a * factor), 0.0, 255.0)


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
    m = np.zeros((SS, SS), dtype=np.uint8)
    px_w = max(1, int(round(width_design * K)))
    cv2.polylines(
        m,
        [_S(pts, K)],
        isClosed=closed,
        color=255,
        thickness=px_w,
        lineType=cv2.LINE_AA,
        shift=4,
    )
    if clip_mask is not None:
        m = np.minimum(m, clip_mask)
    paint_layer(canvas, color, m, opacity=opacity)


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
    m = np.zeros((SS, SS), dtype=np.uint8)
    px_w = max(1, int(round(width_design * K)))
    cv2.polylines(
        m,
        [_S(pts, K)],
        isClosed=closed,
        color=255,
        thickness=px_w,
        lineType=cv2.LINE_AA,
        shift=4,
    )
    if clip_mask is not None:
        m = np.minimum(m, clip_mask)
    modulate_layer(canvas, factor, m)


def emboss_groove(
    canvas: np.ndarray,
    pts,
    dark_factor: float,
    hi_factor: float,
    width_design: float,
    dy_hi: float = 1.3,
    closed: bool = False,
    clip_mask: np.ndarray | None = None,
):
    """Dual-tone machined groove: soft shadow crease + subtle lower-edge light catch."""
    hi_pts = [(x, y + dy_hi) for (x, y) in pts]
    modulate_stroke(canvas, hi_pts, hi_factor, max(1.0, width_design * 0.72), closed=closed, clip_mask=clip_mask)
    modulate_stroke(canvas, pts, dark_factor, width_design, closed=closed, clip_mask=clip_mask)


def matte_band_mult(y_top: float, y_bot: float, top_gain: float = 1.09, bot_dark: float = 0.78) -> np.ndarray:
    """Confident matte vertical lighting gradient with broad upper lift and grounded lower roll-off."""
    ys = np.arange(DT_Y0, DT_Y1, dtype=np.float32) / K
    t = np.clip((ys - y_top) / max(1.0, y_bot - y_top), 0.0, 1.0)
    upper_lift = (top_gain - 1.0) * np.exp(-0.5 * ((t - 0.20) / 0.34) ** 2)
    lower_roll = (1.0 - bot_dark) * (np.clip((t - 0.50) / 0.50, 0.0, 1.0) ** 1.18)
    top_soft = 0.025 * (1.0 - np.clip(t / 0.08, 0.0, 1.0))
    mult = 1.0 + upper_lift - lower_roll - top_soft
    return mult[:, None, None]


def horizontal_slant_mult(x_left: float, x_right: float, left_dark: float = 0.85, right_gain: float = 1.06) -> np.ndarray:
    """Subtle horizontal wrap shading for cylindrical/slanted grips."""
    xs = np.arange(SS, dtype=np.float32) / K
    t = np.clip((xs - x_left) / max(1.0, x_right - x_left), 0.0, 1.0)
    mult = left_dark + (right_gain - left_dark) * (t ** 0.85)
    return mult[None, :, None]


def make_subtle_grain(seed: int = 202612, strength: float = 1.6) -> np.ndarray:
    rng = np.random.default_rng(seed)
    small = rng.normal(0.0, strength, size=(512, 512)).astype(np.float32)
    small = np.clip(small, -strength * 2.2, strength * 2.2)
    up = cv2.resize(small, (SS, SS), interpolation=cv2.INTER_LINEAR)
    return up[DT_Y0:DT_Y1, :, None]


def make_digital_camo_band(palette, x0: float, x1: float, y0: float, y1: float, seed: int = 202699) -> np.ndarray:
    """Deterministic woodland-olive digital camo generated in design space."""
    rng = np.random.default_rng(seed)
    h = DT_Y1 - DT_Y0
    band = np.zeros((h, SS, 3), dtype=np.float32)
    band[:, :, :] = np.array(palette[0], dtype=np.float32)

    tiers = [
        (28, 11, [1, 2, 3, 1, 2, 4], 44),
        (15, 6, [1, 2, 3, 4, 0, 2], 62),
        (9, 4, [2, 3, 4, 0, 1], 56),
    ]
    for bw, bh, choices, count in tiers:
        for _ in range(count):
            cx = float(rng.integers(int(x0) - 8, int(x1) + 8))
            cy = float(rng.integers(int(y0) - 6, int(y1) + 6))
            gx = round(cx / 4.0) * 4.0
            gy = round(cy / 3.0) * 3.0
            w = round((bw * (0.75 + 0.55 * float(rng.random()))) / 4.0) * 4.0
            h_d = round((bh * (0.75 + 0.50 * float(rng.random()))) / 3.0) * 3.0
            col = palette[int(choices[int(rng.integers(0, len(choices)))])]
            ix0 = max(0, int(round(gx * K)))
            iy0 = max(0, int(round(gy * K)) - DT_Y0)
            ix1 = min(SS, int(round((gx + w) * K)))
            iy1 = min(h, int(round((gy + h_d) * K)) - DT_Y0)
            if ix1 > ix0 and iy1 > iy0:
                band[iy0:iy1, ix0:ix1, :] = col
    return band


# ---------------------------------------------------------------------------
# Color Palettes (Matte Hard-Surface, Confident Bevel Contrast)
# ---------------------------------------------------------------------------


def get_palette(variant: str) -> dict:
    if variant == "sand_show":
        return {
            "use_camo": False,
            "body_base": (212, 200, 177),       # Warm matte airshow cream-sand
            "body_hi_gain": 1.07,
            "body_bot_dark": 0.80,
            "accent_base": (169, 134, 90),      # Rich warm coyote ochre-tan panels
            "barrel_base": (184, 173, 152),
            "rubber_dark": (44, 46, 51),
            "rubber_mid": (58, 61, 67),
            "mag_body": (48, 51, 56),
            "mag_rib": (32, 34, 38),
            "mag_rib_hi": (92, 96, 103),
            "mag_panel": (62, 66, 72),
            "trigger_col": (42, 44, 49),
            "recess_dark": (28, 30, 34),        # Deeper cavity recess
            "bolt_metal": (88, 92, 98),
            "bolt_hi": (124, 128, 134),
            "seam_factor": 0.77,
            "seam_hi": 1.07,
            "groov_factor": 0.69,
            "chamfer_up": 1.11,
            "chamfer_ridge": 1.14,
            "chamfer_dn": 0.77,
            "ao_factor": 0.79,
        }
    elif variant == "tactical_black":
        # Luminous cool/warm layered matte gunmetal (rich depth, zero black crush!)
        return {
            "use_camo": False,
            "body_base": (78, 84, 92),          # Luminous cool matte gunmetal grey
            "body_hi_gain": 1.12,
            "body_bot_dark": 0.78,
            "accent_base": (116, 121, 127),     # Crisp warm-neutral titanium-slate panels
            "barrel_base": (66, 71, 78),
            "rubber_dark": (40, 42, 46),
            "rubber_mid": (56, 60, 66),
            "mag_body": (48, 52, 58),
            "mag_rib": (32, 34, 38),
            "mag_rib_hi": (90, 95, 102),
            "mag_panel": (62, 66, 73),
            "trigger_col": (39, 41, 46),
            "recess_dark": (22, 24, 28),
            "bolt_metal": (98, 104, 112),
            "bolt_hi": (138, 144, 152),
            "seam_factor": 0.76,
            "seam_hi": 1.10,
            "groov_factor": 0.68,
            "chamfer_up": 1.15,
            "chamfer_ridge": 1.19,
            "chamfer_dn": 0.76,
            "ao_factor": 0.78,
        }
    elif variant == "field_camo":
        return {
            "use_camo": True,
            "camo_palette": [
                (92, 103, 76),   # Base matte olive-drab
                (67, 78, 55),    # Deep forest green
                (122, 126, 94),  # Sage khaki-olive
                (142, 128, 96),  # Dry earth tan
                (52, 59, 45),    # Dark shadow pine
            ],
            "body_base": (92, 103, 76),
            "body_hi_gain": 1.10,
            "body_bot_dark": 0.78,
            "accent_base": (73, 84, 59),        # Cohesive matte ranger-green armor inlays
            "barrel_base": (64, 69, 62),
            "rubber_dark": (41, 43, 46),
            "rubber_mid": (55, 58, 62),
            "mag_body": (47, 50, 54),
            "mag_rib": (32, 34, 38),
            "mag_rib_hi": (88, 92, 97),
            "mag_panel": (59, 63, 68),
            "trigger_col": (39, 41, 45),
            "recess_dark": (24, 26, 28),
            "bolt_metal": (88, 92, 92),
            "bolt_hi": (124, 128, 126),
            "seam_factor": 0.76,
            "seam_hi": 1.09,
            "groov_factor": 0.68,
            "chamfer_up": 1.13,
            "chamfer_ridge": 1.17,
            "chamfer_dn": 0.76,
            "ao_factor": 0.78,
        }
    else:
        raise ValueError(f"Unknown variant: {variant}")


# ---------------------------------------------------------------------------
# Core Procedural Weapon Builder (v4: Sculpted Volume + Precision Grip Heel)
# ---------------------------------------------------------------------------


def build_smart_rifle(variant: str) -> Image.Image:
    p = get_palette(variant)
    canvas = np.zeros((SS, SS, 3), dtype=np.float32)

    # -----------------------------------------------------------------------
    # 1. Master 90-Degree Orthographic Silhouette (x: 24..490, y: 169..342)
    #    Target sleek bullpup ratio ~2.58:1 (harmonious with Astra v2 & LingxingBR)
    # -----------------------------------------------------------------------

    # 1a. Molded rubber buttpad (rear left, solid sculpted edge)
    buttpad_pts = rounded_poly(
        [(24, 214), (36, 210), (36, 292), (27, 292), (24, 284)],
        [2.5, 1.0, 1.0, 2.0, 2.5],
    )

    # 1b. Main monolithic bullpup chassis (long sleek upper receiver + extended octagonal handguard)
    chassis_pts = rounded_poly(
        [
            (35, 210),   # top-rear stock
            (158, 210),  # cheek rest front junction
            (168, 214),  # optic rear seat
            (318, 214),  # optic front seat
            (395, 216),  # long sleek handguard top-front corner
            (407, 224),  # clean 90-deg orthographic upper front bevel
            (407, 246),  # clean 90-deg orthographic lower front face
            (392, 256),  # bottom handguard front chamfer
            (294, 256),  # front trigger-guard junction
            (243, 256),  # pistol grip front-top
            (212, 256),  # pistol grip rear-top (smooth tiger's mouth)
            (166, 257),  # airy spacing to magwell front-top
            (161, 298),  # magwell front-bottom lip
            (102, 290),  # magwell rear-bottom lip
            (92, 292),   # stock lower-rear step
            (35, 292),   # bottom-rear stock
        ],
        [2.0, 1.5, 1.0, 1.0, 2.0, 1.8, 1.8, 2.5, 1.5, 1.5, 2.5, 2.5, 2.5, 2.5, 2.0, 2.0],
    )

    # 1c. Raised top cheek rest / saddle (accent color, thicker sculpted lip)
    cheek_rest_pts = rounded_poly(
        [(41, 204), (150, 204), (160, 210), (160, 215), (39, 215), (39, 208)],
        [2.0, 2.0, 1.5, 1.0, 1.0, 1.8],
    )

    # 1d. Strict 90-Degree Orthographic Smart Fire-Control Optic (low, long, armored hood)
    optic_body_pts = rounded_poly(
        [
            (164, 215),  # rear bottom
            (177, 178),  # rear top slant
            (188, 174),  # top-rear bevel
            (296, 174),  # long sleek roof
            (319, 180),  # front upper armored hood overhang
            (313, 211),  # recessed angled front hood bottom
            (304, 217),  # front-bottom seat
            (166, 217),  # rear-bottom seat
        ],
        [1.5, 2.5, 2.0, 2.0, 2.0, 1.8, 1.5, 1.5],
    )

    # 1e. Top curved black control pad/button on optic roof
    optic_btn_pts = rounded_poly(
        [(228, 175), (236, 169), (272, 169), (281, 175)],
        [1.2, 3.0, 3.0, 1.2],
    )

    # 1f. PRECISION-REFINED Angled Bullpup Pistol Grip (v4!)
    #     Clean ergonomic tiger's-mouth curve at top-rear, crisp straight angled front/back straps,
    #     and a flat, level-aligned industrial grip floorplate heel (zero awkward lumpy bottom!).
    grip_pts = rounded_poly(
        [
            (207, 255),  # smooth upper-rear tiger's-mouth root
            (243, 255),  # crisp top-front root
            (238, 286),  # flush trigger-guard junction on front strap
            (224, 323),  # crisp front-bottom heel toe
            (220, 326),  # beveled front floorplate lip
            (190, 323),  # clean, level-harmonious rear floorplate lip
            (188, 319),  # crisp rear heel corner
            (208, 270),  # ergonomic backstrap sweeping smoothly into tiger's mouth
        ],
        [3.5, 1.5, 1.5, 1.6, 1.5, 1.5, 1.6, 5.0],
    )

    # 1g. Sleek Angular Trigger Guard (ONE clean open U-shaped transparent cutout)
    guard_outer_pts = rounded_poly(
        [
            (236, 254),
            (296, 254),
            (286, 288),
            (232, 288),
        ],
        [1.5, 1.5, 3.5, 2.5],
    )
    guard_hole_pts = rounded_poly(
        [
            (244, 259),
            (285, 259),
            (278, 280),
            (239, 280),
        ],
        [1.8, 1.8, 2.5, 2.0],
    )

    # Slender curved black trigger blade inside guard (clean vertical clearance)
    trigger_pts = [
        (250, 257),
        (257, 257),
        (256, 265),
        (260, 272),
        (254, 274),
        (249, 266),
    ]

    # 1h. Rear Angled Black Magazine (sleek height, 4 crisp horizontal front ribs + solid floorplate)
    mag_pts = rounded_poly(
        [
            (108, 288),  # rear-top inside magwell
            (156, 295),  # front-top inside magwell
            (162, 333),  # front-bottom
            (164, 338),  # front baseplate flare
            (114, 343),  # rear baseplate corner
            (112, 337),  # rear-bottom
        ],
        [1.0, 1.0, 1.5, 1.8, 2.0, 1.5],
    )

    # 1i. Clean Orthographic Exposed Short Barrel & Multi-Faceted Muzzle Brake
    barrel_pts = [(405, 229), (433, 229), (433, 241), (405, 241)]
    muzzle_pts = rounded_poly(
        [
            (427, 227),  # rear collar top
            (437, 221),  # upper shoulder
            (482, 221),  # sleek elongated top flat
            (490, 227),  # beveled front nose upper
            (490, 243),  # beveled front nose lower
            (482, 249),  # sleek elongated bottom flat
            (437, 249),  # lower shoulder
            (427, 243),  # rear collar bottom
        ],
        [1.4, 1.8, 1.8, 1.5, 1.5, 1.8, 1.8, 1.4],
    )

    # Build master solid masks
    m_buttpad = poly_mask(buttpad_pts)
    m_chassis = poly_mask(chassis_pts)
    m_cheek = poly_mask(cheek_rest_pts)
    m_optic = poly_mask(optic_body_pts)
    m_optic_btn = poly_mask(optic_btn_pts)
    m_grip = poly_mask(grip_pts)
    m_guard_outer = poly_mask(guard_outer_pts)
    m_guard_hole = poly_mask(guard_hole_pts)
    m_guard = cv2.subtract(m_guard_outer, m_guard_hole)
    m_trigger = poly_mask(trigger_pts)
    m_mag = poly_mask(mag_pts)
    m_barrel = poly_mask(barrel_pts)
    m_muzzle = poly_mask(muzzle_pts)

    main_sil = np.maximum.reduce(
        [
            m_buttpad,
            m_chassis,
            m_cheek,
            m_optic,
            m_optic_btn,
            m_grip,
            m_guard,
            m_mag,
            m_barrel,
            m_muzzle,
        ]
    )
    main_sil = cv2.subtract(main_sil, m_guard_hole)
    sil_mask = np.maximum(main_sil, m_trigger)

    # -----------------------------------------------------------------------
    # 2. Same-Layer Albedo Construction (Chassis + Accents + Optional Camo)
    # -----------------------------------------------------------------------
    h_band = DT_Y1 - DT_Y0
    if p["use_camo"]:
        body_albedo = make_digital_camo_band(p["camo_palette"], 30, 492, 168, 332, seed=202699)
    else:
        body_albedo = np.zeros((h_band, SS, 3), dtype=np.float32)
        body_albedo[:, :, :] = np.array(p["body_base"], dtype=np.float32)

    accent_albedo = np.zeros((h_band, SS, 3), dtype=np.float32)
    accent_albedo[:, :, :] = np.array(p["accent_base"], dtype=np.float32)

    base_body_mask = np.maximum.reduce([m_chassis, m_guard, m_grip, m_optic, m_muzzle])
    base_body_mask = cv2.subtract(base_body_mask, m_guard_hole)
    paint_layer(canvas, body_albedo, base_body_mask)

    # Exposed horizontal barrel shaded with sculpted cylindrical roll-off
    barrel_albedo = np.zeros((h_band, SS, 3), dtype=np.float32)
    barrel_albedo[:, :, :] = np.array(p["barrel_base"], dtype=np.float32)
    barrel_shaded = np.clip(barrel_albedo * matte_band_mult(229, 241, 1.15, 0.72), 0, 255)
    paint_layer(canvas, barrel_shaded, cv2.subtract(m_barrel, m_chassis))

    # --- Secondary Two-Tone Accent Panels (baked BEFORE unified 3-plane lighting!) ---

    # 2a. Top cheek rest
    paint_layer(canvas, accent_albedo, m_cheek)

    # 2b. Optic side stepped armor panel
    optic_accent_pts = rounded_poly(
        [
            (176, 215),
            (180, 192),
            (196, 185),
            (262, 185),
            (271, 195),
            (273, 215),
        ],
        [1.5, 1.8, 1.8, 1.8, 1.8, 1.5],
    )
    paint_layer(canvas, accent_albedo, np.minimum(poly_mask(optic_accent_pts), m_optic))

    # 2c. Ejection / cheek housing front L-shaped accent trim
    eject_frame_pts = rounded_poly(
        [
            (94, 221),
            (152, 221),
            (159, 232),
            (152, 245),
            (94, 245),
        ],
        [1.8, 1.8, 1.5, 1.8, 1.8],
    )
    eject_inner_pts = rounded_poly(
        [(98, 223), (146, 223), (146, 242), (98, 242)],
        [1.8, 1.8, 1.8, 1.8],
    )
    m_eject_trim = cv2.subtract(poly_mask(eject_frame_pts), poly_mask(eject_inner_pts))
    paint_layer(canvas, accent_albedo, np.minimum(m_eject_trim, m_chassis))

    # 2d. Rear stock recessed rectangular frame accent
    rear_box_outer = rrect_pts(58, 223, 86, 242, 1.8)
    rear_box_inner = rrect_pts(62, 226, 82, 239, 1.4)
    m_rear_box_trim = cv2.subtract(poly_mask(rear_box_outer), poly_mask(rear_box_inner))
    paint_layer(canvas, accent_albedo, np.minimum(m_rear_box_trim, m_chassis), opacity=0.80)

    # 2e. Iconic 3 Geometric Angled Accent Panels on the Bullpup Magwell
    mag_patch_1 = rounded_poly([(105, 253), (125, 253), (125, 281), (105, 272)], 1.4)
    mag_patch_2 = rounded_poly([(130, 265), (143, 282), (143, 293), (130, 291)], 1.4)
    mag_patch_3 = rounded_poly([(147, 256), (159, 256), (156, 290), (147, 286)], 1.4)
    for mp in (mag_patch_1, mag_patch_2, mag_patch_3):
        paint_layer(canvas, accent_albedo, np.minimum(poly_mask(mp), m_chassis))

    # 2f. Extended Handguard 3 Segmented Side Accent Inlays + Lower-Front Angled Bumper
    hg_inlay_1 = rounded_poly([(292, 232), (318, 232), (314, 239), (292, 239)], 1.4)
    hg_inlay_2 = rounded_poly([(326, 232), (355, 232), (355, 239), (326, 239)], 1.4)
    hg_inlay_3 = rounded_poly([(363, 232), (387, 232), (387, 239), (363, 239)], 1.4)
    for hi in (hg_inlay_1, hg_inlay_2, hg_inlay_3):
        paint_layer(canvas, accent_albedo, np.minimum(poly_mask(hi), m_chassis))

    hg_bumper_pts = rounded_poly(
        [(312, 248), (394, 248), (389, 256), (320, 256)],
        [1.8, 1.8, 1.8, 1.8],
    )
    paint_layer(canvas, accent_albedo, np.minimum(poly_mask(hg_bumper_pts), m_chassis))

    # 2g. Precision-Aligned Two-Tone Pistol Grip Panels (cleanly following front/back straps!)
    grip_top_accent = rounded_poly(
        [(211, 257), (242, 257), (239, 272), (208, 272)],
        1.5,
    )
    grip_bot_accent = rounded_poly(
        [(205, 283), (235, 283), (223, 315), (194, 313)],
        1.6,
    )
    paint_layer(canvas, accent_albedo, np.minimum(poly_mask(grip_top_accent), m_grip))
    paint_layer(canvas, accent_albedo, np.minimum(poly_mask(grip_bot_accent), m_grip))

    # 2h. Muzzle Brake Upper Chamfer Accent Panel
    muzzle_accent_pts = rounded_poly(
        [(444, 222), (480, 222), (476, 231), (446, 231)],
        1.2,
    )
    paint_layer(canvas, accent_albedo, np.minimum(poly_mask(muzzle_accent_pts), m_muzzle))

    # -----------------------------------------------------------------------
    # 3. Sculpted 3-Plane Hard-Surface Matte Lighting & Contact AO Pass (v4!)
    # -----------------------------------------------------------------------

    # 3a. Chassis + cheek + guard base diffuse roll-off
    m_main_body = np.maximum.reduce([m_chassis, m_cheek, m_guard])
    m_main_body = cv2.subtract(m_main_body, m_guard_hole)
    body_mult = matte_band_mult(206, 297, top_gain=p["body_hi_gain"], bot_dark=p["body_bot_dark"])
    a_body = (m_main_body[DT_Y0:DT_Y1, :].astype(np.float32) / 255.0)[:, :, None]
    canvas[DT_Y0:DT_Y1, :, :] = np.clip(
        canvas[DT_Y0:DT_Y1, :, :] * (1.0 - a_body + a_body * body_mult), 0.0, 255.0
    )

    # Confident upper 45-deg chamfer plane along receiver & octagonal handguard
    top_chamfer = [(38, 210), (395, 216), (405, 225), (38, 221)]
    modulate_layer(canvas, p["chamfer_up"], np.minimum(poly_mask(top_chamfer), m_chassis))
    # Crisp soft matte ridge highlight along the upper chamfer crease (gives true machined thickness!)
    modulate_stroke(
        canvas,
        [(40, 221), (164, 221), (397, 225)],
        p["chamfer_ridge"],
        1.5,
        closed=False,
        clip_mask=m_chassis,
    )

    # Confident lower 45-deg undercut shadow along handguard & receiver underside
    bot_chamfer = [(164, 247), (405, 245), (392, 256), (164, 257)]
    modulate_layer(canvas, p["chamfer_dn"], np.minimum(poly_mask(bot_chamfer), m_chassis))
    # Rear stock lower chamfer shadow bevel
    rear_bot_chamfer = [(36, 283), (102, 283), (161, 291), (161, 298), (102, 290), (36, 292)]
    modulate_layer(canvas, p["chamfer_dn"], np.minimum(poly_mask(rear_bot_chamfer), m_chassis))

    # Sculpted 3-facet orthographic handguard front nose bevel
    hg_front_cap = [(395, 216), (407, 224), (407, 246), (392, 256), (398, 245), (398, 225)]
    modulate_layer(canvas, 0.82, np.minimum(poly_mask(hg_front_cap), m_chassis))
    # Top cheek rest sculpted upper bevel catchlight
    modulate_layer(
        canvas,
        p["chamfer_up"],
        np.minimum(poly_mask([(41, 204), (150, 204), (156, 209), (41, 209)]), m_cheek),
    )

    # Trigger guard underside thickness bevel (grounded bottom bar)
    guard_bot_bevel = [(234, 282), (288, 282), (286, 288), (232, 288)]
    modulate_layer(canvas, p["chamfer_dn"], np.minimum(poly_mask(guard_bot_bevel), m_guard))
    # Trigger guard top inner lip subtle catchlight
    modulate_stroke(canvas, [(244, 280.5), (278, 280.5)], p["seam_hi"], 1.3, closed=False, clip_mask=m_guard)

    # 3b. Optic housing 3-plane sculpted lighting (bright roof chamfer, neutral side, grounded base)
    optic_mult = matte_band_mult(174, 217, top_gain=p["body_hi_gain"] + 0.03, bot_dark=p["body_bot_dark"])
    a_opt = (m_optic[DT_Y0:DT_Y1, :].astype(np.float32) / 255.0)[:, :, None]
    canvas[DT_Y0:DT_Y1, :, :] = np.clip(
        canvas[DT_Y0:DT_Y1, :, :] * (1.0 - a_opt + a_opt * optic_mult), 0.0, 255.0
    )
    # Bright upper roof chamfer + ridge catchlight on optic
    modulate_layer(
        canvas,
        p["chamfer_up"],
        np.minimum(poly_mask([(184, 174), (298, 174), (316, 182), (178, 182)]), m_optic),
    )
    modulate_stroke(
        canvas,
        [(179, 182.5), (313, 182.5)],
        p["chamfer_ridge"],
        1.4,
        closed=False,
        clip_mask=m_optic,
    )
    # Grounded lower skirt shadow on optic
    modulate_layer(
        canvas,
        0.84,
        np.minimum(poly_mask([(165, 209), (311, 209), (306, 217), (165, 217)]), m_optic),
    )
    # Contact AO cast shadow directly beneath optic onto upper receiver
    optic_ao = [(164, 214), (312, 214), (310, 219), (164, 219)]
    modulate_layer(canvas, p["ao_factor"], np.minimum(poly_mask(optic_ao), m_chassis))

    # 3c. Sculpted 3D Pistol Grip Lighting + Clean Industrial Baseplate Heel (v4!)
    grip_mult_v = matte_band_mult(255, 326, top_gain=1.05, bot_dark=0.82)
    grip_mult_h = horizontal_slant_mult(190, 242, left_dark=0.84, right_gain=1.07)
    a_grp = (m_grip[DT_Y0:DT_Y1, :].astype(np.float32) / 255.0)[:, :, None]
    canvas[DT_Y0:DT_Y1, :, :] = np.clip(
        canvas[DT_Y0:DT_Y1, :, :] * (1.0 - a_grp + a_grp * (grip_mult_v * grip_mult_h)),
        0.0,
        255.0,
    )
    # Subtle ergonomic front-strap chamfer catchlight & rear-strap shadow roll
    modulate_stroke(
        canvas,
        [(237, 287), (223, 319)],
        p["chamfer_ridge"],
        1.8,
        closed=False,
        clip_mask=m_grip,
    )
    # Clean industrial polymer grip baseplate / floorplate cap at heel (y ~ 318..326)
    grip_heel_cap = [(188, 318), (225, 321), (221, 326), (189, 323)]
    modulate_layer(canvas, 0.76, np.minimum(poly_mask(grip_heel_cap), m_grip))
    emboss_groove(
        canvas,
        [(189, 317.5), (224, 320.5)],
        dark_factor=0.72,
        hi_factor=1.09,
        width_design=1.5,
        dy_hi=-1.3,
        closed=False,
        clip_mask=m_grip,
    )
    # Soft panel relief around the two-tone grip side panels
    emboss_groove(
        canvas,
        [(205, 283), (235, 283)],
        dark_factor=p["seam_factor"],
        hi_factor=p["seam_hi"],
        width_design=1.3,
        dy_hi=1.2,
        closed=False,
        clip_mask=m_grip,
    )
    emboss_groove(
        canvas,
        [(194, 313), (223, 315)],
        dark_factor=p["seam_factor"],
        hi_factor=p["seam_hi"],
        width_design=1.3,
        dy_hi=-1.2,
        closed=False,
        clip_mask=m_grip,
    )

    # 3d. Sculpted 3-Plane Multi-Faceted Muzzle Brake Lighting
    mz_mult = matte_band_mult(221, 249, top_gain=1.10, bot_dark=0.76)
    a_mz = (m_muzzle[DT_Y0:DT_Y1, :].astype(np.float32) / 255.0)[:, :, None]
    canvas[DT_Y0:DT_Y1, :, :] = np.clip(
        canvas[DT_Y0:DT_Y1, :, :] * (1.0 - a_mz + a_mz * mz_mult), 0.0, 255.0
    )
    # Bright upper 45-deg chamfer + ridge highlight on muzzle brake
    modulate_layer(
        canvas,
        p["chamfer_up"],
        np.minimum(poly_mask([(437, 221), (482, 221), (488, 229), (437, 229)]), m_muzzle),
    )
    modulate_stroke(canvas, [(438, 229.5), (487, 229.5)], p["chamfer_ridge"], 1.3, closed=False, clip_mask=m_muzzle)
    # Deep lower 45-deg chamfer shadow on muzzle brake
    modulate_layer(
        canvas,
        p["chamfer_dn"],
        np.minimum(poly_mask([(437, 241), (489, 241), (482, 249), (437, 249)]), m_muzzle),
    )
    # Subtle beveled front nose facet
    modulate_layer(
        canvas,
        0.86,
        np.minimum(poly_mask([(482, 221), (490, 227), (490, 243), (482, 249)]), m_muzzle),
    )

    # -----------------------------------------------------------------------
    # 4. Black Polymer / Rubber Components (Buttpad, Magazine, Trigger, Optic Pad)
    # -----------------------------------------------------------------------

    # 4a. Molded Rubber Buttpad with vertical bevel & subtle rear tread texture
    pad_band = np.zeros((h_band, SS, 3), dtype=np.float32)
    pad_band[:, :, :] = np.array(p["rubber_dark"], dtype=np.float32)
    pad_band = np.clip(pad_band * matte_band_mult(210, 292, 1.18, 0.78), 0, 255)
    paint_layer(canvas, pad_band, m_buttpad)
    modulate_stroke(canvas, [(32, 216), (32, 286)], 0.76, 1.5, closed=False, clip_mask=m_buttpad)
    modulate_stroke(canvas, [(33.5, 216), (33.5, 286)], 1.14, 1.1, closed=False, clip_mask=m_buttpad)

    # 4b. Top Optic Curved Black Control Pad (with soft top bevel)
    btn_band = np.zeros((h_band, SS, 3), dtype=np.float32)
    btn_band[:, :, :] = np.array(p["rubber_mid"], dtype=np.float32)
    btn_band = np.clip(btn_band * matte_band_mult(169, 176, 1.18, 0.76), 0, 255)
    paint_layer(canvas, btn_band, m_optic_btn)

    # 4c. Rear Angled Black Magazine (contact AO + sculpted 4 horizontal ribs + beveled floorplate)
    mag_band = np.zeros((h_band, SS, 3), dtype=np.float32)
    mag_band[:, :, :] = np.array(p["mag_body"], dtype=np.float32)
    mag_band = np.clip(mag_band * matte_band_mult(288, 343, 1.16, 0.78), 0, 255)
    paint_layer(canvas, mag_band, m_mag)

    # Contact AO shadow where magazine exits the magwell lip
    mag_ao = [(108, 288), (157, 295), (158, 303), (109, 296)]
    modulate_layer(canvas, 0.76, np.minimum(poly_mask(mag_ao), m_mag))

    mag_rear_panel = rounded_poly([(114, 297), (136, 299), (140, 333), (118, 335)], 1.4)
    paint_layer(canvas, p["mag_panel"], np.minimum(poly_mask(mag_rear_panel), m_mag), opacity=0.90)
    emboss_groove(canvas, [(139, 298), (143, 334)], 0.68, 1.12, 1.8, dy_hi=0.0, closed=False, clip_mask=m_mag)

    for i in range(4):
        ry = 309.5 + i * 5.8
        rx0 = 144.5 + i * 0.6
        rx1 = 159.8 + i * 0.6
        rib_pts = [(rx0, ry), (rx1, ry - 0.5), (rx1 + 0.3, ry + 2.5), (rx0 + 0.3, ry + 3.0)]
        paint_layer(canvas, p["mag_rib"], np.minimum(poly_mask(rib_pts), m_mag))
        stroke_poly(
            canvas,
            [(rx0 + 0.4, ry - 0.5), (rx1 - 0.4, ry - 0.9)],
            p["mag_rib_hi"],
            1.1,
            closed=False,
            clip_mask=m_mag,
            opacity=0.85,
        )
    # Beveled solid magazine floorplate
    emboss_groove(canvas, [(113, 336), (162, 331)], 0.64, 1.14, 1.8, dy_hi=1.3, closed=False, clip_mask=m_mag)

    # 4d. Curved Black Trigger Blade
    paint_layer(canvas, p["trigger_col"], m_trigger)
    stroke_poly(
        canvas,
        [(254, 259), (253, 265), (257, 271)],
        (84, 88, 95),
        1.1,
        closed=False,
        clip_mask=m_trigger,
        opacity=0.75,
    )

    # -----------------------------------------------------------------------
    # 5. Strict 90-Degree Orthographic Smart Optic Armored Hood & Blue AR Glint
    # -----------------------------------------------------------------------
    lens_bezel_pts = [
        (308.0, 182.5),
        (316.5, 183.0),
        (313.0, 209.5),
        (305.0, 209.5),
    ]
    lens_slit_pts = [
        (310.0, 184.6),
        (315.6, 185.0),
        (312.4, 207.6),
        (307.2, 207.6),
    ]
    m_lens_bezel = np.minimum(poly_mask(lens_bezel_pts), m_optic)
    m_lens_slit = np.minimum(poly_mask(lens_slit_pts), m_optic)

    paint_layer(canvas, p["recess_dark"], m_lens_bezel)

    ys_l = np.arange(DT_Y0, DT_Y1, dtype=np.float32) / K
    t_l = np.clip((ys_l - 184.6) / (207.6 - 184.6), 0.0, 1.0)
    deep_navy = np.array([15.0, 56.0, 148.0], dtype=np.float32)
    rich_cobalt = np.array([38.0, 142.0, 240.0], dtype=np.float32)
    cool_glint = np.array([134.0, 212.0, 255.0], dtype=np.float32)

    glint_w = np.exp(-0.5 * ((t_l - 0.34) / 0.22) ** 2)
    slit_rgb = deep_navy[None, :] * (1.0 - t_l[:, None]) + rich_cobalt[None, :] * t_l[:, None]
    slit_rgb = slit_rgb * (1.0 - 0.56 * glint_w[:, None]) + cool_glint[None, :] * (0.56 * glint_w[:, None])
    paint_layer(canvas, np.clip(slit_rgb[:, None, :], 0, 255), m_lens_slit)

    # Machined metallic visor bezel crease framing the recessed blue edge
    emboss_groove(
        canvas,
        [(307.2, 182.5), (304.4, 209.5)],
        dark_factor=0.68,
        hi_factor=1.10,
        width_design=1.5,
        dy_hi=0.0,
        closed=False,
        clip_mask=m_optic,
    )

    # -----------------------------------------------------------------------
    # 6. Deep Machined Cavities & Embossed Structural Seams (Zero Black Lines!)
    # -----------------------------------------------------------------------
    sf = p["seam_factor"]
    sh = p["seam_hi"]
    gf = p["groov_factor"]

    # 6a. Ejection Port with REAL Cavity Depth & Machined Bolt Carrier!
    eject_port_pts = rrect_pts(101, 225, 142, 239, 3.0)
    m_eject_port = poly_mask(eject_port_pts)
    # Outer beveled rim around ejection port (lower sill catches light, upper brow casts shadow)
    modulate_stroke(canvas, [(102, 240.0), (141, 240.0)], p["chamfer_ridge"], 1.5, closed=False, clip_mask=m_chassis)
    modulate_stroke(canvas, [(102, 224.2), (141, 224.2)], 0.72, 1.5, closed=False, clip_mask=m_chassis)
    # Deep dark inner cavity
    paint_layer(canvas, p["recess_dark"], m_eject_port)
    # Machined metallic bolt carrier sitting recessed inside cavity
    bolt_pts = rrect_pts(105, 228.5, 139, 237.5, 1.4)
    m_bolt = np.minimum(poly_mask(bolt_pts), m_eject_port)
    bolt_band = np.zeros((h_band, SS, 3), dtype=np.float32)
    bolt_band[:, :, :] = np.array(p["bolt_metal"], dtype=np.float32)
    bolt_band = np.clip(bolt_band * matte_band_mult(228.5, 237.5, 1.18, 0.72), 0, 255)
    paint_layer(canvas, bolt_band, m_bolt)
    # Crisp upper bevel catchlight & extractor step on bolt carrier
    stroke_poly(canvas, [(107, 230.0), (137, 230.0)], p["bolt_hi"], 1.1, closed=False, clip_mask=m_bolt, opacity=0.70)
    modulate_stroke(canvas, [(126, 228.5), (126, 237.5)], 0.68, 1.6, closed=False, clip_mask=m_bolt)
    # Upper lip cast shadow inside ejection cavity
    paint_layer(canvas, (18, 20, 24), np.minimum(poly_mask([(101, 225), (142, 225), (142, 228.2), (101, 228.2)]), m_eject_port), opacity=0.65)

    # Raised embossed outline around the ejection housing block (01 & 02!)
    emboss_groove(
        canvas,
        [(94, 221), (152, 221), (159, 232), (152, 245), (94, 245)],
        dark_factor=sf,
        hi_factor=sh,
        width_design=1.5,
        dy_hi=1.2,
        closed=False,
        clip_mask=m_chassis,
    )

    # 6b. Rear stock QD socket, dark latch button, & embossed structural relief
    qd_pts = ellipse_pts(47.0, 232.0, 2.7, 2.7, steps=24)
    paint_layer(canvas, p["recess_dark"], poly_mask(qd_pts))
    modulate_stroke(canvas, qd_pts, 1.12, 1.0, closed=True, clip_mask=m_chassis)
    emboss_groove(canvas, [(50, 232), (58, 232)], sf, sh, 1.5, dy_hi=1.2, closed=False, clip_mask=m_chassis)

    rear_btn_pts = rrect_pts(49, 261, 68, 271, 1.8)
    paint_layer(canvas, p["rubber_dark"], poly_mask(rear_btn_pts))
    stroke_poly(canvas, [(51, 262.3), (66, 262.3)], (78, 82, 88), 1.0, closed=False, clip_mask=poly_mask(rear_btn_pts), opacity=0.65)
    modulate_stroke(canvas, [(50, 272.2), (67, 272.2)], sh, 1.2, closed=False, clip_mask=m_chassis)

    emboss_groove(
        canvas,
        [(49, 249), (75, 249), (83, 257), (75, 265)],
        sf,
        sh,
        1.6,
        dy_hi=1.3,
        closed=False,
        clip_mask=m_chassis,
    )
    emboss_groove(
        canvas,
        [(44, 278), (85, 278), (89, 285)],
        sf,
        sh,
        1.5,
        dy_hi=1.2,
        closed=False,
        clip_mask=m_chassis,
    )

    # 6c. Signature Stepped Horizontal Receiver Seam (machined dual-tone embossed groove!)
    emboss_groove(
        canvas,
        [(159, 232), (206, 232), (218, 223), (314, 223)],
        dark_factor=sf,
        hi_factor=sh,
        width_design=1.8,
        dy_hi=1.3,
        closed=False,
        clip_mask=m_chassis,
    )
    emboss_groove(
        canvas,
        [(159, 245), (288, 245), (298, 252)],
        dark_factor=sf,
        hi_factor=sh,
        width_design=1.6,
        dy_hi=1.2,
        closed=False,
        clip_mask=m_chassis,
    )
    modulate_stroke(canvas, [(96, 247), (96, 290)], sf, 1.6, closed=False, clip_mask=m_chassis)

    # 6d. Optic housing embossed armor plate seam & recessed functional slots
    modulate_stroke(canvas, [(166, 214), (308, 214)], gf, 2.1, closed=False, clip_mask=sil_mask)
    emboss_groove(
        canvas,
        [(176, 214), (180, 192), (196, 185), (262, 185), (271, 195), (273, 214)],
        dark_factor=sf,
        hi_factor=sh,
        width_design=1.6,
        dy_hi=-1.2,
        closed=False,
        clip_mask=m_optic,
    )
    # Optic recessed slots with subtle lower-edge rim highlight
    opt_slot_1 = rrect_pts(204, 204.5, 226, 208.2, 1.1)
    paint_layer(canvas, p["recess_dark"], poly_mask(opt_slot_1))
    modulate_stroke(canvas, [(205, 209.2), (225, 209.2)], sh, 1.1, closed=False, clip_mask=m_optic)
    paint_layer(canvas, p["recess_dark"], poly_mask(rrect_pts(291, 193, 294.5, 206, 1.0)))

    # 6e. Handguard Recessed Cooling Slots (recessed cavity + lower beveled catchlight!)
    hg_slot_1 = rrect_pts(332, 222.8, 372, 226.8, 1.3)
    paint_layer(canvas, p["recess_dark"], poly_mask(hg_slot_1))
    modulate_stroke(canvas, [(333, 227.9), (371, 227.9)], p["chamfer_ridge"], 1.2, closed=False, clip_mask=m_chassis)

    hg_slot_2 = rrect_pts(222, 243.5, 254, 247.2, 1.2)
    paint_layer(canvas, p["recess_dark"], poly_mask(hg_slot_2))
    modulate_stroke(canvas, [(223, 248.2), (253, 248.2)], sh, 1.1, closed=False, clip_mask=m_chassis)

    # Crisp vertical handguard front bevel crease + highlight edge
    modulate_stroke(canvas, [(397.5, 220), (397.5, 249)], sf, 1.6, closed=False, clip_mask=m_chassis)
    modulate_stroke(canvas, [(396.0, 221), (396.0, 248)], sh, 1.1, closed=False, clip_mask=m_chassis)

    # Barrel root & collar soft contact AO shadow
    modulate_stroke(canvas, [(406.5, 229), (406.5, 241)], 0.66, 2.2, closed=False, clip_mask=m_barrel)
    modulate_stroke(canvas, [(427.0, 229), (427.0, 241)], 0.68, 2.0, closed=False, clip_mask=m_barrel)

    # 6f. Muzzle brake deep side gas port slot (with lower beveled rim catchlight) & shoulder crease
    mz_slot = rrect_pts(444, 237.5, 476, 242.5, 1.3)
    paint_layer(canvas, p["recess_dark"], poly_mask(mz_slot))
    modulate_stroke(canvas, [(445, 243.5), (475, 243.5)], sh, 1.1, closed=False, clip_mask=m_muzzle)
    modulate_stroke(canvas, [(437, 222), (437, 248)], sf, 1.6, closed=False, clip_mask=m_muzzle)

    # 6g. Cheek rest & buttpad grounded junction seams
    modulate_stroke(canvas, [(36, 211), (36, 291)], gf, 1.8, closed=False, clip_mask=sil_mask)
    emboss_groove(canvas, [(41, 214), (158, 214)], sf, sh, 1.5, dy_hi=1.2, closed=False, clip_mask=sil_mask)

    grain = make_subtle_grain(seed=202612, strength=1.5)
    canvas[DT_Y0:DT_Y1, :, :] = np.clip(canvas[DT_Y0:DT_Y1, :, :] + grain, 0, 255)

    # -----------------------------------------------------------------------
    # 7. Euclidean Distance-Field Outlines & Black-Matted 8x8 Downsample
    # -----------------------------------------------------------------------
    OUTLINE_OUTER = 4.4
    OUTLINE_INNER = 1.8
    OUTLINE_FINE = 1.4
    aa_half = 0.55

    alpha_f = np.zeros((SS, SS), dtype=np.float32)

    solid_band = main_sil[DT_Y0:DT_Y1, :] >= 128
    hole_band = m_guard_hole[DT_Y0:DT_Y1, :] >= 128
    trig_band = m_trigger[DT_Y0:DT_Y1, :] >= 128

    filled_band = solid_band | hole_band
    dist_ext = distance_transform_edt(~filled_band) / K
    dist_in_hole = distance_transform_edt(hole_band) / K
    dist_trig = distance_transform_edt(~trig_band) / K

    alpha_ext = np.clip((OUTLINE_OUTER + aa_half - dist_ext) / (2.0 * aa_half), 0.0, 1.0)
    alpha_hole = np.clip((OUTLINE_INNER + aa_half - dist_in_hole) / (2.0 * aa_half), 0.0, 1.0)
    alpha_trig = np.clip((OUTLINE_FINE + aa_half - dist_trig) / (2.0 * aa_half), 0.0, 1.0)

    alpha_band = np.where(hole_band, np.maximum(alpha_hole, alpha_trig), alpha_ext)
    alpha_f[DT_Y0:DT_Y1, :] = alpha_band

    sil_a = sil_mask.astype(np.float32) / 255.0
    rgb_ss = np.zeros((SS, SS, 3), dtype=np.uint8)
    rgb_ss[DT_Y0:DT_Y1, :, :] = np.clip(
        np.round(canvas[DT_Y0:DT_Y1, :, :] * sil_a[DT_Y0:DT_Y1, :, None]), 0, 255
    ).astype(np.uint8)
    a_ss = np.clip(np.round(alpha_f * 255.0), 0, 255).astype(np.uint8)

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
    mask_int = (a == 255) & (rgb.max(axis=2) >= 20)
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
    }


# ---------------------------------------------------------------------------
# Visual QA Sheets: v3 vs v4 Compare, v4 vs Astra v2 PK, Showcase, Closeups
# ---------------------------------------------------------------------------


def build_v3_vs_v4_compare(v4_sand: Image.Image, out_path: Path):
    """Focused v3 vs v4 comparison: full rifle + 4x Pistol Grip Heel + 4x Volume/Bevels."""
    v3_im = Image.open(V3_BACKUP).convert("RGBA") if V3_BACKUP.exists() else None
    if v3_im is None:
        return

    W, H = 1660, 1140
    sheet = Image.new("RGBA", (W, H), (24, 27, 32, 255))
    d = ImageDraw.Draw(sheet)

    d.text(
        (24, 14),
        "Neon v3 (Flat Thin-Sheet & Clunky Grip Heel)  vs.  Neon v4 (Sculpted 3-Plane Volume & Precision Grip Baseplate)",
        fill=(242, 245, 250, 255),
    )

    # Row 1: Full rifle 1x native side-by-side
    pw = (W - 68) // 2
    ph = 270
    top_items = [
        ("BEFORE: Neon v3 (Flat Shading + Clunky Grip Heel)", v3_im, (210, 110, 88, 255)),
        ("AFTER: Neon v4 (3-Plane Sculpted Volume + Crisp Grip Floorplate)", v4_sand, (82, 198, 122, 255)),
    ]
    for idx, (lbl, im, col) in enumerate(top_items):
        x0 = 24 + idx * (pw + 20)
        y0 = 44
        d.rounded_rectangle([x0, y0, x0 + pw, y0 + ph], radius=6, fill=(216, 220, 226, 255), outline=col, width=2)
        d.rectangle([x0 + pw // 2, y0 + 28, x0 + pw - 2, y0 + ph - 2], fill=(92, 86, 68, 255))
        d.rectangle([x0 + 2, y0 + 2, x0 + pw - 2, y0 + 28], fill=(34, 38, 44, 255))
        d.text((x0 + 12, y0 + 7), lbl, fill=col)
        crop = im.crop(im.getbbox())
        sheet.alpha_composite(crop, (x0 + (pw - crop.width) // 2, y0 + 28 + (ph - 28 - crop.height) // 2))

    # Rows 2 & 3: 4x Nearest-Neighbor Magnified Landmark Audits (Row 2 = v3, Row 3 = v4)
    zoom_specs = [
        ("4x Pistol Grip Heel & Guard Root", (180, 250, 296, 336)),
        ("4x Ejection Cavity & Rear Relief", (30, 204, 166, 296)),
        ("4x Smart Optic Bevels & Blue Slit", (162, 166, 326, 224)),
        ("4x Octagonal Handguard & Muzzle", (312, 210, 496, 262)),
    ]
    zw = 392
    zh = 374
    for r_i, (ver_lbl, im, accent) in enumerate([("v3", v3_im, (210, 110, 88, 255)), ("v4", v4_sand, (82, 198, 122, 255))]):
        y0 = 336 + r_i * (zh + 18)
        for c_i, (title, box) in enumerate(zoom_specs):
            x0 = 24 + c_i * (zw + 14)
            d.rounded_rectangle([x0, y0, x0 + zw, y0 + zh], radius=6, fill=(76, 80, 86, 255), outline=accent, width=2)
            d.rectangle([x0 + zw // 2, y0 + 28, x0 + zw - 2, y0 + zh - 2], fill=(216, 220, 225, 255))
            d.rectangle([x0 + 2, y0 + 2, x0 + zw - 2, y0 + 28], fill=(34, 38, 44, 255))
            d.text((x0 + 10, y0 + 7), f"[{ver_lbl}] {title}", fill=accent)
            sub = im.crop(box)
            # Fit cleanly up to 4x nearest-neighbor
            sc = min(4.0, (zw - 16) / sub.width, (zh - 42) / sub.height)
            z_im = sub.resize((int(round(sub.width * sc)), int(round(sub.height * sc))), Image.Resampling.NEAREST)
            sheet.alpha_composite(z_im, (x0 + (zw - z_im.width) // 2, y0 + 30 + (zh - 34 - z_im.height) // 2))

    sheet.convert("RGB").save(out_path, format="PNG")


def build_v4_vs_astra_pk(sprites: dict[str, Image.Image], out_path: Path):
    """3-colorway side-by-side PK against Astra v2 on Light UI & RimWorld Soil + 96/64px."""
    W, H = 1660, 1220
    sheet = Image.new("RGBA", (W, H), (24, 27, 32, 255))
    d = ImageDraw.Draw(sheet)

    d.text(
        (24, 14),
        "Three-Colorway Side-by-Side PK: Astra v2 (Left)  vs.  Neon v4 (Right)  |  Light UI + RimWorld Soil + 96px / 64px",
        fill=(242, 245, 250, 255),
    )

    row_h = 378
    col_w = 796
    for idx, (key, _, label) in enumerate(VARIANTS):
        y0 = 46 + idx * (row_h + 14)
        astra_p = ASTRA_MAP[key]
        astra_im = Image.open(astra_p).convert("RGBA") if astra_p.exists() else None
        neon_im = sprites[key]

        pair = [
            (f"Astra v2 - {label}", astra_im, (140, 185, 245, 255)),
            (f"Neon v4 - {label}", neon_im, (110, 218, 150, 255)),
        ]
        for c_i, (title, im, col) in enumerate(pair):
            x0 = 24 + c_i * (col_w + 20)
            d.rounded_rectangle([x0, y0, x0 + col_w, y0 + row_h], radius=6, fill=(32, 36, 42, 255), outline=(84, 90, 100, 255))
            if im is None:
                continue
            b = im.getbbox()
            bw, bh = b[2] - b[0], b[3] - b[1]
            d.text((x0 + 12, y0 + 7), f"{title}   ({bw}x{bh} px, {bw/bh:.2f}:1)", fill=col)

            # Top band: Light UI (#DCE0E5) + 96px right column
            ty = y0 + 30
            th = 166
            d.rectangle([x0 + 8, ty, x0 + col_w - 8, ty + th], fill=(222, 226, 230, 255))
            # Bottom band: RimWorld Soil (#605947) + 64px right column
            by = ty + th + 6
            bh_band = 166
            d.rectangle([x0 + 8, by, x0 + col_w - 8, by + bh_band], fill=(96, 89, 71, 255))

            crop = im.crop(b)
            sc = min(610 / crop.width, 152 / crop.height)
            r_im = crop.resize((int(round(crop.width * sc)), int(round(crop.height * sc))), Image.Resampling.LANCZOS)
            sheet.alpha_composite(r_im, (x0 + 20 + (610 - r_im.width) // 2, ty + (th - r_im.height) // 2))
            sheet.alpha_composite(r_im, (x0 + 20 + (610 - r_im.width) // 2, by + (bh_band - r_im.height) // 2))

            # Right-side 96px & 64px in-game scale previews on both backgrounds
            im96 = im.resize((96, 96), Image.Resampling.LANCZOS)
            c96 = im96.crop(im96.getbbox())
            im64 = im.resize((64, 64), Image.Resampling.LANCZOS)
            c64 = im64.crop(im64.getbbox())

            rx_mid = x0 + 645 + 70
            d.text((rx_mid - 16, ty + 8), "96px", fill=(60, 64, 70, 255))
            sheet.alpha_composite(c96, (rx_mid - c96.width // 2, ty + 28))
            d.text((rx_mid - 16, ty + 96), "64px", fill=(60, 64, 70, 255))
            sheet.alpha_composite(c64, (rx_mid - c64.width // 2, ty + 116))

            d.text((rx_mid - 16, by + 8), "96px", fill=(232, 228, 214, 255))
            sheet.alpha_composite(c96, (rx_mid - c96.width // 2, by + 28))
            d.text((rx_mid - 16, by + 96), "64px", fill=(232, 228, 214, 255))
            sheet.alpha_composite(c64, (rx_mid - c64.width // 2, by + 116))

    sheet.convert("RGB").save(out_path, format="PNG")


def build_showcase(sprites: dict[str, Image.Image], out_path: Path):
    cslr4 = Image.open(REF_CSLR4).convert("RGBA") if REF_CSLR4.exists() else None
    lingxing = Image.open(REF_LINGXING).convert("RGBA") if REF_LINGXING.exists() else None
    ref_near = Image.open(REF_NEAR_SIDE).convert("RGB") if REF_NEAR_SIDE.exists() else None

    W, H = 1660, 1280
    sheet = Image.new("RGBA", (W, H), (24, 27, 32, 255))
    d = ImageDraw.Draw(sheet)

    d.text(
        (24, 14),
        "Zhuhai Airshow Next-Gen Bullpup Smart Rifle (RimWorld 512x512 Sculpted 90-Deg Ortho, Neon v4) - Multi-BG & Scale Showcase",
        fill=(240, 244, 250, 255),
    )

    bg_cols = [
        ("Light UI (#DCE0E5)", (220, 224, 229, 255), (22, 24, 28, 255)),
        ("RimWorld Soil/Mud (#605947)", (96, 89, 71, 255), (242, 240, 230, 255)),
        ("Dark UI (#1B1E24)", (27, 30, 36, 255), (228, 232, 240, 255)),
    ]
    col_w = 524
    row_h = 232
    for r_idx, (key, fname, label) in enumerate(VARIANTS):
        im = sprites[key]
        crop = im.crop(im.getbbox())
        sc = min((col_w - 36) / crop.width, (row_h - 50) / crop.height)
        resized = crop.resize(
            (max(1, int(round(crop.width * sc))), max(1, int(round(crop.height * sc)))),
            Image.Resampling.LANCZOS,
        )
        y0 = 44 + r_idx * (row_h + 12)
        for c_idx, (bg_lbl, bg_col, txt_col) in enumerate(bg_cols):
            x0 = 24 + c_idx * (col_w + 18)
            d.rounded_rectangle([x0, y0, x0 + col_w, y0 + row_h], radius=6, fill=bg_col, outline=(88, 94, 104, 255))
            d.text((x0 + 12, y0 + 8), f"{label}  |  {bg_lbl}", fill=txt_col)
            px = x0 + (col_w - resized.width) // 2
            py = y0 + 30 + (row_h - 36 - resized.height) // 2
            sheet.alpha_composite(resized, (px, py))

    y4 = 784
    h4 = 474

    d.rounded_rectangle([24, y4, 832, y4 + h4], radius=6, fill=(84, 90, 68, 255), outline=(112, 118, 96, 255))
    d.text((38, y4 + 10), "RimWorld In-Game Scale Readability (144px Close / 96px Normal / 64px Icon)", fill=(244, 242, 232, 255))

    scale_rows = [("144px (Close)", 144, 48), ("96px (Normal)", 96, 212), ("64px (Far / UI)", 64, 344)]
    v_items = [(label.split(" ")[0], sprites[k]) for k, _, label in VARIANTS]
    if cslr4 is not None:
        v_items.append(("CSLR4 Ref", cslr4))
    slot_w = 640 // len(v_items)
    for lbl, px_s, dy in scale_rows:
        ry = y4 + dy
        d.text((38, ry + 14), lbl, fill=(238, 236, 226, 255))
        for i, (vlbl, im) in enumerate(v_items):
            if dy == 48:
                d.text((178 + i * slot_w, y4 + 32), vlbl, fill=(224, 228, 212, 255))
            s_im = im.resize((px_s, px_s), Image.Resampling.LANCZOS)
            c_im = s_im.crop(s_im.getbbox())
            cx = 172 + i * slot_w + (slot_w - c_im.width) // 2
            cy = ry + max(0, (100 if px_s == 144 else 72) - c_im.height) // 2
            sheet.alpha_composite(c_im, (cx, cy))

    d.rounded_rectangle([850, y4, W - 24, y4 + h4], radius=6, fill=(208, 212, 218, 255), outline=(96, 102, 112, 255))
    d.text((864, y4 + 10), "Real-World Handheld Reference (0095s) vs. 512x512 RimWorld Lineup", fill=(20, 22, 26, 255))

    if ref_near is not None:
        rw, rh = ref_near.size
        crop_ref = ref_near.crop((int(rw * 0.54), int(rh * 0.42), rw, int(rh * 0.88)))
        sc_r = min(370 / crop_ref.width, 195 / crop_ref.height)
        r_im = crop_ref.resize((int(crop_ref.width * sc_r), int(crop_ref.height * sc_r)), Image.Resampling.LANCZOS).convert("RGBA")
        sheet.alpha_composite(r_im, (866, y4 + 38))
        d.text((866, y4 + 38 + r_im.height + 4), "Handheld Near-Side (smart_rifle_cctv_0095s.png)", fill=(32, 36, 42, 255))

        s_crop = sprites["sand_show"].crop(sprites["sand_show"].getbbox())
        sc_s = min(370 / s_crop.width, 195 / s_crop.height)
        s_r = s_crop.resize((int(s_crop.width * sc_s), int(s_crop.height * sc_s)), Image.Resampling.LANCZOS)
        sheet.alpha_composite(s_r, (1252, y4 + 38 + (r_im.height - s_r.height) // 2))
        d.text((1252, y4 + 38 + r_im.height + 4), "Procedural SandShow v4 (Sculpted 90-Deg Ortho)", fill=(32, 36, 42, 255))

    lineup = [("SmartRifle v4 (Sand)", sprites["sand_show"])]
    if lingxing is not None:
        lineup.append(("LingxingBR (Bullpup)", lingxing))
    if cslr4 is not None:
        lineup.append(("CSLR4 (Sniper)", cslr4))
    box_s = 190
    l_slot = (W - 24 - 866) // len(lineup)
    for i, (lbl, im) in enumerate(lineup):
        bx = 866 + i * l_slot + (l_slot - box_s) // 2
        by = y4 + 258
        d.rectangle([bx, by, bx + box_s, by + box_s], fill=(224, 228, 232, 255))
        d.rectangle([bx + box_s // 2, by, bx + box_s, by + box_s], fill=(88, 84, 68, 255))
        d.rectangle([bx, by, bx + box_s, by + box_s], outline=(185, 62, 62, 220), width=1)
        d.line([(bx, by + box_s // 2), (bx + box_s, by + box_s // 2)], fill=(180, 68, 68, 120), width=1)
        d.line([(bx + box_s // 2, by), (bx + box_s // 2, by + box_s)], fill=(180, 68, 68, 120), width=1)
        th = im.resize((box_s, box_s), Image.Resampling.LANCZOS)
        sheet.alpha_composite(th, (bx, by))
        d.text((bx + 4, by + box_s + 4), lbl, fill=(22, 24, 28, 255))

    sheet.convert("RGB").save(out_path, format="PNG")


def build_closeups(sprites: dict[str, Image.Image], out_path: Path):
    zoom_boxes = [
        ("Ortho Smart Optic & Blue Edge Slit", (160, 165, 326, 224)),
        ("Rear Stock, Ejection & 4-Rib Mag", (20, 200, 174, 348)),
        ("Trigger Guard & Precision Grip Heel", (180, 248, 304, 336)),
        ("Octagonal Handguard & Muzzle Brake", (310, 210, 496, 264)),
    ]
    W, H = 1660, 1080
    sheet = Image.new("RGBA", (W, H), (26, 29, 34, 255))
    d = ImageDraw.Draw(sheet)
    d.text(
        (24, 14),
        "Key Landmark Magnified Inspection v4 (Sculpted Hard-Surface Volume & Precision Grip Heel Audit)",
        fill=(240, 244, 250, 255),
    )

    cw = 392
    ch = 320
    for r_idx, (key, _, label) in enumerate(VARIANTS):
        im = sprites[key]
        y0 = 46 + r_idx * (ch + 16)
        for c_idx, (title, box) in enumerate(zoom_boxes):
            x0 = 24 + c_idx * (cw + 14)
            d.rounded_rectangle([x0, y0, x0 + cw, y0 + ch], radius=6, fill=(76, 80, 86, 255), outline=(112, 118, 128, 255))
            d.rectangle([x0 + cw // 2, y0 + 28, x0 + cw - 2, y0 + ch - 2], fill=(216, 220, 225, 255))
            d.text((x0 + 10, y0 + 8), f"{label.split(' ')[0]}: {title}", fill=(240, 244, 250, 255))
            sub = im.crop(box)
            scale = 2 if max(sub.width, sub.height) > 130 else 3
            z_im = sub.resize((sub.width * scale, sub.height * scale), Image.Resampling.NEAREST)
            if z_im.width > cw - 12 or z_im.height > ch - 38:
                sc_f = min((cw - 12) / sub.width, (ch - 38) / sub.height)
                z_im = sub.resize((int(sub.width * sc_f), int(sub.height * sc_f)), Image.Resampling.NEAREST)
            px = x0 + (cw - z_im.width) // 2
            py = y0 + 30 + (ch - 34 - z_im.height) // 2
            sheet.alpha_composite(z_im, (px, py))

    sheet.convert("RGB").save(out_path, format="PNG")


# ---------------------------------------------------------------------------
# Main CLI & Determinism Verification
# ---------------------------------------------------------------------------


def run_generation(out_dir: Path, build_qa_sheets: bool = True) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    sprites = {}
    metrics_report = {}

    for key, fname, _ in VARIANTS:
        im = build_smart_rifle(key)
        p = out_dir / fname
        im.save(p, format="PNG")
        sha = hashlib.sha256(p.read_bytes()).hexdigest()
        m = inspect_sprite(im)
        m["sha256"] = sha
        m["path"] = str(p)
        if m["trans_rgb_nonzero"] != 0 or m["semi_nonblack"] != 0:
            raise ValueError(f"{fname} failed black-matted AA invariant: {m}")
        if m["cc_alpha_ge_128"] != 1:
            raise ValueError(f"{fname} has detached solid islands: {m}")
        if m["transparent_regions"] != 2:
            raise ValueError(f"{fname} unexpected transparent_regions={m['transparent_regions']} (expected 2): {m}")
        metrics_report[fname] = m
        sprites[key] = im
        print(
            f"[{fname}] bbox={m['bbox']} wh={m['bbox_wh']} aspect={m['aspect_ratio']} "
            f"ratio={m['canvas_width_ratio']} trans_nz={m['trans_rgb_nonzero']} semi_nb={m['semi_nonblack']} "
            f"cc={m['cc_alpha_gt_0']}/{m['cc_alpha_ge_128']} bg={m['transparent_regions']} "
            f"sha256={sha[:16]}..."
        )

    if build_qa_sheets:
        build_showcase(sprites, BASE_DIR / "smart_rifle_showcase.png")
        build_closeups(sprites, BASE_DIR / "smart_rifle_closeups.png")
        build_v3_vs_v4_compare(sprites["sand_show"], BASE_DIR / "smart_rifle_v3_vs_v4_compare.png")
        build_v4_vs_astra_pk(sprites, BASE_DIR / "smart_rifle_v4_vs_astra_v2_pk.png")
        print("Saved QA visual sheets to:", BASE_DIR)

    return metrics_report


def main():
    parser = argparse.ArgumentParser(description="Generate Next-Gen Bullpup Smart Rifle RimWorld textures (v4).")
    parser.add_argument("--out", type=Path, default=FINAL_DIR, help="Output directory for final PNGs")
    parser.add_argument("--verify-determinism", action="store_true", help="Run twice into temp dir and write determinism_report.json")
    parser.add_argument("--no-qa", action="store_true", help="Skip QA showcase/closeup sheets")
    args = parser.parse_args()

    report1 = run_generation(args.out, build_qa_sheets=not args.no_qa)
    (BASE_DIR / "texture_metrics.json").write_text(
        json.dumps(report1, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    if args.verify_determinism:
        det_dir = BASE_DIR / "_determinism_check"
        report2 = run_generation(det_dir, build_qa_sheets=False)
        det = {"all_byte_identical": True, "files": {}}
        for _, fname, _ in VARIANTS:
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
