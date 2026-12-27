const CACHE = 'twiggy-genie-shell-v2';
const SHELL = ['/assets/style.css', '/assets/layout.css', '/assets/ui.js', '/assets/art.js', '/assets/logo.jpg', '/assets/icon-192.png', '/assets/favicon.png'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});

self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  // Never cache API, auth, MCP, or metrics endpoints
  if (e.request.method !== 'GET' || url.pathname.startsWith('/api/') || url.pathname.startsWith('/mcp')) return;
  if (url.pathname.startsWith('/assets/')) {
    // Network-first for JS/CSS so deployments take effect immediately
    if (url.pathname.endsWith('.js') || url.pathname.endsWith('.css')) {
      e.respondWith(fetch(e.request).then(res => {
        if (res.ok) {
          const copy = res.clone();
          caches.open(CACHE).then(c => c.put(e.request, copy));
        }
        return res;
      }).catch(() => caches.match(e.request)));
      return;
    }
    e.respondWith(caches.match(e.request).then(r => r || fetch(e.request)));
  }
});
