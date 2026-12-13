// A 3D globe drawn on a canvas, centred on India, with company dots laid over it as ordinary links.
const box = document.getElementById('globe');
if (!box) return;
const canvas = box.querySelector('canvas'), ink = canvas.getContext('2d');
const data = JSON.parse(document.getElementById('globe-data').textContent);
const pins = [...box.querySelectorAll('.spot')], labels = [...box.querySelectorAll('.city')];
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
const HOME = { lon: 80, lat: 19 }, RAISE = 1.035, RAD = Math.PI / 180;
// where each city's dots sit relative to the city, in canvas heights, so that near neighbours do not overlap
const OFFSET = { 'Mumbai': [-0.36, 0.10], 'Pune': [-0.13, 0.22], 'Delhi NCR': [-0.17, -0.22], 'Ahmedabad': [-0.46, -0.21],
  'Bengaluru': [-0.01, 0.27], 'Chennai': [0.20, 0.20], 'Hyderabad': [0.27, 0.04], 'Kolkata': [0.22, -0.15],
  'Udaipur': [-0.25, -0.08], 'Nagpur': [0.09, -0.07], 'Kochi': [-0.17, 0.33] };
// phones: fixed places around India (fractions of map width and height), so clusters and names never overlap
const SLOTS = { 'Ahmedabad': [0.16, 0.10], 'Delhi NCR': [0.50, 0.125], 'Kolkata': [0.85, 0.10], 'Udaipur': [0.13, 0.29],
  'Nagpur': [0.87, 0.29], 'Mumbai': [0.21, 0.56], 'Hyderabad': [0.86, 0.45], 'Chennai': [0.86, 0.625],
  'Pune': [0.15, 0.825], 'Bengaluru': [0.50, 0.77], 'Kochi': [0.85, 0.825] };
let view = { lon: still ? HOME.lon : 20, lat: still ? HOME.lat : 5 }, zoomed = false, width = 0, height = 0, radius = 0;

// orthographic projection: x, y on screen and z towards the viewer (negative means the far side)
function project(lon, lat, lift = 1) {
  const l = (lon - view.lon) * RAD, p = lat * RAD, p0 = view.lat * RAD;
  const z = Math.sin(p0) * Math.sin(p) + Math.cos(p0) * Math.cos(p) * Math.cos(l);
  return [width / 2 + radius * lift * Math.cos(p) * Math.sin(l),
          height / 2 - radius * lift * (Math.cos(p0) * Math.sin(p) - Math.sin(p0) * Math.cos(p) * Math.cos(l)), z];
}

function colours() {
  const s = getComputedStyle(box);
  return Object.fromEntries(['sea', 'sea-edge', 'land', 'grid', 'india', 'india-fill', 'india-side', 'beam', 'halo']
    .map(k => [k, s.getPropertyValue('--globe-' + k).trim()]));
}

function path(ring, lift) {
  ink.beginPath();
  for (let i = 0; i < ring.length; i += 2) {
    const [x, y] = project(ring[i], ring[i + 1], lift);
    i ? ink.lineTo(x, y) : ink.moveTo(x, y);
  }
  ink.closePath();
}

function draw() {
  const c = colours(), cx = width / 2, cy = height / 2;
  ink.clearRect(0, 0, width, height);
  // atmosphere and sea
  const halo = ink.createRadialGradient(cx, cy, radius * 0.96, cx, cy, radius * 1.16);
  halo.addColorStop(0, c.halo); halo.addColorStop(1, 'transparent');
  ink.fillStyle = halo; ink.beginPath(); ink.arc(cx, cy, radius * 1.16, 0, 7); ink.fill();
  const sea = ink.createRadialGradient(cx - radius * 0.35, cy - radius * 0.4, radius * 0.1, cx, cy, radius);
  sea.addColorStop(0, c.sea); sea.addColorStop(1, c['sea-edge']);
  ink.fillStyle = sea; ink.beginPath(); ink.arc(cx, cy, radius, 0, 7); ink.fill();
  // latitude and longitude lines
  ink.strokeStyle = c.grid; ink.lineWidth = 1;
  const line = points => {
    let on = false; ink.beginPath();
    for (const [lon, lat] of points) {
      const [x, y, z] = project(lon, lat);
      if (z > 0) { on ? ink.lineTo(x, y) : ink.moveTo(x, y); on = true; } else on = false;
    }
    ink.stroke();
  };
  ink.setLineDash([2, 4]);
  for (let lat = -60; lat <= 60; lat += 20) line(Array.from({ length: 121 }, (_, i) => [-180 + i * 3, lat]));
  for (let lon = -180; lon < 180; lon += 20) line(Array.from({ length: 57 }, (_, i) => [lon, -84 + i * 3]));
  ink.setLineDash([]);
  // dotted continents, fading towards the edge
  ink.fillStyle = c.land;
  const size = Math.max(1.2, radius / 260);
  for (let i = 0; i < data.world.length; i += 2) {
    const [x, y, z] = project(data.world[i], data.world[i + 1]);
    if (z > 0.02 && x > -4 && x < width + 4 && y > -4 && y < height + 4) { ink.globalAlpha = 0.25 + 0.75 * z; ink.fillRect(x, y, size, size); }
  }
  ink.globalAlpha = 1;
  // India, lifted off the surface: side walls first, then the top face
  if (project(80, 22)[2] > 0.25) {
    for (let step = 0; step < 5; step++) {
      ink.fillStyle = c['india-side'];
      for (const ring of data.outline) { path(ring, 1 + (RAISE - 1) * step / 5); ink.fill(); }
    }
    ink.save(); ink.shadowColor = c.india; ink.shadowBlur = 18; ink.strokeStyle = c.india; ink.lineWidth = 1.4; ink.fillStyle = c['india-fill'];
    for (const ring of data.outline) { path(ring, RAISE); ink.fill(); ink.stroke(); }
    ink.restore();
    ink.fillStyle = c.india;
    for (let i = 0; i < data.india.length; i += 2) {
      const [x, y] = project(data.india[i], data.india[i + 1], RAISE);
      ink.fillRect(x - size / 2, y - size / 2, size, size);
    }
  }
  place(c);
}

// beams from each city, lines out to its cluster, and the dots themselves
function place(c) {
  const narrow = width < 620, spacing = narrow ? 8.5 : 13;
  for (const city of data.cities) {
    const [x, y, z] = project(city.lon, city.lat, RAISE), seen = z > 0.3;
    const members = pins.filter(p => p.dataset.city === city.name);
    const spread = spacing * Math.sqrt(city.n) + 9;
    const [ox, oy] = OFFSET[city.name] || [0, 0];
    const reach = zoomed ? height * 0.85 : height;
    const slot = narrow && SLOTS[city.name];
    const px = Math.max(spread, Math.min(width - spread, slot ? slot[0] * width : x + ox * reach));
    const py = Math.max(spread, Math.min(height - spread - 30, slot ? slot[1] * height : y + oy * reach));
    if (seen) {
      const top = y - Math.min(height * 0.2, 14 + city.n * 4.5);
      const beam = ink.createLinearGradient(x, y, x, top);
      beam.addColorStop(0, c.beam); beam.addColorStop(1, 'transparent');
      ink.strokeStyle = beam; ink.lineWidth = 2.5; ink.beginPath(); ink.moveTo(x, y); ink.lineTo(x, top); ink.stroke();
      ink.strokeStyle = c.beam; ink.lineWidth = 1; ink.globalAlpha = 0.6; ink.beginPath(); ink.moveTo(x, y); ink.lineTo(px, py); ink.stroke(); ink.globalAlpha = 1;
      ink.fillStyle = c.beam; ink.beginPath(); ink.arc(x, y, 3, 0, 7); ink.fill();
    }
    members.forEach(pin => {
      const n = +pin.dataset.n, turn = n * 2.39996, r = spacing * Math.sqrt(n + 0.35);   // an even spiral
      pin.style.transform = `translate(${px + r * Math.cos(turn)}px, ${py + r * Math.sin(turn)}px)`;
      pin.style.visibility = seen ? '' : 'hidden';
    });
    const label = labels.find(l => l.dataset.city === city.name);
    const half = label.offsetWidth / 2 + 3;   // keep the name inside the map
    label.style.transform = `translate(-50%, 0) translate(${Math.max(half, Math.min(width - half, px))}px, ${py + spread + 3}px)`;
    label.style.visibility = seen ? '' : 'hidden';
  }
}

function resize() {
  width = box.clientWidth; height = box.clientHeight;
  const ratio = Math.min(devicePixelRatio || 1, 2);
  canvas.width = width * ratio; canvas.height = height * ratio;
  ink.setTransform(ratio, 0, 0, ratio, 0, 0);
  const narrow = width < 620;
  radius = zoomed ? Math.min(height * 1.15, width * (narrow ? 1.3 : 2)) : Math.min(width * (narrow ? 0.72 : 0.62), height * 0.66);
  draw();
}

// turn smoothly to a view
let animation = 0;
function turnTo(target, time = 700) {
  cancelAnimationFrame(animation);
  if (still) { view = { ...target }; return draw(); }
  const from = { ...view }, start = performance.now();
  const step = now => {
    const t = Math.min(1, (now - start) / time), eased = 1 - Math.pow(1 - t, 3);
    view = { lon: from.lon + (target.lon - from.lon) * eased, lat: from.lat + (target.lat - from.lat) * eased };
    draw();
    if (t < 1) animation = requestAnimationFrame(step);
  };
  animation = requestAnimationFrame(step);
}

let drag = null;
canvas.addEventListener('pointerdown', e => { cancelAnimationFrame(animation); drag = { x: e.clientX, y: e.clientY, ...view }; canvas.setPointerCapture(e.pointerId); });
canvas.addEventListener('pointermove', e => {
  if (!drag) return;
  const per = 1 / (radius * RAD);
  view = { lon: drag.lon - (e.clientX - drag.x) * per, lat: Math.max(-60, Math.min(70, drag.lat + (e.clientY - drag.y) * per)) };
  requestAnimationFrame(draw);
});
const release = () => drag = null;
canvas.addEventListener('pointerup', release); canvas.addEventListener('pointercancel', release);

document.getElementById('zoom').addEventListener('click', e => {
  zoomed = !zoomed; e.target.textContent = zoomed ? 'Whole globe' : 'Zoom on India';
  view = zoomed ? { lon: 79, lat: 21 } : { ...HOME }; resize();
});
document.getElementById('recentre').addEventListener('click', () => turnTo(zoomed ? { lon: 79, lat: 21 } : HOME));
labels.forEach(label => label.addEventListener('click', () => {
  const list = document.querySelector(`.cities details[data-city="${label.dataset.city}"]`);
  if (list) { list.closest('.offices').open = true; list.open = true; list.scrollIntoView({ block: 'nearest' }); }
}));

const offices = document.querySelector('.offices'), phone = matchMedia('(max-width:620px)');
const fold = () => offices.open = !phone.matches;
phone.addEventListener('change', fold); fold();

new ResizeObserver(resize).observe(box);
addEventListener('themechange', draw);
resize();
turnTo(HOME, 1600);
