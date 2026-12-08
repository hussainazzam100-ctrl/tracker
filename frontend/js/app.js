const $ = id => document.getElementById(id);
const esc = WMap.esc;
const API_BASE_URL = 'https://maw-api.onrender.com';

const UNITS = [{ k: 1, label: 'kt' }, { k: 1.852, label: 'km/h' }];
const store = {
  get(k, d) { try { return localStorage.getItem(k) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* private mode */ } },
};
let unit = UNITS[+store.get('unit', 0)] || UNITS[0];
let site = store.get('site', 'K');
let dash = null, series = null, mapTime = null;
const charts = {};

const has = v => v !== null && v !== undefined;
const val = (v, d = 1) => has(v) ? (+v).toFixed(d) : '—';
const spd = v => has(v) ? Math.round(v * unit.k) : '—';
const signed = v => has(v) ? (v > 0 ? '+' : '') + v.toFixed(1) : '—';
const dirName = d => has(d) ? ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'][Math.round(d / 45) % 8] + ` ${Math.round(d)}°` : '—';
const when = t => t ? new Date(t * 1000).toLocaleString('en-GB', { timeZone: 'Indian/Maldives', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) + ' MVT' : 'never';
const fall = (v, a, b) => !has(v) ? '' : v <= -b ? 'bad' : v <= -a ? 'warn' : '';
const gustClass = v => v >= 34 ? 'bad' : v >= 25 ? 'warn' : '';

async function api(path, opts) {
  const url = `${API_BASE_URL}/${path.replace(/^\/+/, '')}`;
  const r = await fetch(url, opts);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
  return r.json();
}

function renderStatus(s) {
  const names = { forecast: 'Open-Meteo forecast', marine: 'Open-Meteo marine', metar: 'NOAA METAR' };
  $('sources').innerHTML = Object.entries(s.sources).map(([k, v]) => {
    const cls = v.error ? 'bad' : v.last_success ? 'ok' : 'warn';
    return `<span title="${esc(v.error || '')}"><i class="dot ${cls}"></i>${names[k]}: ${v.error ? 'failed, last good ' : ''}${when(v.last_success)}</span>`;
  }).join('') + `<span>Model: ${esc(s.model)}</span>`;
  const msg = s.synthetic ? 'SYNTHETIC TEST DATA. This is not real weather.'
    : s.stale ? `Data is stale or missing (last good fetch: ${when(s.data_fetched_at)}). Do not rely on this screen.` : '';
  $('banner').hidden = !msg; $('banner').textContent = msg;
}

function renderCards() {
  const s = dash.sites.find(x => x.code === site);
  const card = (label, value, sub, cls = '') => `<div class="card"><span>${label}</span><b class="${cls}">${value}</b><span>${sub}</span></div>`;
  const latest = series.observed.at(-1);
  $('cards').innerHTML =
    card('Pressure (model)', `${val(s.pressure)} hPa`, `${s.name}, ${when(s.time)}`) +
    card(`Observed QNH ${series.station}`, latest && has(latest.qnh) ? `${val(latest.qnh, 0)} hPa` : '—', latest ? `Airport report ${when(latest.time)}` : 'No observation available') +
    card('Change 24 h (model)', `${signed(s.changes['24'])}`, `3 h ${signed(s.changes['3'])} · 6 h ${signed(s.changes['6'])} · 12 h ${signed(s.changes['12'])}`) +
    card('3 h change, tide removed', signed(s.tide_adjusted_3h), 'hPa vs same window yesterday') +
    card('Pressure gradient', val(s.gradient, 2), 'hPa per 100 km') +
    card('Wind (model)', `${spd(s.wind)} ${unit.label}`, `from ${dirName(s.dir)}`) +
    card('Gust (model)', `${spd(s.gust)} ${unit.label}`, `Mean from ${dirName(s.dir_past24)} → next 24 h ${dirName(s.dir_next24)}`);
}

function renderSide() {
  $('official').innerHTML = dash.official.map(o =>
    `<div class="item official"><strong>${esc(o.name)}</strong>${o.level === 4 ? 'Officially identified tropical depression' : 'Officially identified tropical storm or stronger'}<br>
     Entered by you · issued ${when(Date.parse(o.issued_at) / 1000)} · <a href="${esc(o.source_url)}" target="_blank" rel="noopener">source</a></div>`).join('')
    || '<p class="empty">None entered. This app does not read official bulletins, so an official warning may be in force. Check the Met Service.</p>';

  $('systems').innerHTML = dash.systems.map((s, n) => {
    const c = s.current, m = s.movement, p = s.previous;
    return `<div class="item l${s.level}" data-n="${n}"><strong>${esc(s.id || 'Forecast-only low')}</strong>${s.label}
      <ul><li>${s.forecast_only ? `Appears in forecast from ${when(c.time)}` : `First detected ${when(s.detected_at)}`}</li>
      <li>${s.forecast_only ? 'Forecast' : 'Current'} centre ${c.lat}°, ${c.lon}° · ${s.km_to_male} km from Malé</li>
      ${p ? `<li>Previous ${p.lat}°, ${p.lon}° (${when(p.time)})</li>` : ''}
      <li>${c.pressure} hPa · max wind within 500 km ${spd(c.max_wind_kt)} ${unit.label}</li>
      <li>Movement: ${m ? m.direction + (m.speed_kmh ? ` at ${m.speed_kmh} km/h` : '') : 'not yet known'}</li>
      ${c.evidence.map(e => `<li>${esc(e)}</li>`).join('')}</ul></div>`;
  }).join('') || '<p class="empty">No low meets the detection thresholds. This does not mean conditions are safe.</p>';
  document.querySelectorAll('#systems .item').forEach(el => el.onclick = () => WMap.focus(dash.systems[el.dataset.n].current));

  $('notes').innerHTML = dash.notes.map(n =>
    `<div class="item ${n.severity}"><strong>${n.title}: up to ${n.unit === 'kt' ? spd(n.peak) + ' ' + unit.label : n.peak + ' ' + n.unit}</strong>${esc(n.where)} · ${n.atolls} atoll(s) · ${n.window}</div>`).join('')
    || '<p class="empty">No model thresholds crossed.</p>';
}

function renderTables() {
  const s = dash.sites.find(x => x.code === site);
  $('fcsite').textContent = s.name;
  $('forecast').innerHTML = `<table><tr><th>Next</th><th>Pressure at end</th><th>Change</th><th>Max wind (${unit.label})</th><th>Max gust</th><th>Mean direction</th><th>Rain (mm)</th><th>Max wave (m)</th></tr>` +
    s.forecast.map(f => `<tr><td>${f.hours} h${f.complete ? '' : ' (incomplete)'}</td><td>${val(f.pressure)}</td><td class="${fall(f.change, 2.5, 4)}">${signed(f.change)}</td><td>${spd(f.max_wind)}</td><td class="${gustClass(f.max_gust)}">${spd(f.max_gust)}</td><td>${dirName(f.dir)}</td><td>${val(f.rain)}</td><td>${val(f.max_wave)}</td></tr>`).join('') + '</table>';
  $('atolls').innerHTML = `<table><tr><th>Atoll</th><th>hPa</th><th>Δ3 h</th><th>Δ6 h</th><th>Δ12 h</th><th>Δ24 h</th><th>Wind (${unit.label})</th><th>Gust</th><th>From</th><th>72 h max gust</th><th>72 h rain mm</th></tr>` +
    dash.sites.map(a => `<tr><td>${esc(a.name)}</td><td>${val(a.pressure)}</td><td>${signed(a.changes['3'])}</td><td>${signed(a.changes['6'])}</td><td>${signed(a.changes['12'])}</td><td class="${fall(a.changes['24'], 2.5, 4)}">${signed(a.changes['24'])}</td><td>${spd(a.wind)}</td><td>${spd(a.gust)}</td><td>${dirName(a.dir)}</td><td class="${gustClass(a.forecast[4].max_gust)}">${spd(a.forecast[4].max_gust)}</td><td>${val(a.forecast[4].rain, 0)}</td></tr>`).join('') + '</table>';
}

function chart(id, config) {
  charts[id]?.destroy();
  charts[id] = new Chart($(id), config);
}

function renderCharts() {
  const now = series.now, xs = t => t * 1000;
  const line = (label, key, color, k = 1) => ({
    label, borderColor: color, backgroundColor: color, borderWidth: 1.5, pointRadius: 0,
    data: series.model.map(r => ({ x: xs(r.time), y: has(r[key]) ? r[key] * k : null })),
    segment: { borderDash: c => c.p1.parsed.x > now * 1000 ? [5, 4] : undefined },
  });
  const dots = (label, key, k = 1) => ({ label, showLine: false, pointRadius: 2, borderColor: '#fff', backgroundColor: '#fff',
    data: series.observed.filter(o => has(o[key])).map(o => ({ x: xs(o.time), y: o[key] * k })) });
  const options = {
    maintainAspectRatio: false, animation: false, interaction: { mode: 'nearest', intersect: false },
    plugins: { tooltip: { callbacks: { title: i => when(i[0].parsed.x / 1000) } } },
    scales: { x: { type: 'linear', ticks: { maxTicksLimit: 7, callback: v => new Date(v).toLocaleDateString('en-GB', { timeZone: 'Indian/Maldives', day: 'numeric', month: 'short' }) } }, y: {} },
  };
  chart('pchart', { type: 'line', options, data: { datasets: [line('Model', 'pressure', '#35d0e6'), dots(`Observed QNH ${series.station}`, 'qnh')] } });
  chart('wchart', { type: 'line', options, data: { datasets: [line('Wind', 'wind', '#35d0e6', unit.k), line('Gust', 'gust', '#ffa53d', unit.k), dots(`Observed wind ${series.station}`, 'wind_kt', unit.k)] } });
  const bins = rows => { const b = Array(8).fill(0); rows.forEach(r => has(r.dir) && b[Math.round(r.dir / 45) % 8]++); return b; };
  chart('rose', { type: 'radar', options: { maintainAspectRatio: false, animation: false, scales: { r: { ticks: { display: false }, grid: { color: '#1c3a5e' }, angleLines: { color: '#1c3a5e' } } } },
    data: { labels: ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'], datasets: [
      { label: 'Past 48 h (model)', data: bins(series.model.filter(r => r.time <= now && r.time > now - 172800)), borderColor: '#35d0e6' },
      { label: 'Next 48 h (forecast)', data: bins(series.model.filter(r => r.time > now && r.time <= now + 172800)), borderColor: '#ffa53d', borderDash: [5, 4] }] } });
}

async function loadMap() {
  try {
    const f = await api(`api/map?offset=${$('offset').value}`);
    mapTime = f.time;
    WMap.draw(f);
    const fc = f.kind === 'forecast';
    $('maptime').className = 'tag' + (fc ? ' fc' : '');
    $('maptime').textContent = `${fc ? 'FORECAST' : 'MODEL ANALYSIS'} · ${when(f.time)}`;
    if (dash) WMap.systems(dash.systems, mapTime);
  } catch (e) { $('maptime').textContent = e.message; }
}

function render() {
  renderCards(); renderSide(); renderTables(); renderCharts();
  WMap.official(dash.official);
  if (mapTime) WMap.systems(dash.systems, mapTime);
}

async function load() {
  try {
    renderStatus(await api('api/status'));
    [dash, series] = await Promise.all([api('api/dashboard'), api(`api/series/${site}`)]);
    if (!$('site').options.length) {
      $('site').innerHTML = dash.sites.map(s => `<option value="${s.code}">${esc(s.name)}</option>`).join('');
      $('site').value = site;
    }
    render();
    await loadMap();
  } catch (e) {
    $('banner').hidden = false;
    $('banner').textContent = `No current data: ${e.message} Retrying in one minute.`;
    setTimeout(load, 60000);
  }
}

const labelUnit = () => { $('unit').textContent = unit.label; document.querySelectorAll('.u').forEach(e => e.textContent = unit.label); WMap.setUnit(unit); };
$('unit').onclick = () => { unit = UNITS[1 - UNITS.indexOf(unit)]; store.set('unit', UNITS.indexOf(unit)); labelUnit(); if (dash) render(); };
$('site').onchange = async e => { site = e.target.value; store.set('site', site); series = await api(`api/series/${site}`); render(); };
$('offset').onchange = loadMap;
$('refresh').onclick = async () => { $('refresh').disabled = true; try { await api('api/refresh', { method: 'POST' }); await load(); } finally { $('refresh').disabled = false; } };
$('legend').innerHTML = 'Pressure 998<i class="ramp" style="background:linear-gradient(90deg,#ff4646,#ffa53c,#3cc8dc,#286ed2,#5a46aa)"></i>1018 hPa · <b style="color:#ff5d5d">L</b> detected low · solid track: analysis · dashed: forecast';
Chart.defaults.color = '#86a3c2';
Chart.defaults.borderColor = '#16304f';
labelUnit();
load();
setInterval(load, 600000);
