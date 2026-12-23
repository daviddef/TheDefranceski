#!/usr/bin/env python3
"""Rebuild site/src/data/searchindex.json from the data files.

Idempotent: drops the kinds this script owns, then regenerates them.
Run it after any change to roster.json or to a narrative data file, so
that every person in the roster is findable in the search box.

    python3 scripts/build-search-index.py
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "site", "src", "data")
sys.path.insert(0, os.path.join(ROOT, "site", "node_modules", "@daviddef", "archive-kit", "kit", "tools"))
from searchkit import fold   # noqa: E402  the same folding the search box applies to what is typed
OWNED = {"Person", "Register reading", "Register entry"}

def p(name): return os.path.join(DATA, name)
def load(name):
    with open(p(name)) as f: return json.load(f)

def plain(s):
    """Strip the markdown the narrative rows are written in."""
    s = re.sub(r"[*_`>#]", " ", str(s or ""))
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"[«»·—–]", " ", s)
    return re.sub(r"\s+", " ", s).strip()

idx = load("searchindex.json")
kept = [x for x in idx if x.get("k") not in OWNED]

# ---- every person in the roster ----
roster = load("roster.json")
LINE = dict(roster.get("legend") or [])
people = []
for r in roster["rows"]:
    # A living person is noindex (living-people standard v2, 16 October 2026), and a page that
    # keeps itself out of the search engines is kept out of this archive's own search as well.
    if r.get("living"):
        continue
    yrs = "–".join([str(r["b"]) if r.get("b") else "", str(r["d"]) if r.get("d") else ""]).strip("–")
    sub = " · ".join([x for x in (r.get("place") or "", yrs) if x]) or "no place recorded"
    q = " ".join([
        r["name"], r.get("place") or "", yrs, r.get("note") or "",
        r.get("parish") or "", r.get("line") or "", LINE.get(r.get("line"), ""),
        roster["srclabel"].get(r["src"], r["src"]),
    ])
    people.append({
        "k": "Person",
        "t": r["name"],
        "s": sub,
        # A Person result opens THAT person's page (24 Dec 2026). It used to open the name page (/who/...) or a section page, so 3 of 3,341
        # results reached a /person/ page; the name page is for telling people of one name apart, and is one click away from the person's page.
        "h": ("/person/%s/" % r["pid"]) if r.get("pid") else (r.get("who") or r.get("href") or "/people/"),
        "q": fold(plain(q)),
    })

# ---- the narrative sections that hold register readings ----
readings = []
SECTIONS = [
    ("fiume.json", ("rows", "more", "rovinj", "vodnjan"), "/fiume-1626/"),
    ("omis.json", ("rows", "zadarpalace"), "/omis-line/"),
    ("atsea.json", ("rows",), "/at-sea/"),
    ("america.json", ("rows",), "/the-eleven/"),
]
for fn, keys, href in SECTIONS:
    if not os.path.exists(p(fn)): continue
    doc = load(fn)
    for key in keys:
        sec = doc.get(key)
        rows = sec.get("rows") if isinstance(sec, dict) else sec
        if not isinstance(rows, list): continue
        head = sec.get("heading") if isinstance(sec, dict) else doc.get("title", "")
        for row in rows:
            if not isinstance(row, dict) or not row.get("lab"): continue
            body = " ".join(plain(row.get(k)) for k in ("q", "why", "text") if row.get(k))
            readings.append({
                "k": "Register reading",
                "t": plain(row["lab"]),
                "s": plain(head or doc.get("title", "")),
                "h": href,
                "q": fold(plain(row["lab"]) + " " + body)[:1400],
            })

# ---- every entry of the register volumes (/volumes/<waypoint>/#eN), same order and numbering as the page ----
entries_out = []
if os.path.exists(p("register-entries.json")):
    reg = load("register-entries.json")
    for wp, v in reg["volumes"].items():
        ev = sorted([e for e in reg["entries"] if e["wp"] == wp and e.get("status") == "confirmed"],
                    key=lambda e: (e.get("date_iso") or "", e["image"]))
        for i, e in enumerate(ev, 1):
            who = " ".join(pp["name"] for pp in e.get("people", []))
            entries_out.append({
                "k": "Register entry",
                "t": "%s, %s %s" % (e["form"], e["event"], e["date"]),
                "s": "%s · %s" % (v["place"], plain(v["title"])[:60]),
                "h": "/volumes/%s/#e%d" % (wp, i),
                "q": fold(plain(" ".join([e["form"], e["event"], e["date"], v["place"], who, e.get("note") or ""])))[:1400],
            })

out = kept + people + readings + entries_out
with open(p("searchindex.json"), "w") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)

print(f"kept {len(kept)} · people {len(people)} · readings {len(readings)} · register entries {len(entries_out)} · total {len(out)}")
