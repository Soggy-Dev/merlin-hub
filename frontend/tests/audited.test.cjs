// Which model audited an entry, and what the others said. Run with: npm test
require("./load.cjs");
const { test } = require("node:test"), assert = require("node:assert"), { auditedBy, modelName } = require("../components/status.ts");
const busy = { model: "gemini-helium", problem: "HTTP 503: This model is busy." };
test("names a model the way people do", () => { assert.equal(modelName("gemini-4-hydrogen"), "Gemini 4 Hydrogen"); assert.equal(modelName("gemma4:e2b"), "gemma4:e2b"); });
test("says who did it, and why the first one didn't", () => assert.deepEqual(auditedBy({ audit_status: "VERIFIED", audit_model: "gemini-4-hydrogen", audit_tries: [busy] }), ["Audited by Gemini 4 Hydrogen.", "Gemini Helium didn’t answer: HTTP 503: This model is busy."]));
test("a deferred audit shows every error", () => assert.deepEqual(auditedBy({ audit_status: "AUDIT_DEFERRED", audit_model: "", audit_tries: [busy, { model: "gemini-4-hydrogen", problem: "no answer within 120 seconds" }] }), ["No model could audit it yet.", "Gemini Helium didn’t answer: HTTP 503: This model is busy.", "Gemini 4 Hydrogen didn’t answer: no answer within 120 seconds."]));
test("says nothing where nothing was tried, and doesn't guess about older ones", () => { assert.deepEqual(auditedBy({ audit_status: "AUDIT_DEFERRED" }), []); assert.deepEqual(auditedBy({ audit_status: "VERIFIED" }), ["Which model audited this wasn’t kept at the time."]); });
const { moneyLine, dollars } = require("../components/audit.ts"), { toneOf, canAudit, verdictOf } = require("../components/hall/entry.ts");
test("shows what a paid audit cost, and marks a light check", () => {
  assert.deepEqual(auditedBy({ audit_status: "VERIFIED", audit_model: "gemini-helium", audit_cost_usd: 0.033 }), ["Audited by Gemini Helium on the paid key, for 3.3 cents."]);
  assert.deepEqual(auditedBy({ audit_status: "VERIFIED", audit_model: "gemini-3.1-flash-lite", audit_light: true, audit_note: "The new audit was put off." }), ["Checked by Gemini 3.1 Flash Lite, a lighter model that no longer does audits.", "The new audit was put off."]);
});
test("nothing that wasn't confirmed reads as verified", () => {
  assert.equal(verdictOf("UNVERIFIED").say, "Not confirmed");
  assert.deepEqual(toneOf({ audit_status: "VERIFIED", doubts: [], audit_light: true }), { say: "Light check only", tone: "amber", audited: true });
});
test("offers an audit where one helps, and never for private finances", () => {
  for (const [e, yes] of [[{ audit_status: "AUDIT_DEFERRED", audit_route: "drone" }, true], [{ audit_status: "VERIFIED", audit_route: "drone" }, false], [{ audit_status: "VERIFIED", audit_light: true }, true], [{ audit_status: "AUDIT_DEFERRED", audit_route: "private" }, false]]) assert.equal(canAudit(e), yes);
});
test("says what the month cost and what is left", () => {
  const i = { gemini_configured: true, left_today: { free: 38, paid: 20 }, paid: { ready: true, spent_usd: 1.2, cap_usd: 8, stopped: false } };
  assert.equal(moneyLine(i), "Audits this month: $1.20 of $8.00. Left today: 20 paid, 38 on the free key.");
  assert.equal(moneyLine({ ...i, paid: { ...i.paid, spent_usd: 7.51, stopped: true } }), "Audits this month: $7.51 of $8.00. The paid ones are stopped until next month. Left today: 38 on the free key.");
  assert.equal(moneyLine({ ...i, paid: { ready: false, spent_usd: 0, cap_usd: 8 } }), "Audits left today: 38 on the free key. No paid key yet, so drone work waits.");
  assert.deepEqual([0.033, 0.37, 1.5].map(dollars), ["3.3 cents", "37 cents", "$1.50"]);
});
test("offers a second opinion, and Grok only on everyday entries", () => {
  const { Linked } = require("../components/hall/BoardView.tsx"), html = require("react-dom/server").renderToStaticMarkup(require("react").createElement(Linked, { text: "See https://a.example/b?c=1. Not javascript:alert(1)" }));
  assert.match(html, /^See <a href="https:\/\/a\.example\/b\?c=1" target="_blank" rel="noopener noreferrer">[^<]+<\/a>\. Not javascript:alert\(1\)$/);
  const { canAsk } = require("../components/hall/entry.ts"), three = ["claude", "codex", "gemini"];
  for (const [e, who] of [[{ audit_route: "drone", domain: "ENGINEERING" }, three], [{ audit_route: "", domain: "ENGINEERING" }, three], [{ audit_route: "general", domain: "SOFTWARE" }, three], [{ audit_route: "general", domain: "BUSINESS" }, [...three, "grok"]], [{ audit_route: "private", domain: "LIFE" }, []], [{ audit_route: "general", domain: "LIFE", export_state: "controlled" }, []], [{ audit_route: "general", domain: "LIFE", export_state: "held" }, []]]) assert.deepEqual(canAsk(e), who);
});
