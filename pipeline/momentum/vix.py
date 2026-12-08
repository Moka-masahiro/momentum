"""VIX の日足の3つの状態（MACD・Vortex・パラボリック SAR と20日線）。ホームの「VIX」に出す。

**確定した足だけで計算する。** VIX は米国の延長取引の時間にも値がつくので、日本時間の夕方以降に取得すると、
その日の米国の足が途中の値のまま入っている（2026-12-08 21:32 JST の取得で、12/8 の足が始値 22.39・終値 22.20 の
途中経過だった）。そこで、米国東部時間でその日の 16:15（VIX の終値が決まる時刻）を過ぎていない足は捨てる。
夏時間は America/New_York のタイムゾーンの変換に任せる（日本時間の何時、と決め打ちしない）。

画面に出すのは状態の事実だけ（どちらが上か・いつ切り替わったか・2本の差）。良い悪いの判定はしない。
"""
from datetime import datetime, time

import numpy as np
import pandas as pd

CLOSE_ET = time(16, 15)        # VIX の終値が決まる時刻（米国東部時間）
ET = "America/New_York"
MACD = (12, 26, 9)
VORTEX_N = 12
SAR_STEP, SAR_MAX = 0.02, 0.2
MA_N = 20


def confirmed(bars: pd.DataFrame, now: datetime) -> pd.DataFrame:
    """確定した足だけ残す。index を足の日付（タイムゾーンなしの日付）に直して返す。

    足の日付 D は、yfinance が返す時刻（^VIX は America/Chicago の0時）を取引所の日付として読む。
    D の米国東部 16:15 を now が過ぎていれば確定。now はタイムゾーン付き（日本時間など）で渡す。
    """
    idx = pd.DatetimeIndex(bars.index)
    day = idx.tz_localize(None).normalize() if idx.tz is not None else idx.normalize()
    out = bars.copy()
    out.index = day
    out = out[~out.index.duplicated(keep="last")].sort_index()
    now_et = pd.Timestamp(now).tz_convert(ET)
    close_at = pd.DatetimeIndex([pd.Timestamp.combine(d.date(), CLOSE_ET) for d in out.index]).tz_localize(ET)
    return out[close_at <= now_et]


def macd(close: pd.Series, fast: int = MACD[0], slow: int = MACD[1], signal: int = MACD[2]):
    """MACD（EMA は adjust=False）とシグナル。"""
    line = close.ewm(span=fast, adjust=False).mean() - close.ewm(span=slow, adjust=False).mean()
    return line, line.ewm(span=signal, adjust=False).mean()


def vortex(high: pd.Series, low: pd.Series, close: pd.Series, n: int = VORTEX_N):
    """Vortex（VI+ と VI-）。"""
    prev = close.shift()
    tr = pd.concat([high - low, (high - prev).abs(), (low - prev).abs()], axis=1).max(axis=1)
    plus = (high - low.shift()).abs().rolling(n).sum() / tr.rolling(n).sum()
    minus = (low - high.shift()).abs().rolling(n).sum() / tr.rolling(n).sum()
    return plus, minus


def psar(high: pd.Series, low: pd.Series, step: float = SAR_STEP, mx: float = SAR_MAX) -> pd.Series:
    """パラボリック SAR（加速 0.02・増分 0.02・上限 0.2）。最初の足を上昇の始まりとして計算する
    （計算の始点によって、最初のうちは値が少しずれる。2年分を通して計算すれば直近は落ち着く）。"""
    h, l = high.to_numpy(float), low.to_numpy(float)
    s = np.zeros(len(h))
    if not len(h):
        return pd.Series(s, index=high.index)
    up, af, ep = True, step, h[0]
    s[0] = l[0]
    for i in range(1, len(h)):
        p = s[i - 1] + af * (ep - s[i - 1])
        if up:
            p = min(p, l[i - 1], l[i - 2] if i > 1 else l[i - 1])
            if l[i] < p:
                up, p, ep, af = False, ep, l[i], step
            elif h[i] > ep:
                ep, af = h[i], min(af + step, mx)
        else:
            p = max(p, h[i - 1], h[i - 2] if i > 1 else h[i - 1])
            if h[i] > p:
                up, p, ep, af = True, ep, h[i], step
            elif l[i] < ep:
                ep, af = l[i], min(af + step, mx)
        s[i] = p
    return pd.Series(s, index=high.index)


def _since(state: pd.Series) -> tuple[str | None, int | None]:
    """いまの状態になった最初の足の日付と、そこから何本目か（その足を0本前として、最新の足まで数える）。

    記録のある範囲ずっと同じ状態なら、日付は None。
    """
    state = state.dropna()
    if state.empty:
        return None, None
    cur = state.iloc[-1]
    diff = state.ne(cur)
    if not diff.any():
        return None, None
    first = diff[diff].index[-1]
    pos = state.index.get_loc(first) + 1
    return state.index[pos].strftime("%Y-%m-%d"), len(state) - 1 - pos


def _r(x, nd: int = 3):
    return None if x is None or pd.isna(x) else round(float(x), nd)


def states(bars: pd.DataFrame, now: datetime) -> dict | None:
    """画面用の要約。確定した足が足りなければ None。

    bars は fetch.fetch_ohlc の戻り値（Open・High・Low・Close）。切り替わりの「何本前」は VIX の取引日で数える。
    """
    b = confirmed(bars, now)
    if len(b) < 60:
        return None
    h, l, c = b["High"], b["Low"], b["Close"]
    m, sig = macd(c)
    vp, vm = vortex(h, l, c)
    sar, ma = psar(h, l), c.rolling(MA_N).mean()
    valid = vp.notna() & vm.notna()
    gold_macd = m > sig
    gold_vi = (vp > vm).where(valid)
    above = (sar > ma).where(ma.notna())
    out = {"date": b.index[-1].strftime("%Y-%m-%d"), "close": _r(c.iloc[-1], 2), "bars": len(b)}
    for name, flag, a, z in (("macd", gold_macd, m, sig), ("vortex", gold_vi, vp, vm)):
        since, ago = _since(flag)
        out[name] = {"a": _r(a.iloc[-1]), "b": _r(z.iloc[-1]), "diff": _r(a.iloc[-1] - z.iloc[-1]),
                     "state": "golden" if flag.iloc[-1] else "dead", "since": since, "ago": ago}
    since, ago = _since(above)
    out["sar"] = {"sar": _r(sar.iloc[-1], 2), "ma": _r(ma.iloc[-1], 2),
                  "state": "above" if above.iloc[-1] else "below", "since": since, "ago": ago}
    return out
