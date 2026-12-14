"""Aegis: the hidden admin sign-in (password + passkey), members' keys, claim links and the gateway to RunPod.

    python3 -m unittest discover tests

The passkey here is pretend but real underneath: a P-256 key that signs genuine WebAuthn data, so the website's
checks run exactly as they do with Touch ID or a security key. RunPod is pretend too (nothing leaves this computer).
"""
import base64
import contextlib
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_site import call  # noqa: E402  (sets up the site's folders for testing, then imports it)

import site_aegis  # noqa: E402

from cryptography.hazmat.primitives import hashes  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402

ORIGIN = 'https://djp7.pythonanywhere.com'
RP = 'djp7.pythonanywhere.com'
UA = 'Mozilla/5.0 (pretend browser)'


def b64u(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode()


def cbor(v):
    def head(major, n):
        if n < 24:
            return bytes([major << 5 | n])
        for info, size in ((24, 1), (25, 2), (26, 4), (27, 8)):
            if n < 1 << (8 * size):
                return bytes([major << 5 | info]) + n.to_bytes(size, 'big')
    if isinstance(v, bool):
        return bytes([0xf5 if v else 0xf4])
    if isinstance(v, int):
        return head(0, v) if v >= 0 else head(1, -1 - v)
    if isinstance(v, bytes):
        return head(2, len(v)) + v
    if isinstance(v, str):
        return head(3, len(v.encode())) + v.encode()
    if isinstance(v, list):
        return head(4, len(v)) + b''.join(cbor(x) for x in v)
    return head(5, len(v)) + b''.join(cbor(k) + cbor(x) for k, x in v.items())


class Passkey:
    """Like a phone or a security key: makes a key pair for one website and signs its challenges."""

    def __init__(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.id = os.urandom(16)
        self.count = 0

    def _cd(self, kind, challenge, origin):
        return json.dumps({'type': kind, 'challenge': challenge, 'origin': origin, 'crossOrigin': False}).encode()

    def create(self, options, origin=ORIGIN, flags=0x45, rp_id=RP):
        n = self.key.public_key().public_numbers()
        cose = {1: 2, 3: -7, -1: 1, -2: n.x.to_bytes(32, 'big'), -3: n.y.to_bytes(32, 'big')}
        ad = (hashlib.sha256(rp_id.encode()).digest() + bytes([flags]) + self.count.to_bytes(4, 'big') + bytes(16)
              + len(self.id).to_bytes(2, 'big') + self.id + cbor(cose))
        att = cbor({'fmt': 'none', 'attStmt': {}, 'authData': ad})
        return {'id': b64u(self.id), 'type': 'public-key',
                'response': {'clientDataJSON': b64u(self._cd('webauthn.create', options['challenge'], origin)), 'attestationObject': b64u(att)}}

    def get(self, options, origin=ORIGIN, flags=0x05, count=None, rp_id=RP):
        self.count = self.count + 1 if count is None else count
        ad = hashlib.sha256(rp_id.encode()).digest() + bytes([flags]) + self.count.to_bytes(4, 'big')
        cd = self._cd('webauthn.get', options['challenge'], origin)
        sig = self.key.sign(ad + hashlib.sha256(cd).digest(), ec.ECDSA(hashes.SHA256()))
        return {'id': b64u(self.id), 'type': 'public-key',
                'response': {'clientDataJSON': b64u(cd), 'authenticatorData': b64u(ad), 'signature': b64u(sig), 'userHandle': None}}


class PretendRunPod:
    """Answers like RunPod's API, and remembers what it was asked."""

    def __init__(self):
        self.calls, self.warm, self.starting, self.jobs = [], 0, 0, 0
        self.k3 = []                        # what Kimi K3's jobs say, in turn: 'IN_QUEUE', 'COMPLETED', 'FAILED', 'unreachable'
        self.k3_jobs = 0
        self.wake_status = {'status': 'IN_PROGRESS'}   # what a wake job says when it's looked at
        self.wakes = 0
        self.vllm = []                      # what vLLM jobs say, in turn (then COMPLETED)
        self.vllm_jobs = 0

    def __call__(self, cfg, method, url, body=None, timeout=60):
        assert cfg['runpod_key'] == 'rp_secret_key'
        self.calls.append((method, url, body))
        if url.endswith('/runsync') and body['input'].get('do') == 'candidates':
            return 200, {'status': 'COMPLETED', 'output': {'candidates': [
                {'model': 'phaethon-code-aegis', 'version': 'phaethon-code-aegis-v2', 'about': 'learned from 900 more fixes', 'scores': {'tests': 0.81}},
                {'model': 'not-a-model', 'version': 'x-v1'}, {'model': 'phaethon-aegis', 'version': '../bad'}]}}
        if url.endswith('/health'):
            return 200, {'workers': {'idle': self.warm, 'initializing': self.starting}, 'jobs': {}}
        if url.endswith('/run') and 'openai_route' in body['input'] and body['input']['openai_input'].get('max_tokens') != 1:
            self.vllm_jobs += 1                                       # a chat job for RunPod's vLLM worker (its OpenAI route)
            return 200, {'id': 'vllm-job-%04d' % self.vllm_jobs, 'status': 'IN_QUEUE'}
        if '/status/vllm-job-' in url:
            st = self.vllm.pop(0) if self.vllm else 'COMPLETED'
            out = {'id': url.rsplit('/', 1)[1], 'status': st, 'executionTime': 2000, 'delayTime': 90000}
            if st == 'COMPLETED':                                     # (the vLLM worker answers an openai_route job with a list)
                out['output'] = [{'id': 'c1', 'object': 'chat.completion',
                                  'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': 'Hello from the big one.'}, 'finish_reason': 'stop'}]}]
            return 200, out
        if url.endswith('/run') and 'messages' in body['input']:     # a chat job for Kimi K3's worker
            if self.k3 and self.k3[0] == 'unreachable':
                return 0, {'error': 'Couldn\'t reach RunPod'}
            self.k3_jobs += 1
            return 200, {'id': 'k3-job-%04d' % self.k3_jobs, 'status': 'IN_QUEUE'}
        if url.endswith('/run'):
            self.starting = 1
            self.wakes += 1
            return 200, {'id': 'wake-%04d' % self.wakes, 'status': 'IN_QUEUE'}
        if '/status/wake-' in url:
            return 200, dict(self.wake_status, id=url.rsplit('/', 1)[1])
        if url.endswith('/openai/v1/chat/completions'):
            return 200, {'id': 'c1', 'object': 'chat.completion', 'model': body['model'],
                         'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': 'Hello from the big one.'}, 'finish_reason': 'stop'}]}
        if url.endswith('/runsync'):
            self.jobs += 1
            return 200, {'id': 'job-%04d' % self.jobs, 'status': 'COMPLETED', 'output': {'got': body['input']}}
        if '/status/k3-job-' in url:
            st = self.k3.pop(0) if len(self.k3) > 1 else (self.k3[0] if self.k3 else 'COMPLETED')
            out = {'id': url.rsplit('/', 1)[1], 'status': st, 'executionTime': 30000, 'delayTime': 240000}
            if st == 'COMPLETED':
                out['output'] = {'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': 'Kimi K3 here.'}}], 'model': 'k3', 'timing': {'seconds': 30}}
            return 200, out
        if '/status/' in url:
            return 200, {'id': url.rsplit('/', 1)[1], 'status': 'COMPLETED', 'output': {'ok': True}}
        return 404, {'error': 'no'}


class Aegis(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix='aegis-test-')
        self.env = mock.patch.dict(os.environ, {'AEGIS_HOME': self.home})
        self.env.start()
        self.runpod = PretendRunPod()
        self.rp = mock.patch.object(site_aegis, 'runpod', self.runpod)
        self.rp.start()
        self.cookie = ''

    def tearDown(self):
        self.rp.stop()
        self.env.stop()
        shutil.rmtree(self.home, ignore_errors=True)

    # ── helpers ──
    def console_setup(self):
        out = io.StringIO()
        answers = iter([ORIGIN, 'ephyper1', 'ephaeth1', 'epcode01'])            # (then Enter for the rest)
        with mock.patch('builtins.input', side_effect=lambda *a: next(answers, '')), \
                mock.patch('getpass.getpass', return_value='rp_secret_key'), contextlib.redirect_stdout(out):
            self.assertEqual(site_aegis.main(['setup']), 0)
        text = out.getvalue()
        self.assertNotIn('rp_secret_key', text)                    # the RunPod key is never printed
        link = next(w for w in text.split() if '#setup=' in w)
        self.admin = site_aegis.config()['admin_path']
        self.assertTrue(link.startswith(ORIGIN + '/aegis/' + self.admin + '#setup='))
        return link.split('#setup=')[1]

    def post(self, path, body, origin=ORIGIN, x=True, ua=UA, cookie=None, ip='10.0.0.1', raw=None, auth=None):
        headers = {'HTTP_USER_AGENT': ua, 'CONTENT_TYPE': 'application/json', 'REMOTE_ADDR': ip}
        if origin:
            headers['HTTP_ORIGIN'] = origin
        if x:
            headers['HTTP_X_AEGIS'] = '1'
        if cookie is None:
            cookie = self.cookie
        if cookie:
            headers['HTTP_COOKIE'] = cookie
        if auth:
            headers['HTTP_AUTHORIZATION'] = 'Bearer ' + auth
        code, h, data = call(path, 'POST', raw if raw is not None else json.dumps(body).encode(), headers=headers)
        return code, h, json.loads(data or b'{}')

    def get(self, path, cookie=None, ua=UA, ip='10.0.0.1', auth=None):
        headers = {'HTTP_USER_AGENT': ua, 'REMOTE_ADDR': ip}
        if cookie is None:
            cookie = self.cookie
        if cookie:
            headers['HTTP_COOKIE'] = cookie
        if auth:
            headers['HTTP_AUTHORIZATION'] = 'Bearer ' + auth
        code, h, data = call(path, headers=headers)
        return code, h, data

    def a(self, rest):
        return '/aegis/%s/%s' % (self.admin, rest)

    def set_up_admin(self, password='correct horse battery staple'):
        token = self.console_setup()
        self.pk = Passkey()
        code, _, d = self.post(self.a('setup/start'), {'token': token, 'password': password})
        self.assertEqual(code, 200, d)
        code, _, d = self.post(self.a('setup/finish'), {'token': token, 'password': password, 'name': 'laptop', 'credential': self.pk.create(d['options'])})
        self.assertEqual(code, 200, d)
        self.password = password
        return token

    def sign_in(self, pk=None):
        code, _, d = self.post(self.a('login/password'), {'password': self.password})
        self.assertEqual(code, 200, d)
        code, h, d = self.post(self.a('login/passkey'), {'step': d['step'], 'credential': (pk or self.pk).get(d['options'])})
        self.assertEqual(code, 200, d)
        self.cookie = h['Set-Cookie'].split(';')[0]
        return h['Set-Cookie']

    def member(self, **extra):
        code, _, d = self.post(self.a('members/add'), dict({'name': 'Acme Robotics', 'how': 'key'}, **extra))
        self.assertEqual(code, 200, d)
        return d['key'], d['id']

    # ── the tests ──
    def test_hidden_until_set_up_and_everywhere_else(self):
        for path in ('/aegis', '/aegis/', '/aegis/v1/models', '/aegis/claim', '/aegis/claim.js', '/aegis/anything'):
            code, h, body = self.get(path)
            self.assertEqual(code, 404, path)
            self.assertEqual(json.loads(body), {'error': 'Not here.'})
        self.console_setup()
        for path in ('/aegis', '/aegis/', '/aegis/v1/models', '/aegis/admin', '/aegis/' + self.admin[:-1], '/aegis/' + self.admin + 'x',
                     '/aegis/été', '/aegis/v1/chat/completions'):
            self.assertEqual(self.get(path)[0], 404, path)
        # a browser visiting is never sent through the "are you a person?" page (programs can't answer it)
        code, h, body = call('/aegis/v1/models', headers={'HTTP_ACCEPT': 'text/html,application/xhtml+xml,*/*;q=0.8'})
        self.assertEqual(code, 404)
        self.assertNotIn(b'person', body)
        # nothing public mentions it
        for path in ('/hyperion', '/hyperion/models/kepler', '/hyperion/models/api/catalogue', '/robots.txt', '/sitemap.xml'):
            code, h, body = call(path)
            self.assertNotIn(b'aegis', body.lower(), path)

    def test_admin_page_is_locked_down(self):
        self.console_setup()
        code, h, body = self.get(self.a(''))
        self.assertEqual(code, 200)
        self.assertIn("script-src 'self'", h['Content-Security-Policy'])
        self.assertIn("frame-ancestors 'none'", h['Content-Security-Policy'])
        self.assertEqual(h['X-Frame-Options'], 'DENY')
        self.assertEqual(h['Cache-Control'], 'no-store')
        self.assertIn('noindex', h['X-Robots-Tag'])
        text = body.decode()
        self.assertIn('<script src="/aegis/%s/admin.js"></script>' % self.admin, text)
        self.assertNotIn('{{', text)
        self.assertNotRegex(text, r'<script>[^<]')                   # no inline scripts (the policy wouldn't run them)
        code, h, js = self.get(self.a('admin.js'))
        self.assertEqual(code, 200)
        self.assertNotIn(b'innerHTML', js)
        self.assertEqual(self.get(self.a('state'))[0], 401)          # not signed in
        code, h, body = self.get('/aegis/claim')
        self.assertEqual(code, 200)
        self.assertIn('/aegis/claim.js', body.decode())
        self.assertNotIn(b'innerHTML', self.get('/aegis/claim.js')[2])

    def test_setup_link_works_once_and_checks_everything(self):
        token = self.console_setup()
        pk = Passkey()
        start = self.a('setup/start')
        self.assertEqual(self.post(start, {'token': token, 'password': 'correct horse battery staple'}, origin='https://evil.example')[0], 403)
        self.assertEqual(self.post(start, {'token': token, 'password': 'correct horse battery staple'}, x=False)[0], 403)
        wrong = token[:-1] + ('A' if token[-1] != 'A' else 'B')
        self.assertEqual(self.post(start, {'token': wrong, 'password': 'correct horse battery staple'})[0], 403)
        self.assertEqual(self.post(start, {'token': token, 'password': 'short'})[0], 400)
        self.assertEqual(self.post(start, {'token': token, 'password': 'aaaaaaaaaaaaaaa'})[0], 400)
        # a passkey made on a look-alike website, or without checking it's you, is refused
        for bad in (dict(origin='https://djp7-pythonanywhere.com'), dict(rp_id='evil.example'), dict(flags=0x41)):
            code, _, d = self.post(start, {'token': token, 'password': 'correct horse battery staple'})
            code, _, d = self.post(self.a('setup/finish'), {'token': token, 'password': 'correct horse battery staple', 'credential': pk.create(d['options'], **bad)})
            self.assertEqual(code, 400, bad)
        self.assertFalse(site_aegis.config().get('passkeys'))
        # the right one
        code, _, d = self.post(start, {'token': token, 'password': 'correct horse battery staple'})
        self.assertEqual(d['options']['rp']['id'], RP)
        self.assertEqual(d['options']['authenticatorSelection']['userVerification'], 'required')
        cred = pk.create(d['options'])
        code, _, d = self.post(self.a('setup/finish'), {'token': token, 'password': 'correct horse battery staple', 'credential': cred})
        self.assertEqual(code, 200, d)
        cfg = site_aegis.config()
        self.assertTrue(cfg['password'].startswith('scrypt$'))
        self.assertNotIn('correct horse', json.dumps(cfg))
        self.assertNotIn('setup', cfg)
        # used up: the same link (or the same answer again) does nothing
        self.assertEqual(self.post(start, {'token': token, 'password': 'correct horse battery staple'})[0], 403)
        self.assertEqual(self.post(self.a('setup/finish'), {'token': token, 'password': 'correct horse battery staple', 'credential': cred})[0], 403)
        # only the owner can read the folder
        self.assertEqual(os.stat(self.home).st_mode & 0o777, 0o700)
        for name in os.listdir(self.home):
            self.assertEqual(os.stat(os.path.join(self.home, name)).st_mode & 0o077, 0, name)

    def test_sign_in_needs_both_and_the_session_is_tight(self):
        self.set_up_admin()
        code, _, d = self.post(self.a('login/password'), {'password': 'not the password'})
        self.assertEqual(code, 403)
        self.assertNotIn('options', d)                               # no passkey ids for a wrong password
        # the passkey step can't be skipped, reused, or answered with another step's challenge
        code, _, d = self.post(self.a('login/password'), {'password': self.password})
        self.assertEqual(d['options']['userVerification'], 'required')
        good = self.pk.get(d['options'])
        self.assertEqual(self.post(self.a('login/passkey'), {'step': 'made-up', 'credential': good})[0], 403)
        self.assertEqual(self.post(self.a('login/passkey'), {'step': d['step'], 'credential': good})[0], 403)   # (that challenge is used up)
        # (each refused passkey counts as a wrong try, so these come from different addresses)
        tries = [(self.pk, dict(origin='https://evil.example')), (self.pk, dict(flags=0x01)), (self.pk, dict(rp_id='evil.example')),
                 (Passkey(), {})]                                   # a stranger's passkey
        for i, (pk, bad) in enumerate(tries):
            ip = '10.2.0.%d' % i
            code, _, d = self.post(self.a('login/password'), {'password': self.password}, ip=ip)
            self.assertEqual(self.post(self.a('login/passkey'), {'step': d['step'], 'credential': pk.get(d['options'], **bad)}, ip=ip)[0], 403, bad)
        self.pk.count = 50
        set_cookie = self.sign_in()
        # now the website remembers the counter (51): one going backwards looks like a copied passkey
        code, _, d = self.post(self.a('login/password'), {'password': self.password}, ip='10.3.0.1')
        self.assertEqual(self.post(self.a('login/passkey'), {'step': d['step'], 'credential': self.pk.get(d['options'], count=7)}, ip='10.3.0.1')[0], 403)
        self.pk.count = 60                                          # (the real one carries on from where it was)
        for bit in ('HttpOnly', 'Secure', 'SameSite=Strict', 'Path=/aegis', 'Max-Age=3600'):
            self.assertIn(bit, set_cookie)
        code, h, body = self.get(self.a('state'))
        self.assertEqual(code, 200)
        state = json.loads(body)
        self.assertEqual(state['passkeys'][0]['name'], 'laptop')
        self.assertNotIn('key', state['passkeys'][0])
        # the same cookie from another browser, or changed a little, doesn't work
        self.assertEqual(self.get(self.a('state'), ua='curl/8')[0], 401)
        self.assertEqual(self.get(self.a('state'), cookie=self.cookie[:-1] + ('0' if self.cookie[-1] != '0' else '1'))[0], 401)
        # changes need our page's Origin and header, even signed in
        self.assertEqual(self.post(self.a('members/add'), {'name': 'x', 'how': 'key'}, origin='https://evil.example')[0], 403)
        self.assertEqual(self.post(self.a('members/add'), {'name': 'x', 'how': 'key'}, x=False)[0], 403)
        # signing out everywhere ends it on the server too
        self.assertEqual(self.post(self.a('logout'), {'everywhere': True})[0], 200)
        self.assertEqual(self.get(self.a('state'))[0], 401)
        # and the console can end every session
        self.sign_in()
        with contextlib.redirect_stdout(io.StringIO()):
            site_aegis.main(['lock'])
        self.assertEqual(self.get(self.a('state'))[0], 401)
        log = [a['what'] for a in site_aegis.audit_tail()]
        for what in ('admin set up (password and passkey)', 'wrong admin password', 'admin passkey refused', 'admin signed in', 'admin signed out everywhere', 'console lock'):
            self.assertIn(what, log)

    def test_too_many_wrong_passwords_shuts_sign_in(self):
        self.set_up_admin()
        for _ in range(site_aegis.BAD_PASSWORDS):
            self.assertEqual(self.post(self.a('login/password'), {'password': 'nope nope nope'}, ip='10.9.9.9')[0], 403)
        self.assertEqual(self.post(self.a('login/password'), {'password': self.password}, ip='10.9.9.9')[0], 429)
        self.assertEqual(self.post(self.a('login/password'), {'password': self.password}, ip='10.0.0.2')[0], 200)   # (only that address)

    def test_reset_makes_a_new_address_and_link(self):
        self.set_up_admin()
        self.sign_in()
        old = self.admin
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(site_aegis.main(['reset']), 0)
        self.admin = site_aegis.config()['admin_path']
        self.assertNotEqual(old, self.admin)
        self.assertEqual(self.get('/aegis/%s/' % old)[0], 404)
        self.assertEqual(self.get(self.a('state'))[0], 401)
        self.assertIn('/aegis/%s#setup=' % self.admin, out.getvalue())

    def test_members_keys_and_limits(self):
        self.set_up_admin()
        self.sign_in()
        key, mid = self.member(per_day=3, models=['phaethon-aegis', 'hyperion-aegis'], note='pilot customer')
        self.assertRegex(key, r'^aeg_[a-z0-9]{8}_[A-Za-z0-9_-]{43}$')
        with open(os.path.join(self.home, 'members.json')) as f:
            self.assertNotIn(key, f.read())                         # kept only as a hash
        self.assertNotIn(key.split('_', 2)[2], json.dumps(site_aegis.audit_tail()))
        code, _, body = self.get('/aegis/v1/models', cookie='', auth=key)
        self.assertEqual(code, 200)
        self.assertEqual([m['id'] for m in json.loads(body)['data']], ['hyperion-aegis', 'phaethon-aegis'])
        # a wrong key learns nothing
        for bad in (key[:-1] + ('a' if key[-1] != 'a' else 'b'), 'aeg_zzzzzzzz_' + 'x' * 43, 'sk-whatever', ''):
            code, _, body = self.get('/aegis/v1/models', cookie='', auth=bad, ip='10.5.5.5')
            self.assertEqual((code, json.loads(body)), (404, {'error': 'Not here.'}), bad)
        # the admin sees them, without the hash
        state = json.loads(self.get(self.a('state'))[2])
        self.assertEqual(state['members'][0]['name'], 'Acme Robotics')
        self.assertNotIn('hash', state['members'][0])
        # off, on, limits, a new key, delete
        self.assertEqual(self.post(self.a('members/%s/off' % mid), {})[0], 200)
        self.assertEqual(self.get('/aegis/v1/models', cookie='', auth=key)[0], 403)
        self.assertEqual(self.post(self.a('members/%s/on' % mid), {})[0], 200)
        self.assertEqual(self.get('/aegis/v1/models', cookie='', auth=key)[0], 200)
        code, _, d = self.post(self.a('members/%s/rotate' % mid), {})
        self.assertEqual(self.get('/aegis/v1/models', cookie='', auth=key)[0], 404)
        key, mid = d['key'], d['id']
        self.assertEqual(self.get('/aegis/v1/models', cookie='', auth=key)[0], 200)
        self.assertEqual(self.post(self.a('members/%s/limits' % mid), {'per_day': 9, 'models': ['phaethon-code-aegis', 'nonsense']})[0], 200)
        self.assertEqual([m['id'] for m in json.loads(self.get('/aegis/v1/models', cookie='', auth=key)[2])['data']], ['phaethon-code-aegis'])
        self.assertEqual(self.post(self.a('members/%s/delete' % mid), {})[0], 200)
        self.assertEqual(self.get('/aegis/v1/models', cookie='', auth=key)[0], 404)
        self.assertEqual(self.post(self.a('members/nobody00/off'), {})[0], 404)
        # a key that runs out
        key, mid = self.member(days=1)
        with site_aegis._locked():
            m = site_aegis._read('members.json', {})
            m[mid]['until'] = int(time.time()) - 5
            site_aegis._write('members.json', m)
        self.assertEqual(self.get('/aegis/v1/models', cookie='', auth=key)[0], 403)

    def test_wrong_keys_get_an_address_shut_out(self):
        self.set_up_admin()
        self.sign_in()
        key, _ = self.member()
        for _ in range(site_aegis.BAD_KEYS):
            self.get('/aegis/v1/models', cookie='', auth='aeg_aaaaaaaa_' + 'b' * 43, ip='10.6.6.6')
        self.assertEqual(self.get('/aegis/v1/models', cookie='', auth=key, ip='10.6.6.6')[0], 404)
        self.assertEqual(self.get('/aegis/v1/models', cookie='', auth=key, ip='10.6.6.7')[0], 200)

    def test_claim_link_once(self):
        self.set_up_admin()
        self.sign_in()
        code, _, d = self.post(self.a('members/add'), {'name': 'Dr Rivera', 'models': ['phaethon-code-aegis'], 'per_day': 50})
        self.assertEqual(code, 200)
        link = d['link']
        self.assertTrue(link.startswith(ORIGIN + '/aegis/claim#'))
        token = link.split('#', 1)[1]
        self.assertNotIn(token, json.dumps(site_aegis._read('claims.json', {})))   # hashed
        self.assertEqual(json.loads(self.get(self.a('state'))[2])['claims'][0]['name'], 'Dr Rivera')
        self.assertEqual(self.post('/aegis/claim', {'token': token}, cookie='', origin='https://evil.example')[0], 404)
        self.assertEqual(self.post('/aegis/claim', {'token': token}, cookie='', x=False)[0], 404)
        code, _, d = self.post('/aegis/claim', {'token': token}, cookie='')
        self.assertEqual(code, 200)
        self.assertEqual(d['name'], 'Dr Rivera')
        self.assertEqual(d['site'], ORIGIN)
        key = d['key']
        self.assertEqual(self.post('/aegis/claim', {'token': token}, cookie='')[0], 410)          # once
        got = json.loads(self.get('/aegis/v1/models', cookie='', auth=key)[2])
        self.assertEqual([m['id'] for m in got['data']], ['phaethon-code-aegis'])
        self.assertEqual(got['you']['per_day'], 50)

    def vllm(self):
        c = site_aegis.config()
        c['kinds'] = {'phaethon': 'vllm', 'code': 'vllm'}
        site_aegis._write('aegis.json', c)

    def vllm_sent(self):
        """The last vLLM chat job's OpenAI request, as it went to RunPod."""
        return [c for c in self.runpod.calls if c[1].endswith('/run') and 'openai_route' in (c[2] or {}).get('input', {})][-1][2]['input']

    def test_gateway_queues_then_answers(self):
        self.set_up_admin()
        self.sign_in()
        self.vllm()
        key, mid = self.member(per_day=4, models=['phaethon-aegis', 'phaethon-code-aegis', 'hyperion-aegis'])
        ask = {'model': 'phaethon-aegis', 'messages': [{'role': 'user', 'content': 'hi'}], 'max_tokens': 10 ** 9, 'n': 5, 'secret_extra': 1}
        # asleep: the request goes in as a job (it waits through the wake-up), and the answer comes back to the job's address
        self.runpod.vllm = ['IN_QUEUE'] * 8
        code, h, d = self.post('/aegis/v1/chat/completions', ask, cookie='', origin=None, x=False, auth=key)
        self.assertEqual(code, 202, d)
        self.assertTrue(d['warming'])
        self.assertEqual(d['poll'], '/aegis/v1/chat/jobs/' + d['id'])
        self.assertFalse(any(c[1].endswith('/openai/v1/chat/completions') for c in self.runpod.calls))   # (no direct call: it gave up at 100 s)
        sent = self.vllm_sent()
        self.assertEqual(sent['openai_route'], '/v1/chat/completions')
        self.assertEqual((sent['openai_input']['max_tokens'], sent['openai_input']['n'], sent['openai_input']['model']), (site_aegis.MAX_TOKENS, 1, 'phaethon-aegis'))
        self.assertNotIn('secret_extra', sent['openai_input'])
        self.runpod.vllm = []
        code, _, d = self.get('/aegis/v1/chat/jobs/' + d['id'], cookie='', auth=key)
        d = json.loads(d)
        self.assertEqual(code, 200, d)
        self.assertEqual(d['choices'][0]['message']['content'], 'Hello from the big one.')
        self.assertEqual(d['model'], 'phaethon-aegis')
        # someone else's job: nothing
        other, _ = self.member(name='Someone Else')
        self.assertEqual(self.get('/aegis/v1/chat/jobs/vllm-job-0001', cookie='', auth=other)[0], 404)
        # bad requests
        for bad, why in (({'model': 'gpt-5', 'messages': ask['messages']}, 400), ({'model': 'phaethon-aegis'}, 400),
                         ({'model': 'phaethon-aegis', 'messages': ask['messages'], 'max_tokens': 'lots'}, 400),
                         ({'model': 'phaethon-aegis', 'messages': ask['messages'], 'stream': True}, 400)):
            self.assertEqual(self.post('/aegis/v1/chat/completions', bad, cookie='', origin=None, x=False, auth=key)[0], why, bad)
        self.assertEqual(self.post('/aegis/v1/chat/completions', None, raw=b'{not json', cookie='', origin=None, x=False, auth=key)[0], 400)
        # the models it does: the run API, and only your own jobs' answers
        code, _, d = self.post('/aegis/v1/run', {'input': {'do': 'plan', 'line': 'primal'}}, cookie='', origin=None, x=False, auth=key)
        self.assertEqual(code, 200, d)
        self.assertEqual(d['output']['got']['line'], 'aegis')                    # always the Aegis line
        jid = d['id']
        self.assertEqual(self.get('/aegis/v1/status/' + jid, cookie='', auth=key)[0], 200)
        self.assertEqual(self.get('/aegis/v1/status/' + jid, cookie='', auth=other)[0], 404)
        self.assertEqual(self.get('/aegis/v1/status/../../x', cookie='', auth=key)[0], 404)
        # the daily limit is 4: two used above (bad requests don't count), two more, then no
        code, _, d = self.post('/aegis/v1/chat/completions', dict(ask, model='phaethon-code-aegis'), cookie='', origin=None, x=False, auth=key)
        self.assertEqual(code, 200, d)
        self.assertEqual([c for c in self.runpod.calls if c[1].endswith('/run')][-1][1], site_aegis.API % 'epcode01' + '/run')
        self.assertEqual(self.post('/aegis/v1/chat/completions', ask, cookie='', origin=None, x=False, auth=key)[0], 200)
        self.assertEqual(self.post('/aegis/v1/chat/completions', ask, cookie='', origin=None, x=False, auth=key)[0], 429)

    def test_a_failed_vllm_job_says_so(self):
        self.set_up_admin()
        self.sign_in()
        self.vllm()
        key, _ = self.member()
        self.runpod.vllm = ['FAILED']
        code, _, d = self.post('/aegis/v1/chat/completions', {'model': 'phaethon-aegis', 'messages': [{'role': 'user', 'content': 'hi'}]},
                               cookie='', origin=None, x=False, auth=key)
        self.assertEqual(code, 502, d)
        self.assertIn('failed', d['error'])

    def nyx_site(self):
        """Helios on the same website, with its Nyx endpoints (the enterprise's Nyx models run there)."""
        hh = os.path.join(self.home, 'helios')
        patch = mock.patch.dict(os.environ, {'HELIOS_HOME': hh})
        patch.start()
        self.addCleanup(patch.stop)
        import site_helios
        site_helios._write('helios.json', {'runpod_key': 'rp_secret_key', 'endpoints': {'phaethon': 'hpha', 'code': 'hcode', 'hyperion': 'hhyp'},
                                           'kinds': {'phaethon': 'vllm', 'code': 'vllm'}})
        return site_helios

    def models_for(self, key):
        code, _, d = self.get('/aegis/v1/models', cookie='', auth=key)
        return code, (json.loads(d) if code == 200 else None)

    def test_access_can_open_on_a_set_day(self):
        self.set_up_admin()
        self.sign_in()
        soon = int(time.time()) + 3 * 86400
        eid = self.post(self.a('enterprises/add'), {'name': 'Class 7B', 'models': ['phaethon-aegis'], 'starts': soon})[2]['id']
        ana, _ = self.member(name='Ana', org=eid)
        code, _, d = self.get('/aegis/v1/models', cookie='', auth=ana)
        self.assertEqual(code, 403)
        self.assertIn('opens on', json.loads(d)['error'])                                 # (and when)
        self.assertEqual(json.loads(d)['starts'], soon)
        # the owner moves it to now: it opens at once
        self.assertEqual(self.post(self.a('enterprises/%s/limits' % eid), {'per_day': 50, 'days': 'keep', 'starts': None})[0], 200)
        self.assertEqual(self.get('/aegis/v1/models', cookie='', auth=ana)[0], 200)
        # a key of its own can wait too, and a claim link keeps the date
        bo, _ = self.member(name='Bo', starts=soon)
        self.assertEqual(self.get('/aegis/v1/models', cookie='', auth=bo)[0], 403)
        self.assertEqual(self.post(self.a('members/add'), {'name': 'Cy', 'how': 'key', 'starts': 'tuesday'})[0], 400)
        self.assertEqual(self.post(self.a('members/add'), {'name': 'Cy', 'how': 'key', 'starts': soon + 400 * 86400})[0], 400)   # (within a year)
        link = self.post(self.a('members/add'), {'name': 'Di', 'how': 'link', 'starts': soon})[2]['link']
        token = link.split('#', 1)[1]
        prefix, key, _ = site_aegis.claim(token)
        self.assertEqual(site_aegis._read('members.json', {})[prefix]['starts'], soon)

    def test_wake_ups_go_out_on_time_once_daily_or_on_weekdays(self):
        self.set_up_admin()
        self.sign_in()
        now = int(time.time())
        bad = self.post(self.a('schedule/add'), {'which': 'nope', 'at': now + 60})
        self.assertEqual(bad[0], 400)
        self.assertEqual(self.post(self.a('schedule/add'), {'which': 'phaethon', 'at': now + 600, 'minutes': 30, 'repeat': 'weekdays'})[0], 200)
        self.assertEqual(self.post(self.a('schedule/add'), {'which': 'hyperion', 'at': now + 600})[0], 200)
        state = json.loads(self.get(self.a('state'))[2])
        self.assertEqual(sorted(x['which'] for x in state['schedule']), ['hyperion', 'phaethon'])
        woke = []
        with mock.patch.object(site_aegis, 'wake', lambda cfg, which, hold=0, now=None: woke.append((which, hold)) or 'job'):
            self.assertEqual(site_aegis.run_schedule(now=now + 60), [])                       # (not yet)
            did = site_aegis.run_schedule(now=now + 700)
            self.assertEqual(sorted(w for w, _ in did), ['hyperion', 'phaethon'])
            self.assertEqual(dict(woke)['phaethon'], 30 * 60)                                # (kept awake its 30 minutes)
            self.assertEqual(site_aegis.run_schedule(now=now + 800), [])                      # (not twice)
        left = site_aegis._read('schedule.json', [])
        weekly = [x for x in left if x['which'] == 'phaethon'][0]
        self.assertGreater(weekly['at'], now + 700)
        self.assertLess(time.gmtime(weekly['at']).tm_wday, 5)                                # (the next weekday)
        self.assertTrue([x for x in left if x['which'] == 'hyperion'][0]['done'])            # (once: done)
        # one that's over an hour late is skipped, not sent
        sid = self.post(self.a('schedule/add'), {'which': 'code', 'at': now + 60})[2]['id']
        with mock.patch.object(site_aegis, 'wake', lambda *a, **k: self.fail('a stale wake-up went out')):
            self.assertEqual([w for w, _ in site_aegis.run_schedule(now=now + 60 + 4000)], [])
        self.assertEqual(self.post(self.a('schedule/%s/delete' % sid), {})[0], 200)
        self.assertEqual(self.post(self.a('schedule/%s/delete' % sid), {})[0], 404)
        self.assertEqual(self.get(self.a('tick'))[0], 200)

    def test_an_enterprise_chooses_which_models_its_keys_open(self):
        self.set_up_admin()
        self.sign_in()
        H = self.nyx_site()
        code, _, d = self.post(self.a('enterprises/add'), {'name': 'Acme Robotics', 'models': ['phaethon-nyx', 'phaethon-aegis', 'gpt-5'],
                                                         'per_day': 10, 'all_per_day': 3})
        self.assertEqual(code, 200, d)
        eid = d['id']
        self.assertEqual(self.post(self.a('enterprises/add'), {'name': ' '})[0], 400)
        ana, _ = self.member(name='Ana', org=eid)
        ben, _ = self.member(name='Ben', org=eid)
        self.assertEqual(self.post(self.a('members/add'), {'name': 'Cy', 'how': 'key', 'org': 'enope'})[0], 404)
        code, got = self.models_for(ana)
        self.assertEqual([m['id'] for m in got['data']], ['phaethon-aegis', 'phaethon-nyx'])              # (and never a made-up one)
        self.assertEqual({m['line'] for m in got['data']}, {'aegis', 'nyx'})
        self.assertEqual((got['you']['enterprise'], got['you']['enterprise_per_day'], got['you']['per_day']), ('Acme Robotics', 3, 500))
        # the owner changes the enterprise's models: every key of it follows at once
        code, _, d = self.post(self.a('enterprises/%s/models' % eid), {'models': ['phaethon-nyx', 'hyperion-nyx', 'nope']})
        self.assertEqual((code, d['models']), (200, ['hyperion-nyx', 'phaethon-nyx']))
        self.assertEqual([m['id'] for m in self.models_for(ben)[1]['data']], ['hyperion-nyx', 'phaethon-nyx'])
        ask = {'model': 'phaethon-aegis', 'messages': [{'role': 'user', 'content': 'hi'}]}
        self.assertEqual(self.post('/aegis/v1/chat/completions', ask, cookie='', origin=None, x=False, auth=ana)[0], 403)
        # a Nyx model: a queued job on Helios's own endpoint, answered here
        self.runpod.vllm = ['IN_QUEUE']
        with mock.patch.object(site_aegis, 'K3_WAIT', 0):
            code, _, d = self.post('/aegis/v1/chat/completions', dict(ask, model='phaethon-nyx'), cookie='', origin=None, x=False, auth=ana)
        self.assertEqual(code, 202, d)
        sent = [c for c in self.runpod.calls if c[1].endswith('/run')][-1]
        self.assertEqual(sent[1], site_aegis.API % 'hpha' + '/run')
        self.assertEqual(sent[2]['input']['openai_input']['model'], 'phaethon-nyx')
        self.assertEqual(self.get('/aegis/v1/chat/jobs/' + d['id'], cookie='', auth=ben)[0], 404)     # (Ana's, not Ben's)
        code, _, got = self.get('/aegis/v1/chat/jobs/' + d['id'], cookie='', auth=ana)
        got = json.loads(got)
        self.assertEqual((code, got['choices'][0]['message']['content'], got['model']), (200, 'Hello from the big one.', 'phaethon-nyx'))
        self.assertEqual(H.used_today(next(iter(H._read('accounts.json', {})), 'x'), time.time()), 0)   # (not Helios's free use)
        self.assertGreater(site_aegis.nyx_spend(), 0)
        # waking a Nyx model goes to Helios's endpoint too
        code, _, d = self.post('/aegis/v1/peachytime', {'model': 'phaethon-nyx'}, cookie='', origin=None, x=False, auth=ben)
        self.assertEqual((code, d['models']['phaethon-nyx']['state']), (200, 'awake'))                  # (it just answered)
        # the whole enterprise's 3 a day: Ana used 1, Ben 2, then nobody
        self.assertEqual(self.post('/aegis/v1/chat/completions', dict(ask, model='phaethon-nyx'), cookie='', origin=None, x=False, auth=ben)[0], 200)
        self.assertEqual(self.post('/aegis/v1/chat/completions', dict(ask, model='phaethon-nyx'), cookie='', origin=None, x=False, auth=ben)[0], 200)
        code, _, d = self.post('/aegis/v1/chat/completions', dict(ask, model='phaethon-nyx'), cookie='', origin=None, x=False, auth=ana)
        self.assertEqual(code, 429)
        self.assertIn('Acme Robotics', d['error'])
        state = json.loads(self.get(self.a('state'))[2])
        e = state['enterprises'][0]
        self.assertEqual((e['name'], e['keys'], e['today'], e['models']), ('Acme Robotics', 2, 3, ['hyperion-nyx', 'phaethon-nyx']))
        self.assertIn('phaethon-nyx', state['models'])
        # more a day, for the enterprise and each key (the end date stays)
        code, _, d = self.post(self.a('enterprises/%s/limits' % eid), {'per_day': 40, 'all_per_day': 100, 'days': 'keep', 'apply_per_day': True})
        self.assertEqual(code, 200, d)
        self.assertEqual(self.models_for(ana)[1]['you']['per_day'], 40)
        # the Nyx runs (Kepler, Hermes and Orion) go to Helios's endpoint, on the Nyx line
        with mock.patch.object(site_aegis, 'K3_WAIT', 0):
            code, _, d = self.post('/aegis/v1/run', {'input': {'do': 'plan', 'line': 'aegis'}}, cookie='', origin=None, x=False, auth=ana)
        self.assertIn(code, (200, 202), d)
        sent = [c for c in self.runpod.calls if c[1].endswith('/run')][-1]
        self.assertEqual((sent[1], sent[2]['input']['line']), (site_aegis.API % 'hhyp' + '/run', 'nyx'))
        # off, on, and gone (with its keys)
        self.post(self.a('enterprises/%s/off' % eid), {})
        code, _, d = self.post('/aegis/v1/chat/completions', dict(ask, model='phaethon-nyx'), cookie='', origin=None, x=False, auth=ana)
        self.assertEqual(code, 403)
        self.assertIn('Acme Robotics', d['error'])
        self.post(self.a('enterprises/%s/on' % eid), {})
        self.assertEqual(self.models_for(ana)[0], 200)
        code, _, d = self.post(self.a('enterprises/%s/delete' % eid), {})
        self.assertEqual((code, d['keys_deleted']), (200, 2))
        self.assertEqual(self.models_for(ana)[0], 404)
        self.assertEqual(self.post(self.a('enterprises/%s/off' % eid), {})[0], 404)
        whats = [a['what'] for a in site_aegis.audit_tail()]
        self.assertIn('enterprise models', whats)
        self.assertIn('enterprise delete', whats)

    def test_a_key_can_move_into_an_enterprise_and_change_its_own_models(self):
        self.set_up_admin()
        self.sign_in()
        self.nyx_site()
        key, mid = self.member(models=['phaethon-aegis'])
        self.assertEqual(self.post(self.a('members/%s/models' % mid), {'models': ['phaethon-code-aegis', 'phaethon-code-nyx']})[0], 200)
        self.assertEqual([m['id'] for m in self.models_for(key)[1]['data']], ['phaethon-code-aegis', 'phaethon-code-nyx'])
        eid = self.post(self.a('enterprises/add'), {'name': 'Globex', 'models': ['hyperion-aegis']})[2]['id']
        self.assertEqual(self.post(self.a('members/%s/enterprise' % mid), {'org': eid})[0], 200)
        self.assertEqual([m['id'] for m in self.models_for(key)[1]['data']], ['hyperion-aegis'])
        self.assertEqual(self.post(self.a('members/%s/enterprise' % mid), {'org': 'enope'})[0], 404)
        self.assertEqual(self.post(self.a('members/%s/enterprise' % mid), {'org': None})[0], 200)       # (on its own again)
        self.assertEqual([m['id'] for m in self.models_for(key)[1]['data']], ['phaethon-code-aegis', 'phaethon-code-nyx'])
        # a claim link for an enterprise makes one of its keys
        code, _, d = self.post(self.a('members/add'), {'name': 'Dana', 'org': eid})
        token = d['link'].split('#', 1)[1]
        key2 = self.post('/aegis/claim', {'token': token}, cookie='')[2]['key']
        self.assertEqual([m['id'] for m in self.models_for(key2)[1]['data']], ['hyperion-aegis'])

    def test_new_versions_wait_for_approval(self):
        self.set_up_admin()
        self.sign_in()
        self.vllm()
        key, _ = self.member()
        self.runpod.warm = 1
        site_aegis._write('versions.json', {'candidates': [{'model': 'phaethon-aegis', 'version': 'phaethon-aegis-v2', 'about': 'better at tools',
                                                            'scores': {'tools': 0.91}}]})
        ask = {'model': 'phaethon-aegis', 'messages': [{'role': 'user', 'content': 'hi'}]}
        self.post('/aegis/v1/chat/completions', ask, cookie='', origin=None, x=False, auth=key)
        self.assertEqual(self.vllm_sent()['openai_input']['model'], 'phaethon-aegis')     # not used before you say so
        self.assertEqual(self.post(self.a('versions/decide'), {'model': 'phaethon-aegis', 'version': 'made-up', 'approve': True})[0], 404)
        self.assertEqual(self.post(self.a('versions/decide'), {'model': 'phaethon-aegis', 'version': 'phaethon-aegis-v2', 'approve': True})[0], 200)
        self.post('/aegis/v1/chat/completions', ask, cookie='', origin=None, x=False, auth=key)
        self.assertEqual(self.vllm_sent()['openai_input']['model'], 'phaethon-aegis-v2')
        self.assertIn('approved phaethon-aegis phaethon-aegis-v2', [a['what'] for a in site_aegis.audit_tail()])

    def test_looking_for_new_versions(self):
        self.set_up_admin()
        self.sign_in()
        code, _, d = self.post(self.a('versions/look'), {})
        self.assertEqual((code, d['new']), (200, 1))                           # only the real model, with a proper name
        self.assertEqual(self.post(self.a('versions/look'), {})[2]['new'], 0)  # (not twice)
        state = json.loads(self.get(self.a('state'))[2])
        self.assertEqual([(c['model'], c['version']) for c in state['candidates']], [('phaethon-code-aegis', 'phaethon-code-aegis-v2')])
        self.assertIsNone(state['approved'].get('phaethon-code-aegis'))       # waiting, not used

    def chat(self, key, model='phaethon-aegis', **extra):
        return self.post('/aegis/v1/chat/completions', dict({'model': model, 'messages': [{'role': 'user', 'content': 'hi'}]}, **extra),
                         cookie='', origin=None, x=False, auth=key)

    def test_kimi_k3_queues_waits_and_answers(self):
        self.set_up_admin()
        self.sign_in()
        key, _ = self.member()
        other, _ = self.member(name='Someone Else')
        with mock.patch.object(site_aegis, 'K3_WAIT', 0):
            self.runpod.k3 = ['IN_QUEUE', 'COMPLETED']
            code, h, d = self.chat(key)
            self.assertEqual(code, 202)                                     # asleep: a job number, not a frozen website
            self.assertTrue(d['warming'])
            self.assertEqual(h['Retry-After'], str(site_aegis.K3_RETRY))
            job = self.runpod.calls[-2][2]
            self.assertEqual(job['input']['messages'][0]['content'], 'hi')
            self.assertEqual(job['policy']['executionTimeout'], 3600000)
            self.assertEqual(self.get(d['poll'], cookie='', auth=other)[0], 404)          # only yours
            code, _, body = self.get(d['poll'], cookie='', auth=key)
            self.assertEqual(code, 200)
            got = json.loads(body)
            self.assertEqual((got['model'], got['choices'][0]['message']['content']), ('phaethon-aegis', 'Kimi K3 here.'))
            spent = site_aegis.spend()
            self.assertAlmostEqual(spent, (30 + 240 + site_aegis.K3_IDLE) / 3600 * site_aegis.K3_RATE, places=3)   # its run, the wake it
                                                                                                                  # waited for, the idle minute after
            self.get(d['poll'], cookie='', auth=key)
            self.assertAlmostEqual(site_aegis.spend(), spent, places=6)        # (charged once)
            # one Kimi K3 for both: the coder goes to the same worker when it has no endpoint of its own
            c = site_aegis.config()
            c['endpoints'].pop('code')
            site_aegis._write('aegis.json', c)
            self.runpod.k3 = ['COMPLETED']
            code, _, d = self.chat(key, model='phaethon-code-aegis')
            self.assertEqual((code, d['model']), (200, 'phaethon-code-aegis'))
            self.assertIn('/v2/ephaeth1/run', [u for m, u, b in self.runpod.calls if u.endswith('/run')][-1])

    def test_kimi_k3_trouble_opens_the_breaker_and_the_quick_model_answers(self):
        self.set_up_admin()
        self.sign_in()
        key, _ = self.member(per_day=100)
        with mock.patch.object(site_aegis, 'K3_WAIT', 0), mock.patch.object(site_aegis.time, 'sleep', lambda s: None):
            self.runpod.k3 = ['FAILED']
            for _ in range(site_aegis.BREAK_AFTER):
                self.assertEqual(self.chat(key)[0], 502)
            n = self.runpod.k3_jobs
            code, h, d = self.chat(key)                                    # the breaker is open: no more jobs for a while
            self.assertEqual(code, 503)
            self.assertIn('having trouble', d['error'])
            self.assertEqual(self.runpod.k3_jobs, n)
            c = site_aegis.config()
            c['endpoints']['quick'] = 'epquick1'
            site_aegis._write('aegis.json', c)
            code, _, d = self.chat(key)
            self.assertEqual(code, 200)
            self.assertIn('quick model', d['served_by'])
            self.assertEqual(d['choices'][0]['message']['content'], 'Hello from the big one.')
            self.assertIn('breaker open: phaethon', [a['what'] for a in site_aegis.audit_tail()])
            self.assertEqual(self.chat(key, quick=False)[0], 503)          # asked for Kimi K3 only: no stand-in
            # RunPod unreachable: tried three times, then the quick model
            os.remove(os.path.join(self.home, 'breaker.json'))
            self.runpod.warm = 1                                           # (awake, so it goes to Kimi K3 first)
            self.runpod.k3 = ['unreachable']
            calls = len(self.runpod.calls)
            self.assertIn('quick model', self.chat(key)[2]['served_by'])
            self.assertEqual(len([c for c in self.runpod.calls[calls:] if c[1].endswith('/run')]), 3)

    def test_kimi_k3_asleep_the_quick_model_answers_while_it_wakes(self):
        self.set_up_admin()
        self.sign_in()
        key, _ = self.member()
        c = site_aegis.config()
        c['endpoints']['quick'] = 'epquick1'
        site_aegis._write('aegis.json', c)
        self.runpod.warm = 0
        code, _, d = self.chat(key)
        self.assertEqual(code, 200)
        self.assertIn('while Kimi K3 wakes up', d['served_by'])
        woke = [b for m, u, b in self.runpod.calls if u.endswith('/v2/ephaeth1/run')]
        self.assertEqual(woke[-1]['input'], {'do': 'peachytime', 'hold': site_aegis.HOLD})    # woken, and kept awake a little
        with mock.patch.object(site_aegis, 'K3_WAIT', 0):
            self.runpod.k3 = ['IN_QUEUE']
            self.assertEqual(self.chat(key, quick=False)[0], 202)          # asked not to: it waits for Kimi K3

    def test_peachytime_wakes_kimi_k3_ahead_once_and_minds_the_budget(self):
        self.set_up_admin()
        self.sign_in()
        key, _ = self.member(models=['phaethon-aegis', 'phaethon-code-aegis'])
        only, _ = self.member(name='Only Code', models=['phaethon-code-aegis'])
        wake = lambda body, who=key: self.post('/aegis/v1/peachytime', body, cookie='', origin=None, x=False, auth=who)
        code, _, d = wake({'model': 'all'})
        self.assertEqual(code, 200, d)
        self.assertEqual(d['models']['phaethon-aegis']['state'], 'woken')
        self.assertEqual(d['models']['phaethon-code-aegis']['state'], 'woken')
        runs = [(u, b) for m, u, b in self.runpod.calls if u.endswith('/run')]
        self.assertEqual(len({u for u, _ in runs}), len(runs))                    # each worker woken once
        self.assertEqual(runs[0][1]['input'], {'do': 'peachytime', 'hold': site_aegis.HOLD})
        self.assertEqual(wake({})[2]['models']['phaethon-aegis']['state'], 'waking')   # a wake on its way: not another
        self.assertEqual(len([1 for m, u, b in self.runpod.calls if u.endswith('/run')]), len(runs))
        self.assertEqual(wake({'model': 'phaethon-aegis'}, who=only)[0], 403)        # only what you're allowed
        self.assertEqual(wake({'hold': 'long'})[0], 400)
        self.assertEqual(self.post('/aegis/v1/peachytime', {}, cookie='', origin=None, x=False, auth='aeg_nope')[0], 404)
        # a finished wake counts in the month's spending (a held worker is billed like a working one)
        self.runpod.wake_status = {'status': 'COMPLETED', 'executionTime': 300000, 'delayTime': 90000}
        with mock.patch('time.time', return_value=time.time() + 120):
            self.assertEqual(self.get(self.a('state'))[0], 200)
        self.assertAlmostEqual(site_aegis.spend(), len(runs) * (300 + 90 + site_aegis.K3_IDLE) / 3600 * site_aegis.K3_RATE, places=3)
        # the budget used up: no more wakes
        c = site_aegis.config()
        c['k3'] = {'rate': site_aegis.K3_RATE, 'cap': 1.0}
        site_aegis._write('aegis.json', c)
        with mock.patch('time.time', return_value=time.time() + 600):
            self.assertEqual(wake({})[2]['models']['phaethon-aegis']['state'], 'skipped')

    def test_the_owner_keeps_kimi_k3_awake_for_a_while(self):
        self.set_up_admin()
        self.sign_in()
        code, _, d = self.post(self.a('wake'), {'which': 'phaethon', 'minutes': 30})
        self.assertEqual(code, 200, d)
        self.assertAlmostEqual(d['about'], round(0.5 * site_aegis.K3_RATE, 2))
        run = [b for m, u, b in self.runpod.calls if u.endswith('/run')][-1]
        self.assertEqual(run['input'], {'do': 'peachytime', 'hold': 1800})
        self.assertEqual(run['policy']['executionTimeout'], (1800 + 3600) * 1000)
        self.assertEqual(self.get(self.a('state'))[0], 200)
        state = json.loads(self.get(self.a('state'))[2])
        self.assertEqual(state['k3']['wakes']['phaethon']['hold'], 1800)
        c = site_aegis.config()
        c['k3'] = {'rate': site_aegis.K3_RATE, 'cap': 20.0}
        site_aegis._write('aegis.json', c)
        code, _, d = self.post(self.a('wake'), {'which': 'phaethon', 'minutes': 240})       # about $345: past the limit
        self.assertEqual(code, 409)
        self.assertIn('past this month', d['error'])
        self.assertEqual(self.post(self.a('wake'), {'which': 'phaethon', 'minutes': 'x'})[0], 400)

    def test_the_monthly_cap_stops_kimi_k3(self):
        self.set_up_admin()
        self.sign_in()
        key, _ = self.member()
        c = site_aegis.config()
        c['k3'] = {'rate': 43.16, 'cap': 2.0}
        site_aegis._write('aegis.json', c)
        u = site_aegis._read('usage.json', {})
        u['_spend'] = {site_aegis._month(time.time()): 2.5}
        site_aegis._write('usage.json', u)
        code, _, d = self.chat(key)
        self.assertEqual(code, 503)
        self.assertIn('budget is used up', d['error'])
        self.assertEqual(self.runpod.k3_jobs, 0)
        state = json.loads(self.get(self.a('state'))[2])
        self.assertEqual((state['k3']['spend'], state['k3']['cap']), (2.5, 2.0))

    def test_passkeys_change_only_with_a_fresh_sign_in(self):
        self.set_up_admin()
        self.sign_in()
        # an hour-old... well, six-minute-old sign-in isn't fresh enough
        with site_aegis._locked():
            c = site_aegis.config()
            for s in c['sessions'].values():
                s['fresh'] -= site_aegis.FRESH + 60
            site_aegis._write('aegis.json', c)
        code, _, d = self.post(self.a('passkeys/start'), {})
        self.assertEqual(code, 403)
        self.assertTrue(d['fresh'])
        self.sign_in()
        phone = Passkey()
        code, _, d = self.post(self.a('passkeys/start'), {})
        self.assertEqual(code, 200)
        self.assertEqual([x['id'] for x in d['options']['excludeCredentials']], [b64u(self.pk.id)])
        self.assertEqual(self.post(self.a('passkeys/finish'), {'name': 'phone', 'credential': phone.create(d['options'])})[0], 200)
        self.assertEqual(len(site_aegis.config()['passkeys']), 2)
        self.sign_in(phone)                                                       # the new one signs in
        self.assertEqual(self.post(self.a('passkeys/remove'), {'id': 'short'})[0], 404)
        self.assertEqual(self.post(self.a('passkeys/remove'), {'id': b64u(self.pk.id)[:10]})[0], 200)
        self.assertEqual(self.post(self.a('passkeys/remove'), {'id': b64u(phone.id)[:10]})[0], 409)   # never the last one
        code, _, d = self.post(self.a('login/password'), {'password': self.password})
        self.assertEqual(self.post(self.a('login/passkey'), {'step': d['step'], 'credential': self.pk.get(d['options'])})[0], 403)  # removed

    def test_runpod_trouble_is_explained_and_the_key_never_shows(self):
        self.rp.stop()
        try:
            cfg = {'runpod_key': 'rp_secret_key'}
            with mock.patch('urllib.request.urlopen', side_effect=OSError('Tunnel connection failed: 403 Forbidden')):
                code, out = site_aegis.runpod(cfg, 'GET', site_aegis.API % 'x' + '/health')
            self.assertEqual(code, 0)
            self.assertIn('api.runpod.ai', out['error'])
            self.assertNotIn('rp_secret_key', json.dumps(out))
        finally:
            self.rp.start()


if __name__ == '__main__':
    unittest.main()
