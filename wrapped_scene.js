// The take-off as the camera on the nose sees it. The airport comes from airport_scene.py (metres, x to the right, z down the runway), the sky from
// a photograph that fits the hour. Needs three.js, which the story loads on its own; without it the story falls back to a drawn runway.
window.buildFS = async function (THREE, canvas, D, A, time) {
  // one set of light per time of day: photograph tint, exposure, haze, sky light, sun, how strong the lamps, windows, floodlights and landing lights are
  const LIGHT = {
    dawn: { tint: 0xd2cdd0, exposure: 1.0, haze: 0x8d8790, hemi: [0xc3cbe0, 0x4a443c, 2.1], sun: [0xffc594, 1.3, .16], env: 1, lamp: .8, win: .75, pool: .28, spot: 120, at: 90, u: 0.5375 },
    day: { tint: 0xffffff, exposure: .92, haze: 0xb4c2d0, hemi: [0xd6e5f7, 0x7d7768, 2.6], sun: [0xfff1da, 2.6, .8], env: 1, lamp: .3, win: .07, pool: 0, spot: 0, at: 180, u: 0.6069 },
    dusk: { tint: 0x9d93a6, exposure: 1.08, haze: 0x57484f, hemi: [0xa79bc0, 0x3a322c, 1.7], sun: [0xff9a62, .7, .17], env: 1, lamp: 1, win: 1, pool: .5, spot: 200, at: 270, u: 0.6792 },
    night: { tint: 0x56618c, exposure: 1.1, haze: 0x0d1019, hemi: [0x46527a, 0x14120f, .62], sun: [0x9fb2dc, .16, .6], env: .3, lamp: 1.1, win: 1.1, pool: .85, spot: 330, at: 135, u: 0.6181 },
  }, T = LIGHT[time] || LIGHT.dusk, side = D.side || 1;
  // where the sun stands from our seat; it is kept inside the picture, because the sky is the best part of it
  let rel = ((T.at - (D.hdg || 0) + 540) % 360 - 180) * Math.PI / 180; rel = Math.max(-.85, Math.min(.85, rel));
  const R = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
  R.toneMapping = THREE.ACESFilmicToneMapping; R.toneMappingExposure = T.exposure; R.autoClear = false;
  const sc = new THREE.Scene(), cam = new THREE.PerspectiveCamera(58, 1, 1, 16000);
  const CZ = (D.start || 0) + 1000;
  const V3 = THREE.Vector3, BG = THREE.BufferGeometry, FA = THREE.Float32BufferAttribute;
  const rnd = (k => () => (k = k * 16807 % 2147483647) / 2147483647)(4711);
  const P = (x, z, y = 0) => [x, y, -z];  // map metres (x right, z down the runway) to three.js
  const breathe = () => new Promise(q => setTimeout(q, 12));
  const load = async (u, srgb, rep) => {
    const i = new Image(); i.src = u; await i.decode(); const t = new THREE.Texture(i);
    if (srgb) t.colorSpace = THREE.SRGBColorSpace;
    if (rep) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = Math.min(12, R.capabilities.getMaxAnisotropy()); }
    t.needsUpdate = true; return t;
  };
  const cv = (w, h, f) => { const c = document.createElement('canvas'); c.width = w; c.height = h; f(c.getContext('2d'), w, h); const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t; };
  const mesh = (pos, uv, mat, order = 0) => { const g = new BG(); g.setAttribute('position', new FA(pos, 3)); if (uv) g.setAttribute('uv', new FA(uv, 2)); g.computeVertexNormals(); const m = new THREE.Mesh(g, mat); m.renderOrder = order; m.frustumCulled = false; sc.add(m); return m; };

  // ------------------------------------------------------------ sky and light come from one photograph
  const sky = await load(A.sky, true), env = await load(A.env, true), SUN = -4.9376 + 2 * Math.PI * T.u - rel;
  const dome = new THREE.Mesh(new THREE.SphereGeometry(12000, 72, 30, 0, Math.PI * 2, 0, Math.PI * 1060 / 2048), new THREE.MeshBasicMaterial({ map: sky, side: THREE.BackSide, fog: false, depthWrite: false, depthTest: false, color: T.tint }));
  dome.scale.x = -1; dome.renderOrder = -20; dome.rotation.y = SUN; sc.add(dome);
  const es = new THREE.Scene(), ed = new THREE.Mesh(new THREE.SphereGeometry(50, 48, 24), new THREE.MeshBasicMaterial({ map: env, side: THREE.BackSide, color: new THREE.Color(T.env, T.env, T.env) }));
  ed.scale.x = -1; ed.rotation.y = SUN; es.add(ed);
  const envRT = new THREE.PMREMGenerator(R).fromScene(es, 0, .1, 100).texture; sc.environment = envRT;
  sc.fog = new THREE.FogExp2(T.haze, .000125);
  await breathe();

  // ------------------------------------------------------------ ground: flat layers painted in order, so nothing flickers
  const asp = await load(A.asp, true, true), aspn = await load(A.aspn, false, true), aspr = await load(A.aspr, false, true), gra = await load(A.gra, true, true), con = await load(A.con, true, true);
  const flat = { depthTest: false, depthWrite: false };
  const ground = o => {
    const m = o.matt ? new THREE.MeshLambertMaterial({ ...flat, side: 2, map: o.map, color: o.color }) : new THREE.MeshStandardMaterial({ ...flat, side: 2, envMapIntensity: .75, ...o });
    // larger samples of the same photograph hide the tiling
    m.onBeforeCompile = s => { s.fragmentShader = s.fragmentShader.replace('#include <map_fragment>', 'vec4 t1=texture2D(map,vMapUv),t2=texture2D(map,vMapUv*.11+.37),t3=texture2D(map,vMapUv*.013);diffuseColor*=vec4(t1.rgb*(.45+dot(t2.rgb,vec3(.33))*1.35)*(.62+dot(t3.rgb,vec3(.33))),1.);'); };
    return m;
  };
  const mG = ground({ map: gra, color: 0x7d8a58, matt: 1 }), mC = ground({ map: con, color: 0xa39f9c, matt: 1 });
  const mT = ground({ map: asp, color: time == 'day' || time == 'dawn' ? 0xd8d6d2 : 0x9a9896, matt: 1 }), mR = ground({ map: asp, normalMap: aspn, roughnessMap: aspr, color: 0x77767a, roughness: .84 });
  const quad = (x1, x2, z1, z2, s) => [[...P(x1, z1), ...P(x2, z1), ...P(x2, z2), ...P(x1, z1), ...P(x2, z2), ...P(x1, z2)], [x1 / s, z1 / s, x2 / s, z1 / s, x2 / s, z2 / s, x1 / s, z1 / s, x2 / s, z2 / s, x1 / s, z2 / s]];
  const UNIT = [0, 0, 1, 0, 1, 1, 0, 0, 1, 1, 0, 1];
  const tri = (f, s, out, uv, y = 0) => {
    const c = []; for (let i = 0; i < f.length; i += 2) c.push(new THREE.Vector2(f[i], f[i + 1]));
    if (c.length > 2 && c[0].distanceTo(c[c.length - 1]) < .5) c.pop(); if (c.length < 3) return;
    for (const t of THREE.ShapeUtils.triangulateShape(c, [])) { const [a, b, d] = t.map(i => c[i]), cw = (b.x - a.x) * (d.y - a.y) - (b.y - a.y) * (d.x - a.x) < 0; for (const v of cw ? [a, d, b] : [a, b, d]) { out.push(...P(v.x, v.y, y)); uv.push(v.x / s, v.y / s); } }
  };
  const ribbon = (f, w, s, out, uv) => {
    const n = f.length / 2, L = [];
    for (let i = 0; i < n; i++) { const a = Math.max(0, i - 1), b = Math.min(n - 1, i + 1); let dx = f[b * 2] - f[a * 2], dz = f[b * 2 + 1] - f[a * 2 + 1]; const l = Math.hypot(dx, dz) || 1; dx *= w / 2 / l; dz *= w / 2 / l; L.push([f[i * 2] - dz, f[i * 2 + 1] + dx, f[i * 2] + dz, f[i * 2 + 1] - dx]); }
    for (let i = 0; i < n - 1; i++) { const [a, b, c, d] = L[i], [e, k, g, h] = L[i + 1]; for (const [x, z] of [[a, b], [c, d], [g, h], [a, b], [g, h], [e, k]]) { out.push(...P(x, z)); uv.push(x / s, z / s); } }
  };
  const layer = (mat, order, fill) => { const p = [], u = []; fill(p, u); if (p.length) mesh(p, u, mat, order); };
  const put = (p, u, q) => { for (const v of q[0]) p.push(v); for (const v of q[1]) u.push(v); };
  layer(mG, -19, (p, u) => put(p, u, quad(-11000, 11000, -9000, 13000, 9)));
  layer(new THREE.MeshStandardMaterial({ ...flat, color: 0x141c26, roughness: .2, side: 2 }), -18, (p, u) => D.wa.forEach(a => tri(a, 9, p, u)));
  layer(mC, -17, (p, u) => D.ap.forEach(a => tri(a, 7, p, u)));
  layer(mT, -16, (p, u) => { D.tx.forEach(a => ribbon(a, 25, 6, p, u)); D.rw.forEach(a => ribbon(a.slice(1), a[0] + 14, 6, p, u)); });
  layer(mT, -15, (p, u) => put(p, u, quad(-D.w / 2 - 7.5, D.w / 2 + 7.5, -70, D.len + 70, 6)));
  layer(mR, -14, (p, u) => put(p, u, quad(-D.w / 2, D.w / 2, -2, D.len + 2, 5)));
  await breathe();
  // rubber, paint, number
  const rub = cv(256, 512, (g, w, h) => { for (let i = 0; i < 420; i++) { const x = w / 2 + (rnd() < .5 ? -1 : 1) * w * .115 + (rnd() + rnd() + rnd() - 1.5) * w * .12, a = rnd() * h * .75, l = h * (.08 + rnd() * .3), q = g.createLinearGradient(0, a, 0, a + l); q.addColorStop(0, '#0000'); q.addColorStop(.4, '#0000001c'); q.addColorStop(1, '#0000'); g.fillStyle = q; g.fillRect(x, a, 1 + rnd() * 3, l); } });
  mesh(quad(-D.w / 2, D.w / 2, 120, 1000, 1)[0], UNIT, new THREE.MeshStandardMaterial({ ...flat, map: rub, color: 0, transparent: true, roughness: .55 }), -13);
  const paint = new THREE.MeshStandardMaterial({ ...flat, map: asp, roughness: .62, transparent: true, opacity: .86 });
  paint.onBeforeCompile = s => { s.fragmentShader = s.fragmentShader.replace('#include <map_fragment>', 'float l=dot(texture2D(map,vMapUv).rgb,vec3(.33));diffuseColor.rgb=vec3(.80,.79,.76)*(.72+l*.7);diffuseColor.a*=smoothstep(.05,.24,l);'); };
  layer(paint, -12, (p, u) => {
    const bar = (s, a, w, z1, z2) => put(p, u, s > 0 ? quad(a, a + w, z1, z2, 4) : quad(-a - w, -a, z1, z2, 4));
    for (const s of [-1, 1]) {
      for (let i = 0; 3.45 + i * 3.45 < D.w / 2 - 1; i++) bar(s, 1.7 + i * 3.45, 1.75, 6, 36);
      bar(s, D.w / 2 - 1.3, .9, 0, D.len); if (D.len > 1400) bar(s, D.w > 40 ? 9 : 5, D.w > 40 ? 7 : 4, 400, 455);
      if (D.w >= 40) for (const [z, n] of [[150, 3], [300, 2], [600, 2], [750, 1], [900, 1]]) for (let i = 0; i < n; i++) bar(s, 9 + i * 3.3, 2.2, z, z + 22.5);
    }
    for (let z = 92; z < D.len - 70; z += 50) put(p, u, quad(-.45, .45, z, z + 30, 4));
  });
  const num = cv(256, 256, g => { g.font = '700 250px Arial Narrow,Arial'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = '#d8d6ce'; const n = D.name || '36', k = n.length > 2; g.setTransform(.72, 0, 0, k ? .56 : 1.1, 36, 0); g.fillText(n.slice(0, 2), 128, k ? 124 : 124); if (k) g.fillText(n[2], 128, 350); });
  mesh(quad(-7.5, 7.5, 47, 62, 1)[0], UNIT, new THREE.MeshStandardMaterial({ ...flat, map: num, transparent: true, opacity: .86, roughness: .62 }), -12);
  layer(new THREE.MeshStandardMaterial({ ...flat, color: 0x8a6f28, roughness: .7, side: 2 }), -15.5, (p, u) => D.tx.forEach(a => ribbon(a, .5, 4, p, u)));
  await breathe();

  // ------------------------------------------------------------ lamps: every lamp is one point, and the tarmac mirrors it
  const LP = [], LC = [], LS = [], lamp = (x, z, y, c, s) => { LP.push(x, y, -z); LC.push(...c); LS.push(s); };
  const WH = [1, .9, .74], YE = [1, .68, .25], RE = [1, .12, .07], GR = [.2, 1, .5], BL = [.16, .34, 1], SO = [1, .62, .28], CO = [.82, .92, 1];
  for (let z = 0; z <= D.len; z += 60) for (const s of [-1, 1]) lamp(s * (D.w / 2 + 2), z, .35, z > D.len - 600 ? YE : WH, 1.5);
  for (let z = 15, j = 0; z < D.len; z += 15, j++) { const l = D.len - z; lamp(0, z, .05, l < 300 || (l < 900 && j % 2) ? RE : WH, .5); }
  if (D.w >= 40) for (let z = 30; z <= 900; z += 30) for (const s of [-1, 1]) for (const x of [9, 10.5, 12]) lamp(s * x, z, .05, WH, .45);
  for (let x = -24; x <= 24; x += 3) lamp(x, D.len + 2, .3, RE, 1.2);
  for (let i = 0; i < 4; i++) lamp(-(38 + i * 9), 400, .6, i < 2 ? WH : RE, 2.6);
  for (let k = 1; k <= 30; k++) for (let x = -2; x <= 2; x++) lamp(x * 1.1, D.len + k * 30, .5, WH, .9);
  const along = (a, step, f) => { for (let i = 0; i + 3 < a.length; i += 2) { const dx = a[i + 2] - a[i], dz = a[i + 3] - a[i + 1], l = Math.hypot(dx, dz); for (let d = step * .3; d < l; d += step) f(a[i] + dx * d / l, a[i + 1] + dz * d / l, dx / l, dz / l); } };
  for (const a of D.tx) along(a, 48, (x, z, ux, uz) => { if (Math.hypot(x, z - CZ) < 2300) for (const s of [-13.5, 13.5]) { const X = x - uz * s, Z = z + ux * s; if (Math.abs(X) > D.w / 2 + 9) lamp(X, Z, .35, BL, .75); } });
  // floodlight masts around the aprons, with the pools of light they throw
  const masts = [], PO = [], PU = [];
  for (const a of D.ap) along(a, 95, (x, z) => {
    if (Math.hypot(x, z - CZ) > 2600 || Math.abs(x) < 150 || masts.some(m => Math.hypot(m[0] - x, m[1] - z) < 85)) return;
    masts.push([x, z]); const c = rnd() < .6 ? CO : WH; for (const o of [-1.6, 0, 1.6]) lamp(x + o, z, 26, c, 3.4);
    PO.push(...quad(x - 62, x + 62, z - 62, z + 62, 1)[0]); PU.push(...UNIT);
  });
  // the city lies behind and to the sides, a few ships are out at sea
  for (let i = 0; i < (time == 'day' ? 0 : 1500); i++) { const a = Math.PI * 2 * rnd(), r = 3600 + rnd() * 5200; lamp(Math.sin(a) * r, Math.cos(a) * r + CZ, 4 + rnd() * rnd() * 95, rnd() < .62 ? SO : rnd() < .7 ? WH : CO, 1.6 + rnd() * 2.4); }
  

  // ------------------------------------------------------------ buildings
  const face = f => { const t = cv(1024, 512, f); t.wrapS = t.wrapT = THREE.RepeatWrapping; return t; };
  const FT = {
    terminal: face((g, w, h) => {
      g.fillStyle = '#0b0d12'; g.fillRect(0, 0, w, h);
      for (let y = 0; y < h; y += 128) {
        for (let x = 0; x < w; x += 32) { const v = .55 + rnd() * .45, q = g.createLinearGradient(0, y + 8, 0, y + 118); q.addColorStop(0, `rgba(255,${214 + rnd() * 20 | 0},${150 + rnd() * 40 | 0},${v})`); q.addColorStop(1, `rgba(214,150,84,${v * .55})`); g.fillStyle = q; g.fillRect(x + 2, y + 10, 28, 108); }
        for (let k = 0; k < 26; k++) { g.fillStyle = `rgba(30,22,18,${.25 + rnd() * .4})`; g.fillRect(rnd() * w, y + 78 + rnd() * 18, 4 + rnd() * 26, 40); }
        g.fillStyle = 'rgba(255,246,220,.9)'; for (let k = 0; k < 16; k++) g.fillRect(rnd() * w, y + 16, 10 + rnd() * 20, 3);
        g.fillStyle = '#0b0d12'; g.fillRect(0, y + 118, w, 10);
      }
    }),
    office: face((g, w, h) => { g.fillStyle = '#16171b'; g.fillRect(0, 0, w, h); for (let y = 0; y < 8; y++) for (let x = 0; x < 24; x++) { g.fillStyle = rnd() < .36 ? (rnd() < .7 ? `rgba(255,206,140,${.5 + rnd() * .5})` : `rgba(205,226,255,${.5 + rnd() * .4})`) : '#23272f'; g.fillRect(x * 42.6 + 6, y * 64 + 16, 30, 32); } }),
    hall: face((g, w, h) => { for (let x = 0; x < w; x += 10) { g.fillStyle = x % 20 ? '#26282d' : '#202226'; g.fillRect(x, 0, 10, h); } for (let k = 0; k < 7; k++) { g.fillStyle = `rgba(255,196,120,${.45 + rnd() * .5})`; g.fillRect(k * 146 + 30, h - 120, 84, 104); } g.fillStyle = 'rgba(255,236,200,.95)'; for (let k = 0; k < 9; k++) g.fillRect(k * 114 + 40, h - 160, 14, 8); }),
  };
  const SZ = { terminal: [96, 36], office: [60, 28], hall: [130, 20] }, W = { terminal: [[], []], office: [[], []], hall: [[], []] }, RF = [], RU = [];
  for (const [kind, h, f] of D.b) {
    const k = kind == 'terminal' || kind == 'tower' ? 'terminal' : kind == 'office' ? 'office' : 'hall', y0 = kind == 'roof' ? h - 1.6 : 0, [w, u] = W[k], [sx, sy] = SZ[k];
    let area = 0, run = 0; for (let i = 0; i + 3 < f.length; i += 2) area += f[i] * f[i + 3] - f[i + 2] * f[i + 1];
    for (let i = 0; i + 3 < f.length; i += 2) {
      let a = [f[i], f[i + 1]], b = [f[i + 2], f[i + 3]]; const l = Math.hypot(b[0] - a[0], b[1] - a[1]); if (area > 0) [a, b] = [b, a];
      const u0 = run / sx, u1 = (run + l) / sx, v0 = y0 / sy, v1 = h / sy; run += l;
      w.push(...P(...a, y0), ...P(...a, h), ...P(...b, h), ...P(...a, y0), ...P(...b, h), ...P(...b, y0)); u.push(u0, v0, u0, v1, u1, v1, u0, v0, u1, v1, u1, v0);
    }
    tri(f, 20, RF, RU, h);
    if (kind == 'tower') { for (let a = 0; a < 14; a++) lamp(f[0] + Math.cos(a * .45) * 9, f[1] + Math.sin(a * .45) * 9, h - 5, WH, 2.6); lamp(f[0], f[1], h + 6, RE, 6); }
    if (kind == 'terminal') for (let i = 0; i + 3 < f.length; i += 2) if (rnd() < .5) lamp(f[i], f[i + 1], h + 1, WH, 1.5);
  }
  for (const k in W) mesh(W[k][0], W[k][1], new THREE.MeshStandardMaterial({ map: FT[k], emissiveMap: FT[k], emissive: 0xffffff, emissiveIntensity: { terminal: 2.3, office: 1.5, hall: 1.1 }[k] * T.win, roughness: k == 'terminal' ? .2 : .75, metalness: k == 'terminal' ? .35 : 0, side: 2, envMapIntensity: .6 }));
  mesh(RF, RU, new THREE.MeshStandardMaterial({ color: 0x3b3c42, roughness: .85, side: 2, envMapIntensity: .5 }));
  { const g = []; for (const [x, z] of masts) for (const [a, b] of [[.25, 0], [0, .25]]) g.push(...P(x - a, z - b), ...P(x + a, z + b), ...P(x + a, z + b, 26), ...P(x - a, z - b), ...P(x + a, z + b, 26), ...P(x - a, z - b, 26)); mesh(g, null, new THREE.MeshStandardMaterial({ color: 0x44464c, side: 2 })); }
  const rad = cv(128, 128, g => { const q = g.createRadialGradient(64, 64, 2, 64, 64, 64); q.addColorStop(0, 'rgba(255,236,205,.62)'); q.addColorStop(.35, 'rgba(255,228,190,.25)'); q.addColorStop(1, 'rgba(255,220,180,0)'); g.fillStyle = q; g.fillRect(0, 0, 128, 128); });
  mesh(PO, PU, new THREE.MeshBasicMaterial({ ...flat, map: rad, transparent: true, blending: THREE.AdditiveBlending, opacity: T.pool }), -11);
  await breathe();

  // ------------------------------------------------------------ airliners on the real stands
  const tf = new THREE.Matrix4();
  const join = list => { const p = [], n = []; for (const g0 of list) { const g = g0.index ? g0.toNonIndexed() : g0; if (!g0.smooth) g.computeVertexNormals(); for (const v of g.attributes.position.array) p.push(v); for (const v of g.attributes.normal.array) n.push(v); } const g = new BG(); g.setAttribute('position', new FA(p, 3)); g.setAttribute('normal', new FA(n, 3)); return g; };
  const slab = (pts, t) => new THREE.ExtrudeGeometry(new THREE.Shape(pts.map(q => new THREE.Vector2(...q))), { depth: t, bevelEnabled: true, bevelSize: .06, bevelThickness: .06, bevelSegments: 1 });
  const fus = new THREE.LatheGeometry([[0, 0], [.55, .35], [1.05, 1.1], [1.5, 2.3], [1.82, 4], [1.98, 6.2], [2, 9], [2, 25], [1.9, 28], [1.5, 32], [.95, 35.5], [.35, 37.8], [0, 38]].map(([r, y]) => new THREE.Vector2(r, -y)), 28);
  fus.rotateX(Math.PI / 2); fus.computeVertexNormals(); fus.translate(0, 3.7, 19); fus.smooth = true;  // nose at +19, tail at -19
  const wing = s => { const g = slab([[0, 4.5], [s * 5.6, 1.4], [s * 17, -5.6], [s * 17.2, -7.2], [s * 6, -3.2], [0, -3.4]], .42); g.rotateX(Math.PI / 2); const a = g.attributes.position; for (let i = 0; i < a.count; i++) a.setY(i, a.getY(i) + Math.abs(a.getX(i)) * .085 + 2.9); return g; };
  const stab = s => { const g = slab([[0, -13.4], [s * 6.2, -17.2], [s * 6.2, -18.5], [0, -17.6]], .25); g.rotateX(Math.PI / 2); g.translate(0, 4.6, 0); return g; };
  const eng = s => { const g = new THREE.CylinderGeometry(1.15, .8, 4.4, 20, 1); g.rotateX(Math.PI / 2); g.translate(s * 5.8, 2, 3.6); return g; };
  const gear = [[0, 14], [-3.6, -.6], [3.6, -.6]].map(([x, z]) => { const g = new THREE.BoxGeometry(.7, 2.2, 1.1); g.translate(x, 1.1, z); return g; });
  const fin = slab([[-11.8, 5.3], [-16.6, 11.6], [-18.6, 11.6], [-17.8, 5]], .3); fin.rotateY(-Math.PI / 2); fin.translate(.15, 0, 0);
  const wt = cv(512, 16, g => { for (let i = 0; i < 46; i++) { g.fillStyle = rnd() < .8 ? '#ffe2ae' : '#3a3a40'; g.fillRect(i * 11 + 3, 3, 5, 9); } });
  const wg = new BG(); { const p = [], u = []; for (const s of [-2.02, 2.02]) { p.push(s, 4.1, 12.5, s, 4.1, -9, s, 4.55, -9, s, 4.1, 12.5, s, 4.55, -9, s, 4.55, 12.5); u.push(...UNIT); } wg.setAttribute('position', new FA(p, 3)); wg.setAttribute('uv', new FA(u, 2)); }
  const kept = []; for (const s of D.st) if (kept.length < 190 && Math.hypot(s[2], s[3] - CZ - 300) < 2100 && Math.abs(s[2]) > 120 && rnd() < .8 && !kept.some(k => Math.hypot(k[2] - s[2], k[3] - s[3]) < 41)) kept.push(s);
  const N = kept.length + 2, im = (g, m) => { const q = new THREE.InstancedMesh(g, m, N); q.frustumCulled = false; sc.add(q); return q; }, std = o => new THREE.MeshStandardMaterial({ roughness: .34, metalness: .05, envMapIntensity: .85, side: 2, ...o });
  const I = [im(join([fus]), std({ color: 0xe9e9ec })), im(join([wing(1), wing(-1), stab(1), stab(-1), eng(1), eng(-1)]), std({ color: 0xa9adb5, metalness: .3 })), im(join(gear), std({ color: 0x17181b, roughness: .9 })), im(join([fin]), std({ color: 0xffffff })), im(wg, new THREE.MeshBasicMaterial({ map: wt, transparent: true, side: 2, opacity: .95 }))];
  const FIN = [0xb3122a, 0xb3122a, 0xb3122a, 0x10264f, 0x0c5aa0, 0xe8e8ea, 0xd9731a, 0x15603f].map(c => new THREE.Color(c));
  const place = (i, x, z, h) => { tf.makeRotationY(Math.PI - h); tf.setPosition(x, 0, -z); for (const q of I) { q.setMatrixAt(i, tf); q.instanceMatrix.needsUpdate = true; } };
  kept.forEach((s, i) => { const h = Math.atan2(s[2] - s[0], s[3] - s[1]); place(i, s[2] - Math.sin(h) * 19, s[3] - Math.cos(h) * 19, h); I[3].setColorAt(i, FIN[i * 7 % FIN.length]); });
  I[3].setColorAt(N - 2, FIN[0]); I[3].setColorAt(N - 1, FIN[4]);
  // two of them taxi past on a taxiway beside the runway
  let way = null; for (const a of D.tx) for (let i = 0; i + 3 < a.length; i += 2) { const l = Math.abs(a[i + 3] - a[i + 1]), x = a[i]; if (Math.abs(a[i + 2] - x) < 8 && x * side > 70 && x * side < 420 && l > (way ? way.l : 80)) way = { x, l }; }
  const tx = way ? way.x : 1e5;

  // ------------------------------------------------------------ forest
  {
    const T = [], inside = (x, z, f) => { let c = false; for (let i = 0, j = f.length - 2; i < f.length; j = i, i += 2) if ((f[i + 1] > z) != (f[j + 1] > z) && x < (f[j] - f[i]) * (z - f[i + 1]) / (f[j + 1] - f[i + 1]) + f[i]) c = !c; return c; };
    for (const f of D.fo) { const X = f.filter((_, i) => !(i % 2)), Z = f.filter((_, i) => i % 2), a = Math.min(...X), b = Math.max(...X), c = Math.min(...Z), d = Math.max(...Z), n = Math.min(700, (b - a) * (d - c) / 700); for (let i = 0; i < n; i++) { const x = a + rnd() * (b - a), z = c + rnd() * (d - c); if (Math.abs(x) > 75 && inside(x, z, f)) T.push([x, z]); } }
    const g = new THREE.IcosahedronGeometry(1, 1), a = g.attributes.position; for (let i = 0; i < a.count; i++) { const k = .78 + (Math.sin(a.getX(i) * 9 + a.getY(i) * 7 + a.getZ(i) * 5) + 1) * .22; a.setXYZ(i, a.getX(i) * k, a.getY(i) * k, a.getZ(i) * k); } g.computeVertexNormals();
    const q = new THREE.InstancedMesh(g, new THREE.MeshStandardMaterial({ color: 0x2c3a22, roughness: 1, flatShading: true, envMapIntensity: .4 }), T.length), o = new THREE.Quaternion(), c = new THREE.Color(), up = new V3(0, 1, 0); q.frustumCulled = false;
    T.forEach(([x, z], i) => { const h = 4 + rnd() * 5; tf.compose(new V3(x, h * .8, -z), o.setFromAxisAngle(up, rnd() * 6), new V3(h * .72, h, h * .72)); q.setMatrixAt(i, tf); q.setColorAt(i, c.setHSL(.24 + rnd() * .06, .3, .35 + rnd() * .35)); }); sc.add(q);
  }
  await breathe();

  // ------------------------------------------------------------ lamps on the GPU
  const MV = 18, mvP = new Float32Array(MV * 3), mvC = new Float32Array(MV * 3), mvS = new Float32Array(MV);
  const lampMat = mir => new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, depthTest: !mir, blending: THREE.AdditiveBlending, uniforms: { H: { value: 800 }, K: { value: T.lamp } },
    vertexShader: `attribute vec3 c;attribute float s;varying vec3 C;uniform float H,K;void main(){vec3 p=position;${mir ? 'p.y=-p.y;' : ''}vec4 q=modelViewMatrix*vec4(p,1.);float d=-q.z,px=s*H*.95/d;C=c*K*clamp(px/2.4,.1,1.)*exp(-d*.00011)${mir ? '*.16*exp(p.y*.02)' : ''};gl_PointSize=clamp(px*${mir ? '6.,3.,150.' : '4.2,3.2,110.'});gl_Position=d<2.?vec4(2.,2.,2.,1.):projectionMatrix*q;}`,
    fragmentShader: mir ? 'varying vec3 C;void main(){vec2 q=gl_PointCoord-.5;q.x*=3.6;float d=length(q)*2.;gl_FragColor=vec4(C*exp(-d*d*4.5),1.);}'
      : 'varying vec3 C;void main(){float d=length(gl_PointCoord-.5)*2.;float k=exp(-d*d*38.)*1.5+exp(-d*d*6.)*.26*(1.-d);gl_FragColor=vec4((C+vec3(.5)*exp(-d*d*60.)*max(max(C.r,C.g),C.b))*max(0.,k),1.);}',
  });
  const pts = (p, c, s, mir, o) => { const g = new BG(); g.setAttribute('position', new THREE.BufferAttribute(p, 3)); g.setAttribute('c', new THREE.BufferAttribute(c, 3)); g.setAttribute('s', new THREE.BufferAttribute(s, 1)); const m = new THREE.Points(g, lampMat(mir)); m.frustumCulled = false; m.renderOrder = o; sc.add(m); return m; };
  const lp = new Float32Array(LP), lc = new Float32Array(LC), ls = new Float32Array(LS), PT = [pts(lp, lc, ls, true, -5), pts(lp, lc, ls, false, 30), pts(mvP, mvC, mvS, true, -5), pts(mvP, mvC, mvS, false, 31)];
  const spot = new THREE.SpotLight(0xfff1d8, 420, 420, 1.35, 1, .85); sc.add(spot, spot.target);  // landing lights
  const sun = new THREE.DirectionalLight(T.sun[0], T.sun[1]); sun.position.set(Math.sin(rel), T.sun[2], -Math.cos(rel)); sc.add(sun, new THREE.HemisphereLight(...T.hemi));

  // ------------------------------------------------------------ one frame
  const TILT = .045;
  let fr = 0, sx = 0, sy = 0, vx = 0, vy = 0, lw = 0, lh = 0, q = 1, avg = 16, bump = 0;
  function traffic(now) {
    const t = now / 1000, zs = [(D.start || 0) + 420 - t % 400 * 7, (D.start || 0) + 1150 - t % 400 * 7]; let i = 0; const L = (x, y, z, c, s) => { mvP.set(P(x, z, y), i * 3); mvC.set(c, i * 3); mvS[i++] = s; };
    zs.forEach((z, j) => { place(N - 2 + j, tx, z, Math.PI); const b = (t * 1.1 + j * .4) % 1 < .09 ? 7 : 0, sb = (t * .95 + j * .3) % 1, st = sb < .05 || (sb > .1 && sb < .14) ? 9 : 0; L(tx, 9.2, z + 2, RE, b); L(tx, 1.6, z, RE, b); L(tx - 17, 4.5, z + 6.5, GR, 1.6); L(tx + 17, 4.5, z + 6.5, RE, 1.6); L(tx - 17, 4.5, z + 7, CO, st); L(tx + 17, 4.5, z + 7, CO, st); L(tx, 2, z - 19, WH, 6); L(tx + 1, 2, z - 18.6, WH, 5); });
    for (const k of [2, 3]) for (const n of ['position', 'c', 's']) PT[k].geometry.attributes[n].needsUpdate = true;
  }
  const api = {
    info: () => R.info.render, stats: { aircraft: kept.length, lamps: LS.length, masts: masts.length, buildings: D.b.length, taxiway: tx }, get q() { return q; },
    draw(now, dt, o) {  // o: kt, dist, alt (m above the ground), pitch (degrees), power, bank and turn (radians), x
      const w = 1280, h = 720, pr = q, a = w / h;
      if (w * pr != lw || h != lh) { lw = w * pr; lh = h; R.setPixelRatio(pr); R.setSize(w, h, false); cam.aspect = a; cam.fov = 60; cam.updateProjectionMatrix(); for (const p of PT) p.material.uniforms.H.value = h * pr * (a < 1 ? .62 : .9); }
      if (dt < .2) { avg += (dt * 1000 - avg) * .03; if (avg > 34 && q > .62 && fr > 60) { q -= .12; avg = 16; fr = 0; } } fr++;
      const v = o.kt / 150, on = o.alt < .1 ? 1 : 0;
      // nose gear over the concrete joints: short knocks on top of a slow sway
      const b = Math.floor(o.dist / 7.5); if (b != bump) { bump = b; vy += (rnd() - .35) * .06 * v * on; vx += (rnd() - .5) * .03 * v * on; }
      vy += (-sy * 260 - vy * 13) * dt; vx += (-sx * 170 - vx * 10) * dt; sy += vy * dt; sx += vx * dt;
      const p = o.pitch * Math.PI / 180, y = 2.9 + o.alt + sy * 1.3, air = on ? 0 : Math.sin(now / 370) * .0016 + Math.sin(now / 610) * .0021;
      cam.position.set((o.x || 0) + sx * 1.5 + Math.sin(o.dist / 190) * .22 * v * on, y, -(o.dist + (D.start || 6))); cam.rotation.set(0, -(o.turn || 0) + sx * .5, 0, 'YXZ'); cam.rotateZ(-(o.bank || 0) + Math.sin(now / 900) * .0035 * (1 - on) + sx * .35); cam.rotateX(p * .72 - TILT + sy * .9 + air);
      dome.position.set(cam.position.x, 0, cam.position.z); spot.position.set(cam.position.x, 7 + o.alt, cam.position.z - 4); spot.target.position.set(cam.position.x * .5, 0, cam.position.z - 46); spot.intensity = T.spot * Math.max(.1, 1 - o.alt / 80);
      traffic(now);
      R.clear(); R.render(sc, cam);
    },
    dispose() { R.dispose(); R.forceContextLoss(); },
  };
  return api;
};
