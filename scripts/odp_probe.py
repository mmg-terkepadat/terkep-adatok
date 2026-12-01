#!/usr/bin/env python3
"""HungaroMet ODP (odp.met.hu) feltérképezése: a napi állomási adatok könyvtárszerkezete és fájlformátuma (csak a naplóba ír)."""
import io, re, urllib.request, zipfile
UA = {'User-Agent': 'terkep-adatok/1.0 (+https://terkepinfo.hu; info@megatommedia.hu)'}
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=120) as r:
        return r.read()
for d in ['https://odp.met.hu/climate/observations_hungary/daily/', 'https://odp.met.hu/climate/observations_hungary/daily/historical/',
          'https://odp.met.hu/climate/observations_hungary/daily/recent/', 'https://odp.met.hu/climate/observations_hungary/daily/station_meta/',
          'https://odp.met.hu/climate/observations_hungary/meta/', 'https://odp.met.hu/climate/station_data_series/daily/']:
    try:
        html = get(d).decode('utf-8', 'replace')
        links = re.findall(r'href="([^"?]+)"', html)
        print('==', d, len(links)); print('\n'.join(links[:40])); print('...'); print('\n'.join(links[-10:]))
    except Exception as e:
        print('ERR', d, e)
try:
    html = get('https://odp.met.hu/climate/observations_hungary/daily/historical/').decode()
    zips = [l for l in re.findall(r'href="([^"?]+)"', html) if l.endswith('.zip')]
    for z in zips[:2]:
        b = get('https://odp.met.hu/climate/observations_hungary/daily/historical/' + z)
        print('== ZIP', z, len(b))
        with zipfile.ZipFile(io.BytesIO(b)) as zf:
            for n in zf.namelist():
                t = zf.read(n).decode('utf-8', 'replace').splitlines()
                print('--', n, len(t)); print('\n'.join(t[:12])); print('\n'.join(t[-3:]))
except Exception as e:
    print('ERR zip', e)
for m in ['https://odp.met.hu/climate/observations_hungary/daily/station_meta_auto.csv', 'https://odp.met.hu/climate/observations_hungary/daily/historical/station_meta_auto.csv']:
    try:
        t = get(m).decode('utf-8', 'replace').splitlines(); print('== META', m, len(t)); print('\n'.join(t[:15]))
    except Exception as e:
        print('ERR', m, e)
