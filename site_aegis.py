"""Aegis: Hyperion's exclusive line, hidden. Nothing on the website links here, and every Aegis address answers like
any missing page unless you're meant to be there.

Who can do what:
  - You (the owner) sign in to the admin page with your password AND a passkey (Touch ID, Face ID, Windows Hello or
    a security key). The page lives at a secret address made when you set it up. There you give people access,
    take it away, see what's used, wake the models, and approve new versions the models made of themselves.
  - People you give access get a key (made once, shown once, kept only as a hash here). With it, Helios and their
    own programs use the Aegis models through this website, which passes their requests on to your RunPod
    endpoints. Your RunPod key never leaves this website.

Setting up, once, in a PythonAnywhere Bash console (the console is the root of trust: whoever has your
PythonAnywhere login has the website anyway):

    cd ~/project-site
    python3 site_aegis.py setup      the website's address, your RunPod key and endpoints, and a ONE-TIME link to
                                     set your password and passkey (it works once, for 30 minutes)
    python3 site_aegis.py show       what's set up (never the secrets)
    python3 site_aegis.py check      can this website reach RunPod, and do the endpoints answer?
    python3 site_aegis.py reset      lost your passkey? a new one-time link (members keep their keys)
    python3 site_aegis.py lock       end every admin session now

How the admin sign-in works:
  1. The password (checked against a scrypt hash, at most 5 wrong tries an hour from one address, 20 from all).
  2. Then a passkey, asked for by the browser, with user verification required (your fingerprint, face or PIN).
     The website checks the passkey's signature over a fresh one-time challenge, the website's own address (so a
     look-alike site can't use it), and the passkey's counter.
  3. A session cookie (HttpOnly, Secure, SameSite=Strict, only for /aegis, an hour), kept on the server too, so
     "sign out everywhere" really ends it. Every change also needs a custom header and this website's Origin.
  Adding or removing a passkey needs a passkey sign-in in the last 5 minutes. Everything you do is written to
  the audit log.

Members' keys look like  aeg_<8 letters>_<43 letters>: the first part finds the member, the rest is checked against
a SHA-256 hash in constant time. A claim link (one use, 48 hours, the secret after the # so it never reaches a
server's log) lets you hand someone their key without ever seeing it yourself.

The models are on demand: when nothing's warm, a request wakes the endpoint and is told to come back (Helios
waits by itself); a warm endpoint answers straight away. RunPod lets the workers go after they've been idle.

Where things are kept: ~/site-data/aegis/ (a folder only you can read; every file 0600):
  aegis.json      the setup: address, RunPod key and endpoints, admin password hash, passkeys, sessions' secret
  members.json    members: name, key hash, limits, models, when made, last used, turned off or not
  claims.json     claim links (their hashes) and when they run out
  jobs.json       which member started which RunPod job (so nobody can read another's)
  usage.json      requests per member per day
  audit.log       every admin action and sign-in, one JSON line each
  versions.json   new versions of the models waiting for your approval, and the approved ones

Standard library, plus `cryptography` for checking passkey signatures (PythonAnywhere has it).
"""
import base64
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

HERE = os.path.dirname(os.path.abspath(__file__))
PREFIX = '/aegis/'
API = 'https://api.runpod.ai/v2/%s'
COOKIE = 'aegis_admin'
SESSION = 3600               # seconds an admin session lasts
FRESH = 300                  # seconds a passkey sign-in counts as fresh (for changing passkeys)
CHALLENGE = 180              # seconds a passkey challenge lasts
SETUP_FOR = 1800             # seconds the one-time setup link works
CLAIM_FOR = 48 * 3600        # seconds a claim link works
BAD_PASSWORDS = 5            # wrong admin passwords from one address in an hour
BAD_ALL = 20                 # ... from everywhere, before admin sign-in shuts for an hour
BAD_KEYS = 30                # wrong member keys from one address in an hour
MIN_PASSWORD = 12
SCRYPT = {'n': 2 ** 15, 'r': 8, 'p': 1}
MODELS = {                   # what members can use, and where each one runs
    'phaethon-aegis': {'endpoint': 'phaethon', 'kind': 'chat', 'name': 'Phaethon-Aegis', 'about': 'Kimi K3, 2.8T: talks, sees, uses tools'},
    'phaethon-code-aegis': {'endpoint': 'code', 'kind': 'chat', 'name': 'Phaethon-Code-Aegis', 'about': 'GLM-5.3, 753B: the coder'},
    'hyperion-aegis': {'endpoint': 'hyperion', 'kind': 'run', 'name': 'Kepler-, Hermes- and Orion-Aegis', 'about': 'the quant, the pilots, the planner'},
}
ENDPOINTS = ('hyperion', 'phaethon', 'code')
# Helios's own models (site_helios.py), on Helios's endpoints: an enterprise can have these too (Nyx's and Aether's)
NYX = ('phaethon-nyx', 'phaethon-code-nyx', 'hyperion-nyx', 'phaethon-aether', 'phaethon-code-aether', 'hyperion-aether')
MAX_CHAT = 2 * 1024 * 1024   # bytes in one chat request
MAX_RUN = 12 * 1024 * 1024   # bytes in one model request (with files)
MAX_TOKENS = 32768
DEFAULT_LIMITS = {'per_day': 500, 'models': sorted(MODELS)}
KEY = re.compile(r'aeg_([a-z0-9]{8})_([A-Za-z0-9_-]{43})')
WARM_STATES = ('idle', 'ready', 'running')
AWAKE_FOR = 100              # seconds a vLLM worker stays up after its last job (the endpoints' idle time is 120 s)


def _helios():
    import site_helios                  # (here, not at the top: site_helios imports this file)
    return site_helios


def catalogue():
    """Every model a key can be given: the Aegis ones, and Helios's Nyx ones (they run on Helios's endpoints)."""
    out = {m: dict(v, line='aegis') for m, v in MODELS.items()}
    H = _helios()
    for m in NYX:
        out[m] = dict(H.MODELS[m])
    return out


def chat_output(raw):
    """A chat job's answer, OpenAI-style. RunPod's vLLM worker hands back a list ([{...}]) for an openai_route job;
    serve/llm hands back the answer itself."""
    if isinstance(raw, list):
        raw = next((x for x in raw if isinstance(x, dict) and (x.get('choices') or x.get('error'))), None) or \
            next((x for x in raw if isinstance(x, dict)), {})
    return raw if isinstance(raw, dict) else {}


def _why(out):
    why = out.get('error')
    return str((why.get('message') if isinstance(why, dict) else why) or 'no answer')[:300]


# ── where things are kept ──────────────────────────────────────────────────────────────────────────────
def home():
    return os.environ.get('AEGIS_HOME') or os.path.join(os.path.expanduser('~'), 'site-data', 'aegis')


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
    """One change at a time, across the website's processes."""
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
    return _read('aegis.json', {})


def audit(what, ip='', **more):
    os.makedirs(home(), mode=0o700, exist_ok=True)
    line = json.dumps(dict({'at': int(time.time()), 'what': what, 'ip': ip}, **more), sort_keys=True)
    fd = os.open(_path('audit.log'), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, 'a', encoding='utf-8') as f:
        f.write(line + '\n')


def audit_tail(n=200):
    try:
        with open(_path('audit.log'), encoding='utf-8') as f:
            lines = f.readlines()[-n:]
    except OSError:
        return []
    out = []
    for ln in lines[::-1]:
        with contextlib.suppress(ValueError):
            out.append(json.loads(ln))
    return out


# ── small helpers ──────────────────────────────────────────────────────────────────────────────────────
def b64u(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def unb64u(text):
    text = str(text or '')
    if not re.fullmatch(r'[A-Za-z0-9_-]*', text) or len(text) > 200000:
        raise ValueError('not base64url')
    return base64.urlsafe_b64decode(text + '=' * (-len(text) % 4))


def sha(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode('utf-8')).hexdigest()


def _ip(environ):
    return (environ.get('HTTP_X_REAL_IP') or environ.get('REMOTE_ADDR') or '?').split(',')[0].strip()


def _body(environ, limit):
    try:
        size = int(environ.get('CONTENT_LENGTH') or 0)
    except ValueError:
        return None
    if size <= 0 or size > limit:
        return None
    return environ['wsgi.input'].read(size)


def _json(environ, limit=65536):
    raw = _body(environ, limit)
    if raw is None:
        return None
    try:
        out = json.loads(raw.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return None
    return out if isinstance(out, dict) else None


HEADERS = [('Cache-Control', 'no-store'), ('X-Content-Type-Options', 'nosniff'), ('X-Robots-Tag', 'noindex, nofollow'),
           ('Referrer-Policy', 'no-referrer'), ('X-Frame-Options', 'DENY')]


def _send(start_response, status, obj, extra=()):
    data = json.dumps(obj).encode('utf-8')
    start_response(status, [('Content-Type', 'application/json'), ('Content-Length', str(len(data)))] + HEADERS + list(extra))
    return [data]


def _missing(start_response):
    """The same answer as any page that isn't there."""
    return _send(start_response, '404 Not Found', {'error': 'Not here.'})


def _count(name, key, now, add=False, window=3600):
    """How many times `key` did something in the last hour (and count one more)."""
    with _locked():
        seen = {k: [t for t in v if now - t < window] for k, v in _read(name, {}).items()}
        seen = {k: v for k, v in seen.items() if v}
        if add:
            seen.setdefault(key, []).append(now)
            _write(name, seen)
        return len(seen.get(key, []))


# ── the admin password (scrypt) ────────────────────────────────────────────────────────────────────────
def hash_password(pw, salt=None):
    salt = salt or secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode('utf-8'), salt=salt, n=SCRYPT['n'], r=SCRYPT['r'], p=SCRYPT['p'], maxmem=128 * 1024 * 1024, dklen=32)
    return 'scrypt$%d$%d$%d$%s$%s' % (SCRYPT['n'], SCRYPT['r'], SCRYPT['p'], b64u(salt), b64u(h))


def check_password(pw, stored):
    try:
        _, n, r, p, salt, h = stored.split('$')
        got = hashlib.scrypt(pw.encode('utf-8'), salt=unb64u(salt), n=int(n), r=int(r), p=int(p), maxmem=128 * 1024 * 1024, dklen=32)
    except (ValueError, AttributeError, TypeError):
        return False
    return hmac.compare_digest(got, unb64u(h))


COMMON = {'password', 'passw0rd', '123456789012', 'qwertyuiopas', 'aegisaegis12', 'letmeinletmein', 'administrator'}


def password_problem(pw):
    if not isinstance(pw, str) or len(pw) < MIN_PASSWORD:
        return 'At least %d characters (a few words together is easy to remember and hard to guess).' % MIN_PASSWORD
    if len(pw) > 256:
        return 'At most 256 characters.'
    if pw.lower() in COMMON or len(set(pw)) < 6:
        return 'That one is too easy to guess.'
    return None


# ── passkeys (WebAuthn) ────────────────────────────────────────────────────────────────────────────────
class CBORError(ValueError):
    pass


def cbor_load(data, at=0):
    """(value, next position) for the CBOR at `at`: enough for WebAuthn (ints, bytes, text, arrays, maps, simple)."""
    if at >= len(data):
        raise CBORError('ran out')
    head = data[at]
    major, info = head >> 5, head & 31
    at += 1
    if info < 24:
        n = info
    elif info in (24, 25, 26, 27):
        size = 1 << (info - 24)
        if at + size > len(data):
            raise CBORError('ran out')
        n = int.from_bytes(data[at:at + size], 'big')
        at += size
    else:
        raise CBORError('no lengths that go on and on here')
    if major == 0:
        return n, at
    if major == 1:
        return -1 - n, at
    if major in (2, 3):
        if at + n > len(data):
            raise CBORError('ran out')
        raw = data[at:at + n]
        return (raw if major == 2 else raw.decode('utf-8')), at + n
    if major == 4:
        out = []
        for _ in range(n):
            v, at = cbor_load(data, at)
            out.append(v)
        return out, at
    if major == 5:
        out = {}
        for _ in range(n):
            k, at = cbor_load(data, at)
            v, at = cbor_load(data, at)
            out[k] = v
        return out, at
    if major == 7:
        return {20: False, 21: True, 22: None}.get(info, None), at
    raise CBORError('tags aren\'t used here')


def _public_key(cose):
    """A COSE public key -> (the key, its algorithm)."""
    from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa
    kty, alg = cose.get(1), cose.get(3)
    if kty == 2 and alg == -7 and cose.get(-1) == 1:                       # ES256: P-256
        x, y = cose.get(-2), cose.get(-3)
        if not (isinstance(x, bytes) and isinstance(y, bytes) and len(x) == 32 and len(y) == 32):
            raise ValueError('a broken key')
        return ec.EllipticCurvePublicNumbers(int.from_bytes(x, 'big'), int.from_bytes(y, 'big'), ec.SECP256R1()).public_key(), -7
    if kty == 1 and alg == -8 and cose.get(-1) == 6:                       # EdDSA: Ed25519
        return ed25519.Ed25519PublicKey.from_public_bytes(cose.get(-2)), -8
    if kty == 3 and alg == -257:                                           # RS256
        n, e = cose.get(-1), cose.get(-2)
        key = rsa.RSAPublicNumbers(int.from_bytes(e, 'big'), int.from_bytes(n, 'big')).public_key()
        if key.key_size < 2048:
            raise ValueError('that RSA key is too small')
        return key, -257
    raise ValueError('a kind of passkey this website doesn\'t take (ES256, EdDSA and RS256 are fine)')


def _key_der(key):
    from cryptography.hazmat.primitives import serialization
    return key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)


def _load_der(der):
    from cryptography.hazmat.primitives import serialization
    return serialization.load_der_public_key(der)


def _verify_sig(der, alg, sig, signed):
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec, padding
    key = _load_der(der)
    try:
        if alg == -7:
            key.verify(sig, signed, ec.ECDSA(hashes.SHA256()))
        elif alg == -8:
            key.verify(sig, signed)
        elif alg == -257:
            key.verify(sig, signed, padding.PKCS1v15(), hashes.SHA256())
        else:
            return False
    except (InvalidSignature, ValueError, TypeError):
        return False
    return True


def _auth_data(raw):
    if len(raw) < 37:
        raise ValueError('authenticator data too short')
    out = {'rp': raw[:32], 'flags': raw[32], 'count': int.from_bytes(raw[33:37], 'big')}
    if out['flags'] & 0x40:                                               # AT: a new credential follows
        if len(raw) < 55:
            raise ValueError('authenticator data too short')
        n = int.from_bytes(raw[53:55], 'big')
        out['cred_id'] = raw[55:55 + n]
        if len(out['cred_id']) != n or n == 0 or n > 1023:
            raise ValueError('a broken credential id')
        out['cose'], _ = cbor_load(raw, 55 + n)
    return out


def _client_data(raw, kind, challenge, origin):
    try:
        cd = json.loads(raw.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        raise ValueError('client data isn\'t JSON')
    if cd.get('type') != kind:
        raise ValueError('not a %s' % kind)
    if not hmac.compare_digest(str(cd.get('challenge', '')), challenge):
        raise ValueError('a different challenge')
    if cd.get('origin') != origin:
        raise ValueError('it came from %s, not this website' % cd.get('origin'))
    if cd.get('crossOrigin'):
        raise ValueError('it came from inside another website')
    return cd


def verify_registration(cred, challenge, rp_id, origin):
    """A new passkey: checks it was made just now, for this website, with the user verified. Returns what to keep."""
    resp = cred.get('response') or {}
    _client_data(unb64u(resp.get('clientDataJSON')), 'webauthn.create', challenge, origin)
    att, _ = cbor_load(unb64u(resp.get('attestationObject')))
    if not isinstance(att, dict) or not isinstance(att.get('authData'), bytes):
        raise ValueError('a broken attestation')
    ad = _auth_data(att['authData'])
    if not hmac.compare_digest(ad['rp'], hashlib.sha256(rp_id.encode('utf-8')).digest()):
        raise ValueError('made for a different website')
    if not (ad['flags'] & 0x01 and ad['flags'] & 0x04):
        raise ValueError('the passkey has to check it\'s you (fingerprint, face or PIN)')
    if 'cose' not in ad:
        raise ValueError('no new passkey in it')
    key, alg = _public_key(ad['cose'])
    if b64u(ad['cred_id']) != cred.get('id'):
        raise ValueError('the passkey\'s id doesn\'t match')
    return {'id': b64u(ad['cred_id']), 'key': b64u(_key_der(key)), 'alg': alg, 'count': ad['count']}


def verify_assertion(cred, challenge, rp_id, origin, known):
    """A passkey sign-in: which of `known` signed, and its new counter. Raises ValueError if it isn't right."""
    pk = next((k for k in known if hmac.compare_digest(k['id'], str(cred.get('id') or ''))), None)
    if not pk:
        raise ValueError('a passkey this website doesn\'t know')
    resp = cred.get('response') or {}
    raw_ad, raw_cd = unb64u(resp.get('authenticatorData')), unb64u(resp.get('clientDataJSON'))
    _client_data(raw_cd, 'webauthn.get', challenge, origin)
    ad = _auth_data(raw_ad)
    if not hmac.compare_digest(ad['rp'], hashlib.sha256(rp_id.encode('utf-8')).digest()):
        raise ValueError('for a different website')
    if not (ad['flags'] & 0x01 and ad['flags'] & 0x04):
        raise ValueError('the passkey has to check it\'s you (fingerprint, face or PIN)')
    if not _verify_sig(unb64u(pk['key']), pk['alg'], unb64u(resp.get('signature')), raw_ad + hashlib.sha256(raw_cd).digest()):
        raise ValueError('the signature isn\'t right')
    if (ad['count'] or pk.get('count')) and ad['count'] <= pk.get('count', 0):
        raise ValueError('this passkey may have been copied (its counter went backwards)')
    return pk['id'], ad['count']


# ── challenges and sessions ────────────────────────────────────────────────────────────────────────────
def _new_challenge(purpose, bind=''):
    c = b64u(secrets.token_bytes(32))
    now = int(time.time())
    with _locked():
        ch = {k: v for k, v in _read('challenges.json', {}).items() if v['until'] > now}
        ch[sha(c)] = {'purpose': purpose, 'bind': bind, 'until': now + CHALLENGE}
        _write('challenges.json', ch)
    return c


def _use_challenge(c, purpose, bind=''):
    """True once, for a challenge we made, for this purpose, not run out."""
    now = int(time.time())
    with _locked():
        ch = {k: v for k, v in _read('challenges.json', {}).items() if v['until'] > now}
        got = ch.pop(sha(str(c or '')), None)
        _write('challenges.json', ch)
    return bool(got and got['purpose'] == purpose and hmac.compare_digest(got['bind'], bind))


def _mac(cfg, text):
    return hmac.new(cfg['secret'].encode('utf-8'), text.encode('utf-8'), hashlib.sha256).hexdigest()


def new_session(cfg, ip, ua):
    sid = secrets.token_urlsafe(24)
    now = int(time.time())
    with _locked():
        c = config()
        c['sessions'] = {k: v for k, v in c.get('sessions', {}).items() if v['until'] > now}
        c['sessions'][sha(sid)] = {'until': now + SESSION, 'fresh': now, 'ip': ip, 'ua': sha(ua or '')[:16], 'made': now}
        _write('aegis.json', c)
    value = 'v1.%s.%s' % (sid, _mac(cfg, 'session|' + sid))
    return '%s=%s; Path=/aegis; HttpOnly; Secure; SameSite=Strict; Max-Age=%d' % (COOKIE, value, SESSION)


def _cookie(environ, name):
    for part in (environ.get('HTTP_COOKIE') or '').split(';'):
        k, _, v = part.strip().partition('=')
        if k == name:
            return v
    return ''


def session(environ, cfg):
    """The admin's session, if this request has a good one: (session id hash, its record), else (None, None)."""
    m = re.fullmatch(r'v1\.([A-Za-z0-9_-]{32})\.([0-9a-f]{64})', _cookie(environ, COOKIE))
    if not m or not cfg.get('secret') or not hmac.compare_digest(m.group(2), _mac(cfg, 'session|' + m.group(1))):
        return None, None
    key = sha(m.group(1))
    s = cfg.get('sessions', {}).get(key)
    if not s or s['until'] <= time.time() or s.get('ua') != sha(environ.get('HTTP_USER_AGENT') or '')[:16]:
        return None, None
    return key, s


def _same_origin(environ, cfg):
    """Changes must come from this website's own pages: the Origin header, and our header (which another website
    can't send without asking first)."""
    return environ.get('HTTP_ORIGIN') == cfg.get('origin') and environ.get('HTTP_X_AEGIS') == '1'


# ── members and their keys ─────────────────────────────────────────────────────────────────────────────
def new_key():
    prefix = ''.join(secrets.choice('abcdefghijkmnpqrstuvwxyz23456789') for _ in range(8))
    return prefix, 'aeg_%s_%s' % (prefix, secrets.token_urlsafe(32))


def add_member(name, days=None, per_day=None, models=None, note='', org=None, starts=None):
    """A new member and their key (returned once, kept only as a hash). With an enterprise (org), the key opens
    the enterprise's models, under its limits too."""
    prefix, key = new_key()
    now = int(time.time())
    cat = catalogue()
    org = org if org and org in _read('enterprises.json', {}) else None
    m = {'name': str(name)[:80] or 'someone', 'note': str(note)[:300], 'made': now, 'hash': sha(key),
         'until': now + int(days) * 86400 if days else None,
         'per_day': int(per_day or DEFAULT_LIMITS['per_day']),
         'models': sorted({x for x in (models or DEFAULT_LIMITS['models']) if x in cat}), 'off': False, 'used': None, 'org': org,
         'starts': starts}
    with _locked():
        members = _read('members.json', {})
        members[prefix] = m
        _write('members.json', members)
    return prefix, key


# ── enterprises: a company, its models, its limits, and its keys ─────────────────────────────────────────
def add_enterprise(name, days=None, per_day=None, all_per_day=None, models=None, note='', starts=None):
    """A new enterprise (no keys yet). Its id."""
    now = int(time.time())
    cat = catalogue()
    e = {'name': str(name)[:80] or 'a company', 'note': str(note)[:300], 'made': now,
         'until': now + int(days) * 86400 if days else None,
         'per_day': int(per_day or DEFAULT_LIMITS['per_day']), 'all_per_day': int(all_per_day) if all_per_day else None,
         'models': sorted({x for x in (models or DEFAULT_LIMITS['models']) if x in cat}), 'off': False, 'starts': starts}
    with _locked():
        es = _read('enterprises.json', {})
        eid = 'e' + secrets.token_hex(4)
        while eid in es:
            eid = 'e' + secrets.token_hex(4)
        es[eid] = e
        _write('enterprises.json', es)
    return eid


def access(member):
    """What a key opens now: its enterprise's models (and that enterprise's switch and end date, as well as its
    own) if it has one; else its own models."""
    org = _read('enterprises.json', {}).get(member.get('org') or '') if member.get('org') else None
    cat = catalogue()
    ends = [u for u in (member.get('until'), (org or {}).get('until')) if u]
    starts = [u for u in (member.get('starts'), (org or {}).get('starts')) if u]
    return {'models': [m for m in (org or member).get('models', []) if m in cat], 'per_day': int(member.get('per_day') or DEFAULT_LIMITS['per_day']),
            'org': org, 'org_id': member.get('org') if org else None, 'off': bool(member.get('off')), 'org_off': bool((org or {}).get('off')),
            'until': min(ends) if ends else None, 'starts': max(starts) if starts else None}


def starts_of(ask, now=None):
    """A start time from the admin page (seconds since 1970, from a date it picked), or None. Within a year."""
    v = ask.get('starts')
    if v in (None, '', 0, '0'):
        return None
    try:
        v = int(float(v))
    except (TypeError, ValueError):
        raise ValueError('starts: a date')
    now = int(now or time.time())
    if not now - 86400 <= v <= now + 366 * 86400:
        raise ValueError('starts: a date within the next year')
    return v if v > now else None


def opens_on(t):
    return time.strftime('%A %B %d, %Y at %H:%M UTC', time.gmtime(t)).replace(' 0', ' ')


# ── scheduled wake-ups: a model woken (and kept awake a while) at a set time, once, every day or on weekdays ───
# The website has no clock of its own on PythonAnywhere's free plan, so a wake that's due is sent with the next request
# the website gets (anyone's, or the admin page's own every 30 seconds while it's open), at most an hour late; later
# than that it's skipped (a wake for a meeting that's over helps no one) and the next one is set.
REPEATS = ('once', 'daily', 'weekdays')


def _next_at(at, repeat):
    while True:
        at += 86400
        if repeat != 'weekdays' or time.gmtime(at).tm_wday < 5:
            return at


def run_schedule(cfg=None, now=None):
    """Send the wake-ups that are due. Returns what it did ([(which, minutes)])."""
    now = int(now or time.time())
    sched = _read('schedule.json', [])
    if not any(not x.get('done') and x['at'] <= now for x in sched):
        return []
    cfg = cfg or config()
    did = []
    with _locked():
        sched = _read('schedule.json', [])
        for x in sched:
            if x.get('done') or x['at'] > now:
                continue
            if now - x['at'] <= 3600:
                k3 = cfg.get('kinds', {}).get(x['which'], 'k3') == 'k3' and x['which'] != 'hyperion'
                cost = round(x['minutes'] / 60 * float((cfg.get('k3') or {}).get('rate') or K3_RATE), 2) if k3 else 0.0
                cap = (cfg.get('k3') or {}).get('cap')
                if k3 and cap and spend(now) + cost > float(cap):
                    audit('scheduled wake of %s skipped: past this month\'s limit' % x['which'], '-')
                else:
                    wake(cfg, x['which'], hold=max(x['minutes'] * 60, HOLD) if k3 else 0, now=now)
                    audit('scheduled wake: %s%s' % (x['which'], ' for %d minutes' % x['minutes'] if x['minutes'] and k3 else ''), '-')
                    did.append((x['which'], x['minutes']))
            if x['repeat'] == 'once':
                x['done'] = True
            else:
                while x['at'] <= now:
                    x['at'] = _next_at(x['at'], x['repeat'])
        _write('schedule.json', [x for x in sched if not x.get('done') or now - x['at'] < 7 * 86400])
    return did


def org_today(eid, now=None):
    """Requests today from all of an enterprise's keys together."""
    return sum(used_today(p, now) for p, m in _read('members.json', {}).items() if m.get('org') == eid)


def member_for(key):
    """(prefix, member) for a key, or (None, None). Constant time on the secret part."""
    m = KEY.fullmatch(str(key or ''))
    if not m:
        return None, None
    member = _read('members.json', {}).get(m.group(1))
    if not member or not hmac.compare_digest(member['hash'], sha(key)):
        return None, None
    return m.group(1), member


def _bearer(environ):
    auth = environ.get('HTTP_AUTHORIZATION') or ''
    return auth[7:].strip() if auth.lower().startswith('bearer ') else ''


def _used(prefix, model, now):
    day = time.strftime('%Y-%m-%d', time.gmtime(now))
    with _locked():
        u = _read('usage.json', {})
        mine = u.setdefault(prefix, {})
        mine = {d: v for d, v in mine.items() if d >= time.strftime('%Y-%m-%d', time.gmtime(now - 90 * 86400))}
        mine.setdefault(day, {}).setdefault(model, 0)
        mine[day][model] += 1
        u[prefix] = mine
        _write('usage.json', u)
        members = _read('members.json', {})
        if prefix in members:
            members[prefix]['used'] = int(now)
            _write('members.json', members)
        return sum(mine[day].values())


def used_today(prefix, now=None):
    day = time.strftime('%Y-%m-%d', time.gmtime(now or time.time()))
    return sum(_read('usage.json', {}).get(prefix, {}).get(day, {}).values())


# ── RunPod ─────────────────────────────────────────────────────────────────────────────────────────────
def runpod(cfg, method, url, body=None, timeout=60):
    """(status, answer) from RunPod with the owner's key. Never shows the key, even in errors."""
    data = json.dumps(body).encode('utf-8') if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={'Authorization': 'Bearer ' + cfg['runpod_key'], 'Content-Type': 'application/json',
                                                                          'Accept': 'application/json', 'User-Agent': 'aegis-gateway'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(32 * 1024 * 1024)
            return r.status, json.loads(raw.decode('utf-8') or '{}')
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read(65536).decode('utf-8') or '{}')
        except ValueError:
            return e.code, {'error': 'RunPod said %d' % e.code}
    except (urllib.error.URLError, OSError, ValueError) as e:
        why = str(getattr(e, 'reason', e))
        if 'Tunnel connection failed: 403' in why or 'ProxyError' in why:
            why = 'this website isn\'t allowed to reach RunPod (api.runpod.ai is on PythonAnywhere\'s list for free accounts: check the address in the code)'
        return 0, {'error': 'Couldn\'t reach RunPod: %s' % why}


def health(cfg, which):
    ep = cfg.get('endpoints', {}).get(which)
    if not ep:
        return {'error': 'not set up'}
    code, h = runpod(cfg, 'GET', (API % ep) + '/health', timeout=20)
    if code != 200:
        return {'error': h.get('error') or 'RunPod said %d' % code}
    w = h.get('workers') or {}
    return {'warm': sum(int(w.get(k) or 0) for k in WARM_STATES), 'starting': int(w.get('initializing') or 0),
            'jobs': h.get('jobs') or {}, 'workers': w}


HOLD = 180                # seconds a member's wake keeps Kimi K3 awake (peachytime), unless a request comes sooner
HOLD_MOST = 4 * 3600      # the owner's "keep awake" can be up to this
AGAIN = 90                # seconds before the same endpoint is woken again (a wake that's already on its way is enough)


def wake(cfg, which, hold=0, who='owner', now=None):
    """peachytime: start a worker before anyone needs it. Our own workers get {"do": "peachytime", "hold": seconds}:
    they load at once and stay awake that long, or until a real request has been answered. A vLLM endpoint gets a
    one-token request instead. Returns the wake's job id (or None)."""
    now = now or time.time()
    ep = cfg.get('endpoints', {}).get(which)
    if not ep:
        return None
    kind = cfg.get('kinds', {}).get(which, 'k3') if which not in ('hyperion', 'quick') else 'vllm' if which == 'quick' else 'hyperion'
    hold = max(0, min(int(hold or 0), HOLD_MOST))
    if kind == 'vllm':
        model = next((m for m, v in MODELS.items() if v['endpoint'] == which), '')
        body = {'input': {'openai_route': '/v1/chat/completions',
                          'openai_input': {'model': (cfg.get('quick_model') or 'phaethon-nyx') if which == 'quick' else _serving(cfg, model),
                                           'max_tokens': 1, 'messages': [{'role': 'user', 'content': 'ok'}]}}}
    else:
        body = {'input': {'do': 'peachytime', 'hold': hold if kind == 'k3' else 0}}
    body['policy'] = {'executionTimeout': (hold + 3600) * 1000, 'ttl': (hold + 7200) * 1000}
    code, out = runpod(cfg, 'POST', (API % ep) + '/run', body, timeout=20)
    jid = out.get('id') if code in (200, 201) else None
    if jid:
        _remember_job(jid, who, now, kind='wake', endpoint=which, hold=hold, billed=kind == 'k3')
        with _locked():
            w = _read('wakes.json', {})
            w[which] = dict(w.get(which) or {}, at=int(now), job=jid, hold=hold)
            _write('wakes.json', w)
    return jid


def peachytime(cfg, which, hold, who, now):
    """A member's (or Helios's) wake, sent only when it helps: not while the budget is used up or Kimi K3 is paused,
    and not again while a wake is already on its way. ('awake'|'waking'|'woken'|'skipped', why)."""
    if not cfg.get('endpoints', {}).get(which):
        return 'skipped', 'not set up'
    kind = cfg.get('kinds', {}).get(which, 'k3') if which != 'hyperion' else 'hyperion'
    if kind == 'k3':
        cap = (cfg.get('k3') or {}).get('cap')
        if cap and spend(now) >= float(cap):
            return 'skipped', 'this month\'s Kimi K3 budget is used up'
        if breaker(which):
            return 'skipped', 'Kimi K3 is paused after errors'
    last = _read('wakes.json', {}).get(which) or {}
    if now - last.get('warm', 0) < AWAKE_FOR and (kind != 'k3' or not hold):       # (RunPod's health count isn't trusted:
        return 'awake', 'it answered a moment ago'                                     #  it lists sleeping workers as idle)
    if now - last.get('at', 0) < AGAIN:
        return 'waking', 'a wake is already on its way'
    return ('woken', 'it\'s loading now') if wake(cfg, which, hold=hold if kind == 'k3' else 0, who=who, now=now) else ('skipped', 'RunPod didn\'t take it')


def settle(cfg, now, most=6):
    """Count finished wakes in the month's Kimi K3 spending (a held worker is billed like a working one). Looks at a
    few at a time, each at most once a minute."""
    jobs = _read('jobs.json', {})
    todo = [(j, v) for j, v in jobs.items() if v.get('kind') == 'wake' and v.get('billed') and not v.get('charged')
            and now - v.get('looked', v['at']) >= 60][:most]
    for jid, v in todo:
        ep = cfg.get('endpoints', {}).get(v.get('endpoint'))
        if not ep:
            continue
        code, st = runpod(cfg, 'GET', (API % ep) + '/status/' + jid, timeout=15)
        if code == 200 and st.get('status') in ('COMPLETED', 'FAILED', 'CANCELLED', 'TIMED_OUT'):
            _charge(cfg, jid, st, now)
        else:
            with _locked():
                j = _read('jobs.json', {})
                if jid in j:
                    if code == 404 or now - j[jid]['at'] > 86400:
                        j[jid]['charged'] = -1                          # (gone from RunPod: nothing more to learn)
                    else:
                        j[jid]['looked'] = int(now)
                    _write('jobs.json', j)


# ── the members' API ───────────────────────────────────────────────────────────────────────────────────
def api(environ, start_response, rest, method, cfg):
    now = time.time()
    ip = _ip(environ)
    if _count('wrong-keys.json', ip, now) >= BAD_KEYS:
        return _missing(start_response)
    prefix, member = member_for(_bearer(environ))
    if not member:
        _count('wrong-keys.json', ip, now, add=True)
        return _missing(start_response)                       # (a wrong key learns nothing, not even that this is Aegis)
    acc = access(member)
    if acc['off']:
        return _send(start_response, '403 Forbidden', {'error': 'Your Aegis access has been turned off.'})
    if acc['org_off']:
        return _send(start_response, '403 Forbidden', {'error': '%s\'s access has been turned off.' % acc['org']['name']})
    if acc['until'] and acc['until'] < now:
        return _send(start_response, '403 Forbidden', {'error': 'Your Aegis access ran out. Ask for it again.'})
    if acc.get('starts') and acc['starts'] > now:
        return _send(start_response, '403 Forbidden', {'error': 'Your access opens on %s.' % opens_on(acc['starts']), 'starts': acc['starts']})
    allowed = acc['models']
    cat = catalogue()
    if not cfg.get('runpod_key') and not any(m in NYX for m in allowed):
        return _send(start_response, '503 Service Unavailable', {'error': 'Aegis isn\'t ready yet.'})

    if rest == ['models'] and method == 'GET':
        org = acc['org'] or {}
        return _send(start_response, '200 OK', {'object': 'list', 'data': [{'id': m, 'object': 'model', 'owned_by': 'hyperion', 'name': cat[m]['name'],
                                                                             'about': cat[m]['about'], 'kind': cat[m]['kind'], 'line': cat[m]['line']}
                                                                            for m in allowed],
                                                'you': {'name': member['name'], 'today': used_today(prefix, now), 'per_day': acc['per_day'],
                                                        'until': acc['until'], 'enterprise': org.get('name'),
                                                        'enterprise_today': org_today(acc['org_id'], now) if org else None,
                                                        'enterprise_per_day': org.get('all_per_day')}})

    def gate(model):
        if model not in allowed:
            return _send(start_response, '403 Forbidden', {'error': 'You can use: %s.' % ', '.join(allowed)})
        if used_today(prefix, now) >= acc['per_day']:
            return _send(start_response, '429 Too Many Requests', {'error': 'That\'s your %d for today. More tomorrow (UTC).' % acc['per_day']})
        org = acc['org'] or {}
        if org.get('all_per_day') and org_today(acc['org_id'], now) >= int(org['all_per_day']):
            return _send(start_response, '429 Too Many Requests', {'error': 'That\'s all of %s\'s %d for today. More tomorrow (UTC).'
                                                                   % (org['name'], int(org['all_per_day']))})
        return None

    if rest == ['chat', 'completions'] and method == 'POST':
        ask = _json(environ, MAX_CHAT)
        if ask is None:
            return _send(start_response, '400 Bad Request', {'error': 'A JSON body, at most 2 MB.'})
        model = str(ask.get('model') or (allowed[0] if allowed else 'phaethon-aegis'))
        if model not in cat or cat[model]['kind'] != 'chat':
            return _send(start_response, '400 Bad Request', {'error': 'model: one of %s.' % ', '.join(m for m in allowed if cat[m]['kind'] == 'chat')})
        no = gate(model)
        if no:
            return no
        if ask.get('stream'):
            return _send(start_response, '400 Bad Request', {'error': 'Aegis doesn\'t stream yet: leave out "stream".'})
        if not isinstance(ask.get('messages'), list) or not ask['messages'] or not all(isinstance(m, dict) for m in ask['messages']):
            return _send(start_response, '400 Bad Request', {'error': 'messages: a list like [{"role": "user", "content": "Hello"}].'})
        try:
            max_tokens = max(1, min(int(ask.get('max_tokens') or 4096), MAX_TOKENS if model not in NYX else 8192))
        except (TypeError, ValueError):
            return _send(start_response, '400 Bad Request', {'error': 'max_tokens: a whole number.'})
        fwd = {k: v for k, v in ask.items() if k in ('messages', 'tools', 'tool_choice', 'temperature', 'top_p', 'max_tokens', 'stop', 'seed',
                                                     'response_format', 'chat_template_kwargs', 'reasoning_effort')}
        fwd['max_tokens'] = max_tokens
        if model in NYX:
            return nyx_chat(start_response, prefix, model, fwd, now)
        which, ep, kind = chat_endpoint(cfg, model)
        if not ep or not cfg.get('runpod_key'):
            return _send(start_response, '503 Service Unavailable', {'error': 'Aegis isn\'t ready yet.'})
        if kind == 'k3':
            return k3_chat(start_response, cfg, prefix, model, fwd, now, quick=bool(ask.get('quick', member.get('quick', True))))
        fwd['model'] = _serving(cfg, model)                       # (a vLLM endpoint: its OpenAI route, as a queued job, which waits
        fwd['n'] = 1                                              #  through a wake-up; a direct call gave up after 100 seconds)
        jid = _submit(cfg, ep, {'openai_route': '/v1/chat/completions', 'openai_input': fwd})
        if not jid:
            return _send(start_response, '502 Bad Gateway', {'error': 'Aegis couldn\'t reach %s. Try again in a minute.' % MODELS[model]['name']})
        _used(prefix, model, now)
        _remember_job(jid, prefix, now, kind='chat', model=model, endpoint=which)
        return k3_result(start_response, cfg, jid, {'model': model, 'endpoint': which}, now, wait=K3_WAIT)

    if rest == ['peachytime'] and method == 'POST':           # wake a model before asking it (Helios does this as a session opens)
        ask = _json(environ, 4096) or {}
        want = str(ask.get('model') or (allowed[0] if allowed else 'phaethon-aegis'))
        models = [m for m in allowed if cat[m]['kind'] == 'chat'] if want == 'all' else [want]
        if not models or any(m not in allowed for m in models):
            return _send(start_response, '403 Forbidden', {'error': 'You can use: %s.' % ', '.join(allowed)})
        try:
            hold = max(0, min(int(ask.get('hold', HOLD)), 900))
        except (TypeError, ValueError):
            return _send(start_response, '400 Bad Request', {'error': 'hold: seconds, up to 900.'})
        seen, out = {}, {}
        for m in models:
            if m in NYX:
                which = 'nyx:' + cat[m]['endpoint']
                if which not in seen:
                    H = _helios()
                    state = H.wake(H.config(), cat[m]['endpoint'], 'aeg:' + prefix, now)
                    seen[which] = {'state': 'woken' if state == 'waking' else state, 'note': state}
            else:
                which = chat_endpoint(cfg, m)[0] if MODELS[m]['kind'] == 'chat' else 'hyperion'
                if which not in seen:
                    state, why = peachytime(cfg, which, hold, prefix, now)
                    seen[which] = {'state': state, 'note': why}
            out[m] = seen[which]
        return _send(start_response, '200 OK', {'models': out, 'hold': hold})

    if len(rest) == 3 and rest[:2] == ['chat', 'jobs'] and method == 'GET':
        jid = rest[2]
        job = _read('jobs.json', {}).get(jid) if re.fullmatch(r'[A-Za-z0-9-]{8,80}', jid) else None
        if not job or job.get('who') != prefix or job.get('kind') != 'chat':
            return _missing(start_response)
        if job.get('nyx'):
            return nyx_result(start_response, jid, job, now, wait=0)
        return k3_result(start_response, cfg, jid, job, now, wait=0)

    if rest == ['run'] and method == 'POST':
        ask = _json(environ, MAX_RUN)
        if ask is None or not isinstance(ask.get('input'), dict):
            return _send(start_response, '400 Bad Request', {'error': 'A JSON body like {"input": {"do": "plan", ...}}, at most 12 MB.'})
        mine = 'hyperion-aegis' in allowed and cfg.get('runpod_key') and cfg.get('endpoints', {}).get('hyperion')
        theirs = [m for m in ('hyperion-' + str(ask['input'].get('line') or ''), 'hyperion-aether', 'hyperion-nyx') if m in allowed and m in NYX]
        model = 'hyperion-aegis' if mine or not theirs else theirs[0]
        no = gate(model)
        if no:
            return no
        if model in NYX:                                       # (Helios's own Kepler, Hermes and Orion: Aether's or Nyx's)
            return nyx_run(start_response, prefix, ask['input'], now, model)
        inp = dict(ask['input'], line='aegis')
        if inp.get('version') is None and _approved(cfg, 'hyperion-aegis'):
            inp['version'] = _approved(cfg, 'hyperion-aegis')
        _used(prefix, 'hyperion-aegis', now)
        code, out = runpod(cfg, 'POST', (API % cfg['endpoints']['hyperion']) + '/runsync', {'input': inp}, timeout=90)
        if code != 200:
            return _send(start_response, '502 Bad Gateway', {'error': out.get('error') or 'The model didn\'t answer.'})
        if out.get('id'):
            _remember_job(out['id'], prefix, now)
        return _send(start_response, '200 OK', _job_view(out))

    if len(rest) == 2 and rest[0] == 'status' and method == 'GET':
        jid = rest[1]
        job = _read('jobs.json', {}).get(jid) if re.fullmatch(r'[A-Za-z0-9-]{8,80}', jid) else None
        if not job or job.get('who') != prefix:
            return _missing(start_response)
        if job.get('nyx'):
            return nyx_result(start_response, jid, job, now, wait=0)
        code, out = runpod(cfg, 'GET', (API % cfg['endpoints']['hyperion']) + '/status/' + jid, timeout=30)
        if code != 200:
            return _send(start_response, '502 Bad Gateway', {'error': out.get('error') or 'RunPod didn\'t say.'})
        return _send(start_response, '200 OK', _job_view(out))
    return _missing(start_response)


# ── the Nyx models, for enterprises: on Helios's own endpoints, counted here ─────────────────────────────────
def _nyx_submit(model, inp):
    """Queue a job on the Helios endpoint for a Nyx model. (job id, which endpoint), or (None, why)."""
    H = _helios()
    hcfg = H.config()
    which = H.MODELS[model]['endpoint']
    ep = hcfg.get('endpoints', {}).get(which)
    if not hcfg.get('runpod_key') or not ep:
        return None, '%s isn\'t set up on this website yet.' % H.MODELS[model]['name']
    code, out = H.runpod(hcfg, 'POST', (API % ep) + '/run', {'input': inp, 'policy': {'executionTimeout': 900000, 'ttl': 3600000}}, timeout=30)
    if code not in (200, 201) or not out.get('id'):
        return None, 'Couldn\'t reach %s. Try again in a minute.' % H.MODELS[model]['name']
    return out['id'], which


def nyx_chat(start_response, prefix, model, fwd, now):
    H = _helios()
    hcfg = H.config()
    inp = fwd
    if hcfg.get('kinds', {}).get(H.MODELS[model]['endpoint'], 'llm') == 'vllm':
        inp = {'openai_route': '/v1/chat/completions', 'openai_input': dict(fwd, model=hcfg.get('served', {}).get(model) or model, n=1)}
    jid, which = _nyx_submit(model, inp)
    if not jid:
        return _send(start_response, '503 Service Unavailable', {'error': which})
    _used(prefix, model, now)
    _remember_job(jid, prefix, now, kind='chat', model=model, endpoint=which, nyx=True)
    return nyx_result(start_response, jid, {'kind': 'chat', 'model': model, 'endpoint': which}, now, wait=K3_WAIT)


def nyx_run(start_response, prefix, inp, now, model='hyperion-nyx'):
    H = _helios()
    jid, which = _nyx_submit(model, dict(inp, line=H.MODELS[model]['line']))
    if not jid:
        return _send(start_response, '503 Service Unavailable', {'error': which})
    if str(inp.get('do')) not in H.NOT_COUNTED:
        _used(prefix, model, now)
    _remember_job(jid, prefix, now, kind='run', model=model, endpoint=which, nyx=True)
    return nyx_result(start_response, jid, {'kind': 'run', 'model': model, 'endpoint': which}, now, wait=K3_WAIT)


def _nyx_charge(hcfg, jid, st, now):
    """What an enterprise's Nyx job cost (an estimate, by Helios's rates), kept apart from Helios's free use."""
    with _locked():
        jobs = _read('jobs.json', {})
        j = jobs.get(jid)
        if not j or j.get('charged') is not None:
            return
        rate = float(_helios().limits(hcfg)['rates'].get(j.get('endpoint'), 1.0))
        run, wait = float(st.get('executionTime') or 0) / 1000, float(st.get('delayTime') or 0) / 1000
        j['charged'] = round((run + (wait if wait > 60 else 0)) / 3600 * rate, 5)
        _write('jobs.json', jobs)
        u = _read('usage.json', {})
        sp = u.setdefault('_nyx', {})
        sp[_month(now)] = round(sp.get(_month(now), 0.0) + j['charged'], 5)
        _write('usage.json', u)


def nyx_spend(now=None):
    return float(_read('usage.json', {}).get('_nyx', {}).get(_month(now or time.time()), 0.0))


def nyx_result(start_response, jid, job, now, wait=0):
    """A Nyx job's answer when it's done (chat: OpenAI-style; run: RunPod-style); a 202 while it isn't."""
    H = _helios()
    hcfg = H.config()
    ep = hcfg.get('endpoints', {}).get(job['endpoint'])
    if not ep:
        return _missing(start_response)
    end = time.time() + wait
    chat = job.get('kind') == 'chat'
    while True:
        code, st = H.runpod(hcfg, 'GET', (API % ep) + '/status/' + jid, timeout=20)
        status = st.get('status') if code == 200 else None
        if status in ('COMPLETED', 'FAILED', 'CANCELLED', 'TIMED_OUT'):
            _nyx_charge(hcfg, jid, st, now)
        if status == 'COMPLETED':
            H._warm(job['endpoint'], time.time())
        if status in ('COMPLETED', 'FAILED', 'CANCELLED', 'TIMED_OUT') and not chat:
            return _send(start_response, '200 OK', _job_view(st))
        if status == 'COMPLETED':
            out = chat_output(st.get('output'))
            if out.get('error') or not out.get('choices'):
                return _send(start_response, '502 Bad Gateway', {'error': 'The model couldn\'t answer that: %s.' % _why(out)})
            out['model'] = job.get('model')
            out.pop('refresh_worker', None)
            return _send(start_response, '200 OK', out)
        if status in ('FAILED', 'CANCELLED', 'TIMED_OUT'):
            return _send(start_response, '502 Bad Gateway', {'error': 'The model couldn\'t finish that (%s). Try again.' % status.lower().replace('_', ' ')})
        if code == 404:
            return _missing(start_response)
        if code != 200 and code != 0:
            return _send(start_response, '502 Bad Gateway', {'error': st.get('error') or 'RunPod said %d.' % code})
        if time.time() >= end:
            waking = status in (None, 'IN_QUEUE')
            note = 'The model is waking up (a few minutes after a quiet spell).' if waking else 'Working on it.'
            if chat:
                body = {'id': jid, 'object': 'chat.completion.job', 'status': (status or 'IN_QUEUE').lower(), 'poll': '/aegis/v1/chat/jobs/' + jid}
            else:
                body = {'id': jid, 'status': status or 'IN_QUEUE', 'poll': '/aegis/v1/status/' + jid}
            body.update(retry=K3_RETRY, warming=waking, note=note)
            return _send(start_response, '202 Accepted', body, [('Retry-After', str(K3_RETRY))])
        time.sleep(1.5)


# ── Kimi K3 (serve/llm in hyperion-model-training): queued jobs, a breaker, a quick stand-in, a monthly cap ──────
K3_WAIT = 4               # seconds a chat request waits for Kimi K3 before it gets a job number to come back with (short:
                          # a free PythonAnywhere website has few workers, and one waiting request mustn't hold them up)
K3_RETRY = 5              # seconds the 202 tells the caller to wait before asking again
BREAK_AFTER = 3           # failures in a row before the breaker opens...
BREAK_FOR = 600           # ...for this many seconds (Kimi K3 gets a rest; the quick model answers meanwhile)
K3_RATE = 86.32           # dollars an hour for 8 B300s on RunPod Serverless (python3 site_aegis.py setup changes it)
K3_IDLE = 60              # the endpoint's idle timeout: billed once more after each sitting


def chat_endpoint(cfg, model):
    """(which, endpoint id, kind) for a chat model. One Kimi K3 worker can be both Phaethon-Aegis and the coder."""
    which = MODELS[model]['endpoint']
    eps = cfg.get('endpoints', {})
    if which == 'code' and not eps.get('code'):
        which = 'phaethon'
    return which, eps.get(which), cfg.get('kinds', {}).get(which, 'k3')


def breaker(which, ok=None):
    """True while the breaker is open (it failed BREAK_AFTER times in a row lately). ok=True/False records a result."""
    now = time.time()
    if ok is None:
        return _read('breaker.json', {}).get(which, {}).get('until', 0) > now
    with _locked():
        b = _read('breaker.json', {})
        st = b.get(which) or {'fails': 0, 'until': 0}
        if ok:
            st = {'fails': 0, 'until': 0}
        else:
            st['fails'] = st.get('fails', 0) + 1
            if st['fails'] >= BREAK_AFTER:
                st['until'] = now + BREAK_FOR
        b[which] = st
        _write('breaker.json', b)
    if not ok and st.get('until', 0) > now:
        audit('breaker open: %s' % which, fails=st['fails'])
    return st.get('until', 0) > now


def _month(now):
    return time.strftime('%Y-%m', time.gmtime(now))


def spend(now=None):
    """Kimi K3's estimated GPU cost this month (on the high side: it's for the cap; RunPod's bill is the real one)."""
    return float(_read('usage.json', {}).get('_spend', {}).get(_month(now or time.time()), 0.0))


def _charge(cfg, jid, st, now):
    """Add a finished job's GPU time to the month's, once: its run, and the wait if a worker had to wake for it."""
    rate = float((cfg.get('k3') or {}).get('rate') or K3_RATE)
    run, wait = float(st.get('executionTime') or 0) / 1000, float(st.get('delayTime') or 0) / 1000
    woke = wait > 60                                            # (a worker had to wake: its loading, and later its idle minute)
    cost = (run + (wait + float((cfg.get('k3') or {}).get('idle') or K3_IDLE) if woke else 0)) / 3600 * rate
    with _locked():
        jobs = _read('jobs.json', {})
        if jobs.get(jid, {}).get('charged'):
            return 0.0
        if jid in jobs:
            jobs[jid]['charged'] = round(cost, 4)
            _write('jobs.json', jobs)
        u = _read('usage.json', {})
        sp = u.setdefault('_spend', {})
        sp[_month(now)] = round(sp.get(_month(now), 0.0) + cost, 4)
        _write('usage.json', u)
    return cost


def _submit(cfg, ep, body, tries=3):
    """Queue a job on a RunPod endpoint, trying again (1 s, 3 s) if RunPod is briefly unreachable. Its id, or None."""
    for k in range(tries):
        code, out = runpod(cfg, 'POST', (API % ep) + '/run', {'input': body, 'policy': {'executionTimeout': 3600000, 'ttl': 7200000}}, timeout=30)
        if code in (200, 201) and out.get('id'):
            return out['id']
        if code and code < 500 and code != 429:
            return None
        time.sleep((1, 3, 0)[k])
    return None


def quick(cfg, fwd):
    """The quick stand-in (a small model on its own endpoint, if there is one): its answer, or None."""
    ep = cfg.get('endpoints', {}).get('quick')
    if not ep:
        return None
    body = dict(fwd, model=cfg.get('quick_model') or 'phaethon-nyx', n=1)
    code, out = runpod(cfg, 'POST', (API % ep) + '/openai/v1/chat/completions', body, timeout=120)
    return out if code == 200 and out.get('choices') else None


def _quick_or(start_response, cfg, fwd, model, why, ok=True):
    got = quick(cfg, fwd) if ok else None                          # ("quick": false asks for Kimi K3 or nothing)
    if got:
        got.update(model=model, served_by='the quick model (%s)' % why.rstrip('.'))
        return _send(start_response, '200 OK', got)
    return _send(start_response, '503 Service Unavailable', {'error': why + ' Try again in a few minutes.', 'retry': 120}, [('Retry-After', '120')])


def k3_chat(start_response, cfg, prefix, model, fwd, now, quick_ok=True, **kw):
    quick_ok = kw.get('quick', quick_ok)
    which, ep, _ = chat_endpoint(cfg, model)
    cap = (cfg.get('k3') or {}).get('cap')
    settle(cfg, now, most=2)                                       # (finished wakes count too)
    if cap and spend(now) >= float(cap):
        return _quick_or(start_response, cfg, fwd, model, 'This month\'s Kimi K3 budget is used up.', quick_ok)
    if breaker(which):
        return _quick_or(start_response, cfg, fwd, model, 'Kimi K3 is having trouble.', quick_ok)
    if quick_ok and cfg.get('endpoints', {}).get('quick'):
        h = health(cfg, which)
        if not h.get('error') and not h['warm']:                  # asleep: the quick model answers now, and Kimi K3 wakes for what's next
            if not h['starting'] and now - (_read('wakes.json', {}).get(which) or {}).get('at', 0) >= AGAIN:
                wake(cfg, which, hold=HOLD, who=prefix, now=now)
            got = quick(cfg, fwd)
            if got:
                _used(prefix, model, now)
                got.update(model=model, served_by='the quick model, while Kimi K3 wakes up')
                return _send(start_response, '200 OK', got)
    jid = _submit(cfg, ep, fwd)
    if jid:
        _used(prefix, model, now)
    if not jid:
        breaker(which, False)
        return _quick_or(start_response, cfg, fwd, model, 'Aegis couldn\'t reach Kimi K3.', quick_ok)
    _remember_job(jid, prefix, now, kind='chat', model=model, endpoint=which)
    return k3_result(start_response, cfg, jid, {'model': model, 'endpoint': which}, now, wait=K3_WAIT)


def k3_result(start_response, cfg, jid, job, now, wait=0):
    """The job's answer if it's done; else a 202 with where to come back to (nothing is lost meanwhile)."""
    which, model = job.get('endpoint') or 'phaethon', job.get('model') or 'phaethon-aegis'
    ep = cfg.get('endpoints', {}).get(which)
    k3 = cfg.get('kinds', {}).get(which, 'k3') == 'k3'
    name = 'Kimi K3' if k3 else MODELS.get(model, {}).get('name', 'The model')
    end = time.time() + wait
    while True:
        code, st = runpod(cfg, 'GET', (API % ep) + '/status/' + jid, timeout=20)
        status = st.get('status')
        if code == 200 and status == 'COMPLETED':
            _warmed(which, time.time())
            out = chat_output(st.get('output'))
            if out.get('error') or not out.get('choices'):
                if k3:
                    breaker(which, False)
                return _send(start_response, '502 Bad Gateway', {'error': '%s couldn\'t answer that: %s. Try again.' % (name, _why(out))})
            if k3:
                _charge(cfg, jid, st, now)
                breaker(which, True)
            out['model'] = model
            out.pop('refresh_worker', None)
            return _send(start_response, '200 OK', out)
        if code == 200 and status in ('FAILED', 'CANCELLED', 'TIMED_OUT'):
            if k3:
                breaker(which, False)
            return _send(start_response, '502 Bad Gateway', {'error': '%s couldn\'t finish that (%s). Try again.' % (name, status.lower().replace('_', ' '))})
        if code == 404:
            return _missing(start_response)
        if time.time() >= end:
            waking = status in (None, 'IN_QUEUE')
            return _send(start_response, '202 Accepted', {'id': jid, 'object': 'chat.completion.job', 'status': (status or 'IN_QUEUE').lower(),
                                                          'poll': '/aegis/v1/chat/jobs/' + jid, 'retry': K3_RETRY, 'warming': waking,
                                                          'note': '%s is waking up (a few minutes after a quiet spell).' % name if waking else '%s is working on it.' % name},
                         [('Retry-After', str(K3_RETRY))])
        time.sleep(2)


def _warmed(which, now):
    """A job just finished on this endpoint: its worker is up for a while."""
    with _locked():
        w = _read('wakes.json', {})
        w[which] = dict(w.get(which) or {}, warm=int(now))
        _write('wakes.json', w)


def _job_view(r):
    return {'id': r.get('id'), 'status': r.get('status'), 'output': r.get('output'), 'error': r.get('error')}


def _remember_job(jid, prefix, now, **more):
    with _locked():
        jobs = {k: v for k, v in _read('jobs.json', {}).items() if now - v['at'] < 86400}
        jobs[jid] = dict({'who': prefix, 'at': int(now)}, **more)
        _write('jobs.json', jobs)


def _approved(cfg, model):
    return (_read('versions.json', {}).get('approved') or {}).get(model)


def _serving(cfg, model):
    """The name the endpoint serves the approved version under (vLLM serves each approved LoRA by name)."""
    return _approved(cfg, model) or model


def look_for_versions(cfg):
    """Ask the Aegis endpoint which new versions are waiting (train_aegis/improve.py propose lists them), and add any new
    ones to the candidates here. Nothing is used until it's approved."""
    ep = cfg.get('endpoints', {}).get('hyperion')
    if not ep:
        return {'error': 'The hyperion-aegis endpoint isn\'t set up (python3 site_aegis.py setup).'}
    code, out = runpod(cfg, 'POST', (API % ep) + '/runsync', {'input': {'do': 'candidates'}}, timeout=90)
    if code != 200 or (out.get('output') or {}).get('error'):
        return {'error': (out.get('output') or {}).get('error') or out.get('error') or 'RunPod said %d' % code}
    if out.get('status') not in (None, 'COMPLETED'):
        return {'error': 'The endpoint is waking up: try again in a minute.'}
    got = (out.get('output') or {}).get('candidates') or []
    new = 0
    with _locked():
        v = _read('versions.json', {})
        have = {(c['model'], c['version']) for c in v.get('candidates', [])}
        for c in got:
            key = (str(c.get('model')), str(c.get('version')))
            if key[0] in MODELS and re.fullmatch(r'[a-z0-9][a-z0-9.-]{2,60}', key[1]) and key not in have:
                v.setdefault('candidates', []).append({'model': key[0], 'version': key[1], 'about': str(c.get('about') or '')[:300],
                                                       'scores': {str(k)[:40]: x for k, x in (c.get('scores') or {}).items()
                                                                  if isinstance(x, (int, float))},
                                                       'found': int(time.time())})
                have.add(key)
                new += 1
        _write('versions.json', v)
    return {'new': new, 'waiting': len([c for c in v.get('candidates', []) if c.get('decided') is None])}


# ── claim links ────────────────────────────────────────────────────────────────────────────────────────
def make_claim(name, days=None, per_day=None, models=None, note='', org=None, starts=None):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    with _locked():
        claims = {k: v for k, v in _read('claims.json', {}).items() if v['until'] > now}
        claims[sha(token)] = {'name': str(name)[:80], 'days': days, 'per_day': per_day, 'models': models, 'note': str(note)[:300], 'until': now + CLAIM_FOR,
                              'org': org, 'starts': starts}
        _write('claims.json', claims)
    return token


def claim(token):
    """The member's key, once. None if the link was used, ran out or never was."""
    now = int(time.time())
    with _locked():
        claims = {k: v for k, v in _read('claims.json', {}).items() if v['until'] > now}
        c = claims.pop(sha(str(token or '')), None)
        _write('claims.json', claims)
    if not c:
        return None
    prefix, key = add_member(c['name'], c['days'], c['per_day'], c['models'], c['note'], c.get('org'), c.get('starts'))
    return prefix, key, c['name']


# ── the admin side ─────────────────────────────────────────────────────────────────────────────────────
def _page(start_response, name, cfg):
    path = os.path.join(HERE, 'pages', name)
    try:
        with open(path, encoding='utf-8') as f:
            text = f.read()
    except OSError:
        return _missing(start_response)
    text = text.replace('{{admin}}', cfg.get('admin_path', '')).replace('{{rp_name}}', 'Aegis')
    data = text.encode('utf-8')
    csp = "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; " \
          "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    start_response('200 OK', [('Content-Type', 'text/html; charset=utf-8'), ('Content-Length', str(len(data))), ('Content-Security-Policy', csp)] + HEADERS)
    return [data]


def _script(start_response, name):
    with open(os.path.join(HERE, 'pages', name), 'rb') as f:
        data = f.read()
    start_response('200 OK', [('Content-Type', 'text/javascript; charset=utf-8'), ('Content-Length', str(len(data)))] + HEADERS)
    return [data]


def admin(environ, start_response, rest, method, cfg):
    now = time.time()
    ip = _ip(environ)
    if rest in ([], ['']) and method == 'GET':
        return _page(start_response, 'aegis-admin.html', cfg)
    if rest == ['admin.js'] and method == 'GET':
        return _script(start_response, 'aegis-admin.js')
    if method == 'POST' and not _same_origin(environ, cfg):
        return _send(start_response, '403 Forbidden', {'error': 'Only from this website\'s own page.'})
    ask = (_json(environ) or {}) if method == 'POST' else {}

    # first time (or after a reset): the one-time setup link
    if rest == ['setup', 'start'] and method == 'POST':
        if not _setup_ok(cfg, ask.get('token')):
            audit('setup link refused', ip)
            return _send(start_response, '403 Forbidden', {'error': 'That setup link has been used or ran out. Make a new one: python3 site_aegis.py reset'})
        problem = password_problem(ask.get('password'))
        if problem:
            return _send(start_response, '400 Bad Request', {'error': problem})
        bind = sha(str(ask.get('token')))
        return _send(start_response, '200 OK', {'options': _create_options(cfg, _new_challenge('register', bind))})
    if rest == ['setup', 'finish'] and method == 'POST':
        token = str(ask.get('token') or '')
        if not _setup_ok(cfg, token) or password_problem(ask.get('password')):
            return _send(start_response, '403 Forbidden', {'error': 'Start again from the setup link.'})
        cred = ask.get('credential') or {}
        if not _use_challenge(_challenge_of(cred), 'register', sha(token)):
            return _send(start_response, '403 Forbidden', {'error': 'That took too long. Try again.'})
        try:
            pk = verify_registration(cred, _challenge_of(cred), cfg['rp_id'], cfg['origin'])
        except (ValueError, KeyError, TypeError) as e:
            audit('setup passkey refused', ip, why=str(e))
            return _send(start_response, '400 Bad Request', {'error': 'That passkey didn\'t work: %s.' % e})
        with _locked():
            c = config()
            c['password'] = hash_password(ask['password'])
            c['passkeys'] = [dict(pk, name=str(ask.get('name') or 'my passkey')[:40], added=int(now))]
            c.pop('setup', None)
            c['sessions'] = {}
            _write('aegis.json', c)
        audit('admin set up (password and passkey)', ip)
        return _send(start_response, '200 OK', {'ok': True})

    # signing in: the password, then the passkey
    if rest == ['login', 'password'] and method == 'POST':
        if _count('bad-passwords.json', ip, now) >= BAD_PASSWORDS or _count('bad-passwords.json', '*', now) >= BAD_ALL:
            return _send(start_response, '429 Too Many Requests', {'error': 'Too many wrong passwords. Sign-in is shut for a while.'})
        if not cfg.get('password') or not cfg.get('passkeys'):
            return _send(start_response, '409 Conflict', {'error': 'Not set up yet: use the setup link from the console.'})
        if not check_password(str(ask.get('password') or ''), cfg['password']):
            _count('bad-passwords.json', ip, now, add=True)
            _count('bad-passwords.json', '*', now, add=True)
            audit('wrong admin password', ip)
            return _send(start_response, '403 Forbidden', {'error': 'That isn\'t the password.'})
        step = secrets.token_urlsafe(24)                      # only this browser, only for the next 3 minutes
        challenge = _new_challenge('login', sha(step))
        return _send(start_response, '200 OK', {'step': step, 'options': {'challenge': challenge, 'rpId': cfg['rp_id'], 'timeout': CHALLENGE * 1000,
                                                                          'userVerification': 'required',
                                                                          'allowCredentials': [{'type': 'public-key', 'id': p['id']} for p in cfg['passkeys']]}})
    if rest == ['login', 'passkey'] and method == 'POST':
        cred = ask.get('credential') or {}
        if not _use_challenge(_challenge_of(cred), 'login', sha(str(ask.get('step') or ''))):
            return _send(start_response, '403 Forbidden', {'error': 'That took too long, or the password step was skipped. Start again.'})
        try:
            pid, count = verify_assertion(cred, _challenge_of(cred), cfg['rp_id'], cfg['origin'], cfg.get('passkeys', []))
        except (ValueError, KeyError, TypeError) as e:
            _count('bad-passwords.json', ip, now, add=True)
            audit('admin passkey refused', ip, why=str(e))
            return _send(start_response, '403 Forbidden', {'error': 'That passkey didn\'t work: %s.' % e})
        with _locked():
            c = config()
            for p in c.get('passkeys', []):
                if p['id'] == pid:
                    p['count'], p['used'] = count, int(now)
            _write('aegis.json', c)
        cookie = new_session(config(), ip, environ.get('HTTP_USER_AGENT'))
        audit('admin signed in', ip)
        return _send(start_response, '200 OK', {'ok': True}, [('Set-Cookie', cookie)])

    # everything else: signed in only
    sid, s = session(environ, cfg)
    if not s:
        return _send(start_response, '401 Unauthorized', {'error': 'Sign in.', 'signin': True})
    who = {'ip': ip}

    if rest == ['logout'] and method == 'POST':
        _end_sessions(None if ask.get('everywhere') else sid)
        audit('admin signed out' + (' everywhere' if ask.get('everywhere') else ''), ip)
        return _send(start_response, '200 OK', {'ok': True}, [('Set-Cookie', '%s=; Path=/aegis; HttpOnly; Secure; SameSite=Strict; Max-Age=0' % COOKIE)])
    if rest == ['state'] and method == 'GET':
        settle(cfg, now)
        members = _read('members.json', {})
        claims = _read('claims.json', {})
        versions = _read('versions.json', {})
        es = _read('enterprises.json', {})
        return _send(start_response, '200 OK', {
            'members': [dict({k: v for k, v in m.items() if k != 'hash'}, id=p, today=used_today(p, now)) for p, m in sorted(members.items(), key=lambda x: -x[1]['made'])],
            'enterprises': [dict(e, id=eid, today=org_today(eid, now), keys=len([1 for m in members.values() if m.get('org') == eid]))
                            for eid, e in sorted(es.items(), key=lambda x: x[1]['name'].lower())],
            'claims': [{'name': c['name'], 'until': c['until'], 'org': c.get('org')} for c in claims.values() if c['until'] > now],
            'models': {k: dict(v, approved=_approved(cfg, k) if k in MODELS else None) for k, v in catalogue().items()},
            'nyx': {'spend': round(nyx_spend(now), 2)},
            'endpoints': {k: bool(v) for k, v in cfg.get('endpoints', {}).items()},
            'passkeys': [{'id': p['id'][:10], 'name': p.get('name'), 'added': p.get('added'), 'used': p.get('used')} for p in cfg.get('passkeys', [])],
            'sessions': len([1 for v in cfg.get('sessions', {}).values() if v['until'] > now]),
            'candidates': versions.get('candidates', []), 'approved': versions.get('approved', {}), 'site': cfg.get('origin'),
            'schedule': [x for x in _read('schedule.json', []) if not x.get('done')],
            'fresh': now - s.get('fresh', 0) < FRESH, 'until': s['until'],
            'k3': {'spend': round(spend(now), 2), 'cap': (cfg.get('k3') or {}).get('cap'), 'rate': (cfg.get('k3') or {}).get('rate') or K3_RATE,
                   'breaker': {k: v for k, v in _read('breaker.json', {}).items()}, 'quick': bool(cfg.get('endpoints', {}).get('quick')),
                   'wakes': {k: dict(v, until=v['at'] + v.get('hold', 0)) for k, v in _read('wakes.json', {}).items()}}})
    if rest == ['audit'] and method == 'GET':
        return _send(start_response, '200 OK', {'audit': audit_tail()})
    if rest == ['health'] and method == 'GET':
        return _send(start_response, '200 OK', {k: health(cfg, k) for k in ENDPOINTS})
    if rest == ['wake'] and method == 'POST':
        which = ask.get('which')
        if which not in ENDPOINTS:
            return _send(start_response, '400 Bad Request', {'error': 'which: ' + ', '.join(ENDPOINTS)})
        try:
            minutes = max(0, min(int(ask.get('minutes') or 0), HOLD_MOST // 60))   # keep it awake (peachytime), for a demo or a meeting
        except (TypeError, ValueError):
            return _send(start_response, '400 Bad Request', {'error': 'minutes: a whole number, up to %d.' % (HOLD_MOST // 60)})
        k3 = cfg.get('kinds', {}).get(which, 'k3') == 'k3' and which != 'hyperion'
        cost = round(minutes / 60 * float((cfg.get('k3') or {}).get('rate') or K3_RATE), 2) if k3 else 0.0
        cap = (cfg.get('k3') or {}).get('cap')
        if k3 and cap and spend(now) + cost > float(cap):
            return _send(start_response, '409 Conflict', {'error': 'That would be about $%.2f, past this month\'s limit ($%s, $%.2f spent).' % (cost, cap, spend(now))})
        jid = wake(cfg, which, hold=max(minutes * 60, HOLD) if k3 else 0, now=now)
        audit('woke %s%s' % (which, ' for %d minutes' % minutes if minutes and k3 else ''), ip)
        return _send(start_response, '200 OK' if jid else '502 Bad Gateway', {'ok': bool(jid), 'minutes': minutes if k3 else 0, 'about': cost})
    if rest == ['tick']:                                      # (the page, now and then: due wake-ups went out on the way in)
        return _send(start_response, '200 OK', {'ok': True})
    if rest == ['schedule', 'add'] and method == 'POST':
        which, repeat = ask.get('which'), ask.get('repeat') or 'once'
        if which not in ENDPOINTS or repeat not in REPEATS:
            return _send(start_response, '400 Bad Request', {'error': 'which: %s; repeat: %s' % (', '.join(ENDPOINTS), ', '.join(REPEATS))})
        try:
            at = int(float(ask.get('at')))
            minutes = max(0, min(int(ask.get('minutes') or 0), HOLD_MOST // 60))
        except (TypeError, ValueError):
            return _send(start_response, '400 Bad Request', {'error': 'at: a time; minutes: a whole number, up to %d.' % (HOLD_MOST // 60)})
        if not now - 60 <= at <= now + 366 * 86400:
            return _send(start_response, '400 Bad Request', {'error': 'at: a time from now to a year ahead.'})
        with _locked():
            sched = _read('schedule.json', [])
            if len([x for x in sched if not x.get('done')]) >= 40:
                return _send(start_response, '409 Conflict', {'error': 'That\'s 40 wake-ups already: remove some first.'})
            sid = 's' + secrets.token_hex(4)
            sched.append({'id': sid, 'which': which, 'at': at, 'minutes': minutes, 'repeat': repeat, 'made': int(now)})
            _write('schedule.json', sched)
        audit('wake-up scheduled: %s at %s (%s)' % (which, opens_on(at), repeat), ip)
        return _send(start_response, '200 OK', {'id': sid})
    if len(rest) == 3 and rest[0] == 'schedule' and rest[2] == 'delete' and method == 'POST':
        with _locked():
            sched = _read('schedule.json', [])
            left = [x for x in sched if x['id'] != rest[1]]
            if len(left) == len(sched):
                return _missing(start_response)
            _write('schedule.json', left)
        audit('wake-up removed', ip)
        return _send(start_response, '200 OK', {'ok': True})
    if rest == ['members', 'add'] and method == 'POST':
        name = str(ask.get('name') or '').strip()
        if not name:
            return _send(start_response, '400 Bad Request', {'error': 'Who is it for?'})
        days, per_day, models = _limits(ask)
        org = str(ask.get('org') or '') or None
        if org and org not in _read('enterprises.json', {}):
            return _missing(start_response)
        try:
            starts = starts_of(ask, now)
        except ValueError as e:
            return _send(start_response, '400 Bad Request', {'error': str(e)})
        if ask.get('how') == 'key':
            prefix, key = add_member(name, days, per_day, models, ask.get('note', ''), org, starts)
            audit('member added (key shown once)', ip, member=prefix, name=name, enterprise=org or '-')
            return _send(start_response, '200 OK', {'key': key, 'id': prefix})
        token = make_claim(name, days, per_day, models, ask.get('note', ''), org, starts)
        audit('claim link made', ip, name=name, enterprise=org or '-')
        return _send(start_response, '200 OK', {'link': '%s/aegis/claim#%s' % (cfg['origin'], token), 'hours': CLAIM_FOR // 3600})
    if len(rest) == 3 and rest[0] == 'members' and method == 'POST':
        prefix, what = rest[1], rest[2]
        with _locked():
            members = _read('members.json', {})
            m = members.get(prefix)
            if not m:
                return _missing(start_response)
            out = {'ok': True}
            if what == 'off':
                m['off'] = True
            elif what == 'on':
                m['off'] = False
            elif what == 'limits':
                days, per_day, models = _limits(ask)
                m.update(per_day=per_day, models=models, until=(int(now) + days * 86400) if days else None)
            elif what == 'models':                                  # (a key of its own; an enterprise's keys follow the enterprise)
                m['models'] = _models_of(ask)
            elif what == 'enterprise':
                org = str(ask.get('org') or '') or None
                if org and org not in _read('enterprises.json', {}):
                    return _missing(start_response)
                m['org'] = org
            elif what == 'rotate':
                p2, key = new_key()
                members.pop(prefix)
                m['hash'], m['rotated'] = sha(key), int(now)
                members[p2] = m
                out = {'key': key, 'id': p2}
            elif what == 'delete':
                members.pop(prefix)
            else:
                return _missing(start_response)
            _write('members.json', members)
        audit('member ' + what, ip, member=prefix, name=m['name'])
        return _send(start_response, '200 OK', out)
    if rest == ['enterprises', 'add'] and method == 'POST':
        name = str(ask.get('name') or '').strip()
        if not name:
            return _send(start_response, '400 Bad Request', {'error': 'What is the company called?'})
        days, per_day, models = _limits(ask)
        try:
            starts = starts_of(ask, now)
        except ValueError as e:
            return _send(start_response, '400 Bad Request', {'error': str(e)})
        eid = add_enterprise(name, days, per_day, _count_or_none(ask.get('all_per_day')), models, ask.get('note', ''), starts)
        audit('enterprise added', ip, enterprise=eid, name=name, models=','.join(models))
        return _send(start_response, '200 OK', {'id': eid})
    if len(rest) == 3 and rest[0] == 'enterprises' and method == 'POST':
        eid, what = rest[1], rest[2]
        with _locked():
            es = _read('enterprises.json', {})
            e = es.get(eid)
            if not e:
                return _missing(start_response)
            gone = 0
            if what == 'off':
                e['off'] = True
            elif what == 'on':
                e['off'] = False
            elif what == 'models':
                e['models'] = _models_of(ask)
            elif what == 'limits':
                keep = ask.get('days') == 'keep'
                days, per_day, _ = _limits(dict(ask, days=None) if keep else ask)
                e.update(per_day=per_day, all_per_day=_count_or_none(ask.get('all_per_day')),
                         until=e.get('until') if keep else (int(now) + days * 86400) if days else None)
                if 'starts' in ask:
                    try:
                        e['starts'] = starts_of(ask, now)
                    except ValueError as err:
                        return _send(start_response, '400 Bad Request', {'error': str(err)})
                if ask.get('apply_per_day'):                         # (each of its keys gets the new daily number too)
                    members = _read('members.json', {})
                    for m in members.values():
                        if m.get('org') == eid:
                            m['per_day'] = per_day
                    _write('members.json', members)
            elif what == 'rename':
                name = str(ask.get('name') or '').strip()
                if not name:
                    return _send(start_response, '400 Bad Request', {'error': 'What is the company called?'})
                e['name'] = name[:80]
            elif what == 'delete':                                   # the enterprise, and every key it has
                es.pop(eid)
                members = _read('members.json', {})
                gone = len([p for p, m in members.items() if m.get('org') == eid])
                _write('members.json', {p: m for p, m in members.items() if m.get('org') != eid})
            else:
                return _missing(start_response)
            _write('enterprises.json', es)
        audit('enterprise ' + what, ip, enterprise=eid, name=e['name'], **({'models': ','.join(e['models'])} if what == 'models' else
                                                                         {'keys': gone} if what == 'delete' else {}))
        return _send(start_response, '200 OK', {'ok': True, 'models': e.get('models'), 'keys_deleted': gone})
    if rest == ['versions', 'look'] and method == 'POST':
        found = look_for_versions(cfg)
        if 'error' in found:
            return _send(start_response, '502 Bad Gateway', found)
        audit('looked for new versions', ip, new=found['new'])
        return _send(start_response, '200 OK', found)
    if rest == ['versions', 'decide'] and method == 'POST':
        model, version, ok = ask.get('model'), str(ask.get('version') or ''), bool(ask.get('approve'))
        with _locked():
            v = _read('versions.json', {})
            cand = next((c for c in v.get('candidates', []) if c['model'] == model and c['version'] == version), None)
            if not cand:
                return _missing(start_response)
            cand['decided'], cand['approved'] = int(now), ok
            if ok:
                v.setdefault('approved', {})[model] = version
            _write('versions.json', v)
        audit(('approved ' if ok else 'declined ') + '%s %s' % (model, version), ip)
        return _send(start_response, '200 OK', {'ok': True})

    # passkeys: only with a fresh passkey sign-in
    if rest[:1] == ['passkeys']:
        if now - s.get('fresh', 0) >= FRESH:
            return _send(start_response, '403 Forbidden', {'error': 'Sign in again with your passkey first (it has to be in the last 5 minutes).', 'fresh': True})
        if rest == ['passkeys', 'start'] and method == 'POST':
            return _send(start_response, '200 OK', {'options': _create_options(cfg, _new_challenge('register', sid))})
        if rest == ['passkeys', 'finish'] and method == 'POST':
            cred = ask.get('credential') or {}
            if not _use_challenge(_challenge_of(cred), 'register', sid):
                return _send(start_response, '403 Forbidden', {'error': 'That took too long. Try again.'})
            try:
                pk = verify_registration(cred, _challenge_of(cred), cfg['rp_id'], cfg['origin'])
            except (ValueError, KeyError, TypeError) as e:
                return _send(start_response, '400 Bad Request', {'error': 'That passkey didn\'t work: %s.' % e})
            with _locked():
                c = config()
                if any(p['id'] == pk['id'] for p in c['passkeys']):
                    return _send(start_response, '409 Conflict', {'error': 'That passkey is already here.'})
                c['passkeys'].append(dict(pk, name=str(ask.get('name') or 'another passkey')[:40], added=int(now)))
                _write('aegis.json', c)
            audit('passkey added', ip, name=str(ask.get('name') or ''))
            return _send(start_response, '200 OK', {'ok': True})
        if rest == ['passkeys', 'remove'] and method == 'POST':
            with _locked():
                c = config()
                want = str(ask.get('id') or '')
                gone = [p for p in c['passkeys'] if len(want) >= 10 and p['id'].startswith(want)]
                if len(gone) != 1:
                    return _missing(start_response)
                keep = [p for p in c['passkeys'] if p is not gone[0]]
                if not keep:
                    return _send(start_response, '409 Conflict', {'error': 'That\'s your only passkey: add another first.'})
                c['passkeys'] = keep
                _write('aegis.json', c)
            audit('passkey removed', ip)
            return _send(start_response, '200 OK', {'ok': True})
    return _missing(start_response)


def _models_of(ask):
    cat = catalogue()
    return sorted({m for m in (ask.get('models') or []) if isinstance(m, str) and m in cat})


def _count_or_none(x):
    try:
        n = int(x or 0)
    except (TypeError, ValueError):
        return None
    return max(1, min(10000000, n)) if n > 0 else None


def _limits(ask):
    try:
        days = int(ask.get('days') or 0) or None
        per_day = max(1, min(100000, int(ask.get('per_day') or DEFAULT_LIMITS['per_day'])))
    except (TypeError, ValueError):
        days, per_day = None, DEFAULT_LIMITS['per_day']
    if days is not None:
        days = max(1, min(3650, days))
    cat = catalogue()
    models = sorted({m for m in (ask.get('models') or DEFAULT_LIMITS['models']) if isinstance(m, str) and m in cat})
    return days, per_day, models or DEFAULT_LIMITS['models']


def _challenge_of(cred):
    """The challenge a passkey's answer is for (from its client data); checked against ours afterwards."""
    try:
        return json.loads(unb64u((cred.get('response') or {}).get('clientDataJSON')).decode('utf-8')).get('challenge', '')
    except (ValueError, AttributeError, UnicodeDecodeError):
        return ''


def _create_options(cfg, challenge):
    return {'challenge': challenge, 'rp': {'id': cfg['rp_id'], 'name': 'Aegis'},
            'user': {'id': b64u(cfg['user_id'].encode('utf-8')), 'name': 'aegis-admin', 'displayName': 'Aegis admin'},
            'pubKeyCredParams': [{'type': 'public-key', 'alg': a} for a in (-7, -8, -257)], 'timeout': CHALLENGE * 1000,
            'attestation': 'none', 'authenticatorSelection': {'userVerification': 'required', 'residentKey': 'preferred'},
            'excludeCredentials': [{'type': 'public-key', 'id': p['id']} for p in cfg.get('passkeys', [])]}


def _setup_ok(cfg, token):
    st = cfg.get('setup') or {}
    return bool(st and st.get('until', 0) > time.time() and hmac.compare_digest(st.get('hash', ''), sha(str(token or ''))))


def _end_sessions(only=None):
    with _locked():
        c = config()
        if only:
            c.get('sessions', {}).pop(only, None)
        else:
            c['sessions'] = {}
        _write('aegis.json', c)


# ── the claim page ─────────────────────────────────────────────────────────────────────────────────────
def claim_route(environ, start_response, method, cfg):
    if method == 'GET':
        return _page(start_response, 'aegis-claim.html', cfg)
    if method != 'POST' or environ.get('HTTP_ORIGIN') != cfg.get('origin') or environ.get('HTTP_X_AEGIS') != '1':
        return _missing(start_response)
    ip = _ip(environ)
    now = time.time()
    if _count('wrong-keys.json', ip, now) >= BAD_KEYS:
        return _missing(start_response)
    got = claim((_json(environ) or {}).get('token'))
    if not got:
        _count('wrong-keys.json', ip, now, add=True)
        return _send(start_response, '410 Gone', {'error': 'This link has been used or ran out. Ask for a new one.'})
    prefix, key, name = got
    audit('claim link used', ip, member=prefix, name=name)
    return _send(start_response, '200 OK', {'key': key, 'name': name, 'site': cfg.get('origin')})


# ── the way in ─────────────────────────────────────────────────────────────────────────────────────────
def route(environ, start_response, path, method):
    cfg = config()
    if not cfg.get('admin_path'):
        return _missing(start_response)
    try:
        run_schedule(cfg)                                     # (wake-ups that are due go out with any request)
    except Exception:                                         # (never in the way of the request itself)
        pass
    rest = path[len(PREFIX):].split('/')
    try:
        if rest[0] == 'v1':
            return api(environ, start_response, rest[1:], method, cfg)
        if rest[0] == 'claim' and len(rest) == 1:
            return claim_route(environ, start_response, method, cfg)
        if rest[0] == 'claim.js' and len(rest) == 1 and method == 'GET':
            return _script(start_response, 'aegis-claim.js')
        if hmac.compare_digest(rest[0].encode('utf-8', 'replace'), cfg['admin_path'].encode('utf-8')):
            return admin(environ, start_response, rest[1:], method, cfg)
    except (OSError, KeyError, ValueError, TypeError) as e:
        audit('error', _ip(environ), why=type(e).__name__)
        return _send(start_response, '500 Internal Server Error', {'error': 'Something went wrong on the website.'})
    return _missing(start_response)


# ── the console ────────────────────────────────────────────────────────────────────────────────────────
def _ask_line(prompt, default=''):
    got = input(prompt + (' [%s]' % default if default else '') + ': ').strip()
    return got or default


def setup_link(c):
    token = secrets.token_urlsafe(32)
    c['setup'] = {'hash': sha(token), 'until': int(time.time()) + SETUP_FOR}
    return '%s/aegis/%s#setup=%s' % (c['origin'], c['admin_path'], token)


def main(argv):
    what = argv[0] if argv else 'show'
    c = config()
    if what == 'setup':
        print('Aegis: set up (or change) the hidden access. Press Enter to keep what\'s there.\n')
        origin = _ask_line('The website\'s address', c.get('origin', 'https://djp7.pythonanywhere.com')).rstrip('/')
        if not re.fullmatch(r'https://[a-z0-9.-]+(:\d+)?', origin):
            print('It has to start with https:// and be only the address (no path).')
            return 1
        c['origin'], c['rp_id'] = origin, urllib.parse.urlsplit(origin).hostname
        c.setdefault('admin_path', secrets.token_urlsafe(18))
        c.setdefault('secret', secrets.token_hex(32))
        c.setdefault('user_id', secrets.token_hex(16))
        print('\nYour RunPod API key (best: a restricted key that can only use your Aegis endpoints). Nothing shows while you paste.')
        key = getpass.getpass('RunPod API key%s: ' % (' [keep]' if c.get('runpod_key') else '')).strip()
        if key:
            c['runpod_key'] = key
        eps = c.setdefault('endpoints', {})
        for k, label in (('hyperion', 'hyperion-aegis endpoint ID (Kepler, Hermes, Orion)'), ('phaethon', 'Kimi K3 endpoint ID (Phaethon-Aegis)'),
                         ('code', 'Phaethon-Code-Aegis endpoint ID (Enter: the same Kimi K3)')):
            got = _ask_line(label, eps.get(k, ''))
            if got and not re.fullmatch(r'[A-Za-z0-9_-]{4,64}', got):
                print('  (that doesn\'t look like an endpoint ID: skipped)')
                continue
            if got:
                eps[k] = got
        kinds = c.setdefault('kinds', {})
        got = _ask_line('What runs Phaethon\'s two: k3 (the serve/llm worker, peachytime inside) or vllm (RunPod\'s vLLM worker)', kinds.get('phaethon', 'k3'))
        if got in ('k3', 'vllm'):
            kinds['phaethon'] = kinds['code'] = got
        k3 = c.setdefault('k3', {})
        print('\nKimi K3 (the serve/llm worker). What its machine costs an hour, for the monthly cap (8 B300s: about 86.32).')
        got = _ask_line('Dollars an hour', str(k3.get('rate') or K3_RATE))
        k3['rate'] = float(got) if re.fullmatch(r'\d+(\.\d+)?', got) else K3_RATE
        got = _ask_line('Most to spend on Kimi K3 a month, in dollars (0: no cap)', str(k3.get('cap') or 200))
        k3['cap'] = float(got) if re.fullmatch(r'\d+(\.\d+)?', got) and float(got) > 0 else None
        got = _ask_line('A quick stand-in model\'s endpoint ID (optional; Enter for none)', eps.get('quick', ''))
        if got and re.fullmatch(r'[A-Za-z0-9_-]{4,64}', got):
            eps['quick'] = got
            c['quick_model'] = _ask_line('Its model name on that endpoint', c.get('quick_model', 'phaethon-nyx'))
        link = setup_link(c) if not c.get('passkeys') else None
        _write('aegis.json', c)
        audit('console setup')
        print('\nSaved in %s (only you can read it).' % home())
        if link:
            print('\nNow open this link in your browser, within 30 minutes, to set your password and passkey.')
            print('It works ONCE. Don\'t send it to anyone:\n\n   %s\n' % link)
        print('Your admin page (bookmark it; nothing links to it):\n\n   %s/aegis/%s\n' % (c['origin'], c['admin_path']))
        return 0
    if what == 'reset':
        if not c.get('origin'):
            print('Not set up yet: python3 site_aegis.py setup')
            return 1
        c.pop('passkeys', None)
        c.pop('password', None)
        c['sessions'] = {}
        c['admin_path'] = secrets.token_urlsafe(18)
        link = setup_link(c)
        _write('aegis.json', c)
        audit('console reset')
        print('Every admin session is ended, the old password and passkeys are gone, and the admin page has a new address.')
        print('Members keep their keys. Open this ONE-TIME link within 30 minutes:\n\n   %s\n' % link)
        return 0
    if what == 'lock':
        _end_sessions()
        audit('console lock')
        print('Every admin session is ended.')
        return 0
    if what == 'check':
        if not c.get('runpod_key'):
            print('Not set up yet: python3 site_aegis.py setup')
            return 1
        for k in ENDPOINTS:
            print('  %-9s %s' % (k, health(c, k)))
        return 0
    if what == 'show':
        if not c:
            print('Not set up yet: python3 site_aegis.py setup')
            return 0
        print('website     %s' % c.get('origin'))
        print('admin page  %s/aegis/%s' % (c.get('origin'), c.get('admin_path')))
        print('RunPod key  %s' % ('set' if c.get('runpod_key') else 'missing'))
        print('endpoints   %s' % ', '.join('%s=%s' % kv for kv in c.get('endpoints', {}).items()))
        print('passkeys    %d, password %s' % (len(c.get('passkeys', [])), 'set' if c.get('password') else 'not set'))
        print('members     %d' % len(_read('members.json', {})))
        return 0
    print(__doc__)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
