import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image

HERE = Path(__file__).parent
os.environ.setdefault('SKALD_MOSAIC_PACKAGE', tempfile.gettempdir())
os.environ.setdefault('SKALD_REPO_ROOT', '/Volumes/Dev/Code/skald-dec')


def module(name):
    spec = importlib.util.spec_from_file_location(name, HERE / (name + '.py'))
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


class LicensedArtworkTests(unittest.TestCase):
    def test_licensed_sidecar_is_validated_and_other_restricted_images_fail_closed(self):
        refresh = module('refresh_manifest')
        asset = 'images/odyssey/vmfa/60-45-d1.webp'
        sidecar = refresh.load_sidecar(asset)
        self.assertEqual(sidecar['licensed_documentation']['photo_credit'],
                         'Photo: Travis Fullerton © Virginia Museum of Fine Arts')
        with patch.object(refresh, 'sha256', return_value='wrong'):
            with self.assertRaisesRegex(RuntimeError, 'Checksum'):
                refresh.load_sidecar(asset)
        for update in ({'license_id': 'permission only'}, {'licensed_documentation': {}},
                       {'asset': 'images/other.webp'}, {'public_domain': True}):
            invalid = dict(sidecar, **update)
            with patch.object(refresh, 'read_json', return_value=invalid):
                with self.assertRaises(RuntimeError):
                    refresh.load_sidecar(asset)

    def test_licensed_tile_keeps_every_edge_without_overlay_or_upsampling(self):
        generate = module('generate_mosaic_v2')
        source = Image.new('RGB', (79, 131), '#ffc800')
        source.putpixel((0, 0), (255, 0, 0))
        source.putpixel((78, 130), (0, 255, 0))
        work = {'asset': 'licensed.webp', 'licensed_documentation': {'title': 'Test'}}
        with patch.object(generate, 'open_rgb', return_value=source), \
                patch.object(generate, 'resolve_asset', return_value=Path('licensed.webp')):
            tile = generate.draw_art_tile(work)
        x, y = (generate.CELL - 79) // 2, (generate.CELL - 131) // 2
        self.assertEqual(tile.getpixel((x, y)), (255, 0, 0))
        self.assertEqual(tile.getpixel((x + 78, y + 130)), (0, 255, 0))
        self.assertEqual(tile.getpixel((x - 1, y)), tile.getpixel((0, 0)))

    def test_pyramid_background_removes_licensed_pixels_before_source_tiles_are_repainted(self):
        licensed = module('licensed_images')
        source = Image.new('RGB', (30, 20), '#ff0000')
        layout = [{'pics': [{'id': 'licensed', 'cell_x': 0, 'cell_y': 0, 'cell_w': 10, 'cell_h': 20},
                            {'id': 'public', 'cell_x': 20, 'cell_y': 0, 'cell_w': 10, 'cell_h': 20}]}]
        assets = {'licensed': {'licensed_documentation': {'title': 'Test'}}, 'public': {}}
        safe = licensed.unlicensed_wall(source, layout, assets, '#000000')
        self.assertEqual(safe.getpixel((0, 0)), (0, 0, 0))
        self.assertEqual(safe.getpixel((10, 19)), (0, 0, 0))
        self.assertEqual(safe.getpixel((20, 10)), (255, 0, 0))
        self.assertEqual(source.getpixel((0, 0)), (255, 0, 0))

    def test_inventory_keeps_all_eleven_licensed_photographs_with_exact_documentation(self):
        refresh = module('refresh_manifest')
        works = refresh.load_inventory()
        licensed = [w for w in works if w.get('licensed_documentation')]
        self.assertEqual(len(licensed), 11)
        self.assertEqual(len({w['asset'] for w in licensed}), 11)
        for work in licensed:
            sidecar = refresh.load_sidecar(work['asset'])
            self.assertEqual(work['licensed_documentation'], sidecar['licensed_documentation'])
            self.assertEqual(work['title'], sidecar.get('plate_title', sidecar['title']))
        self.assertEqual(sum('(detail)' in w['title'] for w in licensed), 3)
        self.assertEqual(len({w['id'] for w in works}), len(works))
        self.assertEqual(len({w['asset'] for w in works}), len(works))


if __name__ == '__main__':
    unittest.main()
