import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:stoq/presentation/dashboard_screen.dart';
import 'package:stoq/demo_role.dart';

Future<void> openToko(WidgetTester tester, {double scale = 1}) async {
  await tester.binding.setSurfaceSize(const Size(320, 568));
  tester.platformDispatcher.textScaleFactorTestValue = scale;
  addTearDown(() async {
    tester.platformDispatcher.clearTextScaleFactorTestValue();
    await tester.binding.setSurfaceSize(null);
  });
  await tester.pumpWidget(
    const MaterialApp(home: DashboardScreen(role: DemoRole.toko)),
  );
  await tester.pumpAndSettle();
}

Future<void> tapText(
  WidgetTester tester,
  String text, {
  bool last = false,
}) async {
  final matches = find.text(text);
  final target = last ? matches.last : matches.first;
  await tester.ensureVisible(target);
  await tester.tap(target);
  await tester.pumpAndSettle();
}

Future<void> enter(WidgetTester tester, int index, String value) async {
  final field = find.byType(TextFormField).at(index);
  await tester.ensureVisible(field);
  await tester.enterText(field, value);
  await tester.pumpAndSettle();
}

void main() {
  testWidgets(
    'Permintaan divalidasi dan muncul di riwayat tanpa mengubah stok',
    (tester) async {
      await openToko(tester);
      await tapText(tester, 'Minta barang');
      expect(find.text('Permintaan Barang'), findsOneWidget);
      await enter(tester, 0, '0');
      await tapText(tester, 'Kirim permintaan');
      expect(find.text('Isi jumlah minimal 1 unit.'), findsOneWidget);
      await enter(tester, 0, '7');
      await tapText(tester, 'Kirim permintaan');
      expect(find.text('Permintaan Terkirim'), findsOneWidget);
      await tapText(tester, 'Lihat riwayat');
      expect(find.text('Riwayat Transaksi'), findsOneWidget);
      await tapText(tester, 'Permintaan', last: false);
      expect(find.text('Kopi Sachet 20 g · 7 unit'), findsOneWidget);
      await tapText(tester, 'Stok', last: true);
      expect(find.text('248 unit tercatat di toko.'), findsOneWidget);
    },
  );

  testWidgets(
    'Lapor stok menerima nol dan bukti tidak membuka ulang formulir',
    (tester) async {
      await openToko(tester);
      await tapText(tester, 'Lapor stok');
      expect(find.text('Konfirmasi Stok Sisa'), findsOneWidget);
      await enter(tester, 0, '0');
      await tapText(tester, 'Konfirmasi stok sisa');
      expect(find.text('Stok Diperbarui'), findsOneWidget);
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      expect(find.text('Konfirmasi Stok Sisa'), findsNothing);
      await tapText(tester, 'Stok', last: true);
      expect(find.text('240 unit tercatat di toko.'), findsOneWidget);
    },
  );

  testWidgets(
    'Barang berselisih wajib diberi alasan dan hanya jumlah aktual masuk stok',
    (tester) async {
      await openToko(tester);
      await tapText(tester, 'Lihat semua');
      expect(find.text('Lacak Pengiriman'), findsOneWidget);
      await tapText(tester, 'Buka pengiriman #0248');
      await enter(tester, 0, '9');
      await tapText(tester, 'Konfirmasi penerimaan');
      expect(
        find.text('Isi alasan untuk selisih 1 unit Teh Celup Kotak.'),
        findsOneWidget,
      );
      await enter(tester, 2, 'Satu kotak tidak diserahkan');
      await tapText(tester, 'Konfirmasi penerimaan');
      expect(find.text('Catat penerimaan?'), findsOneWidget);
      await tester.sendKeyEvent(LogicalKeyboardKey.escape);
      await tester.pumpAndSettle();
      expect(find.text('Konfirmasi Penerimaan'), findsOneWidget);
      await tapText(tester, 'Konfirmasi penerimaan');
      await tapText(tester, 'Catat penerimaan');
      expect(find.text('Penerimaan Tercatat'), findsOneWidget);
      expect(find.text('15 unit diterima · Ada selisih'), findsOneWidget);
      await tapText(tester, 'Lihat riwayat');
      await tapText(tester, 'Penerimaan #0248');
      expect(
        find.textContaining('Satu kotak tidak diserahkan'),
        findsOneWidget,
      );
      await tapText(tester, 'Stok', last: true);
      expect(find.text('263 unit tercatat di toko.'), findsOneWidget);
    },
  );

  testWidgets(
    'Retur dibatasi kuota, batal tidak menyimpan, pengajuan tidak mengurangi stok',
    (tester) async {
      await openToko(tester, scale: 2);
      await tapText(tester, 'Retur barang');
      expect(find.text('Retur Barang'), findsOneWidget);
      await enter(tester, 0, '9');
      await tapText(tester, 'Kirim retur');
      expect(find.text('Maksimal 8 unit dari kiriman ini.'), findsOneWidget);
      await enter(tester, 0, '2');
      await tapText(tester, 'Kirim retur');
      await tapText(tester, 'Batal');
      expect(find.text('Retur Barang'), findsOneWidget);
      await tapText(tester, 'Kirim retur');
      await tapText(tester, 'Kirim retur', last: true);
      expect(find.text('Retur Terkirim'), findsOneWidget);
      await tapText(tester, 'Lihat riwayat');
      await tapText(tester, 'Retur');
      expect(find.text('#RET-004'), findsOneWidget);
      await tapText(tester, 'Stok', last: true);
      expect(find.text('248 unit tercatat di toko.'), findsOneWidget);
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets(
    'Kiriman yang sudah dicatat membuka bukti, bukan formulir kedua',
    (tester) async {
      await openToko(tester);
      await tapText(tester, 'Lihat semua');
      await tapText(tester, 'Pengiriman #0236');
      expect(
        find.text('Konfirmasi tersedia setelah barang tiba di toko.'),
        findsOneWidget,
      );
      await tester.tap(find.byTooltip('Kembali'));
      await tester.pumpAndSettle();
      await tapText(tester, 'Buka pengiriman #0248');
      await enter(tester, 0, '11');
      await tapText(tester, 'Konfirmasi penerimaan');
      expect(find.text('Maksimal 10 unit dari kiriman ini.'), findsOneWidget);
      await enter(tester, 0, '10');
      await tapText(tester, 'Konfirmasi penerimaan');
      await tapText(tester, 'Catat penerimaan');
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      await tapText(tester, 'Lihat penerimaan #0248');
      expect(find.text('Penerimaan #0248'), findsOneWidget);
      expect(find.byType(TextFormField), findsNothing);
      await tapText(tester, 'Stok', last: true);
      expect(find.text('264 unit tercatat di toko.'), findsOneWidget);
    },
  );

  testWidgets(
    'Retur alasan lain di layar ringkas bisa dikirim dengan keyboard terbuka',
    (tester) async {
      await openToko(tester, scale: 2);
      await tapText(tester, 'Retur barang');
      await tapText(tester, 'Kemasan rusak');
      await tapText(tester, 'Lainnya');
      await tapText(tester, 'Kirim retur');
      expect(find.text('Isi alasan retur.'), findsOneWidget);
      tester.view.devicePixelRatio = 1;
      tester.view.viewInsets = const FakeViewPadding(bottom: 295);
      addTearDown(tester.view.resetDevicePixelRatio);
      addTearDown(tester.view.resetViewInsets);
      await tester.pumpAndSettle();
      await enter(tester, 1, 'Label tidak sesuai');
      await tapText(tester, 'Kirim retur');
      expect(find.text('Kirim pengajuan retur?'), findsOneWidget);
      tester.view.resetViewInsets();
      await tester.pumpAndSettle();
      await tapText(tester, 'Kirim retur', last: true);
      expect(find.text('Retur Terkirim'), findsOneWidget);
      expect(tester.takeException(), isNull);
    },
  );
}
