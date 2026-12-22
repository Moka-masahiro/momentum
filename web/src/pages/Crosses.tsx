import { useMemo } from "react";
import { ExplorePage } from "../components/Explore";
import { Card, Icon } from "../components/ui";
import { CrossPlot, Periods } from "../components/CrossChart";
import { crossInfo, crossKind, crossLabels, groupCrosses, periods, sides, type CrossResult } from "../crosses";
import { mdDate, num, signed } from "../format";
import { go, useEntryState } from "../router";
import type { CrossKind, CrossPeriod, CrossSide, Home } from "../types";

export function CrossLink({ data }: { data: Home }) {
  const pending = data.session === "am" || data.session === "intraday";
  return sides.map(side => {
    const { field, name, icon, move } = crossInfo[side];
    if (!data.stocks.some(row => row[field])) return null;
    const { active, resolved } = groupCrosses(data.stocks, data.watchlist, 1, false, side);
    return (
      <button key={side} className="cross-link" data-side={side} onClick={() => go(side === "golden" ? "crosses/golden" : "crosses")}>
        <Icon name={icon} size={27} />
        <span>{name}<small>200日線を{move}{resolved ? ` · 解消 ${num(resolved)}銘柄` : ""}</small></span>
        <span>{pending && "候補 "}<b>{num(active)}</b> 銘柄</span>
        <Icon name="chev" size={16} />
      </button>
    );
  });
}

function CrossRow({ item: { row, hit, watched }, side }: { item: CrossResult; side: CrossSide }) {
  const kind = crossKind(hit);
  const short = hit.short[hit.short.length - 1];
  const long = hit.long[hit.long.length - 1];
  const amDiff = hit.morning ? hit.morning[0] - hit.morning[1] : null;
  const diff = short - long;
  const digits = [amDiff, diff].some(v => v != null && v !== 0 && Math.abs(v) < 0.01) ? 4 : 2;
  return (
    <button className="cross-row" onClick={() => go(`stock/${row.code}/${hit.period}${side === "golden" ? "/golden" : ""}`)}>
      <span className="cross-identity">
        <b>{watched && <span className="t-gold" role="img" aria-label="ウォッチ中"><Icon name="star-fill" size={14} /></span>}
          {row.name ?? row.code}</b>
        <small>{row.code} · {row.sector33 ?? row.segment ?? "—"}</small>
      </span>
      <CrossPlot short={hit.short} long={hit.long} />
      <span className="cross-date">{mdDate(hit.date)}</span>
      <Icon name="chev" size={15} />
      <span className="cross-values">
        {amDiff != null ? (
          <span className="cross-spread">
            <span>前場 <b>{signed(amDiff, digits)}円</b></span>
            <span aria-hidden="true">→</span>
            <span>大引け <b>{signed(diff, digits)}円</b></span>
          </span>
        ) : (
          <>
            <span><i className="cross-short" />{hit.period}日 <b>{num(short, digits)}</b></span>
            <span><i className="cross-long" />200日 <b>{num(long, digits)}</b></span>
          </>
        )}
        <span className="cross-badge" data-kind={kind}>{crossLabels[kind]}</span>
      </span>
    </button>
  );
}

const categories: CrossKind[] = ["continued", "new", "resolved"];

function Scan({ data, initial }: { data: Home; initial: CrossSide }) {
  const [side, setSide] = useEntryState<CrossSide>("crossSide", initial);
  const { field, icon, move, from, verb } = crossInfo[side];
  const [days, setDays] = useEntryState<1 | 5>("crossDays", 1);
  const [watchOnly, setWatchOnly] = useEntryState("crossWatch", false);
  const [period, setPeriod] = useEntryState<CrossPeriod>("crossPeriod", 100);
  const [filter, setFilter] = useEntryState<CrossKind | null>("crossKind", null);
  const [limit, setLimit] = useEntryState("crossLimit", 30);
  const { groups, active, resolved } = useMemo(
    () => groupCrosses(data.stocks, data.watchlist, days, watchOnly, side), [data, days, watchOnly, side]);
  const matches = groups[period];
  const counts = { continued: 0, new: 0, resolved: 0, candidate: 0, unavailable: 0 };
  for (const { hit } of matches) counts[crossKind(hit)]++;
  const hasComparison = categories.some(k => counts[k] > 0);
  const selected = filter && counts[filter] ? filter : null;
  const rows = selected ? matches.filter(({ hit }) => crossKind(hit) === selected) : matches;
  const other = periods.find(n => groups[n].length);
  const pending = data.session === "am" || data.session === "intraday";
  const morning = pending && days === 1;
  const reset = () => { setFilter(null); setLimit(30); };
  const selector = (
    <div className="cross-sides" role="group" aria-label="200日線との交差の向き">
      {sides.map(value => (
        <button key={value} data-side={value} aria-pressed={side === value} onClick={() => {
          if (side !== value) { setSide(value); reset(); }
        }}>
          <Icon name={crossInfo[value].icon} size={21} />{crossInfo[value].name}
        </button>
      ))}
    </div>
  );
  if (!data.stocks.some(r => r[field])) return <>
    {selector}
    <Card><p className="prose">この日のデータに{move}の判定はありません。次の更新後にご確認ください。</p></Card>
  </>;

  return (
    <>
      {selector}
      <Card className="cross-filters" icon={icon} title={morning ? `${move}候補` : days === 5 ? "直近の判定" : "大引けの判定"}
        aside={morning ? `${num(active)}銘柄` :
          `${move}${pending ? "・候補" : ""} ${num(active)} ／ 解消 ${num(resolved)}`}>
        {morning ? (
          <p className="card-sub">短期線が200日線を{move}た候補です。大引け後に継続・新規発生・解消を判定します。</p>
        ) : (
          <p className="card-sub">各線の件数には解消した銘柄も含みます。<br />「前場 → 大引け」は200日線との差です。</p>
        )}
        <div className="cross-tools">
          <div role="group" aria-label="判定日">
            {([1, 5] as const).map(d => (
              <button key={d} aria-pressed={days === d} onClick={() => { setDays(d); reset(); }}>
                {d === 1 ? "当日" : "直近5営業日"}
              </button>
            ))}
          </div>
          <button className="cross-watch" aria-pressed={watchOnly} onClick={() => { setWatchOnly(!watchOnly); reset(); }}>
            <Icon name={watchOnly ? "star-fill" : "star"} size={15} />ウォッチのみ
          </button>
        </div>
        <Periods period={period} select={n => { setPeriod(n); reset(); }} groups={groups} />
      </Card>

      <Card className="cross-results" title={<span aria-live="polite"><i className="cross-short" />{period}日線 <span className="t-muted">×</span> <i className="cross-long" />200日線</span>}
        aside={selected ? <button className="card-link" onClick={reset}>すべて表示</button> : `${num(rows.length)}銘柄`}>
        {hasComparison && (
          <div className="cross-kinds" role="group" aria-label="前場からの変化で絞り込む">
            {categories.map(kind => (
              <button key={kind} data-kind={kind} aria-pressed={selected === kind} disabled={!counts[kind]}
                onClick={() => { setFilter(selected === kind ? null : kind); setLimit(30); }}>
                {crossLabels[kind]}<b>{num(counts[kind])}<span className="sr-only">銘柄</span></b>
              </button>
            ))}
          </div>
        )}
        {!!counts.unavailable && <p className="note mb-2">前場データのない{num(counts.unavailable)}銘柄は大引けの{move}のみ表示します。</p>}
        {!rows.length && (
          <div className="result-empty">
            <p className="card-sub">{watchOnly && !data.watchlist.length ? "ウォッチに登録された銘柄がありません。" :
              `${days === 1 ? "当日" : "直近5営業日"}の${period}日線に該当する銘柄はありません。`}</p>
            {other ? <button className="btn-ghost text-sm" onClick={() => { setPeriod(other); reset(); }}>{other}日線の{groups[other].length}銘柄を見る</button>
              : watchOnly ? <button className="btn-ghost text-sm" onClick={() => { setWatchOnly(false); reset(); }}>全銘柄から探す</button>
              : days === 1 && <button className="btn-ghost text-sm" onClick={() => { setDays(5); reset(); }}>直近5営業日を見る</button>}
          </div>
        )}
        {rows.slice(0, limit).map(item => <CrossRow key={item.row.code} item={item} side={side} />)}
        {rows.length > limit && (
          <button className="btn-ghost w-full text-sm mt-2" onClick={() => setLimit(limit + 30)}>
            さらに表示（残り{num(rows.length - limit)}件）
          </button>
        )}
      </Card>

      <div className="note px-1">
        <p>前営業日は200日線{from}だった短期線が、判定時点で200日線を{verb}ると{move}です。数値は判定日の単純移動平均（円）で、丸める前の値を使います。</p>
        <p className="mt-2">同じ銘柄・同じ線は選んだ方向の最新の判定を表示します。{move}と解消の銘柄数はそれぞれ重複を除きます。線によって両方に含まれる場合があります。</p>
        <p className="mt-2">判定には分割補正後の株価が連続で201営業日分必要です。売買の推奨を目的とした表示ではありません。</p>
      </div>
    </>
  );
}

export default function Crosses({ initial }: { initial: CrossSide }) {
  return <ExplorePage title="200日線クロス">{data => <Scan key={initial} data={data} initial={initial} />}</ExplorePage>;
}
