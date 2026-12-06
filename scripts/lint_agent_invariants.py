#!/usr/bin/env python3
"""Enforce ai-memory AGENTS.md invariants as fast deterministic checks."""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

UNSAFE_BLOCK_RE = re.compile(r"\bunsafe\s*(?:\{|fn\b|impl\b|trait\b)")
LAZY_STATIC_RE = re.compile(r"\blazy_static!\s*[\(\{]")
ENV_VAR_RE = re.compile(r"\bstd::env::(?:var|var_os)\s*\(")
REPO_SIG_RE = re.compile(r"\.signature\s*\(\s*\)")
GIT_COMMIT_RE = re.compile(r'Command::new\(\s*"git"\s*\).*?\.arg\(\s*"commit"\s*\)', re.DOTALL)
MD_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


def check_claude_pointer(root: Path) -> list[str]:
    claude = root / "CLAUDE.md"
    if not claude.is_file():
        return ["missing CLAUDE.md"]
    first_line = claude.read_text(encoding="utf-8", errors="replace").splitlines()[0].strip()
    if first_line != "@AGENTS.md":
        return [f"CLAUDE.md first line must be '@AGENTS.md', got {first_line!r}"]
    return []


def check_rust_invariants(root: Path) -> list[str]:
    problems: list[str] = []
    cargo = root / "Cargo.toml"
    if not cargo.is_file() or 'unsafe_code = "forbid"' not in cargo.read_text(encoding="utf-8"):
        problems.append('Cargo.toml missing workspace lint `unsafe_code = "forbid"`')

    crates = root / "crates"
    if crates.is_dir():
        for rs in sorted(crates.rglob("*.rs")):
            if "target" in rs.parts:
                continue
            rel = str(rs.relative_to(root)).replace("\\", "/")
            txt = rs.read_text(encoding="utf-8", errors="replace")
            if UNSAFE_BLOCK_RE.search(txt):
                problems.append(f"forbidden `unsafe` found in {rel}")
            if LAZY_STATIC_RE.search(txt):
                problems.append(f"forbidden `lazy_static!` found in {rel}")
            if rel.startswith("crates/ai-memory-llm/src/") and ENV_VAR_RE.search(txt):
                # Production code in ai-memory-llm must consume typed ProviderAuth, not read env directly
                code_only = txt.split("#[cfg(test)]")[0]
                if ENV_VAR_RE.search(code_only):
                    problems.append(f"direct std::env::var in {rel} (must use ProviderAuth)")
            if ("/tests/" in rel or "#[cfg(test)]" in txt) and REPO_SIG_RE.search(txt):
                # Allow documentation/comments, flag actual calls outside comments
                for i, line in enumerate(txt.splitlines(), 1):
                    if not line.lstrip().startswith("//") and REPO_SIG_RE.search(line):
                        problems.append(f"test fixture calls repo.signature() at {rel}:{i} (use fixed Signature::now)")

    # Core stays Rust-only: no package.json inside root or crates/
    if (root / "package.json").exists():
        problems.append("root package.json forbidden (core stays Rust-only)")
    if crates.is_dir():
        for pj in crates.rglob("package.json"):
            problems.append(f"forbidden package.json inside core crates: {pj.relative_to(root)}")
    return problems


def check_agents_doc(root: Path) -> list[str]:
    problems: list[str] = []
    agents = root / "AGENTS.md"
    if not agents.is_file():
        return ["missing AGENTS.md"]
    txt = agents.read_text(encoding="utf-8", errors="replace")
    if "<!-- ai-memory:start -->" not in txt or "<!-- ai-memory:end -->" not in txt:
        problems.append("AGENTS.md missing ai-memory managed markers")
    in_fence = False
    for line in txt.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        for m in MD_LINK_RE.finditer(line):
            target = m.group(1).strip().split("#")[0].split("?")[0]
            if not target or target.startswith(("http://", "https://", "mailto:")):
                continue
            if not (root / target).exists():
                problems.append(f"broken relative link in AGENTS.md: {target}")
    return problems


def check_no_stray_scratch_files(root: Path) -> list[str]:
    problems: list[str] = []
    for entry in sorted(root.iterdir()):
        if entry.name.startswith((".git-baseline", ".verification-tmp")) or entry.name.endswith(".tmp"):
            problems.append(f"stray scratch artifact in repo root: {entry.name}")
    return problems


def run_all(root: Path) -> int:
    problems: list[str] = []
    problems.extend(check_claude_pointer(root))
    problems.extend(check_rust_invariants(root))
    problems.extend(check_agents_doc(root))
    problems.extend(check_no_stray_scratch_files(root))
    if problems:
        for p in problems:
            print(f"FAIL: {p}", file=sys.stderr)
        return 1
    print("OK: CLAUDE.md pointer, unsafe/lazy_static/ProviderAuth/Rust-only/AGENTS links verified")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    sys.exit(run_all(args.root.resolve()))


if __name__ == "__main__":
    main()
