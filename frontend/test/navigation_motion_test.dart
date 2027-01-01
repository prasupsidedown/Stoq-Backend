import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:stoq/demo_role.dart';
import 'package:stoq/presentation/dashboard_screen.dart';

Future<void> _open(WidgetTester tester, DemoRole role) async {
  await tester.binding.setSurfaceSize(const Size(402, 900));
  addTearDown(() => tester.binding.setSurfaceSize(null));
  await tester.pumpWidget(MaterialApp(home: DashboardScreen(role: role)));
  await tester.pumpAndSettle();
}

/// Tekan sesuatu lalu berhenti di tengah animasi 300 ms.
Future<void> _tapHalfway(WidgetTester tester, Finder target) async {
  await tester.tap(target);
  await tester.pump();
  await tester.pump(const Duration(milliseconds: 150));
}

/// Menu bawah digambar setelah isi halaman.
Finder _menu(String label) => find.text(label).last;

double _left(WidgetTester tester, String text) =>
    tester.getTopLeft(find.text(text)).dx;

const _settled = 20.0;

void main() {
  testWidgets('isi bergeser searah letak menu, menu bawah diam', (
    tester,
  ) async {
    await _open(tester, DemoRole.supervisor);
    final menu = tester.getRect(_menu('AI Agent'));

    await _tapHalfway(tester, _menu('Stok'));
    expect(_left(tester, 'Monitoring Stok'), greaterThan(_settled));
    expect(_left(tester, 'Dashboard Operasional'), lessThan(_settled));
    expect(
      _left(tester, 'Monitoring Stok') - _left(tester, 'Dashboard Operasional'),
      closeTo(402, 1),
    );
    expect(tester.getRect(_menu('AI Agent')), menu);
    await tester.pumpAndSettle();
    expect(_left(tester, 'Monitoring Stok'), _settled);
    expect(find.text('Dashboard Operasional'), findsNothing);

    await _tapHalfway(tester, _menu('Beranda'));
    expect(_left(tester, 'Dashboard Operasional'), lessThan(_settled));
    expect(_left(tester, 'Monitoring Stok'), greaterThan(_settled));
    expect(tester.getRect(_menu('AI Agent')), menu);
    await tester.pumpAndSettle();
    expect(_left(tester, 'Dashboard Operasional'), _settled);
  });

  testWidgets('membuka dan menutup halaman tidak menggerakkan menu bawah', (
    tester,
  ) async {
    await _open(tester, DemoRole.supervisor);
    final menu = tester.getRect(_menu('AI Agent'));

    await tester.ensureVisible(find.text('Riwayat & Audit Log'));
    await tester.pump();
    await _tapHalfway(tester, find.text('Riwayat & Audit Log'));
    expect(_left(tester, 'Dashboard Operasional'), lessThan(_settled));
    expect(find.text('AI Agent'), findsOneWidget);
    expect(tester.getRect(_menu('AI Agent')), menu);
    await tester.pumpAndSettle();
    expect(find.text('Dashboard Operasional'), findsNothing);

    await _tapHalfway(tester, find.byTooltip('Kembali'));
    expect(_left(tester, 'Dashboard Operasional'), lessThan(_settled));
    expect(tester.getRect(_menu('AI Agent')), menu);
    await tester.pumpAndSettle();
    expect(_left(tester, 'Dashboard Operasional'), _settled);
  });

  testWidgets('menu dari halaman lain tetap mengikuti arah', (tester) async {
    await _open(tester, DemoRole.sales);
    final menu = tester.getRect(_menu('Riwayat'));

    // Beranda ke Stok: dari kanan.
    await _tapHalfway(tester, _menu('Stok'));
    expect(_left(tester, 'Laporan Stok'), greaterThan(_settled));
    await tester.pumpAndSettle();
    expect(_left(tester, 'Laporan Stok'), _settled);

    // Stok ke Riwayat: Stok keluar ke kiri, Riwayat masuk dari kanan.
    await _tapHalfway(tester, _menu('Riwayat'));
    expect(_left(tester, 'Laporan Stok'), lessThan(_settled));
    expect(_left(tester, 'Riwayat Aktivitas'), greaterThan(_settled));
    await tester.pumpAndSettle();
    expect(find.text('Laporan Stok'), findsNothing);

    // Riwayat ke Stok: dari kiri.
    await _tapHalfway(tester, _menu('Stok'));
    expect(_left(tester, 'Laporan Stok'), lessThan(_settled));
    expect(_left(tester, 'Riwayat Aktivitas'), greaterThan(_settled));
    await tester.pumpAndSettle();

    // Stok ke Penugasan: ke kiri lagi.
    await _tapHalfway(tester, _menu('Penugasan'));
    expect(_left(tester, 'Laporan Stok'), greaterThan(_settled));
    expect(_left(tester, 'Penugasan AI Agent'), lessThan(_settled));
    expect(tester.getRect(_menu('Riwayat')), menu);
    await tester.pumpAndSettle();
    expect(_left(tester, 'Penugasan AI Agent'), _settled);
  });

  testWidgets('hanya halaman teratas yang terlihat saat pindah menu', (
    tester,
  ) async {
    await _open(tester, DemoRole.supervisor);
    await tester.tap(_menu('AI Agent'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Buka pengajuan AI Agent'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Tinjau keputusan'));
    await tester.pumpAndSettle();

    await _tapHalfway(tester, _menu('Beranda'));
    expect(find.text('Pengajuan AI Agent'), findsNothing);
    expect(_left(tester, 'Approval & Replanning'), greaterThan(_settled));
    expect(_left(tester, 'Dashboard Operasional'), lessThan(_settled));
    await tester.pumpAndSettle();
    expect(find.text('Approval & Replanning'), findsNothing);
    expect(_left(tester, 'Dashboard Operasional'), _settled);
  });

  testWidgets('tombol kembali HP menutup halaman dulu, baru keluar', (
    tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        home: Builder(
          builder: (context) => TextButton(
            onPressed: () => Navigator.of(context).push<void>(
              MaterialPageRoute(
                builder: (_) =>
                    const DashboardScreen(role: DemoRole.supervisor),
              ),
            ),
            child: const Text('Masuk'),
          ),
        ),
      ),
    );
    await tester.tap(find.text('Masuk'));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('Riwayat & Audit Log'));
    await tester.pump();
    await tester.tap(find.text('Riwayat & Audit Log'));
    await tester.pumpAndSettle();
    expect(find.text('Dashboard Operasional'), findsNothing);

    await tester.binding.handlePopRoute();
    await tester.pumpAndSettle();
    expect(find.text('Dashboard Operasional'), findsOneWidget);

    await tester.binding.handlePopRoute();
    await tester.pumpAndSettle();
    expect(find.text('Masuk'), findsOneWidget);
  });

  testWidgets('menu dari pintasan punya tombol kembali ke asalnya', (
    tester,
  ) async {
    await _open(tester, DemoRole.sales);
    expect(find.byTooltip('Kembali'), findsNothing);
    await tester.tap(find.text('Lihat semua penugasan'));
    await tester.pumpAndSettle();
    expect(find.text('Penugasan AI Agent'), findsOneWidget);

    await _tapHalfway(tester, find.byTooltip('Kembali'));
    expect(_left(tester, 'Penugasan AI Agent'), greaterThan(_settled));
    await tester.pumpAndSettle();
    expect(find.text('Akses cepat'), findsOneWidget);
    expect(find.byTooltip('Kembali'), findsNothing);

    // Tombol kembali HP mengikuti jalur yang sama.
    await tester.tap(find.text('Lihat semua penugasan'));
    await tester.pumpAndSettle();
    await tester.binding.handlePopRoute();
    await tester.pumpAndSettle();
    expect(find.text('Akses cepat'), findsOneWidget);

    // Dari menu bawah tidak ada asal yang perlu dituju.
    await tester.tap(_menu('Penugasan'));
    await tester.pumpAndSettle();
    expect(find.text('Penugasan AI Agent'), findsOneWidget);
    expect(find.byTooltip('Kembali'), findsNothing);
  });

  testWidgets('menu langsung berganti saat gerakan dikurangi', (tester) async {
    tester.platformDispatcher.accessibilityFeaturesTestValue =
        const FakeAccessibilityFeatures(disableAnimations: true);
    addTearDown(tester.platformDispatcher.clearAccessibilityFeaturesTestValue);
    await _open(tester, DemoRole.supervisor);
    await tester.tap(_menu('Stok'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 20));
    expect(_left(tester, 'Monitoring Stok'), _settled);
  });
}
