from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import ai_service, db, services
from .scanner import TargetRejectedError

APP_DIR = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()
    services.start_workers()
    services.resume_unfinished_audits()
    yield
    services.stop_workers()


app = FastAPI(
    title="AI-TOOLS",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=lifespan,
)
app.mount(
    "/static",
    StaticFiles(directory=APP_DIR / "static"),
    name="static",
)
templates = Jinja2Templates(directory=APP_DIR / "templates")

STATUS_LABELS = {
    "queued": "Menunggu",
    "running": "Berjalan",
    "completed": "Selesai",
    "failed": "Gagal",
}


def render_page(
    request: Request,
    template_name: str,
    page_title: str,
    active_page: str,
    status_code: int = 200,
    **context,
) -> Response:
    return templates.TemplateResponse(
        request=request,
        name=template_name,
        context={
            "active_page": active_page,
            "page_title": page_title,
            "status_labels": STATUS_LABELS,
            **context,
        },
        status_code=status_code,
    )


def _not_found(request: Request) -> Response:
    return templates.TemplateResponse(
        request=request,
        name="pages/not_found.html",
        context={"active_page": "", "page_title": "Tidak Ditemukan"},
        status_code=404,
    )


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request) -> Response:
    audits = services.list_audits()
    completed = [audit for audit in audits if audit["status"] == "completed"]
    counts = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0, "Info": 0}
    for audit in completed:
        if audit["counts_json"]:
            for level, value in json.loads(audit["counts_json"]).items():
                counts[level] = counts.get(level, 0) + value
    stats = {
        "total": len(audits),
        "running": sum(1 for a in audits if a["status"] in ("queued", "running")),
        "completed": len(completed),
        "failed": sum(1 for a in audits if a["status"] == "failed"),
    }
    return render_page(
        request,
        "pages/dashboard.html",
        "Dashboard",
        "dashboard",
        audits=audits,
        stats=stats,
        severity_counts=counts,
    )


@app.get("/audits/new", response_class=HTMLResponse)
async def new_audit(request: Request, error: str | None = None) -> Response:
    return render_page(
        request,
        "pages/new_audit.html",
        "Audit Baru",
        "new_audit",
        error=error,
    )


@app.post("/audits")
async def create_audit(
    request: Request,
    url: str = Form(...),
    include_path_probe: bool | None = Form(default=False),
) -> Response:
    try:
        target = services.validate_target(url)
    except (TargetRejectedError, ValueError) as exc:
        return render_page(
            request,
            "pages/new_audit.html",
            "Audit Baru",
            "new_audit",
            error=str(exc),
            submitted_url=url,
            submitted_path_probe=bool(include_path_probe),
            status_code=400,
        )

    audit = services.create_audit(target, bool(include_path_probe))
    try:
        services.start_audit(audit["id"])
    except services.QueueFullError as exc:
        services.delete_audit(audit["id"], force=True)
        return render_page(
            request,
            "pages/new_audit.html",
            "Audit Baru",
            "new_audit",
            error=str(exc),
            submitted_url=url,
            submitted_path_probe=bool(include_path_probe),
            status_code=429,
        )
    return RedirectResponse(url=f"/audits/{audit['id']}", status_code=303)


@app.get("/audits", response_class=HTMLResponse)
async def audit_history(request: Request) -> Response:
    return render_page(
        request,
        "pages/audit_history.html",
        "Riwayat Audit",
        "audit_history",
        audits=services.list_audits(),
    )


@app.get("/audits/{audit_id}", response_class=HTMLResponse)
async def audit_detail(request: Request, audit_id: str, ai_error: str | None = None) -> Response:
    audit = services.get_audit(audit_id)
    if audit is None:
        return _not_found(request)

    result = None
    narrative = None
    if audit["status"] == "completed":
        result = services.load_result(audit)
        if result:
            narrative = result.get("ai")

    return render_page(
        request,
        "pages/audit_detail.html",
        "Detail Audit",
        "audit_history",
        audit=audit,
        result=result,
        narrative=narrative,
        ai_available=ai_service.available(),
        ai_error=ai_error,
        report_name=services.report_filename(audit),
        refresh=audit["status"] in ("queued", "running") or audit["ai_status"] == "running",
    )


@app.post("/audits/{audit_id}/ai")
async def run_ai_analysis(audit_id: str) -> Response:
    try:
        services.request_ai(audit_id)
    except LookupError:
        return RedirectResponse(url="/audits", status_code=303)
    except RuntimeError as exc:
        return RedirectResponse(
            url=f"/audits/{audit_id}?ai_error={quote(str(exc))}", status_code=303
        )
    return RedirectResponse(url=f"/audits/{audit_id}", status_code=303)


@app.post("/audits/{audit_id}/delete")
async def delete_audit(audit_id: str) -> Response:
    try:
        deleted = services.delete_audit(audit_id)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Audit tidak ditemukan.")
    return RedirectResponse(url="/audits", status_code=303)


@app.get("/audits/{audit_id}/report.docx")
async def download_report(audit_id: str) -> Response:
    audit = services.get_audit(audit_id)
    if audit is None or audit["status"] != "completed":
        raise HTTPException(status_code=404, detail="Audit tidak ditemukan.")
    try:
        report_path = services.ensure_report(audit)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return FileResponse(
        report_path,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=services.report_filename(audit),
    )


@app.get("/audits/{audit_id}/result.json")
async def download_json(audit_id: str) -> Response:
    audit = services.get_audit(audit_id)
    if audit is None or audit["status"] != "completed":
        raise HTTPException(status_code=404, detail="Audit tidak ditemukan.")
    data = services.load_result(audit)
    if data is None:
        raise HTTPException(status_code=409, detail="Data hasil audit tidak tersedia.")
    filename = services.report_filename(audit).replace(".docx", ".json")
    return JSONResponse(
        data,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/audits/{audit_id}/status", response_class=HTMLResponse)
async def audit_status(request: Request, audit_id: str) -> Response:
    audit = services.get_audit(audit_id)
    if audit is None:
        raise HTTPException(status_code=404, detail="Audit tidak ditemukan.")
    finished = audit["status"] in ("completed", "failed") and audit["ai_status"] != "running"
    response = templates.TemplateResponse(
        request=request,
        name="partials/audit_status.html",
        context={
            "audit": audit,
            "status_labels": STATUS_LABELS,
        },
    )
    if finished:
        response.headers["HX-Refresh"] = "true"
    return response


@app.get("/reports", response_class=HTMLResponse)
async def reports(request: Request) -> Response:
    completed = [a for a in services.list_audits() if a["status"] == "completed"]
    return render_page(
        request,
        "pages/reports.html",
        "Laporan",
        "reports",
        audits=completed,
        report_names={audit["id"]: services.report_filename(audit) for audit in completed},
    )


@app.get("/users", response_class=HTMLResponse)
async def user_management(request: Request) -> Response:
    return render_page(request, "pages/users.html", "Pengguna", "users")


@app.get("/settings", response_class=HTMLResponse)
async def settings(request: Request) -> Response:
    return render_page(request, "pages/settings.html", "Pengaturan", "settings")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
