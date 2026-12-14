"""Checks every address on the site answers the way the projects expect.

    python3 -m unittest discover tests
"""
import io
import html
import json
import time
import re
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = tempfile.mkdtemp(prefix='site-test-')
os.environ['GOSSIP_DATA'] = os.path.join(DATA, 'gossip-data')
os.environ['PIGEON_DATA'] = os.path.join(DATA, 'pigeon-data')
os.environ['SITE_DATA'] = os.path.join(DATA, 'site-data')
sys.path.insert(0, HERE)
import site_app  # noqa: E402
import site_hyperion  # noqa: E402
site_hyperion.TRACKING = False   # no looking at real runs on GitHub (test_hyperion_lab_watches_github uses a pretend one)


def call(path, method='GET', body=b'', host='djp7.pythonanywhere.com', headers=None):
    path, _, query = path.partition('?')
    environ = {
        'REQUEST_METHOD': method, 'PATH_INFO': path, 'QUERY_STRING': query, 'SCRIPT_NAME': '',
        'HTTP_HOST': host, 'wsgi.url_scheme': 'http', 'wsgi.input': io.BytesIO(body),
        'CONTENT_LENGTH': str(len(body)), 'REMOTE_ADDR': '127.0.0.1',
    }
    environ.update(headers or {})
    got = {}

    def start_response(status, hdrs, exc_info=None):
        got['status'], got['headers'] = status, dict(hdrs)

    data = b''.join(site_app.application(environ, start_response))
    assert int(got['headers']['Content-Length']) == len(data), path
    return int(got['status'][:3]), got['headers'], data


class Site(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(DATA, ignore_errors=True)

    def page(self, path, here):
        code, h, body = call(path)
        self.assertEqual(code, 200, path)
        self.assertTrue(h['Content-Type'].startswith('text/html'), path)
        text = body.decode()
        self.assertEqual(len(re.findall(r'<nav class="dk[" ]', text)), 1, path)  # the dock along the bottom
        self.assertNotIn('psnav', text, path)  # the old bar across the top is gone
        self.assertIn("localStorage.getItem('djp7-look')", text, path)  # day or night, before anything is drawn
        for link in ('href="/gossip"', 'href="/tot"', 'href="/pigeon"', 'href="/tidy"', 'href="/den"', 'href="/pca"'):
            self.assertIn(link, text, path)
        if here:
            self.assertRegex(text, r'href="/%s"[^>]*aria-current="page"' % here)
        self.assertNotRegex(text, r'\{\{\w+\}\}', path)
        return text

    def test_pages(self):
        home = self.page('/apps', None)
        self.assertIn('https://djp7.pythonanywhere.com/pca/install.sh', home)
        self.assertIn('const ART = {"mascots"', home)
        self.assertIn('https://djp7.pythonanywhere.com/tot/install.sh', self.page('/tot', 'tot'))
        self.page('/tot/', 'tot')
        self.page('/pca', 'pca')
        tidy = self.page('/tidy', 'tidy')
        self.assertIn('https://djp7.pythonanywhere.com/tidy/install.sh', tidy)
        self.assertIn('Carefully', tidy)
        den = self.page('/den', 'den')
        self.assertIn('https://djp7.pythonanywhere.com/den/install.sh', den)
        self.assertIn('learn to code', den)
        self.assertIn('"den":{"name":"Ember"', den)
        self.page('/den/', 'den')
        gossip = self.page('/gossip', 'gossip')
        self.assertIn('"hub": "https://djp7.pythonanywhere.com"', gossip)
        pigeon = self.page('/pigeon', 'pigeon')
        self.assertIn('"base": "/pigeon"', pigeon)
        self.assertIn('Content-Security-Policy', call('/pigeon/')[1])
        code, _, body = call('/no/such/page')
        self.assertEqual(code, 404)
        self.assertIn(b'<nav class="dk"', body)

    def test_new_apps_and_guides(self):
        for app, mascot in (('scout', 'Pip'), ('roomy', 'Shelly'), ('hey', 'Biscuit'), ('morph', 'Luma'), ('shoo', 'Bramble'), ('magpie', 'Pica'), ('medic', 'Lotl'), ('flash', 'Blink'), ('hum', 'Bumble'), ('usual', 'Rocco'), ('locket', 'Bastion'), ('dicelink', 'Ping'), ('tinted', 'Rosé'), ('helios', 'Sol')):
            text = self.page('/' + app, app)
            self.assertIn('https://djp7.pythonanywhere.com/%s/install.sh' % app, text)
            self.assertIn('"%s":{"name":%s' % (app, json.dumps(mascot)), text)  # (as the art writes it: é is \u00e9)
            self.page('/%s/' % app, app)
            self.assertIn('class="getbox"', text, app)
            self.assertIn('<nav class="wrap pn"', text, app)  # the apps before and after this one
            self.assertNotIn('Dilly', text)
            code, _, body = call('/%s/install.sh' % app)
            self.assertEqual(code, 200)
            self.assertIn(('%s_HUB="${%s_HUB:-https://djp7.pythonanywhere.com}"' % (app.upper(), app.upper())).encode(), body)
            self.assertIn(('dpatel7-dev/%s' % app).encode(), body)
        start = self.page('/start', 'start')
        self.assertIn('Your first time in Terminal', start)
        self.assertIn('pigeon home', start)
        new = self.page('/new', 'new')
        self.assertRegex(new, r'<article class="news" data-app="scout">')
        self.assertIn('<b>', new, 'changelog bold becomes HTML')
        self.assertNotIn('**', new)
        home = self.page('/apps', None)
        self.assertIn('href="/start"', home)
        self.assertIn('href="/new"', home)  # what's new is one click away, in the dock
        self.assertIn('rel="icon"', home)  # every page has its own picture in the tab
        v = json.loads(call('/versions.json')[2])
        for app in ('scout', 'roomy', 'hey', 'morph', 'shoo', 'magpie', 'medic', 'flash', 'hum', 'usual', 'locket', 'dicelink', 'tinted', 'helios', 'tidy', 'pigeon'):
            self.assertIn(app, v)

    def test_tab_pictures(self):
        # every page names a whole set of tab pictures, and every one of them is there
        pages = {'/': 'djp7', '/apps': 'all', '/hyperion': 'hyperion', '/hyperion/forge': 'hyperion', '/hyperion/try': 'hyperion', '/dice': 'dice', '/workstation': 'workstation',
                 '/gossip': 'gossip', '/scout': 'scout', '/start': 'start', '/nope': 'djp7'}
        for path, name in pages.items():
            text = call(path)[2].decode()
            for ref in ('/icons/%s.svg' % name, '/icons/%s-32.png' % name, '/icons/%s-16.png' % name, '/icons/%s-180.png' % name, '/icons/%s.webmanifest' % name):
                self.assertIn('href="%s"' % ref, text, path)
            self.assertIn('<meta name="darkreader-lock">', text, path)   # the site's own Night, not Dark Reader's on top of it
        for name in set(pages.values()):
            m = json.loads(call('/icons/%s.webmanifest' % name)[2])
            for icon in m['icons']:
                code, h, data = call(icon['src'])
                self.assertEqual((code, h['Content-Type']), (200, icon['type']), icon['src'])
                if icon['type'] == 'image/png':
                    self.assertEqual(data[:8], b'\x89PNG\r\n\x1a\n')
                    w, hgt = int.from_bytes(data[16:20], 'big'), int.from_bytes(data[20:24], 'big')
                    self.assertEqual('%dx%d' % (w, hgt), icon['sizes'], icon['src'])
                else:
                    self.assertTrue(data.startswith(b'<svg '), icon['src'])
            for size in (16, 32, 180):
                code, h, data = call('/icons/%s-%d.png' % (name, size))
                self.assertEqual((code, int.from_bytes(data[16:20], 'big')), (200, size))
        # the site's own picture where browsers look without being told: an .ico with 16, 32 and 48 in it
        code, h, ico = call('/favicon.ico')
        self.assertEqual((code, h['Content-Type']), (200, 'image/x-icon'))
        self.assertEqual(ico[:6], b'\0\0\1\0\3\0')
        self.assertEqual([ico[6 + 16 * i] for i in range(3)], [16, 32, 48])
        code, h, apple = call('/apple-touch-icon.png')
        self.assertEqual((code, int.from_bytes(apple[16:20], 'big')), (200, 180))
        # no such picture, and nothing that isn't one
        for bad in ('/icons/nope-32.png', '/icons/djp7-33.png', '/icons/djp7.png', '/icons/djp7-32.svg', '/icons/../site_app.py', '/icons/'):
            self.assertEqual(call(bad)[0], 404, bad)
        # the planner keeps Axiom's own manifest and picture, and DiceWeb has its die
        planner = call('/planner')[2].decode()
        self.assertNotIn('/icons/', planner)
        self.assertNotIn('icons/dice-180.png', planner)
        dw = call('/diceweb/')[2].decode()
        self.assertIn('href="icons/dice-180.png"', dw)
        self.assertEqual(call('/diceweb/icons/dice-180.png')[0], 200)

    def test_words_on_paper_stay_readable(self):
        # pages drawn for daytime only keep it even when Night is picked (the Lab's paper, the Forge)
        for path in ('/hyperion/lab', '/hyperion/forge'):
            self.assertIn('data-look-only="light"', call(path)[2].decode(), path)
        self.assertIn("o=r.getAttribute('data-look-only')", call('/')[2].decode())
        # tidy's folders keep their own dark ink at night (the site's --ink turns light then)
        tidy = call('/tidy')[2].decode()
        self.assertIn('--fink: #2a1f16', tidy)
        self.assertNotRegex(tidy, r'\.(folder|ask|card) \{[^}]*color: var\(--ink\)')
        # a code pill is always dark words on light paper, or light on dark; never the terminal's light words on paper
        css = open(os.path.join(HERE, 'pages', 'shell', 'site.css')).read()
        self.assertRegex(css, r'\ncode \{[^}]*background: var\(--soft\)[^}]*color: var\(--ink\)')
        self.assertIn('@supports not (color: color-mix(in oklab, red, blue))', css)
        start = call('/start')[2].decode()
        self.assertRegex(start, r'\.cmdbox code \{[^}]*background: none')

    def test_planner(self):
        # Axiom on its own, for anyone with a browser: DiceWeb's page, installable, and kept for no internet
        code, h, body = call('/planner')
        self.assertEqual(code, 200)
        text = body.decode()
        self.assertIn('<head><base href="/diceweb/"><script>window.DICE_PLANNER=1</script>', text)
        self.assertIn('<link rel="manifest" href="/planner.webmanifest">', text)
        self.assertIn('<title>Axiom</title>', text)
        self.assertIn('js/planner.js', text)
        code, h, body = call('/planner.webmanifest')
        self.assertEqual(code, 200)
        m = json.loads(body)
        self.assertEqual((m['start_url'], m['scope'], m['display']), ('/planner', '/planner', 'standalone'))
        for icon in m['icons']:
            code, h, png = call(icon['src'])
            self.assertEqual((code, h['Content-Type'], png[:4]), (200, 'image/png', b'\x89PNG'))
        code, h, body = call('/planner-sw.js')
        self.assertEqual(code, 200)
        self.assertTrue(h['Content-Type'].startswith('text/javascript'))
        self.assertIn(b"includes('DICE_PLANNER')", body)  # (never keeps the "are you a person?" page in its place)

    def test_dice_workstation(self):
        text = self.page('/workstation', 'workstation')
        self.assertIn('/workstation/install.sh | sh', text)
        self.assertIn('"workstation":{"name":"Cubby"', text)
        self.assertIn('Stays with your Mac', text)
        code, h, body = call('/workstation/install.sh')
        self.assertEqual(code, 200)
        self.assertTrue(h['Content-Type'].startswith('text/plain'))
        lines = body.decode().split('\n')
        self.assertEqual(lines[0], '#!/bin/sh')
        self.assertEqual(lines[1], 'DICE_SITE="${DICE_SITE:-https://djp7.pythonanywhere.com}"')
        self.assertIn('no sudo, no admin password', body.decode())
        code, _, body = call('/workstation/install.ps1')
        self.assertEqual(code, 200)
        self.assertIn(b'Macs and Linux', body)
        v = json.loads(call('/versions.json')[2])
        self.assertEqual(v['workstation'], v['dice'])  # (the same as DiceOS, which it comes with)

    def test_installers_remember_this_site(self):
        for path, line in [
            ('/install.sh', 'GOSSIP_HUB="${GOSSIP_HUB:-https://djp7.pythonanywhere.com}"'),
            ('/tot/install.sh', 'TOT_HUB="${TOT_HUB:-https://djp7.pythonanywhere.com}"'),
            ('/pca/install.sh', 'PCA_HUB="${PCA_HUB:-https://djp7.pythonanywhere.com}"'),
            ('/tidy/install.sh', 'TIDY_HUB="${TIDY_HUB:-https://djp7.pythonanywhere.com}"'),
            ('/den/install.sh', 'DEN_HUB="${DEN_HUB:-https://djp7.pythonanywhere.com}"'),
            ('/den/install.ps1', "$env:DEN_HUB = 'https://djp7.pythonanywhere.com'"),
            ('/pigeon/install.sh', 'PIGEON_HUB="${PIGEON_HUB:-https://djp7.pythonanywhere.com/pigeon}"'),
            ('/install.ps1', "$env:GOSSIP_HUB = 'https://djp7.pythonanywhere.com'"),
            ('/tot/install.ps1', "$env:TOT_HUB = 'https://djp7.pythonanywhere.com'"),
            ('/pca/install.ps1', "$env:PCA_HUB = 'https://djp7.pythonanywhere.com'"),
            ('/pigeon/install.ps1', "$env:PIGEON_HUB = 'https://djp7.pythonanywhere.com/pigeon'"),
        ]:
            code, h, body = call(path)
            self.assertEqual(code, 200, path)
            self.assertTrue(h['Content-Type'].startswith('text/plain'), path)
            text = body.decode()
            self.assertIn(line, text.split('\n')[1] if path.endswith('.sh') else text.split('\n')[0], path)
            if path.endswith('.sh'):
                self.assertTrue(text.startswith('#!/bin/sh\n'), path)
        # a strange Host header never ends up inside a script
        code, _, body = call('/pca/install.sh', host='evil.com";rm -rf ~;"')
        self.assertNotIn(b'evil', body)

    def test_gossip_hub_still_answers_where_it_always_did(self):
        code, _, body = call('/api')
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(body)['gossip'])
        code, _, body = call('/api', 'POST', json.dumps({'t': 'hello'}).encode(), headers={'CONTENT_TYPE': 'application/json'})
        self.assertEqual(code, 200)
        self.assertIsInstance(json.loads(body), dict)
        self.assertEqual(call('/healthz')[0], 200)

    def test_pigeon_api_lives_under_pigeon(self):
        code, _, body = call('/pigeon/api')
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)['name'], 'pigeon')
        code, _, body = call('/pigeon/api/list', 'POST', b'{}')
        self.assertEqual(code, 401)
        code, _, _ = call('/pigeon/api/piece?id=x&n=0', 'PUT', b'locked bytes')
        self.assertEqual(code, 401)
        self.assertEqual(call('/pigeon/healthz')[0], 200)
        self.assertEqual(call('/pigeon/s/abcdefgh')[0], 200)  # the share page; the browser asks for the file itself

    def test_versions_for_pca(self):
        code, h, body = call('/versions.json')
        self.assertEqual(code, 200)
        v = json.loads(body)
        # pca only looks at the apps it knows, so Dice and DiceWeb being here too is fine
        self.assertEqual(set(v), {'gossip', 'tot', 'pigeon', 'pca', 'tidy', 'den', 'scout', 'roomy', 'hey', 'morph', 'shoo', 'magpie', 'medic', 'flash', 'hum', 'usual', 'locket', 'dicelink', 'tinted', 'helios', 'dice', 'diceweb', 'workstation'})
        self.assertTrue(all(isinstance(x, str) and x.count('.') == 2 for x in v.values()))

    def test_the_dock(self):
        import base64
        import site_shell
        home = self.page('/apps', None)
        self.assertRegex(home, r'href="/"[^>]*aria-current="page"')
        self.assertIn('href="/dice" data-id="dice"', home)  # Dice has a spot in the dock
        for a in site_shell.APPS:  # every app is in the dock, with its picture
            self.assertRegex(home, r'<a class="dk-i dk-app[^"]*" href="/%s" data-id="%s"' % (a['id'], a['id']))
        # the pictures are real PNG images
        for uri, w, h in site_shell.icons().values():
            data = base64.b64decode(uri.split(',', 1)[1])
            self.assertEqual(data[:8], b'\x89PNG\r\n\x1a\n')
            self.assertGreater(w, 8)
        # pigeon fills the window, so it leaves room for the dock itself; the dock never loads anything from elsewhere
        pigeon = self.page('/pigeon/', 'pigeon')
        self.assertIn('<nav class="dk dk-onapp"', pigeon)
        dock = pigeon[pigeon.index('<nav class="dk dk-onapp"'):]
        self.assertNotRegex(dock, r'src="(https?:)?//')
        # the shared styles come before a page's own, so the page can change them
        hum = self.page('/hum', 'hum')
        self.assertLess(hum.index('--dk-glass'), hum.index('.page { --c:'))
        # pages with a look all their own still get the dock, and day and night
        for path in ('/tot', '/tidy', '/den', '/pca'):
            text = self.page(path, path[1:])
            self.assertIn('data-look=light', text.replace('"', ''), path)
        self.assertIn('Bastion the armadillo', home + self.page('/locket', 'locket'))
        # day or night by the time of day, unless Day or Night was picked
        self.assertIn('window.djp7ClockNight=', home)
        with open(os.path.join(site_app.HERE, 'pages', 'check.html'), encoding='utf-8') as f:
            self.assertIn('window.djp7ClockNight=', f.read())  # the "are you a person?" check too
        self.assertNotIn('console', call('/robots.txt')[2].decode())

    def test_front_page_is_dhruvs(self):
        # the front page: the D in 3D with a live DiceOS landscape inside, words beside it, three doors with logos
        code, h, body = call('/')
        front = body.decode()
        self.assertEqual(code, 200)
        for bit in ('<canvas id="d3"', '/diceweb/js/scape.js', "'#######....'", 'Hi, I\'m Dhruv.', 'id="ai" href="/hyperion"', 'id="os" href="/dice"',
                    'id="cli" href="/apps"', '/icons/hyperion.svg', '/icons/dice.svg', '/icons/cli.svg', 'href="/door"', '<header class="stop">',
                    '/icons/djp7.svg', "localStorage.getItem('djp7-look')"):
            self.assertIn(bit, front)
        self.assertLess(front.index('id="ai"'), front.index('id="os"'))
        self.assertLess(front.index('id="os"'), front.index('id="cli"'))
        self.assertNotIn('/hyperion/lab', front)
        self.assertNotIn('<nav class="dk', front)
        self.assertEqual(call('/index.html')[2], body)

    def test_two_doors(self):
        code, h, body = call('/door')
        door = body.decode()
        self.assertEqual(code, 200)
        self.assertNotIn('<nav class="dk', door)  # just the two doors, no dock
        for bit in ('href="/dice"', 'href="/apps"', 'href="/diceweb/"', 'rel="icon"', "localStorage.getItem('djp7-look')", '/diceweb/js/gfx.js'):
            self.assertIn(bit, door)
        # the front page splits everything into three: AI, OS and CLI apps
        for bit in ('id="ai"', 'id="os"', 'id="cli"', 'href="/hyperion"', '/hyperion/chip.js'):
            self.assertIn(bit, door)
        self.assertNotIn('/hyperion/lab', door)   # the Lab is hidden: nothing links to it
        self.assertLess(door.index('id="ai"'), door.index('id="os"'))
        self.assertLess(door.index('id="os"'), door.index('id="cli"'))
        code, h, body = call('/dice')
        dice = body.decode()
        self.assertEqual(code, 200)
        self.assertNotIn('<nav class="dk', dice)
        self.assertIn('releases/latest/download/dice-arm64.img.xz', dice)
        self.assertIn('https://djp7.pythonanywhere.com/dice/install.sh', dice)
        self.assertNotRegex(dice, r'\{\{\w+\}\}')
        # Dice is for PCs too, and every page that draws the die loads it first
        self.assertIn('releases/latest/download/dice-amd64.iso', dice)
        self.assertIn('data-dev="pc"', dice)
        self.assertIn('>DiceTV<', dice); self.assertIn('>Dice Home<', dice); self.assertIn('id="family"', dice)
        self.assertNotIn('Gaming Mode', dice)
        for page in (door, dice):
            self.assertLess(page.index('/diceweb/js/die3d.js'), page.index('/diceweb/js/gfx.js'))

    def test_emulator(self):
        code, h, body = call('/dice/try')
        page = body.decode()
        self.assertEqual(code, 200)
        self.assertNotIn('<nav class="dk', page)
        self.assertIn("'/diceweb/?emu=1&t='", page)
        self.assertIn('/diceweb/js/die3d.js', page)
        self.assertNotRegex(page, r'\{\{\w+\}\}')
        # its pretend computer and the setting-up page point at each other
        self.assertIn('href="/dice/try"', call('/dice')[2].decode())
        self.assertEqual(call('/diceweb/js/emu.js')[0], 200)

    def test_dice_page_3d(self):
        # the DiceOS page's 3D: the die with its pieces, the Pi and the PC, one canvas, its own files
        page = call('/dice')[2].decode()
        for name in ('stage', 'cube', 'rigs', 'page'):
            self.assertIn('/dice/3d/%s.js' % name, page)
            code, h, body = call('/dice/3d/%s.js' % name)
            self.assertEqual(code, 200, name)
            self.assertTrue(dict(h)['Content-Type'].startswith('text/javascript'))
        self.assertLess(page.index('/dice/3d/stage.js'), page.index('/dice/3d/page.js'))
        for bit in ('id="gl"', 'id="bstage"', 'data-d="pc"', 'id="speed"', 'id="tryit"', 'id="rail"'):
            self.assertIn(bit, page)
        # one id each (a second "try" once took over the Make it yours button)
        for i in ('try', 'tryit', 'work', 'speed'):
            self.assertEqual(page.count('id="%s"' % i), 1, i)
        rigs = call('/dice/3d/rigs.js')[2].decode()
        for bit in ('RTX 5080', '9850X3D', 'Corsair', 'ASUS'):
            self.assertIn(bit, rigs)
        # nothing outside the folder
        self.assertEqual(call('/dice/3d/../dice.html')[0], 404)
        self.assertEqual(call('/dice/3d/nope.js')[0], 404)

    def test_inputs_guide(self):
        for path in ('/dice/inputs', '/dice/kvm'):
            code, h, body = call(path)
            page = body.decode()
            self.assertEqual(code, 200, path)
            self.assertIn('Inputs, step by step', page)
            self.assertIn('/diceweb/js/inputsguide.js', page)
            self.assertNotRegex(page, r'\{\{\w+\}\}')
        self.assertEqual(call('/diceweb/js/inputsguide.js')[0], 200)
        self.assertIn('href="/dice/inputs"', call('/dice')[2].decode())

    def test_personal_page(self):
        self.assertIn('<a href="/me">Made by Dhruv</a>', call('/')[2].decode())
        code, h, body = call('/door')
        door = body.decode()
        # the front door: what are you on, a face of the die each, and what works there
        for bit in ('What are you on?', '/diceweb/js/diegl.js', "'/workstation'", "'/planner'", "'/dice'", '<header class="stop">', 'href="/planner"'):
            self.assertIn(bit, door)
        self.assertNotRegex(door, r'\{\{\w+\}\}')
        code, h, body = call('/me')
        me = body.decode()
        self.assertEqual(code, 200)
        self.assertNotIn('<nav class="dk', me)
        for bit in ('<h1>Dhruv</h1>', 'https://github.com/dpatel7-dev', 'href="/dice"', 'href="/apps"', '/diceweb/js/die3d.js'):
            self.assertIn(bit, me)
        # nothing private: no email address, no home town
        self.assertNotRegex(me, r'[\w.+-]+@[\w-]+\.[\w.]+')
        self.assertNotIn('New Jersey', me)
        self.assertNotRegex(me, r'\{\{\w+\}\}')
        self.assertEqual(call('/me/')[0], 200)

    def test_diceweb_is_served(self):
        code, h, _ = call('/diceweb')
        self.assertEqual((code, h.get('Location')), (301, '/diceweb/'))
        code, h, body = call('/diceweb/')
        self.assertEqual(code, 200)
        self.assertIn(b'<title>DiceWeb</title>', body)
        self.assertNotIn(b'<nav class="dk', body)  # it's a whole console: no dock
        code, h, body = call('/diceweb/js/gfx.js')
        self.assertEqual((code, h['Content-Type']), (200, 'text/javascript; charset=utf-8'))
        for bad in ('/diceweb/../site_app.py', '/diceweb/js/../../../site_app.py', '/diceweb/nope.js', '/diceweb/package.json/x'):
            self.assertEqual(call(bad)[0], 404, bad)

    def test_dice_install_and_download(self):
        import io
        import tarfile
        code, h, body = call('/dice/install.sh')
        self.assertEqual(code, 200)
        self.assertIn(b'/dice/dice.tar.gz', body)
        code, h, body = call('/dice/dice.tar.gz')
        self.assertEqual((code, h['Content-Type']), (200, 'application/gzip'))
        with tarfile.open(fileobj=io.BytesIO(body)) as tar:
            names = {m.name: m for m in tar.getmembers()}
        for need in ('dice/daemon/prism.py', 'dice/daemon/diced.py', 'dice/bin/dice-boot', 'dice/bin/dice-session', 'dice/system/dice.service', 'dice/plymouth/dice/die6.png', 'dice/diceweb/index.html', 'dice/diceweb/js/sys.js', 'dice/diceweb/js/apps/lens.js', 'dice/lens/manifest.json', 'dice/lens/icons/128.png', 'dice/lens-theme/manifest.json', 'dice/VERSION'):
            self.assertIn(need, names)
        self.assertTrue(names['dice/bin/dice-boot'].mode & 0o111)
        self.assertFalse(any('test' in n for n in names))
        self.assertTrue(all(n.startswith('dice/') and '..' not in n for n in names))

    def test_dice_setup_codes_keep_no_secrets(self):
        settings = {'dice': 1, 'name': 'Dhruv', 'password': 'hunter2', 'wifi': {'ssid': 'Home', 'password': 'wifi-secret', 'country': 'US'},
                    'suite': ['scout', 'rm -rf'], 'screen': {'rotate': 45}, 'evil': '<script>',
                    'looks': 'traced', 'shield': {'system': True, 'note': '<b>' * 3}, 'desk': {'snap': True}}
        code, h, body = call('/dice/setup', method='POST', body=json.dumps(settings).encode(), headers={'CONTENT_TYPE': 'application/json'})
        self.assertEqual(code, 200)
        c = json.loads(body)['code']
        self.assertRegex(c, r'^[A-Z2-9]{6}$')
        code, h, body = call('/dice/setup/%s.json' % c)
        got = json.loads(body)
        self.assertEqual(got['name'], 'Dhruv')
        self.assertEqual(got['wifi'], {'ssid': 'Home', 'country': 'US'})
        self.assertEqual(got['suite'], ['scout'])
        self.assertEqual(got['screen'], {})
        self.assertEqual(got['looks'], 'traced')
        self.assertEqual(got['shield']['system'], True)
        self.assertEqual(got['desk'], {'snap': True})
        for gone in (b'hunter2', b'wifi-secret', b'evil'):
            self.assertNotIn(gone, body)
        self.assertEqual(call('/dice/setup/%s.json' % c.lower())[0], 200)  # codes aren't fussy about capitals
        self.assertEqual(call('/dice/setup/NOPE99.json')[0], 404)
        self.assertEqual(call('/dice/setup')[0], 405)
        self.assertEqual(call('/dice/setup', method='POST', body=b'x' * 9000, headers={'CONTENT_TYPE': 'application/json'})[0], 400)
        self.assertEqual(call('/dice/setup', method='POST', body=b'[1, 2]', headers={'CONTENT_TYPE': 'application/json'})[0], 400)

    def test_dice_setup_codes_carry_apps_and_home_screens(self):
        settings = {'name': 'Dhruv', 'apps': ['org.videolan.VLC', 'rm -rf /', 'tv.kodi.Kodi'],
                    'webapps': [{'name': 'Desmos', 'url': 'https://www.desmos.com/calculator'}, {'name': 'Bad', 'url': 'javascript:alert(1)'}],
                    'layout': {'dock': ['files', 'browser', '<script>'], 'tv': ['hum', 'channels', 'browser', 'calendar', 'weather', 'files', 'notes', 'photos'], 'widgets': [{'type': 'sticky', 'x': 0.2, 'text': 'hi', 'password': 'x'}]},
                    'files': 'dice-files.zip'}
        code, h, body = call('/dice/setup', method='POST', body=json.dumps(settings).encode(), headers={'CONTENT_TYPE': 'application/json'})
        self.assertEqual(code, 200)
        got = json.loads(call('/dice/setup/%s.json' % json.loads(body)['code'])[2])
        self.assertEqual(got['apps'], ['org.videolan.VLC', 'tv.kodi.Kodi'])
        self.assertEqual(got['webapps'], [{'name': 'Desmos', 'url': 'https://www.desmos.com/calculator'}])
        self.assertEqual(got['layout']['dock'], ['files', 'browser'])
        self.assertEqual(len(got['layout']['tv']), 7)
        self.assertEqual(got['layout']['widgets'], [{'type': 'sticky', 'x': 0.2, 'text': 'hi'}])
        self.assertNotIn('files', got)  # your files never go through the website

    def test_dice_page_offers_apps_home_screens_and_files(self):
        page = call('/dice')[2].decode()
        for need in ('id="flathub"', 'id="webapps"', 'id="arrange"', '/diceweb/?setup=1', 'webkitdirectory', 'dice-files.zip'):
            self.assertIn(need, page)

    def test_axiom_calendars_come_through_but_nothing_else(self):
        import io
        code, h, body = call('/dice/ical?url=' + 'http%3A%2F%2F127.0.0.1%2Fx.ics')
        self.assertEqual(code, 400)
        self.assertIn('public', json.loads(body)['error'])
        self.assertFalse(site_app.fetch_calendar('file:///etc/passwd', 't1')['ok'])
        self.assertFalse(site_app.fetch_calendar('http://localhost:8080/cal.ics', 't1')['ok'])

        class Opener:
            def __init__(self, body):
                self.body = body

            def open(self, req, timeout=0):
                return io.BytesIO(self.body)
        real = site_app._public_host
        site_app._public_host = lambda host, port: True
        try:
            ok = site_app.fetch_calendar('webcal://calendar.example.com/school.ics', 't2', Opener(b'BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n'))
            self.assertTrue(ok['ok'])
            no = site_app.fetch_calendar('https://calendar.example.com/page', 't2', Opener(b'<html>hi</html>'))
            self.assertFalse(no['ok'])
            # only so often from one place
            for _ in range(70):
                last = site_app.fetch_calendar('https://calendar.example.com/school.ics', 't3', Opener(b'BEGIN:VCALENDAR'))
            self.assertFalse(last['ok'])
        finally:
            site_app._public_host = real

    def test_dicelink_meets_and_wakes(self):
        lid = 'ab' * 16
        # nothing yet: not on
        code, h, body = call('/dice/link/%s/state' % lid)
        self.assertEqual(code, 200)
        self.assertFalse(json.loads(body)['on'])
        self.assertEqual(h['Access-Control-Allow-Origin'], '*')
        # the PC says hello (by asking for its mail), and is then "on"
        code, _, body = call('/dice/link/%s/recv?me=host' % lid)
        self.assertEqual(json.loads(body)['msgs'], [])
        self.assertTrue(json.loads(call('/dice/link/%s/state' % lid)[2])['on'])
        # the laptop leaves a sealed message for the PC; the PC gets it, the laptop doesn't
        msg = json.dumps({'to': 'host', 'from': 'viewer:lap123', 'box': 'c2VhbGVk'}).encode()
        self.assertEqual(call('/dice/link/%s/send' % lid, 'POST', msg)[0], 200)
        got = json.loads(call('/dice/link/%s/recv?me=host&after=0' % lid)[2])
        self.assertEqual([(m['from'], m['box']) for m in got['msgs']], [('viewer:lap123', 'c2VhbGVk')])
        self.assertEqual(json.loads(call('/dice/link/%s/recv?me=host&after=%d' % (lid, got['n']))[2])['msgs'], [])
        self.assertEqual(json.loads(call('/dice/link/%s/recv?me=viewer:lap123' % lid)[2])['msgs'], [])
        self.assertEqual(call('/dice/link/%s/recv?me=viewer%%3Alap123' % lid)[0], 200)  # as a browser writes it
        # junk is turned away
        self.assertEqual(call('/dice/link/%s/send' % lid, 'POST', b'{"to":"host","from":"x","box":"a"}')[0], 400)
        self.assertEqual(call('/dice/link/%s/send' % lid, 'POST', json.dumps({'to': 'host', 'from': 'host', 'box': '<script>'}).encode())[0], 400)
        self.assertEqual(call('/dice/link/nope/state')[0], 404)
        # the doorbell: a helper at home sees it ring, and the PC turns it off when it's up
        self.assertFalse(json.loads(call('/dice/link/%s/wake?helper=pi4home' % lid)[2])['wake'])
        self.assertEqual(call('/dice/link/%s/wake' % lid, 'POST', b'{}')[0], 200)
        self.assertTrue(json.loads(call('/dice/link/%s/wake?helper=pi4home' % lid)[2])['wake'])
        self.assertEqual(json.loads(call('/dice/link/%s/state' % lid)[2])['helpers'], 1)
        call('/dice/link/%s/recv?me=host&wake=seen' % lid)
        self.assertFalse(json.loads(call('/dice/link/%s/wake?helper=pi4home' % lid)[2])['wake'])
        # "off" like a TV: on, but asleep, so a laptop still rings the doorbell
        call('/dice/link/%s/recv?me=host&asleep=1' % lid)
        st = json.loads(call('/dice/link/%s/state' % lid)[2])
        self.assertTrue(st['on'] and st['asleep'])
        call('/dice/link/%s/recv?me=host' % lid)
        self.assertFalse(json.loads(call('/dice/link/%s/state' % lid)[2])['asleep'])
        # the servers that help them find each other
        ice = json.loads(call('/dice/link/ice')[2])['ice']
        self.assertTrue(any('stun:' in str(x['urls']) for x in ice))
        self.assertEqual(call('/dice/link/%s/state' % lid, 'OPTIONS')[0], 204)

    def test_dice_cloud_keeps_only_locked_boxes(self):
        box_id = 'ab' * 16
        code, h, _ = call('/dice/cloud/' + box_id, method='OPTIONS')
        self.assertEqual(code, 204)
        self.assertEqual(h['Access-Control-Allow-Origin'], '*')
        self.assertIn('PUT', h['Access-Control-Allow-Methods'])
        self.assertEqual(call('/dice/cloud/' + box_id)[0], 404)
        box = {'v': 1, 'iv': 'AAAAAAAAAAAAAAAA', 'ct': 'c2NyYW1ibGVkIGJ5dGVzIGhlcmU='}
        code, h, body = call('/dice/cloud/' + box_id, method='PUT', body=json.dumps(box).encode())
        self.assertEqual(code, 200, body)
        self.assertEqual(h['Access-Control-Allow-Origin'], '*')
        code, _, body = call('/dice/cloud/' + box_id)
        self.assertEqual((code, json.loads(body)), (200, box))
        # anything that isn't a locked box is turned away, and so is anything big
        for bad in ({'notes': 'plain text'}, {'v': 1, 'iv': 'short', 'ct': 'x'}, {'v': 2, 'iv': box['iv'], 'ct': box['ct']}, 'nope'):
            self.assertEqual(call('/dice/cloud/' + box_id, method='PUT', body=json.dumps(bad).encode())[0], 400, bad)
        self.assertEqual(call('/dice/cloud/' + box_id, method='PUT', body=json.dumps(dict(box, extra='<script>')).encode())[0], 200)
        stored = json.load(open(os.path.join(os.environ['SITE_DATA'], 'dice-cloud', box_id + '.json')))
        self.assertEqual(stored, box, 'only v, iv and ct are kept')
        big = dict(box, ct='A' * (700 * 1024))
        self.assertEqual(call('/dice/cloud/' + box_id, method='PUT', body=json.dumps(big).encode())[0], 413)
        self.assertIn(call('/dice/cloud/not-a-box-name', method='PUT', body=b'{}')[0], (404, 405))
        self.assertEqual(call('/dice/cloud/' + box_id, method='DELETE')[0], 200)
        self.assertEqual(call('/dice/cloud/' + box_id)[0], 404)

    def test_dice_cloud_never_loses_a_change(self):
        box_id = 'cd' * 16
        url = '/dice/cloud/' + box_id
        box = lambda s: json.dumps({'v': 1, 'iv': 'AAAAAAAAAAAAAAAA', 'ct': s * 12}).encode()
        code, h, _ = call(url, method='OPTIONS')
        self.assertIn('If-Match', h['Access-Control-Allow-Headers'])
        self.assertIn('ETag', h['Access-Control-Expose-Headers'])
        # a new box, only if there isn't one already
        code, h, body = call(url, method='PUT', body=box('AAAA'), headers={'HTTP_IF_NONE_MATCH': '*'})
        self.assertEqual(code, 200)
        first = json.loads(body)['etag']
        self.assertEqual(h['ETag'], '"' + first + '"')
        self.assertEqual(call(url, method='PUT', body=box('BBBB'), headers={'HTTP_IF_NONE_MATCH': '*'})[0], 412)
        # nothing new: 304, cheaply
        code, h, body = call(url, headers={'HTTP_IF_NONE_MATCH': '"' + first + '"'})
        self.assertEqual((code, body), (304, b''))
        # saving on top of what you saw works; on top of something older is turned back
        code, _, body = call(url, method='PUT', body=box('CCCC'), headers={'HTTP_IF_MATCH': '"' + first + '"'})
        self.assertEqual(code, 200)
        second = json.loads(body)['etag']
        code, h, body = call(url, method='PUT', body=box('DDDD'), headers={'HTTP_IF_MATCH': '"' + first + '"'})
        self.assertEqual(code, 412)
        self.assertEqual(json.loads(body)['etag'], second)
        code, _, body = call(url)
        self.assertEqual(json.loads(body)['ct'], 'CCCC' * 12)
        # the old one is kept, and can be fetched
        code, _, body = call(url + '/history')
        versions = json.loads(body)['versions']
        self.assertEqual([v['n'] for v in versions], [0])
        code, _, body = call(url + '/history/0')
        self.assertEqual((code, json.loads(body)['ct']), (200, 'AAAA' * 12))
        self.assertEqual(call(url + '/history/3')[0], 404)
        self.assertEqual(call(url + '/history', method='PUT', body=box('EEEE'))[0], 405)
        # quick changes don't push out older versions
        call(url, method='PUT', body=box('FFFF'))
        self.assertEqual(len(json.loads(call(url + '/history')[2])['versions']), 1)
        call(url, method='DELETE')
        self.assertEqual(json.loads(call(url + '/history')[2])['versions'], [])

    def test_dice_cloud_files(self):
        box_id = '12' * 16
        part, other = 'a1' * 16, 'b2' * 16
        base = '/dice/cloud/' + box_id
        # parts need a box first
        self.assertEqual(call(base + '/files/' + part, method='PUT', body=b'x' * 64)[0], 404)
        box = {'v': 1, 'iv': 'AAAAAAAAAAAAAAAA', 'ct': 'c2NyYW1ibGVkIGJ5dGVzIGhlcmU='}
        self.assertEqual(call(base, method='PUT', body=json.dumps(box).encode())[0], 200)
        code, h, body = call(base + '/files')
        self.assertEqual((code, json.loads(body)['used']), (200, 0))
        self.assertEqual(h['Access-Control-Allow-Origin'], '*')
        # a part goes in and comes back as it was; too small or too big is refused
        self.assertEqual(call(base + '/files/' + part, method='PUT', body=b'\x01' * 1000)[0], 200)
        code, h, data = call(base + '/files/' + part)
        self.assertEqual((code, data, h['Content-Type']), (200, b'\x01' * 1000, 'application/octet-stream'))
        self.assertEqual(call(base + '/files/' + other, method='PUT', body=b'short')[0], 400)
        self.assertEqual(call(base + '/files/' + other, method='PUT', body=b'x' * (site_app.CLOUD_PART_MAX + 1))[0], 413)
        self.assertEqual(call(base + '/files/not-a-part', method='PUT', body=b'x' * 64)[0] in (404, 405), True)
        listed = json.loads(call(base + '/files')[2])
        self.assertEqual((listed['used'], [p['p'] for p in listed['parts']]), (1000, [part]))
        # each Dice Cloud has a limit
        os.environ['DICE_CLOUD_QUOTA_MB'] = '1'
        try:
            code, _, body = call(base + '/files/' + other, method='PUT', body=b'y' * (1024 * 1024))
            self.assertEqual((code, json.loads(body)['error']), (507, 'Your Dice Cloud is full.'))
        finally:
            del os.environ['DICE_CLOUD_QUOTA_MB']
        # sharing one part: the link works until it's stopped (or runs out)
        self.assertEqual(call('/dice/shared/' + part)[0], 404)
        self.assertEqual(call(base + '/share/' + other, method='PUT')[0], 404)
        code, _, body = call(base + '/share/' + part, method='PUT', body=b'{"days": 2}')
        self.assertEqual(code, 200)
        self.assertAlmostEqual(json.loads(body)['until'], time.time() + 2 * 86400, delta=60)
        self.assertEqual(call('/dice/shared/' + part)[2], b'\x01' * 1000)
        self.assertEqual(call('/dice/cloud/' + '34' * 16 + '/share/' + part, method='DELETE')[0], 200)  # not theirs to stop
        self.assertEqual(call('/dice/shared/' + part)[0], 200)
        self.assertEqual(call(base + '/share/' + part, method='DELETE')[0], 200)
        self.assertEqual(call('/dice/shared/' + part)[0], 404)
        call(base + '/share/' + part, method='PUT')
        marker = os.path.join(os.environ['SITE_DATA'], 'dice-cloud', 'shared', part)
        with open(marker) as f:
            m = json.load(f)
        m['until'] = time.time() - 5
        with open(marker, 'w') as f:
            json.dump(m, f)
        self.assertEqual(call('/dice/shared/' + part)[0], 404)
        # a new code: the files move to the new box, and links keep working
        new_id = '56' * 16
        call(base + '/share/' + part, method='PUT')
        self.assertEqual(call('/dice/cloud/' + new_id + '/files-from/' + box_id, method='POST')[0], 404)
        call('/dice/cloud/' + new_id, method='PUT', body=json.dumps(box).encode())
        self.assertEqual(call('/dice/cloud/' + new_id + '/files-from/' + box_id, method='POST')[0], 200)
        self.assertEqual(call('/dice/cloud/' + new_id + '/files/' + part)[2], b'\x01' * 1000)
        self.assertEqual(call(base + '/files/' + part)[0], 404)
        self.assertEqual(call('/dice/shared/' + part)[0], 200)
        self.assertEqual(call(base, method='DELETE', headers={'HTTP_X_DICE_KEEP_FILES': '1'})[0], 200)
        self.assertEqual(call('/dice/cloud/' + new_id + '/files/' + part)[0], 200)
        # deleting a part, then the whole box, takes everything with it
        call('/dice/cloud/' + new_id + '/files/' + other, method='PUT', body=b'z' * 100)
        self.assertEqual(call('/dice/cloud/' + new_id + '/files/' + other, method='DELETE')[0], 200)
        self.assertEqual(call('/dice/cloud/' + new_id + '/files/' + other)[0], 404)
        self.assertEqual(call('/dice/cloud/' + new_id, method='DELETE')[0], 200)
        self.assertEqual(call('/dice/cloud/' + new_id + '/files/' + part)[0], 404)
        self.assertEqual(call('/dice/shared/' + part)[0], 404)
        # the page that opens shared links
        code, _, body = call('/dice/get')
        self.assertEqual(code, 200)
        self.assertIn(b'crypto.subtle.decrypt', body)
        self.assertIn(b'no-referrer', body)

    def test_dice_cloud_pairing_slot(self):
        slot = '/dice/cloud/pair/' + 'ef' * 16
        self.assertEqual(call(slot)[0], 404)
        small = json.dumps({'v': 1, 'iv': 'AAAAAAAAAAAAAAAA', 'ct': 'c2VjcmV0IGNvZGUgaGVyZQ=='}).encode()
        self.assertEqual(call(slot, method='PUT', body=small)[0], 200)
        code, _, body = call(slot)
        self.assertEqual((code, json.loads(body)['ct']), (200, 'c2VjcmV0IGNvZGUgaGVyZQ=='))
        self.assertEqual(call(slot, method='PUT', body=json.dumps({'v': 1, 'iv': 'AAAAAAAAAAAAAAAA', 'ct': 'A' * 6000}).encode())[0], 413)
        self.assertEqual(call(slot, method='PUT', body=b'{"code": "plain"}')[0], 400)
        self.assertEqual(call(slot, method='DELETE')[0], 200)
        self.assertEqual(call(slot)[0], 404)
        # old ones vanish after ten minutes
        call(slot, method='PUT', body=small)
        f = os.path.join(os.environ['SITE_DATA'], 'dice-cloud', 'pair', 'ef' * 16 + '.json')
        os.utime(f, (time.time() - 700, time.time() - 700))
        self.assertEqual(call(slot)[0], 404)

    def test_reloads_itself_after_a_git_pull(self):
        # pretend PythonAnywhere's WSGI file lives here, and the code on disk just changed
        wsgi = os.path.join(DATA, 'djp7_pythonanywhere_com_wsgi.py')
        with open(wsgi, 'w') as f:
            f.write("path = '%s'\n" % site_app.HERE)
        other = os.path.join(DATA, 'someone_else_wsgi.py')
        with open(other, 'w') as f:
            f.write("path = '/home/someone/else'\n")
        os.utime(wsgi, (1, 1))
        os.utime(other, (1, 1))
        old = (site_app.WSGI_FILES, dict(site_app._loaded), dict(site_app._reload))
        try:
            site_app.WSGI_FILES = os.path.join(DATA, '*_wsgi.py')
            self.assertNotIn('just updated', call('/hum')[2].decode())
            site_app._loaded[site_app.CODE[0]] = 1.0  # as if site_app.py changed after it started
            page = call('/hum')[2].decode()
            self.assertIn('This website was just updated and is restarting', page)
            self.assertGreater(os.path.getmtime(wsgi), 1, 'asked PythonAnywhere to reload')
            self.assertEqual(os.path.getmtime(other), 1, "someone else's site is left alone")
            self.assertIn('just updated', call('/pigeon/')[2].decode())
            self.assertNotIn(b'just updated', call('/versions.json')[2])
        finally:
            site_app.WSGI_FILES, site_app._loaded, site_app._reload = old[0], old[1], old[2]

    def test_hyperion_pages(self):
        code, h, body = call('/hyperion')
        page = body.decode()
        self.assertEqual(code, 200)
        self.assertTrue(h['Content-Type'].startswith('text/html'))
        self.assertIn('class="hyp', page)
        self.assertIn('/hyperion/chip.js', page)
        self.assertNotIn('/hyperion/lab', page)   # hidden: the Sigil is the only way in
        self.assertIn('github.com/dpatel7-dev/hyperion', page)
        self.assertIn('Arty A7-100T', page)
        self.assertRegex(page, r'href="/hyperion"[^>]*aria-current="page"')
        self.assertNotRegex(page, r'\{\{\w+\}\}')
        # locked: /hyperion/lab is the Sigil, and the Lab's scripts aren't there
        self.lab_ready()
        code, h, body = call('/hyperion/lab')
        sigil = body.decode()
        self.assertEqual(code, 200)
        for bit in ('<title>Sigil</title>', 'id="glyph"', 'id="code"', 'autocomplete="current-password"', '/hyperion/lab/api/unlock', 'id="sg-top"', 'noindex'):
            self.assertIn(bit, sigil)
        self.assertNotIn('id="tree"', sigil)
        self.assertNotIn('/hyperion/lab.js', sigil)
        self.assertNotIn('<header class="stop">', sigil)   # no way round the site from here but back
        self.assertEqual(h.get('Cache-Control'), 'no-store')
        self.assertEqual(call('/hyperion/lab.js')[0], 404)
        self.assertEqual(call('/hyperion/lab-ide.js')[0], 404)
        # unlocked: the Lab itself, an editor on DiceOS's paper
        code, h, body = call('/hyperion/lab/api/unlock', 'POST', json.dumps({'code': 'copper-otter-nebula-mint-42', 'remember': True}).encode())
        self.assertEqual(code, 200)
        cookie = h['Set-Cookie'].split(';')[0]
        key = {'HTTP_COOKIE': 'theme=x; ' + cookie}
        code, h, body = call('/hyperion/lab', headers=key)
        lab = body.decode()
        self.assertEqual(code, 200)
        for bit in ('id="tree"', 'id="code"', 'id="tin"', 'hyperion-lab <b>~</b> $', 'data-p="tests"', 'data-p="board"', 'data-p="waves"', 'data-p="gh"', 'id="key"',
                    'class="paper"', 'id="p-dots"', 'class="p-word"', 'id="activity"', 'id="palette"', 'id="levels"', 'id="next"', 'data-level="1"', 'data-unlocked="1"',
                    'data-title="files"', 'class="keys lv3"', 'id="stop"', 'id="bell"', 'Arty A7-100T', 'data-look="light"',
                    '/hyperion/lab.js', '/hyperion/lab-ide.js', '/hyperion/wave.js', '/hyperion/chip.js', 'class="dtop"'):
            self.assertIn(bit, lab)
        self.assertNotIn('Tang Nano', lab)
        self.assertNotIn('<header class="stop">', lab)  # its own bar, not the site's
        self.assertNotIn('<nav class="dk', lab)
        code, h, body = call('/hyperion/lab.js', headers=key)
        self.assertEqual(code, 200)
        self.assertIn('javascript', h['Content-Type'])
        for bit in (b"const API = '/hyperion/lab/api/'", b'Copy report for Claude', b'Save to GitHub', b'?since=', b'raw.githubusercontent.com', b"'test'", b"'board'",
                    b'window.HyperionLab', b'signedIn()'):
            self.assertIn(bit, body)
        code, h, body = call('/hyperion/lab-ide.js', headers=key)
        self.assertEqual(code, 200)
        for bit in (b'HyperionIDE', b'openPalette', b'nextStep', b'setLevel', b'drawDots'):
            self.assertIn(bit, body)
        code, h, body = call('/hyperion/wave.js')
        self.assertEqual(code, 200)
        self.assertIn(b'HyperionWave', body)
        self.assertNotRegex(lab, r'\{\{\w+\}\}')
        self.assertEqual(call('/hyperion/')[0], 200)
        # the AI door goes to Hyperion, for now
        code, h, body = call('/ai')
        self.assertEqual(code, 302)
        self.assertEqual(h['Location'], '/hyperion')
        code, h, body = call('/hyperion/chip.js')
        self.assertEqual(code, 200)
        self.assertIn('javascript', h['Content-Type'])
        self.assertIn(b'HyperionChip', body)
        code, h, body = call('/hyperion/style.css')
        self.assertEqual(code, 200)
        self.assertIn('text/css', h['Content-Type'])
        self.assertEqual(call('/hyperion/nope')[0], 404)
        self.assertEqual(call('/hyperion/lab/api/nope')[0], 404)
        # the bar along the top knows about Hyperion
        code, h, body = call('/apps')
        self.assertRegex(body.decode(), r'<header class="stop">.*href="/hyperion"')

    def test_hyperion_lab(self):
        import hashlib
        import hmac
        import site_hyperion
        cfg_path = site_hyperion.config_path()

        def api(path, obj=None, method=None, headers=None):
            body = b'' if obj is None else (obj if isinstance(obj, bytes) else json.dumps(obj).encode())
            code, h, data = call('/hyperion/lab/api/' + path, method or ('POST' if obj is not None else 'GET'), body, headers=headers)
            return code, json.loads(data)

        # not set up yet: the page can say so, and nothing runs
        if os.path.exists(cfg_path):
            os.remove(cfg_path)
        code, got = api('status')
        self.assertEqual((code, got['ready'], got['repo']), (200, False, 'dpatel7-dev/hyperion'))
        self.assertEqual(api('run', {'key': 'x'})[0], 503)

        os.makedirs(os.path.dirname(cfg_path), exist_ok=True)
        with open(cfg_path, 'w') as f:
            json.dump({'key': 'copper-otter-nebula-mint-42', 'token': 'github_pat_test', 'secret': 'ab' * 32}, f)
        self.assertTrue(api('status')[1]['ready'])
        asked, real = [], site_hyperion.dispatch
        site_hyperion.dispatch = lambda cfg, job_id, site, board=False: asked.append((job_id, site))
        try:
            good = {'key': 'copper-otter-nebula-mint-42', 'synth': True, 'note': 'smaller lookup table',
                    'files': [{'path': 'verilog/softmax_unit.v', 'content': 'module softmax_unit;\nendmodule\n'}]}
            # a wrong key, a path outside the chip and a repeated file are turned away
            self.assertEqual(api('run', dict(good, key='nope'))[0], 403)
            for path in ('../site_app.py', 'verilog/../x.v', '.github/workflows/lab.yml', 'verilog/a.sh'):
                bad = dict(good, files=[{'path': path, 'content': 'x'}])
                self.assertEqual(api('run', bad)[0], 400, path)
            self.assertEqual(api('run', dict(good, files=good['files'] * 2))[0], 400)
            self.assertEqual(call('/hyperion/lab/api/run')[0], 405)
            self.assertEqual(asked, [])

            code, job = api('run', good)
            self.assertEqual(code, 200, job)
            self.assertEqual((job['state'], job['which'], job['synth']), ('waiting', 'affected', True))
            self.assertEqual(asked, [(job['id'], 'https://djp7.pythonanywhere.com')])
            self.assertEqual(job['files'], [{'path': 'verilog/softmax_unit.v', 'lines': 3}])
            self.assertNotIn('content', json.dumps(job))  # anyone with the id sees the run, never the code
            # every test, no files
            code, all_job = api('run', {'key': good['key'], 'which': 'all'})
            self.assertEqual((code, all_job['which']), (200, 'all'))

            # GitHub picks the job up
            code, given = api('job/%s/input' % job['id'])
            self.assertEqual(code, 200)
            self.assertEqual(given['files'][0]['content'], good['files'][0]['content'])
            self.assertEqual(api('job/' + job['id'])[1]['state'], 'running')

            # and sends back a signed report: a forged one is refused
            report = json.dumps({'ok': False, 'summary': {'failed': ['Attention Unit']}, 'text': 'HYPERION LAB REPORT'}).encode()
            sig = hmac.new(('ab' * 32).encode(), job['id'].encode() + b'\n' + report, hashlib.sha256).hexdigest()
            self.assertEqual(api('job/%s/report' % job['id'], report, headers={'HTTP_X_LAB_SIGNATURE': '0' * 64})[0], 403)
            self.assertEqual(api('job/%s/report' % all_job['id'], report, headers={'HTTP_X_LAB_SIGNATURE': sig})[0], 403)  # not for another run
            self.assertEqual(api('job/%s/report' % job['id'], report, headers={'HTTP_X_LAB_SIGNATURE': sig})[0], 200)
            self.assertEqual(api('job/%s/report' % job['id'], report, headers={'HTTP_X_LAB_SIGNATURE': sig})[0], 409)
            code, done = api('job/' + job['id'])
            self.assertEqual((done['state'], done['report']['text']), ('done', 'HYPERION LAB REPORT'))
            self.assertEqual(api('job/' + 'x' * 32)[0], 404)

            # when GitHub says no, the run fails with words a person can act on
            site_hyperion.dispatch = lambda cfg, job_id, site, board=False: 'GitHub didn\'t accept the token.'
            code, failed = api('run', good)
            self.assertEqual((code, failed['state'], failed['help']), (502, 'failed', 'github'))
            self.assertIn('token', failed['error'])
        finally:
            site_hyperion.dispatch = real
        # the GitHub token and the secret never end up in a run
        for name in os.listdir(site_hyperion._jobs()):
            with open(os.path.join(site_hyperion._jobs(), name)) as f:
                kept = f.read()
            self.assertNotIn('github_pat_test', kept)
            self.assertNotIn('ab' * 32, kept)

    def test_hyperion_sigil(self):
        sh = self.lab_ready()

        def unlock(code, remember=False, ip='10.0.0.1'):
            c, h, data = call('/hyperion/lab/api/unlock', 'POST', json.dumps({'code': code, 'remember': remember}).encode(), headers={'REMOTE_ADDR': ip})
            return c, h, json.loads(data)
        # a wrong key: refused, counted, and no cookie
        c, h, got = unlock('copper-otter-nebula-mint-41')
        self.assertEqual((c, got['left']), (403, sh.BAD_KEYS - 1))
        self.assertNotIn('Set-Cookie', h)
        self.assertEqual(call('/hyperion/lab/api/unlock')[0], 405)
        self.assertEqual(call('/hyperion/lab/api/unlock', 'POST', b'not json')[0], 400)
        # the right key, typed loosely (capitals, spaces): a cookie that only this website can make
        c, h, got = unlock('  Copper Otter Nebula Mint 42 ')
        self.assertEqual(c, 200)
        set_cookie = h['Set-Cookie']
        for attr in ('hyperion_sigil=v1.', 'Path=/hyperion', 'HttpOnly', 'Secure', 'SameSite=Strict'):
            self.assertIn(attr, set_cookie)
        self.assertNotIn('Max-Age', set_cookie)          # not remembered: gone when the browser closes
        self.assertNotIn('copper', set_cookie)           # the key itself is never in it
        cookie = {'HTTP_COOKIE': set_cookie.split(';')[0]}
        self.assertIn(b'id="tree"', call('/hyperion/lab', headers=cookie)[2])
        c, h, got = unlock('copper-otter-nebula-mint-42', remember=True)
        self.assertIn('Max-Age=%d' % (30 * 86400), h['Set-Cookie'])
        # a forged or run-out cookie is the Sigil again
        value = set_cookie.split(';')[0].split('=', 1)[1]
        until = value.split('.')[1]
        for fake in ('v1.%s.%s' % (until, '0' * 64), 'v1.9999999999.' + value.split('.')[2], value[:-1] + ('0' if value[-1] != '0' else '1'), 'garbage'):
            self.assertIn(b'<title>Sigil</title>', call('/hyperion/lab', headers={'HTTP_COOKIE': 'hyperion_sigil=' + fake})[2], fake)
        cfg = sh.config()
        old, _ = sh.sigil_cookie(cfg, False, now=time.time() - 13 * 3600)
        self.assertIn(b'<title>Sigil</title>', call('/hyperion/lab', headers={'HTTP_COOKIE': old.split(';')[0]})[2])
        # the cookie counts as the key: a run from an unlocked browser needs no key in it
        asked, real = [], sh.dispatch
        sh.dispatch = lambda cfg, job_id, site, board=False: asked.append(job_id)
        try:
            c, h, data = call('/hyperion/lab/api/run', 'POST', json.dumps({'which': 'all'}).encode(), headers=cookie)
            self.assertEqual(c, 200, data)
            c, h, data = call('/hyperion/lab/api/run', 'POST', json.dumps({'which': 'all'}).encode())
            self.assertEqual(c, 403)
        finally:
            sh.dispatch = real
        self.assertEqual(len(asked), 1)
        # changing the key locks every browser out
        with open(sh.config_path(), 'w') as f:
            json.dump({'key': 'amber-anvil-atlas-badger-07', 'token': 'github_pat_test', 'secret': 'ab' * 32}, f)
        self.assertIn(b'<title>Sigil</title>', call('/hyperion/lab', headers=cookie)[2])
        # locking clears the cookie
        c, h, data = call('/hyperion/lab/api/lock', 'POST', b'{}')
        self.assertEqual(c, 200)
        self.assertIn('Max-Age=0', h['Set-Cookie'])
        # too many wrong keys from one address: shut for an hour, even for the right key
        self.lab_ready()
        for n in range(sh.BAD_KEYS):
            unlock('guess-%d' % n, ip='10.9.9.9')
        c, h, got = unlock('copper-otter-nebula-mint-42', ip='10.9.9.9')
        self.assertEqual(c, 429)
        self.assertEqual(unlock('copper-otter-nebula-mint-42', ip='10.9.9.8')[0], 200)
        # not set up: nothing to unlock
        os.remove(sh.config_path())
        self.assertEqual(unlock('anything')[0], 503)
        self.assertIn(b'<title>Sigil</title>', call('/hyperion/lab', headers=cookie)[2])

    def test_hyperion_forge(self):
        import site_forge
        shutil.rmtree(os.path.join(DATA, 'site-data', 'forge'), ignore_errors=True)
        self.lab_ready()
        # the pages: the public one, and the desk (only once the Sigil is open)
        code, h, body = call('/hyperion/forge')
        self.assertEqual(code, 200)
        for bit in (b'Hyperion <b>Forge</b>', b'id="invite"', b'/hyperion/forge/api/', b'name="base" value="kepler" disabled', b'class="p-word">FORGE'):
            self.assertIn(bit, body)
        code, h, body = call('/hyperion/forge/admin')
        self.assertEqual((code, h['Location']), (302, '/hyperion/lab'))
        self.assertEqual(call('/hyperion/forge/api/admin/list')[0], 403)
        c, h, _ = call('/hyperion/lab/api/unlock', 'POST', json.dumps({'code': 'copper-otter-nebula-mint-42'}).encode())
        me = {'HTTP_COOKIE': h['Set-Cookie'].split(';')[0]}
        self.assertIn(b'Forge <b>desk</b>', call('/hyperion/forge/admin', headers=me)[2])

        def admin(path, body=None):
            c, h, data = call('/hyperion/forge/api/admin/' + path, 'POST' if body is not None else 'GET', json.dumps(body).encode() if body is not None else b'', headers=me)
            return c, json.loads(data) if h.get('Content-Type') == 'application/json' else data
        invite = admin('invite', {'label': 'Sam', 'uses': 2})[1]['code']
        token = admin('worker-token', {})[1]['token']
        worker = {'HTTP_AUTHORIZATION': 'Bearer ' + token}

        def ask(**kw):
            body = dict({'invite': invite, 'title': 'Pong player', 'about': 'Learn to play Pong from the pixels, with PPO.', 'file_name': 'train.ipynb',
                         'base': 'own', 'hours': 3, 'agree': True}, **kw)
            c, h, data = call('/hyperion/forge/api/request', 'POST', json.dumps(body).encode(), headers={'REMOTE_ADDR': kw.pop('ip', '10.1.1.1')})
            return c, json.loads(data)
        # what's refused
        self.assertEqual(ask(invite='forge-nope')[0], 403)
        self.assertIn('notebook', ask(file_name='model.exe')[1]['error'])
        self.assertIn('ready', ask(base='kepler')[1]['error'])
        self.assertIn('which file', ask(file_name='project.zip')[1]['error'])
        self.assertIn('which file', ask(file_name='project.zip', entry='-c.py')[1]['error'])
        self.assertIn('https://', ask(data_url='https://evil.example.com/x.zip')[1]['error'])
        self.assertIn('rules', ask(agree=False)[1]['error'])
        # a request: its id and claim code, then the file
        c, got = ask(data_url='https://huggingface.co/datasets/x/y')
        self.assertEqual(c, 200, got)
        rid, claim = got['id'], got['claim']
        notebook = json.dumps({'cells': [{'cell_type': 'code', 'source': 'print(1)'}], 'nbformat': 4}).encode()
        self.assertEqual(call('/hyperion/forge/api/upload/' + rid, 'PUT', notebook, headers={'HTTP_X_UPLOAD_TOKEN': 'wrong'})[0], 404)
        self.assertEqual(call('/hyperion/forge/api/status/' + rid)[0], 404)        # no file yet: not a request yet
        c, h, data = call('/hyperion/forge/api/upload/' + rid, 'PUT', notebook, headers={'HTTP_X_UPLOAD_TOKEN': got['upload']})
        self.assertEqual(c, 200, data)
        status = json.loads(call('/hyperion/forge/api/status/' + rid)[2])
        self.assertEqual((status['state'], status['place'], status['title']), ('waiting', 1, 'Pong player'))
        self.assertNotIn('claim_hash', status)
        self.assertNotIn('about', status)
        # the worker gets nothing until you approve it, and you can read the code first
        self.assertEqual(call('/hyperion/forge/api/worker/next', 'POST', b'{}', headers=worker)[2], b'{"none": true}')
        self.assertEqual(call('/hyperion/forge/api/worker/next', 'POST', b'{}')[0], 401)
        self.assertEqual(admin('file/' + rid)[1], notebook)
        self.assertEqual(admin('decide/' + rid, {'approve': True, 'note': 'looks good'})[1]['state'], 'approved')
        job = json.loads(call('/hyperion/forge/api/worker/next', 'POST', b'{}', headers=worker)[2])
        self.assertEqual((job['id'], job['entry'], job['hours'], job['data_url']), (rid, 'upload.ipynb', 3, 'https://huggingface.co/datasets/x/y'))
        self.assertEqual(call('/hyperion/forge/api/worker/file/' + rid, headers=worker)[2], notebook)
        c, h, data = call('/hyperion/forge/api/worker/log/' + rid, 'POST', json.dumps({'lines': ['epoch 1 loss 0.9'], 'progress': 40}).encode(), headers=worker)
        self.assertEqual(json.loads(data), {'ok': True, 'stop': False})
        status = json.loads(call('/hyperion/forge/api/status/' + rid)[2])
        self.assertEqual((status['state'], status['progress'], status['log']), ('training', 40, ['epoch 1 loss 0.9']))
        # not done yet: nothing to claim
        self.assertEqual(call('/hyperion/forge/api/claim/' + rid, 'POST', json.dumps({'claim': claim}).encode())[0], 409)
        self.assertEqual(call('/hyperion/forge/api/worker/result/' + rid, 'PUT', b'PK fake zip', headers=worker)[0], 200)
        # the claim: the wrong code is counted, the right one gives a download that runs out
        c, h, data = call('/hyperion/forge/api/claim/' + rid, 'POST', json.dumps({'claim': 'nope'}).encode(), headers={'REMOTE_ADDR': '10.2.2.2'})
        self.assertEqual((c, json.loads(data)['left']), (403, site_forge.BAD_CODES - 1))
        c, h, data = call('/hyperion/forge/api/claim/' + rid, 'POST', json.dumps({'claim': claim}).encode())
        self.assertEqual(c, 200)
        link = json.loads(data)['download']
        c, h, data = call(link)
        self.assertEqual((c, data, h['Content-Type']), (200, b'PK fake zip', 'application/zip'))
        self.assertIn('pong-player-model.zip', h['Content-Disposition'])
        self.assertEqual(call(link[:-4] + '0000')[0], 403)                       # a forged ticket
        self.assertTrue(json.loads(call('/hyperion/forge/api/status/' + rid)[2])['claimed'])
        # a second request uses the invite's last go, then it's used up
        c, got2 = ask(title='Second one')
        self.assertEqual(c, 200)
        self.assertIn('used up', ask(title='Third one')[1]['error'])
        # stopping from the desk tells the worker; a failure says why
        old, site_forge.UPLOAD_MAX = site_forge.UPLOAD_MAX, 10
        try:                                                                   # too big: refused before it's kept
            self.assertEqual(call('/hyperion/forge/api/upload/' + got2['id'], 'PUT', notebook, headers={'HTTP_X_UPLOAD_TOKEN': got2['upload']})[0], 413)
        finally:
            site_forge.UPLOAD_MAX = old
        self.assertEqual(call('/hyperion/forge/api/upload/' + got2['id'], 'PUT', b'not a notebook', headers={'HTTP_X_UPLOAD_TOKEN': got2['upload']})[0], 400)
        self.assertEqual(call('/hyperion/forge/api/upload/' + got2['id'], 'PUT', notebook, headers={'HTTP_X_UPLOAD_TOKEN': got2['upload']})[0], 200)
        admin('decide/' + got2['id'], {'approve': True})
        call('/hyperion/forge/api/worker/next', 'POST', b'{}', headers=worker)
        admin('stop/' + got2['id'], {})
        c, h, data = call('/hyperion/forge/api/worker/log/' + got2['id'], 'POST', b'{"lines": ["x"]}', headers=worker)
        self.assertTrue(json.loads(data)['stop'])
        lst = admin('list')[1]
        self.assertEqual(sorted(r['state'] for r in lst['requests']), ['done', 'failed'])
        self.assertEqual(lst['invites'], [{'label': 'Sam', 'uses_left': 0, 'made': lst['invites'][0]['made']}])
        ali = admin('invite', {'label': 'Ali', 'uses': 1})[1]['code']
        self.assertEqual(ask(title='Never sent', invite=ali)[0], 200)
        self.assertEqual(admin('list')[1]['invites'][1]['uses_left'], 0)
        site_forge.tidy(time.time() + 2 * 3600)                                  # a request whose file never came is dropped,
        self.assertEqual(admin('list')[1]['invites'][1]['uses_left'], 1)         # and the invite gets its go back
        cfg = site_forge.config()
        site_forge._save_config(dict(cfg, store_mb=0.001))                     # out of room: new requests wait
        self.assertEqual(ask(title='No room', invite=ali)[0], 503)
        site_forge._save_config(cfg)
        self.assertEqual(lst['most_mb'], site_forge.STORE_MB)
        self.assertTrue(admin('delete/' + rid, {})[1]['ok'])
        self.assertEqual(call('/hyperion/forge/api/status/' + rid)[0], 404)

    def test_hyperion_forge_models(self):
        # starting from Hyperion's models: only those the workstation has, your data (checked), and the job's choices
        import site_forge
        shutil.rmtree(os.path.join(DATA, 'site-data', 'forge'), ignore_errors=True)
        self.lab_ready()
        body = call('/hyperion/forge')[2]
        for bit in (b'value="phaethon" disabled', b'id="opt-orion"', b'id="o-skill"', b'Orion \xc2\xb7 your town'):
            self.assertIn(bit, body)
        c, h, _ = call('/hyperion/lab/api/unlock', 'POST', json.dumps({'code': 'copper-otter-nebula-mint-42'}).encode())
        me = {'HTTP_COOKIE': h['Set-Cookie'].split(';')[0]}

        def admin(path, body=None):
            c, h, data = call('/hyperion/forge/api/admin/' + path, 'POST' if body is not None else 'GET', json.dumps(body).encode() if body is not None else b'', headers=me)
            return json.loads(data) if h.get('Content-Type') == 'application/json' else data
        invite = admin('invite', {'label': 'Sam', 'uses': 20})['code']
        worker = {'HTTP_AUTHORIZATION': 'Bearer ' + admin('worker-token', {})['token']}
        info = lambda: json.loads(call('/hyperion/forge/api/info')[2])['ready']   # noqa: E731
        self.assertEqual(info(), {'bases': ['own'], 'hermes': [], 'short': False})
        call('/hyperion/forge/api/worker/next', 'POST', json.dumps({'has': ['kepler', 'hermes:home', 'orion']}).encode(), headers=worker)
        self.assertEqual(info(), {'bases': ['own', 'kepler', 'hermes', 'orion'], 'hermes': ['home'], 'short': False})
        self.assertEqual(admin('list')['ready']['bases'], ['own', 'kepler', 'hermes', 'orion'])

        def ask(base, file_name, **kw):
            body = dict({'invite': invite, 'title': 'Mine', 'about': 'Learn my own data, please, thank you.', 'file_name': file_name,
                         'base': base, 'hours': 2, 'agree': True}, **kw)
            c, h, data = call('/hyperion/forge/api/request', 'POST', json.dumps(body).encode(), headers={'REMOTE_ADDR': '10.3.3.3'})
            return c, json.loads(data)

        def up(got, data):
            return call('/hyperion/forge/api/upload/' + got['id'], 'PUT', data, headers={'HTTP_X_UPLOAD_TOKEN': got['upload']})

        self.assertIn('ready', ask('phaethon', 'feedback.jsonl')[1]['error'])                  # the workstation hasn't got it
        self.assertIn('.csv table', ask('kepler', 'train.py')[1]['error'])
        self.assertIn('can\'t learn', ask('hermes', 'my-home.json', options={'skill': 'battery'})[1]['error'])
        self.assertIn('Choose', ask('hermes', 'my-home.json', options={'skill': 'robot'})[1]['error'])
        self.assertIn('vans', ask('orion', 'stops.csv', options={'vans': 0})[1]['error'])
        self.assertIn('after they leave', ask('orion', 'stops.csv', options={'vans': 2, 'start': '17:00', 'end': '9:00'})[1]['error'])
        # Kepler: a table
        c, got = ask('kepler', 'sales.csv', data_url='https://huggingface.co/x')
        self.assertEqual(c, 200, got)
        self.assertEqual(up(got, b'just one line')[0], 400)
        self.assertEqual(up(got, b'region,amount\nwest,10\neast,5\n')[0], 200)
        # Hermes: settings like its examples
        c, got = ask('hermes', 'my-home.json', options={'skill': 'home'})
        self.assertEqual(c, 200, got)
        self.assertIn('like Hermes', json.loads(up(got, b'{"tau": "slow"}')[2])['error'])
        self.assertEqual(up(got, b'{"tau": [12, 15], "leave_hour": 8, "peak": 0.36}')[0], 200)
        # Orion: stops with places
        c, got = ask('orion', 'stops.csv', options={'vans': 3, 'van_holds': 40, 'start': '9:00', 'end': '17:30'})
        self.assertEqual(c, 200, got)
        self.assertIn('lat', json.loads(up(got, b'name,boxes\ndepot,0\na,3\n')[2])['error'])
        self.assertEqual(up(got, b'name,lat,lon,boxes\nDepot,40.25,-74.63,0\nA,40.26,-74.60,3\nB,40.21,-74.66,5\n')[0], 200)
        orion = got['id']
        lst = admin('list')['requests']
        self.assertEqual(sorted(r['base'] for r in lst), ['hermes', 'kepler', 'orion'])
        self.assertEqual(next(r for r in lst if r['base'] == 'kepler')['data_url'], '')     # a model's job uses only its file
        admin('decide/' + orion, {'approve': True})
        job = json.loads(call('/hyperion/forge/api/worker/next', 'POST', b'{}', headers=worker)[2])
        self.assertEqual((job['base'], job['ext'], job['options']), ('orion', '.csv', {'vans': 3, 'van_holds': 40, 'start': '9:00', 'end': '17:30'}))
        self.assertEqual(json.loads(call('/hyperion/forge/api/status/' + orion)[2])['base_name'], 'Orion')
        # a worker that hasn't asked for work in two weeks: its models can't be picked
        cfg = site_forge.config()
        site_forge._save_config(dict(cfg, worker_seen=time.time() - 15 * 86400))
        self.assertEqual(info()['bases'], ['own'])
        site_forge._save_config(cfg)

    def test_hyperion_forge_trader(self):
        # Kepler as a trading bot: daily prices (enough of them), and shorting only if the workstation has that base
        import site_forge
        shutil.rmtree(os.path.join(DATA, 'site-data', 'forge'), ignore_errors=True)
        self.lab_ready()
        body = call('/hyperion/forge')[2]
        for bit in (b'value="trader" disabled', b'Kepler \xc2\xb7 your market', b'id="o-short"', b'Drop your prices here'):
            self.assertIn(bit, body)
        c, h, _ = call('/hyperion/lab/api/unlock', 'POST', json.dumps({'code': 'copper-otter-nebula-mint-42'}).encode())
        me = {'HTTP_COOKIE': h['Set-Cookie'].split(';')[0]}

        def admin(path, body=None):
            c, h, data = call('/hyperion/forge/api/admin/' + path, 'POST' if body is not None else 'GET', json.dumps(body).encode() if body is not None else b'', headers=me)
            return json.loads(data)
        invite = admin('invite', {'label': 'Quant', 'uses': 20})['code']
        worker = {'HTTP_AUTHORIZATION': 'Bearer ' + admin('worker-token', {})['token']}
        info = lambda: json.loads(call('/hyperion/forge/api/info')[2])['ready']   # noqa: E731
        call('/hyperion/forge/api/worker/next', 'POST', json.dumps({'has': ['trader']}).encode(), headers=worker)
        self.assertEqual(info(), {'bases': ['own', 'trader'], 'hermes': [], 'short': False})

        def ask(file_name, **kw):
            body = dict({'invite': invite, 'title': 'My market', 'about': 'A trading bot for my own market, please.', 'file_name': file_name,
                         'base': 'trader', 'hours': 2, 'agree': True}, **kw)
            c, h, data = call('/hyperion/forge/api/request', 'POST', json.dumps(body).encode(), headers={'REMOTE_ADDR': '10.4.4.4'})
            return c, json.loads(data)

        def up(got, data):
            return call('/hyperion/forge/api/upload/' + got['id'], 'PUT', data, headers={'HTTP_X_UPLOAD_TOKEN': got['upload']})

        def prices(days, head='Date,Close'):
            day0 = time.mktime((2015, 1, 1, 12, 0, 0, 0, 0, -1))
            rows = ['%s,%.2f' % (time.strftime('%Y-%m-%d', time.localtime(day0 + i * 86400)), 100 + i * 0.1) for i in range(days)]
            return ('\n'.join([head] + rows) + '\n').encode()

        self.assertIn('daily prices', ask('prices.json')[1]['error'])
        self.assertIn('bet on falls', ask('prices.csv', options={'short': True})[1]['error'])       # this workstation can't yet
        c, got = ask('prices.csv', options={'short': False})
        self.assertEqual(c, 200, got)
        self.assertIn('date column', json.loads(up(got, b'when,amount\n1,2\n3,4\n')[2])['error'])
        self.assertIn('at least 450', json.loads(up(got, prices(300))[2])['error'])
        self.assertEqual(up(got, prices(800))[0], 200)
        admin('decide/' + got['id'], {'approve': True})
        job = json.loads(call('/hyperion/forge/api/worker/next', 'POST', json.dumps({'has': ['trader', 'trader:short']}).encode(), headers=worker)[2])
        self.assertEqual((job['base'], job['ext'], job['options']), ('trader', '.csv', {'short': False}))
        self.assertTrue(info()['short'])
        self.assertEqual(json.loads(call('/hyperion/forge/api/status/' + job['id'])[2])['base_name'], 'Kepler the trader')
        c, got = ask('spy.csv', options={'short': True})
        self.assertEqual(c, 200, got)
        self.assertEqual(site_forge.model_options('trader', {'short': 'yes'}, {'short': True})[0], {'short': False})   # only a real tick counts

    def test_forge_worker_models(self):
        # the worker: --fetch puts every file where the jobs look for it; the trader's job; no GPU
        sys.path.insert(0, os.path.join(HERE, 'tools'))
        import forge_worker as W
        models = tempfile.mkdtemp(prefix='forge-models-')
        try:
            self.assertEqual(W.available(models), [])
            for _, local in W.FETCH:
                os.makedirs(os.path.dirname(os.path.join(models, local)), exist_ok=True)
                open(os.path.join(models, local), 'wb').close()
            self.assertEqual(W.available(models), ['kepler', 'trader', 'orion', 'phaethon', 'trader:short', 'hermes:home', 'hermes:battery', 'hermes:sorting'])
            work = tempfile.mkdtemp(prefix='forge-work-', dir=models)
            for d in ('code', 'data', 'out'):
                os.makedirs(os.path.join(work, d))
            with open(os.path.join(work, 'upload.csv'), 'w') as f:
                f.write('date,close\n')
            job = {'id': 'Ab_12', 'base': 'trader', 'ext': '.csv', 'entry': 'upload.csv', 'options': {'short': True}}
            cmd = W.docker_command(job, work, '8g', 4, models, gpu=False)
            self.assertNotIn('--gpus', cmd)
            self.assertEqual(cmd[cmd.index('-w') + 1], '/work/out')                  # trade.py keeps its traders under the folder it runs in
            self.assertIn('%s:/models:ro' % models, cmd)
            for bit in ('--network', 'none', '--read-only', '--cap-drop', 'ALL'):
                self.assertIn(bit, cmd)
            sh = cmd[-1]
            for bit in ('trade.py learn /work/data/prices.csv --base /work/out/trader-base.npz', 'trade.py test', 'trade.py today', 'trader-market.npz'):
                self.assertIn(bit, sh)
            self.assertTrue(os.path.exists(os.path.join(work, 'out', 'trader-base.npz')))
            self.assertTrue(os.path.exists(os.path.join(work, 'data', 'prices.csv')))
            with open(os.path.join(work, 'README.txt')) as f:
                self.assertIn('able to bet on falls', f.read())
            self.assertIn('--gpus', W.docker_command(dict(job, base='own', entry='train.py'), work, '8g', 4, models))
        finally:
            shutil.rmtree(models, ignore_errors=True)

    def test_hyperion_try(self):
        # the live demos: the page always; the models themselves if numpy and their code are here
        import site_models
        code, h, body = call('/hyperion/try')
        page = body.decode()
        self.assertEqual(code, 200)
        for bit in ('/hyperion/models/api/', 'id="t-hermes"', 'id="t-orion"', 'id="t-kepler"', 'textContent'):
            self.assertIn(bit, page)
        self.assertNotIn('innerHTML', page)                       # what the models send back is only ever text
        self.assertNotRegex(page, r'\{\{\w+\}\}')
        self.assertIn('href="/hyperion/try"', call('/hyperion')[2].decode())
        self.assertEqual(call('/hyperion/models/api/nope', 'POST', b'{}')[0], 404)
        old = (site_models.DATA, site_models.CODE, site_models.TRAINED)
        home = tempfile.mkdtemp(prefix='site-models-')
        site_models.DATA, site_models.CODE, site_models.TRAINED = home, os.path.join(home, 'code'), os.path.join(home, 'trained')
        try:
            got = json.loads(call('/hyperion/models/api/ready')[2])
            self.assertEqual(set(got['ready']), {'hermes', 'orion', 'kepler'})
            self.assertNotEqual(got['ready']['kepler'], True)                     # nothing on the server yet
            self.assertEqual(call('/hyperion/models/api/kepler', 'POST', b'{}')[0], 503)
            repos = {}
            for folder in site_models.REPOS.values():
                for where in (os.environ.get('HYPERION_REPOS', ''), os.path.dirname(HERE)):
                    for name in (folder, folder.lower()):
                        if where and os.path.isfile(os.path.join(where, name, 'hyperion_engine.py')):
                            repos.setdefault(folder, os.path.join(where, name))
            try:
                import numpy  # noqa: F401
            except ImportError:
                self.skipTest('numpy isn\'t installed: the demos themselves weren\'t tried')
            if len(repos) < 3:
                self.skipTest('Kepler, Hermes and Orion aren\'t next to this repo (or in $HYPERION_REPOS): the demos weren\'t tried')
            os.makedirs(site_models.CODE)
            for folder, path in repos.items():
                os.symlink(path, os.path.join(site_models.CODE, folder))
            make = ('import sys, os\nsys.path[:0] = %r\nfrom hermes.policy import Pilot\nfrom hermes.skills import sizes\n'
                    'from orion.crew import Crew\nfrom kepler.trader import Trader, LONG, SHORT\nT = %r\n'
                    'for d in ("hermes", "orion", "kepler"): os.makedirs(os.path.join(T, d), exist_ok=True)\n'
                    'for s in ("home", "battery", "robot", "sorting", "lander"): Pilot(sizes(s)).save(os.path.join(T, "hermes", "hermes-%%s.npz" %% s), {"skill": s})\n'
                    'Crew().save(os.path.join(T, "orion", "crew.npz"), {"kind": "crew"})\n'
                    'Trader(LONG).save(os.path.join(T, "kepler", "trader-base.npz"))\n'
                    'Trader(SHORT).save(os.path.join(T, "kepler", "trader-base-short.npz"))\n') % (sorted(repos.values()), site_models.TRAINED)
            import subprocess
            subprocess.run([sys.executable, '-c', make], check=True)
            self.assertEqual(json.loads(call('/hyperion/models/api/ready')[2])['ready'], {'hermes': True, 'orion': True, 'kepler': True})

            def demo(kind, ask, ip='10.9.9.9'):
                c, h, data = call('/hyperion/models/api/' + kind, 'POST', json.dumps(ask).encode(), headers={'REMOTE_ADDR': ip})
                return c, json.loads(data)
            for skill in site_models.SKILLS:
                c, got = demo('hermes', {'skill': skill, 'day': 2, 'season': 'winter'})
                self.assertEqual(c, 200, (skill, got))
            c, got = demo('orion', {'example': 'repairs'})
            self.assertEqual(c, 200, got)
            self.assertTrue(got['people'] and got['jobs'])
            c, got = demo('orion', {'jobs': 'job,minutes\nfix the sink,40\n', 'people': 'name\nSam\n'})
            self.assertEqual(c, 200, got)
            c, got = demo('orion', {'jobs': '', 'people': 'name\nSam\n'})
            self.assertEqual(c, 400, got)
            self.assertNotIn('/tmp', got['error'])                                 # which table, not where the server kept it
            c, got = demo('kepler', {'market': 3, 'short': True})
            self.assertEqual(c, 200, got)
            self.assertEqual(len(got['dates']), len(got['kepler']))
            self.assertTrue(-1 <= got['today']['hold'] <= 1)
            c, got = demo('kepler', {'prices': 'when,amount\n2020-01-01,5\n'})
            self.assertEqual(c, 400, got)
            self.assertNotIn('/tmp', got['error'])
            self.assertEqual(demo('kepler', {'prices': 'date,close\n2020-01-01,5\n'})[0], 400)
            self.assertEqual(call('/hyperion/models/api/kepler', 'POST', b'x' * (site_models.MAX_BODY + 1))[0], 413)
            codes = [demo('hermes', {'skill': 'home'}, ip='10.8.8.8')[0] for _ in range(site_models.PER_IP + 1)]
            self.assertEqual(codes[-1], 429)                                       # one visitor can't keep the server busy
        finally:
            site_models.DATA, site_models.CODE, site_models.TRAINED = old
            shutil.rmtree(home, ignore_errors=True)

    def test_hyperion_sim_and_model_pages(self):
        # the sim (every model in a situation) and a page for each model, from the catalogue
        import site_models
        code, h, body = call('/hyperion/sim')
        page = body.decode()
        self.assertEqual(code, 200)
        for bit in ('/hyperion/models/api/sim', '/hyperion/models/api/catalogue', '/hyperion/draw.js', 'textContent'):
            self.assertIn(bit, page)
        self.assertNotIn('innerHTML', page)
        self.assertNotRegex(page, r'\{\{\w+\}\}')
        draw = call('/hyperion/draw.js')
        self.assertEqual(draw[0], 200)
        self.assertNotIn('innerHTML', draw[2].decode())
        cat = json.loads(call('/hyperion/models/api/catalogue')[2])
        self.assertEqual([f['slug'] for f in cat['families']], ['kepler', 'hermes', 'orion', 'phaethon', 'phaethon-code', 'euclid'])
        self.assertEqual([L['id'] for L in cat['lines']], ['primal', 'nyx', 'aether', 'lambda', 'ano'])  # Aegis is hidden: never in public
        self.assertEqual([L['status'] for L in cat['lines']], ['trained', 'trained', 'trained', 'next', 'later'])
        for f in cat['families']:                                                    # (Aether's measured results, now it's trained)
            if 'aether' in f['lines']:
                self.assertTrue(f['lines']['aether']['trained'] and f['lines']['aether']['results'], f['slug'])
        self.assertEqual(cat['lines'][3]['icon'], 'lambda')                           # (its mark instead of its name in 3D)
        self.assertEqual(cat['lts'][0]['id'], 'aether-lts')
        self.assertIn('company', [x['id'] for x in cat['situations']])
        self.assertEqual(set(cat['sim']), set(site_models.LINES))
        # one page for every line (the front page's look), and the old page for each model goes to its card there
        c, _, b = call('/hyperion/models')
        self.assertEqual(c, 200)
        page = b.decode()
        self.assertNotIn('innerHTML', page)
        self.assertNotRegex(page, r'\{\{\w+\}\}')
        self.assertNotIn('aegis', page.lower())                                      # (hidden: never here)
        data = json.loads(re.search(r'<script type="application/json" id="lines-data">(.*?)</script>', page, re.S).group(1))
        self.assertEqual([L['id'] for L in data['lines']], ['primal', 'nyx', 'aether', 'lambda', 'ano'])
        self.assertIn('function lambdaMark()', page)
        self.assertIn('/helios/app/', page)
        self.assertIn('/helios/install.sh', page)
        for f in cat['families']:
            if f['slug'] == 'euclid':                                                # (Euclid, the 3D-model maker, starts with Lambda)
                self.assertEqual(set(f['lines']), {'lambda', 'ano'})
            else:
                self.assertEqual(set(f['lines']), {'primal', 'nyx', 'aether', 'lambda', 'ano'})
                self.assertTrue(f['lines']['nyx']['new'])
            self.assertTrue(f['lines']['lambda']['new'])
            self.assertIn(f['slug'], [x['slug'] for x in data['families']])
            c, h, _ = call('/hyperion/models/' + f['slug'])
            self.assertEqual((c, h['Location']), (301, '/hyperion/models#' + f['slug']), f['slug'])
            self.assertIn('href="/hyperion/models#%s"' % f['slug'], call('/hyperion')[2].decode())
        self.assertEqual(call('/hyperion/models/nyx')[2:], (b'',))
        self.assertEqual(call('/hyperion/models/nyx')[1]['Location'], '/hyperion/models#nyx')
        self.assertEqual(call('/hyperion/models/zeus')[0], 404)
        self.assertEqual(call('/hyperion/models/%3Cscript%3E')[0], 404)
        self.assertIn('href="/hyperion/sim"', call('/hyperion')[2].decode())
        # the sim itself, if numpy and the models' code (and hyperion-model-training's) are next to this repo
        old = (site_models.DATA, site_models.CODE, site_models.TRAINED)
        home = tempfile.mkdtemp(prefix='site-sim-')
        site_models.DATA, site_models.CODE, site_models.TRAINED = home, os.path.join(home, 'code'), os.path.join(home, 'trained')
        try:
            self.assertNotEqual(site_models.sim_ready()['primal'], True)
            c, _, b = call('/hyperion/models/api/sim', 'POST', b'{"situation": "storm"}', headers={'REMOTE_ADDR': '10.7.7.7'})
            self.assertEqual(c, 503)
            found = {}
            for folder in list(site_models.REPOS.values()) + [site_models.TRAINING]:
                for name in (folder, folder.lower()):
                    p = os.path.join(os.path.dirname(HERE), name)
                    if os.path.isdir(p):
                        found.setdefault(folder, p)
            try:
                import numpy  # noqa: F401
            except ImportError:
                self.skipTest('numpy isn\'t installed: the sim wasn\'t run')
            if len(found) < 4 or not os.path.isfile(os.path.join(found[site_models.TRAINING], 'simulator', 'run.py')):
                self.skipTest('Kepler, Hermes, Orion and hyperion-model-training (with the sim) aren\'t next to this repo')
            os.makedirs(site_models.CODE)
            for folder, path in found.items():
                os.symlink(path, os.path.join(site_models.CODE, folder))
            make = ('import sys\nsys.path.insert(0, %r)\nsys.path.insert(0, %r)\nfrom test_nyx import pretend_models\npretend_models(%r)\n'
                    % (found[site_models.TRAINING], os.path.join(found[site_models.TRAINING], 'tests'), site_models.TRAINED))
            import subprocess
            subprocess.run([sys.executable, '-c', make], check=True)
            self.assertEqual(site_models.sim_ready(), {'primal': True, 'nyx': 'not on the server yet'})

            def sim(ask, ip='10.6.6.6'):
                c, _, data = call('/hyperion/models/api/sim', 'POST', json.dumps(ask).encode(), headers={'REMOTE_ADDR': ip})
                return c, json.loads(data)
            c, got = sim({'situation': 'storm', 'line': 'primal', 'seed': 2})
            self.assertEqual(c, 200, got)
            self.assertEqual((got['id'], got['line'], got['seed']), ('storm', 'primal', 2))
            self.assertTrue(any(p['family'] == 'orion' for p in got['parts']))
            self.assertEqual(sim({'situation': 'storm', 'line': 'nyx'})[0], 503)        # not on this server
            self.assertEqual(sim({'situation': 'zeus'})[0], 400)
            self.assertEqual(sim({'situation': 'storm', 'line': 'zeus'})[0], 400)
            c, again = sim({'situation': 'storm', 'line': 'primal', 'seed': 2})
            self.assertEqual(again['parts'][0]['score'], got['parts'][0]['score'])        # the same day, the same answer
        finally:
            site_models.DATA, site_models.CODE, site_models.TRAINED = old
            # forget the models' code loaded from this test's folder, so the next test loads it from its own
            sys.path[:] = [p for p in sys.path if not p.startswith(home)]
            for name in list(sys.modules):
                f = getattr(sys.modules[name], '__file__', None) or ''
                if f.startswith(home):
                    del sys.modules[name]
            site_models._cache.clear()
            shutil.rmtree(home, ignore_errors=True)

    def test_goto(self):
        # Go (G, or the Go button): on every page, every place it lists is really there, and never the Lab
        import site_shell
        go = json.loads(site_shell.go_data())
        paths = [p['path'] for p in go['places']]
        self.assertEqual(len(paths), len(set(paths)))
        self.assertTrue({'/', '/hyperion', '/hyperion/try', '/hyperion/forge', '/dice', '/apps', '/scout', '/gossip'} <= set(paths))
        for p in paths + go['main']:
            self.assertEqual(call(p.split('#')[0])[0], 200, p)                          # (a #part never reaches the server)
        for p in go['places']:
            self.assertEqual(call(p['icon'])[0], 200, p['icon'])
            self.assertIn(p['fam'], [f[0] for f in go['families']], p['path'])
        self.assertFalse([p for p in paths if '/lab' in p or 'admin' in p])                  # the Lab is hidden: Go never shows it
        for path in ('/', '/hyperion', '/hyperion/try', '/hyperion/forge', '/dice', '/me', '/door', '/apps', '/scout', '/start', '/gossip', '/nope'):
            page = call(path)[2].decode()
            self.assertIn('window.GOTO=', page, path)
            self.assertIn('window.gotoOpen', page, path)
            self.assertEqual(page.count('window.GOTO='), 1, path)
        for path in ('/', '/hyperion', '/hyperion/try', '/apps', '/scout'):
            self.assertIn('class="goto-btn" data-goto', call(path)[2].decode(), path)       # in the bar along the top
        self.assertIn('class="dk-i dk-side dk-go"', call('/gossip')[2].decode())            # gossip's page has no bar: the dock has it
        self.assertNotIn('dk-go', call('/scout')[2].decode())
        self.assertIn('"typing":true', call('/scout')[2].decode())                          # with the dock, typing finds things
        self.assertIn('"typing":false', call('/hyperion')[2].decode())
        self.assertIn('"keys":false', call('/dice/try')[2].decode())                        # the emulator's keys are its own
        for path in ('/hyperion/lab', '/hyperion/forge/admin'):
            page = call(path, headers={})[2].decode()
            self.assertNotIn('window.GOTO=', page, path)
            self.assertNotIn('data-goto', page, path)
        with open(os.path.join(HERE, 'pages', 'shell', 'go.js')) as f:
            self.assertNotIn("className = 'go'", f.read())                                   # (pages have .go and #go of their own)

    def test_hyperion_forge_email(self):
        # with email on: a code to the address first, updates as it goes, and never a code that matters in an email
        import site_forge
        shutil.rmtree(os.path.join(DATA, 'site-data', 'forge'), ignore_errors=True)
        self.lab_ready()
        sent, real = [], site_forge._smtp_send
        site_forge._smtp_send = lambda cfg, msg: sent.append({'to': msg['To'], 'from': msg['From'], 'subject': msg['Subject'], 'body': msg.get_content()})
        try:
            self.assertEqual(json.loads(call('/hyperion/forge/api/info')[2])['mail'], False)
            site_forge._save_mail({'user': 'forge.bot@gmail.com', 'password': 'abcdabcdabcdabcd', 'owner': 'dhruv@example.com', 'site': 'https://djp7.pythonanywhere.com'})
            self.assertEqual(oct(os.stat(os.path.join(site_forge._home(), 'mail.json')).st_mode & 0o777), '0o600')
            self.assertEqual(json.loads(call('/hyperion/forge/api/info')[2])['mail'], True)
            c, h, _ = call('/hyperion/lab/api/unlock', 'POST', json.dumps({'code': 'copper-otter-nebula-mint-42'}).encode())
            me = {'HTTP_COOKIE': h['Set-Cookie'].split(';')[0]}

            def admin(path, body=None):
                c, h, data = call('/hyperion/forge/api/admin/' + path, 'POST' if body is not None else 'GET', json.dumps(body).encode() if body is not None else b'', headers=me)
                return c, json.loads(data)
            invite = admin('invite', {'label': 'Sam', 'uses': 3})[1]['code']
            worker = {'HTTP_AUTHORIZATION': 'Bearer ' + admin('worker-token', {})[1]['token']}

            def api(path, body, ip='10.4.4.4'):
                c, h, data = call('/hyperion/forge/api/' + path, 'POST', json.dumps(body).encode(), headers={'REMOTE_ADDR': ip})
                return c, json.loads(data)

            def ask(**kw):
                return api('request', dict({'invite': invite, 'title': 'Pong player', 'about': 'Learn to play Pong from the pixels, with PPO.',
                                            'file_name': 'train.py', 'base': 'own', 'hours': 2, 'agree': True, 'email': 'sam@example.com', 'nick': 'Sam'}, **kw))
            self.assertIn('email', ask(email='not-an-address')[1]['error'])
            self.assertIn('email', ask(email='')[1]['error'])
            self.assertEqual(sent, [])
            # the request: no upload token or claim code yet, only an email with a 6-digit code
            c, got = ask()
            self.assertEqual(c, 200, got)
            self.assertEqual((got['verify'], got['sent_to']), (True, 's•••@example.com'))
            self.assertNotIn('claim', got)
            self.assertNotIn('upload', got)
            rid = got['id']
            self.assertEqual((sent[-1]['to'], sent[-1]['from']), ('sam@example.com', 'Hyperion Forge <forge.bot@gmail.com>'))
            code = re.search(r'\b(\d{6})\b', sent[-1]['body']).group(1)
            self.assertIn(code, sent[-1]['subject'])
            m = site_forge.meta(rid)
            self.assertEqual(m['state'], 'verifying')
            self.assertNotIn(code, json.dumps(m))                                     # kept only as a hash
            self.assertEqual(call('/hyperion/forge/api/status/' + rid)[0], 404)
            # a new code waits a minute, and the old one stops working
            self.assertIn('wait', api('resend/' + rid, {})[1])
            site_forge._save(dict(site_forge.meta(rid), sent_at=0))
            c, again = api('resend/' + rid, {})
            self.assertEqual(c, 200, again)
            old, code = code, re.search(r'\b(\d{6})\b', sent[-1]['body']).group(1)
            if old != code:
                c, wrong = api('verify/' + rid, {'code': old})
                self.assertEqual((c, wrong['left']), (403, site_forge.VERIFY_TRIES - 1))
            # the right code: now the upload token and the claim code, shown once
            c, ok = api('verify/' + rid, {'code': code[:3] + ' ' + code[3:]})
            self.assertEqual(c, 200, ok)
            self.assertEqual(api('verify/' + rid, {'code': code})[0], 404)            # once only
            script = b'print("training")\n'
            self.assertEqual(call('/hyperion/forge/api/upload/' + rid, 'PUT', script, headers={'HTTP_X_UPLOAD_TOKEN': ok['upload']})[0], 200)
            subjects = [x['subject'] for x in sent]
            self.assertIn('Got it: Pong player', subjects)
            self.assertIn('Waiting for you: Pong player', subjects)
            self.assertEqual(next(x for x in sent if x['subject'].startswith('Waiting'))['to'], 'dhruv@example.com')
            # approved, training, done: an email each, with the request's page, and never the claim code
            admin('decide/' + rid, {'approve': True, 'note': 'Nice idea.'})
            call('/hyperion/forge/api/worker/next', 'POST', b'{}', headers=worker)
            call('/hyperion/forge/api/worker/result/' + rid, 'PUT', b'PK zip', headers=worker)
            for want in ('Approved: Pong player', 'Training now: Pong player', 'Ready to claim: Pong player'):
                mail = next(x for x in sent if x['subject'] == want)
                self.assertIn('https://djp7.pythonanywhere.com/hyperion/forge?id=' + rid, mail['body'])
                self.assertIn('Hi Sam', mail['body'])
                self.assertNotIn(ok['claim'], mail['body'])
            self.assertIn("Dhruv's note: Nice idea.", next(x for x in sent if x['subject'].startswith('Approved'))['body'])
            self.assertNotIn('email', json.loads(call('/hyperion/forge/api/status/' + rid)[2]))
            self.assertEqual(next(r for r in admin('list')[1]['requests'] if r['id'] == rid)['email'], 's•••@example.com')
            # "no more emails": the address is forgotten (a wrong link does nothing)
            quiet = re.search(r'quiet=([0-9a-f]+)', sent[-1]['body']).group(1)
            self.assertEqual(api('quiet/' + rid, {'t': '0' * 32})[0], 403)
            self.assertEqual(api('quiet/' + rid, {'t': quiet})[0], 200)
            self.assertNotIn('email', site_forge.meta(rid))
            # five wrong codes: the request is gone and the invite gets its go back
            c, got2 = ask(title='Second one', ip='10.4.4.5')
            uses = admin('list')[1]['invites'][0]['uses_left']
            for n in range(site_forge.VERIFY_TRIES):
                c, wrong = api('verify/' + got2['id'], {'code': '%06d' % n if '%06d' % n != code else '999999'}, ip='10.4.4.%d' % (10 + n))
            self.assertTrue(wrong.get('gone'), wrong)
            self.assertIsNone(site_forge.meta(got2['id']))
            self.assertEqual(admin('list')[1]['invites'][0]['uses_left'], uses + 1)
            # a code runs out
            c, got3 = ask(title='Third one', ip='10.4.4.6')
            site_forge._save(dict(site_forge.meta(got3['id']), verify_until=0))
            self.assertTrue(api('verify/' + got3['id'], {'code': '123456'})[1].get('expired'))
            # Gmail saying no: the request isn't made (and the invite isn't used)
            site_forge._smtp_send = lambda cfg, msg: (_ for _ in ()).throw(OSError('535 bad credentials'))
            before = admin('list')[1]['invites'][0]['uses_left']
            c, bad = ask(title='Fourth one', ip='10.4.4.7')
            self.assertEqual(c, 502)
            self.assertEqual(admin('list')[1]['invites'][0]['uses_left'], before)
            self.assertIn('535', open(os.path.join(site_forge._home(), 'mail-errors')).read())
            self.assertNotIn('abcdabcdabcdabcd', open(os.path.join(site_forge._home(), 'mail-errors')).read())
            # the desk: whether email is on, and a test (which says so when it fails)
            lst = admin('list')[1]
            self.assertEqual(lst['mail'], {'on': True, 'from': 'f•••@gmail.com', 'owner': 'd•••@example.com'})
            self.assertEqual(admin('mail-test', {})[0], 502)
            site_forge._smtp_send = lambda cfg, msg: sent.append({'to': msg['To'], 'subject': msg['Subject'], 'body': msg.get_content()})
            self.assertEqual(admin('mail-test', {}), (200, {'ok': True, 'to': 'd•••@example.com', 'error': None}))
            # an email that can't go never stops the Forge itself
            site_forge._smtp_send = lambda cfg, msg: (_ for _ in ()).throw(OSError('no internet'))
            self.assertEqual(admin('delete/' + rid, {})[1], {'ok': True})
        finally:
            site_forge._smtp_send = real
            try:
                os.remove(os.path.join(site_forge._home(), 'mail.json'))
            except OSError:
                pass

    def lab_ready(self):
        import site_hyperion
        shutil.rmtree(site_hyperion._jobs(), ignore_errors=True)   # each test starts with no runs (20 an hour is the limit)
        cfg_path = site_hyperion.config_path()
        os.makedirs(os.path.dirname(cfg_path), exist_ok=True)
        with open(cfg_path, 'w') as f:
            json.dump({'key': 'copper-otter-nebula-mint-42', 'token': 'github_pat_test', 'secret': 'ab' * 32}, f)
        return site_hyperion

    def lab_api(self, path, obj=None, headers=None):
        body = b'' if obj is None else (obj if isinstance(obj, bytes) else json.dumps(obj).encode())
        code, h, data = call('/hyperion/lab/api/' + path, 'POST' if obj is not None else 'GET', body, headers=headers)
        return code, json.loads(data)

    def lab_report(self, job_id, report):
        import hashlib
        import hmac
        body = json.dumps(report).encode()
        sig = hmac.new(('ab' * 32).encode(), job_id.encode() + b'\n' + body, hashlib.sha256).hexdigest()
        return self.lab_api('job/%s/report' % job_id, body, headers={'HTTP_X_LAB_SIGNATURE': sig})[0]

    def test_hyperion_lab_board_and_waveforms(self):
        sh = self.lab_ready()
        asked, real = [], sh.dispatch
        sh.dispatch = lambda cfg, job_id, site, board=False: asked.append(board)
        try:
            code, job = self.lab_api('run', {'key': 'copper-otter-nebula-mint-42', 'which': 'all', 'board': True, 'waves': 'all'})
            self.assertEqual((code, job['board'], job['waves']), (200, True, 'all'))
            code, job2 = self.lab_api('run', {'key': 'copper-otter-nebula-mint-42', 'board': 'yes please', 'waves': 'everything'})
            self.assertEqual((job2['board'], job2['waves']), (False, 'failed'))  # only true turns it on; waves fall back to failed
            self.assertEqual(asked, [True, False])
            code, given = self.lab_api('job/%s/input' % job['id'])
            self.assertEqual((given['board'], given['waves']), (True, 'all'))
        finally:
            sh.dispatch = real

    def test_hyperion_lab_dispatch_works_with_an_older_workflow(self):
        import urllib.error
        sh = self.lab_ready()
        sent, real = [], sh._github

        class Done:
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def fake(cfg, method, path, body=None, timeout=20):
            sent.append(dict(body['inputs']))
            if 'board' in body['inputs']:
                raise urllib.error.HTTPError(path, 422, 'Unprocessable', {}, io.BytesIO(b'{"message": "Unexpected inputs provided: [\\"board\\"]"}'))
            return Done()
        sh._github = fake
        try:
            self.assertIsNone(sh.dispatch(sh.config(), 'x' * 32, 'https://djp7.pythonanywhere.com', True))
        finally:
            sh._github = real
        self.assertEqual([sorted(x) for x in sent], [['board', 'job', 'site'], ['job', 'site']])

    def test_hyperion_lab_saves_a_passing_change(self):
        import urllib.error
        sh = self.lab_ready()
        calls, real_dispatch, real_call = [], sh.dispatch, sh._call

        def github(cfg, method, path, body=None):
            calls.append((method, path, body))
            if path.endswith('/git/commits/' + 'c' * 40):
                return {'tree': {'sha': 'tree0'}}
            if path.endswith('/git/trees'):
                return {'sha': 'tree1'}
            if path.endswith('/git/commits'):
                return {'sha': 'commit1'}
            if path.endswith('/git/refs'):
                return {}
            if path.endswith('/pulls'):
                return {'html_url': 'https://github.com/dpatel7-dev/hyperion/pull/7', 'number': 7}
            raise AssertionError(path)
        sh.dispatch = lambda cfg, job_id, site, board=False: None
        sh._call = github
        key = 'copper-otter-nebula-mint-42'
        change = {'key': key, 'note': 'a  smaller\nsoftmax', 'files': [{'path': 'verilog/softmax_unit.v', 'content': 'module softmax_unit;\nendmodule'}]}
        passed = {'ok': True, 'commit_full': 'c' * 40, 'summary': {'total': 7, 'sim_pass': 7}, 'text': 'HYPERION LAB REPORT\n```x```',
                  'run_url': 'https://github.com/dpatel7-dev/hyperion/actions/runs/1'}
        try:
            # every test, nothing changed: nothing to save
            code, plain = self.lab_api('run', {'key': key, 'which': 'all'})
            self.assertEqual(self.lab_report(plain['id'], passed), 200)
            self.assertEqual(self.lab_api('job/%s/save' % plain['id'], {'key': key})[0], 400)
            # a change that failed can't be saved
            code, bad = self.lab_api('run', change)
            self.assertEqual(self.lab_api('job/%s/save' % bad['id'], {'key': key})[0], 409)  # no report yet
            self.assertEqual(self.lab_report(bad['id'], dict(passed, ok=False)), 200)
            self.assertEqual(self.lab_api('job/%s/save' % bad['id'], {'key': key})[0], 409)
            # nor one from before the Lab knew the whole commit
            code, old = self.lab_api('run', change)
            self.assertEqual(self.lab_report(old['id'], dict(passed, commit_full='abc1234')), 200)
            self.assertEqual(self.lab_api('job/%s/save' % old['id'], {'key': key})[0], 409)
            self.assertEqual(calls, [])
            # one that passed: the wrong key is turned away, the right one makes a pull request
            code, good = self.lab_api('run', change)
            self.assertEqual(self.lab_report(good['id'], passed), 200)
            self.assertEqual(self.lab_api('job/%s/save' % good['id'], {'key': 'nope'})[0], 403)
            self.assertEqual(self.lab_api('job/%s/save' % ('x' * 32), {'key': key})[0], 404)
            code, saved = self.lab_api('job/%s/save' % good['id'], {'key': key})
            self.assertEqual(code, 200, saved)
            self.assertEqual(saved['saved']['number'], 7)
            self.assertTrue(saved['saved']['branch'].startswith('lab/'))
            kinds = [(m, p.split('/hyperion/', 1)[1]) for m, p, b in calls]
            self.assertEqual(kinds, [('GET', 'git/commits/' + 'c' * 40), ('POST', 'git/trees'), ('POST', 'git/commits'), ('POST', 'git/refs'), ('POST', 'pulls')])
            tree = calls[1][2]
            self.assertEqual(tree['base_tree'], 'tree0')
            self.assertEqual(tree['tree'], [{'path': 'verilog/softmax_unit.v', 'mode': '100644', 'type': 'blob', 'content': 'module softmax_unit;\nendmodule\n'}])
            self.assertEqual(calls[2][2]['parents'], ['c' * 40])
            self.assertEqual(calls[3][2], {'ref': 'refs/heads/' + saved['saved']['branch'], 'sha': 'commit1'})
            pr = calls[4][2]
            self.assertEqual((pr['title'], pr['base'], pr['head']), ('a smaller softmax', 'main', saved['saved']['branch']))
            self.assertIn('all 7 tests passed', pr['body'])
            self.assertNotIn('```x```', pr['body'])
            # saving again gives the same pull request, without asking GitHub again
            n = len(calls)
            self.assertEqual(self.lab_api('job/%s/save' % good['id'], {'key': key})[1]['saved']['number'], 7)
            self.assertEqual(len(calls), n)
            self.assertEqual(self.lab_api('job/' + good['id'])[1]['saved']['url'], 'https://github.com/dpatel7-dev/hyperion/pull/7')

            # a token that can't write: words that say how to fix it
            def no_write(cfg, method, path, body=None):
                raise urllib.error.HTTPError(path, 403, 'Forbidden', {}, io.BytesIO(b'{"message": "Resource not accessible by personal access token"}'))
            sh._call = no_write
            code, again = self.lab_api('run', change)
            self.assertEqual(self.lab_report(again['id'], passed), 200)
            code, got = self.lab_api('job/%s/save' % again['id'], {'key': key})
            self.assertEqual(code, 502)
            self.assertIn('Contents and Pull requests', got['error'])
        finally:
            sh.dispatch, sh._call = real_dispatch, real_call

    def test_hyperion_lab_live_terminal(self):
        sh = self.lab_ready()
        real = sh.dispatch
        sh.dispatch = lambda cfg, job_id, site, board=False: None
        key = 'copper-otter-nebula-mint-42'
        try:
            code, job = self.lab_api('run', {'key': key, 'tests': ['UART', 'UART', ' Tang Nano 20K board '], 'board': True})
            self.assertEqual(code, 200, job)
            self.assertEqual(job['tests'], ['UART', 'Tang Nano 20K board'])  # tidied: no repeats, no spaces
            self.assertNotIn('log_keys', json.dumps(job))  # the page never sees the keys
            # each GitHub computer gets its own key, once
            code, run = self.lab_api('job/%s/input?part=run' % job['id'])
            self.assertEqual(run['tests'], ['UART', 'Tang Nano 20K board'])
            self.assertRegex(run['log_key'], r'^[0-9a-f]{32}$')
            self.assertNotIn('log_key', self.lab_api('job/%s/input?part=run' % job['id'])[1])
            self.assertNotIn('log_key', self.lab_api('job/%s/input' % job['id'])[1])
            board = self.lab_api('job/%s/input?part=board' % job['id'])[1]['log_key']
            self.assertNotEqual(board, run['log_key'])

            def post(lines, k):
                body = json.dumps({'lines': lines}).encode()
                code, h, data = call('/hyperion/lab/api/job/%s/log' % job['id'], 'POST', body, headers={'HTTP_X_LAB_LOG_KEY': k})
                return code
            self.assertEqual(post(['nope'], 'f' * 32), 403)
            self.assertEqual(post(['nope'], ''), 403)
            self.assertEqual(post(['✓ SIM   UART  (0.4 s)', 'red \x1b[31mtext\x1b[0m', 'x' * 900], run['log_key']), 200)
            self.assertEqual(post(['[board] building'], board), 200)
            code, got = self.lab_api('job/%s?since=0' % job['id'])
            self.assertEqual(got['log'], ['✓ SIM   UART  (0.4 s)', 'red text', 'x' * 400, '[board] building'])
            self.assertEqual(got['log_count'], 4)
            self.assertEqual(self.lab_api('job/%s?since=3' % job['id'])[1]['log'], ['[board] building'])
            self.assertNotIn('log', self.lab_api('job/' + job['id'])[1])
            # a run that's over takes no more lines
            self.assertEqual(self.lab_report(job['id'], {'ok': True, 'summary': {'total': 2}}), 200)
            self.assertEqual(post(['late'], run['log_key']), 409)
            self.assertEqual(self.lab_api('job/%s?since=0' % job['id'])[1]['log_count'], 4)
            # the board check on its own: no tests; but no tests and no board is nothing to do
            self.assertEqual(self.lab_api('run', {'key': key, 'tests': [], 'board': True})[0], 200)
            self.assertEqual(self.lab_api('run', {'key': key, 'tests': []})[0], 400)
            self.assertEqual(self.lab_api('run', {'key': key, 'tests': 'UART'})[0], 400)
            self.assertEqual(self.lab_api('run', {'key': key, 'tests': ['x'] * 81})[0], 400)
        finally:
            sh.dispatch = real

    def test_hyperion_lab_turns_away_key_guessing(self):
        import site_hyperion
        cfg_path = site_hyperion.config_path()
        os.makedirs(os.path.dirname(cfg_path), exist_ok=True)
        with open(cfg_path, 'w') as f:
            json.dump({'key': 'copper-otter-nebula-mint-42', 'token': 'github_pat_test', 'secret': 'ab' * 32}, f)
        guess = {'HTTP_X_REAL_IP': '203.0.113.9'}
        for n in range(site_hyperion.BAD_KEYS):
            code, h, body = call('/hyperion/lab/api/run', 'POST', json.dumps({'key': 'guess-%d' % n}).encode(), headers=guess)
            self.assertEqual(code, 403)
        code, h, body = call('/hyperion/lab/api/run', 'POST', json.dumps({'key': 'copper-otter-nebula-mint-42'}).encode(), headers=guess)
        self.assertEqual(code, 429)  # even the right key has to wait now

    def test_hyperion_lab_two_repos_and_ping(self):
        sh = self.lab_ready()
        asked, real = [], sh.dispatch
        sh.dispatch = lambda cfg, job_id, site, board=False: asked.append(board)
        key = 'copper-otter-nebula-mint-42'
        try:
            # a board file: it goes with its repo, and the board check comes with it
            hw = {'repo': 'hardware', 'path': 'rtl/hb_uart.v', 'content': 'module hb_uart_rx;\nendmodule\n'}
            chip = {'path': 'verilog/hyperion_tpu.v', 'content': 'module hyperion_tpu;\nendmodule\n'}
            code, job = self.lab_api('run', {'key': key, 'files': [hw, chip]})
            self.assertEqual(code, 200, job)
            self.assertEqual((job['board'], asked[-1]), (True, True))
            self.assertEqual(job['files'], [{'path': 'rtl/hb_uart.v', 'lines': 3, 'repo': 'hardware'}, {'path': 'verilog/hyperion_tpu.v', 'lines': 3}])
            given = self.lab_api('job/%s/input?part=board' % job['id'])[1]
            self.assertEqual([f.get('repo', 'chip') for f in given['files']], ['hardware', 'chip'])
            self.assertEqual(self.lab_api('run', {'key': key, 'files': [hw], 'tests': []})[0], 200)   # a board change on its own
            for bad in ({'repo': 'hardware', 'path': 'verilog/x.v'}, {'repo': 'hardware', 'path': 'tools/board.py'},
                        {'repo': 'hardware', 'path': 'boards/../x.v'}, {'repo': 'chip', 'path': 'rtl/x.v'}, {'repo': 'other', 'path': 'verilog/x.v'}):
                self.assertEqual(self.lab_api('run', {'key': key, 'files': [dict(bad, content='x')]})[0], 400, bad)
            same = dict(hw, repo='hardware')
            self.assertEqual(self.lab_api('run', {'key': key, 'files': [hw, same]})[0], 400)
            self.assertEqual(self.lab_api('run', {'key': key, 'files': [hw, dict(chip, path='rtl/hb_uart.v')]})[0], 400)  # a chip file in rtl/

            # check the connection: a job with nothing to run, and a signed answer
            self.assertEqual(self.lab_api('ping', {'key': 'nope'})[0], 403)
            code, ping = self.lab_api('ping', {'key': key})
            self.assertEqual((code, ping['ping'], ping['board'], ping['which']), (200, True, False, 'none'))
            self.assertTrue(self.lab_api('job/%s/input?part=run' % ping['id'])[1]['ping'])
            self.assertEqual(self.lab_report(ping['id'], {'ok': True, 'ping': True, 'text': 'HYPERION LAB: connection check'}), 200)
            self.assertEqual(self.lab_api('job/' + ping['id'])[1]['state'], 'done')
            # the status says which secret the website has, never the secret
            st = self.lab_api('status')[1]
            self.assertEqual(st['secret_id'], sh.secret_id('ab' * 32))
            self.assertEqual(st['hardware_repo'], 'dpatel7-dev/hyperion-hardware')
            self.assertNotIn('ab' * 32, json.dumps(st))
        finally:
            sh.dispatch = real

    def test_hyperion_lab_explains_a_wrong_secret(self):
        sh = self.lab_ready()
        real = sh.dispatch
        sh.dispatch = lambda cfg, job_id, site, board=False: None
        key = 'copper-otter-nebula-mint-42'
        try:
            code, job = self.lab_api('run', {'key': key, 'which': 'all'})
            body = json.dumps({'ok': True}).encode()
            # a report signed with some other secret: refused, and kept in mind, but the run goes on
            code, got = self.lab_api('job/%s/report' % job['id'], body, headers={'HTTP_X_LAB_SIGNATURE': '0' * 64, 'HTTP_X_LAB_SECRET_ID': '1234abcd'})
            self.assertEqual(code, 403)
            self.assertIn(sh.secret_id('ab' * 32), got['error'])
            now = self.lab_api('job/' + job['id'])[1]
            self.assertEqual((now['state'], now['bad_reports'], now['secret_ids']), ('running' if now['started'] else 'waiting', 1,
                                                                                    {'site': sh.secret_id('ab' * 32), 'github': '1234abcd'}))
            self.assertIn('1234abcd', sh.secret_trouble(sh.load_job(job['id'])))
            # the right report still gets in
            self.assertEqual(self.lab_report(job['id'], {'ok': True}), 200)
            # a connection check with the wrong secret says so straight away
            code, ping = self.lab_api('ping', {'key': key})
            self.lab_api('job/%s/report' % ping['id'], body, headers={'HTTP_X_LAB_SIGNATURE': 'f' * 64, 'HTTP_X_LAB_SECRET_ID': 'not hex!'})
            failed = self.lab_api('job/' + ping['id'])[1]
            self.assertEqual((failed['state'], failed['help'], failed['secret_ids']['github']), ('failed', 'secret', ''))
            self.assertIn('HYPERION_LAB_SECRET', failed['error'])
            self.assertIn('site_hyperion.py show', failed['error'])
        finally:
            sh.dispatch = real
        # a secret pasted with a new line on the end still checks out
        cfg = sh.config()
        cfg['secret'] = ' ' + 'ab' * 32 + '\n'
        with open(sh.config_path(), 'w') as f:
            json.dump(cfg, f)
        sh.dispatch = lambda cfg, job_id, site, board=False: None
        try:
            code, job = self.lab_api('run', {'key': key, 'which': 'all'})
            self.assertEqual(self.lab_report(job['id'], {'ok': True}), 200)
        finally:
            sh.dispatch = real

    def test_hyperion_lab_watches_github(self):
        sh = self.lab_ready()
        real = (sh.dispatch, sh._call, sh._github, sh.TRACKING)
        runs, jobs, cancelled = [], {}, []

        def github(cfg, method, path, body=None):
            if '/workflows/lab.yml/runs?' in path:
                return {'workflow_runs': runs}
            m = re.search(r'/actions/runs/(\d+)/jobs', path)
            if m:
                return {'jobs': jobs.get(int(m.group(1)), [])}
            m = re.search(r'/actions/runs/(\d+)$', path)
            if m:
                return [r for r in runs if r['id'] == int(m.group(1))][0]
            raise AssertionError(path)

        class Done:
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def post(cfg, method, path, body=None, timeout=20):
            cancelled.append(path)
            return Done()
        sh.dispatch = lambda cfg, job_id, site, board=False: None
        sh._call, sh._github, sh.TRACKING = github, post, True
        key = 'copper-otter-nebula-mint-42'
        iso = lambda t: time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))  # noqa: E731
        try:
            code, job = self.lab_api('run', {'key': key, 'which': 'all'})
            made = job['made']
            # GitHub hasn't started it: nothing changes for 5 minutes
            self.assertEqual(sh.track(sh.load_job(job['id']), made + 30)['state'], 'waiting')
            # it's going: the Lab sees which step GitHub is on
            runs.append({'id': 77, 'display_title': 'Hyperion Lab ' + job['id'], 'html_url': 'https://github.com/x/runs/77',
                         'status': 'in_progress', 'conclusion': None, 'created_at': iso(made + 3), 'updated_at': iso(made + 40)})
            jobs[77] = [{'name': 'run', 'status': 'in_progress', 'conclusion': None, 'html_url': 'u', 'started_at': iso(made + 10),
                         'steps': [{'name': 'Install iverilog and yosys', 'status': 'completed', 'conclusion': 'success'},
                                   {'name': 'Run the tests', 'status': 'in_progress', 'conclusion': None}]}]
            got = sh.track(sh.load_job(job['id']), made + 60)
            self.assertEqual((got['state'], got['github']['run_id'], got['github']['jobs'][0]['steps'][1]), ('waiting', 77, ['Run the tests', 'in_progress', None]))
            self.assertEqual(sh.track(sh.load_job(job['id']), made + 65)['github']['looked'], made + 60)   # not again so soon
            # GitHub finished, the send step failed, and no report came: closed, with the reason
            runs[0].update(status='completed', conclusion='failure', updated_at=iso(made + 200))
            jobs[77] = [{'name': 'run', 'status': 'completed', 'conclusion': 'success', 'steps': []},
                        {'name': 'send', 'status': 'completed', 'conclusion': 'failure', 'steps': []}]
            self.assertEqual(sh.track(sh.load_job(job['id']), made + 230)['state'], 'waiting')   # a little longer, for the report
            done = sh.track(sh.load_job(job['id']), made + 300)
            self.assertEqual((done['state'], done['help']), ('failed', 'secret'))
            self.assertIn('ran (GitHub says: success)', done['error'])
            # an old run with no job id in its name: the one that started just after the job
            code, old = self.lab_api('run', {'key': key, 'which': 'all'})
            runs.append({'id': 78, 'display_title': 'Hyperion Lab run', 'html_url': 'h', 'status': 'completed', 'conclusion': 'success',
                         'created_at': iso(old['made'] + 5), 'updated_at': iso(old['made'] + 90)})
            jobs[78] = [{'name': 'run', 'conclusion': 'success'}, {'name': 'send', 'conclusion': 'success'}]
            gone = sh.track(sh.load_job(old['id']), old['made'] + 400)
            self.assertEqual((gone['state'], gone['help'], gone['github']['run_id']), ('failed', 'github', 78))
            # one GitHub never started
            runs.clear()
            code, lost = self.lab_api('run', {'key': key, 'which': 'all'})
            sh.TRACKING = True
            self.assertEqual(sh.track(sh.load_job(lost['id']), lost['made'] + 200)['state'], 'waiting')
            never = sh.track(sh.load_job(lost['id']), lost['made'] + 400)
            self.assertEqual(never['help'], 'github')
            self.assertIn('never started', never['error'])
            # stopping a run: GitHub is told, and a late report is turned away
            code, going = self.lab_api('run', {'key': key, 'which': 'all'})
            runs.append({'id': 79, 'display_title': 'Hyperion Lab ' + going['id'], 'status': 'in_progress', 'created_at': iso(going['made'])})
            self.assertEqual(self.lab_api('job/%s/stop' % going['id'], {'key': 'nope'})[0], 403)
            code, stopped = self.lab_api('job/%s/stop' % going['id'], {'key': key})
            self.assertEqual((code, stopped['state'], stopped['help']), (200, 'failed', 'stopped'))
            self.assertTrue(cancelled[-1].endswith('/actions/runs/79/cancel'))
            self.assertEqual(self.lab_report(going['id'], {'ok': True}), 409)
            self.assertEqual(self.lab_api('job/%s/stop' % going['id'], {'key': key})[0], 409)
        finally:
            sh.dispatch, sh._call, sh._github, sh.TRACKING = real

    def test_hyperion_lab_file_lists_and_saving_to_both_repos(self):
        sh = self.lab_ready()
        calls, real = [], (sh.dispatch, sh._call)

        def github(cfg, method, path, body=None):
            calls.append((method, path, body))
            if path.endswith('/commits/main'):
                return {'sha': 's' * 40}
            if '/git/trees/' in path and method == 'GET':
                return {'tree': [{'path': 'rtl/hb_uart.v', 'type': 'blob'}, {'path': 'rtl', 'type': 'tree'}]}
            if '/git/commits/' in path:
                return {'tree': {'sha': 'tree0'}}
            if path.endswith('/git/trees'):
                return {'sha': 'tree1'}
            if path.endswith('/git/commits'):
                return {'sha': 'commit1'}
            if path.endswith('/git/refs'):
                return {}
            if path.endswith('/pulls'):
                n = len([c for c in calls if c[1].endswith('/pulls')])
                return {'html_url': 'https://github.com/%s/pull/%d' % (path.split('/')[2] + '/' + path.split('/')[3], n), 'number': n}
            raise AssertionError(path)
        sh.dispatch = lambda cfg, job_id, site, board=False: None
        sh._call = github
        key = 'copper-otter-nebula-mint-42'
        try:
            code, tree = self.lab_api('tree?repo=hardware')
            self.assertEqual((code, tree['repo'], tree['paths']), (200, 'dpatel7-dev/hyperion-hardware', ['rtl/hb_uart.v']))
            n = len(calls)
            self.assertEqual(self.lab_api('tree?repo=hardware')[1]['sha'], 's' * 40)
            self.assertEqual(len(calls), n)   # kept for a while: GitHub isn't asked again
            self.assertEqual(self.lab_api('tree?repo=../x')[0], 400)
            calls.clear()
            files = [{'path': 'verilog/hyperion_tpu.v', 'content': 'module a;\nendmodule'},
                     {'repo': 'hardware', 'path': 'rtl/hb_uart.v', 'content': 'module b;\nendmodule'}]
            passed = {'ok': True, 'commit_full': 'c' * 40, 'summary': {'total': 3, 'sim_pass': 3}, 'text': 'REPORT',
                      'board': {'ok': True, 'hw_commit_full': 'd' * 40}}
            code, job = self.lab_api('run', {'key': key, 'files': files, 'note': 'faster uart'})
            self.assertEqual(self.lab_report(job['id'], dict(passed, board={'ok': False, 'hw_commit_full': 'd' * 40})), 200)
            self.assertEqual(self.lab_api('job/%s/save' % job['id'], {'key': key})[0], 409)   # the board check didn't pass
            code, job = self.lab_api('run', {'key': key, 'files': files, 'note': 'faster uart'})
            self.assertEqual(self.lab_report(job['id'], passed), 200)
            code, saved = self.lab_api('job/%s/save' % job['id'], {'key': key})
            self.assertEqual(code, 200, saved)
            self.assertEqual([p['repo'] for p in saved['saved']['prs']], ['dpatel7-dev/hyperion', 'dpatel7-dev/hyperion-hardware'])
            trees = [b for m, p, b in calls if p.endswith('/git/trees')]
            self.assertEqual([[t['path'] for t in x['tree']] for x in trees], [['verilog/hyperion_tpu.v'], ['rtl/hb_uart.v']])
            parents = [b['parents'] for m, p, b in calls if p.endswith('/git/commits')]
            self.assertEqual(parents, [['c' * 40], ['d' * 40]])
        finally:
            sh.dispatch, sh._call = real

    def test_only_get_for_our_pages(self):
        self.assertEqual(call('/tot', 'POST', b'x')[0], 405)




class BotCheck(unittest.TestCase):
    BROWSER = {'HTTP_ACCEPT': 'text/html,application/xhtml+xml,*/*;q=0.8'}

    def solve(self, c, bits):
        import hashlib
        n = 0
        while True:
            d = hashlib.sha256(('%s:%d' % (c, n)).encode()).digest()
            if int.from_bytes(d[:4], 'big') >> (32 - bits) == 0:
                return str(n)
            n += 1

    def test_browsers_get_the_check_first_and_then_the_page(self):
        import re
        code, h, body = call('/tot', headers=self.BROWSER)
        page = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("checking you're a person", page)
        self.assertIn('Tree of Thought', page, 'the real description is on the check page too')
        self.assertIn("var who = 'tot'", page.replace("'{{mascot}}'", ''), 'Rowan for the Tree of Thought page')
        c = re.search(r"c: '([^']+)'", page).group(1)
        s = re.search(r"s: '([^']+)'", page).group(1)
        bits = int(re.search(r'bits: (\d+)', page).group(1))
        # a wrong answer, a forged puzzle and an automated browser are turned away
        bad = json.dumps({'c': c, 's': s, 'n': 'nope'}).encode()
        self.assertEqual(call('/__check', 'POST', bad)[0], 403)
        forged = json.dumps({'c': c + '1', 's': s, 'n': '0'}).encode()
        self.assertEqual(call('/__check', 'POST', forged)[0], 403)
        n = self.solve(c, bits)
        robot = json.dumps({'c': c, 's': s, 'n': n, 'w': True}).encode()
        self.assertEqual(call('/__check', 'POST', robot)[0], 403)
        code, h, body = call('/__check', 'POST', json.dumps({'c': c, 's': s, 'n': n, 'w': False}).encode())
        self.assertEqual(code, 200, body)
        cookie = h['Set-Cookie'].split(';')[0]
        self.assertIn('HttpOnly', h['Set-Cookie'])
        code, h, body = call('/tot', headers=dict(self.BROWSER, HTTP_COOKIE=cookie))
        self.assertNotIn("checking you're a person", body.decode())
        # a tampered cookie doesn't count
        code, h, body = call('/tot', headers=dict(self.BROWSER, HTTP_COOKIE=cookie[:-2] + 'xx'))
        self.assertIn("checking you're a person", body.decode())

    def test_tools_and_apis_never_see_the_check(self):
        for path in ('/tidy/install.sh', '/install.sh', '/pca/install.ps1', '/versions.json', '/robots.txt'):
            code, h, body = call(path, headers=self.BROWSER)
            self.assertNotIn(b"checking you're a person", body, path)
        code, h, body = call('/tot', headers={'HTTP_ACCEPT': '*/*'})  # curl
        self.assertNotIn(b"checking you're a person", body)
        code, h, body = call('/tot', headers=dict(self.BROWSER, HTTP_UPGRADE='websocket'))
        self.assertNotIn(b"checking you're a person", body)


if __name__ == '__main__':
    unittest.main()
