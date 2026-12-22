import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { maxStocks, validSelection } from "../comparison";
import { go } from "../router";
import { Icon } from "./ui";

const store = "m_compare_v1";
const Selection = createContext<{ codes: string[]; toggle: (code: string) => void; clear: () => void } | null>(null);
export function ComparisonProvider({ children }: { children: ReactNode }) {
  const [codes, setCodes] = useState<string[]>(() => {
    try { return validSelection(JSON.parse(localStorage.getItem(store) || "[]")); }
    catch { return []; }
  });
  useEffect(() => {
    try { localStorage.setItem(store, JSON.stringify(codes)); } catch { /* 保存できない場合もこの画面では使える */ }
  }, [codes]);
  function toggle(code: string) {
    setCodes(old => old.includes(code) ? old.filter(c => c !== code) : validSelection([...old, code]));
  }
  return <Selection.Provider value={{ codes, toggle, clear: () => setCodes([]) }}>{children}</Selection.Provider>;
}

export function useComparison() {
  return useContext(Selection)!;
}

export function CompareToggle({ code }: { code: string }) {
  const { codes, toggle } = useComparison();
  const selected = codes.includes(code);
  return <button className="compare-toggle" aria-pressed={selected} onClick={() => toggle(code)}
    disabled={!selected && codes.length >= maxStocks} aria-label={code + (selected ? "を比較から外す" : "を比較に追加")}>
    <span><Icon name={selected ? "check" : "plus"} size={18} /></span>
  </button>;
}

export function CompareBar() {
  const { codes } = useComparison();
  return <div className="compare-bar">
    <span>{codes.length ? codes.join(" · ") : "＋ で比較に追加"}</span>
    <button onClick={() => go("compare")}><Icon name="compare" size={17} />
      比較 {codes.length}/{maxStocks}<Icon name="chev" size={14} />
    </button>
  </div>;
}

export function StockCompare({ code }: { code: string }) {
  const { codes, toggle } = useComparison();
  const canAdd = !codes.includes(code) && codes.length < maxStocks;
  return <button className="sector-screen" onClick={() => { if (canAdd) toggle(code); go("compare"); }}>
    <Icon name="compare" size={18} />
    {canAdd ? "この銘柄を比較に追加" : "銘柄比較を開く"}（{codes.length}/{maxStocks}）
    <Icon name="chev" size={16} />
  </button>;
}
