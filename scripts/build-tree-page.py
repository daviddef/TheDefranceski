#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The tree data behind the person pages' views (formerly the Roots & Routes page, removed 23 Nov 2026; the viewer stays at /roots/view.html), for this archive, built from this archive's own committed data.

    python3 scripts/build-tree-page.py            # rebuild data/tree-page/ (tree.json, atlas-data.json, roots.html: the viewer the person pages frame)
    python3 scripts/build-tree-page.py --check    # exit 1 if the page is older than the data it was built from

WHERE THE PEOPLE COME FROM. There is no committed GEDCOM (David's tree export carries living dates and stays outside the repo), so
the people are the archive's own: every row of roster.json, with the parent links the dossiers assert (`ptree.parents`, by pid),
the parents and children of the households, and the direct line. Nothing is read from the live tree. Identity is by record
(see roster.json's note): two rows may be one person, and the page says so by showing them as separate.

THE LIVING RULE IS NOT RE-IMPLEMENTED. `living_v2.row_is_living` decides, as everywhere else on this site, and the page adds the
tree-page skill's floor on top: nobody with no death recorded and a birth year in the last 110 years. Living and held-out people are
absent from the JSON, not hidden by the page. `scripts/check-living-data.py` and the checker in scripts/tree-page judge the output.

PLACES come from the archive's own atlas.json (coordinates from data/gazetteer.json), the country from the Record Atlas's own
`geo.country_of` (coordinates, never the importer's context), and a Record Atlas place only when it has the same name within 15 km.

Estimated years are flagged, never passed off: `bye` (born about) and `dye` (deceased, death year not recorded) show as "c. 1809" and
"1809–?", and `dya` (the recorded death year is approximate) as "1809–c.1870". A person with no year and no relative with a year is not
drawn and is counted in the report.

A PLACE OF DEATH is drawn (`dp`) only where the row says the person died there (scripts/tree_stated.py quotes the words; or a row written
«born X; died Y»). Otherwise `dp` is null and the row says so (`dpu`), with the place's name in `dpt` where the row names one the map cannot
show. The birth place, the end of a route, a residence, a burial and a «probably» are never a place of death.

The scripts in scripts/tree-page/ are the family-tree-page skill's, vendored so CI and other sessions do not depend on ~/.claude.
"""
import argparse, collections, datetime, hashlib, io, json, math, os, re, subprocess, sys, unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "site", "src", "data")
OUT = os.path.join(ROOT, "data", "tree-page")
TP = os.path.join(ROOT, "scripts", "tree-page")
EXT = os.path.join(TP, "painted-lines.ext.html")   # the five animated views (Night sky, Ink ledger, Household, Generations, Where they lived)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tree-page"))
import tree_stated as TS
NOW = datetime.date.today().year
HOST = "archive.defranceski.com"
ATLAS_CANDIDATES = [os.environ.get("RECORD_ATLAS", ""), os.path.expanduser("~/Projects/Family Projects/Record Atlas"),
                    os.path.join(os.path.dirname(ROOT), "Record Atlas")]

def jl(path): return json.load(io.open(path, encoding="utf-8"))
def fold(s): return re.sub(r"[^a-z0-9]+", " ", unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()).strip()
def head(s): return fold(str(s).split(",")[0])
def yr(v):
    try: return int(v)
    except (TypeError, ValueError): return None

INPUTS = ["roster.json", "dossiers.json", "households.json", "directline.json", "directline-pids.json", "atlas.json", "same-person.json",
          "fsrecords.json", "burials.json"]   # the last two say which years of a burial-index row are an age counted back or a burial year
def inputs_hash():
    h = hashlib.sha1()
    for n in INPUTS: h.update(io.open(os.path.join(DATA, n), "rb").read())
    h.update(io.open(os.path.join(TP, "tree-views.template.html"), "rb").read())
    h.update(io.open(os.path.join(TP, "painted-lines.ext.html"), "rb").read())
    for n in ("build-tree-page.py", "tree_stated.py"): h.update(io.open(os.path.join(ROOT, "scripts", n), "rb").read())
    for n in ("place-crosswalk.json", "shelf-cats.json"): h.update(io.open(os.path.join(ROOT, "site", "src", "data", n), "rb").read())
    return h.hexdigest()[:16]

LINES = [("carnia", "Carnia"), ("south", "S. Istria"), ("venice", "Venice"), ("abroad", "Abroad"), ("trentino", "Trentino"), ("other", "Other lines"),
         ("unplaced", "Not yet placed")]
LINE_OF = {"carnia": 0, "gologorica": 0, "married-in": 0, "south": 1, "istria": 1, "liznjan": 1, "svetvincenat": 1, "venice": 2, "corsica": 2, "abroad": 3,
           "trentino": 4, "other": 5}   # everything else shares the last colour

# A FULL DATE (a day is present, no approximation mark) in the shape the person page prints it: "1882-02-22", "1950-Mar-19" / "1971-Jul-1", or "22 February 1882" /
# "22 Feb 1882". A year alone, a year-month or an approximate value ("1875c", "c.1812") is not a full date. The roster's `b` / `d` are years only today, so this
# is a no-op until a day-level date is printed for a person; it is here so the field appears the moment one is (Record Atlas Tree Canvas, 16 Nov 2026).
FULLDATE = re.compile(r"^(?:\d{4}-(?:\d{2}|[A-Z][a-z]{2})-\d{1,2}|\d{1,2} [A-Z][a-z]{2,8} \d{4})$")
SURN = re.compile(r"\b(?:(?:de|di|da|degli|dei|del)\s+)?(?:de)?fran[cz]esch\w*|\bdefranceski\w*|\bfranceschi\w*|\bfranchesch\w*", re.I)
FEMALE_A = {"luca", "nicola", "andrea", "battista", "toma", "jaka", "ilija", "sava", "costa", "mattia", "zaccaria"}
def split_name(name):
    n = re.sub(r"\s*\([^)]*\)", "", str(name)).strip(" ,")
    m = SURN.search(n)
    if m:
        sur = n[m.start():m.end()].strip(); given = (n[:m.start()] + " " + n[m.end():]).strip(" ,")
    else:
        parts = n.split()
        sur, given = (parts[-1], " ".join(parts[:-1])) if len(parts) > 1 else ("", n)
    return (given or "?"), sur
def guess_sex(given):
    g = fold(given).split(" ")[0] if given else ""
    if not g: return "m"
    return "f" if g.endswith("a") and g not in FEMALE_A else "m"

def km(a, b):
    R = 6371; p1, p2 = math.radians(a[0]), math.radians(b[0]); dl = math.radians(b[1] - a[1]); dp = p2 - p1
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))

def find_atlas():
    for c in ATLAS_CANDIDATES:
        if c and os.path.exists(os.path.join(c, "data", "countries.json")): return c
    sys.exit("Record Atlas checkout not found; set RECORD_ATLAS")

def death_and_years(people, undrawn, roster_by_pid, about_birth, about_death, rep):
    """Run after the privacy and same-person decisions, which it must not change: it only settles the death-place keys of each drawn row and marks the years
    the sources give as approximate."""
    for n in people:
        if n.get("dp"):
            n.pop("dpu", None); n.pop("dpt", None)
            if n.get("route") and n["route"][-1][0] != n["dp"]: n["route"] = None; rep["routes_dropped_other_death_place"] += 1
        else:
            n["dp"] = None; n["dpu"] = 1; n["my"] = None; n["mye"] = 0
    for n in people + undrawn:
        ids = [n["id"]] + [a["id"] for a in n.get("also") or []]
        for year, key, flag, about in (("by", "b", "bye", about_birth), ("dy", "d", "dya", about_death)):
            if n.get(year) is None or (year == "dy" and n.get("dye")): continue
            from_ = [i for i in ids if i in roster_by_pid and yr(roster_by_pid[i].get(key)) == n[year]]
            if from_ and all(i in about for i in from_): n[flag] = True   # an exact record of the same year in a merged row keeps it exact

def apply_same(people, undrawn, living, placeholders, roster_by_pid, rep):
    """site/src/data/same-person.json: several roster rows that are ONE person are drawn as one card. The `keep` row takes the relatives of every `also` row
    (parents it lacks, spouses and children added), takes a recorded year where its own is an estimate, lists the others as `also` («recorded as»), and every
    link in the file that pointed at an `also` row is moved to `keep`. Nothing is deleted from the roster. A `maybe` row only leaves a note on the keep card.
    Refused (nothing written): an unknown or living row, a stand-in, a row in two decisions, disagreement on sex, on a RECORDED birth or death year, or on a parent."""
    path = os.path.join(DATA, "same-person.json")
    if not os.path.exists(path): return {}
    rows_ = jl(path)["rows"]
    lists = (people, undrawn, living, placeholders)
    node = {n["id"]: n for lst in lists for n in lst}
    in_people = {n["id"] for n in people}; in_dead = in_people | {n["id"] for n in undrawn}
    bad, used, redirect = [], {}, {}
    for r in rows_:
        ids = [r["keep"]] + list(r["also"])
        if len(set(ids)) != len(ids): bad.append("%s repeats an id" % r["id"])
        for i in ids:
            if i not in roster_by_pid: bad.append("%s: no roster row %s" % (r["id"], i)); continue
            if i not in in_dead: bad.append("%s: %s is not a dead person on the tree (living, stand-in, or not drawn at all)" % (r["id"], i)); continue
            if r.get("status") == "same":
                if i in used: bad.append("%s: %s is already in %s" % (r["id"], i, used[i]))
                used[i] = r["id"]
        if r.get("status") == "same" and r["keep"] not in in_people: bad.append("%s: the kept row %s is not drawn" % (r["id"], r["keep"]))
    if bad: sys.exit("SAME-PERSON RULE: %s. Nothing written." % "; ".join(bad[:6]))
    for r in rows_:
        if r.get("status") == "same":
            for o in r["also"]: redirect[o] = r["keep"]
    def rd(i): return redirect.get(i, i)
    merged = 0
    for r in rows_:
        kn = node[r["keep"]]
        if r.get("status") == "maybe":
            kn.setdefault("maybe", []).extend({"id": o, "name": (node[o].get("given", "") + " " + node[o].get("sur", "")).strip(), "page": node[o].get("page"), "why": r["why"]} for o in r["also"] if o in node)
            continue
        for o in r["also"]:
            on = node[o]; clash = []
            if kn.get("sex") and on.get("sex") and kn["sex"] != on["sex"]: clash.append("sex")
            for yv, ev in (("by", "bye"), ("dy", "dye")):
                if kn.get(yv) is not None and on.get(yv) is not None and kn[yv] != on[yv] and not kn.get(ev) and not on.get(ev): clash.append(yv)
            for par in ("father", "mother"):
                if kn.get(par) and on.get(par) and rd(kn[par]) != rd(on[par]): clash.append(par)
            if clash: sys.exit("SAME-PERSON RULE: %s: %s and %s disagree on %s. Nothing written." % (r["id"], r["keep"], o, ", ".join(clash)))
            for yv, ev, pl, pe in (("by", "bye", "bp", "bpe"), ("dy", "dye", "dp", None)):
                if on.get(yv) is not None and (kn.get(yv) is None or (kn.get(ev) and not on.get(ev))):
                    kn[yv], kn[ev] = on[yv], on.get(ev, False)
                    if on.get(pl): kn[pl] = on[pl]
                    if pe and pe in on: kn[pe] = on[pe]
                elif not kn.get(pl) and on.get(pl): kn[pl] = on[pl]
            if not kn.get("dpt") and on.get("dpt"): kn["dpt"] = on["dpt"]
            for par, gr in (("father", "fg"), ("mother", "mg")):
                if not kn.get(par) and on.get(par): kn[par] = on[par]; kn[gr] = on.get(gr)
            for fld in ("spouse", "kids"): kn[fld] = list(kn.get(fld) or []) + [x for x in (on.get(fld) or []) if x not in (kn.get(fld) or [])]
            for fld in ("srcs", "spn"):
                if on.get(fld): kn[fld] = list(kn.get(fld) or []) + [x for x in on[fld] if x not in (kn.get(fld) or [])]
            kn.setdefault("also", []).append({"id": o, "name": (on.get("given", "") + " " + on.get("sur", "")).strip(), "page": on.get("page"), "grade": r["grade"], "set": r["id"]})
            merged += 1
    for lst in lists:   # drop the merged rows, then move every link that pointed at one
        lst[:] = [n for n in lst if n["id"] not in redirect]
    for lst in lists:
        for n in lst:
            for par in ("father", "mother"):
                if n.get(par): n[par] = rd(n[par])
            for fld in ("spouse", "kids"):
                if n.get(fld) is not None:
                    seen, out = set(), []
                    for x in n[fld]:
                        x = rd(x)
                        if x != n["id"] and x not in seen: seen.add(x); out.append(x)
                    n[fld] = out
    for n in people:   # a named-only spouse who is now a linked spouse is not named twice
        if n.get("spn") and n.get("spouse"):
            have = {fold((node[x].get("given", "") + " " + node[x].get("sur", ""))) for x in n["spouse"] if x in node}
            n["spn"] = [s_ for s_ in n["spn"] if fold(s_.get("n", "")) not in have] or None
    rep["same_person_merged"] = merged
    return redirect


def plain(s):
    s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", str(s or "")); s = re.sub(r"[*_`]+", "", s)
    return re.sub(r"\s+", " ", s).strip()

DETAIL = {}   # filled by build(): who is behind each count in the report

def build(args):
    import living_v2 as L2
    atlas = args.atlas or find_atlas()
    sys.path.insert(0, os.path.join(atlas, "scripts")); import geo
    cj = jl(os.path.join(atlas, "data", "countries.json"))["countries"]
    apl = jl(os.path.join(atlas, "data", "places.json"))["places"]
    roster = jl(os.path.join(DATA, "roster.json"))["rows"]
    dossiers = jl(os.path.join(DATA, "dossiers.json"))["persons"]
    # CORRECTIONS MARKS (cx): how many rows of corrections.json name this person. A row names people only by an explicit `pids` list
    # (written by hand, where the person is plain); a count, never the words. The person page counts the same way (site/src/pages/person/[pid].astro, `CX`).
    # a row that names a person's duplicate page (roster `sameAs`) counts for the person it points to, which the same row also lists; the duplicate's own page is only a notice and prints no count
    dup_pids = {r["pid"]: r.get("sameAs") for r in roster if r.get("sameAs")}
    cx_of = collections.Counter(pid for row in jl(os.path.join(DATA, "corrections.json"))["rows"] for pid in dict.fromkeys(row.get("pids") or []) if not dup_pids.get(pid))
    households = jl(os.path.join(DATA, "households.json"))
    site_atlas = jl(os.path.join(DATA, "atlas.json"))["places"]
    rep = collections.Counter()
    detail = {"dropped": [], "inferred_place": [], "weak": []}   # who is behind each count, for the worklist rows (--worklist)

    # ---- the archive's own places: head name -> (name, lat, lon)
    sp = {}
    byhead = {}
    for p in site_atlas:
        names = [p["name"]] + list(p.get("also") or [])
        for nme in names: byhead.setdefault(head(nme), p)
        sp[p["name"]] = p
    placemap = {}
    def route_of(row):
        """The places a row names, in order. A route ("Senj → Johannesburg → Brisbane"), a `places` list, or "born X; died Y":
        the FIRST is where they were born, the LAST where they died. Read as one string, a route matched nothing and the person
        silently took a relative's place (Ivan, born Senj, appeared in Klenovica)."""
        pl = row.get("places")
        if isinstance(pl, list) and pl: parts = [str(x) for x in pl]
        else:
            s_ = str(row.get("place") or "")
            m = re.match(r"\s*born\s+(.+?)\s*;\s*died\s+(.+)", s_, re.I)
            parts = [m.group(1), m.group(2)] if m else [x.strip() for x in s_.split("→")]
        return [x for x in parts if x and x != "None"]
    def lookup(cand):
        return byhead.get(head(str(cand).split("/")[0]))
    def resolve_place(row):
        route = route_of(row)
        if route:
            p = lookup(route[0])
            if p: return p
        for cand in (row.get("parish"), row.get("placeSlug")):
            if cand and str(cand) != "None":
                p = lookup(cand)
                if p: return p
        return None
    stale = []   # entries of tree_stated.py whose words are no longer in the row: not used, and listed in the report to be read again
    def words_of(row): return plain(row.get("note")) + " || " + plain(row.get("deathSource"))
    def stated_death(row):
        """(the place on the map, None) where the row says the person died there; (None, its name) where the map cannot show it; else (None, None)."""
        pid = row["pid"]
        for table, on_map in ((TS.DEATH, True), (TS.DEATH_OFF_MAP, False)):
            if pid not in table: continue
            place, words = table[pid]
            if words not in words_of(row): stale.append(pid); return None, None
            if not on_map: return None, place
            q = lookup(place)
            if not q: sys.exit("tree_stated.py: %s: %r is not a place on the archive's map. Nothing written." % (pid, place))
            return q["name"], None
        m = re.match(r"\s*born\s+.+?\s*;\s*died\s+(.+)", str(row.get("place") or ""), re.I)
        if not m: return None, None
        q = lookup(m.group(1))
        return (q["name"], None) if q else (None, plain(m.group(1)))

    # ---- who is in
    def is_living(r):
        if r.get("living") or L2.row_is_living(r): return True   # a row the archive itself marks living (a scrubbed row has no year for the rule to read) is living: until 17 Nov 2026 only the rule was asked, and 30 such rows were named in `undrawn` as if dead
        b = yr(r.get("b")); dead = bool(r.get("d") or r.get("deathRecorded") or r.get("deceased") or r.get("deathSource"))
        return (not dead) and b is not None and b > NOW - 110
    named_dead = (set(TS.DEATH) | set(TS.DEATH_OFF_MAP) | set(TS.ABOUT_DEATH))
    bad_ = sorted(r["pid"] for r in roster if r.get("pid") in named_dead and is_living(r))
    if bad_: sys.exit("LIVING RULE: tree_stated.py records a death for %d rows the archive holds as living. Nothing written." % len(bad_))
    P, order = {}, []
    for r in roster:
        pid = r["pid"]
        if is_living(r): rep["living_withheld"] += 1; continue
        given, sur = split_name(r["name"]); b = yr(r.get("b")); d = yr(r.get("d"))
        P[pid] = dict(id=pid, given=given, sur=sur, sex=guess_sex(given), by=b, bye=False, dy=d, dye=False, row=r,
                      line=LINE_OF.get(r.get("line"), 6 if r.get("line") in ("unplaced", "unknown", None) else 5),
                      father=None, mother=None, spouse=[], kids=[])
        order.append(pid)

    # ---- sex from households
    for h in households:
        for c in h["children"]:
            if c.get("pid") in P and c.get("sex"): P[c["pid"]]["sex"] = "f" if str(c["sex"]).lower().startswith("f") else "m"

    # ---- parent links, in order of strength: the dossiers (read from a register), the households, the direct line
    parents = collections.defaultdict(list)   # child -> [parent pids in order seen]
    grade = {}   # (child, parent) -> strongest evidence behind the link: 2 read from a register, 1 the household tree, 0 an index entry only
    def add(child, par, g=0):
        if child in P and par in P and child != par:
            if par not in parents[child]: parents[child].append(par)
            grade[(child, par)] = max(g, grade.get((child, par), 0))
    VIA = {"read": 2, "tree": 1, "inferred": 1, "index": 0}
    tree_only = []   # parents the family tree (tree-links.json) gives and nothing else does: applied LAST, and only to a child with no parent at all
    for pid, v in dossiers.items():
        for q in v.get("ptree", {}).get("parents", []):
            if q.get("via") == "tree" and v.get("ptree", {}).get("parentsHref") == "/live-tree/": tree_only.append((pid, q.get("pid")))   # only those drawn from tree-links.json (older hand-graded «tree» parents keep their rank)
            else: add(pid, q.get("pid"), VIA.get(q.get("via"), 0))
    for h in households:
        pars = [x for x in (h.get("fatherPid"), h.get("motherPid")) if x]
        for c in h["children"]:
            for x in pars: add(c.get("pid"), x, VIA.get(h.get("src"), 0))
    try:   # the direct line: consecutive generations are parent and child by definition
        seq = [g.get("pid") for g in sorted(jl(os.path.join(DATA, "directline-pids.json"))["generations"], key=lambda g: g["gen"])]
        for a_, b_ in zip(seq, seq[1:]):
            if a_ and b_: add(b_, a_, 2)
    except Exception:
        rep["directline_skipped"] += 1
    for pid_, q_ in tree_only:   # a tree link never displaces a register, household or direct-line parent, and never pairs with one (a duplicate row of the same man had taken the place of the direct line's father, 18 Nov 2026)
        if pid_ not in parents: add(pid_, q_, 1)
    # sex-aware father/mother; a parent who is also a descendant would make a loop, so test before linking
    def descends(x, of, seen=None):
        seen = seen if seen is not None else set()
        for k in P[of]["kids"]:
            if k == x: return True
            if k not in seen:
                seen.add(k)
                if descends(x, k, seen): return True
        return False
    for child in list(parents):
        ps = [x for x in parents[child] if not descends(x, child)][:2]
        if not ps: continue
        if len(ps) == 2:
            m_, f_ = [x for x in ps if P[x]["sex"] == "m"], [x for x in ps if P[x]["sex"] == "f"]
            fa, mo = (m_[0], f_[0]) if m_ and f_ else (ps[0], ps[1])
        else:
            fa, mo = (ps[0], None) if P[ps[0]]["sex"] == "m" else (None, ps[0])
        P[child]["father"], P[child]["mother"] = fa, mo
        for x in (fa, mo):
            if x: P[x]["kids"].append(child)
        if fa and mo and mo not in P[fa]["spouse"]: P[fa]["spouse"].append(mo); P[mo]["spouse"].append(fa)

    # ---- years: recorded, then estimated from relatives, then from a death year, always flagged
    def from_relatives(p):
        for k in ("father", "mother"):
            if p[k] and P[p[k]]["by"]: return P[p[k]]["by"] + (30 if k == "father" else 28)
        ks = [P[k]["by"] for k in p["kids"] if P[k]["by"]]
        if ks: return min(ks) - 28
        ss = [P[s]["by"] for s in p["spouse"] if P[s]["by"]]
        return ss[0] if ss else None
    recorded = {i for i, p in P.items() if p["by"] is not None}
    for _ in range(5):
        for p in P.values():
            if p["by"] is None:
                c = from_relatives(p)
                if c is not None: p["by"], p["bye"] = c, True
    for p in P.values():
        if p["by"] is None and p["dy"] is not None: p["by"], p["bye"] = p["dy"] - 60, True
    for _ in range(3):
        for p in P.values():
            if p["by"] is None:
                c = from_relatives(p)
                if c is not None: p["by"], p["bye"] = c, True
    for p in P.values():   # an estimate from relatives that contradicts a RECORDED death year gives way to the death year
        if p["bye"] and p["dy"] is not None and not (0 <= p["dy"] - p["by"] <= 100): p["by"] = p["dy"] - 60
    for p in P.values():
        if p["by"] is not None and p["dy"] is None: p["dy"], p["dye"] = min(p["by"] + 70, NOW - 1), True
    # a link between two RECORDED years that cannot be a parent and child is dropped, not displayed; estimates never cause a drop
    for p in list(P.values()):
        for k in ("father", "mother"):
            x = p[k]
            if x and p["id"] in recorded and x in recorded and not (12 <= p["by"] - P[x]["by"] <= 75):
                P[x]["kids"].remove(p["id"]); p[k] = None; rep["links_dropped_implausible_gap"] += 1
                detail["dropped"].append({"child": p["id"], "parent": x, "child_born": p["by"], "parent_born": P[x]["by"]})
    # two recorded years that cannot be one life (over 110 years, or death before birth) are a conflict in the archive's own rows:
    # the death year is not drawn, the person is listed in the report for the research to settle
    conflicts = []
    for p in P.values():
        if p["id"] in recorded and p["dy"] is not None and not p["dye"] and p["by"] is not None and not (0 <= p["dy"] - p["by"] <= 110):
            conflicts.append({"pid": p["id"], "born": p["by"], "died": p["dy"]}); p["dy"], p["dye"] = min(p["by"] + 70, NOW - 1), True
    rep["life_span_conflicts"] = conflicts
    # a child dated more than 100 years after its parent is two people on one name, whatever the years rest on (recorded or estimated):
    # the link is dropped and listed with the dropped links, so the page never draws an edge no life could carry
    for p in P.values():
        for _k in list(p["kids"]):
            if p["by"] is not None and P[_k]["by"] is not None and P[_k]["by"] - p["by"] > 100:
                p["kids"].remove(_k)
                for _f in ("father", "mother"):
                    if P[_k][_f] == p["id"]: P[_k][_f] = None
                rep["links_dropped_implausible_gap"] += 1
                detail["dropped"].append({"child": _k, "parent": p["id"], "child_born": P[_k]["by"], "parent_born": p["by"]})
    detail["weak"] = [{"child": c, "parent": q, "grade": g} for (c, q), g in grade.items() if g == 0 and P[c]["father"] == q or g == 0 and P[c]["mother"] == q]
    for p in P.values():
        if p["dy"] is not None and p["by"] is not None and p["dy"] < p["by"]: p["dy"], p["dye"] = p["by"], True
        if p["dye"] and p["dy"] is not None:
            kd = [P[k]["by"] for k in p["kids"] if P[k]["by"]]
            if kd and p["dy"] < max(kd):
                p["dy"] = min(max(kd) + 1, p["by"] + 100, NOW - 1)
                if max(kd) - p["by"] > 100: conflicts.append({"pid": p["id"], "born": p["by"], "child_born": max(kd), "why": "a child is dated more than 100 years after the parent"})

    # nobody whose years are ESTIMATED and who would be living if the estimate were true: the page never draws a possible living person
    # (the living rule needs a recorded death for anyone born in the window; an estimated death is not a record)
    est_withheld = set()   # named afterwards as name-and-links rows (David, 17 Nov 2026), never drawn
    for pid in [i for i, p in P.items() if p["by"] is not None and p["by"] > NOW - 110 and (p["dye"] or p["bye"] and p["dy"] is None)]:
        for q in P.values():
            for k in ("father", "mother"):
                if q[k] == pid: q[k] = None
            q["kids"] = [x for x in q["kids"] if x != pid]; q["spouse"] = [x for x in q["spouse"] if x != pid]
        est_withheld.add(pid); del P[pid]; rep["living_withheld_estimated_window"] += 1
    # ---- places
    for p in P.values():
        sp_ = resolve_place(p["row"]); p["site_place"] = sp_["name"] if sp_ else None; p["bpe"] = False
        p["death_place"], p["dpt"] = stated_death(p["row"])
    for _ in range(3):
        for p in P.values():
            if p["site_place"]: continue
            for rid in [p["father"], p["mother"]] + p["spouse"] + p["kids"]:
                if rid and P[rid]["site_place"]: p["site_place"] = P[rid]["site_place"]; p["bpe"] = True; rep["placed_from_relative"] += 1; detail["inferred_place"].append({"pid": p["id"], "place": p["site_place"], "from": rid}); break
    # THE WHOLE ROUTE, NOT ITS ENDS. The roster holds a route in order ("Senj → Harare → Johannesburg → Brisbane"); until 2 November 2026 only the
    # first and the last place were drawn, so Ivan Defranceski (born Senj, Zimbabwe, South Africa, Brisbane) was drawn Senj → Brisbane as if
    # he had made one move. A roster row may carry `moves`: [{"place", "y", "est", "g"}], the year a person arrived at a stop (approximate when
    # est). The first stop is the birth place (born there, no arrival year) and a stop with no year has an undated arrival: the views draw
    # it dashed and say so. Where the row states a place of death, a route of three or more stops must end there. Where it states none, the
    # route (two or more stops) is the places the record has the person, and no stop is called the place of death. A route that does not start
    # at the person's own drawn birth place is a data question, listed in the report, not drawn.
    rep["routes_with_stops_between"] = 0; rep["routes_with_no_death_place"] = 0; rep["route_start_mismatch"] = []
    for p in P.values():
        p["route"] = None
        if not p["site_place"]: continue
        raw = route_of(p["row"]); dp = p["death_place"]
        stops = []
        for x in raw:
            q = lookup(x)
            if q and (not stops or stops[-1] != q["name"]): stops.append(q["name"])
        if len(stops) < (3 if dp else 2): continue
        if stops[0] != p["site_place"] or (dp and stops[-1] != dp) or (not dp and (p["bpe"] or not lookup(raw[0]))):
            rep["route_start_mismatch"].append(p["id"]); continue
        yrs_ = {}
        for m_ in (p["row"].get("moves") or []):
            q = lookup(m_.get("place") or "")
            if q and m_.get("y") is not None: yrs_[q["name"]] = (int(m_["y"]), 1 if m_.get("est", True) else 0)
        p["route"] = [[n, yrs_.get(n, (None, 0))[0], yrs_.get(n, (None, 0))[1]] for n in stops]
        rep["routes_with_stops_between" if dp else "routes_with_no_death_place"] += 1
    names_used = ({p["site_place"] for p in P.values() if p["site_place"]} | {p["death_place"] for p in P.values() if p.get("death_place")}
                  | {s_[0] for p in P.values() if p.get("route") for s_ in p["route"]})
    # Record Atlas ids by name within 15 km
    aidx = {}
    for x in apl:
        # the Atlas names a town "Senj (Senj)" when a region shares its name: the town is also found as "Senj", never missed for the suffix
        for nme in [x["name"], re.sub(r"\s*\([^)]*\)\s*$", "", x["name"])] + [n["n"].split(",")[0] for n in x.get("names", [])]:
            if x not in aidx.setdefault(fold(nme), []): aidx[fold(nme)].append(x)
    for nme in sorted(names_used):
        s = sp[nme]; lat, lon = s["lat"], s["lon"]; iso = geo.country_of(lat, lon)
        aid = None
        for cand in aidx.get(fold(nme), []) + [c for a_ in (s.get("also") or []) for c in aidx.get(head(a_), [])]:
            if km((lat, lon), (cand["lat"], cand["lon"])) <= 15: aid = cand["id"]; break
        placemap[nme] = {"name": nme, "lat": lat, "lon": lon, "iso": iso, "country": (cj.get(iso) or {}).get("name", iso or ""), "atlas_id": aid}
    bad = [k for k, v in placemap.items() if not v["iso"]]
    if bad: sys.exit("no country for coordinates: %s" % bad[:8])

    for p in P.values():   # a stated place of death away from the birth place is a move; its year is not recorded, so it is estimated at 60% of the life and counted
        p["my"] = None; p["mye"] = False
        if p.get("route"): continue    # the route's own stops, dated or not, replace the single estimated year
        if p["site_place"] and not p["bpe"] and p.get("death_place") and p["death_place"] != p["site_place"] and p["by"] is not None and p["dy"] is not None and p["dy"] - p["by"] > 24:
            p["my"] = p["by"] + int((p["dy"] - p["by"]) * .6); p["mye"] = True; rep["move_years_estimated"] += 1
    # ---- keep only people we can draw
    keep = {i: p for i, p in P.items() if p["by"] is not None and p["site_place"]}
    rep["not_drawn_no_year"] = sum(1 for p in P.values() if p["by"] is None)
    rep["not_drawn_no_place"] = sum(1 for p in P.values() if p["by"] is not None and not p["site_place"])
    undrawn = []   # a birth year at or after the cutoff is never printed beside a name here (the rule wants a death beside it)
    for pid, p in P.items():
        if pid in keep: continue
        r = p["row"]; who = r.get("who")
        undrawn.append({"id": pid, "name": plain(r["name"])[:80], "href": who if who and str(who).startswith("/") else None,
                        "b": (yr(r.get("b")) if yr(r.get("b")) is None or yr(r.get("b")) < L2.CUTOFF else None), "place": (plain(r.get("place")) if r.get("place") and str(r.get("place")) != "None" else None),
                        "why": "year" if p["by"] is None else "place"})
        # DETAILS (17 Nov 2026, Record Atlas Tree Canvas): the canvas draws these people as unplaced cards, so each carries the same facts a drawn person does: name,
        # sex, years (flagged when estimated), place, and the links to their relatives. Only dead people are in P, and a year at or after the cutoff is never sent.
        u = undrawn[-1]
        u.update({"given": p["given"], "sur": p["sur"], "sex": p["sex"],
                  "by": (p["by"] if p["by"] is not None and p["by"] < L2.CUTOFF else None), "bye": bool(p["bye"]) if p["by"] is not None and p["by"] < L2.CUTOFF else False,
                  "dy": (p["dy"] if p["dy"] is not None and p["dy"] < L2.CUTOFF else None), "dye": bool(p["dye"]) if p["dy"] is not None and p["dy"] < L2.CUTOFF else False,
                  "father": p["father"], "mother": p["mother"], "spouse": list(p["spouse"]), "kids": list(p["kids"])})
    undrawn.sort(key=lambda u: (u["why"], u["name"]))
    # ---- NAMED-ONLY SPOUSES. A wife or husband the archive names (the roster row's `spouse`, with how the name is known, or a household READ from
    # a register that names the other parent without a person row) but holds no record for, so the page has no node and no link for them. The canvas
    # draws them as a name-only card joined by the marriage mark (`spn`: [{"n": name, "how": how it is known}]); the roots page ignores the key.
    # Two rules: (1) only for people born by SPN_BORN_MAX, because a spouse who may be alive must never be named in a served file (the same
    # floor as the living rule, with a wide margin: a wife of a man born in 1900 is born by about 1925 and is 100); (2) a household that is only
    # an index lead, or David's own tree, is not a source for a name here, only rows read from a register and the roster's own spouse field.
    SPN_BORN_MAX = 1900
    spn_of = {}
    def _linked_spouse_matches(p, name):
        toks = set(fold(name).split())
        for s_ in p["spouse"]:
            have = set(fold(P[s_]["given"] + " " + P[s_]["sur"]).split())
            if have and len(have & toks) >= min(2, len(have)): return True
        return False
    for pid, p in keep.items():
        if p["by"] is None or p["by"] > SPN_BORN_MAX: continue
        cands = []
        sp_ = p["row"].get("spouse")
        if isinstance(sp_, dict) and sp_.get("name"): cands.append((sp_["name"], sp_.get("how")))
        elif isinstance(sp_, str) and sp_.strip(): cands.append((sp_, None))
        for h in households.get("households", households) if isinstance(households, dict) else households:
            if h.get("src") != "read": continue
            if h.get("fatherPid") == pid and h.get("mother") and not h.get("motherPid"): cands.append((h["mother"], "the mother in a household read from a register, with this person as the father"))
            if h.get("motherPid") == pid and h.get("father") and not h.get("fatherPid"): cands.append((h["father"], "the father in a household read from a register, with this person as the mother"))
        seen, out = set(), []
        for nm, how in cands:
            nm = plain(str(nm).split(",")[0]).strip()
            if not nm or fold(nm) in seen or _linked_spouse_matches(p, nm): continue
            seen.add(fold(nm)); out.append({"n": nm[:80], "how": (plain(how)[:200] if how else None)})
        if out: spn_of[pid] = out
    rep["named_spouses"] = sum(len(v) for v in spn_of.values())
    people = []
    for pid, p in keep.items():
        r = p["row"]; who = r.get("who")
        srcs = []
        for a_ in ([r.get("ark")] if r.get("ark") else []) + list(r.get("arks") or []):
            if a_ and not any(x["u"].endswith(str(a_)) for x in srcs): srcs.append({"t": "FamilySearch record " + str(a_), "u": "https://www.familysearch.org/ark:/61903/" + str(a_)})
        people.append({"id": pid, "sex": p["sex"], "given": p["given"], "sur": p["sur"], "line": p["line"], "by": p["by"], "bp": p["site_place"],
                       "dy": p["dy"], "dp": p["death_place"], "my": p["my"], "mye": 1 if p.get("mye") else 0, "route": p.get("route"), "bpe": p["bpe"], "occ": None,
                       "father": p["father"] if p["father"] in keep else None, "mother": p["mother"] if p["mother"] in keep else None,
                       "fg": grade.get((p["id"], p["father"])) if p["father"] in keep else None, "mg": grade.get((p["id"], p["mother"])) if p["mother"] in keep else None,
                       "spouse": [s for s in p["spouse"] if s in keep], "kids": [k for k in p["kids"] if k in keep],
                       "srcs": srcs[:4], "href": who if who and str(who).startswith("/") else None, "page": "/person/%s/" % pid,   # this exact person's page (every roster person id has one); href is the name index several people share
                       "bye": p["bye"], "dye": p["dye"], "note": plain(r.get("note"))[:320] or None})
        if not p["death_place"]:
            people[-1]["dpu"] = 1
            if p.get("dpt"): people[-1]["dpt"] = p["dpt"]
        if spn_of.get(pid): people[-1]["spn"] = spn_of[pid]
        # FULL DATES (bd, dd): only for the dead people `keep` lets through (never living, never withheld), the roster's own string BYTE FOR BYTE, and never an estimate.
        if FULLDATE.match(str(r.get("b") or "")) and not p["bye"]: people[-1]["bd"] = r["b"]
        if FULLDATE.match(str(r.get("d") or "")) and not p["dye"]: people[-1]["dd"] = r["d"]
        # CORRECTIONS (cx): a whole number >= 1, only for the dead people `keep` lets through (never living, never withheld); omitted when 0.
        if cx_of.get(pid): people[-1]["cx"] = cx_of[pid]
    # symmetric relations after the filter
    ids = {x["id"] for x in people}
    for x in people:
        for k in ("father", "mother"):
            if x[k] and x[k] not in ids: x[k] = None
    kid_of = {x["id"]: x for x in people}
    for x in people:
        x["kids"] = [k for k in x["kids"] if k in ids and x["id"] in (kid_of[k]["father"], kid_of[k]["mother"])]
    # ---- LIVING PEOPLE THE ARCHIVE ALREADY NAMES (David, 17 Nov 2026: "Dead and living, as asked"), for the Record Atlas Tree Canvas.
    # A living person's own page already prints a name, the relationships and a town and country (living-people standard v2). A row here carries a NAME and
    # RELATIONSHIP LINKS and stops: `{id, sex, given, sur, father, mother, spouse, kids, living: true}` (+ `surAlso`, a married name the roster already writes in brackets).
    # No year, no place, no route, no page link, no source, no corrections count, no occupation. `sex` is `u` unless a household row records it (a guess from the
    # end of a given name is Person data about a living person inferred from nothing). The roots page does not draw these rows (the template drops them on load).
    # THE PRICE, accepted by David on 17 Nov 2026: /roots/ is in the sitemap, carries no robots meta and embeds this file, so these names are searchable there.
    # Left out, never blanked: the ledger's held ids; a birth year at or after the minor line (nobody that young is published at all); anyone whose status the
    # committed row cannot decide (no birth year and no death recorded, an estimated year); anyone the archive does not name.
    living = []
    if True:
        ledger = L2.load_ledger(); held_uids = set(ledger.get("held") or []); held_pids = {pid for pid, uid in (ledger.get("people") or {}).items() if uid in held_uids}
        by_pid = {r["pid"]: r for r in roster if r.get("pid")}
        hh_sex = {c["pid"]: c.get("sex") for h in households for c in (h.get("children") or []) if isinstance(c, dict) and c.get("pid") and c.get("sex")}
        EDGE = {"mother": "parent", "father": "parent", "wife": "spouse", "husband": "spouse", "spouse": "spouse", "son": "child", "daughter": "child"}
        def undecidable(r):
            dead = bool(r.get("d") or r.get("deathRecorded") or r.get("deceased") or r.get("deathSource"))
            if r.get("bEst") or r.get("bEstRange") or r.get("bye") or r.get("dye"): return True
            return (not dead) and not r.get("b") and not r.get("living")
        live = []
        for r in roster:
            pid = r.get("pid")
            if not pid or not (is_living(r) or pid in est_withheld): continue
            if r.get("sameAs"): continue   # a duplicate page of a living person: the row it points to is the card (26 Nov 2026)
            if pid in held_pids: rep["living_named_left_out_held"] += 1; continue
            if undecidable(r) and pid not in est_withheld: rep["living_named_left_out_undecidable"] += 1; continue
            if isinstance(r.get("b"), int) and r["b"] >= L2.MINOR_BORN_FROM: rep["living_named_left_out_minor"] += 1; continue
            live.append(pid)
        live_set = set(live)
        allowed = live_set | set(P)          # a link may point only at somebody this file holds (drawn, not drawn, or a living row)
        lpar = {x: [] for x in live}; lkid = {x: [] for x in live}; lsp = {x: [] for x in live}; role = {}
        def l_parent(child, par):
            if child == par or child not in by_pid or par not in by_pid: return
            if child in lpar and par not in lpar[child]: lpar[child].append(par)
            if par in lkid and child not in lkid[par]: lkid[par].append(child)
        def l_spouse(a_, b_):
            if a_ == b_ or a_ not in by_pid or b_ not in by_pid: return
            for x, y in ((a_, b_), (b_, a_)):
                if x in lsp and y not in lsp[x]: lsp[x].append(y)
        for pid_, v in dossiers.items():
            for q in ((v.get("ptree") or {}).get("parents") or []):
                if q.get("pid"): l_parent(pid_, q["pid"])
        for h in households:
            pars = [x for x in (h.get("fatherPid"), h.get("motherPid")) if x]
            for c in (h.get("children") or []):
                if isinstance(c, dict) and c.get("pid"):
                    for x in pars:
                        l_parent(c["pid"], x)
                        if x == h.get("fatherPid"): role[(c["pid"], x)] = "father"
                        if x == h.get("motherPid"): role[(c["pid"], x)] = "mother"
            if len(pars) == 2: l_spouse(pars[0], pars[1])
        me = next((r["pid"] for r in roster if r.get("me")), None)
        if me:
            for r in roster:
                pid_, rel = r.get("pid"), str(r.get("rel") or "").strip().lower()
                if not pid_ or pid_ not in live_set or not rel or pid_ == me: continue
                kind = EDGE.get(rel)
                if kind == "parent": l_parent(me, pid_); role[(me, pid_)] = "father" if rel == "father" else "mother"
                elif kind == "child": l_parent(pid_, me)
                elif kind == "spouse": l_spouse(me, pid_)
                elif rel and rel != "this archive's compiler": rep["living_relationship_in_prose_only"] += 1
        for pid_ in live:
            r = by_pid[pid_]; given, sur = split_name(r.get("name"))
            if not (given.strip(" ?") or sur.strip()): sys.exit("LIVING NAMES: %s has no name to draw." % pid_)
            fa = mo = None; rest = []
            for q in lpar[pid_]:
                if q not in allowed: continue
                rl = role.get((pid_, q))
                if rl == "father" and fa is None: fa = q
                elif rl == "mother" and mo is None: mo = q
                else: rest.append(q)
            for q in rest:   # no source says which parent this is: a dead parent's sex is already settled in this file; a living parent's is not, so the link is dropped, counted
                sx = P[q]["sex"] if q in P else "u"
                if sx == "m" and fa is None: fa = q
                elif sx == "f" and mo is None: mo = q
                else: rep["living_parent_link_not_drawn"] += 1
            sv = str(r.get("sex") or hh_sex.get(pid_) or "").strip().lower()
            row_ = {"id": pid_, "sex": "f" if sv.startswith("f") else "m" if sv.startswith("m") else "u", "given": given if given != "?" else "", "sur": sur,
                    "father": fa, "mother": mo, "spouse": [x for x in lsp[pid_] if x in allowed], "kids": [x for x in lkid[pid_] if x in allowed], "living": True}
            extra = []
            for m_ in re.finditer(r"\(([^)]*)\)", str(r.get("name") or "")):
                t_ = m_.group(1).strip(" ,.")
                if t_ and not re.search(r"\d|\b(?:wife|husband|son|daughter|of|n[ée]e|born|house|living)\b", t_, re.I) and len(t_.split()) <= 2 and t_.lower() != sur.lower() and t_ not in extra: extra.append(t_)
            if extra: row_["surAlso"] = extra
            living.append(row_)
        living.sort(key=lambda x: x["id"])
        rep["living_named"] = len(living)
        rep["living_named_with_a_link"] = sum(1 for x in living if x["father"] or x["mother"] or x["spouse"] or x["kids"])
    # ---- STAND-INS (David, 17 Nov 2026: "Add all of them now"; research hotspots): people a household names that have no roster row, so no person page and no node:
    # a parent named in the household (`father`/`mother` with no `fatherPid`/`motherPid`) and a child with no `pid`. Each is a card with the name as written, `placeholder: true`,
    # and family links, no dates, no places. Only households read from a register or an index (never David's own tree) and only where the household starts by PH_FROM_MAX,
    # and a child only if born by PH_BORN_MAX (or undated in such a household): nobody here can be alive, so nobody needs the living rule. Links run from the stand-in to the
    # dead people (and to other stand-ins); a dead person's row does not list a stand-in (the roots page draws no stand-in, so a link to one would dangle there).
    PH_FROM_MAX, PH_BORN_MAX = 1900, 1900
    placeholders = []
    if True:
        every = {x["id"] for x in people} | {u_["id"] for u_ in undrawn} | {x["id"] for x in living}
        def slug_(t): return re.sub(r"[^a-z0-9]+", "-", fold(t)).strip("-")[:60]
        for h_ in (households.get("households", households) if isinstance(households, dict) else households):
            if h_.get("src") not in ("read", "index"): continue
            fr_ = h_.get("from")
            if not isinstance(fr_, int) or fr_ > PH_FROM_MAX: continue
            hk = slug_(h_.get("key") or (str(h_.get("father")) + " " + str(h_.get("mother"))))
            ids_ = {}
            for role_ in ("father", "mother"):
                nm_ = h_.get(role_); pidv = h_.get(role_ + "Pid")
                if pidv and pidv in every: ids_[role_] = pidv
                elif nm_ and not pidv and str(nm_).strip(): ids_[role_] = "ph-%s-%s" % (hk, role_)
            kid_ids = []
            kid_rows = []
            for k_, c_ in enumerate(h_.get("children") or []):
                if not isinstance(c_, dict): continue
                if c_.get("pid"):
                    if c_["pid"] in every: kid_ids.append(c_["pid"])
                    continue
                yv = c_.get("by") if isinstance(c_.get("by"), int) else c_.get("y") if isinstance(c_.get("y"), int) else None
                if yv is not None and yv > PH_BORN_MAX: continue
                nm_ = str(c_.get("name") or "").strip()
                if not nm_: continue
                g_, s_ = split_name(nm_)
                sx_ = str(c_.get("sex") or "").lower()
                cid = "ph-%s-c%d-%s" % (hk, k_, slug_(nm_))
                kid_rows.append({"id": cid, "sex": "f" if sx_.startswith("f") else "m" if sx_.startswith("m") else "u", "given": g_ if g_ != "?" else "", "sur": s_,
                                 "father": ids_.get("father"), "mother": ids_.get("mother"), "spouse": [], "kids": [], "placeholder": True})
                kid_ids.append(cid)
            for role_, other in (("father", "mother"), ("mother", "father")):
                pid_ = ids_.get(role_)
                if not pid_ or not pid_.startswith("ph-"): continue
                g_, s_ = split_name(str(h_.get(role_)).split(",")[0])
                placeholders.append({"id": pid_, "sex": "m" if role_ == "father" else "f", "given": g_ if g_ != "?" else "", "sur": s_,
                                     "father": None, "mother": None, "spouse": [ids_[other]] if ids_.get(other) else [], "kids": list(kid_ids), "placeholder": True})
            placeholders += kid_rows
        seen_ = set(); uniq_ = []
        for x in placeholders:
            if x["id"] in seen_: continue
            seen_.add(x["id"]); uniq_.append(x)
        placeholders = sorted(uniq_, key=lambda x: x["id"])
        rep["placeholders"] = len(placeholders)
        rep["placeholders_with_a_link"] = sum(1 for x in placeholders if x["father"] or x["mother"] or x["spouse"] or x["kids"])
    # focus: the direct line's best-connected deceased member
    def n_desc(i, seen=None):
        seen = seen if seen is not None else set()
        for k in kid_of[i]["kids"]:
            if k not in seen: seen.add(k); n_desc(k, seen)
        return seen
    def n_anc(i, seen=None):
        seen = seen if seen is not None else set()
        for k in (kid_of[i]["father"], kid_of[i]["mother"]):
            if k and k not in seen: seen.add(k); n_anc(k, seen)
        return seen
    focus, best = None, -1
    for pid, p in keep.items():
        sc = min(len(n_desc(pid)), 40) + min(len(n_anc(pid)), 40) + (25 if p["row"].get("direct") else 0)
        if sc > best: best, focus = sc, pid
    redirect = apply_same(people, undrawn, living, placeholders, {r["pid"]: r for r in roster}, rep)
    if focus in redirect: focus = redirect[focus]
    fsrec = {x["id"]: x for x in jl(os.path.join(DATA, "fsrecords.json"))}
    burial = {x["pid"]: x for x in jl(os.path.join(DATA, "burials.json"))["rows"] if x.get("pid")}
    about_birth, about_death = set(), set()
    for r in roster:
        b_, d_ = TS.from_burials(r, fsrec, burial)
        if b_: about_birth.add(r["pid"])
        if d_: about_death.add(r["pid"])
        for table, into in ((TS.ABOUT_BIRTH, about_birth), (TS.ABOUT_DEATH, about_death)):
            if r["pid"] in table:
                if table[r["pid"]] in words_of(r): into.add(r["pid"])
                else: stale.append(r["pid"])
    death_and_years(people, undrawn, {r["pid"]: r for r in roster}, about_birth, about_death, rep)
    rep["death_place_drawn"] = sum(1 for x in people if x["dp"])
    rep["death_place_not_drawn"] = sum(1 for x in people if not x["dp"])
    rep["death_place_named_off_map"] = sum(1 for x in people if x.get("dpt"))
    rep["approximate_death_year"] = sum(1 for x in people if x.get("dya"))
    rep["stated_words_no_longer_in_row"] = sorted(set(stale))
    if stale: print("tree_stated.py: the quoted words are no longer in %d row(s), so they are not used: %s" % (len(set(stale)), ", ".join(sorted(set(stale)))))
    meta = {"title": "Roots & Routes", "sub": "Every person this archive holds, by generation, place, era and relationship. Click anyone and every view follows. A dashed line is a link seen in an index entry only, not yet read from a register.",
            "living": "names", "generated": datetime.date.today().isoformat(), "inputs": inputs_hash(), "source": "the archive's own roster, dossiers, households and direct line",
            "rowLabel": "Research line", "lineLabel": "Research line"}
    tree = {"meta": meta, "lines": [{"sur": n, "host": HOST} for _, n in LINES] + [{"sur": "Other", "host": HOST}], "focus": focus, "people": people + living + placeholders, "undrawn": undrawn}
    tree["lines"] = tree["lines"][:8]
    os.makedirs(OUT, exist_ok=True)
    # the living rule, asked once more of the finished file: refuse to write it if anyone breaks it
    rows = {r["pid"]: r for r in roster}
    broken = [x["id"] for x in people if L2.row_is_living(rows[x["id"]]) or x["dye"] and x["by"] > NOW - 110 or x["by"] >= L2.CUTOFF and x["dye"]
              or any(u["b"] and u["b"] >= L2.CUTOFF for u in undrawn)]
    LIVING_KEYS = {"id", "sex", "given", "sur", "father", "mother", "spouse", "kids", "living", "surAlso"}
    drawn_ids = {y["id"] for y in people}; every_id = drawn_ids | {u_["id"] for u_ in undrawn} | {x["id"] for x in living}
    badliving = [x["id"] for x in living if set(x) - LIVING_KEYS or x["id"] in drawn_ids or x["id"] in P or not (is_living(rows[x["id"]]) or x["id"] in est_withheld)
                 or any(l_ and l_ not in every_id for l_ in [x["father"], x["mother"]] + x["spouse"] + x["kids"])]
    PH_KEYS = {"id", "sex", "given", "sur", "father", "mother", "spouse", "kids", "placeholder"}
    badph = [x["id"] for x in placeholders if set(x) - PH_KEYS or x["id"] in every_id or x["id"] in P
             or any(l_ and l_ not in every_id and l_ not in {y["id"] for y in placeholders} for l_ in [x["father"], x["mother"]] + x["spouse"] + x["kids"])]
    if badph: sys.exit("STAND-IN RULE: %d stand-in rows carry more than a name and links, repeat an id, or link outside the file, e.g. %s. Nothing written." % (len(badph), badph[:3]))
    if badliving:
        sys.exit("LIVING NAMES RULE: %d living rows carry more than a name and links, are also in the dead set, or are not living, e.g. %s. Nothing written." % (len(badliving), badliving[:3]))
    if broken: sys.exit("LIVING RULE: %d people in the output break it, e.g. %s. Nothing written." % (len(broken), broken[:3]))
    badspn = [x["id"] for x in people if x.get("spn") and (x["by"] is None or x["by"] > SPN_BORN_MAX)]   # a named-only spouse of someone born after the cutoff could be alive
    if badspn: sys.exit("NAMED-ONLY SPOUSE RULE: %d people carry a spouse name though born after %d, e.g. %s. Nothing written." % (len(badspn), SPN_BORN_MAX, badspn[:3]))
    json.dump(tree, io.open(os.path.join(OUT, "tree.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump(placemap, io.open(os.path.join(OUT, "place_map.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    deg = collections.Counter(("orphan" if not (x["father"] or x["mother"] or x["kids"] or x["spouse"]) else "linked") for x in people)
    rep = dict(rep); rep.update({"roster_rows": len(roster), "people_drawn": len(people), "places": len(placemap), "in_record_atlas": sum(1 for v in placemap.values() if v["atlas_id"]),
                "estimated_birth": sum(1 for x in people if x["bye"]), "estimated_death": sum(1 for x in people if x["dye"]),
                "linked": deg["linked"], "orphans": deg["orphan"], "parent_links": sum(1 for x in people if x["father"]) + sum(1 for x in people if x["mother"]),
                "focus": focus})
    json.dump(rep, io.open(os.path.join(OUT, "tree.report.json"), "w"), indent=1)
    detail["names"] = {i: {"name": plain(p["row"]["name"])[:80], "b": yr(p["row"].get("b")), "href": p["row"].get("who") if str(p["row"].get("who") or "").startswith("/") else None}
                       for i, p in P.items() if p["by"] is not None and p["by"] < L2.CUTOFF}   # nobody born at or after the living cutoff is named
    detail["drawn"] = sorted(keep)
    DETAIL.update(detail)
    print(json.dumps(dict(rep), indent=1))
    return atlas

def worklist_rows(rep):
    """The research the tree page turns up, as rows for site/src/data/worklist.json. Rows carry `gen` so a re-run replaces them in place."""
    D = DETAIL; N = D["names"]; drawn = set(D["drawn"])
    def nm(i):
        n = N.get(i)
        if not n: return "*a person born too recently to name here*"
        return ("[%s](%s)" % (n["name"], n["href"]) if n["href"] else n["name"])
    def table(head, rows, more=None, cap=25):
        out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows[:cap]]
        if len(rows) > cap: out.append("\n*…and %d more; the full list is rebuilt with `python3 scripts/build-tree-page.py --worklist`.*" % (len(rows) - cap))
        return "\n".join(out)
    today = datetime.date.today().isoformat()
    base = dict(state="next", owner="this archive", since=today, covers=[])
    rows = []
    conf = [c for c in rep["life_span_conflicts"]]
    def why(c):
        if "child_born" in c: return "a child is dated %d years later (%d)" % (c["child_born"] - c["born"], c["child_born"])
        return "recorded death %s is over 110 years after the birth, or before it" % c["died"]
    rows.append(dict(gen="roots-routes:conflicts", what="The tree: %d people whose recorded dates cannot be one life" % len(conf), **base,
        note="**The archive's own rows disagree with themselves.** Either two people are one row, or a year is a misreading, or a child belongs to a different parent. The tree page keeps the person and does not trust the impossible date. Open the person and the register behind each date.\n\n"
        + table(["person", "born", "the conflict"], [(nm(c["pid"]), c["born"], why(c)) for c in conf])))
    dr = [d for d in D["dropped"]]
    rows.append(dict(gen="roots-routes:dropped", what="The tree: %d parent links dropped because the two recorded years cannot be parent and child" % len(dr), **base,
        note="**A link was asserted by a dossier or a household, but the recorded birth years put parent and child less than 12 or more than 75 years apart, so the tree page does not draw it.** Either the link is wrong (two people with one name) or a year is. Each needs the page it came from.\n\n"
        + table(["child", "born", "asserted parent", "born"], [(nm(d["child"]), d["child_born"], nm(d["parent"]), d["parent_born"]) for d in dr])))
    wk = [w for w in D["weak"] if w["child"] in drawn and w["parent"] in drawn]
    line = set()
    try:
        line = {g.get("pid") for g in jl(os.path.join(DATA, "directline-pids.json"))["generations"]}
    except Exception: pass
    wl = sorted([w for w in wk if w["child"] in line or w["parent"] in line], key=lambda w: (N.get(w["child"], {}).get("b") or 9999))
    rows.append(dict(gen="roots-routes:weak", what="The tree: %d parent links rest on an index entry only; read the register behind them" % len(wk), **base,
        note="**These links are drawn as dashed lines in the tree views on each person's page.** Each was seen in an index or a household built from index entries, and no register page has been read to confirm the parents.\n\n"
        "**%d of them touch the direct line, and those are worth doing first:**\n\n" % len(wl)
        + table(["child", "born", "index-only parent", "born"], [(nm(w["child"]), N.get(w["child"], {}).get("b") or "?", nm(w["parent"]), N.get(w["parent"], {}).get("b") or "?") for w in wl])))
    ip = [x for x in D["inferred_place"] if x["pid"] in drawn]
    rows.append(dict(gen="roots-routes:inferred", what="The tree: %d people drawn at a place taken from a relative, not recorded" % len(ip), **base,
        note="**These people have a birth year and no place of their own, so the tree page puts them where their parent, spouse or child was (marked with an asterisk).** Each needs its own record.\n\n"
        + table(["person", "born", "drawn at", "taken from"], [(nm(x["pid"]), N.get(x["pid"], {}).get("b") or "?", x["place"], nm(x["from"])) for x in ip])))
    rows.append(dict(gen="roots-routes:undrawn", what="The tree: %d people are not drawn yet (%d with no year, %d with no place)" % (rep["not_drawn_no_year"] + rep["not_drawn_no_place"], rep["not_drawn_no_year"], rep["not_drawn_no_place"]), **base,
        note="**Anyone with no birth year (own or from a relative) or no place is left off the picture and listed in its *Not drawn yet* tab.** The fastest way to shrink the number is a person who links two people already drawn: a year or a place for them also places their relatives.\n\n"
        "Each of them has a page of their own."))
    return rows

def write_worklist(rep):
    path = os.path.join(DATA, "worklist.json")
    w = jl(path); have = {r.get("gen"): r for r in w["rows"] if r.get("gen")}
    fresh = worklist_rows(rep); n = max(r["n"] for r in w["rows"])
    for r in fresh:
        old = have.get(r["gen"])
        if old: r["n"], r["since"], r["state"] = old["n"], old.get("since", r["since"]), old["state"]; w["rows"][w["rows"].index(old)] = r
        else: n += 1; r["n"] = n; w["rows"].insert(0, r)
    io.open(path, "w", encoding="utf-8").write(json.dumps(w, ensure_ascii=False, indent=2) + "\n")
    print("worklist: %d tree-page rows written (%s)" % (len(fresh), ", ".join(r["gen"] for r in fresh)))

def link_map(ad):
    """Join each Roots & Routes place to its marker on /map/ (site/src/data/place-crosswalk.json, scripts/build-place-crosswalk.py) and the shelf state the map shows.
    A place is linked only when the crosswalk matched it to ONE marker (status ok or offset); ATLAS.site carries the link base and the state labels."""
    X = {r["rr"]: r for r in jl(os.path.join(ROOT, "site", "src", "data", "place-crosswalk.json"))["places"]}
    S = jl(os.path.join(ROOT, "site", "src", "data", "shelf-cats.json"))["states"]
    d = jl(ad); n = 0
    for p in d["places"]:
        r = X.get(p["n"])
        p.pop("mp", None); p.pop("sh", None)
        if r and r.get("map") and r["status"] in ("ok", "offset"):
            p["mp"] = r["map"]; n += 1
            if r.get("shelf"): p["sh"] = r["shelf"]
    d["site"] = {"mapBase": "/map/?at=", "shelf": {k: [lab, col] for k, lab, col in S}}
    io.open(ad, "w", encoding="utf-8").write(json.dumps(d, ensure_ascii=False, separators=(",", ":")))
    print("link-map: %d of %d places carry a marker on /map/" % (n, len(d["places"])))

def write_roots_links(tree):
    """site/public/roots-links.json: the people Roots & Routes DRAWS (one id each). the person pages (site/src/pages/person/[pid].astro) frame the views
    only for those: a person the viewer withholds (living, possibly living) or cannot place would be a frame of nothing. (Until 23 Nov 2026 /map/ read it too, for its
    'in Roots & Routes' links, which went with the page.)"""
    ids = sorted(p["id"] for p in jl(tree)["people"] if not (p.get("living") or p.get("placeholder")))   # a living row is a name and links for the Record Atlas canvas; the roots page does not draw it
    out = {"note": "The people Roots & Routes draws, by person id. Made by scripts/build-tree-page.py; do not edit by hand.", "people": ids}
    io.open(os.path.join(ROOT, "site", "public", "roots-links.json"), "w", encoding="utf-8").write(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    print("roots-links: %d people" % len(ids))

def write_gaps(tree, ad):
    """What is missing for each person and where to look (scripts/tree-page/gaps.py), written into tree.json as p.gaps for the person card's 'What's missing' list."""
    import gaps as G
    t = jl(tree); allg, _ = G.all_gaps(tree, ad); n = 0
    for p in (x for x in t["people"] if not (x.get("living") or x.get("placeholder"))):
        g = [{"k": x["kind"], "t": x["text"], "l": [{"w": l["what"], "u": l["url"], "y": "%s–%s" % (l["from"], l["to"]), "b": l["by"], "p": l["place"]} for l in x["look"]]} for x in allg.get(p["id"], [])]
        if g: p["gaps"] = g; n += 1
        else: p.pop("gaps", None)
    io.open(tree, "w", encoding="utf-8").write(json.dumps(t, ensure_ascii=False, separators=(",", ":")))
    print("gaps: %d of %d people have a 'what's missing' list" % (n, sum(1 for x in t["people"] if not (x.get("living") or x.get("placeholder")))))

def write_gap_rows(tree, ad):
    """One worklist row per birthplace with five or more people who have an actionable gap (no parents, an index-only parent link), one row for the smaller places,
    and one each for estimated birth years and children with no spouse. Rows are tagged roots-routes:gap:* and replaced in place; rows for a place that no longer qualifies are removed."""
    import gaps as G
    t = jl(tree); allg, _ = G.all_gaps(tree, ad); P = {p["id"]: p for p in t["people"] if not (p.get("living") or p.get("placeholder"))}
    today = datetime.date.today().isoformat(); base = dict(state="next", owner="this archive", since=today, covers=[])
    def link(p): return "[%s](%s)" % ((p["given"] + " " + p["sur"]).strip(), p["page"]) if p.get("page") else (p["given"] + " " + p["sur"]).strip()
    def table(head, rows, cap=30):
        out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows[:cap]]
        if len(rows) > cap: out.append("\n*…and %d more, each listed in the *What is missing* box on their own pages.*" % (len(rows) - cap))
        return "\n".join(out)
    def look(ids, want):
        seen = {}
        for i in ids:
            for x in allg[i]:
                if x["kind"] in want:
                    for l in x["look"]: seen.setdefault((l["what"], l["by"]), l)
        return "; ".join("%s (%s, %s–%s)" % (k[0].strip(), k[1], l["from"], l["to"]) for k, l in list(seen.items())[:4]) or "no collection is listed for this place yet — check Record Atlas"
    by_place = collections.defaultdict(list)
    for i, v in allg.items():
        if any(x["kind"] in ("parents", "parent_index") for x in v): by_place[P[i]["bp"]].append(i)
    rows = []; small = []
    for place, ids in sorted(by_place.items(), key=lambda kv: -len(kv[1])):
        ids.sort(key=lambda i: (P[i]["line"] != 0, P[i]["by"]))
        if len(ids) < 5: small += ids; continue
        kinds = lambda i: ", ".join("no parents" if x["kind"] == "parents" else "parent link from an index only" for x in allg[i] if x["kind"] in ("parents", "parent_index"))
        rows.append(dict(gen="roots-routes:gap:" + re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", place).encode("ascii", "ignore").decode().lower()).strip("-"),
            what="The tree: find the missing parents of %d people born at %s" % (len(ids), place), **base,
            note="**%d people born at %s have no parents recorded or only an index-entry link.** Direct-line people are listed first. Where to look: %s.\n\n" % (len(ids), place, look(ids, ("parents", "parent_index")))
            + table(["person", "born", "gap"], [(link(P[i]), P[i]["by"], kinds(i)) for i in ids])))
    if small:
        rows.append(dict(gen="roots-routes:gap:other-places", what="The tree: find the missing parents of %d people born at the %d smaller places" % (len(small), len({P[i]["bp"] for i in small})), **base,
            note="**These places each have fewer than five people with this gap.** Where to look: see the *What is missing* box on each person's own page.\n\n" + table(["person", "born at", "born"], [(link(P[i]), P[i]["bp"], P[i]["by"]) for i in small])))
    ey = sorted((i for i, v in allg.items() if any(x["kind"] == "birth_year" for x in v)), key=lambda i: P[i]["by"])
    rows.append(dict(gen="roots-routes:gap:birth-years", what="The tree: %d birth years are estimates, not recorded dates" % len(ey), **base,
        note="**Each of these people is drawn at an estimated birth year.** A baptism or birth entry replaces the estimate.\n\n" + table(["person", "estimated", "born at"], [(link(P[i]), P[i]["by"], P[i]["bp"]) for i in ey])))
    ns = sorted((i for i, v in allg.items() if any(x["kind"] == "spouse" for x in v)), key=lambda i: P[i]["by"])
    rows.append(dict(gen="roots-routes:gap:spouses", what="The tree: %d people have children recorded but no spouse" % len(ns), **base,
        note="**The marriage record would name the other parent and often both sets of grandparents.**\n\n" + table(["person", "born", "born at"], [(link(P[i]), P[i]["by"], P[i]["bp"]) for i in ns])))
    path = os.path.join(DATA, "worklist.json"); w = jl(path)
    have = {r.get("gen"): r for r in w["rows"] if r.get("gen")}; keep = {r["gen"] for r in rows}
    w["rows"] = [r for r in w["rows"] if not (str(r.get("gen", "")).startswith("roots-routes:gap:") and r["gen"] not in keep)]
    n = max(r["n"] for r in w["rows"])
    for r in rows:
        old = have.get(r["gen"])
        if old: r["n"], r["since"], r["state"] = old["n"], old.get("since", r["since"]), old["state"]; w["rows"][w["rows"].index(old)] = r
        else: n += 1; r["n"] = n; w["rows"].insert(0, r)
    io.open(path, "w", encoding="utf-8").write(json.dumps(w, ensure_ascii=False, indent=2) + "\n")
    print("worklist: %d gap rows written (%d places with five or more, %d people at smaller places)" % (len(rows), len(rows) - 3, len(small)))

def run(cmd):
    print("$", " ".join(os.path.relpath(c, ROOT) if os.path.isabs(c) and c.startswith(ROOT) else c for c in cmd))
    r = subprocess.run(cmd)
    if r.returncode: sys.exit(r.returncode)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--check", action="store_true"); ap.add_argument("--atlas"); ap.add_argument("--worklist", action="store_true", help="also write the research rows into site/src/data/worklist.json")
    a = ap.parse_args()
    if a.check:
        try: have = jl(os.path.join(OUT, "tree.json"))["meta"]["inputs"]
        except Exception: print("tree page: not built yet. python3 scripts/build-tree-page.py"); sys.exit(1)
        if have != inputs_hash(): print("tree page is STALE: the roster, dossiers, households, atlas or builder changed since it was built.\n  python3 scripts/build-tree-page.py"); sys.exit(1)
        print("tree page is current"); return
    atlas = build(a) or a.atlas
    if a.worklist: write_worklist(jl(os.path.join(OUT, "tree.report.json")))
    py = sys.executable; tree = os.path.join(OUT, "tree.json"); pm = os.path.join(OUT, "place_map.json"); ad = os.path.join(OUT, "atlas-data.json"); page = os.path.join(OUT, "roots.html")
    run([py, os.path.join(TP, "build_atlas_data.py"), "--atlas", atlas, "--tree", tree, "--place-map", pm, "--out", ad])
    link_map(ad)
    write_roots_links(tree)
    write_gaps(tree, ad)
    if a.worklist: write_gap_rows(tree, ad)
    run([py, os.path.join(TP, "build_page.py"), "--template", os.path.join(TP, "tree-views.template.html"), "--tree", tree, "--atlas-data", ad, "--out", page, "--ext", EXT])
    # 23 Nov 2026: the /roots/ page (its roots.embed.html fragment) was removed; roots.html stays, it is the viewer behind /roots/view.html.
    run([py, os.path.join(TP, "check_tree_page.py"), "--tree", tree, "--atlas-data", ad, "--page", page])

if __name__ == "__main__": main()
