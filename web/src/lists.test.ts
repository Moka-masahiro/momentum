// 一覧の並べ方と絞り込み（node web/src/lists.test.ts。合成データだけ）
import assert from "node:assert/strict";
import { filterFlags, sortShorts } from "./lists.ts";
import { sharesShort } from "./format.ts";
import type { ShortPosRow } from "./types.ts";

/* ---------- 規制・注意の対象 ---------- */
const items: [string, string, string][] = [
  ["1111", "株", ""],          // 株だけ
  ["2222", "株喚", "喚"],      // 株・喚だけ（喚が新規）
  ["3333", "日株", "日"],      // 日々公表が新規、株も付いている
  ["4444", "規日", ""],
  ["5555", "○", "○"],
];
const codes = (x: [string, string, string][]) => x.map((r) => r[0]);
const none = new Set<string>();

// すべての印・最初の表示（株・喚だけの銘柄はウォッチだけ）: 新規のある銘柄が先
assert.deepEqual(codes(filterFlags(items, { mark: "", newOnly: false, heavyWatchOnly: true, watched: none })), ["3333", "5555", "4444"]);
// ウォッチに入っていれば、株・喚だけの銘柄も出る
assert.deepEqual(codes(filterFlags(items, { mark: "", newOnly: false, heavyWatchOnly: true, watched: new Set(["1111"]) })),
  ["3333", "5555", "1111", "4444"]);
// 「株」を選ぶと、ウォッチだけ（3333 は日々公表も付いているが、選んだ印は株なのでウォッチ外は出ない）
assert.deepEqual(codes(filterFlags(items, { mark: "株", newOnly: false, heavyWatchOnly: true, watched: none })), []);
assert.deepEqual(codes(filterFlags(items, { mark: "株", newOnly: false, heavyWatchOnly: false, watched: none })), ["2222", "3333", "1111"]);
// 「日」を選べば、株も付いている 3333 も出る
assert.deepEqual(codes(filterFlags(items, { mark: "日", newOnly: false, heavyWatchOnly: true, watched: none })), ["3333", "4444"]);
// 新規だけ: 選んだ印が新しく付いたものだけ（3333 は日が新規で、株は新規でない）
assert.deepEqual(codes(filterFlags(items, { mark: "", newOnly: true, heavyWatchOnly: false, watched: none })), ["2222", "3333", "5555"]);
assert.deepEqual(codes(filterFlags(items, { mark: "株", newOnly: true, heavyWatchOnly: false, watched: none })), []);
assert.deepEqual(codes(filterFlags(items, { mark: "喚", newOnly: true, heavyWatchOnly: false, watched: none })), ["2222"]);

/* ---------- 機関の空売り残高 ---------- */
const rows: ShortPosRow[] = [
  ["1000", 3.2, 2, null, [], 0],
  ["2000", 5.1, 3, 0.42, ["A"], 1],
  ["3000", 0, 0, -1.01, ["B"], 1],      // 全機関が終了（残高なし）。減ったには出る
  ["4000", 5.1, 1, -0.2, ["C"], 1],
  ["5000", 1.0, 1, 1.5, ["D"], 1],
];
const c2 = (x: ShortPosRow[]) => x.map((r) => r[0]);
assert.deepEqual(c2(sortShorts(rows, "top", none)), ["2000", "4000", "1000", "5000"]);
assert.deepEqual(c2(sortShorts(rows, "up", none)), ["5000", "2000"]);
assert.deepEqual(c2(sortShorts(rows, "down", none)), ["3000", "4000"]);
assert.deepEqual(c2(sortShorts(rows, "watch", new Set(["3000", "1000", "9999"]))), ["1000", "3000"]);

/* ---------- 空売り残高の株数の書き方 ---------- */
assert.equal(sharesShort(200034), "20.0万株");
assert.equal(sharesShort(12340000, true), "約1,234万株");
assert.equal(sharesShort(9900), "9,900株");
assert.equal(sharesShort(-9000, true, true), "−約9,000株");
assert.equal(sharesShort(20000, false, true), "+2.0万株");
assert.equal(sharesShort(null), "—");

console.log("ok   lists.test.ts");
