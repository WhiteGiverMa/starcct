"""Render both plastic variants twice, check the encoded PNGs, then publish them."""

import argparse
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from io import BytesIO
from multiprocessing import get_context
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import label

import generate_plastic_astra as astra
import generate_plastic_neon as neon

ROOT = Path(__file__).resolve().parents[2]
RESOURCE = ROOT / "Textures/Things/Item/Resource"
SIZE = 256
FAMILIES = ("PlasticGranule", "PlasticSheet")
TIERS = "abcd"
VARIANTS = {"astra": astra, "neon": neon}


def render():
    """Keep the original PNG settings so the approved files reproduce byte for byte."""
    encoded = {}
    for family in FAMILIES:
        for tier in TIERS:
            stem = f"{family}_{tier}"
            for variant, painter in VARIANTS.items():
                image = painter.RENDERERS[stem]()
                buf = BytesIO()
                image.save(buf, format="PNG", **painter.PNG_OPTIONS)
                encoded[f"{stem}_{variant}"] = buf.getvalue()
    return encoded


def inspect(name, image):
    if image.size != (SIZE, SIZE) or image.mode != "RGBA":
        raise ValueError(f"{name}: expected {SIZE}x{SIZE} RGBA")
    rgba = np.asarray(image)
    alpha = rgba[:, :, 3]
    nonblack = rgba[:, :, :3].any(axis=2)
    semi = (alpha > 0) & (alpha < 255)
    visible, cutout = alpha > 0, alpha >= 128
    # scipy.ndimage.label defaults to 4-neighbour connectivity in 2D.
    metrics = {
        "trans_rgb_nonzero": int(((alpha == 0) & nonblack).sum()),
        "semi_nonblack": int((semi & nonblack).sum()),
        "cc_alpha_gt_0": label(visible)[1],
        "cc_alpha_ge_128": label(cutout)[1],
        "pixels_alpha_gt_0": int(visible.sum()),
        "pixels_alpha_ge_128": int(cutout.sum()),
        "coverage": float(alpha.mean()) / 255,
    }
    bbox = image.getbbox()
    if (
        metrics["trans_rgb_nonzero"]
        or metrics["semi_nonblack"]
        or metrics["cc_alpha_gt_0"] != 1
        or metrics["cc_alpha_ge_128"] != 1
        or not semi.any()
        or alpha.max() != 255
        or not bbox
        or min(bbox[:2]) == 0
        or max(bbox[2:]) == SIZE
    ):
        raise ValueError(f"{name}: invalid silhouette or alpha, bbox={bbox}, {metrics}")
    return metrics


def verify(first, second):
    images, report = {}, {}
    for name, png in first.items():
        digest = hashlib.sha256(png).hexdigest()
        if digest != hashlib.sha256(second[name]).hexdigest() or png != second[name]:
            raise ValueError(f"{name}: PNG differs between runs")
        with Image.open(BytesIO(png)) as decoded:
            images[name] = decoded.copy()
        report[name] = {**inspect(name, images[name]), "sha256": digest}

    for family in FAMILIES:
        for variant in VARIANTS:
            tiers = [report[f"{family}_{t}_{variant}"] for t in TIERS]
            for key in ("coverage", "pixels_alpha_gt_0", "pixels_alpha_ge_128"):
                values = [entry[key] for entry in tiers]
                if not all(x < y for x, y in zip(values, values[1:])):
                    raise ValueError(f"{family} {variant}: {key} must increase: {values}")
    return images, report


def checker(draw, x, y, w, cell, light):
    for yy in range(0, w, cell):
        for xx in range(0, w, cell):
            check = (xx // cell + yy // cell) % 2
            v = (218 + check * 20) if light else (46 + check * 9)
            draw.rectangle(
                (
                    x + xx,
                    y + yy,
                    min(x + xx + cell, x + w) - 1,
                    min(y + yy + cell, y + w) - 1,
                ),
                fill=(v, v, v),
            )


def preview(path, after, before=None):
    """One row per texture: before/after at matching size, edge zoom, both bgs.

    Zoom tiles crop the same 96 px (after) / 24 px (before) window centred on
    the silhouette's upper edge, so outline and interior detail are visible.
    """
    font = ImageFont.load_default(size=14)
    gap, header = 12, 38
    zoom_after, zoom_window = 3, 96
    cols = []
    for light in (False, True):
        if before:
            cols += [("before 64 @4x", "before", 4, light)]
        cols += [
            ("after 256", "after", 1, light),
            ("after 64 (game)", "small", 1, light),
        ]
        if before:
            cols += [("before zoom", "bzoom", 12, light)]
        cols += [("after zoom 3x", "azoom", zoom_after, light)]
    tile = 288
    widths = [150 if kind == "small" else tile for _, kind, _, _ in cols]
    width = gap + sum(w + gap for w in widths)
    row = header + tile + gap
    out = Image.new("RGB", (width, gap + len(after) * row), (39, 43, 45))
    draw = ImageDraw.Draw(out)
    for r, name in enumerate(after):
        im = after[name]
        bx0, by0, bx1, _ = im.getbbox()
        cx = (bx0 + bx1) // 2
        cy = by0 + zoom_window // 2 - 8
        cx = min(max(cx, zoom_window // 2), SIZE - zoom_window // 2)
        window = (
            cx - zoom_window // 2,
            cy - zoom_window // 2,
            cx + zoom_window // 2,
            cy + zoom_window // 2,
        )
        tiles = {
            "after": im,
            "small": im.resize((64, 64), Image.Resampling.LANCZOS),
            "azoom": im.crop(window),
        }
        if before:
            old = before[name]
            tiles["before"] = old
            tiles["bzoom"] = old.crop(tuple(v // 4 for v in window))
        top = gap + r * row
        draw.text((gap, top), name, fill="white", font=font)
        x = gap
        for (caption, kind, z, light), w in zip(cols, widths):
            draw.text(
                (x, top + 18),
                f"{caption} {'light' if light else 'dark'}",
                fill="white",
                font=font,
            )
            y = top + header
            src = tiles[kind]
            size = src.width * z
            checker(draw, x, y, size, max(8, size // 8), light)
            big = src.resize((size, size), Image.Resampling.NEAREST) if z > 1 else src
            out.paste(big, (x, y), big)
            x += w + gap
    path.parent.mkdir(parents=True, exist_ok=True)
    out.save(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir", type=Path, help="Write all 16 PNGs flat here instead of the mod folders"
    )
    parser.add_argument(
        "--check", action="store_true", help="Compare with existing PNGs without writing them"
    )
    parser.add_argument("--preview", type=Path, help="Optional contact sheet outside the texture folders")
    parser.add_argument("--before-dir", type=Path, help="Flat folder of eight previous PNGs for --preview")
    args = parser.parse_args()
    if args.before_dir and not args.preview:
        parser.error("--before-dir requires --preview")
    if args.preview:
        if args.preview.suffix.lower() != ".png":
            parser.error("--preview must be a .png path")
        if args.preview.resolve().is_relative_to(ROOT / "Textures") or (
            args.output_dir and args.preview.resolve().is_relative_to(args.output_dir.resolve())
        ):
            parser.error("--preview must be outside runtime textures and --output-dir")

    # A fresh interpreter gives the second pass independent module and PRNG state.
    with ProcessPoolExecutor(max_workers=1, mp_context=get_context("spawn")) as pool:
        second = pool.submit(render)
        first = render()
        images, report = verify(first, second.result())

    if args.preview:
        before = {}
        if args.before_dir:
            for name in images:
                with Image.open(args.before_dir / (name.rsplit("_", 1)[0] + ".png")) as old:
                    before[name] = old.convert("RGBA").resize((64, 64), Image.Resampling.LANCZOS)
        preview(args.preview, images, before)

    for name, png in first.items():
        folder = args.output_dir or RESOURCE / name.split("_")[0]
        path = folder / f"{name}.png"
        if args.check:
            if path.read_bytes() != png:
                raise ValueError(f"{path}: differs from the generated PNG")
        else:
            folder.mkdir(parents=True, exist_ok=True)
            path.write_bytes(png)
    print(json.dumps({"runs": 2, "all_identical": True, "files": report}, indent=2))


if __name__ == "__main__":
    main()
