# STOQ Backend

API untuk STOQ, aplikasi manajemen konsinyasi dengan AI agent dan persetujuan manusia.
Aplikasi Flutter ada di [../frontend](../frontend). Semua perintah di bawah dijalankan dari folder `backend`.

Stack: FastAPI, PostgreSQL (Supabase), Supabase Auth, Alembic.

## Menjalankan

Database dan login memakai project Supabase bersama; tidak ada database aplikasi di lokal.
Butuh Python 3.12. Salin [.env.example](.env.example) menjadi `.env`, isi nilainya (minta ke
pemegang project lewat jalur aman), lalu di PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

Atau dengan Docker: `docker compose up -d --build`.

- API: http://localhost:8000
- Dokumentasi interaktif: http://localhost:8000/docs
- Kontrak untuk tim mobile: [docs/openapi.json](docs/openapi.json)

Dari emulator Android, API di komputer yang sama diakses lewat `http://10.0.2.2:8000`.

## Deploy ke Render

Konfigurasinya ada di [../render.yaml](../render.yaml): Docker, region Singapura, paket gratis.

1. Masuk ke https://dashboard.render.com, pilih **New > Blueprint**, lalu hubungkan repo ini.
   Pemilik repo perlu mengizinkan aplikasi Render di GitHub supaya push ke `main` otomatis di-deploy.
2. Isi variabel yang diminta dengan nilai dari `.env`. Khusus `DATABASE_URL`, ganti port `5432`
   menjadi `6543` (transaction mode) supaya server dan backend lokal tidak berebut jatah koneksi.
3. Setelah deploy selesai, buka alamat `/health`. Server saat ini: https://stoq-api-rkdd.onrender.com/health.

`SUPABASE_SECRET_KEY` dan `SEED_PASSWORD` hanya dipakai skrip lokal; jangan diisi di Render.
Migrasi juga tidak dijalankan Render: jalankan `alembic upgrade head` dari lokal sebelum deploy.

Paket gratis tidur setelah 15 menit tanpa permintaan dan butuh sekitar satu menit untuk bangun.
Buka alamat `/health` beberapa menit sebelum demo.

## Akun demo

| Role | Email |
|---|---|
| Toko | `toko@stoq.example` (Toko Melati), `toko2@` sampai `toko10@stoq.example` |
| Sales | `sales@stoq.example`, `sales2@stoq.example`, `sales3@stoq.example` |
| Supervisor | `spv@stoq.example` |

Password semua akun adalah nilai `SEED_PASSWORD` di `.env`. Data seluruhnya sintetis.
`python -m scripts.seed --reset` menghapus semua transaksi di Supabase dan mengembalikan stok awal.
Perintah itu ditolak kecuali `ALLOW_DEMO_RESET=true`, dan berdampak ke seluruh tim.

## Status endpoint

| Endpoint | Status |
|---|---|
| `/auth/*`, `/me`, `/health` | Berfungsi |
| `/stores/*`, `/requests/*`, `/returns`, `/visits`, `/activities` | Berfungsi |
| `/stock-reports` termasuk foto, `/sales/me/inventory` | Berfungsi |
| `/agent/runs`, `/proposals/*` | Berfungsi; butuh API key LLM |
| `/assignments/*`, `/stock-reports/{id}/review` | Berfungsi |
| `/sales/me/dashboard`, `/supervisor/*` | Berfungsi |

## Layar dan endpoint

Acuan: desain FigCraft "STOQ DESIGN".

| Layar | Endpoint |
|---|---|
| Toko: Beranda, Daftar Stok | `GET /stores/{id}/inventory`, `GET /requests`, `GET /assignments` |
| Toko: Request Barang | `POST /requests` |
| Toko: Konfirmasi Stok Sisa | `POST /stock-reports` |
| Toko: Tracking dan Konfirmasi Penerimaan | `GET /assignments`, `POST /assignments/{id}/receive` |
| Toko: Retur Barang | `POST /returns` |
| Toko: Riwayat Transaksi | `GET /requests`, `GET /assignments`, `GET /returns` |
| Sales 01 Dashboard | `GET /sales/me/dashboard` |
| Sales 02, 05, 06 Penugasan | `GET /assignments`, `GET /assignments/{id}`, `POST /assignments/{id}/ship` |
| Sales 03 Laporan Stok | `GET /sales/me/inventory`, `POST /stock-reports`, `PUT /stock-reports/{id}/photos/{1-3}` |
| Sales 04 Kunjungan Toko | `POST /visits` |
| Sales 07a, 07b Konfirmasi | `POST /assignments/{id}/deliver`, `POST /assignments/{id}/pickup` |
| Sales 08 Riwayat Aktivitas | `GET /activities` |
| Supervisor 01 sampai 03 | `GET /supervisor/dashboard`, `/supervisor/stock`, `/supervisor/sales` |
| Supervisor 04 Validasi Laporan | `GET /stock-reports`, `POST /stock-reports/{id}/review` |
| Supervisor 05 AI Agent Recap | `GET /agent/runs` |
| Supervisor 06, 07 Pengajuan dan Approval | `GET /proposals/{id}`, `POST /proposals/{id}/approve`, `/reject`, `/request-revision` |
| Supervisor 08 Audit Log | `GET /activities` |

## Struktur

```
app/core/       konfigurasi, database, error, keamanan
app/modules/    satu folder per modul: router, schemas, dan service
migrations/     sumber kebenaran skema database
scripts/        seed, export_openapi
tests/          test dengan PostgreSQL sungguhan
```

## Aturan stok

Stok tercatat di tiga lokasi: gudang, sales (stok bawaan), dan toko. Satu rencana AI mencakup satu
rute dan berisi beberapa tugas: `delivery` (gudang ke toko), `transfer` (toko ke toko), dan
`return_pickup` (toko ke gudang).

Aturan untuk tahap penugasan:

1. Rencana disetujui: stok gudang direservasi.
2. `ship`: barang pindah dari gudang atau toko asal ke stok bawaan sales.
3. `deliver`: sales mencatat jumlah yang diserahkan; stok belum berubah.
4. `receive`: jumlah yang diterima pindah dari stok bawaan sales ke stok toko. Kekurangannya tetap
   tercatat dibawa sales dan ditinjau supervisor lewat `review-discrepancy`.
5. `pickup`: retur keluar dari stok toko dan masuk ke `returned_qty` gudang, terpisah dari stok
   layak kirim.
6. `fail`: hanya sebelum `deliver`. Bila belum diantar, reservasi gudang dilepas; bila sudah, barang
   tetap tercatat dibawa sales. Agent langsung menyusun rencana lanjutan, juga saat
   `AGENT_AUTO_RUN=false`.
7. Laporan stok divalidasi: stok tercatat diganti hasil hitung, kecuali stoknya sudah berubah sejak
   laporan dibuat (`409 STALE_VERSION`).

Semua perubahan stok setelah approval lewat `move_stock` di `app/core/stock.py`. Setiap mutasi
punya satu baris di `stock_movements` dengan `idempotency_key` unik.

Status request dan retur dihitung dari rencana aktif dan penugasan, tidak disimpan. Laporan stok hanya menjadi
observasi sampai supervisor memvalidasinya.

## AI agent

Agent (LangGraph, `app/modules/agent/`) menyusun satu rencana per rute. Rencana hasil hitungan kode
ikut di pesan pertama, jadi LLM biasanya cukup satu panggilan untuk menulis ringkasan dan menyimpan.
Untuk revisi, LLM memilih tool dan menerjemahkan catatan supervisor. Jumlah barang selalu dihitung kode
(`rules.py`, `planner.py`), dan LLM tidak punya tool untuk menyetujui atau mengeksekusi.

1. Isi `GROQ_API_KEY` di `.env`. Untuk pindah ke DeepSeek: `LLM_PROVIDER=deepseek` dan
   `DEEPSEEK_API_KEY`.
2. Supervisor memanggil `POST /agent/runs`, lalu memantau `GET /agent/runs`.
3. Rencana ditinjau di `GET /proposals/{id}`, lalu `approve`, `reject`, `PATCH`, atau
   `request-revision`.

Aturan yang belum ada di PRD dan perlu disepakati tim:

- Transfer antar toko hanya diusulkan bila stok gudang kurang, tokonya satu rute, dan toko asal
  tidak turun di bawah target stoknya.
- Jadwal bawaan adalah besok pukul 09.00-17.00 WIB (`WORK_START`, `WORK_END` di `planner.py`).

`AGENT_AUTO_RUN=true` menjalankan analisis setiap ada request atau laporan stok. Bawaannya mati
karena kuota LLM gratis terbatas.

### Biaya LLM

- Setiap rute menulis satu baris log `token run=...` berisi jumlah panggilan, input, cache hit/miss,
  dan output. Di Render, lihat di tab **Logs**.
- DeepSeek memberi setengah harga di luar jam peak (Senin-Jumat 08.00-11.00 dan 13.00-17.00 WIB,
  kecuali libur nasional Tiongkok). Workflow `agent-malam` menganalisis semua rute setiap pukul 20.17
  WIB. Isi secret `SPV_PASSWORD` di **Settings > Secrets and variables > Actions**, lalu uji lewat
  **Actions > agent-malam > Run workflow**.
- Rute yang rencananya belum diputuskan supervisor dilewati.

## Alur untuk frontend

1. Toko: `POST /requests`. Supervisor: `POST /agent/runs`, lalu pantau `GET /agent/runs` sampai
   `status` bukan `queued` atau `running`.
2. Supervisor: `GET /proposals?status=pending_approval`, lalu `POST /proposals/{id}/approve` dengan
   `revision` yang sedang tampil.
3. Sales: `GET /assignments`, `POST /assignments/{id}/ship`, lalu `/deliver` dengan jumlah semua
   produk. Untuk `return_pickup`: langsung `/pickup`.
4. Toko: `POST /assignments/{id}/receive` dengan jumlah yang benar-benar diterima.
5. Supervisor: bila `received_with_discrepancy`, `POST /assignments/{id}/review-discrepancy`.

Di dashboard, tugas dihitung selesai setelah sales menyerahkan atau mengambil barang. Tugas gagal
ikut `total` tetapi tidak ikut `done`.

## Kirim ulang yang aman

`POST /requests`, `/returns`, `/visits`, dan `/stock-reports` wajib memakai header `Idempotency-Key` berisi UUID.
Buat satu UUID saat form dibuka dan pakai lagi bila pengiriman diulang karena koneksi putus.
Key yang sama dengan isi berbeda dijawab `409 IDEMPOTENCY_KEY_REUSED`.

Tindakan di `/assignments/{id}/*` dan review laporan tidak butuh header itu: panggilan ulang dengan
isi yang sama mengembalikan hasil yang tersimpan, isi yang berbeda dijawab `409`.

## Keamanan

- Role dibaca dari tabel `users` pada setiap request, bukan dari token.
- Semua tabel memakai RLS tanpa policy dan hak `anon`/`authenticated` dicabut, jadi database
  tidak bisa dibaca langsung dengan anon key. Mobile hanya mengakses backend.
- `SUPABASE_SECRET_KEY` hanya dipakai script seed. Jangan pernah menaruhnya di aplikasi mobile.

Keterbatasan: setelah logout, access token yang sudah terbit tetap berlaku sampai kedaluwarsa
(bawaan Supabase: 1 jam). Rate limit login masih mengandalkan Supabase Auth.

## Test

```powershell
docker compose up -d --wait test-db
pytest
ruff check .
```

Test memakai PostgreSQL sementara di Docker karena menghapus dan membuat ulang database. Test tidak
pernah membaca `DATABASE_URL`, jadi data di Supabase aman.
Bila kontrak berubah, jalankan `python -m scripts.export_openapi` lalu commit hasilnya.

## Supabase

Semua anggota tim memakai database yang sama, jadi migrasi tidak berjalan otomatis. Setelah ada
file migrasi baru di `main`, satu orang menjalankan:

```powershell
alembic upgrade head
```

Untuk project Supabase baru: matikan **Allow new users to sign up** di Authentication > Sign In /
Providers, pastikan JWT signing key memakai ES256 atau RS256, jalankan migrasi, lalu
`python -m scripts.seed`.

## Branch

- `main` selalu bisa dijalankan; perubahan masuk lewat pull request.
- Nama branch: `feat/<id-backlog>-<singkat>` atau `fix/<singkat>`, contoh `feat/s1-10-request-barang`.
