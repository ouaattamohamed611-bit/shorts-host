#!/usr/bin/env python3
"""Voice chain + music with ducking under the voice -> final mix (48 kHz stereo WAV).

usage: python3 mix_final.py TIMELINE.json VOICE_TRACK.wav MUSIC.wav OUT_MIX.wav [target_LUFS]
"""
import sys, os, re, json, wave, subprocess
import numpy as np

tl = json.load(open(sys.argv[1]))
voice_in, music_in, out_wav = sys.argv[2:5]
TARGET_I = float(sys.argv[5]) if len(sys.argv) > 5 else -14.5
SR = 48000
T = tl['total']
N = int(round(T * SR))
WORK = os.path.dirname(os.path.abspath(out_wav))

VOICE_LUFS = -18.0     # mono loudness of the voice (about -15 once it sits in both channels)
DUCK_DB = 7.0          # music drop while the narrator speaks
MUSIC_DB = 0.0         # music level before ducking (about 13 dB under the voice while it speaks)
LIMIT = 0.80           # about -1.9 dBFS, leaves room for the AAC overshoot (YouTube asks for -1 dBTP or lower)


def lufs(path):
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', path, '-af', 'ebur128=peak=true', '-f', 'null', '-'],
                       capture_output=True, text=True)
    i = float(re.findall(r'\n\s+I:\s+(-?[\d.]+) LUFS', r.stderr)[-1])
    tp = float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS', r.stderr)[-1])
    return i, tp


def read_wav(path):
    w = wave.open(path, 'rb')
    ch = w.getnchannels()
    a = np.frombuffer(w.readframes(w.getnframes()), dtype='<i2').astype(np.float64) / 32768.0
    return a.reshape(-1, ch)


# ---- voice: high-pass + gentle compression (ffmpeg), then a static gain to the target loudness
vproc = os.path.join(WORK, 'voice_proc.wav')
subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', voice_in, '-af',
                'highpass=f=80,acompressor=threshold=0.1:ratio=2:attack=5:release=120',
                '-c:a', 'pcm_s16le', vproc], check=True)
vi, vtp = lufs(vproc)
print('voice after chain: %.1f LUFS, peak %.1f dBFS' % (vi, vtp))
voice = read_wav(vproc)[:, 0]
voice = voice * 10 ** ((VOICE_LUFS - vi) / 20)
voice = np.pad(voice, (0, max(0, N - len(voice))))[:N]

# ---- music + ducking envelope
music = read_wav(music_in)
music = np.pad(music, ((0, max(0, N - len(music))), (0, 0)))[:N]
FS = 1000
n_env = int(T * FS) + 2
target = np.zeros(n_env)
for i, (s, e) in enumerate(tl['speech']):
    a = 0.12 if i == 0 else s - 0.10            # the boom's first hit passes, then the bed makes room for the voice
    target[int(a * FS):int((e + 0.05) * FS)] = -DUCK_DB
ka, kr = 1 - np.exp(-1 / (0.07 * FS)), 1 - np.exp(-1 / (0.35 * FS))
env = np.zeros(n_env)
cur = 0.0
for n in range(n_env):
    x = target[n]
    cur += (ka if x < cur else kr) * (x - cur)
    env[n] = cur
gain = 10 ** (np.interp(np.arange(N) / SR, np.arange(n_env) / FS, env) / 20)
music_d = music * gain[:, None] * 10 ** (MUSIC_DB / 20)

# ---- report the balance during speech
mask = np.zeros(N, bool)
for (s, e) in tl['speech']:
    mask[int(s * SR):int(e * SR)] = True
rms = lambda v: 20 * np.log10(np.sqrt((v ** 2).mean()) + 1e-12)
print('during speech: voice rms %.1f dBFS, music rms %.1f dBFS  -> voice is %.1f dB above the music' % (
    rms(voice[mask]), rms(music_d[mask]), rms(voice[mask]) - rms(music_d[mask])))

mix = music_d + voice[:, None]

# ---- master: gain to the loudness target, limiter, measure; iterate a few times
master_db = 0.0
for it in range(5):
    scaled = (mix * 10 ** (master_db / 20)).astype('<f4')
    tmp = out_wav[:-4] + '.part.wav'
    p = subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', '-',
                        '-af', 'alimiter=limit=%.3f:attack=5:release=80:level=disabled' % LIMIT,
                        '-c:a', 'pcm_s16le', tmp], input=scaled.tobytes(), capture_output=True)
    if p.returncode != 0:
        raise SystemExit(p.stderr.decode()[-500:])
    os.replace(tmp, out_wav)
    i, tp = lufs(out_wav)
    print('pass %d: master %+.1f dB -> %.1f LUFS, true peak %.1f dBFS' % (it + 1, master_db, i, tp))
    if abs(i - TARGET_I) < 0.25:
        break
    master_db += TARGET_I - i
print('wrote', out_wav)
