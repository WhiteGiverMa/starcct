"""KRISS Vector 2D Orthographic RimWorld Weapon Sprite Generator (Track: gemini-4-carbon, v6 Precision Material & Micro-Detail Overhaul).

Generates two 512x512 RGBA PNG weapon textures in strict 90-degree orthographic side view (+x muzzle):
  1. final/KRISS_Vector_Duwu.png        - Strinova (卡拉彼丘) Flavia 'Solo Dance / 独舞' sci-fi variant
  2. final/KRISS_Vector_DesertCamo.png  - Tactical Desert Camo variant (Suppressor + Vertical Foregrip + Triangular Stock)

Key v6 Upgrades (Material Honesty: Flat Planes Stay Flat, Round Cylinders Roll Smoothly + True Markings & Sculpted Foregrip):
  1. True Surface Shading Grammar (Zero Prismatic 3-Band Facet Habit):
     - Both magazines rendered as genuine flat matte planar slabs (zero 3-band vertical pillar stripes!), with subtle
       1px edge catchlight, upper magwell insertion shadow, and crisp floorplate/strap hardware.
     - Desert Camo circular suppressor & QD collar, rounded vertical foregrip column, and DS150 upper buffer cheek
       tube shaded with continuous analytical cosine-Lambertian + soft satin cylinder roll-off (smooth round tube
       volume, zero hard octagonal crease stripes!).
     - Duwu square barrel shroud rendered with true wide flat alloy side plane + crisp narrow 45-deg top/bottom chamfers.
  2. Duwu Sculpted Skeletonized Metal Foregrip & Spatially Refined Outline:
     - Authentic front-edge undulations: upper-front clamp beak, mid-upper protruding finger-stop boss + finger recess
       notch between cutouts #1 & #2, taut straight rear spine, and forward-flicked bottom toe lip.
     - Slimmer CNC alloy struts with 3D inner rung bevel highlights, paired with a spatially tapered 3.35px outer
       contour and 0.90px inner cutout rim around the foregrip so black outlines never blunt the delicate metalwork.
  3. Authentic Duwu Markings & Stock Hardware:
     - Stock upper cheek channel: Flavia's 3-facet white butterfly emblem + precision micro-vector 'SL-8120' stencil +
       right pill slot; lower stock frame: sculpted circular QD sling ring boss, small electric-blue triangle below-left
       of QD ring, 45-deg hypotenuse dark trapezoid recess, rear-bottom black rubber pad, and corner pin dot.
     - Square shroud flank: left recessed groove + crisp engraved micro-vector 'SL-8120' inscription + right short
       recessed groove + front dark-grey latch block with vertical locking slot & crisp vertical white indicator line.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import distance_transform_edt, label

cv2.setNumThreads(1)
cv2.ocl.setUseOpenCL(False)

ROOT = Path(__file__).resolve().parent
OUT_SIZE = 512
K = 8
SS = OUT_SIZE * K  # 4096

# Active vertical band in 512 design space: y = 136..376 (240 px -> 1920 supersampled rows)
Y0_DES = 136
Y1_DES = 376
Y0 = Y0_DES * K
Y1 = Y1_DES * K
BH = Y1 - Y0

OUTER_OUTLINE_PX = 5.0
FOREGRIP_OUTER_OUTLINE_PX = 2.65
LARGE_HOLE_OUTLINE_PX = 2.35
SMALL_HOLE_OUTLINE_PX = 1.35
FOREGRIP_HOLE_OUTLINE_PX = 0.55
MICRO_HOLE_OUTLINE_PX = 0.85


def hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


# ---------------------------------------------------------------------------
# Deterministic Vector & Analytical Smooth Cylinder Shading Helpers
# ---------------------------------------------------------------------------


def bezier_quad(p0, p1, p2, steps: int = 12) -> list[tuple[float, float]]:
    t = np.linspace(0.0, 1.0, steps + 1)[:, None]
    a0 = np.array(p0, dtype=np.float64)
    a1 = np.array(p1, dtype=np.float64)
    a2 = np.array(p2, dtype=np.float64)
    pts = (1.0 - t) ** 2 * a0 + 2.0 * (1.0 - t) * t * a1 + (t**2) * a2
    return [(float(p[0]), float(p[1])) for p in pts]


def rounded_poly(vertices, radii, steps: int = 8) -> list[tuple[float, float]]:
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


def rrect(x0: float, y0: float, x1: float, y1: float, r: float = 1.6, steps: int = 8):
    return rounded_poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], r, steps=steps)


def circle_pts(cx: float, cy: float, r: float, steps: int = 32):
    angs = np.linspace(0.0, 2.0 * math.pi, steps, endpoint=False)
    return [(cx + r * math.cos(a), cy + r * math.sin(a)) for a in angs]


def rot_capsule(x0: float, y0: float, x1: float, y1: float, half_w: float) -> list[tuple[float, float]]:
    dx, dy = x1 - x0, y1 - y0
    ln = max(1e-4, math.hypot(dx, dy))
    nx, ny = -dy / ln * half_w, dx / ln * half_w
    ux, uy = dx / ln * half_w, dy / ln * half_w
    return rounded_poly(
        [
            (x0 - ux + nx, y0 - uy + ny),
            (x1 + ux + nx, y1 + uy + ny),
            (x1 + ux - nx, y1 + uy - ny),
            (x0 - ux - nx, y0 - uy - ny),
        ],
        half_w * 0.9,
    )


def slanted_slot(x_top: float, y_top: float, w: float, y_bot: float, dx: float, r: float = 1.4):
    return rounded_poly(
        [
            (x_top, y_top),
            (x_top + w, y_top),
            (x_top + w + dx, y_bot),
            (x_top + dx, y_bot),
        ],
        r,
    )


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


def paint_cylinder_v(
    rgb_buf: np.ndarray,
    mask: np.ndarray,
    y_top: float,
    y_bot: float,
    hi_rgb: tuple[int, int, int],
    base_rgb: tuple[int, int, int],
    shadow_rgb: tuple[int, int, int],
    bounce_rgb: tuple[int, int, int] | None = None,
    clip: np.ndarray | None = None,
):
    """Smooth continuous circular-cylinder normal shading along vertical cross-section [y_top, y_bot].
    Eliminates prismatic hard horizontal stripes completely while preserving crisp matte-metal weight.
    """
    sel = (mask > 0) if clip is None else ((mask > 0) & (clip > 0))
    if not np.any(sel):
        return
    ys_idx = np.arange(BH, dtype=np.float32)
    y_des = (ys_idx + Y0) / float(K)
    t = np.clip((y_des - y_top) / max(0.5, y_bot - y_top), 0.0, 1.0)

    # Circular cylinder normal: u in [-1, 1], ny = u, nz = sqrt(1 - u^2)
    u = 2.0 * t - 1.0
    nz = np.sqrt(np.clip(1.0 - u * u, 0.0, 1.0))
    # Key light from upper-front (ny_L = -0.60, nz_L = 0.80)
    ndotl = np.clip(-0.60 * u + 0.80 * nz, 0.0, 1.0)
    # Broad soft satin highlight centered near t ~ 0.24 (rolls gently down at t -> 0 top edge!)
    satin = np.exp(-0.5 * ((t - 0.24) / 0.14) ** 2) * (0.35 + 0.65 * nz)
    # Core shadow deepens around t ~ 0.82, with subtle ground bounce near t -> 1.0
    shadow_w = np.clip((t - 0.42) / 0.44, 0.0, 1.0) ** 1.25
    bounce_w = (np.clip((t - 0.84) / 0.16, 0.0, 1.0) ** 1.5) * 0.32

    c_hi = np.array(hi_rgb, dtype=np.float32)
    c_base = np.array(base_rgb, dtype=np.float32)
    c_sh = np.array(shadow_rgb, dtype=np.float32)
    c_bo = np.array(bounce_rgb if bounce_rgb is not None else base_rgb, dtype=np.float32)

    # Blend base -> hi on upper crown, base -> shadow -> subtle bounce on lower belly
    upper_mix = np.clip(0.55 * (ndotl ** 1.15) + 0.52 * satin - 0.22, 0.0, 1.0)[:, None]
    row_col = c_base[None, :] * (1.0 - upper_mix) + c_hi[None, :] * upper_mix
    sh_mix = shadow_w[:, None]
    row_col = row_col * (1.0 - sh_mix) + c_sh[None, :] * sh_mix
    bo_mix = bounce_w[:, None]
    row_col = row_col * (1.0 - bo_mix) + c_bo[None, :] * bo_mix
    row_u8 = np.clip(np.rint(row_col), 0, 255).astype(np.uint8)

    ys_hit, xs_hit = np.where(sel)
    rgb_buf[ys_hit, xs_hit] = row_u8[ys_hit]


def paint_cylinder_h(
    rgb_buf: np.ndarray,
    mask: np.ndarray,
    x_left: float,
    x_right: float,
    hi_rgb: tuple[int, int, int],
    base_rgb: tuple[int, int, int],
    shadow_rgb: tuple[int, int, int],
    clip: np.ndarray | None = None,
):
    """Smooth continuous oval-cylinder shading horizontally across [x_left, x_right] (for vertical foregrip column)."""
    sel = (mask > 0) if clip is None else ((mask > 0) & (clip > 0))
    if not np.any(sel):
        return
    xs_idx = np.arange(SS, dtype=np.float32) / float(K)
    # Lit from front-right (+x) slightly, rolling smoothly into rear-left (-x) shadow
    t = np.clip((xs_idx - x_left) / max(0.5, x_right - x_left), 0.0, 1.0)
    u = 2.0 * t - 1.0
    nz = np.sqrt(np.clip(1.0 - u * u, 0.0, 1.0))
    satin = np.exp(-0.5 * ((t - 0.72) / 0.17) ** 2) * (0.35 + 0.65 * nz)
    sh_w = (np.clip((0.56 - t) / 0.56, 0.0, 1.0) ** 1.25)
    bo_w = (np.clip((0.14 - t) / 0.14, 0.0, 1.0) ** 1.5) * 0.22

    c_hi = np.array(hi_rgb, dtype=np.float32)
    c_base = np.array(base_rgb, dtype=np.float32)
    c_sh = np.array(shadow_rgb, dtype=np.float32)

    hi_mix = np.clip(0.85 * satin, 0.0, 1.0)[:, None]
    col_rgb = c_base[None, :] * (1.0 - hi_mix) + c_hi[None, :] * hi_mix
    col_rgb = col_rgb * (1.0 - sh_w[:, None]) + c_sh[None, :] * sh_w[:, None]
    col_rgb = col_rgb * (1.0 - bo_w[:, None]) + c_base[None, :] * bo_w[:, None]
    col_u8 = np.clip(np.rint(col_rgb), 0, 255).astype(np.uint8)

    ys_hit, xs_hit = np.where(sel)
    rgb_buf[ys_hit, xs_hit] = col_u8[xs_hit]


def draw_sl8120(
    rgb_buf: np.ndarray,
    x0: float,
    y0: float,
    glyph_h: float,
    color: tuple[int, int, int],
    clip: np.ndarray | None = None,
    stroke_ratio: float = 0.19,
):
    """512-pixel-grid-locked 5-row micro-typography for 'SL-8120'.
    Locks horizontal bars to integer rows [y0, y0+2, y0+4] and vertical stems to integer columns
    so every open counter in S, 8, 2, 0 survives 8x INTER_AREA downsampling with razor sharpness.
    """
    cx = float(round(x0))
    ry = float(round(y0))
    gh = 5.0
    sw = 0.92
    gw = 3.0
    gap = 1.0

    def bar(bx0: float, by0: float, bx1: float, by1: float):
        paint(rgb_buf, fill_mask(rrect(bx0, by0, bx1, by1, r=0.14)), color, clip=clip)

    for ch in "SL-8120":
        if ch == "S":
            bar(cx, ry, cx + gw, ry + sw)
            bar(cx, ry, cx + sw, ry + 2.92)
            bar(cx, ry + 2.04, cx + gw, ry + 2.96)
            bar(cx + gw - sw, ry + 2.04, cx + gw, ry + gh)
            bar(cx, ry + gh - sw, cx + gw, ry + gh)
            cx += gw + gap
        elif ch == "L":
            lw = 2.75
            bar(cx, ry, cx + sw, ry + gh)
            bar(cx, ry + gh - sw, cx + lw, ry + gh)
            cx += lw + gap
        elif ch == "-":
            mw = 2.0
            bar(cx, ry + 2.04, cx + mw, ry + 2.96)
            cx += mw + gap
        elif ch == "8":
            bar(cx + 0.16, ry, cx + gw - 0.16, ry + sw)
            bar(cx + 0.22, ry + 2.04, cx + gw - 0.22, ry + 2.96)
            bar(cx + 0.16, ry + gh - sw, cx + gw - 0.16, ry + gh)
            bar(cx, ry + 0.16, cx + sw, ry + 2.36)
            bar(cx, ry + 2.64, cx + sw, ry + gh - 0.16)
            bar(cx + gw - sw, ry + 0.16, cx + gw, ry + 2.36)
            bar(cx + gw - sw, ry + 2.64, cx + gw, ry + gh - 0.16)
            cx += gw + gap
        elif ch == "1":
            bar(cx, ry + 0.72, cx + 0.65, ry + 1.56)
            bar(cx + 0.48, ry, cx + 1.44, ry + gh)
            cx += 1.65 + gap
        elif ch == "2":
            bar(cx, ry, cx + gw, ry + sw)
            bar(cx + gw - sw, ry, cx + gw, ry + 2.92)
            bar(cx, ry + 2.04, cx + gw, ry + 2.96)
            bar(cx, ry + 2.08, cx + sw, ry + gh)
            bar(cx, ry + gh - sw, cx + gw, ry + gh)
            cx += gw + gap
        elif ch == "0":
            bar(cx + 0.18, ry, cx + gw - 0.18, ry + sw)
            bar(cx + 0.18, ry + gh - sw, cx + gw - 0.18, ry + gh)
            bar(cx, ry + 0.18, cx + sw, ry + gh - 0.18)
            bar(cx + gw - sw, ry + 0.18, cx + gw, ry + gh - 0.18)
            cx += gw + gap


def paint_cnc_screw(
    rgb_buf: np.ndarray,
    cx: float,
    cy: float,
    r_outer: float,
    c_well: tuple[int, int, int],
    c_ring: tuple[int, int, int],
    c_hex: tuple[int, int, int],
    clip: np.ndarray | None = None,
):
    paint(rgb_buf, fill_mask(circle_pts(cx, cy, r_outer)), c_well, clip=clip)
    paint(rgb_buf, fill_mask(circle_pts(cx, cy, r_outer * 0.64)), c_ring, clip=clip)
    paint(rgb_buf, fill_mask(circle_pts(cx, cy, r_outer * 0.30)), c_hex, clip=clip)


def finalize_outlined_rgba(
    rgb: np.ndarray,
    solid: np.ndarray,
    pocket_fill_rgb: tuple[int, int, int],
    fine_ext_zone: np.ndarray | None = None,
    foregrip_hole_zone: np.ndarray | None = None,
) -> Image.Image:
    """Apply RimWorld/DMS outer & adaptive inner outlines with spatial refinement around delicate skeletonized metalwork."""
    outside = (solid == 0).astype(np.uint8)
    num_lbl, lbl_map, stats, _ = cv2.connectedComponentsWithStats(outside, connectivity=8)
    bg_label = int(lbl_map[0, 0])

    large_hole = np.zeros_like(outside)
    small_hole = np.zeros_like(outside)
    fg_hole = np.zeros_like(outside)
    micro_hole = np.zeros_like(outside)
    for lid in range(1, num_lbl):
        if lid == bg_label:
            continue
        area_512 = stats[lid, cv2.CC_STAT_AREA] / float(K * K)
        min_dim_512 = min(stats[lid, cv2.CC_STAT_WIDTH], stats[lid, cv2.CC_STAT_HEIGHT]) / float(K)
        comp_mask = lbl_map == lid
        if area_512 < 6.0:
            solid[comp_mask] = 255
        elif foregrip_hole_zone is not None and np.any(comp_mask & (foregrip_hole_zone > 0)):
            fg_hole[comp_mask] = 1
        elif area_512 < 52.0 or min_dim_512 < 6.5:
            micro_hole[comp_mask] = 1
        elif area_512 < 240.0 or min_dim_512 < 14.0:
            small_hole[comp_mask] = 1
        else:
            large_hole[comp_mask] = 1

    outside = (solid == 0).astype(np.uint8)
    dist_out = distance_transform_edt(outside)

    if fine_ext_zone is not None:
        # Smooth transition between bold 5.0px body outline and crisp 3.35px sculpted foregrip outline
        blur_w = cv2.GaussianBlur(fine_ext_zone.astype(np.float32) / 255.0, (0, 0), sigmaX=3.0 * K)
        blur_w = np.clip(blur_w, 0.0, 1.0)
        ext_r = (OUTER_OUTLINE_PX * (1.0 - blur_w) + FOREGRIP_OUTER_OUTLINE_PX * blur_w) * K
    else:
        ext_r = np.full(outside.shape, OUTER_OUTLINE_PX * K, dtype=np.float32)

    outline_r = ext_r.astype(np.float32)
    outline_r[large_hole == 1] = LARGE_HOLE_OUTLINE_PX * K
    outline_r[small_hole == 1] = SMALL_HOLE_OUTLINE_PX * K
    outline_r[fg_hole == 1] = FOREGRIP_HOLE_OUTLINE_PX * K
    outline_r[micro_hole == 1] = MICRO_HOLE_OUTLINE_PX * K

    cover = ((solid > 0) | (dist_out <= outline_r)).astype(np.uint8) * 255
    dist_inside_cover = distance_transform_edt(cover > 0)
    concave_pockets = (outside > 0) & (cover > 0) & (dist_inside_cover > (outline_r + 0.45 * K))

    rgb[solid == 0] = (0, 0, 0)
    rgb[concave_pockets] = pocket_fill_rgb

    out_h = (Y1 - Y0) // K
    rgb_512_band = cv2.resize(rgb, (OUT_SIZE, out_h), interpolation=cv2.INTER_AREA)
    a_512_band = cv2.resize(cover, (OUT_SIZE, out_h), interpolation=cv2.INTER_AREA)
    rgb_512_band[a_512_band < 255] = (0, 0, 0)

    rgba = np.zeros((OUT_SIZE, OUT_SIZE, 4), dtype=np.uint8)
    y0_out = Y0 // K
    rgba[y0_out : y0_out + out_h, :, :3] = rgb_512_band
    rgba[y0_out : y0_out + out_h, :, 3] = a_512_band
    return Image.fromarray(rgba, mode="RGBA")


# ---------------------------------------------------------------------------
# Variant 1: Strinova Flavia "Solo Dance / 独舞" (KRISS_Vector_Duwu.png) - v6 Precision
# ---------------------------------------------------------------------------


def render_vector_duwu() -> Image.Image:
    P = {
        "dark_hi": hex_rgb("#4F5667"),
        "dark_main": hex_rgb("#353944"),
        "dark_low": hex_rgb("#262932"),
        "rubber_hi": hex_rgb("#424652"),
        "rubber_main": hex_rgb("#2B2E37"),
        "rubber_low": hex_rgb("#1F2229"),
        "slate_hi": hex_rgb("#6F778B"),
        "slate_main": hex_rgb("#515666"),
        "slate_low": hex_rgb("#3D414E"),
        # Low-contrast subtle stealth tonal blocks (so flat panels & magazine stay genuinely flat!)
        "stealth_hi": hex_rgb("#62697B"),
        "stealth_main": hex_rgb("#484C5B"),
        "stealth_low": hex_rgb("#363A46"),
        # Flat matte magazine palette (NO 3-band vertical stripes!)
        "mag_flat": hex_rgb("#484C59"),
        "mag_stealth": hex_rgb("#404450"),
        "mag_edge": hex_rgb("#5B6070"),
        # Anodized cool silver-ice metal (SL-8120 flat-sided square shroud, sculpted foregrip, lower tie-rod)
        "silver_hi": hex_rgb("#C9D3E8"),
        "silver_main": hex_rgb("#96A1B6"),
        "silver_low": hex_rgb("#6B758A"),
        "silver_dark": hex_rgb("#51596B"),
        "engrave": hex_rgb("#4C5466"),
        "seam": hex_rgb("#23262F"),
        "recess": hex_rgb("#1B1E26"),
        "blue_deep": hex_rgb("#1540B8"),
        "blue_main": hex_rgb("#296BFF"),
        "blue_hi": hex_rgb("#80C4FF"),
        "white_main": hex_rgb("#F4F8FF"),
        "white_low": hex_rgb("#CFD8EA"),
        "amber_main": hex_rgb("#C88D32"),
        "amber_hi": hex_rgb("#E6B055"),
    }

    rgb = np.zeros((BH, SS, 3), dtype=np.uint8)
    solid = np.zeros((BH, SS), dtype=np.uint8)

    def add_solid(m: np.ndarray):
        nonlocal solid
        solid = np.maximum(solid, m)

    stealth_polys = [
        [(52, 212), (78, 212), (70, 238), (46, 238)],
        [(214, 213), (242, 213), (231, 237), (206, 237)],
        [(222, 247), (251, 247), (239, 276), (210, 276)],
        [(183, 250), (205, 250), (197, 274), (176, 274)],
    ]
    m_stealth = np.zeros((BH, SS), dtype=np.uint8)
    for sp in stealth_polys:
        m_stealth = np.maximum(m_stealth, fill_mask(rounded_poly(sp, 2.5)))

    def paint_slate_panel(mask: np.ndarray, hi_m: np.ndarray, low_m: np.ndarray, with_stealth: bool = True):
        paint(rgb, mask, P["slate_main"])
        if with_stealth:
            paint(rgb, m_stealth, P["stealth_main"], clip=mask)
        paint(rgb, hi_m, P["slate_hi"], clip=mask)
        if with_stealth:
            paint(rgb, hi_m & m_stealth, P["stealth_hi"], clip=mask)
        paint(rgb, low_m, P["slate_low"], clip=mask)
        if with_stealth:
            paint(rgb, low_m & m_stealth, P["stealth_low"], clip=mask)

    # -----------------------------------------------------------------------
    # 1. Square Barrel Shroud (SL-8120): Wide Clean Flat Side + Left Groove + 'SL-8120' + Right Groove + Latch!
    # -----------------------------------------------------------------------
    shroud_pts = rrect(365.0, 209.0, 487.0, 229.0, 0.9)
    m_shroud = fill_mask(shroud_pts)
    add_solid(m_shroud)
    # Wide flat matte alloy side (y = 213.0..225.6) + narrow crisp top/bottom 45-deg chamfers
    paint(rgb, m_shroud, P["silver_main"])
    paint(rgb, fill_mask([(365, 209.0), (487, 209.0), (487, 213.0), (365, 213.0)]), P["silver_hi"], clip=m_shroud)
    paint(rgb, stroke_mask([(365, 213.1), (478.2, 213.1)], 0.7), hex_rgb("#AEBAD0"), clip=m_shroud)
    paint(rgb, fill_mask([(365, 225.6), (487, 225.6), (487, 229.0), (365, 229.0)]), P["silver_low"], clip=m_shroud)

    # Left recessed CNC horizontal slot (x = 366.0..395.0) + right short recessed CNC slot (x = 427.5..445.0)
    for gx0, gx1 in [(366.0, 395.0), (427.5, 445.0)]:
        paint(rgb, fill_mask(rrect(gx0, 218.2, gx1, 220.7, 0.45)), hex_rgb("#4C5466"), clip=m_shroud)
        paint(rgb, fill_mask(rrect(gx0, 218.2, gx1, 219.1, 0.2)), hex_rgb("#3C4353"), clip=m_shroud)
        paint(rgb, fill_mask(rrect(gx0, 220.7, gx1, 221.4, 0.2)), hex_rgb("#B2BCD2"), clip=m_shroud)

    # Pixel-grid-locked 5-row engraved 'SL-8120' inscription between the two grooves (x = 399..423, y = 217..222)!
    draw_sl8120(rgb, x0=399.0, y0=217.0, glyph_h=5.0, color=hex_rgb("#464E60"), clip=m_shroud)

    # Front recessed dark-grey latch assembly (vertical locking slot + chamfered latch block + crisp white bar!)
    paint(rgb, fill_mask(rrect(449.6, 215.4, 475.6, 223.8, 0.9)), P["dark_low"], clip=m_shroud)
    paint(rgb, fill_mask(rrect(450.9, 216.2, 453.0, 223.0, 0.3)), P["recess"], clip=m_shroud)
    paint(rgb, fill_mask(rrect(453.2, 216.2, 454.7, 223.0, 0.2)), P["silver_low"], clip=m_shroud)
    latch_blk = fill_mask(rrect(455.4, 216.0, 474.8, 223.2, 0.7))
    paint(rgb, latch_blk, hex_rgb("#4E5464"), clip=m_shroud)
    paint(rgb, fill_mask(rrect(455.4, 216.0, 474.8, 217.6, 0.35)), hex_rgb("#6B7285"), clip=m_shroud & latch_blk)
    paint(rgb, fill_mask(rrect(455.4, 221.8, 474.8, 223.2, 0.35)), hex_rgb("#383C48"), clip=m_shroud & latch_blk)
    # Crisp vertical white indicator line on right side of latch block (exact to Feedback Board 2 bottom-left!)
    paint(rgb, fill_mask(rrect(471.0, 217.3, 472.7, 221.9, 0.25)), P["white_main"], clip=m_shroud)

    # Electric-blue muzzle collar cap
    m_blue_cap = fill_mask(
        rounded_poly(
            [
                (478.2, 209.0),
                (487.0, 209.0),
                (487.0, 229.0),
                (478.2, 229.0),
                (478.2, 224.2),
                (481.2, 224.2),
                (481.2, 213.8),
                (478.2, 213.8),
            ],
            0.6,
        )
    )
    paint(rgb, m_blue_cap, P["blue_main"], clip=m_shroud)
    paint(rgb, fill_mask([(478, 209.0), (487, 209.0), (487, 213.6), (478, 213.6)]), P["blue_hi"], clip=m_shroud & m_blue_cap)
    paint(rgb, fill_mask([(478, 225.0), (487, 225.0), (487, 229.0), (478, 229.0)]), P["blue_deep"], clip=m_shroud & m_blue_cap)

    # -----------------------------------------------------------------------
    # 2. Forward-Canted Extended Magazine: DEAD-FLAT MATTE PLANE (Zero Right-Edge Bright Strip!)
    # -----------------------------------------------------------------------
    mag_pts = rounded_poly(
        [(208.5, 275.5), (229.5, 278.5), (204.2, 340.5), (183.5, 334.8)],
        1.2,
    )
    m_mag = fill_mask(mag_pts)
    add_solid(m_mag)
    # Entire magazine side is one dead-flat uniform matte dark-slate slab!
    paint(rgb, m_mag, P["mag_flat"])
    # Subtle, ultra-restrained organic stealth dark-tone patches (delta-L ~ 4, flat matte, zero vertical facet lines!)
    mag_st1 = fill_mask(rounded_poly([(204, 290), (224, 294), (217, 309), (196, 304)], 3.0))
    mag_st2 = fill_mask(rounded_poly([(188, 314), (206, 319), (201, 333), (184, 329)], 3.0))
    paint(rgb, mag_st1 | mag_st2, P["mag_stealth"], clip=m_mag)
    # Ultra-faint +4 hairline front catchlight (no bright edge band!) + short top magwell insertion shadow
    paint(rgb, stroke_mask([(228.9, 279.0), (204.3, 339.2)], 0.8), hex_rgb("#4E5361"), clip=m_mag)
    paint(rgb, fill_mask([(207, 275.5), (230, 278.5), (228, 283.5), (205, 280.3)]), P["dark_low"], clip=m_mag)

    # Black locking strap block on lower-left + crisp slanted white '▼' marker
    mag_strap = fill_mask(
        rounded_poly([(182.8, 326.2), (192.6, 329.0), (190.8, 334.8), (181.2, 332.0)], 0.7)
    )
    paint(rgb, mag_strap, P["rubber_low"], clip=m_mag)
    paint(rgb, fill_mask([(193.8, 329.8), (198.6, 331.2), (195.2, 335.2)]), P["white_main"], clip=m_mag)

    # L-wrapped sculpted silver alloy basepad (with authentic upright front collar & slight bottom-right toe lip!)
    mag_pad_pts = rounded_poly(
        [
            (182.0, 332.2),
            (199.4, 337.0),
            (203.4, 327.8),  # front-right L-collar wrapping up the front toe!
            (207.8, 329.2),
            (203.4, 344.2),
            (204.2, 346.6),  # subtle protruding toe lip at bottom-right!
            (202.4, 347.8),
            (179.6, 341.0),
        ],
        [0.9, 0.9, 0.8, 0.9, 0.8, 0.7, 1.2, 1.4],
    )
    m_mag_pad = fill_mask(mag_pad_pts)
    add_solid(m_mag_pad)
    paint(rgb, m_mag_pad, P["silver_main"])
    paint(rgb, stroke_mask([(182.2, 333.0), (199.8, 337.9), (204.0, 328.4)], 1.2), P["silver_hi"], clip=m_mag_pad)
    paint(rgb, fill_mask([(179.4, 338.2), (204.2, 345.0), (203.2, 348.0), (179.4, 341.2)]), P["silver_low"], clip=m_mag_pad)
    paint(rgb, stroke_mask([(181.2, 337.6), (201.8, 343.4)], 0.8), P["silver_dark"], clip=m_mag_pad)

    # -----------------------------------------------------------------------
    # 3. Sculpted Skeletonized Metal Foregrip (Feedback Board 2 Top-Left!)
    #    - Straight colinear front & rear struts (~70.5 deg) + crisp CNC finger-stop lug at Crossbar #1
    #    - Airy tall 3 cutouts + razor-slim 2.4px CNC crossbars + forward-flicked bottom toe lip
    #    - Surgical 2.65px exterior / 0.55px interior hole outline so borders never blunt the metalwork!
    # -----------------------------------------------------------------------
    fg_outer_pts = rounded_poly(
        [
            (271.4, 234.8),  # top clamp rear-left
            (299.2, 234.8),  # top clamp front-right
            (299.2, 238.8),  # upper-front clamp beak tip!
            (295.4, 241.2),  # step inward onto colinear front strut line
            (292.2, 250.2),  # upper front strut (straight!)
            (294.7, 252.0),  # PROTRUDING CNC FINGER-STOP LUG (aligned with Crossbar #1!)
            (294.0, 254.4),  # lug lower facet
            (289.9, 256.6),  # crisp finger-notch return onto colinear front strut line!
            (280.8, 282.4),  # lower front strut (straight & colinear!)
            (283.2, 286.8),  # FORWARD-FLICKED BOTTOM TOE LIP!
            (281.4, 288.8),  # toe bottom tip
            (258.4, 281.8),  # taut rear-bottom heel
            (273.2, 240.0),  # straight sleek rear spine!
            (271.4, 238.8),
        ],
        [0.7, 0.7, 0.8, 0.9, 0.8, 0.8, 0.8, 0.9, 0.8, 0.8, 0.9, 1.2, 0.8, 0.7],
    )
    m_fg_raw = fill_mask(fg_outer_pts)

    # Three tall, airy slanted parallelogram windows separated by slim 2.4px CNC crossbars!
    fg_h1 = fill_mask(slanted_slot(277.3, 241.0, 13.8, 252.0, -3.9, r=0.85))
    fg_h2 = fill_mask(slanted_slot(272.5, 254.4, 13.8, 266.0, -4.1, r=0.85))
    fg_h3 = fill_mask(slanted_slot(267.6, 268.4, 13.8, 280.4, -4.2, r=0.85))
    m_fg_holes = fg_h1 | fg_h2 | fg_h3
    m_fg_solid = m_fg_raw & (~m_fg_holes)
    add_solid(m_fg_solid)

    # Clean satin silver alloy body + crisp CNC facet highlights on struts, slim crossbars, finger-stop lug & toe!
    paint(rgb, m_fg_solid, P["silver_main"])
    paint(rgb, fill_mask(rrect(271.0, 234.8, 299.5, 240.2, 0.5)), P["silver_low"], clip=m_fg_solid)
    paint(rgb, fill_mask(rrect(271.5, 237.2, 299.2, 239.2, 0.35)), P["silver_hi"], clip=m_fg_solid)
    paint(
        rgb,
        stroke_mask(
            [(298.6, 238.8), (295.0, 241.4), (291.9, 250.2), (294.3, 252.1), (293.6, 254.3)],
            1.3,
        ),
        P["silver_hi"],
        clip=m_fg_solid,
    )
    paint(
        rgb,
        stroke_mask([(289.6, 256.8), (280.5, 282.5), (282.8, 286.8)], 1.3),
        P["silver_hi"],
        clip=m_fg_solid,
    )
    for rx0, ry0, rx1, ry1 in [
        (272.2, 252.7, 293.8, 252.7),
        (267.2, 266.7, 286.2, 266.7),
        (259.6, 281.4, 282.4, 287.2),
    ]:
        paint(rgb, stroke_mask([(rx0, ry0), (rx1, ry1)], 1.15), P["silver_hi"], clip=m_fg_solid)
    paint(rgb, stroke_mask([(273.3, 240.4), (258.8, 281.4)], 1.2), P["silver_low"], clip=m_fg_solid)

    # Spatial refinement zones for foregrip exterior (2.65px) & interior holes (0.55px)
    m_fg_ext_zone = cv2.dilate(m_fg_raw, np.ones((int(6 * K), int(6 * K)), np.uint8))
    m_fg_hole_zone = cv2.dilate(m_fg_holes, np.ones((int(3 * K), int(3 * K)), np.uint8))

    # -----------------------------------------------------------------------
    # 4. Integrated Stock: Swept Flavia Butterfly + Pixel-Crisp 'SL-8120' + Circular QD Ring + Bottom Rubber Sole!
    #    (Exact match to Feedback Board 2 Top-Right 1:1 Reference!)
    # -----------------------------------------------------------------------
    tierod_bar = fill_mask(
        rounded_poly(
            [
                (85.5, 250.2),
                (94.0, 250.2),
                (154.5, 273.0),
                (177.8, 273.0),
                (177.8, 276.2),
                (153.8, 276.2),
                (85.5, 253.6),
            ],
            0.8,
        )
    )
    tierod_lug1 = fill_mask(rrect(94.5, 251.5, 99.5, 254.5, 0.5))
    tierod_lug2 = fill_mask(rrect(107.0, 256.0, 111.5, 258.8, 0.5))
    gusset_left = fill_mask(
        rounded_poly(
            [(154.8, 273.2), (171.8, 260.6), (173.2, 262.8), (158.4, 273.4)],
            0.4,
        )
    )
    gusset_right = fill_mask(
        rounded_poly(
            [(171.4, 261.0), (173.8, 260.4), (177.8, 273.4), (175.4, 273.4)],
            0.4,
        )
    )
    m_tierod = tierod_bar | tierod_lug1 | tierod_lug2 | gusset_left | gusset_right
    add_solid(m_tierod)
    paint(rgb, m_tierod, P["silver_main"])
    paint(
        rgb,
        fill_mask([(85, 250.0), (178, 250.0), (178, 263.5), (159, 274.2), (153, 274.4), (85, 251.8)])
        | fill_mask([(154, 273.0), (177.5, 273.0), (177.5, 274.4), (154, 274.4)]),
        P["silver_hi"],
        clip=m_tierod,
    )
    paint(
        rgb,
        fill_mask([(85, 252.2), (154, 274.8), (178, 274.8), (178, 276.8), (85, 254.5)]),
        P["silver_low"],
        clip=m_tierod,
    )

    # Rear black rubber buttpad (extends cleanly down to heel y = 244.8)
    butt_pts = rounded_poly(
        [(25.5, 194.0), (28.5, 191.0), (36.8, 191.0), (36.8, 244.8), (28.8, 244.8), (25.5, 240.5)],
        1.4,
    )
    m_butt = fill_mask(butt_pts)
    add_solid(m_butt)
    paint(rgb, m_butt, P["rubber_main"])
    paint(rgb, fill_mask([(25, 191), (37, 191), (37, 197.5), (25, 197.5)]), P["rubber_hi"], clip=m_butt)
    paint(rgb, fill_mask([(25, 237.5), (37, 237.5), (37, 245.2), (25, 245.2)]), P["rubber_low"], clip=m_butt)
    for ny in (203.0, 213.0, 223.0, 233.0):
        paint(rgb, fill_mask(rrect(25.5, ny, 31.0, ny + 2.2, 0.5)), P["rubber_low"], clip=m_butt)

    # Lower Stock Frame (with continuous sloped black bottom rubber sole, 45-deg trapezoid, QD ring & blue triangle!)
    stock_lower_pts = rounded_poly(
        [
            (36.0, 203.5),
            (103.5, 203.5),
            (92.0, 220.2),
            (91.5, 252.6),
            (83.8, 252.6),
            (43.5, 243.4),
            (36.0, 243.4),
        ],
        [1.0, 1.5, 3.0, 1.5, 1.6, 1.4, 1.0],
    )
    m_stock_low = fill_mask(stock_lower_pts)
    add_solid(m_stock_low)
    paint_slate_panel(
        m_stock_low,
        fill_mask([(36, 203.5), (104, 203.5), (104, 207.8), (36, 207.8)]),
        fill_mask([(36, 239.0), (92, 248.0), (92, 253.0), (36, 244.0)]),
        with_stealth=True,
    )

    # Outer recessed contour seam on lower stock + 45-deg hypotenuse dark trapezoid pocket
    st_frame_pts = [(49.5, 209.2), (83.0, 209.2), (89.0, 219.2), (89.0, 244.2), (49.5, 234.8)]
    paint(rgb, stroke_mask(st_frame_pts, 1.3, closed=True), P["slate_low"], clip=m_stock_low)

    trap_pts = [(54.0, 213.6), (65.8, 213.6), (65.8, 218.2), (54.0, 226.4)]
    m_trap = fill_mask(rounded_poly(trap_pts, 1.2))
    paint(rgb, m_trap, P["dark_low"], clip=m_stock_low)
    paint(rgb, stroke_mask([(54.4, 226.2), (65.8, 218.2)], 1.2), P["slate_hi"], clip=m_stock_low)

    # Continuous sloped black bottom rubberized stock sole + lower-right pin dot (exact to 1:1 stock crop!)
    bot_pad = fill_mask(
        rounded_poly(
            [(43.2, 243.6), (46.8, 238.4), (83.5, 247.4), (83.5, 253.0), (43.2, 243.8)],
            1.2,
        )
    )
    paint(rgb, bot_pad, P["rubber_low"], clip=m_stock_low)
    paint(rgb, stroke_mask([(46.5, 238.6), (83.2, 247.6)], 1.1), P["dark_hi"], clip=m_stock_low & bot_pad)
    paint(rgb, fill_mask(circle_pts(87.8, 248.8, 1.35)), P["recess"], clip=m_stock_low)

    # Upper Stock Cheek Beam: Clean Flat Satin Slate Surface (NO dark box behind SL-8120!) + Right Pill Slot!
    cheek_pts = rounded_poly(
        [(36.0, 191.0), (125.0, 191.0), (129.0, 196.5), (125.0, 205.5), (36.0, 205.5)],
        1.4,
    )
    m_cheek = fill_mask(cheek_pts)
    add_solid(m_cheek)
    paint(rgb, m_cheek, P["slate_main"])
    paint(rgb, fill_mask([(36, 191.0), (129, 191.0), (129, 193.2), (36, 193.2)]), P["slate_hi"], clip=m_cheek)
    paint(rgb, fill_mask([(36, 202.8), (129, 202.8), (129, 205.8), (36, 205.8)]), P["slate_low"], clip=m_cheek)
    paint(rgb, stroke_mask([(36.5, 205.2), (102.5, 205.2)], 1.5), P["seam"], clip=m_cheek | m_stock_low)
    # Subtle horizontal cheek bevel catchlight below markings + right dark pill slot
    paint(rgb, stroke_mask([(43.0, 202.2), (121.0, 202.2)], 0.8), hex_rgb("#656D80"), clip=m_cheek)
    paint(rgb, fill_mask(rrect(105.5, 196.4, 115.5, 198.8, 0.7)), P["dark_low"], clip=m_cheek)

    # Sculpted Circular QD Sling Ring Boss at (86.8, 211.0) + Small Electric-Blue Triangle below-left of it!
    paint(rgb, fill_mask(circle_pts(86.8, 211.0, 5.5)), P["seam"], clip=m_stock_low | m_cheek)
    paint(rgb, fill_mask(circle_pts(86.8, 211.0, 4.1)), P["slate_hi"], clip=m_stock_low | m_cheek)
    paint(rgb, fill_mask(circle_pts(86.8, 211.4, 3.7)), P["slate_main"], clip=m_stock_low | m_cheek)
    paint(rgb, fill_mask(circle_pts(86.8, 211.0, 2.0)), P["recess"], clip=m_stock_low | m_cheek)
    paint(rgb, fill_mask([(80.2, 217.5), (84.5, 219.4), (80.6, 221.8)]), P["blue_main"], clip=m_stock_low)

    # Flavia's Iconic Swept White Butterfly Emblem (x = 59.8..68.4, y = 192.6..200.0) + Pixel-Crisp 'SL-8120'!
    bfly_forewing = fill_mask(
        [
            (59.8, 199.1),
            (63.0, 198.1),
            (63.8, 195.0),
            (66.2, 192.6),  # tall swept forewing apex!
            (65.6, 197.6),
            (64.4, 200.0),
            (61.0, 200.0),
        ]
    )
    bfly_hindwing = fill_mask(
        [
            (66.1, 200.0),
            (67.4, 197.2),
            (68.6, 200.0),
        ]
    )
    paint(rgb, bfly_forewing, P["white_main"], clip=m_cheek)
    paint(rgb, bfly_hindwing, P["white_low"], clip=m_cheek)

    draw_sl8120(rgb, x0=70.0, y0=195.0, glyph_h=5.0, color=P["white_main"], clip=m_cheek)

    # -----------------------------------------------------------------------
    # 5. Angled Pistol Grip, Proud Base Collar, Trigger & Guard
    # -----------------------------------------------------------------------
    grip_pts = rounded_poly(
        [
            (131.0, 207.5),
            (159.5, 207.5),
            (142.5, 267.5),
            (118.5, 260.8),
            (133.5, 217.5),
        ],
        [1.5, 1.5, 1.6, 1.6, 4.0],
    )
    m_grip = fill_mask(grip_pts)
    add_solid(m_grip)
    paint(rgb, m_grip, P["dark_main"])
    paint(rgb, stroke_mask([(158.5, 208.5), (142.2, 266.5)], 2.0), P["dark_hi"], clip=m_grip)
    paint(rgb, fill_mask([(118, 207.5), (134, 207.5), (122, 263), (118, 261)]), P["dark_low"], clip=m_grip)

    grip_collar = fill_mask(rounded_poly([(117.8, 254.5), (144.5, 262.0), (142.6, 268.2), (116.8, 260.8)], 1.2))
    add_solid(grip_collar)
    paint(rgb, grip_collar, P["rubber_main"])
    paint(rgb, fill_mask([(117.8, 254.5), (144.5, 262.0), (143.8, 264.6), (117.2, 257.2)]), P["dark_hi"], clip=grip_collar)

    grip_inlay = fill_mask(rounded_poly([(135.5, 221.0), (150.0, 224.0), (141.5, 253.5), (126.8, 250.0)], 2.2))
    paint(rgb, grip_inlay, P["rubber_low"], clip=m_grip)
    for gy in range(225, 250, 5):
        gx_off = (gy - 223) * 0.30
        paint(
            rgb,
            stroke_mask([(135.0 - gx_off, gy), (147.0 - gx_off, gy + 2.8)], 1.3),
            P["dark_main"],
            clip=m_grip & grip_inlay,
        )

    m_trig = fill_mask(
        rounded_poly([(164.5, 209.5), (171.5, 209.5), (169.5, 216.8), (171.5, 221.0), (167.2, 221.8), (164.2, 216.5)], 0.8)
    )
    add_solid(m_trig)
    paint(rgb, m_trig, P["slate_hi"])

    tguard_pts = rounded_poly(
        [
            (151.0, 228.5),
            (183.5, 229.5),
            (188.5, 210.5),
            (193.5, 210.5),
            (187.5, 234.0),
            (149.0, 233.0),
        ],
        1.2,
    )
    m_tguard = fill_mask(tguard_pts)
    add_solid(m_tguard)
    paint(rgb, m_tguard, P["silver_low"])
    paint(rgb, fill_mask([(149, 228.5), (189, 228.5), (189, 231.2), (149, 231.2)]), P["silver_main"], clip=m_tguard)

    # -----------------------------------------------------------------------
    # 6. Super V Lower Receiver Housing
    # -----------------------------------------------------------------------
    lower_pts = rounded_poly(
        [
            (192.5, 209.5),
            (296.0, 209.5),
            (296.0, 236.5),
            (254.5, 236.5),
            (234.5, 278.8),
            (207.2, 278.8),
            (204.2, 281.6),
            (192.2, 281.6),
            (185.8, 276.2),
            (176.8, 276.2),
            (172.2, 261.2),
        ],
        [1.5, 1.0, 1.0, 2.0, 2.0, 1.2, 1.4, 2.2, 2.4, 0.8, 1.2],
    )
    m_lower = fill_mask(lower_pts)
    add_solid(m_lower)
    m_low_hi = fill_mask([(191, 209.5), (296, 209.5), (296, 214.0), (191, 214.0)])
    m_low_sh = fill_mask(
        [
            (175, 273.5),
            (187, 273.5),
            (193.5, 278.5),
            (205, 278.5),
            (208, 275.8),
            (232, 275.8),
            (252.0, 233.0),
            (296, 233.0),
            (296, 238.0),
            (255.5, 238.0),
            (236, 283.0),
            (175, 283.0),
        ]
    )
    paint_slate_panel(m_lower, m_low_hi, m_low_sh, with_stealth=True)

    rear_upper_bevel = fill_mask(
        rounded_poly([(192.5, 211.5), (203.0, 211.5), (193.5, 241.5), (183.0, 241.5)], 1.2)
    )
    paint(rgb, rear_upper_bevel, P["dark_main"], clip=m_lower)

    rear_black_block = fill_mask(
        rounded_poly([(182.8, 241.8), (190.2, 243.8), (181.4, 271.5), (172.2, 261.8)], 1.2)
    )
    paint(rgb, rear_black_block, P["rubber_low"], clip=m_lower)
    paint(rgb, stroke_mask([(190.2, 243.8), (181.4, 271.5)], 1.4), P["seam"], clip=m_lower)

    bottom_arc_trim = fill_mask(
        rounded_poly(
            [
                (176.8, 272.8),
                (187.2, 272.8),
                (193.8, 278.8),
                (193.8, 282.0),
                (185.5, 276.5),
                (176.8, 276.5),
            ],
            1.4,
        )
    )
    paint(rgb, bottom_arc_trim, P["rubber_main"], clip=m_lower)
    paint(rgb, stroke_mask([(176.8, 272.6), (176.8, 276.5)], 1.5), P["seam"], clip=m_lower | m_tierod)
    paint(rgb, stroke_mask([(177.0, 272.8), (187.2, 272.8), (194.2, 278.8)], 1.3), P["seam"], clip=m_lower)

    blue_diag = fill_mask(
        rounded_poly([(193.2, 220.8), (198.8, 222.5), (192.8, 240.8), (187.2, 239.0)], 1.0)
    )
    paint(rgb, blue_diag, P["blue_main"], clip=m_lower)
    paint(
        rgb,
        fill_mask(rounded_poly([(194.5, 222.2), (197.6, 223.2), (192.8, 238.2), (189.7, 237.2)], 0.6)),
        P["blue_hi"],
        clip=m_lower & blue_diag,
    )

    diag_slot_rim = fill_mask(rot_capsule(192.6, 258.6, 198.8, 264.8, 1.9))
    diag_slot_core = fill_mask(rot_capsule(191.6, 257.6, 197.8, 263.8, 1.5))
    paint(rgb, diag_slot_rim, P["slate_hi"], clip=m_lower)
    paint(rgb, diag_slot_core, P["recess"], clip=m_lower)

    seam_low_hi = stroke_mask([(211.0, 271.2), (226.5, 271.2), (243.8, 235.5)], 1.6, closed=False)
    seam_low = stroke_mask([(211.0, 272.6), (227.2, 272.6), (244.8, 235.8)], 1.7, closed=False)
    paint(rgb, seam_low_hi, P["slate_hi"], clip=m_lower)
    paint(rgb, seam_low, P["seam"], clip=m_lower)

    mag_catch = fill_mask(rot_capsule(247.5, 238.2, 245.0, 243.5, 2.2))
    paint(rgb, mag_catch, P["rubber_low"], clip=m_lower)
    paint(rgb, fill_mask(rot_capsule(247.2, 238.5, 245.2, 242.8, 1.1)), P["dark_hi"], clip=m_lower)
    paint(rgb, fill_mask(rrect(238.5, 229.2, 245.5, 231.0, 0.4)), P["white_main"], clip=m_lower)
    paint(rgb, fill_mask(rrect(247.2, 229.2, 249.0, 231.0, 0.4)), P["white_main"], clip=m_lower)

    paint_cnc_screw(rgb, 202.2, 271.2, 2.9, P["seam"], P["slate_hi"], P["recess"], clip=m_lower)
    paint_cnc_screw(rgb, 224.2, 238.5, 2.9, P["seam"], P["slate_hi"], P["recess"], clip=m_lower)

    wing_left = fill_mask(
        [
            (206.8, 220.2),
            (213.4, 231.4),
            (213.6, 243.2),
            (204.8, 235.4),
            (207.2, 229.0),
        ]
    )
    wing_right = fill_mask(
        [
            (221.4, 228.8),
            (215.1, 234.4),
            (215.4, 241.8),
            (219.6, 237.0),
        ]
    )
    wing_tail = fill_mask(
        [
            (213.6, 243.2),
            (211.2, 246.8),
            (202.5, 249.4),
            (207.6, 243.8),
        ]
    )
    paint(rgb, wing_left | wing_right, P["white_main"], clip=m_lower)
    paint(rgb, wing_tail, P["white_low"], clip=m_lower)
    blue_spark = fill_mask([(213.8, 247.2), (217.4, 246.3), (214.6, 253.6)])
    paint(rgb, blue_spark, P["blue_main"], clip=m_lower)

    # -----------------------------------------------------------------------
    # 7. Upper Receiver, CNC Hex Bolt, 2-Row Blue Circuit, Rail & Open Reflex Red-Dot
    # -----------------------------------------------------------------------
    upper_pts = rounded_poly(
        [
            (126.0, 195.0),
            (131.0, 190.0),
            (297.0, 190.0),
            (297.0, 211.5),
            (126.0, 211.5),
        ],
        1.2,
    )
    m_upper = fill_mask(upper_pts)
    add_solid(m_upper)
    paint(rgb, m_upper, P["dark_main"])
    paint(rgb, fill_mask([(126, 190.0), (297, 190.0), (297, 193.8), (126, 193.8)]), P["dark_hi"], clip=m_upper)
    paint(rgb, fill_mask([(126, 208.4), (297, 208.4), (297, 211.8), (126, 211.8)]), P["dark_low"], clip=m_upper)
    paint(rgb, stroke_mask([(127, 211.0), (266, 211.0)], 1.7), P["seam"], clip=m_upper | m_lower)

    paint(rgb, fill_mask(rrect(229.0, 194.0, 250.5, 208.0, 1.8)), P["dark_low"], clip=m_upper)
    paint(rgb, fill_mask(rrect(231.0, 195.8, 248.8, 206.5, 1.2)), P["recess"], clip=m_upper)
    paint(rgb, fill_mask(rrect(234.0, 197.0, 248.5, 205.2, 0.9)), P["rubber_hi"], clip=m_upper)

    paint(rgb, fill_mask([(134.5, 203.2), (138.2, 200.8), (138.2, 205.6)]), P["white_main"], clip=m_upper)
    paint(rgb, fill_mask(rrect(141.0, 200.5, 148.0, 205.8, 1.2)), P["rubber_low"], clip=m_upper)

    paint_cnc_screw(rgb, 198.5, 199.8, 2.8, P["recess"], P["dark_hi"], P["recess"], clip=m_upper)

    paint(rgb, fill_mask(rrect(207.5, 196.8, 210.5, 198.5, 0.4)), P["blue_main"], clip=m_upper)
    paint(rgb, fill_mask(rrect(211.8, 196.8, 214.8, 198.5, 0.4)), P["blue_main"], clip=m_upper)
    blue_l_block = fill_mask(
        rounded_poly(
            [(216.2, 198.5), (220.5, 198.5), (221.5, 196.5), (226.2, 196.5), (226.2, 201.2), (216.2, 201.2)],
            0.5,
        )
    )
    paint(rgb, blue_l_block, P["blue_main"], clip=m_upper)
    paint(rgb, fill_mask(rrect(221.8, 197.2, 225.2, 199.0, 0.3)), P["blue_hi"], clip=m_upper)
    for bx in (209.5, 213.5, 217.5, 221.5):
        paint(rgb, fill_mask(rrect(bx, 204.8, bx + 2.8, 206.8, 0.4)), P["blue_main"], clip=m_upper)

    paint(rgb, fill_mask(rrect(273.5, 197.5, 284.5, 202.8, 0.9)), P["amber_main"], clip=m_upper)
    paint(rgb, fill_mask(rrect(274.5, 198.2, 280.0, 200.2, 0.4)), P["amber_hi"], clip=m_upper)

    m_rail = fill_mask(rrect(146.0, 186.5, 294.0, 190.8, 0.8))
    add_solid(m_rail)
    paint(rgb, m_rail, P["dark_low"])
    for rx in range(150, 290, 7):
        lug = fill_mask(rrect(rx, 184.6, rx + 4.4, 187.2, 0.5))
        add_solid(lug)
        paint(rgb, lug, P["dark_hi"])

    for bx in (160.0, 280.0):
        buis = fill_mask(rounded_poly([(bx, 186.8), (bx + 2.5, 181.2), (bx + 9.5, 181.2), (bx + 11.5, 186.8)], 0.9))
        add_solid(buis)
        paint(rgb, buis, P["rubber_main"])
        paint(rgb, fill_mask(rrect(bx + 2.0, 181.2, bx + 9.5, 183.5, 0.5)), P["dark_hi"], clip=buis)

    rd_base = fill_mask(
        rounded_poly(
            [(188.5, 186.8), (190.5, 180.2), (208.0, 179.0), (221.2, 179.0), (222.0, 186.8)],
            1.1,
        )
    )
    rd_hood = fill_mask(
        rounded_poly(
            [(210.2, 180.0), (213.8, 163.2), (220.4, 163.2), (221.4, 180.0)],
            [0.6, 1.5, 1.3, 0.6],
        )
    )
    m_rd = rd_base | rd_hood
    add_solid(m_rd)
    paint(rgb, m_rd, P["dark_main"])
    paint(rgb, fill_mask([(213, 163.2), (221, 163.2), (221, 166.8), (213, 166.8)]), P["dark_hi"], clip=m_rd)
    paint(rgb, fill_mask([(189, 179.0), (210, 179.0), (210, 181.5), (189, 181.5)]), P["slate_main"], clip=m_rd)
    paint(rgb, fill_mask([(188, 183.4), (222, 183.4), (222, 187.0), (188, 187.0)]), P["dark_low"], clip=m_rd)
    paint(rgb, fill_mask(rrect(190.0, 184.8, 203.5, 187.0, 0.5)), P["silver_low"], clip=m_rd | m_rail)
    for sx in (195.0, 202.0):
        paint(rgb, fill_mask(circle_pts(sx, 182.6, 1.1)), P["silver_main"], clip=m_rd)
    paint(rgb, fill_mask(rrect(213.8, 170.6, 219.8, 174.2, 0.7)), P["blue_main"], clip=m_rd)
    paint(rgb, fill_mask(rrect(214.8, 171.2, 218.8, 172.8, 0.4)), P["blue_hi"], clip=m_rd)
    paint(rgb, fill_mask(rrect(213.8, 175.4, 219.5, 176.6, 0.3)), P["white_low"], clip=m_rd)

    # -----------------------------------------------------------------------
    # 8. Extended Sci-Fi Handguard
    # -----------------------------------------------------------------------
    hg_pts = rounded_poly(
        [
            (265.0, 212.5),
            (298.5, 212.5),
            (305.5, 189.8),
            (356.0, 189.8),
            (366.5, 209.0),
            (366.5, 229.0),
            (373.5, 229.0),
            (373.5, 236.5),
            (366.2, 239.5),
            (306.0, 239.5),
            (298.0, 235.0),
            (265.0, 235.0),
        ],
        [1.4, 1.4, 1.8, 1.8, 1.0, 0.8, 1.0, 1.3, 1.4, 1.6, 1.4, 1.4],
    )
    m_hg = fill_mask(hg_pts)
    hg_top_slot = fill_mask(rrect(313.5, 195.0, 350.5, 201.8, 1.8))
    m_hg_solid = m_hg & (~hg_top_slot)
    add_solid(m_hg_solid)

    paint(rgb, m_hg_solid, P["dark_main"])
    paint(rgb, fill_mask([(304, 189.8), (359, 189.8), (359, 193.8), (304, 193.8)]), P["dark_hi"], clip=m_hg_solid)
    paint(rgb, fill_mask([(265, 212.5), (302, 212.5), (302, 215.5), (265, 215.5)]), P["dark_hi"], clip=m_hg_solid)
    paint(rgb, fill_mask([(302, 203.8), (366.5, 203.8), (366.5, 209.0), (302, 209.0)]), P["slate_main"], clip=m_hg_solid)
    paint(rgb, fill_mask([(265, 232.0), (374, 232.0), (374, 240.0), (265, 240.0)]), P["dark_low"], clip=m_hg_solid)
    for lx in range(310, 364, 8):
        llug = fill_mask(rrect(lx, 239.0, lx + 4.8, 241.6, 0.5))
        add_solid(llug)
        paint(rgb, llug, P["dark_low"])

    paint(rgb, fill_mask(rrect(274.5, 219.5, 310.8, 226.8, 1.5)), P["recess"], clip=m_hg_solid)
    paint(rgb, fill_mask(rrect(277.2, 220.2, 287.2, 226.0, 1.0)), P["slate_hi"], clip=m_hg_solid)
    paint(rgb, fill_mask(rrect(290.8, 221.6, 308.0, 224.8, 0.8)), P["blue_main"], clip=m_hg_solid)
    paint(rgb, fill_mask(rrect(292.8, 222.1, 304.5, 223.9, 0.5)), P["blue_hi"], clip=m_hg_solid)
    paint(rgb, fill_mask([(313.2, 220.6), (317.4, 223.2), (313.2, 225.8)]), P["white_main"], clip=m_hg_solid)

    for vx in (328.2, 341.6, 355.0):
        v_rim = fill_mask(slanted_slot(vx - 1.4, 211.2, 8.0, 228.0, -5.4, r=2.0))
        v_core = fill_mask(slanted_slot(vx + 0.3, 212.6, 4.6, 226.6, -5.4, r=1.3))
        paint(rgb, v_rim, P["slate_hi"], clip=m_hg_solid)
        paint(rgb, fill_mask([(vx - 8, 211.0), (vx + 9, 211.0), (vx + 9, 218.0), (vx - 8, 218.0)]), P["slate_main"], clip=m_hg_solid & v_rim)
        paint(rgb, v_core, P["recess"], clip=m_hg_solid)

    return finalize_outlined_rgba(
        rgb,
        solid,
        P["rubber_low"],
        fine_ext_zone=m_fg_ext_zone,
        foregrip_hole_zone=m_fg_hole_zone,
    )


# ---------------------------------------------------------------------------
# Variant 2: Tactical Desert Camo Variant (KRISS_Vector_DesertCamo.png) - v6 Precision
#   - True Smooth Cylindrical Suppressor & Vertical Foregrip Column + Flat Matte Magazine!
# ---------------------------------------------------------------------------


def render_vector_desert_camo() -> Image.Image:
    P = {
        "sand_hi": hex_rgb("#EFE2CA"),
        "sand_main": hex_rgb("#DFCBA7"),
        "sand_low": hex_rgb("#BFA782"),
        "khaki_hi": hex_rgb("#D6C39F"),
        "khaki_main": hex_rgb("#C0A981"),
        "khaki_low": hex_rgb("#A18B65"),
        "brown_hi": hex_rgb("#B9936B"),
        "brown_main": hex_rgb("#9F7A53"),
        "brown_low": hex_rgb("#816140"),
        "seam_tan": hex_rgb("#685138"),
        "iron_hi": hex_rgb("#747B84"),
        "iron_main": hex_rgb("#525860"),
        "iron_low": hex_rgb("#35393F"),
        "iron_bounce": hex_rgb("#474C54"),
        "dark_hi": hex_rgb("#5A6068"),
        "dark_main": hex_rgb("#3D4148"),
        "dark_low": hex_rgb("#272A2F"),
        "dark_bounce": hex_rgb("#34383F"),
        "mag_flat": hex_rgb("#3B3F46"),
        "mag_edge": hex_rgb("#4E535C"),
        "recess": hex_rgb("#1E2126"),
        "amber_deep": hex_rgb("#8C5214"),
        "amber_main": hex_rgb("#E59624"),
        "amber_hi": hex_rgb("#FFD875"),
    }

    CAMO_PATCHES = [
        ("khaki", [(42, 189), (76, 189), (62, 224), (34, 220)]),
        ("brown", [(74, 189), (104, 189), (92, 211), (66, 211)]),
        ("brown", [(35, 227), (66, 223), (56, 250), (32, 250)]),
        ("khaki", [(94, 196), (128, 192), (116, 222), (84, 224)]),
        ("khaki", [(140, 189), (174, 189), (155, 240), (132, 234)]),
        ("brown", [(170, 189), (202, 189), (190, 212), (160, 212)]),
        ("khaki", [(130, 242), (164, 246), (178, 274), (130, 264)]),
        ("khaki", [(204, 189), (236, 189), (212, 250), (188, 246)]),
        ("brown", [(188, 248), (216, 253), (208, 280), (184, 276)]),
        ("khaki", [(228, 254), (260, 248), (246, 280), (216, 280)]),
        ("brown", [(250, 189), (286, 189), (272, 222), (244, 216)]),
        ("khaki", [(282, 189), (324, 189), (308, 235), (270, 235)]),
        ("brown", [(314, 206), (350, 194), (340, 235), (302, 235)]),
        ("khaki", [(340, 190), (366, 190), (366, 212), (332, 220)]),
    ]
    compiled_camo = [(tone, fill_mask(rounded_poly(poly, 2.6))) for tone, poly in CAMO_PATCHES]

    rgb = np.zeros((BH, SS, 3), dtype=np.uint8)
    solid = np.zeros((BH, SS), dtype=np.uint8)

    def add_solid(m: np.ndarray):
        nonlocal solid
        solid = np.maximum(solid, m)

    def paint_desert_camo(base_m: np.ndarray, hi_m: np.ndarray, low_m: np.ndarray):
        paint(rgb, base_m, P["sand_main"])
        paint(rgb, hi_m, P["sand_hi"], clip=base_m)
        paint(rgb, low_m, P["sand_low"], clip=base_m)
        for tone, cm in compiled_camo:
            if tone == "khaki":
                c_hi, c_main, c_low = P["khaki_hi"], P["khaki_main"], P["khaki_low"]
            else:
                c_hi, c_main, c_low = P["brown_hi"], P["brown_main"], P["brown_low"]
            paint(rgb, cm, c_main, clip=base_m)
            paint(rgb, cm & hi_m, c_hi, clip=base_m)
            paint(rgb, cm & low_m, c_low, clip=base_m)

    # -----------------------------------------------------------------------
    # 1. TRUE SMOOTH CYLINDRICAL Tactical SMG Suppressor (Zero Prismatic Stripes!)
    #    Coaxial on y_bore = 220.0 (y = 209.2..230.8)
    # -----------------------------------------------------------------------
    m_qd = fill_mask(rrect(348.0, 210.0, 369.5, 230.0, 1.0))
    add_solid(m_qd)
    paint_cylinder_v(
        rgb,
        m_qd,
        y_top=210.0,
        y_bot=230.0,
        hi_rgb=P["dark_hi"],
        base_rgb=P["dark_main"],
        shadow_rgb=P["dark_low"],
        bounce_rgb=P["dark_bounce"],
    )
    for qx in (355.0, 359.5, 364.0):
        paint(rgb, fill_mask(rrect(qx, 211.8, qx + 1.8, 228.2, 0.4)), P["recess"], clip=m_qd)

    sup_pts = rounded_poly(
        [
            (368.5, 210.5),
            (371.5, 209.2),
            (483.8, 209.2),
            (486.5, 211.4),
            (486.5, 228.6),
            (483.8, 230.8),
            (371.5, 230.8),
            (368.5, 229.5),
        ],
        1.2,
    )
    m_sup = fill_mask(sup_pts)
    add_solid(m_sup)

    # Main gunmetal tube: smooth continuous circular cylinder shading!
    paint_cylinder_v(
        rgb,
        m_sup,
        y_top=209.2,
        y_bot=230.8,
        hi_rgb=P["iron_hi"],
        base_rgb=P["iron_main"],
        shadow_rgb=P["iron_low"],
        bounce_rgb=P["iron_bounce"],
    )

    # Rear blast sleeve (x = 368.5..396.0) & front endcap (x = 476.8..486.5) ALSO shaded as smooth cylinders!
    m_blast = fill_mask(rrect(368.5, 209.2, 396.0, 230.8, 0.8))
    paint_cylinder_v(
        rgb,
        m_blast,
        y_top=209.2,
        y_bot=230.8,
        hi_rgb=P["dark_hi"],
        base_rgb=P["dark_main"],
        shadow_rgb=P["dark_low"],
        bounce_rgb=P["dark_bounce"],
        clip=m_sup,
    )
    paint(rgb, stroke_mask([(396.0, 209.4), (396.0, 230.6)], 1.4), P["dark_low"], clip=m_sup)

    # 3 subtle capsule-ended machined wrench flutes that wrap naturally around the cylindrical curvature!
    for fx in (403.5, 412.5, 421.5):
        m_flute = fill_mask(rrect(fx, 213.0, fx + 4.2, 227.0, 1.6))
        paint_cylinder_v(
            rgb,
            m_flute,
            y_top=209.2,
            y_bot=230.8,
            hi_rgb=hex_rgb("#595F68"),
            base_rgb=hex_rgb("#40454C"),
            shadow_rgb=hex_rgb("#2A2D32"),
            bounce_rgb=hex_rgb("#363A41"),
            clip=m_sup,
        )

    paint(rgb, stroke_mask([(476.2, 209.4), (476.2, 230.6)], 1.5), P["dark_low"], clip=m_sup)
    m_cap = fill_mask(rrect(477.0, 209.2, 486.5, 230.8, 0.8))
    paint_cylinder_v(
        rgb,
        m_cap,
        y_top=209.2,
        y_bot=230.8,
        hi_rgb=hex_rgb("#636972"),
        base_rgb=hex_rgb("#454A52"),
        shadow_rgb=P["dark_low"],
        bounce_rgb=P["dark_bounce"],
        clip=m_sup,
    )

    # -----------------------------------------------------------------------
    # 2. Forward-Canted Extended Magazine: DEAD-FLAT MATTE POLYMER SLAB (Zero Stripes or Grooves!)
    # -----------------------------------------------------------------------
    mag_pts = rounded_poly(
        [(216.5, 272.5), (237.2, 275.5), (213.8, 339.5), (193.5, 334.0)],
        1.2,
    )
    m_mag = fill_mask(mag_pts)
    add_solid(m_mag)
    paint(rgb, m_mag, P["mag_flat"])
    # Ultra-faint +4 hairline front rim (no bright edge band, no center vertical groove!) + top magwell shadow
    paint(rgb, stroke_mask([(236.7, 276.0), (213.9, 338.6)], 0.8), hex_rgb("#41454D"), clip=m_mag)
    paint(rgb, fill_mask([(215.5, 272.5), (238, 275.5), (236, 280.6), (213.5, 277.4)]), P["dark_low"], clip=m_mag)

    # Flat matte polymer floorplate with subtle top lip & locking dot
    mag_pad_pts = rounded_poly(
        [(192.4, 331.0), (215.4, 337.0), (212.8, 345.8), (189.6, 339.4)],
        1.5,
    )
    m_mag_pad = fill_mask(mag_pad_pts)
    add_solid(m_mag_pad)
    paint(rgb, m_mag_pad, hex_rgb("#33373D"))
    paint(rgb, stroke_mask([(192.6, 331.8), (215.0, 337.6)], 1.1), hex_rgb("#4D525B"), clip=m_mag_pad)
    paint(rgb, fill_mask(rrect(198.2, 336.0, 204.2, 338.6, 0.5)), P["recess"], clip=m_mag_pad)

    # -----------------------------------------------------------------------
    # 3. Underbarrel Rail & KRISS Vertical Foregrip (Smooth Saddle Blend + Rounded Grip Column!)
    # -----------------------------------------------------------------------
    ub_rail = fill_mask(
        rounded_poly(
            [(264.0, 233.5), (357.5, 233.5), (353.8, 238.8), (264.0, 238.8)],
            0.9,
        )
    )
    add_solid(ub_rail)
    paint(rgb, ub_rail, P["dark_low"])
    for rlx in range(267, 350, 7):
        rlug = fill_mask(rrect(rlx, 238.0, rlx + 4.4, 240.4, 0.4))
        add_solid(rlug)
        paint(rgb, rlug, P["dark_main"])

    vfg_pts = rounded_poly(
        [
            (287.5, 238.5),
            (335.5, 238.5),
            (335.5, 254.0),
            (331.0, 254.8),
            (326.2, 246.2),
            (318.0, 247.5),
            (316.8, 291.5),
            (312.5, 297.2),
            (296.5, 297.2),
            (292.2, 291.5),
            (293.2, 254.0),
            (287.5, 246.0),
        ],
        [1.0, 1.0, 1.2, 1.2, 3.5, 2.8, 2.2, 2.4, 2.4, 2.2, 2.5, 1.4],
    )
    m_vfg = fill_mask(vfg_pts)
    add_solid(m_vfg)
    # Smooth horizontal oval-cylinder shading on the vertical grip handle column!
    paint_cylinder_h(
        rgb,
        m_vfg,
        x_left=292.0,
        x_right=317.5,
        hi_rgb=hex_rgb("#5B616A"),
        base_rgb=P["dark_main"],
        shadow_rgb=P["dark_low"],
    )
    # Grip texture ribs ALSO shaded with cylindrical falloff so they wrap smoothly around the curved handle!
    for ry in range(258, 288, 5):
        m_rib = fill_mask(rrect(297.8, ry, 311.6, ry + 2.0, 0.7))
        paint_cylinder_h(
            rgb,
            m_rib,
            x_left=292.0,
            x_right=317.5,
            hi_rgb=hex_rgb("#42474E"),
            base_rgb=hex_rgb("#2E3137"),
            shadow_rgb=hex_rgb("#202328"),
            clip=m_vfg,
        )
    # Smooth arched vertical saddle blend (y = 245.5..251.5) from rounded grip column up into flat rail clamp!
    m_vfg_clamp = fill_mask(
        [(287, 238.5), (336, 238.5), (336, 255.0), (325.5, 246.5), (318, 246.2), (287, 245.8)]
    )
    paint(rgb, m_vfg_clamp, P["dark_main"], clip=m_vfg)
    for step_i, (sy0, sy1, alpha_sh) in enumerate([(245.5, 247.2, 0.65), (247.2, 249.0, 0.35), (249.0, 250.8, 0.14)]):
        m_band = fill_mask([(291.5, sy0), (318.5, sy0), (318.5, sy1), (291.5, sy1)]) & m_vfg & (~m_vfg_clamp)
        ys_b, xs_b = np.where(m_band)
        if len(ys_b) > 0:
            base_c = np.array(P["dark_low"], dtype=np.float32)
            rgb[ys_b, xs_b] = np.clip(
                np.rint(rgb[ys_b, xs_b].astype(np.float32) * (1.0 - alpha_sh) + base_c * alpha_sh), 0, 255
            ).astype(np.uint8)
    paint(rgb, fill_mask([(318, 238.5), (336, 238.5), (336, 242.2), (318, 242.2)]), P["dark_hi"], clip=m_vfg)
    paint(rgb, stroke_mask([(288.2, 245.8), (324.2, 245.8)], 1.1), P["dark_low"], clip=m_vfg)
    for bx in (296.0, 318.0):
        paint_cnc_screw(rgb, bx, 242.0, 2.1, P["recess"], P["iron_hi"], P["recess"], clip=m_vfg)

    # -----------------------------------------------------------------------
    # 4. Stretched Athletic KRISS DS150-Style Triangular Stock
    # -----------------------------------------------------------------------
    butt_pts = rounded_poly(
        [(24.5, 194.0), (27.5, 190.5), (36.0, 190.5), (42.0, 248.5), (33.5, 248.5), (30.0, 244.5)],
        1.5,
    )
    m_butt = fill_mask(butt_pts)
    add_solid(m_butt)
    paint(rgb, m_butt, P["dark_main"])
    paint(rgb, fill_mask([(24.5, 190.5), (37.5, 190.5), (37.5, 196.0), (24.5, 196.0)]), P["iron_main"], clip=m_butt)
    paint(rgb, fill_mask([(29.5, 242.0), (42.5, 242.0), (42.5, 249.0), (29.5, 249.0)]), P["dark_low"], clip=m_butt)
    for ny in (202.0, 212.0, 222.0, 232.0):
        paint(rgb, fill_mask(rrect(25.2, ny, 30.5, ny + 2.0, 0.4)), P["dark_low"], clip=m_butt)

    tri_outer = rounded_poly(
        [
            (34.5, 190.5),
            (130.5, 191.2),
            (130.5, 208.5),
            (104.0, 209.5),
            (55.5, 247.8),
            (40.2, 247.8),
        ],
        [1.0, 1.2, 1.2, 2.2, 2.5, 1.2],
    )
    tri_hole = fill_mask(
        rounded_poly(
            [(49.5, 205.0), (96.5, 205.0), (55.5, 234.2)],
            [1.8, 2.0, 2.0],
        )
    )
    m_tri = fill_mask(tri_outer) & (~tri_hole)
    add_solid(m_tri)

    # Narrow, restrained 3.5px top/bottom bevels so flat stock planes read cleanly without blocky prism bands
    m_tri_hi = fill_mask([(34.5, 190.5), (131, 190.5), (131, 194.5), (34.5, 194.5)])
    m_tri_low = fill_mask(
        [(39.5, 243.5), (56, 243.5), (105, 205.8), (131, 205.8), (131, 210.0), (105, 210.5), (56, 249.0), (39.5, 249.0)]
    )
    paint_desert_camo(m_tri, m_tri_hi, m_tri_low)
    paint(rgb, stroke_mask([(36.5, 200.5), (129.0, 200.5)], 1.5), P["seam_tan"], clip=m_tri)
    paint(rgb, stroke_mask([(43.5, 202.0), (47.2, 241.0)], 1.5), P["seam_tan"], clip=m_tri)
    paint_cnc_screw(rgb, 43.0, 212.5, 3.0, P["dark_low"], P["iron_hi"], P["recess"], clip=m_tri)

    cam_lever = fill_mask(
        rounded_poly([(96.5, 208.2), (127.5, 207.5), (126.5, 215.5), (113.0, 216.2), (97.5, 213.0)], 1.4)
    )
    add_solid(cam_lever)
    paint(rgb, cam_lever, P["dark_main"])
    paint(rgb, fill_mask([(97, 212.8), (127, 212.8), (127, 216.5), (97, 216.5)]), P["dark_low"], clip=cam_lever)

    buf_ring = fill_mask(rrect(129.0, 191.2, 134.8, 209.2, 0.8))
    add_solid(buf_ring)
    paint_cylinder_v(
        rgb,
        buf_ring,
        y_top=191.2,
        y_bot=209.2,
        hi_rgb=P["iron_hi"],
        base_rgb=P["dark_main"],
        shadow_rgb=P["dark_low"],
    )

    m_hinge = fill_mask(rounded_poly([(134.2, 191.0), (142.5, 190.2), (142.5, 210.5), (134.2, 209.8)], 1.0))
    add_solid(m_hinge)
    paint_desert_camo(
        m_hinge,
        fill_mask([(134, 190.2), (143, 190.2), (143, 194.2), (134, 194.2)]),
        fill_mask([(134, 207.0), (143, 207.0), (143, 211.0), (134, 211.0)]),
    )

    # -----------------------------------------------------------------------
    # 5. Lean KRISS Vector Gen II Receiver + MK1 Recessed-Suppressor Modular Shroud (Clean Flat Planes!)
    # -----------------------------------------------------------------------
    m_trig = fill_mask(
        rounded_poly([(176.5, 209.5), (183.5, 209.5), (181.5, 215.8), (183.2, 219.8), (179.0, 220.5), (176.0, 215.5)], 0.8)
    )
    add_solid(m_trig)
    paint(rgb, m_trig, P["dark_main"])
    paint(rgb, fill_mask([(180.5, 209.5), (184.5, 209.5), (184.5, 221.0), (180.5, 221.0)]), P["iron_hi"], clip=m_trig)

    m_upper_shell = fill_mask(
        rounded_poly(
            [
                (140.5, 190.5),
                (358.5, 190.5),
                (364.0, 197.0),
                (364.0, 208.8),
                (350.5, 208.8),
                (350.5, 230.2),
                (358.5, 230.2),
                (357.5, 234.5),
                (262.5, 234.5),
                (241.0, 278.5),
                (207.0, 278.5),
                (189.0, 272.8),
                (149.0, 264.5),
                (131.0, 258.2),
                (144.8, 215.5),
                (140.5, 210.2),
            ],
            [1.2, 1.4, 1.0, 0.8, 0.8, 0.8, 0.8, 1.0, 2.0, 2.2, 2.2, 2.0, 2.0, 2.2, 4.0, 1.4],
        )
    )
    hole_tguard = fill_mask(
        rounded_poly([(165.5, 211.0), (197.2, 211.0), (192.5, 229.2), (162.0, 228.2)], 1.6)
    )
    hole_knuckle = fill_mask(
        rounded_poly([(160.2, 233.8), (191.5, 234.8), (183.5, 264.8), (151.5, 258.0)], 2.2)
    )
    m_vec_shell = m_upper_shell & (~hole_tguard) & (~hole_knuckle)
    add_solid(m_vec_shell)

    # Restrained 3.5px edge chamfers so the Vector receiver side reads as a crisp flat polymer/alloy housing!
    m_vec_hi = fill_mask(
        [(140, 190.5), (364.5, 190.5), (364.5, 194.2), (140, 194.2)]
    ) | fill_mask([(157, 228.8), (198, 229.8), (197, 231.8), (156, 230.8)])
    m_vec_low = (
        fill_mask(
            [
                (130, 254.2),
                (154, 260.6),
                (190, 268.6),
                (209, 274.5),
                (239, 274.5),
                (260.5, 230.8),
                (359, 230.8),
                (359, 235.5),
                (263, 235.5),
                (243, 280.0),
                (187, 280.0),
                (130, 266.0),
            ]
        )
        | fill_mask([(130, 212), (146, 212), (134.5, 259), (130, 258)])
        | fill_mask([(350, 206.0), (364.5, 206.0), (364.5, 209.2), (350, 209.2)])
    )
    paint_desert_camo(m_vec_shell, m_vec_hi, m_vec_low)

    grip_pad = fill_mask(rounded_poly([(145.8, 220.5), (158.8, 223.2), (150.2, 251.5), (137.5, 248.5)], 2.0))
    paint(rgb, grip_pad, P["brown_main"], clip=m_vec_shell)
    for gy in range(225, 250, 5):
        gx_off = (gy - 223) * 0.28
        paint(rgb, stroke_mask([(145.2 - gx_off, gy), (156.2 - gx_off, gy + 2.5)], 1.4), P["seam_tan"], clip=m_vec_shell & grip_pad)

    seam_split = stroke_mask([(141.0, 210.2), (254.0, 210.2), (264.0, 215.5), (305.5, 215.5)], 1.8, closed=False)
    seam_mk1 = stroke_mask([(318.5, 191.0), (318.5, 209.5), (305.5, 215.5), (305.5, 234.0)], 1.9, closed=False)
    paint(rgb, seam_split | seam_mk1, P["seam_tan"], clip=m_vec_shell)

    for mx0, mx1 in [(324.5, 336.5), (340.5, 352.5)]:
        paint(rgb, fill_mask(rrect(mx0 - 0.8, 198.2, mx1 + 0.8, 204.0, 1.5)), P["seam_tan"], clip=m_vec_shell)
        paint(rgb, fill_mask(rrect(mx0, 199.0, mx1, 203.2, 1.1)), P["recess"], clip=m_vec_shell)
    for mpx, mpy in [(312.5, 222.5), (336.5, 222.5)]:
        paint_cnc_screw(rgb, mpx, mpy, 2.5, P["dark_low"], P["iron_hi"], P["recess"], clip=m_vec_shell)

    mag_rel = fill_mask(rrect(248.5, 223.5, 261.5, 232.8, 1.4))
    paint(rgb, mag_rel, P["dark_low"], clip=m_vec_shell)
    paint(rgb, fill_mask(rrect(250.0, 224.8, 259.8, 230.2, 0.9)), P["iron_main"], clip=m_vec_shell)

    v_outer = fill_mask(rounded_poly([(220.5, 227.5), (241.5, 227.5), (231.0, 249.0)], 1.8))
    v_inner = fill_mask(rounded_poly([(225.2, 230.8), (236.8, 230.8), (231.0, 242.8)], 1.0))
    paint(rgb, v_outer, P["seam_tan"], clip=m_vec_shell)
    paint(rgb, v_inner, P["brown_main"], clip=m_vec_shell)
    paint(rgb, fill_mask(slanted_slot(208.5, 248.5, 4.5, 266.0, -5.2, r=1.5)), P["seam_tan"], clip=m_vec_shell)

    for ri in range(5):
        ry = 244.0 + ri * 6.0
        rx = 257.5 - ri * 3.1
        paint(rgb, fill_mask(rrect(rx - 6.2, ry, rx + 0.8, ry + 2.4, 0.6)), P["seam_tan"], clip=m_vec_shell)

    paint(rgb, fill_mask(rrect(254.5, 200.0, 312.5, 205.5, 1.2)), P["recess"], clip=m_vec_shell)
    ch_bar = fill_mask(
        rounded_poly(
            [(264.0, 199.2), (312.0, 199.2), (312.0, 208.8), (301.8, 208.8), (299.8, 204.8), (264.0, 204.8)],
            1.0,
        )
    )
    paint(rgb, ch_bar, P["dark_main"], clip=m_vec_shell)
    paint(rgb, fill_mask([(264.0, 199.2), (312.0, 199.2), (312.0, 201.4), (264.0, 201.4)]), P["iron_hi"], clip=m_vec_shell & ch_bar)

    for px, py in [(200.0, 200.2), (242.0, 200.2), (278.5, 223.5), (202.0, 270.0), (229.5, 271.0)]:
        paint_cnc_screw(rgb, px, py, 3.0, P["dark_low"], P["iron_hi"], P["recess"], clip=m_vec_shell)

    for sx, sy in [(158.0, 199.5), (218.5, 199.5)]:
        sel = fill_mask(rounded_poly([(sx - 5.5, sy + 1.0), (sx + 2.5, sy - 2.2), (sx + 4.0, sy + 2.5), (sx - 4.5, sy + 3.8)], 1.1))
        paint(rgb, sel, P["dark_main"], clip=m_vec_shell)
        paint(rgb, fill_mask(circle_pts(sx + 1.2, sy + 0.5, 1.6)), P["iron_hi"], clip=m_vec_shell)

    # -----------------------------------------------------------------------
    # 6. Full-Length Matte Black-Iron Monolithic Top Rail, Folded MBUS & Mini RMR
    # -----------------------------------------------------------------------
    m_rail = fill_mask(rrect(142.0, 186.0, 358.0, 190.8, 0.8))
    add_solid(m_rail)
    paint(rgb, m_rail, P["dark_main"])
    paint(rgb, fill_mask([(142, 188.6), (358, 188.6), (358, 190.8), (142, 190.8)]), P["dark_low"], clip=m_rail)
    for rx in range(145, 355, 7):
        lug = fill_mask(rrect(rx, 183.8, rx + 4.5, 186.6, 0.5))
        add_solid(lug)
        paint(rgb, lug, P["iron_main"])
        paint(rgb, fill_mask(rrect(rx, 183.8, rx + 4.5, 185.0, 0.3)), P["iron_hi"], clip=lug)

    mbus_r = fill_mask(rounded_poly([(146.0, 186.2), (149.0, 179.0), (171.5, 179.0), (174.5, 186.2)], 1.4))
    mbus_f = fill_mask(rounded_poly([(330.0, 186.2), (333.0, 179.0), (354.0, 179.0), (357.0, 186.2)], 1.4))
    for mb in (mbus_r, mbus_f):
        add_solid(mb)
        paint(rgb, mb, P["dark_main"])
        paint(rgb, fill_mask([(144, 179.0), (358, 179.0), (358, 181.2), (144, 181.2)]), P["iron_hi"], clip=mb)
    for px in (152.5, 350.5):
        paint(rgb, fill_mask(circle_pts(px, 182.8, 1.5)), P["iron_hi"])

    rmr_mount = fill_mask(rrect(200.0, 177.8, 235.5, 186.4, 1.2))
    rmr_hood = fill_mask(
        rounded_poly(
            [
                (202.0, 178.5),
                (204.0, 169.8),
                (221.5, 164.5),
                (232.5, 164.5),
                (234.5, 178.5),
            ],
            [0.8, 2.0, 2.2, 1.6, 0.8],
        )
    )
    m_rmr = rmr_mount | rmr_hood
    add_solid(m_rmr)
    paint(rgb, m_rmr, P["dark_main"])
    paint(rgb, fill_mask([(202, 164.5), (235, 164.5), (235, 167.8), (202, 167.8)]), P["iron_hi"], clip=m_rmr)
    paint(rgb, fill_mask([(200, 182.5), (236, 182.5), (236, 186.5), (200, 186.5)]), P["dark_low"], clip=m_rmr)
    for bx in (207.0, 228.0):
        paint(rgb, fill_mask(circle_pts(bx, 182.2, 1.5)), P["iron_hi"], clip=m_rmr)

    lens_slot = fill_mask([(229.2, 166.6), (233.2, 166.6), (233.8, 176.8), (229.8, 176.8)])
    paint(rgb, lens_slot, P["amber_deep"], clip=m_rmr)
    lens_core = fill_mask([(230.2, 167.2), (233.0, 167.2), (233.5, 176.0), (230.7, 176.0)])
    paint(rgb, lens_core, P["amber_main"], clip=m_rmr)
    paint(rgb, fill_mask([(230.4, 167.4), (233.0, 167.4), (233.2, 171.5), (230.6, 171.5)]), P["amber_hi"], clip=m_rmr & lens_core)

    return finalize_outlined_rgba(rgb, solid, P["dark_low"])


# ---------------------------------------------------------------------------
# Hard Pixel QA, Determinism Check & Focus Comparison / Showcase Boards
# ---------------------------------------------------------------------------


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit_sprite(im: Image.Image, path: Path) -> dict:
    arr = np.array(im)
    assert arr.shape == (512, 512, 4), f"Expected 512x512x4, got {arr.shape}"
    rgb = arr[:, :, :3]
    a = arr[:, :, 3]
    ys, xs = np.where(a > 0)
    x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
    bw, bh = x1 - x0, y1 - y0

    trans_rgb_nonzero = int(np.sum((a == 0) & (np.max(rgb, axis=2) > 0)))
    semi = (a > 0) & (a < 255)
    semi_px = int(np.sum(semi))
    semi_nonblack = int(np.sum(semi & (np.max(rgb, axis=2) > 0)))
    opaque_px = int(np.sum(a == 255))

    s8 = np.ones((3, 3), dtype=int)
    _, cc_gt0 = label(a > 0, structure=s8)
    _, cc_eq255 = label(a == 255, structure=s8)
    lbl_tr, trans_regions = label(a == 0, structure=s8)
    bg_id = int(lbl_tr[0, 0])
    holes = []
    for hid in range(1, trans_regions + 1):
        if hid == bg_id:
            continue
        hy, hx = np.where(lbl_tr == hid)
        holes.append(
            {
                "x": int(hx.min()),
                "y": int(hy.min()),
                "w": int(hx.max() - hx.min() + 1),
                "h": int(hy.max() - hy.min() + 1),
                "area": int(len(hx)),
            }
        )

    dist_op = distance_transform_edt(a == 255)
    pure_blk = (a == 255) & (np.max(rgb, axis=2) == 0)
    max_blk_depth = round(float(dist_op[pure_blk].max()), 3) if np.any(pure_blk) else 0.0
    deep_blk_px = int(np.sum(pure_blk & (dist_op > (OUTER_OUTLINE_PX + 0.6))))

    coax_y = {}
    for col in (385, 430, 470):
        cy = np.where(a[:, col] >= 128)[0]
        if len(cy) > 0:
            coax_y[str(col)] = round(0.5 * (float(cy.min()) + float(cy.max())), 2)
    coax_vals = list(coax_y.values())
    coax_ok = (max(coax_vals) - min(coax_vals)) <= 0.01

    assert trans_rgb_nonzero == 0, f"{path.name}: transparent_rgb_nonzero={trans_rgb_nonzero}"
    assert semi_nonblack == 0, f"{path.name}: semitransparent_nonblack={semi_nonblack}"
    assert cc_gt0 == 1 and cc_eq255 == 1, f"{path.name}: disconnected components ({cc_gt0}, {cc_eq255})"
    assert deep_blk_px == 0, f"{path.name}: interior pure black pixels={deep_blk_px}"
    assert coax_ok, f"{path.name}: bore axis misalignment={coax_y}"

    return {
        "name": path.name,
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
        "bbox": [x0, y0, bw, bh],
        "center": [round(x0 + bw / 2.0, 2), round(y0 + bh / 2.0, 2)],
        "aspect": round(bw / bh, 4),
        "coax_bore_center_y": coax_y,
        "opaque_px": opaque_px,
        "semitransparent_black_aa_px": semi_px,
        "trans_rgb_nonzero": trans_rgb_nonzero,
        "semi_nonblack": semi_nonblack,
        "cc_gt0": int(cc_gt0),
        "cc_eq255": int(cc_eq255),
        "cutout_count": len(holes),
        "cutouts": holes,
        "max_black_depth": max_blk_depth,
        "deep_black_interior_px": deep_blk_px,
    }


def make_dirt_patch(w: int, h: int, seed: int = 42) -> Image.Image:
    rng = np.random.default_rng(seed)
    noise = rng.normal(0.0, 1.0, (max(8, h // 12), max(8, w // 12))).astype(np.float32)
    up = cv2.resize(noise, (w, h), interpolation=cv2.INTER_CUBIC)
    base = np.zeros((h, w, 3), dtype=np.float32)
    base[:, :, 0] = 104 + up * 7.5
    base[:, :, 1] = 92 + up * 6.5
    base[:, :, 2] = 73 + up * 5.5
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), mode="RGB")


def make_checker_patch(w: int, h: int, cell: int = 12, c1=(214, 218, 226), c2=(182, 188, 198)) -> Image.Image:
    yy, xx = np.indices((h, w))
    grid = ((xx // cell) + (yy // cell)) % 2
    arr = np.where(grid[:, :, None] == 0, np.array(c1, dtype=np.uint8), np.array(c2, dtype=np.uint8))
    return Image.fromarray(arr, mode="RGB")


def alpha_paste(dst: Image.Image, src: Image.Image, xy: tuple[int, int]):
    dst.paste(src, xy, src)


def build_v5_vs_v6_focus_board(duwu_v6: Image.Image, desert_v6: Image.Image, out_path: Path):
    """Build dedicated focus closeup comparison board (v5 Old vs v6 New + Original 1:1 Ref Crops where available)."""
    v5_dir = ROOT / "iterations" / "v5"
    if not (v5_dir / "KRISS_Vector_Duwu.png").exists():
        return
    duwu_v5 = Image.open(v5_dir / "KRISS_Vector_Duwu.png").convert("RGBA")
    desert_v5 = Image.open(v5_dir / "KRISS_Vector_DesertCamo.png").convert("RGBA")

    ref1_path = Path(
        r"G:\dev\t3ux\runtime\t3-home\userdata\attachments\5fbc2a3b-b60c-400d-9461-c59c3c53bf80-6ab58a60-9f06-4966-9800-f5f32b2ee5e5.png"
    )
    ref1 = Image.open(ref1_path).convert("RGBA") if ref1_path.exists() else None

    W, H = 1820, 1520
    board = Image.new("RGB", (W, H), (20, 23, 29))
    draw = ImageDraw.Draw(board)
    try:
        f_title = ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc", 26)
        f_sec = ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc", 16)
        f_sm = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 13)
    except Exception:
        f_title = f_sec = f_sm = ImageFont.load_default()

    draw.text(
        (28, 18),
        "v5 vs v6 重点局部直放对比检验板 (平整弹匣 · 圆润圆柱消音器 · 起伏镂空前握把 · 蝴蝶标+双处 SL-8120)",
        fill=(242, 246, 252),
        font=f_title,
    )

    # Top row: 1:1 full weapons on light & dark split cards
    for col, (lbl, sp, acc) in enumerate(
        [
            ("v6 定稿 1:1 · 还原「独舞」版 (KRISS_Vector_Duwu.png)", duwu_v6, (114, 186, 255)),
            ("v6 定稿 1:1 · 沙漠迷彩配件版 (KRISS_Vector_DesertCamo.png)", desert_v6, (236, 204, 148)),
        ]
    ):
        xb = 28 + col * 890
        draw.text((xb, 62), lbl, fill=acc, font=f_sec)
        draw.rounded_rectangle([xb, 90, xb + 872, 302], radius=8, fill=(235, 238, 243), outline=(68, 76, 92), width=1)
        draw.rounded_rectangle([xb + 536, 96, xb + 866, 296], radius=6, fill=(35, 39, 48))
        alpha_paste(board, sp.crop((0, 154, 512, 354)), (xb + 14, 98))
        alpha_paste(board, sp.resize((128, 128), Image.Resampling.LANCZOS), (xb + 554, 134))
        alpha_paste(board, sp.resize((64, 64), Image.Resampling.LANCZOS), (xb + 742, 166))
        draw.text((xb + 596, 270), "128px (暗底)", fill=(196, 206, 224), font=f_sm)
        draw.text((xb + 746, 270), "64px (暗底)", fill=(196, 206, 224), font=f_sm)

    # 6 Focus Comparison Cards (3 columns x 2 rows), each showing v5 (Nearest) vs v6 (Nearest) [+ Ref1 crop if applicable]
    # Map 512-box to Ref1 box helper
    def ref1_crop_for_512(box512):
        if ref1 is None:
            return None
        gx0, gy0, gw, gh = 227, 226, 1507, 609
        sc = 462.0 / gw
        sx0, sy0 = 25.0, 256.0 - 0.5 * (gh * sc)
        rx0 = max(0, int(round(gx0 + (box512[0] - sx0) / sc)))
        ry0 = max(0, int(round(gy0 + (box512[1] - sy0) / sc)))
        rx1 = min(ref1.width, int(round(gx0 + (box512[2] - sx0) / sc)))
        ry1 = min(ref1.height, int(round(gy0 + (box512[3] - sy0) / sc)))
        return ref1.crop((rx0, ry0, rx1, ry1))

    focus_cards = [
        ("① 独舞弹匣: 告别三段竖棱 → 平整哑光面 + 底盖L包边", duwu_v5, duwu_v6, (172, 268, 240, 353), 3, True),
        ("② 沙漠版弹匣: 告别硬棱柱 → 干净平整哑光匣体", desert_v5, desert_v6, (182, 266, 248, 352), 3, False),
        ("③ 沙漠版圆形消音器 & 握把: 硬折面 → 圆润平滑圆柱过渡", desert_v5, desert_v6, (282, 200, 492, 304), 2, False),
        ("④ 独舞镂空前握把: 前缘指槽凸台 / 微翘底唇 / 纤细描边", duwu_v5, duwu_v6, (250, 228, 308, 296), 4, True),
        ("⑤ 独舞枪托: 芙拉薇娅蝴蝶标 + SL-8120 + 圆环QD孔 + 底胶垫", duwu_v5, duwu_v6, (34, 188, 126, 258), 3, True),
        ("⑥ 独舞方柱护罩: 平整侧面 + 左右凹槽 + SL-8120 + 白线锁扣", duwu_v5, duwu_v6, (362, 202, 492, 236), 3, True),
    ]

    for idx, (ctitle, im_old, im_new, box, zf, has_ref) in enumerate(focus_cards):
        col = idx % 2
        row = idx // 2
        cx = 28 + col * 890
        cy = 324 + row * 390
        cw, ch = 872, 372
        draw.rounded_rectangle([cx, cy, cx + cw, cy + ch], radius=8, fill=(29, 33, 42), outline=(72, 80, 96), width=1)
        draw.text((cx + 14, cy + 10), ctitle, fill=(232, 238, 248), font=f_sec)

        panels = [("v5 旧版 (Nearest)", im_old.crop(box), True), ("v6 新定稿 (Nearest)", im_new.crop(box), True)]
        if has_ref and ref1 is not None:
            panels.append(("原图高清参照", ref1_crop_for_512(box), False))

        pw_each = (cw - 36 - 12 * (len(panels) - 1)) // len(panels)
        ph_each = ch - 56
        for pi, (plbl, pimg, is_nearest) in enumerate(panels):
            px = cx + 18 + pi * (pw_each + 12)
            py = cy + 42
            bg_tile = (224, 228, 235, 255) if (idx in (1, 3) and pi < 2) else (40, 45, 56, 255)
            txt_tile = (36, 42, 54) if bg_tile[0] > 180 else (196, 206, 224)
            tile = Image.new("RGBA", (pw_each, ph_each), bg_tile)
            if is_nearest:
                sc_z = zf
                while (pimg.width * sc_z > pw_each - 12 or pimg.height * sc_z > ph_each - 34) and sc_z > 2:
                    sc_z -= 1
                zm = pimg.resize((pimg.width * sc_z, pimg.height * sc_z), Image.Resampling.NEAREST)
            else:
                sc_f = min((pw_each - 14) / max(1, pimg.width), (ph_each - 36) / max(1, pimg.height))
                zm = pimg.resize((max(1, int(pimg.width * sc_f)), max(1, int(pimg.height * sc_f))), Image.Resampling.LANCZOS)
            ox = max(0, (zm.width - (pw_each - 8)) // 2)
            oy = max(0, (zm.height - (ph_each - 32)) // 2)
            zm = zm.crop((ox, oy, min(zm.width, ox + pw_each - 8), min(zm.height, oy + ph_each - 32)))
            alpha_paste(tile, zm, ((pw_each - zm.width) // 2, 26 + (ph_each - 28 - zm.height) // 2))
            board.paste(tile.convert("RGB"), (px, py))
            draw.rectangle([px, py, px + pw_each, py + ph_each], outline=(84, 92, 110), width=1)
            draw.text((px + 8, py + 5), plbl, fill=txt_tile, font=f_sm)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    board.save(out_path, format="PNG", compress_level=6)


def build_showcase_board(duwu: Image.Image, desert: Image.Image, metrics: dict, out_path: Path):
    W, H = 1720, 1710
    board = Image.new("RGB", (W, H), (20, 23, 29))
    draw = ImageDraw.Draw(board)
    try:
        f_title = ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc", 28)
        f_sec = ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc", 17)
        f_lbl = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 14)
        f_sm = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 13)
    except Exception:
        f_title = f_sec = f_lbl = f_sm = ImageFont.load_default()

    draw.rounded_rectangle([24, 18, W - 24, 98], radius=10, fill=(29, 34, 43), outline=(62, 70, 86), width=1)
    draw.text(
        (42, 28),
        "starcct · KRISS Vector 双版本 2D 正交武器贴图定稿验收板 (Track: gemini-4-carbon · v6 Final)",
        fill=(242, 246, 252),
        font=f_title,
    )
    draw.text(
        (42, 66),
        "规格: 512×512 RGBA PNG | 90° 正交侧视 (+x) | 平整哑光匣体 & 圆润平滑圆柱消音器 | 芙拉薇娅蝴蝶标+双处 SL-8120 & 起伏镂空前握把 | 黑底消锯齿 RGB(a<255)=(0,0,0)",
        fill=(164, 176, 198),
        font=f_lbl,
    )

    bgs = [
        ("浅色军械库 UI 底 (#ECEFF3 · 1:1 原大 + 128px / 64px 缩略预览)", "solid", (236, 239, 243), (44, 50, 62)),
        ("RimWorld 泥地地表底 (Terrain Dirt · 1:1 原大 + 128px / 64px 缩略预览)", "dirt", None, (242, 236, 222)),
        ("暗色金属掩体底 (#252932 · 1:1 原大 + 128px / 64px 缩略预览)", "solid", (37, 41, 50), (194, 204, 222)),
        ("Alpha 透明棋盘格底 (边缘纯净度与全镂空窗检验 · 零灰白杂边)", "checker", None, (36, 42, 52)),
    ]

    variants_info = [
        (
            duwu,
            "1. 还原「独舞」版  |  final/KRISS_Vector_Duwu.png",
            f"包围盒 {metrics['duwu']['bbox'][2]}×{metrics['duwu']['bbox'][3]} px  ·  8 处真透明镂空窗  ·  蝴蝶标+双 SL-8120 / 指槽起伏镂空前握把 / 平整哑光弹匣",
            (114, 186, 255),
        ),
        (
            desert,
            "2. 沙漠迷彩配件版  |  final/KRISS_Vector_DesertCamo.png",
            f"包围盒 {metrics['desert_camo']['bbox'][2]}×{metrics['desert_camo']['bbox'][3]} px  ·  3 处真透明镂空窗  ·  圆润平滑圆柱消音器 / 平整哑光弹匣 / MK1 套筒前延护木",
            (236, 204, 148),
        ),
    ]

    for col_idx, (sp, sp_title, sp_sub, acc_c) in enumerate(variants_info):
        x_base = 28 + col_idx * 842
        draw.text((x_base + 4, 112), sp_title, fill=acc_c, font=f_sec)
        draw.text((x_base + 4, 136), sp_sub, fill=(158, 168, 186), font=f_sm)

        for row_idx, (bg_name, bg_kind, bg_rgb, txt_c) in enumerate(bgs):
            y_base = 164 + row_idx * 238
            pw, ph = 822, 226
            if bg_kind == "dirt":
                patch = make_dirt_patch(pw, ph, seed=100 + col_idx * 7)
                board.paste(patch, (x_base, y_base))
            elif bg_kind == "checker":
                patch = make_checker_patch(pw, ph, cell=12)
                board.paste(patch, (x_base, y_base))
            else:
                draw.rounded_rectangle([x_base, y_base, x_base + pw, y_base + ph], radius=8, fill=bg_rgb)
            draw.rounded_rectangle([x_base, y_base, x_base + pw, y_base + ph], radius=8, outline=(64, 71, 86), width=1)
            draw.text((x_base + 14, y_base + 7), bg_name, fill=txt_c, font=f_sm)

            crop = sp.crop((0, 154, 512, 354))
            alpha_paste(board, crop, (x_base + 18, y_base + 24))

            draw.line([(x_base + 548, y_base + 28), (x_base + 548, y_base + ph - 16)], fill=(96, 102, 114), width=1)
            s128 = sp.resize((128, 128), Image.Resampling.LANCZOS)
            s64 = sp.resize((64, 64), Image.Resampling.LANCZOS)
            alpha_paste(board, s128, (x_base + 568, y_base + 50))
            alpha_paste(board, s64, (x_base + 726, y_base + 82))
            draw.text((x_base + 610, y_base + 194), "128px", fill=txt_c, font=f_sm)
            draw.text((x_base + 742, y_base + 194), "64px", fill=txt_c, font=f_sm)

        cy = 1126
        draw.text((x_base + 4, cy), "局部结构像素直放特写 (Nearest-Neighbor 无插值放大):", fill=(205, 214, 230), font=f_lbl)
        if col_idx == 0:
            crops_spec = [
                ("枪托蝴蝶+SL-8120 & QD环 (3×)", (34, 188, 122, 260), 3),
                ("起伏镂空前握把 & 机匣 (3×)", (196, 214, 306, 294), 3),
                ("方柱护罩 SL-8120 & 蓝口 (2×)", (360, 196, 492, 246), 2),
            ]
        else:
            crops_spec = [
                ("DS150 三角枪托 & 调节柄 (3×)", (20, 184, 152, 262), 3),
                ("平整哑光弹匣 & 迷彩机匣 (2×)", (176, 216, 272, 350), 2),
                ("圆润平滑圆柱消音器 & 握把 (2×)", (282, 182, 492, 304), 2),
            ]

        cx_cur = x_base
        for label_txt, box, z in crops_spec:
            sub = sp.crop(box)
            zoomed = sub.resize((sub.width * z, sub.height * z), Image.Resampling.NEAREST)
            ox = max(0, (zoomed.width - 264) // 2)
            oy = max(0, (zoomed.height - 236) // 2)
            zoomed = zoomed.crop((ox, oy, min(zoomed.width, ox + 264), min(zoomed.height, oy + 236)))
            tile = Image.new("RGBA", (264, 236), (33, 37, 45, 255))
            alpha_paste(tile, zoomed, ((264 - zoomed.width) // 2, (236 - zoomed.height) // 2))
            board.paste(tile.convert("RGB"), (cx_cur, cy + 24))
            draw.rectangle([cx_cur, cy + 24, cx_cur + 264, cy + 260], outline=(72, 80, 96), width=1)
            draw.text((cx_cur + 6, cy + 266), label_txt, fill=(168, 178, 196), font=f_sm)
            cx_cur += 279

    ling_p = Path(r"G:\dev\starcct\Textures\Things\Item\Equipment\WeaponRanged\LingxingBR.png")
    cslr_p = Path(r"G:\dev\starcct\Textures\Things\Item\Equipment\WeaponRanged\CSLR4.png")
    ay = 1436
    dirt_bar = make_dirt_patch(W - 56, 244, seed=777)
    board.paste(dirt_bar, (28, ay))
    draw.rectangle([28, ay, W - 28, ay + 244], outline=(96, 88, 74), width=2)
    draw.text(
        (46, ay + 10),
        "starcct 军械库同框风格与体型协调性检验 (RimWorld 泥地 + 游戏内手持比例预览): LingxingBR | Vector 独舞 | Vector 沙漠迷彩 | CSLR4",
        fill=(246, 240, 226),
        font=f_sec,
    )
    lineup = []
    if ling_p.exists():
        lineup.append(("LingxingBR (模组现役步枪 · drawSize 1.00)", Image.open(ling_p).convert("RGBA"), 96))
    lineup.append(("KRISS Vector · 独舞 (建议 drawSize ~0.96)", duwu, 92))
    lineup.append(("KRISS Vector · 沙漠迷彩 (建议 drawSize ~0.96)", desert, 92))
    if cslr_p.exists():
        lineup.append(("CSLR4 (模组现役狙击枪 · drawSize 1.42)", Image.open(cslr_p).convert("RGBA"), 134))

    step_x = (W - 88) // max(1, len(lineup))
    for idx, (lname, lim, held_px) in enumerate(lineup):
        lx = 44 + idx * step_x
        small_disp = lim.resize((252, 252), Image.Resampling.LANCZOS).crop((0, 62, 252, 194))
        alpha_paste(board, small_disp, (lx, ay + 40))
        held = lim.resize((held_px, held_px), Image.Resampling.LANCZOS)
        alpha_paste(board, held, (lx + 258, ay + 108 - held_px // 2))
        draw.text((lx + 6, ay + 208), f"{lname} [{held_px}px]", fill=(240, 234, 218), font=f_sm)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    board.save(out_path, format="PNG", compress_level=6)


def verify_determinism() -> dict:
    hashes = []
    for seed in ("137", "917"):
        with tempfile.TemporaryDirectory() as td:
            env = os.environ.copy()
            env["PYTHONHASHSEED"] = seed
            cmd = [sys.executable, "-B", str(Path(__file__).resolve()), "--textures-only", "--out-dir", td]
            subprocess.run(cmd, env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            h_duwu = sha256_file(Path(td) / "KRISS_Vector_Duwu.png")
            h_desert = sha256_file(Path(td) / "KRISS_Vector_DesertCamo.png")
            hashes.append({"seed": seed, "duwu_sha256": h_duwu, "desert_camo_sha256": h_desert})
    ok = (
        hashes[0]["duwu_sha256"] == hashes[1]["duwu_sha256"]
        and hashes[0]["desert_camo_sha256"] == hashes[1]["desert_camo_sha256"]
    )
    assert ok, f"Determinism check failed: {hashes}"
    return {"deterministic": ok, "runs": hashes}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=str, default=str(ROOT / "final"))
    ap.add_argument("--showcase-path", type=str, default=str(ROOT / "KRISS_Vector_Showcase.png"))
    ap.add_argument("--diff-board-path", type=str, default=str(ROOT / "v5_vs_v6_Focus_Comparison.png"))
    ap.add_argument("--textures-only", action="store_true")
    ap.add_argument("--skip-det", action="store_true")
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    duwu = render_vector_duwu()
    desert = render_vector_desert_camo()

    p_duwu = out_dir / "KRISS_Vector_Duwu.png"
    p_desert = out_dir / "KRISS_Vector_DesertCamo.png"
    duwu.save(p_duwu, format="PNG", optimize=False, compress_level=9)
    desert.save(p_desert, format="PNG", optimize=False, compress_level=9)

    m_duwu = audit_sprite(duwu, p_duwu)
    m_desert = audit_sprite(desert, p_desert)
    metrics = {"duwu": m_duwu, "desert_camo": m_desert}

    if args.textures_only:
        (out_dir / "texture_metrics.json").write_text(
            json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return

    if not args.skip_det:
        det = verify_determinism()
        assert det["runs"][0]["duwu_sha256"] == m_duwu["sha256"]
        assert det["runs"][0]["desert_camo_sha256"] == m_desert["sha256"]
        metrics["determinism"] = det

    (ROOT / "texture_metrics.json").write_text(
        json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    build_showcase_board(duwu, desert, metrics, Path(args.showcase_path))
    build_v5_vs_v6_focus_board(duwu, desert, Path(args.diff_board_path))
    print(json.dumps(metrics, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
