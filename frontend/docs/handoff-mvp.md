# STOQ · Handoff frontend MVP

**Sumber desain:** dokumen FigCraft `STOQ DESIGN - Supervisor 2026-12-22`. Halaman **Toko**, **Sales**, dan **Supervisor** berisi alur utama dan konfirmasi yang terhubung ke prototipe. **Handoff MVP · Flutter** berisi spesimen kondisi UI. **00 · Design System** menjadi acuan komponen dan aset yang sudah ada. Angka, rute, nama, dan tanggal di prototipe adalah data contoh.

Handoff ini menetapkan tampilan dan perilaku frontend. Nama route, nama status internal, dan aturan pertukaran data di bawah ini adalah acuan implementasi, bukan kontrak API yang sudah tersedia.

## Cara mencoba di Flutter

- Jalankan `flutter run` dan pilih akun demo. Dari layar login, **Skenario handoff** membuka simulasi kosong, gagal muat, gagal simpan, respons simpan tertunda, serta login gagal. Memilih skenario baru mengulang data demo. Berganti akun tanpa mengganti skenario mempertahankan transaksi dalam sesi yang sama.
- **Gagal muat daftar:** buka Stok (Toko) atau Penugasan (Sales), muat ulang, lalu segarkan lagi untuk melihat data lama dipertahankan dengan aksi terkait diblokir. **Respons simpan tertunda:** simpan laporan Sales dan gunakan **Cek hasil simpan** untuk membuka bukti tanpa mengirim ulang.
- **Demo normal:** buat permintaan Kopi Sachet 20 g dari Toko. Masuk sebagai Supervisor → **AI Agent → Susun rencana permintaan** → tinjau dan setujui. Masuk sebagai Sales, buka tugas berdasarkan ID permintaan dan catat penyerahan. Kembali sebagai Toko, buka kiriman baru dan catat penerimaan. Untuk retur, ajukan dari Toko lalu gunakan **Susun rencana retur** di Supervisor sebelum Sales mencatat pengambilan.
- Jalankan `flutter test test/handoff_flow_test.dart`. Login, kalkulasi, data, dan gangguan jaringan di atas adalah simulasi dalam memori. Belum ada autentikasi, penyimpanan permanen, server, atau layanan AI produksi.

### Cek tampilan handoff

| Variasi FigCraft | Cara membuka di Flutter |
| --- | --- |
| Toko, Sales, Supervisor, dan Audit Log kosong | Pilih **Data kosong**. Buka **Stok** Toko, **Penugasan** Sales, atau **AI Agent** Supervisor. Dari panel AI Agent, buka **Riwayat & Audit Log**. Dari stok Toko, **Buka pengiriman → Buka daftar permintaan** menguji dua daftar kosong yang lain. |
| Filter retur kosong | Pilih **Filter retur kosong** → Toko → **Riwayat → Retur**. **Tampilkan semua transaksi** kembali ke riwayat yang masih punya permintaan dan penerimaan. |
| Memuat dan gagal (Toko/Sales) | Pilih **Gagal muat daftar**, lalu buka **Stok** Toko atau **Penugasan** Sales. Coba muat ulang dan segarkan lagi untuk melihat perbedaan gagal pertama dan gagal saat data lama masih tersedia. |
| Memuat, gagal, dan stok berubah (Supervisor) | Validasi laporan stok lalu tinjau rencana lama. **Muat rencana terbaru** menampilkan proses kalkulasi. Untuk gagal, catat dan validasi stok nol pada kedua produk gudang, lalu ulangi kalkulasi. |
| Menyimpan dan gagal menyimpan (Sales) | Pilih **Gagal simpan laporan** → Sales → **Stok**. Pesan gagal muncul di atas **Kirim ulang laporan** tanpa menghapus form. Foto hanya dilampirkan lokal di demo. |
| Penerimaan berselisih dan retur 320 dp | Ubah jumlah penerimaan dari acuan kirim, atau masukkan retur yang melebihi kuota. Field menampilkan alasan yang harus diisi atau batas jumlah yang sah. |
| Kredensial keliru | Pilih **Kredensial keliru** lalu masukkan kata sandi contoh. Pesan muncul di kolom kata sandi dan tombol masuk aktif lagi setelah input diubah. |

Onboarding hanya muncul saat pertama membuka aplikasi atau setelah data lokal dihapus. Selesai maupun **Lewati** menyimpan preferensi lokal. Dalam demo distribusi, permintaan tanpa stok tetap menunggu, tetapi tidak menahan permintaan berikutnya yang bisa dilayani. Spesimen kontrol dan panduan FigCraft adalah acuan komponen, bukan layar tambahan.

## Route dan navigasi

| Peran | Tab | Layar turunan |
| --- | --- | --- |
| Toko | Beranda, Permintaan, Stok, Riwayat | Lacak pengiriman, konfirmasi penerimaan, buat permintaan, konfirmasi stok sisa, retur, bukti transaksi |
| Sales | Beranda, Penugasan, Stok, Riwayat | Pengiriman, pengambilan retur, konfirmasi jumlah diserahkan/diambil, kunjungan, laporan stok, bukti aktivitas |
| Supervisor | Beranda, Stok, Sales, AI Agent | Monitoring stok/Sales, validasi laporan, pengajuan, tinjau keputusan, riwayat dan Audit Log, hasil keputusan |

- Rute masuk: splash → onboarding pada penggunaan pertama → login → beranda sesuai peran dari sesi. Pilihan akun demo hanya untuk mode demo. Untuk sesi berakhir, kembali ke login; untuk akses ditolak, beri penjelasan dan jalan kembali ke beranda peran. Peran dan cakupan data dicek lagi oleh server.
- Pertahankan tab aktif, posisi scroll daftar, dan filter ketika masuk detail lalu kembali. Saat selesai menyimpan, buka hasil yang spesifik terhadap tindakan. `Kembali` atau tombol sistem dari hasil tidak membuka lagi form yang sudah dikirim.
- Status kosong, loading, gagal, dan konflik adalah state dari layar yang sama. Di **Handoff MVP · Flutter**, lima baris pertama memakai urutan kolom Toko, Sales, Supervisor. Tiap contoh mempertahankan header dan navbar layar induknya. Baris terakhir berisi validasi retur 320 dp, login gagal, dan spesimen kontrol.

## Siklus MVP lintas peran

| Langkah | Apa yang terlihat dan kapan berubah |
| --- | --- |
| 1. Toko minta stok | Setelah server menerima permintaan, tampilkan bukti dan status **Menunggu persetujuan**. Permintaan tidak menambah stok. |
| 2. Supervisor meninjau AI | Tampilkan produk, jumlah, alasan prioritas, asal/tujuan, dan waktu data stok yang dipakai bila tersedia. Bedakan input yang diketahui dari alasan yang tidak tersedia. Kalkulasi tidak otomatis menerbitkan tugas. |
| 3. Supervisor memutuskan | Persetujuan yang berhasil menerbitkan tugas ke Sales dan dicatat di Audit Log. Penolakan dan susun ulang menyimpan alasan. Saat rencana baru siap, statusnya kembali **Menunggu tinjauan**. |
| 4. Sales mencatat penyerahan | Simpan jumlah aktual per produk dan catatan jika berbeda dari penugasan. Tampilkan **Diserahkan**, bukan **Diterima**. |
| 5. Toko mencatat penerimaan | Bandingkan jumlah per produk dengan jumlah yang diserahkan Sales. Jika berbeda, minta alasan dan tandai **Ada selisih**. Saat server mengonfirmasi, tambah stok hanya sebesar jumlah yang diterima dan tampilkan bukti di Riwayat. |
| Retur | Pengajuan Toko masuk **Sedang ditinjau**. Saat Sales mencatat pengambilan, jumlah aktual dan status **Diambil** masuk riwayat. Pengajuan tidak diperlakukan sebagai retur yang sudah diambil. |
| Laporan stok | Sales mengirim laporan, Supervisor dapat memvalidasi atau meminta perbaikan dengan alasan. Perbaikan kembali ke laporan asal. Keputusan dicatat dalam Audit Log. |

Untuk fixture integrasi, hubungkan permintaan, rencana, tugas, dan kiriman lewat ID data. `KIR-024` adalah contoh ID tugas Sales, `#0248` adalah contoh ID kiriman Toko. Keduanya mencontohkan muatan yang sama: 10 Teh Celup Kotak dan 6 Kopi Sachet 20 g. Jangan menyamakan ID tugas dengan ID kiriman atau menganggap semua angka di layar demo berasal dari satu transaksi.

## Kondisi UI

| Kondisi | Perlakuan |
| --- | --- |
| Pengambilan pertama | Pertahankan judul layar, tampilkan indikator tak tentu dengan teks spesifik, mis. “Memuat penugasan”. Jangan tampilkan angka `0` sampai data berhasil dimuat. |
| Segarkan daftar dengan data lama | Pertahankan daftar dan filter. Jika gagal, beri banner dengan waktu terakhir diperbarui dan aksi muat ulang. Tandai data lama; blokir aksi yang perlu jumlah/status terkini. |
| Kosong tanpa filter | Stok Toko: “Belum ada stok tercatat” → buka pengiriman. Permintaan: “Belum ada permintaan” → buat permintaan. Pengiriman: “Belum ada pengiriman” → buka Daftar Permintaan. Penugasan Sales: “Belum ada tugas hari ini” → catat kunjungan toko. AI Supervisor: “Tidak ada rencana tertunda” → pantau stok. Riwayat dan Audit Log tetap tersedia lewat Akses cepat. Dashboard dan monitoring: pertahankan navigasi, ganti blok tanpa data dengan pesan yang menyebut cakupan (tanggal, toko, atau rute). Riwayat baru cukup menjelaskan kapan aktivitas pertama akan muncul. |
| Kosong karena filter | Nama filter tetap terlihat. Aksi “Tampilkan semua transaksi” menghapus filter, bukan membuat transaksi baru. |
| Gagal memuat, offline, atau timeout | Jelaskan data yang gagal dimuat. Muat ulang hanya mengulang baca. Jangan tampilkan empty state untuk kegagalan jaringan. |
| AI sedang menghitung / gagal | Tampilkan “Menyusun ulang rencana” selama proses, termasuk bila pengguna kembali ke daftar. Saat gagal, sediakan “Coba susun ulang” dan Audit Log. Jangan membuka rencana baru sampai ada hasil. |
| Validasi lokal | Pesan di bawah kolom, fokus ke kolom pertama yang keliru, nilai yang valid tidak hilang. Jangan mengirim form yang belum valid. Satuan `unit` ditampilkan di luar nilai angka. |
| Menyimpan / gagal simpan | Selama mutasi, nonaktifkan tombol dan beri label “Sedang menyimpan…”. Jika pasti gagal, pertahankan input dan lampiran, lalu sediakan kirim ulang. Jika status belum diketahui karena timeout, cek hasil transaksi sebelum mengulang agar tidak tercatat dua kali. |
| Data berubah / aksi sudah dilakukan | Blokir aksi lama. Tawarkan muat ulang, tampilkan nilai terbaru, dan minta tinjau ulang. Jika sudah diproses, buka hasil yang ada. |
| Login gagal | Satukan respons akun/kata sandi keliru. Pertahankan email, jangan tampilkan kata sandi. Nonaktifkan “Masuk” hingga pengguna mengubah kredensial. Untuk putus koneksi, tampilkan pesan jaringan terpisah dan izin untuk mencoba lagi. |

### Input dan konfirmasi

- **Permintaan:** produk wajib; jumlah bulat `> 0`. **Stok aktual:** bilangan bulat `≥ 0`; nol valid. **Penerimaan/penyerahan:** catat per produk, maksimal jumlah yang diserahkan/ditugaskan. Jika ada selisih, minta catatan dan tampilkan jumlah acuan serta jumlah aktual. **Retur:** produk dari kiriman yang sudah diterima, jumlah bulat `> 0`, maksimal jumlah yang masih bisa diretur, dan alasan wajib. Untuk alasan “Lainnya”, minta detail.
- **Laporan Sales:** pilihan lokasi dan produk wajib. Foto opsional, maksimal tiga sesuai desain; unggah menampilkan progres terpisah dan foto gagal bisa dicoba ulang atau dihapus. Pertahankan input ketika keluar dari pemilih foto. Untuk kunjungan, pilih toko dan hasil kunjungan.
- **Konfirmasi:** pakai bottom sheet untuk penerimaan, retur, penyelesaian tugas Sales, dan keputusan Supervisor. Tampilkan dampaknya, sediakan “Batal”, lalu kirim hanya setelah tombol konfirmasi ditekan. `Kembali`/Escape menutup sheet sebelum pengiriman dan mengembalikan fokus ke pemicu.
- **Alasan keputusan:** tolak rencana, minta susun ulang, dan minta perbaikan wajib mengisi alasan. Sheet kosong menonaktifkan konfirmasi. `Isi contoh alasan (prototipe)` di FigCraft menyimulasikan input; di Flutter gantikan dengan kolom multiline nyata. Modal lapisan dasar memakai latar solid agar keterangan dan tindakan terbaca di atas layar yang dimatikan.
- Tampilkan bukti sukses dan perbarui data terkait hanya setelah server mengonfirmasi. Jangan menebak ID, batas stok, waktu aktual, ataupun alasan AI bila tidak ada di respons.

## Komponen dan token

| Komponen | Ukuran dan keputusan slicing |
| --- | --- |
| `RoleScaffold` | Acuan **390 × 860 dp**, uji juga **320 × 568 dp**. Margin horizontal 20; spasi 8/12/16/24. `SafeArea`, `Expanded` untuk konten yang bisa digulir, dan area aksi di atas navbar. Jangan salin koordinat `y` absolut. |
| Navbar | Acuan tinggi 66, radius 24. Empat tujuan memuat ikon **dan** teks; target 48 dp, lebar dibagi rata. Pada teks besar, izinkan label menjadi dua baris dan navbar tumbuh. Elemen aktif berikon lime dan status terpilih dibacakan. |
| Tipografi | Montserrat Bold 24/32 untuk judul layar, 18/24 untuk judul bagian. Instrument Sans 16/24 untuk body/form, 15/20 Semibold untuk aksi, 14/20 metadata, 12/16 badge. Pertahankan skala sistem, judul boleh membungkus. |
| Field / tombol | Tinggi minimum 48, radius 12/14–16. Field selalu punya label, pesan error, dan bantuan bila perlu. Lime (`#96EB14`) khusus aksi utama; teks `#12221C` / sekunder `#354E44`. Fokus terlihat: outline 2 dp `#13533B` di permukaan terang. |
| Kartu / glass | Radius 18–22 pada panel, permukaan mint-putih. Glass cukup di navbar dan satu panel fokus untuk membedakan lapisan; gunakan permukaan gelap solid `#233C36` sebagai fallback navbar, dan permukaan terang `#F9FFFC` untuk kartu. Jangan blur daftar panjang atau semua kartu. |
| Status | Menunggu `#FFF0CC`/`#714306`; tercatat `#CFF3DD`/`#13533B`; gagal/ditolak `#FFE1DE`/`#852421`. Tampilkan label, jangan bedakan hanya lewat warna. |
| Bottom sheet | Radius 24, scrim `#102920` 44%, isi dapat digulir dan aksi melebar/tersusun vertikal bila diperlukan. Ikuti inset keyboard. Fokus terkunci di sheet saat terbuka. |

Aset merek yang sudah ada di Flutter: `assets/fonts/` dan `assets/icons/`. Gradien mint mengikuti desain STOQ; gunakan lime untuk mengarahkan pengguna ke keputusan utama. Gunakan bentuk kartu untuk mengelompokkan satu transaksi atau satu keputusan, bukan sebagai pembungkus setiap baris.

## Kriteria terima slicing

1. Pada 320 dan 390 dp, termasuk teks 200%, konten dan pesan terbaca tanpa scroll horizontal. Input fokus berada di atas keyboard, CTA tetap bisa dicapai, dan tab/aksi dapat dipakai dengan keyboard maupun pembaca layar.
2. Jalankan fixture lintas peran dari permintaan hingga penerimaan. Status, jumlah per produk, dan riwayat konsisten. Rekam juga penerimaan berselisih dan retur.
3. Uji kondisi awal, filter kosong, muat ulang, kehilangan koneksi saat simpan, alasan wajib, serta rencana yang berubah sebelum disetujui. Percobaan ulang tidak boleh membuat permintaan, tugas, atau pergerakan stok ganda.
4. Uji batal, konfirmasi, dan kembali dari bukti transaksi. Batal tidak mengubah data; bukti yang sudah disimpan tidak bisa memicu pengiriman ulang dari layar sebelumnya.
5. Gunakan Preview/Present **di FigCraft** untuk memeriksa bottom sheet dan navigasi lintas halaman. Ekspor HTML FigCraft tidak membawa fitur tersebut secara penuh.
