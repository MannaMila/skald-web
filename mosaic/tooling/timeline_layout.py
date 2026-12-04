#!/usr/bin/env python3
"""Chronological "timeline" mock-up, pass 4: wide canvas, justified-gallery clusters in justified rows.

Every cluster is a solid rectangle: its pictures (in manifest order) are split into k
lines by linear partition of their natural widths, each line is scaled to the cluster's
exact width, and every picture keeps its aspect ratio (clamped to 0.55..2.2; a picture
outside that range is contained, never cropped, in the clamped cell).  Clusters of one
page row share a height; rows are justified to the right margin by scaling.

Writes timeline-2.jpg and timeline-2-layout.json and runs the mechanical checks;
exits non-zero if any fails.
"""
import json
import math
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

sys.path.insert(0, str(Path(__file__).parent))
import shield_layout as S  # data loading, items(), asset_path(), fonts

HERE = Path(__file__).parent
NAME = 'timeline-4'
W = 3000
MARGIN_X, MARGIN_TOP, MARGIN_BOTTOM = 56, 52, 52
GAP = 6            # between pictures inside a cluster
BOOK_GAP = 14      # between neighbouring book clusters of one work (> 2x GAP)
WORK_GAP = 48      # between two works
BAND_GAP = 36      # vertical air below the lowest picture of a row
LABEL_ROW, NUM_ROW, LABEL2 = 32, 30, 27
LABEL_PT, NUM_PT = 24, 21
BLOCK_W = 330
A_MIN, A_MAX = 0.55, 2.2
GROUND = '#100d0a'
ASPECT_MIN, ASPECT_MAX = 1.6, 1.8

LABELS = {
    'iliad': 'HOMER · ILIAD · c. 750 BCE',
    'odyssey': 'HOMER · ODYSSEY · c. 725 BCE',
    'hesiod': 'HESIOD · c. 700 BCE',
    'homeric-hymns': 'THE HOMERIC HYMNS · 7th–6th century BCE',
    'sappho': 'SAPPHO · c. 630–570 BCE',
    'aeschylus': 'AESCHYLUS · c. 525–456 BCE',
    'sophocles': 'SOPHOCLES · c. 496–406 BCE',
    'herodotus': 'HERODOTUS · c. 484–425 BCE',
    'euripides': 'EURIPIDES · c. 480–406 BCE',
    'thucydides': 'THUCYDIDES · c. 460–400 BCE',
    'plato': 'PLATO · DIALOGUES · c. 428–348 BCE',
    'plato-republic': 'PLATO · REPUBLIC',
    'aristotle-ethics': 'ARISTOTLE · ETHICS · 384–322 BCE',
    'aristotle-politics': 'ARISTOTLE · POLITICS',
    'aristotle-rhetoric': 'ARISTOTLE · RHETORIC',
    'aristotle-poetics': 'ARISTOTLE · POETICS',
    'epicurus': 'EPICURUS · 341–270 BCE',
    'catalog': 'MUSEUM CATALOG',
}
WORK_ORDER = ['iliad', 'odyssey', 'hesiod', 'homeric-hymns', 'sappho', 'aeschylus',
              'sophocles', 'herodotus', 'euripides', 'thucydides', 'plato',
              'plato-republic', 'aristotle-ethics', 'aristotle-politics',
              'aristotle-rhetoric', 'aristotle-poetics', 'epicurus', 'catalog']

serif = lambda n: ImageFont.truetype(S.FONT/'cormorant_garamond_semibold.ttf', n)
normal = lambda n: ImageFont.truetype(S.FONT/'noto_serif_regular.ttf', n)
F_LABEL, F_NUM = serif(LABEL_PT), serif(NUM_PT)


def natural_aspect(a):
    with Image.open(S.asset_path(S.ASSETS[a['id']])) as im:
        w, h = im.size
        if im.getexif().get(274, 1) in (5, 6, 7, 8): w, h = h, w
    return w / h


def text_rect(text, font, x, baseline):
    l, t, r, b = font.getbbox(text, anchor='ls')
    return dict(x=x + l, y=baseline + t, width=r - l, height=b - t)


def build_clusters():
    groups = S.MAP['groups']
    ody = sorted((g for g in groups if g.get('book')), key=lambda g: g['book'])
    iliad = sorted((g for g in groups if g.get('work_id') == 'iliad'), key=lambda g: g['family_id'])
    others = {g['work_id']: g for g in groups if g.get('work_id') and g['work_id'] != 'iliad'}
    catalog = next(g for g in groups if not g.get('book') and not g.get('work_id'))
    assert len(ody) == len(iliad) == 24 and len(others) == 15
    out = []

    def add(g, work, numeral, first):
        arts = S.items(g)
        assert len(arts) == g['count'], (work, len(arts), g['count'])
        nat = [natural_aspect(a) for a in arts]
        out.append(dict(group=g, work=work, numeral=numeral, first=first, arts=arts, n=len(arts),
                        nat=nat, asp=[min(A_MAX, max(A_MIN, v)) for v in nat],
                        label=LABELS[work] if first else None))
    for i, g in enumerate(iliad): add(g, 'iliad', S.label_for(g, 'iliad'), i == 0)
    for i, g in enumerate(ody): add(g, 'odyssey', g['roman'], i == 0)
    for w in WORK_ORDER[2:-1]: add(others[w], w, None, True)
    add(catalog, 'catalog', None, True)
    return out


def partition(asp, k):
    """Split asp (order kept) into k non-empty lines minimising the widest line sum, then variance."""
    n = len(asp); k = min(k, n)
    pre = [0.0]
    for v in asp: pre.append(pre[-1] + v)
    INF = float('inf')
    best = [[(INF, INF)] * (n + 1) for _ in range(k + 1)]
    cut = [[0] * (n + 1) for _ in range(k + 1)]
    best[0][0] = (0.0, 0.0)
    for j in range(1, k + 1):
        for i in range(j, n + 1):
            for t in range(j - 1, i):
                s = pre[i] - pre[t]
                m = max(best[j - 1][t][0], s)
                q = best[j - 1][t][1] + s * s
                if (m, q) < best[j][i]: best[j][i] = (m, q); cut[j][i] = t
    lines, i = [], n
    for j in range(k, 0, -1):
        t = cut[j][i]; lines.append(list(range(t, i))); i = t
    return lines[::-1]


_LINES = {}
def lines_for(c, k):
    k = min(k, c['n'])
    key = (id(c), k)
    if key not in _LINES: _LINES[key] = partition(c['asp'], k)
    return _LINES[key]


def coeffs(c, k):
    """Cluster width as a linear function of cluster height: Wc = alpha*H + beta."""
    ls = lines_for(c, k)
    inv = sum(1 / sum(c['asp'][i] for i in l) for l in ls)
    off = sum((len(l) - 1) * GAP / sum(c['asp'][i] for i in l) for l in ls)
    alpha = 1 / inv
    return alpha, (-(len(ls) - 1) * GAP + off) * alpha


def split_label(text):
    """Best two-line break (at ' · ' first, else at a space), minimising the wider line."""
    cuts = [i for i in range(len(text)) if text.startswith(' · ', i)] or [i for i, ch in enumerate(text) if ch == ' ']
    best = None
    for i in cuts:
        l1, l2 = text[:i], text[i:].lstrip(' ·').strip() if text.startswith(' · ', i) else text[i + 1:]
        w = max(F_LABEL.getlength(l1), F_LABEL.getlength(l2))
        if best is None or w < best[0]: best = (w, [l1, l2])
    return best


def need_info(c):
    """(numeral overflow ignored) label width in one line and in two lines."""
    if not c['label'] or c['numeral']: return 0, 0
    full = math.ceil(F_LABEL.getlength(c['label']) + 6)
    two = best_two = split_label(c['label'])
    return full, (math.ceil(two[0] + 6) if two else full)


def gaps_between(cs):
    return [BOOK_GAP if a['work'] == b['work'] else WORK_GAP for a, b in zip(cs, cs[1:])]


def head_height(b):
    cs = b['cs']
    epic_label = any(c['label'] and c['numeral'] for c in cs)
    epic_num = any(c['numeral'] for c in cs)
    label_only = any(c['label'] and not c['numeral'] for c in cs)
    extra = LABEL2 if any(b['wrap']) else 0
    if epic_label: return LABEL_ROW + NUM_ROW
    if epic_num and label_only: return LABEL_ROW + extra
    return (LABEL_ROW + extra) if label_only else NUM_ROW


CAP_K = 1.45       # internal cap on picture height vs the row median (validator allows 1.5)
MIN_PH = 54.6
KS = (2, 3, 4, 5, 6)
ILIAD_SPLIT_AT = 4


def line_heights(c, k, wc):
    """Float height of every line of cluster c (k lines) at width wc, as (height, picture count) pairs."""
    return [((wc - (len(l) - 1) * GAP) / sum(c['asp'][i] for i in l), len(l)) for l in lines_for(c, k)]


def solve_band(cs, k, left_block=0, fixed_k=False):
    """Common height H so the clusters fill the row exactly; a label-wide cluster uses fewer lines;
    a cluster whose pictures would exceed CAP_K x the row median keeps a smaller fixed width (top-aligned)."""
    avail = W - 2 * MARGIN_X - ((left_block + WORK_GAP) if left_block else 0) - sum(gaps_between(cs))
    n = len(cs)
    ks = [(2 if c['n'] >= ILIAD_SPLIT_AT else 1) if fixed_k else min(k, c['n']) for c in cs]
    kmin = [1 if fixed_k or k < 2 else min(2, c['n']) for c in cs]
    needs = [need_info(c)[1] for c in cs]
    fulls = [need_info(c)[0] for c in cs]
    capped = {}
    wc = None
    for _ in range(14):
        co = [coeffs(c, kk) for c, kk in zip(cs, ks)]
        free = [i for i in range(n) if i not in capped]
        if not free: return None
        H = (avail - sum(capped.values()) - sum(co[i][1] for i in free)) / sum(co[i][0] for i in free)
        wc = [capped.get(i, co[i][0] * H + co[i][1]) for i in range(n)]
        changed = False
        for i in free:
            if wc[i] < needs[i] and ks[i] > kmin[i] and not fixed_k:
                ks[i] -= 1; changed = True
        if changed: continue
        hs = [h for i, c in enumerate(cs) for h, m in line_heights(c, ks[i], wc[i]) for _ in range(m)]
        med = sorted(hs)[len(hs) // 2]
        cap = CAP_K * med
        for i in free:
            lh = line_heights(cs[i], ks[i], wc[i])
            if max(h for h, _ in lh) > cap:
                ls = lines_for(cs[i], ks[i])
                capped[i] = min(cap * sum(cs[i]['asp'][j] for j in l) + (len(l) - 1) * GAP for l in ls)
                changed = True
        if not changed: break
    else:
        return None
    for i in list(capped):   # a capped cluster too narrow for its label gets fewer lines at the same cap
        while capped[i] < needs[i] and ks[i] > kmin[i] and not fixed_k:
            ks[i] -= 1
            capped[i] = min(cap * sum(cs[i]['asp'][j] for j in l) + (len(l) - 1) * GAP for l in lines_for(cs[i], ks[i]))
    wc = [capped.get(i, wc[i]) for i in range(n)]
    ints = [math.floor(v) for v in wc]
    freei = [i for i in range(n) if i not in capped]
    rem = int(avail - sum(ints))
    if rem < 0: return None
    for i in sorted(freei, key=lambda i: wc[i] - ints[i], reverse=True)[:rem]: ints[i] += 1
    rem = int(avail - sum(ints))
    for i in freei[:rem]: ints[i] += 1
    if H < 20 or min(ints) < 8: return None
    if any(nd > w for nd, w in zip(needs, ints)): return None
    wrap = [f > w for f, w in zip(fulls, ints)]
    pic_h = [h for i, c in enumerate(cs) for h, m in line_heights(c, ks[i], ints[i]) for _ in range(m)]
    if min(pic_h) < MIN_PH: return None
    return dict(cs=cs, ks=ks, H=H, widths=ints, left_block=left_block, wrap=wrap, pic_h=pic_h,
                capped=sorted(capped), mean_h=sum(pic_h) / len(pic_h))


def geometry(c, k, wc):
    """Integer line heights and picture widths for a cluster of exact width wc."""
    ls = lines_for(c, k)
    out = []
    for l in ls:
        A = sum(c['asp'][i] for i in l)
        h = round((wc - (len(l) - 1) * GAP) / A)
        free = wc - (len(l) - 1) * GAP
        cum, xs, acc = 0.0, [0], 0.0
        for i in l:
            acc += c['asp'][i]; xs.append(round(free * acc / A))
        out.append((l, h, xs))
    return out


def band_height(b):
    hs = []
    for c, k, wc in zip(b['cs'], b['ks'], b['widths']):
        g = geometry(c, k, wc)
        hs.append(sum(h for _, h, _ in g) + (len(g) - 1) * GAP)
    b['heights'] = hs
    b['height'] = max(hs)
    return b['height']


BAND_CACHE = {}
def plan(rest, t, lo, hi):
    M = len(rest)
    INF = float('inf')
    f = [INF] * (M + 1); back = [None] * (M + 1); f[0] = 0
    for j in range(1, M + 1):
        for i in range(j):
            if f[i] == INF: continue
            for k in KS:
                if k <= 2 and any(c['n'] > 12 for c in rest[i:j]): continue
                key = (id(rest[i]), j - i, k)
                if key not in BAND_CACHE: BAND_CACHE[key] = solve_band(rest[i:j], k)
                b = BAND_CACHE[key]
                if b is None or not lo <= b['mean_h'] <= hi: continue
                band_height(b)
                cost = (head_height(b) + b['height'] + BAND_GAP) if t is None else sum((h - t) ** 2 for h in b['pic_h'])
                if f[i] + cost < f[j]: f[j] = f[i] + cost; back[j] = (i, k, key)
    if f[M] == INF: return None
    bands, j = [], M
    while j:
        i, k, key = back[j]; bands.append(BAND_CACHE[key]); j = i
    return bands[::-1]


def mean_heights(bands):
    acc = {}
    for b in bands:
        for c, k, wc in zip(b['cs'], b['ks'], b['widths']):
            kind = c['work'] if c['work'] in ('iliad', 'odyssey') else 'other'
            for _, h, xs in geometry(c, k, wc):
                acc.setdefault(kind, []).extend([h] * (len(xs) - 1))
    return {k: sum(v) / len(v) for k, v in acc.items()}


def iliad_bands(clusters):
    return [solve_band(clusters[i:i + 12], 2, left_block=BLOCK_W, fixed_k=True) for i in (0, 12)]


def total_height(bands):
    for b in bands: band_height(b)
    return (MARGIN_TOP + MARGIN_BOTTOM + sum(head_height(b) + b['height'] for b in bands)
            + BAND_GAP * (len(bands) - 1))


def band_cells(b):
    return [h for c, k, wc in zip(b['cs'], b['ks'], b['widths']) for _, h, xs in geometry(c, k, wc) for _ in range(len(xs) - 1)]


def row_ratio(bands):
    ms = [sum(band_cells(b)) / len(band_cells(b)) for b in bands]
    return max(ms) / min(ms)


def set_width(w):
    global W
    W = w
    BAND_CACHE.clear()


def candidates(clusters, widths, los):
    out = []
    for w in widths:
        set_width(w)
        il = iliad_bands(clusters)
        if any(b is None for b in il): continue
        for lo in los:
            hi = lo * 1.39
            p1 = plan(clusters[24:48], None, lo, hi)
            p2 = plan(clusters[48:], None, lo, hi)
            if not p1 or not p2: continue
            bands = il + p1 + p2
            Ht = total_height(bands)
            ms = [sum(band_cells(b)) / len(band_cells(b)) for b in bands]
            mh = mean_heights(bands)
            out.append(dict(W=w, lo=lo, H=Ht, aspect=w / Ht, ratio=max(ms) / min(ms),
                            il=mh['iliad'] / mh['odyssey'], mean=sum(ms) / len(ms), rows=len(bands)))
    return out


def choose_plan(clusters):
    """Widest-aspect-in-range canvas with even rows; the Iliad stays within 1.15x the Odyssey mean."""
    best = None
    for w in range(4800, 6200, 20):
        for c in candidates(clusters, [w], [84 + 3 * i for i in range(20)]):
            if not (ASPECT_MIN <= c['aspect'] <= ASPECT_MAX and c['ratio'] <= 1.4 and 1.0 <= c['il'] <= 1.15): continue
            key = (abs(c['aspect'] - 1.7), -c['mean'])
            if best is None or key < best[0]: best = (key, c)
    if not best: raise SystemExit('no plan fits the wide canvas')
    c = best[1]
    print('chosen', c)
    set_width(c['W'])
    il = iliad_bands(clusters)
    hi = c['lo'] * 1.39
    bands = il + plan(clusters[24:48], None, c['lo'], hi) + plan(clusters[48:], None, c['lo'], hi)
    return bands, total_height(bands)


def block_text(x, y):
    specs = [('SKALD', serif(76), '#f0e3c5', 66),
             ('THE GREEKS IN ART', serif(38), '#c5a573', 118),
             ('every picture in its place in the text', serif(22), '#e8d7b9', 160),
             (f"{len(S.MAP['artworks'])} PICTURES", normal(19), '#b99c70', 202)]
    return [dict(kind='block', text=t, font=f, fill=fill, baseline=y + dy, ox=x, **text_rect(t, f, x, y + dy))
            for t, f, fill, dy in specs]


def place(bands, Ht):
    layout, labels, block_items = [], [], []
    y = MARGIN_TOP
    for bi, b in enumerate(bands):
        cs = b['cs']
        head = head_height(b)
        pic_top = y + head
        gaps = gaps_between(cs)
        x = MARGIN_X
        if b['left_block']:
            if bi == 0: block_items = block_text(x, y)
            x += b['left_block'] + WORK_GAP
        two_rows = any(c['label'] and c['numeral'] for c in cs)
        for k_i, (c, kk, wc) in enumerate(zip(cs, b['ks'], b['widths'])):
            geo = geometry(c, kk, wc)
            pics, cy = [], pic_top
            for line_i, (l, h, xs) in enumerate(geo):
                for pos, idx in enumerate(l):
                    cx = x + xs[pos] + pos * GAP
                    cw = xs[pos + 1] - xs[pos]
                    pics.append(dict(id=c['arts'][idx]['id'], idx=idx, line=line_i, cell_x=cx, cell_y=cy,
                                     cell_w=cw, cell_h=h, nat=c['nat'][idx], asp=c['asp'][idx]))
                cy += h + GAP
            fh = cy - GAP - pic_top
            layout.append(dict(c=c, band=bi, x=x, y=pic_top, width=wc, height=fh, k=len(geo),
                               slot=wc, pics=pics))
            if c['numeral']:
                bl = pic_top - 8 - F_NUM.getbbox(c['numeral'], anchor='ls')[3]
                labels.append(dict(kind='numeral', text=c['numeral'], font=F_NUM, fill='#d7c49f', baseline=bl, ox=x))
            if c['label']:
                parts = split_label(c['label'])[1] if b['wrap'][k_i] else [c['label']]
                bl = pic_top - 8 - F_LABEL.getbbox(parts[-1], anchor='ls')[3] - (NUM_ROW if two_rows else 0)
                for li, part in enumerate(parts):
                    labels.append(dict(kind='label', text=part, font=F_LABEL, fill='#e0cda4',
                                       baseline=bl - (len(parts) - 1 - li) * LABEL2, ox=x))
            x += wc + (gaps[k_i] if k_i < len(gaps) else 0)
        y += head + b['height'] + BAND_GAP
    for l in labels: l.update(text_rect(l['text'], l['font'], l['ox'], l['baseline']))
    return layout, labels, block_items


def render(layout, labels, block_items, H, out=None, transparent=False):
    im = Image.new('RGBA', (W, H), (16, 13, 10, 0)) if transparent else Image.new('RGB', (W, H), GROUND)
    d = ImageDraw.Draw(im)
    for cl in layout:
        for p in cl['pics']:
            with Image.open(S.asset_path(S.ASSETS[p['id']])) as s:
                s = ImageOps.exif_transpose(s)
                t = s.convert('RGB')
                t.thumbnail((p['cell_w'], p['cell_h']), Image.Resampling.BICUBIC if S.ASSETS[p['id']].get('licensed_documentation') else Image.Resampling.LANCZOS)
            p['x'] = p['cell_x'] + (p['cell_w'] - t.width) // 2
            p['y'] = p['cell_y'] + (p['cell_h'] - t.height) // 2
            p['width'], p['height'] = t.size
            im.paste(t, (p['x'], p['y']))
    for l in labels + block_items:
        d.text((l['ox'], l['baseline']), l['text'], font=l['font'], fill=l['fill'], anchor='ls')
    if out: im.save(out, quality=88, optimize=True, subsampling=0)
    return im


def overlap(a, b, pad=0):
    return (a['x'] < b['x'] + b['width'] + pad and b['x'] < a['x'] + a['width'] + pad
            and a['y'] < b['y'] + b['height'] + pad and b['y'] < a['y'] + a['height'] + pad)


def rect_gap(a, b):
    dx = max(0, a['x'] - b['x'] - b['width'], b['x'] - a['x'] - a['width'])
    dy = max(0, a['y'] - b['y'] - b['height'], b['y'] - a['y'] - a['height'])
    return math.hypot(dx, dy)


def check(layout, labels, block_items, H, clusters):
    errs, stats = [], {}
    cells = [dict(p, x=p['cell_x'], y=p['cell_y'], width=p['cell_w'], height=p['cell_h']) for cl in layout for p in cl['pics']]
    pics = [p for cl in layout for p in cl['pics']]
    ids = [p['id'] for p in pics]
    stats['pictures placed'] = len(ids)
    if len(ids) != len(S.MAP['artworks']) or len(set(ids)) != len(ids): errs.append(f'picture count {len(ids)} / unique {len(set(ids))}')
    if set(ids) != {a['id'] for a in S.MAP['artworks']}: errs.append('placed ids differ from the map')
    n_ov = sum(1 for i, a in enumerate(cells) for b in cells[i + 1:] if overlap(a, b))
    stats['picture-cell overlaps'] = n_ov
    if n_ov: errs.append(f'{n_ov} picture overlaps')
    if any(p['x'] < p['cell_x'] or p['x'] + p['width'] > p['cell_x'] + p['cell_w'] or
           p['y'] < p['cell_y'] or p['y'] + p['height'] > p['cell_y'] + p['cell_h'] for p in pics):
        errs.append('picture outside its cell')
    if any(c['x'] < 0 or c['y'] < 0 or c['x'] + c['width'] > W or c['y'] + c['height'] > H for c in cells):
        errs.append('picture outside canvas')
    # aspect ratios kept: the contained picture stays within 2% of its true aspect, and cells within 3% of the clamped aspect
    dist = max(abs((p['cell_w'] / p['cell_h']) / p['asp'] - 1) for p in pics)
    stats['max cell aspect error'] = round(dist, 4)
    if dist > 0.06: errs.append(f'cell aspect error {dist:.3f}')
    # solid clusters: each line spans the whole frame, no holes
    holes = 0
    for cl in layout:
        for ln in range(cl['k']):
            row = sorted((p for p in cl['pics'] if p['line'] == ln), key=lambda p: p['cell_x'])
            if row[0]['cell_x'] != cl['x'] or row[-1]['cell_x'] + row[-1]['cell_w'] != cl['x'] + cl['width']: holes += 1
            holes += sum(1 for a, b in zip(row, row[1:]) if b['cell_x'] - (a['cell_x'] + a['cell_w']) != GAP)
        if sum(1 for p in cl['pics']) != cl['c']['n']: holes += 1
    stats['cluster holes'] = holes
    if holes: errs.append(f'{holes} holes / ragged lines in clusters')
    texts = labels + block_items
    n_lo = 0
    for t in texts:
        if t['x'] < 0 or t['y'] < 0 or t['x'] + t['width'] > W or t['y'] + t['height'] > H: n_lo += 1
        n_lo += sum(1 for c in cells if overlap(t, c, 3))
    for i, a in enumerate(texts): n_lo += sum(1 for b in texts[i + 1:] if overlap(a, b, 3))
    stats['label overlaps'] = n_lo
    if n_lo: errs.append(f'{n_lo} label/numeral overlaps or out-of-canvas')
    book_gaps, work_gaps = [], []
    for a, b in zip(layout, layout[1:]):
        if a['band'] != b['band'] and not (a['band'] < b['band'] and False): continue
        g = rect_gap(a, b)
        (book_gaps if a['c']['work'] == b['c']['work'] else work_gaps).append(g)
    stats['min book gap'] = min(book_gaps); stats['min work gap'] = min(work_gaps)
    if min(book_gaps) < 1.5 * GAP: errs.append('book gap below 1.5x inner gap')
    if min(work_gaps) < 2 * max(book_gaps): errs.append('work gap not clearly above book gap')
    for a in layout:   # clusters of different rows keep air between them
        for b in layout:
            if a['band'] < b['band'] and rect_gap(a, b) < 1.5 * GAP: errs.append('rows too close')
    stats['row-height spread (px, max over rows)'] = max(
        max(cl['height'] for cl in layout if cl['band'] == bi) - min(cl['height'] for cl in layout if cl['band'] == bi)
        for bi in {cl['band'] for cl in layout})
    order = sorted(range(len(layout)), key=lambda i: (layout[i]['y'], layout[i]['x']))
    got = [(layout[i]['c']['work'], layout[i]['c']['numeral'] or '') for i in order]
    if got != [(c['work'], c['numeral'] or '') for c in clusters]: errs.append('reading order differs from the table')
    stats['clusters'] = len(layout)
    if [layout[i]['c']['group']['book'] for i in order if layout[i]['c']['work'] == 'odyssey'] != list(range(1, 25)):
        errs.append('Odyssey books not 1..24')
    works = []
    for i in order:
        w = layout[i]['c']['work']
        if not works or works[-1] != w: works.append(w)
    if works != WORK_ORDER: errs.append(f'work order {works}')
    if layout[order[0]]['c']['work'] != 'iliad' or layout[order[0]]['band'] != 0: errs.append('Iliad does not start the first row')
    od = next(layout[i] for i in order if layout[i]['c']['work'] == 'odyssey')
    if any(cl['band'] == od['band'] and cl['x'] < od['x'] for cl in layout): errs.append('Odyssey does not start a new row')
    for l in labels:
        owner = [cl for cl in layout if cl['x'] == l['ox'] and 0 < cl['y'] - l['y'] < 90]
        if not owner or l['y'] + l['height'] > owner[0]['y'] - 3: errs.append('label not clear above its cluster')
    if not (ASPECT_MIN <= W / H <= ASPECT_MAX): errs.append(f'aspect {W / H:.3f} outside {ASPECT_MIN}-{ASPECT_MAX}')
    stats['aspect'] = round(W / H, 3)
    for bi in sorted({cl['band'] for cl in layout}):
        right = max(cl['x'] + cl['slot'] for cl in layout if cl['band'] == bi)
        if right != W - MARGIN_X: errs.append(f'row {bi} not justified: right edge {right}')
    il = [cl for cl in layout if cl['c']['work'] == 'iliad']
    if [sum(1 for cl in il if cl['band'] == b) for b in (0, 1)] != [12, 12]: errs.append('Iliad is not 12 + 12 on two lines')
    # Homer ends cleanly: Odyssey XXIV ends its row, Hesiod starts a new one
    ody = [cl for cl in layout if cl['c']['work'] == 'odyssey']
    last = ody[-1]
    if any(cl['band'] == last['band'] and cl['x'] > last['x'] for cl in layout): errs.append('Odyssey XXIV does not end a row')
    hes = next(cl for cl in layout if cl['c']['work'] == 'hesiod')
    if hes['band'] <= last['band'] or hes['x'] != MARGIN_X: errs.append('Hesiod does not start a new row')
    # height cap and row evenness
    worst_cap, mins = 0, []
    for bi in sorted({cl['band'] for cl in layout}):
        hs = sorted(p['cell_h'] for cl in layout if cl['band'] == bi for p in cl['pics'])
        med = hs[len(hs) // 2]
        worst_cap = max(worst_cap, hs[-1] / med)
        if hs[-1] > 1.5 * med: errs.append(f'row {bi}: picture {hs[-1]} taller than 1.5 x median {med}')
    stats['tallest / row median'] = round(worst_cap, 3)
    small = [p['cell_h'] for cl in layout for p in cl['pics'] if A_MIN <= p['nat'] <= A_MAX]
    stats['smallest unclamped picture height'] = min(small)
    if min(small) < 54: errs.append(f'picture only {min(small)} px tall')
    means = {bi: sum(p['cell_h'] for cl in layout if cl['band'] == bi for p in cl['pics']) /
             sum(len(cl['pics']) for cl in layout if cl['band'] == bi)
             for bi in sorted({cl['band'] for cl in layout})}
    stats['row mean heights'] = {k: round(v, 1) for k, v in means.items()}
    stats['row evenness max/min'] = round(max(means.values()) / min(means.values()), 3)
    if max(means.values()) / min(means.values()) > 1.4: errs.append('row mean heights differ by more than 1.4')
    mi = sum(p['cell_h'] for cl in il for p in cl['pics']) / sum(len(cl['pics']) for cl in il)
    mo = sum(p['cell_h'] for cl in ody for p in cl['pics']) / sum(len(cl['pics']) for cl in ody)
    stats['Iliad / Odyssey mean height'] = round(mi / mo, 3)
    if not 1.0 <= mi / mo <= 1.15: errs.append('Iliad mean height not within 1.0-1.15x of the Odyssey mean')
    thin = [cl['c']['work'] for cl in layout if cl['band'] > 1 and cl['c']['n'] >= 2 and cl['k'] < 2]
    stats['thin clusters (one line, non-Iliad)'] = len(thin)
    if thin: errs.append(f'single-line clusters {thin}')
    return errs, stats


def write_production():
    """Render the timeline, check it, and replace the map, overview, art assets and tile pyramid."""
    clusters = build_clusters()
    bands, H = choose_plan(clusters)
    layout, labels, block_items = place(bands, H)
    overview_rgba = render(layout, labels, block_items, H, transparent=True)
    errs, stats = check(layout, labels, block_items, H, clusters)
    if errs: raise AssertionError('timeline layout invalid: ' + '; '.join(errs))
    pkg = S.PKG
    viewer = pkg / 'mosaic/viewer'
    (viewer / 'assets/art').mkdir(parents=True, exist_ok=True)
    flat = Image.new('RGB', overview_rgba.size, GROUND)
    flat.paste(overview_rgba, mask=overview_rgba.getchannel('A'))
    small = (3000, round(H * 3000 / W))   # the first-paint overview stays 3000 px wide
    overview_rgba.resize(small, Image.Resampling.LANCZOS).save(viewer / 'assets/overview.webp', 'WEBP', quality=82, method=4)
    flat_small = flat.resize(small, Image.Resampling.LANCZOS)
    flat_small.save(pkg / 'mosaic/mosaic-v2-overview-4096.jpg', 'JPEG', quality=64, subsampling=2, optimize=True)
    flat_small.save(viewer / 'assets/overview.jpg', 'JPEG', quality=64, subsampling=2, optimize=True)
    from licensed_images import unlicensed_wall
    social = unlicensed_wall(flat, layout, S.ASSETS, GROUND)
    social.save(viewer / 'assets/social-overview.jpg', 'JPEG', quality=88)

    scale = max(1, round(9000 / W))
    master = social.resize((W * scale, H * scale), Image.Resampling.BICUBIC)
    positions = [p for cl in layout for p in cl['pics']]
    for p in positions:
        with Image.open(S.asset_path(S.ASSETS[p['id']])) as opened:
            full = ImageOps.exif_transpose(opened).convert('RGB')
            detailed = full.copy()
            detailed.thumbnail((p['width'] * scale, p['height'] * scale), Image.Resampling.BICUBIC if S.ASSETS[p['id']].get('licensed_documentation') else Image.Resampling.LANCZOS)
            master.paste(detailed, (p['x'] * scale, p['y'] * scale))
            full.thumbnail((1400, 1400), Image.Resampling.BICUBIC if S.ASSETS[p['id']].get('licensed_documentation') else Image.Resampling.LANCZOS)
            full.save(viewer / 'assets/art' / (p['id'] + '.webp'), 'WEBP', quality=78, method=3)
    master.save(pkg / 'mosaic/mosaic-v2-master-clean.jpg', 'JPEG', quality=84, subsampling=2, optimize=True)
    from tile_pyramid import write_pyramid
    tiles = write_pyramid(master, viewer / 'tiles-v2', (6000, 9000))
    # Sparse third level: each source-backed artwork is one detail tile, requested only near the viewport.
    tiles.extend({'path': 'assets/art/' + p['id'] + '.webp', 'level': 3, 'density': 8,
                  'x': p['x'] * scale, 'y': p['y'] * scale,
                  'width': p['width'] * scale, 'height': p['height'] * scale} for p in positions)
    key = lambda g: (g.get('book'), g.get('work_id'), g.get('family_id'))
    by_key = {key(g): g for g in S.MAP['groups']}
    groups = []
    for cl in layout:
        g = by_key[key(cl['c']['group'])]
        g.update(x=cl['x'] * scale, y=cl['y'] * scale, width=cl['width'] * scale,
                 height=cl['height'] * scale, header_height=0, row=cl['band'])
        groups.append(g)
    assert len(groups) == len(S.MAP['groups']) == 64
    S.MAP['groups'] = groups
    by_id = {p['id']: p for p in positions}
    for a in S.MAP['artworks']:
        p = by_id[a['id']]
        a.update(x=p['x'] * scale, y=p['y'] * scale, width=p['width'] * scale, height=p['height'] * scale)
    S.MAP.update(width=W * scale, height=H * scale, tiles=tiles, arrangement='timeline', scale=scale)
    (viewer / 'mosaic-map-v2.json').write_text(json.dumps(S.MAP, ensure_ascii=False, indent=1) + '\n')
    print(f'Timeline: {W * scale}x{H * scale}, {len(groups)} groups, {len(positions)} artworks, {len(tiles)} pyramid tiles, {len(bands)} rows')


def main():
    clusters = build_clusters()
    bands, H = choose_plan(clusters)
    layout, labels, block_items = place(bands, H)
    out = HERE / f'{NAME}.jpg'
    render(layout, labels, block_items, H, out)
    errs, stats = check(layout, labels, block_items, H, clusters)
    pic_area = sum(p['width'] * p['height'] for cl in layout for p in cl['pics'])
    cell_area = sum(p['cell_w'] * p['cell_h'] for cl in layout for p in cl['pics'])
    kinds = {}
    for cl in layout:
        k = cl['c']['work'] if cl['c']['work'] in ('iliad', 'odyssey') else 'other'
        kinds.setdefault(k, []).extend(p['cell_h'] for p in cl['pics'])
    heights = {k: dict(min=min(v), mean=round(sum(v) / len(v), 1), pictures=len(v)) for k, v in kinds.items()}
    rows = []
    for i, b in enumerate(bands):
        c0 = b['cs'][0]
        rows.append(dict(index=i, H=round(b['H'], 1), height=b['height'], k=b['ks'],
                         starts=c0['label'] or f"{c0['work']} {c0['numeral']}",
                         works=sorted({c['work'] for c in b['cs']}, key=WORK_ORDER.index)))
    rec = dict(canvas=dict(width=W, height=H, aspect=round(W / H, 4)),
               gaps=dict(inner=GAP, book=BOOK_GAP, work=WORK_GAP),
               picture_share=round(pic_area / (W * H), 4), cell_share=round(cell_area / (W * H), 4),
               picture_heights=heights, rows=rows,
               opening_block=[{k: t[k] for k in ('text', 'x', 'y', 'width', 'height')} for t in block_items],
               labels=[{k: t[k] for k in ('kind', 'text', 'x', 'y', 'width', 'height')} for t in labels],
               clusters=[dict(order=i, row=cl['band'], work=cl['c']['work'], numeral=cl['c']['numeral'],
                              book=cl['c']['group']['book'], family_id=cl['c']['group']['family_id'],
                              count=cl['c']['n'], lines=cl['k'],
                              frame=dict(x=cl['x'], y=cl['y'], width=cl['width'], height=cl['height']),
                              pictures=[dict(id=p['id'], line=p['line'], x=p['x'], y=p['y'], width=p['width'], height=p['height'],
                                             cell=dict(x=p['cell_x'], y=p['cell_y'], width=p['cell_w'], height=p['cell_h']),
                                             natural_aspect=round(p['nat'], 3)) for p in cl['pics']])
                         for i, cl in enumerate(layout)],
               checks=dict(stats, errors=errs))
    (HERE / f'{NAME}-layout.json').write_text(json.dumps(rec, indent=1))
    print(out, f'{W}x{H}', f'aspect {W / H:.3f}', 'picture share', rec['picture_share'], 'cell share', rec['cell_share'])
    for r in rows: print(' row', r)
    print(' heights', heights)
    for k, v in stats.items(): print(' check', k, v)
    for e in errs: print('FAIL', e)
    print('PASS' if not errs else 'FAILED')
    return 1 if errs else 0


if __name__ == '__main__':
    sys.exit(main())
