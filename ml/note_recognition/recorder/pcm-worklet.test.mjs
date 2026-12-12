import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';
import test from 'node:test';

test('the WAV buffer starts at the worklet frame and stops at the requested length', () => {
  const messages = [];
  let Processor;
  runInNewContext(readFileSync(new URL('./pcm-worklet.js', import.meta.url), 'utf8'), {
    AudioWorkletProcessor: class {
      port = { postMessage: message => messages.push(message) };
    },
    registerProcessor: (_, implementation) => { Processor = implementation; },
    currentFrame: 16, sampleRate: 4,
  });
  const recorder = new Processor({ processorOptions: { seconds: 1 } });
  assert.equal(recorder.process([[Float32Array.of(.25, .5)]]), true);
  assert.equal(recorder.process([[Float32Array.of(.75, 1, 0)]]), false);
  assert.equal(messages[0].startFrame, 16);
  assert.deepEqual(Array.from(messages[1].samples), [.25, .5, .75, 1]);
});
