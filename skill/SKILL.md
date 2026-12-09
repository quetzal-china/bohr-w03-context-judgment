---
name: bohr-w03-context-judgment
description: Contextual editing judgment for script-flagged AI-like expressions in scientific manuscripts (W03). Extracts DOCX text, tables, yellow highlights, full prev/next paragraph context, native comments, author lock summaries, and input.json candidate_groups (with reference_boundary) using pure Python stdlib; applies a strict anti-false-positive rubric to output binary verdicts ("应修改" / "应保留") without rewriting or expanding scope; enforces a deterministic audit gate before writing unified JSON and Markdown outputs.
---

# W03 科研写作语境判别 Skill

对确定性脚本圈出的疑似 AI 式候选表达进行语境化编辑判断，核心铁律：**表层触发 ≠ 正式命中 ≠ 应修改**。仅在表达于当前语境确属无信息包装、空洞套话、机械过渡、冗余元话语或越界推论时判 `"应修改"`；凡承担概念定义、证据/推论边界、方法顺序、长段必要导航（含合理段内枚举）或作者锁定保护者，一律判 `"应保留"`。**不改写原文，不扩大候选范围，不拆分分组候选，不补造事实**。

所有脚本仅使用 Python 标准库（`zipfile`、`xml.etree.ElementTree`、`re`、`json`、`hashlib`），零第三方依赖。

## 零扣分硬红线
1. **严格二元判定**：`verdict` 仅允许 `"应修改"` 或 `"应保留"`，严禁第三种模糊结论。
2. **分组候选整体判一次**：`input.json` 中 `candidate_groups` 指定的同段多高亮（如 `C01-8` 的 `其一…其五`、`C03-12` 的 `第一…第六`）归并为唯一编号输出一次，且判别必须覆盖组内成员整体语义，绝不拆分子编号或只看第一项。
3. **反误杀五类保护**：凡承担 ① 概念/术语定义、② 证据或推论边界（样本/条件/否定/不确定性）、③ 方法/实验步骤顺序、④ 长段必要结构导航（含合理段内枚举）、⑤ 作者批注/锁定范围保护之一，一律判 `"应保留"`。
4. **严禁改写原文，写清双向边界**：`handling_direction` 绝不附带完整改写稿；判 `"应修改"` 须指明具体收紧/去包装方向及**不可丢失的核心信息**；判 `"应保留"` 须说明保留原因及**禁止改动/削弱的边界**。
5. **实质六要素 + 统一外层字段**：每条候选六要素必须非空实质（禁 `"N/A"`/`"见原文"`/`"同上"`）；最终 JSON 必备 `case_id`、`result`、`evidence`、`status`、`uncertainties`。

## 执行流程（5 步闭环）

### Step 0：必读输入与任务契约（强制先执行）
定位并读取当前案例的 `input.json`（及若存在的 `case.json`、`resources.yaml`）与 `common/task-instruction.txt`、`common/output-requirements.md`、`task.md`，确认 `case_id`、`.docx` 路径、预期 `sha256`、`candidate_groups`（含 `reference_boundary`）。若关键材料缺失，按异常处理诚实报告，绝不编造。

### Step 1：确定性解析 DOCX、上下段语境与分组边界
运行纯标准库提取脚本（输出每条候选的原文段、前一段/后一段全文、黄色高亮、匹配 Word 批注全文、顶部作者锁定摘要与 `reference_boundary` 提示）：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 /skills/weekly-skill/scripts/extract_candidates.py \
  --input-json <path/to/input.json> \
  --out /app/work/candidates_extracted.json \
  --summary-out /app/work/candidates_summary.txt
```
（若仅提供 `.docx` 无 `input.json`，可用 `--docx <path.docx> --case-id <CASE_ID>`。）

### Step 2：语境化判别与起草 `/app/work/judgments_draft.json`
1. 完整阅读 `/app/work/candidates_summary.txt`（重点核对 `Prev Paragraph` / `Next Paragraph`、`Word Comment`、`AUTHOR LOCK` 与 `REFERENCE_BOUNDARY`），需远距跨节回查时查阅 `/app/work/candidates_extracted.json`。
2. 严格按 [references/CONTEXT_JUDGMENT_RUBRIC.md](references/CONTEXT_JUDGMENT_RUBRIC.md) 逐项判断：
   - 优先核对作者锁定与批注，再逐一排除五类必须保留的实质功能；
   - 对 `candidate_groups` 合并项须结合组内全部成员语义整体评估，不可把段内合理枚举误判为机械段首套话；
   - `traceable_evidence` 须含段落定位 + 原文带引号短摘 + 批注/作者要求；
   - `handling_direction` 写清具体方向与保护边界，绝不输出完整改写稿。
3. 将草稿写入 `/app/work/judgments_draft.json`：
```json
{
  "case_id": "C01",
  "judgments": [
    {
      "candidate_id": "C01-1",
      "observed_features": "普通语言描述观察到的表达特征（区分表层触发与编辑问题）",
      "verdict": "应保留",
      "context_function": "结合本段及前后/远距上下文说明其具体学术功能",
      "traceable_evidence": "paragraph[3] 原文“……”及 Word 批注/作者锁定要求……",
      "handling_direction": "说明保留原因与禁止改动的边界（若为应修改，则写明具体收紧/去包装方向及不可丢失信息，绝不写完整改写稿）"
    }
  ]
}
```

### Step 3：确定性审计门控（未通过禁止交付）
运行审计脚本校验编号 100% 一一对应、无拆分组、分组语义覆盖完整、严格二元判定、实质六要素（拦截 `"N/A"`/`"见原文"`）、无改写稿、依据真实可回查：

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
