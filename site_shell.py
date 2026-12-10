"""
What every page on the site shares: the dock along the bottom of the screen,
the All apps sheet it opens, and day or night.

The dock is plain links with a picture and a name under each, so it works
even before (or without) any script. The script adds the rest: icons that
grow under the pointer, a note saying what each app does, the All apps sheet
you can search by typing, and the Day / Night switch.

The mascot pictures are turned into tiny images here, from pages/art.js, so
the dock looks the same inside pigeon and gossip (whose pages don't allow
pictures to be drawn by other scripts).
"""

import base64
import html
import json
import os
import re
import struct
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
SHELL = os.path.join(HERE, 'pages', 'shell')

# Every app, in the order the dock shows them. `words` are what someone might
# type in the All apps sheet to find it.
APPS = [
    # ask and learn
    dict(id='scout', blurb='Ask anything, answered from the web', name='scout', c='#7c9cff', group='learn', line='Ask anything. It searches the web and explains the answer, with a link to every source.',
         words='ask question search web answer google research explain find out'),
    dict(id='tot', blurb='Lots of free AIs in one place', name='Tree of Thought', short='tot', c='#8fd16a', group='learn', line='Talk to lots of free AIs in one place. Ask one, or all of them at once.',
         words='ai chat chatbot gpt claude gemini models assistant tree of thought'),
    dict(id='helios', blurb='Every Hyperion model, one place', name='helios', c='#ffc845', group='learn',
         line='Talk to Hyperion\'s own models: they plan a day, charge a fleet, run a building and work out the sums. For you or a company.',
         words='ai hyperion models model kepler hermes orion phaethon agent plan schedule jobs ev car fleet charging building trading portfolio runpod helios'),
    dict(id='flash', blurb='Study cards and practice tests', name='flash', c='#d7f07a', group='learn', line='Study cards that come back just before you\'d forget them, and practice tests.',
         words='study cards flashcards test exam quiz learn school homework revise memorize'),
    dict(id='den', blurb='A friendly code editor for learning', name='den', c='#f0843c', group='learn', line='A friendly code editor in your browser, with a fox who explains things.',
         words='code coding learn editor programming python javascript html ide'),
    dict(id='hey', blurb='Plain words in, Terminal commands out', name='hey', c='#f2c14e', group='learn', line='Say what you want to do in plain words and get the Terminal command.',
         words='command terminal shell help how do i'),
    # talk and share
    dict(id='gossip', blurb='Private chat, calls and files', name='gossip', c='#7cc4ff', group='talk', line='Private chat with friends: messages, calls and files only you two can read.',
         words='chat message messages friends call talk text dm'),
    dict(id='pigeon', blurb='Your own locked drive', name='pigeon', c='#2bc4b2', group='talk', line='Your own locked drive. Send files to your other computers and get files from anyone.',
         words='files drive send share upload storage transfer backup cloud'),
    # files and your mac
    dict(id='tidy', blurb='Sorts a messy folder for you', name='tidy', c='#e8913a', group='mac', line='Sorts a messy folder, like Downloads, into neat folders. Shows you first.',
         words='folder organize organise sort downloads mess messy files clean'),
    dict(id='roomy', blurb='Frees up space, safely', name='roomy', c='#ff7a59', group='mac', line='Frees up space on your computer, safely. Everything goes to the Trash first.',
         words='space disk storage full clean free up room'),
    dict(id='morph', blurb='Turns any file into any other', name='morph', c='#d39cf5', group='mac', line='Turn any file into any other: videos, songs, photos, documents and PDFs.',
         words='convert converter file video photo pdf mp3 mp4 image png jpg heic'),
    dict(id='medic', blurb='Why your Mac is slow, and the fix', name='medic', c='#f6a6b8', group='mac', line='Why your Mac is slow, hot or low on battery, in plain words, with safe fixes.',
         words='slow battery hot fix health mac fan speed'),
    dict(id='shoo', blurb='Blocks ads, YouTube\'s too', name='shoo', c='#d9a877', group='mac', line='Blocks ads, trackers and YouTube\'s ads on every site. No administrator needed.',
         words='ads adblock ad blocker youtube block trackers popups'),
    # every day
    dict(id='hum', blurb='Your music, off to one side', name='hum', c='#f5c431', group='day', line='Your music in a little panel at the side of the screen: files, links, playlists.',
         words='music songs song play playlist audio listen'),
    dict(id='magpie', blurb='Everything you copied, to paste again', name='magpie', c='#6a9be6', group='day', line='Remembers everything you copy, so you can paste something from earlier.',
         words='clipboard copy paste history copied'),
    dict(id='locket', blurb='Your passwords, filled in for you', name='locket', c='#ef6a1f', group='day', line='All your passwords, locked with one. Fills them in on websites, too.',
         words='passwords password login logins vault security keys sign in autofill'),
    dict(id='usual', blurb='Order the usual, quickly', name='usual', c='#ff7a5c', group='day', line='Order the usual: your details, who it\'s for, what to say, and who owes what.',
         words='food order restaurant pizza lunch dinner takeout delivery'),
    dict(id='tinted', blurb='Windows apps on your Mac', name='tinted', c='#ec6f97', group='mac', line='Runs Windows apps on your Mac with Wine: a bottle each, and their own icons in Launchpad.',
         words='windows wine exe msi install run program game crossover whisky parallels bottle pc app mac'),
    # Dice, wherever you are
    dict(id='workstation', blurb='Your Dice, on any Mac', name='Dice Workstation', short='dice', c='#ff707a', group='dice',
         line='A gateway to your Dice PC at home, Dice Cloud, your Cloud PC and your homework, from any Mac. Nothing left behind when you go, and the Mac\'s own rules stay in charge.',
         words='dice diceos desktop workstation mac school laptop os operating system workspace planner files terminal windows'),
    dict(id='dicelink', blurb='Your Dice PC, from anywhere', name='dicelink', c='#8fb6ff', group='dice', line='Use your Dice PC at home from your laptop, anywhere: a sharp picture, sound, keyboard and mouse.',
         words='remote desktop dice diceos pc computer home control screen share wake vnc teamviewer anywhere link'),
    # the menu
    dict(id='pca', blurb='Installs and updates them all', name='pca', c='#b9a6ff', group='menu', line='The menu that installs every app here, opens them, and keeps them up to date.',
         words='install update menu all apps project cli access'),
]
GROUPS = [
    ('learn', 'Ask and learn', 'Answers from the web, lots of AIs, studying, and learning to code.'),
    ('talk', 'Talk and share', 'Messages, calls and files, kept between you and the people you choose.'),
    ('mac', 'Files and your Mac', 'Tidy folders, free up space, convert files, fix a slow Mac, block ads and run Windows apps.'),
    ('day', 'Every day', 'Your music, what you copied, your passwords, and food.'),
    ('dice', 'Dice, wherever you are', 'The DiceOS desktop on your Mac, and your Dice PC at home from anywhere.'),
    ('menu', 'One menu for all of them', 'Installs every app here, opens them, and keeps them up to date.'),
]
BY_ID = {a['id']: a for a in APPS}

# Every page of the site's own (the apps come from APPS), for Go (G, or the Go button, on every page):
# (address, name, what it is, family, picture, colour, more words it can be found by). A family is what
# "close by" means: the pages Go puts first are the ones in the same family as the page you're on.
# (The Lab isn't here: it's hidden. Neither are pages that are only a way to one thing, like a shared file.)
FAMILIES = [('djp7', 'Dhruv'), ('hyperion', 'Hyperion'), ('dice', 'DiceOS'), ('apps', 'The apps')]
PLACES = [
    ('/', 'Home', 'The front page: Hyperion, DiceOS and the apps', 'djp7', 'djp7', '#e2574c', 'front page start main djp7'),
    ('/me', 'Dhruv', 'Who made all of this', 'djp7', 'djp7', '#e2574c', 'about me who made contact'),
    ('/door', 'Everything', 'Every project, in three parts', 'djp7', 'djp7', '#e2574c', 'projects door everything all'),
    ('/hyperion', 'Hyperion', 'The AI chip that learns', 'hyperion', 'hyperion', '#7b8cff', 'chip ai fpga verilog arty models'),
    ('/hyperion/try', 'Try the models', 'Hermes, Orion and Kepler, live', 'hyperion', 'hyperion', '#5fe3c0',
     'live demo models hermes orion kepler trading trader market robot home battery plan crew'),
    ('/hyperion/sim', 'The sim', 'Every model in a storm, a heat wave, a crash, a company\'s day', 'hyperion', 'hyperion', '#5fe3c0',
     'sim simulation situations storm heat crash company fleet scenario all models'),
    ('/hyperion/models', 'The models', 'Every line, newest first: what each model can do, and Helios', 'hyperion', 'hyperion', '#7b8cff',
     'models lines nyx primal aether newest talents helios kepler hermes orion phaethon code'),
    ('/hyperion/models#kepler', 'Kepler', 'Numbers you can trust, and a quant', 'hyperion', 'hyperion', '#8c8cff',
     'model kepler maths calculator trading trader quant portfolio markets primal nyx'),
    ('/hyperion/models#hermes', 'Hermes', 'Quick decisions: homes, cars, buildings, robots', 'hyperion', 'hyperion', '#6ec3ff',
     'model hermes heating battery ev car charging fleet building hvac robot sorting lander primal nyx'),
    ('/hyperion/models#orion', 'Orion', 'Plans: deliveries, and crews\' days', 'hyperion', 'hyperion', '#b58cff',
     'model orion plan planner routes deliveries crew jobs replan schedule primal nyx'),
    ('/hyperion/models#phaethon', 'Phaethon', 'The one you talk to', 'hyperion', 'hyperion', '#f2709a',
     'model phaethon chat language model llm qwen assistant talk primal nyx'),
    ('/hyperion/models#phaethon-code', 'Phaethon Code', 'The coder', 'hyperion', 'hyperion', '#9fd86b',
     'model phaethon code coder coding programming agent primal nyx'),
    ('/hyperion/forge', 'The Forge', 'A model trained for you, by invite', 'hyperion', 'hyperion', '#e2a35c', 'train training request invite forge gpu'),
    ('/dice', 'DiceOS', 'An operating system for a Raspberry Pi or a PC', 'dice', 'dice', '#ff707a', 'os operating system linux raspberry pi pc dice'),
    ('/dice/try', 'Try DiceOS', 'A pretend Raspberry Pi or PC, in your browser', 'dice', 'dice', '#ff707a', 'emulator try demo settings'),
    ('/dice/inputs', 'Inputs', 'DiceOS as a KVM switch, step by step', 'dice', 'dice', '#ff707a', 'kvm switch monitor keyboard mouse inputs'),
    ('/diceweb/', 'DiceWeb', 'The Dice desktop in a browser tab', 'dice', 'dice', '#ff707a', 'desktop web browser windows diceweb'),
    ('/planner', 'Axiom', 'A school planner that works offline', 'dice', '/planner-192.png', '#7c9cff', 'school planner homework calendar classes axiom'),
    ('/apps', 'The apps', 'Every little app, by what it does', 'apps', 'all', '#f2c14e', 'apps terminal all list'),
    ('/start', 'Start here', 'Never used Terminal? A picture guide', 'apps', 'start', '#8fd16a', 'help guide terminal beginner first time how'),
    ('/new', "What's new", 'The newest changes to every app', 'apps', 'new', '#d39cf5', 'changes updates news versions'),
]

# pictures for the dock's own buttons, and for pca (which has no mascot)
ICONS = {
    # DiceOS's die, black and glossy with white spots, as at the top of the DiceOS page
    'die': (['..KKKKKKKK..', '.KkkkkkkkkK.', 'KkWWkkkkkkkK', 'KkWWkkkkkkkK', 'KkkkkkkkkkkK', 'KkkkkWWkkkkK', 'KkkkkWWkkkkK',
             'KkkkkkkkkkkK', 'KkkkkkkkWWkK', 'KkkkkkkkWWkK', '.KkkkkkkkkK.', '..KKKKKKKK..'],
            {'K': '#111113', 'k': '#2a2a30', 'W': '#f6f5f0'}),
    'home': (['.......RR.......', '......RRRR......', '.....RrrrrR.....', '....RRRRRRRR....', '...RrrrrrrrrR...', '..RRRRRRRRRRRR..',
              '.RrrrrrrrrrrrrR.', '..WWWWWWWWWWWW..', '..WbbWWWWWWWWW..', '..WbbWWWWDDWWW..', '..WWWWWWWDdWWW..', '..WWWWWWWDDWWW..',
              'gGGGGGGGGGGGGGGg'],
             {'R': '#e2574c', 'r': '#c4433a', 'W': '#f6efe2', 'b': '#7cc4ff', 'D': '#8a5a3c', 'd': '#f2c14e', 'G': '#74a85a', 'g': '#5a8a45'}),
    'all': (['AAAA.BBBB.CCCC', 'AAAA.BBBB.CCCC', 'AAAA.BBBB.CCCC', 'AAAA.BBBB.CCCC', '..............', 'DDDD.EEEE.FFFF', 'DDDD.EEEE.FFFF',
             'DDDD.EEEE.FFFF', 'DDDD.EEEE.FFFF', '..............', 'GGGG.HHHH.IIII', 'GGGG.HHHH.IIII', 'GGGG.HHHH.IIII', 'GGGG.HHHH.IIII'],
            {'A': '#7c9cff', 'B': '#8fd16a', 'C': '#f2c14e', 'D': '#2bc4b2', 'E': '#ef6a1f', 'F': '#f6a6b8', 'G': '#d39cf5', 'H': '#ff7a59', 'I': '#7cc4ff'}),
    'start': (['..PFFFFFFF......', '..PFFFFFFFFF....', '..PFFfFFFFFFF...', '..PFFFFFFFFF....', '..PFFFFFFF......', '..P.............',
               '..P.............', '..P.............', '..P.............', '..P.............', '.PPP............', 'gGGGGGGGGGGGGGGg'],
              {'P': '#8a8f99', 'F': '#8fd16a', 'f': '#f6efe2', 'G': '#74a85a', 'g': '#5a8a45'}),
    'new': (['...YY....YY...', '..Y..Y..Y..Y..', '...YYYYYYYY...', 'RRRRRRYYRRRRRR', 'RRRRRRYYRRRRRR', 'rrrrrrYYrrrrrr', '.RRRRRYYRRRRR.',
             '.RRRRRYYRRRRR.', '.RRRRRYYRRRRR.', '.RRRRRYYRRRRR.', '.rrrrrYYrrrrr.'],
            {'Y': '#f5c431', 'R': '#d39cf5', 'r': '#a879d6'}),
    'pca': (['KKKKKKKKKKKKKKKK', 'KRKYKGKKKKKKKKKK', 'KKKKKKKKKKKKKKKK', 'Kddddddddddddddk', 'Kd>dBBBBBBdddddk', 'Kddddddddddddddk',
             'KdddPPPPPPPPdddk', 'Kddddddddddddddk', 'KdddOOOOOddddddk', 'Kddddddddddddddk', 'KdddGGGGGGGddddk', 'Kddddddddddddddk', 'kkkkkkkkkkkkkkkk'],
            {'K': '#3a3d4a', 'k': '#2b2d38', 'd': '#17181f', 'R': '#ff6b6b', 'Y': '#f2c14e', 'G': '#8fd16a', '>': '#8fd16a', 'B': '#7cc4ff', 'P': '#d39cf5', 'O': '#f0843c'}),
    # the Dice die (DiceWeb's die3d.js ISO16): the 1 on the left, the 2 on top, the 3 on the right
    'dice': (['......tttt......', '....tttttttt....', '..tttttttttttt..', '.tttPPttttPPttt.', '.llmmttttttmmrr.', '.llllmmttmmrrSS.', '.llllllmmrrrrSS.', '.lllllllrrSSrrr.', '.lllQQllrrSSrrr.', '.lllQQllrrrrrrr.', '.lllllllSSrrrrr.', '...lllllSSrrr...', '.....lllrrr.....', '.......lr.......'],
             {'t': '#3b3b45', 'l': '#2a2a32', 'r': '#1b1b21', 'm': '#5a5a66', 'P': '#f6f6f8', 'Q': '#e4e4e9', 'S': '#c4c4cc'}),
    # the site's own: a bold pixel d, striped with the apps' colours, on a dark tile
    'djp7': (['..........III', '..........III', '..........HHH', '..........HHH', '...GGGGGG.GGG', '..FFFFFFFFFFF', '.EEEE....EEEE',
              'DDDD......DDD', 'DDD.......DDD', 'CCC.......CCC', 'CCC.......CCC', 'BBBB......BBB', '.BBBB....BBBB', '..AAAAAAAAAAA',
              '...AAAAAA.AAA'],
             {'I': '#d39cf5', 'H': '#7c9cff', 'G': '#7cc4ff', 'F': '#2bc4b2', 'E': '#8fd16a', 'D': '#f2c14e', 'C': '#ef6a1f',
              'B': '#ff7a59', 'A': '#f6a6b8'}),
    # Hyperion: the chip, from above. Copper pins, a silver edge, and four blocks inside in Hyperion's colours
    'hyperion': (['...p.p.p.p.p...', '...p.p.p.p.p...', '..CCCCCCCCCCC..', 'ppCkkkkkkkkkCpp', '..CkIIIkMMMkC..', 'ppCkIIIkMMMkCpp',
                  '..CkIIIkMMMkC..', 'ppCkkkkkkkkkCpp', '..CkAAAkRRRkC..', 'ppCkAAAkRRRkCpp', '..CkAAAkRRRkC..', 'ppCkkkkkkkkkCpp',
                  '..CCCCCCCCCCC..', '...p.p.p.p.p...', '...p.p.p.p.p...'],
                 {'p': '#e2a35c', 'C': '#c9cfee', 'k': '#1a2140', 'I': '#7b8cff', 'M': '#5fe3c0', 'A': '#f5c431', 'R': '#ff7aa8'}),
    # the CLI apps: a terminal window with a prompt
    'cli': (['KKKKKKKKKKKKKKKK', 'KrKyKgKTTTTTTTTK', 'KKKKKKKKKKKKKKKK', 'KbbbbbbbbbbbbbbK', 'KbWbbbbbbbbbbbbK', 'KbbWbbbbbbbbbbbK',
             'KbbbWbbbbbbbbbbK', 'KbbWbbbbbbbbbbbK', 'KbWbbbOOOObbbbbK', 'KbbbbbbbbbbbbbbK', 'KbbbbbbbbbbbbbbK', 'KKKKKKKKKKKKKKKK'],
            {'K': '#111113', 'r': '#ff6b6b', 'y': '#f2c14e', 'g': '#8fd16a', 'T': '#3a3a44', 'b': '#1d1d24', 'W': '#eef1ff', 'O': '#ef6a1f'}),
    # Go: a signpost (press G, or the Go button, and every page on the site is a key or two away)
    'go': (['.......PP.......', '..YYYYYYYYYY....', '..YyyyyyyyYYY...', '..YYYYYYYYYYYY..', '..YyyyyyyyYYY...', '..YYYYYYYYYY....',
            '.......PP.......', '....BBBBBBBBBB..', '...BBbbbbbbbBB..', '..BBBBBBBBBBBB..', '...BBbbbbbbbBB..', '....BBBBBBBBBB..',
            '.......PP.......', 'gGGGGGGGGGGGGGGg'],
           {'P': '#8a5a3c', 'Y': '#f2c14e', 'y': '#c99a2e', 'B': '#7cc4ff', 'b': '#4f9fe0', 'G': '#74a85a', 'g': '#5a8a45'}),
    'find': (['..KKKK......', '.KbbbbK.....', 'KbWbbbbK....', 'KbWbbbbK....', 'KbbbbbbK....', 'KbbbbbbK....', '.KbbbbK.....', '..KKKKSS....',
              '......SSS...', '.......SSS..', '........SSS.', '.........SS.'],
             {'K': '#55555f', 'b': '#9fd3ff', 'W': '#ffffff', 'S': '#c08a4a'}),
}

_cache = {}


def _read(path):
    try:
        stamp = os.path.getmtime(path)
    except OSError:
        return ''
    hit = _cache.get(path)
    if not hit or hit[0] != stamp:
        with open(path, encoding='utf-8') as f:
            hit = (stamp, f.read())
        _cache[path] = hit
    return hit[1]


def mascots():
    text = _read(os.path.join(HERE, 'pages', 'art.js'))
    m = re.search(r'const ART = (\{.*?\});\n', text)
    try:
        return json.loads(m.group(1))['mascots'] if m else {}
    except ValueError:
        return {}


# ── little pixel pictures as PNG images ────────────────────────────────────

def _trim(grid):
    w = max(len(r) for r in grid)
    rows = [r.ljust(w, '.') for r in grid]
    cols = [x for x in range(w) if any(r[x] not in '. ' for r in rows)]
    if not cols:
        return ['.']
    rows = [r[cols[0]:cols[-1] + 1] for r in rows]
    while rows and not re.search(r'[^. ]', rows[0]):
        rows.pop(0)
    while rows and not re.search(r'[^. ]', rows[-1]):
        rows.pop()
    return rows


def _rgba(colour):
    c = (colour or '').lstrip('#')
    if len(c) in (3, 4):
        c = ''.join(ch * 2 for ch in c)
    if len(c) == 6:
        c += 'ff'
    try:
        return bytes(int(c[i:i + 2], 16) for i in (0, 2, 4, 6))
    except ValueError:
        return b'\0\0\0\0'


def _png_bytes(w, h, rows):
    """PNG bytes from rows of RGBA bytes (each row w * 4 long)."""
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)
    raw = b''.join(b'\0' + r for r in rows)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))


def _uri(data):
    return 'data:image/png;base64,' + base64.b64encode(data).decode()


def png(grid, ink):
    """A pixel picture as a PNG data address, with its width and height in pixels."""
    rows = _trim(grid)
    w, h = max(len(r) for r in rows), len(rows)
    clear = b'\0\0\0\0'
    return _uri(_png_bytes(w, h, [b''.join(_rgba(ink[ch]) if ch in ink else clear for ch in r.ljust(w, '.')) for r in rows])), w, h


def _mix(colour, other, t):
    a, b = _rgba(colour), _rgba(other)
    return bytes(round(a[i] + (b[i] - a[i]) * t) for i in range(3)) + b'\xff'


def tile(grid, ink, colour=None, size=32, back=None, full=False):
    """A square picture for a browser tab: the pixel art as big as fits, crisp, on a
    rounded tile of a pale version of the colour (or of `back` exactly, or on nothing).
    full: the tile fills the whole square and the art keeps to the middle (a home
    screen's "maskable" icon, which the phone cuts into its own shape)."""
    rows = _trim(grid)
    w, h = max(len(r) for r in rows), len(rows)
    tiled = bool(colour or back)
    canvas = [[b'\0\0\0\0'] * size for _ in range(size)]
    if tiled:
        fill, edge = (_rgba(back), _rgba(back)) if back else (_mix(colour, '#ffffff', 0.62), _mix(colour, '#ffffff', 0.25))
        r = 0 if full else max(2, size // 5)
        for y in range(size):
            for x in range(size):
                cx = r if x < r else size - 1 - r if x > size - 1 - r else x
                cy = r if y < r else size - 1 - r if y > size - 1 - r else y
                if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                    canvas[y][x] = edge if (not back and y >= size - max(2, size // 10)) else fill
    # the room the art gets: the middle 58% of a full-bleed tile; at tab sizes, as much as possible, so
    # the pixels can be whole (a 15-pixel picture is twice as big at 32 with 1 pixel of tile round it);
    # bigger, most of the tile
    box = size * 0.58 if full else size if size <= 16 else size - 2 if size <= 48 else size - 2 * (size // 10 if tiled else 1)
    scale = box / max(w, h)
    if scale >= 1:
        scale = int(scale)   # whole pixels, so it stays crisp
    aw, ah = max(1, int(w * scale)), max(1, int(h * scale))
    ox, oy = (size - aw) // 2, (size - ah) // 2
    for y in range(ah):
        row = rows[min(h - 1, int(y / scale))]
        for x in range(aw):
            cx = int(x / scale)
            ch = row[cx] if cx < len(row) else '.'
            if ch in ink:
                c = _rgba(ink[ch])
                if c[3] and 0 <= oy + y < size and 0 <= ox + x < size:
                    canvas[oy + y][ox + x] = c
    return _png_bytes(size, size, [b''.join(r) for r in canvas])


def _svg(grid, ink, colour=None, back=None):
    """The same tab picture drawn as an SVG: sharp at any size (browsers that take one use it first)."""
    rows = _trim(grid)
    w, h = max(len(r) for r in rows), len(rows)
    tiled = bool(colour or back)
    pad = round(max(w, h) * 0.12, 2) if tiled else 0
    side = max(w, h) + 2 * pad
    ox, oy = pad + (max(w, h) - w) / 2, pad + (max(w, h) - h) / 2
    out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %g %g" shape-rendering="crispEdges">' % (side, side)]
    if tiled:
        fill = back or '#%02x%02x%02x' % tuple(_mix(colour, '#ffffff', 0.62)[:3])
        out.append('<rect width="%g" height="%g" rx="%g" fill="%s"/>' % (side, side, round(side * 0.2, 2), fill))
    for y, row in enumerate(rows):
        x = 0
        while x < len(row):
            ch, run = row[x], 1
            while x + run < len(row) and row[x + run] == ch:
                run += 1
            if ch in ink and _rgba(ink[ch])[3]:
                out.append('<rect x="%g" y="%g" width="%d" height="1" fill="%s"/>' % (ox + x, oy + y, run, ink[ch]))
            x += run
    out.append('</svg>')
    return ''.join(out)


def _ico(pngs):
    """A .ico file holding PNG pictures (what browsers ask /favicon.ico for), smallest first."""
    head = struct.pack('<HHH', 0, 1, len(pngs))
    offset, entries, body = 6 + 16 * len(pngs), b'', b''
    for size, data in pngs:
        entries += struct.pack('<BBBBHHII', size % 256, size % 256, 0, 0, 1, 32, len(data), offset + len(body))
        body += data
    return head + entries + body


# ── the site's own picture: the D (the squares of Pixelify Sans's D, from Dhruv's drawing), with a
# landscape inside it, like the live one on the front page ─────────────────────────────────────────
D_GRID = ['#######....', '#######....', '#########..', '###...###..', '###...#####', '###......##', '###......##', '###......##',
          '###......##', '###......##', '###...#####', '###...###..', '#########..', '#######....', '#######....']
D_W, D_H = 11, 15


def _land(u, v):
    """The colour at (u, v) in a calm day of DiceOS's "hills": sky, the sun, far hills, near hills, a lake."""
    def mix(a, b, t):
        a, b = _rgba(a), _rgba(b)
        return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))
    import math
    if (u - 0.5) ** 2 + ((v - 0.1) * 1.35) ** 2 < 0.07 ** 2:
        return (255, 243, 196)
    far = 0.5 + 0.035 * math.sin(u * 7.0 + 0.6) + 0.02 * math.sin(u * 17.0)
    mid = 0.62 + 0.05 * math.sin(u * 4.4 + 2.2)
    lake = 0.77
    near = 0.86 + 0.03 * math.sin(u * 5.3 + 1.0)
    if v < far:
        t = v / far
        return mix('#5d9fe6', '#a3cdf3', t * 1.6) if t < 0.62 else mix('#a3cdf3', '#e6f2f9', (t - 0.62) / 0.38)
    if v < mid:
        return mix('#94bfae', '#86b5a0', (v - far) / max(1e-3, mid - far))
    if v < lake:
        return (130, 181, 108) if int(u * 40 + v * 13) % 9 else (111, 163, 92)
    if v < near:
        return (91, 150, 196) if int(u * 60) % 7 else (196, 226, 240)
    return (104, 164, 83) if int(u * 30 + v * 50) % 5 else (79, 140, 66)


def _d_full(x, r):
    return 0 <= r < D_H and 0 <= x < D_W and D_GRID[r][x] == '#'


def d_png(size, back=None, full=False):
    """The D, filled with the landscape, as a size x size PNG. back: a tile behind it (a home screen's)."""
    canvas = [[b'\0\0\0\0'] * size for _ in range(size)]
    if back:
        c = _rgba(back)
        r_ = 0 if full else max(2, size // 5)
        for y in range(size):
            for x in range(size):
                cx = r_ if x < r_ else size - 1 - r_ if x > size - 1 - r_ else x
                cy = r_ if y < r_ else size - 1 - r_ if y > size - 1 - r_ else y
                if (x - cx) ** 2 + (y - cy) ** 2 <= r_ * r_:
                    canvas[y][x] = c
    room = size * (0.56 if full else 0.74 if back else 1.0)
    u = max(1, int(room // D_H))                       # whole pixels for each square of the D
    ox, oy = (size - u * D_W) // 2, (size - u * D_H) // 2
    ink = _rgba('#111113')
    edge = u >= 4                                      # an ink line round it, once there's room for one
    for r in range(D_H):
        for x in range(D_W):
            if not _d_full(x, r):
                continue
            for dy in range(u):
                for dx in range(u):
                    px, py = ox + x * u + dx, oy + r * u + dy
                    if edge and ((dx == 0 and not _d_full(x - 1, r)) or (dx == u - 1 and not _d_full(x + 1, r)) or
                                 (dy == 0 and not _d_full(x, r - 1)) or (dy == u - 1 and not _d_full(x, r + 1))):
                        canvas[py][px] = ink
                        continue
                    # the landscape in pixels a quarter of a square (or one pixel, small)
                    step = max(1, u // 4)
                    lx, ly = (x * u + dx) // step * step, (r * u + dy) // step * step
                    canvas[py][px] = bytes(_land(lx / (u * D_W), ly / (u * D_H))) + b'\xff'
    return _png_bytes(size, size, [b''.join(row) for row in canvas])


def d_svg():
    """The D as an SVG: the landscape at 3 pixels a square, an ink edge, crisp at any size."""
    n = 3
    out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="-2 -2 %d %d" shape-rendering="crispEdges">' % (D_W * n + 4, D_H * n + 4)]
    for y in range(D_H * n):
        x = 0
        while x < D_W * n:
            if not _d_full(x // n, y // n):
                x += 1
                continue
            col = _land(x / (D_W * n), y / (D_H * n))
            run = 1
            while x + run < D_W * n and _d_full((x + run) // n, y // n) and _land((x + run) / (D_W * n), y / (D_H * n)) == col:
                run += 1
            out.append('<rect x="%d" y="%d" width="%d" height="1" fill="#%02x%02x%02x"/>' % (x, y, run, *col))
            x += run
    # the edge: a line on every side of a square that has nothing next to it
    for r in range(D_H):
        for x in range(D_W):
            if not _d_full(x, r):
                continue
            X, Y = x * n, r * n
            for cond, (a, b, w, h) in ((not _d_full(x - 1, r), (X, Y, 1, n)), (not _d_full(x + 1, r), (X + n - 1, Y, 1, n)),
                                       (not _d_full(x, r - 1), (X, Y, n, 1)), (not _d_full(x, r + 1), (X, Y + n - 1, n, 1))):
                if cond:
                    out.append('<rect x="%d" y="%d" width="%d" height="%d" fill="#111113"/>' % (a, b, w, h))
    out.append('</svg>')
    return ''.join(out)


def d_mark():
    """(data address, width, height) of a small D, for the top bar's brand."""
    hit = _cache.get('dmark')
    if hit:
        return hit
    u = 2
    rows = []
    for y in range(D_H * u):
        row = b''
        for x in range(D_W * u):
            if _d_full(x // u, y // u):
                edge = ((x % u == 0 and not _d_full(x // u - 1, y // u)) or (x % u == u - 1 and not _d_full(x // u + 1, y // u)) or
                        (y % u == 0 and not _d_full(x // u, y // u - 1)) or (y % u == u - 1 and not _d_full(x // u, y // u + 1)))
                row += _rgba('#111113') if edge else bytes(_land(x / (D_W * u), y / (D_H * u))) + b'\xff'
            else:
                row += b'\0\0\0\0'
        rows.append(row)
    out = ('data:image/png;base64,' + base64.b64encode(_png_bytes(D_W * u, D_H * u, rows)).decode('ascii'), D_W * u, D_H * u)
    _cache['dmark'] = out
    return out


# which picture each page's tab gets: (picture, colour of a pale tile) or (picture, None, the tile's colour exactly)
MAIN_ICON = 'djp7'
TAB = {'home': ('all', None), 'start': ('start', '#8fd16a'), 'new': ('new', '#d39cf5'),
       'djp7': ('djp7', None, '#17171c'), 'door': ('djp7', None, '#17171c'), '': ('djp7', None, '#17171c'), 'me': ('djp7', None, '#17171c'),
       'cli': ('cli', '#ef6a1f'),
       'hyperion': ('hyperion', None, '#0a0d18'), 'emulator': ('dice', None)}
# what a page is called when it's saved to a home screen, where it opens, and its colour there
ICON_PAGES = {'djp7': ('Dhruv', '/', '#f1f0ec'), 'all': ('The apps', '/apps', '#f1f0ec'), 'start': ('Start here', '/start', '#f1f0ec'),
              'new': ("What's new", '/new', '#f1f0ec'), 'hyperion': ('Hyperion', '/hyperion', '#0a0d18'), 'dice': ('DiceOS', '/dice', '#f1f0ec'),
              'workstation': ('Dice Workstation', '/workstation', '#f1f0ec')}


def _icon_art(name):
    """(grid, ink, colour, back) for a picture, by its own name or a page's; None if there's no such picture."""
    if name not in TAB and name not in BY_ID and name not in ICONS and name not in mascots():
        return None
    spec = TAB.get(name, (name, BY_ID[name]['c'] if name in BY_ID else None))
    pic, colour, back = spec[0], spec[1], (spec[2] if len(spec) > 2 else None)
    art = mascots().get(pic)
    grid, ink = (art['grid'], art['ink']) if art else ICONS.get(pic, ICONS['all'])
    return grid, ink, colour, back


def icon_name(here):
    """The name a page's picture files go by (pages with the same picture share them)."""
    spec = TAB.get(here)
    pic = spec[0] if spec else here
    return pic if pic and _icon_art(pic) else MAIN_ICON


def icon_file(path):
    """(bytes, content type) for one of the tab pictures' addresses, or None:
    /favicon.ico, /apple-touch-icon.png, and /icons/<name>.svg, -<size>.png, -maskable.png and .webmanifest."""
    if path == '/favicon.ico':
        name, kind = MAIN_ICON, 'ico'
    elif path == '/apple-touch-icon.png':
        name, kind = MAIN_ICON, '180'
    else:
        m = re.match(r'^/icons/([a-z0-9]+)(?:-(16|32|48|180|192|512|maskable))?\.(png|svg|webmanifest)$', path)
        if not m:
            return None
        name, size, ext = m.groups()
        if (ext == 'png') != bool(size):
            return None
        kind = size or ext
    key = ('iconfile', name, kind)
    stamp = _read(os.path.join(HERE, 'pages', 'art.js'))
    hit = _cache.get(key)
    if hit and hit[0] is stamp:
        return hit[1]
    art = _icon_art(name)
    if not art:
        return None
    grid, ink, colour, back = art
    if name == MAIN_ICON:
        # the D, with its landscape: bare in a tab, on a paper tile on a home screen
        if kind == 'ico':
            out = (_ico([(n, d_png(n)) for n in (16, 32, 48)]), 'image/x-icon')
        elif kind == 'svg':
            out = (d_svg().encode('utf-8'), 'image/svg+xml')
        elif kind == 'maskable':
            out = (d_png(512, '#f1f0ec', full=True), 'image/png')
        elif kind == 'webmanifest':
            pass
        else:
            n = int(kind)
            out = (d_png(n, '#f1f0ec' if n >= 180 else None), 'image/png')
        if kind != 'webmanifest':
            _cache[key] = (stamp, out)
            return out
    if kind == 'ico':
        out = (_ico([(n, tile(grid, ink, colour, n, back)) for n in (16, 32, 48)]), 'image/x-icon')
    elif kind == 'svg':
        out = (_svg(grid, ink, colour, back).encode('utf-8'), 'image/svg+xml')
    elif kind == 'maskable':
        pale = '#%02x%02x%02x' % tuple(_mix(colour, '#ffffff', 0.62)[:3]) if colour else '#f1f0ec'
        out = (tile(grid, ink, None, 512, back or pale, full=True), 'image/png')
    elif kind == 'webmanifest':
        title, start, bg = ICON_PAGES.get(name) or ((BY_ID[name]['name'] if name in BY_ID else name), '/' + name, '#f1f0ec')
        man = {'name': title if name == MAIN_ICON else title + ' · djp7', 'short_name': title, 'start_url': start,
               'display': 'browser', 'background_color': bg, 'theme_color': bg,
               'icons': [{'src': '/icons/%s-192.png' % name, 'sizes': '192x192', 'type': 'image/png'},
                         {'src': '/icons/%s-512.png' % name, 'sizes': '512x512', 'type': 'image/png'},
                         {'src': '/icons/%s-maskable.png' % name, 'sizes': '512x512', 'type': 'image/png', 'purpose': 'maskable'},
                         {'src': '/icons/%s.svg' % name, 'sizes': 'any', 'type': 'image/svg+xml'}]}
        out = (json.dumps(man, ensure_ascii=False).encode('utf-8'), 'application/manifest+json')
    else:
        n = int(kind)
        # a home screen's picture always has a tile behind it (a see-through corner shows up black on a phone)
        out = (tile(grid, ink, colour or (None if back or n < 180 else '#ffffff'), n, back), 'image/png')
    _cache[key] = (stamp, out)
    return out


def favicon(here):
    """<link> tags for this page's tab picture (its app's mascot, or the site's own), in every size and kind:
    the SVG for browsers that take one, PNGs for the rest, a bigger one for iPhones and iPads, and a
    manifest for Android's home screen."""
    n = icon_name(here)
    return ('<link rel="icon" href="/icons/{n}.svg" type="image/svg+xml">'
            '<link rel="icon" href="/icons/{n}-32.png" type="image/png" sizes="32x32">'
            '<link rel="icon" href="/icons/{n}-16.png" type="image/png" sizes="16x16">'
            '<link rel="apple-touch-icon" href="/icons/{n}-180.png" sizes="180x180">'
            '<link rel="manifest" href="/icons/{n}.webmanifest">').format(n=n)


def icons():
    """{id: (data address, width, height)} for every app and the dock's own buttons."""
    stamp = _read(os.path.join(HERE, 'pages', 'art.js'))
    hit = _cache.get('icons')
    if hit and hit[0] is stamp:
        return hit[1]
    out = {}
    art = mascots()
    for a in APPS:
        m = art.get(a['id'])
        if m:
            out[a['id']] = png(m['grid'], m['ink'])
    for key, (grid, ink) in ICONS.items():
        out.setdefault(key, png(grid, ink))
    _cache['icons'] = (stamp, out)
    return out


# ── the dock ───────────────────────────────────────────────────────────────

def _img(icon, cls=''):
    uri, w, h = icon
    return '<img%s src="%s" alt="" style="--w:%d;--h:%d" width="%d" height="%d">' % (
        (' class="%s"' % cls) if cls else '', uri, w, h, w * 2, h * 2)


def _item(href, label, icon, here_is, key, colour='', extra=''):
    return '<a class="dk-i%s" href="%s" data-id="%s"%s%s><span class="dk-ic">%s</span><span class="dk-l">%s</span></a>' % (
        extra, href, key, ' style="--c:%s"' % colour if colour else '', ' aria-current="page"' if here_is else '', _img(icon), html.escape(label))


def dock(here, go_tile=False):
    """go_tile: a Go button in the dock too (for an app's own page, which has no bar along the top)."""
    ic = icons()
    parts = ['<nav class="dk" id="dk" aria-label="Every page on this site"><div class="dk-bar">',
             _item('/', 'Home', ic['home'], here == 'home', 'home', '#e2574c', ' dk-side')]
    if go_tile:
        parts.append('<a class="dk-i dk-side dk-go" href="/apps" data-id="go" data-goto role="button" aria-haspopup="dialog" aria-controls="goto" style="--c:#f2c14e">'
                     '<span class="dk-ic">%s</span><span class="dk-l">Go to</span></a>' % _img(ic['go']))
    parts += ['<a class="dk-i dk-side dk-all" href="/apps#apps" data-id="all" role="button" aria-haspopup="dialog" aria-expanded="false" aria-controls="dk-sheet">'
              '<span class="dk-ic">%s</span><span class="dk-l">All apps</span></a>' % _img(ic['all']),
              '<span class="dk-sep" aria-hidden="true"></span><span class="dk-apps">']
    last = None
    for a in APPS:
        if a['id'] not in ic:
            continue
        if last and a['group'] != last:
            parts.append('<span class="dk-gap" aria-hidden="true"></span>')
        last = a['group']
        parts.append(_item('/' + a['id'], a.get('short', a['name']), ic[a['id']], here == a['id'], a['id'], a['c'],
                           ' dk-app' + (' dk-here' if here == a['id'] else '')))
    parts += ['</span><span class="dk-sep" aria-hidden="true"></span>',
              _item('/dice', 'DiceOS', ic['dice'], here == 'dice', 'dice', '#8a8a96', ' dk-side'),
              _item('/start', 'Start here', ic['start'], here == 'start', 'start', '#8fd16a', ' dk-side'),
              _item('/new', "What's new", ic['new'], here == 'new', 'new', '#d39cf5', ' dk-side dk-new'),
              '</div></nav>']
    return ''.join(parts)


def _data(here, kind):
    apps = [{k: a[k] for k in ('id', 'name', 'c', 'line', 'group', 'words')} for a in APPS]
    names = {k: v.get('name', '') for k, v in mascots().items()}
    for a in apps:
        a['mascot'] = names.get(a['id'], '')
    body = json.dumps({'apps': apps, 'groups': [g[:2] for g in GROUPS], 'here': here, 'kind': kind, 'find': icons()['find'][0]}, separators=(',', ':'))
    return body.replace('</', '<\\/')


# Day or night, set before anything is drawn. Chosen in All apps (Day or Night), or
# (a page drawn for one look only, like the Lab's, says so with data-look-only on <html>)
# Auto: by the time of day. Night is from sunset to sunrise, worked out from the
# date (for about 40 degrees north, the middle of the US and Europe).
CLOCK = ("function(d){d=d||new Date();var y=d.getFullYear(),n=Math.floor((d-new Date(y,0,0))/864e5),"
         "e=23.44*Math.sin(2*Math.PI*(284+n)/365)*Math.PI/180,x=-Math.tan(0.698)*Math.tan(e),"
         "h=Math.acos(Math.max(-1,Math.min(1,x)))*12/Math.PI,"
         "s=d.getTimezoneOffset()<Math.max(new Date(y,0,1).getTimezoneOffset(),new Date(y,6,1).getTimezoneOffset())?1:0,"
         "t=d.getHours()+d.getMinutes()/60;return t<12+s-h||t>=12+s+h}")
LOOK = ("<script>(function(){var r=document.documentElement,l=null,o=r.getAttribute('data-look-only');window.djp7ClockNight=" + CLOCK + ";"
        "try{l=localStorage.getItem('djp7-look')}catch(e){}"
        "r.setAttribute('data-look',o==='light'||o==='dark'?o:l==='dark'?'dark':l==='auto'?(djp7ClockNight()?'dark':'light'):'light');"
        "window.djp7Night=function(){return r.getAttribute('data-look')==='dark'}})()</script>")
LOCK = '<meta name="darkreader-lock">'
FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
         '<link href="https://fonts.googleapis.com/css2?family=Pixelify+Sans:wght@500;700&family=Atkinson+Hyperlegible:wght@400;700&display=swap" rel="stylesheet">')


BAR = [('hyperion', 'Hyperion', '/hyperion'), ('dice', 'DiceOS', '/dice'), ('workstation', 'Workstation', '/workstation'), ('planner', 'Planner', '/planner'), ('home', 'The apps', '/apps'),
       ('start', 'Start here', '/start'), ('new', "What's new", '/new'), ('me', 'Dhruv', '/me')]


GO_BUTTON = ('<button type="button" class="goto-btn" data-goto aria-haspopup="dialog" aria-controls="goto" title="Go anywhere on this site (G)">'
             '<span>Go to</span><kbd>G</kbd></button>')


def go_data(keys=True, typing=False):
    """What Go needs: every place (the site's pages and the apps), and which keys open it here.
    keys: G (and / and Ctrl+K) open it; typing: any other letter opens it too, with that letter
    typed (the pages with the dock, where typing used to search the apps)."""
    if 'go' not in _cache:
        names = {k: v.get('name', '') for k, v in mascots().items()}
        pages = [{'path': p, 'name': n, 'line': line, 'fam': fam, 'icon': pic if pic.startswith('/') else '/icons/%s.svg' % pic, 'c': c, 'words': w}
                 for p, n, line, fam, pic, c, w in PLACES]
        apps = [{'path': '/' + a['id'], 'name': a['name'], 'line': a['blurb'], 'fam': 'dice' if a['group'] == 'dice' else 'apps',
                 'icon': '/icons/%s.svg' % a['id'], 'c': a['c'], 'words': a['words'] + ' ' + names.get(a['id'], '') + ' app', 'app': True}
                for a in APPS]
        _cache['go'] = {'places': pages + apps, 'families': FAMILIES, 'main': ['/', '/hyperion', '/dice', '/apps', '/start', '/new', '/me'],
                        'sign': icons()['go'][0]}
    body = dict(_cache['go'], keys=keys, typing=typing)
    return json.dumps(body, separators=(',', ':')).replace('</', '<\\/')


def topbar(here=''):
    """The bar at the top of every page, as on the DiceOS page: the die and the site's name, and the ways around."""
    uri, w, h = d_mark()
    links = ''.join('<a href="%s"%s%s>%s</a>' % (href, ' aria-current="page"' if key == here else '', ' class="sx"' if key in ('workstation', 'start', 'new', 'me') else '', html.escape(name))
                    for key, name, href in BAR)
    return ('<header class="stop"><a class="brand" href="/" aria-label="djp7, the front page"><img class="pix" src="%s" alt="" width="%d" height="%d">djp7</a>'
            '<nav aria-label="The site">%s</nav>%s</header>' % (uri, w, h, links, GO_BUTTON))


def head(styled, here=''):
    """What goes at the top of <head>: day or night before anything is drawn, the tab's picture, and the styles."""
    css = _read(os.path.join(SHELL, 'dock.css'))
    # the site has a Night of its own (All apps, Day or Night): Dark Reader's own dark colours on top of it are
    # what turn words white on white, so it's asked to leave these pages alone
    if styled:
        return LOOK + LOCK + favicon(here) + FONTS + '<style>' + _read(os.path.join(SHELL, 'site.css')) + '\n' + css + '</style>'
    return LOOK + LOCK + favicon(here) + '<style>' + css + '</style>'


def tail(here, kind, dock_too=True, go='on'):
    """What goes at the end of <body>: Go (every page on the site, a key or two away), then the dock and
    the script that brings it to life. go: 'on', 'button' (the button and the menu, but no keys: a page
    that needs every key for itself), or 'off'."""
    out = ''
    if go != 'off':
        out += '<script>window.GOTO=' + go_data(go == 'on', dock_too and kind == 'page') + ';\n' + _read(os.path.join(SHELL, 'go.js')) + '</script>'
    if dock_too:
        out = dock(here, go_tile=kind != 'page' and go != 'off') + out + '<script>window.DOCK=' + _data(here, kind) + ';\n' + _read(os.path.join(SHELL, 'dock.js')) + '</script>'
    return out


def inject(page, here, kind='page', styled=True, dock=True, go='on'):
    """Add the shell to a whole HTML page. kind: 'page' for this site's own pages;
    'scroll' for a page made by an app that keeps its own look (gossip); 'fit' for an
    app that fills the window and leaves room at the bottom by itself (pigeon).
    styled: whether the page is built on the site's shared styles (pages/shell/site.css).
    go: Go on this page, 'on' (with G), 'button' (no keys) or 'off' (the Lab, which is hidden)."""
    page = re.sub(r'<link rel="icon"[^>]*href="data:,"[^>]*>', '', page)  # an empty "no picture" placeholder (pigeon's)
    top, bottom = head(styled and kind == 'page', here), tail(here, kind, dock, go)
    if re.search(r'<link rel="manifest"', page, re.I):
        top = re.sub(r'<link rel="manifest"[^>]*>', '', top)
    if re.search(r'<link rel="(?:shortcut )?icon"[^>]*href="(?!data:,)', page, re.I):  # a page with a tab picture of its own keeps it
        top = re.sub(r'<link rel="icon"[^>]*>', '', top)
    if kind == 'fit':
        bottom = bottom.replace('<nav class="dk"', '<nav class="dk dk-onapp"', 1)
    # the shared styles go first in <head>, so a page's own styles can change them
    spot = re.search(r'<meta name="viewport"[^>]*>', page, re.I) or re.search(r'<head[^>]*>', page, re.I)
    if spot:
        page = page[:spot.end()] + top + page[spot.end():]
    else:
        bottom = top + bottom
    # the top bar, on every page of the site's own that hasn't a bar of its own (the DiceOS pages, the front door)
    if styled and kind == 'page' and here not in ('dice', 'me', 'emulator') and 'class="dtop"' not in page:
        b = re.search(r'<body[^>]*>', page, re.I)
        if b:
            page = page[:b.end()] + (topbar(here) if go != 'off' else topbar(here).replace(GO_BUTTON, '')) + page[b.end():]
    if re.search(r'</body>', page, re.I):
        idx = [m.start() for m in re.finditer(r'</body>', page, re.I)][-1]
        return page[:idx] + bottom + page[idx:]
    return page + bottom


def neighbours(here):
    """Links to the apps before and after this one, for the bottom of an app's page."""
    ids = [a['id'] for a in APPS]
    if here not in ids:
        return ''
    ic = icons()
    i = ids.index(here)
    out = []
    for cls, label, a in (('prev', 'Previous app', APPS[i - 1]), ('next', 'Next app', APPS[(i + 1) % len(APPS)])):
        uri, w, h = ic[a['id']]
        img = '<img class="pix" src="%s" alt="" width="%d" height="%d">' % (uri, w * 3, h * 3)
        text = '<span><small>%s</small><b>%s</b><em>%s</em></span>' % (label, html.escape(a.get('short', a['name'])), html.escape(a['line']))
        out.append('<a class="%s" href="/%s" style="--pc:%s">%s</a>' % (cls, a['id'], a['c'], img + text if cls == 'prev' else text + img))
    return '<nav class="wrap pn" aria-label="More apps">%s</nav>' % ''.join(out)


def apps_json(version, fresh=()):
    """Every app for the home page: what it is, its version, and whether it's new."""
    names = {k: v.get('name', '') for k, v in mascots().items()}
    out = []
    for a in APPS:
        x = {k: a[k] for k in ('id', 'name', 'c', 'line', 'blurb', 'group', 'words')}
        x.update(short=a.get('short', a['name']), v=version(a['id']), mascot=names.get(a['id'], ''), fresh=a['id'] in fresh)
        if a['id'] not in names:
            x['icon'] = icons()[a['id']][0]
        out.append(x)
    return json.dumps(out, separators=(',', ':')).replace('</', '<\\/')


def groups_json():
    return json.dumps(GROUPS, separators=(',', ':')).replace('</', '<\\/')
