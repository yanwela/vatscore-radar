// Story player for the Wrapped page. WRAPPED comes from wrapped_stats.build_wrapped; every string is set with textContent, never as HTML.
const W = WRAPPED;
const CYAN = "#22d3ee", VIOLET = "#a78bfa", AMBER = "#fbbf24", EMERALD = "#34d399", ROSE = "#fb7185";
const INK = "#0a0e1a", TEXT = "#e8eef7", MUTED = "#94a3b8", LINE = "#1f2937";
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const SLIDE_MS = 7000;
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
const story = document.getElementById("story");

function el(tag, cls, ...kids) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  node.append(...kids.filter(k => k !== null && k !== undefined));
  return node;
}
const num = n => Math.round(n).toLocaleString("en-US");
const plural = (n, word) => `${num(n)} ${word}${n === 1 ? "" : "s"}`;
const hoursOf = min => min >= 600 ? num(min / 60) : String(Math.round(min / 6) / 10);
const duration = min => `${Math.floor(min / 60)}h ${String(min % 60).padStart(2, "0")}m`;
const dateText = iso => { const [, m, d] = iso.split("-").map(Number); return `${d} ${MONTHS[m - 1]}`; };
const lead = t => el("p", "lead", t);
const note = t => el("p", "note", t);
const unit = t => el("p", "unit", t);

function big(text, size) { return el("div", "big" + (size ? " " + size : ""), text); }
function counter(value, format = num) {
  const node = big(format(value));
  if (still) return node;
  const start = performance.now();
  node.textContent = format(0);
  (function step(now) {
    const t = Math.min(1, Math.max(0, now - start) / 900);
    node.textContent = format(value * (1 - (1 - t) ** 3));
    if (t < 1) requestAnimationFrame(step); else node.textContent = format(value);
  })(start);
  return node;
}

function ranking(items, title, sub, value, text) {
  const top = Math.max(...items.map(value));
  return el("ul", "rows", ...items.map(item => {
    const bar = el("i");
    bar.style.width = `${Math.max(2, value(item) / top * 100)}%`;
    return el("li", "", el("div", "r", el("b", "", title(item)), el("span", "", sub(item)), el("em", "", text(item))), bar);
  }));
}

// ---- map -------------------------------------------------------------------------------------------------------------------------
function greatCircle(a, b, steps = 48) {
  const rad = Math.PI / 180;
  const v = ([la, lo]) => [Math.cos(la * rad) * Math.cos(lo * rad), Math.cos(la * rad) * Math.sin(lo * rad), Math.sin(la * rad)];
  const p = v(a), q = v(b);
  const angle = Math.acos(Math.min(1, Math.max(-1, p[0] * q[0] + p[1] * q[1] + p[2] * q[2])));
  if (angle < 1e-6 || Math.PI - angle < 1e-6) return [a, b];
  const out = [];
  for (let i = 0; i <= steps; i++) {
    const s = Math.sin((1 - i / steps) * angle) / Math.sin(angle), t = Math.sin(i / steps * angle) / Math.sin(angle);
    const [x, y, z] = p.map((c, k) => s * c + t * q[k]);
    out.push([Math.atan2(z, Math.hypot(x, y)) / rad, Math.atan2(y, x) / rad]);
  }
  return out;
}

function drawMap(ctx, x, y, w, h, color, routes = W.routes) {
  const paths = routes.filter(r => W.coords[r.dep] && W.coords[r.arr]).map(r => ({ n: r.n, points: greatCircle(W.coords[r.dep], W.coords[r.arr]) }));
  const ends = [...new Set(routes.flatMap(r => [r.dep, r.arr]))].map(c => W.coords[c]).filter(Boolean);
  const all = paths.flatMap(p => p.points).concat(ends);
  let box = [-55, 75, -180, 180];
  if (all.length) {
    const la = all.map(p => p[0]), lo = all.map(p => p[1]);
    box = [Math.min(...la), Math.max(...la), Math.min(...lo), Math.max(...lo)];
  }
  // one scale for both axes (longitudes squeezed by the middle latitude), never closer than about 40 degrees so the coastlines stay readable
  const midLat = (box[0] + box[1]) / 2, midLon = (box[2] + box[3]) / 2, squeeze = Math.max(.35, Math.cos(midLat * Math.PI / 180));
  const scale = Math.min(w / (Math.max(40, (box[3] - box[2]) * squeeze) * 1.15), h / (Math.max(30, box[1] - box[0]) * 1.2));
  const at = ([la, lo]) => [x + w / 2 + (lo - midLon) * squeeze * scale, y + h / 2 - (la - midLat) * scale];
  const size = w / 440;
  ctx.save();
  ctx.beginPath(); ctx.rect(x, y, w, h); ctx.clip();
  ctx.fillStyle = "#2b3a52";
  const dot = Math.min(2.6 * size, Math.max(.9 * size, scale * .45));
  for (const d of W.world) {
    const [px, py] = at(d);
    if (px < x || px > x + w || py < y || py > y + h) continue;
    ctx.beginPath(); ctx.arc(px, py, dot, 0, 7); ctx.fill();
  }
  ctx.strokeStyle = color; ctx.lineJoin = "round";
  const most = Math.max(1, ...paths.map(p => p.n));
  for (const path of paths) {
    ctx.globalAlpha = .45 + .55 * path.n / most;
    ctx.lineWidth = (1 + 1.4 * path.n / most) * size;
    ctx.beginPath();
    path.points.forEach((p, i) => {
      const jump = i && Math.abs(p[1] - path.points[i - 1][1]) > 180;  // crosses the date line: lift the pen
      ctx[i && !jump ? "lineTo" : "moveTo"](...at(p));
    });
    ctx.stroke();
  }
  ctx.globalAlpha = 1; ctx.fillStyle = TEXT;
  for (const e of ends) { ctx.beginPath(); ctx.arc(...at(e), 2.2 * size, 0, 7); ctx.fill(); }
  ctx.restore();
}

function mapCanvas(color, height, routes) {
  const c = el("canvas"), ratio = Math.max(2, devicePixelRatio || 1);
  c.width = 384 * ratio; c.height = height * ratio;
  c.setAttribute("role", "img"); c.setAttribute("aria-label", "Map of the flown routes");
  const ctx = c.getContext("2d");
  ctx.scale(ratio, ratio);
  drawMap(ctx, 0, 0, 384, height, color, routes);
  return c;
}

// ---- summary card (the same canvas is shown and downloaded) ----------------------------------------------------------------------------
function summaryCanvas() {
  const c = el("canvas");
  c.width = 1080; c.height = 1500;
  const ctx = c.getContext("2d");
  const font = (px, weight = 400) => `${weight} ${px}px 'Segoe UI', system-ui, sans-serif`;
  function text(value, x, y, px, weight, color, max = 940, align = "left") {
    ctx.fillStyle = color; ctx.textAlign = align;
    let size = px;
    do { ctx.font = font(size, weight); size -= 2; } while (ctx.measureText(value).width > max && size > 18);
    ctx.fillText(value, x, y);
  }
  ctx.fillStyle = INK; ctx.fillRect(0, 0, 1080, 1500);
  text(`My ${W.year} on VATSIM`, 70, 130, 68, 800, TEXT);
  text(`CID ${W.cid}` + (W.soFar ? ", year so far" : ""), 70, 182, 32, 400, MUTED);
  const controller = !W.flights;
  if (!controller) drawMap(ctx, 70, 220, 940, 460, CYAN);
  const top = controller ? 360 : 800;
  const atcHours = hoursOf(W.atc.minutes);
  const heads = controller
    ? [[atcHours, "hours on position", VIOLET], [num(W.atc.sessions), "sessions", TEXT]]
    : [[num(W.flights), W.flights === 1 ? "flight" : "flights", CYAN], [hoursOf(W.minutes), "hours as a pilot", EMERALD], [num(W.nm), "nautical miles", AMBER]];
  heads.forEach(([value, label, color], i) => {
    text(value, 70 + i * 320, top, 92, 800, color, 290);
    text(label, 70 + i * 320, top + 46, 30, 400, MUTED, 290);
  });
  const rows = [];
  if (W.topAirports[0]) rows.push(["Home base", `${W.topAirports[0].icao}  ${W.topAirports[0].name}`]);
  if (W.aircraft[0]) rows.push(["Aircraft", W.aircraft[0].name || W.aircraft[0].code]);
  if (W.airlines[0]) rows.push(["Callsign", W.airlines[0].name || W.airlines[0].code]);
  if (W.longest) rows.push(["Longest flight", `${W.longest.dep} to ${W.longest.arr}, ${num(W.longest.nm)} NM`]);
  if (W.atc.sessions) rows.push(["Controlling", `${atcHours} hours` + (W.atc.positions[0] ? `, mostly ${W.atc.positions[0].callsign}` : "")]);
  rows.forEach(([label, value], i) => {
    const y = top + 130 + i * 76;
    ctx.fillStyle = LINE; ctx.fillRect(70, y - 48, 940, 2);
    text(label, 70, y, 30, 400, MUTED);
    text(value, 1010, y, 34, 600, TEXT, 660, "right");
  });
  text(W.type.title, 70, 1415, 54, 800, ROSE, 620);
  text("VatScoreRadar", 1010, 1415, 30, 600, MUTED, 300, "right");
  c.setAttribute("role", "img");
  c.setAttribute("aria-label", `${W.year} summary: ${heads.map(h => `${h[0]} ${h[1]}`).join(", ")}. ${rows.map(r => r.join(": ")).join(". ")}. ${W.type.title}.`);
  return c;
}

function saveCard(canvas) {
  canvas.toBlob(blob => {
    const a = el("a");
    a.href = URL.createObjectURL(blob);
    a.download = `vatscore-${W.year}-${W.cid}.png`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
  }, "image/png");
}

// ---- slides ----------------------------------------------------------------------------------------------------------------------
function compareText() {
  if (!W.before || !W.before.minutes || !W.minutes) return "";
  const when = W.soFar || W.until ? `the same part of ${W.year - 1}` : String(W.year - 1);
  const change = Math.round((W.minutes / W.before.minutes - 1) * 100);
  if (Math.abs(change) < 3) return ` About the same as ${when}.`;
  return change > 100 ? ` That is ${(W.minutes / W.before.minutes).toFixed(1)} times ${when}.` : ` That is ${Math.abs(change)}% ${change > 0 ? "more" : "less"} than ${when}.`;
}

const slides = [];
const add = (color, build, cls = "") => slides.push({ color, build, cls });

add(CYAN, () => [lead(`CID ${W.cid}, this was your`), big(String(W.year)), unit("on VATSIM"),
  note(W.soFar ? "The year is not over yet, so this is the story so far." : W.until ? `Every flight and every session up to ${W.until}.` : "Every flight and every session, January to December.")], "center");
if (W.flights && !W.minutes) {
  add(EMERALD, () => [lead("You logged"), counter(W.flights), unit(W.flights === 1 ? "flight" : "flights")], "center");
} else if (W.flights) {
  add(EMERALD, () => [lead("You spent"), counter(W.minutes, hoursOf), unit("hours as a pilot"),
    note(`Across ${plural(W.flights, "flight")}.${compareText()}`)], "center");
}
if (W.completed) {
  add(AMBER, () => [lead("You covered"), counterMid(W.nm), unit("nautical miles"),
    note(W.laps >= 1 ? `That is ${W.laps.toFixed(1)} times around the Earth.` : `That is ${Math.max(1, Math.round(W.laps * 100))}% of the way around the Earth.`),
    el("div", "fill", mapCanvas(AMBER, 280))]);
}
if (W.topAirports.length) {
  add(CYAN, () => [lead(`You used ${plural(W.airports, "airport")} in ${W.countries} ${W.countries === 1 ? "country" : "countries"}, but kept coming back to`),
    big(W.topAirports[0].icao), unit(W.topAirports[0].name),
    el("div", "fill", ranking(W.topAirports, a => a.icao, a => a.name, a => a.n, a => num(a.n)), note("Takeoffs and landings"))]);
}
if (W.routes.length && W.routes[0].n >= 3) {
  const r = W.routes[0];
  add(VIOLET, () => [lead("One route you knew by heart"), big(`${r.dep} ${r.arr}`, "mid"), unit(`${num(r.n)} times`),
    el("div", "fill", mapCanvas(VIOLET, 320, [r]))]);
}
if (W.aircraft.length) {
  add(EMERALD, () => [lead(W.aircraftTypes === 1 ? "You stayed loyal to one aircraft" : `You flew ${W.aircraftTypes} aircraft types. Your favourite was the`),
    big(W.aircraft[0].code), unit(W.aircraft[0].name),
    el("div", "fill", ranking(W.aircraft, a => a.code, a => a.name, a => a.n, a => plural(a.n, "flight")))]);
}
if (W.airlines.length) {
  add(ROSE, () => [lead("The callsign you wore most"), big(W.airlines[0].name || W.airlines[0].code, "small"), unit(plural(W.airlines[0].n, "flight")),
    el("div", "fill", ranking(W.airlines, a => a.code, a => a.name, a => a.n, a => num(a.n)))]);
}
if (W.longest) {
  const f = W.longest;
  add(AMBER, () => [lead(`Your longest haul, on ${dateText(f.date)}`), big(`${f.dep} ${f.arr}`, "mid"), unit(`${num(f.nm)} NM`),
    note([f.minutes ? `${duration(f.minutes)} in the air` : "", f.ac ? `in the ${f.ac}` : ""].filter(Boolean).join(" ")),
    el("div", "fill", mapCanvas(AMBER, 270, [f]))]);
}
if (W.flights >= 3) {
  add(CYAN, () => {
    const max = Math.max(...W.months), best = W.months.indexOf(max);
    const bars = el("div", "months", ...W.months.map((n, i) => {
      const bar = el("i");
      bar.style.height = `${n / max * 145}px`;
      return el("div", i === best ? "max" : "", n ? String(n) : "", bar, MONTHS[i][0]);
    }));
    const hour = W.hours.indexOf(Math.max(...W.hours));
    const facts = [`Your favourite departure hour was ${String(hour).padStart(2, "0")}00Z.`];
    if (W.busiestDay.n > 1) facts.unshift(`Your busiest day was ${dateText(W.busiestDay.date)}, with ${W.busiestDay.n} flights.`);
    if (W.streak > 1) facts.push(`Your longest streak was ${W.streak} days in a row.`);
    return [lead("You were busiest in"), big(MONTHS[best], "mid"), unit(plural(max, "flight")), note(facts.join(" ")), el("div", "fill", bars)];
  });
}
if (W.atc.sessions) {
  add(VIOLET, () => [lead(W.flights ? "You also looked after everyone else for" : "You looked after everyone else for"), counter(W.atc.minutes, hoursOf), unit("hours on position"),
    note(`In ${plural(W.atc.sessions, "controller session")}.`),
    el("div", "fill", ranking(W.atc.positions, p => p.callsign, () => "", p => p.minutes, p => duration(p.minutes)))]);
}
add(ROSE, () => [lead("Which makes you"), big(W.type.title, "mid"), el("p", "lead reason", W.type.reason)], "center");
add(CYAN, () => {
  const canvas = summaryCanvas();
  const save = el("button", "main", "Save image"), again = el("button", "", "Play again");
  save.onclick = () => { tell("poster"); saveCard(canvas); };
  again.onclick = () => { tell("again"); show(0); };
  return [canvas, el("div", "actions", save, again)];
}, "card");

function counterMid(value) { const node = counter(value); node.classList.add("mid"); return node; }

// ---- player ------------------------------------------------------------------------------------------------------------------------
const bars = slides.map(() => el("div", "bar", el("i")));
const prev = el("button", "nav prev"), next = el("button", "nav next"), pause = el("button");
prev.setAttribute("aria-label", "Previous"); next.setAttribute("aria-label", "Next");
story.style.setProperty("--dur", SLIDE_MS + "ms");
story.append(el("div", "bars", ...bars), el("div", "top", el("span", "", `${W.year} on VATSIM`), pause), prev, next);
let index = 0, slide = null, paused = still;

function setPaused(value) {
  paused = value;
  story.classList.toggle("paused", paused);
  pause.textContent = paused ? "▶" : "❚❚";
  pause.setAttribute("aria-label", paused ? "Play" : "Pause");
}
function show(i) {
  index = Math.max(0, Math.min(slides.length - 1, i));
  const s = slides[index], last = index === slides.length - 1;
  if (slide) slide.remove();
  story.style.setProperty("--accent", s.color);
  slide = el("section", "slide " + s.cls, ...s.build());
  story.append(slide);
  bars.forEach((b, k) => { b.className = "bar" + (k < index || (last && k === index) ? " done" : ""); });
  void story.offsetWidth;  // restarts the progress animation when the same slide is shown again
  if (!last) bars[index].classList.add("on");
  prev.hidden = index === 0;
  next.hidden = last;
  pause.hidden = last;
  if (last) tell("finish");
}
// the progress bar is the clock: when its animation ends the next slide comes, so pausing the bar pauses the story
story.addEventListener("animationend", e => { if (e.animationName === "fill") show(index + 1); });
prev.onclick = () => show(index - 1);
next.onclick = () => show(index + 1);
pause.onclick = () => setPaused(!paused);
story.addEventListener("keydown", e => {
  if (e.key === "ArrowRight") show(index + 1);
  else if (e.key === "ArrowLeft") show(index - 1);
  else if (e.key === " " && e.target === story) { e.preventDefault(); setPaused(!paused); }
});
document.addEventListener("visibilitychange", () => { if (document.hidden && index < slides.length - 1) setPaused(true); });
setPaused(paused);
show(0);
