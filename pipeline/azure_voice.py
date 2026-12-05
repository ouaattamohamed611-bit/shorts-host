#!/usr/bin/env python3
"""Runs on GitHub Actions (see .github/workflows/voice.yml), never in the sandbox.

usage: python3 -I azure_voice.py STORY.json OUT_DIR
For every card: Azure neural TTS of `say` -> OUT_DIR/clips/cNN.wav (24 kHz mono PCM), then Azure speech
recognition of that clip -> OUT_DIR/asr.json ({"1": "text", ...}, the input qa_text.py expects).
Always writes OUT_DIR/result.json {"ok", "voice", "cards", "chars", "error"}.  Exit 0 only when every card is done.
Uses the Azure AI Speech free tier (F0): 0.5 M TTS characters and 5 h of recognition per month.
The key comes from the environment (repo secret) and is never printed.
"""
import sys, os, io, json, time, wave, html, array, traceback
import urllib.request, urllib.error

STORY, OUT = sys.argv[1], sys.argv[2]
_story = json.load(open(STORY, encoding='utf-8'))
# A job may name its own voice (story.json "voice", e.g. the Instagram reels use "ar-MA-JamalNeural");
# the Shorts name none and keep ar-SA-HamedNeural.  Recognition (for the QA) always runs in ar-SA (Fusha).
VOICE = _story.get('voice') or os.environ.get('AZURE_VOICE', 'ar-SA-HamedNeural')
SSML_LANG = '-'.join(VOICE.split('-')[:2])
LANG = 'ar-SA'
os.makedirs(os.path.join(OUT, 'clips'), exist_ok=True)
res = {'ok': False, 'voice': VOICE, 'cards': 0, 'chars': 0, 'error': None}


def post(url, data, headers, tries=4):
    host = url.split('/')[2]
    for k in range(tries):
        req = urllib.request.Request(url, data=data, headers=headers, method='POST')
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            body = e.read()[:300].decode('utf-8', 'replace')
            if e.code in (429, 500, 502, 503, 504) and k < tries - 1:
                time.sleep(8 * (k + 1))
                continue
            raise RuntimeError('HTTP %d from %s: %s' % (e.code, host, body))
        except urllib.error.URLError as e:
            if k < tries - 1:
                time.sleep(8 * (k + 1))
                continue
            raise RuntimeError('network error to %s: %s' % (host, e.reason))


def to_16k_wav(wav_bytes):
    """16-bit PCM WAV (any rate, any channels) -> 16 kHz mono WAV for recognition (stdlib only)."""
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
    # gentle low-pass ([1 2 1] / 4), then linear interpolation to 16 kHz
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
    cards = _story['cards']
    tts_url = 'https://%s.tts.speech.microsoft.com/cognitiveservices/v1' % region
    stt_url = ('https://%s.stt.speech.microsoft.com/speech/recognition/conversation/cognitiveservices/v1'
               '?language=%s&format=simple' % (region, LANG))
    asr = {}
    for i, card in enumerate(cards, 1):
        text = card['say']
        ssml = "<speak version='1.0' xml:lang='%s'><voice name='%s'>%s</voice></speak>" % (SSML_LANG, VOICE, html.escape(text))
        audio = post(tts_url, ssml.encode('utf-8'), {
            'Ocp-Apim-Subscription-Key': key,
            'Content-Type': 'application/ssml+xml',
            'X-Microsoft-OutputFormat': 'riff-24khz-16bit-mono-pcm',
            'User-Agent': 'shorts-host-voice'})
        if audio[:4] != b'RIFF':
            raise RuntimeError('card %d: TTS did not return a WAV file' % i)
        with open(os.path.join(OUT, 'clips', 'c%02d.wav' % i), 'wb') as f:
            f.write(audio)
        res['chars'] += len(text)
        rec = json.loads(post(stt_url, to_16k_wav(audio), {
            'Ocp-Apim-Subscription-Key': key,
            'Content-Type': 'audio/wav; codecs=audio/pcm; samplerate=16000',
            'Accept': 'application/json'}).decode('utf-8'))
        asr[str(i)] = rec.get('DisplayText', '') if rec.get('RecognitionStatus') == 'Success' else ''
        res['cards'] = i
        print('card %d done' % i, flush=True)
        time.sleep(3.5)          # F0 allows about 20 TTS requests per minute
    with open(os.path.join(OUT, 'asr.json'), 'w', encoding='utf-8') as f:
        json.dump(asr, f, ensure_ascii=False, indent=1)
    res['ok'] = True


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
