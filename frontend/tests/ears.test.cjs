// The microphone's side of the page: speech is found, a fan is not, and one microphone never stays open. Run with: npm test
require("./load.cjs");
globalThis.MutationObserver ??= window.MutationObserver; globalThis.cancelAnimationFrame ??= clearTimeout;
const { test } = require("node:test"), assert = require("node:assert"), React = require("react"), { createRoot } = require("react-dom/client");
const { FRAME, pcm } = require("../components/hall/ears.ts"), { onScreen, SCREEN } = require("../components/hall/screen.ts");
let seed = 7; const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647) * 2 - 1, frame = (level) => Float32Array.from({ length: FRAME }, () => rnd() * level * 1.73);

test("the sound is 16-bit and never runs over", () => { const p = pcm([new Float32Array(FRAME).fill(3), new Float32Array(FRAME).fill(-3)]); assert.equal(p.length, 2 * FRAME); assert.equal(p[0], 32767); assert.equal(p[FRAME], -32767); });
test("a link that was opened long ago is no longer that article", () => { SCREEN.article = "https://a.example/1"; SCREEN.clicked = Date.now(); assert.equal(onScreen().article, "https://a.example/1"); SCREEN.clicked = Date.now() - 700_000; assert.equal(onScreen().article, ""); });

test("held, the light is on; let go, the microphone is off, also when the window loses focus while the browser still asks", async () => {
  const { act } = React; document.body.innerHTML = "<main data-ready='true'></main><div id='r'></div>";
  let live = 0, give; Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { addEventListener() {}, enumerateDevices: async () => [], getUserMedia: ({ audio }) => audio.echoCancellation ? Promise.reject(new Error("one is enough")) : new Promise((ok) => { give = () => { live++; const t = { stop: () => { live--; }, label: "Demo microphone", getSettings: () => ({}) }; ok({ getTracks: () => [t], getAudioTracks: () => [t] }); }; }) } });
  let engine; globalThis.AudioContext = class { constructor(o) { engine ??= o; } state = "running"; audioWorklet = { addModule: async () => {} }; createMediaStreamSource() { return { connect() {}, disconnect() {} }; } async close() {} async suspend() {} async resume() {} }; globalThis.AudioWorkletNode = class { port = {}; disconnect() {} }; globalThis.URL.createObjectURL = () => "blob:x"; globalThis.URL.revokeObjectURL = () => {};
  globalThis.fetch = async (u) => ({ ok: true, json: async () => (/private\/voice/.test(u) ? { hears: true, here: true, listen: false } : {}) });
  const Mic = require("../components/hall/Mic.tsx").default, root = createRoot(document.getElementById("r")), tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
  await act(async () => root.render(React.createElement(Mic, { away: false, onDo() {}, onEntry() {} }))); const mic = () => document.querySelector("main button[aria-label='Hold to talk to Merlin']"), key = (type, on = window) => act(async () => { on.dispatchEvent(new window.KeyboardEvent(type, { key: " ", code: "Space", bubbles: true, cancelable: true })); });
  assert.ok(mic()); await key("keydown"); assert.match(document.querySelector("main").textContent, /Opening the microphone/); await act(async () => give()); await tick(); assert.equal(live, 1); assert.deepEqual(engine.sinkId, { type: "none" }, "tied to a loudspeaker, it loses sound whenever that stutters"); await key("keyup"); await tick(); assert.equal(live, 0); assert.doesNotMatch(document.querySelector("main").textContent, /Listening/);
  await key("keydown"); await act(async () => window.dispatchEvent(new window.Event("blur"))); await act(async () => give()); await tick(); assert.equal(live, 0, "let go while the browser was still asking");
  const field = document.createElement("input"); document.body.append(field); field.focus(); give = null; await key("keydown", field); assert.equal(give, null, "a space in a field is a space"); await key("keyup", field); field.remove();
  await act(async () => root.unmount());
});

test("he listens while the hall is open: the words stay hidden while they can be heard, and are shown when they can't", async () => {
  const { act } = React; document.body.innerHTML = "<main data-ready='true'></main><div id='r'></div>"; let live = 0, node, say = true, next = {}; let talk = () => ({}); const asked = [], how = { hears: true, here: true, listen: true, muted: false, captions: false, volume: 80, banker_volume: 80 };
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { addEventListener() {}, enumerateDevices: async () => [], getUserMedia: async () => { live++; const t = { stop: () => { live--; }, label: "Demo microphone", getSettings: () => ({}) }; return { getTracks: () => [t], getAudioTracks: () => [t] }; } } });
  const part = () => ({ connect(x) { return x; }, disconnect() {}, gain: { value: 1, setTargetAtTime() {}, cancelScheduledValues() {} }, getByteTimeDomainData() {} });
  Object.assign(globalThis.AudioContext.prototype, { createGain: part, createAnalyser: part, decodeAudioData: async () => ({}), createBufferSource() { const s = { connect() {}, stop() {}, start() { setTimeout(() => s.onended(), 5); } }; return s; } });
  globalThis.AudioWorkletNode = class { constructor() { node = this; } port = {}; disconnect() {} }; globalThis.requestAnimationFrame ??= (f) => setTimeout(f, 16);
  globalThis.fetch = async (u, o) => { u = String(u); asked.push(u); const j = (x) => ({ ok: true, json: async () => x, arrayBuffer: async () => new ArrayBuffer(8) });
    if (/private\/voice/.test(u)) { if (o?.body) Object.assign(how, JSON.parse(o.body)); return j({ ...how }); }
    if (/private\/listen/.test(u)) { const a = next; next = {}; return j({ speech: false, ...a }); }
    if (/private\/talk/.test(u)) return j({ heard: "", who: "merlin", name: "Merlin", said: "It is noon, Sir.", parts: ["It is noon, Sir."], sources: [], do: {}, later: "", ...talk(JSON.parse(o.body)) });
    if (/private\/say/.test(u) && !say) return { ok: false, json: async () => ({ error: "The voice is gone." }) }; return j({}); };
  const Mic = require("../components/hall/Mic.tsx").default, voice = require("../components/hall/voice.ts"); await voice.readManner();
  const root = createRoot(document.getElementById("r")), wait = (n = 60) => act(async () => { await new Promise((r) => setTimeout(r, n)); }), hear = async (a) => { next = a; await act(async () => { for (let i = 0; i < 4; i++) node.port.onmessage({ data: [performance.now() / 1000, new Float32Array(FRAME)] }); }); await wait(); }, box = () => document.querySelector("aside[aria-label='Merlin']"), lamp = () => document.querySelector("[data-lamp]").dataset.lamp;
  await act(async () => root.render(React.createElement(Mic, { away: false, onDo() {}, onEntry() {} }))); await wait(); assert.equal(live, 1, "the echo canceller spoils what the owner says, so it is off while he is silent"); assert.equal(lamp(), "listening");
  await hear({}); assert.ok(asked.some((u) => /listen\?id=.*open=0/.test(u))); assert.ok(!asked.some((u) => /talk/.test(u)), "nothing was asked of him");
  await hear({ text: "what time is it?" }); assert.ok(asked.some((u) => /private\/say/.test(u))); assert.equal(box(), null, "heard, so not shown");
  asked.length = 0; await hear({}); assert.ok(asked.some((u) => /open=1/.test(u)), "for a while no name is needed");
  say = false; await hear({ text: "what time is it?" }); assert.match(box().textContent, /It is noon, Sir/); say = true;
  talk = (b) => b.later ? { said: "People cheered.", parts: ["People cheered."], goes_on: true } : { said: "It fell in 1989, Sir.", parts: ["It fell in 1989, Sir."], later: "t1", goes_on: true };
  asked.length = 0; await hear({ text: "when did it fall?" }); await wait(200); assert.deepEqual(asked.filter((u) => /talk|say/.test(u)).map((u) => (/talk/.test(u) ? "talk" : "say")).sort(), ["say", "say", "talk", "talk"], "his first sentence, and the rest while it is heard, each made once");
  say = false; await hear({ text: "when did it fall?" }); await wait(200); assert.match(box().textContent, /It fell in 1989, Sir\. People cheered\./, "without sound the whole answer is shown"); say = true;
  await act(async () => document.querySelector("button[aria-label='Mute']").click()); await wait(); assert.equal(live, 0, "muted: the microphone is off"); assert.equal(lamp(), "off");
  await act(async () => root.unmount());
});

test("the microphone that is picked is the one that is opened; another one is refused, and an unplugged one is the Windows default", async () => {
  const ears = require("../components/hall/ears.ts"), asked = []; let plugged = true, liar = false;
  const list = () => [{ kind: "audioinput", deviceId: "default", label: "Default - Demo laptop mic" }, { kind: "audioinput", deviceId: "communications", label: "Communications - Demo laptop mic" }, { kind: "audioinput", deviceId: "a1", label: "Demo laptop mic" }, ...(plugged ? [{ kind: "audioinput", deviceId: "b2", label: "Demo headset (1a2b:3c4d)" }] : [])];
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { addEventListener() {}, enumerateDevices: async () => list(), getUserMedia: async ({ audio }) => { asked.push(audio); const id = liar ? "a1" : audio.deviceId.exact, t = { stop() {}, label: list().find((d) => d.deviceId === id).label, getSettings: () => ({ deviceId: id, sampleRate: 48000 }) }; return { getTracks: () => [t], getAudioTracks: () => [t] }; } } });
  await ears.look(); ears.change({ mic: { id: "b2", label: "Demo headset" } });
  const one = await ears.open(() => {}, () => {}); assert.equal(asked.at(-1).deviceId.exact, "b2"); assert.equal(asked.at(-1).noiseSuppression, false); assert.equal(asked.at(-1).autoGainControl, false); assert.equal(asked.at(-1).echoCancellation, false); assert.equal(one.name, "Demo headset"); assert.equal(one.fell, ""); one.close();
  liar = true; await assert.rejects(ears.open(() => {}, () => {}), /instead of Demo headset/); liar = false;
  plugged = false; await ears.look(); const two = await ears.open(() => {}, () => {}); assert.equal(asked.at(-1).deviceId.exact, "default"); assert.equal(two.name, "Demo laptop mic"); assert.equal(two.fell, "Demo headset"); two.close();
  ears.change({ mic: null });
});
test("silence, a whisper and a shout are told apart", () => {
  const { weigh, verdict } = require("../components/hall/ears.ts"), at = (l) => weigh(Array.from({ length: 40 }, () => frame(l)));
  assert.ok(weigh([new Float32Array(FRAME)]).silent); assert.ok(!at(0.004).silent); assert.equal(verdict(at(0.006)), "Too quiet"); assert.equal(verdict(at(0.08)), "Good"); assert.equal(verdict(at(0.6)), "Too loud");
});
test("while he is heard the frames come from the microphone without his echo, and are marked", async () => {
  const ears = require("../components/hall/ears.ts"); let node; globalThis.AudioWorkletNode = class { constructor() { node = this; } port = {}; disconnect() {} };
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { addEventListener() {}, enumerateDevices: async () => [], getUserMedia: async ({ audio }) => { open.push(audio.echoCancellation); const t = { stop() { open.splice(open.indexOf(audio.echoCancellation), 1); }, label: "Demo microphone", getSettings: () => ({}) }; return { getTracks: () => [t], getAudioTracks: () => [t] }; } } });
  const got = [], open = [], ear = await ears.open((f, his) => got.push([f[0], his]), () => {}), send = () => node.port.onmessage({ data: [performance.now() / 1000, new Float32Array(FRAME).fill(0.25), new Float32Array(FRAME).fill(0.5)] });
  send(); assert.deepEqual(open, [false]); ears.heard(true); await null; await null; await null; assert.deepEqual(open, [false, true], "the second one only while he speaks"); send(); ears.heard(false); send(); await new Promise((r) => setTimeout(r, 400)); send(); assert.deepEqual(open, [false]);
  ears.brace(); ears.heard(false); ears.brace(); await new Promise((r) => setTimeout(r, 400)); assert.deepEqual(open, [false, true], "the end of one sentence does not close it for the next"); ear.close(); assert.deepEqual(open, []);
  assert.deepEqual(got, [[0.25, 0], [0.5, 1], [0.5, 1], [0.25, 0]]);
});
test("what he heard last is shown with its sound, and one button deletes it", async () => {
  const { act } = React, { Lately } = require("../components/hall/Lately.tsx"), sent = []; document.body.innerHTML = "<div id='r'></div>";
  let kept = { on: true, rows: [{ id: "1700000000000-0a1b2c3d", at: 1_700_000_000, heard: "Merlin, open the fault.", meant: "open the fault.", ask: "open the vault.", model: "Whisper", way: "always on", seconds: 2.1 }] };
  globalThis.fetch = async (u, o) => { if (o?.body) { sent.push(JSON.parse(o.body)); kept = { on: !("on" in sent.at(-1)) || sent.at(-1).on, rows: [], said: "1 deleted." }; } return { ok: true, json: async () => kept }; };
  const root = createRoot(document.getElementById("r")), wait = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); }), text = () => document.body.textContent;
  await act(async () => root.render(React.createElement(Lately))); await wait();
  assert.match(text(), /Merlin, open the fault\..*Taken as: open the fault\..*He asked first: open the vault\..*Whisper, always on, 2\.1 s/); assert.match(document.querySelector("audio").src, /private\/heard\?sound=1700000000000-0a1b2c3d$/); assert.equal(document.querySelector("audio").crossOrigin, "anonymous", "or the briefing refuses it");
  await act(async () => [...document.querySelectorAll("button")].find((b) => b.textContent === "Delete all").click()); await wait(); assert.deepEqual(sent, [{ delete: true }]); assert.match(text(), /1 deleted\..*Nothing yet\./); assert.equal(document.querySelector("audio"), null);
  await act(async () => document.querySelector("input[role=switch]").click()); await wait(); assert.deepEqual(sent[1], { on: false }); await act(async () => root.unmount());
});
