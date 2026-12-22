import { Component, useEffect, useState, type ReactNode } from "react";
import { invalidate, isUnlocked, onLocked, refreshIfUpdated } from "./data";
import { GuideMenu, GuideRunner, type Tour } from "./components/Guide";
import Lock from "./components/Lock";
import SearchSheet from "./components/SearchSheet";
import Navigation from "./components/Navigation";
import { Sheet } from "./components/ui";
import Disclosures from "./pages/Disclosures";
import Crosses from "./pages/Crosses";
import { periods } from "./crosses";
import Home from "./pages/Home";
import Highlights from "./pages/Highlights";
import Margin from "./pages/Margin";
import Market from "./pages/Market";
import Movers from "./pages/Movers";
import Ranking from "./pages/Ranking";
import Screener from "./pages/Screener";
import Sectors from "./pages/Sectors";
import Settings from "./pages/Settings";
import Shorts from "./pages/Shorts";
import Flags from "./pages/Flags";
import Signals from "./pages/Signals";
import Stock from "./pages/Stock";
import Themes from "./pages/Themes";
import Verify from "./pages/Verify";
import Watchlist from "./pages/Watchlist";
import { go, useRoute } from "./router";
import { ComparisonProvider } from "./components/Comparison";
import Compare from "./pages/Compare";

export default function App() {
  const [locked, setLocked] = useState<boolean | null>(null); // null = 確認中
  useEffect(() => {
    isUnlocked()
      .then((ok) => setLocked(!ok))
      .catch(() => setLocked(false)); // 通信エラーなどは各画面で表示する
    return onLocked(() => setLocked(true));
  }, []);

  if (locked === null) {
    return (
      <main className="app">
        <div className="card mt-6"><div className="loading-bar mb-3" /><div className="t-2 text-sm">読み込み中…</div></div>
      </main>
    );
  }
  if (locked) {
    return <Lock onUnlocked={() => { invalidate(); setLocked(false); }} />;
  }
  return (
    <Boundary>
      <ComparisonProvider><Main /></ComparisonProvider>
    </Boundary>
  );
}

/** 想定外のエラーで画面が真っ白にならないようにする */
class Boundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) {
    return { error };
  }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <main className="app">
        <div className="card mt-6" role="alert">
          <div className="font-bold t-warn">表示に失敗しました</div>
          <p className="t-2 text-sm mt-2 break-all">{this.state.error.message}</p>
          <p className="note mt-2">データの更新直後に、古い画面と新しいデータが混ざると起きることがあります。</p>
          <button className="btn-primary w-full mt-3" onClick={() => location.reload()}>再読み込み</button>
        </div>
      </main>
    );
  }
}

function Main() {
  const [page, arg, detail, direction] = useRoute();
  const [search, setSearch] = useState(false);
  const [guideMenu, setGuideMenu] = useState(false);
  const [tour, setTour] = useState<Tour | null>(null);

  // アプリに戻ってきたら、新しいデータが出来ていないか確かめる（閉じずに裏に回していた場合のため）
  useEffect(() => {
    const onShow = () => {
      if (document.visibilityState === "visible") void refreshIfUpdated();
    };
    // アプリを見ながら更新を待っている間も、予定時刻の前後だけ新着を確認する。
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") void refreshIfUpdated(true);
    }, 60_000);
    document.addEventListener("visibilitychange", onShow);
    window.addEventListener("focus", onShow);
    window.addEventListener("online", onShow);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onShow);
      window.removeEventListener("focus", onShow);
      window.removeEventListener("online", onShow);
    };
  }, []);

  const startTour = (t: Tour) => {
    setGuideMenu(false);
    setSearch(false);
    setTour(t);
  };

  let view;
  switch (page) {
    case undefined:
      view = <Home onGuide={() => setGuideMenu(true)} />;
      break;
    case "focus":
      view = <Highlights category={arg} />;
      break;
    case "screen":
      view = <Screener sector={arg} />;
      break;
    case "sectors":
      view = <Sectors name={arg} />;
      break;
    case "compare":
      view = <Compare />;
      break;
    case "stock":
      view = arg ? <Stock key={arg} code={arg} crossPeriod={periods.find(n => String(n) === detail)}
        crossSide={direction === "golden" ? "golden" : "dead"} /> : <NotFound />;
      break;
    case "crosses":
      view = <Crosses initial={arg === "golden" ? "golden" : "dead"} />;
      break;
    case "ranking":
      view = <Ranking />;
      break;
    case "signals":
      view = <Signals key={arg ?? "latest"} date={arg} />;
      break;
    case "market":
      view = <Market />;
      break;
    case "movers":
      view = <Movers />;
      break;
    case "margin":
      view = <Margin />;
      break;
    case "shorts":
      view = <Shorts />;
      break;
    case "flags":
      view = <Flags />;
      break;
    case "disclosures":
      view = <Disclosures key={arg ?? "all"} initial={arg} />;
      break;
    case "themes":
      view = <Themes key={arg ?? "list"} name={arg} />;
      break;
    case "verify":
      view = <Verify />;
      break;
    case "watchlist":
      view = <Watchlist />;
      break;
    case "settings":
      view = <Settings onStartTour={startTour} />;
      break;
    default:
      view = <NotFound />;
  }

  return (
    <>
      <Navigation page={page} onSearch={() => setSearch(true)} onGuide={() => setGuideMenu(true)} />
      <main className={`app app-content ${!page ? "dashboard" : ""}`}>{view}</main>
      <SearchSheet open={search} onClose={() => setSearch(false)} />
      <Sheet open={guideMenu} onClose={() => setGuideMenu(false)} title="使い方ガイド">
        <p className="note mb-3">画面の該当する場所を枠で示しながら、順番に説明します。</p>
        <GuideMenu onStart={startTour} />
      </Sheet>
      {tour && <GuideRunner key={tour.key} tour={tour} onClose={() => setTour(null)} />}
    </>
  );
}

function NotFound() {
  return (
    <div className="card mt-4">
      <p className="t-2">ページが見つかりません。</p>
      <button className="btn-ghost mt-3" onClick={() => go("")}>ホームへ</button>
    </div>
  );
}
