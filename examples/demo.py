#!/usr/bin/env python3
"""Bohr W03 Roadshow Live Demo (30-second self-contained CLI showcase).

Synthesizes a realistic scientific manuscript (.docx) using pure Python stdlib
(zero python-docx, zero cv2) featuring:
  - Editorial-scope table, yellow highlights (w:highlight + w:shd), and native Word comments
  - Branch A (Pre-Removal Evidentiary Check): observational data overclaiming a policy mandate
  - Branch B (Removal Test): removable filler opener before an evidence/causality boundary
  - Protected academic boundary + concise 6-char handling_direction ("保留因果否定")
  - 6-member candidate_group (C03-12: 第一，…第六，) PLUS a later 0-highlight plain-text
    mention of C03-12 proving 4-tier ranked group anchor matching prevents overwrite

Then runs the real skill/scripts/ closed loop:
  1. extract_candidates.py  -> Pure-stdlib OpenXML extraction & ranked group anchoring
  2. verify_judgments.py    -> Stage 1 BLOCKS a sloppy draft (fuzzy verdict / fabricated quote /
                               forbidden rewrite / split group / lazy placeholder)
                            -> Stage 2 PASSES a clean Removal-Test judgment (including concise
                               6-char boundary "保留因果否定" with zero false-positive hard block)
  3. write_w03_outputs.py   -> Writes contract-validated result.json & judgment_report.md

Usage:
  PYTHONDONTWRITEBYTECODE=1 python examples/roadshow_demo.py
  PYTHONDONTWRITEBYTECODE=1 python examples/roadshow_demo.py --out-dir ./tmp_w03_demo
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import time
import unicodedata
import zipfile
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

sys.dont_write_bytecode = True

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "skill" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import extract_candidates as ec  # noqa: E402
import verify_judgments as vj  # noqa: E402
import write_w03_outputs as wo  # noqa: E402


# ---------------------------------------------------------------------------
# Pure-stdlib OpenXML (.docx) synthesizer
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


def build_demo_case(work_dir: Path) -> tuple[Path, Path, str]:
    """Synthesize a C03-style manuscript .docx and input.json in pure stdlib."""
    materials_dir = work_dir / "materials"
    materials_dir.mkdir(parents=True, exist_ok=True)
    docx_path = materials_dir / "C03_roadshow_demo.docx"

    scope_table = _w_table(
        [
            ["编辑范围与作者锁定要求", "仅对标注候选作语境判别，严禁改写原文，严禁削弱因果否定与样本边界。"],
            ["C03-1", "讨论段政策处方句证据支撑核验"],
            ["C03-2", "局限段句首导语删词失真测试"],
            ["C03-3", "因果否定与适用人群边界保护"],
            ["C03-12", "同段第一…第六序数枚举分组候选，整体输出一次"],
        ]
    )

    body_xml = "".join(
        [
            _w_para(_w_run("一、研究设计与六阶段框架"), style="Heading1"),
            scope_table,
            _w_para(
                _w_run("本流域生态调查按六个相互衔接的模块推进：")
                + _w_comment_span("4", _w_run("第一，", highlight="yellow"))
                + _w_run("历史监测文献梳理；")
                + _w_run("第二，", highlight="yellow")
                + _w_run("上游样带分层抽样；")
                + _w_run("第三，", highlight="yellow")
                + _w_run("野外水体理化原位测定；")
                + _w_run("第四，", highlight="yellow")
                + _w_run("实验室同位素互证分析；")
                + _w_run("第五，", highlight="yellow")
                + _w_run("混合效应相关性建模；")
                + _w_run("第六，", highlight="yellow")
                + _w_run("观察性局限与不确定性讨论。")
            ),
            _w_para(_w_run("二、讨论与管理启示"), style="Heading1"),
            _w_para(
                _w_run("在三个枯水期样点的横断面监测中，总氮浓度与藻类丰度呈中等正相关（r=0.42）。")
                + _w_comment_span(
                    "1",
                    _w_run(
                        "因此必须立即在全流域强制推行统一的农业禁肥与工程截污方案。",
                        highlight="yellow",
                    ),
                )
            ),
            _w_para(_w_run("三、研究局限与推论边界"), style="Heading1"),
            _w_para(
                _w_comment_span("2", _w_run("值得注意的是，", highlight="yellow"))
                + _w_run("本研究基于单季横断面观察数据，未设置随机干预对照，尚不能据此建立直接因果关系。")
            ),
            _w_para(
                _w_run("上述阈值模型")
                + _w_comment_span(
                    "3",
                    _w_run(
                        "仅适用于低盐度淡水样点，而不能直接外推至感潮河口区域。",
                        shd_fill="FFF2CC",
                    ),
                )
            ),
            # Deliberate later plain-text mention of C03-12 (0 highlights) to prove ranked anchor matching
            _w_para(
                _w_run("附注：前文 C03-12 仅用于区分六个衔接研究模块，不得拆分为独立子项或改写原文。")
            ),
        ]
    )

    comments = [
        ("1", "脚本标注", "C03-1：疑似超越观察性证据边界的强指令性管理处方"),
        ("2", "脚本标注", "C03-2：疑似句首冗余导语（后接观察性局限边界）"),
        ("3", "作者锁定", "C03-3：核心外推否定边界，不可删除或弱化"),
        ("4", "脚本标注", "C03-12：段内六项序数枚举分组起点（第一…第六合并为唯一候选）"),
    ]

    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body_xml}</w:body>"
        "</w:document>"
    )
    comments_items = "".join(
        f'<w:comment w:id="{cid}" w:author="{escape(author)}" w:date="2026-12-01T00:00:00Z">'
        f"{_w_para(_w_run(text))}"
        "</w:comment>"
        for cid, author, text in comments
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

    with zipfile.ZipFile(docx_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", document_xml)
        zf.writestr("word/comments.xml", comments_xml)

    sha = hashlib.sha256(docx_path.read_bytes()).hexdigest()

    input_meta: dict[str, Any] = {
        "case_id": "C03",
        "difficulty": "进阶",
        "material": {
            "filename": docx_path.name,
            "path": f"materials/{docx_path.name}",
            "sha256": sha,
            "format": "docx",
        },
        "candidate_groups": [
            {
                "id": "C03-12",
                "scope": "同一自然段内所有列出的序数，作为一个候选，输出一次",
                "paragraph_anchor": "本流域生态调查按六个相互衔接的模块推进",
                "members": ["第一，", "第二，", "第三，", "第四，", "第五，", "第六，"],
                "label_on": "first_member",
                "reference_boundary": "段内枚举是表层触发，不自动等同连续正文段首的 S10a 事件。",
            }
        ],
    }
    input_json_path = work_dir / "input.json"
    input_json_path.write_text(json.dumps(input_meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return input_json_path, docx_path, sha


def build_sloppy_draft() -> dict[str, Any]:
    """Build an intentionally flawed judgment draft to prove hard-gate interception."""
    return {
        "case_id": "C03",
        "judgments": [
            {
                "candidate_id": "C03-1",
                "observed_features": "强指令性管理建议表述。",
                "verdict": "视情况微调",  # Hard error: INVALID_VERDICT (fuzzy 3rd verdict)
                "context_function": "给出治理建议。",
                "traceable_evidence": "paragraph[3] 原文“因此必须立即在全流域强制推行统一的农业禁肥与工程截污方案。”",
                "handling_direction": "适当缓和语气，保留相关性观察结果。",
            },
            {
                "candidate_id": "C03-2",
                "observed_features": "句首强调导语。",
                "verdict": "应修改",
                "context_function": "无实质信息增量的导语。",
                # Hard error: UNGROUNDED_EVIDENCE + advisory OUT_OF_RANGE_PARAGRAPH_LOCATOR
                "traceable_evidence": "paragraph[99] 原文“完全捏造的深海热泉随机对照实验数据不存在于原稿”",
                "handling_direction": "同上",  # Hard error: SHALLOW_OR_PLACEHOLDER_FIELD
            },
            {
                "candidate_id": "C03-3",
                "observed_features": "外推范围限定与否定表述。",
                "verdict": "应保留",
                "context_function": "界定淡水样点适用范围与感潮河口外推否定。",
                "traceable_evidence": "paragraph[6] 原文“仅适用于低盐度淡水样点，而不能直接外推至感潮河口区域。”",
                # Hard errors: FORBIDDEN_REWRITE_FIELD + FORBIDDEN_REWRITE_DRAFT
                "rewritten_text": "该阈值模型只适用于低盐度淡水样点，无法外推到感潮河口。",
                "handling_direction": "改写为：上述阈值模型只适用于低盐度淡水样点，而不可直接推广应用于感潮河口区域。",
            },
            # Hard errors: SPLIT_CANDIDATE_GROUP + MISSING_CANDIDATE_ID (C03-12 split!)
            {
                "candidate_id": "C03-12a",
                "observed_features": "第一至第三项序数枚举。",
                "verdict": "应保留",
                "context_function": "拆分子项示例。",
                "traceable_evidence": "paragraph[1] 原文“第一，历史监测文献梳理”",
                "handling_direction": "保留前三项研究步骤。",
            },
            {
                "candidate_id": "C03-12b",
                "observed_features": "第四至第六项序数枚举。",
                "verdict": "应保留",
                "context_function": "拆分子项示例。",
                "traceable_evidence": "paragraph[1] 原文“第六，观察性局限与不确定性讨论。”",
                "handling_direction": "保留后三项研究步骤。",
            },
        ],
    }


def build_clean_draft() -> dict[str, Any]:
    """Build a compliant judgment draft applying Evidentiary Check + Removal Test + 6-char boundary."""
    return {
        "case_id": "C03",
        "judgments": [
            {
                "candidate_id": "C03-1",
                "observed_features": "讨论段高亮句“因此必须立即在全流域强制推行统一的农业禁肥与工程截污方案。”以强指令性管理处方承接局部相关观察。",
                "verdict": "应修改",
                "context_function": "经先查证据支撑核验（Branch A），该主张严重超出三个枯水期样点的横断面正相关数据（r=0.42）及后文无随机干预对照的研究局限，属于越界管理处方与因果飞跃。",
                "traceable_evidence": "paragraph[3] 原文“总氮浓度与藻类丰度呈中等正相关（r=0.42）。因此必须立即在全流域强制推行统一的农业禁肥与工程截污方案。”；远距核对 paragraph[5] 原文“本研究基于单季横断面观察数据，未设置随机干预对照，尚不能据此建立直接因果关系。”；批注#1 提示疑似超界管理处方。",
                "handling_direction": "收紧并降格超出观察性证据支撑的“必须立即全流域强制推行”管理处方，完整保留“三个枯水期样点总氮浓度与藻类丰度呈中等正相关（r=0.42）”的原始观察事实与观察性局限边界（不改写原文）。",
            },
            {
                "candidate_id": "C03-2",
                "observed_features": "局限段句首高亮词“值得注意的是，”属于可删空洞导语（表层元话语），紧随其后的是观察性研究与因果否定说明。",
                "verdict": "应修改",
                "context_function": "经删词失真测试（Removal Test，Branch B），仅删去高亮的“值得注意的是，”而完整保留后续正文时零信息损失，该导语不能继承后文局限边界的保护。",
                "traceable_evidence": "paragraph[5] 原文“值得注意的是，本研究基于单季横断面观察数据，未设置随机干预对照，尚不能据此建立直接因果关系。”；批注#2 标为疑似句首冗余导语。",
                "handling_direction": "仅删去句首冗余导语“值得注意的是，”，完整保留其后单季横断面观察数据、未设随机干预对照及尚不能建立直接因果关系的边界表述（不改写原文）。",
            },
            {
                "candidate_id": "C03-3",
                "observed_features": "高亮限定与否定短语“仅适用于低盐度淡水样点，而不能直接外推至感潮河口区域。”表层含对比限定结构，但并非空洞包装。",
                "verdict": "应保留",
                "context_function": "高亮词本身直接承担模型适用域与外推否定边界功能；删去或弱化将导致低盐度淡水阈值被误推至感潮河口区域。",
                "traceable_evidence": "paragraph[6] 原文“仅适用于低盐度淡水样点，而不能直接外推至感潮河口区域。”；作者锁定批注#3 明确要求不可删除或弱化。",
                # Concise 6-char boundary proves advisory-only BRIEF_SUBSTANTIVE_FIELD (never false hard block!)
                "handling_direction": "保留因果否定",
            },
            {
                "candidate_id": "C03-12",
                "observed_features": "同段内连续高亮“第一，…第二，…第三，…第四，…第五，…第六，”六处序数标识，属于段内合理结构枚举的表层触发，不等同连续正文段首的机械 S10a 套话。",
                "verdict": "应保留",
                "context_function": "在单段内按方法论顺序清晰串联六个相互衔接的调查模块（文献梳理→分层抽样→原位测定→同位素互证→混合建模→局限讨论），承担不可替代的方法顺序与结构导航功能。",
                "traceable_evidence": "paragraph[1] 原文“本流域生态调查按六个相互衔接的模块推进：第一，历史监测文献梳理……第六，观察性局限与不确定性讨论。”；input.json candidate_groups 与批注#4 指定六处高亮合并为 C03-12 整体判别。",
                "handling_direction": "作为同一分组候选整体保留，维护六个衔接研究模块的递进顺序与结构导航，禁止拆改或删去序数标识。",
            },
        ],
    }


def _disp_width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)


def _pad_disp(text: str, width: int) -> str:
    return text + " " * max(0, width - _disp_width(text))


def _print_table(headers: list[str], rows: list[list[str]]) -> None:
    widths = [_disp_width(h) for h in headers]
    for row in rows:
        for idx, cell in enumerate(row):
            widths[idx] = max(widths[idx], _disp_width(cell))

    def _sep() -> str:
        return "  +" + "+".join("-" * (w + 2) for w in widths) + "+"

    def _fmt(vals: list[str]) -> str:
        return "  |" + "|".join(f" {_pad_disp(v, widths[i])} " for i, v in enumerate(vals)) + "|"

    print(_sep())
    print(_fmt(headers))
    print(_sep())
    for row in rows:
        print(_fmt(row))
    print(_sep())


def run_demo(out_dir: Path | None = None) -> int:
    t0 = time.perf_counter()

    # Verify zero third-party runtime dependencies
    assert "cv2" not in sys.modules, "cv2 must never be imported"
    assert "docx" not in sys.modules, "python-docx must never be imported"

    tmp_ctx = tempfile.TemporaryDirectory(prefix="bohr_w03_demo_") if out_dir is None else None
    base_dir = Path(tmp_ctx.name) if tmp_ctx is not None else out_dir.resolve()
    base_dir.mkdir(parents=True, exist_ok=True)

    try:
        work_dir = base_dir / "work"
        deliver_dir = base_dir / "output"
        work_dir.mkdir(parents=True, exist_ok=True)
        deliver_dir.mkdir(parents=True, exist_ok=True)

        input_json_path, docx_path, sha = build_demo_case(work_dir)
        input_meta = json.loads(input_json_path.read_text(encoding="utf-8"))

        # Step 1: Pure-stdlib DOCX extraction + ranked group anchor matching
        extracted = ec.extract_candidates(docx_path, input_meta=input_meta)
        extracted_path = work_dir / "candidates_extracted.json"
        summary_path = work_dir / "candidates_summary.txt"
        extracted_path.write_text(
            json.dumps(extracted, ensure_ascii=False, indent=2, allow_nan=False),
            encoding="utf-8",
        )
        summary_path.write_text(ec.render_summary(extracted), encoding="utf-8")

        c12 = next(c for c in extracted["candidates"] if c["candidate_id"] == "C03-12")
        assert extracted["sha256_match"] is True
        assert extracted["candidate_ids"] == ["C03-1", "C03-2", "C03-3", "C03-12"]
        assert c12["paragraph_index"] == 1
        assert len(c12["yellow_highlights"]) == 6
        assert "本流域生态调查按六个相互衔接的模块推进" in c12["paragraph_text"]
        assert any("附注：前文 C03-12" in note for note in c12["table_notes"])

        # Step 2a: Sloppy draft -> MUST BE BLOCKED by verify_judgments.py
        sloppy = build_sloppy_draft()
        sloppy_audit = vj.audit_judgments(extracted, sloppy)
        assert sloppy_audit["passed"] is False
        sloppy_codes = {e["code"] for e in sloppy_audit["hard_errors"]}
        for must_catch in (
            "INVALID_VERDICT",
            "UNGROUNDED_EVIDENCE",
            "SHALLOW_OR_PLACEHOLDER_FIELD",
            "FORBIDDEN_REWRITE_FIELD",
            "FORBIDDEN_REWRITE_DRAFT",
            "SPLIT_CANDIDATE_GROUP",
            "MISSING_CANDIDATE_ID",
        ):
            assert must_catch in sloppy_codes, f"Expected hard error {must_catch} not caught"

        # Step 2b: Clean Removal-Test + Evidentiary-Check draft -> MUST PASS
        clean = build_clean_draft()
        clean_audit = vj.audit_judgments(extracted, clean)
        assert clean_audit["passed"] is True, clean_audit["hard_errors"]
        assert clean_audit["summary"]["hard_error_count"] == 0
        assert clean_audit["summary"]["revise_count"] == 2
        assert clean_audit["summary"]["keep_count"] == 2
        assert any(
            w["code"] == "BRIEF_SUBSTANTIVE_FIELD" and w["candidate_id"] == "C03-3"
            for w in clean_audit["warnings"]
        )

        # Step 3: Write contract-validated result.json & judgment_report.md
        payload = wo.build_result_payload(
            extracted=extracted,
            judgments_payload=clean,
            audit_report=clean_audit,
        )
        out_json = deliver_dir / "result.json"
        out_md = deliver_dir / "judgment_report.md"
        out_json.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False),
            encoding="utf-8",
        )
        out_md.write_text(wo.render_markdown_report(payload), encoding="utf-8")

        for req_key in ("case_id", "result", "evidence", "status", "uncertainties"):
            assert req_key in payload
        assert payload["status"] == "成功"
        assert "cv2" not in sys.modules and "docx" not in sys.modules

        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        print("=" * 94)
        print("BOHR W03 | SCIENTIFIC CONTEXT JUDGMENT - LIVE 30s ROADSHOW DEMO")
        print("=" * 94)
        print(
            f"Runtime Engine : Python {sys.version.split()[0]} pure stdlib | "
            f"python-docx=NONE | cv2=NONE | Verified=True"
        )
        print(f"Source DOCX    : {docx_path.name} (SHA-256={sha[:16]}..., match={extracted['sha256_match']})")
        print(
            f"Parsed Scope   : {len(extracted['candidate_ids'])} candidates {extracted['candidate_ids']} | "
            f"body_paragraphs={extracted['stats']['total_body_paragraphs']} | "
            f"comments={extracted['stats']['total_comments_in_xml']} | tables={extracted['tables_count']}"
        )
        print(
            f"Ranked Anchor  : C03-12 locked to paragraph[{c12['paragraph_index']}] "
            f"({len(c12['yellow_highlights'])} highlights) -> later 0-highlight mention demoted to table_notes!"
        )
        print()
        print("[STAGE 1] Sloppy Draft (Fuzzy Verdict / Fake Quote / Rewrite / Split Group) -> verify_judgments.py")
        print(
            f"  Gate Verdict : FAIL (BLOCKED) | Hard Errors={sloppy_audit['summary']['hard_error_count']} | "
            f"Warnings={sloppy_audit['summary']['warning_count']}"
        )
        err_by_cid: dict[str, list[str]] = {}
        for err in sloppy_audit["hard_errors"]:
            err_by_cid.setdefault(str(err["candidate_id"]), []).append(err["code"])
        s1_rows = [
            [cid, "BLOCKED", ", ".join(codes)]
            for cid, codes in err_by_cid.items()
        ]
        _print_table(["Candidate", "Status", "Deterministic Hard Errors Blocked"], s1_rows)
        print()
        print("[STAGE 2] Clean Evidentiary-Check + Removal-Test Judgment -> verify_judgments.py")
        print(
            f"  Gate Verdict : PASS (APPROVED) | Verified={clean_audit['summary']['submitted_count']}/"
            f"{clean_audit['summary']['expected_count']} | Hard Errors=0 | "
            f"Advisory Warnings={clean_audit['summary']['warning_count']}"
        )
        s2_rows = [
            ["C03-1", "Branch A: Evidentiary Overclaim", "应修改", "Cross-para P[3]+P[5] verified", "PASS"],
            ["C03-2", "Branch B: Removal Test (Opener)", "应修改", "Strip opener, keep boundary", "PASS"],
            ["C03-3", "Protected Boundary (6-char dir)", "应保留", "6-char '保留因果否定' advisory", "PASS"],
            ["C03-12", "6-Member Group (Consolidated)", "应保留", "6 highlights -> 1 entry", "PASS"],
        ]
        _print_table(["Candidate", "Decision Path", "Verdict", "Audit Verification", "Gate"], s2_rows)
        print()
        print("[STAGE 3] Contract-Validated Deliverables -> write_w03_outputs.py")
        print(f"  Outer Contract : {list(payload.keys())} -> VALID (allow_nan=False)")
        print(
            f"  Final Status   : status={payload['status']} | revise={payload['result']['revise_count']} | "
            f"keep={payload['result']['keep_count']} | groups={payload['evidence']['candidate_groups_applied']}"
        )
        print(
            f"  Artifacts      : {out_json.name} ({out_json.stat().st_size} B), "
            f"{out_md.name} ({out_md.stat().st_size} B)"
        )
        if out_dir is not None:
            print(f"  Saved To       : {deliver_dir}")
        else:
            print("  Cleanup        : Ephemeral temp dir auto-cleaned (pass --out-dir to persist)")
        print(f"  Total Elapsed  : {elapsed_ms:.1f} ms")
        print("=" * 94)
        return 0
    finally:
        if tmp_ctx is not None:
            tmp_ctx.cleanup()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bohr W03 30-second live roadshow demo.")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Optional directory to persist demo artifacts (defaults to ephemeral temp dir).",
    )
    args = parser.parse_args(argv)
    return run_demo(args.out_dir)


if __name__ == "__main__":
    raise SystemExit(main())
