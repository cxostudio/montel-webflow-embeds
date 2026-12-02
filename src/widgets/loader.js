/* =========================================================
   Montel · widget loader  (v1.0)
   One script for the whole site. Any element with
   data-mtl-widget="<name>" gets that widget: the loader fetches
   dist/widgets/<name>.min.css, then dist/widgets/<name>.min.js,
   from the same repo commit as this file, and mounts it into the
   element. Pages carry no animation code of their own.

   In Webflow the attribute is bound to a component prop
   (e.g. Page hero > "Hero visual"), so editors switch an
   animation on from the component's settings.
   Empty value or "none" = static version (the component's image).
   ========================================================= */
(function () {
  'use strict';
  if (window.MTLW && window.MTLW.v) return;

  var src = document.currentScript && document.currentScript.src || '';
  var root = src ? src.replace(/dist\/[^\/]*$/, '') : '';
  var defs = {}, requested = {};
  var NAME = /^[a-z0-9-]+$/;

  /* until a widget is mounted, hide the static images it replaces (they show again after 3s if it never loads) */
  var st = document.createElement('style');
  st.textContent = '[data-mtl-widget]:not([data-mtl-widget=""]):not([data-mtl-widget="none"]):not(.mtl-w-done) img{visibility:hidden;animation:mtlwReveal 0s 3s forwards}@keyframes mtlwReveal{to{visibility:visible}}';
  (document.head || document.documentElement).appendChild(st);

  function namesOf(el) {
    return (el.getAttribute('data-mtl-widget') || '').trim().toLowerCase().split(/\s+/).filter(function (n) { return n && n !== 'none' && NAME.test(n); });
  }
  function all() { return [].slice.call(document.querySelectorAll('[data-mtl-widget]')); }
  function hostsFor(name) {
    return all().filter(function (h) { return namesOf(h).indexOf(name) > -1 && !(h._mtlW && h._mtlW[name]); });
  }
  function done(h, name, failed) {
    (h._mtlW = h._mtlW || {})[name] = 1;
    h.classList.add('mtl-w-done');
    if (failed) h.classList.add('mtl-w-failed');
  }

  function start(name) {
    var d = defs[name]; if (!d) return;
    var hosts = hostsFor(name); if (!hosts.length) return;
    var base = root + 'assets/' + (d.assets || name) + '/';
    hosts.forEach(function (h) {
      try {
        if (d.mount) d.mount(h, base);
        if (d.perHost && d.run) { W.current = h; d.run(h, base); }
        done(h, name);
      } catch (e) {
        if (window.console) console.warn('[mtl-widget] ' + name, e);
        done(h, name, true);
      } finally { W.current = null; }
    });
    if (!d.perHost && d.run && !d.ran) {
      d.ran = true;
      try { d.run(); } catch (e) { if (window.console) console.warn('[mtl-widget] ' + name, e); }
    }
  }

  function load(name) {
    if (requested[name]) return; requested[name] = true;
    function js() {
      var s = document.createElement('script');
      s.src = root + 'dist/widgets/' + name + '.min.js';
      s.async = true;
      s.onerror = function () { hostsFor(name).forEach(function (h) { done(h, name, true); }); };
      document.head.appendChild(s);
    }
    /* CSS first so the widget measures its final layout */
    var l = document.createElement('link');
    l.rel = 'stylesheet';
    l.href = root + 'dist/widgets/' + name + '.min.css';
    l.onload = js; l.onerror = js;
    document.head.appendChild(l);
  }

  function scan() {
    var seen = {};
    all().forEach(function (h) { namesOf(h).forEach(function (n) { seen[n] = true; }); });
    Object.keys(seen).forEach(function (n) { if (defs[n]) start(n); else load(n); });
  }

  var W = window.MTLW = {
    v: 1,
    root: root,
    current: null,
    /* called by each widget file: MTLW.define(name, { assets, mount(host, base), run(host, base), perHost }) */
    define: function (name, def) { defs[name] = def; start(name); },
    scan: scan
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', scan); else scan();
})();
