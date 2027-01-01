/* Plataforma Educacional PWA: sem cache de páginas privadas, APIs, PDFs ou arquivos enviados. */
const CACHE_NAME = 'plataforma-pwa-estatico-v4';
const CACHE_PREFIXES = ['arkedus-pwa-estatico-', 'plataforma-pwa-estatico-'];
const STATIC_ASSETS = [
  '/offline',
  '/static/img/plataforma-app-192.png',
  '/static/img/plataforma-app-512.png',
  '/static/img/plataforma-app-maskable-512.png'
];
self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE_NAME).then(cache => cache.addAll(STATIC_ASSETS)));
  self.skipWaiting();
});
self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter(key => CACHE_PREFIXES.some(prefix => key.startsWith(prefix)) && key !== CACHE_NAME).map(key => caches.delete(key)));
    await self.clients.claim();
  })());
});
self.addEventListener('fetch', event => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (req.mode === 'navigate') {
    // Navegação sempre ao servidor: sessão, notas e avaliações nunca no cache.
    event.respondWith(fetch(req).catch(async () => (await caches.match('/offline')) || Response.error()));
    return;
  }
  const allowed = STATIC_ASSETS.slice(1);
  if (allowed.includes(url.pathname)) {
    event.respondWith(caches.match(req).then(cached => cached || fetch(req)));
  }
});
