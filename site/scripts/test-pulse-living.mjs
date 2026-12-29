/* The living guard of What's new, held on a MADE-UP fixture (28 December 2026). Run by `npm run check:pulse` after the page is checked.
   It builds a pulse the way src/lib/pulse.js does (livingGuard over roster rows) and proves that a person the roster marks `living`
   is never in the rows' «found for» chips, the people strip, the feed, or a was / now chip; and that the same fixture WITHOUT the guard
   does show them (so the test can fail). Every name and page below is invented; none is a real person. */
import { buildPulse } from "@daviddef/archive-kit/lib/pulse.js";
import { peopleOf, makeGuard, feedEntries, atomFeed } from "@daviddef/archive-kit/lib/wn.js";
import { livingGuard } from "../src/lib/pulse-living.js";

const CUT = 1946;
const roster = [
  { pid: "zz-test-living-a", name: "Qwerty Zzyzx", who: "/who/qwerty-zzyzx/", living: true },
  { pid: "zz-test-living-b", name: "Plugh Xyzzy", living: true },
  { pid: "zz-test-dead-c", name: "Quux Zzdead", b: 1850, d: 1910 },
];
const searched = [
  { when: "20 Dec 2026", outcome: "found", src: "FamilySearch — Nowhere baptisms (TEST-1)", what: "Test row one",
    for: [["/person/zz-test-living-a/", "Qwerty Zzyzx"], ["/person/zz-test-dead-c/", "Quux Zzdead"]], key: "t-1" },
  { when: "21 Dec 2026", outcome: "found", src: "FamilySearch — Nowhere marriages (TEST-2)", what: "Test row two",
    for: [["/who/qwerty-zzyzx/", "Qwerty Zzyzx"], ["/person/zz-test-living-b/", "Plugh Xyzzy"]], key: "t-2" },
  { when: "22 Dec 2026", outcome: "found", src: "FamilySearch — Nowhere burials (TEST-3)", what: "Test row three", for: [["/person/zz-test-dead-c/", "Quux Zzdead"]], key: "t-3" },
];
const corrections = [
  { when: "23 Dec 2026", what: "A test correction about the family", wasChip: "Plugh Xyzzy was the father", nowChip: "the father was Quux Zzdead", where: "[Qwerty Zzyzx](/person/zz-test-living-a/)" },
  { when: "24 Dec 2026", what: "Another test correction", wasChip: "born 1951", nowChip: "born 1850" },
  { when: "25 Dec 2026", what: "A third test correction", wasChip: "born 1849", nowChip: "born 1852" },
];
const mk = (living) => buildPulse({ searched, corrections, worklist: [], counts: { people: 3, sources: 1 }, today: "2026-12-28", ...(living ? { living } : {}) });
const LEAKS = ["zz-test-living-a", "zz-test-living-b", "Qwerty Zzyzx", "Plugh Xyzzy", "qwerty-zzyzx"];
const leaks = (text) => LEAKS.filter((x) => text.includes(x));
const surfaces = (pulse, guard) => {
  const strip = peopleOf(pulse.entries, guard);
  const items = feedEntries(pulse, { guard, limit: 50, at: (e) => "https://example.test/whats-new/#d" + e.iso });
  const atom = atomFeed(items, { site: "https://example.test/", title: "test", subtitle: "t", self: "https://example.test/whats-new.atom", page: "https://example.test/whats-new/" });
  return { strip: JSON.stringify(strip), feed: atom, entries: JSON.stringify(pulse.entries) };
};

let bad = 0;
const fail = (m) => { bad++; console.error("  FAIL  " + m); };
const spec = livingGuard(roster, CUT);
if (spec.paths.length !== 3 || spec.slugs.length !== 2 || spec.names.length !== 2 || spec.cutoffYear !== CUT) fail("livingGuard(roster) did not pick up exactly the two living rows: " + JSON.stringify(spec));
if (spec.names.includes("Quux Zzdead") || spec.slugs.includes("zz-test-dead-c")) fail("a person who is not living is in the guard");

const guarded = mk(spec), guard = makeGuard(spec);
const g = surfaces(guarded, guard);
for (const [where, text] of Object.entries(g)) { const l = leaks(text); if (l.length) fail(`a living person is in the ${where} (${l.length} of the fixture's identifiers)`); }
if (!g.strip.includes("zz-test-dead-c")) fail("the people strip lost the person who is not living (the guard drops too much)");
if (!g.feed.includes("Test row three")) fail("the feed lost an ordinary entry");
if (/born 1951/.test(g.entries)) fail("a was / now chip carrying a year on or after the living line was kept");
if (/born 1850/.test(g.entries)) fail("a chip was kept without its partner (say both or neither)");
if (!/born 1849/.test(g.entries) || !/born 1852/.test(g.entries)) fail("a pair of chips with early years was dropped");

const open = surfaces(mk(null), makeGuard({}));
if (!leaks(open.strip).length && !leaks(open.entries).length) fail("the fixture has no leak without the guard, so this test proves nothing");

if (bad) { console.error(`pulse living guard: ${bad} problem(s)`); process.exit(1); }
console.log("  ok    pulse living guard: two made-up living people are in no row chip, the people strip, the feed or a chip; the unguarded fixture shows them");
