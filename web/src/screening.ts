import type { StockRow } from "./types";

export interface Criteria {
  segment: string;
  sector: string;
  turnover: number;
  score: string;
  rsiLow: string;
  rsiHigh: string;
  watch: boolean;
}
export const defaults: Criteria = {
  segment: "", sector: "", turnover: 50_000_000, score: "", rsiLow: "", rsiHigh: "", watch: false,
};
export const sorts = { score: "モメンタム度順", chg1: "上昇率順", turnover20: "売買代金順", rsi: "RSIの低い順" };
export type Sort = keyof typeof sorts;

export function invalidCriteria(c: Criteria) {
  for (const value of [c.score, c.rsiLow, c.rsiHigh]) {
    if (value && (!/^(?:\d+\.?\d*|\.\d+)$/.test(value) || Number(value) > 100)) {
      return "モメンタム度とRSIは0〜100の数値で指定してください。";
    }
  }
  if (c.rsiHigh && Number(c.rsiLow) > Number(c.rsiHigh)) return "RSIの下限を上限以下にしてください。";
  return "";
}

export function screenStocks(rows: StockRow[], watched: StockRow[], c: Criteria, sort: Sort) {
  if (invalidCriteria(c)) return [];
  const codes = new Set(watched.map(r => r.code));
  return rows.filter(r => {
    if (!r.base || !r.traded_today || (c.watch && !codes.has(r.code))) return false;
    if (c.segment && r.segment !== c.segment) return false;
    if (c.sector && r.sector33 !== c.sector) return false;
    if (c.turnover && (r.turnover20 ?? 0) < c.turnover) return false;
    if (c.score && (r.score == null || r.score < Number(c.score))) return false;
    if (c.rsiLow || c.rsiHigh) {
      if (r.rsi == null || r.rsi < Number(c.rsiLow) || r.rsi > Number(c.rsiHigh || 100)) return false;
    }
    return true;
  }).sort((a, b) => {
    const left = a[sort], right = b[sort];
    if (left == null || right == null) return Number(left == null) - Number(right == null);
    if (sort === "rsi") return left - right;
    return right - left || (b.t ?? -Infinity) - (a.t ?? -Infinity);
  });
}
