/** Piano-roll editor for a learner's own converted song: fix wrong pitches, timing, lengths and missing notes. */
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { phraseStarts } from '../services/phraseWindow';
import { songNotesApi } from '../api/songNotes';
import { audioEngine } from '../services/audioEngine';
import {
  addNote, fromServer, gridSeconds, HIGHEST_MIDI, LOWEST_MIDI, moveNote, overlappingKeys, replaceNote, resizeNote,
  sortNotes, suggestLeft, toServer, UNSURE_CONFIDENCE, type EditorNote,
} from '../services/noteEditor';
import { BLACK_PITCH_CLASSES, noteFromMidi } from '../services/pianoNotes';
import styles from './NoteEditor.module.css';

const ROW = 14;
const GUTTER = 46;
type Drag = { mode: 'move' | 'resize'; base: EditorNote; before: EditorNote[]; x: number; y: number; moved: boolean };

export function NoteEditor() {
  const { songId = '' } = useParams();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const phrase = Number(params.get('phrase') || 1);
  const [fifths, setFifths] = useState(false);
  const [copy, setCopy] = useState(false);
  const [original, setOriginal] = useState<EditorNote[]>([]);
  const [reviewed, setReviewed] = useState(false);
  const [title, setTitle] = useState('');
  const [bpm, setBpm] = useState(100);
  const [notes, setNotes] = useState<EditorNote[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [history, setHistory] = useState<EditorNote[][]>([]);
  const [dirty, setDirty] = useState(false);
  const [checked, setChecked] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [message, setMessage] = useState<{ text: string; error?: boolean } | null>(null);
  const [saving, setSaving] = useState(false);
  const [pxPerBeat, setPxPerBeat] = useState(64);
  const [handView, setHandView] = useState<'both' | 'RIGHT' | 'LEFT'>('both');
  const [playhead, setPlayhead] = useState<number | null>(null);
  const rollRef = useRef<HTMLDivElement>(null);
  const gridRef = useRef<HTMLDivElement>(null);
  const dragRef = useRef<Drag | null>(null);
  const voices = useRef<{ stop(): void }[]>([]);
  const playRef = useRef<{ timers: number[]; frame: number | null }>({ timers: [], frame: null });

  useEffect(() => {
    let active = true;
    songNotesApi.get(songId).then(data => {
      if (!active) return;
      setTitle(data.title);
      setBpm(data.bpm);
      setChecked(data.checked);
      setCopy(data.phrase_copy);
      let loaded = fromServer(data.notes);
      if (data.phrase_copy) {
        const starts = phraseStarts(loaded.map(n => ({relative_time: n.start})));
        const first = starts[phrase - 1];
        if (first === undefined) return setLoadError('This phrase is unavailable.');
        const origin = loaded[first].start;
        loaded = loaded.slice(first, starts[phrase]).map(n => ({
          ...n, start: +(n.start - origin).toFixed(6), end: +(n.end - origin).toFixed(6),
        }));
      }
      setOriginal(loaded);
      setNotes(loaded);
      setHistory([]);
      setSelected(null);
      setReviewed(false);
      setDirty(false);
    }).catch(error => {
      if (active) setLoadError(error?.response?.status === 404
        ? 'Only songs you converted yourself can be edited, and this one has no notes yet.'
        : 'Could not load the notes. Check that the app server is running.');
    });
    return () => { active = false; };
  }, [songId, phrase]);

  const beat = 60 / bpm;
  const pxPerSec = pxPerBeat / beat;
  const grid = gridSeconds(bpm);
  const [lo, hi] = useMemo(() => {
    const pitches = notes.map(note => note.midi);
    const low = Math.max(LOWEST_MIDI, Math.min(48, ...pitches) - 4);
    const high = Math.min(HIGHEST_MIDI, Math.max(84, ...pitches) + 4);
    return [low, high];
  }, [notes]);
  const songEnd = notes.reduce((end, note) => Math.max(end, note.end), 0);
  const totalSeconds = Math.max(16 * beat, songEnd + 8 * beat);
  const width = GUTTER + totalSeconds * pxPerSec;
  const overlaps = useMemo(() => overlappingKeys(notes), [notes]);
  const unsure = notes.filter(note => note.confidence !== null && note.confidence < UNSURE_CONFIDENCE).length;
  const selectedNote = notes.find(note => note.key === selected) ?? null;

  // Scroll to the first note once the song loads.
  const scrolled = useRef(false);
  useEffect(() => {
    if (scrolled.current || !notes.length || !rollRef.current) return;
    scrolled.current = true;
    const first = notes[0];
    rollRef.current.scrollTop = Math.max(0, (hi - first.midi) * ROW - 160);
    rollRef.current.scrollLeft = Math.max(0, first.start * pxPerSec - 40);
  }, [notes, hi, pxPerSec]);

  useEffect(() => {
    const warn = (event: BeforeUnloadEvent) => { if (dirty) event.preventDefault(); };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [dirty]);

  const sound = useCallback(async (note: EditorNote, seconds = 0.35) => {
    if (!audioEngine.isInitialized()) await audioEngine.init();
    audioEngine.playNote(noteFromMidi(note.midi).name, 0.8, seconds);
  }, []);

  const commit = useCallback((next: EditorNote[], before = notes) => {
    setHistory(previous => [...previous.slice(-99), before]);
    setNotes(next);
    setDirty(true);
    setReviewed(false);
    setMessage(null);
  }, [notes]);

  const undo = useCallback(() => {
    if (!history.length) return;
    setNotes(history[history.length - 1]);
    setHistory(history.slice(0, -1));
    setReviewed(false);
    setDirty(true);
  }, [history]);

  const stop = useCallback(() => {
    playRef.current.timers.forEach(clearTimeout);
    voices.current.splice(0).forEach(voice => voice.stop());
    if (playRef.current.frame !== null) cancelAnimationFrame(playRef.current.frame);
    playRef.current = { timers: [], frame: null };
    setPlayhead(null);
  }, []);
  useEffect(() => stop, [stop, notes, handView]);

  const play = useCallback(async () => {
    if (playhead !== null) return stop();
    const session = playRef.current;
    if (!audioEngine.isInitialized()) await audioEngine.init();
    if (session !== playRef.current) return;
    const from = copy ? 0 : selectedNote?.start ?? 0;
    const started = performance.now();
    const timers = notes.filter(note => note.start >= from - 1e-6 && (handView === 'both' || note.hand === handView))
      .map(note => window.setTimeout(() => {
        const voice = audioEngine.playNote(noteFromMidi(note.midi).name, 0.8, note.end - note.start);
        if (voice) voices.current.push(voice);
      }, (note.start - from) * 1000));
    const tick = (now: number) => {
      const time = from + (now - started) / 1000;
      if (time > songEnd + 0.5) return stop();
      setPlayhead(time);
      playRef.current.frame = requestAnimationFrame(tick);
    };
    playRef.current = { timers, frame: requestAnimationFrame(tick) };
  }, [copy, handView, notes, playhead, selectedNote, songEnd, stop]);

  const pointAt = (event: React.MouseEvent | MouseEvent) => {
    const rect = gridRef.current!.getBoundingClientRect();
    return { time: (event.clientX - rect.left - GUTTER) / pxPerSec, midi: hi - Math.floor((event.clientY - rect.top) / ROW) };
  };

  const startDrag = (event: React.MouseEvent, note: EditorNote, mode: Drag['mode'], before = notes) => {
    event.stopPropagation();
    event.preventDefault();
    rollRef.current?.focus();
    setSelected(note.key);
    dragRef.current = { mode, base: note, before, x: event.clientX, y: event.clientY, moved: false };
  };

  const onGridDown = (event: React.MouseEvent) => {
    if (event.button !== 0) return;
    const { time, midi } = pointAt(event);
    if (time < 0 || midi < LOWEST_MIDI || midi > HIGHEST_MIDI) return;
    const [next, added] = addNote(notes, midi, time, bpm);
    if (handView !== 'both') added.hand = handView;
    else if (copy) added.hand = 'RIGHT';
    commit(next);
    void sound(added);
    // Keep dragging to set the new note's length.
    startDrag(event, added, 'resize', next);
    dragRef.current!.moved = true;
  };

  useEffect(() => {
    const onMove = (event: MouseEvent) => {
      const drag = dragRef.current;
      if (!drag) return;
      if (!drag.moved && Math.abs(event.clientX - drag.x) <= 2 && Math.abs(event.clientY - drag.y) <= 2) return;
      setReviewed(false);
      const seconds = (event.clientX - drag.x) / pxPerSec;
      const next = drag.mode === 'move'
        ? moveNote(drag.base, seconds, -Math.round((event.clientY - drag.y) / ROW), bpm)
        : resizeNote(drag.base, drag.base.end + seconds, bpm);
      setNotes(current => {
        const previous = current.find(note => note.key === next.key);
        if (previous && previous.midi !== next.midi) void sound(next, 0.2);
        return replaceNote(current, next);
      });
      if (Math.abs(event.clientX - drag.x) > 2 || Math.abs(event.clientY - drag.y) > 2) drag.moved = true;
    };
    const onUp = () => {
      const drag = dragRef.current;
      dragRef.current = null;
      if (drag?.moved) {
        setHistory(previous => [...previous.slice(-99), drag.before]);
        setDirty(true);
        setMessage(null);
      }
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
    return () => { window.removeEventListener('mousemove', onMove); window.removeEventListener('mouseup', onUp); };
  }, [bpm, pxPerSec, sound]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.target instanceof HTMLElement && event.target.closest('input,select,textarea,button')) return;
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'z') { event.preventDefault(); return undo(); }
      if (event.key === ' ') { event.preventDefault(); return void play(); }
      if (event.key === 'Escape') return setSelected(null);
      if (!selectedNote) return;
      let next: EditorNote | null = null;
      if (event.key === 'Delete' || event.key === 'Backspace') {
        event.preventDefault();
        commit(notes.filter(note => note.key !== selectedNote.key));
        return setSelected(null);
      }
      if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
        next = moveNote(selectedNote, 0, (event.key === 'ArrowUp' ? 1 : -1) * (event.shiftKey ? 12 : 1), bpm);
      } else if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
        const step = event.key === 'ArrowRight' ? grid : -grid;
        next = event.shiftKey ? resizeNote(selectedNote, selectedNote.end + step, bpm) : moveNote(selectedNote, step, 0, bpm);
      } else if (event.key.toLowerCase() === 'h') {
        next = { ...selectedNote, hand: selectedNote.hand === 'RIGHT' ? 'LEFT' : 'RIGHT' };
      }
      if (!next) return;
      event.preventDefault();
      commit(replaceNote(notes, next));
      if (next.midi !== selectedNote.midi) void sound(next);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [bpm, commit, grid, notes, play, selectedNote, sound, undo]);

  const save = async (markChecked: boolean) => {
    if (!notes.length) return setMessage({ text: 'Add at least one note before saving.', error: true });
    setSaving(true);
    try {
      if (copy) {
        const saved = await songNotesApi.savePhrase(songId, phrase, notes, reviewed);
        setDirty(false);
        navigate(`/studio/${saved.song_id}`, { replace: true });
        return;
      }
      const data = await songNotesApi.save(songId, toServer(notes), markChecked);
      setNotes(fromServer(data.notes));
      setSelected(null);
      setHistory([]);
      setChecked(data.checked);
      setDirty(false);
      setMessage({ text: data.checked ? 'Saved. This song is ready to practise with your corrected notes.' : 'Draft saved. Mark it checked when every note is right.' });
    } catch (error: any) {
      setMessage({ text: error?.response?.data?.detail?.[0]?.msg ?? error?.response?.data?.detail ?? 'Could not save. Try again.', error: true });
    } finally {
      setSaving(false);
    }
  };

  if (loadError) return <main className={styles.page}><Link className={styles.back} to={copy ? `/studio/${songId}` : `/song/${songId}`}>← Back</Link><p className={styles.error}>{loadError}</p></main>;

  const rows = [];
  for (let midi = hi; midi >= lo; midi -= 1) {
    const name = noteFromMidi(midi).name;
    rows.push(
      <div key={midi} className={`${styles.row} ${BLACK_PITCH_CLASSES.has(midi % 12) ? styles.blackRow : ''}`} style={{ top: (hi - midi) * ROW, height: ROW, width }}>
        <div className={styles.label} style={{ height: ROW }}>{name.startsWith('C') && !name.includes('#') ? name : ''}</div>
      </div>,
    );
  }
  const beats = [];
  for (let i = 0; i * beat <= totalSeconds; i += 1) {
    beats.push(<div key={i} className={`${styles.beat} ${i % 4 === 0 ? styles.bar : ''}`} style={{ left: GUTTER + i * pxPerBeat }} />);
  }

  return (
    <main className={styles.page}>
      <div className={styles.top}>
        <Link className={styles.back} to={copy ? `/studio/${songId}` : `/song/${songId}`}>← Back</Link>
        <h1>Edit {copy ? `phrase ${phrase}` : 'notes'} · {title || 'Loading…'}</h1>
        <span className={styles.hint}>{bpm} BPM · {notes.length} notes{dirty ? ' · unsaved changes' : checked ? ' · checked' : ' · draft'}</span>
      </div>
      <div className={styles.toolbar}>
        <button type="button" onClick={() => void play()}>{playhead !== null ? 'Stop' : copy ? 'Audition phrase' : selectedNote ? 'Play from note' : 'Play'}</button>
        <button type="button" onClick={undo} disabled={!history.length}>Undo</button>
        <button type="button" onClick={() => selectedNote && commit(notes.filter(note => note.key !== selectedNote.key))} disabled={!selectedNote}>Delete note</button>
        <button type="button" onClick={() => setPxPerBeat(px => Math.max(24, px / 1.25))}>Zoom out</button>
        <button type="button" onClick={() => setPxPerBeat(px => Math.min(200, px * 1.25))}>Zoom in</button>
        <select aria-label="Hands shown" value={handView} onChange={event => setHandView(event.target.value as typeof handView)}>
          <option value="both">Both hands</option>
          <option value="RIGHT">Right hand only</option>
          <option value="LEFT">Left hand only</option>
        </select>
        {copy ? <>
          <button type="button" disabled={saving || !dirty} onClick={() => {
            stop(); setNotes(original); setHistory([]); setSelected(null); setDirty(false); setReviewed(false); setMessage(null);
          }}>Reset phrase</button>
          <button type="button" disabled={notes.length >= 24} onClick={() => {
            const [next, added] = addNote(notes, 60, songEnd + grid, bpm);
            added.hand = 'RIGHT';
            commit(next);
            setSelected(added.key);
          }}>Add note</button>
        </> : <>
        <button type="button" onClick={() => void save(false)} disabled={saving}>Save draft</button>
        <button type="button" className={styles.primary} onClick={() => void save(true)} disabled={saving || overlaps.size > 0}>Notes are right: use for practice</button>
        </>}
      </div>
      {copy && <div className={styles.toolbar}>
        <select aria-label="Selected note" value={selectedNote?.key ?? ''} onChange={e => setSelected(e.target.value)}>
          <option value="">Select note</option>
          {notes.map((n, i) => <option key={n.key} value={n.key}>{i+1} · {noteFromMidi(n.midi).name} · {n.start.toFixed(2)} s</option>)}
        </select>
        {selectedNote && <>
          <select aria-label="Pitch" value={selectedNote.midi} onChange={e => {
            const next = {...selectedNote, midi: Number(e.target.value), confidence: null};
            commit(replaceNote(notes, next)); void sound(next);
          }}>
            {Array.from({length: 88}, (_, i) => <option key={i} value={i+21}>{noteFromMidi(i+21).name}</option>)}
          </select>
          {(['Start', 'Duration'] as const).map(label => {
            const start = label === 'Start';
            const length = selectedNote.end - selectedNote.start;
            const value = +(start ? selectedNote.start : length).toFixed(6);
            return <label key={selectedNote.key+label+value}>{label} (s) <input type="number" step="any"
              min={start ? 0 : .02} max={start ? 30 : 10} defaultValue={value}
              onKeyDown={e => { if (e.key === 'Enter') e.currentTarget.blur(); }}
              onBlur={e => {
                const t = e.target.valueAsNumber;
                if (!Number.isFinite(t) || !e.target.validity.valid) { e.target.value = String(value); return; }
                if (t !== value) commit(replaceNote(notes, {...selectedNote, start: start ? t : selectedNote.start,
                  end: start ? t + length : selectedNote.start + t, confidence: null}));
              }} /></label>;
          })}
          <select aria-label="Hand" value={selectedNote.hand} onChange={e => commit(replaceNote(notes,
            {...selectedNote, hand: e.target.value as EditorNote['hand']}))}>
            <option value="RIGHT">Right</option><option value="LEFT">Left</option>
          </select>
        </>}
      </div>}
      {copy && !notes.some(n => n.hand === 'LEFT') && <details>
        <summary>Optional left-hand arrangement</summary>
        <div className={styles.toolbar}>
          <small>Suggested bass from the melody. These notes are not from the recording.</small>
          <select aria-label="Accompaniment" value={fifths ? 'fifths' : 'roots'} onChange={e => setFifths(e.target.value === 'fifths')}>
            <option value="roots">Roots</option><option value="fifths">Roots + fifths</option>
          </select>
          <button type="button" onClick={() => {
            const bass = suggestLeft(notes, bpm, fifths);
            if (!bass.length) return setMessage({error: true, text: 'No room below this melody. Try fewer notes or roots only.'});
            commit(sortNotes([...notes, ...bass]));
            setHandView('both'); setSelected(bass[0].key);
          }}>Suggest left hand</button>
        </div>
      </details>}
      {copy && notes.some(n => n.suggested) && <p className={styles.hint}>Orange notes include your suggested arrangement. Edit or remove them before review.</p>}
      {copy && <div className={styles.toolbar}>
        <label><input type="checkbox" checked={reviewed} onChange={e => setReviewed(e.target.checked)} /> I reviewed the notes and timing</label>
        <button type="button" className={styles.primary} disabled={saving || !reviewed || !dirty || !!overlaps.size || !notes.length || notes.length > 24 || songEnd > 30}
          onClick={() => void save(true)}>Save private copy</button>
        <small>Private phrase · Up to 24 notes, 30 seconds. The draft stays ungraded.</small>
      </div>}
      <details><summary>Editing shortcuts</summary><p className={styles.hint}>
        Click an empty spot to add a note (drag to set its length). Drag a note to move it, or its right edge to change its length.
        Selected note: ↑ ↓ pitch (Shift: octave), ← → move, Shift ← → length, H switch hand, Delete remove. Space plays, Ctrl/Cmd+Z undoes.
      </p></details>
      {(unsure > 0 || overlaps.size > 0 || message) && (
        <p role="status" className={`${styles.status} ${message?.error ? styles.error : ''}`}>
          {message?.text}{' '}
          {unsure > 0 && <span className={styles.warn}>{unsure} notes the converter was unsure about have a pink outline: check those first. </span>}
          {overlaps.size > 0 && <span className={styles.error}>Red notes press the same key twice at once: shorten or remove one before marking the song checked.</span>}
          {message && checked && !dirty && <> <Link to={`/studio/${songId}`}>Practise it now →</Link></>}
        </p>
      )}
      <div className={styles.roll} ref={rollRef} tabIndex={0} aria-label="Piano roll">
        <div className={styles.grid} ref={gridRef} style={{ width, height: (hi - lo + 1) * ROW }} onMouseDown={onGridDown}>
          {rows}
          {beats}
          {notes.map(note => {
            const hidden = handView !== 'both' && note.hand !== handView;
            const classes = [styles.note, note.hand === 'LEFT' ? styles.left : styles.right,
              note.confidence !== null && note.confidence < UNSURE_CONFIDENCE ? styles.unsure : '',
              overlaps.has(note.key) ? styles.overlap : '', note.key === selected ? styles.selected : ''].join(' ');
            return (
              <div key={note.key} className={classes} title={`${noteFromMidi(note.midi).name} · ${((note.end - note.start) / beat).toFixed(2)} beats · ${note.hand === 'LEFT' ? 'left' : 'right'} hand`}
                style={{ left: GUTTER + note.start * pxPerSec, top: (hi - note.midi) * ROW + 1, height: ROW - 2,
                  width: Math.max(4, (note.end - note.start) * pxPerSec - 1), opacity: hidden ? 0.2 : 1, pointerEvents: hidden ? 'none' : 'auto' }}
                onMouseDown={event => { startDrag(event, note, 'move'); void sound(note); }}>
                {(note.end - note.start) * pxPerSec > 26 ? noteFromMidi(note.midi).name : ''}
                <div className={styles.handle} onMouseDown={event => startDrag(event, note, 'resize')} />
              </div>
            );
          })}
          {playhead !== null && <div className={styles.playhead} style={{ left: GUTTER + playhead * pxPerSec }} />}
        </div>
      </div>
      <div className={styles.legend}>
        <span><i className={styles.swatch} style={{ background: '#60a5fa' }} />Right hand</span>
        <span><i className={styles.swatch} style={{ background: '#f59e0b' }} />Left hand</span>
        <span><i className={styles.swatch} style={{ outline: '2px dashed #f472b6', outlineOffset: -2 }} />Converter unsure</span>
        <span>Bold lines mark every 4 beats</span>
      </div>
    </main>
  );
}
