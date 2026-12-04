#!/usr/bin/env python3
"""Assemble the v2 mosaic viewer (index-v2.html) from the rendered map + passages.

Injects mosaic-map-v2.json and passages.json into viewer_v2_template.html,
copies the display fonts, and copies any captured per-book app screenshots
(runtime/android/book-screens/bookNN.png) into mosaic/viewer/screens/.
Re-run after re-rendering the mosaic or after new screenshots arrive.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

PACKAGE_ROOT = Path(os.environ["SKALD_MOSAIC_PACKAGE"])


def _find_repo_root() -> Path:
    import os
    env = os.environ.get("SKALD_REPO_ROOT")
    if env:
        return Path(env).resolve()
    probe = Path(__file__).resolve().parent
    while probe != probe.parent:
        if (probe / "settings.gradle.kts").is_file():
            return probe
        probe = probe.parent
    raise RuntimeError("Repo root not found")


REPO_ROOT = _find_repo_root()
FONT_ROOT = REPO_ROOT / "core/src/commonMain/composeResources/font"
FONTS = [
    "cormorant_garamond_semibold.ttf",
    "cormorant_garamond_medium.ttf",
    "cormorant_garamond_medium_italic.ttf",
    "noto_serif_regular.ttf",
]


def main() -> None:
    viewer_dir = PACKAGE_ROOT / "mosaic/viewer"
    config_path = Path(__file__).parent / "viewer_config.json"
    config = json.loads(config_path.read_text(encoding="utf-8")) if config_path.is_file() else {}
    ga_id = config.get("ga_measurement_id") or None
    map_data = json.loads((viewer_dir / "mosaic-map-v2.json").read_text(encoding="utf-8"))
    resolutions_path = viewer_dir / "art-resolutions.js"
    manifest = json.loads((PACKAGE_ROOT / "manifest/artworks.json").read_text(encoding="utf-8"))
    resolutions = {}
    for artwork in manifest["artworks"]:
        resolutions[artwork["id"]] = [artwork["asset_width"], artwork["asset_height"]]
    if any(artwork["id"] not in resolutions for artwork in map_data["artworks"]):
        raise RuntimeError("Artwork without source resolution")
    resolutions_path.write_text("globalThis.MOSAIC_ART_RESOLUTIONS=" +
                                json.dumps(resolutions, separators=(",", ":")) + ";\n", encoding="utf-8")
    passages_path = viewer_dir / "passages.json"
    passages = json.loads(passages_path.read_text(encoding="utf-8")) if passages_path.is_file() else {}

    fonts_dir = viewer_dir / "fonts"
    fonts_dir.mkdir(parents=True, exist_ok=True)
    for font in FONTS:
        shutil.copy2(FONT_ROOT / font, fonts_dir / font)

    from PIL import Image, ImageDraw, ImageFont

    screens_src = PACKAGE_ROOT / "runtime/android/book-screens"
    screens_dir = viewer_dir / "screens"
    screens_dir.mkdir(parents=True, exist_ok=True)
    for stale in screens_dir.glob("*.png"):
        stale.unlink()
    available_books: list[int] = []
    if screens_src.is_dir():
        for png in sorted(screens_src.glob("book*.png")):
            match = re.fullmatch(r"book(\d{2})\.png", png.name)
            if not match:
                continue
            webp = screens_dir / f"{png.stem}.webp"
            if not webp.is_file() or webp.stat().st_mtime < png.stat().st_mtime:
                with Image.open(png) as image:
                    image.convert("RGB").save(webp, "WEBP", quality=82, method=6)
            available_books.append(int(match.group(1)))

    art_src = PACKAGE_ROOT / "runtime/android/art-screens"
    art_dir = screens_dir / "art"
    art_dir.mkdir(parents=True, exist_ok=True)
    art_ids: list[str] = []
    if art_src.is_dir():
        for png in sorted(art_src.glob("*.png")):
            webp = art_dir / f"{png.stem}.webp"
            if not webp.is_file() or webp.stat().st_mtime < png.stat().st_mtime:
                with Image.open(png) as image:
                    image.convert("RGB").save(webp, "WEBP", quality=82, method=6)
            art_ids.append(png.stem)

    # Shots taken in the app's museum gallery (vs inline in the reader) get
    # different modal copy — the artwork is in Skald, but not at a line.
    museum_shots: list[str] = []
    art_manifest_path = art_src / "manifest.json"
    if art_manifest_path.is_file():
        art_manifest = json.loads(art_manifest_path.read_text(encoding="utf-8"))
        rows = art_manifest.get("captured", art_manifest) if isinstance(art_manifest, dict) else art_manifest
        museum_shots = sorted(
            r["artwork_id"] for r in rows
            if isinstance(r, dict) and r.get("context") == "museum" and r["artwork_id"] in art_ids
        )

    # Which artwork each per-book screenshot actually shows, so the modal can
    # be honest when it falls back to the book shot.
    book_shot_art: dict[int, str] = {}
    shots_manifest = PACKAGE_ROOT / "runtime/android/book-screens/manifest.json"
    if shots_manifest.is_file():
        for entry in json.loads(shots_manifest.read_text(encoding="utf-8")).get("books", []):
            plate = entry.get("inline_art_plate") or {}
            asset = str(plate.get("asset") or "")
            stem = asset.rsplit("/", 1)[-1].removesuffix(".webp")
            if stem:
                book_shot_art[int(entry["book"])] = stem

    assets_dir = viewer_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    overview_src = PACKAGE_ROOT / "mosaic/mosaic-v2-overview-4096.jpg"
    shutil.copy2(overview_src, assets_dir / "overview.jpg")
    with Image.open(assets_dir / "social-overview.jpg") as overview:
        ow, oh = overview.size
        target = 1200 / 630
        crop_h = int(ow / target)
        top = 0
        og = overview.crop((0, top, ow, min(oh, top + crop_h))).resize(
            (1200, 630), Image.Resampling.LANCZOS)
        overlay = Image.new("RGBA", og.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        draw.rounded_rectangle((34, 24, 772, 145), radius=18, fill=(20, 16, 12, 238))
        title_font = ImageFont.truetype(str(FONT_ROOT / "cormorant_garamond_semibold.ttf"), 56)
        caption_font = ImageFont.truetype(str(FONT_ROOT / "noto_serif_regular.ttf"), 18)
        draw.text((59, 31), "Skald · The Greeks in Art", font=title_font, fill="#F1E5CD")
        draw.text((61, 105), "The Greeks in Art · every picture in its place in the text", font=caption_font, fill="#C59A4A")
        og = Image.alpha_composite(og.convert("RGBA"), overlay).convert("RGB")
        og.save(assets_dir / "og.jpg", "JPEG", quality=88, optimize=True)

    tile_markup = "\n".join(
        f'<img data-src="{t["path"]}" alt="" '
        f'style="left:{t["x"]}px;top:{t["y"]}px;width:{t["width"]}px;height:{t["height"]}px">'
        for t in map_data["tiles"]
    )
    template = (Path(__file__).parent / "viewer_site_template.html.in").read_text(encoding="utf-8")
    rendered = (
        template
        .replace("__COUNT__", str(len(map_data["artworks"])))
        .replace("__W__", str(map_data["width"]))
        .replace("__H__", str(map_data["height"]))
        .replace("__TILES__", tile_markup)
        .replace("__DATA__", json.dumps(map_data, ensure_ascii=False))
        .replace("__PASSAGES__", json.dumps(passages, ensure_ascii=False))
        .replace("__SCREENS__", json.dumps(sorted(available_books)))
        .replace("__ART_SCREENS__", json.dumps(sorted(art_ids)))
        .replace("__MUSEUM_SHOTS__", json.dumps(museum_shots))
        .replace("__BOOK_SHOT_ART__", json.dumps(book_shot_art))
        .replace("__GA_ID__", json.dumps(ga_id))
    )
    out = viewer_dir / "index-v2.html"
    out.write_text(rendered, encoding="utf-8")
    print(f"Wrote {out} · book screenshots: {len(available_books)} · "
          f"per-artwork screenshots: {len(art_ids)} ({len(museum_shots)} museum-gallery) · "
          f"GA: {ga_id or 'DISABLED (set ga_measurement_id in viewer_config.json)'}")


if __name__ == "__main__":
    main()
