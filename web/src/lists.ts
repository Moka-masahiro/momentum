/**
 * 機関の空売り残高・規制と注意の対象の一覧の、並べ方と絞り込み（画面とは分けて、テストする: src/lists.test.ts）。
 */
import type { ShortPosRow } from "./types";

/** 日々公表銘柄等の印。説明は JPX・日本証券金融の制度の説明（良い悪いの判定ではない） */
export const FLAG_MARKS = [
  { mark: "規", label: "規制", desc: "取引所による信用取引の規制（委託保証金率の引き上げなど）の対象" },
  { mark: "日", label: "日々公表", desc: "取引所が信用取引の残高を毎日公表する銘柄（日々公表銘柄）" },
  { mark: "監", label: "売買監理", desc: "取引所による売買監理の対象" },
  { mark: "株", label: "貸株申込制限", desc: "日本証券金融（日証金）の貸借取引で、貸株の申込みが制限されている銘柄" },
  { mark: "喚", label: "貸株注意喚起", desc: "日証金が、貸株の申込みについて注意喚起している銘柄" },
  { mark: "○", label: "取引所の注意喚起", desc: "取引所が、信用取引の利用について注意喚起している銘柄" },
] as const;

/** 件数が多いので、最初はウォッチリストの銘柄だけを出す印 */
export const HEAVY_MARKS = "株喚";

export interface FlagFilter {
  mark: string;             // "" = すべての印
  newOnly: boolean;         // その日に新しく付いた印のある銘柄だけ
  heavyWatchOnly: boolean;  // 「株」「喚」だけの銘柄は、ウォッチリストの銘柄だけ
  watched: Set<string>;
}

/** [code, 印, 新しく付いた印] を絞り込み、新しく付いた印のある銘柄を先に、あとはコード順に並べる */
export function filterFlags(items: [string, string, string][], f: FlagFilter): [string, string, string][] {
  return items
    .filter(([code, marks, fresh]) => {
      if (f.mark && !marks.includes(f.mark)) return false;
      if (f.newOnly && !(f.mark ? fresh.includes(f.mark) : fresh.length > 0)) return false;
      if (f.heavyWatchOnly && !f.watched.has(code)) {
        // 選んだ印（すべてのときは、その銘柄の印のすべて）が「株」「喚」だけなら出さない
        const relevant = f.mark ? f.mark : marks;
        if ([...relevant].every((m) => HEAVY_MARKS.includes(m))) return false;
      }
      return true;
    })
    .sort((a, b) => Number(b[2].length > 0) - Number(a[2].length > 0) || a[0].localeCompare(b[0]));
}

export type ShortTab = "top" | "up" | "down" | "watch";

/** 機関の空売り残高の一覧の並べ方。多い順 = 残高のある銘柄の合計の大きい順、増えた・減った = 直近の公表日の増減 */
export function sortShorts(rows: ShortPosRow[], tab: ShortTab, watched: Set<string>): ShortPosRow[] {
  const byTotal = (a: ShortPosRow, b: ShortPosRow) => b[1] - a[1] || a[0].localeCompare(b[0]);
  switch (tab) {
    case "top":
      return rows.filter((r) => r[2] > 0).sort(byTotal);
    case "up":
      return rows.filter((r) => r[3] != null && r[3] > 0).sort((a, b) => b[3]! - a[3]! || byTotal(a, b));
    case "down":
      return rows.filter((r) => r[3] != null && r[3] < 0).sort((a, b) => a[3]! - b[3]! || byTotal(a, b));
    case "watch":
      return rows.filter((r) => watched.has(r[0])).sort(byTotal);
  }
}
