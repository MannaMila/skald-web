#!/usr/bin/env python3
"""Manifest and group access shared by the timeline renderer."""
import json
import math
import os
import re
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

PKG = Path(os.environ["SKALD_MOSAIC_PACKAGE"])
SRC = Path(os.environ.get('SKALD_REPO_ROOT','/Volumes/Dev/Code/skald-mosaic-src'))/'core/src/main/assets'
HERE = Path(__file__).parent
MAP = json.loads((PKG/'mosaic/viewer/mosaic-map-v2.json').read_text())
MANIFEST = json.loads((PKG/'manifest/artworks.json').read_text())
ASSETS = {a['id']:a for a in MANIFEST['artworks']}
FONT = Path(os.environ.get('SKALD_REPO_ROOT','/Volumes/Dev/Code/skald-mosaic-src'))/'core/src/commonMain/composeResources/font'
SHELF_ORDER = ['epic','drama','history','philosophy','lyric']
SHORT = {'homeric-hymns':'Homeric Hymns','hesiod':'Hesiod','aeschylus':'Aeschylus',
         'sophocles':'Sophocles','euripides':'Euripides','herodotus':'Herodotus',
         'thucydides':'Thucydides','plato':'Plato · Dialogues','plato-republic':'Plato · Republic',
         'aristotle-ethics':'Ethics','aristotle-politics':'Politics',
         'aristotle-rhetoric':'Rhetoric','aristotle-poetics':'Poetics','epicurus':'Epicurus',
         'sappho':'Sappho'}

def asset_path(a):
    p = SRC/a['asset']
    if not p.is_file(): p = PKG/'sources/asset-cache'/a['asset']
    if not p.is_file(): raise FileNotFoundError(p)
    return p

def items(g):
    if g.get('book'):
        return [a for a in MAP['artworks'] if a.get('book') == g['book'] and not a.get('work_id')]
    if g.get('work_id') == 'iliad':
        return [a for a in MAP['artworks'] if a.get('family_id') == g['family_id']]
    if g.get('work_id'):
        return [a for a in MAP['artworks'] if a.get('work_id') == g['work_id']]
    return [a for a in MAP['artworks'] if not a.get('book') and not a.get('work_id')]

def roman(n):
    parts = ((10, 'X'), (9, 'IX'), (5, 'V'), (4, 'IV'), (1, 'I'))
    out = ''
    for value, symbol in parts:
        while n >= value:
            out += symbol
            n -= value
    return out

def label_for(g, ring):
    if ring == 'catalog': return 'MUSEUM CATALOG'
    if ring == 'odyssey': return g['roman']
    if ring == 'iliad':
        match = re.search(r'^iliad-\d+-book-(\d+)$', g['family_id'])
        if not match: raise ValueError('Unnumbered Iliad family: ' + str(g['family_id']))
        return roman(int(match.group(1)))
    return SHORT[g['work_id']]
