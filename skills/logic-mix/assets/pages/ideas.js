$('facts').textContent = D.ideas.length + ' ideas';
D.ideas.forEach((idea, i) => {
  const li = el('li'), row = el('div', 'row'), play = el('button', 'go', 'Play'), where = el('span', 'clock dim');
  let side = 0;
  li.append(el('h3', null, (i + 1) + '. ' + idea.title));
  if (idea.who) li.append(el('span', 'who', idea.who));
  if (idea.why) li.append(el('p', null, idea.why));
  if (idea.bars) li.append(el('p', 'dim', 'Bars ' + idea.bars[0] + ' to ' + idea.bars[1]));
  play.setAttribute('aria-label', 'Play or stop idea ' + (i + 1));
  play.onclick = () => live?.id === i ? halt() : start({
    id: i, audio: idea.audio, length: idea.length, choice: () => [0, side],
    changed: on => { play.textContent = on ? 'Stop' : 'Play'; if (!on) where.textContent = ''; },
    tick: t => { where.textContent = D.bar && idea.bars ? 'bar ' + (idea.bars[0] + Math.floor(t / D.bar + 1e-6)) : clock(t); },
  });
  row.append(play);
  if (idea.audio[0].length > 1) choices(row, ['as now', 'idea'], 0, k => { side = k; if (live?.id === i) switchTo(); });
  row.append(where);
  const verdict = el('div', 'row'), why = el('input');
  radios(verdict, 'q' + i, D.answers);
  why.type = 'text'; why.id = 'c' + i; why.placeholder = 'Why, if you like';
  why.setAttribute('aria-label', 'Why, idea ' + (i + 1));
  li.append(row, verdict, why);
  $('cards').append(li);
});
$('done').onclick = () => answer(D.ideas.map((_, i) => {
  const note = $('c' + i).value;
  return (i + 1) + ': ' + picked('q' + i) + (note ? ' (' + note + ')' : '');
}).join('; '));
