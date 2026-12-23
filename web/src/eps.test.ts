// PER の計算と EPS の入力の読み取り（Node 22.18 以降 / 24 でそのまま動く: node web/src/eps.test.ts）
import assert from "node:assert/strict";
import { daysSince, parseEps, parseEpsRow, perLevels, perSteps, todayJst } from "./eps.ts";

// 答え合わせ: EPS 3,912.15・日経平均 60,012.33 → PER 15.34、14倍は約 54,770、16倍は約 62,594
const p = perLevels(60012.33, 3912.15);
assert.equal(p.per.toFixed(2), "15.34");
assert.equal(Math.round(p.low), 54770);
assert.equal(Math.round(p.high), 62594);
assert.equal(p.where, "inside");
assert.ok(p.position > 0.66 && p.position < 0.68);

// 帯の外
assert.equal(perLevels(50000, 3912.15).where, "below");
assert.ok(perLevels(50000, 3912.15).position < 0);
assert.equal(perLevels(65000, 3912.15).where, "above");
assert.equal(perLevels(14 * 4000, 4000).where, "inside");     // ちょうど14倍は帯の中

// 0.5倍刻みの水準（14.0〜16.0倍の5行）と、いまの値との差
const steps = perSteps(60012.33, 3912.15);
assert.deepEqual(steps.map((s) => s.per), [14, 14.5, 15, 15.5, 16]);
assert.deepEqual(steps.map((s) => Math.round(s.level)), [54770, 56726, 58682, 60638, 62594]);
assert.deepEqual(steps.map((s) => Math.round(s.diff)), [-5242, -3286, -1330, 626, 2582]);

// 入力の読み取り（全角・カンマ・円・空白を許す。数値でないもの・0 は拒む）
assert.equal(parseEps("3,912.15"), 3912.15);
assert.equal(parseEps("３，９１２．１５円"), 3912.15);
assert.equal(parseEps(" 3912 "), 3912);
for (const bad of ["", "abc", "0", "-1", "3.9.1", "1e3"]) assert.equal(parseEps(bad), null, bad);

// 日本時間の日付と経過日数（UTC 15:00 = 日本時間の翌日 0:00）
assert.equal(todayJst(new Date("2026-12-08T14:59:00Z")), "2026-12-08");
assert.equal(todayJst(new Date("2026-12-08T15:00:00Z")), "2026-12-09");
assert.equal(daysSince("2026-11-24", new Date("2026-12-08T03:00:00Z")), 14);
assert.equal(daysSince("2026-12-08", new Date("2026-12-08T03:00:00Z")), 0);

const sample = "2026-12-21 60,000.00 +100.00 2,000 15.00 1.80 4,000.00 33,333.33 6.67";
const asOf = "2026-12-22";
assert.deepEqual(parseEpsRow(sample, asOf), { date: "2026-12-21", value: 4000, table: true });
assert.equal(parseEpsRow(sample.replace(/ /g, "\t").replace("15.00", "１５．００"), asOf)?.value, 4000);
for (const invalid of [sample + "\n" + sample, sample.replace("15.00", "0"), sample.replace("4,000.00", "4,050.00"),
  sample.replace("2026-12-21", "2026-12-23"), sample.replace("2026-12-21", "2026-02-30"), "60,000 15 4000"]) {
  assert.equal(parseEpsRow(invalid, asOf), null);
}
const mori = "12/21\t60,000.00\t100.00\t15.00\t1.80\t4,000.00\t33,333.33";
assert.deepEqual(parseEpsRow(mori, asOf), { date: "2026-12-21", value: 4000, table: true });
assert.equal(parseEpsRow(mori, "2027-01-04")?.date, "2026-12-21");
assert.equal(parseEpsRow(mori.replace("12/21", "12/23"), asOf), null);
assert.equal(parseEpsRow(mori.replace("15.00", "15.01"), asOf), null);
assert.equal(parseEpsRow(mori + "\n" + mori, asOf), null);
assert.equal(parseEpsRow(mori.replace("12/21", "02/30"), "2027-03-01"), null);
console.log("ok   eps.test.ts");
