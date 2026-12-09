/* Local teaching examples use the chat's real codec and delivery protocol. */
(function (root) {
  "use strict";
  // Define el módulo del módem.
  const A = typeof module !== "undefined" && module.exports ? require("./acoustic.js") : root.Acoustic;
  // Define el resultado.
  const { Link } = typeof module !== "undefined" && module.exports ? require("./acoustic-link.js") : root.AcousticLink;
  // Define los parámetros del canal.
  const params = { ...A.PROFILES.ultra, sampleRate: 48000, baud: 240, gain: 0.1 };

  // Define message, operación utilizada por el flujo de este módulo.
  function message(text) {
    // Actualiza el contenido de texto para el siguiente paso.
    text = String(text).trim();
    // Define los bytes del texto o la trama.
    const bytes = new TextEncoder().encode(text);
    // Rechaza esta operación cuando la entrada o el estado no cumple la condición.
    if (!bytes.length || bytes.length > A.MAX_BYTES) throw new Error("Escribe entre 1 y 64 bytes de texto.");
    // Devuelve el resultado a quien llamó esta operación.
    return { text, bytes, total: Math.ceil(bytes.length / A.BLOCK_BYTES) };
  }
  // Convierte una trama a bits e inyecta el daño determinista solicitado por la demostración.
  function wire(packet, damage) {
    // Define el valor de «bits» a partir de packetBits.
    const bits = A.packetBits(packet);
    // Define el valor de «bodySize» a partir de length.
    const bodySize = A.protect(new Uint8Array(packet.payload.length + 2)).length;
    // Define la posición donde comienzan los bits de contenido.
    const bodyStart = bits.length - bodySize;
    // Altera una sola decisión dentro del contenido para mostrar una corrección recuperable.
    if (damage === "light") bits[bodyStart] ^= 1;
    // Altera tres bits de una misma palabra protegida para que el ejemplo sea rechazado.
    if (damage === "heavy") for (const bit of [0, 8, 16]) bits[bodyStart + bit] ^= 1;
    // Devuelve el resultado a quien llamó esta operación.
    return { bits, bodyStart };
  }
  // Entrega muestras en bloques para reproducir el patrón de captura del micrófono.
  function feed(receiver, samples) {
    // Incorpora el dato calculado al conjunto en uso.
    receiver.push(new Float32Array(1337));
    // Procesa los elementos mientras se cumpla n < samples.length.
    for (let n = 0; n < samples.length; n += 2048) receiver.push(samples.subarray(n, n + 2048));
    // Incorpora el dato calculado al conjunto en uso.
    receiver.push(new Float32Array(4800));
  }
  // Genera y decodifica un bloque real para mostrar frecuencias, corrección de errores y CRC en el laboratorio.
  function inspect(text, damage = "clean") {
    // Define el valor de «info» a partir de message.
    const info = message(text);
    // Define la trama con sus campos de control.
    const packet = { type: A.DATA, id: 1, peer: 0, part: 0, total: info.total,
      // Incluye los bytes del contenido en este objeto.
      payload: info.bytes.slice(0, A.BLOCK_BYTES) };
    // Inicializa el valor de «received».
    let received = null, stats = null, rejected = false;
    // Define el valor de «receiver».
    const receiver = new A.Receiver(params, (value, quality) => { received = value; stats = quality; }, () => { rejected = true; });
    // Define el valor de «original» a partir de wire.
    const original = wire(packet, "clean");
    // Define el contenido protegido.
    const body = A.unprotect(original.bits.slice(original.bodyStart), packet.payload.length + 2).bytes;
    // Define el residuo de comprobación.
    const crc = (body[body.length - 2] * 256 + body[body.length - 1]).toString(16).toUpperCase().padStart(4, "0");
    // Ejecuta feed con los datos de este paso.
    feed(receiver, A.modulate(wire(packet, damage).bits, params));
    // Define la primera observación útil.
    const first = Array.from(info.text)[0];
    // Devuelve el resultado a quien llamó esta operación.
    return { ...info, first, crc, received, rejected, corrected: stats?.corrected || 0,
      // Incluye el valor de «firstBits» en este objeto.
      firstBits: new TextEncoder().encode(first).reduce((all, byte) => [...all, byte.toString(2).padStart(8, "0")], []),
      // Incluye el valor de «toneBits» en este objeto.
      toneBits: info.bytes[0].toString(2).padStart(8, "0").split("").map(Number) };
  }

  // Conecta dos módems mediante PCM en memoria y registra el intercambio sin reproducir audio.
  async function run(text, scenario = "clean") {
    // Define el valor de «info» a partir de message.
    const info = message(text), events = [];
    // Inicializa el valor de «identity».
    let identity = 100, injected = false, received = "";
    // Define el valor de «endpoints».
    const endpoints = [];
    // Procesa los elementos mientras se cumpla side < 2.
    for (let side = 0; side < 2; side++) {
      // Define el valor de «endpoint».
      const endpoint = { link: null, receiver: null };
      // Actualiza el valor de «link» para el siguiente paso.
      endpoint.link = new Link({
        // Incluye el valor de «randomId» en este objeto.
        randomId: () => ++identity, random: () => 0,
        // Accelerated timers only for the labelled local simulation; no audio is played.
        setTimer: (fn, ms) => root.setTimeout(fn, Math.max(15, ms / 100)),
        // Incluye el valor de «clearTimer» en este objeto.
        clearTimer: id => root.clearTimeout(id),
        // Incluye el valor de «onMessage» en este objeto.
        onMessage: value => { received = value; },
        // Incluye el valor de «play» en este objeto.
        play: async packet => {
          // Define el índice del bloque.
          const part = packet.part + 1;
          // Incorpora el dato calculado al conjunto en uso.
          events.push({ type: packet.type === A.DATA ? "data" : "ack", part,
            // Incluye el contenido de texto en este objeto.
            text: packet.type === A.DATA ? "Emisor → receptor: bloque " + part
              : packet.type === A.DELIVERED ? "Receptor → emisor: mensaje completo" : "Receptor → emisor: bloque confirmado" });
          // Define el valor de «affected».
          const affected = !injected && packet.type === A.DATA && packet.part === Math.min(1, info.total - 1);
          // Evalúa affected && scenario === "lost" para decidir si entra en esta rama.
          if (affected && scenario === "lost") {
            // Actualiza el valor de «injected» para el siguiente paso.
            injected = true; events.push({ type: "loss", part, text: "Este bloque no llega. El emisor espera una respuesta." }); return;
          }
          // Inicializa el valor de «damage».
          let damage = "clean";
          // Evalúa affected && scenario === "damaged" para decidir si entra en esta rama.
          if (affected && scenario === "damaged") { injected = true; damage = "heavy"; }
          // Entrega la onda al extremo opuesto sin usar la bocina, el micrófono ni la red.
          const other = endpoints[1 - side];
          // Ejecuta feed con los datos de este paso.
          feed(other.receiver, A.modulate(wire(packet, damage).bits, params));
        }
      });
      // Actualiza el valor de «receiver» para el siguiente paso.
      endpoint.receiver = new A.Receiver(params, packet => endpoint.link.receive(packet, params), () => {
        // Incorpora el dato calculado al conjunto en uso.
        events.push({ type: "loss", text: "El bloque llega alterado y se descarta." });
      });
      // Incorpora el dato calculado al conjunto en uso.
      endpoints.push(endpoint);
    }
    // Ejecuta el paso que puede fallar y prepara su manejo o limpieza.
    try {
      // Define el resultado de la operación.
      const result = await endpoints[0].link.send(info.text, params, progress => {
        // Evalúa progress.attempt > 1 para decidir si entra en esta rama.
        if (progress.attempt > 1) events.push({ type: "retry", part: progress.part,
          // Incluye el contenido de texto en este objeto.
          text: "Sin confirmación: se repite el bloque " + progress.part });
      });
      // Devuelve el resultado a quien llamó esta operación.
      return { ...info, received, retries: result.retries, events };
    } finally { endpoints.forEach(endpoint => endpoint.link.cancel()); }
  }
  // Define el valor de «api».
  const api = { inspect, run };
  // Evalúa typeof module !== "undefined" && module.exports para decidir si entra en esta rama.
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.LabDemo = api;
})(typeof globalThis === "undefined" ? this : globalThis);
