#!/usr/bin/env python3
"""Enforce the rendering contract for the itxcrusher profile README.

Python 3.11+ stdlib only. Run locally or from .github/workflows/readme-check.yml.
Every rule here exists because something on the live profile broke that way once, or
because the theme engine could break it silently.

  R1   every relative image resolves to a tracked file
  R2   third-party image hosts: zero (this repository's output and cards branches excepted)
  R3   the required text survives image death
  R4   alt text carries content (a heading image may use its heading text)
  R5   README.md and every SVG are plain ASCII
  R6   every drawn slice matches its viewport band (canvas width, and type on the
       band's scale); the two motif images keep the 900 canvas and the 41-unit floor
  R7   SVGs are self-contained: no script, no imports, no external refs, no
       prefers-color-scheme (theme pairing is <picture>'s job), system fonts only,
       role="img" and a <title>
  R8   a committed image may only render numbers that are hand-authored constants
  R9   retired 2026-12-22: the page no longer lists repositories (GitHub's pins do)
  R10  identity strings agree across README, the header art and the account
  R11  retired 2026-12-22: the page no longer has an API-generated block to date
  R12  the page wears exactly one theme, and it is a catalogued one, with its header,
       tools band and sign-off present and every card drawn for that theme
  R13  page weight: what one reader downloads stays under budget, today and, where the
       cards are drawn, in every look the page can wear
  R14  light-variant accents carry weight, so the light page never reads as a
       washed-out copy of the dark one

Exit 0 if every rule passes, 1 otherwise.
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from themes.fullpage import allowed_sizes  # noqa: E402
from themes.page import CARDS_BRANCH, OUTPUT_BRANCH  # noqa: E402
from themes.page_art import cards_version  # noqa: E402
from themes.textpanel import BAND_BY_KEY as PANEL_BANDS  # noqa: E402

README = "README.md"
USER = "itxcrusher"
THEME_INDEX = "assets/index.json"

OWN_BRANCHES = (OUTPUT_BRANCH, CARDS_BRANCH)
NAME = "Muhammad Hassaan Javed"
# The names the GitHub account may show. Anything else means the field was changed by
# accident or by someone else.
ACCEPTED_ACCOUNT_NAMES = {"Hassaan", "CRUSHER", "Muhammad Hassaan Javed"}

# R3: the page must still say who this is, what he does and how to reach him if every
# image dies. Every string below lives in the page's markdown (themes/page.py), never
# inside an SVG.
REQUIRED_TEXT = [
    NAME,
    "@" + USER,
    "muhammadhassaanjaved99@gmail.com",
    "InfraForge",
    "muhammadhassaanjaved.com",
    "engineer and founder",
]
# The cards are published to the cards branch by scripts/publish_cards.py, not committed
# here. `profile_theme.py cards --out DIR` draws the same files. Point CHECK_CARDS_DIR at
# DIR and R5-R8, R12 and R13 cover the cards too.
CARDS_DIR = os.environ.get("CHECK_CARDS_DIR", "")

APPROVED_FONT_TOKENS = (
    "-apple-system", "BlinkMacSystemFont", "Segoe UI", "Ubuntu", "Helvetica Neue",
    "Arial", "sans-serif", "ui-monospace", "SFMono-Regular", "Menlo", "Consolas",
    "monospace", "Georgia", "Times New Roman", "serif",
)
# Verified to render inside an <img>-loaded SVG under GitHub's CSP: gradients, filters,
# clipPath/mask/pattern via url(#...), CSS @keyframes and SMIL. What is still banned
# either cannot load (script, imports, external hrefs) or renders inconsistently
# across engines (prefers-color-scheme inside the SVG; WebKit ignores it).
FORBIDDEN_SVG_TOKENS = ("<script", "@import", 'href="http', "url(http", 'url("http',
                        "url('http", "prefers-color-scheme", "@font-face", "<image",
                        "<foreignObject", "<a ")
PAGE_WEIGHT_BUDGET = 160 * 1024
# The drawn page has no single canvas width or type floor: each viewport band declares
# both, and every slice is checked against the same table the builder lays out from.
ART_DIR = "assets/art/"
# The hero and the sign-off are one image for every viewport, not a per-band set, so
# their type has to survive the column shrinking to 238px: 41 units renders about
# 11px there, which is the floor the original contract was built on.
MOTIF_MIN_FONT = 41


def _authored_numbers():
    """Every number that appears in the hand-authored strings in themes/page.py."""
    from themes import page as P
    from themes.catalog import THEMES
    blob = " ".join([P.NAME, P.HANDLE, P.EMAIL, P.STATEMENT, P.FOOTER, P.TOOLS_ALT]
                    + [x for item in P.LAYOUT for x in item[1:] if isinstance(x, str)]
                    + [k for k, _ in P.STACK] + [x for _, v in P.STACK for x in v]
                    + [t["signoff"] for t in THEMES])
    return set(tok.rstrip(".,") for tok in re.findall(r"\d[\d.,]*", blob))


AUTHORED_NUMBERS = _authored_numbers()

IMG_RE = re.compile(r"<img\b[^>]*>", re.I)
ATTR_RE = re.compile(r'(\w[\w-]*)\s*=\s*"([^"]*)"')
SRCSET_RE = re.compile(r'<source\b[^>]*srcset\s*=\s*"([^"]+)"[^>]*>', re.I)
THEME_STAMP_RE = re.compile(r"<!-- theme: ([a-z0-9-]+) \| mode: ([a-z:0-9-]+) \| date: (\d{4}-\d{2}-\d{2}) -->")

failures = []
notes = []


def fail(rule, msg):
    failures.append(rule + ": " + msg)


def ok(rule, msg):
    notes.append(rule + ": " + msg)


def imgs(text):
    return [dict(ATTR_RE.findall(tag)) for tag in IMG_RE.findall(text)]


def local_path(src):
    if src.startswith("http"):
        return None
    return src[2:] if src.startswith("./") else src


def published_looks(version, tries=5, pause=20):
    """The looks published under this version of the cards: a list, [] when the version is
    not on the cards branch, None when GitHub could not be asked. Only a 404 or a 410 says
    that it is not there. A rate limit or a server error says nothing. GitHub keeps a 404
    for about a minute, so the tries last longer than that."""
    looks = None
    for attempt in range(tries):
        if attempt:
            time.sleep(pause)
        try:
            req = urllib.request.Request("%s%s/index.json" % (CARDS_BRANCH, version),
                                         headers={"User-Agent": "itxcrusher-contract"})
            return json.load(urllib.request.urlopen(req, timeout=15))["looks"]
        except urllib.error.HTTPError as e:
            looks = [] if e.code in (404, 410) else None
        except Exception:  # noqa: BLE001
            looks = None
    return looks


def heaviest_load(paths):
    """The most one reader downloads, in bytes. The page is drawn once per viewport band
    and colour scheme and a browser fetches one of each, so summing every file would fail
    a page nobody downloads. The header and sign-off are drawn per scheme only, so they
    count in every band of their scheme."""
    per_band, per_scheme, fixed = {}, {}, 0
    for p in paths:
        if not os.path.isfile(p):
            continue
        size = os.path.getsize(p)
        name = p.replace(os.sep, "/")
        m = re.search(r"-(xs|sm|md|lg)-(dark|light)\.svg$", name)
        s = re.search(r"-(dark|light)\.svg$", name)
        if m:
            per_band[m.groups()] = per_band.get(m.groups(), 0) + size
        elif s:
            per_scheme[s.group(1)] = per_scheme.get(s.group(1), 0) + size
        else:
            fixed += size
    if per_band:
        return fixed + max(v + per_scheme.get(scheme, 0) for (_band, scheme), v in per_band.items())
    return fixed + max(per_scheme.values(), default=0)


def main():
    if not os.path.isfile(README):
        print("FATAL: run this from the repository root", file=sys.stderr)
        return 1
    text = open(README, encoding="utf-8").read()
    tags = imgs(text)
    srcsets = SRCSET_RE.findall(text)
    all_srcs = [t.get("src", "") for t in tags] + srcsets
    local = sorted(set(p for p in (local_path(s) for s in all_srcs) if p))

    # R1 assets resolve to tracked files
    missing = []
    for path in local:
        if not os.path.isfile(path):
            missing.append(path)
            continue
        r = subprocess.run(["git", "ls-files", "--error-unmatch", path], capture_output=True)
        if r.returncode != 0:
            missing.append(path + " (exists but untracked)")
    if missing:
        fail("R1", "unresolved image src: " + ", ".join(missing))
    else:
        ok("R1", "all %d relative image sources resolve to tracked files" % len(local))

    # R1b the images on this repository's other branches resolve too. A missing one shows
    # as a broken image on the live page while every relative path is fine. Only a 404 or
    # a 410 is a failure: a rate limit or a server error is the network being unavailable,
    # not a dead image.
    remote = sorted(set(u for u in all_srcs if u.startswith(OUTPUT_BRANCH)))
    if remote:
        dead, unreachable = [], False
        for u in remote:
            try:
                req = urllib.request.Request(u, method="HEAD",
                                             headers={"User-Agent": "itxcrusher-contract"})
                urllib.request.urlopen(req, timeout=15)
            except urllib.error.HTTPError as e:
                if e.code in (404, 410):
                    dead.append("%s (HTTP %s)" % (u.rsplit("/", 1)[-1], e.code))
                else:
                    unreachable = True
            except Exception:  # noqa: BLE001
                unreachable = True
        if dead:
            fail("R1", "referenced but not published: " + ", ".join(dead))
        elif unreachable:
            ok("R1", "%d output-branch image(s) not verified (network unavailable)" % len(remote))
        else:
            ok("R1", "all %d output-branch image(s) resolve" % len(remote))
    # The cards, as (version, look, file). One request instead of a hundred: a version is
    # published whole, in one commit, and never changed, so its index speaks for its files.
    cards = sorted(set(tuple((u[len(CARDS_BRANCH):].split("/", 2) + ["", ""])[:3])
                       for u in all_srcs if u.startswith(CARDS_BRANCH)))
    worn = sorted(set(c[:2] for c in cards))
    version = worn[0][0] if len(worn) == 1 else None
    if not cards:
        fail("R1", "the page points at no cards")
    elif version is None:
        fail("R1", "the page mixes cards from %s" % ", ".join("/".join(w) for w in worn))
    else:
        looks = published_looks(version)
        if looks is None:
            ok("R1", "cards %s not verified (network unavailable)" % version)
        elif worn[0][1] not in looks:
            fail("R1", "the page points at cards %s/%s, which are not on the cards branch. Run "
                 "`python scripts/publish_cards.py`, which only adds, then re-run this check" % worn[0])
        else:
            ok("R1", "cards %s are published, %d looks" % (version, len(looks)))
    if version and version != cards_version():
        ok("R1", "this commit draws newer cards (%s) than the page wears: the next profile run "
           "publishes them and moves the page" % cards_version())

    # R2 third-party image budget is zero
    foreign = [u for u in all_srcs if u.startswith("http") and not u.startswith(OWN_BRANCHES)]
    if foreign:
        fail("R2", "third-party image host: " + ", ".join(foreign))
    else:
        ok("R2", "no third-party image hosts")

    # R3 text survives image death
    # What a reader sees with images off: no images, no link targets, no tags. Checking the
    # raw markdown would let a card's href satisfy a string no reader can see.
    stripped = IMG_RE.sub("", text)
    stripped = re.sub(r"<!--.*?-->", "", stripped, flags=re.S)
    stripped = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", stripped)
    stripped = re.sub(r"<[^>]+>", "", stripped)
    gone = [s for s in REQUIRED_TEXT if s not in stripped]
    if gone:
        fail("R3", "required text missing with images off: " + "; ".join(gone))
    else:
        ok("R3", "%d required strings survive image removal" % len(REQUIRED_TEXT))

    # R4 alt text carries content.
    # An image that IS a heading is exempt from the length floor: its correct alt is the
    # heading text, which is short by design, and the surrounding <h2> already tells a
    # screen reader what it is. The floor exists to catch lazy alt like "banner", and the
    # artifact-label check below still applies to every image.
    heading_alts = set()
    for line in text.splitlines():
        if re.match(r"^#{1,6}\s", line):
            heading_alts.update(m.get("alt", "") for m in imgs(line))
    bad_alt = []
    for t in tags:
        alt = t.get("alt", "")
        if not alt.strip():
            bad_alt.append("empty alt")
        elif len(alt) < 20 and alt not in heading_alts:
            bad_alt.append(repr(alt) + " (under 20 chars)")
        elif re.search(r"\b(card|banner|image|graph|animation|icon)s?$", alt.strip().rstrip("."), re.I):
            bad_alt.append(repr(alt) + " (ends in an artifact label)")
    if bad_alt:
        fail("R4", "; ".join(bad_alt))
    else:
        ok("R4", "all %d images carry content-bearing alt text" % len(tags))

    # R5 plain ASCII in the README
    offenders = sorted(set(c for c in text if ord(c) > 127))
    if offenders:
        fail("R5", "non-ASCII in README: " + repr(offenders))
    else:
        ok("R5", "README is plain ASCII")

    # R6 + R7 + R8 over every authored SVG (the whole theme library, not just today's)
    svgs = sorted(os.path.join(dp, f) for root in ("assets", CARDS_DIR) if root and os.path.isdir(root)
                  for dp, _, fs in os.walk(root) for f in fs if f.endswith(".svg"))
    svg_fail = 0
    smallest = 10 ** 6
    for svg_path in svgs:
        raw = open(svg_path, encoding="utf-8").read()
        bad = False
        if any(ord(c) > 127 for c in raw):
            fail("R5", svg_path + " is not plain ASCII")
            bad = True
        try:
            root = ET.fromstring(raw)
        except ET.ParseError as e:
            fail("R7", svg_path + " is not valid XML: " + str(e))
            svg_fail += 1
            continue
        rel = svg_path.replace(os.sep, "/")
        is_motif = rel.startswith(ART_DIR)
        vb = (root.get("viewBox") or "").split()
        sizes = [int(x) for x in re.findall(r'font-size="(\d+)"', raw)]
        if is_motif:
            # Motif art, not laid-out prose: one image for every viewport, nothing in it
            # wraps, so there is no per-band scale for it to sit on. It keeps the original
            # contract instead, a 900 canvas and a type floor high enough to stay legible
            # when the column shrinks to 238px.
            if len(vb) != 4 or vb[2] != "900":
                fail("R6", svg_path + " motif art must be 900 units wide, got " + repr(vb))
                bad = True
            small = [x for x in sizes if x < MOTIF_MIN_FONT]
            if small:
                fail("R6", svg_path + " motif type below the %d-unit floor: %s"
                     % (MOTIF_MIN_FONT, small))
                bad = True
            if sizes:
                smallest = min(smallest, min(sizes))
        else:
            band = os.path.basename(rel).rsplit("-", 2)[-2]
            spec = PANEL_BANDS.get(band)
            if spec is None:
                fail("R6", svg_path + " is not named for a known viewport band")
                bad = True
            else:
                # Each band declares its canvas width and its base type size. Everything
                # the page draws must sit on that band's scale: a size between the rungs
                # is how a hand-tuned heading ends up at 6px on a phone.
                if len(vb) != 4 or vb[2] != str(spec[2]):
                    fail("R6", svg_path + " band %s must be %d units wide, got %r"
                         % (band, spec[2], vb))
                    bad = True
                allowed = allowed_sizes(spec[3])
                off = sorted(set(x for x in sizes if x not in allowed))
                if off:
                    fail("R6", svg_path + " band %s uses type off the scale %s: %s"
                         % (band, sorted(allowed), off))
                    bad = True
                if sizes:
                    smallest = min(smallest, min(sizes))
        forbidden = [tok for tok in FORBIDDEN_SVG_TOKENS if tok in raw]
        if forbidden:
            fail("R7", svg_path + " contains forbidden token(s): " + str(forbidden))
            bad = True
        for fam in re.findall(r'font-family="([^"]*)"', raw):
            for part in [p.strip().strip("'\"") for p in fam.split(",")]:
                if part and part not in APPROVED_FONT_TOKENS:
                    fail("R7", svg_path + " uses unapproved font " + repr(part))
                    bad = True
        if root.get("role") != "img":
            fail("R7", svg_path + ' is missing role="img"')
            bad = True
        if root.find("{http://www.w3.org/2000/svg}title") is None:
            fail("R7", svg_path + " is missing a <title> element")
            bad = True
        # R8. A live fact inside a drawn image goes stale silently: the file is written
        # once and the fact moves on. A hand-authored constant cannot drift, so a flat ban
        # on digits is the wrong rule. The rule is: an image may only render numbers that
        # appear in the authored constants.
        rendered = ("{http://www.w3.org/2000/svg}text", "{http://www.w3.org/2000/svg}tspan")
        for el in root.iter():
            if el.tag not in rendered or not el.text:
                continue
            for tok in re.findall(r"\d[\d.,]*", el.text):
                if tok.rstrip(".,") not in AUTHORED_NUMBERS:
                    fail("R8", svg_path + " renders %r, which is not a hand-authored "
                         "constant: a live fact in a drawn image goes stale" % tok)
                    bad = True
        svg_fail += bad
    if svgs and not svg_fail:
        nm = sum(1 for x in svgs if x.replace(os.sep, "/").startswith(ART_DIR))
        ok("R6", "%d drawn slices match their band's canvas and type scale, and %d motif "
                 "images hold the 900 canvas" % (len(svgs) - nm, nm))
        ok("R7", "every SVG is self-contained, system-font, labelled")
        ok("R8", "every number an SVG renders is a hand-authored constant")

    # R10 identity strings: the legal name in the README and in every hero variant the
    # README references; the account name a known identity.
    hero_variants = [p for p in local if os.path.basename(p).startswith("hero-")]
    if NAME not in text:
        fail("R10", "the README does not contain " + repr(NAME))
    if not hero_variants:
        fail("R10", "the README references no hero image")
    for hv in hero_variants:
        if os.path.isfile(hv) and NAME not in open(hv, encoding="utf-8").read():
            fail("R10", hv + " does not contain " + repr(NAME))
    try:
        acct = subprocess.run(["gh", "api", "users/" + USER, "--jq", ".name"], capture_output=True, text=True)
    except FileNotFoundError:
        acct = subprocess.CompletedProcess([], 1, "", "gh is not installed")
    if acct.returncode != 0:
        if os.environ.get("CHECK_SKIP_ACCOUNT"):
            ok("R10", "account name check skipped (CHECK_SKIP_ACCOUNT set)")
        else:
            fail("R10", "could not read the account name from the public API: " + acct.stderr.strip()[:120])
    elif acct.stdout.strip() not in ACCEPTED_ACCOUNT_NAMES:
        fail("R10", "account name is %r, expected one of %r" % (acct.stdout.strip(), sorted(ACCEPTED_ACCOUNT_NAMES)))
    elif NAME in text and hero_variants and all(NAME in open(hv, encoding="utf-8").read() for hv in hero_variants):
        ok("R10", "%r present in README and %d hero variant(s); account name %r is a known identity"
           % (NAME, len(hero_variants), acct.stdout.strip()))

    # R12 exactly one theme, and a catalogued one
    drawn_dir = os.path.join(CARDS_DIR, version) if CARDS_DIR and version == cards_version() else ""
    m = THEME_STAMP_RE.search(text)
    if not m:
        fail("R12", "no theme stamp (<!-- theme: slug | mode: ... | date: ... -->) at the top of the README")
    else:
        slug = m.group(1)
        used = set(re.findall(r"assets/(?:pages|art)/([a-z0-9-]+)/", text))
        if used != {slug}:
            fail("R12", "README wears theme %r but references assets from %r" % (slug, sorted(used)))
        try:
            idx = json.load(open(THEME_INDEX, encoding="utf-8"))
            if slug not in idx.get("all", []):
                fail("R12", "theme %r is not in %s" % (slug, THEME_INDEX))
            else:
                expected = {"tools", "hero", "signoff"}
                stems = set(re.findall(
                    r"assets/pages/%s/([a-z]+)-(?:xs|sm|md|lg)-(?:dark|light)\.svg" % slug, text))
                stems |= set(re.findall(r"assets/art/%s/([a-z]+)-(?:dark|light)\.svg"
                                        % slug, text))
                if stems != expected:
                    fail("R12", "theme %r is missing pieces: %s" % (slug, sorted(expected - stems)))
                else:
                    ok("R12", "the page wears one catalogued theme, %r, with every piece present" % slug)
                # The tools band is drawn at build time, the alt text at render time, both
                # from STACK in themes/page.py. Editing STACK without rebuilding leaves the
                # drawing and its alt text saying different things, so the band's <desc>
                # must equal today's alt text.
                from themes import page as P
                drawn = sorted(set(re.findall(
                    r"assets/pages/%s/tools-(?:xs|sm|md|lg)-(?:dark|light)\.svg" % slug, text)))
                stale = []
                for tp in drawn:
                    if os.path.isfile(tp):
                        d = ET.parse(tp).getroot().find("{http://www.w3.org/2000/svg}desc")
                        if d is None or (d.text or "").strip() != P.TOOLS_ALT:
                            stale.append(os.path.basename(tp))
                if stale:
                    fail("R12", "tools band out of date with STACK in themes/page.py (run "
                         "`python scripts/profile_theme.py build`): " + ", ".join(stale))
                elif drawn:
                    ok("R12", "the %d tools band files match STACK" % len(drawn))
                # Every card the page points at must be today's look's card, and must be one
                # the engine draws, where this commit's cards are the ones the page wears.
                wrong = ["/".join(c) for c in cards if c[1] != slug]
                missing = ["/".join(c) for c in cards
                           if drawn_dir and not os.path.isfile(os.path.join(CARDS_DIR, *c))]
                if wrong:
                    fail("R12", "cards from another look: " + ", ".join(wrong[:4]))
                elif missing:
                    fail("R12", "cards the page points at were not drawn: " + ", ".join(missing[:4]))
                else:
                    ok("R12", "%d card files, all %r's%s" % (len(cards), slug, ", all drawn" if drawn_dir
                       else " (this commit's drawing of them not available to compare)"))
                # A page that wears this commit's cards is this commit's page, word for word:
                # a card lost in a merge or a link edited by hand shows up here.
                if version == cards_version():
                    from themes.catalog import ACTIVE, BY_SLUG
                    if text != P.render_readme(BY_SLUG[slug], m.group(3), m.group(2), len(ACTIVE)):
                        fail("R12", "README.md is not what the engine renders (run `python "
                             "scripts/profile_theme.py render --theme %s`)" % slug)
                    else:
                        ok("R12", "README.md is exactly what the engine renders")
        except (OSError, ValueError) as e:
            fail("R12", "cannot read %s: %s" % (THEME_INDEX, e))

    # R13 page weight, measured as what ONE reader downloads. Weighed for every look whose
    # cards are drawn here, not only today's, so a look that is too heavy fails the push
    # that made it so and not the morning it is drawn. The snake is made elsewhere and not
    # counted.
    if CARDS_DIR:
        own = os.path.join(CARDS_DIR, cards_version())
        weights = {}
        for look in sorted(os.listdir(own)) if os.path.isdir(own) else []:
            if os.path.isdir(os.path.join(own, look)):
                weights[look] = heaviest_load(
                    os.path.join(d, f) for d in (os.path.join(own, look), "assets/art/" + look,
                                                 "assets/pages/" + look)
                    if os.path.isdir(d) for f in os.listdir(d))
        heavy = ["%s %d KB" % (k, v // 1024) for k, v in weights.items() if v > PAGE_WEIGHT_BUDGET]
        if not weights:
            fail("R13", "CHECK_CARDS_DIR is set but holds no cards of version " + cards_version())
        elif heavy:
            fail("R13", "over the %d KB budget: %s" % (PAGE_WEIGHT_BUDGET // 1024, ", ".join(heavy)))
        else:
            top = max(weights, key=weights.get)
            ok("R13", "the heaviest of %d look(s), %r, loads %d KB of a %d KB budget"
               % (len(weights), top, weights[top] // 1024, PAGE_WEIGHT_BUDGET // 1024))
    else:
        ok("R13", "without its cards the page loads %d KB of a %d KB budget (set CHECK_CARDS_DIR "
           "to weigh them)" % (heaviest_load(local) // 1024, PAGE_WEIGHT_BUDGET // 1024))

    # R14 light accents carry weight.
    # Measured 2026-08-27 before this rule existed: accent contrast averaged 10.7:1 on
    # the dark variants and 5.1:1 on the light ones, 21 of 47 below WCAG AA. Dark gets
    # presence from glow against a deep ground; on white the only equivalent is ink
    # density. catalog.py normalises at import; this stops it regressing in what ships.
    try:
        sys.path.insert(0, os.getcwd())
        from themes.catalog import THEMES, LIGHT_ACCENT_FLOOR
        from themes.svg import contrast as _contrast
        weak = []
        for _t in THEMES:
            lp = _t["light"]
            for key in ("acc", "acc2"):
                if key in lp:
                    c = _contrast(lp[key], lp["bg"])
                    if c < LIGHT_ACCENT_FLOOR:
                        weak.append("%s.%s %.1f:1" % (_t["slug"], key, c))
        if weak:
            fail("R14", "light accent below %.1f:1: %s" % (LIGHT_ACCENT_FLOOR, ", ".join(weak[:6])))
        else:
            ok("R14", "all %d themes clear the %.1f:1 light-accent floor" % (len(THEMES), LIGHT_ACCENT_FLOOR))
    except ImportError:
        ok("R14", "theme engine not present; light-accent floor not applicable")

    for n in notes:
        print("  pass  " + n)
    if failures:
        print("")
        for f in failures[:40]:
            print("  FAIL  " + f)
        if len(failures) > 40:
            print("  ... and %d more" % (len(failures) - 40))
        print("\nrendering contract: %d failure(s)" % len(failures))
        return 1
    print("\nrendering contract: all checks pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
