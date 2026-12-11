"""Externe Plausibilitätsprüfung und Niveau-Verankerung gegen BIBB-IAB-QuBe (8. Welle, Bundesland-Dossiers, PDF): Erwerbstätige und Bevölkerung 2023/2030/2040.
Aufruf: python3 -I lc_qube_pruefung.py [ordner]   (lädt fehlende PDFs von bibb.de; benötigt pdftotext)"""
import re, sys, sqlite3, subprocess, pathlib, urllib.request, urllib.parse, numpy as np, pandas as pd
P=pathlib.Path(__file__).resolve().parent
LAND={'08':(1,'Baden-Württemberg'),'09':(2,'Bayern'),'11':(3,'Berlin'),'12':(4,'Brandenburg'),'04':(5,'Bremen'),'02':(6,'Hamburg'),'06':(7,'Hessen'),'13':(8,'Mecklenburg-Vorpommern'),'03':(9,'Niedersachsen'),'05':(10,'Nordrhein-Westfalen'),'07':(11,'Rheinland-Pfalz'),'10':(12,'Saarland'),'14':(13,'Sachsen'),'15':(14,'Sachsen-Anhalt'),'01':(15,'Schleswig-Holstein'),'16':(16,'Thüringen')}
def zahl(s): return float(s.replace('.',''))
def qube(D=None):
    D=pathlib.Path(D) if D else P/'qube_pdf'; D.mkdir(exist_ok=True); rows=[]
    for c,(n,nm) in LAND.items():
        f=D/f'bl_{n}.pdf'
        if not f.exists(): urllib.request.urlretrieve(f'https://www.bibb.de/dokumente/pdf/Bundesland-Dossier%20_{n}_{urllib.parse.quote(nm)}_W8.pdf',f)
        t=re.sub(r'\s+',' ',subprocess.run(['pdftotext',str(f),'-'],capture_output=True,text=True).stdout)
        e=re.search(r'Die Zahl der Erwerbstätigen liegt 2023 bei (\d+) Tausend Personen\. 2030 wird eine Zahl von (\d+) Tausend und 2040 von (\d+) Tausend',t)
        b=re.search(r'Bevölkerungsbestand wird mittelfristig \(2030\) bei (\d+) Tausend Personen und langfristig \(2040\) bei (\d+) Tausend',t)
        rows.append(dict(land=c,qube_et_2023=zahl(e.group(1)) if e else np.nan,qube_et_2030=zahl(e.group(2)) if e else np.nan,qube_bev_2030=zahl(b.group(1)) if b else np.nan,qube_bev_2040=zahl(b.group(2)) if b else np.nan))
    q=pd.DataFrame(rows); assert q.notna().all().all(),'QuBe-Text nicht vollständig gelesen'; return q
def main(D=None):
    q=qube(D); print('QuBe gelesen: 16 von 16 vollständig')
    db=sqlite3.connect(P/'integrated.sqlite')
    pr=pd.read_sql("select regio_code,branche,et_2024_tsd,wachstum_2030 from lc_prognose_kreis_branche",db); pr['land']=pr.regio_code.str[:2]
    pr['et2030']=pr.et_2024_tsd*np.exp(pr.wachstum_2030); g=pr.groupby('land')[['et_2024_tsd','et2030']].sum(); g['atlas_et_aend_pct']=(g.et2030/g.et_2024_tsd-1)*100
    bv=pd.read_sql("select land,wert_O,wert_2030 from fc2030_laender where target='Bevölkerung'",db).set_index('land'); bv['atlas_bev_2030_tsd']=bv.wert_2030/1000
    m=q.set_index('land').join(g).join(bv[['atlas_bev_2030_tsd']]); m['qube_et_aend_pct']=(m.qube_et_2030/m.qube_et_2023-1)*100; m['diff_et_pp']=m.atlas_et_aend_pct-m.qube_et_aend_pct
    m['diff_bev_pct']=(m.atlas_bev_2030_tsd/m.qube_bev_2030-1)*100
    pd.set_option('display.width',250); print(m[['qube_et_aend_pct','atlas_et_aend_pct','diff_et_pp','qube_bev_2030','atlas_bev_2030_tsd','diff_bev_pct']].round(2).to_string())
    r=m[['qube_et_aend_pct','atlas_et_aend_pct']].corr(method='spearman').iloc[0,1]
    print('Spearman Länder-Rang Erwerbstätige QuBe vs Atlas:',round(r,2),'| Vorzeichen gleich:',int((np.sign(m.qube_et_aend_pct)==np.sign(m.atlas_et_aend_pct)).sum()),'von 16 | mittlere |Δ| Bevölkerung 2030:',round(m.diff_bev_pct.abs().mean(),2),'%')
    m.reset_index().to_csv(P/'lc_externe_pruefung_qube.csv',index=False)
    with sqlite3.connect(P/'integrated.sqlite') as d2: m.reset_index().to_sql('lc_externe_pruefung_qube',d2,index=False,if_exists='replace')
    
if __name__=='__main__': main(sys.argv[1] if len(sys.argv)>1 else None)
