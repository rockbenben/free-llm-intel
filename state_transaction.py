"""CLI 持有仓库锁期间，每次只允许一份待恢复事务。清单和内容一起原子发布。"""
import base64
import hashlib
import json
import os
import re
from contextlib import contextmanager
from pathlib import Path

from atomic_io import atomic_write_bytes, open_lock_file


class StateError(RuntimeError):
    pass


@contextmanager
def writer_lock(root: Path):
    directory = root / ".runtime-state"
    if directory.resolve() != root.resolve() / directory.name:
        raise StateError("运行目录不能重定向")
    directory.mkdir(exist_ok=True)
    with open_lock_file(directory / "writer.lock") as handle:
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise StateError(f"无法取得仓库写锁，请检查其他维护进程：{root}") from exc
        yield  # 关闭句柄释放锁，进程被终止时也由系统释放。


def _journal(root):
    return root / ".runtime-state" / "pending.json"


def check_clean(root):
    try:
        _journal(root).lstat()
    except FileNotFoundError:
        return
    raise StateError(f"存在未完成事务：{_journal(root)}")


def _digest(data):
    return hashlib.sha256(data).hexdigest() if data is not None else None


def _current(path):
    try:
        return _digest(path.read_bytes())
    except FileNotFoundError:
        return None


_ALLOWED = re.compile(
    r"profile_overrides\.json|llm-intel-state\.json|llm-intel-changelog\.md|\.ai-changed|"
    r"\.ai-review/(?:manifest\.json|packets/[\w.-]+\.(?:prompt\.md|json|json\.applied|receipt))|"
    r"docs/feeds/bodies\.json|docs/articles/[\w.-]+/[\w.-]+\.md|llm-news/[\w.-]+\.md"
)


def _target(root, name, deleting):
    path = root / name
    if (not _ALLOWED.fullmatch(name) or path.resolve() != root.resolve() / name or ".." in Path(name).parts
            or deleting and not (name.startswith("docs/articles/") and name.endswith(".en.md")
                                 or name.startswith(".ai-review/packets/") and name.endswith(".json"))):
        raise StateError(f"事务路径不合法：{name}")
    return path


def _publish(root, records):
    # 先完整校验所有目标，避免最后一项有冲突时推进前面的写入。
    pending = {}
    for name, old, new, content in records:
        path = _target(root, name, content is None)
        data = None if content is None else base64.b64decode(content, validate=True)
        if path in pending or _digest(data) != new or _current(path) not in (old, new):
            raise StateError(f"事务内容损坏或目标已被修改，保留现场：{path}")
        pending[path] = (old, new, data)
    for path, (old, new, data) in pending.items():
        current = _current(path)
        if current == new:
            continue
        if current != old:
            raise StateError(f"事务目标已变化：{path}")
        if data is None:
            path.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write_bytes(path, data)
    _journal(root).unlink()


def recover(root: Path):
    root = root.absolute()
    try:
        raw = _journal(root).read_bytes()
    except FileNotFoundError:
        return
    try:
        envelope = json.loads(raw)
        batch = envelope["batch"]
        if envelope["sha256"] != _digest(json.dumps(batch, sort_keys=True).encode()):
            raise StateError("事务校验失败，请检查 pending.json")
        if batch["version"] != 1 or not isinstance(batch["files"], list) or not batch["files"]:
            raise StateError("无法识别的事务")
        _publish(root, batch["files"])
    except (ValueError, KeyError, TypeError) as exc:
        raise StateError("事务格式损坏，保留现场") from exc


class Batch:
    """暂存确定性目标，不在恢复时重新执行上游业务或网络请求。"""

    def __init__(self, root: Path, kind: str):
        self.root = root.absolute()
        self.kind = kind
        self.files = {}

    def put(self, path, data):
        if isinstance(data, str):
            data = data.encode("utf-8")
        name = path.absolute().relative_to(self.root).as_posix()
        target = _target(self.root, name, False)
        old = self.files[name][0] if name in self.files else _current(target)
        self.files[name] = (old, data)

    def remove(self, path, *, expected=None):
        name = path.absolute().relative_to(self.root).as_posix()
        target = _target(self.root, name, True)
        old = _current(target) if expected is None else _digest(expected)
        self.files[name] = (old, None)

    def commit(self):
        check_clean(self.root)
        records = []
        for name, (old, data) in sorted(self.files.items(), key=lambda item: item[1][1] is None):
            new = _digest(data)
            if _current(_target(self.root, name, data is None)) != old:
                raise StateError(f"提交前目标已变化：{name}")
            if old != new:
                content = None if data is None else base64.b64encode(data).decode("ascii")
                records.append([name, old, new, content])
        if records:
            journal = _journal(self.root)
            journal.parent.mkdir(exist_ok=True)
            batch = dict(version=1, kind=self.kind, files=records)
            checksum = _digest(json.dumps(batch, sort_keys=True).encode())
            atomic_write_bytes(journal, json.dumps(dict(sha256=checksum, batch=batch)).encode())
            _publish(self.root, records)
        self.files.clear()


if __name__ == "__main__":
    import sys
    root = Path(__file__).resolve().parent
    if sys.argv[1:] not in (["--recover"], ["--check"]):
        sys.exit("usage: state_transaction.py --recover | --check")
    with writer_lock(root):
        if sys.argv[1:] == ["--recover"]:
            recover(root)
        check_clean(root)
