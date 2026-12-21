import { useId, useState } from "react";
import { mdDate, num, slashDate } from "../format";
import type { Series } from "../types";

// 日足の本数は詳細チャートに合わせる。取引のない日は描画対象から外す。
const periods = [[20, "1か月"], [63, "3か月"], [126, "6か月"], [250, "1年"]] as const;

export default function PriceTrend({ series, label, digits = 0 }: { series: Series; label: string; digits?: number }) {
  const gradient = useId();
  const [days, setDays] = useState(63);
  const [cursor, setCursor] = useState<number | null>(null);
  const all = series.dates.flatMap((date, i) => {
    const value = series.values[i];
    return value == null ? [] : [{ date, value }];
  });
  if (all.length < 2) return null;

  // 上場直後などで履歴が短い場合、同じグラフになる期間はまとめて「全期間」とする。
  const choices = periods.filter((_, i) => !i || periods[i - 1][0] < all.length);
  const selected = Math.min(days, choices[choices.length - 1][0]);
  const points = all.slice(-selected);

  const values = points.map(p => p.value);
  const min = Math.min(...values);
  const max = Math.max(...values);
  const pad = (max - min) * 0.1 || 1;
  const lo = min - pad;
  const hi = max + pad;
  const last = points.length - 1;
  const index = Math.min(cursor ?? last, last);
  const x = (i: number) => i / last * 100;
  const y = (v: number) => (hi - v) / (hi - lo) * 100;
  const d = points.map(({ value }, i) => `${i ? "L" : "M"}${x(i).toFixed(2)} ${y(value).toFixed(2)}`).join("");
  const ticks = Array.from({ length: Math.min(4, points.length) }, (_, i) => Math.round(i * last / Math.min(3, last)));
  const date = slashDate(points[index].date);
  const value = num(points[index].value, digits);

  return (
    <div className="price-trend num">
      <div className="trend-plot">
        {[0, 0.5, 1].map(f => (
          <div key={f} className="trend-grid" style={{ top: f * 100 + "%" }}>
            <span>{num(hi - f * (hi - lo), max - min < 5 ? digits : 0)}</span>
          </div>
        ))}
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          <defs>
            <linearGradient id={gradient} x1="0" y1="0" x2="0" y2="1">
              <stop stopColor="currentColor" stopOpacity="0.35" />
              <stop offset="1" stopColor="currentColor" stopOpacity="0.01" />
            </linearGradient>
          </defs>
          <path d={d + "V100H0Z"} fill={`url(#${gradient})`} />
          <path d={d} stroke="currentColor" vectorEffect="non-scaling-stroke" strokeWidth="2.2" strokeLinejoin="round" fill="none" />
        </svg>
        <div className="trend-dot" style={{ left: x(index) + "%", top: y(points[index].value) + "%" }} />
        {cursor != null && (
          <div className="trend-cursor" style={{ left: x(index) + "%" }}>
            <span style={{ transform: `translateX(-${x(index)}%)` }}>{date}　{value}</span>
          </div>
        )}
        <input type="range" min={0} max={last} value={index} aria-label={label + "の推移"} aria-valuetext={date + " " + value}
          onChange={e => {
            e.currentTarget.focus({ preventScroll: true });
            setCursor(e.currentTarget.valueAsNumber);
          }}
          onBlur={() => setCursor(null)} />
        <div className="trend-dates" aria-hidden="true">
          {ticks.map(i => (
            <span key={i} style={{ left: x(i) + "%" }}>{mdDate(points[i].date)}</span>
          ))}
        </div>
      </div>
      {choices.length > 1 && (
        <div className="trend-period" role="group" aria-label="チャートの期間">
          {choices.map(([n, text]) => (
            <button key={n} aria-pressed={selected === n} onClick={() => { setDays(n); setCursor(null); }}>
              {all.length < n ? "全期間" : text}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
