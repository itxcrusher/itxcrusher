#!/usr/bin/env python3
"""Read the facts for the itxcrusher profile README from the GitHub API.

Python 3.11+ stdlib only. No installs, no lockfile, no local toolchain.

  data    queries the GitHub API and writes every fact the page states as JSON;
          scripts/profile_theme.py render lays it out in today's theme (the daily path)
  render  the pre-theme path: writes the block body as markdown
  apply   the pre-theme path: splices that body between the PUBLIC_SURFACE markers
"""
import argparse
import datetime
import http.client
import json
import os
import re
import sys
import urllib.request

UA = {"User-Agent": "itxcrusher-profile-generator"}
START = "<!-- PUBLIC_SURFACE:START -->"
END = "<!-- PUBLIC_SURFACE:END -->"
STAMP_RE = re.compile(r"^_Generated (\d{4}-\d{2}-\d{2}) from the GitHub API\._$", re.M)
REPOS_TAB = "https://github.com/itxcrusher?tab=repositories&type=source&sort=pushed"
DBT_REPOS = ["analytics", "finance", "growth", "operations"]


def get(url, token=None):
    """GET a URL. Attaches the token for api.github.com only, for rate-limit headroom.

    The github.com/users/<u>/contributions HTML endpoint is documented token-free and
    is deliberately left unauthenticated.
    """
    headers = dict(UA)
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8")


def graphql(query, variables, token):
    body = json.dumps({"query": query, "variables": variables}).encode()
    headers = dict(UA)
    headers["Authorization"] = "Bearer " + token
    headers["Content-Type"] = "application/json"
    req = urllib.request.Request(
        "https://api.github.com/graphql", data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def ascii_only(text, what):
    """Fold to ASCII.

    R5 bans codepoints above 127 anywhere in README.md, and repo descriptions are
    injected verbatim. One curly quote in an upstream description would otherwise fail
    the validate step on every run until a human noticed. Warn loudly, then fold.
    """
    bad = sorted(set(c for c in text if ord(c) > 127))
    if bad:
        print("warning: non-ASCII " + repr(bad) + " in " + what + "; folding. "
              "Fix the source field so this stays lossless.", file=sys.stderr)
        text = text.encode("ascii", "ignore").decode("ascii")
    return text.replace("|", "\\|").replace("<", "&lt;")


def calendar_total(user):
    """Total contributions including private. Unauthenticated, no token required."""
    html = get("https://github.com/users/" + user + "/contributions")
    m = re.search(r"([\d,]+)\s+contributions?\s+in\s+the\s+last\s+year", html)
    if m:
        return int(m.group(1).replace(",", ""))
    # The fragment endpoint renders per-day tooltips rather than a page total. Sum them.
    days = re.findall(r">([\d,]+) contributions? on ", html)
    if days:
        return sum(int(d.replace(",", "")) for d in days)
    raise SystemExit("FATAL: could not parse the contributions calendar total")


def contribution_split(user, token, total):
    """Return (private_count, approximate).

    Two paths, because the answer depends on what the token can see:

      restrictedContributionsCount  is what GitHub reports when the token CANNOT see
        the private repositories. That is the Actions GITHUB_TOKEN case, and there the
        number is the whole private total.

      commitContributionsByRepository is per-repo and only lists what the token can
        see. A token carrying `user` scope sees the private repos, and GitHub then
        itemises those contributions into totalCommitContributions instead, collapsing
        restrictedContributionsCount to near zero.

    Taking the max of the two is correct under both, and it is why this function does
    not simply trust `restricted`: on 2026-08-22 a scope upgrade silently dropped it
    from 4,394 to 79 while the real private total was unchanged.
    """
    q = ("query($login:String!){user(login:$login){contributionsCollection{"
         "restrictedContributionsCount "
         "commitContributionsByRepository(maxRepositories:100){"
         "repository{isPrivate} contributions{totalCount}}}}}")
    restricted = 0
    by_repo_private = 0
    if token:
        try:
            c = graphql(q, {"login": user}, token)["data"]["user"]["contributionsCollection"]
            restricted = c["restrictedContributionsCount"] or 0
            by_repo_private = sum(
                e["contributions"]["totalCount"]
                for e in c["commitContributionsByRepository"]
                if e["repository"]["isPrivate"])
        except Exception as e:  # noqa: BLE001
            print("warning: GraphQL split unavailable: " + str(e), file=sys.stderr)

    private = max(restricted, by_repo_private)

    # maxRepositories caps at 100, so a very wide year could undercount by-repo. The
    # max() above already guards that. What is NOT guarded is a nonsense answer, so
    # refuse rather than publish one.
    if private > total:
        raise SystemExit(
            "FATAL: computed private contributions (" + str(private)
            + ") exceeds the calendar total (" + str(total) + "). Refusing to publish.")
    return private, False


def repos(user, token):
    data = json.loads(get(
        "https://api.github.com/users/" + user
        + "/repos?per_page=100&type=owner&sort=pushed", token))
    return [r for r in data
            if not r["fork"] and not r["archived"] and not r["private"]
            and r["name"] != user]


def showcased(rs):
    """Selection is a GitHub topic, never a hardcoded list.

    Rename a repo and nothing breaks. Archive it and it leaves the profile on the next
    run. Promote a project by adding one topic from the repo settings page.
    """
    picked = [r for r in rs if "showcase" in (r.get("topics") or [])]
    picked.sort(key=lambda r: (
        "showcase-lead" not in (r.get("topics") or []),
        -_epoch(r["pushed_at"]),
    ))
    return picked[:6]


def dbt_evidence(user, token):
    """Read the ripple-proof sibling PRs at render time.

    Hardcoding the PR numbers and the word "open" would put a fact in two systems,
    which is the exact thing this generated block exists to prevent. The day one is
    merged, the profile should say so by itself.

    Each sibling's newest ripple-proof run is read whatever its state, so the page can
    say which are open, which merged and which were closed without merging. Reading
    only open ones, as this used to, made a PR closed unmerged read as "merged" and
    dropped its repository from a sentence that still said four. A run is a pull
    request this account opened from a `ripple-proof/` branch, the prefix ripple-proof
    gives every branch it pushes, so a maintenance PR by the same account, or anyone
    else's PR, is never taken for the evidence.

    Returns [(name, url, state)], state "open", "merged" or "closed". A sibling with no
    run is left out, and the sentence counts what is listed. If any sibling cannot be
    read at all (a network, HTTP or decoding failure of any kind), the list is empty and
    the page leaves the sentence out for the day, rather than list three under "four"
    or call three of four "all open". Both cases put a warning on the Actions run.
    """
    def is_run(p):
        return (((p.get("user") or {}).get("login") or "").lower() == user.lower()
                and ((p.get("head") or {}).get("ref") or "").startswith("ripple-proof/"))

    def warn(msg):
        print("warning: " + msg, file=sys.stderr)
        print("::warning::" + msg)

    out = []
    for name in DBT_REPOS:
        repo = user + "/ripple-proof-dbt-" + name
        run = None
        try:
            # Newest first, a page at a time, so a run behind other people's PRs is still
            # found. Five pages of 100 is far past anything these repositories hold.
            for page in range(1, 6):
                prs = json.loads(get(
                    "https://api.github.com/repos/" + repo
                    + "/pulls?state=all&sort=created&direction=desc&per_page=100&page="
                    + str(page), token))
                run = next((p for p in prs if is_run(p)), None)
                if run or len(prs) < 100:
                    break
        except (OSError, http.client.HTTPException, ValueError) as e:
            warn("could not read PRs for " + repo + " (" + type(e).__name__ + ": " + str(e)
                 + "): the dbt evidence sentence is left out today")
            return []
        if run is None:
            warn(repo + " has no ripple-proof pull request by " + user
                 + ": left out of the dbt evidence sentence")
            continue
        state = "open" if run["state"] == "open" else ("merged" if run.get("merged_at") else "closed")
        out.append((name, run["html_url"], state))
    return out


def _epoch(iso):
    return datetime.datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()


def days_since(iso):
    d = datetime.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return (datetime.datetime.now(datetime.timezone.utc) - d).days


def collect(user, token, today):
    """Every fact the page states, as data. The theme renderer lays it out."""
    total = calendar_total(user)
    private, approx = contribution_split(user, token, total)
    all_public = repos(user, token)
    picked = showcased(all_public)
    dbt = dbt_evidence(user, token)
    rows = []
    for r in picked:
        rows.append({
            "name": r["name"], "url": r["html_url"],
            "desc": ascii_only((r.get("description") or "").strip().rstrip("."),
                               "description of " + r["name"]),
            "lang": (r.get("language") or "").strip(),
            "date": r["pushed_at"].split("T")[0],
            "home": (r.get("homepage") or "").strip(),
        })
    return {
        "n": len(all_public), "total": total, "private": private, "approx": approx,
        "freshest_days": min([days_since(r["pushed_at"]) for r in picked] or [9999]),
        "picked": rows,
        "dbt_links": dbt, "today": today,
    }


def render(user, token, today):
    total = calendar_total(user)
    private, approx = contribution_split(user, token, total)
    all_public = repos(user, token)
    picked = showcased(all_public)
    lines = []

    n = len(all_public)
    if private:
        about = "about " if approx else ""
        lines.append(
            str(n) + " original public repositories. Most of the work is not here: "
            "over the last 12 months, " + about + format(private, ",") + " of "
            + format(total, ",") + " contributions were in private repositories "
            "(client delivery, product builds, and security research).")
    else:
        lines.append(
            str(n) + " original public repositories, out of " + format(total, ",")
            + " contributions in the last 12 months.")
    lines.append("")

    # There is deliberately no "shipped this month" lead. Adding a topic or a CI badge
    # touches pushed_at and would make that sentence true without any work having
    # shipped, which is the class of claim this profile is built to avoid.
    freshest = min([days_since(r["pushed_at"]) for r in picked] or [9999])
    if picked and freshest <= 120:
        lines.append("Most recent public work:")
        lines.append("")
        for r in picked:
            desc = ascii_only((r.get("description") or "").strip().rstrip("."),
                              "description of " + r["name"])
            # GitHub reports no primary language for config-only repos. Print nothing
            # rather than "n/a", which reads as a gap in the data.
            lang = (r.get("language") or "").strip()
            lang_part = lang + ". " if lang else ""
            date = r["pushed_at"].split("T")[0]
            home = (r.get("homepage") or "").strip()
            extra = " [Walkthrough](" + home + ")" if home.startswith("http") else ""
            lines.append("- **[" + r["name"] + "](" + r["html_url"] + ")** - " + desc
                         + ". " + lang_part + "Updated " + date + "." + extra)
        lines.append("")
    else:
        lines.append(
            "Nothing public has changed in the last four months. That is the normal "
            "state here. Start with [ripple-proof](https://github.com/" + user
            + "/ripple-proof), or browse [all source repositories](" + REPOS_TAB + ").")
        lines.append("")

    # One wording for every path that prints this sentence: the page module owns it.
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from themes.page import dbt_sentence
    sentence = dbt_sentence(dbt_evidence(user, token), markdown=True)
    if sentence:
        lines.append(sentence)
        lines.append("")

    lines.append("_Generated " + today + " from the GitHub API._")
    return "\n".join(lines) + "\n"


def strip_stamp(text):
    return STAMP_RE.sub("", text).strip()


def apply(block_path, readme_path, max_age):
    new = open(block_path, encoding="utf-8").read()
    src = open(readme_path, encoding="utf-8").read()
    pat = re.compile(re.escape(START) + r"[\s\S]*?" + re.escape(END))
    m = pat.search(src)
    if not m:
        raise SystemExit("FATAL: markers not found in " + readme_path)
    current = m.group(0)[len(START):-len(END)]

    body_changed = strip_stamp(current) != strip_stamp(new)
    stale = True
    sm = STAMP_RE.search(current)
    if sm:
        age = (datetime.date.today() - datetime.date.fromisoformat(sm.group(1))).days
        stale = age >= max_age

    changed = body_changed or stale
    if changed:
        out = src[:m.start()] + START + "\n" + new + END + src[m.end():]
        open(readme_path, "w", encoding="utf-8", newline="\n").write(out)

    gho = os.environ.get("GITHUB_OUTPUT")
    if gho:
        with open(gho, "a", encoding="utf-8") as f:
            f.write("changed=" + ("true" if changed else "false") + "\n")
    print("changed=" + str(changed) + " body_changed=" + str(body_changed)
          + " stale=" + str(stale))


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("render")
    r.add_argument("--user", required=True)
    r.add_argument("--out", required=True)
    a = sub.add_parser("apply")
    a.add_argument("--block", required=True)
    a.add_argument("--readme", required=True)
    a.add_argument("--max-stamp-age-days", type=int, default=7)
    d = sub.add_parser("data", help="write the facts as JSON for scripts/profile_theme.py render")
    d.add_argument("--user", required=True)
    d.add_argument("--out", required=True)
    args = p.parse_args()

    if args.cmd == "data":
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        today = datetime.date.today().isoformat()
        data = collect(args.user, token, today)
        out_dir = os.path.dirname(args.out)
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        open(args.out, "w", encoding="utf-8", newline="\n").write(json.dumps(data, indent=2) + "\n")
        print(json.dumps({k: v for k, v in data.items() if k != "picked"}, indent=2))
    elif args.cmd == "render":
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        today = datetime.date.today().isoformat()
        text = render(args.user, token, today)
        out_dir = os.path.dirname(args.out)
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        open(args.out, "w", encoding="utf-8", newline="\n").write(text)
        print(text)
    else:
        apply(args.block, args.readme, args.max_stamp_age_days)


if __name__ == "__main__":
    main()
