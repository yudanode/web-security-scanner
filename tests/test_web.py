import json
import os
from datetime import datetime, timedelta, timezone

from conftest import fake_result as _fake_result


def test_new_audit_page_renders(client):
    response = client.get("/audits/new")
    assert response.status_code == 200
    assert "URL website" in response.text


def test_post_audit_rejects_unlisted_port(client):
    response = client.post(
        "/audits", data={"url": "http://127.0.0.1:8000/"}, follow_redirects=False
    )
    assert response.status_code == 400
    assert "Port 8000" in response.text


def test_post_audit_rejects_loopback_target_by_policy(client, monkeypatch):
    monkeypatch.setenv("WEBAUDIT_ALLOW_LOCALHOST", "0")
    response = client.post(
        "/audits", data={"url": "https://127.0.0.1/"}, follow_redirects=False
    )
    assert response.status_code == 400
    assert "127.0.0.1" in response.text


def test_post_audit_rejects_embedded_credentials(client):
    response = client.post("/audits", data={"url": "https://user:pass@target.example/"})
    assert response.status_code == 400


def test_post_audit_queues_and_redirects(client, monkeypatch):
    from app import services

    monkeypatch.setattr(services, "start_audit", lambda audit_id: None)
    monkeypatch.setattr(services, "validate_target", lambda url: url)

    response = client.post(
        "/audits",
        data={"url": "https://target.example/", "include_path_probe": "true"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    audits = services.list_audits()
    assert audits[0]["target"] == "https://target.example/"
    assert audits[0]["include_path_probe"] == 1


def test_audit_detail_requires_existing_audit(client):
    response = client.get("/audits/does-not-exist")
    assert response.status_code == 404


def test_completed_audit_detail_shows_findings(client, completed_audit):
    response = client.get(f"/audits/{completed_audit['id']}")
    assert response.status_code == 200
    assert "HDR-02" in response.text
    assert "Unduh DOCX" in response.text


def test_docx_download_generates_report(client, completed_audit):
    response = client.get(f"/audits/{completed_audit['id']}/report.docx")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    assert len(response.content) > 5000
    disposition = response.headers["content-disposition"]
    assert "Laporan-Audit-target-example" in disposition


def test_json_download_matches_audit(client, completed_audit):
    response = client.get(f"/audits/{completed_audit['id']}/result.json")
    assert response.status_code == 200
    assert response.json()["summary"]["score"] == 93


def test_download_unavailable_for_missing_audit(client):
    assert client.get("/audits/missing/report.docx").status_code == 404
    assert client.get("/audits/missing/result.json").status_code == 404


def test_report_generated_without_ai(client, completed_audit):
    from app import services

    report = services.ensure_report(completed_audit)
    assert report.exists()
    assert report.stat().st_size > 5000


def test_status_partial_returns_fragment(client, completed_audit):
    response = client.get(f"/audits/{completed_audit['id']}/status")
    assert response.status_code == 200
    assert "<html" not in response.text.lower()
    assert "Selesai" in response.text


def test_delete_removes_audit_and_files(client, completed_audit):
    from app import db, services

    result_path = completed_audit["result_path"]
    response = client.post(f"/audits/{completed_audit['id']}/delete", follow_redirects=False)
    assert response.status_code == 303
    assert services.get_audit(completed_audit["id"]) is None
    assert not os.path.exists(result_path)


def test_retention_prunes_old_audits(client):
    from app import db, services

    old = services.create_audit("https://old.example/", False)
    old_created = (datetime.now(timezone.utc) - timedelta(days=31)).isoformat(timespec="seconds")
    services._update(old["id"], status="failed", created_at=old_created)

    fresh = services.create_audit("https://fresh.example/", False)
    services._update(fresh["id"], status="failed")

    services.prune_expired()
    assert services.get_audit(old["id"]) is None
    assert services.get_audit(fresh["id"]) is not None
    assert db.DB_PATH.exists()


def test_running_audit_cannot_be_deleted(client):
    from app import services

    audit = services.create_audit("https://target.example/", False)
    services._update(audit["id"], status="running")
    response = client.post(f"/audits/{audit['id']}/delete")
    assert response.status_code == 409


def test_target_derived_content_is_escaped(client, completed_audit):
    from app import db, services

    data = _fake_result()
    data["body_title"] = "<script>alert(1)</script>"
    data["findings"][0]["evidence"] = "<img src=x onerror=alert(1)>"
    path = db.AUDITS_DIR / f"{completed_audit['id']}.json"
    path.write_text(json.dumps(data), encoding="utf-8")

    response = client.get(f"/audits/{completed_audit['id']}")
    assert "<script>alert(1)</script>" not in response.text
    assert "<img src=x onerror=alert(1)>" not in response.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in response.text


def test_dashboard_and_history_show_real_counts(client, completed_audit):
    dashboard = client.get("/")
    assert dashboard.status_code == 200
    assert "target.example" in dashboard.text

    history = client.get("/audits")
    assert history.status_code == 200
    assert completed_audit["target"] in history.text
    assert "Selesai" in history.text

    reports = client.get("/reports")
    assert reports.status_code == 200
    assert "Laporan-Audit-target-example" in reports.text
