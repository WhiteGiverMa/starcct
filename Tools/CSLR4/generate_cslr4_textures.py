"""Deterministic texture generator for AyameICCT CS/LR4 Sniper Rifle & fire-mode UI icons.

Requires Python 3.13+ with NumPy, SciPy, OpenCV, and Pillow. Zero randomness.

Outputs:
- Textures/Things/Item/Equipment/WeaponRanged/CSLR4.png   (512x512 RGBA, black-matted AA, DMS/RedGun matte gunmetal + stippled polymer)
- Textures/UI/Icons/CSLR4_Mode_Scout.png                  (256x256 RGBA, tactical neon-green >>>)
- Textures/UI/Icons/CSLR4_Mode_Precision.png              (256x256 RGBA, tactical crimson/gold scope reticle)

Usage from repo root:
    py -3.15 Tools/CSLR4/generate_cslr4_textures.py
    py -3.15 Tools/CSLR4/generate_cslr4_textures.py --preview <temp_dir>
"""

import argparse
import hashlib
import io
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
# Shared Supersampled Vector & Matte Shading Helpers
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


def paint_layer(
    canvas: np.ndarray,
    fill_img_or_color,
    alpha_mask_u8: np.ndarray,
    opacity: float = 1.0,
):
    a = ((alpha_mask_u8.astype(np.float32) / 255.0) * opacity)[:, :, None]
    if isinstance(fill_img_or_color, (tuple, list)):
        col = np.array(fill_img_or_color, dtype=np.float32)[None, None, :]
        canvas[:] = canvas * (1.0 - a) + col * a
    else:
        canvas[:] = canvas * (1.0 - a) + fill_img_or_color * a


def modulate_layer(canvas: np.ndarray, factor: float, mask_u8: np.ndarray):
    a = (mask_u8.astype(np.float32) / 255.0)[:, :, None]
    canvas[:] = canvas * (1.0 - a + a * factor)


def stroke_poly(
    canvas: np.ndarray,
    pts,
    color,
    width_design: float,
    ss: int,
    k: float,
    closed: bool = True,
    clip_mask: np.ndarray | None = None,
    opacity: float = 1.0,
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
    if clip_mask is not None:
        m = np.minimum(m, clip_mask)
    paint_layer(canvas, color, m, opacity=opacity)


def modulate_stroke(
    canvas: np.ndarray,
    pts,
    factor: float,
    width_design: float,
    ss: int,
    k: float,
    closed: bool = False,
    clip_mask: np.ndarray | None = None,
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
    if clip_mask is not None:
        m = np.minimum(m, clip_mask)
    modulate_layer(canvas, factor, m)


def matte_cylinder_v(
    ss: int,
    k: float,
    y_top: float,
    y_bot: float,
    mid_rgb,
    top_gain: float = 1.13,
    bot_mult: float = 0.77,
    hi_pos: float = 0.27,
    hi_sigma: float = 0.34,
) -> np.ndarray:
    """Broad, low-specular DMS / RedGun sandblasted matte metal cylinder roll-off (zero plastic glare)."""
    ys = np.arange(ss, dtype=np.float32) / k
    t = np.clip((ys - y_top) / max(0.5, y_bot - y_top), 0.0, 1.0)
    upper_lift = (top_gain - 1.0) * np.exp(-0.5 * ((t - hi_pos) / hi_sigma) ** 2)
    lower_roll = (1.0 - bot_mult) * (np.clip((t - 0.55) / 0.45, 0.0, 1.0) ** 1.32)
    top_soft = 0.038 * (1.0 - np.clip(t / 0.11, 0.0, 1.0))
    mult = (1.0 + upper_lift - lower_roll - top_soft)[:, None]
    base = np.array(mid_rgb, dtype=np.float32)[None, :]
    row_rgb = np.clip(base * mult, 0.0, 255.0)
    return row_rgb[:, None, :]


def linear_shader_v(
    ss: int,
    k: float,
    y_top: float,
    y_bot: float,
    top_rgb,
    mid_rgb,
    bot_rgb,
    split: float = 0.48,
) -> np.ndarray:
    ys = np.arange(ss, dtype=np.float32) / k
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


def make_sandblast_grain(ss: int, seed: int = 40105, strength: float = 1.55) -> np.ndarray:
    """Deterministic two-octave sandblasted / anodized metal micro-grain."""
    rng = np.random.default_rng(seed)
    coarse = np.clip(
        rng.normal(0.0, strength * 0.68, size=(448, 448)).astype(np.float32),
        -strength * 1.6,
        strength * 1.6,
    )
    fine = np.clip(
        rng.normal(0.0, strength * 0.58, size=(896, 896)).astype(np.float32),
        -strength * 1.6,
        strength * 1.6,
    )
    up_c = cv2.resize(coarse, (ss, ss), interpolation=cv2.INTER_LINEAR)
    up_f = cv2.resize(fine, (ss, ss), interpolation=cv2.INTER_LINEAR)
    return (up_c + up_f)[:, :, None]


def make_polymer_stipple(ss: int, seed: int = 40209, strength: float = 1.75) -> np.ndarray:
    """Deterministic fine EDM mold-stipple / matte bite-flower grain for polymer surfaces."""
    rng = np.random.default_rng(seed)
    fine = np.clip(
        rng.normal(0.0, strength * 0.85, size=(1024, 1024)).astype(np.float32),
        -strength * 1.85,
        strength * 1.85,
    )
    med = np.clip(
        rng.normal(0.0, strength * 0.38, size=(512, 512)).astype(np.float32),
        -strength * 1.0,
        strength * 1.0,
    )
    up_f = cv2.resize(fine, (ss, ss), interpolation=cv2.INTER_LINEAR)
    up_m = cv2.resize(med, (ss, ss), interpolation=cv2.INTER_LINEAR)
    return (up_f + up_m)[:, :, None]


# ---------------------------------------------------------------------------
# 1. CS/LR4 Weapon Sprite (512x512, 8x SSAA = 4096x4096)
# ---------------------------------------------------------------------------


def build_cslr4_weapon() -> Image.Image:
    SS, OUT = 4096, 512
    K = SS / OUT

    # Band-restricted distance transform window (weapon spans y=197..317 in 512 space)
    DT_Y0 = int(165 * K)
    DT_Y1 = int(350 * K)

    # Tonal part-join & recess seams (eliminates harsh pitch-black internal vector lines)
    ASSY_JOIN = (20, 22, 26)       # Major separate-assembly boundary (barrel/chassis, scope/rings)
    METAL_SEAM = (34, 36, 40)      # Machined metal component seam
    POLY_SEAM = (34, 36, 40)       # Molded polymer panel/pocket seam
    DARK_SLOT = (17, 19, 22)       # Deep mechanical slot / aperture

    # 1. Matte Parkerized / Sandblasted Gunmetal Steel (brighter cool-neutral steel stepping above dark polymer)
    IRON_MID = (86, 93, 102)
    IRON_TOP_FLAT = (114, 119, 126)
    IRON_DARK_FLAT = (52, 55, 59)

    # Hard-Coat Matte Anodized Aluminum (Picatinny rails, unimount, scope rings, front NV bridge, bipod body)
    ANOD_TOP = (94, 98, 104)
    ANOD_MID = (69, 73, 79)
    ANOD_BOT = (47, 50, 55)
    ANOD_DARK = (56, 59, 64)
    SCOPE_MID = (92, 89, 86)      # Warm graphite against blued barrel steel

    # Bead-Blasted Matte Titanium / Bolt Steel (crisp machined focal accent)
    BOLT_MID = (142, 146, 152)

    # 2. Neutral matte polymer. Keep even the broad recessed faces clear of the outline.
    POLY_TOP = (85, 87, 90)
    POLY_MID = (68, 70, 73)
    POLY_BOT = (54, 56, 59)
    POLY_PANEL = (74, 76, 79)
    POLY_RECESS = (50, 53, 57)
    POLY_DEEP_RECESS = (45, 48, 52)
    POLY_CHAMFER = (102, 105, 109)
    POLY_LIP = (96, 99, 104)

    # 3. Matte Vulcanized Rubber (buttpad, cheek pad, bipod feet, scope caps)
    RUBBER_TOP = (61, 62, 64)
    RUBBER_MID = (47, 48, 50)
    RUBBER_BOT = (38, 39, 41)

    canvas = np.zeros((SS, SS, 3), dtype=np.float32)
    sil_mask = np.zeros((SS, SS), dtype=np.uint8)
    fine_sil_mask = np.zeros((SS, SS), dtype=np.uint8)
    hole_mask = np.zeros((SS, SS), dtype=np.uint8)
    metal_mask = np.zeros((SS, SS), dtype=np.uint8)
    polymer_mask = np.zeros((SS, SS), dtype=np.uint8)
    grip_stipple_mask = np.zeros((SS, SS), dtype=np.uint8)

    def pmask(pts):
        return poly_mask(pts, SS, K)

    def stroke(target, pts, color, w, closed=True, clip_mask=None, opacity=1.0):
        stroke_poly(target, pts, color, w, SS, K, closed=closed, clip_mask=clip_mask, opacity=opacity)

    def mstroke(target, pts, factor, w, closed=False, clip_mask=None):
        modulate_stroke(target, pts, factor, w, SS, K, closed=closed, clip_mask=clip_mask)

    def draw_pocket(
        target,
        pts,
        fill_color,
        seam_color=POLY_SEAM,
        lip_color=POLY_LIP,
        seam_w=0.78,
        clip_mask=None,
    ):
        pm = pmask(pts)
        if clip_mask is not None:
            pm = np.minimum(pm, clip_mask)
        paint_layer(target, fill_color, pm)

        # Soft molded upper-left wall shadow (no harsh black marker outline)
        sh_shift = np.zeros_like(pm)
        sh_shift[10:, 7:] = pm[:-10, :-7]
        top_inner_sh = np.minimum(pm, 255 - sh_shift)
        top_inner_blur = cv2.GaussianBlur(top_inner_sh, (0, 0), sigmaX=0.45 * K)
        paint_layer(target, (29, 31, 35), np.minimum(pm, top_inner_blur), opacity=0.65)

        # Restrained dry matte lower-right molded lip
        hi_shift = np.zeros_like(pm)
        hi_shift[:-8, :-5] = pm[8:, 5:]
        bot_inner_hi = np.minimum(pm, 255 - hi_shift)
        paint_layer(target, lip_color, bot_inner_hi, opacity=0.48)

        if seam_w > 0:
            stroke(target, pts, seam_color, seam_w, closed=True, clip_mask=clip_mask, opacity=0.90)

    def add_part(
        pts,
        fill,
        seam_w=1.05,
        seam_col=ASSY_JOIN,
        in_silhouette=True,
        material="metal",
    ):
        m = pmask(pts)
        if in_silhouette:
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
            stroke(canvas, pts, seam_col, seam_w, closed=True)
        return m

    # -----------------------------------------------------------------------
    # 1. Free-floating heavy match barrel (DMS / RedGun matte black-iron steel)
    # -----------------------------------------------------------------------
    barrel_pts = [
        (232.0, 244.3),
        (493.8, 244.6),
        (494.5, 245.4),
        (494.5, 253.2),
        (493.8, 254.0),
        (232.0, 254.3),
    ]
    barrel_grad = matte_cylinder_v(
        SS, K, 244.3, 254.3, IRON_MID, top_gain=1.17, bot_mult=0.77, hi_pos=0.26, hi_sigma=0.34
    )
    m_barrel = add_part(barrel_pts, barrel_grad, seam_w=1.05, seam_col=ASSY_JOIN, material="metal")

    # Barrel root collar & machined muzzle thread-protector crown (RedGun grey-value ring seams)
    m_broot = np.minimum(m_barrel, pmask([(232.0, 244.0), (248.5, 244.0), (248.5, 254.6), (232.0, 254.6)]))
    modulate_layer(canvas, 0.94, m_broot)
    mstroke(canvas, [(248.5, 244.4), (248.5, 254.2)], 0.80, 1.0, clip_mask=m_barrel)

    m_bmuz = np.minimum(m_barrel, pmask([(488.2, 244.4), (494.6, 244.4), (494.6, 254.2), (488.2, 254.2)]))
    modulate_layer(canvas, 0.92, m_bmuz)
    mstroke(canvas, [(488.2, 244.7), (488.2, 253.9)], 0.78, 1.05, clip_mask=m_barrel)
    mstroke(canvas, [(489.6, 244.8), (489.6, 253.8)], 1.06, 0.75, clip_mask=m_barrel)

    # -----------------------------------------------------------------------
    # 2. Folded forward bipod (matte anodized leg assembly + rubber foot)
    # -----------------------------------------------------------------------
    spigot_grad = matte_cylinder_v(
        SS, K, 260.2, 264.8, (76, 78, 80), top_gain=1.12, bot_mult=0.78, hi_pos=0.28, hi_sigma=0.34
    )
    add_part(
        rrect_pts(340.5, 260.2, 357.5, 264.8, 0.9),
        spigot_grad,
        seam_w=0.95,
        seam_col=METAL_SEAM,
        material="metal",
    )
    m_bp_yoke = add_part(
        rrect_pts(349.0, 263.8, 363.5, 274.2, 1.5),
        linear_shader_v(SS, K, 263.8, 274.2, ANOD_MID, ANOD_DARK, (48, 50, 53)),
        seam_w=1.0,
        seam_col=ASSY_JOIN,
        material="metal",
    )
    add_part(
        rrect_pts(353.0, 267.0, 360.5, 273.0, 1.0),
        (78, 80, 83),
        seam_w=0.75,
        seam_col=METAL_SEAM,
        in_silhouette=False,
        material="metal",
    )

    # Background folded leg (in shadow behind foreground leg, proportional ~220mm real CS/LR4 bipod)
    add_part(
        rrect_pts(359.0, 260.8, 445.5, 267.4, 1.5),
        (46, 49, 54),
        seam_w=0.9,
        seam_col=ASSY_JOIN,
        material="metal",
    )
    # Foreground folded matte anodized outer leg sleeve
    bipod_leg_grad = matte_cylinder_v(
        SS, K, 263.0, 271.8, ANOD_MID, top_gain=1.16, bot_mult=0.77, hi_pos=0.27, hi_sigma=0.34
    )
    m_bleg = add_part(
        rrect_pts(360.5, 263.0, 426.0, 271.8, 1.7),
        bipod_leg_grad,
        seam_w=1.05,
        seam_col=ASSY_JOIN,
        material="metal",
    )
    mstroke(canvas, [(366.0, 269.0), (419.5, 269.0)], 0.78, 0.85, clip_mask=m_bleg)
    for cx_ring in (369.5, 418.0):
        mstroke(canvas, [(cx_ring, 263.2), (cx_ring, 271.6)], 0.76, 0.95, clip_mask=m_bleg)

    # Telescoping inner steel leg section + knurled locking collar
    inner_leg_grad = matte_cylinder_v(
        SS, K, 264.2, 270.6, (95, 101, 109), top_gain=1.15, bot_mult=0.78, hi_pos=0.27, hi_sigma=0.34
    )
    m_binleg = add_part(
        rrect_pts(424.0, 264.2, 447.0, 270.6, 1.1),
        inner_leg_grad,
        seam_w=0.95,
        seam_col=ASSY_JOIN,
        material="metal",
    )
    for nx_detent in (432.0, 437.5, 442.5):
        mstroke(canvas, [(nx_detent, 265.2), (nx_detent, 269.6)], 0.78, 0.8, clip_mask=m_binleg)

    collar_grad = matte_cylinder_v(
        SS, K, 262.4, 272.4, (68, 70, 73), top_gain=1.12, bot_mult=0.77, hi_pos=0.28, hi_sigma=0.34
    )
    m_bcollar = add_part(
        rrect_pts(421.0, 262.4, 427.5, 272.4, 1.2),
        collar_grad,
        seam_w=0.95,
        seam_col=ASSY_JOIN,
        material="metal",
    )
    mstroke(canvas, [(424.2, 263.0), (424.2, 271.8)], 0.80, 0.8, clip_mask=m_bcollar)

    foot_grad = linear_shader_v(SS, K, 260.4, 273.6, RUBBER_TOP, RUBBER_MID, RUBBER_BOT)
    m_bfoot = add_part(
        rrect_pts(445.0, 260.4, 453.0, 273.6, 1.7),
        foot_grad,
        seam_w=1.05,
        seam_col=ASSY_JOIN,
        material="rubber",
    )
    mstroke(canvas, [(449.0, 261.2), (449.0, 272.8)], 0.82, 0.8, clip_mask=m_bfoot)

    # -----------------------------------------------------------------------
    # 3. 5-round detachable box magazine (matte parkerized steel + rubber base)
    # -----------------------------------------------------------------------
    mag_pts = [(179.5, 280.5), (213.5, 280.5), (212.8, 292.8), (179.8, 294.2)]
    mag_grad = linear_shader_v(SS, K, 280.5, 294.2, (72, 76, 82), (59, 63, 69), (48, 51, 56))
    m_mag = add_part(mag_pts, mag_grad, seam_w=1.05, seam_col=ASSY_JOIN, material="metal")
    # Upper magwell cast shadow
    paint_layer(
        canvas,
        (34, 36, 40),
        np.minimum(m_mag, pmask([(179.0, 280.5), (214.0, 280.5), (214.0, 283.6), (179.0, 283.6)])),
        opacity=0.56,
    )
    for mx in (187.5, 196.0, 204.5):
        mstroke(canvas, [(mx, 283.4), (mx - 0.2, 290.6)], 0.84, 1.05, clip_mask=m_mag)
        mstroke(canvas, [(mx + 0.9, 283.4), (mx + 0.7, 290.6)], 1.07, 0.7, clip_mask=m_mag)

    add_part(
        [(179.2, 292.0), (213.4, 290.8), (213.2, 293.4), (179.4, 294.6)],
        RUBBER_MID,
        seam_w=0.95,
        seam_col=ASSY_JOIN,
        material="rubber",
    )

    # -----------------------------------------------------------------------
    # 4. Low-profile faceted steel receiver & bead-blasted titanium bolt carrier
    # -----------------------------------------------------------------------
    rec_pts = [
        (145.0, 251.5),
        (156.5, 243.6),
        (235.5, 243.6),
        (236.5, 244.8),
        (236.5, 254.5),
        (145.0, 254.5),
    ]
    rec_grad = linear_shader_v(SS, K, 243.6, 254.5, (104, 110, 118), (82, 88, 96), (61, 66, 73))
    m_rec = add_part(rec_pts, rec_grad, seam_w=1.05, seam_col=ASSY_JOIN, material="metal")
    # Upper machined chamfer plane on octagonal steel receiver
    rec_top_facet = [(156.5, 243.6), (235.5, 243.6), (236.2, 246.2), (152.5, 246.4)]
    paint_layer(canvas, IRON_TOP_FLAT, np.minimum(m_rec, pmask(rec_top_facet)), opacity=0.82)
    mstroke(canvas, [(152.8, 246.4), (235.8, 246.3)], 0.82, 0.80, clip_mask=m_rec)

    # Ejection port recess & matte bead-blasted bolt body (no glaring white bar)
    port_outer = rrect_pts(179.2, 244.8, 214.3, 250.1, 1.1)
    paint_layer(canvas, (26, 28, 32), pmask(port_outer))

    bolt_grad = matte_cylinder_v(
        SS, K, 245.2, 249.6, BOLT_MID, top_gain=1.10, bot_mult=0.82, hi_pos=0.30, hi_sigma=0.36
    )
    bolt_pts = rrect_pts(180.0, 245.3, 213.5, 249.5, 0.9)
    m_bolt = pmask(bolt_pts)
    paint_layer(canvas, bolt_grad, m_bolt)
    for fx in (189.0, 197.5, 206.0):
        mstroke(canvas, [(fx, 245.6), (fx + 1.8, 249.2)], 0.86, 0.9, clip_mask=m_bolt)
    stroke(canvas, bolt_pts, METAL_SEAM, 0.85, closed=True)

    # -----------------------------------------------------------------------
    # 5. Front elevated NV / mirage CNC anodized Picatinny bridge (metal, distinct from polymer forend)
    # -----------------------------------------------------------------------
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
    bridge_grad = linear_shader_v(SS, K, 240.2, 254.0, (98, 102, 108), (74, 78, 84), (48, 51, 56))
    m_bridge = add_part(bridge_pts, bridge_grad, seam_w=1.0, seam_col=ASSY_JOIN, material="metal")
    for tx in np.linspace(313.0, 345.0, 8):
        add_part(
            rrect_pts(tx, 238.9, tx + 2.6, 241.2, 0.35),
            (104, 108, 114),
            seam_w=0.65,
            seam_col=METAL_SEAM,
            material="metal",
        )
    stroke(
        canvas,
        [(312.2, 241.6), (347.8, 241.6)],
        (112, 116, 122),
        0.75,
        closed=False,
        clip_mask=m_bridge,
        opacity=0.60,
    )

    # -----------------------------------------------------------------------
    # 6. Matte Stippled Engineering Polymer Chassis & High-Arch Thumbhole Stock
    # -----------------------------------------------------------------------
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
        linear_shader_v(SS, K, 250.0, 314.0, POLY_TOP, POLY_MID, POLY_BOT, split=0.50),
        seam_w=1.1,
        seam_col=ASSY_JOIN,
        material="polymer",
    )

    # Wide, dry matte upper chamfer plane along forend & stock wrist (replaces bright shiny rim wire)
    forend_top_bevel = [(155.5, 253.5), (343.8, 253.4), (343.8, 256.2), (155.5, 256.3)]
    paint_layer(canvas, POLY_CHAMFER, np.minimum(chassis_mask, pmask(forend_top_bevel)), opacity=0.72)
    mstroke(canvas, [(158.0, 256.3), (343.0, 256.2)], 0.88, 0.75, clip_mask=chassis_mask)

    wrist_bevel = (
        bezier_cubic((101.0, 253.2), (111.0, 255.9), (124.5, 255.9), (136.5, 252.1), steps=14)
        + [(136.5, 254.6)]
        + bezier_cubic((136.5, 254.6), (124.5, 258.2), (111.0, 258.2), (101.0, 255.6), steps=14)[1:]
    )
    paint_layer(canvas, POLY_CHAMFER, np.minimum(chassis_mask, pmask(wrist_bevel)), opacity=0.62)

    # Lower forend shadow bevel for grounded 3D block depth
    forend_bot_bevel = [(216.0, 279.0), (244.0, 270.4), (343.8, 266.2), (343.8, 269.0), (244.0, 273.5), (216.0, 282.2)]
    paint_layer(canvas, POLY_BOT, np.minimum(chassis_mask, pmask(forend_bot_bevel)), opacity=0.76)

    # 6A. 3-bay molded receiver/magwell truss pockets + forend fuller (soft matte molded recesses)
    bay1_pts = rounded_poly(
        [(146.5, 257.8), (189.6, 257.8), (181.8, 265.6), (146.5, 265.6)],
        [1.6, 1.4, 2.0, 1.6],
        steps=10,
    )
    draw_pocket(canvas, bay1_pts, POLY_RECESS, clip_mask=chassis_mask)

    bay2_pts = rounded_poly(
        [(195.0, 257.8), (204.6, 257.8), (190.9, 271.5), (181.3, 271.5)],
        [2.2, 1.4, 2.2, 1.5],
        steps=10,
    )
    draw_pocket(canvas, bay2_pts, POLY_RECESS, clip_mask=chassis_mask)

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
    draw_pocket(canvas, bay3_pts, POLY_RECESS, clip_mask=chassis_mask)

    forend_fuller = rounded_poly(
        [(238.0, 257.8), (335.5, 257.8), (335.5, 264.5), (238.0, 264.5)],
        [2.8, 2.8, 2.8, 2.8],
        steps=10,
    )
    draw_pocket(canvas, forend_fuller, POLY_RECESS, clip_mask=chassis_mask)

    # 6B. Pistol grip dry ergonomic relief & stippled grip insert (eliminates oily vertical highlight streak)
    grip_fx_canvas = canvas.copy()
    grip_back_shadow_poly = (
        [(112.5, 288.0), (121.5, 288.0)]
        + bezier_quad((121.5, 288.0), (117.2, 299.5), (114.2, 312.5), steps=14)[1:]
        + [(106.5, 312.5)]
        + bezier_quad((106.5, 312.5), (110.5, 299.5), (112.5, 288.0), steps=14)[1:]
    )
    g_sh_blur = cv2.GaussianBlur(pmask(grip_back_shadow_poly), (0, 0), sigmaX=2.2 * K)
    paint_layer(grip_fx_canvas, POLY_RECESS, g_sh_blur, opacity=0.68)

    neck_sh_poly = [(125.0, 270.2), (149.0, 270.2), (147.0, 277.5), (126.5, 276.0)]
    n_sh_mask = cv2.GaussianBlur(pmask(neck_sh_poly), (0, 0), sigmaX=1.8 * K)
    paint_layer(grip_fx_canvas, POLY_BOT, n_sh_mask, opacity=0.58)

    # Stippled matte polymer grip panel instead of glossy Gaussian cylinder highlight
    grip_panel_pts = rounded_poly(
        [
            (126.5, 277.2),
            (139.2, 278.4),
            (133.2, 306.8),
            (119.5, 306.2),
        ],
        [2.0, 2.0, 2.2, 2.2],
        steps=10,
    )
    m_gpanel = np.minimum(chassis_mask, pmask(grip_panel_pts))
    np.maximum(grip_stipple_mask, m_gpanel, out=grip_stipple_mask)
    draw_pocket(grip_fx_canvas, grip_panel_pts, POLY_PANEL, seam_w=0.72)

    grip_edge_curve = bezier_quad(
        (121.2, 288.5), (116.8, 299.5), (113.8, 310.5), steps=14
    )
    stroke(grip_fx_canvas, grip_edge_curve, POLY_SEAM, 0.95, closed=False)
    stroke(grip_fx_canvas, [(128.5, 270.2), (149.0, 270.2)], POLY_SEAM, 0.85, closed=False)
    stroke(grip_fx_canvas, [(114.2, 309.2), (134.8, 309.4)], POLY_SEAM, 0.9, closed=False)
    paint_layer(canvas, grip_fx_canvas, chassis_mask)

    # 6C. Buttstock pockets, adjustment wheel & triangular truss (tonal grey transitions, zero dead-black lines)
    mstroke(canvas, [(33.2, 252.8), (33.2, 303.2)], 0.80, 1.0, clip_mask=chassis_mask)
    mstroke(canvas, [(34.3, 253.2), (34.3, 302.8)], 1.08, 0.7, clip_mask=chassis_mask)

    butt_upper_pocket = rounded_poly(
        [(40.2, 267.2), (61.8, 267.2), (53.2, 273.8), (40.2, 273.8)],
        [1.1, 1.2, 1.8, 1.1],
        steps=8,
    )
    draw_pocket(canvas, butt_upper_pocket, POLY_RECESS, clip_mask=chassis_mask)

    butt_lower_pocket = rounded_poly(
        [(40.2, 279.0), (47.2, 279.0), (44.8, 292.2), (40.2, 292.2)],
        [1.0, 1.2, 1.3, 1.0],
        steps=8,
    )
    draw_pocket(canvas, butt_lower_pocket, POLY_RECESS, clip_mask=chassis_mask)

    ear_boss = rrect_pts(52.5, 259.2, 78.5, 263.8, 2.2)
    paint_layer(canvas, POLY_MID, pmask(ear_boss))
    stroke(canvas, ear_boss, POLY_SEAM, 0.75, closed=True)

    slot_pts = rrect_pts(57.8, 258.8, 73.2, 264.2, 1.1)
    m_slot = pmask(slot_pts)
    paint_layer(canvas, DARK_SLOT, m_slot)
    stroke(canvas, slot_pts, ASSY_JOIN, 0.85, closed=True)
    for wx in (60.8, 63.6, 66.4, 69.2, 71.4):
        stroke(canvas, [(wx, 259.6), (wx, 263.4)], (102, 105, 110), 0.75, closed=False)
    for sx in (55.0, 76.0):
        bolt_dot = rrect_pts(sx - 1.2, 260.3, sx + 1.2, 262.7, 1.1)
        paint_layer(canvas, (82, 85, 89), pmask(bolt_dot))
        stroke(canvas, bolt_dot, POLY_SEAM, 0.65, closed=True)

    truss_fx = canvas.copy()
    mstroke(truss_fx, [(79.0, 276.5), (88.0, 255.0)], 0.80, 1.05)
    mstroke(truss_fx, [(80.1, 276.5), (89.1, 255.0)], 1.09, 0.75)

    truss_outer_frame = rounded_poly(
        [(89.0, 257.2), (116.8, 257.2), (120.8, 262.5), (81.2, 275.4)],
        [0.9, 1.4, 1.1, 0.6],
        steps=8,
    )
    paint_layer(truss_fx, POLY_PANEL, pmask(truss_outer_frame))
    stroke(truss_fx, truss_outer_frame, POLY_SEAM, 0.85, closed=True)
    stroke(truss_fx, [(82.0, 275.9), (120.6, 263.2)], POLY_LIP, 0.75, closed=False, opacity=0.45)

    truss_inner_pocket = rounded_poly(
        [(90.8, 259.4), (115.2, 259.4), (117.2, 261.5), (85.2, 271.8)],
        [0.9, 0.9, 0.8, 0.8],
        steps=8,
    )
    draw_pocket(truss_fx, truss_inner_pocket, POLY_DEEP_RECESS, seam_color=POLY_SEAM, seam_w=0.8)
    paint_layer(canvas, truss_fx, chassis_mask)

    # Ribbed matte vulcanized rubber buttpad & monopod toe cap
    butt_grad = linear_shader_v(SS, K, 252.0, 304.0, RUBBER_TOP, RUBBER_MID, RUBBER_BOT)
    m_butt = add_part(
        rrect_pts(16.5, 252.0, 24.5, 304.0, 2.0),
        butt_grad,
        seam_w=1.05,
        seam_col=ASSY_JOIN,
        material="rubber",
    )
    for by in np.linspace(256.5, 299.5, 10):
        stroke(canvas, [(16.9, by), (19.6, by)], (27, 28, 31), 0.75, closed=False, clip_mask=m_butt)
    add_part(
        rrect_pts(41.0, 303.0, 53.5, 307.0, 1.5),
        RUBBER_MID,
        seam_w=1.0,
        seam_col=ASSY_JOIN,
        material="rubber",
    )

    # Matte soft-touch cheekpiece (eliminates glossy top edge highlight wire)
    cheek_pts = (
        [(39.2, 254.6), (39.2, 248.0)]
        + bezier_quad((39.2, 248.0), (40.2, 245.0), (44.8, 245.0), steps=8)[1:]
        + [(97.5, 245.2)]
        + bezier_quad((97.5, 245.2), (101.5, 245.4), (104.8, 251.8), steps=10)[1:]
        + [(104.0, 254.8), (39.2, 254.6)]
    )
    cheek_grad = linear_shader_v(SS, K, 245.0, 255.0, (68, 69, 72), RUBBER_MID, RUBBER_BOT)
    m_cheek = add_part(cheek_pts, cheek_grad, seam_w=1.05, seam_col=ASSY_JOIN, material="rubber")
    cheek_top_bevel = [(43.5, 245.2), (98.0, 245.4), (99.5, 247.5), (41.0, 247.4)]
    paint_layer(canvas, (79, 80, 83), np.minimum(m_cheek, pmask(cheek_top_bevel)), opacity=0.45)

    # -----------------------------------------------------------------------
    # 7. Ergonomic thumbhole & trigger guard transparent cutouts + trigger
    # -----------------------------------------------------------------------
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
        np.maximum(hole_mask, hm, out=hole_mask)
        canvas[hm > 127] = 0.0
        sil_mask[hm > 0] = np.minimum(sil_mask[hm > 0], 255 - hm[hm > 0])
        metal_mask[hm > 127] = 0
        polymer_mask[hm > 127] = 0

    trig_blade = (
        [(163.2, 269.2), (166.5, 269.2)]
        + bezier_quad((166.5, 269.2), (164.2, 275.5), (166.2, 280.5), steps=10)[1:]
        + [(163.5, 281.2)]
        + bezier_quad((163.5, 281.2), (160.9, 276.0), (163.2, 269.2), steps=10)[1:]
    )
    tm = pmask(trig_blade)
    np.maximum(fine_sil_mask, tm, out=fine_sil_mask)
    np.maximum(metal_mask, tm, out=metal_mask)
    paint_layer(canvas, linear_shader_v(SS, K, 269.2, 281.2, (112, 114, 117), (92, 94, 97), (68, 70, 74)), tm)
    stroke(canvas, trig_blade, ASSY_JOIN, 0.8, closed=True)

    # -----------------------------------------------------------------------
    # 8. Bolt handle, chassis notch & matte anodized tactical knob
    # -----------------------------------------------------------------------
    notch_pts = rrect_pts(157.8, 252.2, 164.4, 257.8, 0.8)
    paint_layer(canvas, DARK_SLOT, pmask(notch_pts))

    lug_pts = rrect_pts(158.6, 247.5, 163.6, 257.0, 0.9)
    m_lug = pmask(lug_pts)
    np.maximum(metal_mask, m_lug, out=metal_mask)
    lug_grad = matte_cylinder_v(
        SS, K, 247.5, 257.0, (116, 118, 120), top_gain=1.10, bot_mult=0.80, hi_pos=0.30, hi_sigma=0.34
    )
    paint_layer(canvas, lug_grad, m_lug)
    stroke(canvas, lug_pts, ASSY_JOIN, 0.85, closed=True)
    mstroke(canvas, [(159.0, 251.4), (163.2, 251.4)], 0.82, 0.7, clip_mask=m_lug)

    shaft_pts = [(159.6, 256.6), (162.8, 256.6), (160.5, 268.5), (157.3, 268.5)]
    sm = pmask(shaft_pts)
    np.maximum(fine_sil_mask, sm, out=fine_sil_mask)
    np.maximum(metal_mask, sm, out=metal_mask)
    paint_layer(canvas, (84, 86, 89), sm)
    stroke(canvas, shaft_pts, ASSY_JOIN, 0.85, closed=True)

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
    np.maximum(metal_mask, km, out=metal_mask)
    knob_grad = matte_cylinder_v(
        SS, K, 267.2, 278.5, (68, 70, 73), top_gain=1.13, bot_mult=0.77, hi_pos=0.30, hi_sigma=0.35
    )
    paint_layer(canvas, knob_grad, km)
    mstroke(canvas, [(155.2, 272.8), (161.8, 272.8)], 0.82, 0.75, clip_mask=km)
    stroke(canvas, knob_pts, ASSY_JOIN, 0.95, closed=True)

    # -----------------------------------------------------------------------
    # 9. Picatinny rail, CNC unimount & matte anodized 8-32x56 tactical scope
    # -----------------------------------------------------------------------
    add_part(
        rrect_pts(165.0, 239.2, 234.0, 243.8, 0.8),
        linear_shader_v(SS, K, 239.2, 243.8, ANOD_MID, ANOD_DARK, (47, 49, 52)),
        seam_w=0.95,
        seam_col=ASSY_JOIN,
        material="metal",
    )
    for rx in np.linspace(167.0, 230.0, 12):
        add_part(
            rrect_pts(rx, 238.2, rx + 3.0, 240.2, 0.3),
            ANOD_TOP,
            seam_w=0.6,
            seam_col=METAL_SEAM,
            material="metal",
        )

    m_unimount = add_part(
        rrect_pts(173.5, 233.2, 224.5, 239.0, 1.0),
        linear_shader_v(SS, K, 233.2, 239.0, (74, 76, 79), (64, 66, 69), (52, 54, 57)),
        seam_w=0.95,
        seam_col=ASSY_JOIN,
        material="metal",
    )
    # Recessed CNC weight-relief pocket & matte cross-bolts on unimount
    mount_slot = rrect_pts(185.0, 234.6, 213.0, 237.6, 0.7)
    draw_pocket(
        canvas,
        mount_slot,
        (48, 50, 53),
        seam_color=METAL_SEAM,
        lip_color=(82, 84, 88),
        seam_w=0.65,
        clip_mask=m_unimount,
    )
    for nx in (178.5, 219.5):
        mb = pmask(rrect_pts(nx - 1.6, 234.6, nx + 1.6, 237.6, 0.8))
        paint_layer(canvas, (88, 90, 94), mb)
        stroke(canvas, rrect_pts(nx - 1.6, 234.6, nx + 1.6, 237.6, 0.8), METAL_SEAM, 0.6, closed=True)

    add_part(
        rrect_pts(175.0, 225.5, 185.5, 233.8, 1.0),
        linear_shader_v(SS, K, 225.5, 233.8, ANOD_MID, ANOD_DARK, ANOD_BOT),
        seam_w=0.95,
        seam_col=METAL_SEAM,
        material="metal",
    )
    add_part(
        rrect_pts(212.5, 225.5, 223.0, 233.8, 1.0),
        linear_shader_v(SS, K, 225.5, 233.8, ANOD_MID, ANOD_DARK, ANOD_BOT),
        seam_w=0.95,
        seam_col=METAL_SEAM,
        material="metal",
    )

    # 8-32x56 Scope Tube & Objective Bell (broad, dry sandblasted anodized metal roll-off)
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
    scope_fill = matte_cylinder_v(
        SS, K, 213.0, 229.0, SCOPE_MID, top_gain=1.16, bot_mult=0.74, hi_pos=0.26, hi_sigma=0.35
    )
    bell_fill = matte_cylinder_v(
        SS, K, 208.5, 233.5, SCOPE_MID, top_gain=1.16, bot_mult=0.74, hi_pos=0.26, hi_sigma=0.35
    )
    xs_grid = np.arange(SS, dtype=np.float32) / K
    bell_w = np.clip((xs_grid - 227.0) / 25.0, 0.0, 1.0)[None, :, None]
    m_scope = add_part(
        scope_pts,
        scope_fill * (1.0 - bell_w) + bell_fill * bell_w,
        seam_w=1.1,
        seam_col=ASSY_JOIN,
        material="metal",
    )
    # Machined tube-to-bell shoulder & sunshade collar seams
    mstroke(canvas, [(227.8, 215.2), (227.8, 226.8)], 0.86, 0.9, clip_mask=m_scope)
    mstroke(canvas, [(252.2, 209.0), (252.2, 233.0)], 0.83, 1.0, clip_mask=m_scope)
    mstroke(canvas, [(253.5, 209.0), (253.5, 233.0)], 1.06, 0.75, clip_mask=m_scope)

    # Rubber ocular diopter bumper & anodized knurled magnification ring
    add_part(
        rrect_pts(123.5, 212.8, 129.5, 229.2, 1.4),
        linear_shader_v(SS, K, 212.8, 229.2, RUBBER_TOP, RUBBER_MID, RUBBER_BOT),
        seam_w=0.95,
        seam_col=ASSY_JOIN,
        material="rubber",
    )
    m_zring = add_part(
        rrect_pts(155.5, 211.8, 163.0, 230.2, 1.2),
        matte_cylinder_v(SS, K, 211.8, 230.2, (68, 70, 73), top_gain=1.12, bot_mult=0.78, hi_pos=0.28, hi_sigma=0.34),
        seam_w=0.95,
        seam_col=METAL_SEAM,
        material="metal",
    )
    for ky in np.linspace(214.2, 227.8, 5):
        mstroke(canvas, [(156.6, ky), (161.9, ky)], 0.78, 0.8, clip_mask=m_zring)

    # Matte rubber objective flip-cap collar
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
        linear_shader_v(SS, K, 205.8, 234.0, RUBBER_TOP, RUBBER_MID, RUBBER_BOT),
        seam_w=1.05,
        seam_col=ASSY_JOIN,
        material="rubber",
    )

    # Dual CNC matte anodized scope rings
    for rx0, rx1 in ((175.5, 185.0), (213.0, 222.5)):
        ring_grad = matte_cylinder_v(
            SS, K, 213.8, 228.2, (61, 65, 72), top_gain=1.16, bot_mult=0.77, hi_pos=0.27, hi_sigma=0.34
        )
        m_ring = add_part(
            rrect_pts(rx0, 213.8, rx1, 228.2, 1.0),
            ring_grad,
            seam_w=0.95,
            seam_col=ASSY_JOIN,
            material="metal",
        )
        mstroke(canvas, [(rx0 + 1.6, 224.6), (rx1 - 1.6, 224.6)], 0.74, 0.85, clip_mask=m_ring)

    # Top elevation turret & side parallax / illumination dial
    turret_grad = matte_cylinder_v(
        SS, K, 201.5, 215.2, (60, 64, 71), top_gain=1.16, bot_mult=0.77, hi_pos=0.30, hi_sigma=0.34
    )
    m_tur = add_part(
        rrect_pts(191.5, 201.5, 204.5, 215.2, 1.6),
        turret_grad,
        seam_w=1.0,
        seam_col=ASSY_JOIN,
        material="metal",
    )
    for kx in np.linspace(193.2, 202.8, 5):
        mstroke(canvas, [(kx, 202.4), (kx, 205.8)], 0.76, 0.7, clip_mask=m_tur)

    scale_band = rrect_pts(192.8, 207.2, 203.2, 211.0, 0.4)
    paint_layer(canvas, (148, 152, 158), pmask(scale_band))
    for tx in np.linspace(194.2, 201.8, 5):
        stroke(canvas, [(tx, 207.4), (tx, 210.8)], ASSY_JOIN, 0.65, closed=False)

    saddle_pts = rrect_pts(190.5, 214.2, 205.5, 227.8, 1.8)
    m_sad = pmask(saddle_pts)
    np.maximum(metal_mask, m_sad, out=metal_mask)
    paint_layer(canvas, linear_shader_v(SS, K, 214.2, 227.8, (60, 63, 69), (48, 51, 56), (34, 37, 42)), m_sad)
    stroke(canvas, saddle_pts, METAL_SEAM, 0.95, closed=True)

    angles = np.linspace(0, 2 * np.pi, 48, endpoint=False)
    outer_knob = [(198.0 + 6.2 * np.cos(a), 221.0 + 6.2 * np.sin(a)) for a in angles]
    mid_knob = [(198.0 + 4.8 * np.cos(a), 221.0 + 4.8 * np.sin(a)) for a in angles]
    inner_knob = [(198.0 + 3.3 * np.cos(a), 221.0 + 3.3 * np.sin(a)) for a in angles]
    paint_layer(canvas, (30, 32, 36), pmask(outer_knob))
    paint_layer(canvas, (126, 130, 136), pmask(mid_knob))
    paint_layer(canvas, (56, 59, 65), pmask(inner_knob))
    stroke(canvas, outer_knob, ASSY_JOIN, 0.95, closed=True)
    stroke(canvas, inner_knob, ASSY_JOIN, 0.75, closed=True)

    # -----------------------------------------------------------------------
    # 10. Dual-Material Deterministic Micro-Grain (Sandblasted Metal + Stippled Polymer)
    # -----------------------------------------------------------------------
    metal_grain = make_sandblast_grain(SS, seed=40105, strength=1.55)
    poly_grain = make_polymer_stipple(SS, seed=40209, strength=1.75)

    m_met_f = (metal_mask.astype(np.float32) / 255.0)[:, :, None]
    m_pol_f = (polymer_mask.astype(np.float32) / 255.0)[:, :, None]
    m_grp_f = (grip_stipple_mask.astype(np.float32) / 255.0)[:, :, None]

    canvas[:] = np.clip(
        canvas + metal_grain * m_met_f + poly_grain * (m_pol_f + 0.38 * m_grp_f),
        0.0,
        255.0,
    )

    # -----------------------------------------------------------------------
    # 11. Euclidean Distance-Field Outlines & Black-Matted 8x8 Lanczos Downsample
    # -----------------------------------------------------------------------
    OUTLINE_OUTER = 4.2   # Exact match to original outer RimWorld silhouette weight & [12,197,498,317] bbox
    OUTLINE_INNER = 1.9   # Clean inner cutout outline keeping thumbhole & trigger guard crisp and open
    OUTLINE_FINE = 1.4    # Fine outline on trigger blade & bolt shaft
    aa_half = 0.20

    solid_band = sil_mask[DT_Y0:DT_Y1, :] >= 128
    fine_band = fine_sil_mask[DT_Y0:DT_Y1, :] >= 128
    all_inside = solid_band | fine_band
    hole_raw = hole_mask[DT_Y0:DT_Y1, :] >= 128
    filled_band = solid_band | hole_raw

    dist_in_all = distance_transform_edt(all_inside) / K
    dist_ext = distance_transform_edt(~filled_band) / K
    dist_in_hole = distance_transform_edt(hole_raw) / K
    dist_out_fine = distance_transform_edt(~fine_band) / K

    inner_ink = np.zeros((SS, SS), dtype=np.float32)
    inner_ink[DT_Y0:DT_Y1, :] = np.clip((dist_in_all - 0.42) / 0.36, 0.0, 1.0)

    alpha_f = np.zeros((SS, SS), dtype=np.float32)
    alpha_ext = np.clip((OUTLINE_OUTER + aa_half - dist_ext) / (2.0 * aa_half), 0.0, 1.0)
    alpha_hole = np.clip((OUTLINE_INNER + aa_half - dist_in_hole) / (2.0 * aa_half), 0.0, 1.0)
    alpha_fine = np.clip((OUTLINE_FINE + aa_half - dist_out_fine) / (2.0 * aa_half), 0.0, 1.0)

    alpha_f[DT_Y0:DT_Y1, :] = np.where(hole_raw, np.maximum(alpha_hole, alpha_fine), np.maximum(alpha_ext, alpha_fine))

    vis_mask = np.maximum(sil_mask, fine_sil_mask)
    sil_a = (vis_mask.astype(np.float32) / 255.0) * inner_ink
    rgb_ss = np.clip(np.round(canvas * sil_a[:, :, None]), 0, 255).astype(np.uint8)
    a_ss = np.clip(np.round(alpha_f * 255.0), 0, 255).astype(np.uint8)

    out_rgb = np.array(
        Image.fromarray(rgb_ss, mode="RGB").resize((OUT, OUT), Image.Resampling.LANCZOS),
        dtype=np.uint8,
    )
    out_a = cv2.resize(a_ss, (OUT, OUT), interpolation=cv2.INTER_AREA)

    # Strict RimWorld black-matted AA hard invariant: zero non-black pixels where alpha < 255
    out_rgb[out_a < 255] = 0
    return Image.fromarray(np.dstack([out_rgb, out_a]), mode="RGBA")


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
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    raw = buf.getvalue()
    digest = hashlib.sha256(raw).hexdigest()
    if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest:
        return digest
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return digest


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
