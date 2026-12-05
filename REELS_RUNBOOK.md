# REELS RUNBOOK - one run = one Instagram reel for Mon Parfum (@mon._parfum_)

You are a scheduled run with no memory of earlier runs. Follow this file top to bottom. The shop owner has authorised
publishing ONE public reel per day without asking, so do NOT stop to ask questions; if something is wrong, log it and stop.
Narration: simple Modern Standard Arabic (Fusha), voweled, Moroccan voice. On-screen lines: short Fusha. Caption and the final
message to the owner: Moroccan Darija (Arabic script).

Fixed values
- Instagram via Windsor: connector `instagram`, account `17841461109273168` (mon._parfum_), action `create_video_post`.
- Repo: ouaattamohamed611-bit/shorts-host (public). Work dir: /home/claude/reel (create it).
- Time zone for "today": Africa/Casablanca.
- Voice (free): Azure AI Speech free tier through `.github/workflows/voice.yml`, voice `ar-MA-JamalNeural`
  (set `"voice": "ar-MA-JamalNeural"` in story.json). The key is only in the repo secrets: never ask for, print or store it.
- Photos: `assets/parfums/<name>.jpg` - black-carbon-diamond, white-regent-diamond, emerald-soul-diamond, nude-coral-diamond,
  black-diamond-incense, cullinan-diamond-iris, french-tobacco, greek-tobacco, cuban-tobacco, mexican-tobacco, spanish-tobacco,
  brazilian-tobacco, dominican-tobacco, box-tobacco (the 9-bottle Tobacco box). Use only these; a product without a photo
  (Tarteel Gold, the Gissah perfumes) is never shown or featured until its photo is added here.
- The Shorts runs share the voice workflow; that is fine (jobs are matched by id). Never touch the `upload` branch (Shorts);
  reels are hosted on `reel-upload`.

## 0. Setup
1. `add_repo` (owner ouaattamohamed611-bit, repo shorts-host, access push), then clone to /home/claude/shorts-host (check for
   stray `*:*` files first: `find . -maxdepth 1 -name '*:*'`). `git config user.name Claude`, `user.email noreply@anthropic.com`.
2. Load in ONE ToolSearch call: `select:mcp__Windsor_ai_for_Social_Media__execute_action,mcp__Windsor_ai_for_Social_Media__get_data,mcp__MyChatBot__list_products`.
3. Renderer check: `python3 -c "from PIL import features; print(features.check('raqm'))"` prints True, `ffmpeg -version` works,
   `/usr/share/fonts/truetype/freefont/FreeSerifBold.ttf` exists. If not: log the failure, stop.
4. No package installs (network is allow-listed).

## 1. Quota and duplicates
- Read `data/reels.json`. If a reel with `published_at` = today (Casablanca date) exists: log nothing, send no message, stop.
- A `topic_key` already in `reels[]` is never repeated. Do not feature the same product two days in a row.

## 2. Pick today's topic (alternate: a tip reel, then a product reel)
Tip reels (general perfume know-how, then a soft link to the shop):
- where to spray perfume (pulse points: wrists, neck, behind the ears; a light mist on clothes) - mistakes that make perfume
  fade fast (rubbing the wrists, very dry skin, storing it in the bathroom) - how to store perfume (away from sun, heat and
  humidity, cap closed) - Extrait de Parfum vs Eau de Parfum vs Eau de Toilette (concentration order only, no exact
  percentages unless verified in 2 sources) - how to test a perfume before buying - choosing a scent for winter vs summer -
  perfume as a gift (link to the Tobacco box) - layering two perfumes - how many sprays is enough (hedged: "غالبا").
Product reels (one product or one collection per reel):
- a single Diamond perfume, a single Tobacco perfume, the Tobacco collection tour, the Diamond collection, the 9-bottle box as a gift.
Facts rules:
- General tips: only well-established advice; anything with a number or a strong claim must be confirmed in at least 2
  independent web sources (WebSearch/WebFetch), otherwise leave it out or hedge it.
- Products: use ONLY (a) what is visible on the photo (name, brand IBRAHEEM AL.QURASHI / IBRAQ, "EXTRAIT DE PARFUM" on the
  Tobacco boxes, "EAU DE PARFUM" on the Diamond boxes, the bottle design and colour) and (b) the shop's own catalog text from
  MyChatBot `list_products` (assistant 51930, integration 32631). Never invent notes, ingredients, longevity hours, sizes or stock.
- Prices: always read them from `list_products` in this run (catalog on 2026-12-05: Tobacco singles 470 MAD, Box Tobacco
  9 perfumes 779 MAD, Diamond perfumes 520 MAD). If the catalog cannot be read, write no price in the video or caption.
- Shop facts you may always use: prices include delivery (free delivery), delivery in 24 to 72 hours, cash on delivery,
  the customer can inspect, exchange or return. Order by Instagram message.
- Never show a price next to a photo of a different product (e.g. never show the box photo with a single-bottle price).

## 3. Write /home/claude/reel/story.json
```
{ "topic_key": "reel-<slug>", "voice": "ar-MA-JamalNeural", "caption": "<Darija caption>",
  "cards": [ {"kind": "hook"|""|"cta", "img": "<photo name>" | ["name", ...], "lines": ["line", "line"], "say": "voweled Fusha"} ] }
```
See `data/reels/reel-thabat-4-nasaih.json` (the first reel, approved by the owner) for tone and length.
- 8 to 12 cards. Card 1 kind "hook": a question or surprising claim in under 3 seconds. Last card kind "cta"
  (e.g. lines `الدفع عند الاستلام` / `راسلنا {الآن}`); the renderer adds @mon._parfum_ under it.
- `lines`: 1 or 2 lines per card, max about 24 characters each, `{word}` = gold. Not voweled. No emoji (the font has none).
  Latin product names are fine (`{Extrait de Parfum}`, `{Tobacco}`).
- `say`: one short voweled Fusha sentence per card, numbers written out in words. Total of all `say` about 600 to 800
  characters (the build stops above 58.5 s).
- `img` per card: a photo from the list above; a list of names cycles through them during that card.
- `caption`: Darija, hook line + the tips or product points + price line (if read from the catalog) +
  `🚚 التوصيل فابور | 💵 الخلاص عند الاستلام` + `📩 صيفط لينا ميساج باش تكوموندي` + 8 to 12 hashtags (Arabic and French,
  incl. #عطور #المغرب #parfummaroc #monparfum). Max 2200 characters.

## 4. Voice
`python3 -I /home/claude/shorts-host/pipeline/voice_job.py /home/claude/reel` (1 to 5 minutes). Exit 7 = the job reported an
error (printed): run it once more; if it fails again, log and stop. Exit 6 = no result in 15 minutes: run once more, then log and stop.

## 5. Voice QA
- `cd /home/claude/reel && python3 -I /home/claude/shorts-host/pipeline/qa_text.py story.json asr.json` must PASS.
- Also read asr.json yourself: every price or number said in the narration must appear in the transcript (as digits or words).
  If a number is missing, reword that sentence (e.g. start it with "الثَّمَنُ:") and redo step 4. Max 2 rounds, then log and stop.

## 6. Build and look
1. Preview: `cd /home/claude/shorts-host && STORY=/home/claude/reel/story.json python3 pipeline/make_reel.py preview /home/claude/reel/prev <t...>`
   (one time per card, e.g. 2.5, 6, 9.5 ... without a timeline each card lasts 3.5 s and line k shows at +0.6*k s).
   Make a contact sheet with Pillow and Read it: Arabic shaped correctly, text complete and inside the frame, right photo on each card.
2. `python3 /home/claude/shorts-host/pipeline/build_reel.py /home/claude/reel` (under a minute). Exit 5 = a check failed
   (1080x1920, audio, 15-59 s, -16..-12 LUFS, true peak <= -1 dBFS, < 95 MB): fix and rebuild once, then log and stop.
3. Extract 6 frames from final.mp4 with ffmpeg (`-ss <t> -frames:v 1 -vf scale=270:480`), contact sheet, Read it.

## 7. Host (temporary branch `reel-upload`)
```
TS=$(date -u +%Y%m%d%H%M%S); D=/home/claude/reelhost; rm -rf $D; mkdir $D; cd $D
git init -q -b reel-upload; F=<topic_key>-$TS.mp4; cp /home/claude/reel/final.mp4 $F; git add .
git commit -q -m "temp reel upload $TS" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
git remote add origin https://github.com/ouaattamohamed611-bit/shorts-host && git push -q -f origin reel-upload
```
Check `git rev-parse HEAD:$F` equals `git hash-object $F`. video_url =
`https://raw.githubusercontent.com/ouaattamohamed611-bit/shorts-host/reel-upload/$F`.

## 8. Publish
`execute_action` connector `instagram`, account `17841461109273168`, action `create_video_post`, params:
`video_url`, `caption`, `thumb_offset: 2500`, `share_to_feed: true`, `is_ai_generated: true` (the narration is a synthetic voice).
If it errors, wait 60 s and retry once. Never publish twice: if a call returned a media id, do not call it again.

## 9. Verify
Windsor `get_data` connector instagram, fields `media_id, media_permalink, media_product_type, timestamp`,
date_preset `last_1dT`, filter `media_id eq <id>`. It should return the permalink; an empty result (cache lag) is not a failure.

## 10. Clean up and log (always, even after a failure)
1. Empty the host branch: new empty dir, `git init -b reel-upload`, add EMPTY.txt, commit, `git push -f origin reel-upload`.
   (A "push negotiation failed" warning is harmless; check with `git ls-remote origin refs/heads/reel-upload`.)
2. In the clone: add `{topic_key, media_id, url, title (the hook), published_at (Casablanca date), products: [...]}` to
   `reels[]` in `data/reels.json`, copy story.json to `data/reels/<topic_key>.json`, commit with the attribution lines,
   `git push origin main` (if rejected: `git pull --rebase origin main`, push again). A failed run adds
   `{date, topic_key, stage, error}` to `failures` instead.

## 11. Final message
One SendUserMessage in Moroccan Darija, 2 to 3 short lines: the reel's topic, the Instagram link, its length.
If the run failed, say at which step and why in one line.

## Rules
- One reel per day. Never publish a reel that failed a check. Never delete or edit the owner's other posts, comments or messages.
- Never put credentials in files or messages.
- If anything is ambiguous, take the most reasonable reading and carry on.
