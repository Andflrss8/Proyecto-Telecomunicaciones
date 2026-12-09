/* Half-duplex acoustic delivery. No network transport or delivery simulation. */
(function (root) {
  "use strict";
  const A = typeof module !== "undefined" && module.exports ? require("./acoustic.js") : root.Acoustic;
  const empty = () => new Uint8Array(0);
  class Link {
    constructor({ play, onMessage, onConfigure = () => {}, onProbe = () => {}, onError = () => {},
      randomId = () => crypto.getRandomValues(new Uint32Array(1))[0] || 1,
      setTimer = (fn, ms) => root.setTimeout(fn, ms), clearTimer = id => root.clearTimeout(id),
      random = Math.random, now = Date.now }) {
      Object.assign(this, { play, onMessage, onConfigure, onProbe, onError, randomId, setTimer, clearTimer, random, now });
      this.peer = randomId(); this.incoming = new Map(); this.controls = new Map();
      this.busy = false; this.waiter = null; this.generation = 0; this.allowProbes = false;
    }
    delay(ms) { return new Promise(resolve => this.setTimer(resolve, ms)); }
    cancel() {
      this.generation++;
      if (this.waiter) this.waiter.finish(null);
      for (const task of this.controls.values()) this.clearTimer(task.timer);
      this.controls.clear();
    }
    async exchange(packet, params, accepts, selectedPeer = 0) {
      const generation = this.generation;
      let finish;
      const response = new Promise(resolve => { finish = resolve; });
      const waiter = { packet, accepts, selectedPeer, timer: null, finish: value => {
        this.clearTimer(waiter.timer);
        if (this.waiter === waiter) this.waiter = null;
        finish(value);
      } };
      this.waiter = waiter;
      try {
        await this.play(packet, params);
        if (generation !== this.generation) return null;
        if (this.waiter === waiter) {
          // Includes response waveform duration, first-responder jitter and microphone callback latency.
          const reply = { type: A.REPORT, id: packet.id, peer: this.peer, part: packet.part,
            total: packet.total, payload: new Uint8Array([100, 0]) };
          const duration = A.packetBits(reply).length / params.baud * 1000;
          const timeout = packet.type === A.DATA && !packet.peer ? 4 * (duration + 430) + 500 : duration + 1800;
          waiter.timer = this.setTimer(() => waiter.finish(null), timeout);
        }
        return await response;
      } finally {
        if (this.waiter === waiter) waiter.finish(null);
      }
    }
    receive(packet, params, stats = { quality: 1, corrected: 0 }) {
      const key = packet.id + ":" + packet.part;
      if ([A.ACK, A.DELIVERED, A.REPORT].includes(packet.type)) {
        // Other listeners yield to the first responder; retries resolve occasional collisions.
        const control = this.controls.get(key);
        if (control && !control.targeted) {
          this.clearTimer(control.timer); this.controls.delete(key);
        }
        const w = this.waiter;
        if (w && packet.id === w.packet.id && packet.part === w.packet.part && packet.total === w.packet.total &&
            w.accepts.includes(packet.type) && (!w.selectedPeer || packet.peer === w.selectedPeer)) w.finish({ packet, stats });
        return;
      }
      if (this.busy || (packet.type >= A.PROBE && !this.allowProbes)) return;
      if (packet.type === A.PROBE || packet.type === A.CONFIG) {
        if (packet.peer && packet.peer !== this.peer) return;
        const settings = { ...params, gain: packet.payload[0] / 100 };
        this.onProbe(settings, stats);
        const reply = { ...packet, type: A.REPORT, peer: this.peer,
          payload: new Uint8Array([Math.round(Math.min(1, stats.quality) * 100), Math.min(255, stats.corrected)]) };
        this.schedule(reply, settings, !!packet.peer, () => {
          if (packet.type === A.CONFIG) this.onConfigure(settings);
        });
        return;
      }
      if (packet.type !== A.DATA) return;
      for (const [id, entry] of this.incoming) if (this.now() - entry.at > 120000) this.incoming.delete(id);
      if (!this.incoming.has(packet.id)) {
        if (this.incoming.size >= 32) this.incoming.delete(this.incoming.keys().next().value);
        this.incoming.set(packet.id, { total: packet.total, parts: new Map(), complete: false, at: this.now() });
      }
      const entry = this.incoming.get(packet.id);
      if (entry.total !== packet.total) return;
      const previous = entry.parts.get(packet.part);
      if (previous && (previous.length !== packet.payload.length || !previous.every((byte, n) => byte === packet.payload[n]))) return;
      entry.at = this.now(); entry.parts.set(packet.part, packet.payload.slice());
      if (!entry.complete && entry.parts.size === entry.total) {
        const bytes = Uint8Array.from(Array.from({ length: entry.total }, (_, part) => [...entry.parts.get(part)]).flat());
        try {
          const text = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
          entry.complete = true; this.onMessage(text);
        } catch (_) { this.incoming.delete(packet.id); return; }
      }
      // All devices can receive the broadcast; one selected listener confirms every block.
      if (packet.peer && packet.peer !== this.peer) return;
      this.schedule({ ...packet, type: entry.complete ? A.DELIVERED : A.ACK, peer: this.peer, payload: empty() }, params, !!packet.peer);
    }
    schedule(packet, params, targeted, after = () => {}) {
      const key = packet.id + ":" + packet.part;
      if (this.controls.has(key)) return;
      const generation = this.generation;
      const duration = A.packetBits(packet).length / params.baud * 1000 + 180;
      // First listeners use whole-frame slots so an earlier reply can suppress later ones.
      const jitter = targeted ? 0 : packet.type === A.REPORT ? this.random() * 700
        : Math.floor(this.random() * 4) * (duration + 250);
      const task = { targeted, timer: this.setTimer(async () => {
        this.controls.delete(key);
        if (this.busy || generation !== this.generation) return;
        try { await this.play(packet, params); if (generation === this.generation) after(); }
        catch (error) { this.onError(error); }
      }, 300 + jitter) };
      this.controls.set(key, task);
    }
    async send(text, params, progress = () => {}) {
      const bytes = new TextEncoder().encode(text);
      if (!bytes.length || bytes.length > A.MAX_BYTES) throw new Error("El mensaje admite hasta 64 bytes.");
      if (this.busy) throw new Error("Espera a que termine el envío actual.");
      this.cancel(); this.busy = true;
      const generation = this.generation, id = this.randomId(), total = Math.ceil(bytes.length / A.BLOCK_BYTES);
      let peer = 0, retries = 0, settings = params;
      try {
        for (let part = 0; part < total; part++) {
          let answer = null;
          for (let attempt = 0; attempt < 3 && !answer; attempt++) {
            if (generation !== this.generation) throw new Error("Envío interrumpido. Vuelve a intentarlo.");
            if (attempt) {
              retries++;
              if (settings.baud === 240) settings = { ...settings, baud: 120 };
              if (attempt === 2) settings = A.alternateBand(settings) || settings;
              await this.delay(200 + this.random() * 400);
            }
            if (generation !== this.generation) throw new Error("Envío interrumpido. Vuelve a intentarlo.");
            progress({ part: part + 1, total, attempt: attempt + 1, baud: settings.baud, label: settings.label });
            const packet = { type: A.DATA, id, peer, part, total,
              payload: bytes.slice(part * A.BLOCK_BYTES, (part + 1) * A.BLOCK_BYTES) };
            answer = await this.exchange(packet, settings, part === total - 1 ? [A.DELIVERED] : [A.ACK, A.DELIVERED], peer);
          }
          if (!answer) throw new Error("Sin confirmación. El mensaje pudo llegar; revisa el otro equipo antes de repetirlo.");
          peer ||= answer.packet.peer;
        }
        return { peer, retries };
      } finally { this.busy = false; }
    }
    async calibrate(candidates, progress = () => {}) {
      if (this.busy) throw new Error("Espera a que termine el envío actual.");
      this.cancel(); this.busy = true;
      const generation = this.generation, results = [];
      const probe = async (params, peer = 0) => {
        if (generation !== this.generation) throw new Error("Prueba interrumpida.");
        const packet = { type: A.PROBE, id: this.randomId(), peer, part: 0, total: 1,
          payload: new Uint8Array([Math.round(params.gain * 100)]) };
        const answer = await this.exchange(packet, params, [A.REPORT], peer);
        if (!answer) return null;
        return { peer: answer.packet.peer,
          quality: Math.min(answer.packet.payload[0], Math.round(answer.stats.quality * 100)),
          corrected: Math.max(answer.packet.payload[1], answer.stats.corrected) };
      };
      try {
        for (let part = 0; part < candidates.length; part++) {
          if (generation !== this.generation) throw new Error("Prueba interrumpida.");
          const params = candidates[part]; progress(part + 1, candidates.length);
          const first = await probe(params);
          if (first) results.push({ params, peer: first.peer, samples: [first] });
        }
        for (const [index, result] of results.entries()) {
          progress(index + 1, results.length, true);
          for (let attempt = 0; attempt < 2; attempt++) {
            const reply = await probe(result.params, result.peer);
            if (reply) result.samples.push(reply);
          }
          result.quality = Math.min(...result.samples.map(sample => sample.quality));
          result.corrected = Math.max(...result.samples.map(sample => sample.corrected));
        }
        results.sort((a, b) => b.samples.length - a.samples.length ||
          (a.corrected > 2) - (b.corrected > 2) || b.quality - a.quality ||
          a.params.gain - b.params.gain || b.params.baud - a.params.baud);
        const best = results[0];
        if (generation !== this.generation) throw new Error("Prueba interrumpida.");
        if (!best) throw new Error("No hubo respuesta. Prepara el receptor, acerca los equipos y repite. También puedes probar la banda audible.");
        if (best.samples.length < 2) throw new Error("La respuesta fue intermitente. Acerca o gira los equipos y vuelve a probar.");
        const config = { type: A.CONFIG, id: this.randomId(), peer: best.peer, part: 0, total: 1,
          payload: new Uint8Array([Math.round(best.params.gain * 100)]) };
        for (let n = 0; n < 3; n++) {
          if (generation !== this.generation) throw new Error("Prueba interrumpida.");
          if (await this.exchange(config, best.params, [A.REPORT], best.peer)) return best;
        }
        throw new Error("La prueba encontró un canal, pero no se confirmó el ajuste. Repite la prueba.");
      } finally { this.busy = false; }
    }
  }
  if (typeof module !== "undefined" && module.exports) module.exports = { Link };
  else root.AcousticLink = { Link };
})(typeof globalThis === "undefined" ? this : globalThis);
