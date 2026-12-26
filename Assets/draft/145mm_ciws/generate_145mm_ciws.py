"""Fast, deterministic DMS-grade hard-planar vector texture generator for
StarCCT's original "超轻型近防系统" (Zhuhai Airshow 14.5mm Programmable Anti-Drone RWS
& 3-Barrel Frustum Rotary CIWS).

Art & Industrial Design Identity:
  1. Original PLA / Zhuhai Airshow / StarCCT Red-Banner Guard silhouette (NOT a Soviet Kord clone!):
     - Stealth-faceted octagonal slewing cradle (echoing Yangtze Tortoise's 12-gon hull & Red Gun 105mm).
     - Signature rear-top tilted square Flat-Panel AESA Anti-Drone Radar (with cross microstrip array seams & elevation actuators).
     - Flush port-side stealth-chamfered enclosed programmable-ammo cassette & armored feed bridge (no exposed Soviet curved brass belt or cantilevered Kord box).
     - Compact starboard-forward faceted gimbaled EO/IR + laser fire-control sight turret.
     - Exposed slender high-velocity 14.5x114mm KPV heavy barrel with tapered frustum root shroud, perforated cooling jacket, muzzle electromagnetic fuze-programmer coil, and rectangular multi-port brake.
  2. Zero-plastic hard-planar metallic rendering:
     - ~85-90% pure flat hard-edged steel facets + crisp dark structural part-separation borders.
     - Zero pillow-emboss bevels, zero Gaussian drop-shadow blur, zero grain noise, zero neon toy glass.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import distance_transform_edt

REPO_ROOT = Path(r"G:\dev\starcct")
DRAFT_ROOT = REPO_ROOT / "Assets" / "draft" / "145mm_ciws"
DEFAULT_OUT_DIR = DRAFT_ROOT / "final"
RUNTIME_WEAP_DIR = REPO_ROOT / "Textures" / "Things" / "Item" / "Equipment" / "WeaponRanged"
RUNTIME_ICON_DIR = REPO_ROOT / "Textures" / "UI" / "Icons"
PIKEMAN_TEX_DIR = REPO_ROOT / "Textures" / "Things" / "Pawn" / "Mech" / "IndustrialPikeman"

REF_KORD = REPO_ROOT / r"Ref\DMS-Core\1.7\Textures\Things\Turrets\DMS_Gun_Kord.png"
REF_DAWNBLADE = REPO_ROOT / r"Ref\DMS-Core\1.7\Textures\Things\Turrets\DMS_Gun_DawnBlade.png"
REF_GATEKEEPER = REPO_ROOT / r"Ref\DMS-Core\1.7\Textures\Things\Turrets\DMS_Gun_GateKeeper.png"

OUT_SIZE = 1024
RUNTIME_SIZE = 512
SS = 2048
K = SS / OUT_SIZE  # 2.0

DT_Y0 = int(170 * K)
DT_Y1 = int(854 * K)

TRI_VARIANTS = [
    ("desert_show", "CIWS145_TriBarrel_DesertShow.png", "Tri-Barrel A: Desert Camo (Frustum Truss)"),
    ("dms_black_iron", "CIWS145_TriBarrel_DMSBlackIron.png", "Tri-Barrel B: Black-Iron (Frustum Truss)"),
    ("military_olive", "CIWS145_TriBarrel_MilitaryOlive.png", "Tri-Barrel C: Military Olive (Frustum Truss)"),
]

SINGLE_VARIANTS = [
    ("dms_black_iron", "RWS145_SingleBarrel_DMSBlackIron.png", "UltralightCIWS145_BlackIron.png", "BlackIron", "Original Zhuhai 14.5mm CIWS RWS: Black-Iron"),
    ("military_olive", "RWS145_SingleBarrel_MilitaryOlive.png", "UltralightCIWS145_GreenCamo.png", "GreenCamo", "Original Zhuhai 14.5mm CIWS RWS: Military Olive"),
    ("desert_camo", "RWS145_SingleBarrel_DesertCamo.png", "UltralightCIWS145_DesertCamo.png", "DesertCamo", "Original Zhuhai 14.5mm CIWS RWS: Desert Camo"),
    ("red_white_mecha", "RWS145_SingleBarrel_RedWhiteMecha.png", "UltralightCIWS145_RedWhiteMecha.png", "RedWhiteMecha", "Original Zhuhai 14.5mm CIWS RWS: Red-White Mecha"),
]


def hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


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


def rect_pts(x0: float, y0: float, x1: float, y1: float):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def chamfer_rect_pts(x0: float, y0: float, x1: float, y1: float, c: float):
    c = min(c, abs(x1 - x0) * 0.48, abs(y1 - y0) * 0.48)
    return [
        (x0 + c, y0),
        (x1 - c, y0),
        (x1, y0 + c),
        (x1, y1 - c),
        (x1 - c, y1),
        (x0 + c, y1),
        (x0, y1 - c),
        (x0, y0 + c),
    ]


def reg_ngon_pts(cx: float, cy: float, rx: float, ry: float, n: int = 12, phase_deg: float = 15.0):
    pts = []
    for i in range(n):
        a = math.radians(phase_deg + i * (360.0 / n))
        pts.append((cx + math.cos(a) * rx, cy + math.sin(a) * ry))
    return pts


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


def rot_pts(pts, cx: float, cy: float, deg: float):
    rad = math.radians(deg)
    ca, sa = math.cos(rad), math.sin(rad)
    out = []
    for x, y in pts:
        dx, dy = x - cx, y - cy
        out.append((cx + dx * ca - dy * sa, cy + dx * sa + dy * ca))
    return out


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
    opacity: float = 1.0,
):
    if width_design <= 0:
        return
    m = np.zeros((SS, SS), dtype=np.uint8)
    px_w = max(1, int(round(width_design * K)))
    cv2.polylines(m, [_S(pts, K)], isClosed=closed, color=255, thickness=px_w, lineType=cv2.LINE_AA, shift=4)
    if clip_mask is not None:
        m = np.minimum(m, clip_mask)
    fill_flat(canvas, m, color, opacity=opacity)


def paint_dms_part(
    canvas: np.ndarray,
    sil: np.ndarray,
    pts,
    fill_rgb: tuple[int, int, int],
    sep_rgb: tuple[int, int, int] = (20, 20, 20),
    sep_px: float = 3.2,
    light_strip_pts=None,
    shadow_facet_pts=None,
    mask_override: np.ndarray | None = None,
) -> np.ndarray:
    """Hard-planar cold steel component with crisp dark structural separation against lower layers."""
    m = mask_override if mask_override is not None else poly_mask(pts)
    if sep_px > 0:
        k_rad = max(1, int(round(sep_px * K)))
        ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k_rad * 2 + 1, k_rad * 2 + 1))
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

    if shadow_facet_pts is not None:
        sf_m = np.minimum(poly_mask(shadow_facet_pts), m)
        fill_flat(canvas, sf_m, scale_rgb(fill_rgb, 0.84))

    if light_strip_pts is not None:
        ls_m = np.minimum(poly_mask(light_strip_pts), m)
        fill_flat(canvas, ls_m, scale_rgb(fill_rgb, 1.13))

    np.maximum(sil, m, out=sil)
    return m


def apply_flat_camo(
    canvas: np.ndarray,
    target_mask: np.ndarray,
    camo_defs: list[tuple[tuple[int, int, int], list[list[tuple[float, float]]]]],
):
    for col_rgb, poly_list in camo_defs:
        acc = np.zeros((SS, SS), dtype=np.uint8)
        for pts in poly_list:
            np.maximum(acc, poly_mask(pts), out=acc)
        pm = np.minimum(acc, target_mask)
        fill_flat(canvas, pm, col_rgb, opacity=0.95)


def apply_dms_outlines_and_downsample(
    canvas: np.ndarray,
    sil_mask: np.ndarray,
    out_px_list: tuple[int, ...] = (OUT_SIZE,),
    outer_stroke_px: float = 8.6,
    inner_stroke_px: float = 4.2,
) -> list[Image.Image]:
    solid = sil_mask >= 128

    bg_u8 = (~solid).astype(np.uint8)
    _n_labels, labels = cv2.connectedComponents(bg_u8, connectivity=4)
    ext_label = int(labels[0, 0])
    ext_bg = labels == ext_label
    holes_bg = (~solid) & (~ext_bg)

    y0, y1 = DT_Y0, DT_Y1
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
    semi_px = int(((a > 0) & (a < 255)).sum())
    ys, xs = np.where(a > 0)
    bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
    dy_diff = np.abs(rgb[1:, :, :].astype(int) - rgb[:-1, :, :].astype(int)).max(axis=2)
    in_solid = (a[1:, :] == 255) & (a[:-1, :] == 255) & (rgb[1:, :, :].max(axis=2) > 30) & (rgb[:-1, :, :].max(axis=2) > 30)
    flat_ratio = round(float((dy_diff[in_solid] <= 1).mean()), 3) if np.any(in_solid) else 0.0
    mask_int = (a == 255) & (rgb.max(axis=2) >= 25)
    return {
        "size": list(im.size),
        "bbox": bbox,
        "bbox_wh": [bbox[2] - bbox[0] + 1, bbox[3] - bbox[1] + 1],
        "flat_fill_ratio": flat_ratio,
        "trans_rgb_nonzero": trans_nz,
        "semi_nonblack": semi_nz,
        "semi_px": semi_px,
        "rgb_p10": np.percentile(rgb[mask_int], 10, axis=0).astype(int).tolist(),
        "rgb_p50": np.percentile(rgb[mask_int], 50, axis=0).astype(int).tolist(),
        "rgb_p90": np.percentile(rgb[mask_int], 90, axis=0).astype(int).tolist(),
    }


# ---------------------------------------------------------------------------
# Palettes: Pure Neutral Gunmetal + Yangtze Tortoise Matched Liveries
# ---------------------------------------------------------------------------


def get_palette(scheme: str) -> dict:
    if scheme == "dms_black_iron":
        return {
            "sep": (20, 20, 20),
            "base_dark": (68, 68, 68),
            "base_mid": (84, 84, 84),
            "plate_mid": (100, 100, 100),
            "plate_light": (118, 118, 118),
            "radome": (136, 136, 136),
            "radome_grid": (104, 104, 104),
            "seam": (54, 54, 54),
            "gun_dark": (36, 36, 36),
            "gun_mid": (52, 52, 52),
            "gun_hi": (76, 76, 76),
            "cavity": (22, 22, 22),
            "aperture": (34, 34, 34),
            "chute": (80, 80, 80),
            "brass": (146, 118, 56),
            "accent": (178, 62, 54),   # Subtle Red-Banner Guard crimson mark!
            "coil_accent": (176, 134, 56),
            "camo": [],
        }
    if scheme == "military_olive":
        return {
            "sep": (20, 22, 18),
            "base_dark": hex_rgb("#464F38"),
            "base_mid": hex_rgb("#5A6547"),
            "plate_mid": hex_rgb("#737E58"),
            "plate_light": hex_rgb("#8B966C"),
            "radome": hex_rgb("#A3AC8A"),
            "radome_grid": hex_rgb("#767F60"),
            "seam": hex_rgb("#3A422E"),
            "gun_dark": (36, 38, 36),
            "gun_mid": (52, 55, 52),
            "gun_hi": (74, 78, 74),
            "cavity": (22, 24, 22),
            "aperture": (34, 36, 34),
            "chute": (76, 80, 68),
            "brass": (146, 118, 56),
            "accent": hex_rgb("#C9BE96"),
            "coil_accent": hex_rgb("#C9BE96"),
            "camo": [
                (hex_rgb("#495437"), [
                    [(325, 340), (455, 340), (430, 465), (315, 450)],
                    [(495, 550), (615, 550), (635, 655), (515, 655)],
                ]),
                (hex_rgb("#9A946C"), [
                    [(450, 350), (575, 365), (550, 460), (435, 450)],
                    [(390, 565), (485, 565), (465, 655), (375, 645)],
                ]),
            ],
        }
    if scheme in ("desert_camo", "desert_show"):
        return {
            "sep": (24, 21, 18),
            "base_dark": hex_rgb("#857055"),
            "base_mid": hex_rgb("#9E8769"),
            "plate_mid": hex_rgb("#C2B094"),
            "plate_light": hex_rgb("#D5C5AA"),
            "radome": hex_rgb("#E3D7C3"),
            "radome_grid": hex_rgb("#B3A288"),
            "seam": hex_rgb("#6B5842"),
            "gun_dark": (38, 38, 38),
            "gun_mid": (54, 54, 54),
            "gun_hi": (76, 76, 76),
            "cavity": (24, 23, 22),
            "aperture": (36, 35, 34),
            "chute": (96, 88, 76),
            "brass": (146, 118, 56),
            "accent": hex_rgb("#614F3D"),
            "coil_accent": hex_rgb("#8C6C49"),
            "camo": [
                (hex_rgb("#8C6C49"), [
                    [(325, 340), (455, 340), (430, 465), (315, 450)],
                    [(500, 550), (615, 550), (635, 655), (520, 655)],
                ]),
                (hex_rgb("#6D7D57"), [
                    [(450, 350), (575, 365), (550, 460), (435, 450)],
                    [(390, 565), (485, 565), (465, 655), (375, 645)],
                ]),
            ],
        }
    if scheme == "red_white_mecha":
        return {
            "sep": (22, 22, 24),
            "base_dark": hex_rgb("#8A2623"),
            "base_mid": hex_rgb("#B23531"),
            "plate_mid": hex_rgb("#CFD5DC"),
            "plate_light": hex_rgb("#E3E7EC"),
            "radome": hex_rgb("#F0F2F5"),
            "radome_grid": hex_rgb("#B4BCC6"),
            "seam": hex_rgb("#8E96A0"),
            "gun_dark": (36, 38, 40),
            "gun_mid": (52, 55, 58),
            "gun_hi": (78, 82, 86),
            "cavity": (20, 22, 24),
            "aperture": (34, 38, 40),
            "chute": (88, 92, 96),
            "brass": (148, 120, 58),
            "accent": hex_rgb("#B23531"),
            "coil_accent": hex_rgb("#D99B38"),
            "camo": [],
        }
    raise ValueError(f"Unknown scheme: {scheme}")


# ---------------------------------------------------------------------------
# WEAPON 1: 14.5mm 3-Barrel Rotary CIWS (Truncated-Pyramid Frustum X-Truss)
# ---------------------------------------------------------------------------


def build_tri_barrel_ciws(scheme: str) -> Image.Image:
    pal = get_palette(scheme)
    canvas = np.zeros((SS, SS, 3), dtype=np.float32)
    sil = np.zeros((SS, SS), dtype=np.uint8)
    y_mid = 540.0

    rcx, rcy, ang = 192.0, 392.0, 34.0
    arm_pts = [(182, 496), (236, 496), (248, 446), (204, 434), (172, 468)]
    paint_dms_part(canvas, sil, arm_pts, pal["base_dark"], pal["sep"], sep_px=0)

    r_back = rot_pts(chamfer_rect_pts(rcx - 62, rcy - 32, rcx + 54, rcy + 40, 6), rcx, rcy, ang)
    paint_dms_part(canvas, sil, r_back, pal["base_mid"], pal["sep"], sep_px=3.0)
    r_face = rot_pts(chamfer_rect_pts(rcx - 70, rcy - 62, rcx + 70, rcy - 18, 5), rcx, rcy, ang)
    m_rf = paint_dms_part(canvas, sil, r_face, pal["radome"], pal["sep"], sep_px=2.8)
    stroke_line(canvas, rot_pts(rect_pts(rcx - 58, rcy - 54, rcx + 58, rcy - 26), rcx, rcy, ang), pal["radome_grid"], 2.2, closed=True, clip_mask=m_rf)

    chute_center = [(298.0 + (i / 16.0) * 208.0, 488.0 - math.sin((i / 16.0) * math.pi) * 92.0 - (i / 16.0) * 4.0) for i in range(17)]
    hw = 21.0
    u_edge, l_edge = [], []
    for i, (px, py) in enumerate(chute_center):
        p0, p1 = chute_center[max(0, i - 1)], chute_center[min(16, i + 1)]
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln, dx / ln
        u_edge.append((px + nx * hw, py + ny * hw))
        l_edge.append((px - nx * hw, py - ny * hw))
    m_chute = paint_dms_part(canvas, sil, u_edge + list(reversed(l_edge)), pal["chute"], pal["sep"], sep_px=3.0)
    for i in range(1, 16):
        u0, l0 = u_edge[i], l_edge[i]
        stroke_line(canvas, [(u0[0] * 0.85 + l0[0] * 0.15, u0[1] * 0.85 + l0[1] * 0.15), (u0[0] * 0.15 + l0[0] * 0.85, u0[1] * 0.15 + l0[1] * 0.85)], pal["cavity"], 3.8, clip_mask=m_chute)
        stroke_line(canvas, [(u0[0] * 0.62 + l0[0] * 0.38, u0[1] * 0.62 + l0[1] * 0.38), (u0[0] * 0.38 + l0[0] * 0.62, u0[1] * 0.38 + l0[1] * 0.62)], pal["brass"], 4.2, clip_mask=m_chute)

    base_pts = [(216, 616), (488, 616), (506, 640), (494, 676), (232, 676), (208, 648)]
    paint_dms_part(canvas, sil, base_pts, pal["base_dark"], pal["sep"], sep_px=3.0)
    paint_dms_part(canvas, sil, chamfer_rect_pts(166, 510, 206, 594, 6), pal["base_mid"], pal["sep"], sep_px=3.0)

    recv_pts = [(198, 496), (308, 478), (498, 478), (528, 488), (528, 592), (498, 618), (218, 618), (190, 588), (190, 518)]
    m_recv = paint_dms_part(
        canvas, sil, recv_pts, pal["plate_mid"], pal["sep"], sep_px=3.4,
        light_strip_pts=[(308, 478), (498, 478), (524, 492), (302, 498)],
        shadow_facet_pts=[(190, 578), (528, 578), (528, 618), (190, 618)],
    )
    if pal["camo"]:
        apply_flat_camo(canvas, m_recv, pal["camo"])
    stroke_line(canvas, [(368, 480), (368, 616)], pal["seam"], 2.8, clip_mask=m_recv)
    stroke_line(canvas, [(480, 480), (480, 616)], pal["seam"], 2.8, clip_mask=m_recv)

    tx0, tx1 = 520.0, 756.0
    h_rear, h_front = 52.0, 27.0

    def f_hh(x: float) -> float:
        t = max(0.0, min(1.0, (x - tx0) / (tx1 - tx0)))
        return h_rear + (h_front - h_rear) * t

    frustum_cav = [(tx0, y_mid - h_rear + 6), (tx1, y_mid - h_front + 4), (tx1, y_mid + h_front - 4), (tx0, y_mid + h_rear - 6)]
    fill_flat(canvas, poly_mask(frustum_cav), pal["cavity"])
    np.maximum(sil, poly_mask(frustum_cav), out=sil)

    brl_r = 5.2
    for off in (-14.5, 0.0, +14.5):
        by0, by1 = y_mid + off * 1.10, y_mid + off * 0.94
        bp = [(518, by0 - brl_r), (982, by1 - brl_r), (982, by1 + brl_r), (518, by0 + brl_r)]
        m_b = poly_mask(bp)
        fill_flat(canvas, m_b, pal["gun_dark"])
        hl = [(520, by0 - brl_r), (980, by1 - brl_r), (980, by1 - 1.5), (520, by0 - 1.5)]
        fill_flat(canvas, np.minimum(poly_mask(hl), m_b), pal["gun_mid"])
        np.maximum(sil, m_b, out=sil)

    for gy in (y_mid - 7.0, y_mid + 7.0):
        stroke_line(canvas, [(756, gy), (976, gy)], pal["cavity"], 3.2)

    paint_dms_part(canvas, sil, chamfer_rect_pts(852, y_mid - 22, 870, y_mid + 22, 2), pal["gun_hi"], pal["sep"], sep_px=2.4)
    m_mc = paint_dms_part(canvas, sil, chamfer_rect_pts(936, y_mid - 24, 968, y_mid + 24, 3), pal["gun_hi"], pal["sep"], sep_px=2.4)
    stroke_line(canvas, [(952, y_mid - 22), (952, y_mid + 22)], pal["cavity"], 2.6, clip_mask=m_mc)
    for off in (-14.5, 0.0, +14.5):
        by = y_mid + off * 0.94
        paint_dms_part(canvas, sil, rect_pts(968, by - 5.6, 986, by + 5.6), pal["gun_dark"], pal["sep"], sep_px=1.6)

    rail_w = 9.5
    top_rail = [(tx0 + 4, y_mid - h_rear), (tx1 - 2, y_mid - h_front), (tx1 - 2, y_mid - h_front + rail_w), (tx0 + 4, y_mid - h_rear + rail_w + 1.0)]
    bot_rail = [(tx0 + 4, y_mid + h_rear - rail_w - 1.0), (tx1 - 2, y_mid + h_front - rail_w), (tx1 - 2, y_mid + h_front), (tx0 + 4, y_mid + h_rear)]
    bay_xs = [532.0, 603.0, 674.0, 745.0]
    tm = np.zeros((SS, SS), dtype=np.uint8)
    for i in range(3):
        bx0, bx1 = bay_xs[i], bay_xs[i + 1]
        h0, h1 = f_hh(bx0) - 5.0, f_hh(bx1) - 5.0
        if i > 0:
            cv2.polylines(tm, [_S([(bx0, y_mid - h0), (bx0, y_mid + h0)])], False, 255, max(1, int(round(7.5 * K))), cv2.LINE_AA, shift=4)
        cv2.polylines(tm, [_S([(bx0 + 2, y_mid - h0 + 1), (bx1 - 2, y_mid + h1 - 1)])], False, 255, max(1, int(round(8.2 * K))), cv2.LINE_AA, shift=4)
        cv2.polylines(tm, [_S([(bx0 + 2, y_mid + h0 - 1), (bx1 - 2, y_mid - h1 + 1)])], False, 255, max(1, int(round(8.2 * K))), cv2.LINE_AA, shift=4)

    paint_dms_part(canvas, sil, [], pal["plate_mid"], pal["sep"], sep_px=2.4, mask_override=tm)
    paint_dms_part(canvas, sil, top_rail, pal["plate_light"], pal["sep"], sep_px=2.2)
    paint_dms_part(canvas, sil, bot_rail, pal["base_mid"], pal["sep"], sep_px=2.2)
    paint_dms_part(canvas, sil, chamfer_rect_pts(504, y_mid - h_rear - 3, 530, y_mid + h_rear + 3, 4), pal["plate_light"], pal["sep"], sep_px=2.6)
    paint_dms_part(canvas, sil, chamfer_rect_pts(744, y_mid - h_front - 2, 764, y_mid + h_front + 2, 3), pal["plate_light"], pal["sep"], sep_px=2.4)

    paint_dms_part(canvas, sil, chamfer_rect_pts(208, 524, 352, 626, 8), pal["base_dark"], pal["sep"], sep_px=3.2)
    m_eo = paint_dms_part(canvas, sil, chamfer_rect_pts(220, 514, 342, 612, 8), pal["radome"], pal["sep"], sep_px=3.0)
    fill_flat(canvas, circle_mask(266, 564, 32.0), pal["seam"])
    fill_flat(canvas, circle_mask(266, 564, 24.0), pal["aperture"])
    fill_flat(canvas, circle_mask(318, 546, 12.0), pal["aperture"])
    fill_flat(canvas, np.minimum(poly_mask(rect_pts(311, 570, 325, 592)), m_eo), pal["aperture"])

    return apply_dms_outlines_and_downsample(canvas, sil, out_px_list=(OUT_SIZE,), outer_stroke_px=8.6, inner_stroke_px=4.2)[0]


# ---------------------------------------------------------------------------
# WEAPON 2: StarCCT Original "超轻型近防系统" (Zhuhai Airshow 14.5mm Anti-Drone RWS)
#           - Faceted Stealth Octagonal Cradle (matching Yangtze Tortoise & Red Gun)
#           - Flush Stealth Chamfered Programmable-Ammo Cassette on Port Side (-Y)
#           - Compact Faceted Gimbaled EO/IR Sight Pod on Starboard Forward Cheek (+Y)
#           - Signature Rear-Top Tilted Square Flat-Panel AESA Radar (Cross Microstrip!)
#           - Tapered Frustum Root Rib + Slender 14.5mm KPV Perforated Barrel + Induction Coil
#           - Pivot strictly at (512, 512), muzzle pointing +X right
# ---------------------------------------------------------------------------


def build_single_barrel_topdown_turret(scheme: str) -> tuple[Image.Image, Image.Image]:
    pal = get_palette(scheme)
    canvas = np.zeros((SS, SS, 3), dtype=np.float32)
    sil = np.zeros((SS, SS), dtype=np.uint8)

    cx, cy = 512.0, 512.0

    # --- 1. Stealth-Faceted Octagonal/12-Gon Slewing Cradle Base centered at (512, 512) ---
    # Matches Yangtze Tortoise's 12-gon cupola ring (distinct from Kord's plain Soviet round disk!)
    cradle_oct = [
        (396, 442), (452, 396), (568, 396), (628, 448),
        (628, 576), (568, 628), (452, 628), (396, 582),
    ]
    m_cradle = paint_dms_part(
        canvas, sil, cradle_oct, pal["base_mid"], pal["sep"], sep_px=0,
        light_strip_pts=[(396, 442), (452, 396), (568, 396), (620, 442), (452, 422)],
        shadow_facet_pts=[(452, 594), (628, 560), (628, 576), (568, 628), (452, 628), (396, 582)],
    )
    # Inner dark turret-ring recess & angular servo cheek bolsters
    fill_flat(canvas, poly_mask(reg_ngon_pts(cx, cy, 86.0, 86.0, n=8, phase_deg=22.5)), pal["base_dark"])
    stroke_line(canvas, [(452, 398), (452, 626)], pal["seam"], 2.4, clip_mask=m_cradle)
    stroke_line(canvas, [(568, 398), (568, 626)], pal["seam"], 2.4, clip_mask=m_cradle)

    # --- 2. Port-Side (-Y, Upper) Stealth-Chamfered Enclosed Programmable-Ammo Cassette ---
    # Flush, angular PLA Zhuhai RWS cassette tucked cleanly along port flank (x = 316..556, y = 338..466)
    ammo_cassette = [
        (316, 376),
        (348, 342),
        (518, 342),
        (566, 384),
        (566, 462),
        (328, 462),
        (316, 444),
    ]
    m_ammo = paint_dms_part(
        canvas, sil, ammo_cassette, pal["plate_mid"], pal["sep"], sep_px=3.4,
        light_strip_pts=[(316, 376), (348, 342), (518, 342), (562, 380), (346, 366)],
        shadow_facet_pts=[(316, 440), (566, 440), (566, 462), (328, 462)],
    )

    # Enclosed Armored Feed-Bridge Cover linking Cassette into KPV Left Feed Port (x = 462..546, y = 442..490)
    feed_bridge = chamfer_rect_pts(460, 436, 548, 492, 6)
    m_bridge = paint_dms_part(
        canvas, sil, feed_bridge, pal["plate_light"], pal["sep"], sep_px=3.0,
        light_strip_pts=rect_pts(460, 436, 548, 452),
    )

    # --- 3. Starboard-Forward (+Y, Lower-Right) Faceted Gimbaled EO/IR + Laser Fire-Control Pod ---
    # Compact modern Chinese RWS hexagonal sensor pod tucked tightly against starboard cheek (x = 468..618, y = 554..664)
    eo_mount = [(436, 550), (596, 550), (610, 568), (586, 650), (452, 650), (426, 616)]
    m_eom = paint_dms_part(
        canvas, sil, eo_mount, pal["plate_mid"], pal["sep"], sep_px=3.4,
        shadow_facet_pts=rect_pts(426, 624, 610, 650),
    )

    if pal["camo"]:
        apply_flat_camo(canvas, np.maximum(np.maximum(m_ammo, m_eom), m_cradle), pal["camo"])

    # Crisp cassette ribs, quick-release latches & Red-Banner Guard tactical stripe on Ammo Cassette
    stroke_line(canvas, [(386, 346), (386, 458)], pal["seam"], 2.6, clip_mask=m_ammo)
    stroke_line(canvas, [(454, 346), (454, 458)], pal["seam"], 2.6, clip_mask=m_ammo)
    fill_flat(canvas, np.minimum(poly_mask(rect_pts(334, 360, 346, 444)), m_ammo), pal["accent"])
    for lx in (482, 504, 526):
        stroke_line(canvas, [(lx, 444), (lx, 482)], pal["seam"], 2.4, clip_mask=m_bridge)

    # Gimbaled EO/IR Optical Turret Ball / Octagon Cap on Starboard Pod + Forward Shrouded Dark Apertures
    eo_ball = reg_ngon_pts(540.0, 602.0, 46.0, 42.0, n=8, phase_deg=22.5)
    m_eob = paint_dms_part(
        canvas, sil, eo_ball, pal["plate_light"], pal["sep"], sep_px=3.0,
        light_strip_pts=rect_pts(490, 558, 590, 582),
        shadow_facet_pts=rect_pts(490, 622, 590, 648),
    )
    # Forward (+X) armored sun-hood & matte charcoal optical slits
    hood_pts = [(578, 574), (618, 580), (618, 626), (578, 632)]
    m_hood = paint_dms_part(canvas, sil, hood_pts, pal["gun_dark"], pal["sep"], sep_px=2.6)
    fill_flat(canvas, np.minimum(poly_mask(rect_pts(602, 584, 615, 604)), m_hood), pal["gun_hi"])
    fill_flat(canvas, np.minimum(poly_mask(rect_pts(602, 610, 615, 622)), m_hood), pal["seam"])
    stroke_line(canvas, [(540, 562), (540, 642)], pal["seam"], 2.0, clip_mask=m_eob)

    # --- 4. CENTRAL SLENDER 14.5x114mm KPV HEAVY MACHINE GUN + FRUSTUM BARREL RIB ---
    # Rear Recoil Buffer & Solenoid Breech Tail (compact & sharp: x = 294..376, half-h = 18px)
    rear_tail = chamfer_rect_pts(294, cy - 18.0, 378, cy + 18.0, 5)
    paint_dms_part(
        canvas, sil, rear_tail, pal["gun_dark"], pal["sep"], sep_px=3.2,
        light_strip_pts=rect_pts(294, cy - 18.0, 378, cy - 8.0),
    )

    # Exposed Long Narrow KPV Receiver (x = 374..612, half-h = 21.5px)
    recv_pts = chamfer_rect_pts(374, cy - 21.5, 612, cy + 21.5, 4)
    m_recv = paint_dms_part(
        canvas, sil, recv_pts, pal["gun_dark"], pal["sep"], sep_px=3.6,
        light_strip_pts=rect_pts(374, cy - 21.5, 612, cy - 11.0),
        shadow_facet_pts=rect_pts(374, cy + 11.0, 612, cy + 21.5),
    )
    # Recessed dark bolt-carrier well & twin steel guide rails (signature mechanical detail)
    fill_flat(canvas, np.minimum(poly_mask(rect_pts(454, cy - 14.0, 536, cy + 14.0)), m_recv), pal["gun_mid"])
    fill_flat(canvas, np.minimum(poly_mask(rect_pts(542, cy - 11.5, 602, cy + 11.5)), m_recv), pal["cavity"])
    fill_flat(canvas, np.minimum(poly_mask(rect_pts(546, cy - 4.5, 598, cy + 4.5)), m_recv), pal["gun_hi"])

    # Sleek Tapered Frustum (Truncated-Pyramid) Barrel Trunnion Shroud (x = 608..708, half-h 28 -> 15.5)
    # Bridges modern stealth RWS cradle cleanly into the slender KPV barrel!
    frustum_outer = [(608, cy - 28.0), (708, cy - 15.5), (708, cy + 15.5), (608, cy + 28.0)]
    m_frus = paint_dms_part(
        canvas, sil, frustum_outer, pal["plate_light"], pal["sep"], sep_px=3.0,
        light_strip_pts=[(608, cy - 28.0), (708, cy - 15.5), (708, cy - 7.0), (608, cy - 16.0)],
        shadow_facet_pts=[(608, cy + 16.0), (708, cy + 7.0), (708, cy + 15.5), (608, cy + 28.0)],
    )
    # Two crisp trapezoidal lightening/cooling cutouts exposing the dark KPV barrel inside
    cut1 = [(622, cy - 16.0), (654, cy - 12.0), (654, cy + 12.0), (622, cy + 16.0)]
    cut2 = [(666, cy - 11.0), (696, cy - 8.0), (696, cy + 8.0), (666, cy + 11.0)]
    fill_flat(canvas, np.minimum(poly_mask(cut1), m_frus), pal["cavity"])
    fill_flat(canvas, np.minimum(poly_mask(cut2), m_frus), pal["cavity"])
    fill_flat(canvas, np.minimum(poly_mask(rect_pts(616, cy - 6.0, 702, cy + 6.0)), m_frus), pal["gun_dark"])

    # Slender Perforated KPV Barrel Jacket Extension (x = 706..788, half-h = 12.2px)
    m_jkt = paint_dms_part(
        canvas, sil, rect_pts(706, cy - 12.2, 788, cy + 12.2), pal["gun_dark"], pal["sep"], sep_px=2.4,
        light_strip_pts=rect_pts(706, cy - 12.2, 788, cy - 5.0),
    )
    for hx in (722, 746, 770):
        fill_flat(canvas, np.minimum(circle_mask(hx, cy - 4.8, 2.8), m_jkt), pal["cavity"])
        fill_flat(canvas, np.minimum(circle_mask(hx, cy + 4.8, 2.8), m_jkt), pal["cavity"])

    # High-Slenderness Exposed 14.5mm Barrel (x = 786..940, half-h = 8.8px -> 7.8px @1024 = slim 9px core @512!)
    brl_pts = [(786, cy - 8.8), (940, cy - 7.8), (940, cy + 7.8), (786, cy + 8.8)]
    m_brl = poly_mask(brl_pts)
    fill_flat(canvas, m_brl, pal["gun_dark"])
    fill_flat(canvas, np.minimum(poly_mask([(786, cy - 7.5), (940, cy - 6.5), (940, cy - 2.0), (786, cy - 2.4)]), m_brl), pal["gun_mid"])
    fill_flat(canvas, np.minimum(poly_mask([(786, cy + 3.6), (940, cy + 3.2), (940, cy + 7.8), (786, cy + 8.8)]), m_brl), pal["cavity"])
    np.maximum(sil, m_brl, out=sil)

    # Signature Zhuhai 2026 Programmable Proximity-Fuze Electromagnetic Induction Setter Drum (x = 886..924, half-h = 11.8px)
    m_prog = paint_dms_part(
        canvas, sil, chamfer_rect_pts(886, cy - 11.8, 924, cy + 11.8, 2.5), pal["gun_hi"], pal["sep"], sep_px=2.2,
        shadow_facet_pts=rect_pts(886, cy + 4.0, 924, cy + 11.8),
    )
    fill_flat(canvas, np.minimum(poly_mask(rect_pts(901, cy - 11.0, 909, cy + 11.0)), m_prog), pal["coil_accent"])

    # Crisp Modern PLA Rectangular Dual-Chamber Muzzle Brake (x = 936..992, half-h = 13.0px)
    mb_pts = chamfer_rect_pts(936, cy - 13.0, 992, cy + 13.0, 3.5)
    m_mb = paint_dms_part(
        canvas, sil, mb_pts, pal["gun_dark"], pal["sep"], sep_px=2.0,
        light_strip_pts=rect_pts(936, cy - 13.0, 992, cy - 5.5),
    )
    for px in (948, 968):
        fill_flat(canvas, np.minimum(poly_mask(rect_pts(px, cy - 7.5, px + 10.0, cy + 7.5)), m_mb), pal["cavity"])

    # --- 5. SIGNATURE CROWN PIECE: Top-Rear Tilted Square Flat-Panel AESA Anti-Drone Radar! ---
    # Mounted elevated on a twin-strut mast over the rear-center/right of the turret (x = 328..454, y = 472..608)
    # Seen from top-down tilted ~40 deg skyward (+X): crisp chamfered ceramic-grey square array with cross microstrip seams!
    mast_base = chamfer_rect_pts(318, 488, 368, 594, 6)
    paint_dms_part(canvas, sil, mast_base, pal["base_dark"], pal["sep"], sep_px=3.4)

    aesa_frame = chamfer_rect_pts(340, 476, 448, 606, 10)
    m_af = paint_dms_part(
        canvas, sil, aesa_frame, pal["base_mid"], pal["sep"], sep_px=3.8,
        shadow_facet_pts=rect_pts(340, 582, 448, 606),
    )
    # Bright ceramic AESA active array face tilted toward +X skyward
    aesa_face = chamfer_rect_pts(354, 488, 440, 594, 7)
    m_rad = paint_dms_part(
        canvas, sil, aesa_face, pal["radome"], pal["sep"], sep_px=2.4,
        light_strip_pts=rect_pts(354, 488, 440, 508),
    )
    # Iconic Zhuhai AESA 4-quadrant cross microstrip array divider & perimeter bezel
    stroke_line(canvas, chamfer_rect_pts(364, 498, 430, 584, 4), pal["radome_grid"], 2.0, closed=True, clip_mask=m_rad)
    stroke_line(canvas, [(397, 498), (397, 584)], pal["radome_grid"], 2.2, clip_mask=m_rad)
    stroke_line(canvas, [(364, 541), (430, 541)], pal["radome_grid"], 2.2, clip_mask=m_rad)

    im_1024, im_512 = apply_dms_outlines_and_downsample(
        canvas, sil, out_px_list=(OUT_SIZE, RUNTIME_SIZE), outer_stroke_px=8.6, inner_stroke_px=4.2
    )
    return im_1024, im_512


# ---------------------------------------------------------------------------
# UI Gizmo Icons (128x128)
# ---------------------------------------------------------------------------


def build_ammo_icons() -> dict[str, Image.Image]:
    icons: dict[str, Image.Image] = {}
    S = 512

    for mode in ("AP", "Prox"):
        img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([36, 36, S - 36, S - 36], radius=48, fill=(28, 30, 32, 238), outline=(96, 100, 104, 255), width=10)

        if mode == "Prox":
            for rad, alpha in [(176, 95), (134, 150), (94, 205)]:
                d.arc([296 - rad, 216 - rad, 296 + rad, 216 + rad], start=-65, end=55, fill=(226, 152, 54, alpha), width=12)
                d.arc([296 - rad, 216 - rad, 296 + rad, 216 + rad], start=115, end=235, fill=(226, 152, 54, alpha // 2), width=8)
            for dx in (-42, 0, 42):
                for dy in (-42, 0, 42):
                    if abs(dx) + abs(dy) > 0:
                        d.rectangle([334 + dx - 6, 178 + dy - 6, 334 + dx + 6, 178 + dy + 6], fill=(234, 172, 68, 170))
        else:
            d.line([(290, 110), (392, 212)], fill=(180, 192, 204, 215), width=14)
            d.line([(324, 88), (414, 178)], fill=(180, 192, 204, 145), width=10)

        cx0, cy0 = 236.0, 276.0
        ang = -45.0

        def rpoly(pts):
            return [(round(x), round(y)) for x, y in rot_pts(pts, cx0, cy0, ang)]

        case_pts = [
            (cx0 - 150, cy0 - 34), (cx0 - 12, cy0 - 32), (cx0 + 18, cy0 - 20), (cx0 + 38, cy0 - 20),
            (cx0 + 38, cy0 + 20), (cx0 + 18, cy0 + 20), (cx0 - 12, cy0 + 32), (cx0 - 150, cy0 + 34),
        ]
        d.polygon(rpoly(rect_pts(cx0 - 164, cy0 - 36, cx0 - 148, cy0 + 36)), fill=(122, 98, 52, 255), outline=(14, 16, 18, 255))
        d.polygon(rpoly(case_pts), fill=(168, 136, 74, 255), outline=(14, 16, 18, 255))
        d.polygon(rpoly(rect_pts(cx0 - 144, cy0 - 22, cx0 - 16, cy0 - 6)), fill=(204, 174, 104, 180))

        if mode == "AP":
            proj_pts = [(cx0 + 38, cy0 - 19), (cx0 + 116, cy0 - 15), (cx0 + 192, cy0), (cx0 + 116, cy0 + 15), (cx0 + 38, cy0 + 19)]
            d.polygon(rpoly(proj_pts), fill=(72, 76, 80, 255), outline=(14, 16, 18, 255))
            d.polygon(rpoly([(cx0 + 110, cy0 - 10), (cx0 + 190, cy0), (cx0 + 110, cy0 + 10)]), fill=(208, 214, 220, 255))
            d.polygon(rpoly(rect_pts(cx0 + 64, cy0 - 17, cx0 + 80, cy0 + 17)), fill=(184, 58, 52, 255))
        else:
            proj_pts = [(cx0 + 38, cy0 - 20), (cx0 + 126, cy0 - 17), (cx0 + 180, cy0 - 6), (cx0 + 180, cy0 + 6), (cx0 + 126, cy0 + 17), (cx0 + 38, cy0 + 20)]
            d.polygon(rpoly(proj_pts), fill=(84, 88, 82, 255), outline=(14, 16, 18, 255))
            d.polygon(rpoly(rect_pts(cx0 + 72, cy0 - 19, cx0 + 92, cy0 + 19)), fill=(228, 164, 58, 255))
            d.polygon(rpoly([(cx0 + 134, cy0 - 14), (cx0 + 180, cy0 - 6), (cx0 + 180, cy0 + 6), (cx0 + 134, cy0 + 14)]), fill=(214, 118, 42, 255))

        arr = np.array(img.resize((128, 128), Image.Resampling.LANCZOS))
        arr[arr[:, :, 3] == 0, :3] = 0
        icons[mode] = Image.fromarray(arr, mode="RGBA")

    return icons


# ---------------------------------------------------------------------------
# QA Showcases
# ---------------------------------------------------------------------------


def load_font(size: int):
    for p in [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\arial.ttf"]:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def build_showcase(tri_sprites: dict[str, Image.Image], single_sprites: dict[str, Image.Image], out_path: Path):
    refs = []
    for lbl, p in [
        ("DMS REF: Killdozer Kord RWS (Contrast: Soviet Round Disk & Exposed Brass Belt)", REF_KORD),
        ("DMS REF: DawnBlade (TurretTop)", REF_DAWNBLADE),
        ("DMS REF: GateKeeper CIWS (TurretTop)", REF_GATEKEEPER),
    ]:
        if p.exists():
            refs.append((lbl, Image.open(p).convert("RGBA")))

    entries = [
        ("STARCCT ORIGINAL [BlackIron]: 超轻型近防系统 (珠海14.5mm相控阵隐身折面RWS)", single_sprites["dms_black_iron"]),
        ("STARCCT ORIGINAL [GreenCamo]: 超轻型近防系统 (军绿几何迷彩)", single_sprites["military_olive"]),
        ("STARCCT ORIGINAL [DesertCamo]: 超轻型近防系统 (戈壁沙漠迷彩)", single_sprites["desert_camo"]),
        ("STARCCT ORIGINAL [RedWhiteMecha]: 超轻型近防系统 (红白机甲风)", single_sprites["red_white_mecha"]),
        ("TRI-BARREL A [Frustum Truss]: 14.5mm 3-Barrel Rotary CIWS (Desert)", tri_sprites["desert_show"]),
        ("TRI-BARREL B [Frustum Truss]: 14.5mm 3-Barrel Rotary CIWS (Black-Iron)", tri_sprites["dms_black_iron"]),
        ("TRI-BARREL C [Frustum Truss]: 14.5mm 3-Barrel Rotary CIWS (Military Olive)", tri_sprites["military_olive"]),
    ] + refs

    f_lbl = load_font(16)
    W = 1660
    row_h = 184
    H = len(entries) * row_h + 24
    sheet = Image.new("RGBA", (W, H), (24, 27, 31, 255))
    draw = ImageDraw.Draw(sheet)

    col_w = 810
    for idx, (title, im) in enumerate(entries):
        y0 = 12 + idx * row_h
        draw.rectangle([14, y0, 14 + col_w, y0 + row_h - 10], fill=(210, 214, 218, 255), outline=(84, 90, 98, 255))
        draw.text((24, y0 + 7), title + "  [Light UI]", fill=(20, 22, 26, 255), font=f_lbl)
        rx0 = 14 + col_w + 12
        draw.rectangle([rx0, y0, rx0 + col_w, y0 + row_h - 10], fill=(92, 86, 70, 255), outline=(58, 54, 44, 255))
        draw.text((rx0 + 12, y0 + 7), title + "  [RimWorld Terrain]", fill=(238, 234, 222, 255), font=f_lbl)

        crop = im.crop(im.getbbox())
        sc = min((col_w - 48) / crop.width, (row_h - 46) / crop.height)
        rs = crop.resize((max(1, int(round(crop.width * sc))), max(1, int(round(crop.height * sc)))), Image.Resampling.LANCZOS)
        py = y0 + 28 + (row_h - 38 - rs.height) // 2
        sheet.alpha_composite(rs, (14 + (col_w - rs.width) // 2, py))
        sheet.alpha_composite(rs, (rx0 + (col_w - rs.width) // 2, py))

    sheet.convert("RGB").save(out_path)


def build_detail_closeups(tri_sprites: dict[str, Image.Image], single_sprites: dict[str, Image.Image], out_path: Path):
    panels = [
        ("1. 茶餐厅原创构型 (黑铁): 斜仰十字相控阵方板 + 隐身切角弹箱 + 八角光电球", single_sprites["dms_black_iron"], (280, 320, 735, 680)),
        ("2. 细长14.5mm枪管组: 梯形锥台护肋 + 穿孔套筒 + 枪口电磁编程线圈 + 矩形制退器", single_sprites["dms_black_iron"], (590, 415, 1005, 610)),
        ("3. 军绿迷彩全貌: 现代国产信息化近防RWS (完全区别于毛系Kord圆盘外露铜链)", single_sprites["military_olive"], (280, 320, 1005, 680)),
        ("4. 红白机甲风全貌: 与扬子龟12面圆堡一脉相承的冷白+暗绯红隐身折面", single_sprites["red_white_mecha"], (280, 320, 1005, 680)),
        ("5. 三管版升级: 削平金字塔梯形锥台 (Frustum) X桁架护框 (黑铁)", tri_sprites["dms_black_iron"], (490, 450, 995, 630)),
        ("6. 三管版升级: 梯形锥台桁架 + 纯硬切平面去塑料感 (沙漠)", tri_sprites["desert_show"], (490, 450, 995, 630)),
    ]

    f_lbl = load_font(15)
    cols, rows = 3, 2
    cw, ch = 560, 380
    sheet = Image.new("RGBA", (cols * cw + 24, rows * ch + 24), (26, 29, 34, 255))
    draw = ImageDraw.Draw(sheet)

    for idx, (title, im, box) in enumerate(panels):
        r, c = divmod(idx, cols)
        x0 = 12 + c * cw
        y0 = 12 + r * ch
        draw.rectangle([x0 + 4, y0 + 4, x0 + cw - 4, y0 + ch - 4], fill=(58, 62, 66, 255), outline=(96, 102, 110, 255))
        draw.text((x0 + 12, y0 + 10), title, fill=(238, 240, 244, 255), font=f_lbl)
        sub = im.crop(box)
        sc = min((cw - 28) / sub.width, (ch - 52) / sub.height)
        rs = sub.resize((max(1, int(round(sub.width * sc))), max(1, int(round(sub.height * sc)))), Image.Resampling.NEAREST if sub.width < 460 else Image.Resampling.LANCZOS)
        sheet.alpha_composite(rs, (x0 + (cw - rs.width) // 2, y0 + 36 + (ch - 44 - rs.height) // 2))

    sheet.convert("RGB").save(out_path)


def composite_pikeman_with_turret(
    hull_512: Image.Image,
    turret_512: Image.Image,
    facing: str,
    aim_deg_rimworld: float,
    turret_draw_ratio: float = 1.50 / 2.25,
) -> Image.Image:
    canvas_sz = 640
    pad = (canvas_sz - 512) // 2
    out = Image.new("RGBA", (canvas_sz, canvas_sz), (0, 0, 0, 0))

    hull = hull_512.transpose(Image.Transpose.FLIP_LEFT_RIGHT) if facing == "west" else hull_512
    out.alpha_composite(hull, (pad, pad))

    ring_centers = {
        "south": (256.0, 184.0),
        "north": (256.0, 182.0),
        "east": (244.0, 166.0),
        "west": (512.0 - 244.0, 166.0),
    }
    rcx, rcy = ring_centers[facing]

    tsz = int(round(512 * turret_draw_ratio))
    t_scaled = turret_512.resize((tsz, tsz), Image.Resampling.LANCZOS)
    pil_ccw = 90.0 - aim_deg_rimworld
    t_rot = t_scaled.rotate(pil_ccw, resample=Image.Resampling.BICUBIC, expand=True)

    px = int(round(pad + rcx - t_rot.width / 2.0))
    py = int(round(pad + rcy - t_rot.height / 2.0))
    out.alpha_composite(t_rot, (px, py))
    return out


def build_pikeman_mounted_qa(runtime_turrets: dict[str, Image.Image], icons: dict[str, Image.Image], out_path: Path):
    f_title = load_font(22)
    f_sub = load_font(15)

    liveries = [
        ("BlackIron", "黑铁涂装 (BlackIron)"),
        ("GreenCamo", "军绿迷彩 (GreenCamo)"),
        ("DesertCamo", "沙漠迷彩 (DesertCamo)"),
        ("RedWhiteMecha", "红白相间机甲风 (RedWhiteMecha)"),
    ]
    poses = [
        ("south", 180.0, "朝南待机 (180°)"),
        ("east", 90.0, "朝东推进 (90°)"),
        ("north", 0.0, "朝北推进 (0° 车顶置顶)"),
        ("west", 270.0, "朝西推进 (270° 纯旋转)"),
        ("south", 128.0, "斜向索敌开火 (128°)"),
        ("east", 38.0, "防空/侧翼迎击 (38°)"),
    ]

    cell_w, cell_h = 264, 264
    W = 28 + len(poses) * cell_w
    H = 96 + len(liveries) * cell_h + 16
    board = Image.new("RGBA", (W, H), (30, 33, 38, 255))
    d = ImageDraw.Draw(board)

    d.text((24, 18), "扬子龟 × 超轻型近防系统 (珠海航展14.5mm相控阵隐身折面RWS原创构型 · 零塑料纯硬切钢板)", fill=(242, 244, 248, 255), font=f_title)
    d.text((24, 52), "八角隐身底座 + 顶后斜仰十字相控阵方板 + 紧贴式切角封闭供弹箱 + 右前紧凑光电球 + 梯形枪根护肋与细长可编程14.5mm重枪管", fill=(176, 184, 194, 255), font=f_sub)

    board.alpha_composite(icons["AP"].resize((68, 68), Image.Resampling.LANCZOS), (W - 180, 14))
    board.alpha_composite(icons["Prox"].resize((68, 68), Image.Resampling.LANCZOS), (W - 98, 14))

    terrains = [(82, 78, 66, 255), (72, 78, 62, 255), (108, 96, 76, 255), (66, 70, 76, 255)]
    for r_idx, (liv_key, liv_title) in enumerate(liveries):
        turret = runtime_turrets[liv_key]
        h_south = Image.open(PIKEMAN_TEX_DIR / f"{liv_key}_south.png").convert("RGBA")
        h_north = Image.open(PIKEMAN_TEX_DIR / f"{liv_key}_north.png").convert("RGBA")
        h_east = Image.open(PIKEMAN_TEX_DIR / f"{liv_key}_east.png").convert("RGBA")
        hulls = {"south": h_south, "north": h_north, "east": h_east, "west": h_east}

        for c_idx, (facing, aim_deg, pose_lbl) in enumerate(poses):
            x0 = 14 + c_idx * cell_w
            y0 = 90 + r_idx * cell_h
            d.rectangle([x0 + 4, y0 + 4, x0 + cell_w - 4, y0 + cell_h - 4], fill=terrains[r_idx], outline=(102, 108, 116, 255))
            comp = composite_pikeman_with_turret(hulls[facing], turret, facing, aim_deg)
            rs = comp.resize((236, 236), Image.Resampling.LANCZOS)
            board.alpha_composite(rs, (x0 + (cell_w - 236) // 2, y0 + 22))
            hdr = f"{liv_title.split(' ')[0]} · {pose_lbl}"
            d.rectangle([x0 + 5, y0 + 5, x0 + cell_w - 5, y0 + 29], fill=(22, 25, 29, 200))
            d.text((x0 + 10, y0 + 7), hdr, fill=(236, 238, 242, 255), font=f_sub)

    board.convert("RGB").save(out_path)


def main():
    parser = argparse.ArgumentParser(description="Generate StarCCT original Zhuhai 14.5mm CIWS/RWS textures.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_DIR, help="Output directory for 1024 archival PNGs")
    parser.add_argument("--deploy-runtime", action="store_true", default=True, help="Write 512x512 runtime textures & UI icons")
    parser.add_argument("--no-showcase", action="store_true", default=False, help="Skip showcase boards")
    args = parser.parse_args()

    out_dir: Path = args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    root_dir = out_dir.parent

    tri_sprites: dict[str, Image.Image] = {}
    single_sprites: dict[str, Image.Image] = {}
    runtime_turrets: dict[str, Image.Image] = {}
    report: dict[str, dict] = {}

    for key, fname, _lbl in TRI_VARIANTS:
        im = build_tri_barrel_ciws(key)
        p = out_dir / fname
        im.save(p)
        sha = hashlib.sha256(p.read_bytes()).hexdigest()
        m = inspect_sprite(im)
        m["sha256"] = sha
        report[fname] = m
        tri_sprites[key] = im
        print(f"[TRI {fname}] wh={m['bbox_wh']} flat={m['flat_fill_ratio']} trans_nz={m['trans_rgb_nonzero']} semi_nb={m['semi_nonblack']} sha={sha[:12]}")

    if args.deploy_runtime:
        RUNTIME_WEAP_DIR.mkdir(parents=True, exist_ok=True)
        RUNTIME_ICON_DIR.mkdir(parents=True, exist_ok=True)

    for key, archival_fname, runtime_fname, liv_key, _lbl in SINGLE_VARIANTS:
        im_1024, im_512 = build_single_barrel_topdown_turret(key)
        p_arch = out_dir / archival_fname
        im_1024.save(p_arch)
        sha_arch = hashlib.sha256(p_arch.read_bytes()).hexdigest()
        m_arch = inspect_sprite(im_1024)
        m_arch["sha256"] = sha_arch
        report[archival_fname] = m_arch
        single_sprites[key] = im_1024
        runtime_turrets[liv_key] = im_512

        if args.deploy_runtime:
            p_rt = RUNTIME_WEAP_DIR / runtime_fname
            im_512.save(p_rt)
            sha_rt = hashlib.sha256(p_rt.read_bytes()).hexdigest()
            m_rt = inspect_sprite(im_512)
            m_rt["sha256"] = sha_rt
            report[runtime_fname] = m_rt
            print(f"[TOP {runtime_fname}] wh={m_rt['bbox_wh']} flat={m_rt['flat_fill_ratio']} trans_nz={m_rt['trans_rgb_nonzero']} semi_nb={m_rt['semi_nonblack']} sha={sha_rt[:12]}")

    icons = build_ammo_icons()
    if args.deploy_runtime:
        for mode, icon_im in icons.items():
            p_ic = RUNTIME_ICON_DIR / f"CIWS145_Ammo_{mode}.png"
            icon_im.save(p_ic)
            report[p_ic.name] = {"size": list(icon_im.size), "sha256": hashlib.sha256(p_ic.read_bytes()).hexdigest()}

    (root_dir / "texture_metrics.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    if not args.no_showcase:
        sc_path = root_dir / "ciws145_showcase.png"
        dt_path = root_dir / "ciws145_detail_closeups.png"
        pk_path = root_dir / "pikeman_mounted_ciws_qa.png"
        build_showcase(tri_sprites, single_sprites, sc_path)
        build_detail_closeups(tri_sprites, single_sprites, dt_path)
        build_pikeman_mounted_qa(runtime_turrets, icons, pk_path)
        print("Saved showcases:", sc_path.name, dt_path.name, pk_path.name)


if __name__ == "__main__":
    main()
