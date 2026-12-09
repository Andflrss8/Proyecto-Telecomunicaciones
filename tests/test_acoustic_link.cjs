// Carga "node:test" para usar su API en Node.js.
const { test } = require("node:test");
// Carga "node:assert/strict" para usar su API en Node.js.
const assert = require("node:assert/strict");
// Carga "node:fs" para usar su API en Node.js.
const fs = require("node:fs");
// Carga "node:vm" para usar su API en Node.js.
const vm = require("node:vm");
// Carga "../app/static/acoustic.js" para usar su API en Node.js.
const A = require("../app/static/acoustic.js");
// Carga "../app/static/acoustic-link.js" para usar su API en Node.js.
const { Link } = require("../app/static/acoustic-link.js");
// Define el valor de «base».
const base = { sampleRate: 48000, ...A.PROFILES.ultra, baud: 240, gain: 0.1 };

// Define browserTimers, operación utilizada por el flujo de este módulo.
function browserTimers() {
  // Define el valor de «context» a partir de createContext.
  const context = vm.createContext({ Acoustic: A, Uint8Array, TextEncoder, TextDecoder });
  // Ejecuta runInContext con los datos de este paso.
  vm.runInContext(`
    globalThis.jobs = new Map();
    let timerId = 0;
    globalThis.setTimeout = function (callback, milliseconds) {
      "use strict";
      if (this !== globalThis) throw new TypeError("Illegal invocation: setTimeout requires Window");
      jobs.set(++timerId, callback); return timerId;
    };
    globalThis.clearTimeout = function (id) {
      "use strict";
      if (this !== globalThis) throw new TypeError("Can only call Window.clearTimeout on instances of Window");
      jobs.delete(id);
    };
  `, context);
  // Ejecuta runInContext con los datos de este paso.
  vm.runInContext(fs.readFileSync(require.resolve("../app/static/acoustic-link.js"), "utf8"), context);
  // Devuelve el resultado a quien llamó esta operación.
  return { context, BrowserLink: vm.runInContext("AcousticLink.Link", context) };
}

// Caso automatizado que verifica el comportamiento descrito en el título.
test("default browser setTimeout retains its Window receiver when the link waits", async () => {
  // Define el valor de «browserTimers» a partir de browserTimers.
  const { context, BrowserLink } = browserTimers();
  // Define el valor de «link».
  const link = new BrowserLink({ play: async () => {}, onMessage() {}, randomId: () => 123 });
  // Define el valor de «waiting» a partir de delay.
  const waiting = link.delay(10);
  // Ejecuta runInContext con los datos de este paso.
  vm.runInContext("for (const callback of jobs.values()) callback(); jobs.clear();", context);
  // Ejecuta waiting con los datos de este paso.
  await waiting;
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("default browser clearTimeout retains its Window receiver when cancelling replies", () => {
  // Define el valor de «browserTimers» a partir de browserTimers.
  const { context, BrowserLink } = browserTimers();
  // Define el valor de «link».
  const link = new BrowserLink({ play: async () => {}, onMessage() {}, randomId: () => 123,
    // Incluye el valor de «setTimer» en este objeto.
    setTimer: vm.runInContext("setTimeout.bind(globalThis)", context) });
  // Ejecuta schedule con los datos de este paso.
  link.schedule({ type: A.ACK, id: 456, peer: 123, part: 0, total: 1, payload: new Uint8Array() }, base, true);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(vm.runInContext("jobs.size", context), 1);
  // Ejecuta cancel con los datos de este paso.
  link.cancel();
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(vm.runInContext("jobs.size", context), 0);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(link.controls.size, 0);
});

// Agrupa las operaciones y el estado de Clock.
class Clock {
  // Inicializa los datos que cada instancia necesita conservar entre llamadas.
  constructor() { this.time = 0; this.id = 0; this.jobs = new Map(); }
  set = (fn, ms) => { const id = ++this.id; this.jobs.set(id, { fn, time: this.time + ms }); return id; };
  clear = id => this.jobs.delete(id);
  // Define until, operación utilizada por el flujo de este módulo.
  async until(promise) {
    // Inicializa el valor de «done».
    let done = false, result, error;
    // Ejecuta then con los datos de este paso.
    promise.then(value => { done = true; result = value; }, reason => { done = true; error = reason; });
    // Procesa los elementos mientras se cumpla step < 1000 && !done.
    for (let step = 0; step < 1000 && !done; step++) {
      await new Promise(setImmediate);
      // Evalúa done para decidir si entra en esta rama.
      if (done) break;
      // Define el valor de «next».
      const next = [...this.jobs].sort((a, b) => a[1].time - b[1].time)[0];
      // Comprueba el resultado esperado de este caso de prueba.
      assert.ok(next, "Unresolved promise with no scheduled work");
      // Actualiza el valor de «time» para el siguiente paso.
      this.time = next[1].time; this.jobs.delete(next[0]); next[1].fn();
    }
    // Comprueba el resultado esperado de este caso de prueba.
    assert.ok(done, "Protocol did not settle");
    // Rechaza esta operación cuando la entrada o el estado no cumple la condición.
    if (error) throw error;
    // Devuelve el resultado de la operación a quien llamó esta operación.
    return result;
  }
}

// Define devices, operación utilizada por el flujo de este módulo.
function devices({ count = 2, drop = () => false, channel = () => true, random = n => n * 0.3 } = {}) {
  // Define el valor de «clock».
  const clock = new Clock(), endpoints = [], sent = [];
  // Inicializa el identificador de la operación o del elemento.
  let id = 100;
  // Procesa los elementos mientras se cumpla n < count.
  for (let n = 0; n < count; n++) {
    // Define el valor de «endpoint».
    const endpoint = { index: n, settings: { ...base }, messages: [], probes: [], playing: false };
    // Actualiza el valor de «link» para el siguiente paso.
    endpoint.link = new Link({
      // Incluye el valor de «randomId» en este objeto.
      randomId: () => ++id, random: () => random(n), setTimer: clock.set, clearTimer: clock.clear, now: () => clock.time,
      // Incluye el valor de «onMessage» en este objeto.
      onMessage: text => endpoint.messages.push(text),
      // Incluye el valor de «onConfigure» en este objeto.
      onConfigure: settings => { endpoint.settings = settings; },
      // Incluye el valor de «onProbe» en este objeto.
      onProbe: settings => endpoint.probes.push(settings),
      // Incluye el valor de «play» en este objeto.
      play: async (packet, settings) => {
        // Comprueba el resultado esperado de este caso de prueba.
        assert.equal(endpoint.playing, false, "Overlapping local emissions");
        // Actualiza el valor de «playing» para el siguiente paso.
        endpoint.playing = true;
        // Define las muestras PCM.
        const samples = A.encodePacket(packet, settings);
        // Define el valor de «record».
        const record = { from: n, packet, settings, start: clock.time,
          // Incluye el valor de «end» en este objeto.
          end: clock.time + samples.length / settings.sampleRate * 1000 }; sent.push(record);
        await new Promise(resolve => clock.set(() => {
          // Recorre el valor de «endpoints» y procesa cada valor.
          for (const other of endpoints) {
            // Evalúa other === endpoint || other.playing || drop(record, other.index) || !channel(record, other.inde para decidir si entra en esta rama.
            if (other === endpoint || other.playing || drop(record, other.index) || !channel(record, other.index)) continue;
            // Evalúa sent.some(s => s !== record && s.from !== n && s.from !== other.index && s.start < record.end & para decidir si entra en esta rama.
            if (sent.some(s => s !== record && s.from !== n && s.from !== other.index &&
                s.start < record.end && s.end > record.start)) continue;
            // Define el valor de «modes».
            const modes = other.link.allowProbes || other.link.busy && packet.type === A.REPORT
              ? [settings] : A.receiveModes(other.settings);
            // Recorre el valor de «modes» y procesa cada valor.
            for (const params of modes) {
              // Evalúa params.f0 !== settings.f0 || params.baud !== settings.baud para decidir si entra en esta rama.
              if (params.f0 !== settings.f0 || params.baud !== settings.baud) continue;
              // Define el valor de «receiver».
              const receiver = new A.Receiver(params, (p, stats) => other.link.receive(p, params, stats));
              // This integration passes actual PCM through the modem in both directions.
              const recording = Float32Array.from(samples, (sample, i) => sample * 0.2 + Math.sin(i * 0.194) * 0.0003);
              // Incorpora el dato calculado al conjunto en uso.
              receiver.push(new Float32Array(1337));
              // Procesa los elementos mientras se cumpla k < recording.length.
              for (let k = 0; k < recording.length; k += 2048) receiver.push(recording.subarray(k, k + 2048));
              // Incorpora el dato calculado al conjunto en uso.
              receiver.push(new Float32Array(4800));
            }
          }
          // Actualiza el valor de «playing» para el siguiente paso.
          endpoint.playing = false; resolve();
        }, samples.length / settings.sampleRate * 1000 + 180));
      }
    });
    // Incorpora el dato calculado al conjunto en uso.
    endpoints.push(endpoint);
  }
  // Devuelve el resultado a quien llamó esta operación.
  return { clock, endpoints, sent };
}

// Caso automatizado que verifica el comportamiento descrito en el título.
test("64 UTF-8 bytes cross four PCM frames and are confirmed only after complete reassembly", async () => {
  // Define el valor de «devices» a partir de devices.
  const { clock, endpoints: [sender, receiver], sent } = devices();
  // Define el contenido de texto.
  const text = "a" + "🚀".repeat(15) + "xyz"; // Splits a UTF-8 character across a frame boundary.
  // Define el resultado de la operación.
  const result = await clock.until(sender.link.send(text, base));
  // Comprueba el resultado esperado de este caso de prueba.
  assert.deepEqual(receiver.messages, [text]); assert.equal(result.peer, receiver.link.peer);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(sent.filter(s => s.packet.type === A.DATA).length, 4);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(sent.at(-1).packet.type, A.DELIVERED);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(result.retries, 0);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("a lost middle block repeats only that block", async () => {
  // Inicializa el valor de «lost».
  let lost = false;
  // Define el valor de «devices» a partir de devices.
  const { clock, endpoints: [sender, receiver], sent } = devices({ drop: ({ packet }) => {
    // Evalúa !lost && packet.type === A.DATA && packet.part === 1 para decidir si entra en esta rama.
    if (!lost && packet.type === A.DATA && packet.part === 1) { lost = true; return true; }
    // Devuelve el resultado a quien llamó esta operación.
    return false;
  } });
  // Define el resultado de la operación.
  const result = await clock.until(sender.link.send("123456789012345678901234567890123456789", base));
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(receiver.messages.length, 1); assert.equal(result.retries, 1);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.deepEqual(sent.filter(s => s.packet.type === A.DATA).map(s => s.packet.part), [0, 1, 1, 2]);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("a lost delivery confirmation retries without displaying the message twice", async () => {
  // Inicializa el valor de «lost».
  let lost = false;
  // Define el valor de «devices» a partir de devices.
  const { clock, endpoints: [sender, receiver], sent } = devices({ drop: ({ packet }) => {
    // Evalúa !lost && packet.type === A.DELIVERED para decidir si entra en esta rama.
    if (!lost && packet.type === A.DELIVERED) { lost = true; return true; }
    // Devuelve el resultado a quien llamó esta operación.
    return false;
  } });
  // Define el resultado de la operación.
  const result = await clock.until(sender.link.send("Hola", base));
  // Comprueba el resultado esperado de este caso de prueba.
  assert.deepEqual(receiver.messages, ["Hola"]); assert.equal(result.retries, 1);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(sent.filter(s => s.packet.type === A.DELIVERED).length, 2);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("retries switch speed, then switch ultrasonic band, without resetting message identity", async () => {
  // Define el valor de «devices» a partir de devices.
  const { clock, endpoints: [sender, receiver], sent } = devices({
    // Incluye el valor de «channel» en este objeto.
    channel: ({ settings }) => settings.f0 === A.PROFILES.high.f0 && settings.baud === 120
  });
  // Define el contenido de texto.
  const text = "Un bloque falla y el siguiente usa el ajuste que funcionó.";
  // Ejecuta until con los datos de este paso.
  await clock.until(sender.link.send(text, base));
  // Comprueba el resultado esperado de este caso de prueba.
  assert.deepEqual(receiver.messages, [text]);
  // Define el valor de «data» a partir de filter.
  const data = sent.filter(entry => entry.packet.type === A.DATA);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.deepEqual(data.slice(0, 4).map(entry => [entry.packet.part, entry.settings.baud, entry.settings.f0]),
    [[0, 240, 18500], [0, 120, 18500], [0, 120, 19500], [1, 120, 19500]]);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(new Set(data.map(entry => entry.packet.id)).size, 1);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("calibration rejects a channel that gives only one reply", async () => {
  // Inicializa el valor de «reports».
  let reports = 0;
  // Define el valor de «devices» a partir de devices.
  const { clock, endpoints: [sender, receiver] } = devices({
    // Incluye el valor de «drop» en este objeto.
    drop: ({ packet }) => packet.type === A.REPORT && ++reports > 1
  });
  // Actualiza el valor de «allowProbes» para el siguiente paso.
  receiver.link.allowProbes = true;
  // Verifica que esta entrada termine con un error controlado.
  await assert.rejects(clock.until(sender.link.calibrate([base])), /intermitente/);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("missing acoustic replies never become a successful delivery", async () => {
  // Define el valor de «devices» a partir de devices.
  const { clock, endpoints: [sender, receiver], sent } = devices({ drop: ({ packet }) => packet.type !== A.DATA });
  // Verifica que esta entrada termine con un error controlado.
  await assert.rejects(clock.until(sender.link.send("Hola", base)), /Sin confirmación/);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.deepEqual(receiver.messages, ["Hola"]);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(sent.filter(s => s.packet.type === A.DATA).length, 3);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(sender.link.busy, false);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("broadcast reaches several listeners while one selected peer confirms subsequent blocks", async () => {
  // Define el valor de «devices» a partir de devices.
  const { clock, endpoints: [sender, a, b], sent } = devices({ count: 3 });
  // Define el contenido de texto.
  const text = "Un mensaje para varios dispositivos";
  // Ejecuta until con los datos de este paso.
  await clock.until(sender.link.send(text, base));
  // Comprueba el resultado esperado de este caso de prueba.
  assert.deepEqual(a.messages, [text]); assert.deepEqual(b.messages, [text]);
  // Define el valor de «blocks» a partir de filter.
  const blocks = sent.filter(s => s.packet.type === A.DATA);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(blocks[0].packet.peer, 0);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(blocks[1].packet.peer, a.link.peer);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("stale acknowledgments and another peer cannot confirm the pending block", async () => {
  // Define el valor de «devices» a partir de devices.
  const { clock, endpoints: [sender], sent } = devices({ drop: () => true });
  // Define el valor de «sending» a partir de send.
  const sending = sender.link.send("Hola", base);
  await new Promise(setImmediate);
  // Define la primera observación útil.
  const first = sent[0].packet;
  // Ejecuta receive con los datos de este paso.
  sender.link.receive({ ...first, type: A.DELIVERED, id: first.id + 1, peer: 444, payload: new Uint8Array() }, base);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.ok(sender.link.waiter);
  // Actualiza el valor de «selectedPeer» para el siguiente paso.
  sender.link.waiter.selectedPeer = 555;
  // Ejecuta receive con los datos de este paso.
  sender.link.receive({ ...first, type: A.DELIVERED, peer: 444, payload: new Uint8Array() }, base);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.ok(sender.link.waiter);
  // Verifica que esta entrada termine con un error controlado.
  await assert.rejects(clock.until(sending), /Sin confirmación/);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("simultaneous first replies collide, then retry with different slots without duplicate messages", async () => {
  // Define el valor de «calls».
  const calls = [0, 0, 0];
  // Define el valor de «devices» a partir de devices.
  const { clock, endpoints: [sender, a, b] } = devices({ count: 3,
    // Incluye el valor de «random» en este objeto.
    random: n => { calls[n]++; return calls[n] === 1 ? 0 : n * 0.3; } });
  // Define el resultado de la operación.
  const result = await clock.until(sender.link.send("Hola a todos", base));
  // Comprueba el resultado esperado de este caso de prueba.
  assert.ok(result.retries > 0);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.deepEqual(a.messages, ["Hola a todos"]); assert.deepEqual(b.messages, ["Hola a todos"]);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("cancelling while awaiting a reply stops retries and clears pending confirmations", async () => {
  // Define el valor de «devices» a partir de devices.
  const { clock, endpoints: [sender], sent } = devices({ drop: () => true });
  // Define el valor de «sending» a partir de send.
  const sending = sender.link.send("Hola", base);
  // Incorpora el dato calculado al conjunto en uso.
  clock.set(() => sender.link.cancel(), 2000);
  // Verifica que esta entrada termine con un error controlado.
  await assert.rejects(clock.until(sending), /interrumpido/);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(sent.filter(s => s.packet.type === A.DATA).length, 1);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(sender.link.waiter, null); assert.equal(sender.link.busy, false);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("calibration chooses a measured working channel and configures both directions acoustically", async () => {
  // Define el valor de «devices» a partir de devices.
  const { clock, endpoints: [sender, receiver] } = devices({ channel: ({ settings }) => settings.f0 === 19500 && settings.gain >= 0.22 });
  // Actualiza el valor de «allowProbes» para el siguiente paso.
  receiver.link.allowProbes = true;
  // Define el valor de «candidates».
  const candidates = [
    { ...base }, { ...base, gain: 0.22 },
    { ...base, ...A.PROFILES.high }, { ...base, ...A.PROFILES.high, gain: 0.22 }
  ];
  // Define el valor de «best».
  const best = await clock.until(sender.link.calibrate(candidates));
  await new Promise(setImmediate);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(best.params.f0, 19500); assert.equal(best.params.gain, 0.22);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(receiver.settings.f0, 19500); assert.equal(receiver.settings.gain, 0.22);
  // Actualiza los parámetros de emisión o recepción para el siguiente paso.
  sender.settings = best.params; receiver.link.allowProbes = false;
  // Ejecuta until con los datos de este paso.
  await clock.until(sender.link.send("Ya llegó", sender.settings));
  // Comprueba el resultado esperado de este caso de prueba.
  assert.deepEqual(receiver.messages, ["Ya llegó"]);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("calibration with no response never claims a working channel", async () => {
  // Define el valor de «devices» a partir de devices.
  const { clock, endpoints: [sender] } = devices({ channel: () => false });
  // Verifica que esta entrada termine con un error controlado.
  await assert.rejects(clock.until(sender.link.calibrate([base])), /No hubo respuesta/);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(sender.link.busy, false);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("lost configuration reply is retried without inventing success or changing the chosen level", async () => {
  // Inicializa el valor de «configSeen».
  let configSeen = false, lost = false;
  // Define el valor de «devices» a partir de devices.
  const { clock, endpoints: [sender, receiver], sent } = devices({ drop: ({ packet }) => {
    // Evalúa packet.type === A.CONFIG para decidir si entra en esta rama.
    if (packet.type === A.CONFIG) configSeen = true;
    // Evalúa configSeen && packet.type === A.REPORT && !lost para decidir si entra en esta rama.
    if (configSeen && packet.type === A.REPORT && !lost) { lost = true; return true; }
    // Devuelve el resultado a quien llamó esta operación.
    return false;
  } });
  // Actualiza el valor de «allowProbes» para el siguiente paso.
  receiver.link.allowProbes = true;
  // Define el valor de «best».
  const best = await clock.until(sender.link.calibrate([base]));
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(best.params.gain, base.gain);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(sent.filter(s => s.packet.type === A.CONFIG).length, 2);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("invalid UTF-8 and oversized text cannot be reported as delivered", async () => {
  // Define el valor de «devices» a partir de devices.
  const { clock, endpoints: [sender, receiver], sent } = devices();
  // Ejecuta receive con los datos de este paso.
  receiver.link.receive({ type: A.DATA, id: 999, peer: 0, part: 0, total: 1, payload: new Uint8Array([0xff]) }, base);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(receiver.messages.length, 0); assert.equal(receiver.link.controls.size, 0);
  // Verifica que esta entrada termine con un error controlado.
  await assert.rejects(sender.link.send("🚀".repeat(17), base), /64 bytes/);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(sent.length, 0); assert.equal(clock.jobs.size, 0);
});
