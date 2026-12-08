"""Hyperion's models, live on the website (/hyperion/try and /hyperion/sim): the trained Hermes, Orion and Kepler's
trader, run on the site's own server, the way Hyperion computes (int8, exactly). Phaethon and Phaethon Code are
far too big for a website's server, so they stay on GPUs (RunPod's API).

The models come in lines: Primal (the first batch, December 2026) and Nyx (the next). The live demos run Primal;
the sim runs whichever lines are on the server.

Getting it ready on PythonAnywhere, once, in a Bash console:

    cd ~/project-site
    python3 site_models.py setup            # the models' code (from GitHub), and Primal's trained files (from Hugging Face)
    python3 site_models.py setup nyx        # Nyx's too, once it's trained
    python3 site_models.py show             # what's here, and what isn't

then Reload the web app on the Web tab. `setup` again later updates them. If Hugging Face can't be reached from
the server, `setup` lists the files to upload by hand (on PythonAnywhere's Files page) and where they go.

What the page asks (all JSON):

    GET  /hyperion/models/api/ready     which demos can run
    POST /hyperion/models/api/hermes    {"skill": "home", "day": 3, "season": "winter"}
    POST /hyperion/models/api/orion     {"example": "repairs"}, {"made_up": 7}, or {"jobs": CSV, "people": CSV}
    POST /hyperion/models/api/kepler    {"market": 7} or {"prices": CSV}, and "short": true to allow bets on falls
    POST /hyperion/models/api/sim       {"situation": "storm", "line": "primal", "seed": 1}: every model in it
    GET  /hyperion/models/api/catalogue every model of every line, and the sim's situations (the model pages)

Each address can ask 40 times an hour (and the whole site 600), so the server stays quick for everyone.
"""
import getpass
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get('SITE_MODELS') or os.path.join(os.path.expanduser('~'), 'site-data', 'models')
CODE = os.environ.get('SITE_MODELS_CODE') or os.path.join(DATA, 'code')
TRAINED = os.environ.get('SITE_MODELS_TRAINED') or os.path.join(DATA, 'trained')
HF_REPO = 'dpateldev7/hyperion-models'
HF_REPOS = {'primal': HF_REPO, 'nyx': 'dpateldev7/hyperion-nyx'}
LINES = ('primal', 'nyx')
REPOS = {'kepler': 'Kepler', 'hermes': 'Hermes', 'orion': 'Orion'}
TRAINING = 'hyperion-model-training'                 # the sim, and the lines (its code only: nothing trains here)
CATALOGUE = os.path.join(HERE, 'pages', 'hyperion-models.json')
SKILLS = ('home', 'battery', 'robot', 'sorting', 'lander')
FILES = {'hermes': ['hermes/hermes-%s.npz' % s for s in SKILLS],
         'orion': ['orion/crew.npz'],
         'kepler': ['kepler/trader-base.npz', 'kepler/trader-base-short.npz']}
LINE_FILES = {'primal': [f for fs in FILES.values() for f in fs],
              'nyx': [f for fs in FILES.values() for f in fs] + ['hermes/hermes-ev.npz', 'hermes/hermes-building.npz']}
PER_IP, PER_SITE = 40, 600              # asks an hour
MAX_BODY = 300 * 1024
MAX_JOBS, MAX_PEOPLE, MAX_DAYS = 60, 12, 5000
SEASONS = {'winter': (-4, 6), 'spring': (8, 18), 'summer': (22, 30)}

_lock = threading.Lock()
_cache = {}


# ── finding the models ────────────────────────────────────────────────────────────────────────────────
def repo_dir(name):
    for folder in (REPOS[name], name):
        p = os.path.join(CODE, folder)
        if os.path.isdir(os.path.join(p, name)):
            return p
    return None


def trained(rel):
    p = os.path.join(TRAINED, rel)
    return p if os.path.exists(p) else None


def trained_dir(line):
    """Where a line's trained files are kept: Primal's where they always were, the others beside them."""
    return TRAINED if line == 'primal' else os.path.join(os.path.dirname(TRAINED), 'trained-' + line)


def training_dir():
    p = os.path.join(CODE, TRAINING)
    return p if os.path.isfile(os.path.join(p, 'simulator', 'run.py')) else None


def sim_ready():
    """{line: True, or why the sim can't run it}."""
    try:
        import numpy  # noqa: F401
    except ImportError:
        return {k: 'numpy isn\'t installed for the website\'s Python' for k in LINES}
    out = {}
    for line in LINES:
        if not training_dir() or not all(repo_dir(n) for n in REPOS):
            out[line] = 'the models\' code isn\'t on the server yet'
        elif not any(os.path.exists(os.path.join(trained_dir(line), f)) for f in LINE_FILES[line]):
            out[line] = 'its trained files aren\'t on the server yet' if line == 'primal' else 'not on the server yet'
        else:
            out[line] = True
    return out


def catalogue():
    """Every model of every line, in words (pages/hyperion-models.json), and which lines the sim can run here."""
    with open(CATALOGUE, encoding='utf-8') as f:
        cat = json.load(f)
    cat['sim'] = sim_ready()
    return cat


def ready():
    """{demo: True, or why it can't run}."""
    try:
        import numpy  # noqa: F401
    except ImportError:
        return {k: 'numpy isn\'t installed for the website\'s Python' for k in REPOS}
    out = {}
    for name in REPOS:
        if not repo_dir(name):
            out[name] = '%s\'s code isn\'t on the server yet' % REPOS[name]
            continue
        have = [f for f in FILES[name] if trained(f)]
        need = {'hermes': 1, 'orion': 0, 'kepler': 1}[name]       # Orion plans with its plain rule until crew.npz is there
        out[name] = True if len(have) >= need else 'its trained files aren\'t on the server yet'
    return out


def _engine():
    if 'eng' not in _cache:
        for name in REPOS:
            p = repo_dir(name)
            if p and p not in sys.path:
                sys.path.insert(0, p)
        import hyperion_engine
        _cache['eng'] = hyperion_engine.Engine('numpy')
    return _cache['eng']


def _script(name, repo, file):
    """A model repo's top-level script (like Orion's plan.py), loaded under a name of its own."""
    if name not in _cache:
        _engine()
        spec = importlib.util.spec_from_file_location(name, os.path.join(repo_dir(repo), file))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _cache[name] = mod
    return _cache[name]


def _round(xs, k=3):
    return [round(float(x), k) for x in xs]


def _thin(xs, most=400):
    """Every so many of xs, so a chart gets at most `most` points (the last one always in)."""
    if len(xs) <= most:
        return list(range(len(xs)))
    step = len(xs) / float(most - 1)
    idx = sorted({int(i * step) for i in range(most - 1)} | {len(xs) - 1})
    return idx


# ── Hermes ────────────────────────────────────────────────────────────────────────────────────────────
def _pilot(skill):
    key = 'pilot-' + skill
    if key not in _cache:
        _engine()
        from hermes.policy import Pilot
        path = trained('hermes/hermes-%s.npz' % skill)
        if not path:
            raise LookupError('Hermes\'s %s skill isn\'t on the site yet.' % skill)
        _cache[key] = Pilot.load(path)[0]
    return _cache[key]


def _world_seed(skill, day, season):
    """A world for this day; for home, one in the season asked for."""
    from hermes.skills import Home
    seed = 1000 + 37 * day
    if skill != 'home' or season not in SEASONS:
        return seed
    lo, hi = SEASONS[season]
    for s in range(seed, seed + 2000):
        if lo <= float(Home(1, s).mean_out[0]) <= hi:
            return s
    return seed


def hermes(ask):
    _engine()                                          # (puts the models' code where Python finds it)
    import numpy as np
    from hermes.skills import SKILLS as WORLDS, make
    skill = ask.get('skill', 'home')
    if skill not in SKILLS:
        raise ValueError('Hermes\'s skills are: %s.' % ', '.join(SKILLS))
    day = max(1, min(int(ask.get('day') or 1), 999))
    pilot, eng = _pilot(skill), _engine()
    W = WORLDS[skill]

    def hermes_says(obs, env):
        return pilot.scores(eng, obs).argmax(1)

    if skill in ('sorting', 'lander'):                       # a whole shift (or 64 landings): the totals
        out = {}
        for who, decide in (('hermes', hermes_says), ('rule', W.rule)):
            env = make(skill, 64, seed=1000 + 37 * day)
            while not env.done.all():
                env.step(decide(env.observe(), env))
            out[who] = {'score': float(env.result().mean()), 'report': env.report(), 'shield': int(env.overrides)}
        return {'skill': skill, 'day': day, 'actions': list(W.ACTIONS), **out}

    seed = _world_seed(skill, day, ask.get('season'))
    out = {'skill': skill, 'day': day, 'actions': list(W.ACTIONS)}
    for who, decide in (('hermes', hermes_says), ('rule', W.rule)):
        env = make(skill, 1, seed=seed)
        trace = {k: [] for k in ('a', 'shield')}
        extra = {}
        if skill == 'robot':
            extra = {'table': _round(np.concatenate([env.tc[0], env.th[0]]), 2), 'goal': _round(env.goal[0], 2),
                     'room': float(env.ROOM)}
            trace.update(robot=[], people=[])
        while not env.done.all():
            obs = env.observe()
            want = np.asarray(decide(obs, env)).astype(int)
            safe = env.safe(want.copy())
            if skill == 'home':
                for k, v in (('inside', env.T[0]), ('outside', env.outside()[0]), ('home', env.occupied()[0]),
                             ('price', env.price()[0])):
                    trace.setdefault(k, []).append(round(float(v), 3))
            elif skill == 'battery':
                t = env.t
                for k, v in (('battery', env.soc[0] * 100), ('sun', env.sun[t, 0]), ('use', env.load[t, 0]),
                             ('price', env.buy[t, 0])):
                    trace.setdefault(k, []).append(round(float(v), 3))
            elif skill == 'robot':
                trace['robot'].append(_round(env.pos[0], 2))
                trace['people'].append([_round(p, 2) for p in env.ppl[0]])
            trace['a'].append(int(safe[0]))
            trace['shield'].append(int(safe[0] != want[0]))
            env.step(want)
        if skill == 'robot':
            trace['robot'].append(_round(env.pos[0], 2))
            trace['people'].append([_round(p, 2) for p in env.ppl[0]])
        out[who] = dict(score=float(env.result()[0]), report=env.report(), trace=trace, **extra)
    if skill == 'home':
        mean_out = float(make('home', 1, seed=seed).mean_out[0])
        out['outside_mean'] = round(mean_out, 1)
        out['season'] = next((s for s, (lo, hi) in SEASONS.items() if lo <= mean_out <= hi), 'between seasons')
        out['minutes'] = 5
    elif skill == 'battery':
        out['minutes'] = 15
    else:
        out['seconds'] = 0.1
    return out


# ── Orion ─────────────────────────────────────────────────────────────────────────────────────────────
def _crew():
    if 'crew' not in _cache:
        _engine()
        from orion.crew import Crew
        path = trained('orion/crew.npz')
        _cache['crew'] = Crew.load(path)[0] if path else None
    return _cache['crew']


def _clock(h):
    m = int(round(max(0.0, float(h)) * 60))
    return '%d:%02d' % (m // 60, m % 60)


def orion(ask):
    _engine()                                          # (puts the models' code where Python finds it)
    from orion.crew import made_up, timeline, travelled, why_left, worth
    plan = _script('orion_plan', 'orion', 'plan.py')
    eng = _engine()
    title = ''
    if ask.get('example'):
        ex = ask['example']
        if ex not in ('repairs', 'event'):
            raise ValueError('The examples are "repairs" and "event".')
        folder = os.path.join(repo_dir('orion'), 'examples', ex)
        world = plan.read_jobs(os.path.join(folder, 'jobs.csv'), os.path.join(folder, 'people.csv'))
        title = {'repairs': 'A repair firm\'s day', 'event': 'Setting up a community event'}[ex]
    elif ask.get('jobs') is not None:
        jobs, people = str(ask.get('jobs') or ''), str(ask.get('people') or '')
        if jobs.count('\n') > MAX_JOBS + 1 or people.count('\n') > MAX_PEOPLE + 1:
            raise ValueError('At most %d jobs and %d people here (Orion itself takes as many as you like).' % (MAX_JOBS, MAX_PEOPLE))
        with tempfile.TemporaryDirectory() as t:
            for name, text in (('jobs.csv', jobs), ('people.csv', people)):
                with open(os.path.join(t, name), 'w') as f:
                    f.write(text)
            try:
                world = plan.read_jobs(os.path.join(t, 'jobs.csv'), os.path.join(t, 'people.csv'))
            except (SystemExit, ValueError) as e:              # say which table, not where it was kept for a moment
                raise ValueError(str(e).replace(t + os.sep, '') or 'Orion couldn\'t read those tables.')
        title = 'Your day'
    else:
        n = max(1, min(int(ask.get('made_up') or 1), 9999))
        world = made_up(5000 + n)
        title = 'A made-up day (#%d)' % n
    seqs, plain, by = plan.plan_jobs(world, _crew(), eng)
    when, _ = timeline(world, seqs)
    people = []
    for w, seq in enumerate(seqs):
        c = world.crew[w]
        rows, prev = [], world.home[w]
        for j in seq:
            _, s, e = when[j]
            go = world.go(prev, world.place[j])
            rows.append({'job': world.jobs[j]['name'], 'start': round(s, 3), 'end': round(e, 3), 'skill': world.skill[j],
                         'priority': int(world.pri[j]), 'travel': round(go * 60), 'from': _clock(s), 'to': _clock(e)})
            if world.place[j] >= 0:
                prev = world.place[j]
        people.append({'name': c['name'], 'skills': sorted(c['skills']), 'start': float(world.start[w]), 'end': float(world.end[w]),
                       'back': round(float(when[('back', w)]), 3), 'jobs': rows})
    left = [{'job': world.jobs[j]['name'], 'priority': int(world.pri[j]), 'why': why}
            for j, why in sorted(why_left(world, seqs).items(), key=lambda x: -world.pri[x[0]])]
    done = [j for s in seqs for j in s]
    return {'title': title, 'by': 'Orion' if by == 'Orion' else 'the plain rule', 'people': people, 'left': left,
            'done': len(done), 'jobs': world.n, 'worth': round(100 * float(worth(world.pri[done]).sum()) / world.total, 1) if done else 0.0,
            'travel': round(travelled(world, seqs), 2), 'rule_done': sum(len(s) for s in plain),
            'rule_travel': round(travelled(world, plain), 2), 'places': bool(world.travel.size > 1)}


# ── Kepler's trader ───────────────────────────────────────────────────────────────────────────────────
def _trader(short):
    key = 'trader-short' if short else 'trader'
    if key not in _cache:
        _engine()
        from kepler.trader import Trader
        path = trained('kepler/trader-base-short.npz' if short else 'kepler/trader-base.npz')
        if not path:
            raise LookupError('Kepler\'s trader isn\'t on the site yet.')
        _cache[key] = Trader.load(path)[0]
    return _cache[key]


def kepler(ask):
    _engine()                                          # (puts the models' code where Python finds it)
    import numpy as np
    from kepler import market
    from kepler.trader import decide, hold_all, run
    trade = _script('kepler_trade', 'kepler', 'trade.py')
    eng = _engine()
    short = bool(ask.get('short'))
    t = _trader(short)
    if ask.get('prices'):
        text = str(ask['prices'])
        if text.count('\n') > MAX_DAYS:
            raise ValueError('At most %d days of prices here.' % MAX_DAYS)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'prices.csv')
            with open(p, 'w') as f:
                f.write(text)
            try:
                prices = market.read(p, name='your prices')
            except ValueError as e:                            # (market.read names the file it read)
                raise ValueError(str(e).replace(p, 'your prices') or 'Kepler couldn\'t read those prices.')
        made = False
    else:
        n = max(1, min(int(ask.get('market') or 1), 9999))
        prices = market.made_up(market.WARM + 500 + 1, seed=9000 + n, name='made-up market #%d' % n)
        made = True
    f = market.features(prices)
    days = f[market.WARM:-1]
    close = prices.close[market.WARM:]
    mine, hold = run(t, eng, days, close), hold_all(close)
    idx = decide(t.scores(eng, f[market.WARM:]), t.cash)
    now = int(idx[-1])
    reasons, runner = trade.why(t, eng, f[-1], now)
    keep = _thin(range(mine.days))
    dates = prices.dates[market.WARM + 1:]
    out = {'name': prices.name, 'made_up': made, 'short': short,
           'dates': [str(dates[i]) for i in keep], 'kepler': _round(100 * mine.equity[keep], 2),
           'hold': _round(100 * hold.equity[keep], 2), 'held': _round(mine.held[keep], 2),
           'mine': mine.summary(), 'buy_and_hold': hold.summary(),
           'today': {'date': str(prices.dates[-1]), 'close': round(float(prices.close[-1]), 2), 'hold': t.choices[now],
                     'words': trade.words(t.choices[now]), 'instead_of': trade.words(t.choices[runner]),
                     'why': [{'what': n, 'value': round(v, 2)} for n, v, _ in reasons]}}
    if made:
        moods = list(prices.moods[market.WARM + 1:])
        out['moods'] = [moods[i] for i in keep]
    return out


# ── the sim: every model in a situation ──────────────────────────────────────────────────────────────
def sim(ask):
    sit = str(ask.get('situation') or 'ordinary')
    line = str(ask.get('line') or 'primal').lower()
    if line not in LINES:
        raise ValueError('The lines are: %s.' % ', '.join(LINES))
    seed = max(1, min(int(ask.get('seed') or 1), 999))
    can = sim_ready()[line]
    if can is not True:
        raise LookupError('The sim can\'t run %s here: %s.' % (line.capitalize(), can))
    _engine()                                          # (the models' code, where Python finds it)
    root = training_dir()
    if root not in sys.path:
        sys.path.insert(0, root)
    from simulator.situations import SITUATIONS
    if sit not in SITUATIONS:
        raise ValueError('The situations are: %s.' % ', '.join(SITUATIONS))
    folder = trained_dir(line)
    stamp = sum(int(os.path.getmtime(os.path.join(folder, f))) for f in LINE_FILES[line] if os.path.exists(os.path.join(folder, f)))
    key = ('sim', sit, line, seed, stamp)
    if key not in _cache:
        from simulator.models import Models
        from simulator.run import run
        models = _cache.get(('models', line, stamp))
        if models is None:
            models = _cache[('models', line, stamp)] = Models(folder, line)
        for k in [k for k in _cache if isinstance(k, tuple) and k[0] == 'sim'][:-40]:      # keep the last 40 runs
            del _cache[k]
        _cache[key] = run(sit, models, seed=seed)
    return dict(_cache[key])


# ── the web side ──────────────────────────────────────────────────────────────────────────────────────
def _send(start_response, status, obj):
    body = json.dumps(obj).encode()
    start_response(status, [('Content-Type', 'application/json'), ('Content-Length', str(len(body))),
                            ('Cache-Control', 'no-store'), ('X-Content-Type-Options', 'nosniff')])
    return [body]


def _too_many(ip, now):
    path = os.path.join(DATA, 'asks.json')
    with _lock:
        try:
            with open(path) as f:
                seen = json.load(f)
        except (OSError, ValueError):
            seen = {}
        seen = {k: [x for x in v if now - x < 3600] for k, v in seen.items()}
        seen = {k: v for k, v in seen.items() if v}
        if len(seen.get(ip, [])) >= PER_IP or sum(len(v) for v in seen.values()) >= PER_SITE:
            return True
        seen.setdefault(ip, []).append(now)
        os.makedirs(DATA, exist_ok=True)
        tmp = path + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(seen, f)
        os.replace(tmp, path)
    return False


def route(environ, start_response, path, method):
    """/hyperion/models/api/…"""
    rest = path[len('/hyperion/models/api/'):].strip('/')
    if rest == 'ready' and method in ('GET', 'HEAD'):
        return _send(start_response, '200 OK', {'ready': ready(), 'skills': list(SKILLS), 'sim': sim_ready()})
    if rest == 'catalogue' and method in ('GET', 'HEAD'):
        return _send(start_response, '200 OK', catalogue())
    demos = {'hermes': hermes, 'orion': orion, 'kepler': kepler, 'sim': sim}
    if rest not in demos or method != 'POST':
        return _send(start_response, '404 Not Found', {'error': 'Not here.'})
    can = ready().get(rest) if rest != 'sim' else True          # (the sim says for itself which lines it can run)
    if can is not True:
        return _send(start_response, '503 Service Unavailable', {'error': '%s isn\'t ready on this website: %s.' % (rest.capitalize(), can)})
    ip = (environ.get('HTTP_X_REAL_IP') or environ.get('REMOTE_ADDR') or '?').split(',')[0].strip()
    if _too_many(ip, time.time()):
        return _send(start_response, '429 Too Many Requests', {'error': 'That\'s a lot of tries for one hour: have a rest and come back.'})
    try:
        size = int(environ.get('CONTENT_LENGTH') or 0)
    except ValueError:
        size = 0
    if size > MAX_BODY:
        return _send(start_response, '413 Payload Too Large', {'error': 'That\'s too much to send here (at most 300 KB).'})
    try:
        ask = json.loads(environ['wsgi.input'].read(size).decode('utf-8') or '{}') if size else {}
        if not isinstance(ask, dict):
            raise ValueError
    except (ValueError, UnicodeDecodeError):
        return _send(start_response, '400 Bad Request', {'error': 'That wasn\'t JSON.'})
    t0 = time.time()
    try:
        with _lock:                                     # one demo at a time: the server is small
            out = demos[rest](ask)
    except (ValueError, TypeError) as e:
        return _send(start_response, '400 Bad Request', {'error': str(e) or 'That didn\'t make sense to it.'})
    except SystemExit as e:                             # (the models' own CSV readers say what's wrong this way)
        return _send(start_response, '400 Bad Request', {'error': str(e)})
    except LookupError as e:
        return _send(start_response, '503 Service Unavailable', {'error': str(e)})
    out['seconds_taken'] = round(time.time() - t0, 2)
    return _send(start_response, '200 OK', out)


# ── setting it up (python3 site_models.py setup) ─────────────────────────────────────────────────────
def _git(args, cwd=None):
    return subprocess.run(['git'] + args, cwd=cwd, capture_output=True, text=True, timeout=300)


def get_code():
    os.makedirs(CODE, exist_ok=True)
    for folder in list(REPOS.values()) + [TRAINING]:
        p = os.path.join(CODE, folder)
        if os.path.isdir(os.path.join(p, '.git')):
            r = _git(['pull', '--ff-only', '-q'], cwd=p)
            print('  %-7s %s' % (folder, 'updated' if r.returncode == 0 else 'couldn\'t update: ' + r.stderr.strip()[:120]))
        else:
            r = _git(['clone', '-q', '--depth', '1', 'https://github.com/dpatel7-dev/%s' % folder, p])
            print('  %-7s %s' % (folder, 'got it' if r.returncode == 0 else 'couldn\'t get it: ' + r.stderr.strip()[:120]))


class _AuthOnlyOnHF(urllib.request.HTTPRedirectHandler):
    """Hugging Face sends the big files from another address (a signed link): the token goes to huggingface.co only."""

    def __init__(self, token):
        self.token = token

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and self.token and urllib.parse.urlparse(newurl).hostname == 'huggingface.co':
            new.add_unredirected_header('Authorization', 'Bearer ' + self.token)
        return new


def fetch(token, repo=HF_REPO, files=None, into=None):
    """The trained files from Hugging Face. Returns the ones it couldn't get."""
    missing = []
    into = into or TRAINED
    for rel in files or [f for fs in FILES.values() for f in fs]:
        req = urllib.request.Request('https://huggingface.co/%s/resolve/main/%s' % (repo, rel))
        if token:
            req.add_unredirected_header('Authorization', 'Bearer ' + token)
        dst = os.path.join(into, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        try:
            with urllib.request.build_opener(_AuthOnlyOnHF(token)).open(req, timeout=120) as r, open(dst + '.part', 'wb') as f:
                while True:
                    block = r.read(1 << 20)
                    if not block:
                        break
                    f.write(block)
            os.replace(dst + '.part', dst)
            print('  got %s (%d KB)' % (rel, os.path.getsize(dst) // 1024))
        except (urllib.error.URLError, OSError) as e:
            code = getattr(e, 'code', None)
            why = {401: 'the token was refused', 403: 'not allowed (from this server, or with this token)',
                   404: 'it isn\'t in %s' % repo}.get(code, str(getattr(e, 'reason', e))[:100])
            print('  couldn\'t get %s: %s' % (rel, why))
            missing.append(rel)
            try:
                os.remove(dst + '.part')
            except OSError:
                pass
    return missing


def show():
    print('Code (in %s):' % CODE)
    for name, folder in REPOS.items():
        p = repo_dir(name)
        print('  %-7s %s' % (folder, p if p else 'missing'))
    print('Trained files (in %s):' % TRAINED)
    for name, files in FILES.items():
        for rel in files:
            print('  %-32s %s' % (rel, 'here' if trained(rel) else 'missing'))
    print('The demos:')
    for name, ok in ready().items():
        print('  %-7s %s' % (name, 'ready' if ok is True else ok))
    print('The sim (%s):' % (training_dir() or 'its code is missing'))
    for line, ok in sim_ready().items():
        print('  %-7s %s' % (line, 'ready' if ok is True else ok))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    what = argv[0] if argv else 'show'
    if what == 'setup':
        line = (argv[1] if len(argv) > 1 else 'primal').lower()
        if line not in LINES:
            print('The lines are: %s' % ', '.join(LINES))
            return 1
        try:
            import numpy  # noqa: F401
        except ImportError:
            print('First, numpy for the website\'s Python: pip3 install --user numpy   (then run this again)')
            return 1
        print('Getting the models\' code from GitHub...')
        get_code()
        repo, into = HF_REPOS[line], trained_dir(line)
        print('Getting %s\'s trained files from Hugging Face (%s, which is private)...' % (line.capitalize(), repo))
        token = os.environ.get('HF_TOKEN') or getpass.getpass('A Hugging Face token that can read it (it isn\'t kept): ').strip()
        missing = fetch(token, repo, LINE_FILES[line], into)
        if missing:
            print('\nSome files couldn\'t be fetched from here. Upload them by hand instead:')
            print('  1. On your computer, open huggingface.co/%s → Files, and download each one below.' % repo)
            print('  2. On PythonAnywhere, open the Files tab, go to the folder shown, and use "Upload a file".')
            for rel in missing:
                print('     %-32s → %s' % (rel, os.path.dirname(os.path.join(into, rel))))
        print()
        show()
        print('\nThen Reload the web app (the Web tab).')
        return 0
    if what == 'show':
        show()
        return 0
    print(__doc__)
    return 1


if __name__ == '__main__':
    sys.exit(main())
