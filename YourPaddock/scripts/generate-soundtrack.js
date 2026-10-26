/**
 * Code-generated 75-second cinematic motorsport ambient soundtrack.
 * Generates an uncompressed 16-bit 44.1kHz stereo WAV file.
 * 100% royalty-free, programmatic audio.
 */
const fs = require('fs');
const path = require('path');

const sampleRate = 44100;
const durationSeconds = 75;
const totalSamples = sampleRate * durationSeconds;
const numChannels = 2;
const bytesPerSample = 2; // 16-bit

const buffer = Buffer.alloc(44 + totalSamples * numChannels * bytesPerSample);

// Write WAV Header
buffer.write('RIFF', 0);
buffer.writeUInt32LE(36 + totalSamples * numChannels * bytesPerSample, 4);
buffer.write('WAVE', 8);
buffer.write('fmt ', 12);
buffer.writeUInt32LE(16, 16); // Subchunk1Size
buffer.writeUInt16LE(1, 20); // PCM
buffer.writeUInt16LE(numChannels, 22);
buffer.writeUInt32LE(sampleRate, 24);
buffer.writeUInt32LE(sampleRate * numChannels * bytesPerSample, 28); // ByteRate
buffer.writeUInt16LE(numChannels * bytesPerSample, 32); // BlockAlign
buffer.writeUInt16LE(16, 34); // BitsPerSample
buffer.write('data', 36);
buffer.writeUInt32LE(totalSamples * numChannels * bytesPerSample, 40);

const bpm = 120;
const beatInterval = 60 / bpm; // 0.5s per beat
const sceneTransitionTimes = [0, 6, 15, 28, 42, 56, 68, 75];

for (let i = 0; i < totalSamples; i++) {
  const t = i / sampleRate;

  // Global envelope: gentle fade-in, sustained excitement, clean fade-out
  let masterEnv = 1.0;
  if (t < 2.0) {
    masterEnv = t / 2.0;
  } else if (t > 72.0) {
    masterEnv = Math.max(0, (75.0 - t) / 3.0);
  }

  // 1. Deep sub-bass cinematic drone (A1 = 55Hz + D2 = 73.4Hz + A2 = 110Hz)
  const subBass =
    Math.sin(2 * Math.PI * 55 * t) * 0.28 +
    Math.sin(2 * Math.PI * 55.5 * t) * 0.15 + // gentle beating chorus
    Math.sin(2 * Math.PI * 110 * t) * 0.12;

  // 2. Pulse bass on quarter notes (motorsport engine idle / timing pulse)
  const beatPhase = (t % beatInterval) / beatInterval;
  const pulseDecay = Math.exp(-beatPhase * 6.0);
  // Bass pitch 110Hz with slight pitch drop
  const pulseFreq = 110 * (1 + 0.5 * Math.exp(-beatPhase * 25.0));
  const rhythmPulse = Math.sin(2 * Math.PI * pulseFreq * t) * pulseDecay * 0.22;

  // 3. Subtle harmonic ambient pad (chords evolving over scenes)
  let padFreq = 220; // A3
  if (t >= 15 && t < 28) padFreq = 277.18; // C#4
  else if (t >= 28 && t < 42) padFreq = 329.63; // E4
  else if (t >= 42 && t < 56) padFreq = 293.66; // D4
  else if (t >= 56 && t < 68) padFreq = 369.99; // F#4
  else if (t >= 68) padFreq = 440.0; // A4

  const padFilter = Math.sin(2 * Math.PI * 0.25 * t) * 0.5 + 0.5;
  const ambientPad =
    (Math.sin(2 * Math.PI * padFreq * t) +
     0.5 * Math.sin(2 * Math.PI * (padFreq * 1.5) * t) +
     0.3 * Math.sin(2 * Math.PI * (padFreq * 2.0) * t)) *
    0.08 * (0.6 + 0.4 * padFilter);

  // 4. Subtle scene transition swoosh / riser (around scene markers)
  let sweepEffect = 0;
  for (const st of sceneTransitionTimes) {
    const dt = t - st;
    if (dt >= -1.0 && dt <= 1.0) {
      const swPhase = (dt + 1.0) / 2.0; // 0 to 1
      const noise = (Math.random() * 2 - 1);
      const sweepEnv = Math.sin(Math.PI * swPhase);
      sweepEffect += noise * sweepEnv * 0.06;
    }
  }

  // 5. Hi-tech subtle tick (on 8th notes during scenes 3, 4, 5, 6)
  let techTick = 0;
  if (t >= 15 && t < 68) {
    const eighthPhase = (t % (beatInterval / 2)) / (beatInterval / 2);
    if (eighthPhase < 0.05) {
      techTick = (Math.random() * 2 - 1) * Math.exp(-eighthPhase * 100) * 0.04;
    }
  }

  // Combine channels with slight stereo width
  const monoSum = (subBass + rhythmPulse + ambientPad + sweepEffect + techTick) * masterEnv;
  const leftSample = Math.max(-1, Math.min(1, monoSum * 0.95 + sweepEffect * 0.05));
  const rightSample = Math.max(-1, Math.min(1, monoSum * 0.95 - sweepEffect * 0.05));

  const offset = 44 + i * 4;
  buffer.writeInt16LE(Math.floor(leftSample * 32767), offset);
  buffer.writeInt16LE(Math.floor(rightSample * 32767), offset + 2);
}

const outDir = path.join(__dirname, '..', 'public');
if (!fs.existsSync(outDir)) {
  fs.mkdirSync(outDir, { recursive: true });
}
const outPath = path.join(outDir, 'soundtrack.wav');
fs.writeFileSync(outPath, buffer);
console.log(`Generated 75s soundtrack at ${outPath} (${(buffer.length / 1024 / 1024).toFixed(2)} MB)`);
