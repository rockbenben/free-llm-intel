#!/usr/bin/env bash
# 两条 Ubuntu 工作流共用。缓存命中也要检查浏览器版本和实际启动能力。
set -euo pipefail

python -m playwright install chromium

check_chromium() {
  python - <<'PY'
from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    # 页面测试用完整浏览器路径判断是否跳过，默认无头启动还需要 headless shell。
    if not Path(pw.chromium.executable_path).is_file():
        raise FileNotFoundError(pw.chromium.executable_path)
    browser = pw.chromium.launch()
    print("Chromium", browser.version)
    browser.close()
PY
}

if ! check_chromium; then
  echo "::warning::Chromium 启动失败，安装系统依赖后重试一次"
  python -m playwright install-deps chromium
  check_chromium
fi

# 缺中文字体会影响换行和移动端布局，即使浏览器可以正常启动。
if [[ -z "$(fc-list :lang=zh-cn)" ]]; then
  sudo apt-get update
  sudo apt-get install -y --no-install-recommends fontconfig fonts-wqy-zenhei
  [[ -n "$(fc-list :lang=zh-cn)" ]]
fi
