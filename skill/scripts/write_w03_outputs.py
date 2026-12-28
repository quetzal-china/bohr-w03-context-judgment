#!/usr/bin/env python3
"""Output writer for W03 Context Judgment.

Produces:
1. Machine-readable /app/output/result.json (allow_nan=False) with unified outer fields:
   case_id, result, evidence, status, uncertainties.
2. Human-verifiable Markdown judgment table (--out-md).

Uses the supplied audit report or runs verify_judgments.audit_judgments.
Checks declared group coverage before marking a result complete.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

# Allow sibling import when invoked directly as a script
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from verify_judgments import _load_judgment_list, audit_judgments  # noqa: E402


def _md_escape(text: str) -> str:
    return (text or "").replace("|", "\\|").replace("\r\n", "\n").replace("\n", "<br>")


def build_result_payload(
    extracted: dict[str, Any],
    judgments_payload: Any,
    audit_report: dict[str, Any],
    case_id_override: str | None = None,
    status_override: str | None = None,
    uncertainties: list[str] | None = None,
) -> dict[str, Any]:
    case_id = (case_id_override or extracted.get("case_id") or "UNKNOWN").strip().upper()
    raw_items = _load_judgment_list(judgments_payload)

    # Order judgments to match extracted candidate_ids order
    order_index = {cid: idx for idx, cid in enumerate(extracted.get("candidate_ids") or [])}
    normalized_items: list[dict[str, Any]] = []
    for item in raw_items:
        cid = str(item.get("candidate_id") or "").strip()
        normalized_items.append(
            {
                "candidate_id": cid,
                "observed_features": str(item.get("observed_features") or "").strip(),
                "verdict": str(item.get("verdict") or "").strip(),
                "context_function": str(item.get("context_function") or "").strip(),
                "traceable_evidence": str(
                    item.get("traceable_evidence") or item.get("evidence_basis") or ""
                ).strip(),
                "handling_direction": str(item.get("handling_direction") or "").strip(),
            }
        )
    normalized_items.sort(key=lambda x: (order_index.get(x["candidate_id"], 999999), x["candidate_id"]))

    revise_count = sum(1 for it in normalized_items if it["verdict"] == "应修改")
    keep_count = sum(1 for it in normalized_items if it["verdict"] == "应保留")
    declared_group_ids = list(dict.fromkeys(
        group["id"] for group in (extracted.get("candidate_groups") or []) if group.get("id")
    ))
    extracted_ids = order_index.keys() | {c["candidate_id"] for c in (extracted.get("candidates") or [])}
    judged_ids = {item["candidate_id"] for item in normalized_items}
    missing_groups = set(declared_group_ids) - extracted_ids - judged_ids

    unc_list: list[str] = list(uncertainties or [])
    if extracted.get("sha256_match") is False:
        unc_list.append(
            f"输入 Word 文件 SHA-256 与 input.json 记录不一致（实际={extracted.get('sha256')}，"
            f"预期={extracted.get('expected_sha256')}）。"
        )
    if extracted.get("unlabeled_yellow_paragraphs"):
        unc_list.append(
            f"文档存在 {len(extracted['unlabeled_yellow_paragraphs'])} 处未标注候选编号的黄色高亮段落，"
            "按不扩大候选范围原则未纳入判别清单。"
        )
    for w in audit_report.get("warnings") or []:
        if w["code"] == "MISSING_DECLARED_GROUP_CANDIDATE" and w["candidate_id"] in missing_groups:
            continue
        unc_list.append(f"[{w['code']}] {w['candidate_id']}: {w['detail']}")

    for group_id in sorted(missing_groups):
        unc_list.append(f"声明分组 {group_id} 未从 Word 原文中定位，交付缺少该组判别。")
    if not normalized_items:
        unc_list.append("本次未生成任何候选判别。")

    if status_override and status_override != "成功":
        status = status_override
    elif missing_groups:
        status = "部分完成" if normalized_items else "无法判断"
    elif audit_report.get("passed"):
        status = "成功" if normalized_items else "无法判断"
    elif normalized_items:
        status = "部分完成"
        unc_list.append(
            f"确定性审计存在 {len(audit_report.get('hard_errors') or [])} 项硬错误，详见 evidence.audit_report。"
        )
    else:
        status = "失败"

    per_candidate_anchors = [
        {
            "candidate_id": c["candidate_id"],
            "location": c["location"],
            "section_heading": c.get("section_heading", ""),
            "is_grouped": c.get("is_grouped", False),
            "yellow_highlights": c.get("yellow_highlights", []),
            "highlight_spans": c.get("highlight_spans", []),
            "comment_count": len(c.get("comments") or []),
            "paragraph_sha256": c.get("paragraph_sha256", ""),
        }
        for c in (extracted.get("candidates") or [])
    ]

    return {
        "case_id": case_id,
        "result": {
            "case_id": case_id,
            "total_candidates": len(normalized_items),
            "revise_count": revise_count,
            "keep_count": keep_count,
            "judgments": normalized_items,
        },
        "evidence": {
            "source_docx": extracted.get("source_docx", ""),
            "source_sha256": extracted.get("sha256", ""),
            "expected_sha256": extracted.get("expected_sha256"),
            "sha256_match": extracted.get("sha256_match"),
            "candidate_groups_applied": [
                group_id for group_id in declared_group_ids if group_id in extracted_ids
            ],
            "audit_passed": bool(audit_report.get("passed")),
            "audit_summary": audit_report.get("summary", {}),
            "audit_hard_errors": audit_report.get("hard_errors", []),
            "per_candidate_anchors": per_candidate_anchors,
        },
        "status": status,
        "uncertainties": unc_list,
    }


def render_markdown_report(payload: dict[str, Any]) -> str:
    res = payload["result"]
    ev = payload["evidence"]
    lines: list[str] = [
        f"# W03 语境判别结果报告（{payload['case_id']}）",
        "",
        f"- **案例编号 (`case_id`)**：`{payload['case_id']}`",
        f"- **运行状态 (`status`)**：`{payload['status']}`",
        f"- **候选总数**：{res['total_candidates']}（应修改：{res['revise_count']}；应保留：{res['keep_count']}）",
        f"- **源文件 SHA-256**：`{ev.get('source_sha256', '')}`（核验匹配：`{ev.get('sha256_match')}`）",
        f"- **分组归并候选**：`{', '.join(ev.get('candidate_groups_applied') or []) or '无'}`",
        f"- **确定性审计**：`{'PASS' if ev.get('audit_passed') else 'FAIL'}`",
        "",
        "## 逐候选判别总表",
        "",
        "| 候选编号 | 观察到的表达特征 | 判定结论 | 语境功能 | 可回查依据 | 处理方向 |",
        "| --- | --- | :---: | --- | --- | --- |",
    ]
    for it in res["judgments"]:
        lines.append(
            f"| `{_md_escape(it['candidate_id'])}` "
            f"| {_md_escape(it['observed_features'])} "
            f"| **{_md_escape(it['verdict'])}** "
            f"| {_md_escape(it['context_function'])} "
            f"| {_md_escape(it['traceable_evidence'])} "
            f"| {_md_escape(it['handling_direction'])} |"
        )

    lines.append("")
    if payload["uncertainties"]:
        lines.append("## 不确定性与边界说明 (`uncertainties`)")
        lines.append("")
        for u in payload["uncertainties"]:
            lines.append(f"- {u}")
        lines.append("")

    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Write W03 result.json and Markdown judgment report.")
    parser.add_argument("--extracted", required=True, help="Path to candidates_extracted.json")
    parser.add_argument("--judgments", required=True, help="Path to verified judgments JSON")
    parser.add_argument("--audit", default=None, help="Optional pre-computed audit_report.json")
    parser.add_argument("--case-id", default=None, help="Optional case_id override")
    parser.add_argument(
        "--status", default=None, help="Optional explicit status; 成功 requires a complete, nonempty result."
    )
    parser.add_argument("--uncertainty", action="append", default=[], help="Optional uncertainty note (repeatable)")
    parser.add_argument("--out-json", required=True, help="Output JSON path (e.g. /app/output/result.json)")
    parser.add_argument("--out-md", default=None, help="Optional readable Markdown report path")
    parser.add_argument(
        "--allow-failed-audit",
        action="store_true",
        help="Write output even if audit fails (status will be downgraded to 部分完成/失败).",
    )
    args = parser.parse_args()

    extracted = json.loads(Path(args.extracted).read_text(encoding="utf-8"))
    judgments_payload = json.loads(Path(args.judgments).read_text(encoding="utf-8"))

    if args.audit:
        audit_report = json.loads(Path(args.audit).read_text(encoding="utf-8"))
    else:
        audit_report = audit_judgments(extracted, judgments_payload)

    if not audit_report.get("passed") and not args.allow_failed_audit:
        print(
            "[write_w03_outputs] REFUSED: audit did not pass. Fix hard errors or pass --allow-failed-audit.",
            file=sys.stderr,
        )
        return 1

    payload = build_result_payload(
        extracted=extracted,
        judgments_payload=judgments_payload,
        audit_report=audit_report,
        case_id_override=args.case_id,
        status_override=args.status,
        uncertainties=args.uncertainty,
    )

    out_json = Path(args.out_json)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf-8",
    )

    if args.out_md:
        out_md = Path(args.out_md)
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(render_markdown_report(payload), encoding="utf-8")

    print(
        f"[write_w03_outputs] OK: case={payload['case_id']}, status={payload['status']} -> {out_json}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
