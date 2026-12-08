"""Hyperion Lab: test Hyperion (Dhruv's AI chip) from the website, with no Codespace.

PythonAnywhere can't run iverilog or yosys, so the work happens on GitHub: the Lab page sends a job
here, this asks GitHub to start the hyperion repo's Lab workflow, the workflow fetches the job, runs
the tests on a fresh Ubuntu machine and sends back a signed report, and the page shows it.

    /hyperion/chip.js, /hyperion/style.css       the Hyperion pages' shared picture of the chip, and look
    /hyperion/draw.js                            the model pages' and the sim's charts
    /hyperion/lab/api/status          GET        is the Lab set up on this website? (and the Lab secret's id, never the secret)
    /hyperion/lab/api/run             POST       {key, files, which, synth, waves, board, tests, note}: start a run (needs the Lab key)
    /hyperion/lab/api/ping            POST       {key}: check the connection: GitHub answers with a signed report, no tests
    /hyperion/lab/api/tree            GET        ?repo=chip or hardware: every file in that repo (asked of GitHub, kept for 2 minutes)
    /hyperion/lab/api/job/<id>        GET        how a run is going (and what GitHub says), its report when it's done,
                                                 and ?since=N: its terminal lines from N on
    /hyperion/lab/api/job/<id>/input  GET        the job itself, for the GitHub runner (?part=run or board: with that part's log key, once)
    /hyperion/lab/api/job/<id>/log    POST       {lines}: what the runner is doing, for the Lab's terminal (needs that run's log key)
    /hyperion/lab/api/job/<id>/report POST       the runner's report, signed with the Lab secret
    /hyperion/lab/api/job/<id>/save   POST       {key, title}: a change whose tests all passed becomes a pull request (one per repo)
    /hyperion/lab/api/job/<id>/stop   POST       {key}: stop a run (on GitHub too)

Files can be for either repo: the chip (dpatel7-dev/hyperion: verilog/, simulation/) or the board
(dpatel7-dev/hyperion-hardware: rtl/, sim/, boards/), marked {"repo": "hardware"}. A change to the board
always gets the board check, which is what tests it.

While a run is going, the website also looks at it on GitHub (every 12 seconds, when the page asks), so
the Lab can show which step GitHub is on, and so a run whose report never arrives doesn't wait forever:
once GitHub has finished, the run is closed with the reason (nearly always: the Lab secret on GitHub isn't
this website's).

The Lab is hidden: nothing on the website links to it, and /hyperion/lab shows the Sigil, a lock that
opens with the Lab key. The right key gets a cookie (HttpOnly, signed with the Lab secret, 30 days if
"remember", else until the browser closes), and only then are the Lab page and its scripts sent. The
cookie also counts as the key for runs, so the page never needs to keep the key. Wrong keys are counted
like any other (8 an hour from one address). Changing the key or the secret locks every browser out.

A run's id is long and random: whoever has it can see that run (the Lab page keeps yours). Starting a
run (or saving one to GitHub) needs the Lab key (or the Sigil's cookie), so strangers can't use up your
GitHub runs. Saving
only ever writes the verilog/ and simulation/ files that were tested, on a new branch, as a pull request. The Lab secret is shared with
GitHub (the HYPERION_LAB_SECRET repository secret) and is never sent anywhere: GitHub signs the report
with it and this checks the signature.

The settings live in ~/site-data/hyperion-lab.json, outside this folder. Make them once, in a Bash console:

    python3 site_hyperion.py setup     the GitHub token, and a new Lab key and secret
    python3 site_hyperion.py check     can this website reach GitHub, and does the token work?
    python3 site_hyperion.py show      the Lab key and secret again

Python's standard library only.
"""
import calendar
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
HW_REPO = 'dpatel7-dev/hyperion-hardware'
HW_PATH = re.compile(r'(rtl|sim|boards/[a-z0-9_]{1,40})/[A-Za-z0-9_][A-Za-z0-9_.-]{0,80}\.(v|lpf|xdc)')
TRACK_EVERY = 12             # seconds between looks at GitHub, for a run that's going
NO_RUN = 300                 # seconds: if GitHub hasn't started the run by then, it isn't going to
GRACE = 75                   # seconds after GitHub finishes, for the report to arrive
TREE_KEEP = 120              # seconds a repo's file list is kept
TRACKING = True              # look at runs on GitHub (the tests turn this off, and check it with a pretend GitHub)
ASSETS = {'/hyperion/chip.js': ('hyperion-chip.js', 'text/javascript; charset=utf-8'),
          '/hyperion/draw.js': ('hyperion-draw.js', 'text/javascript; charset=utf-8'),
          '/hyperion/lab.js': ('hyperion-lab.js', 'text/javascript; charset=utf-8'),
          '/hyperion/lab-ide.js': ('hyperion-lab-ide.js', 'text/javascript; charset=utf-8'),
          '/hyperion/wave.js': ('hyperion-wave.js', 'text/javascript; charset=utf-8'),
          '/hyperion/style.css': ('hyperion.css', 'text/css; charset=utf-8')}
LOCKED = {'/hyperion/lab.js', '/hyperion/lab-ide.js'}   # only for a browser the Sigil has unlocked
COOKIE = 'hyperion_sigil'
REMEMBER_DAYS = 30
SESSION_HOURS = 12           # a cookie that isn't remembered still runs out (and goes when the browser closes)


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
    return all(isinstance(cfg.get(k), str) and len(cfg.get(k).strip()) >= 8 for k in ('key', 'token', 'secret'))


def secret_of(cfg):
    """The Lab secret, without a space or a new line that came with it when it was pasted."""
    return str(cfg.get('secret') or '').strip()


def secret_id(secret):
    """Which secret this is, without giving it away: the first 8 letters of its SHA-256.
    GitHub's send step prints its own the same way, so the two can be compared."""
    return hashlib.sha256(secret.strip().encode('utf-8')).hexdigest()[:8] if secret else ''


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
    """The files a run tested: for each repo it changed, one commit on a new branch (from the exact commit
    the Lab tested) and a pull request. Returns the first pull request, with every one in "prs"."""
    rep = job.get('report') or {}
    prs = []
    chip = [f for f in job['files'] if f.get('repo', 'chip') == 'chip']
    hw = [f for f in job['files'] if f.get('repo') == 'hardware']
    if chip:
        prs.append(dict(_pull_request(cfg, cfg.get('repo', REPO), rep['commit_full'], chip, job, title), repo=cfg.get('repo', REPO)))
    if hw:
        hw_repo = cfg.get('hardware_repo', HW_REPO)
        prs.append(dict(_pull_request(cfg, hw_repo, rep['board']['hw_commit_full'], hw, job, title), repo=hw_repo))
    first = dict(prs[0])
    first['prs'] = prs
    return first


def _pull_request(cfg, repo, base, chosen, job, title):
    rep = job.get('report') or {}
    files = [{'path': f['path'], 'mode': '100644', 'type': 'blob', 'content': f['content'] if f['content'].endswith('\n') else f['content'] + '\n'}
             for f in chosen]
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
    body.append('Changed: ' + ', '.join('`%s`' % f['path'] for f in chosen))
    if len(chosen) != len(job['files']):
        body.append('The same run also changed the other repo: ' + ', '.join('`%s`' % f['path'] for f in job['files'] if f not in chosen))
    if job.get('note'):
        body.append('Note: ' + job['note'])
    fence = '`' * 3
    text = (rep.get('text') or '')[:50000].replace(fence, '` ` `')
    body += ['', '<details><summary>The Lab report</summary>', '', fence, text, fence, '</details>', '',
             'Saved from the Hyperion Lab. The Tests check runs on this pull request too: merge it when it\'s green.']
    try:
        pr = _call(cfg, 'POST', '/repos/%s/pulls' % repo, {'title': title, 'head': branch, 'base': 'main', 'body': '\n'.join(body)})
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
                    'Developer settings > Fine-grained tokens > hyperion-lab > Edit), make sure both hyperion and hyperion-hardware are '
                    'in its repositories, set Contents and Pull requests to "Read and write", press Update, then press Save again here.')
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
    """What anyone with a run's id may see: everything but the pasted code (and the log keys)."""
    out = {k: job.get(k) for k in ('id', 'state', 'made', 'started', 'finished', 'which', 'synth', 'waves', 'board', 'tests', 'note',
                                   'error', 'help', 'saved', 'ping', 'github', 'bad_reports', 'secret_ids')}
    out['files'] = [dict({'path': f['path'], 'lines': f['content'].count('\n') + 1}, **({'repo': 'hardware'} if f.get('repo') == 'hardware' else {}))
                    for f in job.get('files', [])]
    out['report'] = job.get('report')
    out['now'] = int(time.time())
    return out


def _ip(environ):
    return (environ.get('HTTP_X_REAL_IP') or environ.get('REMOTE_ADDR') or '?').split(',')[0].strip()


def _ask(environ, start_response, cfg, limit=4096):
    """The request's JSON, with the Lab key checked. Returns (ask, None), or (None, the answer to send)."""
    if not ready(cfg):
        return None, _send(start_response, '503 Service Unavailable', {'error': 'The Lab isn\'t set up on this website yet.', 'help': 'setup'})
    now = time.time()
    ip = _ip(environ)
    if _bad_key(ip, now) >= BAD_KEYS:
        return None, _send(start_response, '429 Too Many Requests', {'error': 'Too many wrong keys. Try again in an hour.'})
    raw = _body(environ, limit)
    if raw is None and limit > 4096:
        return None, _send(start_response, '413 Payload Too Large', {'error': 'That\'s too much code for one run (%d KB at most).' % (MAX_CODE // 1024)})
    try:
        ask = json.loads((raw or b'').decode('utf-8'))
        assert isinstance(ask, dict)
    except (ValueError, AssertionError, UnicodeDecodeError):
        return None, _send(start_response, '400 Bad Request', {'error': 'That wasn\'t a Lab request.'})
    if not _key_ok(ask, cfg) and not unlocked(environ, cfg):
        if ask.get('key'):
            _bad_key(ip, now, add=True)
        return None, _send(start_response, '403 Forbidden', {'error': 'That isn\'t the Lab key (or the Sigil\'s cookie ran out: reload the page).', 'help': 'key'})
    return ask, None


def clean_files(given):
    """The files of a run, checked: (files, None), or (None, what's wrong)."""
    files, total = [], 0
    for f in given or []:
        if not isinstance(f, dict):
            return None, 'That wasn\'t a Lab request.'
        path, content, repo = str(f.get('path', '')).strip(), f.get('content'), f.get('repo') or 'chip'
        if repo == 'hardware':
            if not HW_PATH.fullmatch(path) or '..' in path:
                return None, '%r isn\'t a hyperion-hardware file. Use rtl/NAME.v, sim/NAME.v or boards/BOARD/NAME.v.' % path[:90]
        elif repo != 'chip' or not PATH_OK.fullmatch(path) or '..' in path:
            return None, '%r isn\'t a Hyperion file. Use verilog/NAME.v or simulation/NAME.v.' % path[:90]
        if not isinstance(content, str) or not content.strip():
            return None, '%s is empty.' % path
        total += len(content.encode('utf-8'))
        files.append(dict({'path': path, 'content': content}, **({'repo': 'hardware'} if repo == 'hardware' else {})))
    if len(files) > MAX_FILES:
        return None, 'At most %d files in one run.' % MAX_FILES
    if total > MAX_CODE:
        return None, 'That\'s too much code for one run (%d KB at most).' % (MAX_CODE // 1024)
    if len({(f.get('repo', 'chip'), f['path']) for f in files}) != len(files):
        return None, 'The same file is in there twice.'
    return files, None


def new_job(ask, files, tests, now):
    hardware = any(f.get('repo') == 'hardware' for f in files)
    return {'id': secrets.token_urlsafe(24), 'state': 'waiting', 'made': int(now), 'started': None, 'finished': None,
            'which': 'all' if (ask.get('which') == 'all' or not files) else 'affected', 'synth': ask.get('synth') is not False,
            'waves': ask.get('waves') if ask.get('waves') in ('failed', 'all', 'off') else 'failed',
            # a change to the board is only tested by the board check, so it always gets one
            'board': ask.get('board') is True or hardware,
            'tests': tests, 'note': str(ask.get('note') or '')[:500], 'files': files, 'report': None, 'error': None, 'help': None,
            'ping': bool(ask.get('ping')), 'log_keys': {'run': secrets.token_hex(16), 'board': secrets.token_hex(16)}, 'log_given': {}}


def start_run(environ, start_response, site):
    cfg = config()
    ask, answer = _ask(environ, start_response, cfg, MAX_CODE + 64 * 1024)
    if answer:
        return answer
    now = time.time()
    files, problem = clean_files(ask.get('files'))
    if problem:
        code = '413 Payload Too Large' if 'too much code' in problem else '400 Bad Request'
        return _send(start_response, code, {'error': problem})
    tests = ask.get('tests')
    ask.pop('ping', None)
    if tests is not None:
        if not isinstance(tests, list) or len(tests) > MAX_TESTS or not all(isinstance(t, str) and 0 < len(t) <= 100 for t in tests):
            return _send(start_response, '400 Bad Request', {'error': 'That isn\'t a list of tests.'})
        tests = list(dict.fromkeys(t.strip() for t in tests))
        if not tests and ask.get('board') is not True and not any(f.get('repo') == 'hardware' for f in files):
            return _send(start_response, '400 Bad Request', {'error': 'Pick a test to run, or the board check.'})
    return _go(start_response, cfg, new_job(ask, files, tests, now), site, now)


def start_ping(environ, start_response, site):
    """Check the connection: GitHub runs nothing, it just sends back a signed answer. If the website
    takes it, GitHub can reach this website and both have the same Lab secret."""
    cfg = config()
    ask, answer = _ask(environ, start_response, cfg)
    if answer:
        return answer
    now = time.time()
    job = new_job({'ping': True, 'note': 'connection check'}, [], [], now)
    job.update(ping=True, which='none', synth=False, waves='off')
    return _go(start_response, cfg, job, site, now)


def _go(start_response, cfg, job, site, now):
    if _recent_runs(now) >= PER_HOUR:
        return _send(start_response, '429 Too Many Requests', {'error': 'That\'s %d runs in the last hour. Give GitHub a break and try again soon.' % PER_HOUR})
    _tidy(now)
    save_job(job)
    problem = dispatch(cfg, job['id'], cfg.get('site') or site, job['board'])
    if problem:
        job.update(state='failed', error=problem, help='github', finished=int(time.time()))
        save_job(job)
        return _send(start_response, '502 Bad Gateway', public(job))
    return _send(start_response, '200 OK', public(job))


def _sigil_mac(cfg, until):
    """The cookie's signature: the Lab secret and the key both go in, so changing either locks everyone out."""
    k = (secret_of(cfg) + '|' + cfg.get('key', '')).encode('utf-8')
    return hmac.new(k, ('sigil|%d' % until).encode('utf-8'), hashlib.sha256).hexdigest()


def sigil_cookie(cfg, remember, now=None):
    """(the Set-Cookie header's value, when it runs out)"""
    now = int(now or time.time())
    until = now + (REMEMBER_DAYS * 86400 if remember else SESSION_HOURS * 3600)
    value = 'v1.%d.%s' % (until, _sigil_mac(cfg, until))
    attrs = '%s=%s; Path=/hyperion; HttpOnly; Secure; SameSite=Strict' % (COOKIE, value)
    if remember:
        attrs += '; Max-Age=%d' % (REMEMBER_DAYS * 86400)
    return attrs, until


def _cookie(environ, name):
    for part in (environ.get('HTTP_COOKIE') or '').split(';'):
        k, _, v = part.strip().partition('=')
        if k == name:
            return v
    return ''


def unlocked(environ, cfg=None):
    """Has the Sigil unlocked this browser? (its cookie, signed by this website, not run out)"""
    value = _cookie(environ, COOKIE)
    if not value:
        return False
    cfg = cfg if cfg is not None else config()
    if not ready(cfg):
        return False
    m = re.fullmatch(r'v1\.(\d{10})\.([0-9a-f]{64})', value)
    if not m or int(m.group(1)) < time.time():
        return False
    return hmac.compare_digest(m.group(2), _sigil_mac(cfg, int(m.group(1))))


def _same_key(given, key):
    """The Lab key, typed a little loosely: any case, spaces or dots for the dashes."""
    def norm(t):
        return re.sub(r'[\s._]+', '-', (t or '').strip().lower()).encode('utf-8')
    return hmac.compare_digest(norm(given), norm(key))


def sigil_unlock(environ, start_response):
    cfg = config()
    if not ready(cfg):
        return _send(start_response, '503 Service Unavailable', {'error': 'The Lab isn\'t set up on this website yet.', 'help': 'setup'})
    now = time.time()
    ip = _ip(environ)
    tried = _bad_key(ip, now)
    if tried >= BAD_KEYS:
        return _send(start_response, '429 Too Many Requests', {'error': 'Too many wrong keys. The Sigil stays shut for an hour.', 'left': 0})
    try:
        ask = json.loads((_body(environ, 2048) or b'').decode('utf-8'))
        assert isinstance(ask, dict)
    except (ValueError, AssertionError, UnicodeDecodeError):
        return _send(start_response, '400 Bad Request', {'error': 'That wasn\'t a key.'})
    code = ask.get('code') if isinstance(ask.get('code'), str) else ''
    if not code or len(code) > 200 or not _same_key(code, cfg['key']):
        n = _bad_key(ip, now, add=True)
        return _send(start_response, '403 Forbidden', {'error': 'That isn\'t the key.', 'left': max(0, BAD_KEYS - n)})
    cookie, until = sigil_cookie(cfg, bool(ask.get('remember')), now)
    data = json.dumps({'ok': True, 'until': until}).encode('utf-8')
    start_response('200 OK', [('Content-Type', 'application/json'), ('Content-Length', str(len(data))), ('Cache-Control', 'no-store'),
                              ('X-Content-Type-Options', 'nosniff'), ('Set-Cookie', cookie)])
    return [data]


def sigil_lock(start_response):
    data = b'{"ok": true}'
    start_response('200 OK', [('Content-Type', 'application/json'), ('Content-Length', str(len(data))), ('Cache-Control', 'no-store'),
                              ('Set-Cookie', '%s=; Path=/hyperion; HttpOnly; Secure; SameSite=Strict; Max-Age=0' % COOKIE)])
    return [data]


def _key_ok(ask, cfg):
    key = ask.get('key') if isinstance(ask.get('key'), str) else ''
    return hmac.compare_digest(key.encode('utf-8'), cfg['key'].encode('utf-8'))


def save_run(environ, start_response, job_id):
    """A run whose tests all passed, saved to GitHub as a pull request (one for each repo it changed)."""
    cfg = config()
    ask, answer = _ask(environ, start_response, cfg)
    if answer:
        return answer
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
    chip = [f for f in job['files'] if f.get('repo', 'chip') == 'chip']
    hw = [f for f in job['files'] if f.get('repo') == 'hardware']
    if chip and not re.fullmatch(r'[0-9a-f]{40}', str(rep.get('commit_full', ''))):
        return _send(start_response, '409 Conflict', {'error': 'This run is from before the Lab could save changes. Run it again, then save.'})
    board = rep.get('board') or {}
    if hw and not board.get('ok'):
        return _send(start_response, '409 Conflict', {'error': 'A change to the board can only be saved when the board check passed too. Fix it, run it again, then save.'})
    if hw and not re.fullmatch(r'[0-9a-f]{40}', str(board.get('hw_commit_full', ''))):
        return _send(start_response, '409 Conflict', {'error': 'The board check didn\'t say which hyperion-hardware commit it tested. Run it again, then save.'})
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


SECRET_FIX = ('To fix it: on PythonAnywhere, open a Bash console and type  cd ~/project-site && python3 site_hyperion.py show  and copy '
              'the Lab secret. Then on GitHub: dpatel7-dev/hyperion > Settings > Secrets and variables > Actions > HYPERION_LAB_SECRET > '
              'the pencil, paste it, and press Update secret. Then type  ping  in the Lab to check.')


def secret_trouble(job):
    """What to say when GitHub's report didn't match this website's secret."""
    ids = job.get('secret_ids') or {}
    if ids.get('github') and ids.get('site') and ids['github'] == ids['site']:
        return ('GitHub sent a report, but its signature didn\'t match, even though both secrets have the same id (%s). The report '
                'may have been changed on the way. Run it again; if it keeps happening, make a new Lab secret with  python3 '
                'site_hyperion.py setup.' % ids['site'])
    which = ''
    if ids.get('github') and ids.get('site'):
        which = ' (GitHub\'s secret id is %s, this website\'s is %s: they should be the same)' % (ids['github'], ids['site'])
    return ('GitHub ran it, but the website couldn\'t check the report, so it was thrown away: HYPERION_LAB_SECRET on GitHub isn\'t '
            'the same as this website\'s Lab secret%s. %s' % (which, SECRET_FIX))


def take_report(environ, start_response, job_id):
    job = load_job(job_id)
    if not job:
        return _send(start_response, '404 Not Found', {'error': 'no such run'})
    cfg = config()
    raw = _body(environ, MAX_REPORT)
    if raw is None:
        return _send(start_response, '413 Payload Too Large', {'error': 'report too big'})
    secret = secret_of(cfg)
    want = hmac.new(secret.encode('utf-8'), job_id.encode('utf-8') + b'\n' + raw, hashlib.sha256).hexdigest()
    if not secret or not hmac.compare_digest(want, environ.get('HTTP_X_LAB_SIGNATURE', '')):
        # Kept, so the Lab can explain a run whose report never shows up. It doesn't end the run by itself
        # (anyone can send a bad report): the website ends it once GitHub itself says the run is over.
        # A connection check is the exception: it exists to find exactly this, and nothing is lost.
        theirs = environ.get('HTTP_X_LAB_SECRET_ID', '')
        with job_lock(job_id):
            job = load_job(job_id) or job
            if job.get('state') in ('waiting', 'running'):
                job['bad_reports'] = int(job.get('bad_reports') or 0) + 1
                job['secret_ids'] = {'site': secret_id(secret), 'github': theirs if re.fullmatch(r'[0-9a-f]{8}', theirs) else ''}
                if job.get('ping'):
                    job.update(state='failed', error=secret_trouble(job), help='secret', finished=int(time.time()))
                save_job(job)
        return _send(start_response, '403 Forbidden', {'error': 'The signature doesn\'t match. Is HYPERION_LAB_SECRET on GitHub the same as this website\'s Lab secret? '
                                                       '(this website\'s secret id: %s)' % secret_id(secret)})
    if job.get('state') == 'done':
        return _send(start_response, '409 Conflict', {'error': 'this run already has its report'})
    if job.get('state') == 'failed' and job.get('help') == 'stopped':
        return _send(start_response, '409 Conflict', {'error': 'this run was stopped'})
    try:
        report = json.loads(raw.decode('utf-8'))
        assert isinstance(report, dict)
    except (ValueError, AssertionError, UnicodeDecodeError):
        return _send(start_response, '400 Bad Request', {'error': 'that isn\'t a report'})
    with job_lock(job_id):
        job = load_job(job_id) or job
        # a run the website had given up on still gets its report, if it comes after all
        job.update(state='done', report=report, finished=int(time.time()), started=job.get('started') or int(time.time()), error=None, help=None)
        save_job(job)
    return _send(start_response, '200 OK', {'ok': True})


# ── watching a run on GitHub ───────────────────────────────────────────────────────────────────────

def _iso(t):
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))


def _epoch(text):
    try:
        return calendar.timegm(time.strptime(str(text), '%Y-%m-%dT%H:%M:%SZ'))
    except (ValueError, TypeError):
        return None


def find_run(cfg, job):
    """This job's run on GitHub: the Lab workflow puts the job id in the run's name. (A Lab workflow
    from before that is called "Hyperion Lab run": then it's the one that started just after the job.)"""
    repo, wf = cfg.get('repo', REPO), cfg.get('workflow', 'lab.yml')
    got = _call(cfg, 'GET', '/repos/%s/actions/workflows/%s/runs?event=workflow_dispatch&per_page=40&created=%%3E%%3D%s' % (
        repo, wf, _iso(job['made'] - 120)))
    runs = [r for r in (got.get('workflow_runs') or []) if isinstance(r, dict)]
    for r in runs:
        if job['id'] in str(r.get('display_title') or ''):
            return r
    near = [r for r in runs if str(r.get('display_title') or '').strip() == 'Hyperion Lab run' and _epoch(r.get('created_at')) is not None
            and -15 <= _epoch(r['created_at']) - job['made'] <= 120]
    near.sort(key=lambda r: abs(_epoch(r['created_at']) - job['made']))
    return near[0] if near else None


def look_at_github(cfg, job):
    """What GitHub says about this job's run: the run, its jobs and their steps."""
    repo = cfg.get('repo', REPO)
    gh = dict(job.get('github') or {})
    run = _call(cfg, 'GET', '/repos/%s/actions/runs/%d' % (repo, gh['run_id'])) if gh.get('run_id') else find_run(cfg, job)
    if not run:
        return gh
    gh.update(run_id=int(run['id']), url=str(run.get('html_url') or ''), status=str(run.get('status') or ''),
              conclusion=run.get('conclusion'), updated=_epoch(run.get('updated_at')))
    jobs = (_call(cfg, 'GET', '/repos/%s/actions/runs/%d/jobs?per_page=20' % (repo, gh['run_id'])).get('jobs') or [])[:8]
    gh['jobs'] = [{'name': str(j.get('name') or '')[:80], 'status': j.get('status'), 'conclusion': j.get('conclusion'),
                   'url': str(j.get('html_url') or ''), 'started': _epoch(j.get('started_at')), 'finished': _epoch(j.get('completed_at')),
                   'steps': [[str(st.get('name') or '')[:80], st.get('status'), st.get('conclusion')] for st in (j.get('steps') or [])][:30]}
                  for j in jobs if isinstance(j, dict)]
    return gh


def verdict(job, gh, now):
    """A run that's over on GitHub but never sent a report: (why, help), or None while there's still hope."""
    if not gh.get('run_id'):
        if now - job.get('made', now) > NO_RUN:
            return ('GitHub never started the Lab run (5 minutes and nothing). GitHub may be busy: look at the Actions tab of '
                    'dpatel7-dev/hyperion, and run it again.', 'github')
        return None
    if gh.get('status') != 'completed' or now - (gh.get('updated') or now) < GRACE:
        return None
    if job.get('bad_reports'):
        return secret_trouble(job), 'secret'
    if gh.get('conclusion') == 'cancelled':
        return 'It was stopped on GitHub before it finished.', 'stopped'
    send = [j for j in gh.get('jobs') or [] if j.get('name') == 'send']
    if send and send[0].get('conclusion') == 'failure':
        tests = [j for j in gh.get('jobs') or [] if j.get('name') == 'run']
        ran = ' The tests themselves ran (GitHub says: %s).' % tests[0].get('conclusion') if tests and tests[0].get('conclusion') else ''
        return ('GitHub couldn\'t send the report back.%s That\'s nearly always the Lab secret: HYPERION_LAB_SECRET on GitHub '
                'isn\'t the same as this website\'s (or it\'s missing). %s' % (ran, SECRET_FIX), 'secret')
    return ('GitHub finished the run (%s), but no report came back. Open the GitHub run to see what happened.' % (gh.get('conclusion') or '?'), 'github')


def track(job, now=None):
    """Look at a run on GitHub (at most every TRACK_EVERY seconds), and close it if it's over with no report."""
    now = now or time.time()
    if not TRACKING or job.get('state') not in ('waiting', 'running'):
        return job
    cfg = config()
    if not ready(cfg):
        return job
    with job_lock(job['id']):
        job = load_job(job['id']) or job
        if job.get('state') not in ('waiting', 'running') or now - float(job.get('gh_looked') or 0) < TRACK_EVERY:
            return job
        job['gh_looked'] = now
        save_job(job)
    try:
        gh = look_at_github(cfg, job)
        gh.pop('trouble', None)
    except (urllib.error.URLError, OSError, KeyError, ValueError, TypeError) as e:
        gh = dict(job.get('github') or {}, trouble=explain(e, cfg) if isinstance(e, (urllib.error.URLError, OSError)) else 'GitHub gave an odd answer')
    gh['looked'] = int(now)
    with job_lock(job['id']):
        job = load_job(job['id']) or job
        if job.get('state') not in ('waiting', 'running'):
            return job
        job['github'] = gh
        why = verdict(job, gh, now)
        if why:
            job.update(state='failed', error=why[0], help=why[1], finished=int(now))
        save_job(job)
    return job


def stop_run(environ, start_response, job_id):
    """Stop a run: here, and on GitHub (if it has started there)."""
    cfg = config()
    ask, answer = _ask(environ, start_response, cfg)
    if answer:
        return answer
    job = load_job(job_id)
    if not job:
        return _send(start_response, '404 Not Found', {'error': 'no such run'})
    if job.get('state') not in ('waiting', 'running'):
        return _send(start_response, '409 Conflict', {'error': 'This run is already over.'})
    note = ''
    try:
        gh = job.get('github') or {}
        run_id = gh.get('run_id') or (find_run(cfg, job) or {}).get('id')
        if run_id:
            with _github(cfg, 'POST', '/repos/%s/actions/runs/%d/cancel' % (cfg.get('repo', REPO), int(run_id))):
                pass
        else:
            note = ' (GitHub hadn\'t started it yet: if it starts now, it will find the run stopped and send nothing back)'
    except urllib.error.HTTPError as e:
        if e.code != 409:   # 409: GitHub had already finished it
            note = ' (GitHub didn\'t stop it: %s)' % explain(e, cfg)
    except (urllib.error.URLError, OSError) as e:
        note = ' (couldn\'t reach GitHub: %s)' % explain(e, cfg)
    with job_lock(job_id):
        job = load_job(job_id) or job
        if job.get('state') in ('waiting', 'running'):
            job.update(state='failed', error='You stopped it.' + note, help='stopped', finished=int(time.time()))
            save_job(job)
    return _send(start_response, '200 OK', public(job))


# ── every file in a repo, for the Lab's file list ──────────────────────────────────────────────────

def repo_tree(which):
    """Every file in the chip's repo or the board's, at the newest commit on main (kept for TREE_KEEP s).
    With the token, GitHub allows 5,000 of these an hour; a browser on its own gets 60."""
    cfg = config()
    repo = cfg.get('hardware_repo', HW_REPO) if which == 'hardware' else cfg.get('repo', REPO)
    path = os.path.join(_jobs(), 'tree-%s.json' % which)
    now = time.time()
    try:
        with open(path, encoding='utf-8') as f:
            kept = json.load(f)
        if now - kept.get('at', 0) < TREE_KEEP and kept.get('repo') == repo:
            return kept
    except (OSError, ValueError):
        kept = None
    if not ready(cfg):
        raise OSError('not set up')
    head = _call(cfg, 'GET', '/repos/%s/commits/main' % repo)
    sha = head['sha']
    tree = _call(cfg, 'GET', '/repos/%s/git/trees/%s?recursive=1' % (repo, sha))
    files = [{'path': t['path'], 'size': int(t.get('size') or 0)} for t in tree.get('tree') or [] if t.get('type') == 'blob'][:3000]
    message = str(((head.get('commit') or {}).get('message') or '')).split('\n')[0][:200]
    out = {'repo': repo, 'which': which, 'sha': sha, 'message': message, 'files': files, 'paths': [f['path'] for f in files], 'at': int(now)}
    _write(path, out)
    return out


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
        if path in LOCKED and not unlocked(environ):
            return _send(start_response, '404 Not Found', {'error': 'not here'})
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
        return _send(start_response, '200 OK', {'ready': ready(cfg), 'repo': cfg.get('repo', REPO), 'hardware_repo': cfg.get('hardware_repo', HW_REPO),
                                                'secret_id': secret_id(secret_of(cfg)) if ready(cfg) else ''})
    if rest == ['unlock']:
        if method != 'POST':
            return _send(start_response, '405 Method Not Allowed', {'error': 'POST only'})
        return sigil_unlock(environ, start_response)
    if rest == ['lock']:
        if method != 'POST':
            return _send(start_response, '405 Method Not Allowed', {'error': 'POST only'})
        return sigil_lock(start_response)
    if rest == ['run']:
        if method != 'POST':
            return _send(start_response, '405 Method Not Allowed', {'error': 'POST only'})
        return start_run(environ, start_response, site)
    if rest == ['ping']:
        if method != 'POST':
            return _send(start_response, '405 Method Not Allowed', {'error': 'POST only'})
        return start_ping(environ, start_response, site)
    if rest == ['tree'] and method == 'GET':
        which = re.fullmatch(r'repo=(chip|hardware)', environ.get('QUERY_STRING', '') or 'repo=chip')
        if not which:
            return _send(start_response, '400 Bad Request', {'error': 'repo=chip or repo=hardware'})
        try:
            return _send(start_response, '200 OK', repo_tree(which.group(1)))
        except (urllib.error.URLError, OSError, KeyError, ValueError, TypeError):
            return _send(start_response, '503 Service Unavailable', {'error': 'The website couldn\'t ask GitHub for the file list.'})
    if len(rest) >= 2 and rest[0] == 'job':
        job_id = rest[1]
        if len(rest) == 2 and method == 'GET':
            job = load_job(job_id)
            if not job:
                return _send(start_response, '404 Not Found', {'error': 'no such run'})
            job = track(job)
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
                out = {k: job.get(k) for k in ('id', 'which', 'synth', 'waves', 'board', 'tests', 'note', 'files', 'ping')}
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
        if rest[2:] == ['stop'] and method == 'POST':
            return stop_run(environ, start_response, job_id)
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
    out('   Repository access: Only select repositories > %s and %s' % (cfg.get('repo', REPO), cfg.get('hardware_repo', HW_REPO)))
    out('   Permissions > Repository: Actions, Contents and Pull requests: Read and write')
    out('   (Actions starts the tests; Contents and Pull requests let the Lab save a change that passed, to either repo)')
    token = hidden('   Paste it here (it won\'t show as you paste): ').strip()
    if not token and cfg.get('token'):
        token = cfg['token']
        out('   (keeping the token you had)')
    if len(token) < 20:
        out('That doesn\'t look like a token. Nothing was changed.')
        return 1
    out('\n2. The Lab secret, shared with GitHub so the reports can be checked.')
    if cfg.get('secret'):
        secret = ask('   Press Enter to keep this website\'s Lab secret (GitHub already has it), or paste a different one: ').strip() or secret_of(cfg)
    else:
        secret = ask('   Set up the Lab on your other website already? Paste its Lab secret. Otherwise press Enter: ').strip() or secrets.token_hex(32)
    key = cfg.get('key') or new_key()
    mine = ask('\n3. The Lab key you type on the Lab page. Press Enter for "%s", or type your own (10+ characters): ' % key).strip()
    if mine:
        if len(mine) < 10:
            out('That key is too short. Nothing was changed.')
            return 1
        key = mine
    cfg.update(token=token, secret=secret.strip(), key=key, repo=cfg.get('repo', REPO), ref=cfg.get('ref', 'main'), workflow=cfg.get('workflow', 'lab.yml'),
               hardware_repo=cfg.get('hardware_repo', HW_REPO))
    os.makedirs(_data(), exist_ok=True)
    _write(config_path(), cfg, private=True)
    out('\nSaved. Two things left:\n')
    out('  a) On GitHub: %s > Settings > Secrets and variables > Actions > New repository secret' % cfg['repo'])
    out('     Name:   HYPERION_LAB_SECRET')
    out('     Secret: %s' % secret.strip())
    out('     (only the hyperion repo needs it: the board check is part of its Lab run)')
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
        out('  This website\'s Lab secret id: %s (GitHub\'s send step prints its own: they should match)' % secret_id(secret_of(cfg)))
        out('  Last check: open /hyperion/lab, sign in with your Lab key and type  ping  in the terminal. In about a minute it')
        out('  says whether GitHub has the same Lab secret as this website.')
        out('  To save passing changes from the Lab, the token also needs Contents and Pull requests: Read and write,')
        out('  on both %s and %s.' % (cfg['repo'], cfg.get('hardware_repo', HW_REPO)))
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
        print('Lab key:     %s\nLab secret:  %s   (GitHub: HYPERION_LAB_SECRET in %s)\nSecret id:   %s   (GitHub\'s send step prints its own)\nRepository:  %s' % (
            cfg['key'], secret_of(cfg), cfg['repo'], secret_id(secret_of(cfg)), cfg['repo']))
        return 0
    print(__doc__.split('The settings live', 1)[1].strip())
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
