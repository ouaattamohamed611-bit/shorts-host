#!/usr/bin/env python3
"""Sandbox side of the free voice step: hands story.json to GitHub Actions and brings the clips back.

usage: python3 -I voice_job.py RUN_DIR
RUN_DIR holds story.json.  The script commits it as job/story.json on top of origin/main and force-pushes that
to the `voice-job` branch; the workflow .github/workflows/voice.yml (Azure Speech free tier) synthesizes and
transcribes every card and force-pushes the result to the `voice-out` branch.  When voice-out carries this
job's id, the script replaces RUN_DIR/clips/ with the new cNN.wav files and writes RUN_DIR/asr.json.
Exit 0 = ok, 6 = no result within 15 minutes, 7 = the job reported an error (printed; e.g. a missing secret).
"""
import sys, os, json, time, glob, shutil, subprocess, tempfile

REPO = 'https://github.com/ouaattamohamed611-bit/shorts-host'
RUN = os.path.abspath(sys.argv[1])
TIMEOUT = 15 * 60


def git(*args, cwd=None, check=True, binary=False):
    r = subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=not binary)
    if check and r.returncode != 0:
        err = r.stderr if not binary else r.stderr.decode('utf-8', 'replace')
        raise SystemExit('git %s failed: %s' % (args[0], err.strip()[-400:]))
    return r.stdout if binary else r.stdout.strip()


story = json.load(open(os.path.join(RUN, 'story.json'), encoding='utf-8'))
n_cards = len(story['cards'])
job_id = '%s-%s' % (story['topic_key'], time.strftime('%Y%m%d%H%M%S', time.gmtime()))
work = tempfile.mkdtemp(prefix='voicejob-')
try:
    git('clone', '-q', '--depth', '1', '--branch', 'main', REPO, work)
    git('config', 'user.name', 'Claude', cwd=work)
    git('config', 'user.email', 'noreply@anthropic.com', cwd=work)
    os.makedirs(os.path.join(work, 'job'), exist_ok=True)
    shutil.copy(os.path.join(RUN, 'story.json'), os.path.join(work, 'job', 'story.json'))
    with open(os.path.join(work, 'job', 'job_id.txt'), 'w') as f:
        f.write(job_id + '\n')
    git('add', 'job', cwd=work)
    git('commit', '-q', '-m', 'voice job ' + job_id, '-m', 'Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>', cwd=work)
    before = git('ls-remote', 'origin', 'refs/heads/voice-out', cwd=work).split('\t')[0]
    for attempt in (1, 2):
        r = subprocess.run(['git', 'push', '-q', '-f', 'origin', 'HEAD:refs/heads/voice-job'], cwd=work,
                           capture_output=True, text=True)
        if r.returncode == 0:
            break
        if attempt == 2:
            raise SystemExit('push to voice-job failed: ' + r.stderr.strip()[-400:])
        time.sleep(15)
    print('job pushed:', job_id, '- waiting for the workflow', flush=True)
    t0 = time.time()
    while time.time() - t0 < TIMEOUT:
        time.sleep(20)
        sha = git('ls-remote', 'origin', 'refs/heads/voice-out', cwd=work).split('\t')[0]
        if not sha or sha == before:
            continue
        git('fetch', '-q', '--depth', '1', 'origin', '+refs/heads/voice-out:refs/remotes/origin/voice-out', cwd=work)
        if git('show', 'origin/voice-out:job_id.txt', cwd=work, check=False).strip() != job_id:
            before = sha                     # a result of an older job
            continue
        res = json.loads(git('show', 'origin/voice-out:result.json', cwd=work))
        if not res.get('ok'):
            print('voice job error:', res.get('error'), '| cards done:', res.get('cards'))
            sys.exit(7)
        names = sorted(n for n in git('ls-tree', '--name-only', 'origin/voice-out', 'clips/', cwd=work).split()
                       if n.endswith('.wav'))
        if len(names) != n_cards:
            print('voice job error: %d clips for %d cards' % (len(names), n_cards))
            sys.exit(7)
        clips = os.path.join(RUN, 'clips')
        os.makedirs(clips, exist_ok=True)
        for old in glob.glob(os.path.join(clips, 'c*.*')):
            os.remove(old)                   # never mix voices: drop every older clip
        for n in names:
            with open(os.path.join(clips, os.path.basename(n)), 'wb') as f:
                f.write(git('show', 'origin/voice-out:' + n, cwd=work, binary=True))
        with open(os.path.join(RUN, 'asr.json'), 'w', encoding='utf-8') as f:
            f.write(git('show', 'origin/voice-out:asr.json', cwd=work))
        print('ok: %d clips (voice %s, %d characters) in %.0f s' % (len(names), res.get('voice'), res.get('chars', 0),
                                                                    time.time() - t0))
        sys.exit(0)
    print('no result on voice-out within %d minutes' % (TIMEOUT // 60))
    sys.exit(6)
finally:
    shutil.rmtree(work, ignore_errors=True)
