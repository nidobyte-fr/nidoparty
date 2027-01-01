// Python et la base du visiteur, à l'écart de la page pour ne pas la figer. Un seul onglet à la fois touche à la base.
import { loadPyodide } from "./python/pyodide.mjs";

const SITE = new URL(".", import.meta.url).href.replace(/\/$/, "");
let python, app, version = null;

// --- Rangement dans le navigateur ---
const open = () => new Promise((ok, ko) => { const r = indexedDB.open("nidoparty", 1); r.onupgradeneeded = () => r.result.createObjectStore("app"); r.onsuccess = () => ok(r.result); r.onerror = () => ko(r.error); });
const box = open();
async function store(mode, work) {
  const tx = (await box).transaction("app", mode);
  return new Promise((ok, ko) => { const r = work(tx.objectStore("app")); tx.oncomplete = () => ok(r.result); tx.onerror = tx.onabort = () => ko(tx.error); });
}
async function keep() {
  const changed = app.changed(); if (!changed) return;
  const [db, cookies] = changed.toJs(); changed.destroy();
  version = crypto.randomUUID(); await store("readwrite", s => s.put({ version, db, cookies }, "base"));
}
async function latest(fresh) {  // un autre onglet a pu écrire depuis
  const saved = fresh ? null : await store("readonly", s => s.get("base"));
  if (saved && saved.version === version) return;
  if (saved) { const data = python.toPy(saved.db); app.load(data.tobytes ? data.tobytes() : data, saved.cookies, SITE); version = saved.version; data.destroy?.(); }
  else { await app.start(SITE); await keep(); }
}
const alone = work => navigator.locks.request("nidoparty", work);

// --- Démarrage ---
const ready = (async () => {
  const packages = await (await fetch("python/packages.json")).json();
  python = await loadPyodide({ indexURL: new URL("python/", import.meta.url).href });
  await python.loadPackage(packages.map(name => new URL(`python/${name}`, import.meta.url).href), { messageCallback: () => {} });
  python.unpackArchive(await (await fetch("python/app.zip")).arrayBuffer(), "zip", { extractDir: "/nidoparty" });
  python.runPython(`
import os, sys, time
os.environ["TZ"] = ${JSON.stringify(Intl.DateTimeFormat().resolvedOptions().timeZone || "Europe/Paris")}
if hasattr(time, "tzset"): time.tzset()
sys.path.insert(0, "/nidoparty")
from online import server
server.without_threads()
app = server.Online()`);
  app = python.globals.get("app");
  await alone(() => latest());
})();

const work = {
  pages: () => { const list = app.pages(), out = list.toJs({ dict_converter: Object.fromEntries }); list.destroy(); return out; },
  reset: async () => { await latest(true); return true; },
  async request({ side, method, url, headers, body, lang }) {
    const answer = await app.handle(side, method, url, python.toPy(headers), python.toPy(new Uint8Array(body)).tobytes(), lang);
    const [status, found, data] = answer.toJs(); answer.destroy();
    await keep();
    return { status, headers: found, body: data };
  },
};
onmessage = async ({ data: { kind, ...rest }, ports: [port] }) => {
  try {
    await ready;
    if (kind === "ready") return port.postMessage({ ok: true });
    port.postMessage({ ok: await alone(async () => { if (kind !== "reset") await latest(); return work[kind](rest); }) });
  } catch (err) { console.error(err); port.postMessage({ error: String(err) }); }
};
