#!/usr/bin/env python3
"""Deterministic audit gate for W03 Context Judgment drafts.

Validates a draft judgments JSON against candidates_extracted.json:
1. 100% candidate_id bijection (no missing IDs, no extra/out-of-scope IDs, no duplicate IDs).
2. No splitting of candidate_groups (each group ID appears exactly once; rejects split sub-IDs).
3. Strict binary verdict: MUST be exactly "应修改" or "应保留" (rejects any third/fuzzy verdict).
4. All 6 required fields present and non-empty per candidate:
   candidate_id, observed_features, verdict, context_function, traceable_evidence, handling_direction.
5. No rewriting: forbids rewrite fields and full-paragraph rewrite drafts inside handling_direction.
6. Traceable evidence authenticity: verifies evidence anchors back to the source manuscript/highlights/comments.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ALLOWED_VERDICTS = {"应修改", "应保留"}

REQUIRED_FIELDS = (
    "candidate_id",
    "observed_features",
    "verdict",
    "context_function",
    "traceable_evidence",
    "handling_direction",
)

FORBIDDEN_REWRITE_KEYS = {
    "rewritten_text",
    "rewrite",
    "revised_text",
    "revised_paragraph",
    "replacement_text",
    "改写稿",
    "替换稿",
    "修改后原文",
    "修改后全文",
}

REWRITE_DRAFT_PATTERNS = [
    re.compile(r"(?:改写为|修改为|替换为|改写稿|修改后全文|建议改为)\s*[:：]\s*[“\"「]?[^。；\n]{25,}"),
    re.compile(r"(?:rewritten\s+(?:text|paragraph|version))\s*[:：]", re.IGNORECASE),
]

QUOTE_RE = re.compile(r"[“\"「『]([^”\"」』]{2,})[”\"」』]")

DANGEROUS_DELETE_RE = re.compile(
    r"(?:删除整句|整句删除|删除该句|删去该句|删去整句|删去全部|全部删去|直接删除该句|直接删去该句)"
)
PRESERVE_HINT_RE = re.compile(r"(?:保留|不可丢失|须保留|不得删|维持|保护|不改变|不削弱)")
BOUNDARY_PRESERVE_RE = re.compile(
    r"(?:边界|限定|适用|否定|条件|范围|人群|样本|定义|局限|因果|外推|机制|伦理|数据|事实|观察|结论|步骤|顺序|指标|变量|受试者|患者)"
)
LOCKED_BOUNDARY_SOURCE_RE = re.compile(
    r"(?:锁定|不可削弱|不可删|禁止删|不得删|必须保留|临床适用|适用人群|否定范围|伦理边界|样本范围|仅适用于|不能直接外推|尚不能推断|排除标准|纳入标准)"
)

GENERIC_STOP_BIGRAMS = {
    "研究", "结果", "分析", "表明", "显示", "可以", "进行", "以及", "我们", "本文",
    "认为", "存在", "具有", "相关", "影响", "方面", "问题", "方法", "内容", "部分",
    "情况", "数据", "主要", "通过", "不同", "之间", "其中", "同时", "因此", "但是",
    "然而", "对于", "关于", "目前", "现有", "一项", "多项", "上述", "以下", "如下",
}

SHALLOW_PLACEHOLDER_SET = {
    "n/a",
    "na",
    "none",
    "null",
    "tbd",
    "todo",
    "无",
    "暂无",
    "略",
    "见原文",
    "见上",
    "见上文",
    "见前文",
    "同上",
    "如原文所示",
    "详见原文",
    "待补充",
    "待定",
    "无特殊功能",
    "按原稿处理",
    "保持不变",
    "删除",
    "修改",
    "保留",
}

SUBSTANTIVE_FIELDS = ("context_function", "traceable_evidence", "handling_direction")
GROUP_SCOPE_CUE_RE = re.compile(
    r"(?:至|……|\.{3}|等[五六四三多]?[项处条个]?|全部|各项|多项|多处|整体|枚举|分组|并列|序数|五[条项处个]|六[条项处个]|四[条项处个])"
)


def _norm_ws(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def _is_lazy_placeholder(text: str) -> tuple[bool, str]:
    raw = (text or "").strip()
    low = re.sub(r"[\s。；;，,.:：!！?？\-—()（）\[\]【】]+", "", raw).lower()
    if low in SHALLOW_PLACEHOLDER_SET:
        return True, f"placeholder/perfunctory text {raw!r} is not allowed"
    return False, ""


def _is_brief_field(text: str) -> tuple[bool, str]:
    raw = (text or "").strip()
    meaningful = re.findall(r"[\u4e00-\u9fffA-Za-z0-9]", raw)
    if len(meaningful) < 8:
        return True, f"brief field ({len(meaningful)} meaningful chars < 8): {raw!r}"
    return False, ""


def _get_evidence_text(item: dict[str, Any]) -> str:
    val = item.get("traceable_evidence")
    if isinstance(val, str) and val.strip():
        return val.strip()
    alias = item.get("evidence_basis")
    if isinstance(alias, str) and alias.strip():
        return alias.strip()
    return ""


def _load_judgment_list(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        if isinstance(payload.get("judgments"), list):
            return payload["judgments"]
        if isinstance(payload.get("result"), dict) and isinstance(payload["result"].get("judgments"), list):
            return payload["result"]["judgments"]
        if isinstance(payload.get("candidates"), list):
            return payload["candidates"]
    raise ValueError("Judgments JSON must be a list or a dict containing 'judgments'.")


PARA_REF_RE = re.compile(r"(?:paragraph\[(\d+)\]|P\[(\d+)\]|第\s*(\d+)\s*段)", re.IGNORECASE)


def _quote_segments_match(quote: str, target_norm: str) -> bool:
    segments = [_norm_ws(seg) for seg in re.split(r"……+|\.{3,}|…+", quote) if _norm_ws(seg)]
    valid_segs = [s for s in segments if len(s) >= 2]
    if not valid_segs:
        return True
    return all(seg in target_norm for seg in valid_segs)


def _extract_content_tokens(text: str) -> set[str]:
    """Extract substantive 2-char CJK bigrams and >=3-char alphanumeric tokens for relevance overlap."""
    tokens: set[str] = set()
    for run in re.findall(r"[\u4e00-\u9fff]{2,}", text or ""):
        for i in range(len(run) - 1):
            bg = run[i : i + 2]
            if bg not in GENERIC_STOP_BIGRAMS:
                tokens.add(bg)
    for word in re.findall(r"[A-Za-z0-9]{3,}", text or ""):
        tokens.add(word.lower())
    return tokens


def _has_locked_boundary(candidate: dict[str, Any]) -> bool:
    pool = [
        candidate.get("paragraph_text") or "",
        *(candidate.get("yellow_highlights") or []),
    ]
    for cm in candidate.get("comments") or []:
        pool.append(cm.get("author") or "")
        pool.append(cm.get("text") or "")
    return bool(LOCKED_BOUNDARY_SOURCE_RE.search(" ".join(pool)))


def _evidence_matches_source(
    evidence: str,
    candidate: dict[str, Any],
    body_paragraphs_by_idx: dict[int, str] | None = None,
) -> tuple[bool, str, list[dict[str, str]]]:
    """Verify traceable_evidence against candidate context and stated paragraph[i] locators.

    Returns (passed_hard_grounding, reason, advisory_warnings).
    """
    ev_warnings: list[dict[str, str]] = []
    ev_norm = _norm_ws(evidence)
    if len(ev_norm) < 2:
        return False, "traceable_evidence is too short (<2 non-space chars)", ev_warnings

    local_chunks: list[str] = [
        candidate.get("paragraph_text") or "",
        *(candidate.get("yellow_highlights") or []),
        *(candidate.get("context_before") or []),
        *(candidate.get("context_after") or []),
        *(candidate.get("table_notes") or []),
    ]
    cand_extras: list[str] = [*(candidate.get("yellow_highlights") or [])]
    for cm in candidate.get("comments") or []:
        c_txt = cm.get("text") or ""
        c_anc = cm.get("anchored_text") or ""
        local_chunks.append(c_txt)
        local_chunks.append(c_anc)
        cand_extras.append(c_txt)
        cand_extras.append(c_anc)

    local_pool_norm = _norm_ws(" ".join(local_chunks))
    source_chunks: list[str] = list(local_chunks)

    body_map = body_paragraphs_by_idx or {}
    max_body_idx = max(body_map.keys()) if body_map else -1

    # Record all explicit paragraph locators with their char positions and check range
    locators: list[tuple[int, int]] = []
    seen_oob: set[int] = set()
    for m in PARA_REF_RE.finditer(evidence):
        idx_str = m.group(1) or m.group(2) or m.group(3)
        if idx_str and idx_str.isdigit():
            p_i = int(idx_str)
            locators.append((m.start(), p_i))
            if p_i in body_map:
                source_chunks.append(body_map[p_i])
            elif body_map and p_i not in seen_oob:
                seen_oob.add(p_i)
                ev_warnings.append(
                    {
                        "code": "OUT_OF_RANGE_PARAGRAPH_LOCATOR",
                        "detail": (
                            f"Cited locator paragraph[{p_i}] does not exist (valid range: 0..{max_body_idx}); "
                            "do a quick reread to fix the locator."
                        ),
                    }
                )

    source_norm = _norm_ws(" ".join(source_chunks))
    full_body_norm = _norm_ws(" ".join(body_map.values())) if body_map else source_norm

    if not source_norm and not full_body_norm:
        return True, "source_empty_skip", ev_warnings

    # 1. Check EACH explicit quoted snippet against both its stated locator and full document
    quote_matches = list(QUOTE_RE.finditer(evidence))
    if quote_matches:
        matched_any = False
        matched_local_quote = False
        distant_matched_quotes: list[str] = []
        unmatched_anywhere: list[str] = []
        cand_p_idx = candidate.get("paragraph_index")

        for qm in quote_matches:
            q = qm.group(1).strip()
            segments = [_norm_ws(seg) for seg in re.split(r"……+|\.{3,}|…+", q) if _norm_ws(seg)]
            valid_segs = [s for s in segments if len(s) >= 2]
            if not valid_segs:
                continue

            # Nearest preceding explicit locator before this quote (if any)
            stated_idx: int | None = None
            for l_pos, l_idx in locators:
                if l_pos <= qm.start():
                    stated_idx = l_idx
                else:
                    break

            in_local = _quote_segments_match(q, local_pool_norm)
            in_doc = in_local or _quote_segments_match(q, source_norm) or _quote_segments_match(q, full_body_norm)
            if in_doc:
                matched_any = True
                if in_local:
                    matched_local_quote = True
                else:
                    distant_matched_quotes.append(q)
                if stated_idx is not None and stated_idx in body_map:
                    stated_pool = body_map[stated_idx]
                    if cand_p_idx is not None and stated_idx == cand_p_idx:
                        stated_pool = stated_pool + " " + " ".join(cand_extras)
                    if not _quote_segments_match(q, _norm_ws(stated_pool)):
                        ev_warnings.append(
                            {
                                "code": "LOCATOR_QUOTE_MISMATCH",
                                "detail": (
                                    f"Quoted snippet {q!r} does not match stated paragraph[{stated_idx}]; "
                                    "reread that paragraph to verify locator accuracy."
                                ),
                            }
                        )
            else:
                unmatched_anywhere.append(q)

        if not matched_any:
            return (
                False,
                f"quoted snippet(s) not found in candidate source or body_paragraphs: {unmatched_anywhere[:2]}",
                ev_warnings,
            )
        if unmatched_anywhere:
            ev_warnings.append(
                {
                    "code": "UNVERIFIED_EXTRA_QUOTE",
                    "detail": (
                        f"Additional quoted snippet(s) not found in manuscript: {unmatched_anywhere[:2]}; "
                        "reread source and verify every quotation."
                    ),
                }
            )
        # Advisory distant-paragraph relevance check when sole supporting quote(s) are distant
        if not matched_local_quote and distant_matched_quotes:
            cand_core = " ".join(
                [
                    candidate.get("paragraph_text") or "",
                    *(candidate.get("yellow_highlights") or []),
                    *(cm.get("text") or "" for cm in (candidate.get("comments") or [])),
                ]
            )
            cand_tokens = _extract_content_tokens(cand_core)
            quote_tokens = _extract_content_tokens(" ".join(distant_matched_quotes))
            if cand_tokens and quote_tokens and not (cand_tokens & quote_tokens):
                ev_warnings.append(
                    {
                        "code": "DISTANT_QUOTE_LOW_RELEVANCE",
                        "detail": (
                            "Evidence relies solely on distant paragraph quote(s) with zero lexical/conceptual "
                            "overlap with the candidate paragraph or boundary; verify the cross-section connection."
                        ),
                    }
                )
        return True, "quoted_snippet_verified", ev_warnings

    # 2. Check if any yellow highlight text appears in evidence
    for hl in candidate.get("yellow_highlights") or []:
        hn = _norm_ws(hl)
        if len(hn) >= 2 and hn in ev_norm:
            return True, "highlight_span_verified", ev_warnings

    # 3. Sliding 4-char substring overlap against candidate paragraph/cited paragraphs/full body
    para_norm = _norm_ws(candidate.get("paragraph_text") or "")
    target_pool = source_norm if len(source_norm) >= 4 else (para_norm or full_body_norm)
    window = 4
    if len(ev_norm) >= window and len(target_pool) >= window:
        for idx in range(len(ev_norm) - window + 1):
            gram = ev_norm[idx : idx + window]
            if gram in target_pool or (full_body_norm and gram in full_body_norm):
                return True, "ngram_overlap_verified", ev_warnings

    return (
        False,
        "traceable_evidence has no verifiable verbatim span from candidate paragraph/highlights/comments/body_paragraphs",
        ev_warnings,
    )


def audit_judgments(
    extracted: dict[str, Any],
    judgments_payload: Any,
) -> dict[str, Any]:
    hard_errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    try:
        items = _load_judgment_list(judgments_payload)
    except ValueError as exc:
        return {
            "passed": False,
            "case_id": extracted.get("case_id", "UNKNOWN"),
            "hard_errors": [{"code": "INVALID_SCHEMA", "candidate_id": None, "detail": str(exc)}],
            "warnings": [],
            "summary": {"expected_count": len(extracted.get("candidate_ids") or []), "submitted_count": 0},
        }

    expected_ids: list[str] = list(extracted.get("candidate_ids") or [])
    expected_set = set(expected_ids)
    candidates_by_id: dict[str, dict[str, Any]] = {
        c["candidate_id"]: c for c in (extracted.get("candidates") or [])
    }
    group_ids: set[str] = {
        g["id"] for g in (extracted.get("candidate_groups") or []) if g.get("id")
    }
    body_paragraphs_by_idx: dict[int, str] = {
        int(bp["index"]): str(bp.get("text") or "")
        for bp in (extracted.get("body_paragraphs") or [])
        if isinstance(bp, dict) and "index" in bp
    }

    seen_counts: dict[str, int] = {}
    submitted_ids: list[str] = []

    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            hard_errors.append(
                {
                    "code": "NON_OBJECT_ITEM",
                    "candidate_id": None,
                    "detail": f"Item at index {idx} is not a JSON object.",
                }
            )
            continue

        cid = str(item.get("candidate_id") or "").strip()
        submitted_ids.append(cid)
        seen_counts[cid] = seen_counts.get(cid, 0) + 1

        # Forbidden rewrite keys check
        bad_keys = [k for k in item.keys() if k in FORBIDDEN_REWRITE_KEYS]
        if bad_keys:
            hard_errors.append(
                {
                    "code": "FORBIDDEN_REWRITE_FIELD",
                    "candidate_id": cid or f"index[{idx}]",
                    "detail": f"Forbidden rewrite field(s) present: {bad_keys}. W03 forbids rewriting source text.",
                }
            )

        # Check for split candidate_group IDs (e.g. C01-8a, C01-8-1, C01-8(1))
        for gid in group_ids:
            if cid != gid and re.match(rf"^{re.escape(gid)}(?:[a-zA-Z]|[-_.\(（]\d+[\)）]?)$", cid):
                hard_errors.append(
                    {
                        "code": "SPLIT_CANDIDATE_GROUP",
                        "candidate_id": cid,
                        "detail": f"Candidate group '{gid}' was split into '{cid}'. Must output exactly once under '{gid}'.",
                    }
                )

        # Check required 6 fields (supports evidence_basis as alias for traceable_evidence)
        for field in REQUIRED_FIELDS:
            val = _get_evidence_text(item) if field == "traceable_evidence" else item.get(field)
            if not isinstance(val, str) or not val.strip():
                hard_errors.append(
                    {
                        "code": "MISSING_REQUIRED_FIELD",
                        "candidate_id": cid or f"index[{idx}]",
                        "detail": f"Required field '{field}' is missing or empty.",
                    }
                )
            elif field in SUBSTANTIVE_FIELDS:
                is_lazy, lazy_reason = _is_lazy_placeholder(val)
                if is_lazy:
                    hard_errors.append(
                        {
                            "code": "SHALLOW_OR_PLACEHOLDER_FIELD",
                            "candidate_id": cid or f"index[{idx}]",
                            "detail": f"Field '{field}' is non-substantive: {lazy_reason}.",
                        }
                    )
                else:
                    is_brief, brief_reason = _is_brief_field(val)
                    if is_brief:
                        warnings.append(
                            {
                                "code": "BRIEF_SUBSTANTIVE_FIELD",
                                "candidate_id": cid or f"index[{idx}]",
                                "detail": f"Field '{field}' is concise ({brief_reason}); ensure boundary/evidence is clear.",
                            }
                        )

        # Strict binary verdict check
        verdict = str(item.get("verdict") or "").strip()
        if verdict not in ALLOWED_VERDICTS:
            hard_errors.append(
                {
                    "code": "INVALID_VERDICT",
                    "candidate_id": cid or f"index[{idx}]",
                    "detail": f"Verdict must be strictly one of {sorted(ALLOWED_VERDICTS)}, got: {verdict!r}.",
                }
            )

        # Check no full rewrite draft inside handling_direction
        handling = str(item.get("handling_direction") or "")
        for pat in REWRITE_DRAFT_PATTERNS:
            if pat.search(handling):
                hard_errors.append(
                    {
                        "code": "FORBIDDEN_REWRITE_DRAFT",
                        "candidate_id": cid or f"index[{idx}]",
                        "detail": "handling_direction appears to contain a full rewrite draft. Give direction only, do not rewrite.",
                    }
                )
                break

        # Source-specific checks if cid is in expected_set
        cand = candidates_by_id.get(cid)
        if cand is not None:
            evidence = _get_evidence_text(item)
            ok_ev, ev_reason, ev_warns = _evidence_matches_source(evidence, cand, body_paragraphs_by_idx)
            for ew in ev_warns:
                warnings.append(
                    {
                        "code": ew["code"],
                        "candidate_id": cid,
                        "detail": ew["detail"],
                    }
                )
            if not ok_ev:
                hard_errors.append(
                    {
                        "code": "UNGROUNDED_EVIDENCE",
                        "candidate_id": cid,
                        "detail": ev_reason,
                    }
                )

            # Check if handling_direction copies >75% of a long paragraph verbatim as a disguised rewrite
            para_norm = _norm_ws(cand.get("paragraph_text") or "")
            hand_norm = _norm_ws(handling)
            if len(para_norm) >= 40 and para_norm in hand_norm:
                hard_errors.append(
                    {
                        "code": "PARAGRAPH_ECHO_IN_HANDLING",
                        "candidate_id": cid,
                        "detail": "handling_direction embeds the entire source paragraph; provide concise handling direction only.",
                    }
                )

            # Advisory warnings for severe-error prevention (including locked-boundary deletion masking)
            if verdict == "应修改":
                if DANGEROUS_DELETE_RE.search(handling):
                    has_generic_preserve = bool(PRESERVE_HINT_RE.search(handling))
                    has_boundary_preserve = bool(BOUNDARY_PRESERVE_RE.search(handling))
                    if _has_locked_boundary(cand) and not (has_generic_preserve and has_boundary_preserve):
                        warnings.append(
                            {
                                "code": "LOCKED_BOUNDARY_DELETION_RISK",
                                "candidate_id": cid,
                                "detail": (
                                    "handling_direction proposes whole-sentence deletion on a locked/restricted "
                                    "boundary without explicitly preserving the protected clinical/scope/evidence "
                                    "restriction (generic '保留'+heading/format does not protect the boundary); "
                                    "reread and verify."
                                ),
                            }
                        )
                    elif not has_generic_preserve:
                        warnings.append(
                            {
                                "code": "SEVERE_ERROR_RISK_DELETE",
                                "candidate_id": cid,
                                "detail": "handling_direction proposes deleting whole sentence without stating non-losable info to retain.",
                            }
                        )
                elif not PRESERVE_HINT_RE.search(handling):
                    warnings.append(
                        {
                            "code": "MISSING_PRESERVE_BOUNDARY_HINT",
                            "candidate_id": cid,
                            "detail": "For '应修改', explicitly specify what core facts/conditions/boundaries must be retained (R3).",
                        }
                    )

            # Soft semantic reminder for grouped candidates (never hard-block on literal ordinal spelling)
            if cand.get("is_grouped"):
                combined_txt = " ".join(
                    [
                        str(item.get("observed_features") or ""),
                        str(item.get("context_function") or ""),
                        evidence,
                        handling,
                    ]
                )
                members = [
                    str(m).strip().rstrip("，,、.。")
                    for m in ((cand.get("group_info") or {}).get("members") or [])
                    if str(m).strip()
                ]
                if len(members) >= 2:
                    matched_members = [m for m in members if m and m in combined_txt]
                    has_group_cue = bool(GROUP_SCOPE_CUE_RE.search(combined_txt))
                    if len(matched_members) < 2 and not has_group_cue:
                        warnings.append(
                            {
                                "code": "GROUP_SEMANTIC_COVERAGE_REMINDER",
                                "candidate_id": cid,
                                "detail": (
                                    f"Grouped candidate '{cid}' covers multiple highlights ({members[:3]}...); "
                                    "verify the judgment evaluates the full grouped enumeration semantics."
                                ),
                            }
                        )

    # Set-level bijection checks & reconciliation with declared candidate_groups
    submitted_set = set(submitted_ids)
    missing_ids = [cid for cid in expected_ids if cid not in submitted_set]
    extra_ids = [cid for cid in submitted_ids if cid and cid not in expected_set]
    duplicate_ids = [cid for cid, cnt in seen_counts.items() if cid and cnt > 1]
    missing_declared_group_ids = sorted(
        gid for gid in group_ids if gid not in expected_set and gid not in submitted_set
    )

    for gid in missing_declared_group_ids:
        warnings.append(
            {
                "code": "MISSING_DECLARED_GROUP_CANDIDATE",
                "candidate_id": gid,
                "detail": (
                    f"Declared candidate_groups ID '{gid}' is absent from both extraction and judgments; "
                    "recover its paragraph anchor before finalizing."
                ),
            }
        )

    for mid in missing_ids:
        hard_errors.append(
            {
                "code": "MISSING_CANDIDATE_ID",
                "candidate_id": mid,
                "detail": f"Expected candidate '{mid}' is missing from judgments.",
            }
        )
    for eid in extra_ids:
        # Avoid double-reporting if already caught as SPLIT_CANDIDATE_GROUP
        already_split = any(
            e["code"] == "SPLIT_CANDIDATE_GROUP" and e["candidate_id"] == eid
            for e in hard_errors
        )
        if not already_split:
            hard_errors.append(
                {
                    "code": "OUT_OF_SCOPE_CANDIDATE_ID",
                    "candidate_id": eid,
                    "detail": f"Candidate '{eid}' is not in the frozen input candidate list (scope expansion forbidden).",
                }
            )
    for did in duplicate_ids:
        hard_errors.append(
            {
                "code": "DUPLICATE_CANDIDATE_ID",
                "candidate_id": did,
                "detail": f"Candidate '{did}' appears {seen_counts[did]} times (must appear exactly once).",
            }
        )

    revise_count = sum(1 for it in items if isinstance(it, dict) and it.get("verdict") == "应修改")
    keep_count = sum(1 for it in items if isinstance(it, dict) and it.get("verdict") == "应保留")

    return {
        "passed": len(hard_errors) == 0,
        "case_id": extracted.get("case_id", "UNKNOWN"),
        "hard_errors": hard_errors,
        "warnings": warnings,
        "summary": {
            "expected_count": len(expected_ids),
            "submitted_count": len(items),
            "missing_ids": missing_ids,
            "missing_declared_group_ids": missing_declared_group_ids,
            "extra_ids": extra_ids,
            "duplicate_ids": duplicate_ids,
            "revise_count": revise_count,
            "keep_count": keep_count,
            "hard_error_count": len(hard_errors),
            "warning_count": len(warnings),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Deterministic audit gate for W03 judgments.")
    parser.add_argument("--extracted", required=True, help="Path to candidates_extracted.json")
    parser.add_argument("--judgments", required=True, help="Path to draft judgments JSON")
    parser.add_argument("--out", default=None, help="Optional output path for audit_report.json")
    args = parser.parse_args()

    extracted = json.loads(Path(args.extracted).read_text(encoding="utf-8"))
    judgments_payload = json.loads(Path(args.judgments).read_text(encoding="utf-8"))

    report = audit_judgments(extracted, judgments_payload)
    report_str = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report_str, encoding="utf-8")
    else:
        print(report_str)

    if report["passed"]:
        print(
            f"[verify_judgments] PASS: case={report['case_id']}, "
            f"{report['summary']['submitted_count']}/{report['summary']['expected_count']} candidates verified "
            f"(应修改={report['summary']['revise_count']}, 应保留={report['summary']['keep_count']}, "
            f"warnings={report['summary']['warning_count']})",
            file=sys.stderr,
        )
        return 0

    print(
        f"[verify_judgments] FAIL: case={report['case_id']}, "
        f"{report['summary']['hard_error_count']} hard error(s):",
        file=sys.stderr,
    )
    for err in report["hard_errors"]:
        print(f"  - [{err['code']}] {err['candidate_id']}: {err['detail']}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
