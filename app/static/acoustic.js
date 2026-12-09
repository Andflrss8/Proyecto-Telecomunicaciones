/* Browser acoustic modem v3. Hamming (8,4) uses link/hamming.py's bit mapping. */
(function (root) {
  "use strict";
  const MAX_BYTES = 64, BLOCK_BYTES = 16, HEADER_BYTES = 12;
  const DATA = 1, ACK = 2, DELIVERED = 3, PROBE = 4, REPORT = 5, CONFIG = 6;
  const PREAMBLE = Array.from("10101010101010101100110100011101", Number);
  const PROFILES = {
    ultra: { f0: 18500, f1: 19500, label: "18.5 / 19.5 kHz" },
    high: { f0: 19500, f1: 20500, label: "19.5 / 20.5 kHz" },
    audible: { f0: 1800, f1: 2600, label: "Audible" }
  };
  function alternateBand(params) {
    const profile = params.f0 === PROFILES.ultra.f0 ? PROFILES.high
      : params.f0 === PROFILES.high.f0 ? PROFILES.ultra : null;
    return profile && profile.f1 + 360 < params.sampleRate / 2 ? { ...params, ...profile } : null;
  }
  function receiveModes(params) {
    const alternate = alternateBand(params);
    return (alternate ? [params, alternate] : [params]).flatMap(settings =>
      [settings, { ...settings, baud: settings.baud === 240 ? 120 : 240 }]);
  }
  function crc16(bytes) {
    let crc = 0;
    for (const byte of bytes) {
      crc ^= byte << 8;
      for (let i = 0; i < 8; i++) crc = ((crc << 1) ^ (crc & 0x8000 ? 0x1021 : 0)) & 0xffff;
    }
    return crc;
  }
  function hamming(nibble) {
    const a = nibble >> 3 & 1, b = nibble >> 2 & 1, c = nibble >> 1 & 1, d = nibble & 1;
    const bits = [a ^ b ^ d, a ^ c ^ d, a, b ^ c ^ d, b, c, d];
    bits.push(bits.reduce((sum, bit) => sum ^ bit, 0));
    return bits;
  }
  // Interleave eight codewords so a burst damages one bit in each word.
  function protect(bytes) {
    const padded = new Uint8Array(Math.ceil(bytes.length / 4) * 4);
    padded.set(bytes);
    const bits = [];
    for (let start = 0; start < padded.length; start += 4) {
      const words = [];
      for (const byte of padded.subarray(start, start + 4)) words.push(hamming(byte >> 4), hamming(byte & 15));
      for (let bit = 0; bit < 8; bit++) for (const word of words) bits.push(word[bit]);
    }
    return bits;
  }
  function unprotect(bits, length) {
    if (bits.length !== Math.ceil(length / 4) * 64) return null;
    const nibbles = [], bytes = [];
    let corrected = 0;
    for (let start = 0; start < bits.length; start += 64) {
      for (let word = 0; word < 8; word++) {
        const b = Array.from({ length: 8 }, (_, bit) => bits[start + bit * 8 + word]);
        const syndrome = (b[0] ^ b[2] ^ b[4] ^ b[6]) |
          ((b[1] ^ b[2] ^ b[5] ^ b[6]) << 1) | ((b[3] ^ b[4] ^ b[5] ^ b[6]) << 2);
        const parity = b.reduce((sum, bit) => sum ^ bit, 0);
        if (syndrome && !parity) return null;
        if (parity) { b[syndrome ? syndrome - 1 : 7] ^= 1; corrected++; }
        nibbles.push((b[2] << 3) | (b[4] << 2) | (b[5] << 1) | b[6]);
      }
    }
    for (let n = 0; n < nibbles.length; n += 2) bytes.push((nibbles[n] << 4) | nibbles[n + 1]);
    return { bytes: Uint8Array.from(bytes.slice(0, length)), corrected };
  }
  function valid(packet, headerOnly = false) {
    const { type, id, peer, part, total, payload } = packet;
    if (![type, id, peer, part, total].every(Number.isInteger) || id < 1 || id > 0xffffffff ||
        peer < 0 || peer > 0xffffffff || !(payload instanceof Uint8Array) || payload.length > BLOCK_BYTES ||
        part < 0 || part >= total || total < 1 || total > (type >= PROBE ? 6 : 4)) return false;
    if (type === DATA) return payload.length > 0 && (part === total - 1 || payload.length === BLOCK_BYTES);
    if (type === ACK || type === DELIVERED) return peer !== 0 && payload.length === 0;
    if (type === PROBE || type === CONFIG) return payload.length === 1 && (headerOnly || payload[0] >= 5 && payload[0] <= 30);
    return type === REPORT && peer !== 0 && payload.length === 2;
  }
  function packetBits(packet) {
    if (!valid(packet)) throw new Error("Trama acústica inválida.");
    const header = new Uint8Array(HEADER_BYTES), view = new DataView(header.buffer);
    header[0] = 0xa0 | packet.type;
    view.setUint32(1, packet.id); view.setUint32(5, packet.peer);
    header.set([packet.part, packet.total, packet.payload.length], 9);
    const checked = new Uint8Array(header.length + packet.payload.length);
    checked.set(header); checked.set(packet.payload, header.length);
    const crc = crc16(checked);
    return [...PREAMBLE, ...protect(header), ...protect(new Uint8Array([...packet.payload, crc >> 8, crc & 255]))];
  }
  function timing({ sampleRate, f0, f1, baud }) {
    if (![sampleRate, f0, f1, baud].every(Number.isFinite) || baud < 100 || baud > 300 ||
        Math.min(f0, f1) <= 0 || Math.max(f0, f1) >= sampleRate / 2 || Math.abs(f1 - f0) < baud * 2) {
      throw new Error("Este dispositivo no admite la banda seleccionada.");
    }
    return sampleRate / baud;
  }
  function modulate(bits, params) {
    const sps = timing(params), gain = params.gain ?? 0.1;
    if (!Number.isFinite(gain) || gain < 0.05 || gain > 0.3) throw new Error("Nivel de emisión inválido.");
    const samples = new Float32Array(Math.ceil(bits.length * sps));
    let phase = 0, previous = bits[0] ? params.f1 : params.f0;
    const transition = Math.min(params.sampleRate * 0.0006, sps * 0.2);
    for (let b = 0; b < bits.length; b++) {
      const frequency = bits[b] ? params.f1 : params.f0, start = Math.round(b * sps);
      for (let n = start; n < Math.round((b + 1) * sps); n++) {
        const blend = Math.min(1, (n - start) / transition);
        const f = previous + (frequency - previous) * (0.5 - 0.5 * Math.cos(Math.PI * blend));
        samples[n] = gain * Math.sin(phase);
        phase = (phase + 2 * Math.PI * f / params.sampleRate) % (2 * Math.PI);
      }
      previous = frequency;
    }
    const fade = Math.floor(Math.min(params.sampleRate * 0.008, sps * 2));
    for (let n = 0; n < fade; n++) {
      const envelope = Math.sin(n / fade * Math.PI / 2) ** 2;
      samples[n] *= envelope; samples[samples.length - n - 1] *= envelope;
    }
    return samples;
  }
  function bandFilter(frequency, sampleRate, highpass) {
    const angle = 2 * Math.PI * frequency / sampleRate;
    const cos = Math.cos(angle), alpha = Math.sin(angle) / Math.SQRT2;
    const a1 = -2 * cos / (1 + alpha), a2 = (1 - alpha) / (1 + alpha);
    const b0 = (1 + (highpass ? cos : -cos)) / (2 * (1 + alpha));
    const b1 = (highpass ? -2 : 2) * b0;
    let z1 = 0, z2 = 0;
    return sample => {
      const filtered = b0 * sample + z1;
      z1 = b1 * sample - a1 * filtered + z2;
      z2 = b0 * sample - a2 * filtered;
      return filtered;
    };
  }
  const codewords = Array.from({ length: 16 }, (_, n) => hamming(n));
  function recover(bits, confidence, length) {
    const repaired = bits.slice();
    // Reconsider a codeword only when its two weakest decisions explain the error.
    for (let start = 0; start < bits.length; start += 64) {
      for (let word = 0; word < 8; word++) {
        const indexes = Array.from({ length: 8 }, (_, n) => start + word + n * 8);
        let best = null, bestCost = Infinity, nextCost = Infinity;
        for (const code of codewords) {
          const changed = indexes.filter((index, n) => bits[index] !== code[n]);
          const cost = changed.reduce((sum, index) => sum + confidence[index], 0);
          if (cost < bestCost) {
            nextCost = bestCost; bestCost = cost; best = changed;
          } else nextCost = Math.min(nextCost, cost);
        }
        if (best.length === 2 && best.every(index => confidence[index] < 0.42) && nextCost - bestCost > 0.08) {
          for (const index of best) repaired[index] ^= 1;
        }
      }
    }
    const result = unprotect(repaired, length);
    if (result) result.corrected += repaired.reduce((sum, bit, i) => sum + (bit !== bits[i]), 0);
    return result;
  }
  class Receiver {
    constructor(params, onPacket, onCorrupt = () => {}) {
      this.params = params; this.sps = timing(params);
      this.onPacket = onPacket; this.onCorrupt = onCorrupt;
      const count = Math.floor(this.sps * 0.72);
      // Fade the edges, keeping a wider flat center to collect more tone energy.
      this.window = Float32Array.from({ length: count }, (_, n) => {
        const edge = Math.min(n, count - 1 - n) / (count * 0.25);
        return edge >= 1 ? 1 : 0.5 - 0.5 * Math.cos(Math.PI * edge);
      });
      this.coefficients = [params.f0, params.f1].map(f => 2 * Math.cos(2 * Math.PI * f / params.sampleRate));
      this.reset();
    }
    reset() {
      this.buffer = new Float32Array(0); this.pending = null;
      const { f0, f1, baud, sampleRate } = this.params;
      const margin = 3 * baud;
      const highpass = bandFilter(Math.max(50, Math.min(f0, f1) - margin), sampleRate, true);
      const lowpass = bandFilter(Math.min(sampleRate * 0.49, Math.max(f0, f1) + margin), sampleRate, false);
      this.filter = sample => lowpass(highpass(sample));
    }
    bit(offset) {
      offset = Math.round(offset + this.sps * 0.15);
      let power = 0;
      const powers = this.coefficients.map((coefficient, index) => {
        let s1 = 0, s2 = 0;
        for (let n = 0; n < this.window.length; n++) {
          const sample = (this.buffer[offset + n] || 0) * this.window[n];
          if (!index) power += sample * sample;
          const value = sample + coefficient * s1 - s2; s2 = s1; s1 = value;
        }
        return Math.max(0, (s1 * s1 + s2 * s2 - coefficient * s1 * s2) / this.window.length ** 2);
      });
      const energy = powers[0] + powers[1];
      return { value: +(powers[1] > powers[0]), energy,
        contrast: Math.abs(powers[1] - powers[0]) / (energy + 1e-15),
        tonal: energy / (power / this.window.length + 1e-15) };
    }
    read(start, count) {
      const bits = [], quality = [], confidence = [];
      let cursor = start;
      for (let n = 0; n < count; n++) {
        let center = this.bit(cursor);
        // Correct phase only if a neighbouring window has a clearly better tone margin.
        if (n && n % 4 === 0) {
          for (const direction of [-1, 1]) {
            const shift = direction * this.sps * 0.08, candidate = this.bit(cursor + shift);
            if (candidate.energy * candidate.contrast > center.energy * center.contrast * 1.08 &&
                Math.abs(cursor + shift - (start + n * this.sps)) < this.sps * 0.4) {
              cursor += shift; center = candidate;
            }
          }
        }
        bits.push(center.value); confidence.push(center.contrast);
        quality.push(center.contrast * Math.min(1, center.tonal * 3));
        cursor += this.sps;
      }
      return { bits, cursor, quality, confidence };
    }
    preambleScore(offset) {
      let score = 0, misses = 0;
      for (let n = 2; n < PREAMBLE.length; n++) {
        const bit = this.bit(offset + n * this.sps);
        const match = bit.value === PREAMBLE[n];
        if (!match && ++misses > 4) return -Infinity;
        score += (match ? 1 : -1) * bit.contrast * Math.min(1, bit.tonal * 3);
      }
      return score;
    }
    push(chunk) {
      const joined = new Float32Array(this.buffer.length + chunk.length);
      joined.set(this.buffer);
      for (let n = 0; n < chunk.length; n++) joined[this.buffer.length + n] = this.filter(chunk[n]);
      this.buffer = joined;
      const headerSymbols = PREAMBLE.length + HEADER_BYTES * 16;
      const step = Math.max(1, Math.floor(this.sps / 4));
      let offset = 0;
      while (this.buffer.length - offset >= (headerSymbols + 1) * this.sps) {
        if (!this.pending) {
          // The opening symbols are faded in. Check for tone energy after the fade.
          const first = this.bit(offset + 2 * this.sps);
          if (first.energy < 1e-12 || first.contrast < 0.35 || first.tonal < 0.055) { offset += step; continue; }
          let best = this.preambleScore(offset), aligned = offset;
          if (best < 10) { offset += step; continue; }
          for (const shift of [-step / 2, step / 2, step]) {
            const position = Math.max(0, offset + shift);
            const score = this.preambleScore(position);
            if (score > best) { best = score; aligned = position; }
          }
          const decoded = this.read(aligned + PREAMBLE.length * this.sps, HEADER_BYTES * 16);
          const header = unprotect(decoded.bits, HEADER_BYTES) || recover(decoded.bits, decoded.confidence, HEADER_BYTES);
          if (!header || (header.bytes[0] & 0xf0) !== 0xa0) { offset += step; continue; }
          const bytes = header.bytes, view = new DataView(bytes.buffer);
          const packet = { type: bytes[0] & 15, id: view.getUint32(1), peer: view.getUint32(5),
            part: bytes[9], total: bytes[10], payload: new Uint8Array(bytes[11]) };
          if (!valid(packet, true)) { offset += step; continue; }
          const bodySymbols = Math.ceil((packet.payload.length + 2) / 4) * 64;
          this.pending = { packet, header, decoded, bodySymbols,
            samples: Math.ceil(aligned - offset + (headerSymbols + bodySymbols + 0.6) * this.sps) };
        }
        if (this.buffer.length - offset < this.pending.samples) break;
        const { packet, header, decoded, bodySymbols, samples } = this.pending;
        const data = this.read(decoded.cursor, bodySymbols);
        const length = packet.payload.length;
        const accept = body => {
          if (!body) return false;
          const candidate = { ...packet, payload: body.bytes.subarray(0, length) };
          const checked = new Uint8Array(HEADER_BYTES + length);
          checked.set(header.bytes); checked.set(candidate.payload, HEADER_BYTES);
          const crc = body.bytes[body.bytes.length - 2] * 256 + body.bytes[body.bytes.length - 1];
          if (crc16(checked) !== crc || !valid(candidate)) return false;
          this.onPacket(candidate, { corrected: header.corrected + body.corrected,
            quality: data.quality.reduce((a, b) => a + b, 0) / data.quality.length });
          return true;
        };
        const accepted = accept(unprotect(data.bits, length + 2)) ||
          accept(recover(data.bits, data.confidence, length + 2));
        if (!accepted) this.onCorrupt();
        // A bad header must not hide the next preamble behind its guessed length.
        offset += accepted ? samples - this.sps : step;
        this.pending = null;
      }
      if (offset) {
        this.buffer = this.buffer.slice(offset);
        if (this.pending) this.pending.decoded.cursor -= offset;
      }
    }
  }
  const api = { MAX_BYTES, BLOCK_BYTES, PROFILES, DATA, ACK, DELIVERED, PROBE, REPORT, CONFIG,
    alternateBand, receiveModes,
    crc16, protect, unprotect, packetBits, modulate, encodePacket: (packet, params) => modulate(packetBits(packet), params), Receiver };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.Acoustic = api;
})(typeof globalThis === "undefined" ? this : globalThis);
