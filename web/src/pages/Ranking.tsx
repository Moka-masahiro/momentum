import { useState } from "react";
import { api, paths, useData } from "../data";
import { Card, ErrorBox, Icon, Loading, Seg } from "../components/ui";
import { RankingRows } from "../components/StockRows";
import { num } from "../format";
import { back, go } from "../router";
import type { RankingResponse } from "../types";

const TURNOVER = [
  { value: "50000000", label: "5千万円〜" },
  { value: "100000000", label: "1億円〜" },
  { value: "1000000000", label: "10億円〜" },
  { value: "0", label: "制限なし" },
];

export default function Ranking() {
  const [segment, setSegment] = useState("");
  const [turnover, setTurnover] = useState("50000000");
  const [limit, setLimit] = useState(50);
  const key = paths.ranking(segment, Number(turnover), limit);
  const { data, error, loading, reload } = useData<RankingResponse>(key, () => api.ranking(segment, Number(turnover), limit));

  return (
    <div>
      <div className="top-bar">
        <button className="icon-btn" onClick={back} aria-label="戻る"><Icon name="back" /></button>
        <h1>モメンタム度ランキング</h1>
        <button className="icon-btn" onClick={() => go("screen")} aria-label="スクリーニング"><Icon name="filter" /></button>
      </div>
      <div className="stack">
        <Seg value={segment} onChange={(v) => { setSegment(v); setLimit(50); }}
          options={[{ value: "", label: "全市場" }, { value: "プライム", label: "プライム" }, { value: "スタンダード", label: "スタンダード" }, { value: "グロース", label: "グロース" }]} />
        <div>
          <div className="note mb-1 px-1">売買代金（20日平均）</div>
          <Seg value={turnover} onChange={(v) => { setTurnover(v); setLimit(50); }} options={TURNOVER} />
        </div>
        {loading && !data && <Loading />}
        {error && !data && <ErrorBox message={error} onRetry={reload} />}
        {data && (
          <Card className={loading ? "fade-stale" : ""} sub={`該当 ${num(data.count)}銘柄 · 終値100円以上 · ${data.as_of.replace(/-/g, "/")}`}>
            {!segment && turnover === "50000000" && data.items.some(r => r.prev_position != null) &&
              <p className="note mb-2">順位の矢印は前営業日からの変化です。</p>}
            <RankingRows rows={data.items} movement={!segment && turnover === "50000000"} />
            {data.items.length < data.count && limit < 500 && (
              <button className="btn-ghost w-full mt-2 text-[13px]" onClick={() => setLimit(Math.min(500, limit + 50))}>
                さらに50件
              </button>
            )}
            <p className="note mt-3">
              モメンタム度のスコアが高い順に表示します。同点の場合は元の合成z値の順です。稲妻の印は本日シグナルが出た銘柄です。
              「ニュース」「需給」などは、きょう目立って動いた銘柄に付けた理由の手がかりです（タップすると詳細の「値動きの理由」で根拠を確認できます）。
              上位ほど「今のトレンドが強い」銘柄ですが、これまでの検証では、上位がその後も市場平均を上回るとは言えません（検証画面）。
            </p>
          </Card>
        )}
      </div>
    </div>
  );
}
