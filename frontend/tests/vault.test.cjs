/** Opens every board of the vault with made-up data that has the gaps a real bank and broker leave: one day of balances, and no cost, ticker, price day, number of shares or due day. */
require("./load.cjs");
const test = require("node:test"), assert = require("node:assert"), React = require("react"), { createRoot } = require("react-dom/client"), { act } = React;
const Vault = require("../components/hall/vault/Vault.tsx").default, { Board } = require("../components/hall/vault/Board.tsx");
const { fake, full, answer, TODAY } = require("./fake-vault.cjs"), CRASH = "This board couldn’t load";
let data, root, box, sent = [];
globalThis.fetch = async (url, init) => { if (init?.method === "POST") { sent.push([new URL(url).pathname.split("/").pop(), JSON.parse(init.body)]); return { ok: true, status: 200, json: async () => ({ said: "Saved." }) }; } const d = answer(data, url); return d ? { ok: true, status: 200, json: async () => structuredClone(d) } : { ok: false, status: 500, json: async () => ({ error: "It went wrong." }) }; };
const settle = () => act(async () => { await new Promise((r) => setTimeout(r, 30)); });
const open = async () => { box = document.body.appendChild(document.createElement("div")); root = createRoot(box, { onCaughtError() {} }); await act(async () => root.render(React.createElement(React.Fragment, null, React.createElement("p", null, "THE HALL"), React.createElement(Board, { name: "The vault", onLeave() {} }, React.createElement(Vault, { onLeave() {} }))))); await settle(); };
const press = async (name) => { const b = [...box.querySelectorAll("button")].find((x) => x.textContent === name); assert.ok(b, `no button ${name}`); await act(async () => b.click()); await settle(); return box.querySelector(".body").textContent; };
const clean = (text, tab) => { assert.ok(!text.includes(CRASH), `${tab} broke`); assert.doesNotMatch(text, /NaN|undefined|null|Invalid|Infinity/, tab); };
test.beforeEach(() => { data = fake(); sent = []; });
test.afterEach(async () => { await act(async () => root.unmount()); box.remove(); });

test("every board opens on the first day, with gaps", async () => {
  await open();
  for (const tab of ["Money", "Stocks", "Reports", "Accounts", "Settings"]) clean(await press(tab), tab);
});
test("a gap says so and is no zero", async () => {
  await open();
  const cells = (name) => [...box.querySelectorAll("tr")].filter((r) => r.textContent.includes(name)).flatMap((r) => [...r.querySelectorAll("td")]).map((c) => c.textContent), tile = (name) => [...box.querySelectorAll(".tile")].find((x) => x.querySelector("dt").textContent === name).querySelector("dd").textContent, GONE = "not available";
  await press("Money"); assert.deepEqual([cells("Demo b"), cells("Demo c"), cells("Demo bill")].flat().filter((c) => !c.startsWith("$50")), [GONE, GONE, GONE, GONE]);
  await press("Stocks"); assert.deepEqual(cells("Demo Coin"), [GONE, GONE, "not availablebroker’s, date not available", GONE, GONE, GONE, GONE]);
  assert.deepEqual(["Today", "Unrealized gain", "Realized gain"].map(tile), [GONE, GONE, GONE]); assert.deepEqual(cells("Buy DEMA").slice(1, 3), [GONE, GONE]);
  await press("Gains on sales"); assert.deepEqual(cells("1 Demo Coin").slice(-2), ["Not provided", "Not known"]);
});
test("the Roth has its own view, and an empty one says so", async () => {
  data.money.worth.retirement = { name: "Roth IRA", amount: null }; data.money.reach = [{ id: "a", name: "Demo checking", subtype: "checking", what: "transactions", count: 3, first: "2026-08-01", last: TODAY, empty: false, balances: TODAY }, { id: "b", name: "Demo savings", subtype: "savings", what: "transactions", count: 0, first: null, last: null, empty: false, balances: null, lacks: "Transactions are not provided, only the balance." }];
  const parts = [{ id: "regular", name: "Regular investing" }, { id: "retirement", name: "Roth IRA" }]; Object.assign(data.stocks, { part: "regular", parts });
  await open(); assert.match(clean(await press("Money"), "Money") ?? box.textContent, /Roth IRAnot available/);
  await press("Stocks"); assert.match(box.textContent, /Demo Aero/);
  data.stocks = { ...data.stocks, part: "retirement", rows: [], total: 0, checks: [], notes: [], trades: [], trades_from: "" }; const text = await press("Roth IRA"); clean(text, "Roth"); assert.match(text, /Nothing is held in Roth IRA yet/); assert.doesNotMatch(text, /Demo Aero/);
  const far = await press("Accounts"); clean(far, "Accounts"); assert.match(far, /Aug 1, 2026/); assert.match(far, /Not providedTransactions are not provided, only the balance/);
});
test("the chart comes when a second day is known", async () => {
  await open(); await press("Money"); assert.equal(box.querySelectorAll('svg[aria-label^="Net worth"]').length, 0);
  data.money.by_day.push({ day: "2026-12-23", net: 5100, known: 1, read: 1 });
  data.money.connections = data.money.connections.slice(); await act(async () => root.render(null)); await act(async () => root.unmount()); box.remove(); await open(); await press("Money");
  assert.equal(box.querySelectorAll('svg[aria-label^="Net worth"]').length, 1);
});
test("a broken board breaks alone, and Retry brings it back", async () => {
  data.stocks = { rows: 5 }; await open();
  assert.ok((await press("Stocks")).includes(CRASH)); assert.ok(box.textContent.includes("THE HALL"));
  clean(await press("Money"), "Money"); await press("Stocks"); data.stocks = fake().stocks; clean(await press("Retry"), "Stocks");
});
test("one that isn't answered costs only the boards that need it", async () => {
  data.money = null; await open();
  for (const tab of ["Money", "Reports", "Accounts"]) assert.ok((await press(tab)).includes(CRASH), tab);
  clean(await press("Settings"), "Settings"); clean(await press("Stocks"), "Stocks"); await press("Money"); data.money = fake().money; clean(await press("Retry"), "Money");
});
test("a full vault opens everywhere, with no box for what isn't missing", async () => {
  data = full(); await open();
  for (const tab of ["Money", "Stocks", "Reports", "Accounts", "Settings"]) { clean(await press(tab), tab); assert.equal(box.querySelectorAll('[aria-label="What is missing"]').length, 0, tab); }
  data.money.missing = ["Demo Bank wants you to sign in again."]; await act(async () => root.unmount()); box.remove(); await open(); assert.match(await press("Money"), /What’s missing.*sign in again/);
});
test("Reports lists the deposits only the owner can explain, and a mark can be taken back", async () => {
  data = full(); await open(); assert.match(await press("Money"), /3 deposits aren’t counted as money in/);
  const text = await press("Reports"); assert.match(text, /Deposits only you can explain/); assert.match(text, /came through a payment app/); assert.match(text, /says it is pay from an employer/);
  await press("Income"); assert.deepEqual(sent.pop(), ["category", { move: "u1", category: "INCOME", always: false }]);
  await press("Undo"); assert.deepEqual(sent.pop(), ["unmark", { move: "3" }]);
  await press("Undo all automatic marks"); assert.deepEqual(sent.pop(), ["unmark", { all: true }]);
});
