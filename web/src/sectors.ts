import type { StockRow } from "./types";

export type Period = "chg1" | "chg5" | "chg20" | "chg60";
export interface Sector {
  name: string;
  rows: StockRow[];
  amount: number;
  change: number;
  up: number;
  down: number;
}

export function sectorStats(stocks: StockRow[], period: Period) {
  // 以前の配布データは全業種とも20日平均で揃え、当日の金額と混ぜない。
  const today = stocks.some(r => r.turnover_today !== undefined);
  const groups = new Map<string, Sector>();
  for (const r of stocks) {
    const amount = today ? r.turnover_today : r.turnover20;
    const change = r[period];
    if (!r.liquid || !r.traded_today || !r.sector33 || change == null || amount == null || amount < 0) continue;
    const name = r.sector33;
    let s = groups.get(name);
    if (!s) {
      s = { name, amount: 0, change: 0, up: 0, down: 0, rows: [] };
      groups.set(name, s);
    }
    s.rows.push(r);
    s.change += change;
    s.amount += amount;
    if (change > 0) s.up++;
    if (change < 0) s.down++;
  }
  for (const sector of groups.values()) sector.change /= sector.rows.length;
  const sectors = Array.from(groups.values()).sort((a, b) => b.amount - a.amount);
  return { today, sectors };
}

// 上位2業種を大きくし、小さい業種もスマホでタップしやすいように面積の差を圧縮する。
export function tileRows(sectors: Sector[]) {
  const rows: Sector[][] = [];
  for (let i = 0; i < sectors.length;) {
    const count = i === 0 || sectors.length - i === 4 ? 2 : 3;
    rows.push(sectors.slice(i, i + count));
    i += count;
  }
  return rows;
}
