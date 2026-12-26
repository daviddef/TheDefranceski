#!/usr/bin/env python3
"""Every found row says WHO it found, or says out loud why nobody.

David, 26 December 2026: "I NEED TO KEEP REMINDING YOU TO UPDATE AND CREATE NEW PEOPLE PAGES."
The row-pages gate (kit check_row_pages.py) accepts `"nobody": true` with no reason, which made
"no person" the cheapest way to close a row. From 2026-12-26 this check judges every searched.json
row that reads as found:

  * it names the people it is about in `for` (each path a `/person/<pid>/` that is a roster row), OR
  * it says `"nobody": true` AND gives `"nobodyWhy"`: one sentence, at least 25 characters, that
    says what was read and why no new or changed person came out of it. `logOnly` alone is not enough.

A session cannot be made to find people it did not look for; this only makes skipping them a
sentence somebody had to write. Older rows are not backfilled and no old row is edited (an edit
changes its Atlas key).

Usage: scripts/check-found-people.py [--self-test]   Exit 1 on a violation.
"""
import json, re, sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "site", "src", "data")
FROM = (2026, 12, 26)
MON = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
FOUND = {"found", "yield", "hit"}
# Written the morning this check was, before it existed; editing a row changes its Atlas key, so they stand.
GRANDFATHERED = {"src/vizinada-births-9r26-16n-reader-pass-26-dec-2026", "src/bribir-births-9rkb-j49-reader-pass-26-dec-2026"}

def when(s):
    s = (s or "").strip().lower()
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m: return tuple(int(x) for x in m.groups())
    m = re.match(r"(\d{1,2})\s+([a-z]{3})[a-z]*\.?\s+(\d{4})", s)
    if m and m.group(2) in MON: return (int(m.group(3)), MON[m.group(2)], int(m.group(1)))
    return None

def judge(rows, pids):
    bad = []
    for r in rows:
        if (r.get("outcome") or "").lower() not in FOUND: continue
        w = when(r.get("when"))
        if not w or w < FROM: continue
        key = r.get("key") or r.get("src", "")[:60]
        if key in GRANDFATHERED: continue
        people = r.get("for") or []
        if people:
            for p in people:
                m = re.match(r"^/person/([^/]+)/$", p[0] if p else "")
                if not m: bad.append((key, "for: %r is not a /person/<pid>/ path" % (p[:1],)))
                elif m.group(1) not in pids: bad.append((key, "for: %s is not a roster row" % m.group(1)))
        elif r.get("nobody"):
            if len((r.get("nobodyWhy") or "").strip()) < 25:
                bad.append((key, "nobody:true needs nobodyWhy (>= 25 characters): what was read, and why no person came out"))
        else:
            bad.append((key, "found row names nobody: give `for` (person pages) or `nobody` + `nobodyWhy`"))
    return bad

def main():
    rows = json.load(open(os.path.join(DATA, "searched.json")))["rows"]
    pids = {p["pid"] for p in json.load(open(os.path.join(DATA, "roster.json")))["rows"]}
    if "--self-test" in sys.argv:
        t = [{"outcome": "found", "when": "27 Dec 2026", "key": "a"},
             {"outcome": "found", "when": "27 Dec 2026", "key": "b", "nobody": True},
             {"outcome": "found", "when": "27 Dec 2026", "key": "c", "for": [["/person/zzz/", "Z"]]},
             {"outcome": "found", "when": "2026-12-27", "key": "d", "nobody": True, "nobodyWhy": "Read the whole page; every name on it was already held."},
             {"outcome": "found", "when": "1 Dec 2026", "key": "e"},
             {"outcome": "found", "when": "27 Dec 2026", "key": "f", "for": [["/person/x/", "X"]]}]
        got = sorted(k for k, _ in judge(t, {"x"}))
        assert got == ["a", "b", "c"], got
        print("check-found-people: self-test ok (plants a, b, c fail; d, e, f pass)"); return 0
    bad = judge(rows, pids)
    n = sum(1 for r in rows if (r.get("outcome") or "").lower() in FOUND and (when(r.get("when")) or (0,)) >= FROM)
    if bad:
        print("check-found-people: FAIL — %d of %d found row(s) since 26 Dec 2026 name nobody:" % (len(bad), n))
        for k, why in bad: print("  - %s: %s" % (k, why))
        return 1
    print("check-found-people: ok — %d found row(s) since 26 Dec 2026, each names its people or says why not" % n)
    return 0

if __name__ == "__main__": sys.exit(main())
