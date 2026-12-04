"""Bounded JPEG pyramid for any mosaic canvas and arrangement."""
import math
import json
from pathlib import Path
from PIL import Image, ImageOps


def write_pyramid(master: Image.Image, tile_dir: Path, max_sides: tuple[int, ...]) -> list[dict]:
    """Return tile bounds in the original canvas coordinate system."""
    tile_dir.mkdir(parents=True, exist_ok=True)
    for old in tile_dir.glob('*.jpg'):
        old.unlink()
    width, height = master.size
    tiles = []
    sizes = []
    for side in max_sides:
        factor = min(1.0, side / max(width, height))
        size = (max(1, round(width * factor)), max(1, round(height * factor)))
        if size not in sizes:
            sizes.append(size)
    for level, (level_width, level_height) in enumerate(sizes, 1):
        level_image = master if (level_width, level_height) == master.size else master.resize(
            (level_width, level_height), Image.Resampling.LANCZOS)
        for row in range(math.ceil(level_height / 512)):
            for col in range(math.ceil(level_width / 512)):
                left = max(0, col * 512 - 2)
                top = max(0, row * 512 - 2)
                right = min(level_width, (col + 1) * 512 + 2)
                bottom = min(level_height, (row + 1) * 512 + 2)
                name = f'l{level}-{col}-{row}.jpg'
                level_image.crop((left, top, right, bottom)).save(
                    tile_dir / name, 'JPEG', quality=82, subsampling=2)
                tiles.append({
                    'path': 'tiles-v2/' + name, 'level': level,
                    'density': level_width / width,
                    'x': left * width / level_width, 'y': top * height / level_height,
                    'width': (right - left) * width / level_width,
                    'height': (bottom - top) * height / level_height,
                })
        if level_image is not master:
            level_image.close()
    return tiles


def write_art_assets(manifest_path: Path, source_root: Path, cache_root: Path,
                     art_dir: Path) -> None:
    """Panel images are independent of mosaic tile seams and arrangement."""
    art_dir.mkdir(parents=True, exist_ok=True)
    for artwork in json.loads(manifest_path.read_text())['artworks']:
        source = source_root / artwork['asset']
        if not source.is_file():
            source = cache_root / artwork['asset']
        if not source.is_file():
            raise FileNotFoundError(source)
        with Image.open(source) as opened:
            image = ImageOps.exif_transpose(opened).convert('RGB')
            image.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
            image.save(art_dir / (artwork['id'] + '.webp'), 'WEBP', quality=78, method=3)
