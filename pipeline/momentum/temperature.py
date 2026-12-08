"""相場の温度: 騰落レシオ（東証プライム・25日）と、日経平均の25日線からの乖離率。

どちらも取得済みの日足から計算する（新しい取得はしない）。状態の数字だけを出し、良い悪いの判定はしない。

- 騰落レシオ = 25日間の値上がり銘柄数の合計 ÷ 値下がり銘柄数の合計 × 100。前日と同じ値の銘柄は数えない。
  対象は銘柄一覧の市場が「プライム」で始まる銘柄（約1,550）。売買の無かった日（終値が無い日）とその翌日は、
  その銘柄を数えない（前の日と比べられないため）。値は段差補正のあとの終値で比べる（分割を値下がりと数えない）
- 乖離率 =（終値 ÷ 25日単純移動平均 − 1）× 100。日経平均は ^N225
- 範囲は、取得している約2年分のうち計算できる日すべての最小〜最大
- 昼の更新（前場の引け後）では、当日の値は前場の終値までの途中経過
"""
import pandas as pd

ADR_DAYS = 25
MA_DAYS = 25
SPARK_DAYS = 60


def _r(x, nd=1):
    return None if x is None or pd.isna(x) else round(float(x), nd)


def _series(s: pd.Series, nd: int) -> dict:
    s = s.iloc[-SPARK_DAYS:]
    return {"dates": [d.strftime("%Y-%m-%d") for d in s.index], "values": [_r(v, nd) for v in s]}


def _range(s: pd.Series, nd: int) -> dict:
    return {"min": _r(s.min(), nd), "max": _r(s.max(), nd),
            "min_date": s.idxmin().strftime("%Y-%m-%d"), "max_date": s.idxmax().strftime("%Y-%m-%d"),
            "from": s.index[0].strftime("%Y-%m-%d"), "days": int(len(s))}


def advance_decline(close: pd.DataFrame, master: pd.DataFrame) -> tuple[pd.Series, pd.Series, pd.Series, int]:
    """(騰落レシオ, 25日の値上がり数の合計, 値下がり数の合計, 対象の銘柄数)。close は日付×銘柄。"""
    prime = master.index[master["market"].astype(str).str.startswith("プライム")]
    cols = [c for c in close.columns if c in set(prime)]
    d = close[cols].diff().iloc[1:]
    up = (d > 0).sum(axis=1).rolling(ADR_DAYS).sum()
    down = (d < 0).sum(axis=1).rolling(ADR_DAYS).sum()
    ratio = (up / down.where(down > 0) * 100).dropna()
    return ratio, up, down, len(cols)


def deviation(index: pd.Series) -> tuple[pd.Series, pd.Series]:
    """(乖離率, 25日単純移動平均)。"""
    idx = index.dropna()
    ma = idx.rolling(MA_DAYS).mean()
    return ((idx / ma - 1) * 100).dropna(), ma


def compute(close: pd.DataFrame, master: pd.DataFrame, index: pd.Series) -> dict | None:
    out = {}
    ratio, up, down, n = advance_decline(close, master)
    if len(ratio) >= 2:
        last, prev = ratio.index[-1], ratio.index[-2]
        out["adr"] = {
            "date": last.strftime("%Y-%m-%d"), "value": _r(ratio.iloc[-1]),
            "prev_date": prev.strftime("%Y-%m-%d"), "prev": _r(ratio.iloc[-2]),
            # 前日比は、並べて出す小数1桁どうしの差
            "change": _r(_r(ratio.iloc[-1]) - _r(ratio.iloc[-2])),
            "up": int(up.loc[last]), "down": int(down.loc[last]), "stocks": n,
            "series": _series(ratio, 1), **_range(ratio, 1),
        }
    dev, ma = deviation(index) if index is not None else (pd.Series(dtype=float), None)
    if len(dev):
        last = dev.index[-1]
        out["dev"] = {
            "date": last.strftime("%Y-%m-%d"), "value": _r(dev.iloc[-1], 2),
            "close": _r(index.loc[last], 2), "ma25": _r(ma.loc[last], 2),
            "series": _series(dev, 2), **_range(dev, 1),
        }
    return out or None
