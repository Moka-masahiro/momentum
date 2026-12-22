"""合言葉の切り替え。Actions の一時作業ツリーでのみ履歴を移し、公開前に読み戻す。

合言葉そのものは GitHub のシークレットに残す。リポジトリに置くのは参照する名前だけ。
"""
import base64
import json
import os
import sys
from pathlib import Path

import secure
from check_passphrase import CheckError, HISTORIES, ROOT, check_candidate, prepare

SLOTS = ("MOMENTUM_PASSPHRASE", "MOMENTUM_PASSPHRASE_NEXT")
SLOT_FILE = "passphrase_slot.txt"


def slots(root: Path, target: str) -> tuple[str, str, str]:
    current = (root / SLOT_FILE).read_text(encoding="utf-8").strip()
    if current not in SLOTS:
        raise CheckError("現在の合言葉の参照先が不明です。")
    other = next(name for name in SLOTS if name != current)
    if target not in ("", "keep", other):
        raise CheckError("無効な切り替え先、または切り替え済みです。")
    return current, other, other if target == other else current


def stage(root: Path, target: str, current: str, candidate: str) -> int:
    active, other, use = slots(root, target)
    if active == use:
        raise CheckError("切り替え先が指定されていません。")
    check_candidate(current, candidate)
    cfg = json.loads((root / "crypto.json").read_text(encoding="utf-8"))
    staged = prepare(root, secure.derive_key(current, cfg), secure.derive_key(candidate, cfg))
    # 全件照合が済むまで書き込まない。失敗した作業ツリーはコミットせずに破棄する。
    for path, data in staged.items():
        path.write_bytes(data)
        if path.read_bytes() != data:
            raise CheckError("履歴の書き込みを確認できません。")
    (root / SLOT_FILE).write_text(other + "\n", encoding="utf-8")
    return len(staged)


def verify(root: Path, site: Path, target: str, passphrase: str) -> tuple[int, int]:
    if slots(root, "keep")[0] != target:
        raise CheckError("合言葉の参照先が一致しません。")
    cfg = json.loads((root / "crypto.json").read_text(encoding="utf-8"))
    key = secure.derive_key(passphrase, cfg)
    status = json.loads((root / "last_run.json").read_text(encoding="utf-8"))
    meta = json.loads((site / "meta.json").read_text(encoding="utf-8"))
    if not status.get("kept") or status.get("session") != "close" or meta["built"] != status["built"]:
        raise CheckError("大引け後の全体更新と取得結果の保存が必要です。")
    if (meta["salt"], meta["iterations"]) != (cfg["salt"], cfg["iterations"]):
        raise CheckError("画面用の設定が一致しません。")
    check = secure.open_sealed(base64.b64decode(meta["check"], validate=True), key)
    if check != {"ok": True, "as_of": status["as_of"]}:
        raise CheckError("画面用の合言葉の確認に失敗しました。")
    secure.open_bytes((root / "cache/kept.bin").read_bytes(), key)
    histories = [p for name in HISTORIES for p in (root / name).glob("*.bin")]
    pages = list(site.rglob("*.bin"))
    if len(pages) != status["files"] or not (site / "home.bin").is_file():
        raise CheckError("画面用のファイルがそろっていません。")
    for path in histories + pages:
        secure.open_sealed(path.read_bytes(), key)
    return len(histories), len(pages)


def main() -> None:
    target = os.environ.get("ACTIVATE", "")
    if sys.argv[1:] == ["select"]:
        current, other, use = slots(ROOT, target)
        # 出力するのは上で列挙したシークレット名だけ。値はこの段階では渡さない。
        print(f"current={current}\nother={other}\nuse={use}")
    elif sys.argv[1:] == ["stage"]:
        n = stage(ROOT, target, os.environ["CURRENT_PASSPHRASE"], os.environ["NEW_PASSPHRASE"])
        print(f"履歴 {n} 件の移行と照合が完了しました。")
    elif sys.argv[1:] == ["verify"]:
        h, p = verify(ROOT, ROOT.parent / "web/dist/data", target, os.environ["MOMENTUM_PASSPHRASE"])
        print(f"履歴 {h} 件・画面 {p} 件と開示更新用の取得結果を読み戻しました。")
    else:
        raise CheckError("select / stage / verify を指定してください。")


if __name__ == "__main__":
    try:
        main()
    except CheckError as e:
        sys.exit(str(e))
    except Exception:
        sys.exit("合言葉の切り替えを中止しました。履歴、設定、取得結果を確認してください。")
