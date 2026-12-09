/* Browser acoustic modem v3. Hamming (8,4) uses link/hamming.py's bit mapping. */
(function (root) {
  "use strict";
  // Limita el texto a 64 bytes y los datos de cada trama a 16. La cabecera fija ocupa 12 bytes.
  const MAX_BYTES = 64, BLOCK_BYTES = 16, HEADER_BYTES = 12;
  // Asigna identificadores a datos, respuestas de entrega y mensajes de calibración.
  const DATA = 1, ACK = 2, DELIVERED = 3, PROBE = 4, REPORT = 5, CONFIG = 6;
  // Define el patrón conocido que anuncia el inicio de una trama.
  const PREAMBLE = Array.from("10101010101010101100110100011101", Number);
  // Define las parejas de frecuencias disponibles.
  const PROFILES = {
    // Configura la banda de alta frecuencia predeterminada.
    ultra: { f0: 18500, f1: 19500, label: "18.5 / 19.5 kHz" },
    // Ofrece una segunda pareja de tonos para cuando la primera tenga interferencia o poca respuesta.
    high: { f0: 19500, f1: 20500, label: "19.5 / 20.5 kHz" },
    // Ofrece tonos audibles si el equipo no recibe bien los tonos altos.
    audible: { f0: 1800, f1: 2600, label: "Audible" }
  };
  // Busca el otro par de tonos altos si cabe dentro del límite de muestreo del dispositivo.
  function alternateBand(params) {
    // Define la configuración de la banda.
    const profile = params.f0 === PROFILES.ultra.f0 ? PROFILES.high
      : params.f0 === PROFILES.high.f0 ? PROFILES.ultra : null;
    // Deja un margen bajo la frecuencia de Nyquist antes de habilitar la banda alternativa.
    return profile && profile.f1 + 360 < params.sampleRate / 2 ? { ...params, ...profile } : null;
  }
  // Prepara ambos ritmos por banda para que el receptor acepte un reintento sin coordinar otro ajuste.
  function receiveModes(params) {
    // Define el valor de «alternate» a partir de alternateBand.
    const alternate = alternateBand(params);
    // Devuelve el valor de «flatMap» a quien llamó esta operación.
    return (alternate ? [params, alternate] : [params]).flatMap(settings =>
      [settings, { ...settings, baud: settings.baud === 240 ? 120 : 240 }]);
  }
  // Calcula la comprobación CRC-16/XMODEM de los bytes que protegerá la trama.
  function crc16(bytes) {
    // Inicializa el residuo de comprobación.
    let crc = 0;
    // Recorre los bytes del texto o la trama y procesa cada valor.
    for (const byte of bytes) {
      // Combina el siguiente byte con el extremo alto del registro de 16 bits.
      crc ^= byte << 8;
      // Avanza ocho posiciones y aplica el polinomio 0x1021 cuando sale un bit alto.
      for (let i = 0; i < 8; i++) crc = ((crc << 1) ^ (crc & 0x8000 ? 0x1021 : 0)) & 0xffff;
    }
    // Devuelve el residuo de comprobación a quien llamó esta operación.
    return crc;
  }
  // Convierte cuatro bits de datos en ocho bits con paridades para corregir errores pequeños.
  function hamming(nibble) {
    // Extrae cada uno de los cuatro bits de datos.
    const a = nibble >> 3 & 1, b = nibble >> 2 & 1, c = nibble >> 1 & 1, d = nibble & 1;
    // Coloca las paridades en las posiciones 1, 2 y 4 e intercala los cuatro bits originales.
    const bits = [a ^ b ^ d, a ^ c ^ d, a, b ^ c ^ d, b, c, d];
    // Agrega paridad global para distinguir errores simples de dobles.
    bits.push(bits.reduce((sum, bit) => sum ^ bit, 0));
    // Devuelve el valor de «bits» a quien llamó esta operación.
    return bits;
  }
  // Interleave eight codewords so a burst damages one bit in each word.
  function protect(bytes) {
    // Redondea a grupos de cuatro bytes y rellena el grupo incompleto con ceros.
    const padded = new Uint8Array(Math.ceil(bytes.length / 4) * 4);
    // Incorpora el dato calculado al conjunto en uso.
    padded.set(bytes);
    // Define el valor de «bits».
    const bits = [];
    // Procesa los elementos mientras se cumpla start < padded.length.
    for (let start = 0; start < padded.length; start += 4) {
      // Define el valor de «words».
      const words = [];
      // Codifica por separado los cuatro bits altos y bajos de cada byte.
      for (const byte of padded.subarray(start, start + 4)) words.push(hamming(byte >> 4), hamming(byte & 15));
      // Emite la misma posición de las ocho palabras antes de pasar a la posición siguiente.
      for (let bit = 0; bit < 8; bit++) for (const word of words) bits.push(word[bit]);
    }
    // Devuelve el valor de «bits» a quien llamó esta operación.
    return bits;
  }
  // Deshace el entrelazado y usa el síndrome y la paridad global para corregir o rechazar palabras.
  function unprotect(bits, length) {
    // Descarta grupos incompletos antes de reconstruir las palabras.
    if (bits.length !== Math.ceil(length / 4) * 64) return null;
    // Define el valor de «nibbles».
    const nibbles = [], bytes = [];
    // Inicializa la cantidad de bits reparados.
    let corrected = 0;
    // Procesa los elementos mientras se cumpla start < bits.length.
    for (let start = 0; start < bits.length; start += 64) {
      // Procesa los elementos mientras se cumpla word < 8.
      for (let word = 0; word < 8; word++) {
        // Reúne los ocho bits que pertenecen a la misma palabra de código.
        const b = Array.from({ length: 8 }, (_, bit) => bits[start + bit * 8 + word]);
        // Define el síndrome que indica la posición de un error.
        const syndrome = (b[0] ^ b[2] ^ b[4] ^ b[6]) |
          ((b[1] ^ b[2] ^ b[5] ^ b[6]) << 1) | ((b[3] ^ b[4] ^ b[5] ^ b[6]) << 2);
        // Define la paridad total de la palabra.
        const parity = b.reduce((sum, bit) => sum ^ bit, 0);
        // Una palabra con síndrome y paridad total correcta tiene un error doble detectable.
        if (syndrome && !parity) return null;
        // Invierte el bit señalado por el síndrome o el último bit si solo se dañó la paridad global.
        if (parity) { b[syndrome ? syndrome - 1 : 7] ^= 1; corrected++; }
        // Extrae las posiciones de datos de la palabra ya corregida.
        nibbles.push((b[2] << 3) | (b[4] << 2) | (b[5] << 1) | b[6]);
      }
    }
    // Procesa los elementos mientras se cumpla n < nibbles.length.
    for (let n = 0; n < nibbles.length; n += 2) bytes.push((nibbles[n] << 4) | nibbles[n + 1]);
    // Devuelve el resultado a quien llamó esta operación.
    return { bytes: Uint8Array.from(bytes.slice(0, length)), corrected };
  }
  // Comprueba que los campos sean coherentes con el tipo de trama antes de emitirla o aceptarla.
  function valid(packet, headerOnly = false) {
    // Define la trama con sus campos de control a partir de packet.
    const { type, id, peer, part, total, payload } = packet;
    // Interrumpe esta ruta si la condición indica que no debe continuar.
    if (![type, id, peer, part, total].every(Number.isInteger) || id < 1 || id > 0xffffffff ||
        peer < 0 || peer > 0xffffffff || !(payload instanceof Uint8Array) || payload.length > BLOCK_BYTES ||
        part < 0 || part >= total || total < 1 || total > (type >= PROBE ? 6 : 4)) return false;
    // Interrumpe esta ruta si la condición indica que no debe continuar.
    if (type === DATA) return payload.length > 0 && (part === total - 1 || payload.length === BLOCK_BYTES);
    // Interrumpe esta ruta si la condición indica que no debe continuar.
    if (type === ACK || type === DELIVERED) return peer !== 0 && payload.length === 0;
    // Interrumpe esta ruta si la condición indica que no debe continuar.
    if (type === PROBE || type === CONFIG) return payload.length === 1 && (headerOnly || payload[0] >= 5 && payload[0] <= 30);
    // Devuelve el resultado a quien llamó esta operación.
    return type === REPORT && peer !== 0 && payload.length === 2;
  }
  // Serializa la cabecera, el contenido y el CRC, protege las dos secciones y antepone la sincronización.
  function packetBits(packet) {
    // Rechaza esta operación cuando la entrada o el estado no cumple la condición.
    if (!valid(packet)) throw new Error("Trama acústica inválida.");
    // Define los metadatos de la trama.
    const header = new Uint8Array(HEADER_BYTES), view = new DataView(header.buffer);
    // Reserva la parte alta del primer byte como marca de formato y la parte baja para el tipo.
    header[0] = 0xa0 | packet.type;
    // Escribe los identificadores de la trama y del receptor con el mismo orden de bytes.
    view.setUint32(1, packet.id); view.setUint32(5, packet.peer);
    // Guarda los índices de fragmentación y la longitud útil en los tres bytes finales.
    header.set([packet.part, packet.total, packet.payload.length], 9);
    // Reserva espacio para calcular un CRC que cubra cabecera y contenido.
    const checked = new Uint8Array(header.length + packet.payload.length);
    // Incorpora el dato calculado al conjunto en uso.
    checked.set(header); checked.set(packet.payload, header.length);
    // Define el residuo de comprobación.
    const crc = crc16(checked);
    // Devuelve el resultado a quien llamó esta operación.
    return [...PREAMBLE, ...protect(header), ...protect(new Uint8Array([...packet.payload, crc >> 8, crc & 255]))];
  }
  // Valida las frecuencias y devuelve cuántas muestras corresponden a un símbolo, incluso si el valor es fraccionario.
  function timing({ sampleRate, f0, f1, baud }) {
    // Evalúa ![sampleRate, f0, f1, baud].every(Number.isFinite) || baud < 100 || baud > 300 || Math.min(f0,  para decidir si entra en esta rama.
    if (![sampleRate, f0, f1, baud].every(Number.isFinite) || baud < 100 || baud > 300 ||
        Math.min(f0, f1) <= 0 || Math.max(f0, f1) >= sampleRate / 2 || Math.abs(f1 - f0) < baud * 2) {
      // Propaga un error para detener esta operación de forma explícita.
      throw new Error("Este dispositivo no admite la banda seleccionada.");
    }
    // Devuelve el resultado a quien llamó esta operación.
    return sampleRate / baud;
  }
  // Sintetiza FSK de fase continua y suaviza los cambios de frecuencia y los extremos de la señal.
  function modulate(bits, params) {
    // Define las muestras por símbolo.
    const sps = timing(params), gain = params.gain ?? 0.1;
    // Rechaza esta operación cuando la entrada o el estado no cumple la condición.
    if (!Number.isFinite(gain) || gain < 0.05 || gain > 0.3) throw new Error("Nivel de emisión inválido.");
    // Define las muestras PCM.
    const samples = new Float32Array(Math.ceil(bits.length * sps));
    // Inicializa la fase de la onda.
    let phase = 0, previous = bits[0] ? params.f1 : params.f0;
    // Limita cuánto tarda el cambio de frecuencia para dejar la mayor parte del símbolo estable.
    const transition = Math.min(params.sampleRate * 0.0006, sps * 0.2);
    // Procesa los elementos mientras se cumpla b < bits.length.
    for (let b = 0; b < bits.length; b++) {
      // Define el valor de «frequency».
      const frequency = bits[b] ? params.f1 : params.f0, start = Math.round(b * sps);
      // Procesa los elementos mientras se cumpla n < Math.round((b + 1) * sps).
      for (let n = start; n < Math.round((b + 1) * sps); n++) {
        // Calcula una transición gradual del tono anterior al tono del símbolo actual.
        const blend = Math.min(1, (n - start) / transition);
        // Define el valor de «f».
        const f = previous + (frequency - previous) * (0.5 - 0.5 * Math.cos(Math.PI * blend));
        // Convierte la fase instantánea en una muestra de amplitud controlada.
        samples[n] = gain * Math.sin(phase);
        // Acumula la fase para evitar saltos entre símbolos consecutivos.
        phase = (phase + 2 * Math.PI * f / params.sampleRate) % (2 * Math.PI);
      }
      // Actualiza el valor de «previous» para el siguiente paso.
      previous = frequency;
    }
    // Define el margen de entrada y salida gradual.
    const fade = Math.floor(Math.min(params.sampleRate * 0.008, sps * 2));
    // Procesa los elementos mientras se cumpla n < fade.
    for (let n = 0; n < fade; n++) {
      // Define el valor de «envelope».
      const envelope = Math.sin(n / fade * Math.PI / 2) ** 2;
      // Actualiza el valor de «n» para el siguiente paso.
      samples[n] *= envelope; samples[samples.length - n - 1] *= envelope;
    }
    // Devuelve las muestras PCM a quien llamó esta operación.
    return samples;
  }
  // Construye un filtro de segundo orden que conserva su memoria entre bloques de muestras.
  function bandFilter(frequency, sampleRate, highpass) {
    // Define el valor de «angle».
    const angle = 2 * Math.PI * frequency / sampleRate;
    // Define el valor de «cos».
    const cos = Math.cos(angle), alpha = Math.sin(angle) / Math.SQRT2;
    // Define el valor de «a1».
    const a1 = -2 * cos / (1 + alpha), a2 = (1 - alpha) / (1 + alpha);
    // Define el valor de «b0».
    const b0 = (1 + (highpass ? cos : -cos)) / (2 * (1 + alpha));
    // Define el valor de «b1».
    const b1 = (highpass ? -2 : 2) * b0;
    // Inicializa el valor de «z1».
    let z1 = 0, z2 = 0;
    // Devuelve el resultado a quien llamó esta operación.
    return sample => {
      // Define el valor de «filtered».
      const filtered = b0 * sample + z1;
      // Actualiza el valor de «z1» para el siguiente paso.
      z1 = b1 * sample - a1 * filtered + z2;
      // Actualiza el valor de «z2» para el siguiente paso.
      z2 = b0 * sample - a2 * filtered;
      // Devuelve el valor de «filtered» a quien llamó esta operación.
      return filtered;
    };
  }
  // Define el valor de «codewords» a partir de from.
  const codewords = Array.from({ length: 16 }, (_, n) => hamming(n));
  // Revisa decisiones dudosas con los códigos Hamming válidos antes de que el CRC confirme el resultado.
  function recover(bits, confidence, length) {
    // Define el valor de «repaired» a partir de slice.
    const repaired = bits.slice();
    // Reconsider a codeword only when its two weakest decisions explain the error.
    for (let start = 0; start < bits.length; start += 64) {
      // Procesa los elementos mientras se cumpla word < 8.
      for (let word = 0; word < 8; word++) {
        // Define el valor de «indexes» a partir de from.
        const indexes = Array.from({ length: 8 }, (_, n) => start + word + n * 8);
        // Inicializa el valor de «best».
        let best = null, bestCost = Infinity, nextCost = Infinity;
        // Recorre el valor de «codewords» y procesa cada valor.
        for (const code of codewords) {
          // Define el valor de «changed» a partir de filter.
          const changed = indexes.filter((index, n) => bits[index] !== code[n]);
          // Define el valor de «cost» a partir de reduce.
          const cost = changed.reduce((sum, index) => sum + confidence[index], 0);
          // Evalúa cost < bestCost para decidir si entra en esta rama.
          if (cost < bestCost) {
            // Actualiza el valor de «nextCost» para el siguiente paso.
            nextCost = bestCost; bestCost = cost; best = changed;
          } else nextCost = Math.min(nextCost, cost);
        }
        // Evalúa best.length === 2 && best.every(index => confidence[index] < 0.42) && nextCost - bestCost > 0.0 para decidir si entra en esta rama.
        if (best.length === 2 && best.every(index => confidence[index] < 0.42) && nextCost - bestCost > 0.08) {
          // Recorre el valor de «best» y procesa cada valor.
          for (const index of best) repaired[index] ^= 1;
        }
      }
    }
    // Define el resultado de la operación.
    const result = unprotect(repaired, length);
    // Evalúa result para decidir si entra en esta rama.
    if (result) result.corrected += repaired.reduce((sum, bit, i) => sum + (bit !== bits[i]), 0);
    // Devuelve el resultado de la operación a quien llamó esta operación.
    return result;
  }
  // Convierte muestras continuas del micrófono en tramas validadas.
  class Receiver {
    // Inicializa los datos que cada instancia necesita conservar entre llamadas.
    constructor(params, onPacket, onCorrupt = () => {}) {
      // Actualiza los parámetros del canal para el siguiente paso.
      this.params = params; this.sps = timing(params);
      // Actualiza el valor de «onPacket» para el siguiente paso.
      this.onPacket = onPacket; this.onCorrupt = onCorrupt;
      // Define el valor de «count» a partir de floor.
      const count = Math.floor(this.sps * 0.72);
      // Fade the edges, keeping a wider flat center to collect more tone energy.
      this.window = Float32Array.from({ length: count }, (_, n) => {
        // Define el valor de «edge».
        const edge = Math.min(n, count - 1 - n) / (count * 0.25);
        // Devuelve el resultado a quien llamó esta operación.
        return edge >= 1 ? 1 : 0.5 - 0.5 * Math.cos(Math.PI * edge);
      });
      // Actualiza los coeficientes Goertzel por frecuencia para el siguiente paso.
      this.coefficients = [params.f0, params.f1].map(f => 2 * Math.cos(2 * Math.PI * f / params.sampleRate));
      // Ejecuta reset con los datos de este paso.
      this.reset();
    }
    // Define reset, operación utilizada por el flujo de este módulo.
    reset() {
      // Actualiza el búfer de muestras para el siguiente paso.
      this.buffer = new Float32Array(0); this.pending = null;
      // Define los parámetros del canal a partir de params.
      const { f0, f1, baud, sampleRate } = this.params;
      // Define el valor de «margin».
      const margin = 3 * baud;
      // Atenúa la voz y los tonos inferiores sin recortar la zona útil de FSK.
      const highpass = bandFilter(Math.max(50, Math.min(f0, f1) - margin), sampleRate, true);
      // Atenúa las frecuencias superiores a la banda útil sin superar Nyquist.
      const lowpass = bandFilter(Math.min(sampleRate * 0.49, Math.max(f0, f1) + margin), sampleRate, false);
      // Actualiza el valor de «filter» para el siguiente paso.
      this.filter = sample => lowpass(highpass(sample));
    }
    // Mide la energía de ambos tonos en una ventana y estima el bit y la confianza.
    bit(offset) {
      // Actualiza el desplazamiento en muestras para el siguiente paso.
      offset = Math.round(offset + this.sps * 0.15);
      // Inicializa el valor de «power».
      let power = 0;
      // Define el valor de «powers» a partir de map.
      const powers = this.coefficients.map((coefficient, index) => {
        // Inicializa el valor de «s1».
        let s1 = 0, s2 = 0;
        // Procesa los elementos mientras se cumpla n < this.window.length.
        for (let n = 0; n < this.window.length; n++) {
          // Define el valor de «sample».
          const sample = (this.buffer[offset + n] || 0) * this.window[n];
          // Evalúa !index para decidir si entra en esta rama.
          if (!index) power += sample * sample;
          // Define el valor calculado.
          const value = sample + coefficient * s1 - s2; s2 = s1; s1 = value;
        }
        // Devuelve el valor de «max» a quien llamó esta operación.
        return Math.max(0, (s1 * s1 + s2 * s2 - coefficient * s1 * s2) / this.window.length ** 2);
      });
      // Suma la energía de los tonos candidatos para evaluar la detección.
      const energy = powers[0] + powers[1];
      // Devuelve el resultado a quien llamó esta operación.
      return { value: +(powers[1] > powers[0]), energy,
        // Incluye la diferencia relativa entre las energías de ambos tonos en este objeto.
        contrast: Math.abs(powers[1] - powers[0]) / (energy + 1e-15),
        // Incluye la proporción de energía que pertenece a los tonos en este objeto.
        tonal: energy / (power / this.window.length + 1e-15) };
    }
    // Lee varios símbolos y corrige pequeñas desviaciones en su posición temporal.
    read(start, count) {
      // Define el valor de «bits».
      const bits = [], quality = [], confidence = [];
      // Inicializa la posición de lectura.
      let cursor = start;
      // Procesa los elementos mientras se cumpla n < count.
      for (let n = 0; n < count; n++) {
        // Inicializa el valor de «center» a partir de bit.
        let center = this.bit(cursor);
        // Correct phase only if a neighbouring window has a clearly better tone margin.
        if (n && n % 4 === 0) {
          // Recorre el resultado y procesa cada valor.
          for (const direction of [-1, 1]) {
            // Define el valor de «shift».
            const shift = direction * this.sps * 0.08, candidate = this.bit(cursor + shift);
            // Evalúa candidate.energy * candidate.contrast > center.energy * center.contrast * 1.08 && Math.abs(curs para decidir si entra en esta rama.
            if (candidate.energy * candidate.contrast > center.energy * center.contrast * 1.08 &&
                Math.abs(cursor + shift - (start + n * this.sps)) < this.sps * 0.4) {
              // Actualiza la posición de lectura para el siguiente paso.
              cursor += shift; center = candidate;
            }
          }
        }
        // Incorpora el dato calculado al conjunto en uso.
        bits.push(center.value); confidence.push(center.contrast);
        // Incorpora el dato calculado al conjunto en uso.
        quality.push(center.contrast * Math.min(1, center.tonal * 3));
        // Actualiza la posición de lectura para el siguiente paso.
        cursor += this.sps;
      }
      // Devuelve el resultado a quien llamó esta operación.
      return { bits, cursor, quality, confidence };
    }
    // Compara la secuencia esperada con la recibida para elegir dónde comienza la trama.
    preambleScore(offset) {
      // Inicializa el valor de «score».
      let score = 0, misses = 0;
      // Procesa los elementos mientras se cumpla n < PREAMBLE.length.
      for (let n = 2; n < PREAMBLE.length; n++) {
        // Define el valor de «bit».
        const bit = this.bit(offset + n * this.sps);
        // Compara el bit medido con el que anuncia el preámbulo.
        const match = bit.value === PREAMBLE[n];
        // Interrumpe esta ruta si la condición indica que no debe continuar.
        if (!match && ++misses > 4) return -Infinity;
        // Actualiza el valor de «score» para el siguiente paso.
        score += (match ? 1 : -1) * bit.contrast * Math.min(1, bit.tonal * 3);
      }
      // Devuelve el valor de «score» a quien llamó esta operación.
      return score;
    }
    // Acumula muestras, encuentra el preámbulo y entrega la trama solo después de verificar su CRC.
    push(chunk) {
      // Define las muestras acumuladas más el bloque nuevo.
      const joined = new Float32Array(this.buffer.length + chunk.length);
      // Incorpora el dato calculado al conjunto en uso.
      joined.set(this.buffer);
      // Procesa los elementos mientras se cumpla n < chunk.length.
      for (let n = 0; n < chunk.length; n++) joined[this.buffer.length + n] = this.filter(chunk[n]);
      // Actualiza el búfer de muestras para el siguiente paso.
      this.buffer = joined;
      // Calcula cuántos símbolos se necesitan antes de conocer el tamaño de la trama.
      const headerSymbols = PREAMBLE.length + HEADER_BYTES * 16;
      // Desplaza la búsqueda por fracciones de símbolo para descubrir tramas no alineadas con la captura.
      const step = Math.max(1, Math.floor(this.sps / 4));
      // Inicializa el desplazamiento en muestras.
      let offset = 0;
      // Procesa los elementos mientras se cumpla this.buffer.length - offset >= (headerSymbols + 1) * this.sps.
      while (this.buffer.length - offset >= (headerSymbols + 1) * this.sps) {
        // Evalúa !this.pending para decidir si entra en esta rama.
        if (!this.pending) {
          // The opening symbols are faded in. Check for tone energy after the fade.
          const first = this.bit(offset + 2 * this.sps);
          // Evalúa first.energy < 1e-12 || first.contrast < 0.35 || first.tonal < 0.055 para decidir si entra en esta rama.
          if (first.energy < 1e-12 || first.contrast < 0.35 || first.tonal < 0.055) { offset += step; continue; }
          // Inicializa el valor de «best» a partir de preambleScore.
          let best = this.preambleScore(offset), aligned = offset;
          // Evalúa best < 10 para decidir si entra en esta rama.
          if (best < 10) { offset += step; continue; }
          // Recorre el resultado y procesa cada valor.
          for (const shift of [-step / 2, step / 2, step]) {
            // Define el valor de «position» a partir de max.
            const position = Math.max(0, offset + shift);
            // Define el valor de «score» a partir de preambleScore.
            const score = this.preambleScore(position);
            // Evalúa score > best para decidir si entra en esta rama.
            if (score > best) { best = score; aligned = position; }
          }
          // Define el valor de «decoded» a partir de read.
          const decoded = this.read(aligned + PREAMBLE.length * this.sps, HEADER_BYTES * 16);
          // Define los metadatos de la trama.
          const header = unprotect(decoded.bits, HEADER_BYTES) || recover(decoded.bits, decoded.confidence, HEADER_BYTES);
          // Evalúa !header || (header.bytes[0] & 0xf0) !== 0xa0 para decidir si entra en esta rama.
          if (!header || (header.bytes[0] & 0xf0) !== 0xa0) { offset += step; continue; }
          // Define los bytes del texto o la trama.
          const bytes = header.bytes, view = new DataView(bytes.buffer);
          // Define la trama con sus campos de control.
          const packet = { type: bytes[0] & 15, id: view.getUint32(1), peer: view.getUint32(5),
            // Incluye el índice del bloque en este objeto.
            part: bytes[9], total: bytes[10], payload: new Uint8Array(bytes[11]) };
          // Evalúa !valid(packet, true) para decidir si entra en esta rama.
          if (!valid(packet, true)) { offset += step; continue; }
          // Incluye el CRC y el relleno necesario para completar grupos Hamming.
          const bodySymbols = Math.ceil((packet.payload.length + 2) / 4) * 64;
          // Actualiza la trama incompleta que espera más muestras para el siguiente paso.
          this.pending = { packet, header, decoded, bodySymbols,
            // Incluye las muestras PCM en este objeto.
            samples: Math.ceil(aligned - offset + (headerSymbols + bodySymbols + 0.6) * this.sps) };
        }
        // Evalúa this.buffer.length - offset < this.pending.samples para decidir si entra en esta rama.
        if (this.buffer.length - offset < this.pending.samples) break;
        // Define la trama incompleta que espera más muestras a partir de pending.
        const { packet, header, decoded, bodySymbols, samples } = this.pending;
        // Define el valor de «data» a partir de read.
        const data = this.read(decoded.cursor, bodySymbols);
        // Define el valor de «length».
        const length = packet.payload.length;
        // Define el valor de «accept».
        const accept = body => {
          // Interrumpe esta ruta si la condición indica que no debe continuar.
          if (!body) return false;
          // Define el valor de «candidate».
          const candidate = { ...packet, payload: body.bytes.subarray(0, length) };
          // Define el valor de «checked».
          const checked = new Uint8Array(HEADER_BYTES + length);
          // Incorpora el dato calculado al conjunto en uso.
          checked.set(header.bytes); checked.set(candidate.payload, HEADER_BYTES);
          // Define el residuo de comprobación.
          const crc = body.bytes[body.bytes.length - 2] * 256 + body.bytes[body.bytes.length - 1];
          // Exige que el CRC calculado coincida y que los campos de la trama sean coherentes.
          if (crc16(checked) !== crc || !valid(candidate)) return false;
          // Ejecuta onPacket con los datos de este paso.
          this.onPacket(candidate, { corrected: header.corrected + body.corrected,
            // Incluye la métrica de calidad de recepción en este objeto.
            quality: data.quality.reduce((a, b) => a + b, 0) / data.quality.length });
          // Devuelve el resultado a quien llamó esta operación.
          return true;
        };
        // Define si los datos cumplen la comprobación de integridad.
        const accepted = accept(unprotect(data.bits, length + 2)) ||
          accept(recover(data.bits, data.confidence, length + 2));
        // Evalúa !accepted para decidir si entra en esta rama.
        if (!accepted) this.onCorrupt();
        // A bad header must not hide the next preamble behind its guessed length.
        offset += accepted ? samples - this.sps : step;
        // Actualiza la trama incompleta que espera más muestras para el siguiente paso.
        this.pending = null;
      }
      // Evalúa offset para decidir si entra en esta rama.
      if (offset) {
        // Actualiza el búfer de muestras para el siguiente paso.
        this.buffer = this.buffer.slice(offset);
        // Evalúa this.pending para decidir si entra en esta rama.
        if (this.pending) this.pending.decoded.cursor -= offset;
      }
    }
  }
  // Define el valor de «api».
  const api = { MAX_BYTES, BLOCK_BYTES, PROFILES, DATA, ACK, DELIVERED, PROBE, REPORT, CONFIG,
    alternateBand, receiveModes,
    crc16, protect, unprotect, packetBits, modulate, encodePacket: (packet, params) => modulate(packetBits(packet), params), Receiver };
  // Evalúa typeof module !== "undefined" && module.exports para decidir si entra en esta rama.
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.Acoustic = api;
})(typeof globalThis === "undefined" ? this : globalThis);
