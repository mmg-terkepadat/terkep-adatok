#!/usr/bin/env python3
"""Átfúrós oldal (ellenpont) adatai:
  etopo10.i16.gz      – NOAA ETOPO 2022 (közkincs) domborzat/tengermélység 10 ívpercenként,
                        int16 méter, sorok északról délre (90 -> -90), oszlopok -180 -> 180; 2160 x 1080
  cities15000.json.gz – GeoNames cities15000 (CC BY 4.0): [név, országkód, lat, lon, népesség, időzóna]
"""
import gzip, io, json, sys, urllib.request, zipfile
import numpy as np

UA = {'User-Agent': 'terkep-adatok/1.0 (+https://mapandinfo.com; info@megatommedia.hu)'}
ETOPO = 'https://www.ngdc.noaa.gov/thredds/fileServer/global/ETOPO2022/60s/60s_surface_elev_netcdf/ETOPO_2022_v1_60s_N90W180_surface.nc'
CITIES = 'https://download.geonames.org/export/dump/cities15000.zip'


def get(url, to):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=600) as r, open(to, 'wb') as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)


def etopo():
    get(ETOPO, 'etopo.nc')
    import netCDF4
    ds = netCDF4.Dataset('etopo.nc')
    z = ds.variables['z']
    lat = ds.variables['lat'][:]
    ny, nx = z.shape                      # 10800 x 21600, lat délről északra
    out = np.zeros((1080, 2160), dtype=np.int16)
    for j in range(1080):
        rows = z[j * 10:(j + 1) * 10, :].astype(np.float32)
        out[j, :] = np.round(rows.reshape(10, 2160, 10).mean(axis=(0, 2))).astype(np.int16)
    if lat[0] < lat[-1]:
        out = out[::-1, :]                # északról délre
    with open('etopo10.i16.gz', 'wb') as f:
        f.write(gzip.compress(out.astype('<i2').tobytes(), 9))
    # ellenőrzés: Budapest ~100-300 m, Mariana-árok < -8000 m, Mount Everest-környék > 4000 m
    def at(la, lo):
        return int(out[min(1079, int((90 - la) * 6)), min(2159, int((lo + 180) * 6))])
    print('Budapest', at(47.5, 19.05), 'Mariana', at(11.35, 142.2), 'Himalaya', at(27.99, 86.92), 'Atlantic', at(30, -40))
    if not (0 < at(47.5, 19.05) < 600 and at(11.35, 142.2) < -6000 and at(30, -40) < -2000):
        sys.exit('etopo sanity check failed')


def cities():
    get(CITIES, 'c.zip')
    rows = []
    with zipfile.ZipFile('c.zip') as z:
        for line in z.read('cities15000.txt').decode('utf-8').splitlines():
            f = line.split('\t')
            if len(f) < 18:
                continue
            rows.append([f[1], f[8], round(float(f[4]), 4), round(float(f[5]), 4), int(f[14] or 0), f[17]])
    if len(rows) < 20000:
        sys.exit(f'too few cities {len(rows)}')
    with open('cities15000.json.gz', 'wb') as f:
        f.write(gzip.compress(json.dumps(rows, ensure_ascii=False, separators=(',', ':')).encode(), 9))
    print('cities', len(rows))


if __name__ == '__main__':
    cities()
    etopo()
