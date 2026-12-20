"""Oracle Carbon Final | Next-Gen Bullpup Smart Rifle (RimWorld 1.7 / DMS 512x512 RGBA).

Deterministic procedural 2D vector texture generator unifying:
  1. Faithful Zhuhai Airshow prototype silhouette & key structural landmarks
     (informed by CCTV near-side 0095s, 01/03/04 frames, and Astra v2 proportions)
     in strict 90-degree orthographic side projection (+x muzzle, coaxial y=234.5).
  2. Authentic RimWorld 1.7 / Official DMS (Dead Man's Switch) art direction:
     bold external black contour (5.5px @512, 2.75px enclosed cutout), crisp flat
     2-3 step hard-cut planar volumes, zero airbrush gradients/drop-shadow blur/grain,
     and aggressive subtraction of fragmented micro-panels, double-bevel hairlines,
     and non-existent magazine ladder clutter.

Usage:
  python -B generate_smart_rifle_carbon.py                 # textures, boards, metrics & 2-run determinism check
  python -B generate_smart_rifle_carbon.py --textures-only # standalone zero-reference texture + metrics build
  python -B generate_smart_rifle_carbon.py --skip-det      # single full build without subprocess determinism check
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np
import PIL
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import distance_transform_edt, label

cv2.setNumThreads(1)
cv2.ocl.setUseOpenCL(False)

ROOT = Path(__file__).resolve().parent

DEFAULT_REFS = {
    "zhuhai_dir": Path(r"G:\dev\zhuhai-airshow-refs"),
    "astra_dir": Path(r"G:\dev\starcct\assets\draft\smart_rifle_astra\final"),
    "neon_dir": Path(r"G:\dev\starcct\assets\draft\smart_rifle_neon\final"),
    "dms_dir": Path(r"G:\dev\starcct\Ref\DMS-Core\1.7\Textures\Things\Weapons"),
    "mod_weapon_dir": Path(r"G:\dev\starcct\Textures\Things\Item\Equipment\WeaponRanged"),
}

OUT_SIZE = 512
K = 8
SS = OUT_SIZE * K  # 4096x4096 supersampled design canvas
Y0, Y1 = 128 * K, 384 * K  # active vertical band (y: 128..384 in 512 space)
BH = Y1 - Y0

OUTER_OUTLINE_PX = 5.5
CUTOUT_OUTLINE_PX = 2.75

VARIANTS = [
    ("Sand", "SmartRifle_Carbon_Sand.png", "展会双色沙黄", "ZHUHAI TWO-TONE SAND"),
    ("BlackIron", "SmartRifle_Carbon_BlackIron.png", "DMS 战术哑光黑铁", "DMS TACTICAL BLACK-IRON"),
    ("FieldCamo", "SmartRifle_Carbon_FieldCamo.png", "军绿野战迷彩", "WOODLAND BLOCK CAMO"),
]

ASTRA_FILES = {
    "Sand": "SmartRifle_Astra_Sand.png",
    "BlackIron": "SmartRifle_Astra_Iron.png",
    "FieldCamo": "SmartRifle_Astra_Olive.png",
}

NEON_FILES = {
    "Sand": "SmartRifle_SandShow.png",
    "BlackIron": "SmartRifle_TacticalBlack.png",
    "FieldCamo": "SmartRifle_FieldCamo.png",
}


# ---------------------------------------------------------------------------
# Color Palettes (Pure Flat 2-3 Step Hard-Cut RimWorld / DMS Planar Shading)
# ---------------------------------------------------------------------------


def hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


PALETTES: dict[str, dict] = {
    "Sand": {
        "shell_hi": hex_rgb("#ECE2D0"),
        "shell_main": hex_rgb("#DACDB6"),
        "shell_low": hex_rgb("#BBA98E"),
        "accent_hi": hex_rgb("#C69F6E"),
        "accent_main": hex_rgb("#B28A59"),
        "accent_low": hex_rgb("#936F45"),
        "muzzle_hi": hex_rgb("#ECE2D0"),
        "muzzle_main": hex_rgb("#DACDB6"),
        "muzzle_low": hex_rgb("#B8A68B"),
        "rubber_hi": hex_rgb("#4B4F55"),
        "rubber_main": hex_rgb("#373A3F"),
        "rubber_low": hex_rgb("#292C30"),
        "mag_hi": hex_rgb("#4F535A"),
        "mag_main": hex_rgb("#3B3E44"),
        "mag_low": hex_rgb("#2C2F34"),
        "steel_hi": hex_rgb("#8C9298"),
        "steel_main": hex_rgb("#6D7379"),
        "steel_low": hex_rgb("#4E5358"),
        "seam_dark": hex_rgb("#635443"),
        "recess": hex_rgb("#26292D"),
        "lens_deep": hex_rgb("#16395E"),
        "lens_main": hex_rgb("#1982DC"),
        "lens_hi": hex_rgb("#6FD2FF"),
        "camo": None,
    },
    "BlackIron": {
        # Calibrated directly to Official DMS_AssaultRifle / DMS_BattleRifle / DMS_MarksmanRifle
        # neutral-cool gunmetal charcoal swatches (#383838 / #414548 / #565B5E / #6E7376)
        "shell_hi": hex_rgb("#6E7376"),
        "shell_main": hex_rgb("#565B5E"),
        "shell_low": hex_rgb("#414548"),
        "accent_hi": hex_rgb("#494D50"),
        "accent_main": hex_rgb("#393C3F"),
        "accent_low": hex_rgb("#2D3033"),
        "muzzle_hi": hex_rgb("#6A6F72"),
        "muzzle_main": hex_rgb("#52575A"),
        "muzzle_low": hex_rgb("#3E4245"),
        "rubber_hi": hex_rgb("#45484B"),
        "rubber_main": hex_rgb("#333639"),
        "rubber_low": hex_rgb("#27292C"),
        "mag_hi": hex_rgb("#4A4E52"),
        "mag_main": hex_rgb("#383B3F"),
        "mag_low": hex_rgb("#2B2E31"),
        "steel_hi": hex_rgb("#808588"),
        "steel_main": hex_rgb("#63686B"),
        "steel_low": hex_rgb("#474B4E"),
        "seam_dark": hex_rgb("#292C2F"),
        "recess": hex_rgb("#232528"),
        "lens_deep": hex_rgb("#15385C"),
        "lens_main": hex_rgb("#1C86E0"),
        "lens_hi": hex_rgb("#70D2FF"),
        "camo": None,
    },
    "FieldCamo": {
        # Stepped horizontal-biased woodland macro blocks: crisp at 512px, zero speckle at 64px
        "shell_hi": hex_rgb("#8F986F"),
        "shell_main": hex_rgb("#78825C"),
        "shell_low": hex_rgb("#5D6647"),
        "accent_hi": hex_rgb("#5B6549"),
        "accent_main": hex_rgb("#49523A"),
        "accent_low": hex_rgb("#3A422E"),
        "muzzle_hi": hex_rgb("#868F68"),
        "muzzle_main": hex_rgb("#6E7754"),
        "muzzle_low": hex_rgb("#555D41"),
        "rubber_hi": hex_rgb("#464947"),
        "rubber_main": hex_rgb("#353836"),
        "rubber_low": hex_rgb("#282B29"),
        "mag_hi": hex_rgb("#4A4E4C"),
        "mag_main": hex_rgb("#383B3A"),
        "mag_low": hex_rgb("#2A2D2C"),
        "steel_hi": hex_rgb("#7D827D"),
        "steel_main": hex_rgb("#616661"),
        "steel_low": hex_rgb("#464B46"),
        "seam_dark": hex_rgb("#333A2A"),
        "recess": hex_rgb("#232624"),
        "lens_deep": hex_rgb("#15385C"),
        "lens_main": hex_rgb("#1C86E0"),
        "lens_hi": hex_rgb("#70D2FF"),
        "camo": {
            "pine": (hex_rgb("#5E6A49"), hex_rgb("#4B563A"), hex_rgb("#3A432C")),
            "sage": (hex_rgb("#B0AB80"), hex_rgb("#99946B"), hex_rgb("#7B7754")),
        },
    },
}

STEPPED_CAMO_POLYS = [
    ("pine", [(34, 210), (88, 210), (88, 234), (68, 234), (68, 254), (34, 254)]),
    ("sage", [(62, 266), (96, 266), (96, 294), (54, 294), (54, 278), (62, 278)]),
    ("pine", [(150, 210), (218, 210), (218, 228), (196, 228), (196, 244), (156, 244)]),
    ("sage", [(206, 234), (264, 234), (264, 258), (206, 258)]),
    ("pine", [(272, 210), (342, 210), (342, 228), (314, 228), (314, 246), (272, 246)]),
    ("sage", [(344, 218), (396, 218), (396, 246), (356, 246), (356, 230), (344, 230)]),
    ("sage", [(176, 170), (234, 170), (234, 186), (208, 186), (208, 198), (172, 198)]),
    ("pine", [(254, 170), (316, 170), (316, 194), (282, 194), (282, 184), (254, 184)]),
    ("pine", [(424, 234), (466, 234), (466, 252), (424, 252)]),
]


# ---------------------------------------------------------------------------
# Deterministic Vector Geometry Helpers (512px Design Coordinates -> 8x Band)
# ---------------------------------------------------------------------------


def bezier_quad(p0, p1, p2, steps: int = 14) -> list[tuple[float, float]]:
    t = np.linspace(0.0, 1.0, steps + 1)[:, None]
    a0 = np.array(p0, dtype=np.float64)
    a1 = np.array(p1, dtype=np.float64)
    a2 = np.array(p2, dtype=np.float64)
    pts = (1.0 - t) ** 2 * a0 + 2.0 * (1.0 - t) * t * a1 + (t ** 2) * a2
    return [(float(p[0]), float(p[1])) for p in pts]


def rounded_poly(vertices, radii, steps: int = 10) -> list[tuple[float, float]]:
    n = len(vertices)
    if isinstance(radii, (int, float)):
        radii = [float(radii)] * n
    pts: list[tuple[float, float]] = []
    for i in range(n):
        p_prev = np.array(vertices[(i - 1) % n], dtype=np.float64)
        p_curr = np.array(vertices[i], dtype=np.float64)
        p_next = np.array(vertices[(i + 1) % n], dtype=np.float64)
        r = float(radii[i])
        v1 = p_prev - p_curr
        v2 = p_next - p_curr
        l1 = float(np.linalg.norm(v1))
        l2 = float(np.linalg.norm(v2))
        if r <= 0.05 or l1 < 1e-4 or l2 < 1e-4:
            pts.append((float(p_curr[0]), float(p_curr[1])))
            continue
        u1 = v1 / l1
        u2 = v2 / l2
        cos_a = float(np.clip(np.dot(u1, u2), -0.9999, 0.9999))
        half_ang = 0.5 * math.acos(cos_a)
        tan_half = math.tan(half_ang)
        if tan_half < 1e-4:
            pts.append((float(p_curr[0]), float(p_curr[1])))
            continue
        d = min(r / tan_half, 0.46 * min(l1, l2))
        t1 = p_curr + u1 * d
        t2 = p_curr + u2 * d
        pts.extend(bezier_quad(t1, p_curr, t2, steps=steps))
    return pts


def rrect(x0: float, y0: float, x1: float, y1: float, r: float = 2.0, steps: int = 8):
    return rounded_poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], r, steps=steps)


def to_band_pts(pts) -> np.ndarray:
    arr = np.asarray(pts, dtype=np.float64)
    shifted = np.empty_like(arr)
    shifted[:, 0] = arr[:, 0] * K
    shifted[:, 1] = arr[:, 1] * K - Y0
    return np.rint(shifted).astype(np.int32)


def fill_mask(pts) -> np.ndarray:
    m = np.zeros((BH, SS), dtype=np.uint8)
    cv2.fillPoly(m, [to_band_pts(pts)], 255, lineType=cv2.LINE_8)
    return m


def stroke_mask(pts, width_px: float, closed: bool = False) -> np.ndarray:
    m = np.zeros((BH, SS), dtype=np.uint8)
    pw = max(1, int(round(width_px * K)))
    cv2.polylines(
        m,
        [to_band_pts(pts)],
        isClosed=closed,
        color=255,
        thickness=pw,
        lineType=cv2.LINE_8,
    )
    return m


def paint(rgb_buf: np.ndarray, mask: np.ndarray, color: tuple[int, int, int], clip: np.ndarray | None = None):
    sel = (mask > 0) if clip is None else ((mask > 0) & (clip > 0))
    rgb_buf[sel] = color


def apply_shell_planes(
    rgb_buf: np.ndarray,
    pal: dict,
    base_mask: np.ndarray,
    hi_mask: np.ndarray,
    low_mask: np.ndarray,
):
    paint(rgb_buf, base_mask, pal["shell_main"])
    paint(rgb_buf, hi_mask, pal["shell_hi"], clip=base_mask)
    paint(rgb_buf, low_mask, pal["shell_low"], clip=base_mask)
    if pal["camo"] is not None:
        for tone_key, poly in STEPPED_CAMO_POLYS:
            c_hi, c_main, c_low = pal["camo"][tone_key]
            cm = fill_mask(poly)
            paint(rgb_buf, cm, c_main, clip=base_mask)
            paint(rgb_buf, cm & hi_mask, c_hi, clip=base_mask)
            paint(rgb_buf, cm & low_mask, c_low, clip=base_mask)


# ---------------------------------------------------------------------------
# Core Sprite Renderer (Strict 90-Deg Orthographic + RimWorld/DMS Hard-Cut)
# ---------------------------------------------------------------------------


def render_smart_rifle(variant_key: str) -> Image.Image:
    pal = PALETTES[variant_key]
    rgb = np.zeros((BH, SS, 3), dtype=np.uint8)
    solid = np.zeros((BH, SS), dtype=np.uint8)

    def add_solid(m: np.ndarray):
        nonlocal solid
        solid = np.maximum(solid, m)

    # 1. Forward-canted 7.62mm matte polymer magazine (clean DMS 2-plane + floorplate)
    mag_body_pts = rounded_poly(
        [(106, 290), (156, 296), (162, 333), (113, 338)],
        [1.0, 1.0, 1.2, 1.2],
    )
    mag_foot_pts = rounded_poly(
        [(110, 335), (164, 329.8), (165, 338), (112, 343.2)],
        [1.2, 1.2, 1.8, 1.8],
    )
    m_mag_body = fill_mask(mag_body_pts)
    m_mag_foot = fill_mask(mag_foot_pts)
    add_solid(m_mag_body)
    add_solid(m_mag_foot)

    paint(rgb, m_mag_body, pal["mag_main"])
    paint(rgb, fill_mask([(148, 294), (158, 294), (163, 334), (153, 335)]), pal["mag_hi"], clip=m_mag_body)
    paint(rgb, fill_mask([(105, 290), (116, 290), (121, 338), (110, 338)]), pal["mag_low"], clip=m_mag_body)
    mag_panel = fill_mask(rounded_poly([(121, 306), (145, 308), (148, 328), (124, 330)], 2.0))
    paint(rgb, mag_panel, pal["mag_low"], clip=m_mag_body)
    paint(rgb, fill_mask([(104, 294), (160, 301), (161, 307.5), (105, 301)]), pal["recess"], clip=m_mag_body)

    paint(rgb, m_mag_foot, pal["rubber_main"])
    paint(rgb, fill_mask([(110, 334), (165, 329), (165, 333.5), (110, 338.5)]), pal["rubber_hi"], clip=m_mag_foot)

    # 2. Coaxial self-adjusting barrel neck & faceted box muzzle brake (exact y_bore = 235.0 -> pixel mid 234.5)
    #    Forend: 212.0..258.0 (mid 235.0) | Barrel: 227.0..243.0 (mid 235.0) | Brake: 219.5..250.5 (mid 235.0)
    m_barrel = fill_mask([(390, 227.0), (429, 227.0), (429, 243.0), (390, 243.0)])
    add_solid(m_barrel)
    paint(rgb, m_barrel, pal["steel_main"])
    paint(rgb, fill_mask([(390, 227.0), (429, 227.0), (429, 231.5), (390, 231.5)]), pal["steel_hi"], clip=m_barrel)
    paint(rgb, fill_mask([(390, 238.5), (429, 238.5), (429, 243.0), (390, 243.0)]), pal["steel_low"], clip=m_barrel)

    m_collar = fill_mask(rrect(406.5, 225.5, 413.0, 244.5, 0.8))
    add_solid(m_collar)
    paint(rgb, m_collar, pal["rubber_hi"])
    paint(rgb, fill_mask([(406.5, 237.5), (413.0, 237.5), (413.0, 244.5), (406.5, 244.5)]), pal["rubber_main"], clip=m_collar)

    muzzle_pts = rounded_poly(
        [
            (423, 226.5),
            (432, 219.5),
            (484, 219.5),
            (492, 226.5),
            (492, 243.5),
            (484, 250.5),
            (432, 250.5),
            (423, 243.5),
        ],
        [1.2, 1.6, 1.6, 1.4, 1.4, 1.6, 1.6, 1.2],
    )
    m_muzzle = fill_mask(muzzle_pts)
    add_solid(m_muzzle)
    m_muz_hi = fill_mask([(422, 219.0), (493, 219.0), (493, 225.5), (422, 225.5)])
    m_muz_low = fill_mask([(422, 244.5), (493, 244.5), (493, 251.0), (422, 251.0)])
    if pal["camo"] is not None:
        apply_shell_planes(rgb, pal, m_muzzle, m_muz_hi, m_muz_low)
    else:
        paint(rgb, m_muzzle, pal["muzzle_main"])
        paint(rgb, m_muz_hi, pal["muzzle_hi"], clip=m_muzzle)
        paint(rgb, m_muz_low, pal["muzzle_low"], clip=m_muzzle)
    paint(
        rgb,
        fill_mask(
            [
                (423, 226.0),
                (432, 219.5),
                (435, 219.5),
                (428.5, 227.0),
                (428.5, 243.0),
                (435, 250.5),
                (432, 250.5),
                (423, 244.0),
            ]
        ),
        pal["muzzle_low"],
        clip=m_muzzle,
    )
    muz_patch = fill_mask(rounded_poly([(438, 219.5), (478, 219.5), (473, 229.5), (443, 229.5)], 1.2))
    paint(rgb, muz_patch, pal["accent_main"], clip=m_muzzle)
    paint(rgb, fill_mask([(438, 219.5), (478, 219.5), (478, 223.8), (438, 223.8)]), pal["accent_hi"], clip=m_muzzle & muz_patch)
    paint(rgb, fill_mask(rrect(438, 236.2, 477, 241.0, 1.5)), pal["recess"], clip=m_muzzle)

    # 3. Ergonomic 66-deg swept pistol grip, open tiger-mouth arch & single enclosed trigger window
    grip_pts = rounded_poly(
        [
            (210, 251),
            (251, 251),
            (240, 282),
            (225, 321),
            (221, 325.5),
            (191, 321.5),
            (188, 317),
            (211, 268),
        ],
        [2.0, 1.5, 1.5, 1.6, 1.5, 1.6, 1.8, 5.5],
    )
    m_grip = fill_mask(grip_pts)
    add_solid(m_grip)
    paint(rgb, m_grip, pal["shell_main"])
    paint(rgb, fill_mask([(243, 251), (252, 251), (226, 325), (218, 325)]), pal["shell_hi"], clip=m_grip)
    paint(rgb, fill_mask([(186, 251), (217, 251), (195, 323), (186, 323)]), pal["shell_low"], clip=m_grip)

    grip_band_top = fill_mask(rounded_poly([(217, 255), (250, 255), (242, 274), (213, 269.5)], 2.0))
    grip_band_low = fill_mask(rounded_poly([(210, 284), (239, 288), (226, 318.5), (197, 314.5)], 2.4))
    for gb in (grip_band_top, grip_band_low):
        paint(rgb, gb, pal["accent_main"], clip=m_grip)
        paint(rgb, fill_mask([(241, 251), (252, 251), (227, 325), (218, 325)]), pal["accent_hi"], clip=m_grip & gb)
        paint(rgb, fill_mask([(186, 251), (215, 251), (195, 323), (186, 323)]), pal["accent_low"], clip=m_grip & gb)
    paint(rgb, fill_mask([(187, 316.8), (226, 321.2), (225, 327), (187, 323)]), pal["shell_low"], clip=m_grip)

    trig_pts = rounded_poly(
        [(256, 255), (266, 255), (263.5, 263.5), (266.5, 270.0), (261.0, 271.2), (256.0, 264.5)],
        0.9,
    )
    m_trig = fill_mask(trig_pts)
    add_solid(m_trig)
    paint(rgb, m_trig, pal["rubber_main"])
    paint(rgb, fill_mask([(261, 255), (268, 255), (268, 272), (262, 272)]), pal["rubber_hi"], clip=m_trig)

    guard_outer = rounded_poly(
        [
            (233, 277.5),
            (246, 282.5),
            (286, 282.5),
            (295, 255),
            (306, 255),
            (295, 289.5),
            (291, 292.0),
            (244, 292.0),
            (231, 287.0),
        ],
        [1.2, 1.8, 1.5, 1.2, 1.2, 2.0, 2.0, 2.0, 1.2],
    )
    m_guard = fill_mask(guard_outer)
    add_solid(m_guard)
    paint(rgb, m_guard, pal["shell_main"])
    paint(rgb, fill_mask([(230, 287.2), (298, 287.2), (298, 293), (230, 293)]), pal["shell_low"], clip=m_guard)
    paint(rgb, fill_mask([(295, 255), (307, 255), (296, 291), (289.5, 291)]), pal["shell_low"], clip=m_guard)

    # 4. Angled dark-rubber buttpad
    butt_pts = rounded_poly(
        [(21, 217), (26, 211), (36, 211), (36, 291.0), (25, 291.0), (21, 285.5)],
        [2.0, 1.5, 0.8, 0.8, 1.8, 2.0],
    )
    m_butt = fill_mask(butt_pts)
    add_solid(m_butt)
    paint(rgb, m_butt, pal["rubber_main"])
    paint(rgb, fill_mask([(21, 211), (36, 211), (36, 222), (21, 222)]), pal["rubber_hi"], clip=m_butt)
    paint(rgb, fill_mask([(21, 280.5), (36, 280.5), (36, 292), (21, 292)]), pal["rubber_low"], clip=m_butt)
    paint(rgb, fill_mask([(21, 250), (35, 250), (35, 253.5), (21, 253.5)]), pal["rubber_low"], clip=m_butt)

    # 5. Monolithic bullpup chassis (stock + crisp downward step into deep magwell skirt + chamfered forend)
    chassis_pts = rounded_poly(
        [
            (34, 212.0),    # stock top-rear
            (158, 212.0),   # saddle transition
            (384, 212.0),   # straight upper handguard spine
            (395, 222.5),   # 45-deg upper front orthographic chamfer
            (395, 247.5),   # front shroud mouth vertical cut (mid 235.0)
            (384, 258.0),   # 45-deg lower front orthographic chamfer
            (204, 258.0),   # lower receiver ahead of tiger's mouth
            (185, 255.5),   # smooth tiger-mouth ceiling arch
            (170, 259.5),   # magwell front-upper corner
            (169, 300.0),   # vertical magwell front wall (>=25px clear open gap behind grip!)
            (164, 304.0),   # magwell front-bottom corner
            (147, 304.0),   # magwell lower-front flat
            (96, 296.0),    # crisp angled magwell skirt slope (faithful to 02_side_profile & 0095s)
            (88, 291.0),    # stock-to-magwell step corner
            (34, 291.0),    # stock bottom-rear
        ],
        [1.2, 1.0, 1.8, 1.4, 1.4, 1.8, 2.0, 4.0, 3.0, 1.5, 2.2, 2.0, 2.2, 1.8, 1.2],
    )
    m_chassis = fill_mask(chassis_pts)
    add_solid(m_chassis)

    m_ch_hi = fill_mask(
        [(33, 211.0), (396, 211.0), (396, 221.5), (156, 221.5), (146, 218.5), (33, 218.5)]
    )
    m_ch_low = fill_mask(
        [
            (33, 284.5),
            (90, 284.5),
            (98, 289.5),
            (148, 297.5),
            (170, 297.5),
            (170, 251.5),
            (396, 251.5),
            (396, 260.0),
            (171, 260.0),
            (171, 306.0),
            (94, 306.0),
            (33, 293.0),
        ]
    )
    m_front_bevel = fill_mask(
        [
            (382, 212.0),
            (395, 222.5),
            (395, 247.5),
            (382, 258.0),
            (377, 258.0),
            (387, 247.0),
            (387, 223.0),
            (377, 212.0),
        ]
    )

    apply_shell_planes(rgb, pal, m_chassis, m_ch_hi, m_ch_low)
    paint(rgb, m_front_bevel & ~m_ch_hi, pal["shell_low"], clip=m_chassis)

    # (a) Stock lower-rear dark tactical QD sling latch block
    paint(rgb, fill_mask(rrect(41, 260.0, 64, 271.5, 2.0)), pal["rubber_main"], clip=m_chassis)
    paint(rgb, fill_mask(rrect(43, 261.5, 62, 265.5, 1.0)), pal["rubber_hi"], clip=m_chassis)

    # (b) Distilled 2-block geometric magwell inlay (parallel diagonal strut rhyming with grip angle)
    mw_rear_block = fill_mask(rounded_poly([(96, 252), (127, 252), (112, 286), (96, 286)], 2.2))
    mw_front_block = fill_mask(rounded_poly([(135, 252), (156, 252), (156, 293), (119, 288)], 2.2))
    for mb in (mw_rear_block, mw_front_block):
        paint(rgb, mb, pal["accent_main"], clip=m_chassis)
    paint(
        rgb,
        fill_mask([(95, 252), (157, 252), (157, 256.5), (95, 256.5)]),
        pal["accent_hi"],
        clip=m_chassis & (mw_rear_block | mw_front_block),
    )

    # (c) Lower-forend chin bevel accent
    fore_chin = fill_mask(rounded_poly([(294, 247.0), (371, 247.0), (378, 255.5), (301, 255.5)], 1.8))
    paint(rgb, fore_chin, pal["accent_main"], clip=m_chassis)
    paint(rgb, fill_mask([(294, 252.0), (378, 252.0), (378, 256.0), (294, 256.0)]), pal["accent_low"], clip=m_chassis & fore_chin)

    # (d) Three clean flat forend pods + one dark upper cooling/gas slot (zero inner borders!)
    pod1 = fill_mask(rounded_poly([(270, 231.2), (298, 231.2), (298, 239.8), (277, 239.8), (270, 234.2)], 1.6))
    pod2 = fill_mask(rrect(307, 231.2, 336, 239.8, 2.2))
    pod3 = fill_mask(rrect(345, 231.2, 374, 239.8, 2.2))
    for pod in (pod1, pod2, pod3):
        paint(rgb, pod, pal["accent_main"], clip=m_chassis)
        paint(rgb, fill_mask([(268, 231.2), (376, 231.2), (376, 234.0), (268, 234.0)]), pal["accent_low"], clip=m_chassis & pod)
    paint(rgb, fill_mask(rrect(310, 223.5, 355, 227.3, 1.4)), pal["rubber_main"], clip=m_chassis)

    # (e) Continuous DMS-weight 2.1px structural seams (seam2 connects flush from ejection bezel at x=150)
    seam1 = stroke_mask([(88, 289), (88, 247), (158, 247), (167, 256)], 2.1, closed=False)
    seam2 = stroke_mask([(150, 232.5), (232, 232.5), (244, 221.5), (385, 221.5)], 2.1, closed=False)
    paint(rgb, seam1 | seam2, pal["seam_dark"], clip=m_chassis)

    # (f) Recessed ejection port assembly (2-step steel bolt carrier)
    ej_bezel = fill_mask(rrect(87, 219.0, 151, 243.0, 2.8))
    paint(rgb, ej_bezel, pal["shell_low"], clip=m_chassis)
    ej_cavity = fill_mask(rrect(92, 222.5, 146, 239.5, 2.2))
    paint(rgb, ej_cavity, pal["recess"], clip=m_chassis)
    ej_bolt = fill_mask(rrect(99, 224.5, 144, 237.5, 1.5))
    paint(rgb, ej_bolt, pal["steel_low"], clip=m_chassis)
    paint(rgb, fill_mask(rrect(99, 231.5, 144, 237.5, 1.0)), pal["steel_main"], clip=m_chassis & ej_bolt)

    # 6. Proud top cheekpiece cap & clean angled saddle bridge ahead of optic
    m_bridge = fill_mask([(142, 207.5), (174, 207.5), (174, 215.0), (142, 215.0)])
    add_solid(m_bridge)
    paint(rgb, m_bridge, pal["rubber_main"])

    cheek_pts = rounded_poly(
        [(38, 212.0), (42, 204.5), (145, 204.5), (156, 209.5), (148, 215.5), (38, 215.5)],
        [1.2, 2.0, 2.0, 1.2, 1.5, 1.2],
    )
    m_cheek = fill_mask(cheek_pts)
    add_solid(m_cheek)
    paint(rgb, m_cheek, pal["accent_main"])
    paint(rgb, fill_mask([(38, 204.0), (156, 204.0), (156, 209.2), (38, 209.2)]), pal["accent_hi"], clip=m_cheek)
    paint(rgb, fill_mask([(38, 213.0), (154, 213.0), (154, 216.0), (38, 216.0)]), pal["accent_low"], clip=m_cheek)

    # 7. Top integrated smart fire-control optic (armored front hood lip framing narrow cobalt-blue lens slit)
    btn_pts = rounded_poly([(216, 173.0), (224, 167.2), (277, 167.2), (285, 173.0)], [1.0, 2.2, 2.2, 1.0])
    m_btn = fill_mask(btn_pts)
    add_solid(m_btn)
    paint(rgb, m_btn, pal["rubber_main"])
    paint(rgb, fill_mask([(218, 167.0), (283, 167.0), (283, 170.0), (218, 170.0)]), pal["rubber_hi"], clip=m_btn)

    optic_pts = rounded_poly(
        [
            (165, 212.0),
            (174, 180.0),
            (184, 172.0),
            (300, 172.0),
            (329.5, 177.5),
            (325.0, 206.5),
            (318.5, 212.5),
            (165, 212.5),
        ],
        [1.2, 2.2, 2.5, 2.0, 1.5, 1.5, 1.5, 1.2],
    )
    m_optic = fill_mask(optic_pts)
    add_solid(m_optic)

    m_op_hi = fill_mask([(170, 171.0), (331, 171.0), (331, 180.5), (170, 180.5)])
    m_op_low = fill_mask([(164, 205.5), (327, 205.5), (327, 214.0), (164, 214.0)])
    apply_shell_planes(rgb, pal, m_optic, m_op_hi, m_op_low)

    op_saddle = fill_mask(
        rounded_poly(
            [(165, 202.0), (195, 202.0), (208, 185.5), (272, 185.5), (284, 205.0), (279, 212.5), (165, 212.5)],
            [1.2, 1.5, 2.2, 2.2, 1.8, 1.2, 1.2],
        )
    )
    paint(rgb, op_saddle, pal["accent_main"], clip=m_optic)
    paint(rgb, fill_mask([(194, 185.0), (276, 185.0), (278, 190.5), (194, 190.5)]), pal["accent_hi"], clip=m_optic & op_saddle)
    paint(rgb, fill_mask([(165, 208.5), (284, 208.5), (284, 213.0), (165, 213.0)]), pal["accent_low"], clip=m_optic & op_saddle)

    # Narrow parallel-sided orthographic side-cut blue lens strip recessed 3.5px behind armored front hood lip!
    lens_recess = fill_mask([(315.2, 179.8), (325.4, 179.8), (321.6, 205.8), (311.4, 205.8)])
    paint(rgb, lens_recess, pal["lens_deep"], clip=m_optic)
    lens_core = fill_mask([(317.3, 181.0), (324.6, 181.0), (321.0, 204.6), (313.7, 204.6)])
    paint(rgb, lens_core, pal["lens_main"], clip=m_optic)
    lens_glint = fill_mask([(318.1, 181.2), (324.4, 181.2), (323.1, 190.2), (316.8, 190.2)])
    paint(rgb, lens_glint, pal["lens_hi"], clip=m_optic & lens_core)

    paint(rgb, stroke_mask([(165, 212.2), (319, 212.2)], 2.1), pal["seam_dark"], clip=m_optic | m_chassis)

    # 8. Exact EDT outer contour (5.5px) & enclosed trigger cutout contour (2.75px) + concave pocket anti-pooling
    outside = (solid == 0).astype(np.uint8)
    num_lbl, lbl_map, stats, _ = cv2.connectedComponentsWithStats(outside, connectivity=8)
    bg_label = lbl_map[0, 0]
    enclosed_hole = np.zeros_like(outside)
    for lid in range(1, num_lbl):
        if lid == bg_label:
            continue
        if stats[lid, cv2.CC_STAT_AREA] < (K * K * 20):
            solid[lbl_map == lid] = 255
        else:
            enclosed_hole[lbl_map == lid] = 1

    outside = (solid == 0).astype(np.uint8)
    dist_out = distance_transform_edt(outside)
    outline_r = np.where(enclosed_hole == 1, CUTOUT_OUTLINE_PX * K, OUTER_OUTLINE_PX * K)
    cover = ((solid > 0) | (dist_out <= outline_r)).astype(np.uint8) * 255

    dist_inside_cover = distance_transform_edt(cover > 0)
    concave_pockets = (outside > 0) & (cover > 0) & (dist_inside_cover > (outline_r + 0.45 * K))
    rgb[solid == 0] = (0, 0, 0)
    rgb[concave_pockets] = pal["rubber_low"]

    out_h = (Y1 - Y0) // K
    rgb_512_band = cv2.resize(rgb, (OUT_SIZE, out_h), interpolation=cv2.INTER_AREA)
    a_512_band = cv2.resize(cover, (OUT_SIZE, out_h), interpolation=cv2.INTER_AREA)
    rgb_512_band[a_512_band < 255] = (0, 0, 0)

    rgba = np.zeros((OUT_SIZE, OUT_SIZE, 4), dtype=np.uint8)
    y0_out = Y0 // K
    rgba[y0_out : y0_out + out_h, :, :3] = rgb_512_band
    rgba[y0_out : y0_out + out_h, :, 3] = a_512_band
    return Image.fromarray(rgba, mode="RGBA")


def save_deterministic_png(img: Image.Image, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    img.save(dst, format="PNG", optimize=False, compress_level=9)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---------------------------------------------------------------------------
# Hard Pixel QA & Comparative Style Metrics
# ---------------------------------------------------------------------------


def compute_interior_edge_density(im: Image.Image) -> float:
    arr = np.array(im.convert("RGBA"))
    a = arr[:, :, 3]
    rgb = arr[:, :, :3].astype(np.float32)
    fg = a > 127
    lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
    edt_fg = distance_transform_edt(fg)
    eroded = edt_fg > 1.0
    perim = max(int(np.sum(fg & ~eroded)), 1)
    border_dark = fg & (lum < 35.0) & (edt_fg <= 12.0)
    est_outline = float(np.sum(border_dark)) / perim
    interior = edt_fg > (est_outline + 2.5)
    if not np.any(interior):
        return 0.0
    gx = np.abs(np.diff(lum, axis=1, prepend=lum[:, :1]))
    gy = np.abs(np.diff(lum, axis=0, prepend=lum[:1, :]))
    grad = np.hypot(gx, gy)
    return round(float(np.mean(grad[interior] > 12.0)), 4)


def audit_texture(im: Image.Image, png_path: Path) -> dict:
    arr = np.array(im)
    assert arr.shape == (512, 512, 4), f"Unexpected shape: {arr.shape}"
    rgb = arr[:, :, :3]
    a = arr[:, :, 3]

    ys, xs = np.where(a > 0)
    x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
    bw, bh = x1 - x0, y1 - y0
    aspect = round(bw / bh, 5)

    trans_rgb_nonzero = int(np.sum((a == 0) & (np.max(rgb, axis=2) > 0)))
    semi_mask = (a > 0) & (a < 255)
    semi_px = int(np.sum(semi_mask))
    semi_nonblack = int(np.sum(semi_mask & (np.max(rgb, axis=2) > 0)))
    opaque_px = int(np.sum(a == 255))

    s8 = np.ones((3, 3), dtype=int)
    s4 = np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], dtype=int)
    _, cc8_gt0 = label(a > 0, structure=s8)
    _, cc8_ge128 = label(a >= 128, structure=s8)
    _, cc8_eq255 = label(a == 255, structure=s8)
    _, cc4_eq255 = label(a == 255, structure=s4)

    lbl_tr, trans_regions = label(a == 0, structure=s8)
    bg_id = int(lbl_tr[0, 0])
    cutouts = []
    for cid in range(1, trans_regions + 1):
        if cid == bg_id:
            continue
        cy, cx = np.where(lbl_tr == cid)
        cutouts.append(
            [
                int(cx.min()),
                int(cy.min()),
                int(cx.max() - cx.min() + 1),
                int(cy.max() - cy.min() + 1),
                int(len(cx)),
            ]
        )

    # Behind-grip open negative-space gap width at y=275
    grip_row_solid = np.where(a[275, 160:220] > 0)[0] + 160
    diffs = np.diff(grip_row_solid)
    clear_gap_y275 = int(diffs.max() - 1) if len(diffs) > 0 else 0

    # Interior pure-black check: pure black (0,0,0) opaque pixels must lie strictly within external outline
    dist_from_non_opaque = distance_transform_edt(a == 255)
    pure_black_opaque = (a == 255) & (np.max(rgb, axis=2) == 0)
    max_black_depth = (
        round(float(dist_from_non_opaque[pure_black_opaque].max()), 3)
        if np.any(pure_black_opaque)
        else 0.0
    )
    deep_black_interior_px = int(
        np.sum(pure_black_opaque & (dist_from_non_opaque > (OUTER_OUTLINE_PX + 0.5)))
    )

    # Check isolated pure black pixels (not connected to ANY alpha<255 boundary via black pixels)
    black_or_outside = (a < 255) | pure_black_opaque
    lbl_blk, _ = label(black_or_outside, structure=s8)
    boundary_blk_ids = np.unique(lbl_blk[a < 255])
    isolated_pure_black_px = int(np.sum(pure_black_opaque & (~np.isin(lbl_blk, boundary_blk_ids))))

    # Coaxial bore check across forend (x=360), barrel neck (x=400), and muzzle brake (x=458)
    coax_center_y = {}
    for col in (360, 400, 458):
        cy = np.where(a[:, col] >= 128)[0]
        coax_center_y[str(col)] = round(0.5 * (float(cy.min()) + float(cy.max())), 2)
    coax_values = list(coax_center_y.values())
    coax_aligned = (max(coax_values) - min(coax_values)) <= 0.01

    # Orthographic narrow blue optic lens check across 512 / 144 / 96 / 64 canvas scales
    r_i, g_i, b_i, a_i = (
        rgb[:, :, 0].astype(int),
        rgb[:, :, 1].astype(int),
        rgb[:, :, 2].astype(int),
        a.astype(int),
    )
    blue_512 = ((b_i - r_i) >= 65) & (b_i >= 120) & (a_i >= 200)
    blue_widths = [int(np.sum(row)) for row in blue_512 if np.any(row)]
    max_blue_width_px = max(blue_widths) if blue_widths else 0

    lens_blue_by_scale = {"512": int(np.sum(blue_512))}
    for sz in (144, 96, 64):
        sm = np.array(im.resize((sz, sz), Image.Resampling.LANCZOS))
        sr, sb, sa = sm[:, :, 0].astype(int), sm[:, :, 2].astype(int), sm[:, :, 3].astype(int)
        lens_blue_by_scale[str(sz)] = int(np.sum(((sb - sr) >= 65) & (sb >= 120) & (sa >= 200)))

    opaque_rgb = rgb[a == 255]
    p10 = [int(x) for x in np.percentile(opaque_rgb, 10, axis=0)]
    p50 = [int(x) for x in np.percentile(opaque_rgb, 50, axis=0)]
    p90 = [int(x) for x in np.percentile(opaque_rgb, 90, axis=0)]

    passed = bool(
        trans_rgb_nonzero == 0
        and semi_nonblack == 0
        and cc8_gt0 == 1
        and cc8_ge128 == 1
        and cc8_eq255 == 1
        and cc4_eq255 == 1
        and trans_regions == 2
        and len(cutouts) == 1
        and deep_black_interior_px == 0
        and isolated_pure_black_px == 0
        and max_black_depth <= (OUTER_OUTLINE_PX + 0.5)
        and coax_aligned
        and 5 <= max_blue_width_px <= 10
        and lens_blue_by_scale["96"] >= 5
        and lens_blue_by_scale["64"] >= 2
        and clear_gap_y275 >= 20
    )

    return {
        "size": [512, 512],
        "mode": "RGBA",
        "direction": "+x",
        "sha256": sha256_file(png_path),
        "alpha_sha256": hashlib.sha256(a.tobytes()).hexdigest(),
        "bbox_xyxy_exclusive": [x0, y0, x1, y1],
        "bbox_wh": [bw, bh],
        "aspect_ratio": aspect,
        "coaxial_front_center_y": coax_center_y,
        "clear_behind_grip_gap_px_at_y275": clear_gap_y275,
        "trans_rgb_nonzero": trans_rgb_nonzero,
        "semi_nonblack": semi_nonblack,
        "semi_px": semi_px,
        "opaque_px": opaque_px,
        "cc_alpha_gt_0": int(cc8_gt0),
        "cc_alpha_ge_128": int(cc8_ge128),
        "cc_alpha_eq_255": int(cc8_eq255),
        "cc4_alpha_eq_255": int(cc4_eq255),
        "transparent_regions": int(trans_regions),
        "cutouts_xywh_area": cutouts,
        "deep_black_interior_px": deep_black_interior_px,
        "isolated_pure_black_px": isolated_pure_black_px,
        "max_black_depth_px": max_black_depth,
        "max_blue_width_512_px": max_blue_width_px,
        "lens_blue_pixels_by_canvas_px": lens_blue_by_scale,
        "interior_edge_density": compute_interior_edge_density(im),
        "rgb_percentiles_opaque": {"p10": p10, "p50": p50, "p90": p90},
        "passed": passed,
    }


# ---------------------------------------------------------------------------
# Visual Acceptance & Comparison Boards
# ---------------------------------------------------------------------------


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            r"C:\Windows\Fonts\msyhbd.ttc",
            r"C:\Windows\Fonts\simhei.ttf",
            r"C:\Windows\Fonts\seguisb.ttf",
        ]
        if bold
        else [
            r"C:\Windows\Fonts\msyh.ttc",
            r"C:\Windows\Fonts\simsun.ttc",
            r"C:\Windows\Fonts\segoeui.ttf",
        ]
    )
    for fp in candidates:
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def make_soil_patch(w: int, h: int, seed: int = 20261215) -> Image.Image:
    """Deterministic procedural RimWorld temperate soil/mud terrain patch."""
    rng = np.random.default_rng(seed)
    base = np.array([95.0, 83.0, 66.0], dtype=np.float32)
    coarse = rng.normal(0.0, 4.2, size=(max(h // 12, 2), max(w // 12, 2), 1)).astype(np.float32)
    coarse_up = cv2.resize(coarse, (w, h), interpolation=cv2.INTER_CUBIC)[:, :, None]
    fine = rng.normal(0.0, 2.0, size=(max(h // 3, 2), max(w // 3, 2), 1)).astype(np.float32)
    fine_up = cv2.resize(fine, (w, h), interpolation=cv2.INTER_LINEAR)[:, :, None]
    arr = np.clip(base[None, None, :] + coarse_up + fine_up, 45, 145).astype(np.uint8)
    alpha = np.full((h, w, 1), 255, dtype=np.uint8)
    return Image.fromarray(np.concatenate([arr, alpha], axis=2), mode="RGBA")


def paste_centered_sprite(
    board: Image.Image,
    sprite: Image.Image,
    cx: int,
    cy: int,
    target_canvas_px: int = 512,
    nearest: bool = False,
):
    if target_canvas_px != sprite.size[0]:
        resample = Image.Resampling.NEAREST if nearest else Image.Resampling.LANCZOS
        sp = sprite.resize((target_canvas_px, target_canvas_px), resample)
    else:
        sp = sprite
    board.alpha_composite(sp, (cx - target_canvas_px // 2, cy - target_canvas_px // 2))


def build_pk_board(
    carbon_imgs: dict[str, Image.Image],
    refs: dict[str, Path],
    out_path: Path,
):
    """Board 1: 3-Way Final PK (Carbon Final vs Astra v2 vs Neon v4) + Official DMS Benchmark."""
    W_B, H_B = 2240, 1980
    board = Image.new("RGBA", (W_B, H_B), (24, 27, 32, 255))
    draw = ImageDraw.Draw(board)
    f_title = load_font(26, bold=True)
    f_sub = load_font(16, bold=False)
    f_sec = load_font(18, bold=True)
    f_lbl = load_font(14, bold=True)
    f_sm = load_font(13, bold=False)

    draw.text(
        (32, 22),
        "新一代无托智能步枪 · 三路终稿 PK + 真 DMS 原版官方军械标尺同框验收板",
        fill=(242, 244, 248, 255),
        font=f_title,
    )
    draw.text(
        (32, 58),
        "Oracle Carbon Final (5.5px 描边 + 2~3阶硬切大块面)  vs.  Astra v2 (形体细但偏碎)  vs.  Neon v4 (简练渐变)  vs.  真 DMS 1.7 官方步枪原图  |  全画布统一倍率 + 96px / 64px 实测",
        fill=(170, 178, 190, 255),
        font=f_sub,
    )

    # --- Section A: True Official DMS Benchmark Lineup (Top Strip, y: 96..460) ---
    draw.rounded_rectangle([24, 94, W_B - 24, 462], radius=10, fill=(33, 37, 44, 255), outline=(62, 68, 78, 255), width=2)
    draw.text(
        (42, 106),
        "核心风格标尺对照：Carbon Final (哑光黑铁) vs. 真 DMS 原版官方单兵武器贴图 (512×512 统一整画布 0.72× 同框 + 96px / 64px 泥地实测)",
        fill=(124, 198, 255, 255),
        font=f_sec,
    )

    dms_bench = [
        ("Carbon Final · BlackIron (本轮定稿)", carbon_imgs["BlackIron"], True),
        ("DMS_BattleRifle (真 DMS 官方无托/战斗步枪)", refs["dms_dir"] / "DMS_BattleRifle.png", False),
        ("DMS_AssaultRifle (真 DMS 官方突击步枪)", refs["dms_dir"] / "DMS_AssaultRifle.png", False),
        ("DMS_MarksmanRifle (真 DMS 官方精确射手步枪)", refs["dms_dir"] / "DMS_MarksmanRifle.png", False),
        ("DMS_SemiAutoRifle (真 DMS 官方半自动步枪)", refs["dms_dir"] / "DMS_SemiAutoRifle.png", False),
    ]
    col_w = (W_B - 88) // 5
    cw_dms = col_w - 14
    soil_dms = make_soil_patch(cw_dms - 4, 148, seed=101)
    for idx, (title, src, is_hero) in enumerate(dms_bench):
        ox = 44 + idx * col_w
        oy = 142
        cw = cw_dms
        border_col = (94, 182, 255, 255) if is_hero else (75, 80, 90, 255)
        draw.rounded_rectangle([ox, oy, ox + cw, oy + 304], radius=6, fill=(224, 223, 218, 255), outline=border_col, width=2 if is_hero else 1)
        board.alpha_composite(soil_dms, (ox + 2, oy + 154))
        draw.rectangle([ox, oy, ox + cw, oy + 28], fill=(44, 52, 64, 255) if is_hero else (46, 49, 56, 255))
        draw.text((ox + 10, oy + 5), title, fill=(255, 238, 175, 255) if is_hero else (225, 228, 234, 255), font=f_sm)

        sp = src if isinstance(src, Image.Image) else Image.open(src).convert("RGBA")
        # Light upper panel (0.72x full 512 canvas = 368px)
        paste_centered_sprite(board, sp, ox + cw // 2, oy + 92, target_canvas_px=368)
        # Soil lower panel: 0.62x + 96px + 64px
        paste_centered_sprite(board, sp, ox + int(cw * 0.38), oy + 228, target_canvas_px=280)
        paste_centered_sprite(board, sp, ox + cw - 105, oy + 205, target_canvas_px=96)
        paste_centered_sprite(board, sp, ox + cw - 36, oy + 215, target_canvas_px=64)
        draw.text((ox + cw - 132, oy + 258), "96px       64px", fill=(236, 230, 218, 255), font=f_sm)

    # --- Section B: 3 Colorways x 3 Editions (Carbon Final vs Astra v2 vs Neon v4) ---
    editions = [
        ("Oracle Carbon Final (本轮终稿 · 简练硬切+原枪神韵)", "carbon", (110, 215, 155, 255)),
        ("Astra v2 (形体忠实但内部偏碎/细描边渐变)", "astra", (130, 175, 235, 255)),
        ("Neon v4 (大面较整但盒式尾托/柔和渐变)", "neon", (215, 180, 120, 255)),
    ]

    three_col_w = (W_B - 76) // 3
    cw_three = three_col_w - 12
    soil_card = make_soil_patch(cw_three - 4, 206, seed=202)

    for row_idx, (vkey, fname, cn_name, en_name) in enumerate(VARIANTS):
        ry = 482 + row_idx * 492
        draw.rounded_rectangle([24, ry, W_B - 24, ry + 476], radius=10, fill=(32, 36, 42, 255), outline=(58, 64, 74, 255), width=1)
        draw.text(
            (42, ry + 10),
            f"配色方案 0{row_idx + 1} · {cn_name} ({en_name}) — 1:1 原尺寸 (512px) + 96px / 64px 游戏手持尺寸对比",
            fill=(238, 240, 245, 255),
            font=f_sec,
        )

        for col_idx, (ed_title, ed_key, accent_col) in enumerate(editions):
            cx0 = 40 + col_idx * three_col_w
            cy0 = ry + 44
            cw = three_col_w - 12
            is_carbon = ed_key == "carbon"

            if ed_key == "carbon":
                sp = carbon_imgs[vkey]
            elif ed_key == "astra":
                sp = Image.open(refs["astra_dir"] / ASTRA_FILES[vkey]).convert("RGBA")
            else:
                sp = Image.open(refs["neon_dir"] / NEON_FILES[vkey]).convert("RGBA")

            draw.rounded_rectangle(
                [cx0, cy0, cx0 + cw, cy0 + 418],
                radius=6,
                fill=(234, 233, 228, 255),
                outline=accent_col if is_carbon else (80, 86, 96, 255),
                width=2 if is_carbon else 1,
            )
            draw.rectangle([cx0, cy0, cx0 + cw, cy0 + 28], fill=(38, 52, 46, 255) if is_carbon else (44, 48, 56, 255))
            draw.text((cx0 + 12, cy0 + 5), ed_title, fill=accent_col, font=f_lbl)

            # Light UI 1:1 (512px) + 96px + 64px
            paste_centered_sprite(board, sp, cx0 + 272, cy0 + 118, target_canvas_px=512)
            paste_centered_sprite(board, sp, cx0 + cw - 82, cy0 + 86, target_canvas_px=96)
            paste_centered_sprite(board, sp, cx0 + cw - 82, cy0 + 168, target_canvas_px=64)
            draw.text((cx0 + cw - 98, cy0 + 34), "96px", fill=(60, 62, 66, 255), font=f_sm)
            draw.text((cx0 + cw - 98, cy0 + 126), "64px", fill=(60, 62, 66, 255), font=f_sm)

            # RimWorld Soil 1:1 (512px) + 96px + 64px
            board.alpha_composite(soil_card, (cx0 + 2, cy0 + 210))
            paste_centered_sprite(board, sp, cx0 + 272, cy0 + 312, target_canvas_px=512)
            paste_centered_sprite(board, sp, cx0 + cw - 82, cy0 + 276, target_canvas_px=96)
            paste_centered_sprite(board, sp, cx0 + cw - 82, cy0 + 362, target_canvas_px=64)
            draw.text((cx0 + cw - 98, cy0 + 224), "96px", fill=(235, 228, 215, 255), font=f_sm)
            draw.text((cx0 + cw - 98, cy0 + 318), "64px", fill=(235, 228, 215, 255), font=f_sm)

    save_deterministic_png(board, out_path)


def build_showcase_board(
    carbon_imgs: dict[str, Image.Image],
    refs: dict[str, Path],
    out_path: Path,
):
    """Board 2: Three-Colorway Multi-Background Showcase + 144/96/64px + CSLR4/LingxingBR/DMS Arsenal Lineup."""
    W_B, H_B = 2160, 1520
    board = Image.new("RGBA", (W_B, H_B), (24, 27, 32, 255))
    draw = ImageDraw.Draw(board)
    f_title = load_font(26, bold=True)
    f_sub = load_font(16, bold=False)
    f_sec = load_font(18, bold=True)
    f_lbl = load_font(15, bold=True)
    f_sm = load_font(13, bold=False)

    draw.text(
        (32, 22),
        "Oracle Carbon Final · 新一代无托智能步枪三色多背景总览与军械库同框验收板",
        fill=(242, 244, 248, 255),
        font=f_title,
    )
    draw.text(
        (32, 58),
        "纯正 90° 正交侧视 (483×188 px, 2.57:1)  |  同轴枪管颈与盒式制退器 (y=234.5)  |  144px / 96px / 64px 辨识度  |  CSLR4 / LingxingBR / DMS 同框",
        fill=(170, 178, 190, 255),
        font=f_sub,
    )

    col_w = (W_B - 76) // 3
    cw_show = col_w - 12
    soil_strip = make_soil_patch(cw_show - 16, 224, seed=303)

    for idx, (vkey, fname, cn_name, en_name) in enumerate(VARIANTS):
        ox = 38 + idx * col_w
        oy = 98
        cw = cw_show
        sp = carbon_imgs[vkey]

        draw.rounded_rectangle([ox, oy, ox + cw, oy + 936], radius=10, fill=(34, 38, 45, 255), outline=(72, 80, 92, 255), width=2)
        draw.text((ox + 16, oy + 12), f"{cn_name}  |  {fname}", fill=(242, 236, 210, 255), font=f_sec)
        draw.text((ox + 16, oy + 38), en_name, fill=(156, 166, 180, 255), font=f_sm)

        # Panel 1: Light UI (y: oy+66 .. oy+290)
        p1y = oy + 66
        draw.rounded_rectangle([ox + 8, p1y, ox + cw - 8, p1y + 224], radius=6, fill=(236, 235, 230, 255), outline=(180, 178, 172, 255))
        draw.text((ox + 18, p1y + 8), "浅色军械库 UI 底 (1:1 512px)", fill=(55, 58, 64, 255), font=f_sm)
        paste_centered_sprite(board, sp, ox + cw // 2, p1y + 122, target_canvas_px=512)

        # Panel 2: RimWorld Temperate Soil (y: oy+300 .. oy+524)
        p2y = oy + 300
        board.alpha_composite(soil_strip, (ox + 8, p2y))
        draw.rectangle([ox + 8, p2y, ox + cw - 8, p2y + 224], outline=(68, 60, 48, 255), width=1)
        draw.text((ox + 18, p2y + 8), "RimWorld 泥地地表底 (1:1 512px)", fill=(238, 232, 218, 255), font=f_sm)
        paste_centered_sprite(board, sp, ox + cw // 2, p2y + 122, target_canvas_px=512)

        # Panel 3: Dark Bunker Slate Floor (y: oy+534 .. oy+758)
        p3y = oy + 534
        draw.rounded_rectangle([ox + 8, p3y, ox + cw - 8, p3y + 224], radius=6, fill=(52, 56, 63, 255), outline=(82, 88, 98, 255))
        draw.text((ox + 18, p3y + 8), "暗色金属掩体地砖底 (1:1 512px)", fill=(208, 214, 224, 255), font=f_sm)
        paste_centered_sprite(board, sp, ox + cw // 2, p3y + 122, target_canvas_px=512)

        # Panel 4: Multi-Scale In-Game Readability Strip (144px / 96px / 64px on Soil & Light)
        p4y = oy + 768
        soil_mini = make_soil_patch((cw - 24) // 2, 154, seed=404 + idx)
        draw.rounded_rectangle([ox + 8, p4y, ox + cw - 8, p4y + 156], radius=6, fill=(228, 226, 220, 255), outline=(90, 96, 106, 255))
        board.alpha_composite(soil_mini, (ox + cw // 2 + 2, p4y + 1))
        draw.text((ox + 16, p4y + 6), "游戏内缩放实测 (浅底 144 / 96 / 64px)", fill=(50, 52, 58, 255), font=f_sm)
        draw.text((ox + cw // 2 + 12, p4y + 6), "泥地手持实测 (144 / 96 / 64px)", fill=(236, 230, 216, 255), font=f_sm)

        for half_idx, base_x in enumerate([ox + 12, ox + cw // 2 + 6]):
            paste_centered_sprite(board, sp, base_x + 82, p4y + 92, target_canvas_px=144)
            paste_centered_sprite(board, sp, base_x + 206, p4y + 92, target_canvas_px=96)
            paste_centered_sprite(board, sp, base_x + 292, p4y + 92, target_canvas_px=64)

    # --- Bottom Section: Arsenal Harmony Lineup with Mod Benchmarks (LingxingBR, CSLR4) & Official DMS ---
    ly = 1054
    draw.rounded_rectangle([38, ly, W_B - 38, H_B - 24], radius=10, fill=(33, 37, 44, 255), outline=(66, 74, 86, 255), width=2)
    draw.text(
        (58, ly + 14),
        "模组与 DMS 军械库同框协调性实测：CSLR4 (drawSize 1.42) · Carbon Final 智能步枪 (建议 drawSize ~1.02) · LingxingBR (drawSize 1.00) · DMS_BattleRifle",
        fill=(136, 208, 255, 255),
        font=f_sec,
    )

    lineup_soil = make_soil_patch(W_B - 116, 366, seed=505)
    board.alpha_composite(lineup_soil, (58, ly + 52))
    draw.rectangle([58, ly + 52, W_B - 58, ly + 418], outline=(78, 70, 56, 255), width=2)

    lineup_items = [
        ("CSLR4 狙击步枪 (标杆 drawSize=1.42)", refs["mod_weapon_dir"] / "CSLR4.png", int(96 * 1.42), 360),
        ("Carbon Final · 展会沙黄 (drawSize=1.02)", carbon_imgs["Sand"], int(96 * 1.02), 360),
        ("Carbon Final · 战术黑铁 (drawSize=1.02)", carbon_imgs["BlackIron"], int(96 * 1.02), 360),
        ("LingxingBR 凌星无托步枪 (标杆 drawSize=1.00)", refs["mod_weapon_dir"] / "LingxingBR.png", 96, 360),
        ("DMS_BattleRifle (真 DMS 原厂步枪)", refs["dms_dir"] / "DMS_BattleRifle.png", 102, 360),
    ]
    slot_w = (W_B - 136) // len(lineup_items)
    for idx, (lbl, src, game_px, big_px) in enumerate(lineup_items):
        sx = 68 + idx * slot_w + slot_w // 2
        sp = src if isinstance(src, Image.Image) else Image.open(src).convert("RGBA")
        draw.text((sx - slot_w // 2 + 16, ly + 64), lbl, fill=(244, 238, 224, 255), font=f_lbl)
        paste_centered_sprite(board, sp, sx, ly + 195, target_canvas_px=big_px)
        draw.rounded_rectangle([sx - 110, ly + 298, sx + 110, ly + 402], radius=6, fill=(72, 63, 50, 210), outline=(120, 108, 88, 255))
        paste_centered_sprite(board, sp, sx, ly + 350, target_canvas_px=game_px)
        draw.text((sx - 98, ly + 304), f"游戏内按比例手持 ({game_px}px)", fill=(224, 216, 198, 255), font=f_sm)

    save_deterministic_png(board, out_path)


def build_ref_closeups_board(
    carbon_imgs: dict[str, Image.Image],
    refs: dict[str, Path],
    out_path: Path,
):
    """Board 3: Zhuhai Airshow Real-Photo Orthographic Mapping + 3x Nearest-Neighbor Landmark Closeups."""
    W_B, H_B = 2160, 1660
    board = Image.new("RGBA", (W_B, H_B), (24, 27, 32, 255))
    draw = ImageDraw.Draw(board)
    f_title = load_font(26, bold=True)
    f_sub = load_font(16, bold=False)
    f_sec = load_font(18, bold=True)
    f_lbl = load_font(14, bold=True)
    f_sm = load_font(13, bold=False)

    draw.text(
        (32, 22),
        "Oracle Carbon Final · 珠海航展原枪实拍正交提炼对照与 3× 像素级关键局部特写板",
        fill=(242, 244, 248, 255),
        font=f_title,
    )
    draw.text(
        (32, 58),
        "上栏：实拍多视角参考与正交化/DMS减法取舍对照  |  下栏：三套配色 4 大核心识别区 3× 最近邻无损像素放大检视（零内部纯黑线、单连通扳机窗、窄蓝镀膜）",
        fill=(170, 178, 190, 255),
        font=f_sub,
    )

    # --- Top Section: Real Photos vs Carbon Final Orthographic Extraction ---
    draw.rounded_rectangle([28, 96, W_B - 28, 632], radius=10, fill=(33, 37, 44, 255), outline=(64, 72, 84, 255), width=2)
    draw.text((46, 108), "01 · 航展央视军事原枪实拍参考帧 vs. Carbon Final 纯正 90° 侧视正交定稿", fill=(134, 206, 255, 255), font=f_sec)

    photo_specs = [
        ("0095s.png (央视近正侧基准帧)", refs["zhuhai_dir"] / "candidates" / "smart_rifle_cctv_0095s.png", (0.52, 0.42, 0.99, 0.85)),
        ("01_3q_hero.png (双色拼块与制退器)", refs["zhuhai_dir"] / "frames" / "01_nextgen_smart_rifle_3q_hero.png", (0.06, 0.06, 0.86, 0.96)),
        ("03_handheld.png (手持整枪比例)", refs["zhuhai_dir"] / "frames" / "03_nextgen_smart_rifle_handheld_scale.png", (0.50, 0.33, 0.86, 0.72)),
        ("04_booth.png (虎口弧度与弹匣姿态)", refs["zhuhai_dir"] / "frames" / "04_smart_rifles_booth_overview.png", (0.72, 0.42, 1.00, 0.85)),
    ]
    pw = 316
    ph = 208
    for idx, (plbl, ppath, rel_crop) in enumerate(photo_specs):
        px = 46 + (idx % 2) * (pw + 16)
        py = 148 + (idx // 2) * (ph + 30)
        draw.rounded_rectangle([px, py, px + pw, py + ph + 20], radius=6, fill=(22, 25, 30, 255), outline=(72, 78, 88, 255))
        if ppath.exists():
            src_im = Image.open(ppath).convert("RGB")
            sw, sh = src_im.size
            cbox = (int(sw * rel_crop[0]), int(sh * rel_crop[1]), int(sw * rel_crop[2]), int(sh * rel_crop[3]))
            cropped = src_im.crop(cbox).resize((pw - 8, ph - 8), Image.Resampling.LANCZOS).convert("RGBA")
            board.alpha_composite(cropped, (px + 4, py + 4))
        draw.text((px + 10, py + ph - 1), plbl, fill=(210, 216, 226, 255), font=f_sm)

    # Right half of top section: Cleanly centered 1.65x Carbon Final Sand + 4 Anatomical Callout Notes (zero overlap!)
    rx0 = 724
    rw = (W_B - 48) - rx0
    draw.rounded_rectangle([rx0, 148, W_B - 48, 614], radius=8, fill=(235, 233, 226, 255), outline=(185, 150, 96, 255), width=2)
    draw.text(
        (rx0 + 22, 158),
        "Carbon Final (SmartRifle_Carbon_Sand.png) — 忠实原枪关键剪影 + 彻底 DMS 硬切块面减法 (1.65× 最近邻放大)",
        fill=(38, 34, 28, 255),
        font=f_sec,
    )
    # Tight bbox is [15, 161, 498, 349] (483x188) -> crop (12, 158, 501, 352) = 489x194 -> 1.60x = 782x310
    sand_crop = carbon_imgs["Sand"].crop((12, 158, 501, 352)).resize((782, 310), Image.Resampling.NEAREST)
    board.alpha_composite(sand_crop, (rx0 + (rw - 782) // 2, 192))

    notes = [
        "① 尾托与贴腮板：保留上贴腮板前缘斜切缺口、胶托倒角与下挂扣块，砍掉内部7处细碎线框",
        "② 弹匣井与弹匣：保留下倾护裙与双几何沙色嵌块，去除弹匣正面虚假4道亮横肋，回归DMS哑光",
        "③ 握把与护圈：保留宽阔虎口开放留白(25px)与双色环带，加大扳机窗净空实现干净单连通镂空",
        "④ 光瞄与前段：前罩唇边内嵌侧视窄蓝膜(无3/4大蓝圆眼)，护木45°切角+同轴制退器(无正面黑洞)",
    ]
    note_w = (rw - 56) // 2
    for n_i, n_txt in enumerate(notes):
        ny = 516 + (n_i // 2) * 44
        nx = rx0 + 20 + (n_i % 2) * (note_w + 16)
        draw.rounded_rectangle([nx, ny, nx + note_w, ny + 36], radius=5, fill=(44, 42, 38, 245))
        draw.text((nx + 12, ny + 8), n_txt, fill=(244, 236, 216, 255), font=f_sm)

    # --- Bottom Section: 3x Nearest-Neighbor Pixel Closeups (3 Colorways x 4 Landmark Zones) ---
    draw.rounded_rectangle([28, 650, W_B - 28, H_B - 24], radius=10, fill=(33, 37, 44, 255), outline=(64, 72, 84, 255), width=2)
    draw.text(
        (46, 662),
        "02 · 四大核心识别局部 3× 最近邻像素放大自检（左半暗底 / 右半浅底，直观检验黑底消锯齿与块面锐度）",
        fill=(134, 206, 255, 255),
        font=f_sec,
    )

    zones = [
        ("A · 光瞄前罩唇边与侧视窄蓝膜", (158, 160, 338, 224)),
        ("B · 尾托抛壳窗、双块弹匣井与弹匣", (14, 198, 178, 350)),
        ("C · 虎口留白、斜置握把与单连通扳机窗", (166, 244, 314, 334)),
        ("D · 护木正交切角、同轴枪管颈与制退器", (266, 206, 498, 266)),
    ]

    z_col_w = (W_B - 88) // 4
    for r_i, (vkey, fname, cn_name, _) in enumerate(VARIANTS):
        sp = carbon_imgs[vkey]
        ry = 704 + r_i * 304
        for c_i, (z_title, z_box) in enumerate(zones):
            zx = 44 + c_i * z_col_w
            zw = z_col_w - 12
            zh = 288
            draw.rounded_rectangle([zx, ry, zx + zw, ry + zh], radius=6, fill=(54, 58, 66, 255), outline=(86, 92, 104, 255))
            draw.rectangle([zx + zw // 2, ry + 28, zx + zw - 2, ry + zh - 2], fill=(228, 226, 220, 255))
            draw.rectangle([zx, ry, zx + zw, ry + 28], fill=(42, 46, 54, 255))
            draw.text((zx + 10, ry + 5), f"{cn_name} · {z_title}", fill=(230, 234, 242, 255), font=f_lbl)

            sub = sp.crop(z_box)
            sw_c, sh_c = sub.size
            scale = min((zw - 24) / sw_c, (zh - 44) / sh_c, 3.2)
            nw, nh = max(1, int(round(sw_c * scale))), max(1, int(round(sh_c * scale)))
            zoomed = sub.resize((nw, nh), Image.Resampling.NEAREST)
            board.alpha_composite(zoomed, (zx + (zw - nw) // 2, ry + 28 + (zh - 28 - nh) // 2))

    save_deterministic_png(board, out_path)


# ---------------------------------------------------------------------------
# Main Pipeline & Two-Process Byte-Exact Determinism Verification
# ---------------------------------------------------------------------------


def build_all(
    out_root: Path,
    refs: dict[str, Path],
    textures_only: bool = False,
) -> dict:
    final_dir = out_root / "final"
    final_dir.mkdir(parents=True, exist_ok=True)

    rendered: dict[str, Image.Image] = {}
    tex_metrics: dict[str, dict] = {}
    alpha_hashes: set[str] = set()

    for vkey, fname, _, _ in VARIANTS:
        im = render_smart_rifle(vkey)
        out_png = final_dir / fname
        save_deterministic_png(im, out_png)
        rendered[vkey] = im
        m = audit_texture(im, out_png)
        assert m["passed"], f"QA check failed for {fname}: {json.dumps(m, indent=2)}"
        tex_metrics[fname] = m
        alpha_hashes.add(m["alpha_sha256"])

    # Reference interior edge density benchmarks (recorded when available, omitted in --textures-only)
    style_benchmarks = {}
    if not textures_only:
        bench_candidates = {
            "DMS_AssaultRifle.png": refs["dms_dir"] / "DMS_AssaultRifle.png",
            "DMS_BattleRifle.png": refs["dms_dir"] / "DMS_BattleRifle.png",
            "DMS_MarksmanRifle.png": refs["dms_dir"] / "DMS_MarksmanRifle.png",
            "SmartRifle_Astra_Iron.png": refs["astra_dir"] / "SmartRifle_Astra_Iron.png",
            "SmartRifle_TacticalBlack.png": refs["neon_dir"] / "SmartRifle_TacticalBlack.png",
        }
        for bname, bp in bench_candidates.items():
            if bp.exists():
                style_benchmarks[bname] = {
                    "interior_edge_density": compute_interior_edge_density(Image.open(bp))
                }

    metrics_doc = {
        "edition": "Oracle Carbon Final",
        "all_passed": all(m["passed"] for m in tex_metrics.values()),
        "shared_alpha": len(alpha_hashes) == 1,
        "ssaa_per_axis": K,
        "nominal_external_outline_px": OUTER_OUTLINE_PX,
        "nominal_cutout_outline_px": CUTOUT_OUTLINE_PX,
        "textures": tex_metrics,
    }
    if style_benchmarks:
        metrics_doc["reference_interior_edge_density"] = style_benchmarks

    metrics_path = out_root / "texture_metrics.json"
    metrics_path.write_text(json.dumps(metrics_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if not textures_only:
        build_pk_board(rendered, refs, out_root / "Carbon_vs_Astra_vs_Neon_vs_DMS_PK.png")
        build_showcase_board(rendered, refs, out_root / "Carbon_Showcase.png")
        build_ref_closeups_board(rendered, refs, out_root / "Carbon_Ref_and_Closeups.png")

    return metrics_doc


def run_determinism_verification(script_path: Path, out_root: Path) -> dict:
    """Spawn two fresh Python processes with distinct PYTHONHASHSEEDs + an isolated --textures-only check."""
    tracked_rel_paths = [
        "final/SmartRifle_Carbon_Sand.png",
        "final/SmartRifle_Carbon_BlackIron.png",
        "final/SmartRifle_Carbon_FieldCamo.png",
        "texture_metrics.json",
        "Carbon_vs_Astra_vs_Neon_vs_DMS_PK.png",
        "Carbon_Showcase.png",
        "Carbon_Ref_and_Closeups.png",
    ]
    seeds = [137, 917]
    run_dirs: list[Path] = []
    tmp_parent = Path(tempfile.mkdtemp(prefix="carbon_smart_rifle_det_"))

    try:
        for idx, seed in enumerate(seeds, start=1):
            rdir = tmp_parent / f"run{idx}_seed{seed}"
            rdir.mkdir(parents=True, exist_ok=True)
            copied_script = rdir / script_path.name
            shutil.copy2(script_path, copied_script)
            env = os.environ.copy()
            env["PYTHONHASHSEED"] = str(seed)
            subprocess.run(
                [sys.executable, "-B", str(copied_script), "--skip-det"],
                cwd=str(rdir),
                env=env,
                check=True,
                capture_output=True,
                text=True,
            )
            run_dirs.append(rdir)

        # Standalone empty-folder --textures-only verification (seed 4099)
        iso_dir = tmp_parent / "isolated_textures_only"
        iso_dir.mkdir(parents=True, exist_ok=True)
        iso_script = iso_dir / script_path.name
        shutil.copy2(script_path, iso_script)
        env_iso = os.environ.copy()
        env_iso["PYTHONHASHSEED"] = "4099"
        subprocess.run(
            [sys.executable, "-B", str(iso_script), "--textures-only"],
            cwd=str(iso_dir),
            env=env_iso,
            check=True,
            capture_output=True,
            text=True,
        )

        files_report = {}
        all_identical = True
        for rel in tracked_rel_paths:
            p0 = out_root / rel
            p1 = run_dirs[0] / rel
            p2 = run_dirs[1] / rel
            b0, b1, b2 = p0.read_bytes(), p1.read_bytes(), p2.read_bytes()
            h0, h1, h2 = (
                hashlib.sha256(b0).hexdigest(),
                hashlib.sha256(b1).hexdigest(),
                hashlib.sha256(b2).hexdigest(),
            )
            byte_eq = (b0 == b1 == b2)
            sha_eq = (h0 == h1 == h2)
            entry = {
                "primary_sha256": h0,
                "run1_sha256": h1,
                "run2_sha256": h2,
                "bytes": len(b0),
                "byte_identical": byte_eq,
                "sha256_equal": sha_eq,
            }
            if rel.startswith("final/"):
                b_iso = (iso_dir / rel).read_bytes()
                h_iso = hashlib.sha256(b_iso).hexdigest()
                iso_eq = (b0 == b_iso)
                entry["isolated_textures_only_sha256"] = h_iso
                entry["isolated_textures_only_identical"] = iso_eq
                byte_eq = byte_eq and iso_eq
            files_report[rel] = entry
            all_identical = all_identical and byte_eq and sha_eq

        assert all_identical, f"Determinism mismatch: {json.dumps(files_report, indent=2)}"

        report = {
            "edition": "Oracle Carbon Final",
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pillow": PIL.__version__,
            "opencv": cv2.__version__,
            "generator_sha256": sha256_file(script_path),
            "two_fresh_python_processes": True,
            "isolated_textures_only_verified": True,
            "python_hash_seeds": seeds,
            "isolated_hash_seed": 4099,
            "all_byte_identical": all_identical,
            "all_sha256_equal": all_identical,
            "files": files_report,
        }
        (out_root / "determinism_report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        return report
    finally:
        shutil.rmtree(tmp_parent, ignore_errors=True)


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Generate Oracle Carbon Final Smart Rifle RimWorld/DMS textures.")
    ap.add_argument("--textures-only", action="store_true", help="Generate only final/*.png and texture_metrics.json with zero external reference reads.")
    ap.add_argument("--skip-det", action="store_true", help="Skip spawning two-process determinism verification.")
    ap.add_argument("--zhuhai-dir", type=Path, default=DEFAULT_REFS["zhuhai_dir"])
    ap.add_argument("--astra-dir", type=Path, default=DEFAULT_REFS["astra_dir"])
    ap.add_argument("--neon-dir", type=Path, default=DEFAULT_REFS["neon_dir"])
    ap.add_argument("--dms-dir", type=Path, default=DEFAULT_REFS["dms_dir"])
    ap.add_argument("--mod-weapon-dir", type=Path, default=DEFAULT_REFS["mod_weapon_dir"])
    return ap.parse_args()


def main() -> int:
    args = parse_args()
    refs = {
        "zhuhai_dir": args.zhuhai_dir,
        "astra_dir": args.astra_dir,
        "neon_dir": args.neon_dir,
        "dms_dir": args.dms_dir,
        "mod_weapon_dir": args.mod_weapon_dir,
    }
    build_all(ROOT, refs, textures_only=args.textures_only)
    if not args.textures_only and not args.skip_det:
        run_determinism_verification(Path(__file__).resolve(), ROOT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
