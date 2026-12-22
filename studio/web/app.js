// Studio rolek: interfejs (bez bibliotek). Widoki: biblioteka, nowa rolka, ekran rolki z etapami, style, marka, koszty, system.
"use strict";
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const app = $("#app");
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const czas = s => { if (s == null || isNaN(s)) return "–"; const m = Math.floor(s / 60), r = s - m * 60; return `${m}:${r.toFixed(1).padStart(4, "0").replace(".", ",")}`; };
const ETAPY = [["nagranie", "Nagranie"], ["ciecie", "Cięcie"], ["plan", "Plan ekranów"], ["podglad", "Podgląd"], ["render", "Render"], ["gotowy", "Gotowa rolka"]];
const RODZAJE = { kamera: "Ty w kadrze", spacer: "Spacer z lektorem", prezentacja: "Prezentacja (sama muzyka)", porada: "Porada rynkowa" };
// „Prezentacja” to spacer bez lektora w stylu Prezentacja premium (na serwerze: rodzaj spacer + styl prezentacja)
const rodzajK = r => r.rodzaj === "spacer" && r.styl === "prezentacja" ? "prezentacja" : r.rodzaj;
const rodzajN = r => RODZAJE[rodzajK(r)] || r.rodzaj;
const STANY = { czeka: ["Czeka na Ciebie", "s-czeka"], pracuje: ["Pracuje w tle", "s-pracuje"], gotowe: ["Gotowe", "s-gotowe"], blad: ["Błąd", "s-blad"], szkic: ["Szkic", "s-szkic"], anulowana: ["Anulowana", "s-anulowana"] };
const TYPY = ["hook", "duzy", "etykieta", "parametry", "cena", "lista", "naklejka", "karta_info", "wyszukiwarka", "slowo", "cta", "znak", "winieta", "pasek_postepu"];
let timer = null, STYLE = null, FIRMY = null;

async function api(sciezka, opcje = {}) {
  const r = await fetch(sciezka, { headers: { "Content-Type": "application/json" }, ...opcje, body: opcje.body && typeof opcje.body !== "string" ? JSON.stringify(opcje.body) : opcje.body });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.blad || `Błąd ${r.status}`);
  return d;
}
const akcja = (id, dane) => api(`/api/rolki/${id}/akcja`, { method: "POST", body: dane });
function toast(t) { const d = document.createElement("div"); d.className = "toast"; d.textContent = t; document.body.appendChild(d); setTimeout(() => d.remove(), 3200); }
async function style() { return STYLE ??= await api("/api/style"); }
async function firmy() { return FIRMY ??= await api("/api/firmy"); }

// ------------------------------------------------------------ router
async function trasa() {
  clearInterval(timer); timer = null;
  zatrzymajPodglad();
  const h = location.hash.replace(/^#/, "") || "/";
  $$(".ik[data-tab]").forEach(a => a.classList.toggle("akt", (h === "/" && a.dataset.tab === "bib") || h.startsWith("/" + a.dataset.tab)));
  try {
    if (h === "/" || h === "/biblioteka") await biblioteka();
    else if (h === "/nowa") await nowa();
    else if (h.startsWith("/rolka/")) await rolka(h.split("/")[2]);
    else if (h === "/style") await widokStyle();
    else if (h === "/broll") await widokBroll();
    else if (h === "/skrypty" || h.startsWith("/skrypty/") || h.startsWith("/skrypty?")) await widokSkrypty(h.startsWith("/skrypty?") ? h.slice(8) : h.split("/")[2]);
    else if (h === "/inspiracje" || h.startsWith("/inspiracje/")) await widokInspiracje(h.split("/")[2]);
    else if (h === "/marka") await widokMarka();
    else if (h === "/koszty") await widokKoszty();
    else if (h === "/system") await widokSystem();
    else app.innerHTML = `<h1>Nie ma takiej strony</h1>`;
  } catch (e) { app.innerHTML = `<h1>Coś poszło nie tak</h1><p class="blad">${esc(e.message)}</p>`; }
  odswiezLicznik();
}
window.addEventListener("hashchange", trasa);
async function odswiezLicznik() {
  try { const l = await api("/api/rolki"); const n = l.filter(r => r.stan === "czeka").length; const e = $("#licznik"); e.hidden = !n; e.textContent = n; } catch { }
}

// ------------------------------------------------------------ biblioteka
async function biblioteka() {
  const rolki = await api("/api/rolki");
  const f = { q: "", rodzaj: "", stan: "" };
  const czekaja = rolki.filter(r => r.stan === "czeka");
  app.innerHTML = `<h1>Biblioteka</h1>
  ${czekaja.map(r => `<div class="decyzja czeka-baner"><span class="kropka"></span><b>Czeka na Ciebie: ${esc(r.nr)} · ${esc(r.tytul)}</b><span class="maly-tekst">${esc(ETAPY.find(e => e[0] === r.etap)?.[1] || "")}, od ${esc((r.czeka_od || "").slice(11, 16))}</span><a class="btn" style="margin-left:auto" href="#/rolka/${r.id}">Otwórz</a></div>`).join("")}
  <div class="filtry"><input id="q" placeholder="Szukaj rolki: tytuł, styl" aria-label="Szukaj">
  <select id="fr" aria-label="Rodzaj"><option value="">Rodzaj: wszystkie</option>${Object.entries(RODZAJE).map(([k, v]) => `<option value="${k}">${v}</option>`).join("")}</select>
  <select id="fs" aria-label="Stan"><option value="">Stan: każdy</option>${Object.entries(STANY).map(([k, v]) => `<option value="${k}">${v[0]}</option>`).join("")}</select></div>
  <div style="font-size:13px;font-weight:700;margin-bottom:10px" id="ile"></div><div class="siatka" id="siatka"></div>`;
  const rysuj = () => {
    const lista = rolki.filter(r => (!f.q || (r.tytul + " " + r.styl).toLowerCase().includes(f.q.toLowerCase())) && (!f.rodzaj || rodzajK(r) === f.rodzaj) && (!f.stan || r.stan === f.stan));
    $("#ile").textContent = `${lista.length} ${lista.length === 1 ? "rolka" : "rolek"}`;
    $("#siatka").innerHTML = lista.length ? lista.map(r => {
      const [st, kl] = STANY[r.stan] || ["", ""];
      return `<a class="karta kafel" href="#/rolka/${r.id}"><div class="min">${r.miniatura ? `<img src="/pliki/${r.id}/${r.miniatura}" alt="">` : `<span>brak kadru</span>`}</div>
      <div class="tr"><div class="wiersz" style="justify-content:space-between"><span class="nr">${String(r.nr).padStart(2, "0")}</span><span class="status ${kl}" style="font-size:11px;padding:2px 9px">${st}</span></div>
      <b>${esc(r.tytul)}</b><small>${rodzajN(r)} · Styl: ${esc(r.styl)}</small></div></a>`;
    }).join("") : `<div class="karta pusto" style="grid-column:1/-1">Nie ma jeszcze rolek. <a href="#/nowa">Zrób pierwszą</a>.</div>`;
  };
  $("#q").oninput = e => { f.q = e.target.value; rysuj(); };
  $("#fr").onchange = e => { f.rodzaj = e.target.value; rysuj(); };
  $("#fs").onchange = e => { f.stan = e.target.value; rysuj(); };
  rysuj();
}

// ------------------------------------------------------------ nowa rolka
async function nowa() {
  const [st, fi, br] = await Promise.all([style(), firmy(), api("/api/broll").catch(() => ({ foldery: {} }))]);
  const F = { tytul: "", rodzaj: "kamera", format: "9:16", styl: "kinowy", kolor_akcent: "", oferta: { cena: "", metraz: "", pokoje: "", pietro: "", lokalizacja: "", cta: "Napisz OFERTA", atuty: ["", "", ""] },
    scenariusz: { tryb: "nagranie", sceny: [] }, firma: fi.claude?.dostepny || !(fi.gpt?.dostepny || fi.gemini?.dostepny) ? "claude" : (fi.gpt?.dostepny ? "gpt" : "gemini"), model: "", effort: "medium", tryb_pracy: "kontrolne", orbita: "bez", baner_cta: "bez", karty_zrodlo: "mieszkania", karty_kadr: "auto",
    pliki: { nagranie: null, ujecia: [], lektor: null, muzyka: null } };
  F.model = fi[F.firma].modele[0][0];
  const zs = JSON.parse(sessionStorage.getItem("sr_skrypt") || "null");
  if (zs) {  // rolka z generatora skryptów
    sessionStorage.removeItem("sr_skrypt");
    F.rodzaj = RODZAJE[zs.rodzaj] ? zs.rodzaj : "kamera"; F.tytul = zs.tytul || "";
    F.scenariusz = { tryb: "mam", sceny: zs.sceny || [] };
    const sl = /\b([A-ZĄĆĘŁŃÓŚŹŻ]{3,})\b/.exec(zs.cta || ""); if (sl) F.oferta.cta = "Napisz " + sl[1];
  }
  const pig = (nazwa, opcje, akt) => `<div class="pigulki">${opcje.map(([v, t]) => `<button type="button" data-p="${nazwa}" data-v="${esc(v)}" class="${v === akt ? "akt" : ""}">${esc(t)}</button>`).join("")}</div>`;
  const radio = (nazwa, v, t, o, akt) => `<button type="button" class="radio ${akt ? "akt" : ""}" data-p="${nazwa}" data-v="${v}"><i></i><span><b>${t}</b><small>${o}</small></span></button>`;
  const pole = (sc, l, v, flex = "1 1 160px", ph = "") => `<label class="pole" style="flex:${flex}">${l}<input data-f="${sc}" value="${esc(v)}" placeholder="${esc(ph)}"></label>`;
  const rysuj = () => {
    const pr = F.rodzaj === "prezentacja", sp = F.rodzaj === "spacer" || pr;
    const plik = p => p ? `<div class="plik"><div><b style="color:var(--zielony-ciemny)">✓ Dodane</b><div style="font-weight:700">${esc(p.name)}</div><div class="maly-tekst">${(p.size / 1e6).toFixed(1)} MB. Wgra się po kliknięciu „Załóż rolkę”.</div></div></div>` : "";
    const fm = fi[F.firma];
    app.innerHTML = `<a class="wstecz" href="#/">← Biblioteka</a>
    <h1>Nowa rolka</h1><p class="opis">Wybierz rodzaj, wpisz dane oferty i dorzuć nagranie. Resztę zrobi automat w tle i zatrzyma się na Twoją decyzję.</p>
    <div class="dwie"><div class="lewa">
    <section class="karta sek"><h2><span class="num">1</span>Co robimy?</h2>
      <div class="wiersz">${pole("tytul", "Tytuł (tylko dla Ciebie)", F.tytul, "1 1 100%", "np. Mokotów 3 pokoje albo Nie kupuj tego mieszkania")}</div>
      <div class="pole">Rodzaj rolki${pig("rodzaj", Object.entries(RODZAJE), F.rodzaj)}</div>
      <div class="pole">Format${pig("format", [["9:16", "9:16"]], F.format)}<span class="maly-tekst">4:5 i 16:9 dojdą później.</span></div></section>
    <section class="karta sek"><h2><span class="num">2</span>Oferta <span class="dop">(liczby tylko od Ciebie, puste pola pomijam)</span></h2>
      <div class="wiersz">${pole("oferta.cena", "Cena", F.oferta.cena, "1 1 160px", "849 000")}${pole("oferta.metraz", "Metraż", F.oferta.metraz, "1 1 120px", "62 m²")}${pole("oferta.pokoje", "Pokoje", F.oferta.pokoje, "1 1 90px", "3")}${pole("oferta.pietro", "Piętro", F.oferta.pietro, "1 1 90px", "4 / 6")}</div>
      <div class="wiersz">${pole("oferta.lokalizacja", "Lokalizacja (bez numeru mieszkania)", F.oferta.lokalizacja, "2 1 300px", "Mokotów, ul. Puławska")}${pole("oferta.cta", "CTA na końcu", F.oferta.cta, "1 1 200px")}</div>
      <div class="wiersz">${F.oferta.atuty.map((a, i) => pole("oferta.atuty." + i, `Atut ${i + 1}`, a, "1 1 160px", ["taras 12 m²", "metro 5 min", "po remoncie"][i])).join("")}</div></section>
    <section class="karta sek"><h2><span class="num">3</span>Styl montażu <span class="dop">${st.length} stylów · <a href="#/style">opisy</a></span></h2>
      <div class="style">${st.map(s => `<button type="button" class="styl ${s.id === F.styl ? "akt" : ""}" data-p="styl" data-v="${s.id}"><b>${esc(s.nazwa)}</b><span>${esc(s.opis)}</span><span class="etyk">${esc(s.stan)}</span></button>`).join("")}</div>
      <div class="wiersz" style="font-size:13px">Kolor akcentu <input type="color" data-f="kolor_akcent" value="${F.kolor_akcent || st.find(s => s.id === F.styl)?.akcent || "#C8A46A"}" aria-label="Kolor akcentu" style="width:44px;height:32px;border:1px solid var(--linia2);border-radius:8px;padding:2px"></div>
      ${sp ? "" : `<div class="pole">Pasek „Napisz SŁOWO w komentarzu”${pig("baner_cta", [["bez", "Bez paska"], ["krotko", "Krótko, 2 razy po 3 s"]], F.baner_cta)}</div>`}
      ${sp ? "" : `<div class="pole">Karty z klipami po hooku (z folderu B-roll)${pig("orbita", [["bez", "Nie w tej rolce"], ["tak", "Krążą wokół mnie"], ["rzedy2", "Nade mną 2×3"], ["rzedy3", "Nade mną 3×3"]], F.orbita)}
        ${F.orbita !== "bez" ? `<label class="pole" style="margin-top:6px">Skąd klipy<select data-f="karty_zrodlo">${Object.entries(br.foldery || {}).filter(([k]) => k !== "inne").map(([k, n]) => `<option value="${esc(k)}" ${k === F.karty_zrodlo ? "selected" : ""}>${esc(k.replace("/", " / "))} (${n})</option>`).join("") || `<option value="mieszkania">mieszkania (brak klipów)</option>`}</select></label>` : ""}
        ${F.orbita.startsWith("rzedy") ? `<div class="pole" style="margin-top:6px">Twój kadr, gdy karty są nad Tobą${pig("karty_kadr", [["auto", "SR decyduje"], ["pomniejsz", "Pomniejsz mnie na dół"], ["zsun", "Zsuń mnie w dół"], ["bez", "Nie ruszaj kadru"]], F.karty_kadr)}</div>` : ""}
        <span class="maly-tekst">Mocny efekt, co kilka rolek, nie w każdej. Krąg potrzebuje min. 4 stabilnych klipów, rzędy 6 albo 9. Podfolder (np. mieszkania / Kolejowa) bierze klipy tylko z jednej oferty.</span></div>`}</section>
    ${pr ? `<section class="karta sek"><h2><span class="num">4</span>Bez lektora</h2><p class="maly-tekst">Same ujęcia i muzyka. Cięcia wpadną równo w rytm muzyki, tempo wybierzesz na etapie cięcia. Ujęcia ułóż jak we wzorach: najładniejsze na start, salon i kuchnia, detale co 2–3 ujęcia, sypialnia, łazienka, na koniec balkon albo dron.</p></section>` : `<section class="karta sek"><h2><span class="num">4</span>${sp ? "Tekst lektora" : "Scenariusz"}</h2>
      <div class="wiersz">${sp ? radio("scen", "nagranie", "Napisze automat z oferty", "60–90 słów na 30 s. Dostaniesz go do akceptacji, potem nagrywasz telefonem.", F.scenariusz.tryb !== "mam") + radio("scen", "mam", "Mam swój tekst", "Wklejasz tekst, który przeczytasz.", F.scenariusz.tryb === "mam")
        : radio("scen", "nagranie", "Bez scenariusza", "Mówisz swobodnie. Automat wybierze ostatnie udane podejścia i wytnie pomyłki.", F.scenariusz.tryb !== "mam") + radio("scen", "mam", "Mam scenariusz", "Wklejasz, co mówisz. Pomaga wybrać dobre podejścia.", F.scenariusz.tryb === "mam")}</div>
      ${F.scenariusz.tryb === "mam" ? `<label class="pole">Tekst<textarea data-f="scen_tekst" rows="5">${esc(F.scenariusz.sceny.map(s => s.lektor).join("\n"))}</textarea></label>` : ""}</section>`}
    <section class="karta sek"><h2><span class="num">5</span>${pr ? "Ujęcia i muzyka" : sp ? "Ujęcia i lektor" : "Nagranie"} <span class="dop">(możesz dodać później)</span></h2>
      ${sp ? `<div class="upload" data-up="ujecie"><b>Przeciągnij tu ujęcia mieszkania albo kliknij i wybierz</b><div class="maly-tekst">Kolejność plików = kolejność w rolce. Nagrywaj w pionie, wolnym ruchem.</div></div>
        ${F.pliki.ujecia.map((p, i) => `<div class="wiersz maly-tekst"><b>${i + 1}.</b> ${esc(p.name)} (${(p.size / 1e6).toFixed(1)} MB) <button class="link" data-usun-uj="${i}">usuń</button></div>`).join("")}
        <div class="wiersz">${pr ? "" : `<div class="upload" data-up="lektor" style="flex:1">${F.pliki.lektor ? "✓ " + esc(F.pliki.lektor.name) : "<b>Plik lektora</b> (m4a, mp3, wav)"}</div>`}<div class="upload" data-up="muzyka" style="flex:1">${F.pliki.muzyka ? "✓ " + esc(F.pliki.muzyka.name) : pr ? "<b>Muzyka</b> (potrzebna do cięć w rytm)" : "<b>Muzyka</b> (opcjonalnie)"}</div></div>`
        : (F.pliki.nagranie ? plik(F.pliki.nagranie) + `<button class="link" data-up="nagranie">Zmień plik</button>` : `<div class="upload" data-up="nagranie"><b>Przeciągnij tu nagranie z telefonu albo kliknij i wybierz</b><div class="maly-tekst">Nagrywaj w pionie. Pomyliłeś się? Powtórz zdanie od początku, nieudane podejście wypadnie.</div></div>`)}
    </section>
    <section class="karta sek"><h2><span class="num">6</span>Kto robi rolkę <span class="dop">(poprawki słowami)</span></h2>
      <div class="pole">Firma<div class="wiersz">${Object.entries(fi).map(([k, v]) => `<button type="button" class="radio ${k === F.firma ? "akt" : ""}" data-p="firma" data-v="${k}" style="flex:1 1 150px"><span><b>${v.nazwa}</b><small>${v.firma}${v.dostepny ? "" : " · nie znaleziono programu " + v.cmd}</small></span></button>`).join("")}</div></div>
      <div class="wiersz" style="align-items:flex-end"><label class="pole" style="flex:1 1 200px">Model<select data-f="model">${fm.modele.map(([v, t, o]) => `<option value="${v}" ${v === F.model ? "selected" : ""}>${t} (${o})</option>`).join("")}</select></label>
      <div class="pole" style="flex:2 1 300px">Poziom wysiłku${pig("effort", ["low", "medium", "high", "xhigh"].map(x => [x, x]), F.effort)}</div></div>
      <p class="maly-tekst">Zużywa limit Twojego planu ${fm.nazwa === "GPT" ? "ChatGPT" : fm.nazwa}, nie płatne API. Cięcie i plan ekranów robi automat w Studiu, a model poprawia je według Twoich uwag.</p></section>
    <section class="karta sek"><h2><span class="num">7</span>Tryb pracy</h2><div class="wiersz">${radio("tryb_pracy", "kontrolne", "Z punktami kontrolnymi", "Staje po cięciu, planie ekranów i podglądzie, czeka na Twoją decyzję.", F.tryb_pracy === "kontrolne")}${radio("tryb_pracy", "yolo", "YOLO", "Sam akceptuje kolejne etapy. Dostajesz gotową rolkę do oceny.", F.tryb_pracy === "yolo")}</div></section>
    </div>
    <aside class="prawa"><div class="decyzja"><h2>Podsumowanie</h2><div class="liczby">
      <div><span>Rodzaj</span><b>${RODZAJE[F.rodzaj]}</b></div><div><span>Styl</span><b>${esc(st.find(s => s.id === F.styl)?.nazwa)}</b></div><div><span>Format</span><b>${F.format}</b></div>
      <div><span>Oferta</span><b>${esc([F.oferta.cena && F.oferta.cena + " zł", F.oferta.metraz, F.oferta.pokoje && F.oferta.pokoje + " pok."].filter(Boolean).join(" · ") || "brak")}</b></div>
      <div><span>${sp ? "Materiał" : "Nagranie"}</span><b>${sp ? `${F.pliki.ujecia.length} ujęć${F.pliki.lektor ? " + lektor" : ""}` : (F.pliki.nagranie ? esc(F.pliki.nagranie.name) : "wgrasz później")}</b></div>
      <div><span>Robi</span><b>${fm.nazwa} ${esc(fm.modele.find(x => x[0] === F.model)?.[1] || "")} · ${F.effort}</b></div><div><span>Tryb pracy</span><b>${F.tryb_pracy === "yolo" ? "YOLO" : "z punktami kontrolnymi"}</b></div></div>
      <p class="maly-tekst">Koszt: transkrypcja (Whisper) i render na tym komputerze, 0 zł.</p>
      <div class="ostrzezenie">${F.tryb_pracy === "yolo" ? "Automat przejdzie wszystkie etapy sam i pokaże Ci gotową rolkę." : "Praca stanie trzy razy i poczeka na Ciebie: cięcie, plan ekranów, podgląd."}</div>
      <button class="btn glowny" id="zaloz">Załóż rolkę${(sp ? F.pliki.ujecia.length : F.pliki.nagranie) ? " i tnij nagranie" : ""}</button><div id="postep"></div>
      <p class="maly-tekst">Postęp zobaczysz w Bibliotece, w „Czeka na Ciebie”.</p></div></aside></div>`;
  };
  rysuj();
  const wejscie = document.createElement("input"); wejscie.type = "file";
  let rolaUp = null;
  wejscie.onchange = () => { dodaj(rolaUp, [...wejscie.files]); wejscie.value = ""; };
  const dodaj = (rola, pliki) => {
    if (!pliki.length) return;
    if (rola === "ujecie") F.pliki.ujecia.push(...pliki); else F.pliki[rola] = pliki[0];
    rysuj();
  };
  app.onclick = async e => {
    const b = e.target.closest("[data-p],[data-up],[data-usun-uj],#zaloz"); if (!b) return;
    if (b.dataset.p) {
      const p = b.dataset.p, v = b.dataset.v;
      if (p === "scen") F.scenariusz.tryb = v; else F[p] = v;
      if (p === "firma") F.model = fi[v].modele[0][0];
      if (p === "styl") F.kolor_akcent = "";
      if (p === "rodzaj" && v === "prezentacja") F.styl = "prezentacja";
      else if (p === "rodzaj" && F.styl === "prezentacja") F.styl = v === "spacer" ? "nowoczesny" : "kinowy";
      if (p === "styl" && v === "prezentacja") F.rodzaj = "prezentacja";
      else if (p === "styl" && F.rodzaj === "prezentacja") F.rodzaj = "spacer";
      return rysuj();
    }
    if (b.dataset.up) { rolaUp = b.dataset.up; wejscie.multiple = rolaUp === "ujecie"; wejscie.accept = ["lektor", "muzyka"].includes(rolaUp) ? "audio/*,video/*" : "video/*"; return wejscie.click(); }
    if (b.dataset.usunUj) { F.pliki.ujecia.splice(+b.dataset.usunUj, 1); return rysuj(); }
    if (b.id === "zaloz") zaloz(b);
  };
  app.oninput = e => {
    const k = e.target.dataset.f; if (!k) return;
    if (k.startsWith("oferta.atuty.")) F.oferta.atuty[+k.split(".")[2]] = e.target.value;
    else if (k.startsWith("oferta.")) F.oferta[k.slice(7)] = e.target.value;
    else if (k === "scen_tekst") F.scenariusz.sceny = e.target.value.split("\n").filter(Boolean).map((l, i) => ({ nazwa: `Scena ${i + 1}`, lektor: l, ekran: "" }));
    else F[k] = e.target.value;
  };
  app.onchange = e => { if (e.target.dataset.f === "model" || e.target.dataset.f === "kolor_akcent") rysuj(); };
  app.ondragover = e => { const u = e.target.closest("[data-up]"); if (u) { e.preventDefault(); u.classList.add("nad"); } };
  app.ondragleave = e => e.target.closest("[data-up]")?.classList.remove("nad");
  app.ondrop = e => { const u = e.target.closest("[data-up]"); if (!u) return; e.preventDefault(); dodaj(u.dataset.up, [...e.dataTransfer.files]); };

  async function zaloz(b) {
    b.disabled = true;
    try {
      const o = { ...F.oferta, atuty: F.oferta.atuty.filter(Boolean) };
      const m = await api("/api/rolki", { method: "POST", body: { ...F, rodzaj: F.rodzaj === "prezentacja" ? "spacer" : F.rodzaj, tytul: F.tytul || o.lokalizacja || "Nowa rolka", oferta: o, pliki: undefined } });
      const kol = [];
      if (F.pliki.nagranie) kol.push(["nagranie", F.pliki.nagranie]);
      F.pliki.ujecia.forEach(p => kol.push(["ujecie", p]));
      if (F.pliki.lektor) kol.push(["lektor", F.pliki.lektor]);
      if (F.pliki.muzyka) kol.push(["muzyka", F.pliki.muzyka]);
      for (const [rola, p] of kol) await wgraj(m.id, rola, p, $("#postep"));
      if (kol.length && (F.pliki.nagranie || F.pliki.ujecia.length)) await akcja(m.id, { akcja: "start" });
      location.hash = `#/rolka/${m.id}`;
    } catch (e) { b.disabled = false; toast(e.message); }
  }
}

function wgraj(id, rola, plik, el) {
  return new Promise((ok, zle) => {
    const x = new XMLHttpRequest();
    x.open("PUT", `/api/rolki/${id}/plik?rola=${rola}&nazwa=${encodeURIComponent(plik.name)}`);
    x.upload.onprogress = e => { if (el) el.innerHTML = `<div class="maly-tekst">Wgrywam ${esc(plik.name)}: ${Math.round(100 * e.loaded / e.total)}%</div><div class="pasek-postepu"><i style="width:${100 * e.loaded / e.total}%"></i></div>`; };
    x.onload = () => x.status < 300 ? ok(JSON.parse(x.responseText)) : zle(new Error("Nie udało się wgrać " + plik.name));
    x.onerror = () => zle(new Error("Nie udało się wgrać " + plik.name));
    x.send(plik);
  });
}

// ------------------------------------------------------------ ekran rolki
let R = null, widokEtapu = null;
async function rolka(id, zachowaj) {
  R = await api(`/api/rolki/${id}`);
  if (!zachowaj) widokEtapu = null;
  rysujRolke();
  timer = setInterval(async () => {
    const n = await api(`/api/rolki/${id}`).catch(() => null);
    if (!n) return;
    const zmiana = n.stan !== R.stan || JSON.stringify(n.etapy) !== JSON.stringify(R.etapy) || n.pracuje !== R.pracuje
      || (n.okladka || {}).stan !== (R.okladka || {}).stan;
    if (zmiana) { R = n; widokEtapu = null; rysujRolke(); }
    else if (n.pracuje || n.stan === "pracuje") odswiezLog();
  }, 2000);
}

// Szacowany koniec etapu („do ok. 22:40”), z czasu startu i szacunku liczonego przez serwer.
function koniecEtapu(s) {
  if (!s || !s.start || !s.szacunek) return "";
  const k = new Date((s.start + s.szacunek) * 1000), zostalo = (s.start + s.szacunek) - Date.now() / 1000;
  if (zostalo < -60) return ", trwa dłużej niż zwykle";
  return `, do ok. ${String(k.getHours()).padStart(2, "0")}:${String(k.getMinutes()).padStart(2, "0")}`;
}
function minuty(sek) { return sek ? `ok. ${Math.max(1, Math.round(sek / 60))} min` : ""; }

function opisEtapu(e, s) {
  if (s.stan === "zaakceptowane") return e === "render" ? "gotowy, 0 zł" : "zaakceptowane";
  if (s.stan === "do_decyzji") return "teraz, Twoja decyzja";
  if (s.stan === "pracuje") return "teraz, automat" + koniecEtapu(s);
  if (s.stan === "blad") return "błąd";
  return { nagranie: "wgraj plik", ciecie: "automat, potem Ty", plan: "automat, potem Ty", podglad: "na żywo, Ty", render: "na tym komputerze, 0 zł", gotowy: "Twoja ocena" }[e];
}

function rysujRolke() {
  zatrzymajPodglad();
  const m = R, et = widokEtapu || m.etap;
  const [st, kl] = STANY[m.stan] || ["", ""];
  const tags = [rodzajN(m), "Styl: " + m.styl, m.format, m.dane.os ? "ok. " + Math.round(m.dane.os.czas) + " s" : null, (FIRMY_NAZWA[m.firma] || "Claude")].filter(Boolean);
  app.innerHTML = `<a class="wstecz" href="#/">← Biblioteka</a>
  <div class="wiersz"><h1>${String(m.nr).padStart(2, "0")} · ${esc(m.tytul)}</h1><span class="status ${kl}">${st}</span>${m.czeka_od ? `<span class="maly-tekst">czeka od ${m.czeka_od.slice(11, 16)}</span>` : ""}</div>
  <div class="wiersz" style="margin-top:12px">${tags.map(t => `<span class="chip">${esc(t)}</span>`).join("")}</div>
  <div class="karta etapy">${ETAPY.map(([e, n]) => { const s = m.etapy[e]; const k = s.stan === "zaakceptowane" ? "ok" : s.stan === "blad" ? "err" : ["do_decyzji", "pracuje"].includes(s.stan) ? "teraz" : "";
    const moge = s.stan === "zaakceptowane" || s.stan === "do_decyzji";
    return `<div class="${k}"><i></i>${moge ? `<a href="#" data-widok="${e}" style="font-weight:700;font-size:14px;${e === et ? "" : "text-decoration:none"}">${n}</a>` : `<b>${n}</b>`}<small>${opisEtapu(e, s)}</small></div>`; }).join("")}</div>
  <div class="dwie"><div class="lewa" id="lewa"></div><aside class="prawa" id="prawa"></aside></div>`;
  $$("[data-widok]").forEach(a => a.onclick = e => { e.preventDefault(); widokEtapu = a.dataset.widok; rysujRolke(); });
  rysujPrawa();
  rysujLewa(et);
}
const FIRMY_NAZWA = { claude: "Claude", gpt: "GPT", gemini: "Gemini" };

function rysujPrawa() {
  const m = R, p = $("#prawa"), e = m.etap, s = m.etapy[e];
  if (m.pracuje || s.stan === "pracuje") {
    p.innerHTML = `<div class="decyzja"><div class="wiersz"><div class="krecik"></div><h2>Automat pracuje</h2></div>
      <p class="maly-tekst">${{ nagranie: "Robię lekką kopię do podglądu (i poprawiam kolory HDR).", ciecie: "Transkrypcja i cięcie pomyłek i pauz.", plan: "Układam plan ekranów.", podglad: "Liczę oś czasu podglądu.", render: "Render rolki. Trwa kilka minut (u Ciebie ok. 10 min na minutę rolki).", gotowy: "" }[e] || ""} ${s.szacunek ? ` <b>Szacunek: ${minuty(s.szacunek)}${koniecEtapu(s).replace(", ", ", koniec ")}.</b>` : ""} Możesz zamknąć tę kartę: praca idzie dalej i zatrzyma się w punkcie kontrolnym.</p>
      <div class="log" id="log">Zaczynam…</div></div><button class="link" style="align-self:center" id="anuluj">Anuluj rolkę</button>`;
    odswiezLog();
  } else if (s.stan === "blad") {
    p.innerHTML = `<div class="decyzja"><h2>Coś poszło nie tak</h2><div class="blad">${esc(s.blad || "Nieznany błąd")}</div>
      <button class="btn glowny" data-a="ponow">Spróbuj ponownie</button><div class="log" id="log"></div></div>`;
    odswiezLog();
  } else if (m.stan === "szkic" || (e === "nagranie" && s.stan === "czeka")) {
    const ma = m.rodzaj === "spacer" ? m.pliki.ujecia.length : m.pliki.nagranie;
    p.innerHTML = `<div class="decyzja"><h2>Zaczynamy?</h2><p class="maly-tekst">${ma ? "Materiał jest. Automat zrobi kopię do podglądu, transkrypcję i propozycję cięcia." : "Najpierw wgraj materiał po lewej."}</p>
      <button class="btn glowny" data-a="start" ${ma ? "" : "disabled"}>Tnij nagranie</button></div>`;
  } else if (s.stan === "do_decyzji") {
    p.innerHTML = kartaDecyzji(e);
  } else if (m.stan === "gotowe") {
    p.innerHTML = `<div class="decyzja"><h2>Rolka zaakceptowana</h2><p class="maly-tekst">Ta rolka jest zamknięta. Jeśli chcesz coś poprawić, wróć do planu ekranów albo poproś o poprawki.</p>
      <a class="btn" href="/pliki/${m.id}/wynik/rolka.mp4" download>Pobierz rolkę</a><button class="btn" data-a="wroc" data-etap="plan">Wróć do planu ekranów</button></div>`;
  } else p.innerHTML = "";
  p.onclick = obslugaAkcji;
}

function kartaDecyzji(e) {
  const m = R, d = m.dane, s = m.etapy[e];
  let liczby = [], przycisk = "Akceptuję", po = "";
  if (e === "ciecie") {
    const t = s.statystyki || {};
    liczby = m.rodzaj === "spacer" ? [["Ujęcia", t.ujec], ["Długość", czas(t.po)], m.styl === "prezentacja" ? ["Rytm muzyki", m.rytm ? `${Math.round(m.rytm.bpm)} BPM` : "brak muzyki"] : ["Lektor", t.lektor ? czas(t.lektor) : "brak"]]
      : [["Nagranie", czas(t.przed)], ["Po cięciu", czas(t.po)], ["Wycięte pomyłki i duble", t.pomylki], ["Wypełniacze („yyy”)", t.wypelniacze], ["Cięcia w ciszy", t.pauzy]];
    przycisk = "Akceptuję cięcie"; po = "Po akceptacji automat ułoży sceny i plan ekranów. Zatrzyma się przy planie.";
  } else if (e === "plan") {
    const pl = d.plan || { sceny: [] };
    liczby = [["Sceny", pl.sceny.length], ["Plansze", pl.sceny.reduce((a, x) => a + (x.elementy || []).length, 0) + (pl.globalne || []).length], ["Długość rolki", d.os ? czas(d.os.czas) : "–"]];
    przycisk = "Akceptuję plan ekranów"; po = "Po akceptacji zobaczysz podgląd całości. Render pójdzie dopiero po Twoim „ok”.";
  } else if (e === "podglad") {
    const szybki = m.render_tryb === "szybki" && !["lekko", "mocno"].includes(obrazRolki(m).tlo);
    const min = d.os ? Math.max(1, Math.round(d.os.czas * (m.sek_renderu_na_sek || 25) * (szybki ? 0.5 : 1) / 60)) : null;
    liczby = [["Długość", d.os ? czas(d.os.czas) : "–"], ["Render", "na tym komputerze, 0 zł"], ["Potrwa (szacunek)", min ? `ok. ${min} min` : "–"]];
    przycisk = "Akceptuję podgląd, renderuj rolkę"; po = "Render idzie w tle. Możesz zamknąć kartę, a nawet przeglądarkę. Nie usypiaj tylko komputera.";
  } else if (e === "gotowy") {
    const k = s.kontrola || [];
    liczby = [["Kontrola techniczna", k.every(x => x.ok) ? "wszystko w porządku" : "są uwagi"]];
    przycisk = "Akceptuję, gotowe"; po = "Uwagi zapisuj jako: sekunda + co zmienić + dlaczego. Zaznacz „lekcja”, żeby poprawka działała w kolejnych rolkach.";
  }
  const ai = m.ai || {}, firma = m.firma || "claude";
  return `<div class="decyzja"><h2>Twoja decyzja: ${ETAPY.find(x => x[0] === e)[1].toLowerCase()}</h2>
    <div class="liczby">${liczby.map(([a, b]) => `<div><span>${a}</span><b>${esc(b ?? "–")}</b></div>`).join("")}</div>
    ${s.blad_poprawki ? `<div class="blad">Poprawka się nie udała: ${esc(s.blad_poprawki)}</div>` : ""}
    ${e === "podglad" ? `<div class="pigulki" title="Szybki render wycina tło tylko pod planszami za Tobą (np. tytułem na start), a napisy na dole są na wierzchu.">${[["pelny", "Pełny (tekst za Tobą)"], ["szybki", "Szybki, bez wycinania"]].map(([k, n]) => `<button type="button" data-tryb="${k}" class="${(m.render_tryb || "pelny") === k ? "akt" : ""}">${n}</button>`).join("")}</div>` : ""}
    ${e === "podglad" ? panelObrazu(m) : ""}
    <button class="btn ${e === "gotowy" ? "zielony" : "glowny"}" data-a="akceptuj">${przycisk}</button>
    ${e === "gotowy" && d.kontrola ? `<a class="btn" href="/pliki/${m.id}/${d.kontrola}" target="_blank">Przejrzyj klatka po klatce</a>` : ""}
    <details ${s.blad_poprawki ? "open" : ""}><summary class="btn" style="list-style:none">Poproś o poprawki</summary>
      <div style="display:flex;flex-direction:column;gap:8px;margin-top:10px">
      <label class="pole">Co zmienić?<textarea id="uwaga" rows="4" placeholder="${e === "ciecie" ? "np. zostaw pierwsze zdanie, wytnij fragment o biurze" : "np. 0:14 napis za mały, bo ginie na jasnej ścianie"}"></textarea></label>
      <div class="pigulki">${Object.keys(FIRMY_NAZWA).map(f => `<button type="button" data-firma="${f}" class="${f === firma ? "akt" : ""}" ${ai[f] ? "" : "disabled title='nie znaleziono programu'"}>${FIRMY_NAZWA[f]}</button>`).join("")}</div>
      ${e !== "ciecie" ? `<label class="maly-tekst"><input type="checkbox" id="lekcja" ${e === "gotowy" ? "checked" : ""}> zapisz jako lekcję na przyszłość</label>` : ""}
      <button class="btn maly" data-a="poprawki">Wyślij do ${FIRMY_NAZWA[firma]}</button>
      ${Object.values(ai).some(Boolean) ? "" : `<p class="maly-tekst">Nie znalazłem Claude Code, Codex ani Gemini CLI na tym komputerze. Zmień rzeczy ręcznie po lewej stronie.</p>`}</div></details>
    <p class="maly-tekst">${po}</p></div>
    ${e === "gotowy" ? `<div class="karta kontrola" style="padding:16px 18px"><b>Kontrola techniczna</b>${(s.kontrola || []).map(k => `<div><span>${esc(k.co)}</span><span class="${k.ok ? "ok" : "nie"}">${k.ok ? "✓" : "!"} ${esc(k.wynik)}</span></div>`).join("")}</div>` : ""}
    <button class="link" style="align-self:center" id="anuluj">Anuluj rolkę</button>`;
}

// Wygląd obrazu wybierany przy każdej rolce. Domyślnie ostro i kontrastowo, tło bez zmian.
const OBRAZ_DOMYSLNY = { kontrast: "mocny", ostrosc: "ostrzej", tlo: "bez" };
const obrazRolki = m => ({ ...OBRAZ_DOMYSLNY, ...(m.styl === "prezentacja" ? { kontrast: "mocny", ostrosc: "zwykla", poziomy: "auto" } : {}), ...(m.obraz || {}) });
function panelObrazu(m) {
  const o = obrazRolki(m);
  const rzad = (klucz, nazwa, opcje) => `<div class="maly-tekst" style="font-weight:700;margin-top:4px">${nazwa}</div><div class="pigulki">${opcje.map(([v, t]) =>
    `<button type="button" data-obraz="${klucz}" data-v="${v}" class="${o[klucz] === v ? "akt" : ""}">${t}</button>`).join("")}</div>`;
  return `<div title="Kontrast i ostrość prawie nie wydłużają renderu. Rozmyte tło wycina Cię z każdej klatki, więc render trwa jak pełny.">
    <b style="font-size:14px">Wygląd obrazu</b>
    ${rzad("kontrast", "Kontrast", [["naturalny", "Naturalny"], ["mocny", "Mocny"]])}
    ${rzad("ostrosc", "Ostrość", [["zwykla", "Zwykła"], ["ostrzej", "Ostrzej"], ["mocno", "Mocno"]])}
    ${m.styl === "prezentacja" ? rzad("poziomy", "Czerń i biel", [["auto", "Wyrównaj każde ujęcie"], ["bez", "Jak w nagraniu"]]) : ""}
    ${m.rodzaj === "spacer" ? "" : rzad("tlo", "Tło za Tobą", [["bez", "Bez zmian"], ["lekko", "Lekko rozmyte"], ["mocno", "Mocno rozmyte"]])}
    ${o.tlo !== "bez" && m.rodzaj !== "spacer" ? `<p class="maly-tekst">Rozmycie zobaczysz dopiero w gotowej rolce. Render potrwa dłużej.</p>` : ""}</div>`;
}
function filtrPodgladu(m) {  // przybliżenie kontrastu w podglądzie na żywo (wyostrzenie i rozmycie robi dopiero render)
  return obrazRolki(m).kontrast === "mocny" ? "contrast(1.1) saturate(1.08)" : "";
}

async function obslugaAkcji(ev) {
  const b = ev.target.closest("[data-a],#anuluj,[data-firma],[data-tryb],[data-obraz]"); if (!b) return;
  const id = R.id;
  try {
    if (b.dataset.obraz) {
      const o = { ...obrazRolki(R), [b.dataset.obraz]: b.dataset.v };
      await akcja(id, { akcja: "zapisz_ustawienia", dane: { obraz: o } }); R.obraz = o;
      document.querySelectorAll("#ek video").forEach(v => { v.style.filter = filtrPodgladu(R); });
      return rysujPrawa();
    }
    if (b.dataset.tryb) { await akcja(id, { akcja: "zapisz_ustawienia", dane: { render_tryb: b.dataset.tryb } }); R.render_tryb = b.dataset.tryb; return rysujPrawa(); }
    if (b.dataset.firma) { await akcja(id, { akcja: "zapisz_ustawienia", dane: { firma: b.dataset.firma, model: "" } }); R.firma = b.dataset.firma; rysujPrawa(); $("details").open = true; return; }
    if (b.id === "anuluj") { if (!confirm("Anulować rolkę? Pliki zostają na dysku.")) return; R = await akcja(id, { akcja: "anuluj" }); return rysujRolke(); }
    const a = b.dataset.a; b.disabled = true;
    if (a === "akceptuj") R = await akcja(id, { akcja: "akceptuj", etap: R.etap });
    else if (a === "poprawki") {
      const u = $("#uwaga").value.trim(); if (!u) { b.disabled = false; return toast("Wpisz, co zmienić."); }
      R = await akcja(id, { akcja: "poprawki", etap: R.etap, uwaga: u, do_lekcji: $("#lekcja")?.checked });
      toast("Wysłane. Poprawka zajmie chwilę.");
    } else if (a === "ponow") R = await akcja(id, { akcja: "ponow" });
    else if (a === "start") R = await akcja(id, { akcja: "start" });
    else if (a === "wroc") R = await akcja(id, { akcja: "wroc", etap: b.dataset.etap });
    R = await api(`/api/rolki/${id}`); widokEtapu = null; rysujRolke();
  } catch (e) { b.disabled = false; toast(e.message); }
}

async function odswiezLog() {
  const l = $("#log"); if (!l || !R) return;
  const d = await api(`/api/rolki/${R.id}/log`).catch(() => null);
  if (d) { l.textContent = d.linie.slice(-14).join("\n") || "Zaczynam…"; l.scrollTop = l.scrollHeight; }
}

function rysujLewa(e) {
  const m = R, l = $("#lewa");
  if (m.etapy.nagranie.stan !== "zaakceptowane" && !m.pracuje) return panelNagrania(l);
  if (e === "nagranie") return panelNagrania(l, true);
  if (e === "ciecie") return m.rodzaj === "spacer" ? panelCieciaSpaceru(l) : panelCiecia(l);
  if (e === "plan") return panelPlanu(l);
  if (e === "podglad") return panelPodgladu(l);
  if (e === "render") return l.innerHTML = `<div class="karta panel"><b>Render</b><p class="maly-tekst">Render idzie w tle. Log po prawej.</p></div>`;
  if (e === "gotowy") return panelGotowy(l);
}

// ---------- nagranie
function panelNagrania(l, tylkoPodglad) {
  const m = R, sp = m.rodzaj === "spacer";
  const lista = sp ? m.pliki.ujecia.map((u, i) => `<div class="wiersz"><b>${i + 1}.</b><span>${esc(u.plik)}</span><span class="maly-tekst">${czas(u.info?.czas)}</span>${tylkoPodglad ? "" : `<button class="link" data-usun="${esc(u.plik)}">usuń</button>`}</div>`).join("")
    : (m.pliki.nagranie ? `<div class="plik">${m.etapy.nagranie.stan === "zaakceptowane" ? `<img src="/pliki/${m.id}/zrodlo/podglad.jpg" alt="">` : ""}<div><b style="color:var(--zielony-ciemny)">✓ Nagranie dodane</b><div style="font-weight:700">${esc(m.pliki.nagranie)}</div><div class="maly-tekst">${czas(m.pliki.info?.czas)} · ${m.pliki.info?.szer}×${m.pliki.info?.wys} · ${((m.pliki.info?.rozmiar || 0) / 1e6).toFixed(0)} MB${m.pliki.info?.hdr ? " · HDR (poprawię kolory)" : ""}</div></div></div>` : "");
  l.innerHTML = `<div class="karta panel"><b>${sp ? "Ujęcia i lektor" : "Nagranie"}</b>${lista}
    ${tylkoPodglad ? "" : `<div class="upload" data-up="${sp ? "ujecie" : "nagranie"}"><b>${sp ? "Dodaj ujęcia mieszkania" : (m.pliki.nagranie ? "Podmień nagranie" : "Przeciągnij tu nagranie albo kliknij")}</b><div class="maly-tekst">Plik zostaje na tym komputerze.</div></div>
    ${sp ? `<div class="upload" data-up="lektor">${m.pliki.lektor ? "✓ Lektor: " + esc(m.pliki.lektor) + " (kliknij, żeby podmienić)" : "<b>Plik lektora</b> (możesz dodać po akceptacji tekstu)"}</div>` : ""}<div id="postep"></div>`}</div>`;
  if (tylkoPodglad) return;
  const w = document.createElement("input"); w.type = "file"; let rola;
  const wyslij = async pliki => { for (const p of pliki) await wgraj(m.id, rola, p, $("#postep")); R = await api(`/api/rolki/${m.id}`); rysujRolke(); };
  w.onchange = () => wyslij([...w.files]);
  l.onclick = async e => {
    const u = e.target.closest("[data-up]"); if (u) { rola = u.dataset.up; w.multiple = rola === "ujecie"; w.click(); }
    const d = e.target.closest("[data-usun]"); if (d) { R = await akcja(m.id, { akcja: "usun_ujecie", plik: d.dataset.usun }); rysujRolke(); }
  };
  l.ondragover = e => { if (e.target.closest("[data-up]")) e.preventDefault(); };
  l.ondrop = e => { const u = e.target.closest("[data-up]"); if (!u) return; e.preventDefault(); rola = u.dataset.up; wyslij([...e.dataTransfer.files]); };
}

// ---------- cięcie (Ty w kadrze)
function panelCiecia(l) {
  const m = R, d = m.dane, slowa = d.slowa || [], uj = d.ujecia || [];
  const auto = new Set(d.ciecie?.auto || []);
  let usun = new Set(d.ciecie?.usun || []);
  const powody = d.ciecie?.powody || {};
  const dl = m.pliki.info?.czas || (slowa.at(-1)?.do ?? 1);
  let tryb = "po";
  l.innerHTML = `<div class="karta panel"><div class="panel-nag"><b style="font-size:16px">Cięcie: ${czas(m.etapy.ciecie.statystyki?.przed)} → ${czas(m.etapy.ciecie.statystyki?.po)}</b><span class="maly-tekst">Kliknij słowo, żeby je wyciąć albo przywrócić. Szare = wycięte.</span></div>
  <div class="wiersz" style="align-items:flex-start">
    <div><div class="ekran" id="ek"><video id="v" src="/pliki/${m.id}/zrodlo/podglad.mp4" preload="auto" playsinline></video></div>
    <div class="sterowanie" style="margin-top:8px"><button class="btn maly" id="graj">▶ Graj</button><span id="tc">0:00,0</span>
      <div class="pigulki" style="margin-left:auto"><button data-tryb="po" class="akt">Po cięciu</button><button data-tryb="calosc">Całe</button></div></div></div>
    <div style="flex:1 1 280px;min-width:0;display:flex;flex-direction:column;gap:8px"><b style="font-size:13px">Transkrypcja</b>
      <div class="slowa" id="slowa">${slowa.map((w, i) => `<span data-i="${i}" title="${czas(w.od)}${powody[i] ? " · " + esc(powody[i]) : ""}">${esc(w.slowo)}</span>`).join(" ")}</div>
      <div class="wiersz"><button class="btn glowny maly" id="zapisz" hidden>Zapisz zmiany cięcia</button><span class="maly-tekst" id="zm"></span></div></div></div>
  <div class="legenda"><b style="color:var(--tusz)">Oś nagrania</b><span>□ zostaje</span><span style="background:#DDD6C8;padding:0 6px">wycięte przez automat</span><span style="background:#F4C9AE;padding:0 6px">wycięte przez Ciebie</span><span style="margin-left:auto">spacja: graj · klik w oś: przewiń</span></div>
  <div class="os" id="os"></div><div class="wiersz mono" style="justify-content:space-between">${[0, .2, .4, .6, .8, 1].map(x => `<span>${czas(dl * x).split(",")[0]}</span>`).join("")}</div></div>`;
  const v = $("#v"), os = $("#os");
  const rysujOs = () => {
    let h = "", k = 0;
    const zak = uj.map(u => [u.od, u.do]);
    for (const [a, b] of zak) { if (a > k) h += `<div class="wyc" style="left:${100 * k / dl}%;width:${100 * (a - k) / dl}%"></div>`; k = b; }
    if (k < dl) h += `<div class="wyc" style="left:${100 * k / dl}%;width:${100 * (dl - k) / dl}%"></div>`;
    for (const i of usun) if (!auto.has(i) && slowa[i]) h += `<div class="ty" style="left:${100 * slowa[i].od / dl}%;width:${Math.max(0.3, 100 * (slowa[i].do - slowa[i].od) / dl)}%"></div>`;
    h += `<div class="glowica" id="gl" style="left:0"></div>`;
    os.innerHTML = h;
    $$("#slowa span").forEach(s => { const i = +s.dataset.i; s.classList.toggle("wyc", usun.has(i)); s.classList.toggle("ty", usun.has(i) && !auto.has(i)); });
  };
  rysujOs();
  const zmienione = () => { const z = JSON.stringify([...usun].sort()) !== JSON.stringify([...(d.ciecie?.usun || [])].sort()); $("#zapisz").hidden = !z; $("#zm").textContent = z ? "Zmiany nie są jeszcze zapisane." : ""; };
  $("#slowa").onclick = e => { const s = e.target.closest("[data-i]"); if (!s) return; const i = +s.dataset.i; usun.has(i) ? usun.delete(i) : usun.add(i); rysujOs(); zmienione(); };
  $("#slowa").ondblclick = e => { const s = e.target.closest("[data-i]"); if (s) { v.currentTime = slowa[+s.dataset.i].od; } };
  $("#zapisz").onclick = async e => { e.target.disabled = true; e.target.textContent = "Przeliczam cięcie…"; try { R = await akcja(m.id, { akcja: "zapisz_ciecie", usun: [...usun] }); rysujRolke(); } catch (x) { toast(x.message); e.target.disabled = false; } };
  $$("[data-tryb]").forEach(b => b.onclick = () => { tryb = b.dataset.tryb; $$("[data-tryb]").forEach(x => x.classList.toggle("akt", x === b)); });
  $("#graj").onclick = () => v.paused ? v.play() : v.pause();
  v.onplay = () => $("#graj").textContent = "❚❚ Pauza"; v.onpause = () => $("#graj").textContent = "▶ Graj";
  os.onclick = e => { const r = os.getBoundingClientRect(); v.currentTime = dl * (e.clientX - r.left) / r.width; };
  const petla = () => {
    if (!document.body.contains(v)) return;
    const t = v.currentTime;
    if (tryb === "po" && uj.length) {
      const k = uj.findIndex(u => t >= u.od - 0.02 && t < u.do);
      if (k < 0) { const n = uj.find(u => u.od > t); if (n) v.currentTime = n.od; else if (!v.paused) { v.pause(); v.currentTime = uj[0].od; } }
      const u = uj[Math.max(0, k)]; v.style.transform = `scale(${u?.zoom || 1})`;
      let rt = 0; for (const x of uj) { if (t >= x.do) rt += x.do - x.od; else if (t >= x.od) { rt += t - x.od; break; } }
      $("#tc").textContent = `${czas(rt)} / ${czas(m.etapy.ciecie.statystyki?.po)}`;
    } else { v.style.transform = ""; $("#tc").textContent = `${czas(t)} / ${czas(dl)}`; }
    const g = $("#gl"); if (g) g.style.left = `${100 * t / dl}%`;
    const ak = slowa.findIndex(w => t >= w.od && t < w.do);
    $$("#slowa span.teraz").forEach(s => s.classList.remove("teraz")); if (ak >= 0) $(`#slowa span[data-i="${ak}"]`)?.classList.add("teraz");
    PODGLAD.raf = requestAnimationFrame(petla);
  };
  petla();
  PODGLAD.klawisz = e => { if (e.code === "Space" && !["TEXTAREA", "INPUT"].includes(document.activeElement.tagName)) { e.preventDefault(); v.paused ? v.play() : v.pause(); } };
  document.addEventListener("keydown", PODGLAD.klawisz);
}

// ---------- cięcie (spacer)
function panelCieciaSpaceru(l) {
  delete l.dataset.liczy;  // blokada przycisków dotyczy tylko jednego przeliczenia
  const m = R, d = m.dane;
  let uj = JSON.parse(JSON.stringify(d.ujecia || []));
  const PRZ = ["ciecie", "przenikanie", "karta", "karta_prawo", "whip", "kurtyna", "zoom", "kolo"];
  // Selekcja (Prezentacja): co SR wybrał i co odrzucił, z powodem. Przywróć / wyrzuć jednym kliknięciem.
  const selekcjaHTML = () => {
    const S = d.selekcja; if (!S) return "";
    const kafel = (k, wybrane) => `<div style="display:flex;flex-direction:column;gap:4px;width:92px">
      <video src="/pliki/${m.id}/zrodlo/${esc((m.pliki.ujecia[k.nr - 1] || {}).podglad || "")}#t=${(k.od + k.do) / 2}" muted preload="metadata" style="width:92px;height:163px;object-fit:cover;border-radius:6px;background:#2E2C28;${wybrane ? "" : "opacity:.55"}"></video>
      <span class="maly-tekst"><b>${k.nr}.</b> ${esc(k.nazwa || k.opis || "")}${k.ocena_tech != null ? ` · ${k.ocena_tech}/100` : ""}</span>
      ${wybrane ? "" : `<span class="maly-tekst" style="color:#B3261E">${esc(k.powod || "")}</span>`}
      <button class="btn maly" data-sel="${k.nr}" data-co="${wybrane ? "wyrzuc" : "przywroc"}">${wybrane ? "Wyrzuć" : "Przywróć"}</button></div>`;
    return `<div class="karta panel"><b style="font-size:16px">Selekcja ujęć</b><p class="maly-tekst">SR ocenił każdy klip (stabilność, ostrość, światło), wybrał z niego najlepszy fragment i opisał kadr. Ujęcia z jednego pomieszczenia stoją obok siebie.</p>
      <div class="wiersz" style="gap:10px;flex-wrap:wrap;align-items:flex-start">${S.wybrane.map(k => kafel(k, true)).join("")}</div>
      ${S.odrzucone.length ? `<b style="margin-top:10px">Odrzucone (${S.odrzucone.length})</b><div class="wiersz" style="gap:10px;flex-wrap:wrap;align-items:flex-start">${S.odrzucone.map(k => kafel(k, false)).join("")}</div>` : ""}</div>`;
  };
  // Podgląd cięcia: ujęcia po kolei (lekkie kopie) z muzyką albo lektorem, bez renderu
  const podgladCieciaHTML = () => `<div class="karta panel"><div class="panel-nag"><b style="font-size:16px">Podgląd cięcia</b><span class="maly-tekst">Ujęcia po kolei z ${m.styl === "prezentacja" ? "muzyką (cięcia w takt)" : "lektorem i muzyką"}. Bez napisów i przejść, to zobaczysz w podglądzie po planie.</span></div>
    <div class="wiersz" style="align-items:flex-start"><div><div class="ekran" id="ekc">${uj.map((u, i) => `<video data-k="${i}" src="/pliki/${m.id}/zrodlo/${esc((m.pliki.ujecia.find(x => "zrodlo/" + x.plik === u.plik) || {}).podglad || "")}" preload="auto" muted playsinline style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover;opacity:${i ? 0 : 1}"></video>`).join("")}</div>
    <div class="sterowanie" style="margin-top:8px;width:324px"><button class="btn maly" id="grajc">▶ Graj</button><span id="tcc">0:00,0</span><span class="maly-tekst" id="ujc"></span></div></div></div></div>`;
  const PC = { raf: null, t0: 0, gra: false, audio: [] };
  const zatrzymajC = () => { PC.gra = false; if (PC.raf) cancelAnimationFrame(PC.raf); PC.audio.forEach(a => a.pause()); document.querySelectorAll("#ekc video").forEach(v => v.pause()); const b = document.getElementById("grajc"); if (b) b.textContent = "▶ Graj"; };
  const grajC = () => {
    if (PC.gra) return zatrzymajC();
    const vids = [...document.querySelectorAll("#ekc video")]; if (!vids.length) return;
    const starty = []; let s = 0; uj.forEach(u => { starty.push(s); s += Math.max(0.1, (u.do - u.od) / (u.tempo || 1)) + (u.stopklatka || 0); }); const L = s;
    PC.audio = [];
    if (m.pliki.muzyka) { const a = new Audio(`/pliki/${m.id}/zrodlo/${encodeURIComponent(m.pliki.muzyka)}`); a._od = m.styl === "prezentacja" ? (m.rytm?.pierwsze || 0) : 0; a._opozn = 0; a.volume = m.styl === "prezentacja" ? 1 : 0.35; PC.audio.push(a); }
    if (m.pliki.lektor && m.styl !== "prezentacja") { const a = new Audio(`/pliki/${m.id}/zrodlo/${encodeURIComponent(m.pliki.lektor)}`); a._od = 0; a._opozn = 0.3; PC.audio.push(a); }
    PC.gra = true; document.getElementById("grajc").textContent = "⏸ Stop"; PC.t0 = performance.now(); let akt = -1;
    PC.audio.forEach(a => { a.currentTime = a._od; if (!a._opozn) a.play().catch(() => {}); });
    const krok = () => {
      if (!PC.gra) return;
      const t = (performance.now() - PC.t0) / 1000;
      if (t >= L) { zatrzymajC(); return; }
      PC.audio.forEach(a => { if (a._opozn && !a._start && t >= a._opozn) { a._start = 1; a.play().catch(() => {}); } });
      let k = starty.length - 1; while (k > 0 && starty[k] > t) k--;
      if (k !== akt) {
        vids.forEach((v, i) => { v.style.opacity = i === k ? 1 : 0; if (i !== k) v.pause(); });
        const v = vids[k]; v.playbackRate = uj[k].tempo || 1; v.currentTime = uj[k].od + (t - starty[k]) * (uj[k].tempo || 1); v.play().catch(() => {}); akt = k;
        if (vids[k + 1]) vids[k + 1].currentTime = uj[k + 1].od;  // następne ujęcie gotowe na swoim początku
        document.getElementById("ujc").textContent = `ujęcie ${k + 1}/${uj.length}${uj[k].nazwa ? " · " + uj[k].nazwa : ""}${uj[k].tempo < 1 ? " · zwolnione" : ""}`;
      }
      const v = vids[k]; if (v.currentTime >= uj[k].do - 0.02) v.pause();  // stopklatka na końcu
      document.getElementById("tcc").textContent = czas(t);
      PC.raf = requestAnimationFrame(krok);
    };
    PC.raf = requestAnimationFrame(krok);
  };
  const ujeciaHTML = () => `<div class="karta panel"><b style="font-size:16px">Ujęcia w kolejności</b><p class="maly-tekst">Od–do to fragment pliku w sekundach. Nazwa (np. Salon) pojawi się jako etykieta.</p>
    ${uj.map((u, i) => `<div class="element"><div class="wiersz"><video src="/pliki/${m.id}/zrodlo/${esc((m.pliki.ujecia[i] || {}).podglad || "")}#t=${u.od}" muted preload="metadata" style="width:54px;height:96px;object-fit:cover;border-radius:6px;background:#2E2C28"></video>
      <b>${i + 1}.</b>
      <label class="pole" style="flex:1 1 120px">Nazwa<input data-i="${i}" data-k="nazwa" value="${esc(u.nazwa || "")}" placeholder="np. Salon"></label>
      <label class="pole" style="flex:0 1 90px">Od [s]<input data-i="${i}" data-k="od" type="number" step="0.1" value="${u.od}"></label>
      <label class="pole" style="flex:0 1 90px">Do [s]<input data-i="${i}" data-k="do" type="number" step="0.1" value="${u.do}"></label>
      ${i ? `<label class="pole" style="flex:0 1 130px">Przejście<select data-i="${i}" data-k="przejscie">${PRZ.map(p => `<option ${p === u.przejscie ? "selected" : ""}>${p}</option>`).join("")}</select></label>` : ""}
      <button class="btn maly" data-gora="${i}" aria-label="Wyżej" ${i ? "" : "disabled"}>↑</button></div></div>`).join("")}
    <button class="btn maly" id="zuj">Zapisz ujęcia</button></div>`;
  const rys = () => {
    const tempo = m.tempo_ciec || "spokojne";
    l.innerHTML = m.styl === "prezentacja" ? `<div class="karta panel"><b style="font-size:16px">Rytm cięć</b>
    <p class="maly-tekst">${m.rytm ? `Muzyka: ${Math.round(m.rytm.bpm)} BPM, uderzenie co ${m.rytm.okres.toFixed(2).replace(".", ",")} s. Ujęcie trwa tyle, ile płynny ruch kamery (nudniejsze krócej), zawsze całe uderzenia, więc cięcie wypada w takt.` : "Brak muzyki: tnę równo co ok. 1,2 s. Wgraj muzykę w etapie Nagranie, a cięcia wpadną w jej rytm."} Bez lektora i napisów.</p>
    <div class="pigulki">${[["szybkie", "Szybkie (równo ok. 0,6 s)"], ["spokojne", "Spokojne (wg ruchu kamery, 1,2–3,4 s)"], ["wolne", "Wolne (wg ruchu, 1,6–4 s)"]].map(([k, n]) => `<button type="button" data-tempo="${k}" class="${tempo === k ? "akt" : ""}">${n}</button>`).join("")}</div>
    <b style="margin-top:10px;display:block">Zwolnienia</b>
    <p class="maly-tekst">${uj.some(u => u.tempo < 1) ? `${uj.filter(u => u.tempo < 1).length} z ${uj.length} ujęć gra w połowie prędkości (nagrania 60 kl./s, płynnie).` : "Zwolnić można tylko nagrania 50–60 kl./s (np. 4K60). W tej rolce takich nie ma albo zwolnienia są wyłączone."}</p>
    <div class="pigulki">${[["auto", "Zwolnij nagrania 60 kl./s"], ["bez", "Normalne tempo"]].map(([k, n]) => `<button type="button" data-zw="${k}" class="${(m.zwolnienia || "auto") === k ? "akt" : ""}">${n}</button>`).join("")}</div>
    <p class="maly-tekst">Kolejność jak we wzorach: najładniejsze ujęcie na start, salon i kuchnia, detale co 2–3 ujęcia, sypialnia, łazienka, balkon, a na koniec dron albo widok.</p></div>` + podgladCieciaHTML() + selekcjaHTML() + ujeciaHTML() : `<div class="karta panel"><b style="font-size:16px">Tekst lektora</b>
    <p class="maly-tekst">Szkic z danych oferty. Popraw go, przeczytaj i nagraj telefonem (wystarczy dyktafon). Potem wgraj plik lektora w etapie Nagranie albo tutaj.</p>
    <textarea id="lt" rows="6" class="pole" style="border:1px solid var(--linia2);border-radius:10px;padding:10px;font-size:15px;line-height:1.6">${esc(d.lektor_tekst || "")}</textarea>
    <div class="wiersz"><button class="btn maly" id="zlt">Zapisz tekst</button><span class="maly-tekst">${(d.lektor_tekst || "").split(/\s+/).filter(Boolean).length} słów (cel: 60–90 na 30 s)</span>
    <div class="upload" data-up="lektor" style="flex:1;padding:10px">${m.pliki.lektor ? "✓ Lektor: " + esc(m.pliki.lektor) + " (podmień)" : "<b>Wgraj nagranie lektora</b>"}</div></div><div id="postep"></div></div>
    ${podgladCieciaHTML()}${ujeciaHTML()}`;
  };
  rys();
  l.oninput = e => { const t = e.target; if (t.dataset.k && t.dataset.i != null) uj[+t.dataset.i][t.dataset.k] = t.type === "number" ? +t.value : t.value; };
  l.onclick = async e => {
    const t = e.target;
    if (t.id === "grajc") return grajC();
    if (t.dataset.sel || t.dataset.tempo || t.dataset.zw || t.id === "zuj" || t.dataset.gora) zatrzymajC();
    if (t.dataset.sel || t.dataset.tempo || t.dataset.zw) {  // przeliczenie trwa do ok. 30 s: blokada przycisków i komunikat
      if (l.dataset.liczy) return;
      l.dataset.liczy = "1"; l.querySelectorAll("[data-sel],[data-tempo],[data-zw]").forEach(b => b.disabled = true);
      setTimeout(() => { delete l.dataset.liczy; l.querySelectorAll("[data-sel],[data-tempo],[data-zw]").forEach(b => b.disabled = false); }, 90000);  // gdyby serwer nie odpowiedział
      toast("Przeliczam ujęcia, to potrwa do ok. 30 s…");
    }
    if (t.dataset.zw) { R = await akcja(m.id, { akcja: "zwolnienia", zwolnienia: t.dataset.zw }); toast(t.dataset.zw === "bez" ? "Ujęcia w normalnym tempie." : "Nagrania 60 kl./s zwolnione o połowę."); return panelCieciaSpaceru(l); }
    if (t.id === "zlt") { R = await akcja(m.id, { akcja: "zapisz_lektor_tekst", tekst: $("#lt").value }); toast("Tekst zapisany."); }
    if (t.id === "zuj") { R = await akcja(m.id, { akcja: "zapisz_ujecia", ujecia: uj }); toast("Ujęcia zapisane."); }
    if (t.dataset.gora) { const i = +t.dataset.gora; [uj[i - 1], uj[i]] = [uj[i], uj[i - 1]]; delete uj[0].przejscie; uj[i].przejscie ??= m.styl === "prezentacja" ? "ciecie" : "karta"; rys(); }
    if (t.dataset.sel) { R = await akcja(m.id, { akcja: "selekcja", nr: +t.dataset.sel, co: t.dataset.co }); toast(t.dataset.co === "przywroc" ? "Ujęcie przywrócone." : "Ujęcie wyrzucone."); return panelCieciaSpaceru(l); }
    if (t.dataset.tempo) { R = await akcja(m.id, { akcja: "tempo_ciec", tempo: t.dataset.tempo }); toast("Ujęcia przeliczone w nowym tempie."); return panelCieciaSpaceru(l); }
    const u = t.closest("[data-up]");
    if (u) { const w = document.createElement("input"); w.type = "file"; w.accept = "audio/*,video/*"; w.onchange = async () => { await wgraj(m.id, "lektor", w.files[0], $("#postep")); await akcja(m.id, { akcja: "wroc", etap: "ciecie" }); R = await api(`/api/rolki/${m.id}`); rysujRolke(); }; w.click(); }
  };
}

// ---------- podgląd na żywo (nagranie + plansze HTML z silnika)
const PODGLAD = { raf: null, klawisz: null };
function zatrzymajPodglad() {
  if (PODGLAD.raf) cancelAnimationFrame(PODGLAD.raf); PODGLAD.raf = null;
  if (PODGLAD.klawisz) document.removeEventListener("keydown", PODGLAD.klawisz); PODGLAD.klawisz = null;
  $$("video,audio").forEach(v => v.pause());
}

function podgladHTML() {
  return `<div class="karta panel"><div class="panel-nag"><b style="font-size:16px">Podgląd na żywo</b><span class="maly-tekst">Szkic bez przejść i bez wycinania tła. Kolory i jakość zobaczysz po renderze.</span></div>
  <div class="wiersz" style="align-items:flex-start"><div><div class="ekran" id="ek"></div>
  <div class="sterowanie" style="margin-top:8px;width:324px"><button class="btn maly" id="graj">▶ Graj</button><input type="range" id="suwak" min="0" step="0.01" aria-label="Chwila rolki"><span id="tc">0:00,0</span></div></div>
  <div style="flex:1 1 240px;min-width:0;display:flex;flex-direction:column;gap:6px" id="sceny-skok"></div></div></div>`;
}

function uruchomPodglad() {
  const m = R, os = m.dane.os; if (!os) return;
  const ek = $("#ek"), sp = m.rodzaj === "spacer";
  const zrodla = {};
  if (sp) m.pliki.ujecia.forEach(u => { zrodla[u.plik] = u.podglad; });
  const pliki = [...new Set(os.ujecia.map(u => sp ? zrodla[u.plik.split(/[\\/]/).pop()] : "podglad.mp4"))];
  ek.innerHTML = pliki.map((p, i) => `<video data-p="${esc(p)}" src="/pliki/${m.id}/zrodlo/${esc(p)}" preload="auto" playsinline ${sp ? "muted" : ""} style="opacity:${i ? 0 : 1};filter:${filtrPodgladu(m)}"></video>`).join("")
    + `<iframe src="/silnik/szablony/nakladki.html" title="Plansze" style="transform:scale(${324 / 1080})"></iframe>`;
  const lektor = sp && m.pliki.lektor ? new Audio(`/pliki/${m.id}/zrodlo/${m.pliki.lektor}`) : null;
  const ifr = $("iframe", ek), suwak = $("#suwak");
  suwak.max = os.czas;
  let t = 0, gra = false, ost = performance.now(), gotowe = false;
  ifr.onload = async () => { try { await ifr.contentWindow.zaladuj(os); gotowe = true; ifr.contentWindow.pokazChwile(0); } catch (e) { toast("Podgląd plansz: " + e.message); } };
  const v = p => $(`video[data-p="${CSS.escape(p)}"]`, ek);
  const graj = g => { gra = g; $("#graj").textContent = g ? "❚❚ Pauza" : "▶ Graj"; ost = performance.now(); if (!g) { $$("video", ek).forEach(x => x.pause()); lektor?.pause(); } };
  $("#graj").onclick = () => { if (t >= os.czas - 0.05) t = 0; graj(!gra); };
  suwak.oninput = () => { t = +suwak.value; };
  const lstart = 0.3;
  const klatka = () => {
    const n = performance.now(); if (gra) t += (n - ost) / 1000; ost = n;
    if (t >= os.czas) { t = os.czas; graj(false); }
    let k = 0; os.ujecia.forEach((u, i) => { if (t >= u.start - 1e-3) k = i; });
    const u = os.ujecia[k], plik = sp ? zrodla[u.plik.split(/[\\/]/).pop()] : "podglad.mp4";
    const el = v(plik);
    $$("video", ek).forEach(x => { x.style.opacity = x === el ? 1 : 0; if (x !== el && !x.paused) x.pause(); });
    const lok = t - u.start, dlug = (u.do - u.od);
    const cel = u.od + Math.min(lok, dlug - 0.04);
    if (el) {
      const z = (u.zoom || 1) + ((u.zoom_do || u.zoom || 1) - (u.zoom || 1)) * Math.min(1, lok / Math.max(0.1, u.dlugosc));
      el.style.transform = `scale(${z})`;
      const zamr = lok > dlug;
      if (Math.abs(el.currentTime - cel) > (gra && !zamr ? 0.3 : 0.04)) el.currentTime = cel;
      if (gra && !zamr && el.paused) el.play().catch(() => { });
      if ((!gra || zamr) && !el.paused) el.pause();
    }
    if (lektor) { const lt = t - lstart; if (gra && lt >= 0) { if (Math.abs(lektor.currentTime - lt) > 0.3) lektor.currentTime = lt; if (lektor.paused) lektor.play().catch(() => { }); } }
    if (gotowe) ifr.contentWindow.pokazChwile(t);
    if (document.activeElement !== suwak) suwak.value = t;
    $("#tc").textContent = czas(t);
    PODGLAD.raf = requestAnimationFrame(klatka);
  };
  klatka();
  // skoki do scen
  const ids = {}; (os.elementy || []).forEach(e => { if (e._id) ids[e._id] = e; });
  const pl = m.dane.plan;
  if (pl) $("#sceny-skok").innerHTML = `<b style="font-size:13px">Sceny</b>` + pl.sceny.map((s, i) => { const e = (s.elementy || []).map(x => ids[x._id]).find(Boolean); const tt = e ? e.od : null;
    return `<button class="btn maly" style="justify-content:flex-start" data-t="${tt ?? ""}" ${tt == null ? "disabled" : ""}>${i + 1}. ${esc(s.nazwa)} <span class="mono" style="margin-left:auto">${czas(tt)}</span></button>`; }).join("");
  $("#sceny-skok").onclick = e => { const b = e.target.closest("[data-t]"); if (b && b.dataset.t !== "") { t = +b.dataset.t; graj(true); } };
  PODGLAD.klawisz = e => { if (e.code === "Space" && !["TEXTAREA", "INPUT", "SELECT"].includes(document.activeElement.tagName)) { e.preventDefault(); $("#graj").click(); } };
  document.addEventListener("keydown", PODGLAD.klawisz);
}

// ---------- plan ekranów
function panelPlanu(l) {
  const m = R, d = m.dane;
  const plan = JSON.parse(JSON.stringify(d.plan || { sceny: [], globalne: [] }));
  const ids = {}; (d.os?.elementy || []).forEach(e => { if (e._id) ids[e._id] = e; });
  const KOL = { Lektor: "#E6ECF8", Ekran: "#ECE6D9", Dlaczego: "#FBE9DD", Kadr: "#F1EEE7" };
  const pola = (el, si, ei) => Object.entries(el).filter(([k]) => !["_id", "typ", "ikona_svg"].includes(k)).map(([k, v]) => {
    const z = typeof v === "object" ? JSON.stringify(v) : v;
    const dlugie = typeof v === "object" || String(z).length > 40;
    return `<label class="pole" style="flex:${dlugie ? "1 1 100%" : "1 1 120px"}">${esc(k)}${dlugie ? `<textarea rows="2" data-s="${si}" data-e="${ei}" data-k="${esc(k)}" data-j="${typeof v === "object" ? 1 : ""}">${esc(z)}</textarea>` : `<input data-s="${si}" data-e="${ei}" data-k="${esc(k)}" data-n="${typeof v === "number" ? 1 : ""}" value="${esc(z)}">`}</label>`;
  }).join("");
  const rysEl = (el, si, ei) => { const o = ids[el._id]; return `<div class="element"><div class="wiersz"><select data-s="${si}" data-e="${ei}" data-k="typ" aria-label="Typ planszy">${TYPY.map(t => `<option ${t === el.typ ? "selected" : ""}>${t}</option>`).join("")}</select>
    ${el.warstwa === "za" ? `<span class="chip" style="font-size:11px">za Tobą</span>` : ""}<span class="mono">${o ? czas(o.od) + " – " + czas(o.do) : ""}</span><button class="link" style="margin-left:auto" data-usun-el="${si}:${ei}">usuń</button></div><div class="wiersz">${pola(el, si, ei)}</div></div>`; };
  l.innerHTML = podgladHTML() + `<div class="karta panel"><div class="panel-nag"><b style="font-size:16px">Plan ekranów: ${plan.sceny.length} scen</b><span class="maly-tekst">Zmień tekst, czas albo typ planszy i kliknij „Zapisz plan”. Podgląd odświeży się sam.</span></div>
    <div style="background:var(--beż);border-radius:12px;padding:14px 16px;font-size:13px;line-height:1.5"><b>Pomysł na rolkę:</b> ${esc(plan.pomysl || "")}</div>
    ${plan.sceny.map((s, si) => `<div class="scena"><div class="wiersz"><span class="mono">${si + 1}</span><b style="font-size:16px">${esc(s.nazwa)}</b><span class="mono">${esc(s.od)} – ${esc(s.do)}</span></div>
      ${["Lektor", "Ekran", "Dlaczego", "Kadr"].map(k => { const v = s[{ Lektor: "lektor", Ekran: "ekran", Dlaczego: "dlaczego", Kadr: "kadr" }[k]]; return v ? `<div class="rz"><span style="background:${KOL[k]}">${k}</span><span>${esc(v)}</span></div>` : ""; }).join("")}
      <div class="rz"><span style="background:#E3F1E6">Plansze</span><div style="display:flex;flex-direction:column;gap:8px">${(s.elementy || []).map((el, ei) => rysEl(el, si, ei)).join("")}<button class="btn maly" style="align-self:flex-start" data-dodaj="${si}">+ Dodaj planszę</button></div></div></div>`).join("")}
    <div class="scena"><b>Przez całą rolkę</b>${(plan.globalne || []).map((el, ei) => rysEl(el, "g", ei)).join("")}</div>
    <div class="wiersz"><button class="btn glowny" id="zplan">Zapisz plan</button><button class="link" id="nowyplan">Ułóż plan od nowa</button><span class="maly-tekst" id="zm"></span></div></div>`;
  uruchomPodglad();
  const lista = s => s === "g" ? plan.globalne : plan.sceny[+s].elementy;
  l.oninput = l.onchange = e => {
    const t = e.target; if (t.dataset.k == null || t.dataset.s == null) return;
    const el = lista(t.dataset.s)[+t.dataset.e];
    let v = t.value;
    if (t.dataset.j) { try { v = JSON.parse(v); t.style.borderColor = ""; } catch { t.style.borderColor = "#B42318"; return; } }
    else if (t.dataset.n && v !== "" && !isNaN(+v)) v = +v;
    el[t.dataset.k] = v; $("#zm").textContent = "Zmiany nie są jeszcze zapisane.";
  };
  l.onclick = async e => {
    const t = e.target;
    if (t.dataset.dodaj != null) { const s = plan.sceny[+t.dataset.dodaj]; s.elementy.push({ _id: "n" + Date.now(), typ: "naklejka", od: s.od, do: s.do === "koniec" ? "koniec" : s.do, tekst: "nowa", ikona: "check", x: 560, top: 400 }); panelPlanuOdswiez(plan); }
    if (t.dataset.usunEl) { const [s, i] = t.dataset.usunEl.split(":"); lista(s).splice(+i, 1); panelPlanuOdswiez(plan); }
    if (t.id === "zplan") { t.disabled = true; t.textContent = "Zapisuję…"; try { R = await akcja(m.id, { akcja: "zapisz_plan", plan }); toast("Plan zapisany."); widokEtapu = "plan"; rysujRolke(); } catch (x) { toast(x.message); t.disabled = false; t.textContent = "Zapisz plan"; } }
    if (t.id === "nowyplan") { if (confirm("Ułożyć plan od nowa? Twoje zmiany w planie przepadną.")) { R = await akcja(m.id, { akcja: "nowy_plan" }); rysujRolke(); } }
  };
}
function panelPlanuOdswiez(plan) { R.dane.plan = plan; zatrzymajPodglad(); panelPlanu($("#lewa")); $("#zm").textContent = "Zmiany nie są jeszcze zapisane."; }

function panelPodgladu(l) { l.innerHTML = podgladHTML(); uruchomPodglad(); }

// ---------- gotowa rolka
function panelGotowy(l) {
  const m = R, d = m.dane;
  l.innerHTML = `<div class="karta panel"><div class="panel-nag"><b style="font-size:16px">Gotowa rolka</b><span class="maly-tekst">${d.wynik ? `<a href="/pliki/${m.id}/${d.wynik}" download>Pobierz</a>` : ""}${d.wersje.length ? " · poprzednie wersje: " + d.wersje.map(w => `<a href="/pliki/${m.id}/wynik/${w}" target="_blank">${w}</a>`).join(", ") : ""}</span></div>
    ${d.wynik ? `<div style="display:flex;justify-content:center"><video controls src="/pliki/${m.id}/${d.wynik}?v=${Date.now()}" style="width:324px;height:576px;border-radius:14px;background:#000"></video></div>` : `<p class="maly-tekst">Brak pliku rolki.</p>`}</div>
    ${d.kontrola ? `<details class="karta panel" id="arkusz"><summary><b>Klatka co sekundę</b> <span class="maly-tekst">(rozwiń, żeby przejrzeć całą rolkę)</span></summary><a href="/pliki/${m.id}/${d.kontrola}" target="_blank"><img loading="lazy" src="/pliki/${m.id}/${d.kontrola}?v=${esc(m.etapy.gotowy.od || "")}" alt="Arkusz kontrolny: klatka co sekundę" style="width:100%;border-radius:8px;margin-top:10px"></a></details>` : ""}
    ${d.wynik ? panelOkladek(m) : ""}`;
  l.onclick = async e => {
    const b = e.target.closest("[data-okl],#okl-nowe"); if (!b) return;
    try {
      if (b.dataset.okl) { R = await akcja(m.id, { akcja: "wybierz_okladke", nr: +b.dataset.okl }); toast("Okładka wybrana: wynik/okladka.jpg"); return panelGotowy(l); }
      R = await akcja(m.id, { akcja: "okladki", tytul: $("#okl-t").value, nadtytul: $("#okl-n").value, czasy: $("#okl-c").value.replace(/\s/g, "") });
      R.okladka = { ...(R.okladka || {}), stan: "pracuje" }; panelGotowy(l);
    } catch (err) { toast(err.message); }
  };
}

// Okładki: 3 warianty z najlepszych kadrów; obok każdej podgląd tego, co widać na siatce profilu (środek 3:4).
function panelOkladek(m) {
  const o = m.okladka || {}, lista = m.dane.okladki || [], v = o.kiedy || "";
  const UKLAD = { nad: "tytuł nad głową", za: "tytuł za Tobą", dol: "tytuł pod brodą" };
  const karty = o.stan === "pracuje" ? `<p class="maly-tekst">Wybieram kadry i składam okładki. To trwa kilkanaście sekund…</p>`
    : o.stan === "blad" ? `<div class="blad">Okładki się nie udały: ${esc(o.blad || "")}</div>`
    : !lista.length ? `<p class="maly-tekst">Okładek jeszcze nie ma. Kliknij „Zrób okładki”.</p>`
    : `<div class="wiersz" style="gap:14px;align-items:flex-start;flex-wrap:wrap">${lista.map(k => `<div style="display:flex;flex-direction:column;gap:6px;align-items:center">
        <div class="wiersz" style="gap:6px;align-items:flex-end">
          <a href="/pliki/${m.id}/wynik/okladki/okladka_${k.nr}.jpg?v=${v}" target="_blank"><img src="/pliki/${m.id}/wynik/okladki/okladka_${k.nr}.jpg?v=${v}" alt="Okładka ${k.nr}" style="width:150px;height:267px;object-fit:cover;border-radius:10px;${o.wybrana === k.nr ? "outline:4px solid var(--zielony-ciemny,#2E7D32);" : ""}"></a>
          <img src="/pliki/${m.id}/wynik/okladki/profil_${k.nr}.jpg?v=${v}" alt="Na siatce profilu" title="Tak okładka wygląda na siatce profilu (3:4)" style="width:72px;height:96px;object-fit:cover;border-radius:4px"></div>
        <span class="maly-tekst">${k.nr}. ${UKLAD[k.uklad] || k.uklad} · ${czas(k.czas)}</span>
        <div class="wiersz" style="gap:6px"><button class="btn maly ${o.wybrana === k.nr ? "zielony" : ""}" data-okl="${k.nr}">${o.wybrana === k.nr ? "✓ Wybrana" : "Wybierz"}</button>
        <a class="btn maly" href="/pliki/${m.id}/wynik/okladki/okladka_${k.nr}.jpg" download="okladka_${k.nr}.jpg">Pobierz</a></div></div>`).join("")}</div>`;
  return `<div class="karta panel"><div class="panel-nag"><b style="font-size:16px">Okładki</b><span class="maly-tekst">JPG 1080×1920. Tytuł i twarz zawsze mieszczą się w środku 3:4, który Instagram pokazuje na profilu (mały obrazek obok).</span></div>
    ${karty}
    <div class="wiersz" style="gap:8px;flex-wrap:wrap;margin-top:12px;align-items:flex-end">
      <label class="pole" style="flex:2 1 260px">Tytuł (*gwiazdki* = kolor akcentu)<input id="okl-t" value="${esc(o.tytul || "")}"></label>
      <label class="pole" style="flex:1 1 180px">Mały napis nad tytułem<input id="okl-n" value="${esc(o.nadtytul || "")}"></label>
      <label class="pole" style="flex:0 1 150px" title="Np. 3.5, 12, 20: sekundy gotowej rolki, z których wziąć kadry. Puste = wybór automatyczny.">Własne kadry [s]<input id="okl-c" placeholder="auto"></label>
      <button class="btn maly" id="okl-nowe" ${o.stan === "pracuje" ? "disabled" : ""}>${lista.length ? "Zrób okładki od nowa" : "Zrób okładki"}</button></div></div>`;
}

// ------------------------------------------------------------ skrypty: generator skryptów rolek
async function widokSkrypty(arg) {
  const d = await api("/api/skrypty");
  if (arg && !arg.startsWith("?")) return widokSkryptu(d.skrypty.find(s => s.id === arg));
  const insp = new URLSearchParams(arg || "").get("insp") || "";
  const ins = insp ? (await api("/api/inspiracje")).karty.find(k => k.id === insp) : null;
  const F = { rodzaj: "kamera", dlugosc: 30 };
  const pig = (n, opc, akt) => `<div class="pigulki">${opc.map(([v, t]) => `<button type="button" data-s="${n}" data-v="${v}" class="${String(v) === String(akt) ? "akt" : ""}">${esc(t)}</button>`).join("")}</div>`;
  const rysuj = () => {
    app.innerHTML = `<h1>Skrypty</h1><p class="opis">Podaj temat albo ofertę. SR napisze 6–8 hooków w różnych typach, skrypt z podziałem na sekundy, listę ujęć do nagrania i podpis. Korzysta z zasad pisania hooków, Twoich lekcji i wzorów z Inspiracji${d.wzory ? "" : " (gdy je policzysz)"}.</p>
    <section class="karta sek" style="margin-top:18px">
    ${ins ? `<div class="decyzja"><b>Przeróbka rolki:</b> ${esc(ins.ai?.hook_tekst || ins.ai?.temat || ins.zrodlo)}. SR weźmie jej strukturę i rytm, ale napisze Twoje słowa.</div>` : ""}
    <label class="pole">Temat albo oferta<textarea id="s-temat" rows="3" placeholder="np. 3 pokoje na Mokotowie z dużym balkonem, rodzina z dzieckiem; albo: dlaczego nie kupować mieszkania na parterze"></textarea></label>
    <label class="pole">Liczby oferty (tylko prawdziwe, opcjonalnie)<input id="s-oferta" placeholder="np. 62 m², 3 pokoje, 4 piętro, 1 150 000 zł, Mokotów, balkon 12 m²"></label>
    <div class="pole">Rodzaj rolki${pig("rodzaj", Object.entries(d.rodzaje).map(([k]) => [k, RODZAJE[k] || k]), F.rodzaj)}</div>
    <div class="pole">Długość${pig("dlugosc", [[15, "ok. 15 s"], [30, "ok. 30 s"], [45, "ok. 45 s"]], F.dlugosc)}</div>
    <button class="btn glowny" id="s-pisz">Napisz skrypt</button></section>
    <div class="siatka" style="grid-template-columns:repeat(auto-fill,minmax(280px,1fr))">${d.skrypty.map(s => `<a class="karta kafel" href="#/skrypty/${s.id}"><div class="tr">
      <small>${esc(RODZAJE[s.rodzaj] || s.rodzaj)} · ${s.dlugosc} s · ${esc((s.dodano || "").slice(0, 16))}</small>
      <b>${esc(s.stan === "gotowe" ? (s.wynik?.hooki?.[s.wynik.wybrany || 0]?.tekst || s.temat) : s.temat)}</b>
      <small>${s.stan === "pracuje" ? "Piszę..." : s.stan === "blad" ? "Błąd: " + esc(s.blad) : esc(s.temat.slice(0, 90))}</small></div></a>`).join("") || `<div class="pusto">Jeszcze nie ma skryptów.</div>`}</div>`;
    $$("[data-s]").forEach(b => b.onclick = () => { const t = $("#s-temat").value, o = $("#s-oferta").value; F[b.dataset.s] = b.dataset.v; rysuj(); $("#s-temat").value = t; $("#s-oferta").value = o; });
    $("#s-pisz").onclick = async () => {
      const b = $("#s-pisz"); b.disabled = true;
      try { const r = await api("/api/skrypty", { method: "POST", body: { temat: $("#s-temat").value, oferta: $("#s-oferta").value, rodzaj: F.rodzaj, dlugosc: +F.dlugosc, inspiracja: insp } }); location.hash = `#/skrypty/${r.id}`; }
      catch (e) { toast(e.message); b.disabled = false; }
    };
    if (d.skrypty.some(s => s.stan === "pracuje")) timer = setInterval(async () => { if (document.activeElement?.tagName === "TEXTAREA" || document.activeElement?.tagName === "INPUT") return; const n = await api("/api/skrypty").catch(() => null); if (n && !n.skrypty.some(s => s.stan === "pracuje")) { clearInterval(timer); widokSkrypty(arg); } }, 5000);
  };
  rysuj();
}

function widokSkryptu(s) {
  if (!s) { app.innerHTML = `<h1>Nie ma takiego skryptu</h1><a href="#/skrypty">Wróć</a>`; return; }
  const w = s.wynik || {};
  let wyb = w.wybrany || 0;
  const rysuj = () => {
    app.innerHTML = `<a class="wstecz" href="#/skrypty">← Skrypty</a><h1>${esc(s.temat.slice(0, 80))}</h1>
    <p class="maly-tekst">${esc(RODZAJE[s.rodzaj] || s.rodzaj)} · ok. ${s.dlugosc} s${s.oferta ? " · " + esc(s.oferta) : ""}</p>
    ${s.stan === "pracuje" ? `<p class="maly-tekst"><span class="krecik" style="display:inline-block;width:14px;height:14px;vertical-align:middle"></span> Piszę hooki i skrypt, to trwa 1–2 minuty...</p>` : ""}
    ${s.stan === "blad" ? `<p class="blad">${esc(s.blad)}</p>` : ""}
    ${s.wynik ? `${(w.brakuje || []).length ? `<div class="decyzja"><b>Do uzupełnienia:</b> ${esc(w.brakuje.join(", "))}</div>` : ""}
    <section class="karta sek"><h2>Hooki <span class="dop">kliknij, żeby wybrać</span></h2>
    ${(w.hooki || []).map((h, i) => `<button type="button" class="radio ${i === wyb ? "akt" : ""}" data-h="${i}" style="flex:0 0 auto"><i></i><span><b>${esc(h.tekst)}</b>
      <small>${h.mowa ? "„" + esc(h.mowa) + "” · " : ""}${esc(h.archetyp)} · ${h.ocena}/10<br>Obraz: ${esc(h.obraz)}. ${esc(h.uwaga || "")}</small></span></button>`).join("")}
    ${wyb !== (w.wybrany || 0) ? `<p class="maly-tekst">Skrypt poniżej jest napisany pod hook ${(w.wybrany || 0) + 1}. Przy zakładaniu rolki pierwsza scena dostanie wybrany hook.</p>` : ""}</section>
    <section class="karta sek" style="overflow-x:auto"><h2>Skrypt</h2><table class="t"><thead><tr><th scope="col" style="width:12%">Czas</th><th scope="col" style="width:34%">Mówisz</th><th scope="col" style="width:22%">Tekst na ekranie</th><th scope="col" style="width:32%">Ujęcie</th></tr></thead>
    <tbody>${(w.skrypt || []).map(k => `<tr><td><b>${esc(k.czas)}</b><br><small>${esc(k.krok || "")}</small></td><td>${esc(k.mowa)}</td><td>${esc(k.tekst)}</td><td class="maly-tekst">${esc(k.ujecie)}</td></tr>`).join("")}</tbody></table>
    <div class="wiersz" style="margin-top:10px"><button class="btn glowny" id="s-rolka">Załóż rolkę z tym skryptem</button><button class="btn" id="s-kopiuj">Kopiuj tekst do czytania</button></div></section>
    <div class="dwie"><div class="lewa"><section class="karta sek"><h2>Ujęcia do nagrania</h2>${lista(w.ujecia_do_nagrania)}</section>
    <section class="karta sek"><h2>Podpis</h2><p style="white-space:pre-wrap;margin:0">${esc(w.podpis)}</p><p class="maly-tekst">${esc((w.hashtagi || []).join(" "))}</p>
    <div class="liczby"><div><span>CTA w rolce</span><b>${esc(w.cta_rolka)}</b></div><div><span>CTA w podpisie</span><b>${esc(w.cta_podpis)}</b></div><div><span>Fraza-klucz</span><b>${esc(w.fraza_klucz)}</b></div></div></section></div>
    <div class="prawa" style="position:static"><section class="karta sek"><h2>Kontrola</h2><div class="kontrola">${(w.kontrola || []).map(k => `<div><span><b>${esc(k.zasada)}</b><br><span class="maly-tekst">${esc(k.uwaga || "")}</span></span><span class="${k.ok ? "ok" : "nie"}">${k.ok ? "✓" : "do poprawy"}</span></div>`).join("")}</div></section></div></div>` : ""}
    <div class="wiersz"><button class="btn" id="s-usun">Usuń skrypt</button></div>`;
    $$("[data-h]").forEach(b => b.onclick = () => { wyb = +b.dataset.h; rysuj(); });
    const sceny = () => (w.skrypt || []).map((k, i) => ({ nazwa: k.krok || `Scena ${i + 1}`, lektor: i === 0 && w.hooki?.[wyb]?.mowa ? w.hooki[wyb].mowa : k.mowa || "", ekran: i === 0 ? w.hooki?.[wyb]?.tekst || k.tekst : k.tekst || "" }));
    if ($("#s-rolka")) $("#s-rolka").onclick = () => {
      sessionStorage.setItem("sr_skrypt", JSON.stringify({ rodzaj: s.rodzaj, tytul: (w.hooki?.[wyb]?.tekst || s.temat).slice(0, 60), sceny: sceny(), cta: w.cta_podpis }));
      location.hash = "#/nowa";
    };
    if ($("#s-kopiuj")) $("#s-kopiuj").onclick = async () => { await navigator.clipboard.writeText(sceny().map(x => x.lektor).filter(Boolean).join("\n")).catch(() => { }); toast("Skopiowane."); };
    $("#s-usun").onclick = async () => { await api(`/api/skrypty/${s.id}/usun`, { method: "POST", body: {} }); location.hash = "#/skrypty"; };
  };
  rysuj();
  if (s.stan === "pracuje") timer = setInterval(async () => { const n = await api("/api/skrypty").catch(() => null); const t = n?.skrypty.find(x => x.id === s.id); if (t && t.stan !== "pracuje") { clearInterval(timer); widokSkryptu(t); } }, 5000);
}

// ------------------------------------------------------------ B-roll: stały folder z klipami
const POM_N = { lazienka: "łazienka", pokoj: "pokój", ogrod: "ogród", przedpokoj: "przedpokój", zewnatrz: "na zewnątrz" };
async function widokBroll() {
  const d = await api("/api/broll"), s = d.stan || {};
  const ile = k => d.klipy.filter(x => x.kategoria === k).length;
  const pracuje = s.stan === "pracuje";
  app.innerHTML = `<h1>B-roll</h1><p class="opis">Wrzucaj klipy do folderu poniżej, do podfolderu, który pasuje. SR sam je obejrzy: znajdzie najlepszy fragment, odrzuci drgające i opisze pomieszczenie. Potem bierze je do rolek, np. karty krążące wokół Ciebie po hooku (z „mieszkania”).</p>
  <section class="karta sek" style="margin-top:18px"><div class="liczby"><div><span>Folder</span><b class="mono" style="font-size:12px">${esc(d.folder)}</b></div>
  ${Object.entries(d.kategorie).map(([k, n]) => `<div><span>${esc(k)} · ${esc(n)}</span><b>${ile(k)}</b></div>`).join("")}</div>
  <div class="wiersz"><button class="btn glowny" id="b-skan" ${pracuje ? "disabled" : ""}>${pracuje ? "Skanuję..." : "Sprawdź nowe klipy"}</button><button class="btn" id="b-otworz">Otwórz folder</button>
  <span class="maly-tekst">${pracuje ? `<span class="krecik" style="display:inline-block;width:14px;height:14px;vertical-align:middle"></span> ` : ""}${esc(s.co || "Jeszcze nie skanowałem.")}</span></div></section>
  ${Object.keys(d.kategorie).concat(["inne"]).filter(ile).map(k => `<h2 style="margin:22px 0 10px">${esc(d.kategorie[k] || "Inne")}</h2><div class="siatka">${d.klipy.filter(x => x.kategoria === k).map(x => {
    const dr = (x.drgania || 0) > 3.8 || (x.drgania_max || 0) > 15;
    return `<div class="karta kafel"><div class="min"><video src="/broll/${encodeURI(x.podglad)}" poster="/broll/${encodeURI(x.miniatura)}" muted loop playsinline preload="none" style="height:100%;aspect-ratio:9/16;object-fit:cover"></video></div>
    <div class="tr"><small class="mono">${esc(x.plik.split("/").pop())}</small><b>${esc(x.opis || POM_N[x.pomieszczenie] || x.pomieszczenie || "bez opisu")}</b>
    <small>${x.pomieszczenie ? esc(POM_N[x.pomieszczenie] || x.pomieszczenie) + " · " : ""}${x.ladnosc ? "ładność " + x.ladnosc + "/10 · " : ""}${x.od != null ? `najlepiej ${String(x.od).replace(".", ",")}–${String(x.do).replace(".", ",")} s` : "czeka na ocenę"}${dr ? ' · <b style="color:var(--czerwony,#B3261E)">drga</b>' : ""}${x.fps >= 49 ? " · 60 kl./s" : ""}</small></div></div>`;
  }).join("")}</div>`).join("") || `<div class="pusto">Folder jest pusty. Wrzuć klipy do podfolderów i kliknij „Sprawdź nowe klipy”.</div>`}`;
  $$(".kafel video").forEach(v => { v.parentElement.parentElement.onmouseenter = () => v.play().catch(() => { }); v.parentElement.parentElement.onmouseleave = () => v.pause(); });
  $("#b-skan").onclick = async () => { await api("/api/broll/skanuj", { method: "POST", body: {} }); widokBroll(); };
  $("#b-otworz").onclick = async () => { const r = await api("/api/broll/otworz", { method: "POST", body: {} }); toast("Folder: " + r.folder); };
  if (pracuje) timer = setInterval(async () => { const n = await api("/api/broll").catch(() => null); if (n && n.stan?.stan !== "pracuje") { clearInterval(timer); widokBroll(); } }, 4000);
}

// ------------------------------------------------------------ inspiracje: analiza cudzych rolek i wzory viralowości
const liczbaK = n => n == null ? "–" : n >= 1e6 ? (n / 1e6).toFixed(1).replace(".", ",") + " mln" : n >= 1e3 ? Math.round(n / 1e3) + " tys." : String(n);
const lista = a => (a || []).length ? `<ul style="margin:4px 0 0;padding-left:18px">${a.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : "–";
async function widokInspiracje(iid) {
  const d = await api("/api/inspiracje");
  if (iid) return widokInspiracji(d.karty.find(k => k.id === iid));
  const w = d.wzory, gotowe = d.karty.filter(k => k.stan === "gotowe").length;
  app.innerHTML = `<h1>Inspiracje</h1><p class="opis">Wklej link do rolki z branży (Instagram, TikTok, YouTube Shorts) albo ścieżkę do zapisanego pliku. SR ją pobierze, policzy cięcia i tempo, przeczyta hook i CTA, zapisze wyświetlenia i komentarze. Po kilku rolkach kliknij „Znajdź wzory”: SR porówna najlepsze z resztą i podpowie, co działa.</p>
  <section class="karta sek" style="margin-top:18px"><div class="wiersz"><label class="pole" style="flex:3">Link albo plik<input id="i-zr" placeholder="https://www.instagram.com/reel/..."></label>
  <label class="pole" style="flex:2">Notatka (opcjonalnie)<input id="i-not" placeholder="np. podoba mi się przejście w 3 s"></label></div>
  <div class="wiersz"><button class="btn glowny" id="i-dodaj">Analizuj rolkę</button><span class="maly-tekst">Bez logowania Instagram pokazuje pojedyncze rolki. Gdy pobieranie się nie uda, zapisz rolkę na dysk i wklej ścieżkę.</span></div></section>
  <section class="karta sek"><h2>Wzory, które działają <span class="dop">${gotowe} ${gotowe === 1 ? "rolka" : "rolek"} w bazie</span></h2>
  ${w?.stan === "pracuje" ? `<p class="maly-tekst"><span class="krecik"></span> Porównuję rolki...</p>` : w?.stan === "blad" ? `<p class="blad">${esc(w.blad)}</p>` : ""}
  ${w?.podsumowanie ? `<p style="margin:0 0 8px">${esc(w.podsumowanie)}</p>
    <div class="liczby"><div><span>Długość i tempo</span><b>${esc(w.dlugosc)}</b></div><div><span>CTA</span><b>${esc(w.cta)}</b></div></div>
    <b>Wzory</b>${(w.wzory || []).map(x => `<div class="maly-tekst" style="margin:4px 0"><span class="etyk">${esc(x.sila)}</span> <b style="color:var(--tusz)">${esc(x.co)}</b>. ${esc(x.dowod)}</div>`).join("")}
    <b>Hooki do użycia</b>${lista(w.hooki_do_uzycia)}<b>Formaty do testu</b>${lista(w.formaty)}<b>Unikaj</b>${lista(w.unikaj)}
    <div class="decyzja" style="margin-top:10px"><b>Następna rolka:</b> ${esc(w.nastepny_test)}</div><p class="maly-tekst">Policzone ${esc(w.kiedy || "")} z ${w.liczba} rolek.</p>` : `<p class="maly-tekst">Dodaj co najmniej 3 rolki, a potem kliknij przycisk.</p>`}
  <button class="btn" id="i-wzory" ${gotowe < 3 || w?.stan === "pracuje" ? "disabled" : ""}>${w?.podsumowanie ? "Policz wzory od nowa" : "Znajdź wzory"}</button></section>
  <div class="siatka">${d.karty.map(k => {
    const a = k.analiza || {}, st = k.stat || {}, ai = k.ai || {};
    return `<a class="karta kafel" href="#/inspiracje/${k.id}"><div class="min">${a.dlugosc ? `<img src="/insp/${k.id}/okladka.jpg" alt="">` : `<span>${k.stan === "blad" ? "błąd" : "analizuję..."}</span>`}</div>
      <div class="tr"><small>${esc(a.autor || k.zrodlo.slice(0, 40))}</small><b>${esc(ai.hook_tekst || ai.temat || (k.stan === "pracuje" ? k.etap || "Analizuję..." : k.stan === "blad" ? k.blad : "bez opisu"))}</b>
      <small>${st.view_count != null ? liczbaK(st.view_count) + " wyśw. · " : ""}${st.comment_count != null ? liczbaK(st.comment_count) + " kom. · " : ""}${a.dlugosc ? Math.round(a.dlugosc) + " s · " + a.liczba_ujec + " ujęć" : ""}${ai.ocena_hooka ? " · hook " + ai.ocena_hooka + "/10" : ""}</small></div></a>`;
  }).join("") || `<div class="pusto">Brak rolek. Wklej pierwszy link.</div>`}</div>`;
  $("#i-dodaj").onclick = async () => {
    const b = $("#i-dodaj"); b.disabled = true;
    try { await api("/api/inspiracje", { method: "POST", body: { zrodlo: $("#i-zr").value, notatka: $("#i-not").value } }); toast("Analizuję rolkę, to potrwa 1–3 minuty."); widokInspiracje(); }
    catch (e) { toast(e.message); b.disabled = false; }
  };
  $("#i-zr").onkeydown = e => { if (e.key === "Enter") $("#i-dodaj").click(); };
  $("#i-wzory").onclick = async () => { await api("/api/inspiracje/wzory", { method: "POST", body: {} }); widokInspiracje(); };
  if (d.karty.some(k => k.stan === "pracuje") || w?.stan === "pracuje") timer = setInterval(async () => {
    if (document.activeElement?.tagName === "INPUT") return;
    const n = await api("/api/inspiracje").catch(() => null);
    if (n && (!n.karty.some(k => k.stan === "pracuje") && n.wzory?.stan !== "pracuje")) { clearInterval(timer); widokInspiracje(); }
  }, 4000);
}

function widokInspiracji(k) {
  if (!k) { app.innerHTML = `<h1>Nie ma takiej rolki</h1><a href="#/inspiracje">Wróć</a>`; return; }
  const a = k.analiza || {}, st = k.stat || {}, ai = k.ai || {};
  const zaang = st.view_count ? (((st.like_count || 0) + (st.comment_count || 0)) / st.view_count * 100).toFixed(1).replace(".", ",") + "%" : "–";
  app.innerHTML = `<a class="wstecz" href="#/inspiracje">← Inspiracje</a><h1>${esc(ai.temat || a.autor || "Rolka")}</h1>
  <p class="maly-tekst">${/^https?:/.test(k.zrodlo) ? `<a href="${esc(k.zrodlo)}" target="_blank" rel="noopener">${esc(k.zrodlo)}</a>` : esc(k.zrodlo)} · ${esc(a.autor || "")} ${a.data ? "· " + esc(a.data.replace(/(\d{4})(\d\d)(\d\d)/, "$3.$2.$1")) : ""}</p>
  ${k.stan === "blad" ? `<p class="blad">${esc(k.blad)}</p>` : ""}${k.stan === "pracuje" ? `<p class="maly-tekst"><span class="krecik"></span> ${esc(k.etap || "Analizuję...")}</p>` : ""}
  <div class="dwie"><div class="lewa">
  <section class="karta sek"><div class="liczby"><div><span>Wyświetlenia</span><b>${liczbaK(st.view_count)}</b></div><div><span>Polubienia</span><b>${liczbaK(st.like_count)}</b></div><div><span>Komentarze</span><b>${liczbaK(st.comment_count)}</b></div><div><span>Zaangażowanie</span><b>${zaang}</b></div>
  <div><span>Długość</span><b>${a.dlugosc ? a.dlugosc.toFixed(1).replace(".", ",") + " s" : "–"}</b></div><div><span>Ujęć</span><b>${a.liczba_ujec ?? "–"}${a.sr_ujecia ? ` (śr. ${String(a.sr_ujecia).replace(".", ",")} s)` : ""}</b></div><div><span>Cięć w 0–2 s</span><b>${a.ciecia_2s ?? "–"}</b></div><div><span>Muzyka</span><b>${a.bpm ? Math.round(a.bpm) + " BPM" : "–"}</b></div><div><span>Głośność</span><b>${a.glosnosc_lufs != null ? String(a.glosnosc_lufs).replace(".", ",") + " LUFS" + (Math.abs(a.glosnosc_lufs + 14) > 3 ? " (Instagram: ok. −14)" : "") : "–"}</b></div></div>
  ${a.dlugosc ? `<details style="margin-top:10px"${st.view_count == null ? " open" : ""}><summary class="maly-tekst" style="cursor:pointer">${st.view_count == null ? "Instagram nie podaje wyświetleń bez logowania. Wpisz je z siatki profilu, żeby porównanie wzorów było trafne." : "Popraw liczby ręcznie"}</summary>
  <div class="wiersz" style="margin-top:8px">${[["view_count", "Wyświetlenia"], ["channel_follower_count", "Obserwujący autora"], ["comment_count", "Komentarze"]].map(([x, l]) => `<label class="pole">${l}<input data-l="${x}" inputmode="numeric" value="${st[x] ?? ""}"></label>`).join("")}</div>
  <button class="btn maly" id="i-liczby">Zapisz liczby</button></details>` : ""}</section>
  ${k.ai ? `<section class="karta sek"><h2>Hook <span class="dop">${esc(ai.hook_typ)} · ${ai.ocena_hooka}/10</span></h2><p style="margin:0;font-size:18px;font-weight:700">${esc(ai.hook_tekst || "(bez tekstu)")}</p><p class="maly-tekst">${esc(ai.hook_obraz)}</p></section>
  <section class="karta sek"><h2>Jak jest zrobiona</h2><p class="maly-tekst"><b>Format:</b> ${esc(ai.format)}<br><b>Przebieg:</b> ${esc(ai.struktura)}<br><b>CTA:</b> ${esc(ai.cta)}<br><b>Muzyka:</b> ${esc(ai.muzyka)}</p>
  <b>Grafiki i efekty</b>${lista(ai.grafiki)}<b>Tekst na ekranie</b>${lista(ai.tekst_na_ekranie)}</section>
  <section class="karta sek"><h2>Dlaczego działa</h2>${lista(ai.dlaczego_dziala)}<b>Słabe strony</b>${lista(ai.slabe_strony)}</section>
  <section class="karta sek" style="border-color:var(--tusz)"><h2>Do wzięcia do Twoich rolek</h2>${lista(ai.do_wziecia)}</section>` : k.uwaga ? `<p class="maly-tekst">${esc(k.uwaga)}</p>` : ""}
  ${a.mowa ? `<section class="karta sek"><h2>${a.mowa_pewna ? "Co mówi" : "Słowa z dźwięku <span class=\"dop\">mogą być z piosenki</span>"}</h2><p class="maly-tekst">${esc(a.mowa)}</p></section>` : ""}
  ${a.podpis ? `<section class="karta sek"><h2>Podpis</h2><p class="maly-tekst" style="white-space:pre-wrap">${esc(a.podpis)}</p></section>` : ""}
  <div class="wiersz">${k.ai ? `<a class="btn glowny" href="#/skrypty?insp=${k.id}">Zrób z tego skrypt dla mnie</a>` : ""}<button class="btn" id="i-ponow">Analizuj ponownie</button><button class="btn" id="i-usun">Usuń z bazy</button></div></div>
  <div class="prawa" style="position:static">${a.dlugosc ? `<section class="karta sek"><h2>Rolka</h2><video src="/insp/${k.id}/rolka.mp4" controls playsinline style="width:100%;max-height:520px;background:#000;border-radius:8px"></video></section>
  <section class="karta sek"><h2>Pierwsze 2 sekundy</h2><img src="/insp/${k.id}/hook.jpg" alt="Klatki z pierwszych 2 sekund" style="width:100%"></section>
  <section class="karta sek"><h2>Ujęcia</h2><img src="/insp/${k.id}/ujecia.jpg" alt="Klatka ze środka każdego ujęcia" style="width:100%"></section>` : ""}</div></div>`;
  if ($("#i-liczby")) $("#i-liczby").onclick = async () => {
    const d = {}; $$("[data-l]").forEach(i => d[i.dataset.l] = i.value.replace(/\D/g, ""));
    await api(`/api/inspiracje/${k.id}/liczby`, { method: "POST", body: d }); toast("Zapisane."); widokInspiracje(k.id);
  };
  $("#i-ponow").onclick = async () => { await api(`/api/inspiracje/${k.id}/ponow`, { method: "POST", body: {} }); toast("Analizuję od nowa."); location.hash = "#/inspiracje"; };
  $("#i-usun").onclick = async () => { await api(`/api/inspiracje/${k.id}/usun`, { method: "POST", body: {} }); location.hash = "#/inspiracje"; };
  if (k.stan === "pracuje") timer = setInterval(() => widokInspiracje(k.id), 5000);
}

// ------------------------------------------------------------ style, marka, koszty, system
async function widokStyle() {
  const st = await style();
  app.innerHTML = `<h1>Style</h1><p class="opis">Styl to zestaw czcionek, kolorów i sposobu pokazywania plansz. Wybierasz go przy nowej rolce. Nowe style dodaje silnik (szablony/nakladki.html).</p>
  <div class="style" style="margin-top:18px">${st.map(s => `<div class="karta" style="padding:16px;display:flex;flex-direction:column;gap:8px"><div class="wiersz" style="justify-content:space-between"><b style="font-size:17px">${esc(s.nazwa)}</b><span class="etyk">${esc(s.stan)}</span></div>
    <span style="font-size:13px;line-height:1.5">${esc(s.opis)}</span><div class="liczby"><div><span>Czcionki</span><b>${esc(s.czcionki)}</b></div><div><span>Pasuje do</span><b>${esc(s.pasuje)}</b></div><div><span>Akcent</span><b><span style="display:inline-block;width:14px;height:14px;border-radius:4px;background:${esc(s.akcent)};vertical-align:middle"></span> ${esc(s.akcent)}</b></div></div>
    <a class="btn glowny" href="#/nowa">Użyj w rolce</a></div>`).join("")}</div>`;
}

async function widokMarka() {
  const [mk, lk] = await Promise.all([api("/api/marka"), api("/api/lekcje")]);
  const p = (k, l) => `<label class="pole">${l}<input data-k="${k}" value="${esc(mk[k] || "")}"></label>`;
  app.innerHTML = `<h1>Marka</h1><p class="opis">Wspólne dla wszystkich rolek. Zapisuje się w silniku (marka/marka.json).</p>
  <div class="dwie"><div class="lewa"><section class="karta sek"><div class="wiersz">${p("nazwa", "Nazwa w rogu rolki")}${p("podpis", "Mały podpis pod logo (styl Prezentacja), np. NIERUCHOMOŚCI PREMIUM")}</div>
  <div class="wiersz">${["kolor_akcent", "kolor_ciemny", "kolor_jasny"].map(k => `<label class="pole">${{ kolor_akcent: "Kolor akcentu", kolor_ciemny: "Ciemny", kolor_jasny: "Jasny" }[k]}<input type="color" data-k="${k}" value="${esc(mk[k] || "#C8A46A")}" style="height:42px;padding:2px"></label>`).join("")}</div>
  <div class="wiersz">${p("logo", "Plik logo w folderze marka/ (PNG albo SVG)")}</div><button class="btn glowny" id="zm">Zapisz markę</button></section>
  <section class="karta sek"><h2>Lekcje z poprawek</h2><p class="maly-tekst">Zasady, które silnik stosuje w każdej rolce. Dopisują się, gdy zaznaczysz „zapisz jako lekcję”.</p><pre style="white-space:pre-wrap;font:13px/1.6 Inter,sans-serif;margin:0">${esc(lk.tekst)}</pre></section></div></div>`;
  $("#zm").onclick = async () => { $$("[data-k]").forEach(i => mk[i.dataset.k] = i.value); await api("/api/marka", { method: "PUT", body: mk }); toast("Marka zapisana."); };
}

async function widokKoszty() {
  const k = await api("/api/koszty");
  app.innerHTML = `<h1>Koszty</h1><p class="opis">Transkrypcja i render idą na tym komputerze (0 zł). Modele AI liczą się do limitów Twoich subskrypcji.</p>
  <div class="karta" style="margin-top:18px;overflow-x:auto"><table class="t"><thead><tr><th scope="col" style="width:40%">Rolka</th><th scope="col" style="width:20%">Rodzaj</th><th scope="col" style="width:15%">Render</th><th scope="col" style="width:10%">Poprawki</th><th scope="col" style="width:15%">Model</th></tr></thead>
  <tbody>${k.map(r => `<tr><td><a href="#/rolka/${r.id}">${esc(r.tytul)}</a></td><td>${rodzajN(r)}</td><td>${r.render_s ? Math.round(r.render_s / 60) + " min" : "–"}</td><td>${r.poprawki}</td><td>${esc(r.model)}</td></tr>`).join("") || `<tr><td colspan="5">Brak rolek.</td></tr>`}</tbody></table></div>`;
}

async function widokSystem() {
  const s = await api("/api/system");
  app.innerHTML = `<h1>Stan komputera</h1><p class="opis">Czego Studio potrzebuje do pracy. Brakujące rzeczy zainstaluje Claude, ale dopiero po Twojej zgodzie.</p>
  <div class="karta kontrola" style="margin-top:18px;padding:18px 20px">${s.narzedzia.map(n => `<div><span><b>${esc(n.co)}</b><br><span class="maly-tekst">${esc(n.opis)}</span></span><span class="${n.ok ? "ok" : "nie"}">${n.ok ? "✓ jest" : "brak"}</span></div>`).join("")}</div>
  <p class="maly-tekst" style="margin-top:12px">Rolki zapisuję w: ${esc(s.dane)}</p>
  <div class="karta" style="margin-top:18px;padding:18px 20px;display:flex;flex-direction:column;gap:10px" id="akt">
    <b style="font-size:16px">Aktualizacje</b><span class="maly-tekst">Sprawdzam GitHuba...</span></div>`;
  const w = await api("/api/wersja?sprawdz=1").catch(e => ({ blad: e.message }));
  const box = $("#akt"); if (!box) return;
  if (!w.repo) { box.innerHTML = `<b style="font-size:16px">Aktualizacje</b><span class="maly-tekst">Studio nie jest uruchomione z repozytorium GitHub, więc nie aktualizuje się samo.${w.git ? "" : " Brakuje też programu git."}</span>`; return; }
  box.innerHTML = `<b style="font-size:16px">Aktualizacje</b>
    <div class="liczby"><div><span>Twoja wersja</span><b>${esc(w.wersja)}</b></div>
    <div><span>Na GitHubie</span><b>${w.blad ? "nie wiem" : w.nowsze ? `nowsza o ${w.nowsze} ${w.nowsze === 1 ? "zmianę" : "zmian"}` : "masz najnowszą"}</b></div></div>
    ${w.blad ? `<p class="blad">${esc(w.blad)}</p>` : ""}
    ${(w.zmiany || []).length ? `<ul class="maly-tekst" style="margin:0;padding-left:18px">${w.zmiany.map(z => `<li>${esc(z)}</li>`).join("")}</ul>` : ""}
    <button class="btn ${w.nowsze ? "glowny" : ""}" id="aktualizuj" style="align-self:flex-start" ${w.nowsze ? "" : "disabled"}>Aktualizuj teraz</button>
    <span class="maly-tekst">Studio pobiera też nową wersję samo przy każdym uruchomieniu.</span>`;
  $("#aktualizuj").onclick = async () => {
    const b = $("#aktualizuj"); b.disabled = true; b.textContent = "Aktualizuję...";
    try {
      const r = await api("/api/aktualizuj", { method: "POST", body: "{}" });
      if (!r.zmieniono) { toast("Masz już najnowszą wersję."); return widokSystem(); }
      b.textContent = "Uruchamiam Studio od nowa...";
      for (let i = 0; i < 40; i++) { await new Promise(z => setTimeout(z, 1500)); try { await api("/api/system"); location.reload(); return; } catch { } }
      toast("Studio się nie uruchomiło. Kliknij dwa razy uruchom_studio.bat.");
    } catch (e) {  // komunikat zostaje na ekranie (sam toast znikał po 3 s i nie było widać przyczyny)
      toast(e.message); b.disabled = false; b.textContent = "Spróbuj ponownie";
      let p_ = $("#akt-blad"); if (!p_) { p_ = document.createElement("p"); p_.id = "akt-blad"; p_.className = "blad"; b.after(p_); }
      p_.textContent = "Aktualizacja się nie udała: " + e.message;
    }
  };
}

// kropka przy ikonie komputera, gdy na GitHubie jest nowsza wersja (sprawdzam raz po starcie)
api("/api/wersja?sprawdz=1").then(w => { const ik = $('.ik[data-tab="system"]'); if (ik) { ik.title = `Stan komputera · wersja ${w.wersja || "?"}`; if (w.nowsze) ik.classList.add("nowa-wersja"); } }).catch(() => { });

trasa();
