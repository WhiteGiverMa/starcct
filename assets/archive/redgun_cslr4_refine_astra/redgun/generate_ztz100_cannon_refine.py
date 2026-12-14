"""Deterministic procedural texture generator for ZTZ-100 105mm Smoothbore Mech Handheld Tank Cannon.

Draft only (Option 2: Transparent Truss Cutout Cradle, 3 color variants):
  - ZTZ100_105mm_BlackIron.png   (1024x1024 RGBA, DMS matte black-iron + faceted highlight + =⭐=)
  - ZTZ100_105mm_GreenCamo.png   (1024x1024 RGBA, matte forest-green digital camo + =⭐=)
  - ZTZ100_105mm_ParadeCamo.png  (1024x1024 RGBA, ZTZ-100 parade sand-green digital camo + =⭐=)
Cultural-logo base plates (same lighting/camo/grain/cutout, emblem step skipped):
  - ZTZ100_105mm_BlackIron_NoEmblem.png
  - ZTZ100_105mm_GreenCamo_NoEmblem.png
  - ZTZ100_105mm_ParadeCamo_NoEmblem.png

Design & Quality Specifications:
  - 4x SSAA (4096x4096) vector synthesis -> Lanczos RGB + INTER_AREA Alpha -> 1024x1024 RGBA.
  - Outer silhouette black outline (~8.2px @1024); inner truss cutout crisp outline (~4.2px @1024).
  - Zero internal black lines: DMS Justice Gavel (2A46) grey-value seams & RH120L55 flat tonal blockwork.
  - Same-layer military stencil `=⭐=` emblem baked into shroud albedo before unified facet lighting & grain.
  - RimWorld black-matted AA invariants: transparent RGB == (0,0,0), semi-transparent RGB == (0,0,0).
  - Strictly deterministic (fixed PRNG seeds, byte-identical across independent runs).

Requires Python 3.13+ with NumPy, SciPy, OpenCV, and Pillow.
"""

from __future__ import annotations

import argparse
import hashlib
import math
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


OUT_SIZE = 1024
SS = 4096
K = SS / OUT_SIZE  # 4.0

# Tight Y-band for exact distance transforms (weapon spans y=415..596 in design coords;
# keeping y=360..660 leaves >55px margin, far exceeding 8.2px outline radius -> bit-exact & 3.4x faster)
DT_Y0 = int(360 * K)
DT_Y1 = int(660 * K)

VARIANTS = [
    ("black_iron", "ZTZ100_105mm_BlackIron.png"),
    ("green_camo", "ZTZ100_105mm_GreenCamo.png"),
    ("parade_camo", "ZTZ100_105mm_ParadeCamo.png"),
]

NO_EMBLEM_VARIANTS = [
    ("black_iron", "ZTZ100_105mm_BlackIron_NoEmblem.png"),
    ("green_camo", "ZTZ100_105mm_GreenCamo_NoEmblem.png"),
    ("parade_camo", "ZTZ100_105mm_ParadeCamo_NoEmblem.png"),
]


# ---------------------------------------------------------------------------
# Vector & Matte Shading Primitives (design space: 0..1024)
# ---------------------------------------------------------------------------


def _S(pts, k: float = K) -> np.ndarray:
    arr = np.asarray(pts, dtype=np.float64) * k * 16.0
    return np.round(arr).astype(np.int32)


def poly_mask(pts, ss: int = SS, k: float = K) -> np.ndarray:
    m = np.zeros((ss, ss), dtype=np.uint8)
    cv2.fillPoly(m, [_S(pts, k)], 255, lineType=cv2.LINE_AA, shift=4)
    return m


def rect_pts(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def star5_pts(cx, cy, r_outer, r_inner, angle_deg=-90.0):
    pts = []
    for i in range(10):
        ang = math.radians(angle_deg + i * 36.0)
        r = r_outer if i % 2 == 0 else r_inner
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    return pts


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
    core = (depth > 7.75) | (clear > 8.0)
    # Collapse sub-eight-level Lanczos echoes in the ink. Preserve coverage in AA.
    rgb[~opaque | ((peak < 8) & ~core)] = 0
    rgb[opaque & core & (peak < 20)] = (30, 30, 30)
    # Thin intersections of outlines can also enclose a short black segment.
    _, labels = cv2.connectedComponents(np.uint8(rgb.max(axis=2) == 0), connectivity=4)
    detached = (labels != 0) & ~np.isin(labels, np.unique(labels[alpha == 0]))
    rgb[detached] = (30, 30, 30)


def stroke_poly(
    canvas: np.ndarray,
    pts,
    color,
    width_design: float,
    closed: bool = True,
    clip_mask=None,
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


def modulate_stroke(
    canvas: np.ndarray,
    pts,
    factor: float,
    width_design: float,
    closed: bool = False,
    clip_mask=None,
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
    modulate_layer(canvas, factor, m)


def flat(gray):
    return (gray, gray, gray)


def facet_tools(canvas):
    """Draw a local, anti-aliased flat or a paint-preserving plane at 4x."""
    def face(points, color, *, mask=None, strength=1.0):
        pts = _S(points)
        x0, y0 = np.maximum(0, pts.min(axis=0) // 16 - 2)
        x1, y1 = np.minimum(SS, pts.max(axis=0) // 16 + 4)
        part = np.s_[y0:y1, x0:x1]
        m = np.zeros((y1-y0, x1-x0), dtype=np.uint8)
        cv2.fillPoly(m, [pts - np.int32([x0, y0]) * 16], 255, lineType=cv2.LINE_AA, shift=4)
        if mask is not None:
            np.minimum(m, mask[part], out=m)
        if isinstance(color, float):
            modulate_layer(canvas[part], color, m)
        else:
            paint_layer(canvas[part], flat(color) if isinstance(color, int) else color, m, strength)

    def block(x0, y0, x1, y1, color, **kwargs):
        face(rect_pts(x0, y0, x1, y1), color, **kwargs)

    def pin(x, y, r):
        def ring(dx, dy, radius):
            return [(x + dx + radius * math.cos(a * math.pi / 4 + math.pi / 8),
                     y + dy + radius * math.sin(a * math.pi / 4 + math.pi / 8)) for a in range(8)]
        face(ring(0, r * .22, r * 1.15), 1.22)
        face(ring(0, 0, r), 39)
        if r >= 3.5:
            face(ring(0, 0, r * .53), 66)

    return face, block, pin


def make_subtle_grain(seed: int = 99100, strength: float = 1.5) -> np.ndarray:
    rng = np.random.default_rng(seed)
    small = rng.normal(0.0, strength, size=(512, 512)).astype(np.float32)
    small = np.clip(small, -strength * 2.0, strength * 2.0)
    up = cv2.resize(small, (SS, SS), interpolation=cv2.INTER_LINEAR)
    return up[:, :, None]


def make_digital_camo_layer(palette, x0, x1, y0, y1, seed=100105) -> np.ndarray:
    rng = np.random.default_rng(seed)
    canvas = np.zeros((SS, SS, 3), dtype=np.float32)
    canvas[:, :, :] = np.array(palette[0], dtype=np.float32)

    tiers = [
        (58, 18, [1, 2, 3, 1, 2, 4], 24),
        (32, 11, [1, 2, 3, 4, 0, 2], 30),
    ]
    for bw, bh, choices, count in tiers:
        for _ in range(count):
            cx = float(rng.integers(int(x0) - 10, int(x1) + 10))
            cy = float(rng.integers(int(y0) - 4, int(y1) + 4))
            gx = round(cx / 10.0) * 10.0
            gy = round(cy / 6.0) * 6.0
            w = round((bw * (0.8 + 0.45 * float(rng.random()))) / 10.0) * 10.0
            h = round((bh * (0.8 + 0.40 * float(rng.random()))) / 6.0) * 6.0
            col = palette[int(choices[int(rng.integers(0, len(choices)))])]
            ix0 = max(0, int(round(gx * K)))
            iy0 = max(0, int(round(gy * K)))
            ix1 = min(SS, int(round((gx + w) * K)))
            iy1 = min(SS, int(round((gy + h) * K)))
            if ix1 > ix0 and iy1 > iy0:
                canvas[iy0:iy1, ix0:ix1, :] = col
    return canvas


# ---------------------------------------------------------------------------
# Color Schemes (Calibrated to DMS 2A46 / RH120L55 / NorthRedFlag)
# ---------------------------------------------------------------------------


HARDWARE = {
    "chassis_mid": flat(64),
    "chassis_dark": flat(50),
    "accent_mid": flat(88),
    "slot_dark": flat(32),
    "optic_body": flat(70),
    "optic_lens": flat(31),
    "optic_glint": flat(109),
}

SCHEMES = {
    "black_iron": {
        "label": "A: DMS Black-Iron (=Star=)",
        "mode": "solid",
        "base_mid": flat(83),
        "base_hi": flat(98),
        "base_dark": flat(67),
        **HARDWARE,
        "emblem_red": (164, 46, 42),
        "emblem_trim": (182, 152, 84),
    },
    "green_camo": {
        "label": "B: DMS Forest-Green Digital Camo (=Star=)",
        "mode": "camo",
        "base_mid": (84, 92, 72),
        "base_hi": (96, 104, 82),
        "base_dark": (66, 73, 57),
        **HARDWARE,
        "camo_palette": [
            (84, 93, 71),
            (68, 77, 58),
            (100, 107, 86),
            (58, 63, 52),
            (92, 96, 76),
        ],
        "emblem_red": (162, 46, 42),
        "emblem_trim": (182, 150, 82),
    },
    "parade_camo": {
        "label": "C: ZTZ-100 Sand-Green Digital Camo (=Star=)",
        "mode": "camo",
        "base_mid": (118, 112, 92),
        "base_hi": (132, 126, 106),
        "base_dark": (88, 84, 70),
        **HARDWARE,
        "camo_palette": [
            (118, 112, 92),
            (132, 127, 110),
            (96, 102, 83),
            (78, 86, 64),
            (66, 71, 56),
        ],
        "emblem_red": (158, 44, 40),
        "emblem_trim": (176, 146, 80),
    },
}


# ---------------------------------------------------------------------------
# Main Cannon Builder (Final Option 2: Transparent Truss Cutout Cradle)
# ---------------------------------------------------------------------------


def build_ztz100_cannon(scheme_key: str, include_emblem: bool = True) -> Image.Image:
    s = SCHEMES[scheme_key]

    breech_outer = [
        (38, 464),
        (178, 464),
        (178, 456),
        (222, 456),
        (222, 566),
        (178, 566),
        (178, 560),
        (38, 560),
        (38, 524),
        (56, 524),
        (56, 502),
        (38, 502),
    ]
    top_rail = [(78, 444), (246, 444), (246, 458), (78, 458)]
    top_optic_box = [(126, 424), (206, 424), (214, 432), (214, 446), (126, 446)]
    top_lrf = [(214, 434), (252, 434), (252, 450), (214, 450)]
    shroud_outer = [
        (220, 448),
        (366, 453),
        (414, 474),
        (414, 548),
        (370, 564),
        (220, 564),
    ]
    cradle_outer = [
        (92, 558),
        (376, 558),
        (414, 544),
        (464, 544),
        (528, 534),
        (532, 544),
        (486, 580),
        (248, 580),
        (236, 588),
        (196, 588),
        (184, 578),
        (126, 578),
        (118, 586),
        (98, 586),
        (92, 578),
    ]
    cutout_poly = [(382, 560), (418, 544), (494, 544), (474, 560)]
    root_collar = [
        (408, 476),
        (456, 478),
        (466, 486),
        (466, 538),
        (456, 546),
        (408, 548),
    ]
    barrel_main = [(462, 486), (958, 492), (958, 532), (462, 538)]
    mrs_mount = [(908, 480), (944, 480), (950, 486), (950, 494), (902, 494), (902, 486)]
    muzzle_collar = [
        (954, 488),
        (992, 488),
        (996, 492),
        (996, 532),
        (992, 536),
        (954, 536),
    ]
    muzzle_lip = [(992, 495), (1000, 495), (1000, 529), (992, 529)]

    # Unified outer silhouette with true transparent truss cutout window punched cleanly
    sil_parts = [
        breech_outer,
        top_rail,
        top_optic_box,
        top_lrf,
        shroud_outer,
        cradle_outer,
        root_collar,
        barrel_main,
        mrs_mount,
        muzzle_collar,
        muzzle_lip,
    ]
    sil_mask = np.zeros((SS, SS), dtype=np.uint8)
    for pts in sil_parts:
        sil_mask = np.maximum(sil_mask, poly_mask(pts))

    hole_mask = poly_mask(cutout_poly)
    sil_mask = np.minimum(sil_mask, 255 - hole_mask)

    canvas = np.zeros((SS, SS, 3), dtype=np.float32)

    face, block, pin = facet_tools(canvas)
    camo_barrel_tex = None
    camo_shroud_tex = None
    if s["mode"] == "camo":
        camo_barrel_tex = make_digital_camo_layer(
            s["camo_palette"], 460, 962, 480, 544, seed=100105
        )
        camo_shroud_tex = make_digital_camo_layer(
            s["camo_palette"], 36, 468, 440, 570, seed=100205
        )

    # (A) Lower Cradle Rail
    m_cradle = poly_mask(cradle_outer)
    paint_layer(canvas, s["chassis_mid"], m_cradle)
    paint_layer(
        canvas,
        s["chassis_dark"],
        np.minimum(poly_mask(rect_pts(92, 570, 532, 590)), m_cradle),
    )
    paint_layer(canvas, s["slot_dark"], poly_mask(rect_pts(132, 560, 174, 566)))
    paint_layer(
        canvas,
        s["slot_dark"],
        np.minimum(poly_mask(rect_pts(318, 562, 344, 567)), m_cradle),
    )
    paint_layer(
        canvas,
        s["slot_dark"],
        np.minimum(poly_mask(rect_pts(352, 562, 372, 567)), m_cradle),
    )

    # Low stepped sill and a raised return at the forward end of the window.
    face([(96, 567), (481, 567), (519, 538), (531, 537), (485, 571), (96, 571)], 78, mask=m_cradle)
    face([(480, 571), (530, 535), (532, 544), (486, 580)], 58, mask=m_cradle)
    face([(470, 565), (497, 544), (511, 541), (480, 565)], 88, mask=m_cradle)
    face([(99, 572), (137, 572), (126, 578), (119, 584), (99, 584)], 61, mask=m_cradle)
    face([(188, 572), (253, 572), (235, 584), (200, 584)], 60, mask=m_cradle)
    for x in (110, 212, 233, 477):
        pin(x, 576.5, 3.3)

    # (B) Rear Breech Assembly (RH120L55 flat tonal blockwork)
    m_breech = poly_mask(breech_outer)
    if s["mode"] == "camo":
        paint_layer(
            canvas,
            camo_shroud_tex * 0.55 + np.array(s["base_dark"], dtype=np.float32) * 0.45,
            m_breech,
        )
    else:
        paint_layer(canvas, s["chassis_mid"], m_breech)

    paint_layer(
        canvas,
        s["base_mid"],
        np.minimum(poly_mask(rect_pts(38, 464, 178, 480)), m_breech),
    )
    paint_layer(
        canvas,
        s["chassis_dark"],
        np.minimum(poly_mask(rect_pts(38, 544, 178, 560)), m_breech),
    )
    # An inset with clipped corners, a single raised tab and a separate shadow.
    face([(38, 464), (174, 464), (163, 472), (54, 472), (46, 480), (38, 480)], 1.18, mask=m_breech)
    face([(38, 539), (76, 539), (80, 544), (38, 544)], 1.18)
    face([(56, 494), (62, 489), (143, 489), (148, 494), (148, 532), (56, 532)], 49)
    face([(56, 492), (62, 487), (143, 487), (148, 492), (145, 493), (63, 493), (56, 500)], 54)
    face([(59, 532), (148, 532), (143, 535), (64, 535)], 87)
    face([(64, 498), (129, 498), (136, 505), (136, 514), (64, 514)], 88)
    face([(64, 498), (130, 498), (135, 503), (64, 503)], 101)
    face([(64, 510), (136, 510), (136, 516), (112, 516), (107, 520), (64, 520)], 64)
    face([(111, 516), (136, 516), (136, 505), (142, 505), (142, 528), (136, 528), (136, 522), (111, 522)], 30)
    face([(82, 522), (108, 522), (108, 546), (102, 551), (88, 551), (82, 545)], 38)
    face([(86, 526), (102, 526), (102, 543), (87, 539)], 51)
    block(154, 484, 163, 540, 91)
    for y in (484, 534):
        block(150, y, 167, y+5, 105)
    block(154, 490, 157, 533, 107)
    block(161, 490, 164, 534, 63)
    block(169, 518, 178, 524, 34)
    for x, y in [(48, 487), (48, 550), (133, 550), (163, 475)]:
        pin(x, y, 3.8)

    m_trun_col = np.minimum(poly_mask(rect_pts(180, 456, 222, 566)), m_breech)
    paint_layer(canvas, s["accent_mid"], m_trun_col)
    paint_layer(
        canvas,
        flat(67),
        np.minimum(poly_mask(rect_pts(180, 456, 222, 466)), m_trun_col),
    )
    paint_layer(
        canvas,
        s["chassis_dark"],
        np.minimum(poly_mask(rect_pts(180, 554, 222, 566)), m_trun_col),
    )
    modulate_stroke(canvas, [(180, 464), (180, 560)], 0.80, 2.2, closed=False)

    # Stepped side strap, recess, dry inset disc and angled slit.
    face([(181, 466), (188, 473), (188, 547), (181, 554)], 99)
    face([(215, 469), (220, 465), (220, 555), (215, 548)], 68)
    face([(181, 554), (187, 548), (215, 548), (220, 554)], 72)
    block(185, 467, 215, 471, 102)
    for y in [480, 540]:
        pin(199.5, y, 4.1)

    def rotor(y, r):
        return [(201 + r * math.cos(math.pi*i/24), y + r * math.sin(math.pi*i/24)) for i in range(48)]

    face(rotor(512, 17.3), 105)
    face(rotor(510, 17.3), 51)
    face(rotor(510.8, 14.6), 94)
    face([(187, 506), (193, 499), (201, 496.5), (208, 498), (213, 503), (211, 506)], 110)
    face([(189, 521), (209, 501), (213, 504), (193, 525)], 116)
    face([(188, 518), (208, 498), (212, 502), (192, 522)], 53)

    # (C) Sleek Top Unmanned Electro-Optical FCS Bridge
    m_rail_top = poly_mask(top_rail)
    paint_layer(canvas, s["chassis_dark"], m_rail_top)
    paint_layer(
        canvas,
        flat(85),
        np.minimum(poly_mask(rect_pts(78, 444, 246, 450)), m_rail_top),
    )
    paint_layer(canvas, s["slot_dark"], poly_mask(rect_pts(94, 452, 166, 459)))

    m_opt = poly_mask(top_optic_box)
    paint_layer(canvas, s["optic_body"], m_opt)
    paint_layer(
        canvas,
        s["base_hi"] if s["mode"] == "solid" else s["accent_mid"],
        np.minimum(poly_mask(rect_pts(126, 424, 214, 431)), m_opt),
    )
    paint_layer(
        canvas,
        s["chassis_dark"],
        poly_mask([(148, 432), (186, 432), (186, 443), (160, 443)]),
    )
    paint_layer(canvas, s["optic_lens"], poly_mask(rect_pts(192, 429, 208, 443)))
    paint_layer(canvas, s["optic_glint"], poly_mask(rect_pts(195, 431, 202, 435)))

    m_lrf = poly_mask(top_lrf)
    paint_layer(canvas, s["accent_mid"], m_lrf)
    paint_layer(
        canvas,
        s["chassis_dark"],
        np.minimum(poly_mask(rect_pts(214, 444, 252, 450)), m_lrf),
    )
    paint_layer(canvas, s["optic_lens"], poly_mask(rect_pts(238, 437, 248, 445)))

    # A shadow plane behind the upper strip replaces the old black ink bridge.
    block(78, 458, 178, 464, 39)
    block(92, 462, 165, 464, 45)
    face([(96, 452), (159, 452), (154, 456), (96, 456)], 42)
    face([(126, 431), (133, 437), (133, 445), (126, 445)], 85)
    face([(148, 432), (186, 432), (183, 435), (151, 435)], 38)
    block(192, 442, 207, 444, 85)
    face([(195, 431), (204, 431), (199, 435), (195, 435)], 112)
    block(239, 438, 244, 440, 89)
    pin(140, 437, 3.3)

    # (D) Main 105mm Smoothbore Barrel + Root Collar + Muzzle (2A46 grey-value seams)
    m_barrel = poly_mask(barrel_main)
    m_root = poly_mask(root_collar)
    m_muz = poly_mask(muzzle_collar)
    m_lip = poly_mask(muzzle_lip)

    barrel_albedo = np.zeros((SS, SS, 3), dtype=np.float32)
    if s["mode"] == "camo":
        paint_layer(barrel_albedo, camo_barrel_tex, m_barrel)
        paint_layer(barrel_albedo, s["base_mid"], m_root)
    else:
        paint_layer(barrel_albedo, s["base_mid"], m_barrel)
        paint_layer(barrel_albedo, s["accent_mid"], m_root)


    m_bar_all = np.maximum(m_barrel, m_root)
    # Tapered, matte light planes. Apply them to the paint so the digital
    # pattern crosses the light break with exactly the same contrast as steel.
    paint_layer(canvas, barrel_albedo, m_bar_all)
    del barrel_albedo, camo_barrel_tex

    def edge(t):
        return [(462, 486+52*t), (958, 492+40*t)]

    for top, bottom, gain in [(0, .13, 1.20), (.13, .34, 1.11), (.34, .70, 1.06),
                               (.70, .89, .93), (.89, 1, .80)]:
        face(edge(top) + edge(bottom)[::-1], gain, mask=m_barrel)
    # Dark relief under the sleeve edges, with broken returns instead of fine outlines.
    for x in (648, 814):
        y = 486 + (x - 462) * 6/496
        bottom = 1024 - y
        face([(x-11, y), (x+1, y), (x+1, bottom), (x-10, bottom), (x-5, bottom-5), (x-5, y+5)], .81, mask=m_barrel)
        block(x-1, y, x+3, bottom, .65, mask=m_barrel)
        face([(x+3, y), (x+13, y), (x+7, y+7), (x+7, bottom-7), (x+11, bottom), (x+3, bottom)], 1.12, mask=m_barrel)
        block(x+3, y+9, x+7, bottom-9, 1.04, mask=m_barrel)

    # Restrained highlights along the stepped root, painted upper taper and lip.
    block(407, 475, 467, 488, 1.17, mask=m_root)
    block(408, 529, 468, 549, .77, mask=m_root)
    face([(411, 485), (449, 486), (454, 493), (411, 492)], 1.12, mask=m_root)
    face([(416, 479), (428, 477), (428, 546), (416, 547)], .82, mask=m_root)
    face([(444, 477), (456, 478), (466, 486), (466, 538), (456, 546), (444, 546), (451, 537), (451, 487)], .81, mask=m_root)
    block(454, 478, 457, 547, .65, mask=m_root)
    block(464, 484, 469, 540, .66, mask=m_barrel)
    face([(469, 486), (480, 486), (475, 492), (475, 530), (480, 538), (469, 538)], 1.12, mask=m_barrel)
    for y in (496, 509, 522):
        face([(452, y+3), (455, y), (462, y), (462, y+6), (455, y+6)], 42)
    # A lighter shoe and a dark, inset face finish the front.
    face(mrs_mount, 68)
    face([(902, 486), (908, 480), (944, 480), (949, 485), (914, 485), (909, 489), (902, 489)], 89)
    face([(910, 488), (937, 488), (941, 492), (906, 492)], 46)
    block(902, 493, 951, 496, .66, mask=m_barrel)
    # The parade version keeps its painted nose. The recess and end metal
    # stay neutral on all three versions.
    face(muzzle_collar, s["base_mid"] if scheme_key == "parade_camo" else 80)
    face([(954, 488), (992, 488), (996, 492), (996, 498), (954, 498)], 1.22)
    block(954, 525, 996, 536, .78, mask=m_muz)
    block(953, 487, 959, 537, 48, mask=m_muz)
    block(959, 490, 962, 534, 1.13, mask=m_muz)
    face([(966, 508), (970, 504), (988, 504), (988, 517), (966, 517)], 40)
    face([(966, 517), (988, 517), (985, 520), (966, 520)], 1.12)
    face([(966, 508), (970, 504), (988, 504), (988, 507), (970, 507), (966, 511)], 49)
    block(992, 492, 996, 531, 43, mask=m_muz)
    block(992, 495, 1000, 529, 56, mask=m_lip)
    block(992, 495, 1000, 502, 74, mask=m_lip)

    # (E) ZTZ-100 Polygonal Faceted Shroud + Same-Layer Painted `=⭐=` Emblem
    m_shroud = poly_mask(shroud_outer)
    shroud_albedo = np.zeros((SS, SS, 3), dtype=np.float32)
    if s["mode"] == "camo":
        shroud_albedo[:] = camo_shroud_tex
    else:
        shroud_albedo[:, :, :] = np.array(s["base_mid"], dtype=np.float32)

    ecx, ecy = 304.0, 506.0
    if include_emblem:
        star_r_out, star_r_in = 21.0, 8.4
        bar_h, bar_gap, bar_in_x, bar_out_x = 4.8, 4.4, 24.5, 57.0
        emblem_opacity = 0.90

        for side in (-1.0, 1.0):
            for dy in (-bar_gap - bar_h * 0.5, bar_gap + bar_h * 0.5):
                y_t = ecy + dy - bar_h * 0.5
                y_b = ecy + dy + bar_h * 0.5
                if side < 0:
                    pts_bar = [
                        (ecx - bar_out_x + 3.5, y_t),
                        (ecx - bar_in_x, y_t),
                        (ecx - bar_in_x + 2.0, y_b),
                        (ecx - bar_out_x, y_b),
                    ]
                else:
                    pts_bar = [
                        (ecx + bar_in_x, y_t),
                        (ecx + bar_out_x, y_t),
                        (ecx + bar_out_x - 3.5, y_b),
                        (ecx + bar_in_x - 2.0, y_b),
                    ]
                paint_layer(
                    shroud_albedo,
                    s["emblem_red"],
                    poly_mask(pts_bar),
                    opacity=emblem_opacity,
                )
                stroke_poly(
                    shroud_albedo,
                    [pts_bar[0], pts_bar[1]],
                    s["emblem_trim"],
                    1.0,
                    closed=False,
                    opacity=0.72,
                )

        s_pts = star5_pts(ecx, ecy + 1.0, star_r_out, star_r_in, angle_deg=-90.0)
        paint_layer(
            shroud_albedo, s["emblem_red"], poly_mask(s_pts), opacity=emblem_opacity
        )
        stroke_poly(
            shroud_albedo, s_pts, s["emblem_trim"], 1.3, closed=True, opacity=0.80
        )

    facet_top = [(220, 448), (366, 453), (414, 474), (414, 482), (358, 466), (220, 466)]
    facet_bot = [(220, 546), (362, 546), (414, 536), (414, 548), (370, 564), (220, 564)]
    ys_d = np.arange(SS, dtype=np.float32) / K
    t_s = np.clip((ys_d - 448.0) / (564.0 - 448.0), 0.0, 1.0)
    ambient_v = (1.03 - 0.09 * t_s)[:, None]
    light_map = np.full((SS, SS), 1.00, dtype=np.float32)
    m_ftop = poly_mask(facet_top).astype(np.float32) / 255.0
    m_fbot = poly_mask(facet_bot).astype(np.float32) / 255.0
    f_top_gain = 1.20 if s["mode"] == "solid" else 1.16
    light_map += (f_top_gain - 1.) * m_ftop - .23 * m_fbot
    # The nose is a cut plane. The lower return runs through the bottom of
    # the stencil so paint, star and substrate share both values and texture.
    for points, gain in [
        ([(358, 466), (414, 482), (414, 536), (362, 546), (380, 534), (380, 484)], .87),
        ([(220, 526), (365, 517), (380, 512), (380, 534), (362, 546), (220, 546)], .95),
        ([(220, 448), (366, 453), (414, 474), (414, 477), (365, 457), (220, 453)], 1.07),
        ([(222, 467), (236, 467), (230, 474), (230, 538), (237, 546), (222, 546)], .83),
        ([(398, 478), (414, 482), (414, 536), (399, 539), (404, 531), (404, 487)], .82),
    ]:
        light_map *= 1. + (gain - 1.) * (poly_mask(points).astype(np.float32) / 255.)
    light_map *= ambient_v * 1.025

    paint_layer(
        canvas, np.clip(shroud_albedo * light_map[:, :, None], 0, 255), m_shroud
    )
    modulate_stroke(
        canvas, [(222, 466), (358, 466), (412, 482)], 1.08, 2.0, closed=False, clip_mask=m_shroud
    )
    modulate_stroke(canvas, [(221, 452), (221, 562)], 0.76, 3.0, closed=False)
    modulate_stroke(canvas, [(412, 474), (412, 548)], 0.77, 3.4, closed=False)
    face([(362, 546), (380, 534), (411, 528), (411, 532), (383, 538), (362, 550)], 1.11, mask=m_shroud)
    face([(223, 450), (227, 451), (227, 465), (223, 465)], .82, mask=m_shroud)
    face([(232, 479), (241, 470), (302, 470), (298, 474), (242, 474), (236, 480)], 1.11, mask=m_shroud)
    for x in (240, 253, 266):
        face([(x, 549), (x+5, 549), (x+10, 560), (x+5, 560)], .55)
        face([(x+5, 549), (x+7, 549), (x+12, 560), (x+10, 560)], 1.17)
    for x, y in [(239, 484), (239, 535), (367, 479), (367, 533)]:
        pin(x, y, 4.15)

    grain = make_subtle_grain(seed=99100, strength=1.5)
    canvas[:] = np.clip(canvas + grain, 0, 255)

    # --- Fast Band-Restricted Distance-Field Outer (8.2px) & Inner Cutout (4.2px) Outlines ---
    OUTLINE_OUTER = 8.2
    OUTLINE_INNER = 4.2
    aa_half = 0.65

    alpha_f = np.zeros((SS, SS), dtype=np.float32)
    solid_band = sil_mask[DT_Y0:DT_Y1, :] >= 128
    hole_band = hole_mask[DT_Y0:DT_Y1, :] >= 128
    filled_band = solid_band | hole_band

    dist_ext = distance_transform_edt(~filled_band) / K
    dist_in_hole = distance_transform_edt(hole_band) / K

    alpha_ext = np.clip(
        (OUTLINE_OUTER + aa_half - dist_ext) / (2.0 * aa_half), 0.0, 1.0
    )
    alpha_hole = np.clip(
        (OUTLINE_INNER + aa_half - dist_in_hole) / (2.0 * aa_half), 0.0, 1.0
    )
    alpha_f[DT_Y0:DT_Y1, :] = np.where(hole_band, alpha_hole, alpha_ext)

    # The upper rail and the rear plate already share a solid Alpha. Colour
    # only that former black seam, without changing the external coverage.
    sil_mask[int(458*K):int(464*K)+1, int(78*K):int(178*K)] = 255
    sil_a = sil_mask.astype(np.float32) / 255.0
    rgb_final = canvas * sil_a[:, :, None]

    rgb_ss = np.clip(np.round(rgb_final), 0, 255).astype(np.uint8)
    a_ss = np.clip(np.round(alpha_f * 255.0), 0, 255).astype(np.uint8)

    out_rgb = np.array(
        Image.fromarray(rgb_ss).resize(
            (OUT_SIZE, OUT_SIZE), Image.Resampling.LANCZOS
        ),
        dtype=np.uint8,
    )
    out_a = cv2.resize(a_ss, (OUT_SIZE, OUT_SIZE), interpolation=cv2.INTER_AREA)

    # A Lanczos lobe may pull a 1-level tint from the adjacent paint into
    # bare metal. Use the original 4x pigment coverage, not a chroma threshold
    # on the result. Keep the AA boundary wherever pigment actually lands.
    pigment = (rgb_ss[..., 0] != rgb_ss[..., 1]) | (rgb_ss[..., 1] != rgb_ss[..., 2])
    has_paint = cv2.resize(pigment.astype(np.uint8)*255, (OUT_SIZE, OUT_SIZE),
                           interpolation=cv2.INTER_AREA) > 0
    metal = ~has_paint & (out_a == 255)
    out_rgb[metal] = out_rgb[metal, 1:2]

    # RimWorld black-matted AA hard invariants
    finish_ink(out_rgb, out_a)
    return Image.fromarray(np.dstack([out_rgb, out_a]))


def inspect_sprite(im: Image.Image) -> dict:
    arr = np.array(im)
    rgb = arr[:, :, :3]
    a = arr[:, :, 3]
    trans_nz = int(np.any(rgb[a == 0] != 0, axis=-1).sum())
    semi_nz = int(np.any(rgb[(a > 0) & (a < 255)] != 0, axis=-1).sum())
    semi_px = int(((a > 0) & (a < 255)).sum())
    ys, xs = np.where(a > 0)
    bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
    cc_any, _ = cv2.connectedComponents((a > 0).astype(np.uint8))
    cc_solid, _ = cv2.connectedComponents((a >= 128).astype(np.uint8))
    bg_cc, _ = cv2.connectedComponents((a == 0).astype(np.uint8))
    mask_int = (a == 255) & (rgb.max(axis=2) >= 25)
    return {
        "size": list(im.size),
        "bbox": bbox,
        "bbox_wh": [bbox[2] - bbox[0] + 1, bbox[3] - bbox[1] + 1],
        "trans_rgb_nonzero": trans_nz,
        "semi_nonblack": semi_nz,
        "semi_px": semi_px,
        "cc_alpha_gt_0": int(cc_any - 1),
        "cc_alpha_ge_128": int(cc_solid - 1),
        "transparent_regions": int(
            bg_cc - 1
        ),  # 2 = exterior + intentional truss cutout window
        "rgb_p10": np.percentile(rgb[mask_int], 10, axis=0).astype(int).tolist(),
        "rgb_p50": np.percentile(rgb[mask_int], 50, axis=0).astype(int).tolist(),
        "rgb_p90": np.percentile(rgb[mask_int], 90, axis=0).astype(int).tolist(),
    }


def main():
    parser = argparse.ArgumentParser(description="Render into redgun/final only.")
    names = VARIANTS + NO_EMBLEM_VARIANTS
    parser.add_argument("--only", choices=[name for _, name in names], help="Render a single PNG in isolation")
    args = parser.parse_args()
    for key, name in names:
        if args.only and name != args.only:
            continue
        sprite = build_ztz100_cannon(key, include_emblem=(key, name) in VARIANTS)
        stats = inspect_sprite(sprite)
        if stats["trans_rgb_nonzero"] or stats["semi_nonblack"]:
            raise ValueError(stats)
        out = output_file(name)
        sprite.save(out)
        print(name, hashlib.sha256(out.read_bytes()).hexdigest(), flush=True)


if __name__ == "__main__":
    main()
