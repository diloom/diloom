"""The sound of the films: python3 film/sound.py FILM.json FILM.mp4 OUT.mp4 [guitar|mallet|cinema|threads|dance], guitar when none is given (numpy, ffmpeg)

Everything is computed here, no sample and no borrowed tune. Five bands play the same film: `guitar` (an electric
guitar in a loud amplifier, a bass and a drum kit), `mallet` (wooden keys, finger
snaps, a deep bass), `cinema` (short bows, big drums, a brass wall on the cut), `threads` (plucked strings, as threads
are) and `dance` (a hit of the nineties). All of them stop when the logo comes, and leave the place to the jingle of the
brand, which never changes: F sharp, A, E, then D, one note for each part of the logo.
The tempo is chosen so that the cuts of the film fall on the first beat of a bar."""
import functools
import json
import re
import subprocess
import sys
import tempfile
import wave

import numpy as np

RATE = 48000
rng = np.random.default_rng(1993)
# A minor, F, C, G: the bass, the three notes of the hand, and the tune on top (step of the bar, note)
ROUND = (
    (45, (57, 60, 64), ((0, 76), (3, 76), (6, 72), (8, 76), (11, 74), (14, 72))),
    (41, (57, 60, 65), ((0, 72), (3, 72), (6, 69), (8, 72), (11, 74), (14, 72))),
    (48, (55, 60, 64), ((0, 76), (3, 76), (6, 79), (8, 76), (11, 74), (14, 72))),
    (43, (55, 59, 62), ((0, 74), (3, 74), (6, 71), (8, 74), (11, 76), (14, 74))),
)
LAST = (45, (57, 61, 64), ())                                         # A major: it asks for the D of the jingle
JINGLE = (66, 69, 76, 74)                                             # the brand, in D
TEMPO = {'guitar': (116, 134), 'mallet': (100, 118), 'cinema': (110, 126), 'threads': (96, 112), 'dance': (122, 136)}


def hz(note):
    return 440 * 2 ** ((note - 69) / 12)


def clock(seconds):
    return np.arange(int(seconds * RATE)) / RATE


def loud(x):
    return x / (np.abs(x).max() + 1e-9)


def band(x, low=0., high=22000., order=2):
    """A filter, all at once: what is under `low` and over `high` goes away."""
    n = len(x) + 4096
    f = np.fft.rfftfreq(n, 1 / RATE)
    gain = 1 / np.sqrt(1 + (f / high) ** (2 * order))
    if low:
        gain = gain * (f / low) ** order / np.sqrt(1 + (f / low) ** (2 * order))
    return np.fft.irfft(np.fft.rfft(x, n, axis=0) * (gain if x.ndim == 1 else gain[:, None]), n, axis=0)[:len(x)]


def noise(seconds):
    return rng.uniform(-1, 1, int(seconds * RATE))


def soft(x, attack=.002, release=.01):
    """No click at either end."""
    a, r = int(attack * RATE), int(release * RATE)
    x = x.copy()
    x[:a] = (x[:a].T * np.linspace(0, 1, a)).T
    x[len(x) - r:] = (x[len(x) - r:].T * np.linspace(1, 0, r)).T
    return x


def saw(freq, t, top=9000., phase=0.):
    """A saw without the whistles of a naive one: its harmonics, up to `top`."""
    k = np.arange(1, max(2, int(top / freq) + 1))[:, None]
    return (np.sin(k * (2 * np.pi * freq * t + phase)) / k).sum(0) * .64


# ---- what is struck
@functools.cache
def kick(deep=False):
    t = clock(.3)
    body = np.sin(2 * np.pi * (50 * t + (110 if deep else 190) * (1 - np.exp(-t * 42)) / 42)) * np.exp(-t * (9 if deep else 13))
    return soft(loud(np.tanh((1.6 if deep else 3.2) * body) + (.08 if deep else .35) * band(noise(.3), 1500, 7000) * np.exp(-t * 500)), .0004, .03)


@functools.cache
def clap():
    t = clock(.32)
    hands = sum(np.where(t >= d, np.exp(-np.maximum(0, t - d) * (190 if d < .03 else 22)), 0) for d in (0, .010, .021, .030))
    snare = .55 * np.sin(2 * np.pi * (185 + 60 * np.exp(-t * 40)) * t) * np.exp(-t * 30) + .7 * band(noise(.32), 1800, 9000) * np.exp(-t * 24)
    return soft(loud(band(noise(.32), 800, 6000) * hands * 2 + snare), .0004)


@functools.cache
def snap():
    t = clock(.12)
    return soft(loud(band(noise(.12), 1700, 5200, 3) * (np.exp(-t * 90) + .5 * np.where(t > .012, np.exp(-(t - .012) * 60), 0))), .0003, .01)


@functools.cache
def hat(seconds):
    t = clock(seconds)
    metal = sum(np.sign(np.sin(2 * np.pi * f * t)) for f in (3180, 4630, 5240, 6080, 7930, 9040)) / 6 + noise(seconds)
    return soft(loud(band(metal, 7500, 16000) * np.exp(-t * (4.5 / seconds))), .0004, .004)


@functools.cache
def crash(seconds=2.6):
    return soft(loud(band(noise(seconds), 3500, 15000) * np.exp(-clock(seconds) * 2)), .001, .2)


@functools.cache
def drum():
    """A big drum in a big room."""
    t = clock(1.1)
    skin = np.sin(2 * np.pi * (62 * t + 50 * (1 - np.exp(-t * 20)) / 20)) * np.exp(-t * 4.5) + .5 * np.sin(2 * np.pi * 148 * t) * np.exp(-t * 11)
    return soft(loud(np.tanh(1.8 * skin) + .6 * band(noise(1.1), 80, 900) * np.exp(-t * 16)), .0005, .1)


@functools.cache
def knock(high=False):
    t = clock(.12)
    return soft(loud(band(noise(.12), 500 if high else 120, 2400 if high else 520) * np.exp(-t * (70 if high else 40)) + (0 if high else .8) * np.sin(2 * np.pi * 95 * t) * np.exp(-t * 30)), .0004, .01)


@functools.cache
def boom():
    t = clock(1.4)
    return soft(np.tanh(2 * np.sin(2 * np.pi * (38 * t + 60 * (1 - np.exp(-t * 9)) / 9)) * np.exp(-t * 3.2)), .001, .1)


# ---- what has a note
@functools.cache
def mallet(note, seconds=.9):
    """A wooden key: its own three partials, the high ones gone at once."""
    t, f = clock(seconds), hz(note)
    out = sum(a * np.sin(2 * np.pi * f * r * t) * np.exp(-t * d) for r, a, d in ((1, 1, 5), (3.93, .32, 14), (9.5, .1, 30)))
    return soft(loud(out + .25 * band(noise(seconds), 1500, 6000) * np.exp(-t * 300)), .0006, .05)


@functools.cache
def glass(note, seconds=2.4):
    t, f = clock(seconds), hz(note)
    out = sum(a * np.sin(2 * np.pi * f * r * t + i) * np.exp(-t * d) for i, (r, a, d) in enumerate(((1, 1, 1.6), (2, .4, 2.6), (3.01, .18, 4), (4.2, .07, 7))))
    return soft(loud(out), .004, .2)


@functools.cache
def pluck(note, seconds=2.4, bright=.55, damp=.996):
    """A string (Karplus-Strong): a burst of noise that goes round, smoothed at each turn."""
    period = int(RATE / hz(note))
    ring = np.random.default_rng(note).uniform(-1, 1, period)
    for _ in range(int((1 - bright) * 8)):
        ring = (ring + np.roll(ring, 1)) / 2
    turns = []
    for _ in range(int(seconds * RATE / period) + 1):
        turns.append(ring)
        ring = damp * (ring + np.roll(ring, 1)) / 2
    out = np.concatenate(turns)[:int(seconds * RATE)]
    return soft(loud(out * np.linspace(1, 0, len(out)) ** 1.5), .0005, .05)


@functools.cache
def wire(note, seconds, damp=.9995, bright=.5, seed=0):
    """A steel string before the amplifier, in tune: it rings as long as it is left to."""
    want = RATE / hz(note)
    period = int(want)
    ring = np.random.default_rng(int(note * 100) + seed).uniform(-1, 1, period)
    for _ in range(int((1 - bright) * 8)):
        ring = (ring + np.roll(ring, 1)) / 2
    turns = []
    for _ in range(int(seconds * RATE / period) + 2):
        turns.append(ring)
        ring = damp * (.5 * ring + .5 * np.roll(ring, 1))
    out = np.concatenate(turns)
    return np.interp(np.arange(int(seconds * RATE)) * period / want, np.arange(len(out)), out)


@functools.cache
def axe(notes, seconds, mute=False, drive=9., bend=0.):
    """An electric guitar: the strings together into the amplifier, then its loudspeaker. Played twice, left and right."""
    n = int((seconds + .08) * RATE)
    t = np.arange(n) / RATE
    takes = []
    for take in (0, 1):
        raw = sum(wire(note + (take - .5) * .06, seconds + .08, .975 if mute else .9996, .45 if mute else .6, take) for note in notes)
        if bend:                                                      # the finger shakes the string once it rings
            raw = np.interp(t + bend * np.clip((t - .12) * 6, 0, 1) * np.sin(2 * np.pi * 5.6 * t) / 5.6, t, raw)
        amp = np.tanh(drive * loud(band(raw, 90, 2200 if mute else 5000)))
        amp = np.tanh(1.5 * (amp + .25 * amp ** 2))
        box = band(amp, 85, 4300, 2) + .25 * band(amp, 1700, 3400, 1) + .5 * band(amp, 100, 420, 1)
        takes.append(loud(box) * np.where(t < seconds, 1, np.exp(-(t - seconds) * 55)))
    out = np.stack([takes[0] + .25 * takes[1], takes[1] + .25 * takes[0]], 1)
    return soft(out / 1.25, .001, .01)


@functools.cache
def snare():
    t = clock(.36)
    out = .7 * np.sin(2 * np.pi * (180 + 70 * np.exp(-t * 45)) * t) * np.exp(-t * 22) + band(noise(.36), 1300, 9500) * np.exp(-t * 17)
    return soft(loud(np.tanh(2 * out)), .0004, .02)


@functools.cache
def tom(note):
    t = clock(.45)
    f = hz(note)
    return soft(loud(np.sin(2 * np.pi * (f * t + f * .5 * (1 - np.exp(-t * 18)) / 18)) * np.exp(-t * 8) + .2 * band(noise(.45), 300, 3000) * np.exp(-t * 40)), .0005, .03)


@functools.cache
def sub(note, seconds):
    t = clock(seconds + .05)
    f = hz(note)
    return soft((np.sin(2 * np.pi * f * t) + .35 * np.sin(4 * np.pi * f * t) * np.exp(-t * 5)) * np.where(t < seconds, 1, np.exp(-(t - seconds) * 60)) / 1.3, .008, .03)


@functools.cache
def bow(note, seconds, hard=1.):
    """A short stroke of many bows."""
    t = clock(seconds + .09)
    out = sum(saw(hz(note) * d, t, 5200, i * 2.1) for i, d in enumerate((.994, 1, 1.007)))
    shape = np.minimum(1, t / .012) * np.where(t < seconds, np.exp(-t * 5), np.exp(-seconds * 5) * np.exp(-(t - seconds) * 40))
    return soft(loud(band(out, 90, 1800 + 4200 * hard, 1)) * shape, .002, .02)


@functools.cache
def brass(notes, seconds=2.2):
    """The wall of low brass of the trailers: it opens, and growls."""
    t = clock(seconds)
    out = sum(saw(hz(n) * d, t, 3200, i + n) for n in notes for i, d in enumerate((.991, 1, 1.008)))
    out = sum(band(out, 0, c) * np.exp(-((t - at) / .35) ** 2) for c, at in ((500, 0), (1100, .18), (2400, .45))) + band(out, 0, 700)
    return soft(np.tanh(2.6 * loud(out)) * np.minimum(1, t / .05) * np.exp(-np.maximum(0, t - .6) * 2.2), .01, .3)


@functools.cache
def stack(notes, seconds, top=8000., hold=.0):
    """Seven saws a little out of tune for each note, some on the left and some on the right."""
    t = clock(seconds + .06)
    out = np.zeros((len(t), 2))
    for note in notes:
        for i, cents in enumerate((0, -19, 17, -11, 9, -5, 6)):
            voice = saw(hz(note + cents / 100), t, top, rng.uniform(0, 6.28)) * (1 if i == 0 else .62)
            out[:, 0] += voice * (.7 if i == 0 else i % 2)
            out[:, 1] += voice * (.7 if i == 0 else 1 - i % 2)
    shape = np.where(t < seconds, np.exp(-t * (0 if hold else 2.5)), np.exp(-t * 2.5 * (not hold)) * np.exp(-(t - seconds) * 70))
    return soft(out / np.abs(out).max() * shape[:, None], .003, .01)


@functools.cache
def bass(note, seconds):
    t = clock(seconds + .03)
    f = hz(note)
    out = .6 * np.sin(2 * np.pi * f * t) + saw(f, t, 2400) * (.6 + .9 * np.exp(-t * 26)) + .5 * np.sign(np.sin(2 * np.pi * f * t)) * np.exp(-t * 18)
    return soft(np.tanh(1.8 * loud(band(out, 0, 2600))) * np.where(t < seconds, 1, np.exp(-(t - seconds) * 90)), .002, .02)


@functools.cache
def lead(note, seconds):
    t = clock(seconds + .08)
    f = hz(note) * (1 + .004 * np.sin(2 * np.pi * 5.5 * t))
    k = np.arange(1, int(7000 / hz(note)) + 1, 2)[:, None]
    out = (np.sin(k * 2 * np.pi * np.cumsum(f) / RATE) / k).sum(0) + .5 * saw(hz(note) * 2.003, t, 7000)
    return soft(loud(out) * np.where(t < seconds, 1, np.exp(-(t - seconds) * 50)), .004, .02)


@functools.cache
def strings(notes, seconds, top=3000.):
    t = clock(seconds + .4)
    return soft(loud(sum(saw(hz(n) * d, t, top, n + d) for n in notes for d in (.996, 1.004))), .15, .4)


def fade(x, rate):
    return (x.T * np.exp(-np.arange(len(x)) / RATE * rate)).T


def riser(seconds):
    n, x = noise(seconds), np.linspace(0, 1, int(seconds * RATE))
    out = sum(band(n, 400 + 6000 * s ** 2, 1500 + 12000 * s ** 2) * np.maximum(0, 1 - np.abs(x - s) * 7) for s in np.linspace(0, 1, 8))
    return soft((loud(out) + np.sin(2 * np.pi * np.cumsum(300 * 4 ** x) / RATE) * .25) * x ** 2, .01, .004)


def glide(low, high, seconds):
    t = clock(seconds)
    return soft(np.sin(2 * np.pi * np.cumsum(low * (high / low) ** (t / seconds)) / RATE) * np.sin(np.pi * t / seconds) ** .5)


def blip(note, seconds=.05, sharp=40, round_=False):
    t = clock(seconds)
    wave_ = np.sin(2 * np.pi * hz(note) * t)
    return soft((wave_ if round_ else np.sign(wave_)) * np.exp(-t * sharp), .001, .004)


# ---- the bands: each plays one sixteenth `s` of a bar at the level L (1 the introduction, 2 the beat, 3 everything)
def mallet_band(add, when, s, L, step, root, hand, tune, b):
    keys = hand + (hand[0] + 12, hand[1] + 12)
    if s % 2 == 0:                                                    # the hand goes up and down the chord
        add('riff', when, mallet(keys[(0, 2, 1, 3, 2, 4, 3, 1)[s // 2]] + 12), .5 if s % 4 == 0 else .32, (-.4, .4)[s // 2 % 2])
    if L >= 2:
        if s in (0, 10):
            add('bass', when, sub(root - 12, step * (5 if s == 0 else 3)), .8)
        if s in (0, 7, 10) or (L == 3 and s == 14):
            add('kick', when, kick(True), .9 if s == 0 else .6)
        if s in (4, 12):
            add('drums', when, snap(), .8)
    if L == 3:
        add('drums', when, hat(.035), (.4, .12, .26, .12)[s % 4], .3)
        for at, top in tune:
            if s == at:
                add('riff', when, mallet(top, 1.2), .7, .15)
                add('riff', when, glass(top, 1.2), .12, -.3)


def cinema_band(add, when, s, L, step, root, hand, tune, b):
    low = root - 12 if root >= 45 else root
    if L == 1 and s % 4 == 0:
        add('small', when, blip(93, .03, 160, True), .12, (-.3, .3)[s // 4 % 2])           # a clock
    if L >= 2 and s % 2 == 0 or L == 3:                               # the bows never stop
        note = (low + 12, low + 12, low + 19, low + 12, low + 24, low + 12, low + 19, low + 15)[s // 2] if L == 3 else low + 12
        add('riff', when, bow(note, step * .9, 1 if L == 3 else .45), (.5 if s % 4 == 0 else .3) * (1 if L == 3 else .75), (-.25, .25)[s % 2])
        if L == 3 and s % 2 == 0:
            add('riff', when, bow(note + 12, step * .9), .2, .4)
    if L >= 2 and s in (0, 3):
        add('kick', when, kick(True), .8 if s == 0 else .5)           # a heart
    if L == 3:
        if s in (0, 6, 10) or (s == 14 and b % 2):
            add('kick', when, drum(), .9 if s == 0 else .6, (0, .3, -.3, 0)[s // 4])
        if s == 0:
            add('pad', when, strings((tune[0][1], tune[0][1] + 12), step * 15, 5000.), .5)


def threads_band(add, when, s, L, step, root, hand, tune, b):
    keys = hand + (hand[0] + 12, hand[1] + 12)
    if L == 1:
        if s in (0, 6, 12):
            add('riff', when, pluck(keys[s // 6] + 12, 2.2, .3), .5, (-.4, 0, .4)[s // 6])
        return
    if s % 2 == 0 or L == 3:
        add('riff', when, pluck(keys[(0, 2, 4, 1, 3, 2, 4, 1, 0, 3, 4, 2, 3, 1, 4, 2)[s]], 1.4, .35 if s % 4 else .5), (.5 if s % 4 == 0 else .3), (-.5, .2, .5, -.2)[s % 4])
    if s in (0, 10):
        add('bass', when, pluck(root - 12 if root >= 45 else root, 2.6, .35, .998), 1.)
    if s in (0, 8) or (L == 3 and s == 11):
        add('kick', when, knock(), .8)
    if s in (4, 12):
        add('drums', when, knock(True), .5, .2)
    if L == 3:
        for at, top in tune:
            if s == at:
                add('riff', when, pluck(top, 1.8, .7), .7)


def guitar_band(add, when, s, L, step, root, hand, tune, b):
    five = (root, root + 7, root + 12)                                # the chord of rock: the note, its fifth, its octave
    if L == 1:
        if s % 2 == 0:
            add('riff', when, axe((root,), step * 1.2, True, 5.), .8 if s % 4 == 0 else .55)
        return
    steps = [at for at, _ in tune]
    if L == 2:
        if s % 2 == 0:                                                # the hand rests on the strings: short and dry
            add('riff', when, axe(five[:2], step * 1.3, True), 1.1 if s in (0, 6, 12) else .75)
        if s in (0, 8, 10):
            add('kick', when, kick(), .9)
        if s == 12:
            add('drums', when, snare(), .5)
    else:
        if s in steps:                                                # the chords ring, each until the next one
            long = (steps + [16])[steps.index(s) + 1] - s
            add('riff', when, axe(five, step * (long - .25)), .75)
            add('lead', when, axe((dict(tune)[s],), step * (long - .2), False, 12., .004), .6)
        if s in (0, 6, 8, 10) or (s == 15 and b % 2):
            add('kick', when, kick(), 1)
        if s in (4, 12):
            add('drums', when, snare(), .9)
        if s == 0 and b % 2 == 0:
            add('drums', when, crash(1.8), .3, -.3)
    if s % 2 == 0:
        add('drums', when, hat(.1 if L == 3 else .05), .35 if s % 4 == 0 else .22, .3)
    if s in ((0, 6, 8, 11, 14) if L == 3 else (0, 8)):
        add('bass', when, bass(root - 12, step * 2.2), .9)


def dance_band(add, when, s, L, step, root, hand, tune, b):
    low = root - 12 if root >= 45 else root
    if L >= 2 and s % 4 == 0:
        add('kick', when, kick(), 1)
    if L == 3 and s in (4, 12):
        add('drums', when, clap(), .7)
    if L >= 2 and s % 4 == 2:
        add('drums', when, hat(.16), .42 if L == 3 else .3, .1)
        add('bass', when, bass(low, round(step * 1.6, 4)), .9)
    add('drums', when, hat(.04), (.2, .08, .0, .1)[s % 4] * (1 if L > 1 else .7), -.2)
    if L == 3 and s in (7, 15):
        add('bass', when, bass(low + 12, round(step * .8, 4)), .6)
    for at, top in tune:
        if s == at:
            add('riff' if L == 3 else 'dull', when, stack(hand + (top,), round(step * 1.5, 4), 8000. if L == 3 else 2600.), .5)
            if L == 3:
                add('riff', when, lead(top + 12, round(step * 1.5, 4)), .16, .3)
    if s == 0:
        add('pad', when, strings(hand + (hand[0] + 12,), step * 15), .3)


def cut_hit(style, add, c, hand, beat):
    """The thread is cut: two beats of held breath, then the loudest moment of the film."""
    step, low = beat / 4, hand[0] - 24
    if style == 'guitar':
        for i in range(8):                                            # the drummer goes down the toms, the pick goes down the string
            add('drums', c - 2 * beat + i * step, snare() if i < 4 else tom((57, 53, 48, 43)[i - 4]), .45 + .06 * i, (-.4 + i * .1))
        add('hits', c - 2 * beat, np.tanh(3 * glide(2600, 260, 2 * beat) * (1 + noise(2 * beat)[:int(2 * beat * RATE)])) * np.linspace(.2, 1, int(2 * beat * RATE)), .16)
        add('hits', c, axe((33, 40, 45, 52, 57), 2.4, False, 12.), 1.)
        add('kick', c, kick(), 1)
        add('kick', c, boom(), .7)
        add('drums', c, crash(), .6)
        return
    if style == 'cinema':
        add('hits', c - min(3 * beat, c), riser(min(3 * beat, c)), .25)
        for i in range(3):
            add('kick', c - 2 * beat + i * 2 * step * (1 + .0 * i), drum(), .35 + .15 * i, (-.3, .3, 0)[i])
        add('hits', c, brass((low, low + 7, low + 12, hand[1] - 12)), 1.)
        add('kick', c, drum(), 1)
        add('kick', c, boom(), 1)
        return
    if style == 'threads':
        for i in range(6):                                            # the string is pulled tighter and tighter
            add('riff', c - 2 * beat + i * step * 1.25, pluck(hand[i % 3] + 12 + i, .5, .9), .3 + .08 * i, (-1) ** i * .3)
        for i, n in enumerate((hand[0] + 1, hand[0], hand[0] - 12)):  # then it snaps: three strings that do not agree
            add('hits', c, pluck(n, 3, .95, .990), .8, (i - 1) * .4)
        add('hits', c, band(noise(.09), 800, 9000) * np.exp(-clock(.09) * 60), .6)
        add('kick', c, boom(), .5)
        return
    if style == 'mallet':
        for i in range(8):                                            # the keys run up to the cut
            add('riff', c - 2 * beat + i * step, mallet((hand + (hand[0] + 12,))[i % 4] + 12 + 12 * (i // 4), .4), .3 + .06 * i, (-1) ** i * .3)
        add('hits', c - beat * 2, riser(beat * 2), .12)
        add('hits', c, loud(sum(mallet(n + o, 1.6) for n in hand for o in (0, 12, 24))), .9)
        add('hits', c, glass(hand[2] + 12), .3)
        add('drums', c, clap(), .7)
        add('kick', c, boom(), .8)
        return
    add('hits', c - min(4 * beat, c), riser(min(4 * beat, c)), .3)
    for i in range(12):                                               # the roll: sixteenths, then twice as fast, louder and louder
        add('drums', c - 2 * beat + (i * step if i < 4 else 4 * step + (i - 4) * step / 2), clap(), .12 + .045 * i, (-1) ** i * .15)
    add('hits', c, stack(hand + tuple(n + 12 for n in hand) + (hand[0] - 12,), .5, 9000.), .75)
    add('kick', c, boom(), .9)
    add('hits', c, crash(), .4)


def last_hit(style, add, when, hand):
    low = hand[0] - 24
    if style == 'guitar':
        add('hits', when, axe((low + 12, low + 19, low + 24), .22), .9)    # one chord, stopped with the hand
        add('kick', when, kick(), 1)
        add('drums', when, snare(), .8)
    elif style == 'cinema':
        add('hits', when, brass((low, low + 7, low + 12), 1.4), .7)
        add('kick', when, drum(), 1)
    elif style == 'threads':
        for i, n in enumerate((low + 12,) + hand + (hand[0] + 12,)):
            add('hits', when + i * .018, pluck(n, 2.4, .8), .6, (i - 2) * .2)
        add('kick', when, knock(), .9)
    elif style == 'mallet':
        add('hits', when, loud(sum(mallet(n + o, 1.4) for n in hand for o in (0, 12))), .8)
        add('bass', when, sub(low, .5), .8)
        add('drums', when, snap(), .8)
    else:
        add('hits', when, stack((low + 12,) + hand + (hand[0] + 12,), .35, 9000.), .8)
        add('kick', when, kick(), 1)
        add('hits', when, crash(1.6), .25)


def jingle_guitar(add, times):
    """The brand, by the whole band: F sharp, A, a B in passing, E, then D. The four notes of the logo fall when its parts
    are drawn; the drums and the B fill the beat between them, which is the one of the drawing (about 170 a minute)."""
    nodes, c = times['node'][:3], times['check']
    g = c - nodes[2]                                                  # one beat
    for i in (0, 1):
        add('logo', times['brace'] + i * .09, axe((38,), .12, True, 6.), .5)
    add('logo', times['brace'], kick(), .8)
    for i in (2, 1):                                                  # two strokes on the closed hat count the band in
        add('logo', nodes[0] - i * g / 2, hat(.05), .35, .3)
    line = [(nodes[0], JINGLE[0], 38, kick), (nodes[1], JINGLE[1], 38, snare), (nodes[2] - g, 71, 43, kick), (nodes[2], JINGLE[2], 45, snare)]
    for i, (when, note, low, hit) in enumerate(line):
        until = (line[i + 1][0] if i < 3 else c) - when
        add('logo', when, axe((note,), until - .02, False, 12., .003), .6)
        add('logo', when, axe((note + 12,), until - .02, False, 12., .003), .22, .4)     # a second guitar, an octave above
        add('logo', when, axe((low, low + 7, low + 12), min(until, g) * .6), .7)           # the chord under it, stopped short
        add('logo', when, bass(low - 12, min(until, g) * .8), .5)
        add('logo', when, hit(), .85)
        add('logo', when + g / 2, hat(.05), .3, .3)
    add('logo', nodes[1] + g, hat(.12), .35, .3)
    for i in (1, 2, 3):                                               # the snare runs into the last note
        add('logo', nodes[2] + i * g / 4, snare(), .3 + .15 * i, (-.3, 0, .3)[i - 1])
    add('logo', c, fade(axe((JINGLE[3],), 3.2, False, 12., .006), .7), .55)
    add('logo', c, fade(axe((JINGLE[3] + 12,), 3.2, False, 12., .006), .9), .25, .4)
    add('logo', c, fade(axe((38, 45, 50, 57, 62), 3.2, False, 10.), .8), 1.1)
    add('logo', c, bass(26, 1.2), .6)
    add('logo', c, kick(), 1)
    add('logo', c, boom(), .5)
    add('logo', c, fade(crash(2.4), .6), .4)


def jingle(add, times):
    """The brand: the two braces close, three notes for the three points of the graph, the fourth when the check is drawn.
    Always the same notes, the same string and the same glass, whatever was playing before."""
    for i, n in enumerate((38, 45)):
        add('logo', times['brace'] + i * .06, pluck(n, 2.2, .3, .997), .5, (-.5, .5)[i])
    add('logo', times['brace'] - .35, glide(90, 180, .4), .18)
    for i, when in enumerate(times['node'][:3]):
        add('logo', when, pluck(JINGLE[i], 2.4, .7), .75, (-.45, .45, 0)[i])
        add('logo', when, glass(JINGLE[i], 2), .45, (-.45, .45, 0)[i])
    c = times['check']
    add('logo', c, pluck(JINGLE[3], 3.2, .8, .998), .9)
    add('logo', c, glass(JINGLE[3], 3.4), .6)
    add('logo', c, glass(JINGLE[3] + 12, 3), .15)
    for i, n in enumerate((38, 50, 57, 62, 66)):                      # D major opens under the last note
        add('logo', c + i * .014, pluck(n, 3.4, .5, .998), .6, (i - 2) * .25)
    add('logo', c, fade(strings((38, 50, 57, 62, 66), 2.2, 2200.), 1.1), .5)
    add('logo', c, fade(sub(38, 1.1), 2.5), .5)
    for i, n in enumerate((90, 93)):                                  # two sparks, very high
        add('logo', c + .13 + i * .11, glass(n, 1.4), .1, (.5, -.5)[i])


def tempo(events, style, asked=None):
    """(beats a minute, a moment that opens a bar): the cuts on the first beat of a bar, the logo on a beat."""
    cuts = [w for w, k, *_ in events if k == 'cut'] or [events[0][0]]
    other = [w for w, k, *_ in events if k in ('brace', 'proof')]
    best = None
    for bpm in [asked] if asked else np.arange(*TEMPO[style], .05):
        beat = 60 / bpm
        off = lambda w, n: abs((w - cuts[0] + n * beat / 2) % (n * beat) - n * beat / 2)
        cost = sum(3 * off(w, 4) ** 2 for w in cuts) + sum(off(w, 1) ** 2 for w in other)
        if best is None or cost < best[0]:
            best = (cost, float(bpm))
    return best[1], cuts[0]


MIX = {  # kick, drums, bass, riff, pad, hits, how much the kick pushes the rest down, the room
    'guitar': (.6, .9, .45, 1.1, 0, 1.3, 0, 1.0), 'mallet': (.55, .9, .45, 1.5, .6, 1.3, .25, 1.6), 'cinema': (.7, .8, .4, 1.6, 1.1, 1.5, .1, 2.6),
    'threads': (.9, .8, 1.1, 1.3, .6, 1.3, 0, 2.2), 'dance': (.5, 1.1, .34, 2.6, 1.2, 1.6, .45, 2.4)}


def score(spec, style='guitar'):
    band_ = {'guitar': guitar_band, 'mallet': mallet_band, 'cinema': cinema_band, 'threads': threads_band, 'dance': dance_band}[style]
    length, events = spec['length'], sorted(spec['events'], key=lambda e: e[0])
    bpm, anchor = tempo(events, style, spec.get('bpm'))
    beat = 60 / bpm
    step = beat / 4
    size = int((length + 4) * RATE)
    bus = {name: np.zeros((size, 2)) for name in ('kick', 'drums', 'bass', 'riff', 'lead', 'dull', 'pad', 'hits', 'small', 'logo')}

    def add(name, when, sound, level, side=0.):
        i = int(round(when * RATE))
        if i < 0:
            sound, i = sound[-i:], 0
        sound = sound[:max(0, size - i)]
        if sound.ndim == 1:
            sound = np.stack([sound * (1 - max(0, side)), sound * (1 + min(0, side))], 1)
        bus[name][i:i + len(sound)] += sound * level

    times = {k: [e[0] for e in events if e[1] == k] for k in ('cut', 'brace', 'check', 'node')}
    brace = times['brace'][0] if times['brace'] else length
    final = anchor + round((brace - anchor) / beat) * beat            # the band stops there, on a beat, and the brand speaks
    GO = {'cut': 3, 'proof': 3}

    def level(when):
        """0 the end, -1 the breath before a cut, 1 the introduction, 2 the beat is there, 3 everything."""
        if when >= final - .01:
            return 0
        if any(c - 2 * beat - .01 <= when < c - .01 for c in times['cut']):
            return -1
        past = [GO.get(k, 2) for w, k, *_ in events if k in ('cut', 'proof', 'thread', 'open', 'groove') and w <= when + .01 and (w > .5 or k == 'groove')]
        return past[-1] if past else 1

    def chord(b):
        start = anchor + b * 4 * beat
        if final - 4 * beat - .01 <= start < final:                   # the way home: G, then A major on the last hit
            return ROUND[3]
        return ROUND[b % 4]

    def hand_at(when):
        return chord(int(np.floor((when - anchor) / (4 * beat) + .01)))[1]

    for b in range(int(np.floor(-anchor / (4 * beat))), int((length - anchor) / (4 * beat)) + 1):
        for s in range(16):
            when = anchor + b * 4 * beat + s * step
            if -.01 <= when < length and level(when) >= 1:
                band_(add, when, s, level(when), step, *chord(b), b)
    for c in times['cut']:
        cut_hit(style, add, c, hand_at(c), beat)
    if times['brace']:
        if final > 1.5:
            last_hit(style, add, final, LAST[1])
        (jingle_guitar if style == 'guitar' else jingle)(add, {'brace': brace, 'node': times['node'][-3:], 'check': times['check'][0]})
    for when, kind, *rest in events:
        n = rest[0] if rest else 0
        if when >= brace:
            continue
        if kind == 'open' and when > .5 or kind == 'proof':
            last_hit(style, add, when, hand_at(when))
        elif kind == 'thread':
            add('small', when, glide(300 * (1 + n / 4), 1200 * (1 + n / 4), .28), .1, -.3)
        elif kind == 'glow':
            add('small', when, blip(hand_at(when)[int(rng.integers(3))] + 24, .09, 25, True), .07, rng.uniform(-.6, .6))
        elif kind == 'key':
            add('small', when, blip(96, .025, 130), .04, rng.uniform(-.3, .3))
        elif kind == 'count':                                         # the score goes up, as in an arcade
            add('small', when, blip(72 + n % 24, .05, 40, style != 'dance'), .07, .2)
        elif kind == 'drop':
            add('small', when, glide(900, 90, .3), .2)
        elif kind == 'print':
            t = clock(rest[0] if rest else .3)
            add('small', when, soft(band(noise(len(t) / RATE), 1200, 5000) * (np.sin(2 * np.pi * 38 * t) > -.4), .003), .12, .25)
        elif kind == 'drift':
            for i, note in enumerate(hand_at(when)[1::-1]):
                add('small', when + i * step * 2, glass(note + 12, .8), .25, -.2 + .4 * i)
        elif kind == 'node':
            add('small', when, blip((76, 79, 84)[n], .2, 12, True), .08, (n - 1) * .4)

    g = dict(zip(('kick', 'drums', 'bass', 'riff', 'pad', 'hits', 'duck', 'room'), MIX[style]))
    if style == 'dance':                                              # the echo of the riff, three sixteenths later, from the other side
        d = int(3 * step * RATE)
        for name in ('riff', 'dull'):
            for i, e in ((1, .28), (2, .12)):
                bus[name][i * d:] += e * bus[name][:-i * d, ::(-1) ** i].copy()
        bus['riff'] += 1.3 * band(bus['dull'], 0, 2200)
    # one room for all that is not low
    bus['riff'] += bus['lead'] + .3 * np.roll(bus['lead'][:, ::-1], int(3 * step * RATE), 0)      # the solo has its echo
    wet = bus['riff'] * g['riff'] + bus['hits'] * g['hits'] + .5 * bus['drums'] * g['drums'] + bus['small'] + 1.5 * bus['logo']
    t = clock(2.2)
    room = np.stack([band(noise(2.2), 500, 7000) * np.exp(-t * (3 if style in ('cinema', 'threads') else 4.5)) for _ in (0, 1)], 1)
    n = size + len(room)
    wet = np.fft.irfft(np.fft.rfft(wet, n, axis=0) * np.fft.rfft(room, n, axis=0), n, axis=0)[:size] / np.sqrt((room ** 2).sum(0)).mean() * .16 * g['room']
    duck = np.ones(size)
    dip = 1 - g['duck'] * np.exp(-clock(beat * .9) * 11)
    beats = anchor + np.arange(int(np.floor(-anchor / beat)), int((length - anchor) / beat) + 1) * beat
    for when in beats[beats >= 0]:
        if level(when) >= 2:
            k = int(when * RATE)
            duck[k:k + len(dip)] = np.minimum(duck[k:k + len(dip)], dip[:max(0, size - k)])
    music = bus['kick'] * g['kick'] + bus['drums'] * g['drums'] + bus['small'] * 1.6 + (bus['bass'] * g['bass'] + bus['riff'] * g['riff'] + bus['pad'] * g['pad'] + bus['hits'] * g['hits'] + wet) * duck[:, None]
    music = band(music, 30) + (.8 if style == 'dance' else .35) * band(music, 5000)
    music = np.tanh(1.6 * music / np.quantile(np.abs(music), .999)) * .85
    out = (music + bus['logo'] * .8)[:int(length * RATE)]              # the brand at the same level in every film
    out *= np.minimum(1, (len(out) - np.arange(len(out))) / RATE / .5)[:, None]
    return np.tanh(out), bpm


def main():
    spec, film, target, *style = sys.argv[1:]
    with open(spec) as fh:
        mixed, bpm = score(json.load(fh), *style)
    with tempfile.NamedTemporaryFile(suffix='.wav') as wav:
        def write(sound):
            with wave.open(wav.name, 'wb') as fh:
                fh.setparams((2, 2, RATE, 0, 'NONE', ''))
                fh.writeframes((sound * 32767).astype('<i2').tobytes())

        # measured first, then one gain for the whole film, rounded at the top: the level does not move during it
        write(mixed)
        seen = json.loads(re.search(r'\{[^{}]*\}', subprocess.run(['ffmpeg', '-i', wav.name, '-af', 'loudnorm=print_format=json', '-f', 'null', '-'],
                                                                  capture_output=True, text=True, check=True).stderr)[0])
        write(np.tanh(mixed * 10 ** (min(9., -14 - float(seen['input_i'])) / 20) / .8) * .8)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', film, '-i', wav.name, '-map', '0:v', '-map', '1:a', '-c:v', 'copy',
                        '-ar', '48000', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', target], check=True)
    print(f'{target}: {bpm:.1f} beats a minute')


if __name__ == '__main__':
    main()
