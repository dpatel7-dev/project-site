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

Or, instead of code, they start from one of Hyperion's models and upload only their data: a table for
Kepler, their settings for Hermes, their stops for Orion, their /good and /bad marks for Phaethon. The
worker runs that model's own job on it (in the same locked box). Only the models the workstation has trained
files for can be picked: the worker says which every time it asks for work.

The website never runs anyone's code: it only keeps the files and the queue.

Where things are kept: ~/site-data/forge/ (outside this folder):
  forge.json                the worker token's hash, and the invites (their hashes)
  wrong-codes               wrong invite and claim codes, per address, for the last hour
  requests/<id>/meta.json   one request: what they asked for, its state, the claim code's hash
  requests/<id>/upload.*    their notebook, script or zip
  requests/<id>/log.txt     what the training printed
  requests/<id>/result.zip  what it made (gone 14 days after it's done)

States: (verifying →) uploading → waiting (for you) → approved → training → done or failed; or declined.

Email (once you've set it up with `python3 site_forge.py mail`, in a PythonAnywhere Bash console):
  - a request needs an email address, and a 6-digit code sent to it before the file can go up
    (the claim code is only shown after that, and is never put in an email);
  - the person gets an email when their request arrives, is approved or declined, starts training,
    is done, or stops; and you get one when a request is waiting for you;
  - the address is kept with the request only, and goes when the request does (or when they press
    "stop emails"). Without email set up, the Forge works as before, with no address asked for.
  mail.json                 the Gmail account the Forge sends from (its app password), and yours
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import smtplib
import ssl
import sys
import time
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid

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
KINDS = {'.ipynb': 'notebook', '.py': 'script', '.zip': 'zip', '.csv': 'table', '.json': 'settings', '.jsonl': 'marks'}
BASES = {'own': 'their own code', 'kepler': 'Kepler', 'trader': 'Kepler the trader', 'hermes': 'Hermes', 'orion': 'Orion',
         'phaethon': 'Phaethon'}
# Starting from one of Hyperion's models: no code, just your data, and the model's own job runs on it.
MODEL_JOBS = {
    'kepler': {'exts': ('.csv',), 'what': 'Kepler learns your table', 'upload': 'a .csv table'},
    'trader': {'exts': ('.csv',), 'what': 'Kepler learns your market, as a trading bot', 'upload': 'a .csv of daily prices'},
    'hermes': {'exts': ('.json',), 'what': 'Hermes learns worlds like yours', 'upload': 'a .json of your settings'},
    'orion': {'exts': ('.csv',), 'what': 'Orion learns your town, and plans your deliveries', 'upload': 'a .csv of your stops'},
    'phaethon': {'exts': ('.jsonl',), 'what': 'Phaethon\'s verifier learns your marks', 'upload': 'your feedback.jsonl'},
}
HERMES_SKILLS = {'home': 'a home\'s heating', 'battery': 'a home battery', 'sorting': 'a sorting line'}
PRICE_DAYS = (450, 20000)                # days of prices the trader takes: 200 to warm up, then learn, choose and test
DATE_COLS = ('date', 'day', 'time', 'timestamp', 'datetime')                 # the names Kepler's market.read knows
CLOSE_COLS = ('adj close', 'adj_close', 'adjclose', 'adjusted close', 'close', 'price', 'last', 'c')
WORKER_FRESH = 14 * 86400                # what the worker said it has counts for this long
CLOCK = re.compile(r'([01]?\d|2[0-3]):([0-5]\d)')
DATA_HOSTS = ('huggingface.co', 'github.com', 'raw.githubusercontent.com', 'kaggle.com', 'www.kaggle.com', 'zenodo.org',
              'drive.google.com', 'storage.googleapis.com')
ID = re.compile(r'[A-Za-z0-9_-]{16}')
VERIFY_MINUTES = 15                      # how long a 6-digit email code works
VERIFY_TRIES = 5                         # wrong codes before the request is dropped
RESENDS = 3                              # new codes per request
RESEND_WAIT = 60                         # seconds between them
MAILS_PER_ADDRESS = 6                    # codes sent to one email address per hour
EMAIL = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+")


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


def ready(cfg=None, now=None):
    """What people can start from: their own code always, and each model the workstation has trained files for
    (the worker says so every time it asks for work). Returns {'bases': [...], 'hermes': [skills], 'short': bool}
    (short: the trader can start from the base that bets on falls too)."""
    cfg = cfg if cfg is not None else config()
    has = cfg.get('worker_has') or []
    if (now or time.time()) - cfg.get('worker_seen', 0) > WORKER_FRESH:
        has = []
    skills = [k for k in HERMES_SKILLS if 'hermes:' + k in has]
    bases = ['own'] + [b for b in MODEL_JOBS if b in has or (b == 'hermes' and skills)]
    return {'bases': bases, 'hermes': skills, 'short': 'trader' in bases and 'trader:short' in has}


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


def _refund(m):
    """Give the invite its go back (the request never got as far as a file)."""
    cfg = config()
    for code, invite in cfg.get('invites', {}).items():
        if code.startswith(m.get('invite') or '-'):
            invite['uses_left'] = invite.get('uses_left', 0) + 1
            _save_config(cfg)
            break


def _drop(m):
    shutil.rmtree(_dir(m['id']), ignore_errors=True)
    _refund(m)


def tidy(now=None):
    """Drop requests that never got their email code or their file, and results past their days."""
    now = now or time.time()
    for m in all_requests():
        old_upload = m['state'] in ('verifying', 'uploading') and now - m['made'] > UPLOAD_HOURS * 3600
        old_result = m['state'] in ('done', 'failed', 'declined') and now - (m.get('finished') or m['made']) > KEEP_DAYS * 86400
        if old_upload:
            _drop(m)
        elif old_result:
            shutil.rmtree(_dir(m['id']), ignore_errors=True)


# ── email ──────────────────────────────────────────────────────────────────────────────────────────

def mail_config():
    return _read(os.path.join(_home(), 'mail.json'), {})


def mail_on():
    c = mail_config()
    return bool(c.get('user') and c.get('password'))


def _save_mail(cfg):
    _write(os.path.join(_home(), 'mail.json'), cfg)
    os.chmod(os.path.join(_home(), 'mail.json'), 0o600)


def _mask(addr):
    """d•••@gmail.com: enough for someone to see which address it is, not enough to read it off a screen."""
    name, _, host = (addr or '').partition('@')
    return (name[:1] + '•••@' + host) if host else ''


def _smtp_send(cfg, msg):
    """Hand one email to Gmail (the only mail server a free PythonAnywhere account can reach). The tests swap this out."""
    with smtplib.SMTP(cfg.get('host') or 'smtp.gmail.com', int(cfg.get('port') or 587), timeout=20) as box:
        box.starttls(context=ssl.create_default_context())
        box.login(cfg['user'], cfg['password'])
        box.send_message(msg)


def _mail_log(line):
    path = os.path.join(_home(), 'mail-errors')
    try:
        with open(path, encoding='utf-8') as f:
            old = f.read().splitlines()[-19:]
    except OSError:
        old = []
    os.makedirs(_home(), mode=0o700, exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(old + [time.strftime('%Y-%m-%d %H:%M ') + line[:300]]) + '\n')


def send_mail(to, subject, text, sender=None):
    """Send one plain email. True if Gmail took it; never raises (a request never fails because of an email).
    sender: the name it's from (Helios's codes say Helios); the Forge's own name otherwise."""
    cfg = mail_config()
    if not mail_on() or not to or not EMAIL.fullmatch(to):
        return False
    msg = EmailMessage()
    msg['From'] = formataddr((sender or cfg.get('name') or 'Hyperion Forge', cfg['user']))
    msg['To'] = to
    msg['Subject'] = re.sub(r'\s+', ' ', subject).strip()[:150]
    msg['Date'] = formatdate(localtime=False)
    msg['Message-ID'] = make_msgid(domain='forge.djp7')
    msg.set_content(text)
    try:
        _smtp_send(cfg, msg)
        return True
    except Exception as e:   # noqa: BLE001 (a full inbox, a wrong password, no internet: none of them stop the Forge)
        _mail_log('%s to %s: %s' % (type(e).__name__, _mask(to), e))
        return False


def _site(m=None):
    return (mail_config().get('site') or (m or {}).get('site') or 'https://djp7.pythonanywhere.com').rstrip('/')


def _quiet_ticket(rid):
    cfg = config()
    if not cfg.get('ticket_key'):
        cfg['ticket_key'] = secrets.token_hex(32)
        _save_config(cfg)
    return hmac.new(cfg['ticket_key'].encode('utf-8'), ('quiet|' + rid).encode('utf-8'), hashlib.sha256).hexdigest()[:32]


UPDATES = {
    # state: (subject, what happened)
    'waiting': ('Got it: {title}', 'Your request "{title}" is in the Forge. Dhruv reads every request before anything runs, so the next email is when he has.'),
    'approved': ('Approved: {title}', 'Dhruv read "{title}" and approved it. It trains when the workstation gets to it (you\'re number {place} in line).'),
    'declined': ('Not this time: {title}', 'Dhruv read "{title}" and isn\'t going to run it.'),
    'training': ('Training now: {title}', '"{title}" has started training on Hyperion\'s workstation (for {hours} h at most). The status page shows its log as it goes.'),
    'done': ('Ready to claim: {title}', '"{title}" is done. Claim it on the Forge with your request id and the claim code you were shown when you sent it (it isn\'t in any email). It\'s kept for {days} days.'),
    'failed': ('Stopped: {title}', '"{title}" stopped before it finished.'),
}


def _tell(m, state):
    """An update to the person who sent the request, if they gave an address (never with a code in it)."""
    if not m.get('email') or state not in UPDATES:
        return False
    try:
        title = re.sub(r'\s+', ' ', m.get('title') or 'your model')
        place = (public(m).get('place') or 1) if state == 'approved' else ''
        subject, line = UPDATES[state]
        words = line.format(title=title, place=place, hours=m.get('hours', 2), days=KEEP_DAYS)
        if m.get('note') and state in ('approved', 'declined', 'failed'):
            words += '\n\n' + ('Dhruv\'s note: ' if state != 'failed' else 'What happened: ') + m['note']
        site = _site(m)
        body = ('Hi%s,\n\n%s\n\nIts page: %s/hyperion/forge?id=%s\n\n'
                '-- \nHyperion Forge, %s\nYou\'re getting this because you sent a request to the Forge with this address. '
                'No more emails about it: %s/hyperion/forge?id=%s&quiet=%s\n') % (
                    (' ' + m['nick']) if m.get('nick') else '', words, site, m['id'], site, site, m['id'], _quiet_ticket(m['id']))
        return send_mail(m['email'], subject.format(title=title), body)
    except Exception as e:   # noqa: BLE001
        _mail_log('update %s: %s' % (state, e))
        return False


def _tell_owner(m):
    owner = mail_config().get('owner')
    if not owner:
        return False
    return send_mail(owner, 'Waiting for you: %s' % re.sub(r'\s+', ' ', m.get('title') or '?'),
                     'A Forge request is waiting for you to read it: "%s" from %s (invite: %s).\n\n%s\n\nRead the code and approve or decline it: %s/hyperion/forge/admin\n'
                     % (m.get('title'), m.get('nick') or 'no nickname', m.get('invite_label') or '?', (m.get('about') or '')[:600], _site(m)))


def _send_code(m, code):
    return send_mail(m['email'], 'Your Forge code: %s' % code,
                     'Your code for the Hyperion Forge is:\n\n    %s\n\nType it on the Forge page to send "%s". It works for %d minutes.\n\n'
                     'If you didn\'t ask for this, ignore this email: nothing happens without the code.\n'
                     % (code, re.sub(r'\s+', ' ', m.get('title') or ''), VERIFY_MINUTES))


def _new_code(m, now):
    code = '%06d' % secrets.randbelow(10 ** 6)
    m.update(verify_hash=_hash(m['id'] + '|' + code), verify_until=int(now + VERIFY_MINUTES * 60), sent_at=int(now))
    return code


def _mail_key(addr):
    return _hash('mail|' + addr.lower())[:24]   # counted per address, without keeping the address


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
    out = {k: m.get(k) for k in ('id', 'title', 'state', 'made', 'started', 'finished', 'base', 'kind', 'hours', 'note', 'progress', 'options')}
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


# ── starting from one of Hyperion's models ─────────────────────────────────────────────────────────

def model_options(base, given, have):
    """The choices a model's job takes, checked. Returns (options, [problems])."""
    given = given if isinstance(given, dict) else {}
    out, problems = {}, []
    if base == 'hermes':
        skill = given.get('skill')
        if skill not in HERMES_SKILLS:
            problems.append('Choose what Hermes should learn: %s.' % ', '.join(HERMES_SKILLS.values()))
        elif skill not in have.get('hermes', []):
            problems.append('Hermes can\'t learn %s yet.' % HERMES_SKILLS[skill])
        out['skill'] = skill
    if base == 'trader':
        out['short'] = given.get('short') is True
        if out['short'] and not have.get('short'):
            problems.append('Kepler can\'t bet on falls yet: untick shorting.')
    if base == 'orion':
        try:
            out['vans'] = int(given['vans']) if given.get('vans') not in (None, '') else 2
            out['van_holds'] = int(given['van_holds']) if given.get('van_holds') not in (None, '') else 0
        except (TypeError, ValueError):
            out['vans'], out['van_holds'] = 0, -1
        if not 1 <= out['vans'] <= 20:
            problems.append('Say how many vans: 1 to 20.')
        if not 0 <= out['van_holds'] <= 10000:
            problems.append('Say how many boxes a van holds (0 for no limit).')
        for k, d in (('start', '9:00'), ('end', '17:00')):
            v = _text(given.get(k), 5) or d
            if not CLOCK.fullmatch(v):
                problems.append('Times are like 9:00 or 17:30.')
            out[k] = v
        if not problems and _minutes(out['end']) <= _minutes(out['start']):
            problems.append('The vans have to be back after they leave.')
    return out, problems


def _minutes(clock):
    h, m = CLOCK.fullmatch(clock).groups()
    return int(h) * 60 + int(m)


def _check_prices(text):
    """Daily prices for Kepler's trader: a date column, a close (or price) column, and enough days."""
    import csv
    rows = [r for r in csv.reader(text.splitlines()) if any(c.strip() for c in r)]
    head = [c.strip().lower() for c in rows[0]] if rows else []
    di = next((head.index(n) for n in DATE_COLS if n in head), None)
    ci = next((head.index(n) for n in CLOSE_COLS if n in head), None)
    if di is None or ci is None:
        return 'The prices need a date column and a close (or price) column, with their names in the first row.'
    days = set()
    for r in rows[1:]:
        try:
            if len(r) > max(di, ci) and r[di].strip() and float(r[ci].replace(',', '').replace('$', '')) > 0:
                days.add(r[di].strip())
        except ValueError:
            pass
    if len(days) < PRICE_DAYS[0]:
        return ('That\'s %d days of prices: Kepler needs at least %d (about two years of trading days; five or more is better). '
                'It uses the first 200 to warm up, then learns, chooses and tests on the rest.' % (len(days), PRICE_DAYS[0]))
    if len(days) > PRICE_DAYS[1]:
        return 'That\'s more than %d days: send the last %d.' % (PRICE_DAYS[1], PRICE_DAYS[1])
    return None


def check_data(m, path):
    """Is the uploaded file what this model's job needs? None if it is, else what's wrong (in words)."""
    import csv
    try:
        with open(path, encoding='utf-8-sig') as f:
            text = f.read()
    except (OSError, UnicodeDecodeError):
        return 'That file isn\'t text (UTF-8).'
    if m['base'] == 'trader':
        return _check_prices(text)
    if m['base'] in ('kepler', 'orion'):
        rows = [r for r in csv.reader(text.splitlines()) if any(c.strip() for c in r)]
        if len(rows) < 3 or len(rows[0]) < 2:
            return 'That doesn\'t look like a table: it needs a row of column names and at least two rows under it.'
        head = [c.strip().lower() for c in rows[0]]
        if m['base'] == 'orion':
            if not {'name', 'lat', 'lon'} <= set(head):
                return 'The stops need columns called name, lat and lon (and boxes, from, to, minutes if you have them).'
            try:
                for r in rows[1:]:
                    lat, lon = float(r[head.index('lat')]), float(r[head.index('lon')])
                    assert -90 <= lat <= 90 and -180 <= lon <= 180
            except (ValueError, IndexError, AssertionError):
                return 'Every stop needs a latitude and longitude (numbers, like 40.25 and -74.63).'
            if len(rows) - 1 > 200:
                return 'That\'s more than 200 stops: split them into smaller days.'
    elif m['base'] == 'hermes':
        try:
            like = json.loads(text)
            assert isinstance(like, dict) and like
            for k, v in like.items():
                assert re.fullmatch(r'[a-z_]{1,40}', k)
                assert isinstance(v, (int, float, bool)) or (isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) for x in v))
        except (ValueError, AssertionError):
            return 'The settings need to be like Hermes\'s examples: {"tau": [12, 15], "peak": 0.36}: names, and a number or [low, high] each.'
    elif m['base'] == 'phaethon':
        lines = [ln for ln in text.splitlines() if ln.strip()]
        try:
            marks = [json.loads(ln) for ln in lines]
            assert all(isinstance(r, dict) and isinstance(r.get('messages'), list) and isinstance(r.get('good'), bool) for r in marks)
        except (ValueError, AssertionError):
            return 'That isn\'t Phaethon\'s feedback.jsonl (the file /good and /bad write, in runs/phaethon/).'
        good = sum(r['good'] for r in marks)
        if good < 10 or len(marks) - good < 10:
            return 'It needs at least 10 good and 10 bad marks (it has %d and %d).' % (good, len(marks) - good)
    return None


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
    have = ready(cfg, now)
    options = {}
    if base not in have['bases']:
        problems.append('%s isn\'t ready to start from yet.' % BASES[base])
    elif base == 'own':
        if ext not in ('.ipynb', '.py', '.zip'):
            problems.append('Upload a .ipynb notebook, a .py script, or a .zip.')
        if ext == '.zip' and not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_./-]{0,199}\.(py|ipynb)', entry or '') or '..' in entry:
            problems.append('For a .zip, say which file to run (like train.py or notebooks/train.ipynb).')
    else:
        job = MODEL_JOBS[base]
        if ext not in job['exts']:
            problems.append('For %s, upload %s.' % (BASES[base], job['upload']))
        options, wrong = model_options(base, ask.get('options'), have)
        problems += wrong
        data = ''                                # a model's job uses only the file you upload
    if data:
        host = re.match(r'https://([^/:?#]+)', data)
        if not host or host.group(1).lower() not in DATA_HOSTS:
            problems.append('The data link has to start with https:// and be on %s.' % ', '.join(DATA_HOSTS[:5]))
    if not ask.get('agree'):
        problems.append('Tick that you read the rules.')
    email = _text(ask.get('email'), 254)
    use_mail = mail_on()
    if use_mail and not EMAIL.fullmatch(email):
        problems.append('Type your email address: the Forge sends a code to it, then tells you how your model is doing.')
    if problems:
        return _send(start_response, '400 Bad Request', {'error': ' '.join(problems)})
    tidy(now)
    if use_mail and _count('mail', _mail_key(email), now) >= MAILS_PER_ADDRESS:
        return _send(start_response, '429 Too Many Requests', {'error': 'That address has had a lot of codes this hour. Try again later.'})
    if sum(1 for r in all_requests() if r['state'] in ('verifying', 'uploading', 'waiting')) >= WAITING_MAX:
        return _send(start_response, '503 Service Unavailable', {'error': 'The queue is full right now. Try again in a few days.'})
    if _used_bytes() > _store_max():
        return _send(start_response, '503 Service Unavailable', {'error': 'The Forge is out of room right now. Try again in a few days.'})
    rid, upload, claim = secrets.token_urlsafe(12)[:16], secrets.token_urlsafe(18), '-'.join(secrets.token_hex(3) for _ in range(4))
    while not ID.fullmatch(rid) or os.path.exists(_dir(rid)):
        rid = secrets.token_urlsafe(12)[:16]
    m = {'id': rid, 'title': title, 'about': about, 'nick': _text(ask.get('nick'), 40), 'base': base, 'kind': KINDS[ext], 'ext': ext,
         'file_name': name, 'entry': entry if ext == '.zip' else ('upload' + ext), 'data_url': data, 'hours': hours, 'options': options,
         'state': 'uploading', 'made': int(now), 'invite': code[:12], 'invite_label': invite.get('label', ''),
         'site': '%s://%s' % (environ.get('wsgi.url_scheme', 'https'), environ.get('HTTP_HOST', 'djp7.pythonanywhere.com'))}
    if use_mail:
        # first the email: a 6-digit code to it, and nothing else until it's typed back
        m.update(state='verifying', email=email, verify_tries=0, resends=0)
        code_sent = _new_code(m, now)
        if not _send_code(m, code_sent):
            return _send(start_response, '502 Bad Gateway', {'error': 'The Forge couldn\'t send an email to that address. Check it, or try again later.'})
        _count('mail', _mail_key(email), now, add=True)
    else:
        m.update(upload_hash=_hash(upload), claim_hash=_hash(claim))
    invite['uses_left'] = invite.get('uses_left', 1) - 1
    _save_config(cfg)
    _save(m)
    _count('submit', ip, now, add=True)
    if use_mail:
        return _send(start_response, '200 OK', {'id': rid, 'verify': True, 'sent_to': _mask(email), 'minutes': VERIFY_MINUTES})
    return _send(start_response, '200 OK', {'id': rid, 'upload': upload, 'claim': claim, 'most_bytes': UPLOAD_MAX})


def verify(environ, start_response, rid, now):
    """The 6-digit code from the email: right, and they get their upload token and their claim code."""
    ip = _ip(environ)
    if _count('bad', ip, now) >= BAD_CODES:
        return _send(start_response, '429 Too Many Requests', {'error': 'Too many wrong codes. Try again in an hour.'})
    m, ask = meta(rid), _json(environ) or {}
    if not m or m['state'] != 'verifying':
        return _send(start_response, '404 Not Found', {'error': 'There\'s no request waiting for a code there. Start again.', 'gone': True})
    if now > m.get('verify_until', 0):
        return _send(start_response, '410 Gone', {'error': 'That code ran out. Send yourself a new one.', 'expired': True})
    got = re.sub(r'\D', '', _text(ask.get('code'), 20))
    if not hmac.compare_digest(m['verify_hash'], _hash(rid + '|' + got)):
        _count('bad', ip, now, add=True)
        m['verify_tries'] = m.get('verify_tries', 0) + 1
        if m['verify_tries'] >= VERIFY_TRIES:
            _drop(m)
            return _send(start_response, '403 Forbidden', {'error': 'That was the last try: the request is gone. Start again.', 'gone': True})
        _save(m)
        return _send(start_response, '403 Forbidden', {'error': 'That code doesn\'t match.', 'left': VERIFY_TRIES - m['verify_tries']})
    upload, claim_code = secrets.token_urlsafe(18), '-'.join(secrets.token_hex(3) for _ in range(4))
    for k in ('verify_hash', 'verify_until', 'verify_tries', 'resends', 'sent_at'):
        m.pop(k, None)
    m.update(state='uploading', verified=int(now), upload_hash=_hash(upload), claim_hash=_hash(claim_code))
    _save(m)
    return _send(start_response, '200 OK', {'id': rid, 'upload': upload, 'claim': claim_code, 'most_bytes': UPLOAD_MAX})


def resend(environ, start_response, rid, now):
    m = meta(rid)
    if not m or m['state'] != 'verifying':
        return _send(start_response, '404 Not Found', {'error': 'There\'s no request waiting for a code there. Start again.', 'gone': True})
    if m.get('resends', 0) >= RESENDS:
        return _send(start_response, '429 Too Many Requests', {'error': 'That\'s all the codes for one request. Check your spam folder, or start again later.'})
    wait = int(m.get('sent_at', 0) + RESEND_WAIT - now)
    if wait > 0:
        return _send(start_response, '429 Too Many Requests', {'error': 'Wait %d seconds, then ask again (and check your spam folder).' % wait, 'wait': wait})
    if _count('mail', _mail_key(m['email']), now) >= MAILS_PER_ADDRESS:
        return _send(start_response, '429 Too Many Requests', {'error': 'That address has had a lot of codes this hour. Try again later.'})
    code_sent = _new_code(m, now)
    if not _send_code(m, code_sent):
        return _send(start_response, '502 Bad Gateway', {'error': 'The Forge couldn\'t send the email. Try again in a bit.'})
    _count('mail', _mail_key(m['email']), now, add=True)
    m['resends'] = m.get('resends', 0) + 1
    m['verify_tries'] = 0
    _save(m)
    return _send(start_response, '200 OK', {'ok': True, 'sent_to': _mask(m['email']), 'minutes': VERIFY_MINUTES})


def quiet(environ, start_response, rid, now):
    """"No more emails about it": the address is forgotten, the request carries on."""
    m, ask = meta(rid), _json(environ) or {}
    if not m or not hmac.compare_digest(_quiet_ticket(rid), _text(ask.get('t'), 64)):
        return _send(start_response, '403 Forbidden', {'error': 'That link isn\'t right (or the request is gone).'})
    m.pop('email', None)
    _save(m)
    return _send(start_response, '200 OK', {'ok': True})


def take_upload(environ, start_response, rid, now):
    m = meta(rid)
    if not m or m['state'] != 'uploading' or not hmac.compare_digest(m['upload_hash'], _hash(environ.get('HTTP_X_UPLOAD_TOKEN', ''))):
        return _send(start_response, '404 Not Found', {'error': 'No request waiting for a file there.'})
    size = _read_upload(environ, UPLOAD_MAX, _upload_path(m))
    if size is None:
        return _send(start_response, '413 Payload Too Large', {'error': 'The file has to be 25 MB or less (put big data on Hugging Face and link it).'})
    if m.get('base', 'own') != 'own':
        wrong = check_data(m, _upload_path(m))
        if wrong:
            os.remove(_upload_path(m))
            return _send(start_response, '400 Bad Request', {'error': wrong})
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
    _tell(m, 'waiting')
    _tell_owner(m)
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
        ask = _json(environ) or {}
        if isinstance(ask.get('has'), list):     # which models the workstation has trained files for
            has = sorted({_text(h, 40) for h in ask['has'] if isinstance(h, str)})[:20]
            cfg = config()
            if cfg.get('worker_has') != has or now - cfg.get('worker_seen', 0) > 3600:
                cfg.update(worker_has=has, worker_seen=int(now))
                _save_config(cfg)
        line = [r for r in all_requests() if r['state'] == 'approved']
        if not line:
            return _send(start_response, '200 OK', {'none': True})
        m = line[0]
        m.update(state='training', started=int(now))
        _save(m)
        _tell(m, 'training')
        return _send(start_response, '200 OK', {k: m.get(k) for k in ('id', 'title', 'about', 'base', 'kind', 'ext', 'entry', 'data_url', 'hours', 'options')})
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
        _tell(m, 'done')
        return _send(start_response, '200 OK', {'ok': True})
    if rest[0] == 'fail' and method == 'POST':
        ask = _json(environ) or {}
        m.update(state='failed', finished=int(now), note=_text(ask.get('why'), 500) or 'It stopped with an error.')
        _save(m)
        _tell(m, 'failed')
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
            p['email'] = _mask(m.get('email'))
            reqs.append(p)
        invites = [{'label': v.get('label', ''), 'uses_left': v.get('uses_left', 0), 'made': v.get('made')} for v in cfg.get('invites', {}).values()]
        mc = mail_config()
        return _send(start_response, '200 OK', {'requests': reqs[::-1], 'invites': invites, 'worker': bool(cfg.get('worker_hash')), 'ready': ready(cfg, now),
                                                 'used_mb': round(_used_bytes() / 1048576, 1), 'most_mb': _store_max() >> 20,
                                                 'mail': {'on': mail_on(), 'from': _mask(mc.get('user')), 'owner': _mask(mc.get('owner'))}})
    if rest == ['mail-test'] and method == 'POST':
        mc = mail_config()
        if not mail_on() or not mc.get('owner'):
            return _send(start_response, '409 Conflict', {'error': 'Set email up first: python3 site_forge.py mail (in a Bash console).'})
        ok = send_mail(mc['owner'], 'The Forge can send email', 'This is a test from your Forge\'s desk. It works.\n')
        return _send(start_response, '200 OK' if ok else '502 Bad Gateway', {'ok': ok, 'to': _mask(mc['owner']),
                                                                             'error': None if ok else 'Gmail didn\'t take it. Look in ~/site-data/forge/mail-errors.'})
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
            _tell(m, m['state'])
            return _send(start_response, '200 OK', {'ok': True, 'state': m['state']})
        if rest[0] == 'stop' and method == 'POST':
            if m['state'] == 'training':
                m.update(state='failed', finished=int(now), note='Stopped by Dhruv.')
                _save(m)
                _tell(m, 'failed')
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
    if rest == ['info'] and method == 'GET':   # what the page needs to know first: whether to ask for an email
        return _send(start_response, '200 OK', {'mail': mail_on(), 'code_minutes': VERIFY_MINUTES, 'ready': ready()})
    if rest[0] == 'verify' and len(rest) == 2 and method == 'POST':
        return verify(environ, start_response, rest[1], now)
    if rest[0] == 'resend' and len(rest) == 2 and method == 'POST':
        return resend(environ, start_response, rest[1], now)
    if rest[0] == 'quiet' and len(rest) == 2 and method == 'POST':
        return quiet(environ, start_response, rest[1], now)
    if rest[0] == 'upload' and len(rest) == 2 and method == 'PUT':
        return take_upload(environ, start_response, rest[1], now)
    if rest[0] == 'status' and len(rest) == 2 and method == 'GET':
        m = meta(rest[1])
        if not m or m['state'] in ('verifying', 'uploading'):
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


# ── setting up email, in a PythonAnywhere Bash console ─────────────────────────────────────────────

def _console(argv):
    """python3 site_forge.py mail          set up (or change) the Gmail account the Forge sends from
       python3 site_forge.py mail test     send a test email to you
       python3 site_forge.py mail off      stop sending email (the Forge goes back to no email)"""
    import getpass
    if argv[:1] != ['mail']:
        print(_console.__doc__)
        return 1
    cfg = mail_config()
    if argv[1:] == ['off']:
        try:
            os.remove(os.path.join(_home(), 'mail.json'))
        except OSError:
            pass
        print('Email is off. Requests no longer ask for an address.')
        return 0
    if argv[1:] == ['test']:
        if not mail_on() or not cfg.get('owner'):
            print('Email isn\'t set up yet: python3 site_forge.py mail')
            return 1
        ok = send_mail(cfg['owner'], 'The Forge can send email', 'This is a test from python3 site_forge.py mail test. It works.\n')
        print(('Sent to %s. Check your inbox (and spam).' % cfg['owner']) if ok else 'It didn\'t send. What Gmail said is in ~/site-data/forge/mail-errors')
        return 0 if ok else 1
    print('The Forge sends email from a Gmail account, with an app password (not its real password).')
    print('Steps: https://myaccount.google.com/apppasswords (2-Step Verification has to be on first).\n')
    user = input('The Gmail address it sends from%s: ' % (' [%s]' % cfg['user'] if cfg.get('user') else '')).strip() or cfg.get('user', '')
    if not EMAIL.fullmatch(user or ''):
        print('That isn\'t an email address.')
        return 1
    pw = getpass.getpass('Its app password (16 letters; nothing shows as you type): ').replace(' ', '').strip()
    if not pw and cfg.get('password') and user == cfg.get('user'):
        pw = cfg['password']
    owner = input('Your own address, for "a request is waiting" emails%s: ' % (' [%s]' % cfg['owner'] if cfg.get('owner') else '')).strip() or cfg.get('owner', '')
    site = input('Your website%s: ' % (' [%s]' % (cfg.get('site') or 'https://djp7.pythonanywhere.com'))).strip() or cfg.get('site') or 'https://djp7.pythonanywhere.com'
    new = {'user': user, 'password': pw, 'owner': owner if EMAIL.fullmatch(owner or '') else '', 'site': site.rstrip('/'), 'name': cfg.get('name') or 'Hyperion Forge'}
    old_cfg = dict(cfg)
    _save_mail(new)
    to = new['owner'] or user
    print('Sending a test email to %s ...' % to)
    if send_mail(to, 'The Forge can send email', 'This is a test from python3 site_forge.py mail. It works: the Forge now asks for an email address, sends a code to it, and sends updates.\n'):
        print('It worked. Check that inbox (and its spam folder). People now type a code from their email before they can send.')
        return 0
    if old_cfg:
        _save_mail(old_cfg)
    else:
        os.remove(os.path.join(_home(), 'mail.json'))
    print('Gmail said no, so nothing was changed. Is it the app password (not the real one)? What Gmail said:')
    try:
        print(open(os.path.join(_home(), 'mail-errors'), encoding='utf-8').read().splitlines()[-1])
    except (OSError, IndexError):
        pass
    return 1


if __name__ == '__main__':
    sys.exit(_console(sys.argv[1:]))
