"""测试包。CI 入口：`python -m unittest -v tests.ci_suite`（本地 `python -m unittest` 效果相同）。"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 仅允许排除会破坏 CI 自身状态的测试类。TestCrawlerCleanup 已隔离到临时目录。
CI_EXCLUDED_CLASSES: tuple[str, ...] = ()


def ci_suite() -> unittest.TestSuite:
    """CI 用测试集 = 全部用例 − `CI_EXCLUDED_CLASSES`（现为空集，即全部用例都进 CI）。

    从全量推导而不是写死类名：新增测试类自动进 CI，不会静默漏跑。
    """
    def walk(suite):
        out = unittest.TestSuite()
        for item in suite:
            if isinstance(item, unittest.TestSuite):
                out.addTest(walk(item))
            elif type(item).__name__ not in CI_EXCLUDED_CLASSES:
                out.addTest(item)
        return out

    return walk(unittest.TestLoader().discover(str(ROOT / "tests"), top_level_dir=str(ROOT)))
