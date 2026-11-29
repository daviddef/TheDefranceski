#!/usr/bin/env python3
"""Which plates are pictures of a record, as rows for the /snapshots/ page.

Reads   site/src/data/plates.json    the plates this archive already publishes
        site/src/data/famphotos.json the archive's own ties from a plate to a person
        site/src/data/roster.json    who is living (never tied)
Writes  sources/snapshot-rows.json   rows for kit/tools/snapshots.py

    python3 scripts/build-snapshot-rows.py            # write
    python3 scripts/build-snapshot-rows.py --check    # fail if the file is stale

THE RULE. A snapshot is a picture of a record page, or of one entry on it: a register act, a certificate, an
official paper, a printed list, a headstone. Not a portrait, a family photograph, a place, a map, a newspaper,
a modern letter or a drawing. Nothing that names a living person.

  1. The groups photographs, places and carnia are never shown.
  2. A plate in EXCLUDE or DUPLICATE_OF is never shown. The reason is beside it.
  3. A plate in registers or gologorica is shown if the newest year of the record in its title or caption is
     before 1925 (a year from 2000 on is the date of one of our own readings and is not counted), and it is not
     from a household book (those were written up for decades).
  4. Every other plate is shown only if it is in CHECKED: somebody opened the picture and looked.
  5. Anything else is HELD (counted when this runs) until somebody looks at it and adds it to CHECKED or EXCLUDE.

Nothing here is read afresh from a picture: title, source, place in the source and text are the plate's own
title, holder and caption.
"""
import argparse, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "sources", "snapshot-rows.json")

NEVER_GROUPS = {"photographs": "family photographs and portraits", "places": "places",
                "carnia": "views of places"}
RULE_GROUPS = {"registers", "gologorica"}

# Looked at on 29 November 2026.
_LOOKED = (  # by plate group
    # registers
    """
    golo-1789-maria-rosalia golo-1826-adoption golo-1826-priests golo-1826-carlo-house7
    golo-1826-house7-ten-children golo-1816-franciscus-xaverius golo-1847-etsoror golo-1851-joannes
    golo-1860-annamaria golo-1862-victor golo-1874-carlo golo-idx-leonardus10 golo-slip-two-exposures
    golo-1826-maria-barban golo-1850-two-defranceschi golo-1866-victor-typhus golo-1826-sestan-marriages
    golo-1826-domus-pair golo-1862-house4-defranceschi golo-1862-leonardus-two-wives
    golo-1862-rosa-salamon-three-brothers golo-1862-two-grah-wives golo-1862-bynames-and-marriage
    golo-1894-families golo-1894-unction-and-marriages golo-grah-second-element golo-marianna-burial-1870
    golo-baptism-margins golo-1826-nrus-domus liznjan-1879-justina-margin
    pomer-1884-catharina-lazaro-baptism pula-1894-antonius-georgius-defranceschi-baptism
    pola-navy-1871-raimund-johann-defranceschi-baptised-married-1927-sofia
    """,
    # gologorica
    """
    golo-domus-renumber
    """,
    # documents
    """
    cm1-detail kk-felix kk-ivan kk-petar kk-zdravko cert-anton-1890 roll-1949 carlo-witness nodburga-1794
    edoardo-1899 pietro-1895 reutlingen-list felix-card-colour pfullingen-legible bakar-1783 fz-petar-fiche
    fz-counselling-back fz-anton-australia fz-luise-apatride fz-petar-index fz-petar-1951 pf-zdravko-fiche
    pf-ruza-card pf-iro-letter pf-health-brazil pf-cert-zdravko pf-cert-ruza marriage-1772
    bakar-sablich-vs-j golo-1764-supanus-sacerdos golo-supana-joanna-three golo-1766-rdus-mathias
    golo-1768-petrus-antonius golo-1769-two-fathers golo-cerovlje-slip-1793 golo-canon-1774
    golo-qm-leonardi-test golo-josepha-mariana-1776 golo-canon-1775-sartor golo-mercator-1779
    golo-canon-1777-1778 golo-canonicus-et-parochus-1782 golo-deputising-1781-1782 golo-buccarensis-1783
    golo-sablich-vs-j-1783 golo-two-leonardi-sons golo-1785-both-books golo-numeral-31-test
    golo-1787-textor-uxor golo-josephus-death-1787 golo-mercator-twice gracisce-grah-house-174
    gracisce-cinrich-not-grah cerovlje-grah-house-18 cerovlje-grah-three-forms cerovlje-gracco-ver-grah
    golo-mkr-index-d-block golo-mkr-index-g-nil golo-liber-ii-structure golo-1782-deaths-nil
    grah-misan-two-parishes golo-repertorium-grah-missan golo-1862-ordo-alfabeticus golo-senes-1909
    golo-1921-house87 golo-deaths-index-stops golo-theresia-gallignana-1805
    """,
    # dp
    """
    fiche-ruza fiche-luiza carte-zdravko
    """,
    # gracisce
    """
    dapa-letter-2 status-animarum-gb status-animarum-ant ana-kalanj anton-1890 mione-index mione-1809-32
    mione-1810-1 mione-1810-21 mione-matr-index mione-matr-1808 mione-matr-1806 mione-morti-index
    mione-fede-1789 mione-consenso-1805 gracisce-fede-nascita gracisce-visitation-1732
    """,
    # liznjan
    """
    smrtni-list-grga-1931
    """,
    # graves
    """
    ana-grave ivan-grave kalanj-franjo kalanj-petar-vera-milan kalanj-mate-luka-kata kalanj-albert-ana
    kalanj-rebrovic kalanj-tomislav-judita kalanj-judita-marijan prolozac-josip-stone-1904
    imotski-grubisic-grave
    """,
    # field2026
    """
    field-golo-carlo field-carnia-ugo field-carnia-antonio field-carnia-giobatta field-carnia-old
    field-grac-defranceschi field-grac-salamon field-grac-marfan field-seget-famiglia field-seget-ettore
    field-seget-1848 field-klen-defranceski field-klen-marija-kalanj field-klen-kalanj3 field-klen-kalanj4
    field-klen-vinko pazin-h24-eleven gorto-pustetto gorto-furlani-albona gorto-soravito gorto-soravito2
    gorto-francesco-cecconi gorto-lucia-mirai gorto-vittorio gorto-rovis-giorgis gorto-fiorencis gorto-corva
    gorto-anna2022 gorto-maddalena-giorgis gorto-lice-adami gorto-isabella
    """,
)
CHECKED = {i for block in _LOOKED for i in block.split()}

# Plates left out, by reason. The reason names nobody.
_OUT = {
    "a modern letter, not a record, showing present-day personal details": "dapa-letter-1",
    "a certified copy carrying a present-day official's name and signature": "gracisce-1863",
    "may name a living person": "ivan-birth-1951 cerovlje-series-curatorum golo-reel-214-recap golo-1921-decrees "
                                "pazin-h24-daniel zdravko-plaque",
    "names or pictures children whom the archive's own captions treat as living":
        "its-cover cm1-identity petar-counselling fz-counselling carte-luiza neuhausen-list",
    "names a child born in the 1930s with no death recorded": "cm1-zara",
    "a drawn chart": "omis-chart",
    "a newspaper page, not a record": "igp-1895-p1 igp-1895-p2 edp-1893-p2 igp-1893-p1 nsp-1909-p1 nsp-1900-p2 "
                                      "igp-1894-p2 igp-1895-jun-p3",
    "a neighbouring stone in the frame carries another family's names": "blazevic-grave "
                                                                       "imotski-bitanga-radovinovic-tomb",
    "a building, a carving or a view, not a record": "field-golo-tablet field-golo-arms-madonna field-golo-shield "
        "field-golo-oval field-golo-tomb field-golo-house field-golo-loggia field-golo-ring field-golo-niche "
        "field-golo-chapel field-carnia-war field-carnia-pieve field-carnia-board field-carnia-villa "
        "field-seget-arms field-seget-villa field-seget-tomb field-seget-pinecone field-klen-memorial "
        "gorto-church gorto-yard gorto-war",
}
EXCLUDE = {i: reason for reason, ids in _OUT.items() for i in ids.split()}

# The same paper or the same stone twice: dropped -> kept. A person tie on the dropped one moves to the kept one.
DUPLICATE_OF = {
    "fiche-petar": "fz-petar-fiche",
    "petar-fiche-colour": "fz-petar-fiche",
    "fiche-zdravko": "pf-zdravko-fiche",
    "iro-eligibility": "pf-iro-letter",
    "its-pfullingen-list": "pfullingen-legible",
    "pf-zdravko-card": "carte-zdravko",
    "field-carnia-soravito": "gorto-soravito2",
    "field-carnia-francesco": "gorto-francesco-cecconi",
    "gorto-francesco1945": "gorto-francesco-cecconi",
    "kalanj-rozalija-anton": "field-klen-kalanj4",
    "kalanj-vinko-paulina": "field-klen-vinko",
    "kalanj-josip-franjo-zora": "field-klen-kalanj3",
}

# The holder line as the page prints it: the compiler is "the family" here, and one holding is spelt one way.
HOLDER_AS = {
    "David Defranceski (own photograph)": "Photographed by the family",
    "David Defranceski, field photography 2026": "Photographed by the family, 2026",
    "Arolsen Archives": "International Tracing Service / Arolsen Archives",
}
TEXT_AS = (("Photographed by David,", "Photographed by the family,"),
           ("sent to David by", "sent to the family by"),
           # italic inside bold, which the kit's renderer would print as asterisks: the same words, one mark fewer
           ("*Buich above***)**", "*Buich above*)"))

HOUSEHOLD = re.compile(r"(?i)status animarum|household book|census")
ANY_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
FRAME_LINK = re.compile(r"frame \[\d+\]\((https://www\.familysearch\.org/[^)\s]+)\)")
FS_LINK = re.compile(r"\s*\[Open this image on FamilySearch[^\]]*\]\((https://[^)\s]+)\)"
                     r"(?:\s*\*\(free account needed\)\*)?\.?")
PLACE_NOTE = re.compile(r"(?i)\b(DGS \d|M0\d{7}|waypoint\b|image \d|frame \d|ark\b)")
LEAD_PLACE = re.compile(r"\bM0\d{7}\b|\b(?:folio|register page|printed page|pages?|entry|row|lines?) "
                        r"\**\d+(?:\s?[–-]\s?\d+)?\**", re.I)

# Where a caption records the place further down than the patterns reach, the words are quoted from it. Each
# phrase must stand in the caption as written, or the build fails.
PLACE_SAID = {
    "golo-palman-salamon": ["folio 102", "M01069115", "folio 104", "M01069118"],
    "edoardo-1899": ["Atti di morte no. 28"],
    "pietro-1895": ["Atti di morte no. 19"],
    "smrtni-list-grga-1931": ["svez. I, str. 13, br. 17"],
    "marriage-1772": ["The second entry on the left-hand page"],
    "carlo-witness": ["The Pisino marriage register, 13 September 1842"],
    "pazin-h24-eleven": ["Three households under the number 24"],
    "golo-domus-renumber": ["pages 19, 43 and 44 (images M01069337, M01069361, M01069362)"],
    "golo-1846-two-exposures": ["page 82", "image M01069269", "image M01069270"],
}


def load(name):
    with open(os.path.join(ROOT, "site", "src", "data", name), encoding="utf-8") as f:
        return json.load(f)


def shown(p):
    """(True, "") or (False, reason)."""
    i, g = p["id"], p["group"]
    if g in NEVER_GROUPS:
        return False, NEVER_GROUPS[g]
    if i in DUPLICATE_OF:
        return False, "the same paper or stone as another plate shown"
    if i in EXCLUDE:
        return False, EXCLUDE[i]
    if i in CHECKED:
        return True, ""
    if g in RULE_GROUPS:
        text = p["title"] + " " + p["caption"]
        years = [int(y) for y in re.findall(r"(?<!\d)(1[5-9]\d\d)(?!\d)", text)]
        if years and max(years) < 1925 and not HOUSEHOLD.search(text + " " + p.get("holder", "")):
            return True, ""
    return False, "HELD: nobody has looked at it for this page yet"


def film_and_place(p):
    holder = p.get("holder", "").replace("’", "'").strip()
    film, *rest = [x.strip() for x in holder.split(" · ")]
    for head in ("Arolsen Archives, ", "Archivio di Stato di Udine, Stato civile napoleonico, Mione, ",
                 "Državni arhiv u Pazinu (DAPA), "):
        if film.startswith(head):
            rest.insert(0, film[len(head):])
            film = head.rstrip(", ")
    film = HOLDER_AS.get(film, film)

    caption = ANY_LINK.sub(r"\1", FS_LINK.sub("", p["caption"]))
    plain = re.sub(r"\*\*.*?\*\*", " ", caption, flags=re.S)
    notes = [n.strip().rstrip(".") for n in re.findall(r"(?<!\*)\*(?!\*)([^*]+?)(?<!\*)\*(?!\*)", plain)
             if PLACE_NOTE.search(n) and len(n) < 220]
    said = " ".join(rest + notes).lower()
    lead = []
    for m in LEAD_PLACE.finditer(caption[:200]):
        token = m.group(0).replace("*", "")
        if token.lower() not in said and token not in lead:
            lead.append(token)
    parts = rest + ([", ".join(lead)] if lead else []) + notes
    if p["id"] in PLACE_SAID:
        parts = rest + [", ".join(PLACE_SAID[p["id"]])] + notes
    where = " · ".join(parts) or "plate %s (the archive records no image or page number for it)" % p["id"]
    return film, where


def says(p):
    text = ANY_LINK.sub(r"\1", FS_LINK.sub("", p["caption"]))
    for a, b in TEXT_AS:
        text = text.replace(a, b)
    return re.sub(r"\s+", " ", text).strip()


def build():
    plates = load("plates.json")
    ties = load("famphotos.json")["map"]
    living = {r["pid"] for r in load("roster.json")["rows"] if r.get("living")}
    published = {r["pid"] for r in load("roster.json")["rows"]}
    slugs = {}
    for pid, entry in ties.items():
        if pid in published and pid not in living:
            for i in entry.get("ids", []):
                kept = DUPLICATE_OF.get(i, i)
                if pid not in slugs.setdefault(kept, []):
                    slugs[kept].append(pid)
    rows, left, problems = [], {}, []
    for p in plates:
        ok, reason = shown(p)
        if not ok:
            left.setdefault(reason, []).append(p["id"])
            continue
        if not p.get("thumb"):
            left.setdefault("cited only: no picture is kept", []).append(p["id"])
            continue
        film, where = film_and_place(p)
        if any(x not in p["caption"] for x in PLACE_SAID.get(p["id"], [])):
            problems.append("%s: a PLACE_SAID phrase is no longer in the caption" % p["id"])
        link = FS_LINK.search(p["caption"]) or FRAME_LINK.search(p["caption"])
        row = {"id": p["id"], "entry": "", "page": p["src"].lstrip("/"), "title": p["title"], "film": film,
               "where": where, "view": link.group(1) if link else "", "says": says(p),
               "slugs": slugs.get(p["id"], []), "captured": "", "note": ""}
        if re.search(r"David Defranceski|\b(?:by|to) David\b", " ".join((row["film"], row["where"], row["says"]))):
            problems.append("%s: the compiler's name is still in the row; add the wording to TEXT_AS" % p["id"])
        rows.append(row)
    return rows, left, problems


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--list", action="store_true", help="print the ids left out, under each reason")
    a = ap.parse_args()
    rows, left, problems = build()
    print("snapshot rows: %d plates shown, %d left out" % (len(rows), sum(map(len, left.values()))))
    for reason, ids in sorted(left.items(), key=lambda kv: -len(kv[1])):
        print("  %4d  %s" % (len(ids), reason))
        if a.list or reason.startswith("HELD"):
            print("        " + " ".join(ids))
    for x in problems:
        print("  FAIL", x)
    if problems:
        return 1
    text = json.dumps(rows, ensure_ascii=False, indent=1) + "\n"
    if a.check:
        have = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else None
        if have != text:
            print("  FAIL sources/snapshot-rows.json is %s: run scripts/build-snapshot-rows.py, then "
                  "kit/tools/snapshots.py --root ., and commit both" % ("missing" if have is None else "stale"))
            return 1
        return 0
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
