#!/usr/bin/env python3
"""Compare ASR transcripts with the narration text.

usage: python3 qa_text.py STORY.json TRANSCRIPTS.json
TRANSCRIPTS.json maps a card number (1-based, as a string) to the transcript text returned by audio_transcribe.
Pass: every checked card scores >= 0.60 and their mean is >= 0.80.  Otherwise exit code 4.
"""
import sys, json, re, difflib

def norm(t):
    t = re.sub(r'[ً-ٰٟـ]', '', t)          # tashkeel, tatweel
    t = re.sub(r'[^\w\s]|_', ' ', t)                            # punctuation
    t = t.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا').replace('ٱ', 'ا')
    t = t.replace('ى', 'ي').replace('ة', 'ه')
    return ' '.join(t.split())

story = json.load(open(sys.argv[1], encoding='utf-8'))
trs = json.load(open(sys.argv[2], encoding='utf-8'))
scores = {}
for k, text in trs.items():
    say = story['cards'][int(k) - 1]['say']
    a, b = norm(say), norm(text)
    scores[k] = round(difflib.SequenceMatcher(None, a, b).ratio(), 2)
    print(k, scores[k], '|', b, '|', a if scores[k] < 0.9 else '')
mean = sum(scores.values()) / len(scores)
ok = min(scores.values()) >= 0.60 and mean >= 0.80
print('mean %.2f min %.2f ->' % (mean, min(scores.values())), 'PASS' if ok else 'FAIL')
sys.exit(0 if ok else 4)
