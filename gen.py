#!/usr/bin/env python3
"""Draws every picture of this profile from code: `python gen.py` (needs fonttools and brotli).

The GitHub Action runs it daily, so assets/activity.svg follows the contribution calendar.
The particle drawings port lib/shapes.ts from the portfolio (portofoliu.teralis.ro) to SVG dots."""
import base64, io, json, os, random, subprocess, urllib.request
from datetime import date
from math import cos, floor, log, pi, sin, sqrt
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).parent
OUT = ROOT / 'assets'
USER = 'frodo233'
W, M = 860, 28  # canvas width, side margin
BG, FG, DIM, ACC = '#050505', '#ece8e1', '#8a857d', '#ff551a'
INK = {'base': '#807a75', 'hi': '#f5f0e6', 'acc': ACC}  # the portfolio's particle colours
EASE = 'cubic-bezier(.2,.7,.1,1)'

# ── type ──
FONT = {'G': ROOT / 'fonts/Geist.woff2', 'M': ROOT / 'fonts/MonaSans.woff2'}
CHARS = {'G': ''.join(map(chr, range(32, 127))) + '·—–’×…', 'M': "ABCDEFGHIJKLMNOPQRSTUVWXYZ-’?! "}
_adv, _face = {}, {}


def metrics(fam, **axes):
    """Advance widths (em) and cap height (em) at one point of a variable font's axes."""
    key = (fam, tuple(sorted(axes.items())))
    if key not in _adv:
        f = instantiateVariableFont(TTFont(FONT[fam]), axes)
        hmtx, upem = f['hmtx'], f['head'].unitsPerEm
        _adv[key] = ({cp: hmtx[g][0] / upem for cp, g in f.getBestCmap().items()}, f['OS/2'].sCapHeight / upem)
    return _adv[key]


def tw(text, size, wght=400):
    return sum(metrics('G', wght=wght)[0].get(ord(c), 0.6) for c in text) * size


def big_w(text, size, ls=-0.04):  # the display face: Mona Sans 900, width 125
    return sum(metrics('M', wght=900, wdth=125)[0].get(ord(c), 0.7) + ls for c in text) * size


BIG_CAP = lambda: metrics('M', wght=900, wdth=125)[1]


def face(fam):
    """The font as a data URL, cut down to the characters we draw: an SVG shown as an image cannot fetch fonts."""
    if fam not in _face:
        f, opts = TTFont(FONT[fam]), subset.Options(flavor='woff2', layout_features=['*'])
        sub = subset.Subsetter(opts)
        sub.populate(text=CHARS[fam])
        sub.subset(f)
        buf = io.BytesIO()
        subset.save_font(f, buf, opts)
        b64 = base64.b64encode(buf.getvalue()).decode()
        axes = 'font-weight:200 900;font-stretch:75% 125%' if fam == 'M' else 'font-weight:100 900'
        _face[fam] = f"@font-face{{font-family:{fam};src:url(data:font/woff2;base64,{b64}) format('woff2');{axes}}}"
    return _face[fam]


def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


BASE_CSS = (
    f'text{{font-family:G,system-ui,sans-serif;fill:{FG}}}.f{{fill:{FG}}}.d{{fill:{DIM}}}.a{{fill:{ACC}}}'
    '.u{text-decoration:underline}.k{font-weight:500}'
    ".big{font-family:M,sans-serif;font-variation-settings:'wdth' 125,'wght' 900;letter-spacing:-.04em}"
    f'.in{{animation:rise .8s {EASE} both}}'
    '@keyframes rise{from{opacity:0;transform:translateY(14px)}}'
    '@keyframes slide{from{opacity:0;transform:translateX(-16px)}}'
    '@keyframes pulse{0%,100%{opacity:.4}50%{opacity:1}}'
    '@keyframes ping{from{transform:scale(1);opacity:.7}to{transform:scale(3.2);opacity:0}}'
    '.ping{transform-box:fill-box;transform-origin:center;animation:ping 1.6s ease-out infinite}'
    '@media (prefers-reduced-motion:reduce){*{animation:none!important}}'
)


def write(name, h, body, label, css='', big=False):
    style = face('G') + (face('M') if big else '') + BASE_CSS + css
    (OUT / f'{name}.svg').write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{h:.0f}" viewBox="0 0 {W} {h:.0f}" role="img" aria-label="{esc(label)}">'
        f'<style>{style}</style><rect width="100%" height="100%" fill="{BG}"/>{body}</svg>\n')


def wrap(runs, maxw, size, wght=400):
    """runs: [(text, css class)] → lines of (word, class); breaks between words."""
    lines, cur, x, space = [], [], 0.0, tw(' ', size, wght)
    for word, cls in ((w, c) for t, c in runs for w in t.split()):
        ww = tw(word, size, wght)
        if cur and x + space + ww > maxw:
            lines.append(cur)
            cur, x = [], 0.0
        x += (space if cur else 0) + ww
        cur.append((word, cls))
    return lines + [cur] if cur else lines


def para(x, y, runs, maxw, size, lh, wght=400, cls='', delay=None):
    """A wrapped paragraph whose first baseline is y. Returns (svg, last baseline)."""
    out = []
    for i, line in enumerate(wrap(runs, maxw, size, wght)):
        merged = []  # neighbouring words of one class share a tspan
        for w, c in line:
            if merged and merged[-1][1] == c:
                merged[-1][0].append(w)
            else:
                merged.append(([w], c))
        spans = ' '.join(f'<tspan class="{c}">{esc(" ".join(ws))}</tspan>' if c else esc(' '.join(ws)) for ws, c in merged)
        anim = f' style="animation-delay:{delay + i * 60}ms"' if delay is not None else ''
        out.append(f'<text x="{x}" y="{y + i * lh:.1f}" font-size="{size}" font-weight="{wght}" class="{cls}"{anim}>{spans}</text>')
    return ''.join(out), y + (len(out) - 1) * lh


def letters(word, x0, size, delay0, sweep):
    """The display word as one tspan per letter: each fades in, then a lens runs through them, left to right,
    narrowing and thinning the letters under it (the portfolio's cursor lens, played on its own)."""
    out, x = [], x0
    adv = metrics('M', wght=900, wdth=125)[0]
    for i, c in enumerate(word):
        w = (adv.get(ord(c), 0.7) - 0.04) * size
        lens = 1.6 + sweep * (x + w / 2) / W
        out.append(f'<tspan style="animation-delay:{delay0 + i * 28}ms,{lens:.2f}s">{esc(c)}</tspan>')
        x += w
    return ''.join(out)


LENS_CSS = (
    ".big tspan{animation:fade .9s " + EASE + " both,lens 8s ease-in-out infinite}"
    "@keyframes fade{from{fill-opacity:0}}"
    "@keyframes lens{0%,14%,100%{font-variation-settings:'wdth' 125,'wght' 900}"
    "7%{font-variation-settings:'wdth' 75,'wght' 300}}"
)


# ── particles: lib/shapes.ts in Python ──
def noise2(x, y):
    h = lambda a, b: (lambda s: s - floor(s))(sin(a * 127.1 + b * 311.7) * 43758.5453)
    xi, yi = floor(x), floor(y)
    xf, yf = x - xi, y - yi
    u, v = xf * xf * (3 - 2 * xf), yf * yf * (3 - 2 * yf)
    a, b, c, d = h(xi, yi), h(xi + 1, yi), h(xi, yi + 1), h(xi + 1, yi + 1)
    return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v


def fbm(x, y):
    s, amp, f = 0.0, 0.5, 1.0
    for _ in range(5):
        s, f, amp = s + amp * noise2(x * f, y * f), f * 2, amp * 0.5
    return s


def tilted(x, y, z, t=0.62):  # landscapes lean towards the camera so they read as ground
    return x, y * cos(t) - z * sin(t), y * sin(t) + z * cos(t)


# Each drawing is a list of (x, y, z, kind, group): kind picks the colour, group the animation.
def terrain(n=3600):
    """Teralis: terrain with contour lines and one parcel outlined in the signal colour."""
    r = random.Random(2).random
    x0, x1, z0, z1 = 0.25, 0.75, -0.2, 0.22
    per, pts = 2 * (x1 - x0 + z1 - z0), []
    for i in range(n):
        if i < n * 0.04:
            d = r() * per
            if d < x1 - x0: x, z = x0 + d, z0
            elif (d := d - (x1 - x0)) < z1 - z0: x, z = x1, z0 + d
            elif (d := d - (z1 - z0)) < x1 - x0: x, z = x1 - d, z1
            else: x, z = x0, z1 - (d - (x1 - x0))
            kind = 'acc'
        else:
            x, z = (r() - 0.5) * 3.8, (r() - 0.5) * 2.6
            lvl = fbm(x * 0.9 + 3.1, z * 0.9 + 1.7) * 16
            kind = 'hi' if abs(lvl - round(lvl)) < 0.07 else 'base'
        p = tilted(x, (fbm(x * 0.9 + 3.1, z * 0.9 + 1.7) - 0.45) * 1.15 + 0.012, z)
        # contour lines and the parcel carry a slow travelling pulse, as in the portfolio's shader
        phase = ((2.3 * p[0] + 1.4 * p[1] + 0.8 * p[2]) * 1.6) % (2 * pi)
        pts.append((*p, kind, f'p{int(phase / (2 * pi) * 6)}' if kind != 'base' else None))
    # at SVG density the contour lines need dots of their own, or they drown in the ground
    while len(pts) < n * 1.6:
        x, z = (r() - 0.5) * 3.8, (r() - 0.5) * 2.6
        lvl = fbm(x * 0.9 + 3.1, z * 0.9 + 1.7) * 16
        if abs(lvl - round(lvl)) < 0.05:
            p = tilted(x, (lvl / 16 - 0.45) * 1.15 + 0.012, z)
            phase = ((2.3 * p[0] + 1.4 * p[1] + 0.8 * p[2]) * 1.6) % (2 * pi)
            pts.append((*p, 'hi', f'p{int(phase / (2 * pi) * 6)}'))
    return pts


ROWS, BLOCKS = 12, 3
row_z = lambda row: -1.05 + row * 0.19


def sheet(n=4200):
    """GrileLAB: an exam answer sheet. Orange answers are mistakes, which come back in the next quiz."""
    rq = random.Random(6)
    qs = []
    for q in range(BLOCKS * ROWS):
        correct, wrong = rq.randrange(4), rq.random() < 0.25
        qs.append((q, (correct + 1 + rq.randrange(3)) % 4 if wrong else correct, correct))
    r = random.Random(3).random
    x0, x1, z0, z1 = -1.95, 2.0, -1.45, 1.25
    block_x = lambda b: -1.8 + b * 1.3
    bubble_x = lambda b, o: block_x(b) + 0.38 + o * 0.2
    paper = lambda x, z, lift=0.012: tilted(x, 0.06 * sin(x * 0.9) + lift, z)

    def ghost(x, z, layer):  # the pile of tests underneath
        a = 0.06 if layer == 1 else -0.09
        return tilted(x * cos(a) - z * sin(a) + 0.05 * layer, 0.06 * sin(x * 0.9) - 0.13 * layer, x * sin(a) + z * cos(a) + 0.04 * layer)

    def perimeter(t):
        w, h = x1 - x0, z1 - z0
        d = t * 2 * (w + h)
        return (x0 + d, z0) if d < w else (x1, z0 + d - w) if d < w + h else (x1 - (d - w - h), z1) if d < 2 * w + h else (x0, z1 - (d - 2 * w - h))

    pts = []
    for _ in range(n):
        k, kind, group = r(), 'base', None
        if k < 0.34:  # empty answer bubbles
            q, th, rad = int(r() * len(qs)), r() * 2 * pi, 0.062 + (r() - 0.5) * 0.008
            p = paper(bubble_x(q // ROWS, int(r() * 4)) + cos(th) * rad, row_z(q % ROWS) + sin(th) * rad)
        elif k < 0.56:  # the chosen answers, filled in
            (q, chosen, correct), th, rad = qs[int(r() * len(qs))], r() * 2 * pi, 0.058 * sqrt(r())
            p = paper(bubble_x(q // ROWS, chosen) + cos(th) * rad, row_z(q % ROWS) + sin(th) * rad, 0.016)
            kind, group = ('hi' if chosen == correct else 'acc'), f'r{q % ROWS}'
        elif k < 0.61:  # question numbers
            b, row = int(r() * BLOCKS), int(r() * ROWS)
            p = paper(block_x(b) + 0.06 + r() * 0.16, row_z(row) + (r() - 0.5) * 0.012)
        elif k < 0.69:
            if r() < 0.55:
                p, kind = paper(*perimeter(r())), 'hi'
            else:  # barcode
                j = int(r() * 40)
                p = paper(-1.8 + j * 0.09 + r() * (0.015 + 0.035 * noise2(j * 1.7, 3.1)), -1.36 + r() * 0.1)
        elif k < 0.79:
            p = paper(x0 + r() * (x1 - x0), z0 + r() * (z1 - z0), 0)
        elif k < 0.965:
            layer = 1 if r() < 0.5 else 2
            p = ghost(*(perimeter(r()) if r() < 0.45 else (x0 + r() * (x1 - x0), z0 + r() * (z1 - z0))), layer)
        else:  # the scan bar, above the first row; the CSS slides it down the sheet
            p, kind, group = paper(x0 - 0.08 + r() * (x1 - x0 + 0.16), row_z(0) - 0.12 + (r() - 0.5) * 0.02, 0.03), 'hi', 'bar'
        pts.append((*p, kind, group))
    return pts


def classifier(n=3800):
    """EESTEC: legit messages and scams split by a decision surface; the 3% the model gets wrong in orange."""
    r = random.Random(5).random
    gauss = lambda: sqrt(-2 * log(1 - r())) * cos(2 * pi * r())
    surface = lambda y, z: 0.18 * sin(y * 1.7 + z * 1.1)
    pts = []
    for _ in range(n):
        if r() < 0.1:  # the surface, as a grid of lines
            y, z = (r() - 0.5) * 2.4, (r() - 0.5) * 2.4
            if r() < 0.5: y = round(y / 0.24) * 0.24
            else: z = round(z / 0.24) * 0.24
            pts.append((surface(y, z), y, z, 'hi', None))
            continue
        scam, wrong = r() < 0.5, r() < 0.03
        side = (1 if scam else -1) * (-1 if wrong else 1)
        y, z = gauss() * (0.5 if scam else 0.36), gauss() * (0.5 if scam else 0.36)
        x = surface(y, z) + side * (0.05 + r() * 0.35 if wrong else 0.3 + abs(gauss()) * (0.55 if scam else 0.38) + 0.5)
        pts.append((x, y, z, 'acc' if wrong else 'hi' if scam and r() < 0.2 else 'base', 'wrong' if wrong else None))
    return pts


STACK = {  # domain → (what it is for, [(tool, where it was used)])
    'AI / LLM': ('My specialty: AI agents and pipelines that work on real data and show where they know things from.', [
        ('OpenAI API', 'Responses API and function calling, in Teralis and GrileLAB'),
        ('AI agents', 'the Teralis agent, with sub-agents, attaches source, date and coverage'),
        ('RAG', 'the GrileLAB AI tutor answers from the course theory'),
        ('Structured outputs', 'exam PDFs turned into quizzes, with strict JSON schemas'),
        ('LLM evals', 'the eval suite that checks the Teralis agent'),
        ('MCP', 'tools and data exposed to models through the Model Context Protocol'),
        ('Prompt engineering', 'the Teralis agent and the GrileLAB tutor')]),
    'Backend & data': ('Python APIs and databases, spatial ones included.', [
        ('Python', 'the Teralis backend and data pipelines'),
        ('FastAPI', 'the Teralis API: boundary import, reverse search, PDF reports'),
        ('SQLAlchemy', 'the Teralis data models'),
        ('PostgreSQL', 'the Teralis and GrileLAB databases'),
        ('PostGIS', 'spatial queries over 47 public datasets'),
        ('Supabase', 'GrileLAB student data, protected with Row-Level Security')]),
    'Frontend': ('Interfaces in Next.js, from apps to interactive maps.', [
        ('TypeScript', 'the Teralis and GrileLAB frontends'),
        ('React', 'the Teralis and GrileLAB interfaces'),
        ('Next.js', 'GrileLAB, Teralis and my portfolio'),
        ('Tailwind CSS', 'styling the interfaces'),
        ('MapLibre GL', 'the Teralis map and its data layers'),
        ('HTML/CSS', 'from scratch, like my portfolio')]),
    'Tooling': ('What makes a product shippable: tests, payments, deploys.', [
        ('Docker', 'where the Teralis backend runs'),
        ('Vercel', 'hosting GrileLAB'),
        ('Stripe', 'GrileLAB paid plans'),
        ('Git', 'every project, from the first line'),
        ('pytest', 'part of the 1,000+ automated tests in Teralis'),
        ('Playwright', 'end-to-end tests in Teralis')]),
    'Languages': ('The languages I write, from olympiads to games.', [
        ('JavaScript', 'web, from interfaces to scripts'),
        ('C++', 'the informatics olympiad and the Arcan Studios game'),
        ('C#', 'the 2D platformer shipped at Arcan Studios, in Granada'),
        ('SQL', 'direct queries in PostgreSQL and PostGIS'),
        ('Assembly x86', 'low-level programming')]),
}
CENTRES = [(-1.15, 0.45, 0.2), (0.15, 0.95, -0.4), (1.25, 0.15, 0.3), (0.45, -0.9, 0.5), (-0.8, -0.8, -0.35)]
LINKS = [(0, 1), (1, 2), (1, 3), (2, 3), (0, 4), (4, 3), (0, 2)]


def stack(n=3800):
    """Five swarms, one per domain; each tool a small satellite around its swarm."""
    r = random.Random(4).random
    gauss = lambda: sqrt(-2 * log(r() + 1e-9)) * cos(2 * pi * r())
    sizes = [len(tools) for _, tools in STACK.values()]
    sats = [(ci, (c[0] + cos(th) * 0.52, c[1] + sin(th) * 0.44, c[2] + 0.15))
            for ci, (c, k) in enumerate(zip(CENTRES, sizes)) for j in range(k) for th in [-pi / 2 + (j + 0.5) / k * 2 * pi]]
    pts = []
    for _ in range(n):
        k = r()
        if k < 0.12:  # filaments between domains
            (a, b), t = LINKS[int(r() * len(LINKS))], r()
            j = 0.015 * (1 + sin(pi * t) * 3)
            pts.append((*(CENTRES[a][i] + (CENTRES[b][i] - CENTRES[a][i]) * t + gauss() * j for i in range(3)), 'hi', None))
        elif k < 0.3:
            ci, s = sats[int(r() * len(sats))]
            pts.append((*(s[i] + gauss() * 0.025 for i in range(3)), 'hi', f'c{ci}'))
        else:
            pick, ci = r() * sum(sizes), 0
            while (pick := pick - sizes[ci]) > 0:
                ci += 1
            c, rad = CENTRES[ci], 0.3 * r() ** (1 / 3)
            u, th = r() * 2 - 1, r() * 2 * pi
            q = sqrt(1 - u * u)
            pts.append((c[0] + q * cos(th) * rad, c[1] + u * rad, c[2] + q * sin(th) * rad, 'acc' if rad < 0.05 else 'base', f'c{ci}'))
    return pts


def render(pts, box, rot=(0.12, 0.5), cam=10.0, extra=lambda at: {}):
    """Project the points into box (x, y, w, h), as dots grouped for animation.
    extra(at) may add svg to a group, where at(x, y, z) is the screen position of a point of the drawing.
    Returns (svg, at)."""
    rx, ry = rot

    def proj(x, y, z):
        x1, z1 = x * cos(ry) + z * sin(ry), -x * sin(ry) + z * cos(ry)
        y2, z2 = y * cos(rx) - z1 * sin(rx), y * sin(rx) + z1 * cos(rx)
        k = cam / (cam - z2)
        return x1 * k, y2 * k, z2

    P = [proj(*p[:3]) for p in pts]
    xs, ys, zs = zip(*P)
    bx, by, bw, bh = box
    s = min(bw / (max(xs) - min(xs)), bh / (max(ys) - min(ys)))
    ox, oy = bx + bw / 2 - s * (max(xs) + min(xs)) / 2, by + bh / 2 + s * (max(ys) + min(ys)) / 2
    at = lambda x, y, z: (lambda X, Y, _: (ox + X * s, oy - Y * s))(*proj(x, y, z))
    zlo, zhi, r = min(zs), max(zs), random.Random(1).random
    paths = {}  # one path per (group, kind, opacity): a dot is "M x y h0" with a round cap
    for (X, Y, Z), (*_, kind, group) in zip(P, pts):
        t = (Z - zlo) / (zhi - zlo or 1)
        depth = 0.35 + 0.65 * t * t * (3 - 2 * t)  # the far side fades back
        alpha = 1.0 if kind == 'acc' else min(1, (0.35 + 0.65 * r()) * depth * (1.3 if kind == 'hi' else 0.85))
        paths.setdefault((group or '', kind, max(1, round(alpha * 5)) / 5), []).append(f'M{ox + X * s:.1f} {oy - Y * s:.1f}h0')
    order = {'base': 0, 'hi': 1, 'acc': 2}
    groups = {}
    for (group, kind, a), d in sorted(paths.items(), key=lambda kv: (order[kv[0][1]], kv[0][2])):
        d = ''.join(d)
        width = {'base': 2.0, 'hi': 2.6, 'acc': 3.4}[kind]
        glow = f'<path d="{d}" stroke="{INK[kind]}" stroke-width="9" stroke-linecap="round" stroke-opacity=".16"/>' if kind == 'acc' else ''
        groups.setdefault(group, []).append(f'{glow}<path d="{d}" stroke="{INK[kind]}" stroke-width="{width}" stroke-linecap="round" stroke-opacity="{a:g}"/>')
    more = extra(at)
    svg = ''.join(f'<g class="{g}">{"".join(p)}{more.get(g, "")}</g>' if g else ''.join(p) for g, p in groups.items())
    return svg, at


# ── the pictures ──
FACTS = [('GrileLAB', '1,200+ students signed up', 'https://grilelab.ro'),
         ('Teralis', '47 public datasets, one map', 'https://teralis.ro'),
         ('EESTEC Olympics 14', 'winner · scam detection ML, 97%', None),
         ('ONI 2025', 'qualified for the national informatics olympiad', None),
         ('Arcan Studios', 'game dev, Granada · Erasmus+', None),
         ('ASMI', 'volunteer · MFHub, SCSS 2027', None),
         ('English', 'C2 · Cambridge 204/210', None)]


def header():
    """The portfolio's intro: one sentence, the ticker, the name."""
    sentence, last = para(M, 52, [
        ('Full-stack & AI engineer in Bucharest.', 'f'), ('Getting', 'd'), ('Teralis', 'f u'), ('↗', 'f'),
        ('ready for launch and growing', 'd'), ('GrileLAB', 'f u'), ('↗,', 'f'), ('with 1,200+ students signed up.', 'd'),
    ], 600, 22, 29, cls='in')
    ticker = '   ·   '.join(f'{k} — {v}' for k, v, _ in FACTS) + '   ·   '
    tick_w = tw(ticker, 14)
    first, second = 'RARES-COSTIN', 'FODOR'
    s1, s2 = (W - 2 * M) / big_w(first, 1), min(230, (W - 2 * M) / big_w(second, 1))
    t0 = last + 70  # top border of the ticker
    b1 = t0 + 34 + 22 + BIG_CAP() * s1
    b2 = b1 + 0.1 * s1 + BIG_CAP() * s2
    h = b2 + 30
    body = (
        sentence
        + f'<defs><linearGradient id="fade" x1="{M}" x2="{W - M}" gradientUnits="userSpaceOnUse">'
        '<stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".08" stop-color="#fff"/>'
        '<stop offset=".92" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
        f'<mask id="m"><rect x="{M}" y="{t0}" width="{W - 2 * M}" height="34" fill="url(#fade)"/></mask></defs>'
        f'<g stroke="{FG}" stroke-opacity=".14"><path d="M{M} {t0 + .5}H{W - M}M{M} {t0 + 33.5}H{W - M}"/></g>'
        f'<g mask="url(#m)"><g class="tick">'
        + ''.join(f'<text x="{M + i * tick_w:.1f}" y="{t0 + 22}" font-size="14" class="d" xml:space="preserve" textLength="{tick_w:.1f}" lengthAdjust="spacing">{esc(ticker)}</text>' for i in (0, 1))
        + '</g></g>'
        f'<text x="{M}" y="{b1:.1f}" font-size="{s1:.1f}" class="big">{letters(first, M, s1, 150, 4)}</text>'
        f'<text x="{M}" y="{b2:.1f}" font-size="{s2:.1f}" class="big">{letters(second, M, s2, 150 + 28 * len(first), 4)}</text>'
    )
    css = LENS_CSS + f'.tick{{animation:tick 60s linear infinite}}@keyframes tick{{to{{transform:translateX(-{tick_w:.1f}px)}}}}'
    write('header', h, body, 'Rares-Costin Fodor. Full-stack & AI engineer in Bucharest. Getting Teralis ready for launch and growing GrileLAB, with 1,200+ students signed up.', css, big=True)


def about():
    """The CV as a list; rows that are products link to their site."""
    x0, kx = 420, 420 + 182
    rows, y = [], 0.0
    for i, (k, v, href) in enumerate(FACTS):
        lines = wrap([(v, 'd')], W - M - kx, 14)
        rows.append((y, i, k, v, href, len(lines)))
        y += 22 + 20 * len(lines)
    block = y
    stmt_runs = [('Computer Science student at the University of Bucharest. I build products end to end, on my own, from the database to the last pixel.', '')]
    stmt_h = 31 + 29 * len(wrap(stmt_runs, 340, 22))
    h = max(block, stmt_h) + 2 * 56
    top_r, top_s = (h - block) / 2, (h - stmt_h) / 2
    stmt, _ = para(M, top_s + 31 + 22, stmt_runs, 340, 22, 29)
    body = f'<g class="in"><text x="{M}" y="{top_s + 15:.1f}" font-size="15" class="k">About</text>{stmt}</g>'
    for ry, i, k, v, href, n in rows:
        yy = top_r + ry
        val, _ = para(kx, yy + 27, [(v, 'd')], W - M - kx, 14, 20)
        key = f'<tspan class="u">{esc(k)}</tspan> ↗' if href else esc(k)
        body += (f'<g class="row" style="animation-delay:{200 + i * 60}ms">'
                 f'<path d="M{x0} {yy + .5:.1f}H{W - M}" stroke="{FG}" stroke-opacity=".14"/>'
                 f'<text x="{x0}" y="{yy + 27:.1f}" font-size="16" class="k">{key}</text>{val}</g>')
    body += f'<path d="M{x0} {top_r + block + .5:.1f}H{W - M}" stroke="{FG}" stroke-opacity=".14"/>'
    write('about', h, body, 'About: ' + '; '.join(f'{k}, {v}' for k, v, _ in FACTS),
          f'.row{{animation:slide .8s {EASE} both}}')


PROJECTS = [
    dict(id='teralis', name='Teralis', status='pre-launch, 2026', live=False, draw=terrain,
         tag='Land screening, anywhere in Romania.',
         lede='47 public datasets in one map, and an AI agent that attaches the source, date and coverage to every claim.',
         legend=[('hi', 'terrain, as contour lines'), ('acc', 'the parcel under analysis')],
         facts=[('Data', 'zoning plans, protected areas, floods, seismic, InSAR'), ('AI agent', 'function calling, sub-agents, evals'),
                ('Backend', 'FastAPI + PostGIS · Stereo 70, KML, DXF'), ('Tests', '1,000+ · pytest, Playwright')],
         link='teralis.ro'),
    dict(id='grilelab', name='GrileLAB', status='live since 2025', live=True, draw=sheet,
         tag='Baccalaureate prep, one quiz at a time.',
         lede='GrileLAB builds each student’s next quiz from their mistakes, and FSRS decides when each question comes back. An AI tutor explains the theory from the course.',
         legend=[('hi', 'correct answer'), ('acc', 'mistake, back in the next quiz')],
         facts=[('Students', '1,200+ signed up · 400 at once at peak'), ('AI tutor', 'RAG over the course theory'),
                ('Import', 'exam PDFs → questions, structured outputs'), ('Payments & data', 'Stripe · Supabase Row-Level Security')],
         link='grilelab.ro'),
    dict(id='eestec', name='EESTEC Olympics 14', status='winner, 2026', live=False, draw=classifier,
         tag='Spotting scams with machine learning.',
         lede='Side Challenge hackathon, powered by R Systems. The model tells scam messages from legitimate ones in under 1.5 ms.',
         legend=[('hi', 'legit and scam messages'), ('acc', 'the 3% it gets wrong')],
         facts=[('Accuracy', '97%'), ('Inference', 'under 1.5 ms'), ('Model', '9 MB')],
         link=None),
]


def project(p):
    """One slide of the portfolio's carousel: what it is on the left, the drawing on the right, the facts below."""
    tx, tmax = M, 390
    d = iter(range(10))
    line = lambda: f' class="in" style="animation-delay:{next(d) * 80 + 100}ms"'
    nw = tw(p['name'], 30, 500)
    dot = (f'<circle cx="{tx + nw + 18}" cy="57" r="3.5" fill="{ACC if p["live"] else DIM}"/>'
           + (f'<circle class="ping" cx="{tx + nw + 18}" cy="57" r="3.5" fill="{ACC}"/>' if p['live'] else ''))
    body = (f'<g{line()}><text x="{tx}" y="66" font-size="30" font-weight="500" letter-spacing="-.9">{esc(p["name"])}</text>{dot}'
            f'<text x="{tx + nw + 30}" y="63" font-size="15" class="d">{esc(p["status"])}</text></g>')
    tag, y = para(tx, 108, [(p['tag'], '')], tmax, 24, 29)
    body += f'<g{line()}>{tag}</g>'
    lede, y = para(tx, y + 36, [(p['lede'], 'd')], tmax, 16, 24.8)
    body += f'<g{line()}>{lede}</g>'
    y += 34
    lx, legend = tx, ''
    for kind, txt in p['legend']:
        glow = f'<circle cx="{lx + 3.5}" cy="{y - 4}" r="7" fill="{ACC}" fill-opacity=".25"/>' if kind == 'acc' else ''
        legend += f'{glow}<circle cx="{lx + 3.5}" cy="{y - 4}" r="3.5" fill="{INK[kind] if kind == "acc" else FG}"/><text x="{lx + 14}" y="{y}" font-size="13" class="d">{esc(txt)}</text>'
        lx += 14 + tw(txt, 13) + 18
    body += f'<g{line()}>{legend}</g>'
    if p['link']:
        y += 48
        body += f'<g{line()}><text x="{tx}" y="{y}" font-size="24" font-weight="500" letter-spacing="-.5"><tspan class="u">{p["link"]}</tspan> ↗</text></g>'
    text_bottom = y + 14
    drawing, at = render(p['draw'](), (440, 20, W - 12 - 440, max(270, text_bottom - 20)))
    css = ''
    if p['id'] == 'teralis':
        css = ''.join(f'.p{i}{{animation:pulse 3.7s ease-in-out {-i * 3.7 / 6:.2f}s infinite}}' for i in range(6))
    elif p['id'] == 'grilelab':  # the scan bar sweeps down, answers drop in behind it, the sheet clears, again
        T, span = 7.0, 0.6
        y0, y1 = at(0, 0.03, row_z(0) - 0.12)[1], at(0, 0.03, row_z(ROWS - 1) + 0.12)[1]
        css = (f'.bar{{animation:bar {T}s linear infinite}}'
               f'@keyframes bar{{0%{{transform:translateY(0);opacity:0}}3%{{opacity:1}}{span * 100:.0f}%{{transform:translateY({y1 - y0:.1f}px);opacity:1}}'
               f'{span * 100 + 4:.0f}%,100%{{transform:translateY({y1 - y0:.1f}px);opacity:0}}}}'
               '@keyframes drop{0%{opacity:0;transform:translateY(-5px)}4%{opacity:1;transform:none}76%{opacity:1}86%,100%{opacity:0}}'
               + ''.join(f'.r{i}{{animation:drop {T}s {EASE} {span * T * (0.12 + i * 0.19) / (0.24 + 0.19 * (ROWS - 1)):.2f}s infinite both}}' for i in range(ROWS)))
    elif p['id'] == 'eestec':
        css = '.wrong{animation:pulse 2.4s ease-in-out infinite}'
    # the facts, as a row of columns under everything
    fy = max(text_bottom, 20 + max(270, text_bottom - 20)) + 30
    cw = (W - 2 * M) / len(p['facts'])
    cols, fh = '', 0
    for i, (k, v) in enumerate(p['facts']):
        val, vy = para(M + i * cw, fy + 44, [(v, '')], cw - 18, 13, 18.5)
        cols += f'<text x="{M + i * cw:.1f}" y="{fy + 24}" font-size="12" class="d">{esc(k)}</text>{val}'
        fh = max(fh, vy - fy)
    body = drawing + body + f'<g class="in" style="animation-delay:500ms"><path d="M{M} {fy + .5}H{W - M}" stroke="{FG}" stroke-opacity=".14"/>{cols}</g>'
    label = f'{p["name"]}, {p["status"]}. {p["tag"]} {p["lede"]} ' + '; '.join(f'{k}: {v}' for k, v in p['facts'])
    write(p['id'], fy + fh + 30, body, label, css)


def stack_card():
    h = 430
    stmt, y = para(M, 196, [('I specialise in AI products built end to end: agents and RAG over real data, Python backends, Next.js interfaces.', 'd')], 330, 16, 24.8)
    body = (f'<g class="in"><text x="{M}" y="52" font-size="15" class="k">Stack</text>'
            f'<text x="{M}" y="{70 + BIG_CAP() * 64:.1f}" font-size="64" class="big">TOOLS</text>{stmt}'
            f'<text x="{M}" y="{y + 40:.1f}" font-size="13" class="d">Open a domain below the picture.</text></g>')

    def labels(at):  # each domain's name floats with its swarm
        out = {}
        for ci, name in enumerate(STACK):
            x, yy = at(*CENTRES[ci])
            w = tw(name, 14, 600) + 31
            out[f'c{ci}'] = (f'<rect x="{x - w / 2:.1f}" y="{yy - 13:.1f}" width="{w:.1f}" height="26" fill="{BG}" fill-opacity=".72"/>'
                             f'<circle cx="{x - w / 2 + 11:.1f}" cy="{yy:.1f}" r="3.5" fill="{ACC}"/>'
                             f'<text x="{x - w / 2 + 21:.1f}" y="{yy + 5:.1f}" font-size="14" font-weight="600">{esc(name)}</text>')
        return out

    drawing, _ = render(stack(), (380, 30, W - M - 380, h - 60), extra=labels)
    css = ''.join(f'.c{i}{{animation:float {6 + i * 0.7:.1f}s ease-in-out {-i * 1.3:.1f}s infinite}}' for i in range(5))
    css += '@keyframes float{0%,100%{transform:translateY(-4px)}50%{transform:translateY(4px)}}'
    write('stack', h, drawing + body, 'Stack: ' + ', '.join(STACK), css, big=True)


def contact():
    l1, l2 = 'LET’S BUILD', 'SOMETHING?'
    s = min(120, (W - 2 * M) / big_w(l1, 1), (W - 2 * M) / big_w(l2, 1))
    b1 = 76 + BIG_CAP() * s
    b2 = b1 + 0.1 * s + BIG_CAP() * s
    body = (f'<text x="{M}" y="44" font-size="15" class="k in">Contact</text>'
            f'<text x="{M}" y="{b1:.1f}" font-size="{s:.1f}" class="big">{letters(l1, M, s, 100, 4)}</text>'
            f'<text x="{M}" y="{b2:.1f}" font-size="{s:.1f}" class="big">{letters(l2, M, s, 100 + 28 * len(l1), 4)}</text>'
            f'<text x="{M}" y="{b2 + 56:.1f}" font-size="20" font-weight="500" class="in" style="animation-delay:600ms"><tspan class="u">portofoliu.teralis.ro</tspan> ↗</text>')
    write('contact', b2 + 88, body, 'Let’s build something? portofoliu.teralis.ro', LENS_CSS, big=True)


def token():
    if os.environ.get('GITHUB_TOKEN'):
        return os.environ['GITHUB_TOKEN']
    try:
        return subprocess.run(['gh', 'auth', 'token'], capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def activity():
    """The contribution calendar of the last year, as dots; today pulses."""
    tok = token()
    if not tok:
        print('activity: no GITHUB_TOKEN and no gh login, keeping the old assets/activity.svg')
        return
    q = '{user(login:"%s"){contributionsCollection{contributionCalendar{totalContributions weeks{contributionDays{date contributionCount contributionLevel}}}}}}' % USER
    req = urllib.request.Request('https://api.github.com/graphql', json.dumps({'query': q}).encode(),
                                 {'Authorization': f'bearer {tok}', 'Content-Type': 'application/json'})
    data = json.load(urllib.request.urlopen(req, timeout=30))
    if 'errors' in data:
        raise SystemExit(f'activity: {data["errors"]}')
    cal = data['data']['user']['contributionsCollection']['contributionCalendar']
    weeks = [w['contributionDays'] for w in cal['weeks']]
    days = [d for w in weeks for d in w]
    counts = [d['contributionCount'] for d in days]
    # streaks; today not being over yet does not break the current one
    run, best = 0, 0
    for c in counts:
        run = run + 1 if c else 0
        best = max(best, run)
    cur = 0
    for c in reversed(counts[:-1] if counts and not counts[-1] else counts):
        if not c:
            break
        cur += 1
    top = max(days, key=lambda d: d['contributionCount'])
    total = cal['totalContributions']

    gx, step, gy = M, (W - 2 * M) / len(weeks), 134
    level = {'NONE': (1.6, .16), 'FIRST_QUARTILE': (2.6, .45), 'SECOND_QUARTILE': (3.2, .65), 'THIRD_QUARTILE': (3.8, .85), 'FOURTH_QUARTILE': (4.4, 1)}
    grid, months, prev = '', '', None
    for i, w in enumerate(weeks):
        x = gx + step * (i + 0.5)
        m = date.fromisoformat(w[0]['date']).strftime('%b')
        if m != prev and i < len(weeks) - 2:
            months += f'<text x="{x - 4:.1f}" y="{gy - 16}" font-size="11" class="d">{m}</text>' if prev else ''
            prev = m
        dots = ''
        for d in w:
            wd = (date.fromisoformat(d['date']).weekday() + 1) % 7  # Sunday on top, as on GitHub
            r, a = level[d['contributionLevel']]
            cy = gy + wd * step
            if d is days[-1]:
                dots += f'<circle cx="{x:.1f}" cy="{cy:.1f}" r="3.6" fill="{ACC}"/><circle class="ping" cx="{x:.1f}" cy="{cy:.1f}" r="3.6" fill="{ACC}"/>'
            else:
                dots += f'<circle cx="{x:.1f}" cy="{cy:.1f}" r="{r}" fill="{FG}" fill-opacity="{a}"/>'
        grid += f'<g class="in" style="animation-delay:{i * 14}ms">{dots}</g>'
    sy = gy + 7 * step + 24
    stats = [('Current streak', f'{cur} day' + ('s' if cur != 1 else '')), ('Longest streak', f'{best} day' + ('s' if best != 1 else '')),
             ('Busiest day', f'{top["contributionCount"]} · {date.fromisoformat(top["date"]).strftime("%-d %b %Y")}' if top['contributionCount'] else '—')]
    cw = (W - 2 * M) / 3
    cols = ''.join(f'<text x="{M + i * cw:.1f}" y="{sy + 24}" font-size="12" class="d">{k}</text>'
                   f'<text x="{M + i * cw:.1f}" y="{sy + 50}" font-size="19" font-weight="500">{esc(v)}</text>' for i, (k, v) in enumerate(stats))
    body = (f'<g class="in"><text x="{M}" y="44" font-size="15" class="k">Activity</text>'
            f'<text x="{M}" y="84" font-size="26" font-weight="500" letter-spacing="-.5">{total:,} <tspan class="d">contribution{"s" if total != 1 else ""} on GitHub in the last year</tspan></text></g>'
            f'{months}{grid}<g class="in" style="animation-delay:700ms"><path d="M{M} {sy + .5:.1f}H{W - M}" stroke="{FG}" stroke-opacity=".14"/>{cols}</g>')
    write('activity', sy + 76, body, f'{total} contributions on GitHub in the last year; current streak {cur}, longest {best}.')


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    header()
    about()
    for p in PROJECTS:
        project(p)
    stack_card()
    contact()
    activity()
    print('drew', ', '.join(sorted(f.name for f in OUT.glob('*.svg'))))
