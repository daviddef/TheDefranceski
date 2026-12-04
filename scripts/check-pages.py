#!/usr/bin/env python3
"""Run the kit's page comparison on THIS checkout, wherever it sits.

The kit's checkpages.py compares this archive's pages with its siblings'. It
finds the siblings in a folder, and finds «this archive» among them by the name
of the folder the checkout is in. From a git worktree both go wrong:

  * with the default folder (two levels up from site/) the «siblings» are the
    other worktrees, copies of this archive, so the build failed on them;
  * pointed at the real folder, no archive there has the worktree's name, so no
    page of ours was judged and it passed. That pass said nothing.

So this asks git where the MAIN checkout is. Its parent folder holds the
siblings and its name is this archive's name. From a worktree, a temporary
folder of links stands in: every sibling as it is, and under this archive's
name the checkout being built. Where there are no siblings (a CI runner) the kit
says «not run», as before.

  python3 scripts/check-pages.py [--max-bespoke N]
  python3 scripts/check-pages.py --self-test
"""
import argparse, os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "site", "node_modules", "@daviddef", "archive-kit", "kit", "tools", "checkpages.py")


def main_checkout(root):
    """The repository's main checkout; `root` itself if git cannot say."""
    r = subprocess.run(["git", "-C", root, "rev-parse", "--path-format=absolute", "--git-common-dir"],
                       capture_output=True, text=True)
    common = r.stdout.strip()
    if r.returncode or os.path.basename(common) != ".git":
        return root
    return os.path.dirname(common)


def check(root, max_bespoke, tool=TOOL):
    """(exit code, what the kit said)"""
    root, main = os.path.realpath(root), os.path.realpath(main_checkout(root))
    estate, name = os.path.dirname(main), os.path.basename(main)
    with tempfile.TemporaryDirectory() as tmp:
        if root != main:
            for entry in os.listdir(estate):
                p = os.path.join(estate, entry)
                if entry != name and os.path.isdir(p):
                    os.symlink(p, os.path.join(tmp, entry))
            os.symlink(root, os.path.join(tmp, name))
            estate = tmp
        cmd = [sys.executable, tool, "--root", os.path.join(estate, name, "site"), "--estate", estate]
        if max_bespoke is not None:
            cmd += ["--max-bespoke", str(max_bespoke)]
        r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def self_test():
    """A made-up estate: this archive and two siblings share a page, and a worktree of this one is judged."""
    hand = "---\n---\n<p>by hand</p>\n"
    kit = '---\nimport S from "@daviddef/archive-kit/components/Sources.astro";\n---\n<S />\n'

    def page(checkout, body):
        d = os.path.join(checkout, "site", "src", "pages")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "sources.astro"), "w", encoding="utf-8") as f:
            f.write(body)

    def config(checkout, host):
        # the kit (#49) names an archive by the `site:` address in its astro.config, not by its folder
        with open(os.path.join(checkout, "site", "astro.config.mjs"), "w", encoding="utf-8") as f:
            f.write("export default {\n  site: 'https://%s',\n  base: '/',\n};\n" % host)

    def git(where, *a):
        subprocess.run(["git", "-C", where, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                        "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *a],
                       check=True, capture_output=True)

    wrong = []
    with tempfile.TemporaryDirectory() as d:
        mine = os.path.join(d, "estate", "Mine")
        for sib, host in (("One", "falco.defranceski.com"), ("Two", "booyzen.defranceski.com")):
            here = os.path.join(d, "estate", sib)
            page(here, kit)
            config(here, host)
            # siblings are read as committed, so each is a repository with one commit
            for step in (("init", "-q"), ("add", "-A"), ("commit", "-qm", "t")):
                git(here, *step)
        page(mine, kit)
        config(mine, "archive.defranceski.com")
        git(mine, "init", "-q")
        git(mine, "add", "-A")
        git(mine, "commit", "-qm", "t")
        wt = os.path.join(mine, ".claude", "worktrees", "some-name")
        git(mine, "worktree", "add", "-q", "--detach", wt)

        def want(label, where, code, says):
            got, out = check(where, 0)
            if got != code or says not in out:
                wrong.append(f"{label}: exit {got}, wanted {code} and «{says}»: {out.strip()[-200:]}")

        want("main checkout on the kit passes", mine, 0, "every shared page drawn by the kit")
        want("worktree on the kit passes", wt, 0, "every shared page drawn by the kit")
        page(wt, hand)
        want("a page drawn by hand in a worktree is caught", wt, 1, "1 shared page(s) still drawn by hand")
        want("and does not fail the main checkout", mine, 0, "every shared page drawn by the kit")
        page(wt, kit)
        page(mine, hand)
        want("a page drawn by hand in the main checkout is caught", mine, 1, "1 shared page(s) still drawn by hand")
        want("and a good worktree is judged on its own pages", wt, 0, "every shared page drawn by the kit")
        alone = os.path.join(d, "runner", "Mine")
        page(alone, hand)
        config(alone, "archive.defranceski.com")
        git(alone, "init", "-q")
        want("one checkout with no siblings is «not run»", alone, 0, "not run")
    for w in wrong:
        print(f"  FAIL  pages self-test: {w}")
    if wrong:
        return 1
    print("  ok    pages      self-test: a worktree and a main checkout are each judged on their own pages")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-bespoke", type=int, default=None)
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if not os.path.isfile(TOOL):
        sys.exit(f"  FAIL  pages      the kit's checkpages.py is not installed: {TOOL}")
    if a.self_test:
        sys.exit(self_test())
    code, said = check(ROOT, a.max_bespoke)
    print(said, end="")
    sys.exit(code)
