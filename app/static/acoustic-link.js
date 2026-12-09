/* Half-duplex acoustic delivery. No network transport or delivery simulation. */
(function (root) {
  "use strict";
  // Define el módulo del módem.
  const A = typeof module !== "undefined" && module.exports ? require("./acoustic.js") : root.Acoustic;
  // Define el valor de «empty».
  const empty = () => new Uint8Array(0);
  // Coordina envíos, confirmaciones, reintentos y calibración en un canal acústico por turnos.
  class Link {
    // Inicializa los datos que cada instancia necesita conservar entre llamadas.
    constructor({ play, onMessage, onConfigure = () => {}, onProbe = () => {}, onError = () => {},
      randomId = () => crypto.getRandomValues(new Uint32Array(1))[0] || 1,
      setTimer = (fn, ms) => root.setTimeout(fn, ms), clearTimer = id => root.clearTimeout(id),
      random = Math.random, now = Date.now }) {
      // Ejecuta assign con los datos de este paso.
      Object.assign(this, { play, onMessage, onConfigure, onProbe, onError, randomId, setTimer, clearTimer, random, now });
      // Actualiza el identificador del receptor que confirma para el siguiente paso.
      this.peer = randomId(); this.incoming = new Map(); this.controls = new Map();
      // Actualiza el valor de «busy» para el siguiente paso.
      this.busy = false; this.waiter = null; this.generation = 0; this.allowProbes = false;
    }
    // Define delay, operación utilizada por el flujo de este módulo.
    delay(ms) { return new Promise(resolve => this.setTimer(resolve, ms)); }
    // Invalida la operación activa y libera sus esperas y respuestas programadas.
    cancel() {
      // Actualiza la versión de la operación para descartar eventos tardíos para el siguiente paso.
      this.generation++;
      // Evalúa this.waiter para decidir si entra en esta rama.
      if (this.waiter) this.waiter.finish(null);
      // Recorre el valor de «values» y procesa cada valor.
      for (const task of this.controls.values()) this.clearTimer(task.timer);
      // Elimina la información que ya no debe conservarse.
      this.controls.clear();
    }
    // Emite una trama y espera una respuesta que coincida con el mensaje, bloque y receptor adecuados.
    async exchange(packet, params, accepts, selectedPeer = 0) {
      // Define la versión de la operación para descartar eventos tardíos.
      const generation = this.generation;
      // Inicializa el valor de «finish».
      let finish;
      // Define la respuesta de la operación.
      const response = new Promise(resolve => { finish = resolve; });
      // Define la espera de la respuesta acústica.
      const waiter = { packet, accepts, selectedPeer, timer: null, finish: value => {
        // Ejecuta clearTimer con los datos de este paso.
        this.clearTimer(waiter.timer);
        // Evalúa this.waiter === waiter para decidir si entra en esta rama.
        if (this.waiter === waiter) this.waiter = null;
        // Ejecuta finish con los datos de este paso.
        finish(value);
      } };
      // Registra la espera antes de emitir para poder recibir una respuesta aunque llegue pronto.
      this.waiter = waiter;
      // Ejecuta el paso que puede fallar y prepara su manejo o limpieza.
      try {
        // Ejecuta play con los datos de este paso.
        await this.play(packet, params);
        // Interrumpe esta ruta si la condición indica que no debe continuar.
        if (generation !== this.generation) return null;
        // Evalúa this.waiter === waiter para decidir si entra en esta rama.
        if (this.waiter === waiter) {
          // Includes response waveform duration, first-responder jitter and microphone callback latency.
          const reply = { type: A.REPORT, id: packet.id, peer: this.peer, part: packet.part,
            // Incluye la cantidad de bloques en este objeto.
            total: packet.total, payload: new Uint8Array([100, 0]) };
          // Define el valor de «duration».
          const duration = A.packetBits(reply).length / params.baud * 1000;
          // Da tiempo adicional para que los posibles receptores contesten en turnos distintos.
          const timeout = packet.type === A.DATA && !packet.peer ? 4 * (duration + 430) + 500 : duration + 1800;
          // Actualiza el valor de «timer» para el siguiente paso.
          waiter.timer = this.setTimer(() => waiter.finish(null), timeout);
        }
        // Devuelve el resultado a quien llamó esta operación.
        return await response;
      } finally {
        // Evalúa this.waiter === waiter para decidir si entra en esta rama.
        if (this.waiter === waiter) waiter.finish(null);
      }
    }
    // Resuelve confirmaciones pendientes, atiende la calibración o arma el mensaje recibido.
    receive(packet, params, stats = { quality: 1, corrected: 0 }) {
      // Identifica un bloque por el mensaje al que pertenece y su posición dentro de él.
      const key = packet.id + ":" + packet.part;
      // Evalúa [A.ACK, A.DELIVERED, A.REPORT].includes(packet.type) para decidir si entra en esta rama.
      if ([A.ACK, A.DELIVERED, A.REPORT].includes(packet.type)) {
        // Other listeners yield to the first responder; retries resolve occasional collisions.
        const control = this.controls.get(key);
        // Evalúa control && !control.targeted para decidir si entra en esta rama.
        if (control && !control.targeted) {
          // Ejecuta clearTimer con los datos de este paso.
          this.clearTimer(control.timer); this.controls.delete(key);
        }
        // Define el valor de «w» a partir de waiter.
        const w = this.waiter;
        // Evalúa w && packet.id === w.packet.id && packet.part === w.packet.part && packet.total === w.packet.to para decidir si entra en esta rama.
        if (w && packet.id === w.packet.id && packet.part === w.packet.part && packet.total === w.packet.total &&
            w.accepts.includes(packet.type) && (!w.selectedPeer || packet.peer === w.selectedPeer)) w.finish({ packet, stats });
        // Devuelve el resultado a quien llamó esta operación.
        return;
      }
      // Evita responder a otra transmisión mientras este equipo opera y exige preparación para las pruebas.
      if (this.busy || (packet.type >= A.PROBE && !this.allowProbes)) return;
      // Evalúa packet.type === A.PROBE || packet.type === A.CONFIG para decidir si entra en esta rama.
      if (packet.type === A.PROBE || packet.type === A.CONFIG) {
        // Interrumpe esta ruta si la condición indica que no debe continuar.
        if (packet.peer && packet.peer !== this.peer) return;
        // Toma el nivel de la prueba para que el regreso también mida esa intensidad.
        const settings = { ...params, gain: packet.payload[0] / 100 };
        // Ejecuta onProbe con los datos de este paso.
        this.onProbe(settings, stats);
        // Define la trama de respuesta.
        const reply = { ...packet, type: A.REPORT, peer: this.peer,
          // Incluye los bytes del contenido en este objeto.
          payload: new Uint8Array([Math.round(Math.min(1, stats.quality) * 100), Math.min(255, stats.corrected)]) };
        // Ejecuta schedule con los datos de este paso.
        this.schedule(reply, settings, !!packet.peer, () => {
          // Evalúa packet.type === A.CONFIG para decidir si entra en esta rama.
          if (packet.type === A.CONFIG) this.onConfigure(settings);
        });
        // Devuelve el resultado a quien llamó esta operación.
        return;
      }
      // Interrumpe esta ruta si la condición indica que no debe continuar.
      if (packet.type !== A.DATA) return;
      // Recorre el valor de «incoming» y procesa cada valor.
      for (const [id, entry] of this.incoming) if (this.now() - entry.at > 120000) this.incoming.delete(id);
      // Evalúa !this.incoming.has(packet.id) para decidir si entra en esta rama.
      if (!this.incoming.has(packet.id)) {
        // Evalúa this.incoming.size >= 32 para decidir si entra en esta rama.
        if (this.incoming.size >= 32) this.incoming.delete(this.incoming.keys().next().value);
        // Incorpora el dato calculado al conjunto en uso.
        this.incoming.set(packet.id, { total: packet.total, parts: new Map(), complete: false, at: this.now() });
      }
      // Define el valor de «entry» a partir de get.
      const entry = this.incoming.get(packet.id);
      // Interrumpe esta ruta si la condición indica que no debe continuar.
      if (entry.total !== packet.total) return;
      // Define el valor de «previous» a partir de get.
      const previous = entry.parts.get(packet.part);
      // Interrumpe esta ruta si la condición indica que no debe continuar.
      if (previous && (previous.length !== packet.payload.length || !previous.every((byte, n) => byte === packet.payload[n]))) return;
      // Actualiza el valor de «at» para el siguiente paso.
      entry.at = this.now(); entry.parts.set(packet.part, packet.payload.slice());
      // Evalúa !entry.complete && entry.parts.size === entry.total para decidir si entra en esta rama.
      if (!entry.complete && entry.parts.size === entry.total) {
        // Une los fragmentos en orden antes de convertirlos en texto UTF-8.
        const bytes = Uint8Array.from(Array.from({ length: entry.total }, (_, part) => [...entry.parts.get(part)]).flat());
        // Ejecuta el paso que puede fallar y prepara su manejo o limpieza.
        try {
          // Define el contenido de texto.
          const text = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
          // Actualiza el valor de «complete» para el siguiente paso.
          entry.complete = true; this.onMessage(text);
        } catch (_) { this.incoming.delete(packet.id); return; }
      }
      // All devices can receive the broadcast; one selected listener confirms every block.
      if (packet.peer && packet.peer !== this.peer) return;
      // Ejecuta schedule con los datos de este paso.
      this.schedule({ ...packet, type: entry.complete ? A.DELIVERED : A.ACK, peer: this.peer, payload: empty() }, params, !!packet.peer);
    }
    // Pospone la respuesta acústica para dejar que termine el envío y reducir el riesgo de colisiones.
    schedule(packet, params, targeted, after = () => {}) {
      // Identifica un bloque por el mensaje al que pertenece y su posición dentro de él.
      const key = packet.id + ":" + packet.part;
      // Interrumpe esta ruta si la condición indica que no debe continuar.
      if (this.controls.has(key)) return;
      // Define la versión de la operación para descartar eventos tardíos.
      const generation = this.generation;
      // Define el valor de «duration».
      const duration = A.packetBits(packet).length / params.baud * 1000 + 180;
      // First listeners use whole-frame slots so an earlier reply can suppress later ones.
      const jitter = targeted ? 0 : packet.type === A.REPORT ? this.random() * 700
        : Math.floor(this.random() * 4) * (duration + 250);
      // Define el valor de «task».
      const task = { targeted, timer: this.setTimer(async () => {
        // Elimina la información que ya no debe conservarse.
        this.controls.delete(key);
        // Interrumpe esta ruta si la condición indica que no debe continuar.
        if (this.busy || generation !== this.generation) return;
        // Ejecuta el paso que puede fallar y prepara su manejo o limpieza.
        try { await this.play(packet, params); if (generation === this.generation) after(); }
        // Atiende el error generado por el bloque anterior.
        catch (error) { this.onError(error); }
      }, 300 + jitter) };
      // Incorpora el dato calculado al conjunto en uso.
      this.controls.set(key, task);
    }
    // Fragmenta un mensaje UTF-8 y confirma cada bloque antes de continuar con el siguiente.
    async send(text, params, progress = () => {}) {
      // Define los bytes del texto o la trama.
      const bytes = new TextEncoder().encode(text);
      // Rechaza mensajes vacíos o superiores al tamaño máximo del protocolo.
      if (!bytes.length || bytes.length > A.MAX_BYTES) throw new Error("El mensaje admite hasta 64 bytes.");
      // Rechaza esta operación cuando la entrada o el estado no cumple la condición.
      if (this.busy) throw new Error("Espera a que termine el envío actual.");
      // Ejecuta cancel con los datos de este paso.
      this.cancel(); this.busy = true;
      // Define la versión de la operación para descartar eventos tardíos.
      const generation = this.generation, id = this.randomId(), total = Math.ceil(bytes.length / A.BLOCK_BYTES);
      // Inicializa el identificador del receptor que confirma.
      let peer = 0, retries = 0, settings = params;
      // Ejecuta el paso que puede fallar y prepara su manejo o limpieza.
      try {
        // Mantiene un único bloque pendiente hasta recibir su confirmación.
        for (let part = 0; part < total; part++) {
          // Inicializa el valor de «answer».
          let answer = null;
          // Permite un primer intento y hasta dos reintentos por bloque.
          for (let attempt = 0; attempt < 3 && !answer; attempt++) {
            // Rechaza esta operación cuando la entrada o el estado no cumple la condición.
            if (generation !== this.generation) throw new Error("Envío interrumpido. Vuelve a intentarlo.");
            // Evalúa attempt para decidir si entra en esta rama.
            if (attempt) {
              // Actualiza la cantidad de intentos adicionales para el siguiente paso.
              retries++;
              // Si el primer intento falla, duplica la duración de símbolo para facilitar su detección.
              if (settings.baud === 240) settings = { ...settings, baud: 120 };
              // Si la segunda emisión también falla, prueba la otra banda alta admitida.
              if (attempt === 2) settings = A.alternateBand(settings) || settings;
              // Añade una espera aleatoria para evitar que los mismos dispositivos vuelvan a emitir a la vez.
              await this.delay(200 + this.random() * 400);
            }
            // Rechaza esta operación cuando la entrada o el estado no cumple la condición.
            if (generation !== this.generation) throw new Error("Envío interrumpido. Vuelve a intentarlo.");
            // Ejecuta progress con los datos de este paso.
            progress({ part: part + 1, total, attempt: attempt + 1, baud: settings.baud, label: settings.label });
            // Define la trama con sus campos de control.
            const packet = { type: A.DATA, id, peer, part, total,
              // Incluye los bytes del contenido en este objeto.
              payload: bytes.slice(part * A.BLOCK_BYTES, (part + 1) * A.BLOCK_BYTES) };
            // En el último bloque exige confirmación de que se pudo reconstruir el mensaje completo.
            answer = await this.exchange(packet, settings, part === total - 1 ? [A.DELIVERED] : [A.ACK, A.DELIVERED], peer);
          }
          // Rechaza esta operación cuando la entrada o el estado no cumple la condición.
          if (!answer) throw new Error("Sin confirmación. El mensaje pudo llegar; revisa el otro equipo antes de repetirlo.");
          // Conserva el receptor que respondió primero para que siga confirmando los bloques restantes.
          peer ||= answer.packet.peer;
        }
        // Devuelve el resultado a quien llamó esta operación.
        return { peer, retries };
      } finally { this.busy = false; }
    }
    // Prueba combinaciones en ambos sentidos, evalúa su constancia y confirma el perfil elegido.
    async calibrate(candidates, progress = () => {}) {
      // Rechaza esta operación cuando la entrada o el estado no cumple la condición.
      if (this.busy) throw new Error("Espera a que termine el envío actual.");
      // Ejecuta cancel con los datos de este paso.
      this.cancel(); this.busy = true;
      // Define la versión de la operación para descartar eventos tardíos.
      const generation = this.generation, results = [];
      // Realiza un viaje de ida y vuelta y conserva la peor calidad observada de los dos sentidos.
      const probe = async (params, peer = 0) => {
        // Rechaza esta operación cuando la entrada o el estado no cumple la condición.
        if (generation !== this.generation) throw new Error("Prueba interrumpida.");
        // Define la trama con sus campos de control.
        const packet = { type: A.PROBE, id: this.randomId(), peer, part: 0, total: 1,
          // Incluye los bytes del contenido en este objeto.
          payload: new Uint8Array([Math.round(params.gain * 100)]) };
        // Define el valor de «answer».
        const answer = await this.exchange(packet, params, [A.REPORT], peer);
        // Interrumpe esta ruta si la condición indica que no debe continuar.
        if (!answer) return null;
        // Devuelve el resultado a quien llamó esta operación.
        return { peer: answer.packet.peer,
          // Incluye la métrica de calidad de recepción en este objeto.
          quality: Math.min(answer.packet.payload[0], Math.round(answer.stats.quality * 100)),
          // Incluye la cantidad de bits reparados en este objeto.
          corrected: Math.max(answer.packet.payload[1], answer.stats.corrected) };
      };
      // Ejecuta el paso que puede fallar y prepara su manejo o limpieza.
      try {
        // Procesa los elementos mientras se cumpla part < candidates.length.
        for (let part = 0; part < candidates.length; part++) {
          // Rechaza esta operación cuando la entrada o el estado no cumple la condición.
          if (generation !== this.generation) throw new Error("Prueba interrumpida.");
          // Define los parámetros del canal.
          const params = candidates[part]; progress(part + 1, candidates.length);
          // Define la primera observación útil.
          const first = await probe(params);
          // Evalúa first para decidir si entra en esta rama.
          if (first) results.push({ params, peer: first.peer, samples: [first] });
        }
        // Comprueba dos veces más cada combinación que respondió, con el mismo receptor.
        for (const [index, result] of results.entries()) {
          // Ejecuta progress con los datos de este paso.
          progress(index + 1, results.length, true);
          // Procesa los elementos mientras se cumpla attempt < 2.
          for (let attempt = 0; attempt < 2; attempt++) {
            // Define la trama de respuesta.
            const reply = await probe(result.params, result.peer);
            // Evalúa reply para decidir si entra en esta rama.
            if (reply) result.samples.push(reply);
          }
          // Actualiza la métrica de calidad de recepción para el siguiente paso.
          result.quality = Math.min(...result.samples.map(sample => sample.quality));
          // Actualiza la cantidad de bits reparados para el siguiente paso.
          result.corrected = Math.max(...result.samples.map(sample => sample.corrected));
        }
        // Ordena por respuestas correctas, errores observados, calidad, nivel y velocidad.
        results.sort((a, b) => b.samples.length - a.samples.length ||
          (a.corrected > 2) - (b.corrected > 2) || b.quality - a.quality ||
          a.params.gain - b.params.gain || b.params.baud - a.params.baud);
        // Define el valor de «best».
        const best = results[0];
        // Rechaza esta operación cuando la entrada o el estado no cumple la condición.
        if (generation !== this.generation) throw new Error("Prueba interrumpida.");
        // Rechaza esta operación cuando la entrada o el estado no cumple la condición.
        if (!best) throw new Error("No hubo respuesta. Prepara el receptor, acerca los equipos y repite. También puedes probar la banda audible.");
        // Descarta un perfil que solo funcionó una vez.
        if (best.samples.length < 2) throw new Error("La respuesta fue intermitente. Acerca o gira los equipos y vuelve a probar.");
        // Define el valor de «config».
        const config = { type: A.CONFIG, id: this.randomId(), peer: best.peer, part: 0, total: 1,
          // Incluye los bytes del contenido en este objeto.
          payload: new Uint8Array([Math.round(best.params.gain * 100)]) };
        // Procesa los elementos mientras se cumpla n < 3.
        for (let n = 0; n < 3; n++) {
          // Rechaza esta operación cuando la entrada o el estado no cumple la condición.
          if (generation !== this.generation) throw new Error("Prueba interrumpida.");
          // Interrumpe esta ruta si la condición indica que no debe continuar.
          if (await this.exchange(config, best.params, [A.REPORT], best.peer)) return best;
        }
        // Propaga un error para detener esta operación de forma explícita.
        throw new Error("La prueba encontró un canal, pero no se confirmó el ajuste. Repite la prueba.");
      } finally { this.busy = false; }
    }
  }
  // Evalúa typeof module !== "undefined" && module.exports para decidir si entra en esta rama.
  if (typeof module !== "undefined" && module.exports) module.exports = { Link };
  else root.AcousticLink = { Link };
})(typeof globalThis === "undefined" ? this : globalThis);
