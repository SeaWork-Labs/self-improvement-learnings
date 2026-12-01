#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""罗斯蒙德自我学习 · 学习日志命令行工具。

管理项目根目录下 `.learnings/` 的三份日志：LEARNINGS.md（纠正/洞察/知识缺口/最佳实践）、
ERRORS.md（命令失败与集成报错）、FEATURE_REQUESTS.md（用户提出的能力需求）。

把上游工作流里那些"靠自觉"的部分变成确定性动作：ID 生成不冲突、按 Pattern-Key 去重而不是
重复登记、复发次数由脚本累加而不是手改、格式与枚举可校验、密钥泄露能被扫出来。

设计原则：
- 只做机械动作。判断哪些该晋升、归属地归纳、偿付留人家做。
- 零第三方依赖，纯 Python 标准库；只读写 `.learnings/` 与用户显式指定的目标文件。
- 默认不覆盖任何已有内容：初始化只补缺失文件，写回只替换目标条目的行范围。

退出码：
  0  成功，且未检出问题
  1  成功执行，但检出问题（格式违规、疑似泄密、命中重复条目等）
  2  入参不合法 / 文件不可读（调用方立刻就能修）
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone

EXIT_OK = 0
EXIT_ISSUE = 1
EXIT_USAGE = 2

# ---------------------------------------------------------------- 常量

FILES = {
    "LEARNINGS": "LEARNINGS.md",
    "ERRORS": "ERRORS.md",
    "FEATURE_REQUESTS": "FEATURE_REQUESTS.md",
}
TYPE_TO_FILE = {"LRN": "LEARNINGS", "ERR": "ERRORS", "FEAT": "FEATURE_REQUESTS"}
FILE_TO_TYPE = {v: k for k, v in TYPE_TO_FILE.items()}

PRIORITIES = ["low", "medium", "high", "critical"]
STATUSES = ["pending", "in_progress", "resolved", "wont_fix", "promoted", "promoted_to_skill"]
AREAS = ["frontend", "backend", "infra", "tests", "docs", "config"]
CATEGORIES = ["correction", "insight", "knowledge_gap", "best_practice"]
COMPLEXITY = ["simple", "medium", "complex"]
FREQUENCY = ["first_time", "recurring"]
REPRODUCIBLE = ["yes", "no", "unknown"]
DECAY_TYPES = ["reality", "decision", "dependency", "relevance", "unknown"]
DECAY_RATES = ["fast", "medium", "slow", "durable", "unknown"]
VALIDATIONS = ["pending", "verified", "unresolved", "contradicted"]
DISPOSITIONS = ["retain", "revise", "externalize", "retire"]

ENTRY_HEADING = re.compile(r"^## \[([A-Z]{3,4}-\d{8}-[A-Za-z0-9]{3})\]\s*(.*)$")
TOP_FIELD = re.compile(r"^\*\*([A-Za-z][A-Za-z ]*)\*\*:\s*(.*)$")
META_LINE = re.compile(r"^-\s*([A-Za-z][A-Za-z\- ]*):\s*(.*)$")
PATTERN_KEY = re.compile(r"^[a-z][a-z0-9-]*\.[a-z0-9_-]+$")
ISO_TS = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(Z|[+-]\d{2}:\d{2})$")
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# 疑似凭证。HIGH 直接拦 ALTER；MEDIUM 仅提醒。
SECRET_PATTERNS = [
    ("private-key", "HIGH", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("aws-access-key", "HIGH", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("openai-key", "HIGH", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("github-token", "HIGH", re.compile(r"\b(ghp_|github_pat_)[A-Za-z0-9_]{20,}\b")),
    ("slack-token", "HIGH", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b")),
    ("bearer-token", "HIGH", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{20,}")),
    # kv-secret 加了两侧排他：
    # (?<![\w-]) 使 "Pattern-Key:" 这类日志内部字段名不会被误判成凭证，
    # 值长度门槛 ≥12 用于滤掉占位符与短单词。
    ("kv-secret", "HIGH", re.compile(
        r"(?i)(?<![\w-])(api[_-]?key|secret[_-]?key|client[_-]?secret|"
        r"access[_-]?token|auth[_-]?token|password|passwd|pwd)(?![\w-])"
        r"\s*[:=]\s*[\"']?[A-Za-z0-9._\-/+]{12,}")),
    ("long-hex", "MEDIUM", re.compile(r"\b[0-9a-fA-F]{32,}\b")),
    ("long-blob", "MEDIUM", re.compile(r"\b[A-Za-z0-9+/]{48,}={0,2}\b")),
]


class UsageError(Exception):
    """入参不合法或输入不可读。"""


# ---------------------------------------------------------------- 基础读写

def pkg_root():
    """技能包根目录（scripts/ 的上一级）。"""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read_text(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except FileNotFoundError:
        raise UsageError("文件不存在：%s" % path)
    except UnicodeDecodeError:
        raise UsageError("文件不是 UTF-8 编码：%s" % path)
    except OSError as exc:
        raise UsageError("读取失败：%s" % exc)


def write_text(path, text):
    try:
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    except OSError as exc:
        raise UsageError("写入失败：%s" % exc)


def ensure_learnings_dir(base):
    root = os.path.abspath(base)
    d = os.path.join(root, ".learnings")
    if not os.path.isdir(d):
        try:
            os.makedirs(d, exist_ok=True)
        except OSError as exc:
            raise UsageError("无法创建 %s：%s" % (d, exc))
    return d


def log_path(base, kind):
    return os.path.join(ensure_learnings_dir(base), FILES[kind])


def today_str():
    return datetime.now().strftime("%Y-%m-%d")


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------- 条目解析

def parse_entries(path):
    """把一个日志文件解析成条目列表。

    每个条目是 dict：id / title / start / end / lines / fields / file
    fields 同时收录 `**KEY**: value` 与 `Maintenance` 下的 `- KEY: value`。
    """
    lines = read_text(path).split("\n")
    entries = []
    cur = None
    for idx, line in enumerate(lines):
        m = ENTRY_HEADING.match(line)
        if m:
            if cur:
                cur["end"] = cur["start"] + len(cur["lines"]) - 1
                entries.append(cur)
            cur = {"id": m.group(1), "title": m.group(2).strip(),
                   "start": idx + 1, "lines": [line]}
        elif cur is not None:
            if line.startswith("## "):          # 无 ID 的二级标题，视为中断点
                cur["end"] = cur["start"] + len(cur["lines"]) - 1
                entries.append(cur)
                cur = None
            else:
                cur["lines"].append(line)
    if cur:
        cur["end"] = cur["start"] + len(cur["lines"]) - 1
        entries.append(cur)

    for e in entries:
        e["file"] = os.path.basename(path)
        e["fields"] = {}
        for raw in e["lines"]:
            m2 = TOP_FIELD.match(raw.strip())
            if m2:
                e["fields"][m2.group(1).strip()] = m2.group(2).strip()
                continue
            m3 = META_LINE.match(raw.strip())
            if m3:
                key = m3.group(1).strip()
                if key not in e["fields"]:      # 同名以首次出现为准
                    e["fields"][key] = m3.group(2).strip()
    return entries


def collect(base, kinds=None):
    """汇总指定（默认全部）日志文件的条目。文件缺失时跳过。"""
    kinds = kinds or list(FILES)
    out = []
    for k in kinds:
        p = os.path.join(base, ".learnings", FILES[k])
        if os.path.isfile(p):
            try:
                out.extend(parse_entries(p))
            except UsageError:
                raise
    return out


def splice(path, entry, new_lines):
    """用 new_lines 替换 entry 占据的行范围后写回。"""
    text = read_text(path)
    lines = text.split("\n")
    start = entry["start"] - 1
    end = entry["end"]
    lines[start:end] = new_lines
    write_text(path, "\n".join(lines))


def set_meta_line(lines, key, value, required=True):
    """在行列表里就地改写 `- key: value`。返回是否被改写。"""
    pat = re.compile(r"^-\s*%s\s*:" % re.escape(key), re.IGNORECASE)
    for i, ln in enumerate(lines):
        if pat.match(ln.strip()):
            lines[i] = "- %s: %s" % (key, value)
            return True
    if required:
        raise UsageError("条目里找不到 - %s: 行，无法改写" % key)
    return False


def get_int(fields, key, default=None):
    try:
        return int(str(fields.get(key, default)).strip())
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- 安全扫描

def secret_scan(text):
    hits = []
    for kind, level, pat in SECRET_PATTERNS:
        for m in pat.finditer(text):
            frag = m.group(0)
            masked = frag[:6] + "…" + ("*" * min(8, max(0, len(frag) - 6)))
            hits.append({"kind": kind, "level": level, "evidence": masked})
    # 去重（同 kind 只报一次位置最多的那条）
    seen, out = set(), []
    for h in hits:
        if h["kind"] in seen:
            continue
        seen.add(h["kind"])
        out.append(h)
    return out


# ---------------------------------------------------------------- 条目生成

def _maintenance_block():
    return [
        "### Maintenance",
        "- Claim: unknown — 待分诊时识别可复用的推断或指令",
        "- Scope: unknown",
        "- Authority: unknown",
        "- Decay: unknown / unknown",
        "- Revalidate: 复用前先确定 scope/authority，再按成因选定检查方式与触发条件",
        "- Validation: pending",
        "- Evidence: none yet",
        "- Disposition: retain — provisional, not validated",
        "- Guidance: none",
    ]


def split_list(value):
    if not value:
        return []
    return [x.strip() for x in value.split(",") if x.strip()]


def join_or_none(value):
    return ", ".join(split_list(value)) or "none"


def build_entry(args, entry_id):
    """按文件类型组装一个条目（不含末尾分隔线）。"""
    f = []
    logged = now_iso()
    today = today_str()
    head = "## [%s] %s" % (entry_id, args.title)
    f.append(head)
    f.append("")
    f.append("**Logged**: %s" % logged)
    f.append("**Priority**: %s" % args.priority)
    f.append("**Status**: %s" % args.status)
    f.append("**Area**: %s" % args.area)
    # LRN 的 category 走独立字段，不占用标题位：
    # 标题被 category 吃掉后，list 输出里就只剩一个词，没法辨认条目。
    if args.type == "LRN" and args.category:
        f.append("**Category**: %s" % args.category)
    f.append("")
    f.append("### Summary")
    f.append(args.summary)
    f.append("")

    if args.type == "LRN":
        f.append("### Details")
        f.append(args.details or "（待补充：发生了什么、纠正了什么、观察边界）")
        f.append("")
        f.append("### Suggested Action")
        f.append(args.action or "（待补充：具体要做的修复或改进）")
        f.append("")
        f.append("### Metadata")
        f.append("- Source: %s" % (args.source or "conversation"))
        f.append("- Related Files: %s" % join_or_none(args.related_files))
        f.append("- Tags: %s" % join_or_none(args.tags))
        f.append("- See Also: %s" % (args.see_also or "none"))
        f.append("- Pattern-Key: %s" % (args.pattern_key or "unknown"))
        f.append("- Recurrence-Count: 1")
        f.append("- First-Seen: %s" % today)
        f.append("- Last-Seen: %s" % today)
    elif args.type == "ERR":
        f.append("### Error")
        f.append("```")
        f.append(args.error_text or "（待补充：简短脱敏的报错摘录）")
        f.append("```")
        f.append("")
        f.append("### Context")
        f.append(args.details or "（待补充：执行了什么命令/操作、复现相关的输入与环境，不含密钥与原始会话记录）")
        f.append("")
        f.append("### Suggested Fix")
        f.append(args.action or "（待补充：候选修复，未经实测就标明未验证）")
        f.append("")
        f.append("### Metadata")
        f.append("- Reproducible: %s" % (args.reproducible or "unknown"))
        f.append("- Related Files: %s" % join_or_none(args.related_files))
        f.append("- See Also: %s" % (args.see_also or "none"))
        f.append("- Pattern-Key: %s" % (args.pattern_key or "unknown"))
        f.append("- Recurrence-Count: 1")
        f.append("- First-Seen: %s" % today)
        f.append("- Last-Seen: %s" % today)
    else:
        f.append("### Requested Capability")
        f.append(args.details or "（待补充：用户想做但当前做不到的事）")
        f.append("")
        f.append("### User Context")
        f.append(args.action or "（待补充：为什么要它、在解决什么问题）")
        f.append("")
        f.append("### Complexity Estimate")
        f.append(args.complexity or "unknown")
        f.append("")
        f.append("### Suggested Implementation")
        f.append("（待补充：怎么建、可能复用/扩展什么）")
        f.append("")
        f.append("### Metadata")
        f.append("- Frequency: %s" % (args.frequency or "first_time"))
        f.append("- Related Features: %s" % join_or_none(args.tags))
        f.append("- Pattern-Key: %s" % (args.pattern_key or "unknown"))

    extra = args.set_field or []
    if extra:
        for pair in extra:
            if "=" not in pair:
                raise UsageError("--set 需要 KEY=VALUE 形式，收到：%s" % pair)
            k, v = pair.split("=", 1)
            f.append("- %s: %s" % (k.strip(), v.strip()))

    f.append("")
    f.extend(_maintenance_block())
    f.append("")
    f.append("---")
    return f


def next_id(base, kind):
    """生成本日不冲突的 ID：TYPE-YYYYMMDD-NNN。"""
    prefix = FILE_TO_TYPE[kind]
    stamp = today_str().replace("-", "")
    p = os.path.join(base, ".learnings", FILES[kind])
    used = set()
    if os.path.isfile(p):
        for e in parse_entries(p):
            used.add(e["id"])
    for n in range(1, 1000):
        cand = "%s-%s-%03d" % (prefix, stamp, n)
        if cand not in used:
            return cand
    raise UsageError("本日 %s 序号已用尽（999），请检查日志是否被误用" % kind)


# ---------------------------------------------------------------- 子命令

def cmd_init(args):
    d = ensure_learnings_dir(args.dir)
    tpl = os.path.join(pkg_root(), "templates")
    result = []
    for kind, fname in FILES.items():
        target = os.path.join(d, fname)
        if os.path.isfile(target):
            result.append({"file": fname, "action": "skip", "reason": "已存在，未覆盖"})
            continue
        src = os.path.join(tpl, fname)
        if not os.path.isfile(src):
            raise UsageError("缺少模板文件 %s，技能包可能不完整" % src)
        write_text(target, read_text(src))
        result.append({"file": fname, "action": "created"})
    if args.format == "json":
        print(json.dumps({"dir": d, "results": result}, ensure_ascii=False, indent=2))
    else:
        print("学习日志已就绪：%s" % d)
        for r in result:
            mark = "·" if r["action"] == "skip" else "+"
            print("  [%s] %-22s %s" % (mark, r["file"], r.get("reason", "已创建")))
    return EXIT_OK


def cmd_add(args):
    if args.type not in TYPE_TO_FILE:
        raise UsageError("--type 只能是 LRN / ERR / FEAT")
    if not args.title.strip():
        raise UsageError("缺少 --title（条目标题，写在 ID 后面）")
    if not args.summary.strip():
        raise UsageError("缺少 --summary（一句话说明）")
    if args.pattern_key and not PATTERN_KEY.match(args.pattern_key):
        raise UsageError("Pattern-Key 必须是 area.symptom 两级小写形式，收到：%s" % args.pattern_key)
    if args.type == "LRN" and args.category and args.category not in CATEGORIES:
        raise UsageError("LRN 的 category 只能是 %s" % " | ".join(CATEGORIES))
    if args.priority not in PRIORITIES:
        raise UsageError("priority 只能是 %s" % " | ".join(PRIORITIES))
    if args.status not in STATUSES:
        raise UsageError("status 只能是 %s" % " | ".join(STATUSES))
    if args.area not in AREAS:
        raise UsageError("area 只能是 %s" % " | ".join(AREAS))

    kind = TYPE_TO_FILE[args.type]
    path = log_path(args.dir, kind)

    # 拼接待写入文本，先过密钥扫描
    probe = "\n".join([args.title, args.summary, args.details or "", args.action or "",
                       args.error_text or ""] + (args.set_field or []))
    secrets = secret_scan(probe)
    high = [s for s in secrets if s["level"] == "HIGH"]
    if high and not args.allow_secret:
        raise UsageError(
            "待写入内容疑似包含凭证（%s），已停止写入。"
            "请改写为脱敏摘要；确需记录时用 --allow-secret 显式确认。"
            % "、".join(s["kind"] for s in high))

    # 按 Pattern-Key 去重：这是原工作流默认的第一步
    dup = []
    if args.pattern_key:
        for e in collect(args.dir):
            if e["fields"].get("Pattern-Key") == args.pattern_key:
                dup.append(e)
    if dup and not args.force_new:
        if args.format == "json":
            print(json.dumps({"status": "duplicate", "matches": [
                {"id": d["id"], "file": d["file"], "title": d["title"],
                 "recurrence": d["fields"].get("Recurrence-Count"),
                 "last_seen": d["fields"].get("Last-Seen")} for d in dup]},
                ensure_ascii=False, indent=2))
        else:
            print("已存在相同 Pattern-Key 的条目，未重复登记：")
            for d in dup:
                print("  %s  %s  (%s，复发 %s 次，最近 %s)"
                      % (d["id"], d["title"], d["file"],
                         d["fields"].get("Recurrence-Count", "?"),
                         d["fields"].get("Last-Seen", "?")))
            print("  确实又是同一次 → learnings_cli.py recur --id %s" % dup[0]["id"])
            print("  确属不同主张 → 换一个更具体的 Pattern-Key，或加 --force-new")
        return EXIT_ISSUE

    entry_id = next_id(args.dir, kind)
    block = build_entry(args, entry_id)

    text = read_text(path) if os.path.isfile(path) else None
    if text is None:
        raise UsageError("日志文件不存在：%s（先跑 init）" % path)
    new_text = text.rstrip("\n") + "\n\n" + "\n".join(block) + "\n"
    write_text(path, new_text)

    warn = [s for s in secrets if s["level"] == "MEDIUM"]
    if args.format == "json":
        print(json.dumps({"status": "added", "id": entry_id, "file": FILES[kind],
                          "secret_warnings": [w["kind"] for w in warn]},
                         ensure_ascii=False, indent=2))
    else:
        print("已登记 %s → %s" % (entry_id, FILES[kind]))
        for w in warn:
            print("  注意：内容疑似含长随机串（%s），确认不是凭证" % w["kind"])
    return EXIT_OK if not warn else EXIT_ISSUE


def cmd_recur(args):
    kind = args.file or None
    kinds = [kind] if kind else list(FILES)
    entries = collect(args.dir, kinds)
    target = None
    if args.id:
        target = [e for e in entries if e["id"] == args.id]
        if not target:
            raise UsageError("找不到条目 %s" % args.id)
    elif args.pattern_key:
        target = [e for e in entries if e["fields"].get("Pattern-Key") == args.pattern_key]
        if not target:
            raise UsageError("没有 Pattern-Key 为 %s 的条目" % args.pattern_key)
    else:
        raise UsageError("必须给 --id 或 --pattern-key")

    path = os.path.join(args.dir, ".learnings", target[0]["file"])
    entry = target[0]
    lines = entry["lines"][:]
    count = get_int(entry["fields"], "Recurrence-Count", 0) or 0
    set_meta_line(lines, "Recurrence-Count", str(count + 1))
    set_meta_line(lines, "Last-Seen", today_str())
    if args.note:
        # 必须插在条目末尾的 --- 分隔线之前，否则会落到条目外面，
        # 既不好看，也会破坏「--- 结尾」的结构约定。
        note_line = "- [%s] %s" % (today_str(), args.note)
        idx = None
        for i in range(len(lines) - 1, -1, -1):
            if lines[i].strip() == "---":
                idx = i
                break
        if idx is None:
            while lines and lines[-1].strip() == "":
                lines.pop()
            lines.append(note_line)
        else:
            lines.insert(idx, note_line)
    splice(path, entry, lines)
    if args.format == "json":
        print(json.dumps({"id": entry["id"], "file": entry["file"],
                          "recurrence_count": count + 1, "last_seen": today_str()},
                         ensure_ascii=False, indent=2))
    else:
        print("%s 复发次数 %d → %d，Last-Seen 更新为 %s"
              % (entry["id"], count, count + 1, today_str()))
    return EXIT_OK


def _match(e, args):
    if args.status and e["fields"].get("Status") != args.status:
        return False
    if args.priority and e["fields"].get("Priority") != args.priority:
        return False
    if args.area and e["fields"].get("Area") != args.area:
        return False
    if args.pattern_key and e["fields"].get("Pattern-Key") != args.pattern_key:
        return False
    if args.validation and e["fields"].get("Validation") != args.validation:
        return False
    return True


def cmd_list(args):
    kinds = [args.file] if args.file else list(FILES)
    entries = [e for e in collect(args.dir, kinds) if _match(e, args)]
    rows = [{
        "id": e["id"], "file": e["file"], "title": e["title"],
        "status": e["fields"].get("Status", "?"),
        "priority": e["fields"].get("Priority", "?"),
        "pattern_key": e["fields"].get("Pattern-Key", ""),
        "recurrence": get_int(e["fields"], "Recurrence-Count"),
        "validation": e["fields"].get("Validation", ""),
    } for e in entries]
    if args.format == "json":
        print(json.dumps({"count": len(rows), "entries": rows}, ensure_ascii=False, indent=2))
        return EXIT_OK
    if not rows:
        print("没有匹配的条目。")
        return EXIT_OK
    print("%-22s %-9s %-9s %-24s %-6s %s" % ("ID", "STATUS", "PRIORITY", "PATTERN-KEY", "RECUR", "TITLE"))
    for r in rows:
        print("%-22s %-9s %-9s %-24s %-6s %s" % (
            r["id"], r["status"], r["priority"], r["pattern_key"][:24],
            r["recurrence"] if r["recurrence"] is not None else "-", r["title"][:40]))
    print("\n共 %d 条。" % len(rows))
    return EXIT_OK


def cmd_show(args):
    entries = collect(args.dir)
    hit = [e for e in entries if e["id"] == args.id]
    if not hit:
        raise UsageError("找不到条目 %s" % args.id)
    e = hit[0]
    if args.format == "json":
        print(json.dumps({"id": e["id"], "file": e["file"], "lines": e["lines"],
                          "fields": e["fields"]}, ensure_ascii=False, indent=2))
    else:
        print("### %s（%s，第 %d-%d 行）" % (e["id"], e["file"], e["start"], e["end"]))
        print("\n".join(e["lines"]))
    return EXIT_OK


# ---------------------------------------------------------------- 校验

REQUIRED_TOP = ["Logged", "Priority", "Status", "Area"]
REQUIRED_MAINT = ["Claim", "Scope", "Authority", "Decay", "Revalidate",
                  "Validation", "Evidence", "Disposition", "Guidance"]


def cmd_check(args):
    kinds = [args.file] if args.file else list(FILES)
    entries = collect(args.dir, kinds)
    issues = []

    def add(level, rid, title, where, advice):
        issues.append({"level": level, "rule": rid, "title": title,
                       "where": where, "advice": advice})

    seen_ids = {}
    for e in entries:
        f = e["fields"]
        where = "%s:%d [%s]" % (e["file"], e["start"], e["id"])

        # C01 ID 与文件类型匹配
        want = FILE_TO_TYPE.get(e["file"].replace(".md", ""))
        if not e["id"].startswith(want if want else e["id"][:3]):
            add("ERROR", "C01", "ID 前缀与所在文件不匹配", where,
                "%s 只能放 %s- 开头的条目" % (e["file"], want))

        # C02 重复 ID
        if e["id"] in seen_ids:
            add("ERROR", "C02", "ID 重复", where,
                "已出现在 %s，同一 ID 会让 Source 链接指向错条目" % seen_ids[e["id"]])
        else:
            seen_ids[e["id"]] = where

        # C03 必填顶栏字段
        for k in REQUIRED_TOP:
            if k not in f or not f[k]:
                add("ERROR", "C03", "缺少必填字段 **%s**" % k, where,
                    "补上 `- **%s**: <值>` 后才能正常参与统计与晋升" % k)

        # C04 枚举值
        if f.get("Priority") and f["Priority"] not in PRIORITIES:
            add("ERROR", "C04", "Priority 取值非法：%s" % f["Priority"], where,
                "只能是 %s" % " | ".join(PRIORITIES))
        if f.get("Status") and f["Status"] not in STATUSES:
            add("ERROR", "C04", "Status 取值非法：%s" % f["Status"], where,
                "只能是 %s" % " | ".join(STATUSES))
        if f.get("Area") and f["Area"] not in AREAS:
            add("WARN", "C04", "Area 取值不在推荐枚举内：%s" % f["Area"], where,
                "推荐 %s" % " | ".join(AREAS))

        # C05 Pattern-Key 格式
        pk = f.get("Pattern-Key")
        if pk and pk != "unknown" and not PATTERN_KEY.match(pk):
            add("WARN", "C05", "Pattern-Key 格式不合规范：%s" % pk, where,
                "必须是 area.symptom 两级小写，如 deps.module-not-found")
        if (pk in (None, "", "unknown")) and e["file"] != "FEATURE_REQUESTS.md":
            add("WARN", "C05", "缺少可用的 Pattern-Key", where,
                "没有稳定键就无法去重与累计复发，补一个 area.symptom")

        # C06 复发计数
        rc = get_int(f, "Recurrence-Count")
        if rc is None:
            if "Recurrence-Count" in f:
                add("ERROR", "C06", "Recurrence-Count 不是整数：%s" % f["Recurrence-Count"], where,
                    "写成阿拉伯数字")
        elif rc < 1:
            add("ERROR", "C06", "Recurrence-Count 小于 1：%d" % rc, where, "至少为 1")

        # C07 日期
        if f.get("Logged") and not ISO_TS.match(f["Logged"]):
            add("WARN", "C07", "Logged 不是 ISO-8601 时间戳：%s" % f["Logged"], where,
                "格式 2026-10-10T15:50:00Z")
        fs, ls = f.get("First-Seen"), f.get("Last-Seen")
        for name, val in (("First-Seen", fs), ("Last-Seen", ls)):
            if val and not ISO_DATE.match(val):
                add("WARN", "C07", "%s 不是 YYYY-MM-DD：%s" % (name, val), where, "改成日期")
        if fs and ls and ISO_DATE.match(fs) and ISO_DATE.match(ls) and ls < fs:
            add("ERROR", "C07", "Last-Seen 早于 First-Seen", where, "修正日期")

        # C08 Maintenance 块
        missing = [k for k in REQUIRED_MAINT if k not in f]
        if missing:
            add("WARN", "C08", "Maintenance 块缺字段：%s" % "、".join(missing), where,
                "补齐全 9 个字段，unknown 才不会被误读成「已确认」")
        decay = f.get("Decay")
        if decay and "/" in decay:
            t, _, r = [x.strip() for x in decay.partition("/")]
            if t not in DECAY_TYPES or r not in DECAY_RATES:
                add("WARN", "C08", "Decay 取值非法：%s" % decay, where,
                    "格式 `reality|decision|dependency|relevance|unknown / "
                    "fast|medium|slow|durable|unknown`")
        if f.get("Validation") and f["Validation"] not in VALIDATIONS:
            add("WARN", "C08", "Validation 取值非法：%s" % f["Validation"], where,
                "只能是 %s" % " | ".join(VALIDATIONS))
        if f.get("Disposition"):
            if f["Disposition"].split()[0] not in DISPOSITIONS:
                add("WARN", "C08", "Disposition 取值非法：%s" % f["Disposition"], where,
                    "只能是 %s" % " | ".join(DISPOSITIONS))

        # C09 晋升留痕
        if f.get("Status") in ("promoted", "promoted_to_skill"):
            g = f.get("Guidance", "")
            if not g or g == "none":
                add("WARN", "C09", "已标记晋升但 Guidance 为空", where,
                    "写上目标文件与章节，否则以后无法反向回溯")

        # S01 泄密扫描
        for s in secret_scan("\n".join(e["lines"])):
            add("ERROR" if s["level"] == "HIGH" else "WARN",
                "S01", "疑似凭证：%s" % s["kind"],
                "%s 证据 %s" % (where, s["evidence"]),
                "改成脱敏摘要或直接删除该行")

    counts = {lvl: sum(1 for i in issues if i["level"] == lvl)
              for lvl in ("ERROR", "WARN")}
    if args.format == "json":
        print(json.dumps({"scanned": len(entries), "counts": counts, "issues": issues},
                         ensure_ascii=False, indent=2))
    else:
        print("已扫描 %d 个条目 → ERROR %d / WARN %d"
              % (len(entries), counts["ERROR"], counts["WARN"]))
        for i in issues:
            print("[%-5s] %s %s\n        位置 %s\n        → %s"
                  % (i["level"], i["rule"], i["title"], i["where"], i["advice"]))
        if not issues:
            print("[OK] 未检出格式问题。")
    if counts["ERROR"]:
        return EXIT_ISSUE
    if args.strict and counts["WARN"]:
        return EXIT_ISSUE
    return EXIT_OK


# ---------------------------------------------------------------- 统计

def cmd_stats(args):
    entries = collect(args.dir)
    by = lambda k: _tally(entries, k)
    data = {
        "total": len(entries),
        "by_file": _tally_files(entries),
        "by_status": by("Status"),
        "by_priority": by("Priority"),
        "by_area": by("Area"),
        "by_validation": by("Validation"),
        "top_pattern_keys": _top_keys(entries),
        "promotion_candidates": [
            {"id": e["id"], "file": e["file"], "title": e["title"],
             "recurrence": get_int(e["fields"], "Recurrence-Count"),
             "last_seen": e["fields"].get("Last-Seen")}
            for e in entries
            if (get_int(e["fields"], "Recurrence-Count") or 0) >= 3
            and e["fields"].get("Status") not in ("promoted", "promoted_to_skill")
        ],
        "unresolved_validation": [
            {"id": e["id"], "file": e["file"], "title": e["title"]}
            for e in entries if e["fields"].get("Validation") in ("unresolved", "pending")
        ],
    }
    if args.format == "json":
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return EXIT_OK
    print("条目总数：%d" % data["total"])
    for k in ("by_file", "by_status", "by_priority", "by_validation"):
        print("  %-16s %s" % (k[3:], json.dumps(data[k], ensure_ascii=False)))
    print("  高频 Pattern-Key：%s" % json.dumps(data["top_pattern_keys"], ensure_ascii=False))
    cands = data["promotion_candidates"]
    print("\n晋升候选（复发 ≥3 且尚未晋升）：%d 条" % len(cands))
    for c in cands:
        print("  %-22s %-6s次  最近 %-12s %s"
              % (c["id"], c["recurrence"], c["last_seen"], c["title"][:40]))
    print("\n尚未取证的条目：%d 条" % len(data["unresolved_validation"]))
    for c in data["unresolved_validation"][:10]:
        print("  %-22s %s" % (c["id"], c["title"][:44]))
    if len(data["unresolved_validation"]) > 10:
        print("  …… 其余 %d 条用 --format json 查看" % (len(data["unresolved_validation"]) - 10))
    return EXIT_OK


def _tally(entries, key):
    out = {}
    for e in entries:
        v = e["fields"].get(key) or "unknown"
        out[v] = out.get(v, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def _tally_files(entries):
    out = {}
    for e in entries:
        out[e["file"]] = out.get(e["file"], 0) + 1
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def _top_keys(entries, limit=8):
    acc = {}
    for e in entries:
        k = e["fields"].get("Pattern-Key")
        if not k or k == "unknown":
            continue
        acc[k] = acc.get(k, 0) + (get_int(e["fields"], "Recurrence-Count") or 1)
    return dict(sorted(acc.items(), key=lambda kv: -kv[1])[:limit])


# ---------------------------------------------------------------- 晋升

def cmd_promote(args):
    entries = collect(args.dir)
    hit = [e for e in entries if e["id"] == args.id]
    if not hit:
        raise UsageError("找不到条目 %s" % args.id)
    e = hit[0]
    target = os.path.abspath(args.target)
    loc = target if not args.section else "%s#%s" % (target, args.section)
    rule = args.rule or e["fields"].get("Claim") or e["title"]
    line = "\n%s Source: .learnings/%s#%s\n" % (rule.strip(), e["file"], e["id"])

    applied = False
    if args.apply:
        if not os.path.isfile(target) and not args.create_target:
            raise UsageError("目标文件不存在：%s（确认后加 --create-target）" % target)
        if not os.path.isfile(target):
            write_text(target, "# 长期记忆\n\n## 沉淀规则\n")
        with open(target, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(line)
        applied = True

    # 回写源条目：先把 Status 改成 promoted，其余改动作用在同一份行列表上，
    # 否则后写的 Guidance / Promotion 会被前一步的中间变量吃掉。
    path = os.path.join(args.dir, ".learnings", e["file"])
    lines = []
    for ln in e["lines"]:
        if ln.strip().startswith("**Status**:"):
            lines.append("**Status**: promoted")
        else:
            lines.append(ln)

    if not set_meta_line(lines, "Guidance", loc, required=False):
        # Maintenance 块里没有 Guidance 行，补在条目末尾
        tail = len(lines)
        while tail > 0 and lines[tail - 1].strip() == "":
            tail -= 1
        lines[tail:tail] = ["- Guidance: %s" % loc]

    if "### Promotion" not in "\n".join(lines):
        insert_at = len(lines)
        while insert_at > 0 and lines[insert_at - 1].strip() == "":
            insert_at -= 1
        lines[insert_at:insert_at] = [
            "", "### Promotion",
            "- **Promoted**: %s" % now_iso(),
            "- **Target**: %s" % loc,
            "- **Rule**: %s" % rule.strip(),
        ]
    splice(path, e, lines)

    if args.format == "json":
        print(json.dumps({"id": e["id"], "target": loc, "applied": applied,
                          "rule": line.strip()}, ensure_ascii=False, indent=2))
    else:
        print("源条目已回写：%s → Status=promoted，Guidance=%s" % (e["id"], loc))
        if applied:
            print("已追加到目标文件：%s" % target)
        else:
            print("未写入目标（缺 --apply）。待写入的内容：")
            print(line)
    return EXIT_OK


# ---------------------------------------------------------------- CLI

def build_parser():
    p = argparse.ArgumentParser(
        prog="learnings_cli.py",
        description="管理项目 .learnings/ 下的三份学习日志。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例:\n"
               "  python3 scripts/learnings_cli.py init\n"
               "  python3 scripts/learnings_cli.py add --type ERR --title 'pnpm 冲突' \\\n"
               "      --summary '用 npm install 装依赖失败' --pattern-key deps.npm-error\n"
               "  python3 scripts/learnings_cli.py list --status pending\n"
               "  python3 scripts/learnings_cli.py check --strict\n"
               "  python3 scripts/learnings_cli.py stats\n")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("--dir", default=".", help="项目根目录（默认当前目录）")
        sp.add_argument("--format", choices=["text", "json"], default="text")

    s = sub.add_parser("init", help="创建 .learnings/ 与三份日志（已存在则不覆盖）")
    common(s)

    s = sub.add_parser("add", help="登记一条新条目")
    common(s)
    s.add_argument("--type", required=True, help="LRN | ERR | FEAT")
    s.add_argument("--title", required=True, help="条目标题，写在 ID 后面")
    s.add_argument("--summary", required=True, help="一句话说明")
    s.add_argument("--details", help="LRN 的 Details / ERR 的 Context / FEAT 的能力描述")
    s.add_argument("--action", help="LRN 的 Suggested Action / ERR 的 Suggested Fix / FEAT 的用户背景")
    s.add_argument("--error-text", help="ERR 的报错摘录")
    s.add_argument("--priority", default="medium")
    s.add_argument("--status", default="pending")
    s.add_argument("--area", default="backend")
    s.add_argument("--category", help="LRN 专用：correction | insight | knowledge_gap | best_practice")
    s.add_argument("--pattern-key", help="area.symptom，去重与复发统计的稳定键")
    s.add_argument("--source", help="LRN 的 Source")
    s.add_argument("--related-files", help="逗号分隔的相关文件")
    s.add_argument("--tags", help="逗号分隔的标签")
    s.add_argument("--see-also", help="相关条目 ID")
    s.add_argument("--reproducible", help="ERR 专用：yes | no | unknown")
    s.add_argument("--complexity", help="FEAT 专用：simple | medium | complex")
    s.add_argument("--frequency", help="FEAT 专用：first_time | recurring")
    s.add_argument("--set", dest="set_field", action="append", help="追加自定义元数据 KEY=VALUE")
    s.add_argument("--force-new", action="store_true", help="Pattern-Key 已存在也强制新增")
    s.add_argument("--allow-secret", action="store_true", help="确认内容无敏感凭证后强制写入")

    s = sub.add_parser("recur", help="累加复发次数并更新 Last-Seen")
    common(s)
    s.add_argument("--id", help="条目 ID")
    s.add_argument("--pattern-key", help="按 Pattern-Key 定位")
    s.add_argument("--note", help="追加一条带日期的说明")
    s.add_argument("--file", choices=list(FILES), help="限定在某个日志文件内查找")

    s = sub.add_parser("list", help="检索条目")
    common(s)
    s.add_argument("--file", choices=list(FILES))
    s.add_argument("--status")
    s.add_argument("--priority")
    s.add_argument("--area")
    s.add_argument("--pattern-key")
    s.add_argument("--validation")

    s = sub.add_parser("show", help="打印单个条目原文")
    common(s)
    s.add_argument("--id", required=True)

    s = sub.add_parser("check", help="校验格式并扫描疑似凭证")
    common(s)
    s.add_argument("--file", choices=list(FILES))
    s.add_argument("--strict", action="store_true", help="有 WARN 也返回退出码 1")

    s = sub.add_parser("stats", help="统计与晋升候选")
    common(s)

    s = sub.add_parser("promote", help="回写晋升留痕，可选写入目标记忆文件")
    common(s)
    s.add_argument("--id", required=True)
    s.add_argument("--target", required=True, help="目标记忆文件路径")
    s.add_argument("--section", help="目标文件内的章节名")
    s.add_argument("--rule", help="要写入目标的规则文本，缺省取条目的 Claim")
    s.add_argument("--apply", action="store_true", help="真正追加到目标文件")
    s.add_argument("--create-target", action="store_true", help="目标文件不存在时创建")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return globals()["cmd_" + args.cmd](args)
    except UsageError as exc:
        sys.stderr.write("[x] %s\n" % exc)
        return EXIT_USAGE
    except KeyError:
        sys.stderr.write("[x] 未知子命令\n")
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
