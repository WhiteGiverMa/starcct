"""Deterministic DMS-grade hard-planar vector sprite generator for StarCCT's
Mechanoid Semi-Automatic Anti-Materiel Weapon Family in 3 Calibers
(12.7mm, 14.5mm, 20x102mm) across 2 Structural Configurations:

  1. Series A — Bullpup Anti-Materiel Battle Rifle (`Bullpup_*`):
     - MWM (12.7mm), MWH (14.5mm), MWSAC (20x102mm) handheld bullpup variants.

  2. Series B — Grip-less Mechanoid Body-Integrated Receiver Gun (`Integrated_*`):
     - Mounted MWM (12.7mm), Mounted MWH (14.5mm), Mounted MWSAC (20x102mm).

Exports per (Config, Caliber, Livery) — 6 x 3 = 18 sets:
  - Full (`MechAMR_{cfg}_{cal}_{liv}.png`): Unified silhouette for ground/UI/workbench.
  - Chassis (`MechAMR_{cfg}_{cal}_{liv}_Chassis.png`): Static receiver, magazine,
    grip/trunnion, perforated shroud, collars, rail, scope + piggyback FCS.
  - Barrel (`MechAMR_{cfg}_{cal}_{liv}_Barrel.png`): Recoiling heavy barrel +
    muzzle brake with a 28px solid breech sleeve extending backwards into the
    shroud interior so GM6 Lynx long-recoil travel never exposes any gap.

Formal 512x512 RGBA PNGs are deployed to:
  G:\\dev\\starcct\\Textures\\Things\\Item\\Equipment\\WeaponRanged\\MechAMR\\
All PNGs enforce strict black-matted AA (`trans_rgb_nonzero == 0`, `semi_nonblack == 0`).
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import distance_transform_edt

REPO_ROOT = Path(r"G:\dev\starcct")
OUT_ROOT = REPO_ROOT / "Assets" / "draft" / "bullpup_amr_family"
ARCHIVAL_DIR = OUT_ROOT / "1024"
RUNTIME_PREVIEW_DIR = OUT_ROOT / "512"
FORMAL_TEX_DIR = REPO_ROOT / "Textures" / "Things" / "Item" / "Equipment" / "WeaponRanged" / "MechAMR"

REF_AWR = REPO_ROOT / r"Ref\DMS-Core\1.7\Textures\Things\Weapons\DMS_AntiWalkerRifle.png"
REF_AMR = REPO_ROOT / r"Ref\DMS-Core\1.7\Textures\Things\Weapons\DMS_AntiMaterialRifle.png"
REF_AC = REPO_ROOT / r"Ref\DMS-Core\1.7\Textures\Things\Weapons\DMS_Autocannon.png"
REF_DRAGOON_DMR = REPO_ROOT / r"Ref\DMS-MobileDragoon\Textures\Things\Weapons\DMS_Dragoon_DMR.png"

OUT_SIZE = 1024
PREVIEW_SIZE = 512
SS = 2048
K = SS / OUT_SIZE  # 2.0

CALIBERS = ("127mm", "145mm", "20mm")
CONFIGS = ("Bullpup", "Integrated")
LIVERIES = ("BlackIron", "DesertTan", "MilitaryOlive")

# GM6 Lynx long-recoil travel in 1024-design pixels (matches C# maxRecoilFraction = px / 1024.0)
RECOIL_TRAVEL_1024 = {
    "127mm": 96.0,   # 0.09375
    "145mm": 112.0,  # 0.109375
    "20mm": 120.0,   # 0.1171875
}
BREECH_EXTENSION_1024 = 28.0
OPTIC_MODE = "all"  # "all" (default: full scope + piggyback FCS), "bullpup", or "none"


def scale_rgb(rgb: tuple[int, int, int], f: float) -> tuple[int, int, int]:
    return (
        max(0, min(255, int(round(rgb[0] * f)))),
        max(0, min(255, int(round(rgb[1] * f)))),
        max(0, min(255, int(round(rgb[2] * f)))),
    )


def _S(pts, k: float = K) -> np.ndarray:
    arr = np.asarray(pts, dtype=np.float64) * k * 16.0
    return np.round(arr).astype(np.int32)


def _mask_roi(m: np.ndarray, pad: int = 0) -> tuple[int, int, int, int] | None:
    ys_any = np.any(m > 0, axis=1)
    if not np.any(ys_any):
        return None
    xs_any = np.any(m > 0, axis=0)
    y0 = max(0, int(np.argmax(ys_any)) - pad)
    y1 = min(SS, int(SS - np.argmax(ys_any[::-1])) + pad)
    x0 = max(0, int(np.argmax(xs_any)) - pad)
    x1 = min(SS, int(SS - np.argmax(xs_any[::-1])) + pad)
    return x0, y0, x1, y1


def poly_mask(pts) -> np.ndarray:
    m = np.zeros((SS, SS), dtype=np.uint8)
    cv2.fillPoly(m, [_S(pts, K)], 255, lineType=cv2.LINE_AA, shift=4)
    return m


def circle_mask(cx: float, cy: float, r: float) -> np.ndarray:
    m = np.zeros((SS, SS), dtype=np.uint8)
    cv2.circle(
        m,
        (int(round(cx * K * 16.0)), int(round(cy * K * 16.0))),
        max(1, int(round(r * K * 16.0))),
        255,
        thickness=-1,
        lineType=cv2.LINE_AA,
        shift=4,
    )
    return m


def rect_pts(x0: float, y0: float, x1: float, y1: float):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def machined_box_pts(
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    c_tl: float = 0.0,
    c_tr: float = 0.0,
    c_br: float = 0.0,
    c_bl: float = 0.0,
):
    lim = min(abs(x1 - x0) * 0.48, abs(y1 - y0) * 0.48)
    tl = min(c_tl, lim)
    tr = min(c_tr, lim)
    br = min(c_br, lim)
    bl = min(c_bl, lim)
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


def chamfer_rect_pts(x0: float, y0: float, x1: float, y1: float, c: float):
    return machined_box_pts(x0, y0, x1, y1, c, c, c, c)


def fill_flat(canvas: np.ndarray, mask_u8: np.ndarray, color: tuple[int, int, int], opacity: float = 1.0):
    box = _mask_roi(mask_u8)
    if box is None:
        return
    x0, y0, x1, y1 = box
    a = ((mask_u8[y0:y1, x0:x1].astype(np.float32) / 255.0) * opacity)[:, :, None]
    col = np.array(color, dtype=np.float32)[None, None, :]
    sub = canvas[y0:y1, x0:x1]
    sub[:] = sub * (1.0 - a) + col * a


def stroke_line(
    canvas: np.ndarray,
    pts,
    color: tuple[int, int, int],
    width_design: float,
    closed: bool = False,
    clip_mask: np.ndarray | None = None,
):
    if width_design <= 0:
        return
    m = np.zeros((SS, SS), dtype=np.uint8)
    px_w = max(1, int(round(width_design * K)))
    cv2.polylines(m, [_S(pts, K)], isClosed=closed, color=255, thickness=px_w, lineType=cv2.LINE_AA, shift=4)
    if clip_mask is not None:
        m = np.minimum(m, clip_mask)
    fill_flat(canvas, m, color)


def punch_hole(canvas: np.ndarray, sil: np.ndarray, hole_mask: np.ndarray):
    box = _mask_roi(hole_mask)
    if box is None:
        return
    x0, y0, x1, y1 = box
    hm = hole_mask[y0:y1, x0:x1]
    keep = (255 - hm).astype(np.float32) / 255.0
    canvas[y0:y1, x0:x1] *= keep[:, :, None]
    sil[y0:y1, x0:x1] = np.minimum(sil[y0:y1, x0:x1], 255 - hm)


def paint_part(
    canvas: np.ndarray,
    sil: np.ndarray,
    pts,
    fill_rgb: tuple[int, int, int],
    sep_rgb: tuple[int, int, int] = (20, 21, 22),
    sep_px: float = 3.2,
    top_facet_pts=None,
    bot_facet_pts=None,
    top_rgb: tuple[int, int, int] | None = None,
    bot_rgb: tuple[int, int, int] | None = None,
    top_scale: float = 1.15,
    bot_scale: float = 0.77,
    mask_override: np.ndarray | None = None,
) -> np.ndarray:
    m = mask_override if mask_override is not None else poly_mask(pts)
    if sep_px > 0:
        k_rad = max(1, int(round(sep_px * K)))
        ker = cv2.getStructuringElement(cv2.MORPH_OCTAGON if hasattr(cv2, "MORPH_OCTAGON") else cv2.MORPH_RECT, (k_rad * 2 + 1, k_rad * 2 + 1))
        box = _mask_roi(m, pad=k_rad + 3)
        if box is not None:
            x0, y0, x1, y1 = box
            dil = cv2.dilate(m[y0:y1, x0:x1], ker)
            under = np.minimum(dil, sil[y0:y1, x0:x1])
            if np.any(under):
                a = (under.astype(np.float32) / 255.0)[:, :, None]
                col = np.array(sep_rgb, dtype=np.float32)[None, None, :]
                sub = canvas[y0:y1, x0:x1]
                sub[:] = sub * (1.0 - a) + col * a

    fill_flat(canvas, m, fill_rgb)

    if bot_facet_pts is not None:
        bm = np.minimum(poly_mask(bot_facet_pts), m)
        fill_flat(canvas, bm, bot_rgb if bot_rgb is not None else scale_rgb(fill_rgb, bot_scale))

    if top_facet_pts is not None:
        tm = np.minimum(poly_mask(top_facet_pts), m)
        fill_flat(canvas, tm, top_rgb if top_rgb is not None else scale_rgb(fill_rgb, top_scale))

    np.maximum(sil, m, out=sil)
    return m


def paint_cylinder_h(
    canvas: np.ndarray,
    sil: np.ndarray,
    x0: float,
    x1: float,
    yc: float,
    r0: float,
    r1: float | None = None,
    col_mid: tuple[int, int, int] = (56, 58, 60),
    col_hi: tuple[int, int, int] | None = None,
    col_lo: tuple[int, int, int] | None = None,
    sep_rgb: tuple[int, int, int] = (20, 21, 22),
    sep_px: float = 3.0,
) -> np.ndarray:
    if r1 is None:
        r1 = r0
    if col_hi is None:
        col_hi = scale_rgb(col_mid, 1.16)
    if col_lo is None:
        col_lo = scale_rgb(col_mid, 0.75)

    pts = [(x0, yc - r0), (x1, yc - r1), (x1, yc + r1), (x0, yc + r0)]
    hi_pts = [(x0, yc - r0), (x1, yc - r1), (x1, yc - r1 * 0.58), (x0, yc - r0 * 0.58)]
    lo_pts = [(x0, yc + r0 * 0.44), (x1, yc + r1 * 0.44), (x1, yc + r1), (x0, yc + r0)]

    m = paint_part(canvas, sil, pts, col_mid, sep_rgb=sep_rgb, sep_px=sep_px)
    fill_flat(canvas, np.minimum(poly_mask(hi_pts), m), col_hi)
    fill_flat(canvas, np.minimum(poly_mask(lo_pts), m), col_lo)
    return m


def paint_milled_perforated_shroud(
    canvas: np.ndarray,
    sil: np.ndarray,
    x0: float,
    x1: float,
    yc: float,
    r0: float,
    r1: float,
    n_cols: int,
    mode: str,
    pal: dict,
    use_body_coat: bool = True,
) -> np.ndarray:
    """DMS-style clean planar barrel shroud with half-pitch staggered honeycomb perforations
    (like DMS_Autocannon / DMS_AntiWalkerRifle): crisp dark inner border ring + recessed dark barrel bore,
    zero fussy framing lines or grid slots.
    """
    col_mid = pal["upper_mid"] if use_body_coat else pal["gun_mid"]
    col_hi = pal["upper_hi"] if use_body_coat else pal["gun_hi"]
    col_lo = pal["body_dark"] if use_body_coat else pal["gun_dark"]

    m_sh = paint_cylinder_h(
        canvas, sil, x0, x1, yc, r0, r1,
        col_mid=col_mid, col_hi=col_hi, col_lo=col_lo,
        sep_rgb=pal["sep"], sep_px=3.2,
    )

    length = max(24.0, x1 - x0)
    r_avg = 0.5 * (r0 + r1)
    # Authentic DMS-spaced zig-zag staggered perforations (like DMS_Autocannon / DMS_LightMachineGun):
    # bold readable circular ports with generous clean metal webbing between holes (zero dense corn-cob crowding!)
    r_rim = min(8.6, max(5.8, r_avg * 0.39))
    r_bore = max(3.6, r_rim - 2.2)
    dy_top = -r_avg * 0.335
    dy_bot = +r_avg * 0.335

    if length < 125.0:
        # 12.7mm compact shroud (~94px): 3 top + 2 bottom = 5 crisp zig-zag staggered holes
        n_top, n_bot = 3, 2
    elif length < 188.0:
        # 14.5mm mid-long shroud (~174px): 4 top + 3 bottom = 7 crisp zig-zag staggered holes
        n_top, n_bot = 4, 3
    else:
        # 20mm heavy shroud (~198-210px): 4 top + 4 bottom = 8 bold DMS Autocannon-style staggered holes
        n_top, n_bot = 4, 4

    total_steps = (n_top - 1) if n_bot < n_top else (n_top - 0.5)
    pad_end = max(16.0, r_rim + 11.0)
    usable = max(16.0, length - 2.0 * pad_end)
    pitch = usable / max(1.0, total_steps)
    total_span = total_steps * pitch
    start_x = 0.5 * (x0 + x1) - 0.5 * total_span

    bore_col = scale_rgb(pal["gun_dark"], 0.68)
    lip_col = pal["gun_dark"]

    holes: list[tuple[float, float]] = []
    for i in range(n_top):
        holes.append((start_x + i * pitch, yc + dy_top))
    for i in range(n_bot):
        holes.append((start_x + (i + 0.5) * pitch, yc + dy_bot))

    for hx, hy in holes:
        m_rim = np.minimum(circle_mask(hx, hy, r_rim), m_sh)
        fill_flat(canvas, m_rim, pal["sep"])
        m_lip = np.minimum(circle_mask(hx, hy, r_bore), m_sh)
        fill_flat(canvas, m_lip, lip_col)
        m_deep = np.minimum(circle_mask(hx, hy - 0.9, r_bore - 0.55), m_lip)
        fill_flat(canvas, m_deep, bore_col)

    return m_sh


def paint_stepped_heavy_barrel(
    canvas: np.ndarray,
    sil: np.ndarray,
    x0: float,
    x1: float,
    yc: float,
    r_breech: float,
    r_mid: float,
    r_muz: float,
    pal: dict,
    fluted: bool = False,
    breech_ext: float = 0.0,
):
    """Two-stage stepped ordnance heavy barrel.
    When `breech_ext > 0`, extends a solid constant-radius breech sleeve backwards
    from `x0` into the shroud interior so GM6 Lynx recoil travel never exposes a gap.
    """
    x_step = x0 + (x1 - x0) * 0.44
    x_start = x0 - breech_ext
    m1 = paint_cylinder_h(
        canvas, sil, x_start, x_step, yc, r_breech, r_breech - 0.3,
        col_mid=pal["gun_mid"], col_hi=pal["gun_hi"], col_lo=pal["gun_dark"],
        sep_rgb=pal["sep"], sep_px=3.0,
    )
    m2 = paint_cylinder_h(
        canvas, sil, x_step - 1.0, x1, yc, r_mid, r_muz,
        col_mid=pal["gun_mid"], col_hi=pal["gun_hi"], col_lo=pal["gun_dark"],
        sep_rgb=pal["sep"], sep_px=2.6,
    )
    stroke_line(canvas, [(x_step, yc - r_breech), (x_step, yc + r_breech)], pal["sep"], 2.4, clip_mask=m1)
    if fluted:
        fl_1 = rect_pts(x0 + 12.0, yc - 2.2, x_step - 8.0, yc + 1.8)
        fill_flat(canvas, np.minimum(poly_mask(fl_1), m1), pal["gun_dark"])
        fl_2 = rect_pts(x_step + 10.0, yc - 1.8, x1 - 10.0, yc + 1.5)
        fill_flat(canvas, np.minimum(poly_mask(fl_2), m2), pal["gun_dark"])


def draw_ejection_port_with_bolt(
    canvas: np.ndarray,
    clip_mask: np.ndarray,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    pal: dict,
    track_x1: float | None = None,
):
    m_port = np.minimum(poly_mask(machined_box_pts(x0, y0, x1, y1, 2.0, 2.0, 2.0, 2.0)), clip_mask)
    fill_flat(canvas, m_port, pal["cavity"])

    by0 = y0 + (y1 - y0) * 0.22
    by1 = y1 - (y1 - y0) * 0.12
    bx0 = x0 + 4.5
    bx1 = x1 - 4.5
    m_bolt = np.minimum(poly_mask(rect_pts(bx0, by0, bx1, by1)), m_port)
    fill_flat(canvas, m_bolt, pal["bolt_steel"])
    fill_flat(canvas, np.minimum(poly_mask(rect_pts(bx0, by0, bx1, by0 + 3.0)), m_bolt), scale_rgb(pal["bolt_steel"], 1.12))
    span = bx1 - bx0
    for frac in (0.26, 0.54, 0.78):
        gx = bx0 + span * frac
        g_pts = [(gx - 2.5, by1), (gx + 3.5, by0), (gx + 7.5, by0), (gx + 1.5, by1)]
        fill_flat(canvas, np.minimum(poly_mask(g_pts), m_bolt), pal["gun_dark"])

    if track_x1 is not None and track_x1 > x1 + 6.0:
        yc = (y0 + y1) * 0.52
        m_trk = np.minimum(poly_mask(rect_pts(x1, yc - 3.2, track_x1, yc + 3.2)), clip_mask)
        fill_flat(canvas, m_trk, pal["cavity"])
        m_hdl = np.minimum(poly_mask(rect_pts(track_x1 - 15.0, yc - 5.5, track_x1 - 2.0, yc + 5.5)), clip_mask)
        fill_flat(canvas, m_hdl, pal["gun_dark"])


def apply_outlines_and_downsample(
    canvas: np.ndarray,
    sil_mask: np.ndarray,
    out_px_list: tuple[int, ...] = (OUT_SIZE, PREVIEW_SIZE),
    outer_stroke_px: float = 11.4,
    inner_stroke_px: float = 4.6,
) -> list[Image.Image]:
    solid = sil_mask >= 128

    bg_u8 = (~solid).astype(np.uint8)
    _n_labels, labels = cv2.connectedComponents(bg_u8, connectivity=4)
    ext_label = int(labels[0, 0])
    ext_bg = labels == ext_label
    holes_bg = (~solid) & (~ext_bg)

    pad_px = int(outer_stroke_px * K) + 20
    roi = _mask_roi(sil_mask, pad=pad_px)
    y0, y1 = (roi[1], roi[3]) if roi is not None else (0, SS)

    dist_from_solid = np.full((SS, SS), 1e6, dtype=np.float32)
    dist_from_solid[y0:y1, :] = distance_transform_edt(~solid[y0:y1, :])

    r_out = outer_stroke_px * K
    r_in = inner_stroke_px * K

    alpha_f = np.zeros((SS, SS), dtype=np.float32)
    alpha_f[solid] = 1.0

    ext_band = ext_bg & (dist_from_solid <= r_out + 1.2)
    alpha_ext = np.clip((r_out + 0.6 - dist_from_solid) / 1.2, 0.0, 1.0)
    alpha_f = np.where(ext_band, np.maximum(alpha_f, alpha_ext), alpha_f)

    if holes_bg.any():
        hole_band = holes_bg & (dist_from_solid <= r_in + 1.2)
        alpha_in = np.clip((r_in + 0.6 - dist_from_solid) / 1.2, 0.0, 1.0)
        alpha_f = np.where(hole_band, np.maximum(alpha_f, alpha_in), alpha_f)

    sil_a = (sil_mask >= 128).astype(np.float32)
    rgb_final = canvas * sil_a[:, :, None]

    rgb_ss = np.clip(np.round(rgb_final), 0, 255).astype(np.uint8)
    a_ss = np.clip(np.round(alpha_f * 255.0), 0, 255).astype(np.uint8)
    pil_rgb_ss = Image.fromarray(rgb_ss, mode="RGB")

    results: list[Image.Image] = []
    for out_px in out_px_list:
        out_rgb = np.array(pil_rgb_ss.resize((out_px, out_px), Image.Resampling.BILINEAR), dtype=np.uint8)
        out_a = cv2.resize(a_ss, (out_px, out_px), interpolation=cv2.INTER_AREA)
        out_rgb[out_a < 255] = 0
        results.append(Image.fromarray(np.dstack([out_rgb, out_a]), mode="RGBA"))
    return results


def inspect_sprite(im: Image.Image) -> dict:
    arr = np.array(im)
    rgb = arr[:, :, :3]
    a = arr[:, :, 3]
    trans_nz = int(np.any(rgb[a == 0] != 0, axis=-1).sum())
    semi_nz = int(np.any(rgb[(a > 0) & (a < 255)] != 0, axis=-1).sum())
    ys, xs = np.where(a > 0)
    bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
    dy_diff = np.abs(rgb[1:, :, :].astype(int) - rgb[:-1, :, :].astype(int)).max(axis=2)
    in_solid = (a[1:, :] == 255) & (a[:-1, :] == 255) & (rgb[1:, :, :].max(axis=2) > 28) & (rgb[:-1, :, :].max(axis=2) > 28)
    flat_ratio = round(float((dy_diff[in_solid] <= 1).mean()), 3) if np.any(in_solid) else 0.0
    mask_int = (a == 255) & (rgb.max(axis=2) >= 28)
    chroma = int(np.median((rgb.max(axis=2) - rgb.min(axis=2))[mask_int])) if np.any(mask_int) else 0
    return {
        "size": list(im.size),
        "bbox": bbox,
        "bbox_wh": [bbox[2] - bbox[0] + 1, bbox[3] - bbox[1] + 1],
        "flat_fill_ratio": flat_ratio,
        "trans_rgb_nonzero": trans_nz,
        "semi_nonblack": semi_nz,
        "rgb_p50": np.percentile(rgb[mask_int], 50, axis=0).astype(int).tolist() if np.any(mask_int) else [0, 0, 0],
        "chroma_med": chroma,
    }


def get_palette(livery: str) -> dict:
    if livery == "BlackIron":
        return {
            "sep": (20, 21, 22),
            "body_dark": (54, 55, 57),
            "body_mid": (74, 75, 77),
            "body_hi": (94, 96, 98),
            "upper_mid": (82, 84, 86),
            "upper_hi": (102, 104, 106),
            "shroud_plate": (88, 90, 92),
            "seam": (42, 43, 45),
            "bolt_steel": (96, 98, 100),
            "mag_mid": (63, 64, 66),
            "mag_collar": (52, 53, 55),
            "mag_rib": (43, 44, 46),
            "grip_dark": (42, 43, 44),
            "rubber": (36, 37, 38),
            "gun_dark": (46, 47, 49),
            "gun_mid": (64, 65, 67),
            "gun_hi": (84, 86, 88),
            "piston": (110, 112, 114),
            "cavity": (24, 25, 26),
            "scope_mid": (60, 61, 63),
            "scope_hi": (80, 82, 84),
            "fcs_mid": (70, 72, 74),
            "lens_dark": (38, 42, 44),
            "lens_glint": (62, 70, 74),
            "marking": (100, 102, 104),
        }
    if livery == "DesertTan":
        return {
            "sep": (22, 20, 18),
            "body_dark": (96, 89, 75),
            "body_mid": (122, 113, 96),
            "body_hi": (142, 133, 115),
            "upper_mid": (131, 122, 104),
            "upper_hi": (151, 142, 123),
            "shroud_plate": (136, 127, 109),
            "seam": (74, 68, 57),
            "bolt_steel": (89, 90, 91),
            "mag_mid": (106, 98, 83),
            "mag_collar": (84, 78, 66),
            "mag_rib": (74, 68, 57),
            "grip_dark": (40, 40, 40),
            "rubber": (34, 34, 35),
            "gun_dark": (42, 43, 44),
            "gun_mid": (58, 59, 60),
            "gun_hi": (76, 77, 79),
            "piston": (105, 106, 107),
            "cavity": (25, 24, 23),
            "scope_mid": (53, 54, 56),
            "scope_hi": (71, 72, 74),
            "fcs_mid": (110, 102, 87),
            "lens_dark": (36, 41, 43),
            "lens_glint": (58, 67, 70),
            "marking": (86, 79, 66),
        }
    if livery == "MilitaryOlive":
        return {
            "sep": (19, 21, 19),
            "body_dark": (66, 71, 60),
            "body_mid": (85, 91, 78),
            "body_hi": (103, 110, 95),
            "upper_mid": (93, 100, 86),
            "upper_hi": (112, 119, 104),
            "shroud_plate": (98, 105, 90),
            "seam": (50, 54, 45),
            "bolt_steel": (88, 90, 89),
            "mag_mid": (56, 58, 57),
            "mag_collar": (46, 48, 47),
            "mag_rib": (38, 40, 39),
            "grip_dark": (39, 40, 39),
            "rubber": (34, 35, 34),
            "gun_dark": (42, 44, 43),
            "gun_mid": (57, 59, 58),
            "gun_hi": (75, 77, 76),
            "piston": (103, 106, 105),
            "cavity": (24, 26, 24),
            "scope_mid": (53, 55, 54),
            "scope_hi": (71, 73, 72),
            "fcs_mid": (78, 84, 71),
            "lens_dark": (36, 41, 42),
            "lens_glint": (58, 67, 68),
            "marking": (112, 117, 104),
        }
    raise ValueError(f"Unknown livery: {livery}")


def draw_picatinny_rail(
    canvas: np.ndarray,
    sil: np.ndarray,
    x0: float,
    x1: float,
    y_bot: float,
    height: float,
    pal: dict,
    teeth_up: bool = True,
):
    y_top = y_bot - height if teeth_up else y_bot
    y_b = y_bot if teeth_up else y_bot + height
    pts = machined_box_pts(
        x0, y_top, x1, y_b,
        c_tl=1.5 if teeth_up else 0.0,
        c_tr=1.5 if teeth_up else 0.0,
        c_br=0.0 if teeth_up else 1.5,
        c_bl=0.0 if teeth_up else 1.5,
    )
    m_rail = paint_part(
        canvas,
        sil,
        pts,
        pal["gun_mid"],
        sep_rgb=pal["sep"],
        sep_px=2.8,
        top_facet_pts=rect_pts(x0, y_top, x1, y_top + height * 0.35) if teeth_up else None,
        top_rgb=pal["gun_hi"],
    )
    step = 12.0
    cur = x0 + 6.5
    while cur + 5.5 < x1 - 4.5:
        if teeth_up:
            slot = rect_pts(cur, y_top, cur + 5.4, y_top + height * 0.50)
        else:
            slot = rect_pts(cur, y_b - height * 0.50, cur + 5.4, y_b)
        fill_flat(canvas, np.minimum(poly_mask(slot), m_rail), pal["cavity"])
        cur += step


def draw_scope_with_piggyback_fcs(
    canvas: np.ndarray,
    sil: np.ndarray,
    x_center: float,
    y_rail_top: float,
    scale: float,
    pal: dict,
    low_profile: bool = False,
):
    sep = pal["sep"]
    gap_h = (14.5 if not low_profile else 12.5) * scale
    base_h = 7.5 * scale
    tube_r = 9.4 * scale
    y_tube = y_rail_top - base_h - gap_h - tube_r

    half_span = 88.0 * scale
    rx_rear = x_center - 36.0 * scale
    rx_front = x_center + 32.0 * scale
    ring_w = 16.0 * scale

    base_pts = machined_box_pts(
        rx_rear - ring_w * 0.75,
        y_rail_top - base_h,
        rx_front + ring_w * 0.85,
        y_rail_top + 1.5,
        c_tl=2.0, c_tr=2.0, c_br=0.0, c_bl=0.0,
    )
    m_base = paint_part(
        canvas, sil, base_pts, pal["gun_dark"], sep_rgb=sep, sep_px=3.0,
        top_facet_pts=rect_pts(rx_rear - ring_w * 0.75, y_rail_top - base_h, rx_front + ring_w * 0.85, y_rail_top - base_h * 0.62),
        top_rgb=pal["gun_mid"],
    )
    for lx in (rx_rear, rx_front):
        fill_flat(canvas, np.minimum(poly_mask(rect_pts(lx - 4.0 * scale, y_rail_top - base_h + 2.0, lx + 4.0 * scale, y_rail_top - 1.5)), m_base), pal["cavity"])

    for rx in (rx_rear, rx_front):
        riser = rect_pts(rx - ring_w * 0.50, y_tube, rx + ring_w * 0.50, y_rail_top - base_h + 1.2)
        paint_part(canvas, sil, riser, pal["gun_mid"], sep_rgb=sep, sep_px=2.6)

    tube_x0 = x_center - half_span * 0.76
    tube_x1 = x_center + half_span * 0.50
    paint_cylinder_h(
        canvas, sil, tube_x0, tube_x1, y_tube, tube_r, tube_r,
        col_mid=pal["scope_mid"], col_hi=pal["scope_hi"], col_lo=pal["gun_dark"],
        sep_rgb=sep, sep_px=3.0,
    )

    oc_x0 = x_center - half_span * 1.00
    oc_x1 = tube_x0 + 7.0 * scale
    oc_r = 12.6 * scale
    paint_cylinder_h(
        canvas, sil, oc_x0 + 8.5 * scale, oc_x1, y_tube, oc_r, oc_r * 0.97,
        col_mid=pal["scope_mid"], col_hi=pal["scope_hi"], col_lo=pal["gun_dark"],
        sep_rgb=sep, sep_px=3.0,
    )
    paint_part(
        canvas, sil,
        machined_box_pts(oc_x0, y_tube - oc_r * 0.94, oc_x0 + 9.0 * scale, y_tube + oc_r * 0.94, 2.0, 0.0, 0.0, 2.0),
        pal["rubber"], sep_rgb=sep, sep_px=2.4,
    )

    obj_x0 = tube_x1 - 3.0 * scale
    obj_cone_x1 = x_center + half_span * 0.78
    obj_x1 = x_center + half_span * 1.08
    obj_r = 15.2 * scale
    paint_cylinder_h(
        canvas, sil, obj_x0, obj_cone_x1, y_tube, tube_r, obj_r,
        col_mid=pal["scope_mid"], col_hi=pal["scope_hi"], col_lo=pal["gun_dark"],
        sep_rgb=sep, sep_px=2.8,
    )
    m_obj = paint_cylinder_h(
        canvas, sil, obj_cone_x1 - 1.0, obj_x1, y_tube, obj_r, obj_r,
        col_mid=pal["scope_mid"], col_hi=pal["scope_hi"], col_lo=pal["gun_dark"],
        sep_rgb=sep, sep_px=2.6,
    )
    stroke_line(canvas, [(obj_cone_x1 + 2.0 * scale, y_tube - obj_r), (obj_cone_x1 + 2.0 * scale, y_tube + obj_r)], pal["gun_dark"], 2.2, clip_mask=m_obj)
    fill_flat(
        canvas,
        np.minimum(poly_mask(rect_pts(obj_x1 - 3.0 * scale, y_tube - obj_r + 2.2, obj_x1, y_tube + obj_r - 2.2)), m_obj),
        pal["cavity"],
    )

    for rx in (rx_rear, rx_front):
        ring_pts = machined_box_pts(
            rx - ring_w * 0.50, y_tube - tube_r - 3.6 * scale,
            rx + ring_w * 0.50, y_tube + tube_r + 3.6 * scale,
            1.6, 1.6, 1.6, 1.6,
        )
        m_rg = paint_part(
            canvas, sil, ring_pts, pal["gun_mid"], sep_rgb=sep, sep_px=3.0,
            top_facet_pts=rect_pts(rx - ring_w * 0.50, y_tube - tube_r - 3.6 * scale, rx + ring_w * 0.50, y_tube - tube_r * 0.30),
            bot_facet_pts=rect_pts(rx - ring_w * 0.50, y_tube + tube_r * 0.38, rx + ring_w * 0.50, y_tube + tube_r + 3.6 * scale),
            top_rgb=pal["gun_hi"],
            bot_rgb=pal["gun_dark"],
        )
        fill_flat(canvas, np.minimum(poly_mask(rect_pts(rx - 2.4 * scale, y_tube - tube_r * 0.15, rx + 2.4 * scale, y_tube + tube_r * 0.15)), m_rg), pal["cavity"])

    sad_x = (rx_rear + rx_front) * 0.5
    paint_part(
        canvas, sil,
        machined_box_pts(sad_x - 7.5 * scale, y_tube - tube_r - 2.6 * scale, sad_x + 7.5 * scale, y_tube - 1.0 * scale, 1.5, 1.5, 0.0, 0.0),
        pal["gun_dark"], sep_rgb=sep, sep_px=2.2,
    )

    fcs_y_bot = y_tube - tube_r - 5.2 * scale
    fcs_h = 17.5 * scale
    fcs_y_top = fcs_y_bot - fcs_h
    fcs_x0 = rx_rear - 10.0 * scale
    fcs_x1 = obj_x1 - 3.0 * scale

    for foot_x in (rx_rear, rx_front):
        paint_part(
            canvas, sil,
            rect_pts(foot_x - 5.8 * scale, fcs_y_bot - 1.0, foot_x + 5.8 * scale, y_tube - tube_r - 3.0 * scale),
            pal["gun_dark"], sep_rgb=sep, sep_px=2.2,
        )

    fcs_pts = machined_box_pts(
        fcs_x0, fcs_y_top, fcs_x1, fcs_y_bot,
        c_tl=4.5 * scale, c_tr=3.0 * scale, c_br=0.0, c_bl=1.5 * scale,
    )
    m_fcs = paint_part(
        canvas, sil, fcs_pts, pal["fcs_mid"], sep_rgb=sep, sep_px=3.2,
        top_facet_pts=rect_pts(fcs_x0, fcs_y_top, fcs_x1, fcs_y_top + fcs_h * 0.28),
        bot_facet_pts=rect_pts(fcs_x0, fcs_y_bot - fcs_h * 0.24, fcs_x1, fcs_y_bot),
    )

    env_cap = machined_box_pts(
        fcs_x0 + 18.0 * scale, fcs_y_top - 2.6 * scale,
        fcs_x0 + 48.0 * scale, fcs_y_top + 0.5,
        1.5, 1.5, 0.0, 0.0,
    )
    paint_part(canvas, sil, env_cap, pal["gun_mid"], sep_rgb=sep, sep_px=2.2)

    win_x0 = fcs_x1 - 13.5 * scale
    m_win = np.minimum(poly_mask(rect_pts(win_x0, fcs_y_top + 2.8 * scale, fcs_x1, fcs_y_bot - 2.8 * scale)), m_fcs)
    fill_flat(canvas, m_win, pal["cavity"])
    fill_flat(
        canvas,
        np.minimum(poly_mask(rect_pts(win_x0 + 3.0 * scale, fcs_y_top + 4.2 * scale, fcs_x1 - 1.5, fcs_y_top + fcs_h * 0.48)), m_win),
        pal["lens_glint"],
    )
    fill_flat(
        canvas,
        np.minimum(poly_mask(rect_pts(win_x0 + 3.0 * scale, fcs_y_top + fcs_h * 0.58, fcs_x1 - 1.5, fcs_y_bot - 4.0 * scale)), m_win),
        pal["lens_dark"],
    )
    stroke_line(
        canvas,
        [(fcs_x0 + 10.0 * scale, (fcs_y_top + fcs_y_bot) * 0.52), (win_x0 - 6.0 * scale, (fcs_y_top + fcs_y_bot) * 0.52)],
        pal["seam"],
        2.0,
        clip_mask=m_fcs,
    )


def draw_stamped_steel_magazine(
    canvas: np.ndarray,
    sil: np.ndarray,
    x0: float,
    x1: float,
    y_top: float,
    y_bot: float,
    flutes: int,
    pal: dict,
    tilt_px: float = 0.0,
    cross_rib: bool = False,
):
    sep = pal["sep"]
    fp_h = 9.5
    body_y1 = y_bot - fp_h + 1.5
    pts = [
        (x0, y_top),
        (x1, y_top),
        (x1 + tilt_px, body_y1),
        (x0 + tilt_px, body_y1),
    ]
    w = x1 - x0
    m_mag = paint_part(
        canvas, sil, pts, pal["mag_mid"], sep_rgb=sep, sep_px=3.3,
        top_facet_pts=[
            (x1 - w * 0.13, y_top),
            (x1, y_top),
            (x1 + tilt_px, body_y1),
            (x1 - w * 0.13 + tilt_px, body_y1),
        ],
        bot_facet_pts=[
            (x0, y_top),
            (x0 + w * 0.15, y_top),
            (x0 + w * 0.15 + tilt_px, body_y1),
            (x0 + tilt_px, body_y1),
        ],
        top_scale=1.13,
        bot_scale=0.80,
    )

    col_y1 = y_top + 14.5
    fill_flat(canvas, np.minimum(poly_mask(rect_pts(x0 - 4, y_top, x1 + 4, col_y1)), m_mag), pal["mag_collar"])
    stroke_line(canvas, [(x0 - 4, col_y1), (x1 + 4, col_y1)], pal["seam"], 2.0, clip_mask=m_mag)

    pad_x = w * 0.17
    fl_y0 = col_y1 + 8.0
    fl_y1 = body_y1 - 7.0
    avail_w = w - 2.0 * pad_x
    gap_w = 8.5 if flutes == 2 else 7.5
    fl_w = (avail_w - gap_w * (flutes - 1)) / max(1, flutes)

    t0 = (fl_y0 - y_top) / max(1.0, body_y1 - y_top)
    t1 = (fl_y1 - y_top) / max(1.0, body_y1 - y_top)
    dx0 = tilt_px * t0
    dx1 = tilt_px * t1

    for i in range(flutes):
        fx0 = x0 + pad_x + i * (fl_w + gap_w)
        fx1 = fx0 + fl_w
        fl_pts = [
            (fx0 + dx0, fl_y0),
            (fx1 + dx0, fl_y0),
            (fx1 + dx1, fl_y1),
            (fx0 + dx1, fl_y1),
        ]
        m_fl = np.minimum(poly_mask(fl_pts), m_mag)
        fill_flat(canvas, m_fl, pal["mag_rib"])
        hi_strip = [
            (fx1 - 2.8 + dx0, fl_y0),
            (fx1 + dx0, fl_y0),
            (fx1 + dx1, fl_y1),
            (fx1 - 2.8 + dx1, fl_y1),
        ]
        fill_flat(canvas, np.minimum(poly_mask(hi_strip), m_fl), scale_rgb(pal["mag_mid"], 1.09))

    if cross_rib:
        ym = (fl_y0 + fl_y1) * 0.50
        tm = (ym - y_top) / max(1.0, body_y1 - y_top)
        dxm = tilt_px * tm
        band = rect_pts(x0 + pad_x * 0.7 + dxm, ym - 3.6, x1 - pad_x * 0.7 + dxm, ym + 3.6)
        fill_flat(canvas, np.minimum(poly_mask(band), m_mag), pal["mag_mid"])

    fp_pts = machined_box_pts(
        x0 + tilt_px - 3.5, y_bot - fp_h,
        x1 + tilt_px + 4.5, y_bot,
        c_tl=1.5, c_tr=1.5, c_br=2.8, c_bl=2.2,
    )
    paint_part(
        canvas, sil, fp_pts, pal["gun_dark"], sep_rgb=sep, sep_px=2.6,
        top_facet_pts=rect_pts(x0 + tilt_px - 3.5, y_bot - fp_h, x1 + tilt_px + 4.5, y_bot - fp_h + 3.2),
        top_rgb=pal["gun_mid"],
    )


def draw_lynx_bullpup_grip_and_thumbhole(
    canvas: np.ndarray,
    sil: np.ndarray,
    mag_x1: float,
    grip_x0: float,
    grip_x1: float,
    guard_x1: float,
    y_top: float,
    y_grip_bot: float,
    pal: dict,
):
    sep = pal["sep"]
    x_anchor = mag_x1 - 16.0
    guard_y1 = y_top + 45.0
    outer = [
        (x_anchor, y_top),
        (guard_x1, y_top),
        (guard_x1, guard_y1 - 4.0),
        (guard_x1 - 4.0, guard_y1),
        (grip_x1 + 1.0, guard_y1),
        (grip_x1 - 7.0, y_grip_bot),
        (x_anchor, y_grip_bot - 2.0),
    ]
    m_gb = paint_part(
        canvas, sil, outer, pal["body_dark"], sep_rgb=sep, sep_px=3.0,
        bot_facet_pts=rect_pts(x_anchor, y_grip_bot - 12.0, grip_x1, y_grip_bot + 2.0),
    )

    grip_panel = [
        (grip_x0 + 5.5, y_top + 13.0),
        (grip_x1 - 4.5, y_top + 13.0),
        (grip_x1 - 11.0, y_grip_bot - 10.0),
        (grip_x0 - 0.5, y_grip_bot - 10.0),
    ]
    m_gp = np.minimum(poly_mask(grip_panel), m_gb)
    fill_flat(canvas, m_gp, pal["grip_dark"])
    for gy_f in (0.34, 0.52, 0.70):
        gy = y_top + (y_grip_bot - y_top) * gy_f
        stroke_line(canvas, [(grip_x0 + 3.0, gy), (grip_x1 - 8.0, gy)], pal["cavity"], 2.0, clip_mask=m_gp)

    trig_well = machined_box_pts(grip_x1 + 2.5, y_top + 8.0, guard_x1 - 7.5, guard_y1 - 7.5, 0.0, 1.5, 2.0, 1.5)
    m_tw = np.minimum(poly_mask(trig_well), m_gb)
    fill_flat(canvas, m_tw, pal["cavity"])
    tx = grip_x1 + 12.5
    trig_pts = [(tx, y_top + 8.0), (tx + 6.5, y_top + 8.0), (tx + 3.5, guard_y1 - 13.0), (tx - 2.5, guard_y1 - 14.5)]
    fill_flat(canvas, np.minimum(poly_mask(trig_pts), m_tw), pal["bolt_steel"])

    thumb_hole = [
        (mag_x1 + 6.5, y_top + 11.5),
        (grip_x0 - 4.5, y_top + 11.5),
        (grip_x0 - 10.5, y_grip_bot - 15.0),
        (mag_x1 + 6.5, y_grip_bot - 16.5),
    ]
    punch_hole(canvas, sil, poly_mask(thumb_hole))


def _draw_bullpup_barrel_assembly(
    canvas: np.ndarray,
    sil: np.ndarray,
    caliber: str,
    pal: dict,
    breech_ext: float = 0.0,
):
    sep = pal["sep"]
    y_brl = 482.0
    if caliber == "127mm":
        x_shroud_f = 622.0
        x_brl_f = 856.0
        x_muz_f = 910.0
        paint_stepped_heavy_barrel(
            canvas, sil, x_shroud_f + 12, x_brl_f, y_brl, 9.4, 8.4, 7.8,
            pal, fluted=False, breech_ext=breech_ext,
        )
        mb_pts = [
            (x_brl_f, y_brl - 14.5),
            (x_muz_f - 7, y_brl - 15.5),
            (x_muz_f, y_brl - 8.5),
            (x_muz_f - 4, y_brl + 15.5),
            (x_brl_f, y_brl + 14.5),
        ]
        m_mb = paint_part(
            canvas, sil, mb_pts, pal["gun_mid"], sep_rgb=sep, sep_px=3.2,
            top_facet_pts=rect_pts(x_brl_f, y_brl - 16, x_muz_f, y_brl - 7.5), top_rgb=pal["gun_hi"],
            bot_facet_pts=rect_pts(x_brl_f, y_brl + 6.5, x_muz_f, y_brl + 16), bot_rgb=pal["gun_dark"],
        )
        for px in (x_brl_f + 10, x_brl_f + 29):
            fill_flat(canvas, np.minimum(poly_mask([(px, y_brl - 8.5), (px + 12, y_brl - 8.5), (px + 9, y_brl + 8.5), (px - 3, y_brl + 8.5)]), m_mb), pal["cavity"])
    elif caliber == "145mm":
        x_cap_f = 712.0
        x_brl_f = 898.0
        x_muz_f = 966.0
        paint_stepped_heavy_barrel(
            canvas, sil, x_cap_f, x_brl_f, y_brl, 11.2, 10.0, 9.4,
            pal, fluted=True, breech_ext=breech_ext,
        )
        mb_pts = machined_box_pts(x_brl_f, y_brl - 19.5, x_muz_f, y_brl + 19.5, 1.8, 2.8, 2.8, 1.8)
        m_mb = paint_part(
            canvas, sil, mb_pts, pal["gun_mid"], sep_rgb=sep, sep_px=3.2,
            top_facet_pts=rect_pts(x_brl_f, y_brl - 19.5, x_muz_f, y_brl - 10.5), top_rgb=pal["gun_hi"],
            bot_facet_pts=rect_pts(x_brl_f, y_brl + 10.5, x_muz_f, y_brl + 19.5), bot_rgb=pal["gun_dark"],
        )
        for px in (x_brl_f + 11, x_brl_f + 36):
            fill_flat(canvas, np.minimum(poly_mask(rect_pts(px, y_brl - 10.0, px + 15.5, y_brl + 10.0)), m_mb), pal["cavity"])
    elif caliber == "20mm":
        y_up = y_brl - 2.0
        x_yoke_f = 744.0
        x_brl_f = 914.0
        x_muz_f = 1004.0
        paint_stepped_heavy_barrel(
            canvas, sil, x_yoke_f, x_brl_f, y_up, 13.8, 12.6, 11.8,
            pal, fluted=True, breech_ext=breech_ext,
        )
        mb_pts = [
            (x_brl_f, y_up - 19.5),
            (x_muz_f - 10, y_up - 25.0),
            (x_muz_f, y_up - 17.5),
            (x_muz_f, y_up + 17.5),
            (x_muz_f - 10, y_up + 25.0),
            (x_brl_f, y_up + 19.5),
        ]
        m_mb = paint_part(
            canvas, sil, mb_pts, pal["gun_mid"], sep_rgb=sep, sep_px=3.4,
            top_facet_pts=[(x_brl_f, y_up - 19.5), (x_muz_f, y_up - 25.0), (x_muz_f, y_up - 12.5), (x_brl_f, y_up - 10.0)],
            bot_facet_pts=[(x_brl_f, y_up + 10.0), (x_muz_f, y_up + 12.5), (x_muz_f, y_up + 25.0), (x_brl_f, y_up + 19.5)],
            top_rgb=pal["gun_hi"],
            bot_rgb=pal["gun_dark"],
        )
        for px in (x_brl_f + 12, x_brl_f + 37, x_brl_f + 62):
            baffle = [(px + 3, y_up - 13.0), (px + 15.5, y_up - 13.0), (px + 11.5, y_up + 13.0), (px - 1, y_up + 13.0)]
            fill_flat(canvas, np.minimum(poly_mask(baffle), m_mb), pal["cavity"])
    else:
        raise ValueError(caliber)


def build_bullpup_amr(caliber: str, livery: str) -> dict[str, tuple[Image.Image, Image.Image]]:
    pal = get_palette(livery)
    sep = pal["sep"]
    canvas = np.zeros((SS, SS, 3), dtype=np.float32)
    sil = np.zeros((SS, SS), dtype=np.uint8)

    y_brl = 482.0

    if caliber == "127mm":
        x_butt = 142.0
        x_recv_f = 514.0
        x_nut_f = 528.0
        x_shroud_f = 622.0

        draw_lynx_bullpup_grip_and_thumbhole(
            canvas, sil, mag_x1=296.0, grip_x0=340.0, grip_x1=380.0, guard_x1=426.0,
            y_top=508.0, y_grip_bot=608.0, pal=pal,
        )
        draw_stamped_steel_magazine(canvas, sil, 196.0, 296.0, 506.0, 610.0, flutes=2, pal=pal, tilt_px=-1.5)

        butt_pts = [(x_butt, 456), (x_butt + 24, 456), (x_butt + 24, 560), (x_butt + 5, 560), (x_butt - 2, 508)]
        m_butt = paint_part(canvas, sil, butt_pts, pal["rubber"], sep_rgb=sep, sep_px=3.0)
        for py in (476, 498, 520, 542):
            fill_flat(canvas, np.minimum(poly_mask(rect_pts(x_butt + 6, py - 3.5, x_butt + 16, py + 3.5)), m_butt), pal["cavity"])

        low_pts = [(x_butt + 24, 484), (x_recv_f, 484), (x_recv_f, 512), (200, 512), (x_butt + 24, 554)]
        m_low = paint_part(
            canvas, sil, low_pts, pal["body_mid"], sep_rgb=sep, sep_px=3.2,
            bot_facet_pts=[(x_butt + 24, 503), (x_recv_f, 501), (x_recv_f, 514), (x_butt + 24, 556)],
            bot_rgb=pal["body_dark"],
        )
        for sx in (446, 476):
            fill_flat(canvas, np.minimum(poly_mask(rect_pts(sx, 497, sx + 20, 504)), m_low), pal["cavity"])

        up_pts = [(x_butt + 24, 456), (x_recv_f - 8, 456), (x_recv_f, 464), (x_recv_f, 490), (x_butt + 24, 490)]
        m_up = paint_part(
            canvas, sil, up_pts, pal["upper_mid"], sep_rgb=sep, sep_px=3.0,
            top_facet_pts=rect_pts(x_butt + 24, 456, x_recv_f, 468),
            top_rgb=pal["upper_hi"],
        )
        draw_ejection_port_with_bolt(canvas, m_up, 232.0, 466.0, 314.0, 485.0, pal, track_x1=386.0)
        for sx in (442, 466, 490):
            fill_flat(canvas, np.minimum(poly_mask(rect_pts(sx, 472, sx + 14, 481)), m_up), pal["seam"])
        fill_flat(canvas, np.minimum(poly_mask(rect_pts(180, 464, 192, 483)), m_up), pal["marking"])
        for px in (208, 326, 426):
            fill_flat(canvas, np.minimum(circle_mask(px, 502, 3.0), m_low), pal["seam"])

        paint_part(
            canvas, sil,
            machined_box_pts(x_recv_f, y_brl - 19.5, x_nut_f, y_brl + 19.5, 0.0, 2.0, 2.0, 0.0),
            pal["gun_mid"], sep_rgb=sep, sep_px=3.0,
            top_facet_pts=rect_pts(x_recv_f, y_brl - 19.5, x_nut_f, y_brl - 8.5), top_rgb=pal["gun_hi"],
            bot_facet_pts=rect_pts(x_recv_f, y_brl + 8.5, x_nut_f, y_brl + 19.5), bot_rgb=pal["gun_dark"],
        )
        paint_milled_perforated_shroud(
            canvas, sil, x_nut_f, x_shroud_f, y_brl, 16.2, 15.5,
            n_cols=4, mode="single_row", pal=pal, use_body_coat=True,
        )
        paint_part(
            canvas, sil,
            machined_box_pts(x_shroud_f, y_brl - 18.0, x_shroud_f + 12, y_brl + 18.0, 0.0, 2.2, 2.2, 0.0),
            pal["gun_mid"], sep_rgb=sep, sep_px=2.8,
            top_facet_pts=rect_pts(x_shroud_f, y_brl - 18.0, x_shroud_f + 12, y_brl - 7.5), top_rgb=pal["gun_hi"],
            bot_facet_pts=rect_pts(x_shroud_f, y_brl + 7.5, x_shroud_f + 12, y_brl + 18.0), bot_rgb=pal["gun_dark"],
        )
        if OPTIC_MODE in ("all", "bullpup"):
            draw_picatinny_rail(canvas, sil, 326.0, 508.0, 456.0, 9.5, pal, teeth_up=True)
            draw_scope_with_piggyback_fcs(canvas, sil, x_center=418.0, y_rail_top=446.5, scale=0.88, pal=pal)

    elif caliber == "145mm":
        x_butt = 90.0
        x_recv_f = 506.0
        x_nut_f = 522.0
        x_shroud_f = 696.0
        x_cap_f = 712.0

        draw_lynx_bullpup_grip_and_thumbhole(
            canvas, sil, mag_x1=294.0, grip_x0=342.0, grip_x1=386.0, guard_x1=436.0,
            y_top=514.0, y_grip_bot=626.0, pal=pal,
        )
        draw_stamped_steel_magazine(canvas, sil, 158.0, 294.0, 512.0, 636.0, flutes=3, pal=pal, tilt_px=-2.0)

        butt_pts = [(x_butt, 448), (x_butt + 34, 448), (x_butt + 34, 578), (x_butt + 6, 578), (x_butt - 2, 513)]
        m_butt = paint_part(canvas, sil, butt_pts, pal["rubber"], sep_rgb=sep, sep_px=3.0)
        for cx_off in (9, 20):
            for py in (468, 491, 514, 537, 560):
                fill_flat(canvas, np.minimum(poly_mask(rect_pts(x_butt + cx_off, py - 4.5, x_butt + cx_off + 5.5, py + 4.5)), m_butt), pal["cavity"])

        low_recv = [(x_butt + 34, 486), (x_recv_f, 486), (x_recv_f, 520), (164, 520), (x_butt + 34, 570)]
        paint_part(
            canvas, sil, low_recv, pal["body_mid"], sep_rgb=sep, sep_px=3.2,
            bot_facet_pts=[(x_butt + 34, 508), (x_recv_f, 506), (x_recv_f, 522), (x_butt + 34, 572)],
            bot_rgb=pal["body_dark"],
        )

        m_utube = paint_cylinder_h(
            canvas, sil, x_butt + 34, x_recv_f, y_brl - 5.0, 21.5, 20.8,
            col_mid=pal["upper_mid"], col_hi=pal["upper_hi"], col_lo=pal["body_dark"],
            sep_rgb=sep, sep_px=3.2,
        )
        draw_ejection_port_with_bolt(canvas, m_utube, 206.0, y_brl - 14.5, 300.0, y_brl + 6.5, pal, track_x1=384.0)
        paint_part(
            canvas, sil,
            machined_box_pts(144, y_brl - 30.5, 228, y_brl - 22.0, 2.5, 2.5, 0.0, 0.0),
            pal["rubber"], sep_rgb=sep, sep_px=2.4,
        )

        bipod_leg = rect_pts(x_nut_f - 2, y_brl + 19.2, x_shroud_f + 2, y_brl + 29.8)
        paint_part(
            canvas, sil, bipod_leg, pal["gun_dark"], sep_rgb=sep, sep_px=2.6,
            top_facet_pts=rect_pts(x_nut_f - 2, y_brl + 20.5, x_shroud_f - 12, y_brl + 25.0),
            top_rgb=pal["gun_mid"],
        )
        paint_part(
            canvas, sil,
            machined_box_pts(x_shroud_f - 8, y_brl + 18.8, x_cap_f, y_brl + 32.8, 1.5, 0.0, 2.2, 2.0),
            pal["gun_mid"], sep_rgb=sep, sep_px=2.6,
            bot_facet_pts=rect_pts(x_shroud_f - 8, y_brl + 27.5, x_cap_f, y_brl + 32.8), bot_rgb=pal["gun_dark"],
        )

        paint_part(
            canvas, sil,
            machined_box_pts(x_recv_f, y_brl - 23.0, x_nut_f, y_brl + 23.0, 0.0, 2.0, 2.0, 0.0),
            pal["gun_mid"], sep_rgb=sep, sep_px=3.0,
            top_facet_pts=rect_pts(x_recv_f, y_brl - 23.0, x_nut_f, y_brl - 10.0), top_rgb=pal["gun_hi"],
            bot_facet_pts=rect_pts(x_recv_f, y_brl + 10.0, x_nut_f, y_brl + 23.0), bot_rgb=pal["gun_dark"],
        )
        paint_milled_perforated_shroud(
            canvas, sil, x_nut_f, x_shroud_f, y_brl, 19.2, 18.2,
            n_cols=6, mode="stagger_round", pal=pal, use_body_coat=True,
        )
        paint_part(
            canvas, sil,
            machined_box_pts(x_shroud_f, y_brl - 21.5, x_cap_f, y_brl + 21.5, 0.0, 2.2, 2.2, 0.0),
            pal["gun_mid"], sep_rgb=sep, sep_px=3.0,
            top_facet_pts=rect_pts(x_shroud_f, y_brl - 21.5, x_cap_f, y_brl - 9.0), top_rgb=pal["gun_hi"],
            bot_facet_pts=rect_pts(x_shroud_f, y_brl + 9.0, x_cap_f, y_brl + 21.5), bot_rgb=pal["gun_dark"],
        )
        if OPTIC_MODE in ("all", "bullpup"):
            draw_picatinny_rail(canvas, sil, 310.0, 502.0, 456.0, 10.5, pal, teeth_up=True)
            draw_scope_with_piggyback_fcs(canvas, sil, x_center=408.0, y_rail_top=445.5, scale=0.94, pal=pal)

    elif caliber == "20mm":
        x_butt = 42.0
        x_piston_f = 104.0
        x_recv_f = 502.0
        x_trun_f = 524.0
        x_shroud_f = 724.0
        x_yoke_f = 744.0

        draw_lynx_bullpup_grip_and_thumbhole(
            canvas, sil, mag_x1=294.0, grip_x0=344.0, grip_x1=392.0, guard_x1=446.0,
            y_top=522.0, y_grip_bot=644.0, pal=pal,
        )
        draw_stamped_steel_magazine(canvas, sil, 132.0, 294.0, 520.0, 658.0, flutes=3, pal=pal, tilt_px=-2.5, cross_rib=True)

        paint_part(canvas, sil, rect_pts(x_butt + 36, 472, x_piston_f + 4, 542), pal["gun_dark"], sep_rgb=sep, sep_px=2.4)
        stroke_line(canvas, [(x_butt + 38, 507), (x_piston_f + 2, 507)], pal["cavity"], 3.0)
        for py in (464.0, 550.0):
            paint_cylinder_h(
                canvas, sil, x_butt + 36, x_piston_f + 6, py, 7.6, 7.6,
                col_mid=pal["piston"], col_hi=scale_rgb(pal["piston"], 1.14), col_lo=pal["gun_mid"],
                sep_rgb=sep, sep_px=2.8,
            )
            paint_part(
                canvas, sil,
                machined_box_pts(x_piston_f - 9, py - 10.2, x_piston_f + 3, py + 10.2, 1.8, 0.0, 0.0, 1.8),
                pal["gun_mid"], sep_rgb=sep, sep_px=2.4,
                top_facet_pts=rect_pts(x_piston_f - 9, py - 10.2, x_piston_f + 3, py - 3.5), top_rgb=pal["gun_hi"],
            )
        butt_pts = [(x_butt, 440), (x_butt + 38, 442), (x_butt + 38, 590), (x_butt + 6, 590), (x_butt - 2, 515)]
        m_butt = paint_part(canvas, sil, butt_pts, pal["rubber"], sep_rgb=sep, sep_px=3.2)
        for cx_off in (10, 22):
            for py in (462, 488, 514, 540, 566):
                fill_flat(canvas, np.minimum(poly_mask(rect_pts(x_butt + cx_off, py - 4.8, x_butt + cx_off + 6.2, py + 4.8)), m_butt), pal["cavity"])

        recv_pts = [(x_piston_f, 446), (x_recv_f, 446), (x_recv_f, 526), (138, 526), (x_piston_f, 576)]
        paint_part(
            canvas, sil, recv_pts, pal["body_mid"], sep_rgb=sep, sep_px=3.4,
            top_facet_pts=rect_pts(x_piston_f, 446, x_recv_f, 458), top_rgb=pal["body_hi"],
            bot_facet_pts=[(x_piston_f, 512), (x_recv_f, 510), (x_recv_f, 528), (x_piston_f, 578)], bot_rgb=pal["body_dark"],
        )
        u_slab = machined_box_pts(120, 456, 488, 498, 2.5, 2.5, 2.5, 2.5)
        m_us = paint_part(
            canvas, sil, u_slab, pal["upper_mid"], sep_rgb=sep, sep_px=2.8,
            top_facet_pts=rect_pts(120, 456, 488, 467), top_rgb=pal["upper_hi"],
        )
        draw_ejection_port_with_bolt(canvas, m_us, 188.0, 465.0, 294.0, 490.0, pal, track_x1=396.0)
        fill_flat(canvas, np.minimum(poly_mask(rect_pts(138, 464, 150, 490)), m_us), pal["marking"])
        for rvx in (444, 466):
            fill_flat(canvas, np.minimum(poly_mask(rect_pts(rvx, 473, rvx + 12, 483)), m_us), pal["seam"])

        y_up = y_brl - 2.0
        y_rec = y_brl + 29.5
        paint_cylinder_h(
            canvas, sil, x_trun_f - 2.0, x_shroud_f + 2.0, y_rec, 9.2, 8.8,
            col_mid=pal["gun_mid"], col_hi=pal["gun_hi"], col_lo=pal["gun_dark"],
            sep_rgb=sep, sep_px=2.8,
        )
        paint_milled_perforated_shroud(
            canvas, sil, x_trun_f - 2.0, x_shroud_f + 2.0, y_up, 22.0, 20.8,
            n_cols=7, mode="double_slot", pal=pal, use_body_coat=True,
        )
        m_tr = paint_part(
            canvas, sil,
            machined_box_pts(x_recv_f, y_up - 26.5, x_trun_f, 526.0, 0.0, 2.5, 2.0, 0.0),
            pal["gun_mid"], sep_rgb=sep, sep_px=3.2,
            top_facet_pts=rect_pts(x_recv_f, y_up - 26.5, x_trun_f, y_up - 12.0), top_rgb=pal["gun_hi"],
            bot_facet_pts=rect_pts(x_recv_f, 514.0, x_trun_f, 526.0), bot_rgb=pal["gun_dark"],
        )
        stroke_line(canvas, [(x_recv_f + 3, 502.0), (x_trun_f - 3, 502.0)], pal["seam"], 2.2, clip_mask=m_tr)

        m_yk = paint_part(
            canvas, sil,
            machined_box_pts(x_shroud_f, y_up - 25.0, x_yoke_f, 525.5, 2.0, 2.5, 2.5, 2.0),
            pal["gun_mid"], sep_rgb=sep, sep_px=3.2,
            top_facet_pts=rect_pts(x_shroud_f, y_up - 25.0, x_yoke_f, y_up - 11.0), top_rgb=pal["gun_hi"],
            bot_facet_pts=rect_pts(x_shroud_f, 514.0, x_yoke_f, 525.5), bot_rgb=pal["gun_dark"],
        )
        stroke_line(canvas, [(x_shroud_f + 3, 502.0), (x_yoke_f - 3, 502.0)], pal["seam"], 2.2, clip_mask=m_yk)
        if OPTIC_MODE in ("all", "bullpup"):
            draw_picatinny_rail(canvas, sil, 284.0, 498.0, 446.0, 11.0, pal, teeth_up=True)
            draw_scope_with_piggyback_fcs(canvas, sil, x_center=396.0, y_rail_top=435.0, scale=1.00, pal=pal)
    else:
        raise ValueError(caliber)

    # 1. Static Chassis layer (no moving barrel)
    chassis_1024, chassis_512 = apply_outlines_and_downsample(canvas, sil, out_px_list=(OUT_SIZE, PREVIEW_SIZE))

    # 2. Standalone Moving Barrel layer (with 28px solid breech sleeve extending into shroud)
    b_canvas = np.zeros((SS, SS, 3), dtype=np.float32)
    b_sil = np.zeros((SS, SS), dtype=np.uint8)
    _draw_bullpup_barrel_assembly(b_canvas, b_sil, caliber, pal, breech_ext=BREECH_EXTENSION_1024)
    barrel_1024, barrel_512 = apply_outlines_and_downsample(b_canvas, b_sil, out_px_list=(OUT_SIZE, PREVIEW_SIZE))

    # 3. Unified Full layer (Chassis + Barrel welded together)
    _draw_bullpup_barrel_assembly(canvas, sil, caliber, pal, breech_ext=0.0)
    full_1024, full_512 = apply_outlines_and_downsample(canvas, sil, out_px_list=(OUT_SIZE, PREVIEW_SIZE))

    return {
        "Full": (full_1024, full_512),
        "Chassis": (chassis_1024, chassis_512),
        "Barrel": (barrel_1024, barrel_512),
    }


def _draw_integrated_barrel_assembly(
    canvas: np.ndarray,
    sil: np.ndarray,
    caliber: str,
    pal: dict,
    breech_ext: float = 0.0,
):
    sep = pal["sep"]
    y_brl = 484.0
    if caliber == "127mm":
        brl_start = 574.0 + 14.0
        brl_f, r_br, r_md, r_mz = 858.0, 9.4, 8.4, 7.8
        muz_f, muz_h, muz_ports = 912.0, 14.8, 2
    elif caliber == "145mm":
        brl_start = 668.0 + 14.0
        brl_f, r_br, r_md, r_mz = 898.0, 11.2, 10.0, 9.4
        muz_f, muz_h, muz_ports = 968.0, 19.5, 2
    elif caliber == "20mm":
        brl_start = 710.0 + 20.0
        brl_f, r_br, r_md, r_mz = 914.0, 14.0, 12.8, 12.0
        muz_f, muz_h, muz_ports = 1004.0, 24.5, 3
    else:
        raise ValueError(caliber)

    paint_stepped_heavy_barrel(
        canvas, sil, brl_start, brl_f, y_brl, r_br, r_md, r_mz, pal,
        fluted=(caliber != "127mm"), breech_ext=breech_ext,
    )

    if caliber == "127mm":
        mb_pts = [
            (brl_f, y_brl - muz_h),
            (muz_f - 7, y_brl - muz_h - 1.0),
            (muz_f, y_brl - 8.5),
            (muz_f - 4, y_brl + muz_h + 1.0),
            (brl_f, y_brl + muz_h),
        ]
    elif caliber == "145mm":
        mb_pts = machined_box_pts(brl_f, y_brl - muz_h, muz_f, y_brl + muz_h, 1.8, 2.8, 2.8, 1.8)
    else:
        mb_pts = [
            (brl_f, y_brl - 19.5),
            (muz_f - 10, y_brl - muz_h),
            (muz_f, y_brl - 17.0),
            (muz_f, y_brl + 17.0),
            (muz_f - 10, y_brl + muz_h),
            (brl_f, y_brl + 19.5),
        ]

    m_mb = paint_part(
        canvas, sil, mb_pts, pal["gun_mid"], sep_rgb=sep, sep_px=3.2,
        top_facet_pts=rect_pts(brl_f, y_brl - muz_h - 2, muz_f, y_brl - muz_h * 0.48), top_rgb=pal["gun_hi"],
        bot_facet_pts=rect_pts(brl_f, y_brl + muz_h * 0.48, muz_f, y_brl + muz_h + 2), bot_rgb=pal["gun_dark"],
    )
    port_w = (muz_f - brl_f - 20.0) / muz_ports - 5.5
    for pi in range(muz_ports):
        px = brl_f + 10.5 + pi * (port_w + 8.0)
        fill_flat(canvas, np.minimum(poly_mask(rect_pts(px, y_brl - muz_h * 0.52, px + port_w, y_brl + muz_h * 0.52)), m_mb), pal["cavity"])


def build_integrated_mech_amr(caliber: str, livery: str) -> dict[str, tuple[Image.Image, Image.Image]]:
    pal = get_palette(livery)
    sep = pal["sep"]
    canvas = np.zeros((SS, SS, 3), dtype=np.float32)
    sil = np.zeros((SS, SS), dtype=np.uint8)

    if caliber == "127mm":
        y_brl = 484.0
        x_buf_tip = 136.0
        x_back = 180.0
        bp_w = 20.0
        x_box_f = 446.0
        box_y0, box_y1 = 444.0, 524.0
        mag_x0, mag_x1, mag_y1 = 232.0, 340.0, 590.0
        trun_w = 20.0
        jkt_f, jkt_r = 574.0, 16.5
        jkt_holes, jkt_mode = 5, "double_round"
        mag_flutes, mag_cross = 2, False
        opt_scale = 0.82
    elif caliber == "145mm":
        y_brl = 484.0
        x_buf_tip = 86.0
        x_back = 136.0
        bp_w = 24.0
        x_box_f = 458.0
        box_y0, box_y1 = 436.0, 530.0
        mag_x0, mag_x1, mag_y1 = 212.0, 350.0, 608.0
        trun_w = 22.0
        jkt_f, jkt_r = 668.0, 19.5
        jkt_holes, jkt_mode = 6, "stagger_round"
        mag_flutes, mag_cross = 3, False
        opt_scale = 0.89
    elif caliber == "20mm":
        y_brl = 484.0
        x_buf_tip = 36.0
        x_back = 96.0
        bp_w = 26.0
        x_box_f = 468.0
        box_y0, box_y1 = 424.0, 536.0
        mag_x0, mag_x1, mag_y1 = 198.0, 366.0, 628.0
        trun_w = 24.0
        jkt_f, jkt_r = 710.0, 22.2
        jkt_holes, jkt_mode = 7, "double_slot"
        mag_flutes, mag_cross = 3, True
        opt_scale = 0.96
    else:
        raise ValueError(caliber)

    rx0 = x_back + bp_w

    draw_stamped_steel_magazine(
        canvas, sil, mag_x0, mag_x1, box_y1 - 2.0, mag_y1,
        flutes=mag_flutes, pal=pal, tilt_px=0.0, cross_rib=mag_cross,
    )

    lug_x0 = mag_x1 + 8.0
    lug_x1 = x_box_f
    lug_h = 23.0 if caliber == "127mm" else (25.0 if caliber == "145mm" else 27.0)
    lug_y1 = box_y1 + lug_h
    lug_pts = [
        (lug_x0, box_y1 - 2.0), (lug_x1, box_y1 - 2.0), (lug_x1, box_y1 + 5.0),
        (lug_x1 - 11.0, lug_y1), (lug_x0 + 8.0, lug_y1), (lug_x0, box_y1 + 8.0),
    ]
    m_lug = paint_part(
        canvas, sil, lug_pts, pal["gun_dark"], sep_rgb=sep, sep_px=3.0,
        bot_facet_pts=rect_pts(lug_x0, lug_y1 - 7.5, lug_x1, lug_y1),
        bot_rgb=scale_rgb(pal["gun_dark"], 0.80),
    )
    for px in (lug_x0 + 18.0, lug_x1 - 20.0):
        py_pin = box_y1 + lug_h * 0.48
        fill_flat(canvas, np.minimum(circle_mask(px, py_pin, 5.2), m_lug), pal["piston"])
        fill_flat(canvas, np.minimum(circle_mask(px, py_pin, 2.2), m_lug), pal["cavity"])

    buf_r = 12.5 if caliber == "127mm" else (15.0 if caliber == "145mm" else 17.5)
    y_buf = y_brl - (6.0 if caliber != "20mm" else 10.0)
    paint_cylinder_h(
        canvas, sil, x_buf_tip, x_back + 2.0, y_buf, buf_r * 0.94, buf_r,
        col_mid=pal["gun_mid"], col_hi=pal["gun_hi"], col_lo=pal["gun_dark"],
        sep_rgb=sep, sep_px=3.0,
    )
    paint_part(
        canvas, sil,
        machined_box_pts(x_buf_tip, y_buf - buf_r * 0.76, x_buf_tip + 9.0, y_buf + buf_r * 0.76, 2.0, 0.0, 0.0, 2.0),
        pal["gun_dark"], sep_rgb=sep, sep_px=2.4,
    )

    sol_x0 = x_buf_tip + (8.0 if caliber == "127mm" else 10.0)
    sol_y0 = y_buf + buf_r + 2.5
    sol_y1 = box_y1 - 3.0
    sol_pts = machined_box_pts(sol_x0, sol_y0, x_back + 2.0, sol_y1, 2.5, 0.0, 0.0, 3.0)
    m_sol = paint_part(
        canvas, sil, sol_pts, pal["fcs_mid"], sep_rgb=sep, sep_px=2.8,
        top_facet_pts=rect_pts(sol_x0, sol_y0, x_back + 2.0, sol_y0 + 6.5),
        bot_facet_pts=rect_pts(sol_x0, sol_y1 - 6.5, x_back + 2.0, sol_y1),
    )
    fill_flat(canvas, np.minimum(poly_mask(rect_pts(sol_x0 + 5.0, (sol_y0 + sol_y1) * 0.5 - 3.5, x_back - 5.0, (sol_y0 + sol_y1) * 0.5 + 3.5)), m_sol), pal["seam"])

    backplate_pts = machined_box_pts(x_back, box_y0 - 5.0, rx0, box_y1 + 5.0, 2.5, 1.5, 1.5, 2.5)
    m_bp = paint_part(
        canvas, sil, backplate_pts, pal["gun_dark"], sep_rgb=sep, sep_px=3.2,
        top_facet_pts=rect_pts(x_back, box_y0 - 5.0, rx0, box_y0 + 9.0), top_rgb=pal["gun_mid"],
    )
    fill_flat(canvas, np.minimum(poly_mask(rect_pts(x_back + 5.0, box_y0 + 14.0, rx0 - 5.0, box_y1 - 14.0)), m_bp), pal["gun_mid"])

    fc = 0.0 if caliber == "20mm" else 5.0
    box_pts = machined_box_pts(rx0, box_y0, x_box_f, box_y1, c_tl=0.0, c_tr=fc, c_br=0.0, c_bl=0.0)
    m_box = paint_part(
        canvas, sil, box_pts, pal["body_mid"], sep_rgb=sep, sep_px=3.4,
        top_facet_pts=rect_pts(rx0, box_y0, x_box_f, box_y0 + 13.0), top_rgb=pal["body_hi"],
        bot_facet_pts=rect_pts(rx0, box_y1 - 13.0, x_box_f, box_y1), bot_rgb=pal["body_dark"],
    )

    low_band = machined_box_pts(rx0 + 14.0, y_brl + 15.0, x_box_f - 14.0, box_y1 - 13.0, 1.5, 1.5, 1.5, 1.5)
    fill_flat(canvas, np.minimum(poly_mask(low_band), m_box), pal["body_dark"])
    stroke_line(canvas, [(rx0 + 14.0, y_brl + 15.0), (x_box_f - 14.0, y_brl + 15.0)], pal["seam"], 2.0, clip_mask=m_box)

    cover_pts = machined_box_pts(rx0 + 8.0, box_y0 - 6.5, x_box_f - 14.0, box_y0 + 11.0, 2.5, 4.0, 0.0, 0.0)
    m_cov = paint_part(
        canvas, sil, cover_pts, pal["upper_mid"], sep_rgb=sep, sep_px=2.8,
        top_facet_pts=rect_pts(rx0 + 8.0, box_y0 - 6.5, x_box_f - 14.0, box_y0 + 1.5), top_rgb=pal["upper_hi"],
    )
    fill_flat(canvas, np.minimum(poly_mask(rect_pts(x_box_f - 32.0, box_y0 - 2.0, x_box_f - 18.0, box_y0 + 7.0)), m_cov), pal["gun_dark"])

    ej_x0 = mag_x0 + 36.0
    ej_x1 = mag_x1 + 2.0
    draw_ejection_port_with_bolt(canvas, m_box, ej_x0, y_brl - 10.5, ej_x1, y_brl + 11.5, pal, track_x1=x_box_f - 22.0)

    pawl_x0 = rx0 + 24.0
    pawl_x1 = ej_x0 - 8.0
    pawl_pts = [(pawl_x0, box_y0 + 5.0), (pawl_x1, box_y0 + 5.0), (pawl_x1, y_brl - 2.0), (pawl_x1 - 12.0, y_brl + 8.0), (pawl_x0, y_brl + 8.0)]
    m_pawl = paint_part(
        canvas, sil, pawl_pts, pal["shroud_plate"], sep_rgb=sep, sep_px=2.8,
        top_facet_pts=rect_pts(pawl_x0, box_y0 + 5.0, pawl_x1, box_y0 + 12.5), top_rgb=pal["upper_hi"],
        bot_facet_pts=rect_pts(pawl_x0, y_brl + 1.0, pawl_x1, y_brl + 8.0), bot_rgb=pal["body_dark"],
    )
    stroke_line(canvas, [(pawl_x0 + 9.0, box_y0 + 15.0), (pawl_x1 - 13.0, y_brl - 1.0)], pal["seam"], 3.2, clip_mask=m_pawl)

    fill_flat(canvas, np.minimum(poly_mask(rect_pts(rx0 + 12.0, box_y0 + 22.0, rx0 + 19.0, box_y1 - 21.0)), m_box), pal["marking"])
    for rvy in (box_y0 + 24.0, box_y1 - 24.0):
        fill_flat(canvas, np.minimum(poly_mask(rect_pts(x_box_f - 14.0, rvy - 3.2, x_box_f - 6.0, rvy + 3.2)), m_box), pal["seam"])

    x_trun_f = x_box_f + trun_w
    if caliber == "20mm":
        y_rec = y_brl + 34.5
        x_yoke_0 = jkt_f
        x_yoke_1 = jkt_f + 20.0

        paint_cylinder_h(
            canvas, sil, x_trun_f - 2.0, x_yoke_0 + 2.0, y_rec, 9.2, 8.8,
            col_mid=pal["gun_mid"], col_hi=pal["gun_hi"], col_lo=pal["gun_dark"],
            sep_rgb=sep, sep_px=2.8,
        )
        paint_milled_perforated_shroud(
            canvas, sil, x_trun_f - 2.0, x_yoke_0 + 2.0, y_brl, jkt_r, jkt_r - 1.0,
            n_cols=jkt_holes, mode=jkt_mode, pal=pal, use_body_coat=True,
        )

        trun_top = y_brl - jkt_r - 5.5
        m_tr = paint_part(
            canvas, sil,
            machined_box_pts(x_box_f, trun_top, x_trun_f, box_y1, c_tl=0.0, c_tr=2.8, c_br=2.8, c_bl=0.0),
            pal["gun_mid"], sep_rgb=sep, sep_px=3.2,
            top_facet_pts=rect_pts(x_box_f, trun_top, x_trun_f, trun_top + 12.0), top_rgb=pal["gun_hi"],
            bot_facet_pts=rect_pts(x_box_f, box_y1 - 12.0, x_trun_f, box_y1), bot_rgb=pal["gun_dark"],
        )
        stroke_line(canvas, [(x_box_f + 3, y_brl + jkt_r + 2.0), (x_trun_f - 3, y_brl + jkt_r + 2.0)], pal["seam"], 2.2, clip_mask=m_tr)

        yoke_top = y_brl - (jkt_r - 1.0) - 5.0
        yoke_bot = 535.5
        m_yk = paint_part(
            canvas, sil,
            machined_box_pts(x_yoke_0, yoke_top, x_yoke_1, yoke_bot, 2.0, 2.8, 2.8, 2.0),
            pal["gun_mid"], sep_rgb=sep, sep_px=3.2,
            top_facet_pts=rect_pts(x_yoke_0, yoke_top, x_yoke_1, yoke_top + 11.0), top_rgb=pal["gun_hi"],
            bot_facet_pts=rect_pts(x_yoke_0, yoke_bot - 11.5, x_yoke_1, yoke_bot), bot_rgb=pal["gun_dark"],
        )
        stroke_line(canvas, [(x_yoke_0 + 3, y_brl + jkt_r + 1.5), (x_yoke_1 - 3, y_brl + jkt_r + 1.5)], pal["seam"], 2.2, clip_mask=m_yk)
    else:
        paint_milled_perforated_shroud(
            canvas, sil, x_trun_f - 2.0, jkt_f + 2.0, y_brl, jkt_r, jkt_r - 1.0,
            n_cols=jkt_holes, mode=jkt_mode, pal=pal, use_body_coat=True,
        )
        trun_h = jkt_r + 5.8
        paint_part(
            canvas, sil,
            machined_box_pts(x_box_f, y_brl - trun_h, x_trun_f, y_brl + trun_h, c_tl=0.0, c_tr=2.5, c_br=2.5, c_bl=0.0),
            pal["gun_mid"], sep_rgb=sep, sep_px=3.2,
            top_facet_pts=rect_pts(x_box_f, y_brl - trun_h, x_trun_f, y_brl - trun_h * 0.42), top_rgb=pal["gun_hi"],
            bot_facet_pts=rect_pts(x_box_f, y_brl + trun_h * 0.42, x_trun_f, y_brl + trun_h), bot_rgb=pal["gun_dark"],
        )
        cap_h = (jkt_r - 1.0) + 3.8
        paint_part(
            canvas, sil,
            machined_box_pts(jkt_f, y_brl - cap_h, jkt_f + 14.0, y_brl + cap_h, 1.5, 2.2, 2.2, 1.5),
            pal["gun_mid"], sep_rgb=sep, sep_px=3.0,
            top_facet_pts=rect_pts(jkt_f, y_brl - cap_h, jkt_f + 14.0, y_brl - cap_h * 0.42), top_rgb=pal["gun_hi"],
            bot_facet_pts=rect_pts(jkt_f, y_brl + cap_h * 0.42, jkt_f + 14.0, y_brl + cap_h), bot_rgb=pal["gun_dark"],
        )

    rail_span = 166.0 if caliber == "127mm" else (184.0 if caliber == "145mm" else 204.0)
    rail_cx = rx0 + (x_box_f - rx0) * 0.52
    rail_x0 = rail_cx - rail_span * 0.5
    rail_x1 = rail_cx + rail_span * 0.5
    if OPTIC_MODE == "all":
        draw_picatinny_rail(canvas, sil, rail_x0, rail_x1, box_y0 - 6.5, 9.5, pal, teeth_up=True)
        draw_scope_with_piggyback_fcs(
            canvas, sil,
            x_center=rail_cx + 4.0,
            y_rail_top=box_y0 - 16.0,
            scale=opt_scale,
            pal=pal,
            low_profile=True,
        )

    # 1. Static Chassis layer
    chassis_1024, chassis_512 = apply_outlines_and_downsample(canvas, sil, out_px_list=(OUT_SIZE, PREVIEW_SIZE))

    # 2. Standalone Moving Barrel layer (with 28px breech sleeve extending into shroud)
    b_canvas = np.zeros((SS, SS, 3), dtype=np.float32)
    b_sil = np.zeros((SS, SS), dtype=np.uint8)
    _draw_integrated_barrel_assembly(b_canvas, b_sil, caliber, pal, breech_ext=BREECH_EXTENSION_1024)
    barrel_1024, barrel_512 = apply_outlines_and_downsample(b_canvas, b_sil, out_px_list=(OUT_SIZE, PREVIEW_SIZE))

    # 3. Unified Full layer
    _draw_integrated_barrel_assembly(canvas, sil, caliber, pal, breech_ext=0.0)
    full_1024, full_512 = apply_outlines_and_downsample(canvas, sil, out_px_list=(OUT_SIZE, PREVIEW_SIZE))

    return {
        "Full": (full_1024, full_512),
        "Chassis": (chassis_1024, chassis_512),
        "Barrel": (barrel_1024, barrel_512),
    }


def load_font(size: int):
    for p in [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\arial.ttf"]:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def composite_recoil_frame(chassis_512: Image.Image, barrel_512: Image.Image, shift_px_512: int) -> Image.Image:
    """Simulates RimWorld's DrawEquipmentAiming: Barrel at y - 0.002f shifted left by shift_px_512,
    Chassis drawn cleanly on top at (0, 0).
    """
    frame = Image.new("RGBA", (PREVIEW_SIZE, PREVIEW_SIZE), (0, 0, 0, 0))
    frame.alpha_composite(barrel_512, (-shift_px_512, 0))
    frame.alpha_composite(chassis_512, (0, 0))
    return frame


def build_recoil_3frame_qa_board(layers_512: dict[tuple[str, str, str, str], Image.Image], out_path: Path):
    """3-frame comparison sheet: Static (0%) | Max Recoil (100%) | Half Return (45%)
    for all 6 weapons, composited strictly from the deployed 512x512 Chassis + Barrel PNGs.
    """
    f_h1 = load_font(22)
    f_h2 = load_font(15)
    f_sub = load_font(13)

    rows_spec = [
        ("Bullpup", "127mm", "BlackIron", "MWM 反器材步枪 (12.7mm 无托 · 黑铁)"),
        ("Bullpup", "145mm", "DesertTan", "MWH 重型反器材步枪 (14.5mm 无托 · 沙漠沙)"),
        ("Bullpup", "20mm", "MilitaryOlive", "MWSAC 半自动机炮 (20mm 无托 · 军工橄榄绿)"),
        ("Integrated", "127mm", "BlackIron", "机载 MWM 反器材步枪 (12.7mm 机载 · 黑铁)"),
        ("Integrated", "145mm", "DesertTan", "机载 MWH 重型反器材步枪 (14.5mm 机载 · 沙漠沙)"),
        ("Integrated", "20mm", "MilitaryOlive", "机载 MWSAC 半自动机炮 (20mm 机载 · 军工橄榄绿)"),
    ]

    W = 1680
    header_h = 78
    row_h = 196
    H = header_h + len(rows_spec) * row_h + 20
    sheet = Image.new("RGBA", (W, H), (24, 27, 31, 255))
    d = ImageDraw.Draw(sheet)

    d.text((22, 14), "GM6 Lynx 式枪管长行程后坐分层动画 · 3帧实机合成检验 (512×512 Barrel + Chassis)", fill=(242, 245, 250, 255), font=f_h1)
    d.text((22, 46), "左：静态待发 (0% 行程)   |   中：开火最大后坐缩进 (100% 行程)   |   右：液压阻尼半复位 (45% 行程)   |   红虚线=静态枪口基准线", fill=(178, 186, 196, 255), font=f_sub)

    col_w = (W - 48) // 3
    frame_labels = [("静态 (0%)", 0.0), ("最大后坐 (100%)", 1.0), ("半复位 (45%)", 0.45)]

    for r_idx, (cfg, cal, liv, title) in enumerate(rows_spec):
        y0 = header_h + r_idx * row_h
        max_shift_512 = int(round(RECOIL_TRAVEL_1024[cal] * (PREVIEW_SIZE / OUT_SIZE)))
        ch = layers_512[(cfg, cal, liv, "Chassis")]
        br = layers_512[(cfg, cal, liv, "Barrel")]

        # Reference muzzle x in static frame (512 space)
        static_frame = composite_recoil_frame(ch, br, 0)
        static_bb = static_frame.getbbox()
        muzzle_x_ref = static_bb[2] if static_bb else 480

        for c_idx, (flbl, frac) in enumerate(frame_labels):
            x0 = 16 + c_idx * (col_w + 8)
            bg = (190, 195, 201, 255) if liv == "BlackIron" else ((104, 99, 88, 255) if liv == "DesertTan" else (118, 124, 114, 255))
            d.rectangle([x0, y0, x0 + col_w, y0 + row_h - 8], fill=bg, outline=(90, 96, 104, 255))
            d.rectangle([x0 + 1, y0 + 1, x0 + col_w - 1, y0 + 30], fill=(34, 38, 44, 255))
            shift_px = int(round(max_shift_512 * frac))
            hdr_txt = f"{title} · {flbl}" if c_idx == 0 else f"{flbl}  (后缩 -{shift_px}px / 512)"
            d.text((x0 + 10, y0 + 6), hdr_txt, fill=(238, 242, 248, 255), font=f_sub if c_idx > 0 else f_h2)

            comp = composite_recoil_frame(ch, br, shift_px)
            # Crop vertical band around weapon (y=130..370 in 512px) for crisp large view
            crop = comp.crop((0, 140, 512, 355))
            # Scale uniformly to fit cell
            sc = min((col_w - 24) / crop.width, (row_h - 46) / crop.height)
            rw = int(round(crop.width * sc))
            rh = int(round(crop.height * sc))
            rs = crop.resize((rw, rh), Image.Resampling.LANCZOS)
            px = x0 + (col_w - rw) // 2
            py = y0 + 34 + (row_h - 46 - rh) // 2
            sheet.alpha_composite(rs, (px, py))

            # Draw subtle red vertical reference line at static muzzle x to make travel unmistakable
            ref_line_x = px + int(round(muzzle_x_ref * sc))
            for dy in range(py + 6, py + rh - 6, 8):
                d.line([(ref_line_x, dy), (ref_line_x, min(dy + 4, py + rh - 6))], fill=(210, 52, 52, 220), width=2)

    sheet.convert("RGB").save(out_path)


def main():
    global OPTIC_MODE
    ap = argparse.ArgumentParser(description="Generate StarCCT MW anti-materiel weapon family sprites.")
    ap.add_argument("--optic", choices=("all", "bullpup", "none"), default="all", help="Modular scope + piggyback FCS mode (default: all)")
    args = ap.parse_args()
    OPTIC_MODE = args.optic

    ARCHIVAL_DIR.mkdir(parents=True, exist_ok=True)
    RUNTIME_PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    FORMAL_TEX_DIR.mkdir(parents=True, exist_ok=True)

    layers_512: dict[tuple[str, str, str, str], Image.Image] = {}
    metrics: dict[str, dict] = {}
    total_formal = 0

    for cfg in CONFIGS:
        for cal in CALIBERS:
            for liv in LIVERIES:
                out = build_bullpup_amr(cal, liv) if cfg == "Bullpup" else build_integrated_mech_amr(cal, liv)
                for layer_name, (im_1024, im_512) in out.items():
                    suffix = "" if layer_name == "Full" else f"_{layer_name}"
                    fname = f"MechAMR_{cfg}_{cal}_{liv}{suffix}.png"

                    p1024 = ARCHIVAL_DIR / fname
                    p512 = RUNTIME_PREVIEW_DIR / fname
                    pformal = FORMAL_TEX_DIR / fname
                    im_1024.save(p1024)
                    im_512.save(p512)
                    im_512.save(pformal)
                    total_formal += 1

                    m1024 = inspect_sprite(im_1024)
                    m512 = inspect_sprite(im_512)
                    assert m1024["trans_rgb_nonzero"] == 0 and m1024["semi_nonblack"] == 0, f"1024 AA violation in {fname}"
                    assert m512["trans_rgb_nonzero"] == 0 and m512["semi_nonblack"] == 0, f"512 AA violation in {fname}"
                    m512["sha256_512"] = hashlib.sha256(pformal.read_bytes()).hexdigest()
                    metrics[fname] = m512
                    layers_512[(cfg, cal, liv, layer_name)] = im_512

    (OUT_ROOT / "texture_metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")

    p_qa = OUT_ROOT / "AMR_LongRecoil_3Frame_QA.png"
    build_recoil_3frame_qa_board(layers_512, p_qa)
    print(f"Generated & verified {total_formal} formal 512x512 PNGs (all trans_rgb_nonzero==0, semi_nonblack==0).")
    print(f"Saved 3-frame recoil QA board: {p_qa}")


if __name__ == "__main__":
    main()