"""Helios on the website: free keys for Helios (and only Helios), the Helios app in the browser, and the gateway they
both use to reach the Hyperion models on Dhruv's RunPod endpoints.

What a person does (no setup on their side):
  1. Opens /helios/app (or /helios/key), types their email, and types the 6-digit code it sends them. That signs them
     in (a cookie for /helios only) and makes their Helios account the first time.
  2. Talks to the models right there in the app; or presses "Make a key" and gets a key (hel_..., shown once) for the
     Helios app on their own computer: `helios login`, then paste it.
  Anyone can have one. Each account gets a number of requests a day, the whole website gets a number a day, and
  there's a monthly spending cap, so a crowd can't run up Dhruv's RunPod bill.

What the key opens is Helios's gateway, /helios/v1/ (and nothing else on the website):
    GET  /helios/v1/me                 who you are, today's use and your limit, the models
    GET  /helios/v1/models             the models (OpenAI-style list)
    POST /helios/v1/chat/completions   Phaethon-Nyx or Phaethon-Code-Nyx (OpenAI-style). It may answer 202 with a job:
    GET  /helios/v1/chat/jobs/<id>         ask again there until it's done (a model that's asleep takes a few minutes)
    POST /helios/v1/run                Kepler, Hermes and Orion: {"input": {"do": ...}}, 202-style the same way:
    GET  /helios/v1/status/<id>            {"id", "status", "output"} until COMPLETED
    POST /helios/v1/peachytime         wake a model before asking it ({"model": "all"})
An enterprise key works on the same addresses (the website passes it to its own gateway), so the app needs one
address for both.

Setting up, once, in a PythonAnywhere Bash console:

    cd ~/project-site
    python3 site_helios.py setup     your RunPod key and the Nyx endpoints, and the limits
    python3 site_helios.py show      what's set up (never the key), and how much was used
    python3 site_helios.py check     can this website reach RunPod, and do the endpoints answer?
    python3 site_helios.py people    the accounts (masked addresses), newest first
    python3 site_helios.py off ADDRESS-OR-KEY-START    turn an account off (on: turn it back on)
    python3 site_helios.py limit ADDRESS-OR-KEY-START N    that account's requests a day

The codes go out through the Forge's email (python3 site_forge.py mail sets it up).

Where things are kept: ~/site-data/helios/ (only you can read it; every file 0600). Addresses aren't kept: an
account knows its address only as a keyed hash (to find it again when you sign in) and a masked form (d•••@gmail.com).
A code waiting to be typed keeps the address for its 15 minutes, to resend it.
  helios.json     the setup: RunPod key, endpoints, limits, the hashing secret
  accounts.json   accounts: masked address, key's start and hash, limit, made, last used, off or not
  sessions.json   signed-in browsers (hashes of their cookies), 30 days each
  pending.json    codes waiting to be typed (hashed)
  usage.json      requests per account per day, the website's per day, and the month's spending
  jobs.json       whose RunPod job is whose (so nobody can read another's), a day at a time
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

try:
    import fcntl
except ImportError:
    fcntl = None

import site_aegis
import site_forge

HERE = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.join(HERE, 'apps', 'helios', 'app')     # the Helios app: the same files as `helios app` on a computer
API = site_aegis.API
COOKIE = 'helios'
SESSION_DAYS = 30
CODE_MINUTES = 15
CODE_TRIES = 5
RESENDS = 3
RESEND_WAIT = 45
CODES_PER_IP = 6             # codes asked for from one address in an hour
CODES_PER_MAIL = 4           # codes sent to one email address in an hour
CODES_ALL = 150              # codes the website sends in an hour (Gmail's daily limit stays far off)
BAD_CODES = 20               # wrong codes from one address in an hour
BAD_KEYS = 30                # wrong keys from one address in an hour
WAIT = 4                     # seconds a request waits for a model before it hands back a job to ask about (few workers here)
RETRY = 5
AGAIN = 90                   # seconds before the same endpoint is woken again
MAX_CHAT = 1024 * 1024
MAX_RUN = 4 * 1024 * 1024
MAX_TOKENS = 4096
DEFAULTS = {'per_day': 100, 'all_per_day': 3000, 'month_cap': 30.0,
            'rates': {'phaethon': 1.99, 'code': 3.99, 'hyperion': 0.30}}   # dollars an hour while each endpoint works
MODELS = {
    'phaethon-nyx': {'endpoint': 'phaethon', 'kind': 'chat', 'name': 'Phaethon-Nyx', 'line': 'nyx',
                     'about': 'Talks, and uses Kepler, Hermes and Orion as tools.'},
    'phaethon-code-nyx': {'endpoint': 'code', 'kind': 'chat', 'name': 'Phaethon-Code-Nyx', 'line': 'nyx',
                          'about': 'The coder.'},
    'hyperion-nyx': {'endpoint': 'hyperion', 'kind': 'run', 'name': 'Kepler, Hermes and Orion', 'line': 'nyx',
                     'about': 'The exact calculator and trader, the pilots, the planner.'},
}
ENDPOINTS = ('phaethon', 'code', 'hyperion')
MAIN = 'https://djp7.pythonanywhere.com'    # the main website; a copy (the backup, DiceWebWorkaround) has its own keys
KEY = re.compile(r'hel_([a-z0-9]{8})_([A-Za-z0-9_-]{43})')
EMAIL = site_forge.EMAIL
NOT_COUNTED = ('tools', 'peachytime', 'health', 'catalogue')     # what a run can ask for without using up a request
FILE = re.compile(r'[a-z0-9][a-z0-9.-]{0,40}\.(js|css|svg|png|webmanifest)')
TYPES = {'js': 'text/javascript; charset=utf-8', 'css': 'text/css; charset=utf-8', 'svg': 'image/svg+xml', 'png': 'image/png',
         'webmanifest': 'application/manifest+json', 'html': 'text/html; charset=utf-8'}
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; font-src 'self'; "
       "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


# ── where things are kept ──────────────────────────────────────────────────────────────────────────────────────
def home():
    return os.environ.get('HELIOS_HOME') or os.path.join(os.path.expanduser('~'), 'site-data', 'helios')


def _path(name):
    return os.path.join(home(), name)


def _read(name, default):
    try:
        with open(_path(name), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write(name, obj):
    os.makedirs(home(), mode=0o700, exist_ok=True)
    with contextlib.suppress(OSError):
        os.chmod(home(), 0o700)
    tmp = _path(name + '.%d.tmp' % os.getpid())
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(obj, f, indent=1)
    os.replace(tmp, _path(name))


@contextlib.contextmanager
def _locked():
    os.makedirs(home(), mode=0o700, exist_ok=True)
    fd = os.open(_path('.lock'), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        if fcntl:
            fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        if fcntl:
            fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def config():
    return _read('helios.json', {})


def limits(cfg=None):
    cfg = cfg if cfg is not None else config()
    got = dict(DEFAULTS, **{k: v for k, v in (cfg.get('limits') or {}).items() if v is not None})
    got['rates'] = dict(DEFAULTS['rates'], **((cfg.get('limits') or {}).get('rates') or {}))
    return got


def _secret():
    """The website's own secret for hashing addresses (made once)."""
    with _locked():
        cfg = config()
        if not cfg.get('secret'):
            cfg['secret'] = secrets.token_hex(32)
            _write('helios.json', cfg)
        return cfg['secret']


def mail_id(addr):
    """An address, as the website keeps it: a keyed hash (it can find the account again, but can't read the address)."""
    return hmac.new(_secret().encode('utf-8'), ('mail|' + addr.strip().lower()).encode('utf-8'), hashlib.sha256).hexdigest()


sha = site_aegis.sha
_ip = site_aegis._ip
_body = site_aegis._body
_mask = site_forge._mask
HEADERS = [('Cache-Control', 'no-store'), ('X-Content-Type-Options', 'nosniff'), ('Referrer-Policy', 'same-origin'),
           ('X-Frame-Options', 'DENY')]


def _json(environ, limit=16384):
    raw = _body(environ, limit)
    if raw is None:
        return None
    try:
        out = json.loads(raw.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return None
    return out if isinstance(out, dict) else None


def _send(start_response, status, obj, extra=()):
    data = json.dumps(obj).encode('utf-8')
    start_response(status, [('Content-Type', 'application/json'), ('Content-Length', str(len(data)))] + HEADERS + list(extra))
    return [data]


def _count(name, key, now, add=False, window=3600):
    with _locked():
        seen = {k: [t for t in v if now - t < window] for k, v in _read(name, {}).items() if isinstance(v, list)}
        seen = {k: v for k, v in seen.items() if v}
        if add:
            seen.setdefault(key, []).append(now)
        _write(name, seen)
        return len(seen.get(key, []))


def _day(now):
    return time.strftime('%Y-%m-%d', time.gmtime(now))


def _month(now):
    return time.strftime('%Y-%m', time.gmtime(now))


# ── accounts and keys ──────────────────────────────────────────────────────────────────────────────────────────
def new_key():
    prefix = ''.join(secrets.choice('abcdefghijkmnpqrstuvwxyz23456789') for _ in range(8))
    return prefix, 'hel_%s_%s' % (prefix, secrets.token_urlsafe(32))


def account_for_mail(addr, make=False, now=None):
    """(account id, account) for an address; made the first time if make."""
    mid = mail_id(addr)
    with _locked():
        accts = _read('accounts.json', {})
        for aid, a in accts.items():
            if hmac.compare_digest(a.get('mail', ''), mid):
                return aid, a
        if not make:
            return None, None
        aid = secrets.token_hex(8)
        accts[aid] = {'mail': mid, 'shown': _mask(addr.strip().lower()), 'made': int(now or time.time()), 'prefix': None, 'hash': None,
                      'key_made': None, 'per_day': None, 'off': False, 'used': None}
        _write('accounts.json', accts)
        return aid, accts[aid]


def make_key(aid, now=None):
    """A new key for the account (the old one stops working). Returned once; kept only as a hash."""
    prefix, key = new_key()
    with _locked():
        accts = _read('accounts.json', {})
        if aid not in accts:
            return None
        accts[aid].update(prefix=prefix, hash=sha(key), key_made=int(now or time.time()))
        _write('accounts.json', accts)
    return key


def account_for_key(key):
    m = KEY.fullmatch(str(key or ''))
    if not m:
        return None, None
    for aid, a in _read('accounts.json', {}).items():
        if a.get('prefix') == m.group(1) and a.get('hash') and hmac.compare_digest(a['hash'], sha(key)):
            return aid, a
    return None, None


def find(text):
    """An account by its address or its key's start (for the console)."""
    text = str(text or '').strip()
    if '@' in text:
        return account_for_mail(text)
    m = re.fullmatch(r'(?:hel_)?([a-z0-9]{8}).*', text)
    for aid, a in _read('accounts.json', {}).items():
        if m and a.get('prefix') == m.group(1):
            return aid, a
    return None, None


def forget(aid):
    """An account, its key and its sign-ins: gone."""
    with _locked():
        accts = _read('accounts.json', {})
        accts.pop(aid, None)
        _write('accounts.json', accts)
        sess = {k: v for k, v in _read('sessions.json', {}).items() if v.get('acct') != aid}
        _write('sessions.json', sess)
        u = _read('usage.json', {})
        u.pop(aid, None)
        _write('usage.json', u)


# ── sign-in: an email code, then a cookie ──────────────────────────────────────────────────────────────────────
def _code_mail(addr, code):
    return site_forge.send_mail(addr, 'Your Helios code: %s' % code,
                                'Your code for Helios is:\n\n    %s\n\nType it where you asked for it. It works for %d minutes.\n\n'
                                'If you didn\'t ask for this, ignore this email: nothing happens without the code.\n' % (code, CODE_MINUTES),
                                sender='Helios')


def ask_code(addr, ip, now):
    """Send a sign-in code. (pending id, None) or (None, (status, why))."""
    addr = str(addr or '').strip()
    if not EMAIL.fullmatch(addr) or len(addr) > 254:
        return None, ('400 Bad Request', 'That doesn\'t look like an email address.')
    if not site_forge.mail_on():
        return None, ('503 Service Unavailable', 'Sign-in by email isn\'t set up on this website yet.')
    if _count('codes-ip.json', ip, now) >= CODES_PER_IP or _count('codes-all.json', 'all', now) >= CODES_ALL:
        return None, ('429 Too Many Requests', 'Too many codes asked for just now. Try again in an hour.')
    mk = mail_id(addr)[:24]
    if _count('codes-mail.json', mk, now) >= CODES_PER_MAIL:
        return None, ('429 Too Many Requests', 'That address has had a few codes already. Look for them, or try again in an hour.')
    code = '%06d' % secrets.randbelow(10 ** 6)
    pid = secrets.token_urlsafe(12)
    with _locked():
        pend = {k: v for k, v in _read('pending.json', {}).items() if v['until'] > now}
        pend[pid] = {'mail': addr, 'code': sha(pid + '|' + code), 'until': int(now + CODE_MINUTES * 60), 'tries': 0, 'sends': 1, 'sent': int(now)}
        _write('pending.json', pend)
    for name, key in (('codes-ip.json', ip), ('codes-all.json', 'all'), ('codes-mail.json', mk)):
        _count(name, key, now, add=True)
    if not _code_mail(addr, code):
        with _locked():
            pend = _read('pending.json', {})
            pend.pop(pid, None)
            _write('pending.json', pend)
        return None, ('502 Bad Gateway', 'The email didn\'t go out. Try again in a minute.')
    return pid, None


def resend(pid, ip, now):
    with _locked():
        pend = _read('pending.json', {})
        p = pend.get(str(pid))
        if not p or p['until'] < now:
            return ('404 Not Found', 'That sign-in ran out. Start again.')
        if p['sends'] > RESENDS:
            return ('429 Too Many Requests', 'That\'s all the codes for this sign-in. Start again in a while.')
        if now - p['sent'] < RESEND_WAIT:
            return ('429 Too Many Requests', 'Give the first one a moment (%d seconds).' % (RESEND_WAIT - (now - p['sent'])))
        code = '%06d' % secrets.randbelow(10 ** 6)
        p.update(code=sha(pid + '|' + code), sends=p['sends'] + 1, sent=int(now), until=int(now + CODE_MINUTES * 60), tries=0)
        _write('pending.json', pend)
        addr = p['mail']
    if _count('codes-all.json', 'all', now) >= CODES_ALL:
        return ('429 Too Many Requests', 'Too many codes asked for just now. Try again in an hour.')
    _count('codes-all.json', 'all', now, add=True)
    return None if _code_mail(addr, code) else ('502 Bad Gateway', 'The email didn\'t go out. Try again in a minute.')


def check_code(pid, code, ip, now):
    """(address, None) when the code is right (the pending sign-in is used up), else (None, (status, why))."""
    if _count('bad-codes.json', ip, now) >= BAD_CODES:
        return None, ('429 Too Many Requests', 'Too many wrong codes. Try again in an hour.')
    code = re.sub(r'\D', '', str(code or ''))
    with _locked():
        pend = _read('pending.json', {})
        p = pend.get(str(pid))
        if not p or p['until'] < now:
            return None, ('404 Not Found', 'That code ran out. Ask for a new one.')
        if len(code) == 6 and hmac.compare_digest(p['code'], sha(str(pid) + '|' + code)):
            pend.pop(pid)
            _write('pending.json', pend)
            return p['mail'], None
        p['tries'] += 1
        if p['tries'] >= CODE_TRIES:
            pend.pop(pid)
        _write('pending.json', pend)
        left = CODE_TRIES - p['tries']
    _count('bad-codes.json', ip, now, add=True)
    return None, ('403 Forbidden', 'That\'s not the code.' + (' %d more tries.' % left if left > 0 else ' Ask for a new one.'))


def new_session(aid, now):
    token = secrets.token_urlsafe(32)
    with _locked():
        sess = {k: v for k, v in _read('sessions.json', {}).items() if v['until'] > now}
        sess[sha(token)] = {'acct': aid, 'until': int(now + SESSION_DAYS * 86400), 'made': int(now)}
        _write('sessions.json', sess)
    return token


def _cookie(environ):
    for part in (environ.get('HTTP_COOKIE') or '').split(';'):
        k, _, v = part.strip().partition('=')
        if k == COOKIE:
            return v
    return ''


def _secure(environ):
    return environ.get('wsgi.url_scheme') == 'https' or environ.get('HTTP_X_FORWARDED_PROTO') == 'https'


def here(environ):
    """This website's own address: the main one, or the backup's (it has its own accounts and keys)."""
    host = (environ.get('HTTP_HOST') or environ.get('SERVER_NAME') or '').strip().lower()
    if not re.fullmatch(r'[a-z0-9][a-z0-9.-]{0,200}(:[0-9]{1,5})?', host):
        return MAIN
    return ('https://' if _secure(environ) else 'http://') + host


def copy_of(environ):
    """'backup' on the backup website (its workaround.py says so), else 'main'."""
    return 'backup' if environ.get('djp7.copy') == 'backup' else 'main'


def login_line(environ):
    """What to type on a computer for a key made here: the backup's key works on the backup only, so Helios needs
    its address too."""
    site = here(environ)
    return 'helios login' if site == MAIN or copy_of(environ) == 'main' else 'helios login ' + site


def set_cookie(environ, token, days=SESSION_DAYS):
    return ('Set-Cookie', '%s=%s; Path=/helios; Max-Age=%d; HttpOnly; SameSite=Lax%s' % (COOKIE, token, days * 86400, '; Secure' if _secure(environ) else ''))


def _app_call(environ):
    """The app's own request (not another website's): it says so in a header no other website can send, and if
    the browser says where it comes from, it's here."""
    if environ.get('HTTP_X_HELIOS') != 'app':
        return False
    origin = environ.get('HTTP_ORIGIN')
    if not origin:
        return True
    host = environ.get('HTTP_HOST') or ''
    return origin in ('https://' + host, 'http://' + host)


def session_account(environ, now=None):
    """(account id, account, session hash) for a signed-in browser making the app's own request."""
    token = _cookie(environ)
    if not token or not _app_call(environ):
        return None, None, None
    s = _read('sessions.json', {}).get(sha(token))
    if not s or s['until'] < (now or time.time()):
        return None, None, None
    a = _read('accounts.json', {}).get(s['acct'])
    return (s['acct'], a, sha(token)) if a else (None, None, None)


def end_session(h):
    with _locked():
        sess = _read('sessions.json', {})
        sess.pop(h, None)
        _write('sessions.json', sess)


# ── use and spending ───────────────────────────────────────────────────────────────────────────────────────────
def used_today(aid, now):
    return int(_read('usage.json', {}).get(aid, {}).get(_day(now), 0))


def all_today(now):
    return int(_read('usage.json', {}).get('_all', {}).get(_day(now), 0))


def spend(now):
    return float(_read('usage.json', {}).get('_spend', {}).get(_month(now), 0.0))


def _use(aid, now):
    day = _day(now)
    old = _day(now - 60 * 86400)
    with _locked():
        u = _read('usage.json', {})
        for k in (aid, '_all'):
            mine = {d: n for d, n in u.get(k, {}).items() if d >= old}
            mine[day] = mine.get(day, 0) + 1
            u[k] = mine
        _write('usage.json', u)
        accts = _read('accounts.json', {})
        if aid in accts:
            accts[aid]['used'] = int(now)
            _write('accounts.json', accts)


def _charge(cfg, jid, st, now):
    """Add a finished job's GPU (or CPU) time to the month's spending, once."""
    with _locked():
        jobs = _read('jobs.json', {})
        j = jobs.get(jid)
        if not j or j.get('charged') is not None:
            return 0.0
        rate = float(limits(cfg)['rates'].get(j.get('endpoint'), 1.0))
        run, wait = float(st.get('executionTime') or 0) / 1000, float(st.get('delayTime') or 0) / 1000
        cost = (run + (wait if wait > 60 else 0)) / 3600 * rate          # (a worker that had to wake: its loading too)
        j['charged'] = round(cost, 5)
        _write('jobs.json', jobs)
        u = _read('usage.json', {})
        sp = u.setdefault('_spend', {})
        sp[_month(now)] = round(sp.get(_month(now), 0.0) + cost, 5)
        _write('usage.json', u)
    return cost


def _remember(jid, aid, now, **more):
    with _locked():
        jobs = {k: v for k, v in _read('jobs.json', {}).items() if now - v['at'] < 86400}
        jobs[jid] = dict({'who': aid, 'at': int(now), 'charged': None}, **more)
        _write('jobs.json', jobs)


# ── RunPod ─────────────────────────────────────────────────────────────────────────────────────────────────────
def runpod(cfg, method, url, body=None, timeout=30):
    return site_aegis.runpod(cfg, method, url, body, timeout=timeout)


def health(cfg, which):
    return site_aegis.health(cfg, which)


def wake(cfg, which, aid, now):
    """Start a worker ahead (peachytime, no holding: it stays only as long as the endpoint's own idle time)."""
    ep = cfg.get('endpoints', {}).get(which)
    if not ep:
        return 'not set up'
    last = _read('wakes.json', {}).get(which) or {}
    if now - last.get('at', 0) < AGAIN:
        return 'waking'
    h = health(cfg, which)
    if not h.get('error') and h['warm']:
        return 'awake'
    kind = cfg.get('kinds', {}).get(which, 'llm') if which != 'hyperion' else 'hyperion'
    body = ({'input': {'messages': [{'role': 'user', 'content': 'ok'}], 'max_tokens': 1}} if kind == 'vllm'
            else {'input': {'do': 'peachytime', 'hold': 0}})
    body['policy'] = {'executionTimeout': 1800000, 'ttl': 3600000}
    code, out = runpod(cfg, 'POST', (API % ep) + '/run', body, timeout=20)
    if code not in (200, 201) or not out.get('id'):
        return 'not taken'
    _remember(out['id'], aid, now, kind='wake', endpoint=which)
    with _locked():
        w = _read('wakes.json', {})
        w[which] = {'at': int(now), 'job': out['id']}
        _write('wakes.json', w)
    return 'waking'


def _job_answer(start_response, cfg, jid, job, now, wait=0):
    """A job's answer when it's done; a 202 with its id while it isn't. (Chat jobs answer OpenAI-style; runs RunPod-style.)"""
    ep = cfg.get('endpoints', {}).get(job['endpoint'])
    end = time.time() + wait
    while True:
        code, st = runpod(cfg, 'GET', (API % ep) + '/status/' + jid, timeout=20)
        status = st.get('status') if code == 200 else None
        if status in ('COMPLETED', 'FAILED', 'CANCELLED', 'TIMED_OUT'):
            _charge(cfg, jid, st, now)
        if job.get('kind') == 'chat':
            if status == 'COMPLETED':
                out = st.get('output') if isinstance(st.get('output'), dict) else {}
                if out.get('error') or not out.get('choices'):
                    return _send(start_response, '502 Bad Gateway', {'error': 'The model couldn\'t answer that: %s.' % str(out.get('error') or 'no answer')[:300]})
                out['model'] = job.get('model')
                out.pop('refresh_worker', None)
                return _send(start_response, '200 OK', out)
            if status in ('FAILED', 'CANCELLED', 'TIMED_OUT'):
                return _send(start_response, '502 Bad Gateway', {'error': 'The model couldn\'t finish that (%s). Try again.' % status.lower().replace('_', ' ')})
        elif status in ('COMPLETED', 'FAILED', 'CANCELLED', 'TIMED_OUT'):
            return _send(start_response, '200 OK', {'id': jid, 'status': status, 'output': st.get('output'), 'error': st.get('error')})
        if code == 404:
            return _send(start_response, '404 Not Found', {'error': 'That job is gone (they\'re kept a day).'})
        if code != 200 and code != 0:
            return _send(start_response, '502 Bad Gateway', {'error': st.get('error') or 'RunPod said %d.' % code})
        if time.time() >= end:
            waking = status in (None, 'IN_QUEUE')
            note = 'The model is waking up (a few minutes after a quiet spell).' if waking else 'Working on it.'
            if job.get('kind') == 'chat':
                return _send(start_response, '202 Accepted', {'id': jid, 'object': 'chat.completion.job', 'status': (status or 'IN_QUEUE').lower(),
                                                              'poll': '/helios/v1/chat/jobs/' + jid, 'retry': RETRY, 'warming': waking, 'note': note},
                             [('Retry-After', str(RETRY))])
            return _send(start_response, '202 Accepted', {'id': jid, 'status': status or 'IN_QUEUE', 'poll': '/helios/v1/status/' + jid,
                                                          'retry': RETRY, 'warming': waking, 'note': note}, [('Retry-After', str(RETRY))])
        time.sleep(1.5)


# ── the gateway ────────────────────────────────────────────────────────────────────────────────────────────────
def _bearer(environ):
    auth = environ.get('HTTP_AUTHORIZATION') or ''
    return auth[7:].strip() if auth.lower().startswith('bearer ') else ''


def _models_for(cfg):
    eps = cfg.get('endpoints', {})
    return [m for m, v in MODELS.items() if eps.get(v['endpoint'])]


def _model_list(cfg):
    return [{'id': m, 'object': 'model', 'owned_by': 'hyperion', 'name': MODELS[m]['name'], 'kind': MODELS[m]['kind'],
             'line': MODELS[m]['line'], 'about': MODELS[m]['about']} for m in _models_for(cfg)]


def me(environ, aid, a, cfg, now, how):
    lim = limits(cfg)
    return {'host': 'web', 'how': how, 'who': {'shown': a.get('shown'), 'made': a.get('made')},
            'site': here(environ), 'copy': copy_of(environ), 'login': login_line(environ),
            'key': {'start': 'hel_%s_…' % a['prefix'], 'made': a.get('key_made')} if a.get('prefix') else None,
            'today': used_today(aid, now), 'per_day': int(a.get('per_day') or lim['per_day']),
            'open': bool(cfg.get('runpod_key') and _models_for(cfg)), 'models': _model_list(cfg),
            'capabilities': {'files': 'attach', 'connectors': False}}


def gateway(environ, start_response, rest, method):
    cfg = config()
    now = time.time()
    ip = _ip(environ)
    key = _bearer(environ)
    if key.startswith('aeg_'):                                            # an enterprise key: the website's own gateway for it
        return site_aegis.route(environ, start_response, '/aegis/v1/' + '/'.join(rest), method)
    if key:
        if _count('wrong-keys.json', ip, now) >= BAD_KEYS:
            return _send(start_response, '429 Too Many Requests', {'error': 'Too many wrong keys from here. Try again in an hour.'})
        aid, a = account_for_key(key)
        if not a:
            _count('wrong-keys.json', ip, now, add=True)
            return _send(start_response, '401 Unauthorized', {'error': 'That key isn\'t right (or a newer one replaced it). Get one at /helios/key.'},
                         [('WWW-Authenticate', 'Bearer')])
        how = 'key'
    else:
        aid, a, _ = session_account(environ, now)
        if not a:
            return _send(start_response, '401 Unauthorized', {'error': 'Sign in first.', 'signin': True})
        how = 'session'
    if a.get('off'):
        return _send(start_response, '403 Forbidden', {'error': 'This Helios account has been turned off.'})

    if rest == ['me'] and method == 'GET':
        return _send(start_response, '200 OK', me(environ, aid, a, cfg, now, how))
    if rest == ['models'] and method == 'GET':
        return _send(start_response, '200 OK', {'object': 'list', 'data': _model_list(cfg)})
    if not cfg.get('runpod_key'):
        return _send(start_response, '503 Service Unavailable', {'error': 'Helios\'s models aren\'t set up on this website yet.'})
    lim = limits(cfg)

    def gate(model, counted=True):
        if model not in _models_for(cfg):
            return _send(start_response, '404 Not Found', {'error': 'No model called %s here. These are: %s.' % (model, ', '.join(_models_for(cfg)))})
        if not counted:
            return None
        if used_today(aid, now) >= int(a.get('per_day') or lim['per_day']):
            return _send(start_response, '429 Too Many Requests', {'error': 'That\'s your %d requests for today. More tomorrow (midnight UTC).'
                                                                   % int(a.get('per_day') or lim['per_day']), 'limit': 'you'})
        if all_today(now) >= int(lim['all_per_day']):
            return _send(start_response, '429 Too Many Requests', {'error': 'Helios is very busy today: the free requests are used up. More tomorrow (midnight UTC).',
                                                                   'limit': 'everyone'})
        if spend(now) >= float(lim['month_cap']):
            return _send(start_response, '503 Service Unavailable', {'error': 'Helios\'s free use is used up this month. It starts again on the 1st.',
                                                                     'limit': 'month'})
        return None

    if rest == ['chat', 'completions'] and method == 'POST':
        ask = _json(environ, MAX_CHAT)
        if ask is None:
            return _send(start_response, '400 Bad Request', {'error': 'A JSON body, at most 1 MB.'})
        model = str(ask.get('model') or 'phaethon-nyx')
        if MODELS.get(model, {}).get('kind') != 'chat':
            return _send(start_response, '400 Bad Request', {'error': 'model: one of %s.' % ', '.join(m for m in _models_for(cfg) if MODELS[m]['kind'] == 'chat')})
        no = gate(model)
        if no:
            return no
        if ask.get('stream'):
            return _send(start_response, '400 Bad Request', {'error': 'Helios doesn\'t stream yet: leave out "stream".'})
        msgs = ask.get('messages')
        if not isinstance(msgs, list) or not msgs or not all(isinstance(m, dict) for m in msgs):
            return _send(start_response, '400 Bad Request', {'error': 'messages: a list like [{"role": "user", "content": "Hello"}].'})
        try:
            most = max(1, min(int(ask.get('max_tokens') or 1500), MAX_TOKENS))
        except (TypeError, ValueError):
            return _send(start_response, '400 Bad Request', {'error': 'max_tokens: a whole number.'})
        fwd = {k: v for k, v in ask.items() if k in ('messages', 'tools', 'tool_choice', 'temperature', 'top_p', 'stop', 'seed', 'response_format',
                                                     'chat_template_kwargs')}
        fwd['max_tokens'] = most
        which = MODELS[model]['endpoint']
        ep = cfg['endpoints'][which]
        if cfg.get('kinds', {}).get(which, 'llm') == 'vllm':              # RunPod's own vLLM worker: wake it, and come back
            h = health(cfg, which)
            if h.get('error'):
                return _send(start_response, '503 Service Unavailable', {'error': 'Helios can\'t reach that model right now.'})
            if not h['warm']:
                if not h['starting']:
                    wake(cfg, which, aid, now)
                return _send(start_response, '503 Service Unavailable', {'error': '%s is waking up: a few minutes after a quiet spell.' % MODELS[model]['name'],
                                                                         'warming': True, 'retry': 30}, [('Retry-After', '30')])
            fwd.update(model=cfg.get('served', {}).get(model) or model, n=1)
            _use(aid, now)
            code, out = runpod(cfg, 'POST', (API % ep) + '/openai/v1/chat/completions', fwd, timeout=110)
            if code != 200:
                return _send(start_response, '502 Bad Gateway', {'error': out.get('error') if isinstance(out.get('error'), str) else 'The model didn\'t answer.'})
            out['model'] = model
            return _send(start_response, '200 OK', out)
        code, out = runpod(cfg, 'POST', (API % ep) + '/run', {'input': fwd, 'policy': {'executionTimeout': 900000, 'ttl': 3600000}}, timeout=30)
        if code not in (200, 201) or not out.get('id'):
            return _send(start_response, '502 Bad Gateway', {'error': 'Helios couldn\'t reach %s. Try again in a minute.' % MODELS[model]['name']})
        _use(aid, now)
        _remember(out['id'], aid, now, kind='chat', model=model, endpoint=which)
        return _job_answer(start_response, cfg, out['id'], {'kind': 'chat', 'model': model, 'endpoint': which}, now, wait=WAIT)

    if len(rest) == 3 and rest[:2] == ['chat', 'jobs'] and method == 'GET':
        job = _read('jobs.json', {}).get(rest[2]) if re.fullmatch(r'[A-Za-z0-9-]{8,80}', rest[2]) else None
        if not job or job['who'] != aid or job.get('kind') != 'chat':
            return _send(start_response, '404 Not Found', {'error': 'No job like that of yours.'})
        return _job_answer(start_response, cfg, rest[2], job, now, wait=0)

    if rest == ['run'] and method == 'POST':
        ask = _json(environ, MAX_RUN)
        if ask is None or not isinstance(ask.get('input'), dict):
            return _send(start_response, '400 Bad Request', {'error': 'A JSON body like {"input": {"do": "plan", ...}}, at most 4 MB.'})
        free = str(ask['input'].get('do')) in NOT_COUNTED
        no = gate('hyperion-nyx', counted=not free)
        if no:
            return no
        inp = dict(ask['input'], line=MODELS['hyperion-nyx']['line'])
        code, out = runpod(cfg, 'POST', (API % cfg['endpoints']['hyperion']) + '/run', {'input': inp, 'policy': {'executionTimeout': 900000, 'ttl': 3600000}},
                           timeout=30)
        if code not in (200, 201) or not out.get('id'):
            return _send(start_response, '502 Bad Gateway', {'error': 'Helios couldn\'t reach Kepler, Hermes and Orion. Try again in a minute.'})
        if not free:
            _use(aid, now)
        _remember(out['id'], aid, now, kind='run', endpoint='hyperion')
        return _job_answer(start_response, cfg, out['id'], {'kind': 'run', 'endpoint': 'hyperion'}, now, wait=WAIT)

    if len(rest) == 2 and rest[0] == 'status' and method == 'GET':
        job = _read('jobs.json', {}).get(rest[1]) if re.fullmatch(r'[A-Za-z0-9-]{8,80}', rest[1]) else None
        if not job or job['who'] != aid or job.get('kind') != 'run':
            return _send(start_response, '404 Not Found', {'error': 'No job like that of yours.'})
        return _job_answer(start_response, cfg, rest[1], job, now, wait=0)

    if rest == ['peachytime'] and method == 'POST':
        ask = _json(environ, 4096) or {}
        want = str(ask.get('model') or 'all')
        models = _models_for(cfg) if want == 'all' else [want]
        if any(m not in _models_for(cfg) for m in models):
            return _send(start_response, '404 Not Found', {'error': 'These are the models: %s.' % ', '.join(_models_for(cfg))})
        if spend(now) >= float(lim['month_cap']):
            return _send(start_response, '200 OK', {'models': {m: {'state': 'skipped', 'note': 'this month\'s free use is used up'} for m in models}})
        done, out = {}, {}
        for m in models:
            which = MODELS[m]['endpoint']
            if which not in done:
                done[which] = wake(cfg, which, aid, now)
            out[m] = {'state': done[which]}
        return _send(start_response, '200 OK', {'models': out})
    return _send(start_response, '404 Not Found', {'error': 'Not here. See /helios/v1/models.'})


# ── signing in, and keys (the app's and the key page's own requests) ───────────────────────────────────────────
def account_api(environ, start_response, rest, method):
    now = time.time()
    ip = _ip(environ)
    if method != 'POST':
        return _send(start_response, '405 Method Not Allowed', {'error': 'POST'})
    if not _app_call(environ):
        return _send(start_response, '403 Forbidden', {'error': 'Only the Helios page can do that.'})
    ask = _json(environ) or {}
    if rest == ['signin']:
        pid, no = ask_code(ask.get('email'), ip, now)
        if no:
            return _send(start_response, no[0], {'error': no[1]})
        return _send(start_response, '200 OK', {'id': pid, 'minutes': CODE_MINUTES})
    if rest == ['resend']:
        no = resend(ask.get('id'), ip, now)
        return _send(start_response, no[0], {'error': no[1]}) if no else _send(start_response, '200 OK', {'sent': True})
    if rest == ['verify']:
        addr, no = check_code(ask.get('id'), ask.get('code'), ip, now)
        if no:
            return _send(start_response, no[0], {'error': no[1]})
        _, before = account_for_mail(addr)
        aid, a = account_for_mail(addr, make=True, now=now)
        if a.get('off'):
            return _send(start_response, '403 Forbidden', {'error': 'This Helios account has been turned off.'})
        return _send(start_response, '200 OK', {'ok': True, 'new': before is None, 'shown': a['shown']},
                     [set_cookie(environ, new_session(aid, now))])
    aid, a, h = session_account(environ, now)
    if not a:
        return _send(start_response, '401 Unauthorized', {'error': 'Sign in first.', 'signin': True})
    if rest == ['key']:
        if a.get('off'):
            return _send(start_response, '403 Forbidden', {'error': 'This Helios account has been turned off.'})
        if _count('keys-made.json', aid, now) >= 5:
            return _send(start_response, '429 Too Many Requests', {'error': 'That\'s a lot of new keys. Try again in an hour.'})
        _count('keys-made.json', aid, now, add=True)
        key = make_key(aid, now)
        line = login_line(environ)
        return _send(start_response, '200 OK', {'key': key, 'login': line, 'copy': copy_of(environ), 'site': here(environ),
                                                'note': 'Shown once. On your computer: %s, then paste it.' % line})
    if rest == ['signout']:
        end_session(h)
        return _send(start_response, '200 OK', {'ok': True}, [set_cookie(environ, '', days=0)])
    if rest == ['forget']:
        forget(aid)
        return _send(start_response, '200 OK', {'ok': True}, [set_cookie(environ, '', days=0)])
    return _send(start_response, '404 Not Found', {'error': 'Not here.'})


# ── the app's files ────────────────────────────────────────────────────────────────────────────────────────────
def app_file(environ, start_response, name):
    if name in ('', 'index.html'):
        name, ext = 'index.html', 'html'
    elif FILE.fullmatch(name):
        ext = name.rsplit('.', 1)[1]
    else:
        return None
    try:
        with open(os.path.join(APP_DIR, name), 'rb') as f:
            data = f.read()
    except OSError:
        return None
    if ext == 'html':
        data = data.replace(b'<html lang="en">', b'<html lang="en" data-host="web">', 1)
    hdrs = [('Content-Type', TYPES[ext]), ('Content-Length', str(len(data))), ('X-Content-Type-Options', 'nosniff'),
            ('Cache-Control', 'no-cache' if ext == 'html' else 'public, max-age=300'), ('Referrer-Policy', 'same-origin')]
    if ext == 'html':
        hdrs += [('Content-Security-Policy', CSP), ('X-Frame-Options', 'DENY')]
    start_response('200 OK', hdrs)
    return [data] if environ.get('REQUEST_METHOD') != 'HEAD' else [b'']


def route(environ, start_response, path, method):
    """Everything under /helios/v1/, /helios/api/ and /helios/app (the rest of /helios is the site's page)."""
    try:
        if path.startswith('/helios/v1/'):
            return gateway(environ, start_response, path[len('/helios/v1/'):].split('/'), method)
        if path.startswith('/helios/api/'):
            return account_api(environ, start_response, path[len('/helios/api/'):].split('/'), method)
    except (OSError, KeyError, ValueError, TypeError) as e:
        print('helios: %s: %s' % (type(e).__name__, e), file=sys.stderr)
        return _send(start_response, '500 Internal Server Error', {'error': 'Something went wrong on the website.'})
    if path in ('/helios/key', '/helios/key/'):
        start_response('302 Found', [('Location', '/helios/app#key'), ('Content-Length', '0'), ('Cache-Control', 'no-store')])
        return [b'']
    if path in ('/helios/app', '/helios/app/') or path.startswith('/helios/app/'):
        if method not in ('GET', 'HEAD'):
            return _send(start_response, '405 Method Not Allowed', {'error': 'GET'})
        if path == '/helios/app':
            start_response('301 Moved Permanently', [('Location', '/helios/app/'), ('Content-Length', '0')])
            return [b'']
        got = app_file(environ, start_response, path[len('/helios/app/'):])
        if got is not None:
            return got
        return _send(start_response, '404 Not Found', {'error': 'Not here.'})
    return None


# ── the console ────────────────────────────────────────────────────────────────────────────────────────────────
def _ask(prompt, default=''):
    got = input(prompt + (' [%s]' % default if default != '' else '') + ': ').strip()
    return got or str(default)


def setup():
    cfg = config()
    print('Helios on this website: your RunPod key and the Nyx endpoints. Press Enter to keep what\'s there.\n')
    aeg = site_aegis.config().get('runpod_key')
    if aeg and not cfg.get('runpod_key') and _ask('Use the same RunPod key as Aegis? (y/n)', 'y').lower().startswith('y'):
        cfg['runpod_key'] = aeg
    else:
        k = getpass.getpass('RunPod API key (nothing shows while you paste; Enter keeps the old one): ').strip()
        if k:
            cfg['runpod_key'] = k
    eps = cfg.setdefault('endpoints', {})
    kinds = cfg.setdefault('kinds', {})
    for which, what in (('phaethon', 'Phaethon-Nyx'), ('code', 'Phaethon-Code-Nyx'), ('hyperion', 'hyperion (Kepler, Hermes and Orion)')):
        got = _ask('%s endpoint ID (- for none)' % what, eps.get(which, ''))
        if got == '-':
            eps.pop(which, None)
        elif got:
            eps[which] = re.sub(r'.*/v2/([A-Za-z0-9_-]+).*', r'\1', got)
        if which != 'hyperion' and eps.get(which):
            kinds[which] = 'vllm' if _ask('  Is it RunPod\'s own vLLM worker, or serve/llm from hyperion-model-training? (vllm/llm)',
                                         kinds.get(which, 'llm')).lower().startswith('v') else 'llm'
    lim = cfg.setdefault('limits', {})
    for k, what in (('per_day', 'requests a day for each account'), ('all_per_day', 'requests a day for everyone together'),
                    ('month_cap', 'dollars a month at most (then it waits for the 1st)')):
        got = _ask(what, lim.get(k, DEFAULTS[k]))
        lim[k] = float(got) if k == 'month_cap' else int(float(got))
    _write('helios.json', cfg)
    _secret()
    print('\nSaved. Reload the web app on PythonAnywhere\'s Web tab, then try /helios/app.')
    if not site_forge.mail_on():
        print('Sign-in codes go out by email: set that up with  python3 site_forge.py mail')


def show():
    cfg = config()
    lim = limits(cfg)
    now = time.time()
    accts = _read('accounts.json', {})
    print('RunPod key: %s' % ('set' if cfg.get('runpod_key') else 'not set'))
    for which in ENDPOINTS:
        print('  %-9s %s%s' % (which, cfg.get('endpoints', {}).get(which) or '(none)',
                               ' (%s)' % cfg.get('kinds', {}).get(which, 'llm') if which != 'hyperion' and cfg.get('endpoints', {}).get(which) else ''))
    print('Email for codes: %s' % ('on' if site_forge.mail_on() else 'off (python3 site_forge.py mail)'))
    print('Accounts: %d (%d with a key)' % (len(accts), sum(1 for a in accts.values() if a.get('prefix'))))
    print('Today: %d of %d requests. This month: $%.2f of $%.2f.' % (all_today(now), lim['all_per_day'], spend(now), lim['month_cap']))
    print('Each account: %d a day.' % lim['per_day'])


def check():
    cfg = config()
    if not cfg.get('runpod_key'):
        print('Not set up: python3 site_helios.py setup')
        return 1
    bad = 0
    for which in ENDPOINTS:
        if not cfg.get('endpoints', {}).get(which):
            continue
        h = health(cfg, which)
        if h.get('error'):
            bad += 1
            print('%-9s  can\'t reach it: %s' % (which, h['error']))
        else:
            print('%-9s  ok: %d awake, %d starting' % (which, h['warm'], h['starting']))
    return 1 if bad else 0


def people():
    accts = sorted(_read('accounts.json', {}).items(), key=lambda kv: -kv[1].get('made', 0))
    now = time.time()
    for aid, a in accts:
        print('%-26s %-14s %s  today %d%s' % (a.get('shown'), 'hel_%s' % a['prefix'] if a.get('prefix') else '(no key)',
                                            time.strftime('%Y-%m-%d', time.gmtime(a.get('made', 0))), used_today(aid, now), '  OFF' if a.get('off') else ''))
    if not accts:
        print('No accounts yet.')


def main(argv):
    if not argv or argv[0] in ('-h', '--help', 'help'):
        print(__doc__)
        return 0
    cmd = argv[0]
    if cmd == 'setup':
        setup()
    elif cmd == 'show':
        show()
    elif cmd == 'check':
        return check()
    elif cmd == 'people':
        people()
    elif cmd in ('off', 'on', 'limit') and len(argv) >= 2:
        aid, a = find(argv[1])
        if not a:
            print('No account like that (an email address, or the start of its key).')
            return 1
        with _locked():
            accts = _read('accounts.json', {})
            if cmd == 'limit':
                accts[aid]['per_day'] = int(argv[2]) if len(argv) > 2 else None
            else:
                accts[aid]['off'] = cmd == 'off'
            _write('accounts.json', accts)
        print('%s: %s.' % (a['shown'], 'turned off' if cmd == 'off' else 'on' if cmd == 'on' else 'limit %s' % (argv[2] if len(argv) > 2 else 'the usual')))
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
