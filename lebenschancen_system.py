"""Lebenschancen-System v0.21 – Personenprofil -> Ranking Länder/Kreise bis 2030.
Modellkern: Ridge auf Kreis×Branche-Panel (Erwerbstätige, Regionaldatenbank 13312-01-05-4), Walk-forward-Rückprüfung ohne Look-ahead.
Ergebnisgröße: log-Wachstum der Erwerbstätigen der Branche des Profils, Ursprung 2024 -> 2030 (h=6).
Aufruf: python3 -I lebenschancen_system.py backtest | profil '<json>'"""
import sqlite3, pathlib, sys, json, numpy as np, pandas as pd
P=pathlib.Path(__file__).resolve().parent; db=sqlite3.connect(P/'integrated.sqlite')
SEK={'Land-/Forstwirtschaft':'Land- und Forstwirtschaft, Fischerei (A)','Produzierendes Gewerbe (ohne Bau)':'Produzierendes Gewerbe ohne Baugewerbe (B-E)','Bau':'Baugewerbe (F)',
 'Handel/Verkehr/Gastgewerbe/IuK':'Handel, Verkehr, Gastgewerbe, Information und Kommunikation (G-J)','Finanz-/Unternehmensdienstleistungen/Immobilien':'Erbringung von Finanz-, Versicherungs- & Unternehmensdienstl., Grundstücks- & Wohnungswesen (K-N)',
 'Öffentliche/sonstige Dienstleistungen, Erziehung, Gesundheit':'Erbringung von öffentlichen und sonstigen Dienstleistungen, Erziehung, Gesundheit (O-T)'}
H=6; L=5; ALPHA=10.0
GRP={'RD_alt_u20':['unter 3 Jahre','3 bis unter 6 Jahre','6 bis unter 10 Jahre','10 bis unter 15 Jahre','15 bis unter 18 Jahre','18 bis unter 20 Jahre'],
     'RD_alt_40_64':['40 bis unter 45 Jahre','45 bis unter 50 Jahre','50 bis unter 55 Jahre','55 bis unter 60 Jahre','60 bis unter 65 Jahre'],'RD_alt_65_74':['65 bis unter 75 Jahre']}
AGE=list(GRP); _AG=[]
def age_shares():
    if _AG: return _AG[0]
    a=pd.read_sql("select zeit,regio_code,merkmale,wert from regdb_kreise where table_code='12411-02-03-4' and length(regio_code)=5 and merkmale like 'Insgesamt|%'",db)
    a['alt']=a.merkmale.str.split('|').str[1]; a['jahr']=a.zeit.str[:4].astype(int); a=a.dropna(subset=['wert'])
    p=a.pivot_table(index=['regio_code','jahr'],columns='alt',values='wert'); o=pd.DataFrame(index=p.index)
    for k,c in GRP.items(): o[k]=p[c].sum(axis=1,min_count=len(c))/p['Insgesamt']*100
    _AG.append(o); return o
def panel():
    d=pd.read_sql("select zeit,regio_code,name,merkmale,wert from regdb_kreise where table_code='13312-01-05-4' and length(regio_code)=5",db)
    d['jahr']=d.zeit.str[:4].astype(int); inv={v:k for k,v in SEK.items()}; d=d[d.merkmale.isin(inv)]; d['sek']=d.merkmale.map(inv)
    w=d.pivot_table(index=['regio_code','sek'],columns='jahr',values='wert'); names=d.drop_duplicates('regio_code').set_index('regio_code').name
    tot=pd.read_sql("select zeit,regio_code,wert from regdb_kreise where table_code='13312-01-05-4' and length(regio_code)=5 and merkmale='Insgesamt'",db); tot['jahr']=tot.zeit.str[:4].astype(int)
    tot=tot.pivot_table(index='regio_code',columns='jahr',values='wert')
    ba=pd.read_sql("select kennziffer,jahr,alq from ba_alq_kreise_jahr",db); ba['regio_code']=ba.kennziffer.str[:5]; ba=ba.pivot_table(index='regio_code',columns='jahr',values='alq')
    return w,tot,ba,names
def feats(w,tot,ba,t):
    """Merkmale zum Zeitpunkt t – nur Daten bis t."""
    X=pd.DataFrame(index=w.index)
    lw=np.log(w.where(w>0))
    X['g_sek']=lw[t]-lw[t-L]
    X['g_sek_1']=lw[t]-lw[t-1]
    lt=np.log(tot.where(tot>0)); gt=(lt[t]-lt[t-L]); X['g_tot']=[gt.get(r,np.nan) for r in w.index.get_level_values(0)]
    X['anteil']=[ (w.loc[i,t]/tot.loc[i[0],t]) if i[0] in tot.index else np.nan for i in w.index]
    X['alq']=[ba[t].get(r,np.nan) if t in ba.columns else np.nan for r in w.index.get_level_values(0)]
    X['d_alq']=[ (ba[t]-ba[t-L]).get(r,np.nan) if (t in ba.columns and t-L in ba.columns) else np.nan for r in w.index.get_level_values(0)]
    ag=age_shares()
    if t in ag.index.get_level_values(1):
        r=ag.xs(t,level=1)
        for c in AGE: X[c]=[r[c].get(i,np.nan) for i in w.index.get_level_values(0)]
    else:
        for c in AGE: X[c]=np.nan
    return X
def target(w,t): lw=np.log(w.where(w>0)); return lw[t+H]-lw[t]
def build(w,tot,ba,t0,t1):
    fr=[]
    for t in range(t0,t1+1):
        if t+H>w.columns.max(): break
        X=feats(w,tot,ba,t); X['y']=target(w,t); X['origin']=t
        # sektorweite Zentrierung je Branche/Ursprung nicht verwendet (kein Look-ahead nötig)
        sek=pd.get_dummies(pd.Series(X.index.get_level_values(1),index=X.index)).astype(float); X=pd.concat([X,sek.add_prefix('s_')],axis=1); fr.append(X)
    return pd.concat(fr)
def fit_pred(tr,te,cols):
    tr=tr.dropna(subset=cols+['y']); mu=tr[cols].mean(); sd=tr[cols].std().replace(0,1)
    A=((tr[cols]-mu)/sd).values; y=tr.y.values; ym=y.mean()
    beta=np.linalg.solve(A.T@A+ALPHA*len(tr)/1000*np.eye(len(cols)),A.T@(y-ym))
    Z=((te[cols]-mu)/sd).fillna(0).values; return Z@beta+ym, dict(zip(cols,beta))
def backtest():
    w,tot,ba,_=panel(); data=build(w,tot,ba,2005,2024-H)
    cols=['g_sek','g_sek_1','g_tot','anteil','alq','d_alq']+AGE+[c for c in data.columns if c.startswith('s_')]
    rows=[]
    for t in range(2011,2024-H+1):
        tr=data[data.origin+H<=t]; te=data[data.origin==t].dropna(subset=['y'])
        if len(tr)<500 or len(te)<500: continue
        p,_=fit_pred(tr,te,cols)
        base_pers=te.g_sek.fillna(0)*H/L           # Wachstum fortgeschrieben
        base_mean=pd.Series(tr.y.mean(),index=te.index)   # historischer Mittelwert
        base_sek=te.groupby(level=1).y.transform(lambda s:np.nan)  # Platzhalter
        sm=tr.groupby(tr.index.get_level_values(1)).y.mean(); base_sek=pd.Series(te.index.get_level_values(1).map(sm),index=te.index)
        r=dict(origin=t,n=len(te))
        for k,v in [('ridge',p),('persist_wachstum',base_pers),('mittelwert',base_mean),('branchenmittel',base_sek)]: r['mae_'+k]=float((te.y-v).abs().mean())
        # Rangtreue: Spearman und Trefferquote oberes Terzil
        for k,v in [('ridge',pd.Series(p,index=te.index)),('persist_wachstum',base_pers)]:
            r['rho_'+k]=float(pd.Series(v).rank().corr(te.y.rank())); q=te.y>te.y.quantile(2/3); top=v>=v.quantile(2/3); r['top3_'+k]=float((q&top).sum()/top.sum())
        rows.append(r)
    bt=pd.DataFrame(rows); bt.to_csv(P/'lc_backtest.csv',index=False)
    s=dict(origins=len(bt)); 
    for b in ['persist_wachstum','mittelwert','branchenmittel']: s['skill_vs_'+b]=float(1-bt.mae_ridge.mean()/bt['mae_'+b].mean()); s['origins_besser_'+b]=float((bt.mae_ridge<bt['mae_'+b]).mean())
    s['rho_ridge']=float(bt.rho_ridge.mean()); s['rho_persist']=float(bt.rho_persist_wachstum.mean()); s['top3_ridge']=float(bt.top3_ridge.mean()); s['top3_persist']=float(bt.top3_persist_wachstum.mean()); s['top3_zufall']=1/3
    print(bt.round(3).to_string()); print(json.dumps(s,indent=1)); json.dump(s,open(P/'lc_backtest_summary.json','w'),indent=1); return s
def prognose(y_ursprung=2024):
    w,tot,ba,names=panel(); data=build(w,tot,ba,2005,2024-H)
    cols=['g_sek','g_sek_1','g_tot','anteil','alq','d_alq']+AGE+[c for c in data.columns if c.startswith('s_')]
    X=feats(w,tot,ba,y_ursprung); sek=pd.get_dummies(pd.Series(X.index.get_level_values(1),index=X.index)).astype(float); X=pd.concat([X,sek.add_prefix('s_')],axis=1)
    p,beta=fit_pred(data,X,cols)
    # Unsicherheit: Quantile der Rückprüfungsfehler (walk-forward) aus gleichem Modell
    errs=[]
    for t in range(2011,2024-H+1):
        tr=data[data.origin+H<=t]; te=data[data.origin==t].dropna(subset=['y'])
        if len(tr)>=500 and len(te)>=500: errs.append(te.y-fit_pred(tr,te,cols)[0])
    e=pd.concat(errs); q10,q90=e.quantile(.1),e.quantile(.9)
    out=pd.DataFrame({'regio_code':X.index.get_level_values(0),'branche':X.index.get_level_values(1),'et_2024_tsd':[w.loc[i,y_ursprung] for i in X.index],'wachstum_2030':p,'band_lo':p+q10,'band_hi':p+q90})
    out['name']=out.regio_code.map(names); out['land']=out.regio_code.str[:2]; out['alq_2025_ba']=out.regio_code.map(ba[2025]) if 2025 in ba.columns else np.nan
    pc=pd.read_sql("select kennziffer,wert_2030,level_O from fc2030_kreise where target='Bevölkerung'",db); pc['regio_code']=pc.kennziffer.str[:5]; out['bev_aend_2030_pct']=out.regio_code.map(pc.set_index('regio_code').eval('(wert_2030/level_O-1)*100'))
    out.to_csv(P/'lc_prognose_kreis_branche.csv',index=False); json.dump(beta,open(P/'lc_koeffizienten.json','w'),indent=1); return out
def profil(pr):
    f=P/'lc_prognose_kreis_branche.csv'; out=pd.read_csv(f,dtype={'regio_code':str,'land':str}) if f.exists() else prognose()
    b=out[out.branche==pr['branche']].copy()
    b=b[b.et_2024_tsd>=pr.get('min_et_tsd',0.5)]            # Mindestgröße des Arbeitsmarkts der Branche
    if pr.get('land_nur'): b=b[b.land.isin(pr['land_nur'])]
    if pr.get('alter',30)>=55: pass
    b['rang_sicher']=(b.band_lo).rank(ascending=False)       # konservativ: untere Bandgrenze
    b=b.sort_values('wachstum_2030',ascending=False)
    cols=['name','et_2024_tsd','wachstum_2030','band_lo','band_hi','alq_2025_ba','bev_aend_2030_pct']
    print('Bestes Wachstum der Branche (Mittelwert):'); print(b[cols].head(10).round(3).to_string(index=False))
    print('\nKonservativ (höchste untere Bandgrenze):'); print(b.sort_values('band_lo',ascending=False)[cols].head(10).round(3).to_string(index=False))
    print('\nSchwächste:'); print(b[cols].tail(5).round(3).to_string(index=False)); return b
if __name__=='__main__':
    c=sys.argv[1] if len(sys.argv)>1 else 'backtest'
    if c=='backtest': backtest()
    elif c=='prognose': prognose()
    else: profil(json.loads(sys.argv[2]))
