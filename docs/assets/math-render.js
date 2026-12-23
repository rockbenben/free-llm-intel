/* Lazy, local-only TeX rendering. KaTeX MathML output needs no CSS/fonts/CDN. */
(function () {
  'use strict';
  var loading;
  function getKaTeX() {
    if (window.katex) return Promise.resolve(window.katex);
    if (!loading) loading = new Promise(function (resolve, reject) {
      var script = document.createElement('script');
      script.src = 'assets/katex-0.19.1.min.js';
      script.onload = function () { window.katex ? resolve(window.katex) : reject(new Error('KaTeX unavailable')); };
      script.onerror = reject;
      document.head.appendChild(script);
    });
    return loading;
  }
  window.FLI_MATH_RENDER = function (root) {
    var nodes = Array.from(root.querySelectorAll('.math-source:not([data-rendered])'));
    if (!nodes.length) return;
    getKaTeX().then(function (katex) {
      nodes.forEach(function (el) {
        if (!el.isConnected || el.dataset.rendered) return;
        var display = el.dataset.math === 'display', raw = el.textContent, width = display ? 2 : 1;
        var tex = raw.slice(width, -width).trim();
        if (!tex || tex.length > 4096) return;
        try {
          // Render into a detached element first; preserve readable TeX on parse error.
          var target = document.createElement('span');
          katex.render(tex, target, { output: 'mathml', displayMode: display, trust: false, strict: 'ignore', throwOnError: true, maxExpand: 1000, maxSize: 50 });
          el.replaceChildren.apply(el, Array.from(target.childNodes)); el.dataset.rendered = '1';
        } catch (_) { el.dataset.rendered = 'fallback'; }
      });
    }).catch(function () { /* readable source remains in place */ });
  };
})();
