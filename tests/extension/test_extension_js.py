"""Run the Node.js extension behavior test suite from pytest."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def test_extension_javascript_behavior() -> None:
    node = shutil.which("node")
    assert node, "Node.js is required for extension behavior tests"
    test_file = Path(__file__).with_name("extension.test.mjs")
    result = subprocess.run(  # noqa: S603 - fixed test file, no untrusted input
        [node, "--test", str(test_file)],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
