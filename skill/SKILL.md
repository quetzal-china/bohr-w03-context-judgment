---
name: bohr-w03-context-judgment
description: Contextual editing judgment for script-flagged AI-like expressions in scientific manuscripts (W03). Extracts DOCX text, indexed body_paragraphs, tables, yellow highlights, full prev/next context, native comments, author lock summaries, and ranked input.json candidate_groups using pure Python stdlib; checks evidentiary support before applying the Removal Test to separate overclaims and removable filler from protected academic functions; enforces a deterministic audit gate before writing unified JSON and Markdown outputs.
---

# W03 科研写作语境判别 Skill

对确定性脚本圈出的疑似 AI 式候选表达进行语境化编辑判断，核心原则：**表层触发 ≠ 正式命中 ≠ 应修改**，按“**先查证据支撑 → 再做删词失真测试**”两步精准判别，**不改写原文，不扩大候选范围，不拆分分组候选，不补造事实**。

所有脚本仅使用 Python 标准库（`zipfile`、`xml.etree.ElementTree`、`re`、`json`、`hashlib`），零第三方依赖。

## 零扣分硬红线
1. **严格二元判定**：`verdict` 仅允许 `"应修改"` 或 `"应保留"`，严禁第三种模糊结论。
2. **先查证据支撑，再做删词失真测试**：
   - **分支 A（证据超界优先判修改）**：先核对高亮主张是否超出原文所引用的观察结果、样本数据或局限性（如从观察性/相关性研究过度推出强指令性管理处方或因果飞跃）。即使该高亮词带有实质含义，只要超出证据/局限支撑范围，即判 **`"应修改"`**，并在 `handling_direction` 中指明超界推论/处方及**必须保留的原始观察、数据或局限边界**。
   - **分支 B（删词失真测试，防导语“继承保护”）**：若高亮内容未超界，再只评估**高亮词本身**——若只删掉高亮词（如 `值得注意的是，`、`需要指出的是，`、`综上所述，`）而完整保留后续定义/边界/步骤正文时零信息损失，必须判 **`"应修改"`**（只删导语、保留后续边界）。
3. **仅保护高亮词本身承担的实质功能**：只有当**高亮词本身**未超界且承担以下五类功能之一时，才判 `"应保留"`：① 概念/术语定义；② 证据或推论边界（样本/条件/否定/不确定性）；③ 方法/实验步骤顺序（含测量互证）；④ 长段必要结构导航（含合理段内枚举如 `其一…其五`、`第一…第六`）；⑤ 作者批注/锁定范围明确要求保留的表述。
4. **分组候选整体判一次**：`input.json` 中 `candidate_groups` 指定的同段多高亮归并为唯一编号输出一次，结合组内整体语义判断，绝不拆分子编号或重复输出。
5. **严禁改写原文 + 实质六要素 + 统一外层字段**：`handling_direction` 绝不附带完整改写稿；六要素严禁空值或敷衍占位符（`见原文`/`同上`/`略`/`无`/`N/A`/`TBD`）；最终 JSON 必备 `case_id`、`result`、`evidence`、`status`、`uncertainties`。

## 执行流程（5 步闭环）

### Step 0：必读输入与任务契约（强制先执行）
定位并读取当前案例的 `input.json`（及若存在的 `case.json`、`resources.yaml`）与 `common/task-instruction.txt`、`common/output-requirements.md`、`task.md`，确认 `case_id`、`.docx` 路径、预期 `sha256`、`candidate_groups`（含 `reference_boundary`）。若关键材料缺失，按异常处理诚实报告，绝不编造。

### Step 1：确定性解析 DOCX、全量段落索引与分组边界
运行纯标准库提取脚本（输出带编号的 `body_paragraphs` 全量正文索引，按匹配强度排序归并 `candidate_groups`，并输出每条候选的原文段、前/后段全文、黄色高亮、Word 批注全文、顶部作者锁定摘要与 `reference_boundary`）：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 /skills/weekly-skill/scripts/extract_candidates.py \
  --input-json <path/to/input.json> \
  --out /app/work/candidates_extracted.json \
  --summary-out /app/work/candidates_summary.txt
```
（若仅提供 `.docx` 无 `input.json`，可用 `--docx <path.docx> --case-id <CASE_ID>`。）

### Step 2：语境化判别与起草 `/app/work/judgments_draft.json`
1. 完整阅读 `/app/work/candidates_summary.txt`，跨节远距回查（结果/讨论/局限/命题/伦理）时直接查阅 `/app/work/candidates_extracted.json` 中的 `body_paragraphs`。
2. 严格按 [references/CONTEXT_JUDGMENT_RUBRIC.md](references/CONTEXT_JUDGMENT_RUBRIC.md) 逐项判断：
   - **先查证据支撑**：若高亮主张超出所引观察、数据或局限边界（如超界管理处方/因果飞跃）→ `"应修改"`，点明超界推论并列出必须保留的原始观察/局限；
   - **再做删词失真测试**：若未超界且仅删高亮词本身零信息损失（如可删导语）→ `"应修改"`，只删导语并保留后续边界；
   - **实质功能保护**：若高亮词本身承担五类实质学术功能之一 → `"应保留"`，写清保留原因与禁止改动边界；
   - `traceable_evidence` 须含准确段落定位（如 `paragraph[i]`，跨段可同时引用远距 `paragraph[j]`）+ 原文带引号短摘 + 相关批注/作者要求；每条引文须与所标段落一致。
3. 将草稿写入 `/app/work/judgments_draft.json`：
```json
{
  "case_id": "C01",
  "judgments": [
    {
      "candidate_id": "C01-1",
      "observed_features": "普通语言描述高亮词本身的表层特征（区分表层触发与编辑问题）",
      "verdict": "应修改",
      "context_function": "说明高亮主张是否超出证据支撑，或经删词失真测试是否承担实质学术功能",
      "traceable_evidence": "paragraph[3] 原文“……”及批注/远距段落依据……",
      "handling_direction": "只写清理/收紧方向与必须保留的观察/边界，或保留理由与禁止改动边界（绝不改写原文）"
    }
  ]
}
```

### Step 3：确定性审计门控（未通过禁止交付）
运行审计脚本校验编号 100% 一一对应、无拆分组、严格二元判定、非空且无敷衍占位符、无改写稿、依据真实可回查（并对越界段落定位、引文与定位不符、额外未命中引文及极短字段给出针对性 `WARN` 提示复核）：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 /skills/weekly-skill/scripts/verify_judgments.py \
  --extracted /app/work/candidates_extracted.json \
  --judgments /app/work/judgments_draft.json \
  --out /app/work/audit_report.json
```
若返回码非 0（存在 `hard_errors`），逐条修复后重跑直至 `passed: true`；若出现定位/引文类 `warnings`，对相应段落做一次快速复核修正。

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
