"use strict";
const exampleInput = document.getElementById("example-text");
const topicButtons = [...document.querySelectorAll("[data-step]")];
const panels = [...document.querySelectorAll("[data-panel]")];
const previous = document.getElementById("previous-step"), next = document.getElementById("next-step");
let step = 0, activeText = "Hola", damage = "clean", running = false;

function status(text = "") {
  const message = document.getElementById("lab-status");
  message.textContent = text; message.hidden = !text;
}

function showStep(index) {
  step = Math.max(0, Math.min(panels.length - 1, index));
  panels.forEach((panel, n) => { panel.hidden = n !== step; });
  topicButtons.forEach((button, n) => n === step ? button.setAttribute("aria-current", "step") : button.removeAttribute("aria-current"));
  previous.disabled = step === 0;
  next.textContent = step === panels.length - 1 ? "Volver al inicio" : "Siguiente →";
  document.getElementById("step-count").textContent = step + 1 + " de " + panels.length;
}

function validateExample() {
  const size = new TextEncoder().encode(exampleInput.value.trim()).length;
  const valid = size > 0 && size <= Acoustic.MAX_BYTES;
  document.getElementById("example-size").textContent = size + " / " + Acoustic.MAX_BYTES + " bytes";
  exampleInput.setAttribute("aria-invalid", String(!valid));
  document.getElementById("apply-example").disabled = !valid || running;
  return valid;
}

function drawTones(bits) {
  const svg = document.getElementById("tone-chart"), ns = "http://www.w3.org/2000/svg";
  svg.replaceChildren();
  const add = (tag, attributes, text) => {
    const node = document.createElementNS(ns, tag);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    if (text !== undefined) node.textContent = text;
    svg.append(node);
  };
  for (const [y, text] of [[37, "19.5"], [93, "18.5"]]) {
    add("line", { x1: 55, y1: y, x2: 630, y2: y, stroke: "#4b3930", "stroke-dasharray": "3 5" });
    add("text", { x: 0, y: y + 5, fill: "#b09b89", "font-size": 15 }, text);
  }
  add("text", { x: 0, y: 15, fill: "#b09b89", "font-size": 12 }, "kHz");
  bits.forEach((bit, index) => {
    const x = 60 + index * 70, y = bit ? 37 : 93, color = bit ? "#dec9a7" : "#c7a1e0";
    add("line", { x1: x, y1: y, x2: x + 64, y2: y, stroke: color, "stroke-width": 3, "stroke-linecap": "round" });
    add("text", { x: x + 32, y: 137, fill: color, "text-anchor": "middle", "font-size": 19 }, bit);
  });
}

function renderIntegrity(info) {
  const rejected = !info.received;
  document.getElementById("integrity-result").dataset.state = rejected ? "rejected" : "accepted";
  document.getElementById("integrity-label").textContent = rejected ? "Bloque descartado" : "Bloque válido";
  document.getElementById("integrity-title").textContent = rejected ? "CRC detecta que el bloque cambió"
    : info.corrected ? "Hamming recupera el bit alterado" : "El bloque llega sin cambios";
  document.getElementById("integrity-detail").textContent = rejected
    ? "El daño supera lo que Hamming puede reparar. La comprobación final falla; este bloque necesita repetirse."
    : info.corrected ? "Se corrigió " + info.corrected + " bit. El bloque recuperado pasa la comprobación CRC-16."
      : "La comprobación CRC-16 es correcta. El receptor acepta el bloque.";
  document.querySelectorAll("[data-damage]").forEach(button => button.setAttribute("aria-pressed", String(button.dataset.damage === damage)));
}

function updateExample() {
  if (!validateExample()) return;
  try {
    const info = LabDemo.inspect(exampleInput.value, damage);
    activeText = info.text;
    document.querySelectorAll(".example-message").forEach(element => { element.textContent = activeText; });
    document.getElementById("first-byte").textContent = "Primer carácter: " + info.first + " → " + info.firstBits.join(" ");
    drawTones(info.toneBits); renderIntegrity(info);
    document.getElementById("delivery-events").replaceChildren();
    const placeholder = document.createElement("li");
    placeholder.className = "event-placeholder"; placeholder.textContent = "Pulsa «Simular entrega» para ver el intercambio.";
    document.getElementById("delivery-events").append(placeholder);
    document.getElementById("delivery-result").textContent = "";
    status();
  } catch (error) { status(error.message); }
}

async function runDelivery() {
  if (running) return;
  running = true;
  const button = document.getElementById("run-delivery"), scenario = document.getElementById("delivery-scenario");
  button.disabled = scenario.disabled = true; button.textContent = "Simulando…";
  exampleInput.disabled = true; validateExample();
  document.getElementById("delivery-result").textContent = "";
  try {
    const result = await LabDemo.run(activeText, scenario.value);
    const events = document.getElementById("delivery-events"); events.replaceChildren();
    for (const event of result.events) {
      const item = document.createElement("li"); item.dataset.type = event.type; item.textContent = event.text; events.append(item);
    }
    events.scrollTop = 0;
    document.getElementById("delivery-result").textContent = "Mensaje recuperado: «" + result.received + "». " +
      result.total + (result.total === 1 ? " bloque" : " bloques") + " · " + result.retries +
      (result.retries === 1 ? " bloque repetido." : " bloques repetidos.");
    status();
  } catch (error) { status(error.message); }
  finally {
    running = false; exampleInput.disabled = false;
    button.disabled = scenario.disabled = false; button.textContent = "Simular entrega"; validateExample();
  }
}

topicButtons.forEach(button => button.addEventListener("click", () => showStep(Number(button.dataset.step))));
previous.addEventListener("click", () => showStep(step - 1));
next.addEventListener("click", () => showStep(step === panels.length - 1 ? 0 : step + 1));
exampleInput.addEventListener("input", () => {
  if (validateExample()) status("Pulsa «Actualizar ejemplo» para usar este mensaje en el recorrido.");
  else status("El ejemplo debe tener entre 1 y 64 bytes. Un carácter acentuado puede ocupar más de un byte.");
});
document.getElementById("example-form").addEventListener("submit", event => { event.preventDefault(); if (!running) updateExample(); });
document.querySelectorAll("[data-damage]").forEach(button => button.addEventListener("click", () => {
  damage = button.dataset.damage;
  try { renderIntegrity(LabDemo.inspect(activeText, damage)); } catch (error) { status(error.message); }
}));
document.getElementById("run-delivery").addEventListener("click", runDelivery);
updateExample();
