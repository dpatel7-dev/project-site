#!/usr/bin/env python3
"""The Forge's worker: runs on your workstation and trains the requests you approved.

It asks the website for the next approved request, downloads its notebook, script or zip (and its data
link, if it has one), trains it inside a locked-down Docker container, sends the log to the website as it
goes, and uploads what the code saved in /work/out. Then it asks for the next one.

The container: no internet, the GPU, its own folders only (the code and data read-only, /work/out
writable), not root, no extra powers, a memory limit and a time limit (the hours they asked for).

Set it up once (on the workstation):
  1. Install Docker Desktop (Windows: it uses WSL 2) and the NVIDIA driver. Check the GPU works in Docker:
         docker run --rm --gpus all nvidia/cuda:12.8.0-base-ubuntu24.04 nvidia-smi
  2. Get this repo:  git clone https://github.com/dpatel7-dev/project-site
  3. On the Forge desk (/hyperion/forge/admin), press "Make a new worker token" and save it in a file:
         (Windows: in the WSL terminal; Mac or Linux: any terminal)
         nano ~/.forge-token          paste the token, save, then:  chmod 600 ~/.forge-token
  4. Run it:
         cd project-site
         python3 tools/forge_worker.py --token-file ~/.forge-token
     The first time, it builds the training box (tools/forge/Dockerfile): about 10 minutes.

Options:
  --site URL        the website (default https://djp7.pythonanywhere.com)
  --once            train the next approved request (if there is one), then stop
  --memory 48g      the most memory one training may use
  --dry-run         download and unpack the next request, print the docker command, don't run it
"""
import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
IMAGE = 'hyperion-forge'
DATA_HOSTS = ('huggingface.co', 'github.com', 'raw.githubusercontent.com', 'kaggle.com', 'www.kaggle.com', 'zenodo.org',
              'drive.google.com', 'storage.googleapis.com')
DATA_MAX = 20 * 1024 ** 3                 # the most data one request may download
RESULT_MAX = 95 * 1024 ** 2               # the website takes results up to this size
KEPT = os.path.expanduser('~/forge-results')   # results too big for the website wait here, for you to send another way


class Site:
    def __init__(self, base, token):
        self.base, self.token = base.rstrip('/'), token

    def call(self, path, body=None, method=None, raw=None, timeout=60):
        url = self.base + '/hyperion/forge/api/worker/' + path
        data = raw if raw is not None else (json.dumps(body).encode('utf-8') if body is not None else None)
        req = urllib.request.Request(url, data=data, method=method or ('POST' if data is not None else 'GET'))
        req.add_header('Authorization', 'Bearer ' + self.token)
        req.add_header('Content-Type', 'application/octet-stream' if raw is not None else 'application/json')
        with urllib.request.urlopen(req, timeout=timeout) as r:
            got = r.read()
        try:
            return json.loads(got.decode('utf-8'))
        except (ValueError, UnicodeDecodeError):
            return got

    def log(self, rid, lines, progress=None):
        body = {'lines': lines}
        if progress is not None:
            body['progress'] = progress
        try:
            return self.call('log/' + rid, body)
        except (urllib.error.URLError, OSError):
            return {}


def say(text):
    print(time.strftime('%H:%M:%S'), text, flush=True)


def fetch_data(url, dest):
    """The request's data link, downloaded once into dest (read-only for the training)."""
    host = urllib.parse.urlparse(url).hostname or ''
    if not url.startswith('https://') or host.lower() not in DATA_HOSTS:
        raise RuntimeError('the data link isn\'t on an allowed site: ' + url)
    name = os.path.basename(urllib.parse.urlparse(url).path) or 'data'
    path, got = os.path.join(dest, name), 0
    with urllib.request.urlopen(url, timeout=120) as r, open(path, 'wb') as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            got += len(chunk)
            if got > DATA_MAX:
                raise RuntimeError('the data is bigger than %d GB' % (DATA_MAX >> 30))
            f.write(chunk)
    if zipfile.is_zipfile(path):
        unzip(path, dest)
        os.remove(path)
    return got


def unzip(path, dest):
    """Unpack a zip, refusing anything that would land outside dest."""
    root = os.path.realpath(dest)
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            target = os.path.realpath(os.path.join(dest, info.filename))
            if not (target == root or target.startswith(root + os.sep)):
                raise RuntimeError('the zip has a file that points outside its folder: ' + info.filename)
        z.extractall(dest)


def docker_command(job, work, memory, cpus):
    entry = job['entry']
    if entry.endswith('.ipynb'):
        run = ['jupyter', 'nbconvert', '--to', 'notebook', '--execute', '--ExecutePreprocessor.timeout=-1',
               '--output-dir', '/work/out', '--output', 'executed', entry]
    else:
        run = ['python', '-u', entry]
    return ['docker', 'run', '--rm', '--name', 'forge-' + job['id'].lower().replace('_', '-'),
            '--gpus', 'all', '--network', 'none', '--memory', memory, '--cpus', str(cpus), '--pids-limit', '1024',
            '--read-only', '--tmpfs', '/tmp:size=16g,exec', '--tmpfs', '/home/trainer:size=4g,exec',   # exec: torch.compile loads kernels from there
            '--security-opt', 'no-new-privileges', '--cap-drop', 'ALL', '--shm-size', '8g',
            '-e', 'HF_HUB_OFFLINE=1', '-e', 'TRANSFORMERS_OFFLINE=1', '-e', 'FORGE_OUT=/work/out', '-e', 'FORGE_DATA=/work/data',
            '-v', '%s:/work/code:ro' % os.path.join(work, 'code'), '-v', '%s:/work/data:ro' % os.path.join(work, 'data'),
            '-v', '%s:/work/out' % os.path.join(work, 'out'), '-w', '/work/code', IMAGE] + run


def train(site, job, args):
    rid = job['id']
    say('training "%s" (%s, at most %d h)' % (job['title'], job['entry'], job['hours']))
    work = tempfile.mkdtemp(prefix='forge-%s-' % rid)
    for d in ('code', 'data', 'out'):
        os.makedirs(os.path.join(work, d))
    os.chmod(os.path.join(work, 'out'), 0o777)        # the box runs as user 1000
    try:
        upload = os.path.join(work, 'upload' + job['ext'])
        with open(upload, 'wb') as f:
            f.write(site.call('file/' + rid, timeout=300))
        if job['ext'] == '.zip':
            unzip(upload, os.path.join(work, 'code'))
        else:
            shutil.copy(upload, os.path.join(work, 'code', job['entry']))
        if not os.path.exists(os.path.join(work, 'code', job['entry'])):
            raise RuntimeError('there\'s no %s in the upload' % job['entry'])
        if job.get('data_url'):
            site.log(rid, ['[forge] downloading the data: ' + job['data_url']])
            got = fetch_data(job['data_url'], os.path.join(work, 'data'))
            site.log(rid, ['[forge] data ready: %.1f MB' % (got / 1048576)])
        cmd = docker_command(job, work, args.memory, args.cpus)
        if args.dry_run:
            say('would run: ' + shlex.join(cmd))
            say('the files are in ' + work)
            site.call('fail/' + rid, {'why': 'A dry run on the workstation: approve it again to train it for real.'})
            return
        site.log(rid, ['[forge] starting the training box (no internet, the GPU, %s of memory, %d h at most)' % (args.memory, job['hours'])], 1)
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace')
        lines, lock, stop = [], threading.Lock(), threading.Event()

        def reader():
            for line in proc.stdout:
                with lock:
                    lines.append(line.rstrip()[-400:])

        threading.Thread(target=reader, daemon=True).start()
        started, deadline = time.time(), time.time() + job['hours'] * 3600
        while proc.poll() is None:
            time.sleep(10)
            with lock:
                batch, lines[:] = lines[:], []
            spent = (time.time() - started) / (job['hours'] * 3600)
            answer = site.log(rid, batch[-400:], int(min(95, 1 + spent * 94)))
            if time.time() > deadline or (isinstance(answer, dict) and answer.get('stop')):
                stop.set()
                subprocess.run(['docker', 'kill', cmd[cmd.index('--name') + 1]], capture_output=True)
        time.sleep(1)
        with lock:
            site.log(rid, lines[-400:])
        if stop.is_set():
            raise RuntimeError('it ran past its %d hours (or was stopped), so it was ended' % job['hours'])
        if proc.returncode != 0:
            raise RuntimeError('the code stopped with an error (exit code %d): the log says where' % proc.returncode)
        out = os.path.join(work, 'out')
        if not any(files for _, _, files in os.walk(out)):
            raise RuntimeError('it finished, but saved nothing in /work/out')
        result = shutil.make_archive(os.path.join(work, 'result'), 'zip', out)
        size = os.path.getsize(result)
        if size > RESULT_MAX:
            keep(result, rid)
            raise RuntimeError('it trained, but what it saved is %d MB zipped, more than the website can hold (%d MB). '
                               'Dhruv has it and can send it another way.' % (size >> 20, RESULT_MAX >> 20))
        site.log(rid, ['[forge] done: sending the result (%.1f MB)' % (size / 1048576)], 99)
        try:
            with open(result, 'rb') as f:
                site.call('result/' + rid, raw=f.read(), method='PUT', timeout=1800)
        except (urllib.error.URLError, OSError):
            keep(result, rid)
            raise RuntimeError('it trained, but the website couldn\'t take the result right now. Dhruv has it and can send it another way.')
        say('done: "%s"' % job['title'])
    except Exception as e:   # anything at all: tell them, and go on to the next one
        say('failed: %s' % e)
        try:
            site.call('fail/' + rid, {'why': str(e)[:480]})
        except (urllib.error.URLError, OSError):
            pass
    finally:
        if not args.dry_run:
            shutil.rmtree(work, ignore_errors=True)


def keep(result, rid):
    os.makedirs(KEPT, exist_ok=True)
    shutil.copy(result, os.path.join(KEPT, rid + '.zip'))
    say('kept the result in ' + os.path.join(KEPT, rid + '.zip'))


def build_box():
    have = subprocess.run(['docker', 'image', 'inspect', IMAGE], capture_output=True)
    if have.returncode != 0:
        say('building the training box (once, about 10 minutes)…')
        subprocess.run(['docker', 'build', '-t', IMAGE, os.path.join(HERE, 'forge')], check=True)


def main():
    ap = argparse.ArgumentParser(description='Train the Forge requests you approved, on this computer.')
    ap.add_argument('--site', default='https://djp7.pythonanywhere.com')
    ap.add_argument('--token-file', default=os.path.expanduser('~/.forge-token'))
    ap.add_argument('--once', action='store_true')
    ap.add_argument('--memory', default='48g')
    ap.add_argument('--cpus', type=int, default=max(1, (os.cpu_count() or 4) - 2))
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    try:
        token = open(args.token_file, encoding='utf-8').read().strip()
    except OSError:
        sys.exit('No token in %s: make one on the Forge desk (/hyperion/forge/admin) and save it there.' % args.token_file)
    if not shutil.which('docker'):
        sys.exit('Docker isn\'t installed (or isn\'t running). The steps are at the top of this file.')
    if not args.dry_run:
        build_box()
    site = Site(args.site, token)
    say('waiting for approved requests on %s (Ctrl+C stops)' % args.site)
    while True:
        try:
            job = site.call('next', {})
        except urllib.error.HTTPError as e:
            sys.exit('The website said %d: is the token right? (%s)' % (e.code, args.token_file))
        except (urllib.error.URLError, OSError) as e:
            say('the website didn\'t answer (%s): trying again in a minute' % e)
            time.sleep(60)
            continue
        if isinstance(job, dict) and job.get('id'):
            train(site, job, args)
            if args.once or args.dry_run:
                return
        elif args.once or args.dry_run:
            say('nothing approved right now')
            return
        else:
            time.sleep(30)


if __name__ == '__main__':
    main()
