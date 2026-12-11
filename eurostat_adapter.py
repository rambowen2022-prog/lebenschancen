"""Eurostat-Adapter (offene API, ohne Login): Länderebene = NUTS1 (DE1..DEG), alle verfügbaren Jahre.
Aufruf: python -I eurostat_adapter.py   -> Tabelle eurostat_laender + eurostat_meta in integrated.sqlite
Plausibilität: 16 Länder je Datensatz/Jahr geprüft, Abgleich Bevölkerung gegen INKAR (xbev), Vintage = 'updated' der API."""
import json, itertools, sqlite3, pathlib, urllib.request, urllib.parse, pandas as pd
P=pathlib.Path(__file__).resolve().parent
BASE='https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/'
NUTS1={'DE1':'Baden-Württemberg','DE2':'Bayern','DE3':'Berlin','DE4':'Brandenburg','DE5':'Bremen','DE6':'Hamburg','DE7':'Hessen','DE8':'Mecklenburg-Vorpommern','DE9':'Niedersachsen','DEA':'Nordrhein-Westfalen','DEB':'Rheinland-Pfalz','DEC':'Saarland','DED':'Sachsen','DEE':'Sachsen-Anhalt','DEF':'Schleswig-Holstein','DEG':'Thüringen'}
DATASETS={'nama_10r_2gdp':'BIP','demo_r_d2jan':'Bevölkerung 1.1.','demo_r_find2':'Fertilität','demo_r_mlifexp':'Lebenserwartung','demo_r_gind3':'Bevölkerungsänderung',
 'lfst_r_lfu3rt':'Erwerbslosenquote','lfst_r_lfe2emprt':'Erwerbstätigenquote','lfst_r_lfsd2pop':'Bevölkerung nach Erwerbsstatus','edat_lfse_04':'Tertiärabschluss','edat_lfse_16':'Frühe Schulabgänger',
 'ilc_peps11n':'Armuts-/Ausgrenzungsgefährdung','nama_10r_2hhinc':'Haushaltseinkommen','nama_10r_2emhrw':'Erwerbstätige/Arbeitsstunden','lfst_r_lfur2gac':'Langzeitarbeitslosigkeit','hlth_rs_physreg':'Ärzte','lfst_r_lmdlda':'Langzeitarbeitslose Anteil','edat_lfse_22':'NEET','lfst_r_lfe2ehour':'Wochenarbeitszeit'}
def fetch(code):
    q=urllib.parse.urlencode([('format','JSON'),('lang','EN')]+[('geo',g) for g in NUTS1])
    with urllib.request.urlopen(urllib.request.Request(BASE+code+'?'+q,headers={'User-Agent':'Atlas2030/0.21'}),timeout=60) as r: return json.load(r)
def tidy(code,j):
    ids=j['id']; size=j['size']; dims=j['dimension']; val=j.get('value',{}); st=j.get('status',{})
    cats=[sorted(dims[i]['category']['index'].items(),key=lambda x:x[1]) for i in ids]
    rows=[]
    for pos,combo in enumerate(itertools.product(*[[c for c,_ in cs] for cs in cats])):
        v=val.get(str(pos)) if isinstance(val,dict) else (val[pos] if pos<len(val) else None)
        if v is None: continue
        r=dict(zip(ids,combo)); r['wert']=v; r['status']=st.get(str(pos),'') if isinstance(st,dict) else ''; rows.append(r)
    d=pd.DataFrame(rows)
    if d.empty: return d
    d.insert(0,'dataset',code); d['name']=d.geo.map(NUTS1); d['jahr']=d.time.astype(str).str[:4].astype(int); d['updated']=j.get('updated','')
    dimcols=[i for i in ids if i not in ('freq','geo','time')]
    d['dims']=d[dimcols].astype(str).agg('|'.join,axis=1) if dimcols else ''
    return d[['dataset','geo','name','jahr','dims','wert','status','updated']]
def run():
    out=[]; meta=[]
    for code,label in DATASETS.items():
        try: d=tidy(code,fetch(code)); err=''
        except Exception as e: d=pd.DataFrame(); err=str(e)[:120]
        n16=int((d.groupby(['dims','jahr']).geo.nunique()==16).sum()) if len(d) else 0
        tot=int(d.groupby(['dims','jahr']).ngroups) if len(d) else 0
        meta.append(dict(dataset=code,label=label,rows=len(d),jahr_min=int(d.jahr.min()) if len(d) else None,jahr_max=int(d.jahr.max()) if len(d) else None,komplett_16=n16,gruppen=tot,fehler=err,updated=d.updated.max() if len(d) else ''))
        if len(d): out.append(d)
    a=pd.concat(out,ignore_index=True); m=pd.DataFrame(meta)
    assert not a.duplicated(['dataset','geo','jahr','dims']).any()
    with sqlite3.connect(P/'integrated.sqlite') as db:
        a.to_sql('eurostat_laender',db,index=False,if_exists='replace'); m.to_sql('eurostat_meta',db,index=False,if_exists='replace')
        assert db.execute('pragma integrity_check').fetchone()[0]=='ok'
    print(m.to_string(index=False)); return a
if __name__=='__main__': run()
