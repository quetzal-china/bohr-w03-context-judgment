# SUBMISSION.md — W03 科研写作｜语境判别：AI 特征是否构成编辑问题

## 好任务

本 Skill 面向“科研写作语境判别”核心场景：在确定性脚本已标出疑似 AI 式表达（如宏大背景套话、连接词、段内序数枚举、限定/比较句、强调语、政策建议句等）之后，结合完整 Word 原稿的段落语境、远距章节逻辑、原生批注与作者锁定要求，逐项判断每个候选究竟是**真正无信息的包装/越界推论（应修改）**，还是**承担定义、证据边界、方法顺序、伦理限定或必要结构导航的正常学术表达（应保留）**。

- **适用对象与场景**：医学文献综述、生态学实证论文、社会学项目论证、计算机科学开题报告等科研文稿的编辑复核。
- **典型输入**：带黄色高亮与原生批注（`word/comments.xml`）的 `.docx` 原稿、`input.json`（含 `case_id`、`sha256`、`candidate_groups` 分组映射）、共用任务说明与输出要求。
- **期望产出**：按固定案例编号输出的统一外层结构（`case_id`、`result`、`evidence`、`status`、`uncertainties`）JSON 与可读 Markdown 判别表；每条候选包含六要素（候选编号、观察到的表达特征、严格二元结论 `"应修改"`/`"应保留"`、语境功能、可回查依据、处理方向）。
- **明确不处理的情况**：不改写原文、不输出替换稿、不扩大候选范围（未标注候选编号的段落不纳入判别）、不拆分 `candidate_groups` 分组候选、不补造未在原稿出现的事实或数据。
- **任务价值**：单纯依赖表层词表或正则容易把临床适用边界、观察性研究的否定限定、多路径机制枚举误伤为“AI 味”，造成科学准确性受损；通过语境化判别把“形式触发”与“编辑问题”解耦，能显著降低误伤率并提升科研编辑效率。

## 好作品

本 Skill 采用“**纯标准库确定性解析 → 五道语境闸门判别 → 确定性审计门控 → 统一契约交付**”的 5 步闭环架构，全部脚本仅依赖 Python 标准库（`zipfile`、`xml.etree.ElementTree`、`re`、`json`、`hashlib`），零第三方依赖（不引入 `python-docx`、`cv2` 等）。

### 目录与文件分工
- `SKILL.md`：Skill 主入口，含合法 YAML frontmatter、零扣分红线（强调“表层触发 ≠ 正式命中 ≠ 应修改”与**删词失真测试 Removal Test**，防止可删导语继承后随边界保护）、Step 0 强制输入契约读取与 Step 1–4 执行命令及异常处理规范。
- `scripts/extract_candidates.py`：纯标准库解析 `.docx` 正文、表格、黄色高亮（含 `w:highlight` 与黄色系 `w:shd`）及 `word/comments.xml` 原生批注；结合 `input.json` 的 `candidate_groups` 将同段多处序数高亮（如 `C01-8` 的 `其一…其五`、`C03-12` 的 `第一…第六`）归并为唯一候选编号，校验文件 SHA-256，完整导出按段落编号索引的 `body_paragraphs`（`index`、`section_heading`、`text`），并为每条候选暴露**前/后段全文、匹配 Word 批注全文、顶部作者锁定摘要与 `reference_boundary` 提示**，输出 `/app/work/candidates_extracted.json` 与紧凑文本摘要。
- `scripts/verify_judgments.py`：确定性审计门控，交付前强制校验：① 候选编号 100% 一一对应（不漏项、不扩项、不重复）；② 严格禁止拆分 `candidate_groups`（拦截 `C01-8a`/`C01-8-1` 等子编号），对组内语义覆盖则采用柔和提示（`GROUP_SEMANTIC_COVERAGE_REMINDER`）不误拦高质量语义分析；③ `verdict` 严格属于 `{"应修改", "应保留"}`（拦截第三种模糊结论）；④ 六要素齐全且 `context_function`/`traceable_evidence`/`handling_direction` 为实质非空文本（拦截 `"N/A"`/`"见原文"`/`"同上"` 等敷衍占位符）；⑤ 严禁夹带改写字段或完整改写稿；⑥ `traceable_evidence` 结合 `body_paragraphs` 全量索引核验局部与跨段可回查摘录（支持 `……` 学术省略引文）。
- `scripts/write_w03_outputs.py`：封装统一外层字段（`case_id`、`result`、`evidence`、`status`、`uncertainties`），以 `allow_nan=False` 写出 `/app/output/result.json` 及可读 Markdown 判别表；审计未通过时默认拒绝签发 `status="成功"`。
- `references/CONTEXT_JUDGMENT_RUBRIC.md`：双向校准决策树（**删词失真测试 Removal Test** 防止可删导语误保、仅在**高亮词本身**承担五类实质学术功能时判 `"应保留"`、跨体裁 `body_paragraphs` 远距回查要点及双向 `handling_direction` 边界规范）。

### 调用与复用方式
在新案例或新学科文稿上复用时，只需提供对应案例的 `input.json`（或直接指定 `--docx` 与 `--case-id`），按 `SKILL.md` 的 Step 0–4 顺序调用三个脚本即可自动适配不同体裁、分组映射与作者锁定要求。

## 好效果

由于赛题固定案例 `.docx` 文件留在评测沙箱内不随公开包发放，本地使用纯标准库动态合成的 `.docx` 测试夹具（包含表格、作者锁定批注、`w:highlight` 与 `w:shd` 黄色高亮，以及与 `C01/input.json`、`C03/input.json` 同构的 `其一…其五`、`第一…第六` 多高亮 `candidate_groups`）执行了自动化端到端与负面拦截验证：

- **端到端、语境索引与删词测试验证**：覆盖 C01 型（含 5 处高亮合并的 `C01-8`）完整 4 步流水线、C03 型（含 6 处高亮合并的 `C03-12`）分组归并解析、`body_paragraphs` 全量带编号正文索引与跨段依据核验、前/后段全文与 `reference_boundary` 暴露，以及“可删导语+后续边界不误保（删词失真测试）”场景回归。
- **负面拦截与防误拦验证**：确定性审计脚本成功拦截 7 类硬违规输入——第三种模糊结论（`INVALID_VERDICT`）、拆分分组候选（`SPLIT_CANDIDATE_GROUP`）、重复分组条目（`DUPLICATE_CANDIDATE_ID`）、超范围扩项（`OUT_OF_SCOPE_CANDIDATE_ID`）、空泛占位文本如 `"N/A"`/`"见原文"`/`"同上"`（`SHALLOW_OR_PLACEHOLDER_FIELD`）、捏造/无依据摘录（`UNGROUNDED_EVIDENCE`）以及夹带改写字段/改写稿（`FORBIDDEN_REWRITE_FIELD` / `FORBIDDEN_REWRITE_DRAFT`）；同时验证高质量分组语义分析（不强求字面重复 `其一`/`其二`）不被误拦。
- **环境与打包合规验证**：在显式屏蔽 `cv2` 与 `docx` 模块（`sys.modules["cv2"] = None`, `sys.modules["docx"] = None`）下验证纯标准库运行正常；`pytest -v` 全部 14 项测试通过，`pack_check.py` 校验 `skill/` 零 `__pycache__`/`.pyc`/二进制文件、UTF-8 与文件规模均合规。
- **已知限制**：① 确定性提取脚本依赖 `.docx` 中的标准黄色高亮、批注或表格编号；若原稿采用图片截图或非标准文本框承载标注，需人工复核并记录 `uncertainties`；② 语义层面的最终二元判断质量仍依赖执行模型的远距阅读能力，审阅脚本仅能对结构、边界、依据真实性与改写禁令提供确定性门控，不能替代语境理解。
