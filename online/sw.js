// Tient lieu de serveur : les adresses de l'app sont confiées à la page d'accueil, qui les passe à Python.
const BUILD = "/*BUILD*/", BASE = new URL(registration.scope).pathname;
const GUEST = /^(?:[ie]\/|style\.css$|icon)/;

addEventListener("install", e => e.waitUntil(skipWaiting()));
addEventListener("activate", e => e.waitUntil((async () => {
  for (const name of await caches.keys()) if (name.startsWith("nidoparty-") && name !== `nidoparty-${BUILD}`) await caches.delete(name);
  await clients.claim();
})()));

async function ask(message) {
  const pages = (await clients.matchAll({ type: "window" })).filter(c => c.frameType === "top-level").sort((a, b) => (b.focused - a.focused) || ((b.visibilityState === "visible") - (a.visibilityState === "visible")));
  for (const page of pages) {  // un onglet en veille ne répond pas : on passe au suivant
    const answer = await new Promise(ok => {
      const { port1, port2 } = new MessageChannel(), late = setTimeout(() => ok(null), 2000);
      port1.onmessage = ({ data }) => data.taken ? clearTimeout(late) : ok(data);
      page.postMessage(message, [port2]);
    });
    if (answer) return answer.ok;
  }
}

async function serve(request, path, side) {
  const url = new URL(request.url), headers = {};
  for (const name of ["content-type", "x-nidoparty", "accept-language"]) if (request.headers.has(name)) headers[name] = request.headers.get(name);
  headers["accept-language"] ??= navigator.language || "fr";
  const answer = await ask({ side, method: request.method, url: `/${path}${url.search}`, headers, body: await request.arrayBuffer() });
  if (!answer) return new Response(JSON.stringify({ detail: "Rechargez la page" }), { status: 503, headers: { "content-type": "application/json" } });
  return new Response([204, 303, 304].includes(answer.status) ? null : answer.body, { status: answer.status, headers: answer.headers });
}

async function cached(request) {
  const cache = await caches.open(`nidoparty-${BUILD}`), found = await cache.match(request.url);
  if (found) return found;
  const answer = await fetch(request);
  if (answer.ok) await cache.put(request.url, answer.clone());
  return answer;
}

async function shell(request) {  // la dernière version si le réseau répond, sinon celle déjà reçue
  const cache = await caches.open(`nidoparty-${BUILD}`);
  try { const answer = await fetch(request); if (answer.ok) await cache.put(request.url || request, answer.clone()); return answer; }
  catch (err) { const found = await cache.match(request.url || request); if (found) return found; throw err; }
}

addEventListener("fetch", e => {
  const { request } = e, url = new URL(request.url);
  if (url.origin !== location.origin || !url.pathname.startsWith(BASE)) return;
  const path = url.pathname.slice(BASE.length), organizer = path.startsWith("o/"), guest = GUEST.test(path);
  if (request.destination === "document") e.respondWith(guest ? Response.redirect(`${BASE}#${path}`) : shell(organizer ? BASE : request));  // un lien d'invité ouvert à part : la page d'accueil l'affiche
  else if (organizer) e.respondWith(serve(request, path.slice(2), "o"));
  else if (guest) e.respondWith(serve(request, path, "g"));
  else if (path.startsWith("python/")) e.respondWith(cached(request));
  else e.respondWith(shell(request));
});
