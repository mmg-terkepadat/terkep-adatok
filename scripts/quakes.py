#!/usr/bin/env python3
"""Földrengés-adatok a terkepinfo.hu / mapandinfo.com számára.

Források:
  - USGS FDSN Event (közkincs, https://earthquake.usgs.gov/fdsnws/event/1/)
  - EMSC-CSEM SeismicPortal FDSN Event (CC BY 4.0, https://www.seismicportal.eu)

Kimenet (a data-latest kiadásba):
  quakes-recent.csv.gz  – az elmúlt 35 nap (naponta frissül)
  quakes-hist.csv.gz    – 1976 óta (hetente épül újra; `hist` módban)
Mindkettő CSV: t (unix), lat, lon, mélység km, magnitúdó, régió, forrás (u/e)
"""
import csv, gzip, io, math, sys, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

UA = {'User-Agent': 'terkep-adatok/1.0 (+https://mapandinfo.com; info@megatommedia.hu)'}
USGS = 'https://earthquake.usgs.gov/fdsnws/event/1/query'
EMSC = 'https://www.seismicportal.eu/fdsnws/event/1/query'
EUROPE = dict(minlatitude=25, maxlatitude=72, minlongitude=-32, maxlongitude=50)
CARPATHIAN = dict(minlatitude=43.5, maxlatitude=51, minlongitude=13, maxlongitude=27.5)


def fetch(url, params, tries=4):
    q = url + '?' + urllib.parse.urlencode(params)
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(q, headers=UA), timeout=120) as r:
                if r.status == 204:
                    return ''
                return r.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            if e.code == 204:
                return ''
            last = e
        except Exception as e:  # noqa: BLE001
            last = e
        time.sleep(8 * (i + 1))
    print(f'WARN fetch failed {q}: {last}', file=sys.stderr)
    return None


def iso(d):
    return d.strftime('%Y-%m-%dT%H:%M:%S')


def ts(s):
    s = s.strip().replace('Z', '')
    if '.' in s:
        s = s[:s.index('.')]
    return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp())


def usgs(start, end, minmag, box=None, split=0):
    p = dict(format='csv', starttime=iso(start), endtime=iso(end), minmagnitude=minmag, orderby='time-asc', limit=20000)
    if box:
        p.update(box)
    txt = fetch(USGS, p)
    if txt is None:
        return None
    rows = []
    for r in csv.DictReader(io.StringIO(txt)):
        try:
            if r.get('type', 'earthquake') not in ('earthquake', ''):
                continue
            rows.append([ts(r['time']), round(float(r['latitude']), 3), round(float(r['longitude']), 3),
                         round(float(r['depth'] or 0)), round(float(r['mag']), 1), (r['place'] or '')[:80], 'u'])
        except (ValueError, KeyError):
            continue
    if len(rows) >= 19900 and split < 4:      # elérte a korlátot: félbevágjuk az időszakot
        mid = start + (end - start) / 2
        a = usgs(start, mid, minmag, box, split + 1)
        b = usgs(mid, end, minmag, box, split + 1)
        return None if a is None or b is None else a + b
    return rows


def emsc(start, end, minmag, box, split=0):
    p = dict(format='text', start=iso(start), end=iso(end), minmag=minmag, limit=20000, orderby='time-asc',
             minlat=box['minlatitude'], maxlat=box['maxlatitude'], minlon=box['minlongitude'], maxlon=box['maxlongitude'])
    txt = fetch(EMSC, p)
    if txt is None:
        return None
    rows = []
    for line in txt.splitlines():
        if not line or line.startswith('#'):
            continue
        f = line.split('|')
        if len(f) < 13:
            continue
        try:
            rows.append([ts(f[1]), round(float(f[2]), 3), round(float(f[3]), 3), round(float(f[4] or 0)),
                         round(float(f[10]), 1), f[12].strip().title()[:80], 'e'])
        except ValueError:
            continue
    if len(rows) >= 19900 and split < 4:
        mid = start + (end - start) / 2
        a = emsc(start, mid, minmag, box, split + 1)
        b = emsc(mid, end, minmag, box, split + 1)
        return None if a is None or b is None else a + b
    return rows


def dedup(rows):
    """Ugyanaz a rengés két katalógusból: 40 mp-en és 80 km-en belül – az EMSC-sort tartjuk meg."""
    rows.sort(key=lambda r: r[0])
    out = []
    for r in rows:
        dup = False
        for k in range(len(out) - 1, -1, -1):
            o = out[k]
            if r[0] - o[0] > 40:
                break
            dlat = (r[1] - o[1]) * 111.2
            dlon = (r[2] - o[2]) * 111.2 * math.cos(math.radians(r[1]))
            if dlat * dlat + dlon * dlon < 80 * 80:
                dup = True
                if r[6] == 'e' and o[6] == 'u':
                    out[k] = r
                break
        if not dup:
            out.append(r)
    return out


def write(name, rows):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator='\n')
    w.writerow(['t', 'lat', 'lon', 'depth', 'mag', 'region', 'src'])
    w.writerows(rows)
    with open(name, 'wb') as f:
        f.write(gzip.compress(buf.getvalue().encode(), 9))
    print(name, len(rows))


def recent():
    now = datetime.now(timezone.utc).replace(microsecond=0)
    start = now - timedelta(days=35)
    parts = [usgs(start, now, 2.5), emsc(start, now, 2.0, EUROPE), emsc(start, now, 1.0, CARPATHIAN)]
    ok = [p for p in parts if p is not None]
    if not ok or parts[0] is None and parts[1] is None:
        sys.exit('recent: no source answered')
    rows = dedup([r for p in ok for r in p])
    if len(rows) < 500:
        sys.exit(f'recent: too few rows ({len(rows)})')
    write('quakes-recent.csv.gz', rows)


def hist():
    now = datetime.now(timezone.utc).replace(microsecond=0)
    rows, missing = [], 0
    for y in range(1976, now.year + 1):
        a, b = datetime(y, 1, 1, tzinfo=timezone.utc), min(datetime(y + 1, 1, 1, tzinfo=timezone.utc), now)
        for part in (usgs(a, b, 4.5), usgs(a, b, 3.0, EUROPE)):
            if part is None:
                missing += 1
            else:
                rows += part
        if y >= 2000:
            for part in (emsc(a, b, 3.0, EUROPE), emsc(a, b, 1.5, CARPATHIAN)):
                if part is None:
                    missing += 1
                else:
                    rows += part
        print(y, len(rows), flush=True)
        time.sleep(1)
    if missing > 6:
        sys.exit(f'hist: {missing} requests failed')
    rows = dedup(rows)
    if len(rows) < 100000:
        sys.exit(f'hist: too few rows ({len(rows)})')
    write('quakes-hist.csv.gz', rows)


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'recent'
    {'recent': recent, 'hist': hist}[mode]()
