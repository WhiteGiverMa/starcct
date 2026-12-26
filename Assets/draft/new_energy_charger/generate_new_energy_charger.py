#!/usr/bin/env python3
"""
Procedural generator for AyameICCT_NewEnergyCharger (新能源充电桩).
1x1 omnidirectional clean-energy fast-charging pylon serving a 3x3 surrounding footprint:
  - Matches AyameICCT_TacticalCommandBench & DMS-Core industrial cold-steel + matte titanium-white ceramic aesthetic
  - Calibrated for <size>(1, 1)</size> and <drawSize>(1.45, 1.45)</drawSize> on a 512x512 canvas (1 tile = 353.1 px)
  - Features anchored octagonal gunmetal baseplate, 4-way armored high-voltage cable manifold couplers,
    coiled heavy charging hoses on side holsters, matte ceramic fast-charge tower with recessed dark-teal
    clean-energy status display, heat-sink louvers, and top status light ring.
  - Strict BC7 clean alpha (transparent RGB = 0, semitransparent edge RGB = 0) & deterministic SHA-256 verification.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Sequence

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

REPO_ROOT = Path("G:/dev/starcct")
DRAFT_DIR = REPO_ROOT / "Assets/draft/new_energy_charger"
OUT_TEX_DIR = REPO_ROOT / "Textures/Things/Building/NewEnergyCharger"

CANVAS_PX = 512
SS = 4  # 2048x2048 supersampling -> 512x512
HI_PX = CANVAS_PX * SS

# <drawSize>(1.45, 1.45)</drawSize> means 512 px = 1.45 world tiles -> 1.0 tile = 353.1034 px
DRAW_TILES = 1.45
TILE_PX = CANVAS_PX / DRAW_TILES  # ~353.10 px per world tile
ELEV_PX = 160.0  # vertical screen lift per 1.0 unit of height in 1x1 high-oblique view
GROUND_Y_BIAS = 0.0  # h=0 baseplate center sits strictly at tile center (256, 256); tower crown extends naturally above north edge

# DMS + StarCCT restrained monochrome-matte industrial gunmetal & cold-steel palette (v3 low-key)
C_PLINTH_TOP = (52, 55, 60)
C_PLINTH_WALL = (36, 39, 43)
C_PLINTH_DARK = (26, 28, 32)

C_STEEL_TOP = (82, 86, 92)
C_STEEL_MID = (70, 74, 80)
C_STEEL_WALL = (60, 64, 70)
C_STEEL_DARK = (44, 47, 52)

# Tower shifted from bright white to understated matte medium slate-titanium armor
C_CERAMIC_TOP = (134, 139, 145)
C_CERAMIC_MID = (118, 123, 129)
C_CERAMIC_WALL = (102, 107, 113)
C_CERAMIC_SHADE = (88, 92, 98)

C_TITANIUM = (114, 119, 126)
C_COPPER_MUTED = (98, 94, 86)  # subdued dark brass/gunmetal terminal collar, no bright orange
C_HAZARD_GOLD = (134, 114, 58)  # weathered low-key industrial ochre
C_HAZARD_DARK = (36, 38, 42)

# Low-saturation, muted slate-teal telemetry display (no neon cyan glow)
C_SCREEN_BG = (22, 27, 30)
C_SCREEN_FRAME = (38, 42, 47)
C_ENERGY_DIM = (44, 74, 78)
C_ENERGY_MID = (74, 118, 122)
C_ENERGY_BRIGHT = (108, 158, 160)
C_STATUS_AMBER = (146, 120, 64)

C_HOSE_DARK = (32, 35, 39)
C_HOSE_MID = (52, 55, 60)
C_HOSE_HI = (74, 78, 84)
C_ETCH_DARK = (38, 41, 46)


def chamfer_rect(x0: float, z0: float, x1: float, z1: float, c: float) -> list[tuple[float, float]]:
    return [
        (x0 + c, z0),
        (x1 - c, z0),
        (x1, z0 + c),
        (x1, z1 - c),
        (x1 - c, z1),
        (x0 + c, z1),
        (x0, z1 - c),
        (x0, z0 + c),
    ]


def rect_poly(x0: float, z0: float, x1: float, z1: float) -> list[tuple[float, float]]:
    return [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]


def circle_poly(cx: float, cz: float, r: float, segments: int = 24) -> list[tuple[float, float]]:
    return [
        (cx + r * math.cos(2.0 * math.pi * i / segments), cz + r * math.sin(2.0 * math.pi * i / segments))
        for i in range(segments)
    ]


def project_point(wx: float, wz: float, wy: float, scale: int = SS) -> tuple[float, float]:
    sx = (CANVAS_PX * 0.5 + wx * TILE_PX) * scale
    sy = (CANVAS_PX * 0.5 - wz * TILE_PX - wy * ELEV_PX + GROUND_Y_BIAS) * scale
    return (sx, sy)


def shade_rgb(rgb: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    return (
        max(18, min(255, int(round(rgb[0] * factor)))),
        max(18, min(255, int(round(rgb[1] * factor)))),
        max(18, min(255, int(round(rgb[2] * factor)))),
    )


def draw_shaded_polygon(
    base_img: Image.Image,
    pts: Sequence[tuple[float, float]],
    color: tuple[int, int, int],
    grad_strength: float = 0.09,
    grad_mode: str = "diag",
    bevel_light: float = 0.0,
    bevel_dark: float = 0.0,
    seam_color: tuple[int, int, int] | None = None,
    seam_w: float = 1.0,
) -> None:
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x0 = max(0, int(math.floor(min(xs))) - 4)
    y0 = max(0, int(math.floor(min(ys))) - 4)
    x1 = min(base_img.width, int(math.ceil(max(xs))) + 5)
    y1 = min(base_img.height, int(math.ceil(max(ys))) + 5)
    if x1 <= x0 or y1 <= y0:
        return

    w = x1 - x0
    h = y1 - y0
    local_pts = [(px - x0, py - y0) for (px, py) in pts]

    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).polygon(local_pts, fill=255)
    mask_np = np.array(mask, dtype=np.uint8)
    if not np.any(mask_np):
        return

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    if grad_mode == "vert":
        t = yy / max(1.0, float(h - 1))
        factor = (1.0 + grad_strength * 0.48) - (grad_strength * 2.10) * (t ** 1.15)
    else:
        tx = xx / max(1.0, float(w - 1))
        ty = yy / max(1.0, float(h - 1))
        t = 0.52 * tx + 0.48 * ty
        factor = (1.0 + grad_strength) - (2.0 * grad_strength) * t

    patch = np.zeros((h, w, 4), dtype=np.uint8)
    for c_i in range(3):
        patch[:, :, c_i] = np.clip(np.round(color[c_i] * factor), 18, 255).astype(np.uint8)
    patch[:, :, 3] = mask_np
    patch_img = Image.fromarray(patch, mode="RGBA")

    if bevel_light > 0.0 or bevel_dark > 0.0:
        bev_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        bd = ImageDraw.Draw(bev_layer)
        n = len(local_pts)
        bw = max(2, int(round(1.05 * SS)))
        for i in range(n):
            p_a = local_pts[i]
            p_b = local_pts[(i + 1) % n]
            edx = p_b[0] - p_a[0]
            edy = p_b[1] - p_a[1]
            elen = math.hypot(edx, edy)
            if elen < 2.0:
                continue
            mx = 0.5 * (p_a[0] + p_b[0])
            my = 0.5 * (p_a[1] + p_b[1])
            nx_cand, ny_cand = edy / elen, -edx / elen
            tx_pt = int(round(min(w - 1, max(0, mx + nx_cand * 3.0))))
            ty_pt = int(round(min(h - 1, max(0, my + ny_cand * 3.0))))
            if mask_np[ty_pt, tx_pt] > 128:
                nx_cand, ny_cand = -nx_cand, -ny_cand
            dot_light = -(nx_cand * 0.68 + ny_cand * 0.73)
            if dot_light > 0.22 and bevel_light > 0.0:
                hi_col = shade_rgb(color, 1.0 + bevel_light * dot_light)
                bd.line([p_a, p_b], fill=(*hi_col, 195), width=bw)
            elif dot_light < -0.22 and bevel_dark > 0.0:
                dk_col = shade_rgb(color, 1.0 - bevel_dark * (-dot_light))
                bd.line([p_a, p_b], fill=(*dk_col, 195), width=bw)
        bev_arr = np.array(bev_layer, dtype=np.uint8)
        bev_arr[:, :, 3] = np.minimum(bev_arr[:, :, 3], mask_np)
        patch_img = Image.alpha_composite(patch_img, Image.fromarray(bev_arr, mode="RGBA"))

    if seam_color is not None and seam_w > 0.0:
        sd_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(sd_layer).line(
            local_pts + [local_pts[0]],
            fill=(*seam_color, 235),
            width=max(1, int(round(seam_w * SS))),
        )
        patch_img = Image.alpha_composite(patch_img, sd_layer)

    base_img.alpha_composite(patch_img, (x0, y0))


class DecalTop:
    def __init__(
        self,
        poly_xz: Sequence[tuple[float, float]],
        color: tuple[int, int, int],
        outline: tuple[int, int, int] | None = None,
        outline_w: float = 0.8,
        grad: float = 0.04,
        recessed: bool = False,
    ) -> None:
        self.poly_xz = list(poly_xz)
        self.color = color
        self.outline = outline
        self.outline_w = outline_w
        self.grad = grad
        self.recessed = recessed


class Prism3D:
    def __init__(
        self,
        poly_xz: Sequence[tuple[float, float]],
        h0: float,
        h1: float,
        top_color: tuple[int, int, int],
        wall_color: tuple[int, int, int] | None = None,
        seam_color: tuple[int, int, int] | None = C_ETCH_DARK,
        seam_width: float = 0.95,
        top_grad: float = 0.07,
        wall_grad: float = 0.12,
        bevel_light: float = 0.15,
        bevel_dark: float = 0.14,
        casts_ao: bool = True,
        kickplate: bool = True,
    ) -> None:
        self.poly_xz = list(poly_xz)
        self.h0 = h0
        self.h1 = h1
        self.top_color = top_color
        self.wall_color = wall_color if wall_color is not None else shade_rgb(top_color, 0.76)
        self.seam_color = seam_color
        self.seam_width = seam_width
        self.top_grad = top_grad
        self.wall_grad = wall_grad
        self.bevel_light = bevel_light
        self.bevel_dark = bevel_dark
        self.casts_ao = casts_ao
        self.kickplate = kickplate
        self.top_decals: list[DecalTop] = []
        self.wall_decals: list[tuple[int, float, float, float, float, tuple[int, int, int], tuple[int, int, int] | None]] = []

    def add_top(
        self,
        poly_xz: Sequence[tuple[float, float]],
        color: tuple[int, int, int],
        outline: tuple[int, int, int] | None = None,
        outline_w: float = 0.75,
        grad: float = 0.04,
        recessed: bool = False,
    ) -> None:
        self.top_decals.append(DecalTop(poly_xz, color, outline, outline_w, grad, recessed))

    def add_wall(
        self,
        edge_idx: int,
        u0: float,
        v0: float,
        u1: float,
        v1: float,
        color: tuple[int, int, int],
        outline: tuple[int, int, int] | None = None,
    ) -> None:
        self.wall_decals.append((edge_idx, u0, v0, u1, v1, color, outline))


def draw_contact_ao(hi: Image.Image, wpoly: Sequence[tuple[float, float]], h_base: float) -> None:
    if h_base <= 0.01:
        return
    existing_alpha = hi.getchannel("A")
    ao_mask = Image.new("L", (HI_PX, HI_PX), 0)
    pts = [project_point(wx + 0.014, wz - 0.020, h_base) for (wx, wz) in wpoly]
    ImageDraw.Draw(ao_mask).polygon(pts, fill=88)
    ao_mask = ao_mask.filter(ImageFilter.GaussianBlur(radius=3.0 * SS))
    clipped_ao = ImageChops.multiply(ao_mask, existing_alpha)
    ao_layer = Image.new("RGBA", (HI_PX, HI_PX), (14, 16, 20, 0))
    ao_layer.putalpha(clipped_ao)
    hi.alpha_composite(ao_layer)


def render_prism(hi: Image.Image, p: Prism3D) -> None:
    wpoly = p.poly_xz
    if p.casts_ao:
        draw_contact_ao(hi, wpoly, p.h0)

    n = len(wpoly)
    visible_edges: list[tuple[float, int, tuple[float, float], tuple[float, float], tuple[float, float]]] = []
    for i in range(n):
        p0 = wpoly[i]
        p1 = wpoly[(i + 1) % n]
        dx = p1[0] - p0[0]
        dz = p1[1] - p0[1]
        length = math.hypot(dx, dz)
        if length < 1e-6:
            continue
        # For CCW polygon in (x, z), outward normal is (dz, -dx) / length; check winding!
        # chamfer_rect goes: bottom-left -> bottom-right (dx>0, dz=0) -> normal (0, -1) pointing South (-z)!
        nx = dz / length
        nz = -dx / length
        if nz < -1e-4:
            mid_z = 0.5 * (p0[1] + p1[1])
            visible_edges.append((-mid_z, i, p0, p1, (nx, nz)))

    visible_edges.sort(key=lambda item: item[0])

    for _, edge_idx, p0, p1, (nx, nz) in visible_edges:
        light_factor = 1.0 - 0.16 * nx + 0.04 * (-nz)
        face_rgb = shade_rgb(p.wall_color, light_factor)
        quad = [
            project_point(p0[0], p0[1], p.h1),
            project_point(p1[0], p1[1], p.h1),
            project_point(p1[0], p1[1], p.h0),
            project_point(p0[0], p0[1], p.h0),
        ]
        draw_shaded_polygon(
            hi,
            quad,
            face_rgb,
            grad_strength=p.wall_grad,
            grad_mode="vert",
            bevel_light=0.07,
            bevel_dark=0.09,
            seam_color=p.seam_color,
            seam_w=p.seam_width * 0.85,
        )

        if p.kickplate and (p.h1 - p.h0) >= 0.24:
            band_h = p.h0 + 0.042
            band_quad = [
                project_point(p0[0], p0[1], band_h),
                project_point(p1[0], p1[1], band_h),
                project_point(p1[0], p1[1], p.h0),
                project_point(p0[0], p0[1], p.h0),
            ]
            draw_shaded_polygon(
                hi,
                band_quad,
                shade_rgb(face_rgb, 0.72),
                grad_strength=0.04,
                grad_mode="vert",
                seam_color=p.seam_color,
                seam_w=p.seam_width * 0.6,
            )

        wd_draw = ImageDraw.Draw(hi)
        for d_edge, u0, v0, u1, v1, d_col, d_out in p.wall_decals:
            if d_edge != edge_idx:
                continue
            ax0 = p0[0] + (p1[0] - p0[0]) * u0
            az0 = p0[1] + (p1[1] - p0[1]) * u0
            ax1 = p0[0] + (p1[0] - p0[0]) * u1
            az1 = p0[1] + (p1[1] - p0[1]) * u1
            ay0 = p.h0 + (p.h1 - p.h0) * v0
            ay1 = p.h0 + (p.h1 - p.h0) * v1
            d_quad = [
                project_point(ax0, az0, ay1),
                project_point(ax1, az1, ay1),
                project_point(ax1, az1, ay0),
                project_point(ax0, az0, ay0),
            ]
            wd_draw.polygon(d_quad, fill=(*d_col, 255))
            if d_out is not None:
                wd_draw.line(d_quad + [d_quad[0]], fill=(*d_out, 230), width=max(1, int(round(0.70 * SS))))

    roof_pts = [project_point(wx, wz, p.h1) for (wx, wz) in wpoly]
    draw_shaded_polygon(
        hi,
        roof_pts,
        p.top_color,
        grad_strength=p.top_grad,
        grad_mode="diag",
        bevel_light=p.bevel_light,
        bevel_dark=p.bevel_dark,
        seam_color=p.seam_color,
        seam_w=p.seam_width,
    )

    for d in p.top_decals:
        d_pts = [project_point(wx, wz, p.h1) for (wx, wz) in d.poly_xz]
        draw_shaded_polygon(
            hi,
            d_pts,
            d.color,
            grad_strength=d.grad,
            grad_mode="diag",
            bevel_light=0.0 if d.recessed else 0.06,
            bevel_dark=0.10 if d.recessed else 0.04,
            seam_color=d.outline,
            seam_w=d.outline_w if d.outline is not None else 0.0,
        )


def draw_coiled_hose(hi: Image.Image, side: int) -> None:
    """
    Draw armored coiled fast-charging cable loops + docked heavy industrial charging gun nozzle
    on left (-1) or right (+1) flank holster.
    """
    d = ImageDraw.Draw(hi)
    x_anchor = side * 0.255
    x_outer = side * 0.365
    # 3 crisp staggered heavy armored cable loops hanging on the side reel bracket
    for loop_i, (r_z, h_top, h_bot) in enumerate(((0.112, 0.49, 0.17), (0.094, 0.47, 0.195), (0.076, 0.45, 0.22))):
        pts_3d: list[tuple[float, float]] = []
        segs = 30
        for k in range(segs + 1):
            ang = 2.0 * math.pi * k / segs
            wz = -0.025 + r_z * math.cos(ang)
            wy = 0.5 * (h_top + h_bot) + 0.5 * (h_top - h_bot) * math.sin(ang)
            wx = x_anchor + (x_outer - x_anchor) * (0.45 + 0.55 * math.sin(ang * 0.5) ** 2) + side * (loop_i - 1) * 0.013
            pts_3d.append(project_point(wx, wz, wy))
        d.line(pts_3d, fill=(18, 20, 24, 255), width=int(round(4.8 * SS)), joint="curve")
        d.line(pts_3d, fill=(*C_HOSE_MID, 255), width=int(round(2.9 * SS)), joint="curve")
        d.line(pts_3d[: segs // 2], fill=(*C_HOSE_HI, 235), width=int(round(1.15 * SS)), joint="curve")

    # Docked charging gun handle & amber latch collar on front of side holster
    gx0 = side * 0.255
    gx1 = side * 0.328
    if gx0 > gx1:
        gx0, gx1 = gx1, gx0
    gun_quad = [
        project_point(gx0, -0.145, 0.46),
        project_point(gx1, -0.145, 0.46),
        project_point(gx1, -0.145, 0.30),
        project_point(gx0, -0.145, 0.30),
    ]
    d.polygon(gun_quad, fill=(*C_PLINTH_DARK, 255), outline=(74, 80, 88, 255))
    latch_quad = [
        project_point(gx0 + 0.012, -0.148, 0.43),
        project_point(gx1 - 0.012, -0.148, 0.43),
        project_point(gx1 - 0.012, -0.148, 0.39),
        project_point(gx0 + 0.012, -0.148, 0.39),
    ]
    d.polygon(latch_quad, fill=(*C_HAZARD_GOLD, 255))


def draw_front_display_and_details(hi: Image.Image) -> None:
    """
    Crisp front-face clean-energy telemetry screen, 3-bar cyan charge meter, lightning glyph,
    and status indicator LEDs on the vertical south face of the ceramic tower.
    """
    d = ImageDraw.Draw(hi)

    # Tower south face lies at z = -0.215, x in [-0.20, +0.20], h in [0.24, 0.80]
    zf = -0.216

    def q_front(x0: float, h0: float, x1: float, h1: float) -> list[tuple[float, float]]:
        return [
            project_point(x0, zf, h1),
            project_point(x1, zf, h1),
            project_point(x1, zf, h0),
            project_point(x0, zf, h0),
        ]

    # Recessed dark gunmetal instrument bezel
    draw_shaded_polygon(
        hi,
        q_front(-0.145, 0.41, 0.145, 0.72),
        C_SCREEN_FRAME,
        grad_strength=0.06,
        grad_mode="vert",
        bevel_dark=0.14,
        seam_color=(26, 29, 34),
        seam_w=0.9,
    )
    # Tempered dark-teal telemetry glass screen
    draw_shaded_polygon(
        hi,
        q_front(-0.122, 0.445, 0.122, 0.695),
        C_SCREEN_BG,
        grad_strength=0.08,
        grad_mode="diag",
        seam_color=(48, 68, 76),
        seam_w=0.7,
    )

    # Diagonal glass reflection slash
    refl = [
        project_point(-0.105, zf, 0.685),
        project_point(-0.045, zf, 0.685),
        project_point(-0.112, zf, 0.560),
        project_point(-0.112, zf, 0.625),
    ]
    d.polygon(refl, fill=(64, 96, 108, 95))

    # 3 Horizontal segmented clean-energy charge bars (right side of screen)
    bar_colors = [C_ENERGY_MID, C_ENERGY_MID, C_ENERGY_BRIGHT]
    for bi, bcol in enumerate(bar_colors):
        bh0 = 0.472 + bi * 0.064
        bh1 = bh0 + 0.042
        bx1 = 0.098 if bi < 2 else 0.076
        d.polygon(q_front(-0.012, bh0, 0.098, bh1), fill=(28, 52, 58, 255))
        d.polygon(q_front(-0.012, bh0, bx1, bh1), fill=(*bcol, 255))
        # Subtle soft top edge on active bar
        d.line(
            [project_point(-0.010, zf, bh1 - 0.006), project_point(bx1 - 0.004, zf, bh1 - 0.006)],
            fill=(136, 182, 184, 175),
            width=max(1, int(round(0.75 * SS))),
        )

    # Crisp clean-energy lightning bolt glyph (left side of screen)
    bolt_xz_h = [
        (-0.052, 0.662),
        (-0.096, 0.572),
        (-0.064, 0.572),
        (-0.082, 0.482),
        (-0.030, 0.586),
        (-0.062, 0.586),
    ]
    bolt_pts = [project_point(bx, zf, bh) for (bx, bh) in bolt_xz_h]
    d.polygon(bolt_pts, fill=(*C_ENERGY_BRIGHT, 255))

    # Lower front dual coupler socket bay (h in [0.265, 0.375])
    draw_shaded_polygon(
        hi,
        q_front(-0.140, 0.265, 0.140, 0.375),
        C_PLINTH_DARK,
        grad_strength=0.05,
        grad_mode="vert",
        seam_color=(58, 63, 70),
        seam_w=0.8,
    )
    # Two heavy circular/octagonal high-voltage quick-disconnect ports + copper bus collars
    for px_c in (-0.068, 0.068):
        p_center = project_point(px_c, zf, 0.320)
        r_outer = int(round(10.5 * SS))
        r_mid = int(round(7.2 * SS))
        r_core = int(round(3.6 * SS))
        d.ellipse(
            [p_center[0] - r_outer, p_center[1] - r_outer, p_center[0] + r_outer, p_center[1] + r_outer],
            fill=(*C_STEEL_TOP, 255),
            outline=(22, 24, 28, 255),
            width=int(round(1.0 * SS)),
        )
        d.ellipse(
            [p_center[0] - r_mid, p_center[1] - r_mid, p_center[0] + r_mid, p_center[1] + r_mid],
            fill=(*C_COPPER_MUTED, 255),
        )
        d.ellipse(
            [p_center[0] - r_core, p_center[1] - r_core, p_center[0] + r_core, p_center[1] + r_core],
            fill=(18, 22, 26, 255),
        )

    # Small status LED dots above bezel (cyan online + muted amber grid-sync)
    for lx, lcol in ((-0.115, C_ENERGY_BRIGHT), (-0.082, C_ENERGY_MID), (0.112, C_STATUS_AMBER)):
        lp = project_point(lx, zf, 0.752)
        lr = int(round(2.4 * SS))
        d.ellipse([lp[0] - lr, lp[1] - lr, lp[0] + lr, lp[1] + lr], fill=(*lcol, 255))


def apply_black_outline_and_clean_alpha(hi_img: Image.Image, outline_px_512: float = 4.0) -> Image.Image:
    arr_hi = np.array(hi_img, dtype=np.uint8)
    alpha_np = arr_hi[:, :, 3]

    # Fast separable 2D max-pooling dilation in NumPy (~0.15s instead of 12s PIL MaxFilter)
    radius_hi = max(1, int(round(outline_px_512 * SS)))
    pad_a = np.pad(alpha_np, radius_hi, mode="constant", constant_values=0)
    h, w = alpha_np.shape
    horiz = np.zeros_like(pad_a)
    win = 2 * radius_hi + 1
    for dx in range(win):
        horiz[:, radius_hi : radius_hi + w] = np.maximum(horiz[:, radius_hi : radius_hi + w], pad_a[:, dx : dx + w])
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
    premult_reshaped = premult.reshape(CANVAS_PX, SS, CANVAS_PX, SS, 4).mean(axis=(1, 3))

    final = np.zeros((CANVAS_PX, CANVAS_PX, 4), dtype=np.uint8)
    fin_a = np.clip(np.round(premult_reshaped[:, :, 3]), 0, 255).astype(np.uint8)
    fin_a = np.where(fin_a < 24, 0, fin_a).astype(np.uint8)
    opaque_mask = fin_a == 255
    semi_mask = (fin_a > 0) & (fin_a < 255)

    denom = np.where(premult_reshaped[:, :, 3:4] > 1e-3, premult_reshaped[:, :, 3:4] / 255.0, 1.0)
    unpremult_rgb = np.clip(np.round(premult_reshaped[:, :, :3] / denom), 0, 255).astype(np.uint8)

    final[opaque_mask, :3] = unpremult_rgb[opaque_mask]
    final[semi_mask, :3] = 0
    final[:, :, 3] = fin_a
    return Image.fromarray(final, mode="RGBA")


def build_and_render_charger() -> Image.Image:
    """
    Build layered 3D geometry strictly ordered back-to-front / bottom-to-top for 1x1 footprint:
      Tile ground footprint in world units is [-0.50, +0.50] x [-0.50, +0.50].
      Base plinth occupies [-0.43, +0.43] x [-0.39, +0.39] so it sits solidly inside the 1x1 cell
      with clean breathing room for cables radiating to all 8 surrounding cells.
    """
    hi = Image.new("RGBA", (HI_PX, HI_PX), (0, 0, 0, 0))

    # 1. Grounded Heavy Octagonal Anchor Baseplate (h: 0.00 -> 0.10), symmetric [-0.42, +0.42] centered on tile (0, 0)
    plinth = Prism3D(
        chamfer_rect(-0.42, -0.42, 0.42, 0.42, 0.11),
        h0=0.00,
        h1=0.10,
        top_color=C_PLINTH_TOP,
        wall_color=C_PLINTH_WALL,
        seam_color=(24, 26, 30),
        seam_width=1.05,
        top_grad=0.07,
        wall_grad=0.11,
        bevel_light=0.12,
        casts_ao=False,
        kickplate=False,
    )
    # 4 corner anchor bolt pockets + recessed side cable trench channels (like DMS_CommandTransmitter)
    for bx in (-0.35, 0.27):
        for bz in (-0.34, 0.27):
            plinth.add_top(rect_poly(bx, bz, bx + 0.08, bz + 0.07), C_PLINTH_DARK, recessed=True)
            plinth.add_top(circle_poly(bx + 0.04, bz + 0.035, 0.018, 12), C_TITANIUM, grad=0.0)

    # Recessed floor busbar trenches on left & right wings of the octagonal baseplate
    for side in (-1, 1):
        tx0, tx1 = (-0.395, -0.325) if side < 0 else (0.325, 0.395)
        plinth.add_top(rect_poly(tx0, -0.19, tx1, 0.19), (24, 26, 30), outline=(44, 48, 54), outline_w=0.55, recessed=True)
        # Dual steel conduit ribs running through trench
        plinth.add_top(rect_poly(tx0 + 0.014, -0.17, tx0 + 0.028, 0.17), C_STEEL_MID, grad=0.0)
        plinth.add_top(rect_poly(tx1 - 0.028, -0.17, tx1 - 0.014, 0.17), C_STEEL_TOP, grad=0.0)

    # Fine muted hazard warning strip along south & north deck lips (signaling 3x3 active charging zone)
    for hz_z0, hz_z1 in ((-0.385, -0.325), (0.325, 0.385)):
        plinth.add_top(rect_poly(-0.24, hz_z0, 0.24, hz_z1), C_HAZARD_DARK, outline=(52, 56, 62), outline_w=0.6, grad=0.0)
        sx = -0.225
        while sx < 0.215:
            xa = sx
            xb = min(sx + 0.038, 0.225)
            sk = 0.026
            plinth.add_top(
                [
                    (xa, hz_z0 + 0.008),
                    (xb, hz_z0 + 0.008),
                    (min(xb + sk, 0.23), hz_z1 - 0.008),
                    (min(xa + sk, 0.23), hz_z1 - 0.008),
                ],
                C_HAZARD_GOLD,
                grad=0.0,
            )
            sx += 0.074
    # Front baseplate vent slots on south wall (edge 0 of chamfer_rect)
    for vu in (0.16, 0.38, 0.60, 0.76):
        plinth.add_wall(0, vu, 0.24, vu + 0.11, 0.66, (20, 22, 25))
    render_prism(hi, plinth)

    # 2. North Rear Transformer & Heat-Sink Fin Pack (drawn before main tower so tower occludes it cleanly)
    rear_pack = Prism3D(
        chamfer_rect(-0.23, 0.08, 0.23, 0.33, 0.05),
        h0=0.10,
        h1=0.66,
        top_color=C_STEEL_MID,
        wall_color=C_STEEL_WALL,
        seam_color=C_ETCH_DARK,
        seam_width=0.95,
        top_grad=0.08,
        bevel_light=0.13,
    )
    for fx in np.linspace(-0.17, 0.14, 6):
        rear_pack.add_top(rect_poly(float(fx), 0.13, float(fx) + 0.028, 0.29), C_PLINTH_DARK, recessed=True)
    render_prism(hi, rear_pack)

    # 3. Omnidirectional 4-Way Power Distribution Manifold Ring (h: 0.10 -> 0.24)
    manifold = Prism3D(
        chamfer_rect(-0.33, -0.28, 0.33, 0.26, 0.08),
        h0=0.10,
        h1=0.24,
        top_color=C_STEEL_TOP,
        wall_color=C_STEEL_WALL,
        seam_color=C_ETCH_DARK,
        seam_width=1.0,
        top_grad=0.09,
        wall_grad=0.13,
        bevel_light=0.16,
    )
    # Recessed dark steel bus pockets + thin copper terminal strips on East/West/South manifold junctions
    manifold.add_top(rect_poly(-0.31, -0.09, -0.24, 0.09), C_PLINTH_DARK, outline=C_ETCH_DARK, outline_w=0.6, recessed=True)
    manifold.add_top(rect_poly(-0.295, -0.06, -0.272, 0.06), C_COPPER_MUTED, grad=0.0)
    manifold.add_top(rect_poly(0.24, -0.09, 0.31, 0.09), C_PLINTH_DARK, outline=C_ETCH_DARK, outline_w=0.6, recessed=True)
    manifold.add_top(rect_poly(0.272, -0.06, 0.295, 0.06), C_COPPER_MUTED, grad=0.0)
    manifold.add_wall(0, 0.12, 0.32, 0.26, 0.68, C_PLINTH_DARK, C_ETCH_DARK)
    manifold.add_wall(0, 0.74, 0.32, 0.88, 0.68, C_PLINTH_DARK, C_ETCH_DARK)
    render_prism(hi, manifold)

    # 4. Left & Right Side Gunmetal Cable Holster Brackets + Coiled Heavy Fast-Charge Hoses
    for side in (-1, 1):
        x0 = -0.345 if side < 0 else 0.225
        x1 = -0.225 if side < 0 else 0.345
        holster = Prism3D(
            chamfer_rect(x0, -0.135, x1, 0.105, 0.028),
            h0=0.24,
            h1=0.54,
            top_color=C_STEEL_MID,
            wall_color=C_PLINTH_WALL,
            seam_color=C_ETCH_DARK,
            seam_width=0.9,
            bevel_light=0.14,
            kickplate=False,
        )
        # Cold-steel saddle clamp (no loud cyan or bright brass blocks on side brackets)
        holster.add_top(
            rect_poly(x0 + 0.024, -0.095, x1 - 0.024, 0.065),
            C_PLINTH_DARK,
            outline=(58, 63, 70),
            outline_w=0.6,
            recessed=True,
        )
        holster.add_top(
            rect_poly(x0 + 0.038, -0.058, x1 - 0.038, 0.028),
            C_STEEL_TOP,
            grad=0.0,
        )
        render_prism(hi, holster)
        draw_coiled_hose(hi, side)

    # 5. Main Matte Slate-Steel Fast-Charge Pylon Core (h: 0.24 -> 0.82)
    tower = Prism3D(
        chamfer_rect(-0.225, -0.215, 0.225, 0.165, 0.045),
        h0=0.24,
        h1=0.82,
        top_color=C_CERAMIC_TOP,
        wall_color=C_CERAMIC_WALL,
        seam_color=(44, 48, 54),
        seam_width=1.0,
        top_grad=0.07,
        wall_grad=0.12,
        bevel_light=0.14,
        bevel_dark=0.14,
    )
    tower.add_top(
        chamfer_rect(-0.175, -0.165, 0.175, 0.115, 0.03),
        C_STEEL_DARK,
        outline=(56, 60, 66),
        outline_w=0.75,
        recessed=True,
    )
    render_prism(hi, tower)

    # Render front screen, 3-bar clean energy meter, lightning glyph & dual quick-coupler ports
    draw_front_display_and_details(hi)

    # 6. Armored Overhanging Weather Hood & Industrial Inverter Louver Crown (h: 0.82 -> 0.93)
    hood = Prism3D(
        chamfer_rect(-0.250, -0.245, 0.250, 0.195, 0.055),
        h0=0.82,
        h1=0.93,
        top_color=C_CERAMIC_TOP,
        wall_color=C_CERAMIC_SHADE,
        seam_color=(42, 46, 52),
        seam_width=1.0,
        top_grad=0.08,
        wall_grad=0.11,
        bevel_light=0.15,
        bevel_dark=0.15,
        kickplate=False,
    )
    # Restrained dark gunmetal trim slot along hood fascia (only a tiny muted indicator pip, no neon light bar)
    hood.add_wall(0, 0.14, 0.34, 0.86, 0.58, C_PLINTH_DARK, (54, 58, 64))
    hood.add_wall(0, 0.42, 0.38, 0.58, 0.54, C_ENERGY_MID, None)
    hood.add_wall(7, 0.24, 0.34, 0.76, 0.58, C_PLINTH_DARK, None)
    hood.add_wall(1, 0.24, 0.34, 0.76, 0.58, C_PLINTH_DARK, None)

    # Crown roof machined armor plate
    hood.add_top(
        chamfer_rect(-0.198, -0.192, 0.198, 0.142, 0.038),
        C_CERAMIC_MID,
        outline=(84, 89, 96),
        outline_w=0.75,
        recessed=True,
    )
    # Left-side recessed inverter exhaust louver grille (4 crisp horizontal dark vent slots)
    hood.add_top(
        rect_poly(-0.155, -0.145, 0.025, 0.095),
        (96, 101, 108),
        outline=(66, 70, 76),
        outline_w=0.65,
        recessed=True,
    )
    for lz in (-0.118, -0.062, -0.006, 0.050):
        hood.add_top(rect_poly(-0.135, lz, 0.005, lz + 0.026), (26, 28, 32), recessed=True)

    # Right-side dark steel service hatch with narrow subdued status slit
    hood.add_top(
        chamfer_rect(0.052, -0.145, 0.158, 0.095, 0.018),
        C_STEEL_TOP,
        outline=(48, 52, 58),
        outline_w=0.7,
    )
    hood.add_top(
        rect_poly(0.084, -0.112, 0.126, 0.062),
        (24, 28, 31),
        outline=(42, 47, 52),
        outline_w=0.55,
        recessed=True,
    )
    hood.add_top(rect_poly(0.097, -0.082, 0.113, 0.032), C_ENERGY_MID, grad=0.0)

    # Subtle dark steel serial plate on crown roof instead of bright yellow bar
    hood.add_top(rect_poly(-0.155, -0.175, -0.045, -0.156), C_STEEL_DARK, grad=0.0)

    # 4 corner titanium hex bolts on roof
    for rx in (-0.172, 0.172):
        for rz in (-0.165, 0.115):
            hood.add_top(circle_poly(rx, rz, 0.014, 10), (78, 82, 88), grad=0.0)

    render_prism(hi, hood)

    return apply_black_outline_and_clean_alpha(hi, outline_px_512=4.0)


def make_menu_icon(sprite: Image.Image) -> Image.Image:
    arr = np.array(sprite)
    ys, xs = np.where(arr[:, :, 3] > 0)
    x0, x1 = int(xs.min()), int(xs.max())
    y0, y1 = int(ys.min()), int(ys.max())
    crop = sprite.crop((x0, y0, x1 + 1, y1 + 1))

    icon_sz = 256
    target_max = 224
    cw, ch = crop.size
    scale = target_max / max(cw, ch)
    nw = max(1, int(round(cw * scale)))
    nh = max(1, int(round(ch * scale)))

    c_arr = np.array(crop, dtype=np.float32)
    a = c_arr[:, :, 3:4] / 255.0
    pm = np.concatenate([c_arr[:, :, :3] * a, c_arr[:, :, 3:4]], axis=2)
    pm_imgs = [Image.fromarray(pm[:, :, ch_i], mode="F").resize((nw, nh), Image.Resampling.BICUBIC) for ch_i in range(4)]
    pm_out = np.stack([np.array(im) for im in pm_imgs], axis=2)

    out_arr = np.zeros((nh, nw, 4), dtype=np.uint8)
    fin_a = np.clip(np.round(pm_out[:, :, 3]), 0, 255).astype(np.uint8)
    fin_a = np.where(fin_a < 20, 0, fin_a).astype(np.uint8)
    opaque = fin_a == 255
    semi = (fin_a > 0) & (fin_a < 255)
    denom = np.where(pm_out[:, :, 3:4] > 1e-3, pm_out[:, :, 3:4] / 255.0, 1.0)
    rgb = np.clip(np.round(pm_out[:, :, :3] / denom), 0, 255).astype(np.uint8)
    out_arr[opaque, :3] = rgb[opaque]
    out_arr[semi, :3] = 0
    out_arr[:, :, 3] = fin_a

    canvas = Image.new("RGBA", (icon_sz, icon_sz), (0, 0, 0, 0))
    canvas.paste(Image.fromarray(out_arr, mode="RGBA"), ((icon_sz - nw) // 2, (icon_sz - nh) // 2))
    return canvas


def analyze_metrics(img: Image.Image) -> dict:
    arr = np.array(img)
    alpha = arr[:, :, 3]
    rgb = arr[:, :, :3]
    trans_nonzero = int(np.sum((alpha == 0) & (rgb.max(axis=2) > 0)))
    semi_nonblack = int(np.sum((alpha > 0) & (alpha < 255) & (rgb.max(axis=2) > 0)))
    ys, xs = np.where(alpha > 0)
    bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
    return {
        "size": list(img.size),
        "bbox": bbox,
        "span": [bbox[2] - bbox[0] + 1, bbox[3] - bbox[1] + 1],
        "coverage_pct": round(float(np.mean(alpha > 0) * 100.0), 2),
        "transparent_rgb_nonzero": trans_nonzero,
        "semitransparent_nonblack": semi_nonblack,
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
    board_w, board_h = 1980, 960
    board = Image.new("RGBA", (board_w, board_h), (24, 27, 32, 255))
    draw = ImageDraw.Draw(board)
    f_title = load_font(25)
    f_sub = load_font(17)
    f_small = load_font(14)

    draw.text(
        (36, 22),
        "新能源充电桩 (AyameICCT_NewEnergyCharger) · 1x1 占地 + 3x3 连线快充范围与 DMS 家族质感 QA",
        fill=(236, 240, 246, 255),
        font=f_title,
    )
    draw.text(
        (36, 58),
        "规格: 512x512 RGBA | <size>(1, 1)</size> | <drawSize>(1.45, 1.45)</drawSize> | 周边 3x3 零废料多机位连线充电 | BC7 零白边",
        fill=(158, 168, 182, 255),
        font=f_sub,
    )

    # Panel 1: 3x3 World Grid Simulation (128 px per tile -> 384x384 + margin = 512x512)
    p1_x, p1_y = 36, 108
    grid_sz = 540  # 3x3 tiles at 160 px/tile + 30 px border
    t_px = 160
    pad = 30
    scene = Image.new("RGBA", (grid_sz, grid_sz), (58, 56, 53, 255))
    sd = ImageDraw.Draw(scene)
    for gx in range(3):
        for gz in range(3):
            sh = 65 if (gx + gz) % 2 == 0 else 58
            x0 = pad + gx * t_px
            y0 = pad + gz * t_px
            sd.rectangle([x0, y0, x0 + t_px - 1, y0 + t_px - 1], fill=(sh, sh - 2, sh - 4, 255))
            # Subtle cyan-green 3x3 charging range tint
            if (gx, gz) == (1, 1):
                sd.rectangle([x0 + 2, y0 + 2, x0 + t_px - 3, y0 + t_px - 3], outline=(92, 236, 148, 225), width=3)
            else:
                sd.rectangle([x0 + 2, y0 + 2, x0 + t_px - 3, y0 + t_px - 3], outline=(82, 206, 214, 120), width=2)

    center_px = (pad + int(1.5 * t_px), pad + int(1.5 * t_px))

    # Load actual StarCCT mechs to place around 3x3 zone with simulated charging cables
    dog_p = REPO_ROOT / "Textures/Things/Pawn/Mech/RoboDog/RoboDog_east.png"
    pike_p = REPO_ROOT / "Textures/Things/Pawn/Mech/IndustrialPikeman/BlackIron_west.png"
    pike_fb = REPO_ROOT / "Textures/Things/Pawn/Mech/IndustrialPikeman/BlackIron_east.png"
    sold_b = REPO_ROOT / "Textures/Things/Pawn/Mech/HumanoidSoldier/Body_north.png"
    sold_h = REPO_ROOT / "Textures/Things/Pawn/Mech/HumanoidSoldier/Head_north.png"
    rig_n = REPO_ROOT / "Textures/Things/Item/Equipment/Apparel/TacticalCommsRig/Rig_Male_north.png"
    helm_n = REPO_ROOT / "Textures/Things/Item/Equipment/Apparel/TacticalFastHelmet/Helmet_north.png"

    units_to_draw: list[tuple[int, Image.Image, tuple[int, int]]] = []
    if dog_p.exists():
        d_im = Image.open(dog_p).convert("RGBA")
        sz = int(round(1.25 * t_px))
        units_to_draw.append((0, d_im.resize((sz, sz), Image.Resampling.LANCZOS), (pad + int(0.5 * t_px), pad + int(0.5 * t_px))))
    if pike_fb.exists():
        p_im = Image.open(pike_fb).convert("RGBA").transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        sz = int(round(2.05 * t_px))
        units_to_draw.append((1, p_im.resize((sz, sz), Image.Resampling.LANCZOS), (pad + int(2.5 * t_px), pad + int(1.5 * t_px))))
    if sold_b.exists() and sold_h.exists():
        sb = Image.open(sold_b).convert("RGBA")
        sh_im = Image.open(sold_h).convert("RGBA")
        dy = -round(0.34 / 1.5 * 512)
        comp_s = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
        comp_s.alpha_composite(sb)
        for ov_p, shift_y in ((sh_im, dy), (Image.open(helm_n).convert("RGBA") if helm_n.exists() else None, dy), (Image.open(rig_n).convert("RGBA") if rig_n.exists() else None, 0)):
            if ov_p is not None:
                tmp = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
                tmp.paste(ov_p, (0, shift_y))
                comp_s.alpha_composite(tmp)
        sz = int(round(1.5 * t_px))
        units_to_draw.append((2, comp_s.resize((sz, sz), Image.Resampling.LANCZOS), (pad + int(1.5 * t_px), pad + int(2.5 * t_px))))

    # Draw charging cables from center hub to surrounding mechs
    cable_layer = Image.new("RGBA", (grid_sz, grid_sz), (0, 0, 0, 0))
    cd = ImageDraw.Draw(cable_layer)
    hub_pt = (center_px[0], center_px[1] + 10)
    for _, _, u_pt in units_to_draw:
        mid_pt = ((hub_pt[0] + u_pt[0]) // 2, (hub_pt[1] + u_pt[1]) // 2 + 14)
        cd.line([hub_pt, mid_pt, u_pt], fill=(22, 25, 30, 235), width=8, joint="curve")
        cd.line([hub_pt, mid_pt, u_pt], fill=(74, 82, 92, 245), width=4, joint="curve")
        cd.line([hub_pt, mid_pt, u_pt], fill=(122, 224, 226, 170), width=1, joint="curve")

    # Sort back-to-front by Y
    charger_draw_px = int(round(DRAW_TILES * t_px))
    charger_scaled = sprite.resize((charger_draw_px, charger_draw_px), Image.Resampling.LANCZOS)

    for order_idx, u_im, u_pt in units_to_draw:
        if u_pt[1] < center_px[1]:
            scene.alpha_composite(u_im, (u_pt[0] - u_im.width // 2, u_pt[1] - u_im.height // 2))
    scene.alpha_composite(cable_layer)
    scene.alpha_composite(
        charger_scaled,
        (center_px[0] - charger_draw_px // 2, center_px[1] - charger_draw_px // 2),
    )
    for order_idx, u_im, u_pt in units_to_draw:
        if u_pt[1] >= center_px[1]:
            scene.alpha_composite(u_im, (u_pt[0] - u_im.width // 2, u_pt[1] - u_im.height // 2))

    board.paste(scene, (p1_x, p1_y))
    draw.rectangle([p1_x, p1_y, p1_x + grid_sz, p1_y + grid_sz], outline=(90, 98, 112, 255), width=2)
    draw.text((p1_x + 6, p1_y + grid_sz + 10), "3x3 充电范围模拟 (绿框=1x1 占地，青框=周边 8 格连线充电位)", fill=(226, 232, 240, 255), font=f_sub)

    # Panel 2: Full 512x512 Checkerboard Close-up with 1x1 Footprint Overlay
    p2_x, p2_y = p1_x + grid_sz + 32, 108
    ck512 = make_checker(512, 512, 16)
    # Draw exact 1x1 tile boundary inside 1.45x1.45 512px canvas
    ov = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    half_t = TILE_PX * 0.5
    od.rectangle(
        [256 - half_t, 256 - half_t, 256 + half_t, 256 + half_t],
        outline=(92, 238, 132, 195),
        width=2,
    )
    ck512.alpha_composite(ov)
    ck512.alpha_composite(sprite)
    board.paste(ck512, (p2_x, p2_y))
    draw.rectangle([p2_x, p2_y, p2_x + 512, p2_y + 512], outline=(90, 98, 112, 255), width=2)
    draw.text((p2_x + 4, p2_y + 522), "512x512 原图 + 绿框 1x1 占地校准 (底座稳落格内)", fill=(226, 232, 240, 255), font=f_sub)

    # Panel 3 (right column): MenuIcon (256x256), In-game 1x scale (93x93 at 64px/tile), and Family Lineup
    p3_x = p2_x + 512 + 32
    ck_icon = make_checker(256, 256, 16)
    ck_icon.alpha_composite(menu_icon)
    board.paste(ck_icon, (p3_x, 108))
    draw.rectangle([p3_x, 108, p3_x + 256, 108 + 256], outline=(112, 188, 238, 255), width=2)
    draw.text((p3_x + 6, 108 + 264), "MenuIcon (256x256)", fill=(176, 216, 246, 255), font=f_small)

    # 64px/tile actual normal zoom preview
    p3b_x = p3_x + 256 + 24
    ck_real = make_checker(256, 256, 16)
    rd = ImageDraw.Draw(ck_real)
    rd.rectangle([128 - 32, 128 - 32, 128 + 32, 128 + 32], outline=(92, 238, 132, 160), width=1)
    real_px = int(round(64 * DRAW_TILES))  # 93x93
    ck_real.alpha_composite(sprite.resize((real_px, real_px), Image.Resampling.LANCZOS), (128 - real_px // 2, 128 - real_px // 2))
    board.paste(ck_real, (p3b_x, 108))
    draw.rectangle([p3b_x, 108, p3b_x + 256, 108 + 256], outline=(82, 90, 104, 255), width=2)
    draw.text((p3b_x + 6, 108 + 264), f"64px/格 标准缩放实寸 ({real_px}x{real_px})", fill=(176, 186, 198, 255), font=f_small)

    # Family lineup next to TacticalCommandBench_north & DMS_CommandTransmitter
    fam_y = 414
    fam_w, fam_h = 536, 236
    ck_fam = make_checker(fam_w, fam_h, 16)
    bench_p = REPO_ROOT / "Textures/Things/Building/TacticalCommandBench/TacticalCommandBench_north.png"
    dms_tx_p = REPO_ROOT / "Ref/DMS-Core/1.7/Textures/Things/Building/DMS_CommandTransmitter.png"
    if bench_p.exists():
        b_im = Image.open(bench_p).convert("RGBA").resize((220, 220), Image.Resampling.LANCZOS)
        ck_fam.alpha_composite(b_im, (8, 8))
    ch_fam = sprite.resize((120, 120), Image.Resampling.LANCZOS)
    ck_fam.alpha_composite(ch_fam, (238, 62))
    if dms_tx_p.exists():
        tx_im = Image.open(dms_tx_p).convert("RGBA").resize((124, 124), Image.Resampling.LANCZOS)
        ck_fam.alpha_composite(tx_im, (388, 58))
    board.paste(ck_fam, (p3_x, fam_y))
    draw.rectangle([p3_x, fam_y, p3_x + fam_w, fam_y + fam_h], outline=(82, 90, 104, 255), width=2)
    draw.text((p3_x + 6, fam_y + fam_h + 8), "同屏质感对照: 战术司令总台 (3x2) | 新能源充电桩 (1x1) | DMS 1x1 信标", fill=(176, 186, 198, 255), font=f_small)

    return board


def main() -> None:
    DRAFT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_TEX_DIR.mkdir(parents=True, exist_ok=True)

    sprite = build_and_render_charger()
    out_path = OUT_TEX_DIR / "NewEnergyCharger.png"
    sprite.save(out_path, format="PNG")
    m_main = analyze_metrics(sprite)
    assert m_main["transparent_rgb_nonzero"] == 0, "transparent_rgb_nonzero != 0"
    assert m_main["semitransparent_nonblack"] == 0, "semitransparent_nonblack != 0"
    h_main_1 = hashlib.sha256(out_path.read_bytes()).hexdigest()

    menu_icon = make_menu_icon(sprite)
    icon_path = OUT_TEX_DIR / "NewEnergyCharger_MenuIcon.png"
    menu_icon.save(icon_path, format="PNG")
    m_icon = analyze_metrics(menu_icon)
    assert m_icon["transparent_rgb_nonzero"] == 0, "icon transparent_rgb_nonzero != 0"
    assert m_icon["semitransparent_nonblack"] == 0, "icon semitransparent_nonblack != 0"
    h_icon_1 = hashlib.sha256(icon_path.read_bytes()).hexdigest()

    # Determinism check
    sprite_2 = build_and_render_charger()
    tmp_p = DRAFT_DIR / "_det_check.png"
    sprite_2.save(tmp_p, format="PNG")
    h_main_2 = hashlib.sha256(tmp_p.read_bytes()).hexdigest()
    tmp_p.unlink()
    assert h_main_1 == h_main_2, "Determinism mismatch!"

    qa_board = build_qa_board(sprite, menu_icon)
    qa_path = DRAFT_DIR / "Charger_Showcase_and_3x3_QA.png"
    qa_board.save(qa_path, format="PNG")

    report = {
        "version": "v1-dms-clean-energy-pylon",
        "determinism_verified": True,
        "sha256": {
            out_path.name: h_main_1,
            icon_path.name: h_icon_1,
        },
        "metrics": {
            out_path.name: m_main,
            icon_path.name: m_icon,
        },
    }
    (DRAFT_DIR / "texture_metrics.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
