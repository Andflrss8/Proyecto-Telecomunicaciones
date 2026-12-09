const { test } = require("node:test");
const assert = require("node:assert/strict");
const Lab = require("../app/static/lab-demo.js");

test("the example counts UTF-8 bytes and explains multi-byte characters accurately", () => {
  const info = Lab.inspect("ñ🚀");
  assert.equal(info.bytes.length, 6);
  assert.equal(info.total, 1);
  assert.equal(info.first, "ñ");
  assert.deepEqual(info.firstBits, ["11000011", "10110001"]);
  assert.deepEqual(info.toneBits, [..."11000011"].map(Number));
  assert.deepEqual(info.received.payload, info.bytes);
});

test("a real protected acoustic frame repairs one bit and rejects greater damage", () => {
  const original = Lab.inspect("Hola"), repaired = Lab.inspect("Hola", "light"), damaged = Lab.inspect("Hola", "heavy");
  assert.equal(original.corrected, 0);
  assert.equal(repaired.corrected, 1);
  assert.deepEqual(repaired.received.payload, original.bytes);
  assert.equal(damaged.received, null);
  assert.equal(damaged.rejected, true);
  assert.equal(repaired.crc, original.crc);
});

test("clean delivery runs through the real modem and final acoustic confirmation", async () => {
  const result = await Lab.run("a" + "🚀".repeat(15) + "xyz");
  assert.equal(result.bytes.length, 64); assert.equal(result.total, 4);
  assert.equal(result.received, result.text); assert.equal(result.retries, 0);
  assert.equal(result.events.filter(event => event.type === "data").length, 4);
  assert.match(result.events.at(-1).text, /mensaje completo/);
});

test("losing one block repeats that block without repeating confirmed ones", async () => {
  const result = await Lab.run("123456789012345678901234567890123456789", "lost");
  assert.equal(result.received, result.text); assert.equal(result.retries, 1);
  assert.deepEqual(result.events.filter(event => event.type === "data").map(event => event.part), [1, 2, 2, 3]);
  assert.equal(result.events.filter(event => event.type === "loss").length, 1);
});

test("a CRC-rejected block needs retransmission before the final message appears", async () => {
  const result = await Lab.run("Hola", "damaged");
  assert.equal(result.received, "Hola"); assert.equal(result.retries, 1);
  assert.match(result.events.find(event => event.type === "loss").text, /descarta/);
});

test("blank and oversized examples fail without silently shortening the message", async () => {
  for (const value of ["  ", "🚀".repeat(17)]) {
    assert.throws(() => Lab.inspect(value), /64 bytes/);
    await assert.rejects(Lab.run(value), /64 bytes/);
  }
});
