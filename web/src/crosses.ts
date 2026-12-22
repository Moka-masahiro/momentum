import type { CrossKind, CrossPeriod, CrossSide, MaCross, StockRow } from "./types";

export const periods: readonly CrossPeriod[] = [100, 75, 50, 25, 5];
export const sides: readonly CrossSide[] = ["golden", "dead"];
export const crossInfo = {
  golden: { field: "golden_crosses", name: "ゴールデンクロス", move: "上抜け", icon: "cross-up", from: "以下", verb: "上回" },
  dead: { field: "crosses", name: "デッドクロス", move: "下抜け", icon: "cross", from: "以上", verb: "下回" },
} as const;
export const crossLabels: Record<CrossKind, string> = {
  candidate: "候補", continued: "前場から継続", new: "後場に新規発生", resolved: "前場から解消",
  unavailable: "前場データなし",
};

export function crossKind(hit: MaCross): CrossKind {
  return hit.kind ?? (hit.provisional ? "candidate" : "unavailable");
}

export type CrossResult = { row: StockRow; hit: MaCross; watched: boolean };

/** 一覧からは選択した向きを優先する。通常の詳細では最新の判定を、同日なら解消より成立を先に選ぶ。 */
export function stockCross(row: StockRow, period?: CrossPeriod, side?: CrossSide): { side: CrossSide; hit: MaCross } | undefined {
  const matches = (side ? [side] : sides)
    .flatMap(direction => (row[crossInfo[direction].field] ?? [])
      .filter(hit => !period || hit.period === period)
      .map(hit => ({ side: direction, hit })))
    .sort(({ hit: a }, { hit: b }) => a.age - b.age ||
      Number(a.kind === "resolved") - Number(b.kind === "resolved") || b.period - a.period);
  return matches[0];
}

/** 同じ銘柄・同じ線の再交差は最新の1件。同じ銘柄が複数の線で該当しても総数では1銘柄。 */
export function groupCrosses(stocks: StockRow[], watchlist: StockRow[], days: 1 | 5, watchOnly: boolean, side: CrossSide = "dead") {
  const watch = new Set(watchlist.map(r => r.code));
  const groups: Record<CrossPeriod, CrossResult[]> = { 100: [], 75: [], 50: [], 25: [], 5: [] };
  let total = 0;
  let active = 0;
  let resolved = 0;
  for (const row of stocks) {
    const events = row[crossInfo[side].field];
    if (!events?.length || row.missing) continue;
    const watched = watch.has(row.code);
    if (watchOnly && !watched) continue;
    const latest = new Map<CrossPeriod, MaCross>();
    for (const hit of events) {
      if (hit.age < days && periods.includes(hit.period) && hit.age < (latest.get(hit.period)?.age ?? days)) {
        latest.set(hit.period, hit);
      }
    }
    if (!latest.size) continue;
    total++;
    const hits = [...latest.values()];
    if (hits.some(hit => hit.kind !== "resolved")) active++;
    if (hits.some(hit => hit.kind === "resolved")) resolved++;
    for (const [period, hit] of latest) groups[period].push({ row, hit, watched });
  }
  for (const n of periods) {
    groups[n].sort((a, b) => a.hit.age - b.hit.age || Number(b.watched) - Number(a.watched)
      || (b.row.turnover20 ?? 0) - (a.row.turnover20 ?? 0) || a.row.code.localeCompare(b.row.code));
  }
  return { groups, total, active, resolved };
}
