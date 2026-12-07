from __future__ import annotations

import re
import ssl
from datetime import datetime, timezone
from urllib.parse import parse_qs, urljoin, urlparse

from . import netguard

UA = "Mozilla/5.0 (compatible; WebAuditProbe/1.0; +https://pnm.ac.id)"
MAX_BODY_BYTES = 300_000

SEVERITY_ORDER = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3, "Info": 4}
SEVERITY_WEIGHT = {"Critical": 30, "High": 15, "Medium": 7, "Low": 3, "Info": 0}

PROBE_PATHS = [
    "/.env",
    "/.git/config",
    "/.DS_Store",
    "/server-status",
    "/phpinfo.php",
    "/backup.zip",
    "/robots.txt",
    "/security.txt",
    "/.well-known/security.txt",
]


def _request(url: str, timeout: float = 15.0) -> dict:
    u = netguard.validate_url(url)
    path = (u.path or "/") + (("?" + u.query) if u.query else "")
    headers = {
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
        "Accept-Language": "id,en;q=0.8",
        "Connection": "close",
    }
    conn, host_header = netguard.open_connection(url, timeout)
    headers["Host"] = host_header
    try:
        conn.request("GET", path, headers=headers)
        resp = conn.getresponse()
        body = resp.read(MAX_BODY_BYTES)
        raw_headers = resp.getheaders()
        location = next((v for k, v in raw_headers if k.lower() == "location"), None)
        return {
            "url": url,
            "status": resp.status,
            "reason": resp.reason,
            "headers": raw_headers,
            "body": body,
            "location": location,
        }
    finally:
        conn.close()


def fetch(url: str, timeout: float = 15.0, follow: bool = True, max_redirects: int = 6) -> dict:
    chain = []
    current = url
    for _ in range(max_redirects + 1):
        resp = _request(current, timeout=timeout)
        chain.append({"url": current, "status": resp["status"], "location": resp["location"]})
        if follow and resp["status"] in (301, 302, 303, 307, 308) and resp["location"]:
            next_url = urljoin(current, resp["location"])
            try:
                netguard.validate_url(next_url)
            except netguard.TargetRejectedError as exc:
                resp["redirect_rejected"] = {"url": next_url, "reason": str(exc)}
                resp["final_url"] = current
                resp["chain"] = chain
                return resp
            current = next_url
            continue
        resp["final_url"] = current
        resp["chain"] = chain
        return resp
    resp["final_url"] = current
    resp["chain"] = chain
    return resp


def header_map(headers: list[tuple[str, str]]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for key, value in headers:
        out.setdefault(key.lower(), []).append(value)
    return out


def _finding(fid, title, severity, category, description, evidence, impact, remediation, references=None):
    return {
        "id": fid,
        "title": title,
        "severity": severity,
        "category": category,
        "description": description,
        "evidence": evidence,
        "impact": impact,
        "remediation": remediation,
        "references": references or [],
    }


def probe_tls(host: str, port: int = 443, timeout: float = 10.0) -> dict:
    result: dict = {"host": host, "port": port, "supported_versions": [], "legacy": {}, "certificate": {}}
    try:
        ctx = ssl.create_default_context()
        with netguard.tls_socket(host, port, timeout, ctx) as tls:
            result["negotiated"] = tls.version()
            cipher = tls.cipher()
            result["cipher"] = {"name": cipher[0], "protocol": cipher[1], "bits": cipher[2]} if cipher else None
            cert = tls.getpeercert() or {}
            result["certificate"] = {
                "subject": dict(x[0] for x in cert.get("subject", [])),
                "issuer": dict(x[0] for x in cert.get("issuer", [])),
                "not_before": cert.get("notBefore"),
                "not_after": cert.get("notAfter"),
                "san": [v for k, v in cert.get("subjectAltName", []) if k == "DNS"],
            }
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    for label, version in (("TLSv1.0", ssl.TLSVersion.TLSv1), ("TLSv1.1", ssl.TLSVersion.TLSv1_1)):
        try:
            leg = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            leg.check_hostname = False
            leg.verify_mode = ssl.CERT_NONE
            leg.minimum_version = version
            leg.maximum_version = version
            try:
                leg.set_ciphers("DEFAULT@SECLEVEL=0")
            except ssl.SSLError:
                pass
            with netguard.tls_socket(host, port, timeout, leg):
                result["legacy"][label] = "supported"
        except Exception:
            result["legacy"][label] = "rejected"
    return result


def check_transport(url: str, timeout: float) -> tuple[list[dict], list[str]]:
    findings: list[dict] = []
    positives: list[str] = []
    parsed = urlparse(url)
    if parsed.scheme != "https":
        return findings, positives
    http_url = f"http://{parsed.netloc}{parsed.path or '/'}"
    try:
        resp = fetch(http_url, timeout=timeout, follow=False)
        if resp["status"] in (301, 302, 307, 308) and (resp["location"] or "").startswith("https://"):
            positives.append("HTTP otomatis dialihkan ke HTTPS (redirect permanen).")
        else:
            findings.append(_finding(
                "TR-01", "Tidak ada pengalihan HTTP ke HTTPS", "High", "Transport",
                "Permintaan melalui HTTP tidak dialihkan ke HTTPS.",
                f"GET {http_url} -> {resp['status']} (Location: {resp['location']})",
                "Lalu lintas plaintext rentan disadap (MITM) dan cookie dapat bocor.",
                "Terapkan redirect 301 dari HTTP ke HTTPS pada seluruh host.",
            ))
    except Exception as exc:
        positives.append(f"Endpoint HTTP tidak merespons ({type(exc).__name__}); hanya HTTPS yang dilayani.")
    return findings, positives


def check_tls(tls: dict) -> tuple[list[dict], list[str]]:
    findings: list[dict] = []
    positives: list[str] = []
    supported = [v for v, state in tls.get("legacy", {}).items() if state == "supported"]
    if supported:
        findings.append(_finding(
            "TLS-01", "Protokol TLS usang masih aktif", "High", "Transport",
            "Server masih menerima negosiasi protokol TLS lama.",
            f"Protokol diterima: {', '.join(supported)}",
            "TLS 1.0/1.1 memiliki kelemahan kriptografis yang diketahui.",
            "Nonaktifkan TLS 1.0 dan 1.1; izinkan hanya TLS 1.2 dan 1.3.",
        ))
    else:
        positives.append("TLS 1.0 dan 1.1 ditolak; hanya TLS modern yang diterima.")
    negotiated = tls.get("negotiated", "")
    if negotiated in ("TLSv1.2", "TLSv1.3"):
        positives.append(f"Negosiasi TLS berhasil menggunakan {negotiated}.")
    cert = tls.get("certificate") or {}
    if cert.get("not_after"):
        try:
            expiry = datetime.strptime(cert["not_after"], "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
            days = (expiry - datetime.now(timezone.utc)).days
            if days < 0:
                findings.append(_finding(
                    "TLS-02", "Sertifikat TLS kedaluwarsa", "Critical", "Transport",
                    "Sertifikat telah melewati masa berlaku.", f"notAfter: {cert['not_after']}",
                    "Browser menolak koneksi atau pengguna terpapar peringatan keamanan.",
                    "Perbarui sertifikat segera dan pasang pemantauan masa berlaku.",
                ))
            elif days < 21:
                findings.append(_finding(
                    "TLS-02", "Sertifikat TLS hampir kedaluwarsa", "Medium", "Transport",
                    f"Sertifikat akan kedaluwarsa dalam {days} hari.", f"notAfter: {cert['not_after']}",
                    "Risiko gangguan layanan jika perpanjangan gagal.",
                    "Pastikan pembaruan otomatis berjalan dan pantau masa berlaku.",
                ))
            else:
                positives.append(f"Sertifikat TLS valid hingga {cert['not_after']}.")
        except ValueError:
            pass
    return findings, positives


def check_headers(headers: dict[str, list[str]]) -> tuple[list[dict], list[str]]:
    findings: list[dict] = []
    positives: list[str] = []

    def has(name):
        return name in headers

    def val(name):
        return ", ".join(headers.get(name, []))

    if not has("strict-transport-security"):
        findings.append(_finding(
            "HDR-01", "Header HSTS tidak ada", "High", "Header Keamanan",
            "Respons tidak menyertakan Strict-Transport-Security.",
            "Strict-Transport-Security: (tidak ada)",
            "Browser dapat diarahkan ke HTTP plaintext; meningkatkan risiko downgrade dan pencurian cookie.",
            "Tambahkan `Strict-Transport-Security: max-age=31536000; includeSubDomains` setelah seluruh subdomain siap HTTPS.",
            ["https://owasp.org/www-project-secure-headers/"],
        ))
    else:
        positives.append(f"HSTS aktif: {val('strict-transport-security')}.")

    if not has("content-security-policy"):
        findings.append(_finding(
            "HDR-02", "Content-Security-Policy tidak ada", "Medium", "Header Keamanan",
            "Tidak ada CSP yang membatasi sumber skrip/frame.",
            "Content-Security-Policy: (tidak ada)",
            "Meningkatkan dampak XSS dan clickjacking karena tidak ada pembatasan sumber konten.",
            "Definisikan CSP yang ketat, minimal `default-src 'self'` dan `frame-ancestors 'none'`.",
        ))
    else:
        positives.append("Content-Security-Policy tersedia.")

    xfo = headers.get("x-frame-options")
    if not xfo:
        findings.append(_finding(
            "HDR-03", "X-Frame-Options tidak ada", "Medium", "Header Keamanan",
            "Tidak ada proteksi framing eksplisit.",
            "X-Frame-Options: (tidak ada)",
            "Halaman berpotensi di-embed pihak lain (clickjacking).",
            "Tambahkan `X-Frame-Options: SAMEORIGIN` atau gunakan CSP `frame-ancestors`.",
        ))
    elif xfo[0].upper() not in ("DENY", "SAMEORIGIN"):
        findings.append(_finding(
            "HDR-03", "X-Frame-Options lemah", "Low", "Header Keamanan",
            "Nilai X-Frame-Options tidak membatasi framing dengan aman.",
            f"X-Frame-Options: {xfo[0]}", "Proteksi clickjacking tidak efektif.",
            "Gunakan DENY atau SAMEORIGIN.",
        ))
    else:
        positives.append(f"X-Frame-Options: {xfo[0]}.")

    if not has("x-content-type-options"):
        findings.append(_finding(
            "HDR-04", "X-Content-Type-Options tidak ada", "Low", "Header Keamanan",
            "Browser dapat melakukan MIME sniffing.",
            "X-Content-Type-Options: (tidak ada)",
            "Risiko eksekusi konten dengan tipe yang salah.",
            "Tambahkan `X-Content-Type-Options: nosniff`.",
        ))
    else:
        positives.append("X-Content-Type-Options aktif.")

    if not has("referrer-policy"):
        findings.append(_finding(
            "HDR-05", "Referrer-Policy tidak ada", "Low", "Header Keamanan",
            "Tidak ada kebijakan referrer yang membatasi kebocoran URL.",
            "Referrer-Policy: (tidak ada)",
            "URL sensitif dapat bocor ke situs pihak ketiga.",
            "Gunakan `Referrer-Policy: strict-origin-when-cross-origin` atau lebih ketat.",
        ))
    else:
        positives.append(f"Referrer-Policy: {val('referrer-policy')}.")

    if not has("permissions-policy"):
        findings.append(_finding(
            "HDR-06", "Permissions-Policy tidak ada", "Low", "Header Keamanan",
            "Tidak ada pembatasan fitur browser (kamera, mikrofon, geolokasi).",
            "Permissions-Policy: (tidak ada)",
            "Fitur sensitif dapat diakses tanpa pembatasan eksplisit.",
            "Definisikan Permissions-Policy sesuai kebutuhan aplikasi.",
        ))

    server = val("server")
    if "/" in server:
        findings.append(_finding(
            "HDR-07", "Versi server terekspos", "Low", "Informasi",
            "Header Server membocorkan versi perangkat lunak.", f"Server: {server}",
            "Mempermudah pemetaan kerentanan versi spesifik oleh penyerang.",
            "Sembunyikan versi (mis. `server_tokens off` pada nginx).",
        ))
    xpb = val("x-powered-by")
    if xpb:
        findings.append(_finding(
            "HDR-08", "X-Powered-By terekspos", "Low", "Informasi",
            "Header X-Powered-By membocorkan teknologi backend.", f"X-Powered-By: {xpb}",
            "Membantu fingerprinting stack aplikasi.",
            "Hapus header X-Powered-By pada konfigurasi server/aplikasi.",
        ))
    return findings, positives


def parse_set_cookie(raw: str) -> dict:
    parts = raw.split(";")
    name_value = parts[0].strip()
    name, _, value = name_value.partition("=")
    attrs = {}
    for part in parts[1:]:
        key, _, val = part.strip().partition("=")
        attrs[key.lower()] = val.strip()
    return {"name": name.strip(), "value": value.strip(), "attrs": attrs}


def check_cookies(headers: dict[str, list[str]], is_https: bool) -> tuple[list[dict], list[str], list[dict]]:
    findings: list[dict] = []
    positives: list[str] = []
    parsed = []
    for raw in headers.get("set-cookie", []):
        cookie = parse_set_cookie(raw)
        parsed.append(cookie)
        attrs = cookie["attrs"]
        name = cookie["name"]
        is_session = any(t in name.lower() for t in ("session", "sess", "auth", "token", "ci_session"))
        if is_https and "secure" not in attrs:
            findings.append(_finding(
                f"CK-{name[:12]}", f"Cookie '{name}' tanpa atribut Secure", "High", "Cookie",
                "Cookie diset tanpa Secure meski layanan berjalan di HTTPS.",
                f"Set-Cookie: {raw}",
                "Cookie dapat terkirim lewat HTTP dan dicuri melalui MITM; bila domain luas, berlaku untuk semua subdomain.",
                "Tambahkan atribut `Secure` pada seluruh cookie sesi.",
            ))
        if "httponly" not in attrs and is_session:
            findings.append(_finding(
                f"CK-{name[:12]}-h", f"Cookie '{name}' tanpa HttpOnly", "Medium", "Cookie",
                "Cookie sesi dapat dibaca JavaScript.",
                f"Set-Cookie: {raw}",
                "XSS dapat mencuri token sesi.",
                "Tambahkan atribut `HttpOnly` pada cookie sesi.",
            ))
        if "httponly" in attrs and is_session:
            positives.append(f"Cookie '{name}' memakai HttpOnly.")
        if "samesite" not in attrs:
            findings.append(_finding(
                f"CK-{name[:12]}-s", f"Cookie '{name}' tanpa SameSite", "Medium", "Cookie",
                "Cookie tidak mendeklarasikan SameSite.",
                f"Set-Cookie: {raw}",
                "Request lintas situs dapat membawa cookie; risiko CSRF meningkat.",
                "Tetapkan `SameSite=Lax` (atau `Strict` untuk sesi sensitif).",
            ))
        elif attrs.get("samesite", "").lower() in ("lax", "strict"):
            positives.append(f"Cookie '{name}' memakai SameSite={attrs['samesite']}.")
        if "secure" in attrs:
            positives.append(f"Cookie '{name}' memakai Secure.")
        domain = attrs.get("domain")
        if domain and domain.startswith("."):
            findings.append(_finding(
                f"CK-{name[:12]}-d", f"Cookie '{name}' berlaku lintas subdomain", "Low", "Cookie",
                "Atribut Domain memperluas cakupan cookie ke seluruh subdomain.",
                f"Domain={domain}",
                "Kompromi pada subdomain mana pun dapat memengaruhi sesi.",
                "Batasi Domain ke host yang benar-benar membutuhkan, atau hilangkan atribut Domain.",
            ))
    return findings, positives, parsed


def check_forms(body: bytes) -> tuple[list[dict], list[str], list[dict]]:
    findings: list[dict] = []
    positives: list[str] = []
    forms = []
    try:
        html = body.decode("utf-8", errors="replace")
    except Exception:
        return findings, positives, forms
    for match in re.finditer(r"<form\b([^>]*)>(.*?)</form>", html, flags=re.I | re.S):
        attrs_raw, inner = match.group(1), match.group(2)
        action = re.search(r"action\s*=\s*[\"']([^\"']*)[\"']", attrs_raw, flags=re.I)
        method = re.search(r"method\s*=\s*[\"']([^\"']*)[\"']", attrs_raw, flags=re.I)
        has_csrf = bool(re.search(r"type\s*=\s*[\"']hidden[\"'][^>]*name\s*=\s*[\"'][^\"']*(csrf|token)[^\"']*", inner, flags=re.I))
        has_password = bool(re.search(r"type\s*=\s*[\"']password[\"']", inner, flags=re.I))
        forms.append({
            "action": action.group(1) if action else "",
            "method": (method.group(1) if method else "get").upper(),
            "has_password": has_password,
            "has_csrf": has_csrf,
        })
        if (method.group(1) if method else "get").lower() == "post" and not has_csrf:
            findings.append(_finding(
                "FRM-01", "Form POST tanpa token CSRF", "Medium", "Aplikasi",
                "Formulir POST tidak menyertakan token anti-CSRF.",
                f"action={action.group(1) if action else '(kosong)'} method=POST hidden_csrf=absent",
                "Memungkinkan login-CSRF atau aksi lintas situs atas nama korban.",
                "Tambahkan token CSRF per sesi dan validasi di server; kombinasikan dengan SameSite.",
            ))
        elif has_csrf:
            positives.append("Formulir POST menyertakan token anti-CSRF.")
    return findings, positives, forms


def check_oauth(body: bytes) -> tuple[list[dict], list[str], list[dict]]:
    findings: list[dict] = []
    positives: list[str] = []
    links = []
    try:
        html = body.decode("utf-8", errors="replace")
    except Exception:
        return findings, positives, links
    for match in re.finditer(r"https://accounts\.google\.com[^\"'\s<>]+", html):
        raw = match.group(0).replace("&amp;", "&")
        query = parse_qs(urlparse(raw).query)
        redirect_uri = (query.get("redirect_uri") or [""])[0]
        state = (query.get("state") or [""])[0]
        links.append({"provider": "google", "redirect_uri": redirect_uri, "state": state})
        if redirect_uri.startswith("http://"):
            findings.append(_finding(
                "OAUTH-01", "OAuth redirect_uri menggunakan HTTP", "High", "Otentikasi",
                "Parameter redirect_uri pada alur OAuth memakai skema plaintext.",
                f"redirect_uri={redirect_uri}",
                "Authorization code dapat berpindah lewat plaintext dan disadap.",
                "Ubah redirect_uri ke HTTPS dan daftarkan ulang pada konsol OAuth.",
            ))
        elif redirect_uri.startswith("https://"):
            positives.append("OAuth redirect_uri menggunakan HTTPS.")
        if not state:
            findings.append(_finding(
                "OAUTH-02", "Parameter state OAuth kosong", "High", "Otentikasi",
                "Alur OAuth tidak mengirim state acak.",
                "state=(kosong)",
                "Callback rentan terhadap CSRF/login-CSRF dan penyisipan akun penyerang.",
                "Bangkitkan state kriptografis per permintaan dan verifikasi pada callback.",
            ))
        else:
            positives.append("Alur OAuth menyertakan parameter state.")
    return findings, positives, links


def probe_paths(base_url: str, timeout: float) -> tuple[list[dict], list[str], list[dict]]:
    findings: list[dict] = []
    positives: list[str] = []
    results = []
    parsed = urlparse(base_url)
    root = f"{parsed.scheme}://{parsed.netloc}"
    for path in PROBE_PATHS:
        target = root + path
        try:
            resp = fetch(target, timeout=timeout, follow=False)
        except Exception as exc:
            results.append({"path": path, "status": None, "note": f"{type(exc).__name__}"})
            continue
        status = resp["status"]
        location = resp["location"]
        note = ""
        if status == 200:
            snippet = resp["body"][:160].decode("utf-8", errors="replace").replace("\n", " ")
            note = f"200 OK — {snippet[:120]}"
            if path not in ("/robots.txt", "/security.txt", "/.well-known/security.txt"):
                findings.append(_finding(
                    "EXP-01", f"Path sensitif dapat diakses: {path}", "High", "Eksposur",
                    "Berkas/endpoint yang seharusnya tidak publik dapat diakses.",
                    f"GET {target} -> 200 OK; cuplikan: {snippet[:120]}",
                    "Kebocoran kredensial/konfigurasi dapat berujung kompromi penuh.",
                    "Blokir akses pada server web dan pindahkan berkas sensitif dari document root.",
                ))
        elif status in (401, 403):
            note = f"{status} — akses ditolak (terproteksi)"
            positives.append(f"Path {path} terproteksi ({status}).")
        elif status in (301, 302, 307, 308):
            note = f"{status} -> {location}"
            positives.append(f"Path {path} dialihkan, tidak terekspos langsung.")
        elif status == 404:
            note = "404 — tidak ditemukan"
        else:
            note = f"{status}"
        results.append({"path": path, "status": status, "location": location, "note": note})
    for required in ("/security.txt", "/.well-known/security.txt"):
        entry = next((r for r in results if r["path"] == required), None)
        if entry and entry.get("status") == 404:
            findings.append(_finding(
                "EXP-02", "Tidak ada security.txt", "Info", "Tata Kelola",
                "Tidak ditemukan berkas security.txt untuk pelaporan kerentanan.",
                f"GET {root}{required} -> 404",
                "Peneliti keamanan kesulitan melaporkan temuan secara bertanggung jawab.",
                "Publikasikan `/.well-known/security.txt` berisi kontak keamanan.",
            ))
            break
    return findings, positives, results


def score_report(findings: list[dict]) -> dict:
    penalty = sum(SEVERITY_WEIGHT[f["severity"]] for f in findings)
    score = max(0, 100 - penalty)
    if score >= 90:
        grade = "A"
    elif score >= 80:
        grade = "B"
    elif score >= 70:
        grade = "C"
    elif score >= 60:
        grade = "D"
    elif score >= 50:
        grade = "E"
    else:
        grade = "F"
    if any(f["severity"] == "Critical" for f in findings):
        rating = "Kritis"
    elif any(f["severity"] == "High" for f in findings):
        rating = "Tinggi"
    elif any(f["severity"] == "Medium" for f in findings):
        rating = "Sedang"
    elif findings:
        rating = "Rendah"
    else:
        rating = "Baik"
    counts = {level: sum(1 for f in findings if f["severity"] == level) for level in SEVERITY_ORDER}
    return {"score": score, "grade": grade, "rating": rating, "counts": counts, "total": len(findings)}


def run_audit(url: str, timeout: float = 15.0, include_path_probe: bool = True) -> dict:
    parsed = netguard.validate_url(url)
    if parsed.scheme == "http":
        url = "https://" + parsed.netloc + (parsed.path or "/")
        parsed = netguard.validate_url(url)

    main = fetch(url, timeout=timeout, follow=True)
    headers = header_map(main["headers"])
    findings: list[dict] = []
    positives: list[str] = []

    for collector in (
        check_transport(url, timeout),
        check_headers(headers),
        check_cookies(headers, True)[:2],
        check_forms(main["body"]),
        check_oauth(main["body"]),
    ):
        f, p = collector[0], collector[1]
        findings.extend(f)
        positives.extend(p)

    tls = probe_tls(parsed.hostname, netguard.effective_port(parsed), timeout=min(timeout, 10))
    tls_findings, tls_positives = check_tls(tls)
    findings.extend(tls_findings)
    positives.extend(tls_positives)

    rejected_redirect = main.get("redirect_rejected")
    if rejected_redirect:
        findings.append(_finding(
            "NET-01", "Redirect ke tujuan terlarang dihentikan", "Medium", "Transport",
            "Rantai pengalihan mencoba mengarahkan permintaan ke tujuan yang ditolak kebijakan jaringan.",
            f"Redirect ke {rejected_redirect['url']} dihentikan: {rejected_redirect['reason']}",
            "Tujuan nonpublik atau tidak diizinkan tidak boleh diakses dari server audit.",
            "Pastikan konfigurasi redirect tidak mengarah ke alamat internal, loopback, atau metadata cloud.",
        ))
        positives.append("Pengalihan ke tujuan terlarang diblokir oleh kebijakan jaringan.")

    path_results = []
    if include_path_probe:
        exp_findings, exp_positives, path_results = probe_paths(url, timeout)
        findings.extend(exp_findings)
        positives.extend(exp_positives)

    findings.sort(key=lambda f: (SEVERITY_ORDER[f["severity"]], f["id"]))
    summary = score_report(findings)
    cookies = check_cookies(headers, True)[2]

    return {
        "target": url,
        "final_url": main["final_url"],
        "status": main["status"],
        "scanned_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "redirect_chain": main["chain"],
        "tls": tls,
        "headers": {k: v for k, v in headers.items()},
        "cookies": cookies,
        "forms": check_forms(main["body"])[2],
        "oauth": check_oauth(main["body"])[2],
        "path_probes": path_results,
        "findings": findings,
        "positives": positives,
        "summary": summary,
        "body_title": (re.search(r"<title[^>]*>(.*?)</title>", main["body"].decode("utf-8", errors="replace"), flags=re.I | re.S) or [None, ""])[1].strip(),
    }
