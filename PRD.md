# Product Requirements Document (PRD)
# Cybersecurity Web Audit Platform

| Informasi | Nilai |
|---|---|
| Nama produk | Cybersecurity Web Audit Platform |
| Nama proyek | AI-TOOLS |
| Dokumen | Product Requirements Document |
| Versi | 0.1 — Draft |
| Bahasa aplikasi dan laporan | Bahasa Indonesia |
| Status | Draft untuk ditinjau dan disepakati |
| Persiapan infrastruktur berikutnya | Lokal menggunakan Docker Compose dan Nginx |
| Deployment berikutnya | VPS Linux, setelah hardening dan pengujian |

---

## 1. Product Overview

Cybersecurity Web Audit Platform adalah aplikasi web untuk menjalankan pemeriksaan keamanan website secara pasif melalui antarmuka browser. Pengguna memasukkan URL website, memulai audit, melihat hasil pemeriksaan, menganalisis temuan dengan bantuan AI secara opsional, lalu menghasilkan laporan audit dalam format Microsoft Word (.docx) dan JSON.

Aplikasi merupakan antarmuka web dan lapisan orkestrasi untuk mesin audit Python yang sudah tersedia pada `tools/webaudit/`. Pengembangan harus memanfaatkan mesin, pemeriksaan, dan generator laporan yang sudah ada. Tidak boleh dibuat scanner kedua dengan fungsi yang sama.

Produk versi pertama ditujukan untuk penggunaan internal/pribadi atau tim kecil dan hanya dapat diakses melalui jaringan internal/VPN. Persiapan infrastruktur lokal berikutnya menggunakan Docker Compose dan Nginx agar dapat dipindahkan ke VPS Linux setelah hardening dan pengujian. Docker Compose dan Nginx adalah tahap persiapan infrastruktur; keduanya tidak berarti aplikasi web sudah diimplementasikan atau aman untuk menerima audit.

## 2. Background and Problem Statement

Saat ini WebAudit sudah dapat dijalankan melalui CLI dan memiliki kemampuan pemeriksaan keamanan pasif serta pembuatan laporan DOCX dan JSON. Penggunaan melalui terminal kurang praktis bagi pengguna yang ingin menjalankan audit, memantau hasil, dan mengelola laporan melalui satu antarmuka.

Masalah yang ingin diselesaikan:
- Pengguna harus menjalankan perintah terminal untuk memulai audit.
- Hasil audit belum disajikan melalui dashboard web.
- Belum tersedia alur web terpadu dari input URL sampai unduhan laporan.
- Riwayat audit dan hasilnya belum dikelola melalui antarmuka aplikasi.

## 3. Product Vision

Menyediakan aplikasi web audit keamanan yang sederhana, profesional, mudah digunakan, dan berfokus pada alur:

**Masukkan URL → Jalankan Audit → Lihat Temuan → Analisis AI (opsional) → Generate Laporan → Download.**

Antarmuka harus memudahkan pekerjaan tanpa menambah kompleksitas yang tidak diperlukan.

## 4. Objectives

### 4.1 Tujuan utama
1. Menyediakan form input URL website melalui browser.
2. Menjalankan mesin `tools/webaudit/engine.py` dari backend web.
3. Menampilkan status dan hasil audit dengan jelas.
4. Menyediakan analisis AI sebagai fitur pendukung yang dapat digunakan secara opsional.
5. Menghasilkan laporan DOCX profesional berbahasa Indonesia dan menyediakan ekspor JSON.
6. Menyimpan data audit dan riwayat secara lokal.

### 4.2 Bukan tujuan versi pertama
- Menjadi platform penetration testing.
- Melakukan eksploitasi, brute force, fuzzing agresif, atau pengujian aktif.
- Menjadi layanan SaaS multi-tenant atau platform komersial dengan billing.
- Menyediakan integrasi SSO eksternal.
- Membangun scanner baru yang menduplikasi WebAudit.
- Menambahkan banyak modul keamanan yang belum disepakati.
- Menyediakan sistem distributed scanning atau orkestrasi cluster.

## 5. Target Users and Roles

Target awal adalah pemilik/pengelola aplikasi dan tim internal kecil.

Role awal yang direncanakan:
- **Admin:** masuk dengan username/password, mengelola pengguna, serta melihat dan mengelola seluruh audit dan laporan. Admin dapat menghapus audit dan laporan secara manual.
- **Analis:** masuk dengan username/password, membuat audit, melihat audit yang diizinkan untuknya, menjalankan analisis AI secara manual, dan menghasilkan laporan.

Terapkan autentikasi dan otorisasi role secara konsisten. Jangan menyimpan kredensial default di source code. Jangan menambahkan sistem organisasi, tenant, atau permission matrix kompleks pada versi pertama. Cakupan audit yang dapat dilihat Analis harus mengikuti hak akses yang ditetapkan.

## 6. Product Scope and Functional Requirements

### FR-01 — Authentication
- Aplikasi menyediakan login username/password untuk role Admin dan Analis.
- Password disimpan menggunakan password hashing yang sesuai, bukan plaintext.
- Sesi pengguna dikelola secara aman.
- Admin dapat mengelola pengguna dan memiliki akses ke seluruh audit serta laporan.
- Analis dapat membuat audit dan melihat audit sesuai hak aksesnya; akses tidak boleh melampaui otorisasi yang diberikan.
- Tidak ada kredensial default yang ditanam permanen di source code.

### FR-02 — Dashboard
Dashboard menampilkan ringkasan yang benar-benar berguna, misalnya:
- Jumlah audit.
- Audit terbaru.
- Status audit.
- Ringkasan temuan berdasarkan severity, jika datanya tersedia.

Hindari grafik dekoratif dan kartu statistik yang tidak membantu keputusan pengguna.

### FR-03 — New Audit
- Pengguna dapat memasukkan URL website melalui form.
- URL divalidasi di backend sebelum diproses; validasi frontend hanya untuk kemudahan penggunaan.
- Pengguna dapat memulai audit dengan tombol yang jelas.
- Parameter yang ditampilkan hanya parameter yang memang didukung dan aman oleh engine.
- Pengguna diberi pemberitahuan bahwa target harus merupakan aset miliknya atau memiliki izin tertulis untuk diuji.
- Fitur audit web hanya boleh diaktifkan setelah seluruh perlindungan SSRF pada Security Requirements tersedia dan teruji. Sebelum itu, endpoint audit web harus tetap dinonaktifkan.
- Path probing tersedia sebagai opsi yang dikendalikan pengguna dan nonaktif secara default pada antarmuka web. Integrasi web harus mengirim pilihan secara eksplisit ke engine; jangan mengubah default atau perilaku CLI lama tanpa persetujuan.

### FR-04 — Audit Execution
- Backend memanggil fungsi `run_audit()` dari WebAudit yang sudah ada.
- Proses audit tidak boleh membuat web request berjalan di dalam request-response browser tanpa pengendalian waktu.
- Status proses ditampilkan kepada pengguna.
- Kegagalan, timeout, dan hasil parsial ditangani dengan pesan yang jelas.
- Gunakan mekanisme background job sederhana yang sesuai kebutuhan versi pertama. Jangan langsung menambahkan message broker atau infrastruktur distributed worker tanpa kebutuhan terukur.
- Jangan mengaktifkan eksekusi audit web sampai proteksi tujuan dan redirect telah diterapkan pada seluruh request keluar yang dilakukan engine.

### FR-05 — Audit Results and Findings
Hasil audit ditampilkan berdasarkan data aktual dari engine, termasuk jika tersedia:
- Target dan final URL.
- Waktu pemeriksaan.
- Status HTTP dan rantai redirect.
- Informasi TLS dan sertifikat.
- Security headers.
- Cookie assessment.
- Form dan indikator CSRF.
- Pemeriksaan konfigurasi OAuth yang didukung.
- Hasil probe path yang diaktifkan.
- Temuan, severity, bukti, dampak, rekomendasi, dan referensi.
- Skor, grade, dan ringkasan temuan.

UI tidak boleh mengarang hasil atau menampilkan pemeriksaan yang sebenarnya tidak dilakukan.

### FR-06 — AI Analysis
- AI merupakan fitur pendukung dan bukan sumber bukti teknis utama.
- Integrasi AI harus modular, dapat dinonaktifkan, dan tidak menjadi dependensi untuk menjalankan audit atau menghasilkan rekomendasi teknis per-temuan.
- AI menganalisis data hasil scanner yang diberikan backend.
- AI dapat membantu menyusun executive summary, key risks, dan rekomendasi.
- Analisis AI hanya dimulai ketika pengguna menekan tombol AI Analysis pada halaman hasil audit; tidak berjalan otomatis.
- AI tidak boleh mengarang temuan, bukti, CVE, dampak, atau status pemeriksaan.
- Hasil AI harus divalidasi terhadap schema yang ditentukan.
- Kegagalan layanan AI tidak boleh menghilangkan hasil audit teknis.
- Penggunaan AI dapat dinonaktifkan atau dilewati.
- Konten dari website target wajib diperlakukan sebagai untrusted input untuk mencegah prompt injection.

Provider belum ditetapkan. Sebelum integrasi dipilih, verifikasi dokumentasi dan ketersediaan API provider, endpoint, autentikasi, model, kuota, biaya, dan persyaratan penggunaannya. Jangan mengasumsikan paket atau CLI Command Code memberikan akses API atau kredit API. Implementasi provider harus berada di modul/adaptor yang dapat diganti dan dinonaktifkan tanpa memengaruhi audit, laporan, atau rekomendasi berbasis temuan. Detail endpoint dan model disimpan sebagai konfigurasi, bukan diasumsikan permanen. API key hanya boleh disimpan melalui environment variable/secret dan tidak boleh masuk ke Git, image, log, atau laporan.

### FR-07 — Report Generator
- Setelah audit selesai, pengguna yang berhak dapat mengunduh laporan DOCX langsung dari halaman hasil audit melalui tombol **Download DOCX** yang jelas.
- Pembuatan laporan teknis tidak bergantung pada AI dan tetap dapat dilakukan jika AI tidak digunakan atau gagal.
- File DOCX dibuat menggunakan generator lama `build_report()` dari `tools/webaudit/report.py`.
- Tombol Download DOCX membuat laporan dari hasil teknis audit jika belum tersedia, lalu mengirim file untuk diunduh; laporan yang sudah dibuat dapat digunakan kembali.
- Format utama adalah DOCX.
- Sediakan unduhan JSON sebagai data teknis pendukung dari halaman hasil audit.
- Simpan file DOCX dan JSON yang dikelola aplikasi pada persistent volume Docker agar tetap tersedia setelah container dibuat ulang, sesuai kebijakan retensi.
- Pengunduhan hanya diizinkan bagi pengguna yang memiliki hak akses terhadap audit terkait; otorisasi wajib diperiksa di backend untuk setiap unduhan.
- Buat nama file secara otomatis berdasarkan target dan tanggal audit.
- Laporan menggunakan Bahasa Indonesia, gaya corporate profesional, dan struktur laporan audit formal.
- Identitas organisasi pada laporan (misalnya nama/logo jika disediakan) dapat dikonfigurasi; jangan menanam identitas organisasi tertentu secara permanen.
- Laporan harus membedakan bukti teknis, interpretasi, risiko, dan rekomendasi.
- AI-generated narrative harus diberi validasi dan tidak boleh menggantikan bukti asli.
- Rekomendasi/remediasi dari setiap temuan teknis tetap tersedia dalam laporan tanpa AI atau ketika AI gagal. Narasi AI hanya menjadi tambahan; kegagalan atau ketiadaan AI tidak boleh menggantikan atau menghilangkan rekomendasi per-temuan dari data engine.
- Bukti teknis tidak boleh dipotong diam-diam. Jika batas tampilan diperlukan, pertahankan bukti lengkap pada data audit dan beri penanda yang jelas pada laporan.
- Kegagalan pembuatan laporan ditampilkan secara informatif.

Struktur laporan yang direncanakan:
1. Cover.
2. Kontrol dokumen.
3. Daftar isi.
4. Ringkasan eksekutif.
5. Ruang lingkup dan metodologi.
6. Ringkasan temuan.
7. Temuan teknis terperinci.
8. Rekomendasi dan roadmap perbaikan.
9. Lampiran teknis.
10. Batasan pemeriksaan dan disclaimer.

Pertahankan struktur generator yang sudah ada kecuali perubahan dibutuhkan dan disetujui.
DOCX adalah format utama. Ekspor PDF merupakan pengembangan berikutnya, bukan kebutuhan versi pertama.

### FR-08 — Audit History
- Pengguna dapat melihat daftar audit sebelumnya.
- Daftar memuat target, waktu, status, dan ringkasan hasil.
- Pengguna dapat membuka detail audit yang sudah selesai.
- Pengguna dapat mengunduh laporan yang sudah dihasilkan.
- Data riwayat disimpan secara persisten, tidak hilang ketika container dibuat ulang.
- Retensi default adalah 30 hari sejak audit dibuat, mencakup data audit dan file DOCX terkait, termasuk audit yang gagal atau parsial. Data dan file disimpan secara persisten selama masa retensi.
- Admin dapat menghapus audit dan laporan secara manual.

### FR-09 — Theme
- Antarmuka menyediakan Dark Mode dan Light Mode.
- Pengguna dapat mengganti tema melalui kontrol yang mudah ditemukan.
- Preferensi tema disimpan pada browser.
- Kedua tema harus memiliki kontras, keterbacaan, dan konsistensi visual yang baik.
- Tema bukan sekadar inversi warna; tabel, form, dialog, status, dan komponen lainnya harus diuji pada kedua tema.

## 7. User Workflow

1. Pengguna membuka aplikasi dan login.
2. Pengguna membuka halaman New Audit.
3. Pengguna memasukkan URL target yang diizinkan.
4. Pengguna menekan tombol Start Audit.
5. Backend memvalidasi target dan menjalankan `run_audit()`.
6. UI menampilkan status proses.
7. Setelah selesai, pengguna melihat ringkasan dan temuan teknis.
8. Pengguna dapat menjalankan AI Analysis secara manual dan opsional.
9. Setelah audit selesai, pengguna yang berhak dapat mengunduh DOCX melalui tombol Download DOCX di halaman hasil audit dan mengunduh JSON sebagai data teknis pendukung; pembuatan laporan tidak menunggu atau bergantung pada AI.
10. Audit serta berkas laporan tersimpan pada Audit History dan persistent storage sesuai retensi.

## 8. User Interface and Design Requirements

### 8.1 Design direction
Gaya visual: **professional enterprise cybersecurity**.

Prinsip desain:
- Bersih, terstruktur, konsisten, dan fungsional.
- Hierarki informasi jelas.
- Tipografi mudah dibaca.
- Spasi dan alignment konsisten.
- Warna severity digunakan secara bermakna dan konsisten.
- Hindari gradient berlebihan, glassmorphism dekoratif, glow, animasi berlebihan, emoji sebagai ikon, dan elemen dekoratif yang tidak memiliki fungsi.
- Hindari dashboard penuh kartu yang hanya mempercantik tampilan.
- Gunakan ikon yang konsisten dari satu pustaka ikon.
- Semua elemen interaktif harus benar-benar berfungsi.

### 8.2 Theme
Dua mode wajib:
- Dark Mode: latar gelap dengan kontras teks dan status yang jelas.
- Light Mode: latar terang, permukaan netral, dan teks yang terbaca.

Sediakan kontrol tema di area header/navigation. Simpan preferensi tema di browser dan hormati preferensi sistem ketika belum ada pilihan pengguna.

### 8.3 Pages
Halaman minimum versi pertama:
1. Login.
2. Dashboard.
3. New Audit.
4. Audit Detail / Findings.
5. Audit History.
6. Reports.
7. Settings sederhana, bila diperlukan untuk preferensi akun/tema.

Jangan membuat halaman atau modul tambahan tanpa kebutuhan produk yang jelas.

## 9. Non-Functional Requirements

- **Maintainability:** gunakan struktur modular yang mudah dipahami.
- **Reliability:** error audit, AI, dan report generator ditangani terpisah.
- **Performance:** proses audit dan pembuatan laporan tidak memblokir web server.
- **Security:** autentikasi, otorisasi, validasi input, proteksi SSRF, secret management, dan pembatasan request.
- **Network access:** pada versi awal, aplikasi hanya tersedia melalui jaringan internal/VPN; bukan layanan publik. Pengujian localhost hanya diizinkan melalui konfigurasi khusus testing yang eksplisit, tidak aktif secara default, dan tidak dapat diaktifkan pengguna produksi.
- **Data integrity:** hasil audit dan file laporan terkait dengan audit yang benar.
- **Persistence:** database, data audit, serta file laporan DOCX dan JSON disimpan pada persistent volume. Retensi default data audit dan DOCX terkait adalah 30 hari.
- **Usability:** alur utama dapat dilakukan tanpa terminal.
- **Compatibility:** CLI lama dan API publik WebAudit dipertahankan sejauh memungkinkan.
- **Portability:** aplikasi dapat dijalankan melalui Docker Compose di lingkungan lokal dan disiapkan untuk VPS.

## 10. Technical Architecture

Arsitektur awal yang disepakati:

- Backend: Python FastAPI.
- Server-rendered UI: Jinja2.
- Interaksi halaman: HTMX.
- Styling: Tailwind CSS.
- Reverse proxy: Nginx.
- Container: Docker Engine dan Docker Compose.
- Database awal: SQLite.
- Existing audit engine: `tools/webaudit/engine.py`.
- Existing report generator: `tools/webaudit/report.py`.
- Existing AI module: `tools/webaudit/ai.py` saat ini menggunakan CLI lokal; evaluasi sebelum dipakai. Integrasi AI baru harus modular dan opsional, serta menunggu verifikasi API, autentikasi, model, kuota, biaya, dan persetujuan provider. Jangan menganggap akses CLI sebagai akses API.
- Python runtime container: target awal Python 3.12, diverifikasi terhadap dependensi sebelum implementasi.
- Test: pytest dan mock/fixture untuk pengujian tanpa target publik.
- Laporan: DOCX sebagai format utama; identitas organisasi dapat dikonfigurasi. PDF ditunda ke pengembangan berikutnya.

Gunakan pendekatan **modular monolith**. Jangan memecah aplikasi menjadi microservices pada versi pertama. Web layer harus memanggil fungsi WebAudit melalui adapter/service yang jelas, bukan menyalin logika scanner.
Jangan menambahkan Redis, Celery, PostgreSQL, atau microservices tanpa kebutuhan nyata dan persetujuan pemilik produk.

### 10.1 Existing WebAudit behavior and integration constraints
Pertahankan implementasi WebAudit lama, termasuk CLI, fungsi publik, scanner, dan DOCX generator. Jangan membuat scanner kedua atau menghilangkan pemeriksaan yang tersedia. Sebelum integrasi, verifikasi kembali perilaku dan struktur data aktual terhadap source:
- `run_audit()` menerima URL HTTP/HTTPS; URL HTTP awal saat ini diubah menjadi HTTPS sebelum audit utama. Jangan mengubah perilaku ini sebagai bagian dari integrasi tanpa persetujuan.
- Pengambilan halaman mengikuti redirect hingga batas yang ditentukan engine saat ini (maksimal enam redirect). Engine lama belum menerapkan validasi SSRF yang diwajibkan aplikasi pada setiap resolusi/tujuan redirect; karena itu integrasi web tidak boleh diaktifkan sebelum proteksi end-to-end tersedia. Validasi satu kali pada URL awal tidak cukup.
- Path probing saat ini aktif secara default pada `run_audit()`; CLI menyediakan `--no-path-probe`. Antarmuka web harus nonaktif secara default dan meneruskan pilihan secara eksplisit. Jangan mengubah default CLI atau engine tanpa persetujuan.
- `build_report()` membuat DOCX; CLI yang menulis file JSON. Adaptasi web harus mempertahankan kedua kemampuan dan memastikan rekomendasi per-temuan tetap tersedia tanpa AI.

Perilaku aktual ini dicatat untuk kompatibilitas dan tidak mengurangi persyaratan keamanan aplikasi. Perubahan pada engine lama diperbolehkan apabila memang diperlukan untuk memenuhi SSRF; prioritaskan reuse kode yang ada, pertahankan pemeriksaan saat ini, dan tambahkan pengujian regresi. Jangan aktifkan audit web sebelum perlindungan SSRF end-to-end tersedia dan teruji. Perubahan di luar kebutuhan keamanan SSRF tetap memerlukan persetujuan.

### 10.2 Data persistence
SQLite digunakan untuk data aplikasi awal. Database, data audit, serta file DOCX dan JSON yang dikelola aplikasi harus disimpan pada persistent volume atau bind mount yang sesuai dan bertahan setelah container dibuat ulang. Retensi default 30 hari dihitung sejak audit dibuat dan mencakup data audit serta file DOCX terkait, termasuk audit gagal atau parsial. Admin dapat menghapus audit dan laporan secara manual. Jangan menyimpan data penting hanya di filesystem container.

### 10.3 Background execution
Gunakan solusi background execution yang sederhana dan dapat dipantau. Pilihan implementasi harus mempertimbangkan batasan FastAPI, kebutuhan konkurensi, dan ketahanan proses. Jangan mengklaim pekerjaan tetap berjalan setelah restart jika belum ada mekanisme recovery.

### 10.4 Akses jaringan awal
Aplikasi web versi awal hanya boleh diakses melalui jaringan internal/VPN dan harus memerlukan autentikasi. Mekanisme teknis pembatasan akses (misalnya bind interface, firewall, atau kebijakan jaringan deployment) perlu ditetapkan sebelum deployment. Dukungan localhost untuk pengujian hanya melalui konfigurasi testing yang eksplisit dan terisolasi; jangan mengekspos opsi ini sebagai pengaturan operasional pengguna.

## 11. Security Requirements

- Audit hanya boleh dilakukan pada aset milik pengguna atau aset yang pengguna punya izin untuk uji.
- Aplikasi versi awal hanya dapat diakses melalui jaringan internal/VPN. Pengujian localhost dibatasi pada konfigurasi testing khusus, tidak aktif secara default.
- Versi pertama berfokus pada passive assessment; bukan eksploitasi.
- Validasi URL di backend: hanya HTTP/HTTPS, tolak URL malformed, kredensial tertanam, dan port tidak valid.
- SSRF protection adalah prasyarat wajib untuk mengaktifkan audit melalui web. Terapkan kebijakan pada setiap outbound request yang dilakukan engine, bukan hanya pada endpoint penerima URL.
- Blokir loopback, private, link-local, multicast, alamat metadata cloud, dan tujuan nonpublik yang tidak diizinkan sesuai kebijakan deployment.
- Resolusi DNS/IP harus divalidasi sebelum koneksi; pastikan koneksi tidak dapat dialihkan ke alamat yang tidak lolos pemeriksaan, termasuk mitigasi DNS rebinding.
- Validasi ulang setiap tujuan redirect sebelum request berikutnya; jangan mengikuti redirect ke tujuan terlarang.
- Batasi timeout, ukuran respons, jumlah redirect, ukuran body, dan frekuensi audit.
- Path probing opsional, memerlukan pilihan eksplisit pengguna, dan nonaktif secara default pada aplikasi web.
- Pertahankan perilaku engine/CLI lama sejauh tidak bertentangan dengan persyaratan SSRF. Perubahan engine diperbolehkan jika diperlukan untuk memenuhi SSRF; prioritaskan reuse, jangan menghilangkan pemeriksaan yang tersedia, dan tambahkan pengujian regresi. Jangan aktifkan audit web sebelum perlindungan end-to-end tersedia dan teruji.
- Jangan menjalankan shell command yang berasal dari input pengguna.
- Jangan menampilkan stack trace atau secret kepada pengguna.
- Lindungi endpoint dengan autentikasi dan otorisasi.
- Lindungi session/cookie aplikasi dengan konfigurasi yang sesuai.
- Simpan API key hanya di secret/environment variable.
- Jangan menyimpan atau mencatat password, token, cookie sensitif, atau secret target secara tidak perlu.
- Batasi akses ke hasil audit dan file laporan sesuai role.
- Untuk deployment publik di masa depan, lakukan threat review dan hardening tambahan sebelum membuka layanan ke internet.

## 12. Data Model — Initial Proposal

Skema awal dibuat sesederhana mungkin:
- `users`: akun, password hash, role, status, timestamps.
- `audits`: target, status, waktu, pemilik, ringkasan, lokasi data hasil, dan metadata retensi yang diperlukan.
- `reports`: audit terkait, format, lokasi file, waktu pembuatan.
- `audit_events` atau tabel log sederhana: status dan kejadian proses yang diperlukan untuk troubleshooting.

Findings, evidence, dan AI analysis boleh disimpan sebagai JSON terstruktur yang terikat pada audit pada versi awal jika sesuai kebutuhan query dan integritas data. Normalisasi tambahan hanya dilakukan jika ada kebutuhan nyata.

Skema final harus ditentukan setelah membaca struktur data aktual `run_audit()` dan kebutuhan report generator. Jangan membuat delapan tabel atau tabel terpisah untuk setiap objek tanpa alasan.
Retensi default data audit dan file DOCX terkait adalah 30 hari sejak audit dibuat; Admin dapat menghapus audit dan laporan secara manual. Pastikan kebijakan penghapusan data dan file terkait diterapkan konsisten tanpa menghapus keluaran WebAudit lama yang tidak dikelola aplikasi.

## 13. Deployment Strategy

### Phase A — Persiapan dokumentasi dan infrastruktur lokal
- Menyiapkan dokumentasi PRD dan AGENTS serta meninjau/menyetujui persyaratan.
- Menyiapkan Git dan `.gitignore` bila diperlukan.
- Tahap persiapan infrastruktur berikutnya: menyiapkan Dockerfile dan Docker Compose serta Nginx untuk lingkungan lokal. Ini bukan izin untuk mulai mengimplementasikan aplikasi atau mengaktifkan audit web.
- Menetapkan cara membatasi akses deployment awal ke jaringan internal/VPN. Akses localhost untuk pengujian memerlukan konfigurasi testing khusus.

### Phase B — Application implementation
- Dimulai hanya atas instruksi/persetujuan terpisah setelah tahap dokumentasi/infrastruktur yang relevan.
- Membuat UI dan autentikasi.
- Menerapkan login username/password dan otorisasi Admin/Analis sesuai ruang lingkup hak akses.
- Memenuhi dan menguji semua persyaratan SSRF sebelum mengaktifkan audit melalui web; perubahan engine lama diperbolehkan bila diperlukan, dengan reuse dan pengujian regresi.
- Mengintegrasikan WebAudit tanpa menggandakan scanner atau menghilangkan pemeriksaan yang sudah tersedia.
- Menampilkan hasil dan riwayat.
- Menyediakan tombol untuk menjalankan AI Analysis secara manual pada halaman hasil audit; menilai dan memverifikasi provider sebelum integrasi modular opsional.
- Mengintegrasikan report generator.
- Menyediakan unduhan DOCX/JSON langsung dari halaman hasil audit, memeriksa hak akses di backend, membuat nama file otomatis dari target dan tanggal, serta menyimpan file pada persistent volume Docker.
- Menerapkan retensi default 30 hari, penghapusan manual oleh Admin, dan persistence data audit serta DOCX.

### Phase C — Validation
- Unit dan integration tests.
- Pengujian kedua tema.
- Pengujian persistensi data.
- Pengujian akses dan keamanan.
- Pengujian pembuatan dan unduhan laporan.

### Phase D — VPS readiness (tahap berikutnya, bukan deployment publik versi awal)
- Environment variables dan secret management.
- HTTPS/TLS.
- Firewall dan pembatasan akses.
- Backup dan restore.
- Log rotation dan monitoring.
- Resource limits.
- Verifikasi ulang SSRF hardening dan pembatasan target.
- Pembaruan keamanan image dan dependensi.

Deployment publik bukan bagian dari versi pertama.

## 14. Acceptance Criteria

Versi pertama dianggap memenuhi kebutuhan apabila:
1. Pengguna dapat login.
2. Pengguna dapat memasukkan URL yang diizinkan melalui browser.
3. Backend menjalankan engine WebAudit yang sudah ada.
4. UI menampilkan status audit dan hasil aktual.
5. Temuan dapat dibaca beserta severity dan bukti yang tersedia.
6. AI Analysis dapat dijalankan secara opsional dan kegagalannya tidak merusak hasil audit.
7. Setelah audit selesai, pengguna yang berhak dapat mengunduh DOCX dari halaman hasil audit melalui tombol Download DOCX, serta mengunduh JSON sebagai data teknis pendukung.
8. Audit sebelumnya dapat dilihat kembali.
9. Data tetap tersedia setelah container restart/recreate.
10. Dark Mode dan Light Mode berfungsi dan preferensinya tersimpan.
11. Aplikasi dapat dijalankan melalui Docker Compose dan Nginx, dengan akses versi awal dibatasi ke jaringan internal/VPN.
12. Pengujian tidak memerlukan pemindaian website publik; gunakan mock/fixture dan target lokal yang dikendalikan.
13. Audit web hanya aktif setelah validasi URL, validasi resolusi/alamat IP, pembatasan tujuan, dan validasi setiap redirect diterapkan serta diuji. Pengujian localhost hanya dapat digunakan melalui konfigurasi testing khusus.
14. Path probing nonaktif secara default di aplikasi web dan hanya berjalan setelah pengguna memilihnya.
15. Bukti laporan tidak dipotong diam-diam dan rekomendasi per-temuan tetap ada tanpa AI.
16. Login username/password membedakan Admin dan Analis; Admin dapat mengelola pengguna serta seluruh audit/laporan, dan Analis hanya dapat mengakses audit sesuai haknya.
17. AI hanya berjalan setelah dipicu secara manual dari halaman hasil audit; kegagalan AI tidak menghalangi pembuatan laporan teknis.
18. Data audit dan file DOCX persisten, retensi default 30 hari diterapkan, dan Admin dapat menghapus audit maupun laporan secara manual.
19. Laporan berbahasa Indonesia dengan gaya corporate profesional dan struktur formal; identitas organisasi dapat dikonfigurasi. DOCX adalah format utama dan PDF tetap di luar versi pertama.
20. DOCX menggunakan `build_report()` lama, nama file dibuat otomatis dari target dan tanggal audit, dan file DOCX/JSON persisten pada volume Docker.
21. Backend memeriksa hak akses terhadap audit untuk setiap permintaan unduhan DOCX atau JSON.
22. Laporan DOCX tetap dapat diunduh dari hasil teknis scanner ketika AI tidak digunakan atau gagal.

## 15. Out of Scope and Future Development

Fitur berikut belum termasuk versi pertama dan memerlukan keputusan terpisah:
- Multi-tenant dan organisasi.
- Billing dan subscription.
- SSO eksternal.
- Scheduled scanning.
- Notifikasi email/Telegram.
- Integrasi SIEM.
- Active vulnerability scanning atau penetration testing.
- Distributed workers.
- Public API untuk pelanggan eksternal.
- Multi-provider AI routing.

## 16. Open Questions / TBD

Hal-hal yang belum boleh diasumsikan:
- Bagaimana hak akses Analis ditentukan secara tepat: hanya audit yang dibuatnya, audit yang ditugaskan, atau cakupan berbagi lain?
- Saat Admin menghapus audit atau laporan, apakah file terkait harus langsung dihapus, apakah penghapusan audit menghapus semua laporan terkait, dan apakah diperlukan periode pemulihan?
- Bagaimana akun Admin pertama dibuat dan dipulihkan dengan aman tanpa kredensial default?
- Bagaimana aplikasi memverifikasi bahwa pengguna memiliki target atau izin tertulis: pernyataan pengguna, allowlist, atau mekanisme lain?
- Bagaimana tepatnya akses internal/VPN dibatasi pada lingkungan deployment (interface, firewall, atau kebijakan jaringan)?
- Bagaimana konfigurasi khusus localhost testing diisolasi dan dipastikan tidak aktif pada penggunaan normal?
- Provider, ketersediaan API, endpoint, autentikasi, model, kuota, biaya, dan ketentuan penggunaan akan diputuskan setelah verifikasi pada tahap integrasi AI; CLI tidak membuktikan akses API.

Keputusan untuk pertanyaan tersebut harus dikonfirmasi dengan pemilik produk sebelum implementasi fitur terkait.

---

## Product Principle

**Fokus pada satu alur utama: input URL, audit, lihat hasil, analisis opsional, dan generate laporan.**

Setiap fitur baru harus mendukung alur tersebut, meningkatkan keamanan, atau meningkatkan keandalan. Hindari kompleksitas yang tidak diperlukan.
