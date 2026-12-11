"""Aktualisierung und Gesamtlauf: erkennt neue Veröffentlichungen, lädt nur Geändertes, baut Prognose neu, versioniert, vergleicht mit dem Vorlauf.
Aufruf: python3 -I refresh2.py [--force (alles neu laden) | --rebuild (nur Modell neu rechnen)]
Quellen (Status ehrlich): Eurostat (offen, getestet) | BA-Schnittstelle (offen, getestet) | Regionaldatenbank (Login nötig -> manuell, Hinweis bei Prüfung) |
INKAR (Dateidownload, manuell) | Stabilitätsrat (Länder-Kennziffern, getestet) | QuBe (PDF-Dossiers, in lc_build) | BMF/Bundesbank/Landesfinanzministerien: kein Konnektor."""
import sys, json, sqlite3, pathlib, datetime, hashlib, subprocess, urllib.request, urllib.parse
import pandas as pd, numpy as np
P=pathlib.Path(__file__).resolve().parent; sys.path.insert(0,str(P))
now=lambda:datetime.datetime.now().astimezone().isoformat(timespec='seconds')
EU='https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/'
def eu_updated(ds,extra='geo=DE300'):
    try:
        with urllib.request.urlopen(f'{EU}{ds}?format=JSON&lang=EN&lastTimePeriod=1&{extra}',timeout=40) as r: return json.load(r).get('updated','')
    except Exception as e: return 'FEHLER '+str(e)[:60]
def ba_probe():
    import ba_api_connector as C
    d,h=C.parse(C.hole('Hamburg, Freie und Hansestadt')); return (h or {}).get('Datenstand','FEHLER').strip()
def pruefe(db):
    rep=[]; db.execute('create table if not exists data_versions (source text, retrieved_at text, vintage text, rows integer, sha256 text, detail text)')
    stored={r[0]:r[1] for r in db.execute("select dataset,updated from eurostat_meta where updated<>''")}; stored.update({'nuts3:'+r[0]:'' for r in db.execute('select dataset from eurostat_nuts3_meta')})
    # Eurostat: Datensätze, die das Modell tatsächlich nutzt
    chg_eu=[]
    for ds,tab in [('demo_r_d2jan','eurostat_meta'),('nama_10r_2gdp','eurostat_meta'),('lfst_r_lfu3rt','eurostat_meta'),('edat_lfse_22','eurostat_meta')]:
        u=eu_updated(ds); old=stored.get(ds,''); st='unverändert' if u==old else ('FEHLER' if u.startswith('FEHLER') else 'NEU'); rep.append(('Eurostat '+ds,old,u,st))
        if st=='NEU': chg_eu.append(ds)
    last=db.execute("select vintage from data_versions where source='BA_API_Arbeitslose' order by retrieved_at desc limit 1").fetchone(); old=last[0] if last else ''
    u=ba_probe(); st='unverändert' if u==old else ('FEHLER' if u.startswith('FEHLER') else 'NEU'); rep.append(('BA-Schnittstelle (Arbeitslose)',old,u,st))
    import stabilitaetsrat_connector as SR
    try: _,dd,nn,_=SR.neueste_sitzung(); vs=f'{nn}. Sitzung {dd}'
    except Exception as e: vs='FEHLER '+str(e)[:60]
    lastS=db.execute("select vintage from data_versions where source='Stabilitaetsrat_Kennziffern' order by retrieved_at desc limit 1").fetchone(); oldS=lastS[0] if lastS else ''
    stS='unverändert' if vs==oldS else ('FEHLER' if vs.startswith('FEHLER') else 'NEU'); rep.append(('Stabilitätsrat (Länder-Kennziffern)',oldS,vs,stS))
    import bundesbank_connector as BB
    try: vb=str({k:BB.hole(f,key,3).TIME_PERIOD.max() for k,(f,key,_) in BB.REIHEN.items()})
    except Exception as e: vb='FEHLER '+str(e)[:60]
    lb=db.execute("select vintage from data_versions where source='Bundesbank_Zinsen' order by retrieved_at desc limit 1").fetchone(); ob=lb[0] if lb else ''
    stB='unverändert' if vb==ob else ('FEHLER' if vb.startswith('FEHLER') else 'NEU'); rep.append(('Bundesbank (Zinsen)',ob,vb,stB))
    return rep,chg_eu,(st=='NEU'),(stS=='NEU' or stB=='NEU')
def historie(db,out,bt,run_id):
    db.execute('create table if not exists lc_prognose_historie (run_id text, regio_code text, branche text, wachstum_2030 real, band_lo real, band_hi real, warn integer)')
    db.execute('create table if not exists lc_backtest_historie (run_id text, skill_vs_mittelwert real, skill_vs_branchenmittel real, skill_vs_persistenz real, rho real, origins integer)')
    prev=db.execute("select run_id from lc_prognose_historie order by run_id desc limit 1").fetchone()
    old=pd.read_sql("select regio_code,branche,wachstum_2030,warn from lc_prognose_historie where run_id=?",db,params=(prev[0],)) if prev else None
    o=out[['regio_code','branche','wachstum_2030','band_lo','band_hi','warn']].copy(); o.insert(0,'run_id',run_id); o.to_sql('lc_prognose_historie',db,index=False,if_exists='append')
    db.execute('insert into lc_backtest_historie values (?,?,?,?,?,?)',(run_id,bt['skill_vs_mittelwert'],bt['skill_vs_branchenmittel'],bt['skill_vs_persist_wachstum'],bt['rho_ridge'],bt['origins']))
    sig=[]
    if old is not None:
        m=o.merge(old,on=['regio_code','branche'],suffixes=('','_alt')); neu=m[(m.warn==1)&(m.warn_alt==0)]; m['d']=m.wachstum_2030-m.wachstum_2030_alt
        sig.append(f'neu in Frühwarnung: {len(neu)} Kreis-Branchen (Vorlauf {prev[0]}); größte Prognoseänderung {m.d.abs().max():.4f}')
        h=pd.read_sql("select * from lc_backtest_historie order by run_id desc limit 2",db)
        if len(h)==2 and h.skill_vs_mittelwert.iloc[0]<h.skill_vs_mittelwert.iloc[1]-0.02: sig.append('MODELLWARNUNG: Rückprüfungsgüte gegenüber Vorlauf um mehr als 0,02 gefallen')
    else: sig.append('erster Lauf: kein Vorlauf zum Vergleich')
    if bt['skill_vs_mittelwert']<=0: sig.append('MODELLWARNUNG: Modell nicht besser als historisches Mittel')
    return sig
def run(force=False,rebuild=False):
    db=sqlite3.connect(P/'integrated.sqlite'); rep,chg_eu,chg_ba,chg_sr=pruefe(db); print('Quellenprüfung:'); [print('  ',r) for r in rep]
    print('   Regionaldatenbank (Login) und INKAR (Datei): kein automatischer Abruf; vorhandene Stände:',db.execute("select max(jahr_max) from (select cast(max(substr(zeit,1,4)) as int) jahr_max from regdb_kreise)").fetchone()[0],'(Regionaldatenbank), INKAR 2023/2024')
    if chg_eu or force:
        import eurostat_adapter, eurostat_nuts3_adapter
        print('Eurostat neu laden:',chg_eu or 'erzwungen'); eurostat_adapter.run(); eurostat_nuts3_adapter.run()
    if chg_ba or force:
        import ba_api_connector; ba_api_connector.run()
    if chg_sr or force:
        import stabilitaetsrat_connector, bundesbank_connector; stabilitaetsrat_connector.run(); bundesbank_connector.run()
    changed=bool(chg_eu or chg_ba or chg_sr or force or rebuild)
    if not changed: print('Keine neuen Veröffentlichungen; Prognose bleibt unverändert.'); return
    import lebenschancen_system as L
    bt=L.backtest(); subprocess.run([sys.executable,'-I',str(P/'lc_build.py')],check=True,capture_output=True)
    out=pd.read_csv(P/'lc_prognose_kreis_branche.csv',dtype={'regio_code':str});     db=sqlite3.connect(P/'integrated.sqlite'); run_id=datetime.datetime.now().strftime('%Y%m%d%H%M%S'); sig=historie(db,out,bt,run_id); db.commit()
    print('Lauf',run_id); [print('  ',s) for s in sig]
if __name__=='__main__': run('--force' in sys.argv,'--rebuild' in sys.argv)
