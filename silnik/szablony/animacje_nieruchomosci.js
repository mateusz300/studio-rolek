// Animacje „nieruchomości i budowa” rysowane w SVG, w kolorach marki. Każda zależy tylko od czasu,
// więc render klatka po klatce jest powtarzalny. Użycie: pole "animacja": "klucz" w naklejce, karcie_info
// albo osobna plansza {"typ": "animacja", "animacja": "dom_buduje", "miejsce": "gora_prawo"}.
// Funkcja dostaje p (0..1, wejście ok. 1,2 s) i t (sekundy od pojawienia się, do pętli „życia”).
(function () {
  const ogr = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
  const eo = x => 1 - Math.pow(1 - ogr(x), 3);
  const eb = x => { x = ogr(x); const c = 1.70158; return 1 + (c + 1) * Math.pow(x - 1, 3) + c * Math.pow(x - 1, 2); };
  const f = (p, a, b) => ogr((p - a) / (b - a));  // faza wewnątrz wejścia
  const K = () => getComputedStyle(document.documentElement);
  const kol = () => { const s = K(); return { ak: s.getPropertyValue("--akcent").trim() || "#C8A46A", ci: s.getPropertyValue("--ciemny").trim() || "#1C1C1A", ja: "#FFFFFF" }; };
  const svg = body => `<svg viewBox="0 0 200 200" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg" style="overflow:visible">${body}</svg>`;
  const kreska = (d, p, c, w = 8, extra = "") => `<path d="${d}" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round" pathLength="1" stroke-dasharray="1" stroke-dashoffset="${1 - ogr(p)}" ${extra}/>`;

  const A = {
    // Klucz wjeżdża do zamka, obraca się, zamek błyska.
    klucz(p, t) {
      const { ak, ci, ja } = kol(), wj = eo(f(p, 0, .5)), ob = eb(f(p, .5, .85)) * 90, bl = f(p, .8, 1);
      return svg(`<rect x="118" y="58" width="58" height="84" rx="14" fill="${ci}"/><circle cx="147" cy="92" r="9" fill="${ak}"/><rect x="143" y="96" width="8" height="22" rx="3" fill="${ak}"/>
        <g transform="translate(${-70 + wj * 70} 0) rotate(${ob} 147 100)"><circle cx="48" cy="100" r="30" fill="none" stroke="${ak}" stroke-width="14"/>
        <rect x="74" y="93" width="76" height="14" rx="7" fill="${ak}"/><rect x="118" y="105" width="10" height="16" rx="3" fill="${ak}"/><rect x="134" y="105" width="8" height="12" rx="3" fill="${ak}"/></g>
        ${[0, 1, 2, 3, 4, 5].map(i => { const a = i * 60 * Math.PI / 180, r1 = 52 + bl * 10, r2 = 62 + bl * 26; return bl > 0 && bl < 1 ? `<line x1="${147 + Math.cos(a) * r1}" y1="${100 + Math.sin(a) * r1}" x2="${147 + Math.cos(a) * r2}" y2="${100 + Math.sin(a) * r2}" stroke="${ak}" stroke-width="6" stroke-linecap="round" opacity="${1 - bl}"/>` : ""; }).join("")}`);
    },
    // Kartka kalendarza odrywa się i odlatuje, pod spodem nowa data.
    kalendarz(p, t, el) {
      const { ak, ci, ja } = kol(), od = eo(f(p, .35, .9)), d1 = el?.od_dnia ?? 14, d2 = el?.dzien ?? d1 + 7;
      const kart = (d, extra) => `<g ${extra}><rect x="40" y="52" width="120" height="118" rx="16" fill="${ja}" stroke="${ci}" stroke-width="6"/><rect x="40" y="52" width="120" height="34" rx="16" fill="${ak}"/><rect x="40" y="72" width="120" height="14" fill="${ak}"/>
        <text x="100" y="146" text-anchor="middle" font-family="Anton, Inter, sans-serif" font-size="58" fill="${ci}">${d}</text></g>`;
      return svg(`<rect x="66" y="38" width="10" height="28" rx="5" fill="${ci}"/><rect x="124" y="38" width="10" height="28" rx="5" fill="${ci}"/>${kart(d2, "")}
        ${od < 1 ? kart(d1, `transform="translate(${od * 120} ${-od * 60 + od * od * 160}) rotate(${od * 50} 100 110)" opacity="${1 - od * .8}"`) : ""}`);
    },
    // Rzut mieszkania: ściany rysują się kreską, potem drzwi i podpisy pomieszczeń.
    rzut(p, t) {
      const { ak, ci, ja } = kol(), s = f(p, 0, .7), d = f(p, .6, 1);
      return svg(`<rect x="22" y="30" width="156" height="140" rx="10" fill="${ja}" opacity=".92"/>
        ${kreska("M30 38 H170 V162 H30 Z", s, ci, 7)}${kreska("M100 38 V100 M30 100 H128 M128 100 V162", f(p, .25, .85), ci, 5)}
        ${kreska("M100 100 A 22 22 0 0 1 122 78", d, ak, 4)}${kreska("M58 100 A 18 18 0 0 0 40 118", d, ak, 4)}
        <g font-family="Inter, sans-serif" font-weight="700" font-size="15" fill="${ak}" opacity="${d}"><text x="45" y="74">salon</text><text x="112" y="74">kuchnia</text><text x="48" y="140">sypialnia</text><text x="136" y="138">ł.</text></g>`);
    },
    // Dom rośnie: fundament, ściany od dołu, dach spada, okna się zapalają.
    dom_buduje(p, t) {
      const { ak, ci, ja } = kol(), sc = eo(f(p, .1, .55)), da = eb(f(p, .45, .8)), ok = f(p, .75, 1), mig = .75 + .25 * Math.sin(t * 5);
      return svg(`<rect x="30" y="164" width="140" height="10" rx="5" fill="${ci}" transform="scale(${eo(f(p, 0, .15))} 1)" transform-origin="100 169"/>
        <rect x="48" y="${164 - 78 * sc}" width="104" height="${78 * sc}" fill="${ja}" stroke="${ci}" stroke-width="6"/>
        <path d="M36 92 L100 40 L164 92 Z" fill="${ak}" stroke="${ci}" stroke-width="6" stroke-linejoin="round" transform="translate(0 ${-90 * (1 - da)})" opacity="${da > 0 ? 1 : 0}"/>
        <rect x="88" y="124" width="24" height="40" rx="3" fill="${ci}" opacity="${sc > .9 ? 1 : 0}"/>
        <rect x="60" y="104" width="20" height="20" rx="3" fill="${ok > 0 ? ak : ci}" opacity="${ok * mig}"/><rect x="120" y="104" width="20" height="20" rx="3" fill="${ak}" opacity="${f(p, .85, 1) * mig}"/>`);
    },
    // Dźwig: ramię się obraca, hak opuszcza blok na budynek.
    dzwig(p, t) {
      const { ak, ci, ja } = kol(), r = Math.sin(t * 1.2) * 4, op = eo(f(p, .3, .9)), lina = 24 + op * 70;
      return svg(`<rect x="44" y="40" width="12" height="134" fill="${ak}"/>${[0, 1, 2, 3, 4, 5].map(i => `<path d="M44 ${48 + i * 21} L56 ${66 + i * 21}" stroke="${ci}" stroke-width="3"/>`).join("")}
        <g transform="rotate(${r} 50 44)"><rect x="20" y="36" width="160" height="10" fill="${ak}"/><rect x="20" y="30" width="24" height="22" fill="${ci}"/>
        <line x1="150" y1="46" x2="150" y2="${46 + lina}" stroke="${ci}" stroke-width="3"/><rect x="134" y="${46 + lina}" width="32" height="20" rx="3" fill="${ci}"/></g>
        <rect x="112" y="${166 - 0}" width="76" height="8" fill="${ci}"/><rect x="118" y="134" width="64" height="32" fill="${ja}" stroke="${ci}" stroke-width="5"/>`);
    },
    // Miarka wysuwa się, a licznik nabija metraż (pole "metraz": 62).
    metraz(p, t, el) {
      const { ak, ci, ja } = kol(), w = eo(f(p, .15, .9)), m = Math.round((el?.metraz ?? 60) * w);
      return svg(`<rect x="22" y="96" width="${16 + 150 * w}" height="30" rx="4" fill="${ak}"/>${Array.from({ length: Math.floor(15 * w) }, (_, i) => `<line x1="${40 + i * 10}" y1="96" x2="${40 + i * 10}" y2="${i % 5 ? 106 : 114}" stroke="${ci}" stroke-width="2"/>`).join("")}
        <rect x="10" y="84" width="54" height="54" rx="12" fill="${ci}"/><circle cx="37" cy="111" r="10" fill="${ak}"/>
        <text x="${110}" y="76" text-anchor="middle" font-family="Anton, Inter, sans-serif" font-size="50" fill="${ci}" stroke="${ja}" stroke-width="6" paint-order="stroke">${m} m²</text>`);
    },
    // Pinezka spada z odbiciem, pod nią rozchodzą się fale.
    lokalizacja(p, t) {
      const { ak, ci, ja } = kol(), s = eb(f(p, 0, .6)), fala = (t % 1.4) / 1.4;
      return svg(`<ellipse cx="100" cy="170" rx="${26 + fala * 50}" ry="${8 + fala * 14}" fill="none" stroke="${ak}" stroke-width="5" opacity="${(1 - fala) * ogr(p * 2)}"/>
        <ellipse cx="100" cy="170" rx="24" ry="7" fill="${ci}" opacity=".25"/>
        <g transform="translate(0 ${-110 * (1 - s)})"><path d="M100 168 C 92 144 58 120 58 86 A 42 42 0 1 1 142 86 C 142 120 108 144 100 168 Z" fill="${ak}" stroke="${ci}" stroke-width="6"/><circle cx="100" cy="86" r="16" fill="${ja}"/></g>`);
    },
    // Dokument, na którym rysuje się podpis, a długopis przesuwa się z kreską.
    podpis_umowy(p, t) {
      const { ak, ci, ja } = kol(), s = f(p, .25, .95), x = 50 + s * 100;
      return svg(`<rect x="36" y="24" width="128" height="156" rx="10" fill="${ja}" stroke="${ci}" stroke-width="6"/>${[0, 1, 2, 3].map(i => `<rect x="54" y="${48 + i * 18}" width="${i === 3 ? 56 : 92}" height="7" rx="3" fill="${ci}" opacity=".3"/>`).join("")}
        <line x1="50" y1="152" x2="150" y2="152" stroke="${ci}" stroke-width="3" opacity=".5"/>${kreska("M52 146 C 62 120 70 156 80 136 S 98 120 102 144 S 124 128 130 140 S 142 146 150 132", s, ak, 5)}
        <g transform="translate(${x - 150} ${-20 + Math.sin(s * 18) * 5}) rotate(30 150 130)" opacity="${s > 0 && s < 1 ? 1 : 0}"><rect x="146" y="70" width="10" height="64" rx="4" fill="${ci}"/><path d="M146 134 L151 146 L156 134 Z" fill="${ak}"/></g>`);
    },
    // Drzwi się otwierają, ze środka wylewa się światło.
    drzwi(p, t) {
      const { ak, ci, ja } = kol(), o = eo(f(p, .2, .9));
      return svg(`<rect x="56" y="24" width="88" height="150" rx="6" fill="${ak}" opacity="${.25 + .55 * o}"/><rect x="50" y="18" width="100" height="160" rx="8" fill="none" stroke="${ci}" stroke-width="8"/>
        <path d="M56 24 L${56 + 88 * (1 - o * .75)} ${24 + o * 10} L${56 + 88 * (1 - o * .75)} ${174 - o * 10} L56 174 Z" fill="${ci}"/>
        <circle cx="${56 + 76 * (1 - o * .75)}" cy="100" r="5" fill="${ak}"/>`);
    },
    // Słupki wykresu rosną, strzałka trendu wystrzela w górę (pole "w_dol": true odwraca).
    wykres_cen(p, t, el) {
      const { ak, ci, ja } = kol(), dol = el?.w_dol, h = [40, 62, 88, 120], g = i => eb(f(p, i * .12, .45 + i * .12)), s = f(p, .55, 1);
      const hh = dol ? [...h].reverse() : h;
      return svg(`<line x1="26" y1="172" x2="178" y2="172" stroke="${ci}" stroke-width="5" stroke-linecap="round"/>
        ${hh.map((v, i) => `<rect x="${36 + i * 36}" y="${172 - v * g(i)}" width="26" height="${v * g(i)}" rx="4" fill="${i === 3 && !dol || i === 0 && dol ? ak : ci}" opacity="${i === 3 || dol && i === 0 ? 1 : .55}"/>`).join("")}
        ${kreska(dol ? "M40 50 L90 90 L120 80 L172 130" : "M40 140 L90 100 L120 110 L172 46", s, ak, 7)}
        ${s >= 1 ? `<path d="${dol ? "M172 130 l-22 -2 l14 -16 Z" : "M172 46 l-22 2 l14 16 Z"}" fill="${ak}" stroke="${ak}" stroke-width="6" stroke-linejoin="round"/>` : ""}`);
    },
    // Pieczątka „SPRZEDANE” uderza z obrotem (pole "tekst" zmienia napis, np. „ZAREZERWOWANE”).
    sprzedane(p, t, el) {
      const { ak, ci, ja } = kol(), s = f(p, .1, .45), sk = s < 1 ? 2.4 - 1.4 * eo(s) : 1, dr = s >= 1 ? Math.max(0, 1 - (p - .45) * 6) : 0, tx = (el?.tekst_pieczatki || "SPRZEDANE").toUpperCase();
      const fs = Math.min(44, 300 / tx.length);
      return svg(`<g transform="translate(${Math.sin(p * 90) * 3 * dr} 0) rotate(-14 100 100) scale(${sk})" transform-origin="100 100" opacity="${ogr(s * 3)}">
        <rect x="8" y="64" width="184" height="72" rx="10" fill="${ja}" fill-opacity=".85" stroke="#D6403A" stroke-width="9"/><rect x="18" y="74" width="164" height="52" rx="5" fill="none" stroke="#D6403A" stroke-width="3"/>
        <text x="100" y="${100 + fs * .36}" text-anchor="middle" font-family="Anton, Inter, sans-serif" font-size="${fs}" fill="#D6403A" letter-spacing="2">${tx}</text></g>`);
    },
    // Procent kredytu: znak % podskakuje, monety spadają.
    kredyt(p, t) {
      const { ak, ci, ja } = kol(), s = eb(f(p, 0, .5)), sk = 1 + Math.abs(Math.sin(t * 3)) * .06;
      return svg(`${[0, 1, 2].map(i => { const q = f(p, .3 + i * .15, .75 + i * .12); return `<g transform="translate(${46 + i * 54} ${-60 + eo(q) * (150 - i * 12)})" opacity="${q > 0 ? 1 : 0}"><ellipse cx="0" cy="0" rx="20" ry="9" fill="${ak}" stroke="${ci}" stroke-width="4"/></g>`; }).join("")}
        <g transform="translate(100 92) scale(${s * sk}) translate(-100 -92)"><circle cx="100" cy="92" r="58" fill="${ak}" stroke="${ci}" stroke-width="6"/>
        <text x="100" y="116" text-anchor="middle" font-family="Anton, Inter, sans-serif" font-size="72" fill="${ci}">%</text></g>`);
    },
    // Okno ze słońcem, które wschodzi i rozświetla wnętrze (nasłonecznienie, widok).
    slonce_w_oknie(p, t) {
      const { ak, ci, ja } = kol(), w = eo(f(p, .15, .9)), obr = t * 30;
      return svg(`<rect x="34" y="30" width="132" height="140" rx="8" fill="#BFE3F5"/><clipPath id="okn"><rect x="34" y="30" width="132" height="140" rx="8"/></clipPath>
        <g clip-path="url(#okn)"><g transform="translate(100 ${170 - 92 * w}) rotate(${obr})">${Array.from({ length: 10 }, (_, i) => `<rect x="-3" y="-52" width="6" height="16" rx="3" fill="#F5B62E" transform="rotate(${i * 36})"/>`).join("")}<circle r="28" fill="#F5B62E"/></g>
        <rect x="34" y="${150}" width="132" height="20" fill="${ak}" opacity=".6"/></g>
        <rect x="34" y="30" width="132" height="140" rx="8" fill="none" stroke="${ci}" stroke-width="8"/><line x1="100" y1="30" x2="100" y2="170" stroke="${ci}" stroke-width="6"/><line x1="34" y1="96" x2="166" y2="96" stroke="${ci}" stroke-width="6"/>`);
    },
    // Lupa przesuwa się nad domem i zatrzymuje z błyskiem (szukanie mieszkania, okazja).
    szukam_domu(p, t) {
      const { ak, ci, ja } = kol(), x = 60 + Math.sin(f(p, 0, .8) * Math.PI * 1.5) * 50, bl = f(p, .8, 1);
      return svg(`<path d="M50 150 V104 L100 66 L150 104 V150 Z" fill="${ja}" stroke="${ci}" stroke-width="6" stroke-linejoin="round"/><rect x="88" y="118" width="24" height="32" fill="${ak}"/>
        <g transform="translate(${x - 100} 0)"><circle cx="100" cy="96" r="34" fill="${ja}" fill-opacity=".35" stroke="${ci}" stroke-width="9"/><line x1="124" y1="120" x2="154" y2="150" stroke="${ci}" stroke-width="13" stroke-linecap="round"/>
        ${bl > 0 ? `<path d="M${100 - 12 * bl} 82 l6 6 M88 96 h-8" stroke="${ja}" stroke-width="5" stroke-linecap="round" opacity="${1 - bl * .3}"/>` : ""}</g>`);
    },
    // Przeprowadzka: karton podskakuje, wyskakują z niego serduszka (nowy dom).
    przeprowadzka_karton(p, t) {
      const { ak, ci, ja } = kol(), s = eb(f(p, 0, .5)), sk = Math.abs(Math.sin(t * 4)) * 6;
      return svg(`${[0, 1, 2].map(i => { const q = ((t * .8 + i / 3) % 1); return p > .5 ? `<path d="M0 6 C -12 -6 -6 -16 0 -8 C 6 -16 12 -6 0 6 Z" fill="${ak}" transform="translate(${70 + i * 30} ${80 - q * 70}) scale(${1.6 - q * .6})" opacity="${1 - q}"/>` : ""; }).join("")}
        <g transform="translate(0 ${-sk}) scale(${s})" transform-origin="100 170"><rect x="44" y="96" width="112" height="74" rx="4" fill="#C9965C" stroke="${ci}" stroke-width="6"/>
        <path d="M44 96 L30 76 L90 76 L100 96 M156 96 L170 76 L110 76 L100 96" fill="#B07E48" stroke="${ci}" stroke-width="6" stroke-linejoin="round"/><rect x="82" y="96" width="36" height="14" fill="${ak}" opacity=".8"/></g>`);
    },
  };
  window.ANIMACJE = A;
  // Rysuje animację „nazwa” w kontenerze dla chwili t (sekundy od pojawienia się elementu).
  window.rysujAnimacje = function (kontener, nazwa, t, el) {
    const fn = A[nazwa];
    if (!fn || !kontener) return false;
    kontener.innerHTML = fn(ogr(t / 1.2), Math.max(0, t), el);
    return true;
  };
})();
