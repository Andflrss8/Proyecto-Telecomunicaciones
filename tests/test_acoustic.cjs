const { test } = require("node:test");
const assert = require("node:assert/strict");
const A = require("../app/static/acoustic.js");

const base = { sampleRate: 48000, ...A.PROFILES.ultra, baud: 240, gain: 0.1 };
const packet = (text = "Hola ñ 🚀", extra = {}) => ({ type: A.DATA, id: 0x12345, peer: 0, part: 0, total: 1,
  payload: new TextEncoder().encode(text), ...extra });
function feed(receiver, samples, chunkSize = 2048) {
  for (let n = 0; n < samples.length; n += chunkSize) receiver.push(samples.subarray(n, n + chunkSize));
}
function receive(wave, params, offset = 3457) {
  const packets = [], errors = [];
  const receiver = new A.Receiver(params, (p, stats) => packets.push({ ...p, stats }), () => errors.push(true));
  feed(receiver, new Float32Array(offset));
  feed(receiver, wave);
  feed(receiver, new Float32Array(Math.ceil(params.sampleRate * 0.2)));
  return { packets, errors, receiver };
}
function noisy(wave, { attenuation = 0.2, noise = 0.003, echo = 0.1, delay = 307 } = {}) {
  const recording = new Float32Array(wave.length + delay);
  let seed = 19;
  for (let n = 0; n < recording.length; n++) {
    seed = (1664525 * seed + 1013904223) >>> 0;
    recording[n] = attenuation * ((wave[n] || 0) + echo * (wave[n - delay] || 0)) + (seed / 2 ** 32 - 0.5) * noise;
  }
  return recording;
}
function resample(wave, from, to, clockError = 0) {
  const ratio = from / to * (1 + clockError);
  return Float32Array.from({ length: Math.ceil(wave.length / ratio) }, (_, n) => {
    const index = n * ratio, lower = Math.floor(index), fraction = index - lower;
    return (wave[lower] || 0) * (1 - fraction) + (wave[lower + 1] || 0) * fraction;
  });
}

test("CRC-16/XMODEM check vector", () => assert.equal(A.crc16(new TextEncoder().encode("123456789")), 0x31c3));

test("weak ultrasonic frames survive dominant out-of-band sound and variable echo", () => {
  const sent = packet("Hola, AstraComms");
  for (const sampleRate of [44100, 48000]) for (const [baud, gain, noise] of [[240, 0.045, 0.007], [120, 0.035, 0.025]]) {
    const params = { ...base, sampleRate, baud };
    const wave = A.encodePacket(sent, params);
    for (const delay of [230, 482, 762]) {
      const background = noisy(wave, { attenuation: gain, noise, echo: 0.29, delay });
      for (let n = 0; n < background.length; n++) {
        const t = n / sampleRate;
        background[n] += (Math.sin(2 * Math.PI * 190 * t) + 0.42 * Math.sin(2 * Math.PI * 830 * t)) *
          (0.08 + 0.06 * Math.sin(2 * Math.PI * 3.3 * t));
      }
      const { packets } = receive(background, params, 1400 + delay);
      assert.equal(packets.length, 1, sampleRate + "/" + baud + "/" + delay);
      assert.deepEqual(packets[0].payload, sent.payload);
    }
  }
});

test("Hamming SECDED corrects every single-bit error and detects every double-bit error", () => {
  for (let nibble = 0; nibble < 16; nibble++) {
    const data = new Uint8Array([nibble << 4]), bits = A.protect(data);
    for (let i = 0; i < 8; i++) {
      const one = bits.slice(); one[i * 8] ^= 1;
      const decoded = A.unprotect(one, 1);
      assert.deepEqual(decoded.bytes, data); assert.equal(decoded.corrected, 1);
      for (let j = i + 1; j < 8; j++) {
        const two = one.slice(); two[j * 8] ^= 1;
        assert.equal(A.unprotect(two, 1), null);
      }
    }
  }
});

test("interleaving repairs an eight-bit burst instead of discarding the frame", () => {
  const data = new Uint8Array([0x12, 0x34, 0x56, 0x78]), bits = A.protect(data);
  for (let n = 16; n < 24; n++) bits[n] ^= 1;
  const decoded = A.unprotect(bits, data.length);
  assert.deepEqual(decoded.bytes, data); assert.equal(decoded.corrected, 8);
});

for (const sampleRate of [44100, 48000]) for (const profile of Object.keys(A.PROFILES)) for (const baud of [120, 240]) {
  test("streaming FEC frame with attenuation, noise and echo: " + sampleRate + "/" + profile + "/" + baud, () => {
    const params = { ...base, ...A.PROFILES[profile], sampleRate, baud };
    const sent = packet();
    const { packets } = receive(noisy(A.encodePacket(sent, params)), params);
    assert.equal(packets.length, 1);
    assert.deepEqual(packets[0].payload, sent.payload);
    assert.equal(packets[0].id, sent.id);
  });
}

test("protected header and payload recover acoustic bit errors; larger damage is rejected", () => {
  const sent = packet(), bits = A.packetBits(sent);
  for (let n = 32 + 16; n < 32 + 24; n++) bits[n] ^= 1;
  for (let n = 32 + 192 + 16; n < 32 + 192 + 24; n++) bits[n] ^= 1;
  const repaired = receive(A.modulate(bits, base), base);
  assert.equal(repaired.packets.length, 1);
  assert.deepEqual(repaired.packets[0].payload, sent.payload);
  assert.ok(repaired.packets[0].stats.corrected >= 16);
  const damaged = A.packetBits(sent);
  damaged[32 + 192] ^= 1; damaged[32 + 192 + 8] ^= 1;
  const rejected = receive(A.modulate(damaged, base), base);
  assert.equal(rejected.packets.length, 0); assert.ok(rejected.errors.length >= 1);
});

test("different device sample rates and 500 ppm clock mismatch", () => {
  for (const [from, to] of [[44100, 48000], [48000, 44100]]) for (const clock of [-0.0005, 0.0005]) {
    const params = { ...base, sampleRate: from };
    const sent = packet("1234567890123456");
    const wave = resample(A.encodePacket(sent, params), from, to, clock);
    const { packets } = receive(wave, { ...params, sampleRate: to });
    assert.equal(packets.length, 1, from + "/" + to + "/" + clock);
    assert.deepEqual(packets[0].payload, sent.payload);
  }
});

test("all control packets use the same protected acoustic framing", () => {
  for (const type of [A.ACK, A.DELIVERED, A.PROBE, A.REPORT, A.CONFIG]) {
    const payload = type >= A.PROBE ? new Uint8Array(type === A.REPORT ? [90, 2] : [10]) : new Uint8Array(0);
    const sent = packet("", { type, payload, peer: 123 });
    const { packets } = receive(A.encodePacket(sent, base), base);
    assert.equal(packets.length, 1, type); assert.equal(packets[0].type, type);
  }
});

test("silence, speech-band tone and broadband noise never become messages; idle buffering stays bounded", () => {
  const receiver = new A.Receiver(base, () => assert.fail("No acoustic frame sent"));
  feed(receiver, new Float32Array(96000));
  feed(receiver, Float32Array.from({ length: 96000 }, (_, n) => Math.sin(n * 2 * Math.PI * 440 / 48000) * 0.3));
  feed(receiver, noisy(new Float32Array(96000), { noise: 0.1 }));
  assert.ok(receiver.buffer.length < 227 * receiver.sps + 2048);
});

test("truncated frame cannot swallow a later valid message", () => {
  const sent = packet(), wave = A.encodePacket(sent, base), packets = [];
  const receiver = new A.Receiver(base, p => packets.push(p));
  feed(receiver, wave.subarray(0, Math.floor(wave.length * 0.7)));
  feed(receiver, new Float32Array(48000));
  feed(receiver, wave); feed(receiver, new Float32Array(4800));
  assert.equal(packets.length, 1); assert.deepEqual(packets[0].payload, sent.payload);
});

test("invalid frames and unsupported hardware frequencies fail explicitly", () => {
  assert.throws(() => A.encodePacket(packet("x".repeat(17)), base), /inválida/);
  assert.throws(() => A.encodePacket(packet(), { ...base, sampleRate: 32000 }), /banda/);
  assert.throws(() => A.encodePacket(packet(), { ...base, gain: 0.7 }), /Nivel/);
});
