// Carga "node:test" para usar su API en Node.js.
const { test } = require("node:test");
// Carga "node:assert/strict" para usar su API en Node.js.
const assert = require("node:assert/strict");
// Carga "node:fs" para usar su API en Node.js.
const fs = require("node:fs");
// Carga "node:vm" para usar su API en Node.js.
const vm = require("node:vm");
// Carga "../app/static/acoustic.js" para usar su API en Node.js.
const Acoustic = require("../app/static/acoustic.js");
// Carga "../app/static/acoustic-link.js" para usar su API en Node.js.
const AcousticLink = require("../app/static/acoustic-link.js");

// Define chat, operación utilizada por el flujo de este módulo.
function chat({ denyMicrophone = false, worklet = false, voiceProcessing = false } = {}) {
  // Agrupa las operaciones y el estado de Element.
  class Element {
    // Inicializa los datos que cada instancia necesita conservar entre llamadas.
    constructor() {
      // Actualiza el valor calculado para el siguiente paso.
      this.value = ""; this.selectionStart = 0; this.clientWidth = 320; this.scrollHeight = 46;
      // Actualiza el valor de «children» para el siguiente paso.
      this.children = []; this.events = {}; this.attributes = {};
      // Actualiza el valor de «style» para el siguiente paso.
      this.style = { setProperty: (key, value) => { this.style[key] = value; } };
      // Define el valor de «classes».
      const classes = new Set();
      // Actualiza el valor de «classList» para el siguiente paso.
      this.classList = { toggle: (key, value) => value ? classes.add(key) : classes.delete(key),
        // Incluye el valor de «contains» en este objeto.
        contains: key => classes.has(key), add: key => classes.add(key) };
    }
    // Define addEventListener, operación utilizada por el flujo de este módulo.
    addEventListener(name, fn) { this.events[name] = fn; }
    // Define setAttribute, operación utilizada por el flujo de este módulo.
    setAttribute(key, value) { this.attributes[key] = value; }
    // Define append, operación utilizada por el flujo de este módulo.
    append(...elements) { this.children.push(...elements); }
    // Define remove, operación utilizada por el flujo de este módulo.
    remove() {}
    // Define childElementCount, operación utilizada por el flujo de este módulo.
    get childElementCount() { return this.children.length; }
  }
  // Define el valor de «elements» a partir de fromEntries.
  const elements = Object.fromEntries(["tx-text", "btn-send", "btn-listen", "band-select", "baud-select",
    "arcane-eye", "byte-count", "message-hint", "listen-status", "notice", "empty-state", "messages",
    "message-form", "send-hint", "channel-tag", "level-select", "btn-prepare", "btn-calibrate",
    "calibration-status", "audio-info"].map(id => [id, new Element()]));
  // Actualiza el valor calculado para el siguiente paso.
  elements["band-select"].value = "ultra";
  // Actualiza el valor calculado para el siguiente paso.
  elements["baud-select"].value = "240";
  // Actualiza el valor calculado para el siguiente paso.
  elements["level-select"].value = "0.1";
  // Define la pista de audio del micrófono.
  const track = { stopped: 0, stop() { this.stopped++; }, addEventListener() {},
    // Incluye el valor de «getSettings» en este objeto.
    getSettings: () => ({ noiseSuppression: voiceProcessing }) };
  // Define el valor de «sources».
  const sources = [], processors = [], timers = [], modules = [];
  // Define el valor de «node».
  const node = () => ({ connect() {}, disconnect() {} });
  // Agrupa las operaciones y el estado de AudioContext.
  class AudioContext {
    // Inicializa los datos que cada instancia necesita conservar entre llamadas.
    constructor() { this.state = "running"; this.sampleRate = 48000;
      // Evalúa worklet para decidir si entra en esta rama.
      if (worklet) this.audioWorklet = { addModule: async path => modules.push(path) }; }
    // Define resume, operación utilizada por el flujo de este módulo.
    async resume() { this.state = "running"; }
    // Define createMediaStreamSource, operación utilizada por el flujo de este módulo.
    createMediaStreamSource() { return node(); }
    // Define createBiquadFilter, operación utilizada por el flujo de este módulo.
    createBiquadFilter() { return { ...node(), frequency: {}, Q: {} }; }
    // Define createScriptProcessor, operación utilizada por el flujo de este módulo.
    createScriptProcessor() { const processor = node(); processors.push(processor); return processor; }
    // Define createBuffer, operación utilizada por el flujo de este módulo.
    createBuffer(channels, size, rate) { return { duration: size / rate, getChannelData: () => new Float32Array(size) }; }
    // Define createBufferSource, operación utilizada por el flujo de este módulo.
    createBufferSource() { const source = { ...node(), start() {}, stop() {} }; sources.push(source); return source; }
  }
  // Define el valor de «context» a partir de createContext.
  const context = vm.createContext({
    Acoustic, AcousticLink, TextEncoder, TextDecoder, Float32Array, Uint8Array, Uint32Array,
    // Incluye el valor de «crypto» en este objeto.
    crypto: require("node:crypto").webcrypto, Date,
    // Incluye el valor de «setTimeout» en este objeto.
    setTimeout: (fn, ms) => { timers.push({ fn, ms }); return timers.length; }, clearTimeout() {},
    // Incluye el valor de «getComputedStyle» en este objeto.
    getComputedStyle: () => ({ font: "13px sans-serif", paddingLeft: "4px", paddingRight: "4px" }),
    // Incluye el valor de «document» en este objeto.
    document: { hidden: false, getElementById: id => elements[id], addEventListener() {},
      // Incluye el valor de «createElement» en este objeto.
      createElement: tag => tag === "canvas" ? { getContext: () => ({ measureText: text => ({ width: [...text].length * 8 }) }) } : new Element() },
    // Incluye el valor de «window» en este objeto.
    window: { AudioContext, AudioWorkletNode: class {
      // Inicializa los datos que cada instancia necesita conservar entre llamadas.
      constructor() { Object.assign(this, node()); this.port = { close() {} }; processors.push(this); }
    }, addEventListener() {} }, location: { protocol: "http:" },
    // Incluye el valor de «navigator» en este objeto.
    navigator: { mediaDevices: { getUserMedia: async () => {
      // Rechaza esta operación cuando la entrada o el estado no cumple la condición.
      if (denyMicrophone) throw Object.assign(new Error(), { name: "NotAllowedError" });
      // Devuelve el resultado a quien llamó esta operación.
      return { getTracks: () => [track] };
    } } }
  });
  // Ejecuta runInContext con los datos de este paso.
  vm.runInContext(fs.readFileSync(require.resolve("../app/static/chat.js"), "utf8"), context);
  // Devuelve el resultado a quien llamó esta operación.
  return { context, elements, track, sources, processors, timers, modules };
}

// Caso automatizado que verifica el comportamiento descrito en el título.
test("the eye follows the caret, follows edits backwards, and recenters on empty input", () => {
  // Define el valor de «chat» a partir de chat.
  const { context, elements } = chat();
  // Define el control de entrada.
  const input = elements["tx-text"], eye = elements["arcane-eye"];
  // Actualiza el valor calculado para el siguiente paso.
  input.value = "A".repeat(30);
  // Actualiza el valor de «selectionStart» para el siguiente paso.
  input.selectionStart = 30;
  // Ejecuta updateComposer con los datos de este paso.
  context.updateComposer();
  // Define el valor de «end» a partir de parseFloat.
  const end = parseFloat(eye.style["--gaze-x"]);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.ok(end > 0 && end <= 20);
  // Actualiza el valor de «selectionStart» para el siguiente paso.
  input.selectionStart = 3;
  // Ejecuta select con los datos de este paso.
  input.events.select();
  // Comprueba el resultado esperado de este caso de prueba.
  assert.ok(parseFloat(eye.style["--gaze-x"]) < end);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.ok(Number.parseFloat(eye.style["--gaze-y"]) > 0);
  // Actualiza el valor calculado para el siguiente paso.
  input.value = "";
  // Ejecuta updateComposer con los datos de este paso.
  context.updateComposer();
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(eye.style["--gaze-x"], "0.00px");
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(eye.style["--gaze-y"], "0.00px");
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("the byte counter appears near the limit and oversized UTF-8 messages cannot be sent", () => {
  // Define el valor de «chat» a partir de chat.
  const { context, elements } = chat();
  // Define el control de entrada.
  const input = elements["tx-text"], counter = elements["byte-count"];
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(counter.hidden, true);
  // Actualiza el valor calculado para el siguiente paso.
  input.value = "ñ".repeat(24);
  // Ejecuta updateComposer con los datos de este paso.
  context.updateComposer();
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(counter.hidden, false);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(counter.textContent, "48 / 64 bytes");
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(elements["btn-send"].disabled, false);
  // Actualiza el valor calculado para el siguiente paso.
  input.value = "ñ".repeat(33);
  // Ejecuta updateComposer con los datos de este paso.
  context.updateComposer();
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(counter.classList.contains("over-limit"), true);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(elements["btn-send"].disabled, true);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(input.attributes["aria-invalid"], "true");
  // Actualiza el valor calculado para el siguiente paso.
  input.value = "Hola";
  // Ejecuta updateComposer con los datos de este paso.
  context.updateComposer();
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(counter.hidden, true);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(elements["btn-send"].disabled, false);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("the composer stays compact when empty and grows only for actual message content", () => {
  // Define el valor de «chat» a partir de chat.
  const { context, elements } = chat();
  // Define el control de entrada.
  const input = elements["tx-text"];
  // Actualiza el valor de «scrollHeight» para el siguiente paso.
  input.scrollHeight = 90; // A mobile browser may measure the wrapping placeholder.
  // Ejecuta updateComposer con los datos de este paso.
  context.updateComposer();
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(input.style.height, "48px");
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(input.style.overflowY, "hidden");
  // Actualiza el valor calculado para el siguiente paso.
  input.value = "Hola\nOtro mensaje";
  // Actualiza el valor de «scrollHeight» para el siguiente paso.
  input.scrollHeight = 72;
  // Ejecuta updateComposer con los datos de este paso.
  context.updateComposer();
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(input.style.height, "74px");
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(input.style.overflowY, "hidden");
  // Actualiza el valor de «scrollHeight» para el siguiente paso.
  input.scrollHeight = 180;
  // Ejecuta updateComposer con los datos de este paso.
  context.updateComposer();
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(input.style.height, "110px");
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(input.style.overflowY, "auto");
  // Actualiza el valor calculado para el siguiente paso.
  input.value = "";
  // Ejecuta updateComposer con los datos de este paso.
  context.updateComposer();
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(input.style.height, "48px");
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(input.style.overflowY, "hidden");
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("the iris turns gently and stays near the center without disappearing behind the lid", () => {
  // Define el valor de «chat» a partir de chat.
  const { context, elements } = chat();
  // Define el control de entrada.
  const input = elements["tx-text"], eye = elements["arcane-eye"];
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(Number(eye.style["--gaze-d"]), 1);
  // Actualiza el valor de «clientWidth» para el siguiente paso.
  input.clientWidth = 328;
  // Actualiza el valor calculado para el siguiente paso.
  input.value = "A".repeat(20);
  // Actualiza el valor de «selectionStart» para el siguiente paso.
  input.selectionStart = input.value.length;
  // Ejecuta updateComposer con los datos de este paso.
  context.updateComposer();
  // Define el valor de «firstLineScale» a partir de Number.
  const firstLineScale = Number(eye.style["--gaze-d"]);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(Number(eye.style["--gaze-a"]), 1); // Looking straight down keeps the iris width.
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(Number(eye.style["--gaze-c"]), 0);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.ok(firstLineScale > 0.9 && firstLineScale < 1);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.ok(parseFloat(eye.style["--gaze-y"]) < 21);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.ok(parseFloat(eye.style["--gaze-y"]) + 34 * firstLineScale < 56);
  // Actualiza el valor de «selectionStart» para el siguiente paso.
  input.selectionStart = 0;
  // Ejecuta updateEye con los datos de este paso.
  context.updateEye();
  // Define el valor de «leftShear» a partir de Number.
  const leftShear = Number(eye.style["--gaze-c"]);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.ok(leftShear > 0 && leftShear < 0.08);
  // Actualiza el valor calculado para el siguiente paso.
  input.value = "A".repeat(38);
  // Actualiza el valor de «selectionStart» para el siguiente paso.
  input.selectionStart = 38;
  // Ejecuta updateEye con los datos de este paso.
  context.updateEye();
  // Comprueba el resultado esperado de este caso de prueba.
  assert.ok(Number(eye.style["--gaze-c"]) < 0); // Pupil leans the other way on the right.
  // Actualiza el valor calculado para el siguiente paso.
  input.value = "Hola\nOtra línea";
  // Actualiza el valor de «selectionStart» para el siguiente paso.
  input.selectionStart = input.value.length;
  // Ejecuta updateComposer con los datos de este paso.
  context.updateComposer();
  // Comprueba el resultado esperado de este caso de prueba.
  assert.ok(Number(eye.style["--gaze-d"]) < firstLineScale);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.ok(parseFloat(eye.style["--gaze-y"]) < 21);
  // Actualiza el valor calculado para el siguiente paso.
  input.value = "";
  // Ejecuta updateComposer con los datos de este paso.
  context.updateComposer();
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(Number(eye.style["--gaze-a"]), 1);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(Number(eye.style["--gaze-c"]), 0);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(Number(eye.style["--gaze-d"]), 1);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("the listening switch activates the microphone and releases it when switched off", async () => {
  // Define el valor de «chat» a partir de chat.
  const { elements, track } = chat();
  // Define el valor de «toggle».
  const toggle = elements["btn-listen"];
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(toggle.attributes["aria-checked"], "false");
  // Ejecuta click con los datos de este paso.
  await toggle.events.click();
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(toggle.attributes["aria-checked"], "true");
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(elements["listen-status"].textContent, "Activada");
  // Ejecuta click con los datos de este paso.
  await toggle.events.click();
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(toggle.attributes["aria-checked"], "false");
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(track.stopped, 1);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("denied permission leaves the switch off and displays a useful error", async () => {
  // Define el valor de «chat» a partir de chat.
  const { elements } = chat({ denyMicrophone: true });
  // Ejecuta click con los datos de este paso.
  await elements["btn-listen"].events.click();
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(elements["btn-listen"].attributes["aria-checked"], "false");
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(elements["btn-listen"].disabled, false);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.match(elements.notice.textContent, /Permite el micrófono/);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("the eye stays closed and pulsing until audio emission finishes", async () => {
  // Define el valor de «chat» a partir de chat.
  const { context, elements, sources, timers } = chat();
  // Actualiza el valor calculado para el siguiente paso.
  elements["tx-text"].value = "Hola";
  // Ejecuta updateComposer con los datos de este paso.
  context.updateComposer();
  // Ejecuta startListening con los datos de este paso.
  await context.startListening();
  // Define el valor de «emitting» a partir de playPacket.
  const emitting = context.playPacket({ type: Acoustic.DATA, id: 123, peer: 0, part: 0, total: 1,
    // Incluye los bytes del contenido en este objeto.
    payload: new TextEncoder().encode("Hola") }, { ...Acoustic.PROFILES.ultra, baud: 240, gain: 0.1 });
  await new Promise(setImmediate);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(elements["arcane-eye"].classList.contains("is-sending"), true);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(elements["btn-listen"].disabled, true);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(elements["btn-send"].disabled, true);
  // Ejecuta onended con los datos de este paso.
  sources[0].onended();
  // Ejecuta fn con los datos de este paso.
  timers.at(-1).fn();
  // Ejecuta emitting con los datos de este paso.
  await emitting;
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(elements["arcane-eye"].classList.contains("is-sending"), false);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(elements["btn-listen"].disabled, false);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("sending permission denial preserves the draft and never creates a delivery bubble", async () => {
  // Define el valor de «chat» a partir de chat.
  const { context, elements, sources } = chat({ denyMicrophone: true });
  // Actualiza el valor calculado para el siguiente paso.
  elements["tx-text"].value = "Mi mensaje"; context.updateComposer();
  // Ejecuta transmit con los datos de este paso.
  await context.transmit({ preventDefault() {} });
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(elements["tx-text"].value, "Mi mensaje");
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(elements.messages.children.length, 0); assert.equal(sources.length, 0);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("reusing an active microphone does not invalidate its capture callback", async () => {
  // Define el valor de «chat» a partir de chat.
  const { context, processors } = chat();
  // Ejecuta startListening con los datos de este paso.
  await context.startListening();
  // Ejecuta runInContext con los datos de este paso.
  vm.runInContext("globalThis.captured = 0; receivers = [{ push() { globalThis.captured++; } }]", context);
  // Ejecuta startListening con los datos de este paso.
  await context.startListening();
  // Ejecuta onaudioprocess con los datos de este paso.
  processors[0].onaudioprocess({ outputBuffer: { getChannelData: () => new Float32Array(2048) },
    // Incluye el valor de «inputBuffer» en este objeto.
    inputBuffer: { getChannelData: () => new Float32Array(2048) } });
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(context.captured, 1); assert.equal(processors.length, 1);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("failed acoustic confirmation restores the draft and does not claim delivery", async () => {
  // Define el valor de «chat» a partir de chat.
  const { context, elements } = chat();
  // Ejecuta runInContext con los datos de este paso.
  vm.runInContext('link.send = async () => { throw new Error("Sin confirmación"); }', context);
  // Actualiza el valor calculado para el siguiente paso.
  elements["tx-text"].value = "Hola"; context.updateComposer();
  // Ejecuta transmit con los datos de este paso.
  await context.transmit({ preventDefault() {} });
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(elements["tx-text"].value, "Hola");
  // Comprueba el resultado esperado de este caso de prueba.
  assert.match(elements.messages.children[0].children[1].textContent, /sin confirmación/);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(elements.messages.children[0].classList.contains("failed"), true);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(elements["send-hint"].hidden, true);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("calibration listening uses all candidate bands and applies a matching return level", async () => {
  // Define el valor de «chat» a partir de chat.
  const { context, elements } = chat();
  // Ejecuta prepareCalibration con los datos de este paso.
  await context.prepareCalibration();
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(elements["band-select"].disabled, true);
  // Ejecuta runInContext con los datos de este paso.
  vm.runInContext('link.receive = (packet, params) => { globalThis.returnLevel = params.gain; }; receivers[0].onPacket({}, {})', context);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(context.returnLevel, 0.1);
  // Ejecuta applySettings con los datos de este paso.
  context.applySettings({ ...Acoustic.PROFILES.high, baud: 120, gain: 0.22 });
  // Ejecuta runInContext con los datos de este paso.
  vm.runInContext('receivers[0].onPacket({}, {})', context);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(context.returnLevel, 0.22);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(elements["band-select"].value, "high");
  // Ejecuta prepareCalibration con los datos de este paso.
  await context.prepareCalibration();
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(elements["band-select"].disabled, false);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("AudioWorklet capture transfers contiguous PCM and never routes microphone audio to speakers", () => {
  // Inicializa el valor de «Capture».
  let Capture;
  // Define el valor de «chunks».
  const chunks = [];
  // Define el valor de «context» a partir de createContext.
  const context = vm.createContext({ Float32Array,
    // Incluye el valor de «AudioWorkletProcessor» en este objeto.
    AudioWorkletProcessor: class { constructor() { this.port = { postMessage: samples => chunks.push(samples) }; } },
    // Incluye el valor de «registerProcessor» en este objeto.
    registerProcessor: (name, Class) => { Capture = Class; } });
  // Ejecuta runInContext con los datos de este paso.
  vm.runInContext(fs.readFileSync(require.resolve("../app/static/microphone-worklet.js"), "utf8"), context);
  // Define el valor de «capture».
  const capture = new Capture();
  // Procesa los elementos mientras se cumpla n < 32.
  for (let n = 0; n < 32; n++) {
    // Define el control de entrada.
    const input = Float32Array.from({ length: 128 }, (_, k) => n * 128 + k);
    // Define el canal de salida.
    const output = new Float32Array(128).fill(1);
    // Comprueba el resultado esperado de este caso de prueba.
    assert.equal(capture.process([[input]], [[output]]), true);
    // Comprueba el resultado esperado de este caso de prueba.
    assert.ok(output.every(sample => sample === 0));
  }
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(chunks.length, 2);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(chunks[0][0], 0); assert.equal(chunks[0][2047], 2047);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(chunks[1][0], 2048); assert.equal(chunks[1][2047], 4095);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("modern capture loads the AudioWorklet once and reports forced voice processing", async () => {
  // Define el valor de «chat» a partir de chat.
  const { context, elements, processors, modules } = chat({ worklet: true, voiceProcessing: true });
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(await context.startListening(), true);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.deepEqual(modules, ["/static/microphone-worklet.js"]);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(typeof processors[0].port.onmessage, "function");
  // Comprueba el resultado esperado de este caso de prueba.
  assert.match(elements["audio-info"].textContent, /procesamiento de voz activo/);
  // Ejecuta stopListening con los datos de este paso.
  context.stopListening();
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(processors[0].port.onmessage, null);
  // Ejecuta startListening con los datos de este paso.
  await context.startListening();
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(modules.length, 1);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("a running calibration can be stopped while sound is being emitted", async () => {
  // Define el valor de «chat» a partir de chat.
  const { context, elements, sources } = chat();
  // Define el valor de «testing» a partir de calibrate.
  const testing = context.calibrate();
  await new Promise(setImmediate);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(elements["btn-calibrate"].disabled, false);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(elements["btn-calibrate"].textContent, "Detener prueba");
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(sources.length, 1);
  // Ejecuta calibrate con los datos de este paso.
  await context.calibrate();
  // Ejecuta testing con los datos de este paso.
  await testing;
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(elements["btn-calibrate"].textContent, "Probar canal");
  // Comprueba el resultado esperado de este caso de prueba.
  assert.match(elements["calibration-status"].textContent, /detenida/);
});
