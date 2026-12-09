// Carga "node:test" para usar su API en Node.js.
const { test } = require("node:test");
// Carga "node:assert/strict" para usar su API en Node.js.
const assert = require("node:assert/strict");
// Carga "../app/static/acoustic.js" para usar su API en Node.js.
const A = require("../app/static/acoustic.js");

// Define el valor de «base».
const base = { sampleRate: 48000, ...A.PROFILES.ultra, baud: 240, gain: 0.1 };
// Define la trama con sus campos de control.
const packet = (text = "Hola ñ 🚀", extra = {}) => ({ type: A.DATA, id: 0x12345, peer: 0, part: 0, total: 1,
  // Incluye los bytes del contenido en este objeto.
  payload: new TextEncoder().encode(text), ...extra });
// Entrega muestras en bloques para reproducir el patrón de captura del micrófono.
function feed(receiver, samples, chunkSize = 2048) {
  // Procesa los elementos mientras se cumpla n < samples.length.
  for (let n = 0; n < samples.length; n += chunkSize) receiver.push(samples.subarray(n, n + chunkSize));
}
// Resuelve confirmaciones pendientes, atiende la calibración o arma el mensaje recibido.
function receive(wave, params, offset = 3457) {
  // Define el valor de «packets».
  const packets = [], errors = [];
  // Define el valor de «receiver».
  const receiver = new A.Receiver(params, (p, stats) => packets.push({ ...p, stats }), () => errors.push(true));
  // Ejecuta feed con los datos de este paso.
  feed(receiver, new Float32Array(offset));
  // Ejecuta feed con los datos de este paso.
  feed(receiver, wave);
  // Ejecuta feed con los datos de este paso.
  feed(receiver, new Float32Array(Math.ceil(params.sampleRate * 0.2)));
  // Devuelve el resultado a quien llamó esta operación.
  return { packets, errors, receiver };
}
// Define noisy, operación utilizada por el flujo de este módulo.
function noisy(wave, { attenuation = 0.2, noise = 0.003, echo = 0.1, delay = 307 } = {}) {
  // Define el valor de «recording».
  const recording = new Float32Array(wave.length + delay);
  // Inicializa el valor de «seed».
  let seed = 19;
  // Procesa los elementos mientras se cumpla n < recording.length.
  for (let n = 0; n < recording.length; n++) {
    // Actualiza el valor de «seed» para el siguiente paso.
    seed = (1664525 * seed + 1013904223) >>> 0;
    // Actualiza el valor de «n» para el siguiente paso.
    recording[n] = attenuation * ((wave[n] || 0) + echo * (wave[n - delay] || 0)) + (seed / 2 ** 32 - 0.5) * noise;
  }
  // Devuelve el valor de «recording» a quien llamó esta operación.
  return recording;
}
// Define resample, operación utilizada por el flujo de este módulo.
function resample(wave, from, to, clockError = 0) {
  // Define el valor de «ratio».
  const ratio = from / to * (1 + clockError);
  // Devuelve el valor de «from» a quien llamó esta operación.
  return Float32Array.from({ length: Math.ceil(wave.length / ratio) }, (_, n) => {
    // Define el valor de «index».
    const index = n * ratio, lower = Math.floor(index), fraction = index - lower;
    // Devuelve el resultado a quien llamó esta operación.
    return (wave[lower] || 0) * (1 - fraction) + (wave[lower + 1] || 0) * fraction;
  });
}

// Caso automatizado que verifica el comportamiento descrito en el título.
test("CRC-16/XMODEM check vector", () => assert.equal(A.crc16(new TextEncoder().encode("123456789")), 0x31c3));

// Caso automatizado que verifica el comportamiento descrito en el título.
test("weak ultrasonic frames survive dominant out-of-band sound and variable echo", () => {
  // Define el valor de «sent» a partir de packet.
  const sent = packet("Hola, AstraComms");
  // Recorre el resultado y procesa cada valor.
  for (const sampleRate of [44100, 48000]) for (const [baud, gain, noise] of [[240, 0.045, 0.007], [120, 0.035, 0.025]]) {
    // Define los parámetros del canal.
    const params = { ...base, sampleRate, baud };
    // Define el valor de «wave» a partir de encodePacket.
    const wave = A.encodePacket(sent, params);
    // Recorre el resultado y procesa cada valor.
    for (const delay of [230, 482, 762]) {
      // Define el valor de «background» a partir de noisy.
      const background = noisy(wave, { attenuation: gain, noise, echo: 0.29, delay });
      // Procesa los elementos mientras se cumpla n < background.length.
      for (let n = 0; n < background.length; n++) {
        // Define el valor de «t».
        const t = n / sampleRate;
        // Actualiza el valor de «n» para el siguiente paso.
        background[n] += (Math.sin(2 * Math.PI * 190 * t) + 0.42 * Math.sin(2 * Math.PI * 830 * t)) *
          (0.08 + 0.06 * Math.sin(2 * Math.PI * 3.3 * t));
      }
      // Define el valor de «receive» a partir de receive.
      const { packets } = receive(background, params, 1400 + delay);
      // Comprueba el resultado esperado de este caso de prueba.
      assert.equal(packets.length, 1, sampleRate + "/" + baud + "/" + delay);
      // Comprueba el resultado esperado de este caso de prueba.
      assert.deepEqual(packets[0].payload, sent.payload);
    }
  }
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("Hamming SECDED corrects every single-bit error and detects every double-bit error", () => {
  // Procesa los elementos mientras se cumpla nibble < 16.
  for (let nibble = 0; nibble < 16; nibble++) {
    // Define el valor de «data».
    const data = new Uint8Array([nibble << 4]), bits = A.protect(data);
    // Procesa los elementos mientras se cumpla i < 8.
    for (let i = 0; i < 8; i++) {
      // Define el valor de «one» a partir de slice.
      const one = bits.slice(); one[i * 8] ^= 1;
      // Define el valor de «decoded» a partir de unprotect.
      const decoded = A.unprotect(one, 1);
      // Comprueba el resultado esperado de este caso de prueba.
      assert.deepEqual(decoded.bytes, data); assert.equal(decoded.corrected, 1);
      // Procesa los elementos mientras se cumpla j < 8.
      for (let j = i + 1; j < 8; j++) {
        // Define el valor de «two» a partir de slice.
        const two = one.slice(); two[j * 8] ^= 1;
        // Comprueba el resultado esperado de este caso de prueba.
        assert.equal(A.unprotect(two, 1), null);
      }
    }
  }
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("interleaving repairs an eight-bit burst instead of discarding the frame", () => {
  // Define el valor de «data».
  const data = new Uint8Array([0x12, 0x34, 0x56, 0x78]), bits = A.protect(data);
  // Procesa los elementos mientras se cumpla n < 24.
  for (let n = 16; n < 24; n++) bits[n] ^= 1;
  // Define el valor de «decoded» a partir de unprotect.
  const decoded = A.unprotect(bits, data.length);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.deepEqual(decoded.bytes, data); assert.equal(decoded.corrected, 8);
});

// Recorre el resultado y procesa cada valor.
for (const sampleRate of [44100, 48000]) for (const profile of Object.keys(A.PROFILES)) for (const baud of [120, 240]) {
  // Ejecuta test con los datos de este paso.
  test("streaming FEC frame with attenuation, noise and echo: " + sampleRate + "/" + profile + "/" + baud, () => {
    // Define los parámetros del canal.
    const params = { ...base, ...A.PROFILES[profile], sampleRate, baud };
    // Define el valor de «sent» a partir de packet.
    const sent = packet();
    // Define el valor de «receive» a partir de receive.
    const { packets } = receive(noisy(A.encodePacket(sent, params)), params);
    // Comprueba el resultado esperado de este caso de prueba.
    assert.equal(packets.length, 1);
    // Comprueba el resultado esperado de este caso de prueba.
    assert.deepEqual(packets[0].payload, sent.payload);
    // Comprueba el resultado esperado de este caso de prueba.
    assert.equal(packets[0].id, sent.id);
  });
}

// Caso automatizado que verifica el comportamiento descrito en el título.
test("protected header and payload recover acoustic bit errors; larger damage is rejected", () => {
  // Define el valor de «sent» a partir de packet.
  const sent = packet(), bits = A.packetBits(sent);
  // Procesa los elementos mientras se cumpla n < 32 + 24.
  for (let n = 32 + 16; n < 32 + 24; n++) bits[n] ^= 1;
  // Procesa los elementos mientras se cumpla n < 32 + 192 + 24.
  for (let n = 32 + 192 + 16; n < 32 + 192 + 24; n++) bits[n] ^= 1;
  // Define el valor de «repaired» a partir de receive.
  const repaired = receive(A.modulate(bits, base), base);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(repaired.packets.length, 1);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.deepEqual(repaired.packets[0].payload, sent.payload);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.ok(repaired.packets[0].stats.corrected >= 16);
  // Define el valor de «damaged» a partir de packetBits.
  const damaged = A.packetBits(sent);
  // Actualiza el resultado para el siguiente paso.
  damaged[32 + 192] ^= 1; damaged[32 + 192 + 8] ^= 1;
  // Define el valor de «rejected» a partir de receive.
  const rejected = receive(A.modulate(damaged, base), base);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(rejected.packets.length, 0); assert.ok(rejected.errors.length >= 1);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("different device sample rates and 500 ppm clock mismatch", () => {
  // Recorre el resultado y procesa cada valor.
  for (const [from, to] of [[44100, 48000], [48000, 44100]]) for (const clock of [-0.0005, 0.0005]) {
    // Define los parámetros del canal.
    const params = { ...base, sampleRate: from };
    // Define el valor de «sent» a partir de packet.
    const sent = packet("1234567890123456");
    // Define el valor de «wave» a partir de resample.
    const wave = resample(A.encodePacket(sent, params), from, to, clock);
    // Define el valor de «receive» a partir de receive.
    const { packets } = receive(wave, { ...params, sampleRate: to });
    // Comprueba el resultado esperado de este caso de prueba.
    assert.equal(packets.length, 1, from + "/" + to + "/" + clock);
    // Comprueba el resultado esperado de este caso de prueba.
    assert.deepEqual(packets[0].payload, sent.payload);
  }
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("all control packets use the same protected acoustic framing", () => {
  // Recorre el resultado y procesa cada valor.
  for (const type of [A.ACK, A.DELIVERED, A.PROBE, A.REPORT, A.CONFIG]) {
    // Define los bytes del contenido.
    const payload = type >= A.PROBE ? new Uint8Array(type === A.REPORT ? [90, 2] : [10]) : new Uint8Array(0);
    // Define el valor de «sent» a partir de packet.
    const sent = packet("", { type, payload, peer: 123 });
    // Define el valor de «receive» a partir de receive.
    const { packets } = receive(A.encodePacket(sent, base), base);
    // Comprueba el resultado esperado de este caso de prueba.
    assert.equal(packets.length, 1, type); assert.equal(packets[0].type, type);
  }
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("silence, speech-band tone and broadband noise never become messages; idle buffering stays bounded", () => {
  // Define el valor de «receiver».
  const receiver = new A.Receiver(base, () => assert.fail("No acoustic frame sent"));
  // Ejecuta feed con los datos de este paso.
  feed(receiver, new Float32Array(96000));
  // Ejecuta feed con los datos de este paso.
  feed(receiver, Float32Array.from({ length: 96000 }, (_, n) => Math.sin(n * 2 * Math.PI * 440 / 48000) * 0.3));
  // Ejecuta feed con los datos de este paso.
  feed(receiver, noisy(new Float32Array(96000), { noise: 0.1 }));
  // Comprueba el resultado esperado de este caso de prueba.
  assert.ok(receiver.buffer.length < 227 * receiver.sps + 2048);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("truncated frame cannot swallow a later valid message", () => {
  // Define el valor de «sent» a partir de packet.
  const sent = packet(), wave = A.encodePacket(sent, base), packets = [];
  // Define el valor de «receiver».
  const receiver = new A.Receiver(base, p => packets.push(p));
  // Ejecuta feed con los datos de este paso.
  feed(receiver, wave.subarray(0, Math.floor(wave.length * 0.7)));
  // Ejecuta feed con los datos de este paso.
  feed(receiver, new Float32Array(48000));
  // Ejecuta feed con los datos de este paso.
  feed(receiver, wave); feed(receiver, new Float32Array(4800));
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(packets.length, 1); assert.deepEqual(packets[0].payload, sent.payload);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("invalid frames and unsupported hardware frequencies fail explicitly", () => {
  // Verifica que esta entrada termine con un error controlado.
  assert.throws(() => A.encodePacket(packet("x".repeat(17)), base), /inválida/);
  // Verifica que esta entrada termine con un error controlado.
  assert.throws(() => A.encodePacket(packet(), { ...base, sampleRate: 32000 }), /banda/);
  // Verifica que esta entrada termine con un error controlado.
  assert.throws(() => A.encodePacket(packet(), { ...base, gain: 0.7 }), /Nivel/);
});
