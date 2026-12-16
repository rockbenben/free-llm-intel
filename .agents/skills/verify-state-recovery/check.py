"""Exhaustive bounded check of the real v1 transaction replay."""
from itertools import product
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import state_transaction as tx


def install(paths, values):
    for path, data in zip(paths, values, strict=True):
        if data is None:
            path.unlink(missing_ok=True)
        else:
            path.write_bytes(data)


def snapshot(paths):
    return tuple(p.read_bytes() if p.exists() else None for p in paths)


def check(root):
    directory = root / "docs/articles/example"
    directory.mkdir(parents=True)
    paths = tuple(directory / f"{i}.en.md" for i in range(3))
    journal = root / ".runtime-state/pending.json"
    counts = [0, 0]
    for ops in product(("create", "replace", "delete"), repeat=3):
        old = tuple(None if op == "create" else f"old{i}".encode()
                    for i, op in enumerate(ops))
        new = tuple(None if op == "delete" else f"new{i}".encode()
                    for i, op in enumerate(ops))
        install(paths, old)
        batch = tx.Batch(root, "verify")
        for path, data in zip(paths, new, strict=True):
            if data is None:
                batch.remove(path)
            else:
                batch.put(path, data)
        # Capture the real durable input just before publication begins.
        with patch.object(tx, "_publish") as publish:
            batch.commit()
            publish.assert_called_once()
        envelope = journal.read_bytes()
        choices = [dict.fromkeys((a, b, None, b"external")) for a, b in zip(old, new)]
        for before in product(*choices):
            install(paths, before)
            journal.write_bytes(envelope)
            conflict = any(v not in (a, b) for v, a, b in zip(before, old, new))
            blocked = False
            try:
                tx.recover(root)
            except tx.StateError:
                blocked = True
            actual = snapshot((*paths, journal))
            expected = (*before, envelope) if conflict else (*new, None)
            if blocked != conflict or actual != expected:
                raise AssertionError(
                    f"{ops=} {before=} {conflict=} {blocked=} "
                    f"targets={actual[:-1]} expected={expected[:-1]} "
                    f"journal_matches={actual[-1] == expected[-1]}"
                )
            counts[conflict] += 1
        journal.unlink(missing_ok=True)
    if counts != [216, 784]:
        raise AssertionError(f"unexpected coverage {counts}")
    print(f"PASS: {counts[0]} completed, {counts[1]} conflicts preserved")


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        check(Path(temp).resolve())
