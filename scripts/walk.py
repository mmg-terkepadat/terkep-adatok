#!/usr/bin/env python3
"""Gyalogos-index (terkepinfo.hu): mi érhető el gyalog a település központjából – OpenStreetMap (ODbL).
Kimenet: walk_hu.json.gz {u, p: {slug: {cat: [legközelebbi távolságok m, max 6], ...}}}"""
import json, math, gzip, sys, time
import osmium

src, out = sys.argv[1], sys.argv[2]
places = json.load(open('data/hu_places.json'))

def cat(t):
    a, s, h, l, r, pt = t.get('amenity'), t.get('shop'), t.get('highway'), t.get('leisure'), t.get('railway'), t.get('public_transport')
    if s in ('supermarket', 'convenience', 'bakery', 'butcher', 'greengrocer', 'general', 'deli', 'farm'): return 'bolt'
    if a in ('restaurant', 'cafe', 'fast_food', 'pub', 'bar', 'ice_cream', 'biergarten'): return 'etel'
    if a in ('pharmacy', 'doctors', 'clinic', 'dentist', 'hospital'): return 'egeszseg'
    if a in ('school', 'kindergarten'): return 'iskola'
    if a in ('post_office', 'bank', 'atm', 'library', 'townhall', 'community_centre') or s in ('chemist', 'hairdresser', 'florist', 'newsagent', 'kiosk', 'hardware', 'doityourself'): return 'ugyintezes'
    if h == 'bus_stop' or r in ('station', 'halt', 'tram_stop') or (pt == 'platform' and t.get('bus') == 'yes'): return 'kozlekedes'
    if l in ('park', 'playground', 'sports_centre', 'pitch', 'fitness_station') : return 'zold'
    return None

CELL = 0.02
grid = {}
class H(osmium.SimpleHandler):
    def add(self, c, la, lo, name):
        grid.setdefault((int(math.floor(la / CELL)), int(math.floor(lo / CELL))), []).append((c, la, lo, name))
    def node(self, n):
        c = cat(n.tags)
        if c and n.location.valid(): self.add(c, n.location.lat, n.location.lon, n.tags.get('name', ''))
    def way(self, w):
        c = cat(w.tags)
        if not c: return
        pts = [(x.lat, x.lon) for x in w.nodes if x.location.valid()]
        if pts: self.add(c, sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts), w.tags.get('name', ''))

H().apply_file(src, locations=True)
print('pontok', sum(len(v) for v in grid.values()))
res = {}
for s, la, lo, rk in places:
    ci, cj = int(math.floor(la / CELL)), int(math.floor(lo / CELL))
    k = math.cos(math.radians(la)) * 111320.0
    d = {}; names = {}
    for di in range(-1, 2):
        for dj in range(-1, 2):
            for c, a, b, nm in grid.get((ci + di, cj + dj), ()):
                dist = math.hypot((a - la) * 110540.0, (b - lo) * k)
                if dist <= 1600: d.setdefault(c, []).append(int(dist))
    res[s] = {c: sorted(v)[:12] for c, v in d.items()}
with gzip.open(out, 'wt', encoding='utf-8') as f:
    json.dump({'u': int(time.time()), 'p': res}, f, separators=(',', ':'))
print('kész', len(res), res.get('tata'), res.get('kokut'))
