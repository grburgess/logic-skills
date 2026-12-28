const D = JSON.parse(document.getElementById('data').textContent), $ = id => document.getElementById(id);
const env = D.env, BANDS = [['low', 'Low', '<150 Hz'], ['mid', 'Mid', '150-2k'], ['high', 'High', '>4 kHz']];   // colours: --low, --mid, --high
$('title').textContent = D.title;
$('facts').textContent = D.length + ' long, ' + D.tempo;
$('summary').textContent = D.summary;
$('end').textContent = D.length;
if (D.unsure) {
  $('ask').hidden = false;
  $('page').classList.add('unsure');
  for (const q of D.questions) {
    const li = el('li');
    li.append(el('b', null, q.question), ' ' + q.why);
    $('ask').querySelector('ul').append(li);
    $('ask').querySelector('details').append(el('p', null, q.original));
  }
}

// the curves: one filled shape each, time across, 0 to 1 up
const area = (id, points, colour) => {
  const line = points.map(([t, v]) => (t / D.duration * 1000).toFixed(1) + ',' + (100 - v * 96).toFixed(1)).join(' ');
  $(id).innerHTML = `<polygon points="0,100 ${line} 1000,100" style="fill:var(${colour})" fill-opacity=".85"/>`;
};
area('power', D.power.flatMap(([a, b, v]) => [[a, v], [b, v]]), '--ivory');
const step = Math.max(1, Math.ceil(env.low.length / 1000));
for (const [key] of BANDS) {
  const points = [];
  for (let i = 0; i < env[key].length; i += step) points.push([i / env.fps, Math.max(...env[key].slice(i, i + step)) / 100]);
  area(key, points, '--' + key);
}
// stereo: one bar per slice of each band. Its colour is what a sum to mono does to it (hatched where it cancels),
// its height how wide it is. Too quiet is left empty. A marker sits over each stretch the text below names.
const stereo = D.stereo;
let pointed = null;
if (stereo.mono) {
  document.querySelectorAll('.stereo').forEach(e => e.remove());
  $('stereoread').textContent = 'Stereo: this file is mono (left and right are the same), so there is no width or phase to show.';
} else {
  const at = t => Math.min(100, t / D.duration * 100);
  const named = { low: 'Low end', mid: 'Mids', high: 'Highs' };
  for (const [key] of BANDS) {
    const band = stereo.bands[key], hatch = 'hatch-' + key;
    const bars = band.kind.map((kind, i) => {
      if (kind === null) return '';
      const tall = kind === 2 ? 100 : 30 + 70 * Math.min(1, Math.sqrt(2 * band.width[i] / 100));
      const fill = kind === 2 ? `url(#${hatch})` : `var(--${kind ? 'brass' : 'steel'})`;
      const x = at(i * stereo.slice);
      return `<rect x="${x}%" y="${100 - tall}%" width="${at((i + 1) * stereo.slice) - x + .05}%" height="${tall}%" style="fill:${fill}"/>`;
    }).join('');
    const marks = stereo.trouble.filter(t => t.says.startsWith(named[key])).flatMap(t => t.spans)
      .map(([a, b]) => `<svg x="${at((a + b) / 2)}%" y="0" overflow="visible"><path d="M-6,0H6L0,9Z" style="fill:var(--ivory);stroke:var(--ink)"/></svg>`).join('');
    $('st-' + key).innerHTML = `<pattern id="${hatch}" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="5" height="5" style="fill:var(--ember)"/><rect width="2" height="5" style="fill:var(--ink)"/></pattern>` + bars + marks;
  }
  for (const { says, spans } of stereo.trouble) {
    const row = el('div', null, says + ' ');
    for (const [a, b] of spans) {
      const button = el('button', null, b - a > 3 ? `from ${clock(a)} to ${clock(b)}` : `around ${clock(a)}`);
      button.onclick = () => controls.seek(a);
      row.append(button);
    }
    $('trouble').append(row);
  }
  if (!stereo.trouble.length) $('trouble').textContent = 'Nothing cancels in mono.';
  const x = i => Math.min(1000, i * stereo.slice / D.duration * 1000);
  let line = '', pen = 'M';
  stereo.balance.forEach((db, i) => {
    if (db === null) { pen = 'M'; return; }
    const y = 50 - Math.max(-6, Math.min(6, db)) / 6 * 46;
    line += `${pen}${x(i)},${y}L${x(i + 1)},${y}`;
    pen = 'L';
  });
  $('balance').innerHTML = `<path d="M0,50H1000" style="stroke:var(--rule)" vector-effect="non-scaling-stroke"/><path d="${line}" fill="none" style="stroke:var(--ivory)" stroke-width="1.5" vector-effect="non-scaling-stroke"/>`;
}
// the same in words, so colour is not the only cue
let spoken = '';
const tell = t => {
  if (stereo.mono) return;
  const i = Math.max(0, Math.min(stereo.balance.length - 1, Math.floor(t / stereo.slice)));
  const db = stereo.balance[i], at = clock(t);
  const parts = [at, ...BANDS.map(([key]) => `${key}: ${stereo.words[stereo.bands[key].said[i]]}`),
    'balance: ' + (db === null ? 'silent' : Math.abs(db) < 1 ? 'centred' : `${db > 0 ? 'left' : 'right'} louder by ${Math.round(Math.abs(db))} dB`)];
  if (parts.join() === spoken) return;
  spoken = parts.join();
  $('stereoread').replaceChildren(...parts.map(p => el('span', null, p)));
};

// where one section ends and the next begins, drawn through every curve
const edges = D.sections.slice(1).map(s => s.start / D.duration * 100);
for (const plot of document.querySelectorAll('.plot:not(.blocks)')) {
  for (const at of edges) { const line = el('i'); line.style.left = at + '%'; plot.append(line); }
}

const blocks = [], keys = [], cards = [];
for (const s of D.sections) {
  const silent = s.role === 'silence', number = silent ? '' : s.n + ' ';
  const block = el('button'), text = el('span'), bars = el('small', null, s.bars && (D.unsure ? '≈ ' : '') + s.bars.replace(', estimated', ''));
  // the short form for the list: ≈ and ? are the light marks of an estimate
  const short = x => x.replace('about ', '≈ ').replace('pickup to bar', 'pickup to').replace(' to ', '–').replace(', estimated', '?');
  const key = el('button', null, `${number}${s.name} · ${short(s.time)}` + (s.bars ? ` · ${short(s.bars)}` : ''));
  const card = el('button'), facts = el('span');
  block.dataset.role = key.dataset.role = card.dataset.role = s.role;
  block.style.cssText = `left:${s.start / D.duration * 100}%;width:${(s.end - s.start) / D.duration * 100}%;height:${silent ? 100 : Math.max(24, s.loud * 100)}%`;
  block.setAttribute('aria-label', `${number}${s.name}, ${s.time}`);
  text.append(number, el('em', null, s.name), bars);
  block.append(text);
  s.facts.forEach(f => facts.append(el('span', null, f)));
  card.append(el('b', null, number + s.name), el('span', 'when', s.time + (s.bars ? ', ' + s.bars : '')), facts);
  key.onclick = card.onclick = () => controls.seek(s.start);
  for (const [list, item, parent] of [[blocks, block, $('blocks')], [keys, key, $('key')], [cards, card, $('cards')]]) {
    list.push(item);
    if (parent.tagName === 'OL') { const li = el('li'); li.append(item); parent.append(li); } else parent.append(item);
  }
}

// the mixer: meters follow the song, fader caps sit at the current section's average
const strips = BANDS.map(([key, name, hz]) => {
  const ch = el('div', 'ch'), meter = el('div', 'led');
  ch.style.setProperty('--c', `var(--${key})`);
  meter.append(el('i'));
  ch.append(el('span', 'name', name), el('span', 'hz', hz), el('div', 'slot'), el('div', 'cap'), meter);
  $('mixer').append(ch);
  return { key, ch };
});
const average = (key, from, to) => {
  const part = env[key].slice(Math.floor(from * env.fps), Math.ceil(to * env.fps));
  return part.reduce((a, v) => a + v, 0) / (part.length || 1) / 100;
};

const spin = record($('record').querySelector('canvas'), env, D.title);
if (!spin) {
  $('record').replaceChildren(el('div', 'disc'));
  $('recordnote').textContent = 'The 3D record needs WebGL, which this browser does not offer. The curves below show the same levels.';
}

// a block keeps only the text that fits in it, up to any silence drawn over it: the list below has it all
const fit = () => blocks.forEach((block, i) => {
  if (D.sections[i].role === 'silence') return;
  const text = block.firstChild, over = blocks.filter((b, j) => D.sections[j].role === 'silence' && b.offsetLeft > block.offsetLeft);
  const room = Math.min(block.offsetWidth, ...over.map(b => b.offsetLeft - block.offsetLeft));
  const fits = () => text.offsetWidth <= room && text.offsetTop + text.offsetHeight <= block.clientHeight;
  text.hidden = false;
  const parts = [text.querySelector('small'), text.querySelector('em')];
  parts.forEach(p => p.hidden = false);
  for (const part of parts) if (!fits()) part.hidden = true;
  if (!fits()) text.hidden = true;
});
addEventListener('resize', fit);
document.fonts?.ready.then(fit);
fit();

let current = -1, head = 0;
const controls = player($('player'), D.duration, (t, playing) => {
  $('timeline').style.setProperty('--at', t / D.duration * 100 + '%');
  head = t;
  tell(pointed ?? t);
  // the last one that has started: a silence inside a section starts after it, so it wins while it lasts
  let i = D.sections.findLastIndex(s => t >= s.start - .01 && t < s.end - .01);
  if (i < 0) i = Math.max(0, D.sections.findLastIndex(s => t >= s.start));
  const s = D.sections[i];
  if (i !== current) {
    current = i;
    [blocks, keys, cards].forEach(list => list.forEach((b, j) => b.setAttribute('aria-current', j === i)));
    strips.forEach(({ key, ch }) => ch.style.setProperty('--f', average(key, s.start, s.end)));
    $('now').textContent = (s.n ? `Section ${s.n}: ` : '') + s.name + (s.bars ? ', ' + s.bars : '');
    if (still) strips.forEach(({ key, ch }) => ch.style.setProperty('--v', average(key, s.start, s.end)));
  }
  if (still) return spin?.(0);             // reduced motion: the record and meters hold still, the position moves
  strips.forEach(({ key, ch }) => ch.style.setProperty('--v', env[key][Math.min(env[key].length - 1, Math.floor(t * env.fps))] / 100));
  spin?.(t / D.duration);
});

// a click on a section block goes to its start; anywhere else on the time axis goes to that moment
$('timeline').onclick = e => {
  const box = $('blocks').getBoundingClientRect(), block = blocks.indexOf(e.target.closest('button'));
  controls.seek(block >= 0 ? D.sections[block].start : (e.clientX - box.left) / box.width * D.duration);
};
// under the pointer while it is over the timeline, at the playhead otherwise
$('timeline').onpointermove = e => {
  const box = $('blocks').getBoundingClientRect();
  tell(pointed = Math.max(0, Math.min(D.duration, (e.clientX - box.left) / box.width * D.duration)));
};
$('timeline').onpointerleave = () => { pointed = null; tell(head); };
