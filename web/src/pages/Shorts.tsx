import { useState } from "react";
import { api, paths, useData } from "../data";
import { Card, ErrorBox, Icon, Loading, Seg } from "../components/ui";
import { mdDate, num, sharesShort, signed, slashDate } from "../format";
import { sortShorts, type ShortTab } from "../lists";
import { back, go } from "../router";
import { watchlist } from "../watch";

const COLS = "1fr 92px";

/**
 * 機関の空売り残高（発行済株式の0.5%以上の報告分）。このアプリがためた報告から、機関ごとの最新の報告を残高として足す。
 * 銘柄を押すと銘柄詳細に移り、機関ごとの内訳と推移が出る。
 */
export default function Shorts() {
  const { data, error, loading, reload } = useData(paths.shorts, api.shorts);
  const [tab, setTab] = useState<ShortTab>("top");
  const [limit, setLimit] = useState(50);
  const watched = new Set(watchlist());
  const d = data?.data ?? null;
  const rows = d ? sortShorts(d.rows, tab, watched) : [];
  const change = tab === "up" || tab === "down";

  return (
    <div>
      <div className="top-bar">
        <button className="icon-btn" onClick={back} aria-label="戻る"><Icon name="back" /></button>
        <h1>機関の空売り残高</h1>
        <span />
      </div>
      {loading && !data && <Loading />}
      {error && !data && <ErrorBox message={error} onRetry={reload} />}
      {data && !d && (
        <div className="card"><p className="note">空売り残高の記録がまだありません（大引け後の更新で、JPX に載っている報告を取り込みます）。</p></div>
      )}
      {d && (
        <div className={`stack ${loading ? "fade-stale" : ""}`}>
          <div className="card !p-3" data-guide="shorts-filter">
            <Seg value={tab} onChange={(v) => { setTab(v); setLimit(50); }}
              options={[
                { value: "top" as const, label: "多い順" },
                { value: "up" as const, label: "増えた" },
                { value: "down" as const, label: "減った" },
                { value: "watch" as const, label: "ウォッチ" },
              ]} />
            <div className="note mt-2 px-1">
              発行済株式の0.5%以上の報告分・{mdDate(d.calc_last)} 計算分まで・{mdDate(d.first)} 公表分からの記録 · 該当 {num(rows.length)} 銘柄
            </div>
            {change && (
              <div className="note mt-1 px-1">
                増減は、{mdDate(d.latest.date)} に公表された報告（計算日 {mdDate(d.latest.calc_from)}〜{mdDate(d.latest.calc_to)}）の、前回の報告からの差（ポイント）です。
              </div>
            )}
          </div>

          <Card guide="shorts-list">
            <div className="list-head" style={{ gridTemplateColumns: COLS }}>
              <span>銘柄名・{change ? "増減した機関" : "機関数"}</span><span className="text-right">{change ? "増減" : "合計"}</span>
            </div>
            {rows.slice(0, limit).map(([code, total, holders, chg, movers, nMovers, sh, shAp, shChg, shChgAp]) => {
              const r = data!.byCode.get(code);
              return (
                <button key={code} className="list-row" style={{ gridTemplateColumns: COLS }} onClick={() => go(`stock/${code}`)}>
                  <span className="list-name">
                    <b>{watched.has(code) && <span className="t-gold">★ </span>}{r?.name ?? code}</b>
                    <small className="list-sub wrap">
                      <span>{code} · {holders > 0 ? `${holders}社` : "残高のある機関なし"}</span>
                      {change && <span className="why-text">{movers.join("、")}{nMovers > movers.length ? ` ほか${nMovers - movers.length}社` : ""}</span>}
                    </small>
                  </span>
                  <span className="text-right leading-tight">
                    {change ? (
                      <>
                        <span className="block text-[15px] font-bold num">{signed(chg, 2)}<span className="text-[11px] t-2 font-semibold">pt</span></span>
                        {shChg != null && <span className="block text-[11.5px] t-accent num">{sharesShort(shChg, shChgAp, true)}</span>}
                        <span className="block text-[10.5px] t-3 num">合計 {num(total, 2)}%</span>
                      </>
                    ) : (
                      <>
                        <span className="block text-[15px] font-bold num">{num(total, 2)}<span className="text-[11px] t-2 font-semibold">%</span></span>
                        {sh != null && <span className="block text-[11.5px] t-accent num">{sharesShort(sh, shAp)}</span>}
                        {chg != null && <span className="block text-[10.5px] t-3 num">{mdDate(d.latest.date)} {signed(chg, 2)}pt</span>}
                      </>
                    )}
                  </span>
                </button>
              );
            })}
            {rows.length === 0 && (
              <p className="text-[13px] t-3 py-2">
                {tab === "watch"
                  ? watched.size ? "ウォッチリストの銘柄には、残高の報告がありません。" : "ウォッチリストに銘柄がありません（銘柄詳細の ☆ で追加できます）。"
                  : "該当する銘柄はありません。"}
              </p>
            )}
            {rows.length > limit && (
              <button className="btn-ghost w-full mt-2 text-[13px]" onClick={() => setLimit(limit + 50)}>さらに50件</button>
            )}
          </Card>

          <Card title="見かた">
            <ul className="space-y-2 text-[13px] leading-snug t-1">
              <li>・空売りをしている機関は、残高が発行済株式の0.5%以上になると、取引所を通じて報告します。ここに出るのは、その<b>報告があった分だけ</b>で、0.5%未満の空売りや個人の信用売りは入りません。</li>
              <li>・JPX の公表ファイルには、その日に届いた報告しか載りません。このアプリが報告を毎日ためて、機関ごとに最も新しい報告の割合を残高とみなし、銘柄ごとに足しています。0.5%未満に下がったという報告（終了の報告）が来た機関は外します。</li>
              <li>・押すと銘柄詳細に移り、機関ごとの内訳と、たまった分の推移が出ます。</li>
            </ul>
            <p className="note mt-3">
              記録は {slashDate(d.first)} 公表分から（{num(d.days)} 日分）。記録より前から変わっていない機関の残高は入らないので、記録を始めてしばらくは合計が少なめに出ます。
              このアプリの対象の株だけを並べ、ETF など {num(d.excluded)} 銘柄は除いています。出どころは JPX「空売りの残高に関する情報」。
            </p>
          </Card>
        </div>
      )}
    </div>
  );
}
