/* Sales subpages: #reports/<name> shows one report, anything else shows checkout */
(function () {
  'use strict';
  var sale = document.getElementById('view-sale'), view = document.getElementById('view-reports');
  if (!sale || !view) return;
  var REPORTS = {
    'overview': 'Overview', 'summary': 'Summary', 'daily': 'Daily', 'hourly': 'Hourly (UTC)',
    'top-products': 'Top products', 'categories': 'Categories', 'payment-methods': 'Payment methods',
    'cashiers': 'Cashiers', 'customers': 'Customers', 'discounts': 'Discounts', 'tax': 'Tax', 'returns': 'Returns'
  };
  var MONEY = /revenue|average|spent|tax_collected|discounts|subtotal|total_discount/;
  var cur = document.getElementById('sales-root').dataset.currency;
  var form = document.getElementById('report-filter'), out = document.getElementById('report-out');
  var menu = document.getElementById('report-menu'), request = 0, active = 'overview';

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  }
  function label(k) {
    var s = k.replace(/_/g, ' ');
    return s.charAt(0).toUpperCase() + s.slice(1) + (MONEY.test(k) ? ' (' + cur + ')' : '');
  }
  function format(k, v) {
    if (v === null || v === '') return '—';
    if (typeof v !== 'number') return v;
    return MONEY.test(k) ? v.toLocaleString('en', {minimumFractionDigits: 2, maximumFractionDigits: 2}) : v.toLocaleString('en');
  }
  function stats(obj) {
    var box = el('dl', 'rep-stats');
    Object.keys(obj).forEach(function (k) {
      var d = el('div');
      d.append(el('dt', '', label(k)), el('dd', '', format(k, obj[k] === null ? 0 : obj[k])));
      box.append(d);
    });
    return box;
  }
  function table(rows) {
    if (!rows.length) return el('p', 'rep-note', 'No sales data for these dates.');
    var keys = Object.keys(rows[0]).filter(function (k) { return !/_id$/.test(k); });
    var wrap = el('div', 'table-wrap'), t = el('table', 'table'), head = el('tr'), body = el('tbody');
    var num = function (k) { return typeof rows[0][k] === 'number' ? 'num' : ''; };
    keys.forEach(function (k) { head.append(el('th', num(k), label(k))); });
    rows.forEach(function (r) {
      var tr = el('tr');
      keys.forEach(function (k) { tr.append(el('td', num(k), format(k, r[k]))); });
      body.append(tr);
    });
    var th = el('thead'); th.append(head); t.append(th, body); wrap.append(t);
    return wrap;
  }
  function render(data) {
    out.replaceChildren();
    if (data.overview) return out.append(stats(data.overview));
    if (data.summary) return out.append(stats(data.summary), table(data.reasons));
    var list = Object.values(data).find(Array.isArray);
    out.append(list ? table(list) : stats(data));
  }
  function load() {
    var id = ++request, qs = new URLSearchParams(new FormData(form)).toString();
    document.getElementById('csv-sales').href = '/sales/export.csv?' + qs;
    document.getElementById('csv-items').href = '/sales/export/items.csv?' + qs;
    out.replaceChildren(el('p', 'rep-note', 'Loading…'));
    fetch('/sales/reports/' + active + '?' + qs, {headers: {Accept: 'application/json'}})
      .then(function (res) {
        return res.json().then(function (data) {
          if (!res.ok) throw new Error(data.error);
          if (id === request) render(data);
        });
      })
      .catch(function (e) {
        if (id === request) out.replaceChildren(el('p', 'rep-note', e.message || 'Could not load the report. Reload the page and try again.'));
      });
  }
  Object.keys(REPORTS).forEach(function (k) {
    var a = el('a', 'pill', REPORTS[k]); a.href = '#reports/' + k; a.dataset.report = k; menu.append(a);
  });
  function route() {
    var parts = location.hash.slice(1).split('/'), reports = parts[0] === 'reports';
    sale.hidden = reports; view.hidden = !reports;
    document.querySelectorAll('[data-view]').forEach(function (a) {
      a.setAttribute('aria-current', String((a.dataset.view === 'reports') === reports));
    });
    if (!reports) return;
    active = REPORTS.hasOwnProperty(parts[1]) ? parts[1] : 'overview';
    menu.querySelectorAll('a').forEach(function (a) { a.setAttribute('aria-current', String(a.dataset.report === active)); });
    document.getElementById('report-title').textContent = REPORTS[active];
    load();
  }
  form.addEventListener('submit', function (e) { e.preventDefault(); load(); });
  window.addEventListener('hashchange', route);
  route();
})();
