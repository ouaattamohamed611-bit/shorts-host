#!/usr/bin/env python3
"""Original soundtrack: D drone + oud-like plucks in maqam Hijaz + heartbeat in the tense part.
usage: make_audio.py OUT.wav
"""
import sys, os, json, math, wave
import numpy as np

SR = 48000
T = 41.6
CARD_STARTS = [0.0, 2.6, 4.8, 8.4, 11.0, 14.0, 16.2, 18.6, 22.4, 25.4, 28.0, 31.4, 35.0, 38.4]
HB0, HB1 = 18.6, 25.4          # heartbeat window = the fear + confinement cards
if os.environ.get('TIMELINE'):  # voice-over timeline drives the music
    with open(os.environ['TIMELINE']) as _f:
        _tl = json.load(_f)
    T = _tl['total']; CARD_STARTS = _tl['starts']; HB0, HB1 = _tl['hb']
N = int(SR * T)
rng = np.random.default_rng(11)

PHRASES = [
    [(0.0, 'D3'), (0.9, 'A3'), (1.6, 'D4')],
    [(0.0, 'Eb4'), (0.55, 'D4'), (1.1, 'Eb4')],
    [(0.0, 'F#4'), (0.6, 'G4'), (1.2, 'F#4'), (1.8, 'Eb4'), (2.5, 'D4')],
    [(0.0, 'D4'), (0.7, 'A4'), (1.3, 'G4'), (1.9, 'F#4')],
    [(0.0, 'G4'), (0.7, 'A4'), (1.3, 'Bb4'), (1.9, 'A4'), (2.4, 'G4')],
    [(0.0, 'F#4'), (0.6, 'G4'), (1.3, 'F#4')],
    [(0.0, 'Eb4'), (0.6, 'F#4'), (1.2, 'Eb4'), (1.8, 'D4')],
    [(0.0, 'Eb4'), (0.5, 'Eb4'), (1.0, 'D4'), (1.8, 'Eb4'), (2.4, 'F#4'), (3.0, 'Eb4')],
    [(0.0, 'D4'), (1.2, 'A3'), (2.1, 'D3')],
    [(0.0, 'D4'), (0.6, 'F#4'), (1.2, 'A4'), (1.8, 'D5')],
    [(0.0, 'C5'), (0.7, 'Bb4'), (1.3, 'A4'), (1.9, 'G4'), (2.5, 'F#4')],
    [(0.0, 'G4'), (0.6, 'A4'), (1.2, 'Bb4'), (1.8, 'A4'), (2.4, 'G4'), (3.0, 'A4')],
    [(0.0, 'A4'), (0.6, 'Bb4'), (1.2, 'C5'), (2.0, 'D5')],
    [(0.0, 'D5'), (1.0, 'A4'), (1.8, 'D4'), (2.4, 'D3')],
]

NOTE = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}
def freq(name):
    acc, i = 0, 1
    if name[i] == 'b': acc, i = -1, i + 1
    elif name[i] == '#': acc, i = 1, i + 1
    midi = 12 * (int(name[i:]) + 1) + NOTE[name[0]] + acc
    return 440.0 * 2 ** ((midi - 69) / 12)

def lp(x, fc, order=2):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X *= 1 / np.sqrt(1 + (f / fc) ** (2 * order))
    return np.fft.irfft(X, len(x))

def hp(x, fc, order=2):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    r = (f / fc) ** order
    X *= r / np.sqrt(1 + r ** 2)
    return np.fft.irfft(X, len(x))

t = np.arange(N) / SR

# ---- pad / drone on D (open fifth + octave), slow breathing
pad = np.zeros(N)
for f0, amp in ((73.416, 0.6), (110.0, 0.75), (146.83, 0.8), (220.0, 0.4)):
    for det in (-0.0018, 0.0, 0.0018):
        ph = rng.uniform(0, 2 * np.pi)
        for h in range(1, 7):
            pad += amp * (1 / h ** 1.6) * np.sin(2 * np.pi * f0 * h * (1 + det) * t + ph * h)
pad *= 0.80 + 0.20 * np.sin(2 * np.pi * t / 9.0 + 1.0)
pad *= np.minimum(1.0, t / 2.5)
pad = lp(pad, 1300)
pad *= 0.10 / np.max(np.abs(pad))

# ---- Karplus-Strong plucks (oud-ish)
def pluck(f, t60=2.2):
    Nd = max(2, int(round(SR / f - 0.5)))
    n = int(3.4 * SR)
    r = np.random.default_rng(int(f * 10) % 100000)
    init = np.convolve(r.uniform(-1, 1, Nd), [0.3, 0.4, 0.3], mode='same')
    init -= init.mean()
    y = np.zeros(n + 1)
    y[1:Nd + 1] = init[:Nd]
    decay = math.exp(-6.9 / (f * t60))
    for s in range(Nd, n, Nd):
        e = min(s + Nd, n)
        m = e - s
        y[s + 1:e + 1] = decay * 0.5 * (y[(s - Nd) + 1:(s - Nd) + 1 + m] + y[(s - Nd):(s - Nd) + m])
    out = y[1:]
    out = out / np.max(np.abs(out))
    fi = int(0.002 * SR)
    out[:fi] *= np.linspace(0, 1, fi)
    fo = int(0.35 * SR)
    out[-fo:] *= np.linspace(1, 0, fo)
    return out

L = np.zeros(N); R = np.zeros(N)
def place(sig, t0, pan=0.0, gain=1.0):
    i0 = int(t0 * SR)
    if i0 >= N: return
    i1 = min(N, i0 + len(sig))
    seg = sig[:i1 - i0] * gain
    l = math.cos((pan + 1) * math.pi / 4); r = math.sin((pan + 1) * math.pi / 4)
    L[i0:i1] += seg * l; R[i0:i1] += seg * r

def phrase_for(ci, nc):
    if ci == 0:
        return PHRASES[0]
    if ci == nc - 1:
        return PHRASES[-1]
    return PHRASES[1 + (ci - 1) % (len(PHRASES) - 2)]

cache = {}
for ci in range(len(CARD_STARTS)):
    ph = phrase_for(ci, len(CARD_STARTS))
    for k, (off, name) in enumerate(ph):
        if name not in cache:
            cache[name] = pluck(freq(name))
        vel = 0.95 if k == 0 else 0.70 + 0.12 * rng.random()
        if freq(name) < 200: vel *= 0.85
        place(cache[name], CARD_STARTS[ci] + off + rng.uniform(-0.012, 0.012), rng.uniform(-0.3, 0.3), 0.33 * vel)

# ---- impact at the hook
tb = np.arange(int(1.8 * SR)) / SR
phase = 2 * np.pi * (36 * tb + 62 * (1 - np.exp(-6 * tb)) / 6)
boom = np.sin(phase) * np.exp(-tb * 2.3)
nz = lp(np.random.default_rng(5).normal(0, 1, len(tb)), 600) * np.exp(-tb * 9)
boom = boom + 0.35 * nz / np.max(np.abs(nz))
place(boom, 0.0, 0.0, 0.55)

# ---- heartbeat during the fear / confinement section (HB0 - HB1)
def thump(strength):
    n = int(0.35 * SR); tt = np.arange(n) / SR
    ph = 2 * np.pi * (45 * tt + 40 * (1 - np.exp(-22 * tt)) / 22)
    return np.sin(ph) * np.exp(-tt * 16) * strength
hb_t = HB0
while hb_t < HB1:
    env = min(1.0, (hb_t - HB0) / 1.2) * min(1.0, (HB1 + 0.6 - hb_t) / 1.0)
    place(thump(1.0), hb_t, 0.0, 0.30 * max(0.0, env))
    place(thump(0.7), hb_t + 0.33, 0.0, 0.22 * max(0.0, env))
    hb_t += 1.05

# ---- reverb
def make_ir(seed, length=2.8, tau=0.36, damp=3200):
    rr = np.random.default_rng(seed)
    n = int(length * SR); tt = np.arange(n) / SR
    ir = lp(rr.normal(0, 1, n) * np.exp(-tt / tau), damp)
    ir = np.concatenate([np.zeros(int(0.022 * SR)), ir])
    return ir / np.sqrt(np.sum(ir ** 2))

def conv(x, ir):
    n = len(x) + len(ir) - 1
    nfft = 1 << (n - 1).bit_length()
    return np.fft.irfft(np.fft.rfft(x, nfft) * np.fft.rfft(ir, nfft), nfft)[:len(x)]

wetL = conv(L, make_ir(21)); wetR = conv(R, make_ir(22))
outL = pad + L + 0.55 * wetL
outR = pad * 0.98 + R + 0.55 * wetR

# ---- finish: filters, fades, soft limit
outL = hp(lp(outL, 9000), 32); outR = hp(lp(outR, 9000), 32)
fade_in = np.minimum(1.0, t / 0.03)
fade_out = np.minimum(1.0, np.maximum(0.0, (T - t)) / 1.6)
outL *= fade_in * fade_out; outR *= fade_in * fade_out
peak = max(np.max(np.abs(outL)), np.max(np.abs(outR)))
outL *= 0.80 / peak; outR *= 0.80 / peak
outL = np.tanh(outL * 1.2) / np.tanh(1.2); outR = np.tanh(outR * 1.2) / np.tanh(1.2)
st = np.stack([outL, outR], axis=1)
pcm = (np.clip(st, -1, 1) * 32767 * 0.9).astype('<i2')
with wave.open(sys.argv[1], 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes(pcm.tobytes())
print('wrote', sys.argv[1], 'peak', float(np.max(np.abs(pcm))) / 32767)
