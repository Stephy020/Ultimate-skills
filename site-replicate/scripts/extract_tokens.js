/*
 * extract_tokens.js - measure a rendered page's design system.
 *
 * Run in the page context and capture the JSON:
 *   browse goto <url>
 *   browse eval <this-file> > ref-tokens.json
 *
 * Or paste the whole file into DevTools console; it returns the JSON string.
 *
 * Reports what is actually painted, not what is declared: font families with
 * usage counts, the type scale, a color census weighted by painted area,
 * border/radius/shadow ladders, transition and animation timings, @font-face
 * sources, custom properties, media-query breakpoints, container widths, and
 * an inventory of every image and video with real dimensions and framing.
 *
 * No dependencies. Safe to run twice (scroll the page first to mount lazy
 * sections, then run again for the full picture).
 */
(() => {
  'use strict';

  var MAX_ELEMENTS = 8000;

  // ---------- tallies ----------------------------------------------------

  function Tally() { this.m = new Map(); }
  Tally.prototype.add = function (v, weight) {
    if (v === undefined || v === null) return;
    v = String(v).trim();
    if (!v || v === 'none' || v === 'normal' || v === 'auto' || v === '0s' ||
        v === 'rgba(0, 0, 0, 0)' || v === 'transparent') return;
    this.m.set(v, (this.m.get(v) || 0) + (weight || 1));
  };
  Tally.prototype.list = function (limit) {
    var out = [];
    this.m.forEach(function (count, value) { out.push({ value: value, count: count }); });
    out.sort(function (a, b) { return b.count - a.count || String(a.value).localeCompare(String(b.value)); });
    return limit ? out.slice(0, limit) : out;
  };
  Tally.prototype.values = function (limit) {
    return this.list(limit).map(function (e) { return e.value; });
  };

  // ---------- helpers ----------------------------------------------------

  function toHex(color) {
    var m = /^rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)\s*(?:[,/]\s*([\d.%]+)\s*)?\)$/i.exec(color);
    if (!m) return null;
    var r = Math.round(parseFloat(m[1]));
    var g = Math.round(parseFloat(m[2]));
    var b = Math.round(parseFloat(m[3]));
    var a = m[4] === undefined ? 1 : (String(m[4]).indexOf('%') > -1 ? parseFloat(m[4]) / 100 : parseFloat(m[4]));
    var hex = '#' + [r, g, b].map(function (n) {
      return ('0' + Math.max(0, Math.min(255, n)).toString(16)).slice(-2);
    }).join('');
    if (a < 1) hex += ('0' + Math.round(a * 255).toString(16)).slice(-2);
    return hex;
  }

  function normColor(color) {
    if (!color) return null;
    color = String(color).trim();
    if (!color || color === 'transparent' || color === 'rgba(0, 0, 0, 0)') return null;
    return toHex(color) || color;   // keep oklch()/lab()/color() strings as-is
  }

  // sRGB relative luminance, for the contrast helper in the summary
  function luminance(hex) {
    var m = /^#([0-9a-f]{6})/i.exec(hex || '');
    if (!m) return null;
    var n = parseInt(m[1], 16);
    var c = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map(function (v) {
      v /= 255;
      return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
    });
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
  }

  function contrast(a, b) {
    var la = luminance(a), lb = luminance(b);
    if (la === null || lb === null) return null;
    var hi = Math.max(la, lb), lo = Math.min(la, lb);
    return Math.round(((hi + 0.05) / (lo + 0.05)) * 100) / 100;
  }

  function px(v) {
    var n = parseFloat(v);
    return isFinite(n) ? n : null;
  }

  function roundPx(v) {
    var n = px(v);
    return n === null ? null : Math.round(n * 100) / 100;
  }

  function sortNum(arr) {
    return arr.slice().sort(function (a, b) { return a - b; });
  }

  function uniqNum(arr) {
    var seen = {}, out = [];
    for (var i = 0; i < arr.length; i++) {
      if (arr[i] === null || !isFinite(arr[i])) continue;
      if (!seen[arr[i]]) { seen[arr[i]] = 1; out.push(arr[i]); }
    }
    return sortNum(out);
  }

  function msOf(v) {
    var s = String(v).trim();
    if (/ms$/.test(s)) return parseFloat(s);
    if (/s$/.test(s)) return parseFloat(s) * 1000;
    return null;
  }

  // ---------- element walk ------------------------------------------------

  var families = new Tally(), sizes = new Tally(), weights = new Tally();
  var lineHeights = new Tally(), lineHeightRatios = new Tally();
  var tracking = new Tally(), transforms = new Tally();
  var textColors = new Tally(), bgColors = new Tally(), borderColors = new Tally();
  var borderWidths = new Tally(), borderStyles = new Tally(), radii = new Tally();
  var shadows = new Tally(), textShadows = new Tally(), filters = new Tally();
  var paddings = new Tally(), margins = new Tally(), gaps = new Tally();
  var durations = new Tally(), easings = new Tally(), delays = new Tally();
  var animProps = new Tally(), animNames = new Tally(), animDurations = new Tally();
  var animEasings = new Tally(), animIterations = new Tally();
  var containers = new Tally(), displays = new Tally(), backdrops = new Tally();
  var gradients = new Tally(), zIndexes = new Tally(), opacities = new Tally();

  var roleSamples = {};   // first-seen computed style per semantic role
  var ROLES = ['h1', 'h2', 'h3', 'h4', 'p', 'a', 'button', 'li', 'small', 'label', 'input'];

  // text-on-background pairs that actually occur, so contrast is measured
  // against the surface the text really sits on rather than every combination
  var pairs = new Tally();

  // tags whose max-width is a measure (ch/ex on prose), not a layout container
  var NOT_CONTAINER = {
    p: 1, h1: 1, h2: 1, h3: 1, h4: 1, h5: 1, h6: 1, li: 1, blockquote: 1,
    figcaption: 1, small: 1, span: 1, a: 1, label: 1, em: 1, strong: 1,
    td: 1, th: 1, dd: 1, dt: 1, button: 1, input: 1, textarea: 1
  };

  // Walk up to the nearest opaque painted surface. Reports whether a gradient
  // was crossed on the way: text over a gradient with no background-color has
  // no measurable contrast, and saying "1:1" about it would be wrong.
  function effectiveBg(el) {
    var node = el, guard = 0, viaGradient = false;
    while (node && node.nodeType === 1 && guard++ < 24) {
      var st;
      try { st = getComputedStyle(node); } catch (e) { return null; }
      if (st.backgroundImage && st.backgroundImage.indexOf('gradient') > -1) viaGradient = true;
      var value = normColor(st.backgroundColor);
      // opaque hex only - a translucent layer is not the painted surface
      if (value && /^#[0-9a-f]{6}$/i.test(value)) {
        return { color: value, viaGradient: viaGradient };
      }
      node = node.parentElement;
    }
    return null;
  }

  var all = document.querySelectorAll('*');
  var total = all.length;
  var scanned = 0;

  for (var i = 0; i < total && scanned < MAX_ELEMENTS; i++) {
    var el = all[i];
    var tag = el.tagName ? el.tagName.toLowerCase() : '';
    if (tag === 'script' || tag === 'style' || tag === 'meta' || tag === 'link' ||
        tag === 'head' || tag === 'title' || tag === 'noscript' || tag === 'br') continue;

    var cs;
    try { cs = getComputedStyle(el); } catch (e) { continue; }
    if (!cs || cs.display === 'none' || cs.visibility === 'hidden') continue;

    var rect;
    try { rect = el.getBoundingClientRect(); } catch (e) { rect = { width: 0, height: 0 }; }
    var area = Math.max(0, rect.width) * Math.max(0, rect.height);
    // weight background colors by painted area so page/surface colors rank first
    var areaWeight = Math.max(1, Math.round(area / 1000));

    scanned++;

    var hasText = false;
    for (var n = 0; n < el.childNodes.length; n++) {
      if (el.childNodes[n].nodeType === 3 && el.childNodes[n].nodeValue.trim()) { hasText = true; break; }
    }

    if (hasText) {
      families.add(cs.fontFamily);
      sizes.add(roundPx(cs.fontSize) + 'px');
      weights.add(cs.fontWeight);
      lineHeights.add(cs.lineHeight);
      tracking.add(cs.letterSpacing);
      transforms.add(cs.textTransform === 'none' ? null : cs.textTransform);
      textColors.add(normColor(cs.color));
      textShadows.add(cs.textShadow);

      var lhPx = px(cs.lineHeight);
      var fsPx = px(cs.fontSize);
      if (lhPx && fsPx) lineHeightRatios.add((Math.round((lhPx / fsPx) * 100) / 100).toFixed(2));

      var fg = normColor(cs.color);
      var onBg = effectiveBg(el);
      if (fg && onBg && /^#[0-9a-f]{6}$/i.test(fg)) {
        // weight by text length: a headline matters more than a footnote
        var chars = Math.min(400, (el.textContent || '').trim().length) || 1;
        pairs.add(fg + ' on ' + onBg.color + (onBg.viaGradient ? ' @gradient' : ''), chars);
      }
    }

    var bg = normColor(cs.backgroundColor);
    if (bg) bgColors.add(bg, areaWeight);
    if (cs.backgroundImage && cs.backgroundImage.indexOf('gradient') > -1) {
      gradients.add(cs.backgroundImage.slice(0, 200));
    }

    // `inset`/`outset`/`ridge`/`groove` are user-agent defaults (iframes,
    // fieldsets, unstyled form controls) - authored CSS effectively never uses
    // them, and counting them invents border tokens the site does not have.
    var uaBorder = tag === 'iframe' ||
      ['inset', 'outset', 'ridge', 'groove'].indexOf(cs.borderTopStyle) > -1;

    if (!uaBorder && (px(cs.borderTopWidth) > 0 || px(cs.borderBottomWidth) > 0 ||
        px(cs.borderLeftWidth) > 0 || px(cs.borderRightWidth) > 0)) {
      [cs.borderTopWidth, cs.borderRightWidth, cs.borderBottomWidth, cs.borderLeftWidth]
        .forEach(function (w) { if (px(w) > 0) borderWidths.add(roundPx(w) + 'px'); });
      [cs.borderTopColor, cs.borderRightColor, cs.borderBottomColor, cs.borderLeftColor]
        .forEach(function (c) { var v = normColor(c); if (v) borderColors.add(v); });
      borderStyles.add(cs.borderTopStyle);
    }

    if (px(cs.borderTopLeftRadius) > 0 || px(cs.borderTopRightRadius) > 0 ||
        px(cs.borderBottomLeftRadius) > 0 || px(cs.borderBottomRightRadius) > 0) {
      radii.add(cs.borderRadius);
    }

    shadows.add(cs.boxShadow);
    if (cs.filter && cs.filter !== 'none') filters.add(cs.filter);
    if (cs.backdropFilter && cs.backdropFilter !== 'none') backdrops.add(cs.backdropFilter);
    if (cs.opacity && cs.opacity !== '1') opacities.add(cs.opacity);
    if (cs.zIndex && cs.zIndex !== 'auto') zIndexes.add(cs.zIndex);

    ['paddingTop', 'paddingRight', 'paddingBottom', 'paddingLeft'].forEach(function (k) {
      if (px(cs[k]) > 0) paddings.add(roundPx(cs[k]) + 'px');
    });
    ['marginTop', 'marginBottom'].forEach(function (k) {
      if (px(cs[k]) > 0) margins.add(roundPx(cs[k]) + 'px');
    });
    if (cs.gap && cs.gap !== 'normal') {
      cs.gap.split(/\s+/).forEach(function (g) { if (px(g) > 0) gaps.add(roundPx(g) + 'px'); });
    }

    if (cs.display === 'flex' || cs.display === 'grid' || cs.display === 'inline-flex') {
      displays.add(cs.display + (cs.display === 'grid' ? ' | ' + cs.gridTemplateColumns : ''));
    }

    if (cs.transitionDuration && cs.transitionDuration !== '0s') {
      cs.transitionDuration.split(',').forEach(function (d) { durations.add(d.trim()); });
      if (cs.transitionTimingFunction) {
        cs.transitionTimingFunction.split(/,(?![^(]*\))/).forEach(function (e) { easings.add(e.trim()); });
      }
      if (cs.transitionDelay && cs.transitionDelay !== '0s') {
        cs.transitionDelay.split(',').forEach(function (d) { if (msOf(d.trim())) delays.add(d.trim()); });
      }
      if (cs.transitionProperty) {
        cs.transitionProperty.split(',').forEach(function (p) { animProps.add(p.trim()); });
      }
    }

    if (cs.animationName && cs.animationName !== 'none') {
      cs.animationName.split(',').forEach(function (a) { animNames.add(a.trim()); });
      if (cs.animationDuration) {
        cs.animationDuration.split(',').forEach(function (d) { animDurations.add(d.trim()); });
      }
      if (cs.animationTimingFunction) {
        cs.animationTimingFunction.split(/,(?![^(]*\))/).forEach(function (e) { animEasings.add(e.trim()); });
      }
      if (cs.animationIterationCount) animIterations.add(cs.animationIterationCount);
    }

    // Container candidates: a wrapper with a max-width. Exclude text elements,
    // whose max-width is usually a `ch` measure on prose, not a layout rail.
    var mw = px(cs.maxWidth);
    if (mw && mw > 480 && mw < 2200 && !NOT_CONTAINER[tag] && el.childElementCount > 0) {
      containers.add(Math.round(mw) + 'px');
    }

    if (ROLES.indexOf(tag) > -1 && !roleSamples[tag] && hasText) {
      roleSamples[tag] = {
        fontFamily: cs.fontFamily,
        fontSize: roundPx(cs.fontSize) + 'px',
        fontWeight: cs.fontWeight,
        lineHeight: cs.lineHeight,
        letterSpacing: cs.letterSpacing,
        textTransform: cs.textTransform,
        color: normColor(cs.color),
        marginBottom: cs.marginBottom,
        textWrap: cs.textWrap || null
      };
    }
  }

  // ---------- stylesheets: @font-face, @keyframes, @media -----------------

  var faces = [], keyframes = [], seenKeyframes = {};
  var breakpointSet = {}, sheetTotal = 0, sheetReadable = 0;

  function walkRules(rules, depth) {
    if (!rules || depth > 4) return;
    for (var r = 0; r < rules.length; r++) {
      var rule = rules[r];
      try {
        if (rule.type === 5 || (rule.constructor && rule.constructor.name === 'CSSFontFaceRule')) {
          faces.push({
            family: (rule.style.getPropertyValue('font-family') || '').replace(/["']/g, '').trim(),
            weight: rule.style.getPropertyValue('font-weight') || 'normal',
            style: rule.style.getPropertyValue('font-style') || 'normal',
            display: rule.style.getPropertyValue('font-display') || null,
            src: (rule.style.getPropertyValue('src') || '').slice(0, 400),
            unicodeRange: rule.style.getPropertyValue('unicode-range') || null,
            sizeAdjust: rule.style.getPropertyValue('size-adjust') || null,
            ascentOverride: rule.style.getPropertyValue('ascent-override') || null
          });
        } else if (rule.type === 7 || (rule.constructor && rule.constructor.name === 'CSSKeyframesRule')) {
          var steps = [];
          for (var k = 0; k < rule.cssRules.length; k++) {
            steps.push({
              offset: rule.cssRules[k].keyText,
              css: rule.cssRules[k].style.cssText.slice(0, 300)
            });
          }
          // the same sheet can be injected twice (SSR + hydration); one entry per name
          if (!seenKeyframes[rule.name]) {
            seenKeyframes[rule.name] = 1;
            keyframes.push({ name: rule.name, steps: steps });
          }
        } else if (rule.type === 4 || (rule.constructor && rule.constructor.name === 'CSSMediaRule')) {
          var q = rule.conditionText || rule.media.mediaText || '';
          var re = /(min|max)-width:\s*([\d.]+)(px|rem|em)/g, m;
          while ((m = re.exec(q)) !== null) {
            var val = parseFloat(m[2]);
            if (m[3] !== 'px') val = val * 16;
            breakpointSet[Math.round(val)] = true;
          }
          walkRules(rule.cssRules, depth + 1);
        } else if (rule.cssRules) {
          walkRules(rule.cssRules, depth + 1);
        }
      } catch (e) { /* individual rule unreadable */ }
    }
  }

  for (var s = 0; s < document.styleSheets.length; s++) {
    sheetTotal++;
    try {
      var rules = document.styleSheets[s].cssRules;
      if (!rules) continue;
      sheetReadable++;
      walkRules(rules, 0);
    } catch (e) { /* cross-origin sheet */ }
  }

  var loadedFonts = [];
  try {
    document.fonts.forEach(function (f) {
      if (f.status === 'loaded') {
        loadedFonts.push({ family: f.family, weight: f.weight, style: f.style, status: f.status });
      }
    });
  } catch (e) { /* FontFaceSet unavailable */ }

  // ---------- custom properties on :root ----------------------------------

  var customProps = {};
  try {
    var rootStyle = getComputedStyle(document.documentElement);
    for (var c = 0; c < rootStyle.length; c++) {
      var prop = rootStyle[c];
      if (prop.indexOf('--') === 0) {
        customProps[prop] = rootStyle.getPropertyValue(prop).trim().slice(0, 200);
      }
    }
  } catch (e) { /* ignore */ }

  // ---------- media inventory ---------------------------------------------

  function framing(el, cs) {
    return {
      objectFit: cs.objectFit,
      objectPosition: cs.objectPosition,
      aspectRatio: cs.aspectRatio !== 'auto' ? cs.aspectRatio : null,
      borderRadius: cs.borderRadius,
      clipPath: cs.clipPath !== 'none' ? cs.clipPath.slice(0, 160) : null,
      maskImage: (cs.maskImage && cs.maskImage !== 'none') ? cs.maskImage.slice(0, 160) : null,
      filter: cs.filter !== 'none' ? cs.filter : null,
      mixBlendMode: cs.mixBlendMode !== 'normal' ? cs.mixBlendMode : null,
      border: px(cs.borderTopWidth) > 0 ? cs.borderTopWidth + ' ' + cs.borderTopStyle + ' ' + normColor(cs.borderTopColor) : null,
      boxShadow: cs.boxShadow !== 'none' ? cs.boxShadow : null
    };
  }

  var images = [];
  Array.prototype.slice.call(document.querySelectorAll('img')).slice(0, 200).forEach(function (img) {
    var cs, rect;
    try { cs = getComputedStyle(img); rect = img.getBoundingClientRect(); } catch (e) { return; }
    var parentW = img.parentElement ? img.parentElement.getBoundingClientRect().width : 0;
    var f = framing(img, cs);
    var ratio = (img.naturalWidth && img.naturalHeight)
      ? Math.round((img.naturalWidth / img.naturalHeight) * 1000) / 1000 : null;
    images.push({
      src: (img.currentSrc || img.src || '').slice(0, 300),
      alt: img.getAttribute('alt'),
      hasAlt: img.hasAttribute('alt'),
      naturalWidth: img.naturalWidth || null,
      naturalHeight: img.naturalHeight || null,
      renderedWidth: Math.round(rect.width),
      renderedHeight: Math.round(rect.height),
      naturalRatio: ratio,
      renderedRatio: rect.height ? Math.round((rect.width / rect.height) * 1000) / 1000 : null,
      widthAttr: img.getAttribute('width'),
      heightAttr: img.getAttribute('height'),
      loading: img.getAttribute('loading'),
      fetchpriority: img.getAttribute('fetchpriority'),
      decoding: img.getAttribute('decoding'),
      sizes: img.getAttribute('sizes'),
      srcsetCount: (img.getAttribute('srcset') || '').split(',').filter(Boolean).length,
      insidePicture: !!(img.parentElement && img.parentElement.tagName === 'PICTURE'),
      overflowsContainer: parentW > 0 && rect.width > parentW + 1,
      framing: f
    });
  });

  var videos = [];
  Array.prototype.slice.call(document.querySelectorAll('video')).slice(0, 40).forEach(function (v) {
    var cs, rect;
    try { cs = getComputedStyle(v); rect = v.getBoundingClientRect(); } catch (e) { return; }
    var sources = Array.prototype.slice.call(v.querySelectorAll('source')).map(function (sc) {
      return { src: (sc.getAttribute('src') || '').slice(0, 300), type: sc.getAttribute('type') };
    });
    videos.push({
      src: (v.currentSrc || v.getAttribute('src') || '').slice(0, 300),
      sources: sources,
      poster: v.getAttribute('poster'),
      autoplay: v.hasAttribute('autoplay'),
      muted: v.muted || v.hasAttribute('muted'),
      loop: v.hasAttribute('loop'),
      playsinline: v.hasAttribute('playsinline'),
      controls: v.hasAttribute('controls'),
      preload: v.getAttribute('preload'),
      ariaHidden: v.getAttribute('aria-hidden'),
      hasCaptions: !!v.querySelector('track[kind="captions"], track[kind="subtitles"]'),
      duration: isFinite(v.duration) ? Math.round(v.duration * 10) / 10 : null,
      videoWidth: v.videoWidth || null,
      videoHeight: v.videoHeight || null,
      renderedWidth: Math.round(rect.width),
      renderedHeight: Math.round(rect.height),
      framing: framing(v, cs)
    });
  });

  var iframes = Array.prototype.slice.call(document.querySelectorAll('iframe')).slice(0, 20).map(function (f) {
    var src = f.getAttribute('src') || '';
    return {
      src: src.slice(0, 300),
      kind: /youtube|youtu\.be/.test(src) ? 'youtube'
          : /vimeo/.test(src) ? 'vimeo'
          : /wistia/.test(src) ? 'wistia'
          : /mux/.test(src) ? 'mux' : 'other',
      loading: f.getAttribute('loading'),
      title: f.getAttribute('title')
    };
  });

  var svgCount = document.querySelectorAll('svg').length;

  // ---------- page structure ----------------------------------------------

  var sections = [];
  var sectionEls = document.querySelectorAll('body > *, main > *, body > div > section, main > section');
  Array.prototype.slice.call(sectionEls).slice(0, 60).forEach(function (el) {
    var cs, rect;
    try { cs = getComputedStyle(el); rect = el.getBoundingClientRect(); } catch (e) { return; }
    if (rect.height < 40) return;
    var heading = el.querySelector('h1, h2, h3');
    sections.push({
      tag: el.tagName.toLowerCase(),
      className: (el.getAttribute('class') || '').slice(0, 120),
      id: el.getAttribute('id') || null,
      height: Math.round(rect.height),
      background: normColor(cs.backgroundColor),
      paddingBlock: cs.paddingTop + ' / ' + cs.paddingBottom,
      heading: heading ? heading.textContent.trim().slice(0, 90) : null,
      imgCount: el.querySelectorAll('img').length,
      videoCount: el.querySelectorAll('video').length
    });
  });

  var headings = Array.prototype.slice.call(document.querySelectorAll('h1,h2,h3,h4,h5,h6'))
    .slice(0, 80)
    .map(function (h) {
      return { level: Number(h.tagName.slice(1)), text: h.textContent.trim().slice(0, 120) };
    });

  // ---------- summary ------------------------------------------------------

  // 0px text exists on real pages (clip-path label tricks, icon spans); it is
  // not a step in the type scale.
  var typeScale = uniqNum(sizes.values(40).map(px)).filter(function (v) { return v >= 8; });

  // A radius shorthand can carry four different corners and an elliptical
  // second group ("0px 40px 40px" / "10px / 20px"). Take every corner, drop
  // the zeros, and keep percentages out of the px ladder - `50%` is a circle,
  // not a 50px radius.
  var radiusScale = uniqNum(
    radii.values(30).reduce(function (acc, value) {
      String(value).split('/')[0].trim().split(/\s+/).forEach(function (part) {
        if (part.indexOf('%') > -1) return;
        var n = px(part);
        if (n && n > 0) acc.push(n);
      });
      return acc;
    }, [])
  );

  // Authored borders are hairlines. A 72px or 160px "border" is a CSS triangle
  // or shape hack and would otherwise invent tokens the site does not have.
  var borderScale = uniqNum(borderWidths.values(12).map(px))
    .filter(function (v) { return v > 0 && v <= 24; });
  var spacingScale = uniqNum(
    paddings.values(30).map(px).concat(gaps.values(20).map(px)).concat(margins.values(20).map(px))
  );
  var durationScale = uniqNum(
    durations.values(20).concat(animDurations.values(20)).map(msOf)
  );
  var breakpoints = Object.keys(breakpointSet).map(Number).sort(function (a, b) { return a - b; });

  // Contrast is checked only on pairs that actually occur on the page. Cross-
  // multiplying every text color by every background invents failures that are
  // not real (white button labels "on" the page background, for example).
  var contrastPairs = [];
  pairs.list(12).forEach(function (entry) {
    var raw = String(entry.value);
    var overGradient = raw.indexOf(' @gradient') > -1;
    var parts = raw.replace(' @gradient', '').split(' on ');
    var ratio = contrast(parts[1], parts[0]);
    if (ratio === null) return;
    contrastPairs.push({
      fg: parts[0],
      bg: parts[1],
      ratio: ratio,
      weight: entry.count,
      // A gradient sits between the text and this surface, so the ratio is the
      // no-image fallback case, not what the user sees.
      overGradient: overGradient,
      passesAA: overGradient ? null : ratio >= 4.5
    });
  });

  var report = {
    url: location.href,
    title: document.title,
    capturedAt: new Date().toISOString(),
    viewport: {
      width: window.innerWidth,
      height: window.innerHeight,
      dpr: window.devicePixelRatio,
      documentHeight: Math.round(document.documentElement.scrollHeight)
    },

    summary: {
      fontFamilies: families.values(6),
      typeScale: typeScale,
      fontWeights: uniqNum(weights.values(10).map(function (w) { return Number(w); })),
      palette: bgColors.values(6).concat(textColors.values(4)).filter(function (v, ix, arr) {
        return arr.indexOf(v) === ix;
      }),
      borderWidths: borderScale,
      radii: radiusScale,
      shadows: shadows.values(4),
      spacingScale: spacingScale,
      durationsMs: durationScale,
      easings: easings.values(4).concat(animEasings.values(3)).filter(function (v, ix, arr) {
        return arr.indexOf(v) === ix;
      }),
      breakpoints: breakpoints,
      containers: containers.values(4),
      keyframeNames: keyframes.map(function (k) { return k.name; }).slice(0, 30),
      contrastCheck: contrastPairs
    },

    typography: {
      families: families.list(12),
      sizes: sizes.list(30),
      weights: weights.list(12),
      lineHeights: lineHeights.list(15),
      lineHeightRatios: lineHeightRatios.list(12),
      letterSpacings: tracking.list(12),
      textTransforms: transforms.list(6),
      byRole: roleSamples
    },

    colors: {
      backgrounds: bgColors.list(24),      // weighted by painted area
      text: textColors.list(16),
      borders: borderColors.list(16),
      gradients: gradients.list(10),
      opacities: opacities.list(10)
    },

    borders: {
      widths: borderWidths.list(10),
      styles: borderStyles.list(6),
      radii: radii.list(20)
    },

    effects: {
      shadows: shadows.list(14),
      textShadows: textShadows.list(6),
      filters: filters.list(10),
      backdropFilters: backdrops.list(6)
    },

    spacing: {
      padding: paddings.list(24),
      margin: margins.list(20),
      gap: gaps.list(16)
    },

    layout: {
      containers: containers.list(10),
      breakpoints: breakpoints,
      flexAndGrid: displays.list(20),
      zIndexes: zIndexes.list(12)
    },

    motion: {
      transitionDurations: durations.list(14),
      transitionEasings: easings.list(10),
      transitionDelays: delays.list(12),
      transitionProperties: animProps.list(14),
      animationNames: animNames.list(20),
      animationDurations: animDurations.list(14),
      animationEasings: animEasings.list(8),
      animationIterations: animIterations.list(6),
      keyframes: keyframes.slice(0, 40)
    },

    fonts: {
      faces: faces.slice(0, 40),
      loaded: loadedFonts.slice(0, 40)
    },

    customProperties: customProps,

    media: {
      images: images,
      videos: videos,
      iframes: iframes,
      svgCount: svgCount,
      imagesWithoutDimensions: images.filter(function (im) {
        return !im.widthAttr && !im.heightAttr && !im.framing.aspectRatio;
      }).length,
      imagesWithoutAlt: images.filter(function (im) { return !im.hasAlt; }).length
    },

    structure: {
      sections: sections,
      headings: headings,
      h1Count: document.querySelectorAll('h1').length,
      landmarks: {
        header: document.querySelectorAll('header').length,
        nav: document.querySelectorAll('nav').length,
        main: document.querySelectorAll('main').length,
        footer: document.querySelectorAll('footer').length
      }
    },

    stats: {
      elementsTotal: total,
      elementsScanned: scanned,
      truncated: total > MAX_ELEMENTS,
      stylesheets: { total: sheetTotal, readable: sheetReadable, crossOrigin: sheetTotal - sheetReadable }
    }
  };

  return JSON.stringify(report, null, 2);
})();
