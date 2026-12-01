#!/usr/bin/env python3
"""EOG VIIRS Nighttime Lights (Annual VNL V2, average-masked) – Magyarország + környék kivágása.
Forrás: Earth Observation Group, Payne Institute for Public Policy (CC BY 4.0).
Kimenet: vnl_hu.npz (radiancia nW/cm2/sr, 15", 44.0–50.5 É, 14.0–25.5 K)."""
import os, re, sys, json, urllib.request, urllib.parse, numpy as np

U, P = os.environ.get('EOG_USER', ''), os.environ.get('EOG_PASS', '')
if not U or not P:
    raise SystemExit('Hiányzik az EOG_USER / EOG_PASS secret.')

def token():
    tries = [
        ('https://eogauth.mines.edu/auth/realms/master/protocol/openid-connect/token', 'eogdata_oidc', '2677ad81-521b-4869-8480-6d05b9e57d48'),
        ('https://eogauth.mines.edu/realms/eog/protocol/openid-connect/token', 'eogdata_oidc', '2677ad81-521b-4869-8480-6d05b9e57d48'),
        ('https://eogauth.mines.edu/realms/master/protocol/openid-connect/token', 'eogdata_oidc', '2677ad81-521b-4869-8480-6d05b9e57d48'),
    ]
    for url, cid, sec in tries:
        data = urllib.parse.urlencode({'client_id': cid, 'client_secret': sec, 'username': U, 'password': P, 'grant_type': 'password'}).encode()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=60) as r:
                t = json.loads(r.read())['access_token']
                print('token ok:', url.split('/realms/')[1].split('/')[0])
                return t
        except Exception as e:
            print('token fail', url, e)
    raise SystemExit('Nem sikerült bejelentkezni az EOG-hoz (jelszó vagy fiók?).')

TOK = token()
H = {'Authorization': 'Bearer ' + TOK, 'User-Agent': 'terkep-adatok (one-off VNL download)'}

def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=120) as r:
        return r.read().decode('utf-8', 'replace')

base = 'https://eogdata.mines.edu/nighttime_light/annual/v22/'
years = sorted(set(re.findall(r'href="(\d{4})/"', get(base))))
print('évek:', years)
url = None
for y in reversed(years):
    html = get(base + y + '/')
    files = re.findall(r'href="([^"]+average_masked[^"]*\.tif(?:\.gz)?)"', html)
    files = [f for f in files if 'global' in f]
    if files:
        files.sort(key=lambda f: ('vcmslcfg' not in f, f))
        url = base + y + '/' + files[0].split('/')[-1]
        break
if not url:
    raise SystemExit('Nem találtam average_masked fájlt.')
print('fájl:', url)
fn = url.split('/')[-1]
with urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=3600) as r, open(fn, 'wb') as f:
    while True:
        b = r.read(1 << 22)
        if not b: break
        f.write(b)
print('letöltve', os.path.getsize(fn) // 1048576, 'MB')

import rasterio
from rasterio.windows import from_bounds
path = ('/vsigzip/' + fn) if fn.endswith('.gz') else fn
with rasterio.open(path) as ds:
    w = from_bounds(14.0, 44.0, 25.5, 50.5, ds.transform).round_offsets().round_lengths()
    a = ds.read(1, window=w).astype(np.float32)
    tr = ds.window_transform(w)
a[~np.isfinite(a)] = 0
a[a < 0] = 0
np.savez_compressed('vnl_hu.npz', rad=a.astype(np.float32), transform=np.array(tr)[:6], src=np.array(url))
print('kivágás', a.shape, 'max', float(a.max()), 'átlag', float(a.mean()))
os.remove(fn)
