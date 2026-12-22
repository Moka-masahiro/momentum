import { useMemo, useState, type ReactNode } from "react";
import { maxStocks, relativePrices } from "../comparison";
import { useComparison } from "../components/Comparison";
import { ExplorePage } from "../components/Explore";
import LineChart from "../components/LineChart";
import SearchSheet from "../components/SearchSheet";
import { Card, Delta, ErrorBox, Icon, Loading, RankBadge, Seg } from "../components/ui";
import { api, useData } from "../data";
import { num, pct, slashDate, yen, yenLarge } from "../format";
import { go, useEntryState } from "../router";
import type { Home, StockDetail, StockRow } from "../types";

const colors = ["#53e7ca", "#ffcb76", "#bdabff"];
const zero = { 0: 0 };
const periods = [
  { value: "20", label: "1か月" }, { value: "60", label: "3か月" },
  { value: "120", label: "6か月" }, { value: "249", label: "1年" },
];

function CompareChart({ stocks }: { stocks: StockDetail[] }) {
  const [period, setPeriod] = useEntryState("chartPeriod", "60");
  const { dates, lines, partial } = useMemo(() => {
    const { dates, series, partial } = relativePrices(stocks, Number(period));
    return { dates, partial, lines: stocks.map((s, i) => ({
      key: s.code, label: s.code, color: colors[i], series: series[i], format: (v: number | null) => pct(v),
    })) };
  }, [period, stocks]);
  return <Card title="株価の騰落率" icon="trend" aside="共通の初日を0%に">
    <Seg options={periods} value={period} onChange={setPeriod} />
    {dates.length < 2 ? <p className="note mt-3">共通の株価が2日分以上あるときに表示できます。期間を長くしてみてください。</p> : <>
      <div className="compare-chart num"><LineChart key={period} lines={lines} baselines={zero} height={193} /></div>
      <p className="note mt-2">{slashDate(dates[0])} 〜 {slashDate(dates.at(-1))} · {dates.length}営業日</p>
      {partial && <p className="note">選んだ期間のうち、全銘柄に株価がある日だけを表示しています。</p>}
    </>}
  </Card>;
}

const metrics: [string, (s: StockDetail) => ReactNode][] = [
  ["ランク", s => <RankBadge rank={s.rank} />],
  ["スコア", s => num(s.score, 1)],
  ["株価", s => yen(s.close)],
  ["前日比", s => <Delta v={s.traded_today ? s.chg1 : null} />],
  ["5日", s => <Delta v={s.chg5} />],
  ["1か月", s => <Delta v={s.chg20} />],
  ["3か月", s => <Delta v={s.chg60} />],
  ["RSI", s => num(s.metrics.rsi, 1)],
  ["売買代金", s => yenLarge(s.turnover20)],
  ["出来高比", s => s.vr != null ? num(s.vr, 1) + "倍" : "—"],
];
function CompareTable({ stocks }: { stocks: StockDetail[] }) {
  return <Card title="指標を比較" icon="scale">
    <table className="comparison num">
      <thead><tr><th scope="col">銘柄</th>
        {stocks.map((s, i) => <th scope="col" key={s.code} style={{ color: colors[i] }}>
          <button onClick={() => go("stock/" + s.code)} aria-label={s.code + " " + s.name + "の詳細"}>{s.code}</button>
        </th>)}
      </tr></thead>
      <tbody>{metrics.map(([label, render]) => <tr key={label}>
        <th scope="row">{label}</th>{stocks.map(s => <td key={s.code}>{render(s)}</td>)}
      </tr>)}</tbody>
    </table>
    <p className="note mt-3">スコアはモメンタム度、RSIは14日間、売買代金は20日平均です。出来高比は直前20日平均との比較です。</p>
    {stocks.filter(s => !s.traded_today).map(s => <p className="note t-warn" key={s.code}>{s.code}は当日の売買がなく、株価は{slashDate(s.last_date)}時点です。</p>)}
  </Card>;
}

function CompareData({ codes, home }: { codes: string[]; home: Home }) {
  const { data, error, loading, reload } = useData("compare|" + codes.join("|"), () => Promise.all(codes.map(code => api.stock(code))));
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  if (!data) return <Loading />;
  if (data.some(d => d.as_of !== home.as_of || (d.session ?? "close") !== (home.session ?? "close"))) {
    return loading ? <Loading /> : <ErrorBox message="株価の更新時点が異なります。画面を読み直してください。" onRetry={() => location.reload()} />;
  }
  return <><CompareChart stocks={data} /><CompareTable stocks={data} /></>;
}

function Picker({ home }: { home: Home }) {
  const { codes, toggle, clear } = useComparison();
  const [search, setSearch] = useState(false);
  const selected = codes.map(code => home.stocks.find(r => r.code === code));
  const available = (r: StockRow) => !r.missing && !codes.includes(r.code);
  const watched = home.watchlist.filter(available);
  const suggestions = watched.length ? watched : home.ranking.filter(available);
  return <>
    <Card className="compare-picks" guide="compare-picker">
      <div className="filter-head">
        <h2 className="card-title"><Icon name="compare" />比較する銘柄<span className="t-accent text-sm">{codes.length} / {maxStocks}</span></h2>
        {codes.length > 0 && <button onClick={clear}>全解除</button>}
      </div>
      {codes.map((code, i) => <div className="compare-pick" key={code}>
        <button disabled={!selected[i]} onClick={() => go("stock/" + code)}>
          <b style={{ color: colors[i] }}>{code}</b><span>{selected[i] ? selected[i].name ?? code : "データなし"}</span>
        </button>
        <button onClick={() => toggle(code)} aria-label={code + "を比較から外す"}><Icon name="close" size={17} /></button>
      </div>)}
      {codes.length === 0 && <p className="card-sub">2〜3銘柄を選ぶと、同じ期間の値動きと主要指標を並べて確認できます。</p>}
      {codes.length < maxStocks && <button className="sector-screen" onClick={() => setSearch(true)}><Icon name="search" size={18} />会社名・銘柄コードで追加</button>}
    </Card>
    {codes.length < 2 && suggestions.length > 0 && <Card title={watched.length ? "ウォッチから追加" : "ランキングから追加"} icon={watched.length ? "star" : "podium"}>
      {suggestions.slice(0, 8).map(r => (
        <button key={r.code} className="compare-add" onClick={() => toggle(r.code)} aria-label={r.code + "を比較に追加"}>
          <span className="stock-identity"><b>{r.name ?? r.code}</b><small>{r.code} · {r.sector33}</small></span>
          <RankBadge rank={r.rank} /><Icon name="plus" />
        </button>
      ))}
    </Card>}
    {selected.some(s => !s) ? <p className="note">データがない銘柄を外してください。</p>
      : codes.length >= 2 && <CompareData key={codes.join()} codes={codes} home={home} />}
    <SearchSheet open={search} onClose={() => setSearch(false)} onSelect={toggle} exclude={codes} watched={watched} />
  </>;
}

export default function Compare() {
  return <ExplorePage title="銘柄比較">{data => <Picker home={data} />}</ExplorePage>;
}
