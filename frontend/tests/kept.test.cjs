/** Export control in Settings: it shows what is on, and each switch does what it says. */
require("./load.cjs");
const test = require("node:test"), assert = require("node:assert"), React = require("react"), { createRoot } = require("react-dom/client"), { act } = React;
let kept, sent = [];
globalThis.fetch = async (url, init) => {
  const body = init?.body && JSON.parse(init.body); if (body) sent.push([String(url).split("/api/")[1], body]);
  if (String(url).includes("topics.json")) return { ok: true, json: async () => ({ topics: [{ id: "SOFTWARE", name: "Software", covers: "", words: [] }, { id: "LIFE", name: "Life", covers: "", words: [] }] }) };
  if (body && "topic" in body) kept.topics = body.on ? [...kept.topics, body.topic] : kept.topics.filter((t) => t !== body.topic); else if (body) kept.hold = body.on;
  return { ok: true, status: 200, json: async () => (body && !("topic" in body) ? { hold: kept.hold } : body ? { topics: kept.topics } : { ...kept }) };
};
const Kept = require("../components/hall/Kept.tsx").default, settle = () => act(async () => { await new Promise((r) => setTimeout(r, 30)); });
test("switches off a topic and turns the question on", async () => {
  kept = { topics: ["SOFTWARE"], hold: false }; const box = document.body.appendChild(document.createElement("div")), root = createRoot(box); await act(async () => root.render(React.createElement(Kept))); await settle();
  const all = () => [...box.querySelectorAll("input")].map((i) => i.checked); assert.deepEqual(all(), [true, false, false]); assert.match(box.textContent, /On for Software/);
  await act(async () => box.querySelectorAll("input")[0].click()); await settle(); assert.deepEqual(all(), [false, false, false]); assert.match(box.textContent, /Off for every topic/);
  await act(async () => box.querySelectorAll("input")[2].click()); await settle(); assert.deepEqual(all(), [false, false, true]);
  assert.deepEqual(sent, [["export-topics", { topic: "SOFTWARE", on: false }], ["export-hold", { on: true }]]); await act(async () => root.unmount());
});
