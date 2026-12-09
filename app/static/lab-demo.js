/* Local teaching examples use the chat's real codec and delivery protocol. */
(function (root) {
  "use strict";
  const A = typeof module !== "undefined" && module.exports ? require("./acoustic.js") : root.Acoustic;
  const { Link } = typeof module !== "undefined" && module.exports ? require("./acoustic-link.js") : root.AcousticLink;
  const params = { ...A.PROFILES.ultra, sampleRate: 48000, baud: 240, gain: 0.1 };

  function message(text) {
    text = String(text).trim();
    const bytes = new TextEncoder().encode(text);
    if (!bytes.length || bytes.length > A.MAX_BYTES) throw new Error("Escribe entre 1 y 64 bytes de texto.");
    return { text, bytes, total: Math.ceil(bytes.length / A.BLOCK_BYTES) };
  }
  function wire(packet, damage) {
    const bits = A.packetBits(packet);
    const bodySize = A.protect(new Uint8Array(packet.payload.length + 2)).length;
    const bodyStart = bits.length - bodySize;
    if (damage === "light") bits[bodyStart] ^= 1;
    if (damage === "heavy") for (const bit of [0, 8, 16]) bits[bodyStart + bit] ^= 1;
    return { bits, bodyStart };
  }
  function feed(receiver, samples) {
    receiver.push(new Float32Array(1337));
    for (let n = 0; n < samples.length; n += 2048) receiver.push(samples.subarray(n, n + 2048));
    receiver.push(new Float32Array(4800));
  }
  function inspect(text, damage = "clean") {
    const info = message(text);
    const packet = { type: A.DATA, id: 1, peer: 0, part: 0, total: info.total,
      payload: info.bytes.slice(0, A.BLOCK_BYTES) };
    let received = null, stats = null, rejected = false;
    const receiver = new A.Receiver(params, (value, quality) => { received = value; stats = quality; }, () => { rejected = true; });
    const original = wire(packet, "clean");
    const body = A.unprotect(original.bits.slice(original.bodyStart), packet.payload.length + 2).bytes;
    const crc = (body[body.length - 2] * 256 + body[body.length - 1]).toString(16).toUpperCase().padStart(4, "0");
    feed(receiver, A.modulate(wire(packet, damage).bits, params));
    const first = Array.from(info.text)[0];
    return { ...info, first, crc, received, rejected, corrected: stats?.corrected || 0,
      firstBits: new TextEncoder().encode(first).reduce((all, byte) => [...all, byte.toString(2).padStart(8, "0")], []),
      toneBits: info.bytes[0].toString(2).padStart(8, "0").split("").map(Number) };
  }

  async function run(text, scenario = "clean") {
    const info = message(text), events = [];
    let identity = 100, injected = false, received = "";
    const endpoints = [];
    for (let side = 0; side < 2; side++) {
      const endpoint = { link: null, receiver: null };
      endpoint.link = new Link({
        randomId: () => ++identity, random: () => 0,
        // Accelerated timers only for the labelled local simulation; no audio is played.
        setTimer: (fn, ms) => root.setTimeout(fn, Math.max(15, ms / 100)),
        clearTimer: id => root.clearTimeout(id),
        onMessage: value => { received = value; },
        play: async packet => {
          const part = packet.part + 1;
          events.push({ type: packet.type === A.DATA ? "data" : "ack", part,
            text: packet.type === A.DATA ? "Emisor → receptor: bloque " + part
              : packet.type === A.DELIVERED ? "Receptor → emisor: mensaje completo" : "Receptor → emisor: bloque confirmado" });
          const affected = !injected && packet.type === A.DATA && packet.part === Math.min(1, info.total - 1);
          if (affected && scenario === "lost") {
            injected = true; events.push({ type: "loss", part, text: "Este bloque no llega. El emisor espera una respuesta." }); return;
          }
          let damage = "clean";
          if (affected && scenario === "damaged") { injected = true; damage = "heavy"; }
          const other = endpoints[1 - side];
          feed(other.receiver, A.modulate(wire(packet, damage).bits, params));
        }
      });
      endpoint.receiver = new A.Receiver(params, packet => endpoint.link.receive(packet, params), () => {
        events.push({ type: "loss", text: "El bloque llega alterado y se descarta." });
      });
      endpoints.push(endpoint);
    }
    try {
      const result = await endpoints[0].link.send(info.text, params, progress => {
        if (progress.attempt > 1) events.push({ type: "retry", part: progress.part,
          text: "Sin confirmación: se repite el bloque " + progress.part });
      });
      return { ...info, received, retries: result.retries, events };
    } finally { endpoints.forEach(endpoint => endpoint.link.cancel()); }
  }
  const api = { inspect, run };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.LabDemo = api;
})(typeof globalThis === "undefined" ? this : globalThis);
