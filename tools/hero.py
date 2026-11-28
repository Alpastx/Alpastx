#!/usr/bin/env python3
"""README banner: a dithered dot-matrix orb bursting into spikes, a HUD around it,
and the intro text on the left. Drawn twice, for GitHub's light and dark themes.

    uv run --with fonttools tools/hero.py
"""
import base64, html, io, math, os, random
from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS = os.path.join(ROOT, "tools", "fonts")
OUT = os.path.join(ROOT, "assets")

W, H = 1200, 520
CX, CY = 948, 262          # orb centre
R = 86                     # orb radius
T = 12.0                   # one loop, shared by every timed animation

THEMES = {
    "dark": dict(card="#020203", line="#121419", fg="#eceaf2", grey="#76767f", dim="#3d3f47",
                 acc="#5e5cf0", bad="#d93c3c", star="#a9a6f0", glow=.13,
                 dots=["#e6e4ff", "#b1aef5", "#7d7ae6", "#4f4cc4", "#2e2c85"]),
    "light": dict(card="#ffffff", line="#e8e8e4", fg="#0b0b0a", grey="#8a8a85", dim="#b4b4ae",
                  acc="#3b37ff", bad="#dc2626", star="#5b58ff", glow=.09,
                  dots=["#0c0a45", "#1d19a8", "#3b37ff", "#7a77ff", "#b8b6ff"]),
}

FACES = {"geist": ("Geist-Regular.ttf", 400), "geist5": ("Geist-Medium.ttf", 500),
         "mono": ("GeistMono-Regular.ttf", 400)}
_metrics = {}


def esc(s):
    return html.escape(s, quote=True)


def width(text, face, size, track=0.0):
    if face not in _metrics:
        f = TTFont(os.path.join(FONTS, FACES[face][0]))
        _metrics[face] = (f.getBestCmap(), f["hmtx"].metrics, f["head"].unitsPerEm)
    cmap, hmtx, upm = _metrics[face]
    w = sum(hmtx.get(cmap.get(ord(c), ".notdef"), (500, 0))[0] for c in text)
    return w / upm * size + track * size * max(len(text) - 1, 0)


def kt(pairs):
    ks = ";".join(f"{min(max(tm / T, 0), 1):.4f}" for tm, _ in pairs)
    vs = ";".join(str(v) for _, v in pairs)
    return ks, vs


def anim(attr, pairs, kind=None, discrete=False):
    ks, vs = kt(pairs)
    cm = ' calcMode="discrete"' if discrete else ""
    if kind:
        return (f'<animateTransform attributeName="transform" type="{kind}" values="{vs}" keyTimes="{ks}"{cm} '
                f'dur="{T}s" repeatCount="indefinite" additive="sum"/>')
    return f'<animate attributeName="{attr}" values="{vs}" keyTimes="{ks}"{cm} dur="{T}s" repeatCount="indefinite"/>'


class Art:
    def __init__(self, theme):
        self.name, self.t = theme, THEMES[theme]
        self.parts, self.defs, self.used = [], [], {}

    def use(self, face, s):
        self.used.setdefault(face, set()).update(s)

    def add(self, s):
        self.parts.append(s)

    def text(self, x, y, s, face="geist", size=16, fill="fg", track=0.0, anchor="start", extra=""):
        self.use(face, s)
        fam = "mono" if face == "mono" else "geist"
        wt = ' font-weight="500"' if face == "geist5" else ""
        ls = f' letter-spacing="{track * size:.2f}"' if track else ""
        return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{fam}" font-size="{size}"{wt}{ls} '
                f'text-anchor="{anchor}" fill="{self.t.get(fill, fill)}"{extra}>{esc(s)}</text>')

    def faces_css(self):
        css = []
        for face, chars in self.used.items():
            fname, wt = FACES[face]
            fam = "geist" if face.startswith("geist") else face
            f = TTFont(os.path.join(FONTS, fname))
            o = subset.Options()
            o.flavor, o.layout_features, o.name_IDs, o.notdef_outline = "woff", ["*"], [], True
            sub = subset.Subsetter(o)
            sub.populate(text="".join(chars) + " ")
            sub.subset(f)
            f.flavor = "woff"
            b = io.BytesIO()
            f.save(b)
            css.append(f"@font-face{{font-family:{fam};font-weight:{wt};"
                       f"src:url(data:font/woff;base64,{base64.b64encode(b.getvalue()).decode()}) format('woff')}}")
        return "".join(css)

    def save(self, title):
        t = self.t
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">'
               f'<title>{esc(title)}</title><style>{self.faces_css()}'
               f'text{{white-space:pre;font-variant-ligatures:none}}</style><defs>{"".join(self.defs)}</defs>'
               f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" fill="{t["card"]}" stroke="{t["line"]}"/>'
               f'{"".join(self.parts)}</svg>')
        path = os.path.join(OUT, f"hero-{self.name}.svg")
        with open(path, "w") as fh:
            fh.write(svg)
        return path


def rise(inner, at, dy=12):
    """Fade and lift into place once; the end state is the resting frame."""
    d = at + .9
    k = f"0;{at / d:.3f};1"
    spl = "0 0 1 1;.2 .7 .2 1"
    return (f'<g><animate attributeName="opacity" values="0;0;1" keyTimes="{k}" dur="{d:.2f}s" fill="freeze" '
            f'calcMode="spline" keySplines="{spl}"/>'
            f'<animateTransform attributeName="transform" type="translate" values="0 {dy};0 {dy};0 0" keyTimes="{k}" '
            f'dur="{d:.2f}s" fill="freeze" calcMode="spline" keySplines="{spl}"/>{inner}</g>')


# ---------------------------------------------------------------------------
# the orb: an intensity field, ordered-dithered onto a dot grid

def _hash(ix, iy, seed):
    n = (ix * 374761393 + iy * 668265263 + seed * 2147483647) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return (n ^ (n >> 16)) / 0xFFFFFFFF


def noise(x, y, scale, seed=1):
    x, y = x / scale, y / scale
    ix, iy = math.floor(x), math.floor(y)
    fx, fy = x - ix, y - iy
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b = _hash(ix, iy, seed), _hash(ix + 1, iy, seed)
    c, d = _hash(ix, iy + 1, seed), _hash(ix + 1, iy + 1, seed)
    return a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy


# (angle in degrees, y down; length px; base half-width px)
SPIKES = [(-62, 250, 20), (-96, 215, 13), (-28, 225, 17), (8, 250, 24), (34, 190, 13),
          (72, 235, 18), (112, 165, 11), (150, 150, 14), (196, 120, 13), (232, 160, 11),
          (-128, 175, 15), (-160, 120, 10)]


def intensity(x, y):
    """The soft halo around the globe, drawn in small square dots."""
    r = math.hypot(x - CX, y - CY)
    if r < R + 3:
        return 0.0
    v = .32 * math.exp(-(r - R) / 18) + .1 * math.exp(-(r - R) / 75)
    return v * (.65 + .7 * noise(x, y, 9, 3))


def spike(x, y):
    dx, dy = x - CX, y - CY
    r = math.hypot(dx, dy)
    if r < R + 3:
        return 0.0
    th = math.atan2(dy, dx)
    v = 0.0
    for ang, ln, wd in SPIKES:
        if r > ln:
            continue
        d = th - math.radians(ang)
        if math.cos(d) <= 0:
            continue
        f = 1 - r / ln
        perp = r * abs(math.sin(d))
        wpx = wd * f ** .8 + 2.5
        v += 1.05 * f ** .55 * math.exp(-(perp / wpx) ** 2)
    return v * (.75 + .5 * noise(x, y, 9, 3))


BAYER = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]


def _hash3(ix, iy, iz):
    n = (ix * 374761393 + iy * 668265263 + iz * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return (n ^ (n >> 16)) / 0xFFFFFFFF


def noise3(x, y, z):
    ix, iy, iz = math.floor(x), math.floor(y), math.floor(z)
    fx, fy, fz = x - ix, y - iy, z - iz
    fx, fy, fz = (f * f * (3 - 2 * f) for f in (fx, fy, fz))

    def lerp(a, b, u):
        return a + (b - a) * u
    c = [[[_hash3(ix + i, iy + j, iz + k) for k in (0, 1)] for j in (0, 1)] for i in (0, 1)]
    return lerp(lerp(lerp(c[0][0][0], c[0][0][1], fz), lerp(c[0][1][0], c[0][1][1], fz), fy),
                lerp(lerp(c[1][0][0], c[1][0][1], fz), lerp(c[1][1][0], c[1][1][1], fz), fy), fx)


def land(X, Y, Z):
    v, amp, f = 0.0, 1.0, 1.6
    for _ in range(4):
        v += amp * noise3(X * f + 7.1, Y * f + 3.3, Z * f + 1.7)
        amp, f = amp * .5, f * 2.1
    return v / 1.875 > .54


STEP = 6


def ring_patterns(a):
    """One ring per grid tile; a rectangle of whole tiles filled with one of
    these reads as a row of ring dots."""
    if not getattr(a, "rings", None):
        t = a.t
        x0, y0 = CX - R, CY - R
        a.rings = {}
        for key, col, sw in (("lit", t["dots"][0], 1.2), ("mid", t["dots"][2], 1.1),
                             ("dim", t["dots"][3], 1.0), ("sea", t["dots"][4], .9)):
            pid = f"ring-{key}"
            a.defs.append(f'<pattern id="{pid}" x="{x0}" y="{y0}" width="{STEP}" height="{STEP}" patternUnits="userSpaceOnUse">'
                          f'<circle cx="{STEP / 2}" cy="{STEP / 2}" r="1.9" fill="none" stroke="{col}" stroke-width="{sw}"/></pattern>')
            a.rings[key] = pid
    return a.rings


def runs_path(cells):
    """(col, row) tiles -> one path of horizontal runs."""
    x0, y0 = CX - R, CY - R
    out, cur = [], None
    for i, j in sorted(cells, key=lambda c: (c[1], c[0])) + [(None, None)]:
        if cur and (j != cur[1] or i != cur[2] + 1):
            s, jj, e = cur
            w = (e - s + 1) * STEP
            out.append(f"M{x0 + s * STEP} {y0 + jj * STEP}h{w}v{STEP}h-{w}z")
            cur = None
        if i is not None:
            cur = (cur[0], j, i) if cur else (i, j, i)
    return "".join(out)


def rays(a):
    """The spikes in ring dots, turning slowly around the globe and breathing."""
    pats = ring_patterns(a)
    x0, y0 = CX - R, CY - R
    reach = 260
    buckets = {"lit": [], "mid": [], "dim": []}
    for j in range(math.floor((CY - reach - y0) / STEP), math.ceil((CY + reach - y0) / STEP)):
        for i in range(math.floor((CX - reach - x0) / STEP), math.ceil((CX + reach - x0) / STEP)):
            x, y = x0 + (i + .5) * STEP, y0 + (j + .5) * STEP
            v = spike(x, y)
            if v * .95 <= (BAYER[j % 4][i % 4] + .5) / 16:
                continue
            buckets["lit" if v > .75 else "mid" if v > .42 else "dim"].append((i, j))
    body = "".join(f'<path d="{runs_path(c)}" fill="url(#{pats[k]})"/>' for k, c in buckets.items() if c)
    spin = (f'<animateTransform attributeName="transform" type="rotate" values="0 {CX} {CY};360 {CX} {CY}" '
            f'dur="90s" repeatCount="indefinite"/>')
    pulse = (f'<animateTransform attributeName="transform" type="scale" values="1;1.05;1" dur="{T / 2}s" '
             f'repeatCount="indefinite" calcMode="spline" keySplines=".42 0 .58 1;.42 0 .58 1" additive="sum"/>')
    a.add(f'<g>{spin}<g transform="translate({CX} {CY})"><g>{pulse}<g transform="translate({-CX} {-CY})">{body}</g></g></g></g>')


def globe(a, frames=60):
    """The orb as a spinning planet of ring dots. Land is redrawn per frame and
    shown one frame at a time; every land cell is a run of grid-aligned tiles
    filled with a ring pattern, so a frame is a handful of rectangles."""
    t = a.t
    step = STEP
    x0, y0 = CX - R, CY - R
    pats = ring_patterns(a)
    cells = []
    n = int(2 * R / step) + 1
    tilt = math.radians(20)
    ct, st = math.cos(tilt), math.sin(tilt)
    for j in range(n):
        for i in range(n):
            cx, cy = x0 + (i + .5) * step, y0 + (j + .5) * step
            nx, ny = (cx - CX) / R, (cy - CY) / R
            if nx * nx + ny * ny >= .97:
                continue
            nz = math.sqrt(1 - nx * nx - ny * ny)
            lam = max(0.0, -.52 * nx - .58 * ny + .63 * nz)
            cells.append((i, j, nx * ct - ny * st, nx * st + ny * ct, nz, "lit" if lam > .42 else "mid"))
    rows = {}
    for i, j, *_ in cells:
        rows.setdefault(j, []).append(i)
    sea = "".join(f"M{x0 + min(r) * step} {y0 + j * step}h{(max(r) - min(r) + 1) * step}v{step}h-{(max(r) - min(r) + 1) * step}z"
                  for j, r in rows.items())
    out = [f'<path d="{sea}" fill="url(#{pats["sea"]})" opacity=".9"/>']
    dt = T / frames
    for f in range(frames):
        ph = 2 * math.pi * f / frames
        cp, sp = math.cos(ph), math.sin(ph)
        runs = {"lit": [], "mid": []}
        cur = None
        for i, j, x1, y1, z1, shade in cells + [(None,) * 6]:
            on = i is not None and land(x1 * cp - z1 * sp, y1, x1 * sp + z1 * cp)
            if cur and (not on or j != cur[1] or i != cur[2] + 1 or shade != cur[3]):
                s, jj, e, sh = cur
                runs[sh].append(f"M{x0 + s * step} {y0 + jj * step}h{(e - s + 1) * step}v{step}h-{(e - s + 1) * step}z")
                cur = None
            if on:
                cur = (cur[0], j, i, shade) if cur else (i, j, i, shade)
        body = "".join(f'<path d="{"".join(d)}" fill="url(#{pats[k]})"/>' for k, d in runs.items() if d)
        st0, en = f * dt / T, (f + 1) * dt / T
        if f == 0:
            vis = f'<animate attributeName="opacity" values="1;0" keyTimes="0;{en:.4f}" calcMode="discrete" dur="{T}s" repeatCount="indefinite"/>'
            out.append(f'<g>{vis}{body}</g>')
        else:
            vis = (f'<animate attributeName="opacity" values="0;1;0" keyTimes="0;{st0:.4f};{en:.4f}" calcMode="discrete" '
                   f'dur="{T}s" repeatCount="indefinite"/>')
            out.append(f'<g opacity="0">{vis}{body}</g>')
    rim = (f'<circle cx="{CX}" cy="{CY}" r="{R - 1}" fill="none" stroke="{t["dots"][1]}" stroke-opacity=".35" '
           f'stroke-dasharray="1.5 3"/>')
    a.add("".join(out) + rim + tracker(a, frames, ct, st))


def tracker(a, frames, ct, st):
    """A pin on a fixed spot of the globe, carried round as it spins and hidden
    while it is on the far side."""
    t = a.t
    lat = math.radians(19)
    by = -math.sin(lat)
    lon = next(math.radians(d) for d in range(0, 360, 3)
               if land(math.cos(lat) * math.cos(math.radians(d)), by, math.cos(lat) * math.sin(math.radians(d))))
    bx, bz = math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon)
    pos, vis = [], []
    for f in range(frames):
        ph = 2 * math.pi * f / frames
        cp, sp = math.cos(ph), math.sin(ph)
        x1, z1 = bx * cp + bz * sp, -bx * sp + bz * cp
        nx, ny = x1 * ct + by * st, -x1 * st + by * ct
        pos.append((f * T / frames, f"{CX + nx * R:.1f} {CY + ny * R:.1f}"))
        vis.append((f * T / frames, 1 if z1 > .2 else 0))
    move = anim("", pos + [(T, pos[0][1])], "translate", discrete=True)
    show = anim("opacity", vis + [(T, vis[0][1])], discrete=True)
    ping = (f'<circle r="4" fill="none" stroke="{t["fg"]}" stroke-width="1.2">'
            f'<animate attributeName="r" values="4;16" dur="1.6s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="1;0" dur="1.6s" repeatCount="indefinite"/></circle>')
    pin = (f'<circle r="3.2" fill="{t["fg"]}"/><circle r="7" fill="none" stroke="{t["fg"]}" stroke-opacity=".7"/>'
           f'<path d="M5 -5 L26 -26 H44" fill="none" stroke="{t["fg"]}" stroke-opacity=".8"/>')
    label = (a.text(48, -30, "MUMBAI, INDIA", "mono", 11, "fg", track=.08)
             + a.text(48, -17, "19.07°N 72.87°E", "mono", 9, "grey", track=.06))
    return f'<g opacity="{vis[0][1]}">{show}<g>{move}{ping}{pin}{label}</g></g>'


def orb(a):
    t = a.t
    step, dot = 4, 1.8
    buckets = [[] for _ in range(5)]
    rnd = random.Random(4)
    for gy, y in enumerate(range(3, H - 3, step)):
        for gx, x in enumerate(range(560, W - 3, step)):
            v = intensity(x, y)
            th = (BAYER[gy % 4][gx % 4] + .5) / 16
            if v * .92 <= th:
                continue
            k = 0 if v > 1.05 else 1 if v > .78 else 2 if v > .5 else 3 if v > .3 else 4
            jx, jy = rnd.uniform(-.4, .4), rnd.uniform(-.4, .4)
            buckets[k].append(f"M{x + jx:.1f} {y + jy:.1f}h{dot}v{dot}h-{dot}z")
    groups = []
    for k, ds in enumerate(buckets):
        if not ds:
            continue
        lo = (.55, .6, .65, .7, .75)[k]
        groups.append(f'<path d="{"".join(ds)}" fill="{t["dots"][k]}">'
                      f'<animate attributeName="opacity" values="{lo};1;{lo}" dur="3.6s" begin="{k * .22:.2f}s" '
                      f'repeatCount="indefinite"/></path>')
    breathe = (f'<animateTransform attributeName="transform" type="scale" values="1;1.025;1" dur="6s" '
               f'repeatCount="indefinite" calcMode="spline" keySplines=".42 0 .58 1;.42 0 .58 1" additive="sum"/>')
    a.add(f'<g transform="translate({CX} {CY})"><g>{breathe}<g transform="translate({-CX} {-CY})">'
          f'{"".join(groups)}</g></g></g>')


def stars(a):
    t = a.t
    rnd = random.Random(12)
    still, blink = [], []
    for n in range(260):
        x, y = rnd.uniform(8, W - 8), rnd.uniform(8, H - 8)
        if math.hypot(x - CX, y - CY) < 150:
            continue
        s = rnd.choice((1.2, 1.2, 1.6, 2.0))
        if n % 5 == 0:
            d = rnd.uniform(2.5, 6)
            blink.append(f'<rect x="{x:.0f}" y="{y:.0f}" width="{s}" height="{s}" fill="{t["star"]}" opacity="0">'
                         f'<animate attributeName="opacity" values="0;.9;0" dur="{d:.1f}s" begin="{rnd.uniform(0, 6):.1f}s" '
                         f'repeatCount="indefinite"/></rect>')
        else:
            still.append(f"M{x:.0f} {y:.0f}h{s}v{s}h-{s}z")
    a.add(f'<path d="{"".join(still)}" fill="{t["star"]}" opacity=".2"/>{"".join(blink)}')


def hud(a):
    t = a.t
    ln = t["line"]
    out = []
    # perspective lines from the orb to the corners
    for ex, ey in ((0, 0), (W, 0), (0, H), (W, H)):
        out.append(f'<line x1="{CX}" y1="{CY}" x2="{ex}" y2="{ey}" stroke="{ln}"/>')
    out.append(f'<line x1="{CX - 260}" y1="{CY}" x2="{W}" y2="{CY}" stroke="{ln}"/>')
    # reticle, slowly turning
    out.append(f'<g transform="translate({CX} {CY})"><g>'
               f'<animateTransform attributeName="transform" type="rotate" values="0;360" dur="60s" repeatCount="indefinite"/>'
               f'<circle r="132" fill="none" stroke="{t["acc"]}" stroke-opacity=".35" stroke-dasharray="2 7"/>'
               + "".join(f'<rect x="-1" y="-140" width="2" height="9" fill="{t["acc"]}" opacity=".6" transform="rotate({d})"/>'
                         for d in (0, 90, 180, 270)) + '</g></g>')
    # shockwaves
    for b in (0, 2):
        out.append(f'<circle cx="{CX}" cy="{CY}" r="{R}" fill="none" stroke="{t["acc"]}" stroke-dasharray="1.5 5" opacity="0">'
                   f'<animate attributeName="r" values="{R};330" dur="4s" begin="{b}s" repeatCount="indefinite"/>'
                   f'<animate attributeName="opacity" values=".8;0" dur="4s" begin="{b}s" repeatCount="indefinite"/></circle>')
    out.append(a.text(W - 36, 30, "19.07°N 72.87°E", "mono", 11, "dim", anchor="end"))
    out.append(a.text(W - 36, H - 18, "28 GHSA / 11 CVE", "mono", 11, "dim", anchor="end"))
    a.add("".join(out))


# ---------------------------------------------------------------------------
# the left side

def intro(a):
    t = a.t
    x0, size, tr = 72, 62, -.045
    b1, b2 = 196, 300
    l1, l2 = "Hey, i'm alpesh.", "i break things, legally."

    def wx(line, upto):
        return x0 + (width(line[:upto], "geist", size, tr) + tr * size if upto else 0)

    # line 1, with "alpesh." glitching once per loop
    pre1 = "Hey, i'm "
    name = "alpesh."
    nx = wx(l1, len(pre1))
    tg = .7
    rnd = random.Random(5)
    jit, k = [(0, "0 0"), (tg, "0 0")], tg
    while k < tg + .6:
        jit.append((k, f"{rnd.choice([-6, -3, 3, 5, 8])} {rnd.choice([-2, 0, 2])}"))
        k += .06
    jit += [(tg + .62, "0 0"), (T, "0 0")]
    ghosts = []
    for col, sh in ((t["acc"], 1), (t["bad"], -1)):
        gj, k = [(0, "0 0"), (tg, "0 0")], tg
        while k < tg + .6:
            gj.append((k, f"{sh * rnd.choice([5, 9, 13])} {rnd.choice([-3, 0, 3])}"))
            k += .05
        gj += [(tg + .62, "0 0"), (T, "0 0")]
        op = anim("opacity", [(0, 0), (tg, 0), (tg + .02, .85), (tg + .6, .85), (tg + .62, 0), (T, 0)])
        ghosts.append(f'<g opacity="0">{op}{anim("", gj, "translate", discrete=True)}{a.text(nx, b1, name, "geist", size, col, tr)}</g>')
    line1 = (a.text(x0, b1, pre1, "geist", size, "fg", tr) + "".join(ghosts)
             + f'<g>{anim("", jit, "translate", discrete=True)}{a.text(nx, b1, name, "geist", size, "fg", tr)}</g>')
    a.add(rise(line1, .2))
    a.add(rise(a.text(x0 + 3, b1 + 32, "AKA Alpastx / Alpy", "mono", 14, "grey", track=.06), .28, 6))

    # line 2, "break" splits apart and snaps back
    tb = 6.4
    i_br = l2.index("break")
    bx = wx(l2, i_br)
    parts = [a.text(x0, b2, l2[:i_br], "geist", size, "dim", tr),
             a.text(wx(l2, i_br + 5), b2, l2[i_br + 5:], "geist", size, "dim", tr)]
    wl = width("bre", "geist", size, tr) + tr * size
    for part, px, dx, ang in (("bre", bx, -12, -9), ("ak", bx + wl, 14, 11)):
        pw = width(part, "geist", size, tr)
        mv = anim("", [(0, "0 0"), (tb, "0 0"), (tb + .12, f"{dx} -6"), (tb + .95, f"{dx * 1.1:.0f} 4"), (tb + 1.15, "0 0"), (T, "0 0")], "translate")
        piv = f"{pw / 2:.0f} -20"
        rot = anim("", [(0, f"0 {piv}"), (tb, f"0 {piv}"), (tb + .12, f"{ang} {piv}"), (tb + .95, f"{ang * 1.3:.0f} {piv}"),
                        (tb + 1.15, f"0 {piv}"), (T, f"0 {piv}")], "rotate")
        fill = anim("fill", [(0, t["dim"]), (tb - .05, t["dim"]), (tb, t["fg"]), (tb + 1.6, t["fg"]), (tb + 2.1, t["dim"]), (T, t["dim"])])
        el = a.text(0, 0, part, "geist", size, "dim", tr).replace("</text>", fill + "</text>")
        parts.append(f'<g transform="translate({px:.1f} {b2})"><g>{mv}<g>{rot}{el}</g></g></g>')
    rnd = random.Random(11)
    cx, cy = bx + wl, b2 - 26
    for n in range(16):
        ch = rnd.choice("/\\*#+.:%")
        vx, vy = rnd.uniform(-80, 80), rnd.uniform(-95, -30)
        path = f"M{cx:.0f} {cy:.0f} q{vx * .5:.0f} {vy:.0f} {vx:.0f} {rnd.uniform(40, 110):.0f}"
        op = anim("opacity", [(0, 0), (tb, 0), (tb + .05, 1), (tb + .8, .9), (tb + 1.05, 0), (T, 0)])
        a.use("mono", ch)
        parts.append(f'<text font-family="mono" font-size="15" fill="{t["acc"] if n % 3 else t["fg"]}" opacity="0">{esc(ch)}{op}'
                     f'<animateMotion path="{path}" keyPoints="0;0;1;1" keyTimes="0;{tb / T:.4f};{(tb + 1.05) / T:.4f};1" '
                     f'calcMode="linear" dur="{T}s" repeatCount="indefinite"/></text>')
    a.add(rise("".join(parts), .35))

    # line 3: a terminal readout cycling through the record, decoding each entry
    b3, ms = 362, 15
    phrases = ["CVE-2026-108598  floci  10.0 critical",
               "CVE-2026-102876  surrealdb  9.6 critical",
               "CVE-2026-89036  appwrite  8.8 high",
               "CVE-2026-94609  authentik  8.8 high",
               "28 advisories across 12 projects",
               "htb master / cpts / cjca / ejpt"]
    glyphs = "#%&@$*+=/\\<>{}[]01xX?!"
    px = x0 + width("> ", "mono", ms)
    rnd = random.Random(21)
    frames, slot = [], T / len(phrases)
    for i, ph in enumerate(phrases):
        k = i * slot
        for _ in range(6):
            sc = "".join(rnd.choice(glyphs) if c != " " else " " for c in ph)
            frames.append((k, k + .05, a.text(px, b3, sc, "mono", ms, "acc")))
            k += .05
        frames.append((k, (i + 1) * slot, a.text(px, b3, ph, "mono", ms, "grey")))
    out = [a.text(x0, b3, ">", "mono", ms, "acc")]
    for st, en, el in frames:
        pairs = [(0, 0), (st, 1), (en, 0), (T, 0)] if st > 0 else [(0, 1), (en, 0), (T, 0)]
        out.append(f'<g opacity="{1 if st == 0 else 0}">{anim("opacity", pairs, discrete=True)}{el}</g>')
    cur = [(i * slot, f"{px + width(ph, 'mono', ms) + 6:.0f}") for i, ph in enumerate(phrases)] + [(T, "0")]
    out.append(f'<rect x="{cur[0][1]}" y="{b3 - 12}" width="8" height="15" fill="{t["acc"]}">{anim("x", cur, discrete=True)}'
               f'<animate attributeName="opacity" values="1;0" dur="1s" calcMode="discrete" repeatCount="indefinite"/></rect>')
    a.add(rise("".join(out), .55))

    a.add(rise(a.text(x0, H - 62, "COO @ CYBER UNBOUND   ·   CO-ORGANISER @ OTC   ·   HTB MASTER", "mono", 11, "dim", track=.08), .7, 4))


def hero(theme):
    a = Art(theme)
    glow = "glow"
    a.defs.append(f'<radialGradient id="{glow}" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="{a.t["acc"]}" stop-opacity="{a.t["glow"]}"/>'
                  f'<stop offset="1" stop-color="{a.t["acc"]}" stop-opacity="0"/></radialGradient>')
    stars(a)
    hud(a)
    a.add(f'<circle cx="{CX}" cy="{CY}" r="260" fill="url(#{glow})"/>')
    orb(a)
    rays(a)
    globe(a)
    intro(a)
    return a.save("hey, i'm Alpesh. i break things, legally.")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for th in THEMES:
        print(hero(th))
