"""List ready-to-translate articles from the local ledger without writing files."""
import argparse
import json
from pathlib import Path

from fulltext import load_bodies, pending_translation_keys


def translation_queue(root: Path, vendor: str | None = None) -> list[dict]:
    bodies = load_bodies(root / "docs/feeds/bodies.json")
    queue = []
    for key in pending_translation_keys(bodies):
        vendor_id, _, url = key.partition("\t")
        if vendor is not None and vendor != vendor_id:
            continue
        entry = bodies[key]
        en_path = entry.get("en_path") or ""
        if not en_path.endswith(".en.md") or not (root / en_path).is_file():
            # A stale/incomplete checkout is not ready for translation.
            continue
        zh_path = en_path.removesuffix(".en.md") + ".md"
        queue.append({"key": key, "vendor": vendor_id, "url": url,
                      "date": entry.get("date", ""), "en_path": en_path, "zh_path": zh_path})
    return sorted(queue, key=lambda item: (item["date"], item["key"]), reverse=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vendor", help="Only list this vendor ID")
    args = parser.parse_args()
    queue = translation_queue(Path(__file__).resolve().parents[1], args.vendor)
    print(json.dumps({"count": len(queue), "articles": queue}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
