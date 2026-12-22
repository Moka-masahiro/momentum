"""合言葉の移行確認に使うテスト。実際の合言葉・履歴は使わない。"""
import base64
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from cryptography.exceptions import InvalidTag

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import check_passphrase as check  # noqa: E402
import secure  # noqa: E402
import rotate_passphrase as rotate  # noqa: E402


class TestPassphraseCheck(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cfg = {"salt": "AAAAAAAAAAAAAAAAAAAAAA==", "iterations": 1000}
        self.config = self.root / "crypto.json"
        self.config.write_text(json.dumps(self.cfg), encoding="utf-8")
        self.current = "移行テスト用・元の合言葉"
        self.candidate = "移行テスト用・次の合言葉"
        self.old = secure.derive_key(self.current, self.cfg)
        self.new = secure.derive_key(self.candidate, self.cfg)
        for name in check.HISTORIES:
            folder = self.root / name
            folder.mkdir()
            (folder / "2026-12-22.bin").write_bytes(secure.seal({"history": name}, self.old))
        self.month = self.root / "short_history" / "2026-11.bin"
        self.month.write_bytes(secure.seal({"month": 11}, self.old))

    def snapshot(self):
        return {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

    def run_check(self, mode, candidate):
        before = self.snapshot()
        env = {"MOMENTUM_PASSPHRASE": self.current, "CHECK_MODE": mode, "MOMENTUM_PASSPHRASE_NEXT": candidate}
        log = io.StringIO()
        with (patch.dict(os.environ, env), patch.object(check, "ROOT", self.root),
              patch.object(secure, "CONFIG", self.config), redirect_stdout(log), redirect_stderr(log)):
            result = check.main()
        self.assertEqual(before, self.snapshot())
        self.assertNotIn(self.current, log.getvalue())
        self.assertNotIn(self.candidate, log.getvalue())
        return result

    def test_every_history_including_months_is_preserved(self):
        before = self.snapshot()
        staged = check.prepare(self.root, self.old, self.new)
        self.assertEqual(set(staged), set(before) - {self.config})
        for path, data in staged.items():
            self.assertEqual(secure.open_sealed(before[path], self.old), secure.open_sealed(data, self.new))
        self.assertEqual(before, self.snapshot())

    def test_only_trial_can_use_an_ephemeral_passphrase(self):
        self.assertEqual(self.run_check("trial", ""), 0)
        self.assertEqual(self.run_check("next", self.candidate), 0)
        for bad in ("", "short", "         ", "a line\nanother", self.current):
            self.assertEqual(self.run_check("next", bad), 1)

    def test_unreadable_history_aborts_without_writing(self):
        self.month.write_bytes(secure.seal({"month": 11}, self.new))
        self.assertEqual(self.run_check("next", self.candidate), 1)

    def test_missing_history_aborts_without_writing(self):
        (self.root / "flag_history").rename(self.root / "missing")
        self.assertEqual(self.run_check("next", self.candidate), 1)

    def test_switch_preserves_history_and_selects_the_new_secret_once(self):
        old, new = rotate.SLOTS
        (self.root / rotate.SLOT_FILE).write_text(old)
        self.assertEqual(rotate.slots(self.root, ""), (old, new, old))
        self.assertEqual(rotate.slots(self.root, new), (old, new, new))
        before = self.snapshot()
        self.assertEqual(rotate.stage(self.root, new, self.current, self.candidate), 6)
        for path, data in before.items():
            if path.suffix == ".bin":
                self.assertEqual(secure.open_bytes(data, self.old), secure.open_bytes(path.read_bytes(), self.new))
        self.assertEqual(rotate.slots(self.root, "keep"), (new, old, new))
        with self.assertRaises(check.CheckError):
            rotate.stage(self.root, new, self.current, self.candidate)

    def test_invalid_or_incomplete_switch_does_not_write(self):
        old, new = rotate.SLOTS
        (self.root / rotate.SLOT_FILE).write_text(old)
        self.month.write_bytes(b"broken")
        before = self.snapshot()
        for target in ("keep", "unknown", old, new):
            with self.assertRaises(check.CheckError):
                rotate.stage(self.root, target, self.current, self.candidate)
            self.assertEqual(self.snapshot(), before)

    def test_verify_delivery_and_cache(self):
        old, new = rotate.SLOTS
        (self.root / rotate.SLOT_FILE).write_text(old)
        rotate.stage(self.root, new, self.current, self.candidate)
        status = dict(built="2026-12-22 17:25", session="close", as_of="2026-12-22", kept="kept-1", files=1)
        (self.root / "last_run.json").write_text(json.dumps(status))
        (self.root / "cache").mkdir()
        (self.root / "cache/kept.bin").write_bytes(secure.seal_bytes(b"snapshot", self.new))
        site = self.root / "pages"
        site.mkdir()
        proof = secure.seal({"ok": True, "as_of": status["as_of"]}, self.new)
        meta = dict(self.cfg, built=status["built"], check=base64.b64encode(proof).decode())
        (site / "meta.json").write_text(json.dumps(meta))
        (site / "home.bin").write_bytes(secure.seal({"as_of": status["as_of"]}, self.new))
        self.assertEqual(rotate.verify(self.root, site, new, self.candidate), (6, 1))
        for path in (site / "home.bin", self.month, self.root / "cache/kept.bin"):
            original = path.read_bytes()
            path.write_bytes(secure.seal({"wrong": True}, self.old))
            with self.assertRaises(InvalidTag):
                rotate.verify(self.root, site, new, self.candidate)
            path.write_bytes(original)

    def test_missing_config_is_not_recreated(self):
        self.config.rename(self.root / "missing")
        self.assertEqual(self.run_check("next", self.candidate), 1)


if __name__ == "__main__":
    unittest.main()
