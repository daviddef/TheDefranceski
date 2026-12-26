#!/bin/bash
# Build and gate into a PRIVATE output directory.
#
# site/dist is shared ground: other Claude sessions on this machine build into
# this project's tree, and on 21 September 2026 three separate builds of mine
# died mid-run because a foreign build wiped or rewrote dist underneath them —
# "Cannot find module dist/pages/who.astro.mjs", and once checkarchive itself
# refused to report because "dist changed while this ran".
#
# So this gate never touches dist. It builds into site/dist-gate-$$ and points
# every dist-reading check at that, then removes it. A foreign build racing in
# dist cannot affect the result, and this gate cannot corrupt theirs either.
#
# Exit: 0 all gates green · 1 a gate failed · 2 the build itself failed
set -uo pipefail
cd "$(dirname "$0")/../site" || exit 2
OUT="dist-gate-$$"
KIT="node_modules/@daviddef/archive-kit/kit/tools"
cleanup() { rm -rf "$OUT"; }
trap cleanup EXIT

# THE OBJECT STORE FIRST, because a green build proves nothing about it.
# On 27 September this archive built 2,940 pages and passed twelve checks with
# 32 objects missing and 30 links broken. Every check in the suite read FILES;
# none read git. It costs 93ms, and if it fails there is no point building.
# NB: this runs AFTER the cd into site/, so the path is ../scripts, exactly as
# the other archive-owned checks below are invoked. $(dirname "$0") is relative
# to the ORIGINAL cwd and resolved to site/./scripts on the first attempt.
if ! python3 ../scripts/check-repo.py; then
  echo "gate: REPOSITORY DAMAGED — not building"; exit 2
fi

export NODE_OPTIONS="${NODE_OPTIONS:---max-old-space-size=2048}"
echo "gate: building into $OUT (dist left alone)"
npm run publish:index >/dev/null 2>&1 || { echo "gate: publish:index failed"; exit 2; }
python3 ../scripts/build-place-flags.py >/dev/null 2>&1 || { echo "gate: build-place-flags failed"; exit 2; }
npx astro build --outDir "$OUT" > "/tmp/gate-$$.log" 2>&1 || {
  echo "gate: BUILD FAILED"; tail -12 "/tmp/gate-$$.log"; exit 2; }
echo "gate: built $(grep -oE '[0-9]+ page\(s\) built' "/tmp/gate-$$.log" | tail -1)"

# THE NAME LINKER (18 October 2026). The kit's autolink.py links the first mention of each person in each section of the
# BUILT html, once, and runs before anything else reads the built pages (the sitemap, the living gates, the nav and inline
# checks), so that they all judge the linked output. The names index and the living list it reads are made from the
# committed roster (build-names-index.py; on David's machine the tree adds its living and held-out names to the second, and
# a name both the index and the tree hold stops the run). The old browser linker, wholink.js and whoindex.json, is gone.
python3 ../scripts/build-names-index.py || { echo "gate: the names index could not be built — not linking"; exit 2; }
python3 "$KIT/autolink.py" --dist "$OUT" --index ../private/autolink/names-index.json --living ../private/autolink/living.json \
  --allow-prefix /person/ --allow-prefix /who/ --allow-prefix /search/ \
  || { echo "gate: autolink refused or failed"; exit 2; }

# The kit's sitemap generator hardcodes site/dist and takes no arguments, but it
# derives `site` from the CURRENT DIRECTORY. So give it a private one: a scratch
# tree whose `site/dist` is a symlink to our isolated build. It writes the
# sitemap where we want it and never sees the shared dist. Nothing in the kit is
# modified to achieve this — the kit is another session's surface.
SCRATCH="$(mktemp -d)"
mkdir -p "$SCRATCH/site"
cp astro.config.mjs "$SCRATCH/site/" 2>/dev/null
ln -s "$PWD/$OUT" "$SCRATCH/site/dist"
ln -s "$PWD/public" "$SCRATCH/site/public" 2>/dev/null
KITABS="$PWD/$KIT"
( cd "$SCRATCH/site" && python3 "$KITABS/sitemap.py" ) >/dev/null 2>&1 \
  && echo "  ok    sitemap (into $OUT)" || echo "  warn  sitemap generator did not run"
rm -rf "$SCRATCH"

fail=0
run() { # name, command...
  local n="$1"; shift
  local out; out="$("$@" 2>&1)"; local rc=$?
  if [ $rc -ne 0 ] || echo "$out" | grep -q "FAIL"; then
    echo "  FAIL  $n"; echo "$out" | grep -E "FAIL|→|->" | head -6; fail=1
  else
    echo "  ok    $n"
  fi
}
# The linker's own files, judged against the roster by code of their own, and the linked site: indexed pages exist and are
# indexable, no excluded page was linked. Then the kit's ratchet: a page's count of still-unlinked names may only go down.
run namesindex python3 ../scripts/check-names-index.py --dist "$OUT"
run namesindex-faults python3 ../scripts/check-names-index.py --self-test
run links python3 "$KIT/checklinks.py" --dist "$OUT" --index ../private/autolink/names-index.json --living ../private/autolink/living.json \
  --allow-prefix /person/ --allow-prefix /who/ --allow-prefix /search/ --floor .linkfloor.json
run living    ../scripts/kit-living.sh          --dist "$OUT" --data src/data --policy named-bare
# THE LINKING STANDARD (18 October 2026; kit/docs/linking-standard.md). The records table is made from committed data and checked
# against it; every record link on the built site is checked against the data it came from (scripts/check-rec.py); and the kit's
# gate counts the five rules on the narrative pages in site/standard.json with the committed ratchet. It reads the LINKED site, so it
# runs after autolink and the checks above, against this gate's private build.
run records   python3 ../scripts/build-records.py --check
run readnames python3 ../scripts/build-read-names.py --check
run rec       env ARCHIVE_OUT="$OUT" python3 ../scripts/check-rec.py
run rec-faults python3 ../scripts/check-rec.py --self-test
run standard-faults python3 "$KIT/checkstandard_selftest.py"
run standard  env ARCHIVE_OUT="$OUT" python3 ../scripts/standard-run.py
# THE "AT THE TIME" NOTES (25 October 2026; kit/docs/era-notes.md). The place table is judged against the rows and the pages
# (scripts/build-era.py --check); the kit's gate then reads the BUILT person pages, re-derives every note from the committed
# snapshot, its place and its year, and fails a note on a living or noindex page, an unlisted era, a wrong mark or a missing
# one (the living list is made from the committed roster); the third line plants a fault for each rule and requires each caught.
run eraground python3 ../scripts/build-era.py --check
python3 ../scripts/build-era.py --living-urls ../private/era-living.json >/dev/null || { echo "gate: the era living list could not be made"; exit 2; }
run era       python3 "$KIT/checkera.py" --dist "$OUT" --snapshot src/data/era-snapshot.json --living-urls ../private/era-living.json --require-tracked
run era-faults python3 "$KIT/era_selftest.py"
# The living-people standard v2 (16 October 2026). It decides who is living ITSELF, from the committed roster and
# the built pages, and (with David's tree, which is outside the repository) from the tree; the generator's word
# is not taken. --require-tree: on this machine the tree must be found, or the people the rule holds out cannot
# be checked and the gate must say so rather than pass. CI has no tree and runs the same file without that flag
# (npm run check:living-v2). The second line plants 28 faults in a made-up archive and requires every one caught.
run livingv2  python3 ../scripts/check-living-v2.py --dist "$OUT" --require-tree
run livingv2-faults python3 ../scripts/test-living-v2.py
# Whose readers is this archive counting? Reads the BUILT html and picks the archive by
# ORIGIN. Written by the D'Arcy session on 12 October 2026, after Lerena, D'Arcy and Blazevic
# logged hours of pageviews to THIS archive's counter: base became "" for every archive
# that moved and find(a => a.base === base) returns the first, which is this one.
run counter   env ARCHIVE_OUT="$OUT" python3 ../scripts/check_counter.py
# «Also documented in …» (17 October 2026): the kit draws a pointer to another archive for a CONFIRMED pair and is
# silent for everything else, a template that drops its props renders nothing and says nothing, so this reads the
# BUILT person pages: every confirmed pair shows exactly one pointer at the right address, no other page and no
# living page does, and an empty build is refused. The second line plants ten faults and requires each caught.
run alsoin    env ARCHIVE_OUT="$OUT" python3 ../scripts/check_also_in.py
run alsoin-faults python3 ../scripts/check_also_in.py --self-test
# PERSON HEADINGS (1 December 2026): a name with two bracketed parts was cut from the first «(» to the last «)», and 15 pages
# printed an unmatched «)» under the heading. This reads the BUILT person pages: brackets matched, and heading plus bracketed line
# are the roster's name word for word. The second line plants the faults and requires each caught.
run headings  python3 ../scripts/check-headings.py --dist "$OUT"
run headings-faults python3 ../scripts/check-headings.py --self-test
# THE BOOK (17 October 2026): every built page is a chapter of src/data/book.json, inherits one by prefix, or is listed
# as outside on purpose, and every running head and Previous / Next agrees with the book's order. It reads the BUILT
# pages, so it runs here against this gate's private build, after the sitemap.
run book      python3 "$KIT/checkbook.py" --dist "$OUT" --book src/data/book.json
run templates python3 "$KIT/checktemplates.py" --root .
run kit       python3 "$KIT/checkarchive.py"  --dist "$OUT"
# TRIAL (12 Nov 2026, research-menu branch): Evidence and Investigations are one Research menu. The kit's canon names a group "Evidence"
# and its strict mode fails the menu for holding anything but the eight core pages, which is exactly what the new menu is for. So the
# trial reads a copy of the canon with the group renamed (site/menu-canon.json) and is ADVISORY: it prints the departures and exits 0,
# but still exits 2 if it cannot see a menu at all. The kit's canon needs a decision before this can be strict again.
[ -f "$KIT/checknav.py" ] && run nav python3 "$KIT/checknav.py" --dist "$OUT" --canon menu-canon.json
run vocab python3 ../scripts/vocab.py --check
run worklist  python3 "$KIT/checkworklist.py" --root .
run covers    python3 "$KIT/checkcovers.py"   --root .
run evidence  python3 ../scripts/check-evidence.py --dist "$OUT"
run names     python3 ../scripts/name-forms-audit.py --check
run places    python3 "$KIT/checkplaces.py"   --data public/atlas-data.json
run licences ../scripts/check-licences.py --dist "$OUT"
run livingdata ../scripts/check-living-data.py
run dates      ../scripts/check-dates-everywhere.py
run golotoc    python3 ../scripts/check-golo-toc.py
run atlasout   python3 ../scripts/check-atlas-outcomes.py
run leads      python3 ../scripts/check-leads.py
# Last, and it reports on the others: every line above is a steady number
# restated identically each build, and a line beginning "ok" does not get read.
# This one speaks only when a number MOVES. See scripts/check-witness.py.
#
# NOT through run(). run() prints the check's own output only when it FAILS,
# so the witness wired through it was silent in exactly the case it exists
# for: a living count moving 99 -> 59 printed "ok witness" and nothing else.
# The gate was hiding the one line meant to be read, which is the fault the
# witness was written to catch, reproduced in the harness around it.
# Decisions before the witness: a decision changing is a refusal, a count
# moving is only news. Both run outside run() because run() prints a check's
# own output only on failure, and both of these have something to say while
# passing.
if ! ../scripts/check-decisions.py; then fail=1; fi
if ! ../scripts/check-witness.py; then fail=1; fi
# Propagation last of the three: a correction is not done when it is written,
# only when the old claim is gone from every file that asserts it. Added after
# a corrected name stayed live in households.json for five days and kept a
# child filed under the wrong household. See scripts/check-propagation.py.
if ! ../scripts/check-propagation.py; then fail=1; fi
# Addresses: the blind twin of check-links. A rename updates every inbound
# reference, so the old address has no link left to follow and the build is
# internally consistent while a published page 404s. This reads GIT HISTORY
# instead and requires every slug that ever built to still build or be named in
# the redirect table. Incremental against data/published-addresses.json, so it
# costs a third of a second. Found 12 October 2026: six addresses stranded, one
# of them for three weeks. See scripts/check-addresses.py.
if ! ../scripts/check-addresses.py; then fail=1; fi
# Absence next, and it is propagation's blind twin. check-propagation reads
# site/src/data/*.json; on 30 September the stale claim was a hardcoded
# fallback string in two .astro templates, so it was invisible to every check
# in this gate — the link checkers all passed, because the missing link was
# exactly what the sentence asserted. Runs against the BUILT site, which is
# why it sits here and not with the data checks, and takes THIS gate's build
# rather than site/dist, which may be older than what is being gated.
if ! ../scripts/check-absence.py --dist "site/$OUT"; then fail=1; fi
# Story last, and it SPEAKS rather than blocks: it counts findings that never
# left the search log. Forty-four existed when it was written, so failing the
# gate on them would only teach people to stop running the gate. The number is
# printed on every build and should only ever go down. --strict to enforce.
# And who it found: since 26 Dec 2026 a found row names its people (`for`) or says why nobody (`nobodyWhy`).
if ! ../scripts/check-found-people.py; then fail=1; fi
../scripts/check-story.py | head -2
# The tree data (data/tree-page/: the views the person pages frame, drawn by /roots/view.html; the /roots/ page itself was removed on 23 Nov 2026) is built from the roster, dossiers, households, direct line and atlas by
# scripts/build-tree-page.py and committed. It SPEAKS when it is older than that data, and does not block: a finding that changes
# a person should not be held up by a page a different command rebuilds. Rebuild with `python3 scripts/build-tree-page.py`.
python3 ../scripts/build-tree-page.py --check | head -3
# The map and the tree data meet at one committed file: which marker on /map/ is which place (scripts/build-place-crosswalk.py).
# It SPEAKS when stale, like the tree page; its rebuild order is in its docstring.
python3 ../scripts/build-place-crosswalk.py --check | head -2
# Coverage SPEAKS too, and for the same reason. On 30 September David asked
# whether the registers already opened had been finished; nobody could say,
# because it had never been counted. It was 4.0%. A coverage figure that is
# felt is always higher than one that is counted, so it is printed on every
# build. See scripts/check-coverage.py.
../scripts/check-coverage.py | tail -4
# And the walked check, which is coverage's sharper edge. On 1 October three
# rows claimed a WALK over sixty frames of the baptism book; twenty-seven had
# been opened. `walked` is the one field that tells the next person a book is
# FINISHED, so a sampled book marked walked is worse than an unread one.
# SPEAKS, because a page read and found empty leaves no citation behind it.
../scripts/check-walked.py | head -12
# ESTATE: checkpages compares this archive's pages with its siblings', and «fewer than two archives found» is «cannot run»,
# which it reports with exit 0. For weeks it was pointed one folder too high and printed «not run» on every build; from a git
# worktree it then failed on the other worktrees, or, pointed at the real folder, judged no page of ours and passed.
# scripts/check-pages.py asks git where the main checkout is and judges THIS checkout under that name among its siblings; on a
# CI runner (one repository) «not run» is still the honest answer. The second line makes an estate with a worktree in it and
# requires a hand-drawn page to be caught there and in the main checkout.
run pages     python3 ../scripts/check-pages.py --max-bespoke 0
run pages-faults python3 ../scripts/check-pages.py --self-test
# The checks package.json's build runs and this gate did not. A gate that stands in for the
# build has to run what the build runs, or green here means less than green there.
# sources: no ratchet means it can only fail when the list is missing — ten sources have no way to
# be reached today, and the 11th must not slip in.
run sources python3 "$KIT/checksources.py" --root . --dist "$OUT" --max-unreachable 10
run inline  python3 "$KIT/checkinline.py"  --root . --max-inline 2
run rows    python3 "$KIT/checkrows.py"    --root .
run kin     python3 "$KIT/checkkin.py"     --data src/data/roster.json --born b --died d --max 0
run pin     python3 "$KIT/checkpin.py"     --root .
[ $fail -eq 0 ] && echo "gate: ALL GREEN" || echo "gate: NOT GREEN"
exit $fail
