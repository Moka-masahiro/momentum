import { useState, type FormEvent } from "react";
import { cryptoAvailable, unlock } from "../data";
import { Icon } from "./ui";
import { Brand } from "./Navigation";
import "./lock.css";

/**
 * 合言葉の入力画面。データは合言葉で暗号化してあり、鍵の計算も復号もこの端末の中で行う
 * （合言葉はどこにも送らない）。
 */
export default function Lock({ onUnlocked, message }: { onUnlocked: () => void; message?: string }) {
  const [pass, setPass] = useState("");
  const [remember, setRemember] = useState(true);
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(message ?? null);

  if (!cryptoAvailable()) {
    return (
      <main className="app">
        <div className="card mt-6" role="alert">
          <div className="flex items-center gap-2 t-warn font-bold"><Icon name="warn" size={18} />このブラウザでは開けません</div>
          <p className="prose !text-[13px] mt-2">
            暗号化されたデータを開くには、https のページ（GitHub Pages のアドレス）を新しめの Chrome か Safari で開いてください。
          </p>
        </div>
      </main>
    );
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!pass || busy) return;
    setBusy(true);
    setErr(null);
    try {
      await unlock(pass, remember);
      onUnlocked();
    } catch (x) {
      setErr(x instanceof Error && x.message ? x.message : "開けませんでした");
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="lock-screen">
      <div className="lock-panel">
        <h1><Brand /></h1>
        <form className="unlock" onSubmit={submit}>
          <h2>合言葉を入力</h2>
          <p className="prose">GitHub に登録した合言葉で開きます。</p>
          <div className="pass-field">
            <Icon name="lock" />
            <input
              type={visible ? "text" : "password"}
              value={pass}
              onChange={e => { setPass(e.target.value); setErr(null); }}
              placeholder="合言葉"
              autoComplete="current-password"
              autoCapitalize="none"
              spellCheck={false}
              aria-label="合言葉"
            />
            <button type="button" aria-label={visible ? "合言葉を隠す" : "合言葉を表示"} onClick={() => setVisible(!visible)}>
              <Icon name={visible ? "eye-off" : "eye"} size={21} />
            </button>
          </div>
          {err && <p className="t-warn text-sm mt-2" role="alert">{err}</p>}
          <label>
            <input type="checkbox" checked={remember} onChange={e => setRemember(e.target.checked)} />
            この端末で次回から入力を省略
          </label>
          <button className="btn-primary" type="submit" disabled={busy || !pass}>
            {busy ? "確認中…" : "開く"}
            {!busy && <Icon name="chev" size={18} />}
          </button>
        </form>
        <p className="lock-note"><Icon name="shield" size={17} />合言葉は端末の外に送信されません</p>
      </div>
    </main>
  );
}
