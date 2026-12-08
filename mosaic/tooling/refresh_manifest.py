#!/usr/bin/env python3
"""Refresh manifest/artworks.json from live repo content (post-dedupe main).

Rebuilds the mosaic inventory the way the original generate_mosaic.py did —
panels.json museum artifacts plus chapter-only plates, deduped through
image_plates[].artifact_id — but against the checkout named by SKALD_REPO_ROOT
(or the enclosing repo), with counts computed rather than pinned. Rights
checks stay fail-closed. The previous manifest is kept alongside as
artworks-<date>.bak.json.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image


def _find_repo_root() -> Path:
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
PACKAGE_ROOT = Path(os.environ["SKALD_MOSAIC_PACKAGE"])
ASSET_ROOT = REPO_ROOT / "core/src/main/assets"
CONTENT_ROOT = ASSET_ROOT / "content/odyssey"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_text(value: Any) -> str:
    return str(value or "").strip()


def short_license(value: str) -> str:
    folded = value.casefold()
    if "cc by" in folded and "cc0" not in folded:
        return "CC BY"
    if "cc0" in folded or "zero" in folded:
        return "CC0"
    if "public domain" in folded or "pd-" in folded:
        return "PD"
    return value[:18] or "RIGHTS"


def load_sidecar(asset: str) -> dict[str, Any]:
    sidecar_path = ASSET_ROOT / f"{asset}.meta.json"
    if not sidecar_path.is_file():
        raise RuntimeError(f"Missing rights sidecar: {sidecar_path}")
    sidecar = read_json(sidecar_path)
    if safe_text(sidecar.get("asset")) != asset:
        raise RuntimeError(f"Sidecar asset mismatch: {sidecar_path}")
    expected = safe_text(sidecar.get("checksum_sha256"))
    if not expected or expected != sha256(ASSET_ROOT / asset):
        raise RuntimeError(f"Checksum mismatch: {asset}")
    folded = safe_text(sidecar.get("license_id")).casefold()
    if folded == "vmfa-rr-2026-151":
        documentation = sidecar.get("licensed_documentation") or {}
        fields = ("designation", "title", "date", "medium", "dimensions", "collection_credit", "photo_credit")
        if (not asset.startswith("images/odyssey/vmfa/") or not asset.endswith(".webp")
                or sidecar.get("public_domain") is not False
                or sidecar.get("license_record") != "docs/legal/licences/vmfa-rr-2026-151/RR-2026-151_countersigned.pdf"
                or not all(safe_text(documentation.get(k)) for k in fields)
                or sidecar.get("transform", {}).get("crop") is not None):
            raise RuntimeError(f"Invalid licensed documentation: {asset}")
        return sidecar
    ad_safe = bool(sidecar.get("public_domain")) or (
        "cc by" in folded and "noncommercial" not in folded)
    if not ad_safe or any(t in folded for t in (
            "cc by-nc", "noncommercial", "permission only", "all rights reserved")):
        raise RuntimeError(f"Not ad-safe: {asset}")
    return sidecar


def image_dimensions(asset: str) -> tuple[int, int]:
    with Image.open(ASSET_ROOT / asset) as image:
        return image.size


def museum_panel() -> dict[str, Any]:
    panels = read_json(CONTENT_ROOT / "panels.json")
    matches = [p for p in panels["global"] if p.get("type") == "museum_artifacts"]
    if len(matches) != 1:
        raise RuntimeError("Expected exactly one museum_artifacts panel")
    return matches[0]


def load_inventory() -> list[dict[str, Any]]:
    works: list[dict[str, Any]] = []
    museum_by_id: dict[str, dict[str, Any]] = {}
    for museum_index, museum in enumerate(museum_panel()["payload"]["museums"]):
        for artifact_index, artifact in enumerate(museum["artifacts"]):
            artifact_id = safe_text(artifact.get("id"))
            asset = safe_text(artifact.get("thumbnail"))
            if artifact_id in museum_by_id:
                raise RuntimeError(f"Duplicate artifact id {artifact_id}")
            sidecar = load_sidecar(asset)
            width, height = image_dimensions(asset)
            work = {
                "id": artifact_id,
                "catalog_class": "museum-artifact",
                "asset": asset,
                "title": safe_text(artifact.get("title") or sidecar.get("title")),
                "creator": safe_text(artifact.get("artist") or sidecar.get("creator") or "Unknown maker"),
                "date": safe_text(artifact.get("date") or sidecar.get("date")),
                "medium": safe_text(artifact.get("medium")),
                "books": sorted({int(v) for v in artifact.get("books", [])}),
                "primary_book": None,
                "placements": [
                    {"book": int(r["book"]), "line": int(r["line"])}
                    for r in artifact.get("scene_refs", [])
                ],
                "museum_id": safe_text(museum.get("id")),
                "museum": safe_text(museum.get("name")),
                "museum_short": safe_text(museum.get("short_name") or museum.get("name")),
                "city": safe_text(museum.get("city")),
                "museum_order": museum_index,
                "artifact_order": artifact_index,
                "on_view": bool(artifact.get("on_view")),
                "gallery": safe_text(artifact.get("gallery")),
                "as_of": safe_text(museum.get("as_of")),
                "museum_url": safe_text(artifact.get("museum_url")),
                "credit": safe_text(artifact.get("credit")),
                "blurb": safe_text(artifact.get("blurb")),
                "license_id": safe_text(sidecar.get("license_id")),
                "license_url": safe_text(sidecar.get("license_url")),
                "license_short": short_license(safe_text(sidecar.get("license_id"))),
                "public_domain": bool(sidecar.get("public_domain")),
                "attribution": safe_text(artifact.get("attribution")),
                "source_provider": safe_text(sidecar.get("source_provider")),
                "file_page_url": safe_text(sidecar.get("file_page_url")),
                "rights_verified_at": safe_text(sidecar.get("rights_verified_at")),
                "checksum_sha256": safe_text(sidecar.get("checksum_sha256")),
                "asset_width": width,
                "asset_height": height,
            }
            work["primary_book"] = work["books"][0] if work["books"] else None
            works.append(work)
            museum_by_id[artifact_id] = work

    chapter_assets: dict[str, dict[str, Any]] = {}
    master_paths = sorted(CONTENT_ROOT.glob("odyssey-*/master.json"))
    if len(master_paths) != 24:
        raise RuntimeError(f"Expected 24 masters, got {len(master_paths)}")
    for master_path in master_paths:
        master = read_json(master_path)
        book = int(master_path.parent.name.split("-")[1])
        for plate in master.get("image_plates", []):
            caption = plate.get("caption") or {}
            placement = {
                "book": book,
                "line": int(plate.get("line_anchor") or 0),
                "plate_id": safe_text(plate.get("id")),
                "caption": safe_text(caption.get("parent_note")),
            }
            artifact_id = safe_text(plate.get("artifact_id"))
            if artifact_id:
                target = museum_by_id.get(artifact_id)
                if target is None:
                    raise RuntimeError(f"Plate links unknown artifact {artifact_id}")
                target["placements"].append(placement)
                target["books"] = sorted({*target["books"], book})
                if target["primary_book"] is None:
                    target["primary_book"] = book
                continue
            asset = safe_text(plate.get("asset"))
            if asset in chapter_assets:
                entry = chapter_assets[asset]
                entry["placements"].append(placement)
                entry["books"] = sorted({*entry["books"], book})
                continue
            sidecar = load_sidecar(asset)
            width, height = image_dimensions(asset)
            chapter_assets[asset] = {
                "id": safe_text(plate.get("id")) or Path(asset).stem,
                "catalog_class": "chapter-only-plate",
                "asset": asset,
                "title": safe_text(caption.get("plate_title") or sidecar.get("title") or Path(asset).stem),
                "creator": safe_text(sidecar.get("creator") or caption.get("artist_year") or "Unknown maker"),
                "date": safe_text(sidecar.get("date")),
                "medium": "",
                "books": [book],
                "primary_book": book,
                "placements": [placement],
                "museum_id": "",
                "museum": "",
                "museum_short": "Chapter plate",
                "city": "",
                "museum_order": 999,
                "artifact_order": 999,
                "on_view": False,
                "gallery": "",
                "as_of": "",
                "museum_url": "",
                "credit": "",
                "blurb": safe_text(caption.get("parent_note")),
                "license_id": safe_text(sidecar.get("license_id")),
                "license_url": safe_text(sidecar.get("license_url")),
                "license_short": short_license(safe_text(sidecar.get("license_id"))),
                "public_domain": bool(sidecar.get("public_domain")),
                "attribution": "",
                "source_provider": safe_text(sidecar.get("source_provider")),
                "file_page_url": safe_text(sidecar.get("file_page_url")),
                "rights_verified_at": safe_text(sidecar.get("rights_verified_at")),
                "checksum_sha256": safe_text(sidecar.get("checksum_sha256")),
                "asset_width": width,
                "asset_height": height,
            }
    works.extend(chapter_assets.values())

    def earliest(work: dict[str, Any]) -> tuple[int, int]:
        anchored = [(int(p["book"]), int(p.get("line") or 9999))
                    for p in work["placements"] if int(p.get("book") or 0) > 0]
        if anchored:
            return min(anchored)
        if work["books"]:
            return (min(work["books"]), 9999)
        return (99, 9999)

    works.sort(key=lambda w: (*earliest(w), w["museum_order"], w["title"].casefold(), w["id"]))
    baseline_ids = read_json(Path(__file__).parent / "odyssey-baseline-ids.json")
    baseline_set = set(baseline_ids)
    by_id = {w["id"]: w for w in works}
    for old_id in baseline_ids:
        if old_id in by_id:
            continue
        matches = [w for w in works if w["id"].endswith("-" + old_id)]
        if len(matches) != 1:
            raise RuntimeError(f"Cannot resolve retained Odyssey id: {old_id}")
        by_id[old_id] = dict(matches[0], id=old_id)
    retained = [by_id[old_id] for old_id in baseline_ids]
    retained_assets = {w["asset"] for w in retained}
    additions = [w for w in works if w["asset"] not in retained_assets]
    works = retained
    if len(works) != 252 or len(baseline_set) != 252:
        raise RuntimeError("Odyssey baseline must have 252 distinct artworks")
    works.extend(additions)
    for work in works:
        sidecar = load_sidecar(work["asset"])
        if sidecar.get("licensed_documentation"):
            work.update(licensed_documentation=sidecar["licensed_documentation"],
                        title=sidecar.get("plate_title", sidecar["title"]), license_short="Licensed photograph",
                        museum=sidecar["licensed_documentation"]["collection_credit"].split(".", 1)[0])
    for index, work in enumerate(works, start=1):
        work["mosaic_index"] = index
        book, line = earliest(work)
        work["earliest_location"] = {
            "book": book if book <= 24 else None,
            "line": line if book <= 24 else None,
        }
    return works + load_library_inventory(len(works), {w["asset"] for w in works},
                                           {w.get("source_key") for w in works if w.get("source_key")})


SHELF_ORDER = {name: index for index, name in enumerate(
    ("epic", "drama", "history", "philosophy", "lyric"))}


def load_library_inventory(offset: int, retained_assets=None, retained_sources=None) -> list[dict[str, Any]]:
    library = [w for w in read_json(ASSET_ROOT / "content/works.json")["works"]
               if w.get("shelf") in SHELF_ORDER and w["id"] != "odyssey"]
    library.sort(key=lambda w: (SHELF_ORDER[w["shelf"]],
                                w["author_born"], w.get("shelf_rank") or 0, w["id"]))
    if len(library) != 16:
        raise RuntimeError(f"Expected 16 Greek library works, got {len(library)}")
    result: list[dict[str, Any]] = []
    ids: set[str] = set()
    assets: set[str] = set(retained_assets or [])
    sources: set[str] = set(retained_sources or [])
    for work in library:
        work_id = work["id"]
        family_root = ASSET_ROOT / "content" / work_id
        families = read_json(family_root / "families.json")["families"]
        families.sort(key=lambda f: (f["sort_key"], f["id"]))
        for family in families:
            master = read_json(family_root / family["id"] / "master.json")
            for plate in sorted(master.get("image_plates", []),
                                key=lambda p: (int(p["line_anchor"]), p["id"])):
                asset = safe_text(plate.get("asset"))
                plate_id = safe_text(plate.get("id"))
                if not asset or not plate_id or plate_id in ids:
                    raise RuntimeError(f"Missing or duplicate library plate: {work_id}/{plate_id}/{asset}")
                if asset in assets:
                    continue
                sidecar = load_sidecar(asset)
                license_id = safe_text(sidecar.get("license_id"))
                if short_license(license_id) not in {"PD", "CC0", "CC BY"} and not sidecar.get("licensed_documentation"):
                    raise RuntimeError(f"Library plate is not PD or CC0: {asset}: {license_id}")
                source_key = safe_text(sidecar.get("source_key") or sidecar.get("file_page_url"))
                source_key = source_key or (asset if sidecar.get("licensed_documentation") else "")
                if not source_key:
                    raise RuntimeError(f"Missing library museum object: {asset}")
                if source_key in sources:
                    continue
                ids.add(plate_id)
                assets.add(asset)
                sources.add(source_key)
                caption = plate.get("caption") or {}
                width, height = image_dimensions(asset)
                result.append({
                    "id": plate_id, "catalog_class": "library-plate", "asset": asset,
                    "work_id": work_id, "work_title": work["title"],
                    "work_author": work["author"], "shelf": work["shelf"],
                    "citation_unit": work["citation_unit"],
                    "family_id": family["id"], "family_title": family["title"],
                    "family_sort": family["sort_key"], "line_anchor": int(plate["line_anchor"]),
                    "title": safe_text(sidecar.get("plate_title") or sidecar.get("title")),
                    "licensed_documentation": sidecar.get("licensed_documentation"),
                    "creator": safe_text(sidecar.get("creator")),
                    "date": safe_text(sidecar.get("date")),
                    "medium": "", "books": [], "primary_book": None,
                    "placements": [{"family": family["id"], "line": int(plate["line_anchor"]),
                                    "plate_id": plate_id, "caption": safe_text(caption.get("parent_note"))}],
                    "museum_id": "", "museum": (sidecar.get("licensed_documentation") or {}).get("collection_credit", "").split(".", 1)[0], "museum_short": "",
                    "city": "", "museum_order": 999, "artifact_order": 999,
                    "on_view": False, "gallery": "", "as_of": "",
                    "museum_url": "", "credit": safe_text(caption.get("source")),
                    "blurb": safe_text(caption.get("parent_note")),
                    "license_id": license_id, "license_url": safe_text(sidecar.get("license_url")),
                    "license_short": "Licensed photograph" if sidecar.get("licensed_documentation") else short_license(license_id),
                    "public_domain": bool(sidecar.get("public_domain")),
                    "attribution": "", "source_provider": safe_text(sidecar.get("source_provider")),
                    "file_page_url": safe_text(sidecar.get("file_page_url")),
                    "rights_verified_at": safe_text(sidecar.get("rights_verified_at")),
                    "checksum_sha256": safe_text(sidecar.get("checksum_sha256")),
                    "source_key": source_key, "asset_width": width, "asset_height": height,
                    "mosaic_index": offset + len(result) + 1,
                })
    return result


def main() -> None:
    works = load_inventory()
    commit = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"],
        check=True, capture_output=True, text=True).stdout.strip()
    manifest_dir = PACKAGE_ROOT / "manifest"
    current = manifest_dir / "artworks.json"
    backup = manifest_dir / "artworks-2026-07-28.bak.json"
    if current.is_file() and not backup.is_file():
        backup.write_bytes(current.read_bytes())

    identity = hashlib.sha256(("\n".join(sorted(
        (f"artifact:{w['id']}" if w["catalog_class"] == "museum-artifact"
         else f"asset:{w['asset']}") for w in works)) + "\n").encode()).hexdigest()
    counts = {
        "museum_artifacts": sum(w["catalog_class"] == "museum-artifact" for w in works),
        "chapter_only_historical_plates": sum(w["catalog_class"] == "chapter-only-plate" for w in works),
        "library_plates": sum(w["catalog_class"] == "library-plate" for w in works),
        "total_distinct_live_non_ai_historical_art": len(works),
        "excluded": ["generated scene sketches", "location photography",
                     "artifact-linked chapter alternates", "unreferenced image files"],
    }
    current.write_text(json.dumps({
        "schema_version": 1,
        "generated_from_commit": commit,
        "identity_set_sha256": identity,
        "scope": counts,
        "artworks": works,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    cc_by = [w for w in works if w["license_short"] == "CC BY"]
    print(f"manifest refreshed from {commit[:9]}: {len(works)} works "
          f"({counts['museum_artifacts']} artifacts + {counts['chapter_only_historical_plates']} plates), "
          f"{sum(w['on_view'] for w in works)} on view, CC BY: {[w['id'] for w in cc_by]}")


if __name__ == "__main__":
    main()
