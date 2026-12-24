"""The viewport bands: one image per band, because no single one survives them all.

The README column ranges from 238px to 846px, a 3.5x swing. A line of prose drawn once
and scaled to fit would be 10px on a phone or 60px on a monitor. So each band gets its
own canvas width, its own type size and its own line breaks. GitHub's sanitizer keeps
compound media queries inside <picture>, which is what makes that possible.
"""

# (key, media query, canvas width, type size). Order matters: the first matching <source>
# wins, so these run narrowest-first and the last one is the default.
#
# The widths come from measuring the live profile, not from guessing. Below 768 the README
# column is the viewport minus 82. At 768 the profile switches to a side-by-side layout and
# the column DROPS to 398px, narrower than it was at 680, which is why the md band cannot
# simply continue the desktop scale.
BANDS = [
    ("xs", "(max-width: 479px)", 280, 16),
    ("sm", "(max-width: 767px)", 460, 16),
    ("md", "(max-width: 1199px)", 600, 21),
    ("lg", None, 900, 19),
]
BAND_BY_KEY = {b[0]: b for b in BANDS}
