"""The layout engine for the page's drawn pieces: bands, sections, cards, pills.

Why this shape. GitHub's sanitizer strips `style` and `class`, so an SVG is the only
surface on a README that can hold a colour. Probed against GitHub's own markdown
endpoint: inline `<svg>`, `<object>`, `<embed>`, `<td bgcolor>`, `<font color>` and
`<map>`/`<area>` are all removed. `usemap` survives on the img but its map does not, so
clickable REGIONS inside one image are impossible. A whole image can be a link; a part
of one cannot.

That decides the architecture: each thing on the page is its own drawn card, and the
whole card is its link (themes/page_art.py). One text line at the foot of the page keeps
the name, the handle and the ways to reach him readable when images fail. R3 checks it.

Sizing follows what textpanel established: one image per viewport band. The README
column was measured on the live profile from 846px down to 238px, a 3.5x range that no
single canvas survives, so each band carries its own canvas width, type scale and line
breaks.

Drawing happens in two passes. Canvas needs its height up front and a card's background
has to sit behind text that was measured before the card's height was known, so blocks
queue closures into `bg` and `fg` lists rather than drawing immediately. When the flow
is finished the height is known, the Canvas is made, and the two lists run in order.
"""
import re

from themes import motifs as M
from themes.svg import Canvas, contrast, end_of, f, mix, so, width
from themes.textpanel import BAND_BY_KEY

# Type scale as multiples of the band's base size. Deliberately a short fixed set: the
# rendering contract verifies that every font-size in a generated page belongs to it,
# which is what stops a stray hand-tuned size from shipping at 6px on a phone.
SCALE = {"micro": 0.85, "body": 1.0, "lead": 1.2, "sub": 1.45, "head": 1.75, "hero": 2.3}

PAD = {"xs": 18, "sm": 26, "md": 32, "lg": 44}


# Where a reader expects a long identifier to break, strongest first. A slash or an at
# sign separates whole parts (owner from repository, mailbox from domain), so a break
# goes before one of those whenever that is enough. Only a part still too wide breaks
# after a hyphen (inside a repository name) or before a dot with more after it (inside
# a domain), never before a closing full stop, which would strand it on its own line,
# and never inside the "//" of a URL scheme.
_STRONG = re.compile(r"(?<!/)(?=/[^/])|(?=@.)")
_WEAK = re.compile(r"(?<=-)(?=.)|(?=\.\w)")


def _pack(pieces, kind, weight, size, maxw):
    """Greedily join consecutive pieces into lines no wider than maxw. A single piece
    wider than maxw comes back as its own line, for the caller to break further."""
    out, cur = [], ""
    for piece in pieces:
        if cur and width(cur + piece, kind, weight, size) > maxw:
            out.append(cur)
            cur = piece
        else:
            cur += piece
    if cur:
        out.append(cur)
    return out


def _balanced(pieces, kind, weight, size, maxw):
    """_pack, made as even as the same number of lines allows: packed at the narrowest
    width that needs no more lines than a greedy fill at maxw, so a break never leaves
    a stub ("azure-devops-" / "demo" becomes "azure-" / "devops-demo")."""
    out = _pack(pieces, kind, weight, size, maxw)
    widest = max((width(p, kind, weight, size) for p in pieces if p), default=0)
    if len(out) < 2 or widest > maxw:
        return out
    lo, hi = widest, maxw
    while hi - lo > 0.5:
        mid = (lo + hi) / 2.0
        if len(_pack(pieces, kind, weight, size, mid)) <= len(out):
            hi = mid
        else:
            lo = mid
    return _pack(pieces, kind, weight, size, hi)


def break_word(word, kind, weight, size, maxw):
    """Split one word that is wider than the line into lines that fit.

    A phone column is 244 units, and a repository name, an email address or an owner/repo
    path can be wider than that on its own at the page's smallest size. Shrinking it below
    the scale is what the size floor exists to prevent, so it breaks where a reader
    expects instead: at a slash or before an at sign first, then after a hyphen or before
    a dot, and only a piece with no such place left falls back to characters."""
    def fits(s):
        return width(s, kind, weight, size) <= maxw
    lines = []
    for part in _balanced(_STRONG.split(word), kind, weight, size, maxw):
        if fits(part):
            lines.append(part)
            continue
        for piece in _balanced(_WEAK.split(part), kind, weight, size, maxw):
            if fits(piece):
                lines.append(piece)
                continue
            # No place a reader expects is left, so characters: as many lines as a
            # greedy fill needs, but of even length, so the last is not a stub ("kit").
            greedy = _pack(list(piece), kind, weight, size, maxw)
            n = len(greedy)
            k, r = divmod(len(piece), n)
            even, i = [], 0
            for j in range(n):
                step = k + (1 if j < r else 0)
                even.append(piece[i:i + step])
                i += step
            lines.extend(even if all(fits(e) for e in even) else greedy)
    return lines or [""]


def break_lines(body, kind, weight, size, maxw):
    """Greedy word wrap with the engine's own measurement. A word too wide for a line by
    itself is broken with break_word: its first piece finishes the current line when it
    fits there, the rest take lines of their own, and the words after it continue on its
    last piece."""
    def w(s):
        return width(s, kind, weight, size)
    lines, line = [], ""
    for wd in body.split():
        if w(wd) > maxw:
            parts = break_word(wd, kind, weight, size, maxw)
            if line and w(line + " " + parts[0]) <= maxw:
                parts[0] = line + " " + parts[0]
            elif line:
                lines.append(line)
            lines.extend(parts[:-1])
            line = parts[-1]
            continue
        trial = (line + " " + wd).strip()
        if line and w(trial) > maxw:
            lines.append(line)
            line = wd
        else:
            line = trial
    if line:
        lines.append(line)
    return lines


# Field motifs that read as atmosphere at low opacity anywhere on a tall canvas.
# Anything anchored to a horizon or an edge (mountains, dunes, waves, letterbox) is
# excluded on purpose: mid-page it stops being weather and starts being furniture.
AMBIENT_SAFE = {"stars", "speckle", "rain", "snow", "dust", "embers", "bubbles",
                "petals", "fireflies", "scanlines", "hexgrid", "halftone", "crystals"}
AMBIENT_FALLBACK = {"tech": ("hexgrid", {"op": 0.5}), "nature": ("speckle", {"n": 90}),
                    "elemental": ("dust", {"n": 40}), "gritty": ("speckle", {"n": 60})}


def ambient_spec(theme):
    """What falls, drifts or glows behind this theme's page body.

    Prefers whatever field motif the hero already uses, so the page continues the same
    weather rather than inventing a second kind; falls back per family."""
    for stage in ("mid", "back"):
        for item in theme["hero"].get(stage, []) or []:
            name = item if isinstance(item, str) else item[0]
            if name in AMBIENT_SAFE:
                kw = {} if isinstance(item, str) else dict(item[1])
                for k in ("region", "skip", "dark", "light"):
                    kw.pop(k, None)
                return name, kw
    return AMBIENT_FALLBACK[theme["family"]]


def family_geom(family, base):
    """How a family shapes a box: corner radius, rail width, and whether tech corner
    ticks are drawn."""
    if family == "gritty":
        return 0, max(4, base / 4.0), False
    if family == "nature":
        return base * 0.55, max(3, base / 7.0), False
    if family == "tech":
        return base * 0.1, max(3, base / 7.0), True
    return base * 0.24, max(3, base / 6.0), False


def sizes_for(base):
    return {k: max(1, int(round(base * v))) for k, v in SCALE.items()}


def allowed_sizes(base):
    return set(sizes_for(base).values())


class Flow:
    def __init__(self, theme, variant, band):
        from themes.catalog import BODY
        from themes.render import palette
        self.t = theme
        self.body = BODY.get(theme["slug"], {})
        # Through render.palette, not theme[variant] raw: it stamps the variant into the
        # dict (motifs test _dark(p) with it) and fills the muted/acc2 defaults.
        self.p = palette(theme, variant)
        self.variant = variant
        self.band = band
        self.key, _media, self.w, self.base = BAND_BY_KEY[band]
        self.s = sizes_for(self.base)
        self.pad = PAD[band]
        self.x = self.pad
        self.inner = self.w - self.pad * 2
        self.y = 0.0
        self.bg = []
        self.fg = []
        self.font = theme["header"].get("font", "sans")

    # -- primitives ---------------------------------------------------------------

    def space(self, n):
        self.y += n

    def _fit(self, s, weight, size, maxw, floor):
        """Step DOWN THROUGH THE SCALE, never between its rungs.

        The contract verifies that every font-size in a page belongs to the scale set,
        which is what stops a hand-tuned size from shipping at 6px on a phone. Shrinking
        by one unit at a time would break that, so a title that will not fit takes the
        next rung down instead."""
        rungs = sorted(set(self.s.values()), reverse=True)
        for r in rungs:
            if r > size or r < floor:
                continue
            if width(s, self.font, weight, r) <= maxw:
                return r
        return max(floor, min(rungs))

    def text(self, s, size, colour, weight=400, anchor="start", op=1.0, x=None):
        y = self.y + size
        xx = self.x if x is None else x
        self.fg.append(lambda c: c.text(xx, y, s, size, colour, self.font, weight, anchor, op=op))
        self.y = y + size * 0.32
        return y

    def lines(self, s, size, colour, weight=400):
        """A heading or a label that may not fit on one line. It breaks the way wrap()
        does but each line is drawn with text(), so a heading that fits produces exactly
        the single text() it always did, and one that does not keeps its size and
        continues on the next line instead of running off the canvas.

        A heading that needs more lines is balanced: set at the narrowest width that keeps
        the same number of lines, so it does not strand its last word alone on a phone.
        That is only done when every word fits on a line by itself, so it never breaks
        inside a word that the plain wrap kept whole."""
        out = break_lines(s, self.font, weight, size, self.inner)
        words = s.split()
        if len(out) > 1 and all(width(w, self.font, weight, size) <= self.inner for w in words):
            lo = max(width(w, self.font, weight, size) for w in words)
            hi = self.inner
            while hi - lo > 0.5:
                mid = (lo + hi) / 2.0
                if len(break_lines(s, self.font, weight, size, mid)) <= len(out):
                    hi = mid
                else:
                    lo = mid
            out = break_lines(s, self.font, weight, size, hi)
        for ln in out:
            self.text(ln, size, colour, weight)

    def wrap(self, body, size, colour, weight=400, lead=1.45):
        lines = break_lines(body, self.font, weight, size, self.inner)
        step = size * lead
        x0 = self.x  # bound NOW: closures run after the enclosing box restores the margin
        for ln in lines:
            y = self.y + size
            self.fg.append(lambda c, ln=ln, y=y: c.text(x0, y, ln, size, colour,
                                                        self.font, weight))
            self.y = y + (step - size)
        return len(lines)

    def box(self, top, bot, tint, rail=True):
        rx, rail_w, ticks = family_geom(self.t["family"], self.base)
        ground = mix(self.p["bg"], self.p["bg2"], tint)
        self.bg.append(lambda c: c.rect(self.x, top, self.inner, bot - top, ground, 1, rx))
        self.bg.append(lambda c: c.add(
            '<rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="none" %s/>'
            % (f(self.x + 0.75), f(top + 0.75), f(self.inner - 1.5), f(bot - top - 1.5),
               f(max(0, rx - 0.75)), so(self.p["acc"], 0.45, 1.4))))
        if rail:
            self.bg.append(lambda c: c.rect(self.x, top, rail_w, bot - top, self.p["acc"], 0.9))
        if ticks:
            t_len = self.base * 1.1
            t_w = max(2, self.base / 10.0)
            x2, y2 = self.x + self.inner, bot
            self.bg.append(lambda c: (
                c.line(x2 - t_len, top, x2, top, self.p["acc"], 0.9, t_w),
                c.line(x2, top, x2, top + t_len, self.p["acc"], 0.9, t_w),
                c.line(self.x, y2 - t_len, self.x, y2, self.p["acc"], 0.9, t_w),
                c.line(self.x, y2, self.x + t_len, y2, self.p["acc"], 0.9, t_w)))

    # -- blocks -------------------------------------------------------------------

    def _section_label(self, label):
        style = self.t["header"].get("style", "rule")
        if self.t["header"].get("case") == "upper":
            label = label.upper()
        prefix = "> " if style == "prompt" else ("[ " if style == "bracket" else "")
        suffix = " ]" if style == "bracket" else ""
        return prefix + label + suffix

    def section_size(self, label, frac=0.72):
        """The rung a heading would take, so several headings can share the smallest."""
        return self._fit(self._section_label(label), 700, self.s["head"], self.inner * frac,
                         self.s["lead"])

    def section(self, label, size=None, frac=0.72):
        """A section heading in the theme's own register.

        Prompt themes get a shell prompt and a blinking cursor, bracket themes get HUD
        brackets, hazard themes get a striped rule, plate themes set the label on a filled
        block, and glow themes glow in dark mode only."""
        style = self.t["header"].get("style", "rule")
        shown = self._section_label(label)
        ls = self.base * 0.09 if self.t["header"].get("case") == "upper" else 0
        self.space(self.base * 1.6)
        size = size or self._fit(shown, 700, self.s["head"], self.inner * frac, self.s["lead"])
        base_y = self.y
        y = base_y + size
        tw = width(shown, self.font, 700, size) + ls * max(0, len(shown) - 1)
        ry = base_y + size * 0.66

        use_glow = style == "glow" and self.variant == "dark"
        def draw_label(c):
            extra = 'letter-spacing="%s"' % f(ls) if ls else ""
            if use_glow:
                extra = (extra + " " if extra else "") + 'filter="%s"' % c.glow(
                    self.base / 5.0, self.p["acc"], 0.8)
            c.text(self.x, y, shown, size, self.p["acc"], self.font, 700, extra=extra)
        self.fg.append(draw_label)
        self.y = y + size * 0.32

        if style == "plate" or style == "band" or style == "ribbon":
            ground = mix(self.p["bg"], self.p["bg2"], 0.85)
            self.bg.append(lambda c: c.rect(self.x - self.base * 0.4, base_y - self.base * 0.25,
                                            tw + self.base * 1.1, size * 1.55, ground, 1,
                                            0 if self.t["family"] == "gritty" else self.base * 0.14))

        orn = self.t["header"].get("ornament")
        gx = self.x + tw + self.base * 0.7
        end = self.x + self.inner - (self.base * 1.1 if orn else 0)
        if end - gx < self.base * 1.5:
            # A heading that fills its line leaves no room for the rule after it, and a
            # rule drawn from gx to an end left of it would run back over the label.
            pass
        elif style == "hazard":
            hb = max(4, self.base / 3.0)
            self.bg.append(lambda c: M.hazard(c, self.p, (gx, 0, end - gx, 0),
                                              ry - hb / 2, hb, stripe=self.base * 0.55))
        elif style == "trace":
            mid = gx + (end - gx) * 0.6
            self.bg.append(lambda c: (
                c.line(gx, ry, mid, ry, self.p["acc"], 0.6, max(1.5, self.base / 13.0)),
                c.add('<circle cx="%s" cy="%s" r="%s" fill="%s">'
                      '<animate attributeName="opacity" values=".4;1;.4" dur="3s" '
                      'repeatCount="indefinite"/></circle>'
                      % (f(mid), f(ry), f(max(3, self.base / 5.5)), self.p["acc"])),
                c.line(mid, ry, end, ry, self.p["acc"], 0.35, max(1.5, self.base / 13.0))))
        elif style == "chain":
            step = self.base * 1.05
            def links(c, gx=gx, end=end, ry=ry):
                x = gx
                while x + step * 0.7 <= end:
                    c.add('<rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="none" %s/>'
                          % (f(x), f(ry - self.base * 0.16), f(step * 0.62),
                             f(self.base * 0.32), f(self.base * 0.1),
                             so(self.p["acc"], 0.55, max(1.2, self.base / 16.0))))
                    x += step
            self.bg.append(links)
        else:
            self.bg.append(lambda c: c.line(gx, ry, end, ry,
                                            self.p["acc"], 0.5, max(1.5, self.base / 13.0)))
        if style == "prompt":
            cx = self.x + end_of(shown, self.font, 700, size, ls) + self.base * 0.35
            self.bg.append(lambda c: M.cursor(c, self.p, cx, base_y + size * 0.12,
                                              max(4, size * 0.14), size * 0.9, self.p["acc"]))
        if orn:
            from themes.render import _ornament
            ox = self.x + self.inner - self.base * 0.5
            k = self.base / 44.0
            self.bg.append(lambda c: (
                c.add('<g transform="translate(%s,%s) scale(%s)">' % (f(ox), f(ry), f(k))),
                _ornament(c, self.p, orn, 0, 0, self.p["acc"]),
                c.add("</g>")))
        self.space(self.base * 0.5)

    def pill(self, label, x, y, filled):
        s = self.s["micro"]
        padx = self.base * 0.48
        w = width(label, self.font, 700 if filled else 500, s) + padx * 2
        h = s * 2.0
        fam = self.t["family"]
        rx = h / 2.0 if fam == "nature" else (0 if fam == "gritty" else self.base * 0.13)
        if filled:
            ink = self.p["bg"] if contrast(self.p["bg"], self.p["acc"]) >= 4.5 else self.p["ink"]
            self.bg.append(lambda c: c.rect(x, y, w, h, self.p["acc"], 1, rx))
            self.fg.append(lambda c: c.text(x + padx, y + h / 2.0 + s * 0.36, label, s,
                                            ink, self.font, 700))
        else:
            g = mix(self.p["bg"], self.p["bg2"], 0.8)
            self.bg.append(lambda c: c.rect(x, y, w, h, g, 1, rx))
            self.bg.append(lambda c: c.add(
                '<rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="none" %s/>'
                % (f(x + 0.75), f(y + 0.75), f(w - 1.5), f(h - 1.5), f(max(0, rx - 0.75)),
                   so(self.p["acc"], 0.5, 1.2))))
            self.fg.append(lambda c: c.text(x + padx, y + h / 2.0 + s * 0.36, label, s,
                                            self.p["ink"], self.font, 500))
        return w, h

    def pill_rows(self, groups):
        s = self.s["micro"]
        h = s * 2.0
        gap = self.base * 0.3
        for label, values in groups:
            x = self.x
            w, _ = self.pill(label, x, self.y, True)
            x += w + gap
            for v in values:
                vw = width(v, self.font, 500, s) + self.base * 0.48 * 2
                if x + vw > self.x + self.inner:
                    # A wrapped line is indented, so it reads as the same group and not
                    # as a new one starting at the margin where the labels sit.
                    self.y += h + gap
                    x = self.x + self.base * 1.2
                w2, _ = self.pill(v, x, self.y, False)
                x += w2 + gap
            self.y += h + gap * 1.4

    def _inset(self):
        """How far content sits from a box wall: the padding plus the rail's width, so
        the first character never touches the accent bar."""
        _rx, rail_w, _t = family_geom(self.t["family"], self.base)
        return self.base * 0.85 + rail_w

    def render(self, title, desc=None, ambient=True):
        """ambient=False leaves out the look's weather: a small card stays a few KB
        instead of twenty, which is what lets a page of a dozen cards fit the budget."""
        h = int(round(self.y + self.pad))
        c = Canvas(h, title, seed="%s:%s:%s:page" % (self.t["slug"], self.variant, self.key),
                   w=self.w, min_font=min(self.s.values()), desc=desc)
        # A flat ground, so nothing shows where one image ends and the next begins.
        c.add('<rect x="0" y="0" width="%s" height="%s" fill="%s"/>' % (f(self.w), f(h), self.p["bg"]))
        if ambient:
            self._weather(c, h)
        for op_ in self.bg:
            op_(c)
        for op_ in self.fg:
            op_(c)
        return c.render()

    def _weather(self, c, h):
        """The look's own rain, stars or embers, faint enough that the words stay the
        loudest thing on the piece."""
        if "ambient" in self.body:
            name, kw = self.body["ambient"][0], dict(self.body["ambient"][1])
        else:
            name, kw = ambient_spec(self.t)
        op = self.body.get("ambient_op", 0.14 if self.variant == "dark" else 0.09)
        c.add('<g opacity="%s">' % f(op))
        try:
            getattr(M, name)(c, self.p, (0, 0, self.w, h), **kw)
        except TypeError:
            getattr(M, name)(c, self.p, (0, 0, self.w, h))
        c.add("</g>")
