#!/usr/bin/env python3
"""KSH Népszámlálás 2022 – egyszeri letöltés a „Ha X 100 ember lenne” oldalhoz.

Forrás: nepszamlalas2022.ksh.hu/adatbazis (KSH, 2022. évi népszámlálás).
Kimenet: ksh100.json.gz (csak nem érzékeny mutatók; vallás, nemzetiség,
anyanyelv, állampolgárság NINCS benne).
"""
import gzip, json, re, sys, time, urllib.request

BASE = 'https://nepszamlalas2022.ksh.hu/api'
UA = {'User-Agent': 'Mozilla/5.0 (terkep-adatok; KSH census one-off download)'}


def get(path, tries=4):
    for i in range(tries):
        try:
            req = urllib.request.Request(BASE + path, headers=UA)
            with urllib.request.urlopen(req, timeout=600) as r:
                return json.loads(r.read().decode('utf-8'))
        except Exception as e:  # noqa
            print('retry', path[:80], e, file=sys.stderr)
            time.sleep(10 * (i + 1))
    raise SystemExit('letöltés sikertelen: ' + path)


VER = get('/version')['version']
print('version', VER)


def structure(fid):
    d = get('/structure/%s/%s' % (fid, VER))['data']
    dims = [x['id'] for x in d['dataStructures'][0]['dataStructureComponents']['dimensionList']['dimensions']]
    return d, dims


def flow(fid, fixed):
    d, dims = structure(fid)
    parts = []
    for x in dims:
        if x.startswith('TIME_PERIOD'):
            parts.append(x + ':2022')
        elif x in fixed:
            parts.append(x + ':' + fixed[x])
        else:
            parts.append(x)
    rows = get('/dataflows/%s/%s/d/%s' % (fid, VER, ','.join(parts)))
    print(fid, len(rows), 'rows')
    return d, dims, rows


def val(o):
    if o.get('OBS_STATUS'):
        return None  # KSH adatvédelmi okból nem közli
    v = o.get('OBS_VALUE')
    return None if v in (None, '') else int(float(v))


def names(d):
    out = {}
    for c in d.get('codelists', []):
        out[c['id']] = {k['id']: [(k.get('names') or {}).get('hu') or k.get('name'), k.get('parent')] for k in c['codes']}
    return out


SENS = re.compile(r'^(VALL|REL|NEMZ|BEG|EG|FMF|MT|ANY|NYELV|ALLAMP|FOR|EU_FOR|NEU|NAT)')
out = {'version': VER, 'source': 'KSH, 2022. évi népszámlálás (nepszamlalas2022.ksh.hu)'}

# 1. Települési népességi adatok
d, dims, rows = flow('WBS003', {})
cl = names(d)
out['geo'] = cl.get('CL_TERUL_GEO5', {})
out['codes'] = {k: v for k, v in cl.get('CL_TEL_SZ_ADAT', {}).items() if not SENS.match(k) and not SENS.match(v[1] or '')}
pop = {}
for o in rows:
    k = o['TEL_SZ_ADAT']
    if k not in out['codes']:
        continue
    pop.setdefault(o['TERUL_GEO5'], {})[k] = val(o)
out['pop'] = pop

# 2. Ingázás
d, dims, rows = flow('WBS026', {})
geo = [x for x in dims if x.startswith('TERUL')][0]
oth = [x for x in dims if not x.startswith('TIME') and x != geo][0]
ing = {}
for o in rows:
    k = o[oth]
    if k in ('0_ING_T', '1_ING_T', '2_ING_T', '3_ING_T', '4_ING_T'):
        ing.setdefault(o[geo], {})[k] = val(o)
out['ing'] = ing
out['ing_geo'] = names(d).get('CL_' + geo, {})

# 3. Háztartások
d, dims, rows = flow('WBH002', {})
hh = {}
for o in rows:
    k = o['TEL_H_ADAT']
    if k in ('HTAGOK_V1', 'H1', 'HJC_TSH', 'OWN', 'RENT', 'OTH'):
        hh.setdefault(o['TERUL_GEO5'], {})[k] = val(o)
out['hh'] = hh

# 4. Településtípus (országos/vármegyei, teljes népesség)
d, dims, rows = flow('WBS002', {})
cl2 = names(d)
root = lambda dim: {k for k, v in cl2.get('CL_' + dim, {}).items() if not v[1]}
rS, rA = root('NEME_SEX'), root('KEV_AGE')
tt = {}
for o in rows:
    if o['NEME_SEX'] in rS and o['KEV_AGE'] in rA:
        tt.setdefault(o['TERUL_GEO3'], {})[o['TERUL_TELTIP2']] = val(o)
print('teltip roots', rS, rA, len(tt))
out['teltip'] = tt

# 5. Kombinált tábla az „És te?” részhez (15+, vármegye × településtípus)
SEX = ['M', 'F']
AGE = ['Y15-19', 'Y20-24', 'Y25-29', 'Y30-34', 'Y35-39', 'Y40-44', 'Y45-49', 'Y50-54', 'Y55-59', 'Y60-64', 'Y65-69', 'Y_GE70']
CS = ['SIN', 'MAR_REP', 'WID_DTHREP', 'DIV_DISREP']
ISK = ['LISK1', 'LISK2', 'LISK3', 'LISK4', 'LISK5']
GA = ['EMP', 'UNE', 'INACI', 'INACE']
d, dims, rows = flow('WBS004', {'TERM_KAT1': 'TOTAL'})
idx = lambda L: {c: i for i, c in enumerate(L)}
iS, iA, iC, iI, iG = map(idx, (SEX, AGE, CS, ISK, GA))
N = len(SEX) * len(AGE) * len(CS) * len(ISK) * len(GA)
x4 = {}
tot = {}
for o in rows:
    g, t = o['TERUL_GEO3'], o['TERUL_TELTIP2']
    s, a, c, i, e = o['NEME_SEX'], o['KEV_AGE_FOGL_MUNK'], o['CSPOT15_LMS1'], o['BISKV15_V1'], o['GAKT15_V1']
    v = val(o)
    if v is None:
        raise SystemExit('WBS004: nem várt hiányzó érték')
    if 'TOTAL' in (s, a, c, i, e):
        if (s, a, c, i, e) == ('TOTAL',) * 5:
            tot[g + '|' + t] = v
        continue
    arr = x4.setdefault(g + '|' + t, [0] * N)
    arr[(((iS[s] * len(AGE) + iA[a]) * len(CS) + iC[c]) * len(ISK) + iI[i]) * len(GA) + iG[e]] = v
for k, arr in x4.items():
    if sum(arr) != tot.get(k, -1):
        raise SystemExit('WBS004 összeg-ellenőrzés hiba: ' + k)
out['x4'] = {'dims': {'sex': SEX, 'age': AGE, 'cs': CS, 'isk': ISK, 'ga': GA}, 'cells': x4}

with gzip.open('ksh100.json.gz', 'wt', encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
print('kész')
