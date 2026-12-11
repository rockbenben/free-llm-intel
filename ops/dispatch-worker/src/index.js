// 每天准点给 GitHub 发 repository_dispatch，触发 refresh-intel 巡检。
// GitHub 自带的 schedule 会被推迟数小时，这里只负责「准点按下按钮」。
export default {
  async scheduled(controller, env, ctx) {
    const res = await fetch(`https://api.github.com/repos/${env.GITHUB_REPO}/dispatches`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GITHUB_TOKEN}`,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "free-llm-intel-dispatch",
      },
      body: JSON.stringify({ event_type: "refresh-intel" }),
    });
    if (res.status !== 204) {
      // 抛错让 Cloudflare 把这次 cron 记为失败，在 Workers 日志里看得到原因。
      throw new Error(`dispatch failed: ${res.status} ${await res.text()}`);
    }
  },
};
