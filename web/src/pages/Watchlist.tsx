import { api, paths, useData } from "../data";
import { Card, ErrorBox, Icon, Loading } from "../components/ui";
import { changes } from "../highlights";
import { WatchRows } from "../components/StockRows";
import { back, go } from "../router";
import type { Home } from "../types";

export default function Watchlist() {
  const { data, error, loading, reload } = useData<Home>(paths.home, api.home);
  const rows = data?.watchlist ?? [];
  return (
    <div>
      <div className="top-bar">
        <button className="icon-btn" onClick={back} aria-label="戻る"><Icon name="back" /></button>
        <h1>ウォッチリスト</h1>
        <span />
      </div>
      {loading && !data && <Loading />}
      {error && !data && <ErrorBox message={error} onRetry={reload} />}
      {data && (
        <Card title={`登録銘柄（${rows.length}）`} icon="star" link="まとめて追加" onLink={() => go("settings")}>
          {rows.length > 0 && <button className="watch-link" onClick={() => go("focus/watch")}>
            <Icon name="pulse" size={17} />ウォッチの変化 <b>{rows.filter(r => changes(r).length).length}銘柄</b><Icon name="chev" size={16} />
          </button>}
          {rows.length ? <WatchRows rows={rows} /> : (
            <div className="empty-watch">
              <Icon name="star" size={32} />
              <p className="font-semibold">まだ登録がありません</p>
              <p className="prose">気になる銘柄の詳細画面で、右上の☆をタップしてください。</p>
              <button className="btn-ghost" onClick={() => go("ranking")}>ランキングから探す</button>
            </div>
          )}
          <p className="note mt-3">リストはこの端末だけに保存されます。追加・削除は銘柄詳細の☆から行えます。</p>
          {!!rows.length && <p className="note mt-1">銘柄コードの横はモメンタム度と順位。印は値動きの理由、テーマ、開示、制度信用の売り長、当日のシグナルです。</p>}
        </Card>
      )}
    </div>
  );
}
