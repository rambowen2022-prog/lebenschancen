"""Zuordnung Eurostat-NUTS3 <-> INKAR-Kreis über exakt gleiche Einwohnerzahl (Eurostat 1.1.t+1 = INKAR 31.12.t) innerhalb des Landes.
Aufruf: python -I nuts3_crosswalk.py <kreise.csv.gz>   -> Tabelle nuts3_crosswalk (Pflicht: eindeutig und in >=5 Jahren bestätigt)"""
import sys, sqlite3, pathlib, pandas as pd
P=pathlib.Path(__file__).resolve().parent
NL={'DE1':'08','DE2':'09','DE3':'11','DE4':'12','DE5':'04','DE6':'02','DE7':'06','DE8':'13','DE9':'03','DEA':'05','DEB':'07','DEC':'10','DED':'14','DEE':'15','DEF':'01','DEG':'16'}
def run(path):
    k=pd.read_csv(path,sep=';',decimal=',',dtype={'kennziffer':str,'id':str},keep_default_na=False,na_values=[''])
    k=k[(k.kuerzel=='xbev')&(k.indikator=='Bevölkerung gesamt')].drop_duplicates(['kennziffer','jahr'])[['kennziffer','name','jahr','wert']]
    k=k.rename(columns={'jahr':'jk'}); k['land']=k.kennziffer.str[:2]; k['wert']=k.wert.round().astype('int64')
    with sqlite3.connect(P/'integrated.sqlite') as db:
        e=pd.read_sql("select geo,jahr,wert from eurostat_nuts3 where dataset in ('demo_r_pjangrp3','demo_r_pjanaggr3') and (dims like '%|TOTAL' or dims like 'TOTAL|%' or dims like '%TOTAL%')",db)
    e=e.drop_duplicates(['geo','jahr']); e['land']=e.geo.str[:3].map(NL); e['wert']=e.wert.round().astype('int64'); e['jk']=e.jahr-1
    m=e.merge(k,on=['land','jk','wert'])
    c=m.groupby(['geo','kennziffer','name']).size().reset_index(name='jahre')
    # eindeutig: je NUTS3 genau ein Kreis mit Maximum, je Kreis genau ein NUTS3
    best=c.sort_values('jahre',ascending=False).drop_duplicates('geo'); best=best.sort_values('jahre',ascending=False).drop_duplicates('kennziffer')
    ok=best[best.jahre>=5]; 
    print('Eurostat-Regionen',e.geo.nunique(),'| INKAR-Kreise',k.kennziffer.nunique(),'| zugeordnet (>=5 Jahre bestätigt)',len(ok),'| Medianjahre',ok.jahre.median())
    amb=c[c.geo.isin(ok.geo)&~c.set_index(['geo','kennziffer']).index.isin(ok.set_index(['geo','kennziffer']).index)]
    print('konkurrierende Treffer bei zugeordneten NUTS3:',len(amb))
    rest=sorted(set(e.geo)-set(ok.geo)); print('nicht zugeordnet NUTS3:',len(rest),rest[:20]); print('nicht zugeordnet Kreise:',sorted(set(k.kennziffer)-set(ok.kennziffer))[:20])
    with sqlite3.connect(P/'integrated.sqlite') as db: ok.to_sql('nuts3_crosswalk',db,index=False,if_exists='replace')
    return ok
if __name__=='__main__': run(sys.argv[1])
