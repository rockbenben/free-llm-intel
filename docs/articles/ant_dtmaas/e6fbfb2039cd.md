---
vendor: ant_dtmaas
title: LingDT-Decision 升级及免费版调整公告
original_title:
url: https://maas.antdigital.com/dt-maas-docs/updates/lingdt-decision-1-1-upgrade
date:
lang: zh
captured: 2026-12-26
extractor: readability-v1
translator: native
status: translated
body_sha: a001340e5f9b
---

# LingDT-Decision 升级及免费版调整公告

LingDT-Decision 1.1 版本现已上线，提供 4B 和 27B 两个付费模型服务。新版本支持更深的 DAG 决策层数、更长的上下文，并提供更高的 RPM 和并发支持，满足生产业务的调用需求。

如需使用新版本，请将调用迁移至以下模型服务。

## 1. 新版本模型

| 模型名称 | 模型 ID |
| --- | --- |
| [LingDT-Decision-1.1-4B](https://maas.antdigital.com/models/modelservice-1793604168840001989) | `lingdt-decision-1.1-4b` |
| [LingDT-Decision-1.1-27B](https://maas.antdigital.com/models/modelservice-1793603857831001589) | `lingdt-decision-1.1-27b` |

## 2. 免费版与付费版差异

| 对比项 | 免费版 | 付费版 |
| --- | --- | --- |
| 最大 DAG 决策层数 | 3 层 | 5 层 |
| 最大上下文长度 | 16K | 64K |

付费版同时提供更高的 RPM 和并发支持，更适合生产业务使用。

## 3. 付费版价格

付费版按输入 Token 用量计费，当前享 **5 折优惠**。

**价格单位：人民币元／百万输入 Tokens。**

| 模型 | 原价 | 优惠折扣 | 实际收费 |
| --- | --- | --- | --- |
| LingDT-Decision-1.1-4B | 0.2 | 5 折 | **0.1** |
| LingDT-Decision-1.1-27B | 0.4 | 5 折 | **0.2** |

> 说明： 实际价格及优惠适用规则，请以模型详情页展示为准。

## 4. 旧版本服务安排

| 模型名称 | 模型 ID | 服务安排 |
| --- | --- | --- |
| [LingDT-Decision-1.0-27B](https://maas.antdigital.com/models/modelservice-1792738185689001597) | `lingdt-decision-1.0-27b` | 于**北京时间 2026 年 11 月 11 日 00:00**下线。 |
| [LingDT-Decision-1.0（4B）](https://maas.antdigital.com/models/modelservice-1792325631780001741) | `lingdt-decision-1.0` | 持续提供服务，下线时间另行通知。 |

仍在使用 `lingdt-decision-1.0-27b` 的用户，请在下线前将请求中的 `model` 参数更新为新版本模型 ID，并完成相关配置检查与业务验证。

使用 `lingdt-decision-1.0`（4B）的用户可继续调用；如需更长上下文、更深的 DAG 决策层数或更高的调用能力，可按需迁移至 1.1 付费版。
