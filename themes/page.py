"""The page: hand-authored content plus the README renderer.

Every word on the page lives here. Sections that carry links are markdown, because a
link cannot live inside an image: GitHub strips <map> and <area>, so only a whole image
can be a link. The look of the day draws the header, the tools band, the contribution
snake and the sign-off around them.
"""
import json
import re

from . import page_art
from .render import NAME, HANDLE

USER = "itxcrusher"
EMAIL = "muhammadhassaanjaved99@gmail.com"
OUTPUT_BRANCH = "https://raw.githubusercontent.com/itxcrusher/itxcrusher/output/"
THEME_STAMP_RE = re.compile(r"<!-- theme: ([a-z0-9-]+) \| mode: ([a-z:0-9-]+) \| date: (\d{4}-\d{2}-\d{2}) -->")

AGENCY = "https://infraforge.agency"
SITE = "https://muhammadhassaanjaved.com"
LINKEDIN = "https://linkedin.com/in/itxcrusher"
GH = "https://github.com/%s/" % USER

INTRO = [
    "I run [InfraForge](%s), a cloud and DevOps agency. Clients bring infrastructure that is "
    "fragile, expensive or failing an audit, and I make it reliable and cheaper to run." % AGENCY,
    "If infrastructure feels exciting, something is probably wrong.",
]
INTRO_LINKS = [("Email", "mailto:" + EMAIL), ("LinkedIn", LINKEDIN), ("Website", SITE)]

AREAS = [
    ("Cloud and DevOps, for clients",
     "Terraform on AWS, Google Cloud and Azure, Kubernetes, CI/CD and cloud migrations. The "
     "[InfraForge blog](https://blog.infraforge.agency) has posts on cloud failures and how "
     "to fix them."),
    ("AI agents",
     "[ripple-proof](%sripple-proof) handles PostgreSQL column renames in dbt projects. It "
     "finds the affected models from DataHub lineage, prepares checked fixes and stops at pull "
     "requests for a person to review. DataHub, the open-source metadata platform, merged "
     "[my change to its MCP server's lineage tools]"
     "(https://github.com/acryldata/mcp-server-datahub/pull/190) in October 2026." % GH),
    ("Products",
     "[CodWatchdog](https://apps.shopify.com/codwatchdog) confirms cash-on-delivery orders on "
     "WhatsApp for Shopify stores, before they ship. [reviewurlqr](https://reviewurlqr.com) is "
     "a set of free tools for getting more Google reviews."),
    ("Open source",
     "[taggant](%staggant) connects printed products and artwork to experiences that run in "
     "the browser (an early preview). [GitCasebook](%sgit-casebook) compares copies of an "
     "inherited repository and reports how their histories relate. InfraForge's "
     "[workflow-and-manifest-check]"
     "(https://github.com/marketplace/actions/infraforge-workflow-and-manifest-check) Action "
     "checks GitHub workflows and Kubernetes manifests on every pull request." % (GH, GH)),
    ("Security",
     "I hunt security bugs on HackerOne, Bugcrowd and Intigriti."),
]

RECOGNITION = [
    "Honourable Mention, [Build with DataHub: The Agent Hackathon]"
    "(https://datahub.devpost.com/project-gallery), September 2026, for ripple-proof",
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

CONTACT = ("Want help with your cloud setup, or to talk about something I've built? Email me at "
           "[%s](mailto:%s) or visit [infraforge.agency](%s)." % (EMAIL, EMAIL, AGENCY))

TOOLS_ALT = "Tools. " + " ".join("%s: %s." % (k, ", ".join(v)) for k, v in STACK)
SNAKE_ALT = ("Contribution snake: an animation that eats this account's GitHub contribution "
             "squares, redrawn daily in today's colours.")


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


def badge_picture(slug, variant_file, label):
    """One themed badge. height=28 and nothing else: GitHub turns that into
    height:auto + max-height:28px, and because every badge is narrower than the
    narrowest measured README column (238px) the max-width cap never binds either.
    So it renders at its authored size on every viewport, which is the only way real
    words on this page get to carry the theme's colours instead of GitHub's grey."""
    d = "./assets/badges/" + slug
    return (
        "<picture>"
        '<source media="(prefers-color-scheme: dark)" srcset="%s/dark/%s.svg">'
        '<source media="(prefers-color-scheme: light)" srcset="%s/light/%s.svg">'
        '<img src="%s/light/%s.svg" height="28" alt="%s" />'
        "</picture>"
    ) % (d, variant_file, d, variant_file, d, variant_file, _attr(label))


def badge_rows(slug):
    """The stack as themed pills, one line per category, replacing the code fence.
    The fence was the largest block on the page that GitHub painted in its own grey."""
    from themes.badge import slug as bslug
    out = []
    for label, values in STACK:
        row = [badge_picture(slug, bslug(label), label)]
        row += [badge_picture(slug, bslug(v), v) for v in values]
        out.append("<p>" + "\n".join(row) + "</p>")
    out.append("<details><summary><sub>the same stack as plain text</sub></summary>")
    out.append("")
    for label, values in STACK:
        out.append("- **%s** - %s" % (label, ", ".join(values)))
    out.append("")
    out.append("</details>")
    return "\n".join(out)


def snake_picture():
    return "\n".join([
        "<picture>",
        '  <source media="(prefers-color-scheme: dark)" srcset="%ssnake-dark.svg">' % OUTPUT_BRANCH,
        '  <source media="(prefers-color-scheme: light)" srcset="%ssnake-light.svg">' % OUTPUT_BRANCH,
        '  <img src="%ssnake-light.svg" width="100%%" alt="%s" />' % (OUTPUT_BRANCH, _attr(SNAKE_ALT)),
        "</picture>",
    ])


def chip(text, style):
    if not text:
        return ""
    if style == "kbd":
        return "<kbd>%s</kbd>" % text
    if style == "code":
        return "`%s`" % text
    return text


def format_stack(lang):
    """The stack block in the theme's fence language, so GitHub colours it natively."""
    rows = STACK
    if lang == "yaml":
        return "\n".join("%s: [%s]" % (k, ", ".join(v)) for k, v in rows)
    if lang in ("hcl", "toml"):
        w = max(len(k) for k, _ in rows)
        return "\n".join('%s = [%s]' % (k.ljust(w), ", ".join('"%s"' % x for x in v)) for k, v in rows)
    if lang == "json":
        return json.dumps(dict(rows), indent=2)
    if lang == "ini":
        return "\n\n".join("[%s]\n%s" % (k, "\n".join("%s = on" % x for x in v)) for k, v in rows)
    if lang == "bash":
        return "\n".join("%s=(%s)" % (k, " ".join('"%s"' % x for x in v)) for k, v in rows)
    if lang == "python":
        body = "\n".join('    "%s": [%s],' % (k, ", ".join('"%s"' % x for x in v)) for k, v in rows)
        return "stack = {\n%s\n}" % body
    if lang == "diff":
        w = max(len(k) for k, _ in rows)
        return "\n".join("+ %s  %s" % (k.ljust(w), " | ".join(v)) for k, v in rows)
    if lang == "makefile":
        return "\n\n".join("%s:\n\t%s" % (k, " ".join(x.replace(" ", "-") for x in v)) for k, v in rows)
    if lang == "css":
        return "\n\n".join(".%s {\n  stack: %s;\n}" % (k, ", ".join(v)) for k, v in rows)
    w = max(len(k) for k, _ in rows)
    return "\n".join("%s  %s" % (k.ljust(w), " | ".join(v)) for k, v in rows)


# -------------------------------------------------------------------------- README

def art_content():
    """What the drawn tools band needs, as plain strings."""
    return {"name": NAME, "handle": HANDLE, "stack": STACK, "tools_alt": TOOLS_ALT}


def render_readme(theme, today, mode, n_themes):
    t = theme
    art = "assets/art/" + t["slug"]
    pages = "%s/%s" % (page_art.PAGES_DIR, t["slug"])
    out = []
    out.append("<!-- theme: %s | mode: %s | date: %s -->" % (t["slug"], mode, today))
    out.append(picture(art, "hero", "%s, GitHub handle %s. %s look."
                       % (NAME, HANDLE, t["name"])))
    out.append("")
    for para in INTRO:
        out.append(para)
        out.append("")
    out.append(" &middot; ".join("[%s](%s)" % (label, url) for label, url in INTRO_LINKS))
    out.append("")
    out.append("## What I work on")
    out.append("")
    for title, body in AREAS:
        out.append("### " + title)
        out.append("")
        out.append(body)
        out.append("")
    out.append("## Recognition")
    out.append("")
    for item in RECOGNITION:
        out.append("- " + item)
    out.append("")
    out.append(page_art.picture(pages, "tools", _attr(TOOLS_ALT)))
    out.append("")
    out.append(snake_picture())
    out.append("")
    out.append(picture(art, "signoff", "Closing line at the end of the page: %s" % t["signoff"]))
    out.append("")
    out.append("## Get in touch")
    out.append("")
    out.append(CONTACT)
    out.append("")
    out.append("<sub>%s (%s). Today's look: <b>%s</b>, one of %d. "
               "<a href=\"assets/pages/README.md\">See them all</a>.</sub>"
               % (NAME, HANDLE, t["name"], n_themes))
    out.append("")
    md = "\n".join(out)
    assert all(ord(ch) < 128 for ch in md), "R5: README output is not plain ASCII"
    return md


def parse_stamp(readme_text):
    m = THEME_STAMP_RE.search(readme_text)
    return m.groups() if m else None
