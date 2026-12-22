import { useState } from "react";
import { crossInfo, crossKind, crossLabels, periods, stockCross, type CrossResult } from "../crosses";
import { mdDate, num, signed } from "../format";
import type { CrossPeriod, CrossSide, StockDetail } from "../types";
import { Card, SESSION_LABEL } from "./ui";

export function Periods({ period, select, groups }: {
  period: CrossPeriod;
  select: (period: CrossPeriod) => void;
  groups?: Record<CrossPeriod, CrossResult[]>;
}) {
  return (
    <div className="cross-periods" role="group" aria-label="200日線と比較する移動平均線">
      {periods.map(n => (
        <button key={n} aria-pressed={period === n} onClick={() => select(n)}>
          {n}日{groups && <b>{num(groups[n].length)}<span className="sr-only">銘柄</span></b>}
        </button>
      ))}
    </div>
  );
}

/** 2本を同じ価格軸に描画。小グラフと詳細で、発生日までの同じ推移を表示する。 */
export function CrossPlot({ short, long, dates }: { short: number[]; long: number[]; dates?: string[] }) {
  const large = !!dates;
  const width = large ? 320 : 74;
  const height = large ? 125 : 40;
  const gap = large ? 9 : 4;
  const hi = Math.max(...short, ...long);
  const lo = Math.min(...short, ...long);
  const last = short.length - 1;
  const x = (i: number) => gap + (width - gap * 2) * i / last;
  const y = (v: number) => hi === lo ? height / 2 : gap + (height - gap * 2) * (hi - v) / (hi - lo);
  const points = (series: number[]) => series.map((v, i) => `${x(i)},${y(v)}`).join(" ");
  return (
    <span className={large ? "cross-plot" : "cross-spark"} aria-hidden="true">
      <svg viewBox={`0 0 ${width} ${height}`} fill="none" strokeLinecap="round" strokeLinejoin="round">
        {large && <>
          {[0, 1, 2, 3, 4].map(i => <path key={i} stroke="var(--grid)" strokeDasharray="3 4"
            d={`M${gap} ${gap + i * (height - gap * 2) / 4} H${x(last)}`} />)}
          <path stroke="var(--axis)" d={`M${x(last)} 0 V${height}`} />
        </>}
        <polyline stroke="var(--gold)" strokeWidth={large ? 2.4 : 1.9} points={points(long)} />
        <polyline stroke="var(--accent)" strokeWidth={large ? 2.8 : 2} points={points(short)} />
        <circle cx={x(last)} cy={y(short[last])} r={large ? 4 : 2.7} fill="var(--accent)" />
      </svg>
      {dates && <span className="cross-axis">
        <span>{mdDate(dates[0])}</span>
        {dates.length > 3 && <span>{mdDate(dates[Math.round(last / 2)])}</span>}
        <span>{mdDate(dates[last])}</span>
      </span>}
    </span>
  );
}

export function StockCross({ stock, initial, side }: { stock: StockDetail; initial: CrossPeriod; side?: CrossSide }) {
  const [period, setPeriod] = useState(initial);
  const [showMorning, setShowMorning] = useState(false);
  const { chart, session } = stock;
  if (!stock.cross_chart) return null;
  const selected = stockCross(stock, period, period === initial ? side : undefined);
  const hit = selected?.hit;
  const { name, move, icon, verb } = crossInfo[selected?.side ?? side ?? "dead"];
  const end = chart.dates.length - (hit?.age ?? 0);
  const finalShort = hit?.short ?? stock.cross_chart[period];
  const finalLong = hit?.long ?? stock.cross_chart[200];
  const morning = hit?.morning;
  // 前場と大引けは同じ営業日の値。切り替えたときは右端の1点だけを置き換える。
  const am = morning && showMorning;
  const short = am ? [...finalShort.slice(0, -1), morning[0]] : finalShort;
  const long = am ? [...finalLong.slice(0, -1), morning[1]] : finalLong;
  const dates = chart.dates.slice(end - short.length, end);
  const last = short.length - 1;
  const diff = last >= 1 ? finalShort[last] - finalLong[last] : null;
  const amDiff = morning ? morning[0] - morning[1] : null;
  const digits = [diff, amDiff]
    .some(v => v != null && v !== 0 && Math.abs(v) < 0.01) ? 4 : 2;
  // 平均を小数2桁に丸めると差額と食い違う場合は表の精度を上げる。
  const tableDigits = last >= 1 && [last - 1, last].some(i =>
    Math.round(short[i] * 100) - Math.round(long[i] * 100) !== Math.round((short[i] - long[i]) * 100)
  ) ? 4 : digits;
  const date = mdDate(dates[last]);
  const partial = session === "am" || session === "intraday";
  const kind = hit && crossKind(hit);
  const status = am ? (kind === "new" ? `前場は${move}なし` : `前場の${move}候補`)
    : kind === "resolved" ? `${move}解消` : hit ? `${name}${hit.provisional ? "候補" : ""}` : "交差なし";
  const time = morning ? (am ? "前場引け" : "大引け") : date;
  return (
    <Card className="cross-detail" title="200日線との比較" icon={icon}
      aside={hit && hit.age > 0 ? "直近5営業日の判定" : SESSION_LABEL[session ?? "close"]}>
      <Periods period={period} select={n => { setPeriod(n); setShowMorning(false); }} />
      {last < 1 ? <p className="note mt-3">判定には直近201営業日分の連続した株価が必要です。</p> : (
        <>
          <div className="cross-status" aria-live="polite">
            <b>{date} {status}</b>
            {morning && kind ? <span className="cross-badge" data-kind={kind}>{crossLabels[kind]}</span>
              : <span>200日線との差 {signed(diff, digits)}円</span>}
          </div>
          {morning && (
            <div className="cross-times" role="group" aria-label="200日線との差と表示時点">
              <button aria-pressed={!!am} onClick={() => setShowMorning(true)}>
                前場引け <b>{signed(amDiff, digits)}円</b>
              </button>
              <span aria-hidden="true">→</span>
              <button aria-pressed={!am} onClick={() => setShowMorning(false)}>
                大引け <b>{signed(diff, digits)}円</b>
              </button>
            </div>
          )}
          <CrossPlot short={short} long={long} dates={dates} />
          <table className="cross-table">
            <thead>
              <tr><th>移動平均（円）</th><th>{mdDate(dates[last - 1])}</th><th>{time}</th></tr>
            </thead>
            <tbody>
              <tr><th><i className="cross-short" />{period}日線</th><td>{num(short[last - 1], tableDigits)}</td><td>{num(short[last], tableDigits)}</td></tr>
              <tr><th><i className="cross-long" />200日線</th><td>{num(long[last - 1], tableDigits)}</td><td>{num(long[last], tableDigits)}</td></tr>
            </tbody>
          </table>
          {morning && <p className="note mt-2">上のボタンは{period}日線と200日線の差です。タップするとグラフと表の時点が切り替わります。</p>}
          {kind === "candidate" && <p className="note mt-2">{period}日線が200日線を{verb}っています。大引け後に再判定します。</p>}
          {kind === "unavailable" && <p className="note mt-2">前場データがないため、{date}の大引けでの{move}を表示しています。</p>}
          {!hit && partial && <p className="note mt-3">当日分は途中経過です。</p>}
        </>
      )}
    </Card>
  );
}
