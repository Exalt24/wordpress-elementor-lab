// LIFESPAN: permanent (offline tests for the tidy-contact serverless function)
const test = require("node:test");
const assert = require("node:assert");
const { main } = require("../src/app/functions/tidy-contact.js");

test("tidies the shouted, padded name from the live workflow run", async () => {
  const out = await main({ query: { name: "  MARIA   santos ", phone: "0917 555 0147" } });
  assert.strictEqual(out.statusCode, 200);
  assert.deepStrictEqual(out.body, { name: "Maria Santos", phone: "+639175550147" });
});

test("answers in the shape HubSpot requires: statusCode, body and headers", async () => {
  const out = await main({ query: { name: "ana" } });
  assert.deepStrictEqual(Object.keys(out).sort(), ["body", "headers", "statusCode"]);
  assert.strictEqual(out.headers["Content-Type"], "application/json");
});

test("keeps an already international number", async () => {
  const out = await main({ query: { name: "juan dela cruz", phone: "+63 917 555 0147" } });
  assert.strictEqual(out.body.phone, "+639175550147");
  assert.strictEqual(out.body.name, "Juan Dela Cruz");
});

test("returns empty fields for a phone it cannot read and for no input", async () => {
  assert.deepStrictEqual((await main({ query: { name: "ana", phone: "12345" } })).body, { name: "Ana", phone: "" });
  assert.deepStrictEqual((await main({})).body, { name: "", phone: "" });
});
