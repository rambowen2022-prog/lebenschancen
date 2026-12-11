"""Monatlicher Abruf offener Stellen je Berufsfeld und Kreis (Jobsuche der Bundesagentur fuer Arbeit).
Schreibt data/stellen.json. Bricht ohne Ueberschreiben ab, wenn eine Plausibilitaetspruefung scheitert."""
import json, os, sys, time, sqlite3, datetime, urllib.request, urllib.parse
from zoneinfo import ZoneInfo
R = 20  # Umkreis in km um den Kreissitz
API = 'https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/v6/jobs?'
KEY = {'X-API-Key': 'jobboerse-jobsuche'}  # nur von der Gemeinschaft dokumentiert, nicht von der BA zugesagt
SEAT = {
"01001": "Flensburg", "01002": "Kiel", "01003": "Lübeck", "01004": "Neumünster, Holstein", "01051": "Heide, Holstein", "01053": "Ratzeburg", "01054": "Husum, Nordsee", "01055": "Eutin", "01056": "Pinneberg", "01057": "Plön", "01058": "Rendsburg", "01059": "Schleswig", "01060": "Bad Segeberg", "01061": "Itzehoe", "01062": "Bad Oldesloe", "02000": "Hamburg", "03101": "Braunschweig", "03102": "Salzgitter", "03103": "Wolfsburg", "03151": "Gifhorn", "03153": "Goslar", "03154": "Helmstedt", "03155": "Northeim", "03157": "Peine", "03158": "Wolfenbüttel, Niedersachsen", "03159": "Göttingen", "03241": "Hannover", "03251": "Diepholz", "03252": "Hameln", "03254": "Hildesheim", "03255": "Holzminden", "03256": "Nienburg (Weser)", "03257": "Stadthagen", "03351": "Celle", "03352": "Cuxhaven", "03353": "Winsen (Luhe)", "03354": "29439", "03355": "Lüneburg", "03356": "Osterholz-Scharmbeck", "03357": "Rotenburg (Wümme)", "03358": "Bad Fallingbostel", "03359": "Stade, Niederelbe", "03360": "Uelzen, Lüneburger Heide", "03361": "Verden (Aller)", "03401": "Delmenhorst", "03402": "Emden, Ostfriesland", "03403": "Oldenburg (Oldb)", "03404": "Osnabrück", "03405": "Wilhelmshaven", "03451": "Westerstede", "03452": "Aurich, Ostfriesland", "03453": "Cloppenburg", "03454": "Meppen", "03455": "Jever", "03456": "Nordhorn", "03457": "Leer (Ostfriesland)", "03458": "Wildeshausen", "03459": "Georgsmarienhütte", "03460": "Vechta", "03461": "Brake (Unterweser)", "03462": "Wittmund", "04011": "Bremen", "04012": "Bremerhaven"}
OUT = 'data/stellen.json'

def q(**p):
    u = API + urllib.parse.urlencode(p)
    err = None
    for _ in range(3):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=KEY), timeout=30))
        except Exception as e:
            err = e; time.sleep(3)
    raise SystemExit('Abruf fehlgeschlagen: %s' % err)

def merkmale():
    """Miete, Kaufkraft, ALQ aus der Atlas-Datenbank, falls vorhanden; sonst aus der letzten stellen.json."""
    m = {}
    if os.path.exists('integrated.sqlite'):
        c = sqlite3.connect('integrated.sqlite')
        for r in c.execute('select regio_code,name,m_mietpr,q_kaufkraft,alq from lc_kreis_merkmale'):
            m[r[0]] = {'name': r[1].split(',')[0], 'miete': r[2], 'kaufkraft': r[3], 'alq': r[4]}
    elif os.path.exists(OUT):
        for k in json.load(open(OUT))['kreise']:
            m[k['code']] = {x: k[x] for x in ('name', 'miete', 'kaufkraft', 'alq')}
    return m

def main():
    m = merkmale(); fehler = []
    kreise = []
    for code, seat in SEAT.items():
        j = q(angebotsart=1, wo=seat, umkreis=R, size=1, pav='false')
        felder = j['facetten']['berufsfeld']['counts']; gesamt = j['maxErgebnisse']
        geo = j['woOutput'].get('bereinigterOrt', '')
        # Pruefung 1: Ortserkennung (die Schnittstelle muss genau den gesuchten, eindeutigen Ort erkennen)
        if geo != seat:
            fehler.append('%s: gesucht %s, erkannt %s' % (code, seat, geo))
        # Pruefung 2: Summe der Berufsfelder = Gesamtzahl (1 % Toleranz)
        if gesamt < 100 or abs(sum(felder.values()) - gesamt) > max(2, 0.01 * gesamt):
            fehler.append('%s: Summe Berufsfelder %d, Gesamt %d' % (code, sum(felder.values()), gesamt))
        kreise.append({'code': code, 'name': m.get(code, {}).get('name', code), 'sitz': seat, 'geocode': geo,
                       'miete': m.get(code, {}).get('miete'), 'kaufkraft': m.get(code, {}).get('kaufkraft'),
                       'alq': m.get(code, {}).get('alq'), 'gesamt': gesamt, 'felder': felder})
        time.sleep(0.4)
    # Pruefung 3: Gegenprobe mit einer zweiten, anders gestellten Abfrage (Berufsfeld direkt als Filter)
    for code in ('02000', '04011', '03359'):
        k = next(x for x in kreise if x['code'] == code)
        f, n = max(k['felder'].items(), key=lambda x: x[1])
        live = q(angebotsart=1, wo=SEAT[code], umkreis=R, size=1, pav='false', berufsfeld=f)['maxErgebnisse']
        if abs(live - n) > max(3, 0.03 * n):
            fehler.append('%s: Berufsfeld %s Facette %d, Direktabfrage %d' % (code, f, n, live))
    # Pruefung 4: Veraenderung gegenueber dem Vormonat (mehr als 50 % gilt als Auffaelligkeit)
    if os.path.exists(OUT):
        alt = {k['code']: k['gesamt'] for k in json.load(open(OUT))['kreise'] if k['geocode'] == next(x['geocode'] for x in kreise if x['code'] == k['code'])}
        for k in kreise:
            a = alt.get(k['code'])
            if a and abs(k['gesamt'] - a) > 0.5 * a:
                fehler.append('%s: Gesamt %d gegenueber Vormonat %d' % (k['code'], k['gesamt'], a))
    if len(kreise) != len(SEAT):
        fehler.append('Kreisanzahl %d' % len(kreise))
    if fehler:
        print('PLAUSIBILITAETSPRUEFUNG GESCHEITERT, keine Datei geschrieben:'); print('\n'.join(fehler)); sys.exit(1)
    stand = datetime.datetime.now(ZoneInfo('Europe/Berlin')).strftime('%d.%m.%Y')
    json.dump({'abruf': stand, 'umkreis_km': R, 'kreise': kreise}, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False)
    print('OK', stand, len(kreise), 'Kreise,', sum(k['gesamt'] for k in kreise), 'Stellen-Zaehlungen')

main()
