"""Runs the script of the page in node, with a stand-in for the browser: what the page shows, without a window."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from mateen.app import page

NODE = shutil.which("node")
only_with_node = pytest.mark.skipif(not NODE, reason="node is not installed")


def windowed(folder: Path, script: str):
    """script runs after the page's own, with S (the state) set, and what it returns comes back."""
    (folder / "page.html").write_text(page(), encoding="utf-8")
    (folder / "tail.js").write_text(script, encoding="utf-8")
    done = subprocess.run([NODE, str(Path(__file__).parent / "window.js"), str(folder / "page.html"), str(folder / "tail.js")], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)
