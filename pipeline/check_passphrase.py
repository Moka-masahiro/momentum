"""合言葉の変更前に、履歴を移し直せるか全件をメモリー内で検証する。

元の履歴・設定・公開データには書き込まない。ログには件数と成否だけを出す。
"""
import json
import os
import secrets
import sys
from collections import Counter
from pathlib import Path

import secure

ROOT = Path(__file__).resolve().parent
HISTORIES = ("disclosure_history", "margin_history", "short_history", "short_positions", "flag_history")


class CheckError(Exception):
    """利用者に表示してよい、秘密やデータの中身を含まないメッセージ。"""


def check_candidate(current: str, candidate: str) -> None:
    if len(current) < 8:
        raise CheckError("現在の合言葉を利用できません。")
    if not candidate:
        raise CheckError("MOMENTUM_PASSPHRASE_NEXT が未登録です。現在の設定は変更していません。")
    if len(candidate) < 8 or not candidate.strip() or "\n" in candidate or "\r" in candidate:
        raise CheckError("新しい合言葉は改行のない8文字以上にしてください。")
    if candidate == current:
        raise CheckError("新しい合言葉には現在と異なるものを指定してください。")


def prepare(root: Path, old_key: bytes, new_key: bytes) -> dict[Path, bytes]:
    """5種類の履歴を検証し、新しい鍵で暗号化した内容だけを返す。失敗時は一件も返さない。"""
    if old_key == new_key:
        raise CheckError("同じ鍵への移行はできません。")
    staged = {}
    for name in HISTORIES:
        folder = root / name
        files = sorted(folder.glob("*.bin"))
        if not files or folder.is_symlink():
            raise CheckError(f"{name} の履歴を確認できません。")
        for path in files:  # 空売り比率は日次と月次の両方を含む
            if path.is_symlink() or not path.is_file():
                raise CheckError(f"{name} に通常のファイル以外の項目があります。")
            try:
                original = secure.open_bytes(path.read_bytes(), old_key)
                sealed = secure.seal_bytes(original, new_key)
                if secure.open_bytes(sealed, new_key) != original:
                    raise ValueError
            except Exception:
                raise CheckError(f"{name} で移行前後の一致を確認できません。処理を中止しました。") from None
            staged[path] = sealed
    return staged


def main() -> int:
    current = os.environ.get("MOMENTUM_PASSPHRASE", "")
    trial = os.environ.get("CHECK_MODE") == "trial"
    candidate = secrets.token_urlsafe(32) if trial else os.environ.get("MOMENTUM_PASSPHRASE_NEXT", "")
    print("一時的な合言葉での予行演習" if trial else "MOMENTUM_PASSPHRASE_NEXT での移行確認")
    try:
        check_candidate(current, candidate)
        # 設定が欠けていても新規作成しない。
        cfg = json.loads(secure.CONFIG.read_text(encoding="utf-8"))
        staged = prepare(ROOT, secure.derive_key(current, cfg), secure.derive_key(candidate, cfg))
    except CheckError as e:
        print(e, file=sys.stderr)
        return 1
    except Exception:
        print("設定を読み込めないため確認を中止しました。", file=sys.stderr)
        return 1
    for name, count in Counter(path.parent.name for path in staged).items():
        print(f"{name}: {count}")
    print(f"検証完了。全{len(staged)}件が一致しました。合言葉の切り替えと公開は行っていません。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
