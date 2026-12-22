import { CrossLink } from "./Crosses";
import { useMemo } from "react";
import { Card, Delta, Icon, SESSION_LABEL } from "../components/ui";
import { ExplorePage, Results } from "../components/Explore";
import { changes, groupHighlights, highlights, type Highlight } from "../highlights";
import { num, signed } from "../format";
import { go } from "../router";
import type { Home, StockRow } from "../types";

function Counts({ data, active }: { data: Home; active?: Highlight }) {
  const groups = useMemo(() => groupHighlights(data.stocks, data.watchlist), [data]);
  const watch = groups.watch[0];
  const info = highlights.find(item => item.id === active);
  return (
    <>
      <Card className="focus-card" guide="today-focus" title={active ? undefined : "今日の注目銘柄"} icon="pulse"
        aside={!active && SESSION_LABEL[data.session ?? "close"]}>
        <div className="focus-grid">
          {highlights.map(({ id, label, icon, color }) => (
            <button key={id} onClick={() => go("focus/" + id)} className="focus-item"
              aria-pressed={id === active} aria-label={`${label}${id === "watch" ? "の変化" : ""} ${groups[id].length}銘柄`}>
              <span><span style={{ color }}><Icon name={icon} size={18} /></span><b>{num(groups[id].length)}</b></span>
              {label}{id === "watch" && "の変化"}
            </button>
          ))}
        </div>
        {!active && <CrossLink data={data} />}
        {!active && watch && (
          <button className="watch-change" onClick={() => go("focus/watch")}>
            <Icon name="star-fill" size={15} /><b>{watch.name ?? watch.code}</b>
            {watch.traded_today && Math.abs(watch.chg1 ?? 0) >= 3
              ? <Delta v={watch.chg1} /> : <span>{changes(watch)[0]}</span>}<Icon name="chev" size={15} />
          </button>
        )}
        {!active && <div className="tool-links">
          <button onClick={() => go("screen")}><Icon name="filter" size={19} />条件で探す</button>
          <button onClick={() => go("sectors")}><Icon name="map" size={19} />業種マップ</button>
          <button onClick={() => go("compare")}><Icon name="compare" size={19} />銘柄比較</button>
        </div>}
      </Card>
      {info && <HighlightList key={info.id} info={info} rows={groups[info.id]} data={data} />}
    </>
  );
}

function HighlightList({ info, rows, data }: { info: typeof highlights[number]; rows: StockRow[]; data: Home }) {
  const id = info.id;
  const watch = id === "watch";
  const sorted = watch ? rows : [...rows].sort((a, b) => {
    if (id === "breakdown") return (a.chg1 ?? 0) - (b.chg1 ?? 0);
    if (id === "volume_spike") return (b.vr ?? 0) - (a.vr ?? 0);
    if (id === "promoted") return (b.score ?? 0) - (a.score ?? 0);
    return (b.chg1 ?? 0) - (a.chg1 ?? 0);
  });
  const rule = id === "promoted" && data.stocks[0]?.prev_rank === undefined
    ? "前日ランクの記録がないため、Sランク入りのシグナルを表示します。" : info.rule;
  return (
    <Card title={watch ? "ウォッチの変化" : info.label} icon={info.icon} aside={num(rows.length) + "銘柄"}>
      <p className="card-sub">{rule}</p>
      {!watch && <p className="note mb-3">株価100円以上・売買代金20日平均5,000万円以上が対象です。
        {["breakout", "breakdown", "volume_spike"].includes(id) && "同じシグナルは直前10営業日と重複する場合を除きます。"}</p>}
      <Results rows={sorted} empty={watch && !data.watchlist.length ? "銘柄詳細の☆からウォッチに登録すると、変化がここに並びます。" : undefined}
        extra={r => <>{changes(r).map(note => <span className="reason-tag" key={note}>{note}</span>)}
          {id === "volume_spike" && r.vr != null && <span>出来高 {num(r.vr, 1)}倍</span>}
          {r.score_d1 != null && <span>スコア前日比 {signed(r.score_d1, 1)}</span>}
          {r.disc_new_text || r.disc_text || r.why_text ? <span className="result-news">{r.disc_new_text || r.disc_text || r.why_text}</span> : null}
        </>} />
      {watch && <button className="btn-ghost w-full mt-2 text-sm" onClick={() => go("watchlist")}>ウォッチリストへ</button>}
    </Card>
  );
}

export function TodayCard({ data }: { data: Home }) {
  return <Counts data={data} />;
}

export default function Highlights({ category }: { category?: string }) {
  const active = highlights.find(item => item.id === category)?.id ?? "surge";
  return <ExplorePage title="今日の注目銘柄">{data => <Counts data={data} active={active} />}</ExplorePage>;
}
