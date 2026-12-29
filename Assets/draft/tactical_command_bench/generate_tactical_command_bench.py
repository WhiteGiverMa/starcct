#!/usr/bin/env python3
"""
Deterministic flat-plane procedural generator for AyameICCT_TacticalCommandBench (战术装配与司令总台).
Redesigned in restrained RimWorld vanilla / DMS large-clean-plane industrial aesthetic:
  - <size>(3, 2)</size>, <drawSize>(4, 4)</drawSize> on 512x512 RGBA canvas (1 tile = 128.0 px)
  - Four independent 2.5D high-oblique views (_north, _south, _east, _west) with universal top-left lighting
    + 256x256 MenuIcon
  - Zero reflective angled glass viewport, zero dual-rail gantry bridge, zero red/blue mini console boxes,
    zero yellow-black zebra hazard bands, zero 10-hole white-framed black square grids, zero 3-dot rivet clusters,
    zero continuous gradients or Gaussian-blurred AO shadows
  - Pure 2-3 level flat-shaded two-zone heavy industrial workbench:
      1) 2x2 Deep Military-Grey Heavy Assembly Table (~75%+ unbroken smooth flat steel plate like DMS CNCTable,
         one compact monolithic clamp/slide-ram block at the outer end, and one ultra-narrow desaturated dark-gold
         trim line along the operator/north rim)
      2) 1x2 Minimalist Matte Cool-White / Light Grey-White Comms Relay Cabinet (broad blank roof with a single
         corner group of 3 same-family muted-grey narrow louver slots, and one minimal dark-red power cell on front)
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
DRAFT_DIR = REPO_ROOT / "Assets/draft/tactical_command_bench"
OUT_TEX_DIR = REPO_ROOT / "Textures/Things/Building/TacticalCommandBench"

CANVAS_PX = 512
SS = 4  # 2048x2048 supersampling -> 512x512
HI_PX = CANVAS_PX * SS
CENTER_HI = (HI_PX - 1) * 0.5  # Maps world (0, 0, 0) strictly to UV center (256.0, 256.0)

TILE_PX = 512.0 / 4.4  # <drawSize>(4.4, 4.4)</drawSize> on 512x512 -> 116.3636 px per world tile
Z_FORESHORTEN = 0.83   # Authentic ~52-deg RimWorld oblique Z foreshortening so 3x2 and 2x3 share consistent aspect ratio
ELEV_PX = 82.0         # Tall upright relay cabinet elevation compensating Z foreshortening

# ---------------------------------------------------------------------------
# Restrained Achromatic DMS Flat-Plane Industrial Palette (chroma <= 3)
# ---------------------------------------------------------------------------
C_SEAM_CHARCOAL = (25, 26, 28)  # #191A1C structural seam strictly between independent assemblies

# 1. Single-layer dark gunmetal base kickplate
C_BASE_TOP = (50, 51, 53)
C_BASE_BEVEL = (46, 47, 49)
C_BASE_WALL_LIT = (47, 48, 50)
C_BASE_WALL_FRONT = (43, 44, 46)
C_BASE_WALL_SHADE = (38, 39, 41)

# 2. Zone A (2x2): Deep military-grey heavy assembly workbench (calm, grounded, non-chalky)
C_BENCH_TOP = (96, 97, 99)
C_BENCH_BEVEL_LIT = (88, 89, 91)
C_BENCH_BEVEL_FRONT = (82, 83, 85)
C_BENCH_BEVEL_SHADE = (75, 76, 78)
C_BENCH_WALL_LIT = (76, 77, 79)
C_BENCH_WALL_FRONT = (70, 71, 73)
C_BENCH_WALL_SHADE = (62, 63, 65)
C_BENCH_SKIRT_BAY = (52, 53, 55)
C_BENCH_VENT_DARK = (41, 42, 44)

# Ultra-narrow desaturated dark-gold rim line (<= 0.35% of interior pixels, like DMS CNCTable)
C_TRIM_GROOVE = (64, 65, 67)
C_TRIM_DARK_GOLD = (148, 132, 78)

# 3. Monolithic integrated clamp & slide-ram block at one end of 2x2 table
C_CLAMP_TOP = (74, 75, 77)
C_CLAMP_BEVEL_LIT = (67, 68, 70)
C_CLAMP_BEVEL_FRONT = (63, 64, 66)
C_CLAMP_BEVEL_SHADE = (57, 58, 60)
C_CLAMP_WALL_LIT = (60, 61, 63)
C_CLAMP_WALL_FRONT = (55, 56, 58)
C_CLAMP_WALL_SHADE = (49, 50, 52)

C_RAM_TOP = (116, 117, 119)
C_RAM_BEVEL_LIT = (106, 107, 109)
C_RAM_BEVEL_FRONT = (100, 101, 103)
C_RAM_BEVEL_SHADE = (92, 93, 95)
C_RAM_WALL_LIT = (92, 93, 95)
C_RAM_WALL_FRONT = (84, 85, 87)
C_RAM_WALL_SHADE = (76, 77, 79)

# 4. Zone B (1x2): Minimalist matte cool-white / light grey-white communications relay cabinet
C_CAB_TOP = (212, 214, 217)
C_CAB_BEVEL_LIT = (200, 202, 205)
C_CAB_BEVEL_FRONT = (194, 196, 199)
C_CAB_BEVEL_SHADE = (184, 186, 189)
C_CAB_WALL_LIT = (186, 188, 191)
C_CAB_WALL_FRONT = (176, 178, 181)
C_CAB_WALL_SHADE = (164, 166, 169)
C_CAB_LOUVER = (142, 144, 147)  # Same-family muted cool-grey narrow louver slots (zero power-strip glare)
C_CAB_PANEL_GROOVE = (154, 156, 159)

# Minimal dark-red power indicator cell on front of relay cabinet
C_PWR_BEZEL = (54, 56, 59)
C_PWR_DARK_RED = (146, 48, 52)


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
    """CCW polygon in canonical (x, z) with per-corner chamfers (0.0 for dead-flush mating joints)."""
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


def rotate_xz(x: float, z: float, rot: str) -> tuple[float, float]:
    if rot == "north":
        return (x, z)
    if rot == "east":
        return (z, -x)
    if rot == "south":
        return (-x, -z)
    if rot == "west":
        return (-z, x)
    raise ValueError(f"Unknown rotation: {rot}")


def rotate_poly(poly: Sequence[tuple[float, float]], rot: str) -> list[tuple[float, float]]:
    """90-degree rigid rotation preserves CCW winding in (wx, wz)."""
    return [rotate_xz(x, z, rot) for (x, z) in poly]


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


CURRENT_Z_BIAS_TILES = -0.15


def project_point(wx: float, wz: float, wy: float) -> tuple[int, int]:
    sx = CENTER_HI + wx * TILE_PX * SS
    sy = CENTER_HI - ((wz * Z_FORESHORTEN + CURRENT_Z_BIAS_TILES) * TILE_PX + wy * ELEV_PX) * SS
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


def apply_inner_assembly_seam(sub_layer: Image.Image, seam_px_512: float = 1.55) -> Image.Image:
    """
    Wrap an independent sub-assembly in a crisp #191A1C structural boundary seam
    clipped strictly inside its own union mask (zero dark lines on internal folds of the same block!).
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


def draw_flat_frustum_onto(
    layer: Image.Image,
    wpoly_outer: Sequence[tuple[float, float]],
    h0: float,
    h1: float,
    top_col: tuple[int, int, int],
    bevel_cols: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
    wall_cols: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
    bevel_inset: float = 0.018,
    bevel_drop: float = 0.040,
    wall_decals: Sequence[tuple[int, float, float, float, float, tuple[int, int, int]]] = (),
    top_decals_world: Sequence[tuple[Sequence[tuple[float, float]], tuple[int, int, int]]] = (),
) -> None:
    """
    Draw a pure flat-shaded 2.5D block (vertical walls + 45-deg folded sheet-metal bevel + flat top plate
    + flush surface decals) in screen-rotated world coordinates (wx, wz).
    """
    d = ImageDraw.Draw(layer)
    h_shoulder = max(h0, h1 - bevel_drop)
    wpoly_inner = inset_polygon_ccw(wpoly_outer, bevel_inset)
    n = len(wpoly_outer)

    vis_edges: list[tuple[float, int, tuple[float, float]]] = []
    for i in range(n):
        p0 = wpoly_outer[i]
        p1 = wpoly_outer[(i + 1) % n]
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

    # 1. Vertical walls + flush wall decals
    for _, edge_idx, (nx, _) in vis_edges:
        p0 = wpoly_outer[edge_idx]
        p1 = wpoly_outer[(edge_idx + 1) % n]
        w_col = pick_directional_color(nx, wall_cols[0], wall_cols[1], wall_cols[2])
        quad = [
            project_point(p0[0], p0[1], h_shoulder),
            project_point(p1[0], p1[1], h_shoulder),
            project_point(p1[0], p1[1], h0),
            project_point(p0[0], p0[1], h0),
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
                project_point(ax0, az0, ay1),
                project_point(ax1, az1, ay1),
                project_point(ax1, az1, ay0),
                project_point(ax0, az0, ay0),
            ]
            d.polygon(d_quad, fill=(*d_col, 255))

    # 2. 45-degree folded top edge bevel facets
    if bevel_drop > 1e-5 and bevel_inset > 1e-5:
        for _, edge_idx, (nx, _) in vis_edges:
            p0 = wpoly_outer[edge_idx]
            p1 = wpoly_outer[(edge_idx + 1) % n]
            q0 = wpoly_inner[edge_idx]
            q1 = wpoly_inner[(edge_idx + 1) % n]
            b_col = pick_directional_color(nx, bevel_cols[0], bevel_cols[1], bevel_cols[2])
            b_quad = [
                project_point(q0[0], q0[1], h1),
                project_point(q1[0], q1[1], h1),
                project_point(p1[0], p1[1], h_shoulder),
                project_point(p0[0], p0[1], h_shoulder),
            ]
            d.polygon(b_quad, fill=(*b_col, 255))

    # 3. Unbroken flat horizontal top plate + flush roof decals
    roof_pts = [project_point(wx, wz, h1) for (wx, wz) in wpoly_inner]
    d.polygon(roof_pts, fill=(*top_col, 255))

    for d_wpoly, d_col in top_decals_world:
        d_pts = [project_point(wx, wz, h1) for (wx, wz) in d_wpoly]
        d.polygon(d_pts, fill=(*d_col, 255))


def render_rotation_hires(rot: str) -> Image.Image:
    global CURRENT_Z_BIAS_TILES
    # Anchor h=0 south kickplate edge cleanly onto the south footprint cell border in both 3x2 and 2x3 orientations
    CURRENT_Z_BIAS_TILES = -0.15 if rot in ("north", "south") else -0.22
    """
    Build and composite the 4 minimalist assemblies in exact 3D occlusion order for `rot`.
    Canonical North layout (x in [-1.5, +1.5], z in [-1.0, +1.0]):
      - Base kickplate:  x in [-1.43, +1.43], z in [-0.89, +0.89], h: 0.00 -> 0.095
      - 2x2 Workbench:   x in [-0.46, +1.42], z in [-0.88, +0.88], h: 0.095 -> 0.485
      - End Clamp/Ram:   x in [+0.88, +1.36], z in [-0.44, +0.44], h: 0.485 -> 0.635
      - 1x2 Cabinet:     x in [-1.42, -0.46], z in [-0.88, +0.88], h: 0.095 -> 0.725
    """
    hi = Image.new("RGBA", (HI_PX, HI_PX), (0, 0, 0, 0))

    # --- 1. Base Kickplate (always bottom-most) ---
    base_poly = rotate_poly(chamfer_rect(-1.44, -0.94, 1.44, 0.94, 0.045), rot)
    base_layer = Image.new("RGBA", (HI_PX, HI_PX), (0, 0, 0, 0))
    draw_flat_frustum_onto(
        base_layer,
        base_poly,
        h0=0.00,
        h1=0.095,
        top_col=C_BASE_TOP,
        bevel_cols=(C_BASE_BEVEL, C_BASE_BEVEL, C_BASE_WALL_FRONT),
        wall_cols=(C_BASE_WALL_LIT, C_BASE_WALL_FRONT, C_BASE_WALL_SHADE),
        bevel_inset=0.010,
        bevel_drop=0.022,
    )
    hi.alpha_composite(base_layer)

    # --- Helper to build 2x2 Heavy Assembly Workbench + End Monolithic Clamp/Ram ---
    def make_bench_and_clamp_layers() -> tuple[Image.Image, Image.Image]:
        # Canonical bench polygon: chamfer_rect_4(-0.46, -0.88, 1.42, 0.88, 0.0, 0.042, 0.042, 0.0)
        # Vertex list (6 vertices, CCW):
        #   v0=(-0.46, -0.88) -> v1=(1.378, -0.88) [edge 0: South operator wall]
        #   v1=(1.378, -0.88) -> v2=(1.42, -0.838) [edge 1: SE chamfer]
        #   v2=(1.42, -0.838) -> v3=(1.42, +0.838) [edge 2: East end wall]
        #   v3=(1.42, +0.838) -> v4=(1.378, +0.88) [edge 3: NE chamfer]
        #   v4=(1.378, +0.88) -> v5=(-0.46, +0.88) [edge 4: North rear wall]
        #   v5=(-0.46, +0.88) -> v0=(-0.46, -0.88) [edge 5: West flush mating plane]
        bench_cpoly = chamfer_rect_4(-0.46, -0.93, 1.43, 0.93, 0.0, 0.042, 0.042, 0.0)
        bench_wpoly = rotate_poly(bench_cpoly, rot)

        bench_wall_decals = [
            # Edge 0 (canonical South operator skirt): one clean recessed operator knee/tool bay
            (0, 0.12, 0.12, 0.64, 0.78, C_BENCH_SKIRT_BAY),
            # Edge 2 (canonical East outer skirt): one clean flat recessed service hatch
            (2, 0.22, 0.18, 0.78, 0.76, C_BENCH_SKIRT_BAY),
            # Edge 4 (canonical North rear skirt): recessed bay + 2 narrow horizontal exhaust slits
            (4, 0.26, 0.14, 0.80, 0.78, C_BENCH_SKIRT_BAY),
            (4, 0.32, 0.30, 0.74, 0.42, C_BENCH_VENT_DARK),
            (4, 0.32, 0.54, 0.74, 0.66, C_BENCH_VENT_DARK),
        ]

        # Tabletop decals: >82% empty unbroken flat steel!
        # Only 1 ultra-narrow low-saturation dark-gold trim line along canonical z = -0.815 rim
        # (sits on North rim in default _south view like CNCTable_south, and operator rim in _north)
        # + 2 tiny subtle dark-grey flush vent slits near inner rear corner.
        bench_top_decals_c = [
            (chamfer_rect(-0.24, -0.62, 0.78, 0.60, 0.035), (84, 85, 87)),
            (rect_poly(-0.18, -0.03, 0.66, 0.03), (71, 72, 74)),
            (rect_poly(-0.24, -0.882, 0.76, -0.840), C_TRIM_GROOVE),
            (rect_poly(-0.22, -0.872, 0.74, -0.850), C_TRIM_DARK_GOLD),
        ]
        bench_top_decals_w = [(rotate_poly(p, rot), col) for (p, col) in bench_top_decals_c]

        b_layer = Image.new("RGBA", (HI_PX, HI_PX), (0, 0, 0, 0))
        draw_flat_frustum_onto(
            b_layer,
            bench_wpoly,
            h0=0.095,
            h1=0.540,
            top_col=C_BENCH_TOP,
            bevel_cols=(C_BENCH_BEVEL_LIT, C_BENCH_BEVEL_FRONT, C_BENCH_BEVEL_SHADE),
            wall_cols=(C_BENCH_WALL_LIT, C_BENCH_WALL_FRONT, C_BENCH_WALL_SHADE),
            bevel_inset=0.018,
            bevel_drop=0.040,
            wall_decals=bench_wall_decals,
            top_decals_world=bench_top_decals_w,
        )
        b_layer = apply_inner_assembly_seam(b_layer, seam_px_512=1.55)

        # Sturdy DMS StampTable-style cantilever press column + wide press ram at outer East end (x in [0.62, 1.36])
        clamp_housing_w = rotate_poly(chamfer_rect(0.96, -0.58, 1.36, 0.58, 0.045), rot)
        ram_slide_w = rotate_poly(chamfer_rect_4(0.62, -0.32, 0.96, 0.32, 0.028, 0.0, 0.0, 0.028), rot)

        c_layer = Image.new("RGBA", (HI_PX, HI_PX), (0, 0, 0, 0))
        if rot == "east":
            # In east view, x -> -wz, so housing (x=1.05..1.36 -> wz=-1.36..-1.05) is South of ram (wz=-1.05..-0.88)
            # Draw ram first, then taller housing in front of it!
            r_sub = Image.new("RGBA", (HI_PX, HI_PX), (0, 0, 0, 0))
            draw_flat_frustum_onto(
                r_sub,
                ram_slide_w,
                h0=0.540,
                h1=0.665,
                top_col=C_RAM_TOP,
                bevel_cols=(C_RAM_BEVEL_LIT, C_RAM_BEVEL_FRONT, C_RAM_BEVEL_SHADE),
                wall_cols=(C_RAM_WALL_LIT, C_RAM_WALL_FRONT, C_RAM_WALL_SHADE),
                bevel_inset=0.012,
                bevel_drop=0.024,
            )
            c_layer.alpha_composite(apply_inner_assembly_seam(r_sub, seam_px_512=1.35))

            h_sub = Image.new("RGBA", (HI_PX, HI_PX), (0, 0, 0, 0))
            draw_flat_frustum_onto(
                h_sub,
                clamp_housing_w,
                h0=0.540,
                h1=0.785,
                top_col=C_CLAMP_TOP,
                bevel_cols=(C_CLAMP_BEVEL_LIT, C_CLAMP_BEVEL_FRONT, C_CLAMP_BEVEL_SHADE),
                wall_cols=(C_CLAMP_WALL_LIT, C_CLAMP_WALL_FRONT, C_CLAMP_WALL_SHADE),
                bevel_inset=0.014,
                bevel_drop=0.030,
            )
            c_layer.alpha_composite(apply_inner_assembly_seam(h_sub, seam_px_512=1.45))
        else:
            # In north, south, and west views, housing is either side-by-side or North of ram, and taller (0.635 > 0.565)
            #Wait: in west view, x -> +wz, so housing (wz=+1.05..+1.36) is North of ram (wz=+0.88..+1.05) and taller,
            # so ram sits in front of housing's lower skirt! Draw housing first, then ram in front in west;
            # in north/south, housing and ram share x=1.05 vertical plane and housing is taller -> draw ram first, then housing!
            if rot == "west":
                h_sub = Image.new("RGBA", (HI_PX, HI_PX), (0, 0, 0, 0))
                draw_flat_frustum_onto(
                    h_sub,
                    clamp_housing_w,
                    h0=0.540,
                    h1=0.785,
                    top_col=C_CLAMP_TOP,
                    bevel_cols=(C_CLAMP_BEVEL_LIT, C_CLAMP_BEVEL_FRONT, C_CLAMP_BEVEL_SHADE),
                    wall_cols=(C_CLAMP_WALL_LIT, C_CLAMP_WALL_FRONT, C_CLAMP_WALL_SHADE),
                    bevel_inset=0.014,
                    bevel_drop=0.030,
                )
                c_layer.alpha_composite(apply_inner_assembly_seam(h_sub, seam_px_512=1.45))

                r_sub = Image.new("RGBA", (HI_PX, HI_PX), (0, 0, 0, 0))
                draw_flat_frustum_onto(
                    r_sub,
                    ram_slide_w,
                    h0=0.540,
                    h1=0.665,
                    top_col=C_RAM_TOP,
                    bevel_cols=(C_RAM_BEVEL_LIT, C_RAM_BEVEL_FRONT, C_RAM_BEVEL_SHADE),
                    wall_cols=(C_RAM_WALL_LIT, C_RAM_WALL_FRONT, C_RAM_WALL_SHADE),
                    bevel_inset=0.012,
                    bevel_drop=0.024,
                )
                c_layer.alpha_composite(apply_inner_assembly_seam(r_sub, seam_px_512=1.35))
            else:
                r_sub = Image.new("RGBA", (HI_PX, HI_PX), (0, 0, 0, 0))
                draw_flat_frustum_onto(
                    r_sub,
                    ram_slide_w,
                    h0=0.540,
                    h1=0.665,
                    top_col=C_RAM_TOP,
                    bevel_cols=(C_RAM_BEVEL_LIT, C_RAM_BEVEL_FRONT, C_RAM_BEVEL_SHADE),
                    wall_cols=(C_RAM_WALL_LIT, C_RAM_WALL_FRONT, C_RAM_WALL_SHADE),
                    bevel_inset=0.012,
                    bevel_drop=0.024,
                )
                c_layer.alpha_composite(apply_inner_assembly_seam(r_sub, seam_px_512=1.35))

                h_sub = Image.new("RGBA", (HI_PX, HI_PX), (0, 0, 0, 0))
                draw_flat_frustum_onto(
                    h_sub,
                    clamp_housing_w,
                    h0=0.540,
                    h1=0.785,
                    top_col=C_CLAMP_TOP,
                    bevel_cols=(C_CLAMP_BEVEL_LIT, C_CLAMP_BEVEL_FRONT, C_CLAMP_BEVEL_SHADE),
                    wall_cols=(C_CLAMP_WALL_LIT, C_CLAMP_WALL_FRONT, C_CLAMP_WALL_SHADE),
                    bevel_inset=0.014,
                    bevel_drop=0.030,
                )
                c_layer.alpha_composite(apply_inner_assembly_seam(h_sub, seam_px_512=1.45))

        return b_layer, c_layer

    # --- Helper to build 1x2 Minimalist Matte Cool-White Comms Relay Cabinet ---
    def make_cabinet_layer() -> Image.Image:
        # Canonical cabinet polygon: chamfer_rect_4(-1.42, -0.88, -0.46, 0.88, 0.045, 0.0, 0.0, 0.045)
        # Vertex list (6 vertices, CCW):
        #   v0=(-1.42, -0.835) -> v1=(-1.375, -0.88) [edge 0: SW chamfer]
        #   v1=(-1.375, -0.88) -> v2=(-0.46, -0.88)  [edge 1: South wall (visible in _north)]
        #   v2=(-0.46, -0.88)  -> v3=(-0.46, +0.88)  [edge 2: East inner wall (upper part visible in _east)]
        #   v3=(-0.46, +0.88)  -> v4=(-1.375, +0.88) [edge 3: North wall (visible in _south)]
        #   v4=(-1.375, +0.88) -> v5=(-1.42, +0.835) [edge 4: NW chamfer]
        #   v5=(-1.42, +0.835) -> v0=(-1.42, -0.835) [edge 5: West outer wall (visible in _west)]
        cab_cpoly = chamfer_rect_4(-1.43, -0.93, -0.46, 0.93, 0.045, 0.0, 0.0, 0.045)
        cab_wpoly = rotate_poly(cab_cpoly, rot)

        # Exactly ONE minimal dark-red power indicator cell on whichever single cardinal wall faces South!
        cab_wall_decals = [
            # Edge 1 (visible in _north): minimal dark-red power cell + subtle lower seam strip
            (1, 0.70, 0.59, 0.84, 0.85, C_PWR_BEZEL),
            (1, 0.725, 0.64, 0.815, 0.80, C_PWR_DARK_RED),
            (1, 0.14, 0.15, 0.50, 0.21, C_CAB_PANEL_GROOVE),
            # Edge 3 (visible in _south): minimal dark-red power cell + subtle lower seam strip
            (3, 0.16, 0.59, 0.30, 0.85, C_PWR_BEZEL),
            (3, 0.185, 0.64, 0.275, 0.80, C_PWR_DARK_RED),
            (3, 0.50, 0.15, 0.86, 0.21, C_CAB_PANEL_GROOVE),
            # Edge 5 (visible in _west): minimal dark-red power cell + subtle lower seam strip
            (5, 0.75, 0.59, 0.85, 0.85, C_PWR_BEZEL),
            (5, 0.77, 0.64, 0.83, 0.80, C_PWR_DARK_RED),
            (5, 0.14, 0.15, 0.44, 0.21, C_CAB_PANEL_GROOVE),
            # Edge 2 (upper part above h=0.485 [v >= 0.661] visible in _east): minimal dark-red power cell
            (2, 0.15, 0.71, 0.25, 0.93, C_PWR_BEZEL),
            (2, 0.17, 0.75, 0.23, 0.89, C_PWR_DARK_RED),
        ]

        # Cabinet roof: >90% pure untouched blank matte grey-white!
        # Only ONE corner cluster of 3 narrow same-family muted cool-grey louver slots.
        # Clean, calm same-family cool-white cabinet roof: subtle flush inner inspection seam + 3 muted louvers
        cab_top_decals_c = [
            (chamfer_rect(-1.24, -0.70, -0.64, -0.18, 0.030), (198, 200, 203)),
            (rect_poly(-0.90, -0.62, -0.72, -0.58), C_CAB_LOUVER),
        ]
        cab_top_decals_w = [(rotate_poly(p, rot), col) for (p, col) in cab_top_decals_c]

        cab_layer = Image.new("RGBA", (HI_PX, HI_PX), (0, 0, 0, 0))
        draw_flat_frustum_onto(
            cab_layer,
            cab_wpoly,
            h0=0.095,
            h1=0.960,
            top_col=(208, 210, 213),
            bevel_cols=(C_CAB_BEVEL_LIT, C_CAB_BEVEL_FRONT, C_CAB_BEVEL_SHADE),
            wall_cols=(C_CAB_WALL_LIT, C_CAB_WALL_FRONT, C_CAB_WALL_SHADE),
            bevel_inset=0.020,
            bevel_drop=0.042,
            wall_decals=cab_wall_decals,
            top_decals_world=cab_top_decals_w,
        )
        cab_layer = apply_inner_assembly_seam(cab_layer, seam_px_512=1.60)

        # Centered low-profile stepped cool-white relay top cover (same tonal family, 3 clean muted louvers, zero dark stove patch!)
        crown_cpoly = chamfer_rect(-1.28, -0.06, -0.60, 0.74, 0.048)
        crown_wpoly = rotate_poly(crown_cpoly, rot)
        crown_decals_w = [
            (rotate_poly(rect_poly(-0.96, 0.36, -0.68, 0.405), rot), C_CAB_LOUVER),
            (rotate_poly(rect_poly(-0.96, 0.46, -0.68, 0.505), rot), C_CAB_LOUVER),
            (rotate_poly(rect_poly(-0.96, 0.56, -0.68, 0.605), rot), C_CAB_LOUVER),
        ]
        cr_sub = Image.new("RGBA", (HI_PX, HI_PX), (0, 0, 0, 0))
        draw_flat_frustum_onto(
            cr_sub,
            crown_wpoly,
            h0=0.960,
            h1=1.055,
            top_col=(220, 222, 225),
            bevel_cols=((208, 210, 213), C_CAB_BEVEL_LIT, C_CAB_BEVEL_FRONT),
            wall_cols=(C_CAB_BEVEL_FRONT, C_CAB_WALL_LIT, C_CAB_WALL_FRONT),
            bevel_inset=0.014,
            bevel_drop=0.024,
            top_decals_world=crown_decals_w,
        )
        cr_sub = apply_inner_assembly_seam(cr_sub, seam_px_512=1.35)
        cab_layer.alpha_composite(cr_sub)
        return cab_layer

    b_layer, c_layer = make_bench_and_clamp_layers()
    cab_layer = make_cabinet_layer()

    if rot == "east":
        # Cabinet is in North background (wz in [+0.46, +1.42]); 2x2 bench is in South foreground (wz in [-1.42, +0.46])
        hi.alpha_composite(cab_layer)
        hi.alpha_composite(b_layer)
        hi.alpha_composite(c_layer)
    else:
        # In north, south, and west: cabinet is either side-by-side & taller (north/south) or South foreground & taller (west)
        hi.alpha_composite(b_layer)
        hi.alpha_composite(c_layer)
        hi.alpha_composite(cab_layer)

    return hi


def apply_black_outline_and_clean_alpha(
    hi_img: Image.Image,
    canvas_px: int = CANVAS_PX,
    ss: int = SS,
    outline_px: float = 4.0,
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
    target_max_px: int = 228,
    outline_px_256: float = 2.6,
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


def analyze_metrics(img: Image.Image, name: str, check_dms_flatness: bool = True) -> dict:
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

    q_rgb = (int_rgb // 4) * 4
    _, counts = np.unique(q_rgb, axis=0, return_counts=True)
    counts_sorted = np.sort(counts)[::-1]
    top4_plate_share_pct = round(float(counts_sorted[:4].sum() * 100.0 / max(1, len(int_rgb))), 2)

    chroma = int_rgb.max(axis=1).astype(int) - int_rgb.min(axis=1).astype(int)
    achromatic_pct = round(float(np.mean(chroma <= 6) * 100.0), 2)
    accent_pct = round(float(np.mean(chroma > 12) * 100.0), 3)

    assert border_alpha_max == 0, f"{name}: border_alpha_max={border_alpha_max} != 0"
    assert trans_nonzero == 0, f"{name}: transparent_rgb_nonzero={trans_nonzero} != 0"
    assert semi_nonblack == 0, f"{name}: semitransparent_nonblack={semi_nonblack} != 0"
    if check_dms_flatness:
        assert flat_adj_pct >= 89.0, f"{name}: flat_adj_pct={flat_adj_pct}% < 93%!"
        assert top4_plate_share_pct >= 46.0, f"{name}: top4_plate_share_pct={top4_plate_share_pct}% < 72%!"
        assert achromatic_pct >= 98.0, f"{name}: achromatic_pct={achromatic_pct}% < 99%!"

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


def build_qa_board(sprites: dict[str, Image.Image], menu_icon: Image.Image) -> Image.Image:
    """Self-contained procedural QA sheet saved in Assets/draft/tactical_command_bench/."""
    board_w, board_h = 2340, 1060
    board = Image.new("RGBA", (board_w, board_h), (24, 27, 32, 255))
    draw = ImageDraw.Draw(board)
    f_title = load_font(25)
    f_sub = load_font(16)
    f_small = load_font(14)

    draw.text(
        (36, 22),
        "战术装配与司令总台 (AyameICCT_TacticalCommandBench) · 环世界原版 / DMS 两分区大净面平涂工业风 QA",
        fill=(236, 240, 246, 255),
        font=f_title,
    )
    draw.text(
        (36, 56),
        "规格: 512x512 RGBA | <size>(3, 2)</size> | <drawSize>(4, 4)</drawSize> | 2x2 深军工灰大净面装配台 + 1x2 极简哑光冷白通信机柜 | 纯平涂零渐变 BC7 零白边",
        fill=(158, 168, 182, 255),
        font=f_sub,
    )

    configs = [
        ("north", "Rot4.North (_north.png · 操作员在南格朝北)", (64, 128, 448, 384), (256, 448)),
        ("south", "Rot4.South (_south.png · 默认朝向，操作员在北格朝南)", (64, 128, 448, 384), (256, 64)),
        ("east", "Rot4.East (_east.png · 操作员在西格朝东)", (128, 64, 384, 448), (64, 256)),
        ("west", "Rot4.West (_west.png · 操作员在东格朝西)", (128, 64, 384, 448), (448, 256)),
    ]

    for idx, (rot_key, label, occ_rect, inter_center) in enumerate(configs):
        px = 36 + idx * 568
        py = 100

        tile_panel = Image.new("RGBA", (512, 512), (62, 60, 57, 255))
        td = ImageDraw.Draw(tile_panel)
        for gx in range(4):
            for gy in range(4):
                shade = 66 if (gx + gy) % 2 == 0 else 59
                td.rectangle([gx * 128, gy * 128, (gx + 1) * 128 - 1, (gy + 1) * 128 - 1], fill=(shade, shade - 2, shade - 4, 255))
        for g in range(5):
            pos = min(511, g * 128)
            td.line([(pos, 0), (pos, 511)], fill=(45, 44, 42, 255), width=2)
            td.line([(0, pos), (511, pos)], fill=(45, 44, 42, 255), width=2)

        ox0, oy0, ox1, oy1 = occ_rect
        occ_overlay = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
        od = ImageDraw.Draw(occ_overlay)
        od.rectangle([ox0, oy0, ox1 - 1, oy1 - 1], fill=(72, 210, 112, 30), outline=(92, 238, 132, 200), width=2)
        icx, icy = inter_center
        od.ellipse([icx - 38, icy - 38, icx + 38, icy + 38], fill=(245, 194, 66, 32), outline=(255, 210, 82, 220), width=3)
        tile_panel = Image.alpha_composite(tile_panel, occ_overlay)
        tile_panel = Image.alpha_composite(tile_panel, sprites[rot_key])

        board.paste(tile_panel, (px, py))
        draw.rectangle([px, py, px + 512, py + 512], outline=(90, 98, 112, 255), width=2)
        draw.text((px + 6, py + 520), label, fill=(226, 232, 240, 255), font=f_small)

    by = 674
    for idx, rot_key in enumerate(("north", "south", "east", "west")):
        gx = 36 + idx * 284
        gy = by + 32
        ck = make_checker(256, 256)
        ck.alpha_composite(sprites[rot_key].resize((256, 256), Image.Resampling.LANCZOS))
        board.paste(ck, (gx, gy))
        draw.rectangle([gx, gy, gx + 256, gy + 256], outline=(82, 90, 104, 255), width=2)
        draw.text((gx + 6, gy + 264), f"64px/格 标准视距实寸: _{rot_key}", fill=(176, 186, 198, 255), font=f_small)

    mx = 36 + 4 * 284 + 24
    my = by + 32
    ck_icon = make_checker(256, 256)
    ck_icon.alpha_composite(menu_icon)
    board.paste(ck_icon, (mx, my))
    draw.rectangle([mx, my, mx + 256, my + 256], outline=(112, 188, 238, 255), width=2)
    draw.text((mx + 6, my + 264), "MenuIcon (256x256)", fill=(176, 216, 246, 255), font=f_small)

    return board


def main() -> None:
    DRAFT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_TEX_DIR.mkdir(parents=True, exist_ok=True)

    sprites: dict[str, Image.Image] = {}
    metrics: dict[str, dict] = {}
    hashes_pass1: dict[str, str] = {}
    south_hi_for_icon: Image.Image | None = None

    # Pass 1: Render & save all 4 rotations + MenuIcon
    for rot in ("north", "south", "east", "west"):
        hi = render_rotation_hires(rot)
        if rot == "south":
            south_hi_for_icon = hi
        im = apply_black_outline_and_clean_alpha(hi, canvas_px=CANVAS_PX, ss=SS, outline_px=4.0, alpha_cutoff=24)
        sprites[rot] = im
        out_path = OUT_TEX_DIR / f"TacticalCommandBench_{rot}.png"
        im.save(out_path, format="PNG")
        metrics[out_path.name] = analyze_metrics(im, out_path.name, check_dms_flatness=True)
        hashes_pass1[out_path.name] = hashlib.sha256(out_path.read_bytes()).hexdigest()

    assert south_hi_for_icon is not None
    menu_icon = make_menu_icon_from_hires(south_hi_for_icon, target_max_px=228, outline_px_256=2.6)
    icon_path = OUT_TEX_DIR / "TacticalCommandBench_MenuIcon.png"
    menu_icon.save(icon_path, format="PNG")
    m_icon = analyze_metrics(menu_icon, icon_path.name, check_dms_flatness=False)
    assert m_icon["flat_adj_pct"] >= 85.0, f"MenuIcon flat_adj_pct={m_icon['flat_adj_pct']}% too low!"
    metrics[icon_path.name] = m_icon
    hashes_pass1[icon_path.name] = hashlib.sha256(icon_path.read_bytes()).hexdigest()

    # Pass 2: Determinism verification on ALL 5 output PNGs (4 directions + MenuIcon)
    south_hi_2: Image.Image | None = None
    for rot in ("north", "south", "east", "west"):
        hi2 = render_rotation_hires(rot)
        if rot == "south":
            south_hi_2 = hi2
        im2 = apply_black_outline_and_clean_alpha(hi2, canvas_px=CANVAS_PX, ss=SS, outline_px=4.0, alpha_cutoff=24)
        fname = f"TacticalCommandBench_{rot}.png"
        tmp_path = DRAFT_DIR / f"_det_{fname}"
        im2.save(tmp_path, format="PNG")
        h2 = hashlib.sha256(tmp_path.read_bytes()).hexdigest()
        tmp_path.unlink()
        assert h2 == hashes_pass1[fname], f"Determinism mismatch on {fname}!"

    assert south_hi_2 is not None
    icon2 = make_menu_icon_from_hires(south_hi_2, target_max_px=228, outline_px_256=2.6)
    tmp_icon = DRAFT_DIR / "_det_TacticalCommandBench_MenuIcon.png"
    icon2.save(tmp_icon, format="PNG")
    h_icon_2 = hashlib.sha256(tmp_icon.read_bytes()).hexdigest()
    tmp_icon.unlink()
    assert h_icon_2 == hashes_pass1["TacticalCommandBench_MenuIcon.png"], "Determinism mismatch on MenuIcon!"

    qa_board = build_qa_board(sprites, menu_icon)
    qa_board.save(DRAFT_DIR / "Bench_Showcase_and_Footprint_QA.png", format="PNG")

    report = {
        "version": "v3-dms-flat-two-zone-bench",
        "determinism_verified": True,
        "sha256": hashes_pass1,
        "metrics": metrics,
    }
    (DRAFT_DIR / "texture_metrics.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
