from __future__ import annotations

import json
import re
import subprocess


def _extract_json(text: str) -> dict:
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return {}
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return {}


def ai_narrative(data: dict, timeout: int = 180) -> dict:
    findings = [
        {
            "id": f["id"],
            "title": f["title"],
            "severity": f["severity"],
            "category": f["category"],
            "evidence": f["evidence"],
        }
        for f in data.get("findings", [])
    ]
    context = {
        "target": data.get("target"),
        "status": data.get("status"),
        "summary": data.get("summary"),
        "findings": findings,
        "positives": data.get("positives", [])[:15],
    }
    prompt = (
        "Anda adalah konsultan keamanan informasi. Berdasarkan data audit pasif berikut, tulis dalam Bahasa Indonesia "
        "yang formal dan profesional. Kembalikan HANYA objek JSON valid tanpa teks lain, dengan skema: "
        '{"executive_summary": "2-3 paragraf ringkas", '
        '"key_risks": ["risiko utama 1", "..."], '
        '"recommendations": ["tindakan berprioritas 1", "..."]}. '
        "Jangan mengarang temuan di luar data. Data audit:\n"
        + json.dumps(context, ensure_ascii=False)
    )
    try:
        proc = subprocess.run(
            ["cmd", "-p", prompt],
            capture_output=True,
            text=True,
            timeout=timeout,
            stdin=subprocess.DEVNULL,
            check=False,
        )
        if proc.returncode != 0:
            return {"error": f"cmd exit {proc.returncode}: {proc.stderr.strip()[:200]}"}
        return _extract_json(proc.stdout)
    except FileNotFoundError:
        return {"error": "Perintah 'cmd' tidak ditemukan di PATH."}
    except subprocess.TimeoutExpired:
        return {"error": f"Timeout AI setelah {timeout} detik."}
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}
