"""Helios on the website: Sign in with GitHub, keys (made once, kept as hashes), the app's files, and the gateway to
the Nyx models on RunPod, with each account's daily limit, everyone's, and the monthly spending cap.

    python3 -m unittest discover tests

RunPod and GitHub are pretend (nothing leaves this computer).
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
            inp = body['input']
            if 'openai_route' in inp:                      # RunPod's vLLM worker: its OpenAI route, as a job
                kind = 'wake' if inp['openai_input'].get('max_tokens') == 1 else 'vchat'
            else:
                kind = 'chat' if 'messages' in inp else inp.get('do', 'x')
            return 200, {'id': '%s-job-%04d' % (kind, self.jobs), 'status': 'IN_QUEUE'}
        if '/status/chat-job-' in url or '/status/vchat-job-' in url:
            st = self.chat.pop(0) if len(self.chat) > 1 else self.chat[0]
            out = {'id': url.rsplit('/', 1)[1], 'status': st, 'executionTime': 3600000, 'delayTime': 1000}
            if st == 'COMPLETED':
                out['output'] = {'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': 'Hello from Phaethon-Nyx.'}}], 'model': 'x'}
                if '/vchat-' in url:                       # (the vLLM worker hands back a list)
                    out['output'] = [out['output']]
            return 200, out
        if '/status/' in url:
            return 200, {'id': url.rsplit('/', 1)[1], 'status': 'COMPLETED', 'executionTime': 2000, 'output': {'text': 'Planned by Orion.'}}
        return 404, {'error': 'no'}


class PretendGitHub:
    """Answers like GitHub's OAuth for the website's app (id gh_app, secret gh_secret), and remembers what it was asked.
    people: the code GitHub hands back -> the GitHub account that pressed Authorize."""

    def __init__(self):
        self.calls, self.people, self.tokens, self.down = [], {}, {}, False

    def __call__(self, method, url, form=None, token=None, basic=None, body=None, timeout=20):
        self.calls.append({'method': method, 'url': url, 'form': form, 'token': token, 'basic': basic, 'body': body})
        if self.down:
            return 0, {}
        if url.endswith('/login/oauth/access_token'):
            if (form or {}).get('client_id') != 'gh_app' or form.get('client_secret') != 'gh_secret':
                return 200, {'error': 'incorrect_client_credentials'}
            who = self.people.pop(form.get('code'), None)
            if not who:
                return 200, {'error': 'bad_verification_code'}
            tok = 'gho_' + 'T' * 36 + str(len(self.tokens))
            self.tokens[tok] = who
            return 200, {'access_token': tok, 'token_type': 'bearer', 'scope': ''}
        if url.endswith('/user'):
            who = self.tokens.get(token)
            return (200, {'id': who[0], 'login': who[1], 'email': 'secret@example.com'}) if who else (401, {})
        if method == 'DELETE' and '/applications/gh_app/token' in url:
            self.tokens.pop((body or {}).get('access_token'), None)
            return 204, {}
        return 404, {}


class Helios(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix='helios-test-')
        self.env = mock.patch.dict(os.environ, {'HELIOS_HOME': self.home, 'AEGIS_HOME': os.path.join(self.home, 'aegis')})
        self.env.start()
        self.runpod = PretendRunPod()
        self.gh = PretendGitHub()
        self.patches = [mock.patch.object(site_aegis, 'runpod', self.runpod), mock.patch.object(site_helios, 'github', self.gh),
                        mock.patch.object(site_helios, 'WAIT', 0), mock.patch('time.sleep', lambda s: None)]
        for p in self.patches:
            p.start()
        self.cookie = ''
        site_helios._write('helios.json', {'runpod_key': 'rp_helios_key', 'endpoints': {'phaethon': 'eppha', 'code': 'epcode', 'hyperion': 'ephyp'},
                                           'kinds': {'phaethon': 'llm', 'code': 'llm'}, 'github': {'id': 'gh_app', 'secret': 'gh_secret'}})

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.env.stop()
        shutil.rmtree(self.home, ignore_errors=True)

    # ── helpers ──
    def api(self, path, body=None, method=None, headers=None, ip='10.0.0.1'):
        h = dict(APP, REMOTE_ADDR=ip)
        if self.cookie:
            h['HTTP_COOKIE'] = 'helios=' + self.cookie
        h.update(headers or {})
        data = json.dumps(body).encode() if body is not None else b''
        code, hdrs, out = call(path, method or ('POST' if body is not None else 'GET'), data, headers=h)
        return code, hdrs, json.loads(out or b'{}')

    def page(self, path, cookie='', ip='10.0.0.1', host=None):
        """A browser going to an address (not the app's own request): (status, headers)."""
        h = {'REMOTE_ADDR': ip, 'HTTP_COOKIE': cookie}
        code, hdrs, _ = call(path, 'GET', b'', **({'host': host} if host else {}), headers=h)
        return code, hdrs

    def start(self, nxt='', ip='10.0.0.1'):
        """Press Sign in with GitHub: (where it goes, the state it carries, this browser's half)."""
        code, hdrs = self.page('/helios/github' + ('?next=' + nxt if nxt else ''), ip=ip)
        self.assertEqual(code, 302)
        state = re.search(r'[?&]state=([^&]+)', hdrs['Location'])
        half = re.search(r'helios_gh=([^;]*)', hdrs.get('Set-Cookie', ''))
        return hdrs['Location'], state.group(1) if state else None, half.group(1) if half else None

    def back(self, state, half, code='ghcode', ip='10.0.0.1', extra=''):
        """GitHub sends the browser back: (status, where to, the Helios cookie or None)."""
        q = 'code=%s&state=%s%s' % (code, state, extra)
        st, hdrs = self.page(site_helios.BACK + '?' + q, cookie='helios_gh=%s' % half if half else '', ip=ip)
        got = re.search(r'(?:^|, )helios=([^;]+)', hdrs.get('Set-Cookie', ''))
        return st, hdrs.get('Location'), got.group(1) if got and got.group(1) else None

    def sign_in(self, login='Dhruv', gid=4242, ip='10.0.0.1', nxt=''):
        self.gh.people['ghcode'] = (gid, login)
        _, state, half = self.start(nxt, ip=ip)
        st, where, cookie = self.back(state, half, ip=ip)
        self.assertEqual(st, 302)
        self.assertTrue(cookie, where)
        self.cookie = cookie
        return where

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

    # ── signing in with GitHub ──
    def test_github_signs_you_in_and_makes_the_account_once(self):
        where, state, half = self.start()
        self.assertTrue(where.startswith('https://github.com/login/oauth/authorize?'))
        self.assertIn('client_id=gh_app', where)
        self.assertIn('redirect_uri=https%3A%2F%2Fdjp7.pythonanywhere.com%2Fhelios%2Fgithub%2Fback', where)   # (https, though its WSGI says http)
        self.assertIn('scope=&', where + '&')                                    # nothing but who they are
        self.assertEqual(half, state)
        self.gh.people['ghcode'] = (4242, 'Dhruv')
        st, back, cookie = self.back(state, half)
        self.assertEqual((st, back), (302, '/helios/app/'))
        self.cookie = cookie
        me = self.api('/helios/v1/me')[2]
        self.assertEqual(me['who']['shown'], '@Dhruv')
        self.sign_in('Dhruv', 4242)                                              # again: the same account
        self.assertEqual(len(site_helios._read('accounts.json', {})), 1)
        self.sign_in('someone', 7)                                                # another GitHub account: another
        self.assertEqual(len(site_helios._read('accounts.json', {})), 2)

    def test_renaming_on_github_keeps_the_account(self):
        self.sign_in('Dhruv', 4242)
        k = self.key()
        self.sign_in('dhruv-renamed', 4242)
        self.assertEqual(self.api('/helios/v1/me')[2]['who']['shown'], '@dhruv-renamed')
        self.assertEqual(self.with_key(k, '/helios/v1/me')[0], 200)

    def test_githubs_token_and_number_are_never_kept(self):
        self.sign_in('Dhruv', 4242)
        tokens = [c['token'] for c in self.gh.calls if c['token']]
        self.assertTrue(tokens)
        revoked = [c for c in self.gh.calls if c['method'] == 'DELETE']
        self.assertEqual([c['body']['access_token'] for c in revoked], tokens)    # used once, and GitHub forgets it
        self.assertEqual(revoked[0]['basic'], ('gh_app', 'gh_secret'))
        self.assertEqual(self.gh.tokens, {})
        for name in os.listdir(self.home):
            if os.path.isfile(os.path.join(self.home, name)) and name != 'helios.json':
                with open(os.path.join(self.home, name), encoding='utf-8', errors='replace') as f:
                    text = f.read()
                self.assertNotIn('gho_', text, name)
                self.assertNotIn('4242', text, name)
                self.assertNotIn('secret@example.com', text, name)
        self.assertEqual(site_helios._read('github.json', {}), {})                 # (nothing left waiting)

    def test_coming_back_needs_the_same_browser_and_a_fresh_state(self):
        self.gh.people['ghcode'] = (4242, 'Dhruv')
        _, state, half = self.start()
        self.assertEqual(self.back(state, None)[1], '/helios/app/?signin=expired')                 # another browser
        self.assertEqual(self.back(state, ('y' if half[0] == 'x' else 'x') + half[1:])[1], '/helios/app/?signin=expired')   # someone else's
        self.assertEqual(self.back('made-up', 'made-up')[1], '/helios/app/?signin=expired')       # a state it never gave
        st, where, cookie = self.back(state, half)
        self.assertEqual(where, '/helios/app/')
        self.gh.people['ghcode'] = (4242, 'Dhruv')
        self.assertEqual(self.back(state, half)[1:], ('/helios/app/?signin=expired', None))       # each one works once
        _, state, half = self.start()
        with mock.patch('time.time', return_value=__import__('time').time() + 11 * 60):
            self.assertEqual(self.back(state, half)[1], '/helios/app/?signin=expired')            # ten minutes at most

    def test_cancel_on_github_and_github_being_down(self):
        _, state, half = self.start()
        self.assertEqual(self.back(state, half, extra='&error=access_denied')[1], '/helios/app/?signin=cancelled')
        _, state, half = self.start()
        self.assertEqual(self.back(state, half, code='wrong')[1], '/helios/app/?signin=failed')    # GitHub didn't know the code
        _, state, half = self.start()
        self.gh.down = True
        self.assertEqual(self.back(state, half)[1:], ('/helios/app/?signin=failed', None))

    def test_a_sign_in_from_the_key_page_comes_back_to_the_key(self):
        self.assertEqual(self.sign_in(nxt='key'), '/helios/app/#key')
        self.assertEqual(self.page('/helios/key')[1]['Location'], '/helios/app#key')

    def test_not_set_up_yet(self):
        site_helios._write('helios.json', dict(site_helios.config(), github={}))
        self.assertEqual(self.page('/helios/github')[1]['Location'], '/helios/app/?signin=unset')
        code, _, got = self.api('/helios/v1/me')
        self.assertEqual((code, got['signin'], got['github']), (401, True, False))

    def test_sign_ins_are_rate_limited(self):
        for _ in range(site_helios.STARTS_PER_IP):
            self.assertIn('github.com', self.page('/helios/github', ip='10.7.7.7')[1]['Location'])
        self.assertEqual(self.page('/helios/github', ip='10.7.7.7')[1]['Location'], '/helios/app/?signin=busy')
        self.assertIn('github.com', self.page('/helios/github', ip='10.7.7.8')[1]['Location'])

    def test_github_is_sent_back_to_the_https_address_and_the_token_swap_says_the_same(self):
        self.gh.people['ghcode'] = (4242, 'Dhruv')
        _, state, half = self.start()
        self.back(state, half)
        swap = [c for c in self.gh.calls if c['url'].endswith('/access_token')][-1]
        self.assertEqual(swap['form']['redirect_uri'], 'https://djp7.pythonanywhere.com/helios/github/back')
        code, hdrs = self.page('/helios/github', host='localhost:8000')                  # (not PythonAnywhere: as asked)
        self.assertIn('redirect_uri=http%3A%2F%2Flocalhost%3A8000', hdrs['Location'])

    # ── connecting a computer (helios login) ──
    def link(self, ip='10.0.0.9'):
        code, _, got = self.api('/helios/v1/link', {}, headers={'HTTP_X_HELIOS': ''}, ip=ip)
        self.assertEqual(code, 200, got)
        return got

    def collect(self, ticket):
        saved, self.cookie = self.cookie, ''
        try:
            return self.api('/helios/v1/link/' + ticket, headers={'HTTP_X_HELIOS': ''})
        finally:
            self.cookie = saved

    def test_connecting_a_computer_hands_it_a_key_once(self):
        got = self.link()
        self.assertRegex(got['code'], r'^[A-Z2-9]{4}-[A-Z2-9]{4}$')
        self.assertEqual(got['url'], 'https://djp7.pythonanywhere.com/helios/key?link=' + got['code'].replace('-', ''))
        self.assertEqual(self.collect(got['ticket'])[0], 202)                                # nobody's pressed Connect yet
        code, hdrs = self.page('/helios/key?link=' + got['code'].lower())
        self.assertEqual(hdrs['Location'], '/helios/app#link=' + got['code'].replace('-', ''))
        self.assertEqual(self.page('/helios/key?link=<script>')[1]['Location'], '/helios/app#key')
        self.sign_in()
        self.assertEqual(self.api('/helios/api/link', {'code': got['code'], 'ok': True})[0], 200)
        code, _, out = self.collect(got['ticket'])
        self.assertEqual(code, 200)
        self.assertEqual(out['who'], '@Dhruv')
        self.assertEqual(self.with_key(out['key'], '/helios/v1/me')[0], 200)               # it works
        self.assertEqual(self.collect(got['ticket'])[0], 404)                                # and only once
        for name in os.listdir(self.home):
            if os.path.isfile(os.path.join(self.home, name)):
                with open(os.path.join(self.home, name), encoding='utf-8') as f:
                    self.assertNotIn(out['key'], f.read(), name)                           # never kept, only its hash
        self.assertEqual(self.api('/helios/api/link', {'code': got['code'], 'ok': True})[0], 404)   # used

    def test_connecting_can_be_cancelled_and_runs_out(self):
        got = self.link()
        self.sign_in()
        self.assertEqual(self.api('/helios/api/link', {'code': got['code'], 'ok': False})[0], 200)
        self.assertEqual(self.collect(got['ticket'])[0], 403)
        got = self.link()
        with mock.patch('time.time', return_value=__import__('time').time() + 11 * 60):
            self.assertEqual(self.collect(got['ticket'])[0], 404)
            self.assertEqual(self.api('/helios/api/link', {'code': got['code'], 'ok': True})[0], 404)
        self.assertEqual(self.collect('not-a-ticket')[0], 404)
        self.assertEqual(self.api('/helios/api/link', {'code': 'nonsense', 'ok': True})[0], 404)

    def test_connecting_needs_the_signed_in_app_and_is_rate_limited(self):
        got = self.link()
        self.assertEqual(self.api('/helios/api/link', {'code': got['code'], 'ok': True})[0], 401)       # signed out
        self.sign_in()
        self.assertEqual(self.api('/helios/api/link', {'code': got['code'], 'ok': True}, headers={'HTTP_X_HELIOS': ''})[0], 403)
        self.assertEqual(self.collect(got['ticket'])[0], 202)
        for _ in range(site_helios.LINKS_PER_IP):
            self.link(ip='10.6.6.6')
        self.assertEqual(self.api('/helios/v1/link', {}, headers={'HTTP_X_HELIOS': ''}, ip='10.6.6.6')[0], 429)

    def test_the_old_email_sign_in_is_gone(self):
        for what in ('signin', 'verify', 'resend'):
            self.assertEqual(self.api('/helios/api/' + what, {'email': 'a@b.co'})[0], 401)

    def test_only_the_app_can_use_the_cookie(self):
        self.sign_in()
        self.assertEqual(self.api('/helios/v1/me')[0], 200)
        self.assertEqual(self.api('/helios/v1/me', headers={'HTTP_X_HELIOS': ''})[0], 401)       # another website's request
        self.assertEqual(self.api('/helios/v1/me', headers={'HTTP_ORIGIN': 'https://evil.example'})[0], 401)
        self.assertEqual(self.api('/helios/api/key', {}, headers={'HTTP_X_HELIOS': ''})[0], 403)

    def test_a_turned_off_account_cant_sign_in(self):
        self.sign_in('Dhruv', 4242)
        with contextlib.redirect_stdout(io.StringIO()):
            site_helios.main(['off', '@dhruv'])
        self.gh.people['ghcode'] = (4242, 'Dhruv')
        _, state, half = self.start()
        self.assertEqual(self.back(state, half)[1], '/helios/app/?signin=off')

    def test_github_setup_checks_the_app_and_never_prints_the_secret(self):
        out = io.StringIO()
        answers = iter(['https://djp7.pythonanywhere.com', 'gh_app'])
        with mock.patch('builtins.input', side_effect=lambda *a: next(answers, '')), \
                mock.patch('getpass.getpass', return_value='wrong_secret_wrong_secret'), contextlib.redirect_stdout(out):
            self.assertEqual(site_helios.main(['github']), 1)                    # GitHub doesn't know that pair
        answers = iter(['https://djp7.pythonanywhere.com', 'gh_app'])
        with mock.patch('builtins.input', side_effect=lambda *a: next(answers, '')), \
                mock.patch('getpass.getpass', return_value='gh_secret'), contextlib.redirect_stdout(out):
            site_helios._write('helios.json', dict(site_helios.config(), github={}))
            self.assertEqual(site_helios.main(['github']), 1)                    # (too short to be a secret)
        answers = iter(['https://djp7.pythonanywhere.com', 'gh_app'])
        with mock.patch('builtins.input', side_effect=lambda *a: next(answers, '')), \
                mock.patch('getpass.getpass', return_value='gh_secret_' + 'a' * 30), contextlib.redirect_stdout(out), \
                mock.patch.object(site_helios, 'github_check', lambda c, s: None):
            self.assertEqual(site_helios.main(['github']), 0)
            site_helios.main(['show'])
        self.assertEqual(site_helios.config()['github'], {'id': 'gh_app', 'secret': 'gh_secret_' + 'a' * 30, 'site': 'https://djp7.pythonanywhere.com'})
        self.assertIn('https://djp7.pythonanywhere.com/helios/github/back', out.getvalue())
        self.assertNotIn('gh_secret', out.getvalue())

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
        self.assertEqual([m['id'] for m in me['models']], ['phaethon-aether', 'phaethon-code-aether', 'hyperion-aether',
                                                           'phaethon-nyx', 'phaethon-code-nyx', 'hyperion-nyx'])     # (Aether first: the newest)
        self.assertEqual({m['kind'] for m in me['models']}, {'chat', 'run'})
        self.assertNotIn('rp_helios_key', json.dumps(me))
        site_helios._write('helios.json', dict(site_helios.config(), endpoints={'phaethon': 'eppha'}))
        self.assertEqual([m['id'] for m in self.api('/helios/v1/models')[2]['data']], ['phaethon-aether', 'phaethon-nyx'])  # (Aether's own endpoint joins by itself)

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
        self.assertEqual(self.api('/helios/v1/me')[2]['today'], 2)                             # (Phaethon-Nyx uses 2 credits)
        self.assertAlmostEqual(site_helios.spend(__import__('time').time()), 1.99, places=2)     # an hour of its GPU

    def test_a_thinking_chat_gets_room_to_answer(self):
        # with 1,500 words, Phaethon Code thought the whole time and came back blank (December 11)
        site_helios._write('helios.json', dict(site_helios.config(), kinds={'phaethon': 'vllm', 'code': 'vllm'}, served={'phaethon-code-nyx': 'phaethon-code'}))
        self.sign_in()
        self.runpod.chat = ['IN_QUEUE']
        self.api('/helios/v1/chat/completions', {'model': 'phaethon-code-nyx', 'messages': [{'role': 'user', 'content': 'hi'}],
                                                 'max_tokens': 99999, 'chat_template_kwargs': {'enable_thinking': True}})
        sent = [b for m, u, b in self.runpod.calls if u.endswith('/run')][-1]['input']['openai_input']
        self.assertEqual(sent['max_tokens'], site_helios.MAX_TOKENS_THINKING)
        self.assertGreater(site_helios.MAX_TOKENS_THINKING, site_helios.MAX_TOKENS)

    def test_a_vllm_chat_is_a_queued_job_too(self):
        site_helios._write('helios.json', dict(site_helios.config(), kinds={'phaethon': 'vllm', 'code': 'vllm'}, served={'phaethon-code-nyx': 'phaethon-code'}))
        self.sign_in()
        self.runpod.warm = 1                         # (RunPod says a worker is idle: it isn't trusted, and nothing is asked directly)
        self.runpod.chat = ['IN_QUEUE', 'IN_PROGRESS', 'COMPLETED']
        code, _, got = self.api('/helios/v1/chat/completions', {'model': 'phaethon-code-nyx', 'messages': [{'role': 'user', 'content': 'hi'}],
                                                                  'max_tokens': 99999, 'secret_extra': 1})
        self.assertEqual(code, 202, got)
        self.assertFalse(any(u.endswith('/openai/v1/chat/completions') or u.endswith('/health') for m, u, b in self.runpod.calls))
        sent = [b for m, u, b in self.runpod.calls if u.endswith('/run')][0]['input']
        self.assertEqual(sent['openai_route'], '/v1/chat/completions')
        self.assertEqual((sent['openai_input']['model'], sent['openai_input']['max_tokens'], sent['openai_input']['n']),
                         ('phaethon-code', site_helios.MAX_TOKENS, 1))
        self.assertNotIn('secret_extra', sent['openai_input'])
        self.assertEqual(self.api('/helios/v1/chat/jobs/' + got['id'])[0], 202)       # still working: come back
        code, _, got = self.api('/helios/v1/chat/jobs/' + got['id'])
        self.assertEqual(code, 200, got)
        self.assertEqual(got['choices'][0]['message']['content'], 'Hello from Phaethon-Nyx.')
        self.assertEqual(got['model'], 'phaethon-code-nyx')
        self.assertEqual(self.api('/helios/v1/me')[2]['today'], 5)                     # (the coder uses 5)
        # it just answered, so it's awake: a wake now sends nothing
        n = len(self.runpod.calls)
        self.assertEqual(self.api('/helios/v1/peachytime', {'model': 'phaethon-code-nyx'})[2]['models']['phaethon-code-nyx']['state'], 'awake')
        self.assertEqual(len(self.runpod.calls), n)
        # asleep a while later: a one-token job wakes it (through the OpenAI route, as the worker wants)
        w = site_helios._read('wakes.json', {})
        w['code']['warm'] -= 3600
        site_helios._write('wakes.json', w)
        self.assertEqual(self.api('/helios/v1/peachytime', {'model': 'phaethon-code-nyx'})[2]['models']['phaethon-code-nyx']['state'], 'waking')
        wake = [b for m, u, b in self.runpod.calls if u.endswith('/run')][-1]['input']
        self.assertEqual((wake['openai_input']['max_tokens'], wake['openai_input']['model']), (1, 'phaethon-code-aether'))   # (the endpoint's newest LoRA)

    def test_a_failed_job_says_so_plainly(self):
        self.sign_in()
        self.runpod.chat = ['IN_QUEUE', 'FAILED']
        code, _, got = self.api('/helios/v1/chat/completions', {'model': 'phaethon-nyx', 'messages': [{'role': 'user', 'content': 'hi'}]})
        self.assertEqual(code, 202)
        code, _, got = self.api('/helios/v1/chat/jobs/' + got['id'])
        self.assertEqual(code, 502)
        self.assertIn('failed', got['error'])

    def test_nobody_reads_anothers_jobs(self):
        self.sign_in()
        _, _, got = self.api('/helios/v1/chat/completions', {'model': 'phaethon-nyx', 'messages': [{'role': 'user', 'content': 'hi'}]})
        jid = got['id']
        self.cookie = ''
        self.sign_in('someone', 99)
        self.assertEqual(self.api('/helios/v1/chat/jobs/' + jid)[0], 404)

    def test_the_daily_limits_and_the_monthly_cap(self):
        self.sign_in()
        site_helios._write('helios.json', dict(site_helios.config(), limits={'per_day': 4, 'all_per_day': 1000, 'month_cap': 30}))
        ask = {'model': 'phaethon-nyx', 'messages': [{'role': 'user', 'content': 'hi'}]}
        self.runpod.chat = ['COMPLETED']
        self.assertEqual(self.api('/helios/v1/chat/completions', ask)[0], 200)
        self.assertEqual(self.api('/helios/v1/chat/completions', ask)[0], 200)
        code, _, got = self.api('/helios/v1/chat/completions', ask)
        self.assertEqual((code, got['limit']), (429, 'you'))
        site_helios._write('helios.json', dict(site_helios.config(), limits={'per_day': 50, 'all_per_day': 4, 'month_cap': 30}))
        code, _, got = self.api('/helios/v1/chat/completions', ask)
        self.assertEqual((code, got['limit']), (429, 'everyone'))
        site_helios._write('helios.json', dict(site_helios.config(), limits={'per_day': 50, 'all_per_day': 50, 'month_cap': 1.0}))
        code, _, got = self.api('/helios/v1/chat/completions', ask)
        self.assertEqual((code, got['limit']), (503, 'month'))           # two hours of GPU already: over $1
        code, _, got = self.api('/helios/v1/peachytime', {'model': 'all'})
        self.assertEqual(got['models']['phaethon-nyx']['state'], 'skipped')

    def test_bigger_models_use_more_credits(self):
        self.sign_in()
        site_helios._write('helios.json', dict(site_helios.config(), limits={'per_day': 6, 'all_per_day': 1000, 'month_cap': 30}))
        me = self.api('/helios/v1/me')[2]
        self.assertEqual({m['id']: m['cost'] for m in me['models']}, {'phaethon-nyx': 2, 'phaethon-code-nyx': 5, 'hyperion-nyx': 1,
                                                                       'phaethon-aether': 2, 'phaethon-code-aether': 5, 'hyperion-aether': 1})
        self.assertEqual((me['unit'], me['per_day']), ('credits', 6))
        self.runpod.chat = ['COMPLETED']
        code = {'model': 'phaethon-code-nyx', 'messages': [{'role': 'user', 'content': 'hi'}]}
        self.assertEqual(self.api('/helios/v1/chat/completions', code)[0], 200)                  # 5 of 6
        code, _, got = self.api('/helios/v1/chat/completions', dict(code, model='phaethon-nyx'))  # needs 2, 1 left
        self.assertEqual((code, got['limit'], got['left'], got['cost']), (429, 'you', 1, 2))
        self.assertIn('1 left', got['error'])
        self.assertEqual(self.api('/helios/v1/run', {'input': {'do': 'tool', 'name': 'plan_jobs', 'args': {}}})[0], 200)   # 1: the last one
        self.assertEqual(self.api('/helios/v1/me')[2]['today'], 6)
        code, _, got = self.api('/helios/v1/run', {'input': {'do': 'tool', 'name': 'plan_jobs', 'args': {}}})
        self.assertEqual((code, got['limit']), (429, 'you'))
        # what each model uses can be changed (and 0 makes one free)
        site_helios._write('helios.json', dict(site_helios.config(), limits={'per_day': 6, 'all_per_day': 1000, 'month_cap': 30, 'costs': {'hyperion-nyx': 0}}))
        self.assertEqual(self.api('/helios/v1/run', {'input': {'do': 'tool', 'name': 'plan_jobs', 'args': {}}})[0], 429)    # (nothing left at all)

    def test_runs_go_to_helios_lines_only_and_asking_for_the_tools_is_free(self):
        self.sign_in()
        code, _, got = self.api('/helios/v1/run', {'input': {'do': 'tools', 'line': 'aegis'}})
        self.assertEqual(code, 200)
        self.assertEqual(got['output'], {'text': 'Planned by Orion.'})
        sent = [b for m, u, b in self.runpod.calls if u.endswith('/run')][0]
        self.assertEqual(sent['input']['line'], 'aether')                 # (never another line: the newest instead)
        self.api('/helios/v1/run', {'input': {'do': 'tools', 'line': 'nyx'}})
        self.assertEqual([b for m, u, b in self.runpod.calls if u.endswith('/run')][-1]['input']['line'], 'nyx')     # (Nyx, when asked)
        self.assertEqual(self.api('/helios/v1/me')[2]['today'], 0)
        code, _, got = self.api('/helios/v1/run', {'input': {'do': 'tool', 'name': 'plan_jobs', 'args': {}}})
        self.assertEqual(self.api('/helios/v1/me')[2]['today'], 1)
        self.assertEqual(self.api('/helios/v1/status/' + got['id'])[0], 200)
        self.assertEqual(self.api('/helios/v1/status/nobody-s-job-1234')[0], 404)

    def test_a_computer_is_the_accounts_own_whatever_id_is_sent(self):
        self.sign_in()
        code, _, got = self.api('/helios/v1/run', {'input': {'do': 'computer', 'computer': 'c0123456789abcdef', 'name': 'run', 'args': {'command': 'ls'}}})
        self.assertEqual(code, 200)
        sent = [b for m, u, b in self.runpod.calls if u.endswith('/run')][-1]['input']
        self.assertNotEqual(sent['computer'], 'c0123456789abcdef')
        self.assertRegex(sent['computer'], r'^h-[0-9a-f]{40}$')
        self.assertEqual(self.api('/helios/v1/me')[2]['today'], 1)                 # (a step counts like a model's)
        other = site_helios.computer_id('someone-else', 'c0123456789abcdef')
        self.assertNotEqual(other, sent['computer'])                                # (the same id from another account: another computer)
        self.assertEqual(self.api('/helios/v1/run', {'input': {'do': 'computer', 'computer': '../../etc', 'name': 'run'}})[0], 400)

    def test_peachytime_wakes_only_whats_asleep(self):
        self.sign_in()
        code, _, got = self.api('/helios/v1/peachytime', {'model': 'all'})
        self.assertEqual({v['state'] for v in got['models'].values()}, {'waking'})
        wakes = [b for m, u, b in self.runpod.calls if u.endswith('/run')]
        self.assertEqual(len(wakes), 4)                                               # (both Phaethons, the coder, the CPU worker)
        self.assertIn({'do': 'peachytime', 'hold': 0}, [w['input'] for w in wakes])    # (free use never holds a GPU awake)
        code, _, got = self.api('/helios/v1/peachytime', {'model': 'all'})
        self.assertEqual(len([1 for m, u, b in self.runpod.calls if u.endswith('/run')]), 4)   # not again so soon

    def test_an_enterprise_key_goes_to_the_enterprise_gateway(self):
        seen = []
        with mock.patch.object(site_aegis, 'route', lambda env, sr, path, method: seen.append(path) or site_aegis._missing(sr)):
            code, _, _ = self.api('/helios/v1/chat/completions', {'model': 'x'}, headers={'HTTP_AUTHORIZATION': 'Bearer aeg_abcdefgh_' + 'y' * 43})
        self.assertEqual(seen, ['/aegis/v1/chat/completions'])
        self.assertEqual(code, 404)

    def test_not_set_up(self):
        site_helios._write('helios.json', {'github': {'id': 'gh_app', 'secret': 'gh_secret'}})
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
        for name in ('app.js', 'app.css', 'space.js', 'word.js', 'md.js', 'sol.svg', 'pixelify.woff'):
            code, hdrs, body = call('/helios/app/' + name)
            self.assertEqual(code, 200, name)
            self.assertTrue(body)
        self.assertEqual(call('/helios/app/pixelify.woff')[1]['Content-Type'], 'font/woff')     # the website's pixel type, with the app
        self.assertEqual(call('/helios/app/PixelifySans-OFL.txt')[0], 404)
        self.assertEqual(call('/helios/app/../site_helios.py')[0], 404)
        self.assertEqual(call('/helios/app/%2e%2e%2fsite_app.py')[0], 404)
        code, hdrs, _ = call('/helios/key')
        self.assertEqual((code, hdrs['Location']), (302, '/helios/app#key'))

    def test_the_app_never_names_the_enterprise_line(self):
        for name in os.listdir(site_helios.APP_DIR):
            if name.endswith('.woff'):
                continue                                                         # (the font: not words)
            with open(os.path.join(site_helios.APP_DIR, name), encoding='utf-8') as f:
                self.assertNotIn('aegis', f.read().lower().replace('/aegis/v1', ''), name)

    # ── the console ──
    def test_setup_never_prints_the_key(self):
        site_helios._write('helios.json', {})
        out = io.StringIO()
        answers = iter(['', 'ephaeth', 'llm', 'epcode', 'vllm', 'ephyp', '120', '4000', '25'])     # ('': Phaethon-Aether's endpoint as it comes)
        with mock.patch('builtins.input', side_effect=lambda *a: next(answers, '')), mock.patch('getpass.getpass', return_value='rp_helios_key'), \
                contextlib.redirect_stdout(out):
            site_helios.main(['setup'])
            site_helios.main(['show'])
        cfg = site_helios.config()
        self.assertEqual(cfg['endpoints'], {'phaethon-aether': site_helios.DEFAULT_ENDPOINTS['phaethon-aether'], 'phaethon': 'ephaeth',
                                            'code': 'epcode', 'hyperion': 'ephyp'})
        self.assertEqual(cfg['kinds'], {'phaethon-aether': 'vllm', 'phaethon': 'llm', 'code': 'vllm'})
        self.assertEqual(cfg['limits'], {'per_day': 120, 'all_per_day': 4000, 'month_cap': 25.0,
                                         'costs': dict(site_helios.DEFAULTS['costs'])})
        self.assertIn('Phaethon-Code-Nyx 5', out.getvalue())
        self.assertNotIn('rp_helios_key', out.getvalue())

    def test_the_owner_gets_the_way_to_manage_enterprises(self):
        self.sign_in()
        self.assertIsNone(self.api('/helios/v1/me')[2]['manage'])
        site_aegis._write('aegis.json', dict(site_aegis.config(), admin_path='desk-' + 'q' * 20))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(site_helios.main(['owner', '@nobody-here']), 1)
            self.assertEqual(site_helios.main(['owner', '@Dhruv']), 0)
        self.assertEqual(self.api('/helios/v1/me')[2]['manage'], '/aegis/desk-%s/' % ('q' * 20))
        self.cookie = ''
        self.sign_in('someone', 99)
        self.assertIsNone(self.api('/helios/v1/me')[2]['manage'])                  # (only the owner)

    def test_turning_an_account_off(self):
        self.sign_in()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(site_helios.main(['off', '@dhruv']), 0)
        self.assertEqual(self.api('/helios/v1/me')[0], 403)
        with contextlib.redirect_stdout(out):
            site_helios.main(['on', '@Dhruv'])
            site_helios.main(['limit', '@dhruv', '7'])
        self.assertEqual(self.api('/helios/v1/me')[2]['per_day'], 7)


if __name__ == '__main__':
    unittest.main()
