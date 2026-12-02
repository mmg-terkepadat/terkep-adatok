#!/usr/bin/env python3
"""Áramár (mapandinfo.com): ENTSO-E Transparency Platform, másnapi (day-ahead) árak, órás átlag, EUR/MWh.
Kimenet: prices.json.gz  {u, z: {kód: {n, cc, d: {'YYYY-MM-DD': [24 ár vagy null]}}}}  (a helyi idő szerinti nap, CET/CEE zónánként)"""
import os, sys, json, gzip, time, urllib.request, urllib.parse, xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

TOK = os.environ.get('ENTSOE_TOKEN', '').strip()
if not TOK: raise SystemExit('Hiányzik az ENTSOE_TOKEN secret.')
Z = {  # kód: (EIC, név, ország, helyi időzóna)
 'AT': ('10YAT-APG------L', 'Austria', 'AT', 'Europe/Vienna'), 'BE': ('10YBE----------2', 'Belgium', 'BE', 'Europe/Brussels'),
 'BG': ('10YCA-BULGARIA-R', 'Bulgaria', 'BG', 'Europe/Sofia'), 'CH': ('10YCH-SWISSGRIDZ', 'Switzerland', 'CH', 'Europe/Zurich'),
 'CZ': ('10YCZ-CEPS-----N', 'Czechia', 'CZ', 'Europe/Prague'), 'DE': ('10Y1001A1001A82H', 'Germany & Luxembourg', 'DE', 'Europe/Berlin'),
 'DK1': ('10YDK-1--------W', 'Denmark West', 'DK', 'Europe/Copenhagen'), 'DK2': ('10YDK-2--------M', 'Denmark East', 'DK', 'Europe/Copenhagen'),
 'EE': ('10Y1001A1001A39I', 'Estonia', 'EE', 'Europe/Tallinn'), 'ES': ('10YES-REE------0', 'Spain', 'ES', 'Europe/Madrid'),
 'FI': ('10YFI-1--------U', 'Finland', 'FI', 'Europe/Helsinki'), 'FR': ('10YFR-RTE------C', 'France', 'FR', 'Europe/Paris'),
 'GR': ('10YGR-HTSO-----Y', 'Greece', 'GR', 'Europe/Athens'), 'HR': ('10YHR-HEP------M', 'Croatia', 'HR', 'Europe/Zagreb'),
 'HU': ('10YHU-MAVIR----U', 'Hungary', 'HU', 'Europe/Budapest'), 'IE': ('10Y1001A1001A59C', 'Ireland', 'IE', 'Europe/Dublin'),
 'IT': ('10Y1001A1001A73I', 'Italy (North)', 'IT', 'Europe/Rome'), 'LT': ('10YLT-1001A0008Q', 'Lithuania', 'LT', 'Europe/Vilnius'),
 'LV': ('10YLV-1001A00074', 'Latvia', 'LV', 'Europe/Riga'), 'NL': ('10YNL----------L', 'Netherlands', 'NL', 'Europe/Amsterdam'),
 'NO1': ('10YNO-1--------2', 'Norway (Oslo)', 'NO', 'Europe/Oslo'), 'NO2': ('10YNO-2--------T', 'Norway (Kristiansand)', 'NO', 'Europe/Oslo'),
 'NO3': ('10YNO-3--------J', 'Norway (Trondheim)', 'NO', 'Europe/Oslo'), 'NO4': ('10YNO-4--------9', 'Norway (Tromsø)', 'NO', 'Europe/Oslo'),
 'NO5': ('10Y1001A1001A48H', 'Norway (Bergen)', 'NO', 'Europe/Oslo'), 'PL': ('10YPL-AREA-----S', 'Poland', 'PL', 'Europe/Warsaw'),
 'PT': ('10YPT-REN------W', 'Portugal', 'PT', 'Europe/Lisbon'), 'RO': ('10YRO-TEL------P', 'Romania', 'RO', 'Europe/Bucharest'),
 'RS': ('10YCS-SERBIATSOV', 'Serbia', 'RS', 'Europe/Belgrade'), 'SE1': ('10Y1001A1001A44P', 'Sweden (Luleå)', 'SE', 'Europe/Stockholm'),
 'SE2': ('10Y1001A1001A45N', 'Sweden (Sundsvall)', 'SE', 'Europe/Stockholm'), 'SE3': ('10Y1001A1001A46L', 'Sweden (Stockholm)', 'SE', 'Europe/Stockholm'),
 'SE4': ('10Y1001A1001A47J', 'Sweden (Malmö)', 'SE', 'Europe/Stockholm'), 'SI': ('10YSI-ELES-----O', 'Slovenia', 'SI', 'Europe/Ljubljana'),
 'SK': ('10YSK-SEPS-----K', 'Slovakia', 'SK', 'Europe/Bratislava'),
}
DAYS = 35
now = datetime.now(timezone.utc)
start = (now - timedelta(days=DAYS)).replace(hour=0, minute=0, second=0, microsecond=0)
end = (now + timedelta(days=2)).replace(hour=0, minute=0, second=0, microsecond=0)

def fetch(eic):
    q = urllib.parse.urlencode({'securityToken': TOK, 'documentType': 'A44', 'in_Domain': eic, 'out_Domain': eic,
                                'periodStart': start.strftime('%Y%m%d%H%M'), 'periodEnd': end.strftime('%Y%m%d%H%M')})
    for i in range(3):
        try:
            with urllib.request.urlopen('https://web-api.tp.entsoe.eu/api?' + q, timeout=120) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            body = e.read()[:300]
            print('HTTP', e.code, eic, body.decode('utf-8', 'replace').replace(TOK, '***'))
            if e.code in (400, 401, 403): return None
        except Exception as e:
            print('hiba', eic, e)
        time.sleep(5 * (i + 1))
    return None

def parse(xml):
    root = ET.fromstring(xml)
    ns = {'n': root.tag.split('}')[0].strip('{')}
    pts = {}  # UTC idő (perc pontosság) -> ár
    for ts in root.findall('n:TimeSeries', ns):
        for per in ts.findall('n:Period', ns):
            st = datetime.strptime(per.find('n:timeInterval/n:start', ns).text, '%Y-%m-%dT%H:%MZ').replace(tzinfo=timezone.utc)
            en = datetime.strptime(per.find('n:timeInterval/n:end', ns).text, '%Y-%m-%dT%H:%MZ').replace(tzinfo=timezone.utc)
            res = per.find('n:resolution', ns).text
            step = {'PT60M': 60, 'PT30M': 30, 'PT15M': 15}.get(res)
            if not step: continue
            n = int((en - st).total_seconds() // 60 // step)
            got = {}
            for p in per.findall('n:Point', ns):
                got[int(p.find('n:position', ns).text)] = float(p.find('n:price.amount', ns).text)
            last = None
            for k in range(1, n + 1):  # A03 görbe: hiányzó pont = előző érték
                if k in got: last = got[k]
                if last is not None: pts[st + timedelta(minutes=step * (k - 1))] = (last, step)
    return pts

out = {}
for code, (eic, name, cc, tz) in Z.items():
    x = fetch(eic)
    if not x: continue
    try:
        pts = parse(x)
    except Exception as e:
        print('feldolgozási hiba', code, e); continue
    if not pts: print('nincs adat', code); continue
    hours = {}
    for t, (v, step) in pts.items():
        lt = t.astimezone(ZoneInfo(tz))
        key = (lt.strftime('%Y-%m-%d'), lt.hour)
        hours.setdefault(key, []).append(v)
    days = {}
    for (d, h), vs in hours.items():
        days.setdefault(d, [None] * 24)[h] = round(sum(vs) / len(vs), 2)
    out[code] = {'n': name, 'cc': cc, 'tz': tz, 'd': dict(sorted(days.items()))}
    last = max(days)
    print(code, len(days), 'nap, utolsó', last, 'átlag', round(sum(v for v in days[last] if v is not None) / max(1, sum(1 for v in days[last] if v is not None)), 1))
    time.sleep(0.5)
if len(out) < 10: raise SystemExit('túl kevés zóna: %d' % len(out))
with gzip.open('prices.json.gz', 'wt', encoding='utf-8') as f:
    json.dump({'u': int(time.time()), 'z': out}, f, separators=(',', ':'))
print('kész', len(out))
