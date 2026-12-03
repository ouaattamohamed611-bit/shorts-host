# shorts-host

Automation for the "حكايات عربية نادرة" YouTube Shorts channel (rare Arab stories, Modern Standard Arabic).

- `RUNBOOK.md` - exact steps for one run (one Short per run, three runs a day).
- `pipeline/` - renderer, music, voice assembly, QA scripts.
- `data/published.json` - log of published stories (used to avoid repeats and to count the day's uploads).
- `data/stories/` - the script of each published Short (schema reference: `ibn-al-nafis.json`).
- `data/drafts/` - researched scripts that could not be published yet; the next run uses them first.
- `.github/workflows/voice.yml` + `pipeline/azure_voice.py` - the free voice step: Azure AI Speech free tier (F0) on GitHub Actions.
  Needs the repo secrets `AZURE_SPEECH_KEY` and `AZURE_SPEECH_REGION` (Settings > Secrets and variables > Actions).
  `pipeline/voice_job.py` starts it from a run and brings the clips back.

The `upload` branch is a temporary host for the mp4 handed to YouTube. It is overwritten with an empty commit after every upload; do not use it for anything else.
The `voice-job` and `voice-out` branches carry the input and output of the voice workflow; every run overwrites them.
