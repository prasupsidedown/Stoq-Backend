# STOQ

Aplikasi manajemen konsinyasi dengan AI agent dan persetujuan manusia.

| Folder | Isi | Panduan |
|---|---|---|
| [backend](backend) | API FastAPI, database Supabase, AI agent | [backend/README.md](backend/README.md) |
| [frontend](frontend) | Aplikasi Flutter untuk Toko, Sales, dan Supervisor | [frontend/README.md](frontend/README.md) |

## Menjalankan keduanya

1. Salin `backend/.env.example` menjadi `backend/.env`, lalu isi nilainya. Untuk FE web, isi
   `CORS_ORIGINS=["http://localhost:8080"]`.
2. Jalankan API dari folder `backend`:

   ```powershell
   docker compose up -d --build
   ```

3. Salin `frontend/.env.example` menjadi `frontend/.env`, isi kata sandi akun demo, lalu jalankan
   aplikasi dari folder `frontend`:

   ```powershell
   flutter run -d chrome --web-port 8080 --dart-define-from-file=.env
   ```

Sebelumnya kode API ada di akar repo ini. Setelah mengambil versi ini, pindahkan `.env` lama ke
`backend/.env` dan buat ulang `.venv` di dalam `backend`.
