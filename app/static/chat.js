"use strict";
// Localiza en la página el control "tx-text".
const input = document.getElementById("tx-text");
// Localiza en la página el control "btn-send".
const sendButton = document.getElementById("btn-send");
// Localiza en la página el control "btn-listen".
const listenButton = document.getElementById("btn-listen");
// Localiza en la página el control "band-select".
const band = document.getElementById("band-select");
// Localiza en la página el control "baud-select".
const baud = document.getElementById("baud-select");
// Localiza en la página el control "level-select".
const level = document.getElementById("level-select");
// Localiza en la página el control "btn-prepare".
const prepareButton = document.getElementById("btn-prepare");
// Localiza en la página el control "btn-calibrate".
const calibrateButton = document.getElementById("btn-calibrate");
// Localiza en la página el control "arcane-eye".
const eye = document.getElementById("arcane-eye");
// Define el valor de «textMeasure» a partir de getContext.
const textMeasure = document.createElement("canvas").getContext("2d");
// Inicializa el contexto Web Audio.
let audio = null, stream = null, microphone = null, processor = null, source = null;
// Inicializa los detectores de señal activos.
let receivers = [], transmitting = false, requestingMicrophone = false, calibrating = false;
// Inicializa el estado de preparación del receptor.
let armed = false, armTimer = null, captureGeneration = 0, workletLoaded = false;
// Inicializa el valor de «finishPlayback».
let finishPlayback = null;
// Define el valor de «link».
const link = new AcousticLink.Link({ play: playPacket,
  // Incluye el valor de «onMessage» en este objeto.
  onMessage: text => { addMessage(text, false); notice(); },
  // Incluye el valor de «onConfigure» en este objeto.
  onConfigure: settings => { applySettings(settings); calibrationStatus("Canal ajustado con el otro equipo. Ya puedes escribir."); },
  // Incluye el valor de «onProbe» en este objeto.
  onProbe: () => calibrationStatus("Recibiendo pruebas del otro equipo…"),
  // Incluye el valor de «onError» en este objeto.
  onError: error => notice(error.message)
});

// Traduce los valores de Ajustes a frecuencias, ritmo y nivel de audio reales.
function params() {
  // Devuelve el resultado a quien llamó esta operación.
  return { sampleRate: audio.sampleRate, ...Acoustic.PROFILES[band.value],
    // Incluye los símbolos por segundo en este objeto.
    baud: Number(baud.value), gain: Number(level.value) };
}

// Define calibrationStatus, operación utilizada por el flujo de este módulo.
function calibrationStatus(text) { document.getElementById("calibration-status").textContent = text; }

// Enumera perfiles de calibración que el contexto de audio puede representar.
function candidates() {
  // Define el valor de «profiles».
  const profiles = band.value === "audible" ? ["audible"] : ["ultra", "high"];
  // Devuelve el valor de «filter» a quien llamó esta operación.
  return profiles.flatMap(profile => [
    { ...Acoustic.PROFILES[profile], sampleRate: audio.sampleRate, baud: 240, gain: 0.1 },
    { ...Acoustic.PROFILES[profile], sampleRate: audio.sampleRate, baud: 240, gain: 0.22 },
    { ...Acoustic.PROFILES[profile], sampleRate: audio.sampleRate, baud: 120, gain: 0.22 }
  ]).filter(profile => Math.max(profile.f0, profile.f1) < profile.sampleRate / 2);
}

// Refleja el perfil confirmado en Ajustes y reinicia los detectores.
function applySettings(settings) {
  // Actualiza el valor calculado para el siguiente paso.
  band.value = Object.keys(Acoustic.PROFILES).find(key => Acoustic.PROFILES[key].f0 === settings.f0);
  // Actualiza el valor calculado para el siguiente paso.
  baud.value = String(settings.baud); level.value = String(settings.gain);
  // Ejecuta updateChannel con los datos de este paso.
  updateChannel(); resetReceivers();
}

// Indica visualmente la familia de frecuencias seleccionada para enviar.
function updateChannel() {
  // Actualiza el valor de «textContent» para el siguiente paso.
  document.getElementById("channel-tag").textContent = band.value === "audible" ? "Audible" : "Ultrasónico";
}

// Muestra u oculta el aviso de la conversación según haya un mensaje de estado.
function notice(text = "") {
  // Localiza en la página el control "notice".
  const element = document.getElementById("notice");
  // Actualiza el valor de «textContent» para el siguiente paso.
  element.textContent = text;
  // Actualiza el valor de «hidden» para el siguiente paso.
  element.hidden = !text;
}

// Actualiza el límite de bytes, la altura del campo y la disponibilidad del botón Enviar.
function updateComposer() {
  // Define el valor de «size» a partir de length.
  const size = new TextEncoder().encode(input.value.trim()).length;
  // Localiza en la página el control "byte-count".
  const counter = document.getElementById("byte-count");
  // Actualiza el valor de «textContent» para el siguiente paso.
  counter.textContent = `${size} / ${Acoustic.MAX_BYTES} bytes`;
  // Actualiza el valor de «hidden» para el siguiente paso.
  counter.hidden = size < Acoustic.MAX_BYTES * 0.75;
  // Ejecuta toggle con los datos de este paso.
  counter.classList.toggle("over-limit", size > Acoustic.MAX_BYTES);
  // Actualiza el atributo «aria-invalid» del elemento.
  input.setAttribute("aria-invalid", String(size > Acoustic.MAX_BYTES));
  // Actualiza el valor de «disabled» para el siguiente paso.
  sendButton.disabled = transmitting || link.busy || requestingMicrophone || !size || size > Acoustic.MAX_BYTES;
  // Actualiza el valor de «height» para el siguiente paso.
  input.style.height = "48px";
  // Define el valor de «contentHeight».
  const contentHeight = input.value ? input.scrollHeight : 48;
  // Actualiza el valor de «height» para el siguiente paso.
  input.style.height = `${Math.min(110, contentHeight > 48 ? contentHeight + 2 : 48)}px`;
  // Actualiza el valor de «overflowY» para el siguiente paso.
  input.style.overflowY = contentHeight > 108 ? "auto" : "hidden";
  // Ejecuta updateEye con los datos de este paso.
  updateEye();
}

// Proyecta el iris según la posición del cursor y las líneas ocupadas.
function updateEye() {
  // Inicializa el valor de «yaw».
  let yaw = 0, pitch = 0;
  // Evalúa input.value para decidir si entra en esta rama.
  if (input.value) {
    // Define el valor de «style» a partir de getComputedStyle.
    const style = getComputedStyle(input);
    // Actualiza el valor de «font» para el siguiente paso.
    textMeasure.font = style.font;
    // Define el valor de «width» a partir de max.
    const width = Math.max(1, input.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight));
    // Define el valor de «lines» a partir de split.
    const lines = input.value.slice(0, input.selectionStart ?? input.value.length).split("\n");
    // Define el valor de «lineWidth» a partir de width.
    const lineWidth = textMeasure.measureText(lines[lines.length - 1]).width;
    // Actualiza el valor de «yaw» para el siguiente paso.
    yaw = ((lineWidth % width) / width - 0.5) * 0.4;
    // Actualiza el valor de «pitch» para el siguiente paso.
    pitch = 0.34 + Math.min(0.05, (lines.length - 1 + Math.floor(lineWidth / width)) * 0.0125);
  }
  // Project a tilted iris disc on a spherical eye: preserve width when looking down,
  // and shear the pupil gently with sideways rotation.
  const x = 54 * Math.sin(yaw) * Math.cos(pitch);
  // Define el valor de «y».
  const y = 54 * Math.sin(pitch);
  // Ejecuta setProperty con los datos de este paso.
  eye.style.setProperty("--gaze-x", `${x.toFixed(2)}px`);
  // Ejecuta setProperty con los datos de este paso.
  eye.style.setProperty("--gaze-y", `${y.toFixed(2)}px`);
  // Ejecuta setProperty con los datos de este paso.
  eye.style.setProperty("--gaze-a", Math.cos(yaw).toFixed(4));
  // Ejecuta setProperty con los datos de este paso.
  eye.style.setProperty("--gaze-c", (-Math.sin(yaw) * Math.sin(pitch)).toFixed(4));
  // Ejecuta setProperty con los datos de este paso.
  eye.style.setProperty("--gaze-d", Math.cos(pitch).toFixed(4));
}

// Sincroniza el interruptor, el estado accesible y la animación con el estado del audio.
function updateStatus() {
  // Define el valor de «active».
  const active = stream && audio?.state === "running" && !document.hidden;
  // Actualiza el valor de «textContent» para el siguiente paso.
  document.getElementById("listen-status").textContent = requestingMicrophone ? "Esperando permiso…"
    : transmitting ? "Emitiendo…" : active ? "Activada" : stream ? "Pausada" : "Desactivada";
  // Actualiza el atributo «aria-checked» del elemento.
  listenButton.setAttribute("aria-checked", String(Boolean(stream)));
  // Actualiza el atributo «aria-busy» del elemento.
  listenButton.setAttribute("aria-busy", String(requestingMicrophone));
  // Ejecuta toggle con los datos de este paso.
  eye.classList.toggle("is-sending", transmitting);
  // Actualiza el valor de «disabled» para el siguiente paso.
  listenButton.disabled = requestingMicrophone || transmitting || link.busy;
  // Actualiza el valor de «disabled» para el siguiente paso.
  band.disabled = baud.disabled = level.disabled = transmitting || link.busy || armed;
  // Actualiza el valor de «disabled» para el siguiente paso.
  prepareButton.disabled = requestingMicrophone || transmitting || link.busy;
  // Actualiza el valor de «disabled» para el siguiente paso.
  calibrateButton.disabled = requestingMicrophone || !calibrating && (transmitting || link.busy);
  // Actualiza el valor de «textContent» para el siguiente paso.
  calibrateButton.textContent = calibrating ? "Detener prueba" : "Probar canal";
}

// Crea o reanuda el contexto de audio antes de usar la bocina o el micrófono.
async function ensureAudio() {
  // Evalúa !audio para decidir si entra en esta rama.
  if (!audio) {
    // Define el valor de «Context».
    const Context = window.AudioContext || window.webkitAudioContext;
    // Rechaza esta operación cuando la entrada o el estado no cumple la condición.
    if (!Context) throw new Error("Este navegador no admite audio. Prueba con un navegador actualizado.");
    // Actualiza el contexto Web Audio para el siguiente paso.
    audio = new Context({ latencyHint: "interactive" });
    // Actualiza el valor de «onstatechange» para el siguiente paso.
    audio.onstatechange = updateStatus;
  }
  // Evalúa audio.state !== "running" para decidir si entra en esta rama.
  if (audio.state !== "running") await audio.resume();
}

// Crea una burbuja de historial con texto, hora y estado de entrega.
function addMessage(text, sent) {
  // Ejecuta remove con los datos de este paso.
  document.getElementById("empty-state")?.remove();
  // Define el valor de «message» a partir de createElement.
  const message = document.createElement("article");
  // Actualiza el valor de «className» para el siguiente paso.
  message.className = "message" + (sent ? " sent" : "");
  // Define el valor de «bubble» a partir de createElement.
  const bubble = document.createElement("p");
  // Actualiza el valor de «className» para el siguiente paso.
  bubble.className = "bubble";
  // Actualiza el valor de «textContent» para el siguiente paso.
  bubble.textContent = text;
  // Define el estado y la hora de la burbuja.
  const meta = document.createElement("p");
  // Actualiza el valor de «className» para el siguiente paso.
  meta.className = "message-meta";
  // Define el valor de «time» a partir de toLocaleTimeString.
  const time = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  // Actualiza el valor de «textContent» para el siguiente paso.
  meta.textContent = `${sent ? "Tú · emitiendo" : "Recibido por sonido"} · ${time}`;
  // Inserta el elemento preparado en la interfaz.
  message.append(bubble, meta);
  // Localiza en la página el control "messages".
  const messages = document.getElementById("messages");
  // Inserta el elemento preparado en la interfaz.
  messages.append(message);
  // Procesa los elementos mientras se cumpla messages.childElementCount > 100.
  while (messages.childElementCount > 100) messages.firstElementChild.remove();
  // Actualiza el valor de «scrollTop» para el siguiente paso.
  messages.scrollTop = messages.scrollHeight;
  // Devuelve el resultado a quien llamó esta operación.
  return { message, meta, time };
}

// Recrea los decodificadores con las bandas y ritmos que se deben escuchar en este momento.
function resetReceivers() {
  // Interrumpe esta ruta si la condición indica que no debe continuar.
  if (!audio) return;
  // Define el valor de «channel» a partir de params.
  const channel = params();
  // Escucha todos los perfiles durante las pruebas y las variantes compatibles en el uso normal.
  const settings = armed || calibrating ? candidates().filter((p, n, all) =>
    all.findIndex(q => q.f0 === p.f0 && q.baud === p.baud) === n)
    : Acoustic.receiveModes(channel);
  // Actualiza los detectores de señal activos para el siguiente paso.
  receivers = settings.map(p => new Acoustic.Receiver(p, (packet, stats) =>
    link.receive(packet, { ...p, gain: Number(level.value) }, stats), () => {
    // Interrumpe esta ruta si la condición indica que no debe continuar.
    if (armed || calibrating || link.busy) return;
    // Ejecuta notice con los datos de este paso.
    notice("Se detectó una trama dañada. Esperando el reintento…");
  }));
}

// Entrega PCM a los receptores solo mientras la captura siga activa y la app pueda escuchar.
function capture(samples, generation) {
  // Ignora una captura antigua, el eco de nuestra propia emisión y los eventos de una pestaña oculta.
  if (generation !== captureGeneration || transmitting || document.hidden) return;
  // Recorre los detectores de señal activos y procesa cada valor.
  for (const receiver of receivers) receiver.push(samples);
}

// Libera el micrófono, desconecta los nodos y cancela operaciones activas.
function stopListening() {
  // Actualiza el valor de «captureGeneration» para el siguiente paso.
  captureGeneration++;
  // Ejecuta cancel con los datos de este paso.
  link.cancel(); clearTimeout(armTimer); armed = link.allowProbes = false;
  // Actualiza el valor de «textContent» para el siguiente paso.
  prepareButton.textContent = "Preparar receptor";
  // Define el valor de «tracks».
  const tracks = stream?.getTracks() || [];
  // Actualiza el flujo de audio del micrófono para el siguiente paso.
  stream = null;
  // Ejecuta forEach con los datos de este paso.
  tracks.forEach(track => track.stop());
  // Desconecta el nodo de audio para liberar sus conexiones.
  processor?.disconnect(); microphone?.disconnect();
  // Evalúa processor?.port para decidir si entra en esta rama.
  if (processor?.port) { processor.port.onmessage = null; processor.port.close(); }
  // Evalúa processor para decidir si entra en esta rama.
  if (processor) processor.onaudioprocess = null;
  // Actualiza el nodo que recibe muestras de audio para el siguiente paso.
  processor = microphone = null;
  // Ejecuta stop con los datos de este paso.
  source?.stop(); finishPlayback?.(new Error("Audio interrumpido. Vuelve a intentarlo."));
  // Actualiza los detectores de señal activos para el siguiente paso.
  receivers = [];
  // Ejecuta updateStatus con los datos de este paso.
  updateStatus(); updateComposer();
}

// Solicita el micrófono y conecta su audio a la captura y al decodificador.
async function startListening() {
  // Interrumpe esta ruta si la condición indica que no debe continuar.
  if (requestingMicrophone || transmitting) return false;
  // Evalúa stream para decidir si entra en esta rama.
  if (stream) {
    // Ejecuta el paso que puede fallar y prepara su manejo o limpieza.
    try { await ensureAudio(); return true; }
    // Atiende el error generado por el bloque anterior.
    catch (error) { stopListening(); notice(error.message); return false; }
  }
  // Evalúa !navigator.mediaDevices?.getUserMedia para decidir si entra en esta rama.
  if (!navigator.mediaDevices?.getUserMedia) {
    // Ejecuta notice con los datos de este paso.
    notice("Abre la app con HTTPS para activar el micrófono.");
    // Devuelve el resultado a quien llamó esta operación.
    return false;
  }
  // Actualiza el valor de «requestingMicrophone» para el siguiente paso.
  requestingMicrophone = true;
  // Ejecuta notice con los datos de este paso.
  notice(); updateStatus(); updateComposer();
  // Define la versión de la operación para descartar eventos tardíos.
  const generation = ++captureGeneration;
  // Ejecuta el paso que puede fallar y prepara su manejo o limpieza.
  try {
    // Ejecuta ensureAudio con los datos de este paso.
    await ensureAudio();
    // Evalúa !stream para decidir si entra en esta rama.
    if (!stream) {
      // Define el valor de «requested».
      const requested = await navigator.mediaDevices.getUserMedia({ audio: {
        // Incluye el valor de «echoCancellation» en este objeto.
        echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1
      } });
      // Evalúa generation !== captureGeneration para decidir si entra en esta rama.
      if (generation !== captureGeneration) { requested.getTracks().forEach(t => t.stop()); return false; }
      // Actualiza el flujo de audio del micrófono para el siguiente paso.
      stream = requested;
      // Actualiza el valor de «microphone» para el siguiente paso.
      microphone = audio.createMediaStreamSource(stream);
      // Ejecuta resetReceivers con los datos de este paso.
      resetReceivers();
      // Usa la captura del hilo de audio si el navegador admite AudioWorklet.
      if (audio.audioWorklet && window.AudioWorkletNode) {
        // Evalúa !workletLoaded para decidir si entra en esta rama.
        if (!workletLoaded) { await audio.audioWorklet.addModule("/static/microphone-worklet.js"); workletLoaded = true; }
        // Interrumpe esta ruta si la condición indica que no debe continuar.
        if (generation !== captureGeneration) return false;
        // Actualiza el nodo que recibe muestras de audio para el siguiente paso.
        processor = new window.AudioWorkletNode(audio, "acoustic-capture");
        // Actualiza el valor de «onmessage» para el siguiente paso.
        processor.port.onmessage = event => capture(event.data, generation);
        // Actualiza el valor de «onprocessorerror» para el siguiente paso.
        processor.onprocessorerror = () => { stopListening(); notice("La captura de audio se detuvo. Vuelve a activar la escucha."); };
      } else {
        // shortcut: older browsers use ScriptProcessor; prefer AudioWorklet for stable capture.
        processor = audio.createScriptProcessor(2048, 1, 1);
        // Actualiza el valor de «onaudioprocess» para el siguiente paso.
        processor.onaudioprocess = event => {
          // Ejecuta fill con los datos de este paso.
          event.outputBuffer.getChannelData(0).fill(0);
          // Ejecuta capture con los datos de este paso.
          capture(event.inputBuffer.getChannelData(0), generation);
        };
      }
      // Encadena este nodo con el siguiente para que fluya el audio.
      microphone.connect(processor); processor.connect(audio.destination);
      // Define los parámetros de emisión o recepción.
      const settings = stream.getTracks()[0].getSettings?.() || {};
      // Define el valor de «processing» a partir de filter.
      const processing = ["echoCancellation", "noiseSuppression", "autoGainControl"].filter(key => settings[key] === true);
      // Actualiza el valor de «textContent» para el siguiente paso.
      document.getElementById("audio-info").textContent = processing.length
        ? "El navegador mantiene procesamiento de voz activo; puede afectar la recepción."
        : "Micrófono listo · " + Math.round(audio.sampleRate / 1000 * 10) / 10 + " kHz";
      // Ejecuta forEach con los datos de este paso.
      stream.getTracks().forEach(track => track.addEventListener("ended", () => {
        // Ejecuta stopListening con los datos de este paso.
        stopListening(); notice("El micrófono se desconectó. Activa la escucha para volver a recibir.");
      }, { once: true }));
    }
    // Devuelve el resultado a quien llamó esta operación.
    return true;
  } catch (error) {
    // Ejecuta stopListening con los datos de este paso.
    stopListening();
    // Define el valor de «messages».
    const messages = {
      // Incluye el valor de «NotAllowedError» en este objeto.
      NotAllowedError: "Permite el micrófono en tu navegador y vuelve a activar la escucha.",
      // Incluye el valor de «NotFoundError» en este objeto.
      NotFoundError: "No se encontró un micrófono en este dispositivo.",
      // Incluye el valor de «NotReadableError» en este objeto.
      NotReadableError: "El micrófono está ocupado. Cierra la otra app que lo utiliza e inténtalo de nuevo."
    };
    // Ejecuta notice con los datos de este paso.
    notice(messages[error.name] || error.message || "No se pudo activar la escucha.");
    // Devuelve el resultado a quien llamó esta operación.
    return false;
  } finally {
    // Actualiza el valor de «requestingMicrophone» para el siguiente paso.
    requestingMicrophone = false; updateStatus(); updateComposer();
  }
}

// Reproduce la onda del paquete y espera a que decaiga el eco para retomar la escucha.
async function playPacket(packet, settings) {
  // Rechaza esta operación cuando la entrada o el estado no cumple la condición.
  if (transmitting || !stream || document.hidden) throw new Error("Activa la escucha y mantén abierta la app para enviar.");
  // Ejecuta ensureAudio con los datos de este paso.
  await ensureAudio();
  // Convierte la trama a muestras según la frecuencia de muestreo real del equipo.
  const samples = Acoustic.encodePacket(packet, { ...settings, sampleRate: audio.sampleRate });
  // Define el búfer de muestras.
  const buffer = audio.createBuffer(1, samples.length, audio.sampleRate);
  // Incorpora el dato calculado al conjunto en uso.
  buffer.getChannelData(0).set(samples);
  // Define el valor de «playing» a partir de createBufferSource.
  const playing = audio.createBufferSource();
  // Actualiza el búfer de muestras para el siguiente paso.
  playing.buffer = buffer; playing.connect(audio.destination);
  // Actualiza la fuente de reproducción para el siguiente paso.
  source = playing; transmitting = true;
  // Ejecuta forEach con los datos de este paso.
  receivers.forEach(receiver => receiver.reset());
  // Ejecuta updateStatus con los datos de este paso.
  updateStatus(); updateComposer();
  await new Promise((resolve, reject) => {
    // Inicializa el valor de «finished».
    let finished = false;
    // Define el valor de «finish».
    const finish = error => {
      // Interrumpe esta ruta si la condición indica que no debe continuar.
      if (finished) return;
      // Actualiza el valor de «finished» para el siguiente paso.
      finished = true; playing.onended = null; playing.disconnect();
      // Evalúa source === playing para decidir si entra en esta rama.
      if (source === playing) source = null;
      // Actualiza el valor de «finishPlayback» para el siguiente paso.
      finishPlayback = null; transmitting = false;
      // Ejecuta forEach con los datos de este paso.
      receivers.forEach(receiver => receiver.reset());
      // Ejecuta updateStatus con los datos de este paso.
      updateStatus(); updateComposer();
      error ? reject(error) : resolve();
    };
    // Actualiza el valor de «finishPlayback» para el siguiente paso.
    finishPlayback = finish;
    // Give speaker echoes and queued microphone chunks time to decay before receiving.
    playing.onended = () => setTimeout(() => finish(), 180);
    // Ejecuta el paso que puede fallar y prepara su manejo o limpieza.
    try { playing.start(); } catch (error) { finish(error); }
  });
}

// Lee el borrador y actualiza la conversación según la confirmación acústica.
async function transmit(event) {
  // Ejecuta preventDefault con los datos de este paso.
  event.preventDefault();
  // Interrumpe esta ruta si la condición indica que no debe continuar.
  if (sendButton.disabled || link.busy) return;
  // Define el contenido de texto.
  const text = input.value.trim();
  // Antes de enviar prepara el micrófono para poder escuchar la confirmación.
  if (!await startListening()) return;
  // Define el valor de «sent» a partir de addMessage.
  const sent = addMessage(text, true);
  // Actualiza el valor calculado para el siguiente paso.
  input.value = ""; notice();
  // Localiza en la página el control "send-hint".
  const hint = document.getElementById("send-hint");
  // Actualiza el valor de «hidden» para el siguiente paso.
  hint.hidden = false;
  // Ejecuta el paso que puede fallar y prepara su manejo o limpieza.
  try {
    // Define el valor de «sending» a partir de send.
    const sending = link.send(text, params(), ({ part, total, attempt, baud: speed, label }) => {
      // Actualiza el valor de «textContent» para el siguiente paso.
      hint.textContent = "Bloque " + part + " de " + total + (attempt > 1
        ? " · reintento " + (attempt - 1) + " · " + speed + " baudios · " + label : " · esperando respuesta");
      // Actualiza el valor de «textContent» para el siguiente paso.
      sent.meta.textContent = "Tú · enviando · " + sent.time;
    });
    // Ejecuta updateStatus con los datos de este paso.
    updateStatus(); updateComposer();
    // Espera una confirmación acústica del mensaje completo antes de marcarlo como recibido.
    await sending;
    // Actualiza el valor de «textContent» para el siguiente paso.
    sent.meta.textContent = "Tú · recibido por un dispositivo · " + sent.time;
  } catch (error) {
    // Incorpora el dato calculado al conjunto en uso.
    sent.message.classList.add("failed");
    // Actualiza el valor de «textContent» para el siguiente paso.
    sent.meta.textContent = "Tú · sin confirmación · " + sent.time;
    // Recupera el borrador fallido si el usuario aún no escribió otro.
    if (!input.value) input.value = text;
    // Ejecuta notice con los datos de este paso.
    notice(error.message);
  } finally { hint.hidden = true; updateStatus(); updateComposer(); }
}

// Abre temporalmente la escucha de pruebas en el dispositivo receptor.
async function prepareCalibration() {
  // Interrumpe esta ruta si la condición indica que no debe continuar.
  if (link.busy) return;
  // Evalúa armed para decidir si entra en esta rama.
  if (armed) {
    // Ejecuta clearTimeout con los datos de este paso.
    clearTimeout(armTimer); armed = link.allowProbes = false;
    // Actualiza el valor de «textContent» para el siguiente paso.
    prepareButton.textContent = "Preparar receptor"; resetReceivers(); updateStatus();
    // Ejecuta calibrationStatus con los datos de este paso.
    calibrationStatus("Prueba detenida."); return;
  }
  // Antes de enviar prepara el micrófono para poder escuchar la confirmación.
  if (!await startListening()) return;
  // Actualiza el estado de preparación del receptor para el siguiente paso.
  armed = link.allowProbes = true;
  // Ejecuta resetReceivers con los datos de este paso.
  resetReceivers(); updateStatus();
  // Actualiza el valor de «textContent» para el siguiente paso.
  prepareButton.textContent = "Detener prueba";
  // Ejecuta calibrationStatus con los datos de este paso.
  calibrationStatus("Listo. Pulsa «Probar canal» en el otro equipo y mantén ambos abiertos.");
  // Actualiza el valor de «armTimer» para el siguiente paso.
  armTimer = setTimeout(() => {
    // Actualiza el estado de preparación del receptor para el siguiente paso.
    armed = link.allowProbes = false; prepareButton.textContent = "Preparar receptor";
    // Ejecuta resetReceivers con los datos de este paso.
    resetReceivers(); updateStatus();
    // Ejecuta calibrationStatus con los datos de este paso.
    calibrationStatus("Terminó la escucha de pruebas. Puedes prepararla otra vez.");
  }, 150000);
}

// Prueba combinaciones en ambos sentidos, evalúa su constancia y confirma el perfil elegido.
async function calibrate() {
  // Evalúa calibrating para decidir si entra en esta rama.
  if (calibrating) {
    // Ejecuta cancel con los datos de este paso.
    link.cancel(); source?.stop(); finishPlayback?.(new Error("Prueba detenida."));
    // Devuelve el resultado a quien llamó esta operación.
    return;
  }
  // Interrumpe esta ruta si la condición indica que no debe continuar.
  if (link.busy || !await startListening()) return;
  // Ejecuta clearTimeout con los datos de este paso.
  clearTimeout(armTimer); armed = link.allowProbes = false;
  // Actualiza el valor de «textContent» para el siguiente paso.
  prepareButton.textContent = "Preparar receptor";
  // Actualiza el estado de la calibración para el siguiente paso.
  calibrating = true; resetReceivers();
  // Ejecuta el paso que puede fallar y prepara su manejo o limpieza.
  try {
    // Define el valor de «testing» a partir de calibrate.
    const testing = link.calibrate(candidates(), (part, total, verifying) => {
      // Define la fase de la onda.
      const phase = verifying ? "Comprobando la estabilidad del canal " : "Probando canal ";
      // Ejecuta calibrationStatus con los datos de este paso.
      calibrationStatus(phase + part + " de " + total + "… Mantén ambos equipos abiertos.");
    });
    // Ejecuta updateStatus con los datos de este paso.
    updateStatus(); updateComposer();
    // Define el valor de «best».
    const best = await testing;
    // Ejecuta applySettings con los datos de este paso.
    applySettings(best.params);
    // Ejecuta calibrationStatus con los datos de este paso.
    calibrationStatus("Canal ajustado en ambos equipos: " + best.params.label + ", " + best.params.baud +
      " baudios, nivel " + Math.round(best.params.gain * 100) + "%. " +
      best.samples.length + " de 3 pruebas respondidas. Prueba ahora un mensaje.");
  } catch (error) { calibrationStatus(error.message); }
  finally { calibrating = false; resetReceivers(); updateStatus(); updateComposer(); }
}

// Registra la reacción a «input» en el navegador.
input.addEventListener("input", updateComposer);
// Registra la reacción a «keydown» en el navegador.
input.addEventListener("keydown", event => {
  // Evalúa event.key === "Enter" && !event.shiftKey && !event.isComposing para decidir si entra en esta rama.
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    // Ejecuta preventDefault con los datos de este paso.
    event.preventDefault();
    // Evalúa !sendButton.disabled para decidir si entra en esta rama.
    if (!sendButton.disabled) document.getElementById("message-form").requestSubmit();
  }
});
// Registra la reacción a «submit» en el navegador.
document.getElementById("message-form").addEventListener("submit", transmit);
// Registra la reacción a «click» en el navegador.
listenButton.addEventListener("click", () => stream ? stopListening() : startListening());
// Recorre el resultado y procesa cada valor.
for (const event of ["click", "keyup", "select"]) input.addEventListener(event, updateEye);
// Registra la reacción a «click» en el navegador.
prepareButton.addEventListener("click", prepareCalibration);
// Registra la reacción a «click» en el navegador.
calibrateButton.addEventListener("click", calibrate);
// Recorre el resultado y procesa cada valor.
for (const select of [band, baud, level]) select.addEventListener("change", () => {
  // Ejecuta updateChannel con los datos de este paso.
  updateChannel();
  // Ejecuta el paso que puede fallar y prepara su manejo o limpieza.
  try {
    // Ejecuta resetReceivers con los datos de este paso.
    resetReceivers();
    // Ejecuta notice con los datos de este paso.
    notice("Si eliges la banda audible, selecciónala también en el otro dispositivo.");
  } catch (error) {
    // Ejecuta stopListening con los datos de este paso.
    stopListening();
    // Ejecuta notice con los datos de este paso.
    notice(error.message);
  }
});
// Registra la reacción a «visibilitychange» en el navegador.
document.addEventListener("visibilitychange", () => {
  // Evalúa document.hidden para decidir si entra en esta rama.
  if (document.hidden) {
    // Ejecuta cancel con los datos de este paso.
    link.cancel(); source?.stop(); finishPlayback?.(new Error("Envío interrumpido al salir de la app."));
    // Ejecuta forEach con los datos de este paso.
    receivers.forEach(receiver => receiver.reset());
  }
  // Ejecuta updateStatus con los datos de este paso.
  updateStatus(); updateComposer();
});
// Registra la reacción a «resize» en el navegador.
window.addEventListener("resize", updateComposer);
// Registra la reacción a «pagehide» en el navegador.
window.addEventListener("pagehide", stopListening);
// Ejecuta updateComposer con los datos de este paso.
updateComposer();
// Ejecuta updateStatus con los datos de este paso.
updateStatus();

// Evalúa "serviceWorker" in navigator && location.protocol.startsWith("http") para decidir si entra en esta rama.
if ("serviceWorker" in navigator && location.protocol.startsWith("http")) {
  // Ejecuta catch con los datos de este paso.
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}
