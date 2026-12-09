"""機関の空売り残高の履歴（JPX「空売りの残高に関する情報」の報告を、公表日ごとに1ファイルでリポジトリに残す）。

JPX の Excel には「その日に届いた報告」しか載らない。残高が変わらない機関は報告しないので、数日分の
ファイルを足しただけでは、その間に報告の無かった機関が抜けて合計が少なめに出る（値動きの理由が使う
直近5ファイルの合計がそれ）。そこで報告を毎日ためて、機関ごとの最新の報告を残高とみなす。

    pipeline/short_positions/2026-12-08.bin   公表日ごとに1つ（その日のファイルに載った報告すべて。ETF なども）

- 残高: 銘柄ごと・機関ごとに、計算日が最も新しい報告の割合（計算日が同じなら後の公表日のもの）。
  割合が 0.5% 未満の報告は「0.5% を下回った」という終了の報告なので、その機関は外す
- 書き足すのは大引け後の全体の更新だけ（build.py --record）。記録するたびに JPX に載っている
  ファイル（約6営業日分）を見て、まだ無い日を取って埋める。最初の回で、その時点の約6日分が入る
- 冪等: ファイル名が公表日なので、同じ日を二度書かない。読めないファイルは書かずに飛ばす
- 公開リポジトリに置くので、画面のデータと同じ合言葉で暗号化する
- 機関名は全角・半角と空白の違いをならしてから突き合わせる（表記の揺れで同じ機関を二重に数えないように）
- 株数（2026-12-09 から）: 報告の「空売り残高数量」も残す（形式 v2）。それより前に書いた日（v1、割合だけ）は、
  JPX にまだそのファイルが載っていれば、記録のときに取り直して株数つきに書き直す。載っていなければ株数は無いまま
- 株数の無い報告や、直近の報告の株数（ファイルに載っていない）は、同じ銘柄の株数つきの報告から発行済株式数を
  逆算して、割合 × 発行済株式数で概算する（approx。画面では「約」をつける）。逆算できなければ出さない
"""
import logging
import os
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

import fetch
import secure

logger = logging.getLogger(__name__)

DIR = Path(__file__).resolve().parent / "short_positions"
VERSION = 2              # 2 = 株数つき（2026-12-09〜）。1 = 割合だけ（読むのはどちらも）
JST = timezone(timedelta(hours=9))
END = 0.005              # これ未満の割合の報告は、0.5% を下回ったという終了の報告
SERIES_DAYS = 250        # 銘柄詳細に送る推移の日数（公表日で約1年）
WARMUP = 5               # 記録の最初の5日分は推移に出さない。ためる前の報告が無いので、報告がたまるにつれて
                         # 合計が増えて見えるだけ（2026-12-01〜08 の6日分では、3656 が 4.34% → 14.79%）
COLUMNS = ["code", "holder", "calc_date", "ratio", "prev_ratio", "shares"]


def holder_key(name: str) -> str:
    """機関名の突き合わせ用（全角・半角、空白の違いをならす）。"""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", str(name))).strip().casefold()


def path_of(folder: Path, day: str) -> Path:
    return Path(folder) / f"{day}.bin"


def days(folder: Path) -> list[str]:
    folder = Path(folder)
    return sorted(p.stem for p in folder.glob("????-??-??.bin")) if folder.exists() else []


def _shares_of(r) -> int | None:
    v = getattr(r, "shares", None)
    return None if v is None or pd.isna(v) else int(v)


def save(folder: Path, day: str, df: pd.DataFrame, key: bytes, source: str | None = None,
         overwrite: bool = False) -> bool:
    """1日分（その日のファイルに載った報告）を書く。もうある（overwrite でなければ）・報告が1件も無いときは
    何もせず False。"""
    path = path_of(folder, day)
    if (path.exists() and not overwrite) or df is None or df.empty:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [[r.code, r.holder, r.calc_date.strftime("%Y-%m-%d"), float(r.ratio),
             None if pd.isna(r.prev_ratio) else float(r.prev_ratio), _shares_of(r)] for r in df.itertuples()]
    doc = {"v": VERSION, "date": day, "rows": rows, "source": source,
           "saved": datetime.now(JST).strftime("%Y-%m-%d %H:%M")}
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(secure.seal(doc, key))
    os.replace(tmp, path)
    logger.info("short positions: saved %s (%d reports)", day, len(rows))
    return True


def load(folder: Path, key: bytes) -> dict[str, pd.DataFrame]:
    """{公表日: 報告の表}（古い順）。読めないファイルは飛ばす。"""
    out = {}
    for day in days(folder):
        try:
            doc = secure.open_sealed(path_of(folder, day).read_bytes(), key)
            if doc.get("v") not in (1, VERSION) or doc.get("date") != day:
                raise ValueError(f"形式が違います（v={doc.get('v')}, date={doc.get('date')}）")
            rows = [list(r) + [None] * (len(COLUMNS) - len(r)) for r in doc["rows"]]   # v1 は株数が無い
            df = pd.DataFrame(rows, columns=COLUMNS)
            df["calc_date"] = pd.to_datetime(df["calc_date"])
            df["prev_ratio"] = pd.to_numeric(df["prev_ratio"], errors="coerce")
            df["shares"] = pd.to_numeric(df["shares"], errors="coerce")
            df.attrs["v"] = doc.get("v")
            out[day] = df
        except Exception as e:
            logger.warning("short positions: %s を読めませんでした（%s: %s）。飛ばします", day, type(e).__name__, e)
    return out


def _version(folder: Path, day: str, key: bytes):
    try:
        return secure.open_sealed(path_of(folder, day).read_bytes(), key).get("v")
    except Exception:
        return None


def record(folder: Path, key: bytes) -> dict:
    """JPX に載っているファイルのうち、まだ無い公表日のものを取って残す。戻り値は実行記録用の要約。

    株数の無い形式（v1）で書いた日が JPX にまだ載っていれば、取り直して株数つきに書き直す（upgraded）。
    ページを読めない・ファイルを読めないものは failed に入れて飛ばす（公開は止めない）。
    """
    have = set(days(folder))
    saved, failed, upgraded = [], {}, []
    try:
        links = fetch.short_position_links()
    except Exception as e:
        logger.warning("short positions: 一覧を読めませんでした（%s）", e)
        return {"saved": [], "failed": {"list": str(e)[:200]}, "days": len(have),
                "first": min(have, default=None), "last": max(have, default=None)}
    for day, url in sorted(links.items()):
        old = day in have
        if old and _version(folder, day, key) != 1:
            continue
        try:
            df = fetch.fetch_short_position_file(url)
            if old and df["shares"].isna().all():
                continue                      # 取り直しても株数が無ければ書き直さない
            if save(folder, day, df, key, url, overwrite=old):
                (upgraded if old else saved).append(day)
                have.add(day)
        except Exception as e:
            failed[day] = str(e)[:200]
            logger.warning("short positions: %s を取れませんでした（%s）", day, e)
    out = {"saved": saved, "failed": failed, "days": len(have),
           "first": min(have, default=None), "last": max(have, default=None)}
    if upgraded:
        out["upgraded"] = upgraded
    return out


def _pt(x: float) -> float:
    """割合（0.0083）をパーセント（0.83）に。報告は小数4桁なので、2桁で丸めれば元の値どおり。"""
    return round(float(x) * 100, 2)


def replay(hist: dict[str, pd.DataFrame]):
    """公表日の順に報告を当てはめて、(最後の残高 {(code, 機関): 報告}, 公表日ごとの銘柄の合計) を返す。

    合計は {公表日: {code: 割合}}。その時点までに報告が1度でもあった銘柄だけが入る（全機関が終了なら 0）。
    """
    state: dict[tuple, dict] = {}
    totals: dict[str, dict] = {}
    tot: dict[str, float] = {}           # いまの合計。報告が来た分だけ足し引きする
    held = lambda x: x["ratio"] if x["ratio"] >= END else 0.0   # noqa: E731
    for day in sorted(hist):
        df = hist[day]
        for r in df.sort_values("calc_date", kind="stable").itertuples():
            k = (r.code, holder_key(r.holder))
            old = state.get(k)
            if old is None or r.calc_date >= old["calc_date"]:
                new = {"code": r.code, "holder": r.holder, "calc_date": r.calc_date, "ratio": float(r.ratio),
                       "prev_ratio": None if pd.isna(r.prev_ratio) else float(r.prev_ratio),
                       "shares": _shares_of(r), "day": day}
                tot[r.code] = tot.get(r.code, 0.0) - (held(old) if old else 0.0) + held(new)
                state[k] = new
        # 足し引きの端数で 0 が -1e-17 にならないよう、報告の桁（小数4桁）で丸める
        totals[day] = {c: round(v, 6) for c, v in tot.items()}
    return state, totals


def outstanding(state: dict, hist: dict[str, pd.DataFrame]) -> dict[str, float]:
    """銘柄ごとの発行済株式数の推定（株数 ÷ 割合）。株数の概算に使う。

    割合は小数4桁に丸めてあるので、割合の大きい報告ほど誤差が小さい。いまの残高の報告を先に、
    無ければ履歴の中の報告から、割合が最も大きいものを使う。0.5% 未満の報告は使わない。
    """
    best: dict[str, tuple[float, float]] = {}
    for x in state.values():
        if x["shares"] and x["ratio"] >= END and x["ratio"] > best.get(x["code"], (0.0, 0.0))[0]:
            best[x["code"]] = (x["ratio"], x["shares"] / x["ratio"])
    for day in sorted(hist, reverse=True):
        df = hist[day]
        for r in df[df["shares"].notna() & (df["ratio"] >= END)].itertuples():
            if r.code not in best:
                best[r.code] = (float(r.ratio), float(r.shares) / float(r.ratio))
    return {c: v for c, (_, v) in best.items()}


def _shares_or_estimate(shares, ratio: float, est: float | None) -> tuple[int | None, bool]:
    """(株数, 概算か)。株数があればそのまま。無ければ 割合 × 発行済株式数の推定。どちらも無ければ (None, False)。"""
    if shares is not None and not pd.isna(shares):
        return int(shares), False
    if est is None:
        return None, False
    return int(round(float(ratio) * est)), True


def latest_changes(df: pd.DataFrame, prior: dict | None = None,
                   est: dict[str, float] | None = None) -> dict[str, list[dict]]:
    """1日分の報告から、銘柄ごとに機関ごとの増減。
    {code: [{holder, ratio, prev, change, calc_date, first, end, shares, shares_change, shares_approx}]}。

    同じ機関がその日のファイルに2回載っていれば、最も古い報告の「直近の割合」から最も新しい報告の割合まで。
    直近の割合が無い（0.5% に届いて初めての報告）は、前を 0 とみなす。
    株数の増減: 直近の報告の株数はファイルに無いので、その報告がこのアプリの記録（prior。前の公表日までの残高）に
    株数つきで残っていればそれを使う（実数）。無ければ 直近の割合 × 発行済株式数の推定（概算）。
    """
    out: dict[str, list[dict]] = {}
    if df is None or df.empty:
        return out
    prior = prior or {}
    est = est or {}
    s = df.assign(k=df["holder"].map(holder_key)).sort_values("calc_date", kind="stable")
    for (code, k), x in s.groupby(["code", "k"], sort=False):
        first, last = x.iloc[0], x.iloc[-1]
        prev = None if pd.isna(first["prev_ratio"]) else float(first["prev_ratio"])
        now_sh, now_ap = _shares_or_estimate(last["shares"], last["ratio"], est.get(code))
        if prev is None:
            prev_sh, prev_ap = 0, False
        else:
            p = prior.get((code, k))
            if p and p["shares"] is not None and abs(p["ratio"] - prev) < 1e-9:
                prev_sh, prev_ap = p["shares"], False
            else:
                prev_sh, prev_ap = _shares_or_estimate(None, prev, est.get(code))
        out.setdefault(code, []).append({
            "holder": last["holder"], "ratio": _pt(last["ratio"]), "prev": None if prev is None else _pt(prev),
            "change": round(_pt(last["ratio"]) - _pt(prev or 0.0), 2),
            "calc_date": last["calc_date"].strftime("%Y-%m-%d"),
            "first": prev is None, "end": float(last["ratio"]) < END,
            "shares": now_sh,
            "shares_change": None if now_sh is None or prev_sh is None else now_sh - prev_sh,
            "shares_approx": now_ap or prev_ap,
        })
    return out


def for_screen(hist: dict[str, pd.DataFrame], codes) -> tuple[dict | None, dict]:
    """一覧（shorts）と、銘柄ごとの内訳と推移。履歴が1日も無ければ (None, {})。

    一覧・内訳はこのアプリの対象の銘柄（codes）だけ。ETF などは数だけ excluded に出す。
    """
    if not hist:
        return None, {}
    codes = set(codes)
    state, totals = replay(hist)
    day_list = sorted(hist)
    last_day = day_list[-1]
    last_df = hist[last_day]
    prior, _ = replay({d: hist[d] for d in day_list[:-1]})
    est = outstanding(state, hist)
    # 増減に数えるのは、残高に使われた報告だけ（遅れて届いた古い計算日の報告は、残高にも増減にも使わない）
    current = {k for k, x in state.items() if x["day"] == last_day}
    used = [(c, holder_key(h)) in current for c, h in zip(last_df["code"], last_df["holder"])]
    changes = latest_changes(last_df[used], prior, est)
    active: dict[str, list[dict]] = {}
    for x in state.values():
        if x["ratio"] >= END:
            active.setdefault(x["code"], []).append(x)
    calc_last = max(df["calc_date"].max() for df in hist.values())

    rows, details = [], {}
    shown = set(active) | set(changes)
    warm = set(day_list[:WARMUP])
    tail = [d for d in day_list if d not in warm][-SERIES_DAYS:]
    for code in sorted(shown):
        if code not in codes:
            continue
        held = sorted(active.get(code, []), key=lambda x: -x["ratio"])
        total = round(sum(_pt(x["ratio"]) for x in held), 2)
        hs = [_shares_or_estimate(x["shares"], x["ratio"], est.get(code)) for x in held]
        sh_total = None if any(v is None for v, _ in hs) else sum(v for v, _ in hs)
        sh_approx = sh_total is not None and any(a for _, a in hs)
        ch = changes.get(code)
        change = round(sum(c["change"] for c in ch), 2) if ch else None
        sh_change = (None if not ch or any(c["shares_change"] is None for c in ch)
                     else sum(c["shares_change"] for c in ch))
        sh_change_approx = sh_change is not None and any(c["shares_approx"] for c in ch)
        movers = sorted(ch or [], key=lambda c: -abs(c["change"]))
        rows.append([code, total, len(held), change, [c["holder"] for c in movers][:3], len(movers),
                     sh_total, sh_approx, sh_change, sh_change_approx])
        details[code] = {
            "total": total,
            "shares": sh_total, "shares_approx": sh_approx,
            "holders": [{"holder": x["holder"], "ratio": _pt(x["ratio"]), "calc_date": x["calc_date"].strftime("%Y-%m-%d"),
                         "prev": None if x["prev_ratio"] is None else _pt(x["prev_ratio"]), "day": x["day"],
                         "shares": v, "shares_approx": a} for x, (v, a) in zip(held, hs)],
            "latest": movers,       # 直近の公表日に載った報告（終了の報告も）
            "series": {"dates": tail, "values": [None if code not in totals[d] else round(totals[d][code] * 100, 2)
                                                for d in tail]},
        }
    excluded = len({c for c in shown if c not in codes})
    doc = {
        "first": day_list[0],                 # 記録の始まり（公表日）
        "last": last_day,                     # 最も新しい公表日
        "days": len(day_list),
        "calc_last": calc_last.strftime("%Y-%m-%d"),
        "latest": {"date": last_day, "reports": int(len(last_df)),
                   "calc_from": last_df["calc_date"].min().strftime("%Y-%m-%d"),
                   "calc_to": last_df["calc_date"].max().strftime("%Y-%m-%d")},
        "excluded": excluded,
        "series_from": tail[0] if tail else None,   # 推移を出し始める公表日（最初の WARMUP 日分は出さない）
        # [code, 合計（%）, 機関数, 直近の公表日の増減（ポイント。報告が無ければ None）, 増減した機関名（3つまで）, 増減した機関数,
        #  合計の株数（出せなければ None）, 株数に概算を含むか, 直近の公表日の株数の増減, 増減に概算を含むか]
        "columns": ["code", "total", "holders", "change", "movers", "n_movers",
                    "shares", "shares_approx", "shares_change", "shares_change_approx"],
        "rows": rows,
    }
    return doc, details


def reseal(folder: Path, old_key: bytes, new_key: bytes) -> int:
    """合言葉を変えるときに、残っている履歴を新しい鍵で暗号化し直す（全部を開けることを先に確かめる）。"""
    blobs = {day: secure.open_bytes(path_of(folder, day).read_bytes(), old_key) for day in days(folder)}
    for day, raw in blobs.items():
        tmp = path_of(folder, day).with_suffix(".tmp")
        tmp.write_bytes(secure.seal_bytes(raw, new_key))
        os.replace(tmp, path_of(folder, day))
    return len(blobs)


if __name__ == "__main__":
    # 合言葉を変えるとき（手元で1回だけ。margin_history.py --reseal と一緒に）:
    #   MOMENTUM_PASSPHRASE_OLD=古い合言葉 MOMENTUM_PASSPHRASE=新しい合言葉 python pipeline/short_positions.py --reseal
    import sys
    if sys.argv[1:] != ["--reseal"]:
        sys.exit("使い方: python pipeline/short_positions.py --reseal（環境変数 MOMENTUM_PASSPHRASE_OLD と MOMENTUM_PASSPHRASE）")
    cfg = secure.load_config()
    n = reseal(DIR, secure.derive_key(os.environ["MOMENTUM_PASSPHRASE_OLD"], cfg),
               secure.derive_key(os.environ["MOMENTUM_PASSPHRASE"], cfg))
    print(f"{n} 日分を新しい合言葉で暗号化し直しました。コミットして push してください")
