"use strict";
// Localiza en la página el control "example-text".
const exampleInput = document.getElementById("example-text");
// Define el valor de «topicButtons».
const topicButtons = [...document.querySelectorAll("[data-step]")];
// Define el valor de «panels».
const panels = [...document.querySelectorAll("[data-panel]")];
// Localiza en la página el control "previous-step".
const previous = document.getElementById("previous-step"), next = document.getElementById("next-step");
// Inicializa el valor de «step».
let step = 0, activeText = "Hola", damage = "clean", running = false;

// Define status, operación utilizada por el flujo de este módulo.
function status(text = "") {
  // Localiza en la página el control "lab-status".
  const message = document.getElementById("lab-status");
  // Actualiza el valor de «textContent» para el siguiente paso.
  message.textContent = text; message.hidden = !text;
}

// Muestra un apartado a la vez y sincroniza la navegación y el contador.
function showStep(index) {
  // Actualiza el valor de «step» para el siguiente paso.
  step = Math.max(0, Math.min(panels.length - 1, index));
  // Ejecuta forEach con los datos de este paso.
  panels.forEach((panel, n) => { panel.hidden = n !== step; });
  // Ejecuta forEach con los datos de este paso.
  topicButtons.forEach((button, n) => n === step ? button.setAttribute("aria-current", "step") : button.removeAttribute("aria-current"));
  // Actualiza el valor de «disabled» para el siguiente paso.
  previous.disabled = step === 0;
  // Actualiza el valor de «textContent» para el siguiente paso.
  next.textContent = step === panels.length - 1 ? "Volver al inicio" : "Siguiente →";
  // Actualiza el valor de «textContent» para el siguiente paso.
  document.getElementById("step-count").textContent = step + 1 + " de " + panels.length;
}

// Mide UTF-8 e impide simular un mensaje vacío o mayor al límite acústico.
function validateExample() {
  // Define el valor de «size» a partir de length.
  const size = new TextEncoder().encode(exampleInput.value.trim()).length;
  // Define el valor de «valid».
  const valid = size > 0 && size <= Acoustic.MAX_BYTES;
  // Actualiza el valor de «textContent» para el siguiente paso.
  document.getElementById("example-size").textContent = size + " / " + Acoustic.MAX_BYTES + " bytes";
  // Actualiza el atributo «aria-invalid» del elemento.
  exampleInput.setAttribute("aria-invalid", String(!valid));
  // Actualiza el valor de «disabled» para el siguiente paso.
  document.getElementById("apply-example").disabled = !valid || running;
  // Devuelve el valor de «valid» a quien llamó esta operación.
  return valid;
}

// Dibuja el tono asignado a cada bit del primer byte mostrado.
function drawTones(bits) {
  // Localiza en la página el control "tone-chart".
  const svg = document.getElementById("tone-chart"), ns = "http://www.w3.org/2000/svg";
  // Ejecuta replaceChildren con los datos de este paso.
  svg.replaceChildren();
  // Define el valor de «add».
  const add = (tag, attributes, text) => {
    // Define el valor de «node» a partir de createElementNS.
    const node = document.createElementNS(ns, tag);
    // Recorre el valor de «entries» y procesa cada valor.
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    // Evalúa text !== undefined para decidir si entra en esta rama.
    if (text !== undefined) node.textContent = text;
    // Inserta el elemento preparado en la interfaz.
    svg.append(node);
  };
  // Recorre el resultado y procesa cada valor.
  for (const [y, text] of [[37, "19.5"], [93, "18.5"]]) {
    // Incorpora el dato calculado al conjunto en uso.
    add("line", { x1: 55, y1: y, x2: 630, y2: y, stroke: "#4b3930", "stroke-dasharray": "3 5" });
    // Incorpora el dato calculado al conjunto en uso.
    add("text", { x: 0, y: y + 5, fill: "#b09b89", "font-size": 15 }, text);
  }
  // Incorpora el dato calculado al conjunto en uso.
  add("text", { x: 0, y: 15, fill: "#b09b89", "font-size": 12 }, "kHz");
  // Ejecuta forEach con los datos de este paso.
  bits.forEach((bit, index) => {
    // Define el valor de «x».
    const x = 60 + index * 70, y = bit ? 37 : 93, color = bit ? "#dec9a7" : "#c7a1e0";
    // Incorpora el dato calculado al conjunto en uso.
    add("line", { x1: x, y1: y, x2: x + 64, y2: y, stroke: color, "stroke-width": 3, "stroke-linecap": "round" });
    // Incorpora el dato calculado al conjunto en uso.
    add("text", { x: x + 32, y: 137, fill: color, "text-anchor": "middle", "font-size": 19 }, bit);
  });
}

// Traduce el resultado de la decodificación en una explicación del bloque válido o descartado.
function renderIntegrity(info) {
  // Define el valor de «rejected».
  const rejected = !info.received;
  // Actualiza el valor de «state» para el siguiente paso.
  document.getElementById("integrity-result").dataset.state = rejected ? "rejected" : "accepted";
  // Actualiza el valor de «textContent» para el siguiente paso.
  document.getElementById("integrity-label").textContent = rejected ? "Bloque descartado" : "Bloque válido";
  // Actualiza el valor de «textContent» para el siguiente paso.
  document.getElementById("integrity-title").textContent = rejected ? "CRC detecta que el bloque cambió"
    : info.corrected ? "Hamming recupera el bit alterado" : "El bloque llega sin cambios";
  // Actualiza el valor de «textContent» para el siguiente paso.
  document.getElementById("integrity-detail").textContent = rejected
    ? "El daño supera lo que Hamming puede reparar. La comprobación final falla; este bloque necesita repetirse."
    : info.corrected ? "Se corrigió " + info.corrected + " bit. El bloque recuperado pasa la comprobación CRC-16."
      : "La comprobación CRC-16 es correcta. El receptor acepta el bloque.";
  // Ejecuta forEach con los datos de este paso.
  document.querySelectorAll("[data-damage]").forEach(button => button.setAttribute("aria-pressed", String(button.dataset.damage === damage)));
}

// Valida el mensaje y actualiza las representaciones que dependen del texto.
function updateExample() {
  // Interrumpe esta ruta si la condición indica que no debe continuar.
  if (!validateExample()) return;
  // Ejecuta el paso que puede fallar y prepara su manejo o limpieza.
  try {
    // Define el valor de «info» a partir de inspect.
    const info = LabDemo.inspect(exampleInput.value, damage);
    // Actualiza el valor de «activeText» para el siguiente paso.
    activeText = info.text;
    // Ejecuta forEach con los datos de este paso.
    document.querySelectorAll(".example-message").forEach(element => { element.textContent = activeText; });
    // Actualiza el valor de «textContent» para el siguiente paso.
    document.getElementById("first-byte").textContent = "Primer carácter: " + info.first + " → " + info.firstBits.join(" ");
    // Ejecuta drawTones con los datos de este paso.
    drawTones(info.toneBits); renderIntegrity(info);
    // Ejecuta replaceChildren con los datos de este paso.
    document.getElementById("delivery-events").replaceChildren();
    // Define el valor de «placeholder» a partir de createElement.
    const placeholder = document.createElement("li");
    // Actualiza el valor de «className» para el siguiente paso.
    placeholder.className = "event-placeholder"; placeholder.textContent = "Pulsa «Simular entrega» para ver el intercambio.";
    // Inserta el elemento preparado en la interfaz.
    document.getElementById("delivery-events").append(placeholder);
    // Actualiza el valor de «textContent» para el siguiente paso.
    document.getElementById("delivery-result").textContent = "";
    // Ejecuta status con los datos de este paso.
    status();
  } catch (error) { status(error.message); }
}

// Ejecuta el intercambio local y muestra los envíos, confirmaciones y reintentos.
async function runDelivery() {
  // Interrumpe esta ruta si la condición indica que no debe continuar.
  if (running) return;
  // Actualiza el valor de «running» para el siguiente paso.
  running = true;
  // Localiza en la página el control "run-delivery".
  const button = document.getElementById("run-delivery"), scenario = document.getElementById("delivery-scenario");
  // Actualiza el valor de «disabled» para el siguiente paso.
  button.disabled = scenario.disabled = true; button.textContent = "Simulando…";
  // Actualiza el valor de «disabled» para el siguiente paso.
  exampleInput.disabled = true; validateExample();
  // Actualiza el valor de «textContent» para el siguiente paso.
  document.getElementById("delivery-result").textContent = "";
  // Ejecuta el paso que puede fallar y prepara su manejo o limpieza.
  try {
    // Define el resultado de la operación.
    const result = await LabDemo.run(activeText, scenario.value);
    // Localiza en la página el control "delivery-events".
    const events = document.getElementById("delivery-events"); events.replaceChildren();
    // Recorre el valor de «events» y procesa cada valor.
    for (const event of result.events) {
      // Define el valor de «item» a partir de createElement.
      const item = document.createElement("li"); item.dataset.type = event.type; item.textContent = event.text; events.append(item);
    }
    // Actualiza el valor de «scrollTop» para el siguiente paso.
    events.scrollTop = 0;
    // Actualiza el valor de «textContent» para el siguiente paso.
    document.getElementById("delivery-result").textContent = "Mensaje recuperado: «" + result.received + "». " +
      result.total + (result.total === 1 ? " bloque" : " bloques") + " · " + result.retries +
      (result.retries === 1 ? " bloque repetido." : " bloques repetidos.");
    // Ejecuta status con los datos de este paso.
    status();
  } catch (error) { status(error.message); }
  finally {
    // Actualiza el valor de «running» para el siguiente paso.
    running = false; exampleInput.disabled = false;
    // Actualiza el valor de «disabled» para el siguiente paso.
    button.disabled = scenario.disabled = false; button.textContent = "Simular entrega"; validateExample();
  }
}

// Ejecuta forEach con los datos de este paso.
topicButtons.forEach(button => button.addEventListener("click", () => showStep(Number(button.dataset.step))));
// Registra la reacción a «click» en el navegador.
previous.addEventListener("click", () => showStep(step - 1));
// Registra la reacción a «click» en el navegador.
next.addEventListener("click", () => showStep(step === panels.length - 1 ? 0 : step + 1));
// Registra la reacción a «input» en el navegador.
exampleInput.addEventListener("input", () => {
  // Evalúa validateExample() para decidir si entra en esta rama.
  if (validateExample()) status("Pulsa «Actualizar ejemplo» para usar este mensaje en el recorrido.");
  else status("El ejemplo debe tener entre 1 y 64 bytes. Un carácter acentuado puede ocupar más de un byte.");
});
// Registra la reacción a «submit» en el navegador.
document.getElementById("example-form").addEventListener("submit", event => { event.preventDefault(); if (!running) updateExample(); });
// Ejecuta forEach con los datos de este paso.
document.querySelectorAll("[data-damage]").forEach(button => button.addEventListener("click", () => {
  // Actualiza el valor de «damage» para el siguiente paso.
  damage = button.dataset.damage;
  // Ejecuta el paso que puede fallar y prepara su manejo o limpieza.
  try { renderIntegrity(LabDemo.inspect(activeText, damage)); } catch (error) { status(error.message); }
}));
// Registra la reacción a «click» en el navegador.
document.getElementById("run-delivery").addEventListener("click", runDelivery);
// Ejecuta updateExample con los datos de este paso.
updateExample();
