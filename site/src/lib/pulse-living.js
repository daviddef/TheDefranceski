/* The living guard for What's new (28 December 2026): which people the page, the people strip and the feed must never show.

   It is built from THIS archive's own roster at build time, the same rows the living gates read (scripts/check-living-v2.py takes
   `living_rows = [r for r in rows if r.get("living")]`): a roster row marked `living` is a person this archive publishes by name only,
   on a noindex page. Nothing is written here by hand and no name is kept in this file.

     paths   the person's page (/person/<pid>/) and its /who/ page, if any
     slugs   the pid (a `for` link that ends in it is the same person)
     names   the roster's name for that row (a chip or a feed line that says it is dropped)
     cutoffYear  the living line from src/lib/living.js (this year minus the kit's 80); a was / now chip with a year on or after it is dropped

   Pure, with no JSON import, so scripts/test-pulse-living.mjs can run it in node on a made-up fixture. */
export function livingGuard(rows, cutoffYear) {
  const living = (rows || []).filter((r) => r && r.living);
  const paths = [], slugs = [], names = [];
  for (const r of living) {
    if (r.pid) { paths.push(`/person/${r.pid}/`); slugs.push(r.pid); }
    if (typeof r.who === "string" && r.who.startsWith("/who/")) paths.push(r.who);
    if (r.name) names.push(r.name);
  }
  return { paths, slugs, names, cutoffYear };
}
