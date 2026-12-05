'use strict';

// Which build is this tab running? The page stamps its assets with their file time, so the number in
// our own src IS the build. Shown on the logo's tooltip, to settle "did my reload pick it up?".
const BUILD = new URL(document.currentScript?.src || location.href).searchParams.get('v') || 'dev';

const ACTIVE = ['recording', 'queued', 'loading', 'processing', 'speakers'];
const STATUS_LABEL = {
  recording: 'Recording', queued: 'Queued', loading: 'Working on It', processing: 'Transcribing',
  speakers: 'Detecting Speakers', done: 'Done', stopped: 'Stopped', error: 'Failed',
};
const SPEAKER_COLORS = 8;
const AUDIO_EXT = /\.(m4a|mp3|wav|mp4|m4v|mov|aac|ogg|oga|opus|webm|flac|wma|amr|3gp|caf|mkv)$/i;
const PREF_KEY = 'vtt.options';
const POLL_MS = 2000;
const IDLE_POLL_MS = 15000; // picks up changes made in another tab

const ICONS = {
  // a control that is working says so in its own place, without moving or resizing (design.md,
  // "Show progress in place"): the icon is swapped for this, never the button for another button
  spinner: '<svg viewBox="0 0 24 24" aria-hidden="true" class="spin"><path d="M12 3a9 9 0 1 0 9 9" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>',
  folder: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 7.5A1.5 1.5 0 0 1 4.5 6h4l2 2h7A1.5 1.5 0 0 1 19 9.5v8A1.5 1.5 0 0 1 17.5 19h-13A1.5 1.5 0 0 1 3 17.5z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/></svg>',
  md: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="2.5" y="5" width="19" height="14" rx="2.5" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M6 15V9l2.5 3L11 9v6m4.5-6v6m0 0-2-2m2 2 2-2" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  copy: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="8" y="8" width="12" height="12" rx="2" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2" fill="none" stroke="currentColor" stroke-width="1.7"/></svg>',
  send: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 12 20 4l-4 16-4-6.5z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/><path d="m12 13.5 8-9.5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>',
  coin: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8.5" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M14.6 9.3c-.5-.8-1.5-1.3-2.6-1.3-1.5 0-2.6.8-2.6 1.9 0 2.6 5.3 1.4 5.3 4.1 0 1.1-1.2 2-2.7 2-1.2 0-2.2-.5-2.7-1.4M12 6.5V8m0 8v1.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>',
  shield: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.5 5 6.5v5c0 4.3 2.9 7.8 7 9 4.1-1.2 7-4.7 7-9v-5z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/><path d="m9 12 2.2 2.2L15.5 10" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  stop: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="6" y="6" width="12" height="12" rx="2.5" fill="currentColor"/></svg>',
  screen: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="2.5" y="4" width="19" height="13" rx="2.5" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M9 20h6" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>',
  play: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13l11-6.5z" fill="currentColor"/></svg>',
  prevLine: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M18 6.5v11L10 12z" fill="currentColor"/><rect x="6" y="6" width="2.4" height="12" rx="1.2" fill="currentColor"/></svg>',
  nextLine: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6.5v11L14 12z" fill="currentColor"/><rect x="15.6" y="6" width="2.4" height="12" rx="1.2" fill="currentColor"/></svg>',
  pause: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="7" y="5.5" width="3.6" height="13" rx="1.2" fill="currentColor"/><rect x="13.4" y="5.5" width="3.6" height="13" rx="1.2" fill="currentColor"/></svg>',
  volume: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9.5h3.5L12 6v12l-4.5-3.5H4z" fill="currentColor"/><path d="M15.5 9.2a4 4 0 0 1 0 5.6" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>',
  muted: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9.5h3.5L12 6v12l-4.5-3.5H4z" fill="currentColor"/><path d="m15.5 9.5 4 5m0-5-4 5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>',
  redo: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  trash: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M10 11v6m4-6v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  check: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  search: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="m16 16 4.5 4.5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>',
  up: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 14 6-6 6 6" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  down: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 10 6 6 6-6" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  people: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="9" cy="8" r="3.2" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M3.5 19a5.5 5.5 0 0 1 11 0M16 5.2a3.2 3.2 0 0 1 0 5.6M17.5 13.6A5.5 5.5 0 0 1 20.5 19" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>',
  line: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h16M4 11h11M4 16h14M4 21h8" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>',
  download: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v11m0 0-4-4m4 4 4-4M5 19h14" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  gear: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 15.4a3.4 3.4 0 1 0 0-6.8 3.4 3.4 0 0 0 0 6.8Z" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M19.4 13.5a7.7 7.7 0 0 0 0-3l1.8-1.3-1.9-3.3-2.1.8a7.6 7.6 0 0 0-2.6-1.5L14.2 3H9.8l-.4 2.2a7.6 7.6 0 0 0-2.6 1.5l-2.1-.8L2.8 9.2l1.8 1.3a7.7 7.7 0 0 0 0 3l-1.8 1.3 1.9 3.3 2.1-.8a7.6 7.6 0 0 0 2.6 1.5l.4 2.2h4.4l.4-2.2a7.6 7.6 0 0 0 2.6-1.5l2.1.8 1.9-3.3z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/></svg>',
  cc: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="2.5" y="5" width="19" height="14" rx="3" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M10.5 10.2a2.6 2.6 0 1 0 0 3.6M18 10.2a2.6 2.6 0 1 0 0 3.6" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>',
  toStart: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="6" width="2.4" height="12" rx="1.2" fill="currentColor"/><path d="M20 6.5v11L12.5 12zM13 6.5v11L5.5 12z" transform="translate(1.6)" fill="currentColor"/></svg>',
  rewind: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M11 6 5 12l6 6zM19 6l-6 6 6 6z" fill="currentColor"/></svg>',
  forward: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M13 6l6 6-6 6zM5 6l6 6-6 6z" fill="currentColor"/></svg>',
  back10: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5a7.5 7.5 0 1 1-7.4 6.3" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/><path d="M12 2.2 8.6 5 12 7.8z" fill="currentColor"/><text x="12" y="16" text-anchor="middle" font-size="8" font-weight="700" fill="currentColor">10</text></svg>',
  fwd10: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5a7.5 7.5 0 1 0 7.4 6.3" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/><path d="M12 2.2 15.4 5 12 7.8z" fill="currentColor"/><text x="12" y="16" text-anchor="middle" font-size="8" font-weight="700" fill="currentColor">10</text></svg>',
  fullscreen: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5m11-5v5h-5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  eye: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12Z" fill="none" stroke="currentColor" stroke-width="1.7"/><circle cx="12" cy="12" r="3" fill="none" stroke="currentColor" stroke-width="1.7"/></svg>',
  close: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>',
  pencil: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20h4L19 9a2.8 2.8 0 0 0-4-4L4 16v4Zm9.5-13.5 4 4" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>',
};

const state = { config: null, recs: new Map(), cards: new Map(), pollTimer: null, loaded: false };

/** A player starts loading (length, first picture) only when its card is within a screen of view. */
const nearScreen = new IntersectionObserver(entries => {
  for (const e of entries) {
    if (!e.isIntersecting) continue;
    nearScreen.unobserve(e.target);
    if (e.target.preload === 'none') e.target.preload = 'metadata';
  }
}, { rootMargin: '100% 0px' });

/**
 * A card's lines are drawn when it comes within a screen of view; the others follow one card per idle
 * moment. Drawing every card's lines at once (15,000 rows, 2.6 s of script and layout) kept the
 * player on screen black that long: Chrome feeds a video from the same thread.
 */
const nearCard = new IntersectionObserver(entries => {
  for (const e of entries) if (e.isIntersecting) wantLines(state.cards.get(Number(e.target.dataset.id)));
}, { rootMargin: '100% 0px' });

function wantLines(c) {
  if (!c || c.wantLines) return;
  c.wantLines = true;
  nearCard.unobserve(c.el);
  const rec = state.recs.get(c.id);
  if (rec && rec.segment_count > c.segs.length) fetchSegments(c);
}

function linesWhenIdle() {
  const next = [...state.cards.values()].find(c => !c.wantLines);
  if (!next) return;
  const idle = window.requestIdleCallback || (f => setTimeout(f, 200));
  idle(() => { wantLines(next); setTimeout(linesWhenIdle, 250); }, { timeout: 4000 });
}
const listEl = document.getElementById('list');

// ------------------------------------------------------------ helpers

function el(tag, attrs = {}, ...children) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === 'class') n.className = v;
    else if (k === 'html') n.innerHTML = v;
    else if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v === true ? '' : v);
  }
  n.append(...children.flat().filter(c => c != null && c !== false));
  return n;
}

function loadPrefs() {
  // The page moved from 127.0.0.1 to tutorialize.localhost, and storage belongs to the address: the
  // old address hands its choices over once, in ?prefs= (app.py index), and the address is cleaned.
  const moved = new URLSearchParams(location.search).get('prefs');
  if (moved !== null) {
    try { if (!localStorage.getItem(PREF_KEY)) localStorage.setItem(PREF_KEY, moved); } catch { /* private mode */ }
    history.replaceState(null, '', location.pathname + location.hash);
  }
  try { return JSON.parse(localStorage.getItem(PREF_KEY)) || {}; } catch { return {}; }
}
function savePrefs() {
  try { localStorage.setItem(PREF_KEY, JSON.stringify(prefs)); } catch { /* private mode */ }
}
const prefs = Object.assign({ language: null, model: 'large-v3-turbo' }, loadPrefs());

const pad = v => String(v).padStart(2, '0');
function fmtTs(sec) {
  const s = Math.floor(sec || 0);
  return `${pad(Math.floor(s / 3600))}:${pad(Math.floor(s % 3600 / 60))}:${pad(s % 60)}`;
}
function fmtDuration(sec) {
  if (!sec) return '';
  const s = Math.round(sec), h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60);
  return h ? `${h}:${pad(m)}:${pad(s % 60)}` : `${m}:${pad(s % 60)}`;
}
function fmtLong(sec) {
  const m = Math.max(1, Math.round(sec / 60));
  if (m < 60) return `${m} min`;
  return m % 60 ? `${Math.floor(m / 60)} h ${m % 60} min` : `${m / 60} h`;
}
const dateFmt = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });
const langNames = new Intl.DisplayNames(['en'], { type: 'language' });
function langName(code) {
  try { return langNames.of(code); } catch { return code; }
}
const modelLabel = id => state.config?.models.find(m => m.id === id)?.label ?? id;
const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

let toastTimer = null;
function toast(msg, isError = false, action = null) {
  const t = document.getElementById('toast');
  t.classList.toggle('error', isError);
  t.replaceChildren(el('span', {}, msg));
  if (action) {
    t.append(el('button', {
      type: 'button', class: 'toast-action',
      onclick: () => { t.hidden = true; action.run(); },
    }, action.label));
  }
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.hidden = true; }, isError ? 7000 : action ? 12000 : 4000);
}

let serverDownShown = false;
async function api(url, opts) {
  let r;
  try {
    r = await fetch(url, opts);
  } catch {
    if (!serverDownShown) toast('Cannot reach the local server. Open Voice to Text again from the desktop shortcut.', true);
    serverDownShown = true;
    return null;
  }
  serverDownShown = false;
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).error || msg; } catch { /* not json */ }
    toast(msg, true);
    return null;
  }
  return r.status === 204 ? true : r.json();
}

/* ================= where saved files go =================
 * A page cannot tell the browser where to put a download; it goes to the browser's own Downloads
 * folder, and no site can change that. But this server runs on this machine and already holds every
 * file, so a folder of your own is its job: it writes the .md, and copies the recording, straight
 * there. Until a folder is chosen nothing changes — the buttons stay ordinary links and the file
 * lands in Downloads exactly as before. */
const saveTo = { path: null, name: null, missing: false };

function applySaveFolder(r) {
  saveTo.path = r.save_folder;
  saveTo.name = r.folder_name;
  saveTo.missing = r.missing;
  const chip = document.getElementById('save-folder');
  if (chip) {
    chip.querySelector('.folder-name').textContent = saveTo.path ? saveTo.name : 'Downloads';
    chip.classList.toggle('gone', saveTo.missing);
    chip.title = saveTo.missing
      ? `Saved files should go to ${saveTo.path}, but there is no folder there any more. Press to pick another.`
      : saveTo.path
        ? `Exports and downloads are saved straight to ${saveTo.path}. Press to change it.`
        : 'Exports and downloads go to the browser’s own Downloads folder. Press to send them somewhere of your own instead.';
  }
  return r;
}

/** Save it where the person asked. Returns false when it was handled here, so the link does nothing. */
async function saveFile(c, what) {
  const r = await api(`/api/recordings/${c.id}/save`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ what }),
  });
  if (!r) return;
  // Nothing appears in the browser's download bar now, so the toast is the only proof it happened:
  // it names the file, the folder, and opens that folder.
  toast(r.already ? `“${r.already}” is already in ${saveTo.name}.` : `Saved “${r.saved}” to ${saveTo.name}.`,
        false, { label: 'Open folder', run: () => api('/api/settings/save-folder/open', { method: 'POST' }) });
}

/**
 * The one folder menu (the top bar's "saves to" and a tutorial's "Change folder"): the folder is
 * shown ONCE, as the field that also takes a typed path, with Use beside it and the folder icon in
 * front of it that opens the folder; under it, Windows' own folder window. No "Open it" line, no
 * way back to a default: another folder is picked the same way as the first.
 */
function folderMenu(trigger, o) {
  if (openMenu?.trigger === trigger) return closeSpeakerMenu();
  closeSpeakerMenu();
  const field = el('input', {
    type: 'text', class: 'menu-field', value: o.path || '', spellcheck: 'false',
    // never an example path: a folder name sitting in the box reads as a setting already in force
    placeholder: o.empty, 'aria-label': o.label,
  });
  const useTyped = async () => {
    const r = await o.put(field.value);
    if (r) { closeSpeakerMenu(); o.done(r, false); }
  };
  field.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); useTyped(); } });
  const opener = o.path && !o.missing
    ? el('button', {
      type: 'button', class: 'folder-opener', title: 'Opens this folder', 'aria-label': 'Open this folder',
      html: ICONS.folder, onclick: () => { closeSpeakerMenu(); o.open(); },
    })
    : el('span', { class: 'folder-opener', html: ICONS.folder });
  const choose = el('button', {
    type: 'button', class: 'menu-item',
    onclick: async () => {
      // the folder window belongs to Windows and the request waits for it, so the item says so
      choose.disabled = true;
      choose.querySelector('span:last-child').textContent = 'Waiting for the folder window…';
      const r = await o.pick();
      closeSpeakerMenu();
      if (r) o.done(r, r.cancelled);
    },
  }, el('span', { class: 'menu-ico', html: ICONS.folder }), el('span', {}, o.path ? 'Choose another folder…' : 'Choose a folder…'));
  const menu = el('div', { class: 'menu menu-folder', role: 'dialog', 'aria-label': o.label },
    el('div', { class: 'menu-title' }, o.title),
    el('div', { class: `folder-type${o.missing ? ' gone' : ''}` }, opener, field,
       el('button', { type: 'button', class: 'btn', onclick: useTyped }, 'Use')),
    o.missing ? el('div', { class: 'folder-gone' }, 'There is no folder there any more.') : null,
    choose);
  document.body.append(menu);
  const r = trigger.getBoundingClientRect();
  menu.style.left = `${Math.max(8, Math.min(r.left, window.innerWidth - menu.offsetWidth - 8))}px`;
  menu.style.top = `${r.bottom + 4}px`;
  trigger.setAttribute('aria-expanded', 'true');
  openMenu = { el: menu, trigger };
}

function openSaveFolderMenu(trigger) {
  const json = path => ({ method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ path }) });
  folderMenu(trigger, {
    title: 'Exports and downloads are saved to', label: 'Folder to save into',
    path: saveTo.path, missing: saveTo.missing, empty: 'The browser’s own Downloads folder',
    open: () => api('/api/settings/save-folder/open', { method: 'POST' }),
    pick: () => { toast('A folder window is open on your screen. Pick a folder there.'); return api('/api/settings/save-folder', { method: 'POST' }); },
    put: path => api('/api/settings/save-folder', json(path)),
    done: (r, cancelled) => {
      applySaveFolder(r);
      toast(cancelled ? 'Nothing changed.' : `Exports and downloads now go to ${r.save_folder}.`);
    },
  });
}

/* ================= who writes the tutorials =================
 * One step of a tutorial needs a model: choosing the steps and writing the cards. The person picks
 * whose, once, for the whole app, so it lives in the top bar beside where files are saved. The chip
 * shows the writer in force (a control with one thing behind it IS that thing); its panel picks the
 * writer, connects it, and picks the model. Every choice is saved the moment it is made. */
const WRITER_INFO = {
  codex: { name: 'Codex', sub: 'On your ChatGPT plan. Nothing to pay per tutorial.' },
  claude: { name: 'Claude', sub: 'On your Anthropic API key. A Max, Ultra or Team plan’s monthly API credit pays for it; otherwise a few cents per tutorial.' },
  openrouter: { name: 'OpenRouter', sub: 'On your OpenRouter key: any model that reads pictures, paid from your OpenRouter credit.' },
};
let writerState = null;
const writerModels = {};  // writer -> {models, chosen, default}, read once per panel opening

function writerReady(st = writerState) {
  if (!st) return null;
  if (!st.chosen) return 'No AI is connected yet.';
  if (st.writer === 'codex') {
    if (!st.codex.installed) return 'Codex is not installed.';
    if (!st.codex.signed_in) return 'Codex is not signed in to ChatGPT.';
    return null;
  }
  return st.keys[st.writer] ? null : `No ${st.writer === 'claude' ? 'Anthropic' : 'OpenRouter'} API key is set.`;
}

function applyWriter(st) {
  if (!st) return st;
  writerState = st;
  const chip = document.getElementById('writer-chip');
  if (chip) {
    // Until an AI is picked and ready the chip is the way to connect one; after, it names the writer
    const missing = writerReady(st);
    chip.classList.toggle('connect', !!missing);
    chip.querySelector('.folder-chip-label').textContent = missing ? '' : 'Tutorialized by';
    chip.querySelector('.folder-name').textContent = missing ? 'Connect Your AI to Tutorialize' : WRITER_INFO[st.writer].name;
    chip.title = missing
      ? `${missing} Press to pick Codex, Claude or OpenRouter to write your tutorials.`
      : `Tutorials are written by ${WRITER_INFO[st.writer].name}. ${WRITER_INFO[st.writer].sub} Press to change it.`;
    chip.style.visibility = '';
  }
  document.querySelectorAll('.writer-says').forEach(n => { n.textContent = writerSentence(); });
  document.querySelectorAll('.writer-cost').forEach(n => { n.textContent = costSentence(); });
  document.querySelectorAll('.writer-cost-lead').forEach(n => { n.textContent = costLead(); });
  document.querySelectorAll('.writer-change').forEach(n => { n.textContent = st.chosen ? 'Change the AI' : 'Connect an AI'; });
  // a refusal under Start that the new choice answers is no longer true, so it goes
  if (!writerReady(st)) document.querySelectorAll('.panel-refusal').forEach(n => { n.hidden = true; });
  return st;
}

/** The line the Tutorialize panel shows about the one step that leaves this computer. */
function writerSentence() {
  const who = writerState?.chosen === false ? 'the AI you connect'
    : `your AI (${writerState?.names?.[writerState.writer] || 'Codex, on your ChatGPT plan'})`;
  return `This recording is shared with ${who}: what is said in it, and the screens and documents `
    + 'it shows, will reach it. For your information.';
}

/** What a tutorial costs on the chosen AI. Only OpenRouter is paid for on top of what the person has. */
function costLead() {
  return writerState?.chosen && writerState.writer === 'openrouter' ? 'Cost' : 'No extra cost';
}
function costSentence() {
  const plan = 'Connect ChatGPT and it uses the subscription you already have, with no tokens to buy. '
    + 'Connect Claude and it spends the free monthly API credit of a Max, Ultra or Team plan first.';
  if (!writerState?.chosen) return plan;
  return {
    codex: 'It uses your existing ChatGPT subscription: there are no extra tokens to buy.',
    claude: 'It spends Claude\'s free monthly API credit first (it comes with Max, Ultra and Team plans); '
      + 'only past that is the key charged, a few cents per tutorial.',
    openrouter: 'Paid from your OpenRouter credit, a few cents per tutorial on most models.',
  }[writerState.writer];
}

async function putWriter(body) {
  return applyWriter(await api('/api/writer', {
    method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }));
}

async function openWriterMenu(trigger) {
  if (openMenu?.trigger === trigger) return closeSpeakerMenu();
  closeSpeakerMenu();
  if (!writerState && !applyWriter(await api('/api/writer'))) return;  // pressed before the page had read it
  const menu = el('div', { class: 'menu menu-folder menu-writer', role: 'dialog', 'aria-label': 'Who writes the tutorials' });
  document.body.append(menu);
  trigger.setAttribute('aria-expanded', 'true');
  openMenu = { el: menu, trigger };
  const place = () => {
    const r = trigger.getBoundingClientRect();
    const below = window.innerHeight - r.bottom - 8;
    menu.style.left = `${Math.max(8, Math.min(r.left, window.innerWidth - menu.offsetWidth - 8))}px`;
    menu.style.top = menu.offsetHeight > below && r.top > below ? `${Math.max(8, r.top - menu.offsetHeight)}px` : `${r.bottom}px`;
  };
  const draw = () => { menu.replaceChildren(...writerMenuBody(draw)); place(); };
  draw();
  // Codex's state is read from the CLI each time, so a sign-in finished in the browser shows here
  api('/api/writer?fresh=1').then(st => { if (st && openMenu?.el === menu) { applyWriter(st); draw(); } });
}

function writerMenuBody(draw) {
  const st = writerState;
  const rows = Object.entries(WRITER_INFO).map(([id, info]) => el('button', {
    type: 'button', class: 'menu-item writer-row', role: 'menuitemradio', 'aria-checked': String(st.chosen && st.writer === id),
    title: `${info.name} writes the cards of every tutorial from now on.`,
    onclick: async () => { if ((!st.chosen || st.writer !== id) && await putWriter({ writer: id })) draw(); },
  }, el('span', { class: 'writer-tick', html: st.chosen && st.writer === id ? ICONS.check : '' }),
     el('span', { class: 'writer-text' }, el('span', { class: 'writer-name' }, info.name),
        el('span', { class: 'writer-sub' }, info.sub))));
  // nothing picked yet: the three choices alone, the setup appears under the one picked
  return [el('div', { class: 'menu-title' }, 'Tutorials are written by'), ...rows,
          ...(st.chosen ? [el('div', { class: 'writer-setup' }, ...writerSetup(st.writer, draw))] : [])];
}

function writerSetup(w, draw) {
  const st = writerState;
  const line = (ok, text) => el('div', { class: `writer-status${ok ? ' ok' : ' missing'}` },
    el('span', { class: 'menu-ico', html: ok ? ICONS.check : ICONS.stop }), el('span', {}, text));
  const busy = (b, word) => { b.setAttribute('aria-disabled', 'true'); b.innerHTML = `${ICONS.spinner}<span>${word}</span>`; };
  const out = [];
  if (w === 'codex') {
    const cx = st.codex;
    if (!cx.installed) {
      out.push(line(false, 'Codex is not installed on this computer.'));
      out.push(cx.npm
        ? btn('download', 'Install Codex', async e => {
            const b = e.currentTarget;
            if (b.getAttribute('aria-disabled') === 'true') return;
            busy(b, 'Installing… about a minute');
            if (applyWriter(await api('/api/writer/codex/install', { method: 'POST' }))) toast('Codex is installed. Now sign in to ChatGPT.');
            draw();
          }, 'primary writer-act', 'Installs the Codex command line tool for your Windows user. Takes about a minute.')
        : el('a', { class: 'btn primary writer-act', href: 'https://developers.openai.com/codex/cli', target: '_blank', rel: 'noopener' },
             'Get Codex'));
    } else if (!cx.signed_in) {
      out.push(line(false, 'Codex is installed but not signed in.'));
      out.push(btn('', 'Sign In to ChatGPT', async e => {
        const b = e.currentTarget;
        if (b.getAttribute('aria-disabled') === 'true') return;
        busy(b, 'Waiting for the ChatGPT page…');
        if (!await api('/api/writer/codex/sign-in', { method: 'POST' })) return draw();
        toast('ChatGPT’s sign-in page is open in your browser. Sign in there; this panel notices by itself.');
        for (let i = 0; i < 90 && openMenu; i += 1) {  // three minutes, then the person can press again
          await new Promise(r => setTimeout(r, 2000));
          const now = await api('/api/writer?fresh=1');
          if (now?.codex.signed_in) { applyWriter(now); toast('Codex is signed in. Tutorials can start.'); return draw(); }
        }
        draw();
      }, 'primary writer-act', 'Opens ChatGPT’s own sign-in page in your browser. Your password never passes through this app.'));
    } else {
      out.push(line(true, cx.how || 'Signed in with ChatGPT.'));
    }
  } else {
    const label = w === 'claude' ? 'Anthropic' : 'OpenRouter';
    const key = st.keys[w];
    if (key) {
      out.push(el('div', { class: 'writer-keyrow' }, line(true, `Your ${label} API key ${key} is saved on this computer.`),
        el('button', {
          type: 'button', class: 'link-btn', title: 'Removes the key from this computer. Tutorials cannot be written with it until a key is added again.',
          onclick: async () => { if (applyWriter(await api(`/api/writer/key/${w}`, { method: 'DELETE' }))) draw(); },
        }, 'Remove')));
    } else {
      if (w === 'openrouter') {  // the easiest way first: one click and OpenRouter makes the key itself
        out.push(el('a', {
          class: 'btn primary writer-act', href: '/api/writer/openrouter/connect',
          title: 'Opens OpenRouter’s page. Approve there and you come back here connected; no key to copy.',
        }, 'Connect OpenRouter'));
      }
      const field = el('input', {
        type: 'password', class: 'menu-field', spellcheck: 'false', autocomplete: 'off', 'data-1p-ignore': true,
        placeholder: w === 'openrouter' ? 'or paste an OpenRouter API key' : 'paste your Anthropic API key',
        'aria-label': `${label} API key`,
      });
      const err = el('div', { class: 'writer-error', role: 'alert', hidden: true });
      const save = el('button', { type: 'button', class: 'btn', title: 'Tries the key with the provider, then keeps it on this computer.' }, 'Save Key');
      const send = async () => {
        if (save.getAttribute('aria-disabled') === 'true') return;
        if (!field.value.trim()) { err.textContent = 'Paste the key first.'; err.hidden = false; field.focus(); return; }
        busy(save, 'Checking…');
        const r = await fetch('/api/writer/key', {
          method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ writer: w, key: field.value }),
        });
        const body = await r.json().catch(() => ({}));
        save.removeAttribute('aria-disabled');
        save.textContent = 'Save Key';
        if (!r.ok) { err.textContent = body.error || 'The key could not be checked.'; err.hidden = false; field.focus(); return; }
        applyWriter(body);
        toast(body.checked || 'The key is saved.');
        draw();
      };
      save.addEventListener('click', send);
      field.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); send(); } });
      field.addEventListener('input', () => { err.hidden = true; });
      out.push(el('div', { class: 'folder-type writer-keytype' }, field, save), err);
      out.push(el('a', {
        class: 'writer-help', target: '_blank', rel: 'noopener',
        href: w === 'claude' ? 'https://console.anthropic.com/settings/keys' : 'https://openrouter.ai/settings/keys',
      }, `Get a key on ${w === 'claude' ? 'Anthropic’s console' : 'OpenRouter'}`));
    }
  }
  const usable = w === 'codex' ? st.codex.installed : !!st.keys[w];
  if (usable) out.push(modelPicker(w, draw));
  return out;
}


let modelListOpen = null;  // the writer whose model list stays open across a redraw

/** The model, as a button showing the one in force; it opens the list, searchable when it is long. */
function modelPicker(w, draw) {
  const known = writerModels[w];
  const chosen = writerState.models[w];
  const nameOf = id => known?.models.find(m => m.id === id)?.name || id;
  const current = chosen ? nameOf(chosen)
    : w === 'codex' ? 'Codex’s own default' : known?.default ? `${nameOf(known.default)} (recommended)` : 'Recommended';
  const head = el('button', {
    type: 'button', class: 'menu-item model-head', 'aria-expanded': 'false',
    title: 'The model that writes the cards. Press to pick another.',
  }, el('span', { class: 'writer-text' }, el('span', { class: 'writer-sub' }, 'Model'), el('span', { class: 'writer-name' }, current)),
     el('span', { class: 'menu-ico', html: ICONS.down }));
  const list = el('div', { class: 'model-list', hidden: true });
  const fill = query => {
    const q = query.trim().toLocaleLowerCase('en');
    const opts = (w === 'codex' ? [{ id: '', name: 'Codex’s own default', note: 'Whatever Codex picks for its users.' }] : [])
      .concat(known.models);
    const hits = q ? opts.filter(m => `${m.name} ${m.id}`.toLocaleLowerCase('en').includes(q)) : opts;
    list.querySelectorAll('.model-opt, .model-none').forEach(n => n.remove());
    if (!hits.length) list.append(el('div', { class: 'model-none' }, `No model matches “${query}”.`));
    const inForce = chosen || (w === 'codex' ? '' : known.default);
    for (const m of hits.slice(0, 60)) {
      const on = inForce === m.id;
      list.append(el('button', {
        type: 'button', class: 'menu-item model-opt', role: 'menuitemradio', 'aria-checked': String(on), title: m.id || null,
        onclick: async () => { modelListOpen = null; if (await putWriter({ for: w, model: m.id || null })) draw(); },
      }, el('span', { class: 'writer-tick', html: on ? ICONS.check : '' }),
         el('span', { class: 'writer-text' }, el('span', { class: 'writer-name' }, m.name),
            m.note ? el('span', { class: 'writer-sub' }, m.note) : null)));
    }
  };
  const open = () => {
    modelListOpen = w;
    head.setAttribute('aria-expanded', 'true');
    head.querySelector('.menu-ico').innerHTML = ICONS.up;
    list.hidden = false;
    if (known.models.length > 12) {
      const search = el('input', { type: 'text', class: 'menu-field', placeholder: 'search the models', 'aria-label': 'Search the models' });
      search.addEventListener('input', () => fill(search.value));
      list.prepend(search);
      queueMicrotask(() => search.focus({ preventScroll: true }));
    }
    fill('');
  };
  head.addEventListener('click', async () => {
    if (!list.hidden) {
      modelListOpen = null; list.hidden = true; list.replaceChildren();
      head.setAttribute('aria-expanded', 'false'); head.querySelector('.menu-ico').innerHTML = ICONS.down;
      return;
    }
    if (writerModels[w]) return open();
    head.querySelector('.menu-ico').innerHTML = ICONS.spinner;  // the list comes from the provider: a second or two
    writerModels[w] = await api(`/api/writer/models?writer=${w}`);
    modelListOpen = writerModels[w] ? w : null;
    draw();
  });
  if (known && modelListOpen === w) open();
  return el('div', { class: 'model-pick' }, head, list);
}

function segmented(label, options, value, onChange) {
  const wrap = el('div', { class: 'seg', role: 'group', 'aria-label': label });
  for (const o of options) {
    const b = el('button', { type: 'button', class: 'seg-btn', 'aria-pressed': String(o.id === value), title: o.hint || null }, o.label);
    b.addEventListener('click', () => {
      wrap.querySelectorAll('.seg-btn').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
      onChange(o.id);
    });
    wrap.append(b);
  }
  return wrap;
}

function ack(btn, text, ms = 1600) {
  const original = btn.innerHTML;
  btn.classList.add('acked');
  btn.innerHTML = `${ICONS.check}<span>${text}</span>`;
  setTimeout(() => { btn.classList.remove('acked'); btn.innerHTML = original; }, ms);
}

// ------------------------------------------------------------ upload

function initUpload() {
  const dz = document.getElementById('dropzone');
  const input = document.getElementById('file-input');
  dz.addEventListener('click', () => { if (!dz.classList.contains('busy')) input.click(); });
  dz.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); input.click(); } });
  input.addEventListener('change', () => { openIntake(input.files); input.value = ''; });

  let depth = 0;
  window.addEventListener('dragenter', e => { e.preventDefault(); depth++; dz.classList.add('drag'); });
  window.addEventListener('dragleave', () => { if (--depth <= 0) { depth = 0; dz.classList.remove('drag'); } });
  window.addEventListener('dragover', e => e.preventDefault());
  window.addEventListener('drop', e => {
    e.preventDefault();
    depth = 0;
    dz.classList.remove('drag');
    openIntake(e.dataTransfer.files);
  });
}

// ------------------------------------------------------------ record

/**
 * Meetings are recorded by the tray recorder beside the clock (tray.pyw), not by this page: it keeps
 * recording through a closed or reloaded browser. This pane only brings that recorder up.
 */
let intakeTab = 'record';

function initRecord() {
  const tabs = { record: document.getElementById('tab-record'), upload: document.getElementById('tab-upload') };
  for (const [name, el_] of Object.entries(tabs)) {
    el_.addEventListener('click', () => {
      intakeTab = name;
      for (const [n, b] of Object.entries(tabs)) b.setAttribute('aria-pressed', String(n === name));
      layoutIntakeCard();
    });
  }
  renderRecord();
  layoutIntakeCard();
}

function renderRecord() {
  const label = '<span>Open the Recorder</span>';
  // the answer is said in place, under the button that asked
  const note = el('div', { class: 'option-hint', role: 'status', hidden: true });
  const open = el('button', {
    type: 'button', class: 'btn primary', title: 'Opens the recorder beside the clock.', html: label,
    onclick: async () => {
      if (open.getAttribute('aria-disabled') === 'true') return;
      open.setAttribute('aria-disabled', 'true');  // never `disabled`: the press is answered in the button
      open.innerHTML = `${label}${ICONS.spinner}`;
      note.hidden = true;
      let res = null;
      try {
        const r = await fetch('/api/recorder/show', { method: 'POST' });
        if (r.ok) res = await r.json();
      } catch { /* reported below */ }
      open.removeAttribute('aria-disabled');
      open.innerHTML = label;
      note.classList.toggle('required', !res);
      note.textContent = !res ? "Voice to Text's recorder could not be opened."
        : res.started ? 'The recorder is starting beside the clock.'
          : 'The recorder is open beside the clock.';
      note.hidden = false;
    },
  });
  document.getElementById('record').replaceChildren(
    el('div', { class: 'dz-hint' }, 'Meetings are recorded by the recorder beside the clock.'),
    el('div', { class: 'record-actions' }, open),
    note);
}

function languageSelect(value, onChange) {
  const common = [...new Set([browserLanguage(), ...state.config.quickLanguages])].filter(c => c !== 'auto');
  return el('select', { class: 'field', 'aria-label': 'Language', onchange: e => onChange(e.target.value) },
    el('option', { value: 'auto', selected: value === 'auto' }, 'Auto-detect'),
    el('optgroup', { label: 'Common' },
      common.map(c => el('option', { value: c, selected: value === c }, langName(c)))),
    el('optgroup', { label: 'All languages' }, state.config.languages
      .map(c => [c, langName(c)])
      .sort((a, b) => a[1].localeCompare(b[1]))
      .map(([c, name]) => el('option', { value: c, selected: value === c }, name))));
}

/** The language the browser is set to, when Whisper knows it. */
function browserLanguage() {
  const code = (navigator.language || '').split('-')[0].toLowerCase();
  return state.config.languages.includes(code) ? code : 'auto';
}

function readDuration(file) {
  return new Promise(resolve => {
    const audio = new Audio();
    const url = URL.createObjectURL(file);
    const done = value => { URL.revokeObjectURL(url); resolve(value); };
    audio.addEventListener('loadedmetadata', () => done(isFinite(audio.duration) ? audio.duration : 0));
    audio.addEventListener('error', () => done(0));
    audio.preload = 'metadata';
    audio.src = url;
  });
}

/** The quality picker: one card per model, with what it is for and what it will cost this file. */
function qualityRadios(choice, seconds, onChange) {
  return el('div', { class: 'radios' }, state.config.models.map(m => {
    const on = choice.model === m.id;
    return el('button', {
      type: 'button', class: `radio${on ? ' on' : ''}`, 'aria-pressed': String(on),
      onclick: () => { choice.model = m.id; onChange(); },
    },
      el('span', { class: 'radio-title' }, m.label,
        el('span', { class: 'radio-time' }, seconds
          ? `≈ ${estimateMinutes(seconds, m.id, choice)} min`
          : `≈ ${m.minutesPerHour} min per hour`)),
      el('span', { class: 'radio-hint' }, m.downloaded
        ? m.hint
        : `${m.hint} Downloads ${m.size} the first time you use it.`));
  }));
}

/** What speaker detection alone will cost for a recording of this length. */
function speakerMinutes(seconds) {
  if (!seconds) return '';
  const minutes = Math.max(1, Math.round(seconds / 3600 * state.config.diarizationMinutesPerHour));
  return `About ${minutes} min for this recording.`;
}

function estimateMinutes(seconds, model, choice) {
  const hours = seconds / 3600;
  const perHour = state.config.models.find(m => m.id === model)?.minutesPerHour ?? 45;
  const extra = state.config.diarizationMinutesPerHour * speakerRuns(choice);
  return Math.max(1, Math.round(hours * (perHour + extra)));
}

/**
 * How many times the speaker model will run. On a file we recorded ourselves it runs once per side
 * the person said held more than one person, so most often not at all: the channels answer the rest
 * outright. On any other file it runs once, unless the whole recording is one person.
 */
function speakerRuns(choice) {
  if (choice.sourceMap) return (choice.splitMic ? 1 : 0) + (choice.splitFar ? 1 : 0);
  return choice.speakers === '1' ? 0 : 1;
}

/**
 * How many people are on a recording the channels cannot answer for: a dropped file, or one of our
 * own with a single source on it. Left unanswered in the intake on purpose, so Start has to stop
 * for it.
 */
function speakersPick(choice, onChange, labelId, hintId, missing = false) {
  return el('div', {
    class: `seg speakers-pick${missing ? ' missing' : ''}`,
    role: 'group', 'aria-labelledby': labelId, 'aria-describedby': hintId,
  }, state.config.speakers.map(o => el('button', {
    type: 'button', class: 'seg-btn', 'aria-pressed': String(choice.speakers === o.id),
    onclick: () => { choice.speakers = o.id; onChange(); },
  }, o.label)));
}

/**
 * Our own recordings put the microphone on one channel and this computer on the other, so which
 * source a line came from is read off the file instead of being guessed. The one thing a channel
 * cannot say is whether a side held more than one person, and the person who was there knows: these
 * two toggles ask only that. Leaving both off is the good answer, because then no model runs.
 */
function sidesPick(choice, onChange) {
  const wrap = el('div', { class: 'checks', role: 'group', 'aria-label': 'Sides that held more than one person' });
  // Name the finding before asking anything. Two empty boxes read as work left undone, and "labelled
  // from the channels" states a result without saying what was found: the two channels are the
  // evidence, so they are said out loud.
  wrap.append(el('div', { class: 'check-lead' },
    'Two channels were recorded: your microphone on one, what this computer played on the other. '
    + 'Every line is named from the side it came in on, so no model runs. Tick a side only if more '
    + 'than one person was on it.'));
  for (const [key, label] of [['splitMic', 'More than one person on my side'],
                              ['splitFar', 'More than one person on the other side']]) {
    // a real tick box, not a pressed button: this is a yes or no about the recording, and a button
    // that happens to look chosen reads as a default somebody picked for you
    const box = el('input', { type: 'checkbox', 'data-side': key });
    box.checked = !!choice[key];
    box.addEventListener('change', () => {
      choice[key] = box.checked;
      onChange();
      // the panel is usually rebuilt around this box; the keyboard has to land back on it
      if (!box.isConnected) document.querySelector(`.check input[data-side="${key}"]`)?.focus();
    });
    wrap.append(el('label', { class: 'check' }, box, el('span', {}, label)));
  }
  return wrap;
}

/** What the answer costs. The lead-in above the boxes already says where the labels come from. */
function sidesNote(seconds, choice) {
  const runs = speakerRuns(choice);
  if (!runs) return 'No speaker model runs, so this takes seconds.';
  const side = runs === 2 ? 'each side' : 'that one side';
  if (!seconds) return `The model listens to ${side} on its own.`;
  const minutes = Math.max(1, Math.round(seconds / 3600 * state.config.diarizationMinutesPerHour * runs));
  return `About ${minutes} min: the model listens to ${side} on its own.`;
}

/**
 * A blocked action must say what is blocking it. The group that is still unanswered is brought into
 * view, shaken once (its class carries the animation), given the keyboard, and its hint is announced.
 */
function flagMissing(group) {
  if (!group) return;
  group.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  (group.querySelector('[aria-pressed], input, select') || group).focus({ preventScroll: true });
}

/** The card holds two panes and the intake; exactly one of the three is on screen. */
let intakeOpen = false;
function layoutIntakeCard() {
  document.getElementById('intake-tabs').hidden = intakeOpen;
  document.getElementById('dropzone').hidden = intakeOpen || intakeTab !== 'upload';
  document.getElementById('record').hidden = intakeOpen || intakeTab !== 'record';
}

/** Everything that changes the result is asked once, here, before the work starts. */
async function openIntake(fileList) {
  const all = [...fileList];
  const files = all.filter(f => /^(audio|video)\//.test(f.type) || AUDIO_EXT.test(f.name));
  if (!files.length) {
    if (all.length) toast('Only audio or video files can be transcribed.', true);
    return;
  }
  const box = document.getElementById('intake');
  const choice = {
    language: prefs.language || browserLanguage(),
    model: prefs.model,
    // left unset so Start cannot be pressed past it: the person uploading knows how many people
    // were talking
    speakers: null,
  };
  if (!state.config.models.some(m => m.id === choice.model)) choice.model = state.config.models[0].id;

  const durations = await Promise.all(files.map(readDuration));
  const total = durations.reduce((a, b) => a + b, 0);
  let pressedEarly = false;  // nothing is marked missing until the reader actually presses Start

  const render = () => {
    const missing = pressedEarly && !choice.speakers;
    const list = el('ul', { class: 'intake-files' }, files.map((f, i) => el('li', {},
      el('span', { class: 'intake-file' }, f.name),
      el('span', { class: 'intake-dur' }, durations[i] ? fmtDuration(durations[i]) : ''))));

    const language = languageSelect(choice.language, value => { choice.language = value; render(); });

    const quality = qualityRadios(choice, total, () => { prefs.model = choice.model; savePrefs(); render(); });

    const speakerField = el('div', { class: 'field-row' },
      el('div', { class: 'caption', id: 'intake-speakers-label' }, 'How many people are speaking?'),
      speakersPick(choice, render, 'intake-speakers-label', 'intake-speakers-hint', missing),
      el('div', {
        class: `option-hint${missing ? ' required' : ''}`, id: 'intake-speakers-hint',
        role: missing ? 'alert' : null,
      }, `${missing ? 'Required. ' : ''}Telling it the number gives far cleaner speaker labels than guessing.`));

    box.replaceChildren(
      el('div', { class: 'intake-title' }, plural(files.length, 'file')),
      list,
      el('div', { class: 'field-row' }, el('div', { class: 'caption' }, 'Language'), language),
      el('div', { class: 'field-row' }, el('div', { class: 'caption' }, 'Quality'), quality),
      speakerField,
      el('div', { class: 'intake-actions' },
        el('button', {
          type: 'button', class: 'btn primary', 'aria-disabled': choice.speakers ? null : 'true',
          title: choice.speakers
            ? 'Uploads the files and starts transcribing them on this computer.'
            : 'Pick the number of speakers first',
          onclick: e => {
            if (!choice.speakers) {  // pressing it is how the reader finds out what is still missing
              pressedEarly = true;
              render();
              flagMissing(box.querySelector('.speakers-pick'));
              return;
            }
            startUpload(files, choice, e.currentTarget);
          },
        }, 'Start'),
        // a dropped file has not been copied anywhere yet, so closing this does drop it
        btn('', 'Cancel', closeIntake, '', 'Discards these files without transcribing them.')));
  };

  render();
  box.hidden = false;
  intakeOpen = true;
  layoutIntakeCard();
}

function closeIntake() {
  document.getElementById('intake').hidden = true;
  document.getElementById('intake').replaceChildren();
  intakeOpen = false;
  layoutIntakeCard();
}

async function startUpload(files, choice, button) {
  button.disabled = true;
  button.textContent = `Uploading ${plural(files.length, 'file')}…`;
  const fd = new FormData();
  files.forEach(f => fd.append('files', f));
  fd.append('model', choice.model);
  fd.append('language', choice.language);
  fd.append('speakers', choice.speakers);
  const res = await api('/api/recordings', { method: 'POST', body: fd });
  if (!res) {
    button.disabled = false;
    button.textContent = 'Start';
    return;
  }
  prefs.language = choice.language;
  savePrefs();
  closeIntake();
  toast(`${plural(res.length, 'recording')} added to the queue.`);
  await refresh();
  revealCard(res[0].id);
}

/**
 * The work starts in the list, which may be far from the control that started it — the sidebar sits
 * beside a page that can be thousands of lines long. Take the page to the card that just appeared
 * and mark it, so starting a job never looks like nothing happened.
 */
function revealCard(id) {
  const c = state.cards.get(id);
  if (!c) return;
  const bar = document.querySelector('.topbar');
  const gap = (bar ? bar.getBoundingClientRect().height : 0) + 20;  // the card clears the pinned bar
  const top = c.el.getBoundingClientRect().top + window.scrollY - gap;
  const far = Math.abs(window.scrollY - top) > window.innerHeight * 1.5;
  window.scrollTo({ top: Math.max(0, top), behavior: far ? 'auto' : 'smooth' });
  c.el.classList.add('flash');
  setTimeout(() => c.el.classList.remove('flash'), 1600);
}

// ------------------------------------------------------------ the video player

/**
 * A screen recording is watched, so its controls are the ones every person already knows: YouTube's.
 * They live ON the picture (bottom gradient, red scrubber, controls that fade while it plays), and
 * they are the card's ONLY transport, never a second copy beside the one in the header.
 *
 * The control objects keep the names `wireTransport` expects (`playBtn`, `seek`, `time`, `muteBtn`,
 * `volume`), so every behaviour the audio player already has — the rate-aware clock, the highlight
 * that follows playback, the sentence steppers — works here with no second implementation.
 */
const YT_HIDE_MS = 3000;
const NUDGE_WINDOW_MS = 900;  // presses inside this add up, the way YouTube counts 10, 20, 30

/** Back to zero, without changing whether it is playing: the reader asked to start over, not to stop. */
function toStart(c) {
  c.audio.currentTime = 0;
  c.stepUntil = 0;  // the sentence stepper starts counting from the first line again
  highlight(c);
}

/** Move by seconds, clamped, and say so on the side of the picture the move went to. */
function nudge(c, secs) {
  const a = c.audio;
  // an unknown duration must not become the ceiling, or forward seeking silently does nothing
  const cap = isFinite(a.duration) ? a.duration : Infinity;
  a.currentTime = Math.max(0, Math.min(cap, a.currentTime + secs));
  if (!c.ytBox) return;
  const side = secs < 0 ? 'back' : 'fwd';
  const fresh = c.nudgeSide !== side || Date.now() > (c.nudgeUntil || 0);
  c.nudgeTotal = (fresh ? 0 : c.nudgeTotal) + Math.abs(secs);
  c.nudgeSide = side;
  c.nudgeUntil = Date.now() + NUDGE_WINDOW_MS;
  const mark = side === 'back' ? c.backMark : c.fwdMark;
  const other = side === 'back' ? c.fwdMark : c.backMark;
  other.classList.remove('show');  // one side at a time, or a flip leaves the old one hanging
  mark.querySelector('.yt-mark-text').textContent = `${c.nudgeTotal} seconds`;
  mark.classList.add('show');
  clearTimeout(c.nudgeTimer);
  c.nudgeTimer = setTimeout(() => { c.backMark.classList.remove('show'); c.fwdMark.classList.remove('show'); },
    NUDGE_WINDOW_MS);
}

function buildVideoPlayer(c, rec, picture = null) {
  const a = c.audio;
  const icon = (name, label, onclick, cls = '') => el('button', {
    type: 'button', class: `yt-btn ${cls}`, 'aria-label': label, title: label, html: ICONS[name], onclick,
  });

  c.playBtn = icon('play', 'Play', () => (a.paused ? a.play() : a.pause()));
  c.toStart = icon('toStart', 'Back to the start', () => toStart(c));
  c.back10 = icon('back10', 'Back 10 seconds', () => nudge(c, -10));
  c.fwd10 = icon('fwd10', 'Forward 10 seconds', () => nudge(c, 10));
  const mark = side => el('div', { class: `yt-mark yt-mark-${side}`, 'aria-hidden': 'true' },
    el('div', { class: 'yt-mark-inner' },
      el('span', { class: 'yt-mark-arrows', html: side === 'back' ? ICONS.rewind : ICONS.forward }),
      el('span', { class: 'yt-mark-text' }, '10 seconds')));
  c.backMark = mark('back');
  c.fwdMark = mark('fwd');
  c.cap = el('div', { class: 'yt-cap', 'aria-live': 'off' });
  c.capBtn = el('button', {
    type: 'button', class: 'yt-btn yt-cc', 'aria-pressed': String(prefs.captions !== false),
    title: 'Subtitles: show the line being spoken on the picture', 'aria-label': 'Subtitles',
    html: ICONS.cc, onclick: () => setCaptions(c, !c.ytBox.classList.contains('cc-on')),
  });
  c.prevBtn = icon('prevLine', 'Previous line', () => stepLine(c, -1));
  c.nextBtn = icon('nextLine', 'Next line', () => stepLine(c, 1));
  c.muteBtn = icon('volume', 'Mute', () => { a.muted = !a.muted; });
  c.volume = el('input', {
    type: 'range', class: 'yt-vol', min: '0', max: '100', value: '100', step: '1', 'aria-label': 'Volume',
  });
  c.time = el('span', { class: 'yt-time' }, '0:00 / 0:00');

  c.seek = el('input', {
    type: 'range', class: 'yt-range', min: '0', max: '1000', value: '0', step: '1',
    'aria-label': 'Position in the recording',
  });
  c.ytBuffer = el('div', { class: 'yt-buffer' });
  c.ytCuts = el('div', { class: 'yt-cuts', 'aria-hidden': 'true' });
  const bar = el('div', { class: 'yt-scrub' },
    el('div', { class: 'yt-track' }, c.ytBuffer, el('div', { class: 'yt-played' }), c.ytCuts,
      el('div', { class: 'yt-knob' })),
    c.seek);

  c.ytMenu = el('div', { class: 'yt-menu', hidden: true, role: 'listbox', 'aria-label': 'Playback speed' });
  // the rate itself is the button: one menu behind it, so a gear opening a list of one thing is a
  // step that buys nothing
  c.speedBtn = el('button', {
    type: 'button', class: 'yt-btn yt-rate', 'aria-haspopup': 'listbox', 'aria-expanded': 'false',
    title: 'Playback speed', 'aria-label': 'Playback speed', onclick: () => toggleVideoSpeed(c),
  }, '1x');
  c.audio.addEventListener('ratechange', () => { c.speedBtn.textContent = `${c.audio.playbackRate}x`; });
  const full = icon('fullscreen', 'Full screen', () => toggleFullscreen(c));
  c.downloadBtn = el('a', {  // the card keeps the file name on it as the title changes
    class: 'yt-btn', href: `/api/recordings/${rec.id}/audio`, download: '',
    title: 'Download this recording', 'aria-label': 'Download this recording', html: ICONS.download,
    onclick: e => { if (saveTo.path) { e.preventDefault(); saveFile(c, 'media'); } },
  });

  // a package brought no sound: its screens and subtitles play on a silent track the server makes,
  // so there is nothing to turn up and no sound file to download
  const silent = !rec.file_name && rec.capture === 'package';
  if (silent) c.downloadBtn.hidden = true;

  c.ytBig = el('button', {
    type: 'button', class: 'yt-big', 'aria-label': 'Play', html: ICONS.play,
    onclick: () => { a.play(); bezel(c, 'play'); },
  });
  // YouTube's answer to a press on the picture: the action's icon swells out of the centre and fades
  c.bezel = el('div', { class: 'yt-bezel', 'aria-hidden': 'true' });

  // a workday session's sound has no picture: its screens are shown in the video's place, and the
  // sound plays from an <audio> beside them, under the same controls
  c.ytBox = el('div', { class: 'yt paused', tabindex: '0' },
    picture, a,
    el('div', {
      class: 'yt-click',
      onclick: () => {
        const starting = a.paused;
        starting ? a.play() : a.pause();
        bezel(c, starting ? 'play' : 'pause');
      },
      // the sides jump ten seconds, the middle goes full screen: YouTube's own split
      ondblclick: e => {
        const r = e.currentTarget.getBoundingClientRect();
        const at = (e.clientX - r.left) / r.width;
        if (at < .35) nudge(c, -10);
        else if (at > .65) nudge(c, 10);
        else toggleFullscreen(c);
      },
    }),
    c.backMark, c.fwdMark, c.cap,
    c.ytBig, c.bezel,
    el('div', { class: 'yt-shade' }),
    c.ytMenu,
    el('div', { class: 'yt-bar' },
      bar,
      el('div', { class: 'yt-row' },
        c.toStart, c.back10, c.playBtn, c.fwd10, c.prevBtn, c.nextBtn,
        silent ? el('span', { class: 'yt-nosound' }, 'No sound')
          : el('div', { class: 'yt-volwrap' }, c.muteBtn, c.volume),
        c.time,
        el('div', { class: 'yt-gap' }),
        c.capBtn, c.speedBtn, c.downloadBtn, full)));

  // the controls fade while it plays and come back on the smallest movement, as they do on YouTube
  const wake = () => {
    c.ytBox.classList.add('awake');
    clearTimeout(c.ytIdle);
    c.ytIdle = setTimeout(() => { if (!a.paused) c.ytBox.classList.remove('awake'); }, YT_HIDE_MS);
  };
  for (const ev of ['pointermove', 'pointerdown', 'focusin']) c.ytBox.addEventListener(ev, wake);
  c.ytBox.addEventListener('pointerleave', () => { if (!a.paused) c.ytBox.classList.remove('awake'); });
  for (const ev of ['play', 'pause', 'ended']) a.addEventListener(ev, () => {
    c.ytBox.classList.toggle('paused', a.paused || a.ended);
    wake();
  });
  a.addEventListener('progress', () => paintBuffer(c));
  a.addEventListener('timeupdate', () => paintBuffer(c));
  // the red bar and the knob read --played off the box: a sibling cannot see the range's own value
  const paintPos = () => {
    const dur = isFinite(a.duration) ? a.duration : 0;
    const pct = c.seeking ? c.seek.value / 10 : (dur ? a.currentTime / dur * 100 : 0);
    c.ytBox.style.setProperty('--played', `${pct}%`);
  };
  for (const ev of ['timeupdate', 'seeked', 'durationchange', 'loadedmetadata']) a.addEventListener(ev, paintPos);
  c.seek.addEventListener('input', paintPos);
  paintPos();
  c.ytBox.addEventListener('keydown', e => {
    if (e.target !== c.ytBox) return;  // a slider handles its own arrows
    if (e.key === ' ' || e.key === 'k') { e.preventDefault(); a.paused ? a.play() : a.pause(); }
    if (e.key === 'ArrowRight') { e.preventDefault(); a.currentTime += 5; }
    if (e.key === 'ArrowLeft') { e.preventDefault(); a.currentTime -= 5; }
    if (e.key === 'f') { e.preventDefault(); toggleFullscreen(c); }
    if (e.key === 'm') { e.preventDefault(); a.muted = !a.muted; }
    if (e.key === 'Escape' && !c.ytMenu.hidden) { e.preventDefault(); closeVideoSpeed(c); }
  });
  setCaptions(c, prefs.captions !== false);  // on by default, and the choice is remembered
  wake();
  return el('div', { class: 'rec-video-wrap' }, c.ytBox);
}

/** The icon of what a press on the picture just did, swelling and fading in the centre. */
function bezel(c, name) {
  const b = c.bezel;
  b.innerHTML = ICONS[name];
  b.classList.remove('pop');
  void b.offsetWidth;  // restart the animation when presses follow each other
  b.classList.add('pop');
}

/** How much is already downloaded, drawn behind the played part, exactly like YouTube's grey band. */
function paintBuffer(c) {
  const a = c.audio;
  const dur = isFinite(a.duration) ? a.duration : 0;
  if (!dur || !a.buffered.length) return;
  let end = 0;
  for (let i = 0; i < a.buffered.length; i++) {
    if (a.buffered.start(i) <= a.currentTime) end = Math.max(end, a.buffered.end(i));
  }
  c.ytBuffer.style.width = `${Math.min(100, end / dur * 100)}%`;
}

/** Subtitles on or off, for every video card at once: it is a preference, not a per-card setting. */
function setCaptions(c, on) {
  c.ytBox.classList.toggle('cc-on', on);
  c.capBtn.setAttribute('aria-pressed', String(on));
  if (prefs.captions !== on) { prefs.captions = on; savePrefs(); }
  for (const other of state.cards.values()) {
    if (other !== c && other.ytBox) {
      other.ytBox.classList.toggle('cc-on', on);
      other.capBtn.setAttribute('aria-pressed', String(on));
    }
  }
}

function closeVideoSpeed(c) {
  c.ytMenu.hidden = true;
  c.speedBtn.setAttribute('aria-expanded', 'false');
  document.removeEventListener('pointerdown', c.ytAway, true);
  c.ytAway = null;
}

function toggleVideoSpeed(c) {
  const open = !c.ytMenu.hidden;
  if (open) return closeVideoSpeed(c);
  c.ytMenu.hidden = false;
  c.speedBtn.setAttribute('aria-expanded', 'true');
  // a press anywhere else puts it away, the video and its own controls included
  c.ytAway = e => {
    if (c.ytMenu.contains(e.target) || c.speedBtn.contains(e.target)) return;
    closeVideoSpeed(c);
  };
  document.addEventListener('pointerdown', c.ytAway, true);
  c.ytMenu.replaceChildren(
    ...SPEEDS.map(rate => el('button', {
      type: 'button', class: 'yt-menu-item', role: 'option',
      'aria-selected': String(c.audio.playbackRate === rate),
      onclick: () => { c.audio.playbackRate = rate; closeVideoSpeed(c); },
    }, `${rate}x`)));
  // the tick marks the current speed; no focus ring on it, the menu was opened with the pointer
  (c.ytMenu.querySelector('[aria-selected="true"]') || c.ytMenu.querySelector('.yt-menu-item'))
    ?.scrollIntoView({ block: 'nearest' });
}

function toggleFullscreen(c) {
  if (document.fullscreenElement === c.ytBox) document.exitFullscreen();
  else c.ytBox.requestFullscreen?.();
}

/** The audio card's own transport: the bar in the pinned header, with the waveform. */
/**
 * A session's screens as the player's picture: the last screen kept at or before the playhead, so
 * playing, seeking, jumping ten seconds or to a line shows what was on screen then. Which screen it
 * is, and when, sits in the picture's corner, the way a video carries its own time.
 */
function sessionScreens(c, rec) {
  const img = el('img', { class: 'rec-video shot-frame', alt: 'The screen at this moment of the session', decoding: 'async' });
  const tag = el('span', { class: 'shot-tag' }, 'Loading the screens…');
  const box = el('div', { class: 'shot-pic' }, img, tag);
  let secs = [], names = [], at = -1;
  const show = i => {
    if (i === at || i < 0 || i >= names.length) return;
    at = i;
    img.src = `/api/recordings/${rec.id}/frames/${names[i]}`;
    tag.textContent = `Screen ${i + 1} of ${names.length} · ${fmtClock(secs[i])}`;
  };
  const follow = () => {
    const t = c.audio.currentTime || 0;
    let lo = 0, hi = secs.length - 1, best = 0;
    while (lo <= hi) { const mid = (lo + hi) >> 1; if (secs[mid] <= t) { best = mid; lo = mid + 1; } else hi = mid - 1; }
    show(best);
  };
  fetch(`/api/recordings/${rec.id}/frames`).then(r => (r.ok ? r.json() : null)).then(list => {
    names = list?.frames || [];
    secs = names.map(n => Number(/f_(\d+)/.exec(n)[1]) - 1);
    if (!names.length) {
      box.classList.add('empty');
      tag.textContent = list?.gone
        ? 'The screens of this session have expired: a session keeps them a week unless it is turned into a tutorial.'
        : 'No screens were kept for this session.';
      return;
    }
    show(0);
    for (const ev of ['timeupdate', 'seeked']) c.audio.addEventListener(ev, follow);
  });
  return box;
}

function buildAudioTransport(c, rec) {
  c.playBtn = el('button', {
    type: 'button', class: 'btn player-btn icon-only', title: 'Play', 'aria-label': 'Play',
    html: ICONS.play, onclick: () => (c.audio.paused ? c.audio.play() : c.audio.pause()),
  });
  c.toStart = el('button', {
    type: 'button', class: 'btn player-btn icon-only', title: 'Back to the start',
    'aria-label': 'Back to the start', html: ICONS.toStart, onclick: () => toStart(c),
  });
  c.back10 = el('button', {
    type: 'button', class: 'btn player-btn icon-only', title: 'Back 10 seconds',
    'aria-label': 'Back 10 seconds', html: ICONS.back10, onclick: () => nudge(c, -10),
  });
  c.fwd10 = el('button', {
    type: 'button', class: 'btn player-btn icon-only', title: 'Forward 10 seconds',
    'aria-label': 'Forward 10 seconds', html: ICONS.fwd10, onclick: () => nudge(c, 10),
  });
  c.prevBtn = el('button', {
    type: 'button', class: 'btn player-btn icon-only', title: 'Jump to the previous line',
    'aria-label': 'Previous line', html: ICONS.prevLine, onclick: () => stepLine(c, -1),
  });
  c.nextBtn = el('button', {
    type: 'button', class: 'btn player-btn icon-only', title: 'Jump to the next line',
    'aria-label': 'Next line', html: ICONS.nextLine, onclick: () => stepLine(c, 1),
  });
  c.seek = el('input', {
    type: 'range', class: 'player-seek', min: '0', max: '1000', value: '0', step: '1',
    'aria-label': 'Position in the recording', title: 'Drag to move through the recording',
  });
  // the waveform is painted behind the range: two identical bar sets, the accent one clipped to --played
  c.waveRest = el('div', { class: 'wave-layer wave-rest', 'aria-hidden': 'true' });
  c.wavePlayed = el('div', { class: 'wave-layer wave-played', 'aria-hidden': 'true' });
  c.waveCuts = el('div', { class: 'wave-cuts', 'aria-hidden': 'true' });
  c.wave = el('div', { class: 'player-wave' }, c.waveRest, c.wavePlayed, c.waveCuts, c.seek);
  c.time = el('span', { class: 'player-time' }, '0:00 / 0:00');
  c.muteBtn = el('button', {
    type: 'button', class: 'btn player-btn icon-only', title: 'Mute', 'aria-label': 'Mute',
    html: ICONS.volume, onclick: () => { c.audio.muted = !c.audio.muted; },
  });
  c.volume = el('input', {
    type: 'range', class: 'player-volume', min: '0', max: '100', value: '100', step: '1',
    'aria-label': 'Volume', title: 'Volume',
  });
  // the bar opens on hover, but the button alone still does the job on a touch screen
  c.volumeWrap = el('div', { class: 'player-pop' }, c.muteBtn, el('div', { class: 'pop-panel' }, c.volume));
  c.speedBtn = el('button', {
    type: 'button', class: 'btn player-btn', 'aria-haspopup': 'listbox', 'aria-expanded': 'false',
    title: 'Playback speed: play the recording slower or faster', onclick: e => openSpeedMenu(c, e.currentTarget),
  }, '1x');
  c.downloadBtn = el('a', {
    class: 'btn player-btn icon-only', href: `/api/recordings/${rec.id}/audio`, download: '',
    title: 'Download the audio file to your computer', 'aria-label': 'Download the audio file',
    html: ICONS.download,
    onclick: e => { if (saveTo.path) { e.preventDefault(); saveFile(c, 'media'); } },
  });
  // the picture sits in the card's body; the transport stays in the pinned header either way
  c.player = el('div', { class: 'player' },
    rec.has_video ? null : c.audio,
    c.toStart, c.back10, c.playBtn, c.fwd10, c.prevBtn, c.nextBtn, c.wave, c.time, c.volumeWrap,
    c.speedBtn, c.downloadBtn);
  ownTooltip(c.playBtn, c.toStart, c.back10, c.fwd10, c.prevBtn, c.nextBtn, c.seek, c.muteBtn, c.speedBtn,
    c.downloadBtn, c.volume);
  hoverOpens(c.volumeWrap);
  hoverOpens(c.speedBtn, {
    open: () => {
      if (openMenu?.trigger === c.speedBtn) return;
      openSpeedMenu(c, c.speedBtn);  // the ladder opens below, the tooltip sits above: no collision
      // the menu lives on <body>, so it needs its own exit: leaving it closes it again
      openMenu?.el.addEventListener('pointerleave', e => {
        if (e.pointerType !== 'touch') setTimeout(() => closeSpeed(c), 220);
      });
    },
    close: () => closeSpeed(c),
    isOpen: () => openMenu?.trigger === c.speedBtn,
  });
}

// ------------------------------------------------------------ cards

function createCard(rec) {
  const c = { id: rec.id, segs: [], fetching: false, activeIdx: -1, expanded: false, actionsFor: null, busy: false };
  c.title = el('h2', { class: 'rec-title', title: 'Click to rename (the audio file is renamed too)' });
  c.title.addEventListener('click', () => startRename(c));
  c.renameBtn = el('button', {
    type: 'button', class: 'icon-btn', 'aria-label': 'Rename recording', title: 'Rename (the audio file is renamed too)',
    html: ICONS.pencil, onclick: () => startRename(c),
  });
  // language and model, on the title row after the date; the file name is not shown (2026-12-01)
  c.meta = el('span', { class: 'rec-meta' });
  // how long it is, beside the name it belongs to: the first thing asked of a recording in a list
  c.length = el('span', { class: 'rec-length' });
  c.date = el('span', { class: 'rec-date' });
  c.chip = el('span', { class: 'chip' });
  // Our own transport. Chrome's native controls carry a ⋮ menu that repeats speed and download, and
  // since Chrome 153 no pseudo-element can hide it, so the element plays with no controls of its own.
  // A screen recording has to be seen, not only heard. Same transport either way: a video element
  // has the whole HTMLMediaElement API, so only where it sits on the card changes.
  // 'none' until the card comes near the screen (nearScreen): Chrome opens at most six connections to
  // this server, and twenty players asking at once kept the visible one black for seconds
  c.audio = el(rec.has_video ? 'video' : 'audio', {
    preload: 'none', playsinline: true, class: rec.has_video ? 'rec-video' : null,
    src: `/api/recordings/${rec.id}/audio`,
  });
  nearScreen.observe(c.audio);
  // The reload when a recording closes can land while the server is still closing the file; the
  // element then holds a network error, shows the picture and never plays (2026-12-03). A finished
  // recording whose file failed to load is asked for again, a few times, a little later each time.
  c.loadTries = 0;
  c.audio.addEventListener('error', () => {
    const now = state.recs.get(rec.id);
    if (!now || now.live || now.status === 'recording' || c.loadTries >= 5) return;
    c.loadTries += 1;
    setTimeout(() => { if (c.audio.error) c.audio.load(); }, 800 * c.loadTries);
  });
  c.audio.addEventListener('loadedmetadata', () => { c.loadTries = 0; });
  // a recording with a picture is watched, so it carries the video player instead of the bar; so
  // does a workday session, whose picture is its screens
  const screens = ['session', 'package'].includes(rec.capture) ? sessionScreens(c, rec) : null;
  const media = rec.has_video || screens ? buildVideoPlayer(c, rec, screens) : (buildAudioTransport(c, rec), null);
  wireTransport(c);
  c.audio.addEventListener('timeupdate', () => highlight(c));
  // hidden lines are skipped in playback, so the two never disagree
  for (const ev of ['timeupdate', 'seeked']) c.audio.addEventListener(ev, () => skipCuts(c));
  for (const ev of ['loadedmetadata', 'durationchange']) c.audio.addEventListener(ev, () => paintCuts(c));
  const markPlaying = () => {
    c.transcript.querySelector('.ts.playing')?.classList.remove('playing');
    if (!c.audio.paused && c.activeIdx >= 0) c.transcript.children[c.activeIdx]?.querySelector('.ts')?.classList.add('playing');
  };
  c.audio.addEventListener('play', markPlaying);
  c.audio.addEventListener('pause', markPlaying);
  c.audio.addEventListener('timeupdate', markPlaying);
  c.audio.addEventListener('play', () => {  // pressing play is a request to be followed again
    followPausedUntil = 0;
    followLine(c, c.transcript.children[c.activeIdx]);
  });
  c.fill = el('div', { class: 'fill' });
  c.bar = el('div', { class: 'bar' }, c.fill);
  c.progressText = el('div', { class: 'progress-text' });
  // waiting.md: the fixed line is the status, the changing line beside it is company and is hidden
  // from assistive tech so a reader is not interrupted every few seconds
  c.progressAside = el('div', { class: 'progress-aside', 'aria-hidden': 'true' });
  c.progress = el('div', { class: 'progress', hidden: true }, c.bar, c.progressText, c.progressAside);
  c.error = el('div', { class: 'error-box', hidden: true });
  c.transcript = el('div', { class: 'transcript collapsed' });
  c.note = el('div', { class: 'transcript-note', hidden: true });
  c.expand = el('button', { type: 'button', class: 'btn small-btn expand', hidden: true, onclick: () => toggleExpand(c) });
  c.actions = el('div', { class: 'rec-actions' });
  c.panel = el('div', { class: 'inline-panel', hidden: true });
  c.speakerBar = el('div', { class: 'speakers' });
  c.hiddenToggle = el('button', {
    type: 'button', class: 'btn hidden-toggle', hidden: true, 'aria-pressed': 'false',
    title: 'Show the lines you hid',
    onclick: () => stepHidden(c),
  });
  c.search = buildSearch(c);
  // the search spans the card right under the player; who-and-what sits on the row below it
  const searchRow = el('div', { class: 'rec-search-row' }, c.search.box);
  const toolbar = el('div', { class: 'rec-toolbar' }, c.speakerBar, c.hiddenToggle, c.expand);
  c.sticky = el('div', { class: 'rec-sticky' },
    el('div', { class: 'rec-head' },
      el('div', { class: 'rec-head-main' }, el('div', { class: 'title-row' },
        el('div', { class: 'title-info' }, c.title, c.renameBtn, c.length, c.date, c.meta))),
      el('div', { class: 'rec-head-side' }, c.chip, c.actions)),
    media ? null : c.player,
    // with a picture the two rows belong under it, next to the transcript they act on, not above
    // the player they have nothing to do with
    media ? null : searchRow,
    media ? null : toolbar);
  const sentinel = el('div', { class: 'rec-sentinel' });
  // a sticky plate that pins 13 px above the header and paints the page over the rows there: it must
  // be its OWN element, outside the header, so it paints under the header's rounded surface
  const shield = el('div', { class: 'rec-shield', 'aria-hidden': 'true' });
  c.el = el('article', { class: `card rec${rec.has_video || screens ? ' has-video' : ''}`, 'data-id': rec.id },
    sentinel, shield, c.sticky, c.panel, media,
    media ? searchRow : null, media ? toolbar : null,
    c.progress, c.error,
    el('div', { class: 'transcript-wrap' }, c.note, c.transcript));
  // pointing at the card is how the reader asks for the changing line; see startTutorialLines
  c.el.addEventListener('pointerenter', () => {
    if (LESSON_RUNNING.includes(state.recs.get(c.id)?.lesson_status)) startTutorialLines(c);
  });
  c.el.addEventListener('pointerleave', () => stopTutorialLines(c));
  // The header shows its shadow exactly while it is pinned. Geometry, not an IntersectionObserver:
  // the observer's margin has to be real pixels (the offset is a calc()) and a 1 px target at
  // threshold 1 flipped late and stayed on when scrolling back.
  const syncStuck = () => {
    const line = parseFloat(getComputedStyle(c.sticky).top) || 70;
    c.sticky.classList.toggle('stuck', sentinel.getBoundingClientRect().top < line - 0.5);
  };
  let queued = false;
  const onScroll = () => {
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => { queued = false; syncStuck(); });
  };
  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', onScroll);
  requestAnimationFrame(syncStuck);
  return c;
}

function buildSearch(c) {
  const input = el('input', {
    type: 'search', class: 'search-input', placeholder: 'search in this transcript', 'aria-label': 'Search in this transcript',
    name: 'vtt-search-entry', autocomplete: 'off', autocorrect: 'off', autocapitalize: 'off', spellcheck: 'false',
    'data-1p-ignore': true, 'data-lpignore': 'true', 'data-form-type': 'other',
  });
  const count = el('span', { class: 'search-count kbd' });
  const prev = el('button', {
    type: 'button', class: 'icon-btn', 'aria-label': 'Previous match', title: 'Previous match (Shift+Enter)',
    html: ICONS.up, onclick: () => stepMatch(c, -1),
  });
  const next = el('button', {
    type: 'button', class: 'icon-btn', 'aria-label': 'Next match', title: 'Next match (Enter)',
    html: ICONS.down, onclick: () => stepMatch(c, 1),
  });
  let timer = null;
  input.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(() => applySearch(c), 150); });
  input.addEventListener('keydown', e => {
    if (e.key === 'Enter') {
      e.preventDefault();
      clearTimeout(timer);
      applySearch(c, true);
      stepMatch(c, e.shiftKey ? -1 : 1);
    }
    if (e.key === 'Escape') { input.value = ''; applySearch(c); }
  });
  // same shell as the top-bar search: icon, field, and a chip on the right (count instead of the shortcut)
  const box = el('div', { class: 'search', hidden: true },
    el('div', { class: 'search-box' }, el('span', { class: 'search-icon', html: ICONS.search }), input, count),
    el('div', { class: 'search-nav' }, prev, next));
  return { box, input, count, prev, next };
}

// ------------------------------------------------------------ transcript search

function applySearch(c, keepIndex = false) {
  const query = c.search.input.value.trim();
  const changed = query !== c.query;
  c.query = query;
  if (changed) {
    for (const s of c.segs) {
      const span = c.transcript.children[s.idx]?.querySelector('.seg-text');
      if (span) paintSeg(span, s, query);
    }
    c.matches = query
      ? [...c.transcript.querySelectorAll(c.showHidden ? 'mark' : '.seg-row:not(.hidden-line) mark')]
      : [];
    c.matchIdx = -1;
  }
  if (query && c.matches.length && !c.expanded) setExpanded(c, true);
  updateSearchUI(c);
  if (changed && c.matches.length && !keepIndex) focusMatch(c, 0);
}

function updateSearchUI(c) {
  const n = c.matches?.length ?? 0;
  c.search.count.textContent = !c.query ? '' : n ? `${Math.max(c.matchIdx, 0) + 1} / ${n}` : 'No matches';
  c.search.prev.disabled = c.search.next.disabled = n < 2;
}

function stepMatch(c, dir) {
  if (!c.matches?.length) return;
  focusMatch(c, (c.matchIdx + dir + c.matches.length) % c.matches.length);
}

function focusMatch(c, i) {
  c.matches[c.matchIdx]?.classList.remove('current');
  c.matchIdx = i;
  const mark = c.matches[i];
  if (!mark) return;
  mark.classList.add('current');
  mark.scrollIntoView({ block: 'center', behavior: 'smooth' });
  updateSearchUI(c);
}

function metaText(rec) {
  // the length and the date sit beside it in the title row (c.length, c.date); the file name is gone
  const parts = [];
  if (rec.language === 'auto') parts.push(rec.detected_language ? `${langName(rec.detected_language)} (detected)` : 'Auto-detect');
  else parts.push(langName(rec.language));
  parts.push(`${modelLabel(rec.model)} model`);
  return parts.join(' · ');
}

function queueAhead(rec) {
  let n = 0;
  for (const r of state.recs.values()) if (ACTIVE.includes(r.status) && r.id < rec.id) n++;
  return n;
}

function updateCard(c, rec) {
  state.recs.set(rec.id, rec);
  if (c.title.isConnected) c.title.textContent = rec.title;
  c.meta.textContent = metaText(rec);
  c.length.textContent = rec.duration ? fmtLong(rec.duration) : '';  // "26 min", "1 h 26 min": no seconds (owner, 2026-12-03)
  c.date.textContent = rec.created_at ? dateFmt.format(new Date(rec.created_at)) : '';
  if (rec.file_name) c.downloadBtn.setAttribute('download', rec.file_name);
  c.chip.className = `chip ${rec.status}`;
  // a finished recording is what every card is by default, so its chip says nothing: only a stage
  // still under way, stopped or failed shows one (the owner's call, 2026-12-01)
  c.chip.hidden = rec.status === 'done';
  // A stage that is working says so in its own chip, with the spinner the buttons use. Rebuilt only
  // when the status changes: replacing it on every poll would restart the turn every two seconds.
  const realTime = rec.status === 'processing' && !!rec.live && !!rec.live_transcribe;
  if (c.chipStatus !== `${rec.status}|${realTime}`) {
    c.chipStatus = `${rec.status}|${realTime}`;
    const label = realTime ? 'Real-time transcribing' : (STATUS_LABEL[rec.status] ?? rec.status);
    if (CHIP_WORKING.includes(rec.status)) c.chip.innerHTML = `${ICONS.spinner}<span></span>`, c.chip.lastChild.textContent = label;
    else c.chip.textContent = label;
  }
  // What this stage is doing, as a hint: a percentage that stands still for minutes is otherwise
  // read as a hang. tooltip.md: the facts stay in the line under the bar, the hint only explains
  // them. The chip takes focus, so a keyboard or a tap opens it where a pointer cannot.
  if (!c.chipTipped) {
    c.chipTipped = true;
    c.chip.title = chipHint(rec) || ' ';
    c.chip.tabIndex = 0;
    ownTooltip(c.chip);
  }
  c.chip.dataset.hint = chipHint(rec);
  c.transcript.lang = rec.language === 'auto' ? (rec.detected_language || '') : rec.language;

  // The element was given its source while the recording was still being written, so the file had
  // no length yet and pressing play did nothing. The moment the recording closes the file is whole:
  // load it once more, and only then, so a player in use is never interrupted.
  const stillOpen = !!rec.live || rec.status === 'recording';
  if (c.wasOpen && !stillOpen) c.audio.load();
  c.wasOpen = stillOpen;

  const active = ACTIVE.includes(rec.status);
  // A tutorial borrows the same slot the transcript uses, because that is where this card has
  // always reported work. Before this its only sign of life was a sentence below the player, which
  // is several hundred pixels from the button that started it.
  const waiting = !active && LESSON_RUNNING.includes(rec.lesson_status);
  const packing = !active && !waiting && rec.package?.status === 'packing';
  c.progress.hidden = !active && !waiting && !packing;
  if (active) {
    const determinate = rec.status === 'processing';
    c.bar.classList.toggle('indeterminate', !determinate);
    // a measured bar also shows that the work is moving: a light runs along the filled part
    c.bar.classList.toggle('flowing', determinate);
    c.fill.style.width = determinate ? `${Math.round(rec.progress * 100)}%` : '';
    c.progressText.textContent = progressText(rec);
    // Work that is still running behind a bar that cannot move says so in red and pulses, the same
    // way the recorder's own dot does: a line that stands still otherwise reads as a dead job.
    c.progressText.classList.toggle('working', stillWriting(rec));
    c.progressText.removeAttribute('role');  // it changes every poll; announcing each is noise
    c.progressAside.textContent = '';
  } else if (waiting) {
    // no percentage: the stages are markers, not measured work, and a number here would be invented
    c.bar.classList.add('indeterminate'); c.bar.classList.remove('flowing');
    c.fill.style.width = '';
    c.progressText.classList.remove('working');
    c.progressText.setAttribute('role', 'status');
    c.progressText.textContent = tutorialLine(rec);
    if (!tutorialSeen.has(rec.id)) tutorialSeen.set(rec.id, Date.now());
  } else if (packing) {
    // The fixed line names the stage and the size of the work; the line under it is the real count,
    // never an estimate (waiting.md, "Never lie about progress"). No percentage: the stages are not
    // equal parts of the work.
    stopTutorialLines(c);
    c.bar.classList.add('indeterminate'); c.bar.classList.remove('flowing');
    c.fill.style.width = '';
    c.progressText.classList.remove('working');
    c.progressText.setAttribute('role', 'status');
    const line = `Packing a ${fmtDuration(rec.duration || 0)} session: ${rec.package.stage}…`;
    if (c.progressText.textContent !== line) c.progressText.textContent = line;
    c.progressAside.textContent = rec.package.count || '';
  } else {
    stopTutorialLines(c);
    tutorialSeen.delete(rec.id);
  }
  // the end of a pack is said once, where the person is, with the file's place in it
  const packNow = rec.package?.status;
  if (c.packWas === 'packing' && packNow === 'done') {
    toast(`Packed: ${rec.package.screens} screens, ${(rec.package.size / 1e6).toFixed(1)} MB. ${rec.package.path}`, false,
      { label: 'Show the Package', run: () => api(`/api/recordings/${rec.id}/package/show`, { method: 'POST' }) });
  } else if (c.packWas === 'packing' && packNow === 'error') {
    toast(`Packing failed: ${rec.package.error}`, true);
  }
  c.packWas = packNow;
  c.error.hidden = rec.status !== 'error';
  if (rec.status === 'error') c.error.textContent = `Transcription failed: ${rec.error || 'unknown error'}`;

  if (rec.segment_count < c.segs.length) resetTranscript(c);
  // The speaker pass writes a label on every line at the very end, so the lines this page is already
  // holding are all nameless until they are read again. Watching the `speakers` status was not enough:
  // two known sides need no model and never enter it, so a call watched live finished looking like one
  // person talking. Any end of the run is the signal, and it fires once because lastStatus moves below.
  if (c.lastStatus && ACTIVE.includes(c.lastStatus) && !ACTIVE.includes(rec.status)) resetTranscript(c);
  if (rec.segment_count > c.segs.length && c.wantLines) fetchSegments(c);
  c.lastStatus = rec.status;
  updateNote(c, rec);
  const speakerKey = `${JSON.stringify(rec.speaker_names)}|${rec.status}|${rec.segment_count > 0}`;
  if (c.speakerKey !== speakerKey && !c.renamingSpeaker) {
    c.speakerKey = speakerKey;
    paintSpeakers(c);
    renderSpeakerBar(c, rec);
  }
  c.search.box.hidden = !rec.segment_count;
  renderHiddenToggle(c, rec);

  if (c.actionsFor !== actionsKey(rec)) renderActions(c);
}

// ------------------------------------------------------------ speakers

function renderHiddenToggle(c, rec) {
  const count = rec.hidden_count || 0;
  if (!count) {
    c.hiddenToggle.hidden = true;
    c.transcript.classList.remove('show-hidden');
    return;
  }
  c.hiddenToggle.hidden = false;
  c.hiddenToggle.setAttribute('aria-pressed', String(!!c.showHidden));
  const at = c.hiddenAt ?? 0;
  c.hiddenToggle.title = !c.showHidden ? 'Show the lines you hid'
    : at + 1 < count ? 'Go to the next hidden line' : 'Hide them again';
  c.hiddenToggle.replaceChildren(el('span', { html: ICONS.eye }),
    el('span', {}, c.showHidden ? `${at + 1} / ${count} hidden` : `${count} hidden`));
  c.transcript.classList.toggle('show-hidden', !!c.showHidden);
}

/**
 * One button, one thumb: the first press shows the hidden lines and goes to the first, each further
 * press goes to the next, and the press after the last one puts them away again.
 */
function stepHidden(c) {
  const rows = () => [...c.transcript.querySelectorAll('.hidden-line')];
  if (!c.showHidden) {
    c.showHidden = true;
    c.hiddenAt = 0;
  } else if (c.hiddenAt + 1 < rows().length) {
    c.hiddenAt += 1;
  } else {
    c.showHidden = false;
    c.hiddenAt = 0;
  }
  renderHiddenToggle(c, state.recs.get(c.id));
  requestAnimationFrame(() => {
    updateExpand(c);
    if (c.showHidden) goToHidden(c, rows()[c.hiddenAt]);
  });
}

/**
 * Going to a hidden line is invisible when it sits further down a long transcript: the button looks
 * broken. Put the line in view and flash it, so the change happens where the reader is looking.
 */
function goToHidden(c, row) {
  if (!row) return;
  const box = c.transcript;
  if (!c.expanded) {
    const top = Math.max(0, row.offsetTop - box.clientHeight * FOLLOW_TARGET);
    // same rule as following playback: glide for a nudge, jump for a long way
    box.scrollTo({ top, behavior: Math.abs(top - box.scrollTop) > box.clientHeight * 1.5 ? 'auto' : 'smooth' });
  } else {
    const far = Math.abs(row.getBoundingClientRect().top - window.innerHeight * FOLLOW_TARGET) > window.innerHeight * 1.5;
    row.scrollIntoView({ block: 'center', behavior: far ? 'auto' : 'smooth' });
  }
  row.classList.add('flash');
  setTimeout(() => row.classList.remove('flash'), 1400);
}

function renderSpeakerBar(c, rec) {
  const names = rec.speaker_names ?? {};
  const keys = Object.keys(names).sort((a, b) => a - b);
  const items = [];
  if (keys.length) {
    items.push(el('span', { class: 'speakers-label' }, 'Speakers'));
    for (const key of keys) items.push(speakerChip(c, key, names[key]));
    items.push(btn('people', 'detect speakers again', () => openDetectSpeakers(c), 'small-btn',
      'Labels every line again with who is speaking, keeping your text revisions.'));
  } else if (rec.segment_count && !ACTIVE.includes(rec.status)) {
    items.push(btn('people', 'Detect Speakers', () => openDetectSpeakers(c), '',
      'Works out who speaks on each line and labels the transcript.'));
  }
  c.speakerBar.replaceChildren(...items);
}

function speakerChip(c, key, name) {
  const chip = el('button', {
    type: 'button', class: `spk-chip spk-${key % SPEAKER_COLORS}`, 'data-key': key,
    title: 'Click to rename this speaker. Giving two speakers the same name merges them.',
  }, name);
  chip.addEventListener('click', () => renameSpeaker(c, key, chip));
  return chip;
}

/** Capitalise each word against the recording's own language: under `tr`, "ismail" is "İsmail". */
function titleCase(text, locale) {
  return text.split(/\s+/).filter(Boolean).map(word =>
    word[0].toLocaleUpperCase(locale) + word.slice(1).toLocaleLowerCase(locale)).join(' ');
}

function recordingLocale(rec) {
  const code = rec?.language === 'auto' ? rec?.detected_language : rec?.language;
  return code || navigator.language || 'en';
}

function renameSpeaker(c, key, chip) {
  const rec = state.recs.get(c.id);
  const input = el('input', {
    class: `spk-input spk-${key % SPEAKER_COLORS}`, value: rec.speaker_names[key], 'data-key': key,
    'aria-label': 'Speaker name', name: 'vtt-speaker-entry',
    autocomplete: 'off', autocorrect: 'off', autocapitalize: 'off', spellcheck: 'false',
    'data-1p-ignore': true, 'data-lpignore': 'true', 'data-form-type': 'other',
  });
  // it opens at exactly the chip's width, so no other chip moves, then grows with what is typed
  const base = chip.offsetWidth;
  const grow = () => {
    input.style.width = `${base}px`;
    const over = input.scrollWidth - input.clientWidth;
    if (over > 0) input.style.width = `${base + over + 2}px`;
  };
  input.style.width = `${base}px`;
  chip.replaceWith(input);
  grow();
  c.renamingSpeaker = true;
  input.focus();
  input.select();
  let finished = false;
  const finish = async save => {
    if (finished) return;
    const name = input.value.trim();
    if (save && !name) { input.setAttribute('aria-invalid', 'true'); return; }
    finished = true;
    c.renamingSpeaker = false;
    input.replaceWith(chip);
    const titled = titleCase(name, recordingLocale(rec));
    if (!save || titled === rec.speaker_names[key]) return;
    const r = await api(`/api/recordings/${c.id}/speakers`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ names: { [key]: titled } }),
    });
    if (!r) return;
    c.speakerKey = null;  // force the chips and the line labels to repaint
    const merge = r.merged?.[0];
    if (merge) resetTranscript(c);  // the merged lines carry a different speaker index now
    updateCard(c, r);
    toast(merge
      ? `${merge.count} speakers are now “${merge.name}”, on ${plural(merge.lines, 'line')}.`
      : `Speaker renamed to “${titled}” on every line.`);
  };
  input.addEventListener('input', () => { input.removeAttribute('aria-invalid'); grow(); });
  // Naming the speakers is one task done chip after chip: Tab (Shift+Tab back) saves this name and
  // opens the next chip's editor, and so does an arrow pressed against the end of the text, the way
  // the caret would leave the field. At the last chip Tab leaves the row as it always does.
  const neighbour = dir => {
    const order = [...c.speakerBar.querySelectorAll('.spk-chip, .spk-input')].map(n => n.dataset.key);
    return order[order.indexOf(String(key)) + dir];
  };
  const moveTo = async dir => {
    const next = neighbour(dir);
    await finish(true);
    if (!finished || next === undefined) return;  // an empty name stays open and says so
    const chip = c.speakerBar.querySelector(`.spk-chip[data-key="${next}"]`);
    if (chip) renameSpeaker(c, Number(next), chip);  // gone if this rename merged it into another
  };
  input.addEventListener('keydown', e => {
    if (e.key === 'Enter') finish(true);
    if (e.key === 'Escape') finish(false);
    const atEnd = input.selectionStart === input.value.length && input.selectionEnd === input.value.length;
    const atStart = input.selectionStart === 0 && input.selectionEnd === 0;
    const dir = e.key === 'Tab' ? (e.shiftKey ? -1 : 1)
      : e.key === 'ArrowRight' && atEnd ? 1 : e.key === 'ArrowLeft' && atStart ? -1 : 0;
    if (dir && neighbour(dir) !== undefined) {
      e.preventDefault();
      moveTo(dir);
    }
  });
  input.addEventListener('blur', () => finish(input.value.trim() !== ''));
}

/**
 * Our own recording: the two sources are already known from the channels, so the panel does not ask
 * how many people there are. It asks the one thing the file cannot answer, and on the common answer
 * no model runs at all.
 */
function openDetectSides(c, rec) {
  const choice = { sourceMap: rec.source_map, splitMic: !!rec.split_mic, splitFar: !!rec.split_far };
  const note = el('div', { class: 'panel-note' });
  const showNote = () => {
    note.textContent = `${sidesNote(rec.duration, choice)} `
      + 'Labelling re-labels every line and keeps your text revisions.';
  };
  showNote();
  c.panel.replaceChildren(
    el('div', { class: 'panel-title' }, 'Detect Speakers'),
    el('div', {}, el('div', { class: 'caption' }, 'Speaker Labels'), sidesPick(choice, showNote)),
    note,
    el('div', { class: 'rec-actions', style: 'margin-top:0' },
      btn('people', 'Start', async e => {
        e.currentTarget.disabled = true;
        const r = await api(`/api/recordings/${c.id}/detect_speakers`, {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ splitMic: choice.splitMic, splitFar: choice.splitFar }),
        });
        if (r) { updateCard(c, r); refresh(); } else e.currentTarget.disabled = false;
      }, 'primary', 'Labels the lines again now.'),
      btn('', 'Cancel', () => { c.panel.hidden = true; }, '', 'Closes this panel and changes nothing.')));
  showPanel(c);
}

function openDetectSpeakers(c) {
  const rec = state.recs.get(c.id);
  if (rec.source_map) return openDetectSides(c, rec);
  const current = rec.speaker_count == null ? 'auto' : String(rec.speaker_count);
  const choice = { speakers: state.config.speakers.some(o => o.id === current) ? current : 'auto' };
  const note = el('div', { class: 'panel-note' });
  const showNote = () => {
    note.textContent = choice.speakers === '1'
      ? 'One person: no detection runs, the labels are cleared right away.'
      : `${speakerMinutes(rec.duration)} The model finds how many people there are on its own. `
        + 'Detection re-labels every line and keeps your text revisions.';
  };
  showNote();
  c.panel.replaceChildren(
    el('div', { class: 'panel-title' }, 'Detect Speakers'),
    el('div', {}, el('div', { class: 'caption' }, 'Speaker Labels'),
      segmented('Speakers', state.config.speakers, choice.speakers, id => { choice.speakers = id; showNote(); })),
    note,
    el('div', { class: 'rec-actions', style: 'margin-top:0' },
      btn('people', 'Start', async e => {
        e.currentTarget.disabled = true;
        const r = await api(`/api/recordings/${c.id}/detect_speakers`, {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(choice),
        });
        if (r) { updateCard(c, r); refresh(); } else e.currentTarget.disabled = false;
      }, 'primary', 'Starts speaker detection now.'),
      btn('', 'Cancel', () => { c.panel.hidden = true; }, '', 'Closes this panel and changes nothing.')));
  showPanel(c);
}

/** The sound has all been read and the last pass is still inside the model: the bar cannot move
 *  and no line can appear, which is exactly when a still card is read as a dead one. */
function stillWriting(rec) {
  return rec.status === 'processing' && !!rec.live_transcribe && rec.progress >= 0.99;
}

/** What the stage on the chip is doing. Never the only copy of anything (tooltip.md). */
function chipHint(rec) {
  switch (rec.status) {
    case 'recording':
      return 'Being written into the app as it is recorded. It cannot be played or seeked until it stops.';
    case 'queued':
      return 'Waiting for the one worker. Transcripts and tutorials share it, one at a time.';
    case 'loading':
      return 'Loading the model. The first use of a model downloads it.';
    case 'processing':
      return rec.live_transcribe
        ? 'Transcribed in passes while it was recorded. A pass is written only when it ends, so the '
          + 'percentage can stand still for minutes, and the last stretch is the longest. Nothing is lost.'
        : 'Transcribing. Lines appear as they are written.';
    case 'speakers':
      return 'The transcript is complete; who spoke each line is being worked out over the whole recording.';
    case 'stopped':
      return 'Stopped on purpose. Every line written is kept, and Continue carries on from the last one.';
    case 'error':
      return 'It stopped on an error. What was written is kept; the button tries again.';
    default:
      return '';
  }
}

function progressText(rec) {
  if (rec.status === 'recording') return 'Recording. Kept in the app as it goes.';
  if (rec.status === 'queued') {
    const ahead = queueAhead(rec);
    return ahead ? `Waiting, starts after ${plural(ahead, 'recording')} ahead of it.` : 'Starting…';
  }
  if (rec.status === 'loading') {
    return `Getting ready. The first use of the ${modelLabel(rec.model)} model downloads it, which can take a few minutes.`;
  }
  const pct = Math.round(rec.progress * 100);
  if (rec.status === 'speakers') return `Listening for who speaks when · ${pct}%`;
  let text = `${pct}% · ${plural(rec.segment_count, 'segment')}`;
  // the recording is still growing, so there is no total to be a share of and nothing to estimate:
  // what the percentage means here is how much of what has arrived is already written
  if (rec.live) return `${text} of what has been recorded so far`;
  // A recording transcribed as it was made is read in passes, and a pass is written only when it
  // ends: the percentage can stand still for minutes with the last stretch still inside the model.
  // So the line says where the written transcript reaches, which is what the reader is waiting on.
  if (rec.live_transcribe && rec.written) {
    // "of" the whole length: the written end alone (1:26:30) was read as the meeting's length (owner, 2026-12-05)
    const upTo = `transcript written to ${fmtDuration(rec.written)}${rec.duration ? ` of ${fmtDuration(rec.duration)}` : ''}`;
    return stillWriting(rec)
      ? `All the sound has been read · the last stretch is still being written · ${upTo}`
      : `${text} · ${upTo}`;
  }
  // Rate from what this page has watched, not from started_at: a job resumed after a restart
  // starts part-way, and its original start time includes the hours the machine was off.
  const seen = etaBase.get(rec.id);
  if (!seen || rec.progress < seen.p) etaBase.set(rec.id, { t: Date.now(), p: rec.progress });
  else {
    const elapsed = (Date.now() - seen.t) / 1000;
    const gained = rec.progress - seen.p;
    if (elapsed > 15 && gained > 0.005) text += ` · about ${fmtLong(elapsed / gained * (1 - rec.progress))} left`;
  }
  return text;
}

const etaBase = new Map();

function updateNote(c, rec) {
  let note = '';
  const said = incidentNote(rec);  // what happened on its own is said first, and says it is kept
  if (rec.status === 'recording') {
    note = 'Being recorded now, and written into the app as it goes: if this browser or this '
      + 'computer goes down, what was captured is here.';
  } else if (rec.live) {
    const behind = Math.max(0, (rec.duration || 0) - (rec.progress || 0) * (rec.duration || 0));
    // seconds as seconds: a gap of two seconds printed as 00:00:02 reads as a stopwatch, not an answer
    const late = behind < 60 ? `${Math.round(behind)} seconds` : fmtDuration(behind);
    note = `Being recorded and transcribed at the same time · the transcript is ${late} behind.`;
  } else if (rec.status === 'stopped') {
    // a recording nobody has transcribed yet is not a transcription that stopped: no job ever ran
    note = rec.segment_count
      ? `Stopped at ${Math.round(rec.progress * 100)}%: the first ${fmtTs(rec.progress * rec.duration)} of `
        + `${fmtDuration(rec.duration)} is kept. Continue picks it up from there.`
      : rec.started_at ? 'Stopped before any speech was transcribed.'
        : said ? 'Nothing has been transcribed yet: Continue starts it.'
          : 'Recorded and kept. Nothing has been transcribed yet: Continue starts it.';
  } else if (!rec.segment_count) {
    if (rec.status === 'done') note = 'No speech was detected in this recording.';
    else if (rec.status === 'processing' || rec.status === 'loading') note = 'The transcript appears here line by line as it is produced.';
    else if (rec.status === 'queued') note = 'The transcript appears here once transcription starts.';
  }
  if (said) note = note ? `${said} ${note}` : said;
  const labels = labelNote(c, rec);
  if (labels) note = note ? `${note} ${labels}` : labels;
  const lesson = lessonNote(rec);
  if (lesson) note = note ? `${note} ${lesson}` : lesson;
  c.note.textContent = note;
  c.note.hidden = !note;
}

/**
 * What went wrong on its own, said on the card. Both of these are things the person did not do and
 * would otherwise have to work out: a recording that ended because the browser or the machine did,
 * and a transcript that gave the computer back to the meeting it was falling behind.
 */
function incidentNote(rec) {
  if (rec.live || rec.status === 'recording') return '';
  if (rec.incident === 'interrupted') {
    return 'This recording ended on its own: the browser, the app or the computer went down while it '
      + 'ran. Everything captured up to that moment is here.';
  }
  if (rec.incident === 'behind' && rec.status === 'stopped') {
    return 'Transcribing could not keep up with the recording, so it stopped and left the computer to '
      + 'the meeting.';
  }
  return '';
}

/**
 * Says how far the speaker names reach. Silence here reads as "the labels cover everything", which is
 * wrong on a stopped transcript (no speaker pass ran) and on lines added after one (they arrive bare).
 */
function labelNote(c, rec) {
  if (!rec.segment_count) return '';
  if (rec.speaker_count === 1 || rec.speaker_count === 0) return '';  // one person: no labels are expected
  // Who spoke is worked out after the last line, so a running transcript arrives with no names at
  // all and reads as one person talking without a pause. Saying so is the difference between
  // "not yet" and "there was only one of you".
  if (ACTIVE.includes(rec.status)) {
    return c.segs.some(s => s.speaker != null) ? ''
      : 'No names yet: who spoke is worked out once the last line is transcribed.';
  }
  // only a gap at the END means the labels do not reach the whole transcript; leading gaps are normal
  const last = c.segs.reduce((acc, s, i) => (s.speaker == null ? acc : i), -1);
  if (last === -1) return 'Speaker names were not detected for it. Detect Speakers labels what is here.';
  const trailing = c.segs.length - 1 - last;
  if (!trailing) return '';
  return `Speaker names stop at line ${last + 1}; the ${plural(trailing, 'line')} after it carry none. `
    + 'Detect speakers again labels all of them.';
}

async function fetchSegments(c) {
  if (c.fetching) return;
  c.fetching = true;
  const segs = await api(`/api/recordings/${c.id}/segments?from=${c.segs.length}`);
  c.fetching = false;
  if (!segs) return;
  const frag = document.createDocumentFragment();
  for (const s of segs) {
    if (s.idx !== c.segs.length) continue;
    c.segs.push(s);
    frag.append(segRow(c, s));
  }
  c.transcript.append(frag);
  paintSpeakers(c);
  if (c.query) { c.matches = [...c.transcript.querySelectorAll('.seg-row:not(.hidden-line) mark')]; updateSearchUI(c); }
  requestAnimationFrame(() => updateExpand(c));
  const rec = state.recs.get(c.id);
  if (rec && rec.segment_count > c.segs.length) fetchSegments(c);
  else if (rec) {
    updateNote(c, rec);  // the note reads the lines, so it is only true once they are here
    c.cuts = null;
    paintWaveform(c);    // and so does the waveform
    paintCuts(c);
  }
}

// ------------------------------------------------------------ transcript editing

function segRow(c, s) {
  const text = el('span', { class: 'seg-text', tabindex: '0', role: 'button' });
  paintSeg(text, s, c.query);
  text.addEventListener('click', () => editSegment(c, s, text));
  text.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); editSegment(c, s, text); } });
  const speaker = el('button', {
    type: 'button', class: 'seg-speaker', 'aria-haspopup': 'listbox', 'aria-expanded': 'false',
    title: 'Click to move this turn to another speaker',
    onclick: e => openSpeakerMenu(c, s, e.currentTarget),
  });
  const hide = el('button', {
    type: 'button', class: 'seg-hide', onclick: () => setHidden(c, [s], !s.hidden),
  });
  paintHideBtn(hide, s.hidden);
  return el('div', { class: `seg-row${s.hidden ? ' hidden-line' : ''}` },
    el('button', { type: 'button', class: 'ts', title: 'Play from here, click again to pause',
      onclick: e => playFrom(c, s, e.currentTarget) }, fmtTs(s.start)),
    speaker,
    text,
    hide);
}

/** Speaker name on the first line of each turn; its colour runs down the whole turn. */
function paintSpeakers(c) {
  const names = state.recs.get(c.id)?.speaker_names ?? {};
  const has = Object.keys(names).length > 0;
  c.transcript.classList.toggle('has-speakers', has);
  let previous;
  c.segs.forEach((s, i) => {
    const row = c.transcript.children[i];
    if (!row) return;
    const label = row.querySelector('.seg-speaker');
    const name = has ? names[String(s.speaker)] ?? '' : '';
    const starts = s.speaker !== previous;
    if (label) {
      // every line names its speaker; a line that continues a turn says it faded
      label.textContent = name;
      label.classList.toggle('continues', has && !starts);
      label.title = starts ? 'Click to move this turn to another speaker' : 'Click to move this line to another speaker';
    }
    row.className = `seg-row${s.hidden ? ' hidden-line' : ''}`
      + `${has && s.speaker != null ? ` spk-${s.speaker % SPEAKER_COLORS}` : ''}`
      + (has && starts && i ? ' turn-start' : '') + (i === c.activeIdx ? ' active' : '');
    previous = s.speaker;
  });
}

function highlightParts(text, query) {
  const lower = text.toLocaleLowerCase('tr');
  const needle = query.toLocaleLowerCase('tr');
  const parts = [];
  let from = 0;
  for (let at = lower.indexOf(needle); at !== -1; at = lower.indexOf(needle, from)) {
    if (at > from) parts.push(text.slice(from, at));
    parts.push(el('mark', {}, text.slice(at, at + needle.length)));
    from = at + needle.length;
  }
  if (!parts.length) return null;
  parts.push(text.slice(from));
  return parts;
}

function paintSeg(span, s, query) {
  const parts = query ? highlightParts(s.text, query) : null;
  if (parts) span.replaceChildren(...parts);
  else span.textContent = s.text;
  const edited = s.original_text != null;
  span.classList.toggle('edited', edited);
  if (edited) span.dataset.original = s.original_text; else delete span.dataset.original;
  span.setAttribute('aria-description', edited ? `Revised. Original: ${s.original_text}` : 'Click to edit');
}

function editSegment(c, s, span) {
  if (!span.isConnected) return;
  hideTip();
  const input = el('textarea', {
    class: 'seg-input', rows: '1', 'aria-label': `Edit line at ${fmtTs(s.start)}`, name: 'vtt-line-entry',
    autocomplete: 'off', autocorrect: 'off', autocapitalize: 'off', spellcheck: 'false',
    'data-1p-ignore': true, 'data-lpignore': 'true', 'data-form-type': 'other',
  });
  input.value = s.text;
  const grow = () => { input.style.height = 'auto'; input.style.height = `${input.scrollHeight}px`; };
  let finished = false;
  const restore = s.original_text != null && el('button', {
    type: 'button', class: 'link-btn',
    onmousedown: e => e.preventDefault(), // keep focus, so blur does not save first
    onclick: () => { input.value = s.original_text; finish(true); },
  }, 'Restore Original');
  const box = el('div', { class: 'seg-edit' }, input,
    el('div', { class: 'seg-edit-hint' }, el('span', {}, 'Enter to save · Esc to cancel'), restore));
  span.replaceWith(box);
  grow();
  input.focus();
  input.setSelectionRange(input.value.length, input.value.length);

  async function finish(save) {
    if (finished) return;
    const t = input.value.replace(/\s+/g, ' ').trim();
    if (save && !t) { input.setAttribute('aria-invalid', 'true'); input.focus(); return; }
    finished = true;
    box.replaceWith(span);
    if (!save || t === s.text) return;
    const before = { text: s.text, original_text: s.original_text };
    // Show the new text at once; the original is the current text unless the line was already revised.
    Object.assign(s, { text: t, original_text: s.original_text ?? s.text });
    if (s.text === s.original_text) s.original_text = null;
    paintSeg(span, s, c.query);
    const r = await api(`/api/recordings/${c.id}/segments/${s.idx}`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text: t }),
    });
    Object.assign(s, r ? { text: r.text, original_text: r.original_text } : before);
    paintSeg(span, s, c.query);
    requestAnimationFrame(() => updateExpand(c));
    if (r) offerBulkFix(c, before.text, t, s.idx);
  }

  input.addEventListener('input', () => { input.removeAttribute('aria-invalid'); grow(); });
  input.addEventListener('keydown', e => {
    if (e.key === 'Enter') { e.preventDefault(); finish(true); }
    if (e.key === 'Escape') { e.preventDefault(); finish(false); }
  });
  input.addEventListener('blur', () => finish(input.value.trim() !== ''));
}

async function setHidden(c, lines, hidden) {
  const items = lines.map(s => ({ idx: s.idx, hidden }));
  const r = await api(`/api/recordings/${c.id}/hide_lines`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ items }),
  });
  if (!r || !r.changed.length) return;
  applyHidden(c, r.changed.map(x => ({ idx: x.idx, hidden: x.hidden })));
  const undo = r.changed.map(x => ({ idx: x.idx, hidden: x.previous.hidden }));
  const at = anchorRow(c, r.changed[0].idx);
  lineNote(c, at, hidden
    ? `${plural(r.changed.length, 'line')} hidden. Playback skips them; the file is untouched.`
    : `${plural(r.changed.length, 'line')} shown again.`, {
    label: 'Undo',
    run: async () => {
      const back = await api(`/api/recordings/${c.id}/hide_lines`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ items: undo }),
      });
      if (back) { applyHidden(c, undo); lineNote(c, at, `Reverted ${plural(undo.length, 'line')}.`); }
    },
  });
  refresh();
}

/** The nearest row that is still visible, so a note about hidden lines has somewhere to sit. */
function anchorRow(c, idx) {
  for (let i = idx; i >= 0; i--) if (!c.segs[i]?.hidden) return i;
  for (let i = idx; i < c.segs.length; i++) if (!c.segs[i]?.hidden) return i;
  return idx;
}

/** The same button hides and brings back: it says which of the two it will do right now. */
function paintHideBtn(btn, hidden) {
  btn.innerHTML = hidden ? ICONS.eye : ICONS.trash;
  btn.title = hidden ? 'Show this line again' : 'Hide this line: playback skips it too';
  btn.setAttribute('aria-label', hidden ? 'Show this line again' : 'Hide this line');
}

function applyHidden(c, items) {
  for (const item of items) {
    const s = c.segs[item.idx];
    if (!s) continue;
    s.hidden = item.hidden;
    const row = c.transcript.children[item.idx];
    row?.classList.toggle('hidden-line', !!item.hidden);
    const btn = row?.querySelector('.seg-hide');
    if (btn) paintHideBtn(btn, item.hidden);
  }
  c.cuts = null;  // the cut list is the hidden lines, so it is stale the moment one changes
  paintCuts(c);
  paintWaveform(c);
  if (c.query) applySearch(c, true);
  requestAnimationFrame(() => updateExpand(c));
}

// ------------------------------------------- shift-drag a box over the lines to select them

let selectionNote = null;
let selectionBox = null;
let marquee = null;

function clearSelectionNote() {
  selectionNote?.remove();
  selectionNote = null;
  selectionBox?.remove();
  selectionBox = null;
  document.querySelectorAll('.seg-row.in-selection').forEach(r => r.classList.remove('in-selection'));
}

/** Light up the lines the box covers right now, so the drag shows what it is taking. */
function highlightRows(c, lines) {
  const wanted = new Set(lines.map(s => s.idx));
  for (const row of document.querySelectorAll('.seg-row.in-selection')) {
    if (!c || row.parentElement !== c.transcript || !wanted.has([...c.transcript.children].indexOf(row))) {
      row.classList.remove('in-selection');
    }
  }
  for (const s of lines) c.transcript.children[s.idx]?.classList.add('in-selection');
}

/** Lines the box touches vertically; a line counts as soon as the box reaches any part of it. */
function rowsInBox(c, box) {
  return c.segs.filter(s => {
    if (s.hidden) return false;
    const row = c.transcript.children[s.idx];
    if (!row || !row.offsetParent) return false;
    const r = row.getBoundingClientRect();
    return r.bottom > box.top && r.top < box.bottom;
  });
}

function positionBox(box) {
  // viewport coordinates: the box is fixed, so a drag can start anywhere on the page
  Object.assign(selectionBox.style, {
    top: `${box.top}px`,
    left: `${box.left}px`,
    width: `${box.right - box.left}px`,
    height: `${box.bottom - box.top}px`,
  });
}

/** The recording whose transcript the box reaches into. */
function cardForBox(box) {
  for (const c of state.cards.values()) {
    const t = c.transcript.getBoundingClientRect();
    if (box.bottom > t.top && box.top < t.bottom && box.right > t.left && box.left < t.right) return c;
  }
  return null;
}

// Shift + drag draws the box, from anywhere on the page; without Shift the browser's own
// text selection is untouched.
document.addEventListener('mousedown', e => {
  if (!selectionNote?.contains(e.target)) clearSelectionNote();
  if (!e.shiftKey || e.button !== 0) return;
  e.preventDefault();  // no text selection while the box is being drawn
  document.getSelection()?.removeAllRanges();
  marquee = { x: e.clientX, y: e.clientY, moved: false };
  selectionBox = el('div', { class: 'sel-box', 'aria-hidden': 'true' });
  document.body.append(selectionBox);
  positionBox({ top: e.clientY, bottom: e.clientY, left: e.clientX, right: e.clientX });
});

document.addEventListener('mousemove', e => {
  if (!marquee) return;
  marquee.moved = marquee.moved || Math.abs(e.clientX - marquee.x) + Math.abs(e.clientY - marquee.y) > 4;
  const box = {
    top: Math.min(marquee.y, e.clientY), bottom: Math.max(marquee.y, e.clientY),
    left: Math.min(marquee.x, e.clientX), right: Math.max(marquee.x, e.clientX),
  };
  marquee.box = box;
  positionBox(box);
  const c = cardForBox(box);
  highlightRows(c, c ? rowsInBox(c, box) : []);
});

document.addEventListener('mouseup', () => {
  if (!marquee) return;
  const { box, moved } = marquee;
  marquee = null;
  const c = box && cardForBox(box);
  if (!moved || !c) return clearSelectionNote();
  offerSelectionDelete(c, rowsInBox(c, box), box);
});

// a fixed box would drift away from its lines once the page moves
window.addEventListener('scroll', () => { if (!marquee) clearSelectionNote(); }, { passive: true });

function offerSelectionDelete(c, lines, box) {
  selectionNote?.remove();
  selectionNote = null;
  if (!lines.length) return clearSelectionNote();
  highlightRows(c, lines);
  const wrap = c.transcript.parentElement;
  const w = wrap.getBoundingClientRect();
  const note = el('div', { class: 'line-note sel-note', role: 'status' },
    el('span', {}, `${plural(lines.length, 'line')} selected.`),
    el('button', {
      type: 'button', class: 'line-note-action',
      onclick: () => { clearSelectionNote(); setHidden(c, lines, true); },
    }, 'Hide'),
    el('button', {
      type: 'button', class: 'line-note-close', 'aria-label': 'Dismiss',
      onclick: clearSelectionNote, html: ICONS.close,
    }));
  wrap.append(note);
  note.style.top = `${box.bottom - w.top + 8}px`;
  note.style.left = `${Math.max(0, Math.min(box.left - w.left, w.width - note.offsetWidth))}px`;
  selectionNote = note;
}

document.addEventListener('keydown', e => { if (e.key === 'Escape') clearSelectionNote(); });

let noteTimer = null;
/** Put a notice about one line on that line: inside the row, spanning its columns. */
function lineNote(c, idx, message, action = null) {
  clearLineNote();
  const row = c.transcript.children[idx];
  if (!row) return toast(message, false, action);
  const note = el('div', { class: 'line-note', role: 'status' }, el('span', {}, message));
  if (action) {
    note.append(el('button', {
      type: 'button', class: 'line-note-action',
      onclick: () => { clearLineNote(); action.run(); },
    }, action.label));
  }
  note.append(el('button', {
    type: 'button', class: 'line-note-close', 'aria-label': 'Dismiss', onclick: clearLineNote, html: ICONS.close,
  }));
  // Float it just under the line, over the next lines, instead of pushing them down.
  // It lives in the transcript wrapper (not the clipped transcript), so it scrolls with the line.
  const wrap = c.transcript.parentElement;
  wrap.append(note);
  const w = wrap.getBoundingClientRect();
  const text = row.querySelector('.seg-text, .seg-edit') || row;
  note.style.top = `${row.getBoundingClientRect().bottom - w.top + 6}px`;
  note.style.left = `${Math.max(0, Math.min(text.getBoundingClientRect().left - w.left, w.width - note.offsetWidth))}px`;
  noteTimer = setTimeout(clearLineNote, action ? 15000 : 6000);
}

function clearLineNote() {
  clearTimeout(noteTimer);
  document.querySelector('.line-note')?.remove();
}

// A click anywhere outside the note closes it; its own buttons keep working.
document.addEventListener('mousedown', e => {
  const note = document.querySelector('.line-note');
  if (!note || note.contains(e.target)) return;
  // a scrollbar click is not an outside click
  if (e.clientX > document.documentElement.clientWidth || e.clientY > document.documentElement.clientHeight) return;
  clearLineNote();
});
document.addEventListener('keydown', e => { if (e.key === 'Escape') clearLineNote(); });

/** Every consecutive line that belongs to the same turn as this one. */
function turnRange(c, seg) {
  let from = seg.idx;
  let to = seg.idx;
  while (from > 0 && c.segs[from - 1]?.speaker === seg.speaker) from--;
  while (to < c.segs.length - 1 && c.segs[to + 1]?.speaker === seg.speaker) to++;
  return c.segs.slice(from, to + 1);
}

/**
 * A menu opens on what is already chosen, not on its first row. The tick already says which one
 * that is, so opened with the pointer it only scrolls into view: a focus ring next to the tick
 * says "about to change" on a row that is not changing. Opened from the keyboard there is nothing
 * else to show where you are, so there the ring comes with it.
 */
function focusSelected(menu, trigger) {
  const item = menu.querySelector('.menu-item[aria-selected="true"]') || menu.querySelector('.menu-item');
  if (!item) return;
  item.scrollIntoView({ block: 'nearest' });
  if (trigger.matches(':focus-visible')) item.focus({ preventScroll: true });
}

const SPEEDS = [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2];

function openSpeedMenu(c, trigger) {
  if (openMenu?.trigger === trigger) return closeSpeakerMenu();
  closeSpeakerMenu();
  const menu = el('div', { class: 'menu menu-speed', role: 'listbox', 'aria-label': 'Playback speed' },
    el('div', { class: 'menu-title' }, 'Speed'),
    SPEEDS.map(rate => el('button', {
      type: 'button', class: 'menu-item', role: 'option', 'aria-selected': String(c.audio.playbackRate === rate),
      onclick: () => {
        c.audio.playbackRate = rate;
        c.speedBtn.textContent = `${rate}x`;
        closeSpeakerMenu();
      },
    }, el('span', {}, `${rate}x`),
       c.audio.playbackRate === rate ? el('span', { class: 'menu-check', html: ICONS.check }) : null)));
  document.body.append(menu);
  const r = trigger.getBoundingClientRect();
  menu.style.left = `${Math.min(r.left, window.innerWidth - menu.offsetWidth - 8)}px`;
  // no gap between the button and the menu: the pointer must be able to travel into it
  menu.style.top = `${r.bottom + menu.offsetHeight > window.innerHeight ? r.top - menu.offsetHeight : r.bottom}px`;
  trigger.setAttribute('aria-expanded', 'true');
  openMenu = { el: menu, trigger };
  focusSelected(menu, trigger);
}

let openMenu = null;
function closeSpeakerMenu() {
  if (!openMenu) return;
  openMenu.trigger.setAttribute('aria-expanded', 'false');
  openMenu.el.remove();
  openMenu = null;
}

function openSpeakerMenu(c, seg, trigger) {
  const names = state.recs.get(c.id)?.speaker_names ?? {};
  const keys = Object.keys(names).sort((a, b) => a - b);
  if (keys.length < 2) return;
  if (openMenu?.trigger === trigger) return closeSpeakerMenu();
  closeSpeakerMenu();

  // one line is the safe default; moving the whole turn is one click away in the same menu
  const turn = turnRange(c, seg);
  let scope = 'line';
  const title = el('div', { class: 'menu-title' });
  const menu = el('div', { class: 'menu', role: 'listbox', 'aria-label': 'Move to speaker' }, title);

  const showTitle = () => {
    title.textContent = scope === 'line' ? 'Move this line to' : `Move ${plural(turn.length, 'line')} to`;
  };
  showTitle();

  if (turn.length > 1) {
    const pick = el('div', { class: 'seg menu-scope', role: 'group', 'aria-label': 'What to move' },
      [['line', 'This line'], ['turn', `Whole turn (${turn.length})`]].map(([id, label]) => {
        const b = el('button', { type: 'button', class: 'seg-btn', 'aria-pressed': String(scope === id) }, label);
        b.addEventListener('click', () => {
          scope = id;
          pick.querySelectorAll('.seg-btn').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
          showTitle();
        });
        return b;
      }));
    menu.append(pick);
  }

  menu.append(...keys.map(key => el('button', {
    type: 'button', class: `menu-item spk-${key % SPEAKER_COLORS}`, role: 'option',
    'aria-selected': String(Number(key) === seg.speaker),
    onclick: () => { closeSpeakerMenu(); assignSpeaker(c, scope === 'line' ? [seg] : turn, Number(key)); },
  }, el('span', { class: 'menu-dot' }), el('span', {}, names[key]),
     Number(key) === seg.speaker ? el('span', { class: 'menu-check', html: ICONS.check }) : null)));
  document.body.append(menu);

  const r = trigger.getBoundingClientRect();
  menu.style.left = `${Math.min(r.left, window.innerWidth - menu.offsetWidth - 8)}px`;
  menu.style.top = `${r.bottom + 6 + menu.offsetHeight > window.innerHeight ? r.top - menu.offsetHeight - 6 : r.bottom + 6}px`;
  trigger.setAttribute('aria-expanded', 'true');
  openMenu = { el: menu, trigger };
  focusSelected(menu, trigger);
}

document.addEventListener('mousedown', e => {
  if (!openMenu) return;
  // a scrollbar click is not an outside click
  if (e.clientX > document.documentElement.clientWidth || e.clientY > document.documentElement.clientHeight) return;
  if (!openMenu.el.contains(e.target) && e.target !== openMenu.trigger) closeSpeakerMenu();
});
document.addEventListener('keydown', e => {
  if (!openMenu) return;
  const items = [...openMenu.el.querySelectorAll('.menu-item')];
  const at = items.indexOf(document.activeElement);
  if (document.activeElement?.tagName === 'INPUT' && e.key !== 'Escape') return;  // a path is typed with arrows too
  if (e.key === 'Escape') { e.preventDefault(); openMenu.trigger.focus(); closeSpeakerMenu(); }
  if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
  e.preventDefault();
  if (at < 0) {  // pointer-opened, so nothing is focused yet: the first arrow lands on the tick
    const item = openMenu.el.querySelector('.menu-item[aria-selected="true"]') || items[0];
    return item?.focus();
  }
  items[(at + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length].focus();
});
window.addEventListener('scroll', closeSpeakerMenu, { passive: true });

async function assignSpeaker(c, lines, speaker) {
  const items = lines.map(s => ({ idx: s.idx, speaker }));
  const r = await api(`/api/recordings/${c.id}/speaker_lines`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ items }),
  });
  if (!r || !r.changed.length) return;
  applySpeakerChanges(c, r.changed.map(x => ({ idx: x.idx, speaker: x.speaker })));
  const name = state.recs.get(c.id)?.speaker_names?.[speaker];
  const undo = r.changed.map(x => ({ idx: x.idx, speaker: x.previous.speaker }));
  const at = lines[0].idx;
  lineNote(c, at, `${plural(r.changed.length, 'line')} moved to “${name}”.`, {
    label: 'Undo',
    run: async () => {
      const back = await api(`/api/recordings/${c.id}/speaker_lines`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ items: undo }),
      });
      if (back) { applySpeakerChanges(c, undo); lineNote(c, at, `Reverted ${plural(undo.length, 'line')}.`); }
    },
  });
}

function applySpeakerChanges(c, items) {
  for (const item of items) {
    const s = c.segs[item.idx];
    if (s) s.speaker = item.speaker;
  }
  paintSpeakers(c);
}

/** The one word that changed, when a line edit swapped exactly one word for another. */
function changedWord(oldText, newText) {
  const a = oldText.split(/\s+/).filter(Boolean);
  const b = newText.split(/\s+/).filter(Boolean);
  if (a.length !== b.length) return null;
  const diff = a.map((w, i) => [w, b[i]]).filter(([x, y]) => x !== y);
  if (diff.length !== 1) return null;
  // keep the shared punctuation out of the replacement ("Shube." -> "Şube." replaces Shube)
  const strip = w => w.replace(/^[^\p{L}\p{N}]+/u, '').replace(/[^\p{L}\p{N}]+$/u, '');
  const [from, to] = diff[0].map(strip);
  return from && to && from !== to ? { from, to } : null;
}

const wordRegex = word =>
  new RegExp(`(?<![\\p{L}\\p{N}_])${word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?![\\p{L}\\p{N}_])`, 'u');

function offerBulkFix(c, oldText, newText, fixedIdx) {
  const pair = changedWord(oldText, newText);
  if (!pair) return;
  const re = wordRegex(pair.from);
  const hits = c.segs.filter(s => s.idx !== fixedIdx && re.test(s.text)).length;
  if (!hits) return;
  lineNote(c, fixedIdx, `“${pair.from}” → “${pair.to}” appears on ${plural(hits, 'other line')}.`,
    { label: 'Fix All', run: () => applyBulkFix(c, pair, fixedIdx) });
}

async function applyBulkFix(c, pair, fixedIdx) {
  const r = await api(`/api/recordings/${c.id}/replace`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ from: pair.from, to: pair.to, skip: [fixedIdx] }),
  });
  if (!r) return;
  applyChangedSegments(c, r.changed.map(x => ({ idx: x.idx, text: x.text, original_text: x.original_text })));
  const undo = r.changed.map(x => ({ idx: x.idx, ...x.previous }));
  lineNote(c, fixedIdx, `“${pair.from}” fixed on ${plural(r.changed.length, 'line')}.`,
    { label: 'Undo', run: () => undoBulkFix(c, undo, fixedIdx) });
}

async function undoBulkFix(c, items, atIdx) {
  const r = await api(`/api/recordings/${c.id}/restore`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ items }),
  });
  if (!r) return;
  applyChangedSegments(c, items);
  lineNote(c, atIdx, `Reverted ${plural(items.length, 'line')}.`);
}

function applyChangedSegments(c, items) {
  for (const item of items) {
    const s = c.segs[item.idx];
    if (!s) continue;
    Object.assign(s, { text: item.text, original_text: item.original_text ?? null });
    const span = c.transcript.children[item.idx]?.querySelector('.seg-text');
    if (span) paintSeg(span, s, c.query);
  }
  if (c.query) { c.matches = [...c.transcript.querySelectorAll('mark')]; c.matchIdx = -1; updateSearchUI(c); }
  requestAnimationFrame(() => updateExpand(c));
}

// One shared tooltip: hovering (or focusing) a revised line shows the model's original text.
const tip = el('div', { class: 'tip', role: 'tooltip', id: 'seg-tip', hidden: true });
document.body.append(tip);

function showTip(span) {
  tip.replaceChildren(el('div', { class: 'tip-label' }, 'Original Transcript'), el('div', { lang: span.closest('.transcript')?.lang || null }, span.dataset.original));
  tip.hidden = false;
  const r = span.getBoundingClientRect();
  const w = tip.offsetWidth, h = tip.offsetHeight, gap = 8;
  const left = Math.min(Math.max(8, r.left), window.innerWidth - w - 8);
  const top = r.top - h - gap >= 8 ? r.top - h - gap : r.bottom + gap;
  tip.style.left = `${left}px`;
  tip.style.top = `${top}px`;
}
function hideTip() { tip.hidden = true; }

/**
 * Our own tooltip for the controls, because the browser's `title` cannot be steered: it appears
 * under the pointer (right on top of a menu the same button just opened) and sits there for as long
 * as the pointer rests. This one is always above its control, waits before appearing, leaves on its
 * own, and disappears the moment the control opens something or is used.
 */
const HINT_DELAY_MS = 450;
const HINT_LIFE_MS = 3000;
let hintTimer = null, hintLife = null;

function showHint(el_) {
  const text = el_.dataset.hint;
  if (!text) return;
  tip.replaceChildren(text);
  tip.hidden = false;
  const r = el_.getBoundingClientRect();
  const w = tip.offsetWidth, h = tip.offsetHeight, gap = 8;
  tip.style.left = `${Math.min(Math.max(8, r.left + r.width / 2 - w / 2), window.innerWidth - w - 8)}px`;
  // opposite whatever this control opens: the volume bar rises above it, every menu drops below it
  const panelAbove = !!el_.closest('.player-pop');
  const above = !panelAbove && r.top - h - gap >= 8;
  tip.style.top = `${above ? r.top - h - gap : r.bottom + gap}px`;
  clearTimeout(hintLife);
  hintLife = setTimeout(hideTip, HINT_LIFE_MS);
}

function hideHint() {
  clearTimeout(hintTimer); clearTimeout(hintLife);
  hideTip();
}

/** Moves a control's `title` into our tooltip, keeping the accessible name on `aria-label`. */
function ownTooltip(...controls) {
  for (const el_ of controls) {
    if (!el_ || el_.dataset.hint) continue;
    const text = el_.title;
    if (!text) continue;
    el_.dataset.hint = text;
    el_.removeAttribute('title');
    if (!el_.getAttribute('aria-label') && !el_.textContent.trim()) el_.setAttribute('aria-label', text);
    el_.addEventListener('pointerenter', e => {
      if (e.pointerType === 'touch') return;
      clearTimeout(hintTimer);
      hintTimer = setTimeout(() => showHint(el_), HINT_DELAY_MS);
    });
    el_.addEventListener('pointerleave', hideHint);
    el_.addEventListener('pointerdown', hideHint);   // it has served its purpose once you act
    el_.addEventListener('focus', () => showHint(el_));
    el_.addEventListener('blur', hideHint);
  }
}

document.addEventListener('mouseover', e => {
  const span = e.target.closest?.('.seg-text.edited');
  if (span) { showTip(span); return; }
  // both tooltips share one element, and this fires again on every child the pointer crosses
  // (a button's own icon counts): without this, a control's hint is wiped the instant it appears
  if (e.target.closest?.('[data-hint]')) return;
  hideTip();
});
document.addEventListener('focusin', e => { if (e.target.matches?.('.seg-text.edited')) showTip(e.target); });
document.addEventListener('focusout', e => { if (e.target.matches?.('.seg-text.edited')) hideTip(); });
window.addEventListener('scroll', hideTip, { passive: true });
window.addEventListener('blur', hideHint);
document.addEventListener('keydown', e => { if (e.key === 'Escape') hideHint(); });

function resetTranscript(c) {
  c.segs = [];
  c.activeIdx = -1;
  c.transcript.replaceChildren();
  updateExpand(c);
}

/** Jump to a line and play it; clicking the line that is currently playing pauses instead. */
function playFrom(c, seg, button) {
  // pressing play on a line the reader hid is a request to hear that line, not to jump over it
  c.cutPass = seg.hidden ? { from: seg.start, to: seg.end ?? seg.start } : null;
  const playingHere = !c.audio.paused && c.audio.currentTime >= seg.start - 0.05 && c.audio.currentTime < seg.end;
  if (playingHere) {
    c.audio.pause();
  } else {
    if (Math.abs(c.audio.currentTime - seg.start) > 0.05) c.audio.currentTime = seg.start;
    c.audio.play().catch(() => { /* autoplay blocked or no audio */ });
  }
  if (button) button.classList.toggle('playing', !c.audio.paused);
}

/**
 * Opens something on hover without making hover the only way in: the click/keyboard path is
 * untouched, focus opens it too, Escape and a pointer leaving both the trigger and the panel close
 * it. A short delay each way stops it flickering when the pointer only passes over.
 */
function hoverOpens(root, api) {
  const open = api?.open ?? (() => root.classList.add('pop-open'));
  const close = api?.close ?? (() => root.classList.remove('pop-open'));
  const isOpen = api?.isOpen ?? (() => root.classList.contains('pop-open'));
  let timer = null;
  const later = (fn, ms) => { clearTimeout(timer); timer = setTimeout(fn, ms); };
  root.addEventListener('pointerenter', e => { if (e.pointerType !== 'touch') later(open, 90); });
  root.addEventListener('pointerleave', e => {
    if (e.pointerType === 'touch') return;
    if (api?.over?.(e)) return;  // moved into the panel this trigger opened
    later(close, 260);
  });
  root.addEventListener('focusin', open);
  root.addEventListener('focusout', e => { if (!root.contains(e.relatedTarget)) close(); });
  root.addEventListener('keydown', e => { if (e.key === 'Escape' && isOpen()) { close(); root.querySelector('button')?.focus(); } });
}

/** Closes the speed ladder only when the pointer is on neither the button nor the menu. */
function closeSpeed(c) {
  if (openMenu?.trigger !== c.speedBtn) return;
  if (c.speedBtn.matches(':hover') || openMenu.el.matches(':hover')) return;
  closeSpeakerMenu();
}

const WAVE_BARS = 96;
const STEP_WINDOW_MS = 1200;  // presses closer than this keep counting from the last target

/**
 * One press = one line, and presses stack: the target is kept in `c.stepAt` instead of being read
 * back from `currentTime`, which lags a press or two behind when you tap the button quickly.
 */
function stepLine(c, dir) {
  const lines = c.segs.filter(x => !x.hidden);
  if (!lines.length) return;
  const now = Date.now();
  const fresh = !c.stepUntil || now > c.stepUntil;
  let at = fresh ? lines.findIndex(x => x.idx === c.activeIdx) : c.stepAt;
  if (at < 0) at = lines.findIndex(x => x.start > c.audio.currentTime) - 1;
  if (at < 0) at = 0;
  c.stepAt = Math.max(0, Math.min(lines.length - 1, at + dir));
  c.stepUntil = now + STEP_WINDOW_MS;
  c.audio.currentTime = dir < 0 && c.stepAt === 0 && at === 0 ? 0 : lines[c.stepAt].start;
  highlight(c);
  followLine(c, c.transcript.children[lines[c.stepAt].idx]);
}

// --------------------------------------- a hidden line is a cut: the recording plays past it too

const CUT_JOIN = .4;  // two hidden lines this close are one cut; the breath between them is nothing

/** The stretches the reader hid, merged and in order. Cached: this is read on every timeupdate. */
function cutRanges(c) {
  if (c.cuts) return c.cuts;
  const cuts = [];
  for (const s of c.segs) {
    if (!s.hidden) continue;
    const to = s.end ?? s.start;
    const last = cuts[cuts.length - 1];
    if (last && s.start - last.to <= CUT_JOIN) last.to = Math.max(last.to, to);
    else cuts.push({ from: s.start, to });
  }
  return (c.cuts = cuts);
}

/**
 * Hiding a line takes it out of the playback as well, so the recording says what the transcript
 * says: playing into a hidden stretch jumps to its end. The file itself is never touched, which is
 * why this is free and why it can be undone by showing the line again.
 *
 * One exception: a reader who pressed play ON a hidden line asked to hear exactly that line, so the
 * jump stands aside until the position leaves it (`c.cutPass`).
 */
function skipCuts(c) {
  const a = c.audio, t = a.currentTime;
  if (c.cutPass && t >= c.cutPass.from - .05 && t < c.cutPass.to) return;
  c.cutPass = null;
  const cut = cutRanges(c).find(r => t >= r.from && t < r.to);
  if (cut) a.currentTime = cut.to;  // t === cut.to afterwards, so this cannot chase itself
}

/** The removed stretches, drawn on whichever bar this card has: a jump with no mark is a lurch. */
function paintCuts(c) {
  const layer = c.waveCuts || c.ytCuts;
  if (!layer) return;
  const dur = (isFinite(c.audio.duration) && c.audio.duration) || state.recs.get(c.id)?.duration || 0;
  layer.innerHTML = !dur ? '' : cutRanges(c).map(r =>
    `<i style="left:${Math.max(0, r.from / dur * 100)}%;width:${Math.max(.4, (r.to - r.from) / dur * 100)}%"></i>`).join('');
}

/**
 * The bar's own waveform. There are no decoded peaks (the file is an hour long and never leaves the
 * server), so each bar is how much speech the transcript holds in that slice of time — silence comes
 * out short, a dense passage tall. Two identical sets are stacked; the accent one is clipped to the
 * played width, which is the same `--played` the seek uses.
 */
function paintWaveform(c) {
  const dur = c.audio.duration || state.recs.get(c.id)?.duration || 0;
  if (!dur || !c.wave) return;
  const slices = new Array(WAVE_BARS).fill(0);
  for (const seg of c.segs) {
    if (seg.hidden) continue;
    const from = Math.max(0, Math.floor(seg.start / dur * WAVE_BARS));
    const to = Math.min(WAVE_BARS - 1, Math.floor((seg.end ?? seg.start) / dur * WAVE_BARS));
    const weight = seg.text ? Math.min(1, seg.text.length / 90) : .4;
    for (let i = from; i <= to; i++) slices[i] += .35 + weight;
  }
  const peak = Math.max(...slices, 1);
  const bars = slices.map(v => {
    const h = v ? 26 + Math.round(v / peak * 74) : 12;  // silence keeps a visible stub
    return `<i style="height:${h}%"></i>`;
  }).join('');
  c.waveRest.innerHTML = bars;
  c.wavePlayed.innerHTML = bars;
  c.waveReady = true;
}

/** Keeps our transport and the audio element in step, in both directions. */
function wireTransport(c) {
  const a = c.audio;
  const paint = () => {
    const playing = !a.paused && !a.ended;
    c.playBtn.innerHTML = playing ? ICONS.pause : ICONS.play;
    c.playBtn.dataset.hint = c.playBtn.ariaLabel = playing ? 'Pause' : 'Play';
  };
  const showTime = () => {
    // until the browser has the metadata, the length we already know beats "0:00 / 0:00"
    const dur = isFinite(a.duration) && a.duration ? a.duration : (state.recs.get(c.id)?.duration || 0);
    // the clock counts the time you will actually spend: at 2x an hour of audio is half an hour
    const rate = a.playbackRate || 1;
    c.time.textContent = `${fmtClock(a.currentTime / rate)} / ${fmtClock(dur / rate)}`;
    if (!c.seeking) c.seek.value = String(dur ? Math.round(a.currentTime / dur * 1000) : 0);
    c.seek.style.setProperty('--played', `${dur ? a.currentTime / dur * 100 : 0}%`);
  };
  const showVolume = () => {
    c.muteBtn.innerHTML = a.muted ? ICONS.muted : ICONS.volume;
    c.muteBtn.dataset.hint = c.muteBtn.ariaLabel = a.muted ? 'Unmute' : 'Mute';
  };
  for (const ev of ['play', 'pause', 'ended']) a.addEventListener(ev, paint);
  for (const ev of ['timeupdate', 'loadedmetadata', 'durationchange', 'seeked', 'ratechange']) a.addEventListener(ev, showTime);
  for (const ev of ['loadedmetadata', 'durationchange']) a.addEventListener(ev, () => paintWaveform(c));
  a.addEventListener('volumechange', () => {
    showVolume();
    if (document.activeElement !== c.volume) c.volume.value = String(Math.round((a.muted ? 0 : a.volume) * 100));
    c.volume.style.setProperty('--vol', `${(a.muted ? 0 : a.volume) * 100}%`);
  });
  c.volume.addEventListener('input', () => {
    a.volume = c.volume.value / 100;
    a.muted = a.volume === 0;
  });
  c.seek.addEventListener('pointerdown', () => { c.seeking = true; });
  c.seek.addEventListener('input', () => {
    const dur = isFinite(a.duration) ? a.duration : 0;
    c.seek.style.setProperty('--played', `${c.seek.value / 10}%`);
    if (dur) c.time.textContent = `${fmtClock(dur * c.seek.value / 1000)} / ${fmtClock(dur)}`;
  });
  const commit = () => {
    c.seeking = false;
    const dur = isFinite(a.duration) ? a.duration : 0;
    if (dur) a.currentTime = dur * c.seek.value / 1000;
  };
  c.seek.addEventListener('change', commit);
  c.seek.addEventListener('pointerup', commit);
  paint(); showTime(); showVolume();
  c.volume.style.setProperty('--vol', '100%');
}

/** 1:01:52 for an hour or more, 9:07 below it — the way a player writes time, not a timestamp. */
function fmtClock(sec) {
  const s = Math.max(0, Math.floor(sec || 0));
  const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60);
  return h ? `${h}:${pad(m)}:${pad(s % 60)}` : `${m}:${pad(s % 60)}`;
}

function highlight(c) {
  const t = c.audio.currentTime;
  let lo = 0, hi = c.segs.length - 1, idx = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (c.segs[mid].start <= t) { idx = mid; lo = mid + 1; } else hi = mid - 1;
  }
  if (idx === c.activeIdx) return;
  c.transcript.children[c.activeIdx]?.classList.remove('active');
  const row = c.transcript.children[idx];
  row?.classList.add('active');
  c.activeIdx = idx;
  if (c.cap) {  // the line under the picture is the same line the transcript is marking
    const seg = c.segs[idx];
    c.cap.textContent = seg && !seg.hidden ? seg.text : '';
  }
  followLine(c, row);
}

// While a recording plays, the transcript keeps the line being spoken in view. A manual scroll wins:
// following stops for a few seconds so the reader can look somewhere else without fighting the page.
const FOLLOW_TARGET = .35;   // where the line sits: a third down, never pinned to the top edge
const FOLLOW_BAND = [.18, .72];  // while it is inside this band, nothing scrolls at all
const FOLLOW_PAUSE_MS = 5000;
let followPausedUntil = 0;
const pauseFollow = () => { followPausedUntil = Date.now() + FOLLOW_PAUSE_MS; };
for (const ev of ['wheel', 'touchmove']) window.addEventListener(ev, pauseFollow, { passive: true });
window.addEventListener('keydown', e => {
  if (['ArrowUp', 'ArrowDown', 'PageUp', 'PageDown', 'Home', 'End', ' '].includes(e.key)) pauseFollow();
});

function followLine(c, row) {
  if (!row || c.audio.paused || Date.now() < followPausedUntil) return;
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  // a smooth scroll of thousands of pixels never arrives: each timeupdate restarts it. Glide for a
  // nudge, jump for a seek.
  const how = (delta, view) => (reduced || Math.abs(delta) > view * 1.5 ? 'auto' : 'smooth');
  const box = c.transcript;
  // a card with a picture always scrolls inside its own window: scrolling the page instead would
  // carry the video the reader is watching off the screen
  if (!c.expanded || c.el.classList.contains('has-video')) {
    const seen = row.offsetTop - box.scrollTop;
    if (seen > box.clientHeight * FOLLOW_BAND[0] && seen + row.offsetHeight < box.clientHeight * FOLLOW_BAND[1]) return;
    const top = Math.max(0, row.offsetTop - box.clientHeight * FOLLOW_TARGET);
    box.scrollTo({ top, behavior: how(top - box.scrollTop, box.clientHeight) });
    return;
  }
  const r = row.getBoundingClientRect();
  const vh = window.innerHeight;
  if (r.top > vh * FOLLOW_BAND[0] && r.bottom < vh * FOLLOW_BAND[1]) return;
  const delta = r.top - vh * FOLLOW_TARGET;
  window.scrollBy({ top: delta, behavior: how(delta, vh) });
}

const COLLAPSED_LINES = 2;

function updateExpand(c) {
  const t = c.transcript;
  // collapsed height = exactly the first two rows, measured (rows wrap, so a fixed rem would cut one)
  const rows = t.children;
  if (c.expanded) {
    t.style.maxHeight = '';  // an inline height would keep constraining the open transcript
  } else if (rows.length > COLLAPSED_LINES) {
    const top = rows[0].offsetTop;
    const last = rows[COLLAPSED_LINES - 1];
    t.style.maxHeight = `${Math.round(last.offsetTop + last.offsetHeight - top)}px`;
  } else {
    t.style.maxHeight = '';
  }
  const overflowing = t.classList.contains('collapsed') && t.scrollHeight > t.clientHeight + 4;
  t.classList.toggle('overflowing', overflowing);
  c.expand.hidden = !overflowing && !c.expanded;
  c.expand.innerHTML = c.expanded
    ? `${ICONS.up}<span>Collapse</span>`
    : `${ICONS.down}<span>Show Full Transcript (${c.segs.length})</span>`;
  c.expand.title = c.expanded
    ? 'Shows only the first two lines again.'
    : `Opens all ${plural(c.segs.length, 'line')} of the transcript.`;
}

function toggleExpand(c) {
  setExpanded(c, !c.expanded);
  if (!c.expanded) c.el.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
}

function setExpanded(c, expanded) {
  clearLineNote();
  c.expanded = expanded;
  c.transcript.classList.toggle('collapsed', !expanded);
  updateExpand(c);
}

// ------------------------------------------------------------ actions

/** Every button says in its tooltip what pressing it will do; the label is only its shortest name. */
function btn(icon, label, onclick, cls = '', tip = null) {
  return el('button', {
    type: 'button', class: `btn ${cls}`, title: tip, onclick,
    html: `${ICONS[icon] || ''}<span>${label}</span>`,
  });
}

function iconOnlyBtn(icon, label, onclick, cls = '') {
  return el('button', {
    type: 'button', class: `btn icon-only ${cls}`, title: label, 'aria-label': label, onclick, html: ICONS[icon],
  });
}

/** Packing is minutes of work on the server; the card shows it from the server's own state. */
async function startPack(c) {
  if (await api(`/api/recordings/${c.id}/package`, { method: 'POST' })) {
    await refresh();
    revealTutorialProgress(c);
  }
}

/** What the action row depends on: Stop appears the moment the first line lands, not only on a status change. */
function actionsKey(rec) {
  return `${rec.status}|${rec.segment_count > 0}|${rec.live}|${rec.lesson_status}|${rec.package?.status}`;
}

const LESSON_RUNNING = ['queued', 'preparing', 'writing', 'building'];
const CHIP_WORKING = ['loading', 'processing', 'speakers'];  // stages where the machine is busy on it

/**
 * The recording turned into a page you can read instead of watching it again: steps in order, the
 * screen for each one, everything said under it, in English and Turkish. The work runs on this
 * computer except the one step that writes the cards, so the panel names that step and what it
 * sends before anything starts - the recording itself never leaves.
 */
function openLessonPanel(c) {
  const rec = state.recs.get(c.id);
  const refusal = el('div', { class: 'writer-error panel-refusal', role: 'alert', hidden: true });
  const { screens, minutes } = tutorialEstimate(rec);
  const where = lessonsFolderLine(rec);
  const blurBox = el('input', { type: 'checkbox', checked: true });
  const blurSays = el('span', {});
  const sayBlur = () => {
    blurSays.textContent = blurBox.checked
      ? 'is blurred in the tutorial this makes: names, faces, numbers and e-mails in every picture.'
      : 'is NOT blurred: the tutorial\'s pictures show names, faces, numbers and e-mails as they are.';
    blurSays.closest('.run')?.classList.toggle('run-off', !blurBox.checked);
  };
  blurBox.addEventListener('change', sayBlur);
  queueMicrotask(sayBlur);
  c.panel.replaceChildren(
    // how long it takes is a side note to the title, so it sits beside it, greyed
    el('div', { class: 'panel-title' }, 'Tutorialize This Recording',
      el('span', { class: 'panel-time' }, hasPictures(rec)
        ? `about ${minutes} min, ${screens} of them reading the screens`
        : `about ${minutes} min, from the transcript alone`)),
    el('div', { class: 'panel-note' }, 'We read your recording and turn it into an action plan for you.'),
    el('div', { class: 'field-row' },
      // the facts the person decides on before starting, each its own coloured line: what stays
      // here (green), the one step that goes to their AI (amber), what protects them (blue), and
      // what it costs (green again: good news)
      el('ul', { class: 'runs' },
        el('li', { class: 'run run-local' },
          el('span', { class: 'run-ico', html: ICONS.screen }),
          el('span', {}, el('b', {}, 'On this computer'), ' ',
            'The tutorial is saved on your computer, for your information, in the ', where.name, ' folder. ',
            where.btn)),
        el('li', { class: 'run run-sent' },
          el('span', { class: 'run-ico', html: ICONS.send }),
          el('span', {}, el('b', {}, 'Sent to your AI'), ' ', el('span', { class: 'writer-says' }, writerSentence()), ' ',
            el('button', {
              type: 'button', class: 'link-btn writer-change', 'aria-haspopup': 'dialog', 'aria-expanded': 'false',
              title: 'Pick who writes the cards, and the model. Saved for every tutorial.',
              onclick: e => openWriterMenu(e.currentTarget),
            }, writerState?.chosen === false ? 'Connect an AI' : 'Change the AI'))),
        // a real tick box: blurring is the default, and unticking it is a choice for this tutorial
        // the box sits in the icon's place, so the three lead words still start on one line
        el('li', { class: 'run run-safe' },
          el('label', { class: 'run-check' }, el('span', { class: 'run-ico' }, blurBox),
            el('span', {}, el('b', {}, 'Personal data'), ' ', blurSays))),
        el('li', { class: 'run run-cost' },
          el('span', { class: 'run-ico', html: ICONS.coin }),
          el('span', {}, el('b', { class: 'writer-cost-lead' }, costLead()), ' ',
            el('span', { class: 'writer-cost' }, costSentence()))))),
    el('div', { class: 'rec-actions tutorial-actions', style: 'margin-top:0' },
      btn('line', 'Start', async e => {
        const b = e.currentTarget;
        if (b.getAttribute('aria-disabled') === 'true') return;
        b.setAttribute('aria-disabled', 'true');  // the press is answered in the button itself
        b.innerHTML = `${ICONS.spinner}<span>Starting…</span>`;
        refusal.hidden = true;
        // the refusal is said here, under Start, with the way to fix it (design.md)
        const res = await fetch(`/api/recordings/${c.id}/lesson`, {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ blur: blurBox.checked }),
        }).catch(() => null);
        const r = res?.ok ? await res.json() : null;
        if (res && !res.ok) {
          const why = (await res.json().catch(() => ({}))).error || res.statusText;
          const fix = /the top bar\.$/.test(why);
          refusal.replaceChildren(el('span', {}, why.replace(/ [^.]* the top bar\.$/, '')), ' ',
            fix ? el('button', { type: 'button', class: 'link-btn', onclick: e => openWriterMenu(e.currentTarget) }, 'Set It Up') : null);
          refusal.hidden = false;
          refusal.querySelector('.link-btn')?.focus({ preventScroll: true });
        } else if (!res) toast('Cannot reach the local server. Open Voice to Text again from the desktop shortcut.', true);
        if (r) {
          c.panel.hidden = true;
          updateCard(c, r);
          refresh();
          revealTutorialProgress(c);  // the work is reported elsewhere on the card; take them there
        } else {
          b.removeAttribute('aria-disabled');
          b.innerHTML = `${ICONS.line}<span>Start</span>`;
        }
      }, 'primary', 'Starts the work now. It waits behind any transcript still being made.'),
      refusal,
      btn('', 'Cancel', () => { c.panel.hidden = true; }, '', 'Closes this panel and changes nothing.'),
      // the page can be made again from the recording, and the working folder it throws away is
      // where the unblurred frames live, so this is the one way to be rid of those
      rec.lesson_status ? btn('trash', 'Delete the Tutorial', async e => {
        e.currentTarget.disabled = true;
        const gone = await api(`/api/recordings/${c.id}/lesson`, { method: 'DELETE' });
        if (gone) { c.panel.hidden = true; toast('The tutorial and its working files are gone.'); refresh(); }
        else e.currentTarget.disabled = false;
      }, 'danger', 'Deletes the tutorial and the frames it was made from. The recording is untouched.') : null));
  showPanel(c);
}

/**
 * Measured on this machine: reading the screens of a 64-minute recording took 18 minutes (65 s of
 * frames, 1001 s of OCR, 42 s of grouping) while other work was running, and writing the cards
 * costs roughly half as much again. Both scale with the length, so one number is honest enough.
 */
/** A workday session or a package keeps its screens as frames beside a sound-only file. */
function hasPictures(rec) {
  return !!rec.has_video || rec.capture === 'session' || rec.capture === 'package';
}

/** The folder a tutorial is made in, and the button that picks another one. A tutorial already
 *  made keeps its own folder, so for those the button is not offered. */
function lessonsFolderLine(rec) {
  const name = el('span', { class: 'run-folder' }, rec.lesson_out ? rec.lesson_out.split('\\').pop() : '…');
  const show = f => { name.textContent = f.name; name.title = f.path; };
  const pick = el('button', {
    type: 'button', class: 'link-btn', 'aria-haspopup': 'dialog', 'aria-expanded': 'false',
    title: 'Pick the folder new tutorials are saved in.',
    onclick: () => openLessonsFolderMenu(pick, show),
  }, 'Change folder');
  if (rec.lesson_out) { name.title = rec.lesson_out; return { name, btn: null }; }
  fetch('/api/settings/lessons-folder').then(r => r.json()).then(show).catch(() => {});
  return { name, btn: pick };
}

/** The same menu as the top bar's "saves to" chip, for the folder new tutorials are made in. */
async function openLessonsFolderMenu(trigger, onChange) {
  if (openMenu?.trigger === trigger) return closeSpeakerMenu();
  const now = await api('/api/settings/lessons-folder');
  if (!now) return;
  folderMenu(trigger, {
    title: 'Tutorials are saved to', label: 'Folder to save tutorials in', path: now.path, empty: '',
    open: () => api('/api/settings/lessons-folder/open', { method: 'POST' }),
    pick: () => api('/api/settings/lessons-folder', { method: 'POST' }),
    put: path => api('/api/settings/lessons-folder', {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ path }),
    }),
    done: (r, cancelled) => {
      onChange(r);
      toast(cancelled ? 'Nothing changed.' : `New tutorials are now saved in ${r.path}.`);
    },
  });
}

function tutorialEstimate(rec) {
  const mins = (rec.duration || 0) / 60;
  const screens = Math.round(mins * (hasPictures(rec) ? 0.25 : 0));
  return { screens, minutes: Math.max(1, Math.round(screens + mins * 0.15 + 1)) };
}

/**
 * The wait while a tutorial is being made (`waiting.md`). The fixed line says what is happening and
 * how big it is; it never claims a percentage, because the stages are markers and not measured work.
 */
// the server's stage for a tutorial waiting for the connection (app.py LESSON_OFFLINE)
const LESSON_OFFLINE = 'Waiting for the internet connection';

function tutorialLine(rec) {
  if (rec.lesson_stage === LESSON_OFFLINE) {
    return 'Tutorial: waiting for the internet connection. It carries on by itself when it is back.';
  }
  switch (rec.lesson_status) {
    case 'queued': return 'Tutorial: waiting its turn, behind the transcripts.';
    case 'preparing': return `Tutorial: reading the screens of a ${fmtDuration(rec.duration || 0)} recording…`;
    case 'writing': return rec.segment_count
      ? `Tutorial: choosing the steps and writing the cards from ${plural(rec.segment_count, 'line')}…`
      : 'Tutorial: choosing the steps and writing the cards from the screens…';
    case 'building': return 'Tutorial: checking the pictures for personal data, then building the page…';
    default: return rec.lesson_stage ? `Tutorial: ${rec.lesson_stage}…` : 'Tutorial: working…';
  }
}

// The real steps of the work first, then the rest, in this app's own voice: dry, never mocking the
// person or the wait. They are company, not information — the fixed line above carries that.
const TUTORIAL_EARLY = [
  'Taking a picture of the screen, once a second.',
  'Reading the words on every one of them.',
  'Grouping them into the screens you actually visited.',
  'Reading your transcript in order, nothing skipped.',
  'Choosing the steps the way you would teach them.',
  'Picking the one picture each step needs.',
  'Writing every card twice, English and Turkish.',
  'Blurring anything personal in the pictures.',
];
const TUTORIAL_LATE = [
  'Still going. An hour of recording is a lot of screens.',
  'No shortcuts here — that is rather the point.',
  'Your computer is doing all of this, which is why none of it left.',
  'Still reading. The quiet parts take their turn too.',
  'This is where a progress bar would start lying to you.',
  '“Nearly done” is something we will only say when it is true.',
];
const TUTORIAL_EVERY = 3500;
const tutorialSeen = new Map();  // recording id -> when this page first saw the work running
const lessMotion = matchMedia('(prefers-reduced-motion: reduce)');

/**
 * waiting.md: the changing line runs only while the wait is the only thing in its card. Here it is
 * not — the transcript beside it is still being read and searched — so the line runs ONLY while the
 * pointer is on the card, which is the reader asking for it, and the fixed line stays for everyone
 * else. There are enough lines for a long hover, not for the whole half-hour.
 */
function startTutorialLines(c) {
  if (c.lineTimer) return;
  let early = 0, late = 0;
  const step = () => {
    const rec = state.recs.get(c.id);
    if (!rec || !LESSON_RUNNING.includes(rec.lesson_status)) return stopTutorialLines(c);
    // nothing is being done while the connection is gone, so no line may say something is
    if (rec.lesson_stage === LESSON_OFFLINE) return stopTutorialLines(c);
    const started = tutorialSeen.get(rec.id) || Date.now();
    const overdue = Date.now() - started > tutorialEstimate(rec).minutes * 60000;
    const text = (overdue || early >= TUTORIAL_EARLY.length)
      ? TUTORIAL_LATE[late++ % TUTORIAL_LATE.length]
      : TUTORIAL_EARLY[early++];
    if (lessMotion.matches) {
      c.progressAside.textContent = text;
    } else {
      c.progressAside.style.opacity = '0';
      setTimeout(() => { c.progressAside.textContent = text; c.progressAside.style.opacity = '1'; }, 180);
    }
  };
  step();
  c.lineTimer = setInterval(step, TUTORIAL_EVERY);
}

function stopTutorialLines(c) {
  clearInterval(c.lineTimer);
  c.lineTimer = 0;
  c.progressAside.textContent = '';
}

/** The press on a busy button, and the press on Start, both end here: at the line that answers. */
function revealTutorialProgress(c) {
  c.progress.scrollIntoView({ block: 'center', behavior: lessMotion.matches ? 'auto' : 'smooth' });
  c.progress.classList.add('flash');
  setTimeout(() => c.progress.classList.remove('flash'), 1600);
}

/** What the card says about its tutorial, under the transcript's own note. */
function lessonNote(rec) {
  if (!rec.lesson_status) return '';
  // while it runs, the progress slot above says so: saying it twice on one card is noise, and the
  // copy down here is the one the reader never sees
  if (LESSON_RUNNING.includes(rec.lesson_status)) return '';
  if (rec.lesson_status === 'error') return `Tutorial failed: ${rec.lesson_error || 'unknown error'}`;
  const parts = [];
  if (rec.lesson_cards) parts.push(plural(rec.lesson_cards, 'card'));
  if (rec.lesson_coverage) parts.push(`${rec.lesson_coverage} transcript lines covered`);
  return parts.length ? `Tutorial: ${parts.join(' · ')}.` : '';
}

function renderActions(c) {
  const rec = state.recs.get(c.id);
  c.actionsFor = actionsKey(rec);
  c.panel.hidden = true;
  const active = ACTIVE.includes(rec.status);
  const items = [];
  // stopping keeps everything written, so it asks nothing first; Delete stays the only destructive one
  if (rec.status === 'processing' && rec.segment_count) {
    // while the recording is still running, stopping the TRANSCRIPT is all this does: saying "Stop"
    // beside a running recording would read as the one thing it must never do
    items.push(btn('stop', rec.live ? 'Stop Transcribing' : 'Stop and Keep', async e => {
      e.currentTarget.disabled = true;
      const r = await api(`/api/recordings/${c.id}/stop`, { method: 'POST' });
      if (r) {
        toast(rec.live
          ? 'Transcribing stopped. The recording goes on, and Continue picks the rest up afterwards.'
          : 'Stopping. Every line transcribed so far is kept, without speaker names.');
      } else e.currentTarget.disabled = false;
    }, '', rec.live
      ? 'Stops the transcript here and leaves the computer to your meeting. The recording is not touched.'
      : 'Stops now. The lines already written stay, and you can continue later.'));
  }
  if (rec.status === 'stopped') {
    items.push(btn('play', 'Continue', async e => {
      e.currentTarget.disabled = true;
      const r = await api(`/api/recordings/${c.id}/continue`, { method: 'POST' });
      if (r) { updateCard(c, r); refresh(); } else e.currentTarget.disabled = false;
    }, 'primary', 'Carries on from the last line, keeping everything already transcribed.'));
  }
  if (!active && rec.segment_count) {
    const a = el('a', {
      class: 'btn', href: `/api/recordings/${c.id}/export.md`, download: '',
      title: 'Downloads the transcript as a Markdown file, with timestamps and speaker names.',
      html: `${ICONS.md}<span>Export .md</span>`,
    });
    a.addEventListener('click', e => {
      // a file full of X and Y is the kind of thing that gets sent before anyone notices
      if (unnamedSpeakers(c)) { e.preventDefault(); return confirmUnnamed(c, 'export'); }
      if (saveTo.path) { e.preventDefault(); return void saveFile(c, 'md'); }
      toast(`Downloading “${state.recs.get(c.id).title}.md” to your Downloads folder.`);
    });
    items.push(a);
    items.push(btn('copy', 'Copy Text', e => {
      // the same text leaves the app either way, so it asks the same question
      if (unnamedSpeakers(c)) return confirmUnnamed(c, 'copy');
      copyText(c, e.currentTarget);
    }, '', 'Copies the whole transcript, with speaker names, to the clipboard.'));
  }
  // a package brought its transcript but no sound, so there is nothing to transcribe again
  if (!active && rec.file_name) items.push(btn('redo', 'Re-transcribe', () => openRetranscribe(c), '',
      'Runs the recording again with the settings you choose. Replaces the current transcript.'));
  // the tutorial is what most people come for, so its buttons lead the row, tinted
  const lesson = [];
  // the lesson is a second thing made FROM the transcript, so it only appears once there is one;
  // a workday session is the exception, because its screens are the record even when nobody spoke
  if (!active && (rec.segment_count || ['session', 'package'].includes(rec.capture))) {
    if (rec.lesson_status === 'done') {
      lesson.push(el('a', {
        class: 'btn btn-tint', href: `/lessons/${c.id}/`, target: '_blank', rel: 'noopener',
        title: 'Opens the tutorial made from this recording.',
        html: `${ICONS.line}<span>Open Tutorial</span>`,
      }));
      // the same tutorial written for a model: one language, decisions and actions first, the
      // transcript left in its own file. An agent on this machine is given a path, not a page.
      if (rec.lesson_md) {
        lesson.push(btn('copy', 'Copy for AI', async e => {
          try {
            await navigator.clipboard.writeText(rec.lesson_md);
            ack(e.currentTarget, 'Copied');
          } catch {
            toast('Could not copy to the clipboard.', true);
          }
        }, '', 'Copies the path of the tutorial written for an AI. Paste it into Claude Code.'));
      }
      // the page with its pictures as one file, to send back to whoever the recording came from
      lesson.push(el('a', {
        class: 'btn', href: `/api/recordings/${c.id}/lesson.zip`,
        title: 'Downloads the tutorial and its pictures as one file. Opened from disk it reads on its own.',
        html: `${ICONS.download}<span>Download Tutorial</span>`,
      }));
      lesson.push(btn('redo', 'Tutorialize Again', () => openLessonPanel(c), '',
        'Makes the tutorial again from scratch. The current one is replaced.'));
    } else if (LESSON_RUNNING.includes(rec.lesson_status)) {
      // never `disabled`: that swallows the click and screen readers skip past it (design.md,
      // "A blocked action must point at what is blocking it"). It looks busy, and pressing it takes
      // you to where the work is being reported.
      lesson.push(el('button', {
        type: 'button', class: 'btn btn-tint working', 'aria-disabled': 'true',
        title: 'It is being made now. Press to see where it has got to.',
        html: `${ICONS.spinner}<span>Tutorializing…</span>`,
        onclick: () => revealTutorialProgress(c),
      }));
    } else {
      lesson.push(btn('line', rec.lesson_status === 'error' ? 'Try Tutorializing Again' : 'Tutorialize',
        () => openLessonPanel(c), 'btn-tint', 'Turns this recording into a tutorial you can read instead of watching it again.'));
    }
  }
  // a workday session goes to whoever writes its tutorial as one file: blurred screens and the
  // transcript, no sound and no window titles
  if (!active && rec.capture === 'session') {
    if (rec.package?.status === 'packing') {
      // never `disabled` (design.md, "A blocked action must point at what is blocking it"): it looks
      // busy, and pressing it takes you to the line that says how far it has got
      items.push(el('button', {
        type: 'button', class: 'btn working', 'aria-disabled': 'true',
        title: 'It is being packed now. Press to see where it has got to.',
        html: `${ICONS.spinner}<span>Packing…</span>`,
        onclick: () => revealTutorialProgress(c),
      }));
    } else {
      items.push(btn('folder', rec.package?.status === 'done' ? 'Pack Again' : 'Pack for Tutorial', () => startPack(c), '',
        'Only for a tutorial written on another computer: blurs the personal data on this session\'s screens and packs them with the transcript into one file. No sound and no window titles go in it. On this computer, Tutorialize needs no package.'));
      if (rec.package?.status === 'done') {
        items.push(btn('folder', 'Show the Package', () => api(`/api/recordings/${c.id}/package/show`, { method: 'POST' }), '',
          `Opens the folder with the file selected: ${rec.package.path}`));
      }
    }
  }
  // a file holding both halves can give one of them up; the transcript is already saved either way
  if (!active && rec.has_video && rec.has_audio) {
    items.push(btn('screen', 'Remove Video', () => confirmStrip(c, 'video'), '',
      'Throws the picture away and keeps the sound. The transcript stays as it is.'));
    items.push(btn('muted', 'Remove Sound', () => confirmStrip(c, 'audio'), '',
      'Throws the sound away and keeps the picture. The transcript stays as it is.'));
  }
  // nothing can be thrown away while it is still being written into: the recorder's own Stop is the
  // only way out of a recording, and it is in the pane where it was started
  if (!rec.live) items.push(iconOnlyBtn('trash', 'Delete Recording', () => confirmDelete(c), 'danger'));
  items.unshift(...lesson);
  c.actions.replaceChildren(...items);
}

async function copyText(c, button) {
  const names = state.recs.get(c.id)?.speaker_names ?? {};
  const text = c.segs.filter(s => !s.hidden).map(s => {
    const name = names[String(s.speaker)];
    return name ? `${name}: ${s.text}` : s.text;
  }).join('\n');
  try {
    await navigator.clipboard.writeText(text);
    ack(button, 'Copied');
  } catch {
    toast('Could not copy to the clipboard.', true);
  }
}

/**
 * Dropping half a recording cannot be undone, so it is asked first, in the actions row itself —
 * the same shape Delete uses. The card is rebuilt afterwards because the player changes with it.
 */
function confirmStrip(c, drop) {
  const keep = drop === 'video' ? 'sound' : 'picture';
  c.actions.replaceChildren(
    el('span', { class: 'confirm-text' }, `Remove the ${drop === 'video' ? 'picture' : 'sound'} for good, keeping the ${keep}?`),
    btn('', 'Cancel', () => renderActions(c), '', 'Leaves the recording as it is.'),
    btn('trash', `Yes, Remove ${drop === 'video' ? 'Video' : 'Sound'}`, async e => {
      e.currentTarget.disabled = true;
      c.audio.pause();
      const r = await api(`/api/recordings/${c.id}/strip`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ drop }),
      });
      if (!r) return renderActions(c);
      toast(drop === 'video' ? 'The picture was removed. The sound and the transcript are still here.'
                             : 'The sound was removed. The picture and the transcript are still here.');
      rebuildCard(c.id);
    }, 'solid-danger'));
}

/** The player is built once per card, so a card whose media changed is thrown away and built again. */
function rebuildCard(id) {
  const c = state.cards.get(id);
  if (!c) return;
  c.el.remove();
  state.cards.delete(id);
  refresh().then(() => revealCard(id));
}

const PLACEHOLDER_NAME = /^(?:[XYZWVUTS]|Speaker \d+)$/;

/** True while the speakers are either undetected or still carrying the letters we gave them. */
function unnamedSpeakers(c) {
  const names = Object.values(state.recs.get(c.id)?.speaker_names || {});
  return !names.length || names.every(n => !n || PLACEHOLDER_NAME.test(n.trim()));
}

/**
 * Letting a transcript out while its speakers are still X and Y is almost always a mistake, but it
 * is the reader's call, so this asks instead of refusing and offers the one-click way to fix it
 * first. The same question guards every way the text leaves: the export file and the clipboard.
 */
function confirmUnnamed(c, kind) {
  const names = Object.values(state.recs.get(c.id)?.speaker_names || {});
  const verb = kind === 'copy' ? 'Copy' : 'Export';
  c.actions.replaceChildren(
    el('span', { class: 'confirm-text' }, names.length
      ? `The speakers are still called X and Y. ${verb} with those names?`
      : `No speaker names are in this transcript yet. ${verb} it anyway?`),
    btn('people', names.length ? 'Name Them' : 'Detect Speakers', () => {
      renderActions(c);
      if (!names.length) return openDetectSpeakers(c);
      const chip = c.speakerBar.querySelector('.spk-chip');
      chip?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      chip?.click();
    }, 'primary', names.length ? 'Opens the first speaker for renaming.' : 'Works out who speaks on each line.'),
    btn(kind === 'copy' ? 'copy' : 'md', `${verb} Anyway`, e => {
      if (kind === 'copy') return copyText(c, e.currentTarget);
      renderActions(c);
      if (saveTo.path) return void saveFile(c, 'md');
      const link = el('a', { href: `/api/recordings/${c.id}/export.md`, download: '' });
      document.body.append(link);
      link.click();
      link.remove();
      toast(`Downloading “${state.recs.get(c.id).title}.md” to your Downloads folder.`);
    }, '', kind === 'copy' ? 'Copies it with the names as they are.' : 'Downloads it with the names as they are.'));
}

function confirmDelete(c) {
  const rec = state.recs.get(c.id);
  const running = ACTIVE.includes(rec.status);
  c.actions.replaceChildren(
    el('span', { class: 'confirm-text' }, running ? 'Stop and delete this recording?' : 'Delete this recording and its transcript?'),
    btn('', 'Cancel', () => renderActions(c), '', 'Keeps this recording.'),
    btn('trash', 'Yes, Delete', async e => {
      e.currentTarget.disabled = true;
      if (await api(`/api/recordings/${c.id}`, { method: 'DELETE' })) {
        c.audio.pause();
        c.el.remove();
        state.cards.delete(c.id);
        state.recs.delete(c.id);
        renderSummary();
        toast('Recording deleted.');
      } else renderActions(c);
    }, 'solid-danger'));
}

function openRetranscribe(c) {
  const rec = state.recs.get(c.id);
  const models = state.config.models;
  const nextBetter = models.find(m => m.id !== rec.model) ?? models[0];
  const choice = {
    language: rec.language, model: nextBetter.id,
    speakers: rec.speaker_count == null ? 'auto' : String(rec.speaker_count),
    sourceMap: rec.source_map, splitMic: !!rec.split_mic, splitFar: !!rec.split_far,
  };
  const edits = c.segs.filter(s => s.original_text != null).length;
  const note = el('div', { class: 'panel-note' }, edits
    ? `The current transcript is replaced, including your ${plural(edits, 'revised line')}.`
    : 'The current transcript is replaced.');
  const quality = el('div', {});
  const speakers = el('div', {});
  const renderOptions = () => {
    quality.replaceChildren(
      el('div', { class: 'caption' }, 'Quality'),
      qualityRadios(choice, rec.duration, renderOptions));
    speakers.replaceChildren(...(choice.sourceMap
      ? [el('div', { class: 'caption' }, 'Speaker Labels'),
         sidesPick(choice, renderOptions),
         el('div', { class: 'option-hint' }, sidesNote(rec.duration, choice))]
      : [el('div', { class: 'caption' }, 'Speaker Labels'),
         segmented('Speakers', state.config.speakers, choice.speakers, id => { choice.speakers = id; renderOptions(); }),
         el('div', { class: 'option-hint' }, choice.speakers === '1'
           ? 'One person: no speaker labels.'
           : 'Speakers are detected again as part of this run.')]));
  };
  renderOptions();
  c.panel.replaceChildren(
    el('div', { class: 'panel-title' }, 'Re-transcribe This Recording'),
    el('div', { class: 'row' },
      el('div', {}, el('div', { class: 'caption' }, 'Language'),
        languageSelect(choice.language, value => { choice.language = value; })),
      quality),
    speakers,
    note,
    el('div', { class: 'rec-actions', style: 'margin-top:0' },
      btn('redo', 'Start', async e => {
        e.currentTarget.disabled = true;
        const r = await api(`/api/recordings/${c.id}/retranscribe`, {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(choice),
        });
        if (r) { resetTranscript(c); updateCard(c, r); refresh(); } else e.currentTarget.disabled = false;
      }, 'primary', 'Starts the new run. The current transcript is replaced.'),
      btn('', 'Cancel', () => { c.panel.hidden = true; }, '', 'Closes this panel and changes nothing.')));
  showPanel(c);
}

function showPanel(c) {
  c.panel.hidden = false;
  // the panel sits right under the card's pinned header, so "nearest" would tuck its top beneath it:
  // it is brought down to start just below the header instead
  const head = c.sticky.getBoundingClientRect().bottom;
  const r = c.panel.getBoundingClientRect();
  if (r.top < head + 8) window.scrollBy({ top: r.top - head - 8, behavior: 'smooth' });
  else if (r.bottom > window.innerHeight) c.panel.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
}

function startRename(c) {
  const rec = state.recs.get(c.id);
  const input = el('input', {
    class: 'title-input', value: rec.title, 'aria-label': 'Recording title', name: 'vtt-title-entry',
    autocomplete: 'off', autocorrect: 'off', autocapitalize: 'off', spellcheck: 'false',
    'data-1p-ignore': true, 'data-lpignore': 'true', 'data-form-type': 'other',
  });
  c.title.replaceWith(input);
  c.renameBtn.style.visibility = 'hidden';  // keep its space: removing it would shorten the row
  input.focus();
  input.select();
  let finished = false;
  const finish = async save => {
    if (finished) return;
    const t = input.value.trim();
    if (save && !t) { input.setAttribute('aria-invalid', 'true'); return; }
    finished = true;
    input.replaceWith(c.title);
    c.renameBtn.style.visibility = '';
    if (!save || t === rec.title) return;
    c.title.textContent = t;
    const r = await api(`/api/recordings/${c.id}`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title: t }),
    });
    if (r) {
      updateCard(c, r);
      toast(r.file_name !== rec.file_name ? `Title saved. Audio file renamed to “${r.file_name}”.` : 'Title saved.');
    } else c.title.textContent = rec.title;
  };
  input.addEventListener('input', () => input.removeAttribute('aria-invalid'));
  input.addEventListener('keydown', e => {
    if (e.key === 'Enter') finish(true);
    if (e.key === 'Escape') finish(false);
  });
  input.addEventListener('blur', () => { if (!input.value.trim()) finish(false); else finish(true); });
}


// ---------------------------------------------------------- command palette (Ctrl/Cmd + K)
// Ported from the shadcn/cmdk SearchModal: same modal, input, 380px list, item row
// (icon · title + description · category) and empty state, written against our own tokens.

const PALETTE_LIMIT = 60;
const palette = { open: false, query: '', items: [], active: 0, el: null };

function buildPalette() {
  const input = el('input', {
    type: 'text', class: 'palette-input', placeholder: 'Search…', 'aria-label': 'Search transcripts',
    name: 'vtt-palette-entry', autocomplete: 'off', autocorrect: 'off', autocapitalize: 'off', spellcheck: 'false',
    'data-1p-ignore': true, 'data-lpignore': 'true', 'data-form-type': 'other',
  });
  const list = el('div', { class: 'palette-list', role: 'listbox', 'aria-label': 'Results' });
  const panel = el('div', { class: 'palette', role: 'dialog', 'aria-modal': 'true', 'aria-label': 'Search' },
    el('div', { class: 'palette-head' }, el('span', { class: 'palette-search-icon', html: ICONS.search }), input),
    list);
  const overlay = el('div', { class: 'palette-overlay', hidden: true }, panel);
  overlay.addEventListener('mousedown', e => { if (e.target === overlay) closePalette(); });
  input.addEventListener('input', () => { palette.query = input.value; renderPalette(); });
  input.addEventListener('keydown', e => {
    if (e.key === 'ArrowDown') { e.preventDefault(); movePalette(1); }
    if (e.key === 'ArrowUp') { e.preventDefault(); movePalette(-1); }
    if (e.key === 'Enter') { e.preventDefault(); pickPalette(palette.active); }
    if (e.key === 'Escape') { e.preventDefault(); closePalette(); }
  });
  document.body.append(overlay);
  palette.el = { overlay, panel, input, list };
}

function openPalette() {
  if (!palette.el) buildPalette();
  for (const c of state.cards.values()) wantLines(c);  // a search covers every recording
  palette.open = true;
  palette.el.overlay.hidden = false;
  palette.el.input.value = palette.query;
  palette.el.input.focus();
  palette.el.input.select();
  renderPalette();
}

function closePalette() {
  palette.open = false;
  if (palette.el) palette.el.overlay.hidden = true;
}

/** Every visible transcript line of every loaded recording, as palette items. */
function paletteMatches(query) {
  if (!query) return [];
  const needle = query.toLocaleLowerCase('tr');
  const many = state.cards.size > 1;
  const items = [];
  for (const c of state.cards.values()) {
    const rec = state.recs.get(c.id);
    const names = rec?.speaker_names ?? {};
    for (const seg of c.segs) {
      if (seg.hidden || !seg.text.toLocaleLowerCase('tr').includes(needle)) continue;
      items.push({
        card: c, seg,
        title: seg.text,
        description: [names[String(seg.speaker)], many ? rec?.title : null].filter(Boolean).join(' · ') || 'Transcript line',
        category: fmtTs(seg.start),
        speaker: seg.speaker,
      });
      if (items.length >= PALETTE_LIMIT) return items;
    }
  }
  return items;
}

function renderPalette() {
  palette.items = paletteMatches(palette.query.trim());
  palette.active = 0;
  const { list } = palette.el;
  if (!palette.query.trim()) {
    list.replaceChildren(el('div', { class: 'palette-empty' },
      el('span', { class: 'palette-empty-icon', html: ICONS.search }),
      el('p', {}, 'Type to search every transcript.')));
    return;
  }
  if (!palette.items.length) {
    list.replaceChildren(el('div', { class: 'palette-empty' },
      el('span', { class: 'palette-empty-icon', html: ICONS.search }),
      el('p', {}, `No lines found for “${palette.query.trim()}”`),
      el('button', { type: 'button', class: 'btn ghost', onclick: () => { palette.query = ''; palette.el.input.value = ''; palette.el.input.focus(); renderPalette(); } }, 'Clear search')));
    return;
  }
  list.replaceChildren(...palette.items.map((item, i) => el('div', {
    class: `palette-item${i === palette.active ? ' active' : ''}${item.speaker != null ? ` spk-${item.speaker % SPEAKER_COLORS}` : ''}`,
    role: 'option', 'aria-selected': String(i === palette.active),
    onmousemove: () => setPaletteActive(i),
    onclick: () => pickPalette(i),
  },
    el('span', { class: 'palette-item-icon', html: ICONS.line }),
    el('div', { class: 'palette-item-text' },
      el('p', { class: 'palette-item-title' }, item.title),
      el('p', { class: 'palette-item-desc' }, item.description)),
    el('p', { class: 'palette-item-category' }, item.category))));
}

function setPaletteActive(i) {
  const rows = [...palette.el.list.children];
  rows[palette.active]?.classList.remove('active');
  rows[palette.active]?.setAttribute('aria-selected', 'false');
  palette.active = Math.max(0, Math.min(i, palette.items.length - 1));
  const row = rows[palette.active];
  if (!row) return;
  row.classList.add('active');
  row.setAttribute('aria-selected', 'true');
  row.scrollIntoView({ block: 'nearest' });
}

function movePalette(step) {
  if (!palette.items.length) return;
  setPaletteActive((palette.active + step + palette.items.length) % palette.items.length);
}

/** Selecting a line closes the palette and takes the reader to it. */
function pickPalette(i) {
  const item = palette.items[i];
  if (!item) return;
  closePalette();
  const { card: c, seg } = item;
  if (!c.expanded) setExpanded(c, true);
  const row = c.transcript.children[seg.idx];
  if (!row) return;
  row.scrollIntoView({ block: 'center', behavior: 'smooth' });
  row.classList.add('flash');
  setTimeout(() => row.classList.remove('flash'), 1600);
}

document.addEventListener('keydown', e => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    palette.open ? closePalette() : openPalette();
  }
});

// ------------------------------------------------------------ list

function renderSkeleton() {
  const sk = () => el('div', { class: 'card skeleton' },
    el('div', { class: 'sk', style: 'height:18px;width:45%' }),
    el('div', { class: 'sk', style: 'height:12px;width:30%;margin-top:10px' }),
    el('div', { class: 'sk', style: 'height:40px;margin-top:16px;border-radius:20px' }),
    el('div', { class: 'sk', style: 'height:12px;width:90%;margin-top:18px' }),
    el('div', { class: 'sk', style: 'height:12px;width:80%;margin-top:10px' }));
  listEl.replaceChildren(sk(), sk());
}

function renderSummary() {
  const recs = [...state.recs.values()];
  const total = recs.reduce((a, r) => a + (r.duration || 0), 0);
  const running = recs.filter(r => ACTIVE.includes(r.status)).length;
  let text = recs.length ? `${plural(recs.length, 'recording')} · ${fmtLong(total)} of audio` : '';
  if (running) text += ` · ${running} in progress`;
  document.getElementById('summary').textContent = text;
  let empty = listEl.querySelector('.empty');
  if (!recs.length && !empty) {
    listEl.append(el('div', { class: 'card empty' }, 'No recordings yet. Drop an audio file above to transcribe it.'));
  } else if (recs.length && empty) empty.remove();
}

async function refresh() {
  clearTimeout(state.pollTimer);
  const list = await api('/api/recordings');
  if (list) {
    if (!state.loaded) { listEl.replaceChildren(); state.loaded = true; }
    const ids = new Set(list.map(r => r.id));
    for (const [id, c] of state.cards) {
      if (!ids.has(id)) { c.el.remove(); state.cards.delete(id); state.recs.delete(id); }
    }
    for (const rec of list) state.recs.set(rec.id, rec);
    let prev = null;
    for (const rec of list) {
      let c = state.cards.get(rec.id);
      if (!c) { c = createCard(rec); state.cards.set(rec.id, c); nearCard.observe(c.el); }
      const want = prev ? prev.el.nextElementSibling : listEl.firstElementChild;
      if (want !== c.el) listEl.insertBefore(c.el, want);
      updateCard(c, rec);
      prev = c;
    }
    renderSummary();
    setTimeout(linesWhenIdle, 1500);  // after the cards on screen have their lines and picture
    // `#recording-<id>`: the tray opens the page on the session it just saved, so the card is shown
    // the moment it exists, once, and the address is cleaned so a reload does not jump again
    const asked = /^#recording-(\d+)$/.exec(location.hash);
    if (asked && state.cards.has(Number(asked[1]))) {
      history.replaceState(null, '', location.pathname);
      requestAnimationFrame(() => revealCard(Number(asked[1])));
    }
  }
  const anyActive = [...state.recs.values()].some(r => ACTIVE.includes(r.status) || r.package?.status === 'packing');
  state.pollTimer = setTimeout(refresh, anyActive ? POLL_MS : IDLE_POLL_MS);
}

window.addEventListener('resize', () => { for (const c of state.cards.values()) updateExpand(c); });
document.addEventListener('visibilitychange', () => { if (!document.hidden && state.config) refresh(); });
window.addEventListener('hashchange', () => { if (state.config) refresh(); });  // #recording-<id> on an open page

document.getElementById('search-trigger')?.addEventListener('click', openPalette);

/**
 * Everything that comes to rest under the top bar is measured from the bar itself: a hard-coded
 * height is wrong at another zoom level or font size, and then the transcript shows through the gap.
 */
function syncBarHeight() {
  const bar = document.querySelector('.topbar');
  // ceil, never round: a fractional bar height (display scaling, browser zoom) must push the resting
  // line DOWN, so the mask can never end a fraction of a pixel above the card it covers
  if (bar) document.documentElement.style.setProperty('--bar-h', `${Math.ceil(bar.getBoundingClientRect().height)}px`);
}

(async function init() {
  const brand = document.querySelector('.brand');
  if (brand) brand.title = `Build ${BUILD}`;
  syncBarHeight();
  window.addEventListener('resize', syncBarHeight);
  if (document.fonts?.ready) document.fonts.ready.then(syncBarHeight);
  renderSkeleton();
  state.config = await api('/api/config');
  if (!state.config) return;
  const where = await api('/api/settings');
  if (where) applySaveFolder(where);
  document.getElementById('save-folder')
    ?.addEventListener('click', e => openSaveFolderMenu(e.currentTarget));
  document.getElementById('writer-chip')
    ?.addEventListener('click', e => openWriterMenu(e.currentTarget));
  api('/api/writer').then(st => {
    applyWriter(st);
    // back from OpenRouter's own page: say how it went, then take the address back to plain
    const query = new URLSearchParams(location.search);
    const back = query.get('writer');
    if (!back) return;
    history.replaceState(null, '', location.pathname);
    if (back === 'openrouter-connected') toast('OpenRouter is connected. Tutorials are written through it from now on.');
    else toast(back === 'openrouter-cancelled' ? 'OpenRouter was not connected: the approval was cancelled.'
      : `OpenRouter could not be connected: ${(query.get('why') || 'no reason was given').replace(/\.?$/, '.')}`, back !== 'openrouter-cancelled');
  });
  initUpload();
  initRecord();
  await refresh();
})();
