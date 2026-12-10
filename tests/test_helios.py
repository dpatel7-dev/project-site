"""Helios on the website: email sign-in, keys (made once, kept as hashes), the app's files, and the gateway to the
Nyx models on RunPod, with each account's daily limit, everyone's, and the monthly spending cap.

    python3 -m unittest discover tests

RunPod and the email are pretend (nothing leaves this computer).
"""
import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_site import call  # noqa: E402  (sets up the site's folders for testing, then imports it)

import site_aegis  # noqa: E402
import site_forge  # noqa: E402
import site_helios  # noqa: E402

APP = {'HTTP_X_HELIOS': 'app'}


class PretendRunPod:
    """Answers like RunPod's API for the Nyx endpoints, and remembers what it was asked."""

    def __init__(self):
        self.calls, self.jobs, self.warm = [], 0, 0
        self.chat = ['IN_QUEUE', 'COMPLETED']          # what a chat job says each time it's looked at

    def __call__(self, cfg, method, url, body=None, timeout=60):
        assert cfg['runpod_key'] == 'rp_helios_key'
        self.calls.append((method, url, body))
        if url.endswith('/health'):
            return 200, {'workers': {'idle': self.warm, 'initializing': 0}, 'jobs': {}}
        if url.endswith('/run'):
            self.jobs += 1
            kind = 'chat' if 'messages' in body['input'] else body['input'].get('do', 'x')
            return 200, {'id': '%s-job-%04d' % (kind, self.jobs), 'status': 'IN_QUEUE'}
        if '/status/chat-job-' in url:
            st = self.chat.pop(0) if len(self.chat) > 1 else self.chat[0]
            out = {'id': url.rsplit('/', 1)[1], 'status': st, 'executionTime': 3600000, 'delayTime': 1000}
            if st == 'COMPLETED':
                out['output'] = {'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': 'Hello from Phaethon-Nyx.'}}], 'model': 'x'}
            return 200, out
        if '/status/' in url:
            return 200, {'id': url.rsplit('/', 1)[1], 'status': 'COMPLETED', 'executionTime': 2000, 'output': {'text': 'Planned by Orion.'}}
        return 404, {'error': 'no'}


class Helios(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix='helios-test-')
        self.env = mock.patch.dict(os.environ, {'HELIOS_HOME': self.home, 'AEGIS_HOME': os.path.join(self.home, 'aegis')})
        self.env.start()
        self.runpod = PretendRunPod()
        self.patches = [mock.patch.object(site_aegis, 'runpod', self.runpod), mock.patch.object(site_forge, 'mail_on', lambda: True),
                        mock.patch.object(site_forge, 'send_mail', self.mail), mock.patch.object(site_helios, 'WAIT', 0),
                        mock.patch('time.sleep', lambda s: None)]
        for p in self.patches:
            p.start()
        self.sent = []
        self.cookie = ''
        site_helios._write('helios.json', {'runpod_key': 'rp_helios_key', 'endpoints': {'phaethon': 'eppha', 'code': 'epcode', 'hyperion': 'ephyp'},
                                           'kinds': {'phaethon': 'llm', 'code': 'llm'}})

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.env.stop()
        shutil.rmtree(self.home, ignore_errors=True)

    # ── helpers ──
    def mail(self, to, subject, text, sender=None):
        self.sent.append({'to': to, 'subject': subject, 'text': text, 'sender': sender})
        return True

    def api(self, path, body=None, method=None, headers=None, ip='10.0.0.1'):
        h = dict(APP, REMOTE_ADDR=ip)
        if self.cookie:
            h['HTTP_COOKIE'] = 'helios=' + self.cookie
        h.update(headers or {})
        data = json.dumps(body).encode() if body is not None else b''
        code, hdrs, out = call(path, method or ('POST' if body is not None else 'GET'), data, headers=h)
        return code, hdrs, json.loads(out or b'{}')

    def sign_in(self, addr='Dhruv@Example.com', ip='10.0.0.1'):
        code, _, got = self.api('/helios/api/signin', {'email': addr}, ip=ip)
        self.assertEqual(code, 200, got)
        digits = re.search(r'\b(\d{6})\b', self.sent[-1]['text']).group(1)
        code, hdrs, got = self.api('/helios/api/verify', {'id': got['id'], 'code': digits}, ip=ip)
        self.assertEqual(code, 200, got)
        self.cookie = re.search(r'helios=([^;]+)', hdrs['Set-Cookie']).group(1)
        return got

    def key(self):
        code, _, got = self.api('/helios/api/key', {})
        self.assertEqual(code, 200, got)
        return got['key']

    def with_key(self, key, path, body=None, method=None):
        saved, self.cookie = self.cookie, ''
        try:
            return self.api(path, body, method, headers={'HTTP_AUTHORIZATION': 'Bearer ' + key, 'HTTP_X_HELIOS': ''})
        finally:
            self.cookie = saved

    # ── signing in ──
    def test_a_code_by_email_signs_you_in_and_makes_the_account_once(self):
        got = self.sign_in()
        self.assertTrue(got['new'])
        self.assertEqual(got['shown'], 'd•••@example.com')
        self.assertEqual(self.sent[0]['sender'], 'Helios')
        self.assertIn('Your Helios code', self.sent[0]['subject'])
        got = self.sign_in('dhruv@example.com ')                       # (the same address, however it's typed)
        self.assertFalse(got['new'])
        self.assertEqual(len(site_helios._read('accounts.json', {})), 1)

    def test_the_address_itself_is_not_kept(self):
        self.sign_in()
        for name in os.listdir(self.home):
            if os.path.isfile(os.path.join(self.home, name)):
                with open(os.path.join(self.home, name), encoding='utf-8', errors='replace') as f:
                    self.assertNotIn('dhruv', f.read().lower(), name)            # (only the masked d•••@example.com)
        self.assertEqual(site_helios._read('pending.json', {}), {})     # (the code was used: nothing waiting)

    def test_wrong_codes_run_out(self):
        code, _, got = self.api('/helios/api/signin', {'email': 'a@b.co'})
        pid = got['id']
        for left in (4, 3, 2, 1):
            code, _, bad = self.api('/helios/api/verify', {'id': pid, 'code': '000000' if '000000' not in self.sent[-1]['text'] else '111111'})
            self.assertEqual(code, 403)
            self.assertIn('%d more' % left, bad['error'])
        self.api('/helios/api/verify', {'id': pid, 'code': '000001'})
        digits = re.search(r'\b(\d{6})\b', self.sent[-1]['text']).group(1)
        code, _, got = self.api('/helios/api/verify', {'id': pid, 'code': digits})
        self.assertEqual(code, 404)                                     # five wrong tries: that sign-in is gone

    def test_codes_are_rate_limited(self):
        for _ in range(site_helios.CODES_PER_MAIL):
            self.assertEqual(self.api('/helios/api/signin', {'email': 'same@b.co'}, ip='10.9.9.%d' % len(self.sent))[0], 200)
        code, _, got = self.api('/helios/api/signin', {'email': 'same@b.co'}, ip='10.9.8.1')
        self.assertEqual(code, 429)
        for i in range(site_helios.CODES_PER_IP):
            self.api('/helios/api/signin', {'email': 'p%d@b.co' % i}, ip='10.7.7.7')
        self.assertEqual(self.api('/helios/api/signin', {'email': 'q@b.co'}, ip='10.7.7.7')[0], 429)

    def test_only_the_app_can_sign_in_or_use_the_cookie(self):
        code, _, _ = self.api('/helios/api/signin', {'email': 'a@b.co'}, headers={'HTTP_X_HELIOS': ''})
        self.assertEqual(code, 403)
        code, _, _ = self.api('/helios/api/signin', {'email': 'a@b.co'}, headers={'HTTP_ORIGIN': 'https://evil.example'})
        self.assertEqual(code, 403)
        self.sign_in()
        self.assertEqual(self.api('/helios/v1/me')[0], 200)
        self.assertEqual(self.api('/helios/v1/me', headers={'HTTP_X_HELIOS': ''})[0], 401)       # another website's request
        self.assertEqual(self.api('/helios/v1/me', headers={'HTTP_ORIGIN': 'https://evil.example'})[0], 401)

    def test_bad_addresses_and_no_email(self):
        self.assertEqual(self.api('/helios/api/signin', {'email': 'not an address'})[0], 400)
        with mock.patch.object(site_forge, 'mail_on', lambda: False):
            code, _, got = self.api('/helios/api/signin', {'email': 'a@b.co'})
        self.assertEqual(code, 503)

    # ── keys ──
    def test_a_key_is_shown_once_kept_as_a_hash_and_replaced_by_the_next(self):
        self.sign_in()
        k1 = self.key()
        self.assertRegex(k1, r'^hel_[a-z0-9]{8}_[A-Za-z0-9_-]{43}$')
        with open(os.path.join(self.home, 'accounts.json')) as f:
            self.assertNotIn(k1, f.read())
        code, _, me = self.with_key(k1, '/helios/v1/me')
        self.assertEqual(code, 200)
        self.assertEqual(me['how'], 'key')
        k2 = self.key()
        self.assertEqual(self.with_key(k1, '/helios/v1/me')[0], 401)          # the old one stopped
        self.assertEqual(self.with_key(k2, '/helios/v1/me')[0], 200)
        code, _, me = self.api('/helios/v1/me')
        self.assertEqual(me['key']['start'], k2[:13] + '…')

    def test_a_key_made_on_the_backup_says_the_whole_login_line(self):
        self.sign_in()
        self.assertEqual(self.api('/helios/api/key', {})[2]['login'], 'helios login')                 # the main website: just that
        self.assertEqual(self.api('/helios/v1/me')[2]['copy'], 'main')
        backup = {'HTTP_HOST': 'dhruvbackup.pythonanywhere.com', 'HTTP_X_FORWARDED_PROTO': 'https', 'djp7.copy': 'backup'}
        code, _, got = self.api('/helios/api/key', {}, headers=backup)
        self.assertEqual(code, 200, got)
        self.assertEqual((got['login'], got['copy'], got['site']),
                         ('helios login https://dhruvbackup.pythonanywhere.com', 'backup', 'https://dhruvbackup.pythonanywhere.com'))
        self.assertIn('helios login https://dhruvbackup.pythonanywhere.com', got['note'])
        me = self.api('/helios/v1/me', headers=backup)[2]
        self.assertEqual((me['copy'], me['login'], me['site']), ('backup', got['login'], got['site']))
        # a made-up Host can't put anything odd in the line
        odd = dict(backup, HTTP_HOST='evil.example/<script>')
        self.assertEqual(self.api('/helios/api/key', {}, headers=odd)[2]['login'], 'helios login')

    def test_wrong_keys_are_counted(self):
        bad = 'hel_abcdefgh_' + 'x' * 43
        for _ in range(site_helios.BAD_KEYS):
            self.assertEqual(self.with_key(bad, '/helios/v1/me')[0], 401)
        self.assertEqual(self.with_key(bad, '/helios/v1/me')[0], 429)

    def test_an_account_can_be_forgotten(self):
        self.sign_in()
        k = self.key()
        self.assertEqual(self.api('/helios/api/forget', {})[0], 200)
        self.assertEqual(site_helios._read('accounts.json', {}), {})
        self.assertEqual(self.with_key(k, '/helios/v1/me')[0], 401)
        self.assertEqual(self.api('/helios/v1/me')[0], 401)

    def test_signing_out_ends_the_cookie(self):
        self.sign_in()
        self.assertEqual(self.api('/helios/api/signout', {})[0], 200)
        self.assertEqual(self.api('/helios/v1/me')[0], 401)

    # ── the gateway ──
    def test_me_and_the_models(self):
        self.sign_in()
        code, _, me = self.api('/helios/v1/me')
        self.assertEqual((me['host'], me['today'], me['per_day'], me['open']), ('web', 0, 100, True))
        self.assertEqual([m['id'] for m in me['models']], ['phaethon-nyx', 'phaethon-code-nyx', 'hyperion-nyx'])
        self.assertEqual({m['kind'] for m in me['models']}, {'chat', 'run'})
        self.assertNotIn('rp_helios_key', json.dumps(me))
        site_helios._write('helios.json', dict(site_helios.config(), endpoints={'phaethon': 'eppha'}))
        self.assertEqual([m['id'] for m in self.api('/helios/v1/models')[2]['data']], ['phaethon-nyx'])

    def test_a_chat_waits_for_its_job_then_answers(self):
        self.sign_in()
        code, hdrs, got = self.api('/helios/v1/chat/completions', {'model': 'phaethon-nyx', 'messages': [{'role': 'user', 'content': 'hi'}], 'max_tokens': 99999})
        self.assertEqual(code, 202)
        self.assertEqual(got['object'], 'chat.completion.job')
        self.assertTrue(got['warming'])
        sent = [b for m, u, b in self.runpod.calls if u.endswith('/run')][0]
        self.assertEqual(sent['input']['max_tokens'], site_helios.MAX_TOKENS)
        code, _, got = self.api('/helios/v1/chat/jobs/' + got['id'])
        self.assertEqual(code, 200)
        self.assertEqual(got['choices'][0]['message']['content'], 'Hello from Phaethon-Nyx.')
        self.assertEqual(got['model'], 'phaethon-nyx')
        self.assertEqual(self.api('/helios/v1/me')[2]['today'], 1)
        self.assertAlmostEqual(site_helios.spend(__import__('time').time()), 1.99, places=2)     # an hour of its GPU

    def test_nobody_reads_anothers_jobs(self):
        self.sign_in()
        _, _, got = self.api('/helios/v1/chat/completions', {'model': 'phaethon-nyx', 'messages': [{'role': 'user', 'content': 'hi'}]})
        jid = got['id']
        self.cookie = ''
        self.sign_in('someone@else.org')
        self.assertEqual(self.api('/helios/v1/chat/jobs/' + jid)[0], 404)

    def test_the_daily_limits_and_the_monthly_cap(self):
        self.sign_in()
        site_helios._write('helios.json', dict(site_helios.config(), limits={'per_day': 2, 'all_per_day': 1000, 'month_cap': 30}))
        ask = {'model': 'phaethon-nyx', 'messages': [{'role': 'user', 'content': 'hi'}]}
        self.runpod.chat = ['COMPLETED']
        self.assertEqual(self.api('/helios/v1/chat/completions', ask)[0], 200)
        self.assertEqual(self.api('/helios/v1/chat/completions', ask)[0], 200)
        code, _, got = self.api('/helios/v1/chat/completions', ask)
        self.assertEqual((code, got['limit']), (429, 'you'))
        site_helios._write('helios.json', dict(site_helios.config(), limits={'per_day': 50, 'all_per_day': 2, 'month_cap': 30}))
        code, _, got = self.api('/helios/v1/chat/completions', ask)
        self.assertEqual((code, got['limit']), (429, 'everyone'))
        site_helios._write('helios.json', dict(site_helios.config(), limits={'per_day': 50, 'all_per_day': 50, 'month_cap': 1.0}))
        code, _, got = self.api('/helios/v1/chat/completions', ask)
        self.assertEqual((code, got['limit']), (503, 'month'))           # two hours of GPU already: over $1
        code, _, got = self.api('/helios/v1/peachytime', {'model': 'all'})
        self.assertEqual(got['models']['phaethon-nyx']['state'], 'skipped')

    def test_runs_go_to_nyx_and_asking_for_the_tools_is_free(self):
        self.sign_in()
        code, _, got = self.api('/helios/v1/run', {'input': {'do': 'tools', 'line': 'aegis'}})
        self.assertEqual(code, 200)
        self.assertEqual(got['output'], {'text': 'Planned by Orion.'})
        sent = [b for m, u, b in self.runpod.calls if u.endswith('/run')][0]
        self.assertEqual(sent['input']['line'], 'nyx')                    # (never another line)
        self.assertEqual(self.api('/helios/v1/me')[2]['today'], 0)
        code, _, got = self.api('/helios/v1/run', {'input': {'do': 'tool', 'name': 'plan_jobs', 'args': {}}})
        self.assertEqual(self.api('/helios/v1/me')[2]['today'], 1)
        self.assertEqual(self.api('/helios/v1/status/' + got['id'])[0], 200)
        self.assertEqual(self.api('/helios/v1/status/nobody-s-job-1234')[0], 404)

    def test_peachytime_wakes_only_whats_asleep(self):
        self.sign_in()
        code, _, got = self.api('/helios/v1/peachytime', {'model': 'all'})
        self.assertEqual({v['state'] for v in got['models'].values()}, {'waking'})
        wakes = [b for m, u, b in self.runpod.calls if u.endswith('/run')]
        self.assertEqual(len(wakes), 3)
        self.assertEqual(wakes[0]['input'], {'do': 'peachytime', 'hold': 0})          # (free use never holds a GPU awake)
        code, _, got = self.api('/helios/v1/peachytime', {'model': 'all'})
        self.assertEqual(len([1 for m, u, b in self.runpod.calls if u.endswith('/run')]), 3)   # not again so soon

    def test_an_enterprise_key_goes_to_the_enterprise_gateway(self):
        seen = []
        with mock.patch.object(site_aegis, 'route', lambda env, sr, path, method: seen.append(path) or site_aegis._missing(sr)):
            code, _, _ = self.api('/helios/v1/chat/completions', {'model': 'x'}, headers={'HTTP_AUTHORIZATION': 'Bearer aeg_abcdefgh_' + 'y' * 43})
        self.assertEqual(seen, ['/aegis/v1/chat/completions'])
        self.assertEqual(code, 404)

    def test_not_set_up(self):
        site_helios._write('helios.json', {})
        self.sign_in()
        code, _, me = self.api('/helios/v1/me')
        self.assertEqual((code, me['open'], me['models']), (200, False, []))
        self.assertEqual(self.api('/helios/v1/chat/completions', {'messages': []})[0], 503)

    # ── the app's files ──
    def test_the_app_is_served_with_a_strict_policy(self):
        code, hdrs, body = call('/helios/app/', headers={'HTTP_ACCEPT': 'application/json'})
        self.assertEqual(code, 200)
        self.assertIn('<html lang="en" data-host="web">', body.decode())
        self.assertIn("script-src 'self'", hdrs['Content-Security-Policy'])
        self.assertEqual(hdrs['X-Frame-Options'], 'DENY')
        for name in ('app.js', 'app.css', 'space.js', 'md.js', 'sol.svg'):
            code, hdrs, body = call('/helios/app/' + name)
            self.assertEqual(code, 200, name)
            self.assertTrue(body)
        self.assertEqual(call('/helios/app/../site_helios.py')[0], 404)
        self.assertEqual(call('/helios/app/%2e%2e%2fsite_app.py')[0], 404)
        code, hdrs, _ = call('/helios/key')
        self.assertEqual((code, hdrs['Location']), (302, '/helios/app#key'))

    def test_the_app_never_names_the_enterprise_line(self):
        for name in os.listdir(site_helios.APP_DIR):
            with open(os.path.join(site_helios.APP_DIR, name), encoding='utf-8') as f:
                self.assertNotIn('aegis', f.read().lower().replace('/aegis/v1', ''), name)

    # ── the console ──
    def test_setup_never_prints_the_key(self):
        site_helios._write('helios.json', {})
        out = io.StringIO()
        answers = iter(['ephaeth', 'llm', 'epcode', 'vllm', 'ephyp', '120', '4000', '25'])
        with mock.patch('builtins.input', side_effect=lambda *a: next(answers, '')), mock.patch('getpass.getpass', return_value='rp_helios_key'), \
                contextlib.redirect_stdout(out):
            site_helios.main(['setup'])
            site_helios.main(['show'])
        cfg = site_helios.config()
        self.assertEqual(cfg['endpoints'], {'phaethon': 'ephaeth', 'code': 'epcode', 'hyperion': 'ephyp'})
        self.assertEqual(cfg['kinds'], {'phaethon': 'llm', 'code': 'vllm'})
        self.assertEqual(cfg['limits'], {'per_day': 120, 'all_per_day': 4000, 'month_cap': 25.0})
        self.assertNotIn('rp_helios_key', out.getvalue())

    def test_turning_an_account_off(self):
        self.sign_in()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(site_helios.main(['off', 'dhruv@example.com']), 0)
        self.assertEqual(self.api('/helios/v1/me')[0], 403)
        with contextlib.redirect_stdout(out):
            site_helios.main(['on', 'dhruv@example.com'])
            site_helios.main(['limit', 'dhruv@example.com', '7'])
        self.assertEqual(self.api('/helios/v1/me')[2]['per_day'], 7)


if __name__ == '__main__':
    unittest.main()
