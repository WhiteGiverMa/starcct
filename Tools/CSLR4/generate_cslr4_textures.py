"""Deterministic texture generator for AyameICCT CS/LR4 Sniper Rifle & fire-mode UI icons.

Requires Python 3.13+ with NumPy, SciPy, OpenCV, and Pillow. Zero randomness.

Outputs:
- Textures/Things/Item/Equipment/WeaponRanged/CSLR4.png   (512x512 RGBA, black-matted AA)
- Textures/UI/Icons/CSLR4_Mode_Scout.png                  (256x256 RGBA, tactical neon-green >>>)
- Textures/UI/Icons/CSLR4_Mode_Precision.png              (256x256 RGBA, tactical crimson/gold scope reticle)

Usage from repo root:
    py -3.15 Tools/CSLR4/generate_cslr4_textures.py
    py -3.15 Tools/CSLR4/generate_cslr4_textures.py --preview <temp_dir>
"""

import argparse
import hashlib
import json
from pathlib import Path
import cv2
import numpy as np
from scipy.ndimage import distance_transform_edt
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
WEAPON_OUT = ROOT / "Textures/Things/Item/Equipment/WeaponRanged/CSLR4.png"
SCOUT_ICON_OUT = ROOT / "Textures/UI/Icons/CSLR4_Mode_Scout.png"
PRECISION_ICON_OUT = ROOT / "Textures/UI/Icons/CSLR4_Mode_Precision.png"


# ---------------------------------------------------------------------------
# Shared Supersampled Vector Helpers
# ---------------------------------------------------------------------------


def _S(pts, k: float) -> np.ndarray:
    arr = np.asarray(pts, dtype=np.float64) * k * 16.0
    return np.round(arr).astype(np.int32)


def bezier_quad(p0, p1, p2, steps=20):
    t = np.linspace(0.0, 1.0, steps + 1)[:, None]
    p0, p1, p2 = np.array(p0), np.array(p1), np.array(p2)
    pts = (1 - t) ** 2 * p0 + 2 * (1 - t) * t * p1 + t**2 * p2
    return [tuple(p) for p in pts]


def bezier_cubic(p0, p1, p2, p3, steps=28):
    t = np.linspace(0.0, 1.0, steps + 1)[:, None]
    p0, p1, p2, p3 = np.array(p0), np.array(p1), np.array(p2), np.array(p3)
    pts = (
        (1 - t) ** 3 * p0
        + 3 * (1 - t) ** 2 * t * p1
        + 3 * (1 - t) * t**2 * p2
        + t**3 * p3
    )
    return [tuple(p) for p in pts]


def rounded_poly(vertices, radii, steps=10):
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


def rrect_pts(x0, y0, x1, y1, r, steps=10):
    return rounded_poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], r, steps=steps)


def poly_mask(pts, ss: int, k: float) -> np.ndarray:
    m = np.zeros((ss, ss), dtype=np.uint8)
    cv2.fillPoly(m, [_S(pts, k)], 255, lineType=cv2.LINE_AA, shift=4)
    return m


def paint_layer(canvas: np.ndarray, fill_img_or_color, alpha_mask_u8: np.ndarray):
    a = (alpha_mask_u8.astype(np.float32) / 255.0)[:, :, None]
    if isinstance(fill_img_or_color, (tuple, list)):
        col = np.array(fill_img_or_color, dtype=np.float32)[None, None, :]
        canvas[:] = canvas * (1.0 - a) + col * a
    else:
        canvas[:] = canvas * (1.0 - a) + fill_img_or_color * a


def stroke_poly(
    canvas: np.ndarray,
    pts,
    color,
    width_design: float,
    ss: int,
    k: float,
    closed: bool = True,
):
    if width_design <= 0:
        return
    m = np.zeros((ss, ss), dtype=np.uint8)
    px_w = max(1, int(round(width_design * k)))
    cv2.polylines(
        m,
        [_S(pts, k)],
        isClosed=closed,
        color=255,
        thickness=px_w,
        lineType=cv2.LINE_AA,
        shift=4,
    )
    paint_layer(canvas, color, m)


def cylinder_shader_v(
    ss: int,
    k: float,
    y_top: float,
    y_bot: float,
    base_rgb,
    hi_rgb,
    shadow_rgb,
    hi_pos: float = 0.28,
    hi_width: float = 0.15,
) -> np.ndarray:
    ys = np.arange(ss, dtype=np.float32) / k
    t = np.clip((ys - y_top) / max(0.5, y_bot - y_top), 0.0, 1.0)
    body_w = np.maximum(0.0, np.sin(np.pi * t)) ** 0.75
    hi_w = np.exp(-0.5 * ((t - hi_pos) / hi_width) ** 2)
    sh_w = np.clip((t - 0.62) / 0.38, 0.0, 1.0) ** 1.2

    base = np.array(base_rgb, dtype=np.float32)
    hi = np.array(hi_rgb, dtype=np.float32)
    sh = np.array(shadow_rgb, dtype=np.float32)

    row_rgb = sh[None, :] * (1.0 - body_w[:, None]) + base[None, :] * body_w[:, None]
    row_rgb = row_rgb * (1.0 - 0.55 * sh_w[:, None]) + sh[None, :] * (
        0.55 * sh_w[:, None]
    )
    row_rgb = row_rgb * (1.0 - hi_w[:, None]) + hi[None, :] * hi_w[:, None]
    return np.broadcast_to(row_rgb[:, None, :], (ss, ss, 3)).copy()


def linear_shader_v(
    ss: int, k: float, y_top: float, y_bot: float, top_rgb, mid_rgb, bot_rgb
) -> np.ndarray:
    ys = np.arange(ss, dtype=np.float32) / k
    t = np.clip((ys - y_top) / max(0.5, y_bot - y_top), 0.0, 1.0)
    top_c = np.array(top_rgb, dtype=np.float32)
    mid_c = np.array(mid_rgb, dtype=np.float32)
    bot_c = np.array(bot_rgb, dtype=np.float32)
    row_rgb = np.where(
        (t < 0.45)[:, None],
        top_c[None, :] * (1.0 - (t / 0.45)[:, None])
        + mid_c[None, :] * (t / 0.45)[:, None],
        mid_c[None, :] * (1.0 - ((t - 0.45) / 0.55)[:, None])
        + bot_c[None, :] * ((t - 0.45) / 0.55)[:, None],
    )
    return np.broadcast_to(row_rgb[:, None, :], (ss, ss, 3)).copy()


# ---------------------------------------------------------------------------
# 1. CS/LR4 Weapon Sprite (512x512, 8x SSAA = 4096x4096)
# ---------------------------------------------------------------------------


def build_cslr4_weapon() -> Image.Image:
    SS, OUT = 4096, 512
    K = SS / OUT

    SEAM = (14, 15, 18)
    CREVICE = (24, 26, 30)

    POLY_TOP = (80, 84, 90)
    POLY_MID = (62, 65, 71)
    POLY_BOT = (42, 44, 49)
    POLY_PANEL = (68, 72, 78)
    POLY_RECESS = (46, 49, 55)
    POLY_POCKET_HI = (84, 88, 96)
    POLY_RIM_HI = (102, 107, 115)

    STEEL_BASE = (60, 64, 70)
    STEEL_HI = (126, 132, 140)
    STEEL_SHAD = (30, 33, 37)

    RUBBER_TOP = (50, 52, 56)
    RUBBER_BASE = (33, 35, 39)
    RUBBER_SHAD = (20, 21, 24)

    CHROME_HI = (228, 232, 236)
    CHROME_MID = (176, 180, 186)
    CHROME_WARM = (162, 160, 156)
    CHROME_SHAD = (98, 102, 108)

    canvas = np.zeros((SS, SS, 3), dtype=np.float32)
    sil_mask = np.zeros((SS, SS), dtype=np.uint8)
    fine_sil_mask = np.zeros((SS, SS), dtype=np.uint8)

    def pmask(pts):
        return poly_mask(pts, SS, K)

    def stroke(target, pts, color, w, closed=True):
        stroke_poly(target, pts, color, w, SS, K, closed=closed)

    def draw_pocket(target, pts, fill_color, seam_color, rim_hi_color, seam_w=0.95):
        pm = pmask(pts)
        paint_layer(target, fill_color, pm)
        sh_shift = np.zeros_like(pm)
        sh_shift[7:, 4:] = pm[:-7, :-4]
        top_inner_sh = np.minimum(pm, 255 - sh_shift)
        paint_layer(target, (28, 30, 34), (top_inner_sh * 0.68).astype(np.uint8))

        hi_shift = np.zeros_like(pm)
        hi_shift[:-6, :-4] = pm[6:, 4:]
        bot_inner_hi = np.minimum(pm, 255 - hi_shift)
        paint_layer(target, rim_hi_color, (bot_inner_hi * 0.55).astype(np.uint8))
        stroke(target, pts, seam_color, seam_w, closed=True)

    def add_part(pts, fill, seam_w=1.35, in_silhouette=True):
        m = pmask(pts)
        if in_silhouette:
            np.maximum(sil_mask, m, out=sil_mask)
        paint_layer(canvas, fill, m)
        if seam_w > 0:
            stroke(canvas, pts, SEAM, seam_w, closed=True)
        return m

    # 1. Free-floating heavy barrel
    barrel_pts = [
        (232.0, 244.3),
        (493.8, 244.6),
        (494.5, 245.4),
        (494.5, 253.2),
        (493.8, 254.0),
        (232.0, 254.3),
    ]
    barrel_grad = cylinder_shader_v(
        SS,
        K,
        244.3,
        254.3,
        STEEL_BASE,
        STEEL_HI,
        STEEL_SHAD,
        hi_pos=0.30,
        hi_width=0.14,
    )
    add_part(barrel_pts, barrel_grad, seam_w=1.35)
    stroke(canvas, [(491.8, 244.8), (491.8, 253.8)], SEAM, 1.0, closed=False)

    # 2. Folded forward bipod
    spigot_grad = cylinder_shader_v(
        SS,
        K,
        260.2,
        264.8,
        STEEL_BASE,
        (108, 114, 122),
        STEEL_SHAD,
        hi_pos=0.32,
        hi_width=0.18,
    )
    add_part(rrect_pts(340.5, 260.2, 357.5, 264.8, 0.9), spigot_grad, seam_w=1.15)
    add_part(rrect_pts(349.0, 263.8, 363.5, 274.2, 1.5), RUBBER_BASE, seam_w=1.25)
    add_part(
        rrect_pts(353.0, 267.0, 360.5, 273.0, 1.0),
        POLY_MID,
        seam_w=0.85,
        in_silhouette=False,
    )

    add_part(rrect_pts(359.0, 261.0, 413.5, 267.6, 1.5), RUBBER_SHAD, seam_w=1.05)
    bipod_leg_grad = cylinder_shader_v(
        SS,
        K,
        263.2,
        271.8,
        (54, 57, 63),
        (98, 104, 112),
        (26, 28, 32),
        hi_pos=0.30,
        hi_width=0.16,
    )
    add_part(rrect_pts(360.5, 263.2, 415.0, 271.8, 1.7), bipod_leg_grad, seam_w=1.25)
    stroke(canvas, [(366.0, 269.2), (407.0, 269.2)], SEAM, 0.85, closed=False)
    foot_grad = linear_shader_v(
        SS, K, 260.5, 273.5, RUBBER_TOP, RUBBER_BASE, RUBBER_SHAD
    )
    add_part(rrect_pts(413.0, 260.5, 420.0, 273.5, 1.7), foot_grad, seam_w=1.25)

    # 3. 5-round box magazine
    mag_pts = [(179.5, 280.5), (213.5, 280.5), (212.8, 292.8), (179.8, 294.2)]
    mag_grad = linear_shader_v(
        SS, K, 280.5, 294.2, (56, 60, 66), (45, 48, 54), (30, 32, 36)
    )
    add_part(mag_pts, mag_grad, seam_w=1.35)
    add_part(
        [(179.2, 292.0), (213.4, 290.8), (213.2, 293.4), (179.4, 294.6)],
        RUBBER_BASE,
        seam_w=1.05,
    )
    for mx in (187.5, 196.0, 204.5):
        stroke(
            canvas, [(mx, 283.2), (mx - 0.2, 290.5)], (72, 76, 82), 0.9, closed=False
        )

    # 4. Low-profile steel receiver & stainless bolt carrier
    rec_pts = [
        (145.0, 251.5),
        (156.5, 243.6),
        (235.5, 243.6),
        (236.5, 244.8),
        (236.5, 254.5),
        (145.0, 254.5),
    ]
    rec_grad = cylinder_shader_v(
        SS,
        K,
        243.6,
        254.5,
        (64, 68, 74),
        (108, 114, 122),
        (40, 43, 48),
        hi_pos=0.26,
        hi_width=0.16,
    )
    add_part(rec_pts, rec_grad, seam_w=1.35)

    bolt_grad = cylinder_shader_v(
        SS,
        K,
        245.2,
        249.6,
        CHROME_MID,
        CHROME_HI,
        CHROME_SHAD,
        hi_pos=0.35,
        hi_width=0.22,
    )
    bolt_pts = rrect_pts(180.0, 245.3, 213.5, 249.5, 0.9)
    paint_layer(canvas, bolt_grad, pmask(bolt_pts))
    stroke(canvas, bolt_pts, SEAM, 1.05, closed=True)

    # 5. Front elevated NV / mirage Picatinny bridge
    bridge_pts = [
        (299.5, 254.0),
        (311.5, 240.6),
        (349.0, 240.6),
        (342.5, 254.0),
        (335.5, 254.0),
        (340.0, 244.2),
        (314.5, 244.2),
        (307.5, 254.0),
    ]
    bridge_grad = linear_shader_v(SS, K, 240.2, 254.0, POLY_TOP, POLY_MID, POLY_BOT)
    add_part(bridge_pts, bridge_grad, seam_w=1.2)
    for tx in np.linspace(313.0, 345.0, 8):
        add_part(rrect_pts(tx, 238.9, tx + 2.6, 241.2, 0.35), POLY_TOP, seam_w=0.8)
    stroke(canvas, [(312.2, 241.5), (347.8, 241.5)], POLY_RIM_HI, 0.8, closed=False)

    # 6. Polymer chassis & high-arch thumbhole stock
    chassis_pts = (
        [(23.0, 252.5), (41.0, 252.5), (100.0, 253.0)]
        + bezier_cubic(
            (100.0, 253.0), (110.0, 255.8), (124.5, 255.8), (136.0, 252.0), steps=16
        )[1:]
        + bezier_quad((136.0, 252.0), (144.0, 249.2), (153.5, 250.8), steps=10)[1:]
        + [
            (155.5, 253.6),
            (343.5, 253.4),
            (344.2, 254.4),
            (344.2, 267.8),
            (343.0, 268.8),
            (244.0, 273.2),
        ]
        + bezier_quad((244.0, 273.2), (229.5, 274.0), (215.0, 282.5), steps=14)[1:]
        + [(178.0, 282.5), (175.5, 286.8), (150.5, 286.8), (145.5, 284.8)]
        + bezier_cubic(
            (145.5, 284.8), (141.2, 294.2), (138.4, 305.5), (134.0, 312.6), steps=16
        )[1:]
        + bezier_quad((134.0, 312.6), (124.0, 314.2), (114.2, 311.8), steps=12)[1:]
        + bezier_cubic(
            (114.2, 311.8), (103.0, 302.0), (92.0, 291.5), (88.2, 281.0), steps=18
        )[1:]
        + bezier_quad((88.2, 281.0), (87.2, 275.0), (83.0, 274.8), steps=10)[1:]
        + bezier_cubic(
            (83.0, 274.8), (74.5, 275.2), (63.5, 277.8), (59.2, 285.0), steps=16
        )[1:]
        + bezier_quad((59.2, 285.0), (56.5, 291.0), (55.8, 303.5), steps=10)[1:]
        + [(23.0, 303.5)]
    )
    chassis_mask = add_part(
        chassis_pts,
        linear_shader_v(SS, K, 250.0, 314.0, POLY_TOP, POLY_MID, POLY_BOT),
        seam_w=1.45,
    )

    stroke(canvas, [(164.0, 254.7), (342.5, 254.5)], POLY_RIM_HI, 0.95, closed=False)
    stroke(
        canvas,
        bezier_cubic(
            (103.0, 254.5), (113.0, 257.0), (125.0, 257.0), (137.5, 253.2), steps=16
        ),
        POLY_RIM_HI,
        0.9,
        closed=False,
    )

    # 6A. 3-bay molded receiver/magwell truss pockets + forend fuller
    bay1_pts = rounded_poly(
        [(146.5, 257.8), (189.6, 257.8), (181.8, 265.6), (146.5, 265.6)],
        [1.6, 1.4, 2.0, 1.6],
        steps=10,
    )
    draw_pocket(canvas, bay1_pts, POLY_RECESS, CREVICE, POLY_POCKET_HI, seam_w=0.95)

    bay2_pts = rounded_poly(
        [(195.0, 257.8), (204.6, 257.8), (190.9, 271.5), (181.3, 271.5)],
        [2.2, 1.4, 2.2, 1.5],
        steps=10,
    )
    draw_pocket(canvas, bay2_pts, POLY_RECESS, CREVICE, POLY_POCKET_HI, seam_w=0.95)

    bay3_pts = rounded_poly(
        [
            (210.0, 257.8),
            (230.2, 257.8),
            (231.2, 263.2),
            (202.8, 271.8),
            (196.3, 271.5),
        ],
        [2.2, 2.4, 2.6, 2.4, 1.5],
        steps=12,
    )
    draw_pocket(canvas, bay3_pts, POLY_RECESS, CREVICE, POLY_POCKET_HI, seam_w=0.95)

    forend_fuller = rounded_poly(
        [(238.0, 257.8), (335.5, 257.8), (335.5, 264.5), (238.0, 264.5)],
        [2.8, 2.8, 2.8, 2.8],
        steps=10,
    )
    draw_pocket(
        canvas, forend_fuller, POLY_RECESS, CREVICE, POLY_POCKET_HI, seam_w=0.95
    )

    # 6B. Pistol grip 3D relief shadow & palm swell
    grip_fx_canvas = canvas.copy()
    grip_back_shadow_poly = (
        [(112.5, 288.0), (123.0, 288.0)]
        + bezier_quad((123.0, 288.0), (118.5, 299.5), (115.5, 312.5), steps=14)[1:]
        + [(107.0, 312.5)]
        + bezier_quad((107.0, 312.5), (110.5, 299.5), (112.5, 288.0), steps=14)[1:]
    )
    g_sh_blur = cv2.GaussianBlur(pmask(grip_back_shadow_poly), (0, 0), sigmaX=2.2 * K)
    paint_layer(grip_fx_canvas, (22, 24, 28), (g_sh_blur * 0.78).astype(np.uint8))

    neck_sh_poly = [(125.0, 270.2), (149.0, 270.2), (147.0, 278.5), (126.5, 276.5)]
    n_sh_mask = cv2.GaussianBlur(pmask(neck_sh_poly), (0, 0), sigmaX=1.8 * K)
    paint_layer(grip_fx_canvas, (30, 32, 37), (n_sh_mask * 0.72).astype(np.uint8))

    palm_swell_poly = (
        [(127.5, 277.0), (139.5, 278.5)]
        + bezier_quad((139.5, 278.5), (136.5, 294.0), (131.5, 308.2), steps=14)[1:]
        + [(119.5, 308.2)]
        + bezier_quad((119.5, 308.2), (123.5, 293.5), (127.5, 277.0), steps=14)[1:]
    )
    p_hi_mask = cv2.GaussianBlur(pmask(palm_swell_poly), (0, 0), sigmaX=2.4 * K)
    paint_layer(grip_fx_canvas, (82, 86, 94), (p_hi_mask * 0.62).astype(np.uint8))

    grip_edge_curve = bezier_quad(
        (121.2, 288.5), (116.8, 299.5), (113.8, 310.5), steps=14
    )
    stroke(grip_fx_canvas, grip_edge_curve, (18, 20, 24), 1.35, closed=False)
    stroke(
        grip_fx_canvas,
        [(x + 1.2, y) for x, y in grip_edge_curve],
        (76, 80, 88),
        0.85,
        closed=False,
    )
    stroke(grip_fx_canvas, [(128.5, 270.2), (149.5, 270.2)], CREVICE, 1.0, closed=False)
    stroke(
        grip_fx_canvas,
        [(114.2, 309.2), (134.8, 309.4)],
        (22, 24, 28),
        1.1,
        closed=False,
    )
    paint_layer(canvas, grip_fx_canvas, chassis_mask)

    # 6C. Buttstock pockets & touching-bottom triangular truss
    stroke(canvas, [(33.2, 252.8), (33.2, 303.2)], SEAM, 1.15, closed=False)
    stroke(canvas, [(34.2, 253.2), (34.2, 302.8)], (78, 82, 88), 0.7, closed=False)

    butt_upper_pocket = rounded_poly(
        [(40.2, 267.2), (61.8, 267.2), (53.2, 273.8), (40.2, 273.8)],
        [1.1, 1.2, 1.8, 1.1],
        steps=8,
    )
    draw_pocket(
        canvas, butt_upper_pocket, POLY_RECESS, CREVICE, POLY_POCKET_HI, seam_w=0.95
    )

    butt_lower_pocket = rounded_poly(
        [(40.2, 279.0), (47.2, 279.0), (44.8, 292.2), (40.2, 292.2)],
        [1.0, 1.2, 1.3, 1.0],
        steps=8,
    )
    draw_pocket(
        canvas, butt_lower_pocket, POLY_RECESS, CREVICE, POLY_POCKET_HI, seam_w=0.95
    )

    ear_boss = rrect_pts(52.5, 259.2, 78.5, 263.8, 2.2)
    paint_layer(canvas, (50, 53, 58), pmask(ear_boss))
    stroke(canvas, ear_boss, CREVICE, 0.8, closed=True)

    slot_pts = rrect_pts(57.8, 258.8, 73.2, 264.2, 1.1)
    paint_layer(canvas, RUBBER_SHAD, pmask(slot_pts))
    stroke(canvas, slot_pts, SEAM, 0.95, closed=True)
    for wx in (60.8, 63.6, 66.4, 69.2, 71.4):
        stroke(canvas, [(wx, 259.5), (wx, 263.5)], (124, 129, 138), 0.75, closed=False)
    for sx in (55.0, 76.0):
        bolt_dot = rrect_pts(sx - 1.2, 260.3, sx + 1.2, 262.7, 1.1)
        paint_layer(canvas, CHROME_MID, pmask(bolt_dot))
        stroke(canvas, bolt_dot, SEAM, 0.7, closed=True)

    truss_fx = canvas.copy()
    stroke(truss_fx, [(79.0, 276.5), (88.0, 255.0)], SEAM, 1.2, closed=False)
    stroke(truss_fx, [(80.0, 276.5), (89.0, 255.0)], (86, 90, 98), 0.8, closed=False)

    truss_outer_frame = rounded_poly(
        [(89.0, 257.2), (116.8, 257.2), (120.8, 262.5), (81.2, 275.4)],
        [0.9, 1.4, 1.1, 0.6],
        steps=8,
    )
    paint_layer(truss_fx, POLY_PANEL, pmask(truss_outer_frame))
    stroke(truss_fx, truss_outer_frame, SEAM, 1.0, closed=True)
    stroke(truss_fx, [(82.0, 275.9), (120.6, 263.2)], (88, 92, 100), 0.85, closed=False)

    truss_inner_pocket = rounded_poly(
        [(90.8, 259.4), (115.2, 259.4), (117.2, 261.5), (85.2, 271.8)],
        [0.9, 0.9, 0.8, 0.8],
        steps=8,
    )
    draw_pocket(
        truss_fx, truss_inner_pocket, (39, 42, 47), SEAM, POLY_POCKET_HI, seam_w=0.95
    )
    paint_layer(canvas, truss_fx, chassis_mask)

    butt_grad = linear_shader_v(
        SS, K, 252.0, 304.0, RUBBER_TOP, RUBBER_BASE, RUBBER_SHAD
    )
    add_part(rrect_pts(16.5, 252.0, 24.5, 304.0, 2.0), butt_grad, seam_w=1.35)
    for by in np.linspace(256.0, 300.0, 12):
        stroke(canvas, [(16.8, by), (19.2, by)], SEAM, 0.7, closed=False)
    add_part(rrect_pts(41.0, 303.0, 53.5, 307.0, 1.5), RUBBER_BASE, seam_w=1.2)

    cheek_pts = (
        [(39.2, 254.6), (39.2, 248.0)]
        + bezier_quad((39.2, 248.0), (40.2, 245.0), (44.8, 245.0), steps=8)[1:]
        + [(97.5, 245.2)]
        + bezier_quad((97.5, 245.2), (101.5, 245.4), (104.8, 251.8), steps=10)[1:]
        + [(104.0, 254.8), (39.2, 254.6)]
    )
    cheek_grad = linear_shader_v(
        SS, K, 245.0, 255.0, (56, 59, 65), RUBBER_BASE, RUBBER_SHAD
    )
    add_part(cheek_pts, cheek_grad, seam_w=1.35)
    stroke(canvas, [(44.5, 246.4), (97.5, 246.6)], (78, 82, 88), 0.9, closed=False)

    # 7. Ergonomic thumbhole & trigger guard openings
    thumbhole_cut = (
        [(101.3, 282.0), (101.3, 273.0)]
        + bezier_quad((101.3, 273.0), (101.5, 268.8), (106.5, 267.5), steps=12)[1:]
        + [(117.2, 265.2)]
        + bezier_cubic(
            (117.2, 265.2), (124.2, 264.8), (128.4, 268.8), (128.2, 274.8), steps=16
        )[1:]
        + bezier_cubic(
            (128.2, 274.8), (127.8, 281.8), (123.5, 291.2), (115.8, 292.4), steps=18
        )[1:]
        + bezier_cubic(
            (115.8, 292.4), (108.2, 293.0), (101.4, 287.5), (101.3, 282.0), steps=16
        )[1:]
    )
    trig_hole_cut = rrect_pts(150.5, 269.5, 176.5, 284.0, 4.2, steps=12)

    for h_pts in (thumbhole_cut, trig_hole_cut):
        hm = pmask(h_pts)
        stroke(canvas, h_pts, SEAM, 1.8, closed=True)
        canvas[hm > 127] = 0.0
        sil_mask[hm > 0] = np.minimum(sil_mask[hm > 0], 255 - hm[hm > 0])

    trig_blade = (
        [(162.5, 269.2), (165.8, 269.2)]
        + bezier_quad((165.8, 269.2), (163.5, 275.5), (165.5, 280.5), steps=10)[1:]
        + [(162.8, 281.2)]
        + bezier_quad((162.8, 281.2), (160.2, 276.0), (162.5, 269.2), steps=10)[1:]
    )
    tm = pmask(trig_blade)
    np.maximum(fine_sil_mask, tm, out=fine_sil_mask)
    paint_layer(canvas, (104, 108, 116), tm)
    stroke(canvas, trig_blade, SEAM, 0.9, closed=True)

    # 8. Bolt handle, chassis notch & tactical knob
    notch_pts = rrect_pts(157.8, 252.2, 164.4, 257.8, 0.8)
    paint_layer(canvas, SEAM, pmask(notch_pts))

    lug_pts = rrect_pts(158.6, 247.5, 163.6, 257.0, 0.9)
    lug_grad = cylinder_shader_v(
        SS,
        K,
        247.5,
        257.0,
        CHROME_WARM,
        CHROME_HI,
        CHROME_SHAD,
        hi_pos=0.32,
        hi_width=0.24,
    )
    paint_layer(canvas, lug_grad, pmask(lug_pts))
    stroke(canvas, lug_pts, SEAM, 1.0, closed=True)
    stroke(canvas, [(159.0, 251.2), (163.2, 251.2)], (85, 88, 94), 0.7, closed=False)

    shaft_pts = [(159.6, 256.6), (162.8, 256.6), (160.5, 268.5), (157.3, 268.5)]
    sm = pmask(shaft_pts)
    np.maximum(fine_sil_mask, sm, out=fine_sil_mask)
    paint_layer(canvas, (76, 80, 88), sm)
    stroke(canvas, shaft_pts, SEAM, 1.0, closed=True)

    knob_pts = (
        [(157.0, 267.2), (160.5, 267.2)]
        + bezier_cubic(
            (160.5, 267.2), (162.5, 270.0), (162.2, 276.0), (159.8, 278.5), steps=14
        )[1:]
        + [(156.8, 278.5)]
        + bezier_cubic(
            (156.8, 278.5), (154.4, 276.0), (154.6, 270.0), (157.0, 267.2), steps=14
        )[1:]
    )
    km = pmask(knob_pts)
    np.maximum(fine_sil_mask, km, out=fine_sil_mask)
    knob_grad = cylinder_shader_v(
        SS,
        K,
        267.2,
        278.5,
        (56, 60, 66),
        (112, 118, 126),
        RUBBER_SHAD,
        hi_pos=0.32,
        hi_width=0.20,
    )
    paint_layer(canvas, knob_grad, km)
    stroke(canvas, knob_pts, SEAM, 1.15, closed=True)

    # 9. Picatinny rail, unimount & 8-32x scope
    add_part(rrect_pts(165.0, 239.2, 234.0, 243.8, 0.8), RUBBER_BASE, seam_w=1.15)
    for rx in np.linspace(167.0, 230.0, 12):
        add_part(rrect_pts(rx, 238.2, rx + 3.0, 240.2, 0.3), POLY_MID, seam_w=0.7)

    add_part(rrect_pts(173.5, 233.2, 224.5, 239.0, 1.0), RUBBER_BASE, seam_w=1.15)
    stroke(canvas, [(186.0, 236.2), (211.0, 236.2)], (148, 152, 158), 0.9, closed=False)
    for nx in (178.5, 219.5):
        paint_layer(
            canvas,
            (116, 120, 128),
            pmask(rrect_pts(nx - 1.5, 234.8, nx + 1.5, 237.6, 0.8)),
        )

    add_part(rrect_pts(175.0, 225.5, 185.5, 233.8, 1.0), RUBBER_BASE, seam_w=1.15)
    add_part(rrect_pts(212.5, 225.5, 223.0, 233.8, 1.0), RUBBER_BASE, seam_w=1.15)

    scope_pts = [
        (124.5, 213.2),
        (154.5, 213.2),
        (156.0, 212.0),
        (162.5, 212.0),
        (164.0, 215.0),
        (227.5, 215.0),
        (252.0, 208.5),
        (273.5, 208.5),
        (273.5, 233.5),
        (252.0, 233.5),
        (227.5, 227.0),
        (164.0, 227.0),
        (162.5, 230.0),
        (156.0, 230.0),
        (154.5, 228.8),
        (124.5, 228.8),
    ]
    scope_fill = cylinder_shader_v(
        SS,
        K,
        213.0,
        229.0,
        STEEL_BASE,
        STEEL_HI,
        STEEL_SHAD,
        hi_pos=0.28,
        hi_width=0.15,
    )
    bell_fill = cylinder_shader_v(
        SS,
        K,
        208.5,
        233.5,
        STEEL_BASE,
        (116, 122, 130),
        STEEL_SHAD,
        hi_pos=0.27,
        hi_width=0.14,
    )
    xs_grid = np.arange(SS, dtype=np.float32) / K
    bell_w = np.clip((xs_grid - 227.0) / 25.0, 0.0, 1.0)[None, :, None]
    add_part(scope_pts, scope_fill * (1.0 - bell_w) + bell_fill * bell_w, seam_w=1.4)

    add_part(rrect_pts(123.5, 212.8, 129.5, 229.2, 1.4), RUBBER_BASE, seam_w=1.15)
    add_part(rrect_pts(155.5, 211.8, 163.0, 230.2, 1.2), RUBBER_TOP, seam_w=1.15)
    for ky in np.linspace(214.0, 228.0, 5):
        stroke(canvas, [(156.8, ky), (161.8, ky)], SEAM, 0.75, closed=False)

    cap_pts = [
        (258.5, 205.8),
        (275.5, 206.5),
        (277.2, 208.2),
        (277.2, 233.8),
        (267.5, 234.0),
        (267.5, 209.2),
        (258.5, 208.8),
    ]
    add_part(
        cap_pts,
        linear_shader_v(SS, K, 205.8, 234.0, RUBBER_TOP, RUBBER_BASE, RUBBER_SHAD),
        seam_w=1.25,
    )

    for rx0, rx1 in ((175.5, 185.0), (213.0, 222.5)):
        ring_grad = cylinder_shader_v(
            SS,
            K,
            213.8,
            228.2,
            RUBBER_TOP,
            (82, 86, 92),
            RUBBER_SHAD,
            hi_pos=0.28,
            hi_width=0.18,
        )
        add_part(rrect_pts(rx0, 213.8, rx1, 228.2, 1.0), ring_grad, seam_w=1.15)
        stroke(
            canvas, [(rx0 + 1.8, 224.8), (rx1 - 1.8, 224.8)], SEAM, 0.85, closed=False
        )

    turret_grad = linear_shader_v(
        SS, K, 201.5, 215.2, RUBBER_TOP, RUBBER_BASE, RUBBER_SHAD
    )
    add_part(rrect_pts(191.5, 201.5, 204.5, 215.2, 1.6), turret_grad, seam_w=1.25)
    scale_band = rrect_pts(192.8, 207.2, 203.2, 211.0, 0.4)
    paint_layer(canvas, (162, 167, 174), pmask(scale_band))
    for tx in np.linspace(194.2, 201.8, 5):
        stroke(canvas, [(tx, 207.3), (tx, 210.8)], SEAM, 0.65, closed=False)

    saddle_pts = rrect_pts(190.5, 214.2, 205.5, 227.8, 1.8)
    paint_layer(canvas, RUBBER_BASE, pmask(saddle_pts))
    stroke(canvas, saddle_pts, SEAM, 1.15, closed=True)

    angles = np.linspace(0, 2 * np.pi, 48, endpoint=False)
    outer_knob = [(198.0 + 6.2 * np.cos(a), 221.0 + 6.2 * np.sin(a)) for a in angles]
    inner_knob = [(198.0 + 3.3 * np.cos(a), 221.0 + 3.3 * np.sin(a)) for a in angles]
    paint_layer(canvas, RUBBER_SHAD, pmask(outer_knob))
    stroke(canvas, outer_knob, (128, 134, 142), 1.05, closed=True)
    stroke(canvas, outer_knob, SEAM, 1.25, closed=True)
    paint_layer(canvas, (92, 96, 104), pmask(inner_knob))
    stroke(canvas, inner_knob, SEAM, 0.85, closed=True)

    # 10. Black-matted 8x8 downsample
    all_inside = (sil_mask > 127) | (fine_sil_mask > 127)
    dist_in = distance_transform_edt(all_inside)
    inner_ink = np.clip((dist_in - 3.8) / 3.2, 0.0, 1.0)[:, :, None]
    comp_4k = np.clip(canvas * inner_ink, 0.0, 255.0).astype(np.uint8)

    dist_out_main = distance_transform_edt(~(sil_mask > 127))
    dist_out_fine = distance_transform_edt(~(fine_sil_mask > 127))

    alpha_main = np.clip((4.2 * K + 1.5 - dist_out_main) / 3.0, 0.0, 1.0)
    alpha_fine = np.clip((1.6 * K + 1.5 - dist_out_fine) / 3.0, 0.0, 1.0)
    outer_u8_4k = np.round(np.maximum(alpha_main, alpha_fine) * 255.0).astype(np.uint8)

    rgb_512 = cv2.resize(comp_4k, (OUT, OUT), interpolation=cv2.INTER_AREA)
    a_512 = cv2.resize(outer_u8_4k, (OUT, OUT), interpolation=cv2.INTER_AREA)

    out_rgba = np.zeros((OUT, OUT, 4), dtype=np.uint8)
    opaque = a_512 == 255
    out_rgba[opaque, :3] = rgb_512[opaque]
    out_rgba[:, :, 3] = a_512
    return Image.fromarray(out_rgba, "RGBA")


# ---------------------------------------------------------------------------
# 2. Fire-Mode Gizmo Icons (256x256, 8x SSAA = 2048x2048, Chuuni Tactical HUD!)
# ---------------------------------------------------------------------------


def _finalize_icon(
    canvas_ss: np.ndarray,
    sil_mask: np.ndarray,
    out_size: int = 256,
    outline_px: float = 5.0,
) -> Image.Image:
    ss = canvas_ss.shape[0]
    k = ss / out_size
    inside = sil_mask > 127
    dist_in = distance_transform_edt(inside)
    dist_out = distance_transform_edt(~inside)

    inner_ink = np.clip((dist_in - 2.5) / 3.0, 0.0, 1.0)[:, :, None]
    comp_ss = np.clip(canvas_ss * inner_ink, 0.0, 255.0).astype(np.uint8)

    outer_alpha = np.clip((outline_px * k + 1.5 - dist_out) / 3.0, 0.0, 1.0)
    outer_u8 = np.round(outer_alpha * 255.0).astype(np.uint8)

    rgb_out = cv2.resize(comp_ss, (out_size, out_size), interpolation=cv2.INTER_AREA)
    a_out = cv2.resize(outer_u8, (out_size, out_size), interpolation=cv2.INTER_AREA)

    out_rgba = np.zeros((out_size, out_size, 4), dtype=np.uint8)
    opaque = a_out == 255
    out_rgba[opaque, :3] = rgb_out[opaque]
    out_rgba[:, :, 3] = a_out
    return Image.fromarray(out_rgba, "RGBA")


def build_scout_mode_icon() -> Image.Image:
    """Chuuni tactical neon-emerald triple chevron '>>>' with speed-blade bevels & HUD brackets."""
    SS, OUT = 2048, 256
    K = SS / OUT

    canvas = np.zeros((SS, SS, 3), dtype=np.float32)
    sil = np.zeros((SS, SS), dtype=np.uint8)

    # Diagonal emerald-lime metallic energy gradient across the 256 space
    yy, xx = np.mgrid[0:SS, 0:SS].astype(np.float32) / K
    diag = np.clip((xx * 0.55 + (256.0 - yy) * 0.45) / 256.0, 0.0, 1.0)
    # Deep cyber emerald -> vivid neon jade -> luminous cyan-lime highlight
    c0 = np.array([22.0, 128.0, 48.0], dtype=np.float32)
    c1 = np.array([74.0, 224.0, 92.0], dtype=np.float32)
    c2 = np.array([185.0, 255.0, 165.0], dtype=np.float32)
    grad = np.where(
        diag[:, :, None] < 0.60,
        c0 + (c1 - c0) * (diag[:, :, None] / 0.60),
        c1 + (c2 - c1) * ((diag[:, :, None] - 0.60) / 0.40),
    )

    # Three escalating swept tactical chevrons (>>>), leaning slightly forward for aggressive speed!
    # Left chevron slightly slimmer/darker (afterimage trail), middle bright, right sharpest & brightest!
    specs = [
        # (x_base, thickness, half_h, tip_reach, brightness_scale)
        (28.0, 24.0, 56.0, 44.0, 0.62),
        (90.0, 28.0, 66.0, 50.0, 0.86),
        (158.0, 32.0, 74.0, 56.0, 1.08),
    ]
    cy = 128.0
    INK = (10, 16, 12)

    for idx, (xb, th, hh, reach, bright) in enumerate(specs):
        # Sharp aerodynamic chevron polygon with subtle forward shear
        shear = 6.0
        pts = [
            (xb + shear, cy - hh),
            (xb + th + shear, cy - hh),
            (xb + th + reach, cy),
            (xb + th - shear, cy + hh),
            (xb - shear, cy + hh),
            (xb + reach, cy),
        ]
        m = poly_mask(pts, SS, K)
        np.maximum(sil, m, out=sil)

        layer_col = np.clip(grad * bright, 0.0, 255.0)
        paint_layer(canvas, layer_col, m)

        # Upper wing specular facet (top half of chevron catches bright cyber-lime light)
        upper_facet = [
            (xb + shear + 3.0, cy - hh + 3.5),
            (xb + th + shear - 2.0, cy - hh + 3.5),
            (xb + th + reach - 5.0, cy - 1.0),
            (xb + reach + 4.0, cy - 1.0),
        ]
        uf_m = np.minimum(m, poly_mask(upper_facet, SS, K))
        paint_layer(
            canvas,
            np.clip(layer_col * 1.22 + 22.0, 0, 255),
            (uf_m * 0.65).astype(np.uint8),
        )

        # Lower wing shadow bevel
        lower_facet = [
            (xb + reach + 2.0, cy + 1.0),
            (xb + th + reach - 4.0, cy + 1.0),
            (xb + th - shear - 2.0, cy + hh - 3.0),
            (xb - shear + 3.0, cy + hh - 3.0),
        ]
        lf_m = np.minimum(m, poly_mask(lower_facet, SS, K))
        paint_layer(
            canvas, np.clip(layer_col * 0.68, 0, 255), (lf_m * 0.65).astype(np.uint8)
        )

        # Crisp core energy vein along the chevron spine (brightest on the lead right chevron!)
        vein_col = (225, 255, 215) if idx == 2 else (170, 248, 170)
        vein_pts = [
            (xb + th * 0.52 + shear, cy - hh + 8.0),
            (xb + th * 0.52 + reach, cy),
            (xb + th * 0.52 - shear, cy + hh - 8.0),
        ]
        stroke_poly(
            canvas, vein_pts, vein_col, 2.8 if idx == 2 else 2.0, SS, K, closed=False
        )

        # Dark crisp inner edge stroke
        stroke_poly(canvas, pts, INK, 2.8, SS, K, closed=True)

    # Tactical HUD framing ticks (top-left & bottom-right cyber-optik accents — sleek & balanced)
    hud_col = (145, 245, 165)
    for bracket in (
        [(20.0, 52.0), (20.0, 28.0), (48.0, 28.0)],
        [(208.0, 228.0), (236.0, 228.0), (236.0, 204.0)],
    ):
        bm = np.zeros((SS, SS), dtype=np.uint8)
        cv2.polylines(
            bm,
            [_S(bracket, K)],
            isClosed=False,
            color=255,
            thickness=int(round(6.5 * K)),
            lineType=cv2.LINE_AA,
            shift=4,
        )
        np.maximum(sil, bm, out=sil)
        paint_layer(canvas, hud_col, bm)

    return _finalize_icon(canvas, sil, out_size=OUT, outline_px=5.2)


def build_precision_mode_icon() -> Image.Image:
    """Chuuni tactical crimson & gold precision sniper scope reticle — sleek fine-line silhouette & crisp small laser dot."""
    SS, OUT = 2048, 256
    K = SS / OUT
    CX, CY = 128.0, 128.0

    canvas = np.zeros((SS, SS, 3), dtype=np.float32)
    sil = np.zeros((SS, SS), dtype=np.uint8)

    yy, xx = np.mgrid[0:SS, 0:SS].astype(np.float32) / K
    rr = np.hypot(xx - CX, yy - CY)
    diag = np.clip((xx * 0.5 + (256.0 - yy) * 0.5) / 256.0, 0.0, 1.0)

    # Crimson-ruby tactical gradient for primary scope arcs & lock claws
    red_lo = np.array([155.0, 22.0, 24.0], dtype=np.float32)
    red_mid = np.array([228.0, 46.0, 42.0], dtype=np.float32)
    red_hi = np.array([255.0, 122.0, 92.0], dtype=np.float32)
    red_grad = np.where(
        diag[:, :, None] < 0.55,
        red_lo + (red_mid - red_lo) * (diag[:, :, None] / 0.55),
        red_mid + (red_hi - red_mid) * ((diag[:, :, None] - 0.55) / 0.45),
    )

    # Warm tactical gold gradient for fine rangefinder crosshairs & mil-dot ticks
    gold_lo = np.array([188.0, 138.0, 46.0], dtype=np.float32)
    gold_hi = np.array([255.0, 228.0, 134.0], dtype=np.float32)
    gold_grad = gold_lo + (gold_hi - gold_lo) * diag[:, :, None]

    INK = (16, 10, 10)

    def arc_annulus_pts(r_in, r_out, deg0, deg1, steps=40):
        a_out = np.radians(np.linspace(deg0, deg1, steps))
        a_in = np.radians(np.linspace(deg1, deg0, steps))
        pts = [(CX + r_out * np.cos(a), CY + r_out * np.sin(a)) for a in a_out]
        pts += [(CX + r_in * np.cos(a), CY + r_in * np.sin(a)) for a in a_in]
        return pts

    # 1. Bold Broken Tactical Scope Ring (r=64..84 -> crisp 20px ring for strong 72px gizmo legibility)
    for start_deg in (14.0, 104.0, 194.0, 284.0):
        arc = arc_annulus_pts(64.0, 84.0, start_deg, start_deg + 62.0, steps=42)
        m = poly_mask(arc, SS, K)
        np.maximum(sil, m, out=sil)
        paint_layer(canvas, red_grad, m)
        hi_arc = arc_annulus_pts(
            76.0, 82.0, start_deg + 2.0, start_deg + 60.0, steps=34
        )
        hm = np.minimum(m, poly_mask(hi_arc, SS, K))
        paint_layer(canvas, (255, 165, 125), (hm * 0.45).astype(np.uint8))
        stroke_poly(canvas, arc, INK, 2.4, SS, K, closed=True)

    # 2. Bold Cardinal Precision Duplex Posts (width 11px)
    cardinal_bars = [
        rrect_pts(CX - 5.5, 16.0, CX + 5.5, 76.0, 1.8),
        rrect_pts(CX - 5.5, 180.0, CX + 5.5, 240.0, 1.8),
        rrect_pts(16.0, CY - 5.5, 76.0, CY + 5.5, 1.8),
        rrect_pts(180.0, CY - 5.5, 240.0, CY + 5.5, 1.8),
    ]
    for bar in cardinal_bars:
        m = poly_mask(bar, SS, K)
        np.maximum(sil, m, out=sil)
        paint_layer(canvas, gold_grad, m)
        stroke_poly(canvas, bar, INK, 2.2, SS, K, closed=True)

    # Ballistic hairlines bridging from duplex posts to inner target aperture
    for seg in (
        [(CX, 74.0), (CX, 105.0)],
        [(CX, 151.0), (CX, 182.0)],
        [(74.0, CY), (105.0, CY)],
        [(151.0, CY), (182.0, CY)],
    ):
        bm = np.zeros((SS, SS), dtype=np.uint8)
        cv2.polylines(
            bm,
            [_S(seg, K)],
            isClosed=False,
            color=255,
            thickness=int(round(5.2 * K)),
            lineType=cv2.LINE_AA,
            shift=4,
        )
        np.maximum(sil, bm, out=sil)
        paint_layer(canvas, gold_grad, bm)

    # Rangefinder Mil-Dot / BDC Drop Ticks on lower & horizontal hairlines
    for offset in (37.0, 49.0):
        for seg in (
            [(CX - 7.5, CY + offset), (CX + 7.5, CY + offset)],
            [(CX - offset, CY - 6.5), (CX - offset, CY + 6.5)],
            [(CX + offset, CY - 6.5), (CX + offset, CY + 6.5)],
        ):
            bm = np.zeros((SS, SS), dtype=np.uint8)
            cv2.polylines(
                bm,
                [_S(seg, K)],
                isClosed=False,
                color=255,
                thickness=int(round(4.6 * K)),
                lineType=cv2.LINE_AA,
                shift=4,
            )
            np.maximum(sil, bm, out=sil)
            paint_layer(canvas, (255, 226, 138), bm)

    # 3. Four Bold 45-degree Chuuni Lock-On Corner Claws
    for deg in (45.0, 135.0, 225.0, 315.0):
        a = np.radians(deg)
        ux, uy = np.cos(a), np.sin(a)
        tx, ty = -uy, ux
        tip = (CX + 90.0 * ux, CY + 90.0 * uy)
        w1 = (CX + 109.0 * ux + 11.0 * tx, CY + 109.0 * uy + 11.0 * ty)
        w2 = (CX + 109.0 * ux - 11.0 * tx, CY + 109.0 * uy - 11.0 * ty)
        back = (CX + 102.0 * ux, CY + 102.0 * uy)
        claw = [tip, w1, back, w2]
        cm = poly_mask(claw, SS, K)
        np.maximum(sil, cm, out=sil)
        paint_layer(canvas, red_grad, cm)
        stroke_poly(canvas, claw, INK, 2.0, SS, K, closed=True)

    # 4. Crisp Illuminated Laser Center Dot (compact r = 10.5 so center stays refined while frame stays bold!)
    angles = np.linspace(0, 2 * np.pi, 64, endpoint=False)
    dot_r = 10.5
    dot_pts = [(CX + dot_r * np.cos(a), CY + dot_r * np.sin(a)) for a in angles]
    dm = poly_mask(dot_pts, SS, K)
    np.maximum(sil, dm, out=sil)
    dot_t = np.clip(rr / dot_r, 0.0, 1.0)[:, :, None]
    dot_core = np.array([255.0, 248.0, 212.0], dtype=np.float32)
    dot_mid = np.array([255.0, 72.0, 52.0], dtype=np.float32)
    dot_rim = np.array([165.0, 20.0, 22.0], dtype=np.float32)
    dot_fill = np.where(
        dot_t < 0.42,
        dot_core + (dot_mid - dot_core) * (dot_t / 0.42),
        dot_mid + (dot_rim - dot_mid) * ((dot_t - 0.42) / 0.58),
    )
    paint_layer(canvas, dot_fill, dm)
    stroke_poly(canvas, dot_pts, INK, 2.0, SS, K, closed=True)

    # Bold outer black outline (5.0px) matching RimWorld gizmo weight!
    return _finalize_icon(canvas, sil, out_size=OUT, outline_px=5.0)


def validate_texture(name: str, im: Image.Image) -> dict:
    arr = np.array(im)
    a = arr[:, :, 3]
    rgb_max = arr[:, :, :3].max(axis=2)
    trans_nz = int(np.sum((a == 0) & (rgb_max > 0)))
    semi_nb = int(np.sum((a > 0) & (a < 255) & (rgb_max > 0)))
    semi_cnt = int(np.sum((a > 0) & (a < 255)))
    bbox = im.getbbox()
    report = {
        "name": name,
        "size": list(im.size),
        "mode": im.mode,
        "bbox": list(bbox) if bbox else None,
        "semi_aa_px": semi_cnt,
        "transparent_rgb_nonzero": trans_nz,
        "semitransparent_nonblack": semi_nb,
    }
    if trans_nz != 0 or semi_nb != 0:
        raise ValueError(f"Texture {name} failed black-matte invariant: {report}")
    return report


def save_png(im: Image.Image, path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, format="PNG")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_preview(
    preview_dir: Path, weapon: Image.Image, scout: Image.Image, precision: Image.Image
):
    preview_dir.mkdir(parents=True, exist_ok=True)
    # Contact sheet showing both icons on RimWorld gizmo charcoal & light bg, at 256px, 75px (actual gizmo size!), and 48px!
    W, H = 900, 420
    sheet = Image.new("RGBA", (W, H), (34, 38, 44, 255))
    d = ImageDraw.Draw(sheet)
    # RimWorld Gizmo button background boxes
    for cx, icon in ((160, scout), (460, precision)):
        # Large 220px preview on dark gizmo button
        d.rounded_rectangle(
            [cx - 120, 24, cx + 120, 264],
            radius=8,
            fill=(52, 56, 62, 255),
            outline=(120, 126, 134, 255),
            width=2,
        )
        sheet.alpha_composite(
            icon.resize((220, 220), Image.Resampling.LANCZOS), (cx - 110, 34)
        )
        # Real 75x75 gizmo size on dark & light
        d.rounded_rectangle(
            [cx - 95, 286, cx - 15, 366],
            radius=4,
            fill=(46, 50, 56, 255),
            outline=(110, 114, 120, 255),
            width=1,
        )
        sheet.alpha_composite(
            icon.resize((72, 72), Image.Resampling.LANCZOS), (cx - 91, 290)
        )
        d.rounded_rectangle(
            [cx + 15, 286, cx + 95, 366],
            radius=4,
            fill=(235, 238, 242, 255),
            outline=(110, 114, 120, 255),
            width=1,
        )
        sheet.alpha_composite(
            icon.resize((72, 72), Image.Resampling.LANCZOS), (cx + 19, 290)
        )

    # Weapon preview on right panel (dark RimWorld soil + light)
    d.rectangle(
        [620, 24, 880, 196],
        fill=(58, 54, 46, 255),
        outline=(110, 114, 120, 255),
        width=1,
    )
    sheet.alpha_composite(
        weapon.resize((240, 240), Image.Resampling.LANCZOS).crop((0, 40, 240, 200)),
        (630, 30),
    )
    d.rectangle(
        [620, 212, 880, 366],
        fill=(235, 238, 242, 255),
        outline=(110, 114, 120, 255),
        width=1,
    )
    sheet.alpha_composite(
        weapon.resize((240, 240), Image.Resampling.LANCZOS).crop((0, 40, 240, 200)),
        (630, 210),
    )

    sheet.save(preview_dir / "cslr4_all_textures_preview.png")


def main():
    parser = argparse.ArgumentParser(
        description="Generate deterministic CS/LR4 weapon and gizmo textures."
    )
    parser.add_argument(
        "--preview",
        type=Path,
        default=None,
        help="Optional temp directory to write contact sheet and report.",
    )
    parser.add_argument(
        "--icons-only",
        action="store_true",
        help="Regenerate only the two 256x256 fire-mode icons (keeps existing CSLR4.png).",
    )
    args = parser.parse_args()

    weapon = (
        Image.open(WEAPON_OUT).convert("RGBA")
        if (args.icons_only and WEAPON_OUT.exists())
        else build_cslr4_weapon()
    )
    scout = build_scout_mode_icon()
    precision = build_precision_mode_icon()

    targets = [
        ("CSLR4_Mode_Scout", scout, SCOUT_ICON_OUT),
        ("CSLR4_Mode_Precision", precision, PRECISION_ICON_OUT),
    ]
    if not args.icons_only or not WEAPON_OUT.exists():
        targets.insert(0, ("CSLR4", weapon, WEAPON_OUT))

    reports = []
    for name, im, dest in targets:
        rep = validate_texture(name, im)
        rep["sha256"] = save_png(im, dest)
        rep["path"] = str(dest)
        reports.append(rep)
        print(
            f"[OK] {name}: {rep['size']} bbox={rep['bbox']} semi_aa={rep['semi_aa_px']} sha256={rep['sha256'][:16]}..."
        )

    if args.preview:
        write_preview(args.preview, weapon, scout, precision)
        (args.preview / "texture_report.json").write_text(
            json.dumps(reports, indent=2), encoding="utf-8"
        )
        print(f"Preview written to {args.preview / 'cslr4_all_textures_preview.png'}")


if __name__ == "__main__":
    main()
