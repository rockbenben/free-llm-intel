"""同目录原子写入。只重试已关闭文件的替换，不重做上游业务操作。"""

import os
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from time import sleep
from uuid import uuid4


_WINDOWS = os.name == "nt"
_DELAYS = (0.02, 0.05, 0.1, 0.2, 0.4, 0.8)


def replace_with_retry(source: Path, destination: Path) -> None:
    """Windows 上短暂的访问拒绝、共享冲突和锁冲突最多等待 1.57 秒。"""
    for delay in _DELAYS:
        try:
            os.replace(source, destination)
            return
        except OSError as exc:
            if not _WINDOWS or getattr(exc, "winerror", None) not in (5, 32, 33):
                raise
            sleep(delay)
    os.replace(source, destination)


@contextmanager
def _atomic_output(path: Path, mode: str, **kwargs):
    # 排他创建沿用普通文件的 umask。创建失败时不能清理别人的同名文件。
    tmp = path.with_name(f".{uuid4().hex}.tmp")
    stream = tmp.open(mode, **kwargs)
    try:
        with stream:
            yield stream
        replace_with_retry(tmp, path)
    except BaseException as exc:
        try:
            tmp.unlink(missing_ok=True)
        except OSError as cleanup:
            if hasattr(exc, "add_note"):  # Python 3.11+
                exc.add_note(f"临时文件 {tmp} 清理失败：{cleanup}")
        raise


def atomic_write_text(path: Path, text: str, *, encoding: str = "utf-8",
                      newline: str | None = "\n") -> None:
    """调用方负责创建父目录，同一目标并发提交时最后一次成功替换生效。"""
    with _atomic_output(path, "x", encoding=encoding, newline=newline) as stream:
        stream.write(text)


def atomic_write_bytes(path: Path, data: bytes) -> None:
    with _atomic_output(path, "xb") as stream:
        stream.write(data)


def open_lock_file(path: Path):
    """锁文件必须保持同一个 inode，不能用替换或删除来释放锁。"""
    return path.open("a+b")


def backup_corrupt(path: Path) -> Path:
    """保存损坏原件的字节副本，备份失败时阻止调用方覆盖原件。"""
    backup = path.with_name(f"{path.name}.corrupt-{date.today().isoformat()}")
    with _atomic_output(backup, "xb") as stream:
        stream.write(path.read_bytes())
    return backup
