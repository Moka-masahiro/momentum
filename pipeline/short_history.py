"""空売り比率の履歴（JPX「空売り集計」の東証全体の数字を、1日1ファイルでリポジトリに残す）。

JPX の日次の PDF（YYMMDD-m.pdf）は直近6日分ほどしか載らない。推移を見せるには自分で残すしかないので、
信用残の履歴（margin_history.py）と同じ方式で残す。

    pipeline/short_history/2026-12-08.bin   売買日ごとに1つ（日次）
    pipeline/short_history/2026-11.bin      月ごとに1つ（月次。その月の合計。01.html に載る）

中身は a（実注文）・b（空売り 価格規制あり）・c（空売り 価格規制なし）・d（合計）の金額（百万円）。
比率 = (b + c) / d は読むときに計算する（元の数字を残しておけば、あとで別の比率も出せる）。

- 書き足すのは大引け後の全体の更新だけ（build.py --record）。昼の更新・開示だけの更新は読むだけ
- 公表は 16:30〜16:45 ごろ。17:18 の回でまだ載っていなければ、失敗にせず飛ばす（次の回が載っている日を埋める）
- 冪等: ファイル名が日付（月）なので、同じ日を二度書かない。a+b+c が d に合わない PDF は書かない
- 取り逃しに強い: 記録するたびに JPX に載っている日次（約6日分）と月次を見て、まだ無いものを取って埋める
- 公開リポジトリに置くので、画面のデータと同じ合言葉で暗号化する
"""
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import fetch
import secure

logger = logging.getLogger(__name__)

DIR = Path(__file__).resolve().parent / "short_history"
VERSION = 1
JST = timezone(timedelta(hours=9))
FIELDS = ("a", "b", "c", "d")
SERIES_DAYS = 250        # 画面に送る推移の日数（それより古い分はファイルに残るだけ）


def path_of(folder: Path, name: str) -> Path:
    return Path(folder) / f"{name}.bin"


def names(folder: Path) -> tuple[list[str], list[str]]:
    """残っている (日次の日付, 月次の月)（古い順）。"""
    folder = Path(folder)
    if not folder.exists():
        return [], []
    return (sorted(p.stem for p in folder.glob("????-??-??.bin")),
            sorted(p.stem for p in folder.glob("????-??.bin")))


def save(folder: Path, name: str, row: dict, key: bytes, source: str | None = None) -> bool:
    """1日（1か月）分を書く。もうあれば何もせず False。"""
    path = path_of(folder, name)
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = {"v": VERSION, "name": name, **{k: int(row[k]) for k in FIELDS}, "source": source,
           "saved": datetime.now(JST).strftime("%Y-%m-%d %H:%M")}
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(secure.seal(doc, key))
    os.replace(tmp, path)
    logger.info("short history: saved %s (%.1f%%)", name, fetch.short_selling_ratio(row))
    return True


def load(folder: Path, key: bytes) -> dict:
    """{"daily": {日付: {a,b,c,d}}, "monthly": {月: {a,b,c,d}}}。読めないファイルは飛ばす。"""
    out = {"daily": {}, "monthly": {}}
    days, months = names(folder)
    for kind, items in (("daily", days), ("monthly", months)):
        for name in items:
            try:
                doc = secure.open_sealed(path_of(folder, name).read_bytes(), key)
                if doc.get("v") != VERSION or doc.get("name") != name:
                    raise ValueError(f"形式が違います（v={doc.get('v')}, name={doc.get('name')}）")
                out[kind][name] = {k: doc[k] for k in FIELDS}
            except Exception as e:
                logger.warning("short history: %s を読めませんでした（%s: %s）。飛ばします", name, type(e).__name__, e)
    return out


def record(folder: Path, key: bytes) -> dict:
    """JPX に載っている日次・月次のうち、まだ無いものを取って残す。戻り値は実行記録用の要約。

    ページを読めない・PDF を読めないものは failed に入れて飛ばす（公開は止めない）。
    その日の分がまだ載っていなければ、何も書かずに終わる（失敗ではない）。
    """
    have_days, have_months = (set(x) for x in names(folder))
    saved, failed = [], {}
    for kind, have in (("daily", have_days), ("monthly", have_months)):
        try:
            links = fetch.short_selling_links(kind)
        except Exception as e:
            failed[f"{kind}_list"] = str(e)
            logger.warning("short history: %s の一覧を読めませんでした（%s）", kind, e)
            continue
        for name, url in links.items():
            if name in have:
                continue
            try:
                row = fetch.fetch_short_selling_pdf(url)
                if kind == "daily" and row.get("printed") and row["printed"] != name:
                    raise ValueError(f"PDF の日付が合いません（{row['printed']}）")
                if save(folder, name, row, key, url):
                    saved.append(name)
                    have.add(name)
            except Exception as e:
                failed[name] = str(e)
                logger.warning("short history: %s を取れませんでした（%s）", name, e)
    return {"saved": sorted(saved), "failed": failed, "days": len(have_days), "months": len(have_months),
            "first": min(have_days) if have_days else None, "last": max(have_days) if have_days else None}


def _r(x: float, nd: int = 1) -> float:
    """JPX の PDF と同じ小数1桁（2桁で丸めてから画面で1桁にすると、36.349 → 36.35 → 36.4 と二度丸めになる）。"""
    return round(float(x), nd)


def for_screen(hist: dict) -> dict | None:
    """ホームの「空売り比率」用。日次が1日も無ければ None。

    - 最新日の比率と、その前に残っている日の比率（前日差）。日付も添える（取り逃した日があれば前日ではない）
    - 残っている日の推移（直近 SERIES_DAYS 日）
    - 月ごとの比率は、最新日の年のもの。その年の月次がまだ無い（1月）ときは前の年
    """
    daily = hist.get("daily") or {}
    if not daily:
        return None
    days = sorted(daily)
    ratios = {d: fetch.short_selling_ratio(daily[d]) for d in days}
    last = days[-1]
    prev = days[-2] if len(days) > 1 else None
    monthly = hist.get("monthly") or {}
    year = last[:4]
    months = sorted(m for m in monthly if m[:4] == year)
    if not months:
        year = str(int(year) - 1)
        months = sorted(m for m in monthly if m[:4] == year)
    month_rows = [{"month": m, "ratio": _r(fetch.short_selling_ratio(monthly[m]))} for m in months]
    tail = days[-SERIES_DAYS:]
    return {
        "date": last,
        "ratio": _r(ratios[last]),
        "prev_date": prev,
        "prev_ratio": _r(ratios[prev]) if prev else None,
        # 前日差は、画面に出す小数1桁どうしの差（並べた数字と食い違わないように）
        "change": _r(_r(ratios[last]) - _r(ratios[prev])) if prev else None,
        "days": len(days),
        "first": days[0],
        "series": {"dates": tail, "values": [_r(ratios[d], 2) for d in tail]},
        "year": int(year) if month_rows else None,
        "months": month_rows,
        "month_min": min((x["ratio"] for x in month_rows), default=None),
        "month_max": max((x["ratio"] for x in month_rows), default=None),
    }
