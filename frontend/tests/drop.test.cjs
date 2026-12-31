/** Files dragged onto the hall: where they go, what is said, and that the browser never opens one in place of the page. */
require("./load.cjs");
const test = require("node:test"), assert = require("node:assert"), React = require("react"), { createRoot } = require("react-dom/client"), { act } = React;
const Drop = require("../components/hall/Drop.tsx").default;
let root, box, sent, said, refuse;
globalThis.XMLHttpRequest = class {
  upload = {};
  open(how, url) { this.url = new URL(url); }
  setRequestHeader() {}
  send(file) {
    const q = Object.fromEntries(this.url.searchParams); sent.push({ ...q, file });
    setTimeout(() => { const no = refuse(q.name); this.status = no ? 507 : 201; this.responseText = JSON.stringify(no ? { detail: no } : { submission_id: q.submission_id ?? "new1" }); this.onload(); });
  }
};
const file = (name) => ({ name, size: 3 * 1024 ** 2 }), item = (f, folder = false) => ({ kind: "file", getAsFile: () => f, webkitGetAsEntry: () => ({ isDirectory: folder }) });
const drag = async (type, items = [], types = ["Files"]) => { const e = new window.Event(type, { bubbles: true, cancelable: true }); e.dataTransfer = { types, items, dropEffect: "" }; await act(async () => { window.dispatchEvent(e); await new Promise((r) => setTimeout(r, 60)); }); return e; };
const show = async (props = {}) => { box = document.body.appendChild(document.createElement("div")); root = createRoot(box); await act(async () => root.render(React.createElement(Drop, { entry: null, away: false, onSay: (t) => said.push(t), onDone: () => said.push("read again"), ...props }))); };
test.beforeEach(() => { sent = []; said = []; refuse = () => ""; });
test.afterEach(async () => { await act(async () => root.unmount()); box.remove(); });

test("several files become one new entry", async () => {
  await show(); await drag("dragenter"); assert.match(box.textContent, /new entry/);
  const e = await drag("drop", [item(file("a b.step")), item(file("c.blend"))]); assert.ok(e.defaultPrevented); assert.equal(box.textContent, "");
  assert.deepEqual(sent.map(({ name, submission_id, title }) => [name, submission_id, title]), [["a b.step", undefined, "2 files: a b.step, c.blend"], ["c.blend", "new1", undefined]]);
  assert.deepEqual(said, ["read again", "2 of 2 files are with Merlin now. Your AIs can open them."]);
});
test("with an entry open they are added to it", async () => {
  await show({ entry: { id: "e1", name: "Pitch hub" } }); await drag("dragenter"); assert.match(box.textContent, /added to “Pitch hub”/);
  await drag("drop", [item(file("a.step"))]); assert.equal(sent[0].submission_id, "e1"); assert.equal(said[1], "a.step (3 MB) is with Merlin now. Your AIs can open it.");
});
test("one that is refused is named, the others still go", async () => {
  await show(); refuse = (n) => (n === "big.zip" ? "The storage is full" : ""); await drag("drop", [item(file("big.zip")), item(file("ok.pdf"))]);
  assert.equal(sent.length, 2); assert.equal(sent[1].submission_id, undefined); assert.match(said[1], /^1 of 2 files are with Merlin now.*Not added: big\.zip: The storage is full$/);
});
test("a folder is explained, and dragged words are left alone", async () => {
  await show(); await drag("drop", [item(file("x"), true)]); assert.deepEqual([sent.length, said[0]], [0, "A folder can’t be added as it is. Make a ZIP of it first."]);
  assert.equal((await drag("drop", [], ["text/plain"])).defaultPrevented, false);
});
test("in the vault nothing is taken, but the page stays", async () => { await show({ away: true }); const e = await drag("drop", [item(file("a.step"))]); assert.ok(e.defaultPrevented); assert.equal(sent.length, 0); });
