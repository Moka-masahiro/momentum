import { useState } from "react";
import { go } from "../router";
import { Icon, Sheet } from "./ui";

export function Brand() {
  return (
    <span className="brand">
      <svg viewBox="0 0 42 36" width="38" height="34" aria-hidden="true">
        <path fill="#268fbb" d="M13 8h8l8 22h-8z" />
        <path fill="#3fbbca" d="M28 3h8l6 27h-8z" />
        <path fill="currentColor" d="M0 30 13 8h8L9 30zM14 30 28 3h8L23 30z" />
      </svg>
      モメンタム
    </span>
  );
}

const primary = [
  ["", "home", "ホーム"],
  ["ranking", "podium", "ランキング"],
  ["watchlist", "star", "ウォッチ"],
];
const sections = [
  ["銘柄を探す", [
    ["focus", "pulse", "今日の注目"],
    ["screen", "filter", "スクリーニング"],
    ["sectors", "map", "業種マップ"],
    ["compare", "compare", "銘柄比較"],
  ]],
  ["マーケット", [
    ["market", "bars", "地合い"],
    ["themes", "tag", "テーマ"],
    ["movers", "pulse", "動いた銘柄"],
    ["signals", "bolt", "シグナル"],
    ["crosses", "cross", "200日線クロス"],
    ["disclosures", "doc", "適時開示"],
  ]],
  ["需給", [
    ["margin", "scale", "信用倍率"],
    ["shorts", "trend", "空売り残高"],
    ["flags", "warn", "規制・注意"],
  ]],
  ["ツール", [
    ["verify", "flask", "検証"],
    ["settings", "gear", "設定・情報"],
  ]],
] as const;

interface Props {
  page?: string;
  onSearch: () => void;
  onGuide: () => void;
}

export default function Navigation({ page = "", onSearch, onGuide }: Props) {
  const [menu, setMenu] = useState(false);
  const navigate = (route: string) => {
    setMenu(false);
    if (route === page && (!window.location.hash || window.location.hash === "#/" + route)) window.scrollTo(0, 0);
    else go(route);
  };

  const link = ([route, icon, label]: readonly string[]) => (
    <button key={route} className="nav-link" aria-current={page === route ? "page" : undefined} onClick={() => navigate(route)}>
      <Icon name={icon} size={22} />
      {label}
    </button>
  );
  const more = (
    <>
      {sections.map(([title, links]) => (
        <div className="nav-group" key={title}>
          <h2>{title}</h2>
          <div>{links.map(link)}</div>
        </div>
      ))}
      <button className="nav-link nav-guide" onClick={() => { setMenu(false); onGuide(); }}>
        <Icon name="guide" size={22} />使い方ガイド
      </button>
    </>
  );

  return (
    <>
      <nav className="app-nav" aria-label="メインメニュー">
        <button className="nav-brand" aria-label="ホームに戻る" onClick={() => navigate("")}><Brand /></button>
        {link(primary[0])}
        {link(primary[1])}
        <button className="nav-link nav-search" data-guide="search" onClick={onSearch} aria-haspopup="dialog">
          <Icon name="search" size={23} />銘柄検索
        </button>
        {link(primary[2])}
        <button className="nav-link nav-menu" onClick={() => setMenu(true)} aria-haspopup="dialog" aria-expanded={menu}
          data-active={sections.some(([, links]) => links.some(([route]) => route === page))}>
          <Icon name="grid" size={22} />メニュー
        </button>
        <div className="nav-extra">{more}</div>
      </nav>
      <Sheet open={menu} onClose={() => setMenu(false)} title="メニュー">
        <div className="menu-grid">{more}</div>
      </Sheet>
    </>
  );
}
