// Amma: hands-free voice conversation.
//
// Tap the orb once. From then on it listens, notices when you stop speaking,
// sends what you said, and plays Amma's reply sentence by sentence (the first
// sentence starts while the next is still being made). Then it listens again.
// After a quiet while it rests; tap to wake it. Tap while she speaks to interrupt.

const $ = (id) => document.getElementById(id);
const statusEl = $("status"), heardEl = $("heard"), replyEl = $("reply"), chipEl = $("chip");

const TEXT = {
  idle: "ಮಾತಾಡಲು ಮುಟ್ಟು",
  listening: "ಕೇಳ್ತಾ ಇದ್ದೀನಿ…",
  hearing: "",
  thinking: "",
  speaking: "",
  resting: "ಮತ್ತೆ ಮಾತಾಡಲು ಮುಟ್ಟು",
  micDenied: "ಮೈಕ್ ಅನುಮತಿ ಬೇಕು. ಬ್ರೌಸರ್‌ನಲ್ಲಿ ಅನುಮತಿಸಿ, ಮತ್ತೆ ಮುಟ್ಟು.",
  error: "ಏನೋ ತಪ್ಪಾಯ್ತು. ಮತ್ತೆ ಹೇಳು.",
  notHeard: "ಸರಿಯಾಗಿ ಕೇಳಿಸಲಿಲ್ಲ, ಮತ್ತೆ ಹೇಳು.",
};

// ------------------------------------------------------------------ voice activity settings
const VAD = {
  startDb: 11,        // above the noise floor to count as speech
  keepDb: 6,          // stay "in speech" while above floor + this
  minFloorDb: -62,
  startMs: 140,       // loud for this long = speech started
  endMs: 950,         // quiet for this long = finished speaking
  preRollMs: 450,     // audio kept from just before speech started
  minSpeechMs: 450,
  maxSpeechMs: 30000,
  restAfterMs: 90000, // no speech for this long = go to rest
};

let state = "idle";
let ctx, micStream, worklet, analyserIn, analyserOut, currentSource;
let floorDb = -50, levelIn = 0, levelOut = 0;
let speaking = false, loudMs = 0, quietMs = 0, speechMs = 0, lastSpeechAt = 0;
let preRoll = [], captured = [];
let turnId = 0;

function setState(next, message) {
  state = next;
  document.body.className = `state-${next}`;
  statusEl.textContent = message ?? TEXT[next] ?? "";
}

// ------------------------------------------------------------------ status chip (voice / model)
async function refreshStatus() {
  try {
    const s = await (await fetch("/api/status")).json();
    if (s.profile?.speaker_name) {
      $("name").textContent = s.profile.speaker_name;
      document.title = s.profile.speaker_name;
    }
    if (!s.voice) {
      chipEl.innerHTML = 'ಅಮ್ಮನ ಧ್ವನಿ ಇನ್ನೂ ಆರಿಸಿಲ್ಲ · <a href="/setup">ಸೆಟಪ್</a>';
      chipEl.hidden = false;
    } else if (s.model === "loading") {
      chipEl.textContent = "ಅಮ್ಮನ ಧ್ವನಿ ಸಿದ್ಧವಾಗುತ್ತಿದೆ…";
      chipEl.hidden = false;
      setTimeout(refreshStatus, 4000);
    } else if (s.model === "error") {
      chipEl.textContent = "ಧ್ವನಿ ಮಾದರಿ ಲೋಡ್ ಆಗಲಿಲ್ಲ; ಸಾಮಾನ್ಯ ಧ್ವನಿ ಬಳಸುತ್ತಿದೆ";
      chipEl.hidden = false;
    } else {
      chipEl.hidden = true;
    }
  } catch {
    setTimeout(refreshStatus, 4000);
  }
}

// ------------------------------------------------------------------ microphone

const WORKLET = `
class Capture extends AudioWorkletProcessor {
  constructor() { super(); this.buf = new Float32Array(1024); this.n = 0; }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (ch) {
      for (let i = 0; i < ch.length; i++) {
        this.buf[this.n++] = ch[i];
        if (this.n === this.buf.length) { this.port.postMessage(this.buf.slice(0)); this.n = 0; }
      }
    }
    return true;
  }
}
registerProcessor("capture", Capture);`;

async function startAudio() {
  if (ctx) return;
  ctx = new AudioContext();
  micStream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
  });
  const url = URL.createObjectURL(new Blob([WORKLET], { type: "application/javascript" }));
  await ctx.audioWorklet.addModule(url);
  const src = ctx.createMediaStreamSource(micStream);
  analyserIn = ctx.createAnalyser();
  analyserIn.fftSize = 512;
  worklet = new AudioWorkletNode(ctx, "capture");
  src.connect(analyserIn);
  src.connect(worklet);
  worklet.port.onmessage = (e) => onFrame(e.data);

  analyserOut = ctx.createAnalyser();
  analyserOut.fftSize = 512;
  analyserOut.connect(ctx.destination);
}

function onFrame(frame) {
  let sum = 0;
  for (let i = 0; i < frame.length; i++) sum += frame[i] * frame[i];
  const db = 10 * Math.log10(sum / frame.length + 1e-12);
  const ms = (frame.length / ctx.sampleRate) * 1000;

  if (state !== "listening" && state !== "hearing") {
    preRoll = [];
    return;
  }

  if (!speaking) {
    // track background noise slowly, only while nobody is talking
    floorDb = Math.max(VAD.minFloorDb, floorDb + (db < floorDb ? 0.25 : 0.02) * (db - floorDb));
    preRoll.push(frame);
    const keep = Math.ceil(VAD.preRollMs / ms);
    if (preRoll.length > keep) preRoll.shift();
    loudMs = db > floorDb + VAD.startDb ? loudMs + ms : 0;
    if (loudMs >= VAD.startMs) {
      speaking = true;
      captured = preRoll.slice();
      preRoll = [];
      speechMs = loudMs;
      quietMs = 0;
      lastSpeechAt = performance.now();
      setState("hearing");
    } else if (performance.now() - lastSpeechAt > VAD.restAfterMs) {
      rest();
    }
    return;
  }

  captured.push(frame);
  speechMs += ms;
  quietMs = db > floorDb + VAD.keepDb ? 0 : quietMs + ms;
  if (quietMs >= VAD.endMs || speechMs >= VAD.maxSpeechMs) {
    speaking = false;
    const frames = captured;
    captured = [];
    loudMs = 0;
    if (speechMs - quietMs < VAD.minSpeechMs) {
      setState("listening");
      return;
    }
    sendSpeech(frames);
  }
}

// ------------------------------------------------------------------ WAV encoding (16 kHz mono)

function toWav(frames, inRate, outRate = 16000) {
  const total = frames.reduce((n, f) => n + f.length, 0);
  const input = new Float32Array(total);
  let o = 0;
  for (const f of frames) { input.set(f, o); o += f.length; }
  const ratio = inRate / outRate;
  const n = Math.floor(total / ratio);
  const pcm = new Int16Array(n);
  for (let i = 0; i < n; i++) {
    const start = Math.floor(i * ratio), end = Math.min(total, Math.floor((i + 1) * ratio));
    let s = 0;
    for (let j = start; j < end; j++) s += input[j];
    const v = Math.max(-1, Math.min(1, s / Math.max(1, end - start)));
    pcm[i] = v < 0 ? v * 0x8000 : v * 0x7fff;
  }
  const buf = new ArrayBuffer(44 + pcm.length * 2);
  const dv = new DataView(buf);
  const w = (off, str) => [...str].forEach((c, i) => dv.setUint8(off + i, c.charCodeAt(0)));
  w(0, "RIFF"); dv.setUint32(4, 36 + pcm.length * 2, true); w(8, "WAVE");
  w(12, "fmt "); dv.setUint32(16, 16, true); dv.setUint16(20, 1, true); dv.setUint16(22, 1, true);
  dv.setUint32(24, outRate, true); dv.setUint32(28, outRate * 2, true); dv.setUint16(32, 2, true); dv.setUint16(34, 16, true);
  w(36, "data"); dv.setUint32(40, pcm.length * 2, true);
  new Int16Array(buf, 44).set(pcm);
  return new Blob([buf], { type: "audio/wav" });
}

// ------------------------------------------------------------------ conversation

async function sendSpeech(frames) {
  const id = ++turnId;
  setState("thinking");
  const form = new FormData();
  form.append("audio", toWav(frames, ctx.sampleRate), "speech.wav");
  try {
    const res = await fetch("/api/talk", { method: "POST", body: form });
    if (!res.ok) throw new Error(await res.text());
    const data = await res.json();
    if (id !== turnId) return;
    if (!data.heard) {
      setState("listening", TEXT.notHeard);
      return;
    }
    await playReply(data, id);
  } catch (err) {
    console.error(err);
    if (id === turnId) setState("listening", TEXT.error);
  }
}

async function sendText(text) {
  const id = ++turnId;
  stopPlayback();
  setState("thinking");
  try {
    const res = await fetch("/api/text", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }),
    });
    if (!res.ok) throw new Error(await res.text());
    await playReply(await res.json(), id);
  } catch (err) {
    console.error(err);
    if (id === turnId) setState(micStream ? "listening" : "idle", TEXT.error);
  }
}

function fetchSpeech(text, first = false) {
  return fetch("/api/speak", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, first }),
  }).then((r) => (r.ok ? r.arrayBuffer() : Promise.reject(r.statusText)))
    .then((b) => ctx.decodeAudioData(b));
}

async function playReply(data, id) {
  heardEl.textContent = data.heard;
  replyEl.textContent = "";
  if (!ctx) await startAudio().catch(() => {});
  const sentences = data.sentences?.length ? data.sentences : [data.reply];
  // make the sentences one after another (in order), while earlier ones play
  const pending = [];
  sentences.forEach((s, i) => {
    const prev = i ? pending[i - 1] : Promise.resolve();
    pending.push(prev.then(() => (id === turnId ? fetchSpeech(s, i === 0) : null)).catch((e) => (console.error(e), null)));
  });
  let shown = "";
  for (let i = 0; i < sentences.length; i++) {
    const buffer = await pending[i];
    if (id !== turnId) return;
    shown += (shown ? " " : "") + sentences[i];
    replyEl.textContent = shown;
    if (!buffer) continue;
    setState("speaking");
    await playBuffer(buffer);
    if (id !== turnId) return;
  }
  lastSpeechAt = performance.now();
  setState(micStream ? "listening" : "idle");
}

function playBuffer(buffer) {
  return new Promise((resolve) => {
    const src = ctx.createBufferSource();
    src.buffer = buffer;
    src.connect(analyserOut);
    src.onended = () => { if (currentSource === src) currentSource = null; resolve(); };
    currentSource = src;
    src.start();
  });
}

function stopPlayback() {
  if (currentSource) {
    currentSource.onended = null;
    try { currentSource.stop(); } catch {}
    currentSource = null;
  }
}

function rest() {
  setState("resting");
}

// ------------------------------------------------------------------ orb interaction

$("orb").addEventListener("click", async () => {
  if (state === "speaking" || state === "thinking") {
    turnId++;              // interrupt: drop the rest of this reply
    stopPlayback();
    lastSpeechAt = performance.now();
    setState("listening");
    return;
  }
  if (state === "listening" || state === "hearing") {
    speaking = false;
    captured = [];
    setState("resting");
    return;
  }
  try {
    await startAudio();
    await ctx.resume();
    lastSpeechAt = performance.now();
    floorDb = -50;
    setState("listening");
  } catch (err) {
    console.error(err);
    setState("idle", TEXT.micDenied);
  }
});

$("typeToggle").addEventListener("click", () => {
  const form = $("typeForm");
  form.hidden = !form.hidden;
  if (!form.hidden) $("typeInput").focus();
});

$("typeForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = $("typeInput").value.trim();
  if (!text) return;
  $("typeInput").value = "";
  if (!ctx) await startAudio().catch(() => {});
  await ctx?.resume();
  sendText(text);
});

// ------------------------------------------------------------------ drawing: orb

const orbCanvas = $("orbCanvas");
const oc = orbCanvas.getContext("2d");
const level = (an) => {
  if (!an) return 0;
  const d = new Uint8Array(an.fftSize);
  an.getByteTimeDomainData(d);
  let s = 0;
  for (const v of d) s += ((v - 128) / 128) ** 2;
  return Math.min(1, Math.sqrt(s / d.length) * 4);
};

const PALETTE = {
  idle:      { core: [255, 214, 170], edge: [255, 150, 120], ring: [255, 200, 160] },
  resting:   { core: [255, 214, 170], edge: [255, 150, 120], ring: [255, 200, 160] },
  listening: { core: [255, 232, 205], edge: [246, 160, 170], ring: [255, 220, 200] },
  hearing:   { core: [255, 240, 215], edge: [250, 170, 175], ring: [255, 228, 205] },
  thinking:  { core: [250, 220, 190], edge: [200, 150, 210], ring: [225, 190, 240] },
  speaking:  { core: [255, 224, 170], edge: [255, 140, 100], ring: [255, 190, 130] },
};
let col = structuredClone(PALETTE.idle);
const mix = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);
const rgba = (c, a) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${a})`;

function drawOrb(t) {
  const W = orbCanvas.width, C = W / 2, R = W * 0.22;
  const target = PALETTE[state] || PALETTE.idle;
  for (const k of ["core", "edge", "ring"]) col[k] = mix(col[k], target[k], 0.06);

  const inL = state === "listening" || state === "hearing" ? level(analyserIn) : 0;
  const outL = state === "speaking" ? level(analyserOut) : 0;
  levelIn += (inL - levelIn) * 0.25;
  levelOut += (outL - levelOut) * 0.3;

  const calm = state === "idle" || state === "resting";
  const breathe = Math.sin(t / (calm ? 1400 : 900)) * 0.5 + 0.5;
  const energy = Math.max(levelIn * 0.9, levelOut);
  const r = R * (1 + breathe * (calm ? 0.04 : 0.06) + energy * 0.22);
  const maxR = C * 0.98; // everything stays inside the canvas: no visible square edge

  oc.clearRect(0, 0, W, W);

  // outer haze
  const haze = oc.createRadialGradient(C, C, r * 0.6, C, C, maxR);
  haze.addColorStop(0, rgba(col.edge, calm ? 0.22 : 0.32 + energy * 0.25));
  haze.addColorStop(1, rgba(col.edge, 0));
  oc.fillStyle = haze;
  oc.beginPath();
  oc.arc(C, C, maxR, 0, Math.PI * 2);
  oc.fill();

  // ripples
  const rings = state === "thinking" ? 3 : 4;
  for (let i = 0; i < rings; i++) {
    const phase = ((t / (state === "thinking" ? 1600 : 2600)) + i / rings) % 1;
    const rr = Math.min(maxR, r * (1.05 + phase * (0.9 + energy * 0.8)));
    oc.beginPath();
    if (state === "thinking") {
      const a0 = t / 700 + (i * Math.PI * 2) / rings;
      oc.arc(C, C, r * 1.25 + i * 10, a0, a0 + Math.PI * 0.9);
      oc.strokeStyle = rgba(col.ring, 0.35 - i * 0.07);
      oc.lineWidth = 3;
    } else {
      oc.arc(C, C, rr, 0, Math.PI * 2);
      const fadeOut = Math.max(0, 1 - rr / maxR) * 4; // rings fade before the edge
      oc.strokeStyle = rgba(col.ring, Math.min(1, fadeOut) * (1 - phase) * (calm ? 0.12 : 0.22 + energy * 0.3));
      oc.lineWidth = 2;
    }
    oc.stroke();
  }

  // glow (a gradient halo; shadowBlur is far more expensive to draw)
  const haloR = Math.min(maxR, r * (1.45 + energy * 0.35));
  const halo = oc.createRadialGradient(C, C, r * 0.85, C, C, haloR);
  halo.addColorStop(0, rgba(col.edge, 0.55));
  halo.addColorStop(1, rgba(col.edge, 0));
  oc.fillStyle = halo;
  oc.beginPath();
  oc.arc(C, C, haloR, 0, Math.PI * 2);
  oc.fill();

  // core
  const g = oc.createRadialGradient(C - r * 0.25, C - r * 0.3, r * 0.1, C, C, r);
  g.addColorStop(0, rgba([255, 250, 240], 1));
  g.addColorStop(0.35, rgba(col.core, 1));
  g.addColorStop(1, rgba(col.edge, 0.95));
  oc.beginPath();
  oc.arc(C, C, r, 0, Math.PI * 2);
  oc.fillStyle = g;
  oc.fill();

  // soft inner swirl
  oc.save();
  oc.beginPath();
  oc.arc(C, C, r, 0, Math.PI * 2);
  oc.clip();
  for (let i = 0; i < 3; i++) {
    const a = t / (3000 + i * 900) + i * 2.1;
    const x = C + Math.cos(a) * r * 0.35, y = C + Math.sin(a * 1.3) * r * 0.3;
    const s = oc.createRadialGradient(x, y, 0, x, y, r * 0.7);
    s.addColorStop(0, rgba([255, 255, 255], 0.16 + energy * 0.12));
    s.addColorStop(1, rgba([255, 255, 255], 0));
    oc.fillStyle = s;
    oc.fillRect(0, 0, W, W);
  }
  oc.restore();
}

// ------------------------------------------------------------------ drawing: night sky

const sky = $("sky"), sc = sky.getContext("2d");
let stars = [];
function resizeSky() {
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  sky.width = innerWidth * dpr;
  sky.height = innerHeight * dpr;
  sc.setTransform(dpr, 0, 0, dpr, 0, 0);
  const n = Math.round((innerWidth * innerHeight) / 9000);
  stars = Array.from({ length: n }, () => ({
    x: Math.random() * innerWidth, y: Math.random() * innerHeight,
    r: Math.random() * 1.2 + 0.2, p: Math.random() * Math.PI * 2, s: 0.4 + Math.random() * 1.2,
    v: 0.02 + Math.random() * 0.05,
  }));
}
function drawSky(t) {
  sc.clearRect(0, 0, innerWidth, innerHeight);
  for (const s of stars) {
    s.y -= s.v;
    if (s.y < -2) { s.y = innerHeight + 2; s.x = Math.random() * innerWidth; }
    const a = 0.25 + 0.55 * (0.5 + 0.5 * Math.sin(t / 1000 * s.s + s.p));
    sc.beginPath();
    sc.arc(s.x, s.y, s.r, 0, Math.PI * 2);
    sc.fillStyle = `rgba(255, 236, 220, ${a})`;
    sc.fill();
  }
}

const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
// 30 fps is plenty for a slow, breathing orb, and leaves the computer free for
// Amma's voice; while her voice is being made ("thinking"), draw even less often.
let lastDraw = 0;
function frame(t) {
  const interval = state === "thinking" ? 66 : 33;
  if (t - lastDraw >= interval) {
    lastDraw = t;
    drawOrb(reduceMotion ? 0 : t);
    if (!reduceMotion) drawSky(t);
  }
  requestAnimationFrame(frame);
}
addEventListener("resize", resizeSky);
resizeSky();
if (reduceMotion) drawSky(0);
requestAnimationFrame(frame);
refreshStatus();
setState("idle");
