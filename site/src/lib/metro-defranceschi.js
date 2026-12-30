/* The Defranceschi-specific half of the "family places as a metro map" prototype (30 December 2026).

   It turns this archive's own files into the small JSON contract that lib/metro-render.js draws
   (the contract is written at the top of that file). Nothing here is drawn, and nothing in
   data/ or src/data/ is written: it only READS data/tree-page/tree.json (the drawn, dead people of the
   Roots & Routes build), data/tree-page/atlas-data.json (the Record Atlas slice: regions, regimes),
   data/tree-page/place_map.json, roster.json (the grade of each person's row), rivers.json /
   family-lines.json / direct-line.json (the archive's own names for its families), and
   reconcile.json (where the family tree and the archive disagree).

   WHAT A LINE IS HERE. A descent chain, followed through FATHERS (the surname line): every dead,
   drawn person is placed in the chain of his or her father; a child with no father drawn follows the
   mother's husband, else the mother; a wife with no parents drawn is carried in her husband's chain;
   a root is a person with nobody above them. A daughter stays in her father's chain (her birth is a
   place of the family); the children she bore have their father's. Where a child's father is in one
   chain and the mother in another, that is a MARRIAGE BETWEEN TWO LINES, and where both lines are
   drawn in the same row at the time it is an interchange. A chain is drawn when it holds enough
   people with a year and a place (MIN_PLACED, below); the rest are listed as not drawn.

   WHAT A ROW IS. A region of the Record Atlas, grouped (BANDS below); the regimes of its eras are the
   coloured strip at the head of the row (the same eras the person pages' "At the time" notes use).

   WHAT A STATION IS. A place at the first year a line is documented there. Its people are the dead
   people whose birth, death or recorded move is at that place in that line. Names go only into the
   click panel and the list view, and only for people who pass NAMED_OK (born 1900 or earlier; a
   birth after 1850 needs a recorded death). Nobody living is in tree.json's `people` as a drawn
   person; the 121 living rows (name and relationship only) are used for ONE thing, whether a line has a
   living descendant (a boolean, no name, no place), and that boolean is switched by RUN_TO_TODAY. */

/* ---------- the rules, in one place ---------- */
export const MIN_PLACED = 8;        /* a line is drawn when at least this many of its people have a birth year and a place */
export const MIN_SPAN = 25;         /* ...and its documented years span at least this many */
export const NAMED_BORN_MAX = 1900; /* nobody born later is ever NAMED on this page */
export const NAMED_UNDATED_DEATH_MAX = 1850; /* born after this with no recorded death: not named */
export const MAP_MIN_PEOPLE = 2;   /* a branch row is drawn on the map when at least this many people are recorded in it (or it is overseas, or spans 15 years) */
export const RUN_GAP = 90;          /* a gap longer than this between two documented years in a row ends the run */
export const RUN_TO_TODAY = true;   /* draw a faint "to today" tail on a line that has a living descendant in the tree (a boolean, nobody named) */
export const NOW_YEAR = 2027;
export const RECENT_CUT = 2000;    /* no station or run is drawn from an event after this year: the people of those years have children and grandchildren who are alive */

/* sources of a roster row that are a document, read or recorded: a SOLID line. Everything else (a family tree, an index entry, a chart or pedigree, a namesake, a local-history page) is a lead: DOTTED. */
const SOLID_SRC = new Set(["read", "register", "burial", "grave", "household", "line", "oesta", "press", "paper", "gazette", "life", "eleven"]);
const SRC_WORDS = {
  read: "read off the register", register: "read from a register", burial: "a parish burial entry", grave: "a headstone",
  household: "a household reconstructed from register entries", line: "the archive's direct-line chart, with register entries",
  oesta: "the Austrian State Archives", press: "a newspaper", paper: "a newspaper", gazette: "a gazette", life: "a biography",
  eleven: "the Eleven of Gračišće (a family album)", myheritage: "the family tree only", record: "an index entry only (not read on the page)",
  index: "an index entry only (not read on the page)", chart: "a family chart", golo: "the Gologorica pedigree", namesake: "a namesake page", local: "a local-history page",
};

/* region of the Record Atlas -> row. The first match wins. */
const BANDS = [
  { id: "friuli", label: "Carnia, Friuli & Veneto", sub: "Mione, Lestans, the Venetian mainland", era: "carnia", regions: ["carnia", "friuli-gorizia", "veneto", "lombardy", "lombardy-east"] },
  { id: "trentino", label: "Trentino", sub: "Telve, Laives, Fiera di Primiero", era: "trentino", regions: ["trentino"] },
  { id: "istria-c", label: "Central Istria", sub: "Gologorica, Svetvinčenat, Gračišće, Pazin", era: "istria-central", regions: ["istria-central"] },
  { id: "istria-w", label: "Western Istria", sub: "Poreč, Kaštelir, Vižinada", era: "istria-west", regions: ["istria-west"] },
  { id: "istria-s", label: "Southern Istria", sub: "Vodnjan, Pula, Ližnjan, Pomer", era: "istria-south", regions: ["istria-south"] },
  { id: "kvarner", label: "Kvarner & the Littoral", sub: "Rijeka, Crikvenica, Bakar, Senj", era: "kvarner", regions: ["kvarner", "kastav-liburnia-karst", "senj-vinodol-coast", "vojna-krajina", "gorski-kotar"] },
  { id: "dalmatia", label: "Dalmatia", sub: "Omiš, Split, Imotski", era: "dalmatia", regions: ["dalmatia", "ragusa"] },
  { id: "europe", label: "Elsewhere in Europe", sub: "Trieste, Zagreb, Germany, Portugal, Switzerland…", era: null, regions: ["carniola", "civil-croatia", "baden-wurttemberg", "portugal", "swiss-ticino", "lazio", "apulia", "serbia", "liguria", "tuscany-arno", "romagna-legations", "sardinia", "saxony-thuringia"], abroad: true, fallback: "europe" },
  { id: "n-america", label: "North America", sub: "United States, Canada, the Caribbean", era: null, regions: [], abroad: true, overseas: true, country: ["United States of America", "Canada", "Cuba", "Puerto Rico", "Mexico"] },
  { id: "s-america", label: "South America", sub: "Argentina, Brazil", era: null, regions: ["santafe", "rio-grande-do-sul"], abroad: true, overseas: true, country: ["Argentina", "Brazil", "Uruguay", "Chile", "Venezuela"] },
  { id: "australia", label: "Australia", sub: "Victoria, Queensland, South Australia, NSW", era: null, regions: [], abroad: true, overseas: true, country: ["Australia"] },
  { id: "africa", label: "Southern Africa", sub: "Johannesburg, Harare", era: null, regions: ["transvaal"], abroad: true, overseas: true, country: ["South Africa", "Zimbabwe"] },
];

/* a hue for each origin row; a line takes a shade of its origin row's hue, so a family of lines reads as a family */
const HUES = { friuli: 24, trentino: 275, "istria-c": 43, "istria-w": 78, "istria-s": 168, kvarner: 212, dalmatia: 350, europe: 255, "n-america": 140, "s-america": 120, australia: 190, africa: 300 };

const fold = (s) => String(s || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]/g, "");
const yr = (n) => (Number.isFinite(n) ? n : null);

function hsl2hex(h, s, l) {
  s /= 100; l /= 100;
  const k = (n) => (n + h / 30) % 12, a = s * Math.min(l, 1 - l);
  const f = (n) => l - a * Math.max(-1, Math.min(k(n) - 3, Math.min(9 - k(n), 1)));
  return "#" + [f(0), f(8), f(4)].map((v) => Math.round(v * 255).toString(16).padStart(2, "0")).join("");
}

/* ------------------------------------------------------------------------------------------------ */
export function buildModel({ tree, roster, atlas, placeMap, rivers, familyLines, directLine, reconcile, links }) {
  const L = links || {};
  const personHref = L.person || ((id) => `/person/${id}/`);
  const rosterBy = new Map((roster.rows || []).filter((r) => r.pid).map((r) => [r.pid, r]));
  const atlasPlace = new Map((atlas.places || []).map((p) => [p.n, p]));
  const people = tree.people;
  const dead = new Map(people.filter((p) => !p.living && !p.placeholder).map((p) => [p.id, p]));
  const livingRows = people.filter((p) => p.living);
  const report = { drawnDead: dead.size, livingRowsInTree: livingRows.length, livingWithheldByBuild: 0, notNamedByRule: 0 };

  /* -- band of a place -- */
  const bandById = new Map(BANDS.map((b) => [b.id, b]));
  const bandOfCache = new Map();
  function bandOf(place) {
    if (bandOfCache.has(place)) return bandOfCache.get(place);
    const ap = atlasPlace.get(place), pm = placeMap[place];
    let id = null;
    if (ap && ap.reg) { const b = BANDS.find((x) => x.regions.includes(ap.reg)); if (b) id = b.id; }
    if (!id && pm) { const b = BANDS.find((x) => x.country && x.country.includes(pm.country)); if (b) id = b.id; }
    if (!id && pm && pm.iso && !["HR", "IT", "SI"].includes(pm.iso)) id = "europe";
    if (!id) id = ap ? "europe" : null;
    bandOfCache.set(place, id);
    return id;
  }

  /* -- chains (lines) -- */
  const parentOf = (p) => {
    if (p.father && dead.has(p.father)) return p.father;
    if (p.mother && dead.has(p.mother)) {
      const m = dead.get(p.mother);
      const husbands = (m.spouse || []).filter((s) => dead.has(s) && dead.get(s).sex === "m");
      if (!p.father && husbands.length === 1) return husbands[0];
      return p.mother;
    }
    if (p.sex === "f") {
      const hs = (p.spouse || []).filter((s) => dead.has(s) && dead.get(s).sex === "m");
      if (hs.length === 1 && !p.father) return hs[0];
    }
    return null;
  };
  const rootMemo = new Map();
  function rootOf(id) {
    if (rootMemo.has(id)) return rootMemo.get(id);
    const seen = [];
    let x = id, res;
    for (;;) {
      if (rootMemo.has(x)) { res = rootMemo.get(x); break; }
      if (seen.includes(x)) { res = x; break; }
      seen.push(x);
      const n = parentOf(dead.get(x));
      if (!n || n === x) { res = x; break; }
      x = n;
    }
    for (const s of seen) rootMemo.set(s, res);
    return res;
  }
  const chains = new Map();
  for (const id of dead.keys()) { const r = rootOf(id); if (!chains.has(r)) chains.set(r, []); chains.get(r).push(id); }
  const lineOfPerson = new Map();

  /* -- events of a person -- */
  const kindOf = (p) => (SOLID_SRC.has((rosterBy.get(p.id) || {}).src) ? "record" : "lead");
  const rowOf = (p) => rosterBy.get(p.id) || {};
  function eventsOf(p) {
    /* conservative cut: someone born after NAMED_BORN_MAX gives the map a date or a place only when a death year was read (not estimated) and is no later than RECENT_CUT */
    if (p.by > NAMED_BORN_MAX && (p.dye || yr(p.dy) == null || p.dy > RECENT_CUT)) return [];
    const ev = [], k = kindOf(p), row = rowOf(p), mv = new Map((row.moves || []).map((m) => [fold(m.place), m]));
    if (p.bp && yr(p.by) != null) ev.push({ y: p.by, est: !!p.bye, place: p.bp, what: "born", kind: k, estPlace: !!p.bpe });
    if (p.dp && yr(p.dy) != null && !p.dye) ev.push({ y: p.dy, est: false, place: p.dp, what: "died", kind: k });
    for (const s of p.route || []) {
      const [place, y, est] = s;
      if (!place || y == null) continue;
      const m = mv.get(fold(place)) || [...mv.entries()].find(([f]) => fold(place).startsWith(f) || f.startsWith(fold(place)));
      const g = m ? (Array.isArray(m) ? m[1].g : m.g) : null;
      ev.push({ y, est: !!est, place, what: "moved to", kind: g === "doc" ? "record" : g ? "lead" : k });
    }
    return ev.filter((e) => e.y <= RECENT_CUT);
  }

  /* -- which lines are drawn -- */
  const lines = [];
  const notDrawn = [];
  for (const [root, ids] of chains) {
    const ps = ids.map((i) => dead.get(i));
    const placed = ps.filter((p) => p.bp && yr(p.by) != null && bandOf(p.bp));
    const ys = placed.map((p) => p.by);
    const span = ys.length ? Math.max(...ys) - Math.min(...ys) : 0;
    const info = { root, n: ps.length, placed: placed.length, span };
    if (placed.length >= MIN_PLACED && span >= MIN_SPAN) lines.push({ root, ids, ps, info });
    else notDrawn.push(info);
  }

  /* -- names -- */
  const namedOK = (p) => p.by <= NAMED_BORN_MAX && (p.by <= NAMED_UNDATED_DEATH_MAX || (!p.dye && p.dy != null));
  const shortPlace = (s) => String(s).split(",")[0].trim();
  const lifeText = (p) => `b. ${p.by}${p.bye ? " (est.)" : ""}` + (p.dy != null && !p.dye ? `, d. ${p.dy}` : ", death date not read");
  const fullName = (p) => [p.given, p.sur].filter(Boolean).join(" ").replace(/\s+/g, " ").trim();
  const sx = (v) => String(v || "").replace(/\s+/g, " ").trim();

  /* anchors: the archive's own names for its families */
  const anchors = new Map();
  for (const l of (rivers && rivers.lanes) || []) for (const n of l.nodes || []) if (n && typeof n === "object" && !Array.isArray(n) && n.person) anchors.set(n.person, { label: l.label, href: l.href });
  for (const f of (familyLines && familyLines.families) || []) for (const c of f.cards || []) if (c.person) anchors.set(c.person, { label: f.title, href: f.page });
  for (const p of [...((directLine && directLine.people) || []), ...((directLine && directLine.partners) || [])]) if (dead.has(p.slug)) anchors.set(p.slug, { label: "the archive's direct line", href: "/direct-line/" });

  const results = [];
  for (const ln of lines) {
    const { ps } = ln;
    for (const p of ps) lineOfPerson.set(p.id, ln);
  }

  for (const ln of lines) {
    const ev = [];
    for (const p of ln.ps) for (const e of eventsOf(p)) { const b = bandOf(e.place); if (b) ev.push({ ...e, band: b, pid: p.id }); }
    ev.sort((a, b) => a.y - b.y);
    ln.ev = ev;
    ln.first = ev[0];
    ln.last = ev[ev.length - 1];
    const males = ln.ps.filter((p) => p.sex === "m" && p.sur);
    const pool = males.length ? males : ln.ps.filter((p) => p.sur);
    const count = new Map();
    for (const p of pool) { const f = fold(p.sur); if (!count.has(f)) count.set(f, { n: 0, forms: new Map() }); const c = count.get(f); c.n++; c.forms.set(sx(p.sur), (c.forms.get(sx(p.sur)) || 0) + 1); }
    const best = [...count.values()].sort((a, b) => b.n - a.n)[0];
    ln.sur = best ? [...best.forms.entries()].sort((a, b) => b[1] - a[1])[0][0] : sx(dead.get(ln.root).sur || dead.get(ln.root).given);
    ln.origin = ln.first ? ln.first.place : "?";
    ln.anchor = ln.ids.map((i) => anchors.get(i)).find(Boolean) || null;
    ln.direct = ln.ids.some((i) => (anchors.get(i) || {}).label === "the archive's direct line");
  }

  /* -- living descendants of a line: a boolean only -- */
  const idToLine = (id) => (lineOfPerson.get(id) || null);
  for (const lv of livingRows) {
    for (const par of [lv.father, lv.mother]) { const ln = idToLine(par); if (ln) ln.ongoing = true; }
  }

  /* -- stable, unique names: "Surname · Place", with the first year added where two lines would read alike.
        The tag at the end of a line says the place (and the year where a place has two lines) and the surname only when it is not a form of the one the archive studies -- */
  const FRANC = /franc[eh]sc|francesk|franceski|franchesk/;
  const nameCount = new Map(), placeCount = new Map();
  for (const ln of lines) { ln.base = `${ln.sur} · ${ln.origin}`; nameCount.set(ln.base, (nameCount.get(ln.base) || 0) + 1); placeCount.set(ln.origin, (placeCount.get(ln.origin) || 0) + 1); }
  lines.sort((a, b) => a.first.y - b.first.y || a.root.localeCompare(b.root));
  const seen = new Map(), seenTag = new Map();
  for (const ln of lines) {
    const yrs = `${ln.first.est ? "c. " : ""}${ln.first.y}`;
    let nm = ln.base;
    if (nameCount.get(ln.base) > 1) nm = `${ln.base} · ${yrs}`;
    const k = (seen.get(nm) || 0) + 1; seen.set(nm, k);
    ln.name = k > 1 ? `${nm} (${String.fromCharCode(96 + k)})` : nm;
    let tg = (FRANC.test(fold(ln.sur)) ? "" : `${ln.sur} · `) + ln.origin;
    if (placeCount.get(ln.origin) > 1) tg += ` ${yrs}`;
    const kt = (seenTag.get(tg) || 0) + 1; seenTag.set(tg, kt);
    ln.tag = kt > 1 ? `${tg} (${String.fromCharCode(96 + kt)})` : tg;
  }

  /* -- colour per line: hue from the origin row, shade by order within the row -- */
  const perBand = new Map();
  for (const ln of lines) {
    const b = ln.first.band; const k = perBand.get(b) || 0; perBand.set(b, k + 1);
    const hue = HUES[b] ?? 210, step = k % 5;
    ln.hue = hue; ln.k = k;
    ln.colour = hsl2hex(hue + (step - 2) * 7, 66 - (step % 3) * 6, 26 + step * 3.4);
    ln.colourDark = hsl2hex(hue + (step - 2) * 7, 60 - (step % 3) * 5, 58 + step * 3.4);
  }

  /* -- runs, stations, branches per line -- */
  const REG_SHORT = { venice: "Venice", habsburg: "Habsburg", napo: "Napoleonic", italy: "Italy", german: "German", yugo: "Yugoslavia", croatia: "Croatia", feudal: "Feudal", hre: "Prince-bishopric", bavaria: "Bavaria" };
  /* an id says nothing about anyone: l01, l02 ... in the order the lines are drawn (a root person's id would put a name in a data- attribute) */
  const lineIds = new Map(lines.map((l, i) => [l.root, "l" + String(i + 1).padStart(2, "0")]));
  const lineId = (ln) => lineIds.get(ln.root);
  const outLines = [];
  const namedSeen = new Set(), hiddenSeen = new Set();
  /* where the tree says X and the register says Y the station carries both and the tree is left alone; the pairs come from the archive's own
     reconcile list (kind "mirror": a place differs as well as a year) -- read here, never written */
  const conflictFor = new Map();
  /* the one place where a drawn line crosses the archive's own caution (roster note and /liznjan/): the tree gives Medulin for a man whose mother's household is a Ližnjan register household */
  const medulinTree = (tree.people || []).find((p) => p.id === "antonio-defranceschi-1819");
  if (medulinTree && !medulinTree.living && /medulin/i.test(medulinTree.bp || "") && ((rosterBy.get(medulinTree.id) || {}).src === "myheritage"))
    conflictFor.set(medulinTree.id, "The family tree has this man born at Medulin, and the roster holds him from the tree alone (no register reading). His mother is the wife of a Ližnjan household of the registers this archive has read (see the Ližnjan page). Medulin is drawn, dotted, as the tree has it; Ližnjan is where the line comes from. The two are not joined further than the tree joins them.");
  for (const c of reconcile.disagree || []) {
    if (c.kind !== "mirror" || !c.treePlace) continue;
    const mine = (tree.people || []).filter((p) => !p.living && fold(`${p.given || ""} ${p.sur || ""}`) === fold(c.rosterName || c.name) && p.by === c.tree[0] && fold(p.bp || "") === fold(String(c.treePlace).split(",")[0]));
    for (const p of mine) conflictFor.set(p.id, `The family tree has ${c.name} born ${c.tree[0]} at ${String(c.treePlace).split(",")[0]}; the roster, reading a ${c.src === "burial" ? "burial record" : "tree entry"}, has ${c.archive[0]}. A second tree entry for the same name reverses the two years and gives another place. The place and both years are kept; neither is chosen.`);
  }
  for (const ln of lines) {
    const byBand = new Map();
    for (const e of ln.ev) { if (!byBand.has(e.band)) byBand.set(e.band, []); byBand.get(e.band).push(e); }
    const runs = [];
    for (const [band, es] of byBand) {
      let cur = null;
      for (const e of es) {
        if (!cur || e.y - cur.to > RUN_GAP) { cur = { row: band, from: e.y, to: e.y, ev: [] }; runs.push(cur); }
        cur.to = e.y; cur.ev.push(e);
      }
    }
    runs.sort((a, b) => a.from - b.from || a.row.localeCompare(b.row));
    runs.forEach((r, i) => (r.i = i));
    for (const r of runs) {
      r.src = null;
      if (r === runs[0]) continue;
      const e0 = r.ev[0], p = dead.get(e0.pid);
      let from = null;
      if (e0.what === "moved to" || e0.what === "died") {
        const own = ln.ev.filter((x) => x.pid === e0.pid && x.y <= e0.y && x.band !== r.row);
        const last = own[own.length - 1];
        if (last) from = runs.find((x) => x !== r && x.row === last.band && x.from <= last.y) || null;
      } else {
        for (const pa of [p.father, p.mother].map((i) => dead.get(i)).filter(Boolean)) {
          const pe = ln.ev.filter((x) => x.pid === pa.id && x.y <= e0.y && x.band !== r.row);
          if (pe.length) { const last = pe[pe.length - 1]; from = runs.find((x) => x !== r && x.row === last.band && x.from <= last.y) || null; if (from) break; }
        }
      }
      if (!from) from = runs.filter((x) => x !== r && x.row !== r.row && x.from < r.from && x.to >= r.from - RUN_GAP).sort((a, b) => b.to - a.to)[0] || null;
      r.src = from ? from.i : null;
    }
    /* a run of a single person (or one event) that is not an overseas arrival is an outlier: it stays in the list, and off the map */
    for (const r of runs) {
      const np = new Set(r.ev.map((e) => e.pid)).size;
      r.mapped = !!(r === runs[0] || np >= MAP_MIN_PEOPLE || r.to - r.from >= 15 || bandById.get(r.row).overseas);
    }
    for (const r of runs) { let s = r.src; while (s != null && !runs[s].mapped) s = runs[s].src; if (r.mapped) r.src = s; }
    const stations = [];
    runs.forEach((r) => {
      const byPlace = new Map();
      for (const e of r.ev) { if (!byPlace.has(e.place)) byPlace.set(e.place, []); byPlace.get(e.place).push(e); }
      let order = 0;
      for (const [place, es] of byPlace) {
        const pids = [...new Set(es.map((e) => e.pid))];
        const first = es[0];
        const isRunStart = order === 0; order++;
        const arrival = isRunStart && r !== runs[0] && bandById.get(r.row).overseas;
        const st = {
          id: `${lineId(ln)}-${stations.length + 1}`, run: r.i, year: first.y, date: (first.est || first.estPlace ? "c. " : "") + first.y, place: shortPlace(place), note: shortPlace(place) !== place ? place : undefined,
          kind: es.some((e) => e.kind === "record") ? "record" : "lead", mark: arrival ? "turn" : r === runs[0] && isRunStart ? "origin" : "dot",
          priority: isRunStart ? 0 : pids.length >= 3 ? 1 : 2, people: [], hidden: 0,
        };
        const named = [];
        for (const pid of pids) {
          const p = dead.get(pid);
          if (!namedOK(p)) { st.hidden++; hiddenSeen.add(pid); continue; }
          const mine = es.filter((e) => e.pid === pid);
          namedSeen.add(pid);
          named.push({ name: fullName(p), href: personHref(pid), detail: `${lifeText(p)} · ${[...new Set(mine.map((e) => e.what))].join(", ")}`, kind: mine.some((e) => e.kind === "record") ? "record" : "lead", _by: p.by });
          if (conflictFor.has(pid)) st.conflict = conflictFor.get(pid);
        }
        named.sort((a, b) => a._by - b._by);
        const CAP = 80;
        st.hiddenExtra = Math.max(0, named.length - CAP);
        st.people = named.slice(0, CAP).map(({ _by, ...q }) => q);
        if (st.hidden || st.hiddenExtra) st.hiddenText = [st.hidden ? `${st.hidden} more recorded here ${st.hidden === 1 ? "is" : "are"} not named on this page: nobody born after 1900 is named here, nor anyone born after 1850 whose death date was not read.` : "", st.hiddenExtra ? `${st.hiddenExtra} more are named on the person pages.` : ""].filter(Boolean).join(" ");
        stations.push(st);
      }
    });
    outLines.push({ ln, runs, stations });
  }

  /* -- interchanges: a child whose father is in one drawn line and mother in another -- */
  const icRaw = new Map();
  for (const c of dead.values()) {
    const f = dead.get(c.father), m = dead.get(c.mother);
    if (!f || !m || c.by == null || !c.bp) continue;
    const a = lineOfPerson.get(f.id), b = lineOfPerson.get(m.id);
    if (!a || !b || a === b) continue;
    const row = bandOf(c.bp); if (!row) continue;
    const key = [lineId(a), lineId(b)].sort().join("|") + "|" + row;
    const prev = icRaw.get(key);
    if (!prev || c.by < prev.year) icRaw.set(key, { a, b, year: c.by, row, place: c.bp, f, m, child: c });
  }
  const interchanges = [...icRaw.values()].map((x, i) => {
    const ppl = [x.f, x.m].filter(namedOK).map((p) => ({ name: fullName(p), href: personHref(p.id), detail: lifeText(p), kind: kindOf(p) }));
    return {
      id: `ic-${i + 1}`, year: x.year, date: `a child born ${x.year}`, row: x.row, rowLabel: bandById.get(x.row).label, lines: [lineId(x.a), lineId(x.b)],
      label: `${x.a.name} and ${x.b.name} meet: a child was born at ${x.place} to a father of one and a mother of the other.`, people: ppl,
    };
  });

  /* -- row order: the home rows are permuted (7! = 5040) to shorten the branches that cross rows; the overseas rows stay below -- */
  /* Carnia/Friuli and Trentino stay on top (north), Dalmatia at the foot of the home rows (south): only the four middle rows are permuted */
  const home = ["istria-c", "istria-w", "istria-s", "kvarner"], head = ["friuli", "trentino"], foot = ["dalmatia"], away = BANDS.filter((b) => b.abroad).map((b) => b.id);
  const trans = [];
  for (const { runs } of outLines) for (const r of runs) if (r.src != null && r.mapped) trans.push([r.row, runs[r.src].row]);
  const perms = (a) => (a.length < 2 ? [a] : a.flatMap((x, i) => perms([...a.slice(0, i), ...a.slice(i + 1)]).map((p) => [x, ...p])));
  let bestOrder = null, bestCost = Infinity;
  for (const p of perms(home)) {
    const pos = new Map([...head, ...p, ...foot, ...away].map((id, i) => [id, i]));
    const cost = trans.reduce((a, [x, y]) => a + Math.abs(pos.get(x) - pos.get(y)), 0);
    if (cost < bestCost) { bestCost = cost; bestOrder = p; }
  }
  const rowOrder = [...head, ...bestOrder, ...foot, ...away];

  /* -- the model -- */
  const eraStrip = (b) => {
    const reg = b.era && atlas.regions[b.era];
    if (!reg) return null;
    return reg.eras.map((e) => ({ from: e[0], to: e[1], label: REG_SHORT[e[2]] || (atlas.regimes[e[2]] || {}).label || e[2], title: e[3], colour: (atlas.regimes[e[2]] || { c: ["#888", "#999"] }).c[0], colourDark: (atlas.regimes[e[2]] || { c: ["#888", "#999"] }).c[1] }));
  };
  const model = {
    time: {
      scale: [[1430, 0], [1600, 50], [1700, 170], [1800, 450], [1900, 850], [1950, 1000], [NOW_YEAR, 1110]],
      ticks: [1450, 1600, 1700, 1750, 1800, 1850, 1900, 1950].map((y) => ({ year: y, label: String(y) })).concat([{ year: NOW_YEAR, label: "today" }]),
      today: NOW_YEAR,
    },
    rows: rowOrder.map((id) => bandById.get(id)).map((b) => ({ id: b.id, label: b.label, sub: b.sub, eras: eraStrip(b) || undefined })),
    lines: outLines.map(({ ln, runs, stations }) => ({
      id: lineId(ln), name: ln.name, short: ln.tag, colour: ln.colour, colourDark: ln.colourDark, ongoing: RUN_TO_TODAY && !!ln.ongoing,
      from: Math.min(...runs.map((r) => r.from)), to: Math.max(...runs.map((r) => r.to)),
      note: `${ln.info.placed} people with a year and a place` + (ln.anchor ? `; the archive's own name for it: ${ln.anchor.label}` : ""), href: ln.anchor ? ln.anchor.href : undefined,
      runs: runs.map((r) => ({ row: r.row, from: r.from, to: r.to, src: r.src, mapped: r.mapped })), stations,
    })),
    interchanges,
  };
  const counts = {
    lines: model.lines.length, stations: model.lines.reduce((a, l) => a + l.stations.length, 0), runs: model.lines.reduce((a, l) => a + l.runs.length, 0),
    interchangesFound: interchanges.length, peopleNamed: namedSeen.size, peopleNotNamed: [...hiddenSeen].filter((i) => !namedSeen.has(i)).length,
    notDrawnChains: notDrawn.length, notDrawnPeople: notDrawn.reduce((a, b) => a + b.n, 0), ongoing: model.lines.filter((l) => l.ongoing).length,
  };
  return { model, counts, notDrawn, report };
}

export { BANDS, fold, hsl2hex };
