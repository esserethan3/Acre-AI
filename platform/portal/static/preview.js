/* The Acre AI public preview, as components a page can place anywhere.
 *
 *   <div data-acre-preview="check"></div>      check a tract: is it held, and what is held for it
 *   <div data-acre-preview="find"></div>       find land for a project: how many tracts meet it, never which
 *   <div data-acre-preview="coverage"></div>   the coverage explorer: 254 counties, seven kinds each
 *   <div data-acre-preview="demo"></div>       the Martin County demonstration, step by step
 *   <div data-acre-preview="request"></div>    request a demonstration (kept for the team; nothing is sent)
 *   <script src="https://<acre>/static/preview.js" data-api="https://<acre>" defer></script>
 *
 * data-api is the portal's address ("" on the portal's own /preview page); a website's origin must be listed in
 * the portal's ACRE_PREVIEW_ORIGINS for its browser to read the answers. No cookie is sent. A random session token
 * kept in the tab's sessionStorage ties a visitor's searches to a later request, and nothing else is recorded.
 */
(function () {
  'use strict';
  var script = document.currentScript;
  var BASE = ((script && script.getAttribute('data-api')) || '').replace(/\/+$/, '') + '/api/v1/integration/preview';
  var ROLES = ['developer', 'investor', 'broker', 'operator', 'utility', 'public agency', 'consultant', 'other'];
  var WORD = {available: 'held', incomplete: 'part held', restricted: 'team only', unavailable: 'not here',
    not_configured: 'not connected'};
  var ORDER = Object.keys(WORD);
  var session = null;
  try { session = window.sessionStorage.getItem('acre-preview-session'); } catch (e) { session = null; }
  if (!session) {
    var a = new Uint8Array(12);
    (window.crypto || {getRandomValues: function (x) { for (var i = 0; i < x.length; i++) x[i] = Math.random() * 256; return x; }}).getRandomValues(a);
    session = Array.prototype.map.call(a, function (b) { return ('0' + b.toString(16)).slice(-2); }).join('');
    try { window.sessionStorage.setItem('acre-preview-session', session); } catch (e) { /* a private tab keeps none */ }
  }

  function esc(v) {
    return String(v === null || v === undefined ? '' : v).replace(/[&<>"']/g, function (c) {
      return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c];
    });
  }
  function sentence(t) { t = String(t || ''); return t.charAt(0).toUpperCase() + t.slice(1); }
  function chip(s) { return '<span class="acp-chip acp-' + esc(s) + '">' + esc(WORD[s] || s) + '</span>'; }
  function plural(n, one, many) { return n + ' ' + (n === 1 ? one : (many || one + 's')); }

  function call(path, opts) {
    return fetch(BASE + path, Object.assign({credentials: 'omit', headers: {Accept: 'application/json'}}, opts || {}))
      .then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (d) {
          if (!r.ok) throw new Error(d.detail || ('the preview answered ' + r.status));
          return d;
        });
      });
  }
  function get(path, params) {
    var q = Object.keys(params || {}).filter(function (k) { return params[k] !== '' && params[k] !== null && params[k] !== undefined; })
      .map(function (k) { return encodeURIComponent(k) + '=' + encodeURIComponent(params[k]); }).join('&');
    return call(path + (q ? '?' + q : ''));
  }
  function form(el, html, onSubmit) {
    el.innerHTML = html + '<div class="acp-out" aria-live="polite"></div>';
    var f = el.querySelector('form'), out = el.querySelector('.acp-out');
    f.addEventListener('submit', function (e) {
      e.preventDefault();
      var d = {};
      new FormData(f).forEach(function (v, k) { d[k] = String(v).trim(); });
      out.innerHTML = '<p class="acp-mute">Reading…</p>';
      onSubmit(d, out).catch(function (err) { out.innerHTML = '<p class="acp-bad">' + esc(err.message) + '</p>'; });
    });
    return out;
  }

  var MOUNT = {
    check: function (el) {
      form(el, '<form class="acp-form"><label>County <input name="county" value="Martin" required size="12"></label>'
        + '<label>Abstract <input name="abstract" size="6" placeholder="346"></label><label>Block <input name="block" size="4" placeholder="B"></label>'
        + '<label>Section <input name="section" size="4" placeholder="70"></label><span class="acp-mute">or</span>'
        + '<label>Appraisal account <input name="account" size="22"></label><button type="submit">Check the tract</button></form>',
      function (d, out) {
        return get('/check', Object.assign(d, {session: session})).then(function (r) {
          var kinds = Object.keys(r.kinds).map(function (k) { return '<li>' + esc(sentence(k)) + ' ' + chip(r.kinds[k]) + '</li>'; }).join('');
          out.innerHTML = (r.found ? '<p><b>Held:</b> ' + esc(r.tract.title) + '</p><ul>' + r.holds.map(function (h) { return '<li>' + esc(sentence(h)) + '</li>'; }).join('') + '</ul>'
            : '<p>' + esc(sentence(r.note)) + '.</p>')
            + '<p class="acp-mute">What is held for ' + esc(r.county) + ' County:</p><ul class="acp-kinds">' + kinds + '</ul>'
            + '<p>' + esc(sentence(r.next)) + '.</p><p class="acp-small acp-mute">' + esc(sentence(r.not)) + '.</p>';
        });
      });
    },
    find: function (el) {
      form(el, '<form class="acp-form"><label class="acp-grow">Describe the project <input name="q" required placeholder="600 to 700 acres in Martin County for a 1 MGD project"></label>'
        + '<button type="submit">Find land</button></form>',
      function (d, out) {
        return get('/find', {q: d.q, session: session}).then(function (r) {
          var c = r.counts || {};
          out.innerHTML = (r.understood.length ? '<p class="acp-mute">Read as: ' + r.understood.map(esc).join('; ') + '.</p>' : '')
            + '<p><b>' + esc(plural(c.met || 0, 'tract')) + '</b> meet it (every acreage measure held for them does), and '
            + esc(c.unresolved || 0) + ' more are unresolved, of ' + esc(plural(c.considered || 0, 'outline')) + ' considered.</p>'
            + '<p class="acp-mute">' + esc(sentence(r.note)) + '.</p><p>' + esc(sentence(r.next)) + '.</p>';
        });
      });
    },
    coverage: function (el) {
      el.innerHTML = '<p class="acp-mute">Reading…</p>';
      get('/coverage').then(function (r) {
        var tot = r.categories.map(function (k) {
          var parts = Object.keys(r.totals[k]).sort(function (a, b) { return ORDER.indexOf(a) - ORDER.indexOf(b); })
            .map(function (s) { return plural(r.totals[k][s], 'county', 'counties') + ' ' + (WORD[s] || s); });
          return '<li><b>' + esc(sentence(k)) + '</b>: ' + esc(parts.join(', ')) + '</li>';
        }).join('');
        el.innerHTML = '<p class="acp-mute">' + esc(sentence(r.note)) + '.</p><ul>' + tot + '</ul>'
          + '<label>Find a county <input class="acp-q" size="14" placeholder="Martin"></label>'
          + '<div class="acp-tbl"><table><tr><th>County</th>' + r.categories.map(function (k) { return '<th>' + esc(sentence(k)) + '</th>'; }).join('') + '</tr>'
          + r.counties.map(function (c) {
            return '<tr data-c="' + esc(c.county.toLowerCase()) + '"><td>' + esc(c.county) + '</td>'
              + r.categories.map(function (k) { return '<td>' + chip(c.status[k]) + '</td>'; }).join('') + '</tr>';
          }).join('') + '</table></div>';
        el.querySelector('.acp-q').addEventListener('input', function (e) {
          var q = e.target.value.trim().toLowerCase();
          el.querySelectorAll('tr[data-c]').forEach(function (row) { row.hidden = !!q && row.getAttribute('data-c').indexOf(q) < 0; });
        });
      }).catch(function (err) { el.innerHTML = '<p class="acp-bad">' + esc(err.message) + '</p>'; });
    },
    demo: function (el) {
      el.innerHTML = '<p class="acp-mute">Reading the pilot tract’s records…</p>';
      get('/demo').then(function (r) {
        el.innerHTML = '<p><b>' + esc(r.title) + '</b>, Martin County</p><ol class="acp-steps">'
          + r.steps.map(function (s) { return '<li><b>' + esc(s.step) + '</b> <span class="acp-chip">' + esc(s.basis) + '</span><br>' + esc(s.text) + '</li>'; }).join('')
          + '</ol><p class="acp-small acp-mute">' + esc(sentence(r.note)) + '.</p>';
      }).catch(function (err) { el.innerHTML = '<p class="acp-bad">' + esc(err.message) + '</p>'; });
    },
    request: function (el) {
      form(el, '<form class="acp-form acp-col"><label>E-mail to reply to <input name="email" type="email" required size="28"></label>'
        + '<label>Organisation <input name="organisation" size="28"></label>'
        + '<label>Your work <select name="role"><option value="">choose</option>' + ROLES.map(function (r) { return '<option>' + esc(r) + '</option>'; }).join('') + '</select></label>'
        + '<label>Counties of interest <input name="counties" size="28" placeholder="Martin, Midland"></label>'
        + '<label>The project <textarea name="use" rows="3" cols="40"></textarea></label>'
        + '<button type="submit">Request a demonstration</button></form>',
      function (d, out) {
        d.counties = d.counties ? d.counties.split(',').map(function (c) { return c.trim(); }).filter(Boolean) : [];
        d.session = session;
        return call('/demo-request', {method: 'POST', headers: {'Content-Type': 'application/json', Accept: 'application/json'}, body: JSON.stringify(d)})
          .then(function (r) { out.innerHTML = '<p><b>Received.</b> ' + esc(sentence(r.note)) + '.</p>'; el.querySelector('form').reset(); });
      });
    },
  };

  function mountAll() {
    document.querySelectorAll('[data-acre-preview]').forEach(function (el) {
      var f = MOUNT[el.getAttribute('data-acre-preview')];
      if (f && !el.getAttribute('data-acp-mounted')) { el.setAttribute('data-acp-mounted', '1'); f(el); }
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mountAll); else mountAll();
})();
