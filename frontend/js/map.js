/* Leaflet map and weather layers */
const WMap = (() => {
  const map = L.map('map', { preferCanvas: true, minZoom: 3, maxZoom: 10 }).setView([4, 73.5], 5);
  const pane = (name, z) => { map.createPane(name).style.zIndex = z; return L.canvas({ pane: name }); };
  const shadeRenderer = pane('shade', 250), landRenderer = pane('land', 300);

  const tiles = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { opacity: .3, attribution: '© OpenStreetMap' }).addTo(map);
  const layers = {};
  ['Pressure shading', '24 h pressure change', 'Wind speed shading', 'Isobars', 'Wind arrows',
    'Low centres & tracks', 'Official positions', 'Maldives', 'Coastlines'].forEach(n => layers[n] = L.layerGroup());
  ['Pressure shading', 'Isobars', 'Wind arrows', 'Low centres & tracks', 'Official positions', 'Maldives', 'Coastlines']
    .forEach(n => layers[n].addTo(map));
  L.control.layers(null, { 'OpenStreetMap': tiles, ...layers }, { collapsed: true }).addTo(map);

  const geo = (url, group, style) => fetch(url).then(r => r.json())
    .then(j => L.geoJSON(j, { style, renderer: landRenderer, interactive: false }).addTo(group));
  geo('assets/land.geojson', layers['Coastlines'], { color: '#6c8cae', weight: 1, fill: false });
  geo('assets/maldives.geojson', layers['Maldives'], { color: '#fff', weight: 1.5, fillOpacity: .5 });

  function ramp(stops, v) {
    if (v <= stops[0][0]) return `rgb(${stops[0][1]})`;
    for (let i = 1; i < stops.length; i++) if (v <= stops[i][0]) {
      const [a, ca] = stops[i - 1], [b, cb] = stops[i], f = (v - a) / (b - a);
      return `rgb(${ca.map((c, k) => Math.round(c + f * (cb[k] - c)))})`;
    }
    return `rgb(${stops[stops.length - 1][1]})`;
  }
  const SCALES = {
    pressure: [[998, [255, 70, 70]], [1004, [255, 165, 60]], [1008, [60, 200, 220]], [1012, [40, 110, 210]], [1018, [90, 70, 170]]],
    change: [[-5, [255, 70, 70]], [-2, [255, 165, 60]], [0, [30, 60, 95]], [2, [50, 130, 220]], [5, [130, 190, 255]]],
    wind: [[0, [20, 50, 90]], [15, [40, 150, 200]], [25, [80, 220, 220]], [34, [255, 165, 60]], [50, [255, 70, 70]]],
  };

  function shade(group, f, values, scale) {
    group.clearLayers();
    const nx = f.lons.length, step = f.lats[1] - f.lats[0];
    for (let i = 0; i < f.lats.length - 1; i++) for (let j = 0; j < nx - 1; j++) {
      const c = [values[i * nx + j], values[i * nx + j + 1], values[(i + 1) * nx + j], values[(i + 1) * nx + j + 1]];
      if (c.some(v => v === null)) continue;
      for (const [fy, fx] of [[.25, .25], [.25, .75], [.75, .25], [.75, .75]]) {
        const v = (c[0] * (1 - fx) + c[1] * fx) * (1 - fy) + (c[2] * (1 - fx) + c[3] * fx) * fy;
        const lat = f.lats[i] + (fy - .25) * step, lon = f.lons[j] + (fx - .25) * step;
        L.rectangle([[lat, lon], [lat + step / 2, lon + step / 2]],
          { renderer: shadeRenderer, stroke: false, fillColor: ramp(SCALES[scale], v), fillOpacity: .45, interactive: false }).addTo(group);
      }
    }
  }

  let frame, unit = { k: 1, label: 'kt' };
  function arrows() {
    const g = layers['Wind arrows']; g.clearLayers();
    if (!frame) return;
    const nx = frame.lons.length, skip = map.getZoom() < 5 ? 2 : 1;
    for (let i = 0; i < frame.lats.length; i += skip) for (let j = 0; j < nx; j += skip) {
      const s = frame.wind_kt[i * nx + j], d = frame.wind_dir[i * nx + j];
      if (s === null || d === null) continue;
      const len = Math.min(10 + s * .45, 28), col = s >= 34 ? '#ff5d5d' : s >= 25 ? '#ffa53d' : '#9be8f5';
      L.marker([frame.lats[i], frame.lons[j]], {
        icon: L.divIcon({ className: 'arrow', iconSize: [30, 30], html:
          `<svg width="30" height="30" viewBox="-15 -15 30 30"><g transform="rotate(${(d + 180) % 360})" stroke="${col}" stroke-width="1.6" fill="none"><path d="M0 ${len / 2}V${-len / 2}M-3.5 ${-len / 2 + 5}L0 ${-len / 2}L3.5 ${-len / 2 + 5}"/></g></svg>` }),
      }).bindTooltip(`${Math.round(s * unit.k)} ${unit.label} from ${Math.round(d)}°`).addTo(g);
    }
  }
  map.on('zoomend', arrows);

  function draw(f) {
    frame = f;
    shade(layers['Pressure shading'], f, f.pressure, 'pressure');
    shade(layers['24 h pressure change'], f, f.change_24h, 'change');
    shade(layers['Wind speed shading'], f, f.wind_kt, 'wind');
    const iso = layers['Isobars']; iso.clearLayers();
    for (const line of f.isobars) {
      L.polyline(line.segments, { color: '#bfe9ff', weight: 1, opacity: .7, interactive: false }).addTo(iso);
      const mid = line.segments[Math.floor(line.segments.length / 2)][0];
      L.marker(mid, { interactive: false, icon: L.divIcon({ className: 'isolabel', html: line.level }) }).addTo(iso);
    }
    arrows();
  }

  const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
  const colour = l => ['', '#35d0e6', '#ffa53d', '#ff5d5d'][l];
  const ll = p => [p.lat, p.lon];

  function systems(list, time) {
    const g = layers['Low centres & tracks']; g.clearLayers();
    for (const s of list) {
      const past = s.analysis_track, fc = s.forecast_track, all = [...past, ...fc];
      if (past.length > 1) L.polyline(past.map(ll), { color: '#fff', weight: 2 }).addTo(g);
      if (fc.length) L.polyline([...past.slice(-1), ...fc].map(ll), { color: '#ffa53d', weight: 2, dashArray: '5 6' }).addTo(g);
      const at = all.find(p => Math.abs(p.time - time) < 5400);
      if (!at) continue;
      L.marker(ll(at), { icon: L.divIcon({ className: 'low', iconSize: [24, 24], html: `<span style="color:${colour(at.level)}">L</span>` }) })
        .bindPopup(`<b>${esc(s.id || 'Forecast-only low')}</b><br>Algorithmic, unofficial<br>${at.pressure} hPa (model)`).addTo(g);
    }
  }

  function official(list) {
    const g = layers['Official positions']; g.clearLayers();
    list.forEach(o => L.circleMarker(ll(o), { radius: 10, color: '#ff5d5d', weight: 3 })
      .bindPopup(`<b>${esc(o.name)}</b><br>Official entry, level ${o.level}`).addTo(g));
  }

  return { map, draw, systems, official, esc,
    setUnit(u) { unit = u; arrows(); },
    focus(p) { map.setView(ll(p), 6); } };
})();
