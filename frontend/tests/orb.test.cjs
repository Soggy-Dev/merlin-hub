/* The open orb: every entry is either in it or in exactly one pile of what was set aside, and the numbers on the divisions are their entries. */
const { test } = require("node:test"), assert = require("node:assert/strict");
require("./load.cjs");
const N = require("../components/hall/useNodes.ts");
const topics = ["ENGINEERING", "SOFTWARE", "BUSINESS", "RESEARCH", "CREATIVE", "LIFE", "GENERAL"].map((id) => ({ id, name: id, covers: "" }));
let n = 0;
const entry = (domain, more = {}) => ({ id: `e${n++}`, domain, rating: "result", is_test: false, on_board: false, created_at: new Date(1e12 + n * 1e6).toISOString(), audit_status: "", doubts: [], ...more });
const many = (count, domain, more) => Array.from({ length: count }, () => entry(domain, more));

test("every entry is in the orb or set aside once", () => {
  const all = [...many(12, "SOFTWARE"), ...many(3, "BUSINESS", { rating: "needs_you" }), ...many(5, "SOFTWARE", { rating: "noise" }), ...many(4, "BUSINESS", { rating: "noise", is_test: true }), ...many(2, "RESEARCH", { on_board: true })];
  const records = all.filter((e) => !e.is_test && e.rating !== "noise"), { nodes, dots } = N.mapOf(records, topics), away = N.awayOf(all, many(2, "LIFE"), many(1, "LIFE"));
  assert.equal(dots.length, 15); assert.equal(away.length, 11 + 3); assert.equal(new Set([...dots.map((d) => d.id), ...away.map((a) => a.e.id)]).size, all.length + 3);
  assert.deepEqual(nodes.filter((x) => x.kind === "topic").map((x) => [x.id, x.count, x.waiting]), [["SOFTWARE", 12, 0], ["BUSINESS", 3, 3]]);
  assert.equal(dots.filter((d) => d.needs).length, 3);
});
test("one entry, all divisions and hundreds of entries stay inside the orb", () => {
  for (const records of [[], many(1, "LIFE"), topics.flatMap((t) => many(6, t.id)), [...many(400, "SOFTWARE"), ...many(80, "ENGINEERING"), ...many(1, "BUSINESS")]]) {
    const { dots } = N.mapOf(records, topics); assert.equal(dots.length, records.length);
    for (const d of dots) assert.ok(Math.hypot(d.at[0], d.at[1]) <= 0.971 && d.at.every(Number.isFinite));
  }
});
test("a division keeps its colour when others come and go", () => {
  const of = (r) => N.mapOf(r, topics).nodes.find((x) => x.id === "BUSINESS").tone;
  assert.deepEqual(of(many(1, "BUSINESS")), of(topics.flatMap((t) => many(3, t.id))));
});
