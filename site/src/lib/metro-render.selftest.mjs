/* Self-test of the metro renderer: a tiny contract, then faults planted one at a time. Run: node src/lib/metro-render.selftest.mjs
   Exit 1 on the first failure. No dependency; the renderer is a pure function, so no browser is needed. */
import { renderMetro, esc } from "./metro-render.js";

const base = () => ({
  time: { scale: [[1500, 0], [1700, 100], [1800, 300], [1900, 500], [2027, 600]], ticks: [{ year: 1600, label: "1600" }, { year: 1800, label: "1800" }, { year: 2027, label: "today" }], today: 2027 },
  rows: [{ id: "a", label: "Row A", sub: "Alpha", eras: [{ from: 1500, to: 1800, label: "Old", colour: "#a80", colourDark: "#cb3" }] }, { id: "b", label: "Row B" }],
  lines: [{
    id: "l1", name: "Test · Alpha", colour: "#246", colourDark: "#8ac", ongoing: true,
    runs: [{ row: "a", from: 1600, to: 1850, src: null }, { row: "b", from: 1820, to: 1900, src: 0 }],
    stations: [
      { id: "s1", run: 0, year: 1600, place: "Alpha", date: "1600", kind: "record", mark: "origin", priority: 0, people: [{ name: "Person One", href: "/person/p1/", detail: "1580–1640", kind: "record" }] },
      { id: "s2", run: 1, year: 1820, place: "Beta", date: "1820", kind: "lead", mark: "turn", priority: 0, people: [{ name: "Person Two", href: "/person/p2/" }], conflict: "The tree says Beta; the register says Gamma." },
    ],
  }, {
    id: "l2", name: "Other · Alpha", colour: "#a40", runs: [{ row: "a", from: 1700, to: 1900, src: null }],
    stations: [{ id: "s3", run: 0, year: 1700, place: "Alpha", date: "1700", kind: "lead", mark: "origin", priority: 0, people: [], hidden: 2, hiddenText: "2 more are not named." }],
  }],
  interchanges: [],
});

let n = 0;
const ok = (c, msg) => { n++; if (!c) { console.error("FAIL:", msg); process.exit(1); } };
const throws = (f, re, msg) => { n++; try { f(); } catch (e) { if (re.test(String(e.message))) return; console.error("FAIL (wrong error):", msg, e.message); process.exit(1); } console.error("FAIL (no error):", msg); process.exit(1); };

const r = renderMetro(base());
ok(r.svg.startsWith("<svg") && r.svg.includes("</svg>"), "an svg comes back");
ok(!/NaN|undefined|Infinity/.test(r.svg + r.list), "no NaN / undefined / Infinity anywhere in the markup");
ok(r.stats.lines === 2 && r.stats.stations === 3, "counts: 2 lines, 3 stations");
for (const id of ["s1", "s2", "s3"]) ok(r.list.includes(`id="mt-s-${id}"`), `station ${id} is in the list`);
ok((r.svg.match(/data-s="/g) || []).length >= 3, "every station is a target on the map");
ok(r.svg.includes("mt-lead"), "a lead (tree/index) is drawn dotted");
ok(r.svg.includes("mt-rec") && r.svg.includes("mt-turn"), "a record is solid and a turning point has its ring");
ok(r.list.includes("The tree says Beta; the register says Gamma."), "a conflict is shown in full");
ok(r.list.includes('href="/person/p1/"'), "a named person links to the archive's page");
for (const m of r.svg.matchAll(/class="([^"]+)"/g)) for (const c of m[1].split(/\s+/)) ok(c.startsWith("mt-"), `every class is mt- prefixed (${c})`);
for (const m of r.list.matchAll(/class="([^"]+)"/g)) for (const c of m[1].split(/\s+/)) ok(c.startsWith("mt-"), `every list class is mt- prefixed (${c})`);
ok(!/ch["';\s]|\d+ch\b/.test(r.svg), "no ch widths");
ok(r.svg === renderMetro(base()).svg && r.list === renderMetro(base()).list, "deterministic: the same model gives the same markup");

/* planted faults */
const evil = base(); evil.lines[0].name = `<script>alert(1)</script> & "q"`; evil.lines[0].stations[0].place = `<img src=x onerror=1>`;
const re = renderMetro(evil);
ok(!/<script>|<img /i.test(re.svg + re.list + re.legend), "markup in a name or a place is escaped, never emitted");
ok(esc(`<&">`) === "&lt;&amp;&quot;&gt;", "esc()");

throws(() => renderMetro(base(), { guard: (p) => (p.name === "Person Two" ? "refused" : null) }), /refus/i, "the guard can refuse a named person and the render stops");
try { renderMetro(base(), { guard: () => "reason" }); } catch (e) { ok(!/Person (One|Two)/.test(e.message), "the refusal names nobody"); }

const noPeople = base(); noPeople.lines.forEach((l) => l.stations.forEach((s) => { s.people = []; }));
ok(!/Person (One|Two)/.test(renderMetro(noPeople).svg), "with nobody named, no name reaches the svg");
ok(!/Person (One|Two)/.test(r.svg), "names are never in the svg (only in the list / panel)");

const bad = base(); bad.lines[0].stations[0].year = NaN;
throws(() => renderMetro(bad), /./, "a station with no year is refused, not drawn at NaN");
const orphan = base(); orphan.lines[0].stations[0].run = 9;
throws(() => renderMetro(orphan), /./, "a station on a run that does not exist is refused");
const norow = base(); norow.lines[0].runs[0].row = "zz";
throws(() => renderMetro(norow), /./, "a run in a row that does not exist is refused");

console.log(`metro-render self-test: ${n} checks passed`);
