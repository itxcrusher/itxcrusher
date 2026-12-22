"""The drawn band between the text sections: the tools, in the look of the day.

Everything with a link is markdown in page.py, because a link cannot live inside an
image (GitHub strips <map> and <area>, so only a whole image can be a link). What is
left to draw is the tools band. It carries no live data, so one copy per look is built
ahead of time and committed under assets/pages/<look>/, four viewport bands times two
colour schemes.
"""
from themes.fullpage import Flow
from themes.textpanel import BANDS

PAGES_DIR = "assets/pages"


def _tools(theme, variant, band, content):
    fl = Flow(theme, variant, band)
    fl.space(fl.pad)
    fl.pill_rows(content["stack"])
    # pill_rows leaves a row gap after the last row, and render() adds the band's pad
    # below, so taking the gap back makes the space above and below the pills equal.
    fl.y -= fl.base * 0.3 * 1.4
    return fl.render("Tools", desc=content["tools_alt"])


def build_static(theme, content):
    """{filename: svg} for the tools band of one look, every band and scheme."""
    out = {}
    for variant in ("dark", "light"):
        for key, _m, _w, _s in BANDS:
            out["tools-%s-%s.svg" % (key, variant)] = _tools(theme, variant, key, content)
    return out


def picture(directory, stem, alt):
    """Eight sources: four viewport bands times two colour schemes, narrowest first."""
    parts = ["<picture>"]
    for key, media, _w, _s in BANDS:
        dark = "(prefers-color-scheme: dark)" + ((" and " + media) if media else "")
        parts.append('<source media="%s" srcset="./%s/%s-%s-dark.svg">' % (dark, directory, stem, key))
        if media:
            parts.append('<source media="%s" srcset="./%s/%s-%s-light.svg">'
                         % (media, directory, stem, key))
    last = BANDS[-1][0]
    parts.append('<img src="./%s/%s-%s-light.svg" width="100%%" alt="%s" />'
                 % (directory, stem, last, alt))
    parts.append("</picture>")
    return "".join(parts)
