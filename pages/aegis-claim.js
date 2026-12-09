// Aegis claim page: the secret is after the # (so no server ever logs it), used once, then taken out of the address bar.
(function () {
  'use strict';
  var token = (location.hash.match(/^#([A-Za-z0-9_-]{20,})$/) || [])[1];
  history.replaceState(null, '', location.pathname);
  var lead = document.getElementById('lead');
  if (!token) { lead.textContent = 'This link isn\'t complete. Ask for a new one.'; lead.className = 'bad'; return; }
  fetch('/aegis/claim', { method: 'POST', credentials: 'omit', headers: { 'Content-Type': 'application/json', 'X-Aegis': '1' }, body: JSON.stringify({ token: token }) })
    .then(function (r) { return r.json().then(function (d) { if (!r.ok) throw new Error(d.error || 'That didn\'t work.'); return d; }); })
    .then(function (d) {
      lead.textContent = 'Welcome.';
      document.getElementById('who').textContent = d.name;
      document.getElementById('key').textContent = d.key;
      document.getElementById('api').textContent = 'base URL:  ' + d.site + '/aegis/v1\nAPI key:   (your key)\nmodels:    phaethon-aegis, phaethon-code-aegis\n\n' +
        'curl ' + d.site + '/aegis/v1/models -H "Authorization: Bearer YOUR_KEY"';
      document.getElementById('got').classList.remove('hidden');
      document.getElementById('copy').onclick = function () {
        navigator.clipboard.writeText(d.key).then(function () { document.getElementById('copy').textContent = 'Copied'; });
      };
    })
    .catch(function (e) { lead.textContent = e.message; lead.className = 'bad'; });
})();
