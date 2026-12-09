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

  // ── the desk ──
  var state = null;
  function load() {
    call('state').then(function (d) {
      if (d._status === 401) { show('desk', false); show('who', false); return signinFlow(); }
      state = d;
      show('desk', true); show('who', true);
      $('until').textContent = 'until ' + new Date(d.until * 1000).toLocaleTimeString();
      drawMembers(d); drawCands(d); drawPasskeys(d); drawModelsPick(d); drawK3(d); health(); audit();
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

  function drawModelsPick(d) {
    var box = $('mmodels');
    box.textContent = '';
    Object.keys(d.models).forEach(function (m) {
      var c = el('input', { type: 'checkbox', value: m, checked: 'checked' });
      box.appendChild(el('label', null, c, d.models[m].name));
    });
  }

  function picked() { return Array.prototype.map.call(document.querySelectorAll('#mmodels input:checked'), function (c) { return c.value; }); }

  function addMember(how) {
    var name = $('mname').value.trim();
    if (!name) return say('msay', 'Who is it for?', 'bad');
    call('members/add', { name: name, days: $('mdays').value || null, per_day: $('mper').value, models: picked(), note: $('mnote').value, how: how }).then(function (d) {
      if (d._status !== 200) return say('msay', d.error || 'That didn\'t work.', 'bad');
      var out = $('mout');
      out.classList.remove('hidden');
      out.textContent = d.link ? d.link : d.key;
      say('msay', d.link ? 'Send this link to ' + name + ' privately (it works once, for ' + d.hours + ' hours):' : 'Their key, shown only now. Give it to ' + name + ' privately:', 'ok');
      $('mname').value = $('mnote').value = '';
      load();
    });
  }
  $('mlink').onclick = function () { addMember('link'); };
  $('mkey').onclick = function () { addMember('key'); };

  function drawMembers(d) {
    var tb = $('members');
    tb.textContent = '';
    if (!d.members.length) tb.appendChild(el('tr', null, el('td', { colspan: '6', 'class': 'note', text: 'Nobody yet.' })));
    d.members.forEach(function (m) {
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
      act('Delete', 'delete', 'Delete ' + m.name + ' for good?', true);
      var until = m.until ? ' (until ' + new Date(m.until * 1000).toLocaleDateString() + ')' : '';
      tb.appendChild(el('tr', null,
        el('td', null, el('b', { text: m.name }), el('div', { 'class': 'note', text: m.note || ('aeg_' + m.id + '_…') })),
        el('td', { text: when(m.made) + until }),
        el('td', { text: m.today + ' / ' + m.per_day }),
        el('td', { text: (m.models || []).join(', ') }),
        el('td', null, el('span', { 'class': 'pill ' + (m.off ? 'off' : 'on'), text: m.off ? 'off' : 'on' })),
        el('td', null, acts)));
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
