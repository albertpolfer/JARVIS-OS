// Guarda solo la interfaz. Nunca almacena respuestas de /api: los datos personales no pasan por esta caché.
const CACHE = 'jarvis-shell-v1'
self.addEventListener('install', e => { e.waitUntil(caches.open(CACHE).then(c => c.addAll(['/', '/manifest.webmanifest', '/icons/icon-192.png'])).then(() => self.skipWaiting())) })
self.addEventListener('activate', e => { e.waitUntil(caches.keys().then(k => Promise.all(k.filter(x => x !== CACHE).map(x => caches.delete(x)))).then(() => self.clients.claim())) })
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url)
  if (e.request.method !== 'GET' || u.origin !== location.origin || u.pathname.startsWith('/api') || u.pathname === '/ws') return
  if (u.pathname.startsWith('/assets/')) {
    e.respondWith(caches.match(e.request).then(hit => hit || fetch(e.request).then(r => { if (r.ok) { const c = r.clone(); e.waitUntil(caches.open(CACHE).then(x => x.put(e.request, c))) } return r })))
  } else if (e.request.mode === 'navigate') {
    e.respondWith(fetch(e.request).then(r => { if (!r.ok) throw 0; const c = r.clone(); e.waitUntil(caches.open(CACHE).then(x => x.put('/', c))); return r }).catch(() => caches.match('/')))
  }
})
self.addEventListener('push', e => {
  let d = {}; try { d = e.data.json() } catch { /* aviso sin datos */ }
  e.waitUntil(self.registration.showNotification(d.title || 'JARVIS', { icon: '/icons/icon-192.png', badge: '/icons/icon-192.png', data: { url: d.level === 'approval' ? '/#inicio' : '/#centro' } }))
})
self.addEventListener('notificationclick', e => {
  e.notification.close()
  e.waitUntil(self.clients.matchAll({ type: 'window' }).then(w => w[0] ? w[0].focus().then(c => c.navigate(e.notification.data.url)) : self.clients.openWindow(e.notification.data.url)))
})
