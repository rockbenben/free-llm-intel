# 巡检准点触发器（Cloudflare Worker）

GitHub Actions 的 `schedule` 是共享队列，实测会被推迟 4.8–7.7 小时。这个 Worker 每天
北京 06:19 准点调用 GitHub API 发一次 `repository_dispatch`（`event_type=refresh-intel`），
触发 [refresh-intel.yml](../../.github/workflows/refresh-intel.yml)。

`schedule` 仍然保留作兜底：当天（北京日期）已有成功的非 `schedule` 巡检（外部触发、手动或自动重跑）时，
它会被 gate 作业跳过；Worker 没部署或当天失败时，它照常跑。

## 部署

1. 在 GitHub 建一个 fine-grained personal access token：只选本仓库，
   权限 **Contents: Read and write**（`repository_dispatch` 需要这一项），其余不选。
2. 在本目录执行：

   ```bash
   npx wrangler login
   npx wrangler secret put GITHUB_TOKEN   # 粘贴上一步的 token
   npx wrangler deploy
   ```

3. fork 后记得把 `wrangler.jsonc` 里的 `GITHUB_REPO` 改成自己的 `owner/repo`。

## 验证

- Cloudflare 控制台 → Workers → `free-llm-intel-dispatch` → Logs，可看每次 cron 结果；
  调度失败（非 204）会抛错并记为失败。
- 本地测 cron：`npx wrangler dev --test-scheduled`，然后访问
  `http://localhost:8787/__scheduled?cron=19+22+*+*+*`（会真的触发一次巡检）。
- GitHub → Actions → refresh-intel，触发事件应显示为 `repository_dispatch`。

token 过期后 Worker 会报 401，换新 token 重新 `secret put` 即可。
