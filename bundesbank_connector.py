"""Bundesbank-Zeitreihen (SDMX-REST, frei): Zinsen für Finanzierungsrechnung.
Aufruf: python -I bundesbank_connector.py   -> Tabellen bundesbank_reihen, data_versions"""
import io,sqlite3,datetime,urllib.request,pandas as pd,sys,pathlib
P=pathlib.Path(__file__).resolve().parent; DB=P/'integrated.sqlite'
REIHEN={'bund10':('BBSIS','D.I.ZST.ZI.EUR.S1311.B.A604.R10XX.R.A.A._Z._Z.A','Rendite 10-jährige Bundeswertpapiere (Svensson), täglich'),
        'wohnbau':('BBIM1','M.DE.B.A2C.A.R.A.2250.EUR.N','Effektivzins Neugeschäft Wohnungsbaukredite privat, monatlich')}
def hole(fl,key,n=240):
    u=f'https://api.statistiken.bundesbank.de/rest/data/{fl}/{key}?lastNObservations={n}'
    r=urllib.request.Request(u,headers={'Accept':'text/csv'})
    d=pd.read_csv(io.StringIO(urllib.request.urlopen(r,timeout=60).read().decode('utf-8-sig')),sep=';',decimal='.')
    d=d[['TIME_PERIOD','OBS_VALUE']].dropna(); d['OBS_VALUE']=pd.to_numeric(d.OBS_VALUE,errors='coerce'); return d.dropna()
def run(db=DB):
    rows=[]
    for k,(fl,key,t) in REIHEN.items():
        d=hole(fl,key); assert len(d)>12 and d.OBS_VALUE.between(-2,15).all(),k   # Plausibilität: Zinsen in % p.a.
        d['reihe']=k; d['titel']=t; rows.append(d.rename(columns={'TIME_PERIOD':'periode','OBS_VALUE':'wert'}))
    df=pd.concat(rows); stand=df.groupby('reihe').periode.max().to_dict()
    with sqlite3.connect(db) as c:
        df.to_sql('bundesbank_reihen',c,if_exists='replace',index=False)
        c.execute("create table if not exists data_versions (source text, retrieved_at text, vintage text, rows integer, sha256 text, detail text)")
        c.execute("insert into data_versions values (?,?,?,?,?,?)",('Bundesbank_Zinsen',datetime.datetime.now().astimezone().isoformat(timespec='seconds'),str(stand),len(df),'','2 Reihen'))
    return stand
if __name__=='__main__': print(run())
