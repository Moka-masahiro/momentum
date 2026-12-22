import { useState } from "react";
import { TodayCard } from "./Highlights";
import { api, paths, useData } from "../data";
import { Card, Delta, DiscChip, ErrorBox, Icon, Loading, RankBadge, Disclaimer, SessionBadge, SessionNote, THEME_WINDOW, ThemeBadges, ThemeChip, WHY_LABEL, WhyNote } from "../components/ui";
import { Brand } from "../components/Navigation";
import PriceTrend from "../components/PriceTrend";
import { RankingRows, WatchRows } from "../components/StockRows";
import Spark from "../components/Spark";
import { PerCard, ShortSellingCard, TemperatureCard, VixCard } from "../components/Gauges";
import { FLAG_MARKS } from "../lists";
import { mdDate, mdTime, num, pct, slashDate } from "../format";
import { flag, go, setFlag } from "../router";
import type { Home as HomeData, StockRow, Why } from "../types";

export default function Home({ onGuide }: { onGuide: () => void }) {
  const { data, error, loading, reload } = useData<HomeData>(paths.home, api.home);
  const [welcome, setWelcome] = useState(() => !flag("m_welcome_done"));

  const closeWelcome = () => {
    setFlag("m_welcome_done");
    setWelcome(false);
  };

  return (
    <div>
      <header className="home-header">
        <h1><Brand /><span className="dashboard-title">マーケット概況</span></h1>
        <div className="home-date num">
          <Icon name="calendar" size={16} />
          <time dateTime={data?.as_of} aria-label={data && `データ日付 ${slashDate(data.as_of)}`}>{data ? slashDate(data.as_of) : "—"}</time>
        </div>
        <button className="icon-btn" onClick={() => go("settings")} aria-label="設定・情報"><Icon name="gear" /></button>
      </header>
      <SessionNote session={data?.session} className="mb-2 px-1" />
      {data && <StaleNotice data={data} />}
      {welcome && (
        <div className="welcome">
          <button onClick={() => { closeWelcome(); onGuide(); }}>
            <Icon name="guide" />使い方ガイドを見る<Icon name="chev" size={15} />
          </button>
          <button onClick={closeWelcome} aria-label="案内を閉じる"><Icon name="close" size={17} /></button>
        </div>
      )}
      {loading && !data && <Loading label="全銘柄の指標を読み込み中…" slow />}
      {error && !data && <ErrorBox message={error} onRetry={reload} />}
      {data && (
        <>
          <div className={`home-grid ${loading ? "fade-stale" : ""}`}>
            <div className="home-column">
              <MarketCard data={data} />
              <TemperatureCard t={data.temperature} session={data.session} />
              <PerCard data={data} />
              <ShortSellingCard s={data.short_selling} />
              <VixCard v={data.vix} />
              <MarginCard m={data.margin} />
              <ListsCard data={data} />
            </div>
            <div className="home-column">
              <TodayCard data={data} />
              {data.watchlist.length > 0 && <WatchCard rows={data.watchlist} />}
              <RankingCard rows={data.ranking} universe={data.universe} />
              <MoversCard data={data} />
              <ThemesCard themes={data.themes} />
              <UpcomingCard data={data} />
              <SignalCard data={data} />
              {data.watchlist.length === 0 && <WatchCard rows={data.watchlist} />}
              <Card icon="flask" title="この数字は当たる？" link="検証を見る" onLink={() => go("verify")} guide="verify-home">
                <p className="prose !text-[13px]">
                  モメンタム度やシグナルが、その後に市場平均を上回ったかを毎日検証しています。
                  <VerifyLine v={data.verify_summary} />
                </p>
              </Card>
            </div>
          </div>
          <Disclaimer />
        </>
      )}
    </div>
  );
}

/** 予定の時刻を1時間過ぎても新しいデータが届いていなければ知らせる（更新の失敗に気づけるように） */
function StaleNotice({ data }: { data: HomeData }) {
  if (!data.next_update) return null;
  const due = Date.parse(`${data.next_update.replace(" ", "T")}:00+09:00`);
  if (!(Date.now() > due + 60 * 60 * 1000)) return null;
  return (
    <p className="note t-warn mb-2 px-1" role="status">
      予定していた更新（{mdTime(data.next_update)} ごろ）がまだ届いていません。表示しているのは {slashDate(data.as_of)} のデータです。
      電波のある場所で開き直しても変わらなければ、更新が失敗している可能性があります。
    </p>
  );
}

function VerifyLine({ v }: { v: HomeData["verify_summary"] | undefined }) {
  if (!v) return null; // 古いデータには要約が無い
  const period = v.from ? `（${slashDate(v.from)}〜${slashDate(v.to)}、${num(v.days)}営業日）` : "";
  if (v.metrics_significant === 0 && v.signals_significant === 0) {
    return <b>いまのところ、{v.metrics}つの指標も{v.signals}種類のシグナルも、統計的に有意な差はありません{period}。</b>;
  }
  return (
    <b>
      {v.metrics}つの指標のうち{v.metrics_significant}つ、{v.signals}種類のシグナルのうち{v.signals_significant}種類に、
      一部の期間で有意な差がありました{period}。
    </b>
  );
}

function MarketCard({ data }: { data: HomeData }) {
  const { nikkei, segments, breadth, breadth_spark } = data.market;
  // 推移は既存の地合いデータから。通信できない場合も、ホームの集計値はそのまま表示する。
  const { data: history } = useData(paths.market, api.market);
  const prices = history?.as_of === data.as_of && history.nikkei?.date === nikkei?.date && history.nikkei?.close === nikkei?.close
    ? history.nikkei?.close_series : undefined;
  const stats = [
    { label: "日経平均", score: nikkei?.score, rank: nikkei?.rank },
    ...["プライム", "グロース"].map(label => {
      const s = segments.find(segment => segment.name === label);
      return { label, score: s?.median, rank: s?.rank };
    }),
  ];
  return (
    <Card className="market-summary" guide="market">
      <div className="quote-title">
        <h2><span className="jp-flag" aria-hidden="true" />日経平均</h2>
        <SessionBadge session={data.session} />
        {(!data.session || data.session === "close") && <span className="session-close">大引け</span>}
        <button className="card-link" onClick={() => go("market")}>地合いを見る<Icon name="chev" size={16} /></button>
      </div>
      <div className="quote-price num">
        <strong>{num(nikkei?.close, 2)}</strong>
        <span className="quote-change"><span>前日比</span><Delta v={nikkei?.change_pct} digits={2} /></span>
      </div>
      {nikkei && nikkei.date !== data.as_of && <p className="note t-warn">日経平均は {slashDate(nikkei.date)} 時点</p>}
      {prices && <PriceTrend series={prices} label="日経平均" />}
      <div className="market-stats">
        <h3>モメンタム度</h3>
        <span className="note">市場別は中央値</span>
        <dl>
          {stats.map(({ label, score, rank }) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd className="num">{num(score)}<RankBadge rank={rank} /></dd>
            </div>
          ))}
        </dl>
      </div>
      <div className="breadth">
        <div>
          <div>ランクB以上 <b className="num">{num(breadth.b_plus, 1)}%</b></div>
          {breadth.b_plus_percentile != null && <p className="note">記録のある日の {num(breadth.b_plus_percentile)}% より高い</p>}
        </div>
        <div>
          <Spark series={breadth_spark} domain={[0, 100]} height={29} width={100} />
          <p className="note text-right">直近60日</p>
        </div>
      </div>
    </Card>
  );
}

/** そろって上げているテーマ。売買代金も膨らんでいるテーマがあれば、最初の1文で名前を挙げる */
function ThemesCard({ themes }: { themes: HomeData["themes"] }) {
  if (themes === undefined) return null; // テーマの無い古いデータ
  const flow = (themes ?? []).filter((t) => t.flow);
  return (
    <Card icon="tag" title="上げているテーマ" link="一覧を見る" onLink={() => go("themes")} guide="themes-home"
      sub="そろって市場より上げているテーマ。売買代金も大きく膨らんでいれば「資金集中？」">
      {themes === null ? (
        <p className="note">この日はテーマを作れませんでした。</p>
      ) : themes.length === 0 ? (
        <p className="note">いま、そろって上げているテーマはありません。</p>
      ) : (
        <>
          {flow.length > 0 && (
            <p className="text-[13.5px] font-semibold leading-snug mb-1">
              {flow.map((t) => `「${t.name}」`).join("")}に資金が集まっているかもしれません。
            </p>
          )}
          {themes.slice(0, 4).map((t) => {
            const w = THEME_WINDOW[t.state];
            return (
              <button key={t.name} className="list-row" style={{ gridTemplateColumns: "1fr auto" }} onClick={() => go(`themes/${encodeURIComponent(t.name)}`)}>
                <span className="list-name">
                  <b>{t.name}</b>
                  <small className="list-sub wrap">
                    <ThemeBadges state={t.state} flow={t.flow} />
                    <span>{t.n}銘柄の{num(t.up)}%が市場を上回る · 売買代金 {num(t.tr, t.tr != null && t.tr < 10 ? 1 : 0)}倍</span>
                  </small>
                  <span className="list-title">{t.lead.filter(Boolean).join("、")} ほか</span>
                </span>
                <span className="text-right leading-tight">
                  <span className="block text-[15px] font-bold"><Delta v={t.rel[w]} /></span>
                  <span className="block text-[10.5px] t-3">{w}日・市場比</span>
                </span>
              </button>
            );
          })}
          <p className="note mt-2">
            テーマと銘柄の対応は手作りの表で、網羅ではありません。数字は流動性のある銘柄の中央値で、売買代金は普段（前250営業日の中央値）の何倍か。
          </p>
        </>
      )}
    </Card>
  );
}

const MOVER_ORDER: Why[] = ["news", "supply", "unknown", "market"];

function MoversCard({ data }: { data: HomeData }) {
  const st = data.reasons;
  if (st === undefined) return null; // 値動きの理由の無い古いデータ
  const rows = data.movers;
  const top = rows.filter((r) => r.why !== "market").slice(0, 5);
  const am = data.session === "am";
  return (
    <Card icon="pulse" title={am ? "前場で目立って動いた銘柄" : "きょう目立って動いた銘柄"} link="一覧を見る" onLink={() => go("movers")} guide="movers"
      sub={am
        ? "業種平均との差が普段の3倍以上、または前場だけで出来高が1日平均の1.5倍以上だった銘柄（流動性あり）と、その理由の手がかり"
        : "業種平均との差か出来高が、普段の3倍以上だった銘柄（流動性あり）と、その理由の手がかり"}>
      {st === null ? (
        <p className="note">この日は値動きの理由を作れませんでした（材料の取得か計算に失敗）。</p>
      ) : (
        <>
          <div className="flex flex-wrap gap-1.5">
            {MOVER_ORDER.map((k) => (
              <button key={k} className={`why why-${k} !text-[12px] !py-1.5 !px-2`} onClick={() => go("movers")}>
                {WHY_LABEL[k]} {rows.filter((r) => r.why === k).length}
              </button>
            ))}
          </div>
          {!st.disclosures.ok && (
            <p className="note t-warn mt-2">開示を取得できなかったため、ニュースかどうかの判定をしていません。</p>
          )}
          <div className="mt-2">
            {top.map((r) => (
              <button key={r.code} className="list-row" style={{ gridTemplateColumns: "1fr auto" }} onClick={() => go(`stock/${r.code}`)}>
                <span className="list-name">
                  <b>{r.name}</b>
                  <small className="list-sub"><ThemeChip row={r} /><WhyNote row={r} /></small>
                </span>
                <span className="text-right text-[13px] font-semibold"><Delta v={r.chg1} /></span>
              </button>
            ))}
            {top.length === 0 && <p className="note mt-1">業種の動きと違う目立った値動きはありませんでした。</p>}
          </div>
          <p className="note mt-2">ニュースは会社の適時開示だけで、新聞報道は含みません。材料不明は、開示も需給の手がかりも無かったものです。</p>
        </>
      )}
    </Card>
  );
}

function UpcomingCard({ data }: { data: HomeData }) {
  const rows = data.upcoming;
  if (rows === undefined) return null; // これからの材料の無い古いデータ
  const am = data.session === "am";
  const liquid = rows.filter((r) => r.liquid);
  const counts = new Map<string, number>();
  for (const r of liquid) counts.set(r.disc!, (counts.get(r.disc!) ?? 0) + 1);
  const fresh = liquid.filter((r) => r.disc_new).length;
  const st = data.reasons?.disclosures;
  const ok = st?.ok;
  return (
    <Card icon="doc" title={am ? "後場の材料" : "次の取引日の材料"} link="一覧を見る" onLink={() => go("disclosures")} guide="disclosures-home"
      sub={`${am ? "前場の引け（11:30）" : "大引け（15:30）"}より後に出た会社の開示（定例を除く）。まだ株価には反映されていません`}>
      {ok === false && <p className="note t-warn mb-2">開示を取得できなかった日があります。</p>}
      <div className="flex flex-wrap gap-1.5">
        {fresh > 0 && (
          <button className="why why-new !text-[12px] !py-1.5 !px-2" onClick={() => go("disclosures/new")}>新着 {fresh}</button>
        )}
        {[...counts.entries()].sort((a, b) => b[1] - a[1]).slice(0, 6).map(([c, n]) => (
          <button key={c} className="why why-unknown !text-[12px] !py-1.5 !px-2" onClick={() => go("disclosures")}>{c} {n}</button>
        ))}
      </div>
      <div className="mt-2">
        {rows.slice(0, 5).map((r) => (
          <button key={r.code} className="list-row" style={{ gridTemplateColumns: "1fr 40px" }} onClick={() => go(`stock/${r.code}`)}>
            <span className="list-name">
              <b>{r.name}</b>
              <small className="list-sub">
                {r.disc_new ? (
                  <><span className="why why-new">新着</span><DiscChip category={r.disc_new} /><span className="why-text">{r.disc_new_text}</span></>
                ) : (
                  <><DiscChip category={r.disc} /><span className="why-text">{r.disc_text}</span></>
                )}
              </small>
            </span>
            <span className="text-center"><RankBadge rank={r.rank} /></span>
          </button>
        ))}
        {rows.length === 0 && <p className="note mt-1">{am ? "前場の引けより後" : "引け後"}の開示は、まだありません。</p>}
      </div>
      <p className="note mt-2">
        {st?.fetched ? `開示は ${mdTime(st.fetched)} に取得。` : ""}
        {rows.length > 0 ? `流動性のある ${num(liquid.length)} 銘柄（全体では ${num(rows.length)} 銘柄）。ウォッチリストの銘柄を先に、次に${st?.since ? "新着、" : ""}売買代金の大きい順。` : ""}
        {st?.since ? `新着は、株価を取得した ${mdTime(st.since)} より後に、開示だけ取り直して見つかったものです。` : ""}
      </p>
    </Card>
  );
}

function RankingCard({ rows, universe }: { rows: StockRow[]; universe: number }) {
  return (
    <Card icon="podium" title="モメンタム度ランキング" link="TOP 50" onLink={() => go("ranking")} guide="ranking"
      sub={`売買代金20日平均5,000万円以上の ${num(universe)} 銘柄から`}>
      <RankingRows rows={rows} />
    </Card>
  );
}

function SignalCard({ data }: { data: HomeData }) {
  const s = data.signals;
  return (
    <Card icon="bolt" title="シグナル" link="一覧を見る" onLink={() => go("signals")} guide="signals-home">
      <div className="flex items-baseline gap-2">
        <span className="t-2 text-[13px]">本日</span>
        <span className="text-[30px] font-extrabold t-accent leading-none">{num(s.total)}</span>
        <span className="t-2 text-[13px]">件（流動性あり {num(s.liquid)} 件）</span>
      </div>
      <div className="grid grid-cols-2 gap-2 mt-3">
        {s.by_type.map((t) => (
          <button key={t.key} className="tile pressable" onClick={() => go("signals")}>
            <div className="flex items-center justify-between">
              <span className={`text-[13px] font-semibold ${t.tone === "warn" ? "t-warn" : "t-1"}`}>{t.label}</span>
              <span className="text-[15px] font-bold num">{t.count}</span>
            </div>
            <div className="note !text-[10.5px] mt-0.5">
              20日後 市場比 <span className="t-2 num">{pct(t.excess20, 2)}</span> · 勝率 <span className="t-2 num">{num(t.win20)}%</span>
            </div>
          </button>
        ))}
      </div>
      <p className="note mt-2">
        「市場比」は同じ期間の全銘柄平均との差、「勝率」は市場平均に勝った割合（これまでの実績・流動性のある銘柄）。
        {data.verify_summary == null
          ? ""
          : data.verify_summary.signals_significant === 0
            ? "どのシグナルも、偶然と区別できる差はありません。"
            : `${data.verify_summary.signals_significant} 種類のシグナルに、偶然とは言いにくい差があります（検証画面）。`}
      </p>
    </Card>
  );
}

function MarginCard({ m }: { m: HomeData["margin"] }) {
  if (m === undefined) return null; // 制度信用倍率の無い古いデータ
  return (
    <Card icon="scale" title="制度信用倍率" link="一覧を見る" onLink={() => go("margin")} guide="margin-home"
      sub={m ? `制度信用の買い残 ÷ 売り残（${mdDate(m.date)} 申込み分）` : undefined}>
      {m === null ? (
        <p className="note">この日は JPX の信用残を取得できませんでした。</p>
      ) : (
        <div className="grid grid-cols-2 gap-2">
          <button className="tile pressable" onClick={() => go("margin")}>
            <div className="text-[12px] t-2">全銘柄の合計</div>
            <div className="text-[20px] font-bold num">{num(m.ratio, 2)}<span className="text-[13px] t-2 ml-0.5">倍</span></div>
            <div className="note !text-[11px]">前日 {num(m.ratio_prev, 2)}倍</div>
          </button>
          <button className="tile pressable" onClick={() => go("margin")}>
            <div className="text-[12px] t-2">売り長（1倍未満）</div>
            <div className="text-[20px] font-bold num">{num(m.short)}<span className="text-[13px] t-2 ml-0.5">銘柄</span></div>
            <div className="note !text-[11px]">倍率のある {num(m.rated)} 銘柄中</div>
          </button>
        </div>
      )}
    </Card>
  );
}

/**
 * 機関の空売り残高と規制・注意の対象の一覧への入口。どちらも JPX の需給の公表で、制度信用倍率の隣に置く。
 * ホームには件数だけを出し、中身は一覧のページで見る（ホームを長くしないため）
 */
function ListsCard({ data }: { data: HomeData }) {
  const p = data.short_positions;
  const f = data.flags;
  if (p === undefined && f === undefined) return null; // 一覧の無い古いデータ
  const fresh = f ? Object.values(f.new_counts).reduce((a, b) => a + b, 0) : 0;
  return (
    <Card icon="doc" title="空売り残高・規制の一覧" guide="lists-home">
      <div className="grid grid-cols-2 gap-2">
        <button className="tile pressable text-left" onClick={() => go("shorts")}>
          <div className="text-[12px] t-2">機関の空売り残高</div>
          {p ? (
            <>
              <div className="text-[20px] font-bold num">{num(p.stocks)}<span className="text-[13px] t-2 ml-0.5">銘柄</span></div>
              <div className="note !text-[11px]">{mdDate(p.calc_last)} 計算分まで・{mdDate(p.first)} からの記録</div>
            </>
          ) : (
            <div className="note !text-[11px] mt-1">記録がまだありません</div>
          )}
        </button>
        <button className="tile pressable text-left" onClick={() => go("flags")}>
          <div className="text-[12px] t-2">規制・注意の対象</div>
          {f ? (
            <>
              <div className="text-[12.5px] font-semibold num leading-snug mt-0.5">
                {FLAG_MARKS.map((m) => `${m.mark}${f.counts[m.mark] ?? 0}`).join(" ")}
              </div>
              <div className="note !text-[11px]">
                {mdDate(f.date)} 申込み分{f.prev_date ? `・新規 ${num(fresh)}` : ""}
              </div>
            </>
          ) : (
            <div className="note !text-[11px] mt-1">この日は取得できませんでした</div>
          )}
        </button>
      </div>
    </Card>
  );
}

function WatchCard({ rows }: { rows: StockRow[] }) {
  const [expanded, setExpanded] = useState(false);
  return (
    <Card icon="star" title="ウォッチリスト" link={`登録 ${rows.length} 件`} onLink={() => go("watchlist")} guide="watch"
      className={rows.length ? "has-watch" : ""}>
      {rows.length === 0
        ? <p className="note">銘柄詳細の ☆ で追加できます。登録はこの端末に保存されます。</p>
        : <WatchRows rows={expanded ? rows : rows.slice(0, 3)} compact />}
      {rows.length > 3 && (
        <button className="expand-watch" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
          {expanded ? "折りたたむ" : `残り${rows.length - 3}件を表示`}<Icon name="chev" size={15} />
        </button>
      )}
    </Card>
  );
}
