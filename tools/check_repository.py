"""Offline syntax and source-hygiene checks; never print matched secret values."""

import ast
import json
from pathlib import Path
import re
import subprocess
import sys


PRIVATE_KEY = re.compile(
    rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----\s+[A-Za-z0-9+/=\r\n]{64,}"
)
TOKEN = re.compile(
    rb"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{50,}|AKIA[A-Z0-9]{16})\b"
)


def problems(path: str, content: bytes) -> list[str]:
    """Return categories only, so CI cannot leak the offending content."""
    p = Path(path)
    issues = []
    if (
        p.suffix.lower() in {".key", ".pem", ".p12", ".pfx", ".zip"}
        or p.name in {"activation.json", "secrets.json"}
        or (p.name.startswith(".env") and p.name != ".env.example")
        or {"secrets", "__pycache__", ".venv", "dist", "build"}.intersection(p.parts)
    ):
        issues.append("local secret/configuration or generated artifact")
    if PRIVATE_KEY.search(content) or TOKEN.search(content):
        issues.append("possible credential material")
    try:
        if p.suffix == ".py":
            ast.parse(content, filename=path)
        elif p.suffix == ".json":
            json.loads(content)
    except (SyntaxError, ValueError, UnicodeError):
        issues.append("invalid Python or JSON syntax")
    return issues


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
    paths = [name.decode() for name in tracked.split(b"\0") if name]
    failures = []
    for name in paths:
        p = root / name
        if p.is_symlink():
            failures.append((name, "symlink is outside the source-only check"))
            continue
        for issue in problems(name, p.read_bytes()):
            failures.append((name, issue))
    for name, issue in failures:
        print(f"{name}: {issue}")
    print(f"Checked {len(paths)} tracked files; {len(failures)} issue(s).")
    return bool(failures)


if __name__ == "__main__":
    sys.exit(main())
