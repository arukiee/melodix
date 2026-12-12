import { useEffect, useRef, useState } from 'react';
import * as Tone from 'tone';
import { FocusKeyboard } from './Studio/FocusKeyboard';
import { noteFromMidi } from '../services/pianoNotes';
import { scoreSong, type SongNoteResult, type SongScore } from '../services/songScoring';
import { pingPracticeActivity } from '../services/practiceActivity';

export interface CourseSong {
  id: string;
  title: string;
  bpm: number;
  time_signature: { numerator: number; denominator: number };
  golden_midi: Array<{ midi: number; start_ms: number; duration_ms: number }>;
}

export function SongPlayer({ song, onScore }: {
  song: CourseSong;
  onScore: (score: SongScore) => void;
}) {
  const [started, setStarted] = useState(false);
  const [midiStatus, setMidiStatus] = useState('');
  const [handledCount, setHandledCount] = useState(0);
  const startTime = useRef(0);
  const pointer = useRef(0);
  const results = useRef<Array<SongNoteResult | undefined>>([]);
  const timers = useRef<number[]>([]);
  const completed = useRef(false);
  const finishing = useRef(false);
  const startedRef = useRef(false);
  const synth = useRef<Tone.Synth | null>(null);
  const midiAccess = useRef<MIDIAccess | null>(null);
  const playInputRef = useRef<(midi: number) => void>(() => undefined);

  const finishIfReady = async () => {
    if (completed.current || finishing.current || results.current.some(result => result === undefined)) return;
    finishing.current = true;
    completed.current = true;
    setStarted(false); startedRef.current = false;
    Tone.Transport.stop(); Tone.Transport.cancel();
    onScore(scoreSong(results.current as SongNoteResult[]));
  };

  const record = (index: number, result: SongNoteResult) => {
    if (results.current[index]) return;
    results.current[index] = result;
    setHandledCount(count => count + 1);
    void finishIfReady();
  };

  const playInput = (midi: number) => {
    if (!startedRef.current || completed.current) return;
    const now = performance.now() - startTime.current;
    while (pointer.current < song.golden_midi.length && now > song.golden_midi[pointer.current].start_ms + 150) {
      const missedIndex = pointer.current++;
      window.clearTimeout(timers.current[missedIndex]);
      record(missedIndex, { pitch_match: false, timing_match: false, missed: true });
    }
    const index = pointer.current;
    const target = song.golden_midi[index];
    if (!target || now < target.start_ms - 150 || Math.abs(now - target.start_ms) > 150) return;
    pointer.current += 1;
    window.clearTimeout(timers.current[index]);
    record(index, { pitch_match: midi === target.midi, timing_match: Math.abs(now - target.start_ms) <= 100 });
  };
  playInputRef.current = playInput;

  const startSong = async () => {
    if (startedRef.current || !song.golden_midi.length) return;
    await Tone.start();
    Tone.Transport.stop(); Tone.Transport.cancel(); Tone.Transport.position = 0; Tone.Transport.bpm.value = song.bpm;
    synth.current ??= new Tone.Synth().toDestination();
    Tone.Transport.scheduleRepeat(time => synth.current?.triggerAttackRelease('C6', '32n', time), '4n');
    Tone.Transport.start('+0.5');
    startTime.current = performance.now() + 500;
    pointer.current = 0; completed.current = false; finishing.current = false; results.current = Array(song.golden_midi.length);
    setHandledCount(0); setStarted(true); startedRef.current = true;
    timers.current = song.golden_midi.map((note, index) => window.setTimeout(() => {
      if (!results.current[index]) {
        if (pointer.current === index) pointer.current += 1;
        record(index, { pitch_match: false, timing_match: false, missed: true });
      }
    }, 500 + note.start_ms + 150));
  };

  const connectMidi = async () => {
    if (!navigator.requestMIDIAccess) { setMidiStatus('Web MIDI is not available in this browser.'); return; }
    try {
      const access = await navigator.requestMIDIAccess();
      midiAccess.current = access;
      access.inputs.forEach(input => {
        input.onmidimessage = event => {
          const data = event.data;
          if (!data) return;
          const [status, midi, velocity] = data;
          const command = status & 0xf0;
          if (command === 0x90 && velocity > 0) {
            pingPracticeActivity();
            playInputRef.current(midi);
            synth.current?.triggerAttackRelease(noteFromMidi(midi).name, '8n');
          } else if (command === 0x80 || (command === 0x90 && velocity === 0)) synth.current?.triggerRelease();
        };
      });
      setMidiStatus(`Connected ${access.inputs.size} MIDI input${access.inputs.size === 1 ? '' : 's'}.`);
    } catch { setMidiStatus('MIDI access was not granted.'); }
  };

  useEffect(() => () => {
    timers.current.forEach(window.clearTimeout);
    startedRef.current = false;
    midiAccess.current?.inputs.forEach(input => { input.onmidimessage = null; });
    Tone.Transport.stop(); Tone.Transport.cancel();
    synth.current?.dispose(); synth.current = null;
  }, []);

  return <section style={{ display: 'grid', gap: 14 }}>
    <p>Play the notes in time. {handledCount}/{song.golden_midi.length} notes checked.</p>
    <div style={{ display: 'flex', gap: 8 }}>
      <button type="button" disabled={started} onClick={() => void startSong()}>{started ? 'Song playing' : 'Start song'}</button>
      <button type="button" onClick={() => void connectMidi()}>Connect MIDI keyboard</button>
    </div>
    {midiStatus && <p role="status">{midiStatus}</p>}
    <FocusKeyboard notes={[]} midiRange={{ start: 60, end: 84 }} onNotePlay={() => undefined} onPianoNote={note => playInput(note.midi)} />
  </section>;
}
