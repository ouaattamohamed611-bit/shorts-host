# shorts-host

Automation for the "حكايات عربية نادرة" YouTube Shorts channel (rare Arab stories, Modern Standard Arabic).

- `RUNBOOK.md` - exact steps for one run (one Short per run, three runs a day).
- `pipeline/` - renderer, music, voice assembly, QA scripts.
- `data/published.json` - log of published stories (used to avoid repeats and to count the day's uploads).
- `data/stories/` - the script of each published Short (schema reference: `ibn-al-nafis.json`).

The `upload` branch is a temporary host for the mp4 handed to YouTube. It is overwritten with an empty commit after every upload; do not use it for anything else.
