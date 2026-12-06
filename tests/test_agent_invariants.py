#!/usr/bin/env python3
"""Unit tests (positive + negative) for ai-memory agent-facing invariants."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import lint_agent_invariants as lai


class AiMemoryInvariantTests(unittest.TestCase):
    def test_live_repo_passes(self):
        self.assertEqual(lai.run_all(ROOT), 0)

    def test_negative_claude_drift_detected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "CLAUDE.md").write_text("# Duplicate rules\n", encoding="utf-8")
            self.assertTrue(lai.check_claude_pointer(root))

    def test_negative_unsafe_lazy_static_env_and_js_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "Cargo.toml").write_text('[workspace.lints.rust]\nunsafe_code = "forbid"\n', encoding="utf-8")
            (root / "package.json").write_text("{}", encoding="utf-8")
            llm_src = root / "crates" / "ai-memory-llm" / "src"
            llm_src.mkdir(parents=True)
            (llm_src / "bad.rs").write_text(
                'lazy_static! {}\nfn x() { let _ = std::env::var("KEY"); unsafe { } }\n',
                encoding="utf-8",
            )
            probs = lai.check_rust_invariants(root)
            self.assertTrue(any("unsafe" in p for p in probs))
            self.assertTrue(any("lazy_static" in p for p in probs))
            self.assertTrue(any("std::env::var" in p for p in probs))
            self.assertTrue(any("package.json" in p for p in probs))

    def test_negative_broken_agents_link_detected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "AGENTS.md").write_text(
                "<!-- ai-memory:start -->\n<!-- ai-memory:end -->\nSee [gone](docs/nope.md)\n",
                encoding="utf-8",
            )
            probs = lai.check_agents_doc(root)
            self.assertTrue(any("docs/nope.md" in p for p in probs))

    def test_negative_stray_scratch_artifact_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / ".git-baseline-main.rs").write_text("//", encoding="utf-8")
            (root / ".verification-tmp").mkdir()
            self.assertEqual(len(lai.check_no_stray_scratch_files(root)), 2)


if __name__ == "__main__":
    unittest.main()
