# Bohr W03: Scientific Writing Context Judgment — AI Features vs Editorial Issues (`ai-53cb5f80`)

Pure Python stdlib (`zipfile` + `xml.etree.ElementTree`, zero `python-docx`/`cv2`) closed-loop skill for parsing `.docx` manuscripts with `candidate_groups`, enforcing strict binary editorial verdicts (`应修改` / `应保留`), preventing candidate-scope expansion or unsolicited rewrites, and delivering contract-validated outputs.

## Layout
- [`skill/`](skill/) — Submission-ready pure UTF-8 text Skill package (`SKILL.md`, `SUBMISSION.md`, `GITHUB_URL.txt`, `references/CONTEXT_JUDGMENT_RUBRIC.md`, `scripts/*.py`)
- [`tests/test_w03.py`](tests/test_w03.py) — 10-test stdlib `.docx` + `candidate_groups` regression suite
- [`tools/pack_check.py`](tools/pack_check.py) — Pure-text & AST stdlib preflight verifier
