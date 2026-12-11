"""Erzeugt docs/index.html (PWA) aus lebenschancen_ui.html und schreibt sw.js mit Versionsnummer = Datenstand."""
import pathlib,re,hashlib
P=pathlib.Path(__file__).resolve().parent; h=(P/'lebenschancen_ui.html').read_text(encoding='utf-8')
head='<link rel="manifest" href="manifest.webmanifest"><meta name="theme-color" content="#0f2a3d"><link rel="icon" href="icons/icon-192.png"><link rel="apple-touch-icon" href="icons/icon-192.png">'
reg="<script>if('serviceWorker' in navigator){navigator.serviceWorker.register('sw.js').then(r=>{r.update&&r.update()}).catch(()=>{})}</script>"
h=h.replace('</head>',head+'</head>',1).replace('</body>',reg+'</body>',1)
(P/'docs').mkdir(exist_ok=True); (P/'docs'/'index.html').write_text(h,encoding='utf-8')
v=hashlib.sha256(h.encode()).hexdigest()[:12]
sw=f"""const V='lc-{v}';const FILES=['./','index.html','manifest.webmanifest','icons/icon-192.png','icons/icon-512.png'];
self.addEventListener('install',e=>{{e.waitUntil(caches.open(V).then(c=>c.addAll(FILES)).then(()=>self.skipWaiting()))}});
self.addEventListener('activate',e=>{{e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x!==V).map(x=>caches.delete(x)))).then(()=>self.clients.claim()))}});
self.addEventListener('fetch',e=>{{if(e.request.method!=='GET')return;e.respondWith(fetch(e.request).then(r=>{{const c=r.clone();caches.open(V).then(x=>x.put(e.request,c));return r}}).catch(()=>caches.match(e.request)))}});
"""
(P/'docs'/'sw.js').write_text(sw,encoding='utf-8'); print('PWA',v,len(h))
