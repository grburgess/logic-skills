const D = JSON.parse(document.getElementById('data').textContent), $ = id => document.getElementById(id);
const env = D.env, BANDS = [['low', 'Low', '<150 Hz', '#EE5D40'], ['mid', 'Mid', '150-2k', '#D5A75E'], ['high', 'High', '>4 kHz', '#87A8BE']];
$('title').textContent = D.title;
$('facts').textContent = D.length + ' long, ' + D.tempo;
$('summary').textContent = D.summary;
$('end').textContent = D.length;
if (D.unsure) {
  $('ask').hidden = false;
  const list = D.questions.length ? D.questions : [{ question: 'Is the tempo and bar 1 right?', what: 'song-read is not sure of its beat grid' }];
  for (const q of list) {
    const li = el('li', null, q.question);
    li.append(el('small', null, 'Why it asks: ' + q.what));
    $('ask').querySelector('ul').append(li);
  }
}

// the curves: one filled shape each, time across, 0 to 1 up
const area = (id, points, colour) => {
  const line = points.map(([t, v]) => (t / D.duration * 1000).toFixed(1) + ',' + (100 - v * 96).toFixed(1)).join(' ');
  $(id).innerHTML = `<polygon points="0,100 ${line} 1000,100" fill="${colour}" fill-opacity=".8"/>`;
};
area('power', D.power.flatMap(([t, v], i) => [[t, v], [D.power[i + 1]?.[0] ?? D.duration, v]]), '#F1F4F6');
const step = Math.max(1, Math.ceil(env.low.length / 1000));
for (const [key, , , colour] of BANDS) {
  const points = [];
  for (let i = 0; i < env[key].length; i += step) points.push([i / env.fps, Math.max(...env[key].slice(i, i + step)) / 100]);
  area(key, points, colour);
}

const blocks = [], cards = [];
for (const s of D.sections) {
  const block = el('button'), text = el('span'), bars = el('small', null, s.bars.replace(' (not confirmed)', '?'));
  block.dataset.role = s.role;
  block.style.cssText = `width:${(s.end - s.start) / D.duration * 100}%;height:${Math.max(24, s.loud * 100)}%;margin-left:${blocks.length ? 0 : s.start / D.duration * 100}%`;
  block.setAttribute('aria-label', `Section ${s.n}, ${s.name}, ${s.time}`);
  text.append(s.n + ' ', el('em', null, s.name), bars);
  block.append(text);
  blocks.push(block);
  const card = el('button'), facts = el('span');
  card.dataset.role = s.role;
  s.facts.forEach(f => facts.append(el('span', null, f)));
  card.append(el('b', null, s.n + ' ' + s.name), el('span', 'when', s.time + (s.bars ? ', ' + s.bars : '')), facts);
  card.onclick = () => controls.seek(s.start);
  const li = el('li'); li.style.display = 'grid'; li.append(card);
  cards.push(card);
  $('blocks').append(block);
  $('cards').append(li);
}

// the mixer: meters follow the song, fader caps sit at the current section's average
const strips = BANDS.map(([key, name, hz, colour]) => {
  const ch = el('div', 'ch'), meter = el('div', 'led');
  ch.style.setProperty('--c', colour);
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

let current = -1;
const controls = player($('player'), D.duration, (t, playing) => {
  $('head').style.left = t / D.duration * 100 + '%';
  let i = D.sections.findIndex(s => t < s.end - .01);
  if (i < 0) i = D.sections.length - 1;
  const s = D.sections[i];
  if (i !== current) {
    current = i;
    [blocks, cards].forEach(list => list.forEach((b, j) => b.setAttribute('aria-current', j === i)));
    strips.forEach(({ key, ch }) => ch.style.setProperty('--f', average(key, s.start, s.end)));
    $('now').textContent = `Section ${s.n} of ${D.sections.length}: ${s.name}` + (s.bars ? ', ' + s.bars : '');
    if (still) strips.forEach(({ key, ch }) => ch.style.setProperty('--v', average(key, s.start, s.end)));
  }
  if (still) return spin?.(0);             // reduced motion: the record and meters hold still, the position moves
  strips.forEach(({ key, ch }) => ch.style.setProperty('--v', env[key][Math.min(env[key].length - 1, Math.floor(t * env.fps))] / 100));
  spin?.(t / D.duration);
});

// a click on a section block goes to its start; anywhere else on the time axis goes to that moment
$('timeline').onclick = e => {
  const box = $('timeline').getBoundingClientRect(), block = blocks.indexOf(e.target.closest('button'));
  controls.seek(block >= 0 ? D.sections[block].start : (e.clientX - box.left) / box.width * D.duration);
};
