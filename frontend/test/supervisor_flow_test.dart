import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:stoq/LoginScreen.dart';
import 'package:stoq/presentation/dashboard_screen.dart';

Future<void> _launch(
  WidgetTester tester, {
  bool login = false,
  double scale = 1,
}) async {
  await tester.binding.setSurfaceSize(const Size(320, 568));
  tester.platformDispatcher.textScaleFactorTestValue = scale;
  addTearDown(() async {
    tester.platformDispatcher.clearTextScaleFactorTestValue();
    await tester.binding.setSurfaceSize(null);
  });
  await tester.pumpWidget(
    MaterialApp(
      home: login
          ? const LoginScreen()
          : const DashboardScreen(role: DemoRole.supervisor),
    ),
  );
  await tester.pumpAndSettle();
  if (login) await _tap(tester, 'Masuk');
}

Future<void> _tap(
  WidgetTester tester,
  String label, {
  bool last = false,
}) async {
  final all = find.text(label);
  final target = last ? all.last : all.first;
  await tester.ensureVisible(target);
  await tester.tap(target);
  await tester.pumpAndSettle();
}

Future<void> _review(WidgetTester tester) async {
  await _tap(tester, 'AI Agent');
  await _tap(tester, 'Buka pengajuan AI Agent');
  await _tap(tester, 'Tinjau keputusan');
  expect(find.text('Approval & Replanning'), findsOneWidget);
}

Future<void> _switchRole(WidgetTester tester, String role) async {
  await _tap(tester, 'Beranda');
  final change = find.byTooltip('Ganti akun demo');
  await tester.ensureVisible(change);
  await tester.tap(change);
  await tester.pumpAndSettle();
  await _tap(tester, role);
  await _tap(tester, 'Masuk');
}

void main() {
  testWidgets(
    'Persetujuan menerbitkan tiga tugas demo dan mencatat satu keputusan',
    (tester) async {
      await _launch(tester, login: true);
      await _review(tester);
      await _tap(tester, 'Setujui rencana');
      expect(find.text('Setujui rencana AI-022?'), findsOneWidget);
      await tester.sendKeyEvent(LogicalKeyboardKey.escape);
      await tester.pumpAndSettle();
      expect(find.text('Rencana Disetujui'), findsNothing);
      await _tap(tester, 'Setujui rencana');
      await _tap(tester, 'Konfirmasi persetujuan');
      expect(find.text('Rencana Disetujui'), findsOneWidget);
      await _tap(tester, 'Buka Audit Log');
      expect(find.text('Rencana disetujui · AI-022'), findsOneWidget);
      await _tap(tester, 'Buka rencana AI-022');
      expect(find.text('Setujui rencana'), findsNothing);
      await _switchRole(tester, 'Demo Sales');
      await _tap(tester, 'Penugasan');
      expect(find.text('Terbit dari AI-022'), findsNWidgets(3));
      await _tap(tester, 'Buka realokasi stok');
      expect(find.text('Realokasi Stok'), findsOneWidget);
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets('Penolakan menolak alasan kosong dan tidak menerbitkan tugas', (
    tester,
  ) async {
    await _launch(tester, login: true, scale: 2);
    await _review(tester);
    await _tap(tester, 'Lihat alasan rekomendasi');
    expect(find.textContaining('Alasan pemilihan rute'), findsOneWidget);
    await tester.binding.handlePopRoute();
    await tester.pumpAndSettle();
    await _tap(tester, 'Tolak rencana');
    final confirm = find.widgetWithText(FilledButton, 'Konfirmasi penolakan');
    await tester.enterText(find.byType(TextFormField), '   ');
    await tester.pumpAndSettle();
    expect(tester.widget<FilledButton>(confirm).onPressed, isNull);
    await tester.enterText(find.byType(TextFormField), 'Tujuan tidak sesuai.');
    await tester.pumpAndSettle();
    await _tap(tester, 'Konfirmasi penolakan');
    expect(find.text('Rencana Ditolak'), findsOneWidget);
    await _tap(tester, 'Buka Audit Log');
    expect(find.text('Alasan: Tujuan tidak sesuai.'), findsOneWidget);
    await _switchRole(tester, 'Demo Sales');
    await _tap(tester, 'Penugasan');
    expect(find.text('Terbit dari AI-022'), findsNothing);
    expect(tester.takeException(), isNull);
  });

  testWidgets(
    'Susun ulang membuka rencana baru yang tetap menunggu persetujuan',
    (tester) async {
      await _launch(tester);
      await _review(tester);
      await _tap(tester, 'Minta AI susun ulang');
      await tester.enterText(
        find.byType(TextFormField),
        'Periksa ulang jumlah.',
      );
      await tester.pumpAndSettle();
      await _tap(tester, 'Konfirmasi susun ulang');
      expect(find.text('Replanning Diminta'), findsOneWidget);
      await _tap(tester, 'Kembali ke AI Agent');
      await tester.pump(const Duration(seconds: 1));
      await tester.pumpAndSettle();
      await _tap(tester, 'Buka pengajuan AI Agent');
      expect(find.text('Rencana AI-023'), findsOneWidget);
      expect(find.text('Menunggu'), findsOneWidget);
      await _tap(tester, 'Tinjau keputusan');
      expect(
        find.text('Tentukan tindak lanjut untuk rencana AI-023.'),
        findsOneWidget,
      );
    },
  );

  testWidgets(
    'Validasi stok memblokir snapshot rencana lama sampai dimuat ulang',
    (tester) async {
      await _launch(tester);
      await _tap(tester, 'Sales');
      expect(find.text('Monitoring Sales'), findsOneWidget);
      await _tap(tester, 'Tinjau laporan operasional');
      await _tap(tester, 'Validasi laporan');
      await _tap(tester, 'Konfirmasi validasi');
      expect(find.text('Laporan Tervalidasi'), findsOneWidget);
      await _tap(tester, 'Kembali ke beranda');
      await _tap(tester, 'Stok');
      expect(find.text('Monitoring Stok'), findsOneWidget);
      expect(find.text('1.240 unit'), findsOneWidget);
      await _review(tester);
      expect(find.text('Stok berubah sejak rencana dibuat'), findsOneWidget);
      expect(
        tester
            .widget<FilledButton>(
              find.widgetWithText(FilledButton, 'Setujui rencana'),
            )
            .onPressed,
        isNull,
      );
      final reload = find.text('Muat rencana terbaru');
      await tester.ensureVisible(reload);
      await tester.tap(reload);
      await tester.pump(const Duration(milliseconds: 200));
      expect(find.text('Menyusun ulang rencana'), findsOneWidget);
      await tester.pump(const Duration(seconds: 1));
      await tester.pumpAndSettle();
      await _tap(tester, 'Buka pengajuan AI Agent');
      expect(find.text('Rencana AI-023'), findsOneWidget);
    },
  );

  testWidgets('Laporan Sales yang diminta perbaikan kembali ke laporan asal', (
    tester,
  ) async {
    await _launch(tester, login: true);
    await _switchRole(tester, 'Demo Sales');
    await _tap(tester, 'Stok');
    await tester.enterText(find.byType(TextFormField).first, '7');
    await _tap(tester, 'Simpan laporan');
    await _switchRole(tester, 'Demo Supervisor');
    await _tap(tester, 'Validasi Laporan');
    await _tap(tester, 'LPR-022 · Stok bawaan · Rute Waru');
    await _tap(tester, 'Minta perbaikan');
    await tester.enterText(find.byType(TextFormField), 'Hitung ulang kotak.');
    await tester.pumpAndSettle();
    await _tap(tester, 'Kirim permintaan perbaikan');
    expect(find.text('Perbaikan Diminta'), findsOneWidget);
    await _switchRole(tester, 'Demo Sales');
    await _tap(tester, 'Stok');
    await _tap(tester, 'Perbaiki laporan LPR-022');
    expect(find.text('Perbaiki Laporan Stok'), findsOneWidget);
    expect(find.text('Hitung ulang kotak.'), findsOneWidget);
    expect(
      tester
          .widget<EditableText>(find.byType(EditableText).first)
          .controller
          .text,
      '7',
    );
    await tester.enterText(find.byType(TextFormField).first, '8');
    await _tap(tester, 'Kirim ulang laporan');
    expect(find.text('Laporan Tersimpan'), findsOneWidget);
    await _switchRole(tester, 'Demo Supervisor');
    await _tap(tester, 'Validasi Laporan');
    expect(find.text('LPR-022 · Stok bawaan · Rute Waru'), findsOneWidget);
    await _tap(tester, 'LPR-022 · Stok bawaan · Rute Waru');
    expect(find.text('8 unit'), findsOneWidget);
    expect(find.text('Menunggu'), findsOneWidget);
  });

  testWidgets(
    'Susun ulang gagal tanpa stok gudang tetapi jejak lama tetap bisa dibuka',
    (tester) async {
      await _launch(tester, login: true);
      await _switchRole(tester, 'Demo Sales');
      for (final product in ['Teh Celup Kotak', 'Kopi Sachet 20 g']) {
        await _tap(tester, 'Stok');
        await _tap(tester, 'Stok bawaan · Rute Waru');
        await _tap(tester, 'Gudang distributor', last: true);
        if (product != 'Teh Celup Kotak') {
          await _tap(tester, 'Teh Celup Kotak');
          await _tap(tester, product, last: true);
        }
        await tester.enterText(find.byType(TextFormField).first, '0');
        await _tap(tester, 'Simpan laporan');
        await _tap(tester, 'Kembali ke beranda');
      }
      await _switchRole(tester, 'Demo Supervisor');
      for (final id in ['LPR-023', 'LPR-022']) {
        await _tap(tester, 'Validasi Laporan');
        await _tap(tester, '$id · Gudang distributor');
        await _tap(tester, 'Validasi laporan');
        await _tap(tester, 'Konfirmasi validasi');
        await _tap(tester, 'Kembali ke beranda');
      }
      await _review(tester);
      await _tap(tester, 'Muat rencana terbaru');
      expect(find.text('Rencana gagal disusun'), findsOneWidget);
      expect(find.text('Buka pengajuan AI Agent'), findsNothing);
      await _tap(tester, 'Coba susun ulang');
      expect(find.text('Rencana gagal disusun'), findsOneWidget);
      await _tap(tester, 'Riwayat & Audit Log');
      expect(find.text('Laporan divalidasi · LPR-023'), findsOneWidget);
      expect(find.text('Buka rencana AI-022'), findsOneWidget);
      expect(find.text('Rencana disetujui · AI-022'), findsNothing);
    },
  );
}
