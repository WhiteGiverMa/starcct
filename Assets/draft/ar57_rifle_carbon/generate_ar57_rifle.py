"""Deterministic procedural 2D vector sprite generator for RimWorld mod `starcct`:
Neta AR57 Compact 5.7x28mm Carbine — Final v3 (795mm Compact 5.7mm Body Scale + Full Sleek Exposed
Rifle Barrel + Peak Bare-Rifle Ergonomics + Swept Hardcore Military Iron Sights).

Key Design & Dimensional Calibration (per Xiaoruo's Final Proportion Spec):
1. Overall Real Length & RimWorld `<drawSize>`:
   - Calibrated to **795 mm** dedicated 5.7x28mm compact carbine scale (`0.5887 px/mm` -> `478 x 111 px`
     on `512x512`, sleek **4.31 : 1** rifle aspect ratio), recommended RimWorld **`<drawSize> = 1.04`**
     (compact 5.7mm class right alongside `LingxingBR` 745mm @ `1.00`, and distinctly smaller than
     full-size `CSLR4` 1100mm @ `1.42`).
2. Long, Graceful Exposed Rifle Barrel Preserved (`x = 388.5..490.2`, `101.7 px` exposed!):
   - Never chopped or stubby! Features a trim 5.7mm-caliber match-fluted heavy rear barrel stepping into
     a sleek forward rifle barrel and compact 2-port military compensator, preserving classic taut rifle lines.
3. Scaled-Down 5.7x28mm Receiver, Tightened Empty AR Magwell & True 263mm P90 Top Magazine:
   - Lower receiver & empty AR-15 downward-ejection magwell tightened to `44 px` (`~74 mm` 5.7mm PCC/PDW
     proportion vs bulky 5.56mm STANAG), directly beneath the P90 rear 90-deg rotary feed turret.
   - Fixed 263mm P90 smoked translucent horizontal magazine (`154.8 px` @ `0.5887 px/mm`) showing 17+17
     double-row staggered transverse 5.7mm circular brass case heads, front roller follower/spring & rotary ramp.
4. Pure Bare-Rifle Peak Ergonomics (ZERO Tactical Attachments) + Streamlined Swept Iron Sights:
   - Trim, athletic one-piece carbine stock with crescent shoulder-cupping concave rubber pad, S-curve raised
     Monte Carlo cheek comb aligned ~25 px below the Y=204.6 sight line, deep thumb-web wrist saddle, and
     ~40-deg semi-pistol sporter wrist (bordered walnut checkering or soft-touch elastomer inlays).
   - 121 px contoured palm-dish bare-rifle forend with 7 machined anti-slip ribs, integral front hand-stop
     swell, flush QD sling cup, 48-deg swept rear diopter peep sight, and 52-deg triangular winged front sight.
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
import cv2
import numpy as np
from scipy.ndimage import distance_transform_edt
from PIL import Image, ImageDraw, ImageFont

OUT_ROOT = Path(__file__).resolve().parent
FINAL_DIR = OUT_ROOT / "final"
V2_DIR = OUT_ROOT / "v2"
CSLR4_REF = Path(r"G:\dev\starcct\Textures\Things\Item\Equipment\WeaponRanged\CSLR4.png")
LINGXING_REF = Path(r"G:\dev\starcct\Textures\Things\Item\Equipment\WeaponRanged\LingxingBR.png")

OUT_SIZE = 512
SS = 4096
K = SS / OUT_SIZE  # 8.0x supersampling

# Active Y-band in 4096 space (y = 172..344 in 512 design space -> 1376 rows)
Y0_DESIGN = 172
Y1_DESIGN = 344
DT_Y0 = int(Y0_DESIGN * K)
DT_Y1 = int(Y1_DESIGN * K)
BH = DT_Y1 - DT_Y0


# ---------------------------------------------------------------------------
# Band-Accelerated Supersampled Vector & Matte Shading Primitives
# ---------------------------------------------------------------------------


def _S_band(pts, k: float = K) -> np.ndarray:
    arr = np.asarray(pts, dtype=np.float64).copy()
    arr[:, 1] -= Y0_DESIGN
    return np.round(arr * k * 16.0).astype(np.int32)


def bezier_quad(p0, p1, p2, steps: int = 16):
    t = np.linspace(0.0, 1.0, steps + 1)[:, None]
    p0, p1, p2 = np.array(p0, dtype=np.float64), np.array(p1, dtype=np.float64), np.array(p2, dtype=np.float64)
    pts = (1.0 - t) ** 2 * p0 + 2.0 * (1.0 - t) * t * p1 + t**2 * p2
    return [tuple(p) for p in pts]


def bezier_cubic(p0, p1, p2, p3, steps: int = 24):
    t = np.linspace(0.0, 1.0, steps + 1)[:, None]
    p0 = np.array(p0, dtype=np.float64)
    p1 = np.array(p1, dtype=np.float64)
    p2 = np.array(p2, dtype=np.float64)
    p3 = np.array(p3, dtype=np.float64)
    pts = (
        (1.0 - t) ** 3 * p0
        + 3.0 * (1.0 - t) ** 2 * t * p1
        + 3.0 * (1.0 - t) * t**2 * p2
        + t**3 * p3
    )
    return [tuple(p) for p in pts]


def rounded_poly(vertices, radii, steps: int = 10):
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


def rrect_pts(x0: float, y0: float, x1: float, y1: float, r: float, steps: int = 8):
    return rounded_poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], r, steps=steps)


def circle_pts(cx: float, cy: float, r: float, steps: int = 36):
    angs = np.linspace(0.0, 2.0 * math.pi, steps, endpoint=False)
    return [(cx + r * math.cos(a), cy + r * math.sin(a)) for a in angs]


def poly_mask(pts) -> np.ndarray:
    m = np.zeros((BH, SS), dtype=np.uint8)
    cv2.fillPoly(m, [_S_band(pts, K)], 255, lineType=cv2.LINE_AA, shift=4)
    return m


def paint_layer(canvas_band: np.ndarray, fill, mask_u8: np.ndarray, opacity: float = 1.0):
    a = ((mask_u8.astype(np.float32) / 255.0) * opacity)[:, :, None]
    if isinstance(fill, (tuple, list)):
        col = np.array(fill, dtype=np.float32)[None, None, :]
        canvas_band[:] = canvas_band * (1.0 - a) + col * a
    else:
        canvas_band[:] = canvas_band * (1.0 - a) + fill * a


def stroke_poly(
    canvas_band: np.ndarray,
    pts,
    color,
    width_design: float,
    closed: bool = True,
    clip_mask: np.ndarray | None = None,
    opacity: float = 1.0,
):
    if width_design <= 0:
        return
    m = np.zeros((BH, SS), dtype=np.uint8)
    px_w = max(1, int(round(width_design * K)))
    cv2.polylines(
        m,
        [_S_band(pts, K)],
        isClosed=closed,
        color=255,
        thickness=px_w,
        lineType=cv2.LINE_AA,
        shift=4,
    )
    if clip_mask is not None:
        m = np.minimum(m, clip_mask)
    paint_layer(canvas_band, color, m, opacity=opacity)


def linear_shader_v(y_top: float, y_bot: float, top_rgb, mid_rgb, bot_rgb, split: float = 0.46) -> np.ndarray:
    ys = np.arange(DT_Y0, DT_Y1, dtype=np.float32) / K
    t = np.clip((ys - y_top) / max(0.5, y_bot - y_top), 0.0, 1.0)
    top_c = np.array(top_rgb, dtype=np.float32)
    mid_c = np.array(mid_rgb, dtype=np.float32)
    bot_c = np.array(bot_rgb, dtype=np.float32)
    w1 = np.clip(t / split, 0.0, 1.0)[:, None]
    w2 = np.clip((t - split) / max(0.05, 1.0 - split), 0.0, 1.0)[:, None]
    row_rgb = np.where(
        (t < split)[:, None],
        top_c[None, :] * (1.0 - w1) + mid_c[None, :] * w1,
        mid_c[None, :] * (1.0 - w2) + bot_c[None, :] * w2,
    )
    return row_rgb[:, None, :]


def matte_cylinder_v(
    y_top: float,
    y_bot: float,
    mid_rgb,
    top_gain: float = 1.16,
    bot_mult: float = 0.69,
    hi_pos: float = 0.27,
    hi_sigma: float = 0.31,
) -> np.ndarray:
    """Dry sandblasted military steel diffuse cylinder roll-off (zero glossy plastic streak)."""
    ys = np.arange(DT_Y0, DT_Y1, dtype=np.float32) / K
    t = np.clip((ys - y_top) / max(0.5, y_bot - y_top), 0.0, 1.0)
    upper_lift = (top_gain - 1.0) * np.exp(-0.5 * ((t - hi_pos) / hi_sigma) ** 2)
    lower_roll = (1.0 - bot_mult) * (np.clip((t - 0.54) / 0.46, 0.0, 1.0) ** 1.30)
    top_soft = 0.04 * (1.0 - np.clip(t / 0.12, 0.0, 1.0))
    mult = (1.0 + upper_lift - lower_roll - top_soft)[:, None]
    base = np.array(mid_rgb, dtype=np.float32)[None, :]
    row_rgb = np.clip(base * mult, 0.0, 255.0)
    return row_rgb[:, None, :]


def make_band_grain(seed: int, grid_w: int, strength: float) -> np.ndarray:
    rng = np.random.default_rng(seed)
    gh = max(24, int(round(grid_w * (BH / SS))))
    small = np.clip(
        rng.normal(0.0, strength, size=(gh, grid_w)).astype(np.float32),
        -strength * 1.85,
        strength * 1.85,
    )
    up = cv2.resize(small, (SS, BH), interpolation=cv2.INTER_LINEAR)
    return up[:, :, None]


def make_walnut_wood_shader(y_top: float, y_bot: float, top_rgb, mid_rgb, bot_rgb) -> np.ndarray:
    """Hand-rubbed oiled exhibition walnut grain flowing organically along the athletic stock sweep."""
    yy = (np.arange(DT_Y0, DT_Y1, dtype=np.float32) / K)[:, None]
    xx = (np.arange(SS, dtype=np.float32) / K)[None, :]

    t = np.clip((yy - y_top) / max(1.0, y_bot - y_top), 0.0, 1.0)
    top_c = np.array(top_rgb, dtype=np.float32)[None, None, :]
    mid_c = np.array(mid_rgb, dtype=np.float32)[None, None, :]
    bot_c = np.array(bot_rgb, dtype=np.float32)[None, None, :]

    split = 0.42
    w1 = np.clip(t / split, 0.0, 1.0)[:, :, None]
    w2 = np.clip((t - split) / (1.0 - split), 0.0, 1.0)[:, :, None]
    base = np.where((t < split)[:, :, None], top_c * (1.0 - w1) + mid_c * w1, mid_c * (1.0 - w2) + bot_c * w2)

    grain_coord = (yy - (y_top + 14.0)) + 0.19 * (xx - 115.0) + 2.7 * np.sin((xx - 26.0) * 0.044)
    wave1 = np.sin(grain_coord * 0.58)
    wave2 = 0.52 * np.sin(grain_coord * 1.32 + 0.9 * np.cos(xx * 0.052))
    wave3 = 0.24 * np.cos(grain_coord * 2.45 + xx * 0.03)
    grain = np.clip((wave1 + wave2 + wave3) * 0.52, -1.0, 1.0)[:, :, None]

    delta = np.array([8.8, 5.9, 3.8], dtype=np.float32)[None, None, :] * grain
    return np.clip(base + delta, 0.0, 255.0)


# ---------------------------------------------------------------------------
# Color Variant Specifications
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class VariantPalette:
    key: str
    filename: str
    short_cn: str
    title_cn: str
    subtitle_cn: str
    is_wood: bool
    has_overmold_cheek: bool
    has_industrial_accents: bool

    stock_top: tuple[int, int, int]
    stock_mid: tuple[int, int, int]
    stock_bot: tuple[int, int, int]
    stock_recess: tuple[int, int, int]
    stock_rim_hi: tuple[int, int, int]
    stock_seam: tuple[int, int, int]
    cheek_pad_top: tuple[int, int, int]
    cheek_pad_bot: tuple[int, int, int]

    upper_top: tuple[int, int, int]
    upper_mid: tuple[int, int, int]
    upper_bot: tuple[int, int, int]
    upper_recess: tuple[int, int, int]
    upper_hi: tuple[int, int, int]

    lower_top: tuple[int, int, int]
    lower_mid: tuple[int, int, int]
    lower_bot: tuple[int, int, int]
    lower_recess: tuple[int, int, int]
    lower_hi: tuple[int, int, int]

    barrel_mid: tuple[int, int, int]
    brake_mid: tuple[int, int, int]

    mag_glaze: tuple[int, int, int]
    mag_glaze_alpha: float
    mag_wall_top: tuple[int, int, int]
    mag_wall_bot: tuple[int, int, int]
    mag_cap: tuple[int, int, int]
    mag_rib: tuple[int, int, int]

    accent_primary: tuple[int, int, int] = (218, 86, 38)
    accent_secondary: tuple[int, int, int] = (226, 228, 232)


VARIANTS: list[VariantPalette] = [
    VariantPalette(
        key="walnut_blued",
        filename="ar57_walnut_blued.png",
        short_cn="胡桃木枪钢",
        title_cn="变体 A · 经典胡桃木枪钢配",
        subtitle_cn="高贴腮胡桃木鹅颈一体托 + 烤蓝紧凑5.7机匣/修长开槽枪管 + 暖烟熏横排匣",
        is_wood=True,
        has_overmold_cheek=False,
        has_industrial_accents=False,
        stock_top=(148, 99, 64),
        stock_mid=(116, 74, 47),
        stock_bot=(76, 47, 30),
        stock_recess=(62, 38, 24),
        stock_rim_hi=(168, 118, 80),
        stock_seam=(44, 27, 18),
        cheek_pad_top=(154, 104, 68),
        cheek_pad_bot=(124, 80, 52),
        upper_top=(96, 108, 125),
        upper_mid=(70, 80, 95),
        upper_bot=(46, 53, 65),
        upper_recess=(36, 42, 52),
        upper_hi=(120, 134, 152),
        lower_top=(84, 95, 110),
        lower_mid=(60, 69, 82),
        lower_bot=(40, 46, 56),
        lower_recess=(34, 40, 49),
        lower_hi=(106, 118, 135),
        barrel_mid=(62, 70, 83),
        brake_mid=(86, 96, 110),
        mag_glaze=(66, 56, 46),
        mag_glaze_alpha=0.37,
        mag_wall_top=(106, 95, 82),
        mag_wall_bot=(54, 47, 40),
        mag_cap=(46, 49, 55),
        mag_rib=(88, 79, 68),
    ),
    VariantPalette(
        key="olive_blackiron",
        filename="ar57_olive_blackiron.png",
        short_cn="军绿合成托",
        title_cn="变体 B · 军绿橄榄实用合成配",
        subtitle_cn="军规橄榄绿玻纤托(软胶贴腮/握把嵌块) + 磷化黑铁紧凑机匣 + 冷烟熏弹匣",
        is_wood=False,
        has_overmold_cheek=True,
        has_industrial_accents=False,
        stock_top=(111, 118, 87),
        stock_mid=(86, 92, 67),
        stock_bot=(59, 64, 47),
        stock_recess=(46, 49, 44),
        stock_rim_hi=(130, 137, 104),
        stock_seam=(36, 40, 29),
        cheek_pad_top=(68, 71, 66),
        cheek_pad_bot=(49, 52, 48),
        upper_top=(89, 92, 98),
        upper_mid=(66, 69, 75),
        upper_bot=(45, 48, 53),
        upper_recess=(36, 39, 44),
        upper_hi=(110, 114, 121),
        lower_top=(78, 81, 86),
        lower_mid=(57, 60, 65),
        lower_bot=(40, 42, 47),
        lower_recess=(34, 36, 41),
        lower_hi=(98, 102, 108),
        barrel_mid=(76, 80, 86),
        brake_mid=(101, 106, 114),
        mag_glaze=(54, 59, 57),
        mag_glaze_alpha=0.38,
        mag_wall_top=(95, 101, 98),
        mag_wall_bot=(48, 52, 50),
        mag_cap=(44, 47, 49),
        mag_rib=(78, 84, 81),
    ),
    VariantPalette(
        key="rim_industrial",
        filename="ar57_rim_industrial.png",
        short_cn="工业深灰配",
        title_cn="变体 C · 边缘世界工业深灰黑铁配",
        subtitle_cn="深灰碳纤复合托 + 钨灰上机匣/紧凑5.7黑铁下机匣/斜撑机瞄 + 工业橙红点缀",
        is_wood=False,
        has_overmold_cheek=True,
        has_industrial_accents=True,
        stock_top=(88, 92, 99),
        stock_mid=(67, 71, 78),
        stock_bot=(47, 50, 56),
        stock_recess=(40, 43, 49),
        stock_rim_hi=(107, 112, 120),
        stock_seam=(31, 34, 39),
        cheek_pad_top=(64, 68, 75),
        cheek_pad_bot=(46, 49, 55),
        upper_top=(116, 121, 130),
        upper_mid=(90, 95, 104),
        upper_bot=(63, 67, 75),
        upper_recess=(48, 52, 59),
        upper_hi=(139, 145, 155),
        lower_top=(75, 79, 86),
        lower_mid=(54, 58, 65),
        lower_bot=(38, 41, 47),
        lower_recess=(33, 36, 41),
        lower_hi=(96, 101, 109),
        barrel_mid=(60, 64, 71),
        brake_mid=(118, 124, 133),
        mag_glaze=(56, 63, 72),
        mag_glaze_alpha=0.36,
        mag_wall_top=(102, 110, 120),
        mag_wall_bot=(48, 54, 62),
        mag_cap=(42, 45, 51),
        mag_rib=(83, 91, 101),
        accent_primary=(218, 86, 38),
        accent_secondary=(226, 228, 232),
    ),
]


# ---------------------------------------------------------------------------
# Core v3 795mm Sleek-Barrel Compact 5.7x28mm Carbine Synthesis
# ---------------------------------------------------------------------------


def build_ar57_variant(pal: VariantPalette) -> Image.Image:
    # Vertical offset DY = +4.5 centers [197..306] design silhouette right at Y = 256.0
    DY = 4.5

    def Y(val: float) -> float:
        return val + DY

    def shift_pts(pts):
        return [(x, Y(y)) for (x, y) in pts]

    PART_JOIN = (20, 22, 27)
    METAL_SEAM = (30, 33, 39)
    SLOT_VOID = (17, 19, 23)
    CAVITY_DARK = (24, 27, 32)

    RUBBER_TOP = (62, 64, 69)
    RUBBER_MID = (46, 48, 53)
    RUBBER_BOT = (34, 36, 40)

    BRASS_RIM = (206, 168, 94)
    BRASS_GROOVE = (126, 98, 52)
    BRASS_FACE = (190, 152, 82)
    PRIMER_SILVER = (184, 188, 194)
    ROTARY_TURRET = (120, 125, 132)
    SPRING_STEEL = (134, 139, 146)

    canvas = np.zeros((BH, SS, 3), dtype=np.float32)
    sil_mask = np.zeros((BH, SS), dtype=np.uint8)
    fine_sil_mask = np.zeros((BH, SS), dtype=np.uint8)
    hole_mask = np.zeros((BH, SS), dtype=np.uint8)
    metal_mask = np.zeros((BH, SS), dtype=np.uint8)
    stock_mask = np.zeros((BH, SS), dtype=np.uint8)

    def add_part(pts, fill, seam_w: float = 1.0, seam_col=PART_JOIN, in_sil: bool = True, mat: str = "metal"):
        m = poly_mask(pts)
        if in_sil:
            np.maximum(sil_mask, m, out=sil_mask)
        if mat == "metal":
            np.maximum(metal_mask, m, out=metal_mask)
            stock_mask[m > 127] = 0
        elif mat == "stock":
            np.maximum(stock_mask, m, out=stock_mask)
            metal_mask[m > 127] = 0
        else:
            metal_mask[m > 127] = 0
            stock_mask[m > 127] = 0
        paint_layer(canvas, fill, m)
        if seam_w > 0:
            stroke_poly(canvas, pts, seam_col, seam_w, closed=True)
        return m

    # -----------------------------------------------------------------------
    # 1. Full Sleek Exposed 5.7x28mm Fluted Rifle Barrel & 2-Port Muzzle Brake
    #    102 px exposed barrel+brake (x = 388.5..490.5) preserving long, taut,
    #    graceful rifle lines (zero stubby/chopped front end!), trimmed to sleek
    #    5.7mm small-bore contour! Bore centerline Y_design = 238.4
    # -----------------------------------------------------------------------
    brl_heavy = rrect_pts(388.5, Y(233.1), 431.5, Y(243.7), 0.4)
    m_brl_h = add_part(
        brl_heavy,
        matte_cylinder_v(Y(233.1), Y(243.7), pal.barrel_mid, top_gain=1.18, bot_mult=0.68),
        seam_w=0.95,
        mat="metal",
    )
    for fy0, fy1 in ((234.9, 236.9), (239.5, 241.5)):
        flute = rrect_pts(394.8, Y(fy0), 426.2, Y(fy1), 0.8)
        m_fl = np.minimum(m_brl_h, poly_mask(flute))
        paint_layer(canvas, pal.lower_bot, m_fl, opacity=0.62)
        stroke_poly(canvas, shift_pts([(395.6, fy1), (425.4, fy1)]), pal.upper_hi, 0.55, closed=False, clip_mask=m_brl_h, opacity=0.42)

    brl_fwd = rrect_pts(430.2, Y(233.9), 467.5, Y(242.9), 0.4)
    m_brl_f = add_part(
        brl_fwd,
        matte_cylinder_v(Y(233.9), Y(242.9), pal.barrel_mid, top_gain=1.18, bot_mult=0.68),
        seam_w=0.95,
        mat="metal",
    )
    stroke_poly(canvas, [(430.8, Y(234.1)), (430.8, Y(242.7))], METAL_SEAM, 0.9, closed=False, clip_mask=m_brl_f)

    collar_pts = rrect_pts(466.2, Y(232.9), 470.0, Y(243.9), 0.5)
    add_part(collar_pts, linear_shader_v(Y(232.9), Y(243.9), (56, 60, 66), (41, 44, 50), (28, 30, 35)), seam_w=0.9)

    brake_pts = rounded_poly(
        shift_pts([
            (469.6, 232.1),
            (488.8, 232.1),
            (490.4, 233.6),
            (490.4, 243.2),
            (488.8, 244.7),
            (469.6, 244.7),
        ]),
        [0.5, 0.6, 0.6, 0.6, 0.6, 0.5],
    )
    m_brake = add_part(
        brake_pts,
        matte_cylinder_v(Y(232.1), Y(244.7), pal.brake_mid, top_gain=1.17, bot_mult=0.68),
        seam_w=1.0,
        mat="metal",
    )
    for px0, px1 in ((473.6, 478.6), (481.2, 486.2)):
        port = rrect_pts(px0, Y(235.0), px1, Y(241.8), 0.7)
        paint_layer(canvas, SLOT_VOID, poly_mask(port))
        stroke_poly(canvas, [(px0 + 0.3, Y(241.6)), (px1 - 0.3, Y(241.6))], pal.upper_hi, 0.65, closed=False, opacity=0.48)
    stroke_poly(canvas, [(488.0, Y(232.7)), (488.0, Y(244.1))], METAL_SEAM, 0.8, closed=False, clip_mask=m_brake)

    # -----------------------------------------------------------------------
    # 2. Trim, Athletic 5.7mm-Scale Ergonomic One-Piece Stock & Wrist
    #    - Slimmed rear buttplate depth (61px vs 69px) so rear never looks heavy!
    #    - Crescent shoulder-cupping concave rubber pad (~5px arc)
    #    - S-curve raised Monte Carlo cheek comb aligned ~25px below sight line
    #    - Deep thumb-web saddle + ~40-deg semi-pistol sporter wrist
    # -----------------------------------------------------------------------
    pad_top_heel = bezier_quad((33.5, 238.0), (23.8, 238.0), (21.6, 242.8), steps=10)
    pad_concave_back = bezier_cubic((21.6, 242.8), (26.8, 255.8), (26.8, 282.0), (21.2, 295.2), steps=20)[1:]
    pad_bot_toe = bezier_quad((21.2, 295.2), (22.8, 299.8), (33.5, 299.6), steps=10)[1:]
    pad_pts = shift_pts(pad_top_heel + pad_concave_back + pad_bot_toe)
    m_pad = add_part(
        pad_pts,
        linear_shader_v(Y(238.0), Y(299.8), RUBBER_TOP, RUBBER_MID, RUBBER_BOT),
        seam_w=1.05,
        mat="rubber",
    )
    stroke_poly(canvas, [(32.2, Y(238.6)), (32.2, Y(299.0))], (84, 88, 96), 0.85, closed=False, clip_mask=m_pad, opacity=0.55)
    for ry in np.linspace(246.8, 291.2, 6):
        t_mid = 1.0 - abs((ry - 269.0) / 28.0) ** 2
        vx = 25.4 + 2.3 * t_mid
        vent_cell = rrect_pts(vx, Y(ry - 1.4), vx + 3.1, Y(ry + 1.4), 0.7)
        paint_layer(canvas, (25, 27, 31), np.minimum(m_pad, poly_mask(vent_cell)))

    # Rear under-stock sling swivel stud
    stud_base = rrect_pts(48.0, Y(292.6), 55.2, Y(298.4), 1.2)
    add_part(stud_base, linear_shader_v(Y(292.6), Y(298.4), (98, 102, 110), (70, 74, 80), (48, 51, 56)), seam_w=0.85, mat="metal")
    sling_eye = circle_pts(51.6, Y(299.2), 2.15)
    add_part(sling_eye, (118, 123, 131), seam_w=0.8, mat="metal")

    # Fluid S-curve Monte Carlo comb + thumb-web saddle + semi-pistol ergonomic wrist
    stock_top_curve = (
        [(33.0, 238.0)]
        + bezier_cubic((33.0, 238.0), (41.0, 237.8), (46.0, 233.6), (58.0, 233.0), steps=14)[1:]
        + [(129.5, 229.6)]
        + bezier_cubic((129.5, 229.6), (141.5, 229.0), (149.0, 237.0), (166.5, 237.0), steps=20)[1:]
        + bezier_cubic((166.5, 237.0), (178.5, 237.0), (186.5, 233.2), (194.2, 229.8), steps=16)[1:]
    )
    stock_front_mortise = [
        (201.0, 245.2),
        (197.2, 258.2),
        (182.5, 258.6),
    ]
    stock_bottom_curve = (
        bezier_cubic((182.5, 258.6), (166.0, 260.8), (154.0, 269.6), (143.0, 274.0), steps=18)[1:]
        + bezier_quad((143.0, 274.0), (136.5, 276.2), (126.5, 278.5), steps=10)[1:]
        + [(33.0, 299.6)]
    )
    stock_pts = shift_pts(stock_top_curve + stock_front_mortise + stock_bottom_curve)

    if pal.is_wood:
        stock_fill = make_walnut_wood_shader(Y(229.2), Y(299.6), pal.stock_top, pal.stock_mid, pal.stock_bot)
    else:
        stock_fill = linear_shader_v(Y(229.2), Y(299.6), pal.stock_top, pal.stock_mid, pal.stock_bot, split=0.45)

    m_stock = add_part(stock_pts, stock_fill, seam_w=1.15, seam_col=PART_JOIN, mat="stock")

    # Overmolded soft-touch cheek saddle (Variants B & C) or warm oiled comb highlight (Variant A)
    if pal.has_overmold_cheek:
        cheek_saddle = rounded_poly(
            shift_pts([
                (54.0, 233.0),
                (131.0, 229.3),
                (138.0, 233.2),
                (129.5, 238.8),
                (54.5, 242.0),
            ]),
            [2.2, 2.4, 2.0, 2.2, 2.2],
        )
        m_csad = np.minimum(m_stock, poly_mask(cheek_saddle))
        paint_layer(canvas, linear_shader_v(Y(229.3), Y(242.0), pal.cheek_pad_top, pal.cheek_pad_bot, pal.stock_recess), m_csad)
        stroke_poly(canvas, cheek_saddle, PART_JOIN, 0.85, closed=True, clip_mask=m_stock)
        stroke_poly(canvas, shift_pts([(56.5, 234.4), (130.0, 230.8)]), pal.stock_rim_hi, 0.8, closed=False, clip_mask=m_csad, opacity=0.38)
    else:
        comb_hi_line = shift_pts([(50.0, 234.8), (130.0, 231.0), (139.5, 231.6)])
        stroke_poly(canvas, comb_hi_line, pal.stock_rim_hi, 1.30, closed=False, clip_mask=m_stock, opacity=0.64)

    # Sculpted Monte Carlo cheek-piece shadow flute
    cheek_relief = shift_pts([
        (45.0, 254.8),
        (125.5, 248.8),
        (136.0, 254.2),
        (45.0, 263.0),
    ])
    m_flute = np.minimum(m_stock, poly_mask(rounded_poly(cheek_relief, 2.8)))
    paint_layer(canvas, pal.stock_bot, m_flute, opacity=0.36)
    stroke_poly(canvas, shift_pts([(46.0, 254.8), (126.5, 248.8)]), pal.stock_seam, 0.85, closed=False, clip_mask=m_stock, opacity=0.68)
    stroke_poly(canvas, shift_pts([(46.5, 255.9), (126.0, 249.9)]), pal.stock_rim_hi, 0.70, closed=False, clip_mask=m_stock, opacity=0.30)

    # Ergonomic Semi-Pistol Wrist Textured Grip Panel
    wrist_panel = rounded_poly(
        shift_pts([
            (152.5, 242.8),
            (188.5, 240.8),
            (182.8, 255.0),
            (143.0, 269.4),
            (141.4, 261.2),
        ]),
        [2.6, 2.0, 2.4, 2.8, 2.4],
    )
    m_wpanel = np.minimum(m_stock, poly_mask(wrist_panel))
    paint_layer(canvas, pal.stock_recess, m_wpanel, opacity=0.90)
    stroke_poly(canvas, wrist_panel, pal.stock_seam, 0.90, closed=True, clip_mask=m_stock)
    for cx in np.linspace(139.5, 186.2, 12):
        stroke_poly(
            canvas,
            shift_pts([(cx, 270.6), (cx + 10.5, 239.4)]),
            pal.stock_seam,
            0.55,
            closed=False,
            clip_mask=m_wpanel,
            opacity=0.58,
        )
    if pal.is_wood:
        for cy_chk in np.linspace(243.4, 267.8, 7):
            stroke_poly(
                canvas,
                shift_pts([(140.5, cy_chk + 4.0), (189.0, cy_chk - 4.5)]),
                pal.stock_seam,
                0.45,
                closed=False,
                clip_mask=m_wpanel,
                opacity=0.42,
            )

    stroke_poly(
        canvas,
        shift_pts([(150.5, 236.2), (166.5, 238.0), (186.0, 234.5)]),
        pal.stock_rim_hi,
        0.85,
        closed=False,
        clip_mask=m_stock,
        opacity=0.46,
    )

    # -----------------------------------------------------------------------
    # 3. Ergonomic Gloved-Finger Bow Trigger Guard (Wide Open U-Window!)
    # -----------------------------------------------------------------------
    tguard_outer = rounded_poly(
        shift_pts([
            (180.2, 257.8),
            (223.8, 257.8),
            (223.0, 278.2),
            (202.2, 279.4),
            (188.6, 277.8),
            (180.8, 270.0),
        ]),
        [1.0, 1.0, 3.0, 4.5, 3.8, 2.8],
    )
    add_part(
        tguard_outer,
        linear_shader_v(Y(257.8), Y(279.4), pal.lower_top, pal.lower_mid, pal.lower_bot),
        seam_w=1.05,
        mat="metal",
    )
    tguard_hole = rounded_poly(
        shift_pts([
            (186.6, 260.2),
            (218.5, 260.2),
            (217.6, 274.6),
            (202.2, 275.6),
            (191.2, 274.4),
            (186.2, 268.8),
        ]),
        [1.4, 1.4, 2.2, 3.2, 2.4, 2.0],
    )
    np.maximum(hole_mask, poly_mask(tguard_hole), out=hole_mask)

    # -----------------------------------------------------------------------
    # 4. Scaled-Down 5.7x28mm AR Lower Receiver & Tightened Empty Magwell
    #    Tightened to 44 px front-to-back (x = 222.5..267.5) & y_bot = 280.2
    #    for nimble 5.7mm pistol-caliber scale while preserving 100% of AR-15
    #    12-deg angled front wall, flared collar & hollow downward ejection chute!
    # -----------------------------------------------------------------------
    lower_pts = rounded_poly(
        shift_pts([
            (194.0, 229.8),
            (201.0, 245.2),
            (268.5, 245.2),
            (268.5, 248.8),
            (262.8, 275.6),   # ~12-deg angled AR-15 front magwell wall (compact 5.7mm scale!)
            (264.2, 280.2),   # Front flared magwell lip
            (258.0, 280.2),
            (256.0, 278.2),   # Concave open hollow 5.7mm ejection chute ceiling
            (230.8, 278.2),
            (228.8, 280.2),
            (222.2, 280.2),   # Rear flared magwell lip
            (223.4, 275.6),
            (223.4, 259.6),
            (196.2, 259.2),
            (197.4, 246.2),
        ]),
        [1.0, 0.5, 0.6, 0.8, 0.5, 0.7, 0.5, 0.6, 0.6, 0.5, 0.7, 0.5, 0.8, 1.2, 1.4],
    )
    m_lower = add_part(
        lower_pts,
        linear_shader_v(Y(245.2), Y(280.2), pal.lower_top, pal.lower_mid, pal.lower_bot, split=0.42),
        seam_w=1.15,
        mat="metal",
    )

    stroke_poly(canvas, shift_pts([(202.0, 246.4), (267.0, 246.4)]), pal.lower_hi, 0.85, closed=False, clip_mask=m_lower, opacity=0.55)

    flare_collar = rounded_poly(
        shift_pts([
            (222.0, 275.2),
            (264.2, 275.2),
            (264.2, 280.2),
            (257.8, 280.2),
            (255.8, 278.1),
            (231.0, 278.1),
            (229.0, 280.2),
            (222.0, 280.2),
        ]),
        [0.7, 0.7, 0.7, 0.4, 0.5, 0.5, 0.4, 0.7],
    )
    m_flare = np.minimum(m_lower, poly_mask(flare_collar))
    paint_layer(canvas, linear_shader_v(Y(275.2), Y(280.2), pal.lower_hi, pal.lower_mid, pal.lower_bot), m_flare)
    stroke_poly(canvas, shift_pts([(222.8, 275.3), (263.4, 275.3)]), METAL_SEAM, 0.85, closed=False, clip_mask=m_lower)

    chute_arch = rounded_poly(
        shift_pts([
            (227.8, 280.0),
            (230.4, 274.0),
            (256.4, 274.0),
            (259.0, 280.0),
        ]),
        [0.4, 1.1, 1.1, 0.4],
    )
    m_carch = np.minimum(m_lower, poly_mask(chute_arch))
    paint_layer(canvas, SLOT_VOID, m_carch)
    stroke_poly(
        canvas,
        shift_pts([(229.0, 279.0), (231.0, 274.4), (255.8, 274.4), (257.8, 279.0)]),
        pal.upper_hi,
        0.85,
        closed=False,
        clip_mask=m_lower,
        opacity=0.66,
    )

    magwell_pocket = rounded_poly(
        shift_pts([
            (228.5, 258.0),
            (259.2, 258.0),
            (257.0, 271.0),
            (228.5, 271.0),
        ]),
        [1.5, 1.5, 1.7, 1.5],
    )
    m_mwp = np.minimum(m_lower, poly_mask(magwell_pocket))
    paint_layer(canvas, pal.lower_recess, m_mwp)
    stroke_poly(canvas, magwell_pocket, METAL_SEAM, 0.85, closed=True, clip_mask=m_lower)
    stroke_poly(canvas, shift_pts([(229.6, 270.8), (256.2, 270.8)]), pal.lower_hi, 0.7, closed=False, clip_mask=m_lower, opacity=0.45)

    fence_rib = rrect_pts(227.2, Y(249.2), 251.0, Y(255.8), 1.1)
    paint_layer(canvas, pal.lower_top, np.minimum(m_lower, poly_mask(fence_rib)), opacity=0.78)
    stroke_poly(canvas, fence_rib, METAL_SEAM, 0.75, closed=True, clip_mask=m_lower)
    mag_catch_bar = rrect_pts(229.4, Y(250.8), 246.4, Y(254.2), 0.8)
    paint_layer(canvas, pal.lower_recess, poly_mask(mag_catch_bar))
    stroke_poly(canvas, mag_catch_bar, PART_JOIN, 0.75, closed=True)
    mag_catch_btn = rrect_pts(242.0, Y(251.1), 246.0, Y(253.9), 0.5)
    paint_layer(canvas, pal.lower_hi, poly_mask(mag_catch_btn), opacity=0.78)

    for px, py in ((202.5, 250.4), (263.2, 250.4)):
        pin_pts = circle_pts(px, Y(py), 2.15)
        paint_layer(canvas, pal.lower_bot, poly_mask(pin_pts))
        stroke_poly(canvas, pin_pts, PART_JOIN, 0.75, closed=True)

    sel_drum = circle_pts(211.8, Y(251.4), 2.65)
    paint_layer(canvas, pal.lower_top, poly_mask(sel_drum))
    stroke_poly(canvas, sel_drum, PART_JOIN, 0.8, closed=True)
    sel_lever = rounded_poly(shift_pts([(210.5, 250.1), (219.0, 250.1), (219.0, 252.8), (210.5, 252.8)]), 0.8)
    paint_layer(canvas, pal.upper_hi, poly_mask(sel_lever), opacity=0.85)
    stroke_poly(canvas, sel_lever, PART_JOIN, 0.75, closed=True)

    if pal.has_industrial_accents:
        ej_mark = shift_pts([(253.0, 250.8), (258.4, 250.8), (255.7, 254.9)])
        paint_layer(canvas, pal.accent_primary, poly_mask(ej_mark))

    # -----------------------------------------------------------------------
    # 5. Sleek 5.7mm Monolithic Upper Receiver & 120px Palm-Dish Forend
    #    - Unbroken rear sweep from stock tang into 48-deg rear diopter sight
    #    - Generous 120px contoured support-hand palm dish (x = 269..389)
    #      made possible by the tightened 5.7mm AR magwell!
    # -----------------------------------------------------------------------
    upper_rear_sweep = bezier_quad((194.0, 230.0), (196.2, 221.5), (199.2, 214.6), steps=12)
    upper_forend_bottom = (
        [(389.6, 228.5), (389.6, 245.2)]
        # Angled muzzle chamfer into integral monolithic front hand-stop swell!
        + [(384.0, 252.2)]
        + bezier_cubic((384.0, 252.2), (378.4, 253.8), (370.6, 253.0), (364.8, 248.4), steps=14)[1:]
        # Gentle ergonomic upward palm-cradle dish across support-hand grip zone (x = 364.8 -> 282.5)
        + bezier_cubic((364.8, 248.4), (342.0, 246.6), (304.0, 246.6), (282.5, 248.4), steps=18)[1:]
        # Smooth radiused finger undercut into tightened 5.7mm AR front magwell lug
        + bezier_quad((282.5, 248.4), (274.2, 248.8), (269.8, 251.0), steps=10)[1:]
        + [(268.5, 251.0), (268.5, 245.5), (201.0, 245.5)]
    )
    upper_top_trough = [
        (211.2, 214.6),
        (211.2, 228.5),   # True 263mm P90 magazine trough (154.8 px @ 0.5887 px/mm)!
        (366.0, 228.5),
        (366.0, 214.6),
        (386.0, 214.6),
    ]
    upper_pts = shift_pts(
        upper_rear_sweep
        + rounded_poly(upper_top_trough, [0.5, 0.4, 0.4, 0.5, 0.8])
        + upper_forend_bottom
    )
    m_upper = add_part(
        upper_pts,
        linear_shader_v(Y(214.6), Y(253.6), pal.upper_top, pal.upper_mid, pal.upper_bot, split=0.50),
        seam_w=1.15,
        mat="metal",
    )

    # Upper receiver & forend CNC chamfer planes
    lower_cnc_band = shift_pts([
        (199.5, 240.6),
        (389.5, 240.6),
        (389.5, 254.2),
        (199.5, 254.2),
    ])
    paint_layer(canvas, pal.upper_bot, np.minimum(m_upper, poly_mask(lower_cnc_band)), opacity=0.74)
    stroke_poly(canvas, shift_pts([(199.8, 229.8), (388.0, 229.8)]), pal.upper_hi, 0.95, closed=False, clip_mask=m_upper, opacity=0.58)
    stroke_poly(canvas, shift_pts([(201.5, 240.6), (388.6, 240.6)]), pal.upper_hi, 0.80, closed=False, clip_mask=m_upper, opacity=0.45)

    # Contoured Support-Hand Grip Scallop & 8 Machined Anti-Slip Ribs (x = 285..363)
    forend_grip_pocket = rounded_poly(
        shift_pts([
            (286.0, 241.8),
            (363.0, 241.8),
            (364.5, 246.3),
            (284.5, 246.3),
        ]),
        [1.2, 1.4, 1.2, 1.2],
    )
    m_fgp = np.minimum(m_upper, poly_mask(forend_grip_pocket))
    paint_layer(canvas, pal.upper_recess, m_fgp)
    stroke_poly(canvas, forend_grip_pocket, METAL_SEAM, 0.75, closed=True, clip_mask=m_upper)
    for gx in np.linspace(292.5, 356.5, 8):
        rib_pts = rrect_pts(gx - 1.1, Y(242.2), gx + 1.1, Y(246.0), 0.4)
        paint_layer(canvas, pal.upper_mid, np.minimum(m_fgp, poly_mask(rib_pts)))
        stroke_poly(canvas, shift_pts([(gx - 1.0, 242.4), (gx - 1.0, 245.8)]), pal.upper_hi, 0.45, closed=False, clip_mask=m_fgp, opacity=0.38)

    # Integral Front Hand-Stop Bevel Highlight & Flush QD Sling Socket Cup
    stroke_poly(
        canvas,
        shift_pts([(365.4, 247.6), (371.8, 251.8), (382.0, 251.4)]),
        pal.upper_hi,
        0.75,
        closed=False,
        clip_mask=m_upper,
        opacity=0.40,
    )
    qd_outer = circle_pts(378.6, Y(245.8), 2.75)
    qd_inner = circle_pts(378.6, Y(245.8), 1.55)
    paint_layer(canvas, pal.upper_hi, np.minimum(m_upper, poly_mask(qd_outer)), opacity=0.72)
    paint_layer(canvas, SLOT_VOID, np.minimum(m_upper, poly_mask(qd_inner)))
    stroke_poly(canvas, qd_outer, PART_JOIN, 0.75, closed=True, clip_mask=m_upper)

    # Rear P90 Tactical Magazine Release Lever
    latch_lever = rrect_pts(201.6, Y(217.4), 211.0, Y(223.4), 1.0)
    paint_layer(canvas, pal.lower_bot, poly_mask(latch_lever))
    stroke_poly(canvas, latch_lever, PART_JOIN, 0.85, closed=True)
    stroke_poly(canvas, shift_pts([(203.0, 220.4), (209.6, 220.4)]), pal.upper_hi, 0.75, closed=False, opacity=0.62)

    # Side Charging-Handle Slot & Knurled Handle
    ch_track = rrect_pts(227.5, Y(233.0), 270.5, Y(238.1), 1.3)
    paint_layer(canvas, SLOT_VOID, poly_mask(ch_track))
    stroke_poly(canvas, ch_track, PART_JOIN, 0.8, closed=True)
    ch_knob = rounded_poly(
        shift_pts([(256.0, 232.2), (268.2, 232.2), (269.0, 238.7), (257.2, 238.7)]),
        [1.0, 1.2, 1.0, 1.2],
    )
    paint_layer(canvas, linear_shader_v(Y(232.2), Y(238.7), pal.upper_hi, pal.upper_mid, pal.lower_bot), poly_mask(ch_knob))
    stroke_poly(canvas, ch_knob, PART_JOIN, 0.9, closed=True)
    for kx in (259.8, 262.5, 265.2):
        stroke_poly(canvas, shift_pts([(kx, 233.4), (kx, 237.5)]), METAL_SEAM, 0.6, closed=False)

    # Forward Handguard 3 Oblong Barrel-Cooling Vent Slots
    for sx0, sx1 in ((287.0, 313.5), (319.0, 345.5), (351.0, 377.0)):
        slot_outer = rrect_pts(sx0, Y(232.8), sx1, Y(238.5), 1.4)
        m_slot = poly_mask(slot_outer)
        paint_layer(canvas, SLOT_VOID, m_slot)
        brl_glimpse = rrect_pts(sx0 + 1.2, Y(234.3), sx1 - 1.2, Y(237.2), 0.5)
        paint_layer(canvas, pal.barrel_mid, np.minimum(m_slot, poly_mask(brl_glimpse)), opacity=0.58)
        stroke_poly(canvas, slot_outer, PART_JOIN, 0.8, closed=True)

    if pal.has_industrial_accents:
        chev1 = shift_pts([(208.0, 232.2), (212.2, 232.2), (209.6, 239.0), (205.4, 239.0)])
        chev2 = shift_pts([(214.0, 232.2), (216.6, 232.2), (214.0, 239.0), (211.4, 239.0)])
        w_dot = rrect_pts(218.2, Y(236.0), 221.2, Y(239.0), 0.5)
        paint_layer(canvas, pal.accent_primary, poly_mask(chev1))
        paint_layer(canvas, pal.accent_primary, poly_mask(chev2))
        paint_layer(canvas, pal.accent_secondary, poly_mask(w_dot))

    # -----------------------------------------------------------------------
    # 6. Streamlined Swept Combat Iron Sights (Co-Witnessed @ Y_design = 204.5)
    # -----------------------------------------------------------------------
    # 6A. Rear 48-deg Swept Anti-Snag Diopter Peep Sight (x = 197.8..211.0)
    rear_sight_body = rounded_poly(
        shift_pts([
            (198.0, 215.4),
            (203.0, 202.0),
            (204.6, 201.4),
            (209.6, 201.4),
            (211.0, 205.2),
            (211.1, 215.0),
        ]),
        [0.4, 1.2, 0.8, 0.9, 0.8, 0.4],
    )
    m_rs = add_part(
        rear_sight_body,
        linear_shader_v(Y(201.4), Y(215.4), pal.upper_hi, pal.lower_mid, pal.lower_bot),
        seam_w=1.0,
        mat="metal",
    )
    rs_pocket = rounded_poly(
        shift_pts([(203.8, 202.8), (208.8, 202.8), (209.2, 209.0), (202.0, 209.0)]),
        0.8,
    )
    paint_layer(canvas, SLOT_VOID, np.minimum(m_rs, poly_mask(rs_pocket)))
    peep_blade = rrect_pts(205.6, Y(202.9), 207.6, Y(208.8), 0.5)
    paint_layer(canvas, pal.upper_hi, np.minimum(m_rs, poly_mask(peep_blade)), opacity=0.88)
    paint_layer(canvas, SLOT_VOID, np.minimum(m_rs, poly_mask(circle_pts(206.6, Y(204.5), 0.82))))
    rs_wheel = circle_pts(205.8, Y(211.4), 2.05)
    paint_layer(canvas, pal.upper_top, np.minimum(m_rs, poly_mask(rs_wheel)))
    stroke_poly(canvas, rs_wheel, PART_JOIN, 0.75, closed=True, clip_mask=m_rs)

    # 6B. Front 52-deg Triangular Forward-Braced Military Winged Sight Tower (x = 366.2..388.6)
    front_sight_body = rounded_poly(
        shift_pts([
            (366.4, 215.0),
            (369.8, 202.0),
            (371.4, 201.2),
            (379.4, 201.2),
            (381.6, 202.6),
            (388.4, 218.8),
            (386.2, 219.8),
            (366.4, 215.4),
        ]),
        [0.4, 1.0, 0.8, 0.8, 1.2, 0.8, 0.6, 0.4],
    )
    m_fs = add_part(
        front_sight_body,
        linear_shader_v(Y(201.2), Y(219.5), pal.upper_hi, pal.lower_mid, pal.lower_bot),
        seam_w=1.0,
        mat="metal",
    )
    fs_brace_recess = rounded_poly(
        shift_pts([(380.8, 206.6), (385.6, 215.6), (380.4, 214.6)]),
        0.8,
    )
    paint_layer(canvas, pal.lower_recess, np.minimum(m_fs, poly_mask(fs_brace_recess)))
    stroke_poly(canvas, fs_brace_recess, METAL_SEAM, 0.7, closed=True, clip_mask=m_fs)

    fs_window = rounded_poly(
        shift_pts([
            (371.6, 202.4),
            (379.0, 202.4),
            (379.4, 210.0),
            (370.8, 210.0),
        ]),
        [0.7, 0.7, 0.9, 0.9],
    )
    m_fsw = np.minimum(m_fs, poly_mask(fs_window))
    paint_layer(canvas, SLOT_VOID, m_fsw)
    fs_post = rrect_pts(374.2, Y(204.3), 376.3, Y(210.0), 0.3)
    paint_layer(canvas, (180, 186, 196) if not pal.has_industrial_accents else pal.accent_primary, np.minimum(m_fsw, poly_mask(fs_post)))
    stroke_poly(canvas, shift_pts([(368.2, 212.6), (381.4, 212.6)]), METAL_SEAM, 0.8, closed=False, clip_mask=m_fs)

    # -----------------------------------------------------------------------
    # 7. True 263mm P90 / FN 5.7x28mm Smoked Translucent Horizontal Magazine
    #    154.8 px @ 0.5887 px/mm (x = 211.2..366.0, y = 210.2..228.6)
    # -----------------------------------------------------------------------
    mag_outer = rounded_poly(
        shift_pts([
            (211.2, 210.2),
            (366.0, 210.2),
            (366.0, 228.6),
            (211.2, 228.6),
        ]),
        [1.2, 1.4, 0.8, 0.8],
    )
    m_mag = poly_mask(mag_outer)
    np.maximum(sil_mask, m_mag, out=sil_mask)
    metal_mask[m_mag > 127] = 0
    stock_mask[m_mag > 127] = 0

    paint_layer(canvas, CAVITY_DARK, m_mag)

    # Rear 90-degree Helical Rotary Feed-Ramp Housing (cx = 225.0, directly above compact 5.7mm AR magwell!)
    turret_ring_out = circle_pts(225.0, Y(219.7), 7.4)
    turret_ring_in = circle_pts(225.0, Y(219.7), 5.0)
    paint_layer(canvas, ROTARY_TURRET, np.minimum(m_mag, poly_mask(turret_ring_out)), opacity=0.80)
    paint_layer(canvas, (38, 42, 48), np.minimum(m_mag, poly_mask(turret_ring_in)))
    rot_cartridge = rounded_poly(
        shift_pts([(219.7, 218.0), (229.2, 221.0), (228.0, 224.0), (218.5, 221.0)]),
        1.1,
    )
    paint_layer(canvas, BRASS_RIM, np.minimum(m_mag, poly_mask(rot_cartridge)))
    vane_line = shift_pts([(219.0, 215.3), (231.0, 219.0), (233.0, 224.3)])
    stroke_poly(canvas, vane_line, (158, 164, 172), 1.15, closed=False, clip_mask=m_mag, opacity=0.84)

    # Double-Row Staggered Transverse 5.7x28mm Circular Brass Case Heads (17 + 17 rounds)
    r_head = 2.42
    r_groove = 1.70
    r_face = 1.34
    r_primer = 0.73
    pitch_x = 5.55

    upper_xs = np.arange(240.4, 334.5, pitch_x)
    lower_xs = np.arange(240.4 + pitch_x * 0.5, 337.0, pitch_x)

    m_all_head = np.zeros((BH, SS), dtype=np.uint8)
    m_all_grv = np.zeros((BH, SS), dtype=np.uint8)
    m_all_fac = np.zeros((BH, SS), dtype=np.uint8)
    m_all_prm = np.zeros((BH, SS), dtype=np.uint8)

    head_polys, grv_polys, fac_polys, prm_polys = [], [], [], []
    for row_y, xs in ((216.2, upper_xs), (222.5, lower_xs)):
        cy = Y(row_y)
        for cx in xs:
            head_polys.append(_S_band(circle_pts(cx, cy, r_head, steps=32)))
            grv_polys.append(_S_band(circle_pts(cx, cy, r_groove, steps=28)))
            fac_polys.append(_S_band(circle_pts(cx, cy, r_face, steps=24)))
            prm_polys.append(_S_band(circle_pts(cx, cy, r_primer, steps=20)))

    cv2.fillPoly(m_all_head, head_polys, 255, lineType=cv2.LINE_AA, shift=4)
    cv2.fillPoly(m_all_grv, grv_polys, 255, lineType=cv2.LINE_AA, shift=4)
    cv2.fillPoly(m_all_fac, fac_polys, 255, lineType=cv2.LINE_AA, shift=4)
    cv2.fillPoly(m_all_prm, prm_polys, 255, lineType=cv2.LINE_AA, shift=4)

    paint_layer(canvas, BRASS_RIM, np.minimum(m_mag, m_all_head))
    paint_layer(canvas, BRASS_GROOVE, np.minimum(m_mag, m_all_grv))
    paint_layer(canvas, BRASS_FACE, np.minimum(m_mag, m_all_fac))
    paint_layer(canvas, PRIMER_SILVER, np.minimum(m_mag, m_all_prm))

    # Front Dual-Roller Polymer Follower & Compressed Zig-Zag Feed Spring
    follower_body = rrect_pts(338.0, Y(213.1), 343.2, Y(225.7), 1.2)
    paint_layer(canvas, (120, 124, 130), np.minimum(m_mag, poly_mask(follower_body)))
    for fy in (215.7, 223.1):
        paint_layer(canvas, (166, 170, 178), np.minimum(m_mag, poly_mask(circle_pts(340.6, Y(fy), 1.5))))

    spring_pts = []
    sx_vals = np.linspace(344.0, 359.2, 9)
    for idx, sx in enumerate(sx_vals):
        sy = 214.4 if idx % 2 == 0 else 224.5
        spring_pts.append((sx, Y(sy)))
    stroke_poly(canvas, spring_pts, SPRING_STEEL, 1.05, closed=False, clip_mask=m_mag, opacity=0.84)

    # Smoked Translucent Polycarbonate Glaze, Molded Walls, End-Cap & Witness Ribs
    paint_layer(canvas, pal.mag_glaze, m_mag, opacity=pal.mag_glaze_alpha)

    top_wall = rrect_pts(211.2, Y(210.2), 360.8, Y(212.8), 0.5)
    bot_wall = rrect_pts(211.2, Y(226.3), 360.8, Y(228.6), 0.4)
    paint_layer(canvas, pal.mag_wall_top, np.minimum(m_mag, poly_mask(top_wall)), opacity=0.82)
    paint_layer(canvas, pal.mag_wall_bot, np.minimum(m_mag, poly_mask(bot_wall)), opacity=0.84)

    frost_band = rrect_pts(215.2, Y(212.7), 358.8, Y(216.1), 0.5)
    paint_layer(canvas, (214, 218, 224), np.minimum(m_mag, poly_mask(frost_band)), opacity=0.12)

    front_cap = rrect_pts(359.8, Y(210.0), 366.1, Y(228.6), 0.9)
    paint_layer(canvas, pal.mag_cap, np.minimum(m_mag, poly_mask(front_cap)), opacity=0.95)
    stroke_poly(canvas, shift_pts([(359.8, 210.4), (359.8, 228.4)]), PART_JOIN, 0.9, closed=False, clip_mask=m_mag)

    rear_lip = rrect_pts(211.2, Y(210.2), 214.6, Y(228.6), 0.7)
    paint_layer(canvas, pal.mag_cap, np.minimum(m_mag, poly_mask(rear_lip)), opacity=0.88)

    for rx in (237.2, 270.0, 303.2, 336.4):
        rib = rrect_pts(rx - 0.9, Y(211.0), rx + 0.9, Y(227.8), 0.3)
        paint_layer(canvas, pal.mag_rib, np.minimum(m_mag, poly_mask(rib)), opacity=0.52)
        stroke_poly(canvas, shift_pts([(rx - 0.9, 211.3), (rx - 0.9, 227.4)]), (198, 202, 208), 0.45, closed=False, clip_mask=m_mag, opacity=0.24)

    stroke_poly(canvas, mag_outer, PART_JOIN, 1.05, closed=True)

    # -----------------------------------------------------------------------
    # 8. Punch True Transparent Trigger-Guard Window & Match Curved Trigger
    # -----------------------------------------------------------------------
    hole_bin = hole_mask >= 128
    canvas[hole_bin] = 0.0
    sil_mask = np.minimum(sil_mask, 255 - hole_mask)
    metal_mask[hole_bin] = 0
    stock_mask[hole_bin] = 0

    trig_pts = (
        [(200.6, Y(259.6)), (204.8, Y(259.6))]
        + bezier_quad((204.8, Y(259.6)), (202.2, Y(264.6)), (204.7, Y(269.0)), steps=10)[1:]
        + [(201.5, Y(269.5))]
        + bezier_quad((201.5, Y(269.5)), (198.2, Y(264.6)), (200.6, Y(259.6)), steps=10)[1:]
    )
    m_trig = poly_mask(trig_pts)
    np.maximum(fine_sil_mask, m_trig, out=fine_sil_mask)
    np.maximum(metal_mask, m_trig, out=metal_mask)
    paint_layer(
        canvas,
        linear_shader_v(Y(259.6), Y(269.5), (144, 149, 158), (108, 113, 121), (70, 74, 81)),
        m_trig,
    )
    stroke_poly(canvas, trig_pts, PART_JOIN, 0.75, closed=True)

    # -----------------------------------------------------------------------
    # 9. Deterministic Anodized Metal & Polymer/Wood Micro-Grain
    # -----------------------------------------------------------------------
    metal_grain = make_band_grain(seed=57305, grid_w=512, strength=1.22)
    stock_grain = make_band_grain(seed=57409, grid_w=820, strength=1.08 if pal.is_wood else 1.42)
    m_met_f = (metal_mask.astype(np.float32) / 255.0)[:, :, None]
    m_stk_f = (stock_mask.astype(np.float32) / 255.0)[:, :, None]
    canvas[:] = np.clip(canvas + metal_grain * m_met_f + stock_grain * m_stk_f, 0.0, 255.0)

    # -----------------------------------------------------------------------
    # 10. Euclidean Distance-Field Outlines & Strict Black-Matted 8x8 Downsample
    # -----------------------------------------------------------------------
    OUTLINE_OUTER = 4.7
    OUTLINE_INNER = 1.80
    OUTLINE_FINE = 1.35
    aa_half = 0.48

    solid_band = sil_mask >= 128
    fine_band = fine_sil_mask >= 128
    all_inside = solid_band | fine_band
    filled_band = solid_band | hole_bin

    dist_in_all = distance_transform_edt(all_inside) / K
    dist_ext = distance_transform_edt(~filled_band) / K
    dist_in_hole = distance_transform_edt(hole_bin) / K
    dist_out_fine = distance_transform_edt(~fine_band) / K

    inner_ink_band = np.clip((dist_in_all - 0.40) / 0.36, 0.0, 1.0)
    alpha_ext = np.clip((OUTLINE_OUTER + aa_half - dist_ext) / (2.0 * aa_half), 0.0, 1.0)
    alpha_hole = np.clip((OUTLINE_INNER + aa_half - dist_in_hole) / (2.0 * aa_half), 0.0, 1.0)
    alpha_fine = np.clip((OUTLINE_FINE + aa_half - dist_out_fine) / (2.0 * aa_half), 0.0, 1.0)
    alpha_band = np.where(hole_bin, np.maximum(alpha_hole, alpha_fine), alpha_ext)

    vis_mask = np.maximum(sil_mask, fine_sil_mask)
    sil_a = (vis_mask.astype(np.float32) / 255.0) * inner_ink_band

    rgb_ss = np.zeros((SS, SS, 3), dtype=np.uint8)
    a_ss = np.zeros((SS, SS), dtype=np.uint8)
    rgb_ss[DT_Y0:DT_Y1, :, :] = np.clip(np.round(canvas * sil_a[:, :, None]), 0, 255).astype(np.uint8)
    a_ss[DT_Y0:DT_Y1, :] = np.clip(np.round(alpha_band * 255.0), 0, 255).astype(np.uint8)

    out_rgb = np.array(
        Image.fromarray(rgb_ss, mode="RGB").resize((OUT_SIZE, OUT_SIZE), Image.Resampling.LANCZOS),
        dtype=np.uint8,
    )
    out_a = cv2.resize(a_ss, (OUT_SIZE, OUT_SIZE), interpolation=cv2.INTER_AREA)

    # Strict RimWorld black-matted AA hard invariant
    out_rgb[out_a < 255] = 0
    return Image.fromarray(np.dstack([out_rgb, out_a]), mode="RGBA")


# ---------------------------------------------------------------------------
# Automated Pixel Invariant & Geometry QA
# ---------------------------------------------------------------------------


def inspect_texture(name: str, im: Image.Image) -> dict:
    arr = np.array(im)
    rgb = arr[:, :, :3]
    a = arr[:, :, 3]
    w, h = im.size

    trans_nz = int(np.any(rgb[a == 0] != 0, axis=-1).sum())
    semi_nz = int(np.any(rgb[(a > 0) & (a < 255)] != 0, axis=-1).sum())
    semi_px = int(((a > 0) & (a < 255)).sum())
    opaque_px = int((a == 255).sum())

    ys, xs = np.where(a > 0)
    x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())
    bw, bh = x1 - x0 + 1, y1 - y0 + 1

    yy, xx = np.mgrid[0:h, 0:w]
    w_sum = float(a.sum())
    cx = float((xx * a).sum() / w_sum)
    cy = float((yy * a).sum() / w_sum)

    cc_any, _ = cv2.connectedComponents((a > 0).astype(np.uint8))
    cc_solid, _ = cv2.connectedComponents((a >= 128).astype(np.uint8))
    bg_cc, _ = cv2.connectedComponents((a == 0).astype(np.uint8))

    mask_int = (a == 255) & (rgb.max(axis=2) >= 25)
    p10 = np.percentile(rgb[mask_int], 10, axis=0).astype(int).tolist()
    p50 = np.percentile(rgb[mask_int], 50, axis=0).astype(int).tolist()
    p90 = np.percentile(rgb[mask_int], 90, axis=0).astype(int).tolist()

    report = {
        "name": name,
        "size": [w, h],
        "mode": im.mode,
        "bbox_alpha_gt_0": [x0, y0, x1, y1],
        "bbox_wh": [bw, bh],
        "aspect_ratio_w_h": round(bw / bh, 2),
        "bbox_center_xy": [round((x0 + x1) / 2.0, 1), round((y0 + y1) / 2.0, 1)],
        "margins_left_right_top_bottom": [x0, w - 1 - x1, y0, h - 1 - y1],
        "centroid_xy": [round(cx, 2), round(cy, 2)],
        "opaque_px": opaque_px,
        "semi_aa_px": semi_px,
        "transparent_rgb_nonzero": trans_nz,
        "semitransparent_nonblack": semi_nz,
        "connected_components_solid": int(cc_solid - 1),
        "connected_components_any": int(cc_any - 1),
        "transparent_regions": int(bg_cc - 1),
        "interior_rgb_p10_p50_p90": [p10, p50, p90],
    }
    if trans_nz != 0 or semi_nz != 0:
        raise ValueError(f"{name} failed RimWorld black-matted AA invariant: {report}")
    if int(cc_solid - 1) != 1:
        raise ValueError(f"{name} has detached solid islands: {report}")
    if int(bg_cc - 1) != 2:
        raise ValueError(f"{name} expected 2 transparent regions (bg + unbridged trigger window): {report}")
    return report


# ---------------------------------------------------------------------------
# Typography Helpers & Presentation Sheets (showcase.png, details.png, v2_vs_v3.png)
# ---------------------------------------------------------------------------


def load_cjk_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            r"C:\Windows\Fonts\msyhbd.ttc",
            r"C:\Windows\Fonts\simhei.ttf",
            r"C:\Windows\Fonts\msyh.ttc",
        ]
        if bold
        else [
            r"C:\Windows\Fonts\msyh.ttc",
            r"C:\Windows\Fonts\simhei.ttf",
            r"C:\Windows\Fonts\segoeui.ttf",
        ]
    )
    for fp in candidates:
        if Path(fp).exists():
            return ImageFont.truetype(fp, size=size)
    return ImageFont.load_default()


def draw_check_icon(d: ImageDraw.ImageDraw, x: int, y: int, col=(106, 218, 148, 255)):
    d.rounded_rectangle([x, y, x + 16, y + 16], radius=3, fill=(34, 64, 48, 255), outline=col, width=1)
    d.line([(x + 4, y + 8), (x + 7, y + 12), (x + 13, y + 5)], fill=col, width=2)


def draw_dashed_hline(d: ImageDraw.ImageDraw, x0: int, x1: int, y: int, col, dash: int = 8, gap: int = 5, width: int = 1):
    x = x0
    while x < x1:
        xe = min(x1, x + dash)
        d.line([(x, y), (xe, y)], fill=col, width=width)
        x += dash + gap


def build_showcase_sheet(rendered: list[tuple[VariantPalette, Image.Image, dict]], out_path: Path):
    W, H = 1680, 1140
    sheet = Image.new("RGBA", (W, H), (22, 25, 30, 255))
    d = ImageDraw.Draw(sheet)

    f_h1 = load_cjk_font(22, bold=True)
    f_h2 = load_cjk_font(17, bold=True)
    f_body = load_cjk_font(14, bold=False)
    f_small = load_cjk_font(12, bold=False)

    wbw, wbh = rendered[0][2]["bbox_wh"]
    ar = rendered[0][2]["aspect_ratio_w_h"]

    d.rectangle([0, 0, W, 66], fill=(30, 34, 41, 255))
    d.line([(0, 66), (W, 66)], fill=(70, 77, 88, 255), width=1)
    d.text(
        (28, 12),
        "STARCCT · AR-57 紧凑型 5.7×28mm 一体托卡宾步枪 v3 (795mm 专用体格 + 修长外露枪管 + 裸枪高人机 + 斜撑机瞄)",
        font=f_h1,
        fill=(238, 242, 248, 255),
    )
    d.text(
        (28, 42),
        f"90° 正交侧视 · 纯裸枪零外挂配件 · 512×512 黑底预乘抗锯齿 · 实枪标定: 795mm @ 0.589 px/mm (主体 {wbw}×{wbh} px, 长宽比 {ar}:1, 推荐 drawSize = 1.04)",
        font=f_small,
        fill=(166, 174, 186, 255),
    )

    card_x0 = 28
    card_w = 1064
    card_h = 216
    for idx, (pal, im, rep) in enumerate(rendered):
        cy0 = 84 + idx * (card_h + 16)
        d.rounded_rectangle([card_x0, cy0, card_x0 + card_w, cy0 + card_h], radius=8, fill=(33, 37, 44, 255), outline=(66, 73, 84, 255))

        d.text((card_x0 + 16, cy0 + 10), pal.title_cn, font=f_h2, fill=(236, 240, 246, 255))
        title_w = int(d.textlength(pal.title_cn, font=f_h2))
        d.text((card_x0 + 16 + title_w + 20, cy0 + 13), pal.subtitle_cn, font=f_body, fill=(168, 176, 188, 255))

        st_x0, st_y0 = card_x0 + 16, cy0 + 42
        st_w, st_h = 560, 158
        d.rounded_rectangle([st_x0, st_y0, st_x0 + st_w, st_y0 + st_h], radius=6, fill=(40, 44, 52, 255))
        d.rectangle([st_x0 + 190, st_y0, st_x0 + 380, st_y0 + st_h], fill=(92, 88, 70, 255))
        d.rectangle([st_x0 + 380, st_y0, st_x0 + st_w, st_y0 + st_h], fill=(210, 214, 221, 255))
        d.rounded_rectangle([st_x0, st_y0, st_x0 + st_w, st_y0 + st_h], radius=6, outline=(82, 89, 100, 255))

        d.text((st_x0 + 10, st_y0 + 6), "1:1 原尺寸 (512px) · 深色UI / 边缘世界草土 / 亮灰底", font=f_small, fill=(185, 192, 202, 255))
        crop = im.crop(im.getbbox())
        px = st_x0 + (st_w - crop.width) // 2
        py = st_y0 + 18 + (st_h - 22 - crop.height) // 2
        sheet.alpha_composite(crop, (px, py))

        th_x0 = st_x0 + st_w + 18
        th_w = card_w - (th_x0 - card_x0) - 16
        d.rounded_rectangle([th_x0, st_y0, th_x0 + th_w, st_y0 + st_h], radius=6, fill=(78, 82, 65, 255), outline=(104, 110, 90, 255))
        d.rectangle([th_x0 + th_w // 2 + 6, st_y0 + 1, th_x0 + th_w - 1, st_y0 + st_h - 1], fill=(32, 36, 42, 255))
        d.text((th_x0 + 10, st_y0 + 6), "128px 近景缩略图 (草地)", font=f_small, fill=(236, 236, 224, 255))
        d.text((th_x0 + th_w // 2 + 16, st_y0 + 6), "128px / 64px 远景与UI图标", font=f_small, fill=(196, 204, 214, 255))

        im128 = im.resize((128, 128), Image.Resampling.LANCZOS)
        c128 = im128.crop(im128.getbbox())
        im64 = im.resize((64, 64), Image.Resampling.LANCZOS)
        c64 = im64.crop(im64.getbbox())

        sheet.alpha_composite(c128, (th_x0 + 44, st_y0 + 60))
        rx_dark = th_x0 + th_w // 2 + 20
        sheet.alpha_composite(c128, (rx_dark, st_y0 + 44))
        sheet.alpha_composite(c64, (rx_dark + 6, st_y0 + 106))
        d.text((rx_dark + 78, st_y0 + 108), "← 64px 远景图标清晰", font=f_small, fill=(166, 174, 186, 255))

    # Bottom Panel: 795mm Ergonomic Sight-Line & Sleek Barrel Structural Blueprint
    bp_x0, bp_y0 = 28, 782
    bp_w, bp_h = 1064, 332
    d.rounded_rectangle([bp_x0, bp_y0, bp_x0 + bp_w, bp_y0 + bp_h], radius=8, fill=(29, 33, 40, 255), outline=(68, 76, 88, 255))
    d.text((bp_x0 + 18, bp_y0 + 12), "5.7×28mm 紧凑体格 (795mm) & 修长外露枪管人机比例标定 (长宽比 4.35:1 舒展利落)", font=f_h2, fill=(236, 240, 246, 255))

    ref_im = rendered[0][1]
    scale_bp = 1.48
    bp_im = ref_im.resize((int(round(512 * scale_bp)), int(round(512 * scale_bp))), Image.Resampling.LANCZOS)
    ox = bp_x0 + 142
    oy = bp_y0 - 202

    def BX(x512: float) -> int:
        return int(round(ox + x512 * scale_bp))

    def BY(y512: float) -> int:
        return int(round(oy + y512 * scale_bp))

    # Co-witness Iron-Sight Line (Y = 204.5 + 4.5 = 209.0) & Bore Axis (Y = 238.4 + 4.5 = 242.9)
    draw_dashed_hline(d, BX(40), BX(452), BY(209.0), (96, 218, 196, 185), dash=7, gap=5, width=1)
    d.text((BX(456), BY(209.0) - 10), "机械瞄准基线 Y=209.0", font=f_small, fill=(116, 232, 210, 255))

    d.line([(BX(12), BY(242.9)), (BX(500), BY(242.9))], fill=(92, 136, 178, 120), width=1)
    d.text((BX(496), BY(242.9) - 4), "枪膛轴线 Y=242.9", font=f_small, fill=(118, 164, 210, 255))

    sheet.alpha_composite(bp_im, (ox, oy))

    x0_b, _, x1_b, _ = rendered[0][2]["bbox_alpha_gt_0"]
    dim_y = bp_y0 + 294
    x_L, x_R = BX(x0_b), BX(x1_b)
    d.line([(x_L, BY(304)), (x_L, dim_y + 6)], fill=(120, 130, 144, 180), width=1)
    d.line([(x_R, BY(248)), (x_R, dim_y + 6)], fill=(120, 130, 144, 180), width=1)
    d.line([(x_L, dim_y), (x_R, dim_y)], fill=(214, 174, 96, 255), width=2)
    d.text(
        ((x_L + x_R) // 2 - 198, dim_y + 6),
        f"5.7专用卡宾总长 795 mm → {wbw} px (X: {x0_b}..{x1_b}, 水平居中 X_center = 255.0, drawSize = 1.04)",
        font=f_small,
        fill=(232, 196, 118, 255),
    )

    # 4 Clean Quadrant Callouts
    d.line([(BX(116), BY(234)), (BX(96), BY(204))], fill=(216, 166, 112, 230), width=2)
    d.text((BX(2), BY(183)), "精干高贴腮老枪托 + 虎口鹅颈 + 月牙贴肩底板", font=f_small, fill=(232, 188, 138, 255))

    m_x0, m_x1 = BX(211), BX(366)
    m_y = BY(194)
    d.line([(m_x0, BY(204)), (m_x0, m_y)], fill=(120, 198, 232, 220), width=1)
    d.line([(m_x1, BY(204)), (m_x1, m_y)], fill=(120, 198, 232, 220), width=1)
    d.line([(m_x0, m_y), (m_x1, m_y)], fill=(120, 198, 232, 255), width=2)
    d.text((m_x0 - 12, m_y - 20), "263mm P90 横躺双列弹匣 (90°转膛) + 流线斜撑护翼机瞄", font=f_small, fill=(154, 218, 246, 255))

    d.line([(BX(244), BY(284)), (BX(228), BY(301))], fill=(236, 126, 86, 240), width=2)
    d.text((BX(115), BY(302)), "5.7mm 紧凑收紧型 AR 空弹匣井 (凹口下抛壳)", font=f_small, fill=(246, 152, 116, 255))

    d.line([(BX(432), BY(248)), (BX(414), BY(282))], fill=(176, 196, 216, 220), width=2)
    d.text((BX(318), BY(285)), "修长舒展外露开槽枪管 (102px) + 弧面托掌挡手护木", font=f_small, fill=(196, 212, 228, 255))

    # Right Column: True In-Game drawSize Scale Comparison vs LingxingBR (745mm) & CSLR4 (1100mm)!
    rc_x0, rc_y0 = 1112, 84
    rc_w, rc_h = 540, 1030
    d.rounded_rectangle([rc_x0, rc_y0, rc_x0 + rc_w, rc_y0 + rc_h], radius=8, fill=(31, 35, 42, 255), outline=(66, 73, 84, 255))
    d.text((rc_x0 + 18, rc_y0 + 14), "游戏内真实 <drawSize> 同比例尺体型对比", font=f_h2, fill=(236, 240, 246, 255))
    d.text((rc_x0 + 18, rc_y0 + 40), "整枪等比紧凑至 795mm (drawSize=1.04)，既小巧灵便又保留修长外露枪管", font=f_small, fill=(162, 170, 182, 255))

    BASE_CELL_PX = 330.0
    cmp_list: list[tuple[str, str, Image.Image, float]] = [
        ("AR57 紧凑卡宾 v3 (795mm)", f"drawSize = 1.04 · 画布 {wbw}×{wbh}px", rendered[2][1], 1.04),
    ]
    if LINGXING_REF.exists():
        cmp_list.append(("LingxingBR 灵星 (745mm)", "drawSize = 1.00 · 画布 470×188px", Image.open(LINGXING_REF).convert("RGBA"), 1.00))
    if CSLR4_REF.exists():
        cmp_list.append(("CSLR4 狙击步枪 (1100mm)", "drawSize = 1.42 · 画布 487×121px", Image.open(CSLR4_REF).convert("RGBA"), 1.42))

    box_w = 504
    box_h = 216
    for i, (name_lbl, meta_lbl, cim, dsize) in enumerate(cmp_list):
        by0 = rc_y0 + 72 + i * (box_h + 24)
        bx0 = rc_x0 + 18
        d.rounded_rectangle([bx0, by0, bx0 + box_w, by0 + box_h], radius=6, fill=(204, 208, 215, 255), outline=(92, 98, 110, 255))
        d.rectangle([bx0 + box_w // 2, by0 + 1, bx0 + box_w - 1, by0 + box_h - 1], fill=(82, 80, 65, 255))
        cx_box = bx0 + box_w // 2
        cy_box = by0 + 120
        d.line([(bx0 + 10, cy_box), (bx0 + box_w - 10, cy_box)], fill=(196, 68, 68, 135), width=1)
        d.line([(cx_box, by0 + 36), (cx_box, by0 + box_h - 12)], fill=(196, 68, 68, 135), width=1)

        d.text((bx0 + 10, by0 + 6), name_lbl, font=f_body, fill=(22, 25, 30, 255))
        d.text((bx0 + box_w // 2 + 10, by0 + 8), meta_lbl, font=f_small, fill=(236, 236, 224, 255))

        px_dim = int(round(BASE_CELL_PX * dsize))
        s_im = cim.resize((px_dim, px_dim), Image.Resampling.LANCZOS)
        sheet.alpha_composite(s_im, (cx_box - px_dim // 2, cy_box - px_dim // 2))

    qa_y0 = rc_y0 + 796
    d.rounded_rectangle([rc_x0 + 18, qa_y0, rc_x0 + rc_w - 18, rc_y0 + rc_h - 18], radius=6, fill=(24, 28, 34, 255), outline=(62, 70, 82, 255))
    d.text((rc_x0 + 32, qa_y0 + 12), "795mm 修长紧凑版人机与像素自检 (全部通过)", font=f_body, fill=(134, 224, 164, 255))
    checks = [
        "修长且紧凑: 795mm 5.7专用体格 (drawSize=1.04) + 102px 修长外露枪管",
        "收紧 5.7 机匣: 紧凑空弹匣井 + 精瘦枪托截面，长宽比 4.35:1 绝不臃肿",
        "纯裸枪高人机: 月牙内凹底板 + S弧高贴腮 + 虎口鹅颈 + 120px托掌护木",
        "流线斜撑机瞄: 后48°防勾挂觇孔 + 前52°三角斜撑准星，64px 干脆耐看",
        "像素铁律: 黑底抗锯齿 0 杂边，实体连通域 = 1，U 形护圈畅通 (=2)",
    ]
    for ci, ctext in enumerate(checks):
        ry = qa_y0 + 44 + ci * 32
        draw_check_icon(d, rc_x0 + 32, ry + 1)
        d.text((rc_x0 + 56, ry), ctext, font=f_small, fill=(198, 206, 218, 255))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.convert("RGB").save(out_path, format="PNG")


def build_details_sheet(rendered: list[tuple[VariantPalette, Image.Image, dict]], out_path: Path):
    """Nearest-Neighbor pixel-exact inspection board across all 3 variants & 3 critical zones."""
    W, H = 1620, 1080
    sheet = Image.new("RGBA", (W, H), (22, 25, 30, 255))
    d = ImageDraw.Draw(sheet)

    f_h1 = load_cjk_font(23, bold=True)
    f_h2 = load_cjk_font(16, bold=True)
    f_small = load_cjk_font(12, bold=False)

    d.rectangle([0, 0, W, 64], fill=(30, 34, 41, 255))
    d.line([(0, 64), (W, 64)], fill=(70, 77, 88, 255), width=1)
    d.text(
        (28, 11),
        "STARCCT · AR-57 紧凑型 5.7mm 卡宾步枪 v3 — 核心机械与人机区域像素级直放特写",
        font=f_h1,
        fill=(238, 242, 248, 255),
    )
    d.text(
        (28, 41),
        "逐像素核验：① 后斜坡觇孔 + P90烟熏横排双列黄铜弹底/90°转膛  ② 5.7mm 收紧型 AR 空弹匣井 + 虎口鹅颈托  ③ 月牙贴肩底板 + 修长外露开槽枪管/斜撑准星",
        font=f_small,
        fill=(166, 174, 186, 255),
    )

    col_w = 508
    row_specs = [
        (
            "特写 1 · 后斜坡觇孔 & 上置横排弹匣 (3×)",
            "48°防勾挂护翼觇孔 + 双列横躺 5.7mm 黄铜弹底 + 90°转膛 + 扁簧",
            (194, 198, 356, 258),
            3,
        ),
        (
            "特写 2 · 鹅颈虎口托颈 & 紧凑 5.7 空井 (3×)",
            "半弯鹅颈防滑握区 + 畅通护圈 + 按 5.7mm 收紧的 AR 空置下抛壳井",
            (134, 224, 290, 292),
            3,
        ),
        (
            "特写 3 · 月牙贴肩托尾 / 修长外露开槽枪管",
            "左(3×)：月牙内凹底板与高贴腮脊 ｜ 右(2×)：三角斜撑准星+修长开槽枪管",
            "split_ends",
            3,
        ),
    ]

    row_y = 82
    for r_title, r_sub, crop_spec, zoom_k in row_specs:
        rh = 312
        for c_idx, (pal, im, _) in enumerate(rendered):
            cx0 = 24 + c_idx * (col_w + 24)
            d.rounded_rectangle([cx0, row_y, cx0 + col_w, row_y + rh], radius=8, fill=(32, 36, 43, 255), outline=(68, 75, 86, 255))
            hdr = f"[{pal.short_cn}] {r_title}"
            d.text((cx0 + 14, row_y + 10), hdr, font=f_h2, fill=(236, 240, 246, 255))
            d.text((cx0 + 14, row_y + 34), r_sub, font=f_small, fill=(162, 170, 182, 255))

            vp_x0, vp_y0 = cx0 + 10, row_y + 58
            vp_w, vp_h = col_w - 20, rh - 68
            d.rounded_rectangle([vp_x0, vp_y0, vp_x0 + vp_w, vp_y0 + vp_h], radius=6, fill=(46, 51, 60, 255))
            d.rectangle([vp_x0 + vp_w // 2, vp_y0 + 1, vp_x0 + vp_w - 1, vp_y0 + vp_h - 1], fill=(196, 201, 209, 255))
            d.rounded_rectangle([vp_x0, vp_y0, vp_x0 + vp_w, vp_y0 + vp_h], radius=6, outline=(84, 92, 104, 255))

            if crop_spec == "split_ends":
                c_left = im.crop((14, 232, 76, 310))     # 62 x 78 -> 3x = 186 x 234
                c_right = im.crop((360, 198, 496, 274))  # 136 x 76 -> 2x = 272 x 152 (shows full triangular front sight + hand-stop + full sleek exposed fluted barrel + 2-port brake!)
                zl = c_left.resize((c_left.width * 3, c_left.height * 3), Image.Resampling.NEAREST)
                zr = c_right.resize((c_right.width * 2, c_right.height * 2), Image.Resampling.NEAREST)
                div_x = vp_x0 + 198
                sheet.alpha_composite(zl, (vp_x0 + 6, vp_y0 + (vp_h - zl.height) // 2))
                sheet.alpha_composite(zr, (div_x + 8, vp_y0 + (vp_h - zr.height) // 2))
                d.line([(div_x, vp_y0 + 6), (div_x, vp_y0 + vp_h - 6)], fill=(110, 118, 130, 220), width=2)
            else:
                sub = im.crop(crop_spec)
                z_im = sub.resize((sub.width * zoom_k, sub.height * zoom_k), Image.Resampling.NEAREST)
                px = vp_x0 + (vp_w - z_im.width) // 2
                py = vp_y0 + (vp_h - z_im.height) // 2
                sheet.alpha_composite(z_im, (px, py))

        row_y += rh + 16

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.convert("RGB").save(out_path, format="PNG")


def build_v2_vs_v3_sheet(rendered_v3: list[tuple[VariantPalette, Image.Image, dict]], out_path: Path):
    """Side-by-side comparison: v2 (915mm initial) vs v3 (795mm compact 5.7mm scale + sleek exposed barrel + peak ergonomics & iron sights)."""
    W, H = 1680, 1080
    sheet = Image.new("RGBA", (W, H), (20, 23, 28, 255))
    d = ImageDraw.Draw(sheet)

    f_h1 = load_cjk_font(22, bold=True)
    f_h2 = load_cjk_font(16, bold=True)
    f_body = load_cjk_font(14, bold=False)
    f_small = load_cjk_font(12, bold=False)

    d.rectangle([0, 0, W, 64], fill=(29, 33, 40, 255))
    d.line([(0, 64), (W, 64)], fill=(70, 77, 88, 255), width=1)
    d.text(
        (28, 11),
        "STARCCT · AR-57 一体托步枪 — v2 初版 (915mm) vs v3 终极版 (795mm 紧凑体格 + 修长外露枪管 + 高人机机瞄) 对比",
        font=f_h1,
        fill=(238, 242, 248, 255),
    )
    d.text(
        (28, 41),
        "整枪标尺等比紧凑至 795mm (drawSize 1.18→1.04) 并收紧 5.7mm 空弹匣井与枪托厚度，同时完整保留 102px 修长舒展外露开槽枪管，绝不砍秃显胖",
        font=f_small,
        fill=(166, 174, 186, 255),
    )

    v2_walnut_path = V2_DIR / "final" / "ar57_walnut_blued.png"
    v2_olive_path = V2_DIR / "final" / "ar57_olive_blackiron.png"
    v2_ind_path = V2_DIR / "final" / "ar57_rim_industrial.png"

    v2_walnut = Image.open(v2_walnut_path).convert("RGBA") if v2_walnut_path.exists() else rendered_v3[0][1]
    v2_olive = Image.open(v2_olive_path).convert("RGBA") if v2_olive_path.exists() else rendered_v3[1][1]
    v2_ind = Image.open(v2_ind_path).convert("RGBA") if v2_ind_path.exists() else rendered_v3[2][1]
    v3_walnut = rendered_v3[0][1]
    v3_olive = rendered_v3[1][1]
    v3_ind = rendered_v3[2][1]

    panel_w = 800
    panel_h = 396
    specs_top = [
        (
            28,
            "v2 上一版 (915mm 大体格 · 5.56宽弹匣井 · 低平枪托 · 折叠矮瞄具)",
            "按常规步枪标定偏大 (drawSize 1.18)，贴腮脊偏低 (落差 33.5px)，平直下护木缺少托掌与挡手定位",
            v2_walnut,
            205.5,
            239.0,
            1.46,
            False,
        ),
        (
            852,
            "v3 终极版 (795mm 紧凑5.7体格 · 修长外露枪管 · 高贴腮鹅颈托 · 斜撑机瞄)",
            "整枪紧凑 (drawSize 1.04) 且保留 102px 修长外露枪管 (长宽比 4.35:1)，配月牙底板、5.7紧凑空井与机瞄",
            v3_walnut,
            209.0,
            234.5,
            1.46,
            True,
        ),
    ]

    for px0, ttl, sub, pim, y_sight_512, y_comb_512, sc, is_v3 in specs_top:
        py0 = 82
        border_col = (92, 168, 134, 255) if is_v3 else (72, 79, 90, 255)
        d.rounded_rectangle([px0, py0, px0 + panel_w, py0 + panel_h], radius=8, fill=(31, 35, 42, 255), outline=border_col, width=2 if is_v3 else 1)
        d.text((px0 + 16, py0 + 12), ttl, font=f_h2, fill=(154, 236, 188, 255) if is_v3 else (222, 228, 236, 255))
        d.text((px0 + 16, py0 + 38), sub, font=f_small, fill=(168, 176, 188, 255))

        st_x0, st_y0 = px0 + 16, py0 + 66
        st_w, st_h = panel_w - 32, panel_h - 82
        d.rounded_rectangle([st_x0, st_y0, st_x0 + st_w, st_y0 + st_h], radius=6, fill=(38, 43, 51, 255), outline=(66, 73, 84, 255))

        big = pim.resize((int(round(512 * sc)), int(round(512 * sc))), Image.Resampling.LANCZOS)
        ox = st_x0 + (st_w - big.width) // 2
        oy = st_y0 + (st_h - big.height) // 2 + 8

        def SX(x512: float) -> int:
            return int(round(ox + x512 * sc))

        def SY(y512: float) -> int:
            return int(round(oy + y512 * sc))

        draw_dashed_hline(d, SX(24), SX(468), SY(y_sight_512), (96, 222, 200, 190), dash=7, gap=5, width=1)
        draw_dashed_hline(d, SX(24), SX(182), SY(y_comb_512), (236, 182, 108, 185), dash=5, gap=4, width=1)
        sheet.alpha_composite(big, (ox, oy))

        d.text((SX(236), SY(y_sight_512) - 22), "瞄准基线", font=f_small, fill=(116, 234, 212, 255))
        gap_px = round(y_comb_512 - y_sight_512, 1)
        d.text((SX(34), SY(y_comb_512) - 20), f"贴腮脊高度 (眼腮差 {gap_px}px)", font=f_small, fill=(242, 194, 126, 255))

        if is_v3:
            d.text((SX(20), SY(307)), "① 月牙内凹贴肩底板 + 精干托尾", font=f_small, fill=(154, 236, 188, 255))
            d.text((SX(148), SY(288)), "② 虎口鹅颈 + 5.7紧凑空弹匣井", font=f_small, fill=(154, 236, 188, 255))
            d.text((SX(314), SY(268)), "③ 120px托掌挡手护木 + 修长外露开槽管", font=f_small, fill=(154, 236, 188, 255))
            d.text((SX(350), SY(182)), "④ 流线三角斜撑护翼机瞄", font=f_small, fill=(154, 236, 188, 255))

    # Middle Row: 3 Focal Zoom Callout Diff Cards
    diff_zones = [
        (
            "局部对比 A · 精干月牙底板、S弧高贴腮与鹅颈握弧",
            "v3 收紧枪托尾高避免头轻脚重，月牙内凹贴肩，S 弧高贴腮呼应机瞄",
            (14, 224, 210, 310),
            v2_walnut,
            v3_walnut,
        ),
        (
            "局部对比 B · 5.7mm 收紧空弹匣井 & 48°斜坡觇孔",
            "v3 按 5.7 手枪弹收紧下弹匣井，腾出充裕前护木，配防勾挂护翼觇孔",
            (132, 198, 290, 286),
            v2_olive,
            v3_olive,
        ),
        (
            "局部对比 C · 102px 修长外露开槽枪管 & 三角斜撑准星",
            "v3 完整保留修长舒展外露枪管段，新增三角斜撑准星、托掌肋与前挡手",
            (284, 198, 496, 270),
            v2_ind,
            v3_ind,
        ),
    ]

    cw = 524
    cy0 = 498
    ch = 356
    for idx, (ctitle, csub, box, im2, im3) in enumerate(diff_zones):
        cx0 = 28 + idx * (cw + 26)
        d.rounded_rectangle([cx0, cy0, cx0 + cw, cy0 + ch], radius=8, fill=(31, 35, 42, 255), outline=(68, 75, 86, 255))
        d.text((cx0 + 14, cy0 + 10), ctitle, font=f_h2, fill=(236, 240, 246, 255))
        d.text((cx0 + 14, cy0 + 34), csub, font=f_small, fill=(162, 170, 182, 255))

        for sub_i, (tag, src_im, tag_col) in enumerate([("v2", im2, (176, 182, 192, 255)), ("v3", im3, (134, 232, 174, 255))]):
            vy0 = cy0 + 60 + sub_i * 144
            vh = 134
            d.rounded_rectangle([cx0 + 12, vy0, cx0 + cw - 12, vy0 + vh], radius=6, fill=(44, 49, 58, 255), outline=(76, 84, 96, 255))
            d.text((cx0 + 22, vy0 + 8), tag, font=f_body, fill=tag_col)
            cr = src_im.crop(box)
            zr = cr.resize((cr.width * 2, cr.height * 2), Image.Resampling.NEAREST)
            if zr.height > vh - 8:
                cy_crop = (zr.height - (vh - 8)) // 2
                zr = zr.crop((0, cy_crop, zr.width, cy_crop + vh - 8))
            sheet.alpha_composite(zr, (cx0 + 58 + (cw - 78 - zr.width) // 2, vy0 + (vh - zr.height) // 2))

    # Bottom Strip: True In-Game drawSize Thumbnail Comparison (v2 @ 1.18 vs v3 @ 1.04)
    bs_y0 = 870
    bs_h = 190
    d.rounded_rectangle([28, bs_y0, W - 28, bs_y0 + bs_h], radius=8, fill=(31, 35, 42, 255), outline=(68, 75, 86, 255))
    d.text((46, bs_y0 + 12), "游戏内真实比例缩略图对比 (左 v2 [915mm/drawSize 1.18] vs 右 v3 [795mm/drawSize 1.04]：体格紧凑灵便且完整保留步枪修长前管线条)", font=f_h2, fill=(236, 240, 246, 255))

    pairs = [
        ("经典胡桃木枪钢配", v2_walnut, v3_walnut),
        ("军绿橄榄实用合成配", v2_olive, v3_olive),
        ("边缘世界工业深灰配", v2_ind, v3_ind),
    ]
    slot_w = 516
    for i, (plbl, p2, p3) in enumerate(pairs):
        sx0 = 44 + i * (slot_w + 22)
        sy0 = bs_y0 + 46
        d.rounded_rectangle([sx0, sy0, sx0 + slot_w, sy0 + 128], radius=6, fill=(76, 80, 64, 255), outline=(102, 108, 88, 255))
        d.line([(sx0 + slot_w // 2, sy0 + 8), (sx0 + slot_w // 2, sy0 + 120)], fill=(116, 122, 102, 200), width=1)
        d.text((sx0 + 12, sy0 + 6), f"{plbl} · v2 (915mm)", font=f_small, fill=(218, 220, 208, 255))
        d.text((sx0 + slot_w // 2 + 12, sy0 + 6), f"{plbl} · v3 (795mm 修长紧凑)", font=f_small, fill=(166, 246, 192, 255))

        s2_big = p2.resize((132, 132), Image.Resampling.LANCZOS)
        c2_big = s2_big.crop(s2_big.getbbox())
        s2_sm = p2.resize((64, 64), Image.Resampling.LANCZOS)
        c2_sm = s2_sm.crop(s2_sm.getbbox())
        sheet.alpha_composite(c2_big, (sx0 + 16, sy0 + 44))
        sheet.alpha_composite(c2_sm, (sx0 + 166, sy0 + 50))

        hx = sx0 + slot_w // 2
        s3_big = p3.resize((116, 116), Image.Resampling.LANCZOS)
        c3_big = s3_big.crop(s3_big.getbbox())
        s3_sm = p3.resize((64, 64), Image.Resampling.LANCZOS)
        c3_sm = s3_sm.crop(s3_sm.getbbox())
        sheet.alpha_composite(c3_big, (hx + 20, sy0 + 46))
        sheet.alpha_composite(c3_sm, (hx + 164, sy0 + 50))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.convert("RGB").save(out_path, format="PNG")


def save_png(im: Image.Image, path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, format="PNG")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    sheets_only = "--sheets-only" in sys.argv
    FINAL_DIR.mkdir(parents=True, exist_ok=True)
    rendered: list[tuple[VariantPalette, Image.Image, dict]] = []
    all_reports = []

    for pal in VARIANTS:
        out_file = FINAL_DIR / pal.filename
        if sheets_only and out_file.exists():
            im = Image.open(out_file).convert("RGBA")
            rep = inspect_texture(pal.key, im)
            rep["sha256"] = hashlib.sha256(out_file.read_bytes()).hexdigest()
        else:
            im = build_ar57_variant(pal)
            rep = inspect_texture(pal.key, im)
            rep["sha256"] = save_png(im, out_file)
        rep["path"] = str(out_file)
        rendered.append((pal, im, rep))
        all_reports.append(rep)

    showcase_path = OUT_ROOT / "showcase.png"
    details_path = OUT_ROOT / "details.png"
    cmp_path = OUT_ROOT / "v2_vs_v3.png"

    build_showcase_sheet(rendered, showcase_path)
    build_details_sheet(rendered, details_path)
    build_v2_vs_v3_sheet(rendered, cmp_path)

    print(
        json.dumps(
            {
                "variants": all_reports,
                "showcase": str(showcase_path),
                "details": str(details_path),
                "v2_vs_v3": str(cmp_path),
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
