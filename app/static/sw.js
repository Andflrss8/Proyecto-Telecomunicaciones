// Define la versión de la caché en el dispositivo.
const CACHE_NAME = "telecom-chat-v4";
// Define las rutas que entran en la caché.
const ASSETS = ["/", "/mobile", "/static/chat.css", "/static/chat.js", "/static/acoustic.js",
  "/static/acoustic-link.js", "/static/microphone-worklet.js",
  "/static/manifest.json", "/static/icon-192.png", "/static/icon-512.png"];
// Registra la reacción a «install» en el navegador.
self.addEventListener("install", event => {
  // Ejecuta waitUntil con los datos de este paso.
  event.waitUntil(caches.open(CACHE_NAME).then(cache => cache.addAll(ASSETS)));
  // Ejecuta skipWaiting con los datos de este paso.
  self.skipWaiting();
});
// Registra la reacción a «activate» en el navegador.
self.addEventListener("activate", event => {
  // Ejecuta waitUntil con los datos de este paso.
  event.waitUntil(caches.keys().then(keys => Promise.all(keys
    .filter(key => key.startsWith("telecom-") && key !== CACHE_NAME)
    .map(key => caches.delete(key)))).then(() => self.clients.claim()));
});
// Registra la reacción a «fetch» en el navegador.
self.addEventListener("fetch", event => {
  // Define el valor de «url».
  const url = new URL(event.request.url);
  // Interrumpe esta ruta si la condición indica que no debe continuar.
  if (event.request.method !== "GET" || url.origin !== self.location.origin ||
      !ASSETS.includes(url.pathname) || url.search) return;
  // Ejecuta respondWith con los datos de este paso.
  event.respondWith(fetch(event.request).then(response => {
    // Evalúa response.ok para decidir si entra en esta rama.
    if (response.ok) {
      // Define el valor de «copy» a partir de clone.
      const copy = response.clone();
      // Ejecuta waitUntil con los datos de este paso.
      event.waitUntil(caches.open(CACHE_NAME).then(cache => cache.put(event.request, copy)));
    }
    // Devuelve la respuesta de la operación a quien llamó esta operación.
    return response;
  }).catch(() => caches.match(event.request)));
});
