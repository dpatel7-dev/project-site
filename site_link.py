"""DiceLink's meeting point: how a laptop anywhere finds a Dice PC at home.

The two never talk through here once they've found each other: the picture and the keys go straight
from one to the other (WebRTC), or through the TURN relay gossip's calls use when a network is strict.
This is only the mailbox for the first hello (a few small messages), the "is it on?" light, and the
doorbell that wakes the PC (another Dice device at home sees it and sends the PC a Wake-on-LAN packet).

Everything in a mailbox is sealed on the PC or the laptop (AES-GCM, with a key only they have, from
the pairing code). This site only ever stores scrambled bytes, under an address made from that code.

    /dice/link/ice                      the servers that help the two find each other (STUN, TURN)
    /dice/link/<id>/send     POST       {to, from, box}: leave a sealed message
    /dice/link/<id>/recv     GET        ?me=host|viewer:<v>&after=<n>: messages for me (and, for the host, "I'm on")
    /dice/link/<id>/state    GET        is the PC on (and awake, or "off" like a TV)? is a wake waiting?
    /dice/link/<id>/wake     POST       ring the doorbell;  GET (a helper at home): is it ringing?
"""
import base64
import fcntl
import hashlib
import hmac
import json
import os
import re
import time
import urllib.parse

TTL = 180               # messages wait this long (seconds)
MAX_MSGS = 40           # per mailbox
MAX_BOX = 48 * 1024     # bytes in one sealed message
ONLINE = 25             # the PC says hello every few seconds: "on" means heard from within this many
WAKE_FOR = 150          # the doorbell rings this long
STUN = ['stun:stun.l.google.com:19302', 'stun:stun.cloudflare.com:3478']
CORS = [('Access-Control-Allow-Origin', '*'), ('Access-Control-Allow-Methods', 'GET, POST, OPTIONS'),
        ('Access-Control-Allow-Headers', 'Content-Type'), ('Access-Control-Max-Age', '600')]
ID = re.compile(r'[0-9a-f]{32}')
WHO = re.compile(r'host|viewer:[A-Za-z0-9_-]{4,24}|helper:[A-Za-z0-9_-]{4,24}')


def _dir():
    base = os.environ.get('SITE_DATA') or os.path.join(os.path.expanduser('~'), 'site-data')
    path = os.path.join(base, 'dice-link')
    os.makedirs(path, exist_ok=True)
    return path


def _send(start_response, status, obj):
    data = json.dumps(obj).encode('utf-8')
    start_response(status, [('Content-Type', 'application/json'), ('Content-Length', str(len(data))), ('Cache-Control', 'no-store'),
                            ('X-Content-Type-Options', 'nosniff')] + CORS)
    return [data]


class _Box:
    """One mailbox (a small JSON file), opened under a lock so two requests can't trip over each other."""

    def __init__(self, link_id):
        self.path = os.path.join(_dir(), link_id + '.json')
        self.lock = None
        self.data = None

    def __enter__(self):
        self.lock = open(self.path + '.lock', 'a+')
        fcntl.flock(self.lock, fcntl.LOCK_EX)
        try:
            with open(self.path, encoding='utf-8') as f:
                self.data = json.load(f)
        except (OSError, ValueError):
            self.data = {}
        d = self.data
        d.setdefault('n', 0)
        now = time.time()
        d['msgs'] = [m for m in d.get('msgs', []) if now - m.get('at', 0) < TTL][-MAX_MSGS:]
        return self

    def save(self):
        tmp = self.path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(self.data, f)
        os.replace(tmp, self.path)

    def __exit__(self, *exc):
        try:
            fcntl.flock(self.lock, fcntl.LOCK_UN)
        finally:
            self.lock.close()


def ice(now=None):
    """STUN, plus gossip's TURN relay when this site has one (a login that works for a day)."""
    out = [{'urls': STUN}]
    env = os.environ
    conf = {}
    try:
        with open(os.path.join(env.get('GOSSIP_DATA') or os.path.join(os.path.expanduser('~'), 'gossip-data'), 'config.json'), encoding='utf-8') as f:
            conf = json.load(f)
    except (OSError, ValueError):
        conf = {}
    server = env.get('GOSSIP_TURN_SERVER') or conf.get('turn_server') or ''
    secret = env.get('GOSSIP_TURN_SECRET') or conf.get('turn_secret') or ''
    if server and secret:
        username = '%d:dicelink' % (int(now or time.time()) + 86400)
        credential = base64.b64encode(hmac.new(secret.encode(), username.encode(), hashlib.sha1).digest()).decode()
        out.append({'urls': 'stun:' + server})
        out.append({'urls': ['turn:%s?transport=udp' % server, 'turn:%s?transport=tcp' % server], 'username': username, 'credential': credential})
    return out


def _body(environ, limit):
    try:
        n = int(environ.get('CONTENT_LENGTH') or 0)
    except ValueError:
        n = 0
    if n <= 0 or n > limit:
        return None
    try:
        return json.loads(environ['wsgi.input'].read(n))
    except (ValueError, KeyError):
        return None


def route(environ, start_response, path, method):
    """Everything under /dice/link; None if it isn't one of these."""
    if not path.startswith('/dice/link/'):
        return None
    if method == 'OPTIONS':
        start_response('204 No Content', [('Content-Length', '0')] + CORS)
        return [b'']
    if path == '/dice/link/ice':
        return _send(start_response, '200 OK', {'ice': ice()})
    m = re.fullmatch(r'/dice/link/([0-9a-f]{32})/(send|recv|state|wake)', path)
    if not m:
        return _send(start_response, '404 Not Found', {'error': 'Not here.'})
    link_id, what = m.group(1), m.group(2)
    q = {k: v[0] for k, v in urllib.parse.parse_qs(environ.get('QUERY_STRING') or '').items()}
    now = time.time()

    if what == 'send':
        if method != 'POST':
            return _send(start_response, '405 Method Not Allowed', {'error': 'Send with POST.'})
        b = _body(environ, MAX_BOX + 1024)
        if not isinstance(b, dict) or not WHO.fullmatch(str(b.get('to', ''))) or not WHO.fullmatch(str(b.get('from', ''))):
            return _send(start_response, '400 Bad Request', {'error': 'That message didn\'t look right.'})
        sealed = str(b.get('box') or '')
        if not sealed or len(sealed) > MAX_BOX or not re.fullmatch(r'[A-Za-z0-9+/=_-]+', sealed):
            return _send(start_response, '400 Bad Request', {'error': 'That message didn\'t look right.'})
        with _Box(link_id) as box:
            d = box.data
            d['n'] += 1
            d['msgs'].append({'n': d['n'], 'to': b['to'], 'from': b['from'], 'box': sealed, 'at': now})
            d['msgs'] = d['msgs'][-MAX_MSGS:]
            box.save()
        return _send(start_response, '200 OK', {'ok': True})

    if what == 'recv':
        me = q.get('me', '')
        if not WHO.fullmatch(me):
            return _send(start_response, '400 Bad Request', {'error': 'Who are you?'})
        try:
            after = int(q.get('after') or 0)
        except ValueError:
            after = 0
        with _Box(link_id) as box:
            d = box.data
            if me == 'host':
                d['host'] = now
                d['asleep'] = q.get('asleep') == '1'  # on, but "off" like a TV (standby): the doorbell wakes it
                if q.get('wake') == 'seen':
                    d['wake'] = 0
                box.save()
            mine = [{'n': x['n'], 'from': x['from'], 'box': x['box']} for x in d['msgs'] if x['n'] > after and (x['to'] == me or (me == 'host' and x['to'] == 'host'))]
            host_ago = now - d.get('host', 0) if d.get('host') else None
            out = {'msgs': mine, 'n': d['n'], 'on': host_ago is not None and host_ago < ONLINE,
                   'wake': bool(d.get('wake') and now - d['wake'] < WAKE_FOR), 'at': int(d.get('wake') or 0)}
        return _send(start_response, '200 OK', out)

    if what == 'state':
        with _Box(link_id) as box:
            d = box.data
            host_ago = now - d.get('host', 0) if d.get('host') else None
            on = host_ago is not None and host_ago < ONLINE
            return _send(start_response, '200 OK', {'on': on, 'asleep': bool(on and d.get('asleep')), 'seen': int(host_ago) if host_ago is not None else None,
                                                    'wake': bool(d.get('wake') and now - d['wake'] < WAKE_FOR), 'at': int(d.get('wake') or 0),
                                                    'helpers': len([1 for t in d.get('helpers', {}).values() if now - t < 120])})

    # the doorbell
    if method == 'POST':
        with _Box(link_id) as box:
            d = box.data
            d['wake'] = now
            box.save()
        return _send(start_response, '200 OK', {'ok': True})
    helper = q.get('helper', '')
    with _Box(link_id) as box:
        d = box.data
        if re.fullmatch(r'[A-Za-z0-9_-]{4,24}', helper):
            d.setdefault('helpers', {})[helper] = now
            d['helpers'] = {k: v for k, v in d['helpers'].items() if now - v < 3600}
            box.save()
        ringing = bool(d.get('wake') and now - d['wake'] < WAKE_FOR)
        on = bool(d.get('host') and now - d['host'] < ONLINE)
        return _send(start_response, '200 OK', {'wake': ringing, 'at': int(d.get('wake') or 0), 'on': on, 'asleep': bool(on and d.get('asleep'))})

