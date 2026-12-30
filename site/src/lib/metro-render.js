/* "Family places as a metro map": a pure renderer (30 December 2026, PROTOTYPE).

   renderMetro(model, opts) -> { svg, list, legend, stats }      no imports, no DOM, no clock, no network.
   It is written to move into the Archive Kit unchanged: everything that belongs to ONE archive
   (which file a line is made from, who may be named) is in the adapter that builds the model,
   never here. lib/metro-render.selftest.mjs is its own test (npm run check:metro runs it).

   THE DATA CONTRACT (the whole of it)
   ---------------------------------------------------------------------------------------------
   model = {
     time:  { scale: [[year, x], ...],       // piecewise-linear year -> x (units), ascending; first/last are the ends of the axis
              ticks: [{ year, label }],      // the labelled columns; label is free text ("1700", "today")
              today: year },                 // where a line that runs on ends
     rows:  [{ id, label, sub?,              // a row = a place group (a region); order = top to bottom
               eras?: [{ from, to, label, colour, colourDark }] }],   // the regimes of the ground, drawn as a strip
     lines: [{ id, name, colour, colourDark?, ongoing?, note?, href?,
               runs: [{ row, from, to, src }],     // a run = the line in one row from year to year; src = index of the run
                                                    // it branched from (null: it appears here); order by `from`
               stations: [{ id, run, year, place, date,   // a station: a place at the first documented year
                            kind: "record"|"lead",         // record = read from a document (SOLID); lead = tree/index only (DOTTED)
                            mark?: "dot"|"origin"|"turn",  // turn = a turning point (arrival abroad): a double ring
                            priority?: 0|1|2,              // 0 is labelled first and kept longest
                            people?: [{ name, href, detail?, kind? }],  // NAMED PEOPLE ONLY. The adapter decides who may be named.
                            hidden?: number,               // people at the station who are not named (words only, no names)
                            note?, conflict? }] }],        // conflict: the tree says X, the register says Y: both shown
     interchanges: [{ id, year, row, lines: [idA, idB], label, note? }]   // two lines meeting: a capsule across both tracks
     legend?: { ... }                                       // see legendHtml
   }
   opts = { guard?: (person) => string|null,   // a reason to REFUSE a named person: the renderer throws, naming no one
            labelFor?: (station, line, row) => string, idPrefix?: string }

   WHAT THE DRAWING MEANS: a track is a line in a row; a branch is a smooth 45-degree departure to another row; a SOLID
   stretch is read from a document; a DOTTED one is a lead (tree-only or index-only); a ring is a station, a double ring a
   turning point, a capsule an interchange. The same stations, in order, are written out as an HTML list (the second
   return value): the list is the accessible form of the map and the default one on a phone.
*/

const GEO = { labelW: 148, padR: 210, top: 52, headH: 36, pitch: 34, rowGap: 12, lineW: 6, r: 5.2, diag: 38, tagH: 17, fs: 12.5, fsd: 11, fst: 10.5 };

export const esc = (s) => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const f1 = (n) => (Math.round(n * 10) / 10).toString();
/* a sans-serif estimate: good enough to keep boxes apart; the real glyphs are always a little narrower than the box */
const tw = (s, size, bold) => String(s).length * size * (bold ? 0.6 : 0.55) + 2;
const slug = (s) => String(s).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

export function makeScale(scale) {
  return (y) => {
    if (y <= scale[0][0]) return scale[0][1];
    for (let i = 1; i < scale.length; i++) {
      if (y <= scale[i][0]) { const [y0, x0] = scale[i - 1], [y1, x1] = scale[i]; return x0 + ((y - y0) / (y1 - y0)) * (x1 - x0); }
    }
    return scale[scale.length - 1][1];
  };
}

const abbr = (t, n) => (t.length > n ? t.slice(0, n - 1).trimEnd() + "…" : t);
const overlap = (a, b, pad = 0) => a.x0 < b.x1 + pad && b.x0 < a.x1 + pad && a.y0 < b.y1 + pad && b.y0 < a.y1 + pad;

/* ------------------------------------------------------------------------------------------------ */
export function layout(model, opts = {}) {
  const X = makeScale(model.time.scale);
  const xToday = X(model.time.today);
  const x0 = GEO.labelW;
  const lineById = new Map(model.lines.map((l) => [l.id, l]));
  const gx = (y) => x0 + X(y);
  const items = [];
  model.lines.forEach((ln) => {
    ln.runs.forEach((r, i) => { r._i = i; });
    const lastIdx = ln.runs.reduce((b, r, i, a) => (r.mapped !== false && (a[b].mapped === false || r.to > a[b].to) ? i : b), 0);
    ln.runs.forEach((r, i) => {
      const kids = ln.runs.filter((k) => k.src === i && k.mapped !== false);
      r._xs = gx(r.from);
      const depart = kids.map((k) => gx(k.from) - GEO.diag - 6);
      r._xe = Math.max(gx(r.to), ...depart);
      r._ext = depart.length ? Math.max(0, Math.max(...depart) - gx(r.to)) : 0;
      r._last = i === lastIdx;
      r._today = r._last && ln.ongoing;
      if (r._today) r._xe = Math.max(r._xe, x0 + xToday);
      r._tagW = r._last && !r._today ? tw(abbr(ln.short || ln.name, 24), GEO.fst, true) + 16 : 0;
      if (r.mapped !== false) items.push({ ln, r, row: r.row });
    });
  });
  /* tracks per row: first-fit by start, keeping a gap for the diagonal in, the tag out */
  const rows = model.rows.filter((row) => items.some((it) => it.row === row.id));
  const rowInfo = new Map();
  let y = GEO.top;
  for (const row of rows) {
    const its = items.filter((it) => it.row === row.id).sort((a, b) => a.r._xs - b.r._xs || a.ln.runs[0].from - b.ln.runs[0].from);
    const tracks = [];
    for (const it of its) {
      const left = it.r._xs - (it.r.src != null ? GEO.diag + 8 : 12);
      const right = it.r._xe + (it.r._tagW ? it.r._tagW + 10 : 10);
      let k = tracks.findIndex((t) => t.end + 6 <= left);
      if (k < 0) { tracks.push({ end: -1e9 }); k = tracks.length - 1; }
      tracks[k].end = right;
      it.r._track = k;
    }
    const n = Math.max(1, tracks.length);
    const top = y, h = GEO.headH + n * GEO.pitch + 6;
    rowInfo.set(row.id, { row, top, h, n, y0: top + GEO.headH + GEO.pitch * 0.5 });
    y += h + GEO.rowGap;
  }
  const width = x0 + X(model.time.scale[model.time.scale.length - 1][0]) + GEO.padR;
  const height = y + 8;
  const trackY = (rowId, k) => rowInfo.get(rowId).y0 + k * GEO.pitch;
  for (const it of items) { it.r._y = trackY(it.r.row, it.r._track); }
  /* vertical lanes: two branches whose verticals would share a column and overlap in height take different offsets */
  const br = [];
  for (const it of items) { const r = it.r; if (r.src != null) { const s = it.ln.runs[r.src]; br.push({ r, xb: gx(r.from), y0: Math.min(r._y, s._y), y1: Math.max(r._y, s._y) }); } }
  br.sort((a, b) => a.xb - b.xb);
  br.forEach((b, i) => { const used = new Set(); for (let j = 0; j < i; j++) { const o = br[j]; if (Math.abs(o.xb - b.xb) < 24 && o.y0 < b.y1 && b.y0 < o.y1) used.add(o.r._lane); } let k = 0; while (used.has(k)) k++; b.r._lane = k; });
  return { X, gx, xToday, x0, rows, rowInfo, items, width, height, trackY, lineById };
}

/* ------------------------------------------------------------------------------------------------ */
function branchPath(xa, ya, xb, yb, xv) {
  /* horizontal, a 45-degree departure, a vertical run, a 45-degree arrival, horizontal: the reference's "split".
     Every corner is rounded with a short quadratic so the join reads as one curve. xv is where the vertical sits.
     Returns the path and the boxes it occupies (so no label is laid across it). */
  const dy = yb - ya, s = Math.sign(dy) || 1, ad = Math.abs(dy);
  if (ad < 0.5) return { d: `M${f1(xa)} ${f1(ya)}H${f1(xb)}`, boxes: [] };
  const d = Math.min(GEO.diag / 2, ad / 2, Math.max(4, (xb - xa) / 2)); /* the 45-degree legs are d long in x and in y */
  const x1 = Math.max(xa + 1, Math.min(xv, xb - d) - d); /* where the first diagonal starts */
  const pts = [[xa, ya], [x1, ya], [x1 + d, ya + s * d], [x1 + d, yb - s * d], [x1 + 2 * d, yb], [xb, yb]];
  if (ad <= 2 * d + 0.5) pts.splice(2, 2, [x1 + d, (ya + yb) / 2]);
  const k = 5;
  let dstr = `M${f1(pts[0][0])} ${f1(pts[0][1])}`;
  for (let i = 1; i < pts.length - 1; i++) {
    const [px, py] = pts[i - 1], [cx, cy] = pts[i], [nx, ny] = pts[i + 1];
    const l1 = Math.hypot(cx - px, cy - py) || 1, l2 = Math.hypot(nx - cx, ny - cy) || 1;
    const k1 = Math.min(k, l1 / 2), k2 = Math.min(k, l2 / 2);
    dstr += `L${f1(cx - ((cx - px) / l1) * k1)} ${f1(cy - ((cy - py) / l1) * k1)}Q${f1(cx)} ${f1(cy)} ${f1(cx + ((nx - cx) / l2) * k2)} ${f1(cy + ((ny - cy) / l2) * k2)}`;
  }
  const boxes = [{ x0: x1 + d - 4, x1: x1 + d + 4, y0: Math.min(ya, yb), y1: Math.max(ya, yb) },
    { x0: x1 - 2, x1: x1 + 2 * d + 2, y0: Math.min(ya, ya + s * d) - 3, y1: Math.max(ya, ya + s * d) + 3 },
    { x0: x1 - 2, x1: x1 + 2 * d + 2, y0: Math.min(yb, yb - s * d) - 3, y1: Math.max(yb, yb - s * d) + 3 }];
  return { d: dstr + `L${f1(pts[pts.length - 1][0])} ${f1(pts[pts.length - 1][1])}`, boxes };
}

/* ------------------------------------------------------------------------------------------------ */
function validate(model) {
  const bad = (m) => { throw new Error("metro: invalid model: " + m); };
  if (!model || !model.time || !Array.isArray(model.time.scale) || model.time.scale.length < 2) bad("time.scale");
  const rows = new Set((model.rows || []).map((r) => r.id));
  if (!rows.size) bad("rows");
  const ids = new Set();
  for (const ln of model.lines || []) {
    if (!ln.id || ids.has(ln.id)) bad("line id");
    ids.add(ln.id);
    if (!ln.runs || !ln.runs.length) bad("a line with no run: " + ln.id);
    ln.runs.forEach((r, i) => {
      if (!rows.has(r.row)) bad("a run in an unknown row: " + ln.id);
      if (!Number.isFinite(r.from) || !Number.isFinite(r.to)) bad("a run without years: " + ln.id);
      if (r.src != null && !(r.src >= 0 && r.src < ln.runs.length && r.src !== i)) bad("a run branches from a run that does not exist: " + ln.id);
    });
    for (const st of ln.stations || []) {
      if (!Number.isFinite(st.year)) bad("a station without a year: " + ln.id);
      if (!ln.runs[st.run]) bad("a station on a run that does not exist: " + ln.id);
      if (st.kind !== "record" && st.kind !== "lead") bad("a station of no kind: " + ln.id);
    }
  }
}

export function renderMetro(model, opts = {}) {
  validate(model);
  const guard = opts.guard || (() => null);
  for (const ln of model.lines) for (const st of ln.stations) for (const p of st.people || []) {
    const why = guard(p, st, ln);
    if (why) throw new Error("metro: refused a named person (" + why + ") at a station of " + ln.id);
  }
  const L = layout(model, opts);
  const { X, gx, x0, rowInfo, items, width, height } = L;
  const idp = opts.idPrefix || "mt";
  const stats = { lines: model.lines.length, stations: 0, labelled: 0, unlabelled: 0, interchanges: 0, people: 0, rows: L.rows.length, width, height, collisions: 0 };

  const out = [];
  out.push(`<svg class="mt-svg" viewBox="0 0 ${f1(width)} ${f1(height)}" width="${f1(width)}" height="${f1(height)}" role="group" aria-labelledby="${idp}-cap" xmlns="http://www.w3.org/2000/svg" focusable="false">`);
  /* rows: band, regime strip, label */
  const bands = [], eras = [], rowLabels = [];
  L.rows.forEach((row, i) => {
    const ri = rowInfo.get(row.id);
    bands.push(`<rect class="mt-band${i % 2 ? " mt-band2" : ""}" x="0" y="${f1(ri.top)}" width="${f1(width)}" height="${f1(ri.h)}" rx="6"/>`);
    for (const e of row.eras || []) {
      const a = gx(Math.max(e.from, model.time.scale[0][0])), b = gx(Math.min(e.to, model.time.scale[model.time.scale.length - 1][0]));
      if (b - a < 1) continue;
      eras.push(`<g class="mt-era" style="--l:${esc(e.colour)};--d:${esc(e.colourDark || e.colour)}"><title>${esc(e.title || e.label)}, ${esc(e.from)}–${esc(e.to)}</title><rect x="${f1(a)}" y="${f1(ri.top + 5)}" width="${f1(b - a)}" height="11"/>` +
        (b - a > tw(e.label, 9, true) + 10 ? `<text x="${f1(a + 4)}" y="${f1(ri.top + 13.6)}">${esc(e.label)}</text>` : "") + `</g>`);
    }
    const sub = row.sub ? `<tspan class="mt-rsub" x="10" dy="12">${esc(row.sub.length > 26 ? row.sub.slice(0, 25) + "…" : row.sub)}</tspan>` : "";
    rowLabels.push(`<text class="mt-rlabel" x="10" y="${f1(ri.top + GEO.headH + 15)}">${wrapTspans(row.label, 19, 10)}${sub}</text>`);
  });
  /* axis */
  const axis = [`<g class="mt-axis" aria-hidden="true">`];
  for (const t of model.time.ticks) {
    const x = gx(t.year);
    axis.push(`<line class="mt-grid" x1="${f1(x)}" x2="${f1(x)}" y1="${GEO.top - 12}" y2="${f1(height - 8)}"/><text class="mt-tick" x="${f1(x)}" y="${GEO.top - 20}" text-anchor="middle">${esc(t.label)}</text>`);
  }
  axis.push(`</g>`);
  out.push(...bands, ...axis, ...eras, ...rowLabels);

  /* label placement: collect obstacles per row first */
  const obst = new Map(L.rows.map((r) => [r.id, []]));
  const lineSvg = [], stSvg = [], tagSvg = [], labelSvg = [], icSvg = [];
  const posOf = new Map(); /* station key -> {x,y} */
  const lineOrder = model.lines;
  const kindOf = (st) => (st.kind === "record" ? "rec" : "lead");

  /* the tracks */
  lineOrder.forEach((ln, li) => {
    const g = [];
    const lead = (k) => `mt-seg mt-${k}`;
    const stationsByRun = ln.runs.map(() => []);
    for (const st of ln.stations) stationsByRun[st.run].push(st);
    stationsByRun.forEach((a) => a.sort((p, q) => p.year - q.year));
    ln.runs.forEach((r, i) => {
      if (r.mapped === false) return;
      const y = r._y, sts = stationsByRun[i];
      const first = sts[0], kFirst = first ? kindOf(first) : "lead";
      let xa = r._xs;
      /* the way in: a branch */
      if (r.src != null) {
        const s = ln.runs[r.src];
        const xb = gx(r.from);
        const xd = Math.max(s._xs, xb - GEO.diag - 6);
        const off = (r._lane || 0) * 4.2;
        const bp = branchPath(xd, s._y, xb, y, xb - GEO.diag / 2 - off);
        g.push(`<path class="${lead(kFirst)}" d="${bp.d}"/>`);
        const ia = L.rows.findIndex((q) => q.id === r.row), ib = L.rows.findIndex((q) => q.id === s.row);
        for (let k = Math.min(ia, ib); k <= Math.max(ia, ib); k++) for (const bx of bp.boxes) obst.get(L.rows[k].id).push(bx);
      }
      /* along the track: from start to the first station, between stations, and on to the end */
      const pts = [{ x: xa, k: kFirst }];
      for (const st of sts) pts.push({ x: gx(st.year), k: kindOf(st) });
      const xend = r._xe;
      let cur = xa;
      for (let q = 0; q < sts.length; q++) {
        const xs = gx(sts[q].year);
        if (xs > cur + 0.5) { g.push(`<path class="${lead(kindOf(sts[q]))}" d="M${f1(cur)} ${f1(y)}H${f1(xs)}"/>`); cur = xs; }
      }
      const lastK = sts.length ? kindOf(sts[sts.length - 1]) : "lead";
      const xt = gx(r.to);
      if (xt > cur + 0.5) { g.push(`<path class="${lead(lastK)}" d="M${f1(cur)} ${f1(y)}H${f1(xt)}"/>`); cur = xt; }
      if (xend > cur + 0.5) {
        /* a gap with no record between the last documented year and a departure or today: faint dotted */
        g.push(`<path class="mt-seg mt-gap${r._today ? " mt-today" : ""}" d="M${f1(cur)} ${f1(y)}H${f1(xend)}"/>`);
      }
      if (r._xs === r._xe) g.push(`<path class="mt-seg mt-lead" d="M${f1(r._xs - 4)} ${f1(y)}h8"/>`);
      /* the end cap or the tag */
      if (r._last) {
        const label = abbr(ln.short || ln.name, 24), w = tw(label, GEO.fst, true) + 12;
        if (r._today) {
          const tx = x0 + L.xToday + 8;
          tagSvg.push(`<g class="mt-tag" data-l="${esc(ln.id)}" style="--l:${esc(ln.colour)};--d:${esc(ln.colourDark || ln.colour)}"><title>${esc(ln.name)}</title><rect x="${f1(tx)}" y="${f1(y - GEO.tagH / 2)}" width="${f1(w)}" height="${GEO.tagH}" rx="4"/><text x="${f1(tx + 6)}" y="${f1(y + 3.6)}">${esc(label)}</text></g>`);
          obst.get(r.row).push({ x0: tx, x1: tx + w, y0: y - GEO.tagH / 2, y1: y + GEO.tagH / 2 });
        } else {
          const tx = r._xe + 10;
          tagSvg.push(`<g class="mt-tag" data-l="${esc(ln.id)}" style="--l:${esc(ln.colour)};--d:${esc(ln.colourDark || ln.colour)}"><title>${esc(ln.name)}</title><rect x="${f1(tx)}" y="${f1(y - GEO.tagH / 2)}" width="${f1(w)}" height="${GEO.tagH}" rx="4"/><text x="${f1(tx + 6)}" y="${f1(y + 3.6)}">${esc(label)}</text></g>`);
          g.push(`<path class="mt-seg mt-cap" d="M${f1(r._xe + 3)} ${f1(y - 7)}V${f1(y + 7)}"/>`);
          obst.get(r.row).push({ x0: tx, x1: tx + w, y0: y - GEO.tagH / 2, y1: y + GEO.tagH / 2 });
        }
      }
    });
    lineSvg.push(`<g class="mt-g" data-l="${esc(ln.id)}" style="--l:${esc(ln.colour)};--d:${esc(ln.colourDark || ln.colour)}">${g.join("")}</g>`);
  });

  /* stations, with labels placed by priority */
  const entries = [];
  lineOrder.forEach((ln) => ln.stations.forEach((st) => {
    const r = ln.runs[st.run];
    if (r.mapped === false) return;
    const x = gx(st.year), y = r._y;
    entries.push({ ln, st, r, x, y, row: r.row });
    posOf.set(st.id, { x, y });
    obst.get(r.row).push({ x0: x - 8, x1: x + 8, y0: y - 8, y1: y + 8 });
  }));
  entries.sort((a, b) => (a.st.priority ?? 2) - (b.st.priority ?? 2) || a.st.year - b.st.year);
  const placedLabels = new Map(L.rows.map((r) => [r.id, []]));
  for (const e of entries) {
    const { ln, st, x, y, row, r } = e;
    const place = opts.labelFor ? opts.labelFor(st, ln, row) : st.place;
    const wP = tw(place, GEO.fs, true), wD = tw(" " + st.date, GEO.fsd, false), w = wP + wD + 4, h = 14;
    const cands = [];
    const first = r_first(ln, st);
    if (first && r.src == null) { const wl = wP + wD + 4; cands.push({ left: true, box: { x0: x - 11 - wl, x1: x - 11, y0: y - 8, y1: y + 7 }, cx: x - 11, anchor: "end", ty: y + 4 }); }
    for (const dx of [0, -0.3, 0.3, -0.62, 0.62, -0.95, 0.95, -1.3, 1.3]) for (const side of [1, -1]) {
      const cx = x + dx * w;
      cands.push({ lead: Math.abs(dx) > 0.35, side, box: side > 0 ? { x0: cx - w / 2, x1: cx + w / 2, y0: y + 10, y1: y + 10 + h } : { x0: cx - w / 2, x1: cx + w / 2, y0: y - 10 - h, y1: y - 10 }, cx, anchor: "middle", ty: side > 0 ? y + 21 : y - 13 });
    }
    let spot = null;
    for (const c of cands) {
      const box = c.box, ri = rowInfo.get(row);
      if (box.y1 > ri.top + ri.h - 2 || box.y0 < ri.top + 2) continue;
      if (box.x0 < GEO.labelW - 4 || box.x1 > width - 4) continue;
      const hit = placedLabels.get(row).some((b) => overlap(b, box, 2)) || obst.get(row).some((b) => overlap(b, box, 1));
      if (!hit) { spot = c; break; }
    }
    const lab = spot ? (() => {
      placedLabels.get(row).push(spot.box);
      stats.labelled++;
      const ld = spot.lead ? `<line class="mt-leader" x1="${f1(x)}" y1="${f1(y + spot.side * 8)}" x2="${f1(Math.max(spot.box.x0 + 3, Math.min(spot.box.x1 - 3, x)))}" y2="${f1(spot.side > 0 ? spot.box.y0 + 1 : spot.box.y1 - 1)}"/>` : "";
      return ld + `<text class="mt-lp" x="${f1(spot.cx)}" y="${f1(spot.ty)}" text-anchor="${spot.anchor}">${esc(place)}<tspan class="mt-ld"> ${esc(st.date)}</tspan></text>`;
    })() : (stats.unlabelled++, "");
    const mark = st.mark || "dot", cls = `mt-st mt-${st.kind === "record" ? "rec" : "lead"}${mark === "turn" ? " mt-turn" : ""}${mark === "origin" ? " mt-origin" : ""}`;
    const aria = `${place}, ${st.date}. ${ln.name}. ${st.kind === "record" ? "Read from a record" : "A lead: the family tree or an index only"}${mark === "turn" ? ", a turning point" : ""}. Open details.`;
    const shape = mark === "turn"
      ? `<circle class="mt-ring" r="${GEO.r + 3.4}"/><circle class="mt-dotc" r="${GEO.r - 2.2}"/>`
      : `<circle class="mt-ring" r="${GEO.r}"/>`;
    stSvg.push(`<g class="mt-sg" data-l="${esc(ln.id)}" style="--l:${esc(ln.colour)};--d:${esc(ln.colourDark || ln.colour)}"><g class="${cls}" data-s="${esc(st.id)}" data-l="${esc(ln.id)}" tabindex="-1" role="button" aria-label="${esc(aria)}" transform="translate(${f1(x)} ${f1(y)})"><title>${esc(place)} ${esc(st.date)} · ${esc(ln.name)}</title><circle class="mt-hit" r="11"/>${shape}</g>${lab ? `<g class="mt-lab" data-l="${esc(ln.id)}">${lab}</g>` : ""}</g>`);
    stats.stations++;
    stats.people += (st.people || []).length;
  }

  /* interchanges: a capsule across the two tracks */
  for (const ic of model.interchanges || []) {
    const [a, b] = ic.lines.map((id) => L.lineById.get(id));
    if (!a || !b) continue;
    const ra = a.runs.filter((r) => r.row === ic.row && gx(r.from) - 40 <= gx(ic.year) && gx(ic.year) <= r._xe + 40).sort((p, q) => Math.abs(gx(ic.year) - gx(p.from)) - Math.abs(gx(ic.year) - gx(q.from)))[0];
    const rb = b.runs.filter((r) => r.row === ic.row && gx(r.from) - 40 <= gx(ic.year) && gx(ic.year) <= r._xe + 40)[0];
    if (!ra || !rb) continue;
    const x = gx(ic.year), y1 = Math.min(ra._y, rb._y), y2 = Math.max(ra._y, rb._y);
    stats.interchanges++;
    const aria = `Interchange: ${a.name} and ${b.name}, ${ic.date || ic.year}. ${ic.label || ""} Open details.`;
    icSvg.push(`<g class="mt-ic" data-s="${esc(ic.id)}" data-l="${esc(a.id)}" data-l2="${esc(b.id)}" tabindex="-1" role="button" aria-label="${esc(aria)}"><rect class="mt-iccap" x="${f1(x - 8.5)}" y="${f1(y1 - 8.5)}" width="17" height="${f1(y2 - y1 + 17)}" rx="8.5"/><circle class="mt-hit" cx="${f1(x)}" cy="${f1((y1 + y2) / 2)}" r="${f1(Math.max(12, (y2 - y1) / 2 + 12))}"/></g>`);
    obst.get(ic.row).push({ x0: x - 10, x1: x + 10, y0: y1 - 10, y1: y2 + 10 });
  }
  out.push(...lineSvg, ...icSvg, ...stSvg, ...tagSvg);
  out.push(`</svg>`);

  /* ---------- the list: the same stations, line by line ---------- */
  const rowLabel = new Map(model.rows.map((r) => [r.id, r.label]));
  const ls = [];
  for (const ln of model.lines) {
    const sts = [...ln.stations].sort((a, b) => a.year - b.year || a.run - b.run);
    const span = `${ln.from ?? Math.min(...ln.runs.map((r) => r.from))}–${ln.ongoing ? "today" : ln.to ?? Math.max(...ln.runs.map((r) => r.to))}`;
    ls.push(`<article class="mt-li" id="${idp}-line-${esc(ln.id)}" data-l="${esc(ln.id)}" style="--l:${esc(ln.colour)};--d:${esc(ln.colourDark || ln.colour)}"><h3><span class="mt-sw" aria-hidden="true"></span>${esc(ln.name)} <small>${esc(span)}</small></h3>` +
      (ln.note ? `<p class="mt-note">${ln.href ? `<a href="${esc(ln.href)}">${esc(ln.note)}</a>` : esc(ln.note)}</p>` : "") +
      `<ol class="mt-stops">` +
      sts.map((st) => stationLi(st, ln, rowLabel.get(ln.runs[st.run].row), idp, ln.runs[st.run].mapped === false)).join("") + `</ol></article>`);
  }
  const ics = (model.interchanges || []).map((ic) => `<li id="${idp}-s-${esc(ic.id)}" class="mt-stop" data-s="${esc(ic.id)}"><p class="mt-sh"><strong>Interchange</strong> <em>${esc(ic.date || ic.year)}</em> · ${esc(ic.rowLabel || "")}</p><p>${esc(ic.label || "")}</p>${ic.note ? `<p class="mt-sm">${esc(ic.note)}</p>` : ""}${(ic.people || []).length ? `<ul class="mt-ppl">${ic.people.map(personLi).join("")}</ul>` : ""}</li>`);
  const list = `<div class="mt-lines">${ls.join("")}</div>` + (ics.length ? `<section class="mt-ics" aria-labelledby="${idp}-ich"><h3 id="${idp}-ich">Interchanges</h3><p class="mt-sm">Two lines meeting: a marriage between them, recorded in the child's birth.</p><ul class="mt-stops">${ics.join("")}</ul></section>` : "");
  return { svg: out.join(""), list, legend: legendHtml(model), stats };
}

const r_first = (ln, st) => !ln.stations.some((o) => o !== st && o.run === st.run && (o.year < st.year || (o.year === st.year && o.id < st.id)));

function wrapTspans(text, max, x) {
  const words = String(text).split(/\s+/), lines = [];
  let cur = "";
  for (const w of words) { if ((cur + " " + w).trim().length > max && cur) { lines.push(cur); cur = w; } else cur = (cur + " " + w).trim(); }
  if (cur) lines.push(cur);
  return lines.map((l, i) => (i === 0 ? `<tspan x="${x}">${esc(l)}</tspan>` : `<tspan x="${x}" dy="13">${esc(l)}</tspan>`)).join("");
}

const personLi = (p) => `<li><a href="${esc(p.href)}">${esc(p.name)}</a>${p.detail ? ` <span class="mt-pd">${esc(p.detail)}</span>` : ""}${p.kind ? ` <span class="mt-pk mt-pk-${p.kind === "record" ? "rec" : "lead"}">${p.kind === "record" ? "record" : "lead"}</span>` : ""}</li>`;

function stationLi(st, ln, rowLabel, idp, off) {
  const kind = st.kind === "record" ? "Read from a record" : "A lead only (family tree or index)";
  const people = st.people || [];
  return `<li id="${idp}-s-${esc(st.id)}" class="mt-stop mt-k-${st.kind === "record" ? "rec" : "lead"}" data-s="${esc(st.id)}" data-l="${esc(ln.id)}"><p class="mt-sh"><strong>${esc(st.place)}</strong> <em>${esc(st.date)}</em>${st.mark === "turn" ? ` <span class="mt-badge">turning point</span>` : ""}<span class="mt-row"> · ${esc(rowLabel)}</span>${off ? ` <span class="mt-badge mt-off">list only</span>` : ""}</p>` +
    `<p class="mt-sm">${esc(kind)}${st.note ? " · " + esc(st.note) : ""}${off ? " · An outlying record (one person): kept off the map so it stays readable." : ""}</p>` +
    (st.conflict ? `<p class="mt-conf"><strong>Both readings are shown.</strong> ${esc(st.conflict)}</p>` : "") +
    (people.length ? `<details class="mt-pp"><summary>${people.length} ${people.length === 1 ? "person" : "people"} named here</summary><ul class="mt-ppl">${people.map(personLi).join("")}</ul></details>` : `<p class="mt-sm">No person is named here.</p>`) +
    (st.hidden ? `<p class="mt-sm">${esc(st.hiddenText || "Others recorded here are not named on this page.")}</p>` : "") + `</li>`;
}

export function legendHtml(model) {
  const sw = (cls, inner) => `<svg class="mt-lg" viewBox="0 0 54 20" width="54" height="20" aria-hidden="true" focusable="false">${inner}</svg>`;
  return `<ul class="mt-legend" aria-label="How to read the map">` +
    `<li>${sw("", `<path class="mt-seg mt-rec mt-lgp" d="M2 10H52"/>`)}<span><strong>Solid</strong>: read from a register or a documented record</span></li>` +
    `<li>${sw("", `<path class="mt-seg mt-lead mt-lgp" d="M2 10H52"/>`)}<span><strong>Dotted</strong>: a lead, the family tree or an index only</span></li>` +
    `<li>${sw("", `<circle class="mt-ring mt-lgr" cx="27" cy="10" r="5.2"/>`)}<span><strong>Station</strong>: a place, at the first year the line is documented there</span></li>` +
    `<li>${sw("", `<circle class="mt-ring mt-lgr" cx="27" cy="10" r="8.6"/><circle class="mt-dotc mt-lgr" cx="27" cy="10" r="3"/>`)}<span><strong>Double ring</strong>: a turning point, the arrival overseas</span></li>` +
    `<li>${sw("", `<rect class="mt-iccap mt-lgr" x="19" y="1.5" width="16" height="17" rx="8"/>`)}<span><strong>Capsule</strong>: an interchange, two lines meeting in a marriage</span></li>` +
    `<li>${sw("", `<path class="mt-seg mt-gap mt-today mt-lgp" d="M2 10H52"/>`)}<span><strong>Faint, to today</strong>: the line has descendants of today; none is named or placed</span></li></ul>`;
}
