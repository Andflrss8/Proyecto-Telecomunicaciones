// Carga "node:test" para usar su API en Node.js.
const { test } = require("node:test");
// Carga "node:assert/strict" para usar su API en Node.js.
const assert = require("node:assert/strict");
// Carga "../app/static/lab-demo.js" para usar su API en Node.js.
const Lab = require("../app/static/lab-demo.js");

// Caso automatizado que verifica el comportamiento descrito en el título.
test("the example counts UTF-8 bytes and explains multi-byte characters accurately", () => {
  // Define el valor de «info» a partir de inspect.
  const info = Lab.inspect("ñ🚀");
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(info.bytes.length, 6);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(info.total, 1);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(info.first, "ñ");
  // Comprueba el resultado esperado de este caso de prueba.
  assert.deepEqual(info.firstBits, ["11000011", "10110001"]);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.deepEqual(info.toneBits, [..."11000011"].map(Number));
  // Comprueba el resultado esperado de este caso de prueba.
  assert.deepEqual(info.received.payload, info.bytes);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("a real protected acoustic frame repairs one bit and rejects greater damage", () => {
  // Define el valor de «original» a partir de inspect.
  const original = Lab.inspect("Hola"), repaired = Lab.inspect("Hola", "light"), damaged = Lab.inspect("Hola", "heavy");
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(original.corrected, 0);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(repaired.corrected, 1);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.deepEqual(repaired.received.payload, original.bytes);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(damaged.received, null);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(damaged.rejected, true);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(repaired.crc, original.crc);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("clean delivery runs through the real modem and final acoustic confirmation", async () => {
  // Define el resultado de la operación.
  const result = await Lab.run("a" + "🚀".repeat(15) + "xyz");
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(result.bytes.length, 64); assert.equal(result.total, 4);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(result.received, result.text); assert.equal(result.retries, 0);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(result.events.filter(event => event.type === "data").length, 4);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.match(result.events.at(-1).text, /mensaje completo/);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("losing one block repeats that block without repeating confirmed ones", async () => {
  // Define el resultado de la operación.
  const result = await Lab.run("123456789012345678901234567890123456789", "lost");
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(result.received, result.text); assert.equal(result.retries, 1);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.deepEqual(result.events.filter(event => event.type === "data").map(event => event.part), [1, 2, 2, 3]);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(result.events.filter(event => event.type === "loss").length, 1);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("a CRC-rejected block needs retransmission before the final message appears", async () => {
  // Define el resultado de la operación.
  const result = await Lab.run("Hola", "damaged");
  // Comprueba el resultado esperado de este caso de prueba.
  assert.equal(result.received, "Hola"); assert.equal(result.retries, 1);
  // Comprueba el resultado esperado de este caso de prueba.
  assert.match(result.events.find(event => event.type === "loss").text, /descarta/);
});

// Caso automatizado que verifica el comportamiento descrito en el título.
test("blank and oversized examples fail without silently shortening the message", async () => {
  // Recorre el resultado y procesa cada valor.
  for (const value of ["  ", "🚀".repeat(17)]) {
    // Verifica que esta entrada termine con un error controlado.
    assert.throws(() => Lab.inspect(value), /64 bytes/);
    // Verifica que esta entrada termine con un error controlado.
    await assert.rejects(Lab.run(value), /64 bytes/);
  }
});
