class PCMProcessor extends AudioWorkletProcessor {
  constructor() { super(); this.phase = 0; this.samples = []; }
  process(inputs) {
    const input = inputs[0];
    if (!input || !input[0]) return true;
    const channel = input[0];
    const ratio = sampleRate / 16000;
    for (let i = 0; i < channel.length; i++) {
      this.phase += 1;
      if (this.phase >= ratio) {
        this.phase -= ratio;
        const s = Math.max(-1, Math.min(1, channel[i]));
        this.samples.push(s < 0 ? s * 32768 : s * 32767);
      }
    }
    if (this.samples.length >= 1600) {
      const pcm = new Int16Array(this.samples.splice(0, 1600));
      this.port.postMessage(pcm.buffer, [pcm.buffer]);
    }
    return true;
  }
}
registerProcessor('pcm-processor', PCMProcessor);
