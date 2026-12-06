"""Hyperion Forge: people send a model to train, Dhruv's workstation trains it, they claim the result.

How it goes:
  1. You (the owner) make an invite code on the Forge admin page (/hyperion/forge/admin, which only opens
     in a browser the Sigil has unlocked) and give it to someone you know.
  2. They open /hyperion/forge, type the invite code, say what they want, and upload a Jupyter notebook
     (.ipynb), a Python script (.py) or a .zip of their project (up to 25 MB). They get a request id and a
     CLAIM CODE, shown once: whoever has the claim code gets the trained model.
  3. You read their code on the admin page (download it, look at it) and approve or decline it. Nothing
     runs until you approve it.
  4. The worker on your workstation (tools/forge_worker.py) asks the website for approved requests, trains
     each one inside a locked-down Docker container (no internet, its own folder only, a time limit), sends
     the log as it goes, and uploads what the code saved in /work/out.
  5. They check the status page, and when it says done, they type the claim code and download the model.

The website never runs anyone's code: it only keeps the files and the queue.

Where things are kept: ~/site-data/forge/ (outside this folder):
  forge.json                the worker token's hash, and the invites (their hashes)
  wrong-codes               wrong invite and claim codes, per address, for the last hour
  requests/<id>/meta.json   one request: what they asked for, its state, the claim code's hash
  requests/<id>/upload.*    their notebook, script or zip
  requests/<id>/log.txt     what the training printed
  requests/<id>/result.zip  what it made (gone 14 days after it's done)

States: uploading → waiting (for you) → approved → training → done or failed; or declined.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import time

import site_hyperion

UPLOAD_MAX = 25 * 1024 * 1024            # a notebook, a script or a zip of one
RESULT_MAX = 95 * 1024 * 1024            # what the training saved, zipped (PythonAnywhere takes uploads up to 100 MB)
STORE_MB = 300                           # everything the Forge keeps; new requests wait when it's full. A free
                                         # PythonAnywhere account has 512 MB in all; on a paid one, set "store_mb" in forge.json
LOG_MAX = 256 * 1024
KEEP_DAYS = 14                           # a result is kept this long after it's done
UPLOAD_HOURS = 1                         # a request that never got its file is dropped after this
BAD_CODES = 10                           # wrong invite or claim codes per address per hour
SUBMITS_PER_HOUR = 5                     # requests per address per hour
WAITING_MAX = 30                         # requests waiting for you, all together
KINDS = {'.ipynb': 'notebook', '.py': 'script', '.zip': 'zip'}
BASES = {'own': 'their own code', 'kepler': 'Kepler', 'hermes': 'Hermes', 'orion': 'Orion'}
BASES_READY = {'own'}                    # Kepler, Hermes and Orion: once they're trained
DATA_HOSTS = ('huggingface.co', 'github.com', 'raw.githubusercontent.com', 'kaggle.com', 'www.kaggle.com', 'zenodo.org',
              'drive.google.com', 'storage.googleapis.com')
ID = re.compile(r'[A-Za-z0-9_-]{16}')


# ── where things are kept ──────────────────────────────────────────────────────────────────────────

def _home():
    return os.path.join(site_hyperion._data(), 'forge')


def _dir(rid):
    return os.path.join(_home(), 'requests', rid)


def _read(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write(path, obj):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f)
    os.replace(tmp, path)


def _hash(text):
    return hashlib.sha256(('forge|' + (text or '').strip()).encode('utf-8')).hexdigest()


def config():
    return _read(os.path.join(_home(), 'forge.json'), {})


def _store_max():
    mb = config().get('store_mb', STORE_MB)
    return int(mb if isinstance(mb, (int, float)) and mb > 0 else STORE_MB) * 1024 * 1024


def _save_config(cfg):
    _write(os.path.join(_home(), 'forge.json'), cfg)
    os.chmod(os.path.join(_home(), 'forge.json'), 0o600)


def meta(rid):
    return _read(os.path.join(_dir(rid), 'meta.json'), None) if ID.fullmatch(rid or '') else None


def _save(m):
    _write(os.path.join(_dir(m['id']), 'meta.json'), m)


def all_requests():
    base = os.path.join(_home(), 'requests')
    out = []
    for rid in (os.listdir(base) if os.path.isdir(base) else []):
        m = meta(rid)
        if m:
            out.append(m)
    return sorted(out, key=lambda m: m.get('made', 0))


def _used_bytes():
    total = 0
    for root, _, files in os.walk(os.path.join(_home(), 'requests')):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def tidy(now=None):
    """Drop requests that never got their file, and results past their days."""
    now = now or time.time()
    for m in all_requests():
        old_upload = m['state'] == 'uploading' and now - m['made'] > UPLOAD_HOURS * 3600
        old_result = m['state'] in ('done', 'failed', 'declined') and now - (m.get('finished') or m['made']) > KEEP_DAYS * 86400
        if old_upload or old_result:
            shutil.rmtree(_dir(m['id']), ignore_errors=True)
        if old_upload:                   # the file never came: give the invite its go back
            cfg = config()
            for code, invite in cfg.get('invites', {}).items():
                if code.startswith(m.get('invite') or '-'):
                    invite['uses_left'] = invite.get('uses_left', 0) + 1
                    _save_config(cfg)
                    break


# ── counting wrong codes and requests, per address ─────────────────────────────────────────────────

def _count(kind, ip, now, add=False):
    path = os.path.join(_home(), 'counts-' + kind)
    seen = _read(path, {})
    seen = {k: [t for t in v if now - t < 3600] for k, v in seen.items() if isinstance(v, list)}
    seen = {k: v for k, v in seen.items() if v}
    if add:
        seen.setdefault(ip, []).append(now)
        _write(path, seen)
    return len(seen.get(ip, []))


# ── answers ────────────────────────────────────────────────────────────────────────────────────────

_send = site_hyperion._send
_body = site_hyperion._body
_ip = site_hyperion._ip


def _json(environ, limit=16384):
    try:
        got = json.loads((_body(environ, limit) or b'').decode('utf-8'))
        return got if isinstance(got, dict) else None
    except (ValueError, UnicodeDecodeError):
        return None


def _text(value, most):
    value = value if isinstance(value, str) else ''
    value = re.sub(r'[\x00-\x08\x0b-\x1f\x7f]', '', value).strip()
    return value[:most]


def public(m, now=None):
    """What anyone with the request id sees."""
    now = now or time.time()
    out = {k: m.get(k) for k in ('id', 'title', 'state', 'made', 'started', 'finished', 'base', 'kind', 'hours', 'note', 'progress')}
    out['base_name'] = BASES.get(m.get('base'), '?')
    if m['state'] in ('waiting', 'approved'):
        line = [r for r in all_requests() if r['state'] in ('waiting', 'approved')]
        out['place'] = next((i + 1 for i, r in enumerate(line) if r['id'] == m['id']), None)
    log = os.path.join(_dir(m['id']), 'log.txt')
    try:
        with open(log, encoding='utf-8', errors='replace') as f:
            out['log'] = f.read()[-6000:].splitlines()[-60:]
    except OSError:
        out['log'] = []
    res = os.path.join(_dir(m['id']), 'result.zip')
    out['result_bytes'] = os.path.getsize(res) if os.path.exists(res) else 0
    if m['state'] == 'done':
        out['keep_until'] = int((m.get('finished') or now) + KEEP_DAYS * 86400)
    out['claimed'] = bool(m.get('claimed'))
    out['now'] = int(now)
    return out


def _file_answer(start_response, path, name, ctype='application/octet-stream'):
    size = os.path.getsize(path)
    start_response('200 OK', [('Content-Type', ctype), ('Content-Length', str(size)), ('Cache-Control', 'no-store'),
                              ('X-Content-Type-Options', 'nosniff'),
                              ('Content-Disposition', 'attachment; filename="%s"' % re.sub(r'[^A-Za-z0-9._-]', '_', name))])
    def chunks():
        with open(path, 'rb') as f:
            for chunk in iter(lambda: f.read(1 << 16), b''):
                yield chunk
    return chunks()


def _read_upload(environ, limit, dest):
    """Copy a raw request body (a file) to dest. Returns its size, or None if there was none or it was too big."""
    try:
        size = int(environ.get('CONTENT_LENGTH') or 0)
    except ValueError:
        return None
    if size <= 0 or size > limit:
        return None
    left, src = size, environ['wsgi.input']
    os.makedirs(os.path.dirname(dest), mode=0o700, exist_ok=True)
    with open(dest + '.part', 'wb') as out:
        while left > 0:
            chunk = src.read(min(left, 1 << 16))
            if not chunk:
                break
            out.write(chunk)
            left -= len(chunk)
    if left:
        os.remove(dest + '.part')
        return None
    os.replace(dest + '.part', dest)
    return size


def _upload_path(m):
    return os.path.join(_dir(m['id']), 'upload' + m['ext'])


def _ticket(rid, until):
    cfg = config()
    if not cfg.get('ticket_key'):                # made once, the first time it's needed
        cfg['ticket_key'] = secrets.token_hex(32)
        _save_config(cfg)
    key = cfg['ticket_key'].encode('utf-8')
    return hmac.new(key, ('download|%s|%d' % (rid, until)).encode('utf-8'), hashlib.sha256).hexdigest()


# ── what people can do ─────────────────────────────────────────────────────────────────────────────

def new_request(environ, start_response, now):
    ip = _ip(environ)
    if _count('bad', ip, now) >= BAD_CODES:
        return _send(start_response, '429 Too Many Requests', {'error': 'Too many wrong codes. Try again in an hour.'})
    if _count('submit', ip, now) >= SUBMITS_PER_HOUR:
        return _send(start_response, '429 Too Many Requests', {'error': 'That\'s a lot of requests in an hour. Try again later.'})
    ask = _json(environ)
    if ask is None:
        return _send(start_response, '400 Bad Request', {'error': 'That wasn\'t a request.'})
    cfg = config()
    code = _hash(_text(ask.get('invite'), 100))
    invite = cfg.get('invites', {}).get(code)
    if not invite or invite.get('uses_left', 0) <= 0:
        n = _count('bad', ip, now, add=True)
        return _send(start_response, '403 Forbidden', {'error': 'That invite code isn\'t one Dhruv gave out (or it\'s used up).', 'left': max(0, BAD_CODES - n)})
    title, about = _text(ask.get('title'), 80), _text(ask.get('about'), 3000)
    name, ext = _text(ask.get('file_name'), 120), os.path.splitext(_text(ask.get('file_name'), 120).lower())[1]
    base, entry = ask.get('base') if ask.get('base') in BASES else 'own', _text(ask.get('entry'), 200)
    data = _text(ask.get('data_url'), 500)
    try:
        hours = max(1, min(24, int(ask.get('hours') or 2)))
    except (TypeError, ValueError):
        hours = 2
    problems = []
    if len(title) < 3:
        problems.append('Give it a name (3 letters or more).')
    if len(about) < 20:
        problems.append('Say what the model should learn to do (a sentence or two).')
    if ext not in KINDS:
        problems.append('Upload a .ipynb notebook, a .py script, or a .zip.')
    if base not in BASES_READY:
        problems.append('%s isn\'t ready to start from yet.' % BASES[base])
    if ext == '.zip' and not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_./-]{0,199}\.(py|ipynb)', entry or '') or '..' in entry:
        problems.append('For a .zip, say which file to run (like train.py or notebooks/train.ipynb).')
    if data:
        host = re.match(r'https://([^/:?#]+)', data)
        if not host or host.group(1).lower() not in DATA_HOSTS:
            problems.append('The data link has to start with https:// and be on %s.' % ', '.join(DATA_HOSTS[:5]))
    if not ask.get('agree'):
        problems.append('Tick that you read the rules.')
    if problems:
        return _send(start_response, '400 Bad Request', {'error': ' '.join(problems)})
    tidy(now)
    if sum(1 for r in all_requests() if r['state'] in ('uploading', 'waiting')) >= WAITING_MAX:
        return _send(start_response, '503 Service Unavailable', {'error': 'The queue is full right now. Try again in a few days.'})
    if _used_bytes() > _store_max():
        return _send(start_response, '503 Service Unavailable', {'error': 'The Forge is out of room right now. Try again in a few days.'})
    rid, upload, claim = secrets.token_urlsafe(12)[:16], secrets.token_urlsafe(18), '-'.join(secrets.token_hex(3) for _ in range(4))
    while not ID.fullmatch(rid) or os.path.exists(_dir(rid)):
        rid = secrets.token_urlsafe(12)[:16]
    m = {'id': rid, 'title': title, 'about': about, 'nick': _text(ask.get('nick'), 40), 'base': base, 'kind': KINDS[ext], 'ext': ext,
         'file_name': name, 'entry': entry if ext == '.zip' else ('upload' + ext), 'data_url': data, 'hours': hours,
         'state': 'uploading', 'made': int(now), 'invite': code[:12], 'invite_label': invite.get('label', ''),
         'upload_hash': _hash(upload), 'claim_hash': _hash(claim)}
    invite['uses_left'] = invite.get('uses_left', 1) - 1
    _save_config(cfg)
    _save(m)
    _count('submit', ip, now, add=True)
    return _send(start_response, '200 OK', {'id': rid, 'upload': upload, 'claim': claim, 'most_bytes': UPLOAD_MAX})


def take_upload(environ, start_response, rid, now):
    m = meta(rid)
    if not m or m['state'] != 'uploading' or not hmac.compare_digest(m['upload_hash'], _hash(environ.get('HTTP_X_UPLOAD_TOKEN', ''))):
        return _send(start_response, '404 Not Found', {'error': 'No request waiting for a file there.'})
    size = _read_upload(environ, UPLOAD_MAX, _upload_path(m))
    if size is None:
        return _send(start_response, '413 Payload Too Large', {'error': 'The file has to be 25 MB or less (put big data on Hugging Face and link it).'})
    if m['kind'] == 'notebook':
        try:
            with open(_upload_path(m), encoding='utf-8') as f:
                nb = json.load(f)
            assert isinstance(nb, dict) and isinstance(nb.get('cells'), list)
        except (OSError, ValueError, AssertionError, UnicodeDecodeError):
            os.remove(_upload_path(m))
            return _send(start_response, '400 Bad Request', {'error': 'That isn\'t a Jupyter notebook (.ipynb).'})
    m.update(state='waiting', bytes=size, uploaded=int(now))
    _save(m)
    return _send(start_response, '200 OK', {'id': rid, 'state': 'waiting'})


def claim(environ, start_response, rid, now):
    ip = _ip(environ)
    if _count('bad', ip, now) >= BAD_CODES:
        return _send(start_response, '429 Too Many Requests', {'error': 'Too many wrong codes. Try again in an hour.'})
    m, ask = meta(rid), _json(environ)
    if not m or not ask or not hmac.compare_digest(m['claim_hash'], _hash(_text(ask.get('claim'), 100))):
        n = _count('bad', ip, now, add=True)
        return _send(start_response, '403 Forbidden', {'error': 'That claim code doesn\'t match this request.', 'left': max(0, BAD_CODES - n)})
    if m['state'] != 'done' or not os.path.exists(os.path.join(_dir(rid), 'result.zip')):
        return _send(start_response, '409 Conflict', {'error': 'It isn\'t done yet: it\'s %s.' % m['state'], 'state': m['state']})
    until = int(now) + 600
    if not m.get('claimed'):
        m['claimed'] = int(now)
        _save(m)
    return _send(start_response, '200 OK', {'download': '/hyperion/forge/api/download/%s?until=%d&t=%s' % (rid, until, _ticket(rid, until))})


def download(environ, start_response, rid, now):
    from urllib.parse import parse_qs
    q = parse_qs(environ.get('QUERY_STRING', ''))
    try:
        until = int((q.get('until') or ['0'])[0])
    except ValueError:
        until = 0
    m = meta(rid)
    good = m and until > now and hmac.compare_digest(_ticket(rid, until), (q.get('t') or [''])[0])
    path = os.path.join(_dir(rid), 'result.zip') if m else ''
    if not good or not os.path.exists(path):
        return _send(start_response, '403 Forbidden', {'error': 'That download link ran out. Claim it again.'})
    return _file_answer(start_response, path, re.sub(r'\s+', '-', m['title'].lower()) + '-model.zip', 'application/zip')


# ── the worker (your workstation) ──────────────────────────────────────────────────────────────────

def _worker_ok(environ):
    want = config().get('worker_hash')
    got = (environ.get('HTTP_AUTHORIZATION') or '')
    return bool(want) and got.startswith('Bearer ') and hmac.compare_digest(want, _hash(got[7:]))


def worker(environ, start_response, rest, method, now):
    if not _worker_ok(environ):
        return _send(start_response, '401 Unauthorized', {'error': 'Not the Forge worker\'s token.'})
    if rest == ['next'] and method == 'POST':
        line = [r for r in all_requests() if r['state'] == 'approved']
        if not line:
            return _send(start_response, '200 OK', {'none': True})
        m = line[0]
        m.update(state='training', started=int(now))
        _save(m)
        return _send(start_response, '200 OK', {k: m.get(k) for k in ('id', 'title', 'about', 'base', 'kind', 'ext', 'entry', 'data_url', 'hours')})
    if len(rest) != 2 or not meta(rest[1]):
        return _send(start_response, '404 Not Found', {'error': 'No such request.'})
    m = meta(rest[1])
    if rest[0] == 'file' and method == 'GET':
        return _file_answer(start_response, _upload_path(m), 'upload' + m['ext'])
    if rest[0] == 'log' and m['state'] != 'training':
        return _send(start_response, '200 OK', {'ok': False, 'stop': True})   # stopped on the website: the worker ends it
    if m['state'] != 'training':
        return _send(start_response, '409 Conflict', {'error': 'It isn\'t training: it\'s %s.' % m['state']})
    if rest[0] == 'log' and method == 'POST':
        ask = _json(environ, 65536) or {}
        lines = [_text(line, 400) for line in (ask.get('lines') or []) if isinstance(line, str)][:400]
        log = os.path.join(_dir(m['id']), 'log.txt')
        if lines and (not os.path.exists(log) or os.path.getsize(log) < LOG_MAX):
            with open(log, 'a', encoding='utf-8') as f:
                f.write('\n'.join(lines) + '\n')
        if isinstance(ask.get('progress'), (int, float)):
            m['progress'] = max(0, min(100, int(ask['progress'])))
            _save(m)
        return _send(start_response, '200 OK', {'ok': True, 'stop': m['state'] != 'training'})
    if rest[0] == 'result' and method == 'PUT':
        try:
            coming = int(environ.get('CONTENT_LENGTH') or 0)
        except ValueError:
            coming = 0
        if _used_bytes() + coming > _store_max():
            return _send(start_response, '507 Insufficient Storage', {'error': 'The website is out of room for results.'})
        if _read_upload(environ, RESULT_MAX, os.path.join(_dir(m['id']), 'result.zip')) is None:
            return _send(start_response, '413 Payload Too Large', {'error': 'The result has to be %d MB or less.' % (RESULT_MAX >> 20)})
        m.update(state='done', finished=int(now), progress=100)
        _save(m)
        return _send(start_response, '200 OK', {'ok': True})
    if rest[0] == 'fail' and method == 'POST':
        ask = _json(environ) or {}
        m.update(state='failed', finished=int(now), note=_text(ask.get('why'), 500) or 'It stopped with an error.')
        _save(m)
        return _send(start_response, '200 OK', {'ok': True})
    return _send(start_response, '404 Not Found', {'error': 'Not a worker call.'})


# ── you (a browser the Sigil unlocked) ─────────────────────────────────────────────────────────────

def admin(environ, start_response, rest, method, now):
    if not site_hyperion.unlocked(environ):
        return _send(start_response, '403 Forbidden', {'error': 'Unlock the Lab with the Sigil first.'})
    cfg = config()
    if rest == ['list'] and method == 'GET':
        tidy(now)
        reqs = []
        for m in all_requests():
            p = public(m, now)
            p.update({k: m.get(k) for k in ('about', 'nick', 'file_name', 'entry', 'data_url', 'bytes', 'invite_label')})
            reqs.append(p)
        invites = [{'label': v.get('label', ''), 'uses_left': v.get('uses_left', 0), 'made': v.get('made')} for v in cfg.get('invites', {}).values()]
        return _send(start_response, '200 OK', {'requests': reqs[::-1], 'invites': invites, 'worker': bool(cfg.get('worker_hash')),
                                                 'used_mb': round(_used_bytes() / 1048576, 1), 'most_mb': _store_max() >> 20})
    if rest == ['invite'] and method == 'POST':
        ask = _json(environ) or {}
        code = 'forge-' + '-'.join(secrets.token_hex(2) for _ in range(3))
        try:
            uses = max(1, min(20, int(ask.get('uses') or 1)))
        except (TypeError, ValueError):
            uses = 1
        cfg.setdefault('invites', {})[_hash(code)] = {'label': _text(ask.get('label'), 60) or 'someone', 'uses_left': uses, 'made': int(now)}
        _save_config(cfg)
        return _send(start_response, '200 OK', {'code': code, 'uses': uses})
    if rest == ['worker-token'] and method == 'POST':
        token = 'fw_' + secrets.token_urlsafe(32)
        cfg['worker_hash'] = _hash(token)
        cfg.setdefault('ticket_key', secrets.token_hex(32))
        _save_config(cfg)
        return _send(start_response, '200 OK', {'token': token})
    if len(rest) == 2 and meta(rest[1]):
        m = meta(rest[1])
        if rest[0] == 'file' and method == 'GET':
            return _file_answer(start_response, _upload_path(m), re.sub(r'[^A-Za-z0-9._-]', '_', m.get('file_name') or 'upload' + m['ext']))
        if rest[0] == 'decide' and method == 'POST':
            ask = _json(environ) or {}
            if m['state'] not in ('waiting', 'approved', 'failed', 'declined'):
                return _send(start_response, '409 Conflict', {'error': 'It\'s %s: too late to change.' % m['state']})
            m.update(state='approved' if ask.get('approve') else 'declined', note=_text(ask.get('note'), 500), decided=int(now))
            if not ask.get('approve'):
                m['finished'] = int(now)
            _save(m)
            return _send(start_response, '200 OK', {'ok': True, 'state': m['state']})
        if rest[0] == 'stop' and method == 'POST':
            if m['state'] == 'training':
                m.update(state='failed', finished=int(now), note='Stopped by Dhruv.')
                _save(m)
            return _send(start_response, '200 OK', {'ok': True, 'state': m['state']})
        if rest[0] == 'delete' and method == 'POST':
            shutil.rmtree(_dir(m['id']), ignore_errors=True)
            return _send(start_response, '200 OK', {'ok': True})
    return _send(start_response, '404 Not Found', {'error': 'Not an admin call.'})


# ── the way in ─────────────────────────────────────────────────────────────────────────────────────

def route(environ, start_response, path, method):
    """/hyperion/forge/api/…  (the pages themselves are served by site_app)."""
    now = time.time()
    rest = [p for p in path[len('/hyperion/forge/api/'):].split('/') if p]
    if not rest:
        return _send(start_response, '404 Not Found', {'error': 'Not here.'})
    if rest == ['request'] and method == 'POST':
        return new_request(environ, start_response, now)
    if rest[0] == 'upload' and len(rest) == 2 and method == 'PUT':
        return take_upload(environ, start_response, rest[1], now)
    if rest[0] == 'status' and len(rest) == 2 and method == 'GET':
        m = meta(rest[1])
        if not m or m['state'] == 'uploading':
            return _send(start_response, '404 Not Found', {'error': 'There\'s no request with that id.'})
        return _send(start_response, '200 OK', public(m, now))
    if rest[0] == 'claim' and len(rest) == 2 and method == 'POST':
        return claim(environ, start_response, rest[1], now)
    if rest[0] == 'download' and len(rest) == 2 and method == 'GET':
        return download(environ, start_response, rest[1], now)
    if rest[0] == 'worker':
        return worker(environ, start_response, rest[1:], method, now)
    if rest[0] == 'admin':
        return admin(environ, start_response, rest[1:], method, now)
    return _send(start_response, '404 Not Found', {'error': 'Not a Forge call.'})
