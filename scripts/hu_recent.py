#!/usr/bin/env python3
"""Kell-e locsolni (terkepinfo.hu): HungaroMet automata állomások napi adatai, utolsó 21 nap.
Forrás: HungaroMet Nonprofit Zrt., Meteorológiai Adattár (odp.met.hu), observations_hungary/daily/recent.
Kimenet: hu_recent.json.gz  {u, d0: 'YYYYMMDD' (első nap), s: [{i,n,la,lo, x:[tx..], m:[tn..], r:[rau..]}]}  (×10, null = hiány)"""
import csv, io, json, re, sys, time, gzip, urllib.request, zipfile
from datetime import date, timedelta
from concurrent.futures import ThreadPoolExecutor

UA = {'User-Agent': 'terkep-adatok/1.0 (+https://terkepinfo.hu; info@megatommedia.hu)'}
B = 'https://odp.met.hu/climate/observations_hungary/daily/'
DAYS = 21

def get(u, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=120) as r:
                return r.read()
        except Exception as e:
            last = e; time.sleep(3 * (i + 1))
    print('WARN', u, last, file=sys.stderr); return None

def num(s):
    try:
        v = float(s); return None if v <= -998 else v
    except ValueError:
        return None

meta = {}
for r in csv.reader(io.StringIO((get(B + 'station_meta_auto.csv') or b'').decode('utf-8', 'replace')), delimiter=';'):
    r = [x.strip() for x in r]
    if len(r) >= 7 and r[0].isdigit():
        meta[r[0]] = dict(la=float(r[3]), lo=float(r[4]), n=r[6])
idx = (get(B + 'recent/') or b'').decode('utf-8', 'replace')
zips = sorted(set(z for z in re.findall(r'href="(HABP_1D_\d+_[^"]+\.zip)"', idx)))
print('zip', len(zips), 'meta', len(meta))
end = date.today() - timedelta(days=1)
d0 = end - timedelta(days=DAYS - 1)

def one(z):
    sid = re.match(r'HABP_1D_(\d+)_', z).group(1)
    b = get(B + 'recent/' + z)
    if not b or sid not in meta: return None
    with zipfile.ZipFile(io.BytesIO(b)) as zf:
        n = [x for x in zf.namelist() if x.lower().endswith('.csv')][0]
        lines = [l for l in zf.read(n).decode('utf-8', 'replace').splitlines() if l and not l.startswith('#')]
    head = [h.strip() for h in lines[0].split(';')]
    try:
        it, ix, iN, iR = head.index('Time'), head.index('tx'), head.index('tn'), head.index('rau')
    except ValueError:
        return None
    X, M, R = [None] * DAYS, [None] * DAYS, [None] * DAYS
    last = None
    for line in lines[1:]:
        f = line.split(';')
        if len(f) <= max(ix, iN, iR) or not f[it].strip().isdigit(): continue
        s = f[it].strip(); d = date(int(s[:4]), int(s[4:6]), int(s[6:8]))
        k = (d - d0).days
        if 0 <= k < DAYS:
            for arr, i in ((X, ix), (M, iN), (R, iR)):
                v = num(f[i]); arr[k] = None if v is None else int(round(v * 10))
            if R[k] is not None: last = d
    if last is None or sum(1 for v in R if v is not None) < DAYS // 2: return None
    m = meta[sid]
    return dict(i=sid, n=m['n'], la=m['la'], lo=m['lo'], x=X, m=M, r=R, l=last.strftime('%Y%m%d'))

with ThreadPoolExecutor(6) as ex:
    st = [s for s in ex.map(one, zips) if s]
print('állomás', len(st))
if len(st) < 100:
    sys.exit('túl kevés állomás')
lasts = sorted(s['l'] for s in st)
print('utolsó nap (medián)', lasts[len(lasts) // 2])
with gzip.open('hu_recent.json.gz', 'wt', encoding='utf-8') as f:
    json.dump({'u': int(time.time()), 'd0': d0.strftime('%Y%m%d'), 's': st}, f, ensure_ascii=False, separators=(',', ':'))
