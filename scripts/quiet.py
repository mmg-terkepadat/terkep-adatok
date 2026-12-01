#!/usr/bin/env python3
"""Csend- és alvásindex (terkepinfo.hu): zajforrások minden magyar település körül, OpenStreetMap-ből (ODbL).
Bemenet: szűrt OSM-kivonat (autópálya, autóút, fő- és mellékutak, vasút, repterek). Kimenet: quiet_hu.json.gz
  {u, p: {slug: {d: {mw,tr,pr,se,rw}: távolság m, n: {mw,tr,pr,rw}: név/szám, L: {mw,tr,pr,se,rw}: hossz m 1 km-en belül, ap: [név, km]}}}"""
import json, math, gzip, sys, time
import osmium

src, out = sys.argv[1], sys.argv[2]
places = json.load(open('data/hu_places.json'))
CLS = {'motorway': 'mw', 'trunk': 'tr', 'primary': 'pr', 'secondary': 'se'}
CELL = 0.05  # ~4-5 km rács
segs = {}    # cella -> [(cls, lat1, lon1, lat2, lon2, name)]
airports = []

def cell(la, lo):
    return (int(math.floor(la / CELL)), int(math.floor(lo / CELL)))

class H(osmium.SimpleHandler):
    def way(self, w):
        t = w.tags
        c = None
        hw = t.get('highway')
        if hw in CLS: c = CLS[hw]
        elif t.get('railway') == 'rail' and not t.get('service') and t.get('usage') != 'industrial': c = 'rw'
        if c:
            name = t.get('ref') or t.get('name') or ''
            pts = [(n.lat, n.lon) for n in w.nodes if n.location.valid()]
            for (a, b), (c2, d) in zip(pts, pts[1:]):
                sg = (c, a, b, c2, d, name)
                for k in {cell(a, b), cell(c2, d)}:
                    segs.setdefault(k, []).append(sg)
        if t.get('aeroway') == 'aerodrome' and t.get('iata'):
            pts = [(n.lat, n.lon) for n in w.nodes if n.location.valid()]
            if pts:
                airports.append((t.get('name', t.get('iata')), sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)))
    def node(self, n):
        t = n.tags
        if t.get('aeroway') == 'aerodrome' and t.get('iata'):
            airports.append((t.get('name', t.get('iata')), n.location.lat, n.location.lon))

H().apply_file(src, locations=True)
print('cellák', len(segs), 'repterek', airports)

def seg_dist(la, lo, a, b, c, d):
    k = math.cos(math.radians(la)) * 111320.0; m = 110540.0
    px, py = (lo - b) * k, (la - a) * m
    vx, vy = (d - b) * k, (c - a) * m
    L2 = vx * vx + vy * vy
    t = 0 if L2 == 0 else max(0, min(1, (px * vx + py * vy) / L2))
    return math.hypot(px - t * vx, py - t * vy), math.sqrt(L2), t

res = {}
for s, la, lo, rk in places:
    ci, cj = cell(la, lo)
    best = {}; name = {}; length = {}; seen = set()
    for di in range(-2, 3):
        for dj in range(-2, 3):
            for sg in segs.get((ci + di, cj + dj), ()):
                if id(sg) in seen: continue
                seen.add(id(sg))
                c, a, b, c2, d, nm = sg
                dist, L, _ = seg_dist(la, lo, a, b, c2, d)
                if dist < best.get(c, 1e9):
                    best[c] = dist; name[c] = nm
                if dist <= 1000:
                    length[c] = length.get(c, 0) + L
    ap = None
    for nm, a, b in airports:
        dkm = math.hypot((a - la) * 110.54, (b - lo) * 111.32 * math.cos(math.radians(la)))
        if ap is None or dkm < ap[1]: ap = [nm, round(dkm, 1)]
    res[s] = {'d': {k: int(v) for k, v in best.items()}, 'n': {k: v for k, v in name.items() if v and k != 'se'}, 'L': {k: int(v) for k, v in length.items()}, 'ap': ap}
with gzip.open(out, 'wt', encoding='utf-8') as f:
    json.dump({'u': int(time.time()), 'p': res}, f, ensure_ascii=False, separators=(',', ':'))
print('kész', len(res), res.get('tata'), res.get('budapest'))
