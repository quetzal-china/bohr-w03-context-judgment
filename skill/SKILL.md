---
name: bohr-w03-context-judgment
description: Contextual editing judgment for script-flagged AI-like expressions in scientific manuscripts (W03). Extracts DOCX text, tables, yellow highlights, native comments, and input.json candidate_groups using pure Python stdlib, applies a 5-gate academic context decision tree to output strict binary verdicts ("应修改" / "应保留") without rewriting or expanding scope, and enforces a deterministic audit gate before writing unified JSON and Markdown outputs.
---

# W03 科研写作语境判别 Skill

对确定性脚本圈出的疑似 AI 式候选表达进行语境化编辑判断：把“表层形式触发”与“构成编辑问题”严格分开，保护定义、证据边界、方法顺序、伦理限定与必要结构导航；**不改写原文，不扩大候选范围，不拆分分组候选，不补造事实**。

所有脚本仅使用 Python 标准库（`zipfile`、`xml.etree.ElementTree`、`re`、`json`、`hashlib`），不依赖 `python-docx`、`cv2` 等第三方库。

## 零扣分硬红线
1. **严格二元判定**：每条候选的 `verdict` 仅允许 `"应修改"` 或 `"应保留"`，严禁第三种模糊结论。
2. **分组候选只判一次**：`input.json` 中 `candidate_groups` 指定的同段多处序数高亮（如 `C01-8`、`C03-12`）合并为唯一候选编号，结合组内各项整体输出一次判断，绝不拆分成子编号或重复条目。
3. **100% 边界对齐**：逐项覆盖输入中的全部冻结候选编号，不漏项、不扩项（未标注候选编号的句子严禁纳入判别对象）。
4. **严禁改写原文**：`handling_direction` 只写处理方向（`应修改` 写清“只清理什么 + 不可丢失什么”；`应保留` 写清“保护的学术功能”），严禁附带改写稿或替换段。
5. **六要素与统一外层字段齐全**：每条候选必备 `candidate_id`、`observed_features`、`verdict`、`context_function`、`traceable_evidence`、`handling_direction`；最终 JSON 必备外层字段 `case_id`、`result`、`evidence`、`status`、`uncertainties`。

## 执行流程（5 步闭环）

### Step 0：必读输入与任务契约（强制先执行）
开始处理前，先定位并读取当前案例的输入与契约文件（按环境实际路径检查）：
- `input.json`（及若存在的 `case.json`、`resources.yaml`）：确认 `case_id`、`.docx` 相对路径、预期 `sha256`、`candidate_groups` 分组映射与逐案说明。
- `common/task-instruction.txt`、`common/output-requirements.md`（及若存在的 `task.md`）：核对共用要求与输出契约。
- 若关键输入文件缺失或 `.docx` 无法读取，不得编造结果，直接按“异常处理”输出 `status: "失败"` 或 `"无法判断"` 并记录 `uncertainties`。

### Step 1：确定性解析 DOCX 与分组归一化
运行纯标准库提取脚本（自动解析正文、表格、黄色高亮、`word/comments.xml` 原生批注，并按 `input.json` 的 `candidate_groups` 归并同段多高亮）：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 /skills/weekly-skill/scripts/extract_candidates.py \
  --input-json <path/to/input.json> \
  --out /app/work/candidates_extracted.json \
  --summary-out /app/work/candidates_summary.txt
```
（若环境中无 `input.json` 仅提供 `.docx`，可用 `--docx <path.docx> --case-id <CASE_ID>` 替代。）

### Step 2：语境化判别与起草 `/app/work/judgments_draft.json`
1. 完整阅读 `/app/work/candidates_summary.txt`；对进阶/挑战案例（需跨节核对结果、讨论、局限、命题或伦理边界）同步查阅 `/app/work/candidates_extracted.json` 中的全文段落与表格。
2. 严格按 [references/CONTEXT_JUDGMENT_RUBRIC.md](references/CONTEXT_JUDGMENT_RUBRIC.md) 的五道闸门逐项判断：
   - 先核对作者锁定与批注约束；
   - 再核对是否承担定义、证据边界、否定范围、方法顺序、测量互证、伦理边界或必要导航（命中即 `应保留`，防止严重误伤）；
   - 对确认属于无信息包装、机械套话或越界管理处方者判 `应修改`，并在 `handling_direction` 中同时指明**清理对象**与**不可丢失的核心信息**；
   - `traceable_evidence` 必须包含**段落定位 + 原文带引号短摘**（以及相关批注/作者要求）。
3. 将结果写入 `/app/work/judgments_draft.json`：
```json
{
  "case_id": "C01",
  "judgments": [
    {
      "candidate_id": "C01-1",
      "observed_features": "普通语言描述观察到的表层特征（区分表层触发与编辑问题）",
      "verdict": "应保留",
      "context_function": "结合本句及上下文说明其承担的学术功能",
      "traceable_evidence": "paragraph[3] 原文“……”及批注……",
      "handling_direction": "说明保留理由（若为应修改，则写明只清理对象及不可丢失信息，不改写原文）"
    }
  ]
}
```

### Step 3：确定性审计门控（未通过禁止交付）
运行审计脚本校验编号 100% 一一对应、无拆分组候选、严格二元判定、六要素齐全、无改写稿、依据真实可回查：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 /skills/weekly-skill/scripts/verify_judgments.py \
  --extracted /app/work/candidates_extracted.json \
  --judgments /app/work/judgments_draft.json \
  --out /app/work/audit_report.json
```
- 若返回码非 0（存在 `hard_errors`），逐条修复 `/app/work/judgments_draft.json` 后重跑 Step 3，直至 `passed: true`；同时审阅 `warnings`（如 R3 保留边界提示或分组覆盖提示）。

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
- **SHA-256 不匹配或存在未编号黄色高亮**：脚本会自动记录到 `uncertainties`，不擅自扩项。
- **输入材料缺失或损坏**：绝不编造候选或结论；输出含统一外层字段的 `/app/output/result.json`，将 `status` 设为 `"无法判断"` 或 `"失败"`，并在 `uncertainties` 中写明缺失文件与影响。
- **单条候选语境缺失**：若因原文截断确实无法判断，不可静默丢弃；可在 `--allow-failed-audit --status 部分完成 --uncertainty "<原因>"` 下如实记录。
