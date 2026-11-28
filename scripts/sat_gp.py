#!/usr/bin/env python3
"""Műholdfigyelő: CelesTrak aktív műholdak -> tömör gp.json.gz (alacsony pálya, friss elemek).
Ugyanazt a formátumot adja, mint a weboldal sat/gp.php-ja, így az oldal innen is letöltheti."""
import csv, gzip, io, json, sys, time, urllib.request
from datetime import datetime, timezone

URLS = ['https://celestrak.org/NORAD/elements/gp.php?GROUP=active&FORMAT=csv',
        'https://celestrak.com/NORAD/elements/gp.php?GROUP=active&FORMAT=csv']


def get():
    last = None
    for u in URLS:
        for attempt in range(3):
            try:
                req = urllib.request.Request(u, headers={'User-Agent': 'terkep-adatok/1.0 (+https://mapandinfo.com; info@megatommedia.hu)'})
                with urllib.request.urlopen(req, timeout=90) as r:
                    data = r.read().decode('utf-8-sig')
                if len(data) > 10000:
                    return data
                last = 'short response: ' + data[:200]
            except Exception as e:  # noqa: BLE001
                last = e
            time.sleep(10 * (attempt + 1))
    sys.exit(f'download failed: {last}')


def parse(text):
    rows = []
    oldest = time.time() - 30 * 86400
    for r in csv.DictReader(io.StringIO(text)):
        try:
            mm = float(r['MEAN_MOTION'])
            ecc = float(r['ECCENTRICITY'])
            if mm < 11.25 or ecc > 0.25:
                continue
            ep = r['EPOCH'].strip().rstrip('Z')
            ts = datetime.fromisoformat(ep).replace(tzinfo=timezone.utc).timestamp()
            if ts < oldest:
                continue
            rows.append([r['OBJECT_NAME'].strip(), int(r['NORAD_CAT_ID']), ep, mm, ecc,
                         float(r['INCLINATION']), float(r['RA_OF_ASC_NODE']), float(r['ARG_OF_PERICENTER']),
                         float(r['MEAN_ANOMALY']), float(r['BSTAR']), float(r['MEAN_MOTION_DOT']), float(r['MEAN_MOTION_DDOT'])])
        except (KeyError, ValueError):
            continue
    return rows


rows = parse(get())
if len(rows) < 1000:
    sys.exit(f'too few rows: {len(rows)}')
out = json.dumps({'u': int(time.time()), 'n': len(rows), 's': rows}, separators=(',', ':'), ensure_ascii=False)
with open('gp.json.gz', 'wb') as f:
    f.write(gzip.compress(out.encode(), 9))
print('rows', len(rows))
