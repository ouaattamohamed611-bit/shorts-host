#!/usr/bin/env python3
"""Mon Parfum Instagram reel renderer (1080x1920, 30 fps): perfume photo on a white card over a dark
gold-lit background, Arabic lines revealed in time with the voice-over, original ambient music.

usage (STORY=story.json TIMELINE=timeline.json in the environment):
  make_reel.py preview OUTDIR t1 t2 ...        -> PNG frames at those times
  make_reel.py segment OUT.mp4 FRAME0 FRAME1    -> video-only piece [FRAME0, FRAME1)
  make_reel.py music OUT.wav                    -> 48 kHz stereo music bed, as long as the timeline
STORY cards: {"img": "name" | ["name", ...], "lines": [...], "say": "...", "kind": "hook"|""|"cta"}
Pictures: assets/parfums/<name>.jpg in this repo.  {word} in a line = gold.
"""
import sys, os, json, math, subprocess, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1080, 1920, 30
HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(os.path.dirname(HERE), 'assets', 'parfums')
FONT_B = '/usr/share/fonts/truetype/freefont/FreeSerifBold.ttf'
GOLD = (232, 190, 110)
GOLD_HI = (250, 214, 140)
WHITE = (246, 242, 234)
HANDLE = '@mon._parfum_'
BRAND = 'MON PARFUM'

STORY = json.load(open(os.environ['STORY'], encoding='utf-8'))
CARDS = STORY['cards']
TL = json.load(open(os.environ['TIMELINE'])) if os.environ.get('TIMELINE') else None
N = len(CARDS)
if TL:
    T_END = TL['total']
    STARTS = TL['starts'] + [T_END]
    REVEALS = TL['reveals']
else:                                   # layout check without a voice track: 3.5 s per card
    T_END = 3.5 * N
    STARTS = [3.5 * i for i in range(N)] + [T_END]
    REVEALS = [[STARTS[i] + 0.6 * k for k in range(len(c['lines']))] for i, c in enumerate(CARDS)]

# panel (the white card holding the photo)
PX0, PY0, PW, PH = 110, 300, 860, 900
RADIUS = 46
TEXT_Y = 1290           # first text line centre
LINE_STEP = 118
TEXT_MAX_W = 840        # keeps clear of the Reels buttons on the right


def clamp01(x):
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def ease_out(x):
    x = clamp01(x)
    return 1 - (1 - x) ** 3


def smooth(x):
    x = clamp01(x)
    return x * x * (3 - 2 * x)


_fonts = {}


def font(size):
    size = int(round(size))
    if size not in _fonts:
        _fonts[size] = ImageFont.truetype(FONT_B, size, layout_engine=ImageFont.Layout.RAQM)
    return _fonts[size]


def is_arabic(s):
    return any('؀' <= ch <= 'ۿ' for ch in s)


# ------------------------------------------------------------------ background (static)
def build_bg():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    top = np.array([22, 17, 13], np.float32)
    bot = np.array([8, 6, 5], np.float32)
    g = (y / H)[..., None]
    img = top * (1 - g) + bot * g
    # warm glow behind the panel and a softer one behind the text
    for (cx, cy, r, s) in ((540, 760, 720, 46.0), (540, 1350, 620, 16.0)):
        d = np.sqrt((x - cx) ** 2 + (y - cy) ** 2) / r
        glow = np.clip(1 - d, 0, 1) ** 2.2
        img += glow[..., None] * np.array([s * 1.0, s * 0.72, s * 0.38], np.float32)
    # fine grain so the gradient does not band
    rng = np.random.default_rng(3)
    img += rng.normal(0, 1.4, (H, W, 1)).astype(np.float32)
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), 'RGB').convert('RGBA')
    d = ImageDraw.Draw(im)
    # brand line at the top
    f = ImageFont.truetype(FONT_B, 44)
    spaced = '  '.join(BRAND)
    tw = d.textlength(spaced, font=f)
    d.text(((W - tw) / 2, 168), spaced, font=f, fill=GOLD)
    for x0, x1 in ((W / 2 - tw / 2 - 130, W / 2 - tw / 2 - 30), (W / 2 + tw / 2 + 30, W / 2 + tw / 2 + 130)):
        d.line([(x0, 196), (x1, 196)], fill=GOLD, width=2)
    # panel shadow + gold rim
    sh = Image.new('L', (W, H), 0)
    ImageDraw.Draw(sh).rounded_rectangle([PX0 + 6, PY0 + 22, PX0 + PW + 6, PY0 + PH + 22], RADIUS, fill=210)
    sh = sh.filter(ImageFilter.GaussianBlur(26))
    black = Image.new('RGBA', (W, H), (0, 0, 0, 255))
    black.putalpha(sh)
    im = Image.alpha_composite(im, black)
    rim = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(rim).rounded_rectangle([PX0 - 4, PY0 - 4, PX0 + PW + 4, PY0 + PH + 4], RADIUS + 4, fill=GOLD + (255,))
    im = Image.alpha_composite(im, rim)
    return im


PANEL_MASK = Image.new('L', (PW, PH), 0)
ImageDraw.Draw(PANEL_MASK).rounded_rectangle([0, 0, PW - 1, PH - 1], RADIUS, fill=255)

_photos = {}


def photo(name):
    if name not in _photos:
        im = Image.open(os.path.join(ASSETS, name + '.jpg')).convert('RGB')
        # fit inside the panel with a margin, on white
        m = 40
        s = min((PW - 2 * m) / im.width, (PH - 2 * m) / im.height)
        im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)
        canvas = Image.new('RGB', (PW, PH), (255, 255, 255))
        canvas.paste(im, ((PW - im.width) // 2, (PH - im.height) // 2))
        _photos[name] = canvas
    return _photos[name]


def panel_at(name, zoom):
    base = photo(name)
    if zoom <= 1.0005:
        return base
    w, h = int(PW * zoom), int(PH * zoom)
    big = base.resize((w, h), Image.BILINEAR)
    l, t = (w - PW) // 2, (h - PH) // 2
    return big.crop((l, t, l + PW, t + PH))


def card_images(c):
    v = c['img']
    return v if isinstance(v, list) else [v]


# ------------------------------------------------------------------ text lines
def parse_line(s):
    toks, gold = [], False
    for w in s.split(' '):
        if '{' in w:
            gold = True
            w = w.replace('{', '')
        g = gold
        if '}' in w:
            gold = False
            w = w.replace('}', '')
        if w:
            toks.append([w, g])
    # consecutive Latin words read left to right as one run
    out = []
    for w, g in toks:
        if out and not is_arabic(w) and not is_arabic(out[-1][0]) and out[-1][1] == g \
                and not w[:1].isdigit() and not out[-1][0][:1].isdigit():
            out[-1][0] += ' ' + w
        else:
            out.append([w, g])
    return out


def wlen(f, s):
    if is_arabic(s):
        return f.getlength(s, direction='rtl', language='ar')
    return f.getlength(s)


def render_line(s, size):
    toks = parse_line(s)
    while True:
        f = font(size)
        space = wlen(f, ' ') + size * 0.12
        ws = [wlen(f, w) for w, _ in toks]
        total = sum(ws) + space * (len(toks) - 1)
        if total <= TEXT_MAX_W or size <= 44:
            break
        size -= 3
    asc, desc = f.getmetrics()
    pad = 60
    w, h = int(total + 2 * pad), int(asc + desc + 2 * pad)
    txt = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    mask = Image.new('L', (w, h), 0)
    gmask = Image.new('L', (w, h), 0)
    dt, dm, dg = ImageDraw.Draw(txt), ImageDraw.Draw(mask), ImageDraw.Draw(gmask)
    xr = pad + total
    for (word, g), wd in zip(toks, ws):
        x = xr - wd
        kw = dict(font=f, direction='rtl', language='ar') if is_arabic(word) else dict(font=f)
        dt.text((x, pad), word, fill=(GOLD_HI if g else WHITE), **kw)
        dm.text((x, pad), word, fill=255, **kw)
        if g:
            dg.text((x, pad), word, fill=255, **kw)
        xr -= wd + space
    layer = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    sh = Image.new('L', (w, h), 0)
    sh.paste(mask.filter(ImageFilter.GaussianBlur(9)), (0, 7))
    blk = Image.new('RGBA', (w, h), (0, 0, 0, 255)); blk.putalpha(sh.point(lambda v: int(v * 0.8)))
    layer = Image.alpha_composite(layer, blk)
    glow = Image.new('RGBA', (w, h), (255, 180, 80, 255)); glow.putalpha(gmask.filter(ImageFilter.GaussianBlur(16)).point(lambda v: int(v * 0.55)))
    layer = Image.alpha_composite(layer, glow)
    return Image.alpha_composite(layer, txt)


_lines = {}


def line_img(ci, k):
    key = (ci, k)
    if key not in _lines:
        size = 92 if CARDS[ci].get('kind') == 'hook' else 80
        _lines[key] = render_line(CARDS[ci]['lines'][k], size)
    return _lines[key]


def with_opacity(im, o):
    if o >= 0.999:
        return im
    out = im.copy()
    out.putalpha(im.getchannel('A').point(lambda v: int(v * o)))
    return out


_handle = None


def handle_img():
    global _handle
    if _handle is None:
        f = ImageFont.truetype(FONT_B, 58)
        w = int(f.getlength(HANDLE)) + 40
        im = Image.new('RGBA', (w, 100), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((20, 14), HANDLE, font=f, fill=GOLD_HI)
        _handle = im
    return _handle


# ------------------------------------------------------------------ frame
BG = None


def card_at(t):
    for i in range(N):
        if STARTS[i] <= t < STARTS[i + 1]:
            return i
    return N - 1


def image_at(ci, t):
    """(name, zoom, previous name or None, crossfade 0..1) for card ci at time t"""
    imgs = card_images(CARDS[ci])
    s, e = STARTS[ci], STARTS[ci + 1]
    n = len(imgs)
    seg = (e - s) / n
    j = min(n - 1, int((t - s) / seg)) if seg > 0 else 0
    t0 = s + j * seg
    zoom = 1.0 + 0.06 * smooth((t - t0) / max(seg, 0.1))
    if j > 0:
        prev = imgs[j - 1]
    elif ci > 0:
        prev = card_images(CARDS[ci - 1])[-1]
    else:
        prev = None
    xf = clamp01((t - t0) / 0.30)
    if prev == imgs[j]:
        prev = None
    return imgs[j], zoom, prev, xf


def frame(t):
    global BG
    if BG is None:
        BG = build_bg()
    fr = BG.copy()
    ci = card_at(t)
    name, zoom, prev, xf = image_at(ci, t)
    pan = panel_at(name, zoom)
    if prev is not None and xf < 1:
        pan = Image.blend(panel_at(prev, 1.06), pan, smooth(xf))
    fr.paste(pan, (PX0, PY0), PANEL_MASK)
    # text of the current card (fades out just before the next card)
    c = CARDS[ci]
    out_o = 1.0 if ci == N - 1 else clamp01((STARTS[ci + 1] - t) / 0.15)
    for k in range(len(c['lines'])):
        r = REVEALS[ci][k]
        a = ease_out((t - r) / 0.35)
        if a <= 0:
            continue
        li = with_opacity(line_img(ci, k), a * out_o)
        cy = TEXT_Y + k * LINE_STEP + int(26 * (1 - a))
        fr.alpha_composite(li, (int(W / 2 - li.width / 2), int(cy - li.height / 2)))
    if c.get('kind') == 'cta':
        a = ease_out((t - (REVEALS[ci][-1] + 0.4)) / 0.4)
        if a > 0:
            hi = with_opacity(handle_img(), a)
            y = TEXT_Y + len(c['lines']) * LINE_STEP + 10
            fr.alpha_composite(hi, (int(W / 2 - hi.width / 2), int(y - 50)))
    # last 0.6 s: fade to black
    end = clamp01((T_END - t) / 0.6)
    if end < 1:
        fr = Image.blend(Image.new('RGBA', (W, H), (0, 0, 0, 255)), fr, end)
    return fr.convert('RGB')


# ------------------------------------------------------------------ music
def music(out_path):
    SR = 48000
    n = int(SR * (T_END + 0.2))
    t = np.arange(n) / SR
    rng = np.random.default_rng(7)

    def note(m):
        return 440.0 * 2 ** ((m - 69) / 12)

    # slow warm chords, 4 s each: Dm9 - Bbmaj7 - Fmaj7 - C6
    chords = [[50, 57, 60, 64, 65], [46, 53, 57, 62, 65], [41, 53, 57, 60, 64], [48, 55, 60, 64, 69]]
    pad = np.zeros(n)
    L = 4.0
    for k in range(int(T_END / L) + 2):
        ch = chords[k % 4]
        s0 = k * L
        i0, i1 = int(max(0, s0 - 0.8) * SR), min(n, int((s0 + L + 0.8) * SR))
        if i0 >= n:
            break
        tt = t[i0:i1] - s0
        env = np.clip((tt + 0.8) / 1.6, 0, 1) * np.clip((L + 0.8 - tt) / 1.6, 0, 1)
        for m in ch:
            f = note(m)
            ph = rng.uniform(0, 2 * np.pi)
            v = np.sin(2 * np.pi * f * tt + ph) + 0.35 * np.sin(2 * np.pi * 2 * f * tt + ph) * 0.5
            v *= 1 + 0.003 * np.sin(2 * np.pi * 0.2 * tt)
            pad[i0:i1] += v * env * 0.06
    # soft bell plucks on the chord tones, 2 per bar
    bell = np.zeros(n)
    for k in range(int(T_END / 2.0) + 1):
        s0 = k * 2.0 + 0.5
        ch = chords[int(s0 // L) % 4]
        f = note(ch[(k * 3) % len(ch)] + 12)
        i0, i1 = int(s0 * SR), min(n, int((s0 + 2.5) * SR))
        if i0 >= n:
            break
        tt = t[i0:i1] - s0
        bell[i0:i1] += (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(2 * np.pi * 2.76 * f * tt) * np.exp(-tt * 6)) * np.exp(-tt * 2.2) * 0.07
    sub = np.zeros(n)
    for k in range(int(T_END / L) + 2):
        s0 = k * L
        i0, i1 = int(s0 * SR), min(n, int((s0 + L) * SR))
        if i0 >= n:
            break
        tt = t[i0:i1] - s0
        sub[i0:i1] += np.sin(2 * np.pi * note(chords[k % 4][0] - 12) * tt) * np.clip(tt / 0.3, 0, 1) * np.clip((L - tt) / 0.3, 0, 1) * 0.08
    mono = pad + sub
    left = mono + bell * 0.8
    right = mono + np.roll(bell, int(0.012 * SR))
    fade = np.clip(t / 1.0, 0, 1) * np.clip((T_END - t) / 1.2, 0, 1)
    st = np.stack([left * fade, right * fade], 1)
    st /= max(1e-9, np.abs(st).max()) / 0.27
    with wave.open(out_path, 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((st * 32767).astype('<i2').tobytes())


def main():
    mode = sys.argv[1]
    if mode == 'preview':
        os.makedirs(sys.argv[2], exist_ok=True)
        for ts in sys.argv[3:]:
            frame(float(ts)).save(os.path.join(sys.argv[2], 'f_%s.png' % ts))
    elif mode == 'segment':
        out, f0, f1 = sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
        tmp = out[:-4] + '.part.mp4'
        cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS),
               '-i', '-', '-an', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18', '-pix_fmt', 'yuv420p',
               '-profile:v', 'high', '-g', '60', tmp]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for i in range(f0, f1):
            p.stdin.write(frame(i / FPS).tobytes())
        p.stdin.close()
        if p.wait() != 0:
            raise SystemExit('ffmpeg failed')
        os.replace(tmp, out)
    elif mode == 'music':
        music(sys.argv[2])


if __name__ == '__main__':
    main()
