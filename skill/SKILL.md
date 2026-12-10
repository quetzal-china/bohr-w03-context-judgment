---
name: bohr-w03-context-judgment
description: Contextual editing judgment for script-flagged AI-like expressions in scientific manuscripts (W03). Extracts DOCX text, indexed body_paragraphs, tables, yellow highlights, full prev/next context, native comments, author lock summaries, and input.json candidate_groups using pure Python stdlib; applies the Removal Test to separate removable filler from highlighted spans carrying substantive academic functions; enforces a deterministic audit gate before writing unified JSON and Markdown outputs.
---

# W03 科研写作语境判别 Skill

对确定性脚本圈出的疑似 AI 式候选表达进行语境化编辑判断，核心铁律：**表层触发 ≠ 正式命中 ≠ 应修改**，同时执行**删词失真测试（Removal Test）**：只评估**高亮候选词本身**——若只删掉高亮词（保留其后的定义/边界/步骤正文）零信息损失，则必判 `"应修改"`；仅当高亮词**本身**承担定义、边界、顺序、必要导航或作者锁定时才判 `"应保留"`。**不改写原文，不扩大候选范围，不拆分分组候选，不补造事实**。

所有脚本仅使用 Python 标准库（`zipfile`、`xml.etree.ElementTree`、`re`、`json`、`hashlib`），零第三方依赖。

## 零扣分硬红线
1. **严格二元判定**：`verdict` 仅允许 `"应修改"` 或 `"应保留"`，严禁第三种模糊结论。
2. **删词失真测试（防“继承保护”误保）**：绝不因为高亮导语（如“值得注意的是，”“需要指出的是，”“综上所述，”“不可否认的是，”）**后面跟着**定义、局限或证据边界，就误把导语本身判为 `"应保留"`！只看高亮词本身：删掉高亮词后若后续定义/边界/逻辑毫发无损，必须判 `"应修改"`（并在处理方向中写明只删导语、完整保留后续边界）。
3. **仅保护高亮词本身承担的实质功能**：只有当**高亮词本身**承担以下五类功能之一时，才判 `"应保留"`：① 概念/术语定义；② 证据或推论边界（样本/条件/否定/不确定性）；③ 方法/实验步骤顺序（含测量互证）；④ 长段必要结构导航（含合理段内枚举如 `其一…其五`、`第一…第六`）；⑤ 作者批注/锁定范围明确要求保留的表述。
4. **分组候选整体判一次**：`input.json` 中 `candidate_groups` 指定的同段多高亮归并为唯一编号输出一次，结合组内整体语义判断，绝不拆分子编号或重复输出。
5. **严禁改写原文 + 实质六要素 + 统一外层字段**：`handling_direction` 绝不附带完整改写稿（`"应修改"` 写清只清理对象与不可丢失信息；`"应保留"` 写清保留理由与禁止改动边界）；六要素禁止 `"N/A"`/`"见原文"`/`"同上"`；最终 JSON 必备 `case_id`、`result`、`evidence`、`status`、`uncertainties`。

## 执行流程（5 步闭环）

### Step 0：必读输入与任务契约（强制先执行）
定位并读取当前案例的 `input.json`（及若存在的 `case.json`、`resources.yaml`）与 `common/task-instruction.txt`、`common/output-requirements.md`、`task.md`，确认 `case_id`、`.docx` 路径、预期 `sha256`、`candidate_groups`（含 `reference_boundary`）。若关键材料缺失，按异常处理诚实报告，绝不编造。

### Step 1：确定性解析 DOCX、全量段落索引与分组边界
运行纯标准库提取脚本（输出带编号的 `body_paragraphs` 全量正文索引，以及每条候选的原文段、前/后段全文、黄色高亮、Word 批注全文、顶部作者锁定摘要与 `reference_boundary`）：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 /skills/weekly-skill/scripts/extract_candidates.py \
  --input-json <path/to/input.json> \
  --out /app/work/candidates_extracted.json \
  --summary-out /app/work/candidates_summary.txt
```
（若仅提供 `.docx` 无 `input.json`，可用 `--docx <path.docx> --case-id <CASE_ID>`。）

### Step 2：语境化判别与起草 `/app/work/judgments_draft.json`
1. 完整阅读 `/app/work/candidates_summary.txt`，跨节远距回查（结果/讨论/局限/命题/伦理）时直接查阅 `/app/work/candidates_extracted.json` 中的 `body_paragraphs`。
2. 严格按 [references/CONTEXT_JUDGMENT_RUBRIC.md](references/CONTEXT_JUDGMENT_RUBRIC.md) 执行**删词失真测试**逐项判断：
   - 先隔离高亮候选词与后随正文：若仅删高亮词零信息损失 → `"应修改"`；
   - 若删高亮词会破坏定义、样本/否定/证据边界、方法顺序、必要结构导航或违背作者锁定 → `"应保留"`；
   - `traceable_evidence` 须含段落定位（如 `paragraph[i]`，跨段可同时引用远距 `paragraph[j]`）+ 原文带引号短摘 + 相关批注/作者要求；
   - `handling_direction` 只给方向与边界，绝不输出完整改写稿。
3. 将草稿写入 `/app/work/judgments_draft.json`：
```json
{
  "case_id": "C01",
  "judgments": [
    {
      "candidate_id": "C01-1",
      "observed_features": "普通语言描述高亮词本身的表层特征（区分表层触发与编辑问题）",
      "verdict": "应修改",
      "context_function": "经删词失真测试，说明高亮词本身是否承担实质学术功能",
      "traceable_evidence": "paragraph[3] 原文“……”及批注/远距段落依据……",
      "handling_direction": "只写清理/收紧方向与不可丢失信息，或保留理由与禁止改动边界（绝不改写原文）"
    }
  ]
}
```

### Step 3：确定性审计门控（未通过禁止交付）
运行审计脚本校验编号 100% 一一对应、无拆分组、严格二元判定、实质六要素（拦截 `"N/A"`/`"见原文"`）、无改写稿、依据真实可回查（支持 `body_paragraphs` 跨段核验）：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 /skills/weekly-skill/scripts/verify_judgments.py \
  --extracted /app/work/candidates_extracted.json \
  --judgments /app/work/judgments_draft.json \
  --out /app/work/audit_report.json
```
若返回码非 0，逐条修复 `/app/work/judgments_draft.json` 后重跑，直至 `passed: true`。

### Step 4：生成最终结构化交付物
审计通过后，写出符合统一外层字段契约的 `/app/output/result.json`（`allow_nan=False`）及可读 Markdown 判别表：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 /skills/weekly-skill/scripts/write_w03_outputs.py \
  --extracted /app/work/candidates_extracted.json \
  --judgments /app/work/judgments_draft.json \
  --audit /app/work/audit_report.json \
  --out-json /app/output/result.json \
  --out-md /app/output/judgment_report.md
```

## 异常处理与诚实记录
- **SHA-256 不匹配或存在未编号黄色高亮**：脚本自动记录到 `uncertainties`，绝不扩项。
- **输入缺失或损坏**：输出含统一外层字段的 `/app/output/result.json`，将 `status` 设为 `"无法判断"` 或 `"失败"`，如实记录缺失项与影响。
