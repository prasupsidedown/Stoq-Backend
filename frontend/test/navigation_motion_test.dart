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

/// Tekan menu lalu berhenti di tengah animasi 200 ms.
Future<void> _tapHalfway(WidgetTester tester, String label) async {
  await tester.tap(find.text(label).last);
  await tester.pump();
  await tester.pump(const Duration(milliseconds: 100));
}

double _opacityOf(WidgetTester tester, String text) => tester
    .widgetList<FadeTransition>(
      find.ancestor(of: find.text(text), matching: find.byType(FadeTransition)),
    )
    .map((fade) => fade.opacity.value)
    .reduce((a, b) => a * b);

void main() {
  testWidgets('menu bawah memudar antar tab', (tester) async {
    await _open(tester, DemoRole.supervisor);
    await _tapHalfway(tester, 'Stok');
    expect(
      _opacityOf(tester, 'Monitoring Stok'),
      allOf(greaterThan(0), lessThan(1)),
    );
    await tester.pumpAndSettle();
    expect(_opacityOf(tester, 'Monitoring Stok'), 1);
    expect(find.text('Dashboard Operasional'), findsNothing);
  });

  testWidgets('menu Stok Sales memudar di tempat, tidak bergeser', (
    tester,
  ) async {
    await _open(tester, DemoRole.sales);
    await _tapHalfway(tester, 'Stok');
    final halfway = tester.getTopLeft(find.text('Laporan Stok'));
    expect(
      _opacityOf(tester, 'Laporan Stok'),
      allOf(greaterThan(0), lessThan(1)),
    );
    await tester.pumpAndSettle();
    expect(tester.getTopLeft(find.text('Laporan Stok')), halfway);

    await _tapHalfway(tester, 'Riwayat');
    expect(tester.getTopLeft(find.text('Laporan Stok')), halfway);
    await tester.pumpAndSettle();
    expect(find.text('Laporan Stok'), findsNothing);
    expect(find.text('Riwayat Aktivitas'), findsOneWidget);
  });

  testWidgets('menu langsung berganti saat gerakan dikurangi', (tester) async {
    tester.platformDispatcher.accessibilityFeaturesTestValue =
        const FakeAccessibilityFeatures(disableAnimations: true);
    addTearDown(tester.platformDispatcher.clearAccessibilityFeaturesTestValue);
    await _open(tester, DemoRole.supervisor);
    await tester.tap(find.text('Stok').last);
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 20));
    expect(_opacityOf(tester, 'Monitoring Stok'), 1);
  });
}
