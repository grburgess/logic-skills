// Draws what each master stage does to a made-up signal. Real arithmetic, invented song: levels in dB, one column per 16 ms.
const DT = 0.016, BEAT = 60 / 104, db = (v) => 10 ** (v / 20);
const HAZE = '#f1f4f6', STEEL = '#87a8be', BRASS = '#d5a75e', EMBER = '#ee5d40', INK = '#dfe4e8', LINE = '#2b323c';
const quiet = matchMedia('(prefers-reduced-motion: reduce)').matches;
const noise = (n) => { const x = Math.sin(n * 127.1) * 43758.5453; return x - Math.floor(x); };

// the song at time t: how loud it is on average, and its peak, in dB
function song(t) {
  const beat = t / BEAT, since = (beat % 1) * BEAT, k = Math.floor(beat), snare = k % 2, bar = Math.floor(beat / 4);
  const hit = Math.exp(-since * 11), eighth = Math.exp(-((beat * 2) % 1) * BEAT * 9), swell = bar % 2 ? 1.5 : 0;
  return { mean: -20.4 + swell + 4.6 * hit + eighth, peak: -13 + swell + hit * (snare ? 9.2 : 8) + eighth * 1.6 + noise(Math.floor(t / DT)) * 1.6 + (k % 8 === 5 ? 1.9 * hit : 0) };
}
const bell = (f, at, width) => Math.exp(-((Math.log2(f / at) / width) ** 2));
const EQ = [(f) => -5 * bell(f, 260, 0.33), (f) => 2.6 * bell(f, 48, 1.1) + 2.2 * bell(f, 6000, 1.25)];
const tone = (f, t, first) => -15 - 3.2 * Math.log2(f / 60) * (f > 60 ? 1 : -2.2) + 5 * bell(f, 62, 0.6) * (0.6 + 0.4 * Math.exp(-((t / BEAT) % 1) * 3)) + (first ? 7.5 * bell(f, 260, 0.36) : 0)
  + 2.4 * Math.sin(Math.log2(f) * 9 + t * 2.1) * Math.sin(Math.log2(f) * 5.3 - t * 3.4);

document.querySelectorAll('.rack').forEach((box) => {
  const cv = box.querySelector('canvas'), x = cv.getContext('2d'), tabs = [...box.querySelectorAll('.tabs button')], texts = [...box.querySelectorAll('.text')];
  const onoff = box.querySelector('.onoff'), pause = box.querySelector('.pause');
  let stage = 0, on = true, running = !quiet, seen = false, time = 9, last = 0, wait = 0, auto = 'auto' in box.dataset && !quiet, mix = 1;

  const label = (text, px, py, colour = INK, align = 'left') => { x.fillStyle = colour; x.textAlign = align; x.fillText(text, px, py); };
  const line = (y, colour, w, dash = []) => { x.strokeStyle = colour; x.lineWidth = 1.5; x.setLineDash(dash); x.beginPath(); x.moveTo(0, y); x.lineTo(w, y); x.stroke(); x.setLineDash([]); };

  function spectrum(w, h) {
    const split = h * 0.36, F = (p) => 25 * (18000 / 25) ** p, X = (f) => (Math.log(f / 25) / Math.log(18000 / 25)) * w, gain = EQ[stage], n = Math.max(90, Math.round(w / 5));
    const Y = (v) => h - 30 - ((v + 52) / 50) * (h - 30 - split - 6), G = (v) => split * 0.52 - (v / 7) * split * 0.42;
    for (const [f, name] of [[100, '100 Hz'], [1000, '1 kHz'], [10000, '10 kHz']]) { x.strokeStyle = LINE; x.lineWidth = 1; x.beginPath(); x.moveTo(X(f), 0); x.lineTo(X(f), h - 26); x.stroke(); label(name, Math.min(X(f), w - 34), h - 8, '#a0a7b3', 'center'); }
    const path = (fn) => { x.beginPath(); for (let i = 0; i <= n; i++) x[i ? 'lineTo' : 'moveTo']((i / n) * w, fn(F(i / n))); };
    path((f) => Y(tone(f, time, stage === 0) + gain(f) * mix)); x.lineTo(w, h - 26); x.lineTo(0, h - 26); x.closePath();
    const fill = x.createLinearGradient(0, split, 0, h); fill.addColorStop(0, '#87a8bed0'); fill.addColorStop(1, '#87a8be22'); x.fillStyle = fill; x.fill();
    path((f) => Y(tone(f, time, stage === 0))); x.strokeStyle = HAZE; x.lineWidth = 2; x.stroke();
    line(G(0), '#475160', w, [4, 5]); path((f) => G(gain(f) * mix)); x.strokeStyle = BRASS; x.lineWidth = 3; x.stroke();
    label('What the EQ does', 12, 24, BRASS); label('0 dB', X(1000) + 8, G(0) + 20, '#a0a7b3');
    return stage ? 'Low end up, top end up' : '5 dB less around 260 Hz';
  }

  function levels(w, h) {
    const n = Math.round(w / 3), strip = 74, mid = (h - strip) / 2, S = (mid - 8) / 1.42, first = Math.floor(time / DT) - n, warm = 60;
    const cap = stage === 3 ? -0.3 : -1, before = [], after = [], cut = [];
    let held = 0; const inn = [];
    for (let i = -warm; i < n + 12; i++) { const s = song((first + i) * DT); let p = s.peak + 2.2; if (stage === 4) p = Math.min(p + 3.6, -0.3 + (noise(first + i) > 0.965 ? 0.9 : 0)); inn.push([p, s.mean]); }
    for (let i = 0; i < n + warm; i++) {
      let want = 0;
      if (stage === 2) want = Math.max(0, inn[i][1] + 20) * (1 - 1 / 2.1);
      else for (let a = 0; a < 5; a++) want = Math.max(want, inn[i + a][0] + (stage === 3 ? 3 : 0) - cap);
      held += (want - held) * (want > held ? (stage === 2 ? 1 - Math.exp(-DT / 0.05) : 1) : 1 - Math.exp(-DT / (stage === 2 ? 0.077 : 0.06)));
      if (i >= warm) { before.push(inn[i][0]); cut.push(held * mix); after.push(inn[i][0] + ((stage === 3 ? 3 : 0) - held) * mix); }
    }
    const wave = (v, colour) => { x.fillStyle = colour; v.forEach((p, i) => { const a = db(p) * S; x.fillRect(i * (w / n), mid - a, Math.max(1, w / n - 0.9), a * 2); }); };
    wave(after, STEEL);
    x.strokeStyle = HAZE; x.lineWidth = 1.5; // before: an outline, as in the EQ drawing
    for (const s of [-1, 1]) { x.beginPath(); before.forEach((p, i) => x[i ? 'lineTo' : 'moveTo'](i * (w / n), mid + s * db(p) * S)); x.stroke(); }
    if (stage > 2) { for (const s of [-1, 1]) line(mid + s * db(cap) * S, EMBER, w); label(`Ceiling ${String(cap).replace('-', '−')} dB`, 12, mid - db(cap) * S - 8, '#ff9a83'); }
    const top = h - strip; x.fillStyle = '#12161c'; x.fillRect(0, top, w, strip); line(top, LINE, w);
    x.fillStyle = BRASS; cut.forEach((c, i) => x.fillRect(i * (w / n), top, Math.max(1, w / n - 0.9), Math.min(strip - 26, c * 11)));
    const most = Math.max(...cut.slice(-90)); label(`Turned down by up to ${most.toFixed(1).replace('-', '−')} dB`, 12, h - 9, BRASS);
  }

  function draw() {
    const r = Math.min(devicePixelRatio || 1, 2), w = cv.clientWidth, h = cv.clientHeight;
    if (cv.width !== Math.round(w * r) || cv.height !== Math.round(h * r)) { cv.width = Math.round(w * r); cv.height = Math.round(h * r); }
    x.setTransform(r, 0, 0, r, 0, 0); x.clearRect(0, 0, w, h); x.font = '500 16px "Helvetica Neue", Helvetica, Arial, sans-serif';
    if (stage < 2) spectrum(w, h); else levels(w, h);
  }
  function choose(i) {
    stage = i; wait = 0; tabs.forEach((b, j) => b.setAttribute('aria-pressed', String(i === j))); texts.forEach((t, j) => (t.hidden = i !== j));
    box.toggleAttribute('data-limit', i > 2); draw();
  }
  function frame(now) {
    if (!seen) return;
    const dt = Math.min(0.05, (now - last) / 1000); last = now; const goal = on ? 1 : 0;
    const settle = Math.abs(mix - goal) > 0.002; mix += (goal - mix) * (1 - Math.exp(-dt * 9)); if (quiet || !settle) mix = goal;
    if (running) { time += dt * 0.8; wait += dt; if (auto && wait > 6) choose((stage + 1) % 5); }
    if (running || settle) draw();
    requestAnimationFrame(frame);
  }
  tabs.forEach((b, i) => (b.onclick = () => { auto = false; choose(i); }));
  onoff.onclick = () => { auto = false; on = !on; onoff.setAttribute('aria-pressed', String(on)); onoff.textContent = on ? 'Stage on' : 'Stage off'; };
  const name = () => (pause.textContent = running ? 'Pause' : 'Move'); pause.onclick = () => { auto = false; running = !running; name(); }; name();
  new ResizeObserver(draw).observe(cv);
  new IntersectionObserver(([e]) => { const was = seen; seen = e.isIntersecting; if (seen && !was) { last = performance.now(); requestAnimationFrame(frame); } }).observe(box);
  choose(0);
});
