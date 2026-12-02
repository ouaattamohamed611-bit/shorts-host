#!/usr/bin/env python3
"""One TTS clip per card -> one voice track with tight, chosen gaps + the timeline that drives
video, music and ducking.

usage: python3 -I assemble_voice.py STORY.json CLIPS_DIR OUT_VOICE.wav OUT_TIMELINE.json
CLIPS_DIR holds c01.<ext> ... cNN.<ext> (any format ffmpeg reads), one per card, in card order.
Exit code 3 when the finished video would be longer than MAX_TOTAL seconds (shorten the script).
"""
import sys, os, glob, json, subprocess, wave
import numpy as np

STORY, CLIPS, OUT_WAV, OUT_JSON = sys.argv[1:5]
SR = 48000
MAX_TOTAL = 58.5
story = json.load(open(STORY, encoding='utf-8'))
cards = story['cards']
N = len(cards)
climax = story.get('climax')                    # [first, last] card numbers (1-based), or null

def load(path):
    p = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ar', str(SR), '-ac', '1', '-f', 's16le', '-'],
                       capture_output=True, check=True)
    return np.frombuffer(p.stdout, dtype='<i2').astype(np.float64) / 32768.0

def runs_of(mask, hop=0.01):
    out, i = [], 0
    while i < len(mask):
        if mask[i]:
            j = i
            while j < len(mask) and mask[j]:
                j += 1
            out.append((i * hop, j * hop)); i = j
        else:
            i += 1
    return out

def merge(rs, gap):
    m = []
    for a, b in rs:
        if m and a - m[-1][1] < gap:
            m[-1] = (m[-1][0], b)
        else:
            m.append((a, b))
    return m

clips, raw, pauses = [], [], []
hop = SR // 100
for i in range(N):
    fs = sorted(glob.glob(os.path.join(CLIPS, 'c%02d.*' % (i + 1))))
    if not fs:
        raise SystemExit('missing clip for card %d' % (i + 1))
    x = load(fs[0])
    nf = len(x) // hop
    db = 20 * np.log10(np.sqrt((x[:nf * hop].reshape(nf, hop) ** 2).mean(axis=1)) + 1e-12)
    act = db > max(-50.0, db.max() - 45.0)
    fine = merge(runs_of(act), 0.10)
    if not fine:
        raise SystemExit('clip %d is silent' % (i + 1))
    a, b = fine[0][0], fine[-1][1]
    # level every card to the same speech loudness (RMS over the active frames)
    lo, hi = int(a * SR), int(b * SR)
    seg = x[lo:hi]
    rms = 20 * np.log10(np.sqrt((seg ** 2).mean()) + 1e-12)
    g = 10 ** (float(np.clip(-21.0 - rms, -12, 12)) / 20)
    x = x * g
    pk = np.abs(x[lo:hi]).max()
    if pk > 0.95:
        x = x * (0.95 / pk)
    clips.append(x); raw.append((a, b))
    pauses.append([(fine[k][1], fine[k + 1][0]) for k in range(len(fine) - 1) if fine[k + 1][0] - fine[k][1] >= 0.25])

PAD_HEAD, PAD_TAIL, FADE = 0.05, 0.06, 0.006
LEAD, CARD_LEAD, TAIL = 0.15, 0.10, 1.10

def gap_after(i):                               # silence after card i (0-based), i < N-1
    if i == 0:
        return 0.60
    if climax and (i + 1 == climax[0] - 1 or i == climax[1] - 1):
        return 0.55
    if i + 1 == N - 1:
        return 0.55
    return 0.40

s_new, e_new, t = [], [], LEAD
for i, (a, b) in enumerate(raw):
    s_new.append(t); e_new.append(t + (b - a))
    if i < N - 1:
        t = e_new[-1] + gap_after(i)
TOTAL = e_new[-1] + TAIL
if TOTAL > MAX_TOTAL:
    print('TOO LONG: %.1fs (max %.1fs) - shorten the narration' % (TOTAL, MAX_TOTAL))
    sys.exit(3)

out = np.zeros(int(round(TOTAL * SR)) + 1)
for i, (a, b) in enumerate(raw):
    x = clips[i]
    ra, rb = max(0.0, a - PAD_HEAD), min(len(x) / SR, b + PAD_TAIL)
    seg = x[int(round(ra * SR)):int(round(rb * SR))].copy()
    nfd = int(FADE * SR)
    seg[:nfd] *= np.linspace(0, 1, nfd)
    seg[-nfd:] *= np.linspace(1, 0, nfd)
    p0 = int(round((s_new[i] - (a - ra)) * SR))
    out[p0:p0 + len(seg)] += seg
out = out[:int(round(TOTAL * SR))]
pcm = (np.clip(out, -1, 1) * 32767).astype('<i2')
with wave.open(OUT_WAV, 'wb') as wo:
    wo.setnchannels(1); wo.setsampwidth(2); wo.setframerate(SR)
    wo.writeframes(pcm.tobytes())

def letters(s):
    s = s.replace('~', '').replace('{', '').replace('}', '')
    return sum(1 for ch in s if 'ء' <= ch <= 'ي')

SNAP = 0.35
def raw_time(ci, f):
    a, b = raw[ci]
    ps = pauses[ci]
    D = (b - a) - sum(pb - pa for pa, pb in ps)
    xs, acc = f * D, 0.0
    for (pa, pb) in ps:
        pos = (pa - a) - acc
        if xs > pos - SNAP:
            if xs < pos + SNAP:
                xs = pos
            acc += pb - pa
        else:
            break
    return a + xs + acc

starts = [0.0] + [max(0.0, s_new[i] - CARD_LEAD) for i in range(1, N)]
reveals = []
for ci, c in enumerate(cards):
    lines = c['lines']
    wts = [max(1, letters(s)) for s in lines]
    tot = float(sum(wts))
    rv, cum = [starts[ci]], 0.0
    for k in range(1, len(lines)):
        cum += wts[k - 1]
        r = s_new[ci] + (raw_time(ci, cum / tot) - raw[ci][0]) - 0.15
        r = max(r, rv[-1] + 0.30)
        r = min(r, e_new[ci] - 0.40)
        rv.append(max(r, rv[-1] + 0.20))
    reveals.append([round(v, 3) for v in rv])

if climax:
    hb = [starts[climax[0] - 1], starts[climax[1]] if climax[1] < N else TOTAL - TAIL]
else:
    hb = [0.0, 0.0]
tl = dict(total=round(TOTAL, 3), starts=[round(v, 3) for v in starts],
          speech=[[round(s_new[i], 3), round(e_new[i], 3)] for i in range(N)],
          reveals=reveals, hb=[round(v, 3) for v in hb])
with open(OUT_JSON, 'w') as f:
    json.dump(tl, f, indent=1)
print('cards %d  total %.2fs (%d frames @30)  voice %.1fs' % (N, TOTAL, int(round(TOTAL * 30)), sum(e - s for s, e in zip(s_new, e_new))))
