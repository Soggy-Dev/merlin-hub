/** An entry that lacks files says so on its page and in the list, and is quiet when nothing is missing. */
require("./load.cjs");
const test = require("node:test"), assert = require("node:assert"), React = require("react"), { createRoot } = require("react-dom/client"), { act } = React;
globalThis.fetch = async () => ({ ok: false, status: 503, json: async () => ({}) });
globalThis.ResizeObserver ??= class { observe() {} disconnect() {} };
if (!document.fonts) Object.defineProperty(document, "fonts", { value: { ready: Promise.resolve() } });
globalThis.getComputedStyle ??= (e) => window.getComputedStyle?.(e) ?? { columnGap: "0" }; globalThis.cancelAnimationFrame ??= clearTimeout; globalThis.requestAnimationFrame ??= (f) => setTimeout(f, 16);
for (const k of ["showModal", "close"]) HTMLElement.prototype[k] ??= function () {};
const BoardView = require("../components/hall/BoardView.tsx").default;
const entry = (more) => ({ id: "e1", rating: "result", rated_by: "gemma", short_title: "Hub", preview: "A hub.", asks: "", why: "", details: {}, worked_out: {}, on_board: false, doubts: [], created_at: "2026-12-31T10:00:00Z", source_agent: "CLAUDE", domain: "ENGINEERING", title: "Hub", summary: "s", audit_status: "AUDIT_DEFERRED", executive_summary: "", metrics: [], discrepancies: [], trends: [], next_steps: [], python_verification_output: "", plotly_chart: null, files: [], archived: false, is_test: false, is_baseline: false, ...more });
async function shown(e, open) {
  const box = document.body.appendChild(document.createElement("div")), root = createRoot(box), no = () => {};
  await act(async () => root.render(React.createElement(BoardView, { open, there: true, records: [e], all: [e], agents: [], topics: [], still: true, onOpen: no, onClose: no, onRate: no, onChanged: no, onAway: no })));
  const text = box.textContent; await act(async () => root.unmount()); return text;
}
test("files missing, on the page and in the list", async () => {
  const lacking = entry({ files_missing: ["hub.step", "Blender file"] }), page = { board: "results", entry: "e1" }, list = { board: "results", entry: null, listed: true };
  assert.match(await shown(lacking, page), /Files missing.*hub\.step.*Blender file.*drag them/); assert.match(await shown(lacking, list), /files missing/);
  for (const open of [page, list]) assert.doesNotMatch(await shown(entry({ files_missing: [] }), open), /files missing/i);
});
