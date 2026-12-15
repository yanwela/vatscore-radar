// The boarding pass of the coming soon screen. This runs in a small frame and works on the page around it: the page remembers who checked in on
// this device, the pass can be shared, and from the opening on its stub can be torn off, which takes the passenger straight into the story.
(() => {
  const W = parent, doc = W.document, KEY = 'wrappedCheckin', url = new URL(W.location.href);
  const store = { get: () => { try { return W.localStorage.getItem(KEY) || ''; } catch (e) { return ''; } },
                  set: v => { try { v ? W.localStorage.setItem(KEY, v) : W.localStorage.removeItem(KEY); } catch (e) {} } };
  if (url.searchParams.has('out')) {  // "Not you?": somebody else uses this device
    store.set('');
    url.searchParams.delete('out'); url.searchParams.delete('checkin');
    try { W.history.replaceState(null, '', url.href); } catch (e) {}
  }
  const OPEN_AT = Date.now() + Math.max(0, LEFT_MS) + 2500;  // a little after the opening: the clock of this device may be ahead of the server
  function copy(text) {
    return W.navigator.clipboard.writeText(text).catch(() => { const a = doc.createElement('textarea'); a.value = text; doc.body.append(a); a.select(); doc.execCommand('copy'); a.remove(); });
  }
  function tear(pass) {
    if (pass.classList.contains('torn')) return;
    pass.classList.remove('live'); pass.classList.add('torn');
    W.wrLobbyFade?.(1);  // the music of the waiting screen makes room for the story's own
    fs()?.enter(950);  // on a computer the story comes in full screen, as from the entrance
    setTimeout(() => doc.querySelector('.st-key-wr_board button')?.click(), 450);
  }
  function wire(pass) {
    pass.dataset.wired = '1';
    const stub = pass.querySelector('.bp-s');
    let from = null;
    stub.addEventListener('pointerdown', e => { if (pass.classList.contains('live')) { from = [e.clientX, e.clientY]; stub.setPointerCapture(e.pointerId); } });
    stub.addEventListener('pointermove', e => { if (from && Math.hypot(e.clientX - from[0], e.clientY - from[1]) > 36) { from = null; tear(pass); } });
    stub.addEventListener('pointerup', () => { if (from) { from = null; tear(pass); } });
    stub.addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && pass.classList.contains('live')) { e.preventDefault(); tear(pass); } });
    const share = doc.querySelector('.bp-share'), tip = doc.querySelector('.bp-tip');
    if (share) share.onclick = async () => {
      await copy(`[${SHARE}](${new URL('w/pass/' + pass.dataset.cid, document.baseURI).href})`);
      tip.textContent = ' Copied, paste it in Discord'; clearTimeout(share.t); share.t = setTimeout(() => { tip.textContent = ''; }, 2600);
    };
  }
  function mount() {
    const pass = doc.querySelector('.bp');
    if (pass) {
      if (pass.dataset.cid) store.set(pass.dataset.cid);
      if (!pass.dataset.wired) wire(pass);
      if (Date.now() >= OPEN_AT && !pass.classList.contains('live') && !pass.classList.contains('torn')) {
        pass.classList.add('live');
        const under = doc.querySelector('.bp-under');
        if (under && under.firstChild && under.firstChild.nodeType === 3) under.firstChild.textContent = 'Tear off the stub to board. ';
      }
      return;
    }
    // back on this device: the pass again, without typing the CID
    const known = store.get();
    if (CID === '' && /^[0-9]{6,7}$/.test(known) && doc.querySelector('.st-key-wr_checkin, [data-testid="stForm"]') && !url.searchParams.has('checkin')) {
      url.searchParams.set('checkin', known);
      // a frame may not move the page itself; a link in the page may (the same way as the board at zero)
      const a = doc.createElement('a'); a.href = url.href; a.target = '_self'; doc.body.append(a); a.click(); a.remove();
    }
  }
  mount(); setInterval(mount, 500);
})();
