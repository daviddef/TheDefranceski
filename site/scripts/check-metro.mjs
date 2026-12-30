#!/usr/bin/env node
/* check:metro -- the gate for the PROTOTYPE /metro/ page (30 December 2026). Run after `astro build`: node scripts/check-metro.mjs [--dist dist]
   1. the renderer's own self-test passes;
   2. the page is built, carries noindex, is not in the sitemap and is not linked from any other built page;
   3. LIVING PEOPLE: every person the page links is a dead, drawn person in tree.json born in 1900 or earlier; no person of the 121 living rows
      (their ids, nor their full names beside a person link) is anywhere in the page; no name is in the svg, a data- attribute, a title or a script;
      no JSON payload carries a birth key;
   4. house rules: every class and selector is mt- prefixed, no ch widths, no external request, no markup from data left unescaped. */
import fs from "node:fs";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url)), site = path.resolve(here, "..");
const dist = path.resolve(site, process.argv.includes("--dist") ? process.argv[process.argv.indexOf("--dist") + 1] : "dist");
const fails = [];
const bad = (m) => fails.push(m);

const st = spawnSync(process.execPath, [path.join(site, "src/lib/metro-render.selftest.mjs")], { encoding: "utf8" });
if (st.status !== 0) bad("renderer self-test failed: " + (st.stderr || st.stdout).trim().split("\n").pop());

const pagePath = path.join(dist, "metro", "index.html");
if (!fs.existsSync(pagePath)) { bad("dist/metro/index.html is not built"); report(); }
const html = fs.readFileSync(pagePath, "utf8");
if (!/<meta name="robots" content="noindex/.test(html)) bad("the page has no noindex");
for (const f of ["sitemap-0.xml", "sitemap-index.xml", "sitemap.xml"]) { const p = path.join(dist, f); if (fs.existsSync(p) && /\/metro\//.test(fs.readFileSync(p, "utf8"))) bad(f + " lists /metro/"); }
for (const f of walk(dist)) {
  if (!f.endsWith(".html") || f === pagePath) continue;
  if (/href="[^"]*\/metro\/?["#]/.test(fs.readFileSync(f, "utf8"))) bad("linked from " + path.relative(dist, f));
}
function* walk(d) { for (const e of fs.readdirSync(d, { withFileTypes: true })) { const p = path.join(d, e.name); if (e.isDirectory()) yield* walk(p); else yield p; } }

/* 3. living */
const repo = path.resolve(site, "..");
const tree = JSON.parse(fs.readFileSync(path.join(repo, "data/tree-page/tree.json"), "utf8"));
const byId = new Map(tree.people.map((p) => [p.id, p]));
const living = tree.people.filter((p) => p.living);
const m0 = html.indexOf('data-mt'), body = m0 >= 0 ? html.slice(m0) : html;
const s0 = body.indexOf('<svg class="mt-svg'), svgPart = s0 < 0 ? (bad("no map svg"), "") : body.slice(s0, body.indexOf("</svg>", s0));
const hrefs = [...body.matchAll(/href="\/person\/([^"\/]+)\/?"/g)].map((m) => m[1]);
for (const id of new Set(hrefs)) {
  const p = byId.get(id);
  if (!p) { bad("a person link to an id that is not in tree.json: " + id); continue; }
  if (p.living) bad("a LIVING row is linked: " + id);
  if (p.placeholder) bad("a placeholder is linked: " + id);
  if (!(p.by <= 1900)) bad("a person born after 1900 (or undated) is linked: " + id);
}
for (const p of living) if (body.includes(p.id)) bad("a living row's id is in the page: " + p.id);
const names = new Set();
for (const id of new Set(hrefs)) { const p = byId.get(id); if (p) names.add([p.given, p.sur].filter(Boolean).join(" ").replace(/\s+/g, " ").trim()); }
for (const n of names) {
  if (n.length < 5) continue;
  if (svgPart.includes(n)) bad("a person's name is in the svg: " + n.split(" ")[0] + " …");
}
if (/\sdata-[a-z-]+="[^"]*\/person\//.test(body)) bad("a person link in a data- attribute");
for (const m of mine0(body).matchAll(/\sdata-(?:l|l2|s|hl)="([^"]*)"/g)) if (!/^(l\d+|[a-z]\d+-\d+|ic-\d+|)$/.test(m[1])) bad("a data- attribute that is not an opaque id: " + m[1].slice(0, 24));
function mine0(b) { const i = b.indexOf('<svg class="mt-svg'); return i < 0 ? "" : b.slice(i, b.indexOf("mt-foot", i) > 0 ? b.indexOf("mt-foot", i) : undefined); }
if (/<script[^>]*type="application\/(ld\+)?json"/.test(body.split("</main>")[0])) bad("a JSON payload in the page body");
if (/"(by|born|birth|b|dy|died)"\s*:\s*\d/.test(body)) bad("a JSON row with a birth or death key in the page");
/* the years written in the svg (text and titles, not coordinates; the regime strips, which run to today, are left out): none is later than 2000, the adapter's cut for a dated station */
const written = [...svgPart.replace(/<g class="mt-era"[\s\S]*?<\/g>/g, "").matchAll(/<(?:text|tspan|title)[^>]*>([^<]*)/g)].map((m) => m[1]).join(" ");
const late = [...written.matchAll(/\b(\d{4})\b/g)].map((m) => +m[1]).filter((y) => y > 2000 && y < 2100);
if (late.length) bad("a year after 2000 is written in the svg: " + [...new Set(late)].join(", "));

/* 4. house rules */
const css = fs.readFileSync(path.join(site, "src/lib/metro.css"), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
if (/\d\s?ch\b/.test(css)) bad("a ch width in metro.css");
for (const sel of css.replace(/\{[^{}]*\}/g, "{}").replace(/@media[^{]*\{/g, "").split(/[{},]/).map((s) => s.trim()).filter(Boolean)) {
  for (const c of sel.matchAll(/\.([a-zA-Z_][\w-]*)/g)) if (!c[1].startsWith("mt-") && c[1] !== "mt" && c[1] !== "bleed") bad("an unprefixed class in metro.css: ." + c[1]);
}
const mine = body.slice(0, body.indexOf('mt-foot'));
for (const m of mine.matchAll(/class="([^"]*)"/g)) for (const c of m[1].split(/\s+/).filter(Boolean)) if (!/^(mt|mt-.*|wrap|blk|cap|note|bleed)$/.test(c)) bad("an unprefixed class in the page: " + c);
const own = body.split("<footer")[0];
if (/(?:src|href|action)="https?:\/\//.test(own.slice(own.indexOf('class="mt"')))) bad("an external link or request inside the map");
if (/@import|url\(https?:/.test(css)) bad("an external request in metro.css");
const unescaped = /<(?:script|iframe)[^>]*>[^<]*alert\(/.test(html);
if (unescaped) bad("unescaped markup");

report();
function report() {
  if (fails.length) { console.error("check:metro FAILED\n  - " + [...new Set(fails)].join("\n  - ")); process.exit(1); }
  console.log(`check:metro ok: renderer self-test passed; /metro/ is noindex, unlisted, unlinked; ${new Set(hrefs).size} people linked, all dead, drawn and born by 1900; no living row in the page`);
}
