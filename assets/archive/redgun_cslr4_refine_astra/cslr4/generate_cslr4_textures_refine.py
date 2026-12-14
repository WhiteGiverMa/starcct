"""CS/LR4 sprite study. Writes only cslr4/final/CSLR4.png. No UI icons."""

import argparse
import hashlib
from pathlib import Path
import cv2
import numpy as np
from scipy.ndimage import distance_transform_edt
from PIL import Image

# This experiment has no configurable output path or production write targets.
HERE = Path(__file__).resolve().parent
FINAL = HERE / "final"


def output_file(name: str) -> Path:
    path = FINAL / name
    if HERE.parent.name != "redgun_cslr4_refine_astra" or FINAL.resolve() != FINAL:
        raise RuntimeError("Unexpected draft location")
    if path.resolve().parent != FINAL or (path.exists() and path.stat().st_nlink != 1):
        raise RuntimeError("Unsafe output path")
    FINAL.mkdir(exist_ok=True)
    return path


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


def paint_layer(canvas: np.ndarray, fill, mask_u8: np.ndarray, opacity: float = 1.0):
    # Only allocate float buffers over the masked rectangle. Row shaders broadcast
    # to the full canvas before cropping, so their absolute Y origin is unchanged.
    x, y, w, h = cv2.boundingRect(mask_u8)
    if w and h:
        sl = np.s_[y:y+h, x:x+w]
        a = (mask_u8[sl].astype(np.float32) / 255.0 * opacity)[..., None]
        color = np.broadcast_to(np.asarray(fill, dtype=np.float32), canvas.shape)[sl]
        canvas[sl] = canvas[sl] * (1.0 - a) + color * a


def modulate_layer(canvas: np.ndarray, factor: float, mask_u8: np.ndarray):
    x, y, w, h = cv2.boundingRect(mask_u8)
    if w and h:
        sl = np.s_[y:y+h, x:x+w]
        a = (mask_u8[sl].astype(np.float32) / 255.0)[..., None]
        canvas[sl] *= 1.0 - a + a * factor


def finish_ink(rgb, alpha):
    """Keep black in the visible outline only. Joined corners are matte charcoal."""
    opaque = alpha == 255
    depth = distance_transform_edt(opaque)
    clear = distance_transform_edt(alpha > 0)
    peak = rgb.max(axis=2)
    core = (depth > 3.875) | (clear > 4.0)
    # Collapse sub-eight-level Lanczos echoes in the ink. Preserve coverage in AA.
    rgb[~opaque | ((peak < 8) & ~core)] = 0
    rgb[opaque & core & (peak < 20)] = (36, 38, 41)
    # Thin intersections of outlines can also enclose a short black segment.
    _, labels = cv2.connectedComponents(np.uint8(rgb.max(axis=2) == 0), connectivity=4)
    detached = (labels != 0) & ~np.isin(labels, np.unique(labels[alpha == 0]))
    rgb[detached] = (36, 38, 41)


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
    IRON_MID = (90, 94, 99)
    IRON_TOP_FLAT = (114, 119, 126)

    # Hard-Coat Matte Anodized Aluminum (Picatinny rails, unimount, scope rings, front NV bridge, bipod body)
    ANOD_TOP = (94, 98, 104)
    ANOD_MID = (69, 73, 79)
    ANOD_BOT = (47, 50, 55)
    ANOD_DARK = (56, 59, 64)
    SCOPE_MID = (92, 91, 89)      # Warm graphite against blued barrel steel

    # Bead-Blasted Matte Titanium / Bolt Steel (crisp machined focal accent)
    BOLT_MID = (142, 146, 152)

    # 2. Neutral matte polymer. Keep even the broad recessed faces clear of the outline.
    POLY_TOP = (85, 87, 90)
    POLY_MID = (70, 72, 75)
    POLY_BOT = (57, 59, 62)
    POLY_PANEL = (77, 79, 82)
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

    def face(points, color, clip=None, opacity=1.0, target=None):
        # Crop small masks locally, avoiding a 4096-square buffer for each facet.
        pts = _S(points, K)
        x0, y0 = np.maximum(0, pts.min(axis=0) // 16 - 2)
        x1, y1 = np.minimum(SS, pts.max(axis=0) // 16 + 4)
        sl = np.s_[y0:y1, x0:x1]
        m = np.zeros((y1-y0, x1-x0), dtype=np.uint8)
        cv2.fillPoly(m, [pts - np.int32([x0, y0]) * 16], 255, lineType=cv2.LINE_AA, shift=4)
        if clip is not None:
            np.minimum(m, clip[sl], out=m)
        if target is None:
            target = canvas
        paint_layer(target[sl], color, m, opacity)

    def plane(x0, y0, x1, y1, color, clip=None, opacity=1.0):
        face([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], color, clip, opacity)

    def socket(x, y, r, mid):
        def ring(cx, cy, r):
            return [(cx+r*np.cos(a), cy+r*np.sin(a)) for a in np.arange(16)*np.pi/8]
        face(ring(x, y+.48, r+.23), (94, 97, 102))
        face(ring(x, y, r), (34, 36, 39))
        face(ring(x, y, r*.59), mid)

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
    m_barrel = add_part(barrel_pts, IRON_MID, seam_w=1.05, seam_col=ASSY_JOIN, material="metal")
    face([(232, 245), (494, 245.2), (494, 247.6), (232, 247.5)], (107, 111, 116), m_barrel)
    face([(232, 250.8), (494, 250.5), (494, 253.6), (232, 253.8)], (72, 76, 81), m_barrel)
    plane(232, 252.8, 494, 253.7, (56, 59, 64), m_barrel)
    face([(336, 245), (359, 245), (355, 247.5), (349, 248), (346, 253.5), (336, 253.5)], (48, 52, 58), m_barrel, .59)

    # Barrel root collar & machined muzzle thread-protector crown (RedGun grey-value ring seams)
    m_broot = np.minimum(m_barrel, pmask([(232.0, 244.0), (248.5, 244.0), (248.5, 254.6), (232.0, 254.6)]))
    modulate_layer(canvas, 0.94, m_broot)
    mstroke(canvas, [(248.5, 244.4), (248.5, 254.2)], 0.80, 1.0, clip_mask=m_barrel)

    m_bmuz = np.minimum(m_barrel, pmask([(488.2, 244.4), (494.6, 244.4), (494.6, 254.2), (488.2, 254.2)]))
    modulate_layer(canvas, 0.92, m_bmuz)
    mstroke(canvas, [(488.2, 244.7), (488.2, 253.9)], 0.78, 1.05, clip_mask=m_barrel)
    mstroke(canvas, [(489.6, 244.8), (489.6, 253.8)], 1.06, 0.75, clip_mask=m_barrel)

    # -----------------------------------------------------------------------
    plane(486.7, 244.9, 488.7, 253.8, (42, 45, 49), m_barrel)
    plane(489.0, 245, 490.5, 251, (109, 113, 118), m_barrel)
    plane(492, 245.0, 494, 253.3, (55, 59, 64), m_barrel)
    plane(489, 251, 492, 253.3, (47, 51, 57), m_barrel)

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
    # The original silhouette, full foreleg span and rubber end remain fixed.
    face([(349.6, 264.5), (356, 264.5), (352.4, 268), (352.4, 272.3), (349.6, 270.9)], (93, 97, 101), m_bp_yoke)
    socket(355.8, 269.1, 3.62, (79, 83, 89))
    face([(353.7, 269.8), (357.4, 267.7), (358, 268.7), (354.25, 270.8)], METAL_SEAM)
    face([(362, 263.5), (421, 263.5), (418, 265.9), (364, 265.9)], (99, 103, 108), m_bleg)
    plane(363, 268.4, 421, 271.1, (56, 59, 63), m_bleg)
    face([(372, 265.9), (404, 265.9), (400, 268.4), (372, 268.4)], (79, 82, 86), m_bleg)
    for x in (368.5, 417.0):
        plane(x, 263.4, x+1.9, 271.3, METAL_SEAM, m_bleg)
        plane(x+2, 263.5, x+3, 268, (91, 95, 100), m_bleg)
    plane(422, 263.1, 426.5, 266.3, (96, 99, 104), m_bcollar)
    plane(423.6, 263, 425.1, 271.7, ANOD_BOT, m_bcollar)
    plane(428, 265, 445, 266.45, (120, 124, 127), m_binleg)
    for x in (431.4, 437.0, 442.05):
        plane(x, 266.5, x+1.35, 270, ANOD_BOT, m_binleg)
    face([(445.4, 262.2), (448, 261.4), (451.6, 261.4), (451.6, 264.1), (447.8, 264.1), (447.8, 270.8), (445.4, 269.2)], (77, 80, 85), m_bfoot)
    plane(449, 264.1, 451.6, 269.4, (39, 41, 44), m_bfoot)
    plane(450.3, 270, 452, 272.3, (68, 70, 73), m_bfoot)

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
    # Three broad pressings in the pre-existing short face.
    for x in (186.5, 195.0, 203.5):
        face([(x, 283), (x+2.3, 283), (x+2, 290.6), (x-.45, 290.8)], (38, 41, 45), m_mag)
        plane(x+2.4, 284, x+3.6, 290.4, (85, 89, 95), m_mag)
    face([(180, 291.1), (212.5, 290.0), (212.5, 291.3), (180, 292.6)], (76, 80, 86), m_mag)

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
    face([(300.5, 253.4), (311.6, 241.4), (315, 241.4), (305.1, 253.4)], ANOD_TOP, m_bridge)
    face([(336, 253.4), (341.3, 242), (346, 242), (340.3, 253.4)], ANOD_DARK, m_bridge)
    plane(311.5, 241.4, 347, 242.7, (103, 106, 111), m_bridge)
    plane(312.5, 242.8, 347, 244.1, METAL_SEAM, m_bridge)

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

    # The pale shoulder ends on a diagonal instead of outlining the whole stock.
    face([(25, 253.4), (100, 254.25), (104, 256.6), (83.5, 256.6), (78.5, 258.6), (38.6, 258.6), (32, 264.2), (25, 264.2)], (95, 98, 102), chassis_mask)
    face([(32, 299), (38, 294), (45, 294), (53, 283), (60, 278), (82, 273), (86, 277), (68, 296), (52, 304), (32, 304)], (62, 65, 69), chassis_mask)
    face([(90, 281), (102, 290), (113.6, 298.8), (116.8, 311.8), (101.5, 306)], (59, 61, 65), chassis_mask)
    face([(145, 279), (146.5, 283), (175, 283), (178, 278), (211, 278), (233, 270), (244, 270.4), (338.8, 266.5), (344, 262.3), (344.1, 268.6), (215, 282.5), (175, 286.8), (143, 286.8)], (60, 63, 66), chassis_mask, .88)
    face([(155.6, 253.7), (343.4, 253.7), (340.6, 256.3), (158.7, 256.3)], (103, 106, 110), chassis_mask)
    face([(212.3, 276.5), (227, 270.4), (242.2, 266.55), (333.8, 266.5), (306, 268.2), (242.3, 270.3)], (89, 92, 96), chassis_mask)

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

    # Leave every original pocket and rib in place. Replace the blurred
    # leading edge with a dark shelf and a restrained opposite return.
    for pts in (bay1_pts, bay2_pts, bay3_pts, forend_fuller):
        rim = pmask(pts)
        plane(145, 257.8, 336, 260.1, (37, 40, 43), rim)
    face([(147, 263.8), (183.8, 263.8), (181.7, 265.6), (147, 265.6)], (78, 81, 85), pmask(bay1_pts))
    face([(196.5, 269.5), (229.8, 260.6), (230.6, 263.2), (202.1, 272.1), (196, 271.1)], (73, 76, 80), pmask(bay3_pts))
    face([(238.4, 262.3), (334.8, 262.3), (333.5, 264.1), (240.2, 264.1)], (73, 76, 80), pmask(forend_fuller))
    face([(239, 259.9), (323.5, 259.9), (319.2, 262.15), (239, 262.15)], (47, 50, 54), pmask(forend_fuller))
    socket(338.8, 260.8, 2.1, (67, 70, 74))
    socket(139.0, 259.75, 2.15, (69, 72, 77))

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

    face([(126.5, 278.4), (138.8, 279.35), (135.0, 282.3), (124.8, 281.5)], (88, 90, 93), m_gpanel)
    face([(136.5, 282.6), (138.2, 280.5), (132.6, 306.2), (129.4, 306.2)], (56, 59, 63), m_gpanel)
    for i in range(4):
        x, y=124.9-1.24*i, 283.2+5.2*i
        face([(x, y), (x+4.5, y+.2), (x+3.2, y+3.25), (x-.5, y+3)], (56, 59, 62), m_gpanel)
    face([(130.7, 283.3), (133.6, 283.5), (128.8, 303.6), (126.6, 303.5)], (84, 87, 90), m_gpanel)
    face([(116.0, 308.9), (134.4, 309.3), (132.6, 311.6), (117.2, 311.6)], (46, 49, 53), chassis_mask)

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

    face([(90.7, 259.2), (116.6, 259.2), (114.5, 261.7), (92.8, 261.7), (86.9, 269.3)], (36, 39, 43), pmask(truss_inner_pocket))
    face([(86, 270), (115.5, 260.8), (117.3, 261.6), (85.4, 272.1)], (76, 79, 82), pmask(truss_inner_pocket))
    face([(40, 267.1), (62, 267.1), (59.0, 269.4), (40, 269.4)], (36, 39, 42), pmask(butt_upper_pocket))
    face([(39, 279), (43.6, 279), (42.6, 291.6), (39, 292)], (37, 40, 44), pmask(butt_lower_pocket))
    face([(27, 254.4), (30, 258.6), (30, 298.8), (26, 302.5)], (63, 66, 69), chassis_mask)
    face([(34.6, 266.0), (37, 263.5), (37, 296), (34.6, 299.3)], (87, 90, 94), chassis_mask)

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
    face([(40.8, 249.1), (43.6, 246.1), (98, 246.1), (100.46, 248.4), (94.2, 248.4), (91.4, 250.0), (40.8, 250.0)], (73, 75, 78), m_cheek)
    face([(41.2, 251.9), (98.0, 251.9), (101.2, 254.2), (41.2, 254.1)], (41, 43, 46), m_cheek)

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
        + bezier_quad((166.5, 269.2), (164.2, 275.5), (166.2, 279.1), steps=10)[1:]
        + [(163.5, 279.5)]
        + bezier_quad((163.5, 279.5), (160.9, 276.0), (163.2, 269.2), steps=10)[1:]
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
    m_scope = add_part(scope_pts, SCOPE_MID, seam_w=1.1, seam_col=ASSY_JOIN, material="metal")
    # Low-contrast, stepped anodized planes. Both breaks follow the actual flare.
    face([(129, 214), (155, 214), (165, 215.4), (227.4, 215.4), (252.4, 209.2), (268, 209.2),
          (268, 214.7), (252, 214.7), (227.4, 218.7), (165, 218.7), (153, 217.8), (129, 217.8)], (107, 106, 103), m_scope)
    face([(129, 223.7), (165, 223.1), (227.4, 223.1), (252, 225.2), (268, 225.2), (268, 233.4),
          (252, 233.4), (227.4, 226.9), (164, 226.9), (155, 228.6), (129, 228.6)], (70, 70, 70), m_scope)
    face([(227, 224.4), (252, 229.3), (268, 229.3), (268, 233.4), (252, 233.4), (227, 227.2)], (54, 55, 57), m_scope)
    face([(230.1, 216.1), (250.7, 210.8), (250.7, 214.7), (234, 217.4)], (116, 115, 113), m_scope, .65)
    plane(130.2, 213.5, 133.3, 228.4, (72, 72, 73), m_scope)
    plane(146.1, 213.6, 147.6, 228.3, (53, 54, 56), m_scope)
    plane(148.2, 214.1, 150.3, 223.2, (96, 96, 94), m_scope)
    plane(152.3, 214.6, 154.3, 227.6, (62, 62, 63), m_scope)

    # Machined tube-to-bell shoulder & sunshade collar seams
    mstroke(canvas, [(227.8, 215.2), (227.8, 226.8)], 0.86, 0.9, clip_mask=m_scope)
    mstroke(canvas, [(252.2, 209.0), (252.2, 233.0)], 0.83, 1.0, clip_mask=m_scope)
    mstroke(canvas, [(253.5, 209.0), (253.5, 233.0)], 1.06, 0.75, clip_mask=m_scope)

    plane(229, 215, 230.6, 227, (67, 67, 66), m_scope)
    plane(251.5, 209, 253.7, 233.1, (47, 47, 48), m_scope)
    plane(254, 209.2, 255.4, 225, (109, 108, 106), m_scope)
    plane(263.1, 209.1, 267.5, 233.3, (61, 62, 65), m_scope)
    plane(264.3, 210.8, 266, 228.6, (80, 81, 82), m_scope)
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
    m_cap = add_part(
        cap_pts,
        linear_shader_v(SS, K, 205.8, 234.0, RUBBER_TOP, RUBBER_MID, RUBBER_BOT),
        seam_w=1.05,
        seam_col=ASSY_JOIN,
        material="rubber",
    )

    for y in (214.1, 217.6, 221.1, 224.6, 228.1):
        plane(156.5, y-.3, 162.2, y+.95, (38, 41, 44), m_zring)
        plane(156.5, y+1.0, 162.2, y+1.7, (99, 101, 103), m_zring)
    face([(261, 206.6), (275.2, 207.2), (276.5, 209.2), (270.5, 209.2), (268.8, 208.3), (261, 208.1)], (86, 88, 91), m_cap)
    plane(268.2, 209.8, 270.7, 231.6, (78, 81, 85), m_cap)
    face([(272.2, 210), (275.3, 210), (275.3, 231.6), (272.2, 230.1)], (35, 38, 42), m_cap)
    plane(273.3, 212.8, 275.1, 225.9, (63, 75, 82), m_cap)
    plane(273.3, 214.8, 275.1, 220.2, (91, 107, 117), m_cap)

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

        plane(rx0+.6, 214.3, rx1-.6, 217.7, (97, 101, 105), m_ring)
        plane(rx0+.5, 218.1, rx1-.5, 223.7, (86, 90, 94), m_ring)
        for x in (rx0+2.8, rx1-2.8):
            face(rrect_pts(x-1, 219.3, x+1, 221.48, .5), (39, 42, 46), m_ring)
        plane(rx0+.8, 224.6, rx1-.8, 227.8, (51, 54, 58), m_ring)
        plane(rx0+.6, 228.8, rx0+3, 233.2, (84, 88, 92))
    plane(175, 233.9, 222.8, 235.25, (91, 94, 99), m_unimount)
    for x in (178.6, 219.4):
        plane(x-1.1, 235.1, x+1.1, 237.5, (107, 111, 115), m_unimount)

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
    for k, tx in enumerate(np.linspace(194.2, 201.8, 5)):
        stroke(canvas, [(tx, 207.4 if k%2 == 0 else 208.8), (tx, 210.8)], ASSY_JOIN, 0.7, closed=False)
    plane(192.2, 202.1, 203.8, 203.5, (91, 94, 98), m_tur)
    plane(192.2, 205.7, 203.8, 207.1, (35, 38, 42), m_tur)
    plane(192.2, 211.3, 203.8, 213.6, (43, 46, 50), m_tur)

    saddle_pts = rrect_pts(190.5, 214.2, 205.5, 227.8, 1.8)
    m_sad = pmask(saddle_pts)
    np.maximum(metal_mask, m_sad, out=metal_mask)
    paint_layer(canvas, linear_shader_v(SS, K, 214.2, 227.8, (60, 63, 69), (48, 51, 56), (34, 37, 42)), m_sad)
    stroke(canvas, saddle_pts, METAL_SEAM, 0.95, closed=True)

    angles = np.linspace(0, 2 * np.pi, 48, endpoint=False)
    outer_knob = [(198.0 + 6.2 * np.cos(a), 221.0 + 6.2 * np.sin(a)) for a in angles]
    mid_knob = [(198.0 + 4.8 * np.cos(a), 221.0 + 4.8 * np.sin(a)) for a in angles]
    inner_knob = [(198.0 + 3.3 * np.cos(a), 221.0 + 3.3 * np.sin(a)) for a in angles]
    paint_layer(canvas, (37, 40, 44), pmask(outer_knob))
    paint_layer(canvas, (94, 98, 104), pmask(mid_knob))
    face([(193, 220.2), (195, 216.9), (199, 215.5), (202.8, 218.7), (198, 218), (195.5, 219.5)], (126, 129, 133), pmask(mid_knob))
    paint_layer(canvas, (65, 69, 74), pmask(inner_knob))
    face([(195.3, 221.5), (200.5, 219.2), (201.1, 220.5), (195.9, 222.8)], (35, 38, 42), pmask(inner_knob))
    stroke(canvas, outer_knob, METAL_SEAM, .75, closed=True)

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
    OUTLINE_OUTER = 3.875  # Retain the original pixel bounds while clearing tight joins
    OUTLINE_INNER = 1.9   # Preserve the thumbhole, thin the small guard below
    OUTLINE_FINE = 1.12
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
    inner_ink[DT_Y0:DT_Y1, :] = np.clip(dist_in_all / 0.34, 0.0, 1.0)

    alpha_f = np.zeros((SS, SS), dtype=np.float32)
    # Tight facing edges must share the available negative space. Only reduce
    # local ink radii, keeping the mounting points, foot and stock coordinates.
    yy = np.arange(DT_Y0, DT_Y1, dtype=np.float32)[:, None] / K
    xx = np.arange(SS, dtype=np.float32)[None, :] / K

    def narrow(x0, x1, y0, y1, r):
        dx = np.maximum(x0-xx, xx-x1)
        dy = np.maximum(y0-yy, yy-y1)
        return r + np.maximum(0, np.maximum(dx, dy)) * .55

    radius = np.minimum(OUTLINE_OUTER, narrow(156, 239, 227, 235.2, 2.48))
    radius = np.minimum(radius, narrow(184, 214, 227, 233.4, 1.56))
    # Carry the fine lower ink to the final sleeve, then restore its rim.
    # It avoids a one-pixel diagonal trapped between the two black margins.
    radius = np.minimum(radius, narrow(355, 484, 255, 260, 1.64))
    inner = np.where(xx > 140, 1.32, OUTLINE_INNER)
    alpha_ext = np.clip((radius + aa_half - dist_ext) / (2.0 * aa_half), 0.0, 1.0)
    alpha_hole = np.clip((inner + aa_half - dist_in_hole) / (2.0 * aa_half), 0.0, 1.0)
    alpha_fine = np.clip((OUTLINE_FINE + aa_half - dist_out_fine) / (2.0 * aa_half), 0.0, 1.0)

    alpha_f[DT_Y0:DT_Y1, :] = np.where(hole_raw, np.maximum(alpha_hole, alpha_fine), np.maximum(alpha_ext, alpha_fine))

    vis_mask = np.maximum(sil_mask, fine_sil_mask)
    sil_a = (vis_mask.astype(np.float32) / 255.0) * inner_ink
    rgb_ss = np.clip(np.round(canvas * sil_a[:, :, None]), 0, 255).astype(np.uint8)
    a_ss = np.clip(np.round(alpha_f * 255.0), 0, 255).astype(np.uint8)

    out_rgb = np.array(
        Image.fromarray(rgb_ss).resize((OUT, OUT), Image.Resampling.LANCZOS),
        dtype=np.uint8,
    )
    out_a = cv2.resize(a_ss, (OUT, OUT), interpolation=cv2.INTER_AREA)

    # Strict RimWorld black-matted AA hard invariant: zero non-black pixels where alpha < 255
    finish_ink(out_rgb, out_a)
    return Image.fromarray(np.dstack([out_rgb, out_a]))


# ---------------------------------------------------------------------------
# Validate the exported sprite.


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


def main():
    parser = argparse.ArgumentParser(description="Render only the CS/LR4 sprite into cslr4/final.")
    parser.parse_args()
    sprite = build_cslr4_weapon()
    validate_texture("CSLR4", sprite)
    out = output_file("CSLR4.png")
    sprite.save(out)
    print(out.name, hashlib.sha256(out.read_bytes()).hexdigest(), flush=True)


if __name__ == "__main__":
    main()
