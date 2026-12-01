#!/usr/bin/env python3
"""Születésnapi időjárás (terkepinfo.hu): HungaroMet napi állomási adatok tömör csomagban.

Forrás: HungaroMet Nonprofit Zrt., Meteorológiai Adattár (odp.met.hu) – szabadon felhasználható a forrás feltüntetésével.
  - hosszú adatsorok 1870/1901-től (24 város): napi középhőmérséklet, csapadék, (1901-től) max./min. hőmérséklet
  - automata állomások napi adatai (kb. 350 állomás, 1995/2002-től máig)
Kimenet: hu_daily.tar.gz
  stations.json  – [{id, name, lat, lon, start: 'YYYYMMDD', n: napok, k: 'l' (hosszú sor) | 'a' (automata)}]
  <id>.bin       – napi rekordok a start naptól: 4 × int16 (tx, tn, t ×10 °C; r ×10 mm), hiány: -32768
"""
import csv, io, json, re, sys, tarfile, time, urllib.request, zipfile
from datetime import date, timedelta
import numpy as np

UA = {'User-Agent': 'terkep-adatok/1.0 (+https://terkepinfo.hu; info@megatommedia.hu)'}
B = 'https://odp.met.hu/climate/'
MISS = -32768


def get(u, tries=4):
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=180) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(5 * (i + 1))
    print('WARN', u, last, file=sys.stderr)
    return None


def links(u):
    b = get(u)
    return sorted(set(l for l in re.findall(r'href="([^"?]+)"', b.decode('utf-8', 'replace')) if not l.startswith(('/', 'http', 'fav')))) if b else []


def zip_text(b):
    with zipfile.ZipFile(io.BytesIO(b)) as zf:
        n = [x for x in zf.namelist() if x.lower().endswith('.csv')][0]
        return zf.read(n).decode('utf-8', 'replace')


def num(s):
    try:
        v = float(s)
        return None if v <= -998 else v
    except ValueError:
        return None


def ymd(s):
    s = s.strip()
    return date(int(s[:4]), int(s[4:6]), int(s[6:8]))


class Series:
    def __init__(self):
        self.d = {}   # date -> [tx, tn, t, r]

    def put(self, d, i, v):
        if v is None:
            return
        self.d.setdefault(d, [None, None, None, None])[i] = v

    def pack(self):
        if not self.d:
            return None, None, 0
        s, e = min(self.d), max(self.d)
        n = (e - s).days + 1
        a = np.full((n, 4), MISS, dtype='<i2')
        for d, v in self.d.items():
            k = (d - s).days
            for i in range(4):
                if v[i] is not None:
                    a[k, i] = int(round(v[i] * 10))
        return s, a, n


def meta_csv(text):
    rows = []
    for r in csv.reader(io.StringIO(text), delimiter=';'):
        r = [x.strip() for x in r]
        if len(r) < 7 or not r[0].isdigit():
            continue
        rows.append(dict(id=r[0], start=r[1][:8], end=r[2][:8], lat=float(r[3]), lon=float(r[4]), name=r[6]))
    return rows


def long_series(out, stations):
    """Hosszú adatsorok: városonként összevonva (1870/1901-től)."""
    groups = {
        'from_1901/maximum_temperature/': ('tx_o_', 0), 'from_1901/minimum_temperature/': ('tn_o_', 1),
        'from_1901/mean_temperature/': ('t_o_', 2), 'from_1901/precipitation_sum/': ('r_o_', 3),
        'from_1870/mean_temperature/': ('t_o_', 2), 'from_1870/precipitation_sum/': ('r_o_', 3),
    }
    series, metas = {}, {}
    for sub, (prefix, idx) in groups.items():
        base = B + 'station_data_series/daily/' + sub
        for z in links(base):
            if not z.endswith('.zip'):
                continue
            city = z[len(prefix):].split('_')[0]
            b = get(base + z)
            if not b:
                continue
            s = series.setdefault(city, Series())
            for line in zip_text(b).splitlines()[1:]:
                f = line.split(';')
                if len(f) < 2 or not f[0].strip().isdigit():
                    continue
                d = ymd(f[0])
                if d.year < 1900:
                    continue
                # 1901-es és 1870-es sor ugyanarra a napra: az elsőként betöltött (1901-es, ellenőrzött) marad
                cur = s.d.get(d)
                if cur and cur[idx] is not None:
                    continue
                s.put(d, idx, num(f[1]))
    for sub in ['from_1901/meta/', 'from_1870/meta/']:
        base = B + 'station_data_series/daily/' + sub
        for m in links(base):
            if not m.startswith('t_meta_'):
                continue
            city = m[len('t_meta_'):].split('_')[0]
            b = get(base + m)
            if b and city not in metas:
                rows = meta_csv(b.decode('utf-8', 'replace'))
                if rows:
                    metas[city] = rows[-1]
    for city, s in series.items():
        st, a, n = s.pack()
        m = metas.get(city)
        if st is None or not m:
            continue
        sid = 'L' + city
        out[sid + '.bin'] = a.tobytes()
        stations.append(dict(id=sid, name=m['name'] if city.lower() not in m['name'].lower() else city, city=city, lat=m['lat'], lon=m['lon'],
                             start=st.strftime('%Y%m%d'), n=n, k='l'))
        print('long', city, st, n, flush=True)


def auto_stations(out, stations):
    meta = meta_csv((get(B + 'observations_hungary/daily/station_meta_auto.csv') or b'').decode('utf-8', 'replace'))
    pos = {}
    for m in meta:
        pos[m['id']] = m            # az utolsó (legfrissebb) helyadat
    files = {}
    for sub in ['observations_hungary/daily/historical/', 'observations_hungary/daily/recent/']:
        for z in links(B + sub):
            m = re.match(r'HABP_1D_(\d+)_', z)
            if m and z.endswith('.zip'):
                files.setdefault(m.group(1), []).append(B + sub + z)
    for sid, urls in sorted(files.items()):
        s = Series()
        for u in urls:
            b = get(u)
            if not b:
                continue
            lines = [l for l in zip_text(b).splitlines() if l and not l.startswith('#')]
            if not lines:
                continue
            head = [h.strip() for h in lines[0].split(';')]
            try:
                it, ix, iN, iT, iR = head.index('Time'), head.index('tx'), head.index('tn'), head.index('t'), head.index('rau')
            except ValueError:
                continue
            for line in lines[1:]:
                f = line.split(';')
                if len(f) <= max(ix, iN, iT, iR) or not f[it].strip().isdigit():
                    continue
                d = ymd(f[it])
                s.put(d, 0, num(f[ix])); s.put(d, 1, num(f[iN])); s.put(d, 2, num(f[iT])); s.put(d, 3, num(f[iR]))
        st, a, n = s.pack()
        m = pos.get(sid)
        if st is None or not m or n < 30:
            continue
        out['A' + sid + '.bin'] = a.tobytes()
        stations.append(dict(id='A' + sid, name=m['name'], lat=m['lat'], lon=m['lon'], start=st.strftime('%Y%m%d'), n=n, k='a'))
    print('auto stations', sum(1 for x in stations if x['k'] == 'a'), flush=True)


def main():
    out, stations = {}, []
    long_series(out, stations)
    auto_stations(out, stations)
    nl = sum(1 for x in stations if x['k'] == 'l')
    na = sum(1 for x in stations if x['k'] == 'a')
    if nl < 15 or na < 150:
        sys.exit(f'too few stations: long {nl}, auto {na}')
    # ellenőrzés: Budapest 2003. augusztus 13. (hőhullám) max. hőmérséklet > 30 °C a hosszú sorban
    bp = next(x for x in stations if x['id'] == 'LBudapest')
    a = np.frombuffer(out['LBudapest.bin'], dtype='<i2').reshape(-1, 4)
    k = (date(2003, 8, 13) - ymd(bp['start'])).days
    print('Budapest 2003-08-13 tx', a[k, 0] / 10, 'tn', a[k, 1] / 10)
    if not (a[k, 0] > 300):
        sys.exit('sanity check failed')
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w:gz', compresslevel=9) as tf:
        def add(name, data):
            ti = tarfile.TarInfo(name); ti.size = len(data); ti.mtime = int(time.time()); tf.addfile(ti, io.BytesIO(data))
        add('stations.json', json.dumps({'u': int(time.time()), 's': stations}, ensure_ascii=False).encode())
        for name, data in out.items():
            add(name, data)
    open('hu_daily.tar.gz', 'wb').write(buf.getvalue())
    print('hu_daily.tar.gz', len(buf.getvalue()), 'bytes,', len(stations), 'stations')


if __name__ == '__main__':
    main()
