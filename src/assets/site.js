/* Edge Levels — shared behaviour: top bar, reveal, filters, rail, modal, signup, video, analytics */
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const cfg = window.EL || {};

  /* analytics: Umami custom events (no-op until umami_website_id is set) */
  const track = (name, data) => { try { window.umami && window.umami.track(name, data); } catch (e) {} };
  window.elTrack = track;

  $$('.yr').forEach(el => (el.textContent = new Date().getFullYear()));

  /* top bar: mark the section you are in */
  const here = location.pathname.replace(/\/+$/, '');
  $$('.nav > a[href^="/"]:not(.btn)').forEach(a => {
    const p = a.getAttribute('href').split('#')[0].replace(/\/+$/, '');
    if (p && p !== '' && (here === p || here.startsWith(p + '/')) && !a.getAttribute('href').includes('#')) { a.classList.add('on'); a.setAttribute('aria-current', 'page'); }
  });

  /* top bar */
  const top = $('#top');
  if (top) {
    const onScroll = () => top.classList.toggle('solid', scrollY > 40);
    addEventListener('scroll', onScroll, { passive: true });
    onScroll();
  }

  const toggle = $('.menu-toggle');
  if (toggle) {
    const menu = $('#site-menu');
    const close = () => toggle.setAttribute('aria-expanded', 'false');
    toggle.addEventListener('click', () => {
      toggle.setAttribute('aria-expanded', String(toggle.getAttribute('aria-expanded') !== 'true'));
    });
    document.addEventListener('click', e => {
      if (!toggle.contains(e.target)) close();
    });
    document.addEventListener('focusin', e => {
      if (!toggle.contains(e.target) && !menu.contains(e.target)) close();
    });
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape' && toggle.getAttribute('aria-expanded') === 'true') {
        close();
        toggle.focus();
      }
    });
    matchMedia('(max-width: 900px)').addEventListener('change', close);
  }

  /* reveal on scroll */
  if ('IntersectionObserver' in window) {
    const io = new IntersectionObserver(es => es.forEach(e => {
      if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); }
    }), { threshold: 0.12 });
    $$('.reveal').forEach(el => io.observe(el));
  } else $$('.reveal').forEach(el => el.classList.add('in'));

  /* YouTube channel clicks */
  document.addEventListener('click', e => {
    const a = e.target.closest('[data-yt-loc]');
    if (a) track('youtube_click', { location: a.dataset.ytLoc });
  });

  /* filters */
  $$('.filters').forEach(group => {
    const syncFilters = () => $$('.fchip', group).forEach(b => b.setAttribute('aria-pressed', String(b.classList.contains('on'))));
    syncFilters();
    const target = document.getElementById(group.dataset.filterFor);
    if (!target) return;
    group.addEventListener('click', e => {
      const b = e.target.closest('.fchip');
      if (!b) return;
      $$('.fchip', group).forEach(x => x.classList.toggle('on', x === b));
      syncFilters();
      const f = b.dataset.filter;
      let shown = 0;
      $$('a.card', target).forEach(c => {
        const ok = f === 'all' || c.dataset.group === f;
        c.hidden = !ok;
        if (ok) shown++;
      });
      const hasCards = $$('a.card', target).length > 0;
      const empty = $('.filter-empty', target);
      if (empty) empty.hidden = shown > 0 || !hasCards;
      target.scrollTo && target.scrollTo({ left: 0, behavior: 'smooth' });
      updateArrows();
    });
  });

  /* Selection criteria: centre the current card and recycle the two offscreen slots. */
  $$('.checks').forEach(root => {
    const viewport = $('.ck-window', root);
    const cards = $$('.ck', root);
    const count = cards.length;
    if (!viewport || count !== 5) return;
    let index = 0, drag = null;
    function move(step) {
      index = (index + count + step) % count;
      cards.forEach((card, i) => {
        const slot = (i - index + count + 2) % count - 2;
        // The card crossing from one far edge to the other must never slide through the centre.
        card.classList.toggle('wrap', Math.abs(slot - Number(card.dataset.slot)) > 1);
        card.dataset.slot = slot;
        card.style.setProperty('--slot', slot);
        card.setAttribute('aria-hidden', String(slot !== 0));
      });
      if (step) $('.sr', root).textContent = (index+1) + ' of ' + count + '. ' +
        $('h3', cards[index]).textContent + '. ' + $('p', cards[index]).textContent;
    }
    move(0);
    root.classList.add('cycling');
    root.setAttribute('aria-roledescription', 'carousel');
    $$('[data-step]', root).forEach(btn => btn.addEventListener('click', () => move(+btn.dataset.step)));
    root.addEventListener('keydown', e => {
      if (!['ArrowLeft','ArrowRight'].includes(e.key) || drag) return;
      e.preventDefault();
      move(e.key === 'ArrowRight' ? 1 : -1);
    });
    viewport.addEventListener('pointerdown', e => {
      if (!e.isPrimary || e.button !== 0 || drag) return;
      viewport.setPointerCapture(e.pointerId);
      drag = {id:e.pointerId, x:e.clientX, width:cards[index].offsetWidth,
              side:Number(e.target.closest('.ck')?.dataset.slot || 0)};
      root.classList.add('dragging');
    });
    viewport.addEventListener('pointermove', e => {
      if (drag?.id !== e.pointerId) return;
      const dx = Math.max(-drag.width, Math.min(drag.width, e.clientX - drag.x));
      viewport.style.setProperty('--drag', dx + 'px');
    });
    function finish(e) {
      if (drag?.id !== e.pointerId) return;
      const dx = e.clientX - drag.x;
      let step = 0;
      if (e.type === 'pointerup') {
        if (Math.abs(dx) > Math.min(48, drag.width * .14)) step = -Math.sign(dx);
        else if (Math.abs(dx) < 6) step = Math.sign(drag.side);
      }
      drag = null;
      root.classList.remove('dragging');
      viewport.style.removeProperty('--drag');
      move(step);
    }
    ['pointerup','pointercancel','lostpointercapture'].forEach(type => viewport.addEventListener(type, finish));
  });

  /* rail arrows */
  const arrows = $$('[data-rail]');
  function updateArrows() {
    arrows.forEach(btn => {
      const rail = document.getElementById(btn.dataset.rail);
      if (!rail) return;
      const max = rail.scrollWidth - rail.clientWidth - 4;
      btn.disabled = +btn.dataset.dir < 0 ? rail.scrollLeft <= 4 : rail.scrollLeft >= max;
    });
  }
  arrows.forEach(btn => {
    const rail = document.getElementById(btn.dataset.rail);
    if (!rail) return;
    btn.addEventListener('click', () => rail.scrollBy({ left: +btn.dataset.dir * rail.clientWidth * 0.8, behavior: 'smooth' }));
    rail.addEventListener('scroll', updateArrows, { passive: true });
  });
  addEventListener('resize', updateArrows);
  updateArrows();

  /* level modal */
  const modal = $('#modal'), body = $('#modalBody');
  let data = {};
  try { data = JSON.parse(($('#level-data') || {}).textContent || '{}'); } catch (e) {}
  const baseUrl = location.pathname + location.search + location.hash;
  const baseTitle = document.title;
  let pushed = false, lastFocus = null;

  const order = Object.keys(data);
  let current = null, savedY = 0, titleObs = null;
  if (modal && 'scrollRestoration' in history) history.scrollRestoration = 'manual';
  function fill(slug, swap = false) {
    const d = data[slug];
    body.innerHTML = d.html;
    current = slug;
    const lab = $('#modalLabel'), st = $('#modalStatus');
    if (lab) lab.textContent = d.label || '';
    if (st) { st.className = 'chip st-' + d.status; st.innerHTML = '<i></i>' + (d.statusLabel || ''); }
    const i = order.indexOf(slug);
    $$('[data-step]', modal).forEach(b => { const n = order[i + +b.dataset.step]; b.disabled = !n; });
    const sc = $('.modal-scroll', modal); if (sc) sc.scrollTop = 0;
    document.title = d.title;
    // the bar shows the name only once the big title has scrolled away
    const id = $('.modal-id', modal), t = $('.lv-title', body);
    if (titleObs) titleObs.disconnect();
    if (id && t && 'IntersectionObserver' in window) {
      id.classList.remove('show');
      titleObs = new IntersectionObserver(([e]) => id.classList.toggle('show', !e.isIntersecting), { root: sc, threshold: 0 });
      titleObs.observe(t);
    } else if (id) id.classList.add('show');
    body.classList.remove('swap'); if (swap) { void body.offsetWidth; body.classList.add('swap'); }
  }
  function openLevel(slug, { push = true, from = 'card' } = {}) {
    const d = data[slug];
    if (!modal || !d) return false;
    const wasOpen = !modal.hidden;
    if (!wasOpen) savedY = scrollY;
    fill(slug, wasOpen);
    modal.hidden = false;
    document.body.classList.add('locked');
    if (push) { try { history.pushState({ level: slug }, '', d.url); pushed = true; } catch (e) {} }
    if (!wasOpen) {
      lastFocus = document.activeElement; $('.modal-x', modal).focus({ preventScroll: true });
      if (from !== 'card') popIn();
    }
    track('level_open', { level: slug, from });
    return true;
  }
  const reduceMo = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
  function popIn() {
    const panel = $('.modal-panel', modal);
    if (!panel || !panel.animate || reduceMo()) return;
    panel.getAnimations().forEach(a => a.cancel());
    panel.animate([{ opacity: 0, transform: 'translateY(14px) scale(.985)' }, { opacity: 1, transform: 'none' }], { duration: 300, easing: 'cubic-bezier(.2,.8,.2,1)' });
  }
  function growFrom(el) {
    const panel = $('.modal-panel', modal);
    if (!panel || !panel.animate || reduceMo()) return;
    panel.getAnimations().forEach(a => a.cancel());
    const a = el.getBoundingClientRect(), b = panel.getBoundingClientRect();
    const dx = (a.left + a.width / 2) - (b.left + b.width / 2), dy = (a.top + a.height / 2) - (b.top + b.height / 2);
    const sc = Math.max(.2, Math.min(a.width / b.width, a.height / b.height));
    panel.animate([{ transform: `translate(${dx}px,${dy}px) scale(${sc})`, opacity: .35 }, { transform: 'none', opacity: 1 }],
      { duration: 400, easing: 'cubic-bezier(.2,.85,.2,1)' });
  }
  function stepLevel(dir) {
    const n = order[order.indexOf(current) + dir];
    if (!n) return;
    fill(n);
    try { history.replaceState({ level: n }, '', data[n].url); } catch (e) {}
    track('level_open', { level: n, from: 'arrows' });
  }
  let closing = false;
  function closeLevel({ fromPop = false, instant = false } = {}) {
    if (!modal || modal.hidden || closing) return;
    const panel = $('.modal-panel', modal);
    if (!instant && panel && panel.animate && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
      closing = true; modal.classList.add('closing');
      panel.animate([{ opacity: 1, transform: 'none' }, { opacity: 0, transform: 'translateY(10px) scale(.985)' }], { duration: 180, easing: 'ease-in' })
        .onfinish = () => { closing = false; modal.classList.remove('closing'); finishClose(fromPop); };
      return;
    }
    finishClose(fromPop);
  }
  function finishClose(fromPop) {
    modal.hidden = true;
    body.innerHTML = '';
    current = null;
    if (titleObs) titleObs.disconnect();
    document.body.classList.remove('locked');
    scrollTo(0, savedY);
    document.title = baseTitle;
    if (!fromPop && pushed) { pushed = false; history.back(); }
    else if (!fromPop) { try { history.replaceState(null, '', baseUrl); } catch (e) {} }
    lastFocus && lastFocus.focus && lastFocus.focus({ preventScroll: true });
  }
  document.addEventListener('click', e => {
    const card = e.target.closest('a.card[data-slug], .hp-zone a[data-slug]');
    if (card && !(e.metaKey || e.ctrlKey || e.shiftKey || e.button === 1)) {
      if (modal && !modal.hidden) closeLevel({ fromPop: true, instant: true });
      if (openLevel(card.dataset.slug, { from: 'card' })) { e.preventDefault(); growFrom(card.closest(".hp-zone") || card); }
      return;
    }
    if (e.target.closest('[data-close]')) closeLevel();
    const st = e.target.closest('[data-step]');
    if (st && modal && !modal.hidden) stepLevel(+st.dataset.step);
  });
  addEventListener('popstate', e => {
    const slug = e.state && e.state.level;
    if (slug && data[slug]) openLevel(slug, { push: false, from: 'history' });
    else { pushed = false; closeLevel({ fromPop: true }); }
  });
  addEventListener('keydown', e => {
    if (lb && !lb.hidden) { if (e.key === 'Escape') closeLb(); return; }
    if (e.key === 'Escape') closeLevel();
    if (modal && !modal.hidden && !/INPUT|TEXTAREA/.test(document.activeElement.tagName)) {
      if (e.key === 'ArrowRight') stepLevel(1);
      if (e.key === 'ArrowLeft') stepLevel(-1);
    }
    if (e.key === 'Tab' && modal && !modal.hidden) {
      const f = $$('a[href],button:not([disabled]),input,iframe', modal).filter(x => x.offsetParent !== null);
      if (!f.length) return;
      const first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { last.focus(); e.preventDefault(); }
      else if (!e.shiftKey && document.activeElement === last) { first.focus(); e.preventDefault(); }
    }
  });
  /* swipe left/right between levels (phones) */
  const msc = modal && $('.modal-scroll', modal);
  if (msc) {
    let sx = 0, sy = 0, st = 0;
    msc.addEventListener('touchstart', e => { const t = e.touches[0]; sx = t.clientX; sy = t.clientY; st = Date.now(); }, { passive: true });
    msc.addEventListener('touchend', e => {
      const t = e.changedTouches[0], dx = t.clientX - sx, dy = t.clientY - sy;
      if (Math.abs(dx) > 70 && Math.abs(dy) < 50 && Date.now() - st < 700) stepLevel(dx < 0 ? 1 : -1);
    }, { passive: true });
  }

  const page = document.body.dataset.level;
  if (page) track('level_open', { level: page, from: 'direct' });

  /* chart full screen with zoom */
  let lb = null, zoomTrigger = null;
  function openLb(src, alt) {
    zoomTrigger = document.activeElement;
    if (!lb) {
      lb = document.createElement('div');
      lb.className = 'lb'; lb.hidden = true;
      lb.innerHTML = '<button class="ctl lb-x" aria-label="Close"><svg viewBox="0 0 16 16" fill="none" stroke="#EDF3F8" stroke-width="2" stroke-linecap="round"><path d="M3.5 3.5l9 9M12.5 3.5l-9 9"/></svg></button><div class="lb-stage"><img alt=""></div><p class="lb-hint">Tap the chart to zoom · Esc to close</p>';
      document.body.appendChild(lb);
      lb.addEventListener('click', e => {
        const img = e.target.closest('.lb-stage img');
        if (img) {
          const stage = $('.lb-stage', lb), r = img.getBoundingClientRect();
          const fx = (e.clientX - r.left) / r.width, fy = (e.clientY - r.top) / r.height;
          lb.classList.toggle('zoomed');
          if (lb.classList.contains('zoomed')) requestAnimationFrame(() => {
            stage.scrollLeft = img.offsetWidth * fx - stage.clientWidth / 2;
            stage.scrollTop = img.offsetHeight * fy - stage.clientHeight / 2;
          });
          return;
        }
        closeLb();
      });
    }
    const img = $('img', lb); img.src = src; img.alt = alt || '';
    lb.classList.remove('zoomed'); lb.hidden = false;
    document.body.classList.add('locked');
    $('.lb-x', lb).focus({ preventScroll: true });
    track('chart_zoom', { level: current || document.body.dataset.level || '' });
  }
  function closeLb() {
    if (!lb || lb.hidden) return;
    lb.hidden = true;
    zoomTrigger?.focus({ preventScroll: true });
    if (!modal || modal.hidden) document.body.classList.remove('locked');
  }
  document.addEventListener('click', e => {
    const f = e.target.closest('.zoomable');
    if (f) { const i = $('img', f); if (i) openLb(i.currentSrc || i.src, i.alt); }
  });
  document.addEventListener('keydown', e => {
    const f = e.target.closest && e.target.closest('.zoomable');
    if (f && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); const i = $('img', f); openLb(i.currentSrc || i.src, i.alt); }
  });

  /* "Get the levels" in the top bar: scroll to the form on this page, focus the field */
  document.addEventListener('click', e => {
    const a = e.target.closest('[data-cta]');
    if (!a) return;
    track('cta_click', { location: a.dataset.cta });
    if (!(a.getAttribute('href') || '').includes('#signup')) return; // other links just navigate
    const target = document.getElementById('signup');
    if (!target) return; // other pages: the link goes to /#signup
    e.preventDefault();
    target.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'center' });
    const input = $('input[type=email]', target);
    if (input) setTimeout(() => input.focus({ preventScroll: true }), 650);
  });
  if (location.hash === '#signup') {
    const input = $('#signup input[type=email]');
    if (input) setTimeout(() => input.focus({ preventScroll: true }), 400);
  }

  /* back link on a level page: go back if the visitor came from this site */
  const back = $('[data-back]');
  try {
    if (back && document.referrer && new URL(document.referrer).origin === location.origin && history.length > 1) {
      back.hidden = false;
      back.addEventListener('click', e => { e.preventDefault(); history.back(); });
    }
  } catch (e) {}

  /* share: the phone's share sheet when it has one */
  const canShare = !!navigator.share && matchMedia('(pointer: coarse)').matches;
  const shareLabels = () => { if (canShare) $$('.copy-link span').forEach(s => { if (s.textContent !== 'Share' && s.textContent !== 'Link copied') s.textContent = 'Share'; }); };
  shareLabels();
  if (canShare && body) new MutationObserver(shareLabels).observe(body, { childList: true });

  /* video: load the YouTube player only when asked */
  document.addEventListener('click', e => {
    const b = e.target.closest('.yt-lite');
    if (!b) return;
    const f = document.createElement('iframe');
    f.className = 'yt-frame';
    f.src = `https://www.youtube-nocookie.com/embed/${b.dataset.yt}?autoplay=1&rel=0`;
    f.title = 'Edge Levels video breakdown';
    f.allow = 'accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture';
    f.allowFullscreen = true;
    b.replaceWith(f);
    track('video_play', { level: b.dataset.level });
  });

  /* copy link / share */
  document.addEventListener('click', async e => {
    const b = e.target.closest('.copy-link');
    if (!b) return;
    const label = $('span', b) || b;
    if (canShare) {
      try { await navigator.share({ title: b.dataset.title || document.title, url: b.dataset.url }); track('share', { level: b.dataset.level, via: 'native' }); } catch (x) {}
      return;
    }
    try { await navigator.clipboard.writeText(b.dataset.url); } catch (err) {
      const t = document.createElement('textarea'); t.value = b.dataset.url; document.body.appendChild(t); t.select();
      try { document.execCommand('copy'); } catch (x) {} t.remove();
    }
    const old = label.textContent; label.textContent = 'Link copied'; setTimeout(() => (label.textContent = old), 1800);
    track('share_copy', { level: b.dataset.level });
  });

  /* ---------- premium layer ---------- */
  const noMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;

  // cursor spotlight on cards
  document.addEventListener('pointermove', e => {
    const c = e.target.closest && e.target.closest('a.card, .vcard, .bcard');
    if (!c) return;
    const r = c.getBoundingClientRect();
    c.style.setProperty('--mx', (e.clientX - r.left) + 'px');
    c.style.setProperty('--my', (e.clientY - r.top) + 'px');
  }, { passive: true });

  // staggered entrance for card groups
  if (!noMotion && 'IntersectionObserver' in window) {
    const so = new IntersectionObserver(es => es.forEach(en => {
      if (!en.isIntersecting) return;
      [...en.target.children].forEach((ch, i) => setTimeout(() => ch.classList.add('in'), Math.min(i, 8) * 70));
      so.unobserve(en.target);
    }), { threshold: 0.12 });
    $$('[data-stagger]').forEach(g => { [...g.children].forEach(ch => ch.classList.add('rc')); so.observe(g); });
  }

  // scoreboard numbers count up the first time they show
  if (!noMotion && 'IntersectionObserver' in window) {
    const co = new IntersectionObserver(es => es.forEach(en => {
      if (!en.isIntersecting) return;
      $$('.sc b', en.target).forEach(b => {
        const to = parseInt(b.textContent, 10); if (!to) return;
        const t0 = performance.now(), d = 900;
        const tick = now => { const p = Math.min(1, (now - t0) / d); b.textContent = Math.round(to * (1 - Math.pow(1 - p, 3))); if (p < 1) requestAnimationFrame(tick); };
        b.textContent = '0'; requestAnimationFrame(tick);
      });
      co.unobserve(en.target);
    }), { threshold: 0.6 });
    $$('.score').forEach(s => co.observe(s));
  }

  /* trend panel: Daily direction for every market, score for the free ones (from /api/trend) */
  const guide = $('#trend-guide');
  if (guide) {
    const selection = $('[data-selection]', guide);
    $$('[aria-controls="trend-guide"]').forEach(button => {
      button.addEventListener('click', () => {
        const row = button.matches('.trow') ? button : null;
        selection.hidden = !row;
        if (row) {
          const symbol = $('.tsym', row).textContent;
          const direction = $('[data-dir]', row).textContent;
          const sample = row.hasAttribute('data-example');
          const score = row.classList.contains('is-locked') ? 'Score available with Pro'
            : $('.tscore', row).textContent + ' / 10';
          selection.textContent = (sample ? 'Sample · ' : '') + symbol + ' · ' + direction + ' · ' + score;
        }
        guide.showModal();
      });
    });
    guide.addEventListener('click', e => { if (e.target === guide) guide.close(); });
  }
  const tgrids = $$('[data-trend]');
  const tmore = $('[data-tmore]');
  if (tmore) tmore.addEventListener('click', () => { $('#trend').classList.add('show-all'); tmore.remove(); });
  if (tgrids.length) {
    const DIR = { up: ['▲ Up', 'up'], down: ['▼ Down', 'down'], range: ['↔ Range', 'range'] };
    const ago = t => {
      const m = Math.max(1, Math.round((Date.now() - t) / 60000));
      return m < 60 ? m + ' min ago' : m < 2880 ? Math.round(m / 60) + ' h ago' : Math.round(m / 1440) + ' days ago';
    };
    fetch('/api/trend', { cache: 'no-store' }).then(r => r.ok ? r.json() : null).then(d => {
      if (!Array.isArray(d?.assets)) return;
      let last = 0;
      d.assets.forEach(a => {
        if (!Object.hasOwn(DIR, a.dir)) return;
        tgrids.forEach(g => {
          const row = $('.trow[data-sym="' + a.symbol + '"]', g);
          if (!row) return;
          const scored = $('[data-score]', row);
          if (scored && (!Number.isFinite(a.score) || a.score < 0 || a.score > 10)) return;
          last = Math.max(last, a.t || 0);
          const [txt, cls] = DIR[a.dir];
          const dir = $('[data-dir]', row); dir.textContent = txt; dir.className = 'tdirx ' + cls;
          row.classList.add('has', cls);
          if (scored) {
            row.dataset.score = a.score;
            scored.textContent = a.score.toFixed(1);
            $('.tbar i', row).style.width = (a.score * 10) + '%';
          }
        });
      });
      // strongest trends first, locked ones after
      const g = $('#trend [data-trend]');
      if (g) {
        $$('.trow:not(.has)', g).forEach(row => row.remove());
        const rows = $$('.trow', g);
        rows.sort((x, y) => (y.dataset.score ?? -1) - (x.dataset.score ?? -1)).forEach(r => g.appendChild(r));
        if (tmore && rows.length <= 5) tmore.remove();
        else if (tmore) tmore.textContent = 'Show all ' + rows.length + ' markets';
      }
      const upd = $('[data-trend-upd]');
      if (last && upd) upd.textContent = 'Last update ' + ago(last) + '. ';
    }).catch(() => {});
  }

  /* email signup -> Kit (the email never touches our server) */
  const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
  document.addEventListener('submit', async e => {
    const form = e.target.closest('form.signup');
    if (!form) return;
    e.preventDefault();
    const input = $('input[type=email]', form), msg = $('.signup-msg', form), btn = $('button', form);
    const email = input.value.trim();
    form.classList.remove('bad'); msg.className = 'signup-msg'; msg.textContent = '';
    if (!EMAIL.test(email)) {
      form.classList.add('bad'); msg.classList.add('err'); msg.textContent = 'That email doesn’t look right.'; input.focus(); return;
    }
    if (!cfg.kitAction) {
      msg.classList.add('err'); msg.textContent = 'Signups open very soon. Subscribe on YouTube in the meantime.'; return;
    }
    btn.disabled = true;
    const pro = form.dataset.list === 'pro';
    const action = pro ? (cfg.kitProAction || cfg.kitAction) : cfg.kitAction;
    const fd = new FormData(); fd.append('email_address', email);
    const done = () => {
      form.classList.add('done');
      msg.innerHTML = pro
        ? '<b>You’re on the list.</b> Check your inbox and confirm your email. We’ll write when Pro opens, with your founding price.'
        : '<b>Almost there.</b> Check your inbox and confirm your email to get the checklist and Sunday’s levels.';
      track(pro ? 'pro_waitlist' : 'signup', { location: form.dataset.loc });
    };
    try {
      const r = await fetch(action, { method: 'POST', body: fd, headers: { Accept: 'application/json' } });
      let j = {}; try { j = await r.json(); } catch (x) {}
      if (r.ok && (!j.status || j.status === 'success')) return done();
      throw new Error('kit');
    } catch (err) {
      // Fallback: plain form post to Kit (shows Kit's own confirmation page)
      track('signup', { location: form.dataset.loc, via: 'fallback' });
      const f = document.createElement('form');
      f.method = 'POST'; f.action = action; f.style.display = 'none';
      const i = document.createElement('input'); i.name = 'email_address'; i.value = email; f.appendChild(i);
      document.body.appendChild(f); f.submit();
    } finally { btn.disabled = false; }
  });
})();
