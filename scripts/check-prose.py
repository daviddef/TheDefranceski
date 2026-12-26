#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The prose gate for living people: run the kit's checkprose.py over what this archive's authors type.

    python3 ../scripts/check-prose.py                  # from site/ (what `npm run check:prose` and the build run)
    python3 ../scripts/check-prose.py --require-tree   # a run without the tree is a FAILURE, even in CI

checkprose.py (kit/tools) fails when a hand-written page, a hand-edited data file or a note puts a year, a date or
a life-event word beside a living person's name, or when a JSON record naming a living person carries a field
beyond the standard (name, relationships, full town and country). check-living-v2.py guards the BUILT pages and
the generated data; this guards what somebody typed.

THE FEED. Who is living is the archive's question, answered by scripts/build-checkprose-feed.py with the kit's
living_rule.py over David's MyHeritage tree. The feed holds names, so it lives in private/ (gitignored) or at
$CHECKPROSE_FEED, and is rebuilt on every run so it is never stale.

EXIT CODES. 0 passed. 1 failed. 2 NOT RUN: the tree is not on this machine, so nobody can say who is living,
and "cannot say" is not "nobody is". On David's machine that stops the build. In CI (the environment variable CI
is set: GitHub Actions sets it) the build goes on and the log says, in capitals, that this gate did not run;
--require-tree turns that into a failure there too, as it does for check-living-v2.py.

WHICH FILES (see HAND_EDITED and GENERATED below). The kit reads, by default, site/src/pages, site/src/content,
notes/, docs/ and the top-level markdown; this adds the hand-EDITED data files and the components and layouts
(a sentence can be typed there). A data file that is in neither list FAILS the gate, so that a new file has to be
classified by someone who knows whether a person edits it or a script writes it.

SPEED. The kit's scan is quadratic in the number of living phrases (it folds each block once per phrase), and
this archive's tree has some 900. So the feed is first narrowed to the living people one of whose phrases occurs
at all in the files the kit will read (an exact, sound narrowing: a phrase absent from every file cannot match),
and the kit scans with those. The summary says how many were kept.
"""
import os, sys, re, io, json, glob, html, argparse, subprocess, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, "site")
KIT_TOOLS = os.path.join(SITE, "node_modules", "@daviddef", "archive-kit", "kit", "tools")
CHECKPROSE = os.path.join(KIT_TOOLS, "checkprose.py")
ALLOW = os.path.join(ROOT, "checkprose-allow.json")
DATA = "site/src/data"

# Data files a person edits (or a person's session appends to). Each is read by the gate.
HAND_EDITED = {
    # 12 November 2026 (the Research menu): the six site-change entries of the What changed page, typed by hand and merged by
    # scripts/build-changes.py with the Search Register and Corrections, so a regeneration never drops them.
    "changes-built.json",
    "ptree-refuse.json", "ptree-add.json",   # 16 November 2026: households a person page must not take as parents, one person at a time (worklist 337)
    "shelf-cats.json",   # 2 November 2026: the five shelf states (a label and a colour each) that /map/ and Roots & Routes both read
    "america.json", "ancestors.json", "antenati-catalogue.json", "arrivals.json", "art-src.json",
    "atlas-seed.json", "atsea.json", "austria.json", "book.json", "carlo.json", "carnia.json", "carnia-books.json",
    "cheryl.json", "clusters.json", "collections-walk.json", "corrections.json", "corsica.json",
    "crikvenica.json", "dalmatia-books.json", "decrees.json", "diaspora.json", "dna.json", "eleven.json",
    "errands.json", "families.json", "familysearch.json", "famphotos.json", "findmypast.json",
    "findmypast-map.json", "fiume.json", "fsrecords.json", "gaps.json", "giornaletto.json", "gists.json",
    "gologorica_roots.json", "hda1448.json", "imotski.json", "imperial.json",
    "istria-outline.json", "istriasweep.json", "jbaptista.json", "josip1863.json", "julius.json",
    "kalanj.json", "kobler.json", "kvarner-books.json", "landmarks.json", "library.json", "lines.json",
    "listria.json", "liznjan.json", "marriages.json", "marriedin.json", "maternal.json", "matricula.json",
    "method.json", "migration.json", "mymap-page.json", "namefold.json", "namefold-extra.json",
    "namesakes.json", "notables.json", "omis.json", "parishbooks.json", "parishmap.json",
    "people.json", "pfullingen.json", "places.json", "portraits.json", "pressures.json", "provenance.json",
    "questions.json", "reads.json", "regions.json", "register.json", "registers.json", "ribbon.json",
    "rivers.json", "searched.json", "seget.json", "seget-voce.json", "senjline.json", "shots.json",
    "source-links.json",       # where a title or a volume the pages name can be followed; typed, read by the kit's sourcelink.py
    "sources.json", "sovereignty.json", "spines.json", "story.json", "story-book.json", "story-maps.json", "sweep.json", "trees.json",
    "trentino.json", "triage.json", "valentino.json", "vodnjan.json", "walk.json", "waypoints.json",
    "worklist.json", "y1948.json", "same-person.json",
    # 27 October 2026, the mini flags (kit/docs/ribbon-flags.md): the archive's own answers for today's country of a card's
    # place, and a card's place text -> the era table's, each entry with its evidence; typed by a person.
    "flag-countries.json", "flag-places.json",
    # 4 November 2026, the people pages (kit PersonPage): person-notes.json is the notes a person writes for a page (the lore stages, the gaps,
    # the dek), other-archives.json the page of the same person on a sister archive; both typed by a person.
    "person-notes.json", "other-archives.json",
    # 24 December 2026: the family links read from a register entry and not in the tree, and the places the tree and a register disagree (a person writes it)
    "register-family.json",
    # 18 November 2026, the FamilySearch citations: fs-images.json maps each cited ark to [its image number as the viewer labels it, images in the volume,
    # waypoint], recorded from the viewer (scripts/fold-fs-images.py) and checked against the rows by scripts/build-records.py. Arks and numbers only; no person.
    "fs-images.json",
}

# Data files a script writes. Their generator's own scrub gate (check-living-v2.py, checkliving.py,
# check-evidence.py ...) is the guard; scanning them here would only meet the homonyms of a family that
# reuses its names, and a fix would be undone by the next run of the generator.
GENERATED = {
    # 22 December 2026: the register volumes (/volumes/), written by scripts/build-register-entries.py from the triage files, never typed.
    "register-entries.json",
    # 12 November 2026 (the Atlas-overlap trim): archive parish name -> Record Atlas place id, written by scripts/build-atlas-place-ids.py
    # from the Atlas's places.json, never typed. Names of parishes only; no person is in it.
    "atlas-places.json",
    "atlas.json", "burials.json", "changes.json", "directline.json", "directline-pids.json",
    "dossiers.json", "elsewhere.json", "explorer.json", "fs-elsewhere.json", "givennames.json",
    "gologorica-toc.json", "gologorica.json", "graves.json", "gravesmap.json", "households.json",
    "leads.json", "lineages.json", "map.json", "movements.json", "mymap.json", "names.json",
    "onename.json", "plates.json", "reconcile.json", "researchmap.json", "roster.json", "searchindex.json",
    # 18 October 2026, the linking standard: both are written by a script from the archive's own data (scripts/build-records.py,
    # scripts/build-read-names.py), never typed, and each script has a --check that fails on a hand edit.
    "read-names.json", "records.json", "tree-links.json",
    # 25 October 2026, the "at the time" notes (kit/docs/era-notes.md): both are written by scripts/build-era.py (era-places.json from
    # data/era-ground.tsv and data/era-towns.tsv: place strings and a region id; era-snapshot.json from the Record Atlas's context.json:
    # region eras and regime labels), never typed, and its --check fails on a hand edit. No person's name is in either.
    "era-places.json", "era-snapshot.json",
    # 2 November 2026, the map and Roots & Routes: place-crosswalk.json is written by scripts/build-place-crosswalk.py (place strings, marker names,
    # distances), never typed, and its --check fails on a hand edit.
    "place-crosswalk.json",
    # 18 November 2026, the corrections page (kit/docs/corrections.md, places in prose): written by scripts/build-place-flags.py from places.json, the era
    # snapshot and the kit's regime table (the kit's placeflags.py), never typed, and its --check fails on a hand edit. Place names and flag files only.
    "place-flags.json",
    # 4 November 2026, Say Your Name: given-names.json is the Record Atlas's given-name catalogue (https://recordatlas.org/given-names.json),
    # fetched by the Archive Kit's tools/atlas_given_names.py and committed as fetched, never typed here; the forms are kept once, in the
    # Atlas (scripts/given_name_variants.py), and nothing about a person is in it. This archive's own forms table (givennames-forms.json) is deleted.
    "given-names.json",
    # 4 November 2026, the people pages: flag-eras.json is written by scripts/build-flag-polities.py from the Record Atlas's own flag pages (the
    # era, its pills and paragraphs), atlas-events.json by scripts/build-atlas-events.py from the Atlas's events; never typed, and neither
    # holds a person (an era or an event, by place and year). Neither script has a --check yet: a hand edit is undone by the next run.
    "flag-eras.json", "atlas-events.json",
    # looked.json: the kit's tools/build_looked.py through scripts/looked_adapter.py, from the search register, the roster and the Atlas: register source lines, surname keys and places, no
    # living person (a row whose text names one is refused); the register's own gates guard the text.
    "looked.json",
    # 29 November 2026, /snapshots/: snapshots.json is written by the kit's tools/snapshots.py from sources/snapshot-rows.json
    # (scripts/build-snapshot-rows.py, from the plates) and sources/snapshots.psv (typed by hand, and read by this gate); never
    # typed, and both scripts' --check fail on a hand edit.
    "snapshots.json",
    # 27 October 2026, the family ribbons and the direct-line tint (kit/docs/family-ribbon.md): direct-line.json is written by
    # scripts/build-direct-line.py from the story's ribbon, family-lines.json and family-links.json by scripts/build-family-lines.py
    # from spines.json, carnia.json, households.json, rivers.json and the roster; never typed, and each script's --check fails on a
    # hand edit. Every name and year in them is already in the hand-edited file it was read from, which this gate reads.
    "direct-line.json", "family-lines.json", "family-links.json",
    # 27 October 2026, the mini flags on the ribbon cards (kit/docs/ribbon-flags.md): story-flags.json and family-flags.json are
    # written by scripts/build-ribbon-flags.py (the story's ribbon in the kit's card shape, and family-lines.json's cards, each with
    # the flags the kit's ribbonflags.py gives it); never typed, and its --check fails on a hand edit. Every name in them is already
    # in story-book.json or in the files family-lines.json is made from.
    "story-flags.json", "family-flags.json",
}

# Prose that is typed outside src/pages and notes/*.md: components and layouts (a sentence can be typed there),
# the letters and requests the archive writes to record offices, and the plain-text outbox.
EXTRA_INCLUDE = ["site/src/components/**/*.astro", "site/src/layouts/**/*.astro", "requests/**/*.md",
                 "out/**/*.md", "notes/**/*.txt", "docs/**/*.html", "sources/**/*.psv"]


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def tracked_data_files():
    r = subprocess.run(["git", "-C", ROOT, "ls-files", "-z", DATA], capture_output=True, text=True)
    return sorted(os.path.basename(f) for f in r.stdout.split("\0") if f)


def classify():
    """Return (include list, problems)."""
    names = tracked_data_files()
    problems = []
    unclassified = [n for n in names if n not in HAND_EDITED and n not in GENERATED]
    for n in unclassified:
        problems.append("%s/%s is in neither HAND_EDITED nor GENERATED in scripts/check-prose.py: say whether "
                        "a person edits it or a script writes it" % (DATA, n))
    for n in sorted((HAND_EDITED | GENERATED) - set(names)):
        problems.append("scripts/check-prose.py lists %s/%s, which is not a tracked file" % (DATA, n))
    both = HAND_EDITED & GENERATED
    for n in sorted(both):
        problems.append("%s is listed as both hand-edited and generated" % n)
    return ["%s/%s" % (DATA, n) for n in sorted(HAND_EDITED)], problems


def strings_of(node, out):
    if isinstance(node, str):
        out.append(node)
    elif isinstance(node, dict):
        for v in node.values():
            strings_of(v, out)
    elif isinstance(node, list):
        for v in node:
            strings_of(v, out)


def narrow(cp, feed, files):
    """Keep only the living people one of whose phrases occurs in the text of `files`. Sound: a phrase that
    occurs in none of the files cannot match in the kit's scan, which reads the same files."""
    corpus = []
    for rel in files:
        try:
            raw = io.open(os.path.join(ROOT, rel), encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        text = None
        if rel.endswith(".json"):
            try:
                out = []
                strings_of(json.loads(raw), out)
                text = "\n".join(out)
            except ValueError:
                text = None
        if text is None:
            text = html.unescape(raw)
        corpus.append(re.sub(r"\s+", " ", cp.fold_keep(text)))
    blob = "\n".join(corpus)
    kept = []
    for p in feed["living"]:
        if any(ph in blob for ph in cp.phrases(p.get("names", []))):
            kept.append(p)
    return dict(feed, living=kept)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--require-tree", action="store_true",
                    help="a run without the tree (nobody can say who is living) fails even in CI")
    ap.add_argument("--feed", help="where to write the feed (default: $CHECKPROSE_FEED or private/checkprose-feed.json)")
    ap.add_argument("--gedcom")
    a = ap.parse_args(argv)

    if not os.path.exists(CHECKPROSE):
        print("checkprose: FAIL, the kit has no checkprose.py at %s (pin the kit at 575409a or later)" % CHECKPROSE)
        return 1
    include, problems = classify()
    if problems:
        print("checkprose: FAIL (%d)" % len(problems))
        for p in problems:
            print("  - " + p)
        return 1

    fb = load_module(os.path.join(HERE, "build-checkprose-feed.py"), "build_checkprose_feed")
    feed, stats = fb.build(a.gedcom)
    if feed is None:
        in_ci = bool(os.environ.get("CI")) and not a.require_tree
        print("checkprose: NOT RUN (%s). The prose gate could not say who is living, so it checked nothing; "
              "this is not a pass." % stats)
        if in_ci:
            print("checkprose: not run in CI, as check-living-v2 does not run its tree checks there; it runs "
                  "wherever the tree is (David's machine)")
            return 0
        return 2

    cp = load_module(CHECKPROSE, "kit_checkprose")
    files, untracked = cp.list_files(ROOT, cp.DEFAULT_INCLUDE + include + EXTRA_INCLUDE, cp.DEFAULT_EXCLUDE, True)
    small = narrow(cp, feed, files)
    out = fb.feed_path(a.feed)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    run_feed = os.path.join(os.path.dirname(os.path.abspath(out)), "checkprose-feed.run.json")
    for path, data in ((out, feed), (run_feed, small)):
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    print("checkprose: feed has %d living people (%d names) and %d dead names; %d living people have a phrase in "
          "the %d files the kit will read, and the kit scans for those" % (
              len(feed["living"]), sum(len(x["names"]) for x in feed["living"]), len(feed["deadNames"]),
              len(small["living"]), len(files)))
    cmd = [sys.executable, CHECKPROSE, "--root", ROOT, "--feed", run_feed]
    for inc in include + EXTRA_INCLUDE:
        cmd += ["--include", inc]
    if os.path.exists(ALLOW):
        cmd += ["--allow", ALLOW]
    try:
        r = subprocess.run(cmd)
    finally:
        try:
            os.remove(run_feed)
        except OSError:
            pass
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
