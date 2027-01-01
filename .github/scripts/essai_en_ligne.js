// Essaie la version en ligne dans un vrai navigateur : node essai_en_ligne.js dossier [dossier des captures]
const assert = require("node:assert"), fs = require("node:fs"), http = require("node:http"), path = require("node:path");
const { chromium } = require("playwright");
const [site, shots] = process.argv.slice(2), TYPES = { ".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm", ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png", ".webmanifest": "application/manifest+json" };

// Comme GitHub Pages : 404.html, avec le statut 404, pour une adresse inconnue.
const server = http.createServer((request, answer) => {
  let file = path.join(site, decodeURIComponent(new URL(request.url, "http://x").pathname)), status = 200;
  if (file.endsWith("/")) file += "index.html";
  if (!fs.existsSync(file) || fs.statSync(file).isDirectory()) { file = path.join(site, "404.html"); status = 404; }
  answer.writeHead(status, { "content-type": TYPES[path.extname(file)] ?? "application/octet-stream" }); answer.end(fs.readFileSync(file));
});

(async () => {
  await new Promise(ok => server.listen(0, "127.0.0.1", ok));
  const home = `http://127.0.0.1:${server.address().port}/`, browser = await chromium.launch(), errors = [];
  const context = await browser.newContext({ viewport: { width: 1100, height: 900 }, deviceScaleFactor: 2, locale: "fr-FR" });
  context.setDefaultTimeout(30000);
  context.on("page", p => { p.on("pageerror", e => errors.push(e.message)); p.on("console", m => m.type() === "error" && !/status of 4\d\d/.test(m.text()) && errors.push(`${m.text()} ${m.location().url}`)); });
  const outside = []; context.on("request", r => { if (/^https?:/.test(r.url()) && !r.url().startsWith(home)) outside.push(r.url()); });
  const page = await context.newPage(), app = page.frameLocator("iframe"), shot = async name => { if (shots) { await page.waitForTimeout(400); await page.screenshot({ path: path.join(shots, `${name}.png`) }); } };
  const step = text => console.log("ok", text);

  await page.goto(home);
  await app.getByRole("tab", { name: "Invités" }).waitFor(); await shot("accueil"); step("démarrage");

  await app.locator("#new").click(); await app.locator("#n-title").fill("Ma crémaillère"); await shot("nouvelle-fete"); await app.locator("dialog .primary").click();
  await app.getByRole("tab", { name: "Invités" }).click(); await app.locator("#g-add").click();
  await app.locator("#h-name").fill("Les voisins"); await app.locator("#h-phone").fill("06 39 98 00 77"); await app.locator("dialog .primary").click();
  await app.getByText("Les voisins").first().waitFor(); await shot("ma-fete"); step("fête et foyer créés");

  assert.equal(await page.textContent("#save"), "À sauvegarder");
  const [file] = await Promise.all([page.waitForEvent("download"), page.click("#save")]), saved = JSON.parse(fs.readFileSync(await file.path(), "utf8"));
  assert(JSON.stringify(saved).includes("Les voisins") && !JSON.stringify(saved).includes(home)); assert.match(file.suggestedFilename(), /^nidoparty-.*\.json$/);
  await page.waitForFunction(() => document.getElementById("save").textContent === "Sauvegarder"); step("sauvegarde");

  await page.reload(); await app.getByRole("tab", { name: "Invités" }).click(); await app.getByText("Les voisins").first().waitFor(); step("retrouvée après rechargement");

  await app.locator("[data-send], [data-way]").first().click().catch(() => {});
  await page.hover("#page"); await page.waitForFunction(() => [...document.querySelectorAll("#page option")].some(o => /Les voisins/.test(o.textContent)));
  const key = await page.evaluate(() => [...document.querySelectorAll("#page option")].find(o => /Les voisins/.test(o.textContent)).value);
  await page.selectOption("#page", key); await app.getByText("Oui, avec plaisir").click(); await app.locator("button.button").click();
  await app.getByText("votre réponse est enregistrée").waitFor(); await shot("reponse-invite");
  await app.locator("a.look.nuit").click(); await page.waitForFunction(() => getComputedStyle(document.querySelector("iframe").contentDocument.body).backgroundColor.match(/\d+/)[0] < 80);
  await app.getByText("English", { exact: true }).click(); await app.getByText("Will you be there?").waitFor(); step("réponse d'un invité, nuit, anglais");

  const other = await context.newPage(); await other.goto(home + key); await other.frameLocator("iframe").getByText("Ma crémaillère").first().waitFor(); await other.close(); step("lien d'un invité dans un autre onglet");

  await page.selectOption("#page", "o/"); await app.getByRole("tab", { name: "Invités" }).click(); await app.locator("tr", { hasText: "Les voisins" }).getByText("Oui").first().waitFor(); step("réponse vue par l'organisateur");

  await context.setOffline(true); await page.reload(); await app.getByRole("tab", { name: "Invités" }).waitFor(); await context.setOffline(false); step("sans réseau");

  await page.click("#reset"); await page.locator("#ask .go").click(); await app.getByText("Les 30 ans de Camille").first().waitFor(); assert.equal(await app.locator("#events").count(), 0); step("recommencer");
  await app.getByRole("tab", { name: "Invités" }).click(); await app.locator("[data-wa], [data-way], [data-send]").first().click(); await shot("envoi");
  await app.locator('a[href^="https://wa.me"]').first().click(); await page.getByText("ne marchent que dans ce navigateur").waitFor(); await shot("envoi-explique"); await page.locator("#ask .go").click(); step("envoi expliqué");
  await page.reload(); await page.setViewportSize({ width: 390, height: 844 }); await app.getByRole("tab", { name: "Invités" }).waitFor(); await shot("telephone");

  const stranger = await (await browser.newContext({ locale: "fr-FR" })).newPage(); await stranger.goto(home + key);
  await stranger.frameLocator("iframe").getByText("Page introuvable").waitFor(); step("lien ouvert ailleurs, sans la fête");

  assert.deepEqual(outside, [], "appel à un autre site"); assert.deepEqual(errors, []);
  await browser.close(); server.close(); console.log("tout est bon");
})().catch(err => { console.error(err); process.exit(1); });
