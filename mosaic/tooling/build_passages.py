#!/usr/bin/env python3
"""Build passages.json for the marketing mosaic viewer.

Sources (all public domain, all verbatim from the repo's bundled content):
  - core/src/main/assets/content/odyssey/odyssey-NN-<slug>/master.json       (titles)
  - core/src/main/assets/content/odyssey/odyssey-NN-<slug>/translation-*.json (text)
  - build/marketing/ad-source-assets-2026-07-28/manifest/artworks.json       (artwork placements)

Output: passages.json next to this script.

Two kinds of entry:
  books   - one curated 3-7 line excerpt per book, extracted verbatim between an
            exact start/end substring so the extraction is deterministic and
            fails loudly if the underlying content text ever changes.
  anchors - one short window per artwork placement, located by mapping the Greek
            line number into the translation chunk that covers it.

Line alignment note: the bundled translations are chunk-aligned to the Greek line
grid (each chunk carries `start`/`end` Greek line numbers). Cowper's blank verse
tracks the Greek closely enough that proportional interpolation inside a chunk
lands on the right passage; Butler's prose has a much finer chunk grid and is
used as the fallback when a Cowper window cannot be produced.
"""

from __future__ import annotations

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("SKALD_REPO_ROOT") or os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", ".."))
CONTENT = os.path.join(REPO, "core/src/main/assets/content/odyssey")
CONTENT_BASE = os.path.join(REPO, "core/src/main/assets/content")
ARTWORKS = os.path.join(os.environ["SKALD_MOSAIC_PACKAGE"], "manifest", "artworks.json")
OUT = os.path.join(os.environ["SKALD_MOSAIC_PACKAGE"], "mosaic/viewer/passages.json")

ROMAN = [
    "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII",
    "XIII", "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX", "XXI", "XXII",
    "XXIII", "XXIV",
]

# Verse translation used for artwork anchors, with a prose fallback.
ANCHOR_PRIMARY = "translation-cowper.json"
ANCHOR_FALLBACK = "translation-butler.json"
ANCHOR_LINES = 4

# Curated per-book excerpt: exact verbatim start/end substrings inside the
# translation file, plus the Homeric line range the excerpt renders.
BOOK_EXCERPTS = {
    1: ("translation-pope.json", "The man for wisdom", "and their states survey’d,", "Od. 1.1–3"),
    2: ("translation-cowper.json", "So spake the Queen, and unsuspicious", "ravell'd it again at night.", "Od. 2.103–105"),
    3: ("translation-pope.json", "The sacred sun, above the waters raised,", "Before old Neleus’ venerable walls.", "Od. 3.1–5"),
    4: ("translation-cowper.json", "But Jove-born Helen otherwise, meantime,", "For ills of ev'ry name.", "Od. 4.219–221"),
    5: ("translation-cowper.json", "His nights beside her in the hollow grot,", "sigh'd, and wept again.", "Od. 5.154–158"),
    6: ("translation-pope.json", "“If from the skies a goddess, or if earth", "and so stately moves,", "Od. 6.149–152"),
    7: ("translation-cowper.json", "There grew luxuriant many a lofty tree,", "unctuous olive smooth.", "Od. 7.114–116"),
    8: ("translation-cowper.json", "So sang the bard illustrious, at whose song", "she, sinking, folds him in her arms", "Od. 8.521–527"),
    9: ("translation-cowper.json", "I am Ulysses, fear'd in all the earth", "his num'rous boughs,", "Od. 9.19–22"),
    10: ("translation-cowper.json", "Low in a vale, but on an open spot,", "drugs of noxious pow'rs.", "Od. 10.210–213"),
    11: ("translation-pope.json", "When lo! appear’d along the dusky coasts,", "a martial train:", "Od. 11.36–41"),
    12: ("translation-pope.json", "“‘Oh stay, O pride of Greece! Ulysses, stay!", "and charms the ear.", "Od. 12.184–188"),
    13: ("translation-cowper.json", "All objects, therefore, in the Hero's eyes", "and, plaintive, thus began.", "Od. 13.194–199"),
    14: ("translation-pope.json", "It never was our guise", "the stranger and the poor,", "Od. 14.56–58"),
    15: ("translation-cowper.json", "There is an island (thou hast heard, perchance,", "in wheat and wine.", "Od. 15.403–406"),
    16: ("translation-cowper.json", "Then threw Telemachus", "her yet unfeather'd young.", "Od. 16.213–219"),
    17: ("translation-pope.json", "Thus, near the gates conferring as they drew,", "and rears his head;", "Od. 17.290–293"),
    18: ("translation-cowper.json", "No creature weak as man;", "with a grudging mind;", "Od. 18.130–135"),
    19: ("translation-pope.json", "As snows collected on the mountain freeze;", "the copious torrent roll’d:", "Od. 19.204–209"),
    20: ("translation-pope.json", "“Poor suffering heart!", "Dire Polypheme devour’d;", "Od. 20.18–21"),
    21: ("translation-pope.json", "Then, as some heavenly minstrel, taught to sing", "refits with vocal wire,", "Od. 21.406–409"),
    22: ("translation-pope.json", "Then fierce the hero o’er the threshold strode;", "a formidable store;", "Od. 22.1–4"),
    23: ("translation-cowper.json", "So welcome in her eyes Ulysses seem'd,", "loose him never more.", "Od. 23.239–240"),
    24: ("translation-cowper.json", "As when the bats within some hallow'd cave", "all the dreary way.", "Od. 24.6–10"),
}


def book_dirs() -> dict[int, str]:
    dirs = {}
    for name in sorted(os.listdir(CONTENT)):
        m = re.match(r"odyssey-(\d\d)-", name)
        if m and os.path.isdir(os.path.join(CONTENT, name)):
            dirs[int(m.group(1))] = name
    return dirs


DIRS = book_dirs()
_cache: dict[tuple[int, str], dict] = {}


def load(book: int, fname: str) -> dict:
    key = (book, fname)
    if key not in _cache:
        with open(os.path.join(CONTENT, DIRS[book], fname), encoding="utf-8") as fh:
            _cache[key] = json.load(fh)
    return _cache[key]


def translation_meta() -> dict[str, dict]:
    with open(os.path.join(CONTENT, "translations.json"), encoding="utf-8") as fh:
        data = json.load(fh)
    return {t["file"]: t for t in data["translations"]}


META = translation_meta()


def source_label(fname: str) -> str:
    t = META[fname]
    return f"{t['translator']}, {t['year']}"


def clean(text: str) -> str:
    """Strip markup/soft hyphens and normalise whitespace inside a line."""
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("­", "")
    return re.sub(r"[ \t]+", " ", text).strip()


def chunk_for(book: int, fname: str, line: int) -> dict | None:
    for c in load(book, fname)["chunks"]:
        if c["start"] <= line <= c["end"]:
            return c
    return None


def verse_window(book: int, fname: str, line: int, n: int) -> str | None:
    """Interpolate `line` into the chunk that covers it and take n verse lines."""
    c = chunk_for(book, fname, line)
    if not c:
        return None
    lines = [clean(x) for x in c["en"].split("\n") if x.strip()]
    if not lines:
        return None
    span = c["end"] - c["start"] + 1
    idx = int(round((line - c["start"]) / span * len(lines)))
    lo = max(0, min(idx - 1, len(lines) - n))
    return "\n".join(lines[lo:lo + n]) or None


def prose_window(book: int, fname: str, line: int, max_chars: int = 420) -> str | None:
    """Fallback: the prose chunk covering `line`, trimmed at a sentence end."""
    c = chunk_for(book, fname, line)
    if not c:
        return None
    text = clean(" ".join(c["en"].split("\n")))
    if len(text) <= max_chars:
        return text or None
    cut = text[:max_chars]
    stop = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    if stop > max_chars // 3:
        return cut[:stop + 1]
    return cut.rstrip() + "…"


def excerpt(book: int) -> dict:
    fname, start, end, ref = BOOK_EXCERPTS[book]
    joined = "\n".join(c["en"] for c in load(book, fname)["chunks"])
    i = joined.find(start)
    if i < 0:
        raise SystemExit(f"book {book}: start anchor not found in {fname}: {start!r}")
    if joined.find(start, i + 1) >= 0:
        raise SystemExit(f"book {book}: start anchor is ambiguous in {fname}: {start!r}")
    j = joined.find(end, i)
    if j < 0:
        raise SystemExit(f"book {book}: end anchor not found after start in {fname}: {end!r}")
    raw = joined[i:j + len(end)]
    text = "\n".join(clean(x) for x in raw.split("\n") if x.strip())
    text = text.lstrip("“‘\"' ")  # drop the dangling open-quote of a speech
    return {"text": text, "source": source_label(fname), "lines": ref}


def title_for(book: int) -> str:
    internal = load(book, "master.json")["title_internal"]
    # "Book I · Athena Visits Ithaca" -> "Athena Visits Ithaca"
    parts = re.split(r"\s*[·|-]\s*", internal, maxsplit=1)
    return parts[1].strip() if len(parts) == 2 else internal.strip()


def build() -> dict:
    books = {}
    for n in range(1, 25):
        books[str(n)] = {
            "roman": ROMAN[n - 1],
            "title": title_for(n),
            "slug": DIRS[n],
            "excerpt": excerpt(n),
        }

    with open(ARTWORKS, encoding="utf-8") as fh:
        artworks = json.load(fh)["artworks"]

    anchors = {}
    resolved = fallback = missing = 0
    for art in artworks:
        if art.get("catalog_class") == "library-plate":
            anchors[art["id"]] = library_passage(art)
            continue
        placements = art.get("placements") or []
        if not placements:
            continue
        primary = art.get("primary_book")
        pick = next((p for p in placements if p.get("book") == primary), placements[0])
        book, line = pick.get("book"), pick.get("line")
        entry = {"book": book, "line": line, "text": None, "source": None,
                 "ref": f"Od. {book}.{line}" if book and line else None}
        if book in DIRS and isinstance(line, int):
            text = verse_window(book, ANCHOR_PRIMARY, line, ANCHOR_LINES)
            fname = ANCHOR_PRIMARY
            if not text:
                text = prose_window(book, ANCHOR_FALLBACK, line)
                fname = ANCHOR_FALLBACK
                if text:
                    fallback += 1
            else:
                resolved += 1
            if text:
                entry["text"] = text
                entry["source"] = source_label(fname)
            else:
                missing += 1
        else:
            missing += 1
        anchors[art["id"]] = entry

    print(f"books: {len(books)}  anchors: {len(anchors)} "
          f"(verse {resolved}, prose fallback {fallback}, null {missing})",
          file=sys.stderr)
    return {"books": books, "anchors": anchors}


_library_meta: dict[str, dict] = {}
_library_chunks: dict[tuple[str, str], list[dict]] = {}


def library_passage(art: dict) -> dict:
    work_id = art["work_id"]
    family_id = art["family_id"]
    line = art["line_anchor"]
    if work_id not in _library_meta:
        with open(os.path.join(CONTENT_BASE, work_id, "translations.json"), encoding="utf-8") as fh:
            _library_meta[work_id] = json.load(fh)["translations"][0]
    meta = _library_meta[work_id]
    key = (work_id, family_id)
    if key not in _library_chunks:
        path = os.path.join(CONTENT_BASE, work_id, family_id, meta["file"])
        try:
            with open(path, encoding="utf-8") as fh:
                _library_chunks[key] = json.load(fh)["chunks"]
        except FileNotFoundError:
            _library_chunks[key] = []
    unit = art["citation_unit"]
    family = art["family_title"]
    if unit == "line":
        location = f"{family}, line {line}"
    elif family.lower().startswith("book"):
        location = f"{family}, chapter {line}" if work_id in ("herodotus", "thucydides") else f"{family}, section {line}"
    else:
        location = f"{family}, section {line}"
    entry = {"work_id": work_id, "family": family_id, "line": line,
             "text": None, "source": f"{meta['translator']}, {meta['year']}",
             "ref": f"{art['work_author']} · {art['work_title']}, {location}"}
    chunk = next((c for c in _library_chunks[key]
                  if c["start"] <= line <= c["end"]), None)
    if not chunk or not chunk.get("en"):
        return entry
    raw = clean(" ".join(chunk["en"].splitlines()))
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z“‘\"—])", raw)
    sentences = [s for s in sentences if s.strip()]
    if not sentences:
        return entry
    position = (line - chunk["start"]) / max(1, chunk["end"] - chunk["start"] + 1)
    chosen = min(len(sentences) - 1, int(position * len(sentences)))
    first = max(0, min(chosen - 1, len(sentences) - 3))
    entry["text"] = " ".join(sentences[first:first + 3])
    return entry


if __name__ == "__main__":
    data = build()
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    print(f"wrote {OUT}", file=sys.stderr)
