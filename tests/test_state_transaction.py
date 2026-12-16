"""用独立解释器验证操作系统文件锁，并对真实事务逐步注入中断。"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import state_transaction as tx


_WORKER = """
import json, sys
from pathlib import Path
import state_transaction as tx
root = Path(sys.argv[1])
path = root / 'llm-intel-state.json'
for command in sys.stdin:
    try:
        with tx.writer_lock(root):
            tx.recover(root)
            if command.strip() == 'crash':
                def stop(*args):
                    print('prepared', flush=True)
                    input()
                tx._publish = stop
            data = json.loads(path.read_bytes()) if path.exists() else {}
            data[command.strip()] = True
            batch = tx.Batch(root, 'test')
            batch.put(path, json.dumps(data))
            print('locked', flush=True)
            input()
            batch.commit()
        print('done', flush=True)
    except tx.StateError:
        print('busy', flush=True)
"""


class TestStateTransaction(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.state = self.root / "llm-intel-state.json"

    def worker(self):
        proc = subprocess.Popen([sys.executable, "-B", "-c", _WORKER, str(self.root)],
                                cwd=Path(__file__).resolve().parents[1],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

        def close():
            if proc.poll() is None:
                proc.kill()
            proc.communicate(timeout=10)

        self.addCleanup(close)
        return proc

    def send(self, proc, command, expected):
        proc.stdin.write(command + "\n")
        proc.stdin.flush()
        self.assertEqual(proc.stdout.readline().strip(), expected)

    def test_two_process_writers(self):
        first, second = self.worker(), self.worker()
        rounds = int(os.environ.get("TX_RACE_ROUNDS", "1"))
        for i in range(rounds):
            self.send(first, f"a{i}", "locked")
            self.send(second, f"b{i}", "busy")
            self.send(first, "", "done")
            self.send(second, f"b{i}", "locked")
            self.send(second, "", "done")
            first, second = second, first
        self.assertEqual(set(json.loads(self.state.read_bytes())),
                         {f"{k}{i}" for i in range(rounds) for k in "ab"})
        tx.check_clean(self.root)

    def test_killed_writer_releases_lock(self):
        for i in range(int(os.environ.get("TX_KILL_ROUNDS", "1"))):
            self.state.write_text(json.dumps({"round": i}), encoding="utf-8")
            proc = self.worker()
            self.send(proc, "crash", "locked")
            self.send(proc, "", "prepared")
            proc.kill()
            proc.wait(timeout=10)
            with tx.writer_lock(self.root):
                with self.assertRaises(tx.StateError):
                    tx.check_clean(self.root)
                tx.recover(self.root)
                tx.check_clean(self.root)
            self.assertEqual(json.loads(self.state.read_bytes()), {"round": i, "crash": True})

    def test_exhaustive_three_file_recovery(self):
        root = Path(__file__).resolve().parents[1]
        script = root / ".agents/skills/verify-state-recovery/check.py"
        result = subprocess.run([sys.executable, str(script)], cwd=root,
                                capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS: 216 completed, 784 conflicts preserved", result.stdout)

    def test_every_publish_boundary_is_recoverable(self):
        overlay = self.root / "profile_overrides.json"
        patch = self.root / ".ai-review/packets/demo.json"
        patch.parent.mkdir(parents=True)
        for boundary in range(5):
            with self.subTest(boundary=boundary):
                self.state.write_bytes(b"old")
                overlay.write_bytes(b"before")
                patch.write_bytes(b"pending")
                batch = tx.Batch(self.root, "test")
                batch.put(overlay, "after")
                batch.put(self.state, "new")
                batch.remove(patch)
                steps = iter(range(5))
                write, unlink = tx.atomic_write_bytes, Path.unlink

                def step(fn, *args):
                    if next(steps) == boundary:
                        raise PermissionError("injected")
                    fn(*args)

                with mock.patch.object(tx, "atomic_write_bytes", lambda *a: step(write, *a)), \
                        mock.patch.object(Path, "unlink", lambda p: step(unlink, p)), \
                        self.assertRaises(PermissionError):
                    batch.commit()
                tx.recover(self.root)
                tx.recover(self.root)
                tx.check_clean(self.root)
                self.assertEqual(self.state.read_bytes(), b"new" if boundary else b"old")
                self.assertEqual(overlay.read_bytes(), b"after" if boundary else b"before")
                self.assertEqual(patch.exists(), boundary == 0)

    def test_conflict_blocks_entire_replay_and_corrupt_journal_stays(self):
        batch = tx.Batch(self.root, "test")
        batch.put(self.state, "new")
        patch = self.root / ".ai-review/packets/demo.json"
        patch.parent.mkdir(parents=True)
        patch.write_bytes(b"old")
        batch.remove(patch)
        with mock.patch.object(tx, "_publish", side_effect=OSError), self.assertRaises(OSError):
            batch.commit()
        patch.write_bytes(b"manual")
        with self.assertRaises(tx.StateError):
            tx.recover(self.root)
        self.assertFalse(self.state.exists())
        self.assertEqual(patch.read_bytes(), b"manual")
        journal = tx._journal(self.root)
        journal.write_bytes(journal.read_bytes()[:-1])
        with self.assertRaises(tx.StateError):
            tx.recover(self.root)
        self.assertTrue(journal.exists())

    def test_path_scope(self):
        batch = tx.Batch(self.root, "test")
        for rel in ("../profile_overrides.json", "docs/articles/../bad.md", ".git/config", "README.md"):
            with self.subTest(rel=rel), self.assertRaises((ValueError, tx.StateError)):
                batch.put(self.root / rel, b"bad")
        with self.assertRaises(tx.StateError):
            batch.remove(self.state)
