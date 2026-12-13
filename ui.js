// Page behaviour. Everything is delegated from document, so it also works on results injected by the upload page.
const $ = (s, root = document) => root.querySelector(s);
const $$ = (s, root = document) => [...root.querySelectorAll(s)];
const tip = $('#tip');

// ---------- tooltips ----------
function show(el, x, y) {
  tip.textContent = el.dataset.tip; tip.style.display = 'block';
  tip.style.left = Math.max(8, Math.min(x + 14, innerWidth - tip.offsetWidth - 8)) + 'px';
  tip.style.top = Math.max(8, Math.min(y + 16, innerHeight - tip.offsetHeight - 8)) + 'px';
}
const hide = () => tip.style.display = 'none';
document.addEventListener('pointermove', ev => { const el = ev.target.closest('[data-tip]'); el ? show(el, ev.clientX, ev.clientY) : hide(); });
document.addEventListener('focusin', ev => { const el = ev.target.closest('[data-tip]'); if (el) { const r = el.getBoundingClientRect(); show(el, r.left, r.bottom - 10); } });
document.addEventListener('focusout', hide);
addEventListener('scroll', hide, { passive: true, capture: true });

// ---------- tabs, line highlighting, sortable tables ----------
function openTab(group, key) {
  const mine = el => el.closest('[data-tabs]') === group;
  $$('[data-tab]', group).filter(mine).forEach(b => b.classList.toggle('on', b.dataset.tab === key));
  $$('[data-panel]', group).filter(mine).forEach(p => p.hidden = p.dataset.panel !== key);
}
function highlight(group, symbol) {
  $$('[data-s]', group).forEach(line => line.classList.toggle('pick', line.dataset.s === symbol));
}
const picked = group => $('[data-hl][aria-pressed=true]', group)?.dataset.hl;

function sortTable(button) {
  const th = button.closest('th'), table = th.closest('table'), body = table.tBodies[0], column = th.cellIndex;
  const down = th.getAttribute('aria-sort') !== 'descending';
  $$('th', table.tHead).forEach(x => x.removeAttribute('aria-sort'));
  th.setAttribute('aria-sort', down ? 'descending' : 'ascending');
  const value = row => row.cells[column].dataset.v ?? row.cells[column].textContent.trim();
  [...body.rows].sort((a, b) => {
    const x = value(a), y = value(b);
    if (x === '' || y === '') return (x === '') - (y === '');   // missing figures always go last
    const order = isNaN(x) || isNaN(y) ? x.localeCompare(y) : x - y;
    return down ? -order : order;
  }).forEach(row => body.appendChild(row));
}

// ---------- dashboard ----------
const filters = { industry: 'All', verdict: 'All', search: '', sort: 'score', view: 'list', metric: 'score', compare: [] };
try { Object.assign(filters, JSON.parse(sessionStorage.getItem('filters') || '{}')); } catch (e) { /* storage may be blocked */ }

function applyDashboard() {
  const grid = $('#view-list');
  if (!grid) return;
  const cards = $$('.company', grid);
  const wanted = filters.search.trim().toLowerCase();
  const visible = new Set(cards.filter(c =>
    (filters.industry === 'All' || c.dataset.industry === filters.industry) &&
    (filters.verdict === 'All' || c.dataset.tone === filters.verdict) &&
    (!wanted || c.dataset.search.includes(wanted))).map(c => c.dataset.symbol));
  // the attribute, not the .hidden property, because chart dots are SVG elements
  $$('[data-symbol]').forEach(el => el.toggleAttribute('hidden', !visible.has(el.dataset.symbol)));
  const key = filters.sort;
  cards.sort((a, b) => key === 'name' ? a.dataset.name.localeCompare(b.dataset.name)
      : (b.dataset[key] === '' ? -1e9 : +b.dataset[key]) - (a.dataset[key] === '' ? -1e9 : +a.dataset[key]))
    .forEach(c => grid.appendChild(c));
  $('#count').textContent = `Showing ${visible.size} of ${cards.length} companies`;
  $('#empty').hidden = visible.size > 0;
  $$('button[data-set]').forEach(b => b.classList.toggle('on', filters[b.dataset.set] === b.dataset.value));
  $$('[data-filter]').forEach(f => { if (f.value !== filters[f.dataset.filter]) f.value = filters[f.dataset.filter]; });
  $('#view-list').hidden = filters.view !== 'list';
  $('#view-table').hidden = filters.view !== 'table';
  $$('[data-metric]').forEach(p => p.hidden = p.dataset.metric !== filters.metric);
  // side-by-side comparison of ticked companies
  filters.compare = filters.compare.filter(s => cards.some(c => c.dataset.symbol === s));
  $$('[data-pick]').forEach(b => { const on = filters.compare.includes(b.dataset.pick); b.classList.toggle('on', on); b.textContent = on ? '✓ Comparing' : '+ Compare'; });
  $$('[data-compare]').forEach(c => c.hidden = !filters.compare.includes(c.dataset.compare));
  $('#compare').hidden = !filters.compare.length;
  $('#compare-hint').hidden = filters.compare.length !== 1;
  try { sessionStorage.setItem('filters', JSON.stringify(filters)); } catch (e) { /* storage may be blocked */ }
}

// ---------- scoring calculator and chooser ----------
function calculate(box) {
  const sliders = $$('input[data-weight]', box);
  sliders.forEach(s => s.nextElementSibling.textContent = s.value);
  const score = Math.round(sliders.reduce((t, s) => t + s.value * s.dataset.weight, 0) / sliders.reduce((t, s) => t + +s.dataset.weight, 0));
  const band = box.dataset.bands.split(',').map(b => b.split(':')).find(([floor]) => score >= +floor)[1];
  $('.result b', box).textContent = score;
  const badge = $('.result .badge', box);
  badge.textContent = band; badge.className = 'badge ' + (score >= 57 ? 'good' : score <= 43 ? 'bad' : 'mid');
}

document.addEventListener('click', ev => {
  const b = ev.target.closest('button');
  if (!b) return;
  if (b.id === 'theme') {
    const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem('theme', next); } catch (e) { /* storage may be blocked */ }
    dispatchEvent(new Event('themechange'));
  }
  if (b.dataset.tab) openTab(b.closest('[data-tabs]'), b.dataset.tab);
  if (b.dataset.hl) {
    const group = b.closest('[data-highlight]'), on = b.getAttribute('aria-pressed') !== 'true';
    $$('[data-hl]', group).forEach(x => x.setAttribute('aria-pressed', on && x === b));
    highlight(group, on ? b.dataset.hl : null);
  }
  if (b.closest('table.sortable thead')) sortTable(b);
  if (b.dataset.set) { filters[b.dataset.set] = b.dataset.value; applyDashboard(); }
  if (b.dataset.pick) {
    const s = b.dataset.pick;
    filters.compare = filters.compare.includes(s) ? filters.compare.filter(x => x !== s) : [...filters.compare, s].slice(-4);
    applyDashboard();
  }
  if (b.dataset.reset !== undefined) { Object.assign(filters, { industry: 'All', verdict: 'All', search: '' }); applyDashboard(); }
  if (b.dataset.clear !== undefined) { filters.compare = []; applyDashboard(); }
});
document.addEventListener('pointerover', ev => { const k = ev.target.closest('[data-hl]'); if (k) highlight(k.closest('[data-highlight]'), k.dataset.hl); });
document.addEventListener('pointerout', ev => { const k = ev.target.closest('[data-hl]'); if (k) { const g = k.closest('[data-highlight]'); highlight(g, picked(g)); } });
document.addEventListener('input', ev => {
  if (ev.target.dataset.filter) { filters[ev.target.dataset.filter] = ev.target.value; applyDashboard(); }
  const calc = ev.target.closest('[data-calculator]');
  if (calc) calculate(calc);
});
document.addEventListener('change', ev => {
  const chooser = ev.target.closest('[data-choose]');
  if (chooser && ev.target.tagName === 'SELECT') $$('[data-option]', chooser).forEach(p => p.hidden = p.dataset.option !== ev.target.value);
});

// the section of a long page being read is marked in its menu
const sections = $$('nav.jumps a').map(a => document.getElementById(a.hash.slice(1))).filter(Boolean);
if (sections.length) addEventListener('scroll', () => {
  const current = sections.filter(s => s.getBoundingClientRect().top < 140).pop();
  $$('nav.jumps a').forEach(a => a.classList.toggle('on', !!current && a.hash === '#' + current.id));
}, { passive: true });

// ---------- live data: needs a connection, reloads itself when new figures arrive ----------
const live = $('#live');
function block(title, text) {
  const wall = $('#offline');
  wall.hidden = !title;
  if (title) { $('h2', wall).textContent = title; $('p', wall).textContent = text; }
  document.body.classList.toggle('blocked', !!title);
}
const noInternet = () => block('Internet connection needed', 'CallScore shows live market data. It will come back by itself when you are online.');
async function check() {
  if (!navigator.onLine) return noInternet();
  try {
    const s = await (await fetch(live.dataset.status || '/status', { cache: 'no-store' })).json();
    if (live.dataset.status) s.stale = Date.now() / 1000 - s.version > 3 * 3600;  // public site: files only
    if (!s.online) return noInternet();
    block('');
    live.classList.toggle('old', s.stale);
    $('b', live).textContent = s.stale ? 'Data is out of date' : 'Live';
    if (document.body.dataset.reload && s.version > +live.dataset.version) {
      try { sessionStorage.setItem('scroll', JSON.stringify([location.pathname, scrollY])); } catch (e) { /* ignore */ }
      location.reload();
    }
  } catch (e) { live.dataset.status ? noInternet() : block('The app is not running', 'Start it again with: python app.py'); }
}
if (live) {
  const at = new Date(live.dataset.version * 1000), next = new Date(at.getTime() + 3600e3);
  const time = d => d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  $('span', live).textContent = `updated ${time(at)} ${live.dataset.status ? `· ${at.toLocaleDateString([], { day: 'numeric', month: 'short' })}` : `· next about ${time(next)}`}`;
  addEventListener('offline', noInternet);
  addEventListener('online', check);
  setInterval(check, 30000);
  check();
}

// a price chart too wide for the screen opens on its newest end
const newest = () => $$('.price, .race').forEach(c => { c.parentElement.scrollLeft = c.parentElement.scrollWidth; });
newest();
document.addEventListener('click', e => { if (e.target.closest('[data-tab]')) newest(); });

applyDashboard();
$$('[data-calculator]').forEach(calculate);
try {
  const [path, y] = JSON.parse(sessionStorage.getItem('scroll') || '[]');
  if (path === location.pathname) { sessionStorage.removeItem('scroll'); scrollTo({ top: y, behavior: 'instant' }); }
} catch (e) { /* ignore */ }
