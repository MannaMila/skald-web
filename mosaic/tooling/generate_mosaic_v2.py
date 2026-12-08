#!/usr/bin/env python3
"""Book-grouped Skald Odyssey art mosaic (v2).

Reads the frozen manifest (manifest/artworks.json) written by generate_mosaic.py
so the 231-work identity set stays stable, and re-renders the mosaic with the
works visually grouped into 24 framed book sections arranged on centered
"gallery shelves", with phase bands (Telemachy / Wanderings / Homecoming).

Outputs (under --output, default the 2026-07-28 package):
  mosaic/mosaic-v2-master-clean.jpg          full-res grouped master
  mosaic/mosaic-v2-overview-4096.jpg         review-size overview
  mosaic/viewer/tiles-v2/tile-*.jpg          viewer tiles
  mosaic/viewer/mosaic-map-v2.json           geometry + groups + artwork records
"""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

def _find_repo_root() -> Path:
    env = os.environ.get("SKALD_REPO_ROOT")
    if env:
        return Path(env).resolve()
    probe = Path(__file__).resolve().parent
    while probe != probe.parent:
        if (probe / "settings.gradle.kts").is_file():
            return probe
        probe = probe.parent
    raise RuntimeError("Repo root not found above " + __file__)


REPO_ROOT = _find_repo_root()
PACKAGE_ROOT = Path(os.environ["SKALD_MOSAIC_PACKAGE"])
CONTENT_ROOT = REPO_ROOT / "core/src/main/assets/content/odyssey"
ASSET_ROOT = REPO_ROOT / "core/src/main/assets"
FONT_ROOT = REPO_ROOT / "core/src/commonMain/composeResources/font"

CANVAS = "#14100C"
PANEL = "#1E1813"
PANEL_EDGE = "#3A2E22"
PAPER = "#F1E5CD"
PAPER_DEEP = "#E3D0AD"
INK = "#211B16"
MUTED = "#8C7B64"
ACCENT = "#A4482E"
GOLD = "#C59A4A"
GOLD_DIM = "#8A6B33"
FRAME = "#5B4939"

CELL = 800
SECTION_PAD = 20
HEADER_H = 236
GAP_SECTION = 28
GAP_SHELF = 88
PHASE_BAND_H = 150
MARGIN_X = 150
MARGIN_TOP = 200
MARGIN_BOTTOM = 170
TITLE_BAND_H = 220

PHASES = {
    1: ("I", "THE TELEMACHY", "BOOKS I–IV"),
    2: ("II", "THE WANDERINGS", "BOOKS V–XII"),
    3: ("III", "THE HOMECOMING", "BOOKS XIII–XXIV"),
    4: ("IV", "EPIC", "THE GREEK LIBRARY"),
    5: ("V", "DRAMA", "THE GREEK LIBRARY"),
    6: ("VI", "HISTORY", "THE GREEK LIBRARY"),
    7: ("VII", "PHILOSOPHY", "THE GREEK LIBRARY"),
    8: ("VIII", "LYRIC", "THE GREEK LIBRARY"),
}
LIBRARY_PHASE = {"epic": 4, "drama": 5, "history": 6, "philosophy": 7, "lyric": 8}

# shelf -> (rows, [book numbers]; book 0 = catalog-only works)
SHELVES = [
    (2, [1, 2, 3, 4]),
    (2, [5, 6, 7, 8]),
    (3, [9, 10, 11, 12]),
    (2, [13, 14, 15, 16, 17, 18]),
    (2, [19, 20, 21, 22, 23, 24, 0]),
]

PHASE_OF_BOOK = {b: 1 for b in range(1, 5)}
PHASE_OF_BOOK.update({b: 2 for b in range(5, 13)})
PHASE_OF_BOOK.update({b: 3 for b in range(13, 25)})
PHASE_STARTS_AT_SHELF = {0: 1, 1: 2, 3: 3}  # shelf index -> phase id


def roman(value: int) -> str:
    numerals = (
        (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"),
        (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"),
        (5, "V"), (4, "IV"), (1, "I"),
    )
    result = []
    for amount, glyph in numerals:
        while value >= amount:
            result.append(glyph)
            value -= amount
    return "".join(result)


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_book_titles() -> dict[int, str]:
    titles: dict[int, str] = {}
    for master_path in sorted(CONTENT_ROOT.glob("odyssey-*/master.json")):
        book = int(master_path.parent.name.split("-")[1])
        internal = str(read_json(master_path).get("title_internal") or "")
        # "Book IX · Cicones, Lotus-Eaters, and Cyclops" -> keep the story title
        title = internal.split("·", 1)[-1].strip() if "·" in internal else internal
        titles[book] = title
    if len(titles) != 24:
        raise RuntimeError(f"Expected 24 book titles, got {len(titles)}")
    return titles


def load_passages(output: Path) -> dict[str, Any]:
    path = output / "mosaic/viewer/passages.json"
    if path.is_file():
        return read_json(path)
    return {}


def fonts() -> dict[str, ImageFont.FreeTypeFont]:
    cg_semi = FONT_ROOT / "cormorant_garamond_semibold.ttf"
    cg_med = FONT_ROOT / "cormorant_garamond_medium.ttf"
    cg_ital = FONT_ROOT / "cormorant_garamond_medium_italic.ttf"
    noto = FONT_ROOT / "noto_serif_regular.ttf"
    noto_semi = FONT_ROOT / "noto_serif_semibold.ttf"
    return {
        "title_110": ImageFont.truetype(cg_semi, 110),
        "phase_64": ImageFont.truetype(cg_semi, 64),
        "numeral_400": ImageFont.truetype(cg_semi, 400),
        "numeral_130": ImageFont.truetype(cg_semi, 130),
        "header_86": ImageFont.truetype(cg_semi, 86),
        "header_72": ImageFont.truetype(cg_med, 72),
        "header_54": ImageFont.truetype(cg_med, 54),
        "quote_46": ImageFont.truetype(cg_ital, 46),
        "caps_40": ImageFont.truetype(noto_semi, 40),
        "caps_34": ImageFont.truetype(noto_semi, 34),
        "small_30": ImageFont.truetype(noto, 30),
    }


def tracked(text: str, gap: str = " ") -> str:
    return gap.join(text)


def open_rgb(path: Path) -> Image.Image:
    with Image.open(path) as source:
        try:
            source.seek(0)
        except EOFError:
            pass
        image = ImageOps.exif_transpose(source).convert("RGB")
    return image


def paste_art(tile: Image.Image, image: Image.Image, area: tuple[int, int, int, int]) -> None:
    left, top, right, bottom = area
    width, height = right - left, bottom - top
    blurred = ImageOps.fit(
        image, (width, height), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5)
    ).filter(ImageFilter.GaussianBlur(radius=22))
    blurred = ImageEnhance.Color(blurred).enhance(0.6)
    blurred = ImageEnhance.Brightness(blurred).enhance(0.5)
    tile.paste(blurred, (left, top))
    fitted = ImageOps.contain(
        image, (width - 36, height - 30), method=Image.Resampling.LANCZOS
    )
    shadow = Image.new("RGBA", (fitted.width + 24, fitted.height + 24), (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow)
    shadow_draw.rounded_rectangle(
        (12, 12, fitted.width + 12, fitted.height + 12), radius=4, fill=(0, 0, 0, 150)
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=8))
    x = left + (width - fitted.width) // 2
    y = top + (height - fitted.height) // 2
    tile.paste(shadow, (x - 12, y - 7), shadow)
    tile.paste(fitted, (x, y))


def resolve_asset(asset: str) -> Path:
    primary = ASSET_ROOT / asset
    if primary.is_file():
        return primary
    cached = PACKAGE_ROOT / "sources/asset-cache" / asset
    if cached.is_file():
        return cached
    raise FileNotFoundError(f"Asset missing in repo and cache: {asset}")


def draw_art_tile(work: dict[str, Any]) -> Image.Image:
    tile = Image.new("RGB", (CELL, CELL), PAPER)
    image = open_rgb(resolve_asset(work["asset"]))
    if work.get("licensed_documentation"):
        image.thumbnail((CELL - 16, CELL - 16), Image.Resampling.BICUBIC)
        tile.paste(image, ((CELL - image.width) // 2, (CELL - image.height) // 2))
        return tile
    paste_art(tile, image, (8, 8, CELL - 8, CELL - 8))
    draw = ImageDraw.Draw(tile)
    draw.rectangle((1, 1, CELL - 2, CELL - 2), outline=FRAME, width=3)
    return tile


def wrap_quote(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont,
               max_width: int, max_lines: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if draw.textlength(candidate, font=font) <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
            if len(lines) == max_lines:
                break
    if current and len(lines) < max_lines:
        lines.append(current)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
    if lines and draw.textlength(lines[-1], font=font) > max_width:
        while lines[-1] and draw.textlength(lines[-1] + "…", font=font) > max_width:
            lines[-1] = lines[-1][:-1].rstrip()
        lines[-1] += "…"
    return lines


def draw_quote_tile(book: int, excerpt: dict[str, Any] | None,
                    font_map: dict[str, ImageFont.FreeTypeFont]) -> Image.Image:
    """Engraved interlude tile that closes a section's ragged cell."""
    tile = Image.new("RGB", (CELL, CELL), PANEL)
    draw = ImageDraw.Draw(tile)
    draw.rectangle((1, 1, CELL - 2, CELL - 2), outline=FRAME, width=3)
    draw.rectangle((26, 26, CELL - 27, CELL - 27), outline=GOLD_DIM, width=2)
    label = roman(book) if book else "Ω"
    numeral_font = font_map["numeral_400"] if len(label) <= 3 else font_map["numeral_130"]
    bbox = draw.textbbox((0, 0), label, font=numeral_font)
    lw, lh = bbox[2] - bbox[0], bbox[3] - bbox[1]
    text_snippet = ""
    ref = ""
    if excerpt:
        text_snippet = " ".join(str(excerpt.get("text") or "").split())
        ref = str(excerpt.get("lines") or excerpt.get("ref") or "")
        if ref and not ref.casefold().startswith("od"):
            ref = f"Od. {ref}"
    ny = (CELL - lh) // 2 - bbox[1] - (90 if text_snippet else 0)
    draw.text(((CELL - lw) // 2 - bbox[0], ny), label, font=numeral_font, fill="#2E241B")
    if text_snippet:
        lines = wrap_quote(draw, f"“{text_snippet}”", font_map["quote_46"], CELL - 140, 4)
        drawn_words = sum(len(line.split()) for line in lines)
        if drawn_words < len(text_snippet.split()) + 1 and not lines[-1].endswith(("…", "”")):
            lines[-1] = lines[-1].rstrip(",;:") + " …”"
        qh = len(lines) * 58
        qy = CELL - 130 - qh
        for line in lines:
            width = draw.textlength(line, font=font_map["quote_46"])
            draw.text(((CELL - width) / 2, qy), line, font=font_map["quote_46"], fill=PAPER_DEEP)
            qy += 58
        if ref:
            width = draw.textlength(ref, font=font_map["small_30"])
            draw.text(((CELL - width) / 2, CELL - 96), ref, font=font_map["small_30"], fill=GOLD_DIM)
    return tile


def section_grid(count: int, rows: int) -> tuple[int, int]:
    cols = math.ceil(count / rows)
    return cols, cols * rows - count  # cols, fillers


def compute_layout(works: list[dict[str, Any]]) -> dict[str, Any]:
    by_book: dict[int, list[dict[str, Any]]] = {}
    for work in works:
        if work.get("catalog_class") == "library-plate":
            continue
        by_book.setdefault(work.get("primary_book") or 0, []).append(work)
    for book_works in by_book.values():
        book_works.sort(key=lambda w: w["mosaic_index"])

    shelves = []
    for rows, books in SHELVES:
        sections = []
        for book in books:
            count = len(by_book.get(book, []))
            if count == 0:
                raise RuntimeError(f"No works for book {book}")
            cols, fillers = section_grid(count, rows)
            width = SECTION_PAD * 2 + cols * CELL
            height = HEADER_H + rows * CELL + SECTION_PAD
            sections.append({
                "book": book, "rows": rows, "cols": cols, "fillers": fillers,
                "width": width, "height": height, "works": by_book.get(book, []),
            })
        shelf_width = sum(s["width"] for s in sections) + GAP_SECTION * (len(sections) - 1)
        shelves.append({"rows": rows, "sections": sections, "width": shelf_width,
                        "height": max(s["height"] for s in sections)})

    by_library: dict[tuple[str, str | None], list[dict[str, Any]]] = {}
    for work in works:
        if work.get("catalog_class") == "library-plate":
            key = (work["work_id"], work["family_id"] if work["work_id"] == "iliad" else None)
            by_library.setdefault(key, []).append(work)
    library_order = list(by_library)
    for key in library_order:
        by_library[key].sort(key=lambda w: (w["family_sort"], w["line_anchor"], w["id"]))
    phase_shelves: list[dict[str, Any]] = []
    for work_id, family_id in library_order:
        work_plates = by_library[(work_id, family_id)]
        phase = LIBRARY_PHASE[work_plates[0]["shelf"]]
        rows = 1 if work_id == "iliad" else (2 if len(work_plates) <= 8 else 3)
        cols, fillers = section_grid(len(work_plates), rows)
        if work_id != "iliad":
            cols = max(2, cols)
        section = {"book": 0, "work_id": work_id, "family_id": family_id,
                   "family_title": work_plates[0]["family_title"] if family_id else None,
                   "rows": rows, "cols": cols,
                   "fillers": fillers, "width": SECTION_PAD * 2 + cols * CELL,
                   "height": HEADER_H + rows * CELL + SECTION_PAD, "works": work_plates}
        if (not phase_shelves or phase_shelves[-1]["phase"] != phase or
                phase_shelves[-1]["width"] + GAP_SECTION + section["width"] > 24000):
            phase_shelves.append({"rows": rows, "sections": [section],
                                  "width": section["width"], "height": section["height"],
                                  "phase": phase})
        else:
            shelf = phase_shelves[-1]
            shelf["sections"].append(section)
            shelf["width"] += GAP_SECTION + section["width"]
    shelves.extend(phase_shelves)

    canvas_width = max(s["width"] for s in shelves) + 2 * MARGIN_X
    y = MARGIN_TOP + TITLE_BAND_H
    for index, shelf in enumerate(shelves):
        phase_id = shelf.get("phase") or PHASE_STARTS_AT_SHELF.get(index)
        if phase_id and (index == 0 or shelves[index - 1].get("phase") != phase_id):
            shelf["phase_id"] = phase_id
            shelf["phase_band_y"] = y
            y += PHASE_BAND_H
        shelf["y"] = y
        x = (canvas_width - shelf["width"]) // 2
        for section in shelf["sections"]:
            section["x"] = x
            section["y"] = y
            x += section["width"] + GAP_SECTION
        y += shelf["height"] + GAP_SHELF
    canvas_height = y - GAP_SHELF + MARGIN_BOTTOM
    return {"width": canvas_width, "height": canvas_height, "shelves": shelves}


def draw_phase_band(draw: ImageDraw.ImageDraw, canvas_width: int, y: int,
                    phase: tuple[str, str, str], font_map: dict[str, ImageFont.FreeTypeFont]) -> None:
    numeral, name, books = phase
    label = tracked(f"PART {numeral}") + "   ·   " + tracked(name) + "   ·   " + tracked(books)
    font = font_map["phase_64"]
    width = draw.textlength(label, font=font)
    cx = canvas_width / 2
    ty = y + (PHASE_BAND_H - 64) / 2 - 8
    draw.text((cx - width / 2, ty), label, font=font, fill=GOLD)
    rule_y = y + PHASE_BAND_H // 2 - 2
    inset = 40
    for x0, x1 in ((MARGIN_X, cx - width / 2 - inset - 20),
                   (cx + width / 2 + inset, canvas_width - MARGIN_X)):
        if x1 > x0:
            draw.line((x0, rule_y, x1, rule_y), fill=GOLD_DIM, width=3)
            draw.ellipse((x1 - 5, rule_y - 5, x1 + 5, rule_y + 5), outline=GOLD_DIM, width=2) \
                if x0 == MARGIN_X else \
                draw.ellipse((x0 - 5, rule_y - 5, x0 + 5, rule_y + 5), outline=GOLD_DIM, width=2)


def draw_section(canvas: Image.Image, draw: ImageDraw.ImageDraw, section: dict[str, Any],
                 titles: dict[int, str], passages: dict[str, Any],
                 font_map: dict[str, ImageFont.FreeTypeFont],
                 map_records: list[dict[str, Any]], group_records: list[dict[str, Any]]) -> None:
    x, y = section["x"], section["y"]
    w, h = section["width"], section["height"]
    book = section["book"]
    library = section.get("work_id") is not None

    draw.rectangle((x, y, x + w - 1, y + h - 1), fill=PANEL)
    draw.rectangle((x, y, x + w - 1, y + h - 1), outline=PANEL_EDGE, width=4)
    draw.rectangle((x + 8, y + 8, x + w - 9, y + h - 9), outline="#2A2118", width=2)

    phase = PHASES[LIBRARY_PHASE[section["works"][0]["shelf"]]] if library else (PHASES[PHASE_OF_BOOK[book]] if book else ("", "FROM THE CATALOG", ""))
    if library:
        first = section["works"][0]
        overline = tracked(first["shelf"].upper()) + "  ·  " + tracked(f"{len(section['works'])} PICTURES")
        heading_numeral = ""
        heading_title = f"{first['work_author']} · {first['work_title']}"
        if section.get("family_id"):
            heading_title += f" · {first['family_title']}"
    elif book:
        overline = tracked(phase[1]) + "  ·  " + tracked(f"OD. {book}")
        heading_numeral = roman(book)
        heading_title = titles.get(book, "")
    else:
        overline = tracked("ADDENDA")
        heading_numeral = "Ω"
        heading_title = "From the Museum Catalog"

    hx = x + SECTION_PAD + 26
    right_edge = x + w - SECTION_PAD - 28
    draw.text((hx, y + 34), overline, font=font_map["caps_34"], fill=GOLD_DIM)
    draw.text((hx, y + 86), heading_numeral, font=font_map["header_86"], fill=GOLD)
    numeral_width = draw.textlength(heading_numeral, font=font_map["header_86"])
    tx = hx + numeral_width + 34

    count_label = f"{len(section['works'])} works" if len(section["works"]) != 1 else "1 work"
    count_width = draw.textlength(count_label, font=font_map["small_30"])
    narrow = section["cols"] <= 2
    max_title_width = right_edge - tx - (0 if narrow else count_width + 60)
    title_font = font_map["header_72"]
    title_lines = [heading_title]
    if draw.textlength(heading_title, font=title_font) > max_title_width:
        title_font = font_map["header_54"] if not library else font_map["header_54"].font_variant(size=42)
        title_lines = wrap_quote(draw, heading_title, title_font, max_title_width, 2)
    if len(title_lines) == 1:
        draw.text((tx, y + 96), title_lines[0], font=title_font, fill=PAPER)
    else:
        draw.text((tx, y + 66), title_lines[0], font=title_font, fill=PAPER)
        draw.text((tx, y + 132), title_lines[1], font=title_font, fill=PAPER)
    if not narrow and not library:
        draw.text((right_edge - count_width, y + 118), count_label,
                  font=font_map["small_30"], fill=MUTED)
    rule_y = y + HEADER_H - 26
    draw.line((hx, rule_y, right_edge, rule_y), fill=GOLD_DIM, width=3)

    grid_x = x + SECTION_PAD
    grid_y = y + HEADER_H
    cells = list(section["works"])
    excerpt = (passages.get("books") or {}).get(str(book), {}).get("excerpt") if book else None
    total_cells = section["cols"] * section["rows"]
    fillers_drawn = 0
    for cell_index in range(total_cells):
        row, col = divmod(cell_index, section["cols"])
        cx = grid_x + col * CELL
        cy = grid_y + row * CELL
        if cell_index < len(cells):
            work = cells[cell_index]
            canvas.paste(draw_art_tile(work), (cx, cy))
            map_records.append({
                "licensed_documentation": work.get("licensed_documentation"),
                "asset_width": work["asset_width"], "asset_height": work["asset_height"],
                "index": work["mosaic_index"],
                "id": work["id"],
                "book": book or None,
                "work_id": work.get("work_id"),
                "work_title": work.get("work_title"),
                "work_author": work.get("work_author"),
                "family_id": work.get("family_id"),
                "shelf": work.get("shelf"),
                "family_title": work.get("family_title"),
                "citation_unit": work.get("citation_unit"),
                "line_anchor": work.get("line_anchor"),
                "x": cx, "y": cy, "width": CELL, "height": CELL,
                "title": work["title"],
                "creator": work["creator"],
                "date": work["date"],
                "medium": work.get("medium", ""),
                "museum": work["museum"],
                "city": work.get("city", ""),
                "source_provider": work["source_provider"],
                "on_view": work["on_view"],
                "gallery": work["gallery"],
                "as_of": work["as_of"],
                "license": work["license_id"],
                "license_short": work.get("license_short", ""),
                "credit": work.get("credit", ""),
                "blurb": work.get("blurb", ""),
                "caption": next(
                    (p.get("caption") for p in work.get("placements", [])
                     if p.get("book") == work.get("primary_book") and p.get("caption")),
                    next((p.get("caption") for p in work.get("placements", []) if p.get("caption")), ""),
                ),
                "line": next(
                    (p.get("line") for p in work.get("placements", [])
                     if p.get("book") == work.get("primary_book")), None),
                "museum_url": work["museum_url"],
                "file_page_url": work["file_page_url"],
            })
        else:
            tile_excerpt = excerpt if fillers_drawn == 0 else None
            canvas.paste(draw_quote_tile(int(section["works"][0]["family_sort"]) if section.get("family_id") else book,
                                         tile_excerpt, font_map), (cx, cy))
            fillers_drawn += 1

    group_records.append({
        "book": book or None,
        "work_id": section.get("work_id"),
        "family_id": section.get("family_id"),
        "family_title": section.get("family_title"),
        "shelf": section["works"][0].get("shelf"),
        "author": section["works"][0].get("work_author"),
        "roman": roman(book) if book else "Ω",
        "title": heading_title,
        "phase": LIBRARY_PHASE[section["works"][0]["shelf"]] if library else PHASE_OF_BOOK.get(book),
        "x": x, "y": y, "width": w, "height": h,
        "header_height": HEADER_H,
        "count": len(section["works"]),
    })


def render(output: Path, skip_png: bool) -> None:
    manifest = read_json(output / "manifest/artworks.json")
    works = manifest["artworks"]
    if len(works) < 550:
        raise RuntimeError(f"Implausible inventory size: {len(works)}")
    titles = load_book_titles()
    passages = load_passages(output)
    font_map = fonts()

    layout = compute_layout(works)
    width, height = layout["width"], layout["height"]
    canvas = Image.new("RGB", (width, height), CANVAS)
    draw = ImageDraw.Draw(canvas)

    brand = tracked("SKALD") + "   ·   " + tracked("THE GREEKS IN ART") + \
        "   ·   " + tracked(f"{len(works)} PICTURES")
    brand_width = draw.textlength(brand, font=font_map["caps_40"])
    draw.text(((width - brand_width) / 2, MARGIN_TOP - 40), brand,
              font=font_map["caps_40"], fill=PAPER_DEEP)
    sub = "The Odyssey and sixteen more Greek works · every picture appears once"
    sub_width = draw.textlength(sub, font=font_map["quote_46"])
    draw.text(((width - sub_width) / 2, MARGIN_TOP + 40), sub,
              font=font_map["quote_46"], fill=MUTED)

    map_records: list[dict[str, Any]] = []
    group_records: list[dict[str, Any]] = []
    for shelf_index, shelf in enumerate(layout["shelves"]):
        if shelf.get("phase_id"):
            phase = PHASES[shelf["phase_id"]]
            draw_phase_band(draw, width, shelf["phase_band_y"], phase, font_map)
        for section in shelf["sections"]:
            draw_section(canvas, draw, section, titles, passages, font_map,
                         map_records, group_records)

    institutions = len({w["museum_id"] for w in works if w.get("museum_id")})
    footer = (f"Public-domain & open-access art from {institutions} institutions · "
              "rights ledger in manifest/artworks.json · on-view labels as of July 2026")
    footer_width = draw.textlength(footer, font=font_map["small_30"])
    draw.text(((width - footer_width) / 2, height - MARGIN_BOTTOM + 62), footer,
              font=font_map["small_30"], fill=MUTED)

    mosaic_dir = output / "mosaic"
    mosaic_dir.mkdir(parents=True, exist_ok=True)
    canvas.save(mosaic_dir / "mosaic-v2-master-clean.jpg", "JPEG",
                quality=93, subsampling=0, optimize=True)
    if not skip_png:
        canvas.save(mosaic_dir / "mosaic-v2-master-clean.png", "PNG", compress_level=6)
    overview = canvas.copy()
    overview.thumbnail((4096, 4096), Image.Resampling.LANCZOS)
    overview.save(mosaic_dir / "mosaic-v2-overview-4096.jpg", "JPEG",
                  quality=92, subsampling=0, optimize=True)

    viewer_dir = output / "mosaic/viewer"
    tile_dir = viewer_dir / "tiles-v2"
    tile_dir.mkdir(parents=True, exist_ok=True)
    tile_columns = math.ceil(width / 4200)
    tile_rows = math.ceil(height / 4200)
    tile_specs = []
    for row in range(tile_rows):
        top = height * row // tile_rows
        bottom = height * (row + 1) // tile_rows
        for column in range(tile_columns):
            left = width * column // tile_columns
            right = width * (column + 1) // tile_columns
            tile_specs.append((f"tile-{column}-{row}.jpg", (left, top, right, bottom)))
    for filename, bounds in tile_specs:
        canvas.crop(bounds).save(tile_dir / filename, "JPEG",
                                 quality=83, subsampling=2, optimize=True)

    viewer_manifest = {
        "width": width,
        "height": height,
        "tiles": [
            {"path": f"tiles-v2/{filename}", "x": b[0], "y": b[1],
             "width": b[2] - b[0], "height": b[3] - b[1]}
            for filename, b in tile_specs
        ],
        "phases": [
            {"id": pid, "numeral": num, "name": name, "books": books}
            for pid, (num, name, books) in PHASES.items()
        ],
        "groups": group_records,
        "artworks": map_records,
    }
    (viewer_dir / "mosaic-map-v2.json").write_text(
        json.dumps(viewer_manifest, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )
    print(f"v2 master: {width}x{height}, {len(map_records)} works, "
          f"{len(group_records)} groups, {len(tile_specs)} tiles")


def seed_timeline(output: Path) -> None:
    works = read_json(output / "manifest/artworks.json")["artworks"]
    titles = load_book_titles()
    layout = compute_layout(works)
    groups, artworks = [], []
    for shelf in layout["shelves"]:
        for section in shelf["sections"]:
            book = section["book"] or None
            first = section["works"][0]
            library = bool(section.get("work_id"))
            groups.append({
                "book": book, "work_id": section.get("work_id"), "family_id": section.get("family_id"),
                "family_title": section.get("family_title"), "shelf": first.get("shelf"),
                "author": first.get("work_author"), "roman": roman(book) if book else "Ω",
                "title": first["work_title"] if library else titles.get(book, "Museum catalog"),
                "phase": LIBRARY_PHASE[first["shelf"]] if library else PHASE_OF_BOOK.get(book),
                "count": len(section["works"]),
            })
            for work in section["works"]:
                record = {key: work.get(key) for key in (
                    "id", "work_id", "work_title", "work_author", "family_id", "shelf", "family_title",
                    "citation_unit", "line_anchor", "title", "creator", "date", "medium", "museum", "city",
                    "source_provider", "on_view", "gallery", "as_of", "license_short", "credit", "blurb",
                    "museum_url", "file_page_url", "licensed_documentation", "asset_width", "asset_height")}
                placements = work.get("placements", [])
                record.update(index=work["mosaic_index"], book=book, license=work["license_id"],
                              caption=next((p["caption"] for p in placements if p.get("caption")), ""),
                              line=next((p["line"] for p in placements if p.get("book") == book), None))
                artworks.append(record)
    viewer = output / "mosaic/viewer"
    viewer.mkdir(parents=True, exist_ok=True)
    (viewer / "mosaic-map-v2.json").write_text(json.dumps({"groups": groups, "artworks": artworks}))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=PACKAGE_ROOT)
    parser.add_argument("--skip-png", action="store_true", default=True)
    parser.add_argument("--png", dest="skip_png", action="store_false")
    parser.add_argument("--arrangement", choices=("timeline", "shelves"), default="timeline")
    args = parser.parse_args()
    if args.arrangement == "timeline":
        seed_timeline(args.output)
        if args.output != PACKAGE_ROOT:
            raise ValueError("Timeline output must be the package root")
        import timeline_layout
        timeline_layout.write_production()
    else:
        render(args.output, args.skip_png)
        from tile_pyramid import write_pyramid, write_art_assets
        viewer_dir = args.output / "mosaic/viewer"
        write_art_assets(args.output / "manifest/artworks.json", ASSET_ROOT,
                         args.output / "sources/asset-cache", viewer_dir / "assets/art")
        overview_path = args.output / "mosaic/mosaic-v2-overview-4096.jpg"
        with Image.open(overview_path) as source_overview:
            small_overview = source_overview.copy()
        small_overview.thumbnail((3000, 3000), Image.Resampling.LANCZOS)
        small_overview.save(overview_path, "JPEG", quality=64, subsampling=2, optimize=True)
        small_overview.save(viewer_dir / "assets/overview.webp", "WEBP", quality=82)
        with Image.open(args.output / "mosaic/mosaic-v2-master-clean.jpg") as master:
            sides = (8192, 16384, max(master.size))
            tiles = write_pyramid(master, viewer_dir / "tiles-v2", sides)
        map_path = viewer_dir / "mosaic-map-v2.json"
        mapped = read_json(map_path)
        mapped.update(tiles=tiles, arrangement="shelves")
        map_path.write_text(json.dumps(mapped, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
