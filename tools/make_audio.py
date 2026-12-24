#!/usr/bin/env python3
"""Дописывает первые 30 секунд (05:59:00-05:59:30) к звуку из ролика.
Запуск: python3 make_audio.py ролик.mp4   (нужны ffmpeg, numpy, scipy)"""
import subprocess, sys, os
import numpy as np
from scipy.io import wavfile
from scipy import signal

SR = 44100
CYCLE = 1.0744      # период тиканья в оригинале, с
ACCENT = 0.078      # первый акцент в оригинале, с
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', 'audio')

raw = subprocess.run(['ffmpeg','-v','error','-i',sys.argv[1],'-vn','-ac','2','-ar',str(SR),
                      '-f','f32le','-'], capture_output=True, check=True).stdout
orig = np.frombuffer(raw, np.float32).reshape(-1, 2).astype(float)

N = 30 * SR
P = 2 * SR                      # запас по краям для кроссфейдов
bed = np.zeros((N + 2 * P, 2)); weight = np.zeros((N + 2 * P, 1))

# 1. Подложка: бас и тики из тихой части оригинала (по 6 циклов, в той же фазе)
fade = int(0.04 * SR)
seg = int(round(6 * CYCLE * SR)) + fade
win = np.ones((seg, 1))
ramp = np.sin(np.linspace(0, np.pi / 2, fade))[:, None] ** 2
win[:fade] = ramp; win[-fade:] = ramp[::-1]
first = 30 + ACCENT - CYCLE * np.ceil((30 + ACCENT) / CYCLE)   # фаза совпадает на стыке
starts = [1, 8, 3, 9, 2, 7]                                     # какие циклы брать
for i in range(-1, 7):
    src = int((ACCENT + CYCLE * starts[i % 6]) * SR) - fade // 2
    dst = int(round((first + i * 6 * CYCLE) * SR)) - fade // 2 + P
    piece = orig[src:src + seg] * win
    a, b = max(dst, 0), min(dst + seg, len(bed))
    if b > a:
        bed[a:b] += piece[a - dst:b - dst]; weight[a:b] += win[a - dst:b - dst]
bed = bed / np.maximum(weight, 1e-3)

# 2. Новая мелодия: мягкие ноты с тремоло поверх баса си-бемоль
music = np.zeros((N + 2 * P, 2))
def note(freq, beat, beats, amp, pan=0.0):
    t0 = first + beat * CYCLE
    n = int((beats * CYCLE + 1.6) * SR)
    t = np.arange(n) / SR
    env = np.minimum(t / 0.7, 1) * np.clip((n / SR - t) / 1.6, 0, 1) ** 1.5
    trem = 1 - 0.35 * (0.5 + 0.5 * np.sin(2 * np.pi * 4 / CYCLE * t))
    tone = sum(g * np.sin(2 * np.pi * freq * h * d * t)
               for h, g in ((1, 1), (2, .18), (3, .06)) for d in (0.9985, 1.0015)) / 2
    y = tone * env * trem * amp
    a = int(t0 * SR) + P; b = min(a + n, len(music)); s = max(-a, 0); a = max(a, 0)
    if b > a:
        music[a:b] += np.stack([y[s:s+b-a]*(1-pan)/2, y[s:s+b-a]*(1+pan)/2], 1)

Bb3, D4, F4, G4, Bb4, C5, D5, F5, G5 = 233.08, 293.66, 349.23, 392.0, 466.16, 523.25, 587.33, 698.46, 783.99
for b in (4, 12, 20): note(Bb3, b, 7, .010)
note(F4, 6, 6, .011, -.3); note(Bb4, 8, 4, .012, .3)
note(C5, 11, 3, .011, -.2); note(D5, 13, 4, .012, .2)
note(F5, 15, 4, .010, -.4); note(G4, 16, 5, .011, .4)
note(G5, 18, 3, .007, .3);  note(F5, 20, 3, .009, -.3)
note(D4, 21, 4, .010);      note(F4, 22, 3, .008, .2)
note(Bb3, 23, 7, .012);     note(F4, 24, 6, .010, .2)   # мостик через стык
note(Bb4, 25, 5, .006, -.2)

mix = bed + music

def cross(a, b):
    """равномощный кроссфейд двух кусков одной длины"""
    k = np.linspace(0, np.pi / 2, len(a))[:, None]
    return a * np.cos(k) + b * np.sin(k)

# 3. Минута: вступление + оригинал. Стык 30 с и конец минуты (петля) перекрываются плавно
X = int(1.5 * SR)                       # длина перехода на 05:59:30
L = int(1.0 * SR)                       # длина перехода на стыке минут
full = np.zeros((60 * SR, 2))
full[:N] = mix[P:P + N]
n = min(len(orig), N) - int(.03 * SR)   # без самого края файла
full[N:N + n] = orig[:n]
full[N:N + X] = cross(mix[P + N:P + N + X], orig[:X])
# конец минуты переходит в материал, который идёт прямо перед 05:59:00
pre = mix[P - L:P]
tail = full[-L:].copy()
have = N + n - (60 * SR - L)            # сколько оригинала осталось в последней секунде
tail[have:] = pre[have:]
full[-L:] = cross(tail, pre)
full = np.clip(full, -1, 1)
mix = full[:N]

os.makedirs(OUT, exist_ok=True)
for name, data in (('minute', full), ('intro_30s', mix)):
    wav = os.path.join(OUT, name + '.wav')
    wavfile.write(wav, SR, (data * 32767).astype(np.int16))
    subprocess.run(['ffmpeg','-v','error','-y','-i',wav,'-b:a','192k',
                    os.path.join(OUT, name + '.mp3')], check=True)
    os.remove(wav)

# Копия звука для сайта: в виде JS, чтобы играло без зазоров и даже при открытии с диска
import base64
with open(os.path.join(OUT, 'minute.mp3'), 'rb') as f, open(os.path.join(HERE, '..', 'js', 'audio-data.js'), 'w') as js:
    js.write('const MINUTE_MP3 = "%s";\n' % base64.b64encode(f.read()).decode())
