#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
星际茶餐厅 (Interstellar Cha Chaan Teng - RimWorld 1.7 Mod)
已实装美术资产全图鉴生成器 (Data-Driven Installed Art Showcase Generator)

设计准则：
1. 严格以 Defs/ 中已定义且 Textures/ 中已落盘的正式美术资产为唯一数据源，绝不读取 Assets/draft/。
2. 全动态 XML + 本地化解析：后续新实装枪械（如 MW 反器材枪族）或新建筑/道具落盘后，一键重跑即可自动收录排版。
3. 军工硬朗金属 × 港式星际茶餐厅霓虹双气质：
   - 针对深色纯黑外轮廓（#000000）与枪铁色阶（RGB 54~96）调校中灰装甲展台底板（#586270），不糊黑边；
   - 针对全息招牌（TransparentPostLight）采用夜巷深青底板（#151E20），凸显红绿霓虹全息光幕；
   - 针对白色肠粉与透明塑料包装采用暖炭岩底板（#3B424D），兼顾纯黑外描边与高亮白瓷反差。
4. 内置 LayoutAuditor 矩形越界与文字碰撞零容忍校验。
"""

from __future__ import annotations

import json
import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

# ---------------------------------------------------------------------------
# Paths & Strict Boundaries
# ---------------------------------------------------------------------------
SHOWCASE_DIR = Path(__file__).resolve().parent
MOD_ROOT = SHOWCASE_DIR.parents[1]
DEFS_DIR = MOD_ROOT / "Defs"
TEXTURES_DIR = MOD_ROOT / "Textures"
LANG_ZH_DIR = MOD_ROOT / "Languages" / "ChineseSimplified"
LANG_EN_DIR = MOD_ROOT / "Languages" / "English"

FONT_DIR = Path(r"C:\Windows\Fonts")
FONT_BOLD_PATH = FONT_DIR / "msyhbd.ttc"
FONT_REG_PATH = FONT_DIR / "msyh.ttc"

BOARD_W = 1920
MARGIN = 36
CONTENT_W = BOARD_W - 2 * MARGIN
GAP = 18

# ---------------------------------------------------------------------------
# Color System (IOC Heavy Armory x HK Neon Cha Chaan Teng)
# ---------------------------------------------------------------------------
PAL = {
    "canvas_bg": (20, 24, 30, 255),
    "grid_minor": (27, 33, 41, 255),
    "grid_major": (35, 43, 54, 255),
    "header_bg": (27, 33, 42, 255),
    "header_border": (56, 67, 84, 255),
    "card_bg": (29, 36, 45, 255),
    "card_header": (36, 45, 57, 255),
    "card_border": (52, 63, 79, 255),
    "card_hi": (70, 84, 104, 255),
    # Calibrated specimen stages
    "stage_armory_top": (96, 107, 122, 255),
    "stage_armory_bot": (78, 88, 102, 255),
    "stage_armory_border": (116, 128, 145, 255),
    "stage_armory_grid": (112, 124, 140, 72),
    "stage_culinary_top": (68, 76, 89, 255),
    "stage_culinary_bot": (54, 61, 72, 255),
    "stage_culinary_border": (88, 99, 115, 255),
    "stage_holo_top": (23, 34, 37, 255),
    "stage_holo_bot": (16, 24, 27, 255),
    "stage_holo_border": (58, 112, 92, 255),
    "stage_icon_bg": (44, 52, 64, 255),
    "stage_icon_border": (74, 86, 104, 255),
    # Accents
    "accent_red": (212, 66, 56, 255),
    "accent_amber": (230, 178, 74, 255),
    "accent_jade": (82, 224, 112, 255),
    "accent_cyan": (110, 212, 232, 255),
    # Text
    "text_primary": (242, 246, 252, 255),
    "text_secondary": (164, 177, 196, 255),
    "text_muted": (122, 136, 156, 255),
    "pill_bg": (43, 53, 67, 255),
    "pill_border": (68, 82, 102, 255),
}

# ---------------------------------------------------------------------------
# Font Cache & Typography Helpers
# ---------------------------------------------------------------------------
_FONT_CACHE: Dict[Tuple[str, int], ImageFont.FreeTypeFont] = {}


def get_font(bold: bool = False, size: int = 16) -> ImageFont.FreeTypeFont:
    path = str(FONT_BOLD_PATH if bold else FONT_REG_PATH)
    key = (path, size)
    if key not in _FONT_CACHE:
        _FONT_CACHE[key] = ImageFont.truetype(path, size=size)
    return _FONT_CACHE[key]


def measure_text(text: str, font: ImageFont.FreeTypeFont) -> Tuple[int, int]:
    if not text:
        return (0, 0)
    bb = font.getbbox(text)
    return (bb[2] - bb[0], bb[3] - bb[1])


def fit_font(
    text: str, bold: bool, max_size: int, min_size: int, max_width: int
) -> Tuple[ImageFont.FreeTypeFont, str]:
    for sz in range(max_size, min_size - 1, -1):
        f = get_font(bold=bold, size=sz)
        w, _ = measure_text(text, f)
        if w <= max_width:
            return f, text
    f = get_font(bold=bold, size=min_size)
    trimmed = text
    while len(trimmed) > 3 and measure_text(trimmed + "…", f)[0] > max_width:
        trimmed = trimmed[:-1]
    return f, (trimmed + "…" if trimmed != text else trimmed)


# ---------------------------------------------------------------------------
# Layout Collision & Clipping Auditor
# ---------------------------------------------------------------------------
@dataclass
class AuditBox:
    x0: int
    y0: int
    x1: int
    y1: int
    kind: str  # "text" | "sprite"
    label: str


class LayoutAuditor:
    def __init__(self, name: str, width: int, height: int) -> None:
        self.name = name
        self.width = width
        self.height = height
        self.boxes: List[AuditBox] = []

    def add(
        self, rect: Tuple[int, int, int, int], kind: str, label: str
    ) -> None:
        x0, y0, x1, y1 = [int(round(v)) for v in rect]
        if x1 > x0 and y1 > y0:
            self.boxes.append(AuditBox(x0, y0, x1, y1, kind, label))

    def verify(self) -> Dict[str, object]:
        oob: List[str] = []
        overlaps: List[str] = []
        for b in self.boxes:
            if b.x0 < 0 or b.y0 < 0 or b.x1 > self.width or b.y1 > self.height:
                oob.append(
                    f"{b.kind}:{b.label} ({b.x0},{b.y0},{b.x1},{b.y1}) outside (0,0,{self.width},{self.height})"
                )
        n = len(self.boxes)
        for i in range(n):
            a = self.boxes[i]
            for j in range(i + 1, n):
                b = self.boxes[j]
                # Check text-vs-text and text-vs-sprite collisions
                if a.kind != "text" and b.kind != "text":
                    continue
                ix0 = max(a.x0, b.x0)
                iy0 = max(a.y0, b.y0)
                ix1 = min(a.x1, b.x1)
                iy1 = min(a.y1, b.y1)
                if ix1 - ix0 > 1 and iy1 - iy0 > 1:
                    overlaps.append(
                        f"{a.kind}[{a.label}]({a.x0},{a.y0},{a.x1},{a.y1}) <-> "
                        f"{b.kind}[{b.label}]({b.x0},{b.y0},{b.x1},{b.y1})"
                    )
        return {
            "board": self.name,
            "size": [self.width, self.height],
            "registered_elements": len(self.boxes),
            "out_of_bounds_count": len(oob),
            "overlap_count": len(overlaps),
            "out_of_bounds": oob[:10],
            "overlaps": overlaps[:10],
        }


# ---------------------------------------------------------------------------
# Data-Driven XML & Textures Repository Scanner
# ---------------------------------------------------------------------------
@dataclass
class InstalledVariant:
    key: str
    zh_label: str
    en_label: str
    tex_rel: str
    png_path: Path


@dataclass
class InstalledThing:
    def_name: str
    category: str  # weapon | mech | apparel | building | meal | resource | special
    en_label: str
    zh_label: str
    tex_path: str
    graphic_class: str
    draw_size: Tuple[float, float]
    ui_icon_path: Optional[str] = None
    size: Tuple[int, int] = (1, 1)
    stack_limit: int = 1
    mass: Optional[float] = None
    range_val: Optional[float] = None
    damage: Optional[int] = None
    ap: Optional[float] = None
    bandwidth: Optional[int] = None
    recoil_fraction: Optional[float] = None
    png_files: List[Path] = field(default_factory=list)
    variants: List[InstalledVariant] = field(default_factory=list)
    shared_defs: List[str] = field(default_factory=list)


def parse_vec2(raw: Optional[str], default: Tuple[float, float] = (1.0, 1.0)) -> Tuple[float, float]:
    if not raw:
        return default
    s = raw.strip().strip("()")
    parts = [p.strip() for p in s.split(",") if p.strip()]
    try:
        if len(parts) == 1:
            v = float(parts[0])
            return (v, v)
        if len(parts) >= 2:
            return (float(parts[0]), float(parts[1]))
    except ValueError:
        pass
    return default


class RepoCatalog:
    def __init__(self) -> None:
        self.zh_thing_labels: Dict[str, str] = {}
        self.en_thing_labels: Dict[str, str] = {}
        self.zh_keyed: Dict[str, str] = {}
        self.en_keyed: Dict[str, str] = {}
        self.zh_workmodes: Dict[str, str] = {}
        self.en_workmodes: Dict[str, str] = {}
        self.style_defs: Dict[str, str] = {}  # styleDefName -> texPath
        self.projectile_stats: Dict[str, Tuple[Optional[int], Optional[float]]] = {}
        self.pawnkind_graphics: Dict[str, Tuple[str, Tuple[float, float]]] = {}
        self.things: Dict[str, InstalledThing] = {}
        self.workmodes: List[Tuple[str, str, str, Path]] = []
        self._load_all()

    def _load_lang_dir(self, base: Path, is_zh: bool) -> None:
        if not base.exists():
            return
        for xml_path in sorted(base.rglob("*.xml")):
            try:
                root = ET.parse(xml_path).getroot()
            except ET.ParseError:
                continue
            rel = xml_path.relative_to(base).as_posix()
            for elem in root:
                tag = elem.tag
                txt = (elem.text or "").strip()
                if not txt:
                    continue
                if "DefInjected/ThingDef/" in rel and tag.endswith(".label") and ".tools." not in tag:
                    dn = tag[: -len(".label")]
                    if is_zh:
                        self.zh_thing_labels[dn] = txt
                    else:
                        self.en_thing_labels[dn] = txt
                elif "DefInjected/MechWorkModeDef/" in rel and tag.endswith(".label"):
                    dn = tag[: -len(".label")]
                    if is_zh:
                        self.zh_workmodes[dn] = txt
                    else:
                        self.en_workmodes[dn] = txt
                elif rel.startswith("Keyed/"):
                    if is_zh:
                        self.zh_keyed[tag] = txt
                    else:
                        self.en_keyed[tag] = txt

    def resolve_tex_files(self, tex_path: str) -> List[Path]:
        if not tex_path:
            return []
        exact = TEXTURES_DIR / f"{tex_path}.png"
        found: List[Path] = []
        if exact.exists():
            found.append(exact)
        folder = TEXTURES_DIR / tex_path
        if folder.is_dir():
            found.extend(sorted(folder.glob("*.png")))
        else:
            parent = exact.parent
            stem = exact.stem
            if parent.is_dir():
                for p in sorted(parent.glob(f"{stem}_*.png")):
                    if p.stem.endswith(("_Barrel", "_Chassis")):
                        continue
                    if p not in found:
                        found.append(p)
        return found

    def _load_all(self) -> None:
        self._load_lang_dir(LANG_ZH_DIR, is_zh=True)
        self._load_lang_dir(LANG_EN_DIR, is_zh=False)

        # StyleDefs
        style_dir = DEFS_DIR / "ThingStyleDefs"
        if style_dir.exists():
            for xp in sorted(style_dir.glob("*.xml")):
                root = ET.parse(xp).getroot()
                for sd in root.findall("ThingStyleDef"):
                    dn = (sd.findtext("defName") or "").strip()
                    tp = (sd.findtext("graphicData/texPath") or "").strip()
                    if dn and tp:
                        self.style_defs[dn] = tp

        # WorkModes
        wm_dir = DEFS_DIR / "MechWorkModeDefs"
        if wm_dir.exists():
            for xp in sorted(wm_dir.glob("*.xml")):
                root = ET.parse(xp).getroot()
                for wm in root.findall("MechWorkModeDef"):
                    dn = (wm.findtext("defName") or "").strip()
                    en = self.en_workmodes.get(dn) or (wm.findtext("label") or dn).strip()
                    zh = self.zh_workmodes.get(dn, en)
                    ip = (wm.findtext("iconPath") or "").strip()
                    p = TEXTURES_DIR / f"{ip}.png"
                    if p.exists():
                        self.workmodes.append((dn, zh, en.title(), p))

        # First pass over ThingDefs: projectiles & PawnKindDefs
        thing_dir = DEFS_DIR / "ThingDefs"
        xml_trees: List[ET.Element] = []
        for xp in sorted(thing_dir.glob("*.xml")):
            root = ET.parse(xp).getroot()
            xml_trees.append(root)
            for td in root.findall("ThingDef"):
                dn = (td.findtext("defName") or "").strip()
                proj = td.find("projectile")
                if dn and proj is not None:
                    dmg_txt = proj.findtext("damageAmountBase")
                    ap_txt = proj.findtext("armorPenetrationBase")
                    dmg = int(dmg_txt) if dmg_txt and dmg_txt.isdigit() else None
                    ap = float(ap_txt) if ap_txt else None
                    self.projectile_stats[dn] = (dmg, ap)
            for pk in root.findall("PawnKindDef"):
                race = (pk.findtext("race") or "").strip()
                bg = pk.find("lifeStages/li/bodyGraphicData")
                if race and bg is not None:
                    tp = (bg.findtext("texPath") or "").strip()
                    ds = parse_vec2(bg.findtext("drawSize"), (1.0, 1.0))
                    self.pawnkind_graphics[race] = (tp, ds)

        # Second pass: actual installable ThingDefs with landed Textures/ PNGs
        for root in xml_trees:
            for td in root.findall("ThingDef"):
                dn = (td.findtext("defName") or "").strip()
                if not dn or td.find("projectile") is not None:
                    continue
                parent_name = td.attrib.get("ParentName", "")
                tp = (td.findtext("graphicData/texPath") or "").strip()
                gc = (td.findtext("graphicData/graphicClass") or "Graphic_Single").strip()
                ds = parse_vec2(td.findtext("graphicData/drawSize"), (1.0, 1.0))
                if not tp and dn in self.pawnkind_graphics:
                    tp, ds = self.pawnkind_graphics[dn]
                    gc = "Graphic_Multi"

                pngs = self.resolve_tex_files(tp)
                if not pngs:
                    # Strictly exclude any Def without landed PNGs in Textures/
                    continue

                en_lbl = self.en_thing_labels.get(dn) or (td.findtext("label") or dn).strip()
                zh_lbl = self.zh_thing_labels.get(dn, en_lbl)
                ui_icon = (td.findtext("uiIconPath") or "").strip() or None

                # Categorize
                if tp.startswith("Things/Item/Equipment/WeaponRanged/") or "Gun" in parent_name:
                    cat = "weapon"
                elif parent_name == "BaseMechanoid" or tp.startswith("Things/Pawn/Mech/"):
                    cat = "mech"
                elif parent_name == "ApparelBase" or tp.startswith("Things/Item/Equipment/Apparel/"):
                    cat = "apparel"
                elif "Building" in parent_name or "Bench" in parent_name or tp.startswith("Things/Building/"):
                    cat = "building"
                elif "Meal" in parent_name or tp.startswith("Things/Item/Meal/"):
                    cat = "meal"
                elif "Resource" in parent_name or tp.startswith("Things/Item/Resource/"):
                    cat = "resource"
                else:
                    cat = "special"

                sz_raw = parse_vec2(td.findtext("size"), (1.0, 1.0))
                size_cells = (int(round(sz_raw[0])), int(round(sz_raw[1])))
                stack_lim = int(td.findtext("stackLimit") or "1")
                mass_txt = td.findtext("statBases/Mass")
                mass_v = float(mass_txt) if mass_txt else None
                bw_txt = td.findtext("statBases/BandwidthCost")
                bw_v = int(float(bw_txt)) if bw_txt else None

                rng_txt = td.findtext("verbs/li/range")
                rng_v = float(rng_txt) if rng_txt else None
                def_proj = (td.findtext("verbs/li/defaultProjectile") or "").strip()
                dmg_v, ap_v = self.projectile_stats.get(def_proj, (None, None))

                variants: List[InstalledVariant] = []
                recoil_frac_v: Optional[float] = None
                # Discover comps automatically
                for li in td.findall("comps/li"):
                    cclass = li.attrib.get("Class", "")
                    if "CompProperties_LongRecoilBarrel" in cclass:
                        rf_txt = (li.findtext("maxRecoilFraction") or "").strip()
                        recoil_frac_v = float(rf_txt) if rf_txt else 0.10
                    if "CompProperties_WeaponStyleVariants" in cclass:
                        prefix = (li.findtext("styleDefPrefix") or "").strip()
                        paints = []
                        for pnode in li.findall("paints/li"):
                            pk = (pnode.findtext("key") or "").strip()
                            lk = (pnode.findtext("labelKey") or "").strip()
                            paints.append((pk, self.zh_keyed.get(lk, pk), self.en_keyed.get(lk, pk)))
                        optics = []
                        for onode in li.findall("optics/li"):
                            ok = (onode.findtext("key") or "").strip()
                            lk = (onode.findtext("labelKey") or "").strip()
                            optics.append((ok, self.zh_keyed.get(lk, ok), self.en_keyed.get(lk, ok)))
                        if optics and paints:
                            for ok, ozh, oen in optics:
                                for pk, pzh, pen in paints:
                                    sname = f"{prefix}{ok}_{pk}"
                                    stp = self.style_defs.get(sname, "")
                                    spng = TEXTURES_DIR / f"{stp}.png"
                                    if stp and spng.exists():
                                        variants.append(
                                            InstalledVariant(
                                                key=f"{ok}_{pk}",
                                                zh_label=f"{ozh} · {pzh}",
                                                en_label=f"{oen} / {pen}",
                                                tex_rel=stp,
                                                png_path=spng,
                                            )
                                        )
                        elif paints:
                            for pk, pzh, pen in paints:
                                sname = f"{prefix}{pk}"
                                stp = self.style_defs.get(sname, "")
                                spng = TEXTURES_DIR / f"{stp}.png"
                                if stp and spng.exists():
                                    variants.append(
                                        InstalledVariant(
                                            key=pk,
                                            zh_label=pzh,
                                            en_label=pen,
                                            tex_rel=stp,
                                            png_path=spng,
                                        )
                                    )

                self.things[dn] = InstalledThing(
                    def_name=dn,
                    category=cat,
                    en_label=en_lbl,
                    zh_label=zh_lbl,
                    tex_path=tp,
                    graphic_class=gc,
                    draw_size=ds,
                    ui_icon_path=ui_icon,
                    size=size_cells,
                    stack_limit=stack_lim,
                    mass=mass_v,
                    range_val=rng_v,
                    damage=dmg_v,
                    ap=ap_v,
                    bandwidth=bw_v,
                    recoil_fraction=recoil_frac_v,
                    png_files=pngs,
                    variants=variants,
                )


# ---------------------------------------------------------------------------
# Image & In-Game Compositing Utilities
# ---------------------------------------------------------------------------
def load_rgba(rel_or_path: str | Path) -> Image.Image:
    p = Path(rel_or_path) if isinstance(rel_or_path, Path) else (TEXTURES_DIR / rel_or_path)
    if p.suffix.lower() != ".png":
        p = p.with_suffix(".png")
    return Image.open(p).convert("RGBA")


def crop_alpha(im: Image.Image, pad: int = 2) -> Image.Image:
    bb = im.getchannel("A").getbbox()
    if not bb:
        return im
    x0 = max(0, bb[0] - pad)
    y0 = max(0, bb[1] - pad)
    x1 = min(im.width, bb[2] + pad)
    y1 = min(im.height, bb[3] + pad)
    return im.crop((x0, y0, x1, y1))


def composite_pikeman(
    paint: str,
    facing: str = "east",
    moving: bool = False,
    turret_angle_deg: Optional[float] = None,
    with_turret: bool = True,
) -> Image.Image:
    """
    Exact reproduction of PikemanHullWorker.Socket & PostDraw:
    Hull is 512px at 2.25 cells; CIWS turret is 512px at 2.05 cells, pivot at (256, 256), pointing East (+X).
    """
    move_tag = "_Moving" if moving else ""
    base_facing = "east" if facing == "west" else facing
    hull = load_rgba(f"Things/Pawn/Mech/IndustrialPikeman/{paint}{move_tag}_{base_facing}.png")
    if facing == "west":
        hull = hull.transpose(Image.Transpose.FLIP_LEFT_RIGHT)

    canvas_sz = 720
    cx = canvas_sz // 2
    cy = canvas_sz // 2
    out = Image.new("RGBA", (canvas_sz, canvas_sz), (0, 0, 0, 0))
    out.alpha_composite(hull, (cx - 256, cy - 256))

    if not with_turret:
        return crop_alpha(out, pad=4)

    turret = load_rgba(f"Things/Item/Equipment/WeaponRanged/UltralightCIWS145_{paint}.png")
    px_per_cell = 512.0 / 2.25
    sockets = {
        "north": (0.0, 0.3252, 0.0),
        "east": (-0.0527, 0.3955, 90.0),
        "south": (0.0, 0.3164, 180.0),
        "west": (0.0527, 0.3955, 270.0),
    }
    sx, sz, def_ang = sockets[facing]
    ang = def_ang if turret_angle_deg is None else turret_angle_deg
    # Scale turret by 2.05 / 2.25 around center
    t_px = int(round(512.0 * (2.05 / 2.25)))
    if t_px % 2 == 1:
        t_px += 1
    turret_scaled = turret.resize((t_px, t_px), Image.Resampling.LANCZOS)
    # PIL rotates counter-clockwise; RimWorld angle 0=North, 90=East(0deg), 180=South(-90deg CCW)
    pil_ccw = 90.0 - ang
    turret_rot = turret_scaled.rotate(pil_ccw, resample=Image.Resampling.BICUBIC, expand=True)
    sock_x = cx + int(round(sx * px_per_cell))
    sock_y = cy - int(round(sz * px_per_cell))
    out.alpha_composite(
        turret_rot,
        (sock_x - turret_rot.width // 2, sock_y - turret_rot.height // 2),
    )
    return crop_alpha(out, pad=4)


def composite_cosmoneer(facing: str = "south", geared: bool = True) -> Image.Image:
    """
    Exact reproduction of AyameICCT_SoldierTree + SoldierApparel:
    Head offset on 512px body canvas is dy = -116 (verified 0.0000 alpha diff vs Icon_Bare).
    TacticalCommsRig has <dataNorth><layer>88</layer></dataNorth>, rendering over Head/Helmet on North.
    """
    canvas_sz = 660
    ox = (canvas_sz - 512) // 2
    oy = 132
    head_dy = -116

    body = load_rgba(f"Things/Pawn/Mech/HumanoidSoldier/Body_{facing}.png")
    head = load_rgba(f"Things/Pawn/Mech/HumanoidSoldier/Head_{facing}.png")
    out = Image.new("RGBA", (canvas_sz, canvas_sz), (0, 0, 0, 0))
    out.alpha_composite(body, (ox, oy))

    if not geared:
        out.alpha_composite(head, (ox, oy + head_dy))
        return crop_alpha(out, pad=4)

    rig = load_rgba(f"Things/Item/Equipment/Apparel/TacticalCommsRig/Rig_{facing}.png")
    helm = load_rgba(f"Things/Item/Equipment/Apparel/TacticalFastHelmet/Helmet_{facing}.png")
    if facing == "north":
        out.alpha_composite(head, (ox, oy + head_dy))
        out.alpha_composite(helm, (ox, oy + head_dy))
        out.alpha_composite(rig, (ox, oy))
    else:
        out.alpha_composite(rig, (ox, oy))
        out.alpha_composite(head, (ox, oy + head_dy))
        out.alpha_composite(helm, (ox, oy + head_dy))
    return crop_alpha(out, pad=4)


def composite_standing_holo(facing: str = "south", ppu: int = 220) -> Image.Image:
    """
    Exact world-space map composite of AyameICCT_HoloSignboard:
    Base drawSize = (2.4, 1.6) [swapped to (1.6, 2.4) for east/west].
    Hologram drawSize = (3.8, 3.8), drawOffsetSouth/North = (0, 0, +0.73).
    """
    cw, ch = int(4.2 * ppu), int(4.8 * ppu)
    cx, cy = cw // 2, int(ch * 0.66)
    out = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))

    base = load_rgba(f"Things/Building/HoloSignboard/HoloSignboardBase_{facing}.png")
    holo = load_rgba(f"Things/Building/HoloSignboard/HoloSignboardHologram_{facing}.png")

    bw_cells, bh_cells = (2.4, 1.6) if facing in ("south", "north") else (1.6, 2.4)
    bw_px, bh_px = int(round(bw_cells * ppu)), int(round(bh_cells * ppu))
    base_s = base.resize((bw_px, bh_px), Image.Resampling.LANCZOS)
    out.alpha_composite(base_s, (cx - bw_px // 2, cy - bh_px // 2))

    hw_px = int(round(3.8 * ppu))
    holo_s = holo.resize((hw_px, hw_px), Image.Resampling.LANCZOS)
    oz = 0.73 if facing in ("south", "north") else 0.0
    hy = cy - int(round(oz * ppu))
    out.alpha_composite(holo_s, (cx - hw_px // 2, hy - hw_px // 2))
    return crop_alpha(out, pad=6)


def composite_wall_holo_map(facing: str = "north", ppu: int = 220) -> Image.Image:
    """
    Exact world-space map composite of AyameICCT_WallHoloSignboard with clean architectural wall slab:
    Room cell at (0, 0); supporting wall at CardinalDirections[facing];
    Base drawSize=(1,1) offset 0.9 toward wall; Hologram drawSize=(2.6,2.6) offset 0.72 toward wall.
    """
    cw = int(2.6 * ppu)
    ch = int(2.6 * ppu)
    cx, cy = cw // 2, ch // 2

    dirs = {
        "north": (0, 1),
        "east": (1, 0),
        "south": (0, -1),
        "west": (-1, 0),
    }
    wx, wz = dirs[facing]

    out = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(out)

    half = ppu // 2
    # Compact indoor floor zone right in front of the wall (0.62 x 1.08 cells)
    if wx == 0:
        fx0, fx1 = cx - int(0.56 * ppu), cx + int(0.56 * ppu)
        if wz == 1:  # north wall above room
            fy0, fy1 = cy - half, cy + int(0.10 * ppu)
            wx0, wy0, wx1, wy1 = fx0, fy0 - int(0.34 * ppu), fx1, fy0
        else:  # south wall below room
            fy0, fy1 = cy - int(0.10 * ppu), cy + half
            wx0, wy0, wx1, wy1 = fx0, fy1, fx1, fy1 + int(0.34 * ppu)
    else:
        fy0, fy1 = cy - int(0.56 * ppu), cy + int(0.56 * ppu)
        if wx == 1:  # east wall right of room
            fx0, fx1 = cx - int(0.10 * ppu), cx + half
            wx0, wy0, wx1, wy1 = fx1, fy0, fx1 + int(0.34 * ppu), fy1
        else:  # west wall left of room
            fx0, fx1 = cx - half, cx + int(0.10 * ppu)
            wx0, wy0, wx1, wy1 = fx0 - int(0.34 * ppu), fy0, fx0, fy1

    d.rounded_rectangle((fx0, fy0, fx1, fy1), radius=4, fill=(24, 38, 40, 145), outline=(58, 96, 90, 155), width=2)
    d.rounded_rectangle((wx0, wy0, wx1, wy1), radius=4, fill=(58, 67, 80, 245), outline=(22, 26, 32, 255), width=3)
    d.rounded_rectangle((wx0 + 4, wy0 + 4, wx1 - 4, wy1 - 4), radius=2, outline=(88, 100, 118, 180), width=1)

    base_offsets = {"north": (0.0, 0.66), "south": (0.0, -0.40), "east": (0.40, 0.08), "west": (-0.40, 0.08)}
    holo_offsets = {"north": (0.0, 1.17), "south": (0.0, 0.08), "east": (0.39, 0.56), "west": (-0.39, 0.56)}
    box, boz = base_offsets[facing]
    hox, hoz = holo_offsets[facing]

    base = load_rgba(f"Things/Building/WallHoloSignboard/WallHoloSignboardBase_{facing}.png")
    base_s = base.resize((ppu, ppu), Image.Resampling.LANCZOS)
    bx = cx + int(round(box * ppu)) - ppu // 2
    by = cy - int(round(boz * ppu)) - ppu // 2
    out.alpha_composite(base_s, (bx, by))

    holo = load_rgba(f"Things/Building/WallHoloSignboard/WallHoloSignboardHologram_{facing}.png")
    hsz = int(round(2.6 * ppu))
    holo_s = holo.resize((hsz, hsz), Image.Resampling.LANCZOS)
    hx = cx + int(round(hox * ppu)) - hsz // 2
    hy = cy - int(round(hoz * ppu)) - hsz // 2
    out.alpha_composite(holo_s, (hx, hy))

    return crop_alpha(out, pad=6)


# ---------------------------------------------------------------------------
# UI / Board Drawing Primitives
# ---------------------------------------------------------------------------
def make_board_canvas(width: int, height: int) -> Image.Image:
    im = Image.new("RGBA", (width, height), PAL["canvas_bg"])
    d = ImageDraw.Draw(im)
    # Subtle architectural grid
    for x in range(0, width, 32):
        col = PAL["grid_major"] if x % 160 == 0 else PAL["grid_minor"]
        d.line([(x, 0), (x, height)], fill=col, width=1)
    for y in range(0, height, 32):
        col = PAL["grid_major"] if y % 160 == 0 else PAL["grid_minor"]
        d.line([(0, y), (width, y)], fill=col, width=1)
    # Crosshair ticks on major intersections
    for x in range(160, width, 160):
        for y in range(160, height, 160):
            d.line([(x - 4, y), (x + 4, y)], fill=(52, 63, 78, 255), width=1)
            d.line([(x, y - 4), (x, y + 4)], fill=(52, 63, 78, 255), width=1)
    return im


def draw_text_audited(
    draw: ImageDraw.ImageDraw,
    auditor: LayoutAuditor,
    xy: Tuple[int, int],
    text: str,
    bold: bool = False,
    size: int = 16,
    min_size: int = 11,
    max_width: int = 1000,
    fill: Tuple[int, int, int, int] = PAL["text_primary"],
    align: str = "left",  # left | center | right
) -> Tuple[int, int, int, int]:
    font, fitted = fit_font(text, bold=bold, max_size=size, min_size=min_size, max_width=max_width)
    bb = font.getbbox(fitted)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    x, y = xy
    if align == "center":
        tx = x - tw // 2 - bb[0]
    elif align == "right":
        tx = x - tw - bb[0]
    else:
        tx = x - bb[0]
    ty = y - bb[1]
    draw.text((tx, ty), fitted, font=font, fill=fill)
    rect = (tx + bb[0], ty + bb[1], tx + bb[2], ty + bb[3])
    auditor.add(rect, "text", fitted)
    return rect


def draw_pill(
    draw: ImageDraw.ImageDraw,
    auditor: LayoutAuditor,
    x: int,
    y: int,
    text: str,
    accent: Tuple[int, int, int, int] = PAL["accent_amber"],
    bg: Tuple[int, int, int, int] = PAL["pill_bg"],
    size: int = 13,
    right_align: bool = False,
) -> int:
    font = get_font(bold=True, size=size)
    bb = font.getbbox(text)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    pad_x, pad_y = 10, 5
    pw = tw + pad_x * 2 + 6
    ph = max(24, th + pad_y * 2)
    px0 = (x - pw) if right_align else x
    py0 = y
    px1 = px0 + pw
    py1 = py0 + ph
    draw.rounded_rectangle((px0, py0, px1, py1), radius=5, fill=bg, outline=PAL["pill_border"], width=1)
    draw.rounded_rectangle((px0 + 3, py0 + 4, px0 + 6, py1 - 4), radius=1, fill=accent)
    tx = px0 + pad_x + 4 - bb[0]
    ty = py0 + (ph - th) // 2 - bb[1]
    draw.text((tx, ty), text, font=font, fill=PAL["text_primary"])
    auditor.add((tx + bb[0], ty + bb[1], tx + bb[2], ty + bb[3]), "text", f"pill:{text}")
    return pw


def draw_board_header(
    canvas: Image.Image,
    auditor: LayoutAuditor,
    code_tag: str,
    zh_title: str,
    en_subtitle: str,
    badges: Sequence[Tuple[str, Tuple[int, int, int, int]]],
) -> int:
    d = ImageDraw.Draw(canvas)
    x0, y0 = MARGIN, 24
    x1, y1 = BOARD_W - MARGIN, 134
    d.rounded_rectangle((x0, y0, x1, y1), radius=8, fill=PAL["header_bg"], outline=PAL["header_border"], width=1)

    # Top tri-band faction bar (IOC Red Flag + Tactical Amber + Cha Chaan Teng Jade)
    w_tot = x1 - x0 - 4
    w_red = int(w_tot * 0.68)
    w_amb = int(w_tot * 0.16)
    d.rectangle((x0 + 2, y0 + 2, x0 + 2 + w_red, y0 + 6), fill=PAL["accent_red"])
    d.rectangle((x0 + 2 + w_red, y0 + 2, x0 + 2 + w_red + w_amb, y0 + 6), fill=PAL["accent_amber"])
    d.rectangle((x0 + 2 + w_red + w_amb, y0 + 2, x1 - 2, y0 + 6), fill=PAL["accent_jade"])

    # Left vertical emblem bar
    d.rounded_rectangle((x0 + 18, y0 + 20, x0 + 26, y1 - 18), radius=2, fill=PAL["accent_red"])

    draw_text_audited(
        d, auditor, (x0 + 40, y0 + 18), code_tag,
        bold=True, size=14, max_width=700, fill=PAL["accent_amber"]
    )
    draw_text_audited(
        d, auditor, (x0 + 40, y0 + 42), zh_title,
        bold=True, size=29, max_width=1120, fill=PAL["text_primary"]
    )
    draw_text_audited(
        d, auditor, (x0 + 40, y0 + 82), en_subtitle,
        bold=False, size=15, max_width=1120, fill=PAL["text_secondary"]
    )

    # Right-side badges
    rx = x1 - 20
    for btxt, bcol in reversed(badges):
        pw = draw_pill(d, auditor, rx, y0 + 24, btxt, accent=bcol, size=13, right_align=True)
        rx -= pw + 10

    draw_text_audited(
        d,
        auditor,
        (x1 - 20, y0 + 78),
        "数据源: Defs/ + Textures/ 已实装正式贴图 (严选排除 Assets/draft/ 未实装草稿)",
        bold=False,
        size=13,
        max_width=640,
        fill=PAL["text_muted"],
        align="right",
    )
    return y1 + 18


def draw_board_footer(
    canvas: Image.Image,
    auditor: LayoutAuditor,
    y: int,
    note_left: str,
    note_right: str = "星际茶餐厅 · INTERSTELLAR CHA CHAAN TENG (RIMWORLD 1.7) · DATA-DRIVEN SHOWCASE",
) -> None:
    d = ImageDraw.Draw(canvas)
    d.line([(MARGIN, y), (BOARD_W - MARGIN, y)], fill=PAL["card_border"], width=1)
    draw_text_audited(
        d, auditor, (MARGIN, y + 10), note_left,
        bold=False, size=13, max_width=1050, fill=PAL["text_muted"]
    )
    draw_text_audited(
        d, auditor, (BOARD_W - MARGIN, y + 10), note_right,
        bold=True, size=13, max_width=780, fill=PAL["text_muted"], align="right"
    )


def draw_section_banner(
    canvas: Image.Image,
    auditor: LayoutAuditor,
    y: int,
    zh_title: str,
    en_title: str,
    accent: Tuple[int, int, int, int] = PAL["accent_red"],
) -> int:
    d = ImageDraw.Draw(canvas)
    h = 34
    d.rounded_rectangle((MARGIN, y, MARGIN + 8, y + h), radius=2, fill=accent)
    r1 = draw_text_audited(
        d, auditor, (MARGIN + 18, y + 4), zh_title,
        bold=True, size=20, max_width=880, fill=PAL["text_primary"]
    )
    draw_text_audited(
        d, auditor, (r1[2] + 14, y + 9), en_title,
        bold=False, size=14, max_width=860, fill=PAL["text_secondary"]
    )
    line_x = max(r1[2] + 24 + measure_text(en_title, get_font(False, 14))[0], MARGIN + 420)
    if line_x < BOARD_W - MARGIN - 20:
        d.line([(line_x, y + h // 2), (BOARD_W - MARGIN, y + h // 2)], fill=PAL["card_border"], width=1)
    return y + h + 10


def draw_card_shell(
    canvas: Image.Image,
    auditor: LayoutAuditor,
    rect: Tuple[int, int, int, int],
    zh_title: str,
    en_title: str,
    pills: Sequence[Tuple[str, Tuple[int, int, int, int]]] = (),
    accent: Tuple[int, int, int, int] = PAL["accent_amber"],
) -> Tuple[int, int, int, int]:
    """Draws an industrial specimen card and returns its inner body rect (bx0, by0, bx1, by1)."""
    d = ImageDraw.Draw(canvas)
    x0, y0, x1, y1 = rect
    hdr_h = 52
    d.rounded_rectangle((x0, y0, x1, y1), radius=8, fill=PAL["card_bg"], outline=PAL["card_border"], width=1)
    d.rounded_rectangle((x0 + 1, y0 + 1, x1 - 1, y0 + hdr_h), radius=7, fill=PAL["card_header"])
    d.rectangle((x0 + 1, y0 + hdr_h - 6, x1 - 1, y0 + hdr_h), fill=PAL["card_header"])
    d.line([(x0 + 1, y0 + hdr_h), (x1 - 1, y0 + hdr_h)], fill=PAL["card_border"], width=1)
    # Left accent bar in header
    d.rounded_rectangle((x0 + 12, y0 + 11, x0 + 17, y0 + hdr_h - 11), radius=2, fill=accent)

    # Compute pills width first so title never collides with pills
    rx = x1 - 14
    for ptxt, pcol in reversed(pills):
        pw = draw_pill(d, auditor, rx, y0 + 14, ptxt, accent=pcol, size=12, right_align=True)
        rx -= pw + 8

    avail_title_w = max(140, rx - (x0 + 28) - 10)
    draw_text_audited(
        d, auditor, (x0 + 26, y0 + 8), zh_title,
        bold=True, size=18, min_size=13, max_width=avail_title_w, fill=PAL["text_primary"]
    )
    draw_text_audited(
        d, auditor, (x0 + 26, y0 + 31), en_title,
        bold=False, size=12, min_size=10, max_width=avail_title_w, fill=PAL["text_secondary"]
    )
    return (x0 + 14, y0 + hdr_h + 12, x1 - 14, y1 - 12)


_STAGE_CACHE: Dict[Tuple[int, int, str], Image.Image] = {}


def build_stage_backdrop(w: int, h: int, style: str = "armory") -> Image.Image:
    key = (w, h, style)
    if key in _STAGE_CACHE:
        return _STAGE_CACHE[key].copy()

    if style == "holo":
        c_top, c_bot, c_bdr = PAL["stage_holo_top"], PAL["stage_holo_bot"], PAL["stage_holo_border"]
        grid_col = (42, 74, 70, 55)
    elif style == "culinary":
        c_top, c_bot, c_bdr = PAL["stage_culinary_top"], PAL["stage_culinary_bot"], PAL["stage_culinary_border"]
        grid_col = (88, 98, 114, 52)
    else:
        c_top, c_bot, c_bdr = PAL["stage_armory_top"], PAL["stage_armory_bot"], PAL["stage_armory_border"]
        grid_col = PAL["stage_armory_grid"]

    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    # Smooth vertical matte studio plate
    grad = Image.new("RGBA", (1, max(2, h)), (0, 0, 0, 255))
    for py in range(max(2, h)):
        t = py / max(1, h - 1)
        r = int(round(c_top[0] * (1 - t) + c_bot[0] * t))
        g = int(round(c_top[1] * (1 - t) + c_bot[1] * t))
        b = int(round(c_top[2] * (1 - t) + c_bot[2] * t))
        grad.putpixel((0, py), (r, g, b, 255))
    grad_full = grad.resize((w, h), Image.Resampling.BILINEAR)

    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=6, fill=255)
    im.paste(grad_full, (0, 0), mask)

    d = ImageDraw.Draw(im)
    # Subtle technical reticle lines
    step = 28 if min(w, h) < 180 else 36
    for gx in range(step, w - 8, step):
        d.line([(gx, 4), (gx, h - 5)], fill=grid_col, width=1)
    for gy in range(step, h - 8, step):
        d.line([(4, gy), (w - 5, gy)], fill=grid_col, width=1)

    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=6, outline=c_bdr, width=1)
    # Corner bracket ticks
    tk = 7
    hi = (min(255, c_bdr[0] + 35), min(255, c_bdr[1] + 35), min(255, c_bdr[2] + 35), 210)
    for cx_0, cy_0, dx, dy in [
        (3, 3, 1, 1),
        (w - 4, 3, -1, 1),
        (3, h - 4, 1, -1),
        (w - 4, h - 4, -1, -1),
    ]:
        d.line([(cx_0, cy_0), (cx_0 + dx * tk, cy_0)], fill=hi, width=1)
        d.line([(cx_0, cy_0), (cx_0, cy_0 + dy * tk)], fill=hi, width=1)

    _STAGE_CACHE[key] = im
    return im.copy()


def place_stage_item(
    canvas: Image.Image,
    auditor: LayoutAuditor,
    rect: Tuple[int, int, int, int],
    sprite: Image.Image,
    caption_zh: Optional[str] = None,
    caption_en: Optional[str] = None,
    style: str = "armory",
    trim_alpha: bool = True,
    pad_px: int = 12,
    max_scale: float = 2.2,
    draw_pivot: bool = False,
    contact_shadow: bool = False,
) -> None:
    """Draws a stage box with optional bottom caption strip and places sprite centered inside viewport."""
    x0, y0, x1, y1 = rect
    w, h = x1 - x0, y1 - y0
    cap_h = 0
    if caption_zh and caption_en:
        cap_h = 40
    elif caption_zh or caption_en:
        cap_h = 24

    stage_h = h - cap_h
    stage = build_stage_backdrop(w, stage_h, style=style)
    canvas.alpha_composite(stage, (x0, y0))
    d = ImageDraw.Draw(canvas)

    # Optional turret rotation center crosshair (for full-canvas top-down turret)
    if draw_pivot:
        pcx, pcy = x0 + w // 2, y0 + stage_h // 2
        d.ellipse((pcx - 24, pcy - 24, pcx + 24, pcy + 24), outline=(230, 178, 74, 115), width=1)
        d.line([(pcx - 32, pcy), (pcx + 32, pcy)], fill=(230, 178, 74, 115), width=1)
        d.line([(pcx, pcy - 32), (pcx, pcy + 32)], fill=(230, 178, 74, 115), width=1)

    src = crop_alpha(sprite, pad=2) if trim_alpha else sprite
    avail_w = max(16, w - pad_px * 2)
    avail_h = max(16, stage_h - pad_px * 2)
    scale = min(avail_w / max(1, src.width), avail_h / max(1, src.height), max_scale)

    nw = max(1, int(round(src.width * scale)))
    nh = max(1, int(round(src.height * scale)))
    resample = Image.Resampling.NEAREST if (src.width <= 64 and scale >= 1.25) else Image.Resampling.LANCZOS
    resized = src.resize((nw, nh), resample)

    sx = x0 + (w - nw) // 2
    sy = y0 + (stage_h - nh) // 2

    if contact_shadow:
        sh_w = int(nw * 0.72)
        sh_h = max(8, int(nh * 0.12))
        sh = Image.new("RGBA", (w, stage_h), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh)
        scx = w // 2
        scy = (stage_h + nh) // 2 - max(3, sh_h // 3)
        sd.ellipse((scx - sh_w // 2, scy - sh_h // 2, scx + sh_w // 2, scy + sh_h // 2), fill=(8, 10, 14, 70))
        canvas.alpha_composite(sh, (x0, y0))

    canvas.alpha_composite(resized, (sx, sy))
    auditor.add((sx, sy, sx + nw, sy + nh), "sprite", caption_zh or caption_en or "sprite")

    if cap_h > 0:
        cy0 = y0 + stage_h + 3
        if caption_zh and caption_en:
            draw_text_audited(
                d, auditor, (x0 + w // 2, cy0), caption_zh,
                bold=True, size=13, min_size=10, max_width=w - 8,
                fill=PAL["text_primary"], align="center",
            )
            draw_text_audited(
                d, auditor, (x0 + w // 2, cy0 + 19), caption_en,
                bold=False, size=11, min_size=9, max_width=w - 8,
                fill=PAL["text_muted"], align="center",
            )
        else:
            lbl = caption_zh or caption_en or ""
            draw_text_audited(
                d, auditor, (x0 + w // 2, cy0 + 2), lbl,
                bold=True, size=12, min_size=10, max_width=w - 8,
                fill=PAL["text_secondary"], align="center",
            )


def place_gizmo_chip(
    canvas: Image.Image,
    auditor: LayoutAuditor,
    rect: Tuple[int, int, int, int],
    icon_rel: str,
    label_zh: str,
) -> None:
    p = TEXTURES_DIR / icon_rel
    if not p.exists():
        return
    ic = load_rgba(p)
    x0, y0, x1, y1 = rect
    w, h = x1 - x0, y1 - y0
    cap_h = 20
    box_h = h - cap_h
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle(
        (x0, y0, x1, y0 + box_h),
        radius=6,
        fill=PAL["stage_icon_bg"],
        outline=PAL["stage_icon_border"],
        width=1,
    )
    src = crop_alpha(ic, pad=2)
    avail = min(w - 12, box_h - 12)
    sc = min(avail / max(1, src.width), avail / max(1, src.height), 2.0)
    nw, nh = max(1, int(round(src.width * sc))), max(1, int(round(src.height * sc)))
    res = Image.Resampling.NEAREST if (ic.width <= 64 and sc >= 1.2) else Image.Resampling.LANCZOS
    im_s = src.resize((nw, nh), res)
    sx = x0 + (w - nw) // 2
    sy = y0 + (box_h - nh) // 2
    canvas.alpha_composite(im_s, (sx, sy))
    auditor.add((sx, sy, sx + nw, sy + nh), "sprite", f"icon:{label_zh}")
    draw_text_audited(
        d, auditor, (x0 + w // 2, y0 + box_h + 3), label_zh,
        bold=False, size=11, min_size=9, max_width=w - 4,
        fill=PAL["text_secondary"], align="center",
    )


# ---------------------------------------------------------------------------
# BOARD 01: Core Arsenal & Heavy Ordnance (7 Core Weapons + Full Scale Lineup)
# ---------------------------------------------------------------------------
CURATED_WEAPON_DEFS = {
    "AyameICCT_RedCannon105mm",
    "AyameICCT_Gun_UltralightCIWS",
    "AyameICCT_CSLR4_SniperRifle",
    "AyameICCT_LingxingBR",
    "AyameICCT_CSLR49_SniperRifle",
    "AyameICCT_BolivarSMG",
    "AyameICCT_VectorPDW",
}


def collect_extra_weapons(catalog: RepoCatalog) -> List[InstalledThing]:
    """
    Automatically discovers any additional installed weapons in Defs/ + Textures/
    (such as the 6 MW anti-materiel rifles & autocannons, plus any future additions).
    """
    extras_raw = [
        t for dn, t in sorted(catalog.things.items())
        if t.category == "weapon" and dn not in CURATED_WEAPON_DEFS
    ]
    # Order logically by draw_size ascending, then Bullpup before Mounted
    extras_raw.sort(
        key=lambda t: (
            round(t.draw_size[0], 3),
            1 if ("Mounted" in t.def_name or "Integrated" in t.tex_path) else 0,
            t.def_name,
        )
    )
    by_sig: Dict[Tuple[str, ...], InstalledThing] = {}
    ordered: List[InstalledThing] = []
    for t in extras_raw:
        if t.variants:
            sig = tuple(v.png_path.as_posix() for v in t.variants)
        else:
            sig = tuple(p.as_posix() for p in t.png_files)
        if sig in by_sig:
            by_sig[sig].shared_defs.append(t.zh_label)
        else:
            by_sig[sig] = t
            ordered.append(t)
    return ordered


def composite_long_recoil_demo(base_png_path: Path, recoil_frac: float = 0.09375) -> Optional[Image.Image]:
    """
    If *_Chassis.png and *_Barrel.png exist alongside base_png_path (CompProperties_LongRecoilBarrel),
    composites the full-recoil retracted state (-recoil_frac * width px along -X) to showcase the mechanism!
    """
    stem = base_png_path.with_suffix("")
    chassis_p = Path(f"{stem}_Chassis.png")
    barrel_p = Path(f"{stem}_Barrel.png")
    if not (chassis_p.exists() and barrel_p.exists()):
        return None
    ch = load_rgba(chassis_p)
    ba = load_rgba(barrel_p)
    dx = -int(round(ch.width * recoil_frac))
    out = Image.new("RGBA", ch.size, (0, 0, 0, 0))
    # Barrel renders behind/inside shroud, shifted rearward by dx
    out.alpha_composite(ba, (dx, 0))
    out.alpha_composite(ch, (0, 0))
    return out


def render_board_01_weapons(catalog: RepoCatalog) -> Tuple[Path, Dict[str, object]]:
    extra_weapons = collect_extra_weapons(catalog)

    total_h = 2400
    auditor = LayoutAuditor("01_Arsenal_Weapons.png", BOARD_W, total_h)
    canvas = make_board_canvas(BOARD_W, total_h)

    core_png_count = len(list((TEXTURES_DIR / "Things/Item/Equipment/WeaponRanged").glob("*.png")))

    y = draw_board_header(
        canvas,
        auditor,
        "CODEX BOARD 01 // CORE ARSENAL & HEAVY ORDNANCE",
        "星际茶餐厅 · 已实装轻重武器与涂装图鉴 (第一卷：常规与重火器)",
        "105mm Smoothbore “Red Cannon”, 14.5mm Roof CIWS, CS/LR4, CS/LR49, Lingxing BR, Bolivar SMG, Vector PDW & Scale Lineup",
        badges=[
            ("7 核心武器族", PAL["accent_red"]),
            (f"{core_png_count} 常规武器贴图 + 12 战术图标", PAL["accent_amber"]),
            ("信息化火控 / 多涂装切换", PAL["accent_cyan"]),
        ],
    )

    # --- SECTION 1: Heavy Ordnance & Roof CIWS ---
    y = draw_section_banner(
        canvas, auditor, y,
        "重型火炮与车载近防系统",
        "HEAVY SMOOTHBORE CANNON & TOP-DOWN MECH-MOUNTED CIWS",
        accent=PAL["accent_red"],
    )

    rc = catalog.things["AyameICCT_RedCannon105mm"]
    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (MARGIN, y, BOARD_W - MARGIN, y + 436),
        f"{rc.zh_label}  (3 涂装 × 无徽标/红星徽标 = 6 正式贴图)",
        f"{rc.en_label} · {rc.def_name} · 1024×1024 High-Res Ordnance Sprite",
        pills=[
            (f"drawSize {rc.draw_size[0]:.1f}", PAL["accent_red"]),
            ("HEAT 105 / 130% AP + 扇形后效", PAL["accent_amber"]),
            ("HE 65 / R3.0 爆破", PAL["accent_amber"]),
            ("射程 56 · 体型≥2.75", PAL["accent_cyan"]),
        ],
        accent=PAL["accent_red"],
    )
    mat_w = 1368
    col_w = (mat_w - 2 * 12) // 3
    row_h = (by1 - by0 - 12) // 2
    rc_variants = [
        ("ZTZ100_105mm_BlackIron_NoEmblem.png", "黑铁涂装 · 无徽标", "Black Iron · No Emblem"),
        ("ZTZ100_105mm_GreenCamo_NoEmblem.png", "森林数码迷彩 · 无徽标", "Forest Digital Camo · No Emblem"),
        ("ZTZ100_105mm_ParadeCamo_NoEmblem.png", "阅兵数码迷彩 · 无徽标", "Parade Digital Camo · No Emblem"),
        ("ZTZ100_105mm_BlackIron.png", "黑铁涂装 · 红星徽标", "Black Iron · Red Star Emblem"),
        ("ZTZ100_105mm_GreenCamo.png", "森林数码迷彩 · 红星徽标", "Forest Digital Camo · Red Star"),
        ("ZTZ100_105mm_ParadeCamo.png", "阅兵数码迷彩 · 红星徽标", "Parade Digital Camo · Red Star"),
    ]
    for idx, (fn, czh, cen) in enumerate(rc_variants):
        r, c = divmod(idx, 3)
        cx0 = bx0 + c * (col_w + 12)
        cy0 = by0 + r * (row_h + 12)
        im = load_rgba(f"Things/Item/Equipment/WeaponRanged/{fn}")
        place_stage_item(
            canvas, auditor, (cx0, cy0, cx0 + col_w, cy0 + row_h),
            im, caption_zh=czh, caption_en=cen, style="armory", pad_px=10,
        )

    rx0 = bx0 + mat_w + 16
    rx1 = bx1
    rw = rx1 - rx0
    d = ImageDraw.Draw(canvas)
    draw_text_audited(
        d, auditor, (rx0 + 2, by0), "炮盾红星徽标细节特写 (Emblem Anchor 304,506)",
        bold=True, size=13, max_width=rw, fill=PAL["text_secondary"],
    )
    zw = (rw - 2 * 8) // 3
    for ci, (fn, lbl) in enumerate([
        ("ZTZ100_105mm_BlackIron.png", "黑铁+红星"),
        ("ZTZ100_105mm_GreenCamo.png", "森林+红星"),
        ("ZTZ100_105mm_ParadeCamo.png", "阅兵+红星"),
    ]):
        im_full = load_rgba(f"Things/Item/Equipment/WeaponRanged/{fn}")
        crop = im_full.crop((220, 444, 396, 568))
        zx0 = rx0 + ci * (zw + 8)
        place_stage_item(
            canvas, auditor, (zx0, by0 + 22, zx0 + zw, by0 + 138),
            crop, caption_zh=lbl, style="armory", trim_alpha=False, pad_px=4,
        )

    draw_text_audited(
        d, auditor, (rx0 + 2, by0 + 148), "专属弹种 / 涂装 / 徽标 Gizmo 图标 (7 枚)",
        bold=True, size=13, max_width=rw, fill=PAL["text_secondary"],
    )
    rc_icons = [
        ("UI/Icons/RedGun_Ammo_HEAT.png", "破甲弹"),
        ("UI/Icons/RedGun_Ammo_HE.png", "高爆弹"),
        ("UI/Icons/RedGun_Style_BlackIron.png", "黑铁"),
        ("UI/Icons/RedGun_Style_GreenCamo.png", "森林迷彩"),
        ("UI/Icons/RedGun_Style_ParadeCamo.png", "阅兵迷彩"),
        ("UI/Icons/RedGun_Emblem_None.png", "无徽标"),
        ("UI/Icons/RedGun_Emblem_RedStar.png", "红星徽标"),
    ]
    iw4 = (rw - 3 * 8) // 4
    for gi, (ip, glbl) in enumerate(rc_icons):
        gr = 0 if gi < 4 else 1
        gc_idx = gi if gi < 4 else (gi - 4)
        gx0 = rx0 + gc_idx * (iw4 + 8)
        gy0 = by0 + 170 + gr * 96
        place_gizmo_chip(canvas, auditor, (gx0, gy0, gx0 + iw4, gy0 + 88), ip, glbl)

    y += 436 + GAP

    # 1B. 14.5mm Ultralight CIWS
    ciws = catalog.things["AyameICCT_Gun_UltralightCIWS"]
    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (MARGIN, y, BOARD_W - MARGIN, y + 292),
        f"{ciws.zh_label}  (单管中型机械体车顶近防炮 · 4 套联动涂装)",
        f"{ciws.en_label} · {ciws.def_name} · 360° Top-Down Roof Turret (Center Pivot 256,256)",
        pills=[
            (f"drawSize {ciws.draw_size[0]:.2f}", PAL["accent_red"]),
            ("14.5mm KPV · 400 RPM", PAL["accent_amber"]),
            ("钨芯穿甲 32 / 可编程近炸 20", PAL["accent_cyan"]),
            ("扬子龟专属搭载", PAL["accent_jade"]),
        ],
        accent=PAL["accent_red"],
    )
    ciws_area_w = 1520
    cw4 = (ciws_area_w - 3 * 12) // 4
    for idx, (pk, czh, cen) in enumerate([
        ("BlackIron", "黑铁涂装", "Black Iron"),
        ("GreenCamo", "军绿迷彩", "Green Camo"),
        ("DesertCamo", "沙漠迷彩", "Desert Camo"),
        ("RedWhiteMecha", "红白机甲", "Red-White Mecha"),
    ]):
        cx0 = bx0 + idx * (cw4 + 12)
        im = load_rgba(f"Things/Item/Equipment/WeaponRanged/UltralightCIWS145_{pk}.png")
        place_stage_item(
            canvas, auditor, (cx0, by0, cx0 + cw4, by1),
            im, caption_zh=czh, caption_en=cen, style="armory",
            trim_alpha=True, pad_px=14,
        )

    irx0 = bx0 + ciws_area_w + 16
    irw = bx1 - irx0
    draw_text_audited(
        d, auditor, (irx0 + 2, by0 + 4), "双弹种实时切换图标",
        bold=True, size=13, max_width=irw, fill=PAL["text_secondary"],
    )
    iw2 = (irw - 10) // 2
    place_gizmo_chip(
        canvas, auditor, (irx0, by0 + 34, irx0 + iw2, by0 + 166),
        "UI/Icons/CIWS145_Ammo_AP.png", "钨芯穿甲弹",
    )
    place_gizmo_chip(
        canvas, auditor, (irx0 + iw2 + 10, by0 + 34, irx0 + iw2 * 2 + 10, by0 + 166),
        "UI/Icons/CIWS145_Ammo_Prox.png", "近炸弹 (3×3)",
    )
    draw_text_audited(
        d, auditor, (irx0 + irw // 2, by0 + 182), "旋转轴心锁死画布正中",
        bold=False, size=12, max_width=irw, fill=PAL["text_muted"], align="center",
    )
    draw_text_audited(
        d, auditor, (irx0 + irw // 2, by0 + 200), "枪口正交朝右 (+X)",
        bold=False, size=12, max_width=irw, fill=PAL["text_muted"], align="center",
    )
    y += 292 + GAP

    # --- SECTION 2: Precision Snipers & Battle Rifles ---
    y = draw_section_banner(
        canvas, auditor, y,
        "精确狙击与信息化战斗步枪",
        "PRECISION SNIPER SYSTEMS & NETWORKED INFANTRY BATTLE RIFLES",
        accent=PAL["accent_cyan"],
    )

    half_w = (CONTENT_W - GAP) // 2
    cslr4 = catalog.things["AyameICCT_CSLR4_SniperRifle"]
    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (MARGIN, y, MARGIN + half_w, y + 266),
        cslr4.zh_label,
        f"{cslr4.en_label} · {cslr4.def_name}",
        pills=[
            (f"drawSize {cslr4.draw_size[0]:.2f}", PAL["accent_cyan"]),
            ("R37 侦察 / R52 精确", PAL["accent_amber"]),
            ("信息化火控", PAL["accent_jade"]),
        ],
        accent=PAL["accent_cyan"],
    )
    place_stage_item(
        canvas, auditor, (bx0, by0, bx0 + 640, by1),
        load_rgba("Things/Item/Equipment/WeaponRanged/CSLR4.png"),
        caption_zh="CS/LR4 特种聚合物侦察/狙击步枪 (512×512)",
        caption_en="Scout 0.7s (Range 37) / Precision 3.75s (Range 52)",
        style="armory", pad_px=14,
    )
    gx0 = bx0 + 654
    gw = (bx1 - gx0 - 8) // 2
    draw_text_audited(
        d, auditor, (gx0 + (bx1 - gx0) // 2, by0 + 4), "双射击模态 Gizmo",
        bold=True, size=13, max_width=bx1 - gx0, fill=PAL["text_secondary"], align="center",
    )
    place_gizmo_chip(
        canvas, auditor, (gx0, by0 + 32, gx0 + gw, by1 - 12),
        "UI/Icons/CSLR4_Mode_Scout.png", "侦察射击",
    )
    place_gizmo_chip(
        canvas, auditor, (gx0 + gw + 8, by0 + 32, gx0 + gw * 2 + 8, by1 - 12),
        "UI/Icons/CSLR4_Mode_Precision.png", "精确射击",
    )

    lx = catalog.things["AyameICCT_LingxingBR"]
    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (MARGIN + half_w + GAP, y, BOARD_W - MARGIN, y + 266),
        lx.zh_label,
        f"{lx.en_label} · {lx.def_name}",
        pills=[
            (f"drawSize {lx.draw_size[0]:.2f}", PAL["accent_cyan"]),
            ("5.8mm 机枪重弹 · R33", PAL["accent_amber"]),
            ("+2 空腔次要伤害", PAL["accent_red"]),
        ],
        accent=PAL["accent_cyan"],
    )
    place_stage_item(
        canvas, auditor, (bx0, by0, bx0 + 706, by1),
        load_rgba("Things/Item/Equipment/WeaponRanged/LingxingBR.png"),
        caption_zh="凌星无托短管战斗步枪 (512×512 · 信息化火控 + 精益求精)",
        caption_en="Short-Barrel Bullpup Battle Rifle · 0.45s Aim / 0.32s Cooldown",
        style="armory", pad_px=14,
    )
    gx0 = bx0 + 720
    draw_text_audited(
        d, auditor, (gx0 + (bx1 - gx0) // 2, by0 + 4), "快慢机图标",
        bold=True, size=13, max_width=bx1 - gx0, fill=PAL["text_secondary"], align="center",
    )
    place_gizmo_chip(
        canvas, auditor, (gx0 + 14, by0 + 32, bx1 - 14, by1 - 12),
        "UI/Icons/LingxingBR_Mode_Semi.png", "锁定半自动",
    )
    y += 266 + GAP

    lr49 = catalog.things["AyameICCT_CSLR49_SniperRifle"]
    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (MARGIN, y, BOARD_W - MARGIN, y + 412),
        f"{lr49.zh_label}  (2 种瞄准镜 × 3 套战术涂装 = 6 正式形态)",
        f"{lr49.en_label} · {lr49.def_name} · 9×39mm Subsonic Heavy Round",
        pills=[
            (f"drawSize {lr49.draw_size[0]:.2f}", PAL["accent_cyan"]),
            ("伤害 27 · 抑止 4.0", PAL["accent_red"]),
            ("狩猎隐蔽 +75% · 信息化火控", PAL["accent_jade"]),
        ],
        accent=PAL["accent_cyan"],
    )
    cw3 = (bx1 - bx0 - 2 * 12) // 3
    rh2 = (by1 - by0 - 12) // 2
    for idx, var in enumerate(lr49.variants):
        r, c = divmod(idx, 3)
        cx0 = bx0 + c * (cw3 + 12)
        cy0 = by0 + r * (rh2 + 12)
        place_stage_item(
            canvas, auditor, (cx0, cy0, cx0 + cw3, cy0 + rh2),
            load_rgba(var.png_path),
            caption_zh=var.zh_label,
            caption_en=var.en_label,
            style="armory", pad_px=10,
        )
    y += 412 + GAP

    # --- SECTION 3: SMGs & PDWs ---
    y = draw_section_banner(
        canvas, auditor, y,
        "冲锋枪与个人防卫武器",
        "HIGH-CAPACITY SUBMACHINE GUNS & PERSONAL DEFENSE WEAPONS",
        accent=PAL["accent_amber"],
    )

    bol = catalog.things["AyameICCT_BolivarSMG"]
    vec = catalog.things["AyameICCT_VectorPDW"]
    bol_w = 1310
    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (MARGIN, y, MARGIN + bol_w, y + 272),
        f"{bol.zh_label}  (3 套涂装实时切换)",
        f"{bol.en_label} · {bol.def_name} · Top-Mounted 50-Round P90 Feed",
        pills=[
            (f"drawSize {bol.draw_size[0]:.2f}", PAL["accent_amber"]),
            ("660 RPM · 20连发压制", PAL["accent_red"]),
            ("空腔伤害 · 抑止翻倍", PAL["accent_jade"]),
        ],
        accent=PAL["accent_amber"],
    )
    bw3 = (bx1 - bx0 - 2 * 12) // 3
    for idx, var in enumerate(bol.variants):
        cx0 = bx0 + idx * (bw3 + 12)
        place_stage_item(
            canvas, auditor, (cx0, by0, cx0 + bw3, by1),
            load_rgba(var.png_path),
            caption_zh=var.zh_label,
            caption_en=var.en_label,
            style="armory", pad_px=12,
        )

    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (MARGIN + bol_w + GAP, y, BOARD_W - MARGIN, y + 272),
        vec.zh_label,
        f"{vec.en_label} · {vec.def_name}",
        pills=[
            (f"drawSize {vec.draw_size[0]:.2f}", PAL["accent_amber"]),
            ("Super V · 4连发", PAL["accent_red"]),
        ],
        accent=PAL["accent_amber"],
    )
    place_stage_item(
        canvas, auditor, (bx0, by0, bx1, by1),
        load_rgba(vec.png_files[0]),
        caption_zh="沙漠迷彩 (Desert Camo · 抑止翻倍至 4.0)",
        caption_en="VectorPDW_DesertCamo.png (512×512)",
        style="armory", pad_px=14,
    )
    y += 272 + GAP

    # --- SECTION 4: True In-Game drawSize Scale Calibration Bar ---
    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (MARGIN, y, BOARD_W - MARGIN, y + 280),
        "游戏内真实 drawSize 比例尺标尺对照 (按有效像素占比 × drawSize 严格同比例缩放)",
        "True In-Game World-Cell Scale Lineup (1.0 RimWorld Cell Grid Calibration)",
        pills=[("1 格 (Cell) = 统一世界标尺", PAL["accent_jade"])],
        accent=PAL["accent_jade"],
    )
    stage_w, stage_h = bx1 - bx0, by1 - by0
    stage_bg = build_stage_backdrop(stage_w, stage_h, style="armory")
    canvas.alpha_composite(stage_bg, (bx0, by0))

    scale_entries: List[Tuple[str, float, Image.Image]] = [
        ("105mm 红炮", rc.draw_size[0], load_rgba("Things/Item/Equipment/WeaponRanged/ZTZ100_105mm_ParadeCamo.png")),
    ]
    # Include representative MW 20mm Autocannon in scale comparison if installed!
    if "AyameICCT_MWSAC_Autocannon" in catalog.things:
        mw20 = catalog.things["AyameICCT_MWSAC_Autocannon"]
        scale_entries.append(("20mm 半自动机炮", mw20.draw_size[0], load_rgba(mw20.png_files[0])))
    scale_entries.extend([
        ("14.5mm 近防炮", ciws.draw_size[0], load_rgba("Things/Item/Equipment/WeaponRanged/UltralightCIWS145_BlackIron.png")),
        ("CS/LR4 狙击枪", cslr4.draw_size[0], load_rgba("Things/Item/Equipment/WeaponRanged/CSLR4.png")),
        ("短剑 PDW", vec.draw_size[0], load_rgba("Things/Item/Equipment/WeaponRanged/VectorPDW_DesertCamo.png")),
        ("CS/LR49 微声狙", lr49.draw_size[0], load_rgba("Things/Item/Equipment/WeaponRanged/CSLR49_LongScope_TacticalBlack.png")),
        ("玻利瓦尔冲锋枪", bol.draw_size[0], load_rgba("Things/Item/Equipment/WeaponRanged/BolivarSMG_WalnutBlued.png")),
        ("凌星战斗步枪", lx.draw_size[0], load_rgba("Things/Item/Equipment/WeaponRanged/LingxingBR.png")),
    ])

    raw_cell_widths = []
    cropped_list = []
    for lbl, ds_val, full_im in scale_entries:
        bb = full_im.getchannel("A").getbbox()
        eff_w_cells = ((bb[2] - bb[0]) / full_im.width) * ds_val
        eff_h_cells = ((bb[3] - bb[1]) / full_im.height) * ds_val
        raw_cell_widths.append(eff_w_cells)
        cropped_list.append((lbl, ds_val, full_im.crop(bb), eff_w_cells, eff_h_cells))

    total_cells = sum(max(1.02, w_c) for w_c in raw_cell_widths)
    avail_line_w = stage_w - 40 - (len(cropped_list) - 1) * 16
    max_hc = max(x[4] for x in cropped_list)
    px_per_cell = min(155.0, avail_line_w / max(1.0, total_cells), 104.0 / max(0.2, max_hc))

    d = ImageDraw.Draw(canvas)
    ruler_y = by0 + 18
    d.line([(bx0 + 20, ruler_y), (bx1 - 20, ruler_y)], fill=(215, 225, 238, 140), width=1)
    max_cells_mark = int((stage_w - 40) / px_per_cell)
    for c_i in range(max_cells_mark + 1):
        tx = bx0 + 20 + int(round(c_i * px_per_cell))
        d.line([(tx, ruler_y - 5), (tx, ruler_y + 5)], fill=(230, 178, 74, 210), width=2)
        if c_i <= 12:
            draw_text_audited(
                d, auditor, (tx + 4, ruler_y - 12), f"{c_i}格",
                bold=False, size=10, min_size=9, max_width=40, fill=(225, 232, 242, 200),
            )

    cur_x = bx0 + 20
    center_y = by0 + 92
    for lbl, ds_val, cr_im, wc, hc in cropped_list:
        slot_w = int(round(max(1.02, wc) * px_per_cell))
        iw = max(1, int(round(wc * px_per_cell)))
        ih = max(1, int(round(hc * px_per_cell)))
        im_s = cr_im.resize((iw, ih), Image.Resampling.LANCZOS)
        sx = cur_x + (slot_w - iw) // 2
        sy = center_y - ih // 2
        canvas.alpha_composite(im_s, (sx, sy))
        auditor.add((sx, sy, sx + iw, sy + ih), "sprite", f"scale:{lbl}")
        draw_text_audited(
            d, auditor, (cur_x + slot_w // 2, by1 - 44), lbl,
            bold=True, size=12, min_size=9, max_width=slot_w + 8,
            fill=PAL["text_primary"], align="center",
        )
        draw_text_audited(
            d, auditor, (cur_x + slot_w // 2, by1 - 24), f"drawSize {ds_val:g} ({wc:.2f}格)",
            bold=False, size=11, min_size=9, max_width=slot_w + 8,
            fill=PAL["accent_amber"], align="center",
        )
        cur_x += slot_w + 16

    y += 280 + 18
    extra_note = (
        f"机械战争（MW）重型反器材与机炮系列（共 {len(extra_weapons)} 把已实装）详见分册 04_MechWarfare_AMR_Arsenal.png。"
        if extra_weapons
        else "支持动态扩展——新实装枪械落盘后重跑脚本将自动生成扩展展板。"
    )
    draw_board_footer(canvas, auditor, y, f"注：{extra_note}")

    final_h = y + 42
    canvas = canvas.crop((0, 0, BOARD_W, final_h))
    auditor.height = final_h
    report = auditor.verify()

    out_path = SHOWCASE_DIR / "01_Arsenal_Weapons.png"
    canvas.convert("RGB").save(out_path, optimize=True)
    return out_path, report


# ---------------------------------------------------------------------------
# BOARD 04 (Dynamic): Mechanized Warfare Heavy AMR & Autocannon Family
# ---------------------------------------------------------------------------
def render_board_04_extra_weapons(catalog: RepoCatalog) -> Optional[Tuple[Path, Dict[str, object]]]:
    extra_weapons = collect_extra_weapons(catalog)
    if not extra_weapons:
        return None

    pair_rows = math.ceil(len(extra_weapons) / 2)
    est_h = 380 + pair_rows * 340 + 460
    auditor = LayoutAuditor("04_MechWarfare_AMR_Arsenal.png", BOARD_W, est_h)
    canvas = make_board_canvas(BOARD_W, est_h)

    total_variants = sum(max(1, len(w.variants)) for w in extra_weapons)
    mech_amr_dir = TEXTURES_DIR / "Things/Item/Equipment/WeaponRanged/MechAMR"
    mech_png_total = len(list(mech_amr_dir.glob("*.png"))) if mech_amr_dir.exists() else total_variants

    y = draw_board_header(
        canvas,
        auditor,
        "CODEX BOARD 04 // MECHANIZED WARFARE (MW) HEAVY AMR & AUTOCANNON FAMILY",
        "星际茶餐厅 · 机械战争（MW）重型反器材与半自动机炮图鉴",
        "12.7mm MWM / 14.5mm MWH / 20mm MWSAC · Handheld Bullpup & Mech-Mounted Integrated × 3 Liveries + Long-Recoil Barrel Layers",
        badges=[
            (f"{len(extra_weapons)} 已实装 MW 重武器 Def", PAL["accent_red"]),
            (f"{total_variants} 整枪涂装 + 长后坐分体图层 (共 {mech_png_total} PNG)", PAL["accent_amber"]),
            ("12.7mm → 14.5mm → 20mm 口径阶梯", PAL["accent_cyan"]),
        ],
    )

    y = draw_section_banner(
        canvas, auditor, y,
        "三口径 × 双构型（单兵无托 Bullpup / 机载集成 Mounted）× 三涂装矩阵",
        "3 CALIBERS (12.7×108 / 14.5×114 / 20×102) × 2 CONFIGURATIONS × 3 LIVERIES",
        accent=PAL["accent_red"],
    )

    half_w = (CONTENT_W - GAP) // 2
    for r_idx in range(pair_rows):
        row_items = extra_weapons[r_idx * 2 : r_idx * 2 + 2]
        max_v = max(max(1, len(it.variants)) for it in row_items)
        v_rows = math.ceil(max_v / 3)
        card_h = 84 + v_rows * 184
        for c_idx, ew in enumerate(row_items):
            is_mounted = "Mounted" in ew.def_name or "Integrated" in ew.tex_path
            cx_card = MARGIN + c_idx * (half_w + GAP) if len(row_items) == 2 else MARGIN
            cw_card = half_w if len(row_items) == 2 else CONTENT_W
            pills_ew = [(f"drawSize {ew.draw_size[0]:.2f}", PAL["accent_red"] if not is_mounted else PAL["accent_cyan"])]
            if ew.damage is not None:
                pills_ew.append((f"伤害 {ew.damage}", PAL["accent_amber"]))
            if ew.ap is not None:
                pills_ew.append((f"穿甲 {int(round(ew.ap * 100))}%", PAL["accent_amber"]))
            if ew.range_val is not None:
                pills_ew.append((f"射程 {ew.range_val:g}", PAL["accent_jade"]))

            bx0, by0, bx1, by1 = draw_card_shell(
                canvas,
                auditor,
                (cx_card, y, cx_card + cw_card, y + card_h),
                ew.zh_label,
                f"{ew.en_label} · {ew.def_name}",
                pills=pills_ew,
                accent=PAL["accent_red"] if not is_mounted else PAL["accent_cyan"],
            )
            vlist = ew.variants
            if vlist:
                cols = min(3, len(vlist))
                rows_c = math.ceil(len(vlist) / cols)
                vc_w = (bx1 - bx0 - (cols - 1) * 10) // cols
                vr_h = (by1 - by0 - (rows_c - 1) * 10) // rows_c
                for vi, var in enumerate(vlist):
                    vr, vc = divmod(vi, cols)
                    vx0 = bx0 + vc * (vc_w + 10)
                    vy0 = by0 + vr * (vr_h + 10)
                    place_stage_item(
                        canvas, auditor, (vx0, vy0, vx0 + vc_w, vy0 + vr_h),
                        load_rgba(var.png_path),
                        caption_zh=var.zh_label,
                        caption_en=var.en_label,
                        style="armory", pad_px=8,
                    )
            else:
                place_stage_item(
                    canvas, auditor, (bx0, by0, bx1, by1),
                    load_rgba(ew.png_files[0]),
                    caption_zh=ew.zh_label,
                    caption_en=ew.en_label,
                    style="armory", pad_px=10,
                )
        y += card_h + GAP

    # --- Bottom Dual Feature: (Left) Long-Recoil Split Layer Mechanism + (Right) Caliber Ladder Scale ---
    sample_thing = extra_weapons[-1]
    sample_png = sample_thing.png_files[0]
    r_frac = sample_thing.recoil_fraction if sample_thing.recoil_fraction is not None else 0.1171875
    recoil_comp = composite_long_recoil_demo(sample_png, recoil_frac=r_frac)
    stem_sample = sample_png.with_suffix("")
    chassis_p = Path(f"{stem_sample}_Chassis.png")
    barrel_p = Path(f"{stem_sample}_Barrel.png")

    feat_h = 336
    if recoil_comp is not None and chassis_p.exists() and barrel_p.exists():
        recoil_px = int(round(load_rgba(chassis_p).width * r_frac))
        bx0, by0, bx1, by1 = draw_card_shell(
            canvas,
            auditor,
            (MARGIN, y, MARGIN + half_w, y + feat_h),
            "枪管长后坐动画双图层机制拆解 (CompProperties_LongRecoilBarrel)",
            f"Split-Layer Reciprocating Barrel Animation ({sample_png.stem})",
            pills=[(f"击发后坐 {r_frac*100:.2f}% (-{recoil_px}px)", PAL["accent_amber"])],
            accent=PAL["accent_amber"],
        )
        sw3 = (bx1 - bx0 - 2 * 10) // 3
        place_stage_item(
            canvas, auditor, (bx0, by0, bx0 + sw3, by1),
            load_rgba(chassis_p),
            caption_zh="独立机匣与护木层", caption_en="*_Chassis.png",
            style="armory", pad_px=10,
        )
        place_stage_item(
            canvas, auditor, (bx0 + sw3 + 10, by0, bx0 + 2 * sw3 + 10, by1),
            load_rgba(barrel_p),
            caption_zh="独立浮动枪管与制退器层", caption_en="*_Barrel.png",
            style="armory", pad_px=10,
        )
        place_stage_item(
            canvas, auditor, (bx0 + 2 * (sw3 + 10), by0, bx1, by1),
            recoil_comp,
            caption_zh="击发满后坐态合成预览", caption_en=f"Barrel Retracted (-{recoil_px}px)",
            style="armory", pad_px=10,
        )

        # Right card: 12.7mm < 14.5mm < 20mm True drawSize Caliber Ladder
        bx0, by0, bx1, by1 = draw_card_shell(
            canvas,
            auditor,
            (MARGIN + half_w + GAP, y, BOARD_W - MARGIN, y + feat_h),
            "MW 三口径真实 drawSize 阶梯比例对照 (12.7mm < 14.5mm < 20mm)",
            "True In-Game Caliber Escalation Scale (1.75 vs 1.90 vs 2.10 Cells)",
            pills=[("严格同标尺世界尺寸", PAL["accent_jade"])],
            accent=PAL["accent_jade"],
        )
        st_w, st_h = bx1 - bx0, by1 - by0
        canvas.alpha_composite(build_stage_backdrop(st_w, st_h, style="armory"), (bx0, by0))
        d = ImageDraw.Draw(canvas)
        reps: List[InstalledThing] = []
        seen_ds = set()
        for ew in extra_weapons:
            if "Mounted" not in ew.def_name and ew.draw_size[0] not in seen_ds:
                reps.append(ew)
                seen_ds.add(ew.draw_size[0])
        if not reps:
            reps = extra_weapons[:3]

        row_step = (st_h - 16) // max(1, len(reps))
        max_rep_hc = max(
            (
                (
                    load_rgba(r.png_files[0]).getchannel("A").getbbox()[3]
                    - load_rgba(r.png_files[0]).getchannel("A").getbbox()[1]
                )
                / load_rgba(r.png_files[0]).height
            )
            * r.draw_size[0]
            for r in reps
        )
        ppu_mw = min(215.0, (row_step - 16) / max(0.2, max_rep_hc))
        for ri, rep in enumerate(reps):
            im_r = load_rgba(rep.png_files[0])
            bb = im_r.getchannel("A").getbbox()
            cr = im_r.crop(bb)
            wc = ((bb[2] - bb[0]) / im_r.width) * rep.draw_size[0]
            hc = ((bb[3] - bb[1]) / im_r.height) * rep.draw_size[0]
            iw = max(1, int(round(wc * ppu_mw)))
            ih = max(1, int(round(hc * ppu_mw)))
            im_s = cr.resize((iw, ih), Image.Resampling.LANCZOS)
            ry_c = by0 + 8 + ri * row_step + row_step // 2
            sx = bx0 + 24
            sy = ry_c - ih // 2
            canvas.alpha_composite(im_s, (sx, sy))
            auditor.add((sx, sy, sx + iw, sy + ih), "sprite", f"ladder:{rep.def_name}")
            draw_text_audited(
                d, auditor, (bx1 - 18, ry_c - 10),
                f"{rep.zh_label} · drawSize {rep.draw_size[0]:.2f} ({wc:.2f}格)",
                bold=True, size=13, min_size=10, max_width=st_w - iw - 48,
                fill=PAL["text_primary"], align="right",
            )
        y += feat_h + 18

    draw_board_footer(
        canvas,
        auditor,
        y,
        "注：本分册由 generate_installed_art_showcase.py 自动从 Defs/ThingDefs/ 与 Textures/ 解析生成；所有口径与构型均已实装落盘。",
    )
    final_h = y + 42
    canvas = canvas.crop((0, 0, BOARD_W, final_h))
    auditor.height = final_h
    report = auditor.verify()

    out_path = SHOWCASE_DIR / "04_MechWarfare_AMR_Arsenal.png"
    canvas.convert("RGB").save(out_path, optimize=True)
    return out_path, report


# ---------------------------------------------------------------------------
# BOARD 02: Tactical Command Mesh Mechanoids & Gear
# ---------------------------------------------------------------------------
def render_board_02_mechs(catalog: RepoCatalog) -> Tuple[Path, Dict[str, object]]:
    total_h = 1860
    auditor = LayoutAuditor("02_Tactical_Mechs_and_Gear.png", BOARD_W, total_h)
    canvas = make_board_canvas(BOARD_W, total_h)

    y = draw_board_header(
        canvas,
        auditor,
        "CODEX BOARD 02 // TACTICAL COMMAND MESH & GEAR",
        "星际茶餐厅 · 战术指挥网机械族与单兵装备图鉴",
        "Yangtze Turtle (4 Liveries × Dual Stances + Mounted 14.5mm CIWS), Cosmoneer Apparel Composites, Modular Robodog & Tactical Gear",
        badges=[
            ("3 类玩家可控战术机械体", PAL["accent_red"]),
            ("24 张扬子龟双姿态车体 + 挂炮合成", PAL["accent_amber"]),
            ("宇宙员人类标准 UV 穿戴支持", PAL["accent_cyan"]),
        ],
    )

    # --- SECTION 1: Yangtze Turtle (4 Liveries x Mounted + Stationary/Moving Dual Stances) ---
    y = draw_section_banner(
        canvas, auditor, y,
        "扬子龟超轻型坦克 · 四涂装车顶挂炮合成与驻定/行进双姿态",
        "YANGTZE TURTLE (AyameICCT_Mech_IndustrialPikeman) · 4 LIVERIES × TURRET SOCKET COMPOSITE & DUAL STANCES",
        accent=PAL["accent_red"],
    )

    pike = catalog.things["AyameICCT_Mech_IndustrialPikeman"]
    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (MARGIN, y, BOARD_W - MARGIN, y + 668),
        f"{pike.zh_label} + 14.5mm 超轻型近防系统实装合成",
        f"{pike.en_label} · Hull drawSize 2.25 + Roof CIWS drawSize 2.05 (PikemanHullWorker.Socket Exact Composite)",
        pills=[
            ("2 带宽 · 中型机械体", PAL["accent_cyan"]),
            ("利器护甲 122% · 钝器 64%", PAL["accent_amber"]),
            ("4 涂装 × 3 朝向 × 驻定/行进 = 24 车体贴图", PAL["accent_red"]),
        ],
        accent=PAL["accent_red"],
    )

    paints = [
        ("BlackIron", "黑铁涂装", "Black Iron", PAL["accent_cyan"]),
        ("GreenCamo", "军绿迷彩", "Green Camo", PAL["accent_jade"]),
        ("DesertCamo", "沙漠迷彩", "Desert Camo", PAL["accent_amber"]),
        ("RedWhiteMecha", "红白机甲", "Red-White Mecha", PAL["accent_red"]),
    ]
    col_w = (bx1 - bx0 - 3 * 14) // 4
    d = ImageDraw.Draw(canvas)
    for idx, (pk, pzh, pen, paccent) in enumerate(paints):
        cx0 = bx0 + idx * (col_w + 14)
        cx1 = cx0 + col_w
        # Sub-column title strip
        d.rounded_rectangle((cx0, by0, cx1, by0 + 32), radius=5, fill=(38, 47, 60, 255), outline=PAL["card_border"], width=1)
        d.rounded_rectangle((cx0 + 4, by0 + 6, cx0 + 8, by0 + 26), radius=2, fill=paccent)
        draw_text_audited(
            d, auditor, (cx0 + 16, by0 + 6), f"{pzh}  ({pen})",
            bold=True, size=14, max_width=col_w - 24, fill=PAL["text_primary"],
        )

        # Hero East Mounted Composite (turret traversed slightly +18 deg to showcase 360 rotation)
        hero_y0 = by0 + 40
        hero_h = 224
        place_stage_item(
            canvas, auditor, (cx0, hero_y0, cx1, hero_y0 + hero_h),
            composite_pikeman(pk, "east", moving=False, turret_angle_deg=72.0, with_turret=True),
            caption_zh="东向挂炮实装合成 (炮塔索敌偏转 +18°)",
            caption_en=f"{pk}_east + UltralightCIWS145_{pk}",
            style="armory", pad_px=10, contact_shadow=True,
        )

        # Middle pair: Mounted South & Mounted North
        mid_y0 = hero_y0 + hero_h + 10
        mid_h = 166
        sub_w = (col_w - 8) // 2
        place_stage_item(
            canvas, auditor, (cx0, mid_y0, cx0 + sub_w, mid_y0 + mid_h),
            composite_pikeman(pk, "south", moving=False, with_turret=True),
            caption_zh="南向挂炮 (正面)",
            style="armory", pad_px=8, contact_shadow=True,
        )
        place_stage_item(
            canvas, auditor, (cx0 + sub_w + 8, mid_y0, cx1, mid_y0 + mid_h),
            composite_pikeman(pk, "north", moving=False, with_turret=True),
            caption_zh="北向挂炮 (背面)",
            style="armory", pad_px=8, contact_shadow=True,
        )

        # Bottom pair: Bare Hull Stationary vs Moving Dual Stances (highlighting articulated tracked legs!)
        bot_y0 = mid_y0 + mid_h + 10
        bot_h = by1 - bot_y0
        place_stage_item(
            canvas, auditor, (cx0, bot_y0, cx0 + sub_w, bot_y0 + bot_h),
            composite_pikeman(pk, "east", moving=False, with_turret=False),
            caption_zh="裸车 · 驻定姿态",
            style="armory", pad_px=8,
        )
        place_stage_item(
            canvas, auditor, (cx0 + sub_w + 8, bot_y0, cx1, bot_y0 + bot_h),
            composite_pikeman(pk, "east", moving=True, with_turret=False),
            caption_zh="裸车 · 行进姿态",
            style="armory", pad_px=8,
        )

    y += 668 + GAP

    # --- SECTION 2: Cosmoneer Humanoid Combat Mech (Bare vs Geared Composites) ---
    y = draw_section_banner(
        canvas, auditor, y,
        "宇宙员人形作战机械体 · 裸机与战术护具穿戴合成",
        "COSMONEER (AyameICCT_Mech_HumanoidSoldier) · BARE FRAME VS. FULL TACTICAL APPAREL COMPOSITE",
        accent=PAL["accent_cyan"],
    )

    sol = catalog.things["AyameICCT_Mech_HumanoidSoldier"]
    half_w = (CONTENT_W - GAP) // 2

    # Left: Bare Cosmoneer (Icon_Bare + 3-view + Raw Head/Body layers)
    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (MARGIN, y, MARGIN + half_w, y + 344),
        f"{sol.zh_label} · 裸机三向与部件图层",
        f"{sol.en_label} Bare Frame · drawSize 1.5 · 3 Bandwidth · Human Weapon & Apparel Capable",
        pills=[("裸机三向 + 分层节点", PAL["accent_cyan"])],
        accent=PAL["accent_cyan"],
    )
    sw4 = (bx1 - bx0 - 3 * 10) // 4
    place_stage_item(
        canvas, auditor, (bx0, by0, bx0 + sw4, by1),
        composite_cosmoneer("south", geared=False),
        caption_zh="正面 (South)", caption_en="Body + Head (-116px)",
        style="armory", pad_px=12, contact_shadow=True,
    )
    place_stage_item(
        canvas, auditor, (bx0 + (sw4 + 10), by0, bx0 + (sw4 + 10) + sw4, by1),
        composite_cosmoneer("east", geared=False),
        caption_zh="侧面 (East)", caption_en="Body_east + Head_east",
        style="armory", pad_px=12, contact_shadow=True,
    )
    place_stage_item(
        canvas, auditor, (bx0 + 2 * (sw4 + 10), by0, bx0 + 2 * (sw4 + 10) + sw4, by1),
        composite_cosmoneer("north", geared=False),
        caption_zh="背面 (North)", caption_en="Body_north + Head_north",
        style="armory", pad_px=12, contact_shadow=True,
    )
    # 4th slot split vertically: Head_south & Body_south raw separate node textures
    sx3 = bx0 + 3 * (sw4 + 10)
    sh_half = (by1 - by0 - 10) // 2
    place_stage_item(
        canvas, auditor, (sx3, by0, bx1, by0 + sh_half),
        load_rgba("Things/Pawn/Mech/HumanoidSoldier/Head_south.png"),
        caption_zh="独立头部图层 (Head)",
        style="armory", pad_px=8,
    )
    place_stage_item(
        canvas, auditor, (sx3, by0 + sh_half + 10, bx1, by1),
        load_rgba("Things/Pawn/Mech/HumanoidSoldier/Body_south.png"),
        caption_zh="独立躯干图层 (Body)",
        style="armory", pad_px=8,
    )

    # Right: Geared Cosmoneer (Icon_Full + South / East / North wearing Helmet + Comms Rig)
    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (MARGIN + half_w + GAP, y, BOARD_W - MARGIN, y + 344),
        f"{sol.zh_label} · 穿戴高切头盔与通信背心三向合成",
        "Full Tactical Loadout Composite (TacticalFastHelmet + TacticalCommsRig · North Layer 88)",
        pills=[("Icon_Full + 实装三向穿戴", PAL["accent_jade"])],
        accent=PAL["accent_jade"],
    )
    sw4 = (bx1 - bx0 - 3 * 10) // 4
    place_stage_item(
        canvas, auditor, (bx0, by0, bx0 + sw4, by1),
        load_rgba("Things/Pawn/Mech/HumanoidSoldier/Icon_Full.png"),
        caption_zh="官方全装肖像", caption_en="Icon_Full.png",
        style="armory", pad_px=12, contact_shadow=True,
    )
    place_stage_item(
        canvas, auditor, (bx0 + (sw4 + 10), by0, bx0 + (sw4 + 10) + sw4, by1),
        composite_cosmoneer("south", geared=True),
        caption_zh="全装正面 (South)", caption_en="头盔 + 短波通信插板背心",
        style="armory", pad_px=12, contact_shadow=True,
    )
    place_stage_item(
        canvas, auditor, (bx0 + 2 * (sw4 + 10), by0, bx0 + 2 * (sw4 + 10) + sw4, by1),
        composite_cosmoneer("east", geared=True),
        caption_zh="全装侧面 (East)", caption_en="眉沿辅助瞄具 + 侧电台包",
        style="armory", pad_px=12, contact_shadow=True,
    )
    place_stage_item(
        canvas, auditor, (bx0 + 3 * (sw4 + 10), by0, bx1, by1),
        composite_cosmoneer("north", geared=True),
        caption_zh="全装背面 (North)", caption_en="背负式短波电台与鞭状天线",
        style="armory", pad_px=12, contact_shadow=True,
    )
    y += 344 + GAP

    # --- SECTION 3: Modular Robodog, Tactical Apparel & Mesh UI Icons ---
    y = draw_section_banner(
        canvas, auditor, y,
        "模块化机器犬、战术单兵护具与指挥网指令图标",
        "MODULAR ROBODOG, TACTICAL APPAREL ASSETS & COMMAND MESH WORKMODE ICONS",
        accent=PAL["accent_amber"],
    )

    dog = catalog.things["AyameICCT_Mech_RoboDog"]
    helm = catalog.things["AyameICCT_Apparel_TacticalFastHelmet"]
    rig = catalog.things["AyameICCT_Apparel_TacticalCommsRig"]

    w_dog = 560
    w_app = 856
    w_ico = CONTENT_W - w_dog - w_app - 2 * GAP
    sec3_h = 372

    # 3A. Modular Robodog 3-view
    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (MARGIN, y, MARGIN + w_dog, y + sec3_h),
        dog.zh_label,
        f"{dog.en_label} · drawSize 1.25 · 1 BW · 120kg",
        pills=[("三向视图", PAL["accent_amber"])],
        accent=PAL["accent_amber"],
    )
    dw3 = (bx1 - bx0 - 2 * 10) // 3
    for di, (dfacing, dzh, den) in enumerate([
        ("south", "正面 (South)", "RoboDog_south"),
        ("east", "侧面 (East)", "RoboDog_east"),
        ("north", "背面 (North)", "RoboDog_north"),
    ]):
        dx0 = bx0 + di * (dw3 + 10)
        place_stage_item(
            canvas, auditor, (dx0, by0, dx0 + dw3, by1),
            load_rgba(f"Things/Pawn/Mech/RoboDog/RoboDog_{dfacing}.png"),
            caption_zh=dzh, caption_en=den,
            style="armory", pad_px=10, contact_shadow=True,
        )

    # 3B. Tactical Apparel (Helmet + Comms Rig standalone icons & worn 3-views)
    ax0_card = MARGIN + w_dog + GAP
    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (ax0_card, y, ax0_card + w_app, y + sec3_h),
        f"{helm.zh_label} & {rig.zh_label}",
        "Standalone Item Icons & Worn 3-View Sprites (Supports Male/Female/Thin/Hulk/Fat)",
        pills=[
            ("头盔: 瞄准延迟 -8%", PAL["accent_cyan"]),
            ("背心: 机械带宽 +4", PAL["accent_jade"]),
        ],
        accent=PAL["accent_cyan"],
    )
    rh_app = (by1 - by0 - 10) // 2
    cw_app = (bx1 - bx0 - 3 * 10) // 4
    app_rows = [
        (
            [
                ("Things/Item/Equipment/Apparel/TacticalFastHelmet/Helmet.png", "战术高切头盔 (物品图标)"),
                ("Things/Item/Equipment/Apparel/TacticalFastHelmet/Helmet_south.png", "头盔穿戴 · 正面"),
                ("Things/Item/Equipment/Apparel/TacticalFastHelmet/Helmet_east.png", "头盔穿戴 · 侧面"),
                ("Things/Item/Equipment/Apparel/TacticalFastHelmet/Helmet_north.png", "头盔穿戴 · 背面"),
            ]
        ),
        (
            [
                ("Things/Item/Equipment/Apparel/TacticalCommsRig/Rig.png", "战术通信背心 (物品图标)"),
                ("Things/Item/Equipment/Apparel/TacticalCommsRig/Rig_south.png", "背心穿戴 · 正面"),
                ("Things/Item/Equipment/Apparel/TacticalCommsRig/Rig_east.png", "背心穿戴 · 侧面"),
                ("Things/Item/Equipment/Apparel/TacticalCommsRig/Rig_north.png", "背心穿戴 · 背面"),
            ]
        ),
    ]
    for r_i, row_items in enumerate(app_rows):
        ry0 = by0 + r_i * (rh_app + 10)
        for c_i, (rel_p, clbl) in enumerate(row_items):
            cx0 = bx0 + c_i * (cw_app + 10)
            place_stage_item(
                canvas, auditor, (cx0, ry0, cx0 + cw_app, ry0 + rh_app),
                load_rgba(rel_p),
                caption_zh=clbl,
                style="armory", pad_px=8,
            )

    # 3C. Tactical Mesh WorkMode & Command Icons (2x2)
    ix0_card = ax0_card + w_app + GAP
    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (ix0_card, y, BOARD_W - MARGIN, y + sec3_h),
        "战术指挥网指令图标",
        "WorkMode & Command Icons (64×64)",
        pills=[],
        accent=PAL["accent_jade"],
    )
    iw2 = (bx1 - bx0 - 10) // 2
    ih2 = (by1 - by0 - 10) // 2
    mesh_icons = [
        ("UI/Icons/WorkMode/Overwatch.png", "阵地驻防 (Overwatch)"),
        ("UI/Icons/WorkMode/Assault.png", "猎杀清剿 (Assault)"),
        ("UI/Icons/WorkMode/SetAnchor.png", "设置驻防锚点 (Anchor)"),
        ("UI/Icons/WorkMode/TransferOverseer.png", "移交控制权 (Transfer)"),
    ]
    for mi, (mp, mlbl) in enumerate(mesh_icons):
        mr, mc = divmod(mi, 2)
        mx0 = bx0 + mc * (iw2 + 10)
        my0 = by0 + mr * (ih2 + 10)
        place_gizmo_chip(canvas, auditor, (mx0, my0, mx0 + iw2, my0 + ih2), mp, mlbl)

    y += sec3_h + 18
    draw_board_footer(
        canvas,
        auditor,
        y,
        "注：扬子龟挂炮与宇宙员穿戴均严格遵循游戏内 PikemanHullWorker.Socket 及 AyameICCT_SoldierTree 渲染层级与坐标偏移实时合成。",
    )
    final_h = y + 42
    canvas = canvas.crop((0, 0, BOARD_W, final_h))
    auditor.height = final_h
    report = auditor.verify()

    out_path = SHOWCASE_DIR / "02_Tactical_Mechs_and_Gear.png"
    canvas.convert("RGB").save(out_path, optimize=True)
    return out_path, report


# ---------------------------------------------------------------------------
# BOARD 03: Industrial Buildings, Holographic Signboards, Food & Items
# ---------------------------------------------------------------------------
def render_board_03_buildings_items(catalog: RepoCatalog) -> Tuple[Path, Dict[str, object]]:
    total_h = 2400
    auditor = LayoutAuditor("03_Buildings_Food_and_Items.png", BOARD_W, total_h)
    canvas = make_board_canvas(BOARD_W, total_h)

    y = draw_board_header(
        canvas,
        auditor,
        "CODEX BOARD 03 // BUILDINGS, HOLO-SIGNS, CANTONESE FOOD & RESOURCES",
        "星际茶餐厅 · 工业建筑、全息招牌与茶餐厅特色物资图鉴",
        "Tactical Assembly Bench, Anti-Flare Band Nodes, New Energy Charger, Holographic Franchise Signboards, Rice Noodle Rolls & Food-Grade Plastics",
        badges=[
            ("6 座战术网工业与全息加盟建筑", PAL["accent_jade"]),
            ("2 款广式肠粉 (7 档堆叠贴图)", PAL["accent_amber"]),
            ("16 张双风格企业标准塑料 + 重构密钥", PAL["accent_cyan"]),
        ],
    )

    # --- SECTION 1: Tactical Mesh Industrial Buildings ---
    y = draw_section_banner(
        canvas, auditor, y,
        "战术指挥网工业设施",
        "TACTICAL COMMAND BENCH + ANTI-FLARE TACTICAL BAND NODES (1×1 & WALL) + NEW ENERGY CHARGING POST",
        accent=PAL["accent_cyan"],
    )

    bench = catalog.things["AyameICCT_TacticalCommandBench"]
    chg = catalog.things["AyameICCT_NewEnergyCharger"]
    bnode = catalog.things["AyameICCT_TacticalBandNode"]
    wbnode = catalog.things["AyameICCT_WallTacticalBandNode"]
    w_bench = 1280
    w_chg = CONTENT_W - w_bench - GAP
    b_h = 310

    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (MARGIN, y, MARGIN + w_bench, y + b_h),
        bench.zh_label,
        f"{bench.en_label} · 3×2 Cells · drawSize (4.4, 4.4)",
        pills=[
            ("+12 带宽 / +2 控制组", PAL["accent_cyan"]),
            ("6 格内联网修机", PAL["accent_jade"]),
            ("四向独立贴图 + UI 图标", PAL["accent_amber"]),
        ],
        accent=PAL["accent_cyan"],
    )
    bw5 = (bx1 - bx0 - 4 * 10) // 5
    bench_views = [
        ("Things/Building/TacticalCommandBench/TacticalCommandBench_south.png", "正视 (South)", "512×512"),
        ("Things/Building/TacticalCommandBench/TacticalCommandBench_east.png", "东向 (East)", "512×512"),
        ("Things/Building/TacticalCommandBench/TacticalCommandBench_north.png", "背视 (North)", "512×512"),
        ("Things/Building/TacticalCommandBench/TacticalCommandBench_west.png", "西向 (West)", "512×512"),
        ("Things/Building/TacticalCommandBench/TacticalCommandBench_MenuIcon.png", "建造菜单图标", "MenuIcon 256px"),
    ]
    for bi, (bp, bzh, ben) in enumerate(bench_views):
        cx0 = bx0 + bi * (bw5 + 10)
        place_stage_item(
            canvas, auditor, (cx0, by0, cx0 + bw5, by1),
            load_rgba(bp), caption_zh=bzh, caption_en=ben, style="armory", pad_px=10,
        )

    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (MARGIN + w_bench + GAP, y, BOARD_W - MARGIN, y + b_h),
        chg.zh_label,
        f"{chg.en_label} · 1×1 Cell · drawSize 1.9",
        pills=[("8 机同时快充 · 零废料", PAL["accent_jade"])],
        accent=PAL["accent_jade"],
    )
    cw_main = int((bx1 - bx0 - 10) * 0.58)
    place_stage_item(
        canvas, auditor, (bx0, by0, bx0 + cw_main, by1),
        load_rgba("Things/Building/NewEnergyCharger/NewEnergyCharger.png"),
        caption_zh="充电桩主贴图 (512×512)", caption_en="NewEnergyCharger.png",
        style="armory", pad_px=12,
    )
    place_stage_item(
        canvas, auditor, (bx0 + cw_main + 10, by0, bx1, by1),
        load_rgba("Things/Building/NewEnergyCharger/NewEnergyCharger_MenuIcon.png"),
        caption_zh="建造菜单图标", caption_en="MenuIcon (256×256)",
        style="armory", pad_px=12,
    )
    y += b_h + GAP

    # Row 1B: Wall-Mounted Tactical Band Node (4 views + icon, left) & Standing Tactical Band Node (right)
    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (MARGIN, y, MARGIN + w_bench, y + b_h),
        wbnode.zh_label,
        f"{wbnode.en_label} · Wall Attachment · drawSize (1.2, 1.2)",
        pills=[
            ("+2 战术网带宽", PAL["accent_cyan"]),
            ("1 天抗耀斑蓄电池", PAL["accent_amber"]),
            ("无总台独立控网", PAL["accent_jade"]),
        ],
        accent=PAL["accent_cyan"],
    )
    wb_views = [
        ("Things/Building/WallTacticalBandNode/WallTacticalBandNode_north.png", "挂北墙 (North)", "256×256"),
        ("Things/Building/WallTacticalBandNode/WallTacticalBandNode_south.png", "挂南墙 (South)", "256×256"),
        ("Things/Building/WallTacticalBandNode/WallTacticalBandNode_east.png", "挂东墙 (East)", "256×256"),
        ("Things/Building/WallTacticalBandNode/WallTacticalBandNode_west.png", "挂西墙 (West)", "256×256"),
        ("Things/Building/WallTacticalBandNode/WallTacticalBandNode_MenuIcon.png", "建造菜单图标", "MenuIcon 256px"),
    ]
    for bi, (bp, bzh, ben) in enumerate(wb_views):
        cx0 = bx0 + bi * (bw5 + 10)
        place_stage_item(
            canvas, auditor, (cx0, by0, cx0 + bw5, by1),
            load_rgba(bp), caption_zh=bzh, caption_en=ben, style="armory", pad_px=10,
        )

    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (MARGIN + w_bench + GAP, y, BOARD_W - MARGIN, y + b_h),
        bnode.zh_label,
        f"{bnode.en_label} · 1×1 Cell · drawSize 1.85",
        pills=[("+3 带宽 · 抗耀斑电池", PAL["accent_amber"])],
        accent=PAL["accent_amber"],
    )
    place_stage_item(
        canvas, auditor, (bx0, by0, bx0 + cw_main, by1),
        load_rgba("Things/Building/TacticalBandNode/TacticalBandNode.png"),
        caption_zh="频带基站主贴图 (512×512)", caption_en="TacticalBandNode.png",
        style="armory", pad_px=12,
    )
    place_stage_item(
        canvas, auditor, (bx0 + cw_main + 10, by0, bx1, by1),
        load_rgba("Things/Building/TacticalBandNode/TacticalBandNode_MenuIcon.png"),
        caption_zh="建造菜单图标", caption_en="MenuIcon (256×256)",
        style="armory", pad_px=12,
    )
    y += b_h + GAP

    # --- SECTION 2: Interstellar Cha Chaan Teng Holographic Signboards ---
    y = draw_section_banner(
        canvas, auditor, y,
        "星际茶餐厅全息加盟招牌（物理发射底座 + 全息光幕合成预览）",
        "HOLOGRAPHIC CHA CHAAN TENG FRANCHISE SIGNBOARDS (STANDING 2×1 & WALL-MOUNTED 1×1)",
        accent=PAL["accent_jade"],
    )

    holo_h = 528
    half_w = (CONTENT_W - GAP) // 2
    hs = catalog.things["AyameICCT_HoloSignboard"]
    whs = catalog.things["AyameICCT_WallHoloSignboard"]

    # 2A. Standing Holographic Signboard
    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (MARGIN, y, MARGIN + half_w, y + holo_h),
        f"{hs.zh_label} (立式 2×1)",
        "Standing Sign · Tomato & Egg Rice $38 / Curry Pork Katsu Rice $46",
        pills=[
            ("线上点单终端", PAL["accent_jade"]),
            ("红绿霓虹 · 绿光照明", PAL["accent_red"]),
        ],
        accent=PAL["accent_jade"],
    )
    hero_w = 376
    place_stage_item(
        canvas, auditor, (bx0, by0, bx0 + hero_w, by1),
        load_rgba("Things/Building/HoloSignboard/HoloSignboard_UI.png"),
        caption_zh="立式全息招牌完整渲染 (HoloSignboard_UI)",
        caption_en="1024×1024 Frontal Composite · 番茄炒蛋盖饭 / 咖喱猪扒盖饭",
        style="holo", pad_px=10,
    )
    gx0 = bx0 + hero_w + 12
    gw2 = (bx1 - gx0 - 10) // 2
    gh2 = (by1 - by0 - 10) // 2
    standing_sub = [
        (composite_standing_holo("south"), "地图实装合成 · 南/北向", "Base(2.4×1.6) + Holo(3.8, +0.73z)"),
        (composite_standing_holo("west"), "地图实装合成 · 东/西侧视", "Side Emitter & Narrow Beam"),
        (load_rgba("Things/Building/HoloSignboard/HoloSignboardBase_south.png"), "物理金属发射底座", "HoloSignboardBase_south"),
        (load_rgba("Things/Building/HoloSignboard/HoloSignboardHologram_south.png"), "独立全息光幕图层", "TransparentPostLight Layer"),
    ]
    for si, (sim, szh, sen) in enumerate(standing_sub):
        sr, sc = divmod(si, 2)
        sx0 = gx0 + sc * (gw2 + 10)
        sy0 = by0 + sr * (gh2 + 10)
        place_stage_item(
            canvas, auditor, (sx0, sy0, sx0 + gw2, sy0 + gh2),
            sim, caption_zh=szh, caption_en=sen, style="holo", pad_px=8,
        )

    # 2B. Wall-Mounted Holographic Signboard
    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (MARGIN + half_w + GAP, y, BOARD_W - MARGIN, y + holo_h),
        f"{whs.zh_label} (附墙 1×1)",
        "Wall-Mounted Sign · Chef's Signature “Sorrowful Rice” (黯然销魂饭) Rooster Bowl",
        pills=[
            ("四向刚性旋转顶视投射", PAL["accent_amber"]),
            ("公鸡碗叉烧煎蛋菜心", PAL["accent_red"]),
        ],
        accent=PAL["accent_red"],
    )
    place_stage_item(
        canvas, auditor, (bx0, by0, bx0 + hero_w, by1),
        load_rgba("Things/Building/WallHoloSignboard/WallHoloSignboard_UI.png"),
        caption_zh="壁挂招牌正立面全息菜单 (WallHoloSignboard_UI)",
        caption_en="1024×1024 UI Icon · 主厨首推「黯然销魂饭」",
        style="holo", pad_px=10,
    )
    gx0 = bx0 + hero_w + 12
    gw2 = (bx1 - gx0 - 10) // 2
    gh2 = (by1 - by0 - 10) // 2
    wall_sub = [
        (composite_wall_holo_map("north"), "北墙挂载 · 朝南投射", "North Wall (z=+0.90 / +0.72)"),
        (composite_wall_holo_map("east"), "东墙挂载 · 朝西投射", "East Wall (x=+0.90 / +0.72)"),
        (composite_wall_holo_map("south"), "南墙挂载 · 朝北投射", "South Wall (z=-0.90 / -0.72)"),
        (composite_wall_holo_map("west"), "西墙挂载 · 朝东投射", "West Wall (x=-0.90 / -0.72)"),
    ]
    for wi, (wim, wzh, wen) in enumerate(wall_sub):
        wr, wc = divmod(wi, 2)
        wx0 = gx0 + wc * (gw2 + 10)
        wy0 = by0 + wr * (gh2 + 10)
        place_stage_item(
            canvas, auditor, (wx0, wy0, wx0 + gw2, wy0 + gh2),
            wim, caption_zh=wzh, caption_en=wen, style="holo", pad_px=8,
        )
    y += holo_h + GAP

    # --- SECTION 3: Cha Chaan Teng Signature Food & Refactor Key ---
    y = draw_section_banner(
        canvas, auditor, y,
        "茶餐厅特色广式美食与重构密钥",
        "CANTONESE RICE NOODLE ROLLS (STACK TIERS) & MECHANOID REFACTOR KEY",
        accent=PAL["accent_amber"],
    )

    cf = catalog.things["AyameICCT_Changfen"]
    zcf = catalog.things["AyameICCT_ZhuChangfen"]
    rkey = catalog.things["AyameICCT_ReprogrammingKey"]

    w_cf = 780
    w_zcf = 600
    w_rk = CONTENT_W - w_cf - w_zcf - 2 * GAP
    food_h = 278

    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (MARGIN, y, MARGIN + w_cf, y + food_h),
        f"{cf.zh_label} (抽屉式斋肠粉)",
        f"{cf.en_label} · StackLimit {cf.stack_limit} · 4 Stack Tiers",
        pills=[("营养 0.50 · 价值 $15", PAL["accent_amber"])],
        accent=PAL["accent_amber"],
    )
    cw4 = (bx1 - bx0 - 3 * 10) // 4
    for idx, (suf, tzh, ten) in enumerate([
        ("a", "单份 (_a)", "1 Roll Plate"),
        ("b", "双盘 (_b)", "Small Stack"),
        ("c", "多盘 (_c)", "Medium Stack"),
        ("d", "满叠 (_d · ×75)", "Full Stack"),
    ]):
        cx0 = bx0 + idx * (cw4 + 10)
        place_stage_item(
            canvas, auditor, (cx0, by0, cx0 + cw4, by1),
            load_rgba(f"Things/Item/Meal/Changfen/Changfen_{suf}.png"),
            caption_zh=tzh, caption_en=ten, style="culinary", pad_px=10,
        )

    zx_card = MARGIN + w_cf + GAP
    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (zx_card, y, zx_card + w_zcf, y + food_h),
        zcf.zh_label,
        f"{zcf.en_label} · StackLimit {zcf.stack_limit} · 3 Stack Tiers",
        pills=[("白如雪薄如纸", PAL["accent_amber"])],
        accent=PAL["accent_amber"],
    )
    cw3 = (bx1 - bx0 - 2 * 10) // 3
    for idx, (suf, tzh, ten) in enumerate([
        ("a", "单卷 (_a)", "Single Roll"),
        ("b", "盘装 (_b)", "Mid Stack"),
        ("c", "满叠 (_c · ×300)", "Full Stack"),
    ]):
        cx0 = bx0 + idx * (cw3 + 10)
        place_stage_item(
            canvas, auditor, (cx0, by0, cx0 + cw3, by1),
            load_rgba(f"Things/Item/Meal/ZhuChangfen/ZhuChangfen_{suf}.png"),
            caption_zh=tzh, caption_en=ten, style="culinary", pad_px=10,
        )

    kx_card = zx_card + w_zcf + GAP
    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (kx_card, y, BOARD_W - MARGIN, y + food_h),
        rkey.zh_label,
        f"{rkey.en_label} · $1500",
        pills=[("机械体收编授权", PAL["accent_red"])],
        accent=PAL["accent_red"],
    )
    place_stage_item(
        canvas, auditor, (bx0, by0, bx1, by1),
        load_rgba("Things/Item/Special/ReprogrammingKey.png"),
        caption_zh="重构密钥 (ReprogrammingKey.png)",
        caption_en="覆写非己方机械体残骸归属 · 维生单元回收回报",
        style="culinary", pad_px=14,
    )
    y += food_h + GAP

    # --- SECTION 4: Food-Grade Plastics (Graphic_StackCountRandom: Astra & Neon x 4 tiers) ---
    y = draw_section_banner(
        canvas, auditor, y,
        "企业标准食品级聚丙烯塑料（Astra 标准款 & Neon 霓虹款 × 四档堆叠）",
        "FOOD-GRADE POLYPROPYLENE GRANULES & SHEETS (Graphic_StackCountRandom · 16 SPRITES)",
        accent=PAL["accent_cyan"],
    )

    pg = catalog.things["AyameICCT_PlasticGranule"]
    ps = catalog.things["AyameICCT_PlasticSheet"]
    plas_h = 418

    for side_idx, (thing, folder, stem, std_tag) in enumerate([
        (pg, "PlasticGranule", "PlasticGranule", "5号PP粒材 · StackLimit 500"),
        (ps, "PlasticSheet", "PlasticSheet", "QB 4806.7-5498 片材 · StackLimit 320"),
    ]):
        px_card = MARGIN + side_idx * (half_w + GAP)
        bx0, by0, bx1, by1 = draw_card_shell(
            canvas,
            auditor,
            (px_card, y, px_card + half_w, y + plas_h),
            thing.zh_label,
            f"{thing.en_label} · {std_tag}",
            pills=[("2 随机款式 × 4 堆叠档位", PAL["accent_cyan"])],
            accent=PAL["accent_cyan"],
        )
        cw4 = (bx1 - bx0 - 3 * 10) // 4
        rh2 = (by1 - by0 - 10) // 2
        for r_i, (variant_key, vzh) in enumerate([
            ("astra", "Astra 工业标准款"),
            ("neon", "Neon 茶餐厅霓虹款"),
        ]):
            ry0 = by0 + r_i * (rh2 + 10)
            for c_i, (tier, tname) in enumerate([
                ("a", "单件 (_a)"),
                ("b", "小堆 (_b)"),
                ("c", "中堆 (_c)"),
                ("d", "满堆 (_d)"),
            ]):
                cx0 = bx0 + c_i * (cw4 + 10)
                place_stage_item(
                    canvas, auditor, (cx0, ry0, cx0 + cw4, ry0 + rh2),
                    load_rgba(f"Things/Item/Resource/{folder}/{stem}_{tier}_{variant_key}.png"),
                    caption_zh=f"{vzh} · {tname}",
                    style="culinary", pad_px=8,
                )

    y += plas_h + 18
    draw_board_footer(
        canvas,
        auditor,
        y,
        "注：全息加盟招牌支持线上点单批发塑料与购买重构密钥；食品级塑料由 Graphic_StackCountRandom 在 Astra 与 Neon 两套包装视觉间按物块哈希随机呈现。",
    )
    final_h = y + 42
    canvas = canvas.crop((0, 0, BOARD_W, final_h))
    auditor.height = final_h
    report = auditor.verify()

    out_path = SHOWCASE_DIR / "03_Buildings_Food_and_Items.png"
    canvas.convert("RGB").save(out_path, optimize=True)
    return out_path, report


# ---------------------------------------------------------------------------
# BOARD 00: 16:9 Master Key Visual Poster (1920 x 1080)
# ---------------------------------------------------------------------------
def render_board_00_master(catalog: RepoCatalog) -> Tuple[Path, Dict[str, object]]:
    W, H = 1920, 1080
    auditor = LayoutAuditor("00_StarCCT_Master_Preview.png", W, H)
    canvas = make_board_canvas(W, H)
    d = ImageDraw.Draw(canvas)

    # Subtle ambient glow behind left-armory (warm red/amber) and right-cha-chaan-teng (jade neon)
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((-120, 80, 980, 760), fill=(180, 48, 38, 22))
    gd.ellipse((1180, 120, 2040, 960), fill=(48, 196, 92, 24))
    glow = glow.filter(ImageFilter.GaussianBlur(64))
    canvas.alpha_composite(glow)
    d = ImageDraw.Draw(canvas)

    all_pngs = list(TEXTURES_DIR.rglob("*.png"))
    weapons_cnt = len([t for t in catalog.things.values() if t.category == "weapon"])
    mechs_cnt = len([t for t in catalog.things.values() if t.category == "mech"])
    bldg_cnt = len([t for t in catalog.things.values() if t.category == "building"])

    # Hero Top Header (y: 22..132)
    hx0, hy0, hx1, hy1 = MARGIN, 20, W - MARGIN, 128
    d.rounded_rectangle((hx0, hy0, hx1, hy1), radius=8, fill=PAL["header_bg"], outline=PAL["header_border"], width=1)
    w_tot = hx1 - hx0 - 4
    d.rectangle((hx0 + 2, hy0 + 2, hx0 + 2 + int(w_tot * 0.62), hy0 + 6), fill=PAL["accent_red"])
    d.rectangle((hx0 + 2 + int(w_tot * 0.62), hy0 + 2, hx0 + 2 + int(w_tot * 0.80), hy0 + 6), fill=PAL["accent_amber"])
    d.rectangle((hx0 + 2 + int(w_tot * 0.80), hy0 + 2, hx1 - 2, hy0 + 6), fill=PAL["accent_jade"])

    # Faction red-star badge block on left
    d.rounded_rectangle((hx0 + 16, hy0 + 18, hx0 + 92, hy1 - 16), radius=6, fill=(156, 38, 32, 255), outline=(230, 178, 74, 220), width=1)
    rs_icon = crop_alpha(load_rgba("UI/Icons/RedGun_Emblem_RedStar.png"), pad=2).resize((50, 50), Image.Resampling.LANCZOS)
    canvas.alpha_composite(rs_icon, (hx0 + 29, hy0 + 28))
    auditor.add((hx0 + 29, hy0 + 28, hx0 + 79, hy0 + 78), "sprite", "header_redstar")

    draw_text_audited(
        d, auditor, (hx0 + 108, hy0 + 15),
        "星际茶餐厅  INTERSTELLAR CHA CHAAN TENG",
        bold=True, size=31, max_width=980, fill=PAL["text_primary"],
    )
    draw_text_audited(
        d, auditor, (hx0 + 108, hy0 + 57),
        "RimWorld 1.7 Mod · 已实装美术资产全家福总览  |  红旗近卫军重工军武 × 战术指挥网机械族 × 港式全息茶餐厅",
        bold=False, size=15, max_width=1080, fill=PAL["text_secondary"],
    )
    draw_text_audited(
        d, auditor, (hx0 + 108, hy0 + 83),
        "INSTALLED ARTWORK MASTER OVERVIEW  ·  100% Verified Defs/ & Textures/ Assets",
        bold=True, size=12, max_width=880, fill=PAL["accent_amber"],
    )

    rx = hx1 - 18
    for btxt, bcol in reversed([
        (f"{weapons_cnt} 武器族", PAL["accent_red"]),
        (f"{mechs_cnt} 机械体 + 2 战术护具", PAL["accent_cyan"]),
        (f"{bldg_cnt} 工业与全息建筑", PAL["accent_jade"]),
        (f"共 {len(all_pngs)} 张正式贴图", PAL["accent_amber"]),
    ]):
        pw = draw_pill(d, auditor, rx, hy0 + 24, btxt, accent=bcol, size=13, right_align=True)
        rx -= pw + 8

    draw_text_audited(
        d, auditor, (hx1 - 18, hy0 + 74),
        "星际有机公司企业标准 · 边缘世界加盟终端",
        bold=False, size=13, max_width=500, fill=PAL["text_muted"], align="right",
    )

    # -----------------------------------------------------------------------
    # 3-Zone Editorial Layout (y: 142..1026)
    # Left-Top: Arsenal Showcase (x: 36..1216, y: 142..574)
    # Left-Bottom: Tactical Command Mesh Formation (x: 36..1216, y: 588..1026)
    # Right Tall Column: Cha Chaan Teng Holo-Signs, Cantonese Food & Plastics (x: 1232..1884, y: 142..1026)
    # -----------------------------------------------------------------------
    lx0, lx1 = MARGIN, 1216
    rx0_col, rx1_col = 1232, W - MARGIN

    # === ZONE 1: ARSENAL (Left-Top) ===
    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (lx0, 142, lx1, 574),
        "红旗近卫军轻重军械库 · ARSENAL & HEAVY ORDNANCE",
        "105mm Smoothbore “Red Cannon”, 14.5mm Roof CIWS, Precision Snipers, Bullpup Battle Rifle & SMGs",
        pills=[
            ("多涂装 / 多瞄具切换", PAL["accent_red"]),
            ("信息化火控网络", PAL["accent_cyan"]),
        ],
        accent=PAL["accent_red"],
    )
    # Top row inside Arsenal: 105mm Red Cannon Hero (left 760px) + 14.5mm CIWS (right 378px)
    top_rh = 170
    w_rc_hero = 760
    place_stage_item(
        canvas, auditor, (bx0, by0, bx0 + w_rc_hero, by0 + top_rh),
        load_rgba("Things/Item/Equipment/WeaponRanged/ZTZ100_105mm_ParadeCamo.png"),
        caption_zh="105毫米「红炮」 (阅兵数码迷彩 + 红星徽标 · 另有黑铁/森林迷彩)",
        caption_en="105mm “Red Cannon” · drawSize 3.5 · HEAT / HE Dual Ammo",
        style="armory", pad_px=12,
    )
    place_stage_item(
        canvas, auditor, (bx0 + w_rc_hero + 12, by0, bx1, by0 + top_rh),
        load_rgba("Things/Item/Equipment/WeaponRanged/UltralightCIWS145_RedWhiteMecha.png"),
        caption_zh="14.5mm 超轻型近防系统 (4涂装)",
        caption_en="Ultralight CIWS · AP & Proximity",
        style="armory", pad_px=10,
    )

    # Bottom row inside Arsenal: 5 representative infantry weapons (or dynamically includes extra weapon!)
    bot_ry0 = by0 + top_rh + 12
    infantry_showcase = [
        ("Things/Item/Equipment/WeaponRanged/CSLR4.png", "CS/LR4 狙击步枪", "侦察/精确双模态"),
        ("Things/Item/Equipment/WeaponRanged/CSLR49_LongScope_OliveTactical.png", "CS/LR49 微声狙击枪", "2瞄具 × 3涂装"),
        ("Things/Item/Equipment/WeaponRanged/LingxingBR.png", "凌星战斗步枪", "5.8mm 重弹无托"),
        ("Things/Item/Equipment/WeaponRanged/BolivarSMG_WalnutBlued.png", "玻利瓦尔冲锋枪", "P90供弹 · 3涂装"),
        ("Things/Item/Equipment/WeaponRanged/VectorPDW_DesertCamo.png", "短剑 PDW", "Super V 沙漠迷彩"),
    ]
    extras = collect_extra_weapons(catalog)
    if extras:
        # Automatically feature newly landed weapon family in the master preview too!
        ew0 = extras[0]
        infantry_showcase.append((ew0.png_files[0], ew0.zh_label, f"MW枪族 (共{len(extras)}款)"))

    n_inf = len(infantry_showcase)
    iw_inf = (bx1 - bx0 - (n_inf - 1) * 10) // n_inf
    for ii, (ip, izh, ien) in enumerate(infantry_showcase):
        ix0 = bx0 + ii * (iw_inf + 10)
        place_stage_item(
            canvas, auditor, (ix0, bot_ry0, ix0 + iw_inf, by1),
            load_rgba(ip), caption_zh=izh, caption_en=ien, style="armory", pad_px=8,
        )

    # === ZONE 2: TACTICAL COMMAND MESH & INDUSTRIAL INFRASTRUCTURE (Left-Bottom) ===
    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (lx0, 588, lx1, 1026),
        "战术指挥网机械族与工业总台 · TACTICAL COMMAND MESH",
        "Yangtze Turtle Ultralight Tank, Cosmoneer Combat Android, Modular Robodog, Tactical Apparel & Assembly Bench",
        pills=[
            ("零有毒废料充电", PAL["accent_jade"]),
            ("全向车顶炮塔合成", PAL["accent_amber"]),
        ],
        accent=PAL["accent_cyan"],
    )
    # 5 showcase columns across 1152px inner width
    mesh_slots = [
        (
            composite_pikeman("RedWhiteMecha", "east", moving=False, turret_angle_deg=72.0, with_turret=True),
            "扬子龟 (红白机甲+近防炮)",
            "4涂装 × 驻定/行进双姿态",
            276,
            True,
        ),
        (
            composite_pikeman("GreenCamo", "south", moving=True, with_turret=True),
            "扬子龟 (军绿行进挂炮)",
            "履带足展开 · 全向炮塔",
            216,
            True,
        ),
        (
            composite_cosmoneer("south", geared=True),
            "宇宙员 (全装战术穿戴)",
            "高切头盔 + 通信背心",
            204,
            True,
        ),
        (
            load_rgba("Things/Pawn/Mech/RoboDog/RoboDog_east.png"),
            "模块化机器犬",
            "120kg 载重 · 1 带宽",
            190,
            True,
        ),
        (
            load_rgba("Things/Building/TacticalCommandBench/TacticalCommandBench_south.png"),
            "战术装配与司令总台",
            "+12 带宽 · 自动修机",
            226,
            False,
        ),
    ]
    # Split 5th column vertically into TacticalCommandBench (top) + NewEnergyCharger & Apparel/Key mini-row?
    # Let's keep 4 clean mech/bench columns + 5th split column for Charger + Tactical Apparel so EVERYTHING is represented!
    cx_cur = bx0
    for si in range(4):
        sim, szh, sen, sw_slot, cshad = mesh_slots[si]
        place_stage_item(
            canvas, auditor, (cx_cur, by0, cx_cur + sw_slot, by1),
            sim, caption_zh=szh, caption_en=sen, style="armory", pad_px=10, contact_shadow=cshad,
        )
        cx_cur += sw_slot + 10

    # 5th column (remaining width ~226px): Top = Tactical Command Bench, Bottom = New Energy Charger + Refactor Key
    rem_x0, rem_x1 = cx_cur, bx1
    half_h_m = (by1 - by0 - 10) // 2
    place_stage_item(
        canvas, auditor, (rem_x0, by0, rem_x1, by0 + half_h_m),
        load_rgba("Things/Building/TacticalCommandBench/TacticalCommandBench_south.png"),
        caption_zh="战术装配与司令总台", caption_en="3×2 · +12 带宽中继",
        style="armory", pad_px=8,
    )
    sub2_w = (rem_x1 - rem_x0 - 8) // 2
    place_stage_item(
        canvas, auditor, (rem_x0, by0 + half_h_m + 10, rem_x0 + sub2_w, by1),
        load_rgba("Things/Building/NewEnergyCharger/NewEnergyCharger.png"),
        caption_zh="新能源充电桩",
        style="armory", pad_px=6,
    )
    place_stage_item(
        canvas, auditor, (rem_x0 + sub2_w + 8, by0 + half_h_m + 10, rem_x1, by1),
        load_rgba("Things/Item/Special/ReprogrammingKey.png"),
        caption_zh="重构密钥",
        style="culinary", pad_px=6,
    )

    # === ZONE 3: CHA CHAAN TENG HOLO-SIGNS, CANTONESE FOOD & PLASTICS (Right Column) ===
    bx0, by0, bx1, by1 = draw_card_shell(
        canvas,
        auditor,
        (rx0_col, 142, rx1_col, 1026),
        "港式全息招牌与特色餐品 · CHA CHAAN TENG",
        "Holographic Franchise Signs, Cantonese Changfen & Food-Grade PP",
        pills=[("烟火气加盟店", PAL["accent_jade"])],
        accent=PAL["accent_jade"],
    )
    # Top part of Right Column (height 496): Standing Holo Sign + Wall Holo Sign side-by-side!
    holo_row_h = 472
    hw2 = (bx1 - bx0 - 12) // 2
    place_stage_item(
        canvas, auditor, (bx0, by0, bx0 + hw2, by0 + holo_row_h),
        load_rgba("Things/Building/HoloSignboard/HoloSignboard_UI.png"),
        caption_zh="全息茶餐厅加盟招牌 (立式)",
        caption_en="番茄炒蛋盖饭 / 咖喱猪扒盖饭",
        style="holo", pad_px=10,
    )
    place_stage_item(
        canvas, auditor, (bx0 + hw2 + 12, by0, bx1, by0 + holo_row_h),
        load_rgba("Things/Building/WallHoloSignboard/WallHoloSignboard_UI.png"),
        caption_zh="壁挂全息加盟招牌 (附墙)",
        caption_en="主厨首推「黯然销魂饭」公鸡碗",
        style="holo", pad_px=10,
    )

    # Middle row of Right Column: Changfen & ZhuChangfen
    mid_ry0 = by0 + holo_row_h + 12
    mid_rh = 158
    place_stage_item(
        canvas, auditor, (bx0, mid_ry0, bx0 + hw2, mid_ry0 + mid_rh),
        load_rgba("Things/Item/Meal/Changfen/Changfen_c.png"),
        caption_zh="肠粉条 (抽屉式斋肠粉)",
        caption_en="Plain Rice Noodle Rolls",
        style="culinary", pad_px=8,
    )
    place_stage_item(
        canvas, auditor, (bx0 + hw2 + 12, mid_ry0, bx1, mid_ry0 + mid_rh),
        load_rgba("Things/Item/Meal/ZhuChangfen/ZhuChangfen_b.png"),
        caption_zh="猪肠粉 (薄如纸白如雪)",
        caption_en="Chee Cheong Fun",
        style="culinary", pad_px=8,
    )

    # Bottom row of Right Column: Plastic Granule (Astra & Neon) + Plastic Sheet (Astra & Neon)
    bot_ry0 = mid_ry0 + mid_rh + 12
    pw4 = (bx1 - bx0 - 3 * 8) // 4
    plas_showcase = [
        ("Things/Item/Resource/PlasticGranule/PlasticGranule_b_astra.png", "塑料粒 (Astra)"),
        ("Things/Item/Resource/PlasticGranule/PlasticGranule_b_neon.png", "塑料粒 (Neon)"),
        ("Things/Item/Resource/PlasticSheet/PlasticSheet_c_astra.png", "塑料片 (Astra)"),
        ("Things/Item/Resource/PlasticSheet/PlasticSheet_c_neon.png", "塑料片 (Neon)"),
    ]
    for pi, (pp, pzh) in enumerate(plas_showcase):
        px0 = bx0 + pi * (pw4 + 8)
        place_stage_item(
            canvas, auditor, (px0, bot_ry0, px0 + pw4, by1),
            load_rgba(pp), caption_zh=pzh, style="culinary", pad_px=6,
        )

    draw_board_footer(
        canvas,
        auditor,
        1038,
        ("全图鉴分册：01 常规与重火器 · 02 战术指挥网机械族与护具 · 03 建筑全息与茶餐厅物资 · 04 MW重型反器材与机炮" if extras else "全图鉴分册：01 轻重武器与多涂装 · 02 战术指挥网机械族与护具 · 03 工业建筑、全息招牌与茶餐厅物资"),
    )

    report = auditor.verify()
    out_path = SHOWCASE_DIR / "00_StarCCT_Master_Preview.png"
    canvas.convert("RGB").save(out_path, optimize=True)
    return out_path, report


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------
def main() -> None:
    SHOWCASE_DIR.mkdir(parents=True, exist_ok=True)
    catalog = RepoCatalog()

    outputs: List[Path] = []
    reports: List[Dict[str, object]] = []
    for builder in (
        render_board_00_master,
        render_board_01_weapons,
        render_board_02_mechs,
        render_board_03_buildings_items,
    ):
        path, rep = builder(catalog)
        outputs.append(path)
        reports.append(rep)

    extra_res = render_board_04_extra_weapons(catalog)
    if extra_res is not None:
        outputs.append(extra_res[0])
        reports.append(extra_res[1])

    manifest = {
        "mod_root": str(MOD_ROOT),
        "strict_sources": ["Defs/", "Textures/", "Languages/"],
        "excluded_draft_dirs": ["Assets/draft/"],
        "discovered_installed_thing_defs": {
            dn: {
                "category": t.category,
                "zh_label": t.zh_label,
                "en_label": t.en_label,
                "tex_path": t.tex_path,
                "draw_size": list(t.draw_size),
                "landed_png_count": len(t.png_files),
                "style_variant_count": len(t.variants),
            }
            for dn, t in sorted(catalog.things.items())
        },
        "total_textures_png_on_disk": len(list(TEXTURES_DIR.rglob("*.png"))),
        "generated_boards": [
            {
                "file": p.name,
                "bytes": p.stat().st_size,
                "audit": r,
            }
            for p, r in zip(outputs, reports)
        ],
    }

    manifest_path = SHOWCASE_DIR / "manifest_installed_assets.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(manifest["generated_boards"], ensure_ascii=False, indent=2))
    for r in reports:
        if r["out_of_bounds_count"] > 0 or r["overlap_count"] > 0:
            raise SystemExit(f"Layout audit failed on {r['board']}: {r}")
    print(f"ALL {len(outputs)} SHOWCASE BOARDS GENERATED & PASSED ZERO-OVERLAP / ZERO-CLIPPING AUDIT.")


if __name__ == "__main__":
    main()
