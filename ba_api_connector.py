"""BA-Schnittstelle (statistik-dr.arbeitsagentur.de, seit 12/2025): Arbeitslose und Unterbeschäftigung je Kreis, Monatsreihe ab 2007, aktueller Datenstand.
Aufruf: python3 -I ba_api_connector.py   -> Tabelle ba_arbeitslose_kreise_monat + data_versions.  Kreisname ohne AGS-Präfix, URL-kodiert."""
import io, re, sqlite3, pathlib, hashlib, datetime, urllib.request, urllib.parse, concurrent.futures as cf, pandas as pd
P=pathlib.Path(__file__).resolve().parent
B='https://statistik-dr.arbeitsagentur.de/bifrontend/bids-api/ct/v1/tableFetch/csv/EckwerteZeitreiheALO?'
MON={m:i+1 for i,m in enumerate(['Januar','Februar','März','April','Mai','Juni','Juli','August','September','Oktober','November','Dezember'])}
def hole(name,tries=3):
    for k in range(tries):
        try:
            with urllib.request.urlopen(B+urllib.parse.urlencode({'Kreis':name}),timeout=40) as r: t=r.read().decode('utf-8-sig'); return t
        except Exception as e: err=str(e)
    return 'ERR '+err
def parse(t):
    if t.startswith('ERR') or t.lstrip().startswith('{'): return None,None
    head=dict(re.findall(r'^(Gebietsstand|Datenstand):;\s*(.+)$',t,re.M)); rows=[]
    for l in t.splitlines():
        m=re.match(r'^(\w+) (\d{4});(\d+);(\d+|[.x\-… ]*);?$',l)
        if m and m.group(1) in MON: rows.append((int(m.group(2)),MON[m.group(1)],int(m.group(3)),int(m.group(4)) if m.group(4).isdigit() else None))
    return pd.DataFrame(rows,columns=['jahr','monat','arbeitslose','unterbeschaeftigung']),head
def run(workers=4):
    with sqlite3.connect(P/'integrated.sqlite') as db:
        nm=pd.read_sql("select distinct kennziffer,name from ba_alq_kreise_jahr",db)
    res=[];fail=[];stand=set()
    with cf.ThreadPoolExecutor(workers) as ex:
        for (kz,name),t in zip(nm.itertuples(index=False),ex.map(lambda n:hole(n),nm.name)):
            d,h=parse(t)
            if d is None or d.empty: fail.append((kz,name,t[:80].replace('\n',' '))); continue
            d['kennziffer']=kz; res.append(d); stand.add(h.get('Datenstand','').strip())
    out=pd.concat(res); dig=hashlib.sha256(out.sort_values(['kennziffer','jahr','monat']).to_csv(index=False).encode()).hexdigest()
    with sqlite3.connect(P/'integrated.sqlite') as db:
        out.to_sql('ba_arbeitslose_kreise_monat',db,index=False,if_exists='replace')
        db.execute('create table if not exists data_versions (source text, retrieved_at text, vintage text, rows integer, sha256 text, detail text)')
        db.execute('insert into data_versions values (?,?,?,?,?,?)',('BA_API_Arbeitslose',datetime.datetime.now().astimezone().isoformat(timespec='seconds'),'; '.join(sorted(map(str,stand))),len(out),dig,f'{len(res)} Kreise, {len(fail)} fehlgeschlagen'))
    print(f'Kreise {len(res)}/{len(nm)}, Zeilen {len(out)}, Datenstand {stand}, fehlgeschlagen {len(fail)}'); [print(f) for f in fail[:15]]; return out,fail
if __name__=='__main__': run()
