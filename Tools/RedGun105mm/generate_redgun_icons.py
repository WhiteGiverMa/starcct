"""Deterministic 256x256 RGBA Red Cannon gizmo icons (CS/LR4 tactical icon grade).

Style matches Textures/UI/Icons/CSLR4_Mode_Scout.png & CSLR4_Mode_Precision.png:
- Transparent background (no cluttered circular coin plate)
- 8x SSAA (2048x2048 -> 256x256) with exact Euclidean distance-field smooth black outline
- Lanczos RGB + INTER_AREA alpha -> strict RimWorld black-matted AA (trans_nz=0, semi_nonblack=0)
- Zero randomness, byte-reproducible across independent runs

Outputs:
- Textures/UI/Icons/RedGun_Ammo_HEAT.png
- Textures/UI/Icons/RedGun_Ammo_HE.png
- Textures/UI/Icons/RedGun_Emblem_None.png
- Textures/UI/Icons/RedGun_Emblem_RedStar.png
- Textures/UI/Icons/RedGun_Style_BlackIron.png
- Textures/UI/Icons/RedGun_Style_GreenCamo.png
- Textures/UI/Icons/RedGun_Style_ParadeCamo.png

Usage from repo root:
    py -3.15 Tools/RedGun105mm/generate_redgun_icons.py
    py -3.15 Tools/RedGun105mm/generate_redgun_icons.py --preview <temp_dir>
"""

from __future__ import annotations

import argparse
import hashlib
import math
from pathlib import Path
import cv2
import numpy as np
from scipy.ndimage import distance_transform_edt
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Textures/UI/Icons"
WEAPON_DIR = ROOT / "Textures/Things/Item/Equipment/WeaponRanged"

OUT_SIZE = 256
SS = 2048
K = SS / OUT_SIZE  # 8.0


# ---------------------------------------------------------------------------
# Supersampled Vector & Distance-Field Primitives (design space: 0..256)
# ---------------------------------------------------------------------------


def _S(pts, k: float = K) -> np.ndarray:
    arr = np.asarray(pts, dtype=np.float64) * k * 16.0
    return np.round(arr).astype(np.int32)


def poly_mask(pts, ss: int = SS, k: float = K) -> np.ndarray:
    m = np.zeros((ss, ss), dtype=np.uint8)
    cv2.fillPoly(m, [_S(pts, k)], 255, lineType=cv2.LINE_AA, shift=4)
    return m


def circle_mask(
    cx: float, cy: float, r: float, ss: int = SS, k: float = K
) -> np.ndarray:
    m = np.zeros((ss, ss), dtype=np.uint8)
    cv2.circle(
        m,
        (int(round(cx * k * 16)), int(round(cy * k * 16))),
        int(round(r * k * 16)),
        255,
        -1,
        lineType=cv2.LINE_AA,
        shift=4,
    )
    return m


def thick_polyline_mask(pts, width_design: float, closed: bool = False) -> np.ndarray:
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
    return m


def arc_band_pts(
    cx: float,
    cy: float,
    r_in: float,
    r_out: float,
    a0_deg: float,
    a1_deg: float,
    steps: int = 40,
):
    angles = np.linspace(math.radians(a0_deg), math.radians(a1_deg), steps)
    outer = [(cx + r_out * math.cos(a), cy + r_out * math.sin(a)) for a in angles]
    inner = [
        (cx + r_in * math.cos(a), cy + r_in * math.sin(a)) for a in reversed(angles)
    ]
    return outer + inner


def paint_layer(canvas: np.ndarray, fill, mask_u8: np.ndarray, opacity: float = 1.0):
    a = ((mask_u8.astype(np.float32) / 255.0) * opacity)[:, :, None]
    if isinstance(fill, (tuple, list)):
        col = np.array(fill, dtype=np.float32)[None, None, :]
        canvas[:] = canvas * (1.0 - a) + col * a
    else:
        canvas[:] = canvas * (1.0 - a) + fill * a


def stroke_poly(
    canvas: np.ndarray,
    pts,
    color,
    width_design: float,
    closed: bool = True,
    clip_mask=None,
):
    if width_design <= 0:
        return
    m = thick_polyline_mask(pts, width_design, closed=closed)
    if clip_mask is not None:
        m = np.minimum(m, clip_mask)
    paint_layer(canvas, color, m)


def linear_grad_v(y0: float, y1: float, c_top, c_bot) -> np.ndarray:
    ys = np.arange(SS, dtype=np.float32) / K
    t = np.clip((ys - y0) / max(0.5, y1 - y0), 0.0, 1.0)[:, None]
    ct = np.array(c_top, dtype=np.float32)[None, :]
    cb = np.array(c_bot, dtype=np.float32)[None, :]
    row = ct * (1.0 - t) + cb * t
    return np.broadcast_to(row[:, None, :], (SS, SS, 3)).copy()


def linear_grad_h(x0: float, x1: float, c_left, c_right) -> np.ndarray:
    xs = np.arange(SS, dtype=np.float32) / K
    t = np.clip((xs - x0) / max(0.5, x1 - x0), 0.0, 1.0)[:, None]
    cl = np.array(c_left, dtype=np.float32)[None, :]
    cr = np.array(c_right, dtype=np.float32)[None, :]
    col = cl * (1.0 - t) + cr * t
    return np.broadcast_to(col[None, :, :], (SS, SS, 3)).copy()


def radial_grad(
    cx: float, cy: float, r_max: float, c_inner, c_mid, c_outer
) -> np.ndarray:
    ys = (np.arange(SS, dtype=np.float32) / K - cy)[:, None]
    xs = (np.arange(SS, dtype=np.float32) / K - cx)[None, :]
    t = np.clip(np.sqrt(xs * xs + ys * ys) / max(1.0, r_max), 0.0, 1.0)
    ci = np.array(c_inner, dtype=np.float32)[None, None, :]
    cm = np.array(c_mid, dtype=np.float32)[None, None, :]
    co = np.array(c_outer, dtype=np.float32)[None, None, :]
    w1 = np.clip(t / 0.45, 0.0, 1.0)[:, :, None]
    w2 = np.clip((t - 0.45) / 0.55, 0.0, 1.0)[:, :, None]
    return np.where(
        (t < 0.45)[:, :, None], ci * (1.0 - w1) + cm * w1, cm * (1.0 - w2) + co * w2
    )


def finalize_with_outline(
    canvas: np.ndarray, sil_mask: np.ndarray, outline_w: float = 5.4
) -> Image.Image:
    """Apply smooth Euclidean distance-field black outline & black-matted AA downsample to 256x256."""
    solid_bin = sil_mask >= 128
    dist_out = distance_transform_edt(~solid_bin) / K

    aa_half = 0.42
    alpha_f = np.clip((outline_w + aa_half - dist_out) / (2.0 * aa_half), 0.0, 1.0)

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
    # Strict RimWorld black-matted AA invariants
    out_rgb[out_a < 255] = 0
    return Image.fromarray(np.dstack([out_rgb, out_a]), mode="RGBA")


def add_hud_corners(canvas: np.ndarray, sil_mask: np.ndarray, color_hi, color_lo):
    """Tactical diagonal HUD brackets matching CSLR4_Mode_Scout.png."""
    tl_outer = [(20, 20), (62, 20), (62, 31), (31, 31), (31, 62), (20, 62)]
    br_outer = [(236, 236), (194, 236), (194, 225), (225, 225), (225, 194), (236, 194)]
    for pts in (tl_outer, br_outer):
        m = poly_mask(pts)
        sil_mask[:] = np.maximum(sil_mask, m)
        paint_layer(canvas, linear_grad_v(20, 236, color_hi, color_lo), m)


# ---------------------------------------------------------------------------
# 1. HEAT Ammo Icon: Shaped-Charge Warhead Piercing Sloped Armor + 45° Plasma Jet
# ---------------------------------------------------------------------------


def build_ammo_heat() -> Image.Image:
    canvas = np.zeros((SS, SS, 3), dtype=np.float32)
    sil = np.zeros((SS, SS), dtype=np.uint8)

    # --- Right side: 45-degree spall / shaped-charge penetration cone behind armor ---
    # Origin at breach point (136, 128), expanding cleanly to x=232 with +-22.5 deg cone!
    cx_b, cy_b = 136.0, 128.0
    # Outer hot-orange / crimson 45-deg jet cone (slightly jagged rear edge for explosive energy)
    cone_outer = [
        (cx_b, cy_b - 7),
        (228, 72),
        (216, 102),
        (238, 128),
        (216, 154),
        (228, 184),
        (cx_b, cy_b + 7),
    ]
    cone_mid = [
        (cx_b + 2, cy_b - 5),
        (214, 92),
        (206, 114),
        (230, 128),
        (206, 142),
        (214, 164),
        (cx_b + 2, cy_b + 5),
    ]
    # Core needle jet (white-gold molten copper stream piercing straight through)
    jet_core = [
        (cx_b - 2, cy_b - 3.5),
        (224, cy_b - 1.5),
        (234, cy_b),
        (224, cy_b + 1.5),
        (cx_b - 2, cy_b + 3.5),
    ]

    m_cone_out = poly_mask(cone_outer)
    m_cone_mid = poly_mask(cone_mid)
    m_jet_core = poly_mask(jet_core)
    sil = np.maximum(sil, m_cone_out)

    paint_layer(
        canvas, linear_grad_h(cx_b, 238, (242, 106, 36), (208, 42, 34)), m_cone_out
    )
    paint_layer(
        canvas, linear_grad_h(cx_b, 230, (255, 198, 78), (244, 124, 38)), m_cone_mid
    )
    paint_layer(
        canvas, linear_grad_h(cx_b, 234, (255, 252, 224), (255, 214, 106)), m_jet_core
    )

    # --- Center: Thick Sloped Rolled-Homogeneous Armor Plate (split cleanly at breach) ---
    # Upper armor block (tilted ~15 deg)
    armor_top = [
        (134, 40),
        (164, 46),
        (151, 116),
        (122, 110),
    ]
    # Lower armor block
    armor_bot = [
        (119, 146),
        (148, 140),
        (135, 214),
        (106, 208),
    ]
    for pts in (armor_top, armor_bot):
        m_a = poly_mask(pts)
        sil = np.maximum(sil, m_a)
        paint_layer(canvas, linear_grad_h(106, 164, (148, 158, 170), (76, 84, 94)), m_a)
        # Subtle bevel highlight along front face of armor
        stroke_poly(
            canvas, [pts[0], pts[3]], (194, 204, 216), 3.2, closed=False, clip_mask=m_a
        )
        # Glowing heated breach rim near center
    stroke_poly(
        canvas,
        [(122, 110), (151, 116)],
        (255, 176, 64),
        4.0,
        closed=False,
        clip_mask=poly_mask(armor_top),
    )
    stroke_poly(
        canvas,
        [(119, 146), (148, 140)],
        (255, 176, 64),
        4.0,
        closed=False,
        clip_mask=poly_mask(armor_bot),
    )

    # --- Left side: Sleek HEAT Fin-Stabilized Projectile (horizontal, razor-sharp silhouette) ---
    # Tail stabilizer fins (dark gunmetal + steel highlight)
    fin_top = [(18, 100), (48, 100), (60, 115), (28, 115)]
    fin_bot = [(18, 156), (48, 156), (60, 141), (28, 141)]
    tail_boom = [(22, 117), (58, 117), (58, 139), (22, 139)]
    # Main HEAT warhead body (olive/gold military band + sloped ballistic ogive + standoff probe)
    body_main = [
        (54, 110),
        (94, 110),
        (116, 121),
        (136, 124),
        (136, 132),
        (116, 135),
        (94, 146),
        (54, 146),
    ]
    # Driving band / yellow HEAT identification stripe
    band_gold = [(64, 110), (88, 110), (88, 146), (64, 146)]
    # Warhead ogive cone highlight
    ogive_hi = [(54, 112), (94, 112), (114, 122), (114, 127), (54, 127)]

    for pts in (fin_top, fin_bot, tail_boom):
        m = poly_mask(pts)
        sil = np.maximum(sil, m)
        paint_layer(canvas, linear_grad_v(100, 156, (132, 140, 150), (68, 74, 82)), m)

    m_body = poly_mask(body_main)
    sil = np.maximum(sil, m_body)
    paint_layer(canvas, linear_grad_v(110, 146, (108, 116, 124), (52, 58, 66)), m_body)
    paint_layer(
        canvas,
        linear_grad_v(110, 146, (250, 212, 94), (192, 138, 36)),
        np.minimum(poly_mask(band_gold), m_body),
    )
    # Subtle top specular strip along projectile
    paint_layer(
        canvas, (255, 246, 206), np.minimum(poly_mask(ogive_hi), m_body), opacity=0.28
    )
    # Dark separation between fins and body
    stroke_poly(
        canvas,
        [(55, 110), (55, 146)],
        (24, 26, 30),
        2.8,
        closed=False,
        clip_mask=m_body,
    )
    stroke_poly(
        canvas,
        [(94, 110), (94, 146)],
        (24, 26, 30),
        2.4,
        closed=False,
        clip_mask=m_body,
    )

    # Impact flash ring at breach point (unifies warhead tip + armor breach + jet)
    m_flash = circle_mask(cx_b, cy_b, 14.5)
    sil = np.maximum(sil, m_flash)
    paint_layer(
        canvas,
        radial_grad(cx_b, cy_b, 14.5, (255, 254, 236), (255, 216, 98), (242, 114, 38)),
        m_flash,
    )

    # Crisp tactical corner brackets (warm amber-gold)
    add_hud_corners(canvas, sil, (248, 208, 96), (206, 146, 44))

    return finalize_with_outline(canvas, sil, outline_w=5.2)


# ---------------------------------------------------------------------------
# 2. HE Ammo Icon: Asymmetric High-Explosive Blast + Shockwave Ring + Shrapnel
# ---------------------------------------------------------------------------


def build_ammo_he() -> Image.Image:
    canvas = np.zeros((SS, SS, 3), dtype=np.float32)
    sil = np.zeros((SS, SS), dtype=np.uint8)
    cx, cy = 128.0, 128.0

    # --- Outer segmented circular shockwave arcs (explicitly signals 3-cell circular AOE!) ---
    for a0, a1 in ((-74, -18), (16, 76), (106, 162), (196, 254)):
        pts_arc = arc_band_pts(cx, cy, 94.0, 106.0, a0, a1, steps=28)
        m_arc = poly_mask(pts_arc)
        sil = np.maximum(sil, m_arc)
        paint_layer(canvas, linear_grad_v(22, 234, (242, 92, 62), (186, 44, 38)), m_arc)
        # Bright inner lip on shockwave
        pts_lip = arc_band_pts(cx, cy, 94.0, 98.5, a0 + 2, a1 - 2, steps=24)
        paint_layer(
            canvas, (255, 168, 96), np.minimum(poly_mask(pts_lip), m_arc), opacity=0.75
        )

    # --- Irregular, dynamic asymmetric explosion burst (NOT a symmetric sun!) ---
    # Hand-crafted irregular 9-lobe blast polygon with varying lengths & angles
    outer_specs = [
        (-86, 90),
        (-58, 46),
        (-36, 84),
        (-8, 44),
        (12, 76),
        (38, 48),
        (62, 92),
        (96, 45),
        (124, 80),
        (154, 46),
        (178, 86),
        (210, 44),
        (236, 78),
        (258, 48),
    ]
    pts_blast_out = [
        (cx + r * math.cos(math.radians(ang)), cy + r * math.sin(math.radians(ang)))
        for ang, r in outer_specs
    ]
    pts_blast_mid = [
        (
            cx + r * 0.72 * math.cos(math.radians(ang + 4)),
            cy + r * 0.72 * math.sin(math.radians(ang + 4)),
        )
        for ang, r in outer_specs
    ]
    pts_blast_core = [
        (
            cx + r * 0.44 * math.cos(math.radians(ang - 3)),
            cy + r * 0.44 * math.sin(math.radians(ang - 3)),
        )
        for ang, r in outer_specs
    ]

    m_out = poly_mask(pts_blast_out)
    m_mid = poly_mask(pts_blast_mid)
    m_core = poly_mask(pts_blast_core)
    sil = np.maximum(sil, m_out)

    paint_layer(
        canvas,
        radial_grad(cx, cy, 92.0, (244, 112, 42), (218, 56, 38), (168, 32, 32)),
        m_out,
    )
    paint_layer(
        canvas,
        radial_grad(cx, cy, 68.0, (255, 224, 108), (252, 148, 46), (228, 76, 38)),
        m_mid,
    )
    paint_layer(
        canvas,
        radial_grad(cx, cy, 42.0, (255, 254, 232), (255, 236, 142), (255, 184, 68)),
        m_core,
    )

    # --- Flying dark-steel shrapnel shards radiating out through shockwave gaps ---
    shards = [
        [(194, 44), (214, 34), (206, 56)],
        [(214, 122), (236, 128), (214, 136)],
        [(188, 200), (208, 214), (184, 212)],
        [(44, 198), (30, 216), (56, 210)],
        [(36, 118), (18, 128), (38, 135)],
        [(56, 44), (42, 30), (66, 36)],
    ]
    for sp in shards:
        m_s = poly_mask(sp)
        sil = np.maximum(sil, m_s)
        paint_layer(
            canvas, linear_grad_v(30, 220, (214, 222, 232), (102, 110, 122)), m_s
        )

    return finalize_with_outline(canvas, sil, outline_w=5.2)


# ---------------------------------------------------------------------------
# 3. Paint Style Icons: Clean Transparent Diagonal Cannon + Matching Tactical HUD Frame
# ---------------------------------------------------------------------------


def chamfer_rect_pts(x0: float, y0: float, x1: float, y1: float, c: float):
    return [
        (x0 + c, y0),
        (x1 - c, y0),
        (x1, y0 + c),
        (x1, y1 - c),
        (x1 - c, y1),
        (x0 + c, y1),
        (x0, y1 - c),
        (x0, y0 + c),
    ]


def build_style_icon(
    style_kind: str, corner_hi, corner_lo, swatch_colors
) -> Image.Image:
    """Clean transparent-bg style icon: bold chamfered paint/camo sample tile + 3 bottom-left swatches."""
    canvas = np.zeros((SS, SS, 3), dtype=np.float32)
    sil = np.zeros((SS, SS), dtype=np.uint8)

    # Tactical corner brackets colored to match the paint scheme
    add_hud_corners(canvas, sil, corner_hi, corner_lo)

    # Central chamfered square paint/camo sample plate (x=58..198, y=42..182 -> 140x140 crisp swatch!)
    x0, y0, x1, y1 = 58.0, 42.0, 198.0, 182.0
    plate_pts = chamfer_rect_pts(x0, y0, x1, y1, 14.0)
    m_plate = poly_mask(plate_pts)
    sil = np.maximum(sil, m_plate)

    if style_kind == "black_iron":
        # Matte gunmetal armor plate with subtle diagonal metallic facets & crimson stripe accent
        paint_layer(canvas, linear_grad_v(y0, y1, (96, 99, 104), (54, 56, 60)), m_plate)
        facet_hi = [(x0, y0), (x1, y0), (x0 + 96, y0 + 58), (x0, y0 + 96)]
        paint_layer(
            canvas,
            linear_grad_v(y0, y0 + 96, (124, 128, 134), (82, 85, 90)),
            np.minimum(poly_mask(facet_hi), m_plate),
            opacity=0.65,
        )
        facet_lo = [(x1, y0 + 54), (x1, y1), (x0 + 52, y1)]
        paint_layer(
            canvas, (38, 40, 44), np.minimum(poly_mask(facet_lo), m_plate), opacity=0.55
        )
        # Sleek red-crimson horizontal accent stripe echoing the `=⭐=` emblem palette
        stripe_pts = [
            (x0 + 18, y0 + 106),
            (x1 - 18, y0 + 106),
            (x1 - 18, y0 + 116),
            (x0 + 18, y0 + 116),
        ]
        paint_layer(canvas, (184, 52, 46), np.minimum(poly_mask(stripe_pts), m_plate))
        stroke_poly(
            canvas,
            [(x0 + 18, y0 + 106), (x1 - 18, y0 + 106)],
            (210, 174, 92),
            2.0,
            closed=False,
            clip_mask=m_plate,
        )
    else:
        # Digital camouflage sample tile (crisp, bold 7x7 pixel-block grid legible even at 72px!)
        if style_kind == "green_camo":
            pal = [
                (86, 98, 72),  # 0: olive base
                (58, 70, 48),  # 1: deep forest
                (118, 128, 96),  # 2: sage light
                (44, 50, 40),  # 3: dark charcoal-olive
                (102, 108, 78),  # 4: khaki-olive
            ]
            grid = [
                [0, 0, 2, 2, 1, 1, 0],
                [1, 0, 0, 2, 1, 3, 3],
                [1, 1, 4, 4, 0, 0, 1],
                [3, 1, 4, 0, 0, 2, 2],
                [0, 0, 1, 1, 3, 2, 0],
                [2, 2, 1, 3, 3, 4, 4],
                [0, 1, 0, 0, 1, 1, 4],
            ]
        else:  # parade_camo
            pal = [
                (142, 134, 108),  # 0: parade sand base
                (168, 162, 140),  # 1: light warm stone
                (104, 112, 88),  # 2: gray-olive
                (76, 88, 60),  # 3: grass olive
                (62, 68, 52),  # 4: dark olive shadow
            ]
            grid = [
                [0, 0, 1, 1, 2, 2, 0],
                [2, 0, 0, 1, 3, 4, 0],
                [3, 3, 0, 0, 3, 2, 1],
                [4, 2, 0, 1, 1, 2, 2],
                [0, 0, 2, 3, 4, 0, 0],
                [1, 1, 3, 3, 0, 0, 2],
                [0, 2, 2, 0, 1, 3, 4],
            ]
        cell = (x1 - x0) / 7.0
        for r in range(7):
            for c in range(7):
                cx0 = x0 + c * cell
                cy0 = y0 + r * cell
                m_cell = np.minimum(
                    poly_mask(
                        [
                            (cx0, cy0),
                            (cx0 + cell + 0.6, cy0),
                            (cx0 + cell + 0.6, cy0 + cell + 0.6),
                            (cx0, cy0 + cell + 0.6),
                        ]
                    ),
                    m_plate,
                )
                paint_layer(canvas, pal[grid[r][c]], m_cell)
        # Very gentle matte top-to-bottom shading over camo tile
        ys = np.arange(SS, dtype=np.float32) / K
        t = np.clip((ys - y0) / (y1 - y0), 0.0, 1.0)
        mult = (1.06 - 0.14 * t)[:, None, None]
        plate_a = (m_plate.astype(np.float32) / 255.0)[:, :, None]
        canvas[:] = canvas * (1.0 - plate_a) + np.clip(canvas * mult, 0, 255) * plate_a

    # Subtle inner metallic rim highlight inside the chamfered sample plate
    inner_pts = chamfer_rect_pts(x0 + 3.5, y0 + 3.5, x1 - 3.5, y1 - 3.5, 11.0)
    stroke_poly(canvas, inner_pts, corner_hi, 2.2, closed=True, clip_mask=m_plate)

    # 3 crisp military paint swatch bars at bottom-left (kept per user request!)
    for i, col in enumerate(swatch_colors):
        sx0 = 24 + i * 32
        pts = [(sx0, 208), (sx0 + 24, 208), (sx0 + 18, 228), (sx0 - 6, 228)]
        m_sw = poly_mask(pts)
        sil = np.maximum(sil, m_sw)
        paint_layer(canvas, col, m_sw)

    return finalize_with_outline(canvas, sil, outline_w=5.2)


def star5_pts(
    cx: float, cy: float, r_outer: float, r_inner: float, angle_deg: float = -90.0
):
    pts = []
    for i in range(10):
        ang = math.radians(angle_deg + i * 36.0)
        r = r_outer if i % 2 == 0 else r_inner
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    return pts


def build_emblem_redstar() -> Image.Image:
    """Dedicated 256x256 tactical `=⭐=` Red Star emblem gizmo icon matching CS/LR4 / RedGun icon grade."""
    canvas = np.zeros((SS, SS, 3), dtype=np.float32)
    sil = np.zeros((SS, SS), dtype=np.uint8)

    # Diagonal tactical HUD brackets in crimson-gold
    add_hud_corners(canvas, sil, (238, 198, 92), (186, 134, 42))

    cx, cy = 128.0, 128.0
    # Left and right double military wing-bars (`= ⭐ =`)
    bar_h = 13.0
    bar_gap = 10.5
    bar_in_x = 46.0
    bar_out_x = 106.0
    for side in (-1.0, 1.0):
        for dy in (-bar_gap - bar_h * 0.5, bar_gap + bar_h * 0.5):
            yt = cy + dy - bar_h * 0.5
            yb = cy + dy + bar_h * 0.5
            if side < 0:
                pts = [
                    (cx - bar_out_x + 8.0, yt),
                    (cx - bar_in_x, yt),
                    (cx - bar_in_x + 5.0, yb),
                    (cx - bar_out_x, yb),
                ]
            else:
                pts = [
                    (cx + bar_in_x, yt),
                    (cx + bar_out_x, yt),
                    (cx + bar_out_x - 8.0, yb),
                    (cx + bar_in_x - 5.0, yb),
                ]
            m_b = poly_mask(pts)
            sil = np.maximum(sil, m_b)
            paint_layer(
                canvas, linear_grad_v(yt, yb, (226, 62, 54), (168, 34, 34)), m_b
            )
            stroke_poly(
                canvas,
                [pts[0], pts[1]],
                (242, 206, 98),
                2.8,
                closed=False,
                clip_mask=m_b,
            )

    # Bold centered five-pointed red star with faceted bevel & crisp gold trim
    s_pts = star5_pts(cx, cy + 3.0, 62.0, 24.5, angle_deg=-90.0)
    m_star = poly_mask(s_pts)
    sil = np.maximum(sil, m_star)
    paint_layer(
        canvas, linear_grad_v(cy - 60, cy + 60, (232, 66, 56), (164, 32, 32)), m_star
    )
    # Upper-left subtle facet highlight for crisp metallic enamel look
    top_facet = [s_pts[0], s_pts[1], s_pts[2], (cx, cy + 3.0), s_pts[8], s_pts[9]]
    paint_layer(
        canvas, (248, 102, 82), np.minimum(poly_mask(top_facet), m_star), opacity=0.45
    )
    # Crisp gold rim outline around the star
    stroke_poly(canvas, s_pts, (242, 204, 94), 4.2, closed=True, clip_mask=m_star)

    return finalize_with_outline(canvas, sil, outline_w=5.2)


def build_emblem_none() -> Image.Image:
    """Dedicated 256x256 tactical 'No Emblem' gizmo icon: clean empty HUD corner brackets."""
    canvas = np.zeros((SS, SS, 3), dtype=np.float32)
    sil = np.zeros((SS, SS), dtype=np.uint8)

    # Only the top-left and bottom-right HUD brackets with an intentionally empty center
    add_hud_corners(canvas, sil, (176, 184, 194), (108, 114, 122))

    return finalize_with_outline(canvas, sil, outline_w=5.2)


def inspect_icon(im: Image.Image, name: str):
    arr = np.array(im)
    rgb, a = arr[:, :, :3], arr[:, :, 3]
    trans_nz = int(np.any(rgb[a == 0] != 0, axis=-1).sum())
    semi_nz = int(np.any(rgb[(a > 0) & (a < 255)] != 0, axis=-1).sum())
    ys, xs = np.where(a > 0)
    bbox = (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))
    assert trans_nz == 0 and semi_nz == 0, f"{name}: failed black-matted AA check"
    return bbox


def build_preview(icons: list[tuple[str, Image.Image]], out_path: Path):
    """Build 256px + 72px RimWorld button-size visual comparison sheet."""
    cslr_scout = Image.open(OUT / "CSLR4_Mode_Scout.png").convert("RGBA")
    cslr_prec = Image.open(OUT / "CSLR4_Mode_Precision.png").convert("RGBA")
    all_items = icons + [
        ("REF: CSLR4 Scout", cslr_scout),
        ("REF: CSLR4 Prec", cslr_prec),
    ]

    cell_w = 240
    W = cell_w * len(all_items) + 24
    H = 440
    sheet = Image.new("RGBA", (W, H), (36, 39, 44, 255))
    draw = ImageDraw.Draw(sheet)

    for i, (lbl, im) in enumerate(all_items):
        x0 = 12 + i * cell_w
        draw.text((x0 + 10, 8), lbl, fill=(235, 238, 244, 255))
        # Top row: Light slate (180x180)
        draw.rectangle(
            [x0 + 8, 28, x0 + cell_w - 8, 220],
            fill=(198, 203, 210, 255),
            outline=(80, 85, 92, 255),
        )
        big = im.resize((176, 176), Image.Resampling.LANCZOS)
        sheet.alpha_composite(big, (x0 + (cell_w - 176) // 2, 36))

        # Bottom row: RimWorld dark gizmo button tile (75x75 button frame with 64px icon)
        draw.rectangle(
            [x0 + 8, 232, x0 + cell_w - 8, 424],
            fill=(48, 52, 58, 255),
            outline=(74, 78, 84, 255),
        )
        bx = x0 + (cell_w - 75) // 2
        by = 264
        draw.rectangle(
            [bx, by, bx + 75, by + 75],
            fill=(24, 27, 32, 255),
            outline=(146, 152, 160, 255),
            width=2,
        )
        sm = im.resize((64, 64), Image.Resampling.LANCZOS)
        sheet.alpha_composite(sm, (bx + 6, by + 6))
        draw.text((x0 + 36, by + 84), "72px RimWorld Gizmo", fill=(190, 196, 204, 255))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.convert("RGB").save(out_path)
    print("Saved icon preview:", out_path)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate Red Cannon 256x256 tactical UI icons."
    )
    parser.add_argument(
        "--preview",
        type=Path,
        default=None,
        help="Optional temp directory for preview sheet",
    )
    args = parser.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)

    specs = [
        ("RedGun_Ammo_HEAT.png", build_ammo_heat()),
        ("RedGun_Ammo_HE.png", build_ammo_he()),
        ("RedGun_Emblem_None.png", build_emblem_none()),
        ("RedGun_Emblem_RedStar.png", build_emblem_redstar()),
        (
            "RedGun_Style_BlackIron.png",
            build_style_icon(
                "black_iron",
                (176, 184, 194),
                (108, 114, 122),
                [(88, 90, 94), (62, 64, 68), (186, 54, 48)],
            ),
        ),
        (
            "RedGun_Style_GreenCamo.png",
            build_style_icon(
                "green_camo",
                (148, 186, 116),
                (84, 114, 64),
                [(88, 102, 74), (64, 76, 54), (118, 126, 98)],
            ),
        ),
        (
            "RedGun_Style_ParadeCamo.png",
            build_style_icon(
                "parade_camo",
                (214, 198, 148),
                (136, 124, 88),
                [(142, 134, 106), (98, 108, 82), (168, 162, 140)],
            ),
        ),
    ]

    for fname, im in specs:
        p = OUT / fname
        bbox = inspect_icon(im, fname)
        im.save(p)
        sha = hashlib.sha256(p.read_bytes()).hexdigest().upper()
        print(f"{fname}: 256x256 RGBA bbox={bbox} sha256={sha}")

    if args.preview is not None:
        build_preview(
            [(n.replace("RedGun_", "").replace(".png", ""), im) for n, im in specs],
            args.preview / "redgun_icons_preview.png",
        )


if __name__ == "__main__":
    main()
