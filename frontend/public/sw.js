const CACHE = 'bmsmiles-public-v1'
self.addEventListener('install', event => event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(['/offline.html','/brand.svg']))))
self.addEventListener('activate', event => event.waitUntil(caches.keys().then(names => Promise.all(names.filter(name => name.startsWith('bmsmiles-public-') && name !== CACHE).map(name => caches.delete(name))))))
self.addEventListener('fetch', event => {
  if (event.request.method === 'GET' && event.request.mode === 'navigate' && new URL(event.request.url).origin === self.location.origin && !new URL(event.request.url).pathname.startsWith('/api/')) {
    event.respondWith(fetch(event.request).catch(() => caches.match('/offline.html')))
  }
})
