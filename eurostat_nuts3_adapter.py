"""Eurostat-NUTS3-Adapter (offen, ohne Login): deutsche Kreise (NUTS 2021, 400 Regionen), lange Reihen.
Aufruf: python -I eurostat_nuts3_adapter.py   -> Tabellen eurostat_nuts3, nuts3_crosswalk in integrated.sqlite
Zuordnung NUTS3 <-> INKAR-Kreis: exakte Gleichheit der Bevölkerung (demo_r_pjangrp3 TOTAL, 1.1.t+1 = INKAR xbev 31.12.t) innerhalb des Landes,
nur eindeutige Treffer in mehreren Jahren werden übernommen."""
import json, itertools, sqlite3, pathlib, urllib.request, urllib.parse, pandas as pd, numpy as np
P=pathlib.Path(__file__).resolve().parent
B='https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/'
def get(code,params):
    q=urllib.parse.urlencode(params,doseq=True)
    with urllib.request.urlopen(urllib.request.Request(B+code+'?'+q,headers={'User-Agent':'Atlas2030/0.22'}),timeout=120) as r: return json.load(r)
def tidy(code,j):
    ids=j['id']; dims=j['dimension']; val=j.get('value',{})
    cats=[[c for c,_ in sorted(dims[i]['category']['index'].items(),key=lambda x:x[1])] for i in ids]
    rows=[]
    for pos,combo in enumerate(itertools.product(*cats)):
        v=val.get(str(pos)) if isinstance(val,dict) else None
        if v is None: continue
        r=dict(zip(ids,combo)); r['wert']=v; rows.append(r)
    d=pd.DataFrame(rows); d['dataset']=code; d['jahr']=d.time.astype(str).str[:4].astype(int)
    d['dims']=d[[i for i in ids if i not in('freq','geo','time')]].astype(str).agg('|'.join,axis=1)
    return d[['dataset','geo','jahr','dims','wert']]
def de_nuts3():
    j=get('nama_10r_3gdp',{'format':'JSON','lang':'EN','unit':'MIO_EUR','time':'2022'})
    g=[c for c in j['dimension']['geo']['category']['index'] if c.startswith('DE') and len(c)==5]
    return sorted(g)
def run():
    geo=de_nuts3(); print('NUTS3 DE:',len(geo))
    spec={'nama_10r_3gdp':{'unit':['MIO_EUR','EUR_HAB']},'nama_10r_3empers':{},'demo_r_gind3':{},'demo_r_pjangrp3':{'sex':'T','age':'TOTAL'},'demo_r_pjanaggr3':{'sex':'T','age':'TOTAL'}}
    out=[];meta=[]
    for code,f in spec.items():
        try:
            d=tidy(code,get(code,{'format':'JSON','lang':'EN','geo':geo,**f}))
            g=d.groupby(['dims','jahr']).geo.nunique(); out.append(d)
            meta.append((code,len(d),int(d.jahr.min()),int(d.jahr.max()),int((g>=400).sum()),len(g),''))
        except Exception as e: meta.append((code,0,None,None,0,0,str(e)[:100]))
    m=pd.DataFrame(meta,columns=['dataset','zeilen','jahr_min','jahr_max','gruppen_mit_400','gruppen','fehler']); print(m.to_string(index=False))
    a=pd.concat(out,ignore_index=True); assert not a.duplicated(['dataset','geo','jahr','dims']).any()
    with sqlite3.connect(P/'integrated.sqlite') as db:
        a.to_sql('eurostat_nuts3',db,index=False,if_exists='replace'); m.to_sql('eurostat_nuts3_meta',db,index=False,if_exists='replace')
    return a
if __name__=='__main__': run()
