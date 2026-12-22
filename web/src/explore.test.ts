// 注目銘柄・絞り込み・業種別集計・銘柄比較の境界条件（合成データのみ）
import assert from "node:assert/strict";
import { changes, groupHighlights } from "./highlights.ts";
import { crossKind, groupCrosses, periods, stockCross } from "./crosses.ts";
import { defaults, invalidCriteria, screenStocks } from "./screening.ts";
import { sectorStats, tileRows } from "./sectors.ts";
import { relativePrices, validSelection } from "./comparison.ts";
import type { CrossPeriod, MaCross, StockDetail, StockRow } from "./types.ts";

function row(code: string, fields: Partial<StockRow> = {}): StockRow {
  return {
    code, name: "銘柄" + code, traded_today: true, missing: false, base: true, liquid: true,
    close: 1500, sector33: "機械", segment: "プライム", chg1: 0, chg5: 2, chg20: null, chg60: null,
    signals_today: [], prev_rank: "A", rank: "A", score: 70, rsi: 50, score_d1: 0, score_d5: null,
    score_d20: null, position: null, universe: 3, last_date: "2026-01-05",
    turnover_today: 150_000_000, turnover20: 50_000_000, ...fields,
  };
}
const codes = (rows: StockRow[]) => rows.map(r => r.code);
const a = row("1111", { chg1: 5, rank: "S", score: 85, rsi: 70, signals_today: ["rank_s", "volume_spike", "breakout"] });
const b = row("2222", { chg1: -3, chg5: null, signals_today: ["breakdown"] });
const c = row("333A", { sector33: "情報・通信業", chg1: 2.99, score: null, rsi: null, turnover_today: 450_000_000 });
const illiquid = row("4444", { chg1: 10, turnover20: 1e6, liquid: false, segment: "グロース" });
const paused = row("5555", { traded_today: false, base: false, liquid: false, chg1: 0, disc_new: "決算" });
const missing = row("6666", { missing: true, chg1: 10 });
const stocks = [a, b, c, illiquid, paused];
const watched = [a, b, c, paused, missing];

const groups = groupHighlights(stocks, watched);
assert.deepEqual(codes(groups.surge), [a.code]);
assert.deepEqual(codes(groups.promoted), [a.code]);
assert.deepEqual(codes(groups.volume_spike), [a.code]);
assert.deepEqual(codes(groups.breakout), [a.code]);
assert.deepEqual(codes(groups.breakdown), [b.code]);
assert.deepEqual(codes(groups.watch), [a.code, b.code, paused.code]);
assert.deepEqual(changes(a), ["ランク A → S", "3%以上上昇", "出来高急増", "高値ブレイク"]);
assert.deepEqual(changes(paused), ["新着開示 決算"]);
assert.deepEqual(changes(missing), []);
assert.deepEqual(changes(c), []);
assert.deepEqual(changes(row("1000", { chg1: 3 })), ["3%以上上昇"]);
// 連続Sと前日取引なしは昇格でない。過去形式のときだけシグナルで補う。
for (const prev_rank of ["S", null] as const) {
  assert.equal(groupHighlights([{ ...a, prev_rank }], []).promoted.length, 0);
}
assert.equal(groupHighlights([{ ...a, prev_rank: undefined }], []).promoted.length, 1);
assert.equal(groupHighlights([{ ...a, signals_today: [] }], []).promoted.length, 1);

assert.deepEqual(codes(screenStocks(stocks, watched, defaults, "score")), [a.code, b.code, c.code]);
const bounded = { ...defaults, rsiLow: "50", rsiHigh: "70", score: "70", sector: "機械", segment: "プライム" };
assert.deepEqual(codes(screenStocks(stocks, watched, bounded, "rsi")), [b.code, a.code]);
assert.deepEqual(codes(screenStocks(stocks, [a], { ...bounded, watch: true }, "score")), [a.code]);
assert.deepEqual(codes(screenStocks(stocks, [], { ...defaults, turnover: 0, segment: "グロース" }, "score")), [illiquid.code]);
assert.deepEqual(codes(screenStocks(stocks, [], { ...defaults, rsiLow: "0" }, "chg1")), [a.code, b.code]);
assert.equal(screenStocks(stocks, [], { ...defaults, turnover: 50_000_001 }, "score").length, 0);
assert.equal(screenStocks(stocks, [], { ...defaults, score: "85" }, "score").length, 1);
assert.equal(invalidCriteria({ ...bounded, rsiHigh: "50" }), "");
assert.ok(invalidCriteria({ ...bounded, rsiLow: "71" }));
for (const value of ["abc", "-1", "100.01", "..", "NaN"]) assert.ok(invalidCriteria({ ...defaults, score: value }));

const { today, sectors } = sectorStats(stocks, "chg1");
assert.equal(today, true);
assert.deepEqual(sectors.map(s => s.name), ["情報・通信業", "機械"]);
assert.equal(sectors[1].amount, 300_000_000);
assert.deepEqual([sectors[1].change, sectors[1].up, sectors[1].down], [1, 1, 1]);
assert.equal(sectorStats(stocks, "chg5").sectors[1].amount, 150_000_000);
assert.equal(sectorStats(stocks, "chg20").sectors.length, 0);
assert.equal(sectorStats([{ ...a, turnover_today: null }], "chg1").sectors.length, 0);
const legacy = sectorStats([{ ...a, turnover_today: undefined }], "chg1");
assert.equal(legacy.today, false);
assert.equal(legacy.sectors[0].amount, a.turnover20);
for (let n = 0; n <= 33; n++) {
  const list = Array.from({ length: n }, (_, i) => ({ ...sectors[0], name: String(i) }));
  assert.deepEqual(tileRows(list).flat(), list);
}

assert.deepEqual(validSelection(["1234", "1234", "../", "567A", null, 42, "4567", "3333"]), ["1234", "567A", "4567"]);
assert.deepEqual(validSelection({}), []);
const chart = (dates: string[], close: (number | null)[]) => ({ chart: { dates, close } } as StockDetail);
const prices = [
  chart(["01", "02", "03", "04", "05"], [80, 100, 105, 125, 125]),
  chart(["02", "03", "04", "05"], [40, null, 30, 20]),
];
const common = relativePrices(prices, 4);
assert.deepEqual(common.dates, ["02", "04", "05"]);
assert.equal(common.partial, true);
assert.deepEqual(common.series.map(s => s.values), [[0, 25, 25], [0, -25, -50]]);
assert.deepEqual(relativePrices(prices, 1).dates, ["04", "05"]);
assert.equal(relativePrices(prices, 1).partial, false);
assert.deepEqual(relativePrices([...prices, chart(["02", "03"], [0, 40])], 4).dates, []);
// 同日2本の交差、過去の再交差、当日分の候補、旧データが混ざる場合。
function hit(period: CrossPeriod, age: number): MaCross {
  return { period, date: "2026-03-" + (20 - age), age, provisional: age === 0, short: [11, 9], long: [10, 10] };
}
const multi = row("1111", { crosses: [hit(100, 3), hit(100, 0), hit(5, 0)] });
const past = row("2222", { crosses: [hit(25, 4), hit(5, 2)] });
const now = row("3333", { crosses: [hit(100, 0)], turnover20: 25_000_000 });
const sample = [multi, past, now, row("4444", { crosses: [] }), row("5555")];
const todayCrosses = groupCrosses(sample, [now, past], 1, false);
assert.deepEqual(periods, [100, 75, 50, 25, 5]);
assert.equal(todayCrosses.total, 2);
assert.deepEqual(periods.map(n => todayCrosses.groups[n].length), [2, 0, 0, 0, 1]);
assert.deepEqual(codes(todayCrosses.groups[100].map(item => item.row)), [now.code, multi.code]);
const week = groupCrosses(sample, [past], 5, false);
assert.equal(week.total, 3);
assert.deepEqual(week.groups[100].map(item => item.hit.age), [0, 0]);
assert.deepEqual(week.groups[5].map(item => item.hit.age), [0, 2]);
assert.equal(groupCrosses(sample, [past], 1, true).total, 0);
assert.equal(groupCrosses(sample, [past], 5, true).total, 1);
assert.equal(groupCrosses(sample, [], 5, true).total, 0);
assert.deepEqual(changes(multi), ["100日線 デッドクロス候補", "5日線 デッドクロス候補"]);
assert.deepEqual(changes(past), []);
assert.deepEqual(codes(groupHighlights(sample, [past, now]).watch), [now.code]);
const cleared = { ...hit(100, 0), provisional: false, kind: "resolved" as const };
const continued = { ...hit(5, 0), provisional: false, kind: "continued" as const };
const evening = [
  row("7777", { crosses: [cleared, continued] }),
  row("8888", { crosses: [cleared] }),
  row("9999", { crosses: [{ ...continued, kind: "new" }] }),
];
const closing = groupCrosses(evening, [evening[1]], 1, false);
assert.deepEqual([closing.total, closing.active, closing.resolved], [3, 2, 2]);
assert.equal(groupCrosses(evening, [evening[1]], 1, true).active, 0);
assert.deepEqual(changes(evening[1]), ["100日線 前場の下抜け解消"]);
assert.deepEqual(changes(evening[0]), ["100日線 前場の下抜け解消", "5日線 デッドクロス継続"]);
assert.equal(crossKind(hit(5, 0)), "candidate");
assert.equal(crossKind(hit(5, 2)), "unavailable");

// 上抜けと下抜けを別集計する。旧データ・複数の線・同じ線の反転・期間を指定した詳細表示。
const up = { ...hit(100, 0), short: [9, 11] };
const flip = row("1001", { crosses: [cleared], golden_crosses: [{ ...up, kind: "new", provisional: false }] });
const golden = row("1002", { golden_crosses: [up, { ...up, period: 75 }, hit(100, 4)] });
const both = row("1003", { crosses: [continued], golden_crosses: [cleared, { ...continued, period: 25 }] });
const goldOnly = row("1004", { golden_crosses: [cleared] });
const reversed = row("1005", { crosses: [hit(5, 0)], golden_crosses: [hit(5, 3)] });
const mixed = [flip, golden, both, goldOnly, reversed, past, row("1006")];
const rises = groupCrosses(mixed, [golden, reversed], 1, false, "golden");
assert.deepEqual([rises.total, rises.active, rises.resolved], [4, 3, 2]);
assert.deepEqual(periods.map(n => rises.groups[n].length), [4, 1, 0, 1, 0]);
assert.equal(rises.groups[100][0].row, golden);
assert.equal(groupCrosses(mixed, [golden, reversed], 5, true, "golden").total, 2);
assert.equal(groupCrosses(mixed, [golden, reversed], 1, true, "golden").total, 1);
assert.equal(groupCrosses(sample, [past], 5, false, "golden").total, 0);
assert.equal(groupCrosses(mixed, [], 1, false, "dead").total, 3);
assert.deepEqual(changes(flip), ["100日線 後場にゴールデンクロス", "100日線 前場の下抜け解消"]);
assert.deepEqual(changes(golden), ["100日線 ゴールデンクロス候補", "75日線 ゴールデンクロス候補"]);
assert.deepEqual(changes(both), ["100日線 前場の上抜け解消", "25日線 ゴールデンクロス継続", "5日線 デッドクロス継続"]);
assert.deepEqual(codes(groupHighlights(mixed, [golden, both, goldOnly]).watch), ["1002", "1003", "1004"]);
assert.equal(stockCross(flip)?.side, "golden");
assert.equal(stockCross(flip, 100, "dead")?.hit.kind, "resolved");
assert.equal(stockCross(golden)?.hit.period, 100);
assert.equal(stockCross(both)?.hit.period, 25);
assert.equal(stockCross(reversed, 5)?.side, "dead");
assert.equal(stockCross(reversed, 5, "golden")?.hit.age, 3);
assert.equal(stockCross(past, 25, "golden"), undefined);
console.log("注目銘柄・スクリーニング・業種マップ・銘柄比較・200日線ゴールデンクロス／デッドクロス OK");
