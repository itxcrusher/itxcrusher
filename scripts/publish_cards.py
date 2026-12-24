#!/usr/bin/env python3
"""Publish the page's cards to the `cards` branch. Python 3.11+ stdlib and git.

The branch holds one folder per version of the cards (themes/page_art.py,
cards_version), with every look in it, and the README names the version it shows. A
published folder is never changed or removed: this only adds a folder that is missing,
with an ordinary push. So a run from any branch leaves the live page's cards alone, and
the page moves to new cards in one step, when its README does.

  python scripts/publish_cards.py                 add this checkout's version if missing
  python scripts/publish_cards.py --remote PATH   publish somewhere else, to try it out

CARDS_REMOTE in the environment replaces the default remote (the workflow passes one
that carries its token). Run from the repository root.
"""
import argparse
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from themes import page, page_art  # noqa: E402

BRANCH = "cards"
REMOTE = "https://github.com/itxcrusher/itxcrusher.git"


def git(cwd, *args, check=True):
    r = subprocess.run(["git", "-C", cwd] + list(args), capture_output=True, text=True)
    if check and r.returncode != 0:
        # The arguments are left out: the remote URL can carry a token.
        raise SystemExit("git %s failed: %s" % (args[0], r.stderr.strip()[-600:]))
    return r


def _force_remove(func, path, _exc):
    os.chmod(path, stat.S_IWRITE)  # git marks its objects read-only, which stops Windows
    func(path)


def fetch_tip(work, version):
    """Fetch the branch's folder names without any file contents. Returns (tip, whether
    this version is in it); the tip is None while the branch does not exist."""
    if not git(work, "ls-remote", "--heads", "origin", BRANCH).stdout.strip():
        return None, False
    git(work, "fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", BRANCH)
    return (git(work, "rev-parse", "FETCH_HEAD").stdout.strip(),
            bool(git(work, "ls-tree", "FETCH_HEAD", version).stdout.strip()))


def publish(remote, version, draw):
    """Add <version>/ to the branch. Returns False when it is already there."""
    work = tempfile.mkdtemp(prefix="cards-")
    try:
        git(work, "init", "-q")
        # Background housekeeping would still hold files when the folder is removed below.
        git(work, "config", "gc.auto", "0")
        git(work, "config", "maintenance.auto", "false")
        git(work, "remote", "add", "origin", remote)
        tip, there = fetch_tip(work, version)
        if there:
            return False
        if tip:
            git(work, "read-tree", tip)
        draw(work)
        git(work, "add", version)
        who = []
        if os.environ.get("GITHUB_ACTIONS"):
            who = ["-c", "user.name=github-actions[bot]",
                   "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com"]
        # write-tree and commit-tree, because `git commit` would download the contents of
        # every version already on the branch.
        tree = git(work, "write-tree", "--missing-ok").stdout.strip()
        commit = git(work, *who, "commit-tree", tree, *(["-p", tip] if tip else []),
                     "-m", "cards %s" % version).stdout.strip()
        # No force. If the branch moved meanwhile the push is refused and nothing is lost.
        push = git(work, "push", "-q", "origin", "%s:refs/heads/%s" % (commit, BRANCH), check=False)
        if push.returncode != 0:
            if fetch_tip(work, version)[1]:
                return False  # another run published the same version first
            raise SystemExit("git push failed: %s" % push.stderr.strip()[-600:])
        return True
    finally:
        if sys.version_info >= (3, 12):
            shutil.rmtree(work, onexc=_force_remove)
        else:
            shutil.rmtree(work, onerror=_force_remove)


def wait_until_served(url, tries=20, pause=10):
    """raw.githubusercontent.com can answer 404 for a file pushed seconds ago, and keeps
    that answer for about a minute. A page that points at the file then shows a broken
    image. Only a 404 that lasts is a failure: a rate limit or a server error says nothing
    about the file."""
    missing = False
    for _ in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "itxcrusher-cards"})
            urllib.request.urlopen(req, timeout=15).read()
            return
        except urllib.error.HTTPError as e:
            missing = e.code in (404, 410)
        except (urllib.error.URLError, OSError):
            missing = False
        time.sleep(pause)
    if missing:
        raise SystemExit("published, but %s is still not served after %d s" % (url, tries * pause))
    print("published, but GitHub could not be asked whether it serves them yet")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--remote", default=os.environ.get("CARDS_REMOTE") or REMOTE)
    p.add_argument("--no-wait", action="store_true", help="do not wait for GitHub to serve them")
    args = p.parse_args()
    version = page_art.cards_version()
    added = publish(args.remote, version,
                    lambda out: page_art.write_cards(out, page.STATEMENT, page.LAYOUT))
    print("cards %s: %s" % (version, "published" if added else "already published"))
    if added and not args.no_wait:
        wait_until_served("%s%s/index.json" % (page.CARDS_BRANCH, version))


if __name__ == "__main__":
    main()
