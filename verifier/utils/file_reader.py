"""File reading utilities for SFC, PFL, and JSON schema/rule files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def read_text_lines(file_path: Path) -> list[str]:
    """Read non-empty text lines from a file."""
    if not file_path.exists() or not file_path.is_file():
        raise FileNotFoundError(f"File not found: {file_path}")
    return [ln for ln in file_path.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]


def load_json_file(file_path: Path) -> dict[str, Any]:
    """Load a JSON file from disk."""
    if not file_path.exists():
        raise FileNotFoundError(f"JSON file not found: {file_path}")
    return json.loads(file_path.read_text(encoding="utf-8"))
