// Shared by the listening pages. The audio is inside the page; Web Audio starts every version of a set at once and only
// the gains change, so a switch keeps the place in the song.
const D = JSON.parse(document.getElementById('data').textContent), $ = id => document.getElementById(id);
let ctx, live = null, wanted = 0;                                   // live: what is playing
const decoded = new Map();
const decode = b64 => ctx.decodeAudioData(Uint8Array.from(atob(b64), c => c.charCodeAt(0)).buffer);
const position = () => {
  if (!live) return 0;
  const t = live.from + Math.max(0, ctx.currentTime - live.at);
  return live.loop ? t % live.length : Math.min(t, live.length);
};
function switchTo() {
  if (!live) return;
  const [view, version] = live.choice();
  live.gains.forEach((row, i) => row.forEach((g, j) => g.gain.setTargetAtTime(i === view && j === version ? 1 : 0, ctx.currentTime, .008)));
}
function halt() {
  wanted++;
  const was = live;
  if (!was) return null;
  live = null;
  clearInterval(was.timer);
  was.sources.forEach(s => { s.onended = null; s.stop(); });
  was.changed(false);
  return was;
}
// audio[view][version] as base64; choice() says which is heard
async function start({ id, audio, length, from = 0, loop = false, choice = () => [0, 0], changed = () => {}, tick = () => {} }) {
  ctx ||= new (window.AudioContext || window.webkitAudioContext)();
  const resumed = ctx.resume();                                     // inside the click, or Safari stays silent
  halt();
  const mine = wanted;
  if (!decoded.has(audio)) decoded.set(audio, Promise.all(audio.map(row => Promise.all(row.map(decode)))));
  const buffers = await decoded.get(audio);
  await resumed;
  if (mine !== wanted) return;
  const at = ctx.currentTime + .05, sources = [], [view, version] = choice();
  const gains = buffers.map((row, i) => row.map((buffer, j) => {
    const s = ctx.createBufferSource(), g = ctx.createGain();
    s.buffer = buffer; s.loop = loop; s.loopEnd = length;
    g.gain.value = i === view && j === version ? 1 : 0;
    s.connect(g).connect(ctx.destination);
    s.start(at, from);
    sources.push(s);
    return g;
  }));
  live = { id, sources, gains, at, from, length, loop, choice, changed };
  live.timer = setInterval(() => tick(position()), 50);
  if (!loop) sources[0].onended = () => { halt(); tick(0); };
  changed(true);
}
// one of several: the pressed button is the choice
function choices(host, names, chosen, pick) {
  names.forEach((name, i) => {
    const b = el('button', null, name);
    b.setAttribute('aria-pressed', i === chosen);
    b.onclick = () => { [...host.querySelectorAll('button')].forEach(e => e.setAttribute('aria-pressed', e === b)); pick(i); };
    host.append(b);
  });
}
function radios(host, name, values) {
  for (const value of values) {
    const label = el('label'), input = el('input');
    input.type = 'radio'; input.name = name; input.value = value;
    label.append(input, value);
    host.append(label);
  }
}
const picked = name => document.querySelector(`input[name="${name}"]:checked`)?.value || 'no answer';
function answer(text) {
  const out = $('answer');
  out.hidden = false;
  out.value = D.title + ': ' + text;
  out.select();
  navigator.clipboard?.writeText(out.value).catch(() => {});
}
$('title').textContent = D.question || D.title;
$('intro').textContent = D.intro;
