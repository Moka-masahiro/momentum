// 一覧の並べ方と絞り込み（node web/src/lists.test.ts。合成データだけ）
import assert from "node:assert/strict";
import { filterFlags, sortShorts } from "./lists.ts";
import { sharesShort } from "./format.ts";
import { BAND_LABEL, dayText, isShortSpan, positionSentence, shareText, spanOfDays, spanText } from "./temperature.ts";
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

/* ---------- 相場の温度: 過去の中での位置 ---------- */
{
  const pos = {
    from: "2024-12-10", days: 461, q05: 88.5, q20: 97.1, q80: 121.7, q95: 136.2, rank: 0.49, band: "mid" as const,
    conv_lo: 70, conv_hi: 120, conv_lo_share: 0, conv_hi_share: 0.245,
  };
  assert.equal(spanText("1965-01-05", 15198), "1965年1月からの15,198日");
  assert.equal(
    positionSentence(pos, (v) => `${v.toFixed(1)}%`),
    "2024年12月からの461日を高い順に並べると、今は真ん中の6割（ふつうの範囲）に入ります。高め（上位2割）は 121.7% 以上、低め（下位2割）は 97.1% 以下です。",
  );
  assert.ok(positionSentence({ ...pos, band: "top5" }, String).includes("上位5%（めったにない高さ）"));
  assert.equal(BAND_LABEL.top5, "めったにない高さ");
  assert.equal(shareText(0.245), "25%");
  assert.equal(shareText(0), "0%");
  assert.equal(shareText(0.003), "1%未満");
  assert.ok(isShortSpan(461) && !isShortSpan(15198));
}

/* ---------- 相場の温度: めったにない回の日付（今年は年を省く） ---------- */
assert.equal(dayText("2026-11-05", 2026), "11/5");
assert.equal(dayText("2025-08-06", 2026), "2025/8/6");
assert.equal(spanOfDays("2026-11-05", "2026-11-25", 2026), "11/5〜11/25");
assert.equal(spanOfDays("2025-08-06", "2025-08-28", 2026), "2025/8/6〜8/28");
assert.equal(spanOfDays("2025-12-26", "2026-01-08", 2026), "2025/12/26〜2026/1/8");
assert.equal(spanOfDays("2026-10-26", "2026-10-26", 2026), "10/26");
assert.equal(spanOfDays("1987-10-20", "1987-10-20", 2026), "1987/10/20");
