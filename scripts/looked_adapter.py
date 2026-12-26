# -*- coding: utf-8 -*-
"""Defranceschi's adapter for the kit's tools/build_looked.py («Where we have looked», PERSON-PAGE-SPEC.md 2a).

    python3 site/node_modules/@daviddef/archive-kit/kit/tools/build_looked.py --adapter scripts/looked_adapter.py

It only says how this archive's files map onto the shape the kit builder wants (the header of build_looked.py lists it):
  rows     site/src/data/searched.json  (outcome words: found/nil/nothing/partial/blocked/pending/done/correction)
  people   site/src/data/roster.json    (every dated person; the surname is the last word of the name, places are `place` and `parish`)
  families none: this archive's families.json holds story-lines (carnia, svetvincenat), not surnames, and a place slug there would be read as a surname
  atlas    data/tree-page/atlas-data.json and place_map.json (Roots & Routes' Atlas place data)
  living   private/autolink/living.json, names only, never published; read here ONLY to refuse a register row whose text names one of them. The file is
           untracked, so it is NOT among INPUTS (CI could not hash it); without it the builder says so and builds no row it cannot check.

Outcome words: the search register's own (found, nil, nothing, partial, blocked, pending); a `correction` row is a correction to the archive's own
story, not a search, and is left out. (A reader pass over a whole volume used to be `done`; since 26 Dec 2026 the vocabulary gate files it as `nil`.)
"""
import io, json, os

OUT = "site/src/data/looked.json"
INPUTS = ["site/src/data/searched.json", "site/src/data/roster.json", "data/tree-page/atlas-data.json", "data/tree-page/place_map.json"]
PLACE_ALIAS = {}
NOT_WANTED = ()
OUTCOME = {"found": "yield", "nil": "nothing", "nothing": "nothing", "partial": "partial", "blocked": "blocked", "pending": "pending"}


def _jl(root, rel):
    with io.open(os.path.join(root, rel), encoding="utf-8") as fh:
        return json.load(fh)


def surname_of(name):
    w = str(name or "").replace("’", "'").split()
    last = w[-1] if w else ""
    return last if any(c.isalpha() for c in last) else ""   # a name that ends in a year or a number has no surname word


def load(root):
    S = _jl(root, "site/src/data/searched.json")["rows"]
    rows = []
    for r in S:
        o = OUTCOME.get(r.get("outcome"))
        if o is None:       # a correction, or an outcome word this adapter does not know: not a search, not shown
            continue
        rows.append({"src": r.get("src") or "", "what": r.get("what") or "", "when": r.get("when") or "", "outcome": o,
                     "tags": [str(t) for t in (r.get("tags") or [])], "url": r.get("url") or "", "waypoint": r.get("waypoint") or "", "key": r.get("key") or ""})
    people = []
    for p in _jl(root, "site/src/data/roster.json")["rows"]:
        people.append({"surname": surname_of(p.get("name")), "places": [x for x in (p.get("place"), p.get("parish")) if x]})
    living = []
    lp = os.path.join(root, "private", "autolink", "living.json")
    if os.path.exists(lp):
        living = [n for n in (_jl(root, "private/autolink/living.json").get("names") or []) if isinstance(n, str)]
    else:
        print("  NOTE  private/autolink/living.json is not here: no register row can be checked against the living names")
    return {"rows": rows, "holdings": [], "people": people, "families": [], "living_names": living,
            "atlas_places": _jl(root, "data/tree-page/atlas-data.json")["places"], "place_map": _jl(root, "data/tree-page/place_map.json")}
