#!/usr/bin/env python3
"""Runs on GitHub Actions only (voice-long.yml), never in the sandbox.

usage: python3 -I azure_voice_long.py ITEMS.json OUT_DIR
ITEMS.json: {"voice": "ar-SA-HamedNeural", "rate": "-8%", "only": [optional idx list],
             "items": [{"idx": int, "key": str, "text": str}, ...]}
For every item: Azure neural TTS -> OUT_DIR/clips/NNNN.wav (24 kHz mono 16-bit PCM, NNNN = idx), then Azure speech
recognition of that clip -> OUT_DIR/asr.json ({"idx": "text"}), used only as a pronunciation QA.
Always writes OUT_DIR/result.json {"ok", "voice", "n", "chars", "failed", "error"}.
Azure AI Speech free tier (F0): the key comes from the environment (repo secrets) and is never printed.
"""
import sys, os, io, json, time, wave, html, array, traceback
import urllib.request, urllib.error

ITEMS, OUT = sys.argv[1], sys.argv[2]
JOB = json.load(open(ITEMS, encoding='utf-8'))
VOICE = JOB.get('voice') or 'ar-SA-HamedNeural'
RATE = JOB.get('rate') or '0%'
SSML_LANG = '-'.join(VOICE.split('-')[:2])
LANG = 'ar-SA'
ONLY = set(JOB.get('only') or [])
os.makedirs(os.path.join(OUT, 'clips'), exist_ok=True)
res = {'ok': False, 'voice': VOICE, 'rate': RATE, 'n': 0, 'chars': 0, 'failed': [], 'error': None}


def post(url, data, headers, tries=6):
    host = url.split('/')[2]
    for k in range(tries):
        req = urllib.request.Request(url, data=data, headers=headers, method='POST')
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            body = e.read()[:300].decode('utf-8', 'replace')
            if e.code in (429, 500, 502, 503, 504) and k < tries - 1:
                time.sleep(10 * (k + 1))
                continue
            raise RuntimeError('HTTP %d from %s: %s' % (e.code, host, body))
        except urllib.error.URLError as e:
            if k < tries - 1:
                time.sleep(10 * (k + 1))
                continue
            raise RuntimeError('network error to %s: %s' % (host, e.reason))


def to_16k_wav(wav_bytes):
    """16-bit PCM WAV (any rate, mono) -> 16 kHz mono WAV for recognition (stdlib only)."""
    with wave.open(io.BytesIO(wav_bytes)) as w:
        sr, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if sw != 2:
        raise RuntimeError('unexpected sample width %d' % sw)
    a = array.array('h')
    a.frombytes(raw)
    if sys.byteorder == 'big':
        a.byteswap()
    if ch > 1:
        a = array.array('h', (sum(a[i:i + ch]) // ch for i in range(0, len(a), ch)))
    m = len(a)
    b = [(a[max(i - 1, 0)] + 2 * a[i] + a[min(i + 1, m - 1)]) // 4 for i in range(m)]
    n = int(m * 16000 / sr)
    step = sr / 16000.0
    o = array.array('h', [0]) * n
    for j in range(n):
        x = j * step
        i = int(x)
        f = x - i
        s0 = b[i]
        s1 = b[i + 1] if i + 1 < m else s0
        o[j] = int(s0 + (s1 - s0) * f)
    if sys.byteorder == 'big':
        o.byteswap()
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as wo:
        wo.setnchannels(1)
        wo.setsampwidth(2)
        wo.setframerate(16000)
        wo.writeframes(o.tobytes())
    return buf.getvalue()


def main():
    key = os.environ.get('AZURE_SPEECH_KEY', '').strip()
    region = os.environ.get('AZURE_SPEECH_REGION', '').strip().lower().replace(' ', '')
    if not key or not region:
        raise RuntimeError('repo secret AZURE_SPEECH_KEY or AZURE_SPEECH_REGION is not set')
    items = [it for it in JOB['items'] if not ONLY or it['idx'] in ONLY]
    tts_url = 'https://%s.tts.speech.microsoft.com/cognitiveservices/v1' % region
    stt_url = ('https://%s.stt.speech.microsoft.com/speech/recognition/conversation/cognitiveservices/v1'
               '?language=%s&format=simple' % (region, LANG))
    asr = {}
    t0 = time.time()
    for n, it in enumerate(items, 1):
        idx, text = it['idx'], it['text']
        try:
            body = html.escape(text)
            if RATE not in ('0%', '', None):
                body = "<prosody rate='%s'>%s</prosody>" % (RATE, body)
            ssml = "<speak version='1.0' xml:lang='%s'><voice name='%s'>%s</voice></speak>" % (SSML_LANG, VOICE, body)
            audio = post(tts_url, ssml.encode('utf-8'), {
                'Ocp-Apim-Subscription-Key': key,
                'Content-Type': 'application/ssml+xml',
                'X-Microsoft-OutputFormat': 'riff-24khz-16bit-mono-pcm',
                'User-Agent': 'shorts-host-voice'})
            if audio[:4] != b'RIFF':
                raise RuntimeError('TTS did not return a WAV file')
            with open(os.path.join(OUT, 'clips', '%04d.wav' % idx), 'wb') as f:
                f.write(audio)
            res['chars'] += len(text)
            try:
                rec = json.loads(post(stt_url, to_16k_wav(audio), {
                    'Ocp-Apim-Subscription-Key': key,
                    'Content-Type': 'audio/wav; codecs=audio/pcm; samplerate=16000',
                    'Accept': 'application/json'}).decode('utf-8'))
                asr[str(idx)] = rec.get('DisplayText', '') if rec.get('RecognitionStatus') == 'Success' else ''
            except Exception as e:          # recognition is only a QA aid: never fail the clip for it
                asr[str(idx)] = ''
                print('asr failed for item %d: %s' % (idx, str(e)[:120]), flush=True)
            res['n'] += 1
        except Exception as e:
            res['failed'].append({'idx': idx, 'error': str(e)[:200]})
            print('item %d FAILED: %s' % (idx, str(e)[:200]), flush=True)
            if len(res['failed']) >= 8 and res['n'] == 0:
                raise RuntimeError('first items all failed, stopping: ' + str(e)[:200])
        if n % 10 == 0 or n == len(items):
            print('%d/%d items, %.0f s' % (n, len(items), time.time() - t0), flush=True)
        time.sleep(3.0)          # F0 allows about 20 TTS requests per minute
    with open(os.path.join(OUT, 'asr.json'), 'w', encoding='utf-8') as f:
        json.dump(asr, f, ensure_ascii=False, indent=1)
    res['ok'] = not res['failed']


try:
    main()
except Exception as e:
    res['error'] = str(e)[:500]
    traceback.print_exc()
finally:
    with open(os.path.join(OUT, 'result.json'), 'w', encoding='utf-8') as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False))
sys.exit(0 if res['ok'] else 1)
