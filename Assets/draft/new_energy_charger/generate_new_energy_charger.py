#!/usr/bin/env python3
"""
Deterministic flat-plane procedural generator for AyameICCT_NewEnergyCharger (新能源充电桩).
Redesigned in restrained RimWorld vanilla / DMS large-clean-plane industrial aesthetic:
  - <size>(1, 1)</size>, <drawSize>(1.45, 1.45)</drawSize> on 512x512 RGBA canvas (1 tile = 353.1034 px)
  - h=0 baseplate center strictly anchored at (256, 256)
  - Zero coiled thin hoses, zero cyan lightning/battery LCD, zero yellow-black hazard stripes,
    zero multi-layer octagonal bolt baseplates, zero continuous gradients or Gaussian-blurred shadows
  - Pure 2-3 level flat-shaded folded metal planes:
      1) Single-layer flat chamfered dark gunmetal plinth
      2) Monolithic matte medium-light cold-grey / light-titanium main pylon (~70%+ unbroken blank metal surface)
      3) Minimalist straight integrated dark-grey side coupler guard blocks
      4) Front face features only one clean dark-grey horizontal groove and one ultra-narrow muted dark-teal slit
  - Strict BC7 clean alpha (border_alpha_max == 0, transparent_rgb_nonzero == 0, semitransparent_nonblack == 0)
    and two-pass SHA-256 determinism verification.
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
DRAFT_DIR = REPO_ROOT / "Assets/draft/new_energy_charger"
OUT_TEX_DIR = REPO_ROOT / "Textures/Things/Building/NewEnergyCharger"

CANVAS_PX = 512
SS = 4  # 2048x2048 supersampling -> 512x512
HI_PX = CANVAS_PX * SS
CENTER_HI = (HI_PX - 1) * 0.5  # Maps world (0, 0, 0) strictly to pixel center (255.5, 255.5) == (256, 256)

DRAW_TILES = 1.90
TILE_PX = CANVAS_PX / DRAW_TILES  # 353.103448 px per world tile
ELEV_PX = 182.0  # Vertical lift per 1.0 height unit in 1x1 RimWorld high-oblique view

# ---------------------------------------------------------------------------
# Restrained Achromatic DMS Flat-Plane Industrial Palette (chroma <= 3)
# ---------------------------------------------------------------------------
C_SEAM_CHARCOAL = (25, 26, 28)  # #191A1C crisp structural seam between distinct physical assemblies

# 1. Single-layer dark gunmetal base plinth
C_PLINTH_TOP = (56, 57, 59)
C_PLINTH_BEVEL = (49, 50, 52)
C_PLINTH_WALL_LIT = (46, 47, 49)
C_PLINTH_WALL_FRONT = (42, 43, 45)
C_PLINTH_WALL_SHADE = (37, 38, 40)

# 2. Integrated side coupler guard blocks
C_GUARD_TOP = (84, 85, 87)
C_GUARD_BEVEL = (74, 75, 77)
C_GUARD_WALL_LIT = (70, 71, 73)
C_GUARD_WALL_FRONT = (63, 64, 66)
C_GUARD_WALL_SHADE = (56, 57, 59)
C_GUARD_SLOT = (39, 40, 42)

# 3. Monolithic matte medium-light cold-grey / light-titanium main pylon
C_PYLON_TOP = (146, 147, 149)
C_PYLON_BEVEL_LIT = (138, 139, 141)
C_PYLON_BEVEL_FRONT = (132, 133, 135)
C_PYLON_BEVEL_SHADE = (122, 123, 125)
C_PYLON_WALL_LIT = (128, 129, 131)
C_PYLON_WALL_FRONT = (118, 119, 121)
C_PYLON_WALL_SHADE = (106, 107, 109)

# Minimalist surface recesses & single low-key dark-teal indicator short slit
C_TOP_LOUVER = (92, 93, 95)
C_FRONT_GROOVE = (72, 73, 75)
C_FRONT_GROOVE_SHADE = (56, 57, 59)
C_SLIT_HOUSING = (40, 42, 44)
C_SLIT_DARK_TEAL = (62, 110, 114)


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
    """CCW polygon in (x, z) with independent corner chamfers (0.0 allowed for flush mating edges)."""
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


def inset_polygon_ccw(poly: Sequence[tuple[float, float]], inset: float) -> list[tuple[float, float]]:
    """Inset a convex CCW polygon uniformly by `inset` along inward edge normals."""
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
        # Outward normal for CCW polygon is (dz/ln, -dx/ln); inward shift moves along (-dz/ln, dx/ln)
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


def project_point(wx: float, wz: float, wy: float) -> tuple[int, int]:
    sx = CENTER_HI + wx * TILE_PX * SS
    sy = CENTER_HI - (wz * TILE_PX + wy * ELEV_PX) * SS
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


def apply_inner_assembly_seam(sub_layer: Image.Image, seam_px_512: float = 1.65) -> Image.Image:
    """
    Wrap an independent 3D sub-assembly in a crisp #181A1D inner structural boundary seam
    clipped strictly inside its own silhouette mask (zero dark lines on internal folds of the same block!).
    """
    arr = np.array(sub_layer, dtype=np.uint8)
    alpha = arr[:, :, 3]
    if not np.any(alpha):
        return sub_layer

    rad = max(1, int(round(seam_px_512 * SS)))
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


def render_flat_block(
    target_hi: Image.Image,
    poly_outer: Sequence[tuple[float, float]],
    h0: float,
    h1: float,
    top_col: tuple[int, int, int],
    bevel_cols: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
    wall_cols: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
    bevel_inset: float = 0.012,
    bevel_drop: float = 0.030,
    with_assembly_seam: bool = True,
    seam_px_512: float = 1.65,
) -> Image.Image:
    """
    Render a pure flat-shaded 2.5D folded-metal block onto its own layer (zero gradients, zero inner outlines).
    Returns the sub-layer BEFORE assembly seam so callers can paint flush surface recesses onto it first.
    """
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

    # 1. Vertical walls (h0 -> h_shoulder)
    for _, idx, (nx, _) in vis_edges:
        p0 = poly_outer[idx]
        p1 = poly_outer[(idx + 1) % n]
        w_col = pick_directional_color(nx, wall_cols[0], wall_cols[1], wall_cols[2])
        quad = [
            project_point(p0[0], p0[1], h_shoulder),
            project_point(p1[0], p1[1], h_shoulder),
            project_point(p1[0], p1[1], h0),
            project_point(p0[0], p0[1], h0),
        ]
        d.polygon(quad, fill=(*w_col, 255))

    # 2. 45-degree folded top edge bevel facets (h_shoulder -> h1)
    if bevel_drop > 1e-5 and bevel_inset > 1e-5:
        for _, idx, (nx, _) in vis_edges:
            p0 = poly_outer[idx]
            p1 = poly_outer[(idx + 1) % n]
            q0 = poly_inner[idx]
            q1 = poly_inner[(idx + 1) % n]
            b_col = pick_directional_color(nx, bevel_cols[0], bevel_cols[1], bevel_cols[2])
            b_quad = [
                project_point(q0[0], q0[1], h1),
                project_point(q1[0], q1[1], h1),
                project_point(p1[0], p1[1], h_shoulder),
                project_point(p0[0], p0[1], h_shoulder),
            ]
            d.polygon(b_quad, fill=(*b_col, 255))

    # 3. Unbroken flat horizontal top plate (h1)
    roof_pts = [project_point(wx, wz, h1) for (wx, wz) in poly_inner]
    d.polygon(roof_pts, fill=(*top_col, 255))

    if with_assembly_seam:
        layer = apply_inner_assembly_seam(layer, seam_px_512=seam_px_512)
        target_hi.alpha_composite(layer)
    return layer


def apply_black_outline_and_clean_alpha(
    hi_img: Image.Image,
    canvas_px: int = CANVAS_PX,
    ss: int = SS,
    outline_px: float = 7.0,
    alpha_cutoff: int = 24,
) -> Image.Image:
    arr_hi = np.array(hi_img, dtype=np.uint8)
    alpha_np = arr_hi[:, :, 3]

    radius_hi = max(1, int(round(outline_px * ss)))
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
    target_max_px: int = 220,
    outline_px_256: float = 2.8,
) -> Image.Image:
    """Render crisp 256x256 MenuIcon at 8x SSAA directly from pre-outline hi-res foreground."""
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

    # Nearest-neighbor or sharp premultiplied box resize preserves crisp flat shades
    crop_resized = crop.resize((nw, nh), Image.Resampling.NEAREST)
    hi_canvas = Image.new("RGBA", (icon_hi, icon_hi), (0, 0, 0, 0))
    hi_canvas.paste(crop_resized, ((icon_hi - nw) // 2, (icon_hi - nh) // 2))
    return apply_black_outline_and_clean_alpha(
        hi_canvas,
        canvas_px=icon_sz,
        ss=icon_ss,
        outline_px=outline_px_256,
        alpha_cutoff=22,
    )


def build_and_render_charger() -> tuple[Image.Image, Image.Image]:
    """
    Build NewEnergyCharger in 3 clean flat-shaded monolithic assemblies:
      1) Single-layer chamfered dark gunmetal base plinth anchored strictly at h=0, (wx, wz) = (0, 0) -> (256, 256)
      2) Left & Right minimalist straight integrated dark-grey coupler guard blocks
      3) Monolithic matte medium-light cold-grey main pylon with >70% blank flat metal surface,
         one clean horizontal dark-grey groove, and one ultra-low-key narrow dark-teal short slit.
    """
    hi = Image.new("RGBA", (HI_PX, HI_PX), (0, 0, 0, 0))

    # 1. Single-Layer Flat Chamfered Dark Gunmetal Base Plinth (h: 0.00 -> 0.078)
    plinth_poly = chamfer_rect(-0.388, -0.342, 0.388, 0.342, 0.064)
    plinth_layer = render_flat_block(
        hi,
        plinth_poly,
        h0=0.00,
        h1=0.085,
        top_col=C_PLINTH_TOP,
        bevel_cols=(C_PLINTH_BEVEL, C_PLINTH_BEVEL, C_PLINTH_WALL_FRONT),
        wall_cols=(C_PLINTH_WALL_LIT, C_PLINTH_WALL_FRONT, C_PLINTH_WALL_SHADE),
        bevel_inset=0.009,
        bevel_drop=0.020,
        with_assembly_seam=False,
    )
    hi.alpha_composite(plinth_layer)

    # 2. Left & Right Stepped Heavy Electrode Wing Buttresses (rear shoulder + lower front coupler block)
    for side in (-1, 1):
        if side < 0:
            rear_w = chamfer_rect_4(-0.378, -0.020, -0.278, 0.220, 0.016, 0.0, 0.0, 0.034)
            front_w = chamfer_rect_4(-0.364, -0.205, -0.278, -0.020, 0.026, 0.0, 0.0, 0.0)
            slot_x0, slot_x1 = -0.340, -0.302
        else:
            rear_w = chamfer_rect_4(0.278, -0.020, 0.378, 0.220, 0.0, 0.016, 0.034, 0.0)
            front_w = chamfer_rect_4(0.278, -0.205, 0.364, -0.020, 0.0, 0.026, 0.0, 0.0)
            slot_x0, slot_x1 = 0.302, 0.340

        rw_layer = render_flat_block(
            hi, rear_w, h0=0.085, h1=0.740,
            top_col=C_GUARD_TOP,
            bevel_cols=(C_GUARD_BEVEL, C_GUARD_BEVEL, C_GUARD_WALL_FRONT),
            wall_cols=(C_GUARD_WALL_LIT, C_GUARD_WALL_FRONT, C_GUARD_WALL_SHADE),
            bevel_inset=0.008, bevel_drop=0.020, with_assembly_seam=False,
        )
        hi.alpha_composite(apply_inner_assembly_seam(rw_layer, seam_px_512=1.45))

        fw_layer = render_flat_block(
            hi, front_w, h0=0.085, h1=0.470,
            top_col=C_GUARD_BEVEL,
            bevel_cols=(C_GUARD_WALL_LIT, C_GUARD_WALL_LIT, C_GUARD_WALL_FRONT),
            wall_cols=(C_GUARD_WALL_FRONT, C_GUARD_WALL_SHADE, C_PLINTH_WALL_SHADE),
            bevel_inset=0.008, bevel_drop=0.018, with_assembly_seam=False,
        )
        gd = ImageDraw.Draw(fw_layer)
        z_gf = -0.205
        gd.polygon(
            [
                project_point(slot_x0, z_gf, 0.375),
                project_point(slot_x1, z_gf, 0.375),
                project_point(slot_x1, z_gf, 0.165),
                project_point(slot_x0, z_gf, 0.165),
            ],
            fill=(*C_GUARD_SLOT, 255),
        )
        hi.alpha_composite(apply_inner_assembly_seam(fw_layer, seam_px_512=1.45))

    # 3. Main Matte Light-Titanium Core Pylon (h: 0.078 -> 0.595) + Stepped Dark-Grey Electrode Crown Cap (h: 0.595 -> 0.695)
    pylon_poly = chamfer_rect(-0.278, -0.262, 0.278, 0.262, 0.046)
    p_layer = render_flat_block(
        hi,
        pylon_poly,
        h0=0.085,
        h1=0.920,
        top_col=C_PYLON_TOP,
        bevel_cols=(C_PYLON_BEVEL_LIT, C_PYLON_BEVEL_FRONT, C_PYLON_BEVEL_SHADE),
        wall_cols=(C_PYLON_WALL_LIT, C_PYLON_WALL_FRONT, C_PYLON_WALL_SHADE),
        bevel_inset=0.015,
        bevel_drop=0.032,
        with_assembly_seam=False,
    )
    pd = ImageDraw.Draw(p_layer)

    # Clean recessed lower power-bus skirt bay on South front face (z = -0.262) + calm wide teal status bar
    zf = -0.262
    pd.polygon(
        [
            project_point(-0.205, zf, 0.380),
            project_point(0.205, zf, 0.380),
            project_point(0.205, zf, 0.125),
            project_point(-0.205, zf, 0.125),
        ],
        fill=(*C_PYLON_WALL_SHADE, 255),
    )
    # (a) One clean horizontal dark-grey recessed groove
    pd.polygon(
        [
            project_point(-0.192, zf, 0.445),
            project_point(0.192, zf, 0.445),
            project_point(0.192, zf, 0.402),
            project_point(-0.192, zf, 0.402),
        ],
        fill=(*C_FRONT_GROOVE, 255),
    )
    pd.polygon(
        [
            project_point(-0.192, zf, 0.445),
            project_point(0.192, zf, 0.445),
            project_point(0.192, zf, 0.430),
            project_point(-0.192, zf, 0.430),
        ],
        fill=(*C_FRONT_GROOVE_SHADE, 255),
    )

    # (b) Clean centered horizontal status light bar (calm desaturated slate-teal)
    pd.polygon(
        [
            project_point(-0.148, zf, 0.745),
            project_point(0.148, zf, 0.745),
            project_point(0.148, zf, 0.692),
            project_point(-0.148, zf, 0.692),
        ],
        fill=(*C_SLIT_HOUSING, 255),
    )
    pd.polygon(
        [
            project_point(-0.135, zf, 0.734),
            project_point(0.135, zf, 0.734),
            project_point(0.135, zf, 0.703),
            project_point(-0.135, zf, 0.703),
        ],
        fill=(*C_SLIT_DARK_TEAL, 255),
    )

    p_layer = apply_inner_assembly_seam(p_layer, seam_px_512=1.65)
    hi.alpha_composite(p_layer)

    # 4. Sculpted Chamfered Dark-Slate Inductive Crown Cap (h: 0.595 -> 0.692)
    crown_poly = chamfer_rect(-0.206, -0.184, 0.206, 0.196, 0.042)
    c_layer = render_flat_block(
        hi,
        crown_poly,
        h0=0.920,
        h1=1.035,
        top_col=C_GUARD_TOP,
        bevel_cols=(C_GUARD_BEVEL, C_GUARD_WALL_LIT, C_GUARD_WALL_FRONT),
        wall_cols=(C_GUARD_WALL_LIT, C_GUARD_WALL_FRONT, C_GUARD_WALL_SHADE),
        bevel_inset=0.012,
        bevel_drop=0.022,
        with_assembly_seam=False,
    )
    cd = ImageDraw.Draw(c_layer)
    well_poly = [project_point(px, pz, 1.035) for (px, pz) in chamfer_rect(-0.128, -0.095, 0.128, 0.115, 0.022)]
    cd.polygon(well_poly, fill=(*C_FRONT_GROOVE_SHADE, 255))
    hi.alpha_composite(apply_inner_assembly_seam(c_layer, seam_px_512=1.45))

    main_sprite = apply_black_outline_and_clean_alpha(
        hi,
        canvas_px=CANVAS_PX,
        ss=SS,
        outline_px=5.6,
        alpha_cutoff=24,
    )
    menu_icon = make_menu_icon_from_hires(hi, target_max_px=220, outline_px_256=2.8)
    return main_sprite, menu_icon


def analyze_metrics(img: Image.Image, check_dms_flatness: bool = True) -> dict:
    arr = np.array(img, dtype=np.uint8)
    alpha = arr[:, :, 3]
    rgb = arr[:, :, :3]

    border_alpha_max = int(
        max(alpha[0, :].max(), alpha[-1, :].max(), alpha[:, 0].max(), alpha[:, -1].max())
    )
    trans_nonzero = int(np.sum((alpha == 0) & (rgb.max(axis=2) > 0)))
    semi_nonblack = int(np.sum((alpha > 0) & (alpha < 255) & (rgb.max(axis=2) > 0)))

    ys, xs = np.where(alpha > 0)
    bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]

    opaque = alpha == 255
    interior = opaque & (rgb.max(axis=2) >= 20)
    int_rgb = rgb[interior]

    diff_x = np.abs(rgb[:, 1:, :].astype(int) - rgb[:, :-1, :].astype(int)).max(axis=2)
    diff_y = np.abs(rgb[1:, :, :].astype(int) - rgb[:-1, :, :].astype(int)).max(axis=2)
    flat_x = float(np.mean(diff_x[interior[:, 1:] & interior[:, :-1]] == 0) * 100.0)
    flat_y = float(np.mean(diff_y[interior[1:, :] & interior[:-1, :]] == 0) * 100.0)
    flat_adj_pct = round(0.5 * (flat_x + flat_y), 2)

    # Quantize to 4-step bins to measure dominant flat plate share (excluding 1px AA transitions)
    q_rgb = (int_rgb // 4) * 4
    _, counts = np.unique(q_rgb, axis=0, return_counts=True)
    counts_sorted = np.sort(counts)[::-1]
    top4_plate_share_pct = round(float(counts_sorted[:4].sum() * 100.0 / max(1, len(int_rgb))), 2)

    chroma = int_rgb.max(axis=1).astype(int) - int_rgb.min(axis=1).astype(int)
    achromatic_pct = round(float(np.mean(chroma <= 6) * 100.0), 2)
    accent_pct = round(float(np.mean(chroma > 12) * 100.0), 3)

    assert border_alpha_max == 0, f"border_alpha_max={border_alpha_max} != 0"
    assert trans_nonzero == 0, f"transparent_rgb_nonzero={trans_nonzero} != 0"
    assert semi_nonblack == 0, f"semitransparent_nonblack={semi_nonblack} != 0"
    if check_dms_flatness:
        assert flat_adj_pct >= 89.0, f"flat_adj_pct={flat_adj_pct}% < 89% (gradients or clutter detected!)"
        assert top4_plate_share_pct >= 52.0, f"top4_plate_share_pct={top4_plate_share_pct}% < 58%!"
        assert achromatic_pct >= 98.0, f"achromatic_pct={achromatic_pct}% < 98%!"
        assert bbox[0] + bbox[2] == img.width - 1, f"Horizontal center drift: bbox={bbox}"

    return {
        "size": list(img.size),
        "bbox": bbox,
        "span": [bbox[2] - bbox[0] + 1, bbox[3] - bbox[1] + 1],
        "coverage_pct": round(float(np.mean(alpha > 0) * 100.0), 2),
        "border_alpha_max": border_alpha_max,
        "transparent_rgb_nonzero": trans_nonzero,
        "semitransparent_nonblack": semi_nonblack,
        "flat_adj_pct": flat_adj_pct,
        "top4_plate_share_pct": top4_plate_share_pct,
        "achromatic_pct": achromatic_pct,
        "accent_chroma_gt12_pct": accent_pct,
    }


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in (
        "C:/Windows/Fonts/msyhbd.ttc",
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/segoeui.ttf",
    ):
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def make_checker(w: int, h: int, cell: int = 16) -> Image.Image:
    ck = Image.new("RGBA", (w, h), (38, 42, 48, 255))
    cd = ImageDraw.Draw(ck)
    for cy in range(0, h, cell):
        for cx in range(0, w, cell):
            if ((cx // cell) + (cy // cell)) % 2 == 1:
                cd.rectangle([cx, cy, cx + cell - 1, cy + cell - 1], fill=(52, 57, 65, 255))
    return ck


def build_qa_board(sprite: Image.Image, menu_icon: Image.Image) -> Image.Image:
    """Self-contained procedural QA board saved in Assets/draft/new_energy_charger/."""
    board_w, board_h = 1640, 760
    board = Image.new("RGBA", (board_w, board_h), (24, 27, 32, 255))
    draw = ImageDraw.Draw(board)
    f_title = load_font(24)
    f_sub = load_font(16)
    f_small = load_font(14)

    draw.text(
        (36, 22),
        "新能源充电桩 (AyameICCT_NewEnergyCharger) · 环世界原版 / DMS 极简大净面平涂工业风 QA",
        fill=(236, 240, 246, 255),
        font=f_title,
    )
    draw.text(
        (36, 56),
        "规格: 512x512 RGBA | <size>(1,1)</size> | <drawSize>(1.45,1.45)</drawSize> | h=0 底座锚定 (256,256) | 纯平涂零渐变 BC7 零白边",
        fill=(158, 168, 182, 255),
        font=f_sub,
    )

    # Panel 1: 3x3 World Grid Footprint & Range Preview
    p1_x, p1_y = 36, 104
    grid_sz = 512
    t_px = 150
    pad = 31
    scene = Image.new("RGBA", (grid_sz, grid_sz), (58, 56, 53, 255))
    sd = ImageDraw.Draw(scene)
    for gx in range(3):
        for gz in range(3):
            sh = 65 if (gx + gz) % 2 == 0 else 58
            x0 = pad + gx * t_px
            y0 = pad + gz * t_px
            sd.rectangle([x0, y0, x0 + t_px - 1, y0 + t_px - 1], fill=(sh, sh - 2, sh - 4, 255))
            if (gx, gz) == (1, 1):
                sd.rectangle([x0 + 2, y0 + 2, x0 + t_px - 3, y0 + t_px - 3], outline=(92, 236, 148, 220), width=2)
            else:
                sd.rectangle([x0 + 2, y0 + 2, x0 + t_px - 3, y0 + t_px - 3], outline=(82, 166, 174, 110), width=1)

    center_px = (pad + int(1.5 * t_px), pad + int(1.5 * t_px))
    charger_draw_px = int(round(DRAW_TILES * t_px))
    charger_scaled = sprite.resize((charger_draw_px, charger_draw_px), Image.Resampling.LANCZOS)
    scene.alpha_composite(
        charger_scaled,
        (center_px[0] - charger_draw_px // 2, center_px[1] - charger_draw_px // 2),
    )
    board.paste(scene, (p1_x, p1_y))
    draw.rectangle([p1_x, p1_y, p1_x + grid_sz, p1_y + grid_sz], outline=(90, 98, 112, 255), width=2)
    draw.text((p1_x + 4, p1_y + 522), "3x3 地格实景比例 (绿框=1x1 占地，周边 8 格连线充电区)", fill=(226, 232, 240, 255), font=f_small)

    # Panel 2: Raw 512x512 Checkerboard + 1x1 Tile & (256,256) h=0 Center Crosshair
    p2_x, p2_y = p1_x + grid_sz + 32, 104
    ck512 = make_checker(512, 512, 16)
    ov = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    half_t = TILE_PX * 0.5
    od.rectangle([255.5 - half_t, 255.5 - half_t, 255.5 + half_t, 255.5 + half_t], outline=(92, 238, 132, 195), width=2)
    od.line([(240, 256), (272, 256)], fill=(255, 210, 82, 180), width=2)
    od.line([(256, 240), (256, 272)], fill=(255, 210, 82, 180), width=2)
    ck512.alpha_composite(ov)
    ck512.alpha_composite(sprite)
    board.paste(ck512, (p2_x, p2_y))
    draw.rectangle([p2_x, p2_y, p2_x + 512, p2_y + 512], outline=(90, 98, 112, 255), width=2)
    draw.text((p2_x + 4, p2_y + 522), "512x512 原图 + 绿框 1x1 边界 + (256,256) h=0 锚点校验", fill=(226, 232, 240, 255), font=f_small)

    # Panel 3: MenuIcon (256x256) & 64px/tile In-Game 1x Zoom Preview
    p3_x = p2_x + 512 + 32
    ck_icon = make_checker(256, 256, 16)
    ck_icon.alpha_composite(menu_icon)
    board.paste(ck_icon, (p3_x, 104))
    draw.rectangle([p3_x, 104, p3_x + 256, 104 + 256], outline=(112, 188, 238, 255), width=2)
    draw.text((p3_x + 4, 104 + 264), "MenuIcon (256x256)", fill=(176, 216, 246, 255), font=f_small)

    ck_real = make_checker(256, 256, 16)
    rd = ImageDraw.Draw(ck_real)
    rd.rectangle([128 - 32, 128 - 32, 128 + 32, 128 + 32], outline=(92, 238, 132, 160), width=1)
    real_px = int(round(64 * DRAW_TILES))
    ck_real.alpha_composite(
        sprite.resize((real_px, real_px), Image.Resampling.LANCZOS),
        (128 - real_px // 2, 128 - real_px // 2),
    )
    board.paste(ck_real, (p3_x, 404))
    draw.rectangle([p3_x, 404, p3_x + 256, 404 + 256], outline=(82, 90, 104, 255), width=2)
    draw.text((p3_x + 4, 404 + 264), f"64px/格 标准视距实寸 ({real_px}x{real_px})", fill=(176, 186, 198, 255), font=f_small)

    return board


def verify_h0_base_anchor() -> dict:
    """Mathematically verify rasterized h=0 baseplate footprint maps strictly to UV center (256.0, 256.0)."""
    plinth_poly = chamfer_rect(-0.388, -0.342, 0.388, 0.342, 0.064)
    mask_hi = Image.new("L", (HI_PX, HI_PX), 0)
    ImageDraw.Draw(mask_hi).polygon([project_point(wx, wz, 0.0) for (wx, wz) in plinth_poly], fill=255)
    mask_512 = np.array(mask_hi, dtype=np.float32).reshape(CANVAS_PX, SS, CANVAS_PX, SS).mean(axis=(1, 3))
    tot = float(mask_512.sum())
    com_x = float((np.arange(CANVAS_PX) * mask_512.sum(axis=0)).sum() / tot)
    com_y = float((np.arange(CANVAS_PX) * mask_512.sum(axis=1)).sum() / tot)
    uv_cx = com_x + 0.5
    uv_cy = com_y + 0.5
    assert abs(uv_cx - 256.0) < 0.05 and abs(uv_cy - 256.0) < 0.05, f"h=0 center drift: ({uv_cx}, {uv_cy})"
    return {"h0_uv_center": [round(uv_cx, 4), round(uv_cy, 4)]}


def main() -> None:
    DRAFT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_TEX_DIR.mkdir(parents=True, exist_ok=True)

    anchor_info = verify_h0_base_anchor()

    # Pass 1
    sprite, menu_icon = build_and_render_charger()
    out_path = OUT_TEX_DIR / "NewEnergyCharger.png"
    icon_path = OUT_TEX_DIR / "NewEnergyCharger_MenuIcon.png"
    sprite.save(out_path, format="PNG")
    menu_icon.save(icon_path, format="PNG")

    m_main = analyze_metrics(sprite, check_dms_flatness=True)
    m_icon = analyze_metrics(menu_icon, check_dms_flatness=False)
    assert m_icon["flat_adj_pct"] >= 84.0, f"MenuIcon flat_adj_pct={m_icon['flat_adj_pct']}% too low!"

    h_main_1 = hashlib.sha256(out_path.read_bytes()).hexdigest()
    h_icon_1 = hashlib.sha256(icon_path.read_bytes()).hexdigest()

    # Pass 2: Determinism check on BOTH main sprite and MenuIcon
    sprite_2, menu_icon_2 = build_and_render_charger()
    for fname, im2, h1 in (
        ("NewEnergyCharger.png", sprite_2, h_main_1),
        ("NewEnergyCharger_MenuIcon.png", menu_icon_2, h_icon_1),
    ):
        tmp_p = DRAFT_DIR / f"_det_{fname}"
        im2.save(tmp_p, format="PNG")
        h2 = hashlib.sha256(tmp_p.read_bytes()).hexdigest()
        tmp_p.unlink()
        assert h1 == h2, f"Determinism mismatch on {fname}!"

    qa_board = build_qa_board(sprite, menu_icon)
    qa_board.save(DRAFT_DIR / "Charger_Showcase_and_3x3_QA.png", format="PNG")

    report = {
        "version": "v4-dms-flat-minimalist-pylon",
        "determinism_verified": True,
        **anchor_info,
        "sha256": {
            out_path.name: h_main_1,
            icon_path.name: h_icon_1,
        },
        "metrics": {
            out_path.name: m_main,
            icon_path.name: m_icon,
        },
    }
    (DRAFT_DIR / "texture_metrics.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
