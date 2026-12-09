/**
 * 相場の温度の「過去の中での位置」の文言（画面とは分けて、テストする: src/lists.test.ts）。
 * 過去の中での位置を言うだけで、良い悪いや先行きは言わない。
 */
import type { TempPosition } from "./types";

export type Band = TempPosition["band"];

/** 段の名前（値の下の札。短く。何割かは下の一文で言う） */
export const BAND_LABEL: Record<Band, string> = {
  top5: "めったにない高さ",
  high: "高め",
  mid: "ふつうの範囲",
  low: "低め",
  bottom5: "めったにない低さ",
};

/** "1965-01-05", 15198 → "1965年1月からの15,198日" */
export function spanText(from: string, days: number): string {
  const [y, m] = from.split("-").map(Number);
  return `${y}年${m}月からの${days.toLocaleString("ja-JP")}日`;
}

/** 記録が短い（約4年未満）か。短いときは「この期間の相場での話」と書き添える */
export function isShortSpan(days: number): boolean {
  return days < 1000;
}

/** 0.245 → "24%"、0 → "0%"、0.004 → "1%未満" */
export function shareText(x: number): string {
  if (x > 0 && x < 0.005) return "1%未満";
  return `${Math.round(x * 100)}%`;
}

/**
 * 位置の一文。f は値の書き方（騰落レシオは "121.7%"、乖離率は "+2.9%"）。
 * 例: 「2024年12月からの461日を高い順に並べると、今は真ん中の6割（ふつうの範囲）に入ります。高め（上位2割）は 121.7% 以上、低め（下位2割）は 97.1% 以下です。」
 */
export function positionSentence(p: TempPosition, f: (v: number) => string): string {
  const where: Record<Band, string> = {
    top5: "上位5%（めったにない高さ）",
    high: "上位2割（高め）",
    mid: "真ん中の6割（ふつうの範囲）",
    low: "下位2割（低め）",
    bottom5: "下位5%（めったにない低さ）",
  };
  return `${spanText(p.from, p.days)}を高い順に並べると、今は${where[p.band]}に入ります。` +
    `高め（上位2割）は ${f(p.q80)} 以上、低め（下位2割）は ${f(p.q20)} 以下です。`;
}

/** "2026-11-05" → 今年なら "11/5"、それ以外は "2025/8/6" */
export function dayText(d: string, thisYear: number): string {
  const [y, m, dd] = d.split("-").map(Number);
  return y === thisYear ? `${m}/${dd}` : `${y}/${m}/${dd}`;
}

/**
 * 回の期間。今年の中なら年を省き、去年以前なら年を付ける。年をまたぐ回は両端に年を付ける。
 * 1日だけの回は1つの日付。例: "11/5〜11/25"、"2025/8/6〜8/28"、"2025/12/26〜2026/1/8"
 */
export function spanOfDays(start: string, end: string, thisYear: number): string {
  if (start === end) return dayText(start, thisYear);
  const ys = Number(start.slice(0, 4));
  const ye = Number(end.slice(0, 4));
  if (ys !== ye) return `${dayText(start, -1)}〜${dayText(end, -1)}`;
  return `${dayText(start, thisYear)}〜${dayText(end, ys)}`;
}
