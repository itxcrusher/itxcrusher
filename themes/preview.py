"""Two ways to look at every theme before it ships.

  gallery_markdown(themes)   assets/pages/README.md, browsable on GitHub
  preview_html(themes)       one local page: every theme's drawn pieces, both schemes

The gallery shows each look's header art. The local preview shows every drawn piece of
every look, cards included, for review before a change ships.
"""
import base64

from .page import picture
from .catalog import FAMILIES
from .textpanel import BANDS


def gallery_markdown(themes, n_active):
    out = [
        "# The looks", "",
        "My profile wears a different look each day, picked from the %d below by "
        "`.github/workflows/profile.yml` at 03:17 UTC, and never the same as yesterday. "
        "A look sets the header art, the cards, the type, the colours of the contribution "
        "snake and the sign-off. The words on the cards stay the same." % n_active, "",
    ]
    for fam, title in FAMILIES.items():
        rows = [t for t in themes if t["family"] == fam]
        if not rows:
            continue
        out.append("## " + title)
        out.append("")
        for t in rows:
            out.append("### %s" % t["name"])
            out.append("")
            out.append(picture("assets/art/" + t["slug"], "hero",
                               "%s look: the header, in this look's ground, ink and accent"
                               % t["name"]).replace("./assets/", "../../assets/"))
            out.append("")
            out.append(t["tagline"] + (" (disabled)" if t.get("disabled") else ""))
            out.append("")
    md = "\n".join(out)
    assert all(ord(ch) < 128 for ch in md)
    return md


def _b64(svg):
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


def preview_html(themes, band="lg", only=None):
    """Every theme's drawn pieces, both colour schemes, in one dependency-free file, in
    the order the README shows them (the contribution snake is drawn elsewhere).

    Rendered from the engine directly rather than read off disk, so it previews the
    code as it is now, built or not.
    """
    from . import page as P, page_art as A, render as R
    content = P.art_content()
    picked = [t for t in themes if not only or t["slug"] in only]
    sections = []
    for t in picked:
        cards = A.build_cards(t, P.STATEMENT, P.LAYOUT)
        cols = []
        for v in ("dark", "light"):
            end = "-%s-%s.svg" % (band, v)
            imgs = [R.hero(t, v), cards["statement" + end]]
            for item in P.LAYOUT:
                if item[0] == "section":
                    imgs.append(cards[A.section_stem(item[1]) + end])
                elif item[0] == "card":
                    imgs.append(cards["c-" + item[1] + end])
                elif item[0] == "tools":
                    imgs.append(A._tools(t, v, band, content))
            imgs.append(R.signoff(t, v))
            cols.append('<div class="v %s">%s</div>' % (
                v, "".join('<img src="%s">' % _b64(x) for x in imgs)))
        sections.append(
            '<section id="%s"><h2>%s <small>%s &middot; %s &middot; header %s</small></h2>'
            '<div class="pair">%s</div></section>'
            % (t["slug"], t["name"], t["family"], t["slug"], t["header"].get("style", "rule"),
               "".join(cols)))
    nav = " ".join('<a href="#%s">%s</a>' % (t["slug"], t["name"]) for t in picked)
    width = dict((k, w) for k, _m, w, _s in BANDS)[band]
    return (
        "<!doctype html><meta charset=utf-8><title>Theme preview</title>"
        "<style>"
        "body{margin:0;padding:20px 24px 60px;background:#161b22;color:#e6edf3;"
        "font:14px/1.5 ui-sans-serif,system-ui,sans-serif}"
        "h1{font-size:20px;margin:0 0 6px}p.lede{color:#8b949e;margin:0 0 14px}"
        "nav{position:sticky;top:0;background:#161b22;padding:10px 0;margin:0 0 20px;"
        "border-bottom:1px solid #30363d;line-height:2;z-index:2}"
        "nav a{color:#8b949e;text-decoration:none;margin-right:12px;font-size:12px}"
        "nav a:hover{color:#e6edf3}"
        "section{margin:0 0 48px;scroll-margin-top:70px}h2{font-size:16px;margin:0 0 8px}"
        "h2 small{color:#8b949e;font-weight:400;font-size:12px}"
        ".pair{display:flex;gap:16px;align-items:flex-start}"
        ".v{flex:1;min-width:0;padding:14px;border-radius:8px}"
        ".v.dark{background:#0d1117}.v.light{background:#fff}"
        ".v img{display:block;width:100%%;max-width:%dpx}"
        "</style>"
        "<h1>%d themes, %s band, dark and light</h1>"
        "<p class=lede>Rendered from the engine as it is right now. "
        "Jump with the index; each section shows one look's drawn pieces in page order.</p>"
        "<nav>%s</nav>%s"
        % (width, len(picked), band, nav, "".join(sections)))
