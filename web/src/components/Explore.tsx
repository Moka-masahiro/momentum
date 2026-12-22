import { CompareBar, CompareToggle } from "./Comparison";
import type { ReactNode } from "react";
import { api, paths, useData } from "../data";
import { num, slashDate, yen } from "../format";
import { back, go, useEntryState } from "../router";
import type { Home, StockRow } from "../types";
import { Delta, ErrorBox, Icon, Loading, RankBadge, SessionBadge } from "./ui";

export function ExplorePage({ title, children }: { title: string; children: (data: Home) => ReactNode }) {
  const { data, error, loading, reload } = useData<Home>(paths.home, api.home);
  return (
    <div className="explore">
      <div className="top-bar">
        <button className="icon-btn" onClick={back} aria-label="戻る"><Icon name="back" /></button>
        <h1>{title}</h1>
        <span />
      </div>
      {error && <ErrorBox message={error} onRetry={reload} />}
      {loading && !data && <Loading />}
      {data && (
        <>
          <div className="explore-date num">
            <Icon name="calendar" size={15} /><span>{slashDate(data.as_of)}</span>
            {data.session && data.session !== "close" ? <><SessionBadge session={data.session} />{data.session !== "flash" && "途中経過"}</> : "大引け"}
          </div>
          <div className="stack">{children(data)}</div>
        </>
      )}
    </div>
  );
}

export function Results({ rows, extra, listKey = "", empty = "該当する銘柄はありません。", change = "chg1" }: {
  rows: StockRow[];
  listKey?: string;
  extra?: (r: StockRow) => ReactNode;
  empty?: string;
  change?: "chg1" | "chg5" | "chg20" | "chg60";
}) {
  const [batch, setBatch] = useEntryState("batch", { listKey, limit: 30 });
  const limit = batch.listKey === listKey ? batch.limit : 30;
  if (!rows.length) return <p className="prose result-empty">{empty}</p>;
  return (
    <div className="result-list num">
      <CompareBar />
      {rows.slice(0, limit).map(r => (
        <div className="result-row" key={r.code}>
          <button className="result-main" onClick={() => go("stock/" + r.code)}>
            <span className="stock-identity">
              <b>{r.name ?? r.code}</b>
              <small>{r.code} · {r.sector33 ?? r.segment ?? "—"}</small>
            </span>
            <span className="stock-quote">
              <b>{yen(r.close)}</b>{r.traded_today ? <Delta v={r[change]} /> : <span className="note">売買なし</span>}
            </span>
            <RankBadge rank={r.rank} />
            {extra && <span className="result-notes">{extra(r)}</span>}
          </button>
          <CompareToggle code={r.code} />
        </div>
      ))}
      {limit < rows.length && (
        <button className="btn-ghost w-full mt-3 text-sm" onClick={() => setBatch({ listKey, limit: limit + 30 })}>
          次の{Math.min(rows.length - limit, 30)}件を表示（残り{num(rows.length - limit)}件）
        </button>
      )}
    </div>
  );
}
