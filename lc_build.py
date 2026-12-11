"""Baut Prognose, Kreis-/Land-Merkmale und die Oberfläche (lebenschancen_ui.html, eigenständig, ohne Server).
Aufruf: python3 -I lc_build.py"""
import sys, pathlib, json, sqlite3, datetime, hashlib, numpy as np, pandas as pd
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
import lebenschancen_system as L
P=L.P; db=sqlite3.connect(P/'integrated.sqlite')
LAND={'01':'Schleswig-Holstein','02':'Hamburg','03':'Niedersachsen','04':'Bremen','05':'Nordrhein-Westfalen','06':'Hessen','07':'Rheinland-Pfalz','08':'Baden-Württemberg','09':'Bayern','10':'Saarland','11':'Berlin','12':'Brandenburg','13':'Mecklenburg-Vorpommern','14':'Sachsen','15':'Sachsen-Anhalt','16':'Thüringen'}
out=L.prognose(); bt=json.load(open(P/'lc_backtest_summary.json'))
out['warn']=(out.wachstum_2030<=out.wachstum_2030.quantile(.2)).astype(int)   # Frühwarnung auf Atlas-eigener (rückgeprüfter) Prognose
import lc_qube_pruefung as Q
q=Q.qube().set_index('land'); et=pd.read_sql("select zeit,regio_code,wert from regdb_kreise where table_code='13312-01-05-4' and length(regio_code)=2 and merkmale='Insgesamt'",db).pivot_table(index='regio_code',columns='zeit',values='wert')
r2324=(et['2024']/et['2023']-1); out['g_eigen']=out.wachstum_2030
tgt=(q.qube_et_2030/q.qube_et_2023)/(1+r2324); cur=out.assign(x=out.et_2024_tsd*np.exp(out.g_eigen)).groupby('land').x.sum()/out.groupby('land').et_2024_tsd.sum()
delta=np.log(tgt/cur); out['delta_qube']=out.land.map(delta); out['wachstum_2030']=out.g_eigen+out.delta_qube; out['band_lo']+=out.delta_qube; out['band_hi']+=out.delta_qube
out.to_csv(P/'lc_prognose_kreis_branche.csv',index=False)
qp=dict(spearman=float(pd.concat([q.qube_et_2030/q.qube_et_2023-1,cur-1],axis=1).corr(method='spearman').iloc[0,1]),niveau_eigen_minus_qube_pp=float(((cur-1)*100-((q.qube_et_2030/q.qube_et_2023-1)*100)).mean()))
# Kreis-Merkmale (INKAR, jeweils letztes Jahr mit Wert)
s=pd.read_sql("select kuerzel,regio_code,jahr,wert from inkar_kreise_sel",db).dropna(subset=['wert']).sort_values('jahr')
last=s.groupby(['kuerzel','regio_code']).tail(1).pivot(index='regio_code',columns='kuerzel',values='wert'); yrs=s.groupby('kuerzel').jahr.max().to_dict()
kr=out.drop_duplicates('regio_code')[['regio_code','name','land']].set_index('regio_code').join(last[['m_mietpr','m_ek','m_ek_2555','m_ek_5565','m_ek_akad','m_ek_oakad','q_kaufkraft','q_pendlersaldo','q_azubi_1525','q_HH','q_HH1','a_hh_kind','a_hheink_niedrig','d_KW_BL','q_SGBII']],how='left')
alq=out.drop_duplicates('regio_code').set_index('regio_code').alq_2025_ba; bev=out.drop_duplicates('regio_code').set_index('regio_code').bev_aend_2030_pct
al=pd.read_sql("select kennziffer,jahr,monat,arbeitslose from ba_arbeitslose_kreise_monat",db); al['regio_code']=al.kennziffer.str[:5]
J,M_=al.sort_values(['jahr','monat']).iloc[-1][['jahr','monat']].astype(int); cur=al[(al.jahr==J)&(al.monat==M_)].set_index('regio_code').arbeitslose; prv=al[(al.jahr==J-1)&(al.monat==M_)].set_index('regio_code').arbeitslose
kr['alo_yoy']=((cur/prv-1)*100).reindex(kr.index).values; BA_STAND=f'{M_:02d}/{J}'
kr['alq']=alq; kr['bev']=bev; miss={c:int(kr[c].isna().sum()) for c in kr.columns if c not in('name','land')}
kr=kr.reset_index(); idx={c:i for i,c in enumerate(kr.regio_code)}
sek=list(L.SEK); sidx={s_:i for i,s_ in enumerate(sek)}
prog=[[idx[r.regio_code],sidx[r.branche],round(r.wachstum_2030,4),round(r.band_lo,4),round(r.band_hi,4),round(r.et_2024_tsd,2),int(r.warn),round(r.g_eigen,4)] for r in out.itertuples()]
def rnd(v,n=1): return None if pd.isna(v) else round(float(v),n)
K=[[r.regio_code,r.name,r.land,rnd(r.m_mietpr,0),rnd(r.m_ek,0),rnd(r.m_ek_2555,0),rnd(r.m_ek_5565,0),rnd(r.m_ek_akad,0),rnd(r.m_ek_oakad,0),rnd(r.alq,1),rnd(r.bev,2),rnd(r.q_azubi_1525,1),rnd(r.q_pendlersaldo,0),rnd(r.alo_yoy,1),rnd(r.q_HH,2),rnd(r.q_HH1,1),rnd(r.a_hh_kind,1),rnd(r.a_hheink_niedrig,1),rnd(r.d_KW_BL,0),rnd(r.q_SGBII,1)] for r in kr.itertuples()]
# Landesfinanzen: Stabilitätsrat-Kennziffern (alle 16 Länder, Finanzplanung bis 2029/2030), Quelle: Beschlüsse der Haushaltsüberwachung
sk=pd.read_sql("select * from stabilitaetsrat_kennziffern",db); se=pd.read_sql("select * from stabilitaetsrat_ergebnis",db).set_index('land'); fin={}
def kz(c,k,j,col='wert'):
    v=sk[(sk.land==c)&(sk.kennziffer==k)&(sk.jahr==j)][col]; return None if v.empty or pd.isna(v.iloc[0]) else float(v.iloc[0])
for c,nm in LAND.items():
    fin[c]={'name':nm,'saldo_2026':kz(c,'saldo_je_ew',2026),'saldo_schwelle_2026':kz(c,'saldo_je_ew',2026,'schwellenwert'),'saldo_2029':kz(c,'saldo_je_ew',2029),
      'zsq_2025':kz(c,'zins_steuer_quote',2025),'zsq_2029':kz(c,'zins_steuer_quote',2029),'zsq_schwelle_2029':kz(c,'zins_steuer_quote',2029,'schwellenwert'),
      'schuld_2025':kz(c,'schuldenstand_je_ew',2025),'schuld_2029':kz(c,'schuldenstand_je_ew',2029),'schuld_schwelle_2029':kz(c,'schuldenstand_je_ew',2029,'schwellenwert'),
      'ergebnis':se.ergebnis.get(c,''),'qube_et_pct':rnd((q.qube_et_2030[c]/q.qube_et_2023[c]-1)*100),'qube_bev_2030_tsd':rnd(q.qube_bev_2030[c],0)}
sitz=se.sitzung.iloc[0]
zz=pd.read_sql("select * from bundesbank_reihen",db); zins={k:{'periode':g.sort_values('periode').periode.iloc[-1],'wert':float(g.sort_values('periode').wert.iloc[-1])} for k,g in zz.groupby('reihe')}
meta={'erstellt':datetime.datetime.now().astimezone().strftime('%d.%m.%Y %H:%M'),'backtest':bt,'inkar_jahre':yrs,'fehlende_kreiswerte':miss,
 'fruehwarn':{'praezision':0.572,'basisrate':0.333,'recall':0.350,'ursprunge':8},'finanz_quelle':sitz,'zins':zins,'ba_stand':BA_STAND,'qube':qp,'n_kreise':len(K),'n_prognosen':len(prog)}
json.dump({'sek':sek,'K':K,'P':prog,'F':fin,'L':LAND,'M':meta},open(P/'lc_data.json','w'),ensure_ascii=False,separators=(',',':'))
html=(P/'lc_ui_template.html').read_text(encoding='utf-8').replace('/*DATA*/null',(P/'lc_data.json').read_text(encoding='utf-8'))
(P/'lebenschancen_ui.html').write_text(html,encoding='utf-8')
with sqlite3.connect(P/'integrated.sqlite') as d2:
    out.to_sql('lc_prognose_kreis_branche',d2,index=False,if_exists='replace'); kr.to_sql('lc_kreis_merkmale',d2,index=False,if_exists='replace')
    pd.DataFrame(fin).T.to_sql('lc_land_finanzen',d2,if_exists='replace')
print(json.dumps(meta,ensure_ascii=False,indent=1)); print('fehlende Kreis-Merkmale',miss)
