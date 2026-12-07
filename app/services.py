from __future__ import annotations

import json
import os
import queue
import re
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import ai_service, db, scanner

RETENTION_DAYS = 30
REPORT_TITLE = "Laporan Audit Keamanan Website"
DEFAULT_RETENTION_SWEEP_MINUTES = 60


def _env_int(name: str, default: int) -> int:
    try:
        return max(1, int(os.environ.get(name, default)))
    except ValueError:
        return default


MAX_CONCURRENT_AUDITS = _env_int("AI_TOOLS_MAX_CONCURRENT_AUDITS", 2)
MAX_CONCURRENT_AI = _env_int("AI_TOOLS_MAX_CONCURRENT_AI", 1)
MAX_QUEUED_AUDITS = _env_int("AI_TOOLS_MAX_QUEUED_AUDITS", 20)
RETENTION_SWEEP_SECONDS = _env_int(
    "AI_TOOLS_RETENTION_SWEEP_MINUTES", DEFAULT_RETENTION_SWEEP_MINUTES
) * 60


class QueueFullError(RuntimeError):
    """Antrean pekerjaan penuh."""


_audit_queue: queue.Queue[str] = queue.Queue()
_ai_queue: queue.Queue[str] = queue.Queue()
_workers_lock = threading.Lock()
_workers: list[threading.Thread] = []
_stop = threading.Event()
_result_lock = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _slug(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", value).strip("-")
    return slug[:60] or "target"


def _host(url: str) -> str:
    return url.split("//", 1)[-1].split("/", 1)[0]


def _audit_paths(audit_id: str) -> tuple[Path, Path]:
    db.ensure_dirs()
    return (
        db.AUDITS_DIR / f"{audit_id}.json",
        db.REPORTS_DIR / f"{audit_id}.docx",
    )


def get_audit(audit_id: str) -> dict | None:
    with db.session() as connection:
        row = connection.execute("SELECT * FROM audits WHERE id = ?", (audit_id,)).fetchone()
    return dict(row) if row else None


def list_audits() -> list[dict]:
    prune_expired()
    with db.session() as connection:
        rows = connection.execute("SELECT * FROM audits ORDER BY created_at DESC").fetchall()
    return [dict(row) for row in rows]


def validate_target(url: str) -> str:
    return scanner.validate_target(url)


def create_audit(url: str, include_path_probe: bool) -> dict:
    audit_id = uuid.uuid4().hex
    with db.session() as connection:
        connection.execute(
            "INSERT INTO audits (id, target, include_path_probe, status, created_at)"
            " VALUES (?, ?, ?, 'queued', ?)",
            (audit_id, url, 1 if include_path_probe else 0, _now()),
        )
    return get_audit(audit_id)


# --- Worker pool -----------------------------------------------------------


def _pending_count() -> int:
    with db.session() as connection:
        row = connection.execute(
            "SELECT COUNT(*) AS total FROM audits WHERE status = 'queued'"
        ).fetchone()
    return row["total"]


def start_workers() -> None:
    """Jalankan worker berbatas untuk audit, analisis AI, dan pembersihan retensi."""
    global _stop
    with _workers_lock:
        if any(worker.is_alive() for worker in _workers):
            return
        _stop = threading.Event()
        stop_event = _stop
        _workers.clear()
        for index in range(MAX_CONCURRENT_AUDITS):
            _workers.append(
                threading.Thread(
                    target=_audit_worker,
                    args=(stop_event,),
                    daemon=True,
                    name=f"audit-worker-{index}",
                )
            )
        for index in range(MAX_CONCURRENT_AI):
            _workers.append(
                threading.Thread(
                    target=_ai_worker,
                    args=(stop_event,),
                    daemon=True,
                    name=f"ai-worker-{index}",
                )
            )
        _workers.append(
            threading.Thread(
                target=_retention_worker,
                args=(stop_event,),
                daemon=True,
                name="retention-sweeper",
            )
        )
        for worker in _workers:
            worker.start()


def stop_workers() -> None:
    _stop.set()
    with _workers_lock:
        workers = list(_workers)
    for worker in workers:
        worker.join(timeout=2)


def _audit_worker(stop_event: threading.Event) -> None:
    while not stop_event.is_set():
        try:
            audit_id = _audit_queue.get(timeout=0.5)
        except queue.Empty:
            continue
        try:
            _run_audit(audit_id)
        finally:
            _audit_queue.task_done()


def _ai_worker(stop_event: threading.Event) -> None:
    while not stop_event.is_set():
        try:
            audit_id = _ai_queue.get(timeout=0.5)
        except queue.Empty:
            continue
        try:
            _run_ai(audit_id)
        finally:
            _ai_queue.task_done()


def _retention_worker(stop_event: threading.Event) -> None:
    while True:
        try:
            prune_expired()
        except Exception:
            pass
        if stop_event.wait(RETENTION_SWEEP_SECONDS):
            return


def enqueue_audit(audit_id: str) -> None:
    if _pending_count() >= MAX_QUEUED_AUDITS:
        raise QueueFullError(
            f"Antrean audit penuh ({MAX_QUEUED_AUDITS} audit menunggu). Coba lagi nanti."
        )
    _audit_queue.put(audit_id)


def start_audit(audit_id: str) -> None:
    enqueue_audit(audit_id)


def resume_unfinished_audits() -> None:
    with db.session() as connection:
        rows = connection.execute(
            "SELECT id FROM audits WHERE status IN ('queued', 'running')"
        ).fetchall()
    for row in rows:
        _update(row["id"], status="queued")
        try:
            enqueue_audit(row["id"])
        except QueueFullError:
            break
    _fail_interrupted_ai()


def _fail_interrupted_ai() -> None:
    """Analisis AI tidak dapat dilanjutkan setelah proses aplikasi berhenti."""
    with db.session() as connection:
        rows = connection.execute(
            "SELECT id FROM audits WHERE ai_status = 'running'"
        ).fetchall()
    for row in rows:
        _update(
            row["id"],
            ai_status="failed",
            ai_error="Analisis AI terhenti karena aplikasi dimulai ulang.",
            ai_finished_at=_now(),
        )


def _update(audit_id: str, **fields) -> None:
    columns = ", ".join(f"{key} = ?" for key in fields)
    with db.session() as connection:
        connection.execute(
            f"UPDATE audits SET {columns} WHERE id = ?",
            (*fields.values(), audit_id),
        )


def _run_audit(audit_id: str) -> None:
    audit = get_audit(audit_id)
    if audit is None or audit["status"] not in ("queued", "running"):
        return
    _update(audit_id, status="running", started_at=_now(), error=None)
    try:
        data = scanner.run_audit(
            audit["target"],
            timeout=scanner.DEFAULT_TIMEOUT,
            include_path_probe=bool(audit["include_path_probe"]),
        )
    except Exception as exc:
        message = str(exc) or type(exc).__name__
        _update(audit_id, status="failed", finished_at=_now(), error=message[:500])
        return

    result_path, _ = _audit_paths(audit_id)
    result_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = data["summary"]
    _update(
        audit_id,
        status="completed",
        finished_at=_now(),
        score=summary["score"],
        grade=summary["grade"],
        rating=summary["rating"],
        total_findings=summary["total"],
        counts_json=json.dumps(summary["counts"]),
        result_path=str(result_path),
    )


# --- AI analysis -----------------------------------------------------------


def request_ai(audit_id: str) -> dict:
    audit = get_audit(audit_id)
    if audit is None:
        raise LookupError("Audit tidak ditemukan.")
    if audit["status"] != "completed":
        raise RuntimeError("Analisis AI hanya tersedia untuk audit yang selesai.")
    if audit["ai_status"] == "running":
        raise RuntimeError("Analisis AI untuk audit ini sedang berjalan.")
    if not ai_service.available():
        raise RuntimeError(
            "AI tidak tersedia: perintah 'cmd' tidak ditemukan di lingkungan aplikasi."
        )
    _update(audit_id, ai_status="running", ai_error=None, ai_requested_at=_now(), ai_finished_at=None)
    _ai_queue.put(audit_id)
    return get_audit(audit_id)


def _run_ai(audit_id: str) -> None:
    audit = get_audit(audit_id)
    if audit is None or audit["status"] != "completed":
        return
    data = load_result(audit)
    if data is None:
        _update(
            audit_id,
            ai_status="failed",
            ai_error="Data hasil audit tidak tersedia.",
        )
        return

    try:
        narrative = ai_service.narrate(data)
    except Exception as exc:
        narrative = {"error": f"{type(exc).__name__}: {exc}"}

    if narrative.get("error"):
        _update(
            audit_id,
            ai_status="failed",
            ai_error=str(narrative["error"])[:500],
            ai_finished_at=_now(),
        )
        return

    with _result_lock:
        current = load_result(audit) or data
        current["ai"] = narrative
        path = Path(audit["result_path"])
        path.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
        if audit.get("report_path") and os.path.exists(audit["report_path"]):
            os.remove(audit["report_path"])

    _update(
        audit_id,
        ai_status="done",
        ai_error=None,
        ai_finished_at=_now(),
        report_path=None,
        report_generated_at=None,
    )


# --- Hasil dan laporan -----------------------------------------------------


def load_result(audit: dict) -> dict | None:
    path = audit.get("result_path")
    if not path or not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def report_filename(audit: dict) -> str:
    date = (audit.get("created_at") or _now())[:10]
    return f"Laporan-Audit-{_slug(_host(audit['target']))}-{date}.docx"


def ensure_report(audit: dict) -> Path:
    if audit.get("report_path") and os.path.exists(audit["report_path"]):
        return Path(audit["report_path"])

    data = load_result(audit)
    if data is None:
        raise FileNotFoundError("Data hasil audit tidak tersedia.")

    _, report_path = _audit_paths(audit["id"])
    report_path.parent.mkdir(parents=True, exist_ok=True)
    scanner.build_report(
        data,
        str(report_path),
        {
            "title": REPORT_TITLE,
            "client": os.environ.get("AI_TOOLS_ORGANIZATION", "-"),
            "author": os.environ.get("AI_TOOLS_REPORT_AUTHOR", "Tim Keamanan Informasi"),
            "classification": os.environ.get("AI_TOOLS_REPORT_CLASSIFICATION", "CONFIDENTIAL"),
        },
    )
    _update(audit["id"], report_path=str(report_path), report_generated_at=_now())
    return report_path


def prune_expired() -> None:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=RETENTION_DAYS)).isoformat(timespec="seconds")
    with db.session() as connection:
        rows = connection.execute(
            "SELECT id FROM audits WHERE created_at < ?", (cutoff,)
        ).fetchall()
    for row in rows:
        delete_audit(row["id"], force=True)


def delete_audit(audit_id: str, force: bool = False) -> bool:
    audit = get_audit(audit_id)
    if audit is None:
        return False
    if audit["status"] == "running" and not force:
        raise RuntimeError("Audit masih berjalan dan tidak dapat dihapus.")
    with db.session() as connection:
        connection.execute("DELETE FROM audits WHERE id = ?", (audit_id,))
    for path in (audit.get("result_path"), audit.get("report_path")):
        if path and os.path.exists(path):
            os.remove(path)
    return True
