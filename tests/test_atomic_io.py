"""原子写入的故障注入、并发和生产入口守卫。"""

import ast
import errno
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest import mock

import atomic_io
import crawler_llm_intel
import provider_profiles


def is_direct_write(call):
    func = call.func
    if isinstance(func, ast.Attribute) and func.attr in ("write_text", "write_bytes"):
        return True
    if isinstance(func, ast.Name) and func.id == "open":
        index = 1
    elif isinstance(func, ast.Attribute) and func.attr == "open":
        index = 1 if ast.unparse(func.value) in ("io", "builtins", "Path") else 0
    else:
        return False
    mode = next((kw.value for kw in call.keywords if kw.arg == "mode"), None)
    if mode is None and len(call.args) > index:
        mode = call.args[index]
    return (isinstance(mode, ast.Constant) and isinstance(mode.value, str)
            and any(flag in mode.value for flag in "wax+"))


def windows_error(code):
    error = PermissionError("injected")
    error.winerror = code
    return error


class TestAtomicIO(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "data.json"
        self.path.write_bytes(b"old")

    def test_binary_transaction_payload_preserves_exact_bytes(self):
        payload = b"\xff\x00\r\n"
        with mock.patch.object(atomic_io, "replace_with_retry", side_effect=PermissionError), \
                self.assertRaises(PermissionError):
            atomic_io.atomic_write_bytes(self.path, payload)
        self.assertEqual(self.path.read_bytes(), b"old")
        self.assertFalse(list(self.path.parent.glob("*.tmp")))
        atomic_io.atomic_write_bytes(self.path, payload)
        self.assertEqual(self.path.read_bytes(), payload)

    def test_text_bytes_and_no_residue(self):
        atomic_io.atomic_write_text(self.path, "中文\n")
        self.assertEqual(self.path.read_bytes(), "中文\n".encode())
        self.assertFalse(list(self.path.parent.glob("*.tmp")))

    def test_only_transient_windows_failures_retry_the_same_file(self):
        source = self.path.with_suffix(".tmp")
        for codes in ([], [5], [32], [33], [5, 5, 32, 33]):
            with self.subTest(codes=codes), mock.patch.object(atomic_io, "_WINDOWS", True), \
                    mock.patch.object(atomic_io, "os") as system, \
                    mock.patch.object(atomic_io, "sleep") as sleep:
                system.replace.side_effect = [windows_error(code) for code in codes] + [None]
                atomic_io.replace_with_retry(source, self.path)
                self.assertEqual(system.replace.call_args_list, [mock.call(source, self.path)] * (len(codes) + 1))
                self.assertEqual(sleep.call_count, len(codes))

    @unittest.skipUnless(os.name == "nt", "Windows 文件句柄共享语义")
    def test_windows_reader_releases_target_during_backoff(self):
        sleep = atomic_io.sleep
        with self.path.open("rb") as reader:
            def release(delay):
                reader.close()
                sleep(delay)

            with mock.patch.object(atomic_io, "sleep", side_effect=release) as wait:
                atomic_io.atomic_write_text(self.path, "new")
            self.assertTrue(wait.called)
        self.assertEqual(self.path.read_bytes(), b"new")

    def test_permanent_failure_preserves_destination_and_propagates(self):
        delays = [0.02, 0.05, 0.1, 0.2, 0.4, 0.8]
        for windows, error, expected in (
            (True, windows_error(5), delays),
            (True, OSError(errno.ENOSPC, "disk full"), []),
            (True, windows_error(2), []),
            (False, windows_error(5), []),
        ):
            with self.subTest(windows=windows, error=error), \
                    mock.patch.object(atomic_io, "_WINDOWS", windows), \
                    mock.patch.object(atomic_io, "os") as system, \
                    mock.patch.object(atomic_io, "sleep") as sleep:
                system.replace.side_effect = error
                with self.assertRaises(OSError) as caught:
                    atomic_io.atomic_write_text(self.path, "new")
                self.assertIs(caught.exception, error)
                self.assertEqual(system.replace.call_count, len(expected) + 1)
                self.assertEqual(sleep.call_args_list, [mock.call(s) for s in expected])
                self.assertEqual(self.path.read_bytes(), b"old")
                self.assertFalse(list(self.path.parent.glob("*.tmp")))

    def test_encoding_error_does_not_publish_or_leave_temp(self):
        with self.assertRaises(UnicodeEncodeError):
            atomic_io.atomic_write_text(self.path, "中文", encoding="ascii")
        self.assertEqual(self.path.read_bytes(), b"old")
        self.assertFalse(list(self.path.parent.glob("*.tmp")))

    def test_cleanup_error_does_not_mask_replace_failure(self):
        error = OSError(errno.ENOSPC, "disk full")
        with mock.patch.object(atomic_io, "replace_with_retry", side_effect=error), \
                mock.patch.object(Path, "unlink", side_effect=PermissionError("busy")), \
                self.assertRaises(OSError) as caught:
            atomic_io.atomic_write_text(self.path, "new")
        self.assertIs(caught.exception, error)
        self.assertEqual(self.path.read_bytes(), b"old")

    def test_overlapping_writers_use_private_files(self):
        barrier = Barrier(2, timeout=10)
        replace = atomic_io.replace_with_retry
        sentinel = self.path.with_suffix(".json.tmp")
        sentinel.write_bytes(b"unrelated")
        inputs = ["甲" * 8192, "乙" * 8192]
        sources = []

        def publish(src, dst):
            sources.append(src)
            barrier.wait()
            replace(src, dst)

        with mock.patch.object(atomic_io, "replace_with_retry", publish), ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda text: atomic_io.atomic_write_text(self.path, text), inputs))
        self.assertEqual(len(set(sources)), 2)
        self.assertTrue(all(p.parent == self.path.parent for p in sources))
        self.assertIn(self.path.read_text(encoding="utf-8"), inputs)
        self.assertEqual(sentinel.read_bytes(), b"unrelated")
        self.assertEqual(list(self.path.parent.glob("*.tmp")), [sentinel])

    def test_backfill_ledger_keeps_native_newlines(self):
        crawler_llm_intel._save_backfill_ledger(self.path, {"a": "中文"})
        expected = '{\n "a": "中文"\n}'.replace("\n", os.linesep)
        self.assertEqual(self.path.read_bytes(), expected.encode())

    def test_cache_failure_is_visible_but_nonfatal(self):
        with mock.patch.object(provider_profiles, "_CACHE_PATH", self.path), \
                mock.patch.object(atomic_io, "_WINDOWS", True), \
                mock.patch.object(atomic_io, "os") as system, \
                mock.patch.object(atomic_io, "sleep"), mock.patch("sys.stderr") as stderr:
            system.replace.side_effect = windows_error(5)
            provider_profiles._save_trans_cache()
            self.assertEqual(system.replace.call_count, 7)
            self.assertIn(str(self.path), "".join(c.args[0] for c in stderr.write.call_args_list))
        self.assertEqual(self.path.read_bytes(), b"old")

    def test_direct_write_guard(self):
        for expr in ('p.write_text(s)', 'p.write_bytes(b)', 'open(p, "wb")',
                     'p.open("a")', 'open(p, mode="r+")', 'io.open(p, "x")'):
            self.assertTrue(is_direct_write(ast.parse(expr, mode="eval").body), expr)
        for expr in ('open("wax")', 'p.open("rb")', 'p.read_text()', 'io.open(p, "r")'):
            self.assertFalse(is_direct_write(ast.parse(expr, mode="eval").body), expr)

    def test_retry_ledger_failure_warns_and_preserves_bytes(self):
        with mock.patch.object(atomic_io, "replace_with_retry", side_effect=PermissionError("busy")), \
                mock.patch("sys.stderr") as stderr:
            crawler_llm_intel._save_body_retry_ledger(self.path, {"a": "中文"})
            self.assertIn(str(self.path), "".join(c.args[0] for c in stderr.write.call_args_list))
        self.assertEqual(self.path.read_bytes(), b"old")
        self.assertFalse(list(self.path.parent.glob("*.tmp")))
        crawler_llm_intel._save_body_retry_ledger(self.path, {"a": "中文"})
        self.assertEqual(self.path.read_bytes(), '{\n "a": "中文"\n}'.encode())

    def test_production_writers_use_shared_replacement(self):
        root = Path(__file__).resolve().parents[1]
        for path in root.glob("*.py"):
            if path.name == "atomic_io.py":
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                self.assertFalse(is_direct_write(node), f"{path.name}:{node.lineno} 使用 atomic_io 写入")
                if not isinstance(node.func, ast.Attribute):
                    continue
                method = node.func.attr
                if method in ("with_name", "with_suffix"):
                    self.assertNotIn(".tmp", ast.unparse(node), f"{path.name}:{node.lineno}")
                if method == "replace" and (ast.unparse(node.func) == "os.replace"
                                            or (len(node.args) == 1 and not node.keywords
                                                and isinstance(node.args[0], (ast.Name, ast.Call, ast.Attribute)))):
                    self.fail(f"{path.name}:{node.lineno} 使用 atomic_io 进行文件替换")
