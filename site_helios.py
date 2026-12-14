"""Helios on the website: free keys for Helios (and only Helios), the Helios app in the browser, and the gateway they
both use to reach the Hyperion models on Dhruv's RunPod endpoints.

What a person does (no setup on their side):
  1. Opens /helios/app (or /helios/key) and presses Sign in with GitHub. GitHub asks them once whether Helios may know
     who they are (their public name only: no email, no repositories), and sends them back signed in (a cookie for
     /helios only). Their Helios account is made the first time. No GitHub account yet? GitHub lets them make one.
  2. Talks to the models right there in the app; or presses "Make a key" and gets a key (hel_..., shown once) for the
     Helios app on their own computer: `helios login`, then paste it.
  Anyone can have one. Each account gets free credits a day (a request uses more of them on a bigger model:
  Phaethon-Code-Nyx 5, Phaethon-Nyx 2, Kepler, Hermes and Orion 1), the whole website gets a number a day, and
  there's a monthly spending cap, so a crowd can't run up Dhruv's RunPod bill.

What the key opens is Helios's gateway, /helios/v1/ (and nothing else on the website):
    GET  /helios/v1/me                 who you are, today's use and your limit, the models
    GET  /helios/v1/models             the models (OpenAI-style list)
    POST /helios/v1/chat/completions   Phaethon-Nyx or Phaethon-Code-Nyx (OpenAI-style). It may answer 202 with a job:
    GET  /helios/v1/chat/jobs/<id>         ask again there until it's done (a model that's asleep takes a few minutes)
    POST /helios/v1/run                Kepler, Hermes and Orion: {"input": {"do": ...}}, 202-style the same way:
    GET  /helios/v1/status/<id>            {"id", "status", "output"} until COMPLETED
    POST /helios/v1/peachytime         wake a model before asking it ({"model": "all"})
    POST /helios/v1/link               (no key yet) connect Helios on a computer: a code to show, and a ticket
    GET  /helios/v1/link/<ticket>          ask here until the person pressed Connect: then the key, once

Connecting a computer (what `helios login` does): the computer asks for a link and shows its code; the browser opens
/helios/key?link=CODE, the person signs in with GitHub, checks the code matches, and presses Connect. The next time
the computer asks with its ticket (which only it has), the website makes the account a new key (the old one stops)
and hands it over, once. The key is never kept anywhere, only its hash, as always.
An enterprise key works on the same addresses (the website passes it to its own gateway), so the app needs one
address for both.

Setting up, once, in a PythonAnywhere Bash console:

    cd ~/project-site
    python3 site_helios.py setup     your RunPod key and the endpoints (Aether's and Nyx's), and the limits
    python3 site_helios.py github    Sign in with GitHub: this website's GitHub OAuth app (its Client ID and secret)
    python3 site_helios.py show      what's set up (never the key), and how much was used
    python3 site_helios.py check     can this website reach RunPod, and do the endpoints answer?
    python3 site_helios.py people    the accounts (GitHub @names), newest first
    python3 site_helios.py off @NAME-OR-KEY-START      turn an account off (on: turn it back on)
    python3 site_helios.py limit @NAME-OR-KEY-START N  that account's free credits a day
    python3 site_helios.py owner @YOUR-GITHUB-NAME     you: Helios's Details then has "Manage enterprises" (the admin page)

Sign in with GitHub needs nothing but a free GitHub OAuth app (no email, no phone): `github` says how. GitHub's own
token is used once, to ask who signed in, and thrown away (GitHub is told to forget it too); it's never kept.

Where things are kept: ~/site-data/helios/ (only you can read it; every file 0600). An account knows its GitHub
account only as a keyed hash of its number (to find it again when they sign in) and its public name (@name).
  helios.json     the setup: RunPod key, endpoints, limits, the GitHub app, the hashing secret
  accounts.json   accounts: @name, key's start and hash, limit, made, last used, off or not
  sessions.json   signed-in browsers (hashes of their cookies), 30 days each
  github.json     sign-ins on their way to GitHub and back (hashed, 10 minutes each)
  links.json      computers waiting to be connected (hashed codes and tickets, 10 minutes each)
  usage.json      credits used per account per day, the website's per day, and the month's spending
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
import urllib.error
import urllib.parse
import urllib.request

try:
    import fcntl
except ImportError:
    fcntl = None

import site_aegis

HERE = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.join(HERE, 'apps', 'helios', 'app')     # the Helios app: the same files as `helios app` on a computer
API = site_aegis.API
COOKIE = 'helios'
SESSION_DAYS = 30
GH_COOKIE = 'helios_gh'      # the browser's half of a sign-in on its way to GitHub and back
GH_MINUTES = 10              # how long that may take
STARTS_PER_IP = 30           # sign-ins started from one address in an hour
STARTS_ALL = 1000            # sign-ins the website starts in an hour
GITHUB = 'https://github.com'
GITHUB_API = 'https://api.github.com'
BACK = '/helios/github/back'  # where GitHub sends people back (the OAuth app's "Authorization callback URL")
LINK_MINUTES = 10            # how long a computer waits to be connected
LINKS_PER_IP = 12            # computers that can ask to be connected from one address in an hour
LINK_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'     # (no 0/O, 1/I: it's read off a screen)
BAD_KEYS = 30                # wrong keys from one address in an hour
WAIT = 4                     # seconds a request waits for a model before it hands back a job to ask about (few workers here)
RETRY = 5
AGAIN = 90                   # seconds before the same endpoint is woken again
AWAKE_FOR = 100              # seconds a worker stays up after its last job (the endpoints' idle time is 120 s; a little less, to be sure)
MAX_CHAT = 1024 * 1024
MAX_RUN = 4 * 1024 * 1024
MAX_TOKENS = 4096
MAX_TOKENS_THINKING = 8192   # thinking takes room: with too little, a model thinks the whole time and never answers
DEFAULTS = {'per_day': 100, 'all_per_day': 3000, 'month_cap': 30.0,
            'rates': {'phaethon': 1.99, 'phaethon-aether': 1.99, 'code': 3.99, 'hyperion': 0.30},    # dollars an hour while each endpoint works
            'costs': {'phaethon-nyx': 2, 'phaethon-code-nyx': 5, 'hyperion-nyx': 1,                   # free credits each request uses up
                      'phaethon-aether': 2, 'phaethon-code-aether': 5, 'hyperion-aether': 1}}
MODELS = {
    # Aether (trained December 2026), the newest: Helios starts with it
    'phaethon-aether': {'endpoint': 'phaethon-aether', 'kind': 'chat', 'name': 'Phaethon-Aether', 'line': 'aether',
                        'about': 'Talks, and uses Kepler, Hermes and Orion as tools.'},
    'phaethon-code-aether': {'endpoint': 'code', 'kind': 'chat', 'name': 'Phaethon-Code-Aether', 'line': 'aether',
                             'about': 'The coder.'},
    'hyperion-aether': {'endpoint': 'hyperion', 'kind': 'run', 'name': 'Kepler, Hermes and Orion', 'line': 'aether',
                        'about': 'The exact calculator and trader, the pilots, the planner.'},
    'phaethon-nyx': {'endpoint': 'phaethon', 'kind': 'chat', 'name': 'Phaethon-Nyx', 'line': 'nyx',
                     'about': 'Talks, and uses Kepler, Hermes and Orion as tools.'},
    'phaethon-code-nyx': {'endpoint': 'code', 'kind': 'chat', 'name': 'Phaethon-Code-Nyx', 'line': 'nyx',
                          'about': 'The coder.'},
    'hyperion-nyx': {'endpoint': 'hyperion', 'kind': 'run', 'name': 'Kepler, Hermes and Orion', 'line': 'nyx',
                     'about': 'The exact calculator and trader, the pilots, the planner.'},
}
ENDPOINTS = ('phaethon', 'phaethon-aether', 'code', 'hyperion')
# Endpoints made after the website was set up: they come along without running setup again (an endpoint's ID isn't
# secret; the RunPod key is). Phaethon-Code-Aether is a second LoRA on the 'code' endpoint, next to Phaethon-Code-Nyx.
DEFAULT_ENDPOINTS = {'phaethon-aether': 'rgvr5bh59pf7ji'}
DEFAULT_KINDS = {'phaethon-aether': 'vllm'}
RUN_LINES = {v['line']: m for m, v in MODELS.items() if v['kind'] == 'run'}       # {'aether': 'hyperion-aether', 'nyx': 'hyperion-nyx'}
NEWEST = next(v['line'] for v in MODELS.values() if v['kind'] == 'run')
MAIN = 'https://djp7.pythonanywhere.com'    # the main website; a copy (the backup, DiceWebWorkaround) has its own keys
KEY = re.compile(r'hel_([a-z0-9]{8})_([A-Za-z0-9_-]{43})')
NOT_COUNTED = ('tools', 'peachytime', 'health', 'catalogue')     # what a run can ask for without using up a request
FILE = re.compile(r'[a-z0-9][a-z0-9.-]{0,40}\.(js|css|svg|png|webmanifest|woff)')
TYPES = {'js': 'text/javascript; charset=utf-8', 'css': 'text/css; charset=utf-8', 'svg': 'image/svg+xml', 'png': 'image/png',
         'webmanifest': 'application/manifest+json', 'woff': 'font/woff', 'html': 'text/html; charset=utf-8'}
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
    cfg = _read('helios.json', {})
    if cfg.get('endpoints'):                         # (set up already: the newer endpoints join in)
        cfg['endpoints'] = dict(DEFAULT_ENDPOINTS, **cfg['endpoints'])
        cfg['kinds'] = dict(DEFAULT_KINDS, **cfg.get('kinds', {}))
    return cfg


def limits(cfg=None):
    cfg = cfg if cfg is not None else config()
    got = dict(DEFAULTS, **{k: v for k, v in (cfg.get('limits') or {}).items() if v is not None})
    got['rates'] = dict(DEFAULTS['rates'], **((cfg.get('limits') or {}).get('rates') or {}))
    got['costs'] = dict(DEFAULTS['costs'], **((cfg.get('limits') or {}).get('costs') or {}))
    return got


def cost(lim, model):
    """The free credits one request to this model uses up (a bigger model on a bigger GPU uses more)."""
    try:
        return max(0, int(lim['costs'].get(model, 1)))
    except (TypeError, ValueError):
        return 1


def _secret():
    """The website's own secret for hashing addresses (made once)."""
    with _locked():
        cfg = config()
        if not cfg.get('secret'):
            cfg['secret'] = secrets.token_hex(32)
            _write('helios.json', cfg)
        return cfg['secret']


def who_id(gid):
    """A GitHub account, as the website keeps it: a keyed hash of its number (it finds the account again by it)."""
    return hmac.new(_secret().encode('utf-8'), ('github|%d' % int(gid)).encode('utf-8'), hashlib.sha256).hexdigest()


def github_app(cfg=None):
    """The GitHub OAuth app's (client id, client secret), or (None, None) before `github` is run."""
    gh = (cfg if cfg is not None else config()).get('github') or {}
    return (gh.get('id'), gh.get('secret')) if gh.get('id') and gh.get('secret') else (None, None)


sha = site_aegis.sha
_ip = site_aegis._ip
_body = site_aegis._body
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


def account_for_github(gid, name, make=False, now=None):
    """(account id, account) for a GitHub account (its number, and its @name, which can change); made the first time
    if make."""
    wid = who_id(gid)
    shown = '@' + str(name or '?')[:39]
    with _locked():
        accts = _read('accounts.json', {})
        for aid, a in accts.items():
            if hmac.compare_digest(a.get('who', ''), wid):
                if a.get('shown') != shown:                  # (they renamed themselves on GitHub)
                    a['shown'] = shown
                    _write('accounts.json', accts)
                return aid, a
        if not make:
            return None, None
        aid = secrets.token_hex(8)
        accts[aid] = {'who': wid, 'shown': shown, 'made': int(now or time.time()), 'prefix': None, 'hash': None,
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
    """An account by its GitHub name (@name) or its key's start (for the console)."""
    text = str(text or '').strip()
    accts = _read('accounts.json', {})
    if text.startswith('@'):
        for aid, a in accts.items():
            if str(a.get('shown', '')).lower() == text.lower():
                return aid, a
        return None, None
    m = re.fullmatch(r'(?:hel_)?([a-z0-9]{8}).*', text)
    for aid, a in accts.items():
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


# ── sign-in: GitHub, then a cookie ─────────────────────────────────────────────────────────────────────────────
def github(method, url, form=None, token=None, basic=None, body=None, timeout=20):
    """(status, answer) from GitHub. Never shows the app's secret or a person's token, even in errors."""
    headers = {'Accept': 'application/json', 'User-Agent': 'helios-website', 'X-GitHub-Api-Version': '2022-11-28'}
    data = None
    if form is not None:
        data = urllib.parse.urlencode(form).encode('utf-8')
        headers['Content-Type'] = 'application/x-www-form-urlencoded'
    elif body is not None:
        data = json.dumps(body).encode('utf-8')
        headers['Content-Type'] = 'application/json'
    if token:
        headers['Authorization'] = 'Bearer ' + token
    elif basic:
        headers['Authorization'] = 'Basic ' + __import__('base64').b64encode(('%s:%s' % basic).encode('utf-8')).decode('ascii')
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(1024 * 1024)
            return r.status, (json.loads(raw.decode('utf-8')) if raw.strip() else {})
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read(65536).decode('utf-8') or '{}')
        except ValueError:
            return e.code, {}
    except (urllib.error.URLError, OSError, ValueError) as e:
        print('helios: GitHub: %s' % getattr(e, 'reason', e), file=sys.stderr)
        return 0, {}


def _redirect(start_response, where, cookies=()):
    start_response('302 Found', [('Location', where), ('Content-Length', '0')] + HEADERS + list(cookies))
    return [b'']


def _gh_cookie(environ, value, minutes=GH_MINUTES):
    return ('Set-Cookie', '%s=%s; Path=/helios/github; Max-Age=%d; HttpOnly; SameSite=Lax%s' % (GH_COOKIE, value, minutes * 60,
                                                                                               '; Secure' if _secure(environ) else ''))


def _back_to_app(start_response, why, environ, cookies=()):
    """Back to the app, saying why the sign-in didn't happen (the app explains it)."""
    return _redirect(start_response, '/helios/app/?signin=' + why, [_gh_cookie(environ, '', 0)] + list(cookies))


def github_start(environ, start_response, now):
    """/helios/github: off to GitHub to sign in, with a one-time state that only this browser has the other half of."""
    cid, _ = github_app()
    if not cid:
        return _back_to_app(start_response, 'unset', environ)
    ip = _ip(environ)
    if _count('starts-ip.json', ip, now) >= STARTS_PER_IP or _count('starts-all.json', 'all', now) >= STARTS_ALL:
        return _back_to_app(start_response, 'busy', environ)
    _count('starts-ip.json', ip, now, add=True)
    _count('starts-all.json', 'all', now, add=True)
    q = urllib.parse.parse_qs(environ.get('QUERY_STRING') or '')
    nxt = 'key' if (q.get('next') or [''])[0] == 'key' else 'app'
    state = secrets.token_urlsafe(24)
    with _locked():
        pend = {k: v for k, v in _read('github.json', {}).items() if v['until'] > now}
        pend[sha(state)] = {'until': int(now + GH_MINUTES * 60), 'next': nxt}
        _write('github.json', pend)
    where = GITHUB + '/login/oauth/authorize?' + urllib.parse.urlencode({
        'client_id': cid, 'redirect_uri': here(environ) + BACK, 'state': state, 'allow_signup': 'true', 'scope': ''})
    return _redirect(start_response, where, [_gh_cookie(environ, state)])


def github_back(environ, start_response, now):
    """/helios/github/back: GitHub sends them here. Same browser, same state, then ask GitHub who it is, and sign in."""
    q = urllib.parse.parse_qs(environ.get('QUERY_STRING') or '')
    one = lambda k: (q.get(k) or [''])[0]
    if one('error'):                                                    # they pressed Cancel on GitHub
        return _back_to_app(start_response, 'cancelled', environ)
    state, code = one('state'), one('code')
    mine = ''
    for part in (environ.get('HTTP_COOKIE') or '').split(';'):
        k, _, v = part.strip().partition('=')
        if k == GH_COOKIE:
            mine = v
    if not state or not code or len(code) > 200 or not mine or not hmac.compare_digest(mine, state):
        return _back_to_app(start_response, 'expired', environ)
    with _locked():
        pend = _read('github.json', {})
        p = pend.pop(sha(state), None)
        _write('github.json', {k: v for k, v in pend.items() if v['until'] > now})
    if not p or p['until'] < now:
        return _back_to_app(start_response, 'expired', environ)
    cid, csec = github_app()
    if not cid:
        return _back_to_app(start_response, 'unset', environ)
    st, tok = github('POST', GITHUB + '/login/oauth/access_token',
                     form={'client_id': cid, 'client_secret': csec, 'code': code, 'redirect_uri': here(environ) + BACK})
    token = tok.get('access_token') if st == 200 else None
    if not token:
        print('helios: GitHub didn\'t give a token (%s %s)' % (st, tok.get('error', '')), file=sys.stderr)
        return _back_to_app(start_response, 'failed', environ)
    try:
        st, me = github('GET', GITHUB_API + '/user', token=token)
    finally:                                                            # used once: GitHub forgets it too
        github('DELETE', GITHUB_API + '/applications/%s/token' % urllib.parse.quote(cid), basic=(cid, csec), body={'access_token': token})
    if st != 200 or not isinstance(me.get('id'), int) or not re.fullmatch(r'[A-Za-z0-9-]{1,39}', str(me.get('login') or '')):
        return _back_to_app(start_response, 'failed', environ)
    aid, a = account_for_github(me['id'], me['login'], make=True, now=now)
    if a.get('off'):
        return _back_to_app(start_response, 'off', environ)
    return _redirect(start_response, '/helios/app/' + ('#key' if p.get('next') == 'key' else ''),
                     [_gh_cookie(environ, '', 0), set_cookie(environ, new_session(aid, now))])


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
    """Is this request over HTTPS? PythonAnywhere's WSGI says "http" even when it is, so its addresses count as HTTPS
    (as in site_app.origin): GitHub has to be sent back to exactly the https:// address in its OAuth app."""
    host = (environ.get('HTTP_HOST') or '').split(':')[0].lower()
    return (environ.get('wsgi.url_scheme') == 'https' or environ.get('HTTP_X_FORWARDED_PROTO') == 'https'
            or host.endswith('.pythonanywhere.com'))


def here(environ):
    """This website's own address: the main one, or the backup's (it has its own accounts and keys)."""
    public = os.environ.get('SITE_PUBLIC_URL', '').rstrip('/')
    if public:
        return public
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


def _use(aid, now, n=1):
    """Count n credits for the account (and for everyone together)."""
    day = _day(now)
    old = _day(now - 60 * 86400)
    with _locked():
        u = _read('usage.json', {})
        for k in (aid, '_all'):
            mine = {d: n for d, n in u.get(k, {}).items() if d >= old}
            mine[day] = mine.get(day, 0) + n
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
    """Start a worker ahead (peachytime): 'awake' if one answered lately, 'waking' if a wake is on its way, else a
    one-token job goes in to start one. (RunPod's health count isn't trusted here: it lists "idle" and "ready"
    workers that are really asleep, so a model that looked awake never got woken.)"""
    ep = cfg.get('endpoints', {}).get(which)
    if not ep:
        return 'not set up'
    last = _read('wakes.json', {}).get(which) or {}
    if now - last.get('warm', 0) < AWAKE_FOR:
        return 'awake'
    if now - last.get('at', 0) < AGAIN:
        return 'waking'
    kind = cfg.get('kinds', {}).get(which, 'llm') if which != 'hyperion' else 'hyperion'
    if kind == 'vllm':
        model = next((m for m, v in MODELS.items() if v['endpoint'] == which), '')
        body = {'input': {'openai_route': '/v1/chat/completions',
                          'openai_input': {'model': cfg.get('served', {}).get(model) or model, 'max_tokens': 1,
                                           'messages': [{'role': 'user', 'content': 'ok'}]}}}
    else:
        body = {'input': {'do': 'peachytime', 'hold': 0}}
    body['policy'] = {'executionTimeout': 1800000, 'ttl': 3600000}
    code, out = runpod(cfg, 'POST', (API % ep) + '/run', body, timeout=20)
    if code not in (200, 201) or not out.get('id'):
        return 'not taken'
    _remember(out['id'], aid, now, kind='wake', endpoint=which)
    with _locked():
        w = _read('wakes.json', {})
        w[which] = dict(w.get(which) or {}, at=int(now), job=out['id'])
        _write('wakes.json', w)
    return 'waking'


def _warm(which, now):
    """A job just finished on this endpoint: its worker is up for a while."""
    with _locked():
        w = _read('wakes.json', {})
        w[which] = dict(w.get(which) or {}, warm=int(now))
        _write('wakes.json', w)


chat_output = site_aegis.chat_output


def _job_answer(start_response, cfg, jid, job, now, wait=0):
    """A job's answer when it's done; a 202 with its id while it isn't. (Chat jobs answer OpenAI-style; runs RunPod-style.)"""
    ep = cfg.get('endpoints', {}).get(job['endpoint'])
    end = time.time() + wait
    while True:
        code, st = runpod(cfg, 'GET', (API % ep) + '/status/' + jid, timeout=20)
        status = st.get('status') if code == 200 else None
        if status in ('COMPLETED', 'FAILED', 'CANCELLED', 'TIMED_OUT'):
            _charge(cfg, jid, st, now)
        if status == 'COMPLETED':
            _warm(job['endpoint'], time.time())
        if job.get('kind') == 'chat':
            if status == 'COMPLETED':
                out = chat_output(st.get('output'))
                if out.get('error') or not out.get('choices'):
                    why = out.get('error')
                    why = why.get('message') if isinstance(why, dict) else why
                    return _send(start_response, '502 Bad Gateway', {'error': 'The model couldn\'t answer that: %s.' % str(why or 'no answer')[:300]})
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
    lim = limits(cfg)
    return [{'id': m, 'object': 'model', 'owned_by': 'hyperion', 'name': MODELS[m]['name'], 'kind': MODELS[m]['kind'],
             'line': MODELS[m]['line'], 'about': MODELS[m]['about'], 'cost': cost(lim, m)} for m in _models_for(cfg)]


def _manage_url(cfg):
    """The owner's way to the enterprise admin page (it still asks for the password and the passkey)."""
    path = site_aegis.config().get('admin_path')
    return '/%s/%s/' % (site_aegis.PREFIX.strip('/'), path) if path else None


def me(environ, aid, a, cfg, now, how):
    lim = limits(cfg)
    return {'host': 'web', 'how': how, 'who': {'shown': a.get('shown'), 'made': a.get('made')},
            'site': here(environ), 'copy': copy_of(environ), 'login': login_line(environ),
            'key': {'start': 'hel_%s_…' % a['prefix'], 'made': a.get('key_made')} if a.get('prefix') else None,
            'today': used_today(aid, now), 'per_day': int(a.get('per_day') or lim['per_day']), 'unit': 'credits',
            'open': bool(cfg.get('runpod_key') and _models_for(cfg)), 'models': _model_list(cfg),
            'manage': _manage_url(cfg) if aid and aid == cfg.get('owner') else None,
            'capabilities': {'files': 'attach', 'connectors': False}}


# ── connecting a computer ──────────────────────────────────────────────────────────────────────────────────────
def _code(text):
    """A link code as typed or shown (abcd-2345, ABCD 2345...) -> 'ABCD2345', or ''."""
    c = re.sub(r'[\s-]', '', str(text or '')).upper()
    return c if re.fullmatch('[%s]{8}' % LINK_ALPHABET, c) else ''


def link_start(ip, now):
    """(code, ticket) for a computer to connect, or (None, (status, why))."""
    if _count('links-ip.json', ip, now) >= LINKS_PER_IP:
        return None, ('429 Too Many Requests', 'That\'s a lot of connecting. Try again in an hour.')
    _count('links-ip.json', ip, now, add=True)
    code = ''.join(secrets.choice(LINK_ALPHABET) for _ in range(8))
    ticket = secrets.token_urlsafe(32)
    with _locked():
        links = {k: v for k, v in _read('links.json', {}).items() if v['until'] > now}
        links[sha(code)] = {'ticket': sha(ticket), 'until': int(now + LINK_MINUTES * 60), 'state': 'waiting'}
        _write('links.json', links)
    return (code, ticket), None


def link_answer(code, aid, ok, now):
    """The signed-in person pressed Connect (ok) or Cancel for this code. None, or (status, why)."""
    c = _code(code)
    with _locked():
        links = {k: v for k, v in _read('links.json', {}).items() if v['until'] > now}
        L = links.get(sha(c)) if c else None
        if L and L['state'] == 'waiting':
            L.update(state='yes', acct=aid) if ok else L.update(state='no')
        _write('links.json', links)
    if not L or L.get('acct', aid) != aid:
        return ('404 Not Found', 'That code ran out (or was used). On your computer, run helios login again.')
    return None


def link_collect(ticket, now):
    """(status, answer) for a computer asking about its ticket. Once the person pressed Connect, the account's new
    key is made right then and handed over (the old one stops); it's never kept anywhere, only its hash."""
    t = str(ticket or '')
    if not re.fullmatch(r'[A-Za-z0-9_-]{20,64}', t):
        return '404 Not Found', {'error': 'No link like that. Run helios login again.'}
    with _locked():
        links = {k: v for k, v in _read('links.json', {}).items() if v['until'] > now}
        hit = next(((k, v) for k, v in links.items() if hmac.compare_digest(v['ticket'], sha(t))), None)
        if hit and hit[1]['state'] != 'waiting':
            links.pop(hit[0])
        _write('links.json', links)
    if not hit:
        return '404 Not Found', {'error': 'That ran out. Run helios login again.'}
    L = hit[1]
    if L['state'] == 'waiting':
        return '202 Accepted', {'status': 'waiting', 'retry': 2}
    if L['state'] == 'no':
        return '403 Forbidden', {'error': 'Cancelled in the browser.'}
    a = _read('accounts.json', {}).get(L.get('acct'))
    if not a or a.get('off'):
        return '403 Forbidden', {'error': 'That Helios account is turned off.'}
    key = make_key(L['acct'], now)
    return ('200 OK', {'key': key, 'who': a.get('shown')}) if key else ('404 Not Found', {'error': 'No account like that.'})


def gateway(environ, start_response, rest, method):
    cfg = config()
    now = time.time()
    ip = _ip(environ)
    if rest == ['link'] and method == 'POST':                              # a computer, with no key yet
        got, no = link_start(ip, now)
        if no:
            return _send(start_response, no[0], {'error': no[1]})
        code, ticket = got
        return _send(start_response, '200 OK', {'code': code[:4] + '-' + code[4:], 'ticket': ticket, 'minutes': LINK_MINUTES,
                                                'url': here(environ) + '/helios/key?link=' + code})
    if len(rest) == 2 and rest[0] == 'link' and method == 'GET':
        st, out = link_collect(rest[1], now)
        return _send(start_response, st, out)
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
            return _send(start_response, '401 Unauthorized', {'error': 'Sign in first.', 'signin': True, 'github': bool(github_app()[0])})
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
        per_day, need = int(a.get('per_day') or lim['per_day']), cost(lim, model)
        left = per_day - used_today(aid, now)
        if left < max(1, need):
            lighter = [MODELS[m]['name'] for m in _models_for(cfg) if MODELS[m]['kind'] == MODELS[model]['kind'] and 0 < cost(lim, m) <= left]
            why = ('%s uses %d credits a request and you have %d left today.%s More come at midnight UTC.'
                   % (MODELS[model]['name'], need, left, (' %s can still answer.' % ' or '.join(lighter)) if lighter else '')) if left > 0 else \
                'That\'s your %d credits for today. More tomorrow (midnight UTC).' % per_day
            return _send(start_response, '429 Too Many Requests', {'error': why, 'limit': 'you', 'left': max(0, left), 'cost': need})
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
        model = str(ask.get('model') or 'phaethon-' + NEWEST)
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
            thinking = bool((ask.get('chat_template_kwargs') or {}).get('enable_thinking')) if isinstance(ask.get('chat_template_kwargs'), dict) else False
            most = max(1, min(int(ask.get('max_tokens') or 1500), MAX_TOKENS_THINKING if thinking else MAX_TOKENS))
        except (TypeError, ValueError):
            return _send(start_response, '400 Bad Request', {'error': 'max_tokens: a whole number.'})
        fwd = {k: v for k, v in ask.items() if k in ('messages', 'tools', 'tool_choice', 'temperature', 'top_p', 'stop', 'seed', 'response_format',
                                                     'chat_template_kwargs')}
        fwd['max_tokens'] = most
        which = MODELS[model]['endpoint']
        ep = cfg['endpoints'][which]
        inp = fwd
        if cfg.get('kinds', {}).get(which, 'llm') == 'vllm':              # RunPod's own vLLM worker: its OpenAI route, as a queued job
            fwd.update(model=cfg.get('served', {}).get(model) or model, n=1)   # (a job waits through a wake-up; a direct call gave up after 100 s)
            inp = {'openai_route': '/v1/chat/completions', 'openai_input': fwd}
        code, out = runpod(cfg, 'POST', (API % ep) + '/run', {'input': inp, 'policy': {'executionTimeout': 900000, 'ttl': 3600000}}, timeout=30)
        if code not in (200, 201) or not out.get('id'):
            return _send(start_response, '502 Bad Gateway', {'error': 'Helios couldn\'t reach %s. Try again in a minute.' % MODELS[model]['name']})
        _use(aid, now, cost(lim, model))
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
        line = str(ask['input'].get('line') or NEWEST).lower()
        if line not in RUN_LINES:                    # (Helios's lines only, never another: the newest if it's not one of them)
            line = NEWEST
        run_model = RUN_LINES[line]
        no = gate(run_model, counted=not free)
        if no:
            return no
        inp = dict(ask['input'], line=line)
        if str(inp.get('do')) == 'computer':          # (a model's own computer: the id is made from this account's, so it's theirs alone)
            cid = str(inp.get('computer') or '')
            if not re.fullmatch(r'[a-z0-9-]{8,64}', cid):
                return _send(start_response, '400 Bad Request', {'error': 'computer: the chat\'s computer id (8 to 64 lowercase letters, digits and dashes).'})
            inp['computer'] = computer_id(aid, cid)
        code, out = runpod(cfg, 'POST', (API % cfg['endpoints']['hyperion']) + '/run', {'input': inp, 'policy': {'executionTimeout': 900000, 'ttl': 3600000}},
                           timeout=30)
        if code not in (200, 201) or not out.get('id'):
            return _send(start_response, '502 Bad Gateway', {'error': 'Helios couldn\'t reach Kepler, Hermes and Orion. Try again in a minute.'})
        if not free:
            _use(aid, now, cost(lim, run_model))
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
    if method != 'POST':
        return _send(start_response, '405 Method Not Allowed', {'error': 'POST'})
    if not _app_call(environ):
        return _send(start_response, '403 Forbidden', {'error': 'Only the Helios page can do that.'})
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
    if rest == ['link']:
        ask = _json(environ) or {}
        if a.get('off'):
            return _send(start_response, '403 Forbidden', {'error': 'This Helios account has been turned off.'})
        no = link_answer(ask.get('code'), aid, ask.get('ok') is True, now)
        return _send(start_response, no[0], {'error': no[1]}) if no else _send(start_response, '200 OK', {'ok': True})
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


def computer_id(aid, cid):
    """The id a computer has on the server: made from the account and the chat's own id, so one account can never reach
    another's computer, whatever id it sends."""
    return 'h-' + hashlib.sha256(('helios-computer:%s:%s' % (aid, cid)).encode()).hexdigest()[:40]


def route(environ, start_response, path, method):
    """Everything under /helios/v1/, /helios/api/ and /helios/app (the rest of /helios is the site's page)."""
    try:
        site_aegis.run_schedule()                             # (enterprise wake-ups that are due go out with any request)
    except Exception:
        pass
    try:
        if path.startswith('/helios/v1/'):
            return gateway(environ, start_response, path[len('/helios/v1/'):].split('/'), method)
        if path.startswith('/helios/api/'):
            return account_api(environ, start_response, path[len('/helios/api/'):].split('/'), method)
    except (OSError, KeyError, ValueError, TypeError) as e:
        print('helios: %s: %s' % (type(e).__name__, e), file=sys.stderr)
        return _send(start_response, '500 Internal Server Error', {'error': 'Something went wrong on the website.'})
    if path in ('/helios/github', '/helios/github/', BACK):
        if method not in ('GET', 'HEAD'):
            return _send(start_response, '405 Method Not Allowed', {'error': 'GET'})
        try:
            return (github_back if path == BACK else github_start)(environ, start_response, time.time())
        except (OSError, KeyError, ValueError, TypeError) as e:
            print('helios: %s: %s' % (type(e).__name__, e), file=sys.stderr)
            return _back_to_app(start_response, 'failed', environ)
    if path in ('/helios/key', '/helios/key/'):
        q = urllib.parse.parse_qs(environ.get('QUERY_STRING') or '')
        c = _code((q.get('link') or [''])[0])
        start_response('302 Found', [('Location', '/helios/app#' + ('link=' + c if c else 'key')), ('Content-Length', '0'), ('Cache-Control', 'no-store')])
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
    print('Helios on this website: your RunPod key and the endpoints. Press Enter to keep what\'s there.\n')
    aeg = site_aegis.config().get('runpod_key')
    if aeg and not cfg.get('runpod_key') and _ask('Use the same RunPod key as Aegis? (y/n)', 'y').lower().startswith('y'):
        cfg['runpod_key'] = aeg
    else:
        k = getpass.getpass('RunPod API key (nothing shows while you paste; Enter keeps the old one): ').strip()
        if k:
            cfg['runpod_key'] = k
    eps = cfg.setdefault('endpoints', {})
    kinds = cfg.setdefault('kinds', {})
    for which, what in (('phaethon-aether', 'Phaethon-Aether'), ('phaethon', 'Phaethon-Nyx'), ('code', 'Phaethon-Code (Nyx and Aether)'),
                        ('hyperion', 'hyperion (Kepler, Hermes and Orion)')):
        got = _ask('%s endpoint ID (- for none)' % what, eps.get(which, ''))
        if got == '-':
            eps.pop(which, None)
        elif got:
            eps[which] = re.sub(r'.*/v2/([A-Za-z0-9_-]+).*', r'\1', got)
        if which != 'hyperion' and eps.get(which):
            kinds[which] = 'vllm' if _ask('  Is it RunPod\'s own vLLM worker, or serve/llm from hyperion-model-training? (vllm/llm)',
                                         kinds.get(which, 'llm')).lower().startswith('v') else 'llm'
    lim = cfg.setdefault('limits', {})
    for k, what in (('per_day', 'free credits a day for each account'), ('all_per_day', 'free credits a day for everyone together'),
                    ('month_cap', 'dollars a month at most (then it waits for the 1st)')):
        got = _ask(what, lim.get(k, DEFAULTS[k]))
        lim[k] = float(got) if k == 'month_cap' else int(float(got))
    costs = lim.setdefault('costs', {})
    for m in MODELS:
        got = _ask('  credits one request to %s uses' % MODELS[m]['name'], costs.get(m, DEFAULTS['costs'][m]))
        costs[m] = max(0, int(float(got)))
    _write('helios.json', cfg)
    _secret()
    print('\nSaved. Reload the web app on PythonAnywhere\'s Web tab, then try /helios/app.')
    if not github_app(cfg)[0]:
        print('People sign in with GitHub: set that up next with  python3 site_helios.py github')


def _this_site():
    """This website's address, from the console: PythonAnywhere's username is the website's name."""
    try:
        user = getpass.getuser()
    except (KeyError, OSError):
        user = ''
    return 'https://%s.pythonanywhere.com' % user if re.fullmatch(r'[a-z0-9][a-z0-9-]*', user or '') else MAIN


def github_check(cid, csec):
    """Does GitHub know this app and its secret? (A made-up code: GitHub says the code is wrong, or the app is.)"""
    st, got = github('POST', GITHUB + '/login/oauth/access_token', form={'client_id': cid, 'client_secret': csec, 'code': 'not-a-real-code'})
    if st == 0:
        return 'can\'t reach github.com from here'
    err = got.get('error', '')
    if err == 'incorrect_client_credentials':
        return 'GitHub doesn\'t know that Client ID and secret together'
    return None if err in ('bad_verification_code', 'redirect_uri_mismatch') else 'GitHub said %s %s' % (st, err)


def github_setup():
    cfg = config()
    gh = cfg.get('github') or {}
    site = _ask('This website\'s address', gh.get('site') or _this_site()).rstrip('/')
    if not re.fullmatch(r'https://[a-z0-9.-]+', site):
        print('That isn\'t a website address (like https://djp7.pythonanywhere.com). Nothing changed.')
        return 1
    print('''
Sign in with GitHub, once. Everything is on GitHub's website (no phone, no email):

  1. Open  https://github.com/settings/applications/new
     (or: your picture, top right > Settings > Developer settings, at the bottom > OAuth Apps > New OAuth App)
  2. Fill in:
       Application name             Helios
       Homepage URL                 %(site)s/helios
       Authorization callback URL   %(site)s%(back)s
     Leave "Enable Device Flow" off, and press  Register application.
  3. Copy the Client ID. Then press  Generate a new client secret  and copy that too (GitHub shows it once).
''' % {'site': site, 'back': BACK})
    cid = _ask('Client ID', gh.get('id', ''))
    if not re.fullmatch(r'[A-Za-z0-9._-]{4,64}', cid or ''):
        print('That doesn\'t look like a Client ID. Nothing changed.')
        return 1
    csec = getpass.getpass('Client secret (nothing shows while you paste; Enter keeps the old one): ').strip() or gh.get('secret', '')
    if not re.fullmatch(r'[A-Za-z0-9_]{20,128}', csec or ''):
        print('That doesn\'t look like a client secret. Nothing changed.')
        return 1
    why = github_check(cid, csec)
    if why and 'reach' not in why:
        print('%s. Check both (a new secret is fine), then run this again. Nothing changed.' % why)
        return 1
    cfg = config()
    cfg['github'] = {'id': cid, 'secret': csec, 'site': site}
    _write('helios.json', cfg)
    _secret()
    print('\nSaved%s. Reload the web app on PythonAnywhere\'s Web tab, then open %s/helios/app and press Sign in with GitHub.'
          % (' (couldn\'t check it with GitHub from here: %s)' % why if why else ', and GitHub knows it', site))
    return 0


def show():
    cfg = config()
    lim = limits(cfg)
    now = time.time()
    accts = _read('accounts.json', {})
    print('RunPod key: %s' % ('set' if cfg.get('runpod_key') else 'not set'))
    for which in ENDPOINTS:
        print('  %-9s %s%s' % (which, cfg.get('endpoints', {}).get(which) or '(none)',
                               ' (%s)' % cfg.get('kinds', {}).get(which, 'llm') if which != 'hyperion' and cfg.get('endpoints', {}).get(which) else ''))
    gh = cfg.get('github') or {}
    print('Sign in with GitHub: %s' % ('on, coming back to %s%s' % (gh.get('site') or '(this website)', BACK) if github_app(cfg)[0]
                                      else 'off (python3 site_helios.py github)'))
    print('Accounts: %d (%d with a key)' % (len(accts), sum(1 for a in accts.values() if a.get('prefix'))))
    print('Today: %d of %d credits. This month: $%.2f of $%.2f.' % (all_today(now), lim['all_per_day'], spend(now), lim['month_cap']))
    print('Each account: %d credits a day. A request uses: %s.' % (lim['per_day'], ', '.join('%s %d' % (MODELS[m]['name'], cost(lim, m)) for m in MODELS)))


def check():
    cfg = config()
    if not cfg.get('runpod_key'):
        print('Not set up: python3 site_helios.py setup')
        return 1
    bad = 0
    cid, csec = github_app(cfg)
    why = github_check(cid, csec) if cid else 'not set up (python3 site_helios.py github)'
    bad += 1 if why else 0
    print('%-9s  %s' % ('github', why or 'ok: GitHub knows this website\'s app'))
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
    elif cmd == 'github':
        return github_setup()
    elif cmd == 'show':
        show()
    elif cmd == 'check':
        return check()
    elif cmd == 'people':
        people()
    elif cmd == 'owner' and len(argv) >= 2:
        aid, a = find(argv[1])
        if not a:
            print('No account like that. Sign in to Helios on the website with GitHub first, then try again.')
            return 1
        with _locked():
            cfg = config()
            cfg['owner'] = aid
            _write('helios.json', cfg)
        print('%s is the owner now: Helios shows "Manage enterprises" in Details when you\'re signed in as them.' % a['shown'])
    elif cmd in ('off', 'on', 'limit') and len(argv) >= 2:
        aid, a = find(argv[1])
        if not a:
            print('No account like that (its GitHub @name, or the start of its key).')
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
