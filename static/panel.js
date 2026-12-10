'use strict';
/* The tray's panel (tray.pyw shows this page in a window beside the clock). Its first tab drives the
   meeting recorder (meeting.py) through the tray's js_api; its second the workday recorder, exactly as
   the tray's menu does. The app's own routes (config, segments, upload) are reached directly: the page
   is served by the app. */

const ICON = {
  record: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="6" fill="currentColor"/></svg>',
  stop: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="6" y="6" width="12" height="12" rx="2.5" fill="currentColor"/></svg>',
  pause: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="7" y="5.5" width="3.6" height="13" rx="1.2" fill="currentColor"/><rect x="13.4" y="5.5" width="3.6" height="13" rx="1.2" fill="currentColor"/></svg>',
  play: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13l11-6.5z" fill="currentColor"/></svg>',
  spinner: '<svg viewBox="0 0 24 24" aria-hidden="true" class="spin"><path d="M12 3a9 9 0 1 0 9 9" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>',
  close: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>',
  mic: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>',
  volume: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9.5h3.5L12 6v12l-4.5-3.5H4z" fill="currentColor"/><path d="M15.5 9.2a4 4 0 0 1 0 5.6" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>',
  chevron: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m7 10 5 5 5-5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  check: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  folder: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 7.5A1.5 1.5 0 0 1 4.5 6h4l2 2h7A1.5 1.5 0 0 1 19 9.5v8A1.5 1.5 0 0 1 17.5 19h-13A1.5 1.5 0 0 1 3 17.5z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/></svg>',
  update: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v10m0 0-4-4m4 4 4-4M5 15.5V18a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-2.5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
};
const BARS = 16;
const ROW_BARS = 8;  // the narrow meter beside a source: 16 bars there were a pixel wide each and read as a broken line
const SILENT_AFTER_S = 12;   // a source with nothing on it this long while recording is reported (as in the page)
const POLL_MS = 250;
const METER_MS = 60;
const LINES_EVERY_MS = 2000;
const LIVE = ['starting', 'recording', 'paused', 'stopping', 'closing'];
// every recording opens on these (the page's rule); mic_name null is the sound device's own microphone,
// and a microphone picked for one recording goes back to it when that recording ends (owner, 2026-12-03)
const DEFAULTS = { mode: 'screen', mic: true, system: true, mic_name: null };

const $ = id => document.getElementById(id);
function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
    else if (k === 'html') n.innerHTML = v;
    else n.setAttribute(k, v === true ? '' : v);
  }
  for (const k of kids.flat()) if (k != null && k !== false) n.append(k);
  return n;
}
function button(label, onclick, { cls = '', icon = null, iconAfter = null, tip = null, blocked = false } = {}) {
  const b = el('button', { type: 'button', class: `btn ${cls}`.trim(), title: tip, 'aria-disabled': blocked ? 'true' : null });
  if (icon) b.insertAdjacentHTML('beforeend', ICON[icon]);
  b.append(el('span', {}, label));
  if (iconAfter) b.insertAdjacentHTML('beforeend', ICON[iconAfter]);
  b.addEventListener('click', onclick);
  return b;
}
const api = () => window.pywebview && window.pywebview.api;
const clock = s => {
  s = Math.max(0, Math.floor(s || 0));
  const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, sec = String(s % 60).padStart(2, '0');
  return h ? `${h}:${String(m).padStart(2, '0')}:${sec}` : `${m}:${sec}`;
};
const size = b => b >= 1e9 ? `${(b / 1e9).toFixed(2)} GB` : b >= 1e6 ? `${(b / 1e6).toFixed(1)} MB` : `${Math.round((b || 0) / 1e3)} kB`;
const langNames = new Intl.DisplayNames(['en'], { type: 'language' });
const langName = code => { try { return langNames.of(code); } catch { return code; } };

let toastTimer = null;
function toast(text, error = false) {
  const t = $('toast');
  t.textContent = text;
  t.classList.toggle('error', error);
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.textContent = ''; }, 6000);
}

// ---------------------------------------------------------------------------------------------
// state
// ---------------------------------------------------------------------------------------------
let config = null, devices = null, prefs = {}, tray = null;
const ui = {
  shown: true, editing: false, starting: false, stopping: false, note: '', noteBad: false,
  lines: [], linesFor: null, linesAt: 0, what: false,
  lastState: null,
};
const choice = { ...DEFAULTS };  // this recording's mode and sources: back to DEFAULTS when it ends

function savePrefs() {
  const a = api();
  if (a) a.save_prefs(prefs);
}

function mainScreen() {
  const s = (devices?.screens || []).find(x => x.main) || devices?.screens?.[0];
  return s ? { kind: 'monitor', idx: s.idx } : { kind: 'monitor', idx: 0 };
}
function targetLabel(t) {
  if (!t) return 'Main screen';
  if (t.kind === 'window') {
    const w = (devices?.windows || []).find(x => x.hwnd === t.hwnd);
    const [title, what] = w ? [w.title, w.kind] : [t.title || 'A window', t.what];
    return what ? `${title} (${what})` : title;  // what it is goes with it: a title alone does not say
  }
  const s = (devices?.screens || []).find(x => x.idx === t.idx);
  return s ? s.label : 'Main screen';
}
function targetValid(t) {
  if (!t || !devices) return false;
  return t.kind === 'window' ? devices.windows.some(w => w.hwnd === t.hwnd) : devices.screens.some(s => s.idx === t.idx);
}
// one choice, made in Windows: the playback device selected there gives the sound and its own microphone,
// unless a microphone was picked for this recording
const micPicked = () => (devices?.mics || []).some(m => m.name === choice.mic_name) ? choice.mic_name : null;
const micName = () => micPicked() || devices?.mic || 'No microphone found';
// a meeting is always transcribed with the best model (the owner's call, 2026-12-02): no choice is offered
const bestModel = () => config.models[0].id;

function cfgNow() {
  const both = choice.mic && choice.system;
  return {
    mode: choice.mode, mic: choice.mic, system: choice.system,
    mic_name: micPicked(),
    target: targetValid(prefs.target) ? prefs.target : mainScreen(),
    live_transcribe: prefs.live_transcribe !== false,
    language: prefs.language, model: bestModel(),
    speakers: both ? 'auto' : (prefs.speakers || 'auto'),
    split_mic: both && !!prefs.split_mic, split_far: both && !!prefs.split_far,
  };
}

// ---------------------------------------------------------------------------------------------
// the meeting tab
// ---------------------------------------------------------------------------------------------
function meterRow(key, label, sub, on, { recording, levels }) {
  const lv = levels?.[key];
  const bars = el('span', { class: 'level-bars', 'aria-hidden': 'true' });
  for (let i = 0; i < ROW_BARS; i++) bars.append(el('i'));
  const box = el('input', { type: 'checkbox', 'aria-label': label });
  box.checked = on;
  box.addEventListener('click', e => {
    if (recording) {
      e.preventDefault();
      say('Stop the recording to change the sources.');
      return;
    }
    if (on && !(key === 'mic' ? choice.system : choice.mic)) {  // the last source on stays on
      e.preventDefault();
      say(`One source has to stay on: turn the other on first.`);
      return;
    }
    choice[key === 'mic' ? 'mic' : 'system'] = box.checked;
    listenNow();
    render();
  });
  const row = el('div', { class: `p-source${on ? '' : ' off'}`, 'data-meter': key, 'data-sub': sub },
    box,
    el('span', { class: 'p-source-name' }, label),
    bars,
    el('span', { class: 'p-source-sub' }, sub),
    el('span', { class: 'p-source-warn' }));
  paintRow(row, lv, recording);
  return row;
}

function paintBars(row, lv) {
  const bands = lv?.bands || [];
  const per = BARS / ROW_BARS;  // each bar shows the loudest of the bands it stands for
  row.querySelectorAll('.level-bars i').forEach((b, i) => {
    const v = Math.max(0, ...bands.slice(i * per, (i + 1) * per));
    b.style.height = `${Math.max(10, Math.round(v * 100))}%`;
  });
}

function paintRow(row, lv, recording) {
  paintBars(row, lv);
  const elapsed = tray?.meeting?.elapsed || 0;
  const silent = recording && lv && !lv.heard && elapsed > SILENT_AFTER_S;
  row.classList.toggle('silent', !!silent);
  // every output is recorded, so this computer's silence is the meeting's own: its sound is off
  row.querySelector('.p-source-warn').textContent = !silent ? ''
    : row.dataset.meter === 'sys' ? 'nothing heard yet · is the meeting’s sound muted?' : 'nothing heard yet';
  // the device actually open: Windows' choice can change under an open panel, and the sound follows it;
  // another output named beside it while it carries sound too (a meeting app playing to its own device)
  const sub = row.querySelector('.p-source-sub');
  const now = lv?.name ? [lv.name, ...(lv.also || [])].join(' + ') : row.dataset.sub;
  if (sub.textContent !== now) sub.textContent = now;
  if (lv?.name && lv.name !== row.dataset.sub) refreshDevices();
}

function sourcesBlock(recording, levels) {
  return el('div', { class: 'p-sources' },
    meterRow('mic', 'Microphone', micName(), choice.mic, { recording, levels }),
    meterRow('sys', 'Computer sound', devices?.speaker || 'where Windows plays its sound', choice.system, { recording, levels }));
}

function summary() {
  const c = cfgNow();
  const first = (choice.mode === 'screen' ? `Screen + audio · ${targetLabel(c.target)}` : 'Audio only')
    + (c.mic_name ? ` · ${c.mic_name}` : '');
  const second = c.live_transcribe
    ? `Transcribed as it records · ${langName(c.language)}`
    : 'Not transcribed while recording';
  return el('div', { class: 'p-summary p-fold' },
    el('div', { class: 'p-summary-text' }, el('span', {}, first), el('span', {}, second)),
    button('Change', () => openSettings(true), { cls: 'ghost' }));
}

function seg(label, options, value, onpick) {
  return el('div', { class: 'seg', role: 'group', 'aria-label': label },
    options.map(([v, text]) => {
      const b = el('button', { type: 'button', class: 'seg-btn', 'aria-pressed': String(v === value) }, text);
      b.addEventListener('click', () => onpick(v));
      return b;
    }));
}

/* A list opens the app's own panel, never the browser's (design-forms.md): the same font, colours and
   keys everywhere. groups: [[title|null, [[value, text, short?, sub?], ...]], ...]; a long list gets a
   search box. `short` is what the closed control shows, `sub` a small line under the item saying what it is. */
const SEARCH_FROM = 20;
const fold = t => t.toLocaleLowerCase('en').normalize('NFD').replace(/[\u0300-\u036f]/g, '');
let openList = null;
function closeList(refocus = true) {
  if (!openList) return;
  const { menu, trigger } = openList;
  openList = null;
  menu.remove();
  trigger.setAttribute('aria-expanded', 'false');
  if (refocus) trigger.focus();
  reportShape();
}
function pick(label, groups, value, onpick) {
  const all = groups.flatMap(([, opts]) => opts);
  const now = all.find(([v]) => v === value);
  const trigger = el('button', { type: 'button', class: 'field p-pick', 'aria-haspopup': 'listbox',
    'aria-expanded': 'false', 'aria-label': label, 'data-keep': `pick:${label}` },
    el('span', { class: 'p-pick-text' }, now ? (now[2] || now[1]) : 'Choose'));
  trigger.insertAdjacentHTML('beforeend', ICON.chevron);
  const open = (typed = '') => {
    if (openList) closeList(false);
    const long = all.length >= SEARCH_FROM;
    const menu = el('div', { class: 'menu p-pick-menu', role: 'listbox', 'aria-label': label });
    const find = long ? el('input', { class: 'menu-field', type: 'search', placeholder: 'Search', 'aria-label': `Search ${label}` }) : null;
    const list = el('div', { class: 'p-pick-list' });
    let items = [], at = 0;
    const draw = () => {
      const q = find ? fold(find.value.trim()) : '';
      list.replaceChildren();
      items = [];
      const rank = t => { const f = fold(t); return f.startsWith(q) ? 0 : f.split(/[\s(]+/).some(w => w.startsWith(q)) ? 1 : 2; };
      const shown = q
        ? [[null, all.filter(([, t]) => fold(t).includes(q)).sort((a, b) => rank(a[1]) - rank(b[1]))]]
        : groups;
      for (const [title, opts] of shown) {
        if (!opts.length) continue;
        if (title) list.append(el('div', { class: 'menu-title' }, title));
        for (const [v, t, , sub] of opts) {
          const it = el('button', { type: 'button', class: 'menu-item', role: 'option', 'aria-selected': String(v === value), tabindex: '-1' },
            el('span', { class: 'p-pick-item' }, t, sub ? el('span', { class: 'p-pick-sub' }, sub) : null));
          if (v === value) it.insertAdjacentHTML('beforeend', `<span class="menu-check">${ICON.check}</span>`);
          it.addEventListener('click', () => { closeList(); if (v !== value) onpick(v); });
          it.addEventListener('mousemove', () => mark(items.indexOf(it)));
          list.append(it);
          items.push(it);
        }
      }
      if (!items.length) list.append(el('div', { class: 'p-pick-none' }, `No match for “${find.value.trim()}”`));
      mark(q ? 0 : Math.max(0, items.findIndex(i => i.getAttribute('aria-selected') === 'true')));
    };
    const mark = i => {
      items.forEach((x, k) => x.classList.toggle('on', k === i));
      at = i;
      items[i]?.scrollIntoView({ block: 'nearest' });
    };
    menu.addEventListener('keydown', e => {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        if (items.length) mark((at + (e.key === 'ArrowDown' ? 1 : items.length - 1)) % items.length);
      } else if (e.key === 'Enter') {
        e.preventDefault();
        items[at]?.click();
      } else if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();  // closes the list, not the panel
        closeList();
      } else if (!find && e.key.length === 1) {  // a short list jumps to the option a letter starts
        const k = items.findIndex(x => fold(x.textContent).startsWith(fold(e.key)));
        if (k >= 0) mark(k);
      }
    });
    if (find) { find.addEventListener('input', draw); menu.append(find); find.value = typed; }
    menu.append(list);
    document.body.append(menu);
    openList = { menu, trigger };
    trigger.setAttribute('aria-expanded', 'true');
    draw();
    place(menu, trigger);
    reportShape();
    (find || menu).focus();
    if (!find) menu.tabIndex = -1, menu.focus();
  };
  trigger.addEventListener('click', () => (openList?.trigger === trigger ? closeList() : open()));
  trigger.addEventListener('keydown', e => {
    if (['ArrowDown', 'ArrowUp', 'Enter', ' '].includes(e.key)) { e.preventDefault(); open(); }
    else if (e.key.length === 1 && all.length >= SEARCH_FROM) { e.preventDefault(); open(e.key); }
  });
  return trigger;
}
/** Below the field when it fits, above when there is more room there; never off the window. */
function place(menu, trigger) {
  const r = trigger.getBoundingClientRect(), gap = 6, edge = 8;
  const below = innerHeight - r.bottom - gap - edge, above = r.top - gap - edge;
  const want = menu.scrollHeight;
  const down = want <= below || below >= above;
  const room = Math.max(120, down ? below : above);
  menu.style.maxHeight = `${room}px`;
  menu.style.width = `${Math.max(r.width, 200)}px`;
  menu.style.left = `${Math.min(r.left, innerWidth - Math.max(r.width, 200) - edge)}px`;
  menu.style.top = down ? `${r.bottom + gap}px` : `${Math.max(edge, r.top - gap - Math.min(want, room))}px`;
}
document.addEventListener('pointerdown', e => {
  if (openList && !openList.menu.contains(e.target) && !openList.trigger.contains(e.target)) closeList(false);
});

function languagePick(value, onpick) {
  const quick = config.quickLanguages;
  const rest = config.languages.filter(c => !quick.includes(c)).sort((a, b) => langName(a).localeCompare(langName(b)));
  return pick('Language', [['Common', quick.map(c => [c, langName(c)])], ['All languages', rest.map(c => [c, langName(c)])]],
    value, onpick);
}
// one line: the label on the left, its control on the right
const row = (label, control) => el('div', { class: 'p-row' }, el('span', { class: 'p-row-label' }, label), control);

function captureRow(groups, c) {
  const r = row('Capture', pick('What to capture', groups,
    c.target.kind === 'window' ? `w:${c.target.hwnd}` : `m:${c.target.idx}`, v => {
      const [k, n] = v.split(':');
      const w = devices.windows.find(x => x.hwnd === Number(n));
      prefs.target = k === 'w' ? { kind: 'window', hwnd: Number(n), title: w?.title, what: w?.kind } : { kind: 'monitor', idx: Number(n) };
      savePrefs();
      api()?.highlight(prefs.target);  // what was picked comes forward, framed for a moment
      render();
    }));
  r.dataset.row = 'capture';
  return r;
}

/* Audio only takes the Capture row away and Screen + audio brings it back, in place: the row closes
   (fading, its height and the gap above it going to nothing) or grows open, and the rows under it glide
   (owner, 2026-12-05; design.md, "What opens, appears, leaves or moves is animated"). Swapped in one
   frame it read as another screen. The window holds the taller of the two heights meanwhile, as the
   settings' fold does, and is sized again after. */
const ROW_OPEN_MS = 200, ROW_SHUT_MS = 150;
function switchMode(v) {
  if (v === choice.mode) return;
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const gone = { height: '0px', opacity: 0, marginTop: '-.6rem' };
  const cap = document.querySelector('[data-row="capture"]');
  if (v === 'audio' && cap && !still) {
    for (const b of cap.parentElement.querySelectorAll('.seg[aria-label="Record"] .seg-btn')) {
      b.setAttribute('aria-pressed', String(b.textContent === 'Audio only'));  // the press shows at once
    }
    foldHeight = $('panel').offsetHeight;
    fit();
    cap.style.overflow = 'hidden';
    cap.animate([{ height: `${cap.offsetHeight}px`, opacity: 1, marginTop: '0px' }, gone],
      { duration: ROW_SHUT_MS, easing: FOLD_EASE, fill: 'forwards' }).finished.then(() => {
      choice.mode = v;
      render();
      foldHeight = null;
      fit();
    });
    return;
  }
  choice.mode = v;
  render();
  const now = document.querySelector('[data-row="capture"]');
  if (!now || still) return;
  foldHeight = $('panel').offsetHeight;
  fit();
  now.style.overflow = 'hidden';
  now.animate([gone, { height: `${now.offsetHeight}px`, opacity: 1, marginTop: '0px' }],
    { duration: ROW_OPEN_MS, easing: FOLD_EASE }).finished.then(() => {
    now.style.overflow = '';
    foldHeight = null;
    fit();
  });
}

function settings() {
  const c = cfgNow();
  const rows = [];
  rows.push(row('Record', seg('Record', [['screen', 'Screen + audio'], ['audio', 'Audio only']], choice.mode,
    switchMode)));
  if (choice.mode === 'screen') {
    const groups = [['Screens', devices.screens.map(x => [`m:${x.idx}`, x.label])]];
    if (devices.windows.length) groups.push(['One window', devices.windows.map(w => [`w:${w.hwnd}`, w.title, null, w.kind])]);
    rows.push(captureRow(groups, c));
  }
  if (devices.mics.length > 1) {
    const opts = [['', `Same device as the sound (${devices.mic || 'none'})`, 'Same device as the sound'],
      ...devices.mics.map(x => [x.name, x.name])];
    rows.push(row('Microphone', pick('Microphone', [[null, opts]], micPicked() || '', v => {
      choice.mic_name = v || null;  // this recording only
      listenNow();
      render();
    })));
  }
  if (c.live_transcribe) {  // switched on in the record button itself
    rows.push(row('Language', languagePick(c.language, v => { prefs.language = v; savePrefs(); render(); })));
    if (choice.mic && choice.system) {
      const box = (key, text) => {
        const b = el('input', { type: 'checkbox' });
        b.checked = !!prefs[key];
        b.addEventListener('change', () => { prefs[key] = b.checked; savePrefs(); });
        return el('label', { class: 'check' }, b, el('span', {}, text));
      };
      rows.push(el('div', { class: 'field-row' }, el('div', { class: 'caption' }, 'Speaker Labels'),
        el('div', { class: 'checks' }, box('split_mic', 'More than one person on my side'),
          box('split_far', 'More than one person on the other side'))));
    } else {
      rows.push(el('div', { class: 'field-row' }, el('div', { class: 'caption' }, 'How many people are speaking?'),
        seg('How many people are speaking?', config.speakers.map(s => [s.id, s.label]), c.speakers,
          v => { prefs.speakers = v; savePrefs(); render(); })));
    }
  }
  rows.push(button('Done', () => openSettings(false), { cls: 'p-main-btn' }));
  return el('div', { class: 'p-settings p-fold' }, rows);
}

function meetingIdle(levels) {
  const parts = [];
  parts.push(ui.editing || !prefs.configured ? settings() : summary());
  parts.push(sourcesBlock(false, levels));
  // one shell: the action, and beside it inside the same shape the choice it starts with (owner, 2026-12-03)
  const live = el('input', { type: 'checkbox' });
  live.checked = prefs.live_transcribe !== false;
  live.disabled = ui.starting;
  live.addEventListener('change', () => { prefs.live_transcribe = live.checked; savePrefs(); render(); });
  parts.push(el('div', { class: 'p-rec' },
    button(ui.starting ? 'Starting…' : 'Record Meeting', startMeeting,
      { cls: 'primary p-rec-go', icon: ui.starting ? null : 'record', iconAfter: ui.starting ? 'spinner' : null,
        blocked: ui.starting }),
    el('label', { class: 'p-rec-opt' }, live, el('span', {}, 'Transcribe live'))));
  parts.push(el('div', { class: `p-note${ui.noteBad ? ' bad' : ''}`, role: ui.noteBad ? 'alert' : 'status' }, ui.note));
  return parts;
}

function meetingLive(m, levels) {
  const held = m.state === 'paused';
  const word = { starting: 'Starting', recording: 'Recording', paused: 'Paused', stopping: 'Saving', closing: 'Saving' }[m.state];
  const parts = [
    el('div', { class: `p-live${held ? ' held' : ''}${m.state === 'stopping' || m.state === 'closing' ? ' saving' : ''}` },
      el('span', {}, word),
      el('span', { class: 'rec-clock' }, clock(m.elapsed))),
    el('div', { class: `p-what${m.broken ? ' bad' : ''}` },
      m.broken ? m.why : m.id ? `Kept in the app as it goes · ${size(m.sent)}` : 'Opening it in the app…'),
    sourcesBlock(true, m.levels || levels),
  ];
  if (m.live_transcribe) parts.push(el('div', { class: 'p-lines', 'aria-live': 'polite' }, ui.lines.map(t => el('p', {}, t))));
  const saving = m.state === 'stopping' || m.state === 'closing' || ui.stopping;
  parts.push(el('div', { class: 'p-pair' },
    button(held ? 'Resume' : 'Pause', () => { api().meeting_pause(!held); },
      { icon: held ? 'play' : 'pause', blocked: saving || m.state === 'starting',
        tip: saving ? 'It is being saved' : null }),
    button(saving ? 'Saving…' : 'Stop', stopMeeting,
      { cls: 'solid-danger', icon: 'stop', iconAfter: saving ? 'spinner' : null, blocked: saving })));
  return parts;
}

function say(text, bad = true) {
  ui.note = text;
  ui.noteBad = bad;
  render();
}

async function startMeeting() {
  if (ui.starting) return;
  const c = cfgNow();
  if (!c.mic && !c.system) return say('Turn on the microphone, this computer’s sound, or both.');
  ui.starting = true;
  ui.note = '';
  ui.editing = false;
  if (!prefs.configured) { prefs.configured = true; savePrefs(); }
  render();
  const got = await api().meeting_start(c);
  if (got?.error) {
    ui.starting = false;
    say(got.error);
  }
}

function stopMeeting() {
  if (ui.stopping) return;
  ui.stopping = true;
  api().meeting_stop();
  render();
}

// ---------------------------------------------------------------------------------------------
// the workday tab: the tray menu's actions, unchanged
// ---------------------------------------------------------------------------------------------
/* The note under "What Is Recorded?" grows open and shrinks shut like the capture row (design.md, "What
   opens, appears, leaves or moves is animated"); a render() alone would swap it in one frame. */
async function toggleWhat() {
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const note = () => document.querySelector('#workday .p-note');
  const gone = { height: '0px', opacity: 0, marginTop: '-.6rem' };
  if (ui.what) {
    const cur = note();
    if (cur && !still) {
      foldHeight = $('panel').offsetHeight;
      fit();
      cur.style.overflow = 'hidden';
      await cur.animate([{ height: `${cur.offsetHeight}px`, opacity: 1, marginTop: '0px' }, gone],
        { duration: ROW_SHUT_MS, easing: FOLD_EASE, fill: 'forwards' }).finished;
    }
    ui.what = false;
    render();
    foldHeight = null;
    fit();
    return;
  }
  ui.what = true;
  if (!ui.whatText) ui.whatText = await api().what();
  render();
  const now = note();
  if (!now || still) return;
  foldHeight = $('panel').offsetHeight;
  fit();
  now.style.overflow = 'hidden';
  now.animate([gone, { height: `${now.offsetHeight}px`, opacity: 1, marginTop: '0px' }],
    { duration: ROW_OPEN_MS, easing: FOLD_EASE }).finished.then(() => {
    now.style.overflow = '';
    foldHeight = null;
    fit();
  });
}

function workday() {
  const w = tray?.workday || { state: 'idle', status: 'Not recording' };
  const dot = w.state === 'idle' ? el('span', { class: 'idle-dot' })
    : el('span', { class: 'rec-dot' + (w.state === 'paused' ? ' held' : '') });
  const left = w.state === 'paused' && w.left != null ? ` · stops and saves in ${clock(w.left)}` : '';
  const parts = [el('div', { class: `p-workday-state${w.state === 'paused' ? ' held' : ''}` }, dot, el('span', {}, w.status + left))];
  if (w.state === 'idle') {
    parts.push(button('Record Workday', () => api().workday('start'), { cls: 'primary p-main-btn', icon: 'record' }));
  } else {
    parts.push(el('div', { class: 'p-pair' },
      w.state === 'paused'
        ? button('Resume', () => api().workday('resume'), { icon: 'play' })
        : button('Pause', () => api().workday('pause'), { icon: 'pause' }),
      button('Stop', () => api().workday('stop'), { cls: 'solid-danger', icon: 'stop' })));
  }
  const whatBtn = button('What Is Recorded?', toggleWhat);
  whatBtn.setAttribute('aria-expanded', String(ui.what));
  parts.push(el('div', { class: 'p-links' }, whatBtn,
    button('Open the Last Recording', () => api().open_last()),
    button('Open the Folder', () => api().open_folder(), { icon: 'folder' })));
  if (ui.what && ui.whatText) parts.push(el('div', { class: 'p-note' }, ui.whatText));
  return parts;
}

// ---------------------------------------------------------------------------------------------
// a new version: a button beside the logo in the top bar, which installs it
// ---------------------------------------------------------------------------------------------
async function startUpdate() {
  const u = tray?.update;
  if (!u || u.state === 'working') return;
  ui.updateWhy = await api().update();  // null: started; else why not, said here where it was pressed
  ui.lastState = null;
  poll();  // the tray's own state now: working, or gone (the development folder's preview)
}

/* the app may have to be started first: the button says so until the browser opens */
async function openWebsite() {
  const b = $('open-app');
  if (b.disabled) return;
  b.disabled = true;
  b.setAttribute('aria-busy', 'true');
  b.innerHTML = `Opening… ${ICON.spinner}`;
  let ok = false;
  try { ok = await api().open_recording(null); } catch { /* said below */ }
  b.disabled = false;
  b.removeAttribute('aria-busy');
  b.textContent = ok ? 'Open Website' : 'Could not open. Try again';
}

const UPDATE_BLINK_MS = 1200; // panel.css .p-update's blink, in step with the tray icon's dot (tray.pyw BLINK_EVERY)
function updateNotice() {
  const u = tray?.update;
  if (!u) return null;
  const working = u.state === 'working';
  const b = el('button', { type: 'button', class: `p-update${working ? ' working' : ''}`, 'aria-busy': working ? 'true' : null,
    'aria-disabled': working ? 'true' : null, onclick: startUpdate,
    title: working ? 'The app closes and opens again by itself. Your recordings stay as they are.'
      : `Version ${u.version} is ready. The app reopens by itself in a minute.` },
    el('span', { class: 'p-update-icon', html: working ? ICON.spinner : ICON.update }),
    el('span', {}, working ? 'Updating…' : 'Update Now'));
  // it is drawn again on every change of state: the blink keeps to the clock, so it never starts over
  b.style.animationDelay = `-${Date.now() % UPDATE_BLINK_MS}ms`;
  return b;
}

/* The button sits beside the logo in the bar: the logo glides left to make room and the button fades in;
   when it goes, it fades out and the logo glides back (design.md, "What opens, appears, leaves or moves is
   animated"). The bar keeps its height, so the window needs no resizing. */
function glide(logo, from) {
  const d = from - logo.getBoundingClientRect().left;
  if (d) logo.animate([{ transform: `translateX(${d}px)` }, { transform: 'none' }], { duration: FOLD_OPEN_MS, easing: FOLD_EASE });
}
function paintUpdate() {
  const slot = $('p-update'), brand = slot.parentElement, logo = brand.querySelector('img');
  const u = tray?.update;
  $('p-update-why').textContent = u && u.state !== 'working' ? (ui.updateWhy || u.error || '') : '';
  if (ui.updateLeaving) return;
  const had = slot.childElementCount > 0;
  const n = updateNotice();
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (!n && had && ui.shown && !still) {
    ui.updateLeaving = true;
    const old = slot.firstElementChild;
    old.animate([{ opacity: 1 }, { opacity: 0 }], { duration: FOLD_SHUT_MS, easing: 'ease-out', fill: 'forwards' }).finished.then(() => {
      const from = logo.getBoundingClientRect().left;
      old.remove();
      brand.classList.remove('has-update');
      glide(logo, from);
      ui.updateLeaving = false;
    });
    return;
  }
  const from = logo.getBoundingClientRect().left;
  slot.replaceChildren(...(n ? [n] : []));
  brand.classList.toggle('has-update', !!n);
  if (n && !had && ui.updateSeen && !still) {
    glide(logo, from);
    n.animate([{ opacity: 0 }, { opacity: 1 }], { duration: FOLD_OPEN_MS, easing: 'ease-out' });
  }
  ui.updateSeen = true;
}
// ---------------------------------------------------------------------------------------------
// drawing
// ---------------------------------------------------------------------------------------------
function render() {
  if (!config || !devices) return;
  closeList(false);
  const m = tray?.meeting || {};
  const live = LIVE.includes(m.state) || ui.starting;
  for (const b of document.querySelectorAll('.p-tabs .seg-btn')) {
    const tab = b.dataset.tab;
    b.setAttribute('aria-pressed', String(tab === (prefs.tab || 'meeting')));
    const st = tab === 'meeting' ? (live ? m.state : null) : tray?.workday?.state;
    b.classList.toggle('live', st === 'recording' || st === 'starting' || st === 'stopping' || st === 'closing');
    b.classList.toggle('held', st === 'paused');
  }
  // both tabs stay drawn in one cell, the other one invisible, so the panel is as tall as the taller of
  // the two and does not shrink or grow when the tab changes (owner, 2026-12-03)
  const onMeeting = (prefs.tab || 'meeting') === 'meeting';
  for (const [id, on] of [['meeting', onMeeting], ['workday', !onMeeting]]) {
    $(id).classList.toggle('off', !on);
    $(id).inert = !on;
    $(id).setAttribute('aria-hidden', String(!on));
  }
  const focus = document.activeElement?.closest('[data-keep]')?.dataset.keep;
  $('meeting').replaceChildren(...(LIVE.includes(m.state) ? meetingLive(m, tray?.levels) : meetingIdle(tray?.levels)));
  $('workday').replaceChildren(...workday());
  paintUpdate();
  if (focus) document.querySelector(`[data-keep="${focus}"]`)?.focus();
}

/** Between renders only the bars and the numbers move, so a select being used is never rebuilt. */
function paintLive() {
  const m = tray?.meeting || {};
  const recording = LIVE.includes(m.state);
  const levels = recording ? (m.levels || {}) : (tray?.levels || {});
  for (const row of document.querySelectorAll('.p-source')) paintRow(row, levels[row.dataset.meter], recording);
  const c = document.querySelector('.rec-clock');
  if (c) c.textContent = clock(m.elapsed);
  const w = document.querySelector('.p-what');
  if (w && recording && m.id && !m.broken) w.textContent = `Kept in the app as it goes · ${size(m.sent)}`;
}

/** The window takes the page's height; on a screen too short for it the whole page is scaled down,
    never cut or rearranged (desktop-apps.md, "One layout on every screen"). */
// The settings open inside the summary's own box, which grows upward into them, and shrink back into
// it: swapped in one frame, the eye lost what had happened (owner, 2026-12-03; design.md, "What opens,
// appears, leaves or moves is animated"). The page stands on the window's bottom edge, so the window
// takes the larger of the two heights first and the box grows up into it; it is sized again after.
const FOLD_OPEN_MS = 240, FOLD_SHUT_MS = 170, FOLD_EASE = 'cubic-bezier(0.23, 1, 0.32, 1)';
let foldHeight = null;  // the panel height the window holds while a fold moves
function openSettings(open) {
  const before = $('panel').offsetHeight;
  const from = document.querySelector('.p-fold')?.offsetHeight || 0;
  ui.editing = open;
  if (!open) { prefs.configured = true; savePrefs(); }
  render();
  const box = document.querySelector('.p-fold');
  if (!box || !from || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const to = box.offsetHeight;
  foldHeight = Math.max(before, $('panel').offsetHeight);
  fit();
  const ms = open ? FOLD_OPEN_MS : FOLD_SHUT_MS;
  box.style.overflow = 'hidden';
  box.style.height = `${from}px`;
  box.getBoundingClientRect();  // the start height is laid out before the transition is set
  box.style.transition = `height ${ms}ms ${FOLD_EASE}`;
  box.style.height = `${to}px`;
  for (const c of box.children) c.animate([{ opacity: 0 }, { opacity: 1 }], { duration: ms, easing: 'ease-out' });
  setTimeout(() => {
    box.style.height = box.style.overflow = box.style.transition = '';
    foldHeight = null;
    fit();
  }, ms + 30);
}

async function fit() {
  const z = await api().fit(foldHeight ?? $('panel').offsetHeight, devicePixelRatio);
  const scale = typeof z === 'number' && z > 0 && z < 1 ? z : 1;
  document.documentElement.style.setProperty('--fit', scale);
  reportShape();
}

/* The window is as tall as the screen and cut to what is drawn (tray.pyw, Panel.cut): the panel, and a
   list opened over it. */
let shapeAt = '';
function reportShape() {
  const boxes = [$('panel'), openList?.menu].filter(Boolean).map(e => {
    const r = e.getBoundingClientRect();
    return [r.left, r.top, r.right, r.bottom];
  });
  const scale = parseFloat(document.documentElement.style.getPropertyValue('--fit')) || 1;
  const radius = (parseFloat(getComputedStyle($('panel')).borderTopLeftRadius) || 0) * scale;
  const key = JSON.stringify([boxes, radius, devicePixelRatio]);
  if (key !== shapeAt) { shapeAt = key; api()?.shape(boxes, radius, devicePixelRatio); }
}

// ---------------------------------------------------------------------------------------------
// following the tray
// ---------------------------------------------------------------------------------------------
let pollTimer = null;
async function poll() {
  clearTimeout(pollTimer);
  if (!ui.shown) return;
  try {
    tray = await api().state();
  } catch { /* the tray is busy this instant */ }
  const m = tray?.meeting || {};
  const u = tray?.update;
  const key = `${m.state}|${m.id}|${m.broken}|${tray?.workday?.state}|${tray?.workday?.left != null}|${u?.version}|${u?.state}|${u?.error}`;
  if (ui.updateWhy && m.state && !LIVE.includes(m.state) && tray?.workday?.state === 'idle') ui.updateWhy = null;  // the recording that blocked it is over
  if (ui.starting && m.state && m.state !== 'starting' && LIVE.includes(m.state)) ui.starting = false;
  if (ui.starting && m.state === 'failed') { ui.starting = false; say(m.why || 'The meeting could not be recorded.'); }
  if (ui.stopping && !LIVE.includes(m.state)) {
    ui.stopping = false;
    if (m.state === 'done') toast(`Saved as "${m.title}".`);
    else if (m.state === 'failed') say(m.why || 'It could not be saved.');
    Object.assign(choice, DEFAULTS);  // the next recording opens on the defaults again
    ui.lines = []; ui.linesFor = null; ui.linesAt = 0;
    listenNow();
  }
  if (key !== ui.lastState) { ui.lastState = key; render(); } else paintLive();
  if (m.live_transcribe && m.id && LIVE.includes(m.state)) fetchLines(m.id);
  if (tray?.workday?.state === 'paused') {
    const s = document.querySelector('.p-workday-state span:last-child');
    if (s) s.textContent = `${tray.workday.status} · stops and saves in ${clock(tray.workday.left)}`;
  }
  pollTimer = setTimeout(poll, POLL_MS);
}

// the meters on a loop of their own, ~16 a second: riding the 250 ms state poll they trailed the voice
// and moved in steps (owner, 2026-12-03); the bars' short CSS transition fills the gaps between reads
let metersBusy = false;
async function meters() {
  if (ui.shown && !metersBusy && document.querySelector('.p-source')) {
    metersBusy = true;
    try {
      const lv = await api().levels();
      for (const row of document.querySelectorAll('.p-source')) paintBars(row, lv?.[row.dataset.meter]);
    } catch { /* the tray is busy this instant */ }
    metersBusy = false;
  }
  setTimeout(meters, METER_MS);
}

let linesTimer = 0;
async function fetchLines(rid) {
  if (Date.now() - linesTimer < LINES_EVERY_MS) return;
  linesTimer = Date.now();
  if (ui.linesFor !== rid) { ui.linesFor = rid; ui.linesAt = 0; ui.lines = []; }
  try {
    const r = await fetch(`/api/recordings/${rid}/segments?from=${ui.linesAt}`);
    const rows = await r.json();
    if (!rows.length) return;
    ui.linesAt = rows[rows.length - 1].idx + 1;
    ui.lines = [...ui.lines, ...rows.filter(x => !x.hidden).map(x => x.text.trim())].slice(-2);
    const box = document.querySelector('.p-lines');
    if (box) box.replaceChildren(...ui.lines.map(t => el('p', {}, t)));
  } catch { /* the next round */ }
}

let devicesAt = 0;
async function refreshDevices() {
  if (Date.now() - devicesAt < 3000) return;
  devicesAt = Date.now();
  devices = await api().devices();
  if (!openList) render();
}

function listenNow() {
  const m = tray?.meeting || {};
  if (!ui.shown || (prefs.tab || 'meeting') !== 'meeting' || LIVE.includes(m.state) || ui.starting) return;
  api().listen(cfgNow());
}

window.panelShown = async () => {
  ui.shown = true;
  devices = await api().devices();  // windows come and go: listed again each time the panel opens
  render();
  listenNow();
  poll();
};
window.panelHidden = () => {
  ui.shown = false;
  clearTimeout(pollTimer);
  api().quiet();
};

async function init() {
  const [cfgR, p, d] = await Promise.all([fetch('/api/config').then(r => r.json()), api().prefs(), api().devices()]);
  config = cfgR;
  prefs = p || {};
  devices = d;
  const langs = config.languages;
  if (!langs.includes(prefs.language)) {
    const b = (navigator.language || 'en').slice(0, 2);
    prefs.language = langs.includes('tr') ? 'tr' : langs.includes(b) ? b : 'en';  // Turkish unless chosen otherwise (owner, 2026-12-03)
  }
  $('p-close').innerHTML = ICON.close;
  $('p-close').addEventListener('click', () => api().hide());
  $('open-app').addEventListener('click', openWebsite);
  for (const b of document.querySelectorAll('.p-tabs .seg-btn')) {
    b.addEventListener('click', () => {
      prefs.tab = b.dataset.tab;
      savePrefs();
      render();
      if (prefs.tab === 'meeting') listenNow(); else api().quiet();
    });
  }
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !openList) api().hide(); });
  new ResizeObserver(fit).observe($('panel'));
  // the display scale or the screen changed: measured and placed again
  let dpr = matchMedia(`(resolution: ${devicePixelRatio}dppx)`);
  const onDpr = () => { dpr.removeEventListener('change', onDpr); dpr = matchMedia(`(resolution: ${devicePixelRatio}dppx)`); dpr.addEventListener('change', onDpr); fit(); };
  dpr.addEventListener('change', onDpr);
  setInterval(() => { if (ui.shown) fit(); }, 2000);  // the work area (taskbar, resolution) moves without telling the page
  window.panelReady = true;
  render();
  listenNow();
  poll();
  meters();
}

// the page's errors go to the tray's log (data/tray.log): this window has no console to read
window.addEventListener('error', e => api()?.log(`${e.message} at ${e.lineno}:${e.colno}`));
window.addEventListener('error', e => api()?.log(`error: ${e.message} at ${e.lineno}`));
window.addEventListener('unhandledrejection', e => api()?.log(`unhandled: ${e.reason?.stack || e.reason}`));

if (window.pywebview) init();
else window.addEventListener('pywebviewready', init);
// opened in a browser tab, not in the tray's window: the panel's controls live in the tray. The tray's
// window is told apart by WebView2's own object, not by how soon pywebview arrives: on a busy PC it took
// longer than this wait, the panel was wiped and its script then failed (2026-12-10)
setTimeout(() => {
  if (window.pywebview || window.chrome?.webview) return;
  $('panel').replaceChildren(el('div', { class: 'p-outside' },
    'This is the recorder panel. It works in its own window beside the clock.',
    button('Open the Recorder', () => fetch('/api/recorder/show', { method: 'POST' }), { cls: 'primary p-main-btn' })));
}, 1500);

// Opening the panel with a click must not leave a button ringed: the window hands focus to the first
// control, which is not a choice. A ring appears only for a person who is using Tab or pressing it.
{
  let keyed = false, pressed = 0;
  addEventListener('keydown', e => { if (e.key === 'Tab') keyed = true; }, true);
  addEventListener('pointerdown', () => { keyed = false; pressed = Date.now(); }, true);
  addEventListener('focusin', e => {
    if (!keyed && Date.now() - pressed > 600 && e.target.matches?.('button, [role="button"]')) e.target.blur();
  }, true);
  addEventListener('blur', () => { keyed = false; });
}