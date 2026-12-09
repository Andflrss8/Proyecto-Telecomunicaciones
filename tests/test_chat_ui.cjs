const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const Acoustic = require("../app/static/acoustic.js");
const AcousticLink = require("../app/static/acoustic-link.js");

function chat({ denyMicrophone = false, worklet = false, voiceProcessing = false } = {}) {
  class Element {
    constructor() {
      this.value = ""; this.selectionStart = 0; this.clientWidth = 320; this.scrollHeight = 46;
      this.children = []; this.events = {}; this.attributes = {};
      this.style = { setProperty: (key, value) => { this.style[key] = value; } };
      const classes = new Set();
      this.classList = { toggle: (key, value) => value ? classes.add(key) : classes.delete(key),
        contains: key => classes.has(key), add: key => classes.add(key) };
    }
    addEventListener(name, fn) { this.events[name] = fn; }
    setAttribute(key, value) { this.attributes[key] = value; }
    append(...elements) { this.children.push(...elements); }
    remove() {}
    get childElementCount() { return this.children.length; }
  }
  const elements = Object.fromEntries(["tx-text", "btn-send", "btn-listen", "band-select", "baud-select",
    "arcane-eye", "byte-count", "message-hint", "listen-status", "notice", "empty-state", "messages",
    "message-form", "send-hint", "channel-tag", "level-select", "btn-prepare", "btn-calibrate",
    "calibration-status", "audio-info"].map(id => [id, new Element()]));
  elements["band-select"].value = "ultra";
  elements["baud-select"].value = "240";
  elements["level-select"].value = "0.1";
  const track = { stopped: 0, stop() { this.stopped++; }, addEventListener() {},
    getSettings: () => ({ noiseSuppression: voiceProcessing }) };
  const sources = [], processors = [], timers = [], modules = [];
  const node = () => ({ connect() {}, disconnect() {} });
  class AudioContext {
    constructor() { this.state = "running"; this.sampleRate = 48000;
      if (worklet) this.audioWorklet = { addModule: async path => modules.push(path) }; }
    async resume() { this.state = "running"; }
    createMediaStreamSource() { return node(); }
    createBiquadFilter() { return { ...node(), frequency: {}, Q: {} }; }
    createScriptProcessor() { const processor = node(); processors.push(processor); return processor; }
    createBuffer(channels, size, rate) { return { duration: size / rate, getChannelData: () => new Float32Array(size) }; }
    createBufferSource() { const source = { ...node(), start() {}, stop() {} }; sources.push(source); return source; }
  }
  const context = vm.createContext({
    Acoustic, AcousticLink, TextEncoder, TextDecoder, Float32Array, Uint8Array, Uint32Array,
    crypto: require("node:crypto").webcrypto, Date,
    setTimeout: (fn, ms) => { timers.push({ fn, ms }); return timers.length; }, clearTimeout() {},
    getComputedStyle: () => ({ font: "13px sans-serif", paddingLeft: "4px", paddingRight: "4px" }),
    document: { hidden: false, getElementById: id => elements[id], addEventListener() {},
      createElement: tag => tag === "canvas" ? { getContext: () => ({ measureText: text => ({ width: [...text].length * 8 }) }) } : new Element() },
    window: { AudioContext, AudioWorkletNode: class {
      constructor() { Object.assign(this, node()); this.port = { close() {} }; processors.push(this); }
    }, addEventListener() {} }, location: { protocol: "http:" },
    navigator: { mediaDevices: { getUserMedia: async () => {
      if (denyMicrophone) throw Object.assign(new Error(), { name: "NotAllowedError" });
      return { getTracks: () => [track] };
    } } }
  });
  vm.runInContext(fs.readFileSync(require.resolve("../app/static/chat.js"), "utf8"), context);
  return { context, elements, track, sources, processors, timers, modules };
}

test("the eye follows the caret, follows edits backwards, and recenters on empty input", () => {
  const { context, elements } = chat();
  const input = elements["tx-text"], eye = elements["arcane-eye"];
  input.value = "A".repeat(30);
  input.selectionStart = 30;
  context.updateComposer();
  const end = parseFloat(eye.style["--gaze-x"]);
  assert.ok(end > 0 && end <= 20);
  input.selectionStart = 3;
  input.events.select();
  assert.ok(parseFloat(eye.style["--gaze-x"]) < end);
  assert.ok(Number.parseFloat(eye.style["--gaze-y"]) > 0);
  input.value = "";
  context.updateComposer();
  assert.equal(eye.style["--gaze-x"], "0.00px");
  assert.equal(eye.style["--gaze-y"], "0.00px");
});

test("the byte counter appears near the limit and oversized UTF-8 messages cannot be sent", () => {
  const { context, elements } = chat();
  const input = elements["tx-text"], counter = elements["byte-count"];
  assert.equal(counter.hidden, true);
  input.value = "ñ".repeat(24);
  context.updateComposer();
  assert.equal(counter.hidden, false);
  assert.equal(counter.textContent, "48 / 64 bytes");
  assert.equal(elements["btn-send"].disabled, false);
  input.value = "ñ".repeat(33);
  context.updateComposer();
  assert.equal(counter.classList.contains("over-limit"), true);
  assert.equal(elements["btn-send"].disabled, true);
  assert.equal(input.attributes["aria-invalid"], "true");
  input.value = "Hola";
  context.updateComposer();
  assert.equal(counter.hidden, true);
  assert.equal(elements["btn-send"].disabled, false);
});

test("the composer stays compact when empty and grows only for actual message content", () => {
  const { context, elements } = chat();
  const input = elements["tx-text"];
  input.scrollHeight = 90; // A mobile browser may measure the wrapping placeholder.
  context.updateComposer();
  assert.equal(input.style.height, "48px");
  assert.equal(input.style.overflowY, "hidden");
  input.value = "Hola\nOtro mensaje";
  input.scrollHeight = 72;
  context.updateComposer();
  assert.equal(input.style.height, "74px");
  assert.equal(input.style.overflowY, "hidden");
  input.scrollHeight = 180;
  context.updateComposer();
  assert.equal(input.style.height, "110px");
  assert.equal(input.style.overflowY, "auto");
  input.value = "";
  context.updateComposer();
  assert.equal(input.style.height, "48px");
  assert.equal(input.style.overflowY, "hidden");
});

test("the iris turns gently and stays near the center without disappearing behind the lid", () => {
  const { context, elements } = chat();
  const input = elements["tx-text"], eye = elements["arcane-eye"];
  assert.equal(Number(eye.style["--gaze-d"]), 1);
  input.clientWidth = 328;
  input.value = "A".repeat(20);
  input.selectionStart = input.value.length;
  context.updateComposer();
  const firstLineScale = Number(eye.style["--gaze-d"]);
  assert.equal(Number(eye.style["--gaze-a"]), 1); // Looking straight down keeps the iris width.
  assert.equal(Number(eye.style["--gaze-c"]), 0);
  assert.ok(firstLineScale > 0.9 && firstLineScale < 1);
  assert.ok(parseFloat(eye.style["--gaze-y"]) < 21);
  assert.ok(parseFloat(eye.style["--gaze-y"]) + 34 * firstLineScale < 56);
  input.selectionStart = 0;
  context.updateEye();
  const leftShear = Number(eye.style["--gaze-c"]);
  assert.ok(leftShear > 0 && leftShear < 0.08);
  input.value = "A".repeat(38);
  input.selectionStart = 38;
  context.updateEye();
  assert.ok(Number(eye.style["--gaze-c"]) < 0); // Pupil leans the other way on the right.
  input.value = "Hola\nOtra línea";
  input.selectionStart = input.value.length;
  context.updateComposer();
  assert.ok(Number(eye.style["--gaze-d"]) < firstLineScale);
  assert.ok(parseFloat(eye.style["--gaze-y"]) < 21);
  input.value = "";
  context.updateComposer();
  assert.equal(Number(eye.style["--gaze-a"]), 1);
  assert.equal(Number(eye.style["--gaze-c"]), 0);
  assert.equal(Number(eye.style["--gaze-d"]), 1);
});

test("the listening switch activates the microphone and releases it when switched off", async () => {
  const { elements, track } = chat();
  const toggle = elements["btn-listen"];
  assert.equal(toggle.attributes["aria-checked"], "false");
  await toggle.events.click();
  assert.equal(toggle.attributes["aria-checked"], "true");
  assert.equal(elements["listen-status"].textContent, "Activada");
  await toggle.events.click();
  assert.equal(toggle.attributes["aria-checked"], "false");
  assert.equal(track.stopped, 1);
});

test("denied permission leaves the switch off and displays a useful error", async () => {
  const { elements } = chat({ denyMicrophone: true });
  await elements["btn-listen"].events.click();
  assert.equal(elements["btn-listen"].attributes["aria-checked"], "false");
  assert.equal(elements["btn-listen"].disabled, false);
  assert.match(elements.notice.textContent, /Permite el micrófono/);
});

test("the eye stays closed and pulsing until audio emission finishes", async () => {
  const { context, elements, sources, timers } = chat();
  elements["tx-text"].value = "Hola";
  context.updateComposer();
  await context.startListening();
  const emitting = context.playPacket({ type: Acoustic.DATA, id: 123, peer: 0, part: 0, total: 1,
    payload: new TextEncoder().encode("Hola") }, { ...Acoustic.PROFILES.ultra, baud: 240, gain: 0.1 });
  await new Promise(setImmediate);
  assert.equal(elements["arcane-eye"].classList.contains("is-sending"), true);
  assert.equal(elements["btn-listen"].disabled, true);
  assert.equal(elements["btn-send"].disabled, true);
  sources[0].onended();
  timers.at(-1).fn();
  await emitting;
  assert.equal(elements["arcane-eye"].classList.contains("is-sending"), false);
  assert.equal(elements["btn-listen"].disabled, false);
});

test("sending permission denial preserves the draft and never creates a delivery bubble", async () => {
  const { context, elements, sources } = chat({ denyMicrophone: true });
  elements["tx-text"].value = "Mi mensaje"; context.updateComposer();
  await context.transmit({ preventDefault() {} });
  assert.equal(elements["tx-text"].value, "Mi mensaje");
  assert.equal(elements.messages.children.length, 0); assert.equal(sources.length, 0);
});

test("reusing an active microphone does not invalidate its capture callback", async () => {
  const { context, processors } = chat();
  await context.startListening();
  vm.runInContext("globalThis.captured = 0; receivers = [{ push() { globalThis.captured++; } }]", context);
  await context.startListening();
  processors[0].onaudioprocess({ outputBuffer: { getChannelData: () => new Float32Array(2048) },
    inputBuffer: { getChannelData: () => new Float32Array(2048) } });
  assert.equal(context.captured, 1); assert.equal(processors.length, 1);
});

test("failed acoustic confirmation restores the draft and does not claim delivery", async () => {
  const { context, elements } = chat();
  vm.runInContext('link.send = async () => { throw new Error("Sin confirmación"); }', context);
  elements["tx-text"].value = "Hola"; context.updateComposer();
  await context.transmit({ preventDefault() {} });
  assert.equal(elements["tx-text"].value, "Hola");
  assert.match(elements.messages.children[0].children[1].textContent, /sin confirmación/);
  assert.equal(elements.messages.children[0].classList.contains("failed"), true);
  assert.equal(elements["send-hint"].hidden, true);
});

test("calibration listening uses all candidate bands and applies a matching return level", async () => {
  const { context, elements } = chat();
  await context.prepareCalibration();
  assert.equal(elements["band-select"].disabled, true);
  vm.runInContext('link.receive = (packet, params) => { globalThis.returnLevel = params.gain; }; receivers[0].onPacket({}, {})', context);
  assert.equal(context.returnLevel, 0.1);
  context.applySettings({ ...Acoustic.PROFILES.high, baud: 120, gain: 0.22 });
  vm.runInContext('receivers[0].onPacket({}, {})', context);
  assert.equal(context.returnLevel, 0.22);
  assert.equal(elements["band-select"].value, "high");
  await context.prepareCalibration();
  assert.equal(elements["band-select"].disabled, false);
});

test("AudioWorklet capture transfers contiguous PCM and never routes microphone audio to speakers", () => {
  let Capture;
  const chunks = [];
  const context = vm.createContext({ Float32Array,
    AudioWorkletProcessor: class { constructor() { this.port = { postMessage: samples => chunks.push(samples) }; } },
    registerProcessor: (name, Class) => { Capture = Class; } });
  vm.runInContext(fs.readFileSync(require.resolve("../app/static/microphone-worklet.js"), "utf8"), context);
  const capture = new Capture();
  for (let n = 0; n < 32; n++) {
    const input = Float32Array.from({ length: 128 }, (_, k) => n * 128 + k);
    const output = new Float32Array(128).fill(1);
    assert.equal(capture.process([[input]], [[output]]), true);
    assert.ok(output.every(sample => sample === 0));
  }
  assert.equal(chunks.length, 2);
  assert.equal(chunks[0][0], 0); assert.equal(chunks[0][2047], 2047);
  assert.equal(chunks[1][0], 2048); assert.equal(chunks[1][2047], 4095);
});

test("modern capture loads the AudioWorklet once and reports forced voice processing", async () => {
  const { context, elements, processors, modules } = chat({ worklet: true, voiceProcessing: true });
  assert.equal(await context.startListening(), true);
  assert.deepEqual(modules, ["/static/microphone-worklet.js"]);
  assert.equal(typeof processors[0].port.onmessage, "function");
  assert.match(elements["audio-info"].textContent, /procesamiento de voz activo/);
  context.stopListening();
  assert.equal(processors[0].port.onmessage, null);
  await context.startListening();
  assert.equal(modules.length, 1);
});

test("a running calibration can be stopped while sound is being emitted", async () => {
  const { context, elements, sources } = chat();
  const testing = context.calibrate();
  await new Promise(setImmediate);
  assert.equal(elements["btn-calibrate"].disabled, false);
  assert.equal(elements["btn-calibrate"].textContent, "Detener prueba");
  assert.equal(sources.length, 1);
  await context.calibrate();
  await testing;
  assert.equal(elements["btn-calibrate"].textContent, "Probar canal");
  assert.match(elements["calibration-status"].textContent, /detenida/);
});
