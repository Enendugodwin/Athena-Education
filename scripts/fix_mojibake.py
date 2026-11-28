"""Repair UTF-8 text that was decoded as CP1252 and re-saved (mojibake).

The failure mode: a file containing '—' (U+2014) was read as CP1252, producing
'—', then written back as UTF-8. Each pattern below is the CP1252 reading of a
UTF-8 sequence, mapped back to the character it was meant to be.
"""

from __future__ import annotations

import sys
from pathlib import Path

# mojibake -> intended character
REPAIRS = {
    "—": "—",   # em dash
    "–": "–",   # en dash
    "’": "’",   # right single quote
    "‘": "‘",   # left single quote
    "“": "“",   # left double quote
    "·": "·",    # middle dot
    " ": " ",
    "…": "…",
}

ROOT = Path("C:/Users/user/Athena")
SKIP = {"node_modules", ".next", ".venv", ".git", "var", "test-results", "__pycache__"}
SUFFIXES = {".py", ".ts", ".tsx", ".md", ".json", ".css", ".yml", ".yaml", ".toml",
            ".mjs", ".js", ".ps1", ".sql", ".txt", ".mako", ".ini"}


def main() -> int:
    fixed_files = 0
    total = 0
    for path in ROOT.rglob("*"):
        if not path.is_file() or path.suffix not in SUFFIXES:
            continue
        if any(part in SKIP for part in path.parts):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        replaced = text
        for bad, good in REPAIRS.items():
            if bad in replaced:
                count = replaced.count(bad)
                replaced = replaced.replace(bad, good)
                total += count
        if replaced != text:
            path.write_text(replaced, encoding="utf-8", newline="\n")
            fixed_files += 1
            print(f"  {path.relative_to(ROOT)}")
    print(f"repaired {total} occurrence(s) in {fixed_files} file(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
