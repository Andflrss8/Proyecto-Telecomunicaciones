// app/static/app.js — Lógica de control, osciloscopio Canvas y puente móvil Web Audio API

// Define el valor de «AMBER».
const AMBER = "#FFB000";
// Define el valor de «TEAL».
const TEAL = "#3DD6C6";
// Define el valor de «RED».
const RED = "#D8553B";
// Define el valor de «GRID».
const GRID = "#2A241E";
// Define el valor de «TEXT».
const TEXT = "#EDE6D6";

// Inicializa el valor de «currentRole».
let currentRole = "emisor";
// Inicializa el valor de «mobileWs».
let mobileWs = null;
// Inicializa el valor de «audioCtx».
let audioCtx = null;

// Define showAlert, operación utilizada por el flujo de este módulo.
function showAlert(msg) {
  // Localiza en la página el control "alert-box".
  const box = document.getElementById("alert-box");
  // Evalúa !msg para decidir si entra en esta rama.
  if (!msg) {
    // Actualiza el valor de «display» para el siguiente paso.
    box.style.display = "none";
    // Actualiza el valor de «textContent» para el siguiente paso.
    box.textContent = "";
    // Devuelve el resultado a quien llamó esta operación.
    return;
  }
  // Actualiza el valor de «display» para el siguiente paso.
  box.style.display = "block";
  // Actualiza el valor de «textContent» para el siguiente paso.
  box.textContent = msg;
}

// Define setLed, operación utilizada por el flujo de este módulo.
function setLed(id, cls) {
  // Localiza en la página el control id.
  const el = document.getElementById(id);
  // Actualiza el valor de «className» para el siguiente paso.
  el.className = "led" + (cls ? " " + cls : "");
}

// Construye el objeto de configuración del laboratorio anterior a partir de los controles.
function readConfigFromUI() {
  // Devuelve el resultado a quien llamó esta operación.
  return {
    // Incluye el valor de «role» en este objeto.
    role: currentRole,
    // Incluye el valor de «transmission_direction» en este objeto.
    transmission_direction: document.getElementById("cfg-direction").value,
    // Incluye el valor de «transmission_mode» en este objeto.
    transmission_mode: document.getElementById("cfg-mode").value,
    // Incluye el valor de «sync_mode» en este objeto.
    sync_mode: document.getElementById("cfg-sync").value,
    // Incluye el valor de «error_detection» en este objeto.
    error_detection: document.getElementById("cfg-det").value,
    // Incluye el valor de «error_correction» en este objeto.
    error_correction: document.getElementById("cfg-corr").value,
    // Incluye el valor de «window_size» en este objeto.
    window_size: parseInt(document.getElementById("cfg-window").value, 10) || 1,
    // Incluye el valor de «audible_mode» en este objeto.
    audible_mode: document.getElementById("cfg-audible").value === "true",
    // Incluye el valor de «baud_rate» en este objeto.
    baud_rate: parseFloat(document.getElementById("cfg-baud").value) || 0,
    // Incluye el valor de «freq_0» en este objeto.
    freq_0: parseFloat(document.getElementById("cfg-f0").value) || 0,
    // Incluye el valor de «freq_1» en este objeto.
    freq_1: parseFloat(document.getElementById("cfg-f1").value) || 0,
    // Incluye el valor de «amplitude» en este objeto.
    amplitude: parseFloat(document.getElementById("cfg-amp").value) || 0,
    // Incluye el valor de «frame_payload_size» en este objeto.
    frame_payload_size: parseInt(document.getElementById("cfg-plen").value, 10) || 1,
    // Incluye el valor de «timeout_s» en este objeto.
    timeout_s: parseFloat(document.getElementById("cfg-timeout").value) || 1,
    // Incluye el valor de «max_retries» en este objeto.
    max_retries: parseInt(document.getElementById("cfg-retries").value, 10) || 0,
    // Incluye el valor de «perturbations» en este objeto.
    perturbations: {
      // Incluye el valor de «enabled» en este objeto.
      enabled: document.getElementById("p-enabled").checked,
      // Incluye el valor de «gaussian_noise» en este objeto.
      gaussian_noise: document.getElementById("p-gauss").checked,
      // Incluye el valor de «snr_db» en este objeto.
      snr_db: parseFloat(document.getElementById("p-snr").value) || 20,
      // Incluye el valor de «attenuation_db» en este objeto.
      attenuation_db: parseFloat(document.getElementById("p-att").value) || 0,
      // Incluye el valor de «clipping_threshold» en este objeto.
      clipping_threshold: parseFloat(document.getElementById("p-clip").value) || 1.0,
      // Incluye el valor de «frame_loss_prob» en este objeto.
      frame_loss_prob: parseFloat(document.getElementById("p-loss").value) || 0,
      // Incluye el valor de «bit_corruption_prob» en este objeto.
      bit_corruption_prob: parseFloat(document.getElementById("p-ber").value) || 0,
      // Incluye el valor de «clock_drift_ppm» en este objeto.
      clock_drift_ppm: parseFloat(document.getElementById("p-drift").value) || 0,
      // Incluye el valor de «echo_enabled» en este objeto.
      echo_enabled: document.getElementById("p-echo").checked,
    },
  };
}

// Copia los parámetros devueltos por FastAPI a los campos del laboratorio anterior.
function writeConfigToUI(cfg) {
  // Actualiza el valor de «currentRole» para el siguiente paso.
  currentRole = cfg.role || "emisor";
  // Actualiza el valor de «textContent» para el siguiente paso.
  document.getElementById("role-label").textContent = "ROL: " + currentRole.toUpperCase();
  // Actualiza el valor calculado para el siguiente paso.
  document.getElementById("cfg-direction").value = cfg.transmission_direction;
  // Actualiza el valor calculado para el siguiente paso.
  document.getElementById("cfg-mode").value = cfg.transmission_mode;
  // Actualiza el valor calculado para el siguiente paso.
  document.getElementById("cfg-sync").value = cfg.sync_mode;
  // Actualiza el valor calculado para el siguiente paso.
  document.getElementById("cfg-det").value = cfg.error_detection;
  // Actualiza el valor calculado para el siguiente paso.
  document.getElementById("cfg-corr").value = cfg.error_correction;
  // Actualiza el valor calculado para el siguiente paso.
  document.getElementById("cfg-window").value = cfg.window_size;
  // Actualiza el valor calculado para el siguiente paso.
  document.getElementById("cfg-audible").value = String(cfg.audible_mode);
  // Actualiza el valor calculado para el siguiente paso.
  document.getElementById("cfg-baud").value = cfg.baud_rate;
  // Actualiza el valor calculado para el siguiente paso.
  document.getElementById("cfg-f0").value = cfg.freq_0;
  // Actualiza el valor calculado para el siguiente paso.
  document.getElementById("cfg-f1").value = cfg.freq_1;
  // Actualiza el valor calculado para el siguiente paso.
  document.getElementById("cfg-amp").value = cfg.amplitude;
  // Actualiza el valor calculado para el siguiente paso.
  document.getElementById("cfg-plen").value = cfg.frame_payload_size;
  // Actualiza el valor calculado para el siguiente paso.
  document.getElementById("cfg-timeout").value = cfg.timeout_s;
  // Actualiza el valor calculado para el siguiente paso.
  document.getElementById("cfg-retries").value = cfg.max_retries;

  // Define el valor de «p».
  const p = cfg.perturbations || {};
  // Actualiza el valor de «checked» para el siguiente paso.
  document.getElementById("p-enabled").checked = !!p.enabled;
  // Actualiza el valor de «checked» para el siguiente paso.
  document.getElementById("p-gauss").checked = !!p.gaussian_noise;
  // Actualiza el valor calculado para el siguiente paso.
  document.getElementById("p-snr").value = p.snr_db ?? 20;
  // Actualiza el valor calculado para el siguiente paso.
  document.getElementById("p-att").value = p.attenuation_db ?? 0;
  // Actualiza el valor calculado para el siguiente paso.
  document.getElementById("p-clip").value = p.clipping_threshold ?? 1.0;
  // Actualiza el valor calculado para el siguiente paso.
  document.getElementById("p-loss").value = p.frame_loss_prob ?? 0;
  // Actualiza el valor calculado para el siguiente paso.
  document.getElementById("p-ber").value = p.bit_corruption_prob ?? 0;
  // Actualiza el valor calculado para el siguiente paso.
  document.getElementById("p-drift").value = p.clock_drift_ppm ?? 0;
  // Actualiza el valor de «checked» para el siguiente paso.
  document.getElementById("p-echo").checked = !!p.echo_enabled;
}

// Envía la configuración a FastAPI y muestra los errores de validación del servidor.
async function syncConfig() {
  // Ejecuta showAlert con los datos de este paso.
  showAlert("");
  // Define los bytes del contenido.
  const payload = readConfigFromUI();
  // Define el valor de «res».
  const res = await fetch("/api/config", {
    // Incluye el valor de «method» en este objeto.
    method: "POST",
    // Incluye el valor de «headers» en este objeto.
    headers: { "Content-Type": "application/json" },
    // Incluye el contenido protegido en este objeto.
    body: JSON.stringify(payload),
  });
  // Define el valor de «data».
  const data = await res.json();
  // Evalúa !res.ok para decidir si entra en esta rama.
  if (!res.ok) {
    // Ejecuta showAlert con los datos de este paso.
    showAlert(data.detail || "Error de validación en parámetros.");
    // Ejecuta setLed con los datos de este paso.
    setLed("led-err", "on-red");
    // Devuelve el resultado a quien llamó esta operación.
    return false;
  }
  // Ejecuta setLed con los datos de este paso.
  setLed("led-err", "");
  // Ejecuta writeConfigToUI con los datos de este paso.
  writeConfigToUI(data.config);
  // Devuelve el resultado a quien llamó esta operación.
  return true;
}

// Solicita una simulación al backend original y dibuja sus resultados.
async function startTransmission(overrideText) {
  // Define el valor de «ok».
  const ok = await syncConfig();
  // Interrumpe esta ruta si la condición indica que no debe continuar.
  if (!ok) return;

  // Define el contenido de texto.
  const text = overrideText !== undefined ? overrideText : document.getElementById("msg-input").value;
  // Define el valor de «backend» a partir de value.
  const backend = document.getElementById("backend-select").value;
  // Ejecuta setLed con los datos de este paso.
  setLed("led-tx", "on-amber");

  // Ejecuta el paso que puede fallar y prepara su manejo o limpieza.
  try {
    // Define el valor de «res».
    const res = await fetch("/api/transmit", {
      // Incluye el valor de «method» en este objeto.
      method: "POST",
      // Incluye el valor de «headers» en este objeto.
      headers: { "Content-Type": "application/json" },
      // Incluye el contenido protegido en este objeto.
      body: JSON.stringify({ text, backend }),
    });
    // Define el valor de «data».
    const data = await res.json();
    // Evalúa !res.ok para decidir si entra en esta rama.
    if (!res.ok) {
      // Ejecuta showAlert con los datos de este paso.
      showAlert(data.detail || "Error en transmisión.");
      // Ejecuta setLed con los datos de este paso.
      setLed("led-err", "on-red");
      // Devuelve el resultado a quien llamó esta operación.
      return;
    }
    // Ejecuta renderResult con los datos de este paso.
    renderResult(data);
  } catch (err) {
    // Ejecuta showAlert con los datos de este paso.
    showAlert("Error de conexión con el servidor Python.");
  } finally {
    // Ejecuta setLed con los datos de este paso.
    setLed("led-tx", "");
  }
}

// Prepara la cuadrícula de referencia para las gráficas del osciloscopio.
function drawGrid(ctx, w, h) {
  // Actualiza el valor de «fillStyle» para el siguiente paso.
  ctx.fillStyle = "#0F0D0B";
  // Ejecuta fillRect con los datos de este paso.
  ctx.fillRect(0, 0, w, h);
  // Actualiza el valor de «strokeStyle» para el siguiente paso.
  ctx.strokeStyle = GRID;
  // Actualiza el valor de «lineWidth» para el siguiente paso.
  ctx.lineWidth = 1;
  // Procesa los elementos mientras se cumpla x < w.
  for (let x = 0; x < w; x += 40) {
    // Ejecuta beginPath con los datos de este paso.
    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke();
  }
  // Procesa los elementos mientras se cumpla y < h.
  for (let y = 0; y < h; y += 30) {
    // Ejecuta beginPath con los datos de este paso.
    ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke();
  }
}

// Representa en el mismo lienzo las muestras emitidas y recibidas.
function drawWaveform(tx, rx) {
  // Localiza en la página el control "cv-wave".
  const cv = document.getElementById("cv-wave");
  // Define el valor de «ctx» a partir de getContext.
  const ctx = cv.getContext("2d");
  // Ejecuta drawGrid con los datos de este paso.
  drawGrid(ctx, cv.width, cv.height);

  // Define el valor de «plot».
  const plot = (arr, color) => {
    // Interrumpe esta ruta si la condición indica que no debe continuar.
    if (!arr || arr.length === 0) return;
    // Actualiza el valor de «strokeStyle» para el siguiente paso.
    ctx.strokeStyle = color;
    // Actualiza el valor de «lineWidth» para el siguiente paso.
    ctx.lineWidth = 1.3;
    // Ejecuta beginPath con los datos de este paso.
    ctx.beginPath();
    // Procesa los elementos mientras se cumpla i < arr.length.
    for (let i = 0; i < arr.length; i++) {
      // Define el valor de «x».
      const x = (i / Math.max(1, arr.length - 1)) * cv.width;
      // Define el valor de «y».
      const y = cv.height / 2 - arr[i] * (cv.height * 0.42);
      // Evalúa i === 0 para decidir si entra en esta rama.
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    // Ejecuta stroke con los datos de este paso.
    ctx.stroke();
  };
  // Ejecuta plot con los datos de este paso.
  plot(tx, AMBER);
  // Ejecuta plot con los datos de este paso.
  plot(rx, TEAL);
}

// Representa amplitud en decibelios frente a frecuencia.
function drawFFT(freqs, mags) {
  // Localiza en la página el control "cv-fft".
  const cv = document.getElementById("cv-fft");
  // Define el valor de «ctx» a partir de getContext.
  const ctx = cv.getContext("2d");
  // Ejecuta drawGrid con los datos de este paso.
  drawGrid(ctx, cv.width, cv.height);
  // Interrumpe esta ruta si la condición indica que no debe continuar.
  if (!freqs || freqs.length === 0) return;

  // Define el valor de «maxF».
  const maxF = freqs[freqs.length - 1] || 24000;
  // Actualiza el valor de «strokeStyle» para el siguiente paso.
  ctx.strokeStyle = AMBER;
  // Actualiza el valor de «lineWidth» para el siguiente paso.
  ctx.lineWidth = 1.4;
  // Ejecuta beginPath con los datos de este paso.
  ctx.beginPath();
  // Procesa los elementos mientras se cumpla i < freqs.length.
  for (let i = 0; i < freqs.length; i++) {
    // Define el valor de «x».
    const x = (freqs[i] / maxF) * cv.width;
    // Define el valor de «norm» a partir de max.
    const norm = Math.max(0, Math.min(1, (mags[i] + 90) / 90));
    // Define el valor de «y».
    const y = cv.height - norm * (cv.height - 14) - 6;
    // Evalúa i === 0 para decidir si entra en esta rama.
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  }
  // Ejecuta stroke con los datos de este paso.
  ctx.stroke();
}

// Coloca los eventos de datos, confirmación y reintento en una secuencia visible.
function drawARQTimeline(events) {
  // Localiza en la página el control "cv-arq".
  const cv = document.getElementById("cv-arq");
  // Define el valor de «ctx» a partir de getContext.
  const ctx = cv.getContext("2d");
  // Ejecuta drawGrid con los datos de este paso.
  drawGrid(ctx, cv.width, cv.height);
  // Interrumpe esta ruta si la condición indica que no debe continuar.
  if (!events || events.length === 0) return;

  // Define el valor de «slice».
  const slice = events.slice(0, 10);
  // Define el valor de «rowH».
  const rowH = (cv.height - 20) / Math.max(1, slice.length);
  // Actualiza el valor de «font» para el siguiente paso.
  ctx.font = "10px IBM Plex Mono";

  // Ejecuta forEach con los datos de este paso.
  slice.forEach((ev, idx) => {
    // Define el valor de «y».
    const y = 14 + idx * rowH;
    // Define el valor de «isTx».
    const isTx = ev.direction === "TX->RX";
    // Define el valor de «x1».
    const x1 = isTx ? 40 : cv.width - 40;
    // Define el valor de «x2».
    const x2 = isTx ? cv.width - 40 : 40;
    // Define el valor de «color».
    const color = (ev.status === "OK" || ev.status === "ACK") ? TEAL : (ev.status === "LOST" || ev.status === "TIMEOUT" || ev.status === "ERR") ? RED : AMBER;

    // Actualiza el valor de «strokeStyle» para el siguiente paso.
    ctx.strokeStyle = color;
    // Ejecuta beginPath con los datos de este paso.
    ctx.beginPath(); ctx.moveTo(x1, y); ctx.lineTo(x2, y + 6); ctx.stroke();
    // Actualiza el valor de «fillStyle» para el siguiente paso.
    ctx.fillStyle = color;
    // Ejecuta fillText con los datos de este paso.
    ctx.fillText(`${ev.label} [${ev.status}]`, 80, y + 3);
  });
}

// Traza la tasa de errores por nivel de ruido o la respuesta de calibración.
function drawBerChart(data, isCalib = false) {
  // Localiza en la página el control "cv-ber".
  const cv = document.getElementById("cv-ber");
  // Define el valor de «ctx» a partir de getContext.
  const ctx = cv.getContext("2d");
  // Ejecuta drawGrid con los datos de este paso.
  drawGrid(ctx, cv.width, cv.height);

  // Evalúa isCalib && data.responses para decidir si entra en esta rama.
  if (isCalib && data.responses) {
    // Define el valor de «resps» a partir de responses.
    const resps = data.responses;
    // Actualiza el valor de «strokeStyle» para el siguiente paso.
    ctx.strokeStyle = TEAL;
    // Actualiza el valor de «lineWidth» para el siguiente paso.
    ctx.lineWidth = 1.6;
    // Ejecuta beginPath con los datos de este paso.
    ctx.beginPath();
    // Ejecuta forEach con los datos de este paso.
    resps.forEach((r, idx) => {
      // Define el valor de «x».
      const x = (idx / Math.max(1, resps.length - 1)) * (cv.width - 30) + 15;
      // Define el valor de «norm» a partir de max.
      const norm = Math.max(0, Math.min(1, (r.response_db + 70) / 70));
      // Define el valor de «y».
      const y = cv.height - norm * (cv.height - 24) - 10;
      // Evalúa idx === 0 para decidir si entra en esta rama.
      if (idx === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
    // Ejecuta stroke con los datos de este paso.
    ctx.stroke();
    // Actualiza el valor de «fillStyle» para el siguiente paso.
    ctx.fillStyle = AMBER;
    // Actualiza el valor de «font» para el siguiente paso.
    ctx.font = "11px IBM Plex Mono";
    // Ejecuta fillText con los datos de este paso.
    ctx.fillText(data.note || "", 12, 16);
    // Devuelve el resultado a quien llamó esta operación.
    return;
  }

  // Interrumpe esta ruta si la condición indica que no debe continuar.
  if (!data.series) return;
  // Define el valor de «colors».
  const colors = [RED, TEAL, AMBER];
  // Inicializa el valor de «cIdx».
  let cIdx = 0;
  // Recorre el valor de «entries» y procesa cada valor.
  for (const [label, pts] of Object.entries(data.series)) {
    // Actualiza el valor de «strokeStyle» para el siguiente paso.
    ctx.strokeStyle = colors[cIdx % colors.length];
    // Actualiza el valor de «lineWidth» para el siguiente paso.
    ctx.lineWidth = 1.6;
    // Ejecuta beginPath con los datos de este paso.
    ctx.beginPath();
    // Ejecuta forEach con los datos de este paso.
    pts.forEach((p, idx) => {
      // Define el valor de «x».
      const x = (idx / Math.max(1, pts.length - 1)) * (cv.width - 40) + 20;
      // Define el valor de «y».
      const y = cv.height - Math.min(1, p.ber * 2) * (cv.height - 30) - 12;
      // Evalúa idx === 0 para decidir si entra en esta rama.
      if (idx === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
    // Ejecuta stroke con los datos de este paso.
    ctx.stroke();
    // Actualiza el valor de «fillStyle» para el siguiente paso.
    ctx.fillStyle = colors[cIdx % colors.length];
    // Actualiza el valor de «font» para el siguiente paso.
    ctx.font = "10px IBM Plex Mono";
    // Ejecuta fillText con los datos de este paso.
    ctx.fillText(label, 14, 14 + cIdx * 13);
    // Actualiza el valor de «cIdx» para el siguiente paso.
    cIdx++;
  }
}

// Actualiza las gráficas, métricas, tablas y registro de una transmisión simulada.
function renderResult(data) {
  // Actualiza el valor de «textContent» para el siguiente paso.
  document.getElementById("rx-text").textContent = data.received_text || "—";
  // Actualiza el valor de «textContent» para el siguiente paso.
  document.getElementById("rx-state").textContent = data.receiver_state;
  // Actualiza el valor de «textContent» para el siguiente paso.
  document.getElementById("fsm-states").textContent = `${data.sender_state} / ${data.receiver_state}`;
  // Ejecuta setLed con los datos de este paso.
  setLed("led-err", data.success ? "" : "on-red");
  // Evalúa !data.success && data.error_message para decidir si entra en esta rama.
  if (!data.success && data.error_message) showAlert(data.error_message);
  else showAlert("");

  // Define el valor de «m».
  const m = data.metrics || {};
  // Actualiza el valor de «textContent» para el siguiente paso.
  document.getElementById("m-ber").textContent = (m.ber ?? 0).toFixed(4);
  // Actualiza el valor de «textContent» para el siguiente paso.
  document.getElementById("m-fer").textContent = (m.fer ?? 0).toFixed(3);
  // Actualiza el valor de «textContent» para el siguiente paso.
  document.getElementById("m-retx").textContent = m.retransmissions ?? 0;
  // Actualiza el valor de «textContent» para el siguiente paso.
  document.getElementById("m-bps").textContent = `${m.effective_bps ?? 0} / ${m.theoretical_bps ?? 0}`;
  // Actualiza el valor de «textContent» para el siguiente paso.
  document.getElementById("m-eff").textContent = `${m.efficiency_pct ?? 0}%`;
  // Actualiza el valor de «textContent» para el siguiente paso.
  document.getElementById("m-lat").textContent = `${m.latency_ms ?? 0} ms`;
  // Actualiza el valor de «textContent» para el siguiente paso.
  document.getElementById("m-snr").textContent = `${m.snr_estimated_db ?? "—"} dB`;
  // Actualiza el valor de «textContent» para el siguiente paso.
  document.getElementById("m-att").textContent = `${m.attenuation_measured_db ?? 0} dB`;

  // Ejecuta drawWaveform con los datos de este paso.
  drawWaveform(data.tx_waveform, data.rx_waveform);
  // Ejecuta drawFFT con los datos de este paso.
  drawFFT(data.fft_freqs, data.fft_db);
  // Ejecuta drawARQTimeline con los datos de este paso.
  drawARQTimeline(data.arq_timeline);

  // Bits strip
  const strip = document.getElementById("bits-strip");
  // Actualiza el valor de «innerHTML» para el siguiente paso.
  strip.innerHTML = "";
  // Define el valor de «txB».
  const txB = data.sent_bits || [];
  // Define el valor de «rxB».
  const rxB = data.received_bits || [];
  // Procesa los elementos mientras se cumpla i < Math.min(txB.length, rxB.length).
  for (let i = 0; i < Math.min(txB.length, rxB.length); i++) {
    // Define el valor de «span» a partir de createElement.
    const span = document.createElement("span");
    // Define el valor de «same».
    const same = txB[i] === rxB[i];
    // Actualiza el valor de «className» para el siguiente paso.
    span.className = "bit-cell " + (same ? "bit-ok" : "bit-err");
    // Actualiza el valor de «textContent» para el siguiente paso.
    span.textContent = rxB[i];
    // Actualiza el valor de «title» para el siguiente paso.
    span.title = `Bit #${i}: TX=${txB[i]} RX=${rxB[i]}`;
    // Inserta el elemento preparado en la interfaz.
    strip.appendChild(span);
  }

  // Step-by-step inspector
  const insp = document.getElementById("step-inspector");
  // Define el valor de «detLines».
  const detLines = (data.detection_explanation && data.detection_explanation.steps) || [];
  // Define el valor de «ham».
  const ham = data.hamming_summary || {};
  // Inicializa el valor de «hamText».
  let hamText = "";
  // Evalúa ham.enabled para decidir si entra en esta rama.
  if (ham.enabled) {
    // Actualiza el valor de «hamText» para el siguiente paso.
    hamText = `\n[HAMMING ${ham.extended ? "8,4" : "7,4"}] Bits corregidos=${ham.corrected_bits}, Errores dobles=${ham.double_errors_detected}`;
  }
  // Actualiza el valor de «textContent» para el siguiente paso.
  insp.textContent = detLines.join("\n") + hamText;

  // Tabla de tramas
  const tbody = document.getElementById("frames-tbody");
  // Actualiza el valor de «innerHTML» para el siguiente paso.
  tbody.innerHTML = "";
  // Ejecuta forEach con los datos de este paso.
  (data.frames_log || []).forEach((f) => {
    // Define el valor de «tr» a partir de createElement.
    const tr = document.createElement("tr");
    // Define el valor de «stClass».
    const stClass = f.status === "OK" || f.status === "CORREGIDA" ? "status-ok" : f.status === "FUERA_DE_ORDEN" ? "status-warn" : "status-err";
    // Actualiza el valor de «innerHTML» para el siguiente paso.
    tr.innerHTML = `<td>${f.index}</td><td>${f.seq}</td><td>${f.type}</td><td>${f.payload_preview}</td><td>${f.check_calc}</td><td>${f.check_rx}</td><td>${f.hamming_corrected}</td><td class="${stClass}">${f.status}</td>`;
    // Inserta el elemento preparado en la interfaz.
    tbody.appendChild(tr);
  });

  // Actualiza el valor de «textContent» para el siguiente paso.
  document.getElementById("protocol-log").textContent = (data.protocol_logs || []).join("\n");
}

// Define applyScenario, operación utilizada por el flujo de este módulo.
async function applyScenario(name) {
  // Define el valor de «res».
  const res = await fetch(`/api/scenario/${name}`, { method: "POST" });
  // Define el valor de «data».
  const data = await res.json();
  // Evalúa res.ok para decidir si entra en esta rama.
  if (res.ok) writeConfigToUI(data.config);
}

// Define loadBerSweep, operación utilizada por el flujo de este módulo.
async function loadBerSweep() {
  // Define el valor de «res».
  const res = await fetch("/api/ber-sweep");
  // Define el valor de «data».
  const data = await res.json();
  // Ejecuta drawBerChart con los datos de este paso.
  drawBerChart(data, false);
}

// Abre o cierra la conexión WebSocket del puente de la versión anterior.
async function toggleMobileBridge() {
  // Define el valor de «cid».
  const cid = "movil-" + Math.random().toString(36).slice(2, 7);
  // Define el valor de «proto».
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  // Actualiza el valor de «mobileWs» para el siguiente paso.
  mobileWs = new WebSocket(`${proto}//${location.host}/ws/mobile/${cid}`);
  // Actualiza el valor de «onmessage» para el siguiente paso.
  mobileWs.onmessage = async (ev) => {
    // Define el valor de «msg» a partir de parse.
    const msg = JSON.parse(ev.data);
    // Evalúa msg.type === "role_changed" para decidir si entra en esta rama.
    if (msg.type === "role_changed") {
      // Actualiza el valor de «currentRole» para el siguiente paso.
      currentRole = msg.role;
      // Actualiza el valor de «textContent» para el siguiente paso.
      document.getElementById("role-label").textContent = "ROL: " + currentRole.toUpperCase();
    } else if (msg.type === "play_audio" && msg.samples) {
      // Ejecuta playFloat32Audio con los datos de este paso.
      await playFloat32Audio(msg.samples, msg.sample_rate || 48000);
    } else if (msg.type === "rx_message") {
      // Actualiza el valor de «textContent» para el siguiente paso.
      document.getElementById("rx-text").textContent = msg.text;
    }
  };

  // Evalúa navigator.mediaDevices && navigator.mediaDevices.getUserMedia para decidir si entra en esta rama.
  if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {
    // Ejecuta el paso que puede fallar y prepara su manejo o limpieza.
    try {
      // Define el flujo de audio del micrófono.
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } });
      // Actualiza el valor de «audioCtx» para el siguiente paso.
      audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
      // Define el valor de «src» a partir de createMediaStreamSource.
      const src = audioCtx.createMediaStreamSource(stream);
      // Define el valor de «proc» a partir de createScriptProcessor.
      const proc = audioCtx.createScriptProcessor(2048, 1, 1);
      // Actualiza el valor de «onaudioprocess» para el siguiente paso.
      proc.onaudioprocess = (e) => {
        // Evalúa mobileWs && mobileWs.readyState === WebSocket.OPEN && currentRole === "receptor" para decidir si entra en esta rama.
        if (mobileWs && mobileWs.readyState === WebSocket.OPEN && currentRole === "receptor") {
          // Define el valor de «ch» a partir de from.
          const ch = Array.from(e.inputBuffer.getChannelData(0));
          // Ejecuta send con los datos de este paso.
          mobileWs.send(JSON.stringify({ type: "audio_chunk", samples: ch }));
        }
      };
      // Encadena este nodo con el siguiente para que fluya el audio.
      src.connect(proc);
      // Encadena este nodo con el siguiente para que fluya el audio.
      proc.connect(audioCtx.destination);
      // Ejecuta showAlert con los datos de este paso.
      showAlert("Puente móvil conectado (micrófono activo).");
    } catch (e) {
      // Ejecuta showAlert con los datos de este paso.
      showAlert("No se pudo acceder al micrófono (requiere HTTPS en celulares).");
    }
  }
}

// Copia las muestras de punto flotante a un búfer reproducible.
async function playFloat32Audio(samples, sampleRate) {
  // Actualiza el valor de «audioCtx» para el siguiente paso.
  audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)({ sampleRate });
  // Define el valor de «buf» a partir de createBuffer.
  const buf = audioCtx.createBuffer(1, samples.length, sampleRate);
  // Incorpora el dato calculado al conjunto en uso.
  buf.getChannelData(0).set(samples);
  // Define el valor de «src» a partir de createBufferSource.
  const src = audioCtx.createBufferSource();
  // Actualiza el búfer de muestras para el siguiente paso.
  src.buffer = buf;
  // Encadena este nodo con el siguiente para que fluya el audio.
  src.connect(audioCtx.destination);
  // Ejecuta start con los datos de este paso.
  src.start();
}

// Registra la reacción a «click» en el navegador.
document.getElementById("btn-start").addEventListener("click", () => startTransmission());
// Registra la reacción a «click» en el navegador.
document.getElementById("btn-repeat").addEventListener("click", () => startTransmission());
// Registra la reacción a «click» en el navegador.
document.getElementById("btn-reset").addEventListener("click", async () => {
  // Define el valor de «res».
  const res = await fetch("/api/reset", { method: "POST" });
  // Define el valor de «data».
  const data = await res.json();
  // Ejecuta writeConfigToUI con los datos de este paso.
  writeConfigToUI(data.config);
  // Ejecuta showAlert con los datos de este paso.
  showAlert("");
});
// Registra la reacción a «click» en el navegador.
document.getElementById("btn-swap-role").addEventListener("click", async () => {
  // Define el valor de «res».
  const res = await fetch("/api/role/swap", {
    // Incluye el valor de «method» en este objeto.
    method: "POST",
    // Incluye el valor de «headers» en este objeto.
    headers: { "Content-Type": "application/json" },
    // Incluye el contenido protegido en este objeto.
    body: JSON.stringify({}),
  });
  // Define el valor de «data».
  const data = await res.json();
  // Evalúa res.ok para decidir si entra en esta rama.
  if (res.ok) {
    // Actualiza el valor de «currentRole» para el siguiente paso.
    currentRole = data.role;
    // Actualiza el valor de «textContent» para el siguiente paso.
    document.getElementById("role-label").textContent = "ROL: " + currentRole.toUpperCase();
  }
});
// Registra la reacción a «click» en el navegador.
document.getElementById("btn-calibrate").addEventListener("click", async () => {
  // Define el valor de «backend» a partir de value.
  const backend = document.getElementById("backend-select").value;
  // Define el valor de «res».
  const res = await fetch(`/api/calibrate?backend=${backend}`, { method: "POST" });
  // Define el valor de «data».
  const data = await res.json();
  // Evalúa res.ok para decidir si entra en esta rama.
  if (res.ok) drawBerChart(data, true);
  else showAlert(data.detail || "Error en calibración.");
});
// Registra la reacción a «change» en el navegador.
document.getElementById("file-input").addEventListener("change", (ev) => {
  // Define el valor de «file».
  const file = ev.target.files[0];
  // Interrumpe esta ruta si la condición indica que no debe continuar.
  if (!file) return;
  // Define el valor de «reader».
  const reader = new FileReader();
  // Actualiza el valor de «onload» para el siguiente paso.
  reader.onload = () => { document.getElementById("msg-input").value = reader.result; };
  // Ejecuta readAsText con los datos de este paso.
  reader.readAsText(file, "UTF-8");
});
// Registra la reacción a «change» en el navegador.
document.getElementById("cfg-audible").addEventListener("change", async () => {
  // Define el valor de «audible».
  const audible = document.getElementById("cfg-audible").value === "true";
  // Actualiza el valor calculado para el siguiente paso.
  document.getElementById("cfg-f0").value = audible ? 1200 : 18500;
  // Actualiza el valor calculado para el siguiente paso.
  document.getElementById("cfg-f1").value = audible ? 2200 : 19500;
  // Ejecuta syncConfig con los datos de este paso.
  await syncConfig();
});

// Cargar estado inicial
fetch("/api/status").then((r) => r.json()).then((d) => writeConfigToUI(d.config));
