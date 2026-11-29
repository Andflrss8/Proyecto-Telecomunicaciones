// app/static/app.js — Lógica de control, osciloscopio Canvas y puente móvil Web Audio API

const AMBER = "#FFB000";
const TEAL = "#3DD6C6";
const RED = "#D8553B";
const GRID = "#2A241E";
const TEXT = "#EDE6D6";

let currentRole = "emisor";
let mobileWs = null;
let audioCtx = null;

function showAlert(msg) {
  const box = document.getElementById("alert-box");
  if (!msg) {
    box.style.display = "none";
    box.textContent = "";
    return;
  }
  box.style.display = "block";
  box.textContent = msg;
}

function setLed(id, cls) {
  const el = document.getElementById(id);
  el.className = "led" + (cls ? " " + cls : "");
}

function readConfigFromUI() {
  return {
    role: currentRole,
    transmission_direction: document.getElementById("cfg-direction").value,
    transmission_mode: document.getElementById("cfg-mode").value,
    sync_mode: document.getElementById("cfg-sync").value,
    error_detection: document.getElementById("cfg-det").value,
    error_correction: document.getElementById("cfg-corr").value,
    window_size: parseInt(document.getElementById("cfg-window").value, 10) || 1,
    audible_mode: document.getElementById("cfg-audible").value === "true",
    baud_rate: parseFloat(document.getElementById("cfg-baud").value) || 0,
    freq_0: parseFloat(document.getElementById("cfg-f0").value) || 0,
    freq_1: parseFloat(document.getElementById("cfg-f1").value) || 0,
    amplitude: parseFloat(document.getElementById("cfg-amp").value) || 0,
    frame_payload_size: parseInt(document.getElementById("cfg-plen").value, 10) || 1,
    timeout_s: parseFloat(document.getElementById("cfg-timeout").value) || 1,
    max_retries: parseInt(document.getElementById("cfg-retries").value, 10) || 0,
    perturbations: {
      enabled: document.getElementById("p-enabled").checked,
      gaussian_noise: document.getElementById("p-gauss").checked,
      snr_db: parseFloat(document.getElementById("p-snr").value) || 20,
      attenuation_db: parseFloat(document.getElementById("p-att").value) || 0,
      clipping_threshold: parseFloat(document.getElementById("p-clip").value) || 1.0,
      frame_loss_prob: parseFloat(document.getElementById("p-loss").value) || 0,
      bit_corruption_prob: parseFloat(document.getElementById("p-ber").value) || 0,
      clock_drift_ppm: parseFloat(document.getElementById("p-drift").value) || 0,
      echo_enabled: document.getElementById("p-echo").checked,
    },
  };
}

function writeConfigToUI(cfg) {
  currentRole = cfg.role || "emisor";
  document.getElementById("role-label").textContent = "ROL: " + currentRole.toUpperCase();
  document.getElementById("cfg-direction").value = cfg.transmission_direction;
  document.getElementById("cfg-mode").value = cfg.transmission_mode;
  document.getElementById("cfg-sync").value = cfg.sync_mode;
  document.getElementById("cfg-det").value = cfg.error_detection;
  document.getElementById("cfg-corr").value = cfg.error_correction;
  document.getElementById("cfg-window").value = cfg.window_size;
  document.getElementById("cfg-audible").value = String(cfg.audible_mode);
  document.getElementById("cfg-baud").value = cfg.baud_rate;
  document.getElementById("cfg-f0").value = cfg.freq_0;
  document.getElementById("cfg-f1").value = cfg.freq_1;
  document.getElementById("cfg-amp").value = cfg.amplitude;
  document.getElementById("cfg-plen").value = cfg.frame_payload_size;
  document.getElementById("cfg-timeout").value = cfg.timeout_s;
  document.getElementById("cfg-retries").value = cfg.max_retries;

  const p = cfg.perturbations || {};
  document.getElementById("p-enabled").checked = !!p.enabled;
  document.getElementById("p-gauss").checked = !!p.gaussian_noise;
  document.getElementById("p-snr").value = p.snr_db ?? 20;
  document.getElementById("p-att").value = p.attenuation_db ?? 0;
  document.getElementById("p-clip").value = p.clipping_threshold ?? 1.0;
  document.getElementById("p-loss").value = p.frame_loss_prob ?? 0;
  document.getElementById("p-ber").value = p.bit_corruption_prob ?? 0;
  document.getElementById("p-drift").value = p.clock_drift_ppm ?? 0;
  document.getElementById("p-echo").checked = !!p.echo_enabled;
}

async function syncConfig() {
  showAlert("");
  const payload = readConfigFromUI();
  const res = await fetch("/api/config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) {
    showAlert(data.detail || "Error de validación en parámetros.");
    setLed("led-err", "on-red");
    return false;
  }
  setLed("led-err", "");
  writeConfigToUI(data.config);
  return true;
}

async function startTransmission(overrideText) {
  const ok = await syncConfig();
  if (!ok) return;

  const text = overrideText !== undefined ? overrideText : document.getElementById("msg-input").value;
  const backend = document.getElementById("backend-select").value;
  setLed("led-tx", "on-amber");

  try {
    const res = await fetch("/api/transmit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, backend }),
    });
    const data = await res.json();
    if (!res.ok) {
      showAlert(data.detail || "Error en transmisión.");
      setLed("led-err", "on-red");
      return;
    }
    renderResult(data);
  } catch (err) {
    showAlert("Error de conexión con el servidor Python.");
  } finally {
    setLed("led-tx", "");
  }
}

function drawGrid(ctx, w, h) {
  ctx.fillStyle = "#0F0D0B";
  ctx.fillRect(0, 0, w, h);
  ctx.strokeStyle = GRID;
  ctx.lineWidth = 1;
  for (let x = 0; x < w; x += 40) {
    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke();
  }
  for (let y = 0; y < h; y += 30) {
    ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke();
  }
}

function drawWaveform(tx, rx) {
  const cv = document.getElementById("cv-wave");
  const ctx = cv.getContext("2d");
  drawGrid(ctx, cv.width, cv.height);

  const plot = (arr, color) => {
    if (!arr || arr.length === 0) return;
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.3;
    ctx.beginPath();
    for (let i = 0; i < arr.length; i++) {
      const x = (i / Math.max(1, arr.length - 1)) * cv.width;
      const y = cv.height / 2 - arr[i] * (cv.height * 0.42);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
  };
  plot(tx, AMBER);
  plot(rx, TEAL);
}

function drawFFT(freqs, mags) {
  const cv = document.getElementById("cv-fft");
  const ctx = cv.getContext("2d");
  drawGrid(ctx, cv.width, cv.height);
  if (!freqs || freqs.length === 0) return;

  const maxF = freqs[freqs.length - 1] || 24000;
  ctx.strokeStyle = AMBER;
  ctx.lineWidth = 1.4;
  ctx.beginPath();
  for (let i = 0; i < freqs.length; i++) {
    const x = (freqs[i] / maxF) * cv.width;
    const norm = Math.max(0, Math.min(1, (mags[i] + 90) / 90));
    const y = cv.height - norm * (cv.height - 14) - 6;
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  }
  ctx.stroke();
}

function drawARQTimeline(events) {
  const cv = document.getElementById("cv-arq");
  const ctx = cv.getContext("2d");
  drawGrid(ctx, cv.width, cv.height);
  if (!events || events.length === 0) return;

  const slice = events.slice(0, 10);
  const rowH = (cv.height - 20) / Math.max(1, slice.length);
  ctx.font = "10px IBM Plex Mono";

  slice.forEach((ev, idx) => {
    const y = 14 + idx * rowH;
    const isTx = ev.direction === "TX->RX";
    const x1 = isTx ? 40 : cv.width - 40;
    const x2 = isTx ? cv.width - 40 : 40;
    const color = (ev.status === "OK" || ev.status === "ACK") ? TEAL : (ev.status === "LOST" || ev.status === "TIMEOUT" || ev.status === "ERR") ? RED : AMBER;

    ctx.strokeStyle = color;
    ctx.beginPath(); ctx.moveTo(x1, y); ctx.lineTo(x2, y + 6); ctx.stroke();
    ctx.fillStyle = color;
    ctx.fillText(`${ev.label} [${ev.status}]`, 80, y + 3);
  });
}

function drawBerChart(data, isCalib = false) {
  const cv = document.getElementById("cv-ber");
  const ctx = cv.getContext("2d");
  drawGrid(ctx, cv.width, cv.height);

  if (isCalib && data.responses) {
    const resps = data.responses;
    ctx.strokeStyle = TEAL;
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    resps.forEach((r, idx) => {
      const x = (idx / Math.max(1, resps.length - 1)) * (cv.width - 30) + 15;
      const norm = Math.max(0, Math.min(1, (r.response_db + 70) / 70));
      const y = cv.height - norm * (cv.height - 24) - 10;
      if (idx === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
    ctx.stroke();
    ctx.fillStyle = AMBER;
    ctx.font = "11px IBM Plex Mono";
    ctx.fillText(data.note || "", 12, 16);
    return;
  }

  if (!data.series) return;
  const colors = [RED, TEAL, AMBER];
  let cIdx = 0;
  for (const [label, pts] of Object.entries(data.series)) {
    ctx.strokeStyle = colors[cIdx % colors.length];
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    pts.forEach((p, idx) => {
      const x = (idx / Math.max(1, pts.length - 1)) * (cv.width - 40) + 20;
      const y = cv.height - Math.min(1, p.ber * 2) * (cv.height - 30) - 12;
      if (idx === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
    ctx.stroke();
    ctx.fillStyle = colors[cIdx % colors.length];
    ctx.font = "10px IBM Plex Mono";
    ctx.fillText(label, 14, 14 + cIdx * 13);
    cIdx++;
  }
}

function renderResult(data) {
  document.getElementById("rx-text").textContent = data.received_text || "—";
  document.getElementById("rx-state").textContent = data.receiver_state;
  document.getElementById("fsm-states").textContent = `${data.sender_state} / ${data.receiver_state}`;
  setLed("led-err", data.success ? "" : "on-red");
  if (!data.success && data.error_message) showAlert(data.error_message);
  else showAlert("");

  const m = data.metrics || {};
  document.getElementById("m-ber").textContent = (m.ber ?? 0).toFixed(4);
  document.getElementById("m-fer").textContent = (m.fer ?? 0).toFixed(3);
  document.getElementById("m-retx").textContent = m.retransmissions ?? 0;
  document.getElementById("m-bps").textContent = `${m.effective_bps ?? 0} / ${m.theoretical_bps ?? 0}`;
  document.getElementById("m-eff").textContent = `${m.efficiency_pct ?? 0}%`;
  document.getElementById("m-lat").textContent = `${m.latency_ms ?? 0} ms`;
  document.getElementById("m-snr").textContent = `${m.snr_estimated_db ?? "—"} dB`;
  document.getElementById("m-att").textContent = `${m.attenuation_measured_db ?? 0} dB`;

  drawWaveform(data.tx_waveform, data.rx_waveform);
  drawFFT(data.fft_freqs, data.fft_db);
  drawARQTimeline(data.arq_timeline);

  // Bits strip
  const strip = document.getElementById("bits-strip");
  strip.innerHTML = "";
  const txB = data.sent_bits || [];
  const rxB = data.received_bits || [];
  for (let i = 0; i < Math.min(txB.length, rxB.length); i++) {
    const span = document.createElement("span");
    const same = txB[i] === rxB[i];
    span.className = "bit-cell " + (same ? "bit-ok" : "bit-err");
    span.textContent = rxB[i];
    span.title = `Bit #${i}: TX=${txB[i]} RX=${rxB[i]}`;
    strip.appendChild(span);
  }

  // Step-by-step inspector
  const insp = document.getElementById("step-inspector");
  const detLines = (data.detection_explanation && data.detection_explanation.steps) || [];
  const ham = data.hamming_summary || {};
  let hamText = "";
  if (ham.enabled) {
    hamText = `\n[HAMMING ${ham.extended ? "8,4" : "7,4"}] Bits corregidos=${ham.corrected_bits}, Errores dobles=${ham.double_errors_detected}`;
  }
  insp.textContent = detLines.join("\n") + hamText;

  // Tabla de tramas
  const tbody = document.getElementById("frames-tbody");
  tbody.innerHTML = "";
  (data.frames_log || []).forEach((f) => {
    const tr = document.createElement("tr");
    const stClass = f.status === "OK" || f.status === "CORREGIDA" ? "status-ok" : f.status === "FUERA_DE_ORDEN" ? "status-warn" : "status-err";
    tr.innerHTML = `<td>${f.index}</td><td>${f.seq}</td><td>${f.type}</td><td>${f.payload_preview}</td><td>${f.check_calc}</td><td>${f.check_rx}</td><td>${f.hamming_corrected}</td><td class="${stClass}">${f.status}</td>`;
    tbody.appendChild(tr);
  });

  document.getElementById("protocol-log").textContent = (data.protocol_logs || []).join("\n");
}

async function applyScenario(name) {
  const res = await fetch(`/api/scenario/${name}`, { method: "POST" });
  const data = await res.json();
  if (res.ok) writeConfigToUI(data.config);
}

async function loadBerSweep() {
  const res = await fetch("/api/ber-sweep");
  const data = await res.json();
  drawBerChart(data, false);
}

async function toggleMobileBridge() {
  const cid = "movil-" + Math.random().toString(36).slice(2, 7);
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  mobileWs = new WebSocket(`${proto}//${location.host}/ws/mobile/${cid}`);
  mobileWs.onmessage = async (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.type === "role_changed") {
      currentRole = msg.role;
      document.getElementById("role-label").textContent = "ROL: " + currentRole.toUpperCase();
    } else if (msg.type === "play_audio" && msg.samples) {
      await playFloat32Audio(msg.samples, msg.sample_rate || 48000);
    } else if (msg.type === "rx_message") {
      document.getElementById("rx-text").textContent = msg.text;
    }
  };

  if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } });
      audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
      const src = audioCtx.createMediaStreamSource(stream);
      const proc = audioCtx.createScriptProcessor(2048, 1, 1);
      proc.onaudioprocess = (e) => {
        if (mobileWs && mobileWs.readyState === WebSocket.OPEN && currentRole === "receptor") {
          const ch = Array.from(e.inputBuffer.getChannelData(0));
          mobileWs.send(JSON.stringify({ type: "audio_chunk", samples: ch }));
        }
      };
      src.connect(proc);
      proc.connect(audioCtx.destination);
      showAlert("Puente móvil conectado (micrófono activo).");
    } catch (e) {
      showAlert("No se pudo acceder al micrófono (requiere HTTPS en celulares).");
    }
  }
}

async function playFloat32Audio(samples, sampleRate) {
  audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)({ sampleRate });
  const buf = audioCtx.createBuffer(1, samples.length, sampleRate);
  buf.getChannelData(0).set(samples);
  const src = audioCtx.createBufferSource();
  src.buffer = buf;
  src.connect(audioCtx.destination);
  src.start();
}

document.getElementById("btn-start").addEventListener("click", () => startTransmission());
document.getElementById("btn-repeat").addEventListener("click", () => startTransmission());
document.getElementById("btn-reset").addEventListener("click", async () => {
  const res = await fetch("/api/reset", { method: "POST" });
  const data = await res.json();
  writeConfigToUI(data.config);
  showAlert("");
});
document.getElementById("btn-swap-role").addEventListener("click", async () => {
  const res = await fetch("/api/role/swap", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({}),
  });
  const data = await res.json();
  if (res.ok) {
    currentRole = data.role;
    document.getElementById("role-label").textContent = "ROL: " + currentRole.toUpperCase();
  }
});
document.getElementById("btn-calibrate").addEventListener("click", async () => {
  const backend = document.getElementById("backend-select").value;
  const res = await fetch(`/api/calibrate?backend=${backend}`, { method: "POST" });
  const data = await res.json();
  if (res.ok) drawBerChart(data, true);
  else showAlert(data.detail || "Error en calibración.");
});
document.getElementById("file-input").addEventListener("change", (ev) => {
  const file = ev.target.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => { document.getElementById("msg-input").value = reader.result; };
  reader.readAsText(file, "UTF-8");
});
document.getElementById("cfg-audible").addEventListener("change", async () => {
  const audible = document.getElementById("cfg-audible").value === "true";
  document.getElementById("cfg-f0").value = audible ? 1200 : 18500;
  document.getElementById("cfg-f1").value = audible ? 2200 : 19500;
  await syncConfig();
});

// Cargar estado inicial
fetch("/api/status").then((r) => r.json()).then((d) => writeConfigToUI(d.config));
