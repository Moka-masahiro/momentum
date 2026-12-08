import { useState } from "react";
import { api, paths, useData } from "../data";
import { Card, ErrorBox, Icon, Loading, RankBadge } from "../components/ui";
import { mdDate, num, slashDate } from "../format";
import { FLAG_MARKS, HEAVY_MARKS, filterFlags } from "../lists";
import { back, go } from "../router";
import { watchlist } from "../watch";

const COLS = "1fr 40px";

/**
 * 規制・注意の対象（JPX「日々公表銘柄等信用取引残高」の印）。印ごとの件数のチップで絞り込む。
 * 前の申込日と比べて、新しく付いた印に「新規」を出す。「株」「喚」は件数が多いので、最初はウォッチの銘柄だけ。
 */
export default function Flags() {
  const { data, error, loading, reload } = useData(paths.flags, api.flags);
  const [mark, setMark] = useState("");
  const [newOnly, setNewOnly] = useState(false);
  const [heavyWatchOnly, setHeavyWatchOnly] = useState(true);
  const [limit, setLimit] = useState(80);
  const watched = new Set(watchlist());
  const f = data?.data ?? null;
  const items = f ? filterFlags(f.items, { mark, newOnly, heavyWatchOnly, watched }) : [];
  const heavyHidden = f && heavyWatchOnly
    ? filterFlags(f.items, { mark, newOnly, heavyWatchOnly: false, watched }).length - items.length : 0;
  const pick = (m: string) => { setMark(mark === m ? "" : m); setLimit(80); };

  return (
    <div>
      <div className="top-bar">
        <button className="icon-btn" onClick={back} aria-label="戻る"><Icon name="back" /></button>
        <h1>規制・注意の対象</h1>
        <span />
      </div>
      {loading && !data && <Loading />}
      {error && !data && <ErrorBox message={error} onRetry={reload} />}
      {data && !f && (
        <div className="card"><p className="note">この日は JPX の日々公表銘柄等のファイルを取得できなかったため、一覧を作れませんでした。</p></div>
      )}
      {f && (
        <div className={`stack ${loading ? "fade-stale" : ""}`}>
          <div className="card !p-3" data-guide="flags-filter">
            <div className="note mb-2 px-1">
              {slashDate(f.date)} 申込み分
              {f.prev_date ? `・新規は前の記録（${mdDate(f.prev_date)} 申込み分）と比べたもの` : ""}
            </div>
            <div className="flex flex-wrap gap-1.5">
              <button className={`chip ${mark === "" ? "chip-on" : ""}`} onClick={() => pick("")}>すべて {num(f.items.length)}</button>
              {FLAG_MARKS.map((m) => (
                <button key={m.mark} className={`chip ${mark === m.mark ? "chip-on" : ""}`} onClick={() => pick(m.mark)}>
                  {m.mark} {num(f.counts[m.mark] ?? 0)}
                  {f.prev_date && (f.new_counts[m.mark] ?? 0) > 0 && <span className="t-gold">（新規{f.new_counts[m.mark]}）</span>}
                </button>
              ))}
            </div>
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 mt-3">
              <label className="flex items-center gap-1.5 text-[13px] t-2">
                <input type="checkbox" checked={heavyWatchOnly} onChange={(e) => { setHeavyWatchOnly(e.target.checked); setLimit(80); }} />
                「株」「喚」はウォッチの銘柄だけ
              </label>
              {f.prev_date && (
                <label className="flex items-center gap-1.5 text-[13px] t-2">
                  <input type="checkbox" checked={newOnly} onChange={(e) => { setNewOnly(e.target.checked); setLimit(80); }} />
                  新規だけ
                </label>
              )}
            </div>
            <div className="note mt-2 px-1">
              該当 {num(items.length)} 銘柄
              {heavyHidden > 0 ? `（「株」「喚」だけの ${num(heavyHidden)} 銘柄はウォッチ外のため省略）` : ""}
            </div>
          </div>

          <Card guide="flags-list">
            <div className="list-head" style={{ gridTemplateColumns: COLS }}><span>銘柄名・印</span><span className="text-center">ランク</span></div>
            {items.slice(0, limit).map(([code, marks, fresh]) => {
              const r = data!.byCode.get(code);
              return (
                <button key={code} className="list-row" style={{ gridTemplateColumns: COLS }} onClick={() => go(`stock/${code}`)}>
                  <span className="list-name">
                    <b>{watched.has(code) && <span className="t-gold">★ </span>}{r?.name ?? code}</b>
                    <small className="list-sub wrap">
                      <span>{code}</span>
                      {[...marks].map((m) => (
                        <span key={m} className={`why ${fresh.includes(m) ? "why-new" : "why-unknown"}`}>
                          {m}{fresh.includes(m) ? " 新規" : ""}
                        </span>
                      ))}
                    </small>
                  </span>
                  <span className="text-center"><RankBadge rank={r?.rank ?? null} /></span>
                </button>
              );
            })}
            {items.length === 0 && (
              <p className="text-[13px] t-3 py-2">
                {heavyHidden > 0 ? "ウォッチリストの銘柄には該当がありません。上のチェックを外すと、すべて出ます。" : "該当する銘柄はありません。"}
              </p>
            )}
            {items.length > limit && (
              <button className="btn-ghost w-full mt-2 text-[13px]" onClick={() => setLimit(limit + 80)}>さらに80件</button>
            )}
          </Card>

          <Card title="印の意味">
            <ul className="space-y-1.5 text-[13px] leading-snug t-1">
              {FLAG_MARKS.map((m) => (
                <li key={m.mark}><b>{m.mark}</b>（{m.label}）… {m.desc}</li>
              ))}
            </ul>
            <p className="note mt-3">
              出どころは JPX「日々公表銘柄等信用取引残高」（{HEAVY_MARKS.split("").join("・")} は日本証券金融の措置を JPX のファイルに載せたもの）。
              申込日の次の営業日に公表されます。このアプリの対象の株だけを並べ、ETF・REIT など {num(f.excluded)} 件は除いています。
            </p>
            <p className="note mt-2">
              {f.prev_date
                ? `「新規」は、前の記録（${mdDate(f.prev_date)} 申込み分）には無かった印です。前の記録にあってこの日に無くなった銘柄は ${num(f.gone)} 件。`
                : "前の日の記録がまだ無いので、「新規」は出ません（JPX には最新の1日分しか載らないため、大引け後の更新で1日ずつ残していて、2日目から出ます）。"}
              {f.prev_date && f.days > 0 ? ` 記録は ${mdDate(f.first)} 申込み分から。大引け後の更新が成功しなかった日は抜け、その場合は残っている前の日と比べます。` : ""}
            </p>
          </Card>
        </div>
      )}
    </div>
  );
}
