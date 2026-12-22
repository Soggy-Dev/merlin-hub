/** Lets Node open the hall's own .tsx files, and stands in for the browser. `observe` refuses what isn't an element, as a browser does. */
const { JSDOM } = require("jsdom"), ts = require("typescript"), fs = require("fs"), path = require("path"), Module = require("module");
const dom = new JSDOM("<!doctype html><body></body>", { url: "http://localhost:3100/hall", pretendToBeVisual: true }), w = dom.window;
for (const k of ["window", "document", "HTMLElement", "HTMLDialogElement", "Element", "Node", "Event", "MouseEvent", "KeyboardEvent", "location"]) Object.defineProperty(globalThis, k, { value: k === "window" ? w : w[k], configurable: true, writable: true });
Object.defineProperty(globalThis, "navigator", { value: w.navigator, configurable: true });
globalThis.ResizeObserver = w.ResizeObserver = class {
  constructor(f) { this.f = f; }
  observe(e) { if (!(e instanceof w.Element)) throw new TypeError("Failed to execute 'observe' on 'ResizeObserver': parameter 1 is not of type 'Element'."); setTimeout(() => this.f([{ contentRect: { width: 600 } }])); }
  disconnect() {}
};
w.HTMLDialogElement.prototype.showModal = function () { this.setAttribute("open", ""); };
w.Element.prototype.scrollIntoView = () => {};
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const root = path.join(__dirname, ".."), find = Module._resolveFilename;
Module._resolveFilename = function (id, ...rest) { return find.call(this, id.startsWith("@/") ? path.join(root, id.slice(2)) : id, ...rest); };
for (const ext of [".ts", ".tsx"]) require.extensions[ext] = (m, file) => m._compile(ts.transpileModule(fs.readFileSync(file, "utf8"), { fileName: file, compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true } }).outputText, file);
require.extensions[".css"] = (m) => { m.exports = { __esModule: true, default: new Proxy({}, { get: (_, k) => String(k) }) }; };
