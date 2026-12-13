"""Deterministic procedural texture generator for AyameICCT Lingxing Battle Rifle (QBU-88 LingYun Short-Barrel).

Iteration v2.1 — Restrained Matte Anodized Metal & Stippled Polymer Refinement:
- Preserves 100% of v2 QBU-88 LingYun Short-Barrel geometry, silhouette, cutouts, and Titanium-Taupe / Burnt-Bronze /
  Charcoal-Slate color harmony while removing localized tubular specular streaks (LPVO scope tube, muzzle brake,
  cheek rest top edge, upper chamfer sheen) in favor of broad, dry diffuse roll-offs and subtle anodized/mold micro-grain.
- Preserves all signature QBU-88 LingYun Short-Barrel landmarks (flipped to RimWorld muzzle-right standard,
  all watermarks removed):
  1. Compact bullpup silhouette with rear ribbed 5.8mm box magazine, sculpted cheek saddle & rubber buttpad;
  2. Titanium-taupe anodized monolithic upper with continuous top Picatinny rail, large transparent carry-handle
     cutout window, front cooling slots, and restrained micro red/white geometric index mark;
  3. Short heavy barrel, gas block/regulator & bead-blasted matte dual-chamber industrial muzzle brake;
  4. Matte charcoal-slate polymer lower, integrated trigger guard, angled pistol grip, stubby vertical foregrip,
     and side metallic sling D-ring;
  5. Deep burnt-bronze matte anodized LPVO scope on high dual-ring cantilever unimount with top elevation turret.

Outputs:
- Textures/Things/Item/Equipment/WeaponRanged/LingxingBR.png  (512x512 RGBA, black-matted AA)
- Tools/LingxingBR/preview_sheet.png                          (multi-bg 1x/4x/in-game + CSLR4 comparison)

Requires host Python 3.12+ with NumPy, SciPy, OpenCV, and Pillow. Zero randomness.

Usage from repo root:
    py -3.15 Tools/LingxingBR/generate_lingxing_br.py
    python Tools/LingxingBR/generate_lingxing_br.py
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

ROOT = Path(__file__).resolve().parents[2]
WEAPON_OUT = ROOT / "Textures/Things/Item/Equipment/WeaponRanged/LingxingBR.png"
CSLR4_REF = ROOT / "Textures/Things/Item/Equipment/WeaponRanged/CSLR4.png"
REDGUN_REF = ROOT / "Textures/Things/Item/Equipment/WeaponRanged/ZTZ100_105mm_BlackIron.png"
DMS_ASH12_REF = ROOT / "Ref/DMS-AncientCorps/Textures/Things/Weapons/DMS_Weapon_ASh12.png"
DEFAULT_PREVIEW_OUT = ROOT / "Tools/LingxingBR/preview_sheet.png"

OUT_SIZE = 512
SS = 4096
K = SS / OUT_SIZE  # 8.0x supersampling

# Band-restricted distance transform window (y=130..390 in 512 space leaves >35px margin)
DT_Y0 = int(130 * K)
DT_Y1 = int(390 * K)


# ---------------------------------------------------------------------------
# Supersampled Vector & Tonal Shading Primitives (design space: 0..512)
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


def circle_pts(cx: float, cy: float, r: float, steps: int = 48):
    angs = np.linspace(0.0, 2.0 * math.pi, steps, endpoint=False)
    return [(cx + r * math.cos(a), cy + r * math.sin(a)) for a in angs]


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


def cylinder_shader_v(
    y_top: float,
    y_bot: float,
    base_rgb,
    hi_rgb,
    shadow_rgb,
    hi_pos: float = 0.27,
    hi_width: float = 0.33,
) -> np.ndarray:
    """Wide, soft matte anodized diffuse cylinder roll-off (eliminates narrow glossy specular bands)."""
    ys = np.arange(SS, dtype=np.float32) / K
    t = np.clip((ys - y_top) / max(0.5, y_bot - y_top), 0.0, 1.0)
    body_w = np.maximum(0.0, np.sin(np.pi * t)) ** 0.42
    hi_w = 0.76 * np.exp(-0.5 * ((t - hi_pos) / max(0.26, hi_width)) ** 2)
    sh_w = np.clip((t - 0.58) / 0.42, 0.0, 1.0) ** 1.28
    top_edge_soft = 0.16 * (1.0 - np.clip(t / 0.11, 0.0, 1.0))

    base = np.array(base_rgb, dtype=np.float32)
    hi = np.array(hi_rgb, dtype=np.float32)
    sh = np.array(shadow_rgb, dtype=np.float32)

    row_rgb = sh[None, :] * (1.0 - 0.72 * (1.0 - body_w[:, None]) - 0.28)
    row_rgb = sh[None, :] * (0.28 * (1.0 - body_w[:, None])) + base[None, :] * (1.0 - 0.28 * (1.0 - body_w[:, None]))
    row_rgb = row_rgb * (1.0 - 0.58 * sh_w[:, None]) + sh[None, :] * (0.58 * sh_w[:, None])
    row_rgb = row_rgb * (1.0 - hi_w[:, None]) + hi[None, :] * hi_w[:, None]
    row_rgb = row_rgb * (1.0 - top_edge_soft[:, None]) + base[None, :] * top_edge_soft[:, None]
    return row_rgb[:, None, :]


def linear_shader_v(y_top: float, y_bot: float, top_rgb, mid_rgb, bot_rgb, split: float = 0.46) -> np.ndarray:
    ys = np.arange(SS, dtype=np.float32) / K
    t = np.clip((ys - y_top) / max(0.5, y_bot - y_top), 0.0, 1.0)
    top_c = np.array(top_rgb, dtype=np.float32)
    mid_c = np.array(mid_rgb, dtype=np.float32)
    bot_c = np.array(bot_rgb, dtype=np.float32)
    w1 = np.clip(t / split, 0.0, 1.0)[:, None]
    w2 = np.clip((t - split) / (1.0 - split), 0.0, 1.0)[:, None]
    row_rgb = np.where(
        (t < split)[:, None],
        top_c[None, :] * (1.0 - w1) + mid_c[None, :] * w1,
        mid_c[None, :] * (1.0 - w2) + bot_c[None, :] * w2,
    )
    return row_rgb[:, None, :]


def make_band_grain(seed: int, grid_size: int, strength: float) -> np.ndarray:
    """Deterministic micro-grain generated directly on the active Y-band [DT_Y0:DT_Y1]."""
    rng = np.random.default_rng(seed)
    bh = DT_Y1 - DT_Y0
    gh = max(32, int(round(grid_size * (bh / SS))))
    small = np.clip(
        rng.normal(0.0, strength, size=(gh, grid_size)).astype(np.float32),
        -strength * 1.9,
        strength * 1.9,
    )
    up = cv2.resize(small, (SS, bh), interpolation=cv2.INTER_LINEAR)
    return up[:, :, None]


# ---------------------------------------------------------------------------
# Main Weapon Sprite Synthesis: Lingxing Battle Rifle (512x512 RGBA)
# ---------------------------------------------------------------------------


def build_lingxing_br() -> Image.Image:
    # Tonal seams calibrated to CSLR4 & ZTZ100_105mm_BlackIron (crisp part joins, zero micro-noise)
    PART_JOIN = (19, 21, 26)
    POLY_SEAM = (27, 30, 36)
    TAUPE_SEAM = (60, 55, 52)
    SLOT_VOID = (16, 18, 22)

    # Matte Charcoal-Slate Polymer (rich multi-tier dark charcoal with clear top-lit bevel separation)
    POLY_TOP = (72, 77, 86)
    POLY_MID = (52, 56, 64)
    POLY_BOT = (36, 39, 46)
    POLY_RECESS = (32, 35, 42)
    POLY_RIM_HI = (94, 100, 110)

    # Soft-touch Cheek Rest & Matte Rubber Buttpad (crisp lit saddle top vs deep obsidian rubber)
    CHEEK_PAD_HI = (96, 102, 112)
    CHEEK_PAD_MID = (68, 72, 80)
    CHEEK_SKIRT_TOP = (64, 68, 76)
    CHEEK_SKIRT_MID = (48, 52, 59)
    RUBBER_TOP = (42, 44, 50)
    RUBBER_MID = (30, 32, 36)
    RUBBER_BOT = (21, 23, 27)

    # Titanium-Taupe / Grey-Brown Anodized Upper Receiver & Hollow Carry-Rail Handguard
    TAUPE_HI = (154, 144, 136)
    TAUPE_TOP = (142, 132, 124)
    TAUPE_MID = (118, 109, 103)
    TAUPE_BOT = (86, 79, 74)
    TAUPE_RECESS = (66, 61, 57)

    # Short Heavy Barrel Steel & Bead-Blasted Matte Industrial Muzzle Brake
    BARREL_BASE = (74, 78, 85)
    BARREL_HI = (104, 109, 118)
    BARREL_SHAD = (38, 41, 47)

    BRAKE_MID = (138, 143, 152)
    BRAKE_HI = (166, 172, 182)
    BRAKE_SHAD = (80, 85, 93)

    # Deep Burnt-Bronze / Dark-Brown Matte Anodized LPVO Optic (rich bronze hue with deeper underside roll-off)
    BRONZE_BASE = (112, 76, 60)
    BRONZE_HI = (142, 100, 80)
    BRONZE_SHAD = (50, 33, 26)
    BRONZE_RIM = (156, 115, 93)

    # Matte Black Anodized Unimount & Magnification Collar (deep dark slate-black contrasting against bronze scope)
    MOUNT_TOP = (74, 79, 87)
    MOUNT_MID = (46, 50, 57)
    MOUNT_BOT = (26, 29, 34)

    canvas = np.zeros((SS, SS, 3), dtype=np.float32)
    sil_mask = np.zeros((SS, SS), dtype=np.uint8)
    fine_sil_mask = np.zeros((SS, SS), dtype=np.uint8)
    hole_mask = np.zeros((SS, SS), dtype=np.uint8)
    metal_mask = np.zeros((SS, SS), dtype=np.uint8)
    polymer_mask = np.zeros((SS, SS), dtype=np.uint8)

    def add_part(
        pts,
        fill,
        seam_w: float = 1.05,
        seam_col=PART_JOIN,
        in_sil: bool = True,
        material: str = "metal",
    ):
        m = poly_mask(pts)
        if in_sil:
            np.maximum(sil_mask, m, out=sil_mask)
        if material == "metal":
            np.maximum(metal_mask, m, out=metal_mask)
            polymer_mask[m > 127] = 0
        elif material == "polymer":
            np.maximum(polymer_mask, m, out=polymer_mask)
            metal_mask[m > 127] = 0
        else:
            metal_mask[m > 127] = 0
            polymer_mask[m > 127] = 0
        paint_layer(canvas, fill, m)
        if seam_w > 0:
            stroke_poly(canvas, pts, seam_col, seam_w, closed=True)
        return m

    def draw_pocket(pts, fill_color, seam_color=POLY_SEAM, rim_hi_color=POLY_RIM_HI, seam_w: float = 0.85, clip=None):
        pm = poly_mask(pts)
        if clip is not None:
            pm = np.minimum(pm, clip)
        paint_layer(canvas, fill_color, pm)
        sh_shift = np.zeros_like(pm)
        d_sh = int(round(1.1 * K))
        sh_shift[d_sh:, d_sh // 2 :] = pm[:-d_sh, : -(d_sh // 2)]
        top_sh = np.minimum(pm, 255 - sh_shift)
        paint_layer(canvas, (22, 25, 30), top_sh, opacity=0.66)

        hi_shift = np.zeros_like(pm)
        d_hi = int(round(1.0 * K))
        hi_shift[:-d_hi, : -(d_hi // 2)] = pm[d_hi:, d_hi // 2 :]
        bot_hi = np.minimum(pm, 255 - hi_shift)
        paint_layer(canvas, rim_hi_color, bot_hi, opacity=0.42)
        if seam_w > 0:
            stroke_poly(canvas, pts, seam_color, seam_w, closed=True, clip_mask=clip)

    # Horizontal sleekness span: x = 27.0 (buttpad) .. 485.0 (muzzle brake crown) -> solid width 458px
    # Bore centerline: y = 253.5 (aligned within 3px of CSLR4.png bore line & 256 canvas center)

    # -----------------------------------------------------------------------
    # 1. Short Heavy Barrel, Gas Block & Dual-Chamber Industrial Muzzle Brake
    # -----------------------------------------------------------------------
    barrel_pts = rrect_pts(430.0, 247.0, 460.0, 259.8, 0.8)
    barrel_grad = cylinder_shader_v(247.0, 259.8, BARREL_BASE, BARREL_HI, BARREL_SHAD, hi_pos=0.27, hi_width=0.34)
    m_barrel = add_part(barrel_pts, barrel_grad, seam_w=1.0, material="metal")

    # Clean machined oval recess on gas sleeve & barrel shoulder collar
    gas_flute = rrect_pts(437.5, 249.8, 447.5, 256.8, 2.0)
    draw_pocket(gas_flute, (54, 58, 65), seam_color=POLY_SEAM, rim_hi_color=(104, 109, 117), seam_w=0.75, clip=m_barrel)

    collar_pts = rrect_pts(456.2, 246.0, 460.4, 260.8, 0.7)
    add_part(collar_pts, barrel_grad, seam_w=0.95, material="metal")

    # Flush gas block & compact stainless gas regulator plug (no narrow air gap that fills with black outline)
    gas_block_pts = rrect_pts(431.5, 240.0, 442.2, 247.6, 0.8)
    add_part(gas_block_pts, linear_shader_v(240.0, 247.6, POLY_TOP, BARREL_BASE, BARREL_SHAD), seam_w=0.95, material="metal")
    reg_pin_pts = rrect_pts(441.6, 241.2, 446.6, 246.4, 0.7)
    add_part(reg_pin_pts, cylinder_shader_v(241.2, 246.4, BRAKE_MID, BRAKE_HI, BRAKE_SHAD), seam_w=0.85, material="metal")

    # Dual-Chamber Industrial Muzzle Brake (clean bead-blasted matte steel + 2 bold blast ports)
    brake_grad = cylinder_shader_v(245.2, 261.6, BRAKE_MID, BRAKE_HI, BRAKE_SHAD, hi_pos=0.27, hi_width=0.34)
    brake_rear_pts = rrect_pts(460.0, 246.2, 468.8, 260.6, 0.7)
    m_brake_r = add_part(brake_rear_pts, brake_grad, seam_w=0.95, material="metal")
    for gx in (463.0, 465.8):
        stroke_poly(canvas, [(gx, 247.0), (gx, 259.8)], (96, 102, 112), 1.0, closed=False, clip_mask=m_brake_r)

    brake_body_pts = rounded_poly(
        [(468.4, 245.2), (484.2, 245.2), (485.6, 246.6), (485.6, 260.2), (484.2, 261.6), (468.4, 261.6)],
        [0.6, 0.8, 0.8, 0.8, 0.8, 0.6],
    )
    m_brake_b = add_part(brake_body_pts, brake_grad, seam_w=1.05, material="metal")
    for px0, px1 in ((471.0, 476.0), (478.6, 483.0)):
        port_pts = rrect_pts(px0, 248.3, px1, 258.5, 0.9)
        paint_layer(canvas, SLOT_VOID, poly_mask(port_pts))
        stroke_poly(canvas, [(px1 + 0.4, 248.8), (px1 + 0.4, 258.0)], BRAKE_HI, 0.8, closed=False, clip_mask=m_brake_b, opacity=0.62)

    # -----------------------------------------------------------------------
    # 2. Rear Bullpup Box Magazine (5.8mm Heavy AP Ribbed Polymer Mag)
    # -----------------------------------------------------------------------
    mag_body_pts = [
        (124.2, 270.0),
        (172.5, 270.0),
        (171.2, 340.5),
        (122.4, 340.5),
    ]
    mag_grad = linear_shader_v(270.0, 341.0, (58, 62, 70), (45, 49, 56), (33, 36, 42))
    m_mag = add_part(mag_body_pts, mag_grad, seam_w=1.15, material="polymer")

    # Upper magwell cast shadow
    paint_layer(
        canvas,
        (20, 22, 27),
        np.minimum(m_mag, poly_mask(rrect_pts(122.0, 270.0, 173.5, 277.2, 0.4))),
        opacity=0.72,
    )

    # Clean 3-bay horizontal waffle pockets + vertical rear spine rib (zero watermark)
    for wy0, wy1 in ((280.5, 294.0), (298.2, 312.4), (316.6, 331.8)):
        w_pts = rrect_pts(128.2, wy0, 151.2, wy1, 1.3)
        draw_pocket(w_pts, POLY_RECESS, seam_color=POLY_SEAM, rim_hi_color=(86, 91, 100), seam_w=0.8, clip=m_mag)

    spine_pts = rounded_poly(
        [(156.0, 280.8), (166.8, 279.6), (165.8, 332.2), (155.0, 332.2)],
        1.2,
    )
    draw_pocket(spine_pts, (38, 41, 48), seam_color=POLY_SEAM, rim_hi_color=(86, 91, 100), seam_w=0.8, clip=m_mag)

    # Flared magazine baseplate
    mag_base_pts = rounded_poly(
        [(120.8, 338.8), (172.8, 338.8), (172.5, 344.2), (121.0, 344.2)],
        1.2,
    )
    add_part(mag_base_pts, linear_shader_v(338.8, 344.2, (74, 78, 85), RUBBER_MID, RUBBER_BOT), seam_w=1.1, material="rubber")

    # Rear magazine catch tab
    paddle_pts = rounded_poly([(116.5, 275.5), (122.8, 275.5), (121.5, 285.8), (117.0, 284.8)], 0.8)
    add_part(paddle_pts, POLY_MID, seam_w=0.95, material="polymer")

    # -----------------------------------------------------------------------
    # 3. Bullpup Polymer Buttstock, Rubber Buttpad & Sculpted Cheek Rest
    # -----------------------------------------------------------------------
    stock_pts = rounded_poly(
        [
            (36.2, 233.5),
            (185.5, 233.5),
            (185.5, 271.2),
            (173.5, 275.8),
            (81.5, 275.8),
            (64.5, 298.5),
            (36.2, 298.5),
        ],
        [0.5, 0.5, 1.0, 1.5, 2.0, 2.2, 0.8],
    )
    m_stock = add_part(stock_pts, linear_shader_v(233.5, 298.5, POLY_TOP, POLY_MID, POLY_BOT), seam_w=1.15, material="polymer")

    # Stock toe rail block (clean silhouette block without micro-dots)
    toe_rail_pts = rrect_pts(41.5, 297.8, 63.5, 301.8, 0.9)
    add_part(toe_rail_pts, RUBBER_MID, seam_w=0.95, material="rubber")

    # Restrained tonal panel division & horizontal sling slot on stock
    stroke_poly(canvas, [(46.2, 234.2), (46.2, 297.8)], POLY_SEAM, 1.1, closed=False, clip_mask=m_stock)
    stroke_poly(canvas, [(47.4, 267.8), (173.0, 267.8)], POLY_SEAM, 0.9, closed=False, clip_mask=m_stock)
    stock_slot = rrect_pts(87.5, 260.4, 121.5, 265.0, 1.2)
    draw_pocket(stock_slot, (42, 45, 51), seam_color=POLY_SEAM, rim_hi_color=POLY_RIM_HI, seam_w=0.8, clip=m_stock)

    # Rubber Buttpad (clean block with 5 bold serration notches instead of 9 tiny lines)
    buttpad_pts = rounded_poly(
        [(28.2, 233.2), (37.2, 233.2), (37.2, 298.8), (29.2, 298.8), (27.0, 286.0), (27.0, 246.0)],
        [1.4, 0.6, 0.6, 1.6, 2.0, 2.0],
    )
    m_butt = add_part(buttpad_pts, linear_shader_v(233.2, 298.8, RUBBER_TOP, RUBBER_MID, RUBBER_BOT), seam_w=1.15, material="rubber")
    for ry in np.linspace(242.0, 290.0, 5):
        stroke_poly(canvas, [(27.4, ry), (31.5, ry)], (24, 26, 30), 1.1, closed=False, clip_mask=m_butt)

    # Thick Streamlined Cheek Rest (top soft pad + sculpted geometric saddle skirt)
    cheek_skirt_pts = rounded_poly(
        [
            (69.5, 224.8),
            (169.5, 224.8),
            (174.2, 236.2),
            (178.8, 244.2),
            (165.5, 266.8),
            (127.5, 266.8),
            (116.2, 241.2),
            (78.2, 238.2),
        ],
        [1.8, 2.6, 1.4, 2.0, 2.2, 2.2, 1.8, 1.8],
    )
    m_cheek = add_part(
        cheek_skirt_pts,
        linear_shader_v(224.8, 266.8, CHEEK_SKIRT_TOP, CHEEK_SKIRT_MID, (36, 39, 45)),
        seam_w=1.15,
        material="polymer",
    )

    cheek_pad_pts = rounded_poly(
        [(71.2, 225.2), (168.2, 225.2), (171.8, 235.0), (79.5, 235.0)],
        [1.5, 2.2, 1.2, 1.5],
    )
    paint_layer(
        canvas,
        linear_shader_v(225.2, 235.0, CHEEK_PAD_HI, CHEEK_PAD_MID, (48, 52, 59)),
        np.minimum(m_cheek, poly_mask(cheek_pad_pts)),
    )
    stroke_poly(canvas, [(73.5, 226.8), (166.5, 226.8)], (114, 120, 130), 0.95, closed=False, clip_mask=m_cheek, opacity=0.55)
    stroke_poly(canvas, [(79.0, 235.2), (172.0, 235.2)], POLY_SEAM, 1.0, closed=False, clip_mask=m_cheek)

    cheek_recess_pts = rounded_poly(
        [(124.5, 239.8), (170.8, 239.8), (162.5, 257.0), (131.0, 257.0)],
        1.6,
    )
    draw_pocket(cheek_recess_pts, (34, 37, 44), seam_color=POLY_SEAM, rim_hi_color=(90, 96, 106), seam_w=0.85, clip=m_cheek)

    # -----------------------------------------------------------------------
    # 4. Matte Charcoal Lower Receiver, Grips, Trigger Guard & Sling D-Ring
    # -----------------------------------------------------------------------
    # Integrated Trigger Guard with wide single U-shaped transparent aperture
    tguard_outer = rounded_poly(
        [(226.5, 266.5), (279.0, 266.5), (271.5, 294.2), (234.5, 295.2), (227.5, 286.5)],
        [1.0, 1.2, 2.8, 2.8, 2.0],
    )
    add_part(tguard_outer, linear_shader_v(266.5, 295.2, POLY_MID, POLY_BOT, (44, 47, 53)), seam_w=1.1, material="polymer")

    tguard_hole = rounded_poly(
        [(235.0, 270.8), (270.5, 270.8), (265.2, 289.2), (237.5, 289.8)],
        [2.0, 2.0, 2.4, 2.4],
    )
    np.maximum(hole_mask, poly_mask(tguard_hole), out=hole_mask)

    # Ergonomic Angled Pistol Grip
    pgrip_pts = rounded_poly(
        [
            (196.5, 266.5),
            (232.0, 266.5),
            (234.8, 285.5),
            (230.0, 293.0),
            (222.2, 335.8),
            (192.8, 332.2),
            (202.2, 283.5),
        ],
        [1.2, 1.2, 2.4, 2.0, 1.8, 1.8, 3.5],
    )
    m_pgrip = add_part(pgrip_pts, linear_shader_v(266.5, 336.0, (62, 66, 74), (46, 50, 57), (32, 35, 41)), seam_w=1.15, material="polymer")
    pgrip_panel = rounded_poly(
        [(205.5, 288.5), (223.8, 290.2), (217.5, 326.8), (199.2, 324.6)],
        1.8,
    )
    draw_pocket(pgrip_panel, POLY_RECESS, seam_color=POLY_SEAM, rim_hi_color=(86, 91, 100), seam_w=0.8, clip=m_pgrip)

    # Front Short Vertical Foregrip
    vfg_clamp = rrect_pts(301.0, 266.8, 337.5, 273.0, 1.4)
    add_part(vfg_clamp, RUBBER_TOP, seam_w=1.0, material="rubber")
    vfg_body = rounded_poly(
        [(305.5, 272.2), (332.5, 272.2), (333.2, 306.8), (306.2, 306.8)],
        [1.0, 1.0, 2.6, 2.6],
    )
    m_vfg = add_part(vfg_body, linear_shader_v(272.2, 306.8, (60, 64, 72), (46, 50, 57), (32, 35, 41)), seam_w=1.15, material="polymer")
    vfg_panel = rrect_pts(310.5, 277.0, 327.8, 301.5, 1.6)
    draw_pocket(vfg_panel, (30, 33, 40), seam_color=POLY_SEAM, rim_hi_color=(84, 89, 98), seam_w=0.75, clip=m_vfg)

    # Lower Receiver & Forward Polymer Handguard Chassis (zero screw/pin clutter)
    lower_pts = rounded_poly(
        [
            (173.5, 247.2),
            (432.5, 247.2),
            (432.5, 268.2),
            (281.0, 268.2),
            (276.0, 270.5),
            (194.0, 270.5),
            (185.5, 266.5),
            (173.5, 266.5),
        ],
        [0.8, 1.0, 1.4, 1.0, 1.2, 1.5, 1.2, 0.8],
    )
    m_lower = add_part(lower_pts, linear_shader_v(247.2, 270.5, POLY_TOP, POLY_MID, POLY_BOT), seam_w=1.15, material="polymer")
    stroke_poly(canvas, [(185.0, 248.6), (430.5, 248.6)], POLY_RIM_HI, 0.9, closed=False, clip_mask=m_lower, opacity=0.52)
    stroke_poly(canvas, [(281.0, 247.5), (281.0, 268.0)], POLY_SEAM, 1.15, closed=False, clip_mask=m_lower)

    # Clean recessed fire-control & forward handguard panels
    fcs_pocket = rounded_poly([(202.0, 251.0), (275.0, 251.0), (272.0, 262.8), (204.5, 262.8)], 1.8)
    draw_pocket(fcs_pocket, POLY_RECESS, seam_color=POLY_SEAM, rim_hi_color=(86, 92, 102), seam_w=0.8, clip=m_lower)

    hg_grip_panel = rrect_pts(286.5, 251.0, 360.0, 261.2, 1.6)
    draw_pocket(hg_grip_panel, (30, 33, 40), seam_color=POLY_SEAM, rim_hi_color=(84, 90, 100), seam_w=0.8, clip=m_lower)
    stroke_poly(canvas, [(286.0, 264.5), (430.0, 264.5)], POLY_SEAM, 0.9, closed=False, clip_mask=m_lower)

    # Forward M-LOK slot on lower handguard
    slot_p = rrect_pts(398.5, 252.6, 424.5, 258.0, 1.1)
    paint_layer(canvas, SLOT_VOID, poly_mask(slot_p))

    # Side Metallic Sling Loop / D-Ring (matte brushed steel landmark, zero chrome glare)
    sling_outer = rrect_pts(369.5, 253.0, 392.5, 265.8, 5.2)
    sling_inner = rrect_pts(372.6, 255.8, 389.4, 262.8, 3.0)
    m_sling_ring = np.minimum(poly_mask(sling_outer), 255 - poly_mask(sling_inner))
    np.maximum(metal_mask, m_sling_ring, out=metal_mask)
    polymer_mask[m_sling_ring > 127] = 0
    paint_layer(canvas, linear_shader_v(253.0, 265.8, (166, 171, 179), (138, 143, 151), (104, 109, 117)), m_sling_ring)
    stroke_poly(canvas, sling_outer, PART_JOIN, 0.9, closed=True)
    swivel_boss = rrect_pts(376.0, 250.4, 386.0, 256.8, 1.4)
    paint_layer(canvas, RUBBER_TOP, poly_mask(swivel_boss))
    stroke_poly(canvas, swivel_boss, PART_JOIN, 0.85, closed=True)

    # -----------------------------------------------------------------------
    # 5. Titanium-Taupe Anodized Upper Receiver & Hollow Carry-Rail Handguard
    # -----------------------------------------------------------------------
    collar_back = rrect_pts(173.5, 233.5, 185.5, 247.5, 0.6)
    add_part(collar_back, linear_shader_v(233.5, 247.5, (104, 108, 116), (86, 90, 98), (66, 70, 77)), seam_w=1.0, material="metal")

    upper_pts = rounded_poly(
        [
            (184.5, 228.0),
            (192.0, 228.0),
            (194.2, 223.0),
            (442.5, 223.0),
            (434.2, 232.2),
            (434.2, 247.6),
            (184.5, 247.6),
        ],
        [1.0, 0.6, 0.8, 0.8, 1.0, 0.8, 0.8],
    )
    upper_grad = linear_shader_v(223.0, 247.6, TAUPE_TOP, TAUPE_MID, TAUPE_BOT, split=0.52)
    m_upper = add_part(upper_pts, upper_grad, seam_w=1.15, material="metal")

    # Continuous Top Picatinny Rail Teeth (tonal blockwork without noisy black vertical strokes!)
    rail_spine = rrect_pts(193.5, 221.4, 439.5, 224.0, 0.5)
    m_rspine = poly_mask(rail_spine)
    np.maximum(sil_mask, m_rspine, out=sil_mask)
    np.maximum(metal_mask, m_rspine, out=metal_mask)
    paint_layer(canvas, TAUPE_BOT, m_rspine)

    for tx in np.linspace(195.0, 432.5, 25):
        tooth_pts = rrect_pts(tx, 219.0, tx + 5.6, 223.0, 0.4)
        mt = poly_mask(tooth_pts)
        np.maximum(sil_mask, mt, out=sil_mask)
        np.maximum(metal_mask, mt, out=metal_mask)
        paint_layer(canvas, TAUPE_HI, mt)

    # Restrained matte upper chamfer & lower CNC bevel plane
    stroke_poly(canvas, [(195.0, 224.3), (438.5, 224.3)], TAUPE_HI, 0.95, closed=False, clip_mask=m_upper, opacity=0.55)
    lower_bevel_strip = [(185.0, 241.6), (433.8, 241.6), (433.8, 247.4), (185.0, 247.4)]
    paint_layer(canvas, TAUPE_BOT, np.minimum(m_upper, poly_mask(lower_bevel_strip)), opacity=0.78)
    stroke_poly(canvas, [(185.5, 241.5), (433.5, 241.5)], TAUPE_HI, 0.85, closed=False, clip_mask=m_upper, opacity=0.48)

    # Rear Upper Charging-Handle Track
    ch_slot = rrect_pts(224.5, 226.8, 275.5, 232.0, 1.2)
    paint_layer(canvas, (42, 40, 43), poly_mask(ch_slot))
    ch_lug = rrect_pts(226.5, 227.3, 235.5, 231.5, 0.8)
    paint_layer(canvas, (108, 105, 108), poly_mask(ch_lug))

    # Restrained Micro Tactical Red-White Geometric Accent (clean emblem accent, zero watermark letters)
    red_chev = [(208.5, 232.2), (212.0, 232.2), (210.0, 238.0), (206.6, 238.0)]
    white_dot = rrect_pts(212.6, 235.2, 215.4, 238.0, 0.4)
    paint_layer(canvas, (206, 56, 45), poly_mask(red_chev))
    paint_layer(canvas, (226, 224, 220), poly_mask(white_dot))

    # Front Handguard Side Cooling / Weight-Reduction Slots
    hg_upper_fuller = rounded_poly(
        [(385.5, 227.8), (427.5, 227.8), (425.0, 231.8), (383.5, 231.8)],
        1.0,
    )
    draw_pocket(hg_upper_fuller, TAUPE_RECESS, seam_color=TAUPE_SEAM, rim_hi_color=TAUPE_HI, seam_w=0.75, clip=m_upper)

    for vx0, vx1 in ((384.5, 395.5), (399.0, 412.5), (416.0, 426.5)):
        vent_pts = rrect_pts(vx0, 235.4, vx1, 239.8, 1.0)
        paint_layer(canvas, SLOT_VOID, poly_mask(vent_pts))

    # Middle Large Hollow Carry-Handle Cutout Window (wide open even at 64px in-game zoom!)
    carry_hole_pts = rounded_poly(
        [
            (283.5, 226.0),
            (376.5, 226.0),
            (379.5, 229.5),
            (375.5, 240.0),
            (286.5, 240.0),
            (282.5, 229.5),
        ],
        [1.4, 1.4, 1.4, 1.8, 1.8, 1.4],
    )
    np.maximum(hole_mask, poly_mask(carry_hole_pts), out=hole_mask)

    # -----------------------------------------------------------------------
    # 6. Deep Burnt-Bronze Matte Anodized LPVO Scope & High Dual-Ring Unimount
    # -----------------------------------------------------------------------
    # High Dual-Ring Cantilever Unimount Base (clean solid blockwork, zero tiny bolt dots)
    mount_rail_clamp = rrect_pts(199.5, 213.4, 257.5, 219.8, 1.0)
    m_mclamp = add_part(mount_rail_clamp, linear_shader_v(213.4, 219.8, MOUNT_TOP, MOUNT_MID, MOUNT_BOT), seam_w=1.05, material="metal")
    stroke_poly(canvas, [(204.0, 216.6), (253.0, 216.6)], POLY_SEAM, 1.1, closed=False, clip_mask=m_mclamp)

    cantilever_pts = rounded_poly(
        [
            (236.0, 214.0),
            (242.5, 200.5),
            (306.5, 200.5),
            (306.5, 212.0),
            (262.0, 215.8),
            (236.0, 215.8),
        ],
        1.2,
    )
    add_part(cantilever_pts, linear_shader_v(200.5, 215.8, MOUNT_TOP, MOUNT_MID, MOUNT_BOT), seam_w=1.1, material="metal")
    stroke_poly(canvas, [(264.0, 212.4), (285.0, 212.4)], (112, 117, 125), 0.85, closed=False, opacity=0.75)

    # Tall, clean transparent window between LPVO tube bottom (201.2) and cantilever bridge (210.4)
    scope_bridge_hole = rrect_pts(256.8, 201.4, 291.8, 210.4, 1.3)
    np.maximum(hole_mask, poly_mask(scope_bridge_hole), out=hole_mask)

    # LPVO Main Optic Body (centered at y = 190.2, Deep Burnt-Bronze Matte Anodized Aluminum)
    lpvo_pts = [
        (186.5, 177.0),
        (235.5, 177.0),
        (243.0, 179.2),
        (325.5, 179.2),
        (325.5, 201.2),
        (243.0, 201.2),
        (235.5, 203.4),
        (186.5, 203.4),
    ]
    ocular_grad = cylinder_shader_v(177.0, 203.4, BRONZE_BASE, BRONZE_HI, BRONZE_SHAD, hi_pos=0.27, hi_width=0.35)
    tube_grad = cylinder_shader_v(179.2, 201.2, BRONZE_BASE, BRONZE_HI, BRONZE_SHAD, hi_pos=0.27, hi_width=0.35)
    xs_grid = np.arange(SS, dtype=np.float32) / K
    taper_w = np.clip((xs_grid - 235.5) / 7.5, 0.0, 1.0)[None, :, None]
    m_lpvo = add_part(lpvo_pts, ocular_grad * (1.0 - taper_w) + tube_grad * taper_w, seam_w=1.2, material="metal")

    # Restrained matte bronze optical trim bands at ocular diopter & objective bezel
    stroke_poly(canvas, [(196.0, 177.5), (196.0, 202.9)], BRONZE_RIM, 1.15, closed=False, clip_mask=m_lpvo, opacity=0.72)
    stroke_poly(canvas, [(322.2, 179.7), (322.2, 200.7)], BRONZE_RIM, 1.15, closed=False, clip_mask=m_lpvo, opacity=0.72)

    # Matte-Black Magnification Collar on Ocular Bell (clean ribbed block, zero glossy highlight)
    mag_ring_pts = rrect_pts(199.0, 176.4, 227.0, 204.0, 1.1)
    m_mring = add_part(
        mag_ring_pts,
        cylinder_shader_v(176.4, 204.0, MOUNT_MID, (74, 79, 87), (26, 29, 34), hi_pos=0.27, hi_width=0.34),
        seam_w=1.05,
        material="metal",
    )
    for ky in (182.0, 187.5, 193.0, 198.5):
        stroke_poly(canvas, [(201.5, ky), (215.0, ky)], (22, 24, 29), 0.9, closed=False, clip_mask=m_mring)

    # Dual High Scope Rings (clean architectural straps, wide matte roll-off)
    for rx0, rx1 in ((242.5, 255.5), (292.8, 305.8)):
        ring_grad = cylinder_shader_v(175.8, 204.6, MOUNT_MID, (74, 79, 87), (26, 29, 34), hi_pos=0.27, hi_width=0.34)
        m_ring = add_part(rrect_pts(rx0, 175.8, rx1, 204.6, 1.1), ring_grad, seam_w=1.05, material="metal")
        add_part(rrect_pts(rx0 + 1.0, 173.4, rx0 + 4.8, 176.5, 0.6), MOUNT_TOP, seam_w=0.85, material="metal")
        add_part(rrect_pts(rx1 - 4.8, 173.4, rx1 - 1.0, 176.5, 0.6), MOUNT_TOP, seam_w=0.85, material="metal")
        stroke_poly(canvas, [(rx0 + 1.5, 199.2), (rx1 - 1.5, 199.2)], POLY_SEAM, 0.95, closed=False, clip_mask=m_ring)

    # Top Elevation Turret & Center Saddle
    turret_pts = rrect_pts(265.8, 167.2, 282.5, 179.8, 1.5)
    turret_grad = cylinder_shader_v(167.2, 179.8, (88, 62, 50), (114, 81, 66), (52, 36, 29), hi_pos=0.32, hi_width=0.35)
    add_part(turret_pts, turret_grad, seam_w=1.1, material="metal")

    # Matte Laser-Etched Graduation Vernier Band
    scale_band = rrect_pts(267.0, 174.8, 281.3, 178.5, 0.4)
    paint_layer(canvas, (172, 176, 184), poly_mask(scale_band))
    for tx in (269.5, 272.5, 275.5, 278.5):
        stroke_poly(canvas, [(tx, 175.0), (tx, 178.3)], PART_JOIN, 0.7, closed=False)

    # Center Turret Saddle & Matte Steel-Rimmed Circular Windage Dial
    saddle_pts = rrect_pts(264.0, 178.5, 284.2, 202.0, 2.0)
    m_sad = poly_mask(saddle_pts)
    np.maximum(metal_mask, m_sad, out=metal_mask)
    paint_layer(canvas, (76, 52, 42), m_sad)
    stroke_poly(canvas, saddle_pts, PART_JOIN, 1.0, closed=True)

    knob_outer = circle_pts(274.1, 190.2, 7.5)
    knob_ring = circle_pts(274.1, 190.2, 6.1)
    knob_core = circle_pts(274.1, 190.2, 4.5)
    paint_layer(canvas, (36, 28, 25), poly_mask(knob_outer))
    paint_layer(canvas, (176, 181, 189), poly_mask(knob_ring))
    paint_layer(canvas, (68, 48, 40), poly_mask(knob_core))

    # -----------------------------------------------------------------------
    # 7. Punch True Transparent Cutouts & Add Fine-Silhouette Curved Trigger
    # -----------------------------------------------------------------------
    hole_bin = hole_mask >= 128
    canvas[hole_bin] = 0.0
    sil_mask = np.minimum(sil_mask, 255 - hole_mask)
    metal_mask[hole_bin] = 0
    polymer_mask[hole_bin] = 0

    # Curved steel trigger blade (uses fine_sil_mask like CSLR4 so guard hole stays 1 connected U-window!)
    trig_pts = (
        [(248.5, 270.0), (253.2, 270.0)]
        + bezier_quad((253.2, 270.0), (250.8, 276.5), (253.4, 282.2), steps=10)[1:]
        + [(250.0, 282.8)]
        + bezier_quad((250.0, 282.8), (246.5, 276.8), (248.5, 270.0), steps=10)[1:]
    )
    m_trig = poly_mask(trig_pts)
    np.maximum(fine_sil_mask, m_trig, out=fine_sil_mask)
    np.maximum(metal_mask, m_trig, out=metal_mask)
    paint_layer(canvas, linear_shader_v(270.0, 282.8, (134, 139, 148), (102, 107, 115), (66, 70, 77)), m_trig)
    stroke_poly(canvas, trig_pts, PART_JOIN, 0.8, closed=True)

    # -----------------------------------------------------------------------
    # 7B. Restrained Anodized Metal & Stippled Polymer Micro-Grain
    # -----------------------------------------------------------------------
    metal_grain = make_band_grain(seed=88105, grid_size=512, strength=1.25)
    poly_grain = make_band_grain(seed=88209, grid_size=896, strength=1.35)
    m_met_f = (metal_mask[DT_Y0:DT_Y1, :].astype(np.float32) / 255.0)[:, :, None]
    m_pol_f = (polymer_mask[DT_Y0:DT_Y1, :].astype(np.float32) / 255.0)[:, :, None]
    canvas[DT_Y0:DT_Y1, :, :] = np.clip(
        canvas[DT_Y0:DT_Y1, :, :] + metal_grain * m_met_f + poly_grain * m_pol_f,
        0.0,
        255.0,
    )

    # -----------------------------------------------------------------------
    # 8. Euclidean Distance-Field Outlines & Black-Matted 8x8 Downsample
    # -----------------------------------------------------------------------
    OUTLINE_OUTER = 4.8  # Bold RimWorld outer black outline (~4.8px @ 512, matching CSLR4 & DMS)
    OUTLINE_INNER = 1.9  # Crisp inner cutout outline keeping carry-rail & scope windows wide open
    OUTLINE_FINE = 1.5   # Fine outline on trigger blade inside guard (prevents bridging bottom guard)
    aa_half = 0.48

    solid_band = sil_mask[DT_Y0:DT_Y1, :] >= 128
    fine_band = fine_sil_mask[DT_Y0:DT_Y1, :] >= 128
    all_inside = solid_band | fine_band
    filled_band = solid_band | (hole_mask[DT_Y0:DT_Y1, :] >= 128)

    dist_in_all = distance_transform_edt(all_inside) / K
    dist_ext = distance_transform_edt(~filled_band) / K
    dist_in_hole = distance_transform_edt(hole_mask[DT_Y0:DT_Y1, :] >= 128) / K
    dist_out_fine = distance_transform_edt(~fine_band) / K

    inner_ink = np.zeros((SS, SS), dtype=np.float32)
    inner_ink[DT_Y0:DT_Y1, :] = np.clip((dist_in_all - 0.40) / 0.36, 0.0, 1.0)

    alpha_f = np.zeros((SS, SS), dtype=np.float32)
    alpha_ext = np.clip((OUTLINE_OUTER + aa_half - dist_ext) / (2.0 * aa_half), 0.0, 1.0)
    alpha_hole = np.clip((OUTLINE_INNER + aa_half - dist_in_hole) / (2.0 * aa_half), 0.0, 1.0)
    alpha_fine = np.clip((OUTLINE_FINE + aa_half - dist_out_fine) / (2.0 * aa_half), 0.0, 1.0)

    hole_raw = hole_mask[DT_Y0:DT_Y1, :] >= 128
    alpha_f[DT_Y0:DT_Y1, :] = np.where(hole_raw, np.maximum(alpha_hole, alpha_fine), alpha_ext)

    vis_mask = np.maximum(sil_mask, fine_sil_mask)
    sil_a = (vis_mask.astype(np.float32) / 255.0) * inner_ink
    rgb_ss = np.clip(np.round(canvas * sil_a[:, :, None]), 0, 255).astype(np.uint8)
    a_ss = np.clip(np.round(alpha_f * 255.0), 0, 255).astype(np.uint8)

    out_rgb = np.array(
        Image.fromarray(rgb_ss, mode="RGB").resize((OUT_SIZE, OUT_SIZE), Image.Resampling.LANCZOS),
        dtype=np.uint8,
    )
    out_a = cv2.resize(a_ss, (OUT_SIZE, OUT_SIZE), interpolation=cv2.INTER_AREA)

    # Strict RimWorld black-matted AA hard invariant: zero non-black pixels where alpha < 255
    out_rgb[out_a < 255] = 0
    return Image.fromarray(np.dstack([out_rgb, out_a]), mode="RGBA")


# ---------------------------------------------------------------------------
# Automated Pixel QA & Multi-Background Comparison Preview Sheet
# ---------------------------------------------------------------------------


def inspect_texture(name: str, im: Image.Image) -> dict:
    arr = np.array(im)
    rgb = arr[:, :, :3]
    a = arr[:, :, 3]
    w, h = im.size

    trans_nz = int(np.any(rgb[a == 0] != 0, axis=-1).sum())
    semi_nz = int(np.any(rgb[(a > 0) & (a < 255)] != 0, axis=-1).sum())
    semi_px = int(((a > 0) & (a < 255)).sum())
    opaque_px = int((a == 255).sum())

    ys, xs = np.where(a > 0)
    x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())
    bw, bh = x1 - x0 + 1, y1 - y0 + 1

    yy, xx = np.mgrid[0:h, 0:w]
    w_sum = float(a.sum())
    cx = float((xx * a).sum() / w_sum)
    cy = float((yy * a).sum() / w_sum)

    cc_any, _ = cv2.connectedComponents((a > 0).astype(np.uint8))
    cc_solid, _ = cv2.connectedComponents((a >= 128).astype(np.uint8))
    bg_cc, _ = cv2.connectedComponents((a == 0).astype(np.uint8))

    mask_int = (a == 255) & (rgb.max(axis=2) >= 25)
    p10 = np.percentile(rgb[mask_int], 10, axis=0).astype(int).tolist()
    p50 = np.percentile(rgb[mask_int], 50, axis=0).astype(int).tolist()
    p90 = np.percentile(rgb[mask_int], 90, axis=0).astype(int).tolist()

    report = {
        "name": name,
        "size": [w, h],
        "mode": im.mode,
        "bbox_alpha_gt_0": [x0, y0, x1, y1],
        "bbox_wh": [bw, bh],
        "canvas_fill_pct": [round(bw / w * 100.0, 2), round(bh / h * 100.0, 2)],
        "active_pixel_ratio_pct": round(float((a > 0).sum()) / (w * h) * 100.0, 2),
        "margins_left_right_top_bottom": [x0, w - 1 - x1, y0, h - 1 - y1],
        "centroid_xy": [round(cx, 2), round(cy, 2)],
        "centroid_norm": [round(cx / w, 4), round(cy / h, 4)],
        "opaque_px": opaque_px,
        "semi_aa_px": semi_px,
        "transparent_rgb_nonzero": trans_nz,
        "semitransparent_nonblack": semi_nz,
        "connected_components_solid": int(cc_solid - 1),
        "connected_components_any": int(cc_any - 1),
        "transparent_regions": int(bg_cc - 1),
        "interior_rgb_p10_p50_p90": [p10, p50, p90],
    }
    if trans_nz != 0 or semi_nz != 0:
        raise ValueError(f"{name} failed RimWorld black-matted AA invariant: {report}")
    if int(cc_solid - 1) != 1:
        raise ValueError(f"{name} has detached solid islands: {report}")
    return report


def build_preview_sheet(lingxing: Image.Image, out_path: Path):
    """Build QA comparison sheet: White / Light-Gray / RimWorld-Soil / Dark backgrounds,
    1x native, 4x nearest-neighbor detail zoom callouts, in-game zoom thumbnails,
    and aligned side-by-side comparison against CSLR4.png (& DMS bullpup reference).
    """
    cslr4 = Image.open(CSLR4_REF).convert("RGBA") if CSLR4_REF.exists() else None
    dms_ash = Image.open(DMS_ASH12_REF).convert("RGBA") if DMS_ASH12_REF.exists() else None

    W, H = 1600, 1140
    sheet = Image.new("RGBA", (W, H), (26, 29, 34, 255))
    d = ImageDraw.Draw(sheet)

    d.text(
        (24, 14),
        "AyameICCT LingxingBR (QBU-88 LingYun Short-Barrel) - Procedural Texture QA & CSLR4 Comparison Sheet",
        fill=(238, 242, 248, 255),
    )

    # Row 1: 1x Native 512x512 Cropped Bands across 4 Backgrounds (White, Light Gray, RimWorld Terrain, Dark UI)
    bgs = [
        ("1x Native on Pure White (#FFFFFF)", (255, 255, 255, 255), (24, 26, 30, 255)),
        ("1x Native on Light Gray UI (#D6DADE)", (214, 218, 222, 255), (24, 26, 30, 255)),
        ("1x Native on RimWorld Soil/Grass (#5C5846)", (92, 88, 70, 255), (242, 240, 230, 255)),
        ("1x Native on Dark Indoor/UI (#1C1F24)", (28, 31, 36, 255), (230, 235, 242, 255)),
    ]
    crop_lx = lingxing.crop(lingxing.getbbox())
    panel_w = 766
    panel_h = 224
    for idx, (lbl, bg_col, txt_col) in enumerate(bgs):
        col = idx % 2
        row = idx // 2
        x0 = 24 + col * (panel_w + 20)
        y0 = 46 + row * (panel_h + 14)
        d.rounded_rectangle([x0, y0, x0 + panel_w, y0 + panel_h], radius=6, fill=bg_col, outline=(96, 102, 112, 255))
        d.text((x0 + 12, y0 + 8), lbl, fill=txt_col)
        px = x0 + (panel_w - crop_lx.width) // 2
        py = y0 + 26 + (panel_h - 32 - crop_lx.height) // 2
        sheet.alpha_composite(crop_lx, (px, py))

    # Row 2: Exact 4x Nearest-Neighbor Magnified Detail Callouts (90x54 sub-boxes -> 360x216 @ 4x)
    y_zoom = 532
    zoom_specs = [
        ("4x Zoom: Burnt-Bronze LPVO & High Mount", (208, 164, 298, 218)),
        ("4x Zoom: Hollow Carry-Rail & Sling D-Ring", (292, 216, 382, 270)),
        ("4x Zoom: Short Barrel & 2-Chamber Brake", (400, 226, 490, 280)),
        ("4x Zoom: Cheek Saddle & Waffle Magazine", (104, 234, 194, 288)),
    ]
    zw = 374
    zh = 256
    for idx, (title, box) in enumerate(zoom_specs):
        zx0 = 24 + idx * (zw + 18)
        d.rounded_rectangle([zx0, y_zoom, zx0 + zw, y_zoom + zh], radius=6, fill=(74, 78, 86, 255), outline=(112, 118, 128, 255))
        d.rectangle([zx0 + zw // 2, y_zoom + 26, zx0 + zw - 2, y_zoom + zh - 2], fill=(212, 216, 222, 255))
        d.text((zx0 + 10, y_zoom + 7), title, fill=(240, 244, 250, 255))
        sub = lingxing.crop(box)
        z_im = sub.resize((sub.width * 4, sub.height * 4), Image.Resampling.NEAREST)
        sheet.alpha_composite(z_im, (zx0 + (zw - z_im.width) // 2, y_zoom + 28 + (zh - 32 - z_im.height) // 2))

    # Row 3: Side-by-Side 512x512 Canvas & In-Game Thumbnail Comparison with CSLR4.png (& DMS Bullpup)
    y_cmp = 806
    cmp_h = 314
    d.rounded_rectangle([24, y_cmp, 1020, y_cmp + cmp_h], radius=6, fill=(208, 212, 218, 255), outline=(100, 106, 116, 255))
    d.text(
        (36, y_cmp + 8),
        "Aligned 512x512 Canvas Volume & Centering Comparison (Red Box = Full 512 Canvas, Crosshair = 256,256)",
        fill=(20, 22, 26, 255),
    )

    cmp_items = [("LingxingBR.png (512x512)", lingxing)]
    if cslr4 is not None:
        cmp_items.append(("CSLR4.png (512x512, Sniper Ref)", cslr4))
    if dms_ash is not None:
        cmp_items.append(("DMS_ASh12.png (512x512, Bullpup Ref)", dms_ash))

    box_s = 264
    slot_w = 980 // len(cmp_items)
    for i, (lbl, im) in enumerate(cmp_items):
        bx = 34 + i * slot_w + (slot_w - box_s) // 2
        by = y_cmp + 36
        d.rectangle([bx + box_s // 2, by, bx + box_s, by + box_s], fill=(88, 84, 68, 255))
        d.rectangle([bx, by, bx + box_s, by + box_s], outline=(190, 64, 64, 220), width=1)
        d.line([(bx, by + box_s // 2), (bx + box_s, by + box_s // 2)], fill=(180, 70, 70, 130), width=1)
        d.line([(bx + box_s // 2, by), (bx + box_s // 2, by + box_s)], fill=(180, 70, 70, 130), width=1)
        th = im.resize((box_s, box_s), Image.Resampling.LANCZOS)
        sheet.alpha_composite(th, (bx, by))
        d.text((bx + 4, by + box_s + 4), lbl, fill=(22, 24, 28, 255))

    # Right block: True RimWorld In-Game Pawn/Ground Zoom Sizes (136px, 92px, 64px)
    d.rounded_rectangle([1038, y_cmp, 1576, y_cmp + cmp_h], radius=6, fill=(84, 90, 68, 255), outline=(110, 116, 94, 255))
    d.text((1052, y_cmp + 8), "RimWorld In-Game Zoom Readability Test (Lingxing vs CSLR4)", fill=(242, 240, 228, 255))

    scales = [("Close Zoom (136px)", 136, 40), ("Normal Zoom (92px)", 92, 156), ("Far / UI Icon (64px)", 64, 238)]
    for lbl, px_s, dy in scales:
        ry = y_cmp + dy
        d.text((1054, ry + 10), lbl, fill=(236, 234, 222, 255))
        lx_s = lingxing.resize((px_s, px_s), Image.Resampling.LANCZOS)
        lx_c = lx_s.crop(lx_s.getbbox())
        sheet.alpha_composite(lx_c, (1228, ry + max(0, (56 - lx_c.height) // 2)))
        if cslr4 is not None:
            cs_s = cslr4.resize((px_s, px_s), Image.Resampling.LANCZOS)
            cs_c = cs_s.crop(cs_s.getbbox())
            sheet.alpha_composite(cs_c, (1392, ry + max(0, (56 - cs_c.height) // 2)))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.convert("RGB").save(out_path, format="PNG")


def save_png(im: Image.Image, path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, format="PNG")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate deterministic LingxingBR RimWorld weapon texture.")
    parser.add_argument("--out", type=Path, default=WEAPON_OUT, help="Output weapon PNG path")
    parser.add_argument("--preview", type=Path, default=DEFAULT_PREVIEW_OUT, help="Output preview sheet PNG path")
    args = parser.parse_args()

    weapon = build_lingxing_br()
    report = inspect_texture("LingxingBR", weapon)
    report["sha256"] = save_png(weapon, args.out)
    report["path"] = str(args.out)

    build_preview_sheet(weapon, args.preview)
    report["preview_path"] = str(args.preview)

    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
