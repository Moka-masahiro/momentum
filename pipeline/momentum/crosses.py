"""200日単純移動平均線の上抜け・下抜け。全銘柄が対象。10日間の間引きはしない。"""
from typing import Literal

import numpy as np
import pandas as pd

from . import indicators as ind

PERIODS = (100, 75, 50, 25, 5)
LOOKBACK = 5
SPARK_DAYS = 12
EPS = 1e-8  # 累積和の浮動小数点誤差で同値を交差にしない
# 日付 → 期間 → 銘柄 → 前場の [短期線, 200日線]。保存形式は JSON。
MorningHistory = dict[str, dict[str, dict[str, list[float]]]]


def averages(close: pd.DataFrame) -> dict[int, pd.DataFrame]:
    # チャート表示用に末尾を切り出す前に、分割補正済みの全期間で計算する。
    # 200日線は売買のない日を補完しない。前日・当日の両方で200本をそろえる。
    return {**{n: ind.moving_average(close, n) for n in PERIODS},
            200: ind.rolling(close, 200, 200, "mean")}


def _window(long: pd.DataFrame, i: int, j: int) -> slice:
    """200日線が途切れず比較できる区間だけを描く。i は表示最終日。"""
    start = i + 1
    while start > max(0, i + 1 - SPARK_DAYS) and np.isfinite(long.iat[start - 1, j]):
        start -= 1
    return slice(start, i + 1)


def recent(lines: dict[int, pd.DataFrame], code: str) -> dict[str, list[float]]:
    """詳細画面で任意の線を選べるよう、最新日までの比較用データだけを渡す。"""
    long = lines[200]
    j = long.columns.get_loc(code)
    window = _window(long, len(long) - 1, j)
    return {str(n): line.iloc[window, j].round(4).tolist() for n, line in lines.items()}


def morning_history(lines: dict[int, pd.DataFrame], session: str,
                    history: MorningHistory | None = None) -> MorningHistory:
    """直近5営業日だけ残す。前場に交差しなかった銘柄も、後場の新規と欠測を区別するため保存。"""
    long = lines[200]
    dates = long.index[-LOOKBACK:].strftime("%Y-%m-%d")
    recent_days = {day: history[day] for day in dates if history and day in history}
    if session == "am" and len(long) >= 201:
        snapshot = {}
        for n in PERIODS:
            short = lines[n]
            # 前日が200日線のどちら側でも、同じ前場の記録から両方向を照合できる。
            valid = (short.iloc[-2:].notna() & long.iloc[-2:].notna()).all().to_numpy()
            pairs = np.column_stack((short.iloc[-1], long.iloc[-1]))
            snapshot[str(n)] = dict(zip(long.columns[valid], pairs[valid].tolist()))
        recent_days[dates[-1]] = snapshot
    return recent_days


def detect(lines: dict[int, pd.DataFrame], session: str,
           mornings: MorningHistory | None = None, *,
           direction: Literal["dead", "golden"] = "dead") -> dict[str, list[dict]]:
    """日付・期間・銘柄が一致する前場と終値を照合。新しい日、長い短期線の順で返す。"""
    # 交差後の側が正になるよう向きをそろえる。前日は同値を含み、当日は同値を含まない。
    sign = 1 if direction == "golden" else -1
    long = lines[200]
    out: dict[str, list[dict]] = {}
    for age in range(min(LOOKBACK, len(long) - 1)):
        i = len(long) - age - 1
        date = long.index[i].strftime("%Y-%m-%d")
        provisional = age == 0 and session in ("am", "intraday")
        morning = {} if provisional else (mornings or {}).get(date, {})
        for n in PERIODS:
            short = lines[n]
            prev = sign * (short.iloc[i - 1] - long.iloc[i - 1]).to_numpy()
            now = sign * (short.iloc[i] - long.iloc[i]).to_numpy()
            eligible = (prev <= EPS) & np.isfinite(now)
            crossed = now > EPS
            pairs = morning.get(str(n), {})
            # 終値で線が戻ったときも一覧に残す。大引けで欠測の銘柄は解消にしない。
            candidates = {code for code, (a, b) in pairs.items() if sign * (a - b) > EPS}
            visible = eligible & (crossed | long.columns.isin(candidates))
            for j in np.flatnonzero(visible):
                code = long.columns[j]
                am = pairs.get(code)
                if provisional:
                    kind = "candidate"
                elif am is None:
                    kind = "unavailable"
                elif not crossed[j]:
                    kind = "resolved"
                elif code in candidates:
                    kind = "continued"
                else:
                    kind = "new"
                window = _window(long, i, j)
                out.setdefault(code, []).append({
                    "period": n, "date": date, "age": age,
                    "provisional": provisional, "kind": kind,
                    "morning": [round(v, 4) for v in am] if am else None,
                    "short": short.iloc[window, j].round(4).tolist(),
                    "long": long.iloc[window, j].round(4).tolist(),
                })
    return out
