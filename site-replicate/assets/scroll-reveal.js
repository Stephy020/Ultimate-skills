/* Scroll reveal, stagger, marquee speed, parallax fallback, header state.
 *
 * Pairs with motion.css. No dependencies, ~4KB unminified. Drop it in with
 * `defer` and it wires itself from data attributes:
 *
 *   <div data-reveal></div>                          fade + rise
 *   <div data-reveal="left"></div>                   enter from the left
 *   <div data-reveal data-reveal-critical></div>     above the fold, never hidden
 *   <div class="grid" data-stagger="80">...</div>    80ms between children
 *   <div class="marquee" data-speed="60">...</div>   60 px/sec, duration computed
 *   <img data-parallax="0.2">                        fallback only
 *   <header class="site-header" data-hide-on-scroll data-blur>
 *
 * Everything here is a no-op under prefers-reduced-motion.
 */
(function () {
  'use strict';

  var reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  function ready(fn) {
    if (document.readyState !== 'loading') fn();
    else document.addEventListener('DOMContentLoaded', fn);
  }

  // ---------------------------------------------------------------- reveal

  function initReveal() {
    var els = document.querySelectorAll('[data-reveal]');
    if (!els.length) return;

    // No IntersectionObserver, no JS, or reduced motion: show everything.
    if (reduced || !('IntersectionObserver' in window)) {
      for (var i = 0; i < els.length; i++) els[i].classList.add('is-revealed', 'is-settled');
      return;
    }

    // Apply stagger delays from each container.
    var groups = document.querySelectorAll('[data-stagger]');
    for (var g = 0; g < groups.length; g++) {
      var step = parseFloat(groups[g].getAttribute('data-stagger')) || 80;
      var cap = parseFloat(groups[g].getAttribute('data-stagger-cap')) || 400;
      var kids = groups[g].querySelectorAll('[data-reveal]');
      for (var k = 0; k < kids.length; k++) {
        kids[k].style.setProperty('--reveal-delay', Math.min(k * step, cap) + 'ms');
      }
    }

    // Above-the-fold content reveals on load rather than on scroll, so a slow
    // or failed observer never leaves the hero blank.
    var critical = document.querySelectorAll('[data-reveal-critical]');
    for (var c = 0; c < critical.length; c++) {
      (function (el) {
        requestAnimationFrame(function () {
          requestAnimationFrame(function () { el.classList.add('is-revealed'); });
        });
      })(critical[c]);
    }

    var io = new IntersectionObserver(function (entries) {
      for (var e = 0; e < entries.length; e++) {
        var entry = entries[e];
        if (!entry.isIntersecting) continue;
        var el = entry.target;
        el.classList.add('is-revealed');
        io.unobserve(el);                    // reveal once; never re-animate
        settle(el);
      }
    }, {
      threshold: 0.15,                       // ~a fifth visible - match the reference
      rootMargin: '0px 0px -10% 0px'
    });

    for (var n = 0; n < els.length; n++) {
      if (els[n].hasAttribute('data-reveal-critical')) continue;
      io.observe(els[n]);
    }
  }

  // Drop `will-change` once the transition finishes; leaving it on hundreds of
  // elements costs real memory.
  function settle(el) {
    var done = function () {
      el.classList.add('is-settled');
      el.removeEventListener('transitionend', done);
    };
    el.addEventListener('transitionend', done);
    setTimeout(done, 1200);                  // fallback if no transition fires
  }

  // --------------------------------------------------------------- marquee

  // Duration is a function of content width: same duration with more logos
  // means faster movement. Setting px/sec keeps the speed constant across
  // breakpoints and content lengths.
  function initMarquee() {
    var marquees = document.querySelectorAll('.marquee[data-speed]');
    if (!marquees.length) return;

    function size() {
      for (var i = 0; i < marquees.length; i++) {
        var m = marquees[i];
        var group = m.querySelector('.marquee__group');
        if (!group) continue;
        var pxPerSec = parseFloat(m.getAttribute('data-speed')) || 50;
        var width = group.getBoundingClientRect().width;
        if (!width) continue;
        m.style.setProperty('--marquee-duration', (width / pxPerSec).toFixed(2) + 's');
      }
    }

    size();
    if ('ResizeObserver' in window) {
      var ro = new ResizeObserver(size);
      for (var i = 0; i < marquees.length; i++) ro.observe(marquees[i]);
    } else {
      window.addEventListener('resize', debounce(size, 150));
    }
  }

  // Duplicate a marquee group so the -50% loop is seamless. Call this instead
  // of hand-writing the duplicate in the markup.
  function duplicateMarqueeGroups() {
    var tracks = document.querySelectorAll('.marquee__track[data-autoclone]');
    for (var i = 0; i < tracks.length; i++) {
      var track = tracks[i];
      var group = track.querySelector('.marquee__group');
      if (!group || track.children.length > 1) continue;
      var clone = group.cloneNode(true);
      clone.setAttribute('aria-hidden', 'true');   // or screen readers read it twice
      var focusable = clone.querySelectorAll('a, button, input, [tabindex]');
      for (var f = 0; f < focusable.length; f++) focusable[f].setAttribute('tabindex', '-1');
      track.appendChild(clone);
    }
  }

  // -------------------------------------------------------------- parallax

  // Only runs where `animation-timeline: view()` is unsupported; motion.css
  // handles it natively (off the main thread) where it is.
  function initParallax() {
    if (reduced) return;
    if (window.CSS && CSS.supports && CSS.supports('animation-timeline', 'view()')) return;

    var els = document.querySelectorAll('[data-parallax]');
    if (!els.length) return;

    var ticking = false;
    function update() {
      var y = window.scrollY || window.pageYOffset;
      var vh = window.innerHeight;
      for (var i = 0; i < els.length; i++) {
        var el = els[i];
        var rect = el.getBoundingClientRect();
        if (rect.bottom < -vh || rect.top > vh * 2) continue;   // offscreen
        var rate = parseFloat(el.getAttribute('data-parallax')) || 0.15;
        var center = rect.top + rect.height / 2 - vh / 2;
        el.style.transform = 'translate3d(0, ' + (-center * rate).toFixed(1) + 'px, 0)';
      }
      ticking = false;
    }

    window.addEventListener('scroll', function () {
      if (ticking) return;
      ticking = true;
      requestAnimationFrame(update);
    }, { passive: true });

    window.addEventListener('resize', debounce(update, 100), { passive: true });
    update();
  }

  // ---------------------------------------------------------------- header

  function initHeader() {
    var header = document.querySelector('.site-header');
    if (!header) return;

    var threshold = parseFloat(header.getAttribute('data-scrolled-at')) || 40;
    var hideAfter = parseFloat(header.getAttribute('data-hide-after')) || 200;
    var canHide = header.hasAttribute('data-hide-on-scroll') && !reduced;
    var last = window.scrollY || 0;
    var ticking = false;

    function update() {
      var y = window.scrollY || window.pageYOffset;
      header.classList.toggle('is-scrolled', y > threshold);
      if (canHide) {
        // hide going down, past the hero; reveal immediately on any upward move
        header.classList.toggle('is-hidden', y > last && y > hideAfter);
      }
      last = y;
      ticking = false;
    }

    window.addEventListener('scroll', function () {
      if (ticking) return;
      ticking = true;
      requestAnimationFrame(update);
    }, { passive: true });

    update();
  }

  // -------------------------------------------------------------- counters

  function initCounters() {
    var els = document.querySelectorAll('[data-count-to]');
    if (!els.length) return;

    function run(el) {
      var target = parseFloat(el.getAttribute('data-count-to'));
      if (!isFinite(target)) return;
      var ms = parseFloat(el.getAttribute('data-count-duration')) || 1400;
      var decimals = parseInt(el.getAttribute('data-count-decimals'), 10) || 0;

      if (reduced) { el.textContent = format(target, decimals); return; }

      var t0 = performance.now();
      function tick(t) {
        var p = Math.min((t - t0) / ms, 1);
        var eased = 1 - Math.pow(1 - p, 3);      // ease-out cubic
        el.textContent = format(target * eased, decimals);
        if (p < 1) requestAnimationFrame(tick);
      }
      requestAnimationFrame(tick);
    }

    function format(n, d) {
      return d ? n.toFixed(d) : Math.round(n).toLocaleString();
    }

    if (!('IntersectionObserver' in window)) {
      for (var i = 0; i < els.length; i++) run(els[i]);
      return;
    }
    var io = new IntersectionObserver(function (entries) {
      for (var e = 0; e < entries.length; e++) {
        if (!entries[e].isIntersecting) continue;
        run(entries[e].target);
        io.unobserve(entries[e].target);
      }
    }, { threshold: 0.4 });
    for (var n = 0; n < els.length; n++) io.observe(els[n]);
  }

  // ------------------------------------------------------- video / reduced

  // Background video must not autoplay under reduced motion or save-data; the
  // poster is what shows instead.
  function initVideo() {
    var videos = document.querySelectorAll('video[autoplay]');
    if (!videos.length) return;
    var saveData = navigator.connection && navigator.connection.saveData;

    for (var i = 0; i < videos.length; i++) {
      (function (v) {
        if (reduced || saveData) {
          v.removeAttribute('autoplay');
          v.pause();
        } else {
          var p = v.play();
          if (p && p.catch) p.catch(function () { /* blocked; poster stays */ });
        }
      })(videos[i]);
    }

    if (window.matchMedia) {
      var mq = window.matchMedia('(prefers-reduced-motion: reduce)');
      var onChange = function (e) {
        for (var i = 0; i < videos.length; i++) {
          if (e.matches) videos[i].pause();
          else { var p = videos[i].play(); if (p && p.catch) p.catch(function () {}); }
        }
      };
      if (mq.addEventListener) mq.addEventListener('change', onChange);
      else if (mq.addListener) mq.addListener(onChange);
    }
  }

  // ----------------------------------------------------------------- utils

  function debounce(fn, wait) {
    var t;
    return function () {
      clearTimeout(t);
      t = setTimeout(fn, wait);
    };
  }

  ready(function () {
    document.documentElement.classList.remove('no-js');
    duplicateMarqueeGroups();
    initReveal();
    initMarquee();
    initParallax();
    initHeader();
    initCounters();
    initVideo();
  });
})();
