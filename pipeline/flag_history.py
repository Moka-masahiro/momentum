"""規制・注意の対象の履歴（JPX「日々公表銘柄等信用取引残高」の印を、申込日ごとに1ファイルで残す）。

画面の「新規」（その日に新しく対象になった銘柄）を出すには、前の日の対象が要る。JPX のページには
最新の1日分しか載らない（2026-12-08 に確認）ので、自分で残す。中身は銘柄コードと印の文字列だけで小さい。

    pipeline/flag_history/2026-12-07.bin   申込日ごとに1つ（JPX のファイルに載った全行。ETF なども）

印: 規＝規制、日＝日々公表、監＝売買監理、株＝日証金の貸株申込制限、喚＝日証金の貸株注意喚起、○＝取引所の注意喚起

- 書き足すのは大引け後の全体の更新だけ（build.py --record）。その回に取得した分を書く（新しい取得はしない）
- **遡れない**: JPX に1日分しか無いので、大引け後の更新が成功しなかった日は抜ける。そのときの「新規」は、
  残っている中で最も新しい前の申込日と比べる（画面にその日付を出す）
- 新規の判定は、銘柄と印の組ごと（前の日に「日」だけだった銘柄に「規」が付けば、「規」が新規）
- 冪等: ファイル名が申込日なので、同じ日を二度書かない
- 公開リポジトリに置くので、画面のデータと同じ合言葉で暗号化する
"""
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

import secure

logger = logging.getLogger(__name__)

DIR = Path(__file__).resolve().parent / "flag_history"
VERSION = 1
JST = timezone(timedelta(hours=9))
MARKS = "規日監株喚○"


def path_of(folder: Path, day: str) -> Path:
    return Path(folder) / f"{day}.bin"


def days(folder: Path) -> list[str]:
    folder = Path(folder)
    return sorted(p.stem for p in folder.glob("????-??-??.bin")) if folder.exists() else []


def as_dict(df: pd.DataFrame | None) -> dict[str, str]:
    """fetch.parse_margin_flags の表を {code: 印} に。"""
    if df is None or df.empty:
        return {}
    return {str(c): str(f) for c, f in zip(df["code"], df["flags"])}


def save(folder: Path, day: str, rows: dict[str, str], key: bytes) -> bool:
    path = path_of(folder, day)
    if path.exists() or not rows:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = {"v": VERSION, "date": day, "rows": rows, "saved": datetime.now(JST).strftime("%Y-%m-%d %H:%M")}
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(secure.seal(doc, key))
    os.replace(tmp, path)
    logger.info("flag history: saved %s (%d stocks)", day, len(rows))
    return True


def load(folder: Path, key: bytes) -> dict[str, dict[str, str]]:
    """{申込日: {code: 印}}（古い順）。読めないファイルは飛ばす。"""
    out = {}
    for day in days(folder):
        try:
            doc = secure.open_sealed(path_of(folder, day).read_bytes(), key)
            if doc.get("v") != VERSION or doc.get("date") != day:
                raise ValueError(f"形式が違います（v={doc.get('v')}, date={doc.get('date')}）")
            out[day] = dict(doc["rows"])
        except Exception as e:
            logger.warning("flag history: %s を読めませんでした（%s: %s）。飛ばします", day, type(e).__name__, e)
    return out


def record(folder: Path, key: bytes, current: pd.DataFrame | None, day: str | None) -> dict:
    """その回に取得した分を書く。取得できていなければ何もしない。戻り値は実行記録用の要約。"""
    saved = []
    if day and save(folder, day, as_dict(current), key):
        saved.append(day)
    have = days(folder)
    return {"saved": saved, "days": len(have), "first": have[0] if have else None, "last": have[-1] if have else None}


def for_screen(hist: dict[str, dict[str, str]], current: pd.DataFrame | None, day: str | None, codes) -> dict | None:
    """一覧（flags）。その回に取得した分（無ければ履歴の最新日）を、その前に残っている申込日と比べる。

    一覧と件数はこのアプリの対象の銘柄（codes）だけ。ETF などは数だけ excluded に出す。
    """
    merged = dict(hist)
    cur = as_dict(current)
    if day and cur:
        merged[day] = cur
    if not merged:
        return None
    date = day if day and cur else max(merged)
    rows = merged[date]
    older = [d for d in merged if d < date]
    prev_date = max(older) if older else None
    prev = merged.get(prev_date, {}) if prev_date else {}
    codes = set(codes)
    items = []
    for code in sorted(rows):
        if code not in codes:
            continue
        marks = rows[code]
        new = "".join(m for m in marks if m not in prev.get(code, "")) if prev_date else ""
        items.append([code, marks, new])
    gone = sorted(c for c in prev if c in codes and c not in rows) if prev_date else []
    return {
        "date": date,                  # 申込日
        "prev_date": prev_date,        # 比べた前の申込日（無ければ「新規」は出せない）
        "days": len(merged),
        "first": min(merged),
        "counts": {m: sum(m in x[1] for x in items) for m in MARKS},
        "new_counts": {m: sum(m in x[2] for x in items) for m in MARKS},
        "excluded": sum(c not in codes for c in rows),
        "gone": len(gone),             # 前の申込日にあって、この日に無くなった銘柄の数
        "columns": ["code", "flags", "new"],
        "items": items,
    }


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
    #   MOMENTUM_PASSPHRASE_OLD=古い合言葉 MOMENTUM_PASSPHRASE=新しい合言葉 python pipeline/flag_history.py --reseal
    import sys
    if sys.argv[1:] != ["--reseal"]:
        sys.exit("使い方: python pipeline/flag_history.py --reseal（環境変数 MOMENTUM_PASSPHRASE_OLD と MOMENTUM_PASSPHRASE）")
    cfg = secure.load_config()
    n = reseal(DIR, secure.derive_key(os.environ["MOMENTUM_PASSPHRASE_OLD"], cfg),
               secure.derive_key(os.environ["MOMENTUM_PASSPHRASE"], cfg))
    print(f"{n} 日分を新しい合言葉で暗号化し直しました。コミットして push してください")
