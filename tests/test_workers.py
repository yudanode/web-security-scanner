import json
import threading
import time

import pytest

from app import ai_service, services


def _completed(audit_id: str, ai_status: str = "idle") -> dict:
    services._update(audit_id, status="completed", ai_status=ai_status)
    return services.get_audit(audit_id)


def test_validate_narrative_accepts_schema():
    narrative = ai_service.validate_narrative(
        {
            "executive_summary": "Ringkasan.",
            "key_risks": ["Risiko A"],
            "recommendations": ["Lakukan B"],
            "extra": "diabaikan",
        }
    )
    assert narrative == {
        "executive_summary": "Ringkasan.",
        "key_risks": ["Risiko A"],
        "recommendations": ["Lakukan B"],
    }


@pytest.mark.parametrize(
    "raw",
    [
        None,
        [],
        "text",
        {},
        {"executive_summary": "", "key_risks": [], "recommendations": []},
        {"executive_summary": 123, "key_risks": "bukan list"},
        {"key_risks": [None, 5, ""]},
    ],
)
def test_validate_narrative_rejects_invalid(raw):
    assert ai_service.validate_narrative(raw) is None


def test_validate_narrative_trims_and_limits():
    raw = {
        "executive_summary": "x" * 10_000,
        "key_risks": [f"risiko {i}" for i in range(50)],
    }
    narrative = ai_service.validate_narrative(raw)
    assert len(narrative["executive_summary"]) == ai_service.MAX_SUMMARY_CHARS
    assert len(narrative["key_risks"]) == ai_service.MAX_ITEMS


def test_ai_unavailable_without_cmd(client, completed_audit, monkeypatch):
    monkeypatch.setattr(ai_service.shutil, "which", lambda name: None)
    assert ai_service.available() is False
    with pytest.raises(RuntimeError):
        services.request_ai(completed_audit["id"])
    assert services.get_audit(completed_audit["id"])["ai_status"] == "idle"

    response = client.post(f"/audits/{completed_audit['id']}/ai", follow_redirects=True)
    assert response.status_code == 200
    assert "tidak ditemukan di lingkungan aplikasi" in response.text


def test_ai_requires_completed_audit(client, monkeypatch):
    monkeypatch.setattr(ai_service, "available", lambda: True)
    audit = services.create_audit("https://target.example/", False)
    services._update(audit["id"], status="running")
    with pytest.raises(RuntimeError):
        services.request_ai(audit["id"])


def test_ai_rejects_duplicate_request(client, completed_audit, monkeypatch):
    monkeypatch.setattr(ai_service, "available", lambda: True)
    services._update(completed_audit["id"], ai_status="running")
    with pytest.raises(RuntimeError):
        services.request_ai(completed_audit["id"])


def test_ai_success_updates_result_and_invalidates_report(client, completed_audit, monkeypatch):
    monkeypatch.setattr(ai_service, "available", lambda: True)
    monkeypatch.setattr(
        ai_service,
        "narrate",
        lambda data, timeout=180: {
            "executive_summary": "Ringkasan eksekutif.",
            "key_risks": ["Risiko A"],
            "recommendations": ["Lakukan B"],
        },
    )
    report = services.ensure_report(completed_audit)
    assert report.exists()

    services.request_ai(completed_audit["id"])
    services._run_ai(completed_audit["id"])

    updated = services.get_audit(completed_audit["id"])
    assert updated["ai_status"] == "done"
    assert updated["ai_error"] is None
    assert updated["report_path"] is None
    assert not report.exists()
    assert services.load_result(updated)["ai"]["executive_summary"] == "Ringkasan eksekutif."

    page = client.get(f"/audits/{completed_audit['id']}")
    assert "Ringkasan eksekutif" in page.text
    assert "Risiko A" in page.text


def test_ai_failure_keeps_technical_results(client, completed_audit, monkeypatch):
    monkeypatch.setattr(ai_service, "available", lambda: True)
    monkeypatch.setattr(
        ai_service, "narrate", lambda data, timeout=180: {"error": "cmd exit 3: not authenticated"}
    )

    services._run_ai(completed_audit["id"])
    updated = services.get_audit(completed_audit["id"])
    assert updated["ai_status"] == "failed"
    assert "not authenticated" in updated["ai_error"]
    assert services.load_result(updated)["summary"]["score"] == 93

    download = client.get(f"/audits/{completed_audit['id']}/report.docx")
    assert download.status_code == 200


def test_interrupted_ai_marked_failed_on_startup(client, completed_audit):
    services._update(completed_audit["id"], ai_status="running")
    services._fail_interrupted_ai()
    updated = services.get_audit(completed_audit["id"])
    assert updated["ai_status"] == "failed"
    assert "dimulai ulang" in updated["ai_error"]


def test_queue_full_rejects_new_audit(client, monkeypatch):
    monkeypatch.setattr(services, "MAX_QUEUED_AUDITS", 1)
    services.create_audit("https://queued.example/", False)
    with pytest.raises(services.QueueFullError):
        services.enqueue_audit("blocked-id")

    monkeypatch.setattr(services, "MAX_QUEUED_AUDITS", 1)
    monkeypatch.setattr(services, "_pending_count", lambda: 1)
    monkeypatch.setattr(services, "validate_target", lambda url: url)
    response = client.post(
        "/audits",
        data={"url": "https://another.example/"},
        follow_redirects=False,
    )
    assert response.status_code == 429
    assert "Antrean audit penuh" in response.text


def test_workers_respect_concurrency_limit(client, monkeypatch):
    monkeypatch.setattr(services, "MAX_CONCURRENT_AUDITS", 2)
    monkeypatch.setattr(services, "MAX_CONCURRENT_AI", 1)
    services.stop_workers()
    services.start_workers()
    names = [worker.name for worker in services._workers]
    assert names.count("audit-worker-0") == 1
    assert sum(1 for name in names if name.startswith("audit-worker")) == 2
    assert sum(1 for name in names if name.startswith("ai-worker")) == 1
    assert "retention-sweeper" in names


def test_worker_pool_survives_restart(client):
    services.stop_workers()
    services.start_workers()
    first = list(services._workers)
    services.stop_workers()
    services.start_workers()
    second = list(services._workers)
    assert first != second
    assert all(worker.is_alive() for worker in second if worker.name != "retention-sweeper")


def test_retention_sweeper_runs_without_request(client, monkeypatch):
    calls = []
    original = services.prune_expired

    def counting_prune():
        calls.append(1)
        original()

    monkeypatch.setattr(services, "prune_expired", counting_prune)
    services.stop_workers()
    services.start_workers()
    sweeper = next(w for w in services._workers if w.name == "retention-sweeper")
    deadline = time.time() + 3
    while not calls and time.time() < deadline:
        time.sleep(0.05)
    assert calls, "sweeper retensi tidak berjalan"
    assert sweeper.is_alive()


def test_queued_audit_transitions_to_completed(client, monkeypatch):
    from app import scanner

    monkeypatch.setattr(scanner, "run_audit", lambda *a, **k: {
        "target": "https://target.example/",
        "final_url": "https://target.example/",
        "status": 200,
        "scanned_at": "2026-12-07T10:00:00+00:00",
        "redirect_chain": [],
        "tls": {},
        "headers": {},
        "cookies": [],
        "forms": [],
        "oauth": [],
        "path_probes": [],
        "findings": [],
        "positives": [],
        "summary": {"score": 100, "grade": "A", "rating": "Baik",
                    "counts": {"Critical": 0, "High": 0, "Medium": 0, "Low": 0, "Info": 0},
                    "total": 0},
        "body_title": "Target",
    })

    audit = services.create_audit("https://target.example/", False)
    services.start_audit(audit["id"])
    deadline = time.time() + 5
    while time.time() < deadline:
        current = services.get_audit(audit["id"])
        if current["status"] in ("completed", "failed"):
            break
        time.sleep(0.05)
    final = services.get_audit(audit["id"])
    assert final["status"] == "completed"
    assert final["score"] == 100
    assert json.loads(final["counts_json"])["Critical"] == 0
