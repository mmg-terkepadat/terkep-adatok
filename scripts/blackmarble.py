#!/usr/bin/env python3
"""NASA Black Marble VNP46A4 (éves éjszakai fények, 15") – Magyarország és környéke.
Forrás: NASA LAADS DAAC (Román et al.), szabadon felhasználható. Kimenet: vnl_hu.npz"""
import os, json, urllib.request, numpy as np, h5py

TOK = os.environ.get('EARTHDATA_TOKEN', '').strip()
if not TOK:
    raise SystemExit('Hiányzik az EARTHDATA_TOKEN secret.')
H = {'Authorization': 'Bearer ' + TOK, 'User-Agent': 'terkep-adatok (one-off)'}
BASE = 'https://ladsweb.modaps.eosdis.nasa.gov/archive/allData/{c}/VNP46A4/'

def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=600) as r:
        return r.read()

def listing(url):
    j = json.loads(get(url.rstrip('/') + '.json'))
    items = j.get('content', j) if isinstance(j, dict) else j
    return [x.get('name') for x in items]

TILES = ['h19v04', 'h20v04', 'h21v04']   # 10–40 K, 40–50 É
coll = year = None
for c in ('5200', '5000'):
    try:
        ys = sorted(n for n in listing(BASE.format(c=c)) if n and n.isdigit())
        if ys:
            coll, years = c, ys
            break
    except Exception as e:
        print('lista hiba', c, e)
if not coll:
    raise SystemExit('Nem érem el a LAADS archívumot (token?).')
print('gyűjtemény', coll, 'évek', years[-3:])
files = None
for y in reversed(years):
    try:
        names = listing(BASE.format(c=coll) + y + '/001/')
    except Exception as e:
        print('év hiba', y, e); continue
    sel = {t: n for t in TILES for n in names if n and ('.' + t + '.') in n}
    if len(sel) == len(TILES):
        year, files = y, sel
        break
if not files:
    raise SystemExit('Nem találtam a csempéket.')
print('év', year, files)

def find(ds, keys):
    out = []
    def v(name, obj):
        if isinstance(obj, h5py.Dataset) and any(k in name for k in keys):
            out.append(name)
    ds.visititems(v)
    return out

parts = []
for t in TILES:
    fn = files[t]
    import subprocess
    subprocess.run(['curl', '-sSfL', '--location-trusted', '--retry', '3', '-H', 'Authorization: Bearer ' + TOK,
                    '-o', fn, BASE.format(c=coll) + year + '/001/' + fn], check=True)
    print(t, 'letöltve', os.path.getsize(fn) // 1048576, 'MB')
    with h5py.File(fn, 'r') as f:
        cands = find(f, ['AllAngle_Composite_Snow_Free'])
        if not cands:
            raise SystemExit('Nincs AllAngle_Composite_Snow_Free: ' + str(find(f, ['Composite'])))
        name = [c for c in cands if not c.endswith(('_Num', '_Std', '_Quality'))][0]
        d = f[name]
        a = d[()].astype(np.float32)
        fill = d.attrs.get('_FillValue', [65535])
        sc = float(np.ravel(d.attrs.get('scale_factor', [0.1]))[0])
        a[d[()] == np.ravel(fill)[0]] = 0
        a = a * sc
        print(t, name, a.shape, 'max', float(a.max()))
        parts.append(a)
    os.remove(fn)
rad = np.hstack(parts)            # 2400 x 7200, É 50 → 40, K 10 → 40
res = 10.0 / 2400
# kivágás: 44–50 É, 14–25.5 K
r0, r1 = 0, int(round((50 - 44) / res))
c0, c1 = int(round((14 - 10) / res)), int(round((25.5 - 10) / res))
rad = rad[r0:r1, c0:c1]
tr = np.array([res, 0, 14.0, 0, -res, 50.0])
np.savez_compressed('vnl_hu.npz', rad=rad.astype(np.float32), transform=tr,
                    src=np.array('NASA Black Marble VNP46A4 ' + year + ' (LAADS DAAC, coll. ' + coll + ')'))
print('kész', rad.shape, 'átlag', float(rad.mean()))
