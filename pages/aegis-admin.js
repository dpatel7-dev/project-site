// Aegis's admin page. Everything is built with createElement and textContent: nothing the server sends is read as
// HTML. Every change goes with the X-Aegis header (which another website can't send) and our own cookie.
(function () {
  'use strict';
  var BASE = location.pathname.replace(/\/+$/, '');
  function $(id) { return document.getElementById(id); }
  function el(tag, attrs) {
    var e = document.createElement(tag);
    for (var k in (attrs || {})) { if (k === 'text') e.textContent = attrs[k]; else e.setAttribute(k, attrs[k]); }
    for (var i = 2; i < arguments.length; i++) if (arguments[i] != null) e.appendChild(typeof arguments[i] === 'string' ? document.createTextNode(arguments[i]) : arguments[i]);
    return e;
  }
  function show(id, on) { $(id).classList.toggle('hidden', !on); }
  function say(id, text, kind) { var s = $(id); s.textContent = text || ''; s.className = 'say' + (kind ? ' ' + kind : ''); }
  function when(t) { return t ? new Date(t * 1000).toLocaleString() : '-'; }

  function call(path, body) {
    var opts = { method: body === undefined ? 'GET' : 'POST', credentials: 'same-origin', headers: { 'X-Aegis': '1' } };
    if (body !== undefined) { opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body); }
    return fetch(BASE + '/' + path, opts).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (d) { d._status = r.status; return d; });
    });
  }

  // base64url <-> bytes, for the passkey calls
  function toBytes(s) { s = s.replace(/-/g, '+').replace(/_/g, '/'); while (s.length % 4) s += '='; var b = atob(s), a = new Uint8Array(b.length); for (var i = 0; i < b.length; i++) a[i] = b.charCodeAt(i); return a.buffer; }
  function toB64u(buf) { var b = new Uint8Array(buf), s = ''; for (var i = 0; i < b.length; i++) s += String.fromCharCode(b[i]); return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); }

  function makePasskey(o) {
    var pk = { challenge: toBytes(o.challenge), rp: o.rp, user: { id: toBytes(o.user.id), name: o.user.name, displayName: o.user.displayName },
               pubKeyCredParams: o.pubKeyCredParams, timeout: o.timeout, attestation: 'none', authenticatorSelection: o.authenticatorSelection,
               excludeCredentials: (o.excludeCredentials || []).map(function (c) { return { type: c.type, id: toBytes(c.id) }; }) };
    return navigator.credentials.create({ publicKey: pk }).then(function (c) {
      return { id: c.id, type: c.type, response: { clientDataJSON: toB64u(c.response.clientDataJSON), attestationObject: toB64u(c.response.attestationObject) } };
    });
  }
  function usePasskey(o) {
    var pk = { challenge: toBytes(o.challenge), rpId: o.rpId, timeout: o.timeout, userVerification: 'required',
               allowCredentials: (o.allowCredentials || []).map(function (c) { return { type: c.type, id: toBytes(c.id) }; }) };
    return navigator.credentials.get({ publicKey: pk }).then(function (c) {
      return { id: c.id, type: c.type, response: { clientDataJSON: toB64u(c.response.clientDataJSON), authenticatorData: toB64u(c.response.authenticatorData),
                                                   signature: toB64u(c.response.signature), userHandle: c.response.userHandle ? toB64u(c.response.userHandle) : null } };
    });
  }
  function passkeyTrouble(e) { return e && e.name === 'NotAllowedError' ? 'The passkey was cancelled or timed out.' : 'The passkey didn\'t work (' + (e && e.message || e) + ').'; }

  // ── first time: the one-time setup link ──
  var setupToken = (location.hash.match(/^#setup=([A-Za-z0-9_-]{20,})$/) || [])[1];
  if (setupToken) history.replaceState(null, '', location.pathname);         // (the token leaves the address bar at once)

  function setupFlow() {
    show('setup', true);
    $('setgo').addEventListener('click', function () {
      var p1 = $('sp1').value, p2 = $('sp2').value;
      if (p1 !== p2) return say('setsay', 'The two passwords are different.', 'bad');
      if (!window.PublicKeyCredential) return say('setsay', 'This browser can\'t make passkeys. Try Chrome, Safari or Edge.', 'bad');
      $('setgo').disabled = true;
      say('setsay', 'Checking…');
      call('setup/start', { token: setupToken, password: p1 }).then(function (d) {
        if (d._status !== 200) throw new Error(d.error || 'That didn\'t work.');
        say('setsay', 'Your device is asking for your fingerprint, face or PIN…');
        return makePasskey(d.options);
      }).then(function (cred) {
        return call('setup/finish', { token: setupToken, password: p1, name: $('spn').value, credential: cred });
      }).then(function (d) {
        if (d._status !== 200) throw new Error(d.error || 'That didn\'t work.');
        $('sp1').value = $('sp2').value = '';
        show('setup', false);
        say('say', 'All set. Sign in with your new password and passkey.', 'ok');
        signinFlow();
      }).catch(function (e) { $('setgo').disabled = false; say('setsay', e instanceof Error && !e.name.match(/NotAllowed|Abort/) ? e.message : passkeyTrouble(e), 'bad'); });
    });
  }

  // ── signing in ──
  function signinFlow() {
    show('signin', true);
    $('pw').focus();
    function go() {
      $('go').disabled = true;
      say('say', 'Checking…');
      var step;
      call('login/password', { password: $('pw').value }).then(function (d) {
        if (d._status !== 200) throw new Error(d.error || 'That didn\'t work.');
        step = d.step;
        say('say', 'Now your passkey…');
        return usePasskey(d.options);
      }).then(function (cred) {
        return call('login/passkey', { step: step, credential: cred });
      }).then(function (d) {
        if (d._status !== 200) throw new Error(d.error || 'That didn\'t work.');
        $('pw').value = '';
        show('signin', false);
        load();
      }).catch(function (e) { $('go').disabled = false; say('say', e instanceof Error && !(e.name || '').match(/NotAllowed|Abort/) ? e.message : passkeyTrouble(e), 'bad'); });
    }
    $('go').onclick = go;
    $('pw').onkeydown = function (e) { if (e.key === 'Enter') go(); };
  }

  // a date picked on this page: the start of that day here, in seconds (what the website keeps); and back
  function dayStart(v) { return v ? Math.round(new Date(v + 'T00:00').getTime() / 1000) : null; }
  function isoDay(t) { var d = new Date(t * 1000); return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2); }

  // ── scheduled wake-ups ──
  var REPEAT = { once: 'once', daily: 'every day', weekdays: 'weekdays' };
  var WHICH = { phaethon: 'Phaethon (Kimi K3)', code: 'Phaethon Code', hyperion: 'Kepler, Hermes and Orion' };
  function drawSchedule(d) {
    var box = $('sched'), pick = $('swhich'), was = pick.value;
    box.textContent = '';
    pick.textContent = '';
    Object.keys(WHICH).forEach(function (k) { if (d.endpoints[k]) pick.appendChild(el('option', { value: k, text: WHICH[k] })); });
    if (was) pick.value = was;
    var list = (d.schedule || []).slice().sort(function (a, b) { return a.at - b.at; });
    if (!list.length) box.appendChild(el('p', { 'class': 'note', text: 'Nothing scheduled.' }));
    list.forEach(function (x) {
      var del = el('button', { 'class': 'mini danger', text: 'Remove' });
      del.onclick = function () { call('schedule/' + x.id + '/delete', {}).then(load); };
      box.appendChild(el('div', { 'class': 'sched-row' }, el('b', { text: WHICH[x.which] || x.which }),
        el('span', { text: new Date(x.at * 1000).toLocaleString() + (x.repeat !== 'once' ? ' (' + REPEAT[x.repeat] + ')' : '') }),
        el('span', { 'class': 'note', text: x.minutes ? 'kept awake ' + x.minutes + ' min' : 'woken' }), del));
    });
  }
  $('sadd').onclick = function () {
    var v = $('sat').value;
    if (!v) return say('ssay', 'When should it wake?', 'bad');
    call('schedule/add', { which: $('swhich').value, at: Math.round(new Date(v).getTime() / 1000), minutes: Number($('smin').value), repeat: $('srep').value }).then(function (r) {
      if (r._status !== 200) return say('ssay', r.error || 'That didn\'t work.', 'bad');
      say('ssay', 'Scheduled.', 'ok');
      $('sat').value = '';
      load();
    });
  };
  setInterval(function () { if (state) call('tick'); }, 30000);    // (wake-ups that are due go out with a request: this is one)

  // ── the desk ──
  var state = null;
  function load() {
    call('state').then(function (d) {
      if (d._status === 401) { show('desk', false); show('who', false); return signinFlow(); }
      state = d;
      show('desk', true); show('who', true);
      $('until').textContent = 'until ' + new Date(d.until * 1000).toLocaleTimeString();
      drawModelsPick(d); drawOrgPick(d); drawEnterprises(d); drawMembers(d); drawCands(d); drawPasskeys(d); drawK3(d); drawSchedule(d); health(); audit();
      $('nyxspend').textContent = d.nyx && d.nyx.spend ? 'Helios\'s models (Aether and Nyx), for enterprises, this month: about $' + d.nyx.spend.toFixed(2) + ' (on Helios\'s endpoints, kept apart from its free use).' : '';
    });
  }

  var rate = 0;

  function drawK3(d) {
    var k = d.k3 || {}, now = Date.now() / 1000, open = [], held = [];
    rate = Number(k.rate) || 0;
    Object.keys(k.wakes || {}).forEach(function (w) {
      var x = k.wakes[w];
      if (x && x.hold && x.until > now) held.push(w + ' until ' + new Date(x.until * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }));
    });
    Object.keys(k.breaker || {}).forEach(function (w) { var b = k.breaker[w]; if (b && b.until > now) open.push(w); });
    var line = 'Kimi K3 this month: about $' + (k.spend || 0).toFixed(2) +
      (k.cap ? ' of your $' + k.cap + ' limit' : ' (no limit set)') + (k.rate ? ' · $' + k.rate + ' an hour while it answers.' : '.');
    line += k.quick ? ' The quick model answers while Kimi K3 wakes up.' : '';
    line += open.length ? ' Paused after errors (it tries again by itself in 10 minutes): ' + open.join(', ') + '.' : '';
    line += held.length ? ' Kept awake (peachytime): ' + held.join(', ') + ', or until it has answered someone.' : '';
    $('k3').textContent = line;
  }

  function health() {
    var box = $('eps');
    box.textContent = '';
    var names = { hyperion: 'Kepler, Hermes and Orion-Aegis', phaethon: 'Phaethon-Aegis (Kimi K3)', code: 'Phaethon-Code-Aegis (Kimi K3)' };
    call('health').then(function (h) {
      ['hyperion', 'phaethon', 'code'].forEach(function (k) {
        var x = h[k] || {}, line = x.error ? 'not reachable: ' + x.error : x.warm ? x.warm + ' awake' : x.starting ? 'waking up…' : 'asleep';
        var b = el('button', { text: 'Wake it' }), row = el('div', { 'class': 'row' }, b), said = el('small', { text: '' });
        var pick = null;
        if (k !== 'hyperion') {                     // Kimi K3: keep it awake a while (a demo, a meeting), with what that costs
          pick = el('select', { 'aria-label': 'Keep it awake for' });
          [[0, 'just wake it'], [15, 'keep awake 15 min'], [30, '30 min'], [60, '1 hour'], [120, '2 hours'], [240, '4 hours']].forEach(function (o) {
            pick.appendChild(el('option', { value: String(o[0]), text: o[1] + (o[0] && rate ? ' (about $' + (o[0] / 60 * rate).toFixed(2) + ')' : '') }));
          });
          row.insertBefore(pick, b);
        }
        b.onclick = function () {
          b.disabled = true;
          call('wake', { which: k, minutes: pick ? Number(pick.value) : 0 }).then(function (r) {
            said.textContent = r.error ? r.error : r.minutes ? 'Waking it, and keeping it awake ' + r.minutes + ' minutes (about $' + r.about.toFixed(2) + ').' : 'Waking it.';
            b.disabled = false;
            setTimeout(health, 3000);
          });
        };
        box.appendChild(el('div', { 'class': 'ep' }, el('b', { text: names[k] }), el('small', { text: line }), row, said));
      });
    });
  }

  // ── which models: a box of checkboxes, each line apart (Aegis's own, and Helios's Aether and Nyx) ──
  var LINES = { aegis: 'Aegis', aether: 'Aether', nyx: 'Nyx' };
  var HELIOS_LINES = ['aether', 'nyx'];
  function modelBoxes(box, d, chosen, onchange) {
    box.textContent = '';
    ['aegis', 'aether', 'nyx'].forEach(function (line) {
      var ids = Object.keys(d.models).filter(function (m) { return (d.models[m].line || 'aegis') === line; });
      if (!ids.length) return;
      var col = el('div', null, el('div', { 'class': 'line-name', text: LINES[line] }));
      ids.forEach(function (m) {
        var c = el('input', { type: 'checkbox', value: m });
        c.checked = chosen.indexOf(m) >= 0;
        if (onchange) c.onchange = onchange;
        col.appendChild(el('label', null, c, el('span', null, d.models[m].name, el('small', { text: d.models[m].about || '' }))));
      });
      box.appendChild(col);
    });
  }
  function ticked(box) { return Array.prototype.map.call(box.querySelectorAll('input[type=checkbox]:checked'), function (c) { return c.value; }); }
  function nameOf(m) { return state && state.models[m] ? state.models[m].name : m; }

  function drawModelsPick(d) {
    var aegis = Object.keys(d.models).filter(function (m) { return HELIOS_LINES.indexOf(d.models[m].line) < 0; });
    modelBoxes($('mmodels'), d, aegis);
    if (!$('emodels').childNodes.length) modelBoxes($('emodels'), d, aegis);
  }

  function drawOrgPick(d) {
    var pick = $('morg'), was = pick.value;
    pick.textContent = '';
    pick.appendChild(el('option', { value: '', text: 'None: a key of its own' }));
    d.enterprises.forEach(function (e) { pick.appendChild(el('option', { value: e.id, text: e.name })); });
    pick.value = d.enterprises.some(function (e) { return e.id === was; }) ? was : '';
    orgPicked();
  }
  function orgPicked() {
    var org = $('morg').value, e = state && state.enterprises.filter(function (x) { return x.id === org; })[0];
    show('mmodelsbox', !org); show('morgnote', !!org);
    if (e) $('mper').value = e.per_day;
  }
  $('morg').onchange = orgPicked;

  function addMember(how) {
    var name = $('mname').value.trim();
    if (!name) return say('msay', 'Who is it for?', 'bad');
    call('members/add', { name: name, org: $('morg').value || null, days: $('mdays').value || null, per_day: $('mper').value, starts: dayStart($('mstarts').value),
                          models: ticked($('mmodels')), note: $('mnote').value, how: how }).then(function (d) {
      if (d._status !== 200) return say('msay', d.error || 'That didn\'t work.', 'bad');
      showSecret($('mout'), d, name);
      say('msay', d.link ? 'Send this link to ' + name + ' privately (it works once, for ' + d.hours + ' hours):' : 'Their key, shown only now. Give it to ' + name + ' privately:', 'ok');
      $('mname').value = $('mnote').value = $('mstarts').value = '';
      load();
    });
  }
  function showSecret(out, d) { out.classList.remove('hidden'); out.textContent = d.link ? d.link : d.key; }
  $('mlink').onclick = function () { addMember('link'); };
  $('mkey').onclick = function () { addMember('key'); };

  // a key's own buttons: on/off, a new key, delete
  function keyActs(m) {
    var acts = el('div', { 'class': 'acts' });
    function act(label, what, confirmText, danger) {
      var b = el('button', { text: label, 'class': danger ? 'danger' : '' });
      b.onclick = function () {
        if (confirmText && !confirm(confirmText)) return;
        call('members/' + m.id + '/' + what, {}).then(function (r) {
          if (r.key) { var o = $('rout'); o.classList.remove('hidden'); o.textContent = 'New key for ' + m.name + ' (shown only now): ' + r.key; }
          load();
        });
      };
      acts.appendChild(b);
    }
    if (m.off) act('Turn on', 'on'); else act('Turn off', 'off', 'Turn off ' + m.name + '\'s access?', true);
    act('New key', 'rotate', 'Make a new key for ' + m.name + '? Their old one stops working at once.');
    act('Delete', 'delete', 'Delete ' + m.name + '\'s key for good?', true);
    return acts;
  }

  // ── enterprises ──
  function drawEnterprises(d) {
    var box = $('ents');
    box.textContent = '';
    if (!d.enterprises.length) box.appendChild(el('p', { 'class': 'note', text: 'No enterprises yet. Add one below, then give its people keys.' }));
    d.enterprises.forEach(function (e) {
      var keys = d.members.filter(function (m) { return m.org === e.id; });
      var head = el('div', { 'class': 'ent-head' }, el('b', { text: e.name }),
        el('span', { 'class': 'pill ' + (e.off ? 'off' : 'on'), text: e.off ? 'off' : 'on' }),
        el('span', { 'class': 'note', text: keys.length + (keys.length === 1 ? ' key' : ' keys') + ' · today ' + e.today + (e.all_per_day ? ' of ' + e.all_per_day : '') +
                                            (e.starts && e.starts * 1000 > Date.now() ? ' · opens ' + new Date(e.starts * 1000).toLocaleDateString() : '') +
                                            (e.until ? ' · until ' + new Date(e.until * 1000).toLocaleDateString() : '') }));
      var acts = el('div', { 'class': 'acts' });
      var onoff = el('button', { text: e.off ? 'Turn on' : 'Turn off', 'class': e.off ? '' : 'danger' });
      onoff.onclick = function () {
        if (!e.off && !confirm('Turn off ' + e.name + '? All ' + keys.length + ' of its keys stop until you turn it on again.')) return;
        call('enterprises/' + e.id + '/' + (e.off ? 'on' : 'off'), {}).then(load);
      };
      var del = el('button', { text: 'Delete', 'class': 'danger' });
      del.onclick = function () {
        if (!confirm('Delete ' + e.name + ' and its ' + keys.length + (keys.length === 1 ? ' key' : ' keys') + ' for good?')) return;
        call('enterprises/' + e.id + '/delete', {}).then(load);
      };
      acts.appendChild(onoff); acts.appendChild(del); head.appendChild(acts);

      // its models: saved as you tick
      var saved = el('div', { 'class': 'saved', role: 'status' });
      var models = el('div', { 'class': 'lines' });
      modelBoxes(models, d, e.models, function () {
        var want = ticked(models);
        if (!want.length) { saved.textContent = 'Keep at least one model (or turn the enterprise off).'; saved.style.color = 'var(--bad)'; return; }
        call('enterprises/' + e.id + '/models', { models: want }).then(function (r) {
          saved.style.color = '';
          saved.textContent = r._status === 200 ? 'Saved: its keys open ' + r.models.map(nameOf).join(', ') + '.' : (r.error || 'That didn\'t save.');
          e.models = r.models || e.models;
        });
      });

      // its numbers
      var per = el('input', { type: 'number', min: '1', value: String(e.per_day) });
      var all = el('input', { type: 'number', min: '1', value: e.all_per_day ? String(e.all_per_day) : '', placeholder: 'no limit' });
      var opens = el('input', { type: 'date', value: e.starts && e.starts * 1000 > Date.now() ? isoDay(e.starts) : '' });
      var keep = el('button', { 'class': 'mini', text: 'Save the limits' });
      var nsaved = el('div', { 'class': 'saved', role: 'status' });
      keep.onclick = function () {
        call('enterprises/' + e.id + '/limits', { per_day: per.value, all_per_day: all.value || null, days: 'keep', apply_per_day: true, starts: dayStart(opens.value) }).then(function (r) {
          nsaved.textContent = r._status === 200 ? 'Saved, for every key it has.' : (r.error || 'That didn\'t save.');
          if (r._status === 200) setTimeout(load, 900);
        });
      };
      var nums = el('div', { 'class': 'nums' }, el('div', null, el('label', { text: 'Requests a day, each key' }), per),
        el('div', null, el('label', { text: 'The whole company a day' }), all), el('div', null, el('label', { text: 'Opens on (empty: open now)' }), opens), keep);

      // its keys
      var tb = el('tbody');
      if (!keys.length) tb.appendChild(el('tr', null, el('td', { colspan: '5', 'class': 'note', text: 'No keys yet.' })));
      keys.forEach(function (m) {
        tb.appendChild(el('tr', null,
          el('td', null, el('b', { text: m.name }), el('div', { 'class': 'note', text: m.note || ('aeg_' + m.id + '_…') })),
          el('td', { text: when(m.made) }), el('td', { text: m.today + ' / ' + m.per_day }),
          el('td', null, el('span', { 'class': 'pill ' + (m.off ? 'off' : 'on'), text: m.off ? 'off' : 'on' })), el('td', null, keyActs(m))));
      });
      var table = el('table', null, el('thead', null, el('tr', null, el('th', { text: 'Who' }), el('th', { text: 'Since' }), el('th', { text: 'Today' }),
        el('th', { text: 'State' }), el('th'))), tb);

      // a key for someone there
      var who = el('input', { type: 'text', maxlength: '80', placeholder: 'Who at ' + e.name, style: 'max-width:240px' });
      var ksay = el('div', { 'class': 'say', role: 'status' });
      function addKey(how) {
        var name = who.value.trim();
        if (!name) { ksay.textContent = 'Who is it for?'; ksay.className = 'say bad'; return; }
        call('members/add', { name: name, org: e.id, per_day: e.per_day, how: how }).then(function (r) {
          if (r._status !== 200) { ksay.textContent = r.error || 'That didn\'t work.'; ksay.className = 'say bad'; return; }
          showSecret($('eout'), r);            // (outside the boxes, so it stays while they're drawn again)
          say('eksay', (r.link ? 'For ' + name + ' at ' + e.name + ': send this link privately (it works once, for ' + r.hours + ' hours):'
                               : name + '\'s key for ' + e.name + ', shown only now. Give it to them privately:'), 'ok');
          $('eksay').scrollIntoView({ block: 'nearest' });
          load();
        });
      }
      var link = el('button', { 'class': 'mini', text: 'Make a claim link' }), now = el('button', { 'class': 'mini', text: 'Make the key now' });
      link.onclick = function () { addKey('link'); };
      now.onclick = function () { addKey('key'); };

      box.appendChild(el('div', { 'class': 'ent' + (e.off ? ' is-off' : '') }, head, e.note ? el('div', { 'class': 'note', text: e.note }) : null,
        el('h3', { text: 'Models its keys open' }), models, saved,
        el('h3', { text: 'How much' }), nums, nsaved,
        el('h3', { text: 'Its keys' }), el('div', { 'class': 'scroll' }, table), el('div', { 'class': 'row' }, who, link, now), ksay));
    });
  }

  $('eadd').onclick = function () {
    var name = $('ename').value.trim();
    if (!name) return say('esay', 'What is the company called?', 'bad');
    var models = ticked($('emodels'));
    if (!models.length) return say('esay', 'Pick at least one model.', 'bad');
    call('enterprises/add', { name: name, days: $('edays').value || null, per_day: $('eper').value, all_per_day: $('eall').value || null, starts: dayStart($('estarts').value),
                              models: models, note: $('enote').value }).then(function (r) {
      if (r._status !== 200) return say('esay', r.error || 'That didn\'t work.', 'bad');
      say('esay', name + ' is added. Give its people keys in its box above.', 'ok');
      $('ename').value = $('enote').value = $('edays').value = $('eall').value = $('estarts').value = '';
      load();
    });
  };

  // ── keys of their own ──
  function drawMembers(d) {
    var tb = $('members');
    tb.textContent = '';
    var own = d.members.filter(function (m) { return !m.org || !d.enterprises.some(function (e) { return e.id === m.org; }); });
    if (!own.length) tb.appendChild(el('tr', null, el('td', { colspan: '6', 'class': 'note', text: 'None.' })));
    own.forEach(function (m) {
      var acts = keyActs(m);
      var edit = el('button', { text: 'Models' }), editRow = null;
      edit.onclick = function () {
        if (editRow) { editRow.remove(); editRow = null; return; }
        var box = el('div', { 'class': 'lines' }), ok = el('button', { 'class': 'mini main', text: 'Save' }), said = el('span', { 'class': 'saved' });
        modelBoxes(box, d, m.models || []);
        ok.onclick = function () {
          call('members/' + m.id + '/models', { models: ticked(box) }).then(function (r) { said.textContent = r._status === 200 ? 'Saved.' : (r.error || 'That didn\'t save.'); setTimeout(load, 700); });
        };
        var move = el('select', { 'aria-label': 'Move into an enterprise' });
        move.appendChild(el('option', { value: '', text: 'Move into an enterprise…' }));
        d.enterprises.forEach(function (e) { move.appendChild(el('option', { value: e.id, text: e.name })); });
        move.onchange = function () {
          if (move.value && confirm('Move ' + m.name + '\'s key into ' + move.options[move.selectedIndex].text + '? It then opens that enterprise\'s models.')) {
            call('members/' + m.id + '/enterprise', { org: move.value }).then(load);
          }
        };
        editRow = el('tr', { 'class': 'edit' }, el('td', { colspan: '6' }, box, el('div', { 'class': 'row' }, ok, d.enterprises.length ? move : null, said)));
        row.after(editRow);
      };
      acts.insertBefore(edit, acts.firstChild);
      var until = m.until ? ' (until ' + new Date(m.until * 1000).toLocaleDateString() + ')' : '';
      var row = el('tr', null,
        el('td', null, el('b', { text: m.name }), el('div', { 'class': 'note', text: m.note || ('aeg_' + m.id + '_…') })),
        el('td', { text: when(m.made) + until }),
        el('td', { text: m.today + ' / ' + m.per_day }),
        el('td', { text: (m.models || []).map(nameOf).join(', ') }),
        el('td', null, el('span', { 'class': 'pill ' + (m.off ? 'off' : 'on'), text: m.off ? 'off' : 'on' })),
        el('td', null, acts));
      tb.appendChild(row);
    });
    $('claims').textContent = d.claims.length ? 'Claim links not used yet: ' + d.claims.map(function (c) { return c.name + ' (until ' + when(c.until) + ')'; }).join(', ') : '';
  }

  function drawCands(d) {
    var tb = $('cands');
    tb.textContent = '';
    var waiting = (d.candidates || []).filter(function (c) { return c.decided == null; });
    if (!waiting.length) tb.appendChild(el('tr', null, el('td', { colspan: '5', 'class': 'note', text: 'Nothing waiting.' })));
    waiting.forEach(function (c) {
      var yes = el('button', { 'class': 'main', text: 'Approve' }), no = el('button', { text: 'Decline' });
      yes.onclick = function () { if (confirm('Use ' + c.version + ' for everyone with access?')) call('versions/decide', { model: c.model, version: c.version, approve: true }).then(load); };
      no.onclick = function () { call('versions/decide', { model: c.model, version: c.version, approve: false }).then(load); };
      var scores = Object.keys(c.scores || {}).map(function (k) { return k + ': ' + c.scores[k]; }).join(' · ');
      tb.appendChild(el('tr', null, el('td', { text: c.model }), el('td', { text: c.version }), el('td', { text: c.about || '' }), el('td', { text: scores }),
                        el('td', null, el('div', { 'class': 'acts' }, yes, no))));
    });
  }

  function drawPasskeys(d) {
    var tb = $('pks');
    tb.textContent = '';
    d.passkeys.forEach(function (p) {
      var rm = el('button', { 'class': 'danger', text: 'Remove' });
      rm.onclick = function () {
        if (!confirm('Remove the passkey "' + p.name + '"?')) return;
        call('passkeys/remove', { id: p.id }).then(function (r) { if (r._status !== 200) say('pksay', r.error, 'bad'); load(); });
      };
      tb.appendChild(el('tr', null, el('td', { text: p.name }), el('td', { text: when(p.added) }), el('td', { text: when(p.used) }), el('td', null, rm)));
    });
  }
  $('pkadd').onclick = function () {
    call('passkeys/start', {}).then(function (d) {
      if (d._status !== 200) throw new Error(d.error || 'That didn\'t work.');
      return makePasskey(d.options);
    }).then(function (cred) {
      return call('passkeys/finish', { name: $('pkname').value || 'another passkey', credential: cred });
    }).then(function (d) {
      if (d._status !== 200) throw new Error(d.error || 'That didn\'t work.');
      say('pksay', 'Added.', 'ok'); load();
    }).catch(function (e) { say('pksay', e instanceof Error && !(e.name || '').match(/NotAllowed|Abort/) ? e.message : passkeyTrouble(e), 'bad'); });
  };

  function audit() {
    call('audit').then(function (d) {
      var box = $('audit');
      box.textContent = '';
      (d.audit || []).forEach(function (a) {
        var more = Object.keys(a).filter(function (k) { return ['at', 'what', 'ip'].indexOf(k) < 0; }).map(function (k) { return k + '=' + a[k]; }).join(' ');
        box.appendChild(el('div', { text: when(a.at) + '  ' + a.what + (a.ip ? '  from ' + a.ip : '') + (more ? '  ' + more : '') }));
      });
    });
  }

  $('look').onclick = function () {
    $('look').disabled = true;
    say('vsay', 'Asking the Aegis endpoint (it may need to wake up)…');
    call('versions/look', {}).then(function (d) {
      $('look').disabled = false;
      if (d._status !== 200) return say('vsay', d.error || 'That didn\'t work.', 'bad');
      say('vsay', d.new ? d.new + ' new, waiting for you below.' : 'Nothing new.', 'ok');
      load();
    });
  };

  $('out').onclick = function () { call('logout', {}).then(function () { location.reload(); }); };
  $('outall').onclick = function () { if (confirm('End every admin session, on every device?')) call('logout', { everywhere: true }).then(function () { location.reload(); }); };

  if (setupToken) setupFlow(); else load();
})();
