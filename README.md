# AI-TOOLS — Cybersecurity Web Audit Platform

Antarmuka web untuk menjalankan **WebAudit** (engine audit keamanan pasif Python yang sudah ada) dari browser: masukkan URL, jalankan audit, lihat temuan aktual, minta narasi AI secara opsional, lalu unduh laporan **DOCX** dan data teknis **JSON**.

Aplikasi ini adalah lapisan web + orkestrasi. Seluruh pemeriksaan teknis, skor, dan generator laporan tetap berasal dari `tools/webaudit/`.

> **Status:** tahap implementasi inti (audit + SSRF + laporan + AI opsional). **Autentikasi/role belum ada** — aplikasi hanya boleh dijalankan di jaringan internal/VPN seperti diwajibkan PRD.

---

## Daftar Isi

1. [Fitur](#1-fitur)
2. [Arsitektur Sistem](#2-arsitektur-sistem)
3. [Alur Sistem](#3-alur-sistem)
4. [Peta Modul](#4-peta-modul)
5. [Model Data](#5-model-data)
6. [Keamanan](#6-keamanan)
7. [Menjalankan Aplikasi](#7-menjalankan-aplikasi)
8. [Konfigurasi](#8-konfigurasi)
9. [Endpoint HTTP](#9-endpoint-http)
10. [Laporan DOCX](#10-laporan-docx)
11. [Pengujian](#11-pengujian)
12. [Batasan dan Roadmap](#12-batasan-dan-roadmap)

---

## 1. Fitur

| Kemampuan | Status |
| --- | --- |
| Form audit dengan validasi backend | Tersedia |
| Eksekusi audit pasif via `run_audit()` | Tersedia |
| Proteksi SSRF pada semua request keluar | Tersedia |
| Halaman hasil: skor, grade, severity, temuan rinci, bukti | Tersedia |
| Riwayat audit + dashboard ringkasan | Tersedia |
| Unduh laporan DOCX (`build_report()`) | Tersedia |
| Unduh data teknis JSON | Tersedia |
| Analisis AI opsional, manual | Tersedia (butuh CLI `cmd` di runtime) |
| Retensi otomatis 30 hari + hapus manual | Tersedia |
| Dark/Light mode tersimpan di browser | Tersedia |
| Login Admin/Analis, CSRF, manajemen pengguna | **Belum** (lihat §12) |

---

## 2. Arsitektur Sistem

**Modular monolith**: satu proses aplikasi, satu database, satu reverse proxy. Tidak ada microservice, message broker, atau worker terdistribusi.

```text
                        ┌──────────────────────────────┐
   Browser (HTMX/JS)    │  Nginx  (nginx:stable-alpine) │
   http://localhost:8080│  127.0.0.1:8080 → app:8000    │
                        └───────────────┬──────────────┘
                                        │ HTTP reverse proxy
                        ┌───────────────▼──────────────┐
                        │  FastAPI (app.main:app)      │
                        │  Jinja2 + HTMX + static/css  │
                        │  ─────────────────────────   │
                        │  routes  →  services         │
                        │              ├─ worker pool   │
                        │              ├─ SQLite        │
                        │              └─ ai_service   │
                        └───────┬──────────────┬───────┘
                                │              │
                    ┌───────────▼───┐   ┌──────▼────────────────┐
                    │ WebAudit      │   │ Persistent volume     │
                    │ engine.py     │   │ ./data                │
                    │ netguard.py   │   │  ├ ai-tools.db        │
                    │ report.py     │   │  ├ audits/<id>.json   │
                    │ (tools/)      │   │  └ reports/<id>.docx  │
                    └───────┬───────┘   └───────────────────────┘
                            │ HTTPS (IP tervalidasi)
                            ▼
                   Target website milik pengguna
```

**Komponen**

| Lapisan | Teknologi | Peran |
| --- | --- | --- |
| Reverse proxy | Nginx | Satu titik masuk, meneruskan ke app |
| Web framework | FastAPI + Uvicorn | Routing, validasi, template |
| UI | Jinja2, HTMX, CSS design system | Server-rendered; polling status via HTMX |
| Orkestrasi | `app/services.py` | Antrean, worker pool, status, retensi |
| Database | SQLite (WAL) | Metadata audit, status, path hasil/laporan |
| Scanner | `tools/webaudit/engine.py` | Sumber kebenaran pemeriksaan teknis |
| Network guard | `tools/webaudit/netguard.py` | Kebijakan tujuan & anti-rebinding |
| Report | `tools/webaudit/report.py` | Generator DOCX `build_report()` |
| AI (opsional) | `tools/webaudit/ai.py` + `cmd -p` | Narasi; tidak menambah temuan |

**Pemisahan tanggung jawab**

- Route hanya: validasi input → panggil service → render/redirect.
- Logika scanner tidak disalin ke route; `app/scanner.py` adalah adapter tipis.
- Audit tidak berjalan di dalam request-response; dijadwalkan ke worker.
- Kegagalan audit, AI, dan pembuatan laporan ditangani terpisah.

---

## 3. Alur Sistem

### 3.1 Audit (utama)

```text
1. GET  /audits/new        → form
2. POST /audits            → validate_target()
                             ├── gagal kebijakan  → 400 + pesan
                             └── ok → INSERT status=queued → 303 /audits/{id}
3. Worker mengambil job    → status=running
                             └── run_audit(target)
                                 ├── netguard: validasi URL + resolusi + pin IP
                                 ├── fetch utama + redirect (divalidasi ulang)
                                 ├── TLS, header, cookie, form, OAuth
                                 └── probe path (hanya jika dipilih user)
4. Hasil disimpan          → data/audits/{id}.json  → status=completed + skor
5. GET  /audits/{id}       → halaman hasil
   GET  /audits/{id}/status→ fragmen HTMX; reload saat selesai
6. Unduh DOCX/JSON         → dibuat dari hasil, disajikan
```

Status audit: `queued → running → completed | failed`.

### 3.2 Analisis AI (opsional, manual)

```text
1. POST /audits/{id}/ai    → hanya untuk audit completed
2. status ai=running       → job masuk antrean AI
3. ai_service.narrate()    → cmd -p, prompt + data audit
                             └── output divalidasi skema
4. Sukses → simpan kunci "ai" di JSON hasil, hapus DOCX cache
   Gagal  → ai_status=failed + pesan; hasil teknis & unduhan tetap utuh
```

Skema wajib: `executive_summary` (string), `key_risks` (list), `recommendations` (list). Output malformed/kosong ditolak.

### 3.3 Retensi

- Audit & laporan lebih tua dari **30 hari** dihapus otomatis oleh sweeper (default tiap 60 menit).
- Admin/pengguna dapat menghapus audit manual; audit yang sedang `running` ditolak (409).
- Saat aplikasi start, audit `queued`/`running` dijadwalkan ulang; analisis AI yang terhenti ditandai `failed` karena tidak dapat dilanjutkan.

---

## 4. Peta Modul

```text
AI-TOOLS/
├── app/
│   ├── main.py             Routing, lifespan, render, unduhan
│   ├── services.py         Antrean, worker pool, status, retensi, laporan
│   ├── scanner.py          Adapter tipis → tools/webaudit
│   ├── ai_service.py       Panggilan AI + validasi skema
│   ├── db.py               Koneksi SQLite, skema, migrasi kolom
│   ├── templates/          base.html, pages/, partials/, macros/
│   ├── static/
│   │   ├── css/site.css    Design system (dark/light, komponen)
│   │   └── js/             app.js (tema/nav/form), htmx.min.js
│   └── requirements.txt
├── tools/webaudit/         Engine lama (dipertahankan)
│   ├── engine.py           Pemeriksaan & temuan
│   ├── netguard.py         Kebijakan jaringan/SSRF
│   ├── report.py           Generator DOCX
│   ├── ai.py               Integrasi CLI AI
│   └── cli.py              CLI lama tetap berfungsi
├── tests/                  60 tes (pytest)
├── nginx/nginx.conf
├── Dockerfile              Multi-stage: Tailwind build + runtime
├── docker-compose.yml      app + nginx
├── .env.example
├── PRD.md                  Kebutuhan produk
└── AGENTS.md               Aturan kerja agen
```

---

## 5. Model Data

SQLite di `./data/ai-tools.db` (mode WAL). Satu tabel; temuan disimpan sebagai JSON terikat audit.

```sql
audits
  id, target, include_path_probe, status,
  created_at, started_at, finished_at, error,
  score, grade, rating, total_findings, counts_json,
  result_path, report_path, report_generated_at,
  ai_status, ai_error, ai_requested_at, ai_finished_at
```

- `MIGRATIONS` di `app/db.py` menambahkan kolom baru pada database versi sebelumnya (idempoten saat start).
- Artefak: `data/audits/<id>.json` (hasil lengkap + `ai` bila ada), `data/reports/<id>.docx`.
- Nama unduhan: `Laporan-Audit-<host>-<YYYY-MM-DD>.docx` (JSON mengikuti nama yang sama).

---

## 6. Keamanan

### 6.1 Instance & akses

- Nginx hanya bind ke `127.0.0.1:8080`; app tidak mengekspos port ke host.
- Deployment awal wajib di jaringan internal/VPN (PRD §10.4, §11).
- **Belum ada autentikasi.** Jangan buka ke jaringan yang tidak dipercaya.

### 6.2 Kebijakan SSRF (`tools/webaudit/netguard.py`)

Diterapkan pada **setiap** request keluar: request utama, setiap redirect, probe path, dan probe TLS.

- Hanya skema `http`/`https`; menolak URL malformed, kredensial tertanam, dan port di luar kebijakan.
- Host di-resolve lebih dulu; **semua** alamat harus lolos. Diblokir: loopback, private, link-local, multicast, reserved, unspecified, termasuk IPv4-mapped IPv6.
- Koneksi dibuat ke **IP tervalidasi** dengan Host header eksplisit → mitigasi DNS rebinding.
- Redirect divalidasi ulang sebelum diikuti; tujuan terlarang dihentikan dan dilaporkan sebagai `NET-01`.
- Batas: body 300 KB, maksimal 6 redirect, jeda request (`WEBAUDIT_REQUEST_INTERVAL`).
- Localhost hanya via `WEBAUDIT_ALLOW_LOCALHOST=1` (testing terisolasi, default mati).

### 6.3 Data tak tepercaya

- Konten target (judul, bukti, header) di-escape oleh Jinja2; diuji dengan payload `<script>`/`<img onerror>`.
- AI menerima hanya ringkasan minimal data dan diperlakukan sebagai suplemen; tidak dapat mengubah temuan.
- Secret hanya lewat environment variable; tidak ditulis ke log/laporan.

### 6.4 Batas eksekusi

| Batas | Variabel | Default |
| --- | --- | --- |
| Audit bersamaan | `AI_TOOLS_MAX_CONCURRENT_AUDITS` | 2 |
| Audit menunggu | `AI_TOOLS_MAX_QUEUED_AUDITS` | 20 |
| Analisis AI bersamaan | `AI_TOOLS_MAX_CONCURRENT_AI` | 1 |
| Interval sweeper retensi | `AI_TOOLS_RETENTION_SWEEP_MINUTES` | 60 |

Antrean penuh → 429 dengan pesan jelas, bukan penumpukan thread.

---

## 7. Menjalankan Aplikasi

### 7.1 Docker Compose (cara utama)

```bash
cd AI-TOOLS
cp .env.example .env          # opsional, sesuaikan
docker compose up -d --build  # tunggu sampai selesai, jangan Ctrl+C
docker compose ps             # app & nginx harus "Up (healthy)"
```

Buka **http://localhost:8080**.

```bash
docker compose logs -f app    # log aplikasi
docker compose logs -f nginx  # log proxy
docker compose down           # berhenti (data di ./data tetap)
```

Catatan: nginx menunggu app lolos healthcheck; bila nginx tidak muncul, periksa `docker compose logs app`.

### 7.2 Tanpa Docker (pengembangan)

```bash
python3 -m venv .venv
.venv/bin/pip install -r app/requirements.txt
AI_TOOLS_DATA_DIR=./data PYTHONPATH=.:tools \
  .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### 7.3 CLI lama (tetap berfungsi)

```bash
PYTHONPATH=tools .venv/bin/python -m webaudit.cli https://contoh.com/ \
  --client "Nama Organisasi" --out-dir tools/webaudit/hasil
```

---

## 8. Konfigurasi

| Variabel | Default | Keterangan |
| --- | --- | --- |
| `AI_TOOLS_DATA_DIR` | `./data` (`/app/data` di image) | Lokasi SQLite & artefak |
| `WEBAUDIT_ALLOW_LOCALHOST` | `0` | Izinkan target localhost (testing saja) |
| `WEBAUDIT_ALLOWED_PORTS` | `80,443` | Port tujuan yang diizinkan |
| `WEBAUDIT_REQUEST_INTERVAL` | `0.15` | Jeda minimal antar request (detik) |
| `AI_TOOLS_MAX_CONCURRENT_AUDITS` | `2` | Worker audit |
| `AI_TOOLS_MAX_QUEUED_AUDITS` | `20` | Batas antrean |
| `AI_TOOLS_MAX_CONCURRENT_AI` | `1` | Worker AI |
| `AI_TOOLS_RETENTION_SWEEP_MINUTES` | `60` | Interval pembersihan |
| `AI_TOOLS_ORGANIZATION` | kosong | Identitas organisasi di laporan |
| `AI_TOOLS_REPORT_AUTHOR` | `Tim Keamanan Informasi` | Penyusun laporan |
| `AI_TOOLS_REPORT_CLASSIFICATION` | `CONFIDENTIAL` | Klasifikasi dokumen |

---

## 9. Endpoint HTTP

| Method | Path | Fungsi |
| --- | --- | --- |
| GET | `/` | Dashboard ringkasan |
| GET | `/audits/new` | Form audit baru |
| POST | `/audits` | Validasi + jadwalkan audit (400/429) |
| GET | `/audits` | Riwayat audit |
| GET | `/audits/{id}` | Hasil audit |
| GET | `/audits/{id}/status` | Fragmen status (HTMX) |
| POST | `/audits/{id}/ai` | Minta analisis AI (manual) |
| POST | `/audits/{id}/delete` | Hapus audit + artefak |
| GET | `/audits/{id}/report.docx` | Unduh laporan DOCX |
| GET | `/audits/{id}/result.json` | Unduh data teknis |
| GET | `/reports` | Daftar laporan |
| GET | `/users`, `/settings` | Halaman administrasi/preferensi |
| GET | `/health` | Healthcheck |

---

## 10. Laporan DOCX

Dihasilkan oleh `build_report()` lama tanpa bergantung pada AI. Struktur dokumen:

1. **Cover** — nomor dokumen otomatis (`AUD-<tanggal>-<host>`), organisasi, target, tanggal, peringkat risiko, klasifikasi, penyusun, versi.
2. **Kontrol Dokumen** — metadata dokumen dan riwayat revisi.
3. **Daftar Isi** — field TOC Word.
4. **1. Ringkasan Eksekutif** — ringkasan, sebaran temuan dengan proporsi, catatan analisis tambahan (AI) bila ada.
5. **2. Ruang Lingkup dan Metodologi** — metodologi, batasan, dasar pelaksanaan.
6. **3. Ringkasan Temuan** — tabel ID, temuan, keparahan, kategori.
7. **4. Temuan Rinci** — deskripsi, bukti (monospace), dampak, rekomendasi per temuan.
8. **5. Rencana Perbaikan Berprioritas** — dari data engine; rekomendasi AI di subbagian terpisah.
9. **6. Lampiran Teknis** — informasi target, rantai redirect, header, TLS, cookie, form/OAuth, probe path, hal baik, batasan.

**Gaya dokumen:** korporat monokrom — hanya tinta `#1A1A1A`, grafit, dan abu-abu netral; tanpa blok warna severity. Tabel bergaris tipis dengan header berulang antar halaman, header/footer konsisten (judul + klasifikasi, nomor halaman), dan seluruh `themeColor` bawaan template Word dihapus agar warna tidak bergantung tema pembaca.

- Interpretasi AI selalu diberi label eksplisit sebagai bukan bukti teknis.
- Rekomendasi per-temuan tetap ada meski AI mati/gagal.
- Bila narasi AI ditambahkan, cache DOCX dihapus dan dibuat ulang agar memuat narasi.
- Identitas organisasi, penyusun, dan klasifikasi dapat dikonfigurasi via env.
- Bukti teknis tidak dipotong diam-diam.

**Skor:** penalti Kritis 30, Tinggi 15, Sedang 7, Rendah 3, Info 0 → skor 0–100, grade A–F, peringkat risiko.

---

## 11. Pengujian

```bash
.venv/bin/python -m pytest tests -q     # 60 passed
```

| Berkas | Cakupan |
| --- | --- |
| `tests/test_netguard.py` | Validasi URL, blokir privat/loopback/multicast, DNS rebinding, redirect terlarang, TLS lokal |
| `tests/test_web.py` | Route, validasi, otorisasi unduhan, escaping, retensi, DOCX/JSON |
| `tests/test_workers.py` | Skema AI, antrean penuh, batas worker, restart worker, sweeper retensi |

Tes memakai server lokal/TLS buatan sendiri dan mock — **tidak** memindai situs publik.

---

## 12. Batasan dan Roadmap

**Belum diimplementasikan**

- Login username/password, role Admin/Analis, otorisasi per audit (PRD FR-01).
- CSRF protection, session management.
- Manajemen pengguna dan halaman Pengaturan untuk identitas organisasi.
- Rate limit per pengguna, PDF export.
- Download/unduhan saat ini belum diperiksa terhadap kepemilikan audit (mengikuti belum adanya auth).

**Risiko yang diketahui**

- Tanpa auth, siapa pun yang dapat menjangkau port 8080 dapat menjalankan audit.
- Analisis AI memerlukan binary `cmd` di runtime. Image belum menyertakannya; tombol menampilkan pesan jelas dan hasil teknis tetap lengkap.
- Plan Command Code **Go** tidak termasuk Provider API; integrasi AI memakai CLI, bukan endpoint API.

**Urutan yang disarankan**

1. Autentikasi + role + otorisasi unduhan.
2. CSRF & hardening session.
3. `cmd` di image untuk AI (atau provider API yang disetujui).
4. Halaman Pengaturan & tes tema terang/gelap menyeluruh.
5. PDF export.

---

## Referensi

- `PRD.md` — kebutuhan produk & kriteria penerimaan.
- `AGENTS.md` — aturan kerja, batas perubahan, dan persyaratan keamanan.
- `tools/webaudit/README.md` — detail engine, CLI, dan proteksi SSRF.

> **Etika:** gunakan hanya pada aset milik Anda atau yang Anda berwenang uji. Audit ini pasif dan tidak menggantikan penetration test menyeluruh.
