// Which model audited an entry, and what the others said. Run with: npm test
require("./load.cjs");
const { test } = require("node:test"), assert = require("node:assert"), { auditedBy, modelName } = require("../components/status.ts");
const busy = { model: "gemini-helium", problem: "HTTP 503: This model is busy." };
test("names a model the way people do", () => { assert.equal(modelName("gemini-4-hydrogen"), "Gemini 4 Hydrogen"); assert.equal(modelName("gemma4:e2b"), "gemma4:e2b"); });
test("says who did it, and why the first one didn't", () => assert.deepEqual(auditedBy({ audit_status: "VERIFIED", audit_model: "gemini-4-hydrogen", audit_tries: [busy] }), ["Audited by Gemini 4 Hydrogen.", "Gemini Helium didn’t answer: HTTP 503: This model is busy."]));
test("a deferred audit shows every error", () => assert.deepEqual(auditedBy({ audit_status: "AUDIT_DEFERRED", audit_model: "", audit_tries: [busy, { model: "gemini-4-hydrogen", problem: "no answer within 120 seconds" }] }), ["No model could audit it yet.", "Gemini Helium didn’t answer: HTTP 503: This model is busy.", "Gemini 4 Hydrogen didn’t answer: no answer within 120 seconds."]));
test("says nothing where nothing was tried, and doesn't guess about older ones", () => { assert.deepEqual(auditedBy({ audit_status: "AUDIT_DEFERRED" }), []); assert.deepEqual(auditedBy({ audit_status: "VERIFIED" }), ["Which model audited this wasn’t kept at the time."]); });
