/* Light mode: every entry is one node in its topic's cluster, clusters keep apart, links are few, and nothing of the 3D hall is loaded. */
const { test } = require("node:test"), assert = require("node:assert/strict"), fs = require("fs"), path = require("path");
require("./load.cjs");
const W = require("../components/hall/web.ts");
const order = ["ENGINEERING", "SOFTWARE", "BUSINESS", "RESEARCH", "CREATIVE", "LIFE", "GENERAL"];
let n = 0;
const entry = (domain, title = "", more = {}) => ({ id: `e${n++}`, domain, title, short_title: "", preview: "", rating: "result", created_at: new Date(1e12 + n * 1e6).toISOString(), audit_status: "", doubts: [], ...more });
const many = (count, domain) => Array.from({ length: count }, (_, i) => entry(domain, `thing ${"abcdefg"[i % 7].repeat(4)}`));

test("one node for each entry, inside the orb, and the clusters keep apart", () => {
  for (const records of [[], many(1, "LIFE"), many(30, "SOFTWARE"), order.flatMap((t) => many(6, t)), [...many(300, "SOFTWARE"), ...many(80, "ENGINEERING"), ...many(1, "BUSINESS"), ...many(2, "OLD_TOPIC")]]) {
    const web = W.webOf(records, order); assert.equal(new Set(web.spots.map((s) => s.id)).size, records.length);
    for (const s of web.spots) assert.ok(Number.isFinite(s.x) && Math.hypot(s.x, s.y) < 1.04, `${s.x} ${s.y}`);
    web.topics.forEach((a, i) => web.topics.slice(i + 1).forEach((b) => assert.ok(Math.hypot(a.x - b.x, a.y - b.y) >= (a.r + b.r) * 0.93, `${a.id} ${b.id}`)));
    for (const s of web.spots) { const t = web.topics.find((q) => q.id === s.topic); assert.ok(Math.hypot(s.x - t.x, s.y - t.y) <= t.r * 1.1); }
    assert.ok(web.links.length <= records.length * 3.2 + 6); for (const l of web.links) assert.ok(web.spots[l.a] && web.spots[l.b] && l.a !== l.b);
  }
});
test("what belongs together is linked, also across topics", () => {
  const a = entry("ENGINEERING", "Winglet flutter tunnel measurement"), b = entry("RESEARCH", "Paper on winglet flutter in a tunnel"), web = W.webOf([a, b, ...many(9, "ENGINEERING"), ...many(9, "RESEARCH")], order), at = (e) => web.spots.findIndex((s) => s.id === e.id);
  assert.ok(web.links.some((l) => !l.near && [l.a, l.b].sort().join() === [at(a), at(b)].sort().join()));
});
test("the node under the pointer is the nearest one, and empty space is empty", () => {
  const web = W.webOf(many(20, "LIFE"), order), s = web.spots[7];
  assert.equal(W.under(web, s.x, s.y, 0.02), 7); assert.equal(W.under(web, 0, 0.9, 0.02), -1);
});
test("light mode loads no 3D: not itself, and not through what it uses", () => {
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
});
