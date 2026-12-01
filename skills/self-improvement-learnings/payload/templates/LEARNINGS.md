# Learnings

纠正、洞察、知识缺口与最佳实践。改命令 format 或改这里的字段时，`scripts/learnings_cli.py`
里的 `build_entry()` 必须同步改，两边不一致会导致 `check` 报缺字段。

**Categories**: correction | insight | knowledge_gap | best_practice
**Areas**: frontend | backend | infra | tests | docs | config
**Statuses**: pending | in_progress | resolved | wont_fix | promoted | promoted_to_skill

> category 由 `learnings_cli.py add --category` 写成独立的 `**Category**:` 字段，
> **不占用标题位**——标题留给人类可读的简述，`list` 才认得出条目。

## Status Definitions

| Status | 含义 |
|--------|------|
| `pending` | 尚未处理 |
| `in_progress` | 正在处理 |
| `resolved` | 本次事故已修复或知识已吸收 |
| `wont_fix` | 决定不处理（原因写在 Resolution） |
| `promoted` | 已晋升到记忆文件（互助 MEMORY.md） |
| `promoted_to_skill` | 已抽取为可复用技能 |

**Status 不等于验收**：修好一次、重复观察到几次，都不等于这条推断普适成立。
请看 `references/maintenance-playbook.md`。为提高等级必须按"类型 + 速率"取证。

## Entry Template

登记时复制并填充，未知就保留 `unknown`，不要凭直觉猜一个看起来可信的值。

```markdown
## [LRN-YYYYMMDD-XXX] correction | insight | knowledge_gap | best_practice

**Logged**: ISO-8601 时间戳
**Priority**: low | medium | high | critical
**Status**: pending
**Area**: frontend | backend | infra | tests | docs | config

### Summary
一句话说明学到了什么

### Details
发生了什么、纠正了什么、观察到的边界在哪里

### Suggested Action
具体要做的修复或改进

### Metadata
- Source: conversation | error | user_feedback
- Related Files: path/to/file.ext
- Tags: tag1, tag2
- See Also: 相关条目 ID
- Pattern-Key: area.symptom
- Recurrence-Count: 1
- First-Seen: YYYY-MM-DD
- Last-Seen: YYYY-MM-DD

### Maintenance
- Claim: 可复用的推断/指令，或 unknown — 待分诊
- Scope: 适用的项目/任务/环境与边界，或 unknown
- Authority: 来源路径章节、决策 ID、环境标识，或 unknown
- Decay: reality | decision | dependency | relevance | unknown / fast | medium | slow | durable | unknown
- Revalidate: 触发条件与具体要做的检查
- Validation: pending | verified | unresolved | contradicted
- Evidence: none yet；实际检查后写清日期、来源/版本/配置、动作与结果（含失败与冲突）
- Disposition: retain | revise | externalize | retire；理由与当前任务适用性
- Guidance: none，或目标文件+章节+来源条目 ID

---
```

同一 Pattern-Key 再次出现时**不要新建条目**：先用 `learnings_cli.py list --pattern-key <key>`
查重，确属同一次再用 `learnings_cli.py recur --id <ID>` 累加 Recurrence-Count 并刷新 Last-Seen。
评审/重读不算复发，不涨计数。
