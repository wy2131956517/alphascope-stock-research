"""Atomic, NaN-safe JSON writing utilities resilient to concurrent readers/writers on Windows."""

from __future__ import annotations

import json
import math
import os
import threading
from pathlib import Path
from typing import Any, Optional


def sanitize_json_value(obj: Any) -> Any:
    """Recursively convert NaN/Inf floats to None so serialized JSON is always strictly RFC-8259 valid."""
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {str(k): sanitize_json_value(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize_json_value(v) for v in obj]
    return obj


def atomic_write_json(
    path: Path,
    payload: Any,
    *,
    compact: bool = False,
    indent: Optional[int] = 2,
    skip_if_unchanged: bool = False,
) -> bool:
    """Atomically write JSON using a PID+thread-unique temp file and ``os.replace``.

    Returns True if the file was written, False if skipped because content was byte-identical.
    """
    path = Path(path)
    clean = sanitize_json_value(payload)
    if compact:
        text = json.dumps(clean, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    else:
        text = json.dumps(clean, ensure_ascii=False, indent=indent, allow_nan=False)

    if skip_if_unchanged and path.exists():
        try:
            if path.read_text(encoding="utf-8") == text:
                return False
        except OSError:
            pass

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    return True
