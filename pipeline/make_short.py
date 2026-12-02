#!/usr/bin/env python3
"""Renders the Short (1080x1920, 30fps) frame by frame and pipes it to ffmpeg.

usage:
  make_short.py preview OUTDIR t1 t2 ...        -> PNG frames at those times
  make_short.py render  OUT.mp4 AUDIO.wav [gain_db]
"""
import sys, os, math, subprocess, json
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1080, 1920, 30
T_END = 41.6
GOLD = (244, 200, 102)
WARM = (255, 214, 150)
WHITE = (246, 243, 236)
FONT_B = '/usr/share/fonts/truetype/freefont/FreeSerifBold.ttf'
TAG = "حكايات عربية نادرة"

# (start, end, lines).  {..} = gold highlight, leading ~ = nervous jitter
CARDS = [
    (0.0, 2.6, "hook", ["~دار راسو {مجنون}", "{عشر سنين}!"]),
    (2.6, 4.8, "", ["باش ينجّي راسو", "من الموت…"]),
    (4.8, 8.4, "", ["وفهاد المدة كتب كتاب", "{بدّل} الطريقة لي كنشوفو", "بيها {العالم}"]),
    (8.4, 11.0, "", ["هادا {ابن الهيثم}", "عالم من البصرة"]),
    (11.0, 14.0, "", ["قال بلي كيقدر يتحكم", "ف {فيضان النيل}!"]),
    (14.0, 16.2, "", ["الخليفة صدّقو", "وصيفطو للنيل…"]),
    (16.2, 18.6, "", ["ولكن ملي وصل وشاف…", "{مستحيل}!"]),
    (18.6, 22.4, "", ["فخاف من {غضب الخليفة}…", "وعلى حسب الروايات:", "~{دار راسو مجنون}"]),
    (22.4, 25.4, "", ["حبسوه ف دارو", "{عشر سنين}", "حتى مات الخليفة"]),
    (25.4, 28.0, "", ["وفديك العزلة كتب", "{كتاب المناظر}"]),
    (28.0, 31.4, "", ["قبلو كانو كيظنو بلي", "العين {كتخرج أشعة}", "باش تشوف"]),
    (31.4, 35.0, "", ["هو بيّن بالتجارب", "بلي كنشوفو ملي", "{الضو كيدخل لعينينا}"]),
    (35.0, 38.4, "", ["ممكن الظروف تحبس جسمك…", "ولكن {عقلك} ما كيتحبسش"]),
    (38.4, 41.6, "cta", ["تبعنا… وكل نهار", "حكاية عربية {نادرة}"]),
]

if os.environ.get('STORY'):
    with open(os.environ['STORY'], encoding='utf-8') as _f:
        _s = json.load(_f)
    CARDS = [(0.0, 0.0, c.get('kind', ''), c['lines']) for c in _s['cards']]

# voice-over timeline (from build_voice.py): card start times, total length, per-line reveal times
TL_REVEALS = None
if os.environ.get('TIMELINE'):
    with open(os.environ['TIMELINE'], encoding='utf-8') as _f:
        _tl = json.load(_f)
    T_END = _tl['total']
    _st = _tl['starts'] + [T_END]
    CARDS = [(_st[_i], _st[_i + 1], _k, _ln) for _i, (_, _, _k, _ln) in enumerate(CARDS)]
    TL_REVEALS = _tl['reveals']

# ------------------------------------------------------------------ helpers
def clamp01(x):
    return 0.0 if x < 0 else 1.0 if x > 1 else x

def ease_out_cubic(x):
    x = clamp01(x)
    return 1 - (1 - x) ** 3

def ease_in_out(x):
    x = clamp01(x)
    return x * x * (3 - 2 * x)

_fonts = {}
def get_font(size):
    size = int(round(size))
    if size not in _fonts:
        _fonts[size] = ImageFont.truetype(FONT_B, size, layout_engine=ImageFont.Layout.RAQM)
    return _fonts[size]

def wlen(f, s):
    return f.getlength(s, direction='rtl', language='ar')

def parse_line(s):
    jitter = s.startswith('~')
    if jitter:
        s = s[1:]
    toks, gold = [], False
    for w in s.split(' '):
        if '{' in w:
            gold = True
            w = w.replace('{', '')
        g = gold
        if '}' in w:
            gold = False
            w = w.replace('}', '')
        toks.append((w, g))
    return toks, jitter

def line_metrics(tokens, size):
    f = get_font(size)
    sw = max(1, int(size // 38))
    space = wlen(f, ' ') + size * 0.05
    ws = [wlen(f, w) + 2 * sw for w, _ in tokens]
    return sum(ws) + space * (len(tokens) - 1), ws, space, sw

def colorize(mask, rgb, opacity):
    a = mask.point(lambda v: int(v * opacity))
    r = Image.new('L', mask.size, rgb[0])
    g = Image.new('L', mask.size, rgb[1])
    b = Image.new('L', mask.size, rgb[2])
    return Image.merge('RGBA', (r, g, b, a))

def to_premult(img):
    a = np.asarray(img).astype(np.float32)
    al = a[..., 3:4] / 255.0
    return np.ascontiguousarray(np.concatenate([a[..., :3] * al, al], axis=2))

def render_line(tokens, size):
    f = get_font(size)
    total, ws, space, sw = line_metrics(tokens, size)
    asc, desc = f.getmetrics()
    pad = 80
    w, h = int(total + 2 * pad), int(asc + desc + 2 * pad)
    text = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    m_all = Image.new('L', (w, h), 0)
    m_gold = Image.new('L', (w, h), 0)
    dt, da, dg = ImageDraw.Draw(text), ImageDraw.Draw(m_all), ImageDraw.Draw(m_gold)
    xr = pad + total
    for (word, gold), wd in zip(tokens, ws):
        x = xr - wd + sw
        col = GOLD if gold else WHITE
        kw = dict(font=f, stroke_width=sw, direction='rtl', language='ar')
        dt.text((x, pad), word, fill=col, stroke_fill=col, **kw)
        da.text((x, pad), word, fill=255, stroke_fill=255, **kw)
        if gold:
            dg.text((x, pad), word, fill=255, stroke_fill=255, **kw)
        xr -= wd + space
    shadow = Image.new('L', (w, h), 0)
    shadow.paste(m_all.filter(ImageFilter.GaussianBlur(11)), (0, 9))
    layer = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    layer = Image.alpha_composite(layer, colorize(shadow, (0, 0, 0), 0.70))
    layer = Image.alpha_composite(layer, colorize(m_all.filter(ImageFilter.GaussianBlur(30)), WARM, 0.22))
    layer = Image.alpha_composite(layer, colorize(m_gold.filter(ImageFilter.GaussianBlur(20)), (255, 185, 70), 0.65))
    layer = Image.alpha_composite(layer, text)
    return to_premult(layer)

def scale_layer(P, s):
    h, w = P.shape[:2]
    nw, nh = max(2, int(round(w * s))), max(2, int(round(h * s)))
    out = np.empty((nh, nw, 4), np.float32)
    for c in range(4):
        im = Image.fromarray(np.ascontiguousarray(P[..., c]))
        out[..., c] = np.asarray(im.resize((nw, nh), Image.BILINEAR))
    return out

def draw_layer(frame, P, cx, cy, alpha, scale=1.0):
    if alpha <= 0.003:
        return
    if abs(scale - 1.0) > 1e-3:
        P = scale_layer(P, scale)
    h, w = P.shape[:2]
    x0, y0 = int(round(cx - w / 2)), int(round(cy - h / 2))
    xs, ys, xe, ye = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
    if xs >= xe or ys >= ye:
        return
    sub = P[ys - y0:ye - y0, xs - x0:xe - x0]
    reg = frame[ys:ye, xs:xe].astype(np.float32)
    a = sub[..., 3:4] * alpha
    reg = reg * (1 - a) + sub[..., :3] * alpha
    frame[ys:ye, xs:xe] = np.clip(reg, 0, 255).astype(np.uint8)

def add_mask(frame, mask, cx, cy, color, strength):
    """additive gold-ish glow from a float mask (0..1)."""
    h, w = mask.shape
    x0, y0 = int(round(cx - w / 2)), int(round(cy - h / 2))
    xs, ys, xe, ye = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
    if xs >= xe or ys >= ye:
        return
    m = mask[ys - y0:ye - y0, xs - x0:xe - x0, None] * strength
    reg = frame[ys:ye, xs:xe].astype(np.float32)
    reg += m * np.array(color, np.float32)
    frame[ys:ye, xs:xe] = np.clip(reg, 0, 255).astype(np.uint8)

# ------------------------------------------------------------------ static art
BW, BH = int(W * 1.2), int(H * 1.2)

def star8(d, cx, cy, R, width=2):
    for rot in (0.0, math.pi / 4):
        pts = [(cx + R * math.cos(rot + k * math.pi / 2), cy + R * math.sin(rot + k * math.pi / 2)) for k in range(4)]
        d.line(pts + [pts[0]], fill=255, width=width)

def build_bg():
    yy = np.linspace(0, 1, BH, dtype=np.float32)[:, None]
    xx = np.linspace(-1, 1, BW, dtype=np.float32)[None, :]
    top = np.array([6, 11, 27], np.float32)
    mid = np.array([13, 30, 54], np.float32)
    bot = np.array([5, 9, 19], np.float32)
    g = np.where(yy < 0.5, yy / 0.5, (yy - 0.5) / 0.5)[..., None]
    base = np.where(yy[..., None] < 0.5, top + (mid - top) * g, mid + (bot - mid) * g)
    img = np.broadcast_to(base, (BH, BW, 3)).astype(np.float32).copy()
    # warm glow behind the text
    r2 = xx ** 2 + ((yy * 2 - 1) + 0.06) ** 2 * 0.6
    img += np.exp(-r2 * 2.4)[..., None] * np.array([50, 32, 8], np.float32)
    # soft light beams
    beams = Image.new('L', (BW, BH), 0)
    db = ImageDraw.Draw(beams)
    db.polygon([(0.10 * BW, 0), (0.34 * BW, 0), (0.98 * BW, BH), (0.52 * BW, BH)], fill=255)
    db.polygon([(0.78 * BW, 0), (0.92 * BW, 0), (0.30 * BW, BH), (0.10 * BW, BH)], fill=150)
    beams = beams.filter(ImageFilter.GaussianBlur(90))
    img += (np.asarray(beams, np.float32) / 255.0)[..., None] * np.array([20, 16, 8], np.float32) * 0.9
    # star lattice
    pat = Image.new('L', (BW * 2, BH * 2), 0)
    dp = ImageDraw.Draw(pat)
    R = 110 * 2
    for cy in range(-R, BH * 2 + R, 2 * R):
        for cx in range(-R, BW * 2 + R, 2 * R):
            star8(dp, cx, cy, R, 3)
            dp.ellipse([cx - R * 0.36, cy - R * 0.36, cx + R * 0.36, cy + R * 0.36], outline=255, width=2)
            star8(dp, cx + R, cy + R, R * 0.5, 2)
    pat = pat.resize((BW, BH), Image.LANCZOS)
    img += (np.asarray(pat, np.float32) / 255.0)[..., None] * np.array(GOLD, np.float32) * 0.075
    # vignette
    rr = np.sqrt(xx ** 2 + ((yy * 2 - 1) ** 2) * 0.62) / 1.15
    vig = 1 - 0.62 * np.clip(rr, 0, 1.4) ** 2.3
    img *= vig[..., None]
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))

def build_mandala(S=1200):
    c = S / 2
    m = Image.new('L', (S, S), 0)
    d = ImageDraw.Draw(m)
    for r in (120, 250, 400, 560):
        d.ellipse([c - r, c - r, c + r, c + r], outline=255, width=3)
    d.ellipse([c - 592, c - 592, c + 592, c + 592], outline=255, width=2)
    pts = []
    for k in range(32):
        a = 2 * math.pi * k / 32 - math.pi / 2
        r = 560 if k % 2 == 0 else 430
        pts.append((c + r * math.cos(a), c + r * math.sin(a)))
    d.line(pts + [pts[0]], fill=255, width=3)
    star8(d, c, c, 330, 3)
    for k in range(8):
        a = k * math.pi / 4
        x, y = c + 120 * math.cos(a), c + 120 * math.sin(a)
        d.ellipse([x - 120, y - 120, x + 120, y + 120], outline=255, width=2)
    for k in range(24):
        a = k * math.pi / 12
        d.line([(c + 250 * math.cos(a), c + 250 * math.sin(a)), (c + 400 * math.cos(a), c + 400 * math.sin(a))], fill=255, width=2)
    return m

def soft_dot(r):
    n = 2 * r + 1
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    s = r / 2.2
    return np.exp(-(xx ** 2 + yy ** 2) / (2 * s * s)).astype(np.float32)

def build_ornament(width=520, height=64, scale=3):
    S = scale
    im = Image.new('L', (width * S, height * S), 0)
    d = ImageDraw.Draw(im)
    cx, cy = width * S / 2, height * S / 2
    for sgn in (-1, 1):
        for i in range(160 * S):
            x0 = cx + sgn * (34 * S + i * 1.0)
            fade = 1 - i / (160 * S)
            d.line([(x0, cy), (x0 + sgn, cy)], fill=int(255 * fade ** 0.8), width=2 * S // 2)
        d.ellipse([cx + sgn * 205 * S - 3 * S, cy - 3 * S, cx + sgn * 205 * S + 3 * S, cy + 3 * S], fill=140)
    star8(d, cx, cy, 20 * S, 2 * S)
    d.ellipse([cx - 6 * S, cy - 6 * S, cx + 6 * S, cy + 6 * S], fill=255)
    im = im.resize((width, height), Image.LANCZOS)
    return colorize(im, GOLD, 0.95)

# ------------------------------------------------------------------ scene state
class Scene:
    def __init__(self):
        self.bg = build_bg()
        self.mandala = build_mandala()
        self.rng = np.random.default_rng(7)
        n = 72
        r = self.rng
        self.px = r.uniform(0, W, n); self.py = r.uniform(0, H, n)
        self.psp = r.uniform(14, 46, n); self.pph = r.uniform(0, 6.28, n)
        self.pal = r.uniform(0.35, 0.9, n); self.psw = r.uniform(8, 28, n)
        self.pk = r.choice([0, 1, 2], n, p=[0.5, 0.35, 0.15])
        self.dots = [soft_dot(4), soft_dot(7), soft_dot(11)]
        self.bokeh = [(r.uniform(0, W), r.uniform(0, H), r.uniform(70, 150), r.uniform(10, 24), r.uniform(0, 6.28), r.uniform(0.05, 0.09)) for _ in range(7)]
        self.bokeh_sprites = {}
        self.grain = [np.random.default_rng(100 + i).integers(-2, 3, (H, W, 1), dtype=np.int8) for i in range(6)]
        self.orn = to_premult(build_ornament())
        # top tag
        tt, _ = parse_line("{حكايات} {عربية} {نادرة}")
        self.tag = render_line(tt, 46)
        self.cards = self.build_cards()

    def build_cards(self):
        out = []
        for ci, (t0, t1, kind, lines) in enumerate(CARDS):
            base = 128 if kind == 'hook' else 100
            parsed = [parse_line(s) for s in lines]
            maxw = max(line_metrics(t, base)[0] for t, _ in parsed)
            size = max(70, base * min(1.0, 900.0 / maxw))
            lh = size * 1.55
            n = len(parsed)
            cy0 = 900 - (n - 1) * lh / 2
            L = []
            for i, (toks, jit) in enumerate(parsed):
                L.append(dict(P=render_line(toks, size), cy=cy0 + i * lh, jit=jit))
            out.append(dict(t0=t0, t1=t1, kind=kind, lines=L, n=n,
                            rv=(TL_REVEALS[ci] if TL_REVEALS else None),
                            div_cy=cy0 + (n - 1) * lh + size * 0.95 + 34))
        return out

    def bokeh_sprite(self, r):
        r = int(r)
        if r not in self.bokeh_sprites:
            self.bokeh_sprites[r] = soft_dot(r)
        return self.bokeh_sprites[r]

    # -------------------------------------------------------------- frame
    def frame(self, t, idx):
        z = 1.0 + 0.085 * ease_in_out(t / T_END)
        rw, rh = W / z, H / z
        shake = 12 * math.exp(-t * 9) * math.sin(70 * t)
        cx = BW / 2 + 14 * math.sin(t * 0.21) + shake
        cy = BH / 2 + 18 * math.sin(t * 0.17 + 1.0)
        box = (cx - rw / 2, cy - rh / 2, cx + rw / 2, cy + rh / 2)
        fr = np.array(self.bg.resize((W, H), Image.BILINEAR, box=box), dtype=np.uint8)
        # mandala (slow turn, breathing strength)
        rot = self.mandala.rotate(t * 2.6, resample=Image.BICUBIC)
        m = np.asarray(rot, np.float32) / 255.0
        add_mask(fr, m, W / 2, 900, GOLD, 0.092 + 0.015 * math.sin(t * 0.8))
        # bokeh
        for (x, y, r, sp, ph, al) in self.bokeh:
            yy = (y - sp * t) % (H + 2 * r) - r
            xx = x + 30 * math.sin(0.15 * t + ph)
            add_mask(fr, self.bokeh_sprite(r), xx, yy, WARM, al * (0.7 + 0.3 * math.sin(0.5 * t + ph)))
        # dust
        for i in range(len(self.px)):
            yy = (self.py[i] - self.psp[i] * t) % (H + 40) - 20
            xx = self.px[i] + self.psw[i] * math.sin(0.6 * t + self.pph[i])
            a = self.pal[i] * (0.65 + 0.35 * math.sin(1.7 * t + self.pph[i] * 3))
            add_mask(fr, self.dots[self.pk[i]], xx, yy, GOLD, a)
        # top tag
        draw_layer(fr, self.tag, W / 2, 205, 0.85)
        # cards
        self.draw_cards(fr, t)
        # grain (anti banding)
        g = self.grain[idx % 6]
        fr = np.clip(fr.astype(np.int16) + g, 0, 255).astype(np.uint8)
        return fr

    def draw_cards(self, fr, t):
        for c in self.cards:
            if t < c['t0'] or t >= c['t1']:
                continue
            last = c['t1'] >= T_END - 1e-6
            fo, yo = 1.0, 0.0
            if not last and t > c['t1'] - 0.28:
                fo = max(0.0, (c['t1'] - t) / 0.28)
                yo = -(1 - fo) * 22
            stag = 0.12 if c['kind'] == 'hook' else 0.26
            for i, L in enumerate(c['lines']):
                ts = c['rv'][i] if (c['rv'] and c['kind'] != 'hook') else c['t0'] + i * stag
                hook0 = (c['kind'] == 'hook')   # hook lines are already visible on the very first frame
                if t < ts and not hook0:
                    continue
                e = ease_out_cubic((t - ts) / 0.5)
                a = (0.7 + 0.3 * e) if hook0 else e
                dy = (1 - e) * 46
                sc = 1.0 + (0.16 * (1 - e) if c['kind'] == 'hook' else 0.0)
                dx = 0.0
                if L['jit'] and e > 0.95:
                    dx = 2.6 * math.sin(t * 41) + 1.6 * math.sin(t * 97)
                draw_layer(fr, L['P'], W / 2 + dx, L['cy'] + dy + yo, a * fo, sc)
            if c['n'] >= 2 and c['kind'] != 'hook' and not last:
                te = (c['rv'][-1] if c['rv'] else c['t0'] + (c['n'] - 1) * 0.26) + 0.30
                a = ease_out_cubic((t - te) / 0.45) * 0.85
                draw_layer(fr, self.orn, W / 2, c['div_cy'] + yo, a * fo)

# ------------------------------------------------------------------ main
def main():
    mode = sys.argv[1]
    sc = Scene()
    if mode == 'preview':
        outdir = sys.argv[2]
        os.makedirs(outdir, exist_ok=True)
        for ts in sys.argv[3:]:
            t = float(ts)
            fr = sc.frame(t, int(t * FPS))
            Image.fromarray(fr).save(os.path.join(outdir, 'f_%05.2f.png' % t))
            print('saved', t)
        return
    if mode == 'segment':
        # video-only piece: frames [s, e) -> OUT.mp4 (written under a temp name, renamed when ffmpeg exits 0)
        out, s, e = sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
        tmp = out[:-4] + '.part.mp4'
        cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
               '-an', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18', '-pix_fmt', 'yuv420p', '-profile:v', 'high',
               '-g', '60', '-r', str(FPS), tmp]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for i in range(s, e):
            p.stdin.write(sc.frame(i / FPS, i).tobytes())
        p.stdin.close()
        rc = p.wait()
        if rc == 0:
            os.replace(tmp, out)
        print('segment', s, e, 'exit', rc, flush=True)
        sys.exit(rc)
    raise SystemExit('unknown mode')

if __name__ == '__main__':
    main()
