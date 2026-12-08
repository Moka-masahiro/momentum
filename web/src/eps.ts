/**
 * 日経平均の予想 EPS（1株あたり利益）。自分で入力した値を、この端末（ブラウザ）の中にだけ保存する。
 *
 * 予想 EPS は日経の公式の値を無料・合法に自動で取る手段が無い（日経の指数サイトと nikkei225jp.com のデータは
 * robots.txt で自動取得が禁止されている）ので、自分で見て入力する。ウォッチリストと同じく外には送らない。
 * 入力した日も一緒に残し、日が空いたら古いと分かるように出す。
 */
const KEY = "m_eps_v1";
const listeners = new Set<() => void>();

export const STALE_DAYS = 14;      // 入力からこの日数を過ぎたら「古い」と出す（目安は2週間）
export const PER_LOW = 14;
export const PER_HIGH = 16;

export interface Eps {
  value: number;     // 予想 EPS（円）
  date: string;      // 入力した日（"2026-12-08"。日本時間）
}

export function loadEps(): Eps | null {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) || "null");
    if (v && typeof v.value === "number" && v.value > 0 && typeof v.date === "string") return { value: v.value, date: v.date };
  } catch {
    /* 壊れた値・保存できない環境 */
  }
  return null;
}

export function saveEps(e: Eps | null) {
  try {
    if (e) localStorage.setItem(KEY, JSON.stringify(e));
    else localStorage.removeItem(KEY);
  } catch {
    /* プライベートブラウズ等で保存できない場合 */
  }
  listeners.forEach((f) => f());
}

export function onEpsChange(f: () => void): () => void {
  listeners.add(f);
  return () => listeners.delete(f);
}

/** 入力欄の文字を数値にする。全角数字・カンマ・「円」を許す。数値でない・0以下なら null */
export function parseEps(text: string): number | null {
  const s = text.normalize("NFKC").replace(/[,，\s円]/g, "");
  if (!/^\d+(\.\d+)?$/.test(s)) return null;
  const v = Number(s);
  return v > 0 && Number.isFinite(v) ? v : null;
}

/** 日本時間の今日（"2026-12-08"） */
export function todayJst(now: Date = new Date()): string {
  return new Date(now.getTime() + 9 * 3600 * 1000).toISOString().slice(0, 10);
}

/** 入力した日から何日たったか（日本時間の日付どうしの差） */
export function daysSince(date: string, now: Date = new Date()): number {
  return Math.round((Date.parse(todayJst(now)) - Date.parse(date)) / 86400000);
}

export interface PerLevels {
  per: number;           // いまの PER = 日経平均 ÷ EPS
  low: number;           // 14倍の水準 = 14 × EPS
  high: number;          // 16倍の水準 = 16 × EPS
  position: number;      // 14倍を0、16倍を1としたときの位置（帯の外なら 0 未満・1 超）
  where: "below" | "inside" | "above";
}

export function perLevels(close: number, eps: number): PerLevels {
  const per = close / eps;
  const low = PER_LOW * eps;
  const high = PER_HIGH * eps;
  const position = (per - PER_LOW) / (PER_HIGH - PER_LOW);
  return { per, low, high, position, where: per < PER_LOW ? "below" : per > PER_HIGH ? "above" : "inside" };
}

export const PER_STEP = 0.5;

export interface PerStep {
  per: number;           // 14.0, 14.5, … 16.0
  level: number;         // その PER にあたる日経平均の水準 = per × EPS
  diff: number;          // その水準 − いまの日経平均（マイナスは「いまより下にある水準」）
}

/** 14倍から16倍まで 0.5倍刻みの、日経平均の水準と、いまの値との差 */
export function perSteps(close: number, eps: number): PerStep[] {
  const out: PerStep[] = [];
  const n = Math.round((PER_HIGH - PER_LOW) / PER_STEP);
  for (let i = 0; i <= n; i++) {
    const per = PER_LOW + i * PER_STEP;
    const level = per * eps;
    out.push({ per, level, diff: level - close });
  }
  return out;
}
