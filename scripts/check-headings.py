#!/usr/bin/env python3
"""A person page's heading is split between matched brackets, and loses no word.

Written 1 December 2026. Fifteen person pages printed half a name in the heading
and, under it, a fragment ending in a «)» that nothing had opened: the split cut
at the first «(» and the last «)», so a name with two bracketed parts was cut
through the middle of the first. Nothing in the build read a heading, so it
stayed.

This reads the BUILT person pages, not the function that splits them:

  1. every roster row has a built page, and there is at least one;
  2. the heading, the line under it and the name in the family chart each have
     matched brackets;
  3. on a page that is not a living person's, the heading and its bracketed line
     put back together are the roster's name, word for word (case apart: the kit
     lowers an ALL-CAPS surname for display). A duplicate's page carries the
     bracketed part at the head of its dek instead. A living person's page drops
     the bracketed part on purpose, so only rule 2 applies to it.

  python3 scripts/check-headings.py --dist site/dist
  python3 scripts/check-headings.py --self-test     # plants each fault
"""
import argparse, contextlib, html, io, json, os, re, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROSTER = os.path.join(ROOT, "site", "src", "data", "roster.json")

H1 = re.compile(r"<h1\b[^>]*>(.*?)</h1>", re.S)
QUAL = re.compile(r'<p\b[^>]*class="pqual\b[^"]*"[^>]*>(.*?)</p>', re.S)
DEK = re.compile(r'<p\b[^>]*class="dek\b[^"]*"[^>]*>(.*?)</p>', re.S)
CHART = re.compile(r'class="tier self\b.*?<span\b[^>]*class="nm\b[^"]*"[^>]*>(.*?)</span>', re.S)
LIVING = re.compile(r'<article\b[^>]*\bdata-living="1"')


def text(fragment):
    """What a reader sees: tags gone, entities read, runs of space made one."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", fragment)).split())


def matched(s):
    depth = 0
    for c in s:
        depth += (c == "(") - (c == ")")
        if depth < 0:
            return False
    return depth == 0


def same(a, b):
    """The same words in the same order; only case, spacing, and space just inside a bracket may differ."""
    def norm(s):
        s = " ".join(s.split()).casefold()
        return re.sub(r"\s*([()])\s*", r"\1", s)
    return norm(a) == norm(b)


def judge(page, row):
    """The faults of one built page against its roster row."""
    faults = []
    h = H1.search(page)
    if not h:
        return ["no heading"]
    head = text(h.group(1))
    q = QUAL.search(page)
    qual = text(q.group(1)) if q else ""
    c = CHART.search(page)
    for what, s in (("heading", head), ("line under it", qual), ("chart name", text(c.group(1)) if c else "")):
        if not matched(s):
            faults.append(f"{what} has an unmatched bracket: «{s}»")
    if LIVING.search(page) or row.get("living"):
        return faults
    name = row["name"]
    if row.get("sameAs"):
        # A duplicate's page has the site's own header: the heading is the name, then «, years»; a bracketed part split off opens the dek.
        d = DEK.search(page)
        dek = text(d.group(1)) if d else ""
        forms = [name] + [name[:len(name) - len(dek[:i]) - 2].rstrip() for i, ch in enumerate(dek)
                          if ch == "." and name.casefold().endswith(f"({dek[:i]})".casefold())]
        if not any(same(head, f) or head.casefold().startswith(f.casefold() + ", ") for f in forms):
            faults.append(f"heading «{head}» and the dek do not make up the name «{name}»")
    elif not same(f"{head} ({qual})" if qual else head, name):
        faults.append(f"heading «{head}» and line «{qual}» do not make up the name «{name}»")
    return faults


def check(dist, rows):
    rows = [r for r in rows if r.get("pid")]
    bad, seen = [], 0
    for r in rows:
        p = os.path.join(dist, "person", r["pid"], "index.html")
        if not os.path.exists(p):
            bad.append((r["pid"], "no built page"))
            continue
        seen += 1
        with open(p, encoding="utf-8") as f:
            bad += [(r["pid"], x) for x in judge(f.read(), r)]
    if not seen:
        print(f"  FAIL  headings   no person page found under {dist}; a check that cannot look does not pass")
        return 1
    if bad:
        for pid, why in bad[:20]:
            print(f"  FAIL  headings   /person/{pid}/ — {why}")
        print(f"  FAIL  headings   {len(bad)} fault(s) on {len({p for p, _ in bad})} page(s)")
        return 1
    print(f"  ok    headings   {seen} person pages: brackets matched, and no word of a name lost or moved")
    return 0


def self_test():
    two = {"pid": "a", "name": "Anna Rossi (de Verdi) (1864–1936?)"}
    dup = {"pid": "b", "name": "Anna ROSSI (de Verdi) (m. Carlo, 1884)", "sameAs": "a"}
    live = {"pid": "c", "name": "Maria Rossi (de Verdi)", "living": True}

    def page(head, qual=None, chart=None, dek=None, living=False):
        return (f'<article class="ppage" data-living="{int(living)}"><header class="phead"><h1>{head}</h1>'
                + (f'<p class="pqual">{qual}</p>' if qual else "")
                + (f'<p class="dek">{dek}</p>' if dek else "")
                + (f'<div class="tier self"><div><span class="nm">{chart}</span></div></div>' if chart else "")
                + "</header></article>")

    good = {"a": page("Anna Rossi (de Verdi)", "1864–1936?", chart="Anna Rossi (de Verdi)"),
            "b": page("Anna Rossi (de Verdi)", dek="m. Carlo, 1884. A life in two places."),
            "c": page("Maria Rossi", living=True)}
    cases = [("the control passes", {}, 0),
             ("the old split, first «(» to last «)»", {"a": page("Anna Rossi", "de Verdi) (1864–1936?")}, 1),
             ("a heading left open", {"a": page("Anna Rossi (de Verdi", "1864–1936?")}, 1),
             ("a chart name cut open", {"a": page("Anna Rossi (de Verdi)", "1864–1936?", chart="Anna Rossi de Verdi)")}, 1),
             ("a bracketed part dropped", {"a": page("Anna Rossi", "1864–1936?")}, 1),
             ("the line under the heading lost", {"a": page("Anna Rossi (de Verdi)")}, 1),
             ("a reworded heading", {"a": page("Anna Rossi (née de Verdi)", "1864–1936?")}, 1),
             ("a duplicate's dek without its bracketed part", {"b": page("Anna Rossi (de Verdi), 1864", dek="A life.")}, 1),
             ("a duplicate's heading cut short", {"b": page("Anna Rossi, 1864", dek="m. Carlo, 1884. A life.")}, 1),
             ("a living heading cut open", {"c": page("Maria Rossi (de", living=True)}, 1),
             ("a page not built", {"a": None}, 1)]
    wrong = 0
    for label, change, want in cases + [("an empty build", {"a": None, "b": None, "c": None}, 1)]:
        with tempfile.TemporaryDirectory() as d:
            for pid, body in {**good, **change}.items():
                if body is None:
                    continue
                os.makedirs(os.path.join(d, "person", pid))
                with open(os.path.join(d, "person", pid, "index.html"), "w", encoding="utf-8") as f:
                    f.write(body)
            with contextlib.redirect_stdout(io.StringIO()):
                got = check(d, [two, dup, live])
            if got != want:
                wrong += 1
                print(f"  FAIL  headings self-test: {label} (exit {got}, wanted {want})")
    if wrong:
        return 1
    print(f"  ok    headings   self-test: the control passes and all {len(cases)} planted faults are caught")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dist", default=os.path.join(ROOT, "site", "dist"))
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    with open(ROSTER, encoding="utf-8") as f:
        return check(a.dist, json.load(f)["rows"])


if __name__ == "__main__":
    sys.exit(main())
