#!/usr/bin/env python3
"""Pure-stdlib DOCX candidate extractor for W03 Context Judgment.

Parses word/document.xml and word/comments.xml using zipfile + xml.etree.ElementTree:
- Extracts body paragraphs and tables in document order.
- Extracts yellow highlights (w:highlight and yellowish w:shd) per paragraph/cell.
- Extracts native Word comments (author, date, text, anchored span) attached to each paragraph/cell.
- Reads input.json (when provided) to resolve material.path, expected_sha256, case_id,
  and candidate_groups (consolidating multi-highlight ordinal groups into a single candidate ID).
- Outputs structured JSON (/app/work/candidates_extracted.json) and a compact text summary.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W = f"{{{W_NS}}}"

# Matches candidate IDs such as C01-1, C01-8, C03-12, P01-3, etc.
CANDIDATE_ID_RE = re.compile(
    r"(?<![A-Za-z0-9])(?P<id>(?:C|P|[A-Z])\d{2}-\d{1,3})(?![A-Za-z0-9\-])"
)
PURE_CANDIDATE_CELL_RE = re.compile(
    r"^\s*[\[【(（]?(?P<id>(?:C|P|[A-Z])\d{2}-\d{1,3})[\]】)）]?\s*$"
)

YELLOW_HIGHLIGHT_VALS = {"yellow", "darkyellow"}
YELLOW_SHD_HEX = {
    "FFFF00",
    "FFF2CC",
    "FFE699",
    "FEF2CB",
    "FFF9C4",
    "FFEB3B",
    "FFF59D",
    "FFFF99",
    "FFFF66",
    "FCE5CD",
}

REQ_KEYWORDS = (
    "作者要求",
    "编辑要求",
    "编辑范围",
    "锁定要求",
    "锁定范围",
    "不可修改",
    "不改写",
    "研究设计",
    "术语说明",
    "任务说明",
    "判别范围",
    "候选说明",
    "author instruction",
    "editorial scope",
    "lock scope",
    "do not rewrite",
)

HEADING_RE = re.compile(
    r"^(?:第[一二三四五六七八九十\d]+[章节部分]|"
    r"[一二三四五六七八九十]+[、.]|"
    r"\d+(?:\.\d+){0,2}\s+\S|"
    r"(?:摘要|引言|背景|方法|研究方法|结果|讨论|局限|结论|参考文献|研究内容|理论框架|伦理边界|Abstract|Introduction|Methods|Results|Discussion|Conclusion)\b)"
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize_candidate_id(raw_id: str) -> str:
    m = re.match(r"^([A-Za-z])(\d+)-(\d+)$", raw_id.strip().upper())
    if not m:
        return raw_id.strip().upper()
    prefix, case_num, item_num = m.group(1), int(m.group(2)), int(m.group(3))
    return f"{prefix}{case_num:02d}-{item_num}"


def candidate_sort_key(cid: str) -> tuple[str, int, int, str]:
    m = re.match(r"^([A-Z]+)(\d+)-(\d+)$", cid)
    if m:
        return (m.group(1), int(m.group(2)), int(m.group(3)), cid)
    return ("ZZZ", 9999, 9999, cid)


def detect_language(texts: list[str]) -> str:
    joined = "\n".join(texts)
    cjk = len(re.findall(r"[\u4e00-\u9fff]", joined))
    latin = len(re.findall(r"[A-Za-z]", joined))
    if cjk == 0 and latin == 0:
        return "unknown"
    if cjk >= 20 and cjk * 3 >= latin:
        return "zh"
    if latin >= 40 and latin > cjk * 4:
        return "en"
    return "mixed"


def _run_text(run_el: ET.Element) -> str:
    parts: list[str] = []
    for child in run_el:
        tag = child.tag
        if tag == f"{W}t":
            if child.text:
                parts.append(child.text)
        elif tag == f"{W}tab":
            parts.append("\t")
        elif tag in (f"{W}br", f"{W}cr"):
            parts.append("\n")
        elif tag == f"{W}noBreakHyphen":
            parts.append("-")
        elif tag == f"{W}softHyphen":
            parts.append("")
    return "".join(parts)


def _run_highlight_color(run_el: ET.Element) -> str | None:
    rpr = run_el.find(f"{W}rPr")
    if rpr is None:
        return None
    hl = rpr.find(f"{W}highlight")
    if hl is not None:
        val = (hl.attrib.get(f"{W}val") or "").strip().lower()
        if val and val != "none":
            return val
    shd = rpr.find(f"{W}shd")
    if shd is not None:
        fill = (shd.attrib.get(f"{W}fill") or "").strip().upper().lstrip("#")
        if fill and fill not in ("AUTO", "FFFFFF", "000000"):
            if fill in YELLOW_SHD_HEX:
                return f"yellow(shd:{fill})"
            return f"shd:{fill}"
    return None


def parse_comments_xml(xml_bytes: bytes) -> dict[str, dict[str, Any]]:
    comments: dict[str, dict[str, Any]] = {}
    root = ET.fromstring(xml_bytes)
    for c_el in root.findall(f"{W}comment"):
        cid = c_el.attrib.get(f"{W}id", "").strip()
        if not cid:
            continue
        author = c_el.attrib.get(f"{W}author", "").strip()
        date = c_el.attrib.get(f"{W}date", "").strip()
        para_texts: list[str] = []
        for p_el in c_el.findall(f"{W}p"):
            p_parts = [_run_text(r) for r in p_el.findall(f".//{W}r")]
            joined = "".join(p_parts).strip()
            if joined:
                para_texts.append(joined)
        comments[cid] = {
            "comment_id": cid,
            "author": author,
            "date": date,
            "text": "\n".join(para_texts),
        }
    return comments


def parse_paragraph(
    p_el: ET.Element,
    comments_map: dict[str, dict[str, Any]],
    active_comments: set[str],
) -> dict[str, Any]:
    """Parse a single <w:p> element, tracking highlights (with char spans) and comment spans."""
    text_parts: list[str] = []
    highlights: list[dict[str, Any]] = []
    comment_ranges: dict[str, list[int]] = {}
    referenced_cids: set[str] = set(active_comments)
    cursor = 0
    prev_hl_color: str | None = None

    def _walk(el: ET.Element) -> None:
        nonlocal cursor, prev_hl_color
        tag = el.tag
        if tag == f"{W}commentRangeStart":
            cid = el.attrib.get(f"{W}id", "").strip()
            if cid:
                active_comments.add(cid)
                referenced_cids.add(cid)
            return
        if tag == f"{W}commentRangeEnd":
            cid = el.attrib.get(f"{W}id", "").strip()
            if cid:
                referenced_cids.add(cid)
                active_comments.discard(cid)
            return
        if tag == f"{W}commentReference":
            cid = el.attrib.get(f"{W}id", "").strip()
            if cid:
                referenced_cids.add(cid)
            return
        if tag == f"{W}r":
            for sub in el:
                if sub.tag == f"{W}commentReference":
                    cid = sub.attrib.get(f"{W}id", "").strip()
                    if cid:
                        referenced_cids.add(cid)
            r_text = _run_text(el)
            if r_text:
                start = cursor
                text_parts.append(r_text)
                cursor += len(r_text)
                color = _run_highlight_color(el)
                if color:
                    if highlights and prev_hl_color == color and highlights[-1]["end"] == start:
                        highlights[-1]["text"] += r_text
                        highlights[-1]["end"] = cursor
                    else:
                        highlights.append(
                            {
                                "color": color,
                                "text": r_text,
                                "start": start,
                                "end": cursor,
                            }
                        )
                    prev_hl_color = color
                else:
                    prev_hl_color = None
                for cid in active_comments:
                    comment_ranges.setdefault(cid, [start, cursor])[1] = cursor
            return
        for child in el:
            _walk(child)

    _walk(p_el)

    raw_full = "".join(text_parts)
    full_text = raw_full.strip()
    lead_ws = len(raw_full) - len(raw_full.lstrip())

    def trimmed_span(start: int, end: int) -> list[int]:
        raw = raw_full[start:end]
        left = max(0, start + len(raw) - len(raw.lstrip()) - lead_ws)
        return [left, left + len(raw.strip())]

    cleaned_highlights: list[dict[str, Any]] = []
    for h in highlights:
        stripped = h["text"].strip()
        if not stripped:
            continue
        start, end = trimmed_span(h["start"], h["end"])
        cleaned_highlights.append(
            {
                "color": h["color"],
                "is_yellow": h["color"].lower().startswith("yellow")
                or h["color"].lower() in YELLOW_HIGHLIGHT_VALS,
                "text": stripped,
                "start": start,
                "end": end,
            }
        )

    attached_comments: list[dict[str, Any]] = []
    for cid in sorted(referenced_cids, key=lambda x: (int(x) if x.isdigit() else 999999, x)):
        c_info = comments_map.get(cid, {"comment_id": cid, "author": "", "date": "", "text": ""})
        start, end = trimmed_span(*comment_ranges.get(cid, [0, 0]))
        attached_comments.append(
            {
                "comment_id": cid,
                "author": c_info["author"],
                "date": c_info["date"],
                "text": c_info["text"],
                "anchored_text": full_text[start:end],
                "span": [start, end] if start < end else None,
            }
        )

    # Check if paragraph style is a Heading
    p_style = ""
    ppr = p_el.find(f"{W}pPr")
    if ppr is not None:
        ps = ppr.find(f"{W}pStyle")
        if ps is not None:
            p_style = (ps.attrib.get(f"{W}val") or "").strip()

    return {
        "text": full_text,
        "style": p_style,
        "highlights": cleaned_highlights,
        "comments": attached_comments,
    }


def _extract_ids_from_text(text: str, case_prefix: str | None = None) -> list[str]:
    found: list[str] = []
    for m in CANDIDATE_ID_RE.finditer(text):
        nid = normalize_candidate_id(m.group("id"))
        if case_prefix and not nid.startswith(case_prefix + "-"):
            continue
        if nid not in found:
            found.append(nid)
    return found


def _is_heading(para: dict[str, Any]) -> bool:
    txt = para["text"]
    if not txt or len(txt) > 80:
        return False
    style = para.get("style", "").lower()
    if "heading" in style or "标题" in style or style.startswith("h"):
        return True
    if HEADING_RE.match(txt) and not txt.endswith(("。", ".", "；", ";")):
        return True
    return False


def _score_group_match(
    para: dict[str, Any],
    grp: dict[str, Any],
) -> tuple[int, int, int] | None:
    """Rank how strongly a paragraph matches an input.json candidate_groups entry.

    Priority tiers (higher tuple wins; weaker later matches never overwrite stronger ones):
      4: manifest paragraph_anchor match WITH highlighted members / yellow highlights
      3: ID-bearing anchored comment WITH yellow highlights
      2: ID-bearing paragraph text match WITH yellow highlights
      1: fallback (anchor without highlights, ordinal highlight similarity, or plain-text ID mention)
    """
    txt = para["text"]
    yellow_texts = [h["text"] for h in para["highlights"] if h["is_yellow"]]
    comment_texts = " ".join(c["text"] for c in para["comments"])
    gid = normalize_candidate_id(str(grp.get("id", "")))
    anchor = str(grp.get("paragraph_anchor") or "").strip()
    members = [str(m).strip() for m in grp.get("members", []) if str(m).strip()]

    has_anchor = bool(anchor and anchor in txt)
    has_comment_id = bool(gid and gid in comment_texts)
    has_text_id = bool(gid and gid in txt)
    has_hl = bool(yellow_texts)
    matched_members = (
        sum(1 for m in members if any(m in yh or yh in m for yh in yellow_texts))
        if (members and yellow_texts)
        else 0
    )

    if has_anchor and has_hl:
        return (4, matched_members, len(yellow_texts))
    if has_comment_id and has_hl:
        return (3, matched_members, len(yellow_texts))
    if has_text_id and has_hl:
        return (2, matched_members, len(yellow_texts))
    if has_anchor:
        return (1, 2, 0)
    if members and yellow_texts and matched_members >= max(2, len(members) // 2):
        return (1, 1, matched_members)
    if has_comment_id or has_text_id:
        return (1, 0, 0)
    return None


def _match_group_for_paragraph(
    para: dict[str, Any],
    candidate_groups: list[dict[str, Any]],
) -> tuple[dict[str, Any], tuple[int, int, int]] | None:
    """Return the highest-ranked candidate_groups match for a paragraph, if any."""
    best: tuple[dict[str, Any], tuple[int, int, int]] | None = None
    for grp in candidate_groups:
        rank = _score_group_match(para, grp)
        if rank is not None and (best is None or rank > best[1]):
            best = (grp, rank)
    return best


def extract_candidates(
    docx_path: Path,
    input_meta: dict[str, Any] | None = None,
    case_id_override: str | None = None,
    expected_sha256: str | None = None,
) -> dict[str, Any]:
    if not docx_path.exists():
        raise FileNotFoundError(f"DOCX not found: {docx_path}")

    meta = input_meta or {}
    case_id = (case_id_override or meta.get("case_id") or "").strip().upper() or None
    exp_sha = expected_sha256 or (meta.get("material") or {}).get("sha256")
    candidate_groups: list[dict[str, Any]] = list(meta.get("candidate_groups") or [])

    actual_sha = sha256_file(docx_path)
    sha_match = (actual_sha.lower() == exp_sha.lower()) if exp_sha else None

    with zipfile.ZipFile(docx_path, "r") as zf:
        names = set(zf.namelist())
        if "word/document.xml" not in names:
            raise ValueError(f"Invalid DOCX (missing word/document.xml): {docx_path}")
        doc_bytes = zf.read("word/document.xml")
        comments_map: dict[str, dict[str, Any]] = {}
        if "word/comments.xml" in names:
            comments_map = parse_comments_xml(zf.read("word/comments.xml"))

    root = ET.fromstring(doc_bytes)
    body = root.find(f"{W}body")
    if body is None:
        raise ValueError(f"Invalid DOCX (missing w:body): {docx_path}")

    paragraphs: list[dict[str, Any]] = []
    tables: list[dict[str, Any]] = []
    active_comments: set[str] = set()
    p_idx = 0
    t_idx = 0
    current_heading = ""

    for child in body:
        if child.tag == f"{W}p":
            parsed = parse_paragraph(child, comments_map, active_comments)
            if parsed["text"] or parsed["comments"]:
                if _is_heading(parsed):
                    current_heading = parsed["text"]
                paragraphs.append(
                    {
                        "paragraph_index": p_idx,
                        "section_heading": current_heading,
                        "style": parsed["style"],
                        "text": parsed["text"],
                        "sha256": sha256_text(parsed["text"]),
                        "highlights": parsed["highlights"],
                        "comments": parsed["comments"],
                    }
                )
                p_idx += 1
        elif child.tag == f"{W}tbl":
            rows_data: list[list[dict[str, Any]]] = []
            for tr in child.findall(f"{W}tr"):
                row_cells: list[dict[str, Any]] = []
                for tc in tr.findall(f"{W}tc"):
                    cell_paras: list[str] = []
                    cell_highlights: list[dict[str, Any]] = []
                    cell_comments: list[dict[str, Any]] = []
                    for p_el in tc.findall(f"{W}p"):
                        cp = parse_paragraph(p_el, comments_map, active_comments)
                        if cp["text"]:
                            cell_paras.append(cp["text"])
                        cell_highlights.extend(cp["highlights"])
                        cell_comments.extend(cp["comments"])
                    row_cells.append(
                        {
                            "text": "\n".join(cell_paras).strip(),
                            "highlights": cell_highlights,
                            "comments": cell_comments,
                        }
                    )
                if any(c["text"] for c in row_cells):
                    rows_data.append(row_cells)
            if rows_data:
                tables.append({"table_index": t_idx, "rows": rows_data})
                t_idx += 1

    # Infer case_id prefix if not explicitly provided
    if not case_id:
        all_ids_probe: list[str] = []
        for p in paragraphs:
            all_ids_probe.extend(_extract_ids_from_text(p["text"]))
            for c in p["comments"]:
                all_ids_probe.extend(_extract_ids_from_text(c["text"]))
        for tbl in tables:
            for row in tbl["rows"]:
                for cell in row:
                    all_ids_probe.extend(_extract_ids_from_text(cell["text"]))
        if all_ids_probe:
            case_id = all_ids_probe[0].split("-")[0]

    # Collect author requirements & script candidate table notes
    author_requirements: list[str] = []
    table_notes_by_id: dict[str, list[str]] = {}
    table_fallback_candidates: dict[str, dict[str, Any]] = {}

    for tbl in tables:
        tbl_flat = " ".join(c["text"] for r in tbl["rows"] for c in r)
        if any(k in tbl_flat.lower() for k in REQ_KEYWORDS):
            author_requirements.append(
                "\n".join(" | ".join(c["text"] for c in r) for r in tbl["rows"])
            )
        for r_i, row in enumerate(tbl["rows"]):
            if not row:
                continue
            m_cell = PURE_CANDIDATE_CELL_RE.match(row[0]["text"])
            if m_cell:
                cid = normalize_candidate_id(m_cell.group("id"))
                if case_id and not cid.startswith(case_id + "-"):
                    continue
                rest = " | ".join(c["text"] for c in row[1:] if c["text"]).strip()
                if rest:
                    table_notes_by_id.setdefault(cid, []).append(rest)
                row_hl = [h for c in row for h in c["highlights"]]
                row_cm = [cm for c in row for cm in c["comments"]]
                if cid not in table_fallback_candidates:
                    table_fallback_candidates[cid] = {
                        "candidate_id": cid,
                        "location": f"table[{tbl['table_index']}].row[{r_i}]",
                        "paragraph_index": None,
                        "section_heading": "",
                        "paragraph_text": rest,
                        "yellow_highlights": [h["text"] for h in row_hl if h["is_yellow"]],
                        "all_highlights": row_hl,
                        "comments": row_cm,
                        "is_grouped": False,
                        "group_info": None,
                        "context_before": [],
                        "context_after": [],
                    }

    # Index candidate_groups by normalized ID
    groups_by_id: dict[str, dict[str, Any]] = {
        normalize_candidate_id(str(g["id"])): g
        for g in candidate_groups
        if g.get("id")
    }

    candidates: dict[str, dict[str, Any]] = {}
    group_match_ranks: dict[str, tuple[int, int, int]] = {}
    unlabeled_yellow_paragraphs: list[dict[str, Any]] = []

    for i, p in enumerate(paragraphs):
        txt = p["text"]
        low = txt.lower()
        if i < 20 and any(k in low for k in REQ_KEYWORDS):
            author_requirements.append(txt)

        yellow_hls = [h for h in p["highlights"] if h["is_yellow"]]
        ctx_before = [
            paragraphs[j]["text"]
            for j in range(max(0, i - 3), i)
            if paragraphs[j]["text"]
        ]
        ctx_after = [
            paragraphs[j]["text"]
            for j in range(i + 1, min(len(paragraphs), i + 4))
            if paragraphs[j]["text"]
        ]

        # 1) Check if paragraph matches a candidate_group from input.json (ranked; weaker later mentions never overwrite)
        matched_grp_pair = _match_group_for_paragraph(p, candidate_groups)
        group_cid: str | None = None
        if matched_grp_pair is not None:
            matched_grp, match_rank = matched_grp_pair
            group_cid = normalize_candidate_id(str(matched_grp["id"]))
            prev_rank = group_match_ranks.get(group_cid)
            if prev_rank is None or match_rank > prev_rank:
                if prev_rank is not None and group_cid in candidates:
                    table_notes_by_id.setdefault(group_cid, []).append(
                        candidates[group_cid]["paragraph_text"]
                    )
                group_match_ranks[group_cid] = match_rank
                members = [str(m).strip() for m in matched_grp.get("members", []) if str(m).strip()]
                grp_yellow = [h["text"] for h in yellow_hls]
                candidates[group_cid] = {
                    "candidate_id": group_cid,
                    "location": f"paragraph[{p['paragraph_index']}]",
                    "paragraph_index": p["paragraph_index"],
                    "section_heading": p["section_heading"],
                    "paragraph_text": txt,
                    "paragraph_sha256": p["sha256"],
                    "yellow_highlights": grp_yellow,
                    "all_highlights": p["highlights"],
                    "comments": p["comments"],
                    "matched_comments_full": [
                        f"#{c['comment_id']} ({c['author'] or 'unknown'}): {c['text']}"
                        for c in p["comments"]
                    ],
                    "table_notes": [],
                    "is_grouped": True,
                    "reference_boundary": str(matched_grp.get("reference_boundary") or ""),
                    "group_info": {
                        "id": group_cid,
                        "scope": matched_grp.get("scope", ""),
                        "paragraph_anchor": matched_grp.get("paragraph_anchor", ""),
                        "members": members,
                        "label_on": matched_grp.get("label_on", ""),
                        "reference_boundary": matched_grp.get("reference_boundary", ""),
                        "consolidated_highlight_count": len(grp_yellow),
                    },
                    "prev_paragraph": ctx_before[-1] if ctx_before else "",
                    "next_paragraph": ctx_after[0] if ctx_after else "",
                    "context_before": ctx_before,
                    "context_after": ctx_after,
                }
            else:
                table_notes_by_id.setdefault(group_cid, []).append(txt)

        # 2) Discover explicit candidate IDs in paragraph text and attached comments
        ids_in_para: list[str] = []
        id_to_comments: dict[str, list[dict[str, Any]]] = {}
        id_to_anchors: dict[str, list[str]] = {}

        for cid in _extract_ids_from_text(txt, case_prefix=case_id):
            if cid not in ids_in_para:
                ids_in_para.append(cid)

        for cm in p["comments"]:
            c_ids = _extract_ids_from_text(cm["text"], case_prefix=case_id)
            for cid in c_ids:
                if cid not in ids_in_para:
                    ids_in_para.append(cid)
                id_to_comments.setdefault(cid, []).append(cm)
                if cm.get("anchored_text"):
                    id_to_anchors.setdefault(cid, []).append(cm["anchored_text"])

        # Remove group_cid from per-ID loop if already registered as a group
        non_group_ids = [cid for cid in ids_in_para if cid != group_cid]

        # Adjacent selections can be one continuous yellow run. Split only if
        # distinct numbered Word ranges partition it exactly, with no guesswork.
        if not group_cid and len(non_group_ids) > 1:
            pieces = []
            for h in yellow_hls:
                parts = sorted(
                    (start, end, cid) for cid in non_group_ids
                    for cm in id_to_comments.get(cid, []) if cm["span"]
                    for start, end in [cm["span"]]
                    if start < h["end"] and h["start"] < end
                )
                if (len(parts) >= 2 and len({pid for _, _, pid in parts}) == len(parts)
                        and parts[0][0] == h["start"] and parts[-1][1] == h["end"]
                        and all(left[1] == right[0] for left, right in zip(parts, parts[1:]))):
                    pieces.extend(dict(h, start=lo, end=hi, text=txt[lo:hi]) for lo, hi, _ in parts)
                else:
                    pieces.append(h)
            yellow_hls = pieces

        if non_group_ids:
            for cid in non_group_ids:
                ranges = [cm["span"] for cm in id_to_comments.get(cid, []) if cm["span"]]
                positioned = [
                    h for h in yellow_hls
                    if any(start < h["end"] and h["start"] < end for start, end in ranges)
                ]
                # Associate highlights: if only 1 candidate in paragraph, all yellow highlights belong to it;
                # if multiple, match by comment anchor or proximity in text.
                if len(non_group_ids) == 1 and group_cid is None:
                    cid_yellow = [h["text"] for h in yellow_hls]
                    cid_comments = p["comments"]
                elif positioned:
                    # The same wording may occur twice; only its own Word range identifies it.
                    cid_yellow = [h["text"] for h in positioned]
                    cid_comments = id_to_comments[cid]
                else:
                    anchors = id_to_anchors.get(cid, [])
                    cid_comments = id_to_comments.get(cid, [])
                    matched_hl: list[str] = []
                    for h in yellow_hls:
                        if any(
                            h["text"] in a or a in h["text"] for a in anchors if a
                        ):
                            matched_hl.append(h["text"])
                    if not matched_hl:
                        # Fallback: find highlight closest to inline cid occurrence
                        m_pos = re.search(re.escape(cid), txt)
                        if m_pos and yellow_hls:
                            pos = m_pos.start()
                            closest = min(
                                yellow_hls,
                                key=lambda h: min(abs(h["start"] - pos), abs(h["end"] - pos)),
                            )
                            matched_hl.append(closest["text"])
                        elif anchors:
                            matched_hl.extend(anchors)
                    cid_yellow = matched_hl

                score_new = (
                    (3 if cid_yellow else 0)
                    + (2 if cid_comments else 0)
                    + (1 if len(txt) > 30 else 0)
                )
                existing = candidates.get(cid)
                if existing is not None:
                    if existing.get("is_grouped"):
                        continue
                    score_old = (
                        (3 if existing["yellow_highlights"] else 0)
                        + (2 if existing["comments"] else 0)
                        + (1 if len(existing["paragraph_text"]) > 30 else 0)
                    )
                    if score_new <= score_old:
                        table_notes_by_id.setdefault(cid, []).append(txt)
                        continue
                    else:
                        table_notes_by_id.setdefault(cid, []).append(existing["paragraph_text"])

                is_grp = cid in groups_by_id
                grp_meta = groups_by_id.get(cid)
                candidates[cid] = {
                    "candidate_id": cid,
                    "location": f"paragraph[{p['paragraph_index']}]",
                    "paragraph_index": p["paragraph_index"],
                    "section_heading": p["section_heading"],
                    "paragraph_text": txt,
                    "paragraph_sha256": p["sha256"],
                    "yellow_highlights": cid_yellow,
                    "highlight_spans": [[h["start"], h["end"]] for h in positioned],
                    "all_highlights": p["highlights"],
                    "comments": cid_comments,
                    "matched_comments_full": [
                        f"#{c['comment_id']} ({c['author'] or 'unknown'}): {c['text']}"
                        for c in cid_comments
                    ],
                    "table_notes": [],
                    "is_grouped": is_grp,
                    "reference_boundary": str((grp_meta or {}).get("reference_boundary") or ""),
                    "group_info": (
                        {
                            "id": cid,
                            "scope": grp_meta.get("scope", ""),
                            "paragraph_anchor": grp_meta.get("paragraph_anchor", ""),
                            "members": list(grp_meta.get("members", [])),
                            "label_on": grp_meta.get("label_on", ""),
                            "reference_boundary": grp_meta.get("reference_boundary", ""),
                            "consolidated_highlight_count": len(cid_yellow),
                        }
                        if grp_meta
                        else None
                    ),
                    "prev_paragraph": ctx_before[-1] if ctx_before else "",
                    "next_paragraph": ctx_after[0] if ctx_after else "",
                    "context_before": ctx_before,
                    "context_after": ctx_after,
                }
        elif yellow_hls and group_cid is None:
            unlabeled_yellow_paragraphs.append(
                {
                    "paragraph_index": p["paragraph_index"],
                    "section_heading": p["section_heading"],
                    "text": txt,
                    "yellow_highlights": [h["text"] for h in yellow_hls],
                    "comments": p["comments"],
                }
            )

    # Fallback: add any candidate IDs that only appeared in tables
    for cid, fb in table_fallback_candidates.items():
        if cid not in candidates:
            candidates[cid] = {
                **fb,
                "paragraph_sha256": sha256_text(fb["paragraph_text"]),
                "matched_comments_full": [
                    f"#{c['comment_id']} ({c['author'] or 'unknown'}): {c['text']}"
                    for c in fb.get("comments", [])
                ],
                "reference_boundary": str((groups_by_id.get(cid) or {}).get("reference_boundary") or ""),
                "prev_paragraph": "",
                "next_paragraph": "",
                "table_notes": [],
            }

    # Attach table notes to candidates
    for cid, notes in table_notes_by_id.items():
        if cid in candidates:
            candidates[cid]["table_notes"] = notes

    ordered_ids = sorted(candidates.keys(), key=candidate_sort_key)
    ordered_candidates = [candidates[cid] for cid in ordered_ids]
    for candidate in ordered_candidates:
        index = candidate["paragraph_index"]
        if index is None:
            continue
        # Keep separately anchored editorial comments after ranking the ID matches.
        matched = candidate["comments"]
        comments = [
            cm for cm in paragraphs[index]["comments"]
            if cm in matched or not _extract_ids_from_text(cm["text"], case_prefix=case_id)
        ]
        candidate["comments"] = comments
        candidate["matched_comments_full"] = [
            f"#{cm['comment_id']} ({cm['author'] or 'unknown'}): {cm['text']}" for cm in comments
        ]

    # Build top-of-document author lock & scope summary
    dedup_reqs: list[str] = []
    for req in author_requirements:
        r_clean = req.strip()
        if r_clean and r_clean not in dedup_reqs:
            dedup_reqs.append(r_clean)
    author_lock_summary = " ; ".join(dedup_reqs) if dedup_reqs else ""

    lang = detect_language(
        [c["paragraph_text"] for c in ordered_candidates] or [p["text"] for p in paragraphs]
    )

    return {
        "case_id": case_id or "UNKNOWN",
        "difficulty": meta.get("difficulty", ""),
        "case_revision": meta.get("case_revision", ""),
        "source_docx": str(docx_path),
        "sha256": actual_sha,
        "expected_sha256": exp_sha,
        "sha256_match": sha_match,
        "language": lang,
        "candidate_ids": ordered_ids,
        "candidate_groups": [
            {
                "id": normalize_candidate_id(str(g["id"])),
                "scope": g.get("scope", ""),
                "paragraph_anchor": g.get("paragraph_anchor", ""),
                "members": list(g.get("members", [])),
                "reference_boundary": g.get("reference_boundary", ""),
            }
            for g in candidate_groups
            if g.get("id")
        ],
        "author_requirements": dedup_reqs,
        "author_lock_summary": author_lock_summary,
        "body_paragraphs": [
            {
                "index": p["paragraph_index"],
                "section_heading": p["section_heading"],
                "text": p["text"],
            }
            for p in paragraphs
        ],
        "candidates": ordered_candidates,
        "unlabeled_yellow_paragraphs": unlabeled_yellow_paragraphs,
        "tables_count": len(tables),
        "tables": tables,
        "stats": {
            "total_body_paragraphs": len(paragraphs),
            "candidate_count": len(ordered_candidates),
            "grouped_candidate_count": sum(1 for c in ordered_candidates if c["is_grouped"]),
            "unlabeled_yellow_paragraph_count": len(unlabeled_yellow_paragraphs),
            "total_comments_in_xml": len(comments_map),
            "candidates_with_highlights": sum(1 for c in ordered_candidates if c["yellow_highlights"]),
            "candidates_with_comments": sum(1 for c in ordered_candidates if c["comments"]),
        },
    }


def render_summary(data: dict[str, Any]) -> str:
    lines: list[str] = [
        f"CASE_ID: {data['case_id']} (difficulty={data.get('difficulty') or 'N/A'})",
        f"SOURCE: {data['source_docx']}",
        f"SHA256: {data['sha256']} (match={data['sha256_match']})",
        f"LANGUAGE: {data['language']} | CANDIDATES ({len(data['candidate_ids'])}): {', '.join(data['candidate_ids'])}",
        f"STATS: body_paragraphs={data['stats']['total_body_paragraphs']}, "
        f"grouped={data['stats']['grouped_candidate_count']}, "
        f"tables={data['tables_count']}, comments_xml={data['stats']['total_comments_in_xml']}, "
        f"unlabeled_yellow_paras={data['stats']['unlabeled_yellow_paragraph_count']}",
        "",
    ]
    if data.get("author_lock_summary"):
        lines.append("=== AUTHOR LOCK & EDITORIAL SCOPE SUMMARY (TOP-OF-DOC) ===")
        lines.append(data["author_lock_summary"])
        lines.append("")

    if data["candidate_groups"]:
        lines.append("=== CANDIDATE GROUPS (MUST OUTPUT ONCE PER GROUP ID) ===")
        for g in data["candidate_groups"]:
            lines.append(
                f"  - {g['id']}: members={g['members']} | scope={g['scope']}"
            )
            if g.get("reference_boundary"):
                lines.append(f"    reference_boundary: {g['reference_boundary']}")
        lines.append("")

    if data["author_requirements"]:
        lines.append("=== AUTHOR / EDITORIAL REQUIREMENTS & LOCKS (FULL) ===")
        for idx, req in enumerate(data["author_requirements"], 1):
            lines.append(f"[Req {idx}] {req}")
        lines.append("")

    lines.append("=== CANDIDATES FOR CONTEXT JUDGMENT (DO NOT REWRITE, DO NOT EXPAND SCOPE) ===")
    for c in data["candidates"]:
        grp_tag = " [GROUPED]" if c["is_grouped"] else ""
        sec_tag = f" | Section: {c['section_heading']}" if c["section_heading"] else ""
        lines.append(f"--- {c['candidate_id']} ({c['location']}{sec_tag}){grp_tag} ---")
        prev_p = c.get("prev_paragraph") or (c["context_before"][-1] if c.get("context_before") else "")
        next_p = c.get("next_paragraph") or (c["context_after"][0] if c.get("context_after") else "")
        if prev_p:
            lines.append(f"  [Prev Paragraph] {prev_p}")
        lines.append(f"  [Target Paragraph] {c['paragraph_text']}")
        if next_p:
            lines.append(f"  [Next Paragraph] {next_p}")
        if c["yellow_highlights"]:
            lines.append(f"  [Yellow Highlights] {' || '.join(c['yellow_highlights'])}")
        if c.get("highlight_spans"):
            lines.append(f"  [Target spans] {c['highlight_spans']}")
        if c["is_grouped"] and c["group_info"]:
            gi = c["group_info"]
            lines.append(
                f"  [Group Rule] scope={gi['scope']} | members={gi['members']}"
            )
        ref_b = c.get("reference_boundary") or ((c.get("group_info") or {}).get("reference_boundary") or "")
        if ref_b:
            lines.append(f"  [REFERENCE_BOUNDARY (DO NOT MISCLASSIFY)] {ref_b}")
        if c["comments"]:
            for cm in c["comments"]:
                anchor = f" (on: {cm['anchored_text']})" if cm["anchored_text"] else ""
                if cm.get("span"):
                    anchor += f" {cm['span']}"
                elif not cm["anchored_text"]:
                    anchor += " (no selected text)"
                lines.append(f"  [Word Comment #{cm['comment_id']} {cm['author']}]{anchor}: {cm['text']}")
        if c["table_notes"]:
            lines.append(f"  [Table Notes] {' ; '.join(c['table_notes'])}")
        lines.append("")

    if data["unlabeled_yellow_paragraphs"]:
        lines.append("=== WARNING: UNLABELED YELLOW HIGHLIGHTS (VERIFY AGAINST AUTHOR SCOPE) ===")
        for u in data["unlabeled_yellow_paragraphs"]:
            lines.append(
                f"  paragraph[{u['paragraph_index']}]: highlights={u['yellow_highlights']} | text={u['text'][:160]}"
            )
        lines.append("")

    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Extract W03 DOCX candidates, yellow highlights, comments, and candidate_groups."
    )
    parser.add_argument("--input-json", default=None, help="Path to case input.json")
    parser.add_argument("--docx", default=None, help="Path to input .docx (overrides input.json material.path)")
    parser.add_argument("--case-id", default=None, help="Optional case_id override (e.g. C01)")
    parser.add_argument("--expected-sha256", default=None, help="Optional expected SHA-256 override")
    parser.add_argument("--out", required=True, help="Output JSON path (e.g. /app/work/candidates_extracted.json)")
    parser.add_argument("--summary-out", default=None, help="Optional compact text summary path")
    args = parser.parse_args()

    input_meta: dict[str, Any] = {}
    docx_path: Path | None = Path(args.docx) if args.docx else None

    if args.input_json:
        in_path = Path(args.input_json)
        input_meta = json.loads(in_path.read_text(encoding="utf-8"))
        if docx_path is None:
            rel_mat = (input_meta.get("material") or {}).get("path")
            if not rel_mat:
                raise ValueError("Neither --docx nor input.json material.path was provided.")
            docx_path = (in_path.parent / rel_mat).resolve()

    if docx_path is None:
        raise ValueError("Must provide either --docx or --input-json.")

    data = extract_candidates(
        docx_path=docx_path,
        input_meta=input_meta,
        case_id_override=args.case_id,
        expected_sha256=args.expected_sha256,
    )

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf-8",
    )

    summary = render_summary(data)
    if args.summary_out:
        s_path = Path(args.summary_out)
        s_path.parent.mkdir(parents=True, exist_ok=True)
        s_path.write_text(summary, encoding="utf-8")
    else:
        print(summary)

    print(
        f"[extract_candidates] OK: case={data['case_id']}, "
        f"{len(data['candidate_ids'])} candidates extracted -> {out_path}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
