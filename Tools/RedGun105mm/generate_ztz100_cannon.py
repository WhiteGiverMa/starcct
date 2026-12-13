"""Deterministic procedural texture generator for ZTZ-100 105mm Smoothbore Mech Handheld Tank Cannon.

Final release (Option 2: Transparent Truss Cutout Cradle, 3 color variants):
  - ZTZ100_105mm_BlackIron.png   (1024x1024 RGBA, DMS matte black-iron + soft highlight + =⭐=)
  - ZTZ100_105mm_GreenCamo.png   (1024x1024 RGBA, matte forest-green digital camo + =⭐=)
  - ZTZ100_105mm_ParadeCamo.png  (1024x1024 RGBA, ZTZ-100 parade sand-green digital camo + =⭐=)
Cultural-logo base plates (same lighting/camo/grain/cutout, emblem step skipped):
  - ZTZ100_105mm_BlackIron_NoEmblem.png
  - ZTZ100_105mm_GreenCamo_NoEmblem.png
  - ZTZ100_105mm_ParadeCamo_NoEmblem.png

Design & Quality Specifications:
  - 4x SSAA (4096x4096) vector synthesis -> Lanczos RGB + INTER_AREA Alpha -> 1024x1024 RGBA.
  - Outer silhouette bold black outline (~8.2px @1024); inner truss cutout crisp outline (~4.2px @1024).
  - Zero internal black lines: DMS Justice Gavel (2A46) grey-value seams & RH120L55 flat tonal blockwork.
  - Same-layer military stencil `=⭐=` emblem baked into shroud albedo before unified facet lighting & grain.
  - RimWorld black-matted AA invariants: transparent RGB == (0,0,0), semi-transparent RGB == (0,0,0).
  - Strictly deterministic (fixed PRNG seeds, byte-identical across independent runs).

Requires Python 3.13+ with NumPy, SciPy, OpenCV, and Pillow.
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

DEFAULT_OUT_DIR = Path(
    r"C:\Users\A1337\AppData\Local\Temp\opencode\ztz100_cannon\final"
)
REF_2A46 = Path(
    r"G:\dev\starcct\Ref\DMS-AncientCorps\Textures\Things\Weapons\DMS_Weapon_2A46.png"
)
REF_RH120 = Path(
    r"G:\dev\starcct\Ref\DMS-Legion\Content\Textures\Weapons\DMSL_Weapon_RH120L55\DMSL_Weapon_RH120L55.png"
)
REF_NRF = Path(
    r"G:\dev\starcct\Ref\DMS-Legion\Content\Textures\Weapons\DMSL_Weapon_Type59_100mmgun_NorthRedFlag\DMSL_Weapon_NorthRedFlag.png"
)

OUT_SIZE = 1024
SS = 4096
K = SS / OUT_SIZE  # 4.0

# Tight Y-band for exact distance transforms (weapon spans y=415..596 in design coords;
# keeping y=360..660 leaves >55px margin, far exceeding 8.2px outline radius -> bit-exact & 3.4x faster)
DT_Y0 = int(360 * K)
DT_Y1 = int(660 * K)

VARIANTS = [
    ("black_iron", "ZTZ100_105mm_BlackIron.png"),
    ("green_camo", "ZTZ100_105mm_GreenCamo.png"),
    ("parade_camo", "ZTZ100_105mm_ParadeCamo.png"),
]

NO_EMBLEM_VARIANTS = [
    ("black_iron", "ZTZ100_105mm_BlackIron_NoEmblem.png"),
    ("green_camo", "ZTZ100_105mm_GreenCamo_NoEmblem.png"),
    ("parade_camo", "ZTZ100_105mm_ParadeCamo_NoEmblem.png"),
]


# ---------------------------------------------------------------------------
# Vector & Matte Shading Primitives (design space: 0..1024)
# ---------------------------------------------------------------------------


def _S(pts, k: float = K) -> np.ndarray:
    arr = np.asarray(pts, dtype=np.float64) * k * 16.0
    return np.round(arr).astype(np.int32)


def poly_mask(pts, ss: int = SS, k: float = K) -> np.ndarray:
    m = np.zeros((ss, ss), dtype=np.uint8)
    cv2.fillPoly(m, [_S(pts, k)], 255, lineType=cv2.LINE_AA, shift=4)
    return m


def rect_pts(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def star5_pts(cx, cy, r_outer, r_inner, angle_deg=-90.0):
    pts = []
    for i in range(10):
        ang = math.radians(angle_deg + i * 36.0)
        r = r_outer if i % 2 == 0 else r_inner
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    return pts


def paint_layer(canvas: np.ndarray, fill, mask_u8: np.ndarray, opacity: float = 1.0):
    a = ((mask_u8.astype(np.float32) / 255.0) * opacity)[:, :, None]
    if isinstance(fill, (tuple, list)):
        col = np.array(fill, dtype=np.float32)[None, None, :]
        canvas[:] = canvas * (1.0 - a) + col * a
    else:
        canvas[:] = canvas * (1.0 - a) + fill * a


def modulate_layer(canvas: np.ndarray, factor: float, mask_u8: np.ndarray):
    a = (mask_u8.astype(np.float32) / 255.0)[:, :, None]
    canvas[:] = canvas * (1.0 - a + a * factor)


def stroke_poly(
    canvas: np.ndarray,
    pts,
    color,
    width_design: float,
    closed: bool = True,
    clip_mask=None,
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
    clip_mask=None,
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


def dms_barrel_shade_mult(
    y_top: float, y_bot: float, top_gain=1.08, bot_dark=0.80
) -> np.ndarray:
    """Flat-leaning, ultra-gentle DMS matte cylinder lighting (zero plastic glare)."""
    ys = np.arange(SS, dtype=np.float32) / K
    t = np.clip((ys - y_top) / max(0.5, y_bot - y_top), 0.0, 1.0)
    upper_lift = (top_gain - 1.0) * np.exp(-0.5 * ((t - 0.26) / 0.34) ** 2)
    lower_roll = (1.0 - bot_dark) * (np.clip((t - 0.56) / 0.44, 0.0, 1.0) ** 1.35)
    top_soft = 0.04 * (1.0 - np.clip(t / 0.10, 0.0, 1.0))
    mult = 1.0 + upper_lift - lower_roll - top_soft
    return mult[:, None, None]


def make_subtle_grain(seed: int = 99100, strength: float = 1.5) -> np.ndarray:
    rng = np.random.default_rng(seed)
    small = rng.normal(0.0, strength, size=(512, 512)).astype(np.float32)
    small = np.clip(small, -strength * 2.0, strength * 2.0)
    up = cv2.resize(small, (SS, SS), interpolation=cv2.INTER_LINEAR)
    return up[:, :, None]


def make_digital_camo_layer(palette, x0, x1, y0, y1, seed=100105) -> np.ndarray:
    rng = np.random.default_rng(seed)
    canvas = np.zeros((SS, SS, 3), dtype=np.float32)
    canvas[:, :, :] = np.array(palette[0], dtype=np.float32)

    tiers = [
        (58, 18, [1, 2, 3, 1, 2, 4], 24),
        (32, 11, [1, 2, 3, 4, 0, 2], 30),
    ]
    for bw, bh, choices, count in tiers:
        for _ in range(count):
            cx = float(rng.integers(int(x0) - 10, int(x1) + 10))
            cy = float(rng.integers(int(y0) - 4, int(y1) + 4))
            gx = round(cx / 10.0) * 10.0
            gy = round(cy / 6.0) * 6.0
            w = round((bw * (0.8 + 0.45 * float(rng.random()))) / 10.0) * 10.0
            h = round((bh * (0.8 + 0.40 * float(rng.random()))) / 6.0) * 6.0
            col = palette[int(choices[int(rng.integers(0, len(choices)))])]
            ix0 = max(0, int(round(gx * K)))
            iy0 = max(0, int(round(gy * K)))
            ix1 = min(SS, int(round((gx + w) * K)))
            iy1 = min(SS, int(round((gy + h) * K)))
            if ix1 > ix0 and iy1 > iy0:
                canvas[iy0:iy1, ix0:ix1, :] = col
    return canvas


# ---------------------------------------------------------------------------
# Color Schemes (Calibrated to DMS 2A46 / RH120L55 / NorthRedFlag)
# ---------------------------------------------------------------------------


SCHEMES = {
    "black_iron": {
        "label": "A: DMS Black-Iron (=Star=)",
        "mode": "solid",
        "base_mid": (68, 71, 76),
        "base_hi": (110, 114, 121),
        "base_dark": (46, 49, 54),
        "chassis_mid": (44, 47, 52),
        "chassis_dark": (28, 30, 34),
        "accent_light": (124, 129, 136),
        "accent_mid": (86, 90, 96),
        "slot_dark": (18, 20, 23),
        "optic_body": (54, 58, 64),
        "optic_lens": (24, 30, 36),
        "optic_glint": (92, 114, 128),
        "emblem_red": (164, 46, 42),
        "emblem_trim": (182, 152, 84),
    },
    "green_camo": {
        "label": "B: DMS Forest-Green Digital Camo (=Star=)",
        "mode": "camo",
        "base_mid": (84, 92, 72),
        "base_hi": (106, 114, 90),
        "base_dark": (50, 56, 44),
        "chassis_mid": (48, 52, 46),
        "chassis_dark": (30, 33, 29),
        "accent_light": (118, 124, 108),
        "accent_mid": (86, 92, 78),
        "slot_dark": (18, 20, 18),
        "optic_body": (52, 57, 49),
        "optic_lens": (24, 28, 26),
        "optic_glint": (88, 110, 106),
        "camo_palette": [
            (84, 93, 71),
            (68, 77, 58),
            (100, 107, 86),
            (58, 63, 52),
            (92, 96, 76),
        ],
        "emblem_red": (162, 46, 42),
        "emblem_trim": (182, 150, 82),
    },
    "parade_camo": {
        "label": "C: ZTZ-100 Sand-Green Digital Camo (=Star=)",
        "mode": "camo",
        "base_mid": (118, 112, 92),
        "base_hi": (138, 132, 112),
        "base_dark": (72, 69, 57),
        "chassis_mid": (54, 53, 47),
        "chassis_dark": (34, 34, 30),
        "accent_light": (124, 121, 108),
        "accent_mid": (92, 90, 78),
        "slot_dark": (19, 19, 17),
        "optic_body": (60, 59, 52),
        "optic_lens": (24, 27, 25),
        "optic_glint": (92, 108, 108),
        "camo_palette": [
            (118, 112, 92),
            (132, 127, 110),
            (96, 102, 83),
            (78, 86, 64),
            (66, 71, 56),
        ],
        "emblem_red": (158, 44, 40),
        "emblem_trim": (176, 146, 80),
    },
}


# ---------------------------------------------------------------------------
# Main Cannon Builder (Final Option 2: Transparent Truss Cutout Cradle)
# ---------------------------------------------------------------------------


def build_ztz100_cannon(scheme_key: str, include_emblem: bool = True) -> Image.Image:
    s = SCHEMES[scheme_key]

    breech_outer = [
        (38, 464),
        (178, 464),
        (178, 456),
        (222, 456),
        (222, 566),
        (178, 566),
        (178, 560),
        (38, 560),
        (38, 524),
        (56, 524),
        (56, 502),
        (38, 502),
    ]
    top_rail = [(78, 444), (246, 444), (246, 458), (78, 458)]
    top_optic_box = [(126, 424), (206, 424), (214, 432), (214, 446), (126, 446)]
    top_lrf = [(214, 434), (252, 434), (252, 450), (214, 450)]
    shroud_outer = [
        (220, 448),
        (366, 453),
        (414, 474),
        (414, 548),
        (370, 564),
        (220, 564),
    ]
    cradle_outer = [
        (92, 558),
        (376, 558),
        (414, 544),
        (464, 544),
        (528, 534),
        (532, 544),
        (486, 580),
        (248, 580),
        (236, 588),
        (196, 588),
        (184, 578),
        (126, 578),
        (118, 586),
        (98, 586),
        (92, 578),
    ]
    cutout_poly = [(382, 560), (418, 544), (494, 544), (474, 560)]
    root_collar = [
        (408, 476),
        (456, 478),
        (466, 486),
        (466, 538),
        (456, 546),
        (408, 548),
    ]
    barrel_main = [(462, 486), (958, 492), (958, 532), (462, 538)]
    mrs_mount = [(908, 480), (944, 480), (950, 486), (950, 494), (902, 494), (902, 486)]
    muzzle_collar = [
        (954, 488),
        (992, 488),
        (996, 492),
        (996, 532),
        (992, 536),
        (954, 536),
    ]
    muzzle_lip = [(992, 495), (1000, 495), (1000, 529), (992, 529)]

    # Unified outer silhouette with true transparent truss cutout window punched cleanly
    sil_parts = [
        breech_outer,
        top_rail,
        top_optic_box,
        top_lrf,
        shroud_outer,
        cradle_outer,
        root_collar,
        barrel_main,
        mrs_mount,
        muzzle_collar,
        muzzle_lip,
    ]
    sil_mask = np.zeros((SS, SS), dtype=np.uint8)
    for pts in sil_parts:
        sil_mask = np.maximum(sil_mask, poly_mask(pts))

    hole_mask = poly_mask(cutout_poly)
    sil_mask = np.minimum(sil_mask, 255 - hole_mask)

    canvas = np.zeros((SS, SS, 3), dtype=np.float32)

    camo_barrel_tex = None
    camo_shroud_tex = None
    if s["mode"] == "camo":
        camo_barrel_tex = make_digital_camo_layer(
            s["camo_palette"], 460, 962, 480, 544, seed=100105
        )
        camo_shroud_tex = make_digital_camo_layer(
            s["camo_palette"], 36, 468, 440, 570, seed=100205
        )

    # (A) Lower Cradle Rail
    m_cradle = poly_mask(cradle_outer)
    paint_layer(canvas, s["chassis_mid"], m_cradle)
    paint_layer(
        canvas,
        s["chassis_dark"],
        np.minimum(poly_mask(rect_pts(92, 570, 532, 590)), m_cradle),
    )
    paint_layer(canvas, s["slot_dark"], poly_mask(rect_pts(132, 560, 174, 566)))
    paint_layer(
        canvas,
        s["slot_dark"],
        np.minimum(poly_mask(rect_pts(318, 562, 344, 567)), m_cradle),
    )
    paint_layer(
        canvas,
        s["slot_dark"],
        np.minimum(poly_mask(rect_pts(352, 562, 372, 567)), m_cradle),
    )

    # (B) Rear Breech Assembly (RH120L55 flat tonal blockwork)
    m_breech = poly_mask(breech_outer)
    if s["mode"] == "camo":
        paint_layer(
            canvas,
            camo_shroud_tex * 0.55 + np.array(s["base_dark"], dtype=np.float32) * 0.45,
            m_breech,
        )
    else:
        paint_layer(canvas, s["chassis_mid"], m_breech)

    paint_layer(
        canvas,
        s["base_mid"],
        np.minimum(poly_mask(rect_pts(38, 464, 178, 480)), m_breech),
    )
    paint_layer(
        canvas,
        s["chassis_dark"],
        np.minimum(poly_mask(rect_pts(38, 544, 178, 560)), m_breech),
    )
    paint_layer(canvas, s["chassis_dark"], poly_mask(rect_pts(56, 492, 146, 532)))
    paint_layer(canvas, s["base_mid"], poly_mask(rect_pts(64, 498, 134, 514)))
    paint_layer(canvas, s["slot_dark"], poly_mask(rect_pts(112, 514, 140, 520)))
    paint_layer(canvas, s["slot_dark"], poly_mask(rect_pts(134, 504, 140, 528)))
    paint_layer(canvas, s["slot_dark"], poly_mask(rect_pts(82, 522, 108, 544)))
    paint_layer(canvas, s["accent_light"], poly_mask(rect_pts(154, 484, 162, 540)))
    paint_layer(canvas, s["accent_light"], poly_mask(rect_pts(150, 484, 166, 489)))
    paint_layer(canvas, s["accent_light"], poly_mask(rect_pts(150, 535, 166, 540)))
    paint_layer(canvas, s["slot_dark"], poly_mask(rect_pts(168, 518, 177, 524)))

    m_trun_col = np.minimum(poly_mask(rect_pts(180, 456, 222, 566)), m_breech)
    paint_layer(canvas, s["accent_mid"], m_trun_col)
    paint_layer(
        canvas,
        s["base_dark"],
        np.minimum(poly_mask(rect_pts(180, 456, 222, 466)), m_trun_col),
    )
    paint_layer(
        canvas,
        s["chassis_dark"],
        np.minimum(poly_mask(rect_pts(180, 554, 222, 566)), m_trun_col),
    )
    modulate_stroke(canvas, [(180, 464), (180, 560)], 0.80, 2.2, closed=False)

    cx_t, cy_t, r_t = 201.0, 511.0, 14.5
    m_disc = np.zeros((SS, SS), dtype=np.uint8)
    cv2.circle(
        m_disc,
        (int(round(cx_t * K)), int(round(cy_t * K))),
        int(round(r_t * K)),
        255,
        -1,
        cv2.LINE_AA,
    )
    paint_layer(canvas, s["accent_light"], m_disc)
    stroke_poly(
        canvas,
        [(cx_t - 10.5, cy_t + 10.5), (cx_t + 10.5, cy_t - 10.5)],
        s["chassis_mid"],
        4.2,
        closed=False,
        clip_mask=m_disc,
    )

    # (C) Sleek Top Unmanned Electro-Optical FCS Bridge
    m_rail_top = poly_mask(top_rail)
    paint_layer(canvas, s["chassis_dark"], m_rail_top)
    paint_layer(
        canvas,
        s["base_mid"],
        np.minimum(poly_mask(rect_pts(78, 444, 246, 450)), m_rail_top),
    )
    paint_layer(canvas, s["slot_dark"], poly_mask(rect_pts(94, 452, 166, 459)))

    m_opt = poly_mask(top_optic_box)
    paint_layer(canvas, s["optic_body"], m_opt)
    paint_layer(
        canvas,
        s["base_hi"] if s["mode"] == "solid" else s["accent_mid"],
        np.minimum(poly_mask(rect_pts(126, 424, 214, 431)), m_opt),
    )
    paint_layer(
        canvas,
        s["chassis_dark"],
        poly_mask([(148, 432), (186, 432), (186, 443), (160, 443)]),
    )
    paint_layer(canvas, s["optic_lens"], poly_mask(rect_pts(192, 429, 208, 443)))
    paint_layer(canvas, s["optic_glint"], poly_mask(rect_pts(195, 431, 202, 435)))

    m_lrf = poly_mask(top_lrf)
    paint_layer(canvas, s["accent_mid"], m_lrf)
    paint_layer(
        canvas,
        s["chassis_dark"],
        np.minimum(poly_mask(rect_pts(214, 444, 252, 450)), m_lrf),
    )
    paint_layer(canvas, s["optic_lens"], poly_mask(rect_pts(238, 437, 248, 445)))

    # (D) Main 105mm Smoothbore Barrel + Root Collar + Muzzle (2A46 grey-value seams)
    m_barrel = poly_mask(barrel_main)
    m_root = poly_mask(root_collar)
    m_muz = poly_mask(muzzle_collar)
    m_lip = poly_mask(muzzle_lip)
    m_mrs = poly_mask(mrs_mount)

    barrel_albedo = np.zeros((SS, SS, 3), dtype=np.float32)
    if s["mode"] == "camo":
        paint_layer(barrel_albedo, camo_barrel_tex, m_barrel)
        paint_layer(barrel_albedo, s["base_mid"], m_root)
        muz_col = s["base_mid"] if scheme_key == "parade_camo" else s["chassis_mid"]
        paint_layer(barrel_albedo, muz_col, m_muz)
    else:
        paint_layer(barrel_albedo, s["base_mid"], m_barrel)
        paint_layer(barrel_albedo, s["accent_mid"], m_root)
        paint_layer(barrel_albedo, s["base_dark"], m_muz)
    paint_layer(barrel_albedo, s["chassis_dark"], m_lip)
    paint_layer(barrel_albedo, s["chassis_mid"], m_mrs)

    m_bar_all = np.maximum.reduce([m_barrel, m_root, m_muz, m_lip, m_mrs])
    if s["mode"] == "solid":
        bar_light = dms_barrel_shade_mult(484, 540, top_gain=1.24, bot_dark=0.62)
    else:
        bar_light = dms_barrel_shade_mult(484, 540, top_gain=1.18, bot_dark=0.68)
    paint_layer(canvas, np.clip(barrel_albedo * bar_light, 0, 255), m_bar_all)

    modulate_stroke(
        canvas, [(455, 478), (455, 546)], 0.78, 2.4, closed=False, clip_mask=m_root
    )
    modulate_stroke(
        canvas, [(464, 486), (464, 538)], 0.70, 3.6, closed=False, clip_mask=m_bar_all
    )
    modulate_stroke(
        canvas, [(468, 488), (468, 536)], 1.12, 2.0, closed=False, clip_mask=m_barrel
    )
    for rx in (648.0, 814.0):
        modulate_stroke(
            canvas, [(rx, 486), (rx, 538)], 0.72, 3.8, closed=False, clip_mask=m_barrel
        )
        modulate_stroke(
            canvas,
            [(rx - 2.8, 488), (rx - 2.8, 536)],
            0.90,
            1.8,
            closed=False,
            clip_mask=m_barrel,
        )
        modulate_stroke(
            canvas,
            [(rx + 3.0, 488), (rx + 3.0, 536)],
            1.12,
            1.8,
            closed=False,
            clip_mask=m_barrel,
        )
    modulate_stroke(
        canvas, [(902, 493), (950, 493)], 0.75, 2.2, closed=False, clip_mask=m_bar_all
    )
    modulate_stroke(
        canvas, [(955, 488), (955, 536)], 0.70, 3.4, closed=False, clip_mask=m_bar_all
    )
    modulate_stroke(
        canvas, [(959, 490), (959, 534)], 1.12, 1.8, closed=False, clip_mask=m_muz
    )
    modulate_stroke(
        canvas, [(992, 491), (992, 533)], 0.72, 2.6, closed=False, clip_mask=m_bar_all
    )

    # (E) ZTZ-100 Polygonal Faceted Shroud + Same-Layer Painted `=⭐=` Emblem
    m_shroud = poly_mask(shroud_outer)
    shroud_albedo = np.zeros((SS, SS, 3), dtype=np.float32)
    if s["mode"] == "camo":
        shroud_albedo[:] = camo_shroud_tex
    else:
        shroud_albedo[:, :, :] = np.array(s["base_mid"], dtype=np.float32)

    ecx, ecy = 304.0, 506.0
    if include_emblem:
        star_r_out, star_r_in = 21.0, 8.4
        bar_h, bar_gap, bar_in_x, bar_out_x = 4.8, 4.4, 24.5, 57.0
        emblem_opacity = 0.90

        for side in (-1.0, 1.0):
            for dy in (-bar_gap - bar_h * 0.5, bar_gap + bar_h * 0.5):
                y_t = ecy + dy - bar_h * 0.5
                y_b = ecy + dy + bar_h * 0.5
                if side < 0:
                    pts_bar = [
                        (ecx - bar_out_x + 3.5, y_t),
                        (ecx - bar_in_x, y_t),
                        (ecx - bar_in_x + 2.0, y_b),
                        (ecx - bar_out_x, y_b),
                    ]
                else:
                    pts_bar = [
                        (ecx + bar_in_x, y_t),
                        (ecx + bar_out_x, y_t),
                        (ecx + bar_out_x - 3.5, y_b),
                        (ecx + bar_in_x - 2.0, y_b),
                    ]
                paint_layer(
                    shroud_albedo,
                    s["emblem_red"],
                    poly_mask(pts_bar),
                    opacity=emblem_opacity,
                )
                stroke_poly(
                    shroud_albedo,
                    [pts_bar[0], pts_bar[1]],
                    s["emblem_trim"],
                    1.0,
                    closed=False,
                    opacity=0.72,
                )

        s_pts = star5_pts(ecx, ecy + 1.0, star_r_out, star_r_in, angle_deg=-90.0)
        paint_layer(
            shroud_albedo, s["emblem_red"], poly_mask(s_pts), opacity=emblem_opacity
        )
        stroke_poly(
            shroud_albedo, s_pts, s["emblem_trim"], 1.3, closed=True, opacity=0.80
        )

    facet_top = [(220, 448), (366, 453), (414, 474), (414, 482), (358, 466), (220, 466)]
    facet_bot = [(220, 546), (362, 546), (414, 536), (414, 548), (370, 564), (220, 564)]
    ys_d = np.arange(SS, dtype=np.float32) / K
    t_s = np.clip((ys_d - 448.0) / (564.0 - 448.0), 0.0, 1.0)
    ambient_v = (1.06 - 0.14 * t_s)[:, None]
    light_map = np.full((SS, SS), 1.00, dtype=np.float32)
    m_ftop = poly_mask(facet_top).astype(np.float32) / 255.0
    m_fbot = poly_mask(facet_bot).astype(np.float32) / 255.0
    f_top_gain = 1.26 if s["mode"] == "solid" else 1.20
    f_bot_gain = 0.64 if s["mode"] == "solid" else 0.70
    light_map = light_map * (1.0 - m_ftop) + f_top_gain * m_ftop
    light_map = light_map * (1.0 - m_fbot) + f_bot_gain * m_fbot
    light_map = light_map * ambient_v
    xs_d = np.arange(SS, dtype=np.float32) / K
    nose_t = np.clip((xs_d - 358.0) / (414.0 - 358.0), 0.0, 1.0)
    light_map = light_map * (1.0 - 0.10 * nose_t)[None, :]

    paint_layer(
        canvas, np.clip(shroud_albedo * light_map[:, :, None], 0, 255), m_shroud
    )
    modulate_stroke(
        canvas, [(222, 466), (358, 466), (412, 482)], 1.12, 2.4, closed=False, clip_mask=m_shroud
    )
    modulate_stroke(
        canvas, [(222, 546), (362, 546), (412, 536)], 0.82, 2.4, closed=False, clip_mask=m_shroud
    )
    modulate_stroke(canvas, [(221, 452), (221, 562)], 0.70, 3.2, closed=False)
    modulate_stroke(canvas, [(412, 474), (412, 548)], 0.72, 3.6, closed=False)
    for lx in (240.0, 252.0, 264.0):
        modulate_stroke(
            canvas,
            [(lx, 550), (lx + 4.5, 560)],
            0.58,
            2.8,
            closed=False,
            clip_mask=m_shroud,
        )

    grain = make_subtle_grain(seed=99100, strength=1.5)
    canvas[:] = np.clip(canvas + grain, 0, 255)

    # --- Fast Band-Restricted Distance-Field Outer (8.2px) & Inner Cutout (4.2px) Outlines ---
    OUTLINE_OUTER = 8.2
    OUTLINE_INNER = 4.2
    aa_half = 0.65

    alpha_f = np.zeros((SS, SS), dtype=np.float32)
    solid_band = sil_mask[DT_Y0:DT_Y1, :] >= 128
    hole_band = hole_mask[DT_Y0:DT_Y1, :] >= 128
    filled_band = solid_band | hole_band

    dist_ext = distance_transform_edt(~filled_band) / K
    dist_in_hole = distance_transform_edt(hole_band) / K

    alpha_ext = np.clip(
        (OUTLINE_OUTER + aa_half - dist_ext) / (2.0 * aa_half), 0.0, 1.0
    )
    alpha_hole = np.clip(
        (OUTLINE_INNER + aa_half - dist_in_hole) / (2.0 * aa_half), 0.0, 1.0
    )
    alpha_f[DT_Y0:DT_Y1, :] = np.where(hole_band, alpha_hole, alpha_ext)

    sil_a = sil_mask.astype(np.float32) / 255.0
    rgb_final = canvas * sil_a[:, :, None]

    rgb_ss = np.clip(np.round(rgb_final), 0, 255).astype(np.uint8)
    a_ss = np.clip(np.round(alpha_f * 255.0), 0, 255).astype(np.uint8)

    out_rgb = np.array(
        Image.fromarray(rgb_ss, mode="RGB").resize(
            (OUT_SIZE, OUT_SIZE), Image.Resampling.LANCZOS
        ),
        dtype=np.uint8,
    )
    out_a = cv2.resize(a_ss, (OUT_SIZE, OUT_SIZE), interpolation=cv2.INTER_AREA)

    # RimWorld black-matted AA hard invariants
    out_rgb[out_a < 255] = 0
    return Image.fromarray(np.dstack([out_rgb, out_a]), mode="RGBA")


def inspect_sprite(im: Image.Image) -> dict:
    arr = np.array(im)
    rgb = arr[:, :, :3]
    a = arr[:, :, 3]
    trans_nz = int(np.any(rgb[a == 0] != 0, axis=-1).sum())
    semi_nz = int(np.any(rgb[(a > 0) & (a < 255)] != 0, axis=-1).sum())
    semi_px = int(((a > 0) & (a < 255)).sum())
    ys, xs = np.where(a > 0)
    bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
    cc_any, _ = cv2.connectedComponents((a > 0).astype(np.uint8))
    cc_solid, _ = cv2.connectedComponents((a >= 128).astype(np.uint8))
    bg_cc, _ = cv2.connectedComponents((a == 0).astype(np.uint8))
    mask_int = (a == 255) & (rgb.max(axis=2) >= 25)
    return {
        "size": list(im.size),
        "bbox": bbox,
        "bbox_wh": [bbox[2] - bbox[0] + 1, bbox[3] - bbox[1] + 1],
        "trans_rgb_nonzero": trans_nz,
        "semi_nonblack": semi_nz,
        "semi_px": semi_px,
        "cc_alpha_gt_0": int(cc_any - 1),
        "cc_alpha_ge_128": int(cc_solid - 1),
        "transparent_regions": int(
            bg_cc - 1
        ),  # 2 = exterior + intentional truss cutout window
        "rgb_p10": np.percentile(rgb[mask_int], 10, axis=0).astype(int).tolist(),
        "rgb_p50": np.percentile(rgb[mask_int], 50, axis=0).astype(int).tolist(),
        "rgb_p90": np.percentile(rgb[mask_int], 90, axis=0).astype(int).tolist(),
    }


def build_final_showcase(sprites: dict[str, Image.Image], out_path: Path):
    ref_2a46 = Image.open(REF_2A46).convert("RGBA") if REF_2A46.exists() else None
    ref_rh120 = Image.open(REF_RH120).convert("RGBA") if REF_RH120.exists() else None
    ref_nrf = Image.open(REF_NRF).convert("RGBA") if REF_NRF.exists() else None

    entries = [
        (
            "FINAL A: ZTZ100_105mm_BlackIron.png (DMS Matte Black-Iron)",
            sprites["black_iron"],
        ),
        (
            "FINAL B: ZTZ100_105mm_GreenCamo.png (Forest-Green Digital Camo)",
            sprites["green_camo"],
        ),
        (
            "FINAL C: ZTZ100_105mm_ParadeCamo.png (ZTZ-100 Sand-Green Camo)",
            sprites["parade_camo"],
        ),
    ]
    if ref_2a46:
        entries.append(("REF: DMS Justice Gavel (2A46, drawSize=4)", ref_2a46))
    if ref_rh120:
        entries.append(
            ("REF: DMS-L Freedom Right Hand (RH120L55, drawSize=5.5)", ref_rh120)
        )
    if ref_nrf:
        entries.append(("REF: DMS-L New October (NorthRedFlag, drawSize=4)", ref_nrf))

    W = 1620
    row_h = 225
    H = len(entries) * row_h + 230
    sheet = Image.new("RGBA", (W, H), (28, 31, 35, 255))
    draw = ImageDraw.Draw(sheet)

    col_w = 790
    for idx, (title, im) in enumerate(entries):
        y0 = 16 + idx * row_h
        draw.rectangle(
            [16, y0, 16 + col_w, y0 + row_h - 12],
            fill=(214, 218, 222, 255),
            outline=(90, 95, 102, 255),
        )
        draw.text((28, y0 + 8), title + "  [Light UI]", fill=(22, 24, 28, 255))
        rx0 = 16 + col_w + 8
        draw.rectangle(
            [rx0, y0, rx0 + col_w, y0 + row_h - 12],
            fill=(96, 89, 72, 255),
            outline=(64, 60, 48, 255),
        )
        draw.text(
            (rx0 + 12, y0 + 8),
            title + "  [RimWorld Terrain]",
            fill=(236, 232, 220, 255),
        )

        crop = im.crop(im.getbbox())
        sc = min((col_w - 40) / crop.width, (row_h - 52) / crop.height)
        resized = crop.resize(
            (max(1, int(round(crop.width * sc))), max(1, int(round(crop.height * sc)))),
            Image.Resampling.LANCZOS,
        )
        py = y0 + 30 + (row_h - 42 - resized.height) // 2
        sheet.alpha_composite(resized, (16 + (col_w - resized.width) // 2, py))
        sheet.alpha_composite(resized, (rx0 + (col_w - resized.width) // 2, py))

    by0 = 16 + len(entries) * row_h + 6
    draw.rectangle(
        [16, by0, W - 16, H - 14], fill=(86, 94, 68, 255), outline=(54, 60, 44, 255)
    )
    draw.text(
        (28, by0 + 8),
        "In-Game Scale Preview (Top: drawSize=4.5 @ 64px/tile = 288px | Bottom: 50% zoom-out = 144px)",
        fill=(242, 240, 230, 255),
    )

    scale_items = [
        ("A: BlackIron", sprites["black_iron"]),
        ("B: GreenCamo", sprites["green_camo"]),
        ("C: ParadeCamo", sprites["parade_camo"]),
    ]
    if ref_2a46:
        scale_items.append(("REF: 2A46", ref_2a46))
    if ref_rh120:
        scale_items.append(("REF: RH120L55", ref_rh120))

    slot_w = (W - 48) // len(scale_items)
    for i, (lbl, im) in enumerate(scale_items):
        sx = 24 + i * slot_w
        draw.text((sx + 10, by0 + 30), lbl, fill=(238, 236, 226, 255))
        im_big = im.resize((288, 288), Image.Resampling.LANCZOS)
        c_big = im_big.crop(im_big.getbbox())
        sheet.alpha_composite(
            c_big,
            (sx + (slot_w - c_big.width) // 2, by0 + 54 + (70 - c_big.height) // 2),
        )
        im_sm = im.resize((144, 144), Image.Resampling.LANCZOS)
        c_sm = im_sm.crop(im_sm.getbbox())
        sheet.alpha_composite(
            c_sm, (sx + (slot_w - c_sm.width) // 2, by0 + 138 + (42 - c_sm.height) // 2)
        )

    sheet.convert("RGB").save(out_path)


def main():
    parser = argparse.ArgumentParser(
        description="Generate ZTZ-100 105mm handheld tank cannon textures."
    )
    parser.add_argument(
        "--out", type=Path, default=DEFAULT_OUT_DIR, help="Output directory"
    )
    parser.add_argument(
        "--no-showcase", action="store_true", help="Skip generating showcase sheet"
    )
    args = parser.parse_args()

    out_dir: Path = args.out
    out_dir.mkdir(parents=True, exist_ok=True)

    sprites = {}
    report = {}
    for key, fname in VARIANTS:
        im = build_ztz100_cannon(key, include_emblem=True)
        p = out_dir / fname
        im.save(p)
        sha = hashlib.sha256(p.read_bytes()).hexdigest()
        metrics = inspect_sprite(im)
        metrics["sha256"] = sha
        report[fname] = metrics
        sprites[key] = im
        print(
            f"[{fname}] bbox={metrics['bbox']} trans_nz={metrics['trans_rgb_nonzero']} "
            f"semi_nonblack={metrics['semi_nonblack']} cc={metrics['cc_alpha_gt_0']}/{metrics['cc_alpha_ge_128']} "
            f"bg_regions={metrics['transparent_regions']} sha256={sha[:16]}..."
        )
    for key, fname in NO_EMBLEM_VARIANTS:
        im = build_ztz100_cannon(key, include_emblem=False)
        p = out_dir / fname
        im.save(p)
        sha = hashlib.sha256(p.read_bytes()).hexdigest()
        metrics = inspect_sprite(im)
        metrics["sha256"] = sha
        report[fname] = metrics
        print(
            f"[{fname}] bbox={metrics['bbox']} trans_nz={metrics['trans_rgb_nonzero']} "
            f"semi_nonblack={metrics['semi_nonblack']} cc={metrics['cc_alpha_gt_0']}/{metrics['cc_alpha_ge_128']} "
            f"bg_regions={metrics['transparent_regions']} sha256={sha[:16]}..."
        )

    if not args.no_showcase:
        showcase_p = out_dir / "ztz100_final_showcase.png"
        build_final_showcase(sprites, showcase_p)
        print("Saved showcase:", showcase_p)

    (out_dir / "texture_metrics.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
