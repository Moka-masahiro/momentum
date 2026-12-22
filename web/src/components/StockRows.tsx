import { num, yen } from "../format";
import { go } from "../router";
import type { StockRow } from "../types";
import { Delta, Icon, RankBadge, RowMarks, ThemeChip, WhyNote, hasMarks } from "./ui";

export function RankingRows({ rows, movement = false }: { rows: StockRow[]; movement?: boolean }) {
  return (
    <div className="stock-rows ranking-rows num">
      <div className="stock-columns">
        <span>順位</span><span>銘柄名</span><span>1か月</span><span>スコア</span><span>ランク</span>
      </div>
      {rows.map((r, i) => (
        <button className="stock-line" key={r.code} onClick={() => go(`stock/${r.code}`)}>
          <span className="place">{i + 1}
            {movement && r.prev_position != null && r.position != null && (
              <small className="place-change" aria-label={`前営業日 ${r.prev_position}位`}>
                {r.prev_position === r.position ? "→" : (r.prev_position > r.position ? "↑" : "↓") + Math.abs(r.prev_position - r.position)}
              </small>
            )}</span>
          <span className="stock-identity">
            <b>{r.name ?? r.code}</b>
            <small>{r.code}{r.segment && <span className="stock-segment">{r.segment}</span>}
              {!!r.signals_today?.length && <span className="t-gold" aria-label="本日シグナル"><Icon name="bolt" size={14} /></span>}
            </small>
          </span>
          <Delta v={r.chg20} />
          <span className="stock-score">{num(r.score)}</span>
          <RankBadge rank={r.rank} />
          {(r.theme || r.why) && (
            <span className="stock-tags"><ThemeChip row={r} /><WhyNote row={r} text={false} /></span>
          )}
        </button>
      ))}
      {rows.length === 0 && <p className="prose py-4 text-center">条件に合う銘柄がありません。</p>}
    </div>
  );
}

export function WatchRows({ rows, compact = false }: { rows: StockRow[]; compact?: boolean }) {
  return (
    <div className={`stock-rows watch-rows num ${compact ? "compact" : ""}`}>
      <div className="stock-columns">
        <span>銘柄名</span><span>株価 / 前日比</span>{!compact && <span>1か月</span>}<span>ランク</span>
      </div>
      {rows.map(r => r.missing ? (
        <div className="stock-line" key={r.code}><span>{r.code}</span><span className="t-3">日足なし</span></div>
      ) : (
        <button className="stock-line" key={r.code} onClick={() => go(`stock/${r.code}`)}>
          <span className="stock-identity">
            <b>{r.name ?? r.code}</b>
            <small>{r.code}{!compact && ` · ${num(r.score)}点${r.position ? " · " + num(r.position) + "位" : ""}`}</small>
          </span>
          <span className="stock-quote"><b>{yen(r.close)}</b><Delta v={r.chg1} /></span>
          {!compact && <Delta v={r.chg20} />}
          <RankBadge rank={r.rank} />
          {hasMarks(r) && <span className="stock-tags"><RowMarks row={r} /></span>}
        </button>
      ))}
    </div>
  );
}
