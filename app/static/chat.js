"use strict";
const input = document.getElementById("tx-text");
const sendButton = document.getElementById("btn-send");
const listenButton = document.getElementById("btn-listen");
const band = document.getElementById("band-select");
const baud = document.getElementById("baud-select");
const level = document.getElementById("level-select");
const prepareButton = document.getElementById("btn-prepare");
const calibrateButton = document.getElementById("btn-calibrate");
const eye = document.getElementById("arcane-eye");
const textMeasure = document.createElement("canvas").getContext("2d");
let audio = null, stream = null, microphone = null, processor = null, source = null;
let receivers = [], transmitting = false, requestingMicrophone = false, calibrating = false;
let armed = false, armTimer = null, captureGeneration = 0, workletLoaded = false;
let finishPlayback = null;
const link = new AcousticLink.Link({ play: playPacket,
  onMessage: text => { addMessage(text, false); notice(); },
  onConfigure: settings => { applySettings(settings); calibrationStatus("Canal ajustado con el otro equipo. Ya puedes escribir."); },
  onProbe: () => calibrationStatus("Recibiendo pruebas del otro equipo…"),
  onError: error => notice(error.message)
});

function params() {
  return { sampleRate: audio.sampleRate, ...Acoustic.PROFILES[band.value],
    baud: Number(baud.value), gain: Number(level.value) };
}

function calibrationStatus(text) { document.getElementById("calibration-status").textContent = text; }

function candidates() {
  const profiles = band.value === "audible" ? ["audible"] : ["ultra", "high"];
  return profiles.flatMap(profile => [
    { ...Acoustic.PROFILES[profile], sampleRate: audio.sampleRate, baud: 240, gain: 0.1 },
    { ...Acoustic.PROFILES[profile], sampleRate: audio.sampleRate, baud: 240, gain: 0.22 },
    { ...Acoustic.PROFILES[profile], sampleRate: audio.sampleRate, baud: 120, gain: 0.22 }
  ]).filter(profile => Math.max(profile.f0, profile.f1) < profile.sampleRate / 2);
}

function applySettings(settings) {
  band.value = Object.keys(Acoustic.PROFILES).find(key => Acoustic.PROFILES[key].f0 === settings.f0);
  baud.value = String(settings.baud); level.value = String(settings.gain);
  updateChannel(); resetReceivers();
}

function updateChannel() {
  document.getElementById("channel-tag").textContent = band.value === "audible" ? "Audible" : "Ultrasónico";
}

function notice(text = "") {
  const element = document.getElementById("notice");
  element.textContent = text;
  element.hidden = !text;
}

function updateComposer() {
  const size = new TextEncoder().encode(input.value.trim()).length;
  const counter = document.getElementById("byte-count");
  counter.textContent = `${size} / ${Acoustic.MAX_BYTES} bytes`;
  counter.hidden = size < Acoustic.MAX_BYTES * 0.75;
  counter.classList.toggle("over-limit", size > Acoustic.MAX_BYTES);
  input.setAttribute("aria-invalid", String(size > Acoustic.MAX_BYTES));
  sendButton.disabled = transmitting || link.busy || requestingMicrophone || !size || size > Acoustic.MAX_BYTES;
  input.style.height = "48px";
  const contentHeight = input.value ? input.scrollHeight : 48;
  input.style.height = `${Math.min(110, contentHeight > 48 ? contentHeight + 2 : 48)}px`;
  input.style.overflowY = contentHeight > 108 ? "auto" : "hidden";
  updateEye();
}

function updateEye() {
  let yaw = 0, pitch = 0;
  if (input.value) {
    const style = getComputedStyle(input);
    textMeasure.font = style.font;
    const width = Math.max(1, input.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight));
    const lines = input.value.slice(0, input.selectionStart ?? input.value.length).split("\n");
    const lineWidth = textMeasure.measureText(lines[lines.length - 1]).width;
    yaw = ((lineWidth % width) / width - 0.5) * 0.4;
    pitch = 0.34 + Math.min(0.05, (lines.length - 1 + Math.floor(lineWidth / width)) * 0.0125);
  }
  // Project a tilted iris disc on a spherical eye: preserve width when looking down,
  // and shear the pupil gently with sideways rotation.
  const x = 54 * Math.sin(yaw) * Math.cos(pitch);
  const y = 54 * Math.sin(pitch);
  eye.style.setProperty("--gaze-x", `${x.toFixed(2)}px`);
  eye.style.setProperty("--gaze-y", `${y.toFixed(2)}px`);
  eye.style.setProperty("--gaze-a", Math.cos(yaw).toFixed(4));
  eye.style.setProperty("--gaze-c", (-Math.sin(yaw) * Math.sin(pitch)).toFixed(4));
  eye.style.setProperty("--gaze-d", Math.cos(pitch).toFixed(4));
}

function updateStatus() {
  const active = stream && audio?.state === "running" && !document.hidden;
  document.getElementById("listen-status").textContent = requestingMicrophone ? "Esperando permiso…"
    : transmitting ? "Emitiendo…" : active ? "Activada" : stream ? "Pausada" : "Desactivada";
  listenButton.setAttribute("aria-checked", String(Boolean(stream)));
  listenButton.setAttribute("aria-busy", String(requestingMicrophone));
  eye.classList.toggle("is-sending", transmitting);
  listenButton.disabled = requestingMicrophone || transmitting || link.busy;
  band.disabled = baud.disabled = level.disabled = transmitting || link.busy || armed;
  prepareButton.disabled = requestingMicrophone || transmitting || link.busy;
  calibrateButton.disabled = requestingMicrophone || !calibrating && (transmitting || link.busy);
  calibrateButton.textContent = calibrating ? "Detener prueba" : "Probar canal";
}

async function ensureAudio() {
  if (!audio) {
    const Context = window.AudioContext || window.webkitAudioContext;
    if (!Context) throw new Error("Este navegador no admite audio. Prueba con un navegador actualizado.");
    audio = new Context({ latencyHint: "interactive" });
    audio.onstatechange = updateStatus;
  }
  if (audio.state !== "running") await audio.resume();
}

function addMessage(text, sent) {
  document.getElementById("empty-state")?.remove();
  const message = document.createElement("article");
  message.className = "message" + (sent ? " sent" : "");
  const bubble = document.createElement("p");
  bubble.className = "bubble";
  bubble.textContent = text;
  const meta = document.createElement("p");
  meta.className = "message-meta";
  const time = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  meta.textContent = `${sent ? "Tú · emitiendo" : "Recibido por sonido"} · ${time}`;
  message.append(bubble, meta);
  const messages = document.getElementById("messages");
  messages.append(message);
  while (messages.childElementCount > 100) messages.firstElementChild.remove();
  messages.scrollTop = messages.scrollHeight;
  return { message, meta, time };
}

function resetReceivers() {
  if (!audio) return;
  const channel = params();
  const settings = armed || calibrating ? candidates().filter((p, n, all) =>
    all.findIndex(q => q.f0 === p.f0 && q.baud === p.baud) === n)
    : Acoustic.receiveModes(channel);
  receivers = settings.map(p => new Acoustic.Receiver(p, (packet, stats) =>
    link.receive(packet, { ...p, gain: Number(level.value) }, stats), () => {
    if (armed || calibrating || link.busy) return;
    notice("Se detectó una trama dañada. Esperando el reintento…");
  }));
}

function capture(samples, generation) {
  if (generation !== captureGeneration || transmitting || document.hidden) return;
  for (const receiver of receivers) receiver.push(samples);
}

function stopListening() {
  captureGeneration++;
  link.cancel(); clearTimeout(armTimer); armed = link.allowProbes = false;
  prepareButton.textContent = "Preparar receptor";
  const tracks = stream?.getTracks() || [];
  stream = null;
  tracks.forEach(track => track.stop());
  processor?.disconnect(); microphone?.disconnect();
  if (processor?.port) { processor.port.onmessage = null; processor.port.close(); }
  if (processor) processor.onaudioprocess = null;
  processor = microphone = null;
  source?.stop(); finishPlayback?.(new Error("Audio interrumpido. Vuelve a intentarlo."));
  receivers = [];
  updateStatus(); updateComposer();
}

async function startListening() {
  if (requestingMicrophone || transmitting) return false;
  if (stream) {
    try { await ensureAudio(); return true; }
    catch (error) { stopListening(); notice(error.message); return false; }
  }
  if (!navigator.mediaDevices?.getUserMedia) {
    notice("Abre la app con HTTPS para activar el micrófono.");
    return false;
  }
  requestingMicrophone = true;
  notice(); updateStatus(); updateComposer();
  const generation = ++captureGeneration;
  try {
    await ensureAudio();
    if (!stream) {
      const requested = await navigator.mediaDevices.getUserMedia({ audio: {
        echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1
      } });
      if (generation !== captureGeneration) { requested.getTracks().forEach(t => t.stop()); return false; }
      stream = requested;
      microphone = audio.createMediaStreamSource(stream);
      resetReceivers();
      if (audio.audioWorklet && window.AudioWorkletNode) {
        if (!workletLoaded) { await audio.audioWorklet.addModule("/static/microphone-worklet.js"); workletLoaded = true; }
        if (generation !== captureGeneration) return false;
        processor = new window.AudioWorkletNode(audio, "acoustic-capture");
        processor.port.onmessage = event => capture(event.data, generation);
        processor.onprocessorerror = () => { stopListening(); notice("La captura de audio se detuvo. Vuelve a activar la escucha."); };
      } else {
        // shortcut: older browsers use ScriptProcessor; prefer AudioWorklet for stable capture.
        processor = audio.createScriptProcessor(2048, 1, 1);
        processor.onaudioprocess = event => {
          event.outputBuffer.getChannelData(0).fill(0);
          capture(event.inputBuffer.getChannelData(0), generation);
        };
      }
      microphone.connect(processor); processor.connect(audio.destination);
      const settings = stream.getTracks()[0].getSettings?.() || {};
      const processing = ["echoCancellation", "noiseSuppression", "autoGainControl"].filter(key => settings[key] === true);
      document.getElementById("audio-info").textContent = processing.length
        ? "El navegador mantiene procesamiento de voz activo; puede afectar la recepción."
        : "Micrófono listo · " + Math.round(audio.sampleRate / 1000 * 10) / 10 + " kHz";
      stream.getTracks().forEach(track => track.addEventListener("ended", () => {
        stopListening(); notice("El micrófono se desconectó. Activa la escucha para volver a recibir.");
      }, { once: true }));
    }
    return true;
  } catch (error) {
    stopListening();
    const messages = {
      NotAllowedError: "Permite el micrófono en tu navegador y vuelve a activar la escucha.",
      NotFoundError: "No se encontró un micrófono en este dispositivo.",
      NotReadableError: "El micrófono está ocupado. Cierra la otra app que lo utiliza e inténtalo de nuevo."
    };
    notice(messages[error.name] || error.message || "No se pudo activar la escucha.");
    return false;
  } finally {
    requestingMicrophone = false; updateStatus(); updateComposer();
  }
}

async function playPacket(packet, settings) {
  if (transmitting || !stream || document.hidden) throw new Error("Activa la escucha y mantén abierta la app para enviar.");
  await ensureAudio();
  const samples = Acoustic.encodePacket(packet, { ...settings, sampleRate: audio.sampleRate });
  const buffer = audio.createBuffer(1, samples.length, audio.sampleRate);
  buffer.getChannelData(0).set(samples);
  const playing = audio.createBufferSource();
  playing.buffer = buffer; playing.connect(audio.destination);
  source = playing; transmitting = true;
  receivers.forEach(receiver => receiver.reset());
  updateStatus(); updateComposer();
  await new Promise((resolve, reject) => {
    let finished = false;
    const finish = error => {
      if (finished) return;
      finished = true; playing.onended = null; playing.disconnect();
      if (source === playing) source = null;
      finishPlayback = null; transmitting = false;
      receivers.forEach(receiver => receiver.reset());
      updateStatus(); updateComposer();
      error ? reject(error) : resolve();
    };
    finishPlayback = finish;
    // Give speaker echoes and queued microphone chunks time to decay before receiving.
    playing.onended = () => setTimeout(() => finish(), 180);
    try { playing.start(); } catch (error) { finish(error); }
  });
}

async function transmit(event) {
  event.preventDefault();
  if (sendButton.disabled || link.busy) return;
  const text = input.value.trim();
  if (!await startListening()) return;
  const sent = addMessage(text, true);
  input.value = ""; notice();
  const hint = document.getElementById("send-hint");
  hint.hidden = false;
  try {
    const sending = link.send(text, params(), ({ part, total, attempt, baud: speed, label }) => {
      hint.textContent = "Bloque " + part + " de " + total + (attempt > 1
        ? " · reintento " + (attempt - 1) + " · " + speed + " baudios · " + label : " · esperando respuesta");
      sent.meta.textContent = "Tú · enviando · " + sent.time;
    });
    updateStatus(); updateComposer();
    await sending;
    sent.meta.textContent = "Tú · recibido por un dispositivo · " + sent.time;
  } catch (error) {
    sent.message.classList.add("failed");
    sent.meta.textContent = "Tú · sin confirmación · " + sent.time;
    if (!input.value) input.value = text;
    notice(error.message);
  } finally { hint.hidden = true; updateStatus(); updateComposer(); }
}

async function prepareCalibration() {
  if (link.busy) return;
  if (armed) {
    clearTimeout(armTimer); armed = link.allowProbes = false;
    prepareButton.textContent = "Preparar receptor"; resetReceivers(); updateStatus();
    calibrationStatus("Prueba detenida."); return;
  }
  if (!await startListening()) return;
  armed = link.allowProbes = true;
  resetReceivers(); updateStatus();
  prepareButton.textContent = "Detener prueba";
  calibrationStatus("Listo. Pulsa «Probar canal» en el otro equipo y mantén ambos abiertos.");
  armTimer = setTimeout(() => {
    armed = link.allowProbes = false; prepareButton.textContent = "Preparar receptor";
    resetReceivers(); updateStatus();
    calibrationStatus("Terminó la escucha de pruebas. Puedes prepararla otra vez.");
  }, 150000);
}

async function calibrate() {
  if (calibrating) {
    link.cancel(); source?.stop(); finishPlayback?.(new Error("Prueba detenida."));
    return;
  }
  if (link.busy || !await startListening()) return;
  clearTimeout(armTimer); armed = link.allowProbes = false;
  prepareButton.textContent = "Preparar receptor";
  calibrating = true; resetReceivers();
  try {
    const testing = link.calibrate(candidates(), (part, total, verifying) => {
      const phase = verifying ? "Comprobando la estabilidad del canal " : "Probando canal ";
      calibrationStatus(phase + part + " de " + total + "… Mantén ambos equipos abiertos.");
    });
    updateStatus(); updateComposer();
    const best = await testing;
    applySettings(best.params);
    calibrationStatus("Canal ajustado en ambos equipos: " + best.params.label + ", " + best.params.baud +
      " baudios, nivel " + Math.round(best.params.gain * 100) + "%. " +
      best.samples.length + " de 3 pruebas respondidas. Prueba ahora un mensaje.");
  } catch (error) { calibrationStatus(error.message); }
  finally { calibrating = false; resetReceivers(); updateStatus(); updateComposer(); }
}

input.addEventListener("input", updateComposer);
input.addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    if (!sendButton.disabled) document.getElementById("message-form").requestSubmit();
  }
});
document.getElementById("message-form").addEventListener("submit", transmit);
listenButton.addEventListener("click", () => stream ? stopListening() : startListening());
for (const event of ["click", "keyup", "select"]) input.addEventListener(event, updateEye);
prepareButton.addEventListener("click", prepareCalibration);
calibrateButton.addEventListener("click", calibrate);
for (const select of [band, baud, level]) select.addEventListener("change", () => {
  updateChannel();
  try {
    resetReceivers();
    notice("Si eliges la banda audible, selecciónala también en el otro dispositivo.");
  } catch (error) {
    stopListening();
    notice(error.message);
  }
});
document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    link.cancel(); source?.stop(); finishPlayback?.(new Error("Envío interrumpido al salir de la app."));
    receivers.forEach(receiver => receiver.reset());
  }
  updateStatus(); updateComposer();
});
window.addEventListener("resize", updateComposer);
window.addEventListener("pagehide", stopListening);
updateComposer();
updateStatus();

if ("serviceWorker" in navigator && location.protocol.startsWith("http")) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}
