"""相場の温度: 騰落レシオ（東証プライム・25日）と、日経平均の25日線からの乖離率。

どちらも取得済みの日足から計算する（新しい取得はしない）。状態の数字だけを出し、良い悪いの判定はしない。

- 騰落レシオ = 25日間の値上がり銘柄数の合計 ÷ 値下がり銘柄数の合計 × 100。前日と同じ値の銘柄は数えない。
  対象は銘柄一覧の市場が「プライム」で始まる銘柄（約1,550）。売買の無かった日（終値が無い日）とその翌日は、
  その銘柄を数えない（前の日と比べられないため）。値は段差補正のあとの終値で比べる（分割を値下がりと数えない）
- 乖離率 =（終値 ÷ 25日単純移動平均 − 1）× 100。日経平均は ^N225
- 範囲は、取得している約2年分のうち計算できる日すべての最小〜最大
- 昼の更新（前場の引け後）では、当日の値は前場の終値までの途中経過
- 過去の中での位置（pos）: 計算できる日すべてを並べたときの、上下5%・20% の境目と、今の値がどの段に入るか。
  騰落レシオは日足の約2年分、乖離率は日経平均の全期間（1965年〜）で数える。良い悪いや先行きは言わない。
  一般に言われる目安（騰落レシオ 120%・70%、乖離率 ±5%）は、過去にその水準だった日の割合と並べて出す
"""
import pandas as pd

ADR_DAYS = 25
MA_DAYS = 25
SPARK_DAYS = 60
# 一般に言われる目安（このアプリの判定には使わない。過去にその水準だった日の割合と並べて出すだけ）
ADR_CONV = (70.0, 120.0)
DEV_CONV = (-5.0, 5.0)
# 段の境目（下位5%・20%、上位20%・5%）
BANDS = (0.05, 0.20, 0.80, 0.95)
# 「めったにない」の回: この営業日数以内の切れ目はつなげて1回と数える。画面には直近この回数だけ出す
EPISODE_GAP = 5
EPISODE_SHOW = 3


def _r(x, nd=1):
    return None if x is None or pd.isna(x) else round(float(x), nd)


def _series(s: pd.Series, nd: int) -> dict:
    s = s.iloc[-SPARK_DAYS:]
    return {"dates": [d.strftime("%Y-%m-%d") for d in s.index], "values": [_r(v, nd) for v in s]}


def _range(s: pd.Series, nd: int) -> dict:
    return {"min": _r(s.min(), nd), "max": _r(s.max(), nd),
            "min_date": s.idxmin().strftime("%Y-%m-%d"), "max_date": s.idxmax().strftime("%Y-%m-%d"),
            "from": s.index[0].strftime("%Y-%m-%d"), "days": int(len(s))}


def position(s: pd.Series, conv: tuple[float, float], nd: int) -> dict | None:
    """過去の中での位置。s は計算できる日すべて（最後が今の値）。

    段: bottom5（下位5%）/ low（下位5〜20%）/ mid（真ん中の6割）/ high（上位5〜20%）/ top5（上位5%）。
    境目の値ちょうどは、外側の段に入れる（「〜以上」「〜以下」と書くため）。rank は今より低い日の割合（0〜1。帯の上の位置）。
    """
    s = s.dropna()
    if len(s) < 20:
        return None
    v = float(s.iloc[-1])
    q05, q20, q80, q95 = (float(s.quantile(b)) for b in BANDS)
    band = ("top5" if v >= q95 else "high" if v >= q80 else
            "bottom5" if v <= q05 else "low" if v <= q20 else "mid")
    lo, hi = conv
    return {
        "from": s.index[0].strftime("%Y-%m-%d"), "days": int(len(s)),
        "q05": _r(q05, nd), "q20": _r(q20, nd), "q80": _r(q80, nd), "q95": _r(q95, nd),
        "rank": round(float((s < v).mean()), 3), "band": band,
        "conv_lo": lo, "conv_hi": hi,
        "conv_lo_share": round(float((s <= lo).mean()), 3), "conv_hi_share": round(float((s >= hi).mean()), 3),
        **extremes(s, q05, q95, nd),
    }


def episodes(s: pd.Series, mask: pd.Series, high: bool, nd: int) -> list[dict]:
    """mask の日（めったにない高さ・低さ）を、EPISODE_GAP 営業日以内の切れ目はつなげて1回にまとめる（古い順）。

    1回 = {start, end, days（その間に境目を超えていた日数）, peak_date, peak（最も高い・低い値）, ongoing（最後の日まで続いている）}。
    """
    pos = pd.Series(range(len(s)), index=s.index)[mask.values]
    if not len(pos):
        return []
    group = (pos.diff() > EPISODE_GAP).cumsum()
    out = []
    for _, g in pos.groupby(group.values):
        v = s.loc[g.index]
        peak = v.idxmax() if high else v.idxmin()
        out.append({"start": g.index[0].strftime("%Y-%m-%d"), "end": g.index[-1].strftime("%Y-%m-%d"),
                    "days": int(len(g)), "peak_date": peak.strftime("%Y-%m-%d"), "peak": _r(v.loc[peak], nd),
                    "ongoing": bool(g.iloc[-1] == len(s) - 1)})
    return out


def extremes(s: pd.Series, q05: float, q95: float, nd: int) -> dict:
    """めったにない高さ（上位5%）・低さ（下位5%）だった回の、直近 EPISODE_SHOW 回（新しい順）と回数。"""
    hi = episodes(s, s >= q95, True, nd)
    lo = episodes(s, s <= q05, False, nd)
    return {"top5_recent": hi[::-1][:EPISODE_SHOW], "top5_count": len(hi),
            "bottom5_recent": lo[::-1][:EPISODE_SHOW], "bottom5_count": len(lo)}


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


def compute(close: pd.DataFrame, master: pd.DataFrame, index: pd.Series,
            index_long: pd.Series | None = None) -> dict | None:
    """index は直近約2年（範囲と小さな線）、index_long は全期間（過去の中での位置）。無ければ index で数える。"""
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
            "pos": position(ratio, ADR_CONV, 1),
        }
    dev, ma = deviation(index) if index is not None else (pd.Series(dtype=float), None)
    if len(dev):
        last = dev.index[-1]
        out["dev"] = {
            "date": last.strftime("%Y-%m-%d"), "value": _r(dev.iloc[-1], 2),
            "close": _r(index.loc[last], 2), "ma25": _r(ma.loc[last], 2),
            "series": _series(dev, 2), **_range(dev, 1),
            "pos": _dev_position(dev, index_long),
        }
    return out or None


def _dev_position(dev: pd.Series, index_long: pd.Series | None) -> dict | None:
    """乖離率の位置は全期間で数える。全期間の最後の日が直近と違う（取り方が違う）ときは、直近の分で数える。"""
    if index_long is not None and len(index_long.dropna()) > len(dev):
        long_dev, _ = deviation(index_long)
        if len(long_dev) and long_dev.index[-1] == dev.index[-1] and abs(long_dev.iloc[-1] - dev.iloc[-1]) < 1e-6:
            return position(long_dev, DEV_CONV, 1)
    return position(dev, DEV_CONV, 1)
