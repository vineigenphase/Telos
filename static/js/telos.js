/* Telos — frontend utilities */

// ── Question mark rows ──────────────────────────────────────────────────────

let qRowCount = 0;

function addQRow(num, obtained, maxm, topic, topics) {
  qRowCount++;
  const idx = num || qRowCount;
  const container = document.getElementById('q-rows');

  const row = document.createElement('div');
  row.className = 'q-row';
  row.dataset.row = qRowCount;

  const topicOpts = (topics || [])
    .map(t => `<option value="${t}" ${t === topic ? 'selected' : ''}>${t}</option>`)
    .join('');

  row.innerHTML = `
    <input class="form-control" name="q_num[]"
           value="${idx}" placeholder="Q#" style="text-align:center;">
    <input class="form-control q-obtained" name="q_obtained[]" type="number"
           value="${obtained || ''}" placeholder="Got" step="0.5" min="0"
           oninput="recalcTotal()">
    <span class="q-sep" style="color:var(--muted); text-align:center;">/</span>
    <input class="form-control" name="q_max[]" type="number"
           value="${maxm || ''}" placeholder="Max" step="0.5" min="0"
           oninput="recalcTotal()">
    <span class="q-mark" aria-hidden="true"></span>
    <select class="form-control q-topic" name="q_topic[]">
      <option value="">Topic…</option>
      ${topicOpts}
    </select>
    <button type="button" class="btn btn-danger btn-sm"
            onclick="removeQRow(this)" title="Remove">×</button>
  `;
  container.appendChild(row);
  recalcTotal();
}

function removeQRow(btn) {
  btn.closest('.q-row').remove();
  renumberRows();
  recalcTotal();
}

function renumberRows() {
  document.querySelectorAll('.q-row').forEach((row, i) => {
    const numInput = row.querySelector('input[name="q_num[]"]');
    if (numInput && !isNaN(parseInt(numInput.value))) {
      numInput.value = i + 1;
    }
  });
  qRowCount = document.querySelectorAll('.q-row').length;
}

// The marked-script pattern, shared by every page that shows a marked row.
function markHTML(got, max) {
  if (isNaN(got) || isNaN(max) || max <= 0) return '';
  if (got >= max) {
    return '<svg class="mk-tick" width="22" height="18" viewBox="0 0 22 18" aria-hidden="true">' +
           '<path d="M2 10l6 6L20 2"/></svg>';
  }
  return '<span class="mk-part">' + (Math.round(got * 10) / 10) + '</span>';
}

function recalcTotal() {
  let total = 0, maxTotal = 0, hasAny = false;
  document.querySelectorAll('.q-obtained').forEach(inp => {
    const v = parseFloat(inp.value);
    if (!isNaN(v)) { total += v; hasAny = true; }
  });
  document.querySelectorAll('input[name="q_max[]"]').forEach(inp => {
    const v = parseFloat(inp.value);
    if (!isNaN(v)) maxTotal += v;
  });

  // Mark each row the way a teacher would: a drawn gold tick for full marks,
  // the score in rust ink for a partial one, nothing until both are typed.
  document.querySelectorAll('#q-rows .q-row').forEach(row => {
    const cell = row.querySelector('.q-mark');
    if (!cell) return;
    const got = parseFloat(row.querySelector('.q-obtained').value);
    const max = parseFloat(row.querySelector('input[name="q_max[]"]').value);
    const html = markHTML(got, max);
    if (cell.dataset.k !== html) { cell.innerHTML = html; cell.dataset.k = html; }  // redraw only on change
  });

  const scoreDisplay = document.getElementById('calc-score');
  const pctDisplay   = document.getElementById('calc-pct');
  const gradeDisplay = document.getElementById('calc-grade');

  if (scoreDisplay) scoreDisplay.textContent = hasAny ? total.toFixed(1) : '—';
  if (pctDisplay) {
    const pct = maxTotal > 0 ? (total / maxTotal * 100) : null;
    pctDisplay.textContent = pct !== null ? pct.toFixed(1) + '%' : '';
  }
  if (gradeDisplay && maxTotal > 0 && hasAny) {
    const pct = total / maxTotal * 100;
    const { label, color } = pctToGrade(pct);
    gradeDisplay.textContent = label;
    gradeDisplay.style.background = color + '22';
    gradeDisplay.style.color = color;
    gradeDisplay.style.border = `1px solid ${color}44`;
  }

  // Also sync hidden total input if present
  const hidden = document.getElementById('score_direct');
  if (hidden && hasAny) hidden.value = total.toFixed(1);
}

function pctToGrade(pct) {
  // Same scale as GRADE_COLOURS in app.py.
  if (pct >= 90) return { label: 'A*', color: '#E8C352' };
  if (pct >= 80) return { label: 'A',  color: '#CDB560' };
  if (pct >= 70) return { label: 'B',  color: '#8FA878' };
  if (pct >= 60) return { label: 'C',  color: '#A19F98' };
  if (pct >= 50) return { label: 'D',  color: '#D08F45' };
  return { label: 'E', color: '#D9806D' };
}

// ── Template-aware add form ─────────────────────────────────────────────────

function onBoardChange() {
  updateTopics();
}

function onSubjectChange() {
  updateTopics();
}

function onCodeChange() {
  const board   = document.getElementById('board')?.value;
  const subject = document.getElementById('subject')?.value;
  const code    = document.getElementById('paper_code')?.value;
  if (!board || !subject || !code) return;

  fetch(`/api/template-info?board=${encodeURIComponent(board)}&subject=${encodeURIComponent(subject)}&code=${encodeURIComponent(code)}`)
    .then(r => r.json())
    .then(data => {
      if (data.info) {
        const mx = document.getElementById('max_marks');
        if (mx && !mx.dataset.userEdited) mx.value = data.info.max_marks;
      }
      applyAssessment(data.info);
      window._currentTopics = data.topics || [];
      // Re-render any existing topic selects
      document.querySelectorAll('.q-topic').forEach(sel => {
        const cur = sel.value;
        sel.innerHTML = '<option value="">Topic…</option>' +
          (data.topics || []).map(t =>
            `<option value="${t}" ${t === cur ? 'selected' : ''}>${t}</option>`
          ).join('');
      });
    });
}

// Coursework and speaking are marked as a whole by a teacher — a student has
// one number and no question breakdown to give. For those the form asks for the
// component mark alone; every written paper keeps the per-question entry that
// feeds the topic heatmap.
const SINGLE_MARK_NOTE = {
  coursework: 'Marked as a whole, so there are no question marks to enter — ' +
              'put your total for the component below.',
  oral:       'A speaking exam is marked as a whole, so there are no question ' +
              'marks to enter — put your total for the component below.',
};

function applyAssessment(info) {
  const section = document.getElementById('q-section');
  if (!section) return;
  const kind      = (info && info.assessment) || 'exam';
  const single    = kind !== 'exam';
  const breakdown = document.getElementById('q-breakdown');
  const note      = document.getElementById('q-single-note');
  const addBtn    = document.getElementById('q-add-btn');
  const label     = document.getElementById('q-section-label');
  const direct    = document.getElementById('q-direct-label');

  if (breakdown) breakdown.hidden = single;
  if (addBtn)    addBtn.hidden    = single;
  if (note) {
    note.hidden = !single;
    if (single) note.textContent = SINGLE_MARK_NOTE[kind] || SINGLE_MARK_NOTE.coursework;
  }
  if (label)  label.textContent  = single ? 'Component Mark'
                                          : 'Question Marks — enter per question for the heatmap';
  if (direct) direct.textContent = single ? 'Mark awarded →' : 'or enter total score directly →';

  // A hidden breakdown must not also submit stale rows, and the running total
  // is computed from them — so clear it when switching to a single-mark
  // component rather than leaving invisible inputs to be posted.
  if (single) {
    document.querySelectorAll('#q-rows .q-row').forEach(r => r.remove());
    recalcTotal();
  }
}

function updateTopics() {
  window._currentTopics = [];
  onCodeChange();
}

// ── Mobile "More" sheet ─────────────────────────────────────────────────────

document.addEventListener('DOMContentLoaded', () => {
  const tab      = document.getElementById('more-tab');
  const sheet    = document.getElementById('more-sheet');
  const backdrop = document.getElementById('sheet-backdrop');
  if (!tab || !sheet || !backdrop) return;

  const isOpen = () => sheet.classList.contains('open');

  function open() {
    sheet.hidden = false; backdrop.hidden = false;
    requestAnimationFrame(() => { sheet.classList.add('open'); backdrop.classList.add('open'); });
    tab.setAttribute('aria-expanded', 'true');
  }

  function close() {
    sheet.classList.remove('open'); backdrop.classList.remove('open');
    tab.setAttribute('aria-expanded', 'false');
    setTimeout(() => { sheet.hidden = true; backdrop.hidden = true; }, 220);
  }

  tab.addEventListener('click', () => isOpen() ? close() : open());
  backdrop.addEventListener('click', close);
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && isOpen()) close(); });
});

// ── Tap-to-reveal tooltips ──────────────────────────────────────────────────
// Touch has no hover, so anything that only appeared on :hover was invisible
// on a phone. On touch devices a tap reveals it instead.

document.addEventListener('click', e => {
  if (!window.matchMedia('(hover: none)').matches) return;
  const el = e.target.closest('[data-tip]');
  document.querySelectorAll('[data-tip].tip-open').forEach(t => {
    if (t !== el) t.classList.remove('tip-open');
  });
  if (el) el.classList.add('tip-open');
});

// ── Flash auto-dismiss ──────────────────────────────────────────────────────

document.addEventListener('DOMContentLoaded', () => {
  setTimeout(() => {
    document.querySelectorAll('.flash').forEach(el => {
      el.style.transition = 'opacity 0.4s';
      el.style.opacity = '0';
      setTimeout(() => el.remove(), 400);
    });
  }, 4000);
});

// ── PWA: service worker + update toast ──────────────────────────────────────
// See TELOS_V2_ADDENDUM.md Phase 2.5b. The service worker self-activates
// (skipWaiting/clients.claim) so a deploy always reaches an already-open tab
// within one refresh, but we never reload out from under the student —
// 'controllerchange' just surfaces a toast they can tap when ready.

if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => {});
  });

  let refreshing = false;
  navigator.serviceWorker.addEventListener('controllerchange', () => {
    if (refreshing) return;
    const toast = document.getElementById('pwa-update-toast');
    const btn = document.getElementById('pwa-update-btn');
    if (!toast || !btn) return;
    toast.hidden = false;
    btn.addEventListener('click', () => {
      refreshing = true;
      location.reload();
    }, { once: true });
  });
}

// ── PWA: install prompt ──────────────────────────────────────────────────────
// Rules from Phase 2.5c: never on desktop, never on the first session, at
// most once per 14 days, dismissible and remembered. Good trigger: right
// after the third paper, once they've seen the value.
(function () {
  const FIRST_SEEN_KEY = 'telos_pwa_first_seen';
  const DISMISS_KEY = 'telos_pwa_dismissed_at';
  const DAY = 24 * 60 * 60 * 1000;

  function isStandalone() {
    return window.matchMedia('(display-mode: standalone)').matches
      || window.navigator.standalone === true;
  }
  function isMobile() {
    return window.matchMedia('(pointer: coarse)').matches;
  }
  function isIOS() {
    return /iphone|ipad|ipod/i.test(navigator.userAgent) && !window.MSStream;
  }
  function isSafari() {
    return /^((?!chrome|android|crios|fxios).)*safari/i.test(navigator.userAgent);
  }

  function eligible() {
    if (isStandalone() || !isMobile()) return false;
    if ((Number(document.body.dataset.papersCount) || 0) < 3) return false;

    const firstSeen = localStorage.getItem(FIRST_SEEN_KEY);
    if (!firstSeen) {
      localStorage.setItem(FIRST_SEEN_KEY, String(Date.now()));
      return false;                        // never on the first session
    }
    if (Date.now() - Number(firstSeen) < DAY) return false;

    const dismissed = localStorage.getItem(DISMISS_KEY);
    if (dismissed && Date.now() - Number(dismissed) < 14 * DAY) return false;

    return true;
  }

  let deferredPrompt = null;
  window.addEventListener('beforeinstallprompt', e => {
    e.preventDefault();
    deferredPrompt = e;
    showBanner();
  });

  function dismiss(banner) {
    banner.hidden = true;
    localStorage.setItem(DISMISS_KEY, String(Date.now()));
  }

  function showBanner() {
    if (!eligible()) return;
    const banner = document.getElementById('pwa-install-banner');
    const sub = document.getElementById('pwa-banner-sub');
    const btn = document.getElementById('pwa-install-btn');
    const closeBtn = document.getElementById('pwa-install-dismiss');
    if (!banner || !sub || !btn) return;

    if (isIOS() && isSafari()) {
      sub.textContent = 'Tap Share, then "Add to Home Screen"';
      btn.textContent = 'Show me';
      btn.addEventListener('click', () => {
        document.getElementById('pwa-ios-help').hidden = false;
      }, { once: true });
    } else if (deferredPrompt) {
      sub.textContent = 'Quick access, works offline.';
      btn.textContent = 'Add';
      btn.addEventListener('click', () => {
        banner.hidden = true;
        deferredPrompt.prompt();
        deferredPrompt = null;
      }, { once: true });
    } else {
      return;                              // Android before the browser event fires
    }

    banner.hidden = false;
    closeBtn?.addEventListener('click', () => dismiss(banner), { once: true });
  }

  document.addEventListener('DOMContentLoaded', () => {
    // iOS Safari never fires beforeinstallprompt, so it's checked directly.
    if (isIOS() && isSafari()) showBanner();
  });
})();

// ── Page loader ─────────────────────────────────────────────────────────────
//
// Telos is server-rendered: every click is a full document navigation, so the
// browser gives no feedback between the click and the next paint. Warm that is
// ~250ms of nothing; after Neon has scaled to zero the first request is far
// worse. Nothing here was janky before — there was simply no feedback at all,
// which is what "laggy" usually turns out to mean.
//
// The delay is the important part. Showing a loader instantly on every click
// makes fast pages feel worse, because the eye catches a flash it cannot read.
// Below this threshold the navigation already feels immediate and the loader
// never appears at all.
const LOADER_DELAY = 180;

(function () {
  const tpl = document.getElementById('loader-tpl');
  if (!tpl || !tpl.content) return;

  let timer = null;
  let el = null;

  // Built on first use rather than shipped in the document — see the comment
  // on the macro in _icons.html. If this never runs, nothing is on screen.
  function mount() {
    if (el) return el;
    el = tpl.content.firstElementChild.cloneNode(true);
    document.body.appendChild(el);
    return el;
  }

  function show() {
    const node = mount();
    // Force a style resolution between insert and class change, or the browser
    // coalesces the two and the fade-in never runs.
    void node.offsetWidth;
    node.classList.add('on');
  }

  function arm() {
    clearTimeout(timer);
    timer = setTimeout(show, LOADER_DELAY);
  }

  function disarm() {
    clearTimeout(timer);
    if (el) el.classList.remove('on');
  }

  document.addEventListener('click', e => {
    // Only navigations that actually replace this document. A new tab, a
    // download, an anchor jump or a modified click all leave this page on
    // screen, and covering a page that is staying put would strand it.
    if (e.defaultPrevented || e.button !== 0) return;
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;

    const a = e.target.closest('a');
    if (!a || !a.href) return;
    if (a.target && a.target !== '_self') return;
    if (a.hasAttribute('download')) return;
    if (a.origin !== location.origin) return;

    const href = a.getAttribute('href') || '';
    if (href.startsWith('#') || href.startsWith('mailto:') || href.startsWith('tel:')) return;
    if (a.pathname === location.pathname && a.search === location.search && a.hash) return;

    arm();
  });

  document.addEventListener('submit', e => {
    if (!e.defaultPrevented) arm();
  });

  // Back/forward out of the bfcache restores this page exactly as it was,
  // loader included. Without this the user returns to a permanently charging
  // screen — the classic bug with any loader shown on the way out.
  window.addEventListener('pageshow', disarm);
  window.addEventListener('pagehide', disarm);
})();

// ── Prefetch on touch ───────────────────────────────────────────────────────
//
// Telos is server-rendered, so every click is a full document navigation and
// the browser cannot start until the click completes. A finger is down on a
// link for roughly 100ms before it lifts, and the server answers in about
// 200ms — so fetching at pointerdown means the response is usually already in
// hand when the navigation begins.
//
// The service worker stores it under the URL and the navigation finds it
// there. This is not caching stale content: the copy is a few hundred
// milliseconds old and was fetched because the user was already reaching for
// it. Authenticated pages are sent no-store, so the HTTP cache would refuse
// to hold this and the worker is the only place it can live.
//
// NOTHING WITH SIDE EFFECTS IS EVER PREFETCHED. /logout answers GET as well as
// POST, so prefetching it would sign the user out as they reached for a link.
// The list mirrors the worker's own never-cache prefixes.
const NO_PREFETCH = ['/logout', '/admin', '/subscription', '/stripe'];
const prefetched = new Set();

function prefetch(url) {
  if (prefetched.has(url) || prefetched.size > 40) return;
  prefetched.add(url);
  fetch(url, {
    credentials: 'same-origin',
    headers: { 'X-Telos-Prefetch': '1' },
  }).catch(() => { prefetched.delete(url); });
}

document.addEventListener('pointerdown', e => {
  if (e.button !== undefined && e.button !== 0) return;
  const a = e.target.closest('a');
  if (!a || !a.href || a.target && a.target !== '_self') return;
  if (a.hasAttribute('download') || a.origin !== location.origin) return;

  const href = a.getAttribute('href') || '';
  if (href.startsWith('#') || href.startsWith('mailto:') || href.startsWith('tel:')) return;
  if (a.pathname === location.pathname && a.search === location.search) return;
  if (NO_PREFETCH.some(p => a.pathname.startsWith(p))) return;

  prefetch(a.href);
}, { passive: true });

// A page that has just been changed by a form must not be served from a copy
// taken before the change. Clearing the prefetch record is enough — the worker
// only serves a cached navigation when the network is too slow to answer, and
// a stale prefetch is the one way it could hand back something genuinely wrong.
document.addEventListener('submit', () => { prefetched.clear(); });

// ── Sign-out clears the offline cache ───────────────────────────────────────
//
// The service worker serves a cached page when the network is slow, not only
// when it is down. That is what makes a cold open instant, and it is also why
// signing out has to take the cached pages with it — otherwise the next person
// to open the app on this device could be handed the previous account's
// dashboard while the login redirect is still in flight.
//
// Sign-out is a POST form, not a link, so this listens for the submit. The
// route also answers GET, which is why the worker refuses to cache that path
// as well — belt and braces for a typed URL or an old bookmark.
//
// Best-effort on purpose: the submit is never blocked. If the message does not
// land, the server has still ended the session and the cached page is a dead
// copy that any interaction bounces off.
document.addEventListener('submit', e => {
  const form = e.target;
  if (!form || !form.action) return;
  let path;
  try {
    path = new URL(form.action, location.origin).pathname;
  } catch (_err) {
    return;
  }
  if (path !== '/logout') return;
  navigator.serviceWorker?.controller?.postMessage({ type: 'telos-signout' });
});

// ── Subject picker ──────────────────────────────────────────────────────────
//
// Two purely visual jobs: reflect a ticked checkbox on its label, and dim the
// module list of a subject that is not selected. Neither is load-bearing — the
// server decides what a valid selection is, and ignores modules belonging to an
// unticked qualification — so if this never runs the picker still works, it
// just looks flatter.
(function () {
  var grid = document.querySelector('.pick-grid');
  if (!grid) return;

  function sync() {
    grid.querySelectorAll('.pick-option').forEach(function (label) {
      var box = label.querySelector('input[name="qualification"]');
      if (!box) return;
      label.classList.toggle('on', box.checked);
      var modules = grid.querySelector('.pick-modules[data-for="' + box.value + '"]');
      if (modules) modules.classList.toggle('on', box.checked);
    });
    grid.querySelectorAll('.pick-module').forEach(function (label) {
      var box = label.querySelector('input[name="paper"]');
      if (box) label.classList.toggle('on', box.checked);
    });
  }

  grid.addEventListener('change', sync);
  sync();

  // Search: every typed word must appear in the option's subject, level or
  // board. Spaces and punctuation are ignored ("a level" = "A-Level"), and a
  // few shorthands students actually type are widened.
  var input = document.getElementById('pick-search');
  if (!input) return;
  var none = document.getElementById('pick-nomatch');
  var ALIAS = { maths: 'math', mathematics: 'math', cs: 'computer', compsci: 'computer',
                further: 'further', bio: 'bio', chem: 'chem', phys: 'phys', econ: 'econ' };
  function norm(t) { return String(t).toLowerCase().replace(/[^a-z0-9*]/g, ''); }
  var options = Array.prototype.slice.call(grid.querySelectorAll('.pick-option'));
  options.forEach(function (o) { o._hay = norm(o.dataset.q || o.textContent); });

  function filter() {
    var terms = input.value.split(/\s+/).map(norm).filter(Boolean)
      .map(function (t) { return ALIAS[t] || t; });
    var shownS = {}, shownL = {}, count = 0;
    options.forEach(function (o) {
      var ok = terms.every(function (t) { return o._hay.indexOf(t) > -1; });
      o.hidden = !ok;
      var box = o.querySelector('input[name="qualification"]');
      var mods = box && grid.querySelector('.pick-modules[data-for="' + box.value + '"]');
      if (mods) mods.hidden = !ok;
      if (ok) { count++; shownS[o.dataset.s] = 1; shownL[o.dataset.s + '|' + o.dataset.l] = 1; }
    });
    grid.querySelectorAll('.pick-subject').forEach(function (h) { h.hidden = !shownS[h.dataset.s]; });
    grid.querySelectorAll('.pick-level-head').forEach(function (h) {
      h.hidden = !shownL[h.dataset.s + '|' + h.dataset.l];
    });
    if (none) {
      none.hidden = count > 0;
      none.textContent = count ? '' : 'No subjects match "' + input.value.trim() + '". Try the subject name or the board.';
    }
  }
  input.addEventListener('input', filter);
  // Enter would submit the whole form from a search box; keep it a filter.
  input.addEventListener('keydown', function (e) { if (e.key === 'Enter') e.preventDefault(); });
})();

// ── Pages that must not come back stale from the back button ────────────────
//
// The back/forward cache restores a page exactly as it was — same DOM, no
// network, and the service worker never consulted. That is the right default
// for reading, and wrong for any page that shows what you own: buy a paper,
// download it, press back, and the restored page still says "Buy £1.00"
// against something already paid for. It reads as the payment having failed.
//
// So those pages opt in, with data-revalidate, and reload when they are
// restored. `persisted` is the documented signal and is enough on Chrome and
// Safari; the navigation type is checked as well because a back navigation
// served from the HTTP cache is the same problem without the same flag.
(function () {
  if (!document.querySelector('[data-revalidate]')) return;

  window.addEventListener('pageshow', function (e) {
    var nav = null;
    try {
      nav = (performance.getEntriesByType('navigation') || [])[0];
    } catch (err) { /* unsupported; persisted alone will have to do */ }
    if (e.persisted || (nav && nav.type === 'back_forward')) {
      window.location.reload();
    }
  });
})();

// ── Light mode ──────────────────────────────────────────────────────────────
// data-theme="light" on <html>, remembered in localStorage. The inline script
// in each <head> applies it before paint; this keeps every switch on the page
// in step and updates the browser chrome colour.
(function () {
  var root = document.documentElement;
  var meta = document.querySelector('meta[name="theme-color"]');
  function isLight() { return root.getAttribute('data-theme') === 'light'; }
  function sync() {
    document.querySelectorAll('[data-theme-toggle]').forEach(function (b) {
      b.setAttribute('aria-checked', String(isLight()));
    });
    if (meta) meta.setAttribute('content', isLight() ? '#FFFFFF' : '#0F0F11');
  }
  function set(light) {
    if (light) root.setAttribute('data-theme', 'light');
    else root.removeAttribute('data-theme');
    try { localStorage.setItem('telos-theme', light ? 'light' : 'dark'); } catch (e) {}
    sync();
  }
  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('[data-theme-toggle]');
    if (b) set(!isLight());
  });
  sync();
})();
