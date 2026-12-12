class PhraseMic extends AudioWorkletProcessor {
  constructor({ processorOptions: { seconds } }) {
    super();
    this.samples = new Float32Array(Math.round(seconds * sampleRate));
    this.written = 0;
  }

  process(inputs) {
    const input = inputs[0][0];
    if (!input) return this.written < this.samples.length;
    if (!this.written) this.port.postMessage({ startFrame: currentFrame });
    const count = Math.min(input.length, this.samples.length - this.written);
    this.samples.set(input.subarray(0, count), this.written);
    this.written += count;
    if (this.written < this.samples.length) return true;
    this.port.postMessage({ samples: this.samples }, [this.samples.buffer]);
    return false;
  }
}

registerProcessor('phrase-mic', PhraseMic);
