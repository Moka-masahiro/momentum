import { useMemo } from "react";
import { ExplorePage, Results } from "../components/Explore";
import { Card, Icon } from "../components/ui";
import { useEntryState } from "../router";
import { num, yenLarge } from "../format";
import { defaults, invalidCriteria, screenStocks, sorts, type Criteria, type Sort } from "../screening";
import type { Home } from "../types";

const amounts = [0, 50_000_000, 100_000_000, 500_000_000, 1_000_000_000, 10_000_000_000];
const presets = [
  { label: "上昇基調", score: "70", rsiLow: "50", rsiHigh: "70", turnover: 100_000_000 },
  { label: "RSI 30以下", score: "", rsiLow: "", rsiHigh: "30", turnover: 50_000_000 },
  { label: "10億円以上", score: "", rsiLow: "", rsiHigh: "", turnover: 1_000_000_000 },
];

function Filters({ data, sector }: { data: Home; sector: string }) {
  const [c, set] = useEntryState<Criteria>("criteria", { ...defaults, sector });
  const [sort, setSort] = useEntryState<Sort>("sort", "score");
  const [open, setOpen] = useEntryState("filtersOpen", true);
  const sectors = useMemo(() => Array.from(new Set(data.stocks.flatMap(r => r.sector33 ? [r.sector33] : [])))
    .sort((a, b) => a.localeCompare(b, "ja")), [data]);
  const hasRSI = data.stocks.some(r => r.rsi !== undefined);
  const error = invalidCriteria(c);
  const rows = useMemo(() => screenStocks(data.stocks, data.watchlist, c, sort), [c, data, sort]);
  const summary = [c.segment, c.sector, c.watch && "ウォッチ", c.score && "モメンタム度 " + c.score + "〜",
    (c.rsiLow || c.rsiHigh) && "RSI " + c.rsiLow + "〜" + c.rsiHigh, c.turnover && yenLarge(c.turnover) + "〜"].filter(Boolean);
  const numeric = (key: "score" | "rsiLow" | "rsiHigh", label: string, placeholder: string) => (
    <input type="text" inputMode="decimal" className="filter-input num" placeholder={placeholder} aria-label={label}
      value={c[key]} disabled={!hasRSI && key !== "score"} onChange={e => set({ ...c, [key]: e.target.value.normalize("NFKC").trim() })} />
  );
  return <>
    <Card className="filters" guide="screen-filters">
      <div className="filter-head">
        <button aria-expanded={open} onClick={() => setOpen(!open)} className="card-title">
          <Icon name="filter" />絞り込み条件<Icon name={open ? "up" : "down"} size={15} />
        </button>
        <button onClick={() => { set(defaults); setSort("score"); }}>リセット</button>
      </div>
      {open ? <>
        <div className="presets">
          {presets.map(({ label, ...p }) => (
            <button key={label} disabled={!hasRSI && !!p.rsiHigh} onClick={() => set({ ...c, ...p })}
              aria-pressed={p.score === c.score && p.rsiLow === c.rsiLow && p.rsiHigh === c.rsiHigh && p.turnover === c.turnover}>
              {label}
            </button>
          ))}
        </div>
        <div className="filter-fields">
          <label>市場<select aria-label="市場" className="filter-input" value={c.segment} onChange={e => set({ ...c, segment: e.target.value })}>
            <option value="">全市場</option>
            {["プライム", "スタンダード", "グロース"].map(s => <option key={s}>{s}</option>)}
          </select></label>
          <label>業種<select aria-label="業種" className="filter-input" value={c.sector} onChange={e => set({ ...c, sector: e.target.value })}>
            <option value="">全業種</option>
            {sectors.map(s => <option key={s}>{s}</option>)}
          </select></label>
          <label>モメンタム度の下限{numeric("score", "モメンタム度の下限", "指定なし")}</label>
          <label>売買代金（20日平均）<select aria-label="売買代金（20日平均）" className="filter-input" value={c.turnover} onChange={e => set({ ...c, turnover: Number(e.target.value) })}>
            {amounts.map(v => <option key={v} value={v}>{v ? yenLarge(v).replace(".0億", "億") + "以上" : "指定なし"}</option>)}
          </select></label>
          <div className="rsi-field">RSI（14日）<div>
            {numeric("rsiLow", "RSIの下限", "下限")}〜{numeric("rsiHigh", "RSIの上限", "上限")}
          </div></div>
        </div>
        {!hasRSI && <p className="note">RSIの絞り込みは次回の株価更新後に使えます。</p>}
        <label className="filter-watch"><input type="checkbox" checked={c.watch} onChange={e => set({ ...c, watch: e.target.checked })} />
          ウォッチ銘柄のみ（{data.watchlist.length}件）</label>
      </> : <button className="filter-summary" onClick={() => setOpen(true)}>{summary.join(" · ") || "すべての対象銘柄"}</button>}
      {error && <p role="alert" className="t-warn text-sm">{error}</p>}
    </Card>
    {!error && <Card>
      <div className="results-head">
        <h2 className="card-title" aria-live="polite"><span className="num t-accent">{num(rows.length)}</span>銘柄</h2>
        <select aria-label="並び順" value={sort} onChange={e => setSort(e.target.value as Sort)}>
          {Object.entries(sorts).map(([key, label]) => (hasRSI || key !== "rsi") && <option key={key} value={key}>{label}</option>)}
        </select>
      </div>
      <Results listKey={JSON.stringify([c, sort])} rows={rows} empty="該当する銘柄がありません。条件を少し広げてみてください。"
        extra={r => <><span className="reason-tag">スコア {num(r.score, 1)}</span>
          {hasRSI && <span>RSI {num(r.rsi, 1)}</span>}<span>{yenLarge(r.turnover20)}</span></>} />
      <p className="note mt-3">当日に取引があり、株価が100円以上の銘柄が対象です。指定した指標がない銘柄は除きます。</p>
    </Card>}
  </>;
}

export default function Screener({ sector = "" }: { sector?: string }) {
  return <ExplorePage title="スクリーニング">{data => <Filters key={sector} data={data} sector={sector} />}</ExplorePage>;
}
