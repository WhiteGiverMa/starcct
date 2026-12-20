#!/usr/bin/env python3
"""
Procedural 2D Orthographic RimWorld Weapon Sprite Generator (v3 Final)
KRISS Vector — Dual Variants for starcct (gemini-4-neon track):
  1. Vector_Duwu.png       (Strinova Flavia "Solo Dance / 独舞" sci-fi Vector)
  2. Vector_DesertCamo.png (Tactical Desert Camo Vector + Suppressor + Vertical Grip + Triangle Stock)

Pipeline:
  - 8x supersampled vector drawing (4096x4096 -> 512x512 premultiplied BOX area downsample)
  - Strict 90-degree right-facing orthographic side profile, centered at (256, 256)
  - RimWorld / starcct flat-block shading (2-3 tonal steps, crisp dark-gray seams, zero noise)
  - Adaptive EDT-based bold outer pure-black outline (5.4px outer, 3.2px large cutouts, 2.1px micro cutouts)
  - Strict black-matted anti-aliasing (RGB == (0,0,0) for all alpha < 255)
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import distance_transform_edt, label

OUT_DIR = Path(r"C:\Users\A1337\AppData\Local\Temp\opencode\vector_duwu_neon")
FINAL_DIR = OUT_DIR / "final"
ITER_DIR = OUT_DIR / "iterations"

SIZE = 512
S = 8  # 8x supersampling
W = SIZE * S
H = SIZE * S
DY = -10.0  # Global vertical centering offset so sprite center sits right on y=256


# ---------------------------------------------------------------------------
# Geometry & Drawing Helpers (all coordinates in 512x512 logical space)
# ---------------------------------------------------------------------------

def sp(pts: Sequence[Tuple[float, float]]) -> list[Tuple[float, float]]:
    return [(x * S, (y + DY) * S) for x, y in pts]


def rect_pts(x0: float, y0: float, x1: float, y1: float) -> list[Tuple[float, float]]:
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def chamfer_rect(
    x0: float, y0: float, x1: float, y1: float,
    tl: float = 0, tr: float = 0, br: float = 0, bl: float = 0
) -> list[Tuple[float, float]]:
    pts = []
    if tl > 0:
        pts.extend([(x0, y0 + tl), (x0 + tl, y0)])
    else:
        pts.append((x0, y0))
    if tr > 0:
        pts.extend([(x1 - tr, y0), (x1, y0 + tr)])
    else:
        pts.append((x1, y0))
    if br > 0:
        pts.extend([(x1, y1 - br), (x1 - br, y1)])
    else:
        pts.append((x1, y1))
    if bl > 0:
        pts.extend([(x0 + bl, y1), (x0, y1 - bl)])
    else:
        pts.append((x0, y1))
    return pts


def chaikin_closed(
    pts: Sequence[Tuple[float, float]], iterations: int = 2
) -> list[Tuple[float, float]]:
    """Smooth a closed polygon via Chaikin corner-cutting for crisp organic military camo shapes."""
    cur = list(pts)
    for _ in range(iterations):
        nxt = []
        n = len(cur)
        for i in range(n):
            p0 = cur[i]
            p1 = cur[(i + 1) % n]
            q = (0.75 * p0[0] + 0.25 * p1[0], 0.75 * p0[1] + 0.25 * p1[1])
            r = (0.25 * p0[0] + 0.75 * p1[0], 0.25 * p0[1] + 0.75 * p1[1])
            nxt.append(q)
            nxt.append(r)
        cur = nxt
    return cur


def poly_mask(pts: Sequence[Tuple[float, float]]) -> Image.Image:
    m = Image.new("L", (W, H), 0)
    ImageDraw.Draw(m).polygon(sp(pts), fill=255)
    return m


def fill_poly(
    canvas: Image.Image,
    pts: Sequence[Tuple[float, float]],
    color: Tuple[int, int, int, int],
    outline: Tuple[int, int, int, int] | None = None,
    width: float = 0.0,
) -> None:
    d = ImageDraw.Draw(canvas)
    d.polygon(sp(pts), fill=color)
    if outline is not None and width > 0:
        p = sp(pts)
        d.line(p + [p[0]], fill=outline, width=max(1, int(round(width * S))), joint="curve")


def draw_line(
    canvas: Image.Image,
    p0: Tuple[float, float],
    p1: Tuple[float, float],
    color: Tuple[int, int, int, int],
    width: float = 1.5,
) -> None:
    d = ImageDraw.Draw(canvas)
    d.line(
        [(p0[0] * S, (p0[1] + DY) * S), (p1[0] * S, (p1[1] + DY) * S)],
        fill=color,
        width=max(1, int(round(width * S))),
    )


def draw_circle(
    canvas: Image.Image,
    cx: float, cy: float, r: float,
    fill: Tuple[int, int, int, int],
    outline: Tuple[int, int, int, int] | None = None,
    width: float = 0.0,
) -> None:
    d = ImageDraw.Draw(canvas)
    bbox = [(cx - r) * S, (cy + DY - r) * S, (cx + r) * S, (cy + DY + r) * S]
    d.ellipse(
        bbox,
        fill=fill,
        outline=outline,
        width=max(1, int(round(width * S))) if outline and width > 0 else 0,
    )


def erase_poly(canvas: Image.Image, pts: Sequence[Tuple[float, float]]) -> None:
    d = ImageDraw.Draw(canvas)
    d.polygon(sp(pts), fill=(0, 0, 0, 0))


def paste_masked(
    canvas: Image.Image,
    layer: Image.Image,
    mask: Image.Image,
) -> None:
    clipped = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    clipped.paste(layer, (0, 0), mask)
    canvas.alpha_composite(clipped)


def parallelogram(
    x_top: float, y_top: float, w: float, h: float, dx_bottom: float
) -> list[Tuple[float, float]]:
    return [
        (x_top, y_top),
        (x_top + w, y_top),
        (x_top + w + dx_bottom, y_top + h),
        (x_top + dx_bottom, y_top + h),
    ]


# ---------------------------------------------------------------------------
# Post-Processing: Adaptive RimWorld Outer Black Outline + Black-Matted AA
# ---------------------------------------------------------------------------

def finalize_rimworld_sprite(
    hi_res: Image.Image,
    outer_px: float = 5.4,
    large_hole_px: float = 3.2,
    small_hole_px: float = 2.1,
    small_hole_area_px2: float = 340.0,
) -> Image.Image:
    arr = np.array(hi_res, dtype=np.uint8)
    alpha = arr[:, :, 3]
    fg = alpha >= 128

    bg = ~fg
    labeled_bg, num_bg = label(bg)
    ext_label = int(labeled_bg[0, 0])
    exterior = labeled_bg == ext_label

    dist_from_fg = distance_transform_edt(bg)
    outline_mask = exterior & (dist_from_fg <= outer_px * S)

    area_thresh = small_hole_area_px2 * (S * S)
    if num_bg > 1:
        counts = np.bincount(labeled_bg.ravel())
        for lbl in range(1, num_bg + 1):
            if lbl == ext_label:
                continue
            hole_mask = labeled_bg == lbl
            stroke_px = small_hole_px if counts[lbl] < area_thresh else large_hole_px
            outline_mask |= hole_mask & (dist_from_fg <= stroke_px * S)

    out = np.zeros_like(arr)
    out[outline_mask] = [0, 0, 0, 255]
    out[fg] = arr[fg]

    out_f = out.astype(np.float32)
    a_f = out_f[:, :, 3:4] / 255.0
    rgb_pre = out_f[:, :, :3] * a_f

    rgb_pre_ds = rgb_pre.reshape(SIZE, S, SIZE, S, 3).mean(axis=(1, 3))
    a_ds = a_f.reshape(SIZE, S, SIZE, S, 1).mean(axis=(1, 3))

    rgb_ds = np.zeros((SIZE, SIZE, 3), dtype=np.float32)
    nz = a_ds[:, :, 0] > 1e-6
    rgb_ds[nz] = rgb_pre_ds[nz] / a_ds[nz]

    final_arr = np.zeros((SIZE, SIZE, 4), dtype=np.uint8)
    final_arr[:, :, :3] = np.clip(np.round(rgb_ds), 0, 255).astype(np.uint8)
    final_arr[:, :, 3] = np.clip(np.round(a_ds[:, :, 0] * 255.0), 0, 255).astype(np.uint8)

    # Strict black-matted AA
    semi = final_arr[:, :, 3] < 255
    final_arr[semi, 0] = 0
    final_arr[semi, 1] = 0
    final_arr[semi, 2] = 0

    return Image.fromarray(final_arr, mode="RGBA")


# ---------------------------------------------------------------------------
# VARIANT 1: 「独舞」 (Strinova Flavia — Solo Dance KRISS Vector)
# ---------------------------------------------------------------------------

def render_vector_duwu() -> Image.Image:
    c = Image.new("RGBA", (W, H), (0, 0, 0, 0))

    DARK_SLATE = (42, 45, 54, 255)
    UPPER_MAIN = (53, 57, 68, 255)
    UPPER_HI = (84, 90, 106, 255)
    UPPER_SHAD = (34, 37, 45, 255)

    LOWER_MAIN = (74, 78, 90, 255)
    LOWER_HI = (102, 107, 122, 255)
    LOWER_SHAD = (50, 53, 63, 255)
    LOWER_FACET = (62, 66, 77, 255)

    HG_PLATE = (88, 93, 108, 255)

    RUBBER_DARK = (31, 33, 39, 255)
    RUBBER_MID = (47, 50, 59, 255)

    SILVER_HI = (192, 199, 216, 255)
    SILVER_MAIN = (152, 160, 178, 255)
    SILVER_SHAD = (112, 118, 136, 255)
    SILVER_DARK = (82, 88, 105, 255)

    SEAM = (27, 29, 36, 255)
    RECESS = (20, 22, 29, 255)

    BLUE_CORE = (36, 94, 255, 255)
    BLUE_GLOW = (112, 178, 255, 255)
    BLUE_DARK = (22, 54, 172, 255)

    WHITE_MARK = (242, 246, 254, 255)
    WHITE_SHAD = (204, 212, 228, 255)
    AMBER_BADGE = (188, 136, 48, 255)

    # 1. BOTTOM CONNECTING STRUT (底部细连杆 — crisp uniform thickness from stock to lower receiver)
    strut_poly = [
        (76, 265), (82, 261),
        (160, 291), (173, 291),
        (190, 282), (195, 286),
        (175, 298), (158, 298),
    ]
    fill_poly(c, strut_poly, SILVER_MAIN)
    fill_poly(c, [(78, 262), (160, 292), (160, 294.5), (77, 264.5)], SILVER_HI)
    fill_poly(c, [(76, 265), (159, 296), (175, 296), (193, 285), (195, 287), (175, 299), (158, 299)], SILVER_DARK)

    # Triangular bridge connecting bottom strut to lower receiver rear corner
    bridge_poly = [
        (162, 292), (189, 266), (195, 269), (192, 295), (162, 298)
    ]
    fill_poly(c, bridge_poly, SILVER_SHAD)
    erase_poly(c, [(172, 291), (188, 275), (187, 291)])

    # 2. INTEGRATED SKELETONIZED BUTTSTOCK (一体化镂空枪托)
    buttpad = chamfer_rect(22, 188, 36, 257, tl=3, bl=4)
    fill_poly(c, buttpad, RUBBER_DARK)
    for ry in range(195, 251, 9):
        fill_poly(c, rect_pts(23, ry, 32, ry + 3), RUBBER_MID)

    stock_outer = [
        (35, 188), (130, 188), (130, 208),
        (93, 208), (86, 215), (84, 268),
        (75, 268), (40, 255), (35, 255),
    ]
    fill_poly(c, stock_outer, LOWER_MAIN)
    fill_poly(c, rect_pts(35, 188, 130, 193), LOWER_HI)
    fill_poly(c, [(35, 250), (41, 250), (84, 263), (84, 268), (75, 268), (40, 255), (35, 255)], LOWER_SHAD)
    fill_poly(c, [(43, 212), (78, 212), (76, 250), (43, 238)], LOWER_FACET, outline=SEAM, width=1.4)
    fill_poly(c, [(50, 219), (70, 219), (69, 240), (50, 233)], UPPER_SHAD)
    fill_poly(c, [(72, 214), (79, 214), (77, 219), (72, 219)], BLUE_CORE)
    draw_line(c, (39, 189), (39, 254), SEAM, 1.8)
    fill_poly(c, [(60, 195), (65, 192), (67, 199), (63, 201)], WHITE_MARK)
    fill_poly(c, rect_pts(70, 196, 84, 199), WHITE_MARK)
    fill_poly(c, rect_pts(87, 196, 94, 199), SILVER_HI)

    # 3. PISTOL GRIP & TRIGGER GUARD
    grip_poly = [
        (130, 208), (158, 208),
        (140, 280), (114, 271),
    ]
    fill_poly(c, grip_poly, DARK_SLATE)
    fill_poly(c, [(130, 208), (136, 208), (119, 273), (114, 271)], UPPER_HI)
    fill_poly(c, [(152, 208), (158, 208), (140, 280), (134, 278)], RUBBER_DARK)
    grip_inset = [
        (132, 221), (149, 221),
        (136, 267), (120, 261),
    ]
    fill_poly(c, grip_inset, RUBBER_MID, outline=SEAM, width=1.3)
    for i in range(4):
        gy = 230 + i * 9
        gx = 130 - i * 2.7
        draw_line(c, (gx, gy), (gx + 13, gy + 4.5), SEAM, 1.8)
    fill_poly(c, [(113, 270), (141, 279), (139, 285), (111, 276)], SILVER_MAIN)

    tg_outer = [(150, 208), (193, 208), (189, 234), (148, 234)]
    fill_poly(c, tg_outer, UPPER_MAIN)
    erase_poly(c, [(155, 212), (185, 212), (182, 228), (152, 228)])
    fill_poly(c, [(166, 211), (171, 211), (169, 223), (164, 225), (163, 221), (166, 218)], SILVER_MAIN)

    # 4. ANGLED EXTENDED MAGAZINE
    mag_dx = -34.5
    mag_top_x = 224.0
    mag_top_y = 281.0
    mag_w = 24.0
    mag_h = 92.0
    mag_poly = parallelogram(mag_top_x, mag_top_y, mag_w, mag_h, mag_dx)
    fill_poly(c, mag_poly, UPPER_MAIN)
    fill_poly(c, parallelogram(mag_top_x + mag_w - 5, mag_top_y, 5, mag_h, mag_dx), LOWER_HI)
    fill_poly(c, parallelogram(mag_top_x, mag_top_y, 5, mag_h, mag_dx), UPPER_SHAD)
    fill_poly(c, [
        (mag_top_x + 3, mag_top_y + 24),
        (mag_top_x + mag_w - 2, mag_top_y + 18),
        (mag_top_x + mag_w - 11, mag_top_y + 44),
        (mag_top_x - 6, mag_top_y + 48),
    ], LOWER_FACET)
    bx0 = mag_top_x + mag_dx - 2
    by0 = mag_top_y + mag_h - 6
    baseplate = [
        (bx0, by0),
        (bx0 + mag_w + 5, by0 + 10),
        (bx0 + mag_w + 3, by0 + 17),
        (bx0 - 2, by0 + 7),
    ]
    fill_poly(c, baseplate, SILVER_MAIN)
    fill_poly(c, [(bx0, by0), (bx0 + mag_w + 5, by0 + 10), (bx0 + mag_w + 4, by0 + 13), (bx0 - 1, by0 + 3)], SILVER_HI)
    fill_poly(c, [(bx0 + 3, by0 - 8), (bx0 + 11, by0 - 4), (bx0 + 9, by0 + 2), (bx0 + 1, by0 - 2)], RECESS)

    # 5. UPPER RECEIVER
    upper_poly = chamfer_rect(126, 186, 322, 212, tl=2, tr=3)
    fill_poly(c, upper_poly, UPPER_MAIN)
    fill_poly(c, rect_pts(126, 186, 321, 191), UPPER_HI)
    fill_poly(c, rect_pts(126, 207, 322, 212), UPPER_SHAD)
    # Recessed ejection port with metallic bolt face bevel
    fill_poly(c, chamfer_rect(239, 191, 263, 207, tl=1, tr=1, br=1, bl=1), RECESS)
    fill_poly(c, rect_pts(242, 193, 260, 201), (46, 50, 62, 255))
    draw_line(c, (242, 193), (260, 193), LOWER_HI, 1.0)
    draw_line(c, (130, 187), (130, 211), SEAM, 2.0)
    fill_poly(c, rect_pts(142, 196, 150, 201), SILVER_HI)
    # Electric-blue tech indicator strips under red dot
    fill_poly(c, rect_pts(210, 194, 221, 197), BLUE_CORE)
    fill_poly(c, rect_pts(223, 193, 232, 198), BLUE_GLOW)
    fill_poly(c, rect_pts(213, 200, 227, 203), BLUE_CORE)
    # Subtle amber serial badge near front of upper receiver
    fill_poly(c, rect_pts(290, 195, 306, 203), (68, 54, 30, 255))
    fill_poly(c, rect_pts(292, 197, 303, 201), AMBER_BADGE)

    # Top rail & flip-up iron sights
    fill_poly(c, rect_pts(132, 182, 314, 186), DARK_SLATE)
    fill_poly(c, rect_pts(134, 182, 312, 183.5), LOWER_HI)
    fill_poly(c, [(146, 182), (151, 176), (160, 176), (163, 182)], UPPER_SHAD)
    fill_poly(c, [(292, 182), (296, 176), (306, 176), (309, 182)], UPPER_SHAD)

    # 6. TOP COMPACT OPEN RED DOT SIGHT
    fill_poly(c, chamfer_rect(182, 175, 224, 184, tl=4, tr=2), UPPER_MAIN)
    fill_poly(c, rect_pts(186, 176, 221, 179), UPPER_HI)
    optic_body = [
        (203, 175), (212, 153), (223, 153), (224, 175),
    ]
    fill_poly(c, optic_body, DARK_SLATE)
    fill_poly(c, [(212, 153), (220, 153), (219, 175), (208, 175)], UPPER_HI)
    fill_poly(c, rect_pts(213, 157, 221, 163), BLUE_DARK)
    fill_poly(c, rect_pts(214, 158, 220, 162), BLUE_CORE)
    fill_poly(c, rect_pts(216, 159, 219, 161), BLUE_GLOW)
    fill_poly(c, rect_pts(210, 167, 221, 169), SILVER_HI)

    # 7. DROPPED KRISS VECTOR LOWER RECEIVER
    lower_poly = [
        (193, 211), (273, 211),
        (273, 240), (252, 290),
        (236, 296), (216, 296),
        (204, 290), (184, 290),
        (190, 232),
    ]
    fill_poly(c, lower_poly, LOWER_MAIN)
    lower_mask = poly_mask(lower_poly)
    facet_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    fill_poly(facet_layer, [(193, 211), (273, 211), (273, 217), (193, 217)], LOWER_HI)
    fill_poly(facet_layer, [(202, 258), (260, 234), (252, 290), (216, 296), (184, 290)], LOWER_FACET)
    fill_poly(facet_layer, [(184, 283), (256, 283), (252, 296), (184, 296)], LOWER_SHAD)
    paste_masked(c, facet_layer, lower_mask)

    draw_line(c, (196, 220), (264, 220), SEAM, 1.6)
    draw_line(c, (264, 220), (247, 284), SEAM, 1.6)
    draw_line(c, (247, 284), (208, 284), SEAM, 1.6)

    # Electric-blue diagonal glow strip
    fill_poly(c, [(200, 224), (208, 224), (202, 250), (194, 248)], BLUE_DARK)
    fill_poly(c, [(201, 226), (207, 226), (201, 248), (196, 246)], BLUE_CORE)
    fill_poly(c, [(203, 228), (206, 228), (201, 244), (199, 243)], BLUE_GLOW)

    # White Origami / Bird-Wing Emblem
    origami_main = [
        (221, 223), (233, 238), (229, 251), (213, 260),
        (222, 246), (219, 242), (224, 235),
    ]
    origami_right_wing = [
        (233, 238), (243, 228), (238, 247), (229, 251),
    ]
    fill_poly(c, origami_main, WHITE_MARK)
    fill_poly(c, origami_right_wing, WHITE_SHAD)
    draw_line(c, (224, 235), (229, 251), (170, 178, 196, 255), 1.0)
    fill_poly(c, [(228, 252), (235, 249), (230, 262)], BLUE_CORE)
    fill_poly(c, [(230, 252), (233, 251), (230, 258)], BLUE_GLOW)

    draw_circle(c, 206, 287, 3.0, UPPER_SHAD, outline=SEAM, width=1.0)
    draw_circle(c, 245, 283, 2.6, UPPER_SHAD, outline=SEAM, width=1.0)

    # 8. MID-FORWARD RECEIVER HOUSING
    mid_housing = chamfer_rect(271, 211, 332, 238, br=3)
    fill_poly(c, mid_housing, UPPER_MAIN)
    fill_poly(c, rect_pts(271, 211, 332, 216), LOWER_HI)
    fill_poly(c, rect_pts(271, 233, 332, 238), UPPER_SHAD)
    fill_poly(c, rect_pts(281, 220, 322, 228), RECESS)
    fill_poly(c, rect_pts(283, 221, 297, 227), SILVER_DARK)
    fill_poly(c, rect_pts(302, 222, 319, 226), BLUE_CORE)
    fill_poly(c, rect_pts(304, 223, 317, 225), BLUE_GLOW)
    fill_poly(c, [(324, 221), (329, 224), (324, 227)], WHITE_MARK)

    # 9. FORWARD-RAKED SKELETONIZED METAL FOREGRIP
    fg_outer = [
        (284, 237), (313, 237),
        (291, 304), (263, 296),
    ]
    fill_poly(c, fg_outer, SILVER_MAIN)
    fill_poly(c, [(307, 237), (313, 237), (291, 304), (285, 302)], SILVER_HI)
    fill_poly(c, [(284, 237), (290, 237), (269, 298), (263, 296)], SILVER_DARK)
    fill_poly(c, [(262, 294), (293, 303), (291, 308), (260, 299)], SILVER_HI)
    for i in range(3):
        wy0 = 244 + i * 17.5
        wy1 = wy0 + 12.2
        wx0 = 287.5 - i * 5.6
        wx1 = wx0 + 16.5
        erase_poly(c, [(wx0, wy0), (wx1, wy0), (wx1 - 3.9, wy1), (wx0 - 3.9, wy1)])

    # 10. HANDGUARD WITH 3 DIAGONAL COOLING SLOTS
    hg_outer = [
        (321, 192), (378, 192),
        (390, 206), (393, 206),
        (393, 239), (386, 243),
        (328, 243), (321, 236),
    ]
    fill_poly(c, hg_outer, UPPER_MAIN)
    fill_poly(c, [(321, 192), (378, 192), (387, 203), (321, 203)], LOWER_HI)
    fill_poly(c, rect_pts(328, 236, 390, 243), DARK_SLATE)
    fill_poly(c, rect_pts(331, 243, 385, 247), RUBBER_DARK)
    fill_poly(c, chamfer_rect(337, 196, 372, 201, tl=1, tr=1, br=1, bl=1), RECESS)
    fill_poly(c, [(330, 207), (389, 207), (389, 234), (330, 234)], HG_PLATE)
    fill_poly(c, rect_pts(330, 207, 389, 210), SILVER_SHAD)
    for i in range(3):
        sx = 344 + i * 15
        slot = [(sx + 6, 211), (sx + 12.5, 211), (sx + 4.5, 230), (sx - 2, 230)]
        fill_poly(c, slot, RECESS)
        draw_line(c, (sx + 12.5, 212), (sx + 5, 230), SILVER_HI, 1.3)

    # 11. ELONGATED RECTANGULAR LIGHT-GRAY MUZZLE SHROUD
    shroud_x0, shroud_x1 = 392, 480
    shroud_y0, shroud_y1 = 207, 234
    fill_poly(c, rect_pts(shroud_x0, shroud_y0, shroud_x1, shroud_y1), SILVER_MAIN)
    fill_poly(c, rect_pts(shroud_x0, shroud_y0, shroud_x1, shroud_y0 + 7), SILVER_HI)
    fill_poly(c, rect_pts(shroud_x0, shroud_y1 - 6, shroud_x1, shroud_y1), SILVER_SHAD)
    fill_poly(c, rect_pts(shroud_x0 + 4, 218.5, shroud_x1 - 24, 222.5), SILVER_DARK)
    fill_poly(c, chamfer_rect(456, 214, 477, 227, tl=1, tr=1, br=1, bl=1), UPPER_MAIN, outline=SEAM, width=1.2)
    fill_poly(c, rect_pts(459, 217, 469, 224), LOWER_HI)
    fill_poly(c, rect_pts(471, 216, 475, 225), RECESS)
    fill_poly(c, rect_pts(416, 218.5, 442, 222.5), UPPER_SHAD)

    # 12. ELECTRIC BLUE MUZZLE TIP ACCENTS (crisp top/bottom blue blocks framing recessed bore)
    fill_poly(c, chamfer_rect(480, 206, 491, 235, tr=2, br=2), BLUE_CORE)
    fill_poly(c, rect_pts(480, 206, 489, 213), BLUE_GLOW)
    fill_poly(c, rect_pts(480, 229, 489, 235), BLUE_DARK)
    fill_poly(c, rect_pts(482, 215, 490, 226), UPPER_SHAD)
    fill_poly(c, rect_pts(484, 217, 490, 224), RECESS)

    return finalize_rimworld_sprite(c, outer_px=5.4, large_hole_px=3.2, small_hole_px=2.1)


# ---------------------------------------------------------------------------
# VARIANT 2: 沙漠迷彩配件版 (Desert Camo Tactical KRISS Vector)
# ---------------------------------------------------------------------------

def make_desert_camo_layer(
    base_rgb: Tuple[int, int, int],
    patch_colors: dict[str, Tuple[int, int, int]],
) -> Image.Image:
    """
    Creates authentic tactical desert camouflage (MultiCam Arid / Desert DPM inspired):
    sweeping, elongated horizontal-diagonal interlocking ribbons with concave/convex
    organic contours (zero polka-dot ovals, zero grainy noise).
    """
    layer = Image.new("RGBA", (W, H), (*base_rgb, 255))
    d = ImageDraw.Draw(layer)

    # 1. Pale Khaki / Light Sand sweeping horizontal-diagonal bands
    khaki = (*patch_colors["khaki"], 255)
    khaki_ribbons = [
        # Stock upper-left to mid-cheek sweep
        [(28, 186), (68, 184), (82, 194), (66, 208), (52, 204), (44, 222), (28, 216)],
        # Stock lower-front diagonal sweep
        [(84, 198), (116, 184), (124, 198), (104, 216), (86, 228), (74, 218)],
        # Upper receiver rear-mid sweeping band
        [(130, 184), (174, 184), (186, 196), (168, 206), (150, 200), (132, 208)],
        # Upper receiver front-mid to lower-receiver transition
        [(234, 184), (282, 184), (294, 198), (274, 210), (254, 204), (236, 212)],
        # Lower receiver upper-left sweeping patch
        [(188, 212), (222, 210), (232, 226), (216, 236), (202, 230), (186, 240)],
        # Lower receiver lower-right sweeping patch (behind magwell ribs)
        [(230, 256), (266, 242), (274, 260), (256, 288), (232, 296), (222, 282), (238, 272)],
        # Forward nose horizontal sweep
        [(296, 206), (344, 196), (346, 216), (324, 226), (306, 220), (292, 228)],
        # Grip lower sweep
        [(122, 254), (154, 246), (156, 266), (138, 278), (118, 272)],
    ]
    for p in khaki_ribbons:
        d.polygon(sp(chaikin_closed(p, 2)), fill=khaki)

    # 2. Warm Desert Earth Brown interlocking sweeping ribbons
    brown = (*patch_colors["brown"], 255)
    brown_ribbons = [
        # Stock diagonal earth band
        [(56, 202), (86, 186), (100, 196), (86, 218), (66, 242), (46, 256), (34, 246), (52, 226)],
        # Upper receiver mid-rear diagonal band
        [(164, 192), (208, 184), (222, 198), (204, 212), (184, 208), (162, 216)],
        # Upper receiver front earth band
        [(282, 186), (324, 184), (332, 198), (312, 210), (292, 206), (278, 214)],
        # Lower receiver right-mid sweeping band (above V emblem & behind nose)
        [(244, 212), (288, 210), (294, 226), (274, 244), (252, 250), (240, 234)],
        # Lower receiver rear-bottom sweeping band (below V emblem)
        [(182, 250), (212, 242), (222, 262), (214, 288), (192, 294), (178, 278)],
        # Forward nose lower-right earth band
        [(308, 222), (346, 214), (346, 238), (322, 242), (304, 234)],
        # Pistol grip upper-mid diagonal band
        [(130, 214), (160, 208), (158, 232), (140, 244), (126, 236)],
    ]
    for p in brown_ribbons:
        d.polygon(sp(chaikin_closed(p, 2)), fill=brown)

    # 3. Crisp Dark Umber tactical accents (elongated slender horizontal/diagonal slashes — never round!)
    umber = (*patch_colors["umber"], 255)
    umber_slashes = [
        [(68, 190), (96, 188), (92, 198), (64, 202)],
        [(178, 194), (210, 190), (206, 200), (174, 204)],
        [(288, 192), (318, 188), (314, 198), (284, 202)],
        [(252, 224), (280, 218), (276, 230), (248, 234)],
        [(188, 268), (214, 262), (210, 274), (186, 278)],
        [(318, 226), (344, 222), (342, 232), (314, 235)],
        [(40, 238), (62, 230), (58, 242), (36, 248)],
    ]
    for p in umber_slashes:
        d.polygon(sp(chaikin_closed(p, 2)), fill=umber)

    return layer


def apply_camo_poly(
    canvas: Image.Image,
    camo_layer: Image.Image,
    pts: Sequence[Tuple[float, float]],
    top_hi_y: float | None = None,
    bot_shad_y: float | None = None,
    hi_h: float = 5.0,
    shad_h: float = 6.0,
) -> None:
    mask = poly_mask(pts)
    paste_masked(canvas, camo_layer, mask)

    if top_hi_y is not None or bot_shad_y is not None:
        shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        if top_hi_y is not None:
            fill_poly(shade, rect_pts(0, top_hi_y, 512, top_hi_y + hi_h), (255, 248, 232, 52))
        if bot_shad_y is not None:
            fill_poly(shade, rect_pts(0, bot_shad_y - shad_h, 512, bot_shad_y + 20), (35, 26, 16, 68))
        paste_masked(canvas, shade, mask)


def render_vector_desert_camo() -> Image.Image:
    c = Image.new("RGBA", (W, H), (0, 0, 0, 0))

    CAMO_BASE = (198, 170, 122)  # Warm Sand Tan
    CAMO_PATCHES = {
        "khaki": (228, 211, 172),  # Crisp Pale Khaki
        "brown": (146, 113, 74),   # Desert Earth Brown
        "umber": (98, 78, 52),     # Dark Umber Slash Accent
    }
    camo = make_desert_camo_layer(CAMO_BASE, CAMO_PATCHES)

    IRON_DARK = (37, 39, 44, 255)
    IRON_MAIN = (52, 55, 62, 255)
    IRON_HI = (82, 86, 97, 255)
    IRON_SPEC = (108, 113, 126, 255)
    IRON_SHAD = (28, 30, 35, 255)

    SEAM_TAN = (84, 67, 45, 255)
    TAN_HI_EMBOSS = (232, 218, 184, 255)
    SEAM_DARK = (23, 25, 29, 255)
    RECESS = (20, 22, 26, 255)

    OPTIC_GLASS = (196, 138, 42, 255)
    OPTIC_GLINT = (248, 212, 124, 255)

    # 1. TRIANGULAR TACTICAL STOCK
    fill_poly(c, chamfer_rect(22, 189, 36, 254, tl=3, bl=4), IRON_DARK)
    for ry in range(195, 249, 8):
        fill_poly(c, rect_pts(23, ry, 33, ry + 3), IRON_MAIN)

    stock_poly = [
        (35, 189), (122, 187), (122, 211),
        (108, 215), (60, 254), (35, 254),
    ]
    apply_camo_poly(c, camo, stock_poly, top_hi_y=187, bot_shad_y=254, hi_h=6.0, shad_h=6.5)
    draw_line(c, (37, 196), (114, 195), SEAM_TAN, 1.3)
    erase_poly(c, [(51, 206), (94, 206), (51, 241)])
    draw_line(c, (39, 190), (39, 253), SEAM_TAN, 1.6)
    fill_poly(c, chamfer_rect(114, 187, 130, 213, tl=2, bl=2), IRON_MAIN)
    fill_poly(c, rect_pts(114, 187, 130, 192), IRON_HI)
    draw_circle(c, 122, 205, 3.0, IRON_SHAD, outline=SEAM_DARK, width=1.0)
    fill_poly(c, chamfer_rect(40, 242, 48, 249, tl=1, tr=1, br=1, bl=1), IRON_DARK)

    # 2. PISTOL GRIP & NATURAL ANGLED LOWER BRIDGE (matches real Vector ergonomics from Ref 2)
    grip_poly = [
        (130, 210), (158, 210),
        (144, 283), (117, 275),
    ]
    apply_camo_poly(c, camo, grip_poly, top_hi_y=210, bot_shad_y=283, hi_h=4, shad_h=6)
    grip_panel = [(132, 223), (150, 223), (139, 271), (123, 265)]
    fill_poly(c, grip_panel, (118, 95, 65, 255), outline=SEAM_TAN, width=1.2)
    for i in range(5):
        gy = 230 + i * 8
        gx = 131 - i * 1.9
        draw_line(c, (gx, gy), (gx + 14, gy + 3), SEAM_TAN, 1.6)
    # Naturally angled connecting bridge from grip heel up-right/down-right to dropped receiver rear
    grip_bridge = [(141, 271), (190, 278), (190, 289), (136, 283)]
    apply_camo_poly(c, camo, grip_bridge, bot_shad_y=289, shad_h=5)
    draw_circle(c, 183, 283, 2.8, IRON_DARK, outline=SEAM_TAN, width=0.8)

    # Trigger guard + matte black trigger
    tg_outer = [(150, 210), (193, 210), (189, 236), (148, 236)]
    apply_camo_poly(c, camo, tg_outer, bot_shad_y=236, shad_h=4)
    erase_poly(c, [(155, 214), (185, 214), (182, 229), (152, 229)])
    fill_poly(c, [(166, 213), (171, 213), (169, 225), (164, 227), (163, 223), (166, 220)], IRON_DARK)

    # 3. ANGLED EXTENDED MAGAZINE
    mag_dx = -34.0
    mag_top_x = 226.0
    mag_top_y = 281.0
    mag_w = 25.0
    mag_h = 89.0
    mag_poly = parallelogram(mag_top_x, mag_top_y, mag_w, mag_h, mag_dx)
    fill_poly(c, mag_poly, IRON_MAIN)
    fill_poly(c, parallelogram(mag_top_x + mag_w - 5, mag_top_y, 5, mag_h, mag_dx), IRON_HI)
    fill_poly(c, parallelogram(mag_top_x, mag_top_y, 5, mag_h, mag_dx), IRON_SHAD)
    bx0 = mag_top_x + mag_dx - 2
    by0 = mag_top_y + mag_h - 5
    fill_poly(c, [
        (bx0, by0), (bx0 + mag_w + 5, by0 + 9),
        (bx0 + mag_w + 3, by0 + 16), (bx0 - 2, by0 + 7),
    ], IRON_DARK)
    draw_line(c, (bx0 + 1, by0 + 2), (bx0 + mag_w + 4, by0 + 10), IRON_HI, 1.3)

    # 4. VERTICAL FOREGRIP + FRONT HANDSTOP
    fill_poly(c, rect_pts(274, 238, 334, 244), IRON_DARK)
    fill_poly(c, [(322, 244), (334, 244), (330, 259), (324, 257)], IRON_MAIN)
    vfg = [
        (291, 243), (316, 243),
        (315, 297), (310, 303),
        (297, 303), (292, 297),
    ]
    fill_poly(c, vfg, IRON_MAIN)
    fill_poly(c, rect_pts(310, 244, 315, 297), IRON_HI)
    fill_poly(c, rect_pts(292, 244, 298, 297), IRON_SHAD)
    fill_poly(c, rect_pts(289, 243, 318, 251), IRON_DARK)
    draw_circle(c, 298, 247, 1.8, IRON_HI)
    draw_circle(c, 309, 247, 1.8, IRON_HI)
    for gy in range(258, 292, 7):
        fill_poly(c, rect_pts(296, gy, 311, gy + 2.5), IRON_DARK)

    # 5. UPPER & DROPPED LOWER KRISS VECTOR RECEIVER
    upper_poly = chamfer_rect(128, 186, 342, 214, tl=2, tr=3)
    apply_camo_poly(c, camo, upper_poly, top_hi_y=186, bot_shad_y=214, hi_h=5, shad_h=5)

    nose_poly = chamfer_rect(272, 212, 342, 239, br=3)
    apply_camo_poly(c, camo, nose_poly, bot_shad_y=239, shad_h=5.5)

    lower_poly = [
        (192, 212), (276, 212),
        (276, 239), (256, 291),
        (240, 296), (216, 296),
        (204, 290), (184, 290),
        (190, 234),
    ]
    apply_camo_poly(c, camo, lower_poly, bot_shad_y=296, shad_h=8)

    draw_line(c, (192, 213), (341, 213), SEAM_TAN, 1.6)
    for i in range(6):
        ry = 244 + i * 7.5
        rx = 272 - i * 2.8
        draw_line(c, (rx - 6.5, ry), (rx, ry + 2), SEAM_TAN, 2.0)

    # Iconic recessed "V" relief emblem with crisp embossed edge
    v_emblem = [
        (213, 240), (221, 240), (227, 258),
        (233, 240), (241, 240), (230, 270), (224, 270),
    ]
    fill_poly(c, v_emblem, (118, 94, 62, 255), outline=SEAM_TAN, width=1.1)
    draw_line(c, (242, 241), (231, 271), TAN_HI_EMBOSS, 1.2)
    draw_line(c, (224, 271), (231, 271), TAN_HI_EMBOSS, 1.2)
    fill_poly(c, chamfer_rect(198, 248, 204, 276, tl=2, tr=2, br=2, bl=2), IRON_DARK)

    # Matte black Vector controls & hardware
    fill_poly(c, rect_pts(258, 205, 314, 214), RECESS)
    fill_poly(c, chamfer_rect(262, 206, 308, 213, tl=1, tr=1, br=1, bl=1), IRON_MAIN)
    fill_poly(c, rect_pts(262, 206, 278, 213), IRON_HI)
    fill_poly(c, chamfer_rect(230, 192, 254, 204, tl=1, tr=1, br=1, bl=1), IRON_DARK)
    fill_poly(c, rect_pts(233, 194, 251, 201), IRON_MAIN)
    fill_poly(c, chamfer_rect(142, 195, 156, 201, tl=2, tr=2, br=2, bl=2), IRON_DARK)
    fill_poly(c, chamfer_rect(180, 196, 194, 202, tl=2, tr=2, br=2, bl=2), IRON_DARK)
    for (px, py) in [(202, 201), (272, 201), (206, 285), (248, 281), (316, 224)]:
        draw_circle(c, px, py, 3.0, IRON_DARK, outline=SEAM_TAN, width=0.9)
        draw_circle(c, px, py, 1.3, IRON_HI)

    # 6. TOP PICATINNY RAIL, FOLDING IRON SIGHTS & COMPACT REFLEX RED DOT SIGHT
    fill_poly(c, rect_pts(132, 180, 338, 186), IRON_DARK)
    for rx in range(136, 334, 10):
        fill_poly(c, rect_pts(rx, 178, rx + 6, 182), IRON_MAIN)
    fill_poly(c, chamfer_rect(140, 172, 165, 181, tl=3, tr=2), IRON_MAIN)
    fill_poly(c, rect_pts(143, 173, 163, 176), IRON_HI)
    fill_poly(c, chamfer_rect(306, 172, 332, 181, tl=2, tr=3), IRON_MAIN)
    fill_poly(c, rect_pts(308, 173, 330, 176), IRON_HI)

    fill_poly(c, chamfer_rect(185, 169, 219, 181, tl=1, tr=1), IRON_DARK)
    fill_poly(c, rect_pts(187, 171, 217, 174), IRON_MAIN)
    draw_circle(c, 193, 175, 2.0, IRON_HI)
    draw_circle(c, 211, 175, 2.0, IRON_HI)
    fill_poly(c, chamfer_rect(188, 151, 216, 170, tl=6, tr=6), IRON_MAIN)
    fill_poly(c, chamfer_rect(191, 152, 213, 156, tl=3, tr=3), IRON_HI)
    fill_poly(c, chamfer_rect(193, 155, 211, 166, tl=3, tr=3), IRON_SHAD)
    fill_poly(c, [(195, 157), (206, 157), (202, 165), (195, 165)], OPTIC_GLASS)
    fill_poly(c, [(196, 158), (201, 158), (199, 162), (196, 162)], OPTIC_GLINT)

    # 7. TACTICAL SUPPRESSOR
    fill_poly(c, rect_pts(342, 214, 356, 228), IRON_DARK)
    fill_poly(c, rect_pts(342, 214, 356, 218), IRON_HI)
    fill_poly(c, chamfer_rect(355, 209, 369, 233, tl=2, tr=1, br=1, bl=2), IRON_MAIN)
    fill_poly(c, rect_pts(355, 209, 369, 214), IRON_HI)
    fill_poly(c, rect_pts(355, 228, 369, 233), IRON_SHAD)
    for ky in range(214, 229, 4):
        draw_line(c, (358, ky), (366, ky), SEAM_DARK, 1.4)

    sup_x0, sup_x1 = 369, 490
    sup_y0, sup_y1 = 207, 235
    fill_poly(c, chamfer_rect(sup_x0, sup_y0, sup_x1, sup_y1, tr=3, br=3), IRON_MAIN)
    fill_poly(c, rect_pts(sup_x0, sup_y0, sup_x1 - 2, sup_y0 + 7), IRON_HI)
    fill_poly(c, rect_pts(sup_x0, sup_y0 + 2, sup_x1 - 3, sup_y0 + 4.5), IRON_SPEC)
    fill_poly(c, rect_pts(sup_x0, sup_y1 - 7, sup_x1 - 2, sup_y1), IRON_SHAD)
    for bx in (390, 458, 479):
        draw_line(c, (bx, sup_y0 + 1), (bx, sup_y1 - 1), SEAM_DARK, 1.8)
        draw_line(c, (bx + 2, sup_y0 + 2), (bx + 2, sup_y1 - 2), IRON_HI, 1.0)
    for fy in (217, 224):
        fill_poly(c, rect_pts(398, fy, 450, fy + 2.5), IRON_SHAD)
    fill_poly(c, chamfer_rect(481, sup_y0 + 1, 490, sup_y1 - 1, tr=2, br=2), IRON_DARK)
    fill_poly(c, rect_pts(481, sup_y0 + 2, 488, sup_y0 + 7), IRON_MAIN)

    return finalize_rimworld_sprite(c, outer_px=5.4, large_hole_px=3.2, small_hole_px=2.1)


# ---------------------------------------------------------------------------
# Showcase & Inspection Sheet Builder
# ---------------------------------------------------------------------------

def build_showcase(
    duwu: Image.Image,
    camo: Image.Image,
    out_path: Path,
    version_label: str = "v3 Final",
) -> None:
    CW, CH = 1600, 1220
    sheet = Image.new("RGBA", (CW, CH), (24, 27, 34, 255))
    d = ImageDraw.Draw(sheet)

    try:
        font_title = ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc", 24)
        font_sub = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 16)
        font_cjk = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 14)
    except Exception:
        font_title = ImageFont.load_default()
        font_sub = font_title
        font_cjk = font_title

    d.text((30, 18), f"KRISS Vector — starcct RimWorld 2D 武器贴图验收图 (gemini-4-neon | {version_label})", fill=(238, 242, 250, 255), font=font_title)
    d.text((30, 50), "512x512 RGBA 透明底 | 90° 正交侧视枪口朝右 | 8x 超采样程序化矢量 + 自适应外轮廓 + 严格黑底反走样", fill=(156, 166, 186, 255), font=font_sub)

    panels = [
        (30, 86, 512, 340, (44, 49, 58, 255), duwu, "1. 还原「独舞」版 — 100% 原始尺寸 (深灰底)"),
        (562, 86, 512, 340, (44, 49, 58, 255), camo, "2. 沙漠迷彩配件版 — 100% 原始尺寸 (深灰底)"),
        (1094, 86, 476, 162, (206, 212, 220, 255), duwu, "浅色底透明边缘检查 — 「独舞」版"),
        (1094, 264, 476, 162, (206, 212, 220, 255), camo, "浅色底透明边缘检查 — 沙漠迷彩配件版"),
    ]
    for (x, y, pw, ph, bg, img, title) in panels:
        d.rounded_rectangle([x, y, x + pw, y + ph], radius=10, fill=bg, outline=(72, 78, 92, 255), width=2)
        if pw == 512:
            crop = img.crop((0, 96, 512, 416))
            sheet.alpha_composite(crop, (x, y + 18))
        else:
            scaled = img.crop((10, 110, 502, 385)).resize((260, 145), Image.Resampling.LANCZOS)
            sheet.alpha_composite(scaled, (x + (pw - 260) // 2, y + 16))
        txt_col = (232, 238, 248, 255) if bg[0] < 120 else (28, 32, 40, 255)
        d.text((x + 12, y + 6), title, fill=txt_col, font=font_cjk)

    d.text((30, 444), "局部特写 (2x 放大检视：机匣徽标、蓝光细节、镂空前握把、散热槽、条带沙漠迷彩与消音器)", fill=(210, 218, 232, 255), font=font_sub)
    crops = [
        (duwu, (16, 160, 266, 300), "独舞：枪托细连杆 + 机匣鸟翼 + 蓝光"),
        (duwu, (254, 166, 500, 306), "独舞：镂空前握把 + 散热槽 + 蓝饰枪口"),
        (camo, (16, 160, 266, 300), "沙漠迷彩：三角枪托 + 条带迷彩 + V标"),
        (camo, (254, 166, 500, 306), "沙漠迷彩：垂直握把 + 哑光黑铁消音器"),
    ]
    for idx, (img, box, label_txt) in enumerate(crops):
        cx = 30 + idx * 390
        cy = 474
        cw, ch = 374, 246
        d.rounded_rectangle([cx, cy, cx + cw, cy + ch], radius=8, fill=(50, 56, 66, 255), outline=(80, 88, 104, 255), width=2)
        sub = img.crop(box)
        zoom = sub.resize((354, int(354 * sub.height / sub.width)), Image.Resampling.NEAREST)
        sheet.alpha_composite(zoom, (cx + 10, cy + 32))
        d.text((cx + 10, cy + 7), label_txt, fill=(228, 234, 246, 255), font=font_cjk)

    d.text((30, 742), "RimWorld 实机多底色与缩放可读性测试 (128px / 64px / 48px)", fill=(210, 218, 232, 255), font=font_sub)
    rw_bgs = [
        ("温带草地 (RimWorld Grass)", (96, 114, 72, 255)),
        ("沙漠沙地 (RimWorld Desert)", (176, 152, 112, 255)),
        ("深色钢板 (Dark Steel Floor)", (56, 60, 68, 255)),
        ("浅色界面 (Light UI Card)", (214, 218, 224, 255)),
    ]
    for i, (bg_name, bg_col) in enumerate(rw_bgs):
        bx = 30 + i * 390
        by = 774
        bw, bh = 374, 416
        d.rounded_rectangle([bx, by, bx + bw, by + bh], radius=8, fill=bg_col, outline=(80, 88, 104, 255), width=2)
        txt_col = (240, 244, 250, 255) if sum(bg_col[:3]) < 360 else (28, 32, 38, 255)
        d.text((bx + 12, by + 10), bg_name, fill=txt_col, font=font_cjk)

        d128 = duwu.resize((128, 128), Image.Resampling.LANCZOS)
        c128 = camo.resize((128, 128), Image.Resampling.LANCZOS)
        d.text((bx + 12, by + 36), "128px:", fill=txt_col, font=font_cjk)
        sheet.alpha_composite(d128, (bx + 36, by + 56))
        sheet.alpha_composite(c128, (bx + 206, by + 56))

        d64 = duwu.resize((64, 64), Image.Resampling.LANCZOS)
        c64 = camo.resize((64, 64), Image.Resampling.LANCZOS)
        d.text((bx + 12, by + 204), "64px:", fill=txt_col, font=font_cjk)
        sheet.alpha_composite(d64, (bx + 68, by + 228))
        sheet.alpha_composite(c64, (bx + 238, by + 228))

        d48 = duwu.resize((48, 48), Image.Resampling.LANCZOS)
        c48 = camo.resize((48, 48), Image.Resampling.LANCZOS)
        d.text((bx + 12, by + 314), "48px:", fill=txt_col, font=font_cjk)
        sheet.alpha_composite(d48, (bx + 76, by + 338))
        sheet.alpha_composite(c48, (bx + 246, by + 338))

    sheet.convert("RGB").save(out_path, "PNG")


def verify_metrics(img: Image.Image, name: str) -> None:
    arr = np.array(img)
    alpha = arr[:, :, 3]
    ys, xs = np.where(alpha > 0)
    x0, x1 = int(xs.min()), int(xs.max())
    y0, y1 = int(ys.min()), int(ys.max())
    semi = (alpha > 0) & (alpha < 255)
    non_black_semi = int(np.sum(semi & ((arr[:, :, 0] > 0) | (arr[:, :, 1] > 0) | (arr[:, :, 2] > 0))))
    print(f"[{name}] size={img.size} bbox=({x0},{y0})-({x1},{y1}) w={x1-x0+1} h={y1-y0+1} center=({(x0+x1)/2:.1f},{(y0+y1)/2:.1f}) non_black_semi={non_black_semi}")


def main() -> None:
    FINAL_DIR.mkdir(parents=True, exist_ok=True)
    ITER_DIR.mkdir(parents=True, exist_ok=True)

    duwu = render_vector_duwu()
    camo = render_vector_desert_camo()

    verify_metrics(duwu, "Vector_Duwu")
    verify_metrics(camo, "Vector_DesertCamo")

    duwu_path = FINAL_DIR / "Vector_Duwu.png"
    camo_path = FINAL_DIR / "Vector_DesertCamo.png"
    showcase_path = OUT_DIR / "showcase_comparison.png"

    duwu.save(duwu_path, "PNG")
    camo.save(camo_path, "PNG")
    build_showcase(duwu, camo, showcase_path, version_label="v3 Final")
    print(f"Saved: {duwu_path}, {camo_path}, {showcase_path}")


if __name__ == "__main__":
    main()
