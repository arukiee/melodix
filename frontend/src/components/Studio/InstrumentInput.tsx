import { useEffect, useRef, useState } from 'react';
import { liveNoteDetector } from '../../services/liveNoteDetector';
import { midiKey, noteEvent, type NoteEvent } from '../../services/inputSource';
import { noteFromMidi, noteFromName } from '../../services/pianoNotes';

export function InstrumentInput({ melody, onEvent, onRelease }: {
  melody: boolean;
  onEvent: (event: NoteEvent) => void;
  onRelease: (pitch: number) => void;
}) {
  const [source, setSource] = useState('keys');
  const [error, setError] = useState('');
  const callbacks = useRef({ onEvent, onRelease });
  callbacks.current = { onEvent, onRelease };
  const selected = source === 'mic' && !melody ? 'keys' : source;

  useEffect(() => {
    if (source === 'mic' && selected === 'keys') setSource('keys');
    let disposed = false;
    const fail = (message: string) => {
      if (!disposed) { setSource('keys'); setError(message); }
    };
    if (selected === 'mic') {
      const unsubscribe = liveNoteDetector.subscribe((name, _hz, _clarity, onset) => {
        const note = noteFromName(name);
        if (note) callbacks.current.onEvent({ ...noteEvent(name, note.midi, 64, 'microphone'), onset });
      });
      void liveNoteDetector.startListening().catch(error => fail(error.message));
      return () => { disposed = true; unsubscribe(); liveNoteDetector.stopListening(); };
    }
    if (selected !== 'midi') return;
    const held = new Set<number>();
    const receive = (message: MIDIMessageEvent) => {
      const key = message.data && midiKey(message.data, held);
      if (!key) return;
      if (!key.down) return callbacks.current.onRelease(key.pitch);
      const { name } = noteFromMidi(key.pitch);
      callbacks.current.onEvent({ ...noteEvent(name, key.pitch, key.velocity, 'midi'), onset: message.timeStamp });
    };
    let port: MIDIInput | undefined;
    if (!navigator.requestMIDIAccess) fail('MIDI is unavailable in this browser. Use the keyboard.');
    else navigator.requestMIDIAccess().then(access => {
      if (disposed) return;
      port = access.inputs.values().next().value;
      if (!port) return fail('Connect a MIDI keyboard and select MIDI again.');
      port.addEventListener('midimessage', receive);
    }).catch(() => fail('MIDI access unavailable. Use the keyboard.'));
    return () => {
      disposed = true;
      port?.removeEventListener('midimessage', receive);
      held.forEach(pitch => callbacks.current.onRelease(pitch));
    };
  }, [selected, source]);

  return <div>
    <label>Input <select value={selected} onChange={event => { setError(''); setSource(event.target.value); }}>
      <option value="keys">Laptop or on-screen piano</option>
      <option value="midi">MIDI keyboard</option>
      {melody && <option value="mic">Microphone · melody only</option>}
    </select></label>
    {error && <p role="alert">{error}</p>}
  </div>;
}
