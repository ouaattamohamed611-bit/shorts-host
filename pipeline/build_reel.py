#!/usr/bin/env python3
"""Whole build of a Mon Parfum Instagram reel, from per-card TTS clips to the finished mp4.

usage: python3 build_reel.py WORKDIR
WORKDIR holds story.json and clips/c01.wav ... cNN.wav.  Writes WORKDIR/final.mp4 and WORKDIR/report.json.
Exit 5 when a check fails (1080x1920, audio present, 15-59 s, -16..-12 LUFS, true peak <= -1 dBFS, < 95 MB).
"""
import sys, os, json, re, subprocess

W = os.path.abspath(sys.argv[1])
HERE = os.path.dirname(os.path.abspath(__file__))
FPS = 30
env = dict(os.environ, STORY=W + '/story.json', TIMELINE=W + '/timeline.json')


def run(cmd, **kw):
    print('+', ' '.join(cmd), flush=True)
    r = subprocess.run(cmd, **kw)
    if r.returncode != 0:
        raise SystemExit(r.returncode)


run(['python3', '-I', HERE + '/assemble_voice.py', W + '/story.json', W + '/clips', W + '/voice_track.wav', W + '/timeline.json'])
run(['python3', HERE + '/make_reel.py', 'music', W + '/music.wav'], env=env)
run(['python3', '-I', HERE + '/mix_final.py', W + '/timeline.json', W + '/voice_track.wav', W + '/music.wav', W + '/mix.wav', '-14'])

total = json.load(open(W + '/timeline.json'))['total']
nf = int(round(total * FPS))
cuts = [0, nf // 3, 2 * nf // 3, nf]
procs = []
for k in range(3):
    cmd = ['python3', HERE + '/make_reel.py', 'segment', '%s/seg%d.mp4' % (W, k), str(cuts[k]), str(cuts[k + 1])]
    print('+', ' '.join(cmd), flush=True)
    procs.append(subprocess.Popen(cmd, env=env))
if any(p.wait() != 0 for p in procs):
    raise SystemExit('render failed')

with open(W + '/list.txt', 'w') as f:
    f.write(''.join("file '%s/seg%d.mp4'\n" % (W, k) for k in range(3)))
run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', W + '/list.txt', '-c', 'copy', W + '/video.part.mp4'])
run(['ffmpeg', '-y', '-loglevel', 'error', '-i', W + '/video.part.mp4', '-i', W + '/mix.wav', '-map', '0:v', '-map', '1:a',
     '-c:v', 'copy', '-c:a', 'aac', '-b:a', '128k', '-ar', '48000', '-ac', '2', '-shortest', '-movflags', '+faststart',
     W + '/final.part.mp4'])
os.replace(W + '/final.part.mp4', W + '/final.mp4')

r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', W + '/final.mp4', '-af', 'ebur128=peak=true', '-f', 'null', '-'],
                   capture_output=True, text=True)
lufs = float(re.findall(r'\n\s+I:\s+(-?[\d.]+) LUFS', r.stderr)[-1])
tp = float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS', r.stderr)[-1])
pr = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration,size:stream=codec_type,width,height',
                                '-of', 'json', W + '/final.mp4'], capture_output=True, text=True).stdout)
dur = float(pr['format']['duration'])
size = int(pr['format']['size'])
vs = [s for s in pr['streams'] if s['codec_type'] == 'video'][0]
has_audio = any(s['codec_type'] == 'audio' for s in pr['streams'])
rep = dict(duration=round(dur, 2), size=size, lufs=lufs, true_peak=tp, width=vs['width'], height=vs['height'], audio=has_audio)
ok = (vs['width'], vs['height']) == (1080, 1920) and has_audio and 15 <= dur <= 59 and -16 <= lufs <= -12 and tp <= -1.0 and size < 95e6
rep['ok'] = ok
json.dump(rep, open(W + '/report.json', 'w'), indent=1)
print(json.dumps(rep))
sys.exit(0 if ok else 5)
