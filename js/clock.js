'use strict';
const NS = 'http://www.w3.org/2000/svg';
const $ = id => document.getElementById(id);
const stage = $('stage'), panel = $('panel');
const COLORS = ['#fefcfd', '#d2ebfd', '#98d6f6'];   // часы, минуты, секунды
const COLS = [97, 535], ROWS = [65.2, 404, 745.8];  // сетка из кадра 1920×1080

const digits = [];
ROWS.forEach((y, row) => COLS.forEach(x => {
  const p = document.createElementNS(NS, 'path');
  p.setAttribute('fill', COLORS[row]);
  p.setAttribute('fill-rule', 'evenodd');
  p.setAttribute('transform', `translate(${x - 535} ${y - 745.8})`);
  stage.appendChild(p);
  digits.push(p);
}));

let shown = '';
function draw(h, m, s) {
  const str = [h, m, s].map(n => String(n).padStart(2, '0')).join('');
  if (str === shown) return;
  shown = str;
  [...str].forEach((c, i) => digits[i].setAttribute('d', GLYPHS[c]));
  stage.setAttribute('aria-label', str.replace(/(..)(..)(..)/, '$1:$2:$3'));
}

// Адаптация: горизонтальные экраны как в ролике (цифры слева), вертикальные — по центру
function layout() {
  const a = innerWidth / innerHeight;
  if (a >= 1) {
    const w = 1080 * a;
    stage.setAttribute('viewBox', `0 0 ${w} 1080`);
    stage.setAttribute('preserveAspectRatio', 'xMinYMid meet');
  } else {
    stage.setAttribute('viewBox', '37 5 960 1083');
    stage.setAttribute('preserveAspectRatio', 'xMidYMid meet');
  }
}
addEventListener('resize', layout);
layout();

// Часы всегда показывают время устройства; replay — разовый повтор 05:59 из ролика
let replay = null;          // момент начала повтора (performance.now), иначе null
let ctx, buffer, source, t0 = 0, soundOn = false;
const nowSeconds = () => { const d = new Date(); return d.getSeconds() + d.getMilliseconds() / 1000; };
const position = () => replay === null ? nowSeconds() : (performance.now() - replay) / 1000;

function stopSound() {
  if (source) { source.stop(); source = null; }
}

function startSound() {
  stopSound();
  if (!buffer) return;
  const offset = (position() + (ctx.outputLatency || 0)) % 60;
  source = ctx.createBufferSource();
  source.buffer = buffer;
  source.loop = replay === null;          // петля ровно по минуте, без зазора
  source.loopEnd = 60;
  const gain = ctx.createGain();
  gain.gain.setValueAtTime(0, ctx.currentTime);
  gain.gain.linearRampToValueAtTime(1, ctx.currentTime + 0.08);
  source.connect(gain).connect(ctx.destination);
  source.start(0, offset);
  t0 = ctx.currentTime - offset;
}

async function enableSound() {
  if (navigator.audioSession) navigator.audioSession.type = 'playback';  // iPhone в беззвучном режиме
  ctx ??= new (window.AudioContext || window.webkitAudioContext)();
  soundOn = true;
  await ctx.resume();
  if (!buffer) {
    const bytes = Uint8Array.from(atob(MINUTE_MP3), c => c.charCodeAt(0));
    buffer = await ctx.decodeAudioData(bytes.buffer);
  }
  startSound();
  $('start').hidden = true;
  $('play').textContent = 'Выключить звук';
  wake();
  navigator.wakeLock?.request('screen').catch(() => {});
}

function disableSound() {
  soundOn = false;
  stopSound();
  $('play').textContent = 'Включить звук';
  wake();
  panel.classList.remove('hidden');
}

function setReplay(on) {
  replay = on ? performance.now() : null;
  $('mode').textContent = on ? 'Текущее время' : 'Повтор 05:59';
}

function tick() {
  if (replay !== null && position() >= 61) { setReplay(false); if (soundOn) startSound(); }
  if (replay === null) {
    const d = new Date();
    draw(d.getHours(), d.getMinutes(), d.getSeconds());
  } else if (position() >= 60) {
    draw(6, 0, 0);
  } else {
    draw(5, 59, Math.floor(position()));
  }
  // подстройка звука, если разошёлся с часами (сон устройства, перевод времени)
  if (soundOn && source && ctx.state === 'running' && position() < 60) {
    const audioPos = (ctx.currentTime - t0 - (ctx.outputLatency || 0)) % 60;
    const diff = Math.abs(audioPos - position());
    if (Math.min(diff, 60 - diff) > 0.15) startSound();
  }
  requestAnimationFrame(tick);
}
tick();

$('start').onclick = enableSound;
$('play').onclick = () => soundOn ? disableSound() : enableSound();
$('mode').onclick = () => { setReplay(replay === null); enableSound(); };
addEventListener('pointerdown', () => { if (soundOn && ctx.state !== 'running') ctx.resume(); });

const root = document.documentElement;
const fsRequest = root.requestFullscreen || root.webkitRequestFullscreen;
if (!fsRequest) $('full').hidden = true;   // iPhone не умеет
$('full').onclick = () => {
  if (document.fullscreenElement || document.webkitFullscreenElement)
    (document.exitFullscreen || document.webkitExitFullscreen).call(document);
  else fsRequest.call(root);
};

let timer;
function wake() {
  if (!soundOn) return;
  panel.classList.remove('hidden');
  clearTimeout(timer);
  timer = setTimeout(() => { if (soundOn) panel.classList.add('hidden'); }, 2500);
}
['pointermove', 'pointerdown', 'keydown'].forEach(e => addEventListener(e, wake));
addEventListener('keydown', e => {
  if (e.code === 'Space' && e.target.tagName !== 'BUTTON') { e.preventDefault(); $('play').click(); }
  if (e.code === 'KeyF') $('full').click();
});
