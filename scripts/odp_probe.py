#!/usr/bin/env python3
"""HungaroMet ODP (odp.met.hu) feltérképezése – 2. kör: hosszú adatsorok és fájlformátumok (csak a naplóba ír)."""
import io, re, urllib.request, zipfile
UA = {'User-Agent': 'terkep-adatok/1.0 (+https://terkepinfo.hu; info@megatommedia.hu)'}
B = 'https://odp.met.hu/climate/'
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=120) as r:
        return r.read()
def links(u):
    return sorted(set(l for l in re.findall(r'href="([^"?]+)"', get(u).decode('utf-8', 'replace')) if not l.startswith(('/', 'http', 'fav'))))
def show_zip(u, n=8):
    b = get(u); print('== ZIP', u, len(b))
    with zipfile.ZipFile(io.BytesIO(b)) as zf:
        for name in zf.namelist()[:3]:
            t = zf.read(name).decode('latin-1').splitlines()
            print('--', name, len(t)); print('\n'.join(t[:n])); print('\n'.join(t[-2:]))
for d in ['station_data_series/daily/from_1901/', 'station_data_series/daily/from_1870/']:
    try:
        L = links(B + d); print('==', d, len(L)); print('\n'.join(L[:60]))
        for sub in [l for l in L if l.endswith('/')][:3]:
            S = links(B + d + sub); print('== ', d + sub, len(S)); print('\n'.join(S[:40]))
            zs = [s for s in S if s.endswith(('.zip', '.csv'))]
            if zs and zs[0].endswith('.zip'): show_zip(B + d + sub + zs[0])
            elif zs: t = get(B + d + sub + zs[0]).decode('latin-1').splitlines(); print('-- CSV', zs[0], len(t)); print('\n'.join(t[:10]))
        zs = [l for l in L if l.endswith('.zip')]
        if zs: show_zip(B + d + zs[0])
        cs = [l for l in L if l.endswith('.csv')]
        for c in cs[:3]:
            t = get(B + d + c).decode('latin-1').splitlines(); print('-- CSV', c, len(t)); print('\n'.join(t[:12]))
    except Exception as e:
        print('ERR', d, e)
try:
    show_zip(B + 'observations_hungary/daily/historical/HABP_1D_13704_20050727_20251231_hist.zip', 6)
    show_zip(B + 'observations_hungary/daily/recent/HABP_1D_13704_akt.zip', 4)
except Exception as e:
    print('ERR', e)
for m in ['observations_hungary/meta/station_meta_daily_rain.csv']:
    try:
        t = get(B + m).decode('latin-1').splitlines(); print('== META', m, len(t)); print('\n'.join(t[:6]))
    except Exception as e:
        print('ERR', m, e)
try:
    L = links(B + 'observations_hungary/'); print('== observations_hungary', L)
    for sub in ['daily_rain/', 'daily_rain/historical/']:
        try:
            S = links(B + 'observations_hungary/' + sub); print('==', sub, len(S)); print('\n'.join(S[:15]))
        except Exception as e:
            print('ERR', sub, e)
except Exception as e:
    print('ERR obs', e)
