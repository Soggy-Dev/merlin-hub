/** Opens every board of the vault with made-up data that has the gaps a real bank and broker leave: one day of balances, and no cost, ticker, price day, number of shares or due day. */
require("./load.cjs");
const test = require("node:test"), assert = require("node:assert"), React = require("react"), { createRoot } = require("react-dom/client"), { act } = React;
const Vault = require("../components/hall/vault/Vault.tsx").default, { Board } = require("../components/hall/vault/Board.tsx");
const T = 1_790_000_000, TODAY = "2026-12-22", CRASH = "This board couldn’t load";

const account = (id, type, subtype, more) => ({ id, name: `Demo ${id}`, bank: "Demo Bank", mask: "", type, subtype, current: 5000, available: null, most: null, currency: "USD", at: T, live: 1, gone: 0, debt: null, ...more });
const move = (id, more) => ({ id, day: TODAY, name: "Demo Shop", said: "", amount: 700, currency: "USD", pending: false, kind: "spent", category: "other", where: "Demo", fixed: false, ...more });
const link = (id) => ({ id, bank: "Demo Bank", made: T, repair: false, wrong: "", history: false, ok: null, accounts: [{ name: "Demo", mask: "", type: "investment", subtype: "", at: T, live: 0, gone: 0 }] });
const fake = () => ({
  money: { env: "production", today: TODAY, first: TODAY, ready: true, reading: false, worth: { have: 5000, owe: 0, net: 5000, left_out: ["Demo Bank Demo c"] }, by_day: [{ day: TODAY, net: 5000, known: 1, read: 1 }], months: [{ month: "2026-12", money_in: 0, net_spent: 700, kept: -700, partial: true }],
    accounts: [account("a", "depository", "checking"), account("b", "investment", "roth", { current: null }), account("c", "investment", "crypto exchange", { currency: "", current: null }), account("d", "credit", "", { debt: {} }), account("e", "loan", null, { debt: { due: "", least: null, overdue: false } })],
    connections: [link("x"), link("y")], bills: [{ name: "Demo bill", day: null, amount: null, overdue: false, sure: false }], subscriptions: [{ name: "Demo sub", every: "month", amount: 500, last: TODAY, next: null, bill: false, monthly: 500, rose: 0, category: "other" }], subscriptions_monthly: 500, missing: ["A gap"], choices: [{ id: "food", name: "Food" }] },
  settings: { keys: [{ id: "plaid_client", name: "Plaid client ID", set: true }], mode: "production", money_at: "06:00", used: 2, limit: 10, ready: true, connections: [link("x")], reading: false, proof: null },
  report: { kind: "day", start: TODAY, end: TODAY, over: false, days: 1, money_in: 0, income: 0, other_in: 0, net_spent: 700, spent: 700, refunds: 0, fees: 0, kept: -700, moved: 0, moved_in: 0, card: 0, cash: 0, loan: 0, pending: 0, covers: false, words: "", categories: [{ id: "odd", name: "Other", amount: 700, before: null }], merchants: [], foreign: [], before: null, moves: [move("1"), move("2", { day: null, category: "no-such", currency: "", where: "" })], unusual: [move("3", { day: "" })], fees_list: [], worth: null },
  stocks: { env: "production", reading: false, open: false, total: 9000, cost: null, gain: null, gain_unknown: 2, today: null, today_percent: null, today_known: 0, notes: ["Demo Coin: no cost"], missing: [], rules: { move: 5, highs: true, earnings: 7, weight: 25 },
    rows: [{ symbol: "DEMA", name: "Demo Aero", kind: "stock", account: "Demo", shares: "2", cost: null, average: null, price: null, price_at: null, price_day: null, live: false, value: 9000, today: null, today_percent: null, gain: null, gain_percent: null, currency: "USD", share: 100 }, { symbol: "", name: "Demo Coin", kind: "crypto", account: "Demo", shares: null, cost: null, average: null, price: null, price_at: null, price_day: "", live: false, value: null, today: null, today_percent: null, gain: null, gain_percent: null, currency: "", share: null }, { symbol: "CUR:USD", name: "Dollars", kind: "cash", account: "Demo", shares: "1", cost: null, average: null, price: 1, price_at: null, price_day: null, live: false, value: 100, today: null, today_percent: null, gain: null, gain_percent: null, currency: "USD", share: 1 }],
    checks: [{ account: "Demo", broker: 9000, holdings: null, gap: null, fits: false, at: T }], watch: [{ symbol: "DEMB", price: null, at: null, today_percent: null }], alerts: [], news: [], earnings: [{ symbol: "DEMA", day: TODAY, hour: "" }], realized: { sold: [{ day: TODAY, symbol: null, name: "Demo Coin", shares: "1", got: 500, cost: null, gain: null }], gain: null, unknown: 1 }, dividends: { rows: [{ day: TODAY, amount: 10, name: "Demo dividend", symbol: null }], total: 10, year: 10 }, trades_from: "",
    trades: [{ id: "t1", day: TODAY, symbol: null, name: "Deposit", type: "cash", subtype: "deposit", shares: "0", price: "0", amount: -500, fees: null }, { id: "t2", day: TODAY, symbol: "DEMA", name: "Buy", type: "buy", subtype: null, shares: null, price: null, amount: 500, fees: null }] },
  trend: { span: "3m", days: [TODAY], line: [0], index: null, value: [null], change: 0, index_change: null, swing: null, deepest: 0, below: 0, from: TODAY, left_out: [], broken: "" },
});
let data, root, box;
globalThis.fetch = async (url) => { const d = data[new URL(url).pathname.split("/").pop()]; return d ? { ok: true, status: 200, json: async () => structuredClone(d) } : { ok: false, status: 500, json: async () => ({ error: "It went wrong." }) }; };
const settle = () => act(async () => { await new Promise((r) => setTimeout(r, 30)); });
const open = async () => { box = document.body.appendChild(document.createElement("div")); root = createRoot(box, { onCaughtError() {} }); await act(async () => root.render(React.createElement(React.Fragment, null, React.createElement("p", null, "THE HALL"), React.createElement(Board, { name: "The vault", onLeave() {} }, React.createElement(Vault, { onLeave() {} }))))); await settle(); };
const press = async (name) => { const b = [...box.querySelectorAll("button")].find((x) => x.textContent === name); assert.ok(b, `no button ${name}`); await act(async () => b.click()); await settle(); return box.querySelector(".body").textContent; };
const clean = (text, tab) => { assert.ok(!text.includes(CRASH), `${tab} broke`); assert.doesNotMatch(text, /NaN|undefined|null|Invalid|Infinity/, tab); };
test.beforeEach(() => { data = fake(); });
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
