/* POS cart, checkout, invoice preview. Config comes from #sales-root data-* attributes. */
(function () {
  'use strict';
  var root = document.getElementById('sales-root'); if (!root) return;
  var $ = function (id) { return document.getElementById(id); };
  var CUR = root.getAttribute('data-currency') || 'EGP';
  var RATE = parseFloat(root.getAttribute('data-tax-rate')) || 0;
  var nf = new Intl.NumberFormat('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  var money = function (n) { return nf.format(n || 0); };
  var r2 = function (n) { return Math.round((n + Number.EPSILON) * 100) / 100; };
  function h(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function setText(id, v) { var e = $(id); if (e) e.textContent = v; }
  var tt;
  function toast(msg) { var t = $('sale-toast'); if (!t) return; t.textContent = msg; t.classList.add('is-on'); clearTimeout(tt); tt = setTimeout(function () { t.classList.remove('is-on'); }, 2600); }

  /* ---------- Invoice dialog ---------- */
  var dlg = $('invoice-dialog');
  function showInvoice(s, doPrint) {
    if (!dlg) return;
    setText('inv-no', s.invoice || '—'); setText('inv-date', s.date || '—');
    setText('inv-customer', s.customer || 'Walk-in customer'); setText('inv-payment', s.payment || '—');
    var tb = $('inv-lines'); tb.innerHTML = '';
    var lines = Array.isArray(s.lines) ? s.lines : [];
    if (!lines.length) {
      var tr0 = h('tr'), td0 = h('td', 'inv-none', 'Item details aren’t available for this sale.'); td0.colSpan = 4; tr0.appendChild(td0); tb.appendChild(tr0);
    }
    lines.forEach(function (l) {
      var q = +l.qty || 0, p = +l.price || 0, tr = h('tr');
      tr.appendChild(h('td', null, l.name)); tr.appendChild(h('td', 'num', q));
      tr.appendChild(h('td', 'num', money(p))); tr.appendChild(h('td', 'num', money(q * p))); tb.appendChild(tr);
    });
    var total = +s.total || 0, sub = s.subtotal != null ? +s.subtotal : total, disc = +s.discount || 0, tax = +s.tax || 0;
    setText('inv-subtotal', CUR + ' ' + money(sub)); setText('inv-discount', '− ' + CUR + ' ' + money(disc));
    setText('inv-tax', CUR + ' ' + money(tax)); setText('inv-total', CUR + ' ' + money(total));
    $('inv-row-discount').hidden = !disc; $('inv-row-tax').hidden = !tax;
    if (dlg.showModal) { if (!dlg.open) dlg.showModal(); } else dlg.setAttribute('open', '');
    if (doPrint) setTimeout(function () { window.print(); }, 150);
  }
  function closeInvoice() { if (dlg.close) dlg.close(); else dlg.removeAttribute('open'); }
  if (dlg) {
    $('invoice-close').addEventListener('click', closeInvoice);
    $('invoice-print').addEventListener('click', function () { window.print(); });
    dlg.addEventListener('click', function (e) { if (e.target === dlg) closeInvoice(); });
  }
  function parse(s) { try { return JSON.parse(s); } catch (e) { return null; } }

  var body = $('sales-body');
  body.addEventListener('click', function (e) {
    var b = e.target.closest('[data-action]'); if (!b) return;
    var tr = b.closest('tr'), s = tr._sale || parse(tr.getAttribute('data-sale'));
    if (s) showInvoice(s, b.getAttribute('data-action') === 'print');
  });
  var last = $('last-sale'); if (last) { var ls = parse(last.textContent); if (ls) showInvoice(ls); }

  /* ---------- POS ---------- */
  var pos = $('pos'); if (!pos) return;
  var form = $('checkout-form'), grid = $('product-grid');
  var products = {}, cart = [];
  [].forEach.call(pos.querySelectorAll('.prod'), function (c) {
    products[c.dataset.id] = { id: c.dataset.id, name: c.dataset.name, price: +c.dataset.price || 0, qty: +c.dataset.qty || 0,
      reorder: +c.dataset.reorder || 0, barcode: (c.dataset.barcode || '').toLowerCase(), el: c };
  });
  function refreshCard(p) {
    var st = p.qty <= 0 ? 'out' : p.qty <= p.reorder ? 'low' : 'in';
    p.el.setAttribute('data-stock', st);
    var b = p.el.querySelector('.js-stock');
    b.className = 'badge js-stock badge--' + { out: 'danger', low: 'warning', 'in': 'success' }[st];
    b.textContent = st === 'out' ? 'Out of stock' : st === 'low' ? 'Low · ' + p.qty : p.qty + ' in stock';
    p.el.querySelector('.js-add').disabled = st === 'out';
  }
  function line(id) { for (var i = 0; i < cart.length; i++) if (cart[i].id === id) return cart[i]; return null; }
  function add(id) {
    var p = products[id]; if (!p) return;
    var l = line(id), cur = l ? l.qty : 0;
    if (cur >= p.qty) { toast(p.qty <= 0 ? p.name + ' is out of stock' : 'Only ' + p.qty + ' of ' + p.name + ' in stock'); return; }
    if (l) l.qty++; else cart.push({ id: id, qty: 1 });
    p.el.classList.remove('is-added'); void p.el.offsetWidth; p.el.classList.add('is-added');
    render();
  }

  var discIn = $('discount-value'), taxSw = $('tax-toggle');
  function discType() { return form.querySelector('input[name=discount_type]:checked').value; }
  function totals() {
    var sub = 0; cart.forEach(function (l) { sub += products[l.id].price * l.qty; });
    var dv = Math.max(parseFloat(discIn.value) || 0, 0);
    var disc = discType() === 'percent' ? sub * Math.min(dv, 100) / 100 : Math.min(dv, sub);
    var tax = taxSw.checked ? (sub - disc) * RATE / 100 : 0;
    sub = r2(sub); disc = r2(disc); tax = r2(tax);
    return { sub: sub, disc: disc, tax: tax, total: r2(sub - disc + tax) };
  }
  function hid(name, val) { var i = h('input'); i.type = 'hidden'; i.name = name; i.value = val; $('cart-inputs').appendChild(i); }
  function stepBtn(label, act, id, aria) {
    var b = h('button', null, label); b.type = 'button'; b.setAttribute('data-act', act); b.setAttribute('data-id', id);
    b.setAttribute('aria-label', aria); b.setAttribute('data-testid', 'cart-' + act + '-' + id); return b;
  }
  function render() {
    var ul = $('cart-lines'), n = 0; ul.innerHTML = ''; $('cart-inputs').innerHTML = '';
    cart.forEach(function (l) {
      var p = products[l.id]; n += l.qty;
      var li = h('li', 'line'); li.setAttribute('data-testid', 'cart-line-' + l.id);
      li.appendChild(h('div', 'line__name', p.name));
      var rm = h('button', 'line__rm'); rm.type = 'button'; rm.setAttribute('data-act', 'rm'); rm.setAttribute('data-id', l.id);
      rm.setAttribute('aria-label', 'Remove ' + p.name); rm.setAttribute('data-testid', 'cart-remove-' + l.id);
      rm.innerHTML = '<svg class="i i--sm" aria-hidden="true"><use href="#i-x"/></svg>'; li.appendChild(rm);
      li.appendChild(h('div', 'line__unit', CUR + ' ' + money(p.price) + ' each'));
      var st = h('div', 'stepper'), val = h('span', 'stepper__val', l.qty); val.setAttribute('data-testid', 'cart-qty-' + l.id);
      var plus = stepBtn('+', 'inc', l.id, 'Increase quantity of ' + p.name); plus.disabled = l.qty >= p.qty;
      st.appendChild(stepBtn('−', 'dec', l.id, 'Decrease quantity of ' + p.name)); st.appendChild(val); st.appendChild(plus);
      li.appendChild(st); li.appendChild(h('div', 'line__total', money(p.price * l.qty))); ul.appendChild(li);
      hid('medicine_id', l.id); hid('quantity', l.qty);
    });
    var t = totals();
    hid('subtotal', t.sub); hid('discount_amount', t.disc); hid('tax_amount', t.tax); hid('total', t.total);
    $('cart-empty').hidden = cart.length > 0;
    setText('cart-count', n); setText('sum-subtotal', CUR + ' ' + money(t.sub));
    setText('sum-discount', (t.disc ? '− ' : '') + CUR + ' ' + money(t.disc));
    setText('sum-tax', CUR + ' ' + money(t.tax)); setText('sum-total', CUR + ' ' + money(t.total));
    $('complete-btn').disabled = !cart.length;
    var j = $('cart-jump'); if (j) { j.hidden = !cart.length; setText('cart-jump-label', n + (n === 1 ? ' item' : ' items')); setText('cart-jump-total', CUR + ' ' + money(t.total)); }
  }
  $('cart-lines').addEventListener('click', function (e) {
    var b = e.target.closest('[data-act]'); if (!b || b.disabled) return;
    var id = b.getAttribute('data-id'), l = line(id), act = b.getAttribute('data-act');
    if (!l) return;
    if (act === 'inc') l.qty++;
    else if (act === 'dec') l.qty--;
    if (act === 'rm' || l.qty <= 0) cart.splice(cart.indexOf(l), 1);
    render();
  });
  grid.addEventListener('click', function (e) { var b = e.target.closest('.js-add'); if (b && !b.disabled) add(b.closest('.prod').dataset.id); });
  discIn.addEventListener('input', render); taxSw.addEventListener('change', render);
  form.querySelectorAll('input[name=discount_type]').forEach(function (r) { r.addEventListener('change', render); });
  $('cart-clear').addEventListener('click', function () { cart = []; render(); });
  form.addEventListener('keydown', function (e) { if (e.key === 'Enter' && e.target.tagName === 'INPUT') e.preventDefault(); });

  /* search / category / barcode */
  var q = $('product-search'), cat = '';
  function filter() {
    var term = q.value.trim().toLowerCase(), shown = 0;
    Object.keys(products).forEach(function (id) {
      var el = products[id].el;
      var ok = (!term || el.getAttribute('data-search').indexOf(term) > -1) && (!cat || el.getAttribute('data-category') === cat);
      el.hidden = !ok; if (ok) shown++;
    });
    $('product-nomatch').hidden = shown > 0;
    return shown;
  }
  q.addEventListener('input', filter);
  q.addEventListener('keydown', function (e) {
    if (e.key !== 'Enter') return; e.preventDefault();
    var term = q.value.trim().toLowerCase(); if (!term) return;
    var hit = null, vis = [];
    Object.keys(products).forEach(function (id) { var p = products[id]; if (p.barcode && p.barcode === term) hit = p; if (!p.el.hidden) vis.push(p); });
    if (!hit && vis.length === 1) hit = vis[0];
    if (hit) { add(hit.id); q.value = ''; filter(); } else toast('No product found for “' + q.value.trim() + '”');
  });
  $('category-pills').addEventListener('click', function (e) {
    var b = e.target.closest('.pill'); if (!b) return;
    [].forEach.call(this.children, function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
    cat = b.getAttribute('data-cat') || ''; filter();
  });
  $('nomatch-reset').addEventListener('click', function () { q.value = ''; $('category-pills').firstElementChild.click(); q.focus(); });

  /* checkout */
  var stats = { rev: parseFloat($('kpi-revenue-value').getAttribute('data-raw')) || 0, tx: parseInt($('kpi-transactions-value').getAttribute('data-raw'), 10) || 0 };
  function cell(tr, label, text, cls) { var td = h('td', cls || null, text); td.setAttribute('data-label', label); tr.appendChild(td); return td; }
  function addRow(s) {
    var empty = body.querySelector('.table__empty'); if (empty) empty.remove();
    var tr = h('tr'); tr._sale = s; tr.setAttribute('data-testid', 'sale-row-' + s.invoice);
    cell(tr, 'Invoice #', s.invoice, 'strong'); cell(tr, 'Customer', s.customer || 'Walk-in');
    cell(tr, 'Items', s.lines.reduce(function (a, l) { return a + l.qty; }, 0), 'num'); cell(tr, 'Payment', s.payment);
    cell(tr, 'Total (' + CUR + ')', money(s.total), 'num strong');
    var st = cell(tr, 'Status'); st.appendChild(h('span', 'badge badge--success', 'Completed'));
    var ac = h('td', 'cell-actions'), w = h('div', 'acts');
    ['view', 'print'].forEach(function (a) {
      var b = h('button', 'act-btn', a === 'view' ? 'View' : 'Print'); b.type = 'button'; b.setAttribute('data-action', a);
      b.setAttribute('data-testid', a + '-' + s.invoice); w.appendChild(b);
    });
    ac.appendChild(w); tr.appendChild(ac); body.insertBefore(tr, body.firstChild);
  }
  function completeLocal() {
    var t = totals(), pay = form.querySelector('input[name=payment_method]:checked');
    var sale = {
      invoice: 'INV-' + String(Date.now()).slice(-6), date: new Date().toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' }),
      customer: form.elements.customer_name.value.trim(), phone: form.elements.customer_phone.value.trim(),
      payment: pay.getAttribute('data-label'), subtotal: t.sub, discount: t.disc, tax: t.tax, total: t.total, status: 'Completed',
      lines: cart.map(function (l) { var p = products[l.id]; p.qty -= l.qty; refreshCard(p); return { name: p.name, qty: l.qty, price: p.price }; })
    };
    stats.rev += t.total; stats.tx++;
    var rv = $('kpi-revenue-value'); rv.lastChild.textContent = money(stats.rev); rv.setAttribute('data-raw', stats.rev);
    setText('kpi-transactions-value', stats.tx); $('kpi-transactions-value').setAttribute('data-raw', stats.tx);
    $('kpi-avg-value').lastChild.textContent = money(stats.rev / stats.tx);
    addRow(sale); cart = []; form.reset(); render(); toast('Sale ' + sale.invoice + ' completed'); showInvoice(sale);
  }
  form.addEventListener('submit', function (e) {
    if (!cart.length) { e.preventDefault(); return; }
    if (root.getAttribute('data-local') === 'true') { e.preventDefault(); completeLocal(); }
  });

  Object.keys(products).forEach(function (id) { refreshCard(products[id]); });
  render(); filter();
  if (window.matchMedia('(min-width:1101px)').matches) q.focus();
})();