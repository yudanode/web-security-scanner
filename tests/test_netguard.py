import ipaddress
import os
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from webaudit import netguard


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.path == "/redirect-internal":
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:1/internal")
            self.end_headers()
            return
        if self.path == "/redirect-ok":
            self.send_response(302)
            self.send_header("Location", "/final")
            self.end_headers()
            return
        body = b"<html><head><title>Local Test</title></head><body>ok</body></html>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture()
def local_server(monkeypatch):
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    monkeypatch.setenv("WEBAUDIT_ALLOW_LOCALHOST", "1")
    monkeypatch.setenv("WEBAUDIT_ALLOWED_PORTS", f"80,443,{port}")
    monkeypatch.setenv("WEBAUDIT_REQUEST_INTERVAL", "0")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture()
def local_tls_server(tmp_path, monkeypatch):
    import ssl
    import subprocess

    cert = tmp_path / "cert.pem"
    key = tmp_path / "key.pem"
    subprocess.run(
        [
            "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
            "-keyout", str(key), "-out", str(cert), "-days", "1",
            "-subj", "/CN=127.0.0.1",
            "-addext", "subjectAltName=IP:127.0.0.1",
        ],
        check=True,
        capture_output=True,
    )

    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    server.socket = context.wrap_socket(server.socket, server_side=True)

    permissive = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    permissive.check_hostname = False
    permissive.verify_mode = ssl.CERT_NONE
    monkeypatch.setattr(netguard.ssl, "create_default_context", lambda *a, **k: permissive)
    monkeypatch.setenv("WEBAUDIT_ALLOW_LOCALHOST", "1")
    monkeypatch.setenv("WEBAUDIT_ALLOWED_PORTS", f"80,443,{port}")
    monkeypatch.setenv("WEBAUDIT_REQUEST_INTERVAL", "0")

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"https://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/",
        "file:///etc/passwd",
        "http://user:pass@example.com/",
        "http://example.com:22/",
        "not-a-url",
        "http:///nohost",
    ],
)
def test_validate_url_rejects(url):
    with pytest.raises(netguard.TargetRejectedError):
        netguard.validate_url(url)


def test_validate_url_accepts_public_https():
    parsed = netguard.validate_url("https://example.com/path?q=1")
    assert parsed.hostname == "example.com"


@pytest.mark.parametrize(
    "address",
    ["127.0.0.1", "10.0.0.1", "192.168.1.10", "169.254.169.254", "::1", "fd00::1", "224.0.0.1"],
)
def test_private_and_reserved_addresses_blocked(address, monkeypatch):
    monkeypatch.delenv("WEBAUDIT_ALLOW_LOCALHOST", raising=False)

    def fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port))]

    monkeypatch.setattr(netguard.socket, "getaddrinfo", fake_getaddrinfo)
    with pytest.raises(netguard.TargetRejectedError):
        netguard.resolve_target("target.example", 443)


def test_public_address_allowed(monkeypatch):
    def fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    monkeypatch.setattr(netguard.socket, "getaddrinfo", fake_getaddrinfo)
    assert netguard.resolve_target("example.com", 443) == ["93.184.216.34"]


def test_localhost_needs_explicit_opt_in(monkeypatch):
    def fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]

    monkeypatch.setattr(netguard.socket, "getaddrinfo", fake_getaddrinfo)
    monkeypatch.delenv("WEBAUDIT_ALLOW_LOCALHOST", raising=False)
    with pytest.raises(netguard.TargetRejectedError):
        netguard.resolve_target("127.0.0.1", 80)

    monkeypatch.setenv("WEBAUDIT_ALLOW_LOCALHOST", "1")
    assert netguard.resolve_target("127.0.0.1", 80) == ["127.0.0.1"]


def test_mixed_resolution_blocked_when_any_address_forbidden(monkeypatch):
    def fake_getaddrinfo(host, port, *args, **kwargs):
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port)),
        ]

    monkeypatch.setattr(netguard.socket, "getaddrinfo", fake_getaddrinfo)
    monkeypatch.delenv("WEBAUDIT_ALLOW_LOCALHOST", raising=False)
    with pytest.raises(netguard.TargetRejectedError):
        netguard.resolve_target("rebind.example", 443)


def test_ipv4_mapped_loopback_blocked(monkeypatch):
    monkeypatch.delenv("WEBAUDIT_ALLOW_LOCALHOST", raising=False)
    ip = ipaddress.ip_address("::ffff:127.0.0.1")
    assert not netguard._is_permitted(ip)


def test_engine_blocks_lan_target(monkeypatch):
    from webaudit import engine

    monkeypatch.delenv("WEBAUDIT_ALLOW_LOCALHOST", raising=False)
    with pytest.raises(netguard.TargetRejectedError):
        engine.run_audit("http://192.168.0.10/", timeout=1, include_path_probe=False)


def test_engine_rejects_redirect_to_forbidden_destination(local_server, monkeypatch):
    from webaudit import engine

    monkeypatch.setenv("WEBAUDIT_ALLOW_LOCALHOST", "1")
    monkeypatch.setenv("WEBAUDIT_REQUEST_INTERVAL", "0")
    response = engine.fetch(f"{local_server}/redirect-internal", timeout=2)
    assert response["redirect_rejected"]["url"].startswith("http://127.0.0.1:1")
    assert response["final_url"].endswith("/redirect-internal")


def test_engine_follows_allowed_redirect(local_server, monkeypatch):
    from webaudit import engine

    monkeypatch.setenv("WEBAUDIT_ALLOW_LOCALHOST", "1")
    monkeypatch.setenv("WEBAUDIT_REQUEST_INTERVAL", "0")
    response = engine.fetch(f"{local_server}/redirect-ok", timeout=2)
    assert response["status"] == 200
    assert response["final_url"].endswith("/final")


def test_audit_runs_against_local_server_without_path_probe(local_tls_server, monkeypatch):
    from webaudit import engine

    data = engine.run_audit(local_tls_server + "/", timeout=2, include_path_probe=False)
    assert data["status"] == 200
    assert data["path_probes"] == []
    assert data["summary"]["total"] == len(data["findings"])
    assert data["body_title"] == "Local Test"


def test_path_probe_opt_in_returns_results(local_tls_server, monkeypatch):
    from webaudit import engine

    data = engine.run_audit(local_tls_server + "/", timeout=2, include_path_probe=True)
    assert len(data["path_probes"]) == len(engine.PROBE_PATHS)
