#!/usr/bin/env python3
"""Hűvös útvonaltervező (terkepinfo.hu): gyalogos úthálózat árnyék-pontszámmal, csempékre bontva, a 10 000 fő feletti városokra.
Forrás: OpenStreetMap (ODbL). Kimenet: coolroute.tar.gz  (t/<i>_<j>.json  +  index.json)
  csempe: {n: {osmid: [lat*1e6, lon*1e6]}, e: [[a, b, hossz_m, árnyék 0-100, típus]]}"""
import json, math, sys, os, tarfile, io, time
import osmium
import numpy as np
from PIL import Image, ImageDraw

src, out = sys.argv[1], sys.argv[2]
cities = json.load(open('data/hu_cities.json'))
T = 0.04  # csempe fok (~4,4 x 3 km)
def tid(la, lo): return (int(math.floor(la / T)), int(math.floor(lo / T)))
tiles = set()
for s, la, lo, r in cities:
    dla = r / 111.0; dlo = r / (111.0 * math.cos(math.radians(la)))
    for i in range(tid(la - dla, lo)[0], tid(la + dla, lo)[0] + 1):
        for j in range(tid(la, lo - dlo)[1], tid(la, lo + dlo)[1] + 1):
            tiles.add((i, j))
print('csempék', len(tiles))

WALK = {'footway', 'path', 'pedestrian', 'living_street', 'residential', 'service', 'tertiary', 'tertiary_link', 'secondary', 'secondary_link',
        'primary', 'primary_link', 'unclassified', 'steps', 'cycleway', 'track', 'bridleway', 'road'}
KIND = {'footway': 1, 'path': 1, 'pedestrian': 1, 'steps': 1, 'cycleway': 1, 'track': 1, 'bridleway': 1, 'living_street': 2, 'residential': 2, 'service': 2, 'unclassified': 2, 'road': 2,
        'tertiary': 3, 'tertiary_link': 3, 'secondary': 3, 'secondary_link': 3, 'primary': 4, 'primary_link': 4}
ways = []      # (kind, [(id, lat, lon)])
trees = []     # (lat, lon)
lines = []     # (kind, [(lat, lon)])  tree_row / waterway
polys = []     # (kind, [(lat, lon)])  park/forest/water

def in_tiles(pts):
    return any(tid(a, b) in tiles for a, b in pts[:: max(1, len(pts) // 8)] + pts[-1:])

class H(osmium.SimpleHandler):
    def node(self, n):
        if n.tags.get('natural') == 'tree' and n.location.valid():
            if tid(n.location.lat, n.location.lon) in tiles: trees.append((n.location.lat, n.location.lon))
    def way(self, w):
        t = w.tags
        hw = t.get('highway')
        try:
            pts = [(x.ref, x.lat, x.lon) for x in w.nodes if x.location.valid()]
        except Exception:
            return
        if len(pts) < 2: return
        ll = [(p[1], p[2]) for p in pts]
        if not in_tiles(ll): return
        if hw in WALK and t.get('foot') not in ('no', 'private') and t.get('access') not in ('private', 'no') and t.get('area') != 'yes':
            if hw == 'service' and t.get('service') in ('parking_aisle', 'drive-through'): pass
            else: ways.append((KIND[hw], pts))
        if t.get('natural') == 'tree_row': lines.append(('tree', ll))
        if t.get('waterway') in ('river', 'canal', 'stream'): lines.append(('water', ll))
        if w.is_closed():
            if t.get('leisure') in ('park', 'garden', 'nature_reserve') or t.get('landuse') in ('forest', 'cemetery', 'orchard') or t.get('natural') in ('wood', 'scrub'):
                polys.append(('green', ll))
            elif t.get('natural') == 'water' or t.get('landuse') == 'reservoir':
                polys.append(('water', ll))

H().apply_file(src, locations=True)
print('utak', len(ways), 'fák', len(trees), 'vonalak', len(lines), 'poligonok', len(polys))

# --- árnyéktérkép csempénként, 8 m-es rácson ---
RES = 8.0
def grid_of(i, j):
    la0, lo0 = i * T, j * T
    my = 110540.0; mx = 111320.0 * math.cos(math.radians(la0 + T / 2))
    H_ = int(T * my / RES) + 1; W_ = int(T * mx / RES) + 1
    return la0, lo0, my, mx, H_, W_
masks = {}
def mask(i, j):
    if (i, j) in masks: return masks[(i, j)]
    la0, lo0, my, mx, H_, W_ = grid_of(i, j)
    img = Image.new('L', (W_, H_), 0)
    masks[(i, j)] = (img, ImageDraw.Draw(img), la0, lo0, my, mx, H_, W_)
    return masks[(i, j)]
def px(m, la, lo):
    img, d, la0, lo0, my, mx, H_, W_ = m
    return ((lo - lo0) * mx / RES, H_ - (la - la0) * my / RES)
def tiles_of(pts):
    s = set()
    for a, b in pts: s.add(tid(a, b))
    return [t for t in s if t in tiles]
for kind, ll in polys:
    for t in tiles_of(ll):
        m = mask(*t); v = 255 if kind == 'green' else 200
        m[1].polygon([px(m, a, b) for a, b in ll], fill=v)
for kind, ll in lines:
    for t in tiles_of(ll):
        m = mask(*t); v = 230 if kind == 'tree' else 170
        wpx = int(12 / RES) if kind == 'tree' else int(50 / RES)
        m[1].line([px(m, a, b) for a, b in ll], fill=v, width=max(1, wpx))
for a, b in trees:
    t = tid(a, b); m = mask(*t); x, y = px(m, a, b); r = 7 / RES
    m[1].ellipse([x - r, y - r, x + r, y + r], fill=255)
arr = {k: np.asarray(v[0]) for k, v in masks.items()}
print('maszkok', len(arr))

def shade(la, lo):
    t = tid(la, lo)
    if t not in arr: return 0
    m = masks[t]; x, y = px(m, la, lo); a = arr[t]
    xi, yi = int(x), int(y)
    if 0 <= yi < a.shape[0] and 0 <= xi < a.shape[1]:
        # 1 cellás környezet maximuma (járda az út szélén)
        return int(a[max(0, yi - 1):yi + 2, max(0, xi - 1):xi + 2].max())
    return 0

def dist(a, b, c, d):
    return math.hypot((c - a) * 110540.0, (d - b) * 111320.0 * math.cos(math.radians(a)))

out_t = {}
for kind, pts in ways:
    for (ia, la, lo), (ib, lb, lob) in zip(pts, pts[1:]):
        L = dist(la, lo, lb, lob)
        if L <= 0: continue
        n = max(1, int(L / 10))
        sh = sum(shade(la + (lb - la) * (k + .5) / n, lo + (lob - lo) * (k + .5) / n) for k in range(n)) / n
        t = tid((la + lb) / 2, (lo + lob) / 2)
        if t not in tiles: continue
        o = out_t.setdefault(t, {'n': {}, 'e': []})
        o['n'][ia] = [int(round(la * 1e6)), int(round(lo * 1e6))]
        o['n'][ib] = [int(round(lb * 1e6)), int(round(lob * 1e6))]
        o['e'].append([ia, ib, round(L, 1), int(round(sh / 2.55)), kind])

buf = io.BytesIO()
with tarfile.open(fileobj=buf, mode='w:gz') as tf:
    idx = {'u': int(time.time()), 'T': T, 't': sorted(f'{i}_{j}' for i, j in out_t)}
    def add(name, obj):
        b = json.dumps(obj, separators=(',', ':')).encode()
        ti = tarfile.TarInfo(name); ti.size = len(b); tf.addfile(ti, io.BytesIO(b))
    add('index.json', idx)
    tot = 0
    for (i, j), o in out_t.items():
        o['n'] = {str(k): v for k, v in o['n'].items()}
        add(f't/{i}_{j}.json', o); tot += len(o['e'])
open(out, 'wb').write(buf.getvalue())
print('kész', len(out_t), 'csempe', tot, 'él', os.path.getsize(out) // 1048576, 'MB')
