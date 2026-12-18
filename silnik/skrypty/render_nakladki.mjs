// Render nakładek HTML klatka po klatce do PNG z przezroczystym tłem.
// Użycie: node skrypty/render_nakladki.mjs <os_czasu.json> <folder_wyjsciowy> [--podglad 3.2,7.5]
// --podglad zamiast całej sekwencji zapisuje tylko wybrane chwile (szybki podgląd kadrów kluczowych).
import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const [, , plikOsi, wyjscie, ...reszta] = process.argv;
if (!plikOsi || !wyjscie) { console.error("Użycie: render_nakladki.mjs <os_czasu.json> <folder> [--podglad t1,t2]"); process.exit(1); }
const os = JSON.parse(fs.readFileSync(plikOsi, "utf8"));
const fps = os.fps || 30;
const czas = os.czas;
const iPodglad = reszta.indexOf("--podglad");
const chwile = iPodglad >= 0 ? reszta[iPodglad + 1].split(",").map(Number) : null;
const RÓWNOLEGLE = Number(process.env.WATKI || 4);

const tu = path.dirname(fileURLToPath(import.meta.url));
const szablon = pathToFileURL(path.join(tu, "..", "szablony", "nakladki.html")).href;
fs.mkdirSync(wyjscie, { recursive: true });

// Chrome z systemu, jeśli jest (CHROME=ścieżka nadpisuje), inaczej Chromium z Playwright
const opcje = { headless: true };
if (process.env.CHROME) opcje.executablePath = process.env.CHROME; else opcje.channel = "chrome";
let przegladarka;
try { przegladarka = await chromium.launch(opcje); }
catch { przegladarka = await chromium.launch({ headless: true }); }

async function nowaStrona() {
  const s = await przegladarka.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
  await s.goto(szablon);
  await s.evaluate(o => window.zaladuj(o), os);
  return s;
}

const kadr = async (s, t, plik) => {
  await s.evaluate(t => window.pokazChwile(t), t);
  await s.locator("#scena").screenshot({ path: plik, omitBackground: true, type: "png" });
};

const start = Date.now();
if (chwile) {
  const s = await nowaStrona();
  for (const t of chwile) await kadr(s, t, path.join(wyjscie, `podglad_${t.toFixed(2)}.png`));
} else {
  const n = Math.ceil(czas * fps);
  // Klatki, na których nic nie widać, nie są renderowane: kopiujemy jedną pustą (duże przyspieszenie)
  const okna = (os.elementy || []).map(e => [e.od - 0.05, e.do + 0.05]);
  for (const w of os.napisy || []) okna.push([w.od - 0.1, w.do + 0.35]);
  const widac = t => okna.some(([a, b]) => t >= a && t < b);
  const pusta = path.join(wyjscie, "_pusta.png");
  { const s0 = await nowaStrona(); await s0.evaluate(() => window.pokazChwile(-999)); await s0.locator("#scena").screenshot({ path: pusta, omitBackground: true, type: "png" }); await s0.close(); }
  const strony = await Promise.all(Array.from({ length: RÓWNOLEGLE }, nowaStrona));
  let nast = 0, gotowe = 0;
  await Promise.all(strony.map(async s => {
    while (nast < n) {
      const i = nast++;
      const plik = path.join(wyjscie, `k${String(i).padStart(5, "0")}.png`);
      if (!widac(i / fps)) { fs.copyFileSync(pusta, plik); gotowe++; continue; }
      await kadr(s, i / fps, plik);
      if (++gotowe % 60 === 0) process.stdout.write(`\r  klatki: ${gotowe}/${n}`);
    }
  }));
  process.stdout.write(`\r  klatki: ${n}/${n}\n`);
}
await przegladarka.close();
console.log(`  render nakładek: ${((Date.now() - start) / 1000).toFixed(1)} s`);
