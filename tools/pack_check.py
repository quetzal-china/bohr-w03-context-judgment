#!/usr/bin/env python3
"""Harbor packaging & compliance checker for W03 skill/ directory."""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ALLOWED_EXTS = {
    ".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".csv",
    ".tex", ".py", ".sh", ".js", ".html", ".css", ".svg",
}
FORBIDDEN_IMPORTS = {
    "docx", "cv2", "PIL", "numpy", "pandas", "scipy", "lxml", "yaml", "requests",
}
SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"(?i)(api_key|secret_key|password|access_token)\s*[:=]\s*['\"][^'\"]{8,}['\"]"),
]
MAX_FILES = 50
MAX_FILE_BYTES = 500 * 1024
MAX_TOTAL_BYTES = 2 * 1024 * 1024
MAX_SKILL_MD_LINES = 200


def check_skill_pack(skill_dir: Path) -> list[str]:
    errors: list[str] = []
    if not skill_dir.is_dir():
        return [f"skill_dir does not exist: {skill_dir}"]

    # Required root files
    for req in ("SKILL.md", "SUBMISSION.md", "GITHUB_URL.txt"):
        if not (skill_dir / req).is_file():
            errors.append(f"Missing required root file: {req}")

    # Check SKILL.md frontmatter & length
    skill_md = skill_dir / "SKILL.md"
    if skill_md.is_file():
        content = skill_md.read_text(encoding="utf-8")
        lines = content.splitlines()
        if len(lines) > MAX_SKILL_MD_LINES:
            errors.append(f"SKILL.md exceeds {MAX_SKILL_MD_LINES} lines ({len(lines)} lines)")
        if not content.startswith("---\n"):
            errors.append("SKILL.md missing opening YAML frontmatter '---'")
        else:
            end_idx = content.find("\n---\n", 4)
            if end_idx == -1:
                errors.append("SKILL.md missing closing YAML frontmatter '---'")
            else:
                fm = content[4:end_idx]
                if not re.search(r"^name:\s*\S+", fm, re.MULTILINE):
                    errors.append("SKILL.md frontmatter missing 'name'")
                if not re.search(r"^description:\s*\S+", fm, re.MULTILINE):
                    errors.append("SKILL.md frontmatter missing 'description'")

    # Check SUBMISSION.md sections
    sub_md = skill_dir / "SUBMISSION.md"
    if sub_md.is_file():
        sub_txt = sub_md.read_text(encoding="utf-8")
        for sec in ("好任务", "好作品", "好效果"):
            if sec not in sub_txt:
                errors.append(f"SUBMISSION.md missing required section: {sec}")

    # Check GITHUB_URL.txt
    gh_txt = skill_dir / "GITHUB_URL.txt"
    if gh_txt.is_file():
        raw_gh = gh_txt.read_text(encoding="utf-8").strip()
        first_line = raw_gh.splitlines()[0].strip() if raw_gh else ""
        if not first_line.startswith("https://github.com/"):
            errors.append(f"GITHUB_URL.txt line 1 must be a GitHub HTTPS URL, got: {first_line!r}")

    # Walk all entries
    files: list[Path] = []
    total_bytes = 0
    for p in sorted(skill_dir.rglob("*")):
        rel = p.relative_to(skill_dir)
        if "__pycache__" in p.parts or p.suffix.lower() == ".pyc":
            errors.append(f"Forbidden bytecode/pycache entry: {rel}")
            continue
        if p.is_symlink():
            errors.append(f"Forbidden symlink: {rel}")
            continue
        if p.is_dir():
            continue

        files.append(p)
        sz = p.stat().st_size
        total_bytes += sz
        if sz > MAX_FILE_BYTES:
            errors.append(f"File exceeds 500 KB: {rel} ({sz} bytes)")

        if p.name != "LICENSE" and p.suffix.lower() not in ALLOWED_EXTS:
            errors.append(f"Forbidden file extension: {rel} ({p.suffix})")

        # UTF-8 & secrets check
        try:
            text = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            errors.append(f"Non-UTF-8 file: {rel}")
            continue

        for pat in SECRET_PATTERNS:
            if pat.search(text):
                errors.append(f"Potential secret detected in {rel}: {pat.pattern}")

        # Pure stdlib check for .py scripts
        if p.suffix == ".py":
            try:
                tree = ast.parse(text, filename=str(rel))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            top = alias.name.split(".")[0]
                            if top in FORBIDDEN_IMPORTS:
                                errors.append(f"Forbidden external import '{top}' in {rel}")
                    elif isinstance(node, ast.ImportFrom) and node.module:
                        top = node.module.split(".")[0]
                        if top in FORBIDDEN_IMPORTS:
                            errors.append(f"Forbidden external import '{top}' in {rel}")
            except SyntaxError as exc:
                errors.append(f"SyntaxError in {rel}: {exc}")

    if len(files) > MAX_FILES:
        errors.append(f"Too many files in skill/: {len(files)} > {MAX_FILES}")
    if total_bytes > MAX_TOTAL_BYTES:
        errors.append(f"Total size exceeds 2 MB: {total_bytes} bytes")

    return errors


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    skill_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "skill"
    errors = check_skill_pack(skill_dir)
    if errors:
        print(f"[pack_check] FAIL ({len(errors)} issue(s)):", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1
    file_count = sum(1 for p in skill_dir.rglob("*") if p.is_file())
    total_kb = sum(p.stat().st_size for p in skill_dir.rglob("*") if p.is_file()) / 1024
    print(f"[pack_check] PASS: {skill_dir} ({file_count} files, {total_kb:.1f} KB, pure stdlib, UTF-8 clean)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
