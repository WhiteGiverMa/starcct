#!/usr/bin/env python3
"""
Deterministic flat-plane procedural texture generator for StarCCT Tactical Command Mesh band nodes,
redesigned in restrained RimWorld vanilla / DMS large-clean-plane industrial aesthetic (matching
TacticalCommandBench & NewEnergyCharger):
  1. AyameICCT_TacticalBandNode (战术频带基站, 1x1 upright relay pylon, 3 bandwidth + anti-flare battery)
     - Textures/Things/Building/TacticalBandNode/TacticalBandNode.png (512x512, <drawSize>(1.85, 1.85)</drawSize>)
     - Textures/Things/Building/TacticalBandNode/TacticalBandNode_MenuIcon.png (256x256)
  2. AyameICCT_WallTacticalBandNode (壁挂战术频带节点, 1x1 wall-mounted relay box, 2 bandwidth + anti-flare battery)
     - Textures/Things/Building/WallTacticalBandNode/WallTacticalBandNode_{north,south,east,west}.png
       (256x256 @ 8x SSAA, <drawSize>(1.2, 1.2)</drawSize>, exact RimWorld 1.7 wall-hugging geometry)
     - Textures/Things/Building/WallTacticalBandNode/WallTacticalBandNode_MenuIcon.png (256x256)

Zero yellow-black zebra hazard stripes, zero multi-cell window grids, zero dual-color neon bars,
zero bolt/rivet dots, zero continuous gradients. Pure 2-3 level flat-shaded folded metal & matte
cool-white relay planes with strict BC7 clean alpha and two-pass SHA-256 determinism verification.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path("G:/dev/starcct")
DRAFT_DIR = REPO_ROOT / "Assets/draft/tactical_band_nodes"
OUT_FLOOR_DIR = REPO_ROOT / "Textures/Things/Building/TacticalBandNode"
OUT_WALL_DIR = REPO_ROOT / "Textures/Things/Building/WallTacticalBandNode"

HI_PX = 2048
CENTER_HI = (HI_PX - 1) * 0.5

# 1x1 Upright Floor Base Station (<size>(1,1)</size>, <drawSize>(1.85, 1.85)</drawSize>)
FLOOR_CANVAS = 512
FLOOR_SS = 4
FLOOR_DRAW_TILES = 1.85
FLOOR_TILE_PX = FLOOR_CANVAS / FLOOR_DRAW_TILES  # 276.7568 px per tile
FLOOR_ELEV_PX = 168.0  # Tall upright communications relay mast extending cleanly above north cell border

# 1x1 Wall-Mounted Band Node (<size>(1,1)</size>, <drawSize>(1.2, 1.2)</drawSize>)
WALL_CANVAS = 256
WALL_SS = 8
WALL_DRAW_TILES = 1.20
WALL_TILE_PX = WALL_CANVAS / WALL_DRAW_TILES  # 213.3333 px per tile
WALL_TILE_HI = WALL_TILE_PX * WALL_SS  # 1706.6667 hi-px per tile
WALL_OUTLINE_RADIUS_HI = 19  # 2.375 px on 256 canvas

WALL_DRAW_OFFSETS: dict[str, tuple[float, float]] = {
    "north": (0.00, 0.68),
    "south": (0.00, -0.44),
    "east": (0.44, 0.10),
    "west": (-0.44, 0.10),
}

# ---------------------------------------------------------------------------
# Unified Minimalist Flat-Plane Palette (shared with TacticalCommandBench)
# ---------------------------------------------------------------------------
C_SEAM_CHARCOAL = (25, 26, 28)  # #191A1C structural seam between independent assemblies

# Dark gunmetal base plinth & wall-mount backplate
C_BASE_TOP = (52, 53, 55)
C_BASE_BEVEL = (47, 48, 50)
C_BASE_WALL_LIT = (46, 47, 49)
C_BASE_WALL_FRONT = (42, 43, 45)
C_BASE_WALL_SHADE = (37, 38, 40)

# Deep military-grey anti-flare battery vault & RF collar/blade antenna
C_VAULT_TOP = (92, 93, 95)
C_VAULT_BEVEL_LIT = (84, 85, 87)
C_VAULT_BEVEL_FRONT = (78, 79, 81)
C_VAULT_BEVEL_SHADE = (72, 73, 75)
C_VAULT_WALL_LIT = (76, 77, 79)
C_VAULT_WALL_FRONT = (68, 69, 71)
C_VAULT_WALL_SHADE = (60, 61, 63)
C_VAULT_RECESS = (46, 47, 49)

# Matte cool-white / light grey-white communications relay body (matches Command Bench relay cabinet)
C_CAB_TOP = (214, 216, 219)
C_CAB_BEVEL_LIT = (202, 204, 207)
C_CAB_BEVEL_FRONT = (195, 197, 200)
C_CAB_BEVEL_SHADE = (185, 187, 190)
C_CAB_WALL_LIT = (188, 190, 193)
C_CAB_WALL_FRONT = (178, 180, 183)
C_CAB_WALL_SHADE = (165, 167, 170)
C_CAB_LOUVER = (140, 142, 145)
C_CAB_GROOVE = (154, 156, 159)

# Minimal dark-red status cell (matches Command Bench single indicator)
C_PWR_BEZEL = (52, 54, 57)
C_PWR_DARK_RED = (146, 48, 52)


# ---------------------------------------------------------------------------
# Flat-Plane 2.5D Primitives
# ---------------------------------------------------------------------------
def chamfer_rect_4(
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    c_sw: float,
    c_se: float,
    c_ne: float,
    c_nw: float,
) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    if c_sw > 1e-6:
        pts.extend([(x0, z0 + c_sw), (x0 + c_sw, z0)])
    else:
        pts.append((x0, z0))
    if c_se > 1e-6:
        pts.extend([(x1 - c_se, z0), (x1, z0 + c_se)])
    else:
        pts.append((x1, z0))
    if c_ne > 1e-6:
        pts.extend([(x1, z1 - c_ne), (x1 - c_ne, z1)])
    else:
        pts.append((x1, z1))
    if c_nw > 1e-6:
        pts.extend([(x0 + c_nw, z1), (x0, z1 - c_nw)])
    else:
        pts.append((x0, z1))
    return pts


def chamfer_rect(x0: float, z0: float, x1: float, z1: float, c: float) -> list[tuple[float, float]]:
    return chamfer_rect_4(x0, z0, x1, z1, c, c, c, c)


def rect_poly(x0: float, z0: float, x1: float, z1: float) -> list[tuple[float, float]]:
    return [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]


def inset_polygon_ccw(poly: Sequence[tuple[float, float]], inset: float) -> list[tuple[float, float]]:
    if inset <= 1e-6:
        return list(poly)
    n = len(poly)
    lines: list[tuple[float, float, float]] = []
    for i in range(n):
        x0, z0 = poly[i]
        x1, z1 = poly[(i + 1) % n]
        dx = x1 - x0
        dz = z1 - z0
        ln = math.hypot(dx, dz)
        nx_out = dz / ln
        nz_out = -dx / ln
        c_val = nx_out * x0 + nz_out * z0 - inset
        lines.append((nx_out, nz_out, c_val))

    out_pts: list[tuple[float, float]] = []
    for i in range(n):
        a1, b1, c1 = lines[(i - 1) % n]
        a2, b2, c2 = lines[i]
        det = a1 * b2 - a2 * b1
        if abs(det) < 1e-7:
            out_pts.append((poly[i][0] - a2 * inset, poly[i][1] - b2 * inset))
        else:
            ix = (c1 * b2 - c2 * b1) / det
            iz = (a1 * c2 - a2 * c1) / det
            out_pts.append((ix, iz))
    return out_pts


def floor_project(wx: float, wz: float, wy: float) -> tuple[int, int]:
    sx = CENTER_HI + wx * FLOOR_TILE_PX * FLOOR_SS
    sy = CENTER_HI - (wz * FLOOR_TILE_PX + wy * FLOOR_ELEV_PX) * FLOOR_SS
    return (int(round(sx)), int(round(sy)))


def pick_directional_color(
    nx: float,
    lit_col: tuple[int, int, int],
    front_col: tuple[int, int, int],
    shade_col: tuple[int, int, int],
) -> tuple[int, int, int]:
    if nx < -0.25:
        return lit_col
    if nx > 0.25:
        return shade_col
    return front_col


def apply_inner_assembly_seam(sub_layer: Image.Image, rad_hi: int) -> Image.Image:
    arr = np.array(sub_layer, dtype=np.uint8)
    alpha = arr[:, :, 3]
    if not np.any(alpha):
        return sub_layer

    rad = max(1, rad_hi)
    inv_a = 255 - alpha
    pad_inv = np.pad(inv_a, rad, mode="constant", constant_values=255)
    h, w = alpha.shape
    horiz = np.zeros_like(pad_inv)
    win = 2 * rad + 1
    for dx in range(win):
        horiz[:, rad : rad + w] = np.maximum(horiz[:, rad : rad + w], pad_inv[:, dx : dx + w])
    dil_ext = np.zeros_like(alpha)
    for dy in range(win):
        dil_ext = np.maximum(dil_ext, horiz[dy : dy + h, rad : rad + w])

    rim_mask = (alpha > 128) & (dil_ext > 128)
    arr[rim_mask, 0] = C_SEAM_CHARCOAL[0]
    arr[rim_mask, 1] = C_SEAM_CHARCOAL[1]
    arr[rim_mask, 2] = C_SEAM_CHARCOAL[2]
    return Image.fromarray(arr, mode="RGBA")


def draw_floor_block(
    target_hi: Image.Image,
    poly_outer: Sequence[tuple[float, float]],
    h0: float,
    h1: float,
    top_col: tuple[int, int, int],
    bevel_cols: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
    wall_cols: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
    bevel_inset: float = 0.014,
    bevel_drop: float = 0.030,
    wall_decals: Sequence[tuple[int, float, float, float, float, tuple[int, int, int]]] = (),
    top_decals: Sequence[tuple[Sequence[tuple[float, float]], tuple[int, int, int]]] = (),
    with_seam: bool = True,
    seam_px_512: float = 1.55,
) -> None:
    layer = Image.new("RGBA", (HI_PX, HI_PX), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    h_shoulder = max(h0, h1 - bevel_drop)
    poly_inner = inset_polygon_ccw(poly_outer, bevel_inset)
    n = len(poly_outer)

    vis_edges: list[tuple[float, int, tuple[float, float]]] = []
    for i in range(n):
        p0 = poly_outer[i]
        p1 = poly_outer[(i + 1) % n]
        dx = p1[0] - p0[0]
        dz = p1[1] - p0[1]
        ln = math.hypot(dx, dz)
        if ln < 1e-6:
            continue
        nx = dz / ln
        nz = -dx / ln
        if nz < -1e-4:
            mid_z = 0.5 * (p0[1] + p1[1])
            vis_edges.append((-mid_z, i, (nx, nz)))

    vis_edges.sort(key=lambda item: item[0])

    for _, edge_idx, (nx, _) in vis_edges:
        p0 = poly_outer[edge_idx]
        p1 = poly_outer[(edge_idx + 1) % n]
        w_col = pick_directional_color(nx, wall_cols[0], wall_cols[1], wall_cols[2])
        quad = [
            floor_project(p0[0], p0[1], h_shoulder),
            floor_project(p1[0], p1[1], h_shoulder),
            floor_project(p1[0], p1[1], h0),
            floor_project(p0[0], p0[1], h0),
        ]
        d.polygon(quad, fill=(*w_col, 255))

        for d_edge, u0, v0, u1, v1, d_col in wall_decals:
            if d_edge != edge_idx:
                continue
            ax0 = p0[0] + (p1[0] - p0[0]) * u0
            az0 = p0[1] + (p1[1] - p0[1]) * u0
            ax1 = p0[0] + (p1[0] - p0[0]) * u1
            az1 = p0[1] + (p1[1] - p0[1]) * u1
            ay0 = h0 + (h_shoulder - h0) * v0
            ay1 = h0 + (h_shoulder - h0) * v1
            d_quad = [
                floor_project(ax0, az0, ay1),
                floor_project(ax1, az1, ay1),
                floor_project(ax1, az1, ay0),
                floor_project(ax0, az0, ay0),
            ]
            d.polygon(d_quad, fill=(*d_col, 255))

    if bevel_drop > 1e-5 and bevel_inset > 1e-5:
        for _, edge_idx, (nx, _) in vis_edges:
            p0 = poly_outer[edge_idx]
            p1 = poly_outer[(edge_idx + 1) % n]
            q0 = poly_inner[edge_idx]
            q1 = poly_inner[(edge_idx + 1) % n]
            b_col = pick_directional_color(nx, bevel_cols[0], bevel_cols[1], bevel_cols[2])
            b_quad = [
                floor_project(q0[0], q0[1], h1),
                floor_project(q1[0], q1[1], h1),
                floor_project(p1[0], p1[1], h_shoulder),
                floor_project(p0[0], p0[1], h_shoulder),
            ]
            d.polygon(b_quad, fill=(*b_col, 255))

    roof_pts = [floor_project(wx, wz, h1) for (wx, wz) in poly_inner]
    d.polygon(roof_pts, fill=(*top_col, 255))

    for d_poly, d_col in top_decals:
        d_pts = [floor_project(wx, wz, h1) for (wx, wz) in d_poly]
        d.polygon(d_pts, fill=(*d_col, 255))

    if with_seam:
        layer = apply_inner_assembly_seam(layer, int(round(seam_px_512 * FLOOR_SS)))
    target_hi.alpha_composite(layer)


def apply_black_outline_and_clean_alpha(
    hi_img: Image.Image,
    canvas_px: int,
    ss: int,
    radius_hi: int,
    alpha_cutoff: int = 24,
) -> Image.Image:
    arr_hi = np.array(hi_img, dtype=np.uint8)
    alpha_np = arr_hi[:, :, 3]

    pad_a = np.pad(alpha_np, radius_hi, mode="constant", constant_values=0)
    h, w = alpha_np.shape
    horiz = np.zeros_like(pad_a)
    win = 2 * radius_hi + 1
    for dx in range(win):
        horiz[:, radius_hi : radius_hi + w] = np.maximum(
            horiz[:, radius_hi : radius_hi + w], pad_a[:, dx : dx + w]
        )
    dil_np = np.zeros_like(alpha_np)
    for dy in range(win):
        dil_np = np.maximum(dil_np, horiz[dy : dy + h, radius_hi : radius_hi + w])

    out_hi = np.zeros_like(arr_hi)
    out_hi[:, :, 3] = dil_np

    fg_a = arr_hi[:, :, 3:4].astype(np.float32) / 255.0
    bg_a = out_hi[:, :, 3:4].astype(np.float32) / 255.0
    out_a = fg_a + bg_a * (1.0 - fg_a)
    safe_a = np.where(out_a > 1e-6, out_a, 1.0)
    out_rgb = (arr_hi[:, :, :3].astype(np.float32) * fg_a) / safe_a

    interior_mask = arr_hi[:, :, 3] > 220
    out_rgb_u8 = np.clip(np.round(out_rgb), 0, 255).astype(np.uint8)
    too_dark = interior_mask & (out_rgb_u8.max(axis=2) < 18)
    out_rgb_u8[too_dark] = (20, 22, 25)

    out_hi[:, :, :3] = out_rgb_u8
    out_hi[:, :, 3] = np.clip(np.round(out_a[:, :, 0] * 255.0), 0, 255).astype(np.uint8)

    hi_f = out_hi.astype(np.float32)
    a_f = hi_f[:, :, 3:4] / 255.0
    premult = np.concatenate([hi_f[:, :, :3] * a_f, hi_f[:, :, 3:4]], axis=2)
    premult_reshaped = premult.reshape(canvas_px, ss, canvas_px, ss, 4).mean(axis=(1, 3))

    final = np.zeros((canvas_px, canvas_px, 4), dtype=np.uint8)
    fin_a = np.clip(np.round(premult_reshaped[:, :, 3]), 0, 255).astype(np.uint8)
    fin_a = np.where(fin_a < alpha_cutoff, 0, fin_a).astype(np.uint8)
    opaque_mask = fin_a == 255
    semi_mask = (fin_a > 0) & (fin_a < 255)

    denom = np.where(premult_reshaped[:, :, 3:4] > 1e-3, premult_reshaped[:, :, 3:4] / 255.0, 1.0)
    unpremult_rgb = np.clip(np.round(premult_reshaped[:, :, :3] / denom), 0, 255).astype(np.uint8)

    final[opaque_mask, :3] = unpremult_rgb[opaque_mask]
    final[semi_mask, :3] = 0
    final[:, :, 3] = fin_a
    return Image.fromarray(final, mode="RGBA")


def make_menu_icon_from_hires(
    fg_hi_img: Image.Image,
    target_max_px: int = 222,
    outline_px_256: float = 2.6,
) -> Image.Image:
    arr = np.array(fg_hi_img, dtype=np.uint8)
    ys, xs = np.where(arr[:, :, 3] > 0)
    x0, x1 = int(xs.min()), int(xs.max())
    y0, y1 = int(ys.min()), int(ys.max())
    crop = fg_hi_img.crop((x0, y0, x1 + 1, y1 + 1))

    icon_sz = 256
    icon_ss = 8
    icon_hi = icon_sz * icon_ss
    rad_hi = max(1, int(round(outline_px_256 * icon_ss)))
    inner_target_hi = max(64, int(round(target_max_px * icon_ss - 2 * rad_hi)))

    cw, ch = crop.size
    scale = inner_target_hi / max(cw, ch)
    nw = max(1, int(round(cw * scale)))
    nh = max(1, int(round(ch * scale)))

    crop_resized = crop.resize((nw, nh), Image.Resampling.NEAREST)
    hi_canvas = Image.new("RGBA", (icon_hi, icon_hi), (0, 0, 0, 0))
    hi_canvas.paste(crop_resized, ((icon_hi - nw) // 2, (icon_hi - nh) // 2))
    return apply_black_outline_and_clean_alpha(
        hi_canvas,
        canvas_px=icon_sz,
        ss=icon_ss,
        radius_hi=rad_hi,
        alpha_cutoff=22,
    )


# ===========================================================================
# PART 1: 1x1 Floor Tactical Band Node — AyameICCT_TacticalBandNode (512x512)
# ===========================================================================
def build_floor_tactical_band_node() -> tuple[Image.Image, Image.Image]:
    """
    Minimalist upright communications relay pylon matching TacticalCommandBench's cool-white
    relay cabinet & NewEnergyCharger's clean folded-plane language:
      1) h=0..0.095: Single-layer chamfered dark gunmetal ground plinth anchored inside 1x1 cell
      2) h=0.095..0.385: Deep military-grey anti-flare Faraday battery lower base block
      3) h=0.385..0.960: Upright matte cool-white relay tower mast (3 calm louvers + 1 dark-red power cell)
      4) h=0.960..1.045: Tonal cool-white stepped top cap + 1 compact vertical gunmetal blade antenna (h..1.19)
    """
    hi = Image.new("RGBA", (HI_PX, HI_PX), (0, 0, 0, 0))

    # 1. Ground plinth strictly centered in 1x1 cell (chamfer_rect_4 edge 1 = South wall)
    draw_floor_block(
        hi,
        chamfer_rect(-0.365, -0.345, 0.365, 0.325, 0.052),
        h0=0.000,
        h1=0.095,
        top_col=C_BASE_TOP,
        bevel_cols=(C_BASE_BEVEL, C_BASE_BEVEL, C_BASE_WALL_FRONT),
        wall_cols=(C_BASE_WALL_LIT, C_BASE_WALL_FRONT, C_BASE_WALL_SHADE),
        bevel_inset=0.012,
        bevel_drop=0.022,
        with_seam=False,
    )

    # 2. Lower anti-flare Faraday battery vault (edge 1 = South front wall)
    draw_floor_block(
        hi,
        chamfer_rect(-0.295, -0.275, 0.295, 0.255, 0.045),
        h0=0.095,
        h1=0.385,
        top_col=C_VAULT_TOP,
        bevel_cols=(C_VAULT_BEVEL_LIT, C_VAULT_BEVEL_FRONT, C_VAULT_BEVEL_SHADE),
        wall_cols=(C_VAULT_WALL_LIT, C_VAULT_WALL_FRONT, C_VAULT_WALL_SHADE),
        bevel_inset=0.016,
        bevel_drop=0.032,
        wall_decals=[
            # Clean recessed horizontal battery vent slot on front face
            (1, 0.20, 0.28, 0.80, 0.56, C_VAULT_RECESS),
        ],
        seam_px_512=1.60,
    )

    # 3. Upright matte cool-white communications relay mast (edge 1 = South front wall)
    draw_floor_block(
        hi,
        chamfer_rect(-0.238, -0.215, 0.238, 0.205, 0.038),
        h0=0.385,
        h1=0.960,
        top_col=C_CAB_TOP,
        bevel_cols=(C_CAB_BEVEL_LIT, C_CAB_BEVEL_FRONT, C_CAB_BEVEL_SHADE),
        wall_cols=(C_CAB_WALL_LIT, C_CAB_WALL_FRONT, C_CAB_WALL_SHADE),
        bevel_inset=0.016,
        bevel_drop=0.034,
        wall_decals=[
            # Subtle lower panel seam groove
            (1, 0.14, 0.14, 0.54, 0.19, C_CAB_GROOVE),
            # 3 calm same-family cool-grey narrow louver slots on upper-left of front panel
            (1, 0.14, 0.56, 0.52, 0.62, C_CAB_LOUVER),
            (1, 0.14, 0.68, 0.52, 0.74, C_CAB_LOUVER),
            (1, 0.14, 0.80, 0.52, 0.86, C_CAB_LOUVER),
            # 1 minimal dark-red status cell on lower-right (identical to Command Bench relay cabinet)
            (1, 0.68, 0.22, 0.85, 0.42, C_PWR_BEZEL),
            (1, 0.71, 0.255, 0.82, 0.385, C_PWR_DARK_RED),
        ],
        seam_px_512=1.60,
    )

    # 4. Stepped tonal cool-white transceiver crown cap
    draw_floor_block(
        hi,
        chamfer_rect(-0.175, -0.145, 0.175, 0.145, 0.030),
        h0=0.960,
        h1=1.040,
        top_col=(222, 224, 227),
        bevel_cols=(C_CAB_TOP, C_CAB_BEVEL_LIT, C_CAB_BEVEL_FRONT),
        wall_cols=(C_CAB_BEVEL_FRONT, C_CAB_WALL_LIT, C_CAB_WALL_FRONT),
        bevel_inset=0.012,
        bevel_drop=0.022,
        top_decals=[
            (rect_poly(-0.04, -0.08, 0.11, -0.04), C_CAB_LOUVER),
            (rect_poly(-0.04, 0.00, 0.11, 0.04), C_CAB_LOUVER),
        ],
        seam_px_512=1.35,
    )

    # 5. Single clean upright flat-blade relay antenna at rear-left of crown
    draw_floor_block(
        hi,
        chamfer_rect(-0.135, 0.015, -0.055, 0.105, 0.014),
        h0=1.040,
        h1=1.200,
        top_col=C_VAULT_TOP,
        bevel_cols=(C_VAULT_BEVEL_LIT, C_VAULT_BEVEL_FRONT, C_VAULT_BEVEL_SHADE),
        wall_cols=(C_VAULT_WALL_LIT, C_VAULT_WALL_FRONT, C_VAULT_WALL_SHADE),
        bevel_inset=0.008,
        bevel_drop=0.016,
        seam_px_512=1.35,
    )

    rad_hi = int(round(4.0 * FLOOR_SS))
    main_sprite = apply_black_outline_and_clean_alpha(
        hi, canvas_px=FLOOR_CANVAS, ss=FLOOR_SS, radius_hi=rad_hi, alpha_cutoff=24
    )
    menu_icon = make_menu_icon_from_hires(hi, target_max_px=222, outline_px_256=2.6)
    return main_sprite, menu_icon


# ===========================================================================
# PART 2: 1x1 Wall-Mounted Band Node — AyameICCT_WallTacticalBandNode (256x256)
# ===========================================================================
def wall_pt(lx: float, lz: float) -> tuple[int, int]:
    c = (HI_PX - 1) * 0.5
    return (int(round(c + lx * WALL_TILE_HI)), int(round(c - lz * WALL_TILE_HI)))


def wall_poly(pts_lx_lz: Sequence[tuple[float, float]]) -> list[tuple[int, int]]:
    return [wall_pt(lx, lz) for (lx, lz) in pts_lx_lz]


def add_wall_subassembly(
    target_hi: Image.Image,
    draw_fn,
    seam_px_256: float = 1.25,
) -> None:
    sub = Image.new("RGBA", (HI_PX, HI_PX), (0, 0, 0, 0))
    d = ImageDraw.Draw(sub)
    draw_fn(d)
    if seam_px_256 > 0:
        sub = apply_inner_assembly_seam(sub, int(round(seam_px_256 * WALL_SS)))
    target_hi.alpha_composite(sub)


def build_wall_north_hires() -> Image.Image:
    """
    North view (XML drawOffsetNorth = (0, 0, +0.68)):
    Mounted on south-facing vertical skin of North wall (world z in [+0.48, +1.02]).
    Minimalist cool-white wall relay box + dark-grey battery under-tray + 1 short upright blade antenna.
    """
    hi = Image.new("RGBA", (HI_PX, HI_PX), (0, 0, 0, 0))

    # 1. Rear wall-mount gunmetal backplate rail & top-left short vertical blade antenna
    def _backplate(d: ImageDraw.ImageDraw):
        d.polygon(wall_poly(chamfer_rect(-0.270, 0.125, 0.270, 0.172, 0.018)), fill=(*C_BASE_TOP, 255))
        d.polygon(wall_poly(rect_poly(-0.270, 0.125, 0.270, 0.145)), fill=(*C_BASE_WALL_FRONT, 255))

    def _antenna(d: ImageDraw.ImageDraw):
        d.polygon(wall_poly(chamfer_rect(-0.215, 0.155, -0.155, 0.242, 0.012)), fill=(*C_VAULT_WALL_FRONT, 255))
        d.polygon(wall_poly(rect_poly(-0.215, 0.155, -0.192, 0.240)), fill=(*C_VAULT_TOP, 255))

    # 2. Under-slung anti-flare battery tray (lz in [-0.170, -0.088])
    def _battery_tray(d: ImageDraw.ImageDraw):
        d.polygon(wall_poly(chamfer_rect(-0.245, -0.168, 0.245, -0.082, 0.022)), fill=(*C_VAULT_WALL_FRONT, 255))
        d.polygon(wall_poly(rect_poly(-0.235, -0.104, 0.235, -0.082)), fill=(*C_VAULT_TOP, 255))
        d.polygon(wall_poly(rect_poly(-0.155, -0.146, 0.155, -0.122)), fill=(*C_VAULT_RECESS, 255))

    # 3. Main minimalist matte cool-white relay enclosure (lz in [-0.095, +0.145])
    def _main_box(d: ImageDraw.ImageDraw):
        # Outer bevelled box
        d.polygon(wall_poly(chamfer_rect(-0.268, -0.094, 0.268, 0.142, 0.028)), fill=(*C_CAB_WALL_FRONT, 255))
        # Top oblique roof strip (top-left lit)
        d.polygon(wall_poly(chamfer_rect(-0.256, 0.092, 0.256, 0.136, 0.016)), fill=(*C_CAB_TOP, 255))
        # Left lit bevel & right shaded bevel
        d.polygon(wall_poly(rect_poly(-0.262, -0.078, -0.238, 0.092)), fill=(*C_CAB_BEVEL_LIT, 255))
        d.polygon(wall_poly(rect_poly(0.238, -0.078, 0.262, 0.092)), fill=(*C_CAB_WALL_SHADE, 255))
        # 3 calm cool-grey horizontal louvers on left
        for lz0 in (0.042, 0.002, -0.038):
            d.polygon(wall_poly(rect_poly(-0.195, lz0, -0.015, lz0 + 0.020)), fill=(*C_CAB_LOUVER, 255))
        # Subtle inspection seam on lower right
        d.polygon(wall_poly(rect_poly(0.055, -0.056, 0.195, -0.042)), fill=(*C_CAB_GROOVE, 255))
        # Single minimal dark-red power indicator cell on right
        d.polygon(wall_poly(rect_poly(0.118, 0.002, 0.192, 0.062)), fill=(*C_PWR_BEZEL, 255))
        d.polygon(wall_poly(rect_poly(0.132, 0.014, 0.178, 0.050)), fill=(*C_PWR_DARK_RED, 255))

    add_wall_subassembly(hi, _antenna, seam_px_256=1.15)
    add_wall_subassembly(hi, _backplate, seam_px_256=1.20)
    add_wall_subassembly(hi, _battery_tray, seam_px_256=1.25)
    add_wall_subassembly(hi, _main_box, seam_px_256=1.30)
    return hi


def build_wall_south_hires() -> Image.Image:
    """
    South view (XML drawOffsetSouth = (0, 0, -0.44)):
    Hugs indoor north lip of South wall at world z_min == -0.500 (lz_min == -0.0492 before 19 hi-px outline).
    Clean top-down thin relay lip: dark gunmetal wall spine + matte cool-white housing top + 3 calm louvers + 1 red mark.
    """
    hi = Image.new("RGBA", (HI_PX, HI_PX), (0, 0, 0, 0))
    z_wall_flush = -0.0492

    # 1. Cool-white slim housing body protruding slightly into room (lz in [-0.020, +0.082])
    def _housing(d: ImageDraw.ImageDraw):
        d.polygon(wall_poly(chamfer_rect(-0.268, -0.022, 0.268, 0.082, 0.022)), fill=(*C_CAB_TOP, 255))
        # North edge thin front bevel
        d.polygon(wall_poly(rect_poly(-0.252, 0.062, 0.252, 0.080)), fill=(*C_CAB_WALL_LIT, 255))
        # 3 calm louvers on left
        for lx0 in (-0.195, -0.125, -0.055):
            d.polygon(wall_poly(rect_poly(lx0, 0.004, lx0 + 0.046, 0.048)), fill=(*C_CAB_LOUVER, 255))
        # 1 minimal dark-red status mark on right
        d.polygon(wall_poly(rect_poly(0.128, 0.008, 0.192, 0.044)), fill=(*C_PWR_BEZEL, 255))
        d.polygon(wall_poly(rect_poly(0.138, 0.015, 0.182, 0.037)), fill=(*C_PWR_DARK_RED, 255))

    # 2. Dead-straight south wall-clamping gunmetal spine at z_wall_flush = -0.0492
    def _spine(d: ImageDraw.ImageDraw):
        spine_poly = [
            (-0.286, z_wall_flush),
            (0.286, z_wall_flush),
            (0.286, -0.016),
            (-0.286, -0.016),
        ]
        d.polygon(wall_poly(spine_poly), fill=(*C_BASE_TOP, 255))
        d.polygon(wall_poly(rect_poly(-0.180, z_wall_flush + 0.006, 0.180, -0.022)), fill=(*C_BASE_WALL_SHADE, 255))

    add_wall_subassembly(hi, _housing, seam_px_256=1.25)
    add_wall_subassembly(hi, _spine, seam_px_256=1.20)
    return hi


def build_wall_side_hires(side: str) -> Image.Image:
    """
    East & West side-oblique 2.5D views:
      - East (drawOffsetEast = (+0.44, 0, +0.10)): right flange flush at world x_max == +0.500 (u_wall_flush = 0.0492).
      - West (drawOffsetWest = (-0.44, 0, +0.10)): left flange flush at world x_min == -0.500.
    Preserves unified top-left lighting across both sides.
    """
    assert side in ("east", "west")
    s = 1.0 if side == "east" else -1.0
    hi = Image.new("RGBA", (HI_PX, HI_PX), (0, 0, 0, 0))
    u_wall_flush = 0.0492

    def s_rect(u0: float, z0: float, u1: float, z1: float) -> list[tuple[int, int]]:
        xa, xb = min(s * u0, s * u1), max(s * u0, s * u1)
        return wall_poly(rect_poly(xa, z0, xb, z1))

    def s_chamfer(u0: float, z0: float, u1: float, z1: float, c: float) -> list[tuple[int, int]]:
        xa, xb = min(s * u0, s * u1), max(s * u0, s * u1)
        return wall_poly(chamfer_rect(xa, z0, xb, z1, c))

    # 1. Short upright blade antenna at top
    def _antenna(d: ImageDraw.ImageDraw):
        d.polygon(s_chamfer(-0.048, 0.165, -0.008, 0.246, 0.008), fill=(*C_VAULT_WALL_FRONT, 255))

    # 2. Under-slung anti-flare battery base block
    def _battery(d: ImageDraw.ImageDraw):
        d.polygon(s_chamfer(-0.072, -0.220, 0.022, -0.135, 0.014), fill=(*C_VAULT_WALL_FRONT, 255))
        d.polygon(s_rect(-0.056, -0.198, 0.006, -0.165), fill=(*C_VAULT_RECESS, 255))

    # 3. Slim matte cool-white side-profile relay enclosure
    def _body(d: ImageDraw.ImageDraw):
        body_col = C_CAB_WALL_LIT if side == "east" else C_CAB_WALL_FRONT
        d.polygon(s_chamfer(-0.084, -0.142, 0.022, 0.174, 0.018), fill=(*body_col, 255))
        # Top lit cap strip
        d.polygon(s_rect(-0.076, 0.136, 0.018, 0.170), fill=(*C_CAB_TOP, 255))
        # South-facing bottom bezel edge
        d.polygon(s_rect(-0.076, -0.138, 0.018, -0.106), fill=(*C_CAB_WALL_SHADE, 255))
        # 3 calm side louvers
        for lz0 in (0.072, 0.032, -0.008):
            d.polygon(s_rect(-0.064, lz0, -0.008, lz0 + 0.018), fill=(*C_CAB_LOUVER, 255))
        # 1 minimal dark-red status dot
        d.polygon(s_rect(-0.058, -0.076, -0.014, -0.038), fill=(*C_PWR_BEZEL, 255))
        d.polygon(s_rect(-0.050, -0.069, -0.022, -0.045), fill=(*C_PWR_DARK_RED, 255))

    # 4. Dead-straight wall-clamping flange at u_wall_flush = 0.0492
    def _flange(d: ImageDraw.ImageDraw):
        d.polygon(s_rect(0.016, -0.226, u_wall_flush, 0.180), fill=(*C_BASE_TOP, 255))
        d.polygon(s_rect(0.024, -0.160, u_wall_flush - 0.005, 0.120), fill=(*C_BASE_WALL_SHADE, 255))

    add_wall_subassembly(hi, _antenna, seam_px_256=1.10)
    add_wall_subassembly(hi, _battery, seam_px_256=1.20)
    add_wall_subassembly(hi, _body, seam_px_256=1.25)
    add_wall_subassembly(hi, _flange, seam_px_256=1.15)
    return hi


def build_wall_tactical_band_nodes() -> tuple[dict[str, Image.Image], Image.Image]:
    hi_map = {
        "north": build_wall_north_hires(),
        "south": build_wall_south_hires(),
        "east": build_wall_side_hires("east"),
        "west": build_wall_side_hires("west"),
    }
    sprites: dict[str, Image.Image] = {}
    for rot, hi in hi_map.items():
        sprites[rot] = apply_black_outline_and_clean_alpha(
            hi,
            canvas_px=WALL_CANVAS,
            ss=WALL_SS,
            radius_hi=WALL_OUTLINE_RADIUS_HI,
            alpha_cutoff=22,
        )
    menu_icon = make_menu_icon_from_hires(hi_map["north"], target_max_px=222, outline_px_256=2.6)
    return sprites, menu_icon


# ===========================================================================
# Verification & QA Sheet
# ===========================================================================
def analyze_sprite_metrics(
    img: Image.Image,
    name: str,
    draw_tiles: float | None = None,
    draw_offset: tuple[float, float] | None = None,
) -> dict:
    arr = np.array(img, dtype=np.uint8)
    alpha = arr[:, :, 3]
    rgb = arr[:, :, :3]

    top_edge_max = int(alpha[0, :].max())
    bot_edge_max = int(alpha[-1, :].max())
    left_edge_max = int(alpha[:, 0].max())
    right_edge_max = int(alpha[:, -1].max())
    border_max = max(top_edge_max, bot_edge_max, left_edge_max, right_edge_max)

    trans_nonzero = int(np.sum((alpha == 0) & (rgb.max(axis=2) > 0)))
    semi_nonblack = int(np.sum((alpha > 0) & (alpha < 255) & (rgb.max(axis=2) > 0)))

    assert border_max == 0, f"{name}: border_alpha_max={border_max} != 0"
    assert trans_nonzero == 0, f"{name}: transparent_rgb_nonzero={trans_nonzero} != 0"
    assert semi_nonblack == 0, f"{name}: semitransparent_nonblack={semi_nonblack} != 0"

    ys, xs = np.where(alpha > 0)
    px_min, px_max = int(xs.min()), int(xs.max())
    py_min, py_max = int(ys.min()), int(ys.max())
    w, h = img.size

    info: dict = {
        "size": [w, h],
        "bbox_px": [px_min, py_min, px_max, py_max],
        "span_px": [px_max - px_min + 1, py_max - py_min + 1],
        "coverage_pct": round(float(np.mean(alpha > 0) * 100.0), 2),
        "border_alpha_max": [top_edge_max, bot_edge_max, left_edge_max, right_edge_max],
        "transparent_rgb_nonzero": trans_nonzero,
        "semitransparent_nonblack": semi_nonblack,
    }

    if draw_tiles is not None and draw_offset is not None:
        ox, oz = draw_offset
        wx_min_edge = ox + (px_min / w - 0.5) * draw_tiles
        wx_max_edge = ox + ((px_max + 1) / w - 0.5) * draw_tiles
        wz_min_edge = oz + (0.5 - (py_max + 1) / h) * draw_tiles
        wz_max_edge = oz + (0.5 - py_min / h) * draw_tiles
        info["world_bounds_uv_edge"] = {
            "x": [round(wx_min_edge, 4), round(wx_max_edge, 4)],
            "z": [round(wz_min_edge, 4), round(wz_max_edge, 4)],
        }

    return info


def verify_wall_world_contracts(wall_metrics: dict[str, dict]) -> None:
    n_z = wall_metrics["WallTacticalBandNode_north.png"]["world_bounds_uv_edge"]["z"]
    assert n_z[0] >= 0.48 and n_z[1] <= 1.02, f"North z={n_z} outside [+0.48, +1.02]!"

    s_z = wall_metrics["WallTacticalBandNode_south.png"]["world_bounds_uv_edge"]["z"]
    assert abs(s_z[0] - (-0.50)) <= 0.008, f"South z_min={s_z[0]} not hugging -0.50!"

    e_x = wall_metrics["WallTacticalBandNode_east.png"]["world_bounds_uv_edge"]["x"]
    assert abs(e_x[1] - 0.50) <= 0.008, f"East x_max={e_x[1]} not flush with +0.50!"

    w_x = wall_metrics["WallTacticalBandNode_west.png"]["world_bounds_uv_edge"]["x"]
    assert abs(w_x[0] - (-0.50)) <= 0.008, f"West x_min={w_x[0]} not flush with -0.50!"


def load_font(size: int):
    for candidate in (
        "C:/Windows/Fonts/msyhbd.ttc",
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/segoeui.ttf",
    ):
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def build_qa_sheet(
    floor_sprite: Image.Image,
    floor_icon: Image.Image,
    wall_sprites: dict[str, Image.Image],
    wall_icon: Image.Image,
) -> Image.Image:
    W, H = 1960, 980
    board = Image.new("RGBA", (W, H), (24, 27, 32, 255))
    d = ImageDraw.Draw(board)
    f_h1 = load_font(23)
    f_s = load_font(14)

    d.text(
        (28, 18),
        "战术频带基站 & 壁挂战术频带节点 · 环世界原版 / DMS 极简大净面平涂风重置 & 1.7 墙体边界对齐 QA",
        fill=(238, 242, 248, 255),
        font=f_h1,
    )
    d.text(
        (28, 52),
        "1x1 立式频带基站 (512x512, drawSize 1.85, 越出北界齐肩高) + 四朝向壁挂频带节点 (256x256, drawSize 1.2) | 零斑马条零渐变 BC7 零白边",
        fill=(162, 172, 186, 255),
        font=f_s,
    )

    # Left panel: 1x1 Floor Base Station on 1x1 green footprint box
    fx0, fy0 = 28, 92
    d.rectangle([fx0, fy0, fx0 + 512, fy0 + 512], fill=(56, 59, 64, 255), outline=(86, 92, 102, 255))
    half_cell = int(round(FLOOR_TILE_PX * 0.5))
    d.rectangle(
        [fx0 + 256 - half_cell, fy0 + 256 - half_cell, fx0 + 256 + half_cell, fy0 + 256 + half_cell],
        outline=(118, 224, 152, 255),
        width=2,
    )
    board.alpha_composite(floor_sprite, (fx0, fy0))
    d.text((fx0 + 4, fy0 + 520), "TacticalBandNode.png (512x512 · 绿框=1x1 地格，drawSize 1.85)", fill=(220, 228, 238, 255), font=f_s)

    # Two 256x256 MenuIcons below
    for ix, (ic, lbl) in enumerate([
        (floor_icon, "TacticalBandNode_MenuIcon (256)"),
        (wall_icon, "WallTacticalBandNode_MenuIcon (256)"),
    ]):
        bx = fx0 + ix * 268
        by = 648
        d.rectangle([bx, by, bx + 256, by + 256], fill=(48, 52, 58, 255), outline=(92, 148, 198, 255))
        board.alpha_composite(ic, (bx, by))
        d.text((bx + 4, by + 264), lbl, fill=(210, 220, 232, 255), font=f_s)

    # Right 2x2 grid: 4 wall orientations rendered on authentic RimWorld 1.7 wall geometry (1 tile = 160 px)
    TILE = 160
    wall_cards = [
        ("north", "North (挂北墙南立面 · drawOffset z=+0.68)", 0, 0, (0, -1)),
        ("south", "South (挂南墙室内北沿 · drawOffset z=-0.44)", 1, 0, (0, 1)),
        ("east",  "East (挂东墙西内壁 · drawOffset=(+0.44,0,+0.10))", 0, 1, (1, 0)),
        ("west",  "West (挂西墙东内壁 · drawOffset=(-0.44,0,+0.10))", 1, 1, (-1, 0)),
    ]
    for rot, title, gc, gr, (wx, wz) in wall_cards:
        px = 584 + gc * 676
        py = 92 + gr * 432
        pw, ph = 384, 384
        panel = Image.new("RGBA", (pw, ph), (62, 60, 57, 255))
        pd = ImageDraw.Draw(panel)
        cx, cy = pw // 2, ph // 2
        # Room cell green border
        pd.rectangle([cx - TILE // 2, cy - TILE // 2, cx + TILE // 2, cy + TILE // 2], outline=(130, 226, 158, 255), width=2)
        # Adjacent wall block (RimWorld 1.7 wall: roof + 0.40 tile south face when north wall)
        if rot == "north":
            pd.rectangle([0, 0, pw, cy - TILE // 2], fill=(112, 114, 118, 255), outline=(28, 30, 34, 255), width=2)
            pd.rectangle([0, cy - TILE // 2 - int(0.40 * TILE), pw, cy - TILE // 2], fill=(154, 157, 162, 255), outline=(28, 30, 34, 255), width=2)
        elif rot == "south":
            pd.rectangle([0, cy + TILE // 2, pw, ph], fill=(112, 114, 118, 255), outline=(28, 30, 34, 255), width=2)
        elif rot == "east":
            pd.rectangle([cx + TILE // 2, 0, pw, ph], fill=(112, 114, 118, 255), outline=(28, 30, 34, 255), width=2)
        elif rot == "west":
            pd.rectangle([0, 0, cx - TILE // 2, ph], fill=(112, 114, 118, 255), outline=(28, 30, 34, 255), width=2)

        ox, oz = WALL_DRAW_OFFSETS[rot]
        sp_px = int(round(WALL_DRAW_TILES * TILE))
        sp_r = wall_sprites[rot].resize((sp_px, sp_px), Image.Resampling.LANCZOS)
        sx = int(round(cx + ox * TILE - sp_px / 2))
        sy = int(round(cy - oz * TILE - sp_px / 2))
        panel.alpha_composite(sp_r, (sx, sy))
        board.alpha_composite(panel, (px, py))
        d.text((px + 2, py + 392), title, fill=(220, 228, 238, 255), font=f_s)

        # Raw 256x256 view next to wall composite
        rx = px + 398
        ry = py + 64
        d.rectangle([rx, ry, rx + 256, ry + 256], fill=(46, 50, 56, 255), outline=(82, 88, 98, 255))
        board.alpha_composite(wall_sprites[rot], (rx, ry))
        d.text((rx + 4, ry + 264), f"Raw 256x256: _{rot}", fill=(175, 185, 198, 255), font=f_s)

    return board


def render_all() -> tuple[dict[str, Image.Image], dict[str, str]]:
    floor_sprite, floor_icon = build_floor_tactical_band_node()
    wall_sprites, wall_icon = build_wall_tactical_band_nodes()

    outputs: dict[str, tuple[Path, Image.Image]] = {
        "TacticalBandNode.png": (OUT_FLOOR_DIR / "TacticalBandNode.png", floor_sprite),
        "TacticalBandNode_MenuIcon.png": (OUT_FLOOR_DIR / "TacticalBandNode_MenuIcon.png", floor_icon),
        "WallTacticalBandNode_MenuIcon.png": (OUT_WALL_DIR / "WallTacticalBandNode_MenuIcon.png", wall_icon),
    }
    for rot, sp in wall_sprites.items():
        outputs[f"WallTacticalBandNode_{rot}.png"] = (OUT_WALL_DIR / f"WallTacticalBandNode_{rot}.png", sp)

    OUT_FLOOR_DIR.mkdir(parents=True, exist_ok=True)
    OUT_WALL_DIR.mkdir(parents=True, exist_ok=True)
    DRAFT_DIR.mkdir(parents=True, exist_ok=True)

    imgs: dict[str, Image.Image] = {}
    hashes: dict[str, str] = {}
    for name, (out_path, im) in outputs.items():
        im.save(out_path, format="PNG")
        imgs[name] = im
        hashes[name] = hashlib.sha256(out_path.read_bytes()).hexdigest()

    qa_sheet = build_qa_sheet(floor_sprite, floor_icon, wall_sprites, wall_icon)
    qa_sheet.save(DRAFT_DIR / "TacticalBandNodes_QA_Sheet.png", format="PNG")
    return imgs, hashes


def main() -> None:
    imgs_pass1, hashes_pass1 = render_all()
    _, hashes_pass2 = render_all()
    assert hashes_pass1 == hashes_pass2, "Non-deterministic output across two runs!"

    metrics: dict[str, dict] = {}
    wall_metrics: dict[str, dict] = {}
    for name, im in imgs_pass1.items():
        if name == "TacticalBandNode.png":
            m = analyze_sprite_metrics(im, name, FLOOR_DRAW_TILES, (0.0, 0.0))
        elif name.startswith("WallTacticalBandNode_") and not name.endswith("MenuIcon.png"):
            rot = name.removeprefix("WallTacticalBandNode_").removesuffix(".png")
            m = analyze_sprite_metrics(im, name, WALL_DRAW_TILES, WALL_DRAW_OFFSETS[rot])
            wall_metrics[name] = m
        else:
            m = analyze_sprite_metrics(im, name)
        m["sha256"] = hashes_pass1[name]
        metrics[name] = m

    verify_wall_world_contracts(wall_metrics)

    report = {
        "deterministic_two_pass_verified": True,
        "floor_draw_size": [FLOOR_DRAW_TILES, FLOOR_DRAW_TILES],
        "wall_draw_size": [WALL_DRAW_TILES, WALL_DRAW_TILES],
        "wall_draw_offsets": {k: list(v) for k, v in WALL_DRAW_OFFSETS.items()},
        "sprites": metrics,
    }
    (DRAFT_DIR / "texture_metrics.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
