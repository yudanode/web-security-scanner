import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
for path in (ROOT, ROOT / "tools"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

LOCAL_ENV = {
    "WEBAUDIT_ALLOW_LOCALHOST": "1",
    "WEBAUDIT_REQUEST_INTERVAL": "0",
}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    for key, value in LOCAL_ENV.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("AI_TOOLS_DATA_DIR", str(tmp_path / "data"))

    from app import db, main

    db.DATA_DIR = tmp_path / "data"
    db.DB_PATH = db.DATA_DIR / "ai-tools.db"
    db.AUDITS_DIR = db.DATA_DIR / "audits"
    db.REPORTS_DIR = db.DATA_DIR / "reports"

    with TestClient(main.app) as test_client:
        yield test_client


def fake_result():
    return {
        "target": "https://target.example/",
        "final_url": "https://target.example/",
        "status": 200,
        "scanned_at": "2026-12-07T10:00:00+00:00",
        "redirect_chain": [{"url": "https://target.example/", "status": 200, "location": None}],
        "tls": {"host": "target.example", "port": 443, "negotiated": "TLSv1.3", "legacy": {}, "certificate": {}},
        "headers": {"strict-transport-security": ["max-age=31536000"]},
        "cookies": [],
        "forms": [],
        "oauth": [],
        "path_probes": [],
        "findings": [
            {
                "id": "HDR-02",
                "title": "Content-Security-Policy tidak ada",
                "severity": "Medium",
                "category": "Header Keamanan",
                "description": "Tidak ada CSP.",
                "evidence": "Content-Security-Policy: (tidak ada)",
                "impact": "Meningkatkan dampak XSS.",
                "remediation": "Definisikan CSP yang ketat.",
                "references": [],
            }
        ],
        "positives": ["HSTS aktif."],
        "summary": {
            "score": 93,
            "grade": "A",
            "rating": "Sedang",
            "counts": {"Critical": 0, "High": 0, "Medium": 1, "Low": 0, "Info": 0},
            "total": 1,
        },
        "body_title": "Target",
    }


@pytest.fixture()
def completed_audit(client):
    from app import db, services

    data = fake_result()
    audit = services.create_audit("https://target.example/", False)
    result_path = db.AUDITS_DIR / f"{audit['id']}.json"
    db.ensure_dirs()
    result_path.write_text(json.dumps(data), encoding="utf-8")
    summary = data["summary"]
    services._update(
        audit["id"],
        status="completed",
        finished_at="2026-12-07T10:00:05+00:00",
        score=summary["score"],
        grade=summary["grade"],
        rating=summary["rating"],
        total_findings=summary["total"],
        counts_json=json.dumps(summary["counts"]),
        result_path=str(result_path),
    )
    return services.get_audit(audit["id"])
