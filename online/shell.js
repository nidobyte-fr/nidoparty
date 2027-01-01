// Page d'accueil de la version en ligne : démarre Python, puis affiche l'app dans un cadre, côté organisateur ou côté invité.
"use strict";
const $ = id => document.getElementById(id), BASE = new URL(".", location).pathname, SIZE = "/*SIZE*/";
const HOME = "https://github.com/nidobyte-fr/nidoparty#installer";
let lang = (navigator.language || "fr").toLowerCase().startsWith("fr") ? "fr" : "en", frame = null, worker;
try { lang = localStorage.getItem("nidoparty.lang") || lang; } catch { /* langue du navigateur */ }
const say = (fr, en) => lang === "en" ? en : fr;
const asked = location.hash.slice(1), start = /^[ie]\/[\w-]+$/.test(asked) ? asked : "o/";

function texts() {
  document.documentElement.lang = lang;
  $("about").innerHTML = `<b id="late" hidden></b>` + say(`<b>Version en ligne, bêta.</b> Vos fêtes restent dans ce navigateur : sauvegardez-les. <span class="more">Pour les réponses en ligne et les envois, <a href="${HOME}" target="_blank" rel="noopener">installez NidoParty chez vous</a>.</span>`,
    `<b>Online version, beta.</b> Your parties stay in this browser: back them up. <span class="more">For online replies and sending, <a href="${HOME}" target="_blank" rel="noopener">install NidoParty at home</a>.</span>`);
  due(); $("save").title = say("Enregistre vos fêtes dans un fichier, à reprendre dans Réglages, ici ou chez vous", "Saves your parties to a file, to bring back in Settings, here or at home");
  $("reset").textContent = say("Recommencer", "Start over"); $("page").setAttribute("aria-label", say("Page affichée", "Page shown"));
}
const failed = text => { $("load").hidden = true; $("state").textContent = text; };

function call(message, move = []) {
  return new Promise((ok, ko) => { const { port1, port2 } = new MessageChannel(); port1.onmessage = ({ data }) => data.error ? ko(new Error(data.error)) : ok(data.ok); worker.postMessage(message, [port2, ...move]); });
}
function confirmation(text, yes, no) {
  const box = $("ask"); box.querySelector("p").textContent = text; box.querySelector(".go").textContent = yes; const other = box.querySelector("[value=no]"); other.textContent = no ?? ""; other.hidden = !no;
  box.returnValue = ""; box.showModal(); return new Promise(ok => { box.onclose = () => ok(box.returnValue === "yes"); });
}

// --- Menu des pages : organisateur, inscription, et chaque invité ---
async function menu() {
  const parties = await call({ kind: "pages" }), list = $("page"), now = where();
  list.replaceChildren(new Option(say("Organisateur", "Organiser"), "o/"), ...parties.map(p => {
    const group = document.createElement("optgroup"); group.label = p.title;
    group.append(...(p.join ? [new Option(say("Page d'inscription", "Sign-up page"), `e/${p.join}`)] : []), ...p.guests.map(g => new Option(say(`Invité : ${g.name}`, `Guest: ${g.name}`), `i/${g.token}`)));
    return group;
  }));
  list.value = now; if (list.selectedIndex < 0) list.value = "o/";
}
const where = () => { try { return frame.contentWindow.location.pathname.slice(BASE.length); } catch { return "o/"; } };

// --- Sauvegarde : le navigateur peut effacer ses données, on rappelle donc ce qui n'est pas encore dans un fichier ---
// count : changements depuis la dernière sauvegarde ; since : date du premier d'entre eux.
const memo = (key, value) => { try { return value === undefined ? Number(localStorage.getItem(`nidoparty.${key}`)) || 0 : localStorage.setItem(`nidoparty.${key}`, value); } catch { return 0; } };
function unsaved(count) {
  if (count === undefined) return memo("unsaved");
  if (!count) memo("since", 0); else if (!memo("since")) memo("since", Date.now());
  memo("unsaved", count); due();
}
function due() {
  const wait = unsaved() > 0, days = wait ? Math.floor((Date.now() - memo("since")) / 864e5) : 0;
  $("save").classList.toggle("due", wait); $("save").textContent = wait ? say("À sauvegarder", "Back up now") : say("Sauvegarder", "Back up");
  $("late").hidden = days < 3; $("late").textContent = say(`Pas de sauvegarde depuis ${days} jours. `, `No backup for ${days} days. `);
}

// --- Ce que l'app affichée ne peut pas faire ici ---
async function save(url, fallback) {  // un cadre ne télécharge pas toujours une réponse fabriquée dans le navigateur
  const whole = /\/api\/parties\/export/.test(url), before = unsaved(), answer = await fetch(url); if (!answer.ok) return;
  const name = answer.headers.get("content-disposition")?.match(/filename="([^"]+)"/)?.[1] || fallback || "nidoparty", a = document.createElement("a");
  a.href = URL.createObjectURL(await answer.blob()); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000);
  if (whole) unsaved(Math.max(0, unsaved() - before));
}
function dress() {
  const page = frame.contentDocument; if (!page) return;
  const follow = () => { const now = page.documentElement.lang === "en" ? "en" : "fr"; if (now !== lang) { lang = now; texts(); menu(); } };
  if (where() === "o/") { follow(); new MutationObserver(follow).observe(page.documentElement, { attributeFilter: ["lang"] }); }
  page.addEventListener("click", e => {
    const link = e.target.closest?.("a[href]"), to = link?.getAttribute("href") ?? "";
    if (/^(sms:|mailto:|https:\/\/wa\.me\/)/.test(to)) {
      e.preventDefault(); e.stopImmediatePropagation();
      confirmation(say("Votre appli s'ouvrirait avec le message prêt à partir. Mais ici, les liens des invités ne marchent que dans ce navigateur : pour recevoir leurs réponses, installez NidoParty chez vous, puis importez-y votre sauvegarde.",
        "Your app would open with the message ready to go. But here, guest links only work in this browser: to receive replies, install NidoParty at home, then import your backup there."), say("Compris", "Got it"));
    } else if (link?.hasAttribute("download")) { e.preventDefault(); save(link.href, link.download); }
  }, true);
  try { Object.defineProperty(frame.contentWindow.navigator, "share", { value: undefined, configurable: true }); } catch { /* le bouton de partage reste */ }
  menu();
}
function show(path) {
  frame?.remove(); frame = document.createElement("iframe"); frame.title = "NidoParty"; frame.src = BASE + path; frame.onload = dress; document.body.insertBefore(frame, $("ask"));
}

async function begin() {
  texts();
  if (!isSecureContext) return location.replace(location.href.replace(/^http:/, "https:"));  // sans HTTPS, le navigateur refuse de faire tourner l'app
  $("state").textContent = say(`Chargement de l'application dans votre navigateur, ${SIZE} Mo la première fois.`, `Loading the app in your browser, ${SIZE} MB the first time.`);
  if (!navigator.serviceWorker || !window.indexedDB || !navigator.locks) return failed(say("NidoParty ne peut pas fonctionner dans ce navigateur. Essayez hors de la navigation privée, ou avec un autre navigateur à jour.", "NidoParty can't run in this browser. Try outside private browsing, or with another up-to-date browser."));
  try {
    navigator.serviceWorker.addEventListener("message", ({ data, ports: [port] }) => {
      port.postMessage({ taken: true });
      call({ kind: "request", lang, ...data }, [data.body]).then(ok => { port.postMessage({ ok }); if (data.method !== "GET" && ok.status < 400) unsaved(unsaved() + 1); }, () => port.postMessage({ ok: null }));
    });
    navigator.serviceWorker.startMessages();
    await navigator.serviceWorker.register("sw.js");
    await navigator.serviceWorker.ready;
    if (!navigator.serviceWorker.controller) await new Promise(ok => navigator.serviceWorker.addEventListener("controllerchange", ok, { once: true }));
    worker = new Worker("worker.js", { type: "module" });
    await Promise.race([call({ kind: "ready" }), new Promise((_, ko) => { worker.onerror = e => ko(new Error(e.message)); })]);
  } catch (err) {
    console.error(err);
    if (/SSL|certificate/i.test(err.message)) return failed(say("Le certificat de sécurité de ce site n'est pas valable pour l'instant, et le navigateur refuse de démarrer NidoParty. Réessayez plus tard.", "This site's security certificate is not valid at the moment, so the browser refuses to start NidoParty. Try again later."));
    return failed(say("NidoParty n'a pas pu démarrer. Rechargez la page. Détail : ", "NidoParty could not start. Reload the page. Details: ") + String(err.message || err).trim().split("\n").pop().slice(0, 300));
  }
  $("wait").hidden = true; $("tools").hidden = false; show(start);
}
$("page").onfocus = $("page").onpointerenter = () => menu();
$("page").onchange = e => { const path = e.target.value; if (asked) history.replaceState(null, "", BASE); show(path); };
addEventListener("storage", due);
$("save").onclick = () => { navigator.storage?.persist?.(); save(`${BASE}o/api/parties/export`); };
$("reset").onclick = async () => {
  if (!await confirmation(say("Tout effacer et revenir à la fête d'exemple ? Ce que vous n'avez pas sauvegardé sera perdu.", "Erase everything and go back to the sample party? Anything you have not backed up will be lost."), say("Tout effacer", "Erase everything"), say("Annuler", "Cancel"))) return;
  await call({ kind: "reset" }); unsaved(0); show("o/");
};
begin();
