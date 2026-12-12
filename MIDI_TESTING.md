# Manual USB MIDI verification

This path has not been tested with physical MIDI hardware in this environment.

## Setup

1. On macOS, connect a class-compliant USB MIDI keyboard (for example, an **Akai MPK Mini MK3**) directly or through its USB adapter, then confirm it appears in **Audio MIDI Setup → Window → Show MIDI Studio**.
2. Use the current stable **Google Chrome** desktop browser. Open Melodix locally at `http://localhost:5173`, sign in as a student, complete the Unit 1 C4 drills if needed, and open **Section 1 → Unit 1 song: C4**.
3. On the song screen, choose **Connect MIDI keyboard** and allow MIDI access in Chrome. The page should report `Connected 1 MIDI input` (or the detected input count).
4. Choose **Start song**. The song is four C4 quarter notes at 100 BPM. Play MIDI note 60 (C4) once at each metronome beat, beginning on the first beat.

## Expected MIDI flow

- A key press sends a MIDI `noteon` message (`0x90`, MIDI pitch, velocity > 0). Melodix compares that pitch with the next expected song note, scores timing within ±100 ms, and plays the received pitch through the browser synth.
- Releasing the key sends `noteoff` (`0x80`, MIDI pitch, velocity) or `noteon` with velocity 0. Melodix releases the synth voice.
- The on-screen status should advance the checked-note count; after the fourth note, the score summary should show four pitch hits and four timing hits when played accurately.

If no input connects, check Chrome's site permission and macOS privacy prompt, then reload and connect again. This documents the expected path; USB device discovery, OS permissions, and real keyboard timing remain unverified here.
