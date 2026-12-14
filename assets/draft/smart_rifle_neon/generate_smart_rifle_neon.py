"""Deterministic procedural vector texture generator for the Zhuhai Airshow
Next-Gen Bullpup Smart Rifle (RimWorld 512x512 RGBA Weapon Sprite, Neon Edition, v3).

v3 Strict 90-Degree Orthographic Side-Profile Rebuild:
  - Eliminates perspective foreshortening from angled exhibit shots by calibrating
    true full-length proportions against handheld/multi-angle frames (03, 0095s, 04)
    and RimWorld rifle benchmarks (LingxingBR 470x188, CSLR4 487x121).
  - Target sleek orthographic silhouette: ~472x182 px (aspect ~2.59:1, centered at ~257, 255).
  - Pure 90-degree orthographic smart optic: angled front armored hood with a crisp,
    narrow recessed sapphire-blue AR lens edge / cool-blue optical glint slit (no 3/4 oval eye).
  - Pure 90-degree orthographic handguard front bevel (no foreshortened dark tunnel) with
    sleek horizontal exposed barrel and elongated multi-faceted muzzle brake.
  - Matte military blockwork, zero plastic specular bands, zero internal harsh black lines,
    clean single outer black outline (4.4px @512) & black-matted AA.

Outputs:
  - final/SmartRifle_SandShow.png       (Zhuhai Airshow two-tone sand-yellow & ochre-tan)
  - final/SmartRifle_TacticalBlack.png  (DMS/Spec-Ops matte black-iron & warm-slate titanium)
  - final/SmartRifle_FieldCamo.png      (Practical matte olive/woodland digital camo)
  - smart_rifle_v2_vs_v3_compare.png    (v2 stubby vs v3 orthographic + LingxingBR & CSLR4)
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
V2_BACKUP = BASE_DIR / "_v2_sand_backup.png"

REF_NEAR_SIDE = Path(
    r"G:\dev\zhuhai-airshow-refs\candidates\smart_rifle_cctv_0095s.png"
)
REF_HANDHELD = Path(
    r"G:\dev\zhuhai-airshow-refs\frames\03_nextgen_smart_rifle_handheld_scale.png"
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

# Band-restricted EDT window (rifle spans y ~ 162..346; 130..380 leaves >30px margin)
DT_Y0 = int(130 * K)
DT_Y1 = int(380 * K)

VARIANTS = [
    ("sand_show", "SmartRifle_SandShow.png", "Sand Show (Zhuhai Two-Tone)"),
    ("tactical_black", "SmartRifle_TacticalBlack.png", "Tactical Black-Iron (DMS Matte)"),
    ("field_camo", "SmartRifle_FieldCamo.png", "Field Camo (Olive Digital)"),
]


# ---------------------------------------------------------------------------
# Vector & Matte Shading Primitives (design space: 0..512)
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
    dst[:] = dst * (1.0 - a + a * factor)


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


def matte_band_mult(y_top: float, y_bot: float, top_gain: float = 1.07, bot_dark: float = 0.83) -> np.ndarray:
    """Wide, soft matte vertical lighting multiplier (zero narrow plastic specular streak)."""
    ys = np.arange(DT_Y0, DT_Y1, dtype=np.float32) / K
    t = np.clip((ys - y_top) / max(1.0, y_bot - y_top), 0.0, 1.0)
    upper_lift = (top_gain - 1.0) * np.exp(-0.5 * ((t - 0.24) / 0.36) ** 2)
    lower_roll = (1.0 - bot_dark) * (np.clip((t - 0.52) / 0.48, 0.0, 1.0) ** 1.25)
    top_edge = 0.03 * (1.0 - np.clip(t / 0.10, 0.0, 1.0))
    mult = 1.0 + upper_lift - lower_roll - top_edge
    return mult[:, None, None]


def make_subtle_grain(seed: int = 202612, strength: float = 1.5) -> np.ndarray:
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
# Color Palettes (Matte, Crisp, Luminous Tactical Separation)
# ---------------------------------------------------------------------------


def get_palette(variant: str) -> dict:
    if variant == "sand_show":
        return {
            "use_camo": False,
            "body_base": (214, 203, 181),       # Warm matte airshow cream-sand
            "body_hi_gain": 1.06,
            "body_bot_dark": 0.84,
            "accent_base": (172, 138, 94),      # Warm coyote ochre-tan panels
            "barrel_base": (186, 175, 155),     # Sand-coated short barrel
            "rubber_dark": (45, 47, 51),        # Buttpad & optic control pad
            "rubber_mid": (60, 63, 68),
            "mag_body": (49, 52, 57),           # Matte polymer magazine
            "mag_rib": (34, 36, 40),
            "mag_rib_hi": (88, 92, 99),
            "mag_panel": (60, 64, 70),
            "trigger_col": (42, 44, 49),
            "recess_dark": (36, 38, 42),        # Ejection port / cooling slots / gas port
            "bolt_metal": (76, 79, 84),
            "optic_bezel": (154, 146, 132),
            "seam_factor": 0.80,
            "groov_factor": 0.72,
            "chamfer_up": 1.07,
            "chamfer_dn": 0.86,
        }
    elif variant == "tactical_black":
        # Luminous cool/warm layered matte gunmetal (never crushes into flat black!)
        return {
            "use_camo": False,
            "body_base": (76, 81, 88),          # Crisp cool matte gunmetal grey
            "body_hi_gain": 1.12,
            "body_bot_dark": 0.81,
            "accent_base": (114, 118, 122),     # Warm-neutral matte titanium-slate panels
            "barrel_base": (64, 68, 74),
            "rubber_dark": (40, 42, 46),
            "rubber_mid": (54, 57, 62),
            "mag_body": (48, 51, 56),
            "mag_rib": (34, 36, 40),
            "mag_rib_hi": (86, 90, 97),
            "mag_panel": (60, 64, 70),
            "trigger_col": (39, 41, 46),
            "recess_dark": (28, 30, 34),
            "bolt_metal": (94, 98, 105),
            "optic_bezel": (58, 63, 70),
            "seam_factor": 0.78,
            "groov_factor": 0.69,
            "chamfer_up": 1.12,
            "chamfer_dn": 0.82,
        }
    elif variant == "field_camo":
        return {
            "use_camo": True,
            "camo_palette": [
                (92, 102, 76),   # Base matte olive-drab
                (68, 78, 56),    # Deep forest green
                (122, 125, 94),  # Sage khaki-olive
                (142, 128, 96),  # Dry earth tan
                (52, 58, 45),    # Dark shadow pine
            ],
            "body_base": (92, 102, 76),
            "body_hi_gain": 1.09,
            "body_bot_dark": 0.81,
            "accent_base": (74, 84, 60),        # Cohesive matte ranger-green armor inlays
            "barrel_base": (62, 66, 60),
            "rubber_dark": (41, 43, 45),
            "rubber_mid": (54, 57, 60),
            "mag_body": (47, 50, 53),
            "mag_rib": (33, 35, 38),
            "mag_rib_hi": (84, 88, 93),
            "mag_panel": (57, 61, 65),
            "trigger_col": (39, 41, 45),
            "recess_dark": (28, 30, 32),
            "bolt_metal": (82, 86, 87),
            "optic_bezel": (60, 66, 56),
            "seam_factor": 0.79,
            "groov_factor": 0.70,
            "chamfer_up": 1.10,
            "chamfer_dn": 0.83,
        }
    else:
        raise ValueError(f"Unknown variant: {variant}")


# ---------------------------------------------------------------------------
# Core Procedural Weapon Builder (Strict 90-Degree Orthographic Side Profile)
# ---------------------------------------------------------------------------


def build_smart_rifle(variant: str) -> Image.Image:
    p = get_palette(variant)
    canvas = np.zeros((SS, SS, 3), dtype=np.float32)

    # -----------------------------------------------------------------------
    # 1. Master 90-Degree Orthographic Silhouette (x: 24..489, y: 168..341)
    #    Sleek bullpup aspect ratio ~2.59:1 (matches LingxingBR 2.50:1 & 0095s!)
    # -----------------------------------------------------------------------

    # 1a. Black rubber buttpad (rear left, sleek height y=211..291)
    buttpad_pts = rounded_poly(
        [(25, 214), (36, 211), (36, 291), (28, 291), (25, 283)],
        [2.5, 1.0, 1.0, 2.0, 2.5],
    )

    # 1b. Main monolithic bullpup chassis (long sleek upper receiver + extended handguard)
    chassis_pts = rounded_poly(
        [
            (35, 211),   # top-rear stock
            (158, 211),  # cheek rest front junction
            (168, 214),  # optic rear seat
            (318, 214),  # optic front seat
            (395, 216),  # long sleek handguard top-front corner
            (406, 224),  # clean 90-deg orthographic upper front bevel
            (406, 246),  # clean 90-deg orthographic lower front face
            (392, 256),  # bottom handguard front chamfer
            (294, 256),  # front trigger-guard junction
            (244, 256),  # pistol grip front-top
            (216, 256),  # pistol grip rear-top
            (166, 257),  # airy spacing to magwell front-top
            (161, 298),  # magwell front-bottom lip
            (102, 290),  # magwell rear-bottom lip
            (92, 291),   # stock lower-rear step
            (35, 291),   # bottom-rear stock
        ],
        [2.0, 1.5, 1.0, 1.0, 2.0, 1.8, 1.8, 2.5, 1.5, 1.5, 1.5, 2.5, 2.5, 2.5, 2.0, 2.0],
    )

    # 1c. Raised top cheek rest / saddle (accent color, sleek profile)
    cheek_rest_pts = rounded_poly(
        [(41, 205), (150, 205), (160, 211), (160, 215), (39, 215), (39, 209)],
        [2.0, 2.0, 1.5, 1.0, 1.0, 1.8],
    )

    # 1d. Strict 90-Degree Orthographic Smart Fire-Control Optic (low, long, angular hood)
    optic_body_pts = rounded_poly(
        [
            (164, 215),  # rear bottom
            (177, 179),  # rear top slant
            (188, 175),  # top-rear bevel
            (296, 175),  # long sleek roof
            (318, 181),  # front upper armored hood overhang
            (312, 211),  # recessed angled front hood bottom
            (304, 217),  # front-bottom seat
            (166, 217),  # rear-bottom seat
        ],
        [1.5, 2.5, 2.0, 2.0, 2.0, 1.8, 1.5, 1.5],
    )

    # 1e. Top curved black control pad/button on optic roof
    optic_btn_pts = rounded_poly(
        [(228, 176), (236, 170), (272, 170), (281, 176)],
        [1.2, 3.0, 3.0, 1.2],
    )

    # 1f. Sleek Angled Bullpup Pistol Grip (sweeps cleanly down-left, airy gap from magwell)
    grip_pts = rounded_poly(
        [
            (215, 255),  # top-rear web
            (243, 255),  # top-front
            (235, 285),  # mid-front
            (218, 322),  # bottom-front heel
            (198, 326),  # bottom-rear heel
            (190, 320),  # heel corner
            (208, 273),  # rear ergonomic curve
        ],
        [2.0, 2.0, 2.0, 3.0, 3.0, 2.2, 3.5],
    )

    # 1g. Sleek Angular Trigger Guard (ONE clean open U-shaped transparent cutout)
    guard_outer_pts = rounded_poly(
        [
            (236, 254),
            (296, 254),
            (286, 287),
            (232, 287),
        ],
        [1.5, 1.5, 3.5, 2.8],
    )
    guard_hole_pts = rounded_poly(
        [
            (244, 259),
            (285, 259),
            (278, 279),
            (239, 279),
        ],
        [1.8, 1.8, 2.5, 2.2],
    )

    # Slender curved black trigger blade inside guard (clean vertical clearance)
    trigger_pts = [
        (250, 257),
        (257, 257),
        (256, 265),
        (260, 271),
        (254, 273),
        (249, 266),
    ]

    # 1h. Rear Angled Black Magazine (sleek height, 4 crisp horizontal front ribs)
    mag_pts = rounded_poly(
        [
            (108, 288),  # rear-top inside magwell
            (156, 295),  # front-top inside magwell
            (162, 333),  # front-bottom
            (164, 338),  # front baseplate flare
            (114, 343),  # rear baseplate corner
            (112, 337),  # rear-bottom
        ],
        [1.0, 1.0, 1.5, 2.0, 2.2, 1.5],
    )

    # 1i. Clean Orthographic Exposed Short Barrel & Sleek Multi-Faceted Muzzle Brake
    barrel_pts = [(404, 229), (432, 229), (432, 241), (404, 241)]
    muzzle_pts = rounded_poly(
        [
            (427, 227),  # rear collar top
            (437, 222),  # upper shoulder
            (481, 222),  # sleek elongated top flat
            (489, 228),  # beveled front nose upper
            (489, 242),  # beveled front nose lower
            (481, 248),  # sleek elongated bottom flat
            (437, 248),  # lower shoulder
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
        body_albedo = make_digital_camo_band(p["camo_palette"], 30, 490, 170, 330, seed=202699)
    else:
        body_albedo = np.zeros((h_band, SS, 3), dtype=np.float32)
        body_albedo[:, :, :] = np.array(p["body_base"], dtype=np.float32)

    accent_albedo = np.zeros((h_band, SS, 3), dtype=np.float32)
    accent_albedo[:, :, :] = np.array(p["accent_base"], dtype=np.float32)

    base_body_mask = np.maximum.reduce([m_chassis, m_guard, m_grip, m_optic, m_muzzle])
    base_body_mask = cv2.subtract(base_body_mask, m_guard_hole)
    paint_layer(canvas, body_albedo, base_body_mask)

    # Exposed horizontal barrel shaded matte
    barrel_albedo = np.zeros((h_band, SS, 3), dtype=np.float32)
    barrel_albedo[:, :, :] = np.array(p["barrel_base"], dtype=np.float32)
    barrel_shaded = np.clip(barrel_albedo * matte_band_mult(229, 241, 1.10, 0.78), 0, 255)
    paint_layer(canvas, barrel_shaded, cv2.subtract(m_barrel, m_chassis))

    # --- Secondary Two-Tone Accent Panels (baked BEFORE unified body lighting!) ---

    # 2a. Top cheek rest
    paint_layer(canvas, accent_albedo, m_cheek)

    # 2b. Optic side stepped armor panel (sleek horizontal two-tone block)
    optic_accent_pts = rounded_poly(
        [
            (176, 215),
            (180, 193),
            (196, 186),
            (262, 186),
            (271, 196),
            (273, 215),
        ],
        [1.5, 1.8, 1.8, 1.8, 1.8, 1.5],
    )
    paint_layer(canvas, accent_albedo, np.minimum(poly_mask(optic_accent_pts), m_optic))

    # 2c. Ejection / cheek housing front L-shaped accent trim
    eject_frame_pts = rounded_poly(
        [
            (94, 222),
            (152, 222),
            (159, 232),
            (152, 245),
            (94, 245),
        ],
        [1.8, 1.8, 1.5, 1.8, 1.8],
    )
    eject_inner_pts = rounded_poly(
        [(98, 224), (146, 224), (146, 242), (98, 242)],
        [1.8, 1.8, 1.8, 1.8],
    )
    m_eject_trim = cv2.subtract(poly_mask(eject_frame_pts), poly_mask(eject_inner_pts))
    paint_layer(canvas, accent_albedo, np.minimum(m_eject_trim, m_chassis))

    # 2d. Rear stock recessed rectangular frame accent
    rear_box_outer = rrect_pts(58, 224, 86, 242, 1.8)
    rear_box_inner = rrect_pts(62, 227, 82, 239, 1.4)
    m_rear_box_trim = cv2.subtract(poly_mask(rear_box_outer), poly_mask(rear_box_inner))
    paint_layer(canvas, accent_albedo, np.minimum(m_rear_box_trim, m_chassis), opacity=0.78)

    # 2e. Iconic 3 Geometric Angled Accent Panels on the Bullpup Magwell
    mag_patch_1 = rounded_poly([(105, 253), (125, 253), (125, 280), (105, 271)], 1.4)
    mag_patch_2 = rounded_poly([(130, 265), (143, 282), (143, 292), (130, 290)], 1.4)
    mag_patch_3 = rounded_poly([(147, 256), (159, 256), (156, 289), (147, 285)], 1.4)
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

    # 2g. Two-Tone Pistol Grip Panels (upper collar + lower grip panel)
    grip_top_accent = rounded_poly(
        [(217, 257), (242, 257), (239, 272), (213, 272)],
        1.4,
    )
    grip_bot_accent = rounded_poly(
        [(207, 284), (233, 284), (221, 315), (197, 315)],
        1.8,
    )
    paint_layer(canvas, accent_albedo, np.minimum(poly_mask(grip_top_accent), m_grip))
    paint_layer(canvas, accent_albedo, np.minimum(poly_mask(grip_bot_accent), m_grip))

    # 2h. Muzzle Brake Upper Chamfer Accent Panel
    muzzle_accent_pts = rounded_poly(
        [(444, 223), (479, 223), (476, 231), (446, 231)],
        1.2,
    )
    paint_layer(canvas, accent_albedo, np.minimum(poly_mask(muzzle_accent_pts), m_muzzle))

    # -----------------------------------------------------------------------
    # 3. Unified Matte Faceted Lighting Pass (Zero Plastic Specular Streaks!)
    # -----------------------------------------------------------------------

    m_main_body = np.maximum.reduce([m_chassis, m_cheek, m_guard])
    m_main_body = cv2.subtract(m_main_body, m_guard_hole)
    body_mult = matte_band_mult(206, 296, top_gain=p["body_hi_gain"], bot_dark=p["body_bot_dark"])
    a_body = (m_main_body[DT_Y0:DT_Y1, :].astype(np.float32) / 255.0)[:, :, None]
    canvas[DT_Y0:DT_Y1, :, :] = canvas[DT_Y0:DT_Y1, :, :] * (1.0 - a_body + a_body * body_mult)

    # Broad upper chamfer plane along receiver & long handguard
    top_chamfer = [(40, 211), (395, 216), (404, 224), (40, 220)]
    modulate_layer(canvas, p["chamfer_up"], np.minimum(poly_mask(top_chamfer), m_chassis))

    # Broad lower chamfer shadow along underside of handguard & receiver
    bot_chamfer = [(166, 248), (404, 246), (392, 256), (166, 257)]
    modulate_layer(canvas, p["chamfer_dn"], np.minimum(poly_mask(bot_chamfer), m_chassis))

    # Clean orthographic beveled front cap plane on handguard (replaces foreshortened hole!)
    hg_front_cap = [(395, 216), (406, 224), (406, 246), (392, 256), (398, 244), (398, 226)]
    modulate_layer(canvas, 0.88, np.minimum(poly_mask(hg_front_cap), m_chassis))

    # Optic housing matte faceted lighting
    optic_mult = matte_band_mult(175, 217, top_gain=p["body_hi_gain"] + 0.02, bot_dark=p["body_bot_dark"])
    a_opt = (m_optic[DT_Y0:DT_Y1, :].astype(np.float32) / 255.0)[:, :, None]
    canvas[DT_Y0:DT_Y1, :, :] = canvas[DT_Y0:DT_Y1, :, :] * (1.0 - a_opt + a_opt * optic_mult)
    # Upper roof bevel catchlight on optic
    modulate_layer(
        canvas,
        p["chamfer_up"],
        np.minimum(poly_mask([(184, 175), (298, 175), (314, 182), (179, 182)]), m_optic),
    )
    modulate_layer(
        canvas,
        0.92,
        np.minimum(poly_mask([(166, 209), (311, 209), (306, 217), (166, 217)]), m_optic),
    )

    # Pistol grip matte shading
    grip_mult = matte_band_mult(255, 326, top_gain=1.04, bot_dark=0.82)
    a_grp = (m_grip[DT_Y0:DT_Y1, :].astype(np.float32) / 255.0)[:, :, None]
    canvas[DT_Y0:DT_Y1, :, :] = canvas[DT_Y0:DT_Y1, :, :] * (1.0 - a_grp + a_grp * grip_mult)

    # Muzzle brake faceted lighting
    mz_mult = matte_band_mult(222, 248, top_gain=1.08, bot_dark=0.80)
    a_mz = (m_muzzle[DT_Y0:DT_Y1, :].astype(np.float32) / 255.0)[:, :, None]
    canvas[DT_Y0:DT_Y1, :, :] = canvas[DT_Y0:DT_Y1, :, :] * (1.0 - a_mz + a_mz * mz_mult)
    modulate_layer(
        canvas,
        0.86,
        np.minimum(poly_mask([(436, 240), (488, 240), (481, 248), (437, 248)]), m_muzzle),
    )

    # -----------------------------------------------------------------------
    # 4. Black Polymer / Rubber Components (Buttpad, Magazine, Trigger, Optic Pad)
    # -----------------------------------------------------------------------

    pad_band = np.zeros((h_band, SS, 3), dtype=np.float32)
    pad_band[:, :, :] = np.array(p["rubber_dark"], dtype=np.float32)
    pad_band = np.clip(pad_band * matte_band_mult(211, 291, 1.16, 0.80), 0, 255)
    paint_layer(canvas, pad_band, m_buttpad)
    modulate_stroke(canvas, [(31, 219), (31, 284)], 0.80, 1.4, closed=False, clip_mask=m_buttpad)

    btn_band = np.zeros((h_band, SS, 3), dtype=np.float32)
    btn_band[:, :, :] = np.array(p["rubber_mid"], dtype=np.float32)
    btn_band = np.clip(btn_band * matte_band_mult(170, 176, 1.14, 0.78), 0, 255)
    paint_layer(canvas, btn_band, m_optic_btn)

    # Rear Angled Black Magazine (4 crisp horizontal ribs on lower-front edge)
    mag_band = np.zeros((h_band, SS, 3), dtype=np.float32)
    mag_band[:, :, :] = np.array(p["mag_body"], dtype=np.float32)
    mag_band = np.clip(mag_band * matte_band_mult(288, 343, 1.14, 0.80), 0, 255)
    paint_layer(canvas, mag_band, m_mag)

    mag_rear_panel = rounded_poly([(114, 296), (136, 298), (140, 333), (118, 335)], 1.4)
    paint_layer(canvas, p["mag_panel"], np.minimum(poly_mask(mag_rear_panel), m_mag), opacity=0.88)
    modulate_stroke(canvas, [(139, 298), (143, 334)], 0.70, 1.8, closed=False, clip_mask=m_mag)

    for i in range(4):
        ry = 309.5 + i * 5.8
        rx0 = 144.5 + i * 0.6
        rx1 = 159.5 + i * 0.6
        rib_pts = [(rx0, ry), (rx1, ry - 0.5), (rx1 + 0.3, ry + 2.4), (rx0 + 0.3, ry + 2.9)]
        paint_layer(canvas, p["mag_rib"], np.minimum(poly_mask(rib_pts), m_mag))
        stroke_poly(
            canvas,
            [(rx0 + 0.4, ry - 0.5), (rx1 - 0.4, ry - 0.9)],
            p["mag_rib_hi"],
            1.05,
            closed=False,
            clip_mask=m_mag,
            opacity=0.82,
        )
    modulate_stroke(canvas, [(113, 336), (162, 331)], 0.66, 1.7, closed=False, clip_mask=m_mag)

    # Curved Black Trigger Blade
    paint_layer(canvas, p["trigger_col"], m_trigger)
    stroke_poly(
        canvas,
        [(254, 259), (253, 265), (257, 270)],
        (78, 82, 88),
        1.0,
        closed=False,
        clip_mask=m_trigger,
        opacity=0.72,
    )

    # -----------------------------------------------------------------------
    # 5. Strict 90-Degree Orthographic Smart Optic Front Hood & Blue AR Glint
    #    (NO 3/4 oval blue eye! Crisp recessed vertical blue-coated lens edge
    #     tucked under the angled upper armored hood -> readable even at 64px!)
    # -----------------------------------------------------------------------
    # Angled recessed front optical aperture notch at the front face of optic
    lens_bezel_pts = [
        (308.5, 183.0),
        (316.0, 183.5),
        (312.5, 209.5),
        (305.5, 209.5),
    ]
    lens_slit_pts = [
        (310.2, 185.0),
        (315.4, 185.4),
        (312.2, 207.6),
        (307.4, 207.6),
    ]
    m_lens_bezel = np.minimum(poly_mask(lens_bezel_pts), m_optic)
    m_lens_slit = np.minimum(poly_mask(lens_slit_pts), m_optic)

    # Dark anodized optical hood recess behind the narrow blue lens edge
    paint_layer(canvas, p["recess_dark"], m_lens_bezel)

    # Crisp restrained sapphire-cobalt vertical AR gradient along the recessed lens edge
    ys_l = np.arange(DT_Y0, DT_Y1, dtype=np.float32) / K
    t_l = np.clip((ys_l - 185.0) / (207.6 - 185.0), 0.0, 1.0)
    deep_navy = np.array([16.0, 58.0, 146.0], dtype=np.float32)
    rich_cobalt = np.array([38.0, 140.0, 238.0], dtype=np.float32)
    cool_glint = np.array([124.0, 206.0, 255.0], dtype=np.float32)

    # Smooth sapphire gradient with a soft restrained upper-mid optical sheen
    glint_w = np.exp(-0.5 * ((t_l - 0.34) / 0.22) ** 2)
    slit_rgb = deep_navy[None, :] * (1.0 - t_l[:, None]) + rich_cobalt[None, :] * t_l[:, None]
    slit_rgb = slit_rgb * (1.0 - 0.55 * glint_w[:, None]) + cool_glint[None, :] * (0.55 * glint_w[:, None])
    paint_layer(canvas, np.clip(slit_rgb[:, None, :], 0, 255), m_lens_slit)

    # Subtle crisp outer bezel lip framing the recessed lens edge
    modulate_stroke(canvas, [(307.5, 183.0), (304.8, 209.5)], 0.72, 1.5, closed=False, clip_mask=m_optic)

    # -----------------------------------------------------------------------
    # 6. Clean Structural Panel Seams & Vents (Zero Redundant Clutter / Zero Black Lines!)
    # -----------------------------------------------------------------------
    sf = p["seam_factor"]
    gf = p["groov_factor"]

    # 6a. Ejection port (dark recessed oblong inside beveled receiver housing)
    eject_port_pts = rrect_pts(101, 226, 142, 239, 3.0)
    m_eject_port = poly_mask(eject_port_pts)
    paint_layer(canvas, p["recess_dark"], m_eject_port)
    bolt_pts = rrect_pts(105, 229, 138, 237, 1.4)
    paint_layer(canvas, p["bolt_metal"], np.minimum(poly_mask(bolt_pts), m_eject_port), opacity=0.72)
    modulate_stroke(canvas, eject_port_pts, 0.72, 1.3, closed=True, clip_mask=m_chassis)

    # 6b. Rear stock QD socket, dark latch button, & clean structural groove
    qd_pts = ellipse_pts(47.0, 232.0, 2.7, 2.7, steps=24)
    paint_layer(canvas, p["recess_dark"], poly_mask(qd_pts))
    modulate_stroke(canvas, [(50, 232), (58, 232)], sf, 1.5, closed=False, clip_mask=m_chassis)
    rear_btn_pts = rrect_pts(49, 261, 68, 271, 1.8)
    paint_layer(canvas, p["rubber_dark"], poly_mask(rear_btn_pts))
    modulate_stroke(canvas, rear_btn_pts, 0.76, 1.1, closed=True, clip_mask=m_chassis)
    modulate_stroke(
        canvas,
        [(49, 249), (75, 249), (83, 257), (75, 265)],
        sf,
        1.6,
        closed=False,
        clip_mask=m_chassis,
    )
    modulate_stroke(
        canvas,
        [(44, 278), (85, 278), (89, 285)],
        sf,
        1.5,
        closed=False,
        clip_mask=m_chassis,
    )

    # 6c. Signature Stepped Horizontal Receiver Seam (stretches cleanly along sleek body)
    modulate_stroke(
        canvas,
        [(159, 232), (206, 232), (218, 223), (314, 223)],
        sf,
        1.8,
        closed=False,
        clip_mask=m_chassis,
    )
    modulate_stroke(
        canvas,
        [(159, 245), (288, 245), (298, 252)],
        sf,
        1.6,
        closed=False,
        clip_mask=m_chassis,
    )
    modulate_stroke(canvas, [(96, 247), (96, 290)], sf, 1.6, closed=False, clip_mask=m_chassis)

    # 6d. Optic housing panel seams & functional sensor slots
    modulate_stroke(canvas, [(166, 214), (308, 214)], gf, 2.0, closed=False, clip_mask=sil_mask)
    modulate_stroke(
        canvas,
        [(176, 214), (180, 193), (196, 186), (262, 186), (271, 196), (273, 214)],
        sf,
        1.5,
        closed=False,
        clip_mask=m_optic,
    )
    paint_layer(canvas, p["recess_dark"], poly_mask(rrect_pts(204, 205, 226, 208.5, 1.1)))
    paint_layer(canvas, p["recess_dark"], poly_mask(rrect_pts(291, 194, 294.5, 206, 1.0)))

    # 6e. Handguard long cooling slots (pure orthographic side profile)
    paint_layer(canvas, p["recess_dark"], poly_mask(rrect_pts(332, 223, 372, 226.8, 1.3)))
    paint_layer(canvas, p["recess_dark"], poly_mask(rrect_pts(222, 244, 254, 247.5, 1.2)))
    # Crisp vertical handguard front bevel crease
    modulate_stroke(canvas, [(397, 221), (397, 248)], sf, 1.6, closed=False, clip_mask=m_chassis)
    # Barrel root & collar soft shadow
    modulate_stroke(canvas, [(406, 229), (406, 241)], 0.72, 1.8, closed=False, clip_mask=m_barrel)
    modulate_stroke(canvas, [(427, 229), (427, 241)], 0.72, 1.8, closed=False, clip_mask=m_barrel)

    # 6f. Muzzle brake dark side gas port slot & structural shoulder seam
    paint_layer(canvas, p["recess_dark"], poly_mask(rrect_pts(444, 238, 476, 242.5, 1.3)))
    modulate_stroke(canvas, [(437, 223), (437, 247)], sf, 1.5, closed=False, clip_mask=m_muzzle)

    # 6g. Cheek rest & buttpad soft junction seams
    modulate_stroke(canvas, [(36, 212), (36, 290)], gf, 1.7, closed=False, clip_mask=sil_mask)
    modulate_stroke(canvas, [(41, 214), (158, 214)], sf, 1.4, closed=False, clip_mask=sil_mask)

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
        "transparent_regions": int(bg_cc - 1),  # 2 = exterior + single open trigger window
        "rgb_p10": np.percentile(rgb[mask_int], 10, axis=0).astype(int).tolist(),
        "rgb_p50": np.percentile(rgb[mask_int], 50, axis=0).astype(int).tolist(),
        "rgb_p90": np.percentile(rgb[mask_int], 90, axis=0).astype(int).tolist(),
    }


# ---------------------------------------------------------------------------
# Visual QA Sheets: v2 vs v3 Compare, Showcase, & Closeups
# ---------------------------------------------------------------------------


def build_v2_vs_v3_compare(v3_sand: Image.Image, out_path: Path):
    """Direct comparison of v2 (stubby foreshortened) vs v3 (strict 90-deg orthographic),
    plus aligned 512x512 aspect-ratio harmony check with LingxingBR.png & CSLR4.png.
    """
    v2_im = Image.open(V2_BACKUP).convert("RGBA") if V2_BACKUP.exists() else None
    lingxing = Image.open(REF_LINGXING).convert("RGBA") if REF_LINGXING.exists() else None
    cslr4 = Image.open(REF_CSLR4).convert("RGBA") if REF_CSLR4.exists() else None

    W, H = 1600, 980
    sheet = Image.new("RGBA", (W, H), (24, 27, 32, 255))
    d = ImageDraw.Draw(sheet)

    d.text(
        (24, 14),
        "v2 (Foreshortened Stubby 470x225, 2.09:1)  vs.  v3 (Strict 90-Deg Orthographic Sleek)  +  RimWorld Rifle Harmony",
        fill=(242, 245, 250, 255),
    )

    # Top half: Direct 1x native side-by-side (v2 left vs v3 right) on split Light/Soil bg
    panels = []
    if v2_im is not None:
        b2 = v2_im.getbbox()
        panels.append(
            (f"REJECTED v2 (Foreshortened 3/4 Oval Eye & Stubby Body | {b2[2]-b2[0]}x{b2[3]-b2[1]}, {(b2[2]-b2[0])/(b2[3]-b2[1]):.2f}:1)", v2_im, (195, 72, 72, 255))
        )
    b3 = v3_sand.getbbox()
    panels.append(
        (f"NEW v3 (Strict 90-Deg Orthographic Sleek Profile | {b3[2]-b3[0]}x{b3[3]-b3[1]}, {(b3[2]-b3[0])/(b3[3]-b3[1]):.2f}:1)", v3_sand, (82, 196, 118, 255))
    )

    pw = (W - 68) // len(panels)
    ph = 350
    for idx, (lbl, im, accent_col) in enumerate(panels):
        x0 = 24 + idx * (pw + 20)
        y0 = 46
        d.rounded_rectangle([x0, y0, x0 + pw, y0 + ph], radius=6, fill=(214, 218, 224, 255), outline=accent_col, width=2)
        d.rectangle([x0 + pw // 2, y0 + 30, x0 + pw - 2, y0 + ph - 2], fill=(92, 86, 68, 255))
        d.rectangle([x0 + 2, y0 + 2, x0 + pw - 2, y0 + 30], fill=(34, 38, 44, 255))
        d.text((x0 + 12, y0 + 8), lbl, fill=accent_col)
        # Draw native 1x centered inside panel (with subtle crosshair)
        cx, cy = x0 + pw // 2, y0 + 30 + (ph - 30) // 2
        d.line([(x0 + 20, cy), (x0 + pw - 20, cy)], fill=(140, 140, 140, 90), width=1)
        crop = im.crop(im.getbbox())
        sheet.alpha_composite(crop, (cx - crop.width // 2, cy - crop.height // 2))

    # Bottom half: 4-way 512x512 Canvas Aspect-Ratio & Silhouette Harmony Lineup
    y_bot = 420
    bh = 536
    d.rounded_rectangle([24, y_bot, W - 24, y_bot + bh], radius=6, fill=(208, 212, 218, 255), outline=(96, 102, 112, 255))
    d.text(
        (38, y_bot + 10),
        "512x512 Canvas Aspect-Ratio Harmony Audit (Identical Red 512x512 Frame + 96px In-Game Scale Below)",
        fill=(22, 24, 28, 255),
    )

    items = []
    if v2_im is not None:
        items.append(("v2 Stubby (2.09:1)", v2_im))
    items.append((f"v3 Orthographic ({(b3[2]-b3[0])/(b3[3]-b3[1]):.2f}:1)", v3_sand))
    if lingxing is not None:
        items.append(("LingxingBR (2.50:1)", lingxing))
    if cslr4 is not None:
        items.append(("CSLR4 (4.02:1)", cslr4))

    box_s = 320
    slot_w = (W - 72) // len(items)
    for i, (lbl, im) in enumerate(items):
        bx = 36 + i * slot_w + (slot_w - box_s) // 2
        by = y_bot + 42
        d.rectangle([bx, by, bx + box_s, by + box_s], fill=(226, 230, 234, 255))
        d.rectangle([bx + box_s // 2, by, bx + box_s, by + box_s], fill=(88, 84, 68, 255))
        d.rectangle([bx, by, bx + box_s, by + box_s], outline=(185, 62, 62, 220), width=1)
        d.line([(bx, by + box_s // 2), (bx + box_s, by + box_s // 2)], fill=(180, 68, 68, 120), width=1)
        d.line([(bx + box_s // 2, by), (bx + box_s // 2, by + box_s)], fill=(180, 68, 68, 120), width=1)
        th = im.resize((box_s, box_s), Image.Resampling.LANCZOS)
        sheet.alpha_composite(th, (bx, by))
        d.text((bx + 6, by + box_s + 6), lbl, fill=(22, 24, 28, 255))

        # 96px in-game thumbnail on RimWorld soil strip directly underneath
        sy = by + box_s + 32
        d.rounded_rectangle([bx + 40, sy, bx + box_s - 40, sy + 116], radius=4, fill=(84, 90, 68, 255), outline=(60, 66, 48, 255))
        im96 = im.resize((96, 96), Image.Resampling.LANCZOS)
        c96 = im96.crop(im96.getbbox())
        sheet.alpha_composite(c96, (bx + (box_s - c96.width) // 2, sy + (116 - c96.height) // 2))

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
        "Zhuhai Airshow Next-Gen Bullpup Smart Rifle (RimWorld 512x512 Strict 90-Deg Orthographic, Neon v3) - Multi-BG & Scale Showcase",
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
        d.text((1252, y4 + 38 + r_im.height + 4), "Procedural SandShow v3 (Strict 90-Deg Ortho)", fill=(32, 36, 42, 255))

    lineup = [("SmartRifle v3 (Sand)", sprites["sand_show"])]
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
        ("Trigger Guard & Two-Tone Grip", (184, 248, 304, 334)),
        ("Sleek Handguard & Muzzle Brake", (310, 210, 496, 264)),
    ]
    W, H = 1660, 1080
    sheet = Image.new("RGBA", (W, H), (26, 29, 34, 255))
    d = ImageDraw.Draw(sheet)
    d.text(
        (24, 14),
        "Key Landmark Magnified Inspection v3 (Strict 90-Deg Orthographic Pixel-Exact Audit across 3 Colorways)",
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
        build_v2_vs_v3_compare(sprites["sand_show"], BASE_DIR / "smart_rifle_v2_vs_v3_compare.png")
        print("Saved QA visual sheets to:", BASE_DIR)

    return metrics_report


def main():
    parser = argparse.ArgumentParser(description="Generate Next-Gen Bullpup Smart Rifle RimWorld textures (v3).")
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
