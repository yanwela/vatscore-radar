// The sound of the coming soon screen. It is made in the page around the board, so that the first click anywhere on that page may start it
// (browsers allow sound only after one), and its controls sit at the bottom of that page, next to the info button.
const S = (() => {
  const W = parent, doc = W.document, KEY = 'wrappedVolume';
  let ctx = null, out = null, song = null, songGain = null, on = false, level = .55, tense = false, riser = null;
  try { const v = +W.localStorage.getItem(KEY); if (v >= 0 && v <= 100 && W.localStorage.getItem(KEY) !== null) level = v / 100; } catch (e) {}
  const gainOf = v => .9 * v * v;
  function begin() {
    if (ctx) return;
    ctx = new (W.AudioContext || W.webkitAudioContext)(); out = ctx.createGain(); out.gain.value = 0; out.connect(ctx.destination);
    song = new W.Audio(BASE + 'waiting.mp3'); song.loop = true; songGain = ctx.createGain(); songGain.gain.value = 1;
    ctx.createMediaElementSource(song).connect(songGain).connect(out);
  }
  function apply(fade) {
    if (!ctx) return;
    const t = ctx.currentTime, g = out.gain; g.cancelScheduledValues(t); g.setValueAtTime(g.value, t); g.linearRampToValueAtTime(on ? gainOf(level) : 0, t + fade);
    if (on) { ctx.resume(); song.play().catch(() => {}); } else setTimeout(() => { if (!on) song.pause(); }, fade * 1000 + 100);
    show();
  }
  function set(v) { on = v; begin(); apply(on ? 2.5 : .4); }
  // ---- the controls, in the page around the board
  const ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9.500v5h3.500L12 18.500v-13L7.500 9.500z"/><path class="w" d="M15.500 9a4.200 4.200 0 0 1 0 6M18 6.500a7.800 7.800 0 0 1 0 11"/><path class="x" d="M16 9.500l5 5M21 9.500l-5 5"/></svg>';
  let mu, vp, vo, vn, vm, sh;
  function show() {
    if (!mu) return;
    const v = on ? Math.round(level * 100) : 0;
    for (const b of [mu, vm]) b.classList.toggle('off', !on || !level);
    vm.setAttribute('aria-pressed', !on); vo.value = v; vn.textContent = v; vo.style.setProperty('--v', v + '%');
    mu.title = on ? '2 Hour Delay by HoliznaCC0' : 'Sound';
  }
  function popup(v) { vp.hidden = !v; mu.setAttribute('aria-expanded', v); }
  function mount() {
    const dock = doc.querySelector('.wr-dock');
    if (!dock || dock.querySelector('.wr-mu')) return;
    mu = doc.createElement('button'); mu.className = 'wr-mu off'; mu.setAttribute('aria-label', 'Volume'); mu.setAttribute('aria-expanded', 'false'); mu.innerHTML = ICON;
    vp = doc.createElement('div'); vp.className = 'wr-vp'; vp.hidden = true; vp.setAttribute('role', 'group'); vp.setAttribute('aria-label', 'Sound');
    vp.innerHTML = '<output></output><div class="wr-vt"><input type="range" min="0" max="100" step="1" aria-label="Volume"></div><button aria-label="Mute" aria-pressed="false">' + ICON + '</button>';
    [vn, , vm] = vp.children; vo = vp.querySelector('input');
    // a link for Discord: the address hides behind the title and brings the banner with the opening time
    sh = doc.createElement('button'); sh.className = 'wr-sh'; sh.setAttribute('aria-label', 'Copy a link to share'); sh.title = 'Share';
    sh.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 15V4M7.500 8.500 12 4l4.500 4.500"/><path d="M5 12.500V19h14v-6.500"/></svg><span class="wr-tip" role="status">Copied, paste it in Discord</span>';
    sh.onclick = async e => {
      e.stopPropagation();
      const text = `[${SHARE}](${new URL('w/soon', document.baseURI).href})`, tip = sh.querySelector('.wr-tip');
      try { await W.navigator.clipboard.writeText(text); } catch (x) { const a = doc.createElement('textarea'); a.value = text; doc.body.append(a); a.select(); doc.execCommand('copy'); a.remove(); }
      tip.classList.add('on'); clearTimeout(sh.t); sh.t = setTimeout(() => tip.classList.remove('on'), 2600);
    };
    dock.append(sh, mu, vp);
    mu.onclick = e => { e.stopPropagation(); if (!on) set(true); popup(vp.hidden); if (!vp.hidden) vo.focus({ focusVisible: false }); };
    vm.onclick = e => { e.stopPropagation(); set(!on); };
    vo.oninput = () => { level = +vo.value / 100; if (!on && level) set(true); else { on = level > 0; apply(.15); } };
    vo.onchange = () => { try { W.localStorage.setItem(KEY, Math.round(level * 100)); } catch (e) {} };
    vp.onpointerdown = e => e.stopPropagation();
    show();
  }
  // Streamlit may draw the page again: the controls are put back when they are gone
  mount(); setInterval(mount, 800);
  // Streamlit moves to another page without loading a new one, and the sound lives in the page: it has to stop when the board is gone
  function stop() {
    on = false; done = true;
    if (song) { song.pause(); song.removeAttribute('src'); song.load(); }
    if (ctx && ctx.state !== 'closed') ctx.close().catch(() => {});
    W.removeEventListener('pointerdown', first); W.removeEventListener('keydown', first);
  }
  // the stub of the boarding pass was torn: the story is coming with its own music, so this one fades away with the light (wrapped_pass.js)
  W.wrLobbyFade = sec => {
    if (done) return;
    if (!ctx || !on) { stop(); return; }
    on = false;
    const t = ctx.currentTime; out.gain.cancelScheduledValues(t); out.gain.setValueAtTime(out.gain.value, t); out.gain.linearRampToValueAtTime(0, t + sec);
    setTimeout(stop, sec * 1000 + 120);
  };
  const frame = window.frameElement, watch = W.setInterval(() => { if (!frame || !frame.isConnected) { W.clearInterval(watch); stop(); } }, 400);
  addEventListener('pagehide', stop);
  let armed = true;
  const first = e => { if (e.target.closest?.('.wr-mu,.wr-vp,.wr-sh')) return; if (armed && !on && !done) { armed = false; set(true); } if (vp && !vp.hidden && !e.target.closest?.('.wr-vp,.wr-mu')) popup(false); };
  for (const k of ['pointerdown', 'keydown']) { W.addEventListener(k, first); addEventListener(k, first); }
  W.addEventListener('keydown', e => { if (e.key === 'Escape' && vp && !vp.hidden) { popup(false); mu.focus(); } });
  doc.addEventListener('visibilitychange', () => { if (!ctx) return; if (doc.hidden) { ctx.suspend(); song.pause(); } else if (on) { ctx.resume(); song.play().catch(() => {}); } });
  // ---- what is played
  const live = () => on && ctx && ctx.state === 'running' && !doc.hidden;
  function noise(sec) { const b = ctx.createBuffer(1, ctx.sampleRate * sec | 0, ctx.sampleRate), d = b.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1; return b; }
  // a flap hitting its stop: a very short burst of noise, a little different every time
  function click(after, loud) {
    const s = ctx.createBufferSource(), f = ctx.createBiquadFilter(), g = ctx.createGain(), n = ctx.sampleRate * .03 | 0, b = ctx.createBuffer(1, n, ctx.sampleRate), q = b.getChannelData(0);
    for (let k = 0; k < n; k++) q[k] = (Math.random() * 2 - 1) * Math.exp(-k / (n * .13));
    s.buffer = b; f.type = 'bandpass'; f.frequency.value = 1500 + Math.random() * 500; f.Q.value = 1.1; g.gain.value = loud;
    s.connect(f).connect(g).connect(out); s.start(ctx.currentTime + after);
  }
  function tone(hz, at, len, loud, type = 'sine', to) {
    const o = ctx.createOscillator(), g = ctx.createGain(), t = ctx.currentTime + at;
    o.type = type; o.frequency.setValueAtTime(hz, t); if (to) o.frequency.exponentialRampToValueAtTime(to, t + len);
    g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(loud, t + .008); g.gain.exponentialRampToValueAtTime(.0001, t + len);
    o.connect(g).connect(out); o.start(t); o.stop(t + len + .05);
  }
  // the last ten seconds: the music steps back, a hiss rises and every second lands a little higher
  function countIn(left) {
    if (!tense) {
      tense = true;
      const t = ctx.currentTime; songGain.gain.cancelScheduledValues(t); songGain.gain.setValueAtTime(songGain.gain.value, t); songGain.gain.linearRampToValueAtTime(.3, t + 1.2);
      const s = ctx.createBufferSource(), f = ctx.createBiquadFilter(), g = ctx.createGain();
      s.buffer = noise(left + .2); f.type = 'bandpass'; f.Q.value = 2.2; f.frequency.setValueAtTime(260, t); f.frequency.exponentialRampToValueAtTime(5200, t + left);
      g.gain.setValueAtTime(.0001, t); g.gain.exponentialRampToValueAtTime(.16, t + left); g.gain.linearRampToValueAtTime(0, t + left + .15);
      s.connect(f).connect(g).connect(out); s.start(t); riser = s;
    }
    const step = 10 - left;
    tone(58, .1, .32, .55, 'sine', 40);                                  // a thump you feel more than hear
    tone(392 * 2 ** (step / 12), .1, .14, .07 + step * .012, 'triangle'); // a note that climbs with every second
  }
  // the chime of the cabin before an announcement
  function dingDong() {
    const bell = (hz, at) => { tone(hz, at, 2.2, .22); tone(hz * 2.76, at, .9, .05); tone(hz * 5.4, at, .4, .02); };
    bell(659.25, .1); bell(523.25, .75);
    const t = ctx.currentTime + 1.6; songGain.gain.cancelScheduledValues(t); songGain.gain.setValueAtTime(.3, t); songGain.gain.linearRampToValueAtTime(1, t + 3);
  }
  return {
    flips(n, left) {
      if (!live()) return;
      for (let k = 0; k < Math.min(4, n); k++) click(.13 + k * .035, .34 - k * .05);
      if (left > 0 && left <= 10) countIn(left);
    },
    zero() { if (live()) dingDong(); },
  };
})();
