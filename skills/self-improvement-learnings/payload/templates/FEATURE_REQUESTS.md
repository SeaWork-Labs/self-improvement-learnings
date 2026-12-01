# Feature Requests

用户提出、当前还做不到的能力。

## Entry Template

复制并填充。用户提出过这个需求是**历史事实**，即使后来不需要了也不删；
要维护的是"某能力不存在"这类可复用推断，而不是用户的偏好本身。

```markdown
## [FEAT-YYYYMMDD-XXX] capability_name

**Logged**: ISO-8601 时间戳
**Priority**: low | medium | high | critical
**Status**: pending
**Area**: frontend | backend | infra | tests | docs | config

### Requested Capability
用户想做但现在做不到的事

### User Context
为什么需要，在解决什么问题

### Complexity Estimate
simple | medium | complex

### Suggested Implementation
可以怎么建，可能复用或扩展什么

### Metadata
- Frequency: first_time | recurring
- Related Features: existing_feature_name
- Pattern-Key: area.symptom（可选；通常按 capability 去重）

### Maintenance
- Claim: 可复用的推断，或 unknown — 待分诊
- Scope: 适用的项目/任务/环境与边界，或 unknown
- Authority: 来源路径章节、环境标识，或 unknown
- Decay: reality | decision | dependency | relevance | unknown / fast | medium | slow | durable | unknown
- Revalidate: 触发条件与具体要做的检查
- Validation: pending | verified | unresolved | contradicted
- Evidence: none yet；实际检查后写清日期、来源/版本/配置、动作与结果
- Disposition: retain | revise | externalize | retire；理由与当前任务适用性
- Guidance: none，或目标文件+章节+来源条目 ID

---
```

## 注意

- "不支持某能力"是一种**会过期的事实**：依赖升级就可能不再成立。
  复用前先按 dependency 类做一次检查，写明version/configuration 与实际测试结果。
- 一次查询返回 `unknown option` 不等于该功能整体不存在，只能写"当前版本此参数不接受"，
  不能写成"该工具不支持导出"。
- 用户偏好不因时间长或没用过而作废。
