#!/usr/bin/env python3
"""Mennyire zöld a környéked (terkepinfo.hu): NASA VIIRS/MODIS havi NDVI (1 km), az utolsó 12 hónap, minden magyar településre.
Forrás: NASA LAADS DAAC (VNP13A3 vagy MOD13A3). Kimenet: ndvi_hu.json.gz  {u, prod, m:['YYYY-MM',..], p:{slug:[ndvi*1000 ×12]}}"""
import os, json, gzip, math, time, subprocess, urllib.request
import numpy as np, h5py

def edl_token():
    # Ha meg van adva felhasználónév + jelszó, minden futáskor friss tokent kérünk (a token 60 nap után lejár).
    u, pw = os.environ.get('EARTHDATA_USER', '').strip(), os.environ.get('EARTHDATA_PASS', '')
    if u and pw:
        import base64
        auth = 'Basic ' + base64.b64encode((u + ':' + pw).encode()).decode()
        for url in ('https://urs.earthdata.nasa.gov/api/users/find_or_create_token', 'https://urs.earthdata.nasa.gov/api/users/token'):
            try:
                req = urllib.request.Request(url, data=b'', headers={'Authorization': auth}, method='POST')
                with urllib.request.urlopen(req, timeout=60) as r:
                    t = json.loads(r.read()).get('access_token')
                    if t:
                        print('friss token', url.rsplit('/', 1)[1]); return t
            except Exception as e:
                print('token kérés hiba', url, e)
    return os.environ.get('EARTHDATA_TOKEN', '').strip()

TOK = edl_token()
if not TOK: raise SystemExit('Hiányzik az Earthdata belépés (EARTHDATA_USER/PASS vagy EARTHDATA_TOKEN).')
H = {'Authorization': 'Bearer ' + TOK, 'User-Agent': 'terkep-adatok (monthly NDVI)'}
TILE = 'h19v04'

def listing(url):
    req = urllib.request.Request(url.rstrip('/') + '.json', headers=H)
    with urllib.request.urlopen(req, timeout=120) as r:
        j = json.loads(r.read())
    items = j.get('content', j) if isinstance(j, dict) else j
    return [x.get('name') for x in items]

prod = None
for coll, name in (('5200', 'VNP13A3'), ('5000', 'VNP13A3'), ('5201', 'VNP13A3')):
    base = 'https://ladsweb.modaps.eosdis.nasa.gov/archive/allData/%s/%s/' % (coll, name)
    try:
        ys = sorted(n for n in listing(base) if n and n.isdigit())
        if ys: prod = (base, ys, name + ' ' + coll); break
    except Exception as e:
        print('nincs', coll, name, e)
if not prod: raise SystemExit('Nem találtam havi NDVI terméket a LAADS-on.')
base, years, pname = prod
print('termék', pname, years[-2:])
files = []
for y in reversed(years[-3:]):
    for d in sorted((n for n in listing(base + y) if n and n.isdigit()), reverse=True):
        if len(files) >= 12: break
        names = [n for n in listing(base + y + '/' + d) if n and ('.' + TILE + '.') in n]
        if names: files.append((y, d, names[0]))
    if len(files) >= 12: break
files.sort()
print('hónapok', len(files))

places = json.load(open('data/hu_places.json'))
R = 6371007.181; T = 1111950.5197665; X0 = -20015109.354; Y0 = 10007554.677
h, v = int(TILE[1:3]), int(TILE[4:6])
months, cols = [], {s: [] for s, *_ in places}
for y, d, fn in files:
    subprocess.run(['curl', '-sSfL', '--location-trusted', '--retry', '3', '-H', 'Authorization: Bearer ' + TOK, '-o', fn, base + y + '/' + d + '/' + fn], check=True)
    with h5py.File(fn, 'r') as f:
        cands = []
        f.visititems(lambda n, o: cands.append(n) if isinstance(o, h5py.Dataset) and 'NDVI' in n and 'EVI' not in n else None)
        name = sorted(cands, key=len)[0]
        ds = f[name]; a = ds[()].astype(np.float32)
        fill = float(np.ravel(ds.attrs.get('_FillValue', [-15000]))[0])
        sc = float(np.ravel(ds.attrs.get('scale_factor', [0.0001]))[0])
        a[a == fill] = np.nan; a[a < -2000] = np.nan
        a = a * sc
    n = a.shape[0]; px = T / n
    jd = int(d); dt = time.strptime(y + ' ' + str(jd), '%Y %j')
    months.append(time.strftime('%Y-%m', dt))
    for s, la, lo, rk in places:
        x = R * math.radians(lo) * math.cos(math.radians(la)); yy = R * math.radians(la)
        c = (x - (X0 + h * T)) / px; r = ((Y0 - v * T) - yy) / px
        k = max(1, int(round(rk * 1000 / px)))
        r0, c0 = int(r), int(c)
        win = a[max(0, r0 - k):r0 + k + 1, max(0, c0 - k):c0 + k + 1]
        val = np.nanmean(win) if win.size and np.isfinite(win).any() else np.nan
        cols[s].append(None if not np.isfinite(val) else int(round(val * 1000)))
    print(months[-1], name, a.shape, float(np.nanmean(a)))
    os.remove(fn)
with gzip.open('ndvi_hu.json.gz', 'wt', encoding='utf-8') as f:
    json.dump({'u': int(time.time()), 'prod': pname, 'm': months, 'p': cols}, f, separators=(',', ':'))
print('kész', len(cols))
