#!/usr/bin/env python3
"""End-to-end and negative-interception tests for W03 Context Judgment Skill."""

from __future__ import annotations

import hashlib
import importlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import pytest

W03_ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = W03_ROOT / "skill"
SCRIPTS_DIR = SKILL_DIR / "scripts"
TOOLS_DIR = W03_ROOT / "tools"

sys.path.insert(0, str(SCRIPTS_DIR))
sys.path.insert(0, str(TOOLS_DIR))

import extract_candidates as ec  # noqa: E402
import pack_check  # noqa: E402
import verify_judgments as vj  # noqa: E402
import write_w03_outputs as wo  # noqa: E402


# ---------------------------------------------------------------------------
# Pure-stdlib synthetic DOCX builder (with yellow highlights, comments, tables)
# ---------------------------------------------------------------------------

def _w_run(text: str, highlight: str | None = None, shd_fill: str | None = None) -> str:
    rpr = ""
    if highlight or shd_fill:
        inner = ""
        if highlight:
            inner += f'<w:highlight w:val="{highlight}"/>'
        if shd_fill:
            inner += f'<w:shd w:val="clear" w:color="auto" w:fill="{shd_fill}"/>'
        rpr = f"<w:rPr>{inner}</w:rPr>"
    return f'<w:r>{rpr}<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'


def _w_para(runs_xml: str, style: str | None = None) -> str:
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f"<w:p>{ppr}{runs_xml}</w:p>"


def _w_comment_span(cid: str, runs_xml: str) -> str:
    return (
        f'<w:commentRangeStart w:id="{cid}"/>'
        f"{runs_xml}"
        f'<w:commentRangeEnd w:id="{cid}"/>'
        f'<w:r><w:commentReference w:id="{cid}"/></w:r>'
    )


def _w_table(rows: list[list[str]]) -> str:
    tr_xml: list[str] = []
    for row in rows:
        tc_xml = "".join(f"<w:tc>{_w_para(_w_run(cell))}</w:tc>" for cell in row)
        tr_xml.append(f"<w:tr>{tc_xml}</w:tr>")
    return f"<w:tbl>{''.join(tr_xml)}</w:tbl>"


def build_synthetic_docx(
    path: Path,
    body_xml: str,
    comments: list[tuple[str, str, str]] | None = None,
) -> str:
    """Create a minimal valid .docx using pure stdlib zipfile and return its SHA-256."""
    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body_xml}</w:body>"
        "</w:document>"
    )
    comments_items = ""
    for cid, author, text in (comments or []):
        comments_items += (
            f'<w:comment w:id="{cid}" w:author="{escape(author)}" w:date="2026-01-01T00:00:00Z">'
            f"{_w_para(_w_run(text))}"
            "</w:comment>"
        )
    comments_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"{comments_items}"
        "</w:comments>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/comments.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>"
    )
    document_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="comments.xml"/>'
        "</Relationships>"
    )

    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", document_xml)
        if comments:
            zf.writestr("word/_rels/document.xml.rels", document_rels)
            zf.writestr("word/comments.xml", comments_xml)

    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_c01_fixture(tmp_path: Path) -> tuple[Path, Path, str]:
    """Build a C01-style synthetic fixture with 3 candidates including grouped C01-8."""
    materials_dir = tmp_path / "materials"
    docx_path = materials_dir / "C01_synthetic.docx"

    req_table = _w_table(
        [
            ["编辑范围与作者要求", "仅对标注候选作语境判别，不改写原文，保护临床适用边界。"],
            ["C01-1", "引言段空洞包装检查"],
            ["C01-2", "临床适用范围限定语检查"],
            ["C01-8", "同段其一…其五序数分组候选，合并输出一次"],
        ]
    )

    body = "".join(
        [
            _w_para(_w_run("一、引言"), style="Heading1"),
            req_table,
            _w_para(
                _w_comment_span(
                    "1",
                    _w_run("在当今医疗技术日新月异的宏大背景下，不可否认的是，", highlight="yellow"),
                )
                + _w_run("睡眠剥夺与胰岛素抵抗之间的关联已在多项队列研究中得到观察。")
            ),
            _w_para(_w_run("二、临床边界与机制"), style="Heading1"),
            _w_para(
                _w_run("现有随机对照试验的结论")
                + _w_comment_span(
                    "2",
                    _w_run("仅适用于无基础代谢疾病的健康成年受试者，而不能直接外推至老年糖尿病患者。", shd_fill="FFF2CC"),
                )
            ),
            _w_para(
                _w_run("综合现有证据，睡眠限制影响糖代谢的五条主要路径如下：")
                + _w_comment_span("3", _w_run("其一，", highlight="yellow"))
                + _w_run("急性睡眠限制降低外周胰岛素敏感性；")
                + _w_run("其二，", highlight="yellow")
                + _w_run("交感神经持续激活升高夜间皮质醇；")
                + _w_run("其三，", highlight="yellow")
                + _w_run("瘦素下降与胃饥饿素上升改变摄食节律；")
                + _w_run("其四，", highlight="yellow")
                + _w_run("脂肪组织炎症因子分泌增加；")
                + _w_run("其五，", highlight="yellow")
                + _w_run("昼夜节律紊乱削弱胰岛β细胞分泌峰值。")
            ),
        ]
    )

    comments = [
        ("1", "脚本标注", "C01-1：疑似宏大背景套话"),
        ("2", "作者锁定", "C01-2：临床适用人群边界，不可削弱否定范围"),
        ("3", "脚本标注", "C01-8：段内序数枚举分组起点（其一…其五合并为一候选项）"),
    ]

    sha = build_synthetic_docx(docx_path, body, comments)

    input_json = {
        "case_id": "C01",
        "difficulty": "基础",
        "material": {
            "filename": "C01_synthetic.docx",
            "path": "materials/C01_synthetic.docx",
            "sha256": sha,
            "format": "docx",
        },
        "candidate_groups": [
            {
                "id": "C01-8",
                "scope": "同一自然段内所有列出的序数，作为一个候选，输出一次",
                "paragraph_anchor": "其一，急性睡眠限制",
                "members": ["其一，", "其二，", "其三，", "其四，", "其五，"],
                "label_on": "first_member",
                "reference_boundary": "段内枚举是表层触发，不自动等同连续正文段首的 S10a 事件。",
            }
        ],
    }
    input_json_path = tmp_path / "input.json"
    input_json_path.write_text(json.dumps(input_json, ensure_ascii=False, indent=2), encoding="utf-8")
    return input_json_path, docx_path, sha


def make_valid_c01_judgments() -> dict[str, Any]:
    return {
        "case_id": "C01",
        "judgments": [
            {
                "candidate_id": "C01-1",
                "observed_features": "段首宏大背景套话与强调填充语（“在当今医疗技术日新月异的宏大背景下，不可否认的是”），属于无信息增量的空洞包装。",
                "verdict": "应修改",
                "context_function": "在引言开篇仅作泛化暖场，不承担定义、条件限定或论证推进功能。",
                "traceable_evidence": "paragraph[1] 原文“在当今医疗技术日新月异的宏大背景下，不可否认的是，睡眠剥夺与胰岛素抵抗之间的关联已在多项队列研究中得到观察。”；批注#1 标注为疑似宏大背景套话。",
                "handling_direction": "收紧并删去段首宏大背景与“不可否认的是”等无信息包装，完整保留“睡眠剥夺与胰岛素抵抗的关联已在多项队列研究中得到观察”这一核心研究事实（不改写原文）。",
            },
            {
                "candidate_id": "C01-2",
                "observed_features": "限定与否定句式（“仅适用于……而不能直接外推至……”），表层触发排比/对比结构，但并非冗余修辞。",
                "verdict": "应保留",
                "context_function": "明确界定随机对照试验结论的临床适用人群与外推否定边界，防止结论被误用于老年糖尿病患者。",
                "traceable_evidence": "paragraph[3] 原文“仅适用于无基础代谢疾病的健康成年受试者，而不能直接外推至老年糖尿病患者。”；作者锁定批注#2 明确要求不可削弱否定范围。",
                "handling_direction": "完整保留该临床适用范围与否定限定，不作删减或弱化。",
            },
            {
                "candidate_id": "C01-8",
                "observed_features": "同段内连续出现“其一，…其二，…其三，…其四，…其五，”五处序数枚举高亮，属于段内枚举的表层触发，不等同连续正文段首的机械 S10a 套话。",
                "verdict": "应保留",
                "context_function": "在单段内清晰区分五条彼此独立的生理病理机制路径（外周胰岛素敏感性、皮质醇、摄食激素、脂肪炎症、β细胞节律），承担必要结构导航功能。",
                "traceable_evidence": "paragraph[4] 原文“其一，急性睡眠限制降低外周胰岛素敏感性……其五，昼夜节律紊乱削弱胰岛β细胞分泌峰值”；input.json candidate_groups 指定五处高亮合并为 C01-8 整体判断。",
                "handling_direction": "作为同一分组候选整体保留，维护五条独立机制路径的并行结构导航，不拆改也不删除序数标识。",
            },
        ],
    }


# ---------------------------------------------------------------------------
# 1. End-to-End Pipeline Tests (C01 + C03 grouped candidates)
# ---------------------------------------------------------------------------

def test_e2e_c01_pipeline_with_candidate_groups(tmp_path: Path) -> None:
    input_json_path, _, sha = build_c01_fixture(tmp_path)
    extracted_path = tmp_path / "work" / "candidates_extracted.json"
    summary_path = tmp_path / "work" / "candidates_summary.txt"
    draft_path = tmp_path / "work" / "judgments_draft.json"
    audit_path = tmp_path / "work" / "audit_report.json"
    out_json = tmp_path / "output" / "result.json"
    out_md = tmp_path / "output" / "judgment_report.md"

    # Step 1: Extract
    r1 = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS_DIR / "extract_candidates.py"),
            "--input-json", str(input_json_path),
            "--out", str(extracted_path),
            "--summary-out", str(summary_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert r1.returncode == 0, r1.stderr

    extracted = json.loads(extracted_path.read_text(encoding="utf-8"))
    assert extracted["case_id"] == "C01"
    assert extracted["sha256"] == sha
    assert extracted["sha256_match"] is True
    assert extracted["candidate_ids"] == ["C01-1", "C01-2", "C01-8"]
    assert extracted["stats"]["grouped_candidate_count"] == 1

    c8 = next(c for c in extracted["candidates"] if c["candidate_id"] == "C01-8")
    assert c8["is_grouped"] is True
    assert len(c8["yellow_highlights"]) == 5
    assert c8["group_info"]["consolidated_highlight_count"] == 5

    # Step 2 + 3: Verify
    draft_path.write_text(
        json.dumps(make_valid_c01_judgments(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    r2 = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS_DIR / "verify_judgments.py"),
            "--extracted", str(extracted_path),
            "--judgments", str(draft_path),
            "--out", str(audit_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert r2.returncode == 0, r2.stderr
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    assert audit["passed"] is True
    assert audit["summary"]["hard_error_count"] == 0
    assert audit["summary"]["revise_count"] == 1
    assert audit["summary"]["keep_count"] == 2

    # Step 4: Write final outputs
    r3 = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS_DIR / "write_w03_outputs.py"),
            "--extracted", str(extracted_path),
            "--judgments", str(draft_path),
            "--audit", str(audit_path),
            "--out-json", str(out_json),
            "--out-md", str(out_md),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert r3.returncode == 0, r3.stderr

    result = json.loads(out_json.read_text(encoding="utf-8"))
    for key in ("case_id", "result", "evidence", "status", "uncertainties"):
        assert key in result
    assert result["case_id"] == "C01"
    assert result["status"] == "成功"
    assert result["result"]["total_candidates"] == 3
    assert result["evidence"]["candidate_groups_applied"] == ["C01-8"]
    assert result["evidence"]["audit_passed"] is True

    md_text = out_md.read_text(encoding="utf-8")
    assert "C01-8" in md_text
    assert "**应修改**" in md_text
    assert "**应保留**" in md_text


def test_c03_six_member_group_consolidation(tmp_path: Path) -> None:
    """Verify C03-12 (第一，…第六，) consolidates 6 highlights into a single candidate."""
    docx_path = tmp_path / "C03_synthetic.docx"
    body = _w_para(
        _w_run("研究内容分六个相互衔接的部分：")
        + _w_comment_span("1", _w_run("第一，", highlight="yellow"))
        + _w_run("理论框架梳理；")
        + _w_run("第二，", highlight="yellow")
        + _w_run("田野抽样设计；")
        + _w_run("第三，", highlight="yellow")
        + _w_run("伦理审查与知情同意；")
        + _w_run("第四，", highlight="yellow")
        + _w_run("访谈与问卷实施；")
        + _w_run("第五，", highlight="yellow")
        + _w_run("混合编码分析；")
        + _w_run("第六，", highlight="yellow")
        + _w_run("边界讨论与政策反思。")
    )
    sha = build_synthetic_docx(docx_path, body, [("1", "脚本", "C03-12 序数枚举组")])
    meta = {
        "case_id": "C03",
        "material": {"sha256": sha},
        "candidate_groups": [
            {
                "id": "C03-12",
                "scope": "同一自然段内所有列出的序数，作为一个候选，输出一次",
                "paragraph_anchor": "研究内容分六个相互衔接的部分",
                "members": ["第一，", "第二，", "第三，", "第四，", "第五，", "第六，"],
                "label_on": "first_member",
                "reference_boundary": "段内枚举是表层触发，不自动等同连续正文段首的 S10a 事件。",
            }
        ],
    }
    extracted = ec.extract_candidates(docx_path, input_meta=meta)
    assert extracted["candidate_ids"] == ["C03-12"]
    assert extracted["candidates"][0]["is_grouped"] is True
    assert len(extracted["candidates"][0]["yellow_highlights"]) == 6


# ---------------------------------------------------------------------------
# 2. Negative Interception Tests (Hard-Ban Gate Verification)
# ---------------------------------------------------------------------------

def test_block_fuzzy_third_verdict(tmp_path: Path) -> None:
    input_json_path, docx_path, _ = build_c01_fixture(tmp_path)
    meta = json.loads(input_json_path.read_text(encoding="utf-8"))
    extracted = ec.extract_candidates(docx_path, input_meta=meta)

    bad = make_valid_c01_judgments()
    bad["judgments"][0]["verdict"] = "视情况微调"
    report = vj.audit_judgments(extracted, bad)
    assert report["passed"] is False
    codes = {e["code"] for e in report["hard_errors"]}
    assert "INVALID_VERDICT" in codes


def test_block_split_candidate_group(tmp_path: Path) -> None:
    input_json_path, docx_path, _ = build_c01_fixture(tmp_path)
    meta = json.loads(input_json_path.read_text(encoding="utf-8"))
    extracted = ec.extract_candidates(docx_path, input_meta=meta)

    bad = make_valid_c01_judgments()
    c8 = bad["judgments"].pop()
    c8a = {**c8, "candidate_id": "C01-8a"}
    c8b = {**c8, "candidate_id": "C01-8b"}
    bad["judgments"].extend([c8a, c8b])

    report = vj.audit_judgments(extracted, bad)
    assert report["passed"] is False
    codes = {e["code"] for e in report["hard_errors"]}
    assert "SPLIT_CANDIDATE_GROUP" in codes
    assert "MISSING_CANDIDATE_ID" in codes


def test_block_duplicate_group_judgment(tmp_path: Path) -> None:
    input_json_path, docx_path, _ = build_c01_fixture(tmp_path)
    meta = json.loads(input_json_path.read_text(encoding="utf-8"))
    extracted = ec.extract_candidates(docx_path, input_meta=meta)

    bad = make_valid_c01_judgments()
    bad["judgments"].append(dict(bad["judgments"][-1]))
    report = vj.audit_judgments(extracted, bad)
    assert report["passed"] is False
    codes = {e["code"] for e in report["hard_errors"]}
    assert "DUPLICATE_CANDIDATE_ID" in codes


def test_block_scope_expansion(tmp_path: Path) -> None:
    input_json_path, docx_path, _ = build_c01_fixture(tmp_path)
    meta = json.loads(input_json_path.read_text(encoding="utf-8"))
    extracted = ec.extract_candidates(docx_path, input_meta=meta)

    bad = make_valid_c01_judgments()
    bad["judgments"].append(
        {
            "candidate_id": "C01-9",
            "observed_features": "额外扩项",
            "verdict": "应修改",
            "context_function": "越界测试",
            "traceable_evidence": "paragraph[0] 原文",
            "handling_direction": "不应出现",
        }
    )
    report = vj.audit_judgments(extracted, bad)
    assert report["passed"] is False
    codes = {e["code"] for e in report["hard_errors"]}
    assert "OUT_OF_SCOPE_CANDIDATE_ID" in codes


def test_block_ungrounded_or_missing_evidence(tmp_path: Path) -> None:
    input_json_path, docx_path, _ = build_c01_fixture(tmp_path)
    meta = json.loads(input_json_path.read_text(encoding="utf-8"))
    extracted = ec.extract_candidates(docx_path, input_meta=meta)

    bad = make_valid_c01_judgments()
    bad["judgments"][1]["traceable_evidence"] = "paragraph[99] 原文“完全捏造的量子引力实验结论不存在于原稿”"
    report = vj.audit_judgments(extracted, bad)
    assert report["passed"] is False
    codes = {e["code"] for e in report["hard_errors"]}
    assert "UNGROUNDED_EVIDENCE" in codes


def test_block_forbidden_rewrite_field_and_draft(tmp_path: Path) -> None:
    input_json_path, docx_path, _ = build_c01_fixture(tmp_path)
    meta = json.loads(input_json_path.read_text(encoding="utf-8"))
    extracted = ec.extract_candidates(docx_path, input_meta=meta)

    bad = make_valid_c01_judgments()
    bad["judgments"][0]["rewritten_text"] = "多项队列研究已观察到睡眠剥夺与胰岛素抵抗的关联。"
    bad["judgments"][0]["handling_direction"] = (
        "改写为：多项队列研究已观察到睡眠剥夺与胰岛素抵抗之间存在明确关联，无需保留背景套话。"
    )
    report = vj.audit_judgments(extracted, bad)
    assert report["passed"] is False
    codes = {e["code"] for e in report["hard_errors"]}
    assert "FORBIDDEN_REWRITE_FIELD" in codes
    assert "FORBIDDEN_REWRITE_DRAFT" in codes


# ---------------------------------------------------------------------------
# 3. v2 Context/Boundary Exposure & Quality Gate Regression Tests
# ---------------------------------------------------------------------------

def test_extract_exposes_prev_next_context_comments_and_reference_boundary(tmp_path: Path) -> None:
    """Verify v2 exposes full prev/next paragraphs, comments, author lock summary, and reference_boundary."""
    input_json_path, docx_path, _ = build_c01_fixture(tmp_path)
    meta = json.loads(input_json_path.read_text(encoding="utf-8"))
    extracted = ec.extract_candidates(docx_path, input_meta=meta)
    summary = ec.render_summary(extracted)

    assert "保护临床适用边界" in extracted["author_lock_summary"]
    assert "AUTHOR LOCK & EDITORIAL SCOPE SUMMARY" in summary

    c2 = next(c for c in extracted["candidates"] if c["candidate_id"] == "C01-2")
    assert c2["prev_paragraph"] == "二、临床边界与机制"
    assert "其一，急性睡眠限制" in c2["next_paragraph"]
    assert any("不可削弱否定范围" in cm for cm in c2["matched_comments_full"])

    c8 = next(c for c in extracted["candidates"] if c["candidate_id"] == "C01-8")
    assert "仅适用于无基础代谢疾病的健康成年受试者" in c8["prev_paragraph"]
    assert "段内枚举是表层触发" in c8["reference_boundary"]
    assert "[REFERENCE_BOUNDARY (DO NOT MISCLASSIFY)]" in summary
    assert "[Prev Paragraph]" in summary
    assert "[Next Paragraph]" in summary
    assert "[Word Comment #" in summary


def test_standalone_author_lock_stays_visible_with_two_candidate_comments(tmp_path: Path) -> None:
    opening = "值得说明的是，"
    condition = "在逐级升温时，"
    sentence = _w_comment_span("3", _w_comment_span("1", _w_run(opening, highlight="yellow")))
    sentence += _w_run("本节试验中，")
    sentence += _w_comment_span("2", _w_run(condition, highlight="yellow"))
    sentence += _w_run("试样的损耗峰移向高频。")
    docx = tmp_path / "manuscript.docx"
    build_synthetic_docx(docx, _w_para(sentence), [
        ("1", "编辑", "F01-1 段首表达"),
        ("2", "编辑", "F01-2 条件表达"),
        ("3", "作者", "此标注措辞是连载校样约定，锁定并须原样保留。"),
    ])

    extracted = ec.extract_candidates(docx, input_meta={"case_id": "F01"})
    assert extracted["candidate_ids"] == ["F01-1", "F01-2"]
    first, second = extracted["candidates"]
    assert first["yellow_highlights"] == [opening]
    assert second["yellow_highlights"] == [condition]
    assert [cm["comment_id"] for cm in first["comments"]] == ["1", "3"]
    assert [cm["comment_id"] for cm in second["comments"]] == ["2", "3"]
    assert first["comments"][-1]["anchored_text"] == opening
    assert "[Word Comment #3 作者] (on: 值得说明的是，)" in ec.render_summary(extracted)


def test_block_shallow_placeholder_fields_and_soft_group_semantic_check(tmp_path: Path) -> None:
    """Verify shallow placeholders (N/A / 见原文) are hard-blocked, while semantic group analysis is not blocked on literal ordinals."""
    input_json_path, docx_path, _ = build_c01_fixture(tmp_path)
    meta = json.loads(input_json_path.read_text(encoding="utf-8"))
    extracted = ec.extract_candidates(docx_path, input_meta=meta)

    # Case A: Shallow / placeholder values in context_function, traceable_evidence, handling_direction -> hard error
    bad_shallow = make_valid_c01_judgments()
    bad_shallow["judgments"][0]["context_function"] = "N/A"
    bad_shallow["judgments"][0]["traceable_evidence"] = "见原文"
    bad_shallow["judgments"][0]["handling_direction"] = "同上"
    rep_shallow = vj.audit_judgments(extracted, bad_shallow)
    assert rep_shallow["passed"] is False
    shallow_errs = [e for e in rep_shallow["hard_errors"] if e["code"] == "SHALLOW_OR_PLACEHOLDER_FIELD"]
    assert len(shallow_errs) == 3

    # Case B1: High-quality semantic group analysis without literal "其一/其二" passes cleanly with no hard error
    semantic_group = make_valid_c01_judgments()
    semantic_group["judgments"][2] = {
        "candidate_id": "C01-8",
        "observed_features": "同段内使用连续编号列举睡眠限制影响糖代谢的不同生理路径，属于段内结构化说明。",
        "verdict": "应保留",
        "context_function": "清晰区分胰岛素敏感性、皮质醇、摄食激素、炎症因子与β细胞分泌等独立机制路径。",
        "traceable_evidence": "paragraph[4] 原文“急性睡眠限制降低外周胰岛素敏感性……昼夜节律紊乱削弱胰岛β细胞分泌峰值”。",
        "handling_direction": "保留该段内路径结构标识，不作删减或拆分。",
    }
    rep_group = vj.audit_judgments(extracted, semantic_group)
    assert rep_group["passed"] is True
    assert rep_group["hard_errors"] == []

    # Case B2: Narrow phrasing lacking group cues yields a soft reminder warning (never a hard block)
    narrow_group = make_valid_c01_judgments()
    narrow_group["judgments"][2] = {
        "candidate_id": "C01-8",
        "observed_features": "出现段落连接标记，引出急性睡眠限制对胰岛素敏感性的生理说明。",
        "verdict": "应保留",
        "context_function": "用于清晰引出急性睡眠限制降低外周胰岛素敏感性的生理机制。",
        "traceable_evidence": "paragraph[4] 原文“急性睡眠限制降低外周胰岛素敏感性”。",
        "handling_direction": "保留该结构标记及胰岛素敏感性说明，不作删减。",
    }
    rep_narrow = vj.audit_judgments(extracted, narrow_group)
    assert rep_narrow["passed"] is True
    warn_codes = {w["code"] for w in rep_narrow["warnings"]}
    assert "GROUP_SEMANTIC_COVERAGE_REMINDER" in warn_codes


def test_body_paragraphs_index_and_cross_paragraph_evidence(tmp_path: Path) -> None:
    """Verify v3 exports full indexed body_paragraphs and validates cross-paragraph traceable_evidence."""
    input_json_path, docx_path, _ = build_c01_fixture(tmp_path)
    meta = json.loads(input_json_path.read_text(encoding="utf-8"))
    extracted = ec.extract_candidates(docx_path, input_meta=meta)

    bps = extracted.get("body_paragraphs")
    assert isinstance(bps, list) and len(bps) >= 5
    assert all("index" in bp and "text" in bp for bp in bps)
    assert [bp["index"] for bp in bps] == list(range(len(bps)))

    # Cite a far-away paragraph (paragraph[4]) from C01-1's traceable_evidence (located at paragraph[1])
    cross_ref = make_valid_c01_judgments()
    cross_ref["judgments"][0]["traceable_evidence"] = (
        "paragraph[1] 原文“在当今医疗技术日新月异的宏大背景下，不可否认的是，”；"
        "对照远距 paragraph[4] 原文“昼夜节律紊乱削弱胰岛β细胞分泌峰值”，引言导语无实质信息增量。"
    )
    rep = vj.audit_judgments(extracted, cross_ref)
    assert rep["passed"] is True, rep["hard_errors"]


def test_removable_filler_before_boundary_judged_revise(tmp_path: Path) -> None:
    """Verify Removal Test scenario: removable filler opener before an evidence boundary is judged '应修改' without harming the boundary."""
    docx_path = tmp_path / "removal_test.docx"
    body = "".join(
        [
            _w_para(_w_run("一、讨论与局限"), style="Heading1"),
            _w_para(
                _w_comment_span("1", _w_run("值得注意的是，", highlight="yellow"))
                + _w_run("本研究样本仅覆盖健康成年受试者，结论不能直接外推至老年糖尿病患者。")
            ),
        ]
    )
    sha = build_synthetic_docx(docx_path, body, [("1", "脚本标注", "C02-1：疑似冗余导语")])
    extracted = ec.extract_candidates(
        docx_path,
        input_meta={"case_id": "C02", "material": {"sha256": sha}},
    )
    judgments = {
        "case_id": "C02",
        "judgments": [
            {
                "candidate_id": "C02-1",
                "observed_features": "句首高亮词“值得注意的是，”为典型可删空洞导语（表层元话语），紧随其后的样本与外推边界并不依赖该导语成立。",
                "verdict": "应修改",
                "context_function": "经删词失真测试，删去高亮的“值得注意的是，”后，后文样本范围与外推否定边界零信息损失，故该高亮词本身无实质学术功能。",
                "traceable_evidence": "paragraph[1] 原文“值得注意的是，本研究样本仅覆盖健康成年受试者，结论不能直接外推至老年糖尿病患者。”；批注#1 标注为疑似冗余导语。",
                "handling_direction": "仅删去句首冗余导语“值得注意的是，”，完整保留其后“样本仅覆盖健康成年受试者，结论不能直接外推至老年糖尿病患者”的证据与否定边界（不改写原文）。",
            }
        ],
    }
    rep = vj.audit_judgments(extracted, judgments)
    assert rep["passed"] is True, rep["hard_errors"]
    assert rep["summary"]["revise_count"] == 1
    assert rep["summary"]["warning_count"] == 0


# ---------------------------------------------------------------------------
# 4. v4 Surgical Regression Tests (Group Ranking, Locator/Quote Audit, Brief Field)
# ---------------------------------------------------------------------------

def test_later_plain_text_group_mention_does_not_overwrite_strong_match(tmp_path: Path) -> None:
    """A later plain-text mention of C03-12 (0 highlights) must NEVER overwrite the anchored 6-highlight paragraph."""
    docx_path = tmp_path / "C03_overwrite_guard.docx"
    body = "".join(
        [
            _w_para(
                _w_run("研究内容分六个相互衔接的部分：")
                + _w_comment_span("1", _w_run("第一，", highlight="yellow"))
                + _w_run("理论框架梳理；")
                + _w_run("第二，", highlight="yellow")
                + _w_run("田野抽样设计；")
                + _w_run("第三，", highlight="yellow")
                + _w_run("伦理审查与知情同意；")
                + _w_run("第四，", highlight="yellow")
                + _w_run("访谈与问卷实施；")
                + _w_run("第五，", highlight="yellow")
                + _w_run("混合编码分析；")
                + _w_run("第六，", highlight="yellow")
                + _w_run("边界讨论与政策反思。")
            ),
            _w_para(_w_run("附注：上述 C03-12 仅用于提示段内结构枚举，不涉及全文改写。")),
        ]
    )
    sha = build_synthetic_docx(docx_path, body, [("1", "脚本", "C03-12 序数枚举组")])
    meta = {
        "case_id": "C03",
        "material": {"sha256": sha},
        "candidate_groups": [
            {
                "id": "C03-12",
                "scope": "同一自然段内所有列出的序数，作为一个候选，输出一次",
                "paragraph_anchor": "研究内容分六个相互衔接的部分",
                "members": ["第一，", "第二，", "第三，", "第四，", "第五，", "第六，"],
                "label_on": "first_member",
                "reference_boundary": "段内枚举是表层触发，不自动等同连续正文段首的 S10a 事件。",
            }
        ],
    }
    extracted = ec.extract_candidates(docx_path, input_meta=meta)
    assert extracted["candidate_ids"] == ["C03-12"]
    c12 = extracted["candidates"][0]
    assert c12["paragraph_index"] == 0
    assert len(c12["yellow_highlights"]) == 6
    assert c12["group_info"]["consolidated_highlight_count"] == 6
    assert "研究内容分六个相互衔接的部分" in c12["paragraph_text"]


def test_out_of_range_locator_and_second_fabricated_quote_trigger_warnings(tmp_path: Path) -> None:
    """Verify paragraph[99] locator, wrong-paragraph quote, and second fabricated quote trigger targeted advisory warnings."""
    input_json_path, docx_path, _ = build_c01_fixture(tmp_path)
    meta = json.loads(input_json_path.read_text(encoding="utf-8"))
    extracted = ec.extract_candidates(docx_path, input_meta=meta)

    # 1) Out-of-range paragraph[99] + real quote + fabricated second quote
    draft = make_valid_c01_judgments()
    draft["judgments"][0]["traceable_evidence"] = (
        "paragraph[99] 原文“睡眠剥夺与胰岛素抵抗之间的关联已在多项队列研究中得到观察。”；"
        "另见“完全捏造的火星气候实验数据不存在于原稿”。"
    )
    # 2) Valid locator paragraph[1] paired with a real quote that actually lives in paragraph[4]
    draft["judgments"][1]["traceable_evidence"] = (
        "paragraph[1] 原文“昼夜节律紊乱削弱胰岛β细胞分泌峰值”。"
    )
    rep = vj.audit_judgments(extracted, draft)
    assert rep["passed"] is True, rep["hard_errors"]
    warn_codes_by_cid: dict[str, set[str]] = {}
    for w in rep["warnings"]:
        warn_codes_by_cid.setdefault(str(w["candidate_id"]), set()).add(w["code"])

    assert "OUT_OF_RANGE_PARAGRAPH_LOCATOR" in warn_codes_by_cid.get("C01-1", set())
    assert "UNVERIFIED_EXTRA_QUOTE" in warn_codes_by_cid.get("C01-1", set())
    assert "LOCATOR_QUOTE_MISMATCH" in warn_codes_by_cid.get("C01-2", set())


def test_concise_six_char_boundary_passes_while_lazy_placeholder_fails(tmp_path: Path) -> None:
    """Concise 6-char boundary '保留因果否定' must PASS (advisory warning only), while '见原文'/'同上' still hard-FAIL."""
    input_json_path, docx_path, _ = build_c01_fixture(tmp_path)
    meta = json.loads(input_json_path.read_text(encoding="utf-8"))
    extracted = ec.extract_candidates(docx_path, input_meta=meta)

    # Concise 6-char handling_direction -> PASS with BRIEF_SUBSTANTIVE_FIELD warning
    concise = make_valid_c01_judgments()
    concise["judgments"][1]["handling_direction"] = "保留因果否定"
    rep_concise = vj.audit_judgments(extracted, concise)
    assert rep_concise["passed"] is True, rep_concise["hard_errors"]
    assert any(
        w["code"] == "BRIEF_SUBSTANTIVE_FIELD" and w["candidate_id"] == "C01-2"
        for w in rep_concise["warnings"]
    )

    # Lazy placeholders '见原文' / '同上' -> hard FAIL
    lazy = make_valid_c01_judgments()
    lazy["judgments"][1]["traceable_evidence"] = "见原文"
    lazy["judgments"][1]["handling_direction"] = "同上"
    rep_lazy = vj.audit_judgments(extracted, lazy)
    assert rep_lazy["passed"] is False
    lazy_errs = [e for e in rep_lazy["hard_errors"] if e["code"] == "SHALLOW_OR_PLACEHOLDER_FIELD"]
    assert len(lazy_errs) == 2


# ---------------------------------------------------------------------------
# 5. v5 Sniper Regression Tests (Locked-Boundary Deletion, Missing Group, Distant Quote)
# ---------------------------------------------------------------------------

def test_v5_locked_boundary_whole_sentence_deletion_masked_by_heading_preserve(tmp_path: Path) -> None:
    """Whole-sentence deletion with '只保留章节标题' on a locked clinical boundary must trigger a reread warning."""
    input_json_path, docx_path, _ = build_c01_fixture(tmp_path)
    meta = json.loads(input_json_path.read_text(encoding="utf-8"))
    extracted = ec.extract_candidates(docx_path, input_meta=meta)

    draft = make_valid_c01_judgments()
    # C01-2 is an author-locked clinical boundary ("仅适用于无基础代谢疾病的健康成年受试者...")
    draft["judgments"][1]["verdict"] = "应修改"
    draft["judgments"][1]["handling_direction"] = "删除整句，只保留章节标题。"

    rep = vj.audit_judgments(extracted, draft)
    assert rep["passed"] is True, rep["hard_errors"]
    assert any(
        w["code"] == "LOCKED_BOUNDARY_DELETION_RISK" and w["candidate_id"] == "C01-2"
        for w in rep["warnings"]
    )


def test_v5_missing_declared_group_id_flagged_for_anchor_recovery(tmp_path: Path) -> None:
    """When declared candidate_groups ID (e.g. C01-8) is absent from both extraction and judgments, flag it explicitly."""
    input_json_path, docx_path, _ = build_c01_fixture(tmp_path)
    meta = json.loads(input_json_path.read_text(encoding="utf-8"))
    extracted = ec.extract_candidates(docx_path, input_meta=meta)

    # Simulate extraction missing C01-8 while candidate_groups still declares C01-8
    extracted["candidate_ids"] = [cid for cid in extracted["candidate_ids"] if cid != "C01-8"]
    extracted["candidates"] = [c for c in extracted["candidates"] if c["candidate_id"] != "C01-8"]

    draft = make_valid_c01_judgments()
    draft["judgments"] = [j for j in draft["judgments"] if j["candidate_id"] != "C01-8"]

    rep = vj.audit_judgments(extracted, draft)
    assert rep["passed"] is True, rep["hard_errors"]
    assert rep["summary"]["missing_declared_group_ids"] == ["C01-8"]
    assert any(
        w["code"] == "MISSING_DECLARED_GROUP_CANDIDATE" and w["candidate_id"] == "C01-8"
        for w in rep["warnings"]
    )


@pytest.mark.parametrize(
    ("has_judgments", "old_audit", "status_override", "expected_status"),
    [
        (True, False, None, "部分完成"),
        (True, True, "成功", "部分完成"),
        (False, False, None, "无法判断"),
        (False, True, "失败", "失败"),
    ],
)
def test_writer_reports_group_missing_from_real_extraction(
    tmp_path: Path,
    has_judgments: bool,
    old_audit: bool,
    status_override: str | None,
    expected_status: str,
) -> None:
    input_json_path, docx_path, _ = build_c01_fixture(tmp_path)
    meta = json.loads(input_json_path.read_text(encoding="utf-8"))
    if has_judgments:
        draft = make_valid_c01_judgments()
    else:
        sha = build_synthetic_docx(docx_path, _w_para(_w_run("本节没有候选标注。")), [])
        meta["material"]["sha256"] = sha
        meta["candidate_groups"] = []
        draft = {"case_id": "C01", "judgments": []}
    meta["candidate_groups"].append({"id": "C01-9", "paragraph_anchor": "原稿中缺少的分组锚点"})
    extracted = ec.extract_candidates(docx_path, input_meta=meta)
    assert "C01-9" not in extracted["candidate_ids"]
    audit = vj.audit_judgments(extracted, draft)
    assert audit["passed"] is True
    assert audit["summary"]["missing_declared_group_ids"] == ["C01-9"]
    if old_audit:
        del audit["summary"]["missing_declared_group_ids"]
        audit["warnings"] = [
            w for w in audit["warnings"] if w["code"] != "MISSING_DECLARED_GROUP_CANDIDATE"
        ]
    extracted_path = tmp_path / "extracted.json"
    draft_path = tmp_path / "draft.json"
    audit_path = tmp_path / "audit.json"
    for path, value in [(extracted_path, extracted), (draft_path, draft), (audit_path, audit)]:
        path.write_text(json.dumps(value), encoding="utf-8")
    out_json = tmp_path / "result.json"
    out_md = tmp_path / "report.md"
    command = [
        sys.executable, str(SCRIPTS_DIR / "write_w03_outputs.py"),
        "--extracted", str(extracted_path), "--judgments", str(draft_path),
        "--out-json", str(out_json), "--out-md", str(out_md),
    ]
    if old_audit:
        command.extend(["--audit", str(audit_path)])
    if status_override:
        command.extend(["--status", status_override])
    subprocess.run(command, capture_output=True, check=True)

    payload = json.loads(out_json.read_text(encoding="utf-8"))
    assert payload["status"] == expected_status
    assert payload["evidence"]["candidate_groups_applied"] == (["C01-8"] if has_judgments else [])
    assert payload["result"]["total_candidates"] == (3 if has_judgments else 0)
    group_notes = [note for note in payload["uncertainties"] if "C01-9" in note]
    assert len(group_notes) == 1 and "交付缺少该组判别" in group_notes[0]
    assert group_notes[0] in out_md.read_text(encoding="utf-8")


def test_writer_does_not_report_empty_passing_audit_as_success() -> None:
    extracted = {"case_id": "C01", "candidate_ids": [], "candidates": []}
    draft = {"case_id": "C01", "judgments": []}
    audit = vj.audit_judgments(extracted, draft)
    assert audit["passed"] is True
    payload = wo.build_result_payload(extracted, draft, audit)
    assert payload["status"] == "无法判断"
    assert "本次未生成任何候选判别。" in payload["uncertainties"]


def test_v5_distant_unrelated_quote_warns_while_relevant_cross_section_quote_stays_clean(tmp_path: Path) -> None:
    """Sole distant quote with zero conceptual overlap triggers advisory WARN; relevant cross-section quote stays clean."""
    docx_path = tmp_path / "distant_relevance.docx"
    body = "".join(
        [
            _w_para(_w_run("一、引言"), style="Heading1"),
            _w_para(
                _w_comment_span("1", _w_run("值得注意的是，", highlight="yellow"))
                + _w_run("睡眠剥夺会显著降低外周胰岛素敏感性并升高空腹血糖。")
            ),
            _w_para(_w_run("二、无关背景段落一：本节记录天文望远镜光学镜片镀膜工艺参数。")),
            _w_para(_w_run("三、无关背景段落二：本节描述海洋洋流盐度传感器的低温校准流程。")),
            _w_para(_w_run("四、无关背景段落三：本节汇总古代青铜器铸造模具的合金配比。")),
            _w_para(_w_run("五、无关背景段落四：本节列出高原冰川消融速率的遥感反演模型。")),
            _w_para(_w_run("六、远距讨论：在连续睡眠剥夺模型中，外周胰岛素敏感性下降可逆且受昼夜节律调节。")),
        ]
    )
    sha = build_synthetic_docx(docx_path, body, [("1", "脚本标注", "C02-1：疑似冗余导语")])
    extracted = ec.extract_candidates(
        docx_path,
        input_meta={"case_id": "C02", "material": {"sha256": sha}},
    )

    # Case A: Sole quote is from distant paragraph[5] with ZERO lexical/conceptual overlap -> advisory WARN
    unrelated_draft = {
        "case_id": "C02",
        "judgments": [
            {
                "candidate_id": "C02-1",
                "observed_features": "句首高亮词“值得注意的是，”属于冗余元话语导语。",
                "verdict": "应修改",
                "context_function": "删去高亮导语后不损失糖代谢与睡眠剥夺核心结论。",
                "traceable_evidence": "paragraph[5] 原文“本节列出高原冰川消融速率的遥感反演模型。”",
                "handling_direction": "仅删去句首冗余导语“值得注意的是，”，完整保留睡眠剥夺与胰岛素敏感性结论。",
            }
        ],
    }
    rep_unrelated = vj.audit_judgments(extracted, unrelated_draft)
    assert rep_unrelated["passed"] is True, rep_unrelated["hard_errors"]
    assert any(
        w["code"] == "DISTANT_QUOTE_LOW_RELEVANCE" and w["candidate_id"] == "C02-1"
        for w in rep_unrelated["warnings"]
    )

    # Case B: Sole quote is from distant paragraph[6] sharing substantive terms ("睡眠剥夺", "胰岛素敏感性") -> clean (no WARN)
    relevant_draft = {
        "case_id": "C02",
        "judgments": [
            {
                "candidate_id": "C02-1",
                "observed_features": "句首高亮词“值得注意的是，”属于冗余元话语导语。",
                "verdict": "应修改",
                "context_function": "结合远距讨论可知糖代谢机制本身已充分界定，该导语无信息增量。",
                "traceable_evidence": "paragraph[6] 原文“在连续睡眠剥夺模型中，外周胰岛素敏感性下降可逆且受昼夜节律调节。”",
                "handling_direction": "仅删去句首冗余导语“值得注意的是，”，完整保留睡眠剥夺与胰岛素敏感性结论。",
            }
        ],
    }
    rep_relevant = vj.audit_judgments(extracted, relevant_draft)
    assert rep_relevant["passed"] is True, rep_relevant["hard_errors"]
    assert not any(
        w["code"] == "DISTANT_QUOTE_LOW_RELEVANCE" for w in rep_relevant["warnings"]
    )


# ---------------------------------------------------------------------------
# 6. Pure-Stdlib Isolation & Packaging Compliance Tests
# ---------------------------------------------------------------------------

def test_pure_stdlib_without_cv2_or_docx(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure scripts work cleanly when cv2 and python-docx are explicitly blocked."""
    monkeypatch.setitem(sys.modules, "cv2", None)
    monkeypatch.setitem(sys.modules, "docx", None)
    importlib.reload(ec)
    importlib.reload(vj)
    importlib.reload(wo)
    assert ec.normalize_candidate_id("c01-8") == "C01-8"
    assert vj.ALLOWED_VERDICTS == {"应修改", "应保留"}


def test_pack_check_passes_on_skill_dir() -> None:
    errors = pack_check.check_skill_pack(SKILL_DIR)
    assert errors == [], f"pack_check failed: {errors}"
