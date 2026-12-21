/* Sidebar collapse (desktop) + "More" drawer (mobile) + "/" search shortcut */
(function () {
  'use strict';
  var root = document.documentElement;
  var KEY = 'pharmacy-sidebar';
  var toggle = document.getElementById('sidebar-toggle');

  function setSidebar(state) {
    root.setAttribute('data-sidebar', state);
    if (toggle) {
      toggle.setAttribute('aria-expanded', String(state === 'expanded'));
      toggle.setAttribute('aria-label', state === 'expanded' ? 'Collapse sidebar' : 'Expand sidebar');
    }
    try { localStorage.setItem(KEY, state); } catch (e) {}
  }
  if (toggle) {
    setSidebar(root.getAttribute('data-sidebar') === 'collapsed' ? 'collapsed' : 'expanded');
    toggle.addEventListener('click', function () {
      setSidebar(root.getAttribute('data-sidebar') === 'collapsed' ? 'expanded' : 'collapsed');
    });
  }

  var moreBtn = document.getElementById('more-btn');
  var drawer = document.getElementById('more-drawer');
  var backdrop = document.getElementById('drawer-backdrop');
  var closeBtn = document.getElementById('drawer-close');
  var lastFocus = null;

  function focusables() {
    return drawer.querySelectorAll('a[href],button:not([disabled])');
  }
  function openDrawer() {
    lastFocus = document.activeElement;
    document.body.classList.add('drawer-open');
    drawer.removeAttribute('inert');
    drawer.setAttribute('aria-hidden', 'false');
    moreBtn.setAttribute('aria-expanded', 'true');
    var f = focusables(); if (f.length) f[0].focus();
  }
  function closeDrawer() {
    if (!document.body.classList.contains('drawer-open')) return;
    document.body.classList.remove('drawer-open');
    drawer.setAttribute('inert', '');
    drawer.setAttribute('aria-hidden', 'true');
    moreBtn.setAttribute('aria-expanded', 'false');
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }
  if (moreBtn && drawer) {
    moreBtn.addEventListener('click', function () {
      document.body.classList.contains('drawer-open') ? closeDrawer() : openDrawer();
    });
    if (backdrop) backdrop.addEventListener('click', closeDrawer);
    if (closeBtn) closeBtn.addEventListener('click', closeDrawer);
    drawer.addEventListener('click', function (e) { if (e.target.closest('a')) closeDrawer(); });
    drawer.addEventListener('keydown', function (e) {
      if (e.key !== 'Tab') return;
      var f = focusables(); if (!f.length) return;
      var first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    });
    window.matchMedia('(min-width:1024px)').addEventListener('change', function (m) { if (m.matches) closeDrawer(); });
  }

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') closeDrawer();
    if (e.key === '/' && !/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) && !e.target.isContentEditable) {
      var s = document.getElementById('global-search');
      if (s && s.offsetParent !== null) { e.preventDefault(); s.focus(); }
    }
  });
})();