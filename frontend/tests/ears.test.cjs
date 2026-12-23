// The microphone's side of the page: speech is found, a fan is not, and one microphone never stays open. Run with: npm test
require("./load.cjs");
globalThis.MutationObserver ??= window.MutationObserver; globalThis.cancelAnimationFrame ??= clearTimeout;
const { test } = require("node:test"), assert = require("node:assert"), React = require("react"), { createRoot } = require("react-dom/client");
const { Finder, FRAME, pcm } = require("../components/hall/ears.ts"), { onScreen, SCREEN } = require("../components/hall/screen.ts");
let seed = 7; const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647) * 2 - 1, frame = (level) => Float32Array.from({ length: FRAME }, () => rnd() * level * 1.73), feed = (f, level, n, quick) => { const out = []; for (let i = 0; i < n; i++) { const g = f.hear(frame(level), quick); if (g) out.push([i, g]); } return out; };

test("speech is found, with the half second before it, and ends after a pause", () => {
  const f = new Finder(); assert.equal(feed(f, 0.002, 60).length, 0);
  const [[at, begun]] = feed(f, 0.08, 40); assert.equal(begun, "begun"); assert.ok(at * 32 <= 200, "his voice has to stop within half a second");
  const [[, sound]] = feed(f, 0.002, 40); assert.ok(sound.length >= 55 && sound.length <= 90); assert.ok(!f.on);
});
test("a fan that starts becomes the room, and speech above it is still found", () => { const f = new Finder(); feed(f, 0.002, 30); feed(f, 0.02, 1200); assert.equal(feed(f, 0.02, 400).filter(([, g]) => g === "begun").length, 0); assert.equal(feed(f, 0.2, 10)[0][1], "begun"); });
test("a click is not speech, and nobody is recorded for longer than twelve seconds", () => { const f = new Finder(); feed(f, 0.002, 30); assert.equal(feed(f, 0.3, 2).length, 0); feed(f, 0.002, 30); const all = feed(f, 0.2, 400); assert.equal(all[0][1], "begun"); assert.ok(all[1][1].length * FRAME / 16000 <= 12.1); });
test("the sound is 16-bit and never runs over", () => { const p = pcm([new Float32Array(FRAME).fill(3), new Float32Array(FRAME).fill(-3)]); assert.equal(p.length, 2 * FRAME); assert.equal(p[0], 32767); assert.equal(p[FRAME], -32767); });
test("a link that was opened long ago is no longer that article", () => { SCREEN.article = "https://a.example/1"; SCREEN.clicked = Date.now(); assert.equal(onScreen().article, "https://a.example/1"); SCREEN.clicked = Date.now() - 700_000; assert.equal(onScreen().article, ""); });

test("held, the light is on; let go, the microphone is off, also when the window loses focus while the browser still asks", async () => {
  const { act } = React; document.body.innerHTML = "<main data-ready='true'></main><div id='r'></div>";
  let live = 0, give; Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { addEventListener() {}, enumerateDevices: async () => [], getUserMedia: () => new Promise((ok) => { give = () => { live++; const t = { stop: () => { live--; }, label: "Demo microphone", getSettings: () => ({}) }; ok({ getTracks: () => [t], getAudioTracks: () => [t] }); }; }) } });
  globalThis.AudioContext = class { state = "running"; audioWorklet = { addModule: async () => {} }; createMediaStreamSource() { return { connect() {}, disconnect() {} }; } async close() {} async suspend() {} async resume() {} }; globalThis.AudioWorkletNode = class { port = {}; disconnect() {} }; globalThis.URL.createObjectURL = () => "blob:x"; globalThis.URL.revokeObjectURL = () => {};
  globalThis.fetch = async (u) => ({ ok: true, json: async () => (/private\/voice/.test(u) ? { hears: true, here: true, wake: false } : {}) });
  const Mic = require("../components/hall/Mic.tsx").default, root = createRoot(document.getElementById("r")), tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
  await act(async () => root.render(React.createElement(Mic, { away: false, onDo() {}, onEntry() {} }))); const mic = () => document.querySelector("main button[aria-label='Hold to talk to Merlin']"), key = (type, on = window) => act(async () => { on.dispatchEvent(new window.KeyboardEvent(type, { key: " ", code: "Space", bubbles: true, cancelable: true })); });
  assert.ok(mic()); await key("keydown"); assert.match(document.querySelector("main").textContent, /Opening the microphone/); await act(async () => give()); await tick(); assert.equal(live, 1); await key("keyup"); await tick(); assert.equal(live, 0); assert.doesNotMatch(document.querySelector("main").textContent, /Listening/);
  await key("keydown"); await act(async () => window.dispatchEvent(new window.Event("blur"))); await act(async () => give()); await tick(); assert.equal(live, 0, "let go while the browser was still asking");
  const field = document.createElement("input"); document.body.append(field); field.focus(); give = null; await key("keydown", field); assert.equal(give, null, "a space in a field is a space"); await key("keyup", field); field.remove();
  await act(async () => root.unmount());
});

test("the microphone that is picked is the one that is opened; another one is refused, and an unplugged one is the Windows default", async () => {
  const ears = require("../components/hall/ears.ts"), asked = []; let plugged = true, liar = false;
  const list = () => [{ kind: "audioinput", deviceId: "default", label: "Default - Demo laptop mic" }, { kind: "audioinput", deviceId: "communications", label: "Communications - Demo laptop mic" }, { kind: "audioinput", deviceId: "a1", label: "Demo laptop mic" }, ...(plugged ? [{ kind: "audioinput", deviceId: "b2", label: "Demo headset (1a2b:3c4d)" }] : [])];
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { addEventListener() {}, enumerateDevices: async () => list(), getUserMedia: async ({ audio }) => { asked.push(audio); const id = liar ? "a1" : audio.deviceId.exact, t = { stop() {}, label: list().find((d) => d.deviceId === id).label, getSettings: () => ({ deviceId: id, sampleRate: 48000 }) }; return { getTracks: () => [t], getAudioTracks: () => [t] }; } } });
  await ears.look(); ears.change({ mic: { id: "b2", label: "Demo headset" }, clean: false });
  const one = await ears.open(() => {}, () => {}); assert.equal(asked.at(-1).deviceId.exact, "b2"); assert.equal(asked.at(-1).noiseSuppression, false); assert.equal(one.name, "Demo headset"); assert.equal(one.fell, ""); one.close();
  liar = true; await assert.rejects(ears.open(() => {}, () => {}), /instead of Demo headset/); liar = false;
  plugged = false; await ears.look(); const two = await ears.open(() => {}, () => {}); assert.equal(asked.at(-1).deviceId.exact, "default"); assert.equal(two.name, "Demo laptop mic"); assert.equal(two.fell, "Demo headset"); two.close();
  ears.change({ mic: null, clean: true });
});
test("silence, a whisper and a shout are told apart", () => {
  const { weigh, verdict } = require("../components/hall/ears.ts"), at = (l) => weigh(Array.from({ length: 40 }, () => frame(l)));
  assert.ok(weigh([new Float32Array(FRAME)]).silent); assert.ok(!at(0.004).silent); assert.equal(verdict(at(0.006)), "Too quiet"); assert.equal(verdict(at(0.08)), "Good"); assert.equal(verdict(at(0.6)), "Too loud");
});
