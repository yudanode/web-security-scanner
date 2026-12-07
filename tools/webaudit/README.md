# WebAudit — Audit Keamanan Web Pasif + Laporan Word

Mengaudit keamanan permukaan sebuah website secara **pasif** (black-box, tanpa kredensial dan tanpa eksploitasi), lalu menghasilkan **laporan Word (.docx) berformat profesional** beserta ringkasan JSON.

## Fitur

- Transport: TLS 1.2/1.3, cipher, sertifikat, penolakan TLS 1.0/1.1, redirect HTTP→HTTPS.
- Header keamanan: HSTS, CSP, X-Frame-Options, nosniff, Referrer-Policy, Permissions-Policy, kebocoran versi.
- Cookie: Secure, HttpOnly, SameSite, cakupan Domain.
- Formulir: deteksi token anti-CSRF pada form POST.
- OAuth: redirect_uri HTTPS dan parameter state.
- Probe non-intrusif berkas sensitif (`.env`, `.git/config`, `security.txt`, dsb.).
- Skor 0–100 + grade A–F + peringkat risiko.
- Laporan DOCX: cover, kontrol dokumen, daftar isi, ringkasan eksekutif, metodologi, temuan rinci, roadmap perbaikan, lampiran teknis.
- Opsional: narasi ringkasan eksekutif & rekomendasi dibuat oleh model via `cmd -p` (Command Code headless).

## Prasyarat

- Python 3.10+
- `python-docx` (lihat `requirements.txt`)
- Opsional untuk `--ai`: CLI `cmd` (Command Code) yang sudah login atau `COMMAND_CODE_API_KEY` aktif.

```bash
python3 -m venv .venv
.venv/bin/pip install -r tools/webaudit/requirements.txt
```

## Penggunaan

```bash
PYTHONPATH=tools .venv/bin/python -m webaudit.cli https://contoh.com/ \
  --client "Nama Organisasi" \
  --author "Tim Keamanan" \
  --out-dir tools/webaudit/hasil
```

Dengan narasi AI:

```bash
PYTHONPATH=tools .venv/bin/python -m webaudit.cli https://contoh.com/ --ai
```

Opsi penting:

| Opsi | Keterangan |
| --- | --- |
| `--out-dir` | Direktori keluaran (default `tools/webaudit/hasil`) |
| `--ai` | Buat ringkasan & rekomendasi lewat `cmd -p` |
| `--ai-timeout` | Timeout panggilan AI (detik) |
| `--no-path-probe` | Lewati probing berkas sensitif |
| `--timeout` | Timeout per request HTTP |
| `--no-json` | Jangan menulis ringkasan JSON |
| `--client`, `--author`, `--classification`, `--title` | Metadata dokumen |

Keluaran: `tools/webaudit/hasil/audit-<host>-<timestamp>.docx` dan `.json`.

## Dipakai dari backend web (GUI)

Modul ini bisa diimpor langsung oleh backend (FastAPI/Flask), tidak harus via CLI:

```python
from webaudit import run_audit, build_report

data = run_audit("https://contoh.com/", timeout=15)
path = build_report(data, "tools/webaudit/hasil/laporan.docx", {"client": "Contoh"})
```

`run_audit` mengembalikan dict (temuan, skor, header, TLS, cookie) yang bisa langsung dikirim sebagai JSON ke frontend, dan `build_report` menghasilkan DOCX untuk diunduh.

## Catatan etika

Gunakan hanya pada sistem yang Anda miliki atau telah mendapat izin tertulis. Audit ini pasif; tidak menggantikan pengujian penetrasi menyeluruh.

## Proteksi SSRF

Seluruh request keluar engine (permintaan utama, setiap redirect, probe path, dan probe TLS) melewati `netguard.py`:

- Hanya skema HTTP/HTTPS, tanpa kredensial tertanam, dan port 80/443 (atau `WEBAUDIT_ALLOWED_PORTS`).
- Host di-resolve lebih dulu; setiap alamat IP wajib lolos kebijakan. Loopback, private, link-local, multicast, reserved, dan unspecified diblokir.
- Koneksi dibuat ke alamat IP yang sudah divalidasi (pin), bukan hasil resolusi baru, sehingga mitigasi DNS rebinding berlaku.
- Setiap tujuan redirect divalidasi ulang sebelum diikuti; redirect terlarang dihentikan dan dicatat sebagai temuan `NET-01`.
- Localhost hanya diizinkan via `WEBAUDIT_ALLOW_LOCALHOST=1` (konfigurasi testing terisolasi, nonaktif default).
- Request dibatasi jeda minimal `WEBAUDIT_REQUEST_INTERVAL`, ukuran body 300 KB, maksimal 6 redirect.

Pengujian: `python -m pytest tests -q`.

