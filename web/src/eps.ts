/** 日経平均の予想EPS。手入力は従来の端末保存のまま、自動値とは分けて扱う。 */
const KEY = "m_eps_v1";
const MODE_KEY = "m_eps_manual_v1";
const listeners = new Set<() => void>();

export const STALE_DAYS = 14;      // 入力からこの日数を過ぎたら「古い」と出す（目安は2週間）
export const PER_LOW = 14;
export const PER_HIGH = 16;

export interface Eps {
  value: number;     // 予想 EPS（円）
  date: string;      // 手入力した日、または表の基準日（日本時間）
  table?: boolean;   // 表の行を貼り付けて保存したときだけ付く
}

export interface AutoEps extends Eps {
  per: number;
  close: number;
  change: number | null;
  previous: boolean;
}

export function manualSelected() {
  try { return localStorage.getItem(MODE_KEY) === "1"; } catch { return false; }
}

export function setManualSelected(manual: boolean) {
  try {
    if (manual) localStorage.setItem(MODE_KEY, "1");
    else localStorage.removeItem(MODE_KEY);
  } catch { /* 保存できないときはこの画面でだけ使う */ }
}

/** 投資の森の月日行と、従来の「加重平均」の年・出来高付きの行の両方を受け付ける。 */
export function parseEpsRow(raw: string, today = todayJst()): Eps | null {
  const text = raw.normalize("NFKC").replace(/−/g, "-").trim();
  const [stamp, price, delta, ...numbers] = text.split(/\s+/);
  if (!delta || (text.match(/(?:\d{4}[-/])?\d{1,2}[-/]\d{1,2}/g) ?? []).length !== 1) return null;
  const short = stamp.match(/^(\d{1,2})\/(\d{1,2})$/);
  let date = stamp.replace(/\//g, "-");
  if (short) {
    const md = short[1].padStart(2, "0") + "-" + short[2].padStart(2, "0");
    const year = Number(today.slice(0, 4)) - (md > today.slice(5) ? 1 : 0);
    date = String(year) + "-" + md;
    // 投資の森は直近2か月分。未来の月日を前年の値として保存しない。
    if (Date.parse(today) - Date.parse(date) > 92 * 86400000) return null;
  }
  const time = Date.parse(date);
  if (!Number.isFinite(time) || new Date(time).toISOString().slice(0, 10) !== date || date > today ||
      [0, 6].includes(new Date(time).getUTCDay())) return null;
  const decimal = /^(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{1,2})?$/;
  const [per, , eps] = short ? numbers : numbers.slice(1);
  if (!eps || ![price, delta.replace(/^[+-]/, ""), ...numbers.slice(0, short ? 3 : 4)].every(s => decimal.test(s))) return null;
  const [close, multiple, value] = [price, per, eps].map(s => Number(s.replace(/,/g, "")));
  if (![close, multiple, value].every(n => n > 0 && Number.isFinite(n))) return null;
  if (Math.round((close / multiple + 1e-9) * 100) !== Math.round(value * 100)) return null;
  return { date, value, table: true };
}

export function loadEps(): Eps | null {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) || "null");
    if (v && typeof v.value === "number" && v.value > 0 && typeof v.date === "string") return { value: v.value, date: v.date, ...(v.table ? { table: true } : {}) };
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
