/* Light mode: every entry is one light on a branch of its topic's neuron, in sight and clear of the others, a new one hardly moves the rest, and nothing of the 3D hall is loaded. */
const { test } = require("node:test"), assert = require("node:assert/strict"), fs = require("fs"), path = require("path");
require("./load.cjs");
const W = require("../components/hall/web.ts"), O = require("../app/hall/light/orb.ts");
const order = ["ENGINEERING", "SOFTWARE", "BUSINESS", "RESEARCH", "CREATIVE", "LIFE", "GENERAL"];
let n = 0;
const entry = (domain, more = {}) => ({ id: `e${n++}`, domain, rating: "result", created_at: new Date(1e12 + n * 1e6).toISOString(), ...more });
const many = (count, domain) => Array.from({ length: count }, () => entry(domain));
const cases = { none: [], one: many(1, "LIFE"), "3 topics, 20 entries": [...many(9, "SOFTWARE"), ...many(7, "ENGINEERING"), ...many(4, "RESEARCH")], "7 topics, 20 entries": order.flatMap((t, i) => many(i ? 3 : 2, t)), "3 topics, 300 entries": [...many(170, "ENGINEERING"), ...many(110, "SOFTWARE"), ...many(20, "LIFE")], "7 topics, 300 entries": order.flatMap((t, i) => many([90, 60, 40, 45, 25, 25, 15][i], t)), "a topic no longer on the list": [...many(400, "SOFTWARE"), ...many(2, "OLD_TOPIC")] };

for (const [name, records] of Object.entries(cases)) test(`${name}: each entry has one light, in sight and in its own topic`, () => {
  const web = W.webOf(records, order), view = O.viewOf(16 / 9, 0, 1, 0, 0);
  assert.deepEqual(web.nodes.map((q) => q.id).sort(), records.map((e) => e.id).sort());
  assert.deepEqual(web.topics.map((t) => t.id).sort(), [...new Set(records.map((e) => e.domain))].sort()); // only topics that hold something
  assert.equal(web.strands.data.length, web.strands.own.length * W.WIDE); assert.ok(web.strands.data.every(Number.isFinite));
  web.nodes.forEach((q, i) => {
    assert.equal(q.at, i); assert.equal(web.topics[q.topic].id, records.find((e) => e.id === q.id).domain);
    const [x, y] = O.where(view, q.p, 1600, 900); assert.ok(x > 10 && x < 1590 && y > 40 && y < 850, `${q.id} at ${x} ${y}`);
    let u = q, steps = 0; while (u.par) { assert.equal(u.par.topic, q.topic); assert.ok(u.d > u.par.d); u = u.par; steps++; } assert.ok(steps <= records.length); // its branch leads back to the core
  });
});
test("300 entries can still be told apart, and small ones make room for many", () => {
  for (const k of ["3 topics, 300 entries", "7 topics, 300 entries"]) {
    const web = W.webOf(cases[k], order), view = O.viewOf(16 / 9, 0, 1, 0, 0), at = web.nodes.map((q) => O.where(view, q.p, 1600, 900));
    const gaps = at.map((a, i) => Math.min(...at.map((b, j) => (i === j ? 9999 : Math.hypot(a[0] - b[0], a[1] - b[1]))))).sort((a, b) => a - b); assert.ok(gaps[150] > 28, `half of them have ${gaps[150]} px round them`); assert.ok(gaps[15] > 9, `${gaps[15]}`);
    const hit = web.nodes.filter((q, i) => O.near(web, view, ...at[i], 1600, 900).node === q).length; assert.equal(hit, 300); // each one can be pointed at
  }
});
test("the same entries give the same picture, and a new one hardly moves the others", () => {
  const records = cases["3 topics, 20 entries"], a = W.webOf(records, order), b = W.webOf([...records].reverse(), order), c = W.webOf([...records, entry("SOFTWARE")], order);
  assert.deepEqual(a.strands, b.strands); for (const q of a.nodes) { const now = c.nodes.find((x) => x.id === q.id); assert.ok(Math.hypot(q.p[0] - now.p[0], q.p[1] - now.p[1]) < 1.6, q.id); }
});
test("what needs the owner is marked, and lighting something lights its whole way to the core", () => {
  const e = entry("SOFTWARE", { rating: "needs_you" }), web = W.webOf([...many(30, "SOFTWARE"), e, ...many(5, "LIFE")], order), q = web.nodes.find((x) => x.id === e.id);
  assert.deepEqual(web.nodes.filter((x) => x.needs), [q]); const on = W.pathsOf(web, [q]); assert.ok(on.own.has(W.trunk(q.topic)) && on.own.has(q.at) && on.topics.has(q.topic)); for (let u = q; u; u = u.par) assert.ok(on.own.has(u.at));
  assert.equal(on.topics.size, 1);
});
test("pointing finds the light, the middle of a topic, or nothing; and the list on the right hides no light", () => {
  const web = W.webOf(cases["3 topics, 20 entries"], order), view = O.viewOf(16 / 9, 3, 1, 0.4, -0.2), q = web.nodes[5];
  assert.equal(O.near(web, view, ...O.where(view, q.p, 1600, 900), 1600, 900).node, q); assert.equal(O.near(web, view, 800, 890, 1600, 900), null);
  const all = W.webOf(cases["7 topics, 300 entries"], order), beside = O.viewOf(16 / 9, 0, 1, 0, 0, 1); for (const x of all.nodes) { const [at] = O.where(beside, x.p, 1600, 900); assert.ok(at > 0 && at < 1136, `${at}`); }
});
test("light mode loads no 3D: not itself, and not through what it uses; and nothing from another computer", () => {
  const root = path.join(__dirname, ".."), seen = new Set(), wrong = [];
  const read = (file) => {
    if (seen.has(file)) return; seen.add(file); const text = fs.readFileSync(file, "utf8");
    for (const m of text.matchAll(/^(?:import|export)\s+(?!type\b)[^;]*?from\s+"([^"]+)"|import\("([^"]+)"\)|^import\s+"([^"]+)"/gm)) {
      const id = m[1] ?? m[2] ?? m[3]; if (/^three|^@react-three/.test(id)) wrong.push(`${path.relative(root, file)}: ${id}`);
      if (!/^[.@]\/|^\.\./.test(id) || /\.css$|\.json$/.test(id)) continue;
      const at = id.startsWith("@/") ? path.join(root, id.slice(2)) : path.join(path.dirname(file), id), found = [".ts", ".tsx"].map((x) => at + x).find(fs.existsSync); if (found) read(found);
    }
  };
  read(path.join(root, "app/hall/light/page.tsx")); assert.deepEqual(wrong, []); assert.ok(seen.size > 15);
  for (const f of fs.readdirSync(path.join(root, "app/hall/light"))) assert.doesNotMatch(fs.readFileSync(path.join(root, "app/hall/light", f), "utf8"), /https:\/\//, f);
  const layout = fs.readFileSync(path.join(root, "app/hall/layout.tsx"), "utf8"); assert.doesNotMatch(layout, /EB_Garamond/); for (const m of layout.matchAll(/path: "([^"]+)"/g)) assert.ok(fs.existsSync(path.join(root, "app/hall", m[1])), m[1]);
});
