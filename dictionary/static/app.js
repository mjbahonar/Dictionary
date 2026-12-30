'use strict';
// Dictionary page: an offline, read-only English dictionary over the saved databases. Interface text comes
// from dictionary/i18n.py. Taken from Anki Card Generator's Dictionary page, without online lookups.

const $ = (selector) => document.querySelector(selector);
const state = { token: '', lang: document.documentElement.dataset.keptLang || localStorage.getItem('gui.lang') || 'en', strings: {}, info: null };

// Flags for the interface language picker, drawn inline (flag emoji do not render on Windows).
function usFlag() {
  const stripe = 20 / 13;
  let svg = '<rect width="30" height="20" fill="#b22234"/>';
  for (let i = 1; i < 13; i += 2) svg += `<rect y="${(i * stripe).toFixed(3)}" width="30" height="${stripe.toFixed(3)}" fill="#fff"/>`;
  svg += `<rect width="12" height="${(7 * stripe).toFixed(3)}" fill="#3c3b6e"/>`;
  for (let row = 0; row < 5; row += 1) {
    for (let col = 0; col < 6 - (row % 2); col += 1) {
      svg += `<circle cx="${(1.1 + col * 2 + (row % 2)).toFixed(2)}" cy="${(1.1 + row * 2.05).toFixed(2)}" r="0.42" fill="#fff"/>`;
    }
  }
  return svg;
}
const FLAGS = {
  us: usFlag(),
  // Iran's lion-and-sun flag, simplified for a small icon: tricolour, the sun rising behind a lion that
  // faces left with a raised sword.
  'ir-lion-sun': '<rect width="30" height="20" fill="#fff"/><rect width="30" height="6.67" fill="#239f40"/>'
    + '<rect y="13.33" width="30" height="6.67" fill="#da0000"/>'
    + '<g stroke="#f2a900" stroke-width="0.5" stroke-linecap="round">'
    + [0, 30, 60, 90, 120, 150, 180, 210, 240, 270, 300, 330].map((a) => {
      const r = Math.PI * a / 180;
      return `<line x1="${(16.9 + 1.6 * Math.cos(r)).toFixed(2)}" y1="${(8.2 + 1.6 * Math.sin(r)).toFixed(2)}" x2="${(16.9 + 2.5 * Math.cos(r)).toFixed(2)}" y2="${(8.2 + 2.5 * Math.sin(r)).toFixed(2)}"/>`;
    }).join('') + '</g>'
    + '<circle cx="16.9" cy="8.2" r="1.6" fill="#f7b500"/>'
    + '<g fill="#c8901c">'
    + '<rect x="12.6" y="9.45" width="5.2" height="1.75" rx="0.85"/>'
    + '<rect x="12.85" y="10.6" width="0.5" height="2.05" rx="0.2"/><rect x="13.7" y="10.6" width="0.5" height="2.05" rx="0.2"/>'
    + '<rect x="16.35" y="10.6" width="0.5" height="2.05" rx="0.2"/><rect x="17.15" y="10.6" width="0.5" height="2.05" rx="0.2"/>'
    + '</g>'
    + '<path d="M17.7 10c.7-.2 1-.8 1-1.6" fill="none" stroke="#c8901c" stroke-width="0.4" stroke-linecap="round"/>'
    + '<circle cx="18.7" cy="8.3" r="0.4" fill="#9a6410"/>'
    + '<circle cx="12.75" cy="9.35" r="1.35" fill="#9a6410"/>'
    + '<circle cx="12.25" cy="9.45" r="0.75" fill="#d9a43a"/>'
    + '<circle cx="11.95" cy="9.3" r="0.12" fill="#3a2a10"/>'
    + '<line x1="13.25" y1="9.7" x2="11.6" y2="6.35" stroke="#9aa0a6" stroke-width="0.38" stroke-linecap="round"/>'
    + '<line x1="12.45" y1="8.35" x2="13.35" y2="7.95" stroke="#9aa0a6" stroke-width="0.32" stroke-linecap="round"/>',
};
const flagIcon = (code) => (FLAGS[code] ? `<svg class="flag" viewBox="0 0 30 20" aria-hidden="true">${FLAGS[code]}</svg>` : '');


// ---------------------------------------------------------------- helpers
function t(key, vars = {}, fallback) {
  let text = state.strings[key] ?? fallback ?? key;
  for (const [name, value] of Object.entries(vars)) text = text.replaceAll('{' + name + '}', () => value);  // A function: a "$" in a word stays as it is.
  return text;
}
const humanize = (key) => key.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === 'class') node.className = value;
    else if (key === 'text') node.textContent = value;
    else if (key === 'html') node.innerHTML = value; // Only used for built-in icons.
    else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? '' : value);
  }
  for (const child of children.flat()) if (child !== null && child !== undefined) node.append(child);
  return node;
}

async function api(method, url, body) {
  let response;
  try {
    response = await fetch(url, {
      method, headers: { 'X-Token': state.token, 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw { status: 0, error: t('error.network') };
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw { status: response.status, error: response.status === 403 ? t('error.token', {}, data.error) : data.error || response.statusText };
  return data;
}

function banner(kind, text) {
  const node = $('#banner');
  node.hidden = !text;
  node.className = 'banner ' + kind;
  node.textContent = text || '';
}

async function load() {
  const info = await api('GET', '/api/state?lang=' + encodeURIComponent(state.lang));
  state.info = info;
  state.strings = info.strings;
  const meta = info.strings._meta || { dir: 'ltr' };
  document.documentElement.dir = meta.dir;
  document.documentElement.lang = state.lang;
  document.title = t('app.title') + ' — ' + t('app.subtitle');
  document.querySelectorAll('[data-t]').forEach((node) => { node.textContent = t(node.dataset.t); });
  $('#menu-toggle').title = t('app.menu');
  $('#menu-toggle').setAttribute('aria-label', t('app.menu'));
  for (const [id, key] of [['#bar-search', 'app.search'], ['#bar-list', 'wl.open'], ['#bar-history', 'history.open'], ['#bar-settings', 'settings.open'],
    ['#drawer-close', 'app.close'], ['#to-top', 'app.top'], ['#toc-button', 'dict.toc']]) {
    $(id).title = t(key);
    $(id).setAttribute('aria-label', t(key));
  }
  $('#version').textContent = 'v' + info.app_version;
  $('#databases-folder').textContent = info.databases_folder;
  $('#audio-folder').textContent = info.audio_folder;
  renderLanguagePicker(info.languages);
  refreshList();
  $('#language-picker').hidden = info.languages.length < 2;
  renderThemePicker();
  banner('', '');
  if (!$('#settings').hidden) $('#settings').replaceChildren(renderSettings());
  if (!$('#history').hidden) { $('#history').hidden = true; toggleHistory(); }
  if (!$('#wordlist').hidden) { $('#wordlist').hidden = true; toggleWordList(); }
  $('#side-dbs').replaceChildren();
  $('#page').replaceChildren(renderDictionary());
  placeDatabases();
  if (!state.greeted && !info.settings.found.length && $('#settings').hidden) toggleSettings();  // The first start: what to set up.
  state.greeted = true;
}

// The "Search in" chips stand in the settings panel on a wide window, on the page on a narrow one.
const WIDE = matchMedia('(min-width: 861px)');
function placeDatabases() {
  const chips = document.querySelector('.dict-dbs');
  const place = WIDE.matches ? $('#side-dbs') : document.querySelector('.dict-dbs-home');
  if (chips && place && chips.parentElement !== place) place.append(chips);
}
WIDE.addEventListener('change', placeDatabases);

// ---------------------------------------------------------------- theme
// Modern (follows the computer's light or dark mode), Paper (a printed dictionary), Forest (deep green, dark),
// Bold (black borders, yellow), Retro (an amber monitor, dark), Lord of the Rings (night, gold and embers, a glowing ring), Old Newspaper (aged newsprint, light or dark), and four in the style of
// other systems: Ubuntu (aubergine and orange), Windows XP (blue and beige), macOS and iOS. Kept in this browser; theme.js puts
// it on the page before it is drawn.
const THEMES = ['modern', 'calm', 'paper', 'forest', 'bold', 'retro', 'middleearth', 'gazette', 'monsters', 'ubuntu', 'xp', 'mac', 'ios', 'notebook'];
const currentTheme = () => (THEMES.includes(document.documentElement.dataset.theme) ? document.documentElement.dataset.theme : 'modern');

// A drop-down list like the language one: the theme's swatch and name, the list opening up or down, where
// there is more room.
function renderThemePicker() {
  const now = currentTheme();
  $('#theme-button').replaceChildren(el('span', { class: 'theme-swatch ' + now }), el('span', { class: 'lang-name', text: t('theme.' + now) }),
    el('span', { class: 'lang-caret', text: '▾' }));
  $('#theme-menu').replaceChildren(...THEMES.map((name) => el('li', {
    role: 'option', tabindex: '-1', 'aria-selected': String(name === now), 'data-theme-name': name,
    onclick: () => { toggleThemeMenu(false); chooseTheme(name); $('#theme-button').focus(); },
    onkeydown: (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggleThemeMenu(false); chooseTheme(name); $('#theme-button').focus(); } },
  }, el('span', { class: 'theme-swatch ' + name }), el('span', { class: 'lang-name', text: t('theme.' + name) }))));
}

function toggleThemeMenu(open) {
  const menu = $('#theme-menu');
  const show = open ?? menu.hidden;
  menu.hidden = !show;
  $('#theme-button').setAttribute('aria-expanded', String(show));
  if (!show) return;
  // Up or down, whichever has more room in the window, and no taller than that room.
  const box = $('#theme-button').getBoundingClientRect();
  const above = box.top - 12;
  const below = innerHeight - box.bottom - 12;
  const down = below > above;
  // Placed on the window, not in the side bar, so the side bar's own scrolling never cuts it off.
  Object.assign(menu.style, { position: 'fixed', left: box.left + 'px', width: box.width + 'px', right: 'auto',
    top: down ? box.bottom + 6 + 'px' : 'auto', bottom: down ? 'auto' : innerHeight - box.top + 6 + 'px',
    maxHeight: Math.max(160, down ? below : above) + 'px' });
  const chosen = menu.querySelector('[aria-selected="true"]') || menu.firstElementChild;
  // Only the list scrolls to the chosen theme, not the side bar around it.
  if (chosen) menu.scrollTop = Math.max(0, chosen.offsetTop - (menu.clientHeight - chosen.offsetHeight) / 2);
  chosen?.focus({ preventScroll: true });
}

// The theme and language are kept by the app itself (page.json), so that the next start has them on any port
// and in any browser.
function keepPage() {
  api('POST', '/api/page', { theme: currentTheme(), lang: state.lang }).catch(() => {});
}

function chooseTheme(name) {
  document.documentElement.dataset.theme = name;
  try { localStorage.setItem('gui.theme', name); } catch { /* Not kept: private window. */ }
  keepPage();
  renderThemePicker();
  updateSheets();
}

// ---------------------------------------------------------------- settings
// Everything the program uses, saved in settings.toml: the folders (typed or chosen in the computer's own
// dialog), the addresses to download them from, the packages, the start and the icon.
function renderSettings() {
  const current = state.info.settings;
  const inputs = {};
  const field = (label, row, help, extra) => el('div', { class: 'settings-field' }, el('label', { text: label }),
    el('div', { class: 'settings-row' }, ...row), help ? el('div', { class: 'hint', text: help }) : '', extra || '');
  const text = (key, label, placeholder = '') => {
    inputs[key] = el('input', { type: 'text', value: current[key] || '', spellcheck: 'false', autocomplete: 'off', dir: 'ltr', placeholder, 'aria-label': label });
    return inputs[key];
  };
  const chooser = (key, kind) => {
    const button = el('button', { class: 'btn', type: 'button', text: t(kind === 'list' ? 'settings.choose_file' : 'settings.browse'), onclick: async () => {
      button.disabled = true;
      try {
        const r = await api('POST', '/api/browse', { current: inputs[key].value, kind: kind || 'folder' });
        if (r.path) inputs[key].value = r.path;
      } catch (e) { banner('error', e.error); } finally { button.disabled = false; }
    } });
    return button;
  };
  const accent = el('select', { 'aria-label': t('settings.accent') }, ['us', 'uk'].map((a) => el('option', { value: a, text: a.toUpperCase(), selected: current.english_accent === a })));
  const found = el('div', { class: 'hint settings-found', text: current.found.length
    ? t('settings.found', { names: current.found.join(', ') }) : t('settings.none') });
  const port = el('input', { type: 'number', min: '0', max: '65535', value: String(current.port), dir: 'ltr', class: 'settings-port', 'aria-label': t('setup.port') });
  const openBrowser = el('input', { type: 'checkbox' });
  openBrowser.checked = current.open_browser;

  const values = () => ({ ...Object.fromEntries(Object.entries(inputs).map(([key, input]) => [key, input.value])),
    english_accent: accent.value, port: port.value, open_browser: openBrowser.checked });
  const keep = async () => { state.info.settings = await api('POST', '/api/settings', values()); };
  const reload = async () => {
    Object.assign(dict, { databases: null, choices: null, result: null, hits: null, card: null, saved: null });
    await load();
  };

  // A Download button saves the settings first: what is on the page is what is used.
  const progress = {};
  const buttons = [];
  const downloadButton = (kind, label) => {
    progress[kind] = el('div', { class: 'settings-job', hidden: true, role: 'status' });
    const button = el('button', { class: 'btn', type: 'button', text: label, onclick: async () => {
      buttons.forEach((b) => { b.disabled = true; });
      banner('', '');
      Object.values(progress).forEach((box) => { box.hidden = true; });
      try {
        const before = state.info.settings;
        await keep();
        if (['databases', 'word_list'].some((key) => before[key] !== state.info.settings[key])) await reload();  // The page behind follows.
        const setup = await api('POST', '/api/setup/download', { kind });
        if (card.isConnected) show(setup);
        else if (!$('#settings').hidden) $('#settings').replaceChildren(renderSettings());  // Drawn again: it shows the job.
      } catch (e) { banner('error', e.error); buttons.forEach((b) => { b.disabled = false; }); }
    } });
    buttons.push(button);
    return button;
  };
  const megabytes = (n) => (n / 1048576).toLocaleString(state.lang === 'fa' ? 'fa-IR' : undefined, { maximumFractionDigits: 1 });
  const source = (kind) => field(t('setup.' + kind + '_url'), [text(kind + '_url', t('setup.' + kind + '_url'), 'https://…'), downloadButton(kind, t('setup.download'))],
    t('setup.' + kind + '_url_help'), progress[kind]);

  const packages = el('ul', { class: 'settings-packages' });
  const fonts = el('div', { class: 'hint' });
  const icons = el('div', { class: 'settings-checks' });
  let timer = 0;
  let watching = false;  // A job that ran while this panel was open: the page is read again when it ends.
  function show(setup) {
    const job = setup.job;
    packages.replaceChildren(...setup.packages.map((p) => el('li', { class: p.ok ? 'ok' : 'missing' }, el('b', { text: p.name, dir: 'ltr' }),
      el('span', { text: p.ok ? t('setup.installed', { version: p.installed }) : t('setup.missing', { version: p.wanted }) }))));
    fonts.textContent = setup.fonts_missing.length ? t('setup.fonts_missing', { names: setup.fonts_missing.join(', ') }) : t('setup.fonts_all');
    icons.replaceChildren(...(setup.shortcut ? ['start', 'desktop'].map((place) => {
      const box = el('input', { type: 'checkbox', onchange: async () => {
        box.disabled = true;
        try { show(await api('POST', '/api/setup/shortcut', { place, on: box.checked })); } catch (e) { banner('error', e.error); box.checked = !box.checked; box.disabled = false; }
      } });
      box.checked = setup.shortcut[place];
      return el('label', {}, box, el('span', { text: t('setup.icon_' + place) }));
    }) : [el('div', { class: 'hint', text: t('setup.icon_windows') })]));
    buttons.forEach((b) => { b.disabled = job.running; });
    const box = progress[job.kind];
    if (box) {
      box.hidden = false;
      const parts = [];
      if (job.running) {
        const bar = el('progress', job.total ? { max: String(job.total), value: String(job.done) } : {});
        parts.push(bar, el('span', { text: job.kind === 'packages' ? t('setup.installing')
          : t('setup.running', { file: job.file || '…', done: megabytes(job.done), total: job.total ? megabytes(job.total) : '?' }) }));
        if (job.kind !== 'packages') parts.push(el('button', { class: 'btn ghost', type: 'button', text: t('setup.stop'), onclick: () => api('POST', '/api/setup/stop', {}).catch(() => {}) }));
      } else if (job.error) parts.push(el('span', { class: 'bad', text: job.error === 'Stopped' ? t('setup.stopped') : job.error }));
      else parts.push(el('span', { class: 'good', text: job.kind === 'packages' ? t('setup.packages_done')
        : t(job.saved_count ? 'setup.done' : 'setup.nothing_new', { count: job.saved_count, skipped: job.skipped_count }) }));
      box.replaceChildren(...parts);
    }
    if (job.running) { watching = true; clearTimeout(timer); timer = setTimeout(poll, 700); }
    else if (watching) { watching = false; if (job.kind === 'databases' && job.saved_count) reload(); }
  }
  async function poll() {
    if (!card.isConnected) return;
    try { show(await api('GET', '/api/setup')); } catch (e) { banner('error', e.error || t('error.network')); }
  }

  const close = () => { $('#settings').hidden = true; };
  const save = el('button', { class: 'btn primary', type: 'button', text: t('settings.save'), onclick: async () => {
    save.disabled = true;
    try {
      await keep();
      $('#settings').hidden = true;
      await reload();
      banner('ok', t('settings.saved'));
      setTimeout(() => { if ($('#banner').classList.contains('ok')) banner('', ''); }, 2500);
    } catch (e) { banner('error', e.error); save.disabled = false; }
  } });
  const part = (title) => el('h3', { class: 'settings-part', text: title });
  const packagesButton = downloadButton('packages', t('setup.install'));
  const card = el('div', { class: 'settings-card' },
    el('h2', { text: t('settings.title') }), el('p', { class: 'hint', text: t('settings.desc', { file: current.file }) }),
    current.found.length ? '' : el('div', { class: 'settings-welcome', text: t('setup.welcome') }),
    part(t('setup.databases')),
    field(t('settings.databases'), [text('databases', t('settings.databases')), chooser('databases')], t('settings.databases_help'), found),
    source('databases'),
    part(t('setup.audio')),
    field(t('settings.audio'), [text('audio', t('settings.audio')), chooser('audio')], t('settings.audio_help')),
    source('audio'),
    field(t('settings.accent'), [accent]),
    part(t('settings.word_list')),
    field(t('settings.word_list'), [text('word_list', t('settings.word_list'), 'D:\\Words.xlsx'), chooser('word_list', 'list')], t('settings.word_list_help')),
    part(t('setup.fonts')),
    field(t('setup.fonts_folder'), [text('fonts', t('setup.fonts_folder'), t('setup.fonts_default')), chooser('fonts')], t('setup.fonts_help'), fonts),
    source('fonts'),
    part(t('setup.packages')),
    packages,
    field(t('setup.packages_folder'), [text('packages', t('setup.packages_folder'), t('setup.packages_default')), chooser('packages'), packagesButton],
      t('setup.packages_help'), progress.packages),
    part(t('setup.start')),
    icons, el('div', { class: 'hint', text: t('setup.icon_help') }),
    el('div', { class: 'settings-checks' }, el('label', {}, openBrowser, el('span', { text: t('setup.open_browser') }))),
    field(t('setup.port'), [port], t('setup.port_help')),
    el('div', { class: 'settings-actions' }, el('button', { class: 'btn ghost', type: 'button', text: t('settings.cancel'), onclick: close }), save));
  setTimeout(poll, 0);
  return card;
}

function toggleSettings() {
  const box = $('#settings');
  if (!state.info) return;  // The page did not load (no session token).
  if (box.hidden) box.replaceChildren(renderSettings());
  box.hidden = !box.hidden;
  if (!box.hidden) { $('#history').hidden = true; $('#wordlist').hidden = true; }
}

// ---------------------------------------------------------------- word list and history
// "Add to list": the word goes at the end of the word list file chosen in Settings (.xlsx, .csv or .txt).
const PLUS_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>';
function flash(kind, text) {
  banner(kind, text);
  clearTimeout(flash.timer);
  flash.timer = setTimeout(() => { if ($('#banner').textContent === text) banner('', ''); }, 3200);
}
// The words already in the list ({lower case: row}), read when the page loads and after each change, so a
// word is checked before it is added: one already there shows a tick, and is not added again.
const listWords = { words: {}, file: '' };
const listFile = () => String(state.info?.settings?.word_list || '').split(/[\\/]/).pop();
const listKey = (word) => String(word || '').trim().replace(/\s+/g, ' ').toLowerCase();
const listRow = (word) => (Object.hasOwn(listWords.words, listKey(word)) ? listWords.words[listKey(word)] : 0);  // Its own: "constructor" is a word too.
async function refreshList() {
  try {
    listWords.words = state.info?.settings?.word_list ? (await api('GET', '/api/list/words')).words || {} : {};
  } catch { listWords.words = {}; }
  document.querySelectorAll('.dict-add').forEach((button) => markAdd(button));
}
function markAdd(button) {
  const word = button.dataset.word;
  const row = listRow(word);
  button.classList.toggle('in-list', !!row);
  button.innerHTML = row ? CHECK_ICON : PLUS_ICON;
  const label = row ? t('list.in_list', { word, file: listFile(), row }) : t('list.add_word', { word });
  button.title = label;
  button.setAttribute('aria-label', label);
}
async function addToList(word, button) {
  word = String(word || '').trim();
  if (!word) return;
  if (!state.info?.settings?.word_list) {
    flash('error', t('list.none'));
    if ($('#settings').hidden) toggleSettings();
    return;
  }
  const known = listRow(word);
  if (known) {  // Already there: said so, nothing written.
    flash('info', t('list.already', { word, file: listFile(), row: known }));
    return;
  }
  if (button) button.disabled = true;
  try {
    const r = await api('POST', '/api/list/add', { word });
    flash(r.added ? 'ok' : 'info', t(r.added ? 'list.added' : 'list.already', { word, file: r.file, row: r.row || '?' }));
    if (r.row) listWords.words[listKey(word)] = r.row;
  } catch (e) {
    flash('error', e.error);
  } finally {
    if (button) button.disabled = false;
    document.querySelectorAll('.dict-add').forEach((b) => markAdd(b));
  }
}
const addButton = (word) => {
  const button = el('button', { class: 'dict-copy dict-add', 'data-word': word, onclick: (e) => addToList(word, e.currentTarget) });
  markAdd(button);
  return button;
};

// Look a word up from anywhere (the history, the right-click menu): the dictionary page's own search.
function lookUp(word) {
  $('#history').hidden = true;
  $('#wordlist').hidden = true;
  $('#settings').hidden = true;
  if (dict.searchWord) dict.searchWord(word, { from: true });
  window.scrollTo({ top: 0 });
}

// History: every word looked up, kept by the server in history.json (so it stays when the window is closed).
async function toggleHistory() {
  const box = $('#history');
  if (!state.info) return;
  if (!box.hidden) { box.hidden = true; return; }
  $('#settings').hidden = true;
  $('#wordlist').hidden = true;
  box.hidden = false;
  box.replaceChildren(el('div', { class: 'settings-card history-card' }, el('div', { class: 'dict-skeleton' }, el('div', { class: 'sk sk-line' }))));
  try {
    box.replaceChildren(renderHistory(await api('GET', '/api/history')));
  } catch (e) { box.hidden = true; banner('error', e.error); }
}
function renderHistory(data) {
  let words = data.words || [];
  const filter = el('input', { type: 'search', placeholder: t('history.filter'), 'aria-label': t('history.filter'), dir: 'auto',
    autocomplete: 'off', spellcheck: 'false' });
  const list = el('div', { class: 'history-list' });
  const count = el('span', { class: 'badge' });
  const dayName = (stamp) => {
    const day = new Date(stamp);
    const today = new Date(); today.setHours(0, 0, 0, 0);
    const that = new Date(day); that.setHours(0, 0, 0, 0);
    const diff = Math.round((today - that) / 86400000);
    if (diff === 0) return t('history.today');
    if (diff === 1) return t('history.yesterday');
    return day.toLocaleDateString(state.lang === 'fa' ? 'fa-IR' : undefined, { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' });
  };
  const time = (stamp) => new Date(stamp).toLocaleTimeString(state.lang === 'fa' ? 'fa-IR' : undefined, { hour: '2-digit', minute: '2-digit' });
  let most = 400;  // Rows drawn; the button under them shows more.
  const draw = () => {
    const wanted = filter.value.trim().toLowerCase();
    const shown = wanted ? words.filter((w) => w.word.toLowerCase().includes(wanted)) : words;
    count.textContent = t('history.count', { count: words.length });
    if (!shown.length) {
      list.replaceChildren(el('p', { class: 'hint history-empty', text: t(words.length ? 'history.none_match' : 'history.empty') }));
      return;
    }
    const nodes = [];
    let last = '';
    for (const item of shown.slice(0, most)) {
      const day = dayName(item.last);
      if (day !== last) { nodes.push(el('div', { class: 'history-day', text: day })); last = day; }
      nodes.push(el('div', { class: 'history-row' },
        el('button', { class: 'history-word', dir: 'auto', text: item.word, title: t('dict.look_up', { word: item.word }), onclick: () => lookUp(item.word) }),
        item.count > 1 ? el('span', { class: 'history-times', title: t('history.times', { count: item.count }), text: '×' + item.count }) : null,
        el('span', { class: 'history-time', text: time(item.last) }),
        addButton(item.word),
        el('button', { class: 'dict-copy history-remove', title: t('history.remove'), 'aria-label': t('history.remove'),
          html: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>', onclick: async () => {
            try { words = (await api('POST', '/api/history/remove', { word: item.word })).words; draw(); } catch (e) { banner('error', e.error); }
          } })));
    }
    if (shown.length > most) nodes.push(el('button', { class: 'dict-more', type: 'button', text: t('dict.show_more', { count: shown.length - most }),
      onclick: () => { most += 400; draw(); } }));
    list.replaceChildren(...nodes);
  };
  filter.addEventListener('input', draw);
  const clearAll = el('button', { class: 'btn ghost', type: 'button', text: t('history.clear'), disabled: !words.length, onclick: async () => {
    if (!confirm(t('history.clear_confirm'))) return;
    try { words = (await api('POST', '/api/history/remove', { all: true })).words; clearAll.disabled = true; draw(); } catch (e) { banner('error', e.error); }
  } });
  draw();
  setTimeout(() => filter.focus(), 0);
  return el('div', { class: 'settings-card history-card' },
    el('div', { class: 'history-top' }, el('h2', { text: t('history.title') }), count),
    el('p', { class: 'hint', text: data.kept ? t('history.desc', { file: 'history.json' }) : t('history.not_kept') }),
    el('div', { class: 'settings-row' }, filter), list,
    el('div', { class: 'settings-actions' }, clearAll,
      el('button', { class: 'btn', type: 'button', text: t('settings.cancel'), onclick: () => { $('#history').hidden = true; } })));
}

// Right-click on any word of the page (a card, a hit, the history ...): look it up, add it to the list,
// copy it. A selection is taken whole; otherwise the word under the pointer. Not in text boxes, and
// Shift + right-click gives the browser's own menu.
const WORD_CHAR = /[\p{L}\p{M}\p{N}'’\-]/u;
function wordAt(x, y) {
  const roots = [...document.querySelectorAll('.dict-paper')].map((p) => p.shadowRoot).filter(Boolean);
  let node = null;
  let offset = 0;
  if (document.caretPositionFromPoint) {
    const pos = document.caretPositionFromPoint(x, y, { shadowRoots: roots });
    if (pos) { node = pos.offsetNode; offset = pos.offset; }
  } else if (document.caretRangeFromPoint) {
    const range = document.caretRangeFromPoint(x, y);
    if (range) { node = range.startContainer; offset = range.startOffset; }
  }
  if (!node || node.nodeType !== Node.TEXT_NODE) return '';
  const text = node.nodeValue;
  let start = offset;
  let end = offset;
  while (start > 0 && WORD_CHAR.test(text[start - 1])) start -= 1;
  while (end < text.length && WORD_CHAR.test(text[end])) end += 1;
  return text.slice(start, end).replace(/^['’\-]+|['’\-]+$/g, '');
}
function selectedText() {
  let text = String(window.getSelection() || '');
  if (!text.trim()) {
    for (const paper of document.querySelectorAll('.dict-paper')) {
      const inner = paper.shadowRoot?.getSelection?.();
      if (inner && String(inner).trim()) { text = String(inner); break; }
    }
  }
  return text;
}
function closeWordMenu() { document.querySelector('.word-menu')?.remove(); }
function openWordMenu(word, x, y) {
  closeWordMenu();
  const item = (icon, label, action) => el('button', { class: 'word-menu-item', role: 'menuitem', type: 'button',
    onclick: () => { closeWordMenu(); action(); } }, el('span', { class: 'word-menu-icon', html: icon }), el('span', { dir: 'auto', text: label }));
  const short = word.length > 40 ? word.slice(0, 38) + '…' : word;
  const menu = el('div', { class: 'word-menu', role: 'menu' },
    item(SEARCH_ICON, t('menu.look_up', { word: short }), () => lookUp(word)),
    listRow(word) ? item(CHECK_ICON, t('menu.in_list', { word: short, row: listRow(word) }), () => addToList(word))
      : item(PLUS_ICON, t('menu.add', { word: short }), () => addToList(word)),
    item(COPY_ICON, t('menu.copy', { word: short }), () => navigator.clipboard.writeText(word).catch(() => {})));
  document.body.append(menu);
  const box = menu.getBoundingClientRect();
  menu.style.left = Math.max(6, Math.min(x, innerWidth - box.width - 6)) + 'px';
  menu.style.top = Math.max(6, Math.min(y, innerHeight - box.height - 6)) + 'px';
  menu.querySelector('button').focus({ preventScroll: true });
}
document.addEventListener('contextmenu', (e) => {
  if (e.shiftKey || !state.info) return;
  const target = e.composedPath()[0];
  if (target instanceof Element && target.closest('input, textarea, select, [contenteditable="true"]')) return;
  const chosen = selectedText().replace(/\s+/g, ' ').trim();
  const word = chosen && chosen.length <= 80 ? chosen : wordAt(e.clientX, e.clientY);
  if (!word || !/\p{L}/u.test(word)) return;  // No word here: the browser's own menu.
  e.preventDefault();
  openWordMenu(word, e.clientX, e.clientY);
});
document.addEventListener('pointerdown', (e) => { if (!e.composedPath().some((n) => n instanceof Element && n.classList.contains('word-menu'))) closeWordMenu(); });
document.addEventListener('keydown', (e) => {
  const menu = document.querySelector('.word-menu');
  if (!menu) return;
  const items = [...menu.querySelectorAll('button')];
  const index = items.indexOf(document.activeElement);
  if (e.key === 'Escape') closeWordMenu();
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    items[(index + (e.key === 'ArrowDown' ? 1 : items.length - 1)) % items.length].focus();
  }
});
window.addEventListener('scroll', closeWordMenu, { passive: true });
window.addEventListener('resize', () => toggleThemeMenu(false));
document.addEventListener('scroll', (e) => { if (!$('#theme-menu').contains(e.target)) toggleThemeMenu(false); }, { capture: true, passive: true });
window.addEventListener('blur', closeWordMenu);

function renderLanguagePicker(languages) {
  const current = languages.find((l) => l.code === state.lang) || languages[0];
  $('#language-button').innerHTML = flagIcon(current.flag) + '<span class="lang-name"></span><span class="lang-caret">▾</span>';
  $('#language-button .lang-name').textContent = current.name;
  $('#language-menu').replaceChildren(...languages.map((l) => el('li', {
    role: 'option', tabindex: '-1', 'aria-selected': String(l.code === state.lang), 'data-code': l.code,
    onclick: () => chooseLanguage(l.code),
    onkeydown: (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); chooseLanguage(l.code); } },
  }, el('span', { html: flagIcon(l.flag), style: 'display:contents' }), el('span', { class: 'lang-name', text: l.name, dir: l.dir }))));
}

function toggleLanguageMenu(open) {
  const menu = $('#language-menu');
  const show = open ?? menu.hidden;
  menu.hidden = !show;
  $('#language-button').setAttribute('aria-expanded', String(show));
  if (show) (menu.querySelector('[aria-selected="true"]') || menu.firstElementChild)?.focus();
}

async function chooseLanguage(code) {
  toggleLanguageMenu(false);
  if (code === state.lang) return;
  state.lang = code;
  localStorage.setItem('gui.lang', state.lang);
  keepPage();
  await load();
}

// ---------------------------------------------------------------- dictionary page
function savedList(key) {
  try {
    const list = JSON.parse(localStorage.getItem(key) || '[]');
    return Array.isArray(list) ? list.filter((w) => typeof w === 'string') : [];
  } catch { return []; }
}
const dict = { q: '', result: null, loading: false, recent: savedList('dict.recent'), choices: null,
  source: localStorage.getItem('dict.source') || 'all', hits: null, card: null, saved: null,
  databases: null, off: savedList('dict.off_databases'), trail: [] };
const sourceName = (s) => t('source.' + s, {}, humanize(s));
// "Lexin · Persian" for a Lexin card in one of its languages; the dictionary's name otherwise.
const dictSourceName = (name, translation) =>
  name === 'lexin' && translation ? `${sourceName(name)} · ${t('option.' + translation, {}, humanize(translation))}` : sourceName(name);
const LANGUAGE_NAMES = { en: 'english', fa: 'persian', uk: 'ukrainian' };

const SPEAKER = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M18 6a8.5 8.5 0 0 1 0 12"/></svg>';
const COPY_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="8.5" y="8.5" width="11" height="11" rx="2.5"/><path d="M15.5 8.5V6a2.5 2.5 0 0 0-2.5-2.5H6A2.5 2.5 0 0 0 3.5 6v7A2.5 2.5 0 0 0 6 15.5h2.5"/></svg>';
const CHECK_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>';
// Copy text to the clipboard; the button shows a tick for a moment.
async function copyText(text, button) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const area = el('textarea', { style: 'position:fixed;opacity:0' });
    area.value = text;
    document.body.append(area);
    area.select();
    document.execCommand('copy');
    area.remove();
  }
  button.innerHTML = CHECK_ICON;
  button.classList.add('copied');
  button.title = t('dict.copied');
  clearTimeout(button._reset);
  button._reset = setTimeout(() => { button.innerHTML = COPY_ICON; button.classList.remove('copied'); button.title = t('dict.copy'); }, 1400);
}
const SEARCH_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/></svg>';
// Inside a result sheet: the card style, plus clickable pronunciation buttons.
const PAPER_CSS = `:host { display: block; }
  .dict-group, .dict-extra, .gt-container { scroll-margin-top: 18px; }
  .lexin-form-play { cursor: pointer; transition: background .15s, color .15s, border-color .15s, transform .1s; }
  .lexin-form-play:hover { background: var(--accent-soft); border-color: var(--accent); color: var(--accent); }
  .lexin-form-play:active { transform: scale(.94); }
  .lexin-form-play.playing { background: var(--accent); border-color: var(--accent); color: var(--accent-text); }
  .gt-container { background: var(--panel) !important; max-width: none !important; margin: 0 0 16px !important; padding: 18px 22px !important;
    border: 1px solid var(--line) !important; border-radius: 18px !important; box-shadow: var(--shadow) !important; }
  .gt-container:last-child { margin-bottom: 0 !important; }
  .lexin-form-note { margin-top: 6px !important; }
  .dict-sheet .lexin-form-note.told { display: block; width: auto; margin: 6px 0 12px !important; padding: 10px 14px; border-radius: 10px;
    border-color: transparent; background: color-mix(in srgb, var(--text) 7%, var(--panel)); color: var(--text); text-align: start; line-height: 1.6; }
  .dict-sheet .lexin-form-note.told::before { content: none; }
  .dict-sheet .lexin-form-note.told b { color: inherit; }
  .dict-sheet .lexin-form-note.told span { display: inline-block; color: var(--muted); }
  .dict-sheet .lexin-form-note.told div + div { margin-top: 2px; }
  .dict-sheet .dict-forms { padding: 6px; }
  .dict-sheet .dict-form-jump { all: unset; display: block; box-sizing: border-box; width: 100%; padding: 4px 8px; border-radius: 7px;
    cursor: pointer; color: inherit; font: inherit; line-height: 1.6; text-align: start; }
  .dict-sheet .dict-form-jump:hover { background: color-mix(in srgb, var(--text) 7%, transparent); }
  .dict-sheet .dict-form-jump:hover b:first-child { text-decoration: underline; text-underline-offset: 3px; }
  .dict-sheet .dict-form-jump:focus-visible { outline: 2px solid var(--accent, currentColor); outline-offset: 1px; }
  .dict-sheet .dict-form-jump .dict-arrow { width: .9em; height: .9em; vertical-align: -.1em; color: var(--muted); }
  .dict-sheet .gt-container:has(> .dict-form-back) { position: relative; }
  .dict-sheet .dict-form-back { all: unset; position: absolute; top: 8px; inset-inline-end: 8px; z-index: 1; width: 26px; height: 26px;
    border-radius: 50%; display: grid; place-items: center; cursor: pointer; font-size: 14px; line-height: 1; color: var(--muted);
    background: color-mix(in srgb, var(--text) 7%, transparent); }
  .dict-sheet .dict-form-back:hover { color: var(--text); background: color-mix(in srgb, var(--text) 13%, transparent); }
  .dict-sheet .dict-form-back:focus-visible { outline: 2px solid var(--accent, currentColor); }
  .dict-sheet .gt-container.dict-flash { animation: dict-flash 1.2s ease-out; }
  @keyframes dict-flash { from { box-shadow: 0 0 0 3px color-mix(in srgb, var(--accent, #888) 55%, transparent); } }
  img { max-width: 100%; height: auto; }
  .lexin-content { font-size: 15px; line-height: 1.55; }
  .lexin-content dt { color: var(--muted) !important; font-size: 12.5px !important; letter-spacing: .02em; }
  .lexin-content dt span + span { text-transform: uppercase; font-size: 12px; letter-spacing: .03em; }
  .lexin-content dd[lang]:not([lang="nb"]):not([lang="nn"]) { color: var(--muted); }
  .lexin-content dd[lang]:not([lang="nb"]):not([lang="nn"]) b { color: var(--text); font-size: 1.08em; }
  .lexin-content dd[lang="fa"] { font-family: "Vazirmatn", "Vazirmatn Fa", sans-serif; font-size: 1.05em; text-align: start; }
  .lexin-content .grunnform { font-size: 1.35em; font-weight: 750; color: var(--accent); font-family: var(--font-word); }
  /* Paper theme: serif type in the cards too (Persian letters still Vazirmatn), rules, no rounded corners. */
  .dict-sheet.paper .gt-container, .dict-sheet.paper .gt-container :not(code, pre) { font-family: var(--font) !important; }
  .dict-sheet.paper .gt-container { border-radius: 2px !important; border-top: 3px solid var(--accent) !important; }
  .dict-sheet.paper .lexin-content table { border-radius: 2px; }
  /* Forest theme: round cards with a soft green edge. */
  .dict-sheet.forest .gt-container { border-radius: 24px !important; border-color: color-mix(in srgb, var(--accent) 22%, var(--line)) !important; }
  /* Bold: black frame and hard shadow. */
  /* Retro: dashed frame, monospaced. */
  .dict-sheet.retro .gt-container { border: 1px dashed var(--line) !important; border-radius: 0 !important; box-shadow: none !important; }
  .dict-sheet.retro .gt-container, .dict-sheet.retro .gt-container :not(code, pre) { font-family: var(--font) !important; }
  /* Old Newspaper: each dictionary an article set in ink on the paper: no colours, no rounded corners, no
     tinted boxes. Parts of speech in italic small capitals between rules, sense numbers as printed numerals,
     definitions in bold roman, examples in italic hung from a thin rule, labels as small boxed capitals,
     idioms and phrasal verbs as notices in two columns with a column rule, tables ruled like a ledger. */
  .dict-sheet.gazette .gt-container { border-radius: 0 !important; border: 3px double var(--line) !important; box-shadow: none !important;
    background: var(--panel) !important; }
  .dict-sheet.gazette .gt-container, .dict-sheet.gazette .gt-container :not(code, pre) { font-family: var(--font) !important; text-shadow: var(--bleed); }
  .dict-sheet.gazette .gt-container * { color: var(--ink) !important; border-radius: 0 !important; box-shadow: none !important; }
  .dict-sheet.gazette .gt-title { letter-spacing: .3em; border-bottom: 3px double var(--line); padding-bottom: 6px; }
  .dict-sheet.gazette .gt-separator, .dict-sheet.gazette hr { height: 0 !important; background: none !important; border: 0 !important;
    border-top: 1px solid var(--line) !important; opacity: 1 !important; }
  .dict-sheet.gazette .gt-title + .gt-separator { display: none; }
  .dict-sheet.gazette .gt-container :is(.dict-hw, .grunnform) { font-family: var(--font-word) !important; font-weight: 400 !important; font-size: 2em !important; }
  .dict-sheet.gazette .dict-head { border-bottom: 1px solid var(--line); padding-bottom: 8px; margin-bottom: 4px; }
  .dict-sheet.gazette :is(.dict-group, .dict-v2, .dict-oxford) { background: transparent !important; border: 0 !important; padding-inline: 0 !important; }
  .dict-sheet.gazette .dict-group { border-top: 3px double var(--line) !important; margin-top: 18px !important; padding-top: 12px !important; }
  .dict-sheet.gazette .dict-group:first-of-type { border-top: 0 !important; margin-top: 4px !important; }
  .dict-sheet.gazette .dict-pos { text-align: center; }
  .dict-sheet.gazette .dict-pos-pill { background: none !important; border: 0 !important; padding: 0 !important; font-style: italic; font-variant: small-caps;
    font-size: 1.2em !important; font-weight: 700 !important; letter-spacing: .08em; }
  .dict-sheet.gazette .dict-pos-pill::before, .dict-sheet.gazette .dict-pos-pill::after { content: "❧"; font-style: normal; color: var(--accent) !important;
    font-size: .8em; margin: 0 .6em; }
  .dict-sheet.gazette .dict-pos-pill::after { display: inline-block; transform: scaleX(-1); }
  .dict-sheet.gazette .dict-shcut { font-variant: small-caps; letter-spacing: .16em; font-weight: 700; border-bottom: 1px solid var(--rule); padding-bottom: 2px;
    margin-top: 12px; }
  .dict-sheet.gazette .dict-num { background: none !important; color: var(--accent) !important; width: auto !important; min-width: 0 !important; height: auto !important;
    padding: 0 !important; font-size: 1.15em !important; font-weight: 700; font-family: var(--font) !important; }
  .dict-sheet.gazette .dict-num::after { content: "."; }
  .dict-sheet.gazette :is(.dict-tag, .dict-cefr, .dict-sub, .dict-label, .dict-form) { background: none !important; border: 1px solid var(--rule) !important;
    font-variant: small-caps; font-weight: 600; letter-spacing: .04em; color: var(--muted) !important; }
  .dict-sheet.gazette .dict-def { font-weight: 700 !important; font-size: 1.05em; line-height: 1.45; }
  .dict-sheet.gazette :is(.dict-def, .dict-sense p) { text-align: justify; hyphens: auto; }
  .dict-sheet.gazette .dict-ex { border: 0 !important; border-inline-start: 1px solid var(--line) !important; font-style: italic; padding-inline-start: 12px !important;
    background: none !important; }
  .dict-sheet.gazette :is(.dict-ex-cf, .dict-cam-phrase) { font-style: normal; font-weight: 700; background: none !important; border: 0 !important; padding: 0 !important; }
  .dict-sheet.gazette :is(.dict-ex-en, .dict-ex-fa) { color: var(--ink) !important; }
  .dict-sheet.gazette .dict-ex-fa { font-style: normal; color: var(--muted) !important; }
  .dict-sheet.gazette .dict-extra { background: none !important; border: 1px solid var(--line) !important; outline: 1px solid var(--line); outline-offset: 3px;
    margin: 22px 4px !important; }
  .dict-sheet.gazette .dict-extra-title { background: none !important; text-align: center; font-variant: small-caps; letter-spacing: .2em; font-weight: 700;
    border-bottom: 3px double var(--line) !important; }
  .dict-sheet.gazette .dict-extra-body { column-width: 260px; column-gap: 30px; column-rule: 1px solid var(--rule); }
  .dict-sheet.gazette .dict-extra-body > * { break-inside: avoid; }
  .dict-sheet.gazette :is(.dict-chip, .dict-syn) { background: none !important; border: 0 !important; border-bottom: 1px dotted var(--line) !important;
    padding: 0 2px !important; font-style: italic; }
  .dict-sheet.gazette .lexin-form-note { background: none !important; border: 0 !important; border-block: 1px solid var(--line) !important; font-variant: small-caps;
    letter-spacing: .06em; }
  .dict-sheet.gazette .lexin-form-note, .dict-sheet.gazette .lexin-form-note b { color: var(--ink) !important; border-radius: 0 !important; }
  .dict-sheet.gazette .lexin-form-note::before { background: none !important; color: var(--accent) !important; border-radius: 0 !important;
    font-style: italic; letter-spacing: .1em; }
  .dict-sheet.gazette .lexin-content dt { font-variant: small-caps; color: var(--muted) !important; }
  .dict-sheet.gazette .lexin-content table { border: 1px solid var(--line) !important; outline: 1px solid var(--line); outline-offset: 2px; margin: 4px; }
  .dict-sheet.gazette .lexin-content :is(th, td) { background: transparent !important; border-color: var(--rule) !important; }
  .dict-sheet.gazette .lexin-content th { font-variant: small-caps; letter-spacing: .08em; border-bottom: 3px double var(--line) !important; }
  .dict-sheet.gazette .lexin-content td.dict-current { background: var(--accent-soft) !important; text-decoration: underline 1.5px var(--accent); }
  .dict-sheet.gazette .lexin-form-play, .dict-sheet.gazette .lexin-form-play * { background: transparent !important; border-color: var(--line) !important;
    border-radius: 50% !important; }
  .dict-sheet.gazette .lexin-form-play:hover, .dict-sheet.gazette .lexin-form-play.playing { background: var(--ink) !important; color: var(--panel) !important; }
  .dict-sheet.gazette .lexin-form-play:hover *, .dict-sheet.gazette .lexin-form-play.playing * { color: var(--panel) !important; }
  .dict-sheet.gazette mark.dict-hit { background: none !important; text-decoration: underline 1px var(--rule); }
  .dict-sheet.gazette mark.dict-hit.self { font-weight: 700; text-decoration: underline 1.5px var(--accent); }
  .dict-sheet.gazette .dict-found { background: var(--accent-soft) !important; outline: 1px solid var(--line); }
  /* Monsters: a rounded white box with a thick bottom edge, blue headings, words in the monster letters. */
  .dict-sheet.monsters .gt-container { border-radius: 22px !important; border: 3px solid var(--line) !important; box-shadow: 0 6px 0 var(--line) !important;
    background: var(--panel) !important; }
  .dict-sheet.monsters .gt-title { color: var(--accent) !important; font-weight: 800; }
  .dict-sheet.monsters :is(.dict-hw, .grunnform) { font-family: var(--font-word) !important; font-weight: 400 !important; letter-spacing: .02em; }
  .dict-sheet.monsters mark.dict-hit.self { background: rgba(143, 209, 79, .45); color: inherit; border-radius: 5px; }
  /* iOS: a grouped inset cell, no border or shadow; grey upper-case section titles. */
  .dict-sheet.ios .gt-container { border-radius: 12px !important; border: 0 !important; box-shadow: none !important; background: var(--panel) !important; }
  .dict-sheet.ios .gt-title { text-transform: uppercase; letter-spacing: 0; font-weight: 400; color: var(--muted) !important; }
  .dict-sheet.ios .lexin-form-play { border: 0 !important; background: var(--fill) !important; color: var(--accent) !important; }
  /* Notebook: written on the page in blue pen; each dictionary in a red box drawn by hand, the word classes
     circled in red, sense numbers in red circles, labels highlighted, phrases underlined in red, tables in pen. */
  .dict-sheet.notebook .gt-container { background: transparent !important; border: 2px solid var(--red) !important; box-shadow: none !important;
    border-radius: var(--hand) !important; }
  .dict-sheet.notebook .gt-container, .dict-sheet.notebook .gt-container :not(code, pre) { font-family: var(--font) !important; }
  .dict-sheet.notebook .gt-container * { color: var(--ink) !important; box-shadow: none !important; }
  .dict-sheet.notebook .gt-container .gt-title { font-family: var(--font-word) !important; color: var(--red) !important; letter-spacing: 0; text-transform: none; font-size: 1.15em;
    text-decoration: underline wavy 1.5px var(--red); text-underline-offset: 6px; }
  .dict-sheet.notebook .gt-title + .gt-separator { display: none; }
  .dict-sheet.notebook :is(.gt-separator, hr) { height: 0 !important; background: none !important; border: 0 !important; border-top: 1.5px dashed var(--line) !important; opacity: .7 !important; }
  .dict-sheet.notebook .gt-container :is(.dict-hw, .grunnform) { font-family: var(--font-word) !important; font-weight: 700 !important; font-size: 1.9em !important;
    text-decoration: underline 2.5px var(--ink); text-underline-offset: 8px; }
  .dict-sheet.notebook :is(.dict-group, .dict-v2, .dict-oxford) { background: transparent !important; border: 0 !important; border-radius: 0 !important; }
  .dict-sheet.notebook .dict-group { border-top: 1.5px dashed var(--line) !important; margin-top: 16px !important; padding-top: 12px !important; }
  .dict-sheet.notebook .dict-group:first-of-type { border-top: 0 !important; }
  /* Each word class in its own pen: noun green, verb orange, adjective purple, adverb teal, others pencil grey. */
  .dict-sheet.notebook { --pos: var(--pos-other); }
  .dict-sheet.notebook .pos-noun { --pos: var(--pos-noun); }
  .dict-sheet.notebook .pos-verb { --pos: var(--pos-verb); }
  .dict-sheet.notebook .pos-adjective { --pos: var(--pos-adjective); }
  .dict-sheet.notebook .pos-adverb { --pos: var(--pos-adverb); }
  .dict-sheet.notebook .pos-other { --pos: var(--pos-other); }
  .dict-sheet.notebook .gt-container .dict-pos-pill { background: none !important; border: 2px solid var(--pos) !important; color: var(--pos) !important;
    border-radius: 50% 45% 55% 48% / 60% 50% 50% 40% !important; padding: 2px 12px !important; font-family: var(--font-word) !important; }
  .dict-sheet.notebook .gt-container .dict-pos-pill * { color: var(--pos) !important; }
  .dict-sheet.notebook .gt-container .dict-shcut { color: var(--red) !important; font-weight: 700; text-decoration: underline 1.5px var(--red); }
  .dict-sheet.notebook .gt-container .dict-num { background: none !important; border: 2px solid var(--red) !important; color: var(--red) !important;
    border-radius: 50% 45% 55% 48% / 55% 50% 50% 45% !important; font-family: var(--font-word) !important; }
  .dict-sheet.notebook :is(.dict-tag, .dict-cefr, .dict-sub, .dict-label, .dict-form) { background: var(--hl) !important; border: 0 !important; border-radius: 2px !important; }
  .dict-sheet.notebook .gt-container .dict-def { font-family: var(--font-word) !important; font-weight: 700 !important; font-size: 1.04em; }
  .dict-sheet.notebook .dict-ex { background: none !important; border: 0 !important; border-inline-start: 2px solid var(--line) !important; padding-inline-start: 12px !important; }
  .dict-sheet.notebook :is(.dict-ex-cf, .dict-cam-phrase) { background: none !important; border: 0 !important; padding: 0 !important;
    text-decoration: underline 2px var(--red); text-underline-offset: 3px; }
  .dict-sheet.notebook .gt-container .dict-ex-fa { color: var(--pencil) !important; }
  .dict-sheet.notebook .dict-extra { background: transparent !important; border: 1.5px dashed var(--line) !important; border-radius: var(--hand-2) !important; }
  .dict-sheet.notebook .gt-container .dict-extra-title { background: none !important; font-family: var(--font-word) !important; color: var(--red) !important; }
  .dict-sheet.notebook .gt-container .dict-extra-title * { color: var(--red) !important; }
  .dict-sheet.notebook :is(.dict-chip, .dict-syn) { background: none !important; border: 1.5px solid var(--line) !important; border-radius: var(--hand) !important; }
  .dict-sheet.notebook .lexin-form-note { background: var(--hl) !important; border: 0 !important; border-radius: 2px !important; color: var(--ink) !important; }
  .dict-sheet.notebook .lexin-form-note::before { background: none !important; color: var(--red) !important; border: 1.5px solid var(--red); border-radius: var(--hand) !important; }
  .dict-sheet.notebook .lexin-form-note b { color: var(--ink) !important; }
  .dict-sheet.notebook .gt-container .lexin-content dt { color: var(--pencil) !important; }
  .dict-sheet.notebook .lexin-content table { background: transparent !important; border: 2px solid var(--ink) !important; border-radius: var(--hand-2) !important; }
  .dict-sheet.notebook .lexin-content :is(th, td) { background: transparent !important; border-color: var(--line) !important; }
  .dict-sheet.notebook .gt-container .lexin-content th { color: var(--red) !important; }
  .dict-sheet.notebook .lexin-content td.dict-current { background: var(--hl) !important; }
  .dict-sheet.notebook .lexin-form-play { background: transparent !important; border: 1.8px solid var(--ink) !important; border-radius: var(--hand) !important; color: var(--ink) !important; }
  .dict-sheet.notebook .lexin-form-play:hover, .dict-sheet.notebook .lexin-form-play.playing { background: var(--hl) !important; }
  .dict-sheet.notebook mark.dict-hit { background: none !important; text-decoration: underline 1.5px var(--line); }
  .dict-sheet.notebook mark.dict-hit.self { text-decoration: underline 2.5px var(--red); text-underline-offset: 3px; }
  /* Lord of the Rings: dark glass in a fine gold edge, gold headings. */
  .dict-sheet.middleearth .gt-container { border-radius: 6px !important; border: 1px solid rgba(217, 168, 74, .24) !important;
    background: linear-gradient(180deg, rgba(30, 24, 15, .94), rgba(16, 13, 8, .95)) !important; box-shadow: 0 18px 48px rgba(0, 0, 0, .5) !important; }
  .dict-sheet.middleearth .gt-title { letter-spacing: .2em; color: #e0b25a !important; }
  .dict-sheet.middleearth mark.dict-hit.self { background: rgba(217, 168, 74, .3); color: #fff; }
  /* Ubuntu: round white window with an orange edge; Windows XP: beige body in a blue frame; macOS: round white window. */
  .dict-sheet.ubuntu .gt-container { border-radius: 12px !important; border: 0 !important; border-top: 3px solid #e95420 !important; box-shadow: 0 0 0 1px rgba(0, 0, 0, .06), 0 8px 24px rgba(0, 0, 0, .12) !important; }
  .dict-sheet.ubuntu.nightMode .gt-container { box-shadow: 0 0 0 1px rgba(255, 255, 255, .06), 0 10px 28px rgba(0, 0, 0, .45) !important; }
  .dict-sheet.xp .gt-container { border-radius: 3px !important; border: 3px solid #0831d9 !important; background: #ece9d8 !important; box-shadow: 2px 2px 6px rgba(0, 0, 0, .35) !important; }
  .dict-sheet.mac .gt-container { border-radius: 12px !important; border: 0 !important; box-shadow: 0 0 0 .5px rgba(0, 0, 0, .12), 0 10px 30px rgba(0, 0, 0, .12) !important; }
  .dict-sheet.mac.nightMode .gt-container { box-shadow: 0 0 0 .5px rgba(255, 255, 255, .12), 0 12px 32px rgba(0, 0, 0, .5) !important; }
  .dict-sheet.bold .gt-container { border: 3px solid #000 !important; border-radius: 0 !important; box-shadow: 5px 5px 0 #000 !important; }
  .dict-sheet.bold .lexin-content table { border: 2px solid #000; border-radius: 0; }
  .dict-sheet.bold mark.dict-hit.self, .dict-sheet.bold .dict-found { background: #ffe14d; color: #000; box-shadow: none; }
  .lexin-content .pronunciation { color: var(--muted); margin-inline-start: 6px; }
  .lexin-content hr { border-top-color: var(--line) !important; opacity: .8; }
  /* Inflection tables: rounded, quiet headers, each form a chip with its own play button. */
  .lexin-content .dictionary-ordbank { margin: 14px 0 !important; }
  .lexin-content table { border-collapse: separate !important; border-spacing: 0; min-width: 420px; font-size: 14px !important;
    border: 1px solid var(--line); border-radius: 14px; overflow: hidden; background: var(--panel-2); margin-bottom: 10px; }
  .lexin-content th, .lexin-content td { border: 0 !important; border-inline-end: 1px solid var(--line) !important;
    border-bottom: 1px solid var(--line) !important; padding: 8px 12px !important; }
  .lexin-content tr > :last-child { border-inline-end: 0 !important; }
  .lexin-content tbody tr:last-child > *, .lexin-content table > tr:last-child > * { border-bottom: 0 !important; }
  .lexin-content th { background: color-mix(in srgb, var(--accent) 7%, var(--panel)) !important; color: var(--muted);
    font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: .03em; }
  .lexin-content td { background: var(--panel); font-weight: 600; color: var(--text); }
  .lexin-content td > div { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
  .lexin-content td em { font-weight: 400; color: var(--muted); }
  .lexin-content td.dict-current { background: var(--accent-soft); color: var(--accent); }
  .lexin-content td.dict-current em { color: inherit; }
  /* The smallest labels of the cards were 9.8-11px. */
  .dict-phon b, .dict-num, .dict-tag { font-size: max(12px, .75em); }
  .dict-form-label, .dict-chips-label { font-size: max(12px, .72em); }
  .dict-pos-en, .dict-extra-title span { font-size: max(12px, .82em); }
  .lexin-form-play { width: 28px !important; min-height: 28px !important; height: 28px; margin: 0 !important; font-size: 11px !important;
    border-color: var(--line) !important; color: var(--muted) !important; background: var(--panel) !important; flex: none; }
  .lexin-form-play:hover { border-color: var(--accent) !important; color: var(--accent) !important; background: var(--accent-soft) !important; }
  .lexin-form-play.playing { background: var(--accent) !important; border-color: var(--accent) !important; color: var(--accent-text) !important; }
  /* A small speaker instead of the ▶ text, in every theme: the text is hidden and the speaker drawn in the
     button's own colour; it pulses while it plays. */
  .lexin-form-play { font-size: 0 !important; line-height: 0 !important; }
  .lexin-form-play::before { content: ""; width: 60%; height: 60%; max-width: 17px; max-height: 17px; background: currentColor;
    -webkit-mask: url("data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 24 24%22%3E%3Cpath d=%22M3.5 9.2h3.8l5-4.2v14l-5-4.2H3.5z%22 fill=%22black%22/%3E%3Cpath d=%22M15.6 8.6a5 5 0 0 1 0 6.8M18.4 6a8.6 8.6 0 0 1 0 12%22 fill=%22none%22 stroke=%22black%22 stroke-width=%222.1%22 stroke-linecap=%22round%22/%3E%3C/svg%3E") center / contain no-repeat; mask: url("data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 24 24%22%3E%3Cpath d=%22M3.5 9.2h3.8l5-4.2v14l-5-4.2H3.5z%22 fill=%22black%22/%3E%3Cpath d=%22M15.6 8.6a5 5 0 0 1 0 6.8M18.4 6a8.6 8.6 0 0 1 0 12%22 fill=%22none%22 stroke=%22black%22 stroke-width=%222.1%22 stroke-linecap=%22round%22/%3E%3C/svg%3E") center / contain no-repeat; }
  .lexin-form-play.playing::before { animation: dict-speak .6s ease-in-out infinite alternate; }
  @keyframes dict-speak { from { transform: scale(.88); } to { transform: scale(1.14); } }
  /* Next to a UK / US pronunciation (Oxford, Cambridge, Fastdic): smaller. */
  .dict-phon .lexin-form-play { width: 24px !important; min-height: 24px !important; height: 24px; margin: 0 0 0 6px !important; font-size: 0 !important;
    display: inline-flex !important; vertical-align: middle; padding: 0 !important; }
  /* The word and its forms in examples. */
  mark.dict-hit { background: none; color: var(--accent); font-weight: 650; }
  mark.dict-hit.self { background: var(--accent-soft); border-radius: 5px; padding: 0 3px; font-weight: 750; }
  .dict-found { background: var(--accent-soft); border-radius: 8px; box-shadow: 0 0 0 4px var(--accent-soft); }
  /* Labels at their full strength: at 80-85% they were too faint in several themes. */
  .dict-sheet :is(.dict-pos-en, .dict-shcut) { opacity: 1; }
  /* Calm: no boxes or outlines; a muted colour for each word class, green for the form looked up and what is playing. */
  .dict-sheet.calm .gt-container { border: 0 !important; border-radius: 0 !important; background: none !important; padding: 0 0 16px !important; }
  .dict-sheet.calm .gt-container + .gt-container { border-top: 1px solid var(--line) !important; padding-top: 16px !important; }
  .dict-sheet.calm .gt-title { color: var(--muted) !important; font-weight: 500 !important; font-size: 12.5px !important; letter-spacing: 0 !important; text-transform: none !important; text-align: start !important; }
  .dict-sheet.calm :is(.gt-separator, hr) { background: var(--line) !important; border-color: var(--line) !important; opacity: 1 !important; }
  .dict-sheet.calm .gt-container, .dict-sheet.calm .lexin-content { font-size: 16px; color: var(--text); }
  .dict-sheet.calm .dict-v2.dict-v2, .dict-sheet.calm .dict-v2 .pos-other { --c: var(--ink); --b: var(--fill); --l: var(--line); }
  .dict-sheet.calm .dict-v2 .pos-noun, .dict-sheet.calm .dict-v2.dict-v2.pos-noun { --c: var(--noun); --b: var(--noun-soft); --l: var(--line); }
  .dict-sheet.calm .dict-v2 .pos-verb, .dict-sheet.calm .dict-v2.dict-v2.pos-verb { --c: var(--verb); --b: var(--verb-soft); --l: var(--line); }
  .dict-sheet.calm .dict-v2 .pos-adjective, .dict-sheet.calm .dict-v2.dict-v2.pos-adjective { --c: var(--adj); --b: var(--adj-soft); --l: var(--line); }
  .dict-sheet.calm .dict-v2 .pos-adverb, .dict-sheet.calm .dict-v2.dict-v2.pos-adverb { --c: var(--adv); --b: var(--adv-soft); --l: var(--line); }
  .dict-sheet.calm .dict-head { border-bottom-color: var(--line); text-align: start; }
  .dict-sheet.calm :is(.dict-hw-line, .dict-phons, .dict-forms) { justify-content: flex-start; }
  .dict-sheet.calm .dict-hw { font-weight: 600; letter-spacing: 0; }
  .dict-sheet.calm .dict-group { border-top: 1px solid var(--line); border-radius: 0; background: none; padding: 12px 0 2px; }
  .dict-sheet.calm .dict-head + .dict-group { border-top: 0; margin-top: 0; }
  .dict-sheet.calm :is(.dict-pos-pill, .dict-tag, .dict-cam-phrase) { border-radius: 6px; }
  .dict-sheet.calm .dict-pos-pill { border-color: transparent; }
  .dict-sheet.calm .dict-num { background: var(--b); color: var(--c); border-radius: 6px; font-weight: 600; }
  .dict-sheet.calm .dict-def, .dict-sheet.calm :is(.dict-ex-cf, .dict-phrase-en) { color: var(--text); font-weight: 600; }
  .dict-sheet.calm .dict-shcut { text-transform: none; letter-spacing: 0; color: var(--muted); font-weight: 600; }
  .dict-sheet.calm .dict-ex { border: 0; padding-inline: 2px; }
  .dict-sheet.calm :is(.dict-ex-en, .dict-syn-def) { color: var(--text); }
  .dict-sheet.calm :is(.dict-ex-fa, .dict-phrase-fa, .dict-note, .dict-chips-label, .dict-form-label, .dict-phon b) { color: var(--muted); }
  .dict-sheet.calm .dict-form { background: var(--fill); border-color: transparent; border-radius: 8px; }
  .dict-sheet.calm .dict-form b { color: var(--text); font-weight: 600; }
  .dict-sheet.calm :is(.dict-label, .dict-cefr, .dict-sub) { background: var(--fill); color: var(--muted); font-weight: 500; }
  .dict-sheet.calm .dict-extra { border: 0; border-top: 1px solid var(--line); border-radius: 0; background: none; }
  .dict-sheet.calm .dict-extra .dict-extra-title { background: none; border: 0; padding: 10px 0 2px; }
  .dict-sheet.calm .dict-extra .dict-extra-title span { color: var(--muted); text-transform: none; letter-spacing: 0; font-weight: 600; font-size: 13px; }
  .dict-sheet.calm .dict-extra-body { padding-inline: 0; }
  .dict-sheet.calm .dict-chip.dict-chip { background: var(--fill); color: var(--text); border-color: transparent; border-radius: 8px; }
  .dict-sheet.calm .dict-chip.dict-fam-self { background: var(--accent-soft); color: var(--accent); }
  .dict-sheet.calm .dict-en-only .dict-phrase { background: var(--fill); border-color: transparent; border-radius: 8px; }
  .dict-sheet.calm .lexin-content .grunnform { color: var(--text); font-weight: 600; }
  .dict-sheet.calm .lexin-content th { background: var(--panel-2) !important; text-transform: none; letter-spacing: 0; font-size: 12px; font-weight: 500; }
  .dict-sheet.calm .lexin-content dt span + span { text-transform: none; letter-spacing: 0; font-size: 12px; opacity: 1; }
  .dict-sheet.calm mark.dict-hit { color: var(--text); font-weight: 600; }
  .dict-sheet.calm mark.dict-hit.self { background: var(--fill); font-weight: 600; }
  .dict-sheet.calm .dict-found { background: var(--fill); box-shadow: 0 0 0 4px var(--fill); }
  .dict-sheet.calm .lexin-form-play { border-color: transparent !important; background: transparent !important; border-radius: 8px !important; }
  .dict-sheet.calm .lexin-form-play:hover { background: var(--fill) !important; color: var(--text) !important; }
  .dict-sheet.calm .lexin-form-play.playing { background: var(--accent-soft) !important; color: var(--accent) !important; }
  .dict-sheet.calm .lexin-form-note { background: var(--fill) !important; border-color: transparent !important; color: var(--muted) !important; border-radius: 8px !important; }
  .dict-sheet.calm .lexin-form-note { margin-inline: 0 !important; }
  .dict-sheet.calm .lexin-form-note::before { background: none; color: var(--muted); text-transform: none; letter-spacing: 0; font-size: 12px; font-weight: 500; }
  .dict-sheet.calm .lexin-form-note b { color: var(--text); font-weight: 600; }
  /* Inflection tables: a button to see them on the whole screen (turned sideways on a phone). */
  .dict-table-bar { display: flex; justify-content: flex-end; margin: 10px 0 -6px; }
  .dict-table-full { display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border-radius: 8px; cursor: pointer;
    border: 1px solid var(--line); background: var(--panel); color: var(--muted); font: inherit; font-size: 12px; font-weight: 600; }
  .dict-table-full:hover { color: var(--accent); border-color: var(--accent); }
  .dict-table-full svg { width: 15px; height: 15px; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
  .dictionary-ordbank:fullscreen { background: var(--panel, #fff); padding: 18px; overflow: auto; margin: 0 !important;
    display: flex; flex-direction: column; justify-content: center; gap: 10px; }
  .dictionary-ordbank:fullscreen table { min-width: 0 !important; width: 100%; font-size: 16px !important; }
  .dictionary-ordbank:fullscreen::backdrop { background: rgba(0, 0, 0, .85); }
  .dictionary-ordbank.dict-expanded { position: fixed; inset: 0; z-index: 100; background: var(--panel, #fff); padding: 56px 14px 14px;
    overflow: auto; margin: 0 !important; }
  .dict-table-close { position: absolute; top: 10px; inset-inline-end: 10px; }
  .dictionary-ordbank.dict-expanded table { min-width: 0 !important; width: 100%; font-size: 15px !important; }
  /* Upright phone without full screen: the view itself is turned sideways, so the whole table fits. */
  @media (orientation: portrait) {
    .dictionary-ordbank.dict-expanded { inset: auto; top: 0; left: 100vw; width: 100vh; height: 100vw; transform-origin: top left;
      transform: rotate(90deg); padding: 50px 16px 12px; }
  }
  .dictionary-ordbank:not(:fullscreen):not(.dict-expanded) .dict-table-close { display: none; }
  @media (max-width: 600px) {
    .gt-container { padding: 14px 12px !important; }
    .lexin-content dt span + span { text-transform: none; letter-spacing: 0; font-size: 12px; }
    .lexin-content table { min-width: 340px; font-size: 13px !important; }
    .lexin-content th, .lexin-content td { padding: 6px 8px !important; }
  }`;
let dictPlayer = null;
const DARK = matchMedia('(prefers-color-scheme: dark)');
// The card style's own night mode (as in AnkiDroid) follows the page: Modern in dark mode, and Forest.
const sheetClass = () => 'dict-sheet' + ({ calm: DARK.matches ? ' nightMode calm' : ' calm', paper: ' paper', forest: ' nightMode forest', bold: ' bold', retro: ' nightMode retro', middleearth: ' nightMode middleearth', gazette: DARK.matches ? ' nightMode gazette' : ' gazette', monsters: DARK.matches ? ' nightMode monsters' : ' monsters', ubuntu: DARK.matches ? ' nightMode ubuntu' : ' ubuntu', xp: ' xp', mac: DARK.matches ? ' nightMode mac' : ' mac', ios: DARK.matches ? ' nightMode ios' : ' ios', notebook: DARK.matches ? ' nightMode notebook' : ' notebook' }[currentTheme()] ?? (DARK.matches ? ' nightMode' : ''));
function updateSheets() {
  document.querySelectorAll('.dict-paper').forEach((paper) => {
    const sheet = paper.shadowRoot?.querySelector('.dict-sheet');
    if (sheet) sheet.className = sheetClass();
  });
}
DARK.addEventListener('change', updateSheets);

// db: a database's name, for a card from another database (full-text search); the open one otherwise.
const mediaUrl = (name, db) => '/media/' + encodeURIComponent(name) + (db ? '?db=' + encodeURIComponent(db) : '');

function playSound(src, button) {
  if (dictPlayer) { dictPlayer.audio.pause(); dictPlayer.button?.classList.remove('playing'); }
  const audio = new Audio(src);
  dictPlayer = { audio, button };
  button?.classList.add('playing');
  const done = () => { button?.classList.remove('playing'); if (dictPlayer?.audio === audio) dictPlayer = null; };
  audio.addEventListener('ended', done);
  audio.addEventListener('error', done);
  audio.play().catch(done);
}

// Dictionary HTML on its own sheet: shadow DOM keeps the card style apart from the page. Scripts and
// event attributes are removed (the page's security policy would block them anyway); sounds and
// images point to /media/.
// Forms in an entry's inflection tables, without the "å", "har" and "!" around them.
function tableForms(entry) {
  const forms = new Set();
  entry.querySelectorAll('td span').forEach((span) => {
    if (span.closest('button')) return;
    const copy = span.cloneNode(true);
    copy.querySelectorAll('em').forEach((em) => em.remove());
    copy.textContent.split(/[\s,/;()]+/).forEach((form) => { if (form.length > 1) forms.add(form.toLowerCase()); });
  });
  return forms;
}

// Marks the looked-up word (and the other forms of each entry's word) in the Norwegian examples, and its
// cell in the inflection table.
function markWord(content, word) {
  const self = (word || '').toLowerCase().trim();
  if (!self) return;
  const escape = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const entries = content.querySelectorAll('.gt-container');
  (entries.length ? [...entries] : [content]).forEach((entry) => {
    entry.querySelectorAll('td').forEach((td) => {
      const span = td.querySelector('span');
      if (!span) return;
      const copy = span.cloneNode(true);
      copy.querySelectorAll('em').forEach((em) => em.remove());
      if (copy.textContent.trim().toLowerCase() === self) td.classList.add('dict-current');
    });
    const forms = [...new Set([self, ...tableForms(entry)])].sort((a, b) => b.length - a.length);
    const pattern = new RegExp('(?<![\\p{L}\\p{N}])(' + forms.map(escape).join('|') + ')(?![\\p{L}\\p{N}])', 'giu');
    entry.querySelectorAll('dd[lang="nb"], dd[lang="nn"]').forEach((dd) => {
      if (dd.querySelector('.grunnform, table')) return;
      const walker = document.createTreeWalker(dd, NodeFilter.SHOW_TEXT);
      const nodes = [];
      while (walker.nextNode()) nodes.push(walker.currentNode);
      nodes.forEach((node) => {
        const text = node.nodeValue;
        pattern.lastIndex = 0;
        if (!pattern.test(text)) return;
        pattern.lastIndex = 0;
        const frag = document.createDocumentFragment();
        let last = 0;
        for (const match of text.matchAll(pattern)) {
          frag.append(text.slice(last, match.index));
          const mark = document.createElement('mark');
          mark.className = 'dict-hit' + (match[0].toLowerCase() === self ? ' self' : '');
          mark.textContent = match[0];
          frag.append(mark);
          last = match.index + match[0].length;
        }
        frag.append(text.slice(last));
        node.replaceWith(frag);
      });
    });
  });
}

// Which form the word is: "gleder is the plural indefinite form of glede (flertall ubestemt form)", read from
// the headers over its cell in the entry's inflection tables (the cells markWord has marked).
// Header words -> [the form's name in the interface's language, whether it is the word itself (its first form)].
function formName(headers) {
  const has = (text) => headers.some((h) => h.includes(text));
  const number = has('flertall') ? 'plural' : has('entall') ? 'singular' : '';
  if (has('ubestemt form')) return { name: number + '_indefinite', base: number === 'singular' };
  if (has('perfektum')) return { name: 'past_participle', terms: ['perfektum partisipp'], verb: true };  // "har gledet" too.
  if (has('presens partisipp')) return { name: 'present_participle', verb: true };
  if (has('infinitiv')) return { name: 'infinitive', base: true, verb: true };
  if (has('presens')) return { name: 'present', verb: true };
  if (has('preteritum')) return { name: 'past', verb: true };
  if (has('imperativ')) return { name: 'imperative', verb: true };
  if (has('positiv')) return { name: 'positive', base: true };
  if (has('komparativ')) return { name: 'comparative' };
  if (has('superlativ')) return { name: 'superlative' };
  if (has('objektsform')) return { name: 'object' };
  if (has('subjektsform')) return { name: 'subject', base: true };
  if (has('bestemt form')) return has('gendered') ? { name: 'definite' } : { name: number + '_definite' };
  if (has('hankjønn')) return { name: 'masculine', base: true };  // Also "hankjønn/hunkjønn".
  if (has('hunkjønn')) return { name: 'feminine' };
  if (has('intetkjønn')) return { name: 'neuter' };
  return number === 'plural' ? { name: 'plural' } : null;
}

// [{td, headers}] for each marked cell of a table: the header cells above it, wide and tall ones counted.
function markedCells(table) {
  const rows = [...table.rows];
  const grid = rows.map(() => []);
  const found = [];
  rows.forEach((row, y) => {
    let x = 0;
    for (const cell of row.cells) {
      while (grid[y][x]) x += 1;
      for (let dy = 0; dy < cell.rowSpan && y + dy < rows.length; dy += 1)
        for (let dx = 0; dx < cell.colSpan; dx += 1) grid[y + dy][x + dx] = cell;
      if (cell.classList.contains('dict-current')) found.push({ x, y });
      x += cell.colSpan;
    }
  });
  const text = (cell) => cell.textContent.replace(/\s+/g, ' ').trim().toLowerCase();
  // An adjective's (and a pronoun's) table has the genders side by side under "entall".
  const gendered = [...table.querySelectorAll('th')].some((th) => text(th).includes('intetkjønn') && th.cellIndex > 0);
  return found.map(({ x, y }) => {
    const above = new Set();
    for (let row = 0; row < y; row += 1) if (grid[row][x]?.tagName === 'TH') above.add(grid[row][x]);
    return { headers: [...above].map(text), gendered };
  });
}

// A line of text with its {words} in bold; Norwegian words keep their own direction.
function formLine(key, values, terms) {
  const line = document.createElement('div');
  t(key).split(/(\{\w+\})/).forEach((part) => {
    const name = part.match(/^\{(\w+)\}$/)?.[1];
    if (!name) return line.append(part);
    const bold = document.createElement('b');
    bold.textContent = values[name];
    if (name === 'word' || name === 'base') bold.dir = 'ltr';
    return line.append(bold);
  });
  if (terms) {
    const term = document.createElement('span');
    term.dir = 'ltr';
    term.textContent = '(' + terms + ')';
    line.append(' ', term);
  }
  return line;
}

// The word classes of the entries before the first note: the word's own, "lyst" the noun.
function ownClasses(note) {
  const classes = new Set();
  for (let entry = note.previousElementSibling; entry; entry = entry.previousElementSibling) {
    const label = [...entry.querySelectorAll('dt span')].find((span) => span.textContent.trim() === 'ordklasse');
    const text = label?.closest('dt').nextElementSibling?.textContent.trim().toLowerCase() || '';
    const name = text.includes('pronomen') ? 'pronomen' : (text.match(/^(substantiv|verb|determinativ)/)?.[0] || text.split(/[\s,]+/)[0]);  // What follows (a gender, "kvantor") has no space before it.
    if (name.length > 1) classes.add(name);
  }
  return [...classes].reverse();
}

// On top, everything the word can be: "lyst" is a noun, the neuter of "lys" and the past participle of "å lyse".
function sumUpForms(content, self) {
  const notes = [...content.querySelectorAll('.lexin-form-note')];
  if (!notes.length || !self) return;
  const own = Boolean(notes[0].previousElementSibling);
  const summary = document.createElement('div');
  summary.className = 'lexin-form-note told dict-forms';
  summary.dir = document.documentElement.dir;
  const lines = [];  // [line, the entry it is about]
  if (own) {
    const classes = ownClasses(notes[0]);
    const names = classes.map((name) => t('pos.' + name, {}, name)).join(t('form.and'));
    lines.push([classes.length ? formLine('form.own_class', { word: self, form: names }, classes.join(', ')) : formLine('form.own', { word: self }),
      notes[0].parentNode.firstElementChild]);
  }
  for (const note of notes) {
    if (note.classList.contains('told')) lines.push(...[...note.children].map((line) => [line.cloneNode(true), line.target]));
    else {
      const line = document.createElement('div');
      line.dir = 'ltr';
      line.append(...[...note.childNodes].map((node) => node.cloneNode(true)));
      lines.push([line, note.nextElementSibling]);
    }
  }
  // Each line leads to its entry (gleder: the verb and the noun each to their own); a ↑ there leads back.
  const back = new Set();
  lines.forEach(([line, target]) => {
    if (!target?.classList.contains('gt-container')) return summary.append(line);
    const jump = document.createElement('button');
    jump.type = 'button';
    jump.className = 'dict-form-jump';
    jump.dir = line.dir || summary.dir;
    jump.append(...line.childNodes);
    jump.insertAdjacentHTML('beforeend', ' ' + DOWN_ICON);
    jump.addEventListener('click', () => {
      target.scrollIntoView({ block: 'start' });  // At once, like the list "On this page".
      target.classList.remove('dict-flash');
      void target.offsetWidth;
      target.classList.add('dict-flash');
    });
    summary.append(jump);
    back.add(target);
  });
  back.forEach((target) => {
    const up = document.createElement('button');
    up.type = 'button';
    up.className = 'dict-form-back';
    up.innerHTML = UP_ICON;
    up.title = t('form.back');
    up.setAttribute('aria-label', t('form.back'));
    up.addEventListener('click', () => summary.scrollIntoView({ block: 'center' }));
    target.prepend(up);
  });
  notes[0].parentNode.insertBefore(summary, notes[0].parentNode.firstChild);
  if (!own) notes[0].remove();  // It would say the summary's first line again right under it.
}

function explainForms(content, word) {
  const self = (word || '').trim();
  content.querySelectorAll('.lexin-form-note').forEach((note) => {
    const base = note.querySelector('b')?.textContent.trim();
    if (!base || !self) return;
    const groups = new Map();  // "glede" the noun and "å glede" the verb: a line each.
    for (let entry = note.nextElementSibling; entry && !entry.classList.contains('lexin-form-note'); entry = entry.nextElementSibling) {
      const forms = new Map();
      entry.querySelectorAll('table').forEach((table) => markedCells(table).forEach(({ headers, gendered }) => {
        const form = formName(gendered ? [...headers, 'gendered'] : headers);
        if (form && !forms.has(form.name)) forms.set(form.name, { ...form, terms: form.terms || headers.filter((h) => h !== 'gradbøyning') });
      }));
      const all = [...forms.values()];
      if (!all.length) continue;
      const verb = all.some((form) => form.verb);
      // Its first form as well: another spelling of the word (hjem: heim).
      const told = all.some((form) => form.base) ? [] : all;
      const lemma = (verb ? 'å ' : '') + base;
      const key = lemma + '|' + told.map((form) => form.name).join();
      if (!groups.has(key)) groups.set(key, { lemma, told, entry });  // Its first entry, where the list on top leads.
    }
    if (!groups.size) return;  // No table says which: the line stays "gleder → glede".
    note.classList.add('told');
    note.dir = document.documentElement.dir;
    note.replaceChildren(...[...groups.values()].map(({ lemma, told, entry }) => {
      const names = told.map((form) => t('form.' + form.name)).join(t('form.and'));
      const line = formLine(told.length ? 'form.is' : 'form.spelling', { word: self, base: lemma, form: names },
        told.map((form) => form.terms.join(' ')).join(', '));
      line.target = entry;
      return line;
    }));
  });
  sumUpForms(content, self);
}

// Lexin's inflection tables: a "Full screen" button above each, which shows the tables on the whole screen
// and, on a phone, turns it sideways (where the browser allows); Back or the × closes it. A browser
// without full screen gets the tables over the page instead.
// Drawn, not the characters ↑ and ↓: on some phones those are only an empty box.
const arrowIcon = (path) => '<svg class="dict-arrow" viewBox="0 0 24 24" width="1.1em" height="1.1em" fill="none" stroke="currentColor" stroke-width="2.4" '
  + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="' + path + '"/></svg>';
const UP_ICON = arrowIcon('M12 20V4M5 11l7-7 7 7');
const DOWN_ICON = arrowIcon('M12 4v16M5 13l7 7 7-7');
const EXPAND_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/></svg>';
function addTableButtons(sheet) {
  sheet.querySelectorAll('.lexin-content .dictionary-ordbank').forEach((box) => {
    if (!box.querySelector('table')) return;
    const close = el('button', { class: 'dict-table-full dict-table-close', type: 'button', text: '×', 'aria-label': t('table.close'),
      onclick: () => (document.fullscreenElement ? document.exitFullscreen() : box.classList.remove('dict-expanded')) });
    box.prepend(close);
    const open = el('button', { class: 'dict-table-full', type: 'button', title: t('table.full'),
      html: EXPAND_ICON + '<span></span>', onclick: async () => {
        if (box.requestFullscreen) {
          try {
            await box.requestFullscreen({ navigationUI: 'hide' });
            if (innerHeight > innerWidth) screen.orientation?.lock?.('landscape').catch(() => {});
            return;
          } catch { /* Not allowed here: shown over the page instead. */ }
        }
        box.classList.add('dict-expanded');
      } });
    open.querySelector('span').textContent = t('table.full');
    box.before(el('div', { class: 'dict-table-bar' }, open));
  });
}
document.addEventListener('fullscreenchange', () => { if (!document.fullscreenElement) screen.orientation?.unlock?.(); });

// An inert document of dictionary HTML. Event attributes are dropped from the text first: the page's
// security policy would block them anyway, but parsing them still logs a warning for each one.
function parseInert(html) {
  const text = String(html || '').replace(/<[a-z][^>]*>/gi, (tag) =>
    tag.replace(/\s+on[a-z]+\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)/gi, ''));
  return new DOMParser().parseFromString(text, 'text/html');
}

function resultSheet(html, css, rtl, word, db, terms) {
  const host = el('div', { class: 'dict-paper', dir: rtl ? 'rtl' : 'ltr' });
  const root = host.attachShadow({ mode: 'open' });
  const parsed = parseInert(html).body;
  parsed.querySelectorAll('script, iframe, object, embed, link, meta, style, form, base').forEach((node) => node.remove());
  parsed.querySelectorAll('*').forEach((node) => {
    for (const attr of [...node.attributes]) {
      if (/^on/i.test(attr.name) || (/^(href|src|xlink:href)$/i.test(attr.name) && /^\s*javascript:/i.test(attr.value))) node.removeAttribute(attr.name);
    }
  });
  parsed.querySelectorAll('audio[src], img[src], source[src]').forEach((node) => {
    const src = node.getAttribute('src');
    if (src && !/[/\\:]/.test(src)) node.setAttribute('src', mediaUrl(src, db));
  });
  parsed.querySelectorAll('a[href]').forEach((a) => { a.setAttribute('target', '_blank'); a.setAttribute('rel', 'noopener noreferrer'); });
  const content = document.createDocumentFragment();
  content.append(...[...parsed.childNodes].map((node) => document.adoptNode(node)));
  markWord(content, word);
  explainForms(content, word);
  if (terms && terms.length) markTerms(content, terms);
  const style = document.createElement('style');
  style.textContent = (css || '') + PAPER_CSS;
  const sheet = el('div', { class: sheetClass() });
  sheet.append(content);
  addTableButtons(sheet);
  root.append(style, sheet);
  root.addEventListener('click', (e) => {
    const button = e.target.closest('.lexin-form-play');
    if (!button) return;
    const audio = button.nextElementSibling;
    if (audio && audio.tagName === 'AUDIO' && audio.src) playSound(audio.src, button);
  });
  return host;
}

// The Dictionary page's contents on the left (wide windows): the word, the "also appears" strip, each
// dictionary and, under it, the parts of its card (parts of speech, word family, idioms ... or Lexin's
// entries). A link scrolls to its part; the part in view is marked.
function withToc(top, sections, { word, strip = null, names = [] }) {
  const main = el('div', { class: 'dict-main' }, ...top, ...sections);
  if (sections.length < 2 && !sections.some((s) => cardParts(s).length > 2)) return main;  // Short: no list.
  const links = [];
  const link = (text, target, cls, pos = '') => {
    const tag = posTag(pos);
    const a = el('button', { class: 'dict-toc-link ' + cls, type: 'button', title: pos ? `${text} (${pos})` : text },
      el('span', { class: 'dict-toc-text', text }), tag ? el('span', { class: 'dict-toc-pos ' + tag.cls, text: tag.short }) : null);
    Object.assign(a, {
      onclick: () => {
        document.body.classList.remove('toc-open');  // The sheet on a narrow window closes.
        if (target.tagName === 'DETAILS') target.open = true;
        target.scrollIntoView({ block: 'start' });
      } });
    links.push([a, target]);
    return a;
  };
  const items = [link(word, top[top.length - 1], 'word')];
  if (strip) { items.push(link(t('dict.toc_elsewhere'), strip, 'aside')); strip.link = items[1]; strip.link.hidden = strip.hidden; }
  sections.forEach((section, i) => {
    items.push(link(names[i] || '', section, 'source'));
    for (const [text, node, pos] of cardParts(section)) items.push(link(text, node, 'part', pos));
  });
  const nav = el('nav', { class: 'dict-toc', 'aria-label': t('dict.toc') }, el('div', { class: 'dict-toc-title', text: t('dict.toc') }), ...items,
    el('button', { class: 'dict-toc-top', type: 'button', html: UP_ICON + '<span></span>', onclick: () => window.scrollTo(0, 0) }));
  nav.querySelector('.dict-toc-top span').textContent = t('dict.toc_top');
  const watch = new IntersectionObserver(() => {  // The last part whose top has passed the upper third.
    let current = links[0];
    for (const pair of links) if (!pair[1].hidden && pair[1].getBoundingClientRect().top < window.innerHeight / 3) current = pair;
    links.forEach(([a]) => a.classList.toggle('on', a === current[0]));
  }, { threshold: [0, 1], rootMargin: '0px 0px -60% 0px' });
  setTimeout(() => links.forEach(([, target]) => watch.observe(target)), 0);
  return el('div', { class: 'dict-with-toc' }, nav, main);
}

// [label, element] for the parts of the card in a section: dictionary groups by part of speech and the parts
// after the meanings (dict-v2 cards), or Lexin's entries (headword and word class).
function cardParts(section) {
  const root = section.querySelector('.dict-paper')?.shadowRoot;
  if (!root) return [];
  const found = [];
  // A part of speech: the headword with its tag (book n., book v.); a part after the meanings: its title.
  const word = (root.querySelector('.dict-hw')?.textContent || '').trim();
  root.querySelectorAll('.dict-group > .dict-pos, .dict-oxford > .dict-head, .dict-extra > .dict-extra-title').forEach((node) => {
    const pos = node.querySelector('.dict-pos-en')?.textContent.trim() || '';
    const own = node.closest('.dict-oxford')?.querySelector('.dict-hw')?.textContent.trim();
    if (pos) found.push([own || word || pos, node.parentElement, pos]);
    else if (node.textContent.trim()) found.push([node.textContent.trim(), node.parentElement, '']);
  });
  if (!found.length) {
    const entries = root.querySelectorAll('.lexin-container');
    if (entries.length) entries.forEach((entry) => {
      const head = entry.querySelector('.grunnform')?.textContent.trim() || '';
      // The headword and its first translation (two entries of one word differ there), with its word class.
      const meaning = entry.querySelector('dd[lang]:not([lang="nb"]):not([lang="nn"]) b')?.textContent.trim() || '';
      const kind = entry.querySelector('.ordbank-boyning dd span span span')?.textContent.trim() || '';
      if (head) found.push([meaning ? `${head} · ${meaning}` : head, entry, kind]);
    });
  }
  return found;
}

// A part of speech (English or Lexin's Norwegian word class) as a short coloured tag: noun -> n.
const POS_TAGS = [
  [/phrasal verb/, 'phr. v.', 'pos-verb'], [/modal|auxiliary/, 'aux.', 'pos-verb'],
  [/^(noun|substantiv)/, 'n.', 'pos-noun'], [/^(verb)/, 'v.', 'pos-verb'], [/^(adjective|adjektiv)/, 'adj.', 'pos-adjective'],
  [/^(adverb)/, 'adv.', 'pos-adverb'], [/^(preposition|preposisjon)/, 'prep.', 'pos-other'],
  [/^(pronoun|pronomen)/, 'pron.', 'pos-other'], [/^(conjunction|konjunksjon|subjunksjon)/, 'conj.', 'pos-other'],
  [/^(determiner|determinativ|article)/, 'det.', 'pos-other'], [/^(exclamation|interjection|interjeksjon)/, 'interj.', 'pos-other'],
  [/^(number|tallord)/, 'num.', 'pos-other'], [/^(abbreviation|forkortelse)/, 'abbr.', 'pos-other'],
  [/^(prefix|prefiks)/, 'pref.', 'pos-other'], [/^(suffix|suffiks)/, 'suff.', 'pos-other'],
  [/^(idiom|uttrykk|phrase)/, 'phr.', 'pos-other'], [/^(infinitive marker|infinitivsmerke)/, 'inf.', 'pos-other'],
];
function posTag(text) {
  const name = String(text || '').trim().toLowerCase();
  if (!name) return null;
  for (const [pattern, short, cls] of POS_TAGS) if (pattern.test(name)) return { short, cls };
  return { short: name.split(/[\s-]/)[0].slice(0, 5) + '.', cls: 'pos-other' };
}

function baseWords(result) {
  const bases = new Set();
  for (const source of result.sources) {
    if (source.status !== 'ok' || !source.html.includes('lexin-form-note')) continue;
    parseInert(source.html).querySelectorAll('.lexin-form-note b').forEach((b) => bases.add(b.textContent.trim()));
  }
  const looked = (result.lookup || result.word).toLowerCase();
  return [...bases].filter((b) => b && b.toLowerCase() !== looked);
}


function rememberSearch(word) {
  dict.recent = [word, ...dict.recent.filter((w) => w.toLowerCase() !== word.toLowerCase())].slice(0, 10);
  try { localStorage.setItem('dict.recent', JSON.stringify(dict.recent)); } catch { /* Not kept. */ }
}

function renderDictionary() {
  const input = el('input', { type: 'search', value: dict.q, placeholder: t('dict.placeholder'), 'aria-label': t('dict.title'),
    autocomplete: 'off', spellcheck: 'false', dir: 'auto' });
  const button = el('button', { class: 'btn primary dict-go', text: t('dict.search') });
  const recent = el('div', { class: 'dict-recent' });
  const out = el('div', { class: 'dict-results', 'aria-live': 'polite' });
  // Which dictionary to show: all of them, or one of the English dictionaries saved in the chosen databases.
  const picker = el('select', { class: 'dict-picker', 'aria-label': t('dict.search_in'), title: t('dict.search_in'),
    onchange: () => {
      dict.source = picker.value;
      localStorage.setItem('dict.source', dict.source);
      if (dict.q) search(dict.q);
    } });
  const fillPicker = (choices) => {
    const option = (c) => el('option', { value: c.id, selected: c.id === dict.source, text: dictSourceName(c.source, c.translation) });
    picker.replaceChildren(...[el('option', { value: 'all', text: t('dict.all_dictionaries'), selected: dict.source === 'all' }),
      choices.filter((c) => c.source === 'lexin').length > 1
        ? el('option', { value: 'lexin:all', text: t('dict.all_lexin'), selected: dict.source === 'lexin:all' }) : null,
      choices.length ? el('optgroup', { label: t('dict.saved_dictionaries') }, choices.map(option)) : null,
      // Before the list loads, the dictionary chosen last time is still shown (and used).
      !choices.length && dict.source !== 'all' && dict.source !== 'lexin:all'
        ? option({ id: dict.source, source: dict.source.split(':')[0], translation: dict.source.split(':')[1] || '' }) : null].filter(Boolean));
    if (choices.length && picker.value !== dict.source) { dict.source = 'all'; picker.value = 'all'; }  // Not before they load.
  };
  const loadChoices = () => {
    const asked = dict.choicesRequest = (dict.choicesRequest || 0) + 1;  // Only the newest answer is used.
    return api('POST', '/api/dictionary/choices', { databases: chosenDatabases() })
      .then((r) => { if (asked === dict.choicesRequest) { dict.choices = r.choices; fillPicker(r.choices); } }).catch(() => {});
  };
  if (dict.choices) fillPicker(dict.choices);
  else fillPicker([]);

  // from: looked up from the page (right-click): a Back button returns to the word on show, where it was
  // scrolled to. back: that Back button itself.
  const search = async (word, keepCompound = false, { from = false, back = null } = {}) => {
    const q = (word ?? input.value).trim();
    if (!q) return;
    const same = q === dict.q;  // Again, e.g. in another dictionary: the way back stays, and it is not counted twice.
    if (!keepCompound && !same) dict.compound = null;
    if (from && dict.q && dict.q.toLowerCase() !== q.toLowerCase()) dict.trail.push({ word: dict.q, scroll: window.scrollY, compound: dict.compound });
    else if (!from && !back && !keepCompound && !same) dict.trail = [];
    const request = dict.request = (dict.request || 0) + 1;
    input.value = q;
    clear.hidden = false;
    dict.q = q;
    dict.loading = true;
    rememberSearch(q);
    if (!same && !back) api('POST', '/api/history/add', { word: q }).catch(() => {});  // Kept by the server (history.json).
    drawRecent();
    dict.card = null;
    dict.hits = null;
    const meaningsOnly = INDEX_ONLY.test(q);  // Persian, Cyrillic ...: no dictionary has it as a headword.
    out.replaceChildren(el('div', { class: 'dict-skeleton' }, el('div', { class: 'sk sk-title' }), el('div', { class: 'sk sk-line' }),
      el('div', { class: 'sk sk-block' }), el('div', { class: 'hint', text: t(meaningsOnly ? 'dict.searching_meanings' : 'dict.searching', { word: q }) })));
    dict.saved = null;
    dict.result = null;
    dict.fillHits = null;
    // The words inside the entries take longer than the cards: the cards are shown first, and these added.
    let failed = null;
    const hits = api('GET', '/api/search?q=' + encodeURIComponent(q) + hitFilter()).catch((e) => { failed = e; return null; }).then((found) => {
      if (request !== dict.request) return;
      dict.hits = found;
      dict.loading = false;
      if (dict.fillHits) dict.fillHits();
    });
    try {
      if (meaningsOnly) {
        await hits;
        if (request !== dict.request) return;
        if (failed) throw failed;  // Not "nothing found": it was not searched.
        show(null);
        return;
      }
      const result = await api('POST', '/api/dictionary', { word: q, dictionary: dict.source, databases: chosenDatabases() });
      if (!result.sources.some((s) => s.status === 'ok')) await hits;  // No card: the hits are the answer.
      if (request !== dict.request) return;  // Another search began.
      dict.result = result;
      show(dict.result);
      if (back) setTimeout(() => window.scrollTo(0, back.scroll), 0);
    } catch (e) {
      if (request !== dict.request) return;
      out.replaceChildren(el('div', { class: 'dict-empty' }, el('div', { class: 'dict-empty-icon', html: SEARCH_ICON }),
        el('p', { text: e.error })));
    }
  };

  dict.searchWord = (word, options) => search(word, false, options);
  // Back to the word a right-click lookup came from.
  const backTrail = () => {
    const last = dict.trail[dict.trail.length - 1];
    if (!last) return null;
    return el('div', { class: 'dict-trail' }, el('button', { class: 'btn dict-back', text: t('dict.back_to_word', { word: last.word }), onclick: () => {
      dict.trail.pop();
      dict.compound = last.compound || null;
      search(last.word, Boolean(last.compound), { back: last });
    } }));
  };
  const drawRecent = () => {
    recent.replaceChildren(...(dict.recent.length ? [
      el('span', { class: 'dict-recent-label', text: t('dict.recent') }),
      ...dict.recent.map((w) => el('button', { class: 'dict-chip', text: w, dir: 'auto', onclick: () => search(w) })),
      el('button', { class: 'dict-chip ghost', text: t('dict.clear_recent'), onclick: () => {
        dict.recent = []; localStorage.removeItem('dict.recent'); drawRecent();
      } })] : []));
  };

  // A Norwegian compound no dictionary has, shown as the words it is made of (sykkel + vei) with their meaning
  // and word class; each looks itself up, with a way back here. A part no dictionary has (a name) is shown apart.
  const partMeaning = (part) => {
    const meanings = part.meanings || {};
    return meanings[state.lang === 'fa' ? 'fa' : 'en'] || meanings.en || Object.values(meanings)[0] || '';
  };
  const compoundBox = (result) => {
    if (!result.parts || result.parts.length < 2) return null;
    const row = el('div', { class: 'dict-compound-parts', dir: 'ltr' });
    result.parts.forEach((part, i) => {
      if (i) row.append(el('span', { class: 'dict-compound-join', text: part.link ? '+ ' + part.link + ' +' : '+' }));
      if (part.unknown) {
        row.append(el('div', { class: 'dict-compound-part unknown' }, el('b', { text: part.form }),
          el('span', { class: 'dict-compound-meaning', text: t('dict.compound_unknown') })));
        return;
      }
      const tag = posTag(part.pos);
      const meaning = partMeaning(part);
      row.append(el('button', { class: 'dict-compound-part', title: t('dict.look_up', { word: part.word }), onclick: () => {
        dict.compound = { word: result.word, parts: result.parts };
        search(part.word, true);
      } },
        el('span', { class: 'dict-compound-word' }, el('b', { text: part.word }),
          tag ? el('span', { class: 'dict-toc-pos ' + tag.cls, text: tag.short }) : null),
        part.form !== part.word ? el('small', { text: part.form }) : null,
        meaning ? el('span', { class: 'dict-compound-meaning', dir: 'auto', text: meaning }) : null));
    });
    return el('div', { class: 'dict-compound' },
      el('h3', { text: t('dict.compound', { word: result.word }) }), row, el('p', { class: 'hint', text: t('dict.compound_hint') }));
  };
  // On a part's page: back to the compound, and the other parts.
  const compoundTrail = (result) => {
    const from = dict.compound;
    if (!from) return null;
    return el('div', { class: 'dict-trail' },
      el('button', { class: 'btn dict-back', text: t('dict.back_to_compound', { word: from.word }), onclick: () => search(from.word) }),
      el('div', { class: 'dict-trail-parts', dir: 'ltr' }, ...from.parts.map((part, i) => [
        i ? el('span', { class: 'dict-compound-join', text: part.link ? '+ ' + part.link + ' +' : '+' }) : null,
        part.unknown ? el('span', { class: 'dict-chip ghost', text: part.form })
          : el('button', { class: 'dict-chip' + (part.word === result.word ? ' accent' : ''), text: part.word,
            onclick: () => { if (part.word !== result.word) search(part.word, true); } })]).flat().filter(Boolean)));
  };

  const show = (result) => {
    if (dict.card) { showCard(dict.card); return; }
    if (!result) {  // Meanings only (Persian ...).
      const list = hitList(dict.hits);
      out.replaceChildren(...[backTrail(), el('div', { class: 'dict-hits-title' }, el('h3', { text: t('dict.meanings_title', { word: dict.q }) }),
        el('span', { class: 'hint', text: t('dict.meanings_hint') })), indexState(dict.hits, dict.result),
        list || el('div', { class: 'dict-empty' }, el('div', { class: 'dict-empty-icon', html: SEARCH_ICON }),
          el('h3', { text: t('dict.no_hits', { word: dict.q }) }))].filter(Boolean));
      return;
    }
    const found = result.sources.filter((s) => s.status === 'ok');
    if (!found.length) {
      const list = hitList(dict.hits);
      const compound = compoundBox(result);
      out.replaceChildren(...[backTrail(), compoundTrail(result), compound, list ? el('div', { class: 'dict-hits-title' }, el('h3', { text: t('dict.found_inside', { word: result.word }) }),
        el('span', { class: 'hint', text: t('dict.not_headword', { word: result.word }) })) : null, indexState(dict.hits, dict.result), list,
        el('div', { class: 'dict-empty' + (list || compound ? ' small' : '') },
        el('div', { class: 'dict-empty-icon', html: SEARCH_ICON }),
        el('h3', { text: t('dict.nothing', { word: result.word }) }))].filter(Boolean));
      return;
    }
    const looked = new Set([result.word, result.lookup].filter(Boolean).map((w) => w.toLowerCase()));
    const bases = baseWords(result);
    const play = result.audio ? el('button', { class: 'dict-play', title: t('dict.play'), 'aria-label': t('dict.play'), html: SPEAKER,
      onclick: (e) => playSound(mediaUrl(result.audio, result.audio_db), e.currentTarget) }) : null;
    const head = el('div', { class: 'dict-head' },
      el('div', { class: 'dict-word-row' }, el('h2', { class: 'dict-word', dir: 'auto', text: result.word }), play,
        el('button', { class: 'dict-copy', title: t('dict.copy'), 'aria-label': t('dict.copy'), html: COPY_ICON,
          onclick: (e) => copyText(result.word, e.currentTarget) }), addButton(result.word)),
      bases.length ? el('div', { class: 'dict-bases' }, el('span', { class: 'dict-bases-label', text: t('dict.also_form') }),
        bases.map((b) => el('button', { class: 'dict-chip accent', dir: 'auto', text: b, title: t('dict.look_up', { word: b }), onclick: () => search(b) }))) : null,
      el('div', { class: 'dict-pills' },
        found.map((s) => el('span', { class: 'dict-pill ok' }, el('b', { text: dictSourceName(s.name, s.translation) })))));
    const strip = el('details', { class: 'dict-also' });
    const indexNote = el('div', { hidden: true });
    dict.fillHits = () => {
      const elsewhere = hitList(dict.hits, { skipHead: looked });
      strip.classList.remove('wait');
      strip.hidden = !elsewhere;
      if (strip.link) strip.link.hidden = strip.hidden;
      if (elsewhere) strip.replaceChildren(el('summary', {}, el('span', { text: t('dict.also_in', { count: elsewhere.count }) })), elsewhere);
      const note = indexState(dict.hits, result);
      indexNote.hidden = !note;
      if (note) indexNote.replaceChildren(note);
    };
    if (dict.loading) {
      strip.classList.add('wait');
      strip.append(el('summary', {}, el('span', { text: t('dict.also_searching') })));
    } else dict.fillHits();
    const sections = found.map((s) => el('section', { class: 'dict-source' },
      el('div', { class: 'dict-source-head' }, el('span', { class: 'dict-dot' }), el('h3', { text: dictSourceName(s.name, s.translation) }),
        s.db.toLowerCase() === dictSourceName(s.name, '').toLowerCase() ? null : el('span', { class: 'badge', text: s.db })),
      resultSheet(s.html, result.css, s.rtl, result.lookup || result.word, s.db)));
    // The pills under the word jump to their dictionary.
    head.querySelectorAll('.dict-pill.ok').forEach((pill, i) => {
      pill.classList.add('jump');
      pill.addEventListener('click', () => sections[i].scrollIntoView({ block: 'start' }));
    });
    out.replaceChildren(withToc([backTrail(), compoundTrail(result), head, indexNote, strip].filter(Boolean), sections, {
      word: result.word, strip, names: found.map((s) => dictSourceName(s.name, s.translation)) }));
  };

  // A hit's saved card, with a way back to the list.
  const openHit = async (row) => {
    const request = dict.request;
    try {
      const card = await api('GET', `/api/search/card?db=${encodeURIComponent(row.db)}&ref=${encodeURIComponent(row.ref)}`);
      if (request !== dict.request || !out.isConnected) return;  // A new search began meanwhile.
      // The results stay as they are (folded or open, Show more, where the page was) for Back.
      dict.saved = { nodes: [...out.childNodes], scroll: window.scrollY, out };
      const matched = [...`${row.text}\n${row.meaning}`.matchAll(/\x02([^\x03]*)\x03/g)].map((m) => m[1]);
      dict.card = Object.assign(card, { row, terms: [...new Set([...matched, ...dict.q.split(/\s+/)])] });
      showCard(dict.card);
      window.scrollTo(0, 0);
    } catch (e) {
      banner('error', e.error);
    }
  };
  const showCard = (card) => {
    const sheet = resultSheet(card.html, card.css, false, '', card.db, card.terms);
    const back = el('button', { class: 'btn dict-back', text: t('dict.back_to_results'), onclick: () => {
      dict.card = null;
      if (dict.saved && dict.saved.out === out) {  // Not after the page was drawn again (language changed).
        out.replaceChildren(...dict.saved.nodes);
        const scroll = dict.saved.scroll;
        setTimeout(() => window.scrollTo(0, scroll), 0);
      } else show(dict.result);
    } });
    const play = card.audio ? el('button', { class: 'dict-play', title: t('dict.play'), 'aria-label': t('dict.play'), html: SPEAKER,
      onclick: (e) => playSound(mediaUrl(card.audio, card.db), e.currentTarget) }) : null;
    const cardHead = el('div', { class: 'dict-head' },
        el('div', { class: 'dict-word-row' }, el('h2', { class: 'dict-word', dir: 'auto', text: card.word }), play,
          addButton(card.word),
          el('button', { class: 'dict-chip accent', text: t('dict.look_up', { word: card.word }), dir: 'auto', onclick: () => search(card.word) })),
        el('div', { class: 'dict-pills' }, el('span', { class: 'dict-pill ok' }, el('b', { text: dictSourceName(card.source, card.translation) })), el('span', { class: 'dict-pill', text: t('dict.from_database', { name: card.db }) })));
    out.replaceChildren(withToc([back, cardHead], [el('section', { class: 'dict-source' }, sheet)],
      { word: card.word, names: [dictSourceName(card.source, card.translation)] }));
    const line = card.row ? findHitLine(sheet.shadowRoot, card.row) : null;
    if (line) line.classList.add('dict-found');
    const target = line || sheet.shadowRoot.querySelector('mark.dict-term');
    if (target) setTimeout(() => target.scrollIntoView({ block: 'center' }), 50);
  };

  // Where the search index finds the words: grouped by section, 3 rows each with "show more"; examples
  // folded. skipHead leaves out headword rows of the word on show. null when nothing is found.
  const hitList = (hits, { skipHead = null } = {}) => {
    if (!hits || !hits.sections) return null;
    let count = 0;
    const blocks = [];
    for (const section of hits.sections) {
      const rows = skipHead && section.id === 'head'
        ? section.rows.filter((r) => !skipHead.has(plainHit(r.head).toLowerCase())) : section.rows;
      if (!rows.length) continue;
      const total = Math.max(rows.length, section.total - (section.rows.length - rows.length));
      count += total;
      const list = el('div', { class: 'dict-hit-rows' });
      const draw = (n) => {
        list.replaceChildren(...rows.slice(0, n).map((row) => hitRow(row, section.id)));
        if (rows.length > n) list.append(el('button', { class: 'dict-more', text: t('dict.show_more', { count: rows.length - n }),
          onclick: () => draw(n + 20) }));
        else if (total > rows.length) list.append(el('div', { class: 'hint dict-more-note', text: t('dict.more_hits', { count: total - rows.length }) }));
      };
      draw(3);
      const title = el('span', { class: 'dict-hit-title' }, t('dict.section.' + section.id), el('span', { class: 'dict-hit-count', text: String(total) }));
      blocks.push(section.id === 'example'
        ? el('details', { class: 'dict-hit-section' }, el('summary', {}, title), list)
        : el('div', { class: 'dict-hit-section' }, el('div', { class: 'dict-hit-summary' }, title), list));
    }
    if (!blocks.length) return null;
    return Object.assign(el('div', { class: 'dict-hits' }, blocks), { count });
  };
  const hitRow = (row, section) => {
    const snippet = el('span', { class: 'dict-hit-snippet', dir: 'auto' });
    const text = section === 'head' || (section === 'main' && !/\x02/.test(row.text)) ? '' : row.text;
    if (text) snippet.append(marked(text));
    if (text && row.meaning) snippet.append(el('span', { class: 'dict-hit-sep', text: ' — ' }));
    if (row.meaning) snippet.append(el('span', { class: 'dict-hit-meaning', dir: 'auto' }, marked(row.meaning)));
    return el('button', { class: 'dict-hit-row', title: t('dict.open_card'), onclick: (e) => {
      out.querySelectorAll('.dict-hit-row.last').forEach((node) => node.classList.remove('last'));
      e.currentTarget.classList.add('last');  // Still marked after Back.
      openHit(row);
    } },
      el('b', { class: 'dict-hit-head', dir: 'auto' }, marked(row.head || plainHit(row.text))),
      el('span', { class: 'dict-hit-source', text: dictSourceName(row.source, row.source === 'lexin' ? LANGUAGE_NAMES[row.language] : '') }),
      snippet);
  };
  // Which databases are read (all but the ones turned off here), as chips.
  const databases = el('div', { class: 'dict-dbs' });
  const drawDatabases = () => {
    const names = dict.databases || [];
    databases.replaceChildren(...(names.length > 1 ? [
      el('span', { class: 'dict-recent-label', text: t('dict.search_databases') }),
      ...names.map((name) => el('button', { class: 'dict-chip toggle' + (dict.off.includes(name) ? '' : ' on'),
        'aria-pressed': String(!dict.off.includes(name)), text: name, title: t('dict.database_toggle'), onclick: () => {
          const off = dict.off.includes(name) ? dict.off.filter((n) => n !== name) : [...dict.off, name];
          if (names.every((n) => off.includes(n))) return;  // At least one database.
          dict.off = off;
          localStorage.setItem('dict.off_databases', JSON.stringify(off));
          drawDatabases();
          loadChoices();
          if (dict.q) search(dict.q);  // The cards and the hits both follow the databases.
        } }))] : []));
  };
  const welcome = () => {
    if (dict.databases && !dict.databases.length) {
      return el('div', { class: 'dict-welcome' }, el('div', { class: 'dict-empty-icon', html: SEARCH_ICON }),
        el('h3', { text: t('dict.no_databases', { folder: state.info.databases_folder }) }));
    }
    return el('div', { class: 'dict-welcome' }, el('div', { class: 'dict-empty-icon', html: SEARCH_ICON }),
      el('h3', { text: t('dict.welcome_title') }), el('p', { text: t('dict.help') }));
  };
  if (dict.databases) { drawDatabases(); if (!dict.choices) loadChoices(); }
  else api('GET', '/api/search/status').then((r) => {
    dict.databases = r.status.map((s) => s.db);
    dict.off = dict.off.filter((n) => dict.databases.includes(n));
    if (dict.off.length === dict.databases.length) dict.off = [];  // Another folder, with only turned-off names: at least one is on.
    drawDatabases();
    loadChoices();
    if (!dict.q && !dict.databases.length) out.replaceChildren(welcome());
    // The folders were changed in Settings: the word in the box is looked up again in the new ones.
    if (dict.q && !dict.loading && !dict.result && !dict.hits && !dict.card) search(dict.q, true);
  }).catch(() => loadChoices());

  // Databases without a search index (only their headwords are searched), and databases that could not be
  // read just now because Anki Card Generator was writing to them.
  const indexState = (hits, result) => {
    const names = (hits && hits.headword_only) || [];
    const busy = [...new Set([...((hits && hits.busy) || []), ...((result && result.busy) || [])])];
    const unreadable = [...new Set([...((hits && hits.unreadable) || []), ...((result && result.unreadable) || [])])];
    const lines = [names.length ? t('dict.no_index', { names: names.join(', ') }) : null,
      busy.length ? t('dict.busy', { names: busy.join(', ') }) : null,
      unreadable.length ? t('dict.unreadable', { names: unreadable.join(', ') }) : null].filter(Boolean);
    if (!lines.length) return null;
    return el('div', { class: 'hint dict-index-state' }, ...lines.map((line) => el('div', { text: line })));
  };

  // Clear: empties the box and the answer, and stops a search still running (its answer is dropped).
  const clear = el('button', { class: 'dict-clear', type: 'button', title: t('dict.clear'), 'aria-label': t('dict.clear'),
    html: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>', onclick: () => {
      dict.request = (dict.request || 0) + 1;
      Object.assign(dict, { q: '', result: null, hits: null, card: null, saved: null, loading: false, fillHits: null });
      input.value = '';
      clear.hidden = true;
      out.replaceChildren(welcome());
      input.focus();
    } });
  // Paste: what was copied goes in the box and is looked up at once. The program reads the clipboard itself, since
  // Firefox shows its own "Paste" button each time a page asks; the browser is asked only where the program cannot
  // (not Windows). Without any text the box gets the focus and the user presses Ctrl+V.
  const pasteButton = el('button', { class: 'dict-paste', type: 'button', title: t('dict.paste'), 'aria-label': t('dict.paste'),
    onclick: async () => {
      let text = null;
      try { text = (await api('POST', '/api/clipboard', {})).text; } catch { text = null; }
      if (text === null) { try { text = (await navigator.clipboard.readText()).trim(); } catch { text = ''; } }
      if (!text) { input.focus(); input.select(); flash('info', t('dict.paste_failed')); return; }
      input.value = text.split(/\r?\n/)[0].trim().slice(0, 200);
      clear.hidden = false;
      search();
    } });
  clear.hidden = !input.value;
  input.addEventListener('input', () => { clear.hidden = !input.value; });
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.isComposing) search();
    if (e.key === 'Escape') clear.click();
  });
  button.addEventListener('click', () => search());
  drawRecent();
  if (dict.loading && dict.q) search(dict.q, true);  // Drawn again (another language) while a search was running.
  else if (dict.result || dict.hits || dict.card) show(dict.result);
  else out.replaceChildren(welcome());
  setTimeout(() => input.focus({ preventScroll: true }), 0);  // Settings may be open above it.
  return el('div', { class: 'dict' },
    el('div', { class: 'dict-search' }, el('span', { class: 'dict-search-icon', html: SEARCH_ICON }), input, clear, pasteButton, picker, button),
    el('div', { class: 'dict-dbs-home' }, databases), recent, out);
}

// The words a search found, marked wherever the card has them as whole words (ی/ي, ک/ك and the half-space
// are the same, as in the search).
function markTerms(content, terms) {
  const escape = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const loose = (s) => escape(s.trim()).replace(/[یيى]/g, '[یيى]').replace(/[کك]/g, '[کك]').replace(/\s+/g, '[\\s\u200c]+');
  const list = [...new Set(terms.map((s) => String(s || '').trim()).filter((s) => s.length > 1))].sort((a, b) => b.length - a.length);
  if (!list.length) return;
  const pattern = new RegExp('(?<![\\p{L}\\p{N}])(' + list.map(loose).join('|') + ')(?![\\p{L}\\p{N}])', 'giu');
  const walker = document.createTreeWalker(content, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) {  // Not in labels and titles (Bokmål, oppslagsord, table heads).
    const node = walker.currentNode;
    if (!node.parentElement || !node.parentElement.closest('style, script, mark, dt, th, .gt-title, .part-of-speech')) nodes.push(node);
  }
  for (const node of nodes) {
    const text = node.nodeValue;
    pattern.lastIndex = 0;
    if (!pattern.test(text)) continue;
    pattern.lastIndex = 0;
    const frag = document.createDocumentFragment();
    let last = 0;
    for (const match of text.matchAll(pattern)) {
      frag.append(text.slice(last, match.index), el('mark', { class: 'dict-hit self dict-term', text: match[0] }));
      last = match.index + match[0].length;
    }
    frag.append(text.slice(last));
    node.replaceWith(frag);
  }
}

// The search inside entries follows the dictionary picker (all, or the chosen one) and the database chips.
// The line of the card a search hit came from (a compound, an example ...): the smallest part of the card
// whose text has the hit's text, compared without spaces, Lexin's | marks or Persian letter variants.
function findHitLine(content, row) {
  const squash = (s) => plainHit(s).toLowerCase().replace(/[يى]/g, 'ی').replace(/ك/g, 'ک').replace(/[\s‌|]+/g, '');
  const wanted = squash(row.text) || squash(row.meaning);
  if (!wanted) return null;
  const parts = [...content.querySelectorAll('dd, .dict-def, .dict-ex, .dict-phrase, .dict-syn-row, .dict-sense, .dict-chip, .example, p, li')]
    .filter((node) => !node.closest('dt, th') && squash(node.textContent).includes(wanted));
  parts.sort((a, b) => a.textContent.length - b.textContent.length);
  return parts[0] || null;
}

// The databases chosen with the chips (null: all of them, before the list is known).
function chosenDatabases() {
  return dict.databases ? dict.databases.filter((n) => !dict.off.includes(n)) : null;
}

function hitFilter() {
  let filter = '&dict=' + encodeURIComponent(dict.source || 'all');
  const names = dict.databases || [];
  if (names.length && dict.off.length) filter += '&dbs=' + encodeURIComponent(names.filter((n) => !dict.off.includes(n)).join('|'));
  return filter;
}

// Search-index text with \x02 ... \x03 around the matched words, as text nodes and <mark>s.
const INDEX_ONLY = /[\u0600-\u06FF\u0400-\u04FF]/;
const plainHit = (text) => String(text || '').replace(/[\x02\x03]/g, '');
function marked(text) {
  const frag = document.createDocumentFragment();
  String(text || '').split(/(\x02[^\x03]*\x03)/).forEach((part) => {
    if (part.startsWith('\x02')) frag.append(el('mark', { class: 'dict-hit-mark', text: part.slice(1, -1) }));
    else if (part) frag.append(part);
  });
  return frag;
}



// ---------------------------------------------------------------- start
function takeToken() {
  const match = location.hash.match(/token=([\w-]+)/);
  if (match) {
    sessionStorage.setItem('dict.token', match[1]);
    history.replaceState(null, '', location.pathname);
  }
  state.token = sessionStorage.getItem('dict.token') || '';
  return Boolean(match);
}

async function boot() {
  takeToken();
  // The theme chosen before the app kept it itself: handed over from this browser, once.
  if (!document.documentElement.dataset.keptTheme && localStorage.getItem('gui.theme')) keepPage();
  window.addEventListener('hashchange', () => { if (takeToken()) load().catch((e) => banner('error', e.error)); });
  $('#language-button').addEventListener('click', () => toggleLanguageMenu());
  $('#theme-button').addEventListener('click', () => { toggleLanguageMenu(false); toggleThemeMenu(); });
  $('#theme-menu').addEventListener('keydown', (e) => {
    const items = [...$('#theme-menu').children];
    const index = items.indexOf(document.activeElement);
    if (e.key === 'Escape') { toggleThemeMenu(false); $('#theme-button').focus(); }
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      items[(index + (e.key === 'ArrowDown' ? 1 : items.length - 1)) % items.length].focus();
    }
  });
  $('#settings-button').addEventListener('click', toggleSettings);
  $('#history-button').addEventListener('click', toggleHistory);
  $('#list-button').addEventListener('click', toggleWordList);
  $('#bar-list').addEventListener('click', () => { toggleWordList(); window.scrollTo({ top: 0, behavior: 'smooth' }); });
  // Narrow windows: the bar on top has search, history and settings; the menu button slides the menu in
  // (language, theme, folders). The backdrop, × and Escape close it.
  $('#bar-settings').addEventListener('click', () => { toggleSettings(); window.scrollTo({ top: 0, behavior: 'smooth' }); });
  $('#bar-history').addEventListener('click', () => { toggleHistory(); window.scrollTo({ top: 0, behavior: 'smooth' }); });
  $('#bar-search').addEventListener('click', () => {
    $('#settings').hidden = true;
    $('#history').hidden = true;
    $('#wordlist').hidden = true;
    window.scrollTo({ top: 0, behavior: 'smooth' });
    const input = document.querySelector('.dict-search input');
    if (input) { input.focus({ preventScroll: true }); input.select(); }
  });
  // Which of them is open, marked on the bar.
  const panels = { list: $('#wordlist'), history: $('#history'), settings: $('#settings') };
  const markBar = () => {
    const open = Object.keys(panels).find((name) => !panels[name].hidden) || 'search';
    for (const name of ['search', 'list', 'history', 'settings']) $('#bar-' + name).setAttribute('aria-current', String(name === open));
  };
  const watchPanels = new MutationObserver(markBar);
  for (const panel of Object.values(panels)) watchPanels.observe(panel, { attributeFilter: ['hidden'] });
  markBar();
  // The sections of the settings panel fold; kept in this browser.
  const folded = new Set(localStorage.getItem('gui.folded') === null ? ['folders'] : savedList('gui.folded'));
  const fold = () => document.querySelectorAll('.side-fold').forEach((button) => {
    const shut = folded.has(button.dataset.fold);
    button.setAttribute('aria-expanded', String(!shut));
    $('#sidebar-foot').classList.toggle('fold-' + button.dataset.fold, shut);
  });
  document.querySelectorAll('.side-fold').forEach((button) => button.addEventListener('click', () => {
    if (!folded.delete(button.dataset.fold)) folded.add(button.dataset.fold);
    localStorage.setItem('gui.folded', JSON.stringify([...folded]));
    fold();
  }));
  fold();
  const toggleDrawer = (open) => {
    open = $('.sidebar').classList.toggle('open', open);
    $('#menu-toggle').setAttribute('aria-expanded', String(open));
    if (!open) { toggleThemeMenu(false); toggleLanguageMenu(false); }
  };
  $('#menu-toggle').addEventListener('click', () => toggleDrawer());
  $('#drawer-close').addEventListener('click', () => toggleDrawer(false));
  $('#drawer-backdrop').addEventListener('click', () => toggleDrawer(false));
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && $('.sidebar').classList.contains('open')) toggleDrawer(false); });
  // The contents of a long answer: beside it on a wide window; on a narrower one, the round list button
  // opens it as a sheet from the bottom (a link, the backdrop or Escape closes it).
  $('#toc-button').addEventListener('click', () => document.body.classList.toggle('toc-open'));
  $('#toc-backdrop').addEventListener('click', () => document.body.classList.remove('toc-open'));
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') document.body.classList.remove('toc-open'); });
  // Back to the top of a long page.
  const toTop = $('#to-top');
  toTop.addEventListener('click', () => window.scrollTo({ top: 0, behavior: 'smooth' }));
  const showTop = () => { toTop.hidden = window.scrollY < 600; };
  window.addEventListener('scroll', showTop, { passive: true });
  showTop();
  document.addEventListener('click', (e) => {
    if (!e.target.closest('.language-picker .lang-select')) toggleLanguageMenu(false);
    if (!e.target.closest('.theme-select')) toggleThemeMenu(false);
  });
  $('#language-menu').addEventListener('keydown', (e) => {
    const items = [...$('#language-menu').children];
    const index = items.indexOf(document.activeElement);
    if (e.key === 'Escape') { toggleLanguageMenu(false); $('#language-button').focus(); }
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      items[(index + (e.key === 'ArrowDown' ? 1 : items.length - 1)) % items.length].focus();
    }
  });
  try {
    await load();
  } catch (error) {
    banner('error', error.status === 403 ? t('error.token', {}, 'Open the page with the link printed by: python main.py') : error.error);
  }
}

boot();

// ---------------------------------------------------------------- the word list page
// Every word of the list file, with what the app keeps about it (wordlist.json): when it was added, its
// source, whether it is in Anki, a note, whether it was deleted (taken out of the file, kept to be put
// back). Rows are picked with their boxes (Shift: a range); the bar above acts on the picked ones.
// Export: the picked rows, else the rows shown.
async function toggleWordList() {
  const box = $('#wordlist');
  if (!state.info) return;
  if (!box.hidden) { box.hidden = true; return; }
  if (!state.info?.settings?.word_list) {
    flash('error', t('list.none'));
    if ($('#settings').hidden) toggleSettings();
    return;
  }
  $('#settings').hidden = true;
  $('#history').hidden = true;
  box.hidden = false;
  box.replaceChildren(el('div', { class: 'settings-card history-card' }, el('div', { class: 'dict-skeleton' }, el('div', { class: 'sk sk-line' }))));
  try {
    box.replaceChildren(renderWordList(await api('GET', '/api/list')));
  } catch (e) { box.hidden = true; banner('error', e.error); }
}

function renderWordList(data) {
  let table = data;
  const picked = new Set();  // Lower-case words.
  let lastPicked = null;
  let sortBy = 'row';
  let sortUp = false;  // The newest word (the last line of the file) on top.
  const key = (w) => w.toLowerCase();
  const locale = state.lang === 'fa' ? 'fa-IR' : undefined;
  const when = (stamp) => stamp ? new Date(stamp).toLocaleString(locale, { year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }) : '';

  const filter = el('input', { type: 'search', placeholder: t('history.filter'), 'aria-label': t('history.filter'), dir: 'auto', autocomplete: 'off', spellcheck: 'false' });
  const show = el('select', { class: 'wl-show', 'aria-label': t('wl.show') },
    ...['all', 'list', 'deleted', 'anki', 'not_anki'].map((v) => el('option', { value: v, text: t('wl.show_' + v) })));
  const source = el('input', { type: 'text', class: 'wl-source', dir: 'auto', value: table.default_source || '', placeholder: t('wl.default_source_hint'),
    'aria-label': t('wl.default_source') });
  source.addEventListener('change', () => send([], { default_source: source.value.trim() }, true));
  const count = el('span', { class: 'badge' });
  const body = el('tbody');
  const all = el('input', { type: 'checkbox', 'aria-label': t('wl.pick_all') });
  const bulk = el('div', { class: 'wl-bulk', hidden: true });

  const shown = () => {
    const wanted = filter.value.trim().toLowerCase();
    const mode = show.value;
    let rows = table.rows.filter((r) => (!wanted || r.word.toLowerCase().includes(wanted) || (r.source || '').toLowerCase().includes(wanted)
      || (r.note || '').toLowerCase().includes(wanted))
      && (mode === 'all' || (mode === 'list' && !r.deleted) || (mode === 'deleted' && r.deleted)
        || (mode === 'anki' && r.anki) || (mode === 'not_anki' && !r.anki && !r.deleted)));
    const value = (r) => sortBy === 'row' ? (r.row ?? (sortUp ? 1e9 : -1)) : sortBy === 'anki' ? +r.anki : sortBy === 'looked' ? r.looked : String(r[sortBy] || '').toLowerCase();
    rows = [...rows].sort((a, b) => { const x = value(a); const y = value(b); return (x < y ? -1 : x > y ? 1 : 0) * (sortUp ? 1 : -1); });
    return rows;
  };

  async function send(words, values, quiet = false) {
    try {
      table = await api('POST', '/api/list/change', { words, values });
      if (!quiet) flash('ok', t('wl.saved', { count: words.length }));
      refreshList();
      // Not while the next box is being typed in: drawing the rows again would take it away.
      if (body.contains(document.activeElement) && document.activeElement.matches('.wl-edit')) drawCount(); else draw();
    } catch (e) { banner('error', e.error); }
  }
  async function download(format) {
    const words = picked.size ? table.rows.filter((r) => picked.has(key(r.word))).map((r) => r.word) : shown().map((r) => r.word);
    try {
      const response = await fetch('/api/list/export', { method: 'POST', headers: { 'X-Token': state.token, 'Content-Type': 'application/json' },
        body: JSON.stringify({ words, format }) });
      if (!response.ok) throw await response.json().catch(() => ({ error: response.statusText }));
      const name = decodeURIComponent((response.headers.get('Content-Disposition') || '').split("''")[1] || 'words.' + format);
      const link = el('a', { href: URL.createObjectURL(await response.blob()), download: name });
      document.body.append(link); link.click(); link.remove();
      setTimeout(() => URL.revokeObjectURL(link.href), 4000);
    } catch (e) { banner('error', e.error || t('error.network')); }
  }

  const pickedWords = () => table.rows.filter((r) => picked.has(key(r.word))).map((r) => r.word);
  function drawBulk() {
    bulk.hidden = !picked.size;
    if (!picked.size) return;
    const words = pickedWords();
    const rows = table.rows.filter((r) => picked.has(key(r.word)));
    const deleted = rows.filter((r) => r.deleted).length;
    const button = (text, onclick, cls = 'btn') => el('button', { class: cls, type: 'button', text, onclick });
    bulk.replaceChildren(...[
      el('span', { class: 'wl-picked', text: t('wl.picked', { count: picked.size }) }),
      button('✓ ' + t('wl.to_anki'), () => send(words, { anki: true })),
      button(t('wl.not_anki'), () => send(words, { anki: false })),
      button(t('wl.set_source'), () => {
        const value = prompt(t('wl.set_source_ask', { count: words.length }), rows[0]?.source || source.value);
        if (value !== null) send(words, { source: value.trim() });
      }),
      deleted < rows.length ? button(t('wl.delete'), () => {
        if (confirm(t('wl.delete_ask', { count: rows.length - deleted, file: table.file }))) { send(words, { deleted: true }); }
      }, 'btn danger') : null,
      deleted ? button(t('wl.restore'), () => send(words, { deleted: false })) : null,
      deleted ? button(t('wl.forget'), () => {
        if (confirm(t('wl.forget_ask', { count: deleted }))) { picked.clear(); send(words, { forget: true }); }
      }, 'btn danger') : null,
      button(t('wl.unpick'), () => { picked.clear(); draw(); }, 'btn ghost')].filter(Boolean));
  }

  const head = el('tr');
  const columns = [['row', '#'], ['word', t('wl.col_word')], ['added', t('wl.col_added')], ['source', t('wl.col_source')],
    ['anki', t('wl.col_anki')], ['looked', t('wl.col_looked')], ['note', t('wl.col_note')], ['deleted', t('wl.col_status')]];
  head.append(el('th', { class: 'wl-pick' }, all), ...columns.map(([name, label]) => el('th', { class: 'wl-' + name },
    el('button', { type: 'button', class: 'wl-sort', 'data-col': name, text: label, onclick: () => {
      sortUp = sortBy === name ? !sortUp : !['row', 'added'].includes(name); sortBy = name; lastPicked = null; draw();  // Newest first.
    } }))));
  all.addEventListener('change', () => {
    for (const r of shown()) { if (all.checked) picked.add(key(r.word)); else picked.delete(key(r.word)); }
    draw();
  });

  function pick(rows, index, on, range) {
    if (range && lastPicked !== null) {
      const from = Math.min(lastPicked, index);
      const to = Math.max(lastPicked, index);
      for (let i = from; i <= to; i++) { if (on) picked.add(key(rows[i].word)); else picked.delete(key(rows[i].word)); }
    } else if (on) picked.add(key(rows[index].word)); else picked.delete(key(rows[index].word));
    lastPicked = index;
    draw();
  }

  function drawCount() {
    count.textContent = t('wl.count', { count: table.rows.filter((r) => !r.deleted).length, anki: table.rows.filter((r) => r.anki && !r.deleted).length });
  }
  let most = 500;  // Rows drawn; the button under them shows more.
  function draw() {
    const rows = shown();
    drawCount();
    for (const b of head.querySelectorAll('.wl-sort')) b.dataset.sort = b.dataset.col === sortBy ? (sortUp ? 'up' : 'down') : '';
    all.checked = rows.length > 0 && rows.every((r) => picked.has(key(r.word)));
    all.indeterminate = !all.checked && rows.some((r) => picked.has(key(r.word)));
    if (!rows.length) {
      body.replaceChildren(el('tr', {}, el('td', { colspan: 9, class: 'hint wl-empty', text: t(table.rows.length ? 'history.none_match' : 'wl.empty') })));
      drawBulk();
      return;
    }
    body.replaceChildren(...rows.slice(0, most).map((r, i) => {
      const box = el('input', { type: 'checkbox', 'aria-label': r.word });
      box.checked = picked.has(key(r.word));
      box.addEventListener('click', (e) => pick(rows, i, box.checked, e.shiftKey));
      const edit = (field) => {
        const input = el('input', { type: 'text', class: 'wl-edit', dir: 'auto', value: r[field] || '', 'aria-label': t('wl.col_' + field) + ': ' + r.word });
        input.addEventListener('change', () => send([r.word], { [field]: input.value.trim() }, true));
        input.addEventListener('keydown', (e) => { if (e.key === 'Enter') input.blur(); });
        return input;
      };
      const anki = el('input', { type: 'checkbox', class: 'wl-anki', 'aria-label': t('wl.col_anki') + ': ' + r.word });
      anki.checked = r.anki;
      anki.addEventListener('change', () => send([r.word], { anki: anki.checked }, true));
      return el('tr', { class: (r.deleted ? 'deleted ' : '') + (box.checked ? 'picked' : '') },
        el('td', { class: 'wl-pick' }, box),
        el('td', { class: 'wl-row', text: r.row ?? '–' }),
        el('td', { class: 'wl-word' }, el('button', { class: 'history-word', dir: 'auto', text: r.word, title: t('dict.look_up', { word: r.word }),
          onclick: () => { $('#wordlist').hidden = true; lookUp(r.word); } })),
        el('td', { class: 'wl-added', text: when(r.added) || '–' }),
        el('td', { class: 'wl-source' }, edit('source')),
        el('td', { class: 'wl-anki' }, anki),
        el('td', { class: 'wl-looked', text: r.looked ? '×' + r.looked : '' }),
        el('td', { class: 'wl-note' }, edit('note')),
        el('td', { class: 'wl-deleted' }, r.deleted
          ? el('button', { class: 'wl-state gone', type: 'button', title: t('wl.restore'), text: t('wl.deleted_on', { date: when(r.deleted) }),
            onclick: () => send([r.word], { deleted: false }) })
          : el('span', { class: 'wl-state', text: t('wl.in_file') })));
    }));
    if (rows.length > most) body.append(el('tr', {}, el('td', { colspan: 9 }, el('button', { class: 'dict-more', type: 'button',
      text: t('dict.show_more', { count: rows.length - most }), onclick: () => { most += 1000; draw(); } }))));
    drawBulk();
  }
  filter.addEventListener('input', () => { lastPicked = null; draw(); });
  show.addEventListener('change', () => { lastPicked = null; draw(); });
  draw();
  const exportButton = (format, label) => el('button', { class: 'btn', type: 'button', text: label, title: t('wl.export_hint'), onclick: () => download(format) });
  return el('div', { class: 'settings-card history-card wl-card' },
    el('div', { class: 'history-top' }, el('h2', { text: t('wl.title') }), el('code', { class: 'wl-file', text: table.file }), count),
    el('p', { class: 'hint', text: table.kept ? t('wl.desc', { file: table.file }) : t('history.not_kept') }),
    el('div', { class: 'wl-tools' }, filter, show,
      el('label', { class: 'wl-source-label' }, el('span', { text: t('wl.default_source') }), source),
      el('div', { class: 'wl-export' }, el('span', { text: t('wl.export') }), exportButton('xlsx', 'Excel'), exportButton('csv', 'CSV'), exportButton('txt', 'TXT'))),
    bulk,
    el('div', { class: 'wl-scroll' }, el('table', { class: 'wl-table' }, el('thead', {}, head), body)),
    el('div', { class: 'settings-actions' },
      el('button', { class: 'btn', type: 'button', text: t('settings.cancel'), onclick: () => { $('#wordlist').hidden = true; } })));
}
