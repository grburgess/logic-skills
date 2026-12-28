// Shared by every page: the player bar. Sound comes from a plain <audio> element, so no Web Audio is needed.
const still = matchMedia('(prefers-reduced-motion:reduce)').matches;
const clock = s => Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0');
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };

// root: an element with <audio>, <button>, .clock, <input type=range>. draw(seconds) runs whenever the position moves.
function player(root, duration, draw) {
  const q = s => root.querySelector(s), audio = q('audio'), button = q('button'), range = q('input'), time = q('.clock');
  let frame = 0, at = 0;
  range.max = duration;
  const show = () => {
    at = audio.readyState ? audio.currentTime : at;
    range.value = at;
    range.setAttribute('aria-valuetext', clock(at));
    time.textContent = clock(at) + ' / ' + clock(duration);
    draw(at, !audio.paused);
  };
  const loop = () => { show(); frame = audio.paused ? 0 : requestAnimationFrame(loop); };
  const seek = s => { at = Math.max(0, Math.min(duration, s)); audio.currentTime = at; show(); };
  button.onclick = () => audio.paused ? audio.play().catch(() => { button.textContent = 'Cannot play'; }) : audio.pause();
  audio.onplay = () => { button.textContent = 'Pause'; if (!still && !frame) loop(); };
  audio.onpause = () => { button.textContent = 'Play'; show(); };
  audio.ontimeupdate = audio.onseeked = show;
  range.oninput = () => seek(+range.value);
  addEventListener('resize', show);
  show();
  return { seek };
}
