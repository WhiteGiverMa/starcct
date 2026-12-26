#!/usr/bin/env python3
"""
Procedural generator v2 for AyameICCT_TacticalCommandBench (战术装配与司令总台).
Eliminates flat plastic/toy look in favor of authentic DMS industrial metal & matte ceramic armor:
  - Restrained low-saturation gunmetal / cold-steel / titanium-white palette
  - Planar directional metallic gradients, 1px machined bevel highlights & recessed cavity shadows
  - Contact ambient-occlusion (AO) shadows grounding upper modules onto the steel chassis
  - Fine high-density muted hazard striping, multi-tier crimson optical slit bus, rotary-joint CNC arm,
    and flush tactical blade-array comms module.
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
DRAFT_DIR = REPO_ROOT / "Assets/draft/tactical_command_bench"
OUT_TEX_DIR = REPO_ROOT / "Textures/Things/Building/TacticalCommandBench"

CANVAS_PX = 512
SS = 4  # 2048x2048 internal supersampling -> 512x512 output
HI_PX = CANVAS_PX * SS
TILE_PX = 128.0
ELEV_PX = 60.0
GROUND_Y_BIAS = 0.0  # h=0 baseplate sits strictly centered on footprint cells; tall upper towers extend naturally above north edge

# Authentic DMS low-saturation industrial metal & matte ceramic palette
C_PLINTH_TOP = (56, 59, 64)
C_PLINTH_WALL = (38, 41, 45)

C_BENCH_TOP = (96, 100, 106)
C_BENCH_DECK = (79, 83, 89)
C_BENCH_WALL = (72, 76, 82)
C_BENCH_CAVITY = (43, 46, 51)
C_RAIL_STEEL = (134, 140, 148)
C_RAIL_DARK = (62, 66, 72)

C_TOWER_TOP = (239, 242, 245)
C_TOWER_RECESSED = (224, 229, 235)
C_TOWER_ETCH = (204, 210, 218)
C_TOWER_WALL = (192, 198, 206)
C_TOWER_RIVET = (176, 183, 192)

C_GANTRY_STEEL = (116, 121, 128)
C_GANTRY_WALL = (82, 86, 93)
C_ARM_TITANIUM = (154, 160, 168)
C_ARM_GUNMETAL = (66, 70, 77)
C_ARM_AMBER = (178, 134, 58)  # muted anodized industrial amber accent

C_HAZARD_GOLD = (186, 152, 58)  # desaturated DMS industrial warning yellow
C_HAZARD_DARK = (38, 40, 44)

C_VENT_DARK = (26, 28, 32)
C_OPTIC_HOUSING = (28, 30, 34)
C_OPTIC_CRIMSON_DIM = (138, 34, 42)
C_OPTIC_CRIMSON_CORE = (226, 62, 70)
C_OPTIC_CRIMSON_HOT = (252, 148, 152)

C_CONSOLE_SCREEN = (25, 34, 40)
C_CONSOLE_TEAL_DIM = (52, 108, 126)
C_CONSOLE_TEAL_LINE = (114, 188, 208)

C_CABLE_BASE = (102, 106, 112)
C_CABLE_HI = (132, 137, 144)
C_CABLE_DARK = (54, 57, 62)

C_ETCH_DARK = (46, 49, 54)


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


def circle_poly(cx: float, cz: float, r: float, segments: int = 20) -> list[tuple[float, float]]:
    pts = []
    for i in range(segments):
        ang = 2.0 * math.pi * i / segments
        pts.append((cx + r * math.cos(ang), cz + r * math.sin(ang)))
    return pts


def capsule_poly(x0: float, z0: float, x1: float, z1: float, r: float, segs: int = 10) -> list[tuple[float, float]]:
    dx = x1 - x0
    dz = z1 - z0
    ang_base = math.atan2(dz, dx)
    pts = []
    for i in range(segs + 1):
        a = ang_base + math.pi * 0.5 + math.pi * i / segs
        pts.append((x0 + r * math.cos(a), z0 + r * math.sin(a)))
    for i in range(segs + 1):
        a = ang_base - math.pi * 0.5 + math.pi * i / segs
        pts.append((x1 + r * math.cos(a), z1 + r * math.sin(a)))
    return pts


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
    grad_mode: str = "diag",  # "diag" (top-left to bottom-right) or "vert" (top to bottom skirt)
    bevel_light: float = 0.0,
    bevel_dark: float = 0.0,
    seam_color: tuple[int, int, int] | None = None,
    seam_w: float = 1.0,
) -> None:
    """
    Render a planar polygon with subtle metallic directional gradient + machined edge bevels
    inside its local bounding box so large steel/ceramic plates feel solid rather than plastic.
    """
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
    md = ImageDraw.Draw(mask)
    md.polygon(local_pts, fill=255)
    mask_np = np.array(mask, dtype=np.uint8)
    if not np.any(mask_np):
        return

    # Planar gradient field
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    if grad_mode == "vert":
        t = yy / max(1.0, float(h - 1))
        # DMS vertical skirt shading: slightly bright top lip, smooth darkening toward ground kickplate
        factor = (1.0 + grad_strength * 0.45) - (grad_strength * 2.15) * (t ** 1.15)
    else:
        tx = xx / max(1.0, float(w - 1))
        ty = yy / max(1.0, float(h - 1))
        t = 0.52 * tx + 0.48 * ty
        factor = (1.0 + grad_strength) - (2.0 * grad_strength) * t

    patch = np.zeros((h, w, 4), dtype=np.uint8)
    for c_i in range(3):
        ch = np.clip(np.round(color[c_i] * factor), 18, 255).astype(np.uint8)
        patch[:, :, c_i] = ch
    patch[:, :, 3] = mask_np

    patch_img = Image.fromarray(patch, mode="RGBA")

    # Machined 1px top-left highlight bevel & bottom-right shadow bevel clipped strictly inside mask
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
            # Outward screen normal for screen polygon
            # Test midpoint shifted slightly to find outward direction
            mx = 0.5 * (p_a[0] + p_b[0])
            my = 0.5 * (p_a[1] + p_b[1])
            nx_cand, ny_cand = edy / elen, -edx / elen
            tx_pt = int(round(min(w - 1, max(0, mx + nx_cand * 3.0))))
            ty_pt = int(round(min(h - 1, max(0, my + ny_cand * 3.0))))
            if mask_np[ty_pt, tx_pt] > 128:
                nx_cand, ny_cand = -nx_cand, -ny_cand
            # Top-left light vector in screen space is (-0.707, -0.707)
            dot_light = -(nx_cand * 0.68 + ny_cand * 0.73)
            if dot_light > 0.22 and bevel_light > 0.0:
                hi_col = shade_rgb(color, 1.0 + bevel_light * dot_light)
                bd.line([p_a, p_b], fill=(*hi_col, 190), width=bw)
            elif dot_light < -0.22 and bevel_dark > 0.0:
                dk_col = shade_rgb(color, 1.0 - bevel_dark * (-dot_light))
                bd.line([p_a, p_b], fill=(*dk_col, 190), width=bw)
        bev_arr = np.array(bev_layer, dtype=np.uint8)
        bev_arr[:, :, 3] = np.minimum(bev_arr[:, :, 3], mask_np)
        patch_img = Image.alpha_composite(patch_img, Image.fromarray(bev_arr, mode="RGBA"))

    if seam_color is not None and seam_w > 0.0:
        sd_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sd_layer)
        sd.line(local_pts + [local_pts[0]], fill=(*seam_color, 235), width=max(1, int(round(seam_w * SS))))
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
        seam_width: float = 1.0,
        top_grad: float = 0.07,
        wall_grad: float = 0.11,
        bevel_light: float = 0.14,
        bevel_dark: float = 0.14,
        casts_ao: bool = True,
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
        self.top_decals: list[DecalTop] = []
        self.wall_decals: list[tuple[int, float, float, float, float, tuple[int, int, int], tuple[int, int, int] | None]] = []

    def add_top(
        self,
        poly_xz: Sequence[tuple[float, float]],
        color: tuple[int, int, int],
        outline: tuple[int, int, int] | None = None,
        outline_w: float = 0.8,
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


def build_canonical_model() -> list[Prism3D]:
    """
    Canonical Rot4.North coordinates:
      x in [-1.5, +1.5], z in [-1.0, +1.0], operator stands at south (0, -1.5) facing +z.
    """
    prisms: list[Prism3D] = []

    # 1. Heavy dark gunmetal base foundation frame (with anchored corner recesses like CentralCommandCore)
    plinth = Prism3D(
        chamfer_rect(-1.45, -0.93, 1.45, 0.91, 0.11),
        h0=0.00,
        h1=0.13,
        top_color=C_PLINTH_TOP,
        wall_color=C_PLINTH_WALL,
        seam_color=(28, 30, 34),
        seam_width=1.1,
        top_grad=0.06,
        wall_grad=0.10,
        bevel_light=0.10,
        casts_ao=False,
    )
    # Recessed anchor bolt pockets & floor bus slots along perimeter
    for bx in (-1.36, 1.24):
        for bz in (-0.84, 0.76):
            plinth.add_top(rect_poly(bx, bz, bx + 0.12, bz + 0.08), (34, 37, 41), recessed=True)
            plinth.add_top(circle_poly(bx + 0.06, bz + 0.04, 0.022, 12), (86, 91, 98), grad=0.0)
    prisms.append(plinth)

    # 2. Right-side Heavy CNC Mech Assembly Workbench Body (x in [-0.22, +1.41], z in [-0.89, +0.87])
    bench = Prism3D(
        chamfer_rect(-0.22, -0.89, 1.41, 0.87, 0.07),
        h0=0.13,
        h1=0.50,
        top_color=C_BENCH_TOP,
        wall_color=C_BENCH_WALL,
        seam_color=C_ETCH_DARK,
        seam_width=1.0,
        top_grad=0.08,
        wall_grad=0.14,
        bevel_light=0.16,
        bevel_dark=0.15,
    )
    # Machined inner worktable plate (subtle etched step, no thick black cartoon border)
    bench.add_top(
        chamfer_rect(-0.15, -0.81, 1.34, 0.79, 0.05),
        C_BENCH_DECK,
        outline=(63, 67, 73),
        outline_w=0.75,
        grad=0.06,
        recessed=True,
    )

    # Fine high-density DMS muted hazard warning lip along operator bay (narrow & crisp!)
    hz_x0, hz_x1, hz_z0, hz_z1 = 0.20, 1.26, -0.85, -0.775
    bench.add_top(rect_poly(hz_x0, hz_z0, hz_x1, hz_z1), C_HAZARD_DARK, outline=(52, 56, 62), outline_w=0.7, grad=0.0)
    sx = hz_x0 + 0.015
    step = 0.072
    while sx < hz_x1 - 0.025:
        xa = sx
        xb = min(sx + 0.036, hz_x1 - 0.01)
        sk = 0.034
        bench.add_top(
            [
                (xa, hz_z0 + 0.008),
                (xb, hz_z0 + 0.008),
                (min(xb + sk, hz_x1 - 0.01), hz_z1 - 0.008),
                (min(xa + sk, hz_x1 - 0.01), hz_z1 - 0.008),
            ],
            C_HAZARD_GOLD,
            grad=0.02,
        )
        sx += step

    # Deep CNC T-Slot Assembly Bed Cavity (x in [0.24, 1.24], z in [-0.70, 0.62])
    bench.add_top(
        rect_poly(0.24, -0.70, 1.24, 0.62),
        C_BENCH_CAVITY,
        outline=(30, 33, 37),
        outline_w=0.95,
        grad=0.07,
        recessed=True,
    )
    bench.add_top(
        rect_poly(0.28, -0.66, 1.20, 0.58),
        (36, 39, 44),
        outline=(54, 58, 64),
        outline_w=0.6,
        grad=0.04,
    )
    # Precision machined cold-steel T-slot rails inside the assembly bay
    for rz in (-0.52, -0.32, -0.12, 0.34, 0.50):
        bench.add_top(rect_poly(0.30, rz - 0.020, 1.18, rz + 0.020), C_RAIL_STEEL, grad=0.05)
        bench.add_top(rect_poly(0.30, rz - 0.006, 1.18, rz + 0.006), (48, 52, 58), grad=0.0)

    # Signature DMS CNCTable milled vents on deck corners
    for lx_b in (-0.11, -0.05, 0.01):
        bench.add_top(rect_poly(lx_b, 0.52, lx_b + 0.030, 0.72), C_VENT_DARK, grad=0.0)
    bench.add_top(rect_poly(0.30, 0.70, 0.68, 0.725), (118, 124, 132), grad=0.0)
    bench.add_top(rect_poly(0.30, 0.66, 0.52, 0.68), (108, 114, 122), grad=0.0)

    # Detailed front/rear/side skirt recesses on Workbench (matching DMS CNCTable front & back skirts)
    # South wall (edge 0): recessed knee/tool bay + cable bus + DMS arched power socket
    bench.add_wall(0, 0.05, 0.24, 0.28, 0.74, (45, 48, 53), (32, 35, 39))
    bench.add_wall(0, 0.36, 0.20, 0.80, 0.72, (40, 43, 48), (30, 33, 37))
    bench.add_wall(0, 0.39, 0.54, 0.77, 0.66, (108, 92, 56), None)
    bench.add_wall(0, 0.85, 0.16, 0.94, 0.76, (36, 39, 44), (28, 30, 34))
    # North wall (edge 4, visible in _south.png): heavy exhaust louver bay & armored conduit bay
    bench.add_wall(4, 0.10, 0.22, 0.54, 0.76, (40, 43, 48), (30, 33, 37))
    bench.add_wall(4, 0.14, 0.46, 0.50, 0.58, (88, 93, 100), None)
    bench.add_wall(4, 0.62, 0.22, 0.90, 0.76, C_VENT_DARK, (32, 35, 39))
    # East wall (edge 2): recessed service hatch
    bench.add_wall(2, 0.18, 0.24, 0.82, 0.74, (46, 49, 55), (32, 35, 39))
    prisms.append(bench)

    # 3. Operator Tactical Fire-Control & Assembly Console (x in [-0.20, 0.15], z in [-0.86, -0.34])
    # Restrained dark gunmetal hood over a desaturated military slate-teal telemetry readout
    console = Prism3D(
        chamfer_rect(-0.20, -0.86, 0.15, -0.34, 0.045),
        h0=0.50,
        h1=0.60,
        top_color=(84, 89, 96),
        wall_color=(56, 60, 66),
        seam_color=(36, 39, 44),
        seam_width=0.9,
        top_grad=0.08,
        bevel_light=0.16,
    )
    # Recessed dark anti-glare telemetry slit screen
    console.add_top(
        rect_poly(-0.15, -0.61, 0.10, -0.40),
        C_CONSOLE_SCREEN,
        outline=(40, 45, 52),
        outline_w=0.7,
        grad=0.04,
        recessed=True,
    )
    # Crisp thin military telemetry bars (muted ice-teal, zero toy neon!)
    console.add_top(rect_poly(-0.125, -0.565, 0.065, -0.535), C_CONSOLE_TEAL_DIM, grad=0.0)
    console.add_top(rect_poly(-0.125, -0.505, 0.025, -0.480), C_CONSOLE_TEAL_LINE, grad=0.0)
    console.add_top(rect_poly(-0.125, -0.450, -0.035, -0.430), C_CONSOLE_TEAL_DIM, grad=0.0)
    # Physical industrial keyboard slate & tiny emergency stop button
    console.add_top(rect_poly(-0.145, -0.79, 0.015, -0.67), (44, 47, 52), outline=(62, 66, 72), outline_w=0.5, grad=0.03)
    console.add_top(circle_poly(0.065, -0.73, 0.026, 14), C_OPTIC_CRIMSON_DIM, outline=(34, 36, 40), outline_w=0.5, grad=0.0)
    console.add_top(circle_poly(0.065, -0.73, 0.014, 12), C_OPTIC_CRIMSON_CORE, grad=0.0)
    prisms.append(console)

    # 4. Twin Longitudinal Y-Axis Side Rails + Armored Viewport Canopy + Full-Span Bridge CNC Gantry
    # Replaces the awkward cantilevered pointer arm with a proper industrial bridge machining bay
    # inspired directly by DMS ArtifuscleTable (armored viewport bay) & StampTableM (heavy press bridge)!
    for rail_x0, rail_x1 in ((0.17, 0.27), (1.21, 1.31)):
        y_rail = Prism3D(
            rect_poly(rail_x0, -0.68, rail_x1, 0.62),
            h0=0.50,
            h1=0.58,
            top_color=(88, 93, 100),
            wall_color=(58, 62, 68),
            seam_color=(38, 41, 46),
            seam_width=0.8,
            top_grad=0.06,
            bevel_light=0.14,
            casts_ao=False,
        )
        cx_r = 0.5 * (rail_x0 + rail_x1)
        y_rail.add_top(rect_poly(cx_r - 0.016, -0.64, cx_r + 0.016, 0.58), (144, 150, 158), grad=0.03)
        prisms.append(y_rail)

    # Front Armored Blast-Glass Assembly Canopy (DMS ArtifuscleTable motif: muted industrial steel-teal glass
    # with crisp specular reflection band & internal silhouetted mech frame outline)
    canopy = Prism3D(
        rect_poly(0.27, -0.66, 1.21, -0.06),
        h0=0.50,
        h1=0.56,
        top_color=(64, 70, 77),
        wall_color=(46, 50, 56),
        seam_color=(34, 37, 42),
        seam_width=0.85,
        top_grad=0.05,
        bevel_light=0.12,
        casts_ao=False,
    )
    # Tinted armored blast-glass pane
    canopy.add_top(
        rect_poly(0.32, -0.61, 1.16, -0.11),
        (68, 94, 106),
        outline=(40, 48, 54),
        outline_w=0.75,
        grad=0.09,
    )
    # Subtle silhouette of sub-surface mech frame shadow visible beneath the armored glass
    canopy.add_top(
        chamfer_rect(0.54, -0.52, 0.94, -0.20, 0.06),
        (55, 76, 86),
        grad=0.04,
    )
    canopy.add_top(
        rect_poly(0.64, -0.44, 0.84, -0.28),
        (46, 64, 74),
        grad=0.02,
    )
    # Crisp DMS ArtifuscleTable top-edge illumination bar & diagonal glass sheen
    canopy.add_top(rect_poly(0.34, -0.165, 1.14, -0.130), (132, 174, 190), grad=0.0)
    canopy.add_top(
        [(0.38, -0.58), (0.48, -0.58), (0.72, -0.18), (0.62, -0.18)],
        (92, 124, 138),
        grad=0.02,
    )
    prisms.append(canopy)

    # Full-Span Heavy X-Axis Bridge Gantry spanning cleanly from left rail to right rail (no dangling arm!)
    bridge = Prism3D(
        chamfer_rect(0.14, 0.00, 1.34, 0.34, 0.04),
        h0=0.58,
        h1=0.73,
        top_color=C_GANTRY_STEEL,
        wall_color=C_GANTRY_WALL,
        seam_color=(40, 43, 48),
        seam_width=0.95,
        top_grad=0.09,
        bevel_light=0.18,
    )
    # Twin precision lead-screw channels across the bridge
    bridge.add_top(rect_poly(0.20, 0.08, 1.28, 0.12), (52, 56, 62), grad=0.0)
    bridge.add_top(rect_poly(0.20, 0.22, 1.28, 0.26), (52, 56, 62), grad=0.0)
    bridge.add_top(rect_poly(0.20, 0.145, 1.28, 0.195), (144, 150, 158), grad=0.04)
    bridge.add_wall(0, 0.12, 0.25, 0.88, 0.72, (56, 60, 67), (36, 39, 44))
    bridge.add_wall(4, 0.12, 0.25, 0.88, 0.72, (52, 56, 62), (34, 37, 42))
    prisms.append(bridge)

    # Compact Rectangular CNC Multi-Axis Spindle Saddle riding centered on the bridge
    saddle = Prism3D(
        chamfer_rect(0.54, -0.05, 0.94, 0.39, 0.05),
        h0=0.73,
        h1=0.83,
        top_color=C_ARM_GUNMETAL,
        wall_color=(46, 49, 55),
        seam_color=(32, 35, 39),
        seam_width=0.9,
        top_grad=0.08,
        bevel_light=0.16,
    )
    # Brushed titanium cover plate, cooling vents & restrained industrial status bar on spindle head
    saddle.add_top(
        chamfer_rect(0.59, 0.00, 0.89, 0.34, 0.03),
        (132, 138, 146),
        outline=(54, 58, 64),
        outline_w=0.65,
        grad=0.08,
    )
    for sv_x in (0.64, 0.70, 0.76):
        saddle.add_top(rect_poly(sv_x, 0.06, sv_x + 0.032, 0.28), C_VENT_DARK, grad=0.0)
    saddle.add_top(rect_poly(0.83, 0.08, 0.86, 0.26), C_ARM_AMBER, grad=0.0)
    prisms.append(saddle)

    # 5. Triple Armored Bus Conduits linking Server Core to CNC Workbench (DMS CentralCommandCore signature cables)
    for cz in (-0.30, -0.02, 0.26):
        cable = Prism3D(
            rect_poly(-0.34, cz - 0.042, -0.20, cz + 0.042),
            h0=0.13,
            h1=0.36,
            top_color=C_CABLE_BASE,
            wall_color=C_CABLE_DARK,
            seam_color=(36, 39, 44),
            seam_width=0.75,
            top_grad=0.05,
        )
        # Cylindrical highlight ridge along conduit centerline
        cable.add_top(rect_poly(-0.34, cz - 0.012, -0.20, cz + 0.014), C_CABLE_HI, grad=0.0)
        prisms.append(cable)

    # 6. Left-side Titanium-White Central Command Server Core (x in [-1.39, -0.30], z in [-0.86, +0.86])
    # Built directly in the spirit of DMS CentralCommandCore.png: octagonal dark cradle + crisp matte ceramic-white hull
    server_cradle = Prism3D(
        chamfer_rect(-1.40, -0.88, -0.28, 0.88, 0.12),
        h0=0.13,
        h1=0.31,
        top_color=(72, 76, 82),
        wall_color=(48, 51, 57),
        seam_color=(32, 35, 39),
        seam_width=0.95,
        top_grad=0.07,
        bevel_light=0.12,
    )
    prisms.append(server_cradle)

    tower = Prism3D(
        chamfer_rect(-1.35, -0.81, -0.33, 0.81, 0.14),
        h0=0.31,
        h1=0.86,
        top_color=C_TOWER_TOP,
        wall_color=C_TOWER_WALL,
        seam_color=(72, 77, 85),  # crisp dark-slate armor seam instead of harsh cartoon black
        seam_width=0.95,
        top_grad=0.055,
        wall_grad=0.12,
        bevel_light=0.10,
        bevel_dark=0.14,
    )
    # Subtle DMS CentralCommandCore etched geometric armor plates on white ceramic roof (no dark cartoon outlines!)
    tower.add_top(
        chamfer_rect(-1.27, -0.72, -0.41, 0.72, 0.10),
        C_TOWER_RECESSED,
        outline=C_TOWER_ETCH,
        outline_w=0.75,
        grad=0.04,
    )
    # Diagonal structural rib cutouts matching CentralCommandCore's upper-left white architectural ribs
    tower.add_top(
        [(-1.24, -0.46), (-0.86, -0.46), (-0.86, 0.14), (-1.06, 0.34), (-1.24, 0.34)],
        C_TOWER_TOP,
        outline=C_TOWER_ETCH,
        outline_w=0.7,
        grad=0.035,
    )
    tower.add_top(
        [(-1.14, -0.68), (-0.84, -0.68), (-0.94, -0.51), (-1.22, -0.51)],
        C_TOWER_TOP,
        outline=C_TOWER_ETCH,
        outline_w=0.65,
        grad=0.03,
    )
    # DMS signature 3-dot triangular sensor/rivet cluster on white ceramic plate
    for rx_d, rz_d in ((-1.05, -0.18), (-0.98, -0.13), (-0.99, -0.23)):
        tower.add_top(circle_poly(rx_d, rz_d, 0.024, 12), C_TOWER_RIVET, grad=0.0)

    # Signature DMS right-side black cooling louver bank on white ceramic roof
    tower.add_top(
        rect_poly(-0.80, -0.18, -0.44, 0.60),
        (245, 247, 250),
        outline=C_TOWER_ETCH,
        outline_w=0.75,
        grad=0.03,
    )
    # Thin vertical telemetry tick bar beside louvers (exact CentralCommandCore motif!)
    for tz0, tz1 in ((-0.12, 0.06), (0.11, 0.28), (0.34, 0.54)):
        tower.add_top(rect_poly(-0.77, tz0, -0.745, tz1), C_TOWER_RIVET, grad=0.0)
    for row_z in (-0.11, 0.03, 0.17, 0.31, 0.45):
        tower.add_top(rect_poly(-0.71, row_z, -0.59, row_z + 0.052), C_VENT_DARK, grad=0.0)
        tower.add_top(rect_poly(-0.57, row_z, -0.465, row_z + 0.052), C_VENT_DARK, grad=0.0)

    # Narrow multi-tier recessed crimson optical slit on south roof bevel (no chunky red/blue blocks!)
    tower.add_top(rect_poly(-1.02, -0.66, -0.64, -0.585), C_OPTIC_HOUSING, outline=(120, 126, 136), outline_w=0.6, grad=0.0)
    tower.add_top(rect_poly(-0.99, -0.642, -0.74, -0.603), C_OPTIC_CRIMSON_DIM, grad=0.0)
    tower.add_top(rect_poly(-0.97, -0.631, -0.76, -0.614), C_OPTIC_CRIMSON_CORE, grad=0.0)
    tower.add_top(rect_poly(-0.70, -0.636, -0.665, -0.609), C_CONSOLE_TEAL_LINE, grad=0.0)

    # Signature CentralCommandCore vertical crimson optical bus on South wall (edge 0)
    tower.add_wall(0, 0.35, 0.16, 0.53, 0.84, C_OPTIC_HOUSING, (92, 98, 108))
    tower.add_wall(0, 0.39, 0.24, 0.49, 0.76, C_OPTIC_CRIMSON_DIM, None)
    tower.add_wall(0, 0.425, 0.32, 0.455, 0.68, C_OPTIC_CRIMSON_HOT, None)
    tower.add_wall(0, 0.59, 0.52, 0.68, 0.80, C_OPTIC_HOUSING, None)
    tower.add_wall(0, 0.62, 0.58, 0.65, 0.74, C_OPTIC_CRIMSON_CORE, None)
    tower.add_wall(0, 0.59, 0.24, 0.66, 0.42, C_OPTIC_HOUSING, None)
    # Bottom micro-vent slots on white front skirt
    tower.add_wall(0, 0.06, 0.14, 0.28, 0.28, C_VENT_DARK, None)
    tower.add_wall(0, 0.74, 0.14, 0.94, 0.34, (112, 118, 126), (72, 77, 85))

    # North rear wall of white tower (edge 4, visible in _south.png): server exhaust + crimson bus slit
    tower.add_wall(4, 0.16, 0.22, 0.58, 0.76, C_VENT_DARK, (92, 98, 108))
    tower.add_wall(4, 0.66, 0.18, 0.84, 0.82, C_OPTIC_HOUSING, (92, 98, 108))
    tower.add_wall(4, 0.71, 0.28, 0.79, 0.72, C_OPTIC_CRIMSON_DIM, None)
    tower.add_wall(4, 0.735, 0.35, 0.765, 0.65, C_OPTIC_CRIMSON_HOT, None)
    # Flank rack seams (edges 6 & 2)
    for e_idx in (2, 6):
        tower.add_wall(e_idx, 0.22, 0.24, 0.78, 0.76, (168, 175, 184), (104, 110, 120))
        tower.add_wall(e_idx, 0.32, 0.45, 0.68, 0.57, C_VENT_DARK, None)
    prisms.append(tower)

    # 7. Flush Military Phased-Array Heatsink & Blade Transceiver Pod (replaces the red/blue toy block!)
    comms_pod = Prism3D(
        chamfer_rect(-1.24, 0.38, -0.88, 0.68, 0.05),
        h0=0.86,
        h1=0.97,
        top_color=(74, 79, 86),
        wall_color=(48, 52, 58),
        seam_color=(34, 37, 42),
        seam_width=0.85,
        top_grad=0.08,
        bevel_light=0.16,
    )
    # Precision milled gunmetal heatsink fins + tiny crimson link LED
    comms_pod.add_top(chamfer_rect(-1.19, 0.42, -0.93, 0.64, 0.03), (54, 58, 64), grad=0.04, recessed=True)
    for fz in (0.455, 0.505, 0.555, 0.605):
        comms_pod.add_top(rect_poly(-1.16, fz, -0.99, fz + 0.022), (126, 132, 140), grad=0.02)
    comms_pod.add_top(circle_poly(-0.955, 0.53, 0.018, 12), C_OPTIC_CRIMSON_CORE, grad=0.0)
    prisms.append(comms_pod)

    return prisms


def sort_prisms_3d(prisms: Sequence[Prism3D], rot: str) -> list[tuple[Prism3D, list[tuple[float, float]]]]:
    items = []
    for idx, p in enumerate(prisms):
        wpoly = [rotate_xz(x, z, rot) for (x, z) in p.poly_xz]
        xs = [pt[0] for pt in wpoly]
        zs = [pt[1] for pt in wpoly]
        items.append({
            "idx": idx,
            "p": p,
            "wpoly": wpoly,
            "x0": min(xs),
            "x1": max(xs),
            "z0": min(zs),
            "z1": max(zs),
            "zm": sum(zs) / len(zs),
        })

    n = len(items)
    adj: list[set[int]] = [set() for _ in range(n)]
    indeg = [0] * n

    def add_edge(u: int, v: int) -> None:
        if v not in adj[u]:
            adj[u].add(v)
            indeg[v] += 1

    for i in range(n):
        a = items[i]
        pa = a["p"]
        for j in range(i + 1, n):
            b = items[j]
            pb = b["p"]
            x_overlap = min(a["x1"], b["x1"]) - max(a["x0"], b["x0"]) > -0.02
            z_overlap = min(a["z1"], b["z1"]) - max(a["z0"], b["z0"]) > -0.02

            if x_overlap and z_overlap:
                if pa.h0 >= pb.h1 - 1e-4:
                    add_edge(j, i)
                    continue
                if pb.h0 >= pa.h1 - 1e-4:
                    add_edge(i, j)
                    continue

            if x_overlap:
                if a["z0"] >= b["z1"] - 0.04 or (a["zm"] > b["zm"] + 0.05 and not (pa.h0 >= pb.h1 - 1e-4)):
                    if not (pb.h0 >= pa.h1 - 1e-4 and z_overlap):
                        add_edge(i, j)
                elif b["z0"] >= a["z1"] - 0.04 or (b["zm"] > a["zm"] + 0.05 and not (pb.h0 >= pa.h1 - 1e-4)):
                    if not (pa.h0 >= pb.h1 - 1e-4 and z_overlap):
                        add_edge(j, i)

    ready = [k for k in range(n) if indeg[k] == 0]
    order: list[int] = []
    while ready:
        ready.sort(key=lambda k: (round(items[k]["p"].h0, 3), -round(items[k]["zm"], 3), items[k]["idx"]))
        u = ready.pop(0)
        order.append(u)
        for v in sorted(adj[u]):
            indeg[v] -= 1
            if indeg[v] == 0:
                ready.append(v)

    if len(order) < n:
        remaining = [k for k in range(n) if k not in order]
        remaining.sort(key=lambda k: (round(items[k]["p"].h0, 3), -round(items[k]["zm"], 3), items[k]["idx"]))
        order.extend(remaining)

    return [(items[k]["p"], items[k]["wpoly"]) for k in order]


def draw_contact_ao(hi: Image.Image, wpoly: Sequence[tuple[float, float]], h_base: float) -> None:
    """
    Cast a crisp, subtle contact ambient-occlusion shadow onto already-rendered lower surfaces
    (strictly clipped to existing alpha so AO never leaks outside the building silhouette!).
    """
    if h_base <= 0.01:
        return
    existing_alpha = hi.getchannel("A")
    ao_mask = Image.new("L", (HI_PX, HI_PX), 0)
    ad = ImageDraw.Draw(ao_mask)
    # Slight south-east contact offset matching top-left illumination
    pts = [project_point(wx + 0.018, wz - 0.026, h_base) for (wx, wz) in wpoly]
    ad.polygon(pts, fill=82)
    ao_mask = ao_mask.filter(ImageFilter.GaussianBlur(radius=3.2 * SS))
    clipped_ao = ImageChops.multiply(ao_mask, existing_alpha)
    ao_layer = Image.new("RGBA", (HI_PX, HI_PX), (14, 16, 20, 0))
    ao_layer.putalpha(clipped_ao)
    hi.alpha_composite(ao_layer)


def apply_black_outline_and_clean_alpha(hi_img: Image.Image, outline_px_512: float = 4.2) -> Image.Image:
    arr_hi = np.array(hi_img, dtype=np.uint8)
    alpha_np = arr_hi[:, :, 3]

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


def render_rotation(prisms: Sequence[Prism3D], rot: str) -> Image.Image:
    hi = Image.new("RGBA", (HI_PX, HI_PX), (0, 0, 0, 0))
    ordered = sort_prisms_3d(prisms, rot)

    for p, wpoly in ordered:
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
            nx = dz / length
            nz = -dx / length
            if nz < -1e-4:
                mid_z = 0.5 * (p0[1] + p1[1])
                visible_edges.append((-mid_z, i, p0, p1, (nx, nz)))

        visible_edges.sort(key=lambda item: item[0])

        # 1. Visible vertical walls with metallic vertical falloff gradient
        for _, edge_idx, p0, p1, (nx, nz) in visible_edges:
            light_factor = 1.0 - 0.16 * nx + 0.03 * (-nz)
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
                bevel_light=0.06,
                bevel_dark=0.08,
                seam_color=p.seam_color,
                seam_w=p.seam_width * 0.85,
            )

            # Bottom dark kickplate strip on thick chassis walls
            if (p.h1 - p.h0) >= 0.28:
                band_h = p.h0 + 0.055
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

            # Wall decals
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
                    wd_draw.line(d_quad + [d_quad[0]], fill=(*d_out, 225), width=max(1, int(round(0.75 * SS))))

        # 2. Machined flat roof with subtle diagonal metal reflection + 1px bevel highlight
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

        # 3. Roof decals (with optional recessed inner shadow lip)
        for d in p.top_decals:
            d_wpoly = [rotate_xz(x, z, rot) for (x, z) in d.poly_xz]
            d_pts = [project_point(wx, wz, p.h1) for (wx, wz) in d_wpoly]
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

    return apply_black_outline_and_clean_alpha(hi, outline_px_512=4.2)


def make_menu_icon(north_img: Image.Image) -> Image.Image:
    arr = np.array(north_img)
    ys, xs = np.where(arr[:, :, 3] > 0)
    x0, x1 = int(xs.min()), int(xs.max())
    y0, y1 = int(ys.min()), int(ys.max())
    crop = north_img.crop((x0, y0, x1 + 1, y1 + 1))

    icon_sz = 256
    target_max = 228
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


def build_qa_board(sprites: dict[str, Image.Image], menu_icon: Image.Image) -> Image.Image:
    board_w, board_h = 2360, 1260
    board = Image.new("RGBA", (board_w, board_h), (24, 27, 32, 255))
    draw = ImageDraw.Draw(board)
    f_title = load_font(26)
    f_sub = load_font(17)
    f_small = load_font(14)

    draw.text(
        (36, 22),
        "战术装配与司令总台 (AyameICCT_TacticalCommandBench) · v2 去塑料感军工金属/陶瓷装甲质感 QA",
        fill=(236, 240, 246, 255),
        font=f_title,
    )
    draw.text(
        (36, 58),
        "规格: 512x512 RGBA | 低饱和冷钢平面渐变 + 1px 金属倒角高光 + 接触 AO 阴影 | <size>(3, 2)</size> | <drawSize>(4, 4)</drawSize>",
        fill=(158, 168, 182, 255),
        font=f_sub,
    )

    pawn_dir = REPO_ROOT / "Textures/Things/Pawn/Mech/HumanoidSoldier"
    op_sprites: dict[str, Image.Image] = {}
    for p_rot, b_suf, flip in (("north", "north", False), ("south", "south", False), ("east", "east", False), ("west", "east", True)):
        b_path = pawn_dir / f"Body_{b_suf}.png"
        h_path = pawn_dir / f"Head_{b_suf}.png"
        if b_path.exists() and h_path.exists():
            b_im = Image.open(b_path).convert("RGBA")
            h_im = Image.open(h_path).convert("RGBA")
            comp = Image.alpha_composite(b_im, h_im)
            if flip:
                comp = comp.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            op_sprites[p_rot] = comp.resize((164, 164), Image.Resampling.LANCZOS)

    configs = [
        ("north", "Rot4.North (_north.png · 操作员在南格朝北)", (64, 128, 448, 384), (256, 448), "north"),
        ("south", "Rot4.South (_south.png · 操作员在北格朝南)", (64, 128, 448, 384), (256, 64), "south"),
        ("east", "Rot4.East (_east.png · 操作员在西格朝东)", (128, 64, 384, 448), (64, 256), "east"),
        ("west", "Rot4.West (_west.png · 操作员在东格朝西)", (128, 64, 384, 448), (448, 256), "west"),
    ]

    for idx, (rot_key, label, occ_rect, inter_center, pawn_facing) in enumerate(configs):
        px = 36 + idx * 568
        py = 104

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
        od.rectangle([ox0, oy0, ox1 - 1, oy1 - 1], fill=(72, 210, 112, 34), outline=(92, 238, 132, 210), width=3)

        icx, icy = inter_center
        od.ellipse([icx - 42, icy - 42, icx + 42, icy + 42], fill=(245, 194, 66, 38), outline=(255, 210, 82, 235), width=4)
        tile_panel = Image.alpha_composite(tile_panel, occ_overlay)

        if pawn_facing == "south" and pawn_facing in op_sprites:
            op = op_sprites[pawn_facing]
            tile_panel.alpha_composite(op, (icx - op.width // 2, icy - op.height // 2 - 10))

        tile_panel = Image.alpha_composite(tile_panel, sprites[rot_key])

        if pawn_facing != "south" and pawn_facing in op_sprites:
            op = op_sprites[pawn_facing]
            tile_panel.alpha_composite(op, (icx - op.width // 2, icy - op.height // 2 - 10))

        board.paste(tile_panel, (px, py))
        draw.rectangle([px, py, px + 512, py + 512], outline=(90, 98, 112, 255), width=2)
        draw.text((px + 8, py + 520), label, fill=(226, 232, 240, 255), font=f_sub)

    by = 676
    draw.text((36, by), "棋盘格透明通道 / 游戏内 64px/格 实寸缩放 / UI 建造图标 / DMS 原版风格同屏对照", fill=(226, 232, 240, 255), font=f_sub)

    def make_checker(w: int, h: int, cell: int = 16) -> Image.Image:
        ck = Image.new("RGBA", (w, h), (38, 42, 48, 255))
        cd = ImageDraw.Draw(ck)
        for cy in range(0, h, cell):
            for cx in range(0, w, cell):
                if ((cx // cell) + (cy // cell)) % 2 == 1:
                    cd.rectangle([cx, cy, cx + cell - 1, cy + cell - 1], fill=(52, 57, 65, 255))
        return ck

    for idx, rot_key in enumerate(("north", "south", "east", "west")):
        gx = 36 + idx * 284
        gy = by + 34
        ck = make_checker(256, 256)
        scaled = sprites[rot_key].resize((256, 256), Image.Resampling.LANCZOS)
        ck = Image.alpha_composite(ck, scaled)
        board.paste(ck, (gx, gy))
        draw.rectangle([gx, gy, gx + 256, gy + 256], outline=(82, 90, 104, 255), width=2)
        draw.text((gx + 6, gy + 264), f"64px/格 实寸: _{rot_key}", fill=(176, 186, 198, 255), font=f_small)

    mx = 36 + 4 * 284 + 24
    my = by + 34
    ck_icon = make_checker(256, 256)
    ck_icon = Image.alpha_composite(ck_icon, menu_icon)
    board.paste(ck_icon, (mx, my))
    draw.rectangle([mx, my, mx + 256, my + 256], outline=(112, 188, 238, 255), width=2)
    draw.text((mx + 6, my + 264), "MenuIcon (256x256)", fill=(176, 216, 246, 255), font=f_small)

    rx = mx + 308
    dms_core_path = REPO_ROOT / "Ref/DMS-Core/1.7/Textures/Things/Building/CentralCommandCore.png"
    dms_cnc_n_path = REPO_ROOT / "Ref/DMS-Core/1.7/Textures/Things/Building/CNCTable_north.png"
    dms_cnc_s_path = REPO_ROOT / "Ref/DMS-Core/1.7/Textures/Things/Building/CNCTable_south.png"

    if dms_core_path.exists():
        ck_core = make_checker(256, 256)
        core_im = Image.open(dms_core_path).convert("RGBA").resize((236, 236), Image.Resampling.LANCZOS)
        ck_core.alpha_composite(core_im, (10, 10))
        board.paste(ck_core, (rx, my))
        draw.rectangle([rx, my, rx + 256, my + 256], outline=(82, 90, 104, 255), width=2)
        draw.text((rx + 6, my + 264), "DMS 参考: CentralCommandCore", fill=(176, 186, 198, 255), font=f_small)

    rx2 = rx + 284
    if dms_cnc_n_path.exists() and dms_cnc_s_path.exists():
        ck_cnc = make_checker(256, 256)
        cn_n = Image.open(dms_cnc_n_path).convert("RGBA").resize((220, 132), Image.Resampling.LANCZOS)
        cn_s = Image.open(dms_cnc_s_path).convert("RGBA").resize((220, 132), Image.Resampling.LANCZOS)
        ck_cnc.alpha_composite(cn_n, (18, 4))
        ck_cnc.alpha_composite(cn_s, (18, 124))
        board.paste(ck_cnc, (rx2, my))
        draw.rectangle([rx2, my, rx2 + 256, my + 256], outline=(82, 90, 104, 255), width=2)
        draw.text((rx2 + 6, my + 264), "DMS 参考: CNCTable (_north / _south)", fill=(176, 186, 198, 255), font=f_small)

    return board


def main() -> None:
    DRAFT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_TEX_DIR.mkdir(parents=True, exist_ok=True)

    prisms = build_canonical_model()
    sprites: dict[str, Image.Image] = {}
    metrics: dict[str, dict] = {}
    hashes_pass1: dict[str, str] = {}

    for rot in ("north", "south", "east", "west"):
        im = render_rotation(prisms, rot)
        sprites[rot] = im
        out_path = OUT_TEX_DIR / f"TacticalCommandBench_{rot}.png"
        im.save(out_path, format="PNG")
        m = analyze_metrics(im)
        assert m["transparent_rgb_nonzero"] == 0, f"{rot}: transparent_rgb_nonzero != 0"
        assert m["semitransparent_nonblack"] == 0, f"{rot}: semitransparent_nonblack != 0"
        metrics[f"TacticalCommandBench_{rot}.png"] = m
        hashes_pass1[out_path.name] = hashlib.sha256(out_path.read_bytes()).hexdigest()

    menu_icon = make_menu_icon(sprites["north"])
    icon_path = OUT_TEX_DIR / "TacticalCommandBench_MenuIcon.png"
    menu_icon.save(icon_path, format="PNG")
    m_icon = analyze_metrics(menu_icon)
    assert m_icon["transparent_rgb_nonzero"] == 0
    assert m_icon["semitransparent_nonblack"] == 0
    metrics[icon_path.name] = m_icon
    hashes_pass1[icon_path.name] = hashlib.sha256(icon_path.read_bytes()).hexdigest()

    # Determinism check
    prisms_2 = build_canonical_model()
    for rot in ("north", "south", "east", "west"):
        im2 = render_rotation(prisms_2, rot)
        tmp_path = DRAFT_DIR / f"_det_{rot}.png"
        im2.save(tmp_path, format="PNG")
        h2 = hashlib.sha256(tmp_path.read_bytes()).hexdigest()
        tmp_path.unlink()
        assert h2 == hashes_pass1[f"TacticalCommandBench_{rot}.png"], f"Determinism mismatch on {rot}!"

    qa_board = build_qa_board(sprites, menu_icon)
    qa_path = DRAFT_DIR / "Bench_Showcase_and_Footprint_QA.png"
    qa_board.save(qa_path, format="PNG")

    report = {
        "version": "v2-industrial-metal",
        "determinism_verified": True,
        "sha256": hashes_pass1,
        "metrics": metrics,
    }
    (DRAFT_DIR / "texture_metrics.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
