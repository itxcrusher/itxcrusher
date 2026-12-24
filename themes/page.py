"""The page: every word on it, and the README renderer.

The page is a stack of drawn pieces in the look of the day. Each thing on it is one
card, and the whole card is one link, because GitHub strips <map> and <area>: a part of
an image cannot be a link, but a whole image can. The cards are drawn by
themes/page_art.py and served from the `cards` branch, one folder per version, and the
README names the version it shows. One text line at the foot keeps the name, the handle
and the contact links readable when images do not load.
"""
from . import page_art
from .render import NAME, HANDLE

USER = "itxcrusher"
EMAIL = "muhammadhassaanjaved99@gmail.com"
RAW = "https://raw.githubusercontent.com/itxcrusher/itxcrusher/"
OUTPUT_BRANCH = RAW + "output/"
CARDS_BRANCH = RAW + "cards/"

AGENCY = "https://infraforge.agency"
SITE = "https://muhammadhassaanjaved.com"
GH = "https://github.com/%s/" % USER

STATEMENT = "If infrastructure feels exciting, something is probably wrong."

# The page, top to bottom, after the header and the statement strip: ("section",
# label), ("card", key, kicker, title, body, link), ("tools",) and ("snake",).
# Every card in a look is drawn as tall as the tallest one, so a body is one short
# sentence. A card with no public page to point at has link None.
LAYOUT = [
    ("section", "What I work on"),
    ("card", "infraforge", "Cloud and DevOps agency", "InfraForge",
     "Clients bring infrastructure that is fragile, expensive or failing an audit. I make it "
     "reliable and cheaper to run.", AGENCY),
    ("card", "blog", "Writing", "InfraForge blog",
     "Posts on cloud failures and how to fix them.", "https://blog.infraforge.agency"),
    ("card", "ripple-proof", "AI agent", "ripple-proof",
     "PostgreSQL column renames in dbt projects, from DataHub lineage to pull requests a "
     "person reviews.", GH + "ripple-proof"),
    ("card", "datahub", "Open-source contribution", "DataHub MCP server",
     "My change to its lineage tools was merged in October 2026.",
     "https://github.com/acryldata/mcp-server-datahub/pull/190"),
    ("card", "codwatchdog", "Product", "CodWatchdog",
     "Confirms cash-on-delivery orders on WhatsApp for Shopify stores, before they ship.",
     "https://apps.shopify.com/codwatchdog"),
    ("card", "reviewurlqr", "Product", "reviewurlqr",
     "Free tools for getting more Google reviews.", "https://reviewurlqr.com"),
    ("card", "taggant", "Open source, early preview", "taggant",
     "Connects printed products and artwork to experiences that run in the browser.",
     GH + "taggant"),
    ("card", "gitcasebook", "Open source", "GitCasebook",
     "Compares copies of an inherited repository and reports how their histories relate.",
     GH + "git-casebook"),
    ("card", "action", "GitHub Action, by InfraForge", "workflow-and-manifest-check",
     "Checks GitHub workflows and Kubernetes manifests on every pull request.",
     "https://github.com/marketplace/actions/infraforge-workflow-and-manifest-check"),
    ("card", "security", "Security", "Bug bounty",
     "I hunt security bugs on HackerOne, Bugcrowd and Intigriti.", None),
    ("section", "Recognition"),
    ("card", "award", "Hackathon", "Honourable Mention",
     "Build with DataHub: The Agent Hackathon, September 2026, for ripple-proof.",
     "https://datahub.devpost.com/project-gallery"),
    ("section", "Tools"),
    ("tools",),
    ("snake",),
    ("card", "contact", "Get in touch", "Email me",
     "Need help with your cloud setup, or want to talk about something I've built?",
     "mailto:" + EMAIL),
]

# Each tool here has a public repository in this account or is in the professional
# record. The band is drawn, so the list is also the band's alt text.
STACK = [
    ("Cloud", ["AWS", "Google Cloud", "Azure", "DigitalOcean"]),
    ("Infrastructure", ["Terraform", "CloudFormation", "Docker", "Kubernetes", "Helm", "ArgoCD"]),
    ("CI/CD", ["GitHub Actions", "GitLab CI", "Jenkins"]),
    ("Observability", ["Prometheus", "Grafana", "ELK"]),
    ("AI", ["agents", "MCP", "LLM workflows", "computer vision"]),
    ("Languages", ["Python", "Go", "TypeScript", "Bash", "HCL"]),
]

FOOTER = ("%s (%s), engineer and founder of [InfraForge](%s) &middot; [%s](mailto:%s) "
          "&middot; [muhammadhassaanjaved.com](%s)" % (NAME, HANDLE, AGENCY, EMAIL, EMAIL, SITE))

TOOLS_ALT = "Tools. " + " ".join("%s: %s." % (k, ", ".join(v)) for k, v in STACK)
SNAKE_ALT = ("Contribution snake: an animation that eats this account's GitHub contribution "
             "squares, redrawn daily in today's colours.")


def card_alt(item):
    """What a screen reader hears for a card, and what the card says."""
    _kind, _key, kicker, title, body, _url = item
    return "%s: %s. %s" % (kicker, title, body)


# --------------------------------------------------------------------------- helpers

def _attr(s):
    return s.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")


def picture(theme_dir, stem, alt, width="100%"):
    alt = _attr(alt)
    return "\n".join([
        "<picture>",
        '  <source media="(prefers-color-scheme: dark)" srcset="./%s/%s-dark.svg">' % (theme_dir, stem),
        '  <source media="(prefers-color-scheme: light)" srcset="./%s/%s-light.svg">' % (theme_dir, stem),
        '  <img src="./%s/%s-light.svg" width="%s" alt="%s" />' % (theme_dir, stem, width, alt),
        "</picture>",
    ])


def snake_picture():
    return "\n".join([
        "<picture>",
        '  <source media="(prefers-color-scheme: dark)" srcset="%ssnake-dark.svg">' % OUTPUT_BRANCH,
        '  <source media="(prefers-color-scheme: light)" srcset="%ssnake-light.svg">' % OUTPUT_BRANCH,
        '  <img src="%ssnake-light.svg" width="100%%" alt="%s" />' % (OUTPUT_BRANCH, _attr(SNAKE_ALT)),
        "</picture>",
    ])


# -------------------------------------------------------------------------- README

def art_content():
    """What the drawn tools band needs, as plain strings."""
    return {"stack": STACK, "tools_alt": TOOLS_ALT}


def render_readme(theme, today, mode, n_themes):
    t = theme
    slug = t["slug"]
    art = "assets/art/" + slug
    pages = "%s/%s" % (page_art.PAGES_DIR, slug)
    cards = "%s%s/" % (CARDS_BRANCH, page_art.cards_version())
    out = []
    out.append("<!-- theme: %s | mode: %s | date: %s -->" % (slug, mode, today))
    out.append(picture(art, "hero", "%s, GitHub handle %s. %s look." % (NAME, HANDLE, t["name"])))
    out.append("")
    out.append(page_art.picture(slug, "statement", _attr(STATEMENT), base=cards))
    out.append("")
    for item in LAYOUT:
        if item[0] == "section":
            out.append("### " + page_art.picture(slug, page_art.section_stem(item[1]),
                                                 _attr(item[1]), base=cards))
        elif item[0] == "card":
            pic = page_art.picture(slug, "c-" + item[1], _attr(card_alt(item)), base=cards)
            out.append('<a href="%s">%s</a>' % (item[5], pic) if item[5] else pic)
        elif item[0] == "tools":
            out.append(page_art.picture(pages, "tools", _attr(TOOLS_ALT)))
        elif item[0] == "snake":
            out.append(snake_picture())
        out.append("")
    out.append(picture(art, "signoff", "Closing line at the end of the page: %s" % t["signoff"]))
    out.append("")
    out.append("<sub>%s. Today's look: <b>%s</b>, one of %d. "
               "<a href=\"assets/pages/README.md\">See them all</a>.</sub>"
               % (FOOTER, t["name"], n_themes))
    out.append("")
    md = "\n".join(out)
    assert all(ord(ch) < 128 for ch in md), "R5: README output is not plain ASCII"
    return md
