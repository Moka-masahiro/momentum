import type { StockDetail } from "./types";

export const maxStocks = 3;
export function validSelection(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  const codes = value.filter((v): v is string => typeof v === "string" && /^[0-9][0-9A-Z]{3}$/.test(v));
  return Array.from(new Set(codes)).slice(0, maxStocks);
}

// 期間内に全銘柄の株価が揃う日だけを使う。各銘柄の最初の取引日が異なる場合も同じ日を基準にする。
export function relativePrices(stocks: StockDetail[], days: number) {
  const prices = stocks.map(({ chart }) => new Map(chart.dates.map((d, i) => [d, chart.close[i]])));
  const calendar = Array.from(new Set(stocks.flatMap(s => s.chart.dates))).sort().slice(-days - 1);
  const dates = calendar.filter(d => prices.every(p => (p.get(d) ?? 0) > 0));
  const series = prices.map(p => ({
    dates,
    values: dates.map(d => (p.get(d)! / p.get(dates[0])! - 1) * 100),
  }));
  return { dates, series, partial: dates.length < days + 1 };
}
