import { audioEngine } from '../../../frontend/src/services/audioEngine';
import { playNote, stopAll, unlockAudio } from '../../../frontend/src/services/lessonAudio';
import { BLACK_LAPTOP_KEYS, WHITE_LAPTOP_KEYS, noteForKeyboardKey, noteFromMidi } from '../../../frontend/src/services/pianoNotes';
import plan from './plan.json';

interface EventNote { pitch: number; onset_time: number; offset_time: number }
const byId = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const select = byId<HTMLSelectElement>('clip');
const start = byId<HTMLButtonElement>('start');
const cancel = byId<HTMLButtonElement>('cancel');
const keys = byId('keys');
const beat = byId('beat');
const status = byId('status');
const downloads = byId('downloads');
const requested = { echoCancellation: false, noiseSuppression: false, autoGainControl: false };
const beatSeconds = 60 / plan.tempo_bpm;
let context: AudioContext | null = null;
let stream: MediaStream | null = null;
let startTime: number | null = null;
let animation = 0;
let octave = 60;
let played: EventNote[] = [];
let held = new Map<string, EventNote>();
let urls: string[] = [];
let take = 0;
let recording = false;
let watchdog = 0;
const clip = () => plan.clips[select.selectedIndex];
const name = (pitch: number) => noteFromMidi(pitch).name;
const clock = () => (context?.currentTime ?? 0) - (startTime ?? 0);
const exactSeconds = (beatIndex: number) => plan.lead_seconds + beatIndex * beatSeconds;
const plannedNotes = () => clip().notes.map(([i, pitch]) => ({
  pitch, onset_time: exactSeconds(i), offset_time: exactSeconds(i + plan.note_beats),
}));

function showClip() {
  const selected = clip();
  const groups = new Map<number, string[]>();
  for (const [i, pitch] of selected.notes) {
    groups.set(i, [...(groups.get(i) ?? []), name(pitch)]);
  }
  byId('phrase').textContent = [...groups].map(([i, names]) => `Beat ${i + 1}: ${names.join(' + ')}`).join(' · ');
  const change = selected.planted?.[0];
  const substitute = change && "pitch" in change ? change.pitch : undefined;
  byId('instruction').textContent = change
    ? `On beat ${selected.notes[change.index][0] + 1}, ${substitute !== undefined
      ? `play ${name(substitute)}` : change.label === 'missed' ? 'leave it silent' : `play it ${change.label}`}.`
    : 'Follow the beat cues and play the notes shown.';
  keys.replaceChildren();
  if (selected.dataset === 'garageband') return;
  const min = Math.min(...selected.notes.map(([, pitch]) => pitch), substitute ?? 127);
  const max = Math.max(...selected.notes.map(([, pitch]) => pitch), substitute ?? 0);
  octave = Math.floor(min / 12) * 12;
  const end = Math.min(108, Math.max(octave + 12, max));
  for (let pitch = octave; pitch <= end; pitch++) {
    const button = document.createElement('button');
    const id = `key-${pitch}`;
    const shortcut = [...WHITE_LAPTOP_KEYS, ...BLACK_LAPTOP_KEYS].find(
      key => key && noteForKeyboardKey(key, octave, end)?.midi === pitch,
    );
    button.textContent = name(pitch);
    if (shortcut) {
      button.title = `Keyboard shortcut: ${shortcut.toUpperCase()}`;
      button.setAttribute('aria-keyshortcuts', shortcut);
      button.append(document.createElement('br'), shortcut.toUpperCase());
    }
    button.dataset.pitch = String(pitch);
    if (name(pitch).includes('#')) button.dataset.sharp = '';
    button.setAttribute('aria-pressed', 'false');
    button.onpointerdown = event => {
      event.preventDefault();
      button.setPointerCapture(event.pointerId);
      press(id, pitch);
    };
    button.onpointerup = button.onpointercancel = () => release(id);
    keys.append(button);
  }
}

function press(id: string, pitch: number) {
  if (!recording || startTime === null || held.has(id) || clip().dataset !== 'melodix') return;
  const onset_time = clock();
  if (onset_time >= clip().seconds) return;
  const note = { pitch, onset_time, offset_time: onset_time };
  held.set(id, note);
  played.push(note);
  keys.querySelector(`[data-pitch="${pitch}"]`)?.setAttribute('aria-pressed', 'true');
  if (clip().voice === 'sampled') audioEngine.playNote(name(pitch));
  else playNote(noteFromMidi(pitch));
}

function release(id: string, time = clock()) {
  const note = held.get(id);
  if (!note) return;
  note.offset_time = Math.min(time, clip().seconds);
  held.delete(id);
  keys.querySelector(`[data-pitch="${note.pitch}"]`)?.setAttribute('aria-pressed', 'false');
}

function keyPitch(event: KeyboardEvent) {
  return noteForKeyboardKey(event.key.toLowerCase(), octave, octave + 24)?.midi;
}
window.addEventListener('keydown', event => {
  if (!recording || /^(INPUT|SELECT|TEXTAREA)$/.test((event.target as HTMLElement)?.tagName)) return;
  const pitch = keyPitch(event);
  if (pitch !== undefined && !event.repeat) {
    event.preventDefault();
    press(event.code, pitch);
  }
});
window.addEventListener('keyup', event => release(event.code));

function wav(samples: Float32Array, sampleRate: number) {
  const bytes = new ArrayBuffer(44 + samples.length * 2);
  const data = new DataView(bytes);
  for (const [offset, value] of [[0, 'RIFF'], [8, 'WAVE'], [12, 'fmt '], [36, 'data']] as const) {
    for (let i = 0; i < value.length; i++) data.setUint8(offset + i, value.charCodeAt(i));
  }
  data.setUint32(4, bytes.byteLength - 8, true);
  data.setUint32(16, 16, true);
  data.setUint16(20, 1, true);
  data.setUint16(22, 1, true);
  data.setUint32(24, sampleRate, true);
  data.setUint32(28, sampleRate * 2, true);
  data.setUint16(32, 2, true);
  data.setUint16(34, 16, true);
  data.setUint32(40, samples.length * 2, true);
  samples.forEach((sample, i) => data.setInt16(44 + i * 2, Math.round(Math.max(-1, Math.min(1, sample)) * 32767), true));
  return new Blob([bytes], { type: 'audio/wav' });
}

function download(blob: Blob, filename: string) {
  const link = document.createElement('a');
  link.download = filename;
  link.href = URL.createObjectURL(blob);
  urls.push(link.href);
  link.textContent = `Download ${filename}`;
  downloads.append(link);
}

async function reset() {
  recording = false;
  cancelAnimationFrame(animation);
  clearTimeout(watchdog);
  stream?.getTracks().forEach(track => track.stop());
  stream = null;
  if (context) await context.close();
  context = null;
  startTime = null;
  stopAll();
  start.disabled = select.disabled = false;
  cancel.disabled = true;
}

function showBeat() {
  if (!recording) return;
  const index = Math.floor((clock() - plan.lead_seconds) / beatSeconds);
  beat.textContent = index < -4 ? 'Get ready' : index < 0 ? `Count-in ${index + 5}` : `Beat ${index + 1}`;
  animation = requestAnimationFrame(showBeat);
}

start.onclick = async () => {
  const attempt = ++take;
  const selected = clip();
  const mic = new AudioContext();
  context = mic;
  played = [];
  held = new Map();
  urls.forEach(url => URL.revokeObjectURL(url));
  urls = [];
  downloads.replaceChildren();
  start.disabled = select.disabled = true;
  status.textContent = 'Starting microphone…';
  try {
    await mic.resume();
    if (selected.dataset === 'melodix') {
      if (selected.voice === 'sampled') await audioEngine.init();
      else unlockAudio();
    }
    stream = await navigator.mediaDevices.getUserMedia({ audio: requested, video: false });
    const applied = stream.getAudioTracks()[0].getSettings();
    byId('settings').textContent = JSON.stringify(applied, null, 2);
    await mic.audioWorklet.addModule(new URL('./pcm-worklet.js', import.meta.url).href);
    const processor = new AudioWorkletNode(mic, 'phrase-mic', { processorOptions: { seconds: selected.seconds } });
    const muted = mic.createGain();
    muted.gain.value = 0;
    mic.createMediaStreamSource(stream).connect(processor).connect(muted).connect(mic.destination);
    recording = true;
    cancel.disabled = false;
    watchdog = window.setTimeout(() => {
      ++take;
      status.textContent = 'Capture timed out. Check that the microphone is still connected.';
      beat.textContent = 'Ready';
      void reset();
    }, (selected.seconds + 5) * 1000);
    const warning = Object.keys(requested).some(key => applied[key as keyof MediaTrackSettings] !== false);
    status.textContent = warning ? 'Recording. Mic processing could not be confirmed off. Check the applied settings.' : 'Recording. Follow the silent count-in.';
    processor.port.onmessage = ({ data }) => {
      if (attempt !== take) return;
      if (data.startFrame !== undefined) {
        startTime = data.startFrame / mic.sampleRate;
        showBeat();
        return;
      }
      const sampleRate = mic.sampleRate;
      for (const id of held.keys()) release(id, selected.seconds);
      const payload = {
        schema_version: 1, clip_id: selected.id, dataset: selected.dataset, split: selected.split,
        kind: selected.kind, voice: selected.voice, placement: selected.placement, sample_rate: sampleRate,
        audio: `${selected.id}.wav`, annotation: selected.dataset === 'melodix' ? 'automatic' : 'draft',
        timebase: selected.dataset === 'melodix' ? 'key_events' : 'recording',
        mic_settings: { requested, applied },
        expected: plannedNotes(), played, planted: selected.planted ?? [],
      };
      download(wav(data.samples, sampleRate), payload.audio);
      download(new Blob([JSON.stringify(payload, null, 2) + '\n'], { type: 'application/json' }), `${selected.id}.json`);
      status.textContent = 'Capture finished. Download both files.';
      beat.textContent = 'Finished';
      void reset();
    };
  } catch (error) {
    status.textContent = `Capture failed: ${error instanceof Error ? error.message : String(error)}`;
    await reset();
  }
};
cancel.onclick = () => {
  ++take;
  status.textContent = 'Take discarded.';
  beat.textContent = 'Ready';
  void reset();
};
for (const item of plan.clips) select.add(new Option(`${item.id} · ${item.split} · ${item.placement}`, item.id));
select.onchange = showClip;
showClip();
