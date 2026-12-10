---
vendor: siliconflow
title: 【账户安全】关于 siliconflow.cn 平台 API Key 风险处置及密钥体系升级公告
original_title: 
url: https://docs.siliconflow.cn/docs/release-notes/overview
date: 2026-12-10
lang: zh
captured: 2026-12-10
extractor: readability-v1
translator: native
status: translated
body_sha: efb1d9d53837
---

### [【账户安全】关于 siliconflow.cn 平台 API Key 风险处置及密钥体系升级公告](https://docs.siliconflow.cn/docs/release-notes/overview#账户安全关于-siliconflowcn-平台-api-key-风险处置及密钥体系升级公告)

尊敬的 SiliconFlow 用户：

近期，我们在日常安全监测及外部安全研究者的协助排查中，识别到一起针对 siliconflow.cn 平台的恶意攻击事件。受此影响，部分用户的 API Key 存在被未授权获取的风险。

识别到此次攻击后，安全与研发团队已第一时间进行响应。目前，该攻击风险路径已阻断，平台也同步完成了新版 API Key 安全体系升级。现将处置进展及保障措施向大家说明：

**一、处置进展与安全加固**

- **阻断攻击路径**：我们已于 2026 年 12 月 9 日完成安全排查与系统级安全加固，阻断了此次攻击的风险路径，并对相关异常访问实施了封堵。
- **上线新版 API Key 管理体系**：平台已升级密钥基础设施，新版 API Key 支持**归属人（Owner）标识与有效期管理**，增强了密钥的生命周期管控与安全审计能力。

**二、用户安全操作建议**

为消除存量密钥的潜在风险，平台将采取分级处置方式，并强烈建议所有存量用户尽快完成密钥轮转：

- **高风险存量 Key 冻结保护**：针对平台识别出明确存在暴露风险且当前无正常业务调用的旧版 Key，系统将在近期自动执行**冻结保护**，防止被恶意盗用。相关用户登录控制台后创建新版 API Key，并在业务代码或应用配置中完成替换即可正常使用，我们将同步通过短信通知受影响账户。
- **常规存量 Key 限期轮转**：请所有持有 2026 年 12 月 9 日 20 点前创建的旧版 API Key 的用户，尽快登录 siliconflow.cn 控制台创建新版 API Key，在您的业务代码或应用中完成替换后，及时删除旧版 Key。
- **旧版 Key 清理节点**：所有未完成轮转的旧版 API Key 将于 **2027 年 1 月 1 日**统一失效并清理。请您务必在此之前完成切换，避免影响正常业务运行。

**三、针对受影响用户补偿与异常账单处理**

针对此次攻击事件可能给部分用户带来的异常调用消耗，平台将进行补偿：

- **后台自动核查与返还**：对于核实存在异常消耗的受影响账户，平台将在未来 **15 个工作日内**，通过后台直接将对应金额（含充值余额及代金券）原路返还至您的 siliconflow.cn 账户。
- **异常欠费**：因异常调用导致账户产生欠费的，系统将统一自动核销，不会向您追缴费用。
- 如您发现账号内存在异常使用记录或有其他疑问，可随时通过[工单](https://siliconflow.feishu.cn/share/base/form/shrcnDiK9EIkGN3sK0PepqN1Ppb?hide_subject_id=1&hide_passport_id=1&hide_phone=1&hide_email=1)联系我们，我们将为您核实处理。

说明：本次影响范围仅限 [siliconflow.cn](https://siliconflow.cn/) 平台，[siliconflow.com](https://siliconflow.com/)、[tokenplus.cn](https://tokenplus.cn/) 用户均不受影响。

我们将持续加大底层安全与风控体系的投入，全力守护每一位用户的资产与业务稳定。

SiliconFlow（硅基流动）团队 2026 年 12 月 10 日
