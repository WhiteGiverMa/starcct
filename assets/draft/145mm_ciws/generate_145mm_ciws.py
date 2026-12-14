"""Deterministic procedural vector texture generator for Zhuhai Airshow 14.5mm
Anti-Drone Weapon Stations in RimWorld DMS (The Dead Man's Switch) art style.

Generates 2 distinct weapon systems x 3 color schemes = 6 formal 1024x1024 RGBA PNGs:
  1. 3-Barrel Rotary 14.5mm CIWS (Tri-Barrel):
     - CIWS145_TriBarrel_DesertShow.png    (Zhuhai Airshow matte desert sand-tan)
     - CIWS145_TriBarrel_DMSBlackIron.png  (DMS classic matte charcoal / black-iron)
     - CIWS145_TriBarrel_MilitaryOlive.png (Field olive-green subtle digital camo + low-vis stencil)
  2. Single-Barrel 14.5mm RWS (Single-Barrel):
     - RWS145_SingleBarrel_DesertCamo.png    (Zhuhai Airshow desert sand + green/brown pixel camo)
     - RWS145_SingleBarrel_DMSBlackIron.png  (DMS classic matte charcoal / black-iron)
     - RWS145_SingleBarrel_MilitaryOlive.png (Field olive-green subtle digital camo + low-vis stencil)

Design & QA Invariants:
  - 4x SSAA (4096x4096 -> 1024x1024) Lanczos RGB + INTER_AREA Alpha downsampling.
  - Horizontal facing right, muzzle aligned near right edge (x ~ 978/1024).
  - Clean DMS outer black silhouette stroke (~7.6px @1024) & thinner inner cutout stroke (~3.8px @1024).
  - Zero internal dead-black hard lines; soft grey-value seams (0.76-0.84x) & matte planar/cylindrical shading.
  - RimWorld black-matted AA invariants: trans_rgb_nonzero == 0, semi_nonblack == 0.
  - Strictly deterministic (fixed PRNG seeds, byte-identical SHA256 across independent runs).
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

DEFAULT_OUT_DIR = Path(
    r"C:\Users\A1337\AppData\Local\Temp\opencode\145mm_ciws\final"
)
WS = Path(r"A:\SteamLibrary\steamapps\workshop\content\294100")
REF_GATEKEEPER = WS / r"3819799478\1.7\Textures\Things\Turrets\DMS_Gun_GateKeeper.png"
REF_GAU19 = WS / r"3819799478\1.7\Textures\Things\Weapons\DMS_Weapon_GAU19.png"
REF_VULCAN = WS / r"3819799478\1.7\Textures\Things\Weapons\DMS_Weapon_M61Vulcan.png"
REF_KPV = WS / r"3469398006\Textures\Things\Weapons\DMS_Weapon_KPV.png"

OUT_SIZE = 1024
SS = 4096
K = SS / OUT_SIZE  # 4.0

# Tight Y-band for exact distance transforms (both weapons live inside y=240..730)
DT_Y0 = int(220 * K)
DT_Y1 = int(780 * K)

TRI_VARIANTS = [
    ("desert_show", "CIWS145_TriBarrel_DesertShow.png", "Tri-Barrel A: Desert Show"),
    ("dms_black_iron", "CIWS145_TriBarrel_DMSBlackIron.png", "Tri-Barrel B: DMS Black-Iron"),
    ("military_olive", "CIWS145_TriBarrel_MilitaryOlive.png", "Tri-Barrel C: Military Olive"),
]

SINGLE_VARIANTS = [
    ("desert_camo", "RWS145_SingleBarrel_DesertCamo.png", "Single-Barrel A: Desert Pixel Camo"),
    ("dms_black_iron", "RWS145_SingleBarrel_DMSBlackIron.png", "Single-Barrel B: DMS Black-Iron"),
    ("military_olive", "RWS145_SingleBarrel_MilitaryOlive.png", "Single-Barrel C: Military Olive"),
]


# ---------------------------------------------------------------------------
# Vector & Matte Shading Primitives (design coordinates: 0..1024)
# ---------------------------------------------------------------------------


def _S(pts, k: float = K) -> np.ndarray:
    arr = np.asarray(pts, dtype=np.float64) * k * 16.0
    return np.round(arr).astype(np.int32)


def poly_mask(pts, ss: int = SS, k: float = K) -> np.ndarray:
    m = np.zeros((ss, ss), dtype=np.uint8)
    cv2.fillPoly(m, [_S(pts, k)], 255, lineType=cv2.LINE_AA, shift=4)
    return m


def rect_pts(x0: float, y0: float, x1: float, y1: float):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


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


def circle_mask(cx: float, cy: float, r: float, ss: int = SS, k: float = K) -> np.ndarray:
    m = np.zeros((ss, ss), dtype=np.uint8)
    cv2.circle(
        m,
        (int(round(cx * k * 16.0)), int(round(cy * k * 16.0))),
        max(1, int(round(r * k * 16.0))),
        255,
        thickness=-1,
        lineType=cv2.LINE_AA,
        shift=4,
    )
    return m


def rot_pts(pts, cx: float, cy: float, deg: float):
    rad = math.radians(deg)
    ca, sa = math.cos(rad), math.sin(rad)
    out = []
    for x, y in pts:
        dx, dy = x - cx, y - cy
        out.append((cx + dx * ca - dy * sa, cy + dx * sa + dy * ca))
    return out


def paint_layer(canvas: np.ndarray, fill, mask_u8: np.ndarray, opacity: float = 1.0):
    a = ((mask_u8.astype(np.float32) / 255.0) * opacity)[:, :, None]
    if isinstance(fill, (tuple, list, np.ndarray)) and np.ndim(fill) == 1:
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


def matte_cyl_y_mult(
    y_top: float, y_bot: float, top_gain: float = 1.09, bot_dark: float = 0.78
) -> np.ndarray:
    """Gentle DMS matte cylinder vertical lighting multiplier (zero glossy hotspot)."""
    ys = np.arange(SS, dtype=np.float32) / K
    t = np.clip((ys - y_top) / max(1e-3, y_bot - y_top), 0.0, 1.0)
    t_hi = np.clip(t / 0.28, 0.0, 1.0)
    t_lo = np.maximum(0.0, (t - 0.28) / 0.72)
    g = np.where(
        t < 0.28,
        1.02 + (top_gain - 1.02) * np.sin(t_hi * (math.pi * 0.5)),
        top_gain - (top_gain - bot_dark) * (t_lo ** 1.25),
    )
    return g[:, None, None].astype(np.float32)


def paint_shaded_poly(
    canvas: np.ndarray,
    pts,
    base_rgb,
    y_top: float,
    y_bot: float,
    top_gain: float = 1.08,
    bot_dark: float = 0.80,
    mask_override=None,
):
    m = mask_override if mask_override is not None else poly_mask(pts)
    mult = matte_cyl_y_mult(y_top, y_bot, top_gain=top_gain, bot_dark=bot_dark)
    col = np.array(base_rgb, dtype=np.float32)[None, None, :] * mult
    paint_layer(canvas, col, m)
    return m


def apply_digital_camo(
    canvas: np.ndarray,
    target_mask: np.ndarray,
    patches: list[tuple[tuple[float, float, float], float]],
    cell_px: float = 22.0,
    seed: int = 101,
    y_top: float = 260.0,
    y_bot: float = 720.0,
):
    """Bake crisp pixel/digital camo blocks into target_mask BEFORE final lighting."""
    rng = np.random.default_rng(seed)
    gw = int(math.ceil(OUT_SIZE / cell_px))
    gh = int(math.ceil(OUT_SIZE / cell_px))
    grid = np.zeros((gh, gw), dtype=np.int32)
    for idx, (_col, density) in enumerate(patches, start=1):
        n_blocks = int(gw * gh * density * 0.30)
        for _ in range(n_blocks):
            bx = int(rng.integers(0, gw))
            by = int(rng.integers(0, gh))
            bw = int(rng.choice([1, 2, 2]))
            bh = int(rng.choice([1, 1, 2]))
            grid[by : min(gh, by + bh), bx : min(gw, bx + bw)] = idx

    grid_ss = cv2.resize(grid.astype(np.uint8), (SS, SS), interpolation=cv2.INTER_NEAREST)
    mult = matte_cyl_y_mult(y_top, y_bot, top_gain=1.06, bot_dark=0.84)
    for idx, (col_rgb, _density) in enumerate(patches, start=1):
        pm = np.where((grid_ss == idx) & (target_mask > 0), target_mask, 0).astype(np.uint8)
        if pm.any():
            col = np.array(col_rgb, dtype=np.float32)[None, None, :] * mult
            paint_layer(canvas, col, pm, opacity=0.92)


def apply_micro_grain(canvas: np.ndarray, sil_mask: np.ndarray, strength: float = 2.4, seed: int = 42):
    """Very subtle matte powder-coat grain (deterministic)."""
    rng = np.random.default_rng(seed)
    noise_low = rng.normal(0.0, strength, size=(OUT_SIZE, OUT_SIZE, 1)).astype(np.float32)
    noise_ss = cv2.resize(noise_low, (SS, SS), interpolation=cv2.INTER_LINEAR)[:, :, None]
    a = (sil_mask.astype(np.float32) / 255.0)[:, :, None]
    canvas[:] = np.clip(canvas + noise_ss * a, 0.0, 255.0)


def apply_dms_outlines_and_downsample(
    canvas: np.ndarray,
    sil_mask: np.ndarray,
    outer_stroke_px: float = 7.6,
    inner_stroke_px: float = 3.8,
) -> Image.Image:
    """Apply clean DMS black outer silhouette outline & thinner inner-cutout outline,
    then downsample 4x SSAA -> 1024x1024 with strict RimWorld black-matted AA."""
    solid = sil_mask >= 128

    bg_u8 = (~solid).astype(np.uint8)
    _n_labels, labels = cv2.connectedComponents(bg_u8, connectivity=4)
    ext_label = int(labels[0, 0])
    ext_bg = labels == ext_label
    holes_bg = (~solid) & (~ext_bg)

    y0, y1 = DT_Y0, DT_Y1
    dist_from_solid = np.full((SS, SS), 1e6, dtype=np.float32)
    dist_from_solid[y0:y1, :] = distance_transform_edt(~solid[y0:y1, :])

    r_out = outer_stroke_px * K
    r_in = inner_stroke_px * K

    alpha_f = np.zeros((SS, SS), dtype=np.float32)
    alpha_f[solid] = 1.0

    ext_band = ext_bg & (dist_from_solid <= r_out + 1.5)
    alpha_ext = np.clip((r_out + 0.75 - dist_from_solid) / 1.5, 0.0, 1.0)
    alpha_f = np.where(ext_band, np.maximum(alpha_f, alpha_ext), alpha_f)

    if holes_bg.any():
        hole_band = holes_bg & (dist_from_solid <= r_in + 1.5)
        alpha_in = np.clip((r_in + 0.75 - dist_from_solid) / 1.5, 0.0, 1.0)
        alpha_f = np.where(hole_band, np.maximum(alpha_f, alpha_in), alpha_f)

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
        "transparent_regions": int(bg_cc - 1),
        "rgb_p10": np.percentile(rgb[mask_int], 10, axis=0).astype(int).tolist(),
        "rgb_p50": np.percentile(rgb[mask_int], 50, axis=0).astype(int).tolist(),
        "rgb_p90": np.percentile(rgb[mask_int], 90, axis=0).astype(int).tolist(),
    }


# ---------------------------------------------------------------------------
# Color Palettes
# ---------------------------------------------------------------------------


def get_palette(scheme: str) -> dict:
    if scheme in ("desert_show", "desert_camo"):
        return {
            "armor": (182, 172, 145),
            "armor_light": (196, 187, 160),
            "armor_dark": (146, 138, 114),
            "radome": (200, 192, 168),
            "radome_frame": (162, 154, 130),
            "truss": (188, 179, 152),
            "chute": (172, 162, 134),
            "chute_dark": (114, 106, 84),
            "barrel": (70, 74, 78),
            "barrel_hi": (92, 96, 100),
            "barrel_dark": (50, 53, 57),
            "cavity": (26, 28, 30),
            "lens_outer": (42, 46, 50),
            "lens_glass": (34, 52, 62),
            "lens_inner": (52, 78, 90),
            "laser_win": (62, 112, 76),
            "stencil": (116, 108, 86),
            "camo": [
                ((88, 110, 64), 0.24),
                ((144, 134, 104), 0.20),
                ((198, 190, 166), 0.14),
            ],
        }
    if scheme == "dms_black_iron":
        return {
            "armor": (88, 91, 93),
            "armor_light": (106, 109, 111),
            "armor_dark": (66, 68, 70),
            "radome": (128, 130, 132),
            "radome_frame": (82, 84, 86),
            "truss": (106, 109, 112),
            "chute": (118, 108, 84),
            "chute_dark": (74, 68, 54),
            "barrel": (66, 69, 72),
            "barrel_hi": (88, 91, 94),
            "barrel_dark": (46, 48, 51),
            "cavity": (24, 26, 28),
            "lens_outer": (44, 46, 48),
            "lens_glass": (34, 54, 66),
            "lens_inner": (56, 84, 98),
            "laser_win": (66, 116, 82),
            "stencil": (132, 134, 130),
            "camo": [],
        }
    if scheme == "military_olive":
        return {
            "armor": (98, 108, 84),
            "armor_light": (114, 124, 98),
            "armor_dark": (74, 82, 64),
            "radome": (120, 128, 104),
            "radome_frame": (84, 92, 72),
            "truss": (108, 118, 94),
            "chute": (110, 106, 84),
            "chute_dark": (70, 68, 54),
            "barrel": (64, 67, 70),
            "barrel_hi": (86, 89, 92),
            "barrel_dark": (46, 48, 51),
            "cavity": (24, 26, 28),
            "lens_outer": (42, 46, 44),
            "lens_glass": (32, 50, 58),
            "lens_inner": (50, 76, 86),
            "laser_win": (68, 118, 76),
            "stencil": (146, 148, 124),
            "camo": [
                ((76, 86, 66), 0.26),
                ((118, 124, 98), 0.20),
                ((88, 86, 72), 0.14),
            ],
        }
    raise ValueError(f"Unknown scheme: {scheme}")


# ---------------------------------------------------------------------------
# WEAPON 1: 14.5mm 3-Barrel Rotary Anti-Drone CIWS (三管近防版)
# ---------------------------------------------------------------------------


def build_tri_barrel_ciws(scheme: str) -> Image.Image:
    pal = get_palette(scheme)
    canvas = np.zeros((SS, SS, 3), dtype=np.float32)
    sil = np.zeros((SS, SS), dtype=np.uint8)

    def add_sil(m: np.ndarray):
        np.maximum(sil, m, out=sil)

    y_mid = 540.0

    # --- 1. Rear-Upper Tilted Compact Flat-Panel AESA Radar (Tighter, sleeker AESA profile!) ---
    arm_pts = [
        (178, 496),
        (232, 496),
        (246, 446),
        (200, 434),
        (166, 468),
    ]
    m_arm = paint_shaded_poly(canvas, arm_pts, pal["armor_dark"], 430, 502, 1.06, 0.80)
    add_sil(m_arm)
    m_hinge = circle_mask(204, 464, 13)
    paint_shaded_poly(canvas, [], pal["armor"], 448, 480, 1.08, 0.82, mask_override=m_hinge)
    modulate_layer(canvas, 0.78, circle_mask(204, 464, 6))

    # Sleeker flat-panel AESA slab tilted ~34 deg backward (facing up-right)
    rcx, rcy = 186.0, 386.0
    ang = 34.0
    r_back = rot_pts(chamfer_rect_pts(rcx - 66, rcy - 34, rcx + 58, rcy + 44, 7), rcx, rcy, ang)
    m_rback = paint_shaded_poly(canvas, r_back, pal["radome_frame"], 305, 455, 1.06, 0.78)
    add_sil(m_rback)

    # Prominent bright flat-panel AESA radome face
    r_face = rot_pts(chamfer_rect_pts(rcx - 74, rcy - 66, rcx + 74, rcy - 18, 6), rcx, rcy, ang)
    m_rface = paint_shaded_poly(canvas, r_face, pal["radome"], 290, 425, 1.08, 0.86)
    add_sil(m_rface)

    r_bezel = rot_pts(rect_pts(rcx - 64, rcy - 58, rcx + 64, rcy - 26), rcx, rcy, ang)
    modulate_stroke(canvas, r_bezel, 0.82, 2.2, closed=True, clip_mask=m_rface)
    for lx in range(-42, 36, 12):
        lp = rot_pts([(rcx + lx, rcy - 4), (rcx + lx, rcy + 26)], rcx, rcy, ang)
        modulate_stroke(canvas, lp, 0.74, 2.8, closed=False, clip_mask=m_rback)

    # --- 2. Arched Exposed Metallic Ammo-Feed Chute (with crisp ribbed link teeth!) ---
    chute_center = []
    n_seg = 16
    for i in range(n_seg + 1):
        t = i / n_seg
        px = 294.0 + t * 220.0
        py = 486.0 - math.sin(t * math.pi) * 102.0 - t * 6.0
        chute_center.append((px, py))

    chute_half_w = 24.0
    upper_edge, lower_edge = [], []
    normals = []
    for i, (px, py) in enumerate(chute_center):
        if i == 0:
            dx, dy = chute_center[1][0] - px, chute_center[1][1] - py
        elif i == len(chute_center) - 1:
            dx, dy = px - chute_center[i - 1][0], py - chute_center[i - 1][1]
        else:
            dx, dy = chute_center[i + 1][0] - chute_center[i - 1][0], chute_center[i + 1][1] - chute_center[i - 1][1]
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln, dx / ln
        normals.append((nx, ny))
        upper_edge.append((px + nx * chute_half_w, py + ny * chute_half_w))
        lower_edge.append((px - nx * chute_half_w, py - ny * chute_half_w))

    chute_poly = upper_edge + list(reversed(lower_edge))
    m_chute = paint_shaded_poly(canvas, chute_poly, pal["chute"], 355, 505, 1.08, 0.80)
    add_sil(m_chute)

    # Subtle articulated outer rib notches & crisp dark link grooves
    for i in range(1, n_seg):
        u0, l0 = upper_edge[i], lower_edge[i]
        p_top = (u0[0] * 0.88 + l0[0] * 0.12, u0[1] * 0.88 + l0[1] * 0.12)
        p_bot = (u0[0] * 0.12 + l0[0] * 0.88, u0[1] * 0.12 + l0[1] * 0.88)
        modulate_stroke(canvas, [p_top, p_bot], 0.62, 4.0, closed=False, clip_mask=m_chute)
        p_mid_a = (u0[0] * 0.58 + l0[0] * 0.42, u0[1] * 0.58 + l0[1] * 0.42)
        p_mid_b = (u0[0] * 0.42 + l0[0] * 0.58, u0[1] * 0.42 + l0[1] * 0.58)
        stroke_poly(canvas, [p_mid_a, p_mid_b], pal["chute_dark"], 5.8, closed=False, clip_mask=m_chute, opacity=0.80)

    modulate_stroke(canvas, chute_center, 0.78, 2.8, closed=False, clip_mask=m_chute)

    # --- 3. Main Breech / Electric Drive Receiver & Lower Turret Cradle ---
    base_pts = [
        (215, 622),
        (492, 622),
        (510, 646),
        (498, 686),
        (232, 686),
        (206, 654),
    ]
    m_base = paint_shaded_poly(canvas, base_pts, pal["armor_dark"], 618, 690, 1.04, 0.76)
    add_sil(m_base)

    recv_pts = [
        (198, 494),
        (308, 476),
        (498, 476),
        (536, 496),
        (536, 594),
        (498, 624),
        (218, 624),
        (188, 590),
        (188, 520),
    ]
    m_recv = paint_shaded_poly(canvas, recv_pts, pal["armor"], 472, 628, 1.08, 0.79)
    add_sil(m_recv)

    recv_top = [(310, 478), (496, 478), (528, 498), (304, 502)]
    paint_shaded_poly(canvas, recv_top, pal["armor_light"], 476, 504, 1.04, 0.94)

    motor_pts = chamfer_rect_pts(166, 508, 208, 598, 8)
    m_motor = paint_shaded_poly(canvas, motor_pts, pal["armor_dark"], 506, 600, 1.06, 0.78)
    add_sil(m_motor)

    # Apply Military Olive camo to receiver/base/radar BEFORE drawing EO turret so EO stays razor-clean!
    if scheme == "military_olive" and pal["camo"]:
        camo_target = np.maximum(np.maximum(m_recv, m_rback), m_base)
        apply_digital_camo(canvas, camo_target, pal["camo"], cell_px=22.0, seed=303, y_top=290, y_bot=690)
        chev = [(392, 524), (414, 524), (428, 542), (414, 560), (392, 560), (406, 542)]
        paint_layer(canvas, pal["stencil"], poly_mask(chev), opacity=0.44)
        chev2 = [(434, 524), (452, 524), (466, 542), (452, 560), (434, 560), (448, 542)]
        paint_layer(canvas, pal["stencil"], poly_mask(chev2), opacity=0.44)

    # Clean DMS grey-value panel seams on receiver & base
    modulate_stroke(canvas, [(368, 482), (368, 618)], 0.80, 2.8, closed=False, clip_mask=m_recv)
    modulate_stroke(canvas, [(484, 482), (484, 618)], 0.80, 2.8, closed=False, clip_mask=m_recv)
    modulate_stroke(canvas, [(372, 578), (480, 578)], 0.80, 2.4, closed=False, clip_mask=m_recv)
    for vx in [276, 336, 412]:
        modulate_layer(canvas, 0.78, poly_mask(rect_pts(vx, 646, vx + 38, 660)))

    # --- 4. Exposed 3-Barrel Rotary Cluster ---
    truss_x0, truss_x1 = 516.0, 748.0
    truss_y0, truss_y1 = y_mid - 44.0, y_mid + 44.0
    m_truss_cav = paint_shaded_poly(
        canvas,
        rect_pts(truss_x0, truss_y0 + 6, truss_x1, truss_y1 - 6),
        pal["cavity"],
        truss_y0,
        truss_y1,
        1.04,
        0.86,
    )
    add_sil(m_truss_cav)

    barrel_ys = [y_mid - 16.5, y_mid, y_mid + 16.5]
    barrel_r = 6.3
    for by in barrel_ys:
        bp = rect_pts(518, by - barrel_r, 972, by + barrel_r)
        mb = paint_shaded_poly(canvas, bp, pal["barrel"], by - barrel_r, by + barrel_r, 1.20, 0.74)
        add_sil(mb)
        hl = rect_pts(522, by - barrel_r + 1.5, 968, by - 1.0)
        paint_layer(canvas, pal["barrel_hi"], poly_mask(hl), opacity=0.42)

    for gy in [y_mid - 8.2, y_mid + 8.2]:
        stroke_poly(canvas, [(748, gy), (966, gy)], pal["cavity"], 3.8, closed=False)

    clamp1 = chamfer_rect_pts(838, y_mid - 25, 860, y_mid + 25, 3)
    m_c1 = paint_shaded_poly(canvas, clamp1, pal["barrel_hi"], y_mid - 25, y_mid + 25, 1.10, 0.74)
    add_sil(m_c1)
    modulate_stroke(canvas, [(849, y_mid - 23), (849, y_mid + 23)], 0.76, 2.2, closed=False, clip_mask=m_c1)

    mclamp = chamfer_rect_pts(926, y_mid - 27, 962, y_mid + 27, 4)
    m_mc = paint_shaded_poly(canvas, mclamp, pal["barrel_hi"], y_mid - 27, y_mid + 27, 1.12, 0.74)
    add_sil(m_mc)
    modulate_stroke(canvas, [(940, y_mid - 25), (940, y_mid + 25)], 0.72, 3.0, closed=False, clip_mask=m_mc)
    modulate_stroke(canvas, [(952, y_mid - 25), (952, y_mid + 25)], 0.76, 2.2, closed=False, clip_mask=m_mc)
    for by in barrel_ys:
        tip = chamfer_rect_pts(960, by - 6.8, 978, by + 6.8, 2)
        mt = paint_shaded_poly(canvas, tip, pal["barrel"], by - 7, by + 7, 1.12, 0.74)
        add_sil(mt)
        paint_layer(canvas, pal["cavity"], poly_mask(rect_pts(966, by - 2.6, 974, by + 2.6)))

    # --- 5. Open-Lattice Diamond/X-Truss Cylindrical Shroud ---
    rear_collar = chamfer_rect_pts(504, truss_y0 - 4, 534, truss_y1 + 4, 5)
    m_rc = paint_shaded_poly(canvas, rear_collar, pal["truss"], truss_y0 - 4, truss_y1 + 4, 1.08, 0.78)
    add_sil(m_rc)
    modulate_stroke(canvas, [(519, truss_y0 - 2), (519, truss_y1 + 2)], 0.80, 2.4, closed=False, clip_mask=m_rc)

    front_collar = chamfer_rect_pts(732, truss_y0 - 2, 756, truss_y1 + 2, 4)
    m_fc = paint_shaded_poly(canvas, front_collar, pal["truss"], truss_y0 - 2, truss_y1 + 2, 1.10, 0.78)
    add_sil(m_fc)
    modulate_stroke(canvas, [(744, truss_y0), (744, truss_y1)], 0.78, 2.5, closed=False, clip_mask=m_fc)

    top_rail = rect_pts(530, truss_y0, 736, truss_y0 + 11)
    bot_rail = rect_pts(530, truss_y1 - 11, 736, truss_y1)
    add_sil(paint_shaded_poly(canvas, top_rail, pal["armor_light"], truss_y0, truss_y0 + 14, 1.05, 0.90))
    add_sil(paint_shaded_poly(canvas, bot_rail, pal["armor_dark"], truss_y1 - 14, truss_y1, 1.02, 0.80))

    bay_edges = [534.0, 600.0, 666.0, 732.0]
    truss_mask = np.zeros((SS, SS), dtype=np.uint8)
    for i in range(3):
        bx0, bx1 = bay_edges[i], bay_edges[i + 1]
        if i > 0:
            cv2.polylines(
                truss_mask,
                [_S([(bx0, truss_y0 + 6), (bx0, truss_y1 - 6)])],
                False,
                255,
                max(1, int(round(8.5 * K))),
                cv2.LINE_AA,
                shift=4,
            )
        cv2.polylines(
            truss_mask,
            [_S([(bx0 + 2, truss_y0 + 7), (bx1 - 2, truss_y1 - 7)])],
            False,
            255,
            max(1, int(round(9.5 * K))),
            cv2.LINE_AA,
            shift=4,
        )
        cv2.polylines(
            truss_mask,
            [_S([(bx0 + 2, truss_y1 - 7), (bx1 - 2, truss_y0 + 7)])],
            False,
            255,
            max(1, int(round(9.5 * K))),
            cv2.LINE_AA,
            shift=4,
        )
    paint_shaded_poly(canvas, [], pal["truss"], truss_y0, truss_y1, 1.10, 0.78, mask_override=truss_mask)
    add_sil(truss_mask)

    # --- 6. Left-Side Dual-Lens EO/IR Tracking Turret (Drawn AFTER camo so lenses & housing stay crisp!) ---
    yoke_pts = chamfer_rect_pts(204, 526, 356, 634, 10)
    m_yoke = paint_shaded_poly(canvas, yoke_pts, pal["armor_dark"], 526, 636, 1.04, 0.76)
    add_sil(m_yoke)

    eo_pts = chamfer_rect_pts(218, 514, 344, 616, 10)
    m_eo = paint_shaded_poly(canvas, eo_pts, pal["armor_light"], 514, 618, 1.08, 0.80)
    add_sil(m_eo)
    modulate_stroke(canvas, chamfer_rect_pts(222, 518, 340, 612, 8), 0.84, 2.2, closed=True, clip_mask=m_eo)

    lcx, lcy = 266.0, 566.0
    m_lring = circle_mask(lcx, lcy, 38.0)
    paint_shaded_poly(canvas, [], pal["lens_outer"], lcy - 38, lcy + 38, 1.12, 0.74, mask_override=m_lring)
    m_lglass = circle_mask(lcx, lcy, 30.0)
    paint_shaded_poly(canvas, [], pal["lens_glass"], lcy - 30, lcy + 30, 1.15, 0.75, mask_override=m_lglass)
    m_linner = circle_mask(lcx, lcy, 17.0)
    paint_shaded_poly(canvas, [], pal["lens_inner"], lcy - 17, lcy + 17, 1.18, 0.80, mask_override=m_linner)
    m_ref = circle_mask(lcx - 9, lcy - 9, 6.5)
    paint_layer(canvas, (118, 148, 158), np.minimum(m_ref, m_lglass), opacity=0.45)

    s_cx, s_cy = 320.0, 546.0
    paint_shaded_poly(canvas, [], pal["lens_outer"], s_cy - 16, s_cy + 16, 1.10, 0.76, mask_override=circle_mask(s_cx, s_cy, 15.0))
    paint_shaded_poly(canvas, [], pal["lens_glass"], s_cy - 11, s_cy + 11, 1.14, 0.78, mask_override=circle_mask(s_cx, s_cy, 10.5))

    lw_pts = chamfer_rect_pts(312, 572, 330, 598, 3)
    paint_shaded_poly(canvas, lw_pts, pal["lens_outer"], 572, 598, 1.06, 0.82)
    paint_layer(canvas, pal["laser_win"], poly_mask(rect_pts(315, 575, 327, 595)))

    apply_micro_grain(canvas, sil, strength=2.4, seed=1451)
    return apply_dms_outlines_and_downsample(canvas, sil, outer_stroke_px=7.6, inner_stroke_px=3.8)


# ---------------------------------------------------------------------------
# WEAPON 2: 14.5mm Single-Barrel Heavy Machine Gun RWS (单管版)
# ---------------------------------------------------------------------------


def build_single_barrel_rws(scheme: str) -> Image.Image:
    pal = get_palette(scheme)
    canvas = np.zeros((SS, SS, 3), dtype=np.float32)
    sil = np.zeros((SS, SS), dtype=np.uint8)

    def add_sil(m: np.ndarray):
        np.maximum(sil, m, out=sil)

    y_mid = 520.0

    # --- 1. Tightened, Hunkered-Down Polygonal RWS Turret Hull (y=574..678) ---
    hull_pts = [
        (124, 594),
        (168, 574),
        (466, 574),
        (508, 600),
        (508, 654),
        (472, 680),
        (164, 680),
        (124, 654),
    ]
    m_hull = paint_shaded_poly(canvas, hull_pts, pal["armor"], 572, 682, 1.08, 0.77)
    add_sil(m_hull)

    ring_pts = chamfer_rect_pts(216, 678, 418, 706, 6)
    m_ring = paint_shaded_poly(canvas, ring_pts, pal["armor_dark"], 676, 708, 1.04, 0.74)
    add_sil(m_ring)

    # --- 2. Central Cylindrical Pedestal Column ---
    col_pts = chamfer_rect_pts(284, 434, 408, 580, 8)
    m_col = paint_shaded_poly(canvas, col_pts, pal["armor_light"], 432, 582, 1.07, 0.80)
    add_sil(m_col)

    # --- 3. Top-Mounted Square Flat-Panel AESA Radar (y=282..424, compact & punchy!) ---
    rneck = chamfer_rect_pts(298, 416, 394, 444, 4)
    m_rneck = paint_shaded_poly(canvas, rneck, pal["armor_dark"], 414, 446, 1.04, 0.78)
    add_sil(m_rneck)

    rad_pts = chamfer_rect_pts(270, 282, 422, 424, 7)
    m_rad = paint_shaded_poly(canvas, rad_pts, pal["radome"], 280, 426, 1.08, 0.84)
    add_sil(m_rad)
    rad_in = rect_pts(282, 294, 410, 412)
    modulate_stroke(canvas, rad_in, 0.83, 2.4, closed=True, clip_mask=m_rad)

    # --- 4. Rear-Left Rectangular Ammo Box & Feed Chute ---
    boot_pts = [(256, 472), (298, 478), (298, 544), (256, 554)]
    m_boot = paint_shaded_poly(canvas, boot_pts, pal["chute_dark"], 470, 556, 1.06, 0.78)
    add_sil(m_boot)

    ammo_pts = [
        (76, 464),
        (94, 446),
        (256, 446),
        (272, 462),
        (272, 582),
        (254, 594),
        (90, 594),
        (76, 576),
    ]
    m_ammo = paint_shaded_poly(canvas, ammo_pts, pal["armor"], 444, 596, 1.08, 0.78)
    add_sil(m_ammo)

    # --- 5. Scheme-Specific Same-Layer Pixel Camo (Applied BEFORE EO pod & latch seams!) ---
    if scheme == "desert_camo" and pal["camo"]:
        # Photo 4 deliberate clean blocky green/brown pixel camo clusters on lower hull & ammo box
        camo_target = np.maximum(m_hull, m_ammo)
        apply_digital_camo(canvas, camo_target, pal["camo"], cell_px=28.0, seed=408, y_top=444, y_bot=682)
        # Subtle light-khaki pixel cross on the square AESA radome (Photo 4!)
        cross_h = poly_mask(rect_pts(294, 338, 398, 368))
        cross_v = poly_mask(rect_pts(331, 301, 361, 405))
        m_cross = np.minimum(np.maximum(cross_h, cross_v), m_rad)
        paint_layer(canvas, (182, 174, 150), m_cross, opacity=0.48)

    elif scheme == "military_olive" and pal["camo"]:
        camo_target = np.maximum(np.maximum(m_hull, m_ammo), m_col)
        apply_digital_camo(canvas, camo_target, pal["camo"], cell_px=24.0, seed=505, y_top=430, y_bot=682)
        bar1 = poly_mask(rect_pts(204, 622, 260, 632))
        bar2 = poly_mask(rect_pts(204, 640, 242, 648))
        paint_layer(canvas, pal["stencil"], np.maximum(bar1, bar2), opacity=0.44)

    # Ammo box side reinforcement latch bar & seams
    latch_pts = chamfer_rect_pts(192, 502, 268, 524, 3)
    paint_shaded_poly(canvas, latch_pts, pal["armor_light"], 500, 526, 1.06, 0.86)
    modulate_stroke(canvas, [(96, 466), (252, 466)], 0.80, 2.6, closed=False, clip_mask=m_ammo)
    modulate_stroke(canvas, [(182, 452), (182, 588)], 0.80, 2.6, closed=False, clip_mask=m_ammo)

    # Hull & pedestal clean grey seams
    modulate_stroke(canvas, [(168, 580), (168, 674)], 0.80, 2.8, closed=False, clip_mask=m_hull)
    modulate_stroke(canvas, [(462, 580), (462, 674)], 0.80, 2.8, closed=False, clip_mask=m_hull)
    modulate_stroke(canvas, [(174, 606), (456, 606)], 0.82, 2.4, closed=False, clip_mask=m_hull)
    modulate_stroke(canvas, [(288, 510), (404, 510)], 0.80, 2.6, closed=False, clip_mask=m_col)

    # --- 6. Bold 14.5mm Heavy Barrel & Meatier Multi-Port Muzzle Brake ---
    root_pts = chamfer_rect_pts(454, y_mid - 23, 560, y_mid + 23, 5)
    m_root = paint_shaded_poly(canvas, root_pts, pal["barrel_dark"], y_mid - 23, y_mid + 23, 1.12, 0.75)
    add_sil(m_root)

    # Bolder tapered 14.5mm heavy barrel (26px -> 21px for crisp 96px/144px readability!)
    brl_pts = [
        (554, y_mid - 13.0),
        (900, y_mid - 10.5),
        (900, y_mid + 10.5),
        (554, y_mid + 13.0),
    ]
    m_brl = paint_shaded_poly(canvas, brl_pts, pal["barrel"], y_mid - 13, y_mid + 13, 1.20, 0.72)
    add_sil(m_brl)
    paint_layer(
        canvas,
        pal["barrel_hi"],
        poly_mask([(560, y_mid - 9.8), (894, y_mid - 7.8), (894, y_mid - 2.2), (560, y_mid - 3.2)]),
        opacity=0.42,
    )

    # Barrel muzzle-velocity programmer / reinforcement collar
    ring_b = chamfer_rect_pts(856, y_mid - 15, 884, y_mid + 15, 2)
    add_sil(paint_shaded_poly(canvas, ring_b, pal["barrel_hi"], y_mid - 15, y_mid + 15, 1.12, 0.74))

    # Iconic chunky multi-port 14.5mm muzzle brake (x=896..978, height=44px)
    mb_pts = [
        (896, y_mid - 15),
        (912, y_mid - 22),
        (966, y_mid - 22),
        (978, y_mid - 15),
        (978, y_mid + 15),
        (966, y_mid + 22),
        (912, y_mid + 22),
        (896, y_mid + 15),
    ]
    m_mb = paint_shaded_poly(canvas, mb_pts, pal["barrel"], y_mid - 22, y_mid + 22, 1.15, 0.72)
    add_sil(m_mb)
    for px in [916, 935, 954]:
        port = chamfer_rect_pts(px, y_mid - 13, px + 11, y_mid + 13, 2)
        paint_layer(canvas, pal["cavity"], poly_mask(port))

    # --- 7. Forward-Side EO/IR Optical Sight Pod (Drawn AFTER camo so lenses & bezels stay crisp!) ---
    eo_pts = chamfer_rect_pts(402, 460, 528, 584, 9)
    m_eo = paint_shaded_poly(canvas, eo_pts, pal["armor_light"], 458, 586, 1.08, 0.80)
    add_sil(m_eo)
    modulate_stroke(canvas, [(456, 466), (456, 578)], 0.80, 2.4, closed=False, clip_mask=m_eo)

    eo_face = chamfer_rect_pts(466, 470, 518, 574, 5)
    paint_shaded_poly(canvas, eo_face, pal["armor_dark"], 470, 574, 1.05, 0.78)
    paint_layer(canvas, pal["lens_outer"], poly_mask(chamfer_rect_pts(474, 480, 510, 514, 4)))
    paint_layer(canvas, pal["lens_glass"], poly_mask(rect_pts(478, 484, 506, 510)))
    paint_layer(canvas, pal["lens_inner"], poly_mask(rect_pts(482, 487, 497, 499)), opacity=0.55)
    tcx, tcy = 492.0, 544.0
    paint_shaded_poly(canvas, [], pal["lens_outer"], tcy - 20, tcy + 20, 1.10, 0.74, mask_override=circle_mask(tcx, tcy, 19.5))
    paint_shaded_poly(canvas, [], pal["lens_glass"], tcy - 14, tcy + 14, 1.15, 0.76, mask_override=circle_mask(tcx, tcy, 14.0))
    paint_shaded_poly(canvas, [], pal["lens_inner"], tcy - 8, tcy + 8, 1.18, 0.80, mask_override=circle_mask(tcx, tcy, 7.8))

    apply_micro_grain(canvas, sil, strength=2.4, seed=1452)
    return apply_dms_outlines_and_downsample(canvas, sil, outer_stroke_px=7.6, inner_stroke_px=3.8)


# ---------------------------------------------------------------------------
# Showcase & Detail Closeup Builders
# ---------------------------------------------------------------------------


def build_showcase(
    tri_sprites: dict[str, Image.Image],
    single_sprites: dict[str, Image.Image],
    out_path: Path,
):
    refs = []
    for lbl, p in [
        ("DMS REF: GateKeeper CIWS (TurretTop)", REF_GATEKEEPER),
        ("DMS REF: GAU-19 3-Barrel 12.7mm", REF_GAU19),
        ("DMS REF: M61 Vulcan (Mech/Turret)", REF_VULCAN),
        ("DMS REF: KPV 14.5mm Heavy MG", REF_KPV),
    ]:
        if p.exists():
            refs.append((lbl, Image.open(p).convert("RGBA")))

    entries = [
        ("TRI-BARREL A: Desert Show (Zhuhai 14.5mm CIWS)", tri_sprites["desert_show"]),
        ("TRI-BARREL B: DMS Black-Iron (14.5mm CIWS)", tri_sprites["dms_black_iron"]),
        ("TRI-BARREL C: Military Olive Camo (14.5mm CIWS)", tri_sprites["military_olive"]),
        ("SINGLE-BARREL A: Desert Pixel Camo (Zhuhai 14.5mm RWS)", single_sprites["desert_camo"]),
        ("SINGLE-BARREL B: DMS Black-Iron (14.5mm RWS)", single_sprites["dms_black_iron"]),
        ("SINGLE-BARREL C: Military Olive Camo (14.5mm RWS)", single_sprites["military_olive"]),
    ] + refs

    W = 1660
    row_h = 200
    H = len(entries) * row_h + 310
    sheet = Image.new("RGBA", (W, H), (26, 29, 34, 255))
    draw = ImageDraw.Draw(sheet)

    col_w = 810
    for idx, (title, im) in enumerate(entries):
        y0 = 14 + idx * row_h
        draw.rectangle([14, y0, 14 + col_w, y0 + row_h - 10], fill=(214, 218, 222, 255), outline=(88, 94, 102, 255))
        draw.text((24, y0 + 7), title + "  [Light UI]", fill=(20, 22, 26, 255))
        rx0 = 14 + col_w + 12
        draw.rectangle([rx0, y0, rx0 + col_w, y0 + row_h - 10], fill=(96, 89, 72, 255), outline=(62, 58, 48, 255))
        draw.text((rx0 + 10, y0 + 7), title + "  [RimWorld Terrain]", fill=(238, 234, 222, 255))

        crop = im.crop(im.getbbox())
        sc = min((col_w - 36) / crop.width, (row_h - 44) / crop.height)
        rs = crop.resize((max(1, int(round(crop.width * sc))), max(1, int(round(crop.height * sc)))), Image.Resampling.LANCZOS)
        py = y0 + 26 + (row_h - 36 - rs.height) // 2
        sheet.alpha_composite(rs, (14 + (col_w - rs.width) // 2, py))
        sheet.alpha_composite(rs, (rx0 + (col_w - rs.width) // 2, py))

    by0 = 14 + len(entries) * row_h + 6
    draw.rectangle([14, by0, W - 14, H - 12], fill=(86, 94, 68, 255), outline=(54, 60, 44, 255))
    draw.text(
        (24, by0 + 8),
        "In-Game Scale Preview on RimWorld Soil (Row 1: 288px | Row 2: 144px | Row 3: 96px)",
        fill=(242, 240, 230, 255),
    )

    scale_items = [
        ("Tri: Desert", tri_sprites["desert_show"]),
        ("Tri: DMS Iron", tri_sprites["dms_black_iron"]),
        ("Tri: Olive", tri_sprites["military_olive"]),
        ("Sgl: DesertCamo", single_sprites["desert_camo"]),
        ("Sgl: DMS Iron", single_sprites["dms_black_iron"]),
        ("Sgl: Olive", single_sprites["military_olive"]),
    ]
    if refs:
        scale_items.append(("REF: GateKeeper", refs[0][1]))
        if len(refs) > 1:
            scale_items.append(("REF: GAU-19", refs[1][1]))

    slot_w = (W - 36) // len(scale_items)
    for i, (lbl, im) in enumerate(scale_items):
        sx = 18 + i * slot_w
        draw.text((sx + 8, by0 + 28), lbl, fill=(238, 236, 226, 255))
        for _row_idx, (sz, oy, box_h) in enumerate([(288, 50, 108), (144, 166, 62), (96, 236, 46)]):
            rs = im.resize((sz, sz), Image.Resampling.LANCZOS)
            c = rs.crop(rs.getbbox())
            if c.width > slot_w - 10:
                f = (slot_w - 10) / c.width
                c = c.resize((max(1, int(round(c.width * f))), max(1, int(round(c.height * f)))), Image.Resampling.LANCZOS)
            sheet.alpha_composite(c, (sx + (slot_w - c.width) // 2, by0 + oy + max(0, (box_h - c.height) // 2)))

    sheet.convert("RGB").save(out_path)


def build_detail_closeups(
    tri_sprites: dict[str, Image.Image],
    single_sprites: dict[str, Image.Image],
    out_path: Path,
):
    panels = [
        ("1. Tri-Barrel: Diamond X-Truss & 3-Barrel Muzzle (Desert)", tri_sprites["desert_show"], (490, 460, 995, 620)),
        ("2. Tri-Barrel: Arched Ammo Chute & EO/Radar (Desert)", tri_sprites["desert_show"], (75, 275, 550, 695)),
        ("3. Tri-Barrel: Military Olive Clean EO + Stencil + Truss", tri_sprites["military_olive"], (160, 355, 995, 695)),
        ("4. Single-Barrel: Square AESA Radar & Pixel Camo Hull", single_sprites["desert_camo"], (60, 265, 550, 720)),
        ("5. Single-Barrel: Multi-Port 14.5mm Muzzle Brake (Desert)", single_sprites["desert_camo"], (755, 455, 995, 585)),
        ("6. Single-Barrel: DMS Black-Iron EO Pod & Barrel Root", single_sprites["dms_black_iron"], (250, 415, 610, 635)),
    ]

    cols, rows = 3, 2
    cw, ch = 560, 380
    sheet = Image.new("RGBA", (cols * cw + 24, rows * ch + 24), (28, 31, 36, 255))
    draw = ImageDraw.Draw(sheet)

    for idx, (title, im, box) in enumerate(panels):
        r, c = divmod(idx, cols)
        x0 = 12 + c * cw
        y0 = 12 + r * ch
        draw.rectangle([x0 + 4, y0 + 4, x0 + cw - 4, y0 + ch - 4], fill=(208, 212, 216, 255), outline=(80, 86, 94, 255))
        draw.text((x0 + 12, y0 + 10), title, fill=(18, 20, 24, 255))
        sub = im.crop(box)
        sc = min((cw - 28) / sub.width, (ch - 48) / sub.height)
        rs = sub.resize((max(1, int(round(sub.width * sc))), max(1, int(round(sub.height * sc)))), Image.Resampling.LANCZOS)
        sheet.alpha_composite(rs, (x0 + (cw - rs.width) // 2, y0 + 34 + (ch - 42 - rs.height) // 2))

    sheet.convert("RGB").save(out_path)


def main():
    parser = argparse.ArgumentParser(description="Generate 14.5mm Anti-Drone CIWS & RWS DMS textures.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_DIR, help="Output directory for final PNGs")
    parser.add_argument("--no-showcase", action="store_true", help="Skip showcase and closeup generation")
    args = parser.parse_args()

    out_dir: Path = args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    root_dir = out_dir.parent

    tri_sprites: dict[str, Image.Image] = {}
    single_sprites: dict[str, Image.Image] = {}
    report: dict[str, dict] = {}

    for key, fname, _lbl in TRI_VARIANTS:
        im = build_tri_barrel_ciws(key)
        p = out_dir / fname
        im.save(p)
        sha = hashlib.sha256(p.read_bytes()).hexdigest()
        m = inspect_sprite(im)
        m["sha256"] = sha
        report[fname] = m
        tri_sprites[key] = im
        print(f"[{fname}] bbox={m['bbox']} wh={m['bbox_wh']} trans_nz={m['trans_rgb_nonzero']} semi_nb={m['semi_nonblack']} cc={m['cc_alpha_gt_0']}/{m['cc_alpha_ge_128']} bg={m['transparent_regions']} sha={sha[:16]}")

    for key, fname, _lbl in SINGLE_VARIANTS:
        im = build_single_barrel_rws(key)
        p = out_dir / fname
        im.save(p)
        sha = hashlib.sha256(p.read_bytes()).hexdigest()
        m = inspect_sprite(im)
        m["sha256"] = sha
        report[fname] = m
        single_sprites[key] = im
        print(f"[{fname}] bbox={m['bbox']} wh={m['bbox_wh']} trans_nz={m['trans_rgb_nonzero']} semi_nb={m['semi_nonblack']} cc={m['cc_alpha_gt_0']}/{m['cc_alpha_ge_128']} bg={m['transparent_regions']} sha={sha[:16]}")

    (root_dir / "texture_metrics.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    if not args.no_showcase:
        sc_path = root_dir / "ciws145_showcase.png"
        dt_path = root_dir / "ciws145_detail_closeups.png"
        build_showcase(tri_sprites, single_sprites, sc_path)
        build_detail_closeups(tri_sprites, single_sprites, dt_path)
        print("Saved showcase:", sc_path)
        print("Saved closeups:", dt_path)


if __name__ == "__main__":
    main()
