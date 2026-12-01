# Errors

命令失败、异常与非预期行为。

## Entry Template

复制并填充。把"这一次事故"和"可复用的规则"分开：修复了不等于规则成立，
复用前必须走一遍 Maintenance 的对应检查。

```markdown
## [ERR-YYYYMMDD-XXX] skill_or_command_name

**Logged**: ISO-8601 时间戳
**Priority**: low | medium | high | critical
**Status**: pending
**Area**: frontend | backend | infra | tests | docs | config

### Summary
一句话说明什么失败了

### Error
```
简短、脱敏的报错摘录
```

### Context
- 执行的命令/操作
- 复现相关的输入与环境（不放密钥，不贴原始会话记录）

### Suggested Fix
候选修复；未经实测就明确标注未验证

### Metadata
- Reproducible: yes | no | unknown
- Related Files: path/to/file.ext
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
- Evidence: none yet；实际检查后写清日期、来源/版本/配置、动作与结果
- Disposition: retain | revise | externalize | retire；理由与当前任务适用性
- Guidance: none，或目标文件+章节+来源条目 ID

---
```

## 脱敏要求

禁止原样粘贴以下内容：密钥、Token、私钥、环境变量值、Cookie、Authorization 头、
完整配置文件、完整会话记录。写短摘要或脱敏摘录。

`learnings_cli.py check` 会扫私有 key、AKIA/sk-/ghp_/xox 前缀、Bearer 串与
`token=xxx` 形态；命中 HIGH 级会以退出码 1 拦下。`add` 在写入前就拦。
