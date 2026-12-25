"""Append verified public price observations, never infer prices or availability.
Offline, no paid services, no credentials. Future authorized feeds must provide
the same schema and be added explicitly; this script does not scrape websites.
"""
import json
import math
import datetime as dt
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
FIELDS = ('observedDay','origin','title','dest','type','room','departure','returnDate','duration','durationUnit','price','currency','unit','occupancy','taxStatus','source','url','tripType','arrival','kind','legacyId','notes')
TYPES = {'Tout inclus','Hôtel','Vol + hôtel','Vol','Autocar','Croisière','Excursion'}

def date_ok(x):
    try:
        return isinstance(x,str) and dt.date.fromisoformat(x).isoformat()==x
    except (TypeError, ValueError):
        return False

def validate(r):
    if not isinstance(r,dict): return None
    if r.get('kind')!='releve-public' or not date_ok(r.get('observedDay')): return None
    p=r.get('price')
    if type(p) not in (int,float) or not math.isfinite(p) or not 0<p<1_000_000: return None
    if r.get('currency') not in {'CAD','USD','MXN','EUR','DOP'} or r.get('type') not in TYPES: return None
    if not all(isinstance(r.get(k),str) and r[k].strip() for k in ('title','source','unit','occupancy','taxStatus')): return None
    if any(not isinstance(v,str) for k,v in r.items() if k in FIELDS and k not in ('price','duration')): return None
    try:
        u=urlparse(r.get('url',''))
        if u.scheme!='https' or not u.hostname or u.username or u.password or u.port: return None
    except ValueError: return None
    if any(r.get(k) and not date_ok(r[k]) for k in ('departure','returnDate')): return None
    if r.get('duration') is not None and (type(r['duration']) is not int or not 0<r['duration']<=365): return None
    if r.get('durationUnit','') not in ('','jours','nuits'): return None
    return {k:r[k] if k in ('price','duration') else r[k].strip()[:700] for k in FIELDS if k in r}

def key(r):
    # Different sources, currencies, rooms, dates, fares or amounts remain separate.
    return tuple(r.get(k,'') for k in FIELDS if k not in ('legacyId','notes','url','dest'))

def merge(*lists):
    out={}
    for records in lists:
        for row in records:
            r=validate(row)
            if r: out.setdefault(key(r),r)
    return sorted(out.values(),key=lambda r:(r['observedDay'],r['title'],r.get('departure',''),r['price']))

def read(path):
    if not path.exists(): return []
    p=json.loads(path.read_text(encoding='utf-8'))
    if p.get('version')!=1 or not isinstance(p.get('records'),list): raise ValueError('Archive invalide: '+str(path))
    return p['records']

def main():
    out=ROOT/'price_history.json'
    # An unchanged source file never generates a new date or duplicate reading.
    rows=merge(read(out),read(ROOT/'price_observations.json'))
    payload={'version':1,'records':rows}
    out.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f'{len(rows)} prix archivés; aucune disponibilité inventée.')

if __name__=='__main__': main()
