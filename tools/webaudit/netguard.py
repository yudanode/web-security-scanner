from __future__ import annotations

import http.client
import ipaddress
import os
import socket
import ssl
import threading
import time
from urllib.parse import SplitResult, urlsplit

DEFAULT_PORTS = {80, 443}
DEFAULT_REQUEST_INTERVAL = 0.15


class TargetRejectedError(ValueError):
    """Target atau tujuan redirect ditolak oleh kebijakan jaringan."""


def _env_flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def localhost_allowed() -> bool:
    """Localhost hanya untuk konfigurasi testing yang eksplisit."""
    return _env_flag("WEBAUDIT_ALLOW_LOCALHOST", False)


def allowed_ports() -> set[int]:
    raw = os.environ.get("WEBAUDIT_ALLOWED_PORTS", "")
    ports = {int(part) for part in raw.replace(";", ",").split(",") if part.strip().isdigit()}
    return ports or set(DEFAULT_PORTS)


def validate_url(url: str) -> SplitResult:
    try:
        parsed = urlsplit(url)
    except ValueError as exc:
        raise TargetRejectedError("URL tidak dapat diparse.") from exc

    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        raise TargetRejectedError("Hanya skema HTTP dan HTTPS yang diizinkan.")
    if not parsed.hostname:
        raise TargetRejectedError("URL harus memiliki host yang valid.")
    if parsed.username is not None or parsed.password is not None:
        raise TargetRejectedError("URL dengan kredensial tertanam ditolak.")
    try:
        port = parsed.port
    except ValueError as exc:
        raise TargetRejectedError("Port pada URL tidak valid.") from exc
    if port is None:
        port = 443 if scheme == "https" else 80
    if port not in allowed_ports():
        raise TargetRejectedError(f"Port {port} tidak termasuk port yang diizinkan.")
    return parsed


def effective_port(parsed: SplitResult) -> int:
    if parsed.port is not None:
        return parsed.port
    return 443 if parsed.scheme.lower() == "https" else 80


def _is_permitted(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if ip.is_loopback:
        return localhost_allowed()
    if (
        ip.is_private
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    ):
        return False
    return ip.is_global


def resolve_target(host: str, port: int) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise TargetRejectedError(f"Host {host} tidak dapat di-resolve.") from exc

    addresses: list[str] = []
    for info in infos:
        address = info[4][0]
        if address not in addresses:
            addresses.append(address)
    if not addresses:
        raise TargetRejectedError(f"Host {host} tidak memiliki alamat IP.")

    for address in addresses:
        ip = ipaddress.ip_address(address)
        if not _is_permitted(ip):
            raise TargetRejectedError(
                f"Alamat tujuan {address} dilarang oleh kebijakan jaringan."
            )
    return addresses


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Koneksi TLS yang menyambung ke IP tervalidasi, bukan hasil resolusi baru."""

    def __init__(
        self,
        connect_host: str,
        port: int,
        server_hostname: str,
        timeout: float,
        context: ssl.SSLContext,
    ) -> None:
        super().__init__(connect_host, port, timeout=timeout, context=context)
        self._connect_host = connect_host
        self._server_hostname = server_hostname

    def connect(self) -> None:
        sock = socket.create_connection(
            (self._connect_host, self.port), timeout=self.timeout
        )
        try:
            self.sock = self._context.wrap_socket(
                sock, server_hostname=self._server_hostname
            )
        except Exception:
            sock.close()
            raise


_pace_lock = threading.Lock()
_last_request_at = 0.0


def pace_requests() -> None:
    global _last_request_at
    raw = os.environ.get("WEBAUDIT_REQUEST_INTERVAL", "")
    try:
        interval = max(0.0, float(raw)) if raw else DEFAULT_REQUEST_INTERVAL
    except ValueError:
        interval = DEFAULT_REQUEST_INTERVAL
    with _pace_lock:
        wait = _last_request_at + interval - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_request_at = time.monotonic()


def open_connection(url: str, timeout: float) -> tuple[http.client.HTTPConnection, str]:
    """Buka koneksi ke alamat yang sudah divalidasi beserta nilai header Host."""
    parsed = validate_url(url)
    port = effective_port(parsed)
    address = resolve_target(parsed.hostname, port)[0]
    pace_requests()
    if parsed.scheme.lower() == "https":
        context = ssl.create_default_context()
        connection: http.client.HTTPConnection = PinnedHTTPSConnection(
            address, port, parsed.hostname, timeout, context
        )
    else:
        connection = http.client.HTTPConnection(address, port, timeout=timeout)
    return connection, parsed.netloc


def tls_socket(
    host: str, port: int, timeout: float, context: ssl.SSLContext
) -> ssl.SSLSocket:
    address = resolve_target(host, port)[0]
    pace_requests()
    sock = socket.create_connection((address, port), timeout=timeout)
    try:
        return context.wrap_socket(sock, server_hostname=host)
    except Exception:
        sock.close()
        raise
