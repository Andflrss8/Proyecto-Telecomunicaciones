const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const A = require("../app/static/acoustic.js");
const { Link } = require("../app/static/acoustic-link.js");
const base = { sampleRate: 48000, ...A.PROFILES.ultra, baud: 240, gain: 0.1 };

function browserTimers() {
  const context = vm.createContext({ Acoustic: A, Uint8Array, TextEncoder, TextDecoder });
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
  vm.runInContext(fs.readFileSync(require.resolve("../app/static/acoustic-link.js"), "utf8"), context);
  return { context, BrowserLink: vm.runInContext("AcousticLink.Link", context) };
}

test("default browser setTimeout retains its Window receiver when the link waits", async () => {
  const { context, BrowserLink } = browserTimers();
  const link = new BrowserLink({ play: async () => {}, onMessage() {}, randomId: () => 123 });
  const waiting = link.delay(10);
  vm.runInContext("for (const callback of jobs.values()) callback(); jobs.clear();", context);
  await waiting;
});

test("default browser clearTimeout retains its Window receiver when cancelling replies", () => {
  const { context, BrowserLink } = browserTimers();
  const link = new BrowserLink({ play: async () => {}, onMessage() {}, randomId: () => 123,
    setTimer: vm.runInContext("setTimeout.bind(globalThis)", context) });
  link.schedule({ type: A.ACK, id: 456, peer: 123, part: 0, total: 1, payload: new Uint8Array() }, base, true);
  assert.equal(vm.runInContext("jobs.size", context), 1);
  link.cancel();
  assert.equal(vm.runInContext("jobs.size", context), 0);
  assert.equal(link.controls.size, 0);
});

class Clock {
  constructor() { this.time = 0; this.id = 0; this.jobs = new Map(); }
  set = (fn, ms) => { const id = ++this.id; this.jobs.set(id, { fn, time: this.time + ms }); return id; };
  clear = id => this.jobs.delete(id);
  async until(promise) {
    let done = false, result, error;
    promise.then(value => { done = true; result = value; }, reason => { done = true; error = reason; });
    for (let step = 0; step < 1000 && !done; step++) {
      await new Promise(setImmediate);
      if (done) break;
      const next = [...this.jobs].sort((a, b) => a[1].time - b[1].time)[0];
      assert.ok(next, "Unresolved promise with no scheduled work");
      this.time = next[1].time; this.jobs.delete(next[0]); next[1].fn();
    }
    assert.ok(done, "Protocol did not settle");
    if (error) throw error;
    return result;
  }
}

function devices({ count = 2, drop = () => false, channel = () => true, random = n => n * 0.3 } = {}) {
  const clock = new Clock(), endpoints = [], sent = [];
  let id = 100;
  for (let n = 0; n < count; n++) {
    const endpoint = { index: n, settings: { ...base }, messages: [], probes: [], playing: false };
    endpoint.link = new Link({
      randomId: () => ++id, random: () => random(n), setTimer: clock.set, clearTimer: clock.clear, now: () => clock.time,
      onMessage: text => endpoint.messages.push(text),
      onConfigure: settings => { endpoint.settings = settings; },
      onProbe: settings => endpoint.probes.push(settings),
      play: async (packet, settings) => {
        assert.equal(endpoint.playing, false, "Overlapping local emissions");
        endpoint.playing = true;
        const samples = A.encodePacket(packet, settings);
        const record = { from: n, packet, settings, start: clock.time,
          end: clock.time + samples.length / settings.sampleRate * 1000 }; sent.push(record);
        await new Promise(resolve => clock.set(() => {
          for (const other of endpoints) {
            if (other === endpoint || other.playing || drop(record, other.index) || !channel(record, other.index)) continue;
            if (sent.some(s => s !== record && s.from !== n && s.from !== other.index &&
                s.start < record.end && s.end > record.start)) continue;
            const modes = other.link.allowProbes || other.link.busy && packet.type === A.REPORT
              ? [settings] : A.receiveModes(other.settings);
            for (const params of modes) {
              if (params.f0 !== settings.f0 || params.baud !== settings.baud) continue;
              const receiver = new A.Receiver(params, (p, stats) => other.link.receive(p, params, stats));
              // This integration passes actual PCM through the modem in both directions.
              const recording = Float32Array.from(samples, (sample, i) => sample * 0.2 + Math.sin(i * 0.194) * 0.0003);
              receiver.push(new Float32Array(1337));
              for (let k = 0; k < recording.length; k += 2048) receiver.push(recording.subarray(k, k + 2048));
              receiver.push(new Float32Array(4800));
            }
          }
          endpoint.playing = false; resolve();
        }, samples.length / settings.sampleRate * 1000 + 180));
      }
    });
    endpoints.push(endpoint);
  }
  return { clock, endpoints, sent };
}

test("64 UTF-8 bytes cross four PCM frames and are confirmed only after complete reassembly", async () => {
  const { clock, endpoints: [sender, receiver], sent } = devices();
  const text = "a" + "🚀".repeat(15) + "xyz"; // Splits a UTF-8 character across a frame boundary.
  const result = await clock.until(sender.link.send(text, base));
  assert.deepEqual(receiver.messages, [text]); assert.equal(result.peer, receiver.link.peer);
  assert.equal(sent.filter(s => s.packet.type === A.DATA).length, 4);
  assert.equal(sent.at(-1).packet.type, A.DELIVERED);
  assert.equal(result.retries, 0);
});

test("a lost middle block repeats only that block", async () => {
  let lost = false;
  const { clock, endpoints: [sender, receiver], sent } = devices({ drop: ({ packet }) => {
    if (!lost && packet.type === A.DATA && packet.part === 1) { lost = true; return true; }
    return false;
  } });
  const result = await clock.until(sender.link.send("123456789012345678901234567890123456789", base));
  assert.equal(receiver.messages.length, 1); assert.equal(result.retries, 1);
  assert.deepEqual(sent.filter(s => s.packet.type === A.DATA).map(s => s.packet.part), [0, 1, 1, 2]);
});

test("a lost delivery confirmation retries without displaying the message twice", async () => {
  let lost = false;
  const { clock, endpoints: [sender, receiver], sent } = devices({ drop: ({ packet }) => {
    if (!lost && packet.type === A.DELIVERED) { lost = true; return true; }
    return false;
  } });
  const result = await clock.until(sender.link.send("Hola", base));
  assert.deepEqual(receiver.messages, ["Hola"]); assert.equal(result.retries, 1);
  assert.equal(sent.filter(s => s.packet.type === A.DELIVERED).length, 2);
});

test("retries switch speed, then switch ultrasonic band, without resetting message identity", async () => {
  const { clock, endpoints: [sender, receiver], sent } = devices({
    channel: ({ settings }) => settings.f0 === A.PROFILES.high.f0 && settings.baud === 120
  });
  const text = "Un bloque falla y el siguiente usa el ajuste que funcionó.";
  await clock.until(sender.link.send(text, base));
  assert.deepEqual(receiver.messages, [text]);
  const data = sent.filter(entry => entry.packet.type === A.DATA);
  assert.deepEqual(data.slice(0, 4).map(entry => [entry.packet.part, entry.settings.baud, entry.settings.f0]),
    [[0, 240, 18500], [0, 120, 18500], [0, 120, 19500], [1, 120, 19500]]);
  assert.equal(new Set(data.map(entry => entry.packet.id)).size, 1);
});

test("calibration rejects a channel that gives only one reply", async () => {
  let reports = 0;
  const { clock, endpoints: [sender, receiver] } = devices({
    drop: ({ packet }) => packet.type === A.REPORT && ++reports > 1
  });
  receiver.link.allowProbes = true;
  await assert.rejects(clock.until(sender.link.calibrate([base])), /intermitente/);
});

test("missing acoustic replies never become a successful delivery", async () => {
  const { clock, endpoints: [sender, receiver], sent } = devices({ drop: ({ packet }) => packet.type !== A.DATA });
  await assert.rejects(clock.until(sender.link.send("Hola", base)), /Sin confirmación/);
  assert.deepEqual(receiver.messages, ["Hola"]);
  assert.equal(sent.filter(s => s.packet.type === A.DATA).length, 3);
  assert.equal(sender.link.busy, false);
});

test("broadcast reaches several listeners while one selected peer confirms subsequent blocks", async () => {
  const { clock, endpoints: [sender, a, b], sent } = devices({ count: 3 });
  const text = "Un mensaje para varios dispositivos";
  await clock.until(sender.link.send(text, base));
  assert.deepEqual(a.messages, [text]); assert.deepEqual(b.messages, [text]);
  const blocks = sent.filter(s => s.packet.type === A.DATA);
  assert.equal(blocks[0].packet.peer, 0);
  assert.equal(blocks[1].packet.peer, a.link.peer);
});

test("stale acknowledgments and another peer cannot confirm the pending block", async () => {
  const { clock, endpoints: [sender], sent } = devices({ drop: () => true });
  const sending = sender.link.send("Hola", base);
  await new Promise(setImmediate);
  const first = sent[0].packet;
  sender.link.receive({ ...first, type: A.DELIVERED, id: first.id + 1, peer: 444, payload: new Uint8Array() }, base);
  assert.ok(sender.link.waiter);
  sender.link.waiter.selectedPeer = 555;
  sender.link.receive({ ...first, type: A.DELIVERED, peer: 444, payload: new Uint8Array() }, base);
  assert.ok(sender.link.waiter);
  await assert.rejects(clock.until(sending), /Sin confirmación/);
});

test("simultaneous first replies collide, then retry with different slots without duplicate messages", async () => {
  const calls = [0, 0, 0];
  const { clock, endpoints: [sender, a, b] } = devices({ count: 3,
    random: n => { calls[n]++; return calls[n] === 1 ? 0 : n * 0.3; } });
  const result = await clock.until(sender.link.send("Hola a todos", base));
  assert.ok(result.retries > 0);
  assert.deepEqual(a.messages, ["Hola a todos"]); assert.deepEqual(b.messages, ["Hola a todos"]);
});

test("cancelling while awaiting a reply stops retries and clears pending confirmations", async () => {
  const { clock, endpoints: [sender], sent } = devices({ drop: () => true });
  const sending = sender.link.send("Hola", base);
  clock.set(() => sender.link.cancel(), 2000);
  await assert.rejects(clock.until(sending), /interrumpido/);
  assert.equal(sent.filter(s => s.packet.type === A.DATA).length, 1);
  assert.equal(sender.link.waiter, null); assert.equal(sender.link.busy, false);
});

test("calibration chooses a measured working channel and configures both directions acoustically", async () => {
  const { clock, endpoints: [sender, receiver] } = devices({ channel: ({ settings }) => settings.f0 === 19500 && settings.gain >= 0.22 });
  receiver.link.allowProbes = true;
  const candidates = [
    { ...base }, { ...base, gain: 0.22 },
    { ...base, ...A.PROFILES.high }, { ...base, ...A.PROFILES.high, gain: 0.22 }
  ];
  const best = await clock.until(sender.link.calibrate(candidates));
  await new Promise(setImmediate);
  assert.equal(best.params.f0, 19500); assert.equal(best.params.gain, 0.22);
  assert.equal(receiver.settings.f0, 19500); assert.equal(receiver.settings.gain, 0.22);
  sender.settings = best.params; receiver.link.allowProbes = false;
  await clock.until(sender.link.send("Ya llegó", sender.settings));
  assert.deepEqual(receiver.messages, ["Ya llegó"]);
});

test("calibration with no response never claims a working channel", async () => {
  const { clock, endpoints: [sender] } = devices({ channel: () => false });
  await assert.rejects(clock.until(sender.link.calibrate([base])), /No hubo respuesta/);
  assert.equal(sender.link.busy, false);
});

test("lost configuration reply is retried without inventing success or changing the chosen level", async () => {
  let configSeen = false, lost = false;
  const { clock, endpoints: [sender, receiver], sent } = devices({ drop: ({ packet }) => {
    if (packet.type === A.CONFIG) configSeen = true;
    if (configSeen && packet.type === A.REPORT && !lost) { lost = true; return true; }
    return false;
  } });
  receiver.link.allowProbes = true;
  const best = await clock.until(sender.link.calibrate([base]));
  assert.equal(best.params.gain, base.gain);
  assert.equal(sent.filter(s => s.packet.type === A.CONFIG).length, 2);
});

test("invalid UTF-8 and oversized text cannot be reported as delivered", async () => {
  const { clock, endpoints: [sender, receiver], sent } = devices();
  receiver.link.receive({ type: A.DATA, id: 999, peer: 0, part: 0, total: 1, payload: new Uint8Array([0xff]) }, base);
  assert.equal(receiver.messages.length, 0); assert.equal(receiver.link.controls.size, 0);
  await assert.rejects(sender.link.send("🚀".repeat(17), base), /64 bytes/);
  assert.equal(sent.length, 0); assert.equal(clock.jobs.size, 0);
});
