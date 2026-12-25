---
vendor: ant_dtmaas
title: 部分历史老旧模型下线通知
original_title:
url: https://maas.antdigital.com/dt-maas-docs/updates/legacy-models-retirement
date: 2026-12-22
lang: zh
captured: 2026-12-26
extractor: readability-v1
translator: native
status: translated
body_sha: ef163f30088d
---

# 部分历史老旧模型下线通知

发布时间：2026 年 12 月 22 日
 影响产品：DTMaaS
 生效时间：北京时间 2026 年 12 月 24 日 00:00、2026 年 12 月 28 日 00:00

## 变更内容

因上游模型服务调整及模型版本迭代，DTMaaS 将分批停止下表所列模型的推理服务。请您根据各模型的下线时间，提前完成相关业务调整与迁移。

## 下线模型清单

| 模型 ID | 下线时间（北京时间） | 建议迁移模型 ID |
| --- | --- | --- |
| `deepseek-v3.2` | 2026-12-24 00:00 | `deepseek-v4.1-flash-1214` |
| `qwen-coder-turbo` | 2026-12-24 00:00 | `qwen3.8-flash` |
| `qwen3-235b-a22b` | 2026-12-24 00:00 | `qwen3.8-flash` |
| `Qwen3.5-397B-A17B` | 2026-12-28 00:00 | `qwen4-max` |
| `MiniMax-M2.5` | 2026-12-28 00:00 | `minimax-m4` |
| `minimax-m2.7` | 2026-12-28 00:00 | `minimax-m4` |
| `kimi-k2.6` | 2026-12-28 00:00 | `kimi-k3.1-pro` |
| `kimi-k2.7-code` | 2026-12-28 00:00 | `kimi-k3.1-pro` |

## 变更影响

模型下线后，DTMaaS 将不再提供对应模型的推理服务，使用相关模型 ID 发起的调用将无法正常返回结果。

建议您参考上表选择合适的替代模型。由于不同模型在能力、接口参数及计费标准等方面可能存在差异，请您结合实际业务需求，在对应下线时间前完成模型迁移、配置调整及业务验证，以免影响线上服务的稳定性。
