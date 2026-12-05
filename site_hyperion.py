"""Hyperion Lab: test Hyperion (Dhruv's AI chip) from the website, with no Codespace.

PythonAnywhere can't run iverilog or yosys, so the work happens on GitHub: the Lab page sends a job
here, this asks GitHub to start the hyperion repo's Lab workflow, the workflow fetches the job, runs
the tests on a fresh Ubuntu machine and sends back a signed report, and the page shows it.

    /hyperion/chip.js, /hyperion/style.css       the Hyperion pages' shared picture of the chip, and look
    /hyperion/lab/api/status          GET        is the Lab set up on this website?
    /hyperion/lab/api/run             POST       {key, files, which, synth, waves, board, tests, note}: start a run (needs the Lab key)
    /hyperion/lab/api/job/<id>        GET        how a run is going, its report when it's done, and ?since=N: its terminal lines from N on
    /hyperion/lab/api/job/<id>/input  GET        the job itself, for the GitHub runner (?part=run or board: with that part's log key, once)
    /hyperion/lab/api/job/<id>/log    POST       {lines}: what the runner is doing, for the Lab's terminal (needs that run's log key)
    /hyperion/lab/api/job/<id>/report POST       the runner's report, signed with the Lab secret
    /hyperion/lab/api/job/<id>/save   POST       {key}: a change whose tests all passed becomes a pull request

A run's id is long and random: whoever has it can see that run (the Lab page keeps yours). Starting a
run (or saving one to GitHub) needs the Lab key, so strangers can't use up your GitHub runs. Saving
only ever writes the verilog/ and simulation/ files that were tested, on a new branch, as a pull request. The Lab secret is shared with
GitHub (the HYPERION_LAB_SECRET repository secret) and is never sent anywhere: GitHub signs the report
with it and this checks the signature.

The settings live in ~/site-data/hyperion-lab.json, outside this folder. Make them once, in a Bash console:

    python3 site_hyperion.py setup     the GitHub token, and a new Lab key and secret
    python3 site_hyperion.py check     can this website reach GitHub, and does the token work?
    python3 site_hyperion.py show      the Lab key and secret again

Python's standard library only.
"""
import contextlib
import getpass
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.request

try:
    import fcntl
except ImportError:  # not on Linux: one website process at a time anyway
    fcntl = None

HERE = os.path.dirname(os.path.abspath(__file__))
ID = re.compile(r'[A-Za-z0-9_-]{24,64}')
PATH_OK = re.compile(r'(verilog|simulation)/[A-Za-z0-9_][A-Za-z0-9_.-]{0,80}\.v')
MAX_FILES = 12
MAX_CODE = 400 * 1024        # bytes of pasted code in one run
MAX_REPORT = 900 * 1024      # bytes in one report
PER_HOUR = 20                # runs started in an hour
BAD_KEYS = 8                 # wrong keys from one address in an hour, before it has to wait
KEEP_DAYS = 30
KEEP_JOBS = 200
LOG_LINES = 4000             # lines in one run's terminal, at most
LOG_LINE = 400               # characters in one line
LOG_POST = 200               # lines the runner sends at once
LOG_SEND = 500               # lines the page gets at once
MAX_TESTS = 80               # tests picked by name in one run
ANSI = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]|[\x00-\x08\x0b-\x1f\x7f]')
REPO = 'dpatel7-dev/hyperion'
ASSETS = {'/hyperion/chip.js': ('hyperion-chip.js', 'text/javascript; charset=utf-8'),
          '/hyperion/lab.js': ('hyperion-lab.js', 'text/javascript; charset=utf-8'),
          '/hyperion/wave.js': ('hyperion-wave.js', 'text/javascript; charset=utf-8'),
          '/hyperion/style.css': ('hyperion.css', 'text/css; charset=utf-8')}


# ── where things are kept ──────────────────────────────────────────────────────────────────────────

def _data():
    return os.environ.get('SITE_DATA') or os.path.join(os.path.expanduser('~'), 'site-data')


def _jobs():
    path = os.path.join(_data(), 'hyperion-lab')
    os.makedirs(path, exist_ok=True)
    return path


def config_path():
    return os.path.join(_data(), 'hyperion-lab.json')


def config():
    try:
        with open(config_path(), encoding='utf-8') as f:
            cfg = json.load(f)
        return cfg if isinstance(cfg, dict) else {}
    except (OSError, ValueError):
        return {}


def ready(cfg):
    return all(isinstance(cfg.get(k), str) and len(cfg.get(k)) >= 8 for k in ('key', 'token', 'secret'))


def _write(path, obj, private=False):
    tmp = path + '.tmp%d' % os.getpid()
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f)
    if private:
        os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def _job_path(job_id):
    return os.path.join(_jobs(), job_id + '.json')


def load_job(job_id):
    if not ID.fullmatch(job_id or ''):
        return None
    try:
        with open(_job_path(job_id), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def save_job(job):
    _write(_job_path(job['id']), job)


@contextlib.contextmanager
def job_lock(job_id):
    """One change to a run at a time (GitHub's two computers can call at once)."""
    if fcntl is None or not ID.fullmatch(job_id or ''):
        yield
        return
    with open(os.path.join(_jobs(), job_id + '.lock'), 'a') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def _log_path(job_id):
    return os.path.join(_jobs(), job_id + '.log')


def read_log(job_id, since=0):
    """The run's terminal lines from number `since` on, and how many there are."""
    try:
        with open(_log_path(job_id), encoding='utf-8', errors='replace') as f:
            lines = f.read().split('\n')[:-1]
    except OSError:
        return [], 0
    since = max(0, since)
    return lines[since:since + LOG_SEND], len(lines)


def add_log(job_id, lines):
    """Add lines to the run's terminal. Returns how many were kept."""
    with job_lock(job_id):
        _, have = read_log(job_id, 1 << 30)
        room = LOG_LINES - have
        if room <= 0:
            return 0
        clean = [ANSI.sub('', str(x))[:LOG_LINE] for x in lines[:room]]
        if len(lines) > room:
            clean[-1] = '… (the rest of this run\'s lines are in the report and on GitHub)'
        with open(_log_path(job_id), 'a', encoding='utf-8') as f:
            f.write(''.join(c + '\n' for c in clean))
        return len(clean)


def _tidy(now):
    """Forget runs older than KEEP_DAYS, and all but the newest KEEP_JOBS (with their terminals)."""
    folder = _jobs()
    for n in os.listdir(folder):
        if n.endswith(('.log', '.lock')) and not os.path.exists(os.path.join(folder, n.rsplit('.', 1)[0] + '.json')):
            try:
                os.remove(os.path.join(folder, n))
            except OSError:
                pass
    names = [n for n in os.listdir(folder) if n.endswith('.json')]
    stamped = []
    for n in names:
        try:
            stamped.append((os.path.getmtime(os.path.join(folder, n)), n))
        except OSError:
            pass
    stamped.sort(reverse=True)
    for i, (t, n) in enumerate(stamped):
        if i >= KEEP_JOBS or now - t > KEEP_DAYS * 86400:
            try:
                os.remove(os.path.join(folder, n))
            except OSError:
                pass


def _recent_runs(now):
    count = 0
    for n in os.listdir(_jobs()):
        if n.endswith('.json'):
            try:
                if now - os.path.getmtime(os.path.join(_jobs(), n)) < 3600:
                    count += 1
            except OSError:
                pass
    return count


def _bad_key(ip, now, add=False):
    """How many wrong keys this address tried in the last hour (and count one more)."""
    path = os.path.join(_jobs(), 'wrong-keys')
    try:
        with open(path, encoding='utf-8') as f:
            seen = json.load(f)
    except (OSError, ValueError):
        seen = {}
    seen = {k: [t for t in v if now - t < 3600] for k, v in seen.items() if isinstance(v, list)}
    seen = {k: v for k, v in seen.items() if v}
    if add:
        seen.setdefault(ip, []).append(now)
        _write(path, seen)
    return len(seen.get(ip, []))


# ── asking GitHub to start a run ───────────────────────────────────────────────────────────────────

def _github(cfg, method, path, body=None, timeout=20):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request('https://api.github.com' + path, data=data, method=method, headers={
        'Authorization': 'Bearer ' + cfg.get('token', ''), 'Accept': 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'djp7-hyperion-lab', 'Content-Type': 'application/json'})
    return urllib.request.urlopen(req, timeout=timeout)


def explain(e, cfg, detail=None):
    """A GitHub or network error, in plain words, with what to do about it."""
    repo = cfg.get('repo', REPO)
    if isinstance(e, urllib.error.HTTPError):
        if detail is None:
            detail = _detail(e)
        if e.code == 401:
            return 'GitHub didn\'t accept the token (it may have expired). Make a new one and run  python3 site_hyperion.py setup  again.'
        if e.code == 403:
            return 'The token isn\'t allowed to start runs. It needs "Actions: Read and write" for %s. (%s)' % (repo, detail)
        if e.code == 404:
            return ('GitHub can\'t find the Lab workflow. Merge the pull request that adds .github/workflows/lab.yml to %s\'s main branch, '
                    'and check the token can see that repository.' % repo)
        if e.code == 422:
            return 'GitHub didn\'t like the request: %s' % detail
        return 'GitHub answered %d: %s' % (e.code, detail or e.reason)
    text = str(getattr(e, 'reason', e))
    if 'Tunnel connection failed: 403' in text or 'Forbidden' in text:
        return ('PythonAnywhere stopped this website from reaching api.github.com (free accounts can only reach sites on its allowlist). '
                'Ask PythonAnywhere to allow api.github.com: help.pythonanywhere.com/pages/RequestingAllowlistAdditions')
    return 'Couldn\'t reach GitHub: %s' % text


def dispatch(cfg, job_id, site, board=False):
    """Start the Lab workflow for this job. Returns None, or what went wrong in plain words."""
    path = '/repos/%s/actions/workflows/%s/dispatches' % (cfg.get('repo', REPO), cfg.get('workflow', 'lab.yml'))
    inputs = {'job': job_id, 'site': site, 'board': 'yes' if board else 'no'}
    for attempt in (1, 2):
        try:
            with _github(cfg, 'POST', path, {'ref': cfg.get('ref', 'main'), 'inputs': inputs}):
                return None
        except urllib.error.HTTPError as e:
            detail = _detail(e)
            if attempt == 1 and e.code == 422 and 'board' in detail:  # a Lab workflow from before the board check
                inputs.pop('board')
                continue
            return explain(e, cfg, detail)
        except (urllib.error.URLError, OSError) as e:
            return explain(e, cfg)


def _detail(e):
    try:
        return json.loads(e.read().decode('utf-8', 'replace')).get('message', '')
    except Exception:  # noqa: BLE001 (any body at all)
        return ''


def _call(cfg, method, path, body=None):
    with _github(cfg, method, path, body, timeout=30) as r:
        text = r.read().decode('utf-8')
    return json.loads(text) if text.strip() else {}


def open_pull_request(cfg, job, title):
    """The files a run tested, as one commit on a new branch (from the commit it tested), and a pull request."""
    repo, rep = cfg.get('repo', REPO), job.get('report') or {}
    base = rep['commit_full']
    files = [{'path': f['path'], 'mode': '100644', 'type': 'blob', 'content': f['content'] if f['content'].endswith('\n') else f['content'] + '\n'}
             for f in job['files']]
    tree = _call(cfg, 'GET', '/repos/%s/git/commits/%s' % (repo, base))['tree']['sha']
    tree = _call(cfg, 'POST', '/repos/%s/git/trees' % repo, {'base_tree': tree, 'tree': files})['sha']
    s = rep.get('summary') or {}
    message = '%s\n\nTested in the Hyperion Lab: all %d tests passed.\n%s' % (title, s.get('total', 0), rep.get('run_url', ''))
    commit = _call(cfg, 'POST', '/repos/%s/git/commits' % repo, {'message': message.strip(), 'tree': tree, 'parents': [base]})['sha']
    branch = 'lab/%s-%s' % (time.strftime('%Y-%m-%d', time.gmtime(job.get('made') or time.time())), re.sub(r'[^A-Za-z0-9]', '', job['id'])[:8].lower())
    try:
        _call(cfg, 'POST', '/repos/%s/git/refs' % repo, {'ref': 'refs/heads/' + branch, 'sha': commit})
    except urllib.error.HTTPError as e:
        if e.code != 422:
            raise
        _call(cfg, 'PATCH', '/repos/%s/git/refs/heads/%s' % (repo, branch), {'sha': commit, 'force': True})  # an earlier try got this far
    parts = []
    for k, label in (('sim', 'simulation'), ('synth', 'synthesis'), ('check', 'own checks')):
        n = s.get(k + '_pass', 0)
        if n:
            parts.append('%s %d/%d' % (label, n, n))
    body = ['**Tested in the Hyperion Lab: all %d tests passed** (%s).' % (s.get('total', 0), ' · '.join(parts)), '']
    if rep.get('run_url'):
        body.append('Lab run on GitHub: ' + rep['run_url'])
    body.append('Changed: ' + ', '.join('`%s`' % f['path'] for f in job['files']))
    if job.get('note'):
        body.append('Note: ' + job['note'])
    fence = '`' * 3
    text = (rep.get('text') or '')[:50000].replace(fence, '` ` `')
    body += ['', '<details><summary>The Lab report</summary>', '', fence, text, fence, '</details>', '',
             'Saved from the Hyperion Lab. The Tests check runs on this pull request too: merge it when it\'s green.']
    try:
        pr = _call(cfg, 'POST', '/repos/%s/pulls' % repo, {'title': title, 'head': branch, 'base': cfg.get('ref', 'main'), 'body': '\n'.join(body)})
    except urllib.error.HTTPError as e:
        if e.code != 422:
            raise
        owner = repo.split('/')[0]
        found = _call(cfg, 'GET', '/repos/%s/pulls?state=open&head=%s:%s' % (repo, owner, branch))
        if not found:
            raise
        pr = found[0]
    return {'url': pr['html_url'], 'number': pr['number'], 'branch': branch, 'at': int(time.time())}


def explain_save(e, cfg):
    """Why saving to GitHub didn't work, in plain words."""
    if isinstance(e, urllib.error.HTTPError):
        detail = _detail(e)
        if e.code == 403 or (e.code == 404 and 'not accessible' in detail.lower()):
            return ('The GitHub token can start tests but can\'t save changes yet. On GitHub, edit the token (your picture > Settings > '
                    'Developer settings > Fine-grained tokens > hyperion-lab > Edit), set Contents and Pull requests to "Read and write", '
                    'press Update, then press Save again here.')
        if e.code == 404:
            return 'GitHub doesn\'t have the commit this run tested any more. Run it again, then save.'
        return explain(e, cfg, detail)
    return explain(e, cfg)


# ── answers ────────────────────────────────────────────────────────────────────────────────────────

def _send(start_response, status, obj):
    data = json.dumps(obj).encode('utf-8')
    start_response(status, [('Content-Type', 'application/json'), ('Content-Length', str(len(data))), ('Cache-Control', 'no-store'),
                            ('X-Content-Type-Options', 'nosniff')])
    return [data]


def _body(environ, limit):
    try:
        size = int(environ.get('CONTENT_LENGTH') or 0)
    except ValueError:
        size = 0
    if size <= 0 or size > limit:
        return None
    return environ['wsgi.input'].read(size)


def public(job):
    """What anyone with a run's id may see: everything but the pasted code."""
    out = {k: job.get(k) for k in ('id', 'state', 'made', 'started', 'finished', 'which', 'synth', 'waves', 'board', 'tests', 'note', 'error', 'help', 'saved')}
    out['files'] = [{'path': f['path'], 'lines': f['content'].count('\n') + 1} for f in job.get('files', [])]
    out['report'] = job.get('report')
    out['now'] = int(time.time())
    return out


def start_run(environ, start_response, site):
    cfg = config()
    if not ready(cfg):
        return _send(start_response, '503 Service Unavailable', {'error': 'The Lab isn\'t set up on this website yet.', 'help': 'setup'})
    now = time.time()
    ip = (environ.get('HTTP_X_REAL_IP') or environ.get('REMOTE_ADDR') or '?').split(',')[0].strip()
    if _bad_key(ip, now) >= BAD_KEYS:
        return _send(start_response, '429 Too Many Requests', {'error': 'Too many wrong keys. Try again in an hour.'})
    raw = _body(environ, MAX_CODE + 64 * 1024)
    if raw is None:
        return _send(start_response, '413 Payload Too Large', {'error': 'That\'s too much code for one run (%d KB at most).' % (MAX_CODE // 1024)})
    try:
        ask = json.loads(raw.decode('utf-8'))
        assert isinstance(ask, dict)
    except (ValueError, AssertionError, UnicodeDecodeError):
        return _send(start_response, '400 Bad Request', {'error': 'That wasn\'t a Lab request.'})
    if not _key_ok(ask, cfg):
        _bad_key(ip, now, add=True)
        return _send(start_response, '403 Forbidden', {'error': 'That isn\'t the Lab key.', 'help': 'key'})
    files, total = [], 0
    for f in ask.get('files') or []:
        if not isinstance(f, dict):
            return _send(start_response, '400 Bad Request', {'error': 'That wasn\'t a Lab request.'})
        path, content = str(f.get('path', '')).strip(), f.get('content')
        if not PATH_OK.fullmatch(path) or '..' in path:
            return _send(start_response, '400 Bad Request', {'error': '%r isn\'t a Hyperion file. Use verilog/NAME.v or simulation/NAME.v.' % path[:90]})
        if not isinstance(content, str) or not content.strip():
            return _send(start_response, '400 Bad Request', {'error': '%s is empty.' % path})
        total += len(content.encode('utf-8'))
        files.append({'path': path, 'content': content})
    if len(files) > MAX_FILES:
        return _send(start_response, '400 Bad Request', {'error': 'At most %d files in one run.' % MAX_FILES})
    if total > MAX_CODE:
        return _send(start_response, '413 Payload Too Large', {'error': 'That\'s too much code for one run (%d KB at most).' % (MAX_CODE // 1024)})
    if len({f['path'] for f in files}) != len(files):
        return _send(start_response, '400 Bad Request', {'error': 'The same file is in there twice.'})
    tests = ask.get('tests')
    if tests is not None:
        if not isinstance(tests, list) or len(tests) > MAX_TESTS or not all(isinstance(t, str) and 0 < len(t) <= 100 for t in tests):
            return _send(start_response, '400 Bad Request', {'error': 'That isn\'t a list of tests.'})
        tests = list(dict.fromkeys(t.strip() for t in tests))
        if not tests and ask.get('board') is not True:
            return _send(start_response, '400 Bad Request', {'error': 'Pick a test to run, or the board check.'})
    if _recent_runs(now) >= PER_HOUR:
        return _send(start_response, '429 Too Many Requests', {'error': 'That\'s %d runs in the last hour. Give GitHub a break and try again soon.' % PER_HOUR})
    _tidy(now)
    job = {'id': secrets.token_urlsafe(24), 'state': 'waiting', 'made': int(now), 'started': None, 'finished': None,
           'which': 'all' if (ask.get('which') == 'all' or not files) else 'affected', 'synth': ask.get('synth') is not False,
           'waves': ask.get('waves') if ask.get('waves') in ('failed', 'all', 'off') else 'failed', 'board': ask.get('board') is True,
           'tests': tests, 'note': str(ask.get('note') or '')[:500], 'files': files, 'report': None, 'error': None, 'help': None,
           'log_keys': {'run': secrets.token_hex(16), 'board': secrets.token_hex(16)}, 'log_given': {}}
    save_job(job)
    problem = dispatch(cfg, job['id'], cfg.get('site') or site, job['board'])
    if problem:
        job.update(state='failed', error=problem, help='github', finished=int(time.time()))
        save_job(job)
        return _send(start_response, '502 Bad Gateway', public(job))
    return _send(start_response, '200 OK', public(job))


def _key_ok(ask, cfg):
    key = ask.get('key') if isinstance(ask.get('key'), str) else ''
    return hmac.compare_digest(key.encode('utf-8'), cfg['key'].encode('utf-8'))


def save_run(environ, start_response, job_id):
    """A run whose tests all passed, saved to GitHub as a pull request."""
    cfg = config()
    if not ready(cfg):
        return _send(start_response, '503 Service Unavailable', {'error': 'The Lab isn\'t set up on this website yet.', 'help': 'setup'})
    now = time.time()
    ip = (environ.get('HTTP_X_REAL_IP') or environ.get('REMOTE_ADDR') or '?').split(',')[0].strip()
    if _bad_key(ip, now) >= BAD_KEYS:
        return _send(start_response, '429 Too Many Requests', {'error': 'Too many wrong keys. Try again in an hour.'})
    raw = _body(environ, 4096)
    try:
        ask = json.loads((raw or b'').decode('utf-8'))
        assert isinstance(ask, dict)
    except (ValueError, AssertionError, UnicodeDecodeError):
        return _send(start_response, '400 Bad Request', {'error': 'That wasn\'t a Lab request.'})
    if not _key_ok(ask, cfg):
        _bad_key(ip, now, add=True)
        return _send(start_response, '403 Forbidden', {'error': 'That isn\'t the Lab key.', 'help': 'key'})
    job = load_job(job_id)
    if not job:
        return _send(start_response, '404 Not Found', {'error': 'no such run'})
    if job.get('saved'):
        return _send(start_response, '200 OK', {'saved': job['saved']})
    rep = job.get('report') or {}
    if not job.get('files'):
        return _send(start_response, '400 Bad Request', {'error': 'There\'s nothing to save: this run tested Hyperion as it already is.'})
    if job.get('state') != 'done' or not rep.get('ok'):
        return _send(start_response, '409 Conflict', {'error': 'Only a change whose tests all passed can be saved. Fix it, run it again, then save.'})
    if not re.fullmatch(r'[0-9a-f]{40}', str(rep.get('commit_full', ''))):
        return _send(start_response, '409 Conflict', {'error': 'This run is from before the Lab could save changes. Run it again, then save.'})
    asked = ask.get('title') if isinstance(ask.get('title'), str) else ''
    title = re.sub(r'\s+', ' ', asked or job.get('note') or '').strip()[:100] or ('Lab change: ' + ', '.join(f['path'].split('/')[-1] for f in job['files']))[:100]
    try:
        saved = open_pull_request(cfg, job, title)
    except (urllib.error.URLError, OSError) as e:
        return _send(start_response, '502 Bad Gateway', {'error': explain_save(e, cfg)})
    except (KeyError, ValueError, TypeError, IndexError):
        return _send(start_response, '502 Bad Gateway', {'error': 'GitHub gave an answer the Lab didn\'t expect. Try again in a minute.'})
    with job_lock(job_id):
        job = load_job(job_id) or job
        job['saved'] = saved
        save_job(job)
    return _send(start_response, '200 OK', {'saved': saved})


def take_report(environ, start_response, job_id):
    job = load_job(job_id)
    if not job:
        return _send(start_response, '404 Not Found', {'error': 'no such run'})
    cfg = config()
    raw = _body(environ, MAX_REPORT)
    if raw is None:
        return _send(start_response, '413 Payload Too Large', {'error': 'report too big'})
    want = hmac.new(cfg.get('secret', '').encode('utf-8'), job_id.encode('utf-8') + b'\n' + raw, hashlib.sha256).hexdigest()
    if not cfg.get('secret') or not hmac.compare_digest(want, environ.get('HTTP_X_LAB_SIGNATURE', '')):
        return _send(start_response, '403 Forbidden', {'error': 'The signature doesn\'t match. Is HYPERION_LAB_SECRET on GitHub the same as this website\'s Lab secret?'})
    if job.get('state') == 'done':
        return _send(start_response, '409 Conflict', {'error': 'this run already has its report'})
    try:
        report = json.loads(raw.decode('utf-8'))
        assert isinstance(report, dict)
    except (ValueError, AssertionError, UnicodeDecodeError):
        return _send(start_response, '400 Bad Request', {'error': 'that isn\'t a report'})
    with job_lock(job_id):
        job = load_job(job_id) or job
        job.update(state='done', report=report, finished=int(time.time()), started=job.get('started') or int(time.time()))
        save_job(job)
    return _send(start_response, '200 OK', {'ok': True})


def take_log(environ, start_response, job_id):
    """Lines from a GitHub runner, for the Lab's terminal. Only with that run's log key, and only while it runs."""
    job = load_job(job_id)
    if not job:
        return _send(start_response, '404 Not Found', {'error': 'no such run'})
    key = environ.get('HTTP_X_LAB_LOG_KEY', '')
    keys = [k for k in (job.get('log_keys') or {}).values() if isinstance(k, str)]
    if not key or not any(hmac.compare_digest(key.encode(), k.encode()) for k in keys):
        return _send(start_response, '403 Forbidden', {'error': 'not this run\'s log key'})
    if job.get('state') not in ('waiting', 'running'):
        return _send(start_response, '409 Conflict', {'error': 'this run is over'})
    raw = _body(environ, 64 * 1024)
    try:
        lines = json.loads((raw or b'').decode('utf-8')).get('lines')
        assert isinstance(lines, list) and all(isinstance(x, str) for x in lines)
    except (ValueError, AssertionError, AttributeError, UnicodeDecodeError):
        return _send(start_response, '400 Bad Request', {'error': 'that isn\'t a list of lines'})
    return _send(start_response, '200 OK', {'kept': add_log(job_id, lines[:LOG_POST])})


def route(environ, start_response, path, method, site=''):
    """Everything under /hyperion/lab/api/ (and the two shared files). None if it isn't ours."""
    if path in ASSETS and method in ('GET', 'HEAD'):
        name, ctype = ASSETS[path]
        try:
            with open(os.path.join(HERE, 'pages', name), 'rb') as f:
                data = f.read()
        except OSError:
            return None
        start_response('200 OK', [('Content-Type', ctype), ('Content-Length', str(len(data))), ('Cache-Control', 'no-cache')])
        return [data]
    if not path.startswith('/hyperion/lab/api/'):
        return None
    rest = path[len('/hyperion/lab/api/'):].strip('/').split('/')
    if rest == ['status'] and method == 'GET':
        cfg = config()
        return _send(start_response, '200 OK', {'ready': ready(cfg), 'repo': cfg.get('repo', REPO)})
    if rest == ['run']:
        if method != 'POST':
            return _send(start_response, '405 Method Not Allowed', {'error': 'POST only'})
        return start_run(environ, start_response, site)
    if len(rest) >= 2 and rest[0] == 'job':
        job_id = rest[1]
        if len(rest) == 2 and method == 'GET':
            job = load_job(job_id)
            if not job:
                return _send(start_response, '404 Not Found', {'error': 'no such run'})
            out = public(job)
            since = re.fullmatch(r'since=(\d{1,6})', environ.get('QUERY_STRING', ''))
            if since:
                out['log'], out['log_count'] = read_log(job_id, int(since.group(1)))
            return _send(start_response, '200 OK', out)
        if rest[2:] == ['input'] and method == 'GET':
            part = re.fullmatch(r'part=(run|board)', environ.get('QUERY_STRING', ''))
            with job_lock(job_id):
                job = load_job(job_id)
                if not job:
                    return _send(start_response, '404 Not Found', {'error': 'no such run'})
                out = {k: job.get(k) for k in ('id', 'which', 'synth', 'waves', 'board', 'tests', 'note', 'files')}
                given = job.setdefault('log_given', {})
                changed = False
                if part and not given.get(part.group(1)) and (job.get('log_keys') or {}).get(part.group(1)):
                    out['log_key'] = job['log_keys'][part.group(1)]   # each part gets its key once: the first to ask is GitHub
                    given[part.group(1)] = True
                    changed = True
                if job['state'] == 'waiting':
                    job.update(state='running', started=int(time.time()))
                    changed = True
                if changed:
                    save_job(job)
            return _send(start_response, '200 OK', out)
        if rest[2:] == ['log'] and method == 'POST':
            return take_log(environ, start_response, job_id)
        if rest[2:] == ['report'] and method == 'POST':
            return take_report(environ, start_response, job_id)
        if rest[2:] == ['save'] and method == 'POST':
            return save_run(environ, start_response, job_id)
    return _send(start_response, '404 Not Found', {'error': 'not a Lab address'})


# ── setting it up, in a console ────────────────────────────────────────────────────────────────────

WORDS = ('amber', 'anvil', 'atlas', 'badger', 'basil', 'beacon', 'birch', 'bison', 'cactus', 'cedar', 'cobalt', 'comet', 'copper', 'coral',
         'crane', 'delta', 'ember', 'falcon', 'fern', 'fjord', 'gecko', 'glacier', 'harbor', 'hazel', 'heron', 'indigo', 'iris', 'jade',
         'juniper', 'kelp', 'kiwi', 'lagoon', 'lantern', 'lemur', 'lilac', 'lotus', 'lynx', 'maple', 'marble', 'meadow', 'mesa', 'mint',
         'nebula', 'nectar', 'oasis', 'onyx', 'orbit', 'otter', 'panda', 'pebble', 'pixel', 'plume', 'prism', 'quartz', 'quill', 'raven',
         'reef', 'ridge', 'saffron', 'sequoia', 'signal', 'silicon', 'sparrow', 'summit', 'tango', 'thistle', 'tidal', 'topaz', 'tundra',
         'velvet', 'vertex', 'violet', 'walnut', 'willow', 'yonder', 'zephyr', 'zinnia', 'quasar')


def new_key():
    return '-'.join(secrets.choice(WORDS) for _ in range(4)) + '-%02d' % secrets.randbelow(100)


def setup(ask=input, hidden=getpass.getpass, out=print):
    cfg = config()
    out('Hyperion Lab setup. (Settings go in %s, outside the website\'s folder.)\n' % config_path())
    out('1. A GitHub token, so this website can start the Lab workflow.')
    out('   github.com > Settings > Developer settings > Fine-grained tokens > Generate new token')
    out('   Repository access: Only select repositories > %s' % cfg.get('repo', REPO))
    out('   Permissions > Repository: Actions, Contents and Pull requests: Read and write')
    out('   (Actions starts the tests; Contents and Pull requests let the Lab save a change that passed)')
    token = hidden('   Paste it here (it won\'t show as you paste): ').strip()
    if not token and cfg.get('token'):
        token = cfg['token']
        out('   (keeping the token you had)')
    if len(token) < 20:
        out('That doesn\'t look like a token. Nothing was changed.')
        return 1
    out('\n2. The Lab secret, shared with GitHub so the reports can be checked.')
    if cfg.get('secret'):
        secret = ask('   Press Enter to keep this website\'s Lab secret (GitHub already has it), or paste a different one: ').strip() or cfg['secret']
    else:
        secret = ask('   Set up the Lab on your other website already? Paste its Lab secret. Otherwise press Enter: ').strip() or secrets.token_hex(32)
    key = cfg.get('key') or new_key()
    mine = ask('\n3. The Lab key you type on the Lab page. Press Enter for "%s", or type your own (10+ characters): ' % key).strip()
    if mine:
        if len(mine) < 10:
            out('That key is too short. Nothing was changed.')
            return 1
        key = mine
    cfg.update(token=token, secret=secret, key=key, repo=cfg.get('repo', REPO), ref=cfg.get('ref', 'main'), workflow=cfg.get('workflow', 'lab.yml'))
    os.makedirs(_data(), exist_ok=True)
    _write(config_path(), cfg, private=True)
    out('\nSaved. Two things left:\n')
    out('  a) On GitHub: %s > Settings > Secrets and variables > Actions > New repository secret' % cfg['repo'])
    out('     Name:   HYPERION_LAB_SECRET')
    out('     Secret: %s' % secret)
    out('\n  b) Your Lab key, for the Lab page:  %s' % key)
    out('\nThen check it:  python3 site_hyperion.py check')
    return 0


def check(out=print):
    cfg = config()
    if not ready(cfg):
        out('Not set up yet: run  python3 site_hyperion.py setup')
        return 1
    try:
        with _github(cfg, 'GET', '/repos/%s/actions/workflows/%s' % (cfg['repo'], cfg.get('workflow', 'lab.yml'))) as r:
            info = json.loads(r.read().decode('utf-8'))
        out('✓ This website can reach GitHub, the token works, and %s has the Lab workflow (%s).' % (cfg['repo'], info.get('state', '?')))
        out('  Open /hyperion/lab, type your Lab key and press Run.')
        out('  To save passing changes from the Lab, the token also needs Contents and Pull requests: Read and write.')
        return 0
    except (urllib.error.URLError, OSError) as e:
        out('✗ ' + explain(e, cfg))
        return 1


def main(argv):
    what = argv[0] if argv else ''
    if what == 'setup':
        return setup()
    if what == 'check':
        return check()
    if what == 'show':
        cfg = config()
        if not ready(cfg):
            print('Not set up yet: run  python3 site_hyperion.py setup')
            return 1
        print('Lab key:     %s\nLab secret:  %s   (GitHub: HYPERION_LAB_SECRET)\nRepository:  %s' % (cfg['key'], cfg['secret'], cfg['repo']))
        return 0
    print(__doc__.split('The settings live', 1)[1].strip())
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
