"""Stabilitätsrat-Konnektor: Kennziffern der Haushaltsüberwachung (Finanzierungssaldo, Kreditfinanzierungsquote, Zins-Steuer-Quote, Schuldenstand) aller 16 Länder
inkl. Finanzplanung bis 2029/2030, Schwellenwerten und Ergebnis, aus den PDF 'Haushaltskennziffern_und_Stabilitaetsbericht' der jeweils neuesten Sitzung (Seite 1).
Aufruf: python3 -I stabilitaetsrat_connector.py   (benötigt pdftotext)"""
import re, sys, sqlite3, subprocess, pathlib, hashlib, datetime, urllib.request, html
import pandas as pd, numpy as np
P=pathlib.Path(__file__).resolve().parent; B='https://www.stabilitaetsrat.de'
LAND={'Baden-Wuerttemberg':'08','Bayern':'09','Berlin':'11','Brandenburg':'12','Bremen':'04','Hamburg':'02','Hessen':'06','Mecklenburg-Vorpommern':'13','Niedersachsen':'03','Nordrhein-Westfalen':'05','Rheinland-Pfalz':'07','Saarland':'10','Sachsen':'14','Sachsen-Anhalt':'15','Schleswig-Holstein':'01','Thueringen':'16'}
KZ=[('Finanzierungssaldo','saldo_je_ew'),('Kreditfinanzierungsquote','kreditfinanzierungsquote'),('Zins-Steuer-Quote','zins_steuer_quote'),('Schuldenstand','schuldenstand_je_ew')]
def get(u,binary=False):
    with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=90) as r: d=r.read(); return d if binary else d.decode('utf-8','ignore')
def neueste_sitzung():
    t=get(B+'/DE/Beschluesse-und-Beratungsunterlagen/Beschluesse-und-Beratungsunterlagen_node.html')
    s=sorted(set(re.findall(r'href="(https://www.stabilitaetsrat.de/DE/Beschluesse-und-Beratungsunterlagen/(\d{8})_(\d+)\.Sitzung/[^"]+_node\.html)"',t)),key=lambda x:x[1])
    for u,d,n in reversed(s):
        page=html.unescape(get(u)); L=[h for h in re.findall(r'href="([^"]+)"',page) if 'Kennziffern-und-Berichte/' in h and 'Haushaltskennziffern_und_Stabilitaetsbericht_' in h]
        if len(L)>=17: return u,d,n,L
    raise RuntimeError('keine Sitzung mit Länderberichten gefunden')
def zahlen(line):
    out=[]
    for m in re.finditer(r'(?<![\w.,])-?\d{1,3}(?:\.\d{3})*(?:,\d+)?(?![\w])',line): out.append(float(m.group(0).replace('.','').replace(',','.')))
    return out
def parse(txt):
    L=txt.splitlines(); res={}; 
    for name,key in KZ:
        i=next((k for k,l in enumerate(L) if l.strip().startswith(name)),None)
        if i is None: continue
        w=zahlen(re.sub(r'€ je|Einw\.|%','',L[i]).replace(name,''))
        sw=next((zahlen(L[k]) for k in range(i+1,i+5) if 'Schwellenwert' in L[k]),[]); ld=next((zahlen(L[k]) for k in range(i+1,i+6) if 'Länderdurchschnitt' in L[k]),[])
        res[key]=dict(wert=w,schwelle=sw,laenderdurchschnitt=ld)
    erg=re.search(r'Ergebnis der Kennziffern\s+(.+)',txt); res['ergebnis']=erg.group(1).strip() if erg else ''
    return res
def run():
    u,d,n,links=neueste_sitzung(); out=PDF=P/'stab_pdf'; PDF.mkdir(exist_ok=True); rows=[]; erg=[]; probleme=[]
    for h in links:
        h=html.unescape(h); tok=h.split('_2026_')[-1].split('.pdf')[0].lstrip('_')
        code=LAND.get(tok)
        if code is None: continue                     # Bund und Unbekanntes überspringen
        f=PDF/f'{code}.pdf'; f.write_bytes(get(h,True))
        txt=subprocess.run(['pdftotext','-f','1','-l','1','-layout',str(f),'-'],capture_output=True,text=True).stdout; r=parse(txt); erg.append((code,r['ergebnis']))
        for key,v in ((k,x) for k,x in r.items() if k!='ergebnis'):
            n_w=len(v['wert']); jahre=list(range(2024,2024+n_w))
            if n_w not in (6,7) or len(v['schwelle'])!=7 or len(v['laenderdurchschnitt'])!=3: probleme.append((code,key,n_w,len(v['schwelle']),len(v['laenderdurchschnitt'])))
            for j,y in enumerate(jahre): rows.append(dict(land=code,kennziffer=key,jahr=y,art='Ist' if y<=2025 else ('Soll' if y==2026 else 'Finanzplanung'),wert=v['wert'][j],schwellenwert=v['schwelle'][j] if j<len(v['schwelle']) else np.nan,laenderdurchschnitt=v['laenderdurchschnitt'][j] if j<3 else np.nan))
    df=pd.DataFrame(rows); er=pd.DataFrame(erg,columns=['land','ergebnis']); er['sitzung']=f'{n}. Sitzung {d}'
    dig=hashlib.sha256(df.sort_values(['land','kennziffer','jahr']).to_csv(index=False).encode()).hexdigest()
    with sqlite3.connect(P/'integrated.sqlite') as db:
        df.to_sql('stabilitaetsrat_kennziffern',db,index=False,if_exists='replace'); er.to_sql('stabilitaetsrat_ergebnis',db,index=False,if_exists='replace')
        db.execute('create table if not exists data_versions (source text, retrieved_at text, vintage text, rows integer, sha256 text, detail text)')
        db.execute('insert into data_versions values (?,?,?,?,?,?)',('Stabilitaetsrat_Kennziffern',datetime.datetime.now().astimezone().isoformat(timespec='seconds'),f'{n}. Sitzung {d}',len(df),dig,f'{df.land.nunique()} Länder, {len(probleme)} Formatabweichungen'))
    print(f'Sitzung {n} ({d}); Länder {df.land.nunique()}; Zeilen {len(df)}; Formatabweichungen {probleme}'); return df,er
if __name__=='__main__': run()
