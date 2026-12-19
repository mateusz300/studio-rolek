// Render okładek z okladki.json (tworzy go skrypty/okladka.py) do JPG 1080x1920.
import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const plik = process.argv[2];
const D = JSON.parse(fs.readFileSync(plik, "utf8"));
const folder = path.dirname(path.resolve(plik));
const tu = path.dirname(fileURLToPath(import.meta.url));
const szablon = pathToFileURL(path.join(tu, "..", "szablony", "okladka.html")).href;
const opcje = { headless: true };
if (process.env.CHROME) opcje.executablePath = process.env.CHROME; else opcje.channel = "chrome";
let p;
try { p = await chromium.launch(opcje); } catch { p = await chromium.launch({ headless: true }); }
const s = await p.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
for (const ok of D.okladki) {
  await s.goto(szablon);
  const abs = n => n && pathToFileURL(path.join(folder, n)).href;
  await s.evaluate(([D, ok]) => window.pokaz(D, ok), [D, { ...ok, kadr: abs(ok.kadr), osoba: abs(ok.osoba) }]);
  await s.locator("#o").screenshot({ path: path.join(folder, `okladka_${ok.nr}.jpg`), type: "jpeg", quality: 92 });
}
await p.close();
