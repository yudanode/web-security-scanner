from __future__ import annotations

import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from webaudit import build_report, run_audit  # noqa: E402
from webaudit.netguard import (  # noqa: E402
    TargetRejectedError,
    effective_port,
    resolve_target,
    validate_url,
)

DEFAULT_TIMEOUT = 15.0


def validate_target(url: str) -> str:
    """Validasi URL dan resolusi alamat di batas backend, sebelum audit dijadwalkan."""
    cleaned = (url or "").strip()
    parsed = validate_url(cleaned)
    resolve_target(parsed.hostname, effective_port(parsed))
    return cleaned


__all__ = [
    "build_report",
    "run_audit",
    "TargetRejectedError",
    "validate_target",
    "DEFAULT_TIMEOUT",
]
