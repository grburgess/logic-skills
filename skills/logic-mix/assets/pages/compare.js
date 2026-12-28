const q = s => $('player').querySelector(s), button = q('button'), range = q('input');
let version = 0, view = 0, at = 0;
const show = t => {
  at = t;
  range.value = t;
  q('.clock').textContent = D.bar ? 'bar ' + (D.firstBar + Math.floor(t / D.bar + 1e-6)) : clock(t) + ' / ' + clock(D.length);
  q('.now').textContent = D.labels[version] + (D.views.length ? ', ' + D.views[view] : '');
};
const play = from => start({
  id: 'all', audio: D.audio, length: D.length, from, loop: D.loop, choice: () => [view, version], tick: show,
  changed: on => { button.textContent = on ? 'Stop' : 'Play'; },
});
const seek = t => { show(t); if (live) play(t); };
$('facts').textContent = [D.labels.length + ' versions', Array.isArray(D.matched) ? 'equally loud ' + D.matched.join(' and ') : D.matched ? 'equally loud' : 'levels as they are', D.loop ? 'looped' : ''].filter(Boolean).join(', ');
choices($('versions'), D.labels, 0, i => { version = i; switchTo(); show(at); });
if (D.views.length) {
  $('views').hidden = false;
  choices($('views'), D.views, 0, i => { view = i; switchTo(); show(at); });
}
if (D.jumps.length) {
  $('jumps').hidden = false;
  for (const [name, t] of D.jumps) {
    const b = el('button', null, name);
    b.onclick = () => { show(t); play(t); };
    $('jumps').append(b);
  }
}
D.questions.forEach((text, i) => {
  const label = el('label', null, text), select = el('select');
  select.id = 's' + i;
  for (const option of ['-', ...D.labels, 'no difference']) select.append(el('option', null, option));
  label.append(select);
  $('questions').append(label);
});
range.max = D.length;
range.oninput = () => seek(+range.value);
button.onclick = () => { if (live) { const t = position(); halt(); show(t); } else play(at < D.length - .1 ? at : 0); };
$('done').onclick = () => answer(D.questions.map((text, i) => text.toLowerCase() + ' ' + $('s' + i).value).join(', ') + '. ' + $('note').value);
show(0);
