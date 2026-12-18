// Scena „mapa z lokalizacją”: przelot kamery nad miastem, pinezka mieszkania, linie i karty z czasem dojścia.
// Użycie: node skrypty/mapa.mjs <mapa.json> <wyjscie.mp4> [--podglad 1.5,4,6]
// Gotowy plik MP4 (1080x1920) wstawiasz do rolki jako wstawkę: {"plik": "mapa.mp4", "tryb": "pelny", ...}.
// Mapa: wektorowe kafelki OpenFreeMap (dane OpenStreetMap, darmowe także komercyjnie, wymagają atrybucji,
// którą scena dopisuje w rogu). Potrzebny internet przy renderze. Wzór pliku: przyklady/mapa_przyklad.json.
import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";
import { spawn } from "node:child_process";
import { fileURLToPath, pathToFileURL } from "node:url";

const [, , plikCfg, wyjscie, ...reszta] = process.argv;
if (!plikCfg || !wyjscie) { console.error("Użycie: mapa.mjs <mapa.json> <wyjscie.mp4> [--podglad t1,t2]"); process.exit(1); }
const tu = path.dirname(fileURLToPath(import.meta.url));
const SILNIK = path.join(tu, "..");
const cfg = JSON.parse(fs.readFileSync(plikCfg, "utf8"));
const marka = JSON.parse(fs.readFileSync(path.join(SILNIK, "marka", "marka.json"), "utf8"));

const STYLE = {
  jasny: "https://tiles.openfreemap.org/styles/positron",
  ciemny: "https://tiles.openfreemap.org/styles/dark",
  kolorowy: "https://tiles.openfreemap.org/styles/liberty",
};
const C = {
  dlugosc: 6, fps: 30, zoom_od: 11, zoom_do: 15, pochylenie: 45, obrot: -12, styl: "jasny",
  kolor_akcent: marka.kolor_akcent || "#C8A46A", kolor_jasny: marka.kolor_jasny || "#fff", kolor_ciemny: marka.kolor_ciemny || "#1c1c1a",
  atrybucja: "© OpenFreeMap © OpenMapTiles © OpenStreetMap", ...cfg,
};
C.styl_url = cfg.styl_url || STYLE[C.styl] || STYLE.jasny;
if (!Array.isArray(C.srodek) || !Array.isArray(C.punkty)) { console.error("mapa.json: potrzebne pola srodek [dł, szer] i punkty[]"); process.exit(1); }
for (const p of C.punkty) {  // ikony Lucide z szablony/ikony (nieznana -> map-pin)
  const ik = path.join(SILNIK, "szablony", "ikony", (p.ikona || "map-pin") + ".svg");
  p.ikona_svg = fs.readFileSync(fs.existsSync(ik) ? ik : path.join(SILNIK, "szablony", "ikony", "map-pin.svg"), "utf8");
  if (!fs.existsSync(ik)) console.warn(`Uwaga: nie ma ikony „${p.ikona}”, używam map-pin.`);
}

const opcje = { headless: true, args: ["--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--enable-webgl"] };
if (process.env.CHROME) opcje.executablePath = process.env.CHROME; else opcje.channel = "chrome";
let przegladarka;
try { przegladarka = await chromium.launch(opcje); } catch { przegladarka = await chromium.launch({ headless: true, args: opcje.args }); }
const s = await przegladarka.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
s.on("pageerror", e => console.error("Błąd strony:", e.message));
await s.goto(pathToFileURL(path.join(SILNIK, "szablony", "mapa.html")).href);
await s.evaluate(c => window.przygotuj(c), C);

const START = Date.now();
const iPod = reszta.indexOf("--podglad");
if (iPod >= 0) {
  const chwile = reszta[iPod + 1].split(",").map(Number), baza = wyjscie.replace(/\.mp4$/i, "");
  for (const t of chwile) { await s.evaluate(t => window.klatka(t), t); await s.screenshot({ path: `${baza}_${t}s.jpg`, type: "jpeg", quality: 88 }); }
  console.log(`Podgląd: ${chwile.length} kadrów (${baza}_<t>s.jpg)`);
} else {
  const N = Math.round(C.dlugosc * C.fps);
  const ff = spawn("ffmpeg", ["-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", String(C.fps), "-c:v", "mjpeg", "-i", "-",
    "-c:v", "libx264", "-preset", process.env.PRESET || "fast", "-crf", "17", "-pix_fmt", "yuv420p",
    "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-movflags", "+faststart", wyjscie], { stdio: ["pipe", "inherit", "inherit"] });
  const koniec = new Promise((ok, zle) => ff.on("close", k => k === 0 ? ok() : zle(new Error("ffmpeg zakończył się kodem " + k))));
  for (let i = 0; i < N; i++) {
    await s.evaluate(t => window.klatka(t), i / C.fps);
    const jpg = await s.screenshot({ type: "jpeg", quality: 95 });
    if (!ff.stdin.write(jpg)) await new Promise(r => ff.stdin.once("drain", r));
    if (i % C.fps === 0) process.stdout.write(`\rMapa: ${i}/${N} klatek, ${((Date.now() - START) / 1000).toFixed(0)} s`);
  }
  ff.stdin.end(); await koniec;
  console.log(`\nMapa gotowa: ${wyjscie} (${C.dlugosc} s, ${((Date.now() - START) / 1000).toFixed(0)} s renderu)`);
}
await przegladarka.close();
