"""The drawn pieces of the page, in the look of the day.

The page is a stack of drawn pieces, and every piece that points somewhere is one whole
image wrapped in one link: GitHub strips <map> and <area>, so a part of an image cannot
be a link, but a whole image can. So each thing on the page is its own card.

  tools     the stack as pills. Committed per look under assets/pages/<look>/.
  cards     the statement strip, the drawn section headings and one card per thing.
            Drawn for every look by `profile_theme.py cards` in the daily run and
            published with the contribution snake to the output branch, which is one
            orphan commit, so thousands of drawings never pile up in this repo.

Every card in a look is the same height at a given viewport band and colour scheme: the
tallest card's box sets it, so the page reads as one even column of cards.
"""
from themes.fullpage import Flow
from themes.svg import contrast, mix
from themes.textpanel import BANDS

PAGES_DIR = "assets/pages"
# A heading on its own image can use nearly the full width; the rule after it shrinks.
HEADING_FRAC = 0.92
# The kicker sits on the card ground, which is darker than the page ground the muted
# colour was tuned for. Moving it a quarter of the way to the ink clears 4.5:1 in every
# look (the worst needed 15%), and build_cards asserts that it does.
KICKER_TO_INK = 0.25


def _tools(theme, variant, band, content):
    fl = Flow(theme, variant, band)
    fl.space(fl.pad)
    fl.pill_rows(content["stack"])
    # pill_rows leaves a row gap after the last row, and render() adds the band's pad
    # below, so taking the gap back makes the space above and below the pills equal.
    fl.y -= fl.base * 0.3 * 1.4
    return fl.render("Tools", desc=content["tools_alt"])


def _statement(theme, variant, band, line):
    fl = Flow(theme, variant, band)
    fl.space(fl.pad * 0.55)
    fl.wrap(line, fl.s["lead"], fl.p["acc"], 700)
    fl.y -= fl.pad * 0.45
    return fl.render(line, desc=line)


def _section(theme, variant, band, label, size=None):
    fl = Flow(theme, variant, band)
    fl.space(-fl.base * 0.9)
    fl.section(label, size=size, frac=HEADING_FRAC)
    fl.y -= fl.pad * 0.75
    return fl.render(label, desc=label, ambient=False)


def _card(theme, variant, band, kicker, title, body, box_h=None, title_size=None):
    """One thing on the page. Returns (svg, the box's natural height); with box_h the
    box is stretched to that height so every card in the column matches."""
    fl = Flow(theme, variant, band)
    fl.space(fl.base * 0.35)
    top = fl.y
    pad = fl.base * 0.85
    inset = fl._inset()
    fl.y += pad
    sx, si = fl.x, fl.inner
    fl.x += inset
    fl.inner -= inset + pad
    if theme["header"].get("case") == "upper":
        kicker = kicker.upper()
    kick = mix(fl.p["muted"], fl.p["ink"], KICKER_TO_INK)
    assert contrast(kick, mix(fl.p["bg"], fl.p["bg2"], 0.42)) >= 4.5, (theme["slug"], variant)
    fl.lines(kicker, fl.s["micro"], kick, 600)
    fl.space(fl.base * 0.1)
    fl.lines(title, title_size or fl.s["sub"], fl.p["acc"], 700)
    fl.space(fl.base * 0.15)
    fl.wrap(body, fl.s["body"], fl.p["ink"])
    fl.x, fl.inner = sx, si
    fl.y += pad * 0.8
    natural = fl.y - top
    if box_h:
        fl.y = top + box_h
    fl.box(top, fl.y, 0.42)
    fl.y -= fl.pad * 0.65
    return fl.render(title, desc="%s. %s" % (title, body), ambient=False), natural


def cards_digest(folder):
    """One fingerprint for a look's drawn cards: sha256 over every file's name and bytes,
    in name order. The daily run publishes it in cards/manifest.json, and the push check
    compares it with the cards this commit draws, so a card that was renamed or reworded
    but not yet published fails the check instead of showing old words on the live page."""
    import hashlib
    import os
    h = hashlib.sha256()
    for name in sorted(os.listdir(folder)):
        h.update(name.encode("utf-8") + b"\0")
        with open(os.path.join(folder, name), "rb") as fh:
            h.update(fh.read())
    return h.hexdigest()


def section_stem(label):
    return "h-" + label.lower().replace(" ", "-")


def build_static(theme, content):
    """{filename: svg} for the tools band of one look, every band and scheme."""
    out = {}
    for variant in ("dark", "light"):
        for key, _m, _w, _s in BANDS:
            out["tools-%s-%s.svg" % (key, variant)] = _tools(theme, variant, key, content)
    return out


def build_cards(theme, statement, layout):
    """{filename: svg} for one look's statement strip, section headings and cards.

    layout is page.LAYOUT in page order: ("section", label), ("card", key, kicker, title,
    body, url), ("tools",) and ("snake",). Only sections and cards are drawn here. Every
    heading in a look takes the smallest rung any of them needs, so none is drawn smaller
    than its neighbours, and every card's box takes the tallest card's height."""
    cards = [item for item in layout if item[0] == "card"]
    labels = [item[1] for item in layout if item[0] == "section"]
    out = {}
    for variant in ("dark", "light"):
        for key, _m, _w, _s in BANDS:
            probe = Flow(theme, variant, key)
            heading = min(probe.section_size(lab, HEADING_FRAC) for lab in labels) if labels else None
            # A card title is never larger than the headings above it. On a phone a wide
            # heading style can only fit a smaller rung, and the titles follow it down.
            title = min(probe.s["sub"], heading) if heading else None
            tallest = max(_card(theme, variant, key, c[2], c[3], c[4], title_size=title)[1]
                          for c in cards)
            out["statement-%s-%s.svg" % (key, variant)] = _statement(theme, variant, key, statement)
            for item in layout:
                if item[0] == "section":
                    out["%s-%s-%s.svg" % (section_stem(item[1]), key, variant)] = \
                        _section(theme, variant, key, item[1], size=heading)
                elif item[0] == "card":
                    out["c-%s-%s-%s.svg" % (item[1], key, variant)] = \
                        _card(theme, variant, key, item[2], item[3], item[4], box_h=tallest,
                              title_size=title)[0]
    return out


def picture(directory, stem, alt, base="./"):
    """Eight sources: four viewport bands times two colour schemes, narrowest first.
    base is "./" for a committed piece, or the output branch URL for a published one."""
    parts = ["<picture>"]
    for key, media, _w, _s in BANDS:
        dark = "(prefers-color-scheme: dark)" + ((" and " + media) if media else "")
        parts.append('<source media="%s" srcset="%s%s/%s-%s-dark.svg">' % (dark, base, directory, stem, key))
        if media:
            parts.append('<source media="%s" srcset="%s%s/%s-%s-light.svg">'
                         % (media, base, directory, stem, key))
    last = BANDS[-1][0]
    parts.append('<img src="%s%s/%s-%s-light.svg" width="100%%" alt="%s" />'
                 % (base, directory, stem, last, alt))
    parts.append("</picture>")
    return "".join(parts)
