<p align="center">
  <img src="assets/hero-banner.svg" alt="Bohr W03 Scientific Writing Context Judgment Hero Banner" width="100%" />
</p>

<h1 align="center">Bohr W03 · Scientific Writing Context Judgment</h1>

<p align="center">
  <strong>科研写作 AI 特征语境判别 Skill —— 纯 Python 标准库（Zero <code>python-docx</code>/<code>cv2</code>）· 先查证据支撑 + 删词失真测试 · 4 级排序分组锚定 · 逐引文定位审计</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Bohrium_Live-%233%20%2F%2014%20(Podium)%20%C2%B7%2074.67-16a34a?style=flat-square&logo=github" alt="Bohrium Rank #3 / 14 · 74.67" />
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776ab?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/Dependencies-Pure%20Stdlib%20(Zero%20docx%2Fcv2)-0ea5e9?style=flat-square" alt="Pure Python Stdlib" />
  <img src="https://img.shields.io/badge/Pytest-17%2F17%20Passed%20(2.95s)-22c55e?style=flat-square&logo=pytest&logoColor=white" alt="Pytest 17/17 Passed" />
  <img src="https://img.shields.io/badge/Harbor_Pack-PASS%20(7%20files%20%C2%B7%2091.0%20KB)-6366f1?style=flat-square" alt="Harbor Pack Checked" />
  <img src="https://img.shields.io/badge/Challenge-Bohrium%20Dec%202026%20Open%20Submission-f59e0b?style=flat-square" alt="Bohrium Challenge Submission" />
</p>

<p align="center">
  <a href="#highlights">✨ 核心亮点</a> ·
  <a href="#before-after">🔍 效果对比</a> ·
  <a href="#architecture">🏗️ 系统架构</a> ·
  <a href="#quickstart">⚡ 30秒快速演示</a> ·
  <a href="#benchmarks">📊 真实评测与验证</a> ·
  <a href="#structure">📁 仓库结构</a>
</p>

---

> **Bohrium AI Product Challenge (Dec 2026) — W03 赛道领奖台实测战绩**
> 当前 Live 排名 **`#3 / 14`（Podium）**，得分 **`74.67`**（`4/5` 提交额度）。全套 `skill/` 仅包含 **7 个纯 UTF-8 文本文件（`91.0 KB`）**，100% Python 标准库（零 `python-docx`、零 `cv2`），本地 **`17 / 17` pytest 全绿**。

<a id="highlights"></a>
## ✨ 核心亮点：把“表层 AI 特征”与“真正的编辑问题”精准解耦

单纯依赖正则词表或 AI 检测器审阅科研论文，极易把**临床适用边界、因果否定限定、多路径机制枚举（`第一…第六`）**误伤为“AI 味儿”；而简单放行又容易漏掉**观察性研究越界推论**与**躲在科学边界前的空洞导语**。**Bohr W03** 坚持核心铁律：**表层触发 ≠ 正式命中 ≠ 应修改**，以确定性解析与审计门控守住科研严谨性。

| 科研语境判别痛点（规则脚本 / 通用 LLM） | Bohr W03 确定性闭环方案（Pure Stdlib） |
| :--- | :--- |
| **漏判超界管理处方 / 因果飞跃**：只看当前句，误把观察性研究强推的政策指令当“有实质内容”放行 | **先查证据支撑（Branch A 最高优先级）**：导出全量带索引 `body_paragraphs`，跨节回查结果/讨论/局限性，凡主张超出观察数据支撑即判 **`应修改`** 并明示须保留的原始观察 |
| **空洞导语“继承”后文边界保护**：见到 `值得注意的是，本结论仅适用于健康成人` 就把导语误判保留 | **删词失真测试（Branch B Removal Test）**：仅对高亮词本身做局部删词实验——只删 `值得注意的是，` 零信息损失即判 **`应修改`**，绝不让导语蹭边界保护 |
| **文末纯文本提及覆盖 6 高亮分组锚点**：文档附注再次提到 `C03-12`（0 高亮），覆盖掉前文 6 处序数高亮段 | **4 级排序分组锚定（`_score_group_match`）**：`anchor+highlight` (Tier 4) > `comment_id+highlight` (Tier 3) > `text_id+highlight` (Tier 2) > `fallback` (Tier 1)，弱提及降级归档 `table_notes`，绝不覆盖强锚点 |
| **模糊第三结论 / 拆分组 / 擅自改写原文**：输出“视情况微调”、拆成 `C03-12a/b` 或夹带完整替换稿 | **7 类硬拦截审计门控（`verify_judgments.py`）**：严格锁死 `{"应修改", "应保留"}` 二元判定、100% ID 一一对应不拆分组、拦截显式敷衍占位符（`见原文`/`同上`/`N/A`）及一切改写字段/改写稿 |
| **一条真引文夹带假引文 / 字数一刀切误杀**：`any(quote in doc)` 漏检次条捏造引文，或误杀精炼 6 字边界 | **逐引文定位核验 + 零误拦分级**：检测越界 `paragraph[99]`、段落错配与额外未命中引文（触发精准 `WARN`）；将精炼 6 字边界（如 `保留因果否定`）降为 `BRIEF_SUBSTANTIVE_FIELD` 柔和提示，避免误拦 |
| **第三方库在隔离沙箱易崩**：`python-docx` / `lxml` / `cv2` 存在环境与二进制轮子冲突 | **100% Python 标准库零依赖**：仅用 `zipfile`、`xml.etree.ElementTree`、`re`、`json`、`hashlib`，经 `sys.modules["docx"]=None` & `cv2=None` 隔离测试与 AST 静态检查锁死 |

---

<a id="before-after"></a>
## 🔍 效果对比（Before vs. After）

<p align="center">
  <img src="assets/before-after.svg" alt="Bohr W03 Before and After Context Judgment Comparison" width="100%" />
</p>

---

<a id="architecture"></a>
## 🏗️ 系统架构（5 步闭环）

<p align="center">
  <img src="assets/architecture.svg" alt="Bohr W03 5-Step Closed-Loop Architecture" width="100%" />
</p>

1. **`skill/scripts/extract_candidates.py`**：纯标准库解析 `.docx` 正文、表格、黄色高亮（`w:highlight` + 10 种黄色 `w:shd`）与原生 `word/comments.xml`；执行 4 级排序归并 `candidate_groups`、校验 SHA-256，并输出带索引的全量 `body_paragraphs`、前后段全文、批注全文、作者锁定摘要及 `reference_boundary`。
2. **`skill/references/CONTEXT_JUDGMENT_RUBRIC.md`**：指导执行模型严格按 **Step A（先查证据支撑）→ Step B（再做删词失真测试）→ 五类实质学术功能保护** 完成判别，禁止改写原文。
3. **`skill/scripts/verify_judgments.py`**：交付前确定性硬审计——校验 ID 100% 一一对应、无拆分组、严格二元判定、无敷衍占位符、无改写稿，并执行逐引文 `paragraph[i]` 定位核验与精炼字段防误拦分级。
4. **`skill/scripts/write_w03_outputs.py`**：封装统一外层契约（`case_id`, `result`, `evidence`, `status`, `uncertainties`），以 `allow_nan=False` 输出 `result.json` 与可读 Markdown 判别表；审计未过默认拒签 `status="成功"`。

---

<a id="quickstart"></a>
## ⚡ 30 秒现场演示（One-Command Quickstart）

无需安装任何第三方依赖，一条命令即可在临时目录动态合成含 4 条原生批注、6 成员分组 `C03-12` 及文末 0 高亮纯文本提及的 `.docx`，完整演练 **“排序分组锚定 → 硬拦截翻车草稿 → 两步法+6字精炼边界放行 → 契约落盘”** 全闭环（如需持久化产物，可加 `--out-dir ./tmp_w03_demo`）：

```bash
PYTHONDONTWRITEBYTECODE=1 python examples/demo.py
```

### 真实运行输出（实测耗时 `84.5 ms`）

```text
==============================================================================================
BOHR W03 | SCIENTIFIC CONTEXT JUDGMENT - LIVE 30s ROADSHOW DEMO
==============================================================================================
Runtime Engine : Python 3.13.17 pure stdlib | python-docx=NONE | cv2=NONE | Verified=True
Source DOCX    : C03_roadshow_demo.docx (SHA-256=1db0ec454dcd2ac9..., match=True)
Parsed Scope   : 4 candidates ['C03-1', 'C03-2', 'C03-3', 'C03-12'] | body_paragraphs=8 | comments=4 | tables=1
Ranked Anchor  : C03-12 locked to paragraph[1] (6 highlights) -> later 0-highlight mention demoted to table_notes!

[STAGE 1] Sloppy Draft (Fuzzy Verdict / Fake Quote / Rewrite / Split Group) -> verify_judgments.py
  Gate Verdict : FAIL (BLOCKED) | Hard Errors=8 | Warnings=5
  +-----------+---------+---------------------------------------------------+
  | Candidate | Status  | Deterministic Hard Errors Blocked                 |
  +-----------+---------+---------------------------------------------------+
  | C03-1     | BLOCKED | INVALID_VERDICT                                   |
  | C03-2     | BLOCKED | SHALLOW_OR_PLACEHOLDER_FIELD, UNGROUNDED_EVIDENCE |
  | C03-3     | BLOCKED | FORBIDDEN_REWRITE_FIELD, FORBIDDEN_REWRITE_DRAFT  |
  | C03-12a   | BLOCKED | SPLIT_CANDIDATE_GROUP                             |
  | C03-12b   | BLOCKED | SPLIT_CANDIDATE_GROUP                             |
  | C03-12    | BLOCKED | MISSING_CANDIDATE_ID                              |
  +-----------+---------+---------------------------------------------------+

[STAGE 2] Clean Evidentiary-Check + Removal-Test Judgment -> verify_judgments.py
  Gate Verdict : PASS (APPROVED) | Verified=4/4 | Hard Errors=0 | Advisory Warnings=1
  +-----------+---------------------------------+---------+--------------------------------+------+
  | Candidate | Decision Path                   | Verdict | Audit Verification             | Gate |
  +-----------+---------------------------------+---------+--------------------------------+------+
  | C03-1     | Branch A: Evidentiary Overclaim | 应修改  | Cross-para P[3]+P[5] verified  | PASS |
  | C03-2     | Branch B: Removal Test (Opener) | 应修改  | Strip opener, keep boundary    | PASS |
  | C03-3     | Protected Boundary (6-char dir) | 应保留  | 6-char '保留因果否定' advisory | PASS |
  | C03-12    | 6-Member Group (Consolidated)   | 应保留  | 6 highlights -> 1 entry        | PASS |
  +-----------+---------------------------------+---------+--------------------------------+------+

[STAGE 3] Contract-Validated Deliverables -> write_w03_outputs.py
  Outer Contract : ['case_id', 'result', 'evidence', 'status', 'uncertainties'] -> VALID (allow_nan=False)
  Final Status   : status=成功 | revise=2 | keep=2 | groups=['C03-12']
  Artifacts      : result.json (6998 B), judgment_report.md (4079 B)
  Cleanup        : Ephemeral temp dir auto-cleaned (pass --out-dir to persist)
  Total Elapsed  : 84.5 ms
==============================================================================================
```

### 在生产 Agent Harness 中运行完整 CLI 流水线

```bash
# Step 1: 纯 stdlib 解析 .docx、全量段落索引与排序分组锚定
PYTHONDONTWRITEBYTECODE=1 python3 skill/scripts/extract_candidates.py \
  --input-json <path/to/input.json> \
  --out /app/work/candidates_extracted.json \
  --summary-out /app/work/candidates_summary.txt

# Step 2: 依据 skill/references/CONTEXT_JUDGMENT_RUBRIC.md 起草 /app/work/judgments_draft.json

# Step 3: 确定性审计门控（硬错误返回退出码 1；定位/引文/精炼字段给针对性 WARN）
PYTHONDONTWRITEBYTECODE=1 python3 skill/scripts/verify_judgments.py \
  --extracted /app/work/candidates_extracted.json \
  --judgments /app/work/judgments_draft.json \
  --out /app/work/audit_report.json

# Step 4: 生成统一契约 result.json (allow_nan=False) 与 Markdown 判别表
PYTHONDONTWRITEBYTECODE=1 python3 skill/scripts/write_w03_outputs.py \
  --extracted /app/work/candidates_extracted.json \
  --judgments /app/work/judgments_draft.json \
  --audit /app/work/audit_report.json \
  --out-json /app/output/result.json \
  --out-md /app/output/judgment_report.md
```

---

<a id="benchmarks"></a>
## 📊 真实评测、演进轨迹与本地验证

### 1. Bohrium 在线实时榜单（Dec 2026）

| 指标 | 实测结果 | 说明 |
| :--- | :--- | :--- |
| **Live Rank** | **`#3 / 14`** | W03 赛道领奖台（Podium） |
| **Live Score** | **`74.67`** | 纯标准库确定性解析与审计闭环实测成绩 |
| **Quota Used** | **`4 / 5`** | 通过 `v1 → v2 → v3 → v4` 四次定向升级达成 |

### 2. 版本演进轨迹（对应真实 Git 提交）

| 版本 | Commit | 核心升级 |
| :--- | :--- | :--- |
| **`v1`** | `444beec` | 纯 stdlib `.docx` 解析器 + `candidate_groups` 归并 + 严格二元判定与禁改写审计 |
| **`v2`** | `d574a48` | 暴露前/后段全文与 `reference_boundary`；新增反误杀准则与分组语义覆盖门控 |
| **`v3`** | `d774f4b` | 引入 **删词失真测试（Removal Test）** 防导语误保；分组语义校验降级为非阻塞提醒；导出全量索引 `body_paragraphs` |
| **`v4`** | `c2f9e8b` | 确立 **先查证据支撑（Pre-Removal Evidentiary Check）**；升级 **4 级排序分组锚定** 根治后部纯文本覆盖；上线 **逐引文定位核验** 并放行 `<8` 字精炼边界（如 `保留因果否定`） |

### 3. 本地自动化验证命令与结果

| 验证项 | 命令 | 实测结果 |
| :--- | :--- | :--- |
| **端到端与负面拦截单测** | `PYTHONDONTWRITEBYTECODE=1 pytest -v tests/test_w03.py` | **`17 / 17 PASSED` (`2.95s`)**，含 `sys.modules["docx"]=None` & `cv2=None` 强隔离测试 |
| **Harbor 打包与 AST 检查** | `PYTHONDONTWRITEBYTECODE=1 python tools/pack_check.py` | **`PASS`**（`7 files`, `91.0 KB`, pure stdlib, UTF-8 clean, zero `__pycache__`） |
| **30 秒现场演示** | `PYTHONDONTWRITEBYTECODE=1 python examples/demo.py` | **Exit `0`**（Stage 1 拦截 8 项硬错误，Stage 2 4/4 `PASS`，耗时 `84.5 ms`） |

### 4. 诚实的已知限制（Known Limitations）
- 确定性提取脚本依赖 `.docx` 中的标准黄色高亮（`w:highlight` / 黄色系 `w:shd`）、原生批注（`word/comments.xml`）或表格编号；若原稿采用图片截图或非标准文本框承载标注，需人工复核并诚实记录至 `uncertainties`。
- 语义层面的最终二元判断质量仍依赖执行模型结合 `body_paragraphs` 的跨节阅读理解能力；确定性审计门控负责守住结构、二元结论、分组完整性、引文定位真实性与禁改写红线，不能替代学科语境判断。

---

---

<a id="structure"></a>
## 📁 仓库结构（Harbor `skill/` 严格隔离）

为保证已验证的 `#3 / 14` Harbor 评测包字节级不变，所有视觉图、演示脚本与文档均严格存放在 `skill/` 目录之外：

```text
bohr-w03-context-judgment/
├── skill/                                  # [Harbor 锁定提交包 — 7 个纯 UTF-8 文本文件，91.0 KB，未改动]
│   ├── SKILL.md                            # 5 步闭环主入口（先查证据支撑 → 删词失真测试）
│   ├── SUBMISSION.md                       # 官方提交说明（好任务 / 好作品 / 好效果）
│   ├── GITHUB_URL.txt                      # 仓库规范链接
│   ├── references/
│   │   └── CONTEXT_JUDGMENT_RUBRIC.md      # 三向校准决策树与跨体裁回查规范
│   └── scripts/
│       ├── extract_candidates.py           # Step 1: 纯 stdlib OpenXML 解包 + 4 级排序分组锚定
│       ├── verify_judgments.py             # Step 3: 确定性硬审计 + 逐引文定位核验 + 零误拦分级
│       └── write_w03_outputs.py            # Step 4: 统一契约 result.json 与 Markdown 报告输出
├── examples/
│   └── demo.py                    # 一键 30 秒纯 stdlib 命令行现场演示
├── assets/
│   ├── hero-banner.svg                     # 项目主视觉横幅
│   ├── before-after.svg                    # 语境判别效果对比图
│   └── architecture.svg                    # 5 步确定性闭环架构图
├── tests/
│   └── test_w03.py                         # 17 项端到端、排序锚定、逐引文核验与零依赖回归测试
└── tools/
    └── pack_check.py                       # Harbor 纯 UTF-8 / 纯 stdlib AST 静态合规检查
```
