/* The Hyperion Lab: every file of Hyperion and of the board it runs on, an editor, a terminal, and the
   tests on GitHub.

   Two repos: the chip (dpatel7-dev/hyperion) and the board (dpatel7-dev/hyperion-hardware). The board's
   files live under "hardware/" here. The file lists come from the website (it asks GitHub, with its
   token, and keeps them a couple of minutes), or straight from GitHub's API if the website can't; the
   files themselves from raw.githubusercontent.com, at the newest commit on main. What you change stays
   in this browser (localStorage) until a run sends it to GitHub, or Save to GitHub makes it a pull request.

   Runs go through the website (/hyperion/lab/api/, site_hyperion.py): it checks the Lab key, asks GitHub
   to start the Lab workflow, and keeps the run. While GitHub works, its computers send lines for the
   terminal (?since=N gets the new ones), and the website looks at the run on GitHub too (which step
   it's on: the GitHub panel). At the end the signed report comes back, and the Tests, Report, Board and
   Waves panels fill in. If no report comes, the website says why (nearly always: the Lab secret). */
(function () {
  'use strict';
  const $ = (s, root) => (root || document).querySelector(s);
  const $$ = (s, root) => [...(root || document).querySelectorAll(s)];
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
  const API = '/hyperion/lab/api/';
  const PATH_OK = /^(verilog|simulation)\/[A-Za-z0-9_][A-Za-z0-9_.-]{0,80}\.v$/;
  const HW_OK = /^hardware\/(rtl|sim|boards\/[a-z0-9_]{1,40})\/[A-Za-z0-9_][A-Za-z0-9_.-]{0,80}\.(v|lpf|xdc)$/;   // the board's files, under hardware/
  const store = {
    get(k, d) { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* private mode, or full */ } },
    del(k) { try { localStorage.removeItem(k); } catch (e) { /* private mode */ } },
  };
  const session = {
    get(k) { try { return JSON.parse(sessionStorage.getItem(k)); } catch (e) { return null; } },
    set(k, v) { try { sessionStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* full */ } },
  };
  const S = {
    repo: 'dpatel7-dev/hyperion', hwRepo: 'dpatel7-dev/hyperion-hardware', ready: null, sha: '', message: '', hwSha: '', hwMessage: '', files: [], tests: [], text: {},
    changes: store.get('hyperion-lab-changes', {}), open: store.get('hyperion-lab-open', []), active: 'welcome',
    settings: Object.assign({ synth: true, board: true, waves: 'failed' }, store.get('hyperion-lab-settings', {})),
    key: store.get('hyperion-lab-key', '') || '', remember: store.get('hyperion-lab-remember', true),
    folders: store.get('hyperion-lab-folders', { verilog: true, hardware: true, 'hardware/rtl': true }), job: null, watching: null, logN: 0, seen: null,
    unlocked: document.body.dataset.unlocked === '1',
    hinted: false, fresh: false, timer: null, ghSteps: '', bell: store.get('hyperion-lab-bell', false), secretId: '', lastPing: store.get('hyperion-lab-ping', null),
  };
  const signedIn = () => !!S.key || S.unlocked;   // the Sigil unlocked this browser (a cookie the website checks)
  const FCOL = { v: 'var(--indigo)', tb: 'var(--mint)', py: 'var(--amber)', sh: 'var(--leaf, #3f9d3a)', md: 'var(--faint)', yml: 'var(--rose)', cst: 'var(--copper)', lpf: 'var(--copper)', xdc: 'var(--copper)', ipynb: 'var(--violet)', other: 'var(--faint)' };

  // ── little helpers ─────────────────────────────────────────────────────────────────────────────
  const editable = (p) => PATH_OK.test(p) || HW_OK.test(p);
  const isHw = (p) => p.startsWith('hardware/');
  const inRepo = (p) => (isHw(p) ? p.slice(9) : p);                 // the path inside its own repo
  const repoOf = (p) => (isHw(p) ? S.hwRepo : S.repo);
  const shaOf = (p) => (isHw(p) ? S.hwSha : S.sha);
  const ghFile = (p) => 'https://github.com/' + repoOf(p) + '/blob/' + (shaOf(p) || 'main') + '/' + inRepo(p);
  const ext = (p) => { if (/^(simulation|hardware\/sim)\/.*\.v$/.test(p)) return 'tb'; const m = /\.([a-z]+)$/.exec(p); return m ? (FCOL[m[1]] ? m[1] : m[1] === 'yaml' ? 'yml' : 'other') : 'other'; };
  const colorOf = (p) => FCOL[ext(p)] || FCOL.other;
  const base = (p) => p.split('/').pop();
  const mmss = (s) => Math.floor(s / 60) + ':' + String(Math.max(0, Math.floor(s)) % 60).padStart(2, '0');
  const when = (t) => new Date(t * 1000).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
  let toastTimer = 0;
  function toast(text) { const t = $('#toast'); t.textContent = text; t.classList.add('on'); clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove('on'), 2600); }
  function saveChanges() { store.set('hyperion-lab-changes', S.changes); }
  function current(path) { return S.changes[path] ? S.changes[path].text : S.text[path]; }
  function copyText(text) {
    return new Promise((ok) => {
      const fallback = () => { const t = el('textarea'); t.value = text; t.style.position = 'fixed'; t.style.opacity = '0'; document.body.appendChild(t); t.select(); try { document.execCommand('copy'); } catch (e) { /* nothing */ } t.remove(); ok(); };
      if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(text).then(ok, fallback); else fallback();
    });
  }

  // ── the look: day or night, like the rest of the site ─────────────────────────────────────────
  const lookBtn = $('#look-btn');
  function showLook() { const night = document.documentElement.getAttribute('data-look') === 'dark'; lookBtn.textContent = night ? '☾ Night' : '☀ Day'; }
  function setLook(look) {
    try { localStorage.setItem('djp7-look', look); } catch (e) { /* private mode */ }
    const night = look === 'dark' || (look === 'auto' && typeof djp7ClockNight === 'function' && djp7ClockNight());
    document.documentElement.setAttribute('data-look', night ? 'dark' : 'light');
    showLook(); redrawWaves();
  }
  lookBtn.addEventListener('click', () => setLook(document.documentElement.getAttribute('data-look') === 'dark' ? 'light' : 'dark'));
  showLook();

  // the little chip in the corner, in pixels
  (function logo() {
    const g = $('#logo').getContext('2d'), C = ['#7b8cff', '#5fe3c0', '#f5c431', '#ff7aa8'];
    g.fillStyle = '#e2a35c';
    for (let i = 3; i < 13; i += 2) { g.fillRect(i, 0, 1, 2); g.fillRect(i, 14, 1, 2); g.fillRect(0, i, 2, 1); g.fillRect(14, i, 2, 1); }
    g.fillStyle = '#141728'; g.fillRect(2, 2, 12, 12);
    for (let y = 0; y < 4; y++) for (let x = 0; x < 4; x++) { g.fillStyle = (x + y) % 3 === 0 ? C[(x + y) % 4] : '#2b3157'; g.fillRect(4 + x * 2, 4 + y * 2, 1, 1); }
  })();
  if (window.HyperionChip) HyperionChip.create($('#chip'), {});

  // ── the terminal ───────────────────────────────────────────────────────────────────────────────
  const tout = $('#tout'), tin = $('#tin');
  const T = {
    hist: store.get('hyperion-lab-history', []), at: -1,
    line(text, cls) {
      const near = tout.scrollHeight - tout.scrollTop - tout.clientHeight < 60;
      const d = el('div', 'tl' + (cls ? ' ' + cls : ''), text);
      tout.appendChild(d);
      while (tout.childElementCount > 4000) tout.firstChild.remove();
      if (near || cls === 'tcmd') tout.scrollTop = tout.scrollHeight;
      return d;
    },
    lines(text, cls) { String(text).split('\n').forEach((l) => T.line(l, cls)); },
    ok(t) { T.line(t, 'ok'); }, bad(t) { T.line(t, 'bad'); }, dim(t) { T.line(t, 'dim'); }, warn(t) { T.line(t, 'warn'); }, acc(t) { T.line(t, 'acc'); },
  };
  function liveClass(line) {
    const b = line.startsWith('[board]');
    const body = b ? line.slice(8) : line;
    let c = /^✓/.test(body) ? 'ok' : /^(✗|ERROR)/.test(body) ? 'bad' : /^~/.test(body) ? 'warn' : /^RESULT/.test(body) ? 'big' : /^ {4}(>|✗)/.test(body) ? 'dim' : '';
    if (b) c = 'board' + (c ? ' ' + c : '');
    return c;
  }
  $('#p-term').addEventListener('mouseup', () => { if (!String(window.getSelection())) tin.focus(); });

  // ── talking to GitHub (for the files) and to the website (for runs) ────────────────────────────
  async function gh(path) {
    const r = await fetch('https://api.github.com' + path, { headers: { Accept: 'application/vnd.github+json' } });
    if (r.status === 403 || r.status === 429) throw new Error('GitHub says too many people asked from here this hour. Try again in a little while.');
    if (!r.ok) throw new Error('GitHub said ' + r.status);
    return r.json();
  }
  // one repo's files: from the website (which asks GitHub with its token, so no hourly limit for you),
  // or straight from GitHub's API when the website can't
  async function repoFiles(which, repo, force) {
    const key = 'hyperion-lab-repo-' + which;
    const cached = session.get(key);
    if (cached && cached.repo === repo && Date.now() - cached.at < 3 * 60e3 && !force) return cached;
    let data = null;
    try {
      const r = await fetch(API + 'tree?repo=' + which);
      if (r.ok) { const t = await r.json(); if (t.sha && t.files) data = { repo: t.repo || repo, sha: t.sha, message: t.message || '', files: t.files }; }
    } catch (e) { /* the website is busy: GitHub itself, below */ }
    if (!data) {
      const c = await gh('/repos/' + repo + '/commits/main');
      const t = await gh('/repos/' + repo + '/git/trees/' + c.commit.tree.sha + '?recursive=1');
      data = { repo, sha: c.sha, message: (c.commit.message || '').split('\n')[0], files: t.tree.filter((x) => x.type === 'blob').map((x) => ({ path: x.path, size: x.size })) };
    }
    data.at = Date.now();
    session.set(key, data);
    return data;
  }
  async function loadRepo(force) {
    const [chip, hw] = await Promise.all([repoFiles('chip', S.repo, force), repoFiles('hardware', S.hwRepo, force).catch(() => null)]);
    S.sha = chip.sha; S.message = chip.message;
    S.files = chip.files.slice();
    if (hw) { S.hwSha = hw.sha; S.hwMessage = hw.message; S.files = S.files.concat(hw.files.map((f) => ({ path: 'hardware/' + f.path, size: f.size }))); }
    else S.hwError = 'Couldn\'t get the board\'s files (hyperion-hardware) from GitHub.';
  }
  async function getText(path) {
    if (S.text[path] != null) return S.text[path];
    if (S.changes[path] && S.changes[path].new) return '';
    const f = S.files.find((x) => x.path === path);
    if (f && f.size > 600000) return (S.text[path] = '(This file is ' + Math.round(f.size / 1024) + ' KB: too big to show here. Open it on GitHub.)');
    const r = await fetch('https://raw.githubusercontent.com/' + repoOf(path) + '/' + (shaOf(path) || 'main') + '/' + inRepo(path).split('/').map(encodeURIComponent).join('/'));
    if (!r.ok) throw new Error(r.status === 404 ? 'GitHub doesn\'t have ' + path : 'GitHub said ' + r.status);
    return (S.text[path] = await r.text());
  }
  async function loadTests() {
    const text = await getText('run_tests.sh');
    const tests = [], vars = {};
    // the shared groups of files above the list, like ATTN="verilog/softmax_unit.v ..." (they can use each other)
    const expand = (s) => s.replace(/\$\{?([A-Z_][A-Z0-9_]*)\}?/g, (m, v) => vars[v] || '');
    let group = '', inList = false;
    for (const line of text.split('\n')) {
      const v = !inList && /^([A-Z_][A-Z0-9_]*)="([^"]*)"\s*$/.exec(line);
      if (v) { vars[v[1]] = expand(v[2]); continue; }
      if (/^TESTS=\(/.test(line)) { inList = true; continue; }
      if (inList && /^\)/.test(line)) break;
      const m = inList && /^"(.*)"\s*$/.exec(line.trim());
      if (!m) continue;
      if (m[1].startsWith('#')) { group = m[1].slice(1).trim(); continue; }
      const [name, files, expect, top] = m[1].split('|').map((x) => x.trim());
      if (name) tests.push({ name, files: [...new Set(expand(files || '').split(/\s+/).filter(Boolean))], expect: expect || '-', top: top || '-', group });
    }
    S.tests = tests;
  }

  // ── the files on the left ──────────────────────────────────────────────────────────────────────
  const ORDER = ['verilog', 'simulation', 'rtl', 'boards', 'sim', 'host', 'tools', 'docs', 'python', 'v1', '.github'];
  function allPaths() {
    const paths = S.files.map((f) => f.path);
    Object.keys(S.changes).forEach((p) => { if (!paths.includes(p)) paths.push(p); });
    return paths;
  }
  function buildTree() {
    const root = { dirs: {}, files: [] };
    allPaths().forEach((p) => {
      const parts = p.split('/');
      let node = root;
      parts.slice(0, -1).forEach((d) => { node = node.dirs[d] = node.dirs[d] || { dirs: {}, files: [] }; });
      node.files.push(p);
    });
    return root;
  }
  function count(node) { return node.files.length + Object.values(node.dirs).reduce((n, d) => n + count(d), 0); }
  function fileButton(p, depth, label) {
    const b = el('button'); b.type = 'button'; b.style.setProperty('--d', depth); b.style.setProperty('--fc', colorOf(p));
    b.dataset.path = p; b.title = p;
    if (!editable(p)) b.classList.add('ro');
    if (S.active === p) b.setAttribute('aria-current', 'true');
    b.append(el('span', 'ic'), el('span', 'nm', label || base(p)));
    if (S.changes[p]) b.appendChild(S.changes[p].new ? el('span', 'newb', 'NEW') : el('span', 'mod'));
    b.addEventListener('click', () => { openFile(p); if (matchMedia('(max-width: 900px)').matches) document.getElementById('side').classList.add('shut'); });
    return b;
  }
  function renderTree() {
    const box = $('#tree'), q = $('#find').value.trim().toLowerCase();
    box.innerHTML = '';
    if (!S.files.length) { box.appendChild(el('div', 'loading', S.repoError || 'Getting the files from GitHub…')); return; }
    if (q) {
      const hits = allPaths().filter((p) => p.toLowerCase().includes(q)).sort();
      hits.slice(0, 200).forEach((p) => box.appendChild(fileButton(p, 0, p)));
      if (!hits.length) box.appendChild(el('div', 'loading', 'No file has "' + q + '" in its name.'));
      return;
    }
    const walk = (node, depth, prefix) => {
      const dirs = Object.keys(node.dirs).filter((d) => !(prefix === '' && d === 'hardware')).sort((a, b) => {
        const ia = ORDER.indexOf(a), ib = ORDER.indexOf(b);
        return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || a.localeCompare(b);
      });
      dirs.forEach((d) => {
        const path = prefix + d, open = !!S.folders[path];
        const b = el('button', 'fold'); b.type = 'button'; b.style.setProperty('--d', depth); b.setAttribute('aria-expanded', open);
        b.append(el('span', 'ic', open ? '▾' : '▸'), el('span', 'nm', d), el('span', 'ct', String(count(node.dirs[d]))));
        b.addEventListener('click', () => { S.folders[path] = !open; store.set('hyperion-lab-folders', S.folders); renderTree(); });
        box.appendChild(b);
        if (open) walk(node.dirs[d], depth + 1, path + '/');
      });
      node.files.sort().forEach((p) => box.appendChild(fileButton(p, depth)));
    };
    // two roots: the chip, and the board (the hyperion-hardware repo, under hardware/)
    const tree = buildTree();
    const root = (name, sub, color, sha) => {
      const h = el('div', 'root', name); h.style.setProperty('--rc', color);
      h.appendChild(el('small', '', sub));
      h.title = name + ' @ ' + (sha || 'main');
      box.appendChild(h);
    };
    root('hyperion', 'the chip', 'var(--sky)', S.sha);
    walk(tree, 0, '');
    root('hyperion-hardware', 'the board', 'var(--copper)', S.hwSha);
    if (tree.dirs.hardware) walk(tree.dirs.hardware, 0, 'hardware/');
    else box.appendChild(el('div', 'loading', S.hwError || 'Getting the board\'s files…'));
  }
  $('#find').addEventListener('input', renderTree);
  $('#phone-files').addEventListener('click', () => { const s = $('#side'); s.classList.toggle('shut'); $('#phone-files').setAttribute('aria-expanded', !s.classList.contains('shut')); });

  function renderChanges() {
    const list = $('#changes-list'), paths = Object.keys(S.changes).sort();
    $('#changes').hidden = !paths.length;
    $('#changes-n').textContent = paths.length;
    list.innerHTML = '';
    paths.forEach((p) => {
      const li = el('li');
      const f = el('button', 'f', (S.changes[p].new ? '+ ' : '● ') + p); f.type = 'button'; f.title = 'Open ' + p;
      f.addEventListener('click', () => openFile(p));
      const x = el('button', 'x', '✕'); x.type = 'button'; x.setAttribute('aria-label', 'Undo my changes to ' + p); x.title = 'Undo my changes';
      x.addEventListener('click', () => undo(p));
      li.append(f, x); list.appendChild(li);
    });
    status();
  }
  function undo(p) {
    if (!S.changes[p]) return;
    const wasNew = S.changes[p].new;
    delete S.changes[p]; saveChanges();
    if (wasNew) closeTab(p); else if (S.active === p) showFile(p);
    renderChanges(); renderTree(); renderTabs();
    toast(wasNew ? p + ' is gone.' : 'Back to GitHub\'s version of ' + base(p) + '.');
  }

  // ── tabs and the editor ────────────────────────────────────────────────────────────────────────
  function renderTabs() {
    const box = $('#tabs');
    box.innerHTML = '';
    ['welcome', ...S.open].forEach((id) => {
      const t = el('div', 'tab'); t.setAttribute('role', 'tab'); t.setAttribute('aria-selected', S.active === id); t.tabIndex = 0;
      if (id === 'welcome') { t.style.setProperty('--fc', 'var(--c)'); t.append(el('span', 'ic'), el('span', '', 'Welcome')); }
      else {
        t.style.setProperty('--fc', colorOf(id)); t.title = id;
        t.append(el('span', 'ic'), el('span', '', base(id)));
        if (S.changes[id]) t.appendChild(el('span', 'mod'));
        const x = el('button', 'cl', '✕'); x.type = 'button'; x.setAttribute('aria-label', 'Close ' + base(id));
        x.addEventListener('click', (e) => { e.stopPropagation(); closeTab(id); });
        t.appendChild(x);
      }
      t.addEventListener('click', () => show(id));
      t.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); show(id); } });
      box.appendChild(t);
    });
    store.set('hyperion-lab-open', S.open);
  }
  function openFile(p, line) {
    if (!S.open.includes(p)) S.open.push(p);
    if (S.open.length > 12) S.open.splice(0, S.open.length - 12);
    S.goLine = line || 0;
    show(p);
  }
  function closeTab(id) {
    const i = S.open.indexOf(id);
    if (i < 0) return;
    S.open.splice(i, 1);
    if (S.active === id) show(S.open[Math.max(0, i - 1)] || 'welcome'); else renderTabs();
  }
  function show(id) {
    S.active = id;
    renderTabs(); renderTree();
    $('#welcome').hidden = id !== 'welcome';
    $('#editor').hidden = id === 'welcome';
    $('#work').dataset.note = id === 'welcome' ? 'welcome' : (isHw(id) ? 'hyperion-hardware/' + inRepo(id) : id);
    if (id === 'welcome') { $('#ed-loading').hidden = true; welcome(); status(); return; }
    showFile(id);
  }
  const code = $('#code'), hl = $('#hl'), gutter = $('#gutter');
  async function showFile(p) {
    $('#editor').hidden = true; $('#ed-loading').hidden = false; $('#ed-loading').textContent = 'Getting ' + p + ' from GitHub…';
    let text;
    try { text = S.changes[p] ? S.changes[p].text : await getText(p); }
    catch (e) { $('#ed-loading').textContent = e.message; return; }
    if (S.active !== p) return;
    $('#ed-loading').hidden = true; $('#editor').hidden = false;
    code.value = text; code.readOnly = !editable(p);
    code.scrollTop = 0; code.scrollLeft = 0;
    paint(); edbar(); status();
    if (S.goLine) goToLine(S.goLine);
    S.goLine = 0;
  }
  // put the cursor on a line, in the middle of the editor
  function goToLine(n) {
    const lines = code.value.split('\n');
    n = Math.max(1, Math.min(lines.length, n));
    let at = 0;
    for (let i = 0; i < n - 1; i++) at += lines[i].length + 1;
    code.focus({ preventScroll: true });
    code.setSelectionRange(at, at + lines[n - 1].length);
    const lh = parseFloat(getComputedStyle(code).lineHeight) || 20.8;
    code.scrollTop = Math.max(0, (n - 1) * lh - code.clientHeight / 2);
    sync();
    requestAnimationFrame(() => { $$('.gutter div.at').forEach((d) => d.classList.remove('at')); const d = gutter.children[n - 1]; if (d) d.classList.add('at'); });
  }
  function edbar() {
    const p = S.active;
    const parts = inRepo(p).split('/'), cr = $('#crumbs');
    cr.innerHTML = '';
    const rl = el('a', 'repo' + (isHw(p) ? ' hw' : ''), isHw(p) ? 'hyperion-hardware' : 'hyperion'); rl.href = ghFile(p); rl.target = '_blank'; rl.rel = 'noopener'; rl.title = 'Open it on GitHub';
    cr.append(rl);
    parts.forEach((x, i) => { cr.append(' / '); cr.append(i === parts.length - 1 ? el('b', '', x) : x); });
    const note = $('#ednote');
    note.className = 'ednote';
    if (!editable(p)) { note.textContent = 'Read only'; note.title = 'The Lab can change .v files in verilog/ and simulation/, and the board\'s rtl/, sim/ and boards/'; note.classList.add('ro'); }
    else if (S.changes[p] && S.changes[p].new) { note.textContent = 'New file'; note.classList.add('new'); }
    else if (S.changes[p]) { note.textContent = 'Changed'; note.classList.add('mod'); }
    else { note.textContent = 'Same as GitHub'; }
    $('#ed-undo').hidden = !S.changes[p];
    $('#ed-run').hidden = !isHw(p) && !testsUsing(p).length && !(editable(p) && S.changes[p]);
    $('#ed-run').textContent = isHw(p) ? '▶ board check' : '▶ run its tests';
  }
  // colours for the code
  const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  const VKEY = 'module|endmodule|input|output|inout|wire|reg|logic|integer|real|time|parameter|localparam|assign|always|initial|if|else|for|while|repeat|forever|case|casez|casex|endcase|default|begin|end|function|endfunction|task|endtask|generate|endgenerate|genvar|posedge|negedge|or|and|not|fork|join|wait|disable|force|release|automatic';
  const LANG = {
    v: new RegExp('(//[^\\n]*|/\\*[\\s\\S]*?\\*/)|("(?:\\\\.|[^"\\\\\\n])*")|(`\\w+)|(\\$\\w+)|(\\b\\d*\'[sS]?[bBoOdDhH][0-9a-fA-FxXzZ_?]+|\\b\\d[\\d_]*(?:\\.\\d+)?\\b)|\\b(' + VKEY + ')\\b|\\b(signed|unsigned|supply0|supply1|tri)\\b', 'g'),
    py: /(#[^\n]*)|("""[\s\S]*?"""|'''[\s\S]*?'''|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')|(@\w+)|(\b\d[\d_]*(?:\.\d+)?\b)|\b(def|class|import|from|return|if|elif|else|for|while|in|not|and|or|with|as|try|except|finally|raise|lambda|yield|pass|break|continue|global|is|None|True|False)\b/g,
    sh: /(#[^\n]*)|("(?:\\.|[^"\\])*"|'[^']*')|(\$\{?\w+\}?)|(\b\d+\b)|\b(if|then|else|elif|fi|for|do|done|while|case|esac|function|in|return|local|echo|exit)\b/g,
    yml: /(#[^\n]*)|("(?:\\.|[^"\\\n])*"|'[^'\n]*')|(\$\{\{[^}]*\}\})|(^[ \t]*-?[ \t]*[\w.-]+(?=:))|(\b\d+\b)|\b(true|false|null)\b/gm,
  };
  // the colour of each group in each language's pattern above, in order
  const CLS = { v: ['t-com', 't-str', 't-dir', 't-sys', 't-num', 't-key', 't-type'], py: ['t-com', 't-str', 't-dir', 't-num', 't-key'],
    sh: ['t-com', 't-str', 't-type', 't-num', 't-key'], yml: ['t-com', 't-str', 't-sys', 't-key', 't-num', 't-type'] };
  function highlight(text, p) {
    if (text.length > 400000) return esc(text);
    const kind = /\.v$/.test(p) ? 'v' : /\.py$/.test(p) ? 'py' : /\.sh$/.test(p) ? 'sh' : /\.ya?ml$/.test(p) ? 'yml' : null;
    if (!kind) {
      if (/\.md$/.test(p)) return esc(text).replace(/^(#{1,6} .*)$/gm, '<span class="t-head">$1</span>').replace(/(`[^`\n]+`)/g, '<span class="t-str">$1</span>');
      return esc(text);
    }
    const re = LANG[kind];
    re.lastIndex = 0;
    let out = '', last = 0, m;
    while ((m = re.exec(text))) {
      if (!m[0]) { re.lastIndex++; continue; }
      let g = 1;
      while (g < m.length && m[g] === undefined) g++;
      out += esc(text.slice(last, m.index)) + '<span class="' + CLS[kind][g - 1] + '">' + esc(m[0]) + '</span>';
      last = re.lastIndex;
    }
    out += esc(text.slice(last));
    // the name after "module" (and task and function) stands out
    if (kind === 'v') out = out.replace(/(<span class="t-key">(?:module|task|function)<\/span>\s+)([A-Za-z_]\w*)/g, '$1<span class="t-mod">$2</span>');
    return out;
  }
  let painting = 0;
  function paint() {
    cancelAnimationFrame(painting);
    painting = requestAnimationFrame(() => {
      const text = code.value;
      hl.innerHTML = highlight(text, S.active) + '\n';
      const n = text.split('\n').length;
      if (gutter.childElementCount !== n) {
        const f = document.createDocumentFragment();
        for (let i = 1; i <= n; i++) { const d = document.createElement('div'); d.textContent = i; f.appendChild(d); }
        gutter.innerHTML = ''; gutter.appendChild(f);
      }
      sync();
    });
  }
  function sync() { hl.scrollTop = code.scrollTop; hl.scrollLeft = code.scrollLeft; gutter.scrollTop = code.scrollTop; }
  code.addEventListener('scroll', sync);
  let saving = 0;
  code.addEventListener('input', () => {
    const p = S.active;
    if (!editable(p)) return;
    const original = S.text[p];
    const isNew = S.changes[p] && S.changes[p].new;
    if (!isNew && code.value === original) delete S.changes[p];
    else S.changes[p] = { text: code.value, base: (S.changes[p] && S.changes[p].base) || shaOf(p), new: !!isNew };
    clearTimeout(saving); saving = setTimeout(saveChanges, 300);
    paint(); edbar(); renderChanges(); renderTabs(); renderTree();
  });
  code.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') { e.preventDefault(); runFile(S.active); return; }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') { e.preventDefault(); saveChanges(); toast('Kept in this browser. Press Run to test it on GitHub.'); return; }
    if (code.readOnly) return;
    const v = code.value, a = code.selectionStart, b = code.selectionEnd;
    if (e.key === 'Escape') { code.dataset.esc = '1'; return; }
    if (e.key === 'Tab' && !code.dataset.esc) {
      e.preventDefault();
      if (e.shiftKey) {
        const ls = v.lastIndexOf('\n', a - 1) + 1, cut = /^ {1,4}/.exec(v.slice(ls));
        if (cut) { code.setRangeText('', ls, ls + cut[0].length, 'preserve'); code.selectionStart = code.selectionEnd = Math.max(ls, a - cut[0].length); }
      } else code.setRangeText('    ', a, b, 'end');
      code.dispatchEvent(new Event('input'));
      return;
    }
    if (e.key === 'Enter' && !e.shiftKey && a === b) {
      const ls = v.lastIndexOf('\n', a - 1) + 1, indent = /^[ \t]*/.exec(v.slice(ls))[0];
      const extra = /\bbegin\s*$|\(\s*$/.test(v.slice(ls, a)) ? '    ' : '';
      e.preventDefault(); code.setRangeText('\n' + indent + extra, a, b, 'end'); code.dispatchEvent(new Event('input'));
    }
  });
  code.addEventListener('blur', () => { delete code.dataset.esc; });
  $('#ed-undo').addEventListener('click', () => undo(S.active));
  $('#ed-run').addEventListener('click', () => runFile(S.active));

  // ── the panel: which one is showing, and how big it is ─────────────────────────────────────────
  const PANEL_NAMES = { term: 'terminal', gh: 'github', tests: 'tests', report: 'report', board: 'board', waves: 'waves' };
  function panel(name) {
    $$('.ptab').forEach((t) => { const on = t.dataset.p === name; t.setAttribute('aria-selected', on); if (on) t.classList.remove('fresh'); });
    Object.keys(PANEL_NAMES).forEach((n) => { $('#p-' + n).hidden = n !== name; });
    $('#panel').dataset.title = PANEL_NAMES[name];
    if (name === 'term') tin.focus({ preventScroll: true });
    if (name === 'waves') redrawWaves();
  }
  $$('.ptab').forEach((t) => t.addEventListener('click', () => panel(t.dataset.p)));
  function freshTab(name) { const t = $('.ptab[data-p="' + name + '"]'); if (t && t.getAttribute('aria-selected') !== 'true') t.classList.add('fresh'); }
  const center = $('#center'), split = $('#split');
  function panelHeight(px) {
    const max = center.clientHeight - 140;
    const h = Math.max(150, Math.min(max, px));
    center.style.setProperty('--panelh', h + 'px');
    store.set('hyperion-lab-panel', h);
  }
  const savedH = store.get('hyperion-lab-panel', 0);
  if (savedH) center.style.setProperty('--panelh', savedH + 'px');
  split.addEventListener('pointerdown', (e) => {
    split.setPointerCapture(e.pointerId); split.classList.add('drag');
    const move = (ev) => panelHeight(center.getBoundingClientRect().bottom - ev.clientY - 6);
    const up = () => { split.classList.remove('drag'); split.removeEventListener('pointermove', move); split.removeEventListener('pointerup', up); redrawWaves(); };
    split.addEventListener('pointermove', move); split.addEventListener('pointerup', up);
  });
  split.addEventListener('keydown', (e) => {
    const h = $('#panel').getBoundingClientRect().height;
    if (e.key === 'ArrowUp') { panelHeight(h + 30); e.preventDefault(); }
    if (e.key === 'ArrowDown') { panelHeight(h - 30); e.preventDefault(); }
  });
  $('#bigger').addEventListener('click', () => {
    const h = $('#panel').getBoundingClientRect().height, big = h > center.clientHeight * 0.6;
    panelHeight(big ? center.clientHeight * 0.38 : center.clientHeight - 150);
    $('#bigger').textContent = big ? 'Bigger' : 'Smaller';
    redrawWaves();
  });

  // ── signing in: the Lab key ─────────────────────────────────────────────────────────────────────
  const keyPop = $('#key-pop'), runPop = $('#run-pop');
  function place(pop, btn) {
    const r = btn.getBoundingClientRect();
    pop.style.top = (r.bottom + 8 + window.scrollY) + 'px';
    pop.style.left = Math.max(12, Math.min(r.left, window.innerWidth - pop.offsetWidth - 12)) + 'px';
  }
  function togglePop(pop, btn, open) {
    const want = open == null ? pop.hidden : open;
    [keyPop, runPop].forEach((p) => { p.hidden = true; });
    $('#key-btn').setAttribute('aria-expanded', 'false'); $('#run-more').setAttribute('aria-expanded', 'false');
    if (!want) return;
    pop.hidden = false; btn.setAttribute('aria-expanded', 'true'); place(pop, btn);
  }
  document.addEventListener('click', (e) => { if (!e.target.closest('.pop, #key-btn, #run-more')) togglePop(keyPop, null, false); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && (!keyPop.hidden || !runPop.hidden)) togglePop(keyPop, null, false); });
  $('#key-btn').addEventListener('click', () => { if (S.unlocked) { lock(); return; } togglePop(keyPop, $('#key-btn')); $('#key').value = S.key; $('#remember').checked = S.remember; if (!keyPop.hidden) $('#key').focus(); });
  function signIn(k, quiet) {
    S.key = (k || '').trim();
    S.remember = $('#remember').checked;
    store.set('hyperion-lab-remember', S.remember);
    if (S.remember && S.key) store.set('hyperion-lab-key', S.key); else store.del('hyperion-lab-key');
    keyLabel();
    if (!quiet) toast(S.key ? 'Signed in. The key is checked when you run something.' : 'Signed out.');
    welcome(); status();
  }
  function keyLabel() { $('#key-btn').textContent = S.unlocked ? 'Lock' : S.key ? '● Signed in' : 'Sign in'; }
  async function lock() {
    try { await fetch(API + 'lock', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }); } catch (e) { /* offline: the cookie runs out by itself */ }
    store.del('hyperion-lab-key');
    location.href = '/hyperion/lab';
  }
  $('#key-save').addEventListener('click', () => { signIn($('#key').value); togglePop(keyPop, null, false); });
  $('#key').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); $('#key-save').click(); } });
  $('#key-out').addEventListener('click', () => { $('#key').value = ''; signIn(''); togglePop(keyPop, null, false); });
  keyLabel();

  // ── how to run: the Run button and its options ──────────────────────────────────────────────────
  function saveSettings() { store.set('hyperion-lab-settings', S.settings); }
  function showSettings() {
    $('#o-synth').checked = S.settings.synth; $('#o-board').checked = S.settings.board;
    $$('#o-waves button').forEach((b) => b.setAttribute('aria-pressed', b.dataset.w === S.settings.waves));
    runLabel();
  }
  $('#o-synth').addEventListener('change', (e) => { S.settings.synth = e.target.checked; saveSettings(); });
  $('#o-board').addEventListener('change', (e) => { S.settings.board = e.target.checked; saveSettings(); });
  $$('#o-waves button').forEach((b) => b.addEventListener('click', () => { S.settings.waves = b.dataset.w; saveSettings(); showSettings(); }));
  $('#run-more').addEventListener('click', () => togglePop(runPop, $('#run-more')));
  $$('#run-pop [data-run]').forEach((b) => b.addEventListener('click', () => {
    togglePop(runPop, null, false);
    const w = b.dataset.run;
    command(w === 'all' ? 'test all' : w === 'board' ? 'board' : w === 'file' ? 'test file' : w === 'ping' ? 'ping' : 'test mine');
  }));
  function changedFiles() { return Object.keys(S.changes).filter(editable); }
  $('#stop').addEventListener('click', () => command('stop'));
  $('#new-file').addEventListener('click', () => { panel('term'); tin.value = 'new verilog/'; tin.focus(); T.dim('Type the new file\'s name: verilog/NAME.v, simulation/NAME_test.v, or hardware/rtl/NAME.v for the board.'); });

  // ── telling you when a run is done, even in another tab (or after a night's sleep) ──────────────
  function bellLabel() { const b = $('#bell'); b.setAttribute('aria-pressed', S.bell); b.classList.toggle('on', S.bell); b.title = S.bell ? 'You\'ll be told when a run finishes (press to stop)' : 'Tell me when a run finishes'; }
  async function setBell(on) {
    if (on && 'Notification' in window && Notification.permission === 'default') { try { await Notification.requestPermission(); } catch (e) { /* old browsers */ } }
    S.bell = on; store.set('hyperion-lab-bell', on); bellLabel();
    if (on && 'Notification' in window && Notification.permission === 'denied') T.warn('The browser blocks notifications for this site, so the tab\'s title will say it instead.');
  }
  $('#bell').addEventListener('click', () => setBell(!S.bell).then(() => toast(S.bell ? 'You\'ll be told when a run finishes.' : 'No more notifications.')));
  bellLabel();
  let titleFlash = 0;
  const baseTitle = document.title;
  function tell(title, body, ok) {
    if (!S.bell) return;
    if ('Notification' in window && Notification.permission === 'granted' && document.hidden) {
      try { const n = new Notification(title, { body, tag: 'hyperion-lab' }); n.onclick = () => { window.focus(); n.close(); }; } catch (e) { /* phones */ }
    }
    if (document.hidden) {
      clearInterval(titleFlash);
      let on = false;
      titleFlash = setInterval(() => { on = !on; document.title = on ? (ok ? '✓ ' : '✗ ') + title : baseTitle; }, 1000);
    }
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) { clearInterval(titleFlash); document.title = baseTitle; } });

  // ── keys ─────────────────────────────────────────────────────────────────────────────────────────
  document.addEventListener('keydown', (e) => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement && document.activeElement.tagName);
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k' && !window.HyperionIDE) { e.preventDefault(); $('#side').classList.remove('shut'); $('#find').focus(); $('#find').select(); return; }
    if (e.ctrlKey && e.key === '`') { e.preventDefault(); panel('term'); return; }
    if (e.altKey && /^[1-6]$/.test(e.key)) { e.preventDefault(); panel(Object.keys(PANEL_NAMES)[+e.key - 1]); return; }
    if (!typing && e.key === '?') { e.preventDefault(); command('help'); }
  });
  function runLabel() { $('#run').textContent = changedFiles().length ? '▶ Run my changes' : '▶ Run every test'; }
  $('#run').addEventListener('click', () => command(changedFiles().length ? 'test mine' : 'test all'));
  showSettings();

  // ── tests: which ones use what ──────────────────────────────────────────────────────────────────
  function checks() { return S.tests.reduce((n, t) => n + (t.expect !== '-') + (t.top !== '-'), 0); }   // 34 simulation + 29 synthesis = 63
  function testsUsing(p) { return S.tests.filter((t) => t.files.includes(p)); }
  function matchTests(words) {
    const q = words.join(' ').toLowerCase().trim();
    if (!q) return [];
    const exact = S.tests.filter((t) => t.name.toLowerCase() === q);
    if (exact.length) return exact;
    const norm = (x) => x.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
    const ws = q.split(/\s+/).map(norm).filter(Boolean);
    const all = S.tests.filter((t) => ws.every((w) => norm(t.name).includes(w)));   // "test transformer deep": both words
    if (all.length) return all;
    const any = S.tests.filter((t) => ws.some((w) => norm(t.name).includes(w)));    // "test bf16 uart": either
    if (any.length) return any;
    return S.tests.filter((t) => t.files.some((f) => ws.some((w) => f.toLowerCase().includes(w))));   // "test softmax_unit.v"
  }
  function runFile(p) {
    if (isHw(p)) return startRun({ tests: [], board: true, waves: 'off' }, 'the board check, with your change to ' + base(p));
    const ts = testsUsing(p);
    if (ts.length) return startRun({ tests: ts.map((t) => t.name) }, 'the ' + ts.length + ' test' + (ts.length === 1 ? '' : 's') + ' that use ' + base(p));
    if (editable(p) && S.changes[p]) return startRun({ which: 'affected' }, 'your new file ' + base(p) + ' (compile and synthesis checks)');
    T.warn('No test uses ' + p + ' yet.'); panel('term');
  }

  // ── starting a run, and watching it ─────────────────────────────────────────────────────────────
  function running() { return S.job && (S.job.state === 'waiting' || S.job.state === 'running') && S.watching === S.job.id; }
  async function startRun(opts, label) {
    panel('term');
    if (S.ready === false) { T.bad('The Lab isn\'t set up on this website yet. The Welcome tab says how.'); show('welcome'); return; }
    if (!signedIn()) { T.bad('Sign in first: type  key YOUR-LAB-KEY  (or press Sign in at the top).'); togglePop(keyPop, $('#key-btn'), true); $('#key').focus(); return; }
    if (running()) { T.warn('A run is still going. Wait for it to finish (type  watch  to see it).'); return; }
    const files = changedFiles().map((p) => (isHw(p) ? { repo: 'hardware', path: inRepo(p), content: S.changes[p].text } : { path: p, content: S.changes[p].text }));
    const hwFiles = files.filter((f) => f.repo === 'hardware');
    const body = { key: S.key, files, synth: opts.synth != null ? opts.synth : S.settings.synth, waves: opts.waves || S.settings.waves,
      board: opts.board != null ? opts.board : S.settings.board, which: opts.which || 'affected', note: opts.note || '' };
    if (opts.tests) body.tests = opts.tests;
    if (!opts.tests && !files.length) body.which = 'all';
    if (hwFiles.length && !body.board) { body.board = true; T.dim('  (your change to the board needs the board check, so it\'s on)'); }
    T.acc('▸ Sending to GitHub: ' + label + (body.board ? ', with the board check' : '') + (files.length ? ' · your changes: ' + files.map((f) => base(f.path)).join(', ') : ''));
    $('#run').disabled = true; $('#tbusy').textContent = 'sending…';
    let r, j;
    try { r = await fetch(API + 'run', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }); j = await r.json(); }
    catch (e) { $('#run').disabled = false; $('#tbusy').textContent = ''; T.bad('Couldn\'t reach the website. Check your internet and try again.'); return; }
    $('#run').disabled = false; $('#tbusy').textContent = '';
    if (!j || !j.id) {
      T.bad((j && j.error) || 'That didn\'t work.');
      if (j && j.help === 'key') { togglePop(keyPop, $('#key-btn'), true); $('#key').focus(); }
      if (j && j.help === 'setup') { S.ready = false; welcome(); status(); }
      return;
    }
    rememberRun(j, label);
    if (r.status !== 200) { T.bad(j.error || 'GitHub didn\'t start it.'); S.job = j; showReport(j); return; }
    T.dim('  run ' + j.id.slice(0, 8) + ' · you can leave this page: the run keeps going, and comes back here.' + (S.bell ? '' : ' (🔔 at the top: be told when it\'s done)'));
    watch(j.id, true);
  }
  // check the connection: GitHub runs nothing and signs an answer. If the website takes it, the secret's right.
  async function startPing() {
    panel('term');
    if (S.ready === false) { T.bad('The Lab isn\'t set up on this website yet.'); return; }
    if (!signedIn()) { T.bad('Sign in first: type  key YOUR-LAB-KEY'); return; }
    if (running()) { T.warn('A run is still going. Wait for it (or  stop  it) first.'); return; }
    T.acc('▸ Checking the connection: asking GitHub to answer, with a signature made from its Lab secret…');
    if (S.secretId) T.dim('  this website\'s secret id: ' + S.secretId + ' (GitHub\'s run prints its own, in the "send" step)');
    let r, j;
    try { r = await fetch(API + 'ping', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ key: S.key }) }); j = await r.json(); }
    catch (e) { T.bad('Couldn\'t reach the website.'); return; }
    if (!j || !j.id) { T.bad((j && j.error) || 'That didn\'t work.'); if (j && j.help === 'key') togglePop(keyPop, $('#key-btn'), true); return; }
    rememberRun(j, 'connection check');
    if (r.status !== 200) { T.bad(j.error || 'GitHub didn\'t start it.'); S.job = j; showReport(j); return; }
    T.dim('  about a minute: GitHub has to start a computer first.');
    watch(j.id, true);
  }
  async function stopRun() {
    const j = S.job;
    if (!running()) { T.dim('Nothing is running.'); return; }
    if (!signedIn()) { T.bad('Sign in first: type  key YOUR-LAB-KEY'); return; }
    T.warn('■ Stopping it (on GitHub too)…');
    let x;
    try { x = await (await fetch(API + 'job/' + encodeURIComponent(j.id) + '/stop', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ key: S.key }) })).json(); }
    catch (e) { T.bad('Couldn\'t reach the website.'); return; }
    if (x && x.error) { T.bad(x.error); return; }
    T.ok('Stopped.' + (x && x.error ? '' : ''));
    clearTimeout(S.timer); tick();
  }
  function watch(id, fresh, quiet) {
    clearTimeout(S.timer);
    S.watching = id; S.logN = 0; S.seen = null; S.hinted = false; S.fresh = fresh; S.ghSteps = ''; S.ghSeen = false;
    if (!quiet) history.replaceState(null, '', '?run=' + encodeURIComponent(id));
    tick();
  }
  async function tick() {
    const id = S.watching;
    if (!id) return;
    let j;
    try {
      const r = await fetch(API + 'job/' + encodeURIComponent(id) + '?since=' + S.logN);
      if (r.status === 404) { T.bad('That run isn\'t here. It may be older than 30 days, or from the other website.'); S.watching = null; status(); return; }
      j = await r.json();
    } catch (e) { S.timer = setTimeout(tick, 8000); return; }
    if (S.watching !== id) return;
    const live = j.state === 'waiting' || j.state === 'running';
    const was = S.seen;
    if (j.state !== was) {   // what changed, before the lines it brought
      if (j.state === 'waiting' && S.fresh) T.dim('⧗ Waiting for a GitHub computer to pick it up…');
      if (j.state === 'running' && was === 'waiting') T.dim('▸ GitHub has it.');
      S.seen = j.state;
    }
    if (j.log && j.log.length) {
      if (live || S.fresh || (j.state !== 'waiting' && j.state !== 'running' && was != null)) j.log.forEach((line) => T.line(line, liveClass(line)));
      S.logN += j.log.length;
    }
    ghProgress(j, live || S.fresh);
    if (j.state === 'done' && was !== 'done') finished(j, was != null || S.fresh);
    if (j.state === 'failed' && was !== 'failed') failed(j, was != null || S.fresh);
    if (j.state === 'waiting' && !S.hinted && j.now - j.made > 360) {
      S.hinted = true;
      T.warn('GitHub hasn\'t picked it up yet (that happens when GitHub is busy). See the Lab runs on GitHub: https://github.com/' + S.repo + '/actions/workflows/lab.yml');
    }
    S.job = j; status();
    if (live) S.timer = setTimeout(tick, document.hidden ? 6000 : 2200);
  }
  // what GitHub says about the run: a line in the terminal when the step changes, and the GitHub panel
  function ghProgress(j, loud) {
    const g = j.github;
    drawGitHub(j);
    if (!g || !g.jobs) return;
    const now = g.jobs.map((x) => {
      const step = (x.steps || []).find((st) => st[1] === 'in_progress');
      return x.name + ':' + (x.status === 'completed' ? (x.conclusion || 'done') : step ? step[0] : x.status);
    }).join(' | ');
    if (now === S.ghSteps) return;
    const first = !S.ghSteps;
    S.ghSteps = now;
    if (!loud) return;
    if (first && g.url && !S.ghSeen) { S.ghSeen = true; T.line('github: found the run → ' + g.url, 'gh'); }
    g.jobs.forEach((x) => {
      const step = (x.steps || []).find((st) => st[1] === 'in_progress');
      const what = x.status === 'completed' ? (x.conclusion === 'success' ? '✓ done' : x.conclusion === 'skipped' ? '· skipped' : '✗ ' + (x.conclusion || 'over')) : step ? '▸ ' + step[0] : '⧗ ' + (x.status || 'waiting');
      T.line('github: ' + x.name.split(' / ')[0].padEnd(7) + what, x.status === 'completed' && x.conclusion !== 'success' && x.conclusion !== 'skipped' ? 'bad' : 'gh');
    });
  }
  // a run that ended without a report: why, and what to do
  function failed(j, loud) {
    S.job = j;
    showReport(j); drawGitHub(j); welcome();
    updateRun(j.id, { ok: false, note: j.help === 'stopped' ? 'stopped' : 'didn\'t finish' });
    if (!loud && j.help !== 'secret') { T.dim('Loaded run ' + j.id.slice(0, 8) + ' from ' + when(j.made) + ': it didn\'t finish. Type  report  to see why.'); return; }
    if (!loud) T.warn('Your run from ' + when(j.made) + ' (' + j.id.slice(0, 8) + ') never sent its report back:');
    if (j.help === 'stopped') { T.warn('■ ' + (j.error || 'Stopped.')); return; }
    T.bad('✗ ' + (j.error || 'It didn\'t finish.'));
    if (j.help === 'secret') {
      T.line('  ┌ how to fix it ─────────────────────────────────────────────────────', 'frame');
      T.line('  │ 1. PythonAnywhere → Bash console:  cd ~/project-site && python3 site_hyperion.py show', 'frame');
      T.line('  │ 2. copy the "Lab secret" line (the long one)', 'frame');
      T.line('  │ 3. github.com/dpatel7-dev/hyperion → Settings → Secrets and variables → Actions', 'frame');
      T.line('  │    → HYPERION_LAB_SECRET → the pencil → paste → Update secret', 'frame');
      T.line('  │ 4. back here, type  ping  (about a minute)', 'frame');
      T.line('  └────────────────────────────────────────────────────────────────────', 'frame');
    }
    if (loud) tell('Hyperion Lab: the run didn\'t finish', (j.error || '').slice(0, 160), false);
  }
  function finished(j, loud) {
    const r = j.report || {}, s = r.summary || {};
    showReport(j); showTests(); drawBoard(r.board, r); drawWaves(r); drawGitHub(j);
    if (r.ping) {
      S.lastPing = { ok: true, at: j.finished || j.now }; store.set('hyperion-lab-ping', S.lastPing);
      if (loud) {
        T.ok('✓ Connected. GitHub got the job from this website, and its Lab secret matches: the answer\'s signature checked out.');
        T.dim('  Runs will come back here now. Try  test .');
        tell('Hyperion Lab: connected ✓', 'GitHub has this website\'s Lab secret.', true);
      }
      updateRun(j.id, { ok: true, note: 'connected' });
      return;
    }
    const onlyBoard = !s.total && (r.which === 'none' || r.hardware_only) && !!r.board, good = runOk(r);
    const said = onlyBoard ? (good ? 'board check passed' : 'board check: not yet') : s.total ? (r.ok ? 'all ' + s.total + ' passed' : s.failed + ' of ' + s.total + ' failed') : '';
    updateRun(j.id, { ok: good, note: said });
    if (loud) tell('Hyperion Lab: ' + (said || (r.error ? 'it couldn\'t run' : 'nothing ran')), (r.board && r.board.build ? boardSummary(r.board) : '') || 'The report is ready.', good);
    if (loud) {
      if (r.error) T.bad('✗ ' + r.error);
      else if (onlyBoard) {
        if (good) T.ok('✓ The board check passed.');
        else T.bad('✗ The board check found a problem: open the Board panel.');
      } else if (s.total) {
        if (r.ok) T.ok('✓ All ' + s.total + ' passed.');
        else T.bad('✗ ' + s.failed + ' of ' + s.total + ' failed: ' + (r.results || []).filter((x) => !x.ok).map((x) => x.name).join(', '));
      }
      if (r.board && r.board.build) T.line(boardSummary(r.board), r.board.build.ok ? 'board ok' : 'board bad');
      if (r.board && r.board.virtual) { const v = r.board.virtual, sc = v.scenarios || []; T.line('[board] ' + (v.ok ? '✓' : '✗') + ' virtual board: ' + sc.filter((x) => x.ok).length + ' of ' + sc.length + ' scenarios passed', v.ok ? 'board ok' : 'board bad'); }
      const waves = (r.results || []).filter((x) => x.wave && !x.wave.error).length;
      T.dim('  report · copy · waves' + (r.ok && (j.files || []).length ? ' · save' : '') + '  ← type one of these, or open the panels above.' + (waves ? ' (' + waves + ' waveform' + (waves > 1 ? 's' : '') + ')' : ''));
      freshTab('report'); if (r.board) freshTab('board'); if (waves) freshTab('waves');
    } else {
      T.dim('Loaded run ' + j.id.slice(0, 8) + ' from ' + when(j.made) + (said ? ': ' + said : '') + '. Type  report  to read it.');
    }
  }

  // ── your runs ──────────────────────────────────────────────────────────────────────────────────
  function runs() { return store.get('hyperion-lab-runs', []); }
  function rememberRun(job, what) {
    const list = runs().filter((x) => x.id !== job.id);
    list.unshift({ id: job.id, made: job.made, what });
    store.set('hyperion-lab-runs', list.slice(0, 20));
    welcome();
  }
  function updateRun(id, how) {
    const list = runs(), x = list.find((r) => r.id === id);
    if (!x) return;
    Object.assign(x, how);
    store.set('hyperion-lab-runs', list);
    welcome();
  }

  // ── the report panel ───────────────────────────────────────────────────────────────────────────
  function showReport(j) {
    const box = $('#p-report'), r = j.report || {}, s = r.summary || {};
    box.innerHTML = '';
    const pick = el('div', 'runpick'), sel = el('select');
    sel.setAttribute('aria-label', 'Which run');
    runs().forEach((x) => { const o = el('option', '', x.what + ' · ' + when(x.made)); o.value = x.id; if (x.id === j.id) o.selected = true; sel.appendChild(o); });
    if (!runs().some((x) => x.id === j.id)) { const o = el('option', '', 'run ' + j.id.slice(0, 8)); o.value = j.id; o.selected = true; sel.prepend(o); }
    sel.addEventListener('change', () => watch(sel.value, false));
    pick.append(el('span', 'meta', 'Run'), sel);
    box.appendChild(pick);
    if (j.state !== 'done') {
      if (j.state !== 'failed') { box.appendChild(el('div', 'hint', 'Still running on GitHub: the terminal shows how it\'s going, and the GitHub panel which step it\'s on.')); return; }
      const v = el('div', 'verdict'); v.style.setProperty('--vc', j.help === 'stopped' ? 'var(--amber)' : 'var(--bad)');
      v.append(el('span', 'mark', j.help === 'stopped' ? '■' : '✗'), el('b', '', j.help === 'stopped' ? 'Stopped' : j.help === 'secret' ? 'The report never arrived' : 'It didn\'t finish'),
        el('span', '', when(j.made) + (j.github && j.github.conclusion ? ' · GitHub says: ' + j.github.conclusion : '')));
      box.append(v, el('div', 'hint bad', j.error || 'It didn\'t start.'));
      if (j.help === 'secret') {
        const n = el('div', 'note'); n.style.marginTop = '12px';
        n.appendChild(el('h3', '', 'How to fix it (2 minutes)'));
        const ol = el('ol');
        [['PythonAnywhere', ': open a Bash console and type  cd ~/project-site && python3 site_hyperion.py show'], ['Copy', ' the Lab secret (the long line of letters and numbers).'],
          ['GitHub', ': dpatel7-dev/hyperion → Settings → Secrets and variables → Actions → HYPERION_LAB_SECRET → the pencil. Paste it, press Update secret.'],
          ['Check', ': press Check the connection below. In about a minute it says whether GitHub and this website match.']].forEach(([b, t]) => { const li = el('li'); li.append(el('b', '', b), t); ol.appendChild(li); });
        n.appendChild(ol);
        const a = el('div', 'acts');
        const ping = el('button', 'tb go', '⇄ Check the connection'); ping.type = 'button'; ping.addEventListener('click', () => command('ping'));
        const sec = el('a', 'tb', 'Open the secret on GitHub'); sec.href = 'https://github.com/' + S.repo + '/settings/secrets/actions'; sec.target = '_blank'; sec.rel = 'noopener';
        a.append(ping, sec); n.appendChild(a);
        box.appendChild(n);
      }
      if (j.github && j.github.url) { const a = el('a', 'tb', 'See it on GitHub'); a.href = j.github.url; a.target = '_blank'; a.rel = 'noopener'; const acts = el('div', 'acts'); acts.appendChild(a); box.appendChild(acts); }
      const n = $('#n-report'); n.hidden = false; n.className = 'n bad'; n.textContent = j.help === 'stopped' ? '■' : '✗';
      return;
    }
    if (r.ping) {
      const v = el('div', 'verdict'); v.style.setProperty('--vc', 'var(--mint)');
      v.append(el('span', 'mark', '⇄'), el('b', '', 'Connected'), el('span', '', 'GitHub reached this website, and its Lab secret matches · ' + when(j.made)));
      box.append(v, el('pre', 'hint', r.text || ''));
      return;
    }
    const boardOnly = r.which === 'none' || r.hardware_only;
    const ok = runOk(r);
    const v = el('div', 'verdict'); v.style.setProperty('--vc', ok ? 'var(--mint)' : 'var(--bad)');
    const parts = [];
    [['sim', 'simulation'], ['synth', 'synthesis'], ['check', 'own checks']].forEach(([k, label]) => { const p = s[k + '_pass'] || 0, f = s[k + '_fail'] || 0; if (p + f) parts.push(label + ' ' + p + '/' + (p + f)); });
    v.append(el('span', 'mark', ok ? '✓' : '✗'), el('b', '', r.error ? 'It couldn\'t run' : boardOnly ? (ok ? 'Board check done' : 'Board check: not yet') : ok ? 'All ' + s.total + ' passed' : (s.failed || 0) + ' of ' + (s.total || 0) + ' failed'),
      el('span', '', boardOnly ? (r.board ? boardSummary(r.board) : '') : parts.join(' · ') || (r.error ? '' : 'nothing ran')));
    box.appendChild(v);
    if (r.error) box.appendChild(el('div', 'hint bad', r.error));
    const acts = el('div', 'acts');
    const copy = el('button', 'tb go', 'Copy report for Claude'); copy.type = 'button';
    copy.addEventListener('click', () => copyText(r.text || '').then(() => { copy.textContent = 'Copied ✓'; setTimeout(() => { copy.textContent = 'Copy report for Claude'; }, 1600); }));
    const dl = el('button', 'tb', 'Download .txt'); dl.type = 'button';
    dl.addEventListener('click', () => { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([r.text || ''], { type: 'text/plain' })); a.download = 'hyperion-lab-' + j.id.slice(0, 8) + '.txt'; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000); });
    acts.append(copy, dl);
    if (r.run_url) { const a = el('a', 'tb', 'See it on GitHub'); a.href = r.run_url; a.target = '_blank'; a.rel = 'noopener'; acts.appendChild(a); }
    if (r.ok && (j.files || []).length && !j.saved && (!(j.files || []).some((f) => f.repo === 'hardware') || (r.board && r.board.ok))) {
      const sv = el('button', 'tb', 'Save to GitHub'); sv.type = 'button'; sv.style.background = 'var(--amber)'; sv.style.color = '#fff';
      sv.title = 'Make a pull request with this change'; sv.addEventListener('click', () => command('save'));
      acts.appendChild(sv);
    }
    box.appendChild(acts);
    if (j.saved) box.appendChild(savedBox(j.saved));
    box.appendChild(el('p', 'meta', [r.finished, r.commit && 'commit ' + r.commit, r.seconds && Math.round(r.seconds) + ' s of testing', j.note && '“' + j.note + '”'].filter(Boolean).join(' · ')));
    if ((r.changed || []).length) { const c = el('div', 'chips'); r.changed.forEach((f) => c.appendChild(el('span', '', f.path + (f.new ? ' · new' : ' · edited')))); box.appendChild(c); }
    const ul = el('ul', 'results');
    const rows = (r.results || []).slice().sort((a, b) => (a.ok === b.ok ? 0 : a.ok ? 1 : -1));
    rows.forEach((t) => {
      const li = el('li', t.ok ? 'ok' : 'no');
      const row = el('div', 'res');
      row.append(el('span', 'm', t.ok ? '✓' : '✗'), el('span', 'k', { sim: 'SIM', synth: 'SYNTH', check: 'CHECK' }[t.kind] || t.kind), el('span', '', t.name),
        el('span', 'g', t.gates ? Number(t.gates).toLocaleString('en-US') + ' gates' : (t.seconds != null ? t.seconds + ' s' : '')));
      li.appendChild(row);
      if (!t.ok) {
        const d = el('details'); d.open = rows.filter((x) => !x.ok).length <= 2;
        d.appendChild(el('summary', '', t.why || 'failed'));
        const lines = [];
        if (t.expect) lines.push('looks for: ' + t.expect);
        if (t.missing && t.missing.length) lines.push('modules nobody defines: ' + t.missing.join(', '));
        (t.problems || []).forEach((p) => lines.push('> ' + p));
        if (t.tail) lines.push('', t.tail);
        d.appendChild(el('pre', '', lines.join('\n')));
        if (t.wave && !t.wave.error) { const a = el('button', 'mini', 'See its waveform'); a.type = 'button'; a.style.marginTop = '8px'; a.addEventListener('click', () => panel('waves')); d.appendChild(a); }
        li.appendChild(d);
      }
      ul.appendChild(li);
    });
    box.appendChild(ul);
    const n = $('#n-report');
    n.hidden = false; n.className = 'n ' + (ok ? 'ok' : 'bad'); n.textContent = boardOnly ? 'board' : ok ? '✓' : (s.failed || '!') + ' ✗';
  }
  function savedBox(saved) {
    const box = el('div', 'saved');
    box.append(el('span', '', 'Saved to GitHub.'));
    (saved.prs || [saved]).forEach((pr) => {
      const a = el('a', '', (pr.repo && pr.repo.endsWith('hardware') ? 'hyperion-hardware ' : '') + '#' + pr.number + ' →'); a.href = pr.url; a.target = '_blank'; a.rel = 'noopener';
      box.append(a);
    });
    box.append(el('span', 'meta', 'Merge ' + ((saved.prs || []).length > 1 ? 'them' : 'it') + ' there when the Tests check is green' + ((saved.prs || []).length > 1 ? ' (hyperion-hardware first).' : '.')));
    return box;
  }

  // ── the github panel: each GitHub computer, and which step it's on ─────────────────────────────
  const JOB_COLOR = { run: 'var(--mint)', board: 'var(--copper)', send: 'var(--sky)' };
  const JOB_WORDS = { run: 'the tests', board: 'the board check', send: 'sending the report back' };
  function drawGitHub(j) {
    const box = $('#p-gh'), g = j && j.github, n = $('#n-gh');
    if (!g || !g.run_id) {
      n.hidden = true;
      box.innerHTML = '';
      const e = el('div', 'empty'), p = el('p');
      p.append(el('b', '', j && (j.state === 'waiting' || j.state === 'running') ? 'Looking for the run on GitHub…' : 'No run on GitHub yet.'), el('br'),
        (g && g.trouble) ? g.trouble : 'While a run goes, this shows each GitHub computer and which step it\'s on (the website looks every 12 seconds).');
      e.appendChild(p); box.appendChild(e);
      return;
    }
    n.hidden = false;
    // the report came back: GitHub is only tidying up (the website stops looking once the report is in)
    const over = g.status === 'completed' || j.state === 'done', good = j.state === 'done' || g.conclusion === 'success';
    n.className = 'n ' + (!over ? 'live' : good ? 'ok' : 'bad');
    n.textContent = !over ? '●' : good ? '✓' : '✗';
    box.innerHTML = '';
    const wrap = el('div', 'ghrun'), head = el('div', 'ghhead');
    head.append(el('b', '', 'GitHub run ' + g.run_id + ' · ' + (g.status === 'completed' ? (g.conclusion || 'done') : g.status.replace('_', ' '))));
    const a = el('a', '', 'open it on GitHub →'); a.href = g.url; a.target = '_blank'; a.rel = 'noopener'; head.appendChild(a);
    if (g.looked) head.appendChild(el('span', 'meta', 'looked ' + mmss(Math.max(0, (j.now || g.looked) - g.looked)) + ' ago'));
    wrap.appendChild(head);
    const jobs = el('div', 'ghjobs');
    (g.jobs || []).forEach((x) => {
      const key = x.name.split(' / ')[0];
      const b = el('div', 'box ghjob'); b.dataset.title = key + ' · ' + (JOB_WORDS[key] || 'a job'); b.style.setProperty('--jc', JOB_COLOR[key] || 'var(--violet)');
      b.dataset.note = x.status === 'completed' ? (x.conclusion || '') + (x.started && x.finished ? ' · ' + mmss(x.finished - x.started) : '') : x.started ? mmss((j.now || 0) - x.started) : '';
      const ol = el('ol');
      (x.steps || []).forEach(([name, st, c]) => {
        if (/^(Set up job|Complete job|Post )/.test(name)) return;
        const cls = st === 'in_progress' ? 'now' : c === 'success' ? 'ok' : c === 'skipped' ? 'skip' : c === 'failure' || c === 'cancelled' ? 'bad' : '';
        const li = el('li', cls); li.append(el('i', '', st === 'in_progress' ? '▸' : c === 'success' ? '✓' : c === 'skipped' ? '·' : c ? '✗' : '○'), el('span', '', name));
        ol.appendChild(li);
      });
      if (!(x.steps || []).length) ol.appendChild(el('li', '', x.status === 'queued' ? 'waiting for a GitHub computer…' : '…'));
      b.appendChild(ol);
      if (x.url) { const l = el('a', '', 'its log on GitHub →'); l.href = x.url; l.target = '_blank'; l.rel = 'noopener'; b.appendChild(l); }
      jobs.appendChild(b);
    });
    wrap.appendChild(jobs);
    if (j.bad_reports) wrap.appendChild(el('div', 'hint bad', 'GitHub has tried to send the report ' + j.bad_reports + ' time' + (j.bad_reports > 1 ? 's' : '') + ', and its signature didn\'t match this website\'s Lab secret' +
      (j.secret_ids && j.secret_ids.github ? ' (GitHub\'s secret id ' + j.secret_ids.github + ', this website\'s ' + j.secret_ids.site + ')' : '') + '.'));
    box.appendChild(wrap);
  }

  // ── the tests panel ────────────────────────────────────────────────────────────────────────────
  function lastResults() {
    const r = (S.job && S.job.report) || {}, out = {};
    (r.results || []).forEach((x) => { out[x.name] = out[x.name] || {}; out[x.name][x.kind] = x; });
    return out;
  }
  function showTests() {
    const box = $('#p-tests');
    box.innerHTML = '';
    if (!S.tests.length) { box.appendChild(el('div', 'empty', S.repoError || 'Getting the test list…')); return; }
    $('#n-tests').textContent = checks();
    const tools = el('div', 'ttools');
    const find = el('input', 'field'); find.type = 'search'; find.placeholder = 'Find a test'; find.setAttribute('aria-label', 'Find a test'); find.value = S.testFind || '';
    const all = el('button', 'tb go', '▶ Run every test'); all.type = 'button'; all.addEventListener('click', () => command('test all'));
    tools.append(find, all);
    if (changedFiles().length) { const mine = el('button', 'tb', '▶ The ones my changes use'); mine.type = 'button'; mine.addEventListener('click', () => command('test mine')); tools.appendChild(mine); }
    box.appendChild(tools);
    const list = el('div');
    box.appendChild(list);
    const last = lastResults();
    const draw = () => {
      const q = find.value.trim().toLowerCase(); S.testFind = find.value;
      list.innerHTML = '';
      const groups = [];
      S.tests.forEach((t) => {
        if (q && !t.name.toLowerCase().includes(q) && !t.files.some((f) => f.toLowerCase().includes(q))) return;
        let g = groups.find((x) => x.name === t.group);
        if (!g) groups.push(g = { name: t.group, tests: [] });
        g.tests.push(t);
      });
      groups.forEach((g) => {
        const sec = el('div', 'tgroup');
        const h = el('h3', '', g.name || 'Tests');
        const run = el('button', 'mini', '▶ these ' + g.tests.length); run.type = 'button';
        run.addEventListener('click', () => startRun({ tests: g.tests.map((t) => t.name) }, g.name + ' (' + g.tests.length + ' tests)'));
        h.appendChild(run); sec.appendChild(h);
        g.tests.forEach((t) => {
          const row = el('div', 'trow'), got = last[t.name] || {};
          const badge = (kind, has) => {
            const x = got[kind];
            const b = el('span', 'st' + (!has ? ' none' : x ? (x.ok ? ' ok' : ' bad') : ''), (kind === 'sim' ? 'SIM' : 'SYN') + (x ? (x.ok ? ' ✓' : ' ✗') : ''));
            b.title = !has ? '' : x ? (x.ok ? 'passed last run' : 'failed last run: ' + x.why) : 'not in the last run';
            return b;
          };
          const play = el('button', 'play', '▶ Run'); play.type = 'button'; play.setAttribute('aria-label', 'Run ' + t.name);
          play.addEventListener('click', () => startRun({ tests: [t.name] }, t.name));
          const gates = got.synth && got.synth.gates ? Number(got.synth.gates).toLocaleString('en-US') + ' gates' : '';
          row.append(badge('sim', t.expect !== '-'), badge('synth', t.top !== '-'), el('span', '', t.name), el('span', 'g', gates), play);
          row.title = t.files.join(' ');
          sec.appendChild(row);
        });
        list.appendChild(sec);
      });
      if (!groups.length) list.appendChild(el('p', 'meta', 'No test matches "' + q + '".'));
    };
    find.addEventListener('input', draw);
    draw();
  }

  // ── the board panel ────────────────────────────────────────────────────────────────────────────
  const pctColor = (p) => (p > 100 ? 'var(--bad)' : p > 80 ? 'var(--warn)' : 'var(--ok)');
  const num = (n) => Number(n).toLocaleString('en-US', { maximumFractionDigits: 1 });
  // A run that tested no chip files is judged by its board check; any other run by its tests.
  function runOk(r) {
    if (r.which === 'none' || r.hardware_only) return !!(r.board && (r.board.ok != null ? r.board.ok : r.board.build && r.board.build.ok));
    return !!r.ok;
  }

  function boardSummary(b) {
    const build = (b && b.build) || {};
    if (b && b.error && !build.top) return '[board] couldn\'t run: ' + b.error;
    const vb = b && b.virtual ? ' · virtual board ' + (b.virtual.scenarios || []).filter((x) => x.ok).length + '/' + (b.virtual.scenarios || []).length : '';
    if (build.skipped) {
      const a = b.arty || {};
      return '[board] ' + (!a.ok ? '? the Arty A7-100T fit didn\'t finish' : (a.verdict === 'too big' ? '✗ too big for' : '✓ fits on') + ' the Arty A7-100T (' +
        num(a.use.dsp) + ' of ' + num(a.capacity.dsp) + ' DSP blocks, ' + num(a.use.logic) + ' of ' + num(a.capacity.logic) + ' LUTs)') + vb;
    }
    if (build.ok) return '[board] ✓ fits, placed and routed with the open tools' + (build.fmax_mhz ? ' · up to ' + build.fmax_mhz + ' MHz' : '') + ' · bitstream made' +
      (b.virtual ? ' · virtual board ' + (b.virtual.scenarios || []).filter((x) => x.ok).length + '/' + (b.virtual.scenarios || []).length : '');
    if (build.fits) return '[board] ~ fits, but the bitstream wasn\'t made';
    return '[board] ✗ ' + (build.why || 'doesn\'t fit yet');
  }
  // the board, in pixels, its LEDs lit by how the virtual board did
  function boardPicture(b) {
    const c = el('canvas'); c.width = 100; c.height = 60; c.setAttribute('aria-hidden', 'true');
    const g = c.getContext('2d'), v = (b && b.virtual) || null, sc = (v && v.scenarios) || [];
    g.fillStyle = '#f6f4ef'; g.fillRect(0, 0, 100, 60);
    g.fillStyle = '#1d6b4a'; g.fillRect(8, 10, 84, 40);                       // the board
    g.fillStyle = '#145238'; for (let x = 10; x < 90; x += 4) g.fillRect(x, 48, 2, 2);   // the pins along the edge
    g.fillStyle = '#c9ccd6'; g.fillRect(2, 24, 9, 12); g.fillStyle = '#8a8fa3'; g.fillRect(3, 26, 7, 8);   // USB
    g.fillStyle = '#141728'; g.fillRect(40, 18, 24, 24);                     // the FPGA
    g.fillStyle = '#2b3157'; g.fillRect(42, 20, 20, 20);
    g.fillStyle = '#f5c431'; g.fillRect(44, 22, 2, 2);
    for (let i = 0; i < 4; i++) for (let k = 0; k < 4; k++) if ((i + k) % 2) { g.fillStyle = ['#8c9bff', '#5fe3c0', '#ff7aa8', '#6fc3ff'][(i + k) % 4]; g.fillRect(46 + i * 4, 26 + k * 3, 2, 1); }
    g.fillStyle = '#e2a35c'; g.fillRect(70, 14, 10, 6);                      // the crystal
    g.fillStyle = '#dcdce4'; g.fillRect(14, 13, 5, 4); g.fillRect(22, 13, 5, 4);   // the buttons
    // the LEDs: green for each scenario that passed, red for one that didn't, dark when there's nothing
    for (let i = 0; i < 6; i++) {
      const s = sc[i];
      g.fillStyle = !b ? '#2a2f45' : !v ? (i === 0 ? '#12b886' : '#3a4060') : s ? (s.ok ? '#12b886' : '#f03e5e') : '#3a4060';
      g.fillRect(14 + i * 4, 40, 2, 3);
    }
    return c;
  }
  function drawBoard(b, r) {
    const box = $('#p-board');
    if (!b) return;
    box.innerHTML = '';
    const build = b.build || {};
    const nb = $('#n-board'); nb.hidden = false;
    const allOk = b.ok != null ? b.ok : !!build.ok;
    nb.className = 'n ' + (allOk ? 'ok' : 'bad'); nb.textContent = allOk ? '✓' : '✗';
    const h = el('h2', 'ph', 'Board check: Arty A7-100T' + (b.build && !b.build.skipped ? ' · open-tools place and route' : ''));
    h.appendChild(el('small', '', 'XC7A100T · 100 MHz' + (build.skipped ? '' : ' · ' + (b.chip || '') + ' · ' + (b.clock_mhz || 25) + ' MHz')));
    box.appendChild(h);
    if (b.error) box.appendChild(el('div', 'hint bad', b.error));
    if (b.arty) {
      const a = b.arty;
      const av = el('p', 'bv', !a.ok ? '? The Arty A7-100T fit didn\'t finish: ' + (a.why || '') : a.verdict === 'too big' ? '✗ Too big for the Arty A7-100T' : '✓ Hyperion fits on the Arty A7-100T');
      av.style.setProperty('--bc', !a.ok ? 'var(--warn)' : a.verdict === 'too big' ? 'var(--bad)' : 'var(--ok)'); box.appendChild(av);
      if (a.ok && a.use) {
        const bars = el('div', 'bars'), names = { logic: 'logic (LUT6)', ff: 'flip-flops', bsram: 'block RAM (36 Kb)', dsp: 'DSP48 multipliers' };
        ['logic', 'ff', 'bsram', 'dsp'].forEach((k) => {
          const p = 100 * a.use[k] / a.capacity[k];
          const bar = el('div', 'bar'); bar.style.setProperty('--p', Math.max(1, Math.min(100, p)) + '%'); bar.style.setProperty('--bc', pctColor(p));
          bar.append(el('span', '', names[k]), el('em', '', num(a.use[k]) + ' of ' + num(a.capacity[k]) + ' · ' + (p < 1 && p > 0 ? '<1' : Math.round(p)) + '%'));
          const i = el('i'); i.appendChild(el('b')); bar.appendChild(i); bars.appendChild(bar);
        });
        box.appendChild(bars);
        box.appendChild(el('p', 'fine', 'From synthesis for the Arty\'s chip. The bitstream itself comes from Vivado (hyperion-hardware/docs/BOARDS.md says how).'));
      }
    }
    if (build.skipped) box.appendChild(el('p', 'bsub', 'Place and route (the open-tools check) is skipped in the Lab: it takes about half an hour, and GitHub\'s Tests run does it on every push.'));
    if (build.top) {
      let v, c;
      if (build.ok) { v = '✓ Hyperion fits on the board'; c = 'var(--ok)'; }
      else if (build.fits) { v = '~ It fits, but the bitstream wasn\'t made'; c = 'var(--warn)'; }
      else { v = '✗ ' + (build.why ? build.why[0].toUpperCase() + build.why.slice(1) : 'It doesn\'t fit yet'); c = 'var(--bad)'; }
      const bv = el('p', 'bv', v); bv.style.setProperty('--bc', c); box.appendChild(bv);
      if (build.fmax_mhz) box.appendChild(el('p', 'bsub', build.fast_enough === false
        ? 'It can only run at ' + build.fmax_mhz + ' MHz, slower than the board\'s ' + (b.clock_mhz || 27) + ' MHz clock.'
        : 'It can run at up to ' + build.fmax_mhz + ' MHz. The board\'s clock is ' + (b.clock_mhz || 27) + ' MHz, so that\'s fast enough.'));
    }
    const grid = el('div', 'bgrid'), left = el('div');
    if ((build.utilization || []).length) {
      left.appendChild(el('h3', '', 'What the board build uses'));
      const bars = el('div', 'bars');
      build.utilization.filter((u) => u.available).forEach((u) => {
        const p = 100 * u.used / u.available;
        const bar = el('div', 'bar'); bar.style.setProperty('--p', Math.max(1, Math.min(100, p)) + '%'); bar.style.setProperty('--bc', pctColor(p));
        bar.append(el('span', '', u.label), el('em', '', num(u.used) + ' of ' + num(u.available) + ' · ' + (p < 1 && p > 0 ? '<1' : Math.round(p)) + '%'));
        const i = el('i'); i.appendChild(el('b')); bar.appendChild(i); bars.appendChild(bar);
      });
      left.appendChild(bars);
    }
    if (build.ok) {
      const p = el('p', 'fine', 'The bitstream (' + build.bitstream + ') is the file you load onto the board: on the GitHub run\'s page, under Artifacts. ');
      if (r && r.run_url) { const a = el('a', '', 'Open the GitHub run'); a.href = r.run_url + '#artifacts'; a.target = '_blank'; a.rel = 'noopener'; p.appendChild(a); }
      left.appendChild(p);
    } else if ((build.problems || []).length) left.appendChild(el('pre', 'wave-none', build.problems.join('\n')));
    grid.appendChild(left);
    if ((b.parts || []).length) {
      const right = el('div');
      right.appendChild(el('h3', '', 'Would each part fit on its own?'));
      const ul = el('ul', 'parts'), order = { 'too big': 0, tight: 1, fits: 2 };
      b.parts.slice().sort((x, y) => (x.ok ? (order[x.verdict] ?? 3) : 4) - (y.ok ? (order[y.verdict] ?? 3) : 4) || (y.worst || 0) - (x.worst || 0)).forEach((p) => {
        const li = el('li');
        if (!p.ok) { li.style.setProperty('--bc', 'var(--faint)'); li.append(el('span', 'pm', '?'), el('span', '', p.name), el('span'), el('small', '', p.why || 'couldn\'t check')); }
        else {
          li.style.setProperty('--bc', pctColor(p.worst)); li.style.setProperty('--p', Math.max(1, Math.min(100, p.worst)) + '%');
          const i = el('i'); i.appendChild(el('b'));
          const what = ['logic', 'ff', 'bsram', 'dsp'].filter((k) => p.use[k]).map((k) => ({ logic: 'logic', ff: 'flip-flops', bsram: 'block RAM', dsp: 'multipliers' }[k] + ' ' + p.pct[k] + '%'));
          li.append(el('span', 'pm', { fits: '✓', tight: '~', 'too big': '✗' }[p.verdict] || '·'), el('span', '', p.name), i,
            el('small', '', (p.verdict === 'too big' ? 'needs ' + (p.worst / 100).toFixed(1) + '× what the board has · ' : p.verdict === 'tight' ? 'tight · ' : '') + what.join(' · ')));
        }
        ul.appendChild(li);
      });
      right.append(ul, el('p', 'fine', 'Estimates after synthesis for this chip. Placing and routing can need 10 to 20% more, so "tight" may not fit.'));
      grid.appendChild(right);
    }
    box.appendChild(grid);
    // the virtual board: the board in simulation, with a computer talking to it over a messy wire
    const v = b.virtual;
    const vb = el('div', 'vboard');
    vb.appendChild(boardPicture(b));
    const right = el('div');
    if (v) {
      const sc = v.scenarios || [];
      right.appendChild(el('h3', 'ph', 'The virtual board')).appendChild(el('small', '', sc.filter((x) => x.ok).length + ' of ' + sc.length + ' scenarios passed' + (v.seconds ? ' · ' + Math.round(v.seconds) + ' s' : '')));
      const ul = el('ul', 'scen');
      sc.slice().sort((x, y) => (x.ok === y.ok ? 0 : x.ok ? 1 : -1)).forEach((x) => {
        const li = el('li', x.ok ? 'ok' : 'no'), d = el('details'), sm = el('summary');
        const wire = (x.baud ? Number(x.baud).toLocaleString('en-US') + ' baud' : '') + (x.host_ppm ? ' · computer ' + (x.host_ppm > 0 ? '+' : '') + (x.host_ppm / 10000).toFixed(1) + '%' : '') + (x.gates ? ' · gate level' : '');
        const t = el('span'); t.append(el('b', '', x.name), ' — ', x.title || '');
        sm.append(el('span', 'm', x.ok ? '✓' : '✗'), t, el('em', '', wire + (x.sim_us ? ' · ' + (x.sim_us / 1000).toFixed(1) + ' ms' : '')));
        d.appendChild(sm);
        const cl = el('ul');
        (x.checks || []).forEach(([ok, text]) => cl.appendChild(el('li', ok ? '' : 'bad', (ok ? '✓ ' : '✗ ') + text)));
        if (!x.ok && x.why) cl.appendChild(el('li', 'bad', '→ ' + x.why));
        if (x.tail) cl.appendChild(el('li', '')).appendChild(el('pre', 'wave-none', x.tail.split('\n').slice(-8).join('\n')));
        d.appendChild(cl);
        d.open = !x.ok;
        li.appendChild(d); ul.appendChild(li);
      });
      right.append(ul, el('p', 'fine', 'Hyperion\'s board (16×16 tile, 50 MHz, 1 Mbaud) in simulation (sim/board_tb.v in hyperion-hardware): a computer whose clock runs fast or slow, noise on the wire, a reset button that bounces, the LEDs watched. The computer\'s side is host/hyperion_board.py, the program that talks to the real board.'));
    } else {
      right.appendChild(el('h3', 'ph', 'The virtual board'));
      right.appendChild(el('p', 'bsub', 'This board check is from before the virtual board. Run  board  again to see it.'));
    }
    vb.appendChild(right);
    box.appendChild(vb);
  }

  // ── the waves panel ────────────────────────────────────────────────────────────────────────────
  let waveList = [];
  function drawWaves(r) {
    waveList = ((r && r.results) || []).filter((t) => t.wave);
    const n = $('#n-waves');
    n.hidden = !waveList.length; n.textContent = waveList.length;
    if (waveList.length) redrawWaves(true);
  }
  function redrawWaves(force) {
    const box = $('#p-waves');
    if (!waveList.length || !window.HyperionWave) return;
    if (box.hidden && !force) return;
    box.innerHTML = '';
    box.appendChild(el('h2', 'ph', 'Waveforms')).appendChild(el('small', '', 'what every signal did, over time'));
    const w = el('div', 'waves');
    waveList.forEach((t) => {
      const part = el('div');
      const h3 = el('h3', '', (t.ok ? '✓ ' : '✗ ') + t.name);
      h3.style.color = t.ok ? 'var(--ink)' : 'var(--bad)';
      if (!t.ok && t.why) h3.appendChild(el('span', '', t.why));
      part.append(h3, HyperionWave.view(t.wave));
      w.appendChild(part);
    });
    box.appendChild(w);
  }

  // ── the welcome tab ────────────────────────────────────────────────────────────────────────────
  const CHEAT = [['test', 'run the tests your changes use (or every test)'], ['test tpu', 'run the tests with "tpu" in their name'], ['test all', 'run every test'],
    ['board', 'the Arty A7-100T fit, each part\'s fit, and the virtual board'], ['ping', 'is GitHub\'s Lab secret the same as this website\'s?'], ['doctor', 'everything the Lab knows about itself'],
    ['ls hardware/rtl', 'list a folder (the board\'s files are under hardware/)'], ['open hyperion_tpu.v:120', 'open a file, at a line'], ['grep busy', 'find words in the files'],
    ['diff', 'your changes, line by line'], ['compare', 'what changed between your last two runs'], ['report', 'the last report  (copy: copy it, for Claude)'],
    ['save', 'save a change that passed, as a pull request'], ['stop', 'stop the run that\'s going'], ['help', 'everything else']];
  function welcome() {
    const alert = $('#w-alert');
    alert.innerHTML = '';
    if (S.ready === false) {
      const n = el('div', 'note'); n.style.marginTop = '20px';
      n.appendChild(el('h3', '', 'The Lab isn\'t set up on this website yet'));
      const ol = el('ol');
      [['Make a GitHub token', ': github.com → Settings → Developer settings → Fine-grained tokens. Only the hyperion repository, with Actions, Contents and Pull requests set to Read and write.'],
        ['On PythonAnywhere', ', in a Bash console in this website\'s folder: python3 site_hyperion.py setup. It gives you a Lab key and a Lab secret.'],
        ['On GitHub', ': hyperion → Settings → Secrets and variables → Actions → New repository secret, HYPERION_LAB_SECRET, with the Lab secret.'],
        ['Check it', ' with python3 site_hyperion.py check, reload the website, and come back.']].forEach(([b, t]) => { const li = el('li'); li.append(el('b', '', b), t); ol.appendChild(li); });
      n.appendChild(ol);
      n.appendChild(el('p', 'meta', 'You can look through every file and the tests already. Running them needs the setup.'));
      alert.appendChild(n);
    } else if (S.ready && !signedIn()) {
      const n = el('div', 'note'); n.style.marginTop = '20px';
      n.append(el('h3', '', 'Sign in to run things'), el('p', '', 'Press Sign in at the top and type your Lab key (python3 site_hyperion.py show on PythonAnywhere prints it). Or type  key YOUR-KEY  in the terminal.'));
      alert.appendChild(n);
    } else if (S.ready && signedIn() && S.job && S.job.state === 'failed' && S.job.help === 'secret') {
      const n = el('div', 'note bad'); n.style.marginTop = '20px';
      n.append(el('h3', '', 'Your last run\'s report never arrived'), el('p', '', 'GitHub ran it, but this website couldn\'t check the report\'s signature: the Lab secret on GitHub isn\'t the same as this website\'s. The Report panel says how to fix it (2 minutes), then type  ping .'));
      const a = el('div', 'acts'), go = el('button', 'tb', 'Show me'); go.type = 'button'; go.addEventListener('click', () => panel('report'));
      const ping = el('button', 'tb go', '⇄ Check the connection'); ping.type = 'button'; ping.addEventListener('click', () => command('ping'));
      a.append(go, ping); n.appendChild(a);
      alert.appendChild(n);
    }
    const list = runs();
    $('#w-runs').hidden = !list.length;
    const ul = $('#w-runlist'); ul.innerHTML = '';
    list.slice(0, 8).forEach((x) => {
      const b = el('button'); b.type = 'button';
      if (x.ok != null) b.appendChild(el('span', 'm ' + (x.ok ? 'ok' : 'bad'), x.ok ? '✓' : '✗'));
      b.append(el('b', '', x.what || 'a run'), el('span', '', when(x.made) + (x.note ? ' · ' + x.note : '')));
      b.addEventListener('click', () => { panel('report'); watch(x.id, false); });
      const li = el('li'); li.appendChild(b); ul.appendChild(li);
    });
    const dl = $('#cheat');
    if (!dl.childElementCount) CHEAT.forEach(([c, d]) => { const dt = el('dt'); const k = el('code', '', c); k.title = 'Type it in the terminal'; k.addEventListener('click', () => { panel('term'); tin.value = c; tin.focus(); }); dt.appendChild(k); dl.append(dt, el('dd', '', d)); });
  }
  $$('.wcard').forEach((c) => c.addEventListener('click', () => {
    const g = c.dataset.go;
    if (g === 'all') command('test all');
    if (g === 'board') command('board');
    if (g === 'ping') command('ping');
    if (g === 'open') { S.folders.verilog = true; renderTree(); $('#side').classList.remove('shut'); $('#find').focus(); }
    if (g === 'term') { panel('term'); tin.value = 'help'; tin.focus(); }
  }));

  // ── the status line along the bottom ──────────────────────────────────────────────────────────
  function status() {
    const lab = $('#st-lab');
    lab.innerHTML = '';
    let dot = '', text = '';
    if (running()) {
      const g = S.job.github, step = g && (g.jobs || []).map((x) => (x.steps || []).find((st) => st[1] === 'in_progress')).filter(Boolean)[0];
      dot = 'live'; text = (S.job.state === 'waiting' ? 'Waiting for GitHub ' : 'Running on GitHub ') + mmss((S.job.now || Date.now() / 1000) - (S.job.started || S.job.made)) + (step ? ' · ' + step[0] : '');
    }
    else if (S.ready === false) { dot = 'warn'; text = 'Lab not set up on this website'; }
    else if (S.ready && !signedIn()) { dot = 'warn'; text = 'Signed out'; }
    else if (S.ready) { dot = 'ok'; text = 'Ready'; }
    else { text = 'Checking the Lab…'; }
    const gs = $('#gh-state'); gs.innerHTML = '';
    gs.append(el('span', 'dot ' + dot), el('span', '', text));
    lab.append(el('span', 'dot ' + dot), ' ', text);
    lab.style.display = 'inline-flex'; lab.style.alignItems = 'center'; lab.style.gap = '6px';
    const m = $('#st-main'); m.innerHTML = '';
    if (S.sha) { const a = el('a', '', 'chip ' + S.sha.slice(0, 7)); a.href = 'https://github.com/' + S.repo + '/commit/' + S.sha; a.target = '_blank'; a.rel = 'noopener'; a.title = S.message; m.appendChild(a); }
    if (S.hwSha) { const a = el('a', '', 'board ' + S.hwSha.slice(0, 7)); a.href = 'https://github.com/' + S.hwRepo + '/commit/' + S.hwSha; a.target = '_blank'; a.rel = 'noopener'; a.title = S.hwMessage; m.append(' · ', a); }
    const n = changedFiles().length;
    $('#st-changes').textContent = n ? n + ' changed file' + (n > 1 ? 's' : '') : 'no changes';
    const r = S.job && S.job.report, st = $('#st-run');
    st.textContent = r && r.summary && r.summary.total ? 'last run: ' + (r.ok ? '✓ all ' + r.summary.total + ' passed' : '✗ ' + r.summary.failed + ' of ' + r.summary.total + ' failed') : '';
    $('#tbusy').textContent = running() ? (S.job.state === 'waiting' ? 'waiting ' : 'running ') + mmss((S.job.now || Date.now() / 1000) - (S.job.started || S.job.made)) : '';
    $('#stop').hidden = !running();
    document.dispatchEvent(new CustomEvent('lab:status'));
    $('#run').hidden = running();
    $('#run-more').hidden = running();
    $('#side-foot').innerHTML = '';
    const foot = (label, repo, sha, msg) => { if (!sha) return; const a = el('a', '', sha.slice(0, 7)); a.href = 'https://github.com/' + repo + '/commit/' + sha; a.target = '_blank'; a.rel = 'noopener'; a.title = msg; $('#side-foot').append(label + ' @ ', a, '  '); };
    foot('chip', S.repo, S.sha, S.message); foot('board', S.hwRepo, S.hwSha, S.hwMessage);
    $('#panel').dataset.note = running() ? '● ' + (S.job.state === 'waiting' ? 'waiting' : 'running') : S.job && S.job.report ? 'last run ' + (S.job.report.ok ? '✓' : '✗') : '';
    runLabel();
  }
  setInterval(() => { if (running()) { S.job.now = (S.job.now || 0) + 1; status(); } }, 1000);

  // ── the commands ───────────────────────────────────────────────────────────────────────────────
  const HELP = [
    ['test', 'run the tests your changes use (every test if you haven\'t changed anything)'],
    ['test all', 'run every test, with your changes in place'],
    ['test <words>', 'run the tests whose names match, like  test attention  or  test bf16'],
    ['test file', 'run the tests that use the file you have open'],
    ['board', 'the board check: the Arty A7-100T fit, each part\'s fit, and the virtual board (GitHub\'s Tests run also places and routes it)'],
    ['ping', 'check the connection: does GitHub have this website\'s Lab secret? (about a minute)'],
    ['stop', 'stop the run that\'s going (on GitHub too)'],
    ['doctor', 'everything the Lab knows about itself, and what to fix'],
    ['  --board --no-board', 'with test: board check too, or not'],
    ['  --waves all|failed|off', 'with test: which waveforms to record'],
    ['  --no-synth', 'with test: skip synthesis (quicker)'],
    ['ls [folder]', 'list files  (tree for all of them)'],
    ['open <file>[:line]', 'open a file in the editor, at a line  (cat <file> prints it here)'],
    ['grep <words> [folder]', 'find words in the files, like  grep busy  or  grep "always @" hardware/rtl'],
    ['new <file>', 'start a new file in verilog/ or simulation/ (or the board\'s hardware/rtl/, hardware/sim/)'],
    ['changes', 'the files you\'ve changed'],
    ['diff [file]', 'your changes, line by line'],
    ['undo <file|all>', 'throw your changes away'],
    ['tests [words]', 'list the tests, and how they did last time'],
    ['report', 'print the last report  (copy: copy it, to send to Claude)'],
    ['runs', 'your recent runs  (run <number> opens one)'],
    ['compare [a] [b]', 'what changed between two runs (the last two, or run numbers from  runs )'],
    ['watch', 'follow the run that\'s going'],
    ['waves · github · board-panel · tests-panel', 'open a panel  (or Alt + 1 to 6)'],
    ['notify on|off', 'be told when a run finishes (the 🔔 at the top)'],
    ['save [title]', 'save a change that passed every test, as a pull request on GitHub'],
    ['key <your key>', 'sign in  (signout to sign out)'],
    ['set', 'see or change the run options:  set board on · set waves all · set synth off'],
    ['look day|night', 'day or night'],
    ['clear', 'clear the terminal'],
    ['about', 'what this is'],
  ];
  const COMMANDS = ['test', 'board', 'ping', 'stop', 'doctor', 'grep', 'compare', 'notify', 'ls', 'tree', 'open', 'cat', 'new', 'changes', 'status', 'diff', 'undo', 'tests', 'report', 'copy', 'runs', 'run', 'watch', 'waves', 'github', 'board-panel', 'tests-panel', 'save', 'key', 'signout', 'lock', 'set', 'look', 'clear', 'about', 'help', 'git', 'pwd', 'cd', 'whoami'];
  function words(line) { const out = []; line.replace(/"([^"]*)"|'([^']*)'|(\S+)/g, (m, a, b, c) => { out.push(a != null ? a : b != null ? b : c); }); return out; }
  function findPath(q) {
    if (!q) return null;
    const paths = allPaths();
    if (paths.includes(q)) return q;
    const hits = paths.filter((p) => p.endsWith('/' + q) || base(p) === q || base(p) === q + '.v');
    if (hits.length === 1) return hits[0];
    const loose = paths.filter((p) => p.toLowerCase().includes(q.toLowerCase()));
    return loose.length === 1 ? loose[0] : (hits[0] || null);
  }
  function suggest(q) { const s = allPaths().filter((p) => p.toLowerCase().includes(q.toLowerCase())).slice(0, 6); if (s.length) T.dim('  maybe: ' + s.join('  ')); }
  const LCS_MAX = 2500;
  function diffLines(a, b) {
    const A = a.split('\n'), B = b.split('\n');
    if (A.length * B.length > LCS_MAX * LCS_MAX / 4) return null;
    const n = A.length, m = B.length, L = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
    for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) L[i][j] = A[i] === B[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
    const out = []; let i = 0, j = 0;
    while (i < n || j < m) {
      if (i < n && j < m && A[i] === B[j]) { out.push([' ', A[i], i + 1]); i++; j++; }
      else if (j < m && (i >= n || L[i][j + 1] >= L[i + 1][j])) { out.push(['+', B[j], j + 1]); j++; }
      else { out.push(['-', A[i], i + 1]); i++; }
    }
    return out;
  }
  async function printDiff(p) {
    const c = S.changes[p];
    if (!c) { T.dim(p + ' isn\'t changed.'); return; }
    T.acc('── ' + p + (c.new ? ' (new file)' : ''));
    if (c.new) { c.text.split('\n').slice(0, 60).forEach((l) => T.ok('+ ' + l)); return; }
    let orig;
    try { orig = await getText(p); } catch (e) { T.bad(e.message); return; }
    const d = diffLines(orig, c.text);
    if (!d) { T.warn('Too big to compare here.'); return; }
    // each change, with two lines either side, and … between changes far apart
    const near = new Set();
    d.forEach((x, k) => { if (x[0] !== ' ') for (let q = k - 2; q <= k + 2; q++) near.add(q); });
    let shown = 0, prev = -1;
    for (let k = 0; k < d.length && shown < 240; k++) {
      if (!near.has(k)) continue;
      if (prev >= 0 && k > prev + 1) T.dim('  …');
      const x = d[k];
      T.line((x[0] === ' ' ? '  ' : x[0] + ' ') + x[1], x[0] === '+' ? 'ok' : x[0] === '-' ? 'bad' : 'dim');
      prev = k; shown++;
    }
    const adds = d.filter((x) => x[0] === '+').length, dels = d.filter((x) => x[0] === '-').length;
    T.dim('  ' + adds + ' line' + (adds === 1 ? '' : 's') + ' added, ' + dels + ' taken away' + (shown >= 240 ? ' (the start of it shown)' : ''));
  }
  function flags(args) {
    const o = {}, rest = [];
    for (let i = 0; i < args.length; i++) {
      const a = args[i];
      if (a === '--board') o.board = true;
      else if (a === '--no-board') o.board = false;
      else if (a === '--no-synth' || a === '--sim-only') o.synth = false;
      else if (a === '--synth') o.synth = true;
      else if (a === '--waves') { o.waves = args[++i]; }
      else if (/^--waves=/.test(a)) o.waves = a.split('=')[1];
      else rest.push(a);
    }
    if (o.waves && !['all', 'failed', 'off'].includes(o.waves)) { T.warn('--waves can be all, failed or off.'); delete o.waves; }
    return [o, rest];
  }
  async function command(line) {
    line = line.trim();
    if (!line) return;
    panel('term');
    const shown = /^(key|login|signin)\s+\S/i.test(line) ? line.split(/\s+/)[0] + ' ••••••' : line;   // never the key itself
    T.line(shown, 'tcmd');
    if (T.hist[T.hist.length - 1] !== shown) { T.hist.push(shown); T.hist = T.hist.slice(-80); store.set('hyperion-lab-history', T.hist); }
    T.at = -1;
    const [cmd, ...args] = words(line);
    const c = cmd.toLowerCase();
    try { await run(c, args, line); } catch (e) { T.bad('Something went wrong: ' + e.message); }
  }
  async function run(c, args, line) {
    if (c === 'help' || c === '?') {
      T.acc('Hyperion Lab: type a command, press Enter. Tab finishes a word, ↑ and ↓ go through what you typed before.');
      HELP.forEach(([a, b]) => T.line(a.padEnd(28) + b));
      T.dim('It\'s not a real shell: the tests run on GitHub\'s computers. The commands above are what it can do.');
      return;
    }
    if (c === 'clear' || c === 'cls') { tout.innerHTML = ''; return; }
    if (c === 'about' || c === 'whoami') {
      T.acc('Hyperion Lab · ' + S.repo + (S.sha ? ' @ ' + S.sha.slice(0, 7) : ''));
      T.line('Hyperion is an AI chip in Verilog. This Lab edits its files in your browser, runs its tests on GitHub,');
      T.line('and brings the report back here. ' + S.files.length + ' files · ' + S.tests.length + ' tests · ' + changedFiles().length + ' changed by you.');
      return;
    }
    if (c === 'pwd') { T.line('/' + S.repo + ' (main' + (S.sha ? ' @ ' + S.sha.slice(0, 7) : '') + ')'); return; }
    if (c === 'cd') { T.dim('There\'s no going into folders here: use  ls ' + (args[0] || 'verilog') + '  or  open <file>.'); return; }
    if (c === 'git') {
      const sub = (args[0] || '').toLowerCase();
      if (sub === 'status') return run('changes', []);
      if (sub === 'diff') return run('diff', args.slice(1));
      if (sub === 'log') { T.line('commit ' + S.sha); T.dim('    ' + S.message); return; }
      if (sub === 'commit' || sub === 'push') { T.dim('The Lab saves with  save : it makes a pull request with your tested change.'); return; }
      T.dim('Try  git status ,  git diff  or  git log .'); return;
    }
    if (/^(\.\/)?run_tests(\.sh)?$/.test(c)) {
      const m = (args[0] || 'all').toLowerCase();
      if (m === 'sim') return run('test', ['all', '--no-synth']);
      if (m === 'list') return run('tests', []);
      return run('test', ['all']);
    }
    if (['iverilog', 'vvp', 'yosys', 'python', 'python3', 'bash', 'sh', 'make', 'sudo', 'apt', 'npm', 'pip', 'rm', 'mv', 'cp'].includes(c)) {
      T.dim('This terminal runs Lab commands, not ' + c + ' itself: the tools are on GitHub\'s computers. Try  test <name>  or  help .'); return;
    }
    if (c === 'ls' || c === 'dir') {
      const dir = (args[0] || '').replace(/\/+$/, '');
      const prefix = dir ? dir + '/' : '';
      const paths = allPaths().filter((p) => p.startsWith(prefix));
      if (!paths.length) { T.bad('No folder called ' + dir + '.'); return; }
      const dirs = new Set(), files = [];
      paths.forEach((p) => { const rest = p.slice(prefix.length); if (rest.includes('/')) dirs.add(rest.split('/')[0] + '/'); else files.push(rest); });
      [...dirs].sort().forEach((d) => T.acc(d));
      const cols = files.sort().map((f) => (S.changes[prefix + f] ? '● ' : '  ') + f);
      for (let i = 0; i < cols.length; i += 3) T.line(cols.slice(i, i + 3).map((x) => x.padEnd(34)).join(''));
      return;
    }
    if (c === 'tree') {
      const dirs = {};
      allPaths().forEach((p) => { const d = p.includes('/') ? p.split('/').slice(0, -1).join('/') : '.'; dirs[d] = (dirs[d] || 0) + 1; });
      Object.keys(dirs).sort().forEach((d) => T.line(d.padEnd(30) + dirs[d] + ' file' + (dirs[d] > 1 ? 's' : '')));
      return;
    }
    if (c === 'open' || c === 'cat' || c === 'less' || c === 'more' || c === 'code' || c === 'nano' || c === 'vim') {
      if (!args[0]) { T.dim('Which file? Like  ' + c + ' verilog/mac_unit.v'); return; }
      const at = /^(.*?):(\d+)$/.exec(args[0]);
      const p = findPath(at ? at[1] : args[0]);
      if (!p) { T.bad('No file called ' + args[0] + '.'); suggest(at ? at[1] : args[0]); return; }
      if (c !== 'cat' && c !== 'less' && c !== 'more') { openFile(p, at ? +at[2] : 0); T.dim('Opened ' + p + (at ? ' at line ' + at[2] : '') + (editable(p) ? '.' : ' (read only).')); return; }
      const text = current(p) != null ? current(p) : await getText(p);
      const lines = text.split('\n');
      lines.slice(0, 300).forEach((l, i) => T.line(String(i + 1).padStart(4) + '  ' + l));
      if (lines.length > 300) T.dim('… ' + (lines.length - 300) + ' more lines:  open ' + p + '  to see them all.');
      return;
    }
    if (c === 'new' || c === 'touch') {
      let p = args[0] || '';
      if (p && !p.includes('/')) p = (/_test(bench)?\.v$|_tb\.v$/.test(p) ? 'simulation/' : 'verilog/') + p;
      if (p && !/\.(v|cst)$/.test(p)) p += '.v';
      if (!editable(p)) { T.bad('New files go in verilog/ or simulation/ (the chip), or hardware/rtl/, hardware/sim/ or hardware/boards/NAME/ (the board), and end in .v, like  new verilog/my_unit.v'); return; }
      if (allPaths().includes(p)) { T.dim(p + ' is already there: opening it.'); openFile(p); return; }
      const mod = base(p).replace(/\.v$/, '').replace(/[^A-Za-z0-9_]/g, '_');
      const text = /^(simulation|hardware\/sim)\//.test(p)
        ? '`timescale 1ns/1ps\nmodule ' + mod + ';\n    reg clk = 0;\n    always #5 clk = ~clk;\n\n    initial begin\n        // ...\n        $display("' + mod + ' works!");\n        $finish;\n    end\nendmodule\n'
        : '// ' + mod + ': what it does, in a line\nmodule ' + mod + ' (\n    input  clk,\n    input  reset\n);\n\nendmodule\n';
      S.changes[p] = { text, base: shaOf(p), new: true }; saveChanges();
      renderChanges(); openFile(p);
      T.ok('Made ' + p + '. Write it, then ' + (isHw(p) ? ' board  checks it with the board build and the virtual board.' : ' test  checks it compiles and turns into gates' + (p.startsWith('verilog/') ? ' (add a testbench with  new simulation/' + mod + '_test.v ).' : '.')));
      return;
    }
    if (c === 'changes' || c === 'status') {
      const list = Object.keys(S.changes).sort();
      if (!list.length) { T.dim('No changes. Open a file in verilog/ or simulation/ and change it.'); return; }
      list.forEach((p) => T.line((S.changes[p].new ? 'new      ' : 'changed  ') + p, S.changes[p].new ? 'ok' : 'warn'));
      const old = list.filter((p) => S.changes[p].base && S.sha && S.changes[p].base !== S.sha);
      if (old.length) T.dim('  (' + old.length + ' started from an older Hyperion; if those files changed on GitHub since, check them with diff)');
      return;
    }
    if (c === 'diff') {
      const list = args[0] ? [findPath(args[0])] : Object.keys(S.changes).sort();
      if (!list.length) { T.dim('No changes to show.'); return; }
      for (const p of list) { if (!p) { T.bad('No file called ' + args[0] + '.'); continue; } await printDiff(p); }
      return;
    }
    if (c === 'undo' || c === 'discard' || c === 'reset') {
      if (!args[0]) { T.dim('Which file? Like  undo verilog/mac_unit.v  (or  undo all ).'); return; }
      if (args[0] === 'all') {
        const list = Object.keys(S.changes);
        if (!list.length) { T.dim('Nothing to undo.'); return; }
        if (args[1] !== '--sure') { T.warn('That throws away your changes to ' + list.length + ' file' + (list.length > 1 ? 's' : '') + '. Type  undo all --sure  to do it.'); return; }
        list.forEach((p) => undo(p)); T.ok('Done: everything is back to GitHub\'s version.'); return;
      }
      const p = findPath(args[0]);
      if (!p || !S.changes[p]) { T.bad(args[0] + ' isn\'t changed.'); return; }
      undo(p); T.ok('Undone: ' + p + '.'); return;
    }
    if (c === 'tests') {
      const list = args.length ? matchTests(args) : S.tests;
      const last = lastResults();
      let group = null;
      list.forEach((t) => {
        if (!args.length && t.group !== group) { group = t.group; T.acc('# ' + group); }
        const got = last[t.name] || {}, x = got.sim || got.synth;
        T.line((x ? (got.sim && !got.sim.ok) || (got.synth && !got.synth.ok) ? '✗ ' : '✓ ' : '· ') + t.name.padEnd(34) + t.files.filter((f) => !f.startsWith('simulation/')).map(base).join(' '), x ? (x.ok ? 'ok' : 'bad') : '');
      });
      const sims = list.filter((t) => t.expect !== '-').length, syns = list.filter((t) => t.top !== '-').length;
      if (!list.length) T.dim('No test matches. Type  tests  for all of them.');
      else T.dim('  ' + list.length + ' part' + (list.length > 1 ? 's' : '') + ' · ' + (sims + syns) + ' tests (' + sims + ' simulation + ' + syns + ' synthesis) · run one with  test <name>');
      return;
    }
    if (c === 'test' || c === 'tests-run' || c === 'run-tests') {
      const [o, rest] = flags(args);
      const what = rest.join(' ').toLowerCase();
      if (!S.tests.length) { T.bad('The test list isn\'t here yet (GitHub\'s files are still loading). Try again in a moment.'); return; }
      if (!what || what === 'mine' || what === 'changed') {
        const ch = changedFiles();
        if (!ch.length) { if (what) { T.dim('You haven\'t changed anything, so: every test.'); } return startRun(Object.assign({ which: 'all' }, o), 'every test'); }
        return startRun(Object.assign({ which: 'affected' }, o), 'the tests your changes use (' + ch.map(base).join(', ') + ')');
      }
      if (what === 'all' || what === 'everything') return startRun(Object.assign({ which: 'all' }, o), 'every test');
      if (what === 'file' || what === 'this') {
        if (S.active === 'welcome') { T.dim('Open a file first, then  test file  runs its tests.'); return; }
        const ts = testsUsing(S.active);
        if (!ts.length) return runFile(S.active);
        return startRun(Object.assign({ tests: ts.map((t) => t.name) }, o), 'the tests that use ' + base(S.active));
      }
      const hits = matchTests(rest);
      if (!hits.length) { T.bad('No test matches "' + rest.join(' ') + '". Type  tests  to see them all.'); return; }
      T.dim('  ' + hits.length + ' test' + (hits.length > 1 ? 's' : '') + ': ' + hits.map((t) => t.name).join(', '));
      return startRun(Object.assign({ tests: hits.map((t) => t.name) }, o), hits.length === 1 ? hits[0].name : hits.length + ' tests matching "' + rest.join(' ') + '"');
    }
    if (c === 'board') {
      const [o, rest] = flags(args);
      if (rest.length) {
        const hits = matchTests(rest);
        if (!hits.length) { T.bad('No test matches "' + rest.join(' ') + '".'); return; }
        return startRun(Object.assign({ tests: hits.map((t) => t.name), board: true, synth: o.synth }, o), 'the board check, and the fit of ' + hits.length + ' part' + (hits.length > 1 ? 's' : ''));
      }
      return startRun({ tests: [], board: true, waves: 'off' }, 'the board check');
    }
    if (c === 'watch') {
      const id = (S.job && S.job.id) || (runs()[0] || {}).id;
      if (!id) { T.dim('Nothing to watch yet.'); return; }
      watch(id, true); return;
    }
    if (c === 'runs') {
      const list = runs();
      if (!list.length) { T.dim('No runs from this browser yet.'); return; }
      list.slice(0, 15).forEach((x, i) => T.line(String(i + 1).padStart(2) + '  ' + when(x.made).padEnd(18) + x.what));
      T.dim('  run <number> opens one.'); return;
    }
    if (c === 'run') {
      const list = runs(), n = parseInt(args[0], 10);
      const id = n >= 1 && n <= list.length ? list[n - 1].id : args[0];
      if (!id) { T.dim('Which one? Type  runs  for the list, then  run 1 .'); return; }
      watch(id, false); panel('report'); return;
    }
    if (c === 'report') {
      const r = S.job && S.job.report;
      if (!r) { T.dim(S.job && running() ? 'It\'s still running: the report comes when it\'s done.' : 'No report yet. Run something first.'); return; }
      T.lines(r.text || '(the report has no text)');
      return;
    }
    if (c === 'copy') {
      const r = S.job && S.job.report;
      if (!r) { T.dim('No report to copy yet.'); return; }
      await copyText(r.text || ''); T.ok('Copied the report. Paste it to Claude.'); return;
    }
    if (c === 'waves' || c === 'waveforms') { if (!waveList.length) { T.dim('No waveforms in the last run. Failed simulations get one; or  test <name> --waves all .'); return; } panel('waves'); return; }
    if (c === 'github' || c === 'gh') { panel('gh'); return; }
    if (c === 'ping' || c === 'check') return startPing();
    if (c === 'stop' || c === 'cancel' || c === 'kill') return stopRun();
    if (c === 'notify' || c === 'bell') {
      const v = (args[0] || '').toLowerCase();
      if (v === 'on' || v === 'off') await setBell(v === 'on');
      T.line('notify  ' + (S.bell ? 'on: you\'re told when a run finishes (a notification, and the tab\'s title)' : 'off  (notify on, or the 🔔 at the top)'));
      return;
    }
    if (c === 'doctor') return doctor();
    if (c === 'grep' || c === 'find' || c === 'search') return grep(args);
    if (c === 'compare' || c === 'cmp') return compare(args);
    if (c === 'board-panel') { panel('board'); return; }
    if (c === 'tests-panel') { panel('tests'); return; }
    if (c === 'save') {
      const j = S.job, r = j && j.report;
      if (!j || !r) { T.dim('Run your change first: when every test passes, save makes it a pull request.'); return; }
      if (j.saved) { T.ok('Already saved: ' + j.saved.url); return; }
      if (!(j.files || []).length) { T.dim('That run tested Hyperion as it is: there\'s nothing to save.'); return; }
      if (!r.ok) { T.bad('Only a change whose tests all passed can be saved. Fix it, run it again, then save.'); return; }
      if (!signedIn()) { T.bad('Sign in first:  key YOUR-LAB-KEY'); return; }
      T.acc('▸ Saving to GitHub…');
      const body = { key: S.key };
      if (args.length) body.title = args.join(' ').slice(0, 100);
      let x;
      try { x = await (await fetch(API + 'job/' + encodeURIComponent(j.id) + '/save', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })).json(); }
      catch (e) { T.bad('Couldn\'t reach the website.'); return; }
      if (!x || !x.saved) { T.bad((x && x.error) || 'That didn\'t work.'); return; }
      j.saved = x.saved; showReport(j);
      T.ok('✓ Saved: pull request #' + x.saved.number + ' · ' + x.saved.url);
      T.dim('  Merge it on GitHub when its Tests check is green. Then  undo all --sure  here, since GitHub has your change.');
      return;
    }
    if (c === 'key' || c === 'login' || c === 'signin') {
      if (!args[0]) { togglePop(keyPop, $('#key-btn'), true); $('#key').focus(); return; }
      $('#remember').checked = S.remember; signIn(args[0], true); T.ok('Signed in' + (S.remember ? ' (remembered on this computer)' : '') + '. The key is checked when you run something.');
      return;
    }
    if (c === 'signout' || c === 'logout' || c === 'lock') { if (S.unlocked) { T.ok('Locking the Lab…'); lock(); return; } signIn('', true); T.ok('Signed out.'); return; }
    if (c === 'set') {
      if (args.length >= 2) {
        const [k, v] = [args[0].toLowerCase(), args[1].toLowerCase()];
        if (k === 'board' || k === 'synth') S.settings[k] = ['on', 'yes', 'true', '1'].includes(v);
        else if (k === 'waves' && ['all', 'failed', 'off'].includes(v)) S.settings.waves = v;
        else { T.bad('Try  set board on|off ,  set synth on|off  or  set waves failed|all|off .'); return; }
        saveSettings(); showSettings();
      }
      T.line('board  ' + (S.settings.board ? 'on ' : 'off') + '      the board check, with every run');
      T.line('synth  ' + (S.settings.synth ? 'on ' : 'off') + '      synthesis too, not just simulation');
      T.line('waves  ' + S.settings.waves.padEnd(9) + 'waveforms: of failed tests, the first 4, or none');
      return;
    }
    if (c === 'look' || c === 'theme') {
      const v = (args[0] || '').toLowerCase();
      if (!['day', 'night', 'auto', 'light', 'dark'].includes(v)) { T.dim('look day, look night, or look auto (night after sunset).'); return; }
      setLook(v === 'day' || v === 'light' ? 'light' : v === 'night' || v === 'dark' ? 'dark' : 'auto'); T.ok('OK.'); return;
    }
    T.bad('Not a Lab command: ' + c + '. Type  help  to see them all.');
  }

  // doctor: everything the Lab knows about itself, and what to do about it
  async function doctor() {
    const ok = (t) => T.ok('✓ ' + t), bad = (t) => T.bad('✗ ' + t), meh = (t) => T.warn('~ ' + t);
    T.acc('Hyperion Lab doctor');
    let st = null;
    try { st = await (await fetch(API + 'status')).json(); } catch (e) { /* below */ }
    if (!st) bad('This website didn\'t answer.');
    else if (!st.ready) bad('The Lab isn\'t set up on this website: python3 site_hyperion.py setup, on PythonAnywhere.');
    else ok('The Lab is set up on this website (' + st.repo + '). Its Lab secret\'s id: ' + (st.secret_id || '?'));
    if (S.unlocked) ok('Unlocked with the Sigil on this browser.'); else if (S.key) ok('Signed in on this browser.'); else meh('Not signed in:  key YOUR-LAB-KEY');
    if (S.sha) ok('The chip\'s files: ' + S.repo + ' @ ' + S.sha.slice(0, 7)); else bad(S.repoError || 'The chip\'s files didn\'t load.');
    if (S.hwSha) ok('The board\'s files: ' + S.hwRepo + ' @ ' + S.hwSha.slice(0, 7)); else meh(S.hwError || 'The board\'s files didn\'t load.');
    if (S.lastPing && S.lastPing.ok) ok('The last connection check (' + when(S.lastPing.at) + ') passed: GitHub has this website\'s Lab secret.');
    else meh('No connection check yet from this browser: type  ping  (about a minute).');
    const last = runs()[0];
    if (last) {
      let j = null;
      try { j = await (await fetch(API + 'job/' + encodeURIComponent(last.id))).json(); } catch (e) { /* below */ }
      if (!j || !j.state) meh('Your last run (' + when(last.made) + ') isn\'t on this website any more.');
      else if (j.state === 'done') ok('Your last run (' + (last.what || '') + ', ' + when(j.made) + ') came back with its report.');
      else if (j.state === 'failed') { bad('Your last run (' + when(j.made) + ') didn\'t finish: ' + (j.error || '?')); }
      else meh('Your last run (' + when(j.made) + ') is still ' + j.state + (j.github && j.github.url ? ': ' + j.github.url : '') + '.');
      if (j && j.bad_reports) bad('GitHub\'s report for it was refused ' + j.bad_reports + ' time' + (j.bad_reports > 1 ? 's' : '') + ': the Lab secrets don\'t match.');
    }
    T.line('notify ' + (S.bell ? 'on' : 'off') + ' · ' + changedFiles().length + ' changed file' + (changedFiles().length === 1 ? '' : 's') + ' · ' + checks() + ' tests known', 'dim');
  }

  // grep: words in the files (fetches the ones it needs from GitHub, a few at a time)
  async function grep(args) {
    if (!args.length) { T.dim('What to look for? Like  grep busy  or  grep "always @" hardware/rtl'); return; }
    const words = args[0], where = (args[1] || '').replace(/\/+$/, '');
    let re;
    try { re = new RegExp(words.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'i'); } catch (e) { T.bad('Can\'t look for that.'); return; }
    const kinds = /\.(v|sv|vh|py|sh|md|yml|yaml|cst|xdc|txt)$/;
    const pool = allPaths().filter((p) => kinds.test(p) && (where ? p.startsWith(where + '/') || p === where : /^(verilog|simulation|hardware\/(rtl|sim|boards|host|tools))\//.test(p)));
    if (!pool.length) { T.bad('No files to look in' + (where ? ' under ' + where : '') + '.'); return; }
    T.dim('  looking in ' + pool.length + ' files…');
    let hits = 0, filesHit = 0;
    const out = [];
    for (let i = 0; i < pool.length; i += 8) {
      const texts = await Promise.all(pool.slice(i, i + 8).map((p) => (current(p) != null ? Promise.resolve(current(p)) : getText(p).catch(() => ''))));
      texts.forEach((text, k) => {
        const p = pool[i + k];
        let any = false;
        String(text).split('\n').forEach((line, n) => {
          if (re.test(line) && hits < 200) { out.push([p, n + 1, line.trim().slice(0, 150)]); hits++; any = true; }
        });
        if (any) filesHit++;
      });
    }
    let last = '';
    out.forEach(([p, n, line]) => { if (p !== last) { T.acc(p); last = p; } T.line(String(n).padStart(5) + '  ' + line); });
    T.dim('  ' + (hits ? hits + (hits >= 200 ? '+' : '') + ' line' + (hits === 1 ? '' : 's') + ' in ' + filesHit + ' file' + (filesHit === 1 ? '' : 's') + ' · open FILE:LINE goes there' : 'not found'));
  }

  // compare: what changed between two runs
  async function compare(args) {
    const list = runs();
    const pick = (a, d) => { const n = parseInt(a, 10); return n >= 1 && n <= list.length ? list[n - 1] : list[d]; };
    const A = pick(args[1], 1), B = pick(args[0], 0);
    if (!A || !B || A.id === B.id) { T.dim('There need to be two runs from this browser. Type  runs  for the list.'); return; }
    let a, b;
    try { [a, b] = await Promise.all([A, B].map((x) => fetch(API + 'job/' + encodeURIComponent(x.id)).then((r) => r.json()))); } catch (e) { T.bad('Couldn\'t reach the website.'); return; }
    const ra = (a && a.report) || {}, rb = (b && b.report) || {};
    if (!ra.results || !rb.results) { T.dim('Both runs need a report.'); return; }
    T.acc('compare: ' + (A.what || 'run') + ' (' + when(A.made) + ')  →  ' + (B.what || 'run') + ' (' + when(B.made) + ')');
    const key = (x) => x.kind + ':' + x.name, ma = {}, mb = {};
    ra.results.forEach((x) => { ma[key(x)] = x; }); rb.results.forEach((x) => { mb[key(x)] = x; });
    let same = 0, changed = 0;
    Object.keys(Object.assign({}, ma, mb)).sort().forEach((k) => {
      const x = ma[k], y = mb[k];
      const kind = k.split(':')[0].toUpperCase().padEnd(6), name = k.split(':').slice(1).join(':');
      if (x && y && x.ok === y.ok && (x.gates || 0) === (y.gates || 0)) { same++; return; }
      changed++;
      if (!x) T.line('+ ' + kind + name + (y.ok ? '  ✓ (new in the later run)' : '  ✗ (new, and failing)'), y.ok ? 'ok' : 'bad');
      else if (!y) T.dim('- ' + kind + name + '  (not in the later run)');
      else if (x.ok !== y.ok) T.line((y.ok ? '✓ ' : '✗ ') + kind + name + (y.ok ? '  fixed' : '  broke: ' + (y.why || '')), y.ok ? 'ok' : 'bad');
      else { const d = (y.gates || 0) - (x.gates || 0); T.line('~ ' + kind + name + '  ' + (d > 0 ? '+' : '') + d.toLocaleString('en-US') + ' gates (' + Number(y.gates).toLocaleString('en-US') + ')', d > 0 ? 'warn' : 'ok'); }
    });
    T.dim('  ' + changed + ' different · ' + same + ' the same');
    const fa = ra.board && ra.board.build && ra.board.build.fmax_mhz, fb = rb.board && rb.board.build && rb.board.build.fmax_mhz;
    if (fa && fb && fa !== fb) T.line('[board] fastest clock ' + fa + ' → ' + fb + ' MHz', fb >= fa ? 'board ok' : 'board bad');
  }

  // typing in the terminal
  $('#tform').addEventListener('submit', (e) => { e.preventDefault(); const v = tin.value; tin.value = ''; command(v); });
  tin.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
      if (!T.hist.length) return;
      e.preventDefault();
      if (T.at === -1) T.at = T.hist.length;
      T.at = Math.max(0, Math.min(T.hist.length, T.at + (e.key === 'ArrowUp' ? -1 : 1)));
      tin.value = T.hist[T.at] || '';
      return;
    }
    if (e.key === 'l' && e.ctrlKey) { e.preventDefault(); tout.innerHTML = ''; return; }
    if (e.key !== 'Tab') return;
    e.preventDefault();
    const v = tin.value, parts = v.split(/\s+/), last = parts[parts.length - 1] || '';
    let pool;
    if (parts.length <= 1) pool = COMMANDS;
    else if (['test', 'tests', 'board'].includes(parts[0])) pool = ['all', 'mine', 'file', '--board', '--no-board', '--no-synth', '--waves'].concat(S.tests.map((t) => t.name.split(/\s+/)[0].toLowerCase()));
    else if (parts[0] === 'notify') pool = ['on', 'off'];
    else if (parts[0] === 'set') pool = parts.length === 2 ? ['board', 'synth', 'waves'] : ['on', 'off', 'all', 'failed'];
    else if (parts[0] === 'look') pool = ['day', 'night', 'auto'];
    else pool = allPaths().concat([...new Set(allPaths().filter((p) => p.includes('/')).map((p) => p.split('/')[0] + '/'))]);
    const hits = [...new Set(pool.filter((x) => x.toLowerCase().startsWith(last.toLowerCase())))];
    if (!hits.length) return;
    if (hits.length === 1) { parts[parts.length - 1] = hits[0]; tin.value = parts.join(' ') + (hits[0].endsWith('/') ? '' : ' '); return; }
    let pre = hits[0];
    hits.forEach((h) => { while (!h.toLowerCase().startsWith(pre.toLowerCase())) pre = pre.slice(0, -1); });
    if (pre.length > last.length) { parts[parts.length - 1] = pre; tin.value = parts.join(' '); }
    else T.dim(hits.slice(0, 30).join('   '));
  });

  // ── drop .v files on the page: a file with the same name is replaced, anything else is new ────────
  let dragDepth = 0;
  const dropBox = $('#drop');
  const hasFiles = (e) => e.dataTransfer && [...(e.dataTransfer.types || [])].includes('Files');
  addEventListener('dragenter', (e) => { if (!hasFiles(e)) return; e.preventDefault(); dragDepth++; dropBox.hidden = false; });
  addEventListener('dragleave', (e) => { if (!hasFiles(e)) return; dragDepth = Math.max(0, dragDepth - 1); if (!dragDepth) dropBox.hidden = true; });
  addEventListener('dragover', (e) => { if (hasFiles(e)) e.preventDefault(); });
  addEventListener('drop', async (e) => {
    if (!hasFiles(e)) return;
    e.preventDefault(); dragDepth = 0; dropBox.hidden = true;
    const files = [...e.dataTransfer.files].filter((f) => /\.(v|cst)$/.test(f.name) && f.size < 400 * 1024);
    if (!files.length) { toast('Only .v (and .lpf or .xdc) files, under 400 KB.'); return; }
    panel('term');
    for (const f of files) {
      const text = await f.text();
      const same = allPaths().filter((p) => base(p) === f.name && editable(p));
      const p = same.length === 1 ? same[0] : (/_test(bench)?\.v$|_tb\.v$/.test(f.name) ? 'simulation/' : 'verilog/') + f.name.replace(/[^A-Za-z0-9_.-]/g, '_');
      if (!editable(p)) { T.bad(f.name + ': not a name the Lab can use.'); continue; }
      const isNew = !S.files.some((x) => x.path === p);
      const original = isNew ? null : await getText(p).catch(() => null);
      if (original === text) { T.dim(f.name + ' is the same as GitHub\'s ' + p + '.'); continue; }
      S.changes[p] = { text, base: shaOf(p), new: isNew };
      T.ok((isNew ? 'New file ' : 'Replaced ') + p + ' with your ' + f.name + ' (' + text.split('\n').length + ' lines).');
      openFile(p);
    }
    saveChanges(); renderChanges(); renderTree(); renderTabs();
  });
  $('#find').addEventListener('keydown', (e) => {
    if (e.key !== 'Enter') return;
    const first = $('#tree button:not(.fold)');
    if (first) { e.preventDefault(); first.click(); }
  });

  // ── starting up ────────────────────────────────────────────────────────────────────────────────
  T.line('┌─ hyperion-lab ──────────────────────────────────────────────┐', 'frame');
  T.line('│ the chip and the board · the tests run on GitHub, live here │', 'frame');
  T.line('└─────────────────────────────────────────────────────────────┘', 'frame');
  T.dim('Type  help  to see what it can do,  test  to run the tests, or  ping  to check the connection. Your changes stay in this browser until you run or save them.');
  renderTabs(); renderChanges(); welcome(); status();
  fetch(API + 'status').then((r) => r.json()).then((s) => {
    S.repo = s.repo || S.repo; S.hwRepo = s.hardware_repo || S.hwRepo; S.ready = !!s.ready; S.secretId = s.secret_id || '';
    if (!S.ready) T.warn('The Lab isn\'t set up on this website yet, so runs won\'t start. You can still look through everything. The Welcome tab says how to set it up.');
    welcome(); status();
  }).catch(() => { S.ready = null; status(); });
  loadRepo().catch((e) => { S.repoError = 'Couldn\'t get the file list from GitHub. ' + e.message; T.bad(S.repoError); })
    .then(() => loadTests().catch((e) => { T.bad('Couldn\'t read the test list: ' + e.message); }))
    .then(() => {
      renderTree(); showTests(); status();
      if (S.files.length) T.dim(S.files.length + ' files and ' + checks() + ' tests · the chip @ ' + S.sha.slice(0, 7) + (S.hwSha ? ' · the board @ ' + S.hwSha.slice(0, 7) : '') + (S.message ? ' (' + S.message.slice(0, 60) + ')' : ''));
      const n = changedFiles().length;
      if (n) T.warn('You have ' + n + ' changed file' + (n > 1 ? 's' : '') + ' from before: ' + changedFiles().map(base).join(', ') + '.  test  runs the tests they use.');
      const open = S.open.filter((p) => allPaths().includes(p));
      S.open = open; renderTabs();
      const asked = new URLSearchParams(location.search).get('run');
      if (asked) watch(asked, false);
      else if (runs()[0]) watch(runs()[0].id, false, true);   // the last run, quietly, for the panels
    });
  addEventListener('resize', () => { if (!$('#p-waves').hidden) redrawWaves(); });

  // ── for the IDE around the Lab (hyperion-lab-ide.js): the command palette, the next step, the levels ──
  window.HyperionLab = {
    command, panel, openFile, show, files: allPaths, changed: changedFiles, toast,
    state: () => {
      const r = S.job && S.job.report;
      return { ready: S.ready, signedIn: signedIn(), running: !!running(), active: S.active, open: S.open.slice(), files: S.files.length,
        changes: changedFiles().length, runs: runs().length, failedSecret: !!(S.job && S.job.state === 'failed' && S.job.help === 'secret'),
        report: r && r.summary ? { ok: !!r.ok, total: r.summary.total || 0, failed: r.summary.failed || 0 } : null,
        board: !!(r && r.board), saved: !!(S.job && S.job.saved) };
    },
  };
  document.dispatchEvent(new CustomEvent('lab:ready'));
})();
