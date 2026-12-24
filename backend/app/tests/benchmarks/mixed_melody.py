"""Original synthetic mixes and paired lead MIDI. No downloaded recordings or reference stems."""
from pathlib import Path
import sys

import numpy as np
import pretty_midi
import soundfile as sf

from recorded_piano import measure

# BPM, melody pitch/start/length in beats, bass roots and vowel formants.
SONGS = {
    "Lantern Lane": (100, [(64, .5, .7), (64, 1.5, .65), (67, 2.5, 1), (69, 4, .7),
                            (66, 6, .65), (62, 7, .55), (64, 8, 1.25)], [36, 38, 40], [730, 1200, 2500]),
    "Copper Rain": (120, [(69, 1, .6), (72, 2, .5), (71, 3, .7), (71, 4, .7),
                          (67, 6.5, 1), (65, 8, .6), (69, 9, .7), (64, 10, 1)], [33, 36, 38], [480, 1750, 2600]),
    "Harbor Glass": (112, [(72, .75, .6), (69, 1.5, .5), (67, 2.25, .7), (67, 3.25, .6),
                          (64, 6, 1.25), (69, 8, .45), (72, 9, .65), (74, 10, .75)], [36, 33, 38], None),
    "Window Ferry": (84, [(57, .5, .8), (60, 1.5, .75), (62, 2.5, .5), (60, 3.25, .5),
                          (55, 5, .7), (55, 6, .75), (57, 7.5, 1.1)], [29, 31, 33], [600, 1050, 2450]),
}


# A 16-bar A/B/C/A' instrumental. Four bars per section with a breath at the end.
sections = [
    [60, 62, 65, 65, 69, 67, 65, 62, 60, 64],
    [69, 72, 74, 72, 67, 69, 69, 67, 65, 64],
    [57, 60, 62, 60, 57, 55, 55, 57, 60, 64],
    [60, 62, 65, 65, 69, 72, 69, 67, 64, 60],
]
rhythm = [(0, .8), (1, .65), (2, 1.2), (4, .65), (5, .85), (6, .6),
          (7, 1.65), (10, .7), (11, .85), (12, 2)]
SONGS["Paper Kites"] = (88, [(p, 16*i+start, length) for i, pitches in enumerate(sections)
                            for p, (start, length) in zip(pitches, rhythm)],
                        [36, 41, 38, 31, 33, 36, 41, 40, 29, 33, 31, 36, 36, 41, 31, 36], None)


def render(folder, title):
    bpm, lead, roots, formants = SONGS[title]
    beat, sr = 60 / bpm, 44100
    beats = 4 * len(roots)
    mix = np.zeros(round(beats * beat * sr))
    rng = np.random.default_rng(bpm)
    midi = pretty_midi.PrettyMIDI(initial_tempo=bpm, resolution=960)
    voice = pretty_midi.Instrument(53)
    midi.instruments.append(voice)

    def add(start, signal):
        i = round(start * sr)
        mix[i:i+len(signal)] += signal

    for pitch, start, length in lead:
        t = np.arange(round(sr * beat * length)) / sr
        hz = pretty_midi.note_number_to_hz(pitch)
        phase = 2*np.pi*hz*t + .38*np.sin(2*np.pi*5*t)
        tone = np.zeros_like(t)
        for h in range(1, 16) if formants else ():
            weight = sum(np.exp(-((h*hz-f)/175)**2) for f in formants)
            tone += (0.35 + weight) * np.sin(h*phase) / h
        if not formants:
            # A separate plucked lead and a competing arpeggio, including during lead rests.
            tone = (.8*np.sin(phase) + .24*np.sin(2*phase)) * np.exp(-3*t)
        add(start*beat, .42*tone*np.clip(np.minimum(t, t[-1]-t)/.025, 0, 1))
        voice.notes.append(pretty_midi.Note(96, pitch, start*beat, (start+length)*beat))

    for i in range(beats):
        t = np.arange(round(.9*beat*sr))/sr
        root = pretty_midi.note_number_to_hz(roots[i//4])
        pad = sum(np.sin(2*np.pi*t*root*2**(n/12)) for n in [12, 16, 19])
        add(i*beat, .11*np.sin(2*np.pi*root*t)*np.exp(-3*t) + .035*pad*np.sin(np.pi*t/t[-1]))
        if not formants:
            add(i*beat, .15*np.sin(2*np.pi*t*root*2**([12, 19, 16, 19][i%4]/12))*np.exp(-4*t))
        drum = rng.normal(size=len(t)) if i%2 else np.sin(2*np.pi*t*68)
        add(i*beat, .09*drum*np.exp(-32*t))
    path = folder / (title + ".wav")
    sf.write(path, mix / np.max(abs(mix)) * .85, sr)
    midi.write(str(path.with_suffix(".mid")))
    ref = [(n.pitch, n.start, n.end) for n in pretty_midi.PrettyMIDI(str(path.with_suffix(".mid"))).instruments[0].notes]
    assert np.allclose(ref, [(p, a*beat, (a+b)*beat) for p, a, b in lead], atol=.001)
    return path, ref


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    folder.mkdir(exist_ok=True, parents=True)
    for title in sys.argv[2:] or SONGS:
        clip, ref = render(folder, title)
        print(title, SONGS[title][0], ref, flush=True)
        measure(clip, folder, ref, check_lead=True)
