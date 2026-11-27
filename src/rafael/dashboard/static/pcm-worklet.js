// AudioWorklet: converte o áudio do microfone (taxa do dispositivo, float32) em PCM16 mono
// 16 kHz e envia blocos de ~100 ms para a página. Roda só enquanto o usuário segura o botão.
"use strict";

class Pcm16Downsampler extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = sampleRate / 16000;
    this.position = 0;
    this.pending = [];
  }

  process(inputs) {
    const channel = inputs[0] && inputs[0][0];
    if (!channel) return true;
    // Decimação com média simples (suficiente para voz) de sampleRate para 16 kHz.
    while (this.position < channel.length) {
      const start = Math.floor(this.position);
      const end = Math.min(channel.length, Math.floor(this.position + this.ratio));
      let sum = 0;
      for (let i = start; i < Math.max(end, start + 1); i++) sum += channel[i];
      const value = sum / Math.max(1, Math.max(end, start + 1) - start);
      this.pending.push(Math.max(-1, Math.min(1, value)));
      this.position += this.ratio;
    }
    this.position -= channel.length;
    if (this.pending.length >= 1600) {
      const pcm = new Int16Array(this.pending.length);
      for (let i = 0; i < this.pending.length; i++) pcm[i] = this.pending[i] * 0x7fff;
      this.port.postMessage(pcm.buffer, [pcm.buffer]);
      this.pending = [];
    }
    return true;
  }
}

registerProcessor("pcm16-downsampler", Pcm16Downsampler);
