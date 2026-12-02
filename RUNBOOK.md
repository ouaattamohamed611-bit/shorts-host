# RUNBOOK - one run = one published Short

You are a scheduled run with no memory of earlier runs. Follow this file top to bottom. The channel owner has authorised
publishing 3 Shorts per day without asking, so do NOT stop to ask questions; if something is wrong, log it and stop.
Language of the videos: Modern Standard Arabic (Fusha), fully voweled narration. Final message to the owner: short Darija.

Fixed values
- YouTube via Windsor: connector `youtube`, account `143216`, action `upload_video`.
- Repo: ouaattamohamed611-bit/shorts-host (public). Work dir for a run: /home/claude/run (create it).
- Time zone for "today": Europe/Paris.

## 0. Setup
1. Attach and clone the repo: `add_repo` (owner ouaattamohamed611-bit, repo shorts-host, access push), then clone it to /home/claude/shorts-host
   (check for stray `*:*` files first: `find . -maxdepth 1 -name '*:*'`). Configure `git config user.name Claude`, `user.email noreply@anthropic.com`.
2. Load tools in ONE ToolSearch call: `select:mcp__Speko__audio_synthesize,mcp__Speko__audio_transcribe,mcp__Windsor_ai_for_Social_Media__execute_action,mcp__Windsor_ai_for_Social_Media__get_data`.
3. Check the renderer: `python3 -c "from PIL import features; import numpy; print(features.check('raqm'))"` must print True, `ffmpeg -version` must work,
   and `/usr/share/fonts/truetype/freefont/FreeSerifBold.ttf` must exist. If not: log failure, stop.
4. No package installs are possible (network is allow-listed). Use what is installed.

## 1. Daily quota and duplicates
- Read `data/published.json`. Count videos whose `published_at` equals today's Paris date. If 3 or more: write "quota reached" to the log, stop.
- A topic already in `videos[].topic_key` is never repeated.

## 2. Pick and verify a story
- Topic: a rare, inspiring story from Arab / Islamic-world history that most viewers do not know. Seed ideas (pick one not yet published):
  Ibn al-Nafis (done), Sutayta al-Mahamali, Maryam al-Ijliya (astrolabes), Al-Jazari (automata), Abbas ibn Firnas, Al-Biruni (measured the Earth),
  Ibn Sahl (law of refraction), Al-Kindi, Al-Idrisi (world map), Ahmad ibn Majid, Ibn al-Shatir, Nasir al-Din al-Tusi, Banu Musa brothers,
  Fatima al-Fihri (al-Qarawiyyin), Al-Khwarizmi, Al-Zahrawi (surgery), Hunayn ibn Ishaq, Al-Battani, Ibn Khaldun, Zaynab al-Hadda...
  Also fine: other rare true stories of perseverance, with the same standards.
- Search the web and confirm every concrete claim (names, dates, places, numbers) in at least 2 independent sources
  (encyclopedias, university or museum pages, peer-reviewed or PMC articles). Disputed details are either left out or hedged
  ("حسب الروايات", "يُقال"). No legends stated as fact. No sectarian, political or controversial-religion content. No graphic content.
- Choose a different angle and hook style from the last videos in `published.json` (do not always open with the same pattern).

## 3. Write story.json (in /home/claude/run/story.json)
Schema (see data/stories/ibn-al-nafis.json):
```
{ "topic_key": "slug", "title": "<=100 chars, Fusha, hook + 1 emoji", "description": "<=5000 chars incl. hashtags",
  "tags": [...], "sources": [urls], "climax": [first, last],
  "cards": [ {"kind": "hook"|""|"cta", "lines": ["display line", ...], "say": "narration with full tashkeel"} ] }
```
- 11 to 15 cards. First card kind "hook" (a shocking claim / question, line 1 may start with `~`). Last card kind "cta":
  lines `تابعنا… وكل يوم` / `حكاية عربية {نادرة}`, say `تَابِعْنَا… وَكُلَّ يَوْمٍ حِكَايَةٌ عَرَبِيَّةٌ نَادِرَةٌ.`
- `lines`: 1 to 3 short display lines per card (max about 24 characters each), `{word}` highlights in gold. Display text is NOT voweled.
- `say`: the narration of that card, fully voweled Fusha, numbers written out in words, one short sentence (max about 130 characters).
  Total of all `say` fields: about 800 to 900 characters (the build fails above 58.5 s; more than about 950 characters is too long).
- `climax`: 1-based card numbers of the turning point (e.g. [6, 8]); the music heartbeat plays during it. Use [0, 0] for none.
- The story needs: hook, who/where/when, the obstacle, the turning point, the result, one-line moral, CTA.
- Description: Fusha summary, short story, one moral line, a CTA line, a source-honesty line, then 8 to 10 hashtags incl. `#Shorts`.

## 4. Voice (Speko TTS, one call per card, all calls in ONE parallel block)
Call `audio_synthesize` for each card with this body (replace text with the card's `say`):
`{"text": "<say>", "intent": {"language": "ar", "optimizeFor": "accuracy"}, "voice": "Omar", "model": "inworld-tts-2", "constraints": {"allowedProviders": {"tts": ["inworld:inworld-tts-2"]}}}`
- Each result prints a saved path `/tmp/claude-tool-results/.../mcp-Speko-blob-*.wav` and a download URL (valid 15 minutes).
- Copy the file of card N to `/home/claude/run/clips/cNN.wav` (two digits, card order; use the path printed in the result of that card's call).
- Fallback if Inworld fails: Cartesia, voice `9cbad5f7-fbf6-4416-a22f-1ecc75ad40a2`, model `sonic-3.5`, provider `cartesia:sonic-3.5`. Do not mix voices within one video.
- Do not call `voices_search` or `models_list` (huge outputs). If credits run out (check `credits_balance_get` when a call fails), log and stop.

## 5. Voice QA (must pass before building)
- In ONE parallel block call `audio_transcribe` (language `ar`) for every card using its download URL. Put the results in
  /home/claude/run/asr.json as `{"1": "text", "2": "text", ...}` and run `python3 -I pipeline/qa_text.py story.json asr.json` (from the run dir, using the repo path).
- Exit 4 = fail. Re-synthesize failing cards once; if they still fail, reword that sentence (simpler words, different vowelling) and redo. Max 2 rounds, then log failure and stop.
- If the URL expired, `audio_synthesis_get` with the synthesis_id returns a fresh link.

## 6. Build
1. `python3 -I /home/claude/shorts-host/pipeline/assemble_voice.py story.json clips voice_track.wav timeline.json`. Exit 3 = too long: shorten sentences (or drop a card), re-synthesize the changed cards, repeat steps 5 and 6.
2. Preview 3 frames (the cards with the longest lines, plus the hook):
   `STORY=story.json TIMELINE=timeline.json python3 pipeline/make_short.py preview prev <t1> <t2> <t3>` (times in seconds; use `starts[i]+1.5` from timeline.json).
   Make a contact sheet with Pillow and Read it: text must be complete, readable and inside the frame, no broken Arabic shaping. Fix `lines` and rebuild if not.
3. `python3 /home/claude/shorts-host/pipeline/build_short.py /home/claude/run` (about 2 minutes). Exit 5 = the checks failed
   (1080x1920, audio present, 30-59 s, -17..-12 LUFS, true peak <= -1 dBFS, < 95 MB): fix and rebuild once, then stop and log.
   Output: /home/claude/run/final.mp4 and report.json.

## 7. Host the file for Windsor (temporary branch `upload`)
```
TS=$(date -u +%Y%m%d%H%M%S); D=/home/claude/run/host; rm -rf $D; mkdir $D; cd $D
git init -q -b upload; cp /home/claude/run/final.mp4 <topic_key>-$TS.mp4; git add .
git commit -q -m "temp upload $TS" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>" -m "Claude-Session: <session url if known>"
git remote add origin https://github.com/ouaattamohamed611-bit/shorts-host && git push -f origin upload
```
video_url = `https://raw.githubusercontent.com/ouaattamohamed611-bit/shorts-host/upload/<topic_key>-$TS.mp4` (the sandbox itself cannot fetch it; Windsor can).
Check that `git rev-parse HEAD:<file>` equals `git hash-object <file>`. Push can take a minute; if it is cut off, retry once.

## 8. Publish
`execute_action` connector `youtube`, account `143216`, action `upload_video`, params:
`title`, `description`, `video_url`, `made_for_kids: false`, `privacy_status: "public"`, `category_id: "27"`, `tags` (from story.json).
If it errors (e.g. the URL is not reachable yet), wait 30 s and retry once. Never upload the same video twice: if the first call returned a video id, do not call it again.
Result gives `video_id` and URL.

## 9. Verify
- WebFetch `https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v=<video_id>&format=json`: it must return the title. (Private or missing videos fail.)
- Optional: Windsor `get_data` (connector youtube, fields `videourl, video_title, privacy_status, published_at, video_length`, filter `videourl contains <id>`)
  can lag for hours; an empty result there is not a failure.

## 10. Clean up and log (always, even after a failure)
1. Host branch: the proxy cannot delete branches, so overwrite it with an empty commit:
   new empty dir, `git init -b upload`, add a file EMPTY.txt, commit, `git push -f origin upload`.
2. In the repo clone: add the entry to `data/published.json` (`topic_key, language "fusha", video_id, url, title, published_at` = Paris date),
   copy story.json to `data/stories/<topic_key>.json`, commit with the attribution lines, `git push origin main`
   (if rejected: `git pull --rebase origin main`, push again). On a failed run add `{"date", "topic_key", "stage", "error"}` to `failures` and push that instead.
3. Delete /home/claude/run/*.mp4 and wav files if disk space is short.

## 11. Final message
Use SendUserMessage (the owner reads it later): 2 to 3 lines in Moroccan Darija - title, the YouTube link, duration, and the number of Shorts published today.
If the run failed, say at which step and why, in one or two lines.

## Rules
- One Short per run. Never publish a video that failed any check. Never delete or edit the owner's other videos.
- Never put the GitHub token, Windsor data, or any credentials in files or messages.
- If anything is ambiguous, take the most reasonable reading and carry on; do not wait for an answer.
