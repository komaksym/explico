// Clickable video. One scene at a time on the video engine's stage; the
// narration is the video's audio track, and window.XPLICO holds the same filled
// board the video rendered from.
(function () {
  var data = window.XPLICO;
  var board = data.board;
  var scenes = board.scenes;
  var el = function (id) { return document.getElementById(id); };
  var main = el('main'), stage = el('stage'), scale = el('scale'), audio = el('narr');
  var playBtn = el('play'), prevBtn = el('prev'), nextBtn = el('next');
  var counter = el('counter'), hint = el('hint'), strip = el('strip'), receipts = el('receipts');
  var panel = el('panel'), panelTitle = el('panel-title'), panelDiff = el('panel-diff'), panelGh = el('panel-gh');
  var cur = 0, seek = function () {}, frame = 0, regions = [];
  var hasAudio = !!audio.getAttribute('src');

  function fit() { stage.style.setProperty('--k', stage.clientWidth / 1920); }
  new ResizeObserver(fit).observe(stage);

  // Paused and idle views show this frame: the scene fully built, before its
  // fade. Only playback shows the timed reveal.
  function rest(s) { return (s.fade ? s.fade[0] : s.end) - 0.05; }
  function playing() { return hasAudio && !audio.paused && !audio.ended; }

  var opener = null, openerScene = 0;
  // The panel is absolutely positioned in the page flow, so cap its height to the
  // space actually left in the viewport; the diff inside then scrolls for real.
  function capPanel() {
    if (panel.hidden) return;
    var avail = window.innerHeight - Math.max(panel.getBoundingClientRect().top, 12) - 12;
    if (avail < 160 && typeof panel.scrollIntoView === 'function') {
      panel.scrollIntoView({ block: 'nearest' });
      avail = window.innerHeight - Math.max(panel.getBoundingClientRect().top, 12) - 12;
    }
    panel.style.maxHeight = Math.max(0, avail) + 'px';
  }
  window.addEventListener('resize', capPanel);

  function closePanel(refocus) {
    var wasOpen = !panel.hidden;
    panel.hidden = true;
    panel.style.maxHeight = '';
    main.classList.remove('has-panel');
    regions.forEach(function (r) { if (r) r.classList.remove('pg-on'); });
    if (wasOpen && refocus !== false && opener && opener.isConnected) {
      if (openerScene !== cur) { show(openerScene); }
      opener.focus();
    }
    opener = null;
  }

  function openHunk(k) {
    var t = data.targets[cur][k];
    panelTitle.textContent = t.label;
    panelDiff.innerHTML = t.hunk >= 0 ? data.hunks[t.hunk] : '<p class="hk-head">No local diff for this line.</p>';
    panelGh.href = t.url;
    regions.forEach(function (r, i) { if (r) r.classList.toggle('pg-on', i === k); });
    opener = regions[k] || document.activeElement;
    openerScene = cur;
    panel.hidden = false;
    main.classList.add('has-panel');
    el('panel-close').focus();
    capPanel();
    var hit = panelDiff.querySelector('tr[data-k="' + t.key + '"]');
    if (hit) {
      hit.classList.add('hk-hit');
      var box = panelDiff.getBoundingClientRect();
      panelDiff.scrollTop += hit.getBoundingClientRect().top - box.top - box.height / 2;
    }
  }

  // Group each grp with the pills that follow it, so narrow screens can stack group cards.
  function decorate(i) {
    scale.classList.remove('pg-reflow', 'pg-scaled');
    stage.classList.remove('pg-scaled');
    var scene = scale.querySelector('.scene');
    if (!scene) { scale.classList.add('pg-reflow'); return; }
    var groups = Array.prototype.filter.call(scene.children, function (c) {
      return c.classList.contains('grp');
    });
    groups.forEach(function (grp) {
      var wrap = document.createElement('div');
      wrap.className = 'pg-mgroup';
      scene.insertBefore(wrap, grp);
      wrap.appendChild(grp);
      var next = wrap.nextSibling;
      while (next && next.nodeType === 1 && next.classList.contains('pill')
        && !next.classList.contains('fly')) {
        var after = next.nextSibling;
        wrap.appendChild(next);
        next = after;
      }
    });
    // Marks, notes and arrow labels are appended to the scene in cue order. Move each one
    // beside the group or pill it names, so stacked cards keep the cue attached to its target.
    var callouts = Array.prototype.slice.call(scene.children).filter(function (c) {
      return c.classList.contains('gmark') || c.classList.contains('gnote')
        || c.classList.contains('galabel');
    });
    function takeCallout(kind) {
      for (var k = 0; k < callouts.length; k++) {
        if (callouts[k].classList.contains(kind)) return callouts.splice(k, 1)[0];
      }
      return null;
    }
    ((scenes[i] || {}).cues || []).forEach(function (cue) {
      var el = null, targetId = cue.id;
      if (cue.do === 'mark') el = takeCallout('gmark');
      else if (cue.do === 'note') el = takeCallout('gnote');
      else if (cue.do === 'arrow' && cue.label) { el = takeCallout('galabel'); targetId = cue.from; }
      if (!el || !targetId) return;
      var target = scale.querySelector('.grp[data-id="' + CSS.escape(targetId) + '"], .pill[data-id="' + CSS.escape(targetId) + '"]');
      var wrap = target && target.closest('.pg-mgroup');
      if (!wrap) return;
      if (cue.do === 'arrow' && target.classList.contains('grp')) wrap.appendChild(el);
      else target.parentNode.insertBefore(el, target.nextSibling);
    });
    if (scale.querySelector('.title-wrap, .diff, .list, .stats, .outro, .bars, .rc, .screens, .calc, .pg-mgroup')) {
      scale.classList.add('pg-reflow');
    } else {
      scale.classList.add('pg-scaled');
      stage.classList.add('pg-scaled');
    }
  }

  function mount(i) {
    scale.innerHTML = '';
    seek = window.xplicoMount(scale, board, i);
    decorate(i);
    var targets = data.targets[i];
    if (targets.length && targets[0].id) {
      // Group boxes: each target names the box it opens.
      regions = targets.map(function (t) { return scale.querySelector(':is(.pill,.source-dot)[data-id="' + CSS.escape(t.id) + '"]'); });
    } else {
      var found = scale.querySelectorAll('.drow:not(.gap)');
      regions = Array.prototype.slice.call(found.length ? found : scale.querySelectorAll('.item'));
      regions = regions.slice(0, targets.length);
    }
    regions.forEach(function (r, k) {
      if (!r) return;
      r.classList.add('pg-hit');
      r.setAttribute('role', 'button');
      r.setAttribute('tabindex', '0');
      r.setAttribute('aria-label', 'Open hunk for ' + targets[k].label);
      r.addEventListener('click', function (e) {
        if (!e.target.closest('a[href]')) openHunk(k);
      });
      r.addEventListener('keydown', function (e) {
        if (e.target === r && e.key === 'Enter') { e.preventDefault(); openHunk(k); }
      });
    });
    hint.textContent = !regions.length ? '' : scale.querySelector('.source-dot')
      ? 'Click any labeled chip on the diagram to inspect its source diff.'
      : targets[0].id ? 'Click a box to open its hunk.'
      : scale.querySelector('.item') ? 'Click a list item to open its hunk.'
      : 'Click a code line to open its hunk.';
    var links = (data.receipts || [])[i] || [];
    receipts.innerHTML = '';
    receipts.hidden = !links.length;
    if (links.length) receipts.appendChild(document.createTextNode('Receipts: '));
    links.forEach(function (l, k) {
      if (k) receipts.appendChild(document.createTextNode(' · '));
      var a = document.createElement('a');
      a.href = l.url; a.target = '_blank'; a.rel = 'noopener'; a.textContent = l.label;
      receipts.appendChild(a);
    });
  }

  function update() {
    counter.textContent = 'Scene ' + (cur + 1) + ' of ' + scenes.length;
    prevBtn.disabled = cur === 0;
    nextBtn.disabled = cur === scenes.length - 1;
    playBtn.textContent = playing() ? 'Pause' : 'Play';
    Array.prototype.forEach.call(strip.children, function (b, i) {
      b.classList.toggle('on', i === cur);
      if (i === cur) b.setAttribute('aria-current', 'step'); else b.removeAttribute('aria-current');
    });
  }

  function show(i) {
    if (i < 0 || i >= scenes.length) return;
    var keep = playing();
    cur = i;
    closePanel(false);
    var ghost = fadeOut();
    mount(i);
    fadeIn(ghost);
    if (keep) audio.currentTime = scenes[i].start;
    seek(keep ? scenes[i].start : rest(scenes[i]));
    update();
  }

  // Stepping to another scene fades the old scene out first, then the new scene in.
  // The two never show together, so new cards never land on the old scene's cards.
  var FADE_OUT = 160, FADE_IN = 220;
  var still = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  function fadeOut() {
    stage.querySelectorAll('.pg-ghost').forEach(function (g) { g.remove(); });
    if (still || !scale.firstChild || !scale.animate) return null;
    var ghost = scale.cloneNode(true);
    ghost.removeAttribute('id');
    ghost.classList.add('pg-ghost');
    ghost.setAttribute('aria-hidden', 'true');
    ghost.inert = true;
    stage.appendChild(ghost);
    ghost.animate([{ opacity: 1 }, { opacity: 0 }], { duration: FADE_OUT, easing: 'ease-in', fill: 'forwards' })
      .finished.then(function () { ghost.remove(); }, function () {});
    return ghost;
  }
  function fadeIn(ghost) {
    if (!ghost) return;
    scale.animate([{ opacity: 0 }, { opacity: 1 }], { duration: FADE_IN, delay: FADE_OUT, easing: 'ease-out', fill: 'backwards' });
  }

  // While narration plays, the stage follows the audio clock; crossing a scene
  // end mounts the next scene, which is the video's own cut.
  function tick() {
    frame = 0;
    var t = audio.currentTime;
    if (t >= scenes[cur].end && cur < scenes.length - 1) {
      cur += 1;
      closePanel(false);
      mount(cur);
      update();
    }
    seek(t);
    if (playing()) frame = requestAnimationFrame(tick);
  }

  function play() {
    var s = scenes[cur];
    if (audio.currentTime < s.start || audio.currentTime >= s.end - 0.05) audio.currentTime = s.start;
    var p = audio.play();
    if (p && p.catch) p.catch(function () { update(); });
  }

  function toggle() {
    if (!hasAudio) return;
    if (playing()) audio.pause(); else play();
  }

  audio.addEventListener('play', function () { update(); if (!frame) frame = requestAnimationFrame(tick); });
  audio.addEventListener('pause', function () { cancelAnimationFrame(frame); frame = 0; seek(rest(scenes[cur])); update(); });

  prevBtn.addEventListener('click', function () { show(cur - 1); });
  nextBtn.addEventListener('click', function () { show(cur + 1); });
  playBtn.addEventListener('click', toggle);
  playBtn.disabled = !hasAudio;
  el('panel-close').addEventListener('click', closePanel);
  document.querySelectorAll('#priorities button[data-scene]').forEach(function (button) {
    button.addEventListener('click', function () {
      show(Number(button.dataset.scene));
      stage.scrollIntoView();
      strip.children[cur].focus({preventScroll: true});
    });
  });

  var infoBtn = el('info-open'), info = el('info'), infoView = el('info-view');
  var infoImg = info ? info.querySelector('img') : null;
  var infoZoom = 1, infoFit = 1, infoDrag = null;
  function infoMetrics() {
    var cs = getComputedStyle(info);
    var padY = (parseFloat(cs.paddingTop) || 0) + (parseFloat(cs.paddingBottom) || 0);
    var bar = info.querySelector('.pg-info-bar');
    var barH = bar ? bar.getBoundingClientRect().height + 8 : 0;
    return {
      availW: Math.max(120, infoView.clientWidth),
      availH: Math.max(160, window.innerHeight * 0.94 - padY - barH - 2)
    };
  }
  function infoSetZoom(z, keepCenter) {
    if (!infoImg || !infoImg.naturalWidth) return;
    var cw = infoView.clientWidth, ch = infoView.clientHeight;
    var cx = infoView.scrollWidth > cw ? (infoView.scrollLeft + cw / 2) / infoView.scrollWidth : 0.5;
    var cy = infoView.scrollHeight > ch ? (infoView.scrollTop + ch / 2) / infoView.scrollHeight : 0.5;
    infoZoom = Math.max(infoFit, Math.min(2.5, z));
    infoImg.style.width = Math.round(infoImg.naturalWidth * infoZoom) + 'px';
    infoImg.style.height = Math.round(infoImg.naturalHeight * infoZoom) + 'px';
    if (keepCenter) {
      infoView.scrollLeft = Math.max(0, cx * infoView.scrollWidth - cw / 2);
      infoView.scrollTop = Math.max(0, cy * infoView.scrollHeight - ch / 2);
    }
  }
  function infoMeasure() {
    var m = infoMetrics();
    infoView.style.maxHeight = Math.round(m.availH) + 'px';
    infoFit = Math.min(m.availW / infoImg.naturalWidth, m.availH / infoImg.naturalHeight, 1);
  }
  function infoLayout(initial) {
    if (!infoImg || !infoImg.naturalWidth) return;
    infoMeasure();
    if (initial) {
      var readable = Math.min(1, Math.max(infoFit, 1080 / infoImg.naturalWidth));
      infoZoom = window.innerWidth <= 900 ? readable : infoFit;
      infoSetZoom(infoZoom, false);
      infoView.scrollLeft = 0;
      infoView.scrollTop = 0;
    } else {
      infoSetZoom(Math.max(infoZoom, infoFit), true);
    }
  }
  function infoFitView() {
    if (!infoImg || !infoImg.naturalWidth) return;
    infoMeasure();
    infoZoom = infoFit;
    infoSetZoom(infoFit, false);
    infoView.scrollLeft = 0;
    infoView.scrollTop = 0;
  }
  if (infoBtn && info && infoView && infoImg) {
    infoBtn.addEventListener('click', function () {
      info.showModal();
      var ready = function () {
        infoLayout(true);
        if (infoView.focus) infoView.focus({ preventScroll: true });
      };
      if (infoImg.complete && infoImg.naturalWidth) ready();
      else infoImg.addEventListener('load', ready, { once: true });
    });
    el('info-zoom-in').addEventListener('click', function () { infoSetZoom(infoZoom * 1.25, true); });
    el('info-zoom-out').addEventListener('click', function () { infoSetZoom(infoZoom / 1.25, true); });
    el('info-fit').addEventListener('click', infoFitView);
    infoView.addEventListener('pointerdown', function (e) {
      if (e.pointerType === 'mouse' && e.button !== 0) return;
      infoDrag = { id: e.pointerId, x: e.clientX, y: e.clientY, sl: infoView.scrollLeft, st: infoView.scrollTop };
      infoView.classList.add('dragging');
      if (infoView.setPointerCapture) infoView.setPointerCapture(e.pointerId);
      e.preventDefault();
    });
    infoView.addEventListener('pointermove', function (e) {
      if (!infoDrag || e.pointerId !== infoDrag.id) return;
      infoView.scrollLeft = infoDrag.sl - (e.clientX - infoDrag.x);
      infoView.scrollTop = infoDrag.st - (e.clientY - infoDrag.y);
    });
    function endInfoDrag(e) {
      if (!infoDrag || (e && e.pointerId !== undefined && e.pointerId !== infoDrag.id)) return;
      infoDrag = null;
      infoView.classList.remove('dragging');
    }
    infoView.addEventListener('pointerup', endInfoDrag);
    infoView.addEventListener('pointercancel', endInfoDrag);
    infoView.addEventListener('lostpointercapture', endInfoDrag);
    infoView.addEventListener('wheel', function (e) {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      infoSetZoom(infoZoom * (e.deltaY < 0 ? 1.15 : 1 / 1.15), true);
    }, { passive: false });
    infoView.addEventListener('keydown', function (e) {
      var step = 48;
      if (e.key === 'ArrowLeft') { infoView.scrollLeft -= step; e.preventDefault(); }
      else if (e.key === 'ArrowRight') { infoView.scrollLeft += step; e.preventDefault(); }
      else if (e.key === 'ArrowUp') { infoView.scrollTop -= step; e.preventDefault(); }
      else if (e.key === 'ArrowDown') { infoView.scrollTop += step; e.preventDefault(); }
      else if (e.key === '+' || e.key === '=') { infoSetZoom(infoZoom * 1.25, true); e.preventDefault(); }
      else if (e.key === '-') { infoSetZoom(infoZoom / 1.25, true); e.preventDefault(); }
    });
    info.addEventListener('close', function () {
      infoDrag = null;
      infoView.classList.remove('dragging');
    });
    window.addEventListener('resize', function () {
      if (info.open) infoLayout(false);
    });
  }

  document.addEventListener('keydown', function (e) {
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    if (el('info') && el('info').open) return;
    var tag = e.target.tagName;
    if (e.key === 'ArrowRight') { e.preventDefault(); show(cur + 1); }
    else if (e.key === 'ArrowLeft') { e.preventDefault(); show(cur - 1); }
    else if (e.key === 'Escape') { closePanel(); }
    else if (e.key === ' ' && tag !== 'BUTTON' && tag !== 'A' && tag !== 'SUMMARY' && !e.target.closest('.pg-hit')) { e.preventDefault(); toggle(); }
  });

  scenes.forEach(function (s, i) {
    var b = document.createElement('button');
    b.type = 'button';
    var name = data.names[i];
    b.innerHTML = '<b>' + (i + 1) + '</b>';
    b.appendChild(document.createTextNode(name));
    b.title = name;
    b.setAttribute('aria-label', 'Go to scene ' + (i + 1));
    b.addEventListener('click', function () { show(i); });
    strip.appendChild(b);
  });

  // Seeking to a time first mounts the scene that holds it, as the audio clock does.
  function seekAny(t) {
    var i = 0;
    while (i < scenes.length - 1 && t >= scenes[i].end) i += 1;
    if (i !== cur) {
      cur = i;
      closePanel(false);
      mount(i);
      update();
    }
    seek(t);
  }
  function start() {
    fit();
    show(0);
    window.xplicoPage = { show: show, seek: seekAny, scene: function () { return cur; } };
  }
  var fonts = window.xplicoFontsReady || Promise.resolve();
  fonts.then(start, start);
})();
