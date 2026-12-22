import { useLayoutEffect, useRef, type ReactNode } from "react";
import { deltaClass, num, pct, signed } from "../format";
import { crossInfo, sides } from "../crosses";
import type { Rank, Session, StockRow, ThemeState, Why } from "../types";

/* ---------- アイコン（線画。currentColor で色を継ぐ） ---------- */

const P = { fill: "none", stroke: "currentColor", strokeWidth: 1.8, strokeLinecap: "round", strokeLinejoin: "round" } as const;

export function Icon({ name, size = 20 }: { name: string; size?: number }) {
  const s = { width: size, height: size, viewBox: "0 0 24 24", "aria-hidden": true } as const;
  switch (name) {
    case "up":
    case "down":
      return <svg {...s}><path {...P} d={name === "up" ? "M5 15l7-7 7 7" : "M5 9l7 7 7-7"} /></svg>;
    case "filter":
      return <svg {...s}><path {...P} d="M3 6h8m4 0h6M3 12h2m4 0h12M3 18h12m4 0h2" /><circle {...P} cx="13" cy="6" r="2" /><circle {...P} cx="7" cy="12" r="2" /><circle {...P} cx="17" cy="18" r="2" /></svg>;
    case "map":
      return <svg {...s}><rect {...P} x="3" y="4" width="18" height="16" rx="2" /><path {...P} d="M11 4v16m0-9h10m-5 0v9" /></svg>;
    case "compare":
      return <svg {...s}><path {...P} d="M3 4v16h18M6 15l4-6 4 3 6-8M6 8l4 5 4 3 6-5" /></svg>;
    case "plus":
      return <svg {...s}><path {...P} d="M5 12h14M12 5v14" /></svg>;
    case "podium":
      return <svg {...s}><path {...P} d="M3 20V10h6V4h6v9h6v7zM9 10v10m6-7v7" /></svg>;
    case "grid":
      return <svg {...s}>{[3, 14].flatMap(x => [3, 14].map(y => <rect key={x + "-" + y} {...P} x={x} y={y} width="7" height="7" rx="1.5" />))}</svg>;
    case "calendar":
      return <svg {...s}><rect {...P} x="3.5" y="5" width="17" height="16" rx="3" /><path {...P} d="M8 3v4m8-4v4M4 10h16" /></svg>;
    case "lock":
      return <svg {...s}><rect {...P} x="4.5" y="10" width="15" height="11" rx="2.5" /><path {...P} d="M7.5 10V7.5a4.5 4.5 0 0 1 9 0V10M12 15v1.5" /></svg>;
    case "shield":
      return <svg {...s}><path {...P} d="M12 2.5 20 6v5q0 6.5-8 10.5Q4 17.5 4 11V6zM9 12l2 2 4-4" /></svg>;
    case "eye-off":
      return <svg {...s}><path {...P} d="M3 3l18 18M9 6a10 10 0 0 1 3-.5c6 0 10 6.5 10 6.5a20 20 0 0 1-3 3.5M6 7.5A17 17 0 0 0 2 12s4 6.5 10 6.5a10 10 0 0 0 4.5-1M9 9a4 4 0 0 0 6 6" /></svg>;
    case "home":
      return <svg {...s}><path {...P} d="M4 11l8-7 8 7v8a1 1 0 0 1-1 1h-4v-6h-6v6H5a1 1 0 0 1-1-1z" /></svg>;
    case "search":
      return <svg {...s}><circle {...P} cx="11" cy="11" r="6.5" /><path {...P} d="M16 16l4.5 4.5" /></svg>;
    case "back":
      return <svg {...s}><path {...P} d="M15 5l-7 7 7 7" /></svg>;
    case "chev":
      return <svg {...s}><path {...P} d="M9 6l6 6-6 6" /></svg>;
    case "star":
      return <svg {...s}><path {...P} d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z" /></svg>;
    case "star-fill":
      return <svg {...s}><path fill="currentColor" stroke="currentColor" strokeWidth={2} strokeLinejoin="round" d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z" /></svg>;
    case "info":
      return <svg {...s}><circle {...P} cx="12" cy="12" r="8.5" /><path {...P} d="M12 11v5M12 7.6v.2" /></svg>;
    case "bars":
      return <svg {...s}><path {...P} d="M5 20V11M10 20V6M15 20v-7M20 20V9" /></svg>;
    case "trend":
      return <svg {...s}><path {...P} d="M3 17l6-6 4 4 8-8" /><path {...P} d="M15 7h6v6" /></svg>;
    case "cross-up":
    case "cross":
      return <svg {...s}><path {...P} stroke="var(--gold)" d="M2 17Q10 11 22 10" />
        <path {...P} stroke="var(--accent)" d={name === "cross-up" ? "M2 20Q10 21 14 12Q17 6 22 4" : "M2 5Q10 4 14 13Q17 19 22 20"} /></svg>;
    case "bolt":
      return <svg {...s}><path {...P} d="M13 3L5 13.5h6L10 21l8-10.5h-6z" /></svg>;
    case "eye":
      return <svg {...s}><path {...P} d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z" /><circle {...P} cx="12" cy="12" r="3" /></svg>;
    case "gear":
      return <svg {...s}><circle {...P} cx="12" cy="12" r="3" /><path {...P} d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" /></svg>;
    case "guide":
      return <svg {...s}><circle {...P} cx="12" cy="12" r="8.5" /><path {...P} d="M15.5 8.5l-2 5-5 2 2-5z" /></svg>;
    case "warn":
      return <svg {...s}><path {...P} d="M12 4l9 16H3z" /><path {...P} d="M12 10v4M12 17v.2" /></svg>;
    case "check":
      return <svg {...s}><path {...P} d="M5 12.5l4.5 4.5L19 7.5" /></svg>;
    case "close":
      return <svg {...s}><path {...P} d="M6 6l12 12M18 6L6 18" /></svg>;
    case "flask":
      return <svg {...s}><path {...P} d="M9 3h6M10 3v6l-5.5 9.5A1.7 1.7 0 0 0 6 21h12a1.7 1.7 0 0 0 1.5-2.5L14 9V3" /><path {...P} d="M7.5 15h9" /></svg>;
    case "pulse":
      return <svg {...s}><path {...P} d="M3 12h4l2.5-6 5 12 2.5-6h4" /></svg>;
    case "doc":
      return <svg {...s}><path {...P} d="M7 3h7l4 4v14H7zM14 3v4h4M10 12h5M10 16h5" /></svg>;
    case "tag":
      return <svg {...s}><path {...P} d="M3.5 12.5V4.5h8l9 9-8 8z" /><circle {...P} cx="8" cy="9" r="1.4" /></svg>;
    case "scale":
      return <svg {...s}><path {...P} d="M12 4v16M7.5 20h9M5 7h14M5 7l-2.5 6a2.6 2.6 0 0 0 5 0zM19 7l-2.5 6a2.6 2.6 0 0 0 5 0z" /></svg>;
    default:
      return null;
  }
}

/* ---------- ランク ---------- */

export function RankBadge({ rank, large = false }: { rank: Rank | null | undefined; large?: boolean }) {
  return (
    <span className={`rank ${large ? "rank-lg" : ""} ${rank ? `rank-${rank}` : "rank-none"}`} aria-label={rank ? `ランク${rank}` : "ランクなし"}>
      {rank ?? "—"}
    </span>
  );
}

// 推移の線は濃い背景の上でも追えるよう、C・D をバッジより明るくする。
export const RANK_COLOR: Record<string, string> = {
  S: "#ffda91",
  A: "#ffb971",
  B: "#f19158",
  C: "#dd774e",
  D: "#bd5e41",
};

export function rankOf(score: number | null | undefined): Rank | null {
  if (score == null) return null;
  if (score >= 85) return "S";
  if (score >= 70) return "A";
  if (score >= 55) return "B";
  if (score >= 40) return "C";
  return "D";
}

/* ---------- 値動きの理由 ---------- */

export const WHY_LABEL: Record<Why, string> = {
  news: "ニュース",
  supply: "需給",
  market: "地合い",
  unknown: "材料不明",
};

/** 値動きの理由のラベル。理由の無い日（目立った動きが無い）は何も出さない */
export function WhyChip({ why, className = "" }: { why: Why | null | undefined; className?: string }) {
  if (!why || !WHY_LABEL[why]) return null;
  return <span className={`why why-${why} ${className}`}>{WHY_LABEL[why]}</span>;
}

/** 一覧の2行目に添える理由（ラベルと短い文言。文言は長ければ省略） */
export function WhyNote({ row, text = true }: { row: { why?: Why | null; why_text?: string | null }; text?: boolean }) {
  if (!row.why) return null;
  return (
    <>
      <WhyChip why={row.why} />
      {text && row.why_text && <span className="why-text">{row.why_text}</span>}
    </>
  );
}

/* ---------- これからの材料（引け後の開示など） ---------- */

const SUPPLY_CATEGORIES = new Set(["増資・売出し", "自社株買い", "大株主の異動", "貸借銘柄"]);

/** 開示の分類のラベル。株の需給に関わる開示は「需給」と同じ色にする */
export function DiscChip({ category, prefix = "" }: { category: string | null | undefined; prefix?: string }) {
  if (!category) return null;
  return <span className={`why ${SUPPLY_CATEGORIES.has(category) ? "why-supply" : "why-news"}`}>{prefix}{category}</span>;
}

/* ---------- テーマ ---------- */

/** 状態を決めた期間（営業日） */
export const THEME_WINDOW: Record<ThemeState, string> = { surge: "5", rise: "20", hold: "60" };
export const THEME_STATE: Record<ThemeState, string> = { surge: "5日で急騰", rise: "20日で上昇", hold: "60日で上昇" };

/**
 * そろって上げているテーマの名前（一覧の行に添える）。売買代金も膨らんでいる（資金が集まっているかもしれない）
 * テーマは塗りつぶす
 */
export function ThemeChip({ row }: { row: Pick<StockRow, "theme" | "theme_flow"> }) {
  return row.theme ? <span className={`why ${row.theme_flow ? "why-flow" : "why-theme"}`}>{row.theme}</span> : null;
}

/** テーマの状態の印。売買代金も膨らんでいれば「資金集中？」を足す（かもしれない、の意味で ? を付ける） */
export function ThemeBadges({ state, flow }: { state: ThemeState | null; flow: boolean }) {
  if (!state) return null;
  return (
    <>
      {flow && <span className="why why-flow">資金集中？</span>}
      <span className="why why-theme">{THEME_STATE[state]}</span>
    </>
  );
}

type Marked = Pick<StockRow, "why" | "disc" | "std_ratio" | "signals_today" | "theme" | "theme_flow" | "crosses" | "golden_crosses">;

export function hasMarks(r: Marked): boolean {
  return !!(r.why || r.disc || r.theme || (r.std_ratio != null && r.std_ratio < 1) || r.signals_today?.length
    || sides.some(side => r[crossInfo[side].field]?.some(hit => hit.age === 0)));
}

/**
 * 一覧の行に並べる印（ウォッチリスト用）: きょうの値動きの理由・そろって上げているテーマ・
 * これからの材料（引け後の開示）・制度信用の売り長・当日のシグナル。何も無い銘柄は何も出さない
 */
export function RowMarks({ row }: { row: Marked }) {
  return (
    <>
      <WhyChip why={row.why} />
      <ThemeChip row={row} />
      <DiscChip category={row.disc} prefix="開示: " />
      {row.std_ratio != null && row.std_ratio < 1 && <span className="why why-supply">売り長 {num(row.std_ratio, 2)}倍</span>}
      {!!row.signals_today?.length && <span className="why why-market">⚡ シグナル</span>}
      {sides.map(side => {
        const { field, name, move } = crossInfo[side];
        const active = row[field]?.find(hit => hit.age === 0 && hit.kind !== "resolved");
        const resolved = row[field]?.some(hit => hit.age === 0 && hit.kind === "resolved");
        return [
          active && <span key={side} className={`why why-${side}`}>{name}{active.provisional && "候補"}</span>,
          resolved && <span key={side + "-resolved"} className="why why-market">前場の{move}解消</span>,
        ];
      })}
    </>
  );
}

/* ---------- データの時点 ---------- */

export const SESSION_LABEL: Record<Session, string> = { close: "大引け", flash: "大引け速報", am: "前場", intraday: "取引中" };

/** 前場・取引中・大引け速報の印を出す */
export function SessionBadge({ session }: { session: Session | undefined }) {
  if (!session || session === "close") return null;
  return <span className="chip chip-warn !text-[11px] !py-0.5 !px-2">{SESSION_LABEL[session]}</span>;
}

/** 株価がどの時点のものかと、次の更新を案内する */
export function SessionNote({ session, className = "" }: { session: Session | undefined; className?: string }) {
  if (!session || session === "close") return null;
  return (
    <p className={`note t-warn ${className}`}>
      {session === "flash"
        ? "終値とランキングを先に更新しました。信用残・空売りなどを含む全体更新は17:30ごろです。"
        : session === "am"
          ? "前場（11:30）までの株価と出来高です。大引け速報は16:05ごろ、全体更新は17:30ごろです。"
          : "取引中の株価と出来高です。大引け速報は16:05ごろ、全体更新は17:30ごろです。"}
    </p>
  );
}

/* ---------- 数値 ---------- */

export function Delta({ v, digits = 1, suffix = "%" }: { v: number | null | undefined; digits?: number; suffix?: string }) {
  return <span className={`${deltaClass(v)} num`}>{suffix === "%" ? pct(v, digits) : signed(v, digits, suffix)}</span>;
}

export function Score({ score, rank }: { score: number | null | undefined; rank: Rank | null | undefined }) {
  return (
    <span className="inline-flex items-center gap-2">
      <span className="text-[18px] font-bold num">{num(score)}</span>
      <RankBadge rank={rank} />
    </span>
  );
}

/* ---------- カード ---------- */

export function Card({
  title,
  icon,
  link,
  onLink,
  aside,
  sub,
  guide,
  children,
  className = "",
}: {
  title?: ReactNode;
  icon?: string;
  link?: string;
  onLink?: () => void;
  aside?: ReactNode;       // 見出しの右に置く、押せない補足（件数など）
  sub?: ReactNode;
  guide?: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`card ${className}`} data-guide={guide}>
      {(title || link || aside) && (
        <div className="card-head">
          <h2 className="card-title">
            {icon && <Icon name={icon} size={20} />}
            {title}
          </h2>
          {link && (
            <button className="card-link" onClick={onLink}>
              {link}
              <Icon name="chev" size={16} />
            </button>
          )}
          {aside && <span className="text-[13px] t-2 font-semibold whitespace-nowrap">{aside}</span>}
        </div>
      )}
      {sub && <div className="card-sub">{sub}</div>}
      {children}
    </section>
  );
}

export function Loading({ label = "読み込み中…", slow = false }: { label?: string; slow?: boolean }) {
  return (
    <div className="card">
      <div className="loading-bar mb-3" />
      <div className="t-2 text-sm">{label}</div>
      {slow && (
        <div className="note mt-2">
          初めて開くときは、全銘柄（約3,700）の最新値の読み込みと復号に数秒かかります。
        </div>
      )}
    </div>
  );
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="card" role="alert">
      <div className="flex items-center gap-2 t-warn font-bold">
        <Icon name="warn" size={18} />
        読み込めませんでした
      </div>
      <div className="t-2 text-sm mt-2 break-all">{message}</div>
      <div className="note mt-2">
        電波の状態を確認してください。データは取引のある日の昼と夕方に GitHub で作り直しており、その直後の数分はつながらないことがあります。
      </div>
      {onRetry && (
        <button className="btn-ghost mt-3" onClick={onRetry}>
          もう一度読み込む
        </button>
      )}
    </div>
  );
}

/* ---------- シート ---------- */

export function Sheet({ open, onClose, title, children }: { open: boolean; onClose: () => void; title?: ReactNode; children: ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const el = dialog.current;
    if (!open || !el) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    // モーダルを開いている間は背面にフォーカスを移さない。古い Safari でも内容は表示する。
    if (el.showModal) el.showModal();
    else el.setAttribute("open", "");
    return () => {
      el.close?.();
      document.body.style.overflow = prev;
    };
  }, [open]);
  if (!open) return null;
  return (
    <dialog ref={dialog} className="sheet-backdrop" aria-label={typeof title === "string" ? title : undefined}
      onCancel={onClose} onClick={e => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="sheet">
        <div className="sheet-grip" />
        <div className="flex items-center justify-between mb-2">
          <div className="text-[16px] font-bold">{title}</div>
          <button className="btn-ghost text-sm" onClick={onClose}>
            閉じる
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}

export function Seg<T extends string>({ value, options, onChange }: { value: T; options: { value: T; label: string }[]; onChange: (v: T) => void }) {
  return (
    <div className="seg" role="tablist">
      {options.map((o) => (
        <button key={o.value} role="tab" aria-selected={o.value === value} className={o.value === value ? "on" : ""} onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

/** 一覧の絞り込み: ウォッチリストだけ（登録があるときだけ出す）と、流動性のある銘柄だけ */
export function ScopeChecks({ liquidOnly, onLiquid, watchOnly, onWatch, hasWatch }: {
  liquidOnly: boolean;
  onLiquid: (v: boolean) => void;
  watchOnly: boolean;
  onWatch: (v: boolean) => void;
  hasWatch: boolean;
}) {
  return (
    <span className="flex items-center gap-3">
      {hasWatch && (
        <label className="flex items-center gap-1.5 text-[13px] t-2">
          <input type="checkbox" checked={watchOnly} onChange={(e) => onWatch(e.target.checked)} />
          ウォッチだけ
        </label>
      )}
      <label className="flex items-center gap-1.5 text-[13px] t-2">
        <input type="checkbox" checked={liquidOnly} disabled={watchOnly} onChange={(e) => onLiquid(e.target.checked)} />
        流動性あり
      </label>
    </span>
  );
}

export function Disclaimer() {
  return (
    <p className="note mt-4 px-1">
      価格は yfinance（無料・非公式）の日足で、リアルタイムではありません。指標とシグナルは決まったルールで機械的に計算した参考情報で、売買の推奨ではありません。実績の数字は過去約2年分の日足による検証結果で、将来も同じになるとは限りません。値動きの理由は、会社の適時開示（やのしん TDnet WEB-API 経由）と JPX の公表データから機械的に付けた手がかりで、原因の証明ではありません。データは取引のある日の昼と夕方に GitHub Actions が自動で作り直しています。
      チャート: <a href="https://www.tradingview.com/" target="_blank" rel="noreferrer" className="underline">TradingView Lightweight Charts™</a>
    </p>
  );
}
