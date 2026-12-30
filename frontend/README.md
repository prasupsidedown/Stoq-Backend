# STOQ

Frontend MVP Flutter/Dart untuk operasional stok dan distribusi pada Tech League. Aplikasi mengikuti desain FigCraft untuk Android, iOS, dan web. Aplikasi punya dua mode: tersambung ke API di [../backend](../backend), atau demo tanpa server dengan data simulasi.

## Menjalankan demo

Gunakan Flutter `>=3.44.0` dengan Dart `>=3.12.2 <4.0.0`. Dari root repo:

```sh
flutter pub get
flutter run -d chrome
```

Untuk Android atau iOS, jalankan `flutter devices`, lalu `flutter run -d <id-perangkat>`. iOS Simulator memerlukan macOS dan Xcode.

Di layar login, pilih **Demo Toko**, **Demo Sales**, atau **Demo Supervisor**, lalu tekan **Masuk** tanpa kata sandi. Berganti peran tidak menghapus transaksi selama aplikasi masih berjalan. Memilih skenario lain lewat **Skenario handoff** mengulang data demo. Status onboarding tersimpan di perangkat secara terpisah.

Alur uji singkat: Toko membuat permintaan **Kopi Sachet 20 g** → Supervisor menyusun dan menyetujui rencana di **AI Agent** → Sales mencatat penyerahan → Toko mengonfirmasi penerimaan. Lihat [handoff FigCraft](docs/handoff-mvp.md) untuk rute per peran, variasi kosong/gagal, alur retur, dan cara memeriksa hasilnya.

## Menjalankan dengan API

Salin [`.env.example`](.env.example) menjadi `.env` dan isi kata sandi akun demo. Alamat bawaannya server Render (`https://stoq-api-rkdd.onrender.com`), jadi backend tidak perlu dijalankan sendiri. Lalu:

```sh
flutter run -d chrome --web-port 8080 --dart-define-from-file=.env
```

- **Web:** origin aplikasi harus ada di `CORS_ORIGINS` backend, misalnya `["http://localhost:8080"]`. Karena itu portnya dibuat tetap.
- **HP dan emulator Android:** alamat Render bisa langsung dipakai. Untuk backend lokal dari emulator, pakai `http://10.0.2.2:8000`.
- **Tanpa `STOQ_API_URL`** aplikasi berjalan dalam mode demo.

Masuk dengan akun demo dari backend. Kartu di layar masuk mengisi email dan kata sandi dari `STOQ_DEMO_PASSWORD`, yang nilainya sama dengan `SEED_PASSWORD` di `.env` backend. Bila kosong, kartu hanya mengisi email. Nilai itu bisa dibaca dari aplikasi hasil build, jadi jangan diisi untuk rilis publik. Tampilan mengikuti peran akun, bukan kartu yang dipilih. Token disimpan di memori, jadi pengguna masuk lagi setelah aplikasi ditutup.

## Membuat APK

Isi `.env` seperti di atas, lalu di PowerShell:

```powershell
flutter build apk --release --target-platform android-arm,android-arm64 --dart-define-from-file=.env
```

Hasilnya `build/app/outputs/flutter-apk/app-release.apk`, untuk HP ARM 32 dan 64 bit. Kata sandi akun demo ikut tersimpan di dalam APK.

- **Flutter 3.50:** tambahkan `--android-skip-build-dependency-validation`, karena versi Gradle, plugin Android, dan Kotlin di proyek ini lebih rendah dari syaratnya.
- **Proyek dan cache Pub di drive berbeda (Windows):** jalankan dulu `$env:GRADLE_OPTS = "-Dorg.gradle.project.kotlin.incremental=false"`.

## Struktur kode

| Bagian | Tanggung jawab |
| --- | --- |
| [`lib/presentation/`](lib/presentation/) | Dashboard, navigasi, dan form Toko, Sales, serta Supervisor. [`lib/LoginScreen.dart`](lib/LoginScreen.dart) menangani layar masuk. |
| [`lib/operations/domain/`](lib/operations/domain/) | Model transaksi Toko, penugasan Sales, dan keputusan Supervisor. |
| [`lib/operations/application/`](lib/operations/application/) | `Operations` dan `Workspace` adalah batas antara layar dan sumber data. `StockOperations` adalah implementasi demo yang mengoordinasikan perubahan lintas peran, seperti persetujuan yang menerbitkan tugas dan penerimaan yang menambah stok aktual. |
| [`lib/operations/data/`](lib/operations/data/) | `ApiWorkspace` (server): `api_client.dart` untuk HTTP dan sesi, `api_mapper.dart` untuk mengubah JSON menjadi model layar. `DemoWorkspace` (demo): data awal dan simulasi respons. |

Lapisan domain dan aplikasi tidak mengimpor Flutter atau data demo. Layar hanya memanggil `Operations`, jadi panggilan HTTP tidak ada di widget.

## Perilaku saat tersambung ke API

- **Pembaruan data.** Data dimuat saat masuk, saat berpindah tab, saat aplikasi dibuka lagi, setelah menyimpan, dan lewat tombol **Segarkan**.
- **Gagal simpan.** Pesan dari server tampil dan isian form tetap ada. Kirim ulang setelah koneksi putus memakai `Idempotency-Key` yang sama, jadi transaksi tidak tercatat dua kali.
- **Sesi.** Token diperbarui otomatis. Bila tidak bisa diperpanjang, pengguna kembali ke layar masuk.
- **Laporan stok.** Stok tercatat baru berubah setelah Supervisor memvalidasi laporan. Perbaikan laporan dikirim sebagai laporan baru karena API tidak mengubah laporan lama.
- **Penyerahan Sales.** Tugas antar dimulai dengan **Mulai antar**, lalu penyerahannya dicatat. Bila semua jumlah 0, tugas dicatat gagal dengan catatan selisih sebagai alasannya.
- **Foto.** Batas server 2 MB per foto, sedangkan mode demo 5 MB.

Belum ada layarnya: menolak permintaan toko, mengubah isi rencana AI, meninjau selisih penerimaan, dan riwayat penjualan toko. Endpoint-nya sudah tersedia di backend.

## Pengujian

```sh
flutter analyze
flutter test
```

[`test/stock_operations_test.dart`](test/stock_operations_test.dart) menguji aturan transaksi dalam demo. [`test/handoff_flow_test.dart`](test/handoff_flow_test.dart) menguji alur lintas peran dan kondisi khusus. [`test/api_workspace_test.dart`](test/api_workspace_test.dart) menguji sesi, kirim ulang, dan alur Toko dengan server tiruan.
