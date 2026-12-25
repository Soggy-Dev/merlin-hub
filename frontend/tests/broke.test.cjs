/* When the hall's page fails, it says so to the briefing program and loads itself anew only when it may. */
const { test } = require("node:test"), assert = require("node:assert/strict");
require("./load.cjs");
const { broke } = require("../components/hall/broke.ts");
const answer = (f) => { global.fetch = f; };
test("the error is sent, shortened, and the answer decides", async () => {
  let sent; answer(async (url, o) => { sent = { url, ...JSON.parse(o.body) }; return { ok: true, json: async () => ({ again: true }) }; });
  assert.equal(await broke("error", "x".repeat(5000)), true); assert.ok(sent.url.endsWith("/crash")); assert.equal(sent.what, "error"); assert.equal(sent.error.length, 1500);
  answer(async () => ({ ok: true, json: async () => ({ again: false }) })); assert.equal(await broke("picture", "lost"), false);
});
test("without the briefing program it never reloads by itself", async () => {
  answer(async () => { throw new Error("refused"); }); assert.equal(await broke("error", "x"), false);
  answer(async () => ({ ok: false, json: async () => ({}) })); assert.equal(await broke("error", "x"), false);
});
