/**
 * Draws a WAV file's waveform, for the error view. No resampling: every sample is looked at, so
 * short bursts stay visible. Reads plain PCM WAV files only (16, 24 or 32 bit).
 */

/** @param {Uint8Array} bytes @returns {{sampleRate, channels, bitDepth, leftChannel, rightChannel}} */
export function parseWav(bytes) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const tag = (at) => String.fromCharCode(bytes[at], bytes[at + 1], bytes[at + 2], bytes[at + 3]);

  if (tag(0) !== 'RIFF') throw new Error('Not a valid WAV file (missing RIFF header)');
  if (tag(8) !== 'WAVE') throw new Error('Not a valid WAV file (missing WAVE format)');

  let offset = 12;
  let sampleRate = 0;
  let channels = 0;
  let bitDepth = 0;

  while (offset < bytes.length) {
    const chunkId = tag(offset);
    const chunkSize = view.getUint32(offset + 4, true);

    if (chunkId === 'fmt ') {
      const audioFormat = view.getUint16(offset + 8, true);
      channels = view.getUint16(offset + 10, true);
      sampleRate = view.getUint32(offset + 12, true);
      bitDepth = view.getUint16(offset + 22, true);
      if (audioFormat !== 1) throw new Error('Only PCM WAV files are supported');
    } else if (chunkId === 'data') {
      if (![16, 24, 32].includes(bitDepth)) throw new Error(`Unsupported bit depth: ${bitDepth}`);
      const dataOffset = offset + 8;
      const bytesPerSample = bitDepth / 8;
      const frame = bytesPerSample * channels;
      const count = Math.floor(Math.min(chunkSize, bytes.length - dataOffset) / frame);
      const leftChannel = new Float32Array(count);
      const rightChannel = channels === 2 ? new Float32Array(count) : null;

      const read = (at) => {
        if (bitDepth === 16) return view.getInt16(at, true) / 32768.0;
        if (bitDepth === 32) return view.getInt32(at, true) / 2147483648.0;
        const value = bytes[at] | (bytes[at + 1] << 8) | (bytes[at + 2] << 16);
        return (value & 0x800000 ? value - 0x1000000 : value) / 8388608.0;
      };
      for (let i = 0; i < count; i += 1) {
        const at = dataOffset + i * frame;
        leftChannel[i] = read(at);
        if (rightChannel) rightChannel[i] = read(at + bytesPerSample);
      }
      return { sampleRate, channels, bitDepth, leftChannel, rightChannel: rightChannel || leftChannel };
    }
    offset += 8 + chunkSize;
  }
  throw new Error('No data chunk found in WAV file');
}

/** The lowest and highest sample in each of `targetPoints` stretches, and the overall peak. */
function peaks(samples, targetPoints) {
  const perPoint = Math.floor(samples.length / targetPoints);
  const data = [];
  let peak = 0;
  for (let i = 0; i < targetPoints; i += 1) {
    const start = i * perPoint;
    const end = Math.min(start + perPoint, samples.length);
    let min = samples[start];
    let max = samples[start];
    for (let j = start; j < end; j += 1) {
      if (samples[j] < min) min = samples[j];
      if (samples[j] > max) max = samples[j];
    }
    data.push({ min, max });
    peak = Math.max(peak, Math.abs(min), Math.abs(max));
  }
  return { data, peak };
}

function drawChannel(canvas, data, peak, colour) {
  const ctx = canvas.getContext('2d');
  const { width, height } = canvas;
  const half = height / 2;
  const scale = peak > 0 ? 1.0 / peak : 1.0; // zoom to fit

  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, width, height);

  ctx.fillStyle = colour;
  const barWidth = width / data.length;
  data.forEach(({ min, max }, i) => {
    const top = half - (max * scale * half);
    const bottom = half - (min * scale * half);
    ctx.fillRect(i * barWidth, top, Math.ceil(barWidth), Math.max(1, bottom - top));
  });

  ctx.strokeStyle = 'rgba(0, 0, 0, 0.15)';
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(0, half);
  ctx.lineTo(width, half);
  ctx.stroke();
}

function drawTimeline(canvas, seconds) {
  const ctx = canvas.getContext('2d');
  const { width, height } = canvas;
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, width, height);

  let major;
  let minor;
  let labels;
  if (seconds <= 5) { major = 0.5; minor = 0.1; labels = 0.5; }
  else if (seconds <= 10) { major = 1; minor = 0.5; labels = 1; }
  else if (seconds <= 120) { major = 5; minor = 1; labels = 5; }
  else { major = 10; minor = 2; labels = 5; }

  const perSecond = width / seconds;
  const tick = (t, length) => {
    const x = Math.round(t * perSecond);
    ctx.beginPath();
    ctx.moveTo(x, 0);
    ctx.lineTo(x, length);
    ctx.stroke();
  };

  ctx.lineWidth = 1;
  ctx.strokeStyle = '#ddd';
  for (let t = 0; t <= seconds; t += minor) if (t % major !== 0) tick(t, 4);

  ctx.strokeStyle = '#666';
  ctx.fillStyle = '#666';
  ctx.font = '14px monospace';
  ctx.textAlign = 'center';
  for (let t = 0; t <= seconds; t += major) tick(t, 8);

  for (let t = 0; t <= seconds; t += labels) {
    let label;
    if (t < 1) label = `${(t * 1000).toFixed(0)}ms`;
    else if (t < 60) label = `${t}s`;
    else label = `${Math.floor(t / 60)}:${(t % 60).toFixed(0).padStart(2, '0')}`;
    ctx.fillText(label, Math.round(t * perSecond), 20);
  }
}

const RENDER_WIDTH = 1000;

/**
 * Draw a parsed WAV onto the canvases given.
 * @param {{left: HTMLCanvasElement, right: HTMLCanvasElement|null, timeline: HTMLCanvasElement}} canvases
 */
export function drawWaveform(audio, canvases) {
  const dpr = window.devicePixelRatio || 1;
  const seconds = audio.leftChannel.length / audio.sampleRate;
  const size = (canvas, height) => { canvas.width = RENDER_WIDTH * dpr; canvas.height = height * dpr; };

  size(canvases.left, 100);
  if (canvases.right) size(canvases.right, 100);
  size(canvases.timeline, 30);

  const left = peaks(audio.leftChannel, RENDER_WIDTH);
  const right = peaks(audio.rightChannel, RENDER_WIDTH);
  const peak = Math.max(left.peak, right.peak); // one scale for both channels

  drawChannel(canvases.left, left.data, peak, '#667eea');
  if (canvases.right) drawChannel(canvases.right, right.data, peak, '#764ba2');
  drawTimeline(canvases.timeline, seconds);
}

export function waveformCaption(audio) {
  const seconds = audio.leftChannel.length / audio.sampleRate;
  return `${audio.sampleRate}Hz, ${audio.bitDepth}-bit, ${audio.channels}ch, ${seconds.toFixed(1)}s`;
}

/** One image of the header, the channels and the timeline, as a PNG blob. */
export function waveformImage(audio, canvases) {
  const dpr = window.devicePixelRatio || 1;
  const headerFont = 14 * dpr;
  const total = canvases.left.height + (canvases.right ? canvases.right.height + 2 : 0)
    + canvases.timeline.height + 5 + headerFont + 20;
  const composite = document.createElement('canvas');
  composite.width = canvases.left.width;
  composite.height = total;

  const ctx = composite.getContext('2d');
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, composite.width, composite.height);
  ctx.fillStyle = '#333';
  ctx.font = `${headerFont}px sans-serif`;
  ctx.textAlign = 'left';
  ctx.fillText(`Input Audio Waveform - ${waveformCaption(audio)}`, 10, headerFont + 10);

  let y = headerFont + 20;
  ctx.drawImage(canvases.left, 0, y);
  y += canvases.left.height;
  if (canvases.right) {
    y += 2;
    ctx.drawImage(canvases.right, 0, y);
    y += canvases.right.height;
  }
  ctx.drawImage(canvases.timeline, 0, y + 5);

  return new Promise((resolve, reject) => {
    composite.toBlob((blob) => (blob ? resolve(blob) : reject(new Error('Failed to create blob'))), 'image/png');
  });
}
