$('facts').textContent = D.clips.length + ' clips';
D.clips.forEach((clip, i) => {
  const li = el('li'), play = el('button', null, 'Play'), mark = el('div', 'mark'), note = el('i'), head = el('u');
  note.style.left = 100 * clip.mark + '%';
  head.style.left = '0';
  mark.append(note, head);
  play.setAttribute('aria-label', 'Play clip ' + (i + 1));
  play.onclick = () => live?.id === i ? halt() : start({
    id: i, audio: clip.audio, length: clip.seconds,
    changed: on => { play.textContent = on ? 'Stop' : 'Play'; if (!on) head.style.left = '0'; },
    tick: t => { head.style.left = 100 * t / clip.seconds + '%'; },
  });
  li.append(el('b', 'number', i + 1), play, mark);
  radios(li, 'r' + i, D.answers);
  $('clips').append(li);
});
$('done').onclick = () => answer(D.clips.map((_, i) => (i + 1) + ': ' + picked('r' + i)).join(', '));
