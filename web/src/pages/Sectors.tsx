import { useMemo } from "react";
import { ExplorePage, Results } from "../components/Explore";
import { Card, Delta, Icon, Seg } from "../components/ui";
import { num, pct, yenLarge } from "../format";
import { go, useEntryState } from "../router";
import { sectorStats, tileRows, type Period, type Sector } from "../sectors";
import type { Home } from "../types";

const periods: { value: Period; label: string; scale: number }[] = [
  { value: "chg1", label: "前日比", scale: 3 },
  { value: "chg5", label: "5日", scale: 6 },
  { value: "chg20", label: "1か月", scale: 12 },
  { value: "chg60", label: "3か月", scale: 20 },
];
const shortNames: Record<string, string> = {
  "証券、商品先物取引業": "証券・先物", "倉庫・運輸関連業": "倉庫・運輸",
  "ガラス・土石製品": "ガラス・土石", "石油・石炭製品": "石油・石炭",
};
function tileColor(change: number, scale: number) {
  const intensity = Math.min(1, Math.sqrt(Math.abs(change) / scale));
  const end = change > 0 ? [183, 53, 78] : [33, 99, 184];
  return "rgb(" + [44, 60, 82].map((v, i) => Math.round(v + (end[i] - v) * intensity)).join(",") + ")";
}

function HeatMap({ sectors, today, scale }: { sectors: Sector[]; today: boolean; scale: number }) {
  const max = sectors[0]?.amount || 1;
  return <Card className="heat-card" guide="industry-map" title="業種別ヒートマップ" icon="map" aside={sectors.length + "業種"}>
    <p className="card-sub">色は平均騰落率、大きさは{today ? "当日の概算売買代金" : "売買代金の20日平均"}です。業種をタップすると内訳を確認できます。</p>
    <div className="heat-legend num"><span>−{scale}%</span><i />0%<i /><span>+{scale}%</span></div>
    <div className="heat-map num">
      {tileRows(sectors).map((row, i) => (
        <div className="heat-line" key={row[0].name} style={{ minHeight: 57 + 38 * Math.sqrt(row[0].amount / max) + (i ? 0 : 20) }}>
          {row.map(s => (
            <button key={s.name} onClick={() => go("sectors/" + encodeURIComponent(s.name))}
              style={{ flexGrow: Math.sqrt((s.amount || 1) / (row[0].amount || 1)), backgroundColor: tileColor(s.change, scale) }}
              aria-label={s.name + " " + pct(s.change) + " " + yenLarge(s.amount)}>
              <span>{shortNames[s.name] ?? s.name}</span>
              <b>{pct(s.change)}</b>
              {i === 0 && <small>{yenLarge(s.amount)}</small>}
            </button>
          ))}
        </div>
      ))}
    </div>
    {!sectors.length && <p className="result-empty">この期間のデータはありません。</p>}
    <p className="note mt-3">当日取引のある株価100円以上・売買代金20日平均5,000万円以上の銘柄で、集計に必要な値が揃うものが対象です。騰落率は単純平均です。
      {today ? "売買代金は当日の株価×出来高による概算です。" : "当日の概算値がないため20日平均を使っています。"}
      金額順に並べ、読みやすいよう面積の差を抑えています。</p>
  </Card>;
}

function Breakdown({ sector: s, period, today }: { sector: Sector; period: Period; today: boolean }) {
  const [order, setOrder] = useEntryState("order", "gain");
  const amount = today ? "turnover_today" : "turnover20";
  const rows = [...s.rows].sort((a, b) => order === "money" ? b[amount]! - a[amount]!
    : (b[period]! - a[period]!) * (order === "gain" ? 1 : -1));
  return <>
    <Card title={s.name} icon="map" aside={num(rows.length) + "銘柄"}>
      <div className="industry-totals">
        <div>平均騰落率<b><Delta v={s.change} /></b></div>
        <div>{today ? "概算売買代金" : "売買代金の20日平均"}<b>{yenLarge(s.amount)}</b></div>
      </div>
      <div className="breadth-strip"><i style={{ flex: s.up }} /><i style={{ flex: rows.length - s.up - s.down }} /><i style={{ flex: s.down }} /></div>
      <div className="industry-counts"><span className="t-up">上昇 {s.up}</span>横ばい {rows.length - s.up - s.down}<span className="t-down">下落 {s.down}</span></div>
      <button className="sector-screen" onClick={() => go("screen/" + encodeURIComponent(s.name))}>
        <Icon name="filter" size={18} />この業種で絞り込む<Icon name="chev" size={16} />
      </button>
    </Card>
    <Card>
      <div className="results-head">
        <h2 className="card-title">構成銘柄</h2>
        <select aria-label="並び順" value={order} onChange={e => setOrder(e.target.value)}>
          <option value="gain">上昇率順</option><option value="loss">下落率順</option><option value="money">売買代金順</option>
        </select>
      </div>
      <Results listKey={period + order} rows={rows} change={period} extra={r => <>
        <span className="reason-tag">スコア {num(r.score, 1)}</span>
        <span>{today ? "概算" : "20日平均"} {yenLarge(r[amount])}</span>
      </>} />
    </Card>
  </>;
}

function SectorsBody({ data, name }: { data: Home; name?: string }) {
  const [period, setPeriod] = useEntryState<Period>("period", "chg1");
  const { sectors, today } = useMemo(() => sectorStats(data.stocks, period), [data, period]);
  const sector = sectors.find(s => s.name === name);
  return <>
    <Seg value={period} onChange={setPeriod} options={periods} />
    {!name ? <HeatMap sectors={sectors} today={today} scale={periods.find(p => p.value === period)!.scale} />
      : sector ? <Breakdown key={name} sector={sector} period={period} today={today} />
      : <Card><p className="prose">この業種のデータはありません。期間を変更してください。</p></Card>}
  </>;
}

export default function Sectors({ name }: { name?: string }) {
  return <ExplorePage title={name ? "業種の内訳" : "業種マップ"}>{data => <SectorsBody data={data} name={name} />}</ExplorePage>;
}
