/**
 * ホームのカード: 相場の温度（騰落レシオ・25日線からの乖離率）・東証全体の空売り比率・
 * 日経平均の PER 14〜16倍の水準・VIX の3つの状態。
 * どれも状態の事実だけを出す（良い悪いの判定・予想・推奨は出さない）。
 */
import { useEffect, useState, type FormEvent } from "react";
import { Card } from "./ui";
import Spark from "./Spark";
import { histSpan, mdDate, num, signed, slashDate } from "../format";
import { STALE_DAYS, daysSince, loadEps, manualSelected, onEpsChange, parseEps, parseEpsRow, perLevels, perSteps, saveEps, setManualSelected, todayJst, type Eps } from "../eps";
import { BAND_LABEL, dayText, isShortSpan, positionSentence, shareText, spanOfDays } from "../temperature";
import type { Home as HomeData, ShortSelling, TempEpisode, TempPosition, VixCross, VixStates } from "../types";

/* ---------- 相場の温度（騰落レシオ・25日線からの乖離率） ---------- */

export function TemperatureCard({ t, session }: { t: HomeData["temperature"]; session: HomeData["session"] }) {
  if (t === undefined) return null; // 相場の温度の無い古いデータ
  const am = session === "am";
  return (
    <Card icon="pulse" title="相場の温度" guide="temperature-home"
      sub="東証プライムの騰落レシオ（25日）と、日経平均の25日線からの乖離率">
      {!t ? (
        <p className="note">この日は相場の温度を計算できませんでした。</p>
      ) : (
        <>
          {t.adr && <AdrTile a={t.adr} am={am} />}
          {t.dev && <DevTile d={t.dev} am={am} />}
          {am && <p className="note mt-2">前場の引け後の更新なので、当日の値は前場の終値までで計算した途中の値です。</p>}
        </>
      )}
    </Card>
  );
}

function AdrTile({ a, am }: { a: NonNullable<NonNullable<HomeData["temperature"]>["adr"]>; am: boolean }) {
  return (
    <div className="tile">
      <div className="flex items-end justify-between gap-3">
        <div>
          <div className="text-[12px] t-2">騰落レシオ（25日）</div>
          <div className="text-[28px] font-extrabold leading-none num mt-0.5">
            {num(a.value, 1)}<span className="text-[14px] t-2 ml-0.5">%</span>
          </div>
          {a.pos && <BandPill p={a.pos} />}
          <div className="note !text-[11.5px] mt-1">
            {mdDate(a.prev_date)} の {num(a.prev, 1)}% から <span className="t-1 num">{signed(a.change, 1)}</span> ポイント
          </div>
        </div>
        <div className="text-right">
          <Spark series={a.series} width={120} height={40} color="var(--accent)" refLine={100} />
          <div className="note !text-[10px]">直近60日・点線は100%</div>
        </div>
      </div>
      {a.pos ? (
        <TempPositionBlock p={a.pos} f={(v) => `${num(v, 1)}%`} year={Number(a.date.slice(0, 4))}
          conv={`一般に「${num(a.pos.conv_hi, 0)}%以上で買われすぎ」「${num(a.pos.conv_lo, 0)}%以下で売られすぎ」と言われます。この期間では、${num(a.pos.conv_hi, 0)}%以上は ${shareText(a.pos.conv_hi_share)}、${num(a.pos.conv_lo, 0)}%以下は ${shareText(a.pos.conv_lo_share)} の日でした（このアプリの判定ではありません）。`} />
      ) : (
        <TempRangeLine label="過去2年の範囲" lo={a.min} hi={a.max} v={a.value} unit="%" from={a.from} days={a.days} digits={1} />
      )}
      <div className="note !text-[11px] mt-1">
        {mdDate(a.date)} の{am ? "前場の終値まで（途中の値）" : "終値時点"}。25日間の値上がり {num(a.up)}・値下がり {num(a.down)}（銘柄数の合計。前日と同じ値は数えない）。
        対象はプライムの {num(a.stocks)} 銘柄です。
      </div>
    </div>
  );
}

function DevTile({ d, am }: { d: NonNullable<NonNullable<HomeData["temperature"]>["dev"]>; am: boolean }) {
  return (
    <div className="tile mt-2">
      <div className="flex items-end justify-between gap-3">
        <div>
          <div className="text-[12px] t-2">日経平均の25日線からの乖離率</div>
          <div className="text-[28px] font-extrabold leading-none num mt-0.5">
            {signed(d.value, 2)}<span className="text-[14px] t-2 ml-0.5">%</span>
          </div>
          {d.pos && <BandPill p={d.pos} />}
        </div>
        <div className="text-right text-[12px] leading-snug">
          <div><span className="t-2">{am ? "前場 " : "終値 "}</span><b className="num">{num(d.close, 2)}</b></div>
          <div><span className="t-2">25日線 </span><b className="num">{num(d.ma25, 2)}</b></div>
        </div>
      </div>
      {d.pos ? (
        <TempPositionBlock p={d.pos} f={(v) => `${signed(v, 1)}%`} year={Number(d.date.slice(0, 4))}
          conv={`一般に「±${num(d.pos.conv_hi, 0)}%前後」が行き過ぎの目安と言われます。この期間では、${signed(d.pos.conv_hi, 0)}%以上は ${shareText(d.pos.conv_hi_share)}、${signed(d.pos.conv_lo, 0)}%以下は ${shareText(d.pos.conv_lo_share)} の日でした（このアプリの判定ではありません）。`} />
      ) : (
        <TempRangeLine label="過去2年の範囲" lo={d.min} hi={d.max} v={d.value} unit="%" from={d.from} days={d.days} digits={1} signedValues />
      )}
      <div className="note !text-[11px] mt-1">
        {mdDate(d.date)} の{am ? "前場の値（途中の値）" : "終値時点"}。（終値 ÷ 25日単純移動平均 − 1）× 100{am ? "。当日は前場の値を終値の代わりに使っています" : ""}。
      </div>
    </div>
  );
}

/* 段の色: 低い側は青、高い側は赤（このアプリの下げ・上げの色に合わせた濃淡。良い悪いの意味は持たせない） */
const BAND_BG: Record<TempPosition["band"], string> = {
  bottom5: "rgba(110,168,255,0.75)", low: "rgba(110,168,255,0.35)", mid: "var(--grid)",
  high: "rgba(255,112,112,0.35)", top5: "rgba(255,112,112,0.75)",
};
const BAND_ORDER: [TempPosition["band"], number][] = [["bottom5", 5], ["low", 15], ["mid", 60], ["high", 15], ["top5", 5]];

function BandPill({ p }: { p: TempPosition }) {
  return (
    <div className="mt-1.5">
      <span className="inline-block text-[11.5px] font-semibold rounded-md px-2 py-0.5"
        style={{ background: BAND_BG[p.band], color: p.band === "bottom5" || p.band === "top5" ? "var(--bg)" : "var(--text-1)" }}>
        {BAND_LABEL[p.band]}
      </span>
    </div>
  );
}

/** 過去の中での位置: 5段の帯（幅は日数の割合）と今の位置、境目の値、一文、一般に言われる目安 */
function TempPositionBlock({ p, f, conv, year }: { p: TempPosition; f: (v: number) => string; conv: string; year: number }) {
  const x = Math.min(Math.max(p.rank, 0), 1) * 100;
  return (
    <div className="mt-2.5">
      <div className="relative pt-1" aria-hidden="true">
        <div className="flex h-2.5 rounded overflow-hidden">
          {BAND_ORDER.map(([b, w]) => <div key={b} style={{ width: `${w}%`, background: BAND_BG[b] }} />)}
        </div>
        <div className="absolute w-[3px] h-[18px] -ml-[1.5px] rounded-sm" style={{ left: `${x}%`, top: 0, background: "var(--text-1)" }} />
      </div>
      <div className="flex text-[10.5px] t-3 mt-1 num" aria-hidden="true">
        <span style={{ width: "5%" }} />
        <span className="text-right" style={{ width: "15%" }}>{f(p.q20)}</span>
        <span className="text-center" style={{ width: "60%" }}>ふつう</span>
        <span style={{ width: "15%" }}>{f(p.q80)}</span>
        <span style={{ width: "5%" }} />
      </div>
      <details className="temp-details">
        <summary>過去の水準と詳しい見方</summary>
        <p className="text-[12.5px] leading-relaxed t-1 mt-1.5">{positionSentence(p, f)}</p>
        <p className="note !text-[11px] mt-1">
          めったにない高さ（上位5%）は {f(p.q95)} 以上、めったにない低さ（下位5%）は {f(p.q05)} 以下。{conv}
          {isShortSpan(p.days) && `記録が約${Math.max(1, Math.round(p.days / 245))}年分だけなので、ここでの「ふつう」はこの期間の相場での話です。`}
        </p>
        {p.top5_recent && p.bottom5_recent && (
          <>
            <Extremes title={`直近の「めったにない高さ」（${f(p.q95)} 以上）`} color={BAND_BG.top5} peakLabel="最も高い日"
              items={p.top5_recent} f={f} year={year} />
            <Extremes title={`直近の「めったにない低さ」（${f(p.q05)} 以下）`} color={BAND_BG.bottom5} peakLabel="最も低い日"
              items={p.bottom5_recent} f={f} year={year} />
            <p className="note !text-[11px] mt-1">
              5営業日以内の切れ目はつなげて1回と数えています。日数は、その間に境目を超えていた日の数。
              {spanText0(p)}、めったにない高さは {num(p.top5_count ?? 0)} 回、低さは {num(p.bottom5_count ?? 0)} 回ありました。
            </p>
          </>
        )}
      </details>
    </div>
  );
}

function spanText0(p: TempPosition): string {
  const [y, m] = p.from.split("-").map(Number);
  return `${y}年${m}月から`;
}

/** めったにない高さ・低さだった直近の回（新しい順） */
function Extremes({ title, color, peakLabel, items, f, year }: {
  title: string; color: string; peakLabel: string; items: TempEpisode[]; f: (v: number) => string; year: number;
}) {
  return (
    <div className="mt-2.5">
      <div className="flex items-center gap-1.5 text-[12px] font-semibold t-1">
        <span className="inline-block w-2 h-2 rounded-sm" style={{ background: color }} />{title}
      </div>
      {items.length === 0 ? (
        <p className="note !text-[11px] mt-1">この期間にはありません。</p>
      ) : (
        <table className="tbl tbl-wrap mt-0.5">
          <tbody>
            {items.map((e, i) => (
              <tr key={e.start}>
                <td>
                  {spanOfDays(e.start, e.end, year)}
                  <span className="t-3 text-[11px] ml-1 whitespace-nowrap">{e.days}日{e.ongoing ? "・今も続いている" : ""}</span>
                </td>
                <td className="t-3 text-[11px]">{i === 0 ? `${peakLabel} ` : ""}{dayText(e.peak_date, year)}</td>
                <td className="num">{f(e.peak)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

/** 過去の範囲（最小〜最大）の帯と、いまの値の位置 */
function TempRangeLine({ label, lo, hi, v, unit, from, days, digits, signedValues = false }: {
  label: string; lo: number | null; hi: number | null; v: number | null; unit: string; from: string; days: number; digits: number; signedValues?: boolean;
}) {
  if (lo == null || hi == null || v == null) return null;
  const f = (x: number) => (signedValues ? signed(x, digits) : num(x, digits));
  return (
    <div className="mt-2">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-[12px] t-2 whitespace-nowrap">{label}</span>
        <span className="text-[12.5px] font-semibold num whitespace-nowrap">{f(lo)}〜{f(hi)}{unit}</span>
      </div>
      <RangeStrip lo={lo} hi={hi} v={v} />
      <div className="note !text-[10.5px] text-right">{slashDate(from)} から {num(days)} 日の最小〜最大</div>
    </div>
  );
}

/* ---------- 空売り比率 ---------- */

export function ShortSellingCard({ s }: { s: HomeData["short_selling"] }) {
  if (s === undefined) return null; // 空売り比率の無い古いデータ
  return (
    <Card icon="trend" title="空売り比率（東証全体）" guide="short-home"
      sub="売買代金のうち空売り（価格規制あり＋なし）の割合。日経225銘柄だけでなく、東証全体の数字です">
      {s === null ? (
        <p className="note">空売り比率の記録がまだありません（JPX の公表は平日 16:30 ごろ。大引け後の更新で取り込みます）。</p>
      ) : (
        <ShortBody s={s} />
      )}
    </Card>
  );
}

function ShortBody({ s }: { s: ShortSelling }) {
  const lo = s.month_min;
  const hi = s.month_max;
  return (
    <>
      <div className="flex items-end justify-between gap-3">
        <div>
          <div className="note !text-[11px]">{mdDate(s.date)} の売買</div>
          <div className="text-[30px] font-extrabold leading-none num">
            {num(s.ratio, 1)}<span className="text-[15px] t-2 ml-0.5">%</span>
          </div>
          <div className="note !text-[12px] mt-1">
            {s.prev_date
              ? <>{mdDate(s.prev_date)} の {num(s.prev_ratio, 1)}% から <span className="t-1 num">{signed(s.change, 1)}</span> ポイント</>
              : "比べる前の日の記録はまだありません"}
          </div>
        </div>
        <div className="text-right">
          {s.series.values.length >= 2 && <Spark series={s.series} width={120} height={38} color="var(--accent)" />}
          <div className="note !text-[10px]">{histSpan(s.days, s.first)}</div>
        </div>
      </div>
      {lo != null && hi != null && s.year != null && (
        <div className="tile mt-3">
          <div className="flex items-baseline justify-between">
            <span className="text-[12px] t-2">{s.year}年の月ごとの比率</span>
            <span className="text-[13px] font-semibold num">{num(lo, 1)}〜{num(hi, 1)}%</span>
          </div>
          <RangeStrip lo={lo} hi={hi} v={s.ratio} />
          <div className="note !text-[11px] mt-1">
            {s.ratio > hi ? `${mdDate(s.date)} の比率は、${s.year}年のどの月の比率よりも高い値です。`
              : s.ratio < lo ? `${mdDate(s.date)} の比率は、${s.year}年のどの月の比率よりも低い値です。`
                : `${mdDate(s.date)} の比率は、${s.year}年の月ごとの比率の範囲の中です。`}
            月の比率はその月の合計から計算したもので、1日ごとの値より振れが小さくなります。
          </div>
          <details className="mt-1">
            <summary className="note !text-[11.5px] cursor-pointer">月ごとの比率を見る</summary>
            <div className="grid grid-cols-4 gap-x-2 gap-y-0.5 mt-1">
              {s.months.map((m) => (
                <div key={m.month} className="text-[12px] flex justify-between">
                  <span className="t-3">{Number(m.month.slice(5))}月</span>
                  <span className="num">{num(m.ratio, 1)}</span>
                </div>
              ))}
            </div>
          </details>
        </div>
      )}
      <p className="note mt-2">出どころは JPX「空売り集計」（市場全体）。公表は平日 16:30 ごろで、大引け後の更新で1日ずつ残しています。</p>
    </>
  );
}

/** 月ごとの比率の範囲（帯）と、最新日の比率（点）。範囲の外なら、点は帯の外に出る */
function RangeStrip({ lo, hi, v }: { lo: number; hi: number; v: number }) {
  const min = Math.min(lo, v);
  const max = Math.max(hi, v);
  const pad = (max - min) * 0.08 || 1;
  const x = (t: number) => ((t - (min - pad)) / (max - min + 2 * pad)) * 100;
  return (
    <div className="relative h-5 mt-1.5" aria-hidden="true">
      <div className="absolute top-2 h-1 left-0 right-0 rounded" style={{ background: "var(--grid)" }} />
      <div className="absolute top-1.5 h-2 rounded" style={{ left: `${x(lo)}%`, width: `${x(hi) - x(lo)}%`, background: "rgba(79,200,238,0.35)" }} />
      <div className="absolute top-0.5 w-3 h-3 rounded-full -ml-1.5" style={{ left: `${x(v)}%`, top: 4, background: "var(--accent)", border: "2px solid var(--surface-1)" }} />
    </div>
  );
}

/* ---------- PER 14〜16倍の水準 ---------- */

function useEps() {
  const [eps, setEps] = useState(loadEps);
  useEffect(() => onEpsChange(() => setEps(loadEps())), []);
  return eps;
}

export function PerCard({ data }: { data: HomeData }) {
  const saved = useEps();
  const [manual, setManual] = useState(manualSelected);
  const [editing, setEditing] = useState(false);
  const nk = data.market.nikkei;
  const partial = nk?.date === data.as_of && (data.session === "am" || data.session === "intraday");
  const sessionLabel = partial ? (data.session === "am" ? "前場" : "取引中") : "終値";
  const auto = data.nikkei_eps;
  const usingAuto = !!auto && !(manual && saved);
  const eps = usingAuto ? auto : saved;
  const selectManual = (value: boolean) => {
    setManualSelected(value);
    setManual(value);
  };
  const levels = eps && nk?.close ? perLevels(nk.close, eps.value) : null;
  const age = eps ? daysSince(eps.date) : 0;
  const stale = age > STALE_DAYS;
  return (
    <Card icon="scale" title="日経平均の PER 14〜16倍の水準" guide="per-home"
      sub={auto ? undefined : "自動取得したEPSがないため、この端末の入力値を使います。"}>
      {!eps || editing ? (
        <EpsForm initial={saved} onDone={changed => {
          if (changed && auto) selectManual(true);
          setEditing(false);
        }} canCancel={!!eps} />
      ) : !levels ? (
        <p className="note">日経平均の値を取得できなかったため、計算できません。</p>
      ) : (
        <>
          <div className="eps-summary">
            <div className="flex items-center justify-between gap-2">
              <b className="text-[13px]">予想EPS</b>
              <span className="chip chip-up">{usingAuto ? auto.previous ? "前回値" : "自動" : eps.table ? "表から入力" : "手入力"}</span>
            </div>
            <div className="flex flex-wrap items-baseline gap-x-3 num">
              <b className="text-[27px]">{num(eps.value, 2)}<span className="t-2 text-sm ml-1">円</span></b>
              {usingAuto && auto.change != null && <span className="text-[13px] t-2">前日比 <b className={auto.change < 0 ? "t-down" : auto.change > 0 ? "t-up" : ""}>{signed(auto.change, 2)}円</b></span>}
            </div>
            <p className="text-[12px] t-2">{slashDate(eps.date)}{usingAuto || eps.table ? " 時点" : " に入力"}
              {usingAuto && <> · <a href="https://nikkeiyosoku.com/nikkeiper/" target="_blank" rel="noreferrer" className="underline">投資の森</a></>}
            </p>
            {usingAuto && auto.previous && <p className="note mt-1">最新の終値に対応するEPSを確認できなかったため、前回のEPSで計算しています。</p>}
            {stale && <p className="note t-warn mt-1">EPSの日付から {age} 日経過しています。最新の値をご確認ください。</p>}
          </div>
          <div className="flex items-end justify-between gap-3">
            <div>
              <div className="note !text-[11px]">いまの PER</div>
              <div className="text-[30px] font-extrabold leading-none num">
                {num(levels.per, 2)}<span className="text-[15px] t-2 ml-0.5">倍</span>
              </div>
            </div>
            <div className="text-right">
              <div className="note !text-[11px]">日経平均（{mdDate(nk!.date)} {sessionLabel}）</div>
              <div className="text-[17px] font-bold num">{num(nk!.close, 2)}</div>
            </div>
          </div>
          <PerBand position={levels.position} />
          <PerTable close={nk!.close!} eps={eps.value} per={levels.per} />
          <p className="text-[12.5px] t-2 mt-1.5">
            {levels.where === "below"
              ? `日経平均は14倍の水準より ${num(levels.low - nk!.close!, 0)} 円下にあります。`
              : levels.where === "above"
                ? `日経平均は16倍の水準より ${num(nk!.close! - levels.high, 0)} 円上にあります。`
                : `日経平均は14倍と16倍の間にあり、14倍の水準から ${num(nk!.close! - levels.low, 0)} 円、16倍の水準まで ${num(levels.high - nk!.close!, 0)} 円です。`}
          </p>
          <div className="flex flex-wrap gap-2 mt-3">
            {auto && saved && <button className="btn-ghost flex-1 !text-[13px]" onClick={() => selectManual(usingAuto)}>
              {usingAuto ? "保存値を使う" : "自動に戻す"}
            </button>}
            <button className="btn-ghost flex-1 !text-[13px]" onClick={() => setEditing(true)}>{usingAuto ? "手入力・貼り付け" : "入れ直す"}</button>
          </div>
          {partial && <p className="note mt-1.5">日経平均は{sessionLabel}の値です。{usingAuto && !auto.previous && "EPSは直近の確定終値で照合しています。"}</p>}
        </>
      )}
    </Card>
  );
}

/** 14倍から16倍まで 0.5倍刻みの日経平均の水準と、いまの値との差。いまの行を、いる位置に差し込む */
function PerTable({ close, eps, per }: { close: number; eps: number; per: number }) {
  const steps = perSteps(close, eps);
  const at = steps.filter((s) => s.level < close).length; // いまの行を差し込む位置（これより上は、いまより下にある水準）
  const now = (
    <tr key="now" style={{ background: "rgba(79,200,238,0.14)" }}>
      <td className="py-1.5 pl-1.5 font-bold t-accent">いま {num(per, 2)}倍</td>
      <td className="text-right font-bold num t-accent">{num(close, 0)}</td>
      <td className="text-right pr-1.5 t-3">—</td>
    </tr>
  );
  const rows = steps.map((s) => (
    <tr key={s.per} style={{ borderTop: "1px solid var(--grid)" }}>
      <td className="py-1.5 pl-1.5">{num(s.per, 1)}倍</td>
      <td className="text-right font-bold num">{num(s.level, 0)}</td>
      <td className="text-right pr-1.5 num t-2">{Math.abs(s.diff) < 0.5 ? "0" : signed(s.diff, 0)}</td>
    </tr>
  ));
  // EPS の端数で水準が数銭ずれても、表示上同じ行は「いま」にまとめる。
  const same = steps.findIndex(s => Math.round(s.level) === Math.round(close) && num(s.per, 2) === num(per, 2));
  if (same >= 0) rows.splice(same, 1, now);
  else rows.splice(at, 0, now);
  return (
    <table className="w-full mt-1 text-[13px]" aria-label="PER 0.5倍刻みの日経平均の水準">
      <thead>
        <tr className="t-3 text-[11px]">
          <th className="text-left font-normal pb-1 pl-1.5">PER</th>
          <th className="text-right font-normal pb-1">日経平均の水準</th>
          <th className="text-right font-normal pb-1 pr-1.5">いまとの差</th>
        </tr>
      </thead>
      <tbody>{rows}</tbody>
    </table>
  );
}

const BAND_PAD = 18; // 帯（14〜16倍）の左右の余白（%）。帯の外にいるときの点を置く場所

function PerBand({ position }: { position: number }) {
  // 帯の外は余白の中に寄せ、点の周りに破線を付けて、帯の外にあることを示す
  const PAD = BAND_PAD;
  const clamped = Math.max(-0.08, Math.min(1.08, position));
  const left = PAD + clamped * (100 - 2 * PAD);
  const outside = position < 0 || position > 1;
  return (
    <div className="relative h-7 mt-3" aria-hidden="true">
      <div className="absolute top-3 h-1 left-0 right-0 rounded" style={{ background: "var(--grid)" }} />
      <div className="absolute top-2 h-3 rounded" style={{ left: `${PAD}%`, right: `${PAD}%`, background: "rgba(232,199,111,0.32)", border: "1px solid rgba(232,199,111,0.55)" }} />
      <div className="absolute w-0.5 h-7 top-0" style={{ left: `${PAD}%`, background: "var(--gold)" }} />
      <div className="absolute w-0.5 h-7 top-0" style={{ left: `${100 - PAD}%`, background: "var(--gold)" }} />
      <div className="absolute top-1 w-4 h-4 rounded-full -ml-2" style={{ left: `${left}%`, background: "var(--accent)", border: "2px solid var(--surface-1)", outline: outside ? "2px dashed var(--accent)" : undefined, outlineOffset: 2 }} />
    </div>
  );
}

function EpsForm({ initial, onDone, canCancel }: { initial: Eps | null; onDone: (changed: boolean) => void; canCancel: boolean }) {
  const [text, setText] = useState(initial ? String(initial.value) : "");
  const [row, setRow] = useState<Eps | null>(initial?.table ? initial : null);
  const value = row?.value ?? parseEps(text);
  const bad = text.trim() !== "" && value == null;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (value == null) return;
    saveEps(row ?? { value, date: todayJst() });
    onDone(true);
  };
  return (
    <form onSubmit={submit}>
      {!canCancel && (
        <p className="text-[13px] t-1 mb-2">
          日経平均の予想 EPS を入力すると、いまの PER と、PER 14倍・16倍にあたる日経平均の水準を計算します。
        </p>
      )}
      <label className="block text-[12px] t-2" htmlFor="eps-input">予想 EPS（円）</label>
      <div className="flex gap-2 mt-1">
        <input
          id="eps-input"
          onPaste={event => {
            const raw = event.clipboardData.getData("text/plain");
            if (!/\d{1,2}[-/]\d{1,2}/.test(raw.normalize("NFKC"))) return;
            event.preventDefault();
            const match = parseEpsRow(raw);
            setRow(match);
            setText(match ? String(match.value) : raw);
          }}
          className="tile flex-1 min-w-0 text-[17px] t-1 outline-none num"
          inputMode="decimal"
          autoComplete="off"
          placeholder="例: 3912.15"
          value={text}
          onChange={e => { setText(e.target.value); setRow(null); }}
        />
        <button className="btn-primary !flex-none px-5" disabled={value == null}>保存</button>
        {canCancel && <button type="button" className="btn-ghost" onClick={() => onDone(false)}>やめる</button>}
      </div>
      {bad && <p role="alert" className="note t-warn mt-1">金額を入力するか、日付から始まる表の1行を貼り付けてください。</p>}
      {row && <p role="status" className="text-[13px] t-accent mt-2">{slashDate(row.date)} のEPS {num(row.value, 2)}円。日付と金額を確認して保存してください。</p>}
      <p className="note mt-2">
        <a href="https://nikkeiyosoku.com/nikkeiper/" rel="noreferrer" target="_blank" className="t-accent underline">投資の森</a>
        の「日経平均 PER・PBR」か、
        <a href="https://nikkei225jp.com/data/per.php" rel="noreferrer" target="_blank" className="t-accent underline">日本株225 PER PBR</a>
        の「加重平均」から1行を貼り付けると、EPSを読み取ります。保存先はこの端末だけです。
      </p>
    </form>
  );
}

/* ---------- VIX ---------- */

export function VixCard({ v }: { v: HomeData["vix"] }) {
  if (v === undefined) return null; // VIX の無い古いデータ
  return (
    <Card icon="pulse" title="VIX の状態（日足）" guide="vix-home"
      sub={v ? <>米国 {mdDate(v.date)} の確定した終値まで（VIX {num(v.close, 2)}）</> : undefined}>
      {v === null ? (
        <p className="note">この回は VIX（^VIX）を取得できませんでした。</p>
      ) : (
        <VixBody v={v} />
      )}
    </Card>
  );
}

function since(date: string | null, ago: number | null): string {
  if (!date) return "記録のある期間ずっと";
  if (ago === 0) return `${mdDate(date)} の足で切り替わり`;
  return `${mdDate(date)} から（${ago}取引日前）`;
}

function crossLabel(c: VixCross): string {
  return c.state === "golden" ? "ゴールデンクロス中" : "デッドクロス中";
}

function VixBody({ v }: { v: VixStates }) {
  const rows = [
    { name: "MACD", param: "12・26・9", state: crossLabel(v.macd), when: since(v.macd.since, v.macd.ago),
      detail: `MACD ${num(v.macd.a, 3)}・シグナル ${num(v.macd.b, 3)}（差 ${signed(v.macd.diff, 3)}）` },
    { name: "Vortex", param: "12", state: crossLabel(v.vortex), when: since(v.vortex.since, v.vortex.ago),
      detail: `VI+ ${num(v.vortex.a, 3)}・VI− ${num(v.vortex.b, 3)}（差 ${signed(v.vortex.diff, 3)}）` },
    { name: "パラボリック", param: "0.02・0.2", state: `パラボリックが20日線より${v.sar.state === "above" ? "上" : "下"}`,
      when: since(v.sar.since, v.sar.ago), detail: `SAR ${num(v.sar.sar, 2)}・20日線 ${num(v.sar.ma, 2)}` },
  ];
  return (
    <>
      <div className="grid gap-2">
        {rows.map((r) => (
          <div key={r.name} className="tile">
            <div className="flex items-baseline justify-between gap-2">
              <span className="text-[12px] t-2">{r.name} <span className="t-3">({r.param})</span></span>
              <span className="text-[11.5px] t-3 text-right">{r.when}</span>
            </div>
            <div className="text-[16px] font-bold mt-0.5">{r.state}</div>
            <div className="note !text-[11.5px] num">{r.detail}</div>
          </div>
        ))}
      </div>
      <p className="note mt-2">
        米国の取引時間中の値（その日の未確定の足）は使っていません。前日の足は、日本時間の朝 6:15 ごろ（米国の夏時間は 5:15 ごろ）に確定します。
      </p>
    </>
  );
}
