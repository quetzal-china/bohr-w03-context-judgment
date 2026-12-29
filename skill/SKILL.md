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
   - **高亮本身提出主张**：对照原文结果与局限，若把相关写成因果，或把局部观察推成普遍处方，判 **`"应修改"`**。只收紧超界部分，点名保留的观察和证据边界。
   - **局部删词**：只在脑中删去高亮部分，保留其余正文。若删后结论、范围、逻辑及导航均完整，高亮属于可删包装，判 **`"应修改"`**。例如高亮仅为“值得注意的是”，只清理导语，明确保留其后适用人群；高亮本身限制适用人群时，保护该限制。
3. **保护高亮承担的功能与作者锁定内容**：若删后失去定义、条件、否定、证据强度、测量互证、方法顺序或必要导航，判 `"应保留"`，指出具体损失。遇到作者锁定，先查清锁定的是高亮本身还是相邻正文；同一高亮同时含可删成分和受保护成分时，若判修改，必须指明可清理的最小片段及完整保留的内容。
4. **分组候选整体判一次**：`input.json` 中 `candidate_groups` 指定的同段多高亮归并为唯一编号输出一次，结合组内整体语义判断，绝不拆分子编号或重复输出。
5. **严禁改写原文 + 实质六要素 + 统一外层字段**：`handling_direction` 绝不附带完整改写稿；六要素严禁空值或敷衍占位符（`见原文`/`同上`/`略`/`无`/`N/A`/`TBD`）；最终 JSON 必备 `case_id`、`result`、`evidence`、`status`、`uncertainties`。

## 执行流程（5 步闭环）

### Step 0：必读输入与任务契约（强制先执行）
读取当前案例的 `input.json` 与其指向的 `common_task`、`common_output`，相对路径从 `input.json` 所在目录解析。确认 `case_id`、`.docx` 路径、预期 `sha256` 及 `candidate_groups`（含 `reference_boundary`）。作者范围和锁定以 Word 正文、表格及批注为准。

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
2. 按上文逐项判断。组内序数须连同各自引出的内容一起读，说明它们的顺序、区别或衔接作用，再给一个组结论。更多语境示例见 [判别参考](references/CONTEXT_JUDGMENT_RUBRIC.md)。
   - `traceable_evidence` 优先引用候选所在句、相邻段或任务指定锚点中直接支持判断的原文短摘。每条引文前标自己的 `paragraph[i]`；若结论依赖跨节依据，先指明候选中的主张，再补引相应结果、局限或作者锁定并说明两者关系。
   - 同段出现相同短语时，按高亮和批注的段内字符范围（从 0 起，含起点、不含终点）核对锁定位置，用相邻原文区别两处。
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
有 `hard_errors` 时修复并重跑。对锁定边界、分组缺项和引文类 `warnings` 回查原文：确认修改方向完整保留被锁定的信息，按声明的段首锚点和组成员找回漏项，并核对引文出处及其与结论的关系。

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

若声明的组仍未找到原文锚点，写出脚本会自动记录组 ID 及其缺项影响。有已完成的判别时标为“部分完成”，没有判别时标为“无法判断”。

## 异常处理与诚实记录
- **SHA-256 不匹配或存在未编号黄色高亮**：脚本自动记录到 `uncertainties`，绝不扩项。
- **输入缺失或损坏**：输出含统一外层字段的 `/app/output/result.json`，将 `status` 设为 `"无法判断"` 或 `"失败"`，如实记录缺失项与影响。
