from __future__ import annotations

import shutil

from webaudit.ai import ai_narrative

MAX_SUMMARY_CHARS = 4000
MAX_ITEMS = 10


class AiUnavailableError(RuntimeError):
    """Provider AI tidak tersedia di lingkungan aplikasi."""


def available() -> bool:
    return shutil.which("cmd") is not None


def _text(value: object, limit: int) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    return cleaned[:limit]


def _string_list(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    items = []
    for item in value:
        text = _text(item, 400)
        if text:
            items.append(text)
        if len(items) >= MAX_ITEMS:
            break
    return items


def validate_narrative(raw: object) -> dict | None:
    """Terima hanya narasi sesuai skema; tolak output malformed atau kosong."""
    if not isinstance(raw, dict):
        return None
    summary = _text(raw.get("executive_summary"), MAX_SUMMARY_CHARS)
    risks = _string_list(raw.get("key_risks"))
    recommendations = _string_list(raw.get("recommendations"))
    if not summary and not risks and not recommendations:
        return None
    narrative = {}
    if summary:
        narrative["executive_summary"] = summary
    if risks:
        narrative["key_risks"] = risks
    if recommendations:
        narrative["recommendations"] = recommendations
    return narrative


def narrate(data: dict, timeout: int = 180) -> dict:
    if not available():
        raise AiUnavailableError("Perintah 'cmd' tidak tersedia pada image aplikasi.")
    result = ai_narrative(data, timeout=timeout)
    if result.get("error"):
        return {"error": result["error"]}
    narrative = validate_narrative(result)
    if narrative is None:
        return {"error": "Output AI tidak sesuai skema yang diharapkan."}
    return narrative
