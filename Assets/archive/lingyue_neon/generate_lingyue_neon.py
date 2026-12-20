"""Deterministic procedural vector texture generator for AyameICCT Lingyue (QBU-88 LingYun Long-Barrel DMR).

Sister weapon to LingxingBR (QBU-88 LingYun Short-Barrel), built in strict 90-degree orthographic
side-profile (muzzle right +x) aligned 1:1 to 03_lingyue_ortho_right.png, styled with DMS-authentic
hard-edged stepped flat-block shading, crisp CNC chamfers, neutral cold-hard gunmetal grays,
single-layer pure-black outer outline (~3.7px), and zero internal pure-black hard lines.

Outputs (all under G:\\dev\\starcct\\assets\\draft\\lingyue_neon\\):
  - final/Lingyue_Standard.png       (512x512 RGBA, primary two-tone LingYun scheme)
  - final/Lingyue_TacticalBlack.png  (512x512 RGBA, DMS military black-iron scheme)
  - final/Lingyue_OliveTactical.png  (512x512 RGBA, tactical olive + black-iron scheme)
  - lingyue_showcase.png             (3 schemes x multi-bg + 144/96/64px readability)
  - lingyue_closeups.png             (4x nearest-neighbor detail callouts)
  - lingyue_ortho_overlay.png        (1:1 alignment proof vs 03_lingyue_ortho_right.png)
  - lingyue_family_dms_lineup.png    (Lingyue + LingxingBR + 6 DMS original weapons)
  - texture_metrics.json             (automated pixel & topology QA report)

Usage:
  python generate_lingyue_neon.py
  python generate_lingyue_neon.py --textures-only --out-dir <dir>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import cv2
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[2]
REF_DIR = REPO_ROOT / "assets" / "draft" / "lingyue_refs"
ORTHO_RIGHT_REF = REF_DIR / "03_lingyue_ortho_right.png"
LINGXING_REF = REPO_ROOT / "Textures" / "Things" / "Item" / "Equipment" / "WeaponRanged" / "LingxingBR.png"
DMS_REF_LIST = [
    ("DMS_MarksmanRifle", REPO_ROOT / "ref" / "DMS-Core" / "1.7" / "Textures" / "Things" / "Weapons" / "DMS_MarksmanRifle.png"),
    ("DMS_AntiMaterialRifle", REPO_ROOT / "ref" / "DMS-Core" / "1.7" / "Textures" / "Things" / "Weapons" / "DMS_AntiMaterialRifle.png"),
    ("DMS_BattleRifle", REPO_ROOT / "ref" / "DMS-Core" / "1.7" / "Textures" / "Things" / "Weapons" / "DMS_BattleRifle.png"),
    ("DMS_AssaultRifle", REPO_ROOT / "ref" / "DMS-Core" / "1.7" / "Textures" / "Things" / "Weapons" / "DMS_AssaultRifle.png"),
    ("DMS_SemiAutoRifle", REPO_ROOT / "ref" / "DMS-Core" / "1.7" / "Textures" / "Things" / "Weapons" / "DMS_SemiAutoRifle.png"),
    ("DMS_SniperRifle", REPO_ROOT / "ref" / "DMS-Core" / "1.7" / "Textures" / "Things" / "Style" / "DMS_Weapons" / "SniperRifle.png"),
]

OUT_SIZE = 512
SS = 4096
K = SS / OUT_SIZE  # 8.0x supersampling

# Band-restricted EDT window (gun sits inside y=[180..335], generous margin)
DT_Y0 = int(155 * K)
DT_Y1 = int(365 * K)


# ---------------------------------------------------------------------------
# Color Palettes (Same-layer top-down lighting, neutral DMS gunmetal, min RGB >= 26)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Palette:
    name: str
    # Lower receiver / handguard chassis
    lower_hi: tuple[int, int, int]
    lower_mid: tuple[int, int, int]
    lower_bot: tuple[int, int, int]
    lower_recess: tuple[int, int, int]
    # Stock & cheek saddle
    stock_hi: tuple[int, int, int]
    stock_mid: tuple[int, int, int]
    stock_bot: tuple[int, int, int]
    stock_recess: tuple[int, int, int]
    cheek_hi: tuple[int, int, int]
    cheek_mid: tuple[int, int, int]
    cheek_bot: tuple[int, int, int]
    # Rubber buttpad / pistol grip / mag
    rubber_hi: tuple[int, int, int]
    rubber_mid: tuple[int, int, int]
    rubber_bot: tuple[int, int, int]
    mag_hi: tuple[int, int, int]
    mag_mid: tuple[int, int, int]
    mag_bot: tuple[int, int, int]
    mag_rib: tuple[int, int, int]
    # Upper carry-handle rail bridge
    upper_hi: tuple[int, int, int]
    upper_mid: tuple[int, int, int]
    upper_bot: tuple[int, int, int]
    upper_recess: tuple[int, int, int]
    upper_rail_hi: tuple[int, int, int]
    # Scope body (burnt-bronze on Standard, gunmetal on Black/Olive)
    scope_hi: tuple[int, int, int]
    scope_mid: tuple[int, int, int]
    scope_bot: tuple[int, int, int]
    scope_trim: tuple[int, int, int]
    scope_turret_hi: tuple[int, int, int]
    scope_turret_mid: tuple[int, int, int]
    scope_turret_bot: tuple[int, int, int]
    # Mount, rings, mag zoom collar
    mount_hi: tuple[int, int, int]
    mount_mid: tuple[int, int, int]
    mount_bot: tuple[int, int, int]
    # Barrel / gas block / bipod
    steel_hi: tuple[int, int, int]
    steel_mid: tuple[int, int, int]
    steel_bot: tuple[int, int, int]
    bipod_hi: tuple[int, int, int]
    bipod_mid: tuple[int, int, int]
    bipod_bot: tuple[int, int, int]
    # Suppressor (2-stage)
    supp_collar_hi: tuple[int, int, int]
    supp_collar_mid: tuple[int, int, int]
    supp_collar_bot: tuple[int, int, int]
    supp_hi: tuple[int, int, int]
    supp_mid: tuple[int, int, int]
    supp_bot: tuple[int, int, int]
    supp_flute: tuple[int, int, int]
    # Structural seams & slots (NEVER pure black; >= 26)
    seam_dark: tuple[int, int, int]
    slot_void: tuple[int, int, int]
    # Micro index mark
    mark_red: tuple[int, int, int]
    mark_white: tuple[int, int, int]


PALETTES: dict[str, Palette] = {
    "Lingyue_Standard": Palette(
        name="Lingyue_Standard",
        # Neutral DMS charcoal gunmetal lower (zero blue cast)
        lower_hi=(86, 87, 88),
        lower_mid=(66, 67, 68),
        lower_bot=(48, 49, 50),
        lower_recess=(44, 45, 46),
        # Stock & cheek saddle (slightly lighter neutral polymer-metal charcoal)
        stock_hi=(94, 95, 96),
        stock_mid=(73, 74, 75),
        stock_bot=(53, 54, 55),
        stock_recess=(52, 53, 54),
        cheek_hi=(112, 113, 114),
        cheek_mid=(88, 89, 90),
        cheek_bot=(66, 67, 68),
        # Buttpad, grip, mag
        rubber_hi=(72, 73, 74),
        rubber_mid=(56, 57, 58),
        rubber_bot=(41, 42, 43),
        mag_hi=(84, 85, 86),
        mag_mid=(65, 66, 67),
        mag_bot=(49, 50, 51),
        mag_rib=(46, 47, 48),
        # Signature warm taupe-titanium upper bridge (matching LingxingBR & 01_lingyue_3q_couch)
        upper_hi=(162, 151, 140),
        upper_mid=(134, 123, 113),
        upper_bot=(102, 93, 85),
        upper_recess=(88, 80, 73),
        upper_rail_hi=(174, 163, 152),
        # Matte burnt-bronze DMR variable scope
        scope_hi=(152, 115, 94),
        scope_mid=(121, 88, 70),
        scope_bot=(84, 60, 48),
        scope_trim=(170, 134, 112),
        scope_turret_hi=(132, 98, 80),
        scope_turret_mid=(104, 76, 61),
        scope_turret_bot=(74, 53, 42),
        # Cantilever mount & rings (neutral dark gunmetal)
        mount_hi=(82, 83, 84),
        mount_mid=(60, 61, 62),
        mount_bot=(42, 43, 44),
        # Barrel / gas block & forward-folded bipod
        steel_hi=(108, 109, 110),
        steel_mid=(82, 83, 84),
        steel_bot=(58, 59, 60),
        bipod_hi=(98, 99, 100),
        bipod_mid=(74, 75, 76),
        bipod_bot=(52, 53, 54),
        # Two-stage helical suppressor (dark QD collar + warm titanium-grey body)
        supp_collar_hi=(88, 89, 90),
        supp_collar_mid=(66, 67, 68),
        supp_collar_bot=(46, 47, 48),
        supp_hi=(166, 158, 150),
        supp_mid=(138, 130, 122),
        supp_bot=(104, 97, 90),
        supp_flute=(74, 69, 64),
        seam_dark=(32, 33, 34),
        slot_void=(28, 29, 30),
        mark_red=(194, 56, 46),
        mark_white=(216, 214, 210),
    ),
    "Lingyue_TacticalBlack": Palette(
        name="Lingyue_TacticalBlack",
        # Full DMS military black-iron multi-tonal hierarchy (high separation at 64px)
        lower_hi=(82, 83, 84),
        lower_mid=(62, 63, 64),
        lower_bot=(45, 46, 47),
        lower_recess=(42, 43, 44),
        stock_hi=(92, 93, 94),
        stock_mid=(71, 72, 73),
        stock_bot=(51, 52, 53),
        stock_recess=(49, 50, 51),
        cheek_hi=(110, 111, 112),
        cheek_mid=(86, 87, 88),
        cheek_bot=(64, 65, 66),
        rubber_hi=(68, 69, 70),
        rubber_mid=(52, 53, 54),
        rubber_bot=(38, 39, 40),
        mag_hi=(80, 81, 82),
        mag_mid=(61, 62, 63),
        mag_bot=(46, 47, 48),
        mag_rib=(43, 44, 45),
        # Lighter parkerized steel upper bridge for unmistakable DMS two-step contrast
        upper_hi=(132, 134, 136),
        upper_mid=(106, 108, 110),
        upper_bot=(79, 81, 83),
        upper_recess=(68, 70, 72),
        upper_rail_hi=(146, 148, 150),
        # Matte dark anodized tactical scope
        scope_hi=(104, 106, 108),
        scope_mid=(80, 82, 84),
        scope_bot=(56, 58, 60),
        scope_trim=(122, 124, 126),
        scope_turret_hi=(96, 98, 100),
        scope_turret_mid=(74, 76, 78),
        scope_turret_bot=(52, 54, 56),
        mount_hi=(76, 77, 78),
        mount_mid=(55, 56, 57),
        mount_bot=(39, 40, 41),
        steel_hi=(112, 114, 116),
        steel_mid=(84, 86, 88),
        steel_bot=(58, 60, 62),
        bipod_hi=(96, 98, 100),
        bipod_mid=(72, 74, 76),
        bipod_bot=(50, 52, 54),
        supp_collar_hi=(80, 81, 82),
        supp_collar_mid=(58, 59, 60),
        supp_collar_bot=(42, 43, 44),
        supp_hi=(122, 124, 126),
        supp_mid=(96, 98, 100),
        supp_bot=(70, 72, 74),
        supp_flute=(50, 52, 54),
        seam_dark=(30, 31, 32),
        slot_void=(27, 28, 29),
        mark_red=(194, 56, 46),
        mark_white=(214, 214, 214),
    ),
    "Lingyue_OliveTactical": Palette(
        name="Lingyue_OliveTactical",
        # Military ranger-green / olive-drab receiver & stock + neutral black-iron hardware
        lower_hi=(98, 105, 86),
        lower_mid=(77, 83, 67),
        lower_bot=(56, 61, 49),
        lower_recess=(50, 55, 44),
        stock_hi=(104, 112, 91),
        stock_mid=(82, 89, 71),
        stock_bot=(60, 65, 52),
        stock_recess=(56, 61, 48),
        cheek_hi=(86, 87, 88),
        cheek_mid=(66, 67, 68),
        cheek_bot=(49, 50, 51),
        rubber_hi=(70, 71, 72),
        rubber_mid=(54, 55, 56),
        rubber_bot=(40, 41, 42),
        mag_hi=(82, 83, 84),
        mag_mid=(63, 64, 65),
        mag_bot=(47, 48, 49),
        mag_rib=(44, 45, 46),
        # Olive-drab anodized upper carry-rail bridge
        upper_hi=(132, 140, 114),
        upper_mid=(106, 114, 91),
        upper_bot=(79, 85, 68),
        upper_recess=(66, 72, 57),
        upper_rail_hi=(146, 154, 128),
        # Neutral dark gunmetal scope & hardware (high contrast against olive)
        scope_hi=(106, 107, 105),
        scope_mid=(82, 83, 81),
        scope_bot=(58, 59, 58),
        scope_trim=(124, 125, 123),
        scope_turret_hi=(96, 97, 95),
        scope_turret_mid=(74, 75, 73),
        scope_turret_bot=(52, 53, 52),
        mount_hi=(78, 79, 80),
        mount_mid=(57, 58, 59),
        mount_bot=(40, 41, 42),
        steel_hi=(108, 109, 110),
        steel_mid=(82, 83, 84),
        steel_bot=(58, 59, 60),
        bipod_hi=(94, 95, 96),
        bipod_mid=(70, 71, 72),
        bipod_bot=(49, 50, 51),
        supp_collar_hi=(82, 83, 84),
        supp_collar_mid=(60, 61, 62),
        supp_collar_bot=(43, 44, 45),
        supp_hi=(116, 118, 115),
        supp_mid=(92, 94, 91),
        supp_bot=(66, 68, 66),
        supp_flute=(48, 50, 48),
        seam_dark=(31, 32, 31),
        slot_void=(27, 28, 27),
        mark_red=(194, 56, 46),
        mark_white=(216, 214, 208),
    ),
}


# ---------------------------------------------------------------------------
# Supersampled Vector & DMS Hard-Edged Stepped Shading Primitives
# ---------------------------------------------------------------------------


def _S(pts, k: float = K) -> np.ndarray:
    arr = np.asarray(pts, dtype=np.float64) * k * 16.0
    return np.round(arr).astype(np.int32)


def bezier_quad(p0, p1, p2, steps: int = 14):
    t = np.linspace(0.0, 1.0, steps + 1)[:, None]
    p0, p1, p2 = np.array(p0, dtype=np.float64), np.array(p1, dtype=np.float64), np.array(p2, dtype=np.float64)
    pts = (1.0 - t) ** 2 * p0 + 2.0 * (1.0 - t) * t * p1 + t**2 * p2
    return [tuple(p) for p in pts]


def rounded_poly(vertices, radii, steps: int = 8):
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
        d = min(r / tan_half, 0.45 * min(l1, l2))
        t1 = p_curr + u1 * d
        t2 = p_curr + u2 * d
        pts.extend(bezier_quad(t1, p_curr, t2, steps=steps))
    return pts


def rrect_pts(x0: float, y0: float, x1: float, y1: float, r: float = 0.8, steps: int = 6):
    return rounded_poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], r, steps=steps)


def circle_pts(cx: float, cy: float, r: float, steps: int = 48):
    angs = np.linspace(0.0, 2.0 * math.pi, steps, endpoint=False)
    return [(cx + r * math.cos(a), cy + r * math.sin(a)) for a in angs]


def poly_mask(pts) -> np.ndarray:
    m = np.zeros((SS, SS), dtype=np.uint8)
    cv2.fillPoly(m, [_S(pts, K)], 255, lineType=cv2.LINE_AA, shift=4)
    return m


def paint_layer(canvas: np.ndarray, fill, mask_u8: np.ndarray, opacity: float = 1.0):
    sub_m = mask_u8[DT_Y0:DT_Y1, :]
    if not np.any(sub_m):
        return
    a = ((sub_m.astype(np.float32) / 255.0) * opacity)[:, :, None]
    dst = canvas[DT_Y0:DT_Y1, :, :]
    if isinstance(fill, (tuple, list)):
        col = np.array(fill, dtype=np.float32)[None, None, :]
        dst[:] = dst * (1.0 - a) + col * a
    elif fill.shape[0] == SS:
        dst[:] = dst * (1.0 - a) + fill[DT_Y0:DT_Y1, :, :] * a
    else:
        dst[:] = dst * (1.0 - a) + fill * a


def stroke_poly(
    canvas: np.ndarray,
    pts,
    color,
    width_design: float,
    closed: bool = True,
    clip_mask: np.ndarray | None = None,
    opacity: float = 1.0,
):
    if width_design <= 0:
        return
    m = np.zeros((SS, SS), dtype=np.uint8)
    px_w = max(1, int(round(width_design * K)))
    cv2.polylines(
        m,
        [_S(pts, K)],
        isClosed=closed,
        color=255,
        thickness=px_w,
        lineType=cv2.LINE_AA,
        shift=4,
    )
    if clip_mask is not None:
        m = np.minimum(m, clip_mask)
    paint_layer(canvas, color, m, opacity=opacity)


def stepped_block_v(
    y_top: float,
    y_bot: float,
    hi_rgb: tuple[int, int, int],
    mid_rgb: tuple[int, int, int],
    bot_rgb: tuple[int, int, int],
    hi_frac: float = 0.22,
    bot_frac: float = 0.72,
    edge_soft: float = 0.035,
) -> np.ndarray:
    """DMS-style hard-edged 3-step planar block shader (crisp CNC facet steps, zero soft airbrush blur)."""
    ys = np.arange(DT_Y0, DT_Y1, dtype=np.float32) / K
    t = np.clip((ys - y_top) / max(0.5, y_bot - y_top), 0.0, 1.0)
    # Crisp transitions between top bevel facet, main mid planar face, and lower shadow bevel
    w_hi = 1.0 - np.clip((t - (hi_frac - edge_soft)) / (2.0 * edge_soft), 0.0, 1.0)
    w_bot = np.clip((t - (bot_frac - edge_soft)) / (2.0 * edge_soft), 0.0, 1.0)
    w_mid = np.clip(1.0 - w_hi - w_bot, 0.0, 1.0)

    hi = np.array(hi_rgb, dtype=np.float32)
    mid = np.array(mid_rgb, dtype=np.float32)
    bot = np.array(bot_rgb, dtype=np.float32)
    band = w_hi[:, None] * hi + w_mid[:, None] * mid + w_bot[:, None] * bot
    return np.broadcast_to(band[:, None, :], (DT_Y1 - DT_Y0, SS, 3)).copy()


def stepped_cyl_v(
    y_top: float,
    y_bot: float,
    hi_rgb: tuple[int, int, int],
    mid_rgb: tuple[int, int, int],
    bot_rgb: tuple[int, int, int],
) -> np.ndarray:
    """DMS-style hard-faceted cylindrical shader (4 clean matte planar bands, zero glossy streak)."""
    ys = np.arange(DT_Y0, DT_Y1, dtype=np.float32) / K
    t = np.clip((ys - y_top) / max(0.5, y_bot - y_top), 0.0, 1.0)
    # Top rim mid-dark (0..0.10), crisp upper light facet (0.10..0.34), flat mid (0.34..0.68), shadow facet (0.68..1.0)
    e = 0.032
    hi = np.array(hi_rgb, dtype=np.float32)
    mid = np.array(mid_rgb, dtype=np.float32)
    bot = np.array(bot_rgb, dtype=np.float32)
    top_rim = 0.55 * mid + 0.45 * hi

    c = np.broadcast_to(mid[None, :], (len(t), 3)).copy()
    w_rim = 1.0 - np.clip((t - (0.09 - e)) / (2.0 * e), 0.0, 1.0)
    w_hi = np.clip((t - (0.09 - e)) / (2.0 * e), 0.0, 1.0) * (1.0 - np.clip((t - (0.35 - e)) / (2.0 * e), 0.0, 1.0))
    w_bot = np.clip((t - (0.67 - e)) / (2.0 * e), 0.0, 1.0)
    w_mid = np.clip(1.0 - w_rim - w_hi - w_bot, 0.0, 1.0)

    band = w_rim[:, None] * top_rim + w_hi[:, None] * hi + w_mid[:, None] * mid + w_bot[:, None] * bot
    return np.broadcast_to(band[:, None, :], (DT_Y1 - DT_Y0, SS, 3)).copy()


def make_band_grain(seed: int, grid_size: int, strength: float) -> np.ndarray:
    """Deterministic subtle matte bead-blast micro-grain (zero randomness)."""
    rng = np.random.default_rng(seed)
    small = rng.normal(0.0, 1.0, (grid_size, grid_size)).astype(np.float32)
    full = cv2.resize(small, (SS, SS), interpolation=cv2.INTER_LINEAR)
    sub = full[DT_Y0:DT_Y1, :] * strength
    return sub[:, :, None]


# ---------------------------------------------------------------------------
# Core Weapon Builder (1:1 aligned to 03_lingyue_ortho_right.png)
# ---------------------------------------------------------------------------


def build_lingyue(pal: Palette) -> tuple[Image.Image, np.ndarray]:
    canvas = np.zeros((SS, SS, 3), dtype=np.float32)
    sil_mask = np.zeros((SS, SS), dtype=np.uint8)
    fine_sil_mask = np.zeros((SS, SS), dtype=np.uint8)
    hole_mask = np.zeros((SS, SS), dtype=np.uint8)
    metal_mask = np.zeros((SS, SS), dtype=np.uint8)
    polymer_mask = np.zeros((SS, SS), dtype=np.uint8)

    def add_part(
        pts,
        fill,
        seam_w: float = 0.85,
        seam_color: tuple[int, int, int] | None = None,
        material: str = "metal",
        add_to_sil: bool = True,
    ) -> np.ndarray:
        m = poly_mask(pts)
        if add_to_sil:
            np.maximum(sil_mask, m, out=sil_mask)
        if material == "metal":
            np.maximum(metal_mask, m, out=metal_mask)
            polymer_mask[m > 127] = 0
        elif material == "polymer":
            np.maximum(polymer_mask, m, out=polymer_mask)
            metal_mask[m > 127] = 0
        paint_layer(canvas, fill, m)
        if seam_w > 0:
            stroke_poly(canvas, pts, seam_color or pal.seam_dark, seam_w, closed=True)
        return m

    def draw_pocket(
        pts,
        fill_color: tuple[int, int, int],
        seam_w: float = 0.75,
        rim_hi: tuple[int, int, int] | None = None,
        clip: np.ndarray | None = None,
    ):
        m = poly_mask(pts)
        if clip is not None:
            m = np.minimum(m, clip)
        paint_layer(canvas, fill_color, m)
        if seam_w > 0:
            stroke_poly(canvas, pts, pal.seam_dark, seam_w, closed=True, clip_mask=clip)
        if rim_hi is not None:
            # Subtle bottom inner catch-edge for recessed CNC pocket depth
            arr = np.array(pts)
            y_max = arr[:, 1].max()
            bot_pts = [p for p in pts if p[1] >= y_max - 1.5]
            if len(bot_pts) >= 2:
                bot_pts.sort(key=lambda p: p[0])
                stroke_poly(canvas, [bot_pts[0], bot_pts[-1]], rim_hi, 0.55, closed=False, clip_mask=clip, opacity=0.45)

    # =========================================================================
    # 1. REAR BULLPUP STRAIGHT 3-RIB MAGAZINE (x=94.5..137.5, y=265.0..323.5)
    # =========================================================================
    # Mag release catch nub at rear of magwell
    mag_catch = rounded_poly([(89.5, 267.0), (96.0, 267.0), (96.0, 275.5), (92.0, 275.5), (89.5, 271.5)], 0.7)
    add_part(mag_catch, pal.rubber_mid, seam_w=0.8, material="polymer")

    mag_body = rounded_poly(
        [(95.0, 264.0), (137.2, 264.0), (136.5, 320.2), (95.5, 320.2)],
        [0.6, 0.6, 1.0, 1.0],
    )
    m_mag = add_part(mag_body, stepped_block_v(264.0, 320.2, pal.mag_hi, pal.mag_mid, pal.mag_bot, 0.16, 0.78), seam_w=0.95, material="polymer")

    # Vertical front/rear spine chamfers on magazine
    mag_front_strip = rrect_pts(130.5, 265.0, 136.2, 319.5, 0.4)
    paint_layer(canvas, pal.mag_bot, np.minimum(m_mag, poly_mask(mag_front_strip)), opacity=0.72)
    mag_rear_strip = rrect_pts(95.8, 265.0, 100.8, 319.5, 0.4)
    paint_layer(canvas, pal.mag_hi, np.minimum(m_mag, poly_mask(mag_rear_strip)), opacity=0.42)

    # Three crisp horizontal reinforcement waffle-ribs (matching 03_lingyue_ortho_right)
    for ry0, ry1 in ((273.0, 284.5), (288.0, 299.5), (303.0, 314.5)):
        rib = rrect_pts(102.0, ry0, 129.0, ry1, 1.0)
        draw_pocket(rib, pal.mag_rib, seam_w=0.75, rim_hi=pal.mag_hi, clip=m_mag)

    # Magazine floorplate lip (x=94.2..137.8, y=319.2..324.0)
    mag_floor = rounded_poly([(94.2, 319.2), (137.8, 319.2), (137.4, 324.0), (94.6, 324.0)], 0.9)
    add_part(mag_floor, stepped_block_v(319.2, 324.0, pal.rubber_hi, pal.rubber_mid, pal.rubber_bot), seam_w=0.85, material="polymer")

    # =========================================================================
    # 2. BUTTPAD & SCULPTED BULLPUP STOCK + CHEEK SADDLE (x=17.0..142.2)
    # =========================================================================
    # Rubber buttpad at far rear (x=17.0..28.5, y=236.8..291.5)
    buttpad_pts = rounded_poly(
        [(18.5, 236.8), (29.5, 236.8), (29.5, 291.5), (21.5, 291.5), (17.2, 276.0), (17.0, 250.0)],
        [2.2, 0.5, 0.5, 2.0, 1.8, 2.0],
    )
    m_pad = add_part(buttpad_pts, stepped_block_v(236.8, 291.5, pal.rubber_hi, pal.rubber_mid, pal.rubber_bot, 0.20, 0.72), seam_w=0.9, material="polymer")
    # Crisp vertical seam & subtle horizontal grip grooves on buttpad
    stroke_poly(canvas, [(25.8, 238.0), (25.8, 290.5)], pal.seam_dark, 0.85, closed=False, clip_mask=m_pad)
    for gy in (246.0, 254.0, 262.0, 270.0, 278.0):
        stroke_poly(canvas, [(18.2, gy), (24.0, gy)], pal.seam_dark, 0.7, closed=False, clip_mask=m_pad)

    # Stock main chassis (x=28.0..142.2, y=236.5..292.5)
    stock_pts = rounded_poly(
        [
            (28.0, 236.5),
            (142.2, 236.5),
            (142.2, 267.2),
            (92.0, 267.2),
            (68.5, 267.8),
            (50.5, 292.0),
            (28.0, 292.0),
        ],
        [0.8, 0.6, 0.8, 0.8, 2.2, 2.4, 0.8],
    )
    m_stock = add_part(stock_pts, stepped_block_v(236.5, 292.0, pal.stock_hi, pal.stock_mid, pal.stock_bot, 0.24, 0.68), seam_w=0.95, material="polymer")

    # Sculpted rear stock angular bevel plane & lower toe rail lug
    toe_lug = rrect_pts(31.0, 291.0, 48.0, 295.0, 0.8)
    add_part(toe_lug, pal.rubber_bot, seam_w=0.75, material="polymer")

    # Signature angled stock side relief recess (matching 03_lingyue_ortho_right)
    stock_relief = rounded_poly(
        [(33.5, 245.5), (96.0, 245.5), (89.0, 261.0), (63.0, 261.0), (50.0, 276.5), (33.5, 276.5)],
        1.6,
    )
    draw_pocket(stock_relief, pal.stock_recess, seam_w=0.8, rim_hi=pal.stock_hi, clip=m_stock)

    # Forward trapezoidal cheek-to-magwell CNC panel on stock (x=99..137, y=242..262)
    stock_front_panel = rounded_poly(
        [(100.5, 242.5), (136.5, 242.5), (136.5, 261.5), (105.0, 261.5), (99.0, 252.0)],
        1.2,
    )
    draw_pocket(stock_front_panel, pal.stock_recess, seam_w=0.85, rim_hi=pal.stock_hi, clip=m_stock)
    # Horizontal machined step line inside stock front panel
    stroke_poly(canvas, [(102.0, 250.5), (135.5, 250.5)], pal.seam_dark, 0.75, closed=False, clip_mask=m_stock)

    # Sloped elevated Cheek Rest Saddle on top of stock (x=54.5..137.5, y=230.4..242.2)
    cheek_pts = rounded_poly(
        [(54.5, 236.8), (62.5, 230.4), (136.5, 230.4), (138.0, 237.8), (135.5, 241.5), (56.5, 241.5)],
        [1.2, 1.4, 1.2, 0.8, 1.0, 1.0],
    )
    m_cheek = add_part(cheek_pts, stepped_block_v(230.4, 241.5, pal.cheek_hi, pal.cheek_mid, pal.cheek_bot, 0.30, 0.70), seam_w=0.9, material="polymer")
    stroke_poly(canvas, [(63.5, 232.0), (135.0, 232.0)], pal.cheek_hi, 0.75, closed=False, clip_mask=m_cheek, opacity=0.7)

    # =========================================================================
    # 3. ANGLED PISTOL GRIP & SINGLE-WINDOW TRIGGER GUARD (x=147..214)
    # =========================================================================
    # Angled Pistol Grip (clean forward/rear bevels, matching 03_lingyue_ortho_right)
    grip_pts = rounded_poly(
        [
            (153.5, 265.0),
            (182.5, 265.0),
            (177.8, 281.5),
            (171.8, 317.8),
            (148.0, 315.2),
            (156.5, 279.0),
        ],
        [0.8, 0.8, 1.4, 2.2, 2.2, 1.8],
    )
    m_grip = add_part(grip_pts, stepped_block_v(265.0, 317.8, pal.rubber_hi, pal.rubber_mid, pal.rubber_bot, 0.18, 0.76), seam_w=0.9, material="polymer")
    # Recessed textured side panel on pistol grip
    grip_panel = rounded_poly(
        [(160.0, 277.5), (173.8, 278.5), (168.5, 311.5), (154.0, 309.5)],
        1.4,
    )
    draw_pocket(grip_panel, pal.lower_recess, seam_w=0.75, clip=m_grip)

    # Trigger Guard outer frame (x=175.0..213.8, y=264.5..289.2)
    tguard_pts = rounded_poly(
        [(176.5, 264.5), (213.8, 264.5), (209.8, 286.8), (205.2, 289.2), (175.0, 289.2)],
        [0.6, 0.8, 2.2, 2.2, 1.0],
    )
    add_part(tguard_pts, stepped_block_v(264.5, 289.2, pal.lower_hi, pal.lower_mid, pal.lower_bot), seam_w=0.85, material="polymer")

    # Punch crisp single transparent Trigger Guard Window (x=181.0..206.2, y=267.2..283.6)
    tguard_hole = rounded_poly(
        [(181.0, 267.2), (206.2, 267.2), (203.4, 283.6), (180.2, 283.6)],
        [1.2, 1.2, 2.4, 1.4],
    )
    np.maximum(hole_mask, poly_mask(tguard_hole), out=hole_mask)

    # =========================================================================
    # 4. EXPOSED HEAVY BARREL, GAS BLOCK & EXTENDED M-LOK LOWER HANDGUARD
    # =========================================================================
    # Exposed upper heavy barrel & gas block visible forward of carry bridge (x=344..407, y=246.2..255.0)
    gas_block = rounded_poly([(343.0, 245.8), (359.5, 245.8), (361.0, 253.8), (343.0, 253.8)], 0.7)
    add_part(gas_block, stepped_block_v(245.8, 253.8, pal.steel_hi, pal.steel_mid, pal.steel_bot), seam_w=0.8, material="metal")

    barrel_exposed = rrect_pts(358.5, 247.0, 407.5, 254.0, 0.5)
    m_bbl = add_part(barrel_exposed, stepped_cyl_v(247.0, 254.0, pal.steel_hi, pal.steel_mid, pal.steel_bot), seam_w=0.75, material="metal")
    stroke_poly(canvas, [(360.0, 249.2), (406.0, 249.2)], pal.steel_hi, 0.6, closed=False, clip_mask=m_bbl, opacity=0.55)

    # Lower Receiver + Extended M-LOK Handguard Chassis (x=136.5..410.8, y=246.2..270.0)
    lower_pts = rounded_poly(
        [
            (136.5, 246.2),
            (350.0, 246.2),
            (353.0, 250.2),
            (410.5, 250.2),
            (410.5, 264.2),
            (225.5, 264.2),
            (217.5, 268.2),
            (147.0, 268.2),
            (136.5, 265.2),
        ],
        [0.6, 0.6, 0.8, 0.9, 1.1, 1.0, 1.2, 1.2, 0.8],
    )
    m_lower = add_part(lower_pts, stepped_block_v(246.2, 268.2, pal.lower_hi, pal.lower_mid, pal.lower_bot, 0.22, 0.72), seam_w=0.95, material="polymer")

    # Crisp CNC horizontal bevel highlight & lower step groove along the long handguard
    stroke_poly(canvas, [(140.0, 247.6), (349.0, 247.6)], pal.lower_hi, 0.8, closed=False, clip_mask=m_lower, opacity=0.65)
    stroke_poly(canvas, [(226.0, 261.2), (409.0, 261.2)], pal.seam_dark, 0.85, closed=False, clip_mask=m_lower)
    # Receiver-to-handguard vertical split seam
    stroke_poly(canvas, [(224.0, 246.5), (224.0, 264.5)], pal.seam_dark, 0.9, closed=False, clip_mask=m_lower)

    # Recessed fire-control side pocket on lower receiver
    fcs_pocket = rounded_poly([(154.0, 251.5), (218.5, 251.5), (215.5, 262.0), (156.5, 262.0)], 1.4)
    draw_pocket(fcs_pocket, pal.lower_recess, seam_w=0.75, rim_hi=pal.lower_hi, clip=m_lower)

    # Extended M-LOK slots along the long lower handguard (6 crisp military slots, zero pure black)
    mlok_spans = [
        (234.0, 258.0),
        (264.0, 288.0),
        (294.0, 318.0),
        (324.0, 348.0),
        (354.0, 376.0),
        (382.0, 403.5),
    ]
    for mx0, mx1 in mlok_spans:
        slot = rrect_pts(mx0, 253.8, mx1, 258.2, 1.0)
        paint_layer(canvas, pal.slot_void, np.minimum(m_lower, poly_mask(slot)))
        stroke_poly(canvas, [(mx0 + 1.0, 258.6), (mx1 - 1.0, 258.6)], pal.lower_hi, 0.55, closed=False, clip_mask=m_lower, opacity=0.45)

    # =========================================================================
    # 5. FORWARD-FOLDED BIPOD (1:1 exact length x=299.3..409.6, clean air gap!)
    # =========================================================================
    # Rail clamp block attached cleanly to handguard bottom (x=299.5..334.5, y=263.5..272.2)
    bp_clamp = rounded_poly([(299.5, 263.5), (334.5, 263.5), (334.5, 272.0), (303.5, 272.0), (299.5, 269.0)], 0.9)
    add_part(bp_clamp, stepped_block_v(263.8, 272.0, pal.bipod_hi, pal.bipod_mid, pal.bipod_bot), seam_w=0.85, material="metal")

    # Pivot hinge knuckle dropping cleanly to folded leg centerline (x=319.5..335.5, y=270.5..286.8)
    bp_hinge = rounded_poly([(320.0, 270.5), (334.5, 270.5), (336.0, 286.8), (322.5, 286.8)], 1.2)
    m_hinge = add_part(bp_hinge, stepped_block_v(270.5, 286.8, pal.bipod_hi, pal.bipod_mid, pal.bipod_bot), seam_w=0.85, material="metal")
    # Pivot pin detail
    paint_layer(canvas, pal.seam_dark, poly_mask(circle_pts(328.0, 281.5, 2.5)))
    paint_layer(canvas, pal.steel_hi, poly_mask(circle_pts(328.0, 281.5, 1.3)))

    # Forward-folded telescoping leg (x=334.0..396.5, y=278.5..286.6 -> 14.3px below handguard!)
    bp_leg_inner = rrect_pts(334.0, 279.2, 362.0, 286.2, 0.7)
    add_part(bp_leg_inner, stepped_cyl_v(279.2, 286.2, pal.bipod_hi, pal.bipod_mid, pal.bipod_bot), seam_w=0.8, material="metal")
    # Leg tension collar / spring ring at x=352..363
    bp_collar = rrect_pts(352.0, 278.2, 363.5, 287.2, 0.8)
    add_part(bp_collar, stepped_block_v(278.2, 287.2, pal.mount_hi, pal.mount_mid, pal.mount_bot), seam_w=0.8, material="metal")
    for cx in (355.0, 358.0, 361.0):
        stroke_poly(canvas, [(cx, 278.8), (cx, 286.6)], pal.seam_dark, 0.65, closed=False)

    # Outer main bipod leg sleeve (x=362.5..399.5, y=278.4..286.8)
    bp_leg_outer = rrect_pts(362.5, 278.4, 399.5, 286.8, 0.8)
    m_bpo = add_part(bp_leg_outer, stepped_cyl_v(278.4, 286.8, pal.bipod_hi, pal.bipod_mid, pal.bipod_bot), seam_w=0.85, material="metal")
    # Crisp DMS recessed horizontal lightening fuller along outer leg (clean at 64px & 4x)
    bp_fuller = rrect_pts(366.5, 281.4, 395.5, 284.2, 0.7)
    draw_pocket(bp_fuller, pal.slot_void, seam_w=0.6, rim_hi=pal.bipod_hi, clip=m_bpo)

    # Bipod rubber/steel chamfered footpad at front tip (x=398.5..409.6, y=277.5..287.8)
    bp_foot = rounded_poly(
        [(398.5, 277.5), (407.2, 277.5), (409.6, 279.6), (409.6, 285.2), (406.5, 287.8), (398.5, 287.8)],
        0.9,
    )
    add_part(bp_foot, stepped_block_v(277.8, 287.6, pal.rubber_hi, pal.rubber_mid, pal.rubber_bot), seam_w=0.85, material="polymer")

    # =========================================================================
    # 6. TWO-STAGE LARGE-CALIBER HELICAL-FLUTED SUPPRESSOR (x=404.9..494.8)
    # =========================================================================
    # Stage 1: Rear QD Locking Collar (x=405.0..425.5, y=242.0..264.2)
    qd_pts = rounded_poly(
        [(405.0, 243.5), (408.5, 242.0), (425.5, 242.0), (425.5, 264.2), (408.5, 264.2), (405.0, 262.7)],
        0.8,
    )
    m_qd = add_part(qd_pts, stepped_cyl_v(242.0, 264.2, pal.supp_collar_hi, pal.supp_collar_mid, pal.supp_collar_bot), seam_w=0.9, material="metal")
    # QD lock ring groove & indexing notches
    stroke_poly(canvas, [(410.5, 242.5), (410.5, 263.7)], pal.seam_dark, 0.9, closed=False, clip_mask=m_qd)
    stroke_poly(canvas, [(421.5, 242.5), (421.5, 263.7)], pal.seam_dark, 0.9, closed=False, clip_mask=m_qd)
    qd_slot = rrect_pts(413.5, 249.8, 418.8, 256.4, 0.8)
    paint_layer(canvas, pal.slot_void, np.minimum(m_qd, poly_mask(qd_slot)))

    # Stage 2: Main Two-Section Suppressor Body (x=425.0..494.8, y=241.6..264.5)
    supp_pts = rounded_poly(
        [
            (425.0, 241.6),
            (491.5, 241.6),
            (494.8, 244.0),
            (494.8, 262.1),
            (491.5, 264.5),
            (425.0, 264.5),
        ],
        [0.6, 0.8, 1.0, 1.0, 0.8, 0.6],
    )
    m_supp = add_part(supp_pts, stepped_cyl_v(241.6, 264.5, pal.supp_hi, pal.supp_mid, pal.supp_bot), seam_w=0.95, material="metal")

    # Section divider ring between mid expansion chamber (425..450) and front helical blast section (450..494.8)
    stroke_poly(canvas, [(450.2, 242.0), (450.2, 264.0)], pal.seam_dark, 1.15, closed=False, clip_mask=m_supp)
    stroke_poly(canvas, [(451.8, 242.2), (451.8, 263.8)], pal.supp_hi, 0.7, closed=False, clip_mask=m_supp, opacity=0.65)

    # Mid expansion chamber machined side flat (clean DMS architectural panel)
    mid_flat = rrect_pts(428.5, 247.5, 446.5, 258.5, 1.0)
    draw_pocket(mid_flat, pal.supp_bot, seam_w=0.75, rim_hi=pal.supp_hi, clip=m_supp)

    # Front Helical Diagonal Cooling Flutes (crisp DMS machined angled grooves `\` across x=452..491)
    flute_clip = np.minimum(m_supp, poly_mask(rrect_pts(452.2, 242.0, 491.2, 264.0, 0.5)))
    for fx in np.arange(444.0, 496.0, 5.6):
        p_top = (fx, 241.4)
        p_bot = (fx + 11.8, 264.8)
        stroke_poly(canvas, [p_top, p_bot], pal.supp_flute, 2.0, closed=False, clip_mask=flute_clip)
        stroke_poly(canvas, [(fx + 1.7, 241.4), (fx + 13.5, 264.8)], pal.supp_hi, 0.85, closed=False, clip_mask=flute_clip, opacity=0.70)

    # Muzzle crown step seam at front tip
    stroke_poly(canvas, [(491.2, 242.4), (491.2, 263.6)], pal.seam_dark, 0.9, closed=False, clip_mask=m_supp)

    # =========================================================================
    # 7. SIGNATURE TWO-TONE UPPER CARRY-HANDLE RAIL BRIDGE (x=139.4..351.8)
    # =========================================================================
    # Rear collar spacer bridging stock cheek saddle smoothly to upper receiver
    rear_collar = rrect_pts(135.5, 232.0, 144.0, 247.0, 0.5)
    add_part(rear_collar, stepped_block_v(232.0, 247.0, pal.steel_hi, pal.steel_mid, pal.steel_bot), seam_w=0.8, material="metal")

    # Monolithic upper bridge silhouette (angled front overhang at x=344..351.8)
    upper_pts = rounded_poly(
        [
            (142.0, 232.0),
            (152.0, 232.0),
            (154.5, 227.6),
            (351.8, 227.6),
            (344.2, 235.0),
            (344.2, 247.6),
            (142.0, 247.6),
        ],
        [0.8, 0.6, 0.7, 0.7, 0.9, 0.8, 0.7],
    )
    m_upper = add_part(upper_pts, stepped_block_v(227.6, 247.6, pal.upper_hi, pal.upper_mid, pal.upper_bot, 0.24, 0.72), seam_w=0.95, material="metal")

    # Continuous Top Picatinny Rail Teeth (x=155..350, y=225.4..228.4)
    rail_spine = rrect_pts(154.0, 226.8, 351.0, 228.8, 0.4)
    m_rsp = poly_mask(rail_spine)
    np.maximum(sil_mask, m_rsp, out=sil_mask)
    np.maximum(metal_mask, m_rsp, out=metal_mask)
    paint_layer(canvas, pal.upper_bot, m_rsp)

    for tx in np.arange(155.5, 347.5, 6.2):
        tooth = rrect_pts(tx, 225.2, tx + 3.8, 227.8, 0.35)
        mt = poly_mask(tooth)
        np.maximum(sil_mask, mt, out=sil_mask)
        np.maximum(metal_mask, mt, out=metal_mask)
        paint_layer(canvas, pal.upper_rail_hi, mt)

    # Lower CNC angled chamfer strip along upper bridge
    lower_chamfer = [(142.5, 242.6), (343.8, 242.6), (343.8, 247.4), (142.5, 247.4)]
    paint_layer(canvas, pal.upper_bot, np.minimum(m_upper, poly_mask(lower_chamfer)), opacity=0.82)
    stroke_poly(canvas, [(143.0, 242.5), (343.5, 242.5)], pal.upper_hi, 0.75, closed=False, clip_mask=m_upper, opacity=0.55)

    # Charging-handle slot on rear upper receiver (x=166..210, y=232.5..236.2)
    ch_slot = rrect_pts(166.0, 232.8, 210.0, 236.2, 0.9)
    paint_layer(canvas, pal.slot_void, np.minimum(m_upper, poly_mask(ch_slot)))
    ch_lug = rrect_pts(168.0, 233.2, 176.5, 235.8, 0.6)
    paint_layer(canvas, pal.steel_hi, poly_mask(ch_lug))

    # Front Carry-Bridge Weight-Reduction Cooling Slots (x=302..339)
    front_fuller = rounded_poly([(302.0, 231.5), (339.0, 231.5), (336.5, 235.2), (300.5, 235.2)], 0.8)
    draw_pocket(front_fuller, pal.upper_recess, seam_w=0.65, rim_hi=pal.upper_hi, clip=m_upper)
    for vx0, vx1 in ((302.5, 314.5), (318.0, 332.5)):
        vslot = rrect_pts(vx0, 237.6, vx1, 241.0, 0.8)
        paint_layer(canvas, pal.slot_void, np.minimum(m_upper, poly_mask(vslot)))

    # Micro Red-White Tactical Geometric Index Mark (integrated in lighting, echoing LingxingBR)
    red_mark = [(205.5, 250.2), (208.8, 250.2), (207.2, 255.2), (203.9, 255.2)]
    white_dot = rrect_pts(209.6, 252.8, 212.2, 255.2, 0.35)
    paint_layer(canvas, pal.mark_red, poly_mask(red_mark))
    paint_layer(canvas, pal.mark_white, poly_mask(white_dot))

    # Signature Long Chamfered Transparent Cutout Window under Carry-Handle Bridge
    # (x=223.5..293.0, y=230.6..240.6 -> 10.0px tall so pure transparent daylight stays crisp at 64px!)
    carry_hole = rounded_poly(
        [
            (223.5, 230.6),
            (291.5, 230.6),
            (294.0, 233.5),
            (290.5, 240.6),
            (226.5, 240.6),
            (222.5, 233.5),
        ],
        [1.2, 1.2, 1.2, 1.4, 1.4, 1.2],
    )
    np.maximum(hole_mask, poly_mask(carry_hole), out=hole_mask)

    # =========================================================================
    # 8. CANTILEVER HIGH SCOPE MOUNT & MATTE BURNT-BRONZE DMR VARIABLE SCOPE
    # =========================================================================
    # Rail clamp base sitting cleanly on Picatinny rail (x=179.0..238.0, y=222.6..226.8)
    m_base_pts = rounded_poly(
        [(179.0, 222.6), (238.0, 222.6), (238.0, 226.8), (179.0, 226.8)],
        0.7,
    )
    m_mbase = add_part(m_base_pts, stepped_block_v(222.6, 226.8, pal.mount_hi, pal.mount_mid, pal.mount_bot), seam_w=0.8, material="metal")
    stroke_poly(canvas, [(182.0, 224.7), (235.0, 224.7)], pal.seam_dark, 0.75, closed=False, clip_mask=m_mbase)

    # Cantilever riser bridge supporting rear & front scope rings (x=181.5..238.0, y=210.0..223.2)
    cant_pts = rounded_poly(
        [(181.5, 223.0), (185.5, 210.0), (238.0, 210.0), (238.0, 223.0)],
        0.8,
    )
    add_part(cant_pts, stepped_block_v(210.0, 223.0, pal.mount_hi, pal.mount_mid, pal.mount_bot), seam_w=0.85, material="metal")

    # Punch crisp transparent window under cantilever mount (x=196.2..227.8, y=212.0..222.6 -> 10.6px tall!)
    mount_hole = rrect_pts(196.2, 212.0, 227.8, 222.6, 1.1)
    np.maximum(hole_mask, poly_mask(mount_hole), out=hole_mask)

    # DMR Variable Scope Body (centered vertically around y=203.7, x=142.5..254.0)
    scope_pts = [
        (142.5, 194.3),
        (182.0, 194.3),
        (188.0, 196.7),
        (234.0, 196.7),
        (238.5, 195.1),
        (254.0, 195.1),
        (254.0, 212.3),
        (238.5, 212.3),
        (234.0, 210.7),
        (188.0, 210.7),
        (182.0, 213.1),
        (142.5, 213.1),
    ]
    m_scope = add_part(
        scope_pts,
        stepped_cyl_v(194.3, 213.1, pal.scope_hi, pal.scope_mid, pal.scope_bot),
        seam_w=0.9,
        material="metal",
    )

    # Ocular diopter & objective bronze trim rings
    stroke_poly(canvas, [(149.5, 194.8), (149.5, 212.6)], pal.scope_trim, 0.9, closed=False, clip_mask=m_scope, opacity=0.75)
    stroke_poly(canvas, [(250.8, 195.6), (250.8, 211.8)], pal.scope_trim, 0.9, closed=False, clip_mask=m_scope, opacity=0.75)

    # Matte Charcoal Magnification Zoom Ring on Ocular Bell (x=153.5..176.0)
    zoom_pts = rrect_pts(153.5, 193.7, 176.0, 213.7, 0.9)
    m_zoom = add_part(zoom_pts, stepped_cyl_v(193.7, 213.7, pal.mount_hi, pal.mount_mid, pal.mount_bot), seam_w=0.85, material="metal")
    for zy in (198.0, 201.7, 205.5, 209.3):
        stroke_poly(canvas, [(156.0, zy), (168.5, zy)], pal.seam_dark, 0.75, closed=False, clip_mask=m_zoom)

    # Dual High Scope Rings (x=185.5..196.5 and x=226.5..237.5) with top clamp bosses
    for rx0, rx1 in ((185.5, 196.5), (226.5, 237.5)):
        r_pts = rrect_pts(rx0, 193.1, rx1, 214.1, 0.9)
        m_ring = add_part(r_pts, stepped_cyl_v(193.1, 214.1, pal.mount_hi, pal.mount_mid, pal.mount_bot), seam_w=0.85, material="metal")
        add_part(rrect_pts(rx0 + 0.8, 191.1, rx0 + 4.2, 193.7, 0.5), pal.mount_hi, seam_w=0.7, material="metal")
        add_part(rrect_pts(rx1 - 4.2, 191.1, rx1 - 0.8, 193.7, 0.5), pal.mount_hi, seam_w=0.7, material="metal")
        stroke_poly(canvas, [(rx0 + 1.2, 209.7), (rx1 - 1.2, 209.7)], pal.seam_dark, 0.8, closed=False, clip_mask=m_ring)

    # Central Elevation Turret (tall, crisp marked tactical turret at x=204.2..218.8, y=186.3..197.3)
    turret_pts = rrect_pts(204.2, 186.3, 218.8, 197.3, 1.2)
    add_part(turret_pts, stepped_cyl_v(186.3, 197.3, pal.scope_turret_hi, pal.scope_turret_mid, pal.scope_turret_bot), seam_w=0.85, material="metal")
    # Knurled upper cap & laser-etched graduation vernier band
    for kx in (206.5, 209.5, 212.5, 215.5):
        stroke_poly(canvas, [(kx, 187.1), (kx, 191.1)], pal.seam_dark, 0.65, closed=False)
    vernier = rrect_pts(205.2, 192.7, 217.8, 195.9, 0.35)
    paint_layer(canvas, (176, 178, 180), poly_mask(vernier))
    for vx in (207.5, 210.0, 212.5, 215.0):
        stroke_poly(canvas, [(vx, 192.9), (vx, 195.7)], pal.seam_dark, 0.6, closed=False)

    # Center Saddle & Circular Side Windage/Parallax Turret Dial
    saddle = rrect_pts(202.8, 196.1, 220.2, 211.9, 1.4)
    m_sad = poly_mask(saddle)
    np.maximum(metal_mask, m_sad, out=metal_mask)
    paint_layer(canvas, pal.scope_turret_bot, m_sad)
    stroke_poly(canvas, saddle, pal.seam_dark, 0.85, closed=True)

    dial_cx, dial_cy = 211.5, 203.9
    paint_layer(canvas, pal.seam_dark, poly_mask(circle_pts(dial_cx, dial_cy, 6.8)))
    paint_layer(canvas, (176, 178, 180), poly_mask(circle_pts(dial_cx, dial_cy, 5.5)))
    paint_layer(canvas, pal.scope_turret_mid, poly_mask(circle_pts(dial_cx, dial_cy, 4.1)))

    # =========================================================================
    # 9. PUNCH TRUE TRANSPARENT CUTOUTS & ADD FINE-OUTLINE CURVED TRIGGER
    # =========================================================================
    hole_bin = hole_mask >= 128
    canvas[hole_bin] = 0.0
    sil_mask = np.minimum(sil_mask, 255 - hole_mask)
    metal_mask[hole_bin] = 0
    polymer_mask[hole_bin] = 0

    # Curved steel trigger blade inside trigger guard (fine_sil_mask keeps guard window 1 clean hole)
    trig_pts = (
        [(191.2, 267.0), (194.8, 267.0)]
        + bezier_quad((194.8, 267.0), (192.6, 271.2), (194.8, 275.2), steps=10)[1:]
        + [(192.2, 275.7)]
        + bezier_quad((192.2, 275.7), (189.5, 271.5), (191.2, 267.0), steps=10)[1:]
    )
    m_trig = poly_mask(trig_pts)
    np.maximum(fine_sil_mask, m_trig, out=fine_sil_mask)
    np.maximum(metal_mask, m_trig, out=metal_mask)
    paint_layer(canvas, stepped_block_v(267.0, 277.4, pal.steel_hi, pal.steel_mid, pal.steel_bot), m_trig)
    stroke_poly(canvas, trig_pts, pal.seam_dark, 0.7, closed=True)

    # =========================================================================
    # 10. SUBTLE DETERMINISTIC BEAD-BLAST / POLYMER MICRO-GRAIN
    # =========================================================================
    metal_grain = make_band_grain(seed=88201, grid_size=512, strength=1.15)
    poly_grain = make_band_grain(seed=88207, grid_size=896, strength=1.25)
    m_met_f = (metal_mask[DT_Y0:DT_Y1, :].astype(np.float32) / 255.0)[:, :, None]
    m_pol_f = (polymer_mask[DT_Y0:DT_Y1, :].astype(np.float32) / 255.0)[:, :, None]
    canvas[DT_Y0:DT_Y1, :, :] = np.clip(
        canvas[DT_Y0:DT_Y1, :, :] + metal_grain * m_met_f + poly_grain * m_pol_f,
        24.0,  # Hard floor: guarantees zero internal pure-black pixels!
        255.0,
    )
    # Restore exact zero on background/holes after floor clamp
    vis_mask = np.maximum(sil_mask, fine_sil_mask)
    canvas[DT_Y0:DT_Y1, :, :] *= (vis_mask[DT_Y0:DT_Y1, :] >= 128)[:, :, None].astype(np.float32)

    # =========================================================================
    # 11. SINGLE-LAYER EDT PURE-BLACK OUTLINE & BLACK-MATTED 8x8 DOWNSAMPLE
    # =========================================================================
    OUTLINE_OUTER = 3.7  # Crisp DMS/RimWorld outer black stroke (target 3.4-4.0px)
    OUTLINE_INNER = 1.65  # Clean inner cutout stroke (keeps all 3 windows open at 64px)
    OUTLINE_FINE = 1.35   # Fine trigger blade outline (never bridges bottom guard)
    aa_half = 0.45

    solid_band = sil_mask[DT_Y0:DT_Y1, :] >= 128
    fine_band = fine_sil_mask[DT_Y0:DT_Y1, :] >= 128
    all_inside = solid_band | fine_band
    filled_band = solid_band | (hole_mask[DT_Y0:DT_Y1, :] >= 128)

    dist_in_all = distance_transform_edt(all_inside) / K
    dist_ext = distance_transform_edt(~filled_band) / K
    dist_in_hole = distance_transform_edt(hole_mask[DT_Y0:DT_Y1, :] >= 128) / K
    dist_out_fine = distance_transform_edt(~fine_band) / K

    inner_ink = np.zeros((SS, SS), dtype=np.float32)
    inner_ink[DT_Y0:DT_Y1, :] = np.clip((dist_in_all - 0.35) / 0.35, 0.0, 1.0)

    alpha_f = np.zeros((SS, SS), dtype=np.float32)
    alpha_ext = np.clip((OUTLINE_OUTER + aa_half - dist_ext) / (2.0 * aa_half), 0.0, 1.0)
    alpha_hole = np.clip((OUTLINE_INNER + aa_half - dist_in_hole) / (2.0 * aa_half), 0.0, 1.0)
    alpha_fine = np.clip((OUTLINE_FINE + aa_half - dist_out_fine) / (2.0 * aa_half), 0.0, 1.0)

    hole_raw = hole_mask[DT_Y0:DT_Y1, :] >= 128
    alpha_f[DT_Y0:DT_Y1, :] = np.where(hole_raw, np.maximum(alpha_hole, alpha_fine), alpha_ext)

    sil_a = (vis_mask.astype(np.float32) / 255.0) * inner_ink
    rgb_ss = np.clip(np.round(canvas * sil_a[:, :, None]), 0, 255).astype(np.uint8)
    a_ss = np.clip(np.round(alpha_f * 255.0), 0, 255).astype(np.uint8)

    out_rgb = np.array(
        Image.fromarray(rgb_ss, mode="RGB").resize((OUT_SIZE, OUT_SIZE), Image.Resampling.LANCZOS),
        dtype=np.uint8,
    )
    out_a = cv2.resize(a_ss, (OUT_SIZE, OUT_SIZE), interpolation=cv2.INTER_AREA)

    # Strict RimWorld black-matted AA hard invariant: zero non-black pixels where alpha < 255
    out_rgb[out_a < 255] = 0
    body_512 = cv2.resize(vis_mask, (OUT_SIZE, OUT_SIZE), interpolation=cv2.INTER_AREA) >= 240
    return Image.fromarray(np.dstack([out_rgb, out_a]), mode="RGBA"), body_512


# ---------------------------------------------------------------------------
# Hard Automated Pixel & Topology QA
# ---------------------------------------------------------------------------


def inspect_texture(name: str, im: Image.Image, body_mask: np.ndarray | None = None) -> dict:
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

    # Interior pure-black check: painted firearm body pixels (eroded 1px from outline join) must have zero pure black
    if body_mask is not None:
        inner_body = cv2.erode(body_mask.astype(np.uint8), np.ones((3, 3), np.uint8), iterations=1) > 0
        internal_pure_black = int((inner_body & (rgb.max(axis=2) <= 5)).sum())
    else:
        dist_from_bg = distance_transform_edt(a == 255)
        internal_pure_black = int(((a == 255) & (dist_from_bg > 6.5) & (rgb.max(axis=2) <= 5)).sum())

    mask_int = (a == 255) & (rgb.max(axis=2) >= 20)
    p10 = np.percentile(rgb[mask_int], 10, axis=0).astype(int).tolist()
    p50 = np.percentile(rgb[mask_int], 50, axis=0).astype(int).tolist()
    p90 = np.percentile(rgb[mask_int], 90, axis=0).astype(int).tolist()

    report = {
        "name": name,
        "size": [w, h],
        "mode": im.mode,
        "bbox_alpha_gt_0": [x0, y0, x1, y1],
        "bbox_wh": [bw, bh],
        "canvas_fill_pct": [round(bw / w * 100.0, 2), round(bh / h * 100.0, 2)],
        "margins_l_r_t_b": [x0, w - 1 - x1, y0, h - 1 - y1],
        "centroid_xy": [round(cx, 2), round(cy, 2)],
        "opaque_px": opaque_px,
        "semi_aa_px": semi_px,
        "trans_rgb_nonzero": trans_nz,
        "semi_nonblack": semi_nz,
        "internal_pure_black_px": internal_pure_black,
        "connected_components_solid": int(cc_solid - 1),
        "connected_components_any": int(cc_any - 1),
        "transparent_regions": int(bg_cc - 1),
        "interior_rgb_p10_p50_p90": [p10, p50, p90],
    }
    if trans_nz != 0 or semi_nz != 0:
        raise ValueError(f"{name} failed RimWorld black-matted AA invariant: {report}")
    if internal_pure_black != 0:
        raise ValueError(f"{name} failed zero-internal-pure-black invariant: {report}")
    if int(cc_solid - 1) != 1 or int(cc_any - 1) != 1:
        raise ValueError(f"{name} failed single-connected-foreground invariant: {report}")
    return report


# ---------------------------------------------------------------------------
# Verification Sheets (4 required sheets)
# ---------------------------------------------------------------------------


def build_showcase(textures: dict[str, Image.Image], out_path: Path) -> None:
    W, H = 1660, 1080
    sheet = Image.new("RGBA", (W, H), (26, 28, 32, 255))
    d = ImageDraw.Draw(sheet)
    d.text((24, 14), "AyameICCT Lingyue (QBU-88 LingYun DMR) - 3-Scheme Showcase & In-Game Zoom Readability", fill=(238, 240, 244, 255))

    schemes = [
        ("Lingyue_Standard (Primary Two-Tone)", textures["Lingyue_Standard"]),
        ("Lingyue_TacticalBlack (DMS Black Iron)", textures["Lingyue_TacticalBlack"]),
        ("Lingyue_OliveTactical (Olive + Black Iron)", textures["Lingyue_OliveTactical"]),
    ]
    bgs = [
        ("Light UI (#D8DCE0)", (216, 220, 224, 255), (24, 26, 30, 255)),
        ("RimWorld Soil (#5C5846)", (92, 88, 70, 255), (242, 240, 230, 255)),
        ("Dark UI (#202226)", (32, 34, 38, 255), (232, 234, 238, 255)),
    ]

    col_w = 524
    row_h = 200
    for r_idx, (s_lbl, im) in enumerate(schemes):
        crop = im.crop(im.getbbox())
        y0 = 46 + r_idx * (row_h + 16)
        for c_idx, (bg_lbl, bg_col, txt_col) in enumerate(bgs):
            x0 = 24 + c_idx * (col_w + 20)
            d.rounded_rectangle([x0, y0, x0 + col_w, y0 + row_h], radius=6, fill=bg_col, outline=(96, 100, 108, 255))
            d.text((x0 + 10, y0 + 8), f"{s_lbl}  |  {bg_lbl}", fill=txt_col)
            px = x0 + (col_w - crop.width) // 2
            py = y0 + 26 + (row_h - 32 - crop.height) // 2
            sheet.alpha_composite(crop, (px, py))

    # Bottom band: 144px / 96px / 64px in-game readability across all 3 schemes on soil + light UI
    y_bot = 702
    bh = 354
    d.rounded_rectangle([24, y_bot, W - 24, y_bot + bh], radius=6, fill=(84, 88, 68, 255), outline=(112, 118, 96, 255))
    d.rectangle([W // 2, y_bot + 30, W - 25, y_bot + bh - 1], fill=(214, 218, 222, 255))
    d.text((38, y_bot + 8), "In-Game Scale Readability: 144px / 96px / 64px (Left: RimWorld Soil, Right: Light UI)", fill=(242, 240, 228, 255))

    for half_idx, base_x in enumerate((40, W // 2 + 24)):
        txt_c = (240, 238, 226, 255) if half_idx == 0 else (24, 26, 30, 255)
        for s_idx, (s_lbl, im) in enumerate(schemes):
            ry = y_bot + 42 + s_idx * 102
            short_name = s_lbl.split(" ")[0]
            d.text((base_x, ry + 34), short_name, fill=txt_c)
            cx = base_x + 165
            for sz in (144, 96, 64):
                th = im.resize((sz, sz), Image.Resampling.LANCZOS)
                tc = th.crop(th.getbbox())
                sheet.alpha_composite(tc, (cx, ry + (84 - tc.height) // 2))
                d.text((cx, ry + 78), f"{sz}px", fill=txt_c)
                cx += sz + 42

    sheet.convert("RGB").save(out_path, format="PNG")


def build_closeups(im: Image.Image, out_path: Path) -> None:
    W, H = 1600, 960
    sheet = Image.new("RGBA", (W, H), (26, 28, 32, 255))
    d = ImageDraw.Draw(sheet)
    d.text((24, 14), "Lingyue_Standard - 4x Nearest-Neighbor Detail Closeups (Split Dark/Light Backing)", fill=(238, 240, 244, 255))

    crops = [
        ("1. Helical Suppressor & M-LOK Front", (394, 226, 504, 286)),
        ("2. Forward-Folded Bipod & Separation Gap", (292, 244, 418, 302)),
        ("3. Carry-Handle Hollow Window & Vents", (214, 214, 358, 266)),
        ("4. Burnt-Bronze DMR Scope & Hollow Mount", (136, 178, 262, 236)),
        ("5. Rear 3-Rib Mag, Grip & Trigger Window", (86, 252, 220, 332)),
    ]
    # 2x3 grid (5 panels + 1 full-length 1.5x overview in slot 6)
    pw, ph = 506, 434
    for idx, (lbl, box) in enumerate(crops):
        col = idx % 3
        row = idx // 3
        x0 = 24 + col * (pw + 17)
        y0 = 48 + row * (ph + 18)
        d.rounded_rectangle([x0, y0, x0 + pw, y0 + ph], radius=6, fill=(68, 72, 78, 255), outline=(110, 114, 122, 255))
        d.rectangle([x0 + pw // 2, y0 + 28, x0 + pw - 2, y0 + ph - 2], fill=(214, 218, 222, 255))
        d.text((x0 + 10, y0 + 8), lbl, fill=(242, 244, 248, 255))
        sub = im.crop(box)
        scale = min((pw - 24) // sub.width, (ph - 44) // sub.height, 4)
        scale = max(scale, 3)
        z = sub.resize((sub.width * scale, sub.height * scale), Image.Resampling.NEAREST)
        sheet.alpha_composite(z, (x0 + (pw - z.width) // 2, y0 + 30 + (ph - 34 - z.height) // 2))

    # Slot 6: Alpha mask visualization (white = opaque, cyan = semi-AA, dark = transparent)
    x0 = 24 + 2 * (pw + 17)
    y0 = 48 + 1 * (ph + 18)
    d.rounded_rectangle([x0, y0, x0 + pw, y0 + ph], radius=6, fill=(20, 22, 26, 255), outline=(110, 114, 122, 255))
    d.text((x0 + 10, y0 + 8), "6. Alpha Silhouette & Clean Cutout Windows", fill=(242, 244, 248, 255))
    arr = np.array(im)
    a = arr[:, :, 3]
    vis = np.zeros((OUT_SIZE, OUT_SIZE, 3), dtype=np.uint8)
    vis[a == 255] = (232, 234, 238)
    vis[(a > 0) & (a < 255)] = (70, 210, 235)
    vis[a == 0] = (28, 30, 36)
    alpha_im = Image.fromarray(vis, mode="RGB").crop((8, 170, 504, 342))
    alpha_sc = alpha_im.resize((pw - 20, int((pw - 20) * alpha_im.height / alpha_im.width)), Image.Resampling.NEAREST)
    sheet.paste(alpha_sc, (x0 + 10, y0 + 30 + (ph - 34 - alpha_sc.height) // 2))

    sheet.convert("RGB").save(out_path, format="PNG")


def build_ortho_overlay(im: Image.Image, out_path: Path) -> None:
    if not ORTHO_RIGHT_REF.exists():
        return
    ref = Image.open(ORTHO_RIGHT_REF).convert("RGB")
    rarr = np.array(ref)
    roi = rarr[340:790, 68:1610]
    mask = roi.mean(axis=2) > 16
    mask[410:, 690:920] = False
    ys, xs = np.where(mask)
    rx0, rx1 = xs.min() + 68, xs.max() + 68
    ry0, ry1 = ys.min() + 340, ys.max() + 340
    gw, gh = rx1 - rx0 + 1, ry1 - ry0 + 1

    # Align ref into 512x512 inner space matching our generator (TARGET_W=478.0)
    target_w = 478.0
    scale = target_w / gw
    tw, th = int(round(gw * scale)), int(round(gh * scale))
    ox = int(round((512 - tw) / 2.0))
    oy = int(round((512 - th) / 2.0))

    ref_crop = ref.crop((rx0, ry0, rx1 + 1, ry1 + 1)).resize((tw, th), Image.Resampling.LANCZOS)
    ref_512 = Image.new("RGB", (512, 512), (10, 12, 15))
    ref_512.paste(ref_crop, (ox, oy))

    # Crop vertical band y=[170..344] -> 512x174, display at 2x (1024x348)
    band = (0, 170, 512, 344)
    r_b = ref_512.crop(band)
    g_on_blk = Image.new("RGBA", (512, 512), (10, 12, 15, 255))
    g_on_blk.alpha_composite(im)
    g_b = g_on_blk.convert("RGB").crop(band)

    blend = Image.blend(r_b, g_b, 0.52)

    # Edge contour comparison: Red = Reference Silhouette, Cyan = Generated Alpha Silhouette
    rm = (np.array(r_b).mean(axis=2) > 16).astype(np.uint8) * 255
    gm = (np.array(im.crop(band))[:, :, 3] >= 128).astype(np.uint8) * 255
    r_edge = cv2.Canny(rm, 50, 150) > 0
    g_edge = cv2.Canny(gm, 50, 150) > 0
    edge_img = np.array(r_b).copy() // 2
    edge_img[r_edge] = (255, 70, 70)
    edge_img[g_edge] = (60, 235, 255)
    edge_img[r_edge & g_edge] = (140, 255, 140)
    edge_pil = Image.fromarray(edge_img, mode="RGB")

    W, H = 1072, 1540
    sheet = Image.new("RGB", (W, H), (22, 24, 28))
    d = ImageDraw.Draw(sheet)
    d.text((24, 14), "1:1 Orthographic Silhouette Alignment Proof (03_lingyue_ortho_right.png vs Lingyue_Standard)", fill=(238, 240, 244))

    panels = [
        ("A. Original Reference (03_lingyue_ortho_right.png mapped 1:1 to 512px inner bbox)", r_b),
        ("B. Generated Procedural Vector Sprite (Lingyue_Standard.png, 512px)", g_b),
        ("C. 50/50 Alpha Blend Overlay (Reference + Generated)", blend),
        ("D. Contour Edge Overlay (Red = Ref, Cyan = Generated, Green = Exact Match)", edge_pil),
    ]
    for i, (lbl, p_im) in enumerate(panels):
        y0 = 44 + i * 372
        d.text((24, y0), lbl, fill=(224, 228, 234))
        scaled = p_im.resize((1024, 348), Image.Resampling.NEAREST)
        sheet.paste(scaled, (24, y0 + 20))

    sheet.save(out_path, format="PNG")


def build_family_dms_lineup(textures: dict[str, Image.Image], out_path: Path) -> None:
    items: list[tuple[str, Image.Image]] = [
        ("Lingyue_Standard (NEW)", textures["Lingyue_Standard"]),
        ("Lingyue_TacticalBlack (NEW)", textures["Lingyue_TacticalBlack"]),
        ("Lingyue_OliveTactical (NEW)", textures["Lingyue_OliveTactical"]),
    ]
    if LINGXING_REF.exists():
        items.append(("LingxingBR (Sister Rifle)", Image.open(LINGXING_REF).convert("RGBA")))
    for lbl, p in DMS_REF_LIST:
        if p.exists():
            items.append((f"{lbl} (DMS Ref)", Image.open(p).convert("RGBA")))

    cols = 2
    rows = math.ceil(len(items) / cols)
    cell_w, cell_h = 620, 224
    W = 48 + cols * cell_w + (cols - 1) * 20
    H = 64 + rows * cell_h + (rows - 1) * 14
    sheet = Image.new("RGBA", (W, H), (24, 26, 30, 255))
    d = ImageDraw.Draw(sheet)
    d.text((24, 16), "1:1 Family & DMS Original Weapon Style Lineup (Left Half: Light UI, Right Half: RimWorld Soil)", fill=(240, 242, 246, 255))

    for idx, (lbl, im) in enumerate(items):
        c = idx % cols
        r = idx // cols
        x0 = 24 + c * (cell_w + 20)
        y0 = 48 + r * (cell_h + 14)
        # Split background: left light UI, right RimWorld soil
        d.rounded_rectangle([x0, y0, x0 + cell_w, y0 + cell_h], radius=6, fill=(214, 218, 222, 255), outline=(100, 104, 112, 255))
        d.rectangle([x0 + cell_w // 2, y0 + 26, x0 + cell_w - 2, y0 + cell_h - 2], fill=(92, 88, 70, 255))
        hdr_bg = (42, 54, 68, 255) if "(NEW)" in lbl else (38, 40, 46, 255)
        d.rectangle([x0 + 1, y0 + 1, x0 + cell_w - 1, y0 + 26], fill=hdr_bg)
        d.text((x0 + 10, y0 + 6), lbl, fill=(242, 244, 248, 255))

        crop = im.crop(im.getbbox())
        px = x0 + (cell_w - crop.width) // 2
        py = y0 + 28 + (cell_h - 32 - crop.height) // 2
        sheet.alpha_composite(crop, (px, py))

    sheet.convert("RGB").save(out_path, format="PNG")


def save_png(im: Image.Image, path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, format="PNG")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate deterministic Lingyue RimWorld DMR textures.")
    parser.add_argument("--out-dir", type=Path, default=SCRIPT_DIR, help="Output root directory")
    parser.add_argument("--textures-only", action="store_true", help="Generate only the 3 formal 512x512 PNGs (no ref files needed)")
    args = parser.parse_args()

    out_dir: Path = args.out_dir
    final_dir = out_dir / "final"
    final_dir.mkdir(parents=True, exist_ok=True)

    textures: dict[str, Image.Image] = {}
    metrics: dict[str, dict] = {}

    for key, pal in PALETTES.items():
        im, body_mask = build_lingyue(pal)
        rep = inspect_texture(key, im, body_mask)
        out_p = final_dir / f"{key}.png"
        rep["sha256"] = save_png(im, out_p)
        rep["path"] = str(out_p)
        textures[key] = im
        metrics[key] = rep

    if not args.textures_only:
        build_showcase(textures, out_dir / "lingyue_showcase.png")
        build_closeups(textures["Lingyue_Standard"], out_dir / "lingyue_closeups.png")
        build_ortho_overlay(textures["Lingyue_Standard"], out_dir / "lingyue_ortho_overlay.png")
        build_family_dms_lineup(textures, out_dir / "lingyue_family_dms_lineup.png")
        (out_dir / "texture_metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")

    print(json.dumps(metrics, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
