// What everyone does while Merlin audits. Run with: npm test
require("./load.cjs");
const { test } = require("node:test"), assert = require("node:assert"), THREE = require("three");
const { blows, BLOW, JOBS } = require("../components/hall/acts.ts"), { flying, glare, send, spray } = require("../components/hall/Sparks.tsx"), { LATE, dutyOf } = require("../components/hall/duty.ts");
test("they begin one after the other, and all within a few seconds", () => { assert.equal(new Set(LATE).size, 6); assert.ok(Math.max(...LATE) < 3); const s = [...LATE].sort((a, b) => a - b); for (let i = 1; i < s.length; i++) assert.ok(s[i] - s[i - 1] >= 0.25); });
test("the blank figure is given no tools it cannot hold", () => assert.equal(dutyOf("nod", {}, null, { L: null, R: null }, "#fff", new THREE.Object3D()), null));
test("sparks and motes: a storm of them stays within the pool", () => { const at = new THREE.Vector3(0, 1, -6); assert.equal(flying(), 0); spray(at, { hue: "#ffb45a", n: 5 }); assert.equal(flying(), 5); for (let i = 0; i < 400; i++) { spray(at, { hue: "#ffb45a", n: 9 }); send(at, "#fff"); glare(at, "#fff", 3); } assert.ok(flying() <= 370); });
test("the hammer comes down on the iron, not into the anvil, whichever way the body was turned", () => { const o = () => new THREE.Object3D(), rig = { ArmR: o(), Body: o() }; rig.Body.rotation.y = 0.4; assert.ok(blows(0.55, [0.55], 1)[0] < 0.001); JOBS.hammer({ rig }, 1, BLOW * 4 + 0.55); assert.ok(Math.abs(rig.ArmR.rotation.x - 1.2) < 0.01); assert.ok(Math.abs(rig.Body.rotation.y) < 1e-6); });
