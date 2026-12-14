from pathlib import Path
import json
import numpy as np
from PIL import Image, ImageDraw

WS = Path(r"A:\SteamLibrary\steamapps\workshop\content\294100")
OUT = Path(r"C:\Users\A1337\AppData\Local\Temp\opencode\145mm_ciws")

REFS = [
    # Turrets / CIWS
    ("Core: DMS_GateKeeper (UI)", WS / r"3819799478\1.7\Textures\Things\Turrets\DMS_GateKeeper.png"),
    ("Core: DMS_Gun_GateKeeper (TurretTop)", WS / r"3819799478\1.7\Textures\Things\Turrets\DMS_Gun_GateKeeper.png"),
    ("Core: DMS_Gun_CIDS (TurretTop)", WS / r"3819799478\1.7\Textures\Things\Turrets\DMS_Gun_CIDS.png"),
    ("Core: DMS_Gun_Tunguska (TurretTop)", WS / r"3819799478\1.7\Textures\Things\Turrets\DMS_Gun_Tunguska.png"),
    ("Core: DMS_Gun_Kord (TurretTop)", WS / r"3819799478\1.7\Textures\Things\Turrets\DMS_Gun_Kord.png"),
    ("Core: DMS_Gun_HMG (TurretTop)", WS / r"3819799478\1.7\Textures\Things\Turrets\DMS_Gun_HMG.png"),
    ("Exp: DMS_Gun_Vulcan_WingBack", WS / r"3689879335\1.7\Textures\Things\Turrets\DMS_Gun_Vulcan_WingBack.png"),
    ("Syn: DMS_Gun_GAU19_Mounted", WS / r"3835512735\Textures\Things\Turrets\DMS_Gun_GAU19_Mounted.png"),
    # Handheld / Mech Rotary & HMGs
    ("Core: DMS_Weapon_GAU19 (3-brl 12.7)", WS / r"3819799478\1.7\Textures\Things\Weapons\DMS_Weapon_GAU19.png"),
    ("Core: DMS_Weapon_M61Vulcan", WS / r"3819799478\1.7\Textures\Things\Weapons\DMS_Weapon_M61Vulcan.png"),
    ("Core: DMS_Weapon_M61Vulcan_B", WS / r"3819799478\1.7\Textures\Things\Weapons\DMS_Weapon_M61Vulcan_B.png"),
    ("Core: DMS_Weapon_GAU8", WS / r"3819799478\1.7\Textures\Things\Weapons\DMS_Weapon_GAU8.png"),
    ("Core: DMS_Mech_HMG", WS / r"3819799478\1.7\Textures\Things\Weapons\DMS_Mech_HMG.png"),
    ("Core: DMS_HeavyMachineGun", WS / r"3819799478\1.7\Textures\Things\Weapons\DMS_HeavyMachineGun.png"),
    ("AC: DMS_Weapon_KPV (14.5mm)", WS / r"3469398006\Textures\Things\Weapons\DMS_Weapon_KPV.png"),
    ("AC: DMS_Weapon_YAKB (Rotary 12.7)", WS / r"3469398006\Textures\Things\Weapons\DMS_Weapon_YAKB.png"),
    ("AC: DMS_Weapon_Gsh30_6 (Rotary 30)", WS / r"3469398006\Textures\Things\Weapons\DMS_Weapon_Gsh30_6.png"),
    ("AC: DMS_Weapon_Kord", WS / r"3469398006\Textures\Things\Weapons\DMS_Weapon_Kord.png"),
    ("Exp: DMS_TurretGun_Vulcan", WS / r"3689879335\1.7\Textures\Things\Weapons\DMS_TurretGun_Vulcan.png"),
    ("Legion: AutomatroidHMG", WS / r"3666117000\Content\Textures\Weapons\DMSL_Weapon_AutomatroidHeavyMachineGun\DMSL_Weapon_AutomatroidHeavyMachineGun.png"),
]

metrics = []
loaded = []
for label, p in REFS:
    if not p.exists():
        print(f"MISSING: {label} -> {p}")
        continue
    im = Image.open(p).convert("RGBA")
    arr = np.array(im)
    rgb = arr[:, :, :3]
    a = arr[:, :, 3]
    ys, xs = np.where(a > 10)
    bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
    bw, bh = bbox[2] - bbox[0] + 1, bbox[3] - bbox[1] + 1
    mask_int = (a == 255) & (rgb.max(axis=2) >= 25)
    dark_px = int(((a >= 200) & (rgb.max(axis=2) < 40)).sum())
    solid_px = int((a >= 200).sum())
    p10 = np.percentile(rgb[mask_int], 10, axis=0).astype(int).tolist() if mask_int.any() else [0,0,0]
    p50 = np.percentile(rgb[mask_int], 50, axis=0).astype(int).tolist() if mask_int.any() else [0,0,0]
    p90 = np.percentile(rgb[mask_int], 90, axis=0).astype(int).tolist() if mask_int.any() else [0,0,0]
    orient = "HORIZ" if bw > bh * 1.15 else ("VERT" if bh > bw * 1.15 else "SQUARE")
    rec = {
        "label": label,
        "path": str(p),
        "size": list(im.size),
        "bbox": bbox,
        "bbox_wh": [bw, bh],
        "fill_w": round(bw / im.width, 3),
        "fill_h": round(bh / im.height, 3),
        "orient": orient,
        "dark_ratio": round(dark_px / max(1, solid_px), 3),
        "rgb_p10": p10, "rgb_p50": p50, "rgb_p90": p90,
    }
    metrics.append(rec)
    loaded.append((label, im, rec))
    print(f"{label:38s} | {im.width}x{im.height} | bbox={bw}x{bh} ({orient:6s}) | fillW={rec['fill_w']:.2f} | dark={rec['dark_ratio']:.2f} | p50={p50} p90={p90}")

(OUT / "dms_ref_metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")

def make_sheet(items, out_path, cols=4, cell_w=380, cell_h=300):
    rows = (len(items) + cols - 1) // cols
    sheet = Image.new("RGBA", (cols * cell_w + 20, rows * cell_h + 20), (32, 35, 40, 255))
    draw = ImageDraw.Draw(sheet)
    for idx, (label, im, rec) in enumerate(items):
        r, c = divmod(idx, cols)
        x0 = 10 + c * cell_w
        y0 = 10 + r * cell_h
        # Light checkerboard/gray background so dark outlines show clearly
        draw.rectangle([x0 + 4, y0 + 4, x0 + cell_w - 4, y0 + cell_h - 4], fill=(205, 210, 214, 255), outline=(80, 86, 94, 255))
        draw.text((x0 + 12, y0 + 8), label, fill=(20, 22, 26, 255))
        info = f"{rec['size'][0]}x{rec['size'][1]} bbox:{rec['bbox_wh'][0]}x{rec['bbox_wh'][1]} ({rec['orient']})"
        draw.text((x0 + 12, y0 + 24), info, fill=(55, 60, 68, 255))
        crop = im.crop(im.getbbox())
        sc = min((cell_w - 28) / crop.width, (cell_h - 56) / crop.height)
        rs = crop.resize((max(1, int(round(crop.width * sc))), max(1, int(round(crop.height * sc)))), Image.Resampling.LANCZOS)
        px = x0 + (cell_w - rs.width) // 2
        py = y0 + 44 + (cell_h - 52 - rs.height) // 2
        sheet.alpha_composite(rs, (px, py))
    sheet.convert("RGB").save(out_path)
    print("Saved:", out_path)

make_sheet(loaded[:8], OUT / "dms_ref_turrets_ciws.png", cols=4, cell_w=380, cell_h=340)
make_sheet(loaded[8:], OUT / "dms_ref_handheld_mgs.png", cols=4, cell_w=380, cell_h=280)
