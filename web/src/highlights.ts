import { crossInfo, crossKind, sides } from "./crosses.ts";
import type { StockRow } from "./types";

export const highlights = [
  { id: "surge", label: "急上昇", icon: "trend", color: "#ff949e", rule: "前営業日比で5%以上値上がりした銘柄。上昇率が高い順です。" },
  { id: "promoted", label: "Sランク昇格", icon: "podium", color: "#ffd48a", rule: "前営業日にA以下で、今回のモメンタム度が85以上になった銘柄。再昇格も含みます。" },
  { id: "volume_spike", label: "出来高急増", icon: "bars", color: "#75dedb", rule: "出来高が直前20日平均の3倍以上、前日比が+2%を超え、価格が当日の値幅の上半分にある銘柄。" },
  { id: "breakout", label: "高値ブレイク", icon: "bolt", color: "#bcadff", rule: "直前60営業日の高値を超え、出来高が直前20日平均の1.5倍以上の銘柄。" },
  { id: "breakdown", label: "トレンド崩れ", icon: "warn", color: "#83baff", rule: "直近5日にスコア70以上を記録し、前日比で2%を超えて下落して25日線を割った銘柄。" },
  { id: "watch", label: "ウォッチ", icon: "star", color: "#ffd48a", rule: "登録銘柄のうち、ランク変化・前日比で3%以上の値動き・本日のシグナル・200日線の上抜けや下抜け（候補・解消を含む）・引け後の開示のいずれかがある銘柄。複数に該当しても1銘柄と数えます。" },
] as const;
export type Highlight = typeof highlights[number]["id"];

export const signalLabels: Record<string, string> = {
  volume_spike: "出来高急増", breakout: "高値ブレイク", breakdown: "トレンド崩れ",
  pullback: "押し目反発", accumulation: "買い集め", rank_s: "Sランク入り",
};

export function rankChange(r: StockRow) {
  return r.traded_today && r.prev_rank && r.rank && r.prev_rank !== r.rank ? `${r.prev_rank} → ${r.rank}` : null;
}

export function changes(r: StockRow): string[] {
  if (r.missing) return [];
  const notes: string[] = [];
  if (r.traded_today) {
    for (const side of sides) {
      const { field, name, move } = crossInfo[side];
      for (const hit of r[field] ?? []) {
        if (hit.age !== 0) continue;
        const kind = crossKind(hit);
        const label = kind === "resolved" ? `前場の${move}解消` :
          kind === "continued" ? `${name}継続` :
          kind === "new" ? `後場に${name}` :
          kind === "candidate" ? `${name}候補` : name;
        notes.push(`${hit.period}日線 ${label}`);
      }
    }
    const rank = rankChange(r);
    if (rank) notes.push("ランク " + rank);
    if (r.chg1 != null && Math.abs(r.chg1) >= 3) notes.push(r.chg1 > 0 ? "3%以上上昇" : "3%以上下落");
    for (const key of r.signals_today) {
      if (key !== "rank_s" || !rank) notes.push(signalLabels[key] ?? key);
    }
  }
  if (r.disc_new || r.disc) notes.push((r.disc_new ? "新着開示 " : "開示 ") + (r.disc_new || r.disc));
  return notes;
}

export function groupHighlights(rows: StockRow[], watched: StockRow[]) {
  const groups: Record<Highlight, StockRow[]> = {
    surge: [], promoted: [], volume_spike: [], breakout: [], breakdown: [],
    watch: watched.filter(r => changes(r).length > 0)
      .sort((a, b) => Math.abs(b.chg1 ?? 0) - Math.abs(a.chg1 ?? 0)),
  };
  for (const r of rows) {
    if (!r.liquid || !r.traded_today) continue;
    if (r.chg1 != null && r.chg1 >= 5) groups.surge.push(r);
    if (r.rank === "S" && (r.prev_rank ? r.prev_rank !== "S" :
      r.prev_rank === undefined && r.signals_today.includes("rank_s"))) groups.promoted.push(r);
    for (const id of ["volume_spike", "breakout", "breakdown"] as const) {
      if (r.signals_today.includes(id)) groups[id].push(r);
    }
  }
  return groups;
}
