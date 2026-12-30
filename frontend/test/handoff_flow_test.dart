import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:stoq/LoginScreen.dart';

Future<void> launch(WidgetTester tester, {double scale = 1}) async {
  await tester.binding.setSurfaceSize(const Size(320, 568));
  tester.platformDispatcher.textScaleFactorTestValue = scale;
  addTearDown(() async {
    tester.platformDispatcher.clearTextScaleFactorTestValue();
    await tester.binding.setSurfaceSize(null);
  });
  await tester.pumpWidget(const MaterialApp(home: LoginScreen()));
  await tester.pumpAndSettle();
}

Future<void> tap(
  WidgetTester tester,
  String label, {
  bool last = false,
  bool settle = true,
}) async {
  final matches = find.text(label);
  expect(matches, findsWidgets, reason: label);
  final target = last ? matches.last : matches.first;
  await tester.ensureVisible(target);
  await tester.tap(target);
  if (settle) {
    await tester.pumpAndSettle();
  } else {
    await tester.pump();
  }
}

Future<void> enter(WidgetTester tester, int field, String value) async {
  final finder = find.byType(TextFormField).at(field);
  await tester.ensureVisible(finder);
  await tester.enterText(finder, value);
  await tester.pumpAndSettle();
}

Future<void> finishDelay(WidgetTester tester) async {
  await tester.pump(const Duration(milliseconds: 800));
  await tester.pumpAndSettle();
}

Future<void> scenario(WidgetTester tester, String name) async {
  await tap(tester, 'Skenario handoff');
  await tap(tester, name);
}

Future<void> login(WidgetTester tester, String role) async {
  await tap(tester, role);
  await tap(tester, 'Masuk');
}

Future<void> exitRole(WidgetTester tester) async {
  await tap(tester, 'Beranda');
  final target = find.byTooltip('Ganti akun demo');
  await tester.ensureVisible(target);
  await tester.tap(target);
  await tester.pumpAndSettle();
}

void main() {
  testWidgets(
    'Permintaan Toko mengikuti rencana, penyerahan, dan penerimaan aktual',
    (tester) async {
      await launch(tester);
      await login(tester, 'Demo Toko');
      await tap(tester, 'Permintaan');
      await tap(tester, 'Buat permintaan');
      await enter(tester, 0, '5');
      await tap(tester, 'Kirim permintaan');
      expect(find.text('Permintaan Terkirim'), findsOneWidget);
      await exitRole(tester);
      await login(tester, 'Demo Supervisor');
      await tap(tester, 'AI Agent');
      await tap(tester, 'Susun rencana permintaan', settle: false);
      await finishDelay(tester);
      await tap(tester, 'Buka pengajuan AI Agent');
      expect(find.textContaining('#REQ-013'), findsWidgets);
      await tap(tester, 'Tinjau keputusan');
      await tap(tester, 'Setujui rencana');
      await tap(tester, 'Konfirmasi persetujuan');
      await exitRole(tester);
      await login(tester, 'Demo Sales');
      await tap(tester, 'Penugasan');
      await tap(tester, 'Buka pengiriman', last: true);
      await tap(tester, 'Konfirmasi penyerahan');
      await enter(tester, 0, '4');
      await enter(tester, 1, 'Satu kemasan rusak.');
      await tap(tester, 'Simpan pengiriman');
      await tap(tester, 'Catat penyerahan');
      expect(find.text('4 unit diserahkan'), findsOneWidget);
      await exitRole(tester);
      await login(tester, 'Demo Toko');
      await tap(tester, 'Lihat semua');
      await tap(tester, 'Pengiriman #0249');
      expect(find.text('Kopi Sachet 20 g · dikirim 4 unit'), findsWidgets);
      await enter(tester, 0, '3');
      await enter(tester, 1, 'Satu unit kurang.');
      await tap(tester, 'Konfirmasi penerimaan');
      await tap(tester, 'Catat penerimaan');
      expect(find.text('3 unit diterima · Ada selisih'), findsOneWidget);
      await tap(tester, 'Stok');
      expect(find.text('11 unit tercatat'), findsOneWidget);
      await tap(tester, 'Permintaan');
      expect(find.text('Ada selisih'), findsOneWidget);
      await tap(tester, 'Beranda');
      await tap(tester, 'Lihat semua');
      await tap(tester, 'Pengiriman #0249');
      expect(find.text('Penerimaan #0249'), findsOneWidget);
      expect(find.text('Konfirmasi penerimaan'), findsNothing);
    },
  );
  testWidgets(
    'Retur baru dianggap diambil setelah Sales mencatat jumlah aktual',
    (tester) async {
      await launch(tester);
      await login(tester, 'Demo Toko');
      await tap(tester, 'Retur barang');
      await tap(tester, 'Kirim retur');
      await tap(tester, 'Kirim retur', last: true);
      expect(find.text('Retur sedang ditinjau'), findsOneWidget);
      await exitRole(tester);
      await login(tester, 'Demo Supervisor');
      await tap(tester, 'AI Agent');
      await tap(tester, 'Susun rencana retur', settle: false);
      await finishDelay(tester);
      await tap(tester, 'Buka pengajuan AI Agent');
      await tap(tester, 'Tinjau keputusan');
      await tap(tester, 'Setujui rencana');
      await tap(tester, 'Konfirmasi persetujuan');
      await exitRole(tester);
      await login(tester, 'Demo Sales');
      await tap(tester, 'Penugasan');
      await tap(tester, 'Buka pengambilan retur', last: true);
      await tap(tester, 'Konfirmasi pengambilan');
      await enter(tester, 0, '1');
      await enter(tester, 1, 'Satu unit belum siap.');
      await tap(tester, 'Simpan retur');
      await tap(tester, 'Catat pengambilan');
      expect(find.text('1 unit diambil'), findsOneWidget);
      await exitRole(tester);
      await login(tester, 'Demo Toko');
      await tap(tester, 'Riwayat');
      await tap(tester, 'Retur');
      await tap(tester, '#RET-004');
      expect(find.text('Diambil'), findsOneWidget);
      expect(find.textContaining('1 dari 2 unit'), findsOneWidget);
    },
  );
  testWidgets(
    'Stok Toko memuat, gagal tanpa angka nol, lalu pulih dengan retry',
    (tester) async {
      await launch(tester, scale: 2);
      await scenario(tester, 'Gagal muat daftar');
      await login(tester, 'Demo Toko');
      await tap(tester, 'Stok', settle: false);
      expect(find.text('Memuat stok toko'), findsOneWidget);
      expect(find.text('0 unit tercatat di toko.'), findsNothing);
      await finishDelay(tester);
      expect(find.text('Stok belum bisa dimuat'), findsOneWidget);
      await tap(tester, 'Muat ulang stok', settle: false);
      await finishDelay(tester);
      expect(find.text('248 unit tercatat di toko.'), findsOneWidget);
      expect(find.text('8 unit tercatat'), findsOneWidget);
      await tap(tester, 'Segarkan stok', settle: false);
      await finishDelay(tester);
      expect(find.textContaining('Data terakhir pukul'), findsOneWidget);
      expect(find.text('8 unit tercatat'), findsOneWidget);
      await tap(tester, 'Kopi Sachet 20 g');
      expect(find.text('Konfirmasi Stok Sisa'), findsNothing);
    },
  );

  testWidgets(
    'Filter kosong reset ke semua transaksi tanpa membuat pengajuan',
    (tester) async {
      await launch(tester);
      await scenario(tester, 'Filter retur kosong');
      await login(tester, 'Demo Toko');
      await tap(tester, 'Riwayat');
      await tap(tester, 'Retur');
      expect(find.text('Belum ada retur'), findsOneWidget);
      await tap(tester, 'Tampilkan semua transaksi');
      expect(find.text('Permintaan #REQ-012'), findsOneWidget);
      expect(find.text('Retur #RET-003'), findsNothing);
    },
  );

  testWidgets('Empty stock links to empty shipments and then to new requests', (
    tester,
  ) async {
    await launch(tester, scale: 2);
    await scenario(tester, 'Data kosong');
    await login(tester, 'Demo Toko');
    expect(find.text('Pengiriman #0248'), findsNothing);
    await tap(tester, 'Stok');
    expect(find.text('Belum ada stok tercatat'), findsOneWidget);
    await tap(tester, 'Buka pengiriman');
    expect(find.text('Belum ada pengiriman'), findsOneWidget);
    expect(find.textContaining('#0248'), findsNothing);
    await tap(tester, 'Buka daftar permintaan');
    expect(find.text('Belum ada permintaan'), findsOneWidget);
    expect(find.text('#REQ-012'), findsNothing);
    await tap(tester, 'Buat permintaan');
    await enter(tester, 0, '2');
    await tap(tester, 'Kirim permintaan');
    expect(find.text('Permintaan Terkirim'), findsOneWidget);
    await tap(tester, 'Permintaan');
    expect(find.text('#REQ-013'), findsOneWidget);
  });

  testWidgets(
    'Gagal menyimpan menjaga jumlah dan catatan, retry mencatat tepat sekali',
    (tester) async {
      await launch(tester, scale: 2);
      await scenario(tester, 'Gagal simpan laporan');
      await login(tester, 'Demo Sales');
      await tap(tester, 'Stok');
      await enter(tester, 0, '15');
      await enter(tester, 1, 'Dihitung ulang.');
      await tap(tester, 'Simpan laporan', settle: false);
      expect(find.text('Sedang menyimpan…'), findsOneWidget);
      await finishDelay(tester);
      expect(
        find.text('Koneksi terputus. Isi laporan masih ada.'),
        findsOneWidget,
      );
      expect(find.text('15'), findsOneWidget);
      expect(find.text('Dihitung ulang.'), findsOneWidget);
      await tap(tester, 'Kirim ulang laporan', settle: false);
      await finishDelay(tester);
      expect(find.text('Laporan Tersimpan'), findsOneWidget);
      await tap(tester, 'Lihat riwayat');
      expect(find.text('Stok bawaan · Rute Waru'), findsOneWidget);
    },
  );

  testWidgets(
    'Login gagal mengunci tombol sampai input berubah dan mempertahankan email',
    (tester) async {
      await launch(tester);
      await scenario(tester, 'Kredensial keliru');
      await enter(tester, 1, 'salah');
      await tap(tester, 'Masuk');
      expect(find.text('Email atau kata sandi tidak cocok.'), findsOneWidget);
      final button = find.widgetWithText(FilledButton, 'Masuk');
      expect(tester.widget<FilledButton>(button).onPressed, isNull);
      expect(find.text('spv@stoq.example'), findsOneWidget);
      expect(
        tester.widget<EditableText>(find.byType(EditableText).last).obscureText,
        isTrue,
      );
      await enter(tester, 1, '');
      expect(tester.widget<FilledButton>(button).onPressed, isNotNull);
      await tap(tester, 'Masuk');
      expect(find.text('Dashboard Operasional'), findsOneWidget);
    },
  );

  testWidgets('Cek hasil saat respons hilang tidak membuat laporan kedua', (
    tester,
  ) async {
    await launch(tester);
    await scenario(tester, 'Respons simpan tertunda');
    await login(tester, 'Demo Sales');
    await tap(tester, 'Stok');
    await enter(tester, 0, '6');
    await tap(tester, 'Simpan laporan', settle: false);
    await finishDelay(tester);
    expect(
      find.text('Konfirmasi belum diterima. Cek hasil sebelum mengirim ulang.'),
      findsOneWidget,
    );
    await tap(tester, 'Cek hasil simpan');
    expect(find.text('Laporan Tersimpan'), findsOneWidget);
    await tap(tester, 'Lihat riwayat');
    expect(find.text('Stok bawaan · Rute Waru'), findsOneWidget);
    await exitRole(tester);
    await login(tester, 'Demo Supervisor');
    await tap(tester, 'Validasi Laporan');
    expect(find.text('LPR-022 · Stok bawaan · Rute Waru'), findsOneWidget);
    expect(find.textContaining('LPR-023'), findsNothing);
  });

  testWidgets(
    'Login offline menampilkan aksi coba lagi, bukan kesalahan kredensial',
    (tester) async {
      await launch(tester, scale: 2);
      await scenario(tester, 'Koneksi login terputus');
      await tap(tester, 'Masuk');
      expect(
        find.text('Tidak bisa terhubung. Periksa koneksi lalu coba lagi.'),
        findsOneWidget,
      );
      expect(find.text('Email atau kata sandi tidak cocok.'), findsNothing);
      await tap(tester, 'Coba lagi');
      expect(find.text('Dashboard Operasional'), findsOneWidget);
    },
  );

  testWidgets('Penugasan dan Audit Log kosong tetap memiliki akses cepat', (
    tester,
  ) async {
    await launch(tester, scale: 2);
    await scenario(tester, 'Data kosong');
    await login(tester, 'Demo Sales');
    await tap(tester, 'Penugasan');
    expect(find.text('Belum ada tugas hari ini'), findsOneWidget);
    await tap(tester, 'Catat kunjungan toko');
    expect(find.text('Kunjungan Toko'), findsOneWidget);
    await exitRole(tester);
    await login(tester, 'Demo Supervisor');
    await tap(tester, 'AI Agent');
    expect(find.text('Tidak ada rencana tertunda'), findsOneWidget);
    await tap(tester, 'Riwayat & Audit Log');
    expect(find.text('Belum ada keputusan'), findsOneWidget);
    await tap(tester, 'Buka AI Agent');
    expect(find.text('AI Agent Recap'), findsOneWidget);
  });

  testWidgets('Penugasan Sales membedakan gagal muat dari daftar kosong', (
    tester,
  ) async {
    await launch(tester);
    await scenario(tester, 'Gagal muat daftar');
    await login(tester, 'Demo Sales');
    await tap(tester, 'Penugasan', settle: false);
    expect(find.text('Memuat penugasan'), findsOneWidget);
    await finishDelay(tester);
    expect(find.text('Tugas belum bisa dimuat'), findsOneWidget);
    expect(find.text('Belum ada tugas hari ini'), findsNothing);
    await tap(tester, 'Muat ulang penugasan', settle: false);
    await finishDelay(tester);
    expect(find.text('Buka pengiriman'), findsOneWidget);
  });
}
