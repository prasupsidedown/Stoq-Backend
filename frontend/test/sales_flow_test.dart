import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:stoq/presentation/dashboard_screen.dart';
import 'package:stoq/demo_role.dart';

Future<void> _openSales(WidgetTester tester, {double textScale = 1}) async {
  await tester.binding.setSurfaceSize(const Size(320, 568));
  tester.platformDispatcher.textScaleFactorTestValue = textScale;
  addTearDown(() async {
    tester.platformDispatcher.clearTextScaleFactorTestValue();
    await tester.binding.setSurfaceSize(null);
  });
  await tester.pumpWidget(
    const MaterialApp(home: DashboardScreen(role: DemoRole.sales)),
  );
  await tester.pumpAndSettle();
}

Future<void> _tap(
  WidgetTester tester,
  String label, {
  bool last = false,
}) async {
  final finder = last ? find.text(label).last : find.text(label).first;
  await tester.ensureVisible(finder);
  await tester.pump();
  await tester.tap(finder);
  await tester.pumpAndSettle();
}

Future<void> _enter(WidgetTester tester, int index, String text) async {
  final finder = find.byType(TextFormField).at(index);
  await tester.ensureVisible(finder);
  await tester.enterText(finder, text);
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('Penyerahan mencatat jumlah aktual dan tidak menandai Diterima', (
    tester,
  ) async {
    await _openSales(tester);
    await _tap(tester, 'Buka pengiriman');
    expect(find.text('Pengiriman Barang'), findsOneWidget);
    await _tap(tester, 'Konfirmasi penyerahan');
    await _enter(tester, 0, '11');
    await _tap(tester, 'Simpan pengiriman');
    expect(find.text('Maksimal 10 unit.'), findsOneWidget);
    await _enter(tester, 0, '9');
    await _tap(tester, 'Simpan pengiriman');
    expect(find.text('Isi catatan untuk menjelaskan selisih.'), findsOneWidget);
    await _enter(tester, 2, 'Satu kotak ditolak.');
    await _tap(tester, 'Simpan pengiriman');
    expect(find.text('Catat barang diserahkan?'), findsOneWidget);
    await tester.sendKeyEvent(LogicalKeyboardKey.escape);
    await tester.pumpAndSettle();
    expect(find.text('Konfirmasi Pengiriman'), findsOneWidget);
    await _tap(tester, 'Simpan pengiriman');
    await _tap(tester, 'Catat penyerahan');
    expect(find.text('Pengiriman Tercatat'), findsOneWidget);
    expect(find.text('15 unit diserahkan'), findsOneWidget);
    await tester.binding.handlePopRoute();
    await tester.pumpAndSettle();
    expect(find.text('Konfirmasi Pengiriman'), findsNothing);
    expect(find.text('Konfirmasi penyerahan'), findsNothing);
    await _tap(tester, 'Riwayat');
    expect(find.text('Riwayat Aktivitas'), findsOneWidget);
    await _tap(tester, 'Toko Immortal');
    expect(find.text('Diserahkan'), findsOneWidget);
    expect(find.textContaining('Satu kotak ditolak.'), findsOneWidget);
    expect(find.text('Diterima'), findsNothing);
    await _tap(tester, 'Beranda');
    expect(find.text('9 / 12'), findsOneWidget);
  });

  testWidgets(
    'Retur tidak bisa melampaui target atau tercatat sebelum konfirmasi',
    (tester) async {
      await _openSales(tester, textScale: 2);
      await _tap(tester, 'Penugasan');
      expect(find.text('Penugasan AI Agent'), findsOneWidget);
      await _tap(tester, 'Buka pengambilan retur');
      await _tap(tester, 'Konfirmasi pengambilan');
      await _enter(tester, 0, '5');
      await _tap(tester, 'Simpan retur');
      expect(find.text('Maksimal 4 unit.'), findsOneWidget);
      await _enter(tester, 0, '3');
      await _enter(tester, 1, 'Satu unit belum tersedia.');
      await _tap(tester, 'Simpan retur');
      await _tap(tester, 'Batal');
      expect(find.text('Konfirmasi Retur'), findsOneWidget);
      await _tap(tester, 'Simpan retur');
      await _tap(tester, 'Catat pengambilan');
      expect(find.text('3 unit diambil'), findsOneWidget);
      await _tap(tester, 'Penugasan');
      await _tap(tester, 'Lihat bukti pengambilan');
      expect(find.text('Diambil'), findsOneWidget);
      expect(find.byType(TextFormField), findsNothing);
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets('Pengambilan nol mencatat hasil Tidak diambil', (tester) async {
    await _openSales(tester);
    await _tap(tester, 'Penugasan');
    await _tap(tester, 'Buka pengambilan retur');
    await _tap(tester, 'Konfirmasi pengambilan');
    await _enter(tester, 0, '0');
    await _enter(tester, 1, 'Toko tutup.');
    await _tap(tester, 'Simpan retur');
    await _tap(tester, 'Catat pengambilan');
    expect(find.text('Tidak ada barang yang diambil'), findsOneWidget);
    await _tap(tester, 'Lihat riwayat');
    await _tap(tester, 'Toko Mexico');
    expect(find.text('Tidak diambil'), findsOneWidget);
    expect(find.text('Diambil'), findsNothing);
  });

  testWidgets(
    'Laporan stok menerima nol dan menyimpan lokasi serta produk yang dipilih',
    (tester) async {
      await _openSales(tester, textScale: 2);
      await _tap(tester, 'Stok');
      expect(find.text('Laporan Stok'), findsOneWidget);
      await _tap(tester, 'Simpan laporan');
      expect(find.text('Isi jumlah bulat, minimal 0 unit.'), findsOneWidget);
      await _tap(tester, 'Stok bawaan · Rute Waru');
      await _tap(tester, 'Gudang distributor', last: true);
      await _tap(tester, 'Teh Celup Kotak');
      await _tap(tester, 'Kopi Sachet 20 g', last: true);
      for (final (label, amount) in [
        ('Tambah satu unit', '1'),
        ('Kurangi satu unit', '0'),
      ]) {
        final step = find.byTooltip(label);
        await tester.ensureVisible(step);
        await tester.tap(step);
        await tester.pumpAndSettle();
        expect(
          tester
              .widget<EditableText>(find.byType(EditableText).first)
              .controller
              .text,
          amount,
        );
        expect(find.text('Isi jumlah bulat, minimal 0 unit.'), findsNothing);
      }
      await _tap(tester, 'Simpan laporan');
      expect(find.text('Laporan Tersimpan'), findsOneWidget);
      await _tap(tester, 'Lihat riwayat');
      await _tap(tester, 'Gudang distributor');
      expect(find.textContaining('0 unit Kopi Sachet 20 g'), findsOneWidget);
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets(
    'Kunjungan menyimpan toko, hasil, dan catatan dengan keyboard terbuka',
    (tester) async {
      await _openSales(tester, textScale: 2);
      await _tap(tester, 'Catat kunjungan toko');
      expect(find.text('Kunjungan Toko'), findsOneWidget);
      await _tap(tester, 'Simpan kunjungan');
      expect(find.text('Pilih hasil kunjungan.'), findsOneWidget);
      await _tap(tester, 'Toko Awas Ombak');
      await _tap(tester, 'Toko Mexico', last: true);
      final outcome = find.byType(DropdownButton<String>).last;
      await tester.ensureVisible(outcome);
      await tester.tap(outcome);
      await tester.pumpAndSettle();
      await _tap(tester, 'Toko tutup', last: true);
      tester.view.devicePixelRatio = 1;
      tester.view.viewInsets = const FakeViewPadding(bottom: 290);
      addTearDown(tester.view.resetDevicePixelRatio);
      addTearDown(tester.view.resetViewInsets);
      await tester.pumpAndSettle();
      await _enter(tester, 0, 'Jadwalkan ulang.');
      await _tap(tester, 'Simpan kunjungan');
      tester.view.resetViewInsets();
      await tester.pumpAndSettle();
      expect(find.text('Kunjungan Tercatat'), findsOneWidget);
      await _tap(tester, 'Lihat riwayat');
      await _tap(tester, 'Toko Mexico');
      expect(find.textContaining('Toko tutup'), findsOneWidget);
      expect(find.textContaining('Jadwalkan ulang.'), findsOneWidget);
      expect(tester.takeException(), isNull);
    },
  );
}
